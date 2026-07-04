from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class MatchState:
    topic_title: str = ""
    started_at: str = ""
    topic_type: str = "generic"
    primary_entities: list[str] = field(default_factory=list)
    secondary_entities: list[str] = field(default_factory=list)
    current_status: str = ""
    latest_known_update: str = ""
    last_resolved_entity: str = ""
    last_shown_card: str = ""
    timestamp: str = ""
    competition: str = ""
    home_team: str = ""
    away_team: str = ""
    match_id: str = ""
    kickoff: str = ""
    score: str = "0-0"
    minute: str = ""
    status: str = "pre_match"
    possession: str = ""
    shots: str = ""
    shots_on_target: str = ""
    corners: str = ""
    yellow_cards: str = ""
    red_cards: str = ""
    lineups: list[dict[str, Any]] = field(default_factory=list)
    substitutions: list[dict[str, Any]] = field(default_factory=list)
    timeline: list[dict[str, Any]] = field(default_factory=list)
    last_updated: str = ""
    data_source: dict[str, Any] = field(default_factory=dict)
    provider_used: str = ""
    fallback_chain: list[dict[str, Any]] = field(default_factory=list)
    topic_timeline: list[dict[str, Any]] = field(default_factory=list)
    topic_sources: list[dict[str, Any]] = field(default_factory=list)
    topic_key_points: list[str] = field(default_factory=list)
    topic_people: list[str] = field(default_factory=list)
    last_resolved_player: str = ""
    last_resolved_team: str = ""
    previous_snapshot: dict[str, Any] = field(default_factory=dict)

    def snapshot(self) -> dict[str, Any]:
        active_match = bool(self.home_team and self.away_team)
        sports = {
            "score": self.score,
            "clock_or_status": self.minute or self.status,
            "home_team": self.home_team,
            "away_team": self.away_team,
            "competition": self.competition,
            "match_id": self.match_id,
            "kickoff": self.kickoff,
        } if active_match else None
        active_topic = {
            "active": bool(self.topic_title or active_match),
            "title": self.topic_title or f"{self.home_team} vs {self.away_team}".strip(" vs "),
            "topic_title": self.topic_title or f"{self.home_team} vs {self.away_team}".strip(" vs "),
            "topic_type": "sports_match" if active_match else "generic",
            "entities": list(self.primary_entities) + list(self.secondary_entities),
            "primary_entities": list(self.primary_entities),
            "secondary_entities": list(self.secondary_entities),
            "current_status": self.current_status or self.status,
            "latest_known_update": self.latest_known_update,
            "source_metadata": dict(self.data_source),
            "topic_data_source": dict(self.data_source),
            "fallback_chain": [dict(item) for item in self.fallback_chain[-8:]],
            "last_resolved_entity": self.last_resolved_entity,
            "last_shown_card": self.last_shown_card,
            "timestamp": self.timestamp or self.last_updated,
            "started_at": self.started_at or self.timestamp or self.last_updated,
            "last_updated": self.last_updated or self.timestamp,
            "timeline": list(self.topic_timeline[-8:]),
            "sources": list(self.topic_sources[-8:]),
            "key_points": list(self.topic_key_points[:8]),
            "people": list(self.topic_people[:8]),
            "sports": sports,
        }
        return {
            "active": active_match,
            "active_topic": active_topic if active_topic["active"] else {},
            "sports": sports,
            "topic_title": active_topic["topic_title"],
            "topic_type": active_topic["topic_type"],
            "topic_entities": active_topic["entities"],
            "topic_status": active_topic["current_status"],
            "latest_update": active_topic["latest_known_update"],
            "competition": self.competition,
            "home_team": self.home_team,
            "away_team": self.away_team,
            "match_id": self.match_id,
            "kickoff": self.kickoff,
            "score": self.score,
            "minute": self.minute,
            "status": self.status,
            "possession": self.possession,
            "shots": self.shots,
            "shots_on_target": self.shots_on_target,
            "corners": self.corners,
            "yellow_cards": self.yellow_cards,
            "red_cards": self.red_cards,
            "lineups": [dict(item) for item in self.lineups[:4]],
            "substitutions": list(self.substitutions[-12:]),
            "timeline": list(self.timeline[-32:]),
            "last_updated": self.last_updated,
            "data_source": dict(self.data_source),
            "provider_used": self.provider_used,
            "fallback_chain": [dict(item) for item in self.fallback_chain[-8:]],
            "topic_timeline": list(self.topic_timeline[-12:]),
            "topic_sources": list(self.topic_sources[-12:]),
            "topic_key_points": list(self.topic_key_points[:12]),
            "topic_people": list(self.topic_people[:12]),
            "last_resolved_player": self.last_resolved_player,
            "last_resolved_team": self.last_resolved_team,
        }

    def clear(self) -> None:
        self.previous_snapshot = self.snapshot()
        self.topic_title = ""
        self.started_at = ""
        self.topic_type = "generic"
        self.primary_entities = []
        self.secondary_entities = []
        self.current_status = ""
        self.latest_known_update = ""
        self.last_resolved_entity = ""
        self.last_shown_card = ""
        self.timestamp = ""
        self.competition = ""
        self.home_team = ""
        self.away_team = ""
        self.match_id = ""
        self.kickoff = ""
        self.score = "0-0"
        self.minute = ""
        self.status = "pre_match"
        self.possession = ""
        self.shots = ""
        self.shots_on_target = ""
        self.corners = ""
        self.yellow_cards = ""
        self.red_cards = ""
        self.lineups = []
        self.substitutions = []
        self.timeline = []
        self.last_updated = _now_iso()
        self.data_source = {}
        self.provider_used = ""
        self.fallback_chain = []
        self.topic_timeline = []
        self.topic_sources = []
        self.topic_key_points = []
        self.topic_people = []
        self.last_resolved_player = ""
        self.last_resolved_team = ""

    def apply_patch(self, payload: dict[str, Any]) -> None:
        before = self.snapshot()
        for field_name in [
            "topic_title",
            "started_at",
            "topic_type",
            "current_status",
            "latest_known_update",
            "last_resolved_entity",
            "last_shown_card",
            "timestamp",
            "competition",
            "home_team",
            "away_team",
            "match_id",
            "kickoff",
            "score",
            "minute",
            "status",
            "possession",
            "shots",
            "shots_on_target",
            "corners",
            "yellow_cards",
            "red_cards",
            "provider_used",
            "last_resolved_player",
            "last_resolved_team",
        ]:
            if field_name not in payload:
                continue
            value = payload.get(field_name)
            if value is not None:
                setattr(self, field_name, value)
        if "primary_entities" in payload and payload.get("primary_entities") is not None:
            self.primary_entities = list(payload.get("primary_entities", []))
        if "secondary_entities" in payload and payload.get("secondary_entities") is not None:
            self.secondary_entities = list(payload.get("secondary_entities", []))
        if "data_source" in payload and payload.get("data_source") is not None:
            self.data_source = dict(payload.get("data_source", {}))
        if "fallback_chain" in payload and payload.get("fallback_chain") is not None:
            self.fallback_chain = [dict(item) for item in payload.get("fallback_chain", [])]
        if "lineups" in payload and payload.get("lineups") is not None:
            self.lineups = [dict(item) for item in payload.get("lineups", [])][:4]
        if "substitutions" in payload and payload.get("substitutions") is not None:
            self.substitutions = [dict(item) for item in payload.get("substitutions", [])][-24:]
        if "topic_timeline" in payload and payload.get("topic_timeline") is not None:
            self.topic_timeline = [dict(item) for item in payload.get("topic_timeline", [])][-24:]
        if "topic_sources" in payload and payload.get("topic_sources") is not None:
            self.topic_sources = [dict(item) for item in payload.get("topic_sources", [])][-24:]
        if "topic_key_points" in payload and payload.get("topic_key_points") is not None:
            self.topic_key_points = [str(item) for item in payload.get("topic_key_points", [])][:24]
        if "topic_people" in payload and payload.get("topic_people") is not None:
            self.topic_people = [str(item) for item in payload.get("topic_people", [])][:24]
        substitution = payload.get("substitution")
        if substitution:
            self.substitutions.append(substitution)
            self.substitutions = self.substitutions[-24:]
        timeline_event = payload.get("timeline_event")
        if timeline_event:
            self.timeline.append(timeline_event)
            self.timeline = self.timeline[-64:]
        if payload.get("last_updated"):
            self.last_updated = payload["last_updated"]
        elif payload:
            self.last_updated = _now_iso()
        after = self.snapshot()
        if payload and before != after:
            self.previous_snapshot = before
