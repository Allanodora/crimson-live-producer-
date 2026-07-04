from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class LocalMatchProvider:
    def enrich(self, state: dict[str, Any], resolved_data: dict[str, Any]) -> dict[str, Any]:
        team = resolved_data.get("team", {})
        match = resolved_data.get("match", {})
        payload: dict[str, Any] = {}
        if team:
            payload["competition"] = team.get("league", "")
        if match:
            payload["match_id"] = str(match.get("match_id", "") or "")
            payload["home_team"] = match.get("home_team", "") or state.get("home_team", "")
            payload["away_team"] = match.get("away_team", "") or state.get("away_team", "")
            payload["competition"] = match.get("competition", "") or payload.get("competition", "")
            payload["kickoff"] = match.get("kickoff", "") or ""
            payload["score"] = match.get("score", "")
            payload["minute"] = match.get("minute", "") or match.get("clock_or_status", "")
            payload["possession"] = match.get("possession", "")
            payload["shots"] = match.get("shots", "")
            payload["shots_on_target"] = match.get("shots_on_target", "")
            payload["corners"] = match.get("corners", "")
            payload["yellow_cards"] = match.get("cards", "")
            payload["lineups"] = [dict(item) for item in match.get("lineups", [])]
            payload["status"] = match.get("status", "") or "live"
        payload["data_source"] = dict(resolved_data.get("data_source", state.get("data_source", {})))
        payload["provider_used"] = resolved_data.get("provider_used", state.get("provider_used", ""))
        payload["fallback_chain"] = [dict(item) for item in resolved_data.get("fallback_chain", state.get("fallback_chain", []))]
        payload["last_updated"] = resolved_data.get("data_timestamp") or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        return payload
