from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from .event_detector import detect_event
from .providers import LocalMatchProvider
from .scoreboard import match_overlay_payload
from .state import MatchState


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


MATCH_ACTION_MODES = {
    "start_match": "start_match",
    "show_match": "show_match",
    "show_score": "show_match",
    "show_match_stats": "show_stats",
    "show_key_events": "show_key_events",
    "show_momentum": "show_momentum",
    "show_lineup": "show_lineup",
    "show_changes": "show_changes",
    "refresh_match": "show_match",
    "compare_match_role": "compare_wingers",
}

TOPIC_ACTION_MODES = {
    "start_topic": "start_topic",
    "show_topic": "show_topic",
    "show_context": "show_context",
    "show_latest": "show_latest",
    "show_sources": "show_sources",
    "show_timeline": "show_timeline",
    "show_key_points": "show_key_points",
    "show_people": "show_people",
    "show_topic_comparison": "show_comparison",
    "show_topic_changes": "show_topic_changes",
    "refresh_topic": "show_latest",
}


class LiveMatchEngine:
    def __init__(self) -> None:
        self.state = MatchState()
        self.provider = LocalMatchProvider()

    def clear(self) -> None:
        self.state.clear()

    def process(
        self,
        text: str,
        record: dict[str, Any],
        visual_plan: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
        resolved_data: dict[str, Any],
        command: dict[str, Any] | None = None,
        memory_state: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        command = command or {}
        memory_state = memory_state or {}
        previous = self.state.snapshot()
        prior_snapshot = deepcopy(self.state.previous_snapshot)

        state_patch = self.provider.enrich(previous, resolved_data)
        state_patch.setdefault("timestamp", _now_iso())
        self._hydrate_topic_metadata(text, record, resolved_entities, state_patch, command, previous)
        self._hydrate_match_metadata(resolved_entities, state_patch, command, previous)
        self._hydrate_generic_topic_sources(resolved_data, state_patch, previous)

        event = detect_event(text)
        if event.get("event_type") and any(entity.get("entity_type") in {"club", "country"} for entity in resolved_entities):
            state_patch["topic_type"] = "sports_match"
        if event.get("minute"):
            state_patch["minute"] = event["minute"]
        if event.get("score"):
            state_patch["score"] = event["score"]

        if resolved_entities:
            first = resolved_entities[0]
            state_patch["last_resolved_entity"] = first.get("name", "")
            if first.get("entity_type") == "player":
                state_patch["last_resolved_player"] = first.get("name", "")
            if first.get("entity_type") in {"club", "country"}:
                state_patch["last_resolved_team"] = first.get("name", "")

        if event.get("event_type"):
            timeline_event = {
                "event_type": event.get("event_type", ""),
                "text": text,
                "minute": state_patch.get("minute", previous.get("minute", "")),
                "score": state_patch.get("score", previous.get("score", "0-0")),
            }
            state_patch["timeline_event"] = timeline_event
            state_patch["latest_known_update"] = text
            if event.get("event_type") == "substitution":
                state_patch["substitution"] = {
                    "summary": text,
                    "minute": state_patch.get("minute", ""),
                }

        action = command.get("action", "")
        mode = self._resolve_mode(action)
        if action in {"refresh_match", "refresh_topic"}:
            state_patch["last_updated"] = _now_iso()
            state_patch["latest_known_update"] = text
        if action in {"start_match", "start_topic"}:
            state_patch["last_updated"] = _now_iso()
            state_patch["started_at"] = previous.get("active_topic", {}).get("started_at") or _now_iso()
        if mode in {"show_match", "show_stats", "show_momentum", "show_key_events", "show_lineup", "show_changes", "compare_wingers"} and previous.get("active"):
            state_patch.setdefault("home_team", previous.get("home_team", ""))
            state_patch.setdefault("away_team", previous.get("away_team", ""))
            state_patch.setdefault("competition", previous.get("competition", ""))
        if mode in {"show_topic", "show_context", "show_latest", "show_sources", "show_timeline", "show_key_points", "show_people", "show_comparison"} and previous.get("active_topic", {}).get("active"):
            active_topic = previous.get("active_topic", {})
            state_patch.setdefault("topic_title", active_topic.get("topic_title", ""))
            state_patch.setdefault("topic_type", active_topic.get("topic_type", "general"))
            state_patch.setdefault("primary_entities", active_topic.get("primary_entities", []))
            state_patch.setdefault("secondary_entities", active_topic.get("secondary_entities", []))
            state_patch.setdefault("current_status", active_topic.get("current_status", "tracking"))
            state_patch.setdefault("latest_known_update", active_topic.get("latest_known_update", ""))
            state_patch.setdefault("topic_timeline", active_topic.get("timeline", []))
            state_patch.setdefault("topic_sources", active_topic.get("sources", []))
            state_patch.setdefault("topic_key_points", active_topic.get("key_points", []))
            state_patch.setdefault("topic_people", active_topic.get("people", []))

        if state_patch.get("topic_type") != "sports_match":
            self._clear_sports_fields(state_patch)

        self.state.apply_patch(state_patch)
        current = self.state.snapshot()

        final_plan = deepcopy(visual_plan)
        if mode:
            comparison_previous = prior_snapshot if mode == "show_topic_changes" else previous
            overlay_hint = match_overlay_payload(mode, event, current, comparison_previous)
            final_plan.update(
                {
                    "visual_category": overlay_hint["visual_category"],
                    "template_name": overlay_hint["template_name"],
                    "display_text": overlay_hint["display_text"],
                    "subject": self._subject_for_mode(mode, current, visual_plan),
                }
            )
        else:
            overlay_hint = {}
            live_category = self._auto_category(text, event, resolved_entities, visual_plan)
            if live_category in {"goal", "substitution", "incident", "scoreboard"}:
                auto_mode = {
                    "goal": "event_goal",
                    "substitution": "event_substitution",
                    "incident": "event_incident",
                    "scoreboard": "event_scoreboard",
                }[live_category]
                overlay_hint = match_overlay_payload(auto_mode, event, current, previous)
                final_plan.update(
                    {
                        "visual_category": overlay_hint["visual_category"],
                        "template_name": overlay_hint["template_name"],
                        "display_text": overlay_hint["display_text"],
                    }
                )
                if resolved_entities:
                    final_plan["subject"] = " vs ".join(entity.get("name", "") for entity in resolved_entities[:2] if entity.get("name")) or final_plan.get("subject", "")
                elif current.get("home_team") and current.get("away_team"):
                    final_plan["subject"] = f"{current['home_team']} vs {current['away_team']}"
            elif live_category == "standings":
                final_plan["visual_category"] = "standings"
                final_plan["template_name"] = "standings_card"
            elif live_category == "fixture":
                final_plan["visual_category"] = "fixture"
                final_plan["template_name"] = "fixture_card"
            elif live_category == "lineup":
                final_plan["visual_category"] = "lineup"
                final_plan["template_name"] = "lineup_card"
            elif live_category == "player":
                final_plan["visual_category"] = "topic_card"
                final_plan["template_name"] = "player_card"
            elif live_category == "team":
                primary_type = resolved_entities[0].get("entity_type", "") if resolved_entities else ""
                final_plan["visual_category"] = "topic_card"
                final_plan["template_name"] = "team_card" if primary_type == "club" else "country_card"
        current_topic = current.get("active_topic", {})
        current["active_topic"]["latest_known_update"] = current_topic.get("latest_known_update") or text
        current["topic_status"] = current_topic.get("current_status", current.get("status", "tracking"))

        return {
            "match_state": current,
            "active_topic": current.get("active_topic", {}),
            "event": event,
            "visual_plan": final_plan,
            "overlay_hint": overlay_hint,
            "mode": mode,
        }

    def _resolve_mode(self, action: str) -> str:
        if action in MATCH_ACTION_MODES:
            return MATCH_ACTION_MODES[action]
        if action in TOPIC_ACTION_MODES:
            return TOPIC_ACTION_MODES[action]
        return ""

    def _hydrate_match_metadata(
        self,
        resolved_entities: list[dict[str, Any]],
        state_patch: dict[str, Any],
        command: dict[str, Any],
        previous: dict[str, Any],
    ) -> None:
        teams = [entity.get("name", "") for entity in resolved_entities if entity.get("entity_type") in {"club", "country"} and entity.get("name")]
        parsed_home, parsed_away = self._parse_match_target(str(command.get("target", "")).strip())
        should_hydrate_match = command.get("action") in {
            "start_match",
            "show_match",
            "show_score",
            "show_match_stats",
            "show_key_events",
            "show_momentum",
            "show_lineup",
            "show_changes",
            "refresh_match",
        } or state_patch.get("topic_type") == "sports_match"
        if should_hydrate_match:
            if not state_patch.get("home_team"):
                if teams:
                    state_patch["home_team"] = teams[0]
                elif parsed_home:
                    state_patch["home_team"] = parsed_home
                elif previous.get("home_team"):
                    state_patch["home_team"] = previous.get("home_team", "")
            if not state_patch.get("away_team"):
                if len(teams) > 1:
                    state_patch["away_team"] = teams[1]
                elif parsed_away:
                    state_patch["away_team"] = parsed_away
                elif previous.get("away_team"):
                    state_patch["away_team"] = previous.get("away_team", "")
                elif teams:
                    state_patch["away_team"] = "Opponent"
            if state_patch.get("home_team") and state_patch.get("away_team"):
                if not state_patch.get("topic_title"):
                    state_patch["topic_title"] = f"{state_patch['home_team']} vs {state_patch['away_team']}"
                state_patch["topic_type"] = "sports_match"
                if not state_patch.get("primary_entities"):
                    state_patch["primary_entities"] = [state_patch["home_team"], state_patch["away_team"]]
                if not state_patch.get("secondary_entities"):
                    state_patch["secondary_entities"] = []
                if not state_patch.get("current_status"):
                    state_patch["current_status"] = state_patch.get("status", "tracking")
                if not state_patch.get("last_resolved_team"):
                    state_patch["last_resolved_team"] = state_patch["home_team"]

    def _hydrate_topic_metadata(
        self,
        text: str,
        record: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
        state_patch: dict[str, Any],
        command: dict[str, Any],
        previous: dict[str, Any],
    ) -> None:
        names = [entity.get("name", "") for entity in resolved_entities if entity.get("name")]
        primary = names[:2]
        secondary = names[2:4]
        topic_type = self._infer_topic_type(command, resolved_entities, text, previous)
        if command.get("action") in {"start_topic", "start_match"}:
            state_patch["topic_title"] = self._topic_title(command, resolved_entities, text)
            state_patch["topic_type"] = topic_type
            state_patch["primary_entities"] = primary
            state_patch["secondary_entities"] = secondary
            state_patch["current_status"] = "tracking"
            state_patch["latest_known_update"] = record.get("why_people_care", text)
        else:
            if previous.get("active_topic", {}).get("active"):
                topic = previous.get("active_topic", {})
                state_patch.setdefault("topic_title", topic.get("topic_title", ""))
                state_patch.setdefault("topic_type", topic.get("topic_type", topic_type))
                state_patch.setdefault("primary_entities", topic.get("primary_entities", primary))
                state_patch.setdefault("secondary_entities", topic.get("secondary_entities", secondary))
                state_patch.setdefault("current_status", topic.get("current_status", state_patch.get("status", "tracking")))
            elif topic_type == "sports_match":
                state_patch.setdefault("topic_title", self._topic_title(command, resolved_entities, text))
                state_patch.setdefault("topic_type", topic_type)
                state_patch.setdefault("primary_entities", primary)
                state_patch.setdefault("secondary_entities", secondary)
                state_patch.setdefault("current_status", state_patch.get("status", "tracking"))
            if text:
                state_patch.setdefault("latest_known_update", record.get("why_people_care", text))

    def _hydrate_generic_topic_sources(
        self,
        resolved_data: dict[str, Any],
        state_patch: dict[str, Any],
        previous: dict[str, Any],
    ) -> None:
        topic_type = state_patch.get("topic_type") or previous.get("topic_type", "general")
        if topic_type == "sports_match":
            return
        article = resolved_data.get("article", {})
        stories = [dict(item) for item in resolved_data.get("stories", [])]
        people = [str(item) for item in resolved_data.get("topic_people", [])]
        key_points = [str(item) for item in resolved_data.get("topic_key_points", [])]
        if article:
            state_patch["latest_known_update"] = article.get("headline") or article.get("summary") or state_patch.get("latest_known_update", "")
            state_patch["data_source"] = dict(resolved_data.get("data_source", state_patch.get("data_source", {})))
            state_patch["provider_used"] = resolved_data.get("provider_used", state_patch.get("provider_used", ""))
            state_patch["fallback_chain"] = [dict(item) for item in resolved_data.get("fallback_chain", state_patch.get("fallback_chain", []))]
        if stories:
            state_patch["topic_timeline"] = [
                {
                    "title": item.get("title", ""),
                    "timestamp": item.get("timestamp", ""),
                    "source": item.get("source", ""),
                    "text": item.get("description", "") or item.get("title", ""),
                }
                for item in stories[:8]
            ]
            state_patch["topic_sources"] = [
                {
                    "title": item.get("title", ""),
                    "source": item.get("source", ""),
                    "timestamp": item.get("timestamp", ""),
                    "url": item.get("url", ""),
                }
                for item in stories[:8]
            ]
        if key_points:
            state_patch["topic_key_points"] = key_points[:8]
        if people:
            state_patch["topic_people"] = people[:8]

    def _infer_topic_type(
        self,
        command: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
        text: str,
        previous: dict[str, Any],
    ) -> str:
        action = command.get("action")
        if action in MATCH_ACTION_MODES:
            return "sports_match"
        entity_types = {entity.get("entity_type", "") for entity in resolved_entities}
        if action == "start_topic":
            if entity_types.intersection({"club", "country"}) and len(resolved_entities) >= 2:
                return "sports_match"
            return "generic"
        if previous.get("active"):
            return "sports_match"
        lowered = f" {text.lower()} "
        sports_context = any(
            token in lowered
            for token in (
                " goal ",
                " score ",
                " scores ",
                " scored ",
                " corner ",
                " penalty ",
                " red card ",
                " yellow card ",
                " substitution ",
                " lineup ",
                " lineups ",
                " kickoff ",
                " fixture ",
                " standings ",
                " minute ",
                " halftime ",
                " fulltime ",
                " vs ",
                " versus ",
            )
        )
        if entity_types.intersection({"club", "country"}) and len(resolved_entities) >= 2 and sports_context:
            return "sports_match"
        return "generic"

    def _topic_title(self, command: dict[str, Any], resolved_entities: list[dict[str, Any]], text: str) -> str:
        target = str(command.get("target", "")).strip()
        if command.get("action") == "start_match":
            parsed_home, parsed_away = self._parse_match_target(target)
            if parsed_home and parsed_away:
                return f"{parsed_home} vs {parsed_away}"
        if target:
            return target
        names = [entity.get("name", "") for entity in resolved_entities if entity.get("name")]
        if len(names) >= 2:
            return f"{names[0]} vs {names[1]}"
        if names:
            return names[0]
        return text

    def _clear_sports_fields(self, state_patch: dict[str, Any]) -> None:
        state_patch["competition"] = ""
        state_patch["home_team"] = ""
        state_patch["away_team"] = ""
        state_patch["match_id"] = ""
        state_patch["kickoff"] = ""
        state_patch["score"] = "0-0"
        state_patch["minute"] = ""
        state_patch["status"] = ""
        state_patch["possession"] = ""
        state_patch["shots"] = ""
        state_patch["shots_on_target"] = ""
        state_patch["corners"] = ""
        state_patch["yellow_cards"] = ""
        state_patch["red_cards"] = ""
        state_patch["substitutions"] = []

    def _auto_category(
        self,
        text: str,
        event: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
        visual_plan: dict[str, Any],
    ) -> str:
        planned_category = visual_plan.get("visual_category", "")
        event_type = event.get("event_type", "")
        if event_type == "goal":
            return "goal"
        if event_type == "substitution":
            return "substitution"
        if event_type in {"yellow", "red", "var", "injury", "penalty", "save", "chance", "halftime", "fulltime"}:
            return "incident"
        if event_type == "corner":
            return "scoreboard"
        if planned_category in {"quote", "article", "comparison", "stat"}:
            return planned_category
        lowered = text.lower()
        if "standings" in lowered or "table" in lowered:
            return "standings"
        if "lineup" in lowered or "starting xi" in lowered:
            return "lineup"
        if "fixture" in lowered or "next match" in lowered:
            return "fixture"
        if resolved_entities and planned_category == "topic_card":
            entity_type = resolved_entities[0].get("entity_type")
            if entity_type == "player":
                return "player"
            if entity_type in {"club", "country"}:
                return "team"
        return planned_category or "topic_card"

    def _subject_for_mode(self, mode: str, current: dict[str, Any], visual_plan: dict[str, Any]) -> str:
        if current.get("active_topic", {}).get("topic_title"):
            return current["active_topic"]["topic_title"]
        if current.get("home_team") and current.get("away_team"):
            return f"{current['home_team']} vs {current['away_team']}"
        return visual_plan.get("subject", "")

    def _parse_match_target(self, target: str) -> tuple[str, str]:
        cleaned = " ".join(target.replace(" vs ", " vs ").replace(" versus ", " vs ").split()).strip()
        if not cleaned:
            return "", ""
        lowered = cleaned.lower()
        if " vs " in lowered:
            left, right = cleaned.split(" vs ", 1)
            return left.strip(), right.strip()
        parts = cleaned.split()
        if len(parts) == 2:
            return parts[0], parts[1]
        if len(parts) >= 4:
            midpoint = len(parts) // 2
            return " ".join(parts[:midpoint]), " ".join(parts[midpoint:])
        return cleaned, ""
