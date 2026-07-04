from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlparse
import re

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

if TYPE_CHECKING:
    from services.api.live_session import LiveSession
    from services.api.transcription import LocalTranscriber
    from packages.visual_director.live import FastVisualDirector


HOST_DASHBOARD_PATH = REPO_ROOT / "apps" / "host-dashboard" / "index.html"
OBS_OVERLAY_PATH = REPO_ROOT / "apps" / "obs-overlay" / "index.html"
DEFAULT_STATE_DIR = Path(__file__).resolve().parent / "state"
DEFAULT_ENV_PATH = REPO_ROOT / ".env"
COMMAND_LIKE_PHRASES = {
    "show him",
    "show her",
    "show them",
    "go back",
    "next",
    "previous",
    "clear",
    "hide",
    "fullscreen",
    "stats",
    "article",
    "quote",
    "compare",
    "lineup",
    "standings",
    "score",
    "momentum",
}
FILLER_PREFIX_RE = re.compile(
    r"^(?:uh+|um+|erm+|ah+|like|you know|i mean|sort of|kind of|basically|actually|okay|ok|well)\b[\s,.-]*",
    re.I,
)


def _json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _boot_log(message: str) -> None:
    print(message, flush=True)


def load_project_env(env_path: Path = DEFAULT_ENV_PATH) -> dict[str, str]:
    loaded: dict[str, str] = {}
    if not env_path.exists():
        return loaded
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if not key:
            continue
        if key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


def normalize_live_text(text: str) -> str:
    cleaned = " ".join(str(text or "").strip().split())
    while cleaned and FILLER_PREFIX_RE.match(cleaned):
        cleaned = FILLER_PREFIX_RE.sub("", cleaned, count=1).strip(" ,.-")
    cleaned = re.sub(r"\b(uh|um|erm|ah)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    return cleaned


def split_live_sentences(text: str) -> list[str]:
    normalized = normalize_live_text(text)
    if not normalized:
        return []
    pieces = [
        part.strip(" ,.-")
        for part in re.split(r"(?<=[.!?])\s+|\n+", normalized)
        if part.strip(" ,.-")
    ]
    if not pieces:
        pieces = [normalized]
    expanded: list[str] = []
    for piece in pieces:
        words = piece.split()
        if len(words) > 18 and ", " in piece:
            expanded.extend(part.strip(" ,.-") for part in piece.split(", ") if part.strip(" ,.-"))
        else:
            expanded.append(piece)
    final: list[str] = []
    seen: set[str] = set()
    for piece in expanded:
        normalized_piece = normalize_live_text(piece)
        if not normalized_piece or _is_low_signal(normalized_piece):
            continue
        signature = normalized_piece.lower()
        if signature not in seen:
            seen.add(signature)
            final.append(normalized_piece)
    return final


def _is_low_signal(text: str) -> bool:
    lowered = text.lower()
    if lowered in COMMAND_LIKE_PHRASES:
        return False
    words = [word for word in re.findall(r"[a-zA-Z']+", lowered) if word]
    if len(words) <= 1:
        return True
    meaningful = [word for word in words if word not in {"the", "a", "an", "is", "are", "to", "of", "it", "they"}]
    return len(meaningful) < 2


@dataclass
class ControlState:
    auto_overlay_enabled: bool = True
    voice_ask_mode: bool = True
    last_heard: str = ""
    last_detected_request: str = ""
    last_detection_confidence: float = 0.0
    last_detection_reason: str = ""
    last_action_taken: str = "none"
    last_overlay_changed: bool = False
    last_blocked_by_source_gate: bool = False


REQUEST_PREFIXES = (
    "show ",
    "show me ",
    "can you show ",
    "could you show ",
    "pull up ",
    "put ",
    "give me ",
    "start topic ",
    "set topic ",
    "start match ",
    "set match ",
    "today we are talking about ",
    "we are covering ",
    "we are watching ",
)


def detect_producer_request(transcript: str, active_topic: dict[str, object] | None = None) -> dict | None:
    text = normalize_live_text(transcript)
    if not text:
        return None
    lowered = text.lower()
    active_topic = active_topic or {}
    sports_topic = active_topic.get("topic_type") == "sports_match"

    def _match(action: str, reason: str, confidence: float, command_text: str, target: str = "") -> dict:
        return {
            "detected_request": True,
            "command_text": command_text,
            "command": {"action": action, "target": target},
            "confidence": confidence,
            "reason": reason,
        }

    if lowered.startswith("today we are talking about ") or lowered.startswith("we are covering ") or lowered.startswith("start topic ") or lowered.startswith("set topic "):
        return _match("start_topic", "explicit topic start phrase", 0.99, text)
    if lowered.startswith("we are watching ") or lowered.startswith("start match ") or lowered.startswith("set match "):
        return _match("start_match", "explicit sports topic start phrase", 0.99, text)
    if re.match(r"^start\s+\S+\s+\S+", lowered):
        return _match("start_match", "short sports match start phrase", 0.94, text)

    command_aliases = [
        ({"pull up the latest", "pull up the latest on this", "give me latest", "show latest"}, "show_latest", "latest request", "show latest"),
        ({"show sources", "show me the sources", "can you show sources", "where is this from"}, "show_sources", "sources request", "show sources"),
        ({"who is involved", "who is involved here", "who's involved here", "people involved", "show people involved"}, "show_people", "people request", "show people involved"),
        ({"put the timeline on screen", "show timeline", "timeline", "what happened before this"}, "show_timeline", "timeline request", "show timeline"),
        ({"give me context", "show context", "pull up context"}, "show_context", "context request", "show context"),
        ({"compare them", "show comparison"}, "show_topic_comparison", "comparison request", "compare them"),
        ({"show key points", "key points"}, "show_key_points", "key points request", "show key points"),
        ({"what's the score", "what is the score", "show score", "score"}, "show_match", "score request", "show score"),
        ({"show stats", "show me stats", "what are the stats", "stats"}, "show_match_stats", "stats request", "show stats"),
        ({"show lineup", "lineup"}, "show_lineup", "lineup request", "show lineup"),
        ({"show key events", "key events"}, "show_key_events", "events request", "show key events"),
        ({"show momentum", "momentum"}, "show_momentum", "momentum request", "show momentum"),
        ({"go back", "previous", "go back please"}, "history_back", "history request", "go back"),
        ({"clear", "clear that", "clear overlay", "hide", "hide that"}, "clear_overlay", "clear request", "clear"),
        ({"end topic"}, "end_topic", "end topic request", "end topic"),
        ({"end match"}, "end_match", "end match request", "end match"),
        ({"refresh", "refresh topic", "update this", "check again", "pull latest again"}, "refresh_topic" if not sports_topic else "refresh_match", "refresh request", "refresh match" if sports_topic else "refresh topic"),
    ]
    for aliases, action, reason, command_text in command_aliases:
        if lowered in aliases:
            return _match(action, reason, 0.96, command_text)

    if lowered == "what changed":
        action = "show_changes" if sports_topic else "show_topic_changes"
        reason = "sports changes request" if sports_topic else "topic changes request"
        return _match(action, reason, 0.95, "what changed")

    if lowered.startswith(REQUEST_PREFIXES):
        return _match("focus_subject", "explicit show or pull-up request", 0.9, text, text)
    if lowered.startswith("who is ") and len(text.split()) >= 3:
        return _match("focus_subject", "identity request", 0.88, text, text)
    return None


def handle_transcript(
    transcript: str,
    live_session: "LiveSession",
    control_state: ControlState,
    *,
    final: bool = True,
    transcription_latency_ms: float = 0.0,
) -> dict:
    cleaned = normalize_live_text(transcript)
    control_state.last_heard = cleaned
    if not final:
        control_state.last_overlay_changed = False
        control_state.last_blocked_by_source_gate = False
        return {
            "transcript": cleaned,
            "final": False,
            "detected_request": False,
            "action_taken": "ignored_interim",
            "reason": "interim transcript",
            "confidence": 0.0,
            "voice_ask_mode": control_state.voice_ask_mode,
            "overlay_changed": False,
            "blocked_by_source_gate": False,
        }

    current_overlay = live_session.timeline_store.load_current_overlay()
    active_topic = current_overlay.get("active_topic", {})
    detection = detect_producer_request(cleaned, active_topic)
    if detection is None:
        if getattr(live_session, "processor", None) is not None:
            live_session.processor.observe_text(cleaned)
        control_state.last_detected_request = ""
        control_state.last_detection_confidence = 0.0
        control_state.last_detection_reason = "no producer request detected"
        control_state.last_action_taken = "context_only"
        control_state.last_overlay_changed = False
        control_state.last_blocked_by_source_gate = False
        return {
            "transcript": cleaned,
            "final": True,
            "detected_request": False,
            "action_taken": "context_only",
            "reason": control_state.last_detection_reason,
            "confidence": 0.0,
            "voice_ask_mode": control_state.voice_ask_mode,
            "overlay_changed": False,
            "blocked_by_source_gate": False,
            "active_topic": active_topic,
            "current_card": current_overlay,
        }

    control_state.last_detected_request = detection["command_text"]
    control_state.last_detection_confidence = float(detection["confidence"])
    control_state.last_detection_reason = str(detection["reason"])
    if not control_state.voice_ask_mode:
        control_state.last_action_taken = "voice_ask_off"
        control_state.last_overlay_changed = False
        control_state.last_blocked_by_source_gate = False
        return {
            "transcript": cleaned,
            "final": True,
            "detected_request": True,
            "command": detection["command"],
            "action_taken": "voice_ask_off",
            "reason": control_state.last_detection_reason,
            "confidence": control_state.last_detection_confidence,
            "voice_ask_mode": control_state.voice_ask_mode,
            "overlay_changed": False,
            "blocked_by_source_gate": False,
            "active_topic": active_topic,
            "current_card": current_overlay,
        }

    before_version = live_session.performance_snapshot().get("overlay_version", 0)
    result = handle_demo_text(
        detection["command_text"],
        live_session,
        control_state,
        transcription_latency_ms=transcription_latency_ms,
    )
    after_version = result.get("overlay_payload", {}).get("overlay_version", before_version)
    blocked_by_source_gate = bool(result.get("strict_source_notice", {}).get("blocked")) or bool(
        result.get("performance", {}).get("source_blocked", False)
    )
    overlay_changed = after_version != before_version
    control_state.last_action_taken = result.get("command", {}).get("action", "processed_request")
    control_state.last_overlay_changed = overlay_changed
    control_state.last_blocked_by_source_gate = blocked_by_source_gate
    return {
        "transcript": cleaned,
        "final": True,
        "detected_request": True,
        "command": result.get("command", detection["command"]),
        "action_taken": control_state.last_action_taken,
        "reason": control_state.last_detection_reason,
        "confidence": control_state.last_detection_confidence,
        "voice_ask_mode": control_state.voice_ask_mode,
        "overlay_changed": overlay_changed,
        "blocked_by_source_gate": blocked_by_source_gate,
        "active_topic": result.get("overlay_payload", {}).get("active_topic", active_topic),
        "current_card": result.get("overlay_payload", {}),
        "result": result,
        **result,
    }


class TimelineStore:
    def __init__(self, state_dir: Path):
        _boot_log("timeline store: init start")
        self.state_dir = Path(state_dir)
        _boot_log(f"timeline store: mkdir start {self.state_dir}")
        self.state_dir.mkdir(parents=True, exist_ok=True)
        _boot_log("timeline store: mkdir done")
        self.timeline_path = self.state_dir / "timeline.jsonl"
        self.current_overlay_path = self.state_dir / "current_overlay.json"
        _boot_log("timeline store: paths done")
        self._lock = threading.Lock()
        _boot_log("timeline store: lock done")
        self._entries = []
        _boot_log("timeline store: entries init done")
        self._current_overlay = {}
        _boot_log("timeline store: overlay init done")

    def reset(self) -> None:
        with self._lock:
            self._entries = []
            self._current_overlay = {}
            self.timeline_path.write_text("", encoding="utf-8")
            self.current_overlay_path.write_text("{}", encoding="utf-8")

    def append(self, entry: dict) -> dict:
        with self._lock:
            self._entries.append(deepcopy(entry))
            with self.timeline_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            return entry

    def list_entries(self) -> list[dict]:
        with self._lock:
            return deepcopy(self._entries)

    def save_current_overlay(self, payload: dict) -> None:
        with self._lock:
            self._current_overlay = deepcopy(payload)
            self.current_overlay_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def clear_current_overlay(self) -> None:
        with self._lock:
            self._current_overlay = {}
            self.current_overlay_path.write_text("{}", encoding="utf-8")

    def load_current_overlay(self) -> dict:
        with self._lock:
            return deepcopy(self._current_overlay)



class DemoApiHandler(BaseHTTPRequestHandler):
    server_version = "CrimsonLiveProducer/0.1"

    @property
    def timeline_store(self) -> "TimelineStore":
        return self.server.timeline_store  # type: ignore[attr-defined]

    @property
    def control_state(self) -> ControlState:
        return self.server.control_state  # type: ignore[attr-defined]

    @property
    def transcriber(self) -> "LocalTranscriber":
        return self.server.get_transcriber()  # type: ignore[attr-defined]

    @property
    def live_session(self) -> "LiveSession":
        return self.server.live_session  # type: ignore[attr-defined]

    def _live_provider(self):
        from packages.data_resolver.resolver import get_data_resolver

        return get_data_resolver().providers.provider("live_football")

    def log_message(self, format: str, *args) -> None:
        return

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def _read_raw_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or "0")
        return self.rfile.read(length) if length else b""

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        encoded = _json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _send_html(self, path: Path) -> None:
        encoded = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        if route in {"/", "/host-dashboard", "/host-dashboard/"}:
            self._send_html(HOST_DASHBOARD_PATH)
            return
        if route in {"/obs-overlay", "/obs-overlay/"}:
            self._send_html(OBS_OVERLAY_PATH)
            return
        if route == "/api/health":
            from packages.data_resolver.resolver import get_data_resolver

            performance = self.live_session.performance_snapshot()
            live_status = get_data_resolver().providers.live_provider_status()
            self._send_json(
                {
                    "ok": True,
                    "server_time": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                    "strict_source_mode": performance.get("source_strict_mode", True),
                    "voice_ask_mode": self.control_state.voice_ask_mode,
                    "configured_provider": live_status.get("configured_provider", ""),
                    "selected_provider_class": live_status.get("selected_provider_class", ""),
                    "api_key_present": bool(live_status.get("api_key_present", False)),
                    "last_failed_source_attempt": performance.get("last_failed_source_attempt", {}),
                    "last_blocked_reason": performance.get("last_blocked_reason", ""),
                }
            )
            return
        if route == "/api/health/performance":
            self._send_json(self.live_session.performance_snapshot())
            return
        if route == "/api/live/status":
            from packages.data_resolver.resolver import get_data_resolver

            self._send_json(get_data_resolver().providers.live_provider_status())
            return
        if route == "/api/live/match":
            home = (query.get("home", [""])[0] or "").strip()
            away = (query.get("away", [""])[0] or "").strip()
            if not home or not away:
                self._send_json({"error": "home and away are required"}, status=HTTPStatus.BAD_REQUEST)
                return
            provider = self._live_provider()
            if hasattr(provider, "get_live_match"):
                self._send_json(provider.get_live_match(home, away))  # type: ignore[no-any-return]
                return
            status = {"ok": False, "status": "unsupported", "message": "Selected provider does not support direct match lookups."}
            if hasattr(provider, "debug_status"):
                status.update(provider.debug_status())  # type: ignore[arg-type]
            self._send_json(status, status=HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/transcription/status":
            self._send_json(self.transcriber.status())
            return
        if route == "/api/listening/status":
            current_overlay = self.timeline_store.load_current_overlay()
            performance = self.live_session.performance_snapshot()
            self._send_json(
                {
                    "voice_ask_mode": self.control_state.voice_ask_mode,
                    "last_heard": self.control_state.last_heard,
                    "last_detected_request": self.control_state.last_detected_request,
                    "detection_confidence": self.control_state.last_detection_confidence,
                    "detection_reason": self.control_state.last_detection_reason,
                    "action_taken": self.control_state.last_action_taken,
                    "overlay_changed": self.control_state.last_overlay_changed,
                    "blocked_by_source_gate": self.control_state.last_blocked_by_source_gate,
                    "active_topic": current_overlay.get("active_topic", {}),
                    "current_card": current_overlay,
                    "source_strict_mode": performance.get("source_strict_mode", True),
                    "last_failed_source_attempt": performance.get("last_failed_source_attempt", {}),
                    "last_blocked_reason": performance.get("last_blocked_reason", ""),
                }
            )
            return
        if route == "/api/controls":
            self._send_json({"auto_overlay_enabled": self.control_state.auto_overlay_enabled})
            return
        if route == "/api/overlay/current":
            current = self.timeline_store.load_current_overlay()
            self._send_json(
                current
                or {
                    "headline": "",
                    "subheadline": "",
                    "card": {},
                    "record": {},
                    "visual_queries": [],
                    "overlay_version": 0,
                }
            )
            return
        if route == "/api/timeline":
            self._send_json({"items": self.timeline_store.list_entries()})
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        if route == "/api/demo":
            payload = self._read_json_body()
            text = str(payload.get("text", "")).strip()
            if not text:
                self._send_json({"error": "text is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                result = handle_demo_text(text, self.live_session, self.control_state)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json(result)
            return
        if route == "/api/transcribe":
            if not self.transcriber.is_available():
                self._send_json({"error": "local transcription is unavailable"}, status=HTTPStatus.SERVICE_UNAVAILABLE)
                return
            audio_bytes = self._read_raw_body()
            if not audio_bytes:
                self._send_json({"error": "audio body is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                transcription = self.transcriber.transcribe_bytes(audio_bytes, self.headers.get("Content-Type", "audio/webm"))
            except Exception as exc:
                self._send_json({"error": f"transcription failed: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            transcript = str(transcription.get("text", "")).strip()
            if not transcript:
                self._send_json({"error": "no speech detected"}, status=HTTPStatus.BAD_REQUEST)
                return
            result = handle_transcript(
                transcript,
                self.live_session,
                self.control_state,
                final=True,
                transcription_latency_ms=float(transcription.get("latency_ms", 0.0) or 0.0),
            )
            self._send_json(result)
            return
        if route == "/api/transcript":
            payload = self._read_json_body()
            text = str(payload.get("text", "")).strip()
            if not text:
                self._send_json({"error": "text is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            result = handle_transcript(
                text,
                self.live_session,
                self.control_state,
                final=bool(payload.get("final", True)),
            )
            self._send_json(result)
            return
        if route == "/api/controls":
            payload = self._read_json_body()
            auto_overlay_enabled = payload.get("auto_overlay_enabled")
            if not isinstance(auto_overlay_enabled, bool):
                self._send_json({"error": "auto_overlay_enabled must be a boolean"}, status=HTTPStatus.BAD_REQUEST)
                return
            self.control_state.auto_overlay_enabled = auto_overlay_enabled
            self._send_json({"ok": True, "auto_overlay_enabled": self.control_state.auto_overlay_enabled})
            return
        if route == "/api/listening/settings":
            payload = self._read_json_body()
            voice_ask_mode = payload.get("voice_ask_mode")
            if not isinstance(voice_ask_mode, bool):
                self._send_json({"error": "voice_ask_mode must be a boolean"}, status=HTTPStatus.BAD_REQUEST)
                return
            self.control_state.voice_ask_mode = voice_ask_mode
            self._send_json({"ok": True, "voice_ask_mode": self.control_state.voice_ask_mode})
            return
        if route == "/api/overlay/clear":
            self.live_session.clear_overlay()
            self._send_json({"ok": True})
            return
        if route == "/api/reset":
            self.live_session.reset()
            self.control_state.auto_overlay_enabled = True
            self.control_state.voice_ask_mode = True
            self.control_state.last_heard = ""
            self.control_state.last_detected_request = ""
            self.control_state.last_detection_confidence = 0.0
            self.control_state.last_detection_reason = ""
            self.control_state.last_action_taken = "none"
            self.control_state.last_overlay_changed = False
            self.control_state.last_blocked_by_source_gate = False
            self._send_json({"ok": True})
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")


class DemoApiServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], state_dir: Path):
        _boot_log("boot start: ThreadingHTTPServer")
        super().__init__(server_address, DemoApiHandler)
        _boot_log("timeline store start")
        self.timeline_store = TimelineStore(state_dir)
        _boot_log("timeline store done")
        _boot_log("overlay store start")
        self.timeline_store.load_current_overlay()
        _boot_log("overlay store done")
        self.control_state = ControlState()
        self.transcriber = None
        _boot_log("transcriber deferred")
        _boot_log("live session start")
        from packages.visual_director.live import FastVisualDirector
        from services.api.live_session import LiveSession

        self.live_session = LiveSession(self.timeline_store, processor=FastVisualDirector())
        _boot_log("live session done")

    def get_transcriber(self):
        if self.transcriber is None:
            _boot_log("transcriber start")
            from services.api.transcription import LocalTranscriber

            self.transcriber = LocalTranscriber.discover()
            _boot_log("transcriber done")
        return self.transcriber


def create_server(host: str = "127.0.0.1", port: int = 8787, state_dir: Path | None = None) -> DemoApiServer:
    store_dir = state_dir or DEFAULT_STATE_DIR
    _boot_log(f"creating server host={host} port={port} state_dir={store_dir}")
    return DemoApiServer((host, port), store_dir)


def handle_demo_text(
    text: str,
    live_session: LiveSession | None = None,
    control_state: ControlState | None = None,
    transcription_latency_ms: float = 0.0,
) -> dict:
    sentences = split_live_sentences(text)
    if not sentences:
        raise ValueError("no actionable sentence detected")

    if live_session is not None:
        results: list[dict] = []
        result: dict = {}
        per_sentence_transcription_ms = transcription_latency_ms / max(len(sentences), 1)
        for index, sentence in enumerate(sentences):
            result = live_session.process_text(
                sentence,
                auto_overlay_enabled=True if control_state is None else control_state.auto_overlay_enabled,
                transcription_latency_ms=per_sentence_transcription_ms if index == len(sentences) - 1 else 0.0,
            )
            results.append(result)
        command_action = result.get("command", {}).get("action")
        if control_state is not None:
            if command_action == "pause_visuals":
                control_state.auto_overlay_enabled = False
            elif command_action == "resume_visuals":
                control_state.auto_overlay_enabled = True
            result["auto_overlay_enabled"] = control_state.auto_overlay_enabled
            control_state.last_action_taken = command_action or "auto_visual"
        result["sentences"] = sentences
        result["segments_processed"] = len(results)
        if len(results) > 1:
            result["batch_results"] = [
                {
                    "sentence": item["timeline_entry"].get("input_text", ""),
                    "headline": item["overlay_payload"].get("headline", ""),
                    "visual_category": item["visual_plan"].get("visual_category", ""),
                    "decision": item.get("producer_brain", {}).get("decision", ""),
                }
                for item in results
            ]
        return result

    from packages.visual_director import process_sentence

    timeline_store = TimelineStore(DEFAULT_STATE_DIR)
    result = {}
    for sentence in sentences:
        result = process_sentence(sentence)
    if control_state is None or control_state.auto_overlay_enabled:
        timeline_store.save_current_overlay(result["overlay_payload"])
    timeline_store.append(result["timeline_entry"])
    result["auto_overlay_enabled"] = True if control_state is None else control_state.auto_overlay_enabled
    result["sentences"] = sentences
    result["segments_processed"] = len(sentences)
    return result


def main() -> int:
    _boot_log("boot start")
    loaded_env = load_project_env()
    if loaded_env:
        _boot_log(f"env loaded keys={','.join(sorted(loaded_env.keys()))}")
    parser = argparse.ArgumentParser(description="Run the Crimson Live Producer local demo API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    args = parser.parse_args()
    _boot_log(f"args parsed host={args.host} port={args.port} state_dir={args.state_dir}")

    _boot_log("creating server")
    server = create_server(args.host, args.port, Path(args.state_dir))
    _boot_log("listen start")
    print(f"Crimson Live Producer API running at http://{args.host}:{args.port}")
    print(f"Host dashboard: http://{args.host}:{args.port}/host-dashboard/")
    print(f"OBS overlay: http://{args.host}:{args.port}/obs-overlay/")
    _boot_log("listen done")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
