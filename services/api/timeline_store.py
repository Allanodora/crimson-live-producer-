from __future__ import annotations

import json
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any


class TimelineStore:
    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.timeline_path = self.state_dir / "timeline.jsonl"
        self.current_overlay_path = self.state_dir / "current_overlay.json"
        self._lock = threading.Lock()
        self._entries = self._load_entries()
        self._current_overlay = self._load_overlay()

    def reset(self) -> None:
        with self._lock:
            self._entries = []
            self._current_overlay = {}
            self.timeline_path.write_text("", encoding="utf-8")
            self.current_overlay_path.write_text("{}", encoding="utf-8")

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._entries.append(deepcopy(entry))
            with self.timeline_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            return entry

    def list_entries(self) -> list[dict[str, Any]]:
        with self._lock:
            return deepcopy(self._entries)

    def save_current_overlay(self, payload: dict[str, Any]) -> None:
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

    def load_current_overlay(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._current_overlay)

    def _load_entries(self) -> list[dict[str, Any]]:
        if not self.timeline_path.exists():
            return []
        entries: list[dict[str, Any]] = []
        for line in self.timeline_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            entries.append(json.loads(line))
        return entries

    def _load_overlay(self) -> dict[str, Any]:
        if not self.current_overlay_path.exists():
            return {}
        return json.loads(self.current_overlay_path.read_text(encoding="utf-8"))
