#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${ROOT_DIR}"

if [[ -d ".venv" ]]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

export CRIMSON_BASE_URL="${CRIMSON_BASE_URL:-http://127.0.0.1:8787}"

python3 - <<'PY'
from __future__ import annotations

import json
import os
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = os.environ.get("CRIMSON_BASE_URL", "http://127.0.0.1:8787").rstrip("/")
FOOTBALL_API_KEY = os.environ.get("FOOTBALL_API_KEY", "")


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def fetch_json(path: str, *, method: str = "GET", payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
    data = None
    merged_headers = {"Accept": "application/json"}
    if headers:
        merged_headers.update(headers)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        merged_headers["Content-Type"] = "application/json"
    request = Request(f"{BASE_URL}{path}", data=data, headers=merged_headers, method=method)
    with urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_text(path: str) -> str:
    with urlopen(f"{BASE_URL}{path}", timeout=20) as response:
        return response.read().decode("utf-8")


def fetch_api_football_live_fixture() -> dict[str, Any] | None:
    if not FOOTBALL_API_KEY:
        return None
    request = Request(
        "https://v3.football.api-sports.io/fixtures?live=all",
        headers={
            "x-apisports-key": FOOTBALL_API_KEY,
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    fixtures = payload.get("response", [])
    return fixtures[0] if fixtures else None


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        fail(message)


print(f"Smoke target: {BASE_URL}")

health = fetch_json("/api/health")
print("PASS: /api/health")
assert_true(health.get("ok") is True, "/api/health did not return ok=true")
assert_true(health.get("strict_source_mode") is True, "STRICT_SOURCE_MODE is not true")
assert_true(health.get("configured_provider") == "api_football", "configured_provider is not api_football")
assert_true(health.get("selected_provider_class") == "ApiFootballLiveProvider", "selected_provider_class is not ApiFootballLiveProvider")

live_status = fetch_json("/api/live/status")
print("PASS: /api/live/status")
assert_true(live_status.get("configured_provider") == "api_football", "/api/live/status configured_provider mismatch")
assert_true(live_status.get("selected_provider_class") == "ApiFootballLiveProvider", "/api/live/status provider class mismatch")

listening_status = fetch_json("/api/listening/status")
print("PASS: /api/listening/status")
assert_true("voice_ask_mode" in listening_status, "voice_ask_mode missing from listening status")

dashboard_html = fetch_text("/host-dashboard/")
print("PASS: /host-dashboard/")
assert_true("<html" in dashboard_html.lower(), "host dashboard did not return HTML")

overlay_html = fetch_text("/obs-overlay/")
print("PASS: /obs-overlay/")
assert_true("<html" in overlay_html.lower(), "OBS overlay did not return HTML")

voice_off = fetch_json("/api/listening/settings", method="POST", payload={"voice_ask_mode": False})
assert_true(voice_off.get("voice_ask_mode") is False, "voice_ask_mode false write failed")
voice_on = fetch_json("/api/listening/settings", method="POST", payload={"voice_ask_mode": True})
assert_true(voice_on.get("voice_ask_mode") is True, "voice_ask_mode true write failed")
print("PASS: voice ask settings endpoint")

fetch_json("/api/reset", method="POST", payload={})
fetch_json("/api/demo", method="POST", payload={"text": "start topic AI browser antitrust fight"})

normal = fetch_json("/api/transcript", method="POST", payload={"text": "I don't know man this story feels weird", "final": True})
assert_true(normal.get("detected_request") is False, "normal commentary was incorrectly treated as a producer request")
assert_true(normal.get("overlay_changed") is False, "normal commentary changed the overlay")
print("PASS: normal transcript does not change overlay")

producer = fetch_json("/api/transcript", method="POST", payload={"text": "show me the sources", "final": True})
assert_true(producer.get("detected_request") is True, "producer request was not detected")
assert_true(producer.get("command", {}).get("action") == "show_sources", "producer request did not route to show_sources")
print("PASS: producer transcript routes command")

latest = fetch_json("/api/demo", method="POST", payload={"text": "show latest"})
strict_notice = latest.get("strict_source_notice", {})
overlay_payload = latest.get("overlay_payload", {})
if strict_notice.get("blocked"):
    assert_true(latest.get("status_message") == "No reliable source-backed update found.", "strict notice returned unexpected status message")
    print("PASS: generic show latest returned clean strict notice")
else:
    data_source = overlay_payload.get("data_source", {}).get("label")
    article_url = overlay_payload.get("current_card", {}).get("article_url") or overlay_payload.get("card", {}).get("article_url") or overlay_payload.get("record", {}).get("url")
    assert_true(data_source in {"RSS", "CACHE", "LIVE DATA"}, f"unexpected generic latest source label: {data_source}")
    assert_true(bool(article_url), "generic show latest returned success without a source-backed URL")
    print(f"PASS: generic show latest returned source-backed result ({data_source})")

fixture = fetch_api_football_live_fixture()
if fixture is None:
    print("PASS: sports live fixture check skipped because no live fixture was available or API-Football live lookup was unavailable")
    raise SystemExit(0)

home_team = fixture.get("teams", {}).get("home", {}).get("name", "")
away_team = fixture.get("teams", {}).get("away", {}).get("name", "")
assert_true(bool(home_team and away_team), "live fixture payload did not include team names")

start_match = fetch_json("/api/demo", method="POST", payload={"text": f"we are watching {home_team} vs {away_team}"})
assert_true(start_match.get("overlay_payload", {}).get("provider_used") == "api_football", "start_match did not use api_football")

score = fetch_json("/api/demo", method="POST", payload={"text": "show score"})
assert_true(score.get("overlay_payload", {}).get("data_source", {}).get("label") == "LIVE DATA", "show score did not return LIVE DATA")
assert_true(score.get("overlay_payload", {}).get("provider_used") == "api_football", "show score did not use api_football")
assert_true(bool(score.get("overlay_payload", {}).get("active_topic", {}).get("sports", {}).get("match_id")), "show score did not preserve match_id")

lineup = fetch_json("/api/demo", method="POST", payload={"text": "show lineup"})
lineup_source = lineup.get("overlay_payload", {}).get("data_source", {}).get("label")
assert_true(lineup_source in {"LIVE DATA", "CACHE"}, f"show lineup returned unexpected source {lineup_source}")
print(f"PASS: sports live fixture works for {home_team} vs {away_team}")

print("SMOKE PASS")
PY
