from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import os
from time import perf_counter
from typing import Any, Callable, MutableMapping

from packages.asset_fetcher import build_visual_queries, classify_visual_intent, get_asset_fetcher
from packages.asset_fetcher.pipeline_utils import parse_datetime
from packages.data_resolver import get_data_resolver
from packages.live_match import LiveMatchEngine
from packages.producer_brain import ProducerBrain

from .command_engine import interpret_command
from .memory import ConversationMemory
from .placeholders import select_placeholder_card
from .planner import build_visual_plan


ENTITY_HINTS = [
    "Brazil",
    "Argentina",
    "England",
    "Chelsea",
    "Arsenal",
    "Liverpool",
    "Manchester City",
    "Manchester United",
    "Barcelona",
    "Real Madrid",
    "PSG",
]

EMOTION_HINTS = {
    "concerned": ("relaxed", "lazy", "sleepy", "careless"),
    "debate": ("angry", "furious", "mad"),
    "celebratory": ("great", "brilliant", "dominant"),
}

TOPIC_REQUIRED_ACTIONS = {
    "compare_context",
    "show_topic",
    "show_context",
    "show_latest",
    "show_sources",
    "show_timeline",
    "show_key_points",
    "show_people",
    "show_topic_comparison",
    "show_topic_changes",
    "refresh_topic",
    "show_match",
    "show_score",
    "show_match_stats",
    "show_key_events",
    "show_momentum",
    "show_lineup",
    "show_changes",
    "refresh_match",
    "compare_match_role",
}

STRICT_SOURCE_ALLOWED_LABELS = {"LIVE DATA", "RSS", "CACHE"}
STRICT_SOURCE_ALLOWED_ACTIONS = {"start_topic", "start_match"}
STRICT_SOURCE_RSS_ACTIONS = {
    "show_latest",
    "show_sources",
    "show_timeline",
    "show_key_points",
    "show_people",
    "show_topic_changes",
}
EXPLICIT_REQUEST_ACTIONS = {
    "focus_subject",
    "focus_current_player",
    "show_current_article",
    "show_match",
    "show_score",
    "show_match_stats",
    "show_key_events",
    "show_momentum",
    "show_lineup",
    "show_changes",
    "show_topic",
    "show_context",
    "show_latest",
    "show_sources",
    "show_timeline",
    "show_key_points",
    "show_people",
    "show_topic_comparison",
    "show_topic_changes",
    "compare_match_role",
}
GENERIC_SOURCE_ACTIONS = {
    "show_topic",
    "show_context",
    "show_latest",
    "show_sources",
    "show_timeline",
    "show_key_points",
    "show_people",
    "show_topic_comparison",
    "show_topic_changes",
    "refresh_topic",
}


class FastVisualDirector:
    def __init__(self) -> None:
        self.entity_lookup = {entity.lower(): entity for entity in ENTITY_HINTS}
        self.memory = ConversationMemory()
        self.asset_fetcher = get_asset_fetcher()
        self.data_resolver = get_data_resolver()
        self.live_match = LiveMatchEngine()
        self.producer_brain = ProducerBrain(perf_counter)

    def cache_key(self, text: str) -> str | None:
        resolved_entities = [item.__dict__ for item in self.asset_fetcher.resolve_entities(text)]
        command = interpret_command(text, self.memory.snapshot(), resolved_entities)
        lowered = text.lower().strip()
        if command.get("contextual"):
            return None
        if any(token in lowered for token in ("show him", "compare them", "that article", "this player", "the coach", "go back")):
            return None
        action = command.get("action", "")
        if action in {
            "clear_overlay",
            "pause_visuals",
            "resume_visuals",
            "history_back",
            "history_forward",
            "relayout_current",
            "start_match",
            "start_topic",
            "show_match",
            "show_score",
            "show_match_stats",
            "show_key_events",
            "show_momentum",
            "show_lineup",
            "show_changes",
            "refresh_match",
            "end_match",
            "show_topic",
            "show_context",
            "show_latest",
            "show_sources",
            "show_timeline",
            "show_key_points",
            "show_people",
            "show_topic_comparison",
            "refresh_topic",
            "end_topic",
            "compare_match_role",
        }:
            return None
        return "|".join(
            [
                " ".join(text.lower().strip().split()),
                command.get("layout_mode", ""),
            ]
        )

    def process(
        self,
        text: str,
        query_cache: MutableMapping[str, list[str]] | None = None,
        clock: Callable[[], float] = perf_counter,
    ) -> dict[str, Any]:
        timings: dict[str, float] = {}
        memory_before = self.memory.snapshot()

        started = clock()
        resolved_entities = [item.__dict__ for item in self.asset_fetcher.resolve_entities(text)]
        command = interpret_command(text, memory_before, resolved_entities)
        memory_before = self._prepare_memory_for_topic_change(command, memory_before)
        timings["entity_resolve_ms"] = (clock() - started) * 1000

        topic_guard = self._guard_topic_commands(text, command, memory_before)
        if topic_guard is not None:
            self.memory.log_command(command, text)
            topic_guard["memory_state"] = self.memory.snapshot()
            return {
                "result": topic_guard,
                "timings": timings,
                "query_cache_hit": True,
                "query_key": "",
                "skip_cache_write": True,
            }

        shortcut = self._process_shortcut_command(text, command, memory_before)
        if shortcut is not None:
            return {
                "result": shortcut,
                "timings": timings,
                "query_cache_hit": True,
                "query_key": "",
                "skip_cache_write": True,
            }

        effective_text = self._effective_text(text, command, memory_before, resolved_entities)
        if effective_text != text:
            resolved_entities = [item.__dict__ for item in self.asset_fetcher.resolve_entities(effective_text)] or resolved_entities

        started = clock()
        conversation = self.producer_brain.prepare(effective_text, memory_before, resolved_entities)
        timings["producer_conversation_ms"] = (clock() - started) * 1000
        if conversation["effective_text"] != effective_text:
            effective_text = conversation["effective_text"]
            resolved_entities = [item.__dict__ for item in self.asset_fetcher.resolve_entities(effective_text)] or resolved_entities

        started = clock()
        item = self._build_input_item(effective_text, resolved_entities)
        timings["input_item_ms"] = (clock() - started) * 1000

        started = clock()
        record = self._build_content_record(item)
        self._merge_resolved_entities(record, resolved_entities)
        timings["record_ms"] = (clock() - started) * 1000

        started = clock()
        visual_plan = build_visual_plan(effective_text, record, resolved_entities=resolved_entities, command=command, memory=memory_before)
        timings["planner_ms"] = (clock() - started) * 1000

        initial_visual_plan = deepcopy(visual_plan)

        started = clock()
        resolved_data = self.data_resolver.resolve(
            record,
            visual_plan,
            resolved_entities,
            self._resolver_topic_type(command),
        )
        timings["data_resolver_ms"] = (clock() - started) * 1000

        started = clock()
        live_match = self.live_match.process(
            effective_text,
            record,
            visual_plan,
            resolved_entities,
            resolved_data,
            command=command,
            memory_state=memory_before,
        )
        visual_plan = live_match["visual_plan"]
        timings["live_match_ms"] = (clock() - started) * 1000

        if (
            visual_plan.get("visual_category") != initial_visual_plan.get("visual_category")
            or visual_plan.get("template_name") != initial_visual_plan.get("template_name")
            or visual_plan.get("subject") != initial_visual_plan.get("subject")
        ):
            started = clock()
            resolved_data = self.data_resolver.resolve(
                record,
                visual_plan,
                resolved_entities,
                self._resolver_topic_type(command, fallback_topic_type=live_match["match_state"].get("topic_type", "")),
            )
            timings["data_resolver_post_mode_ms"] = (clock() - started) * 1000

        started = clock()
        producer_state = self.producer_brain.decide(
            text=effective_text,
            visual_plan=visual_plan,
            resolved_entities=resolved_entities,
            memory_state=memory_before,
            command=command,
            current_visual=self.memory.current_visual,
            live_event=live_match.get("event", {}),
        )
        producer_state["conversation"] = conversation
        producer_state["brain_state"] = self.producer_brain.snapshot()
        timings["producer_decision_ms"] = (clock() - started) * 1000
        if (
            producer_state["decision"] in {"keep_current", "no_change"}
            and self.memory.current_visual
            and command.get("action") not in EXPLICIT_REQUEST_ACTIONS
        ):
            held = self._hold_result(
                text=text,
                effective_text=effective_text,
                memory_state=memory_before,
                restored_overlay=deepcopy(self.memory.current_visual),
                reason=producer_state["reason"],
                producer_state=producer_state,
            )
            self.memory.log_command(command, text)
            self.memory.apply_result(held)
            held["memory_state"] = self.memory.snapshot()
            held["producer_brain"] = producer_state
            return {
                "result": held,
                "timings": timings,
                "query_cache_hit": True,
                "query_key": "",
                "skip_cache_write": True,
            }

        started = clock()
        assets = self.asset_fetcher.select_assets(
            visual_plan,
            self.asset_fetcher.resolve_entities(effective_text),
            effective_text,
            record=record,
            resolved_data=resolved_data,
            allow_network=False,
            topic_type=live_match.get("match_state", {}).get("topic_type", ""),
        )
        timings["asset_pipeline_ms"] = (clock() - started) * 1000
        assets.setdefault("metadata", {})
        assets["metadata"]["live_match"] = live_match["match_state"]
        assets = self._sanitize_visible_assets(assets)

        started = clock()
        intent = assets.get("visual_intent", self._classify_visual_intent(record))
        timings["intent_ms"] = (clock() - started) * 1000

        query_cache_hit = bool(assets.get("query_plan", {}).get("cache_hit", False))
        query_key = self._query_key(record, intent)
        started = clock()
        queries = list(assets.get("query_plan", {}).get("queries", []))
        if not queries:
            if query_cache is not None and query_key in query_cache:
                queries = list(query_cache[query_key])
                query_cache_hit = True
            else:
                queries = self._build_visual_queries(record, intent)
        timings["queries_ms"] = (clock() - started) * 1000

        started = clock()
        placeholder_card = select_placeholder_card(record, intent, visual_plan, assets, memory_before)
        timings["placeholder_ms"] = (clock() - started) * 1000

        result = self._build_result(
            text=text,
            effective_text=effective_text,
            item=item,
            record=record,
            intent=intent,
            command=command,
            visual_plan=visual_plan,
            queries=queries,
            assets=assets,
            selected_visual=assets.get("selected_visual", {}),
            placeholder_card=placeholder_card,
            memory_before=memory_before,
            live_match=live_match,
            producer_state=producer_state,
            resolved_data=resolved_data,
        )
        strict_block = self._strict_source_block(
            result=result,
            resolved_data=resolved_data,
            command=command,
            memory_state=memory_before,
            text=text,
            effective_text=effective_text,
        )
        if strict_block is not None:
            self.memory.log_command(command, text)
            self._remember_blocked_topic(strict_block)
            strict_block["memory_state"] = self.memory.snapshot()
            return {
                "result": strict_block,
                "timings": timings,
                "query_cache_hit": query_cache_hit,
                "query_key": query_key,
                "skip_cache_write": True,
            }
        self.memory.log_command(command, text)
        self.memory.apply_result(result)
        result["memory_state"] = self.memory.snapshot()
        result["producer_brain"]["brain_state"] = self.producer_brain.snapshot()
        self.producer_brain.note_visual_change(result)
        result["producer_brain"]["brain_state"] = self.producer_brain.snapshot()

        return {
            "result": result,
            "timings": timings,
            "query_cache_hit": query_cache_hit,
            "query_key": query_key,
        }

    def _prepare_memory_for_topic_change(
        self,
        command: dict[str, Any],
        memory_state: dict[str, Any],
    ) -> dict[str, Any]:
        if command.get("action") not in {"start_topic", "start_match"}:
            return memory_state

        active_topic = memory_state.get("active_topic", {}) or {}
        old_title = active_topic.get("title") or active_topic.get("topic_title") or ""
        new_title = str(command.get("target", "") or "").strip()
        if old_title and new_title and new_title == old_title:
            return memory_state

        prepared = deepcopy(memory_state)
        prepared["current_player"] = ""
        prepared["current_team"] = ""
        prepared["current_country"] = ""
        prepared["current_competition"] = ""
        prepared["current_article"] = ""
        prepared["current_comparison"] = []
        prepared["mentioned_entities"] = []
        prepared["current_topic"] = ""
        return prepared

    def _resolver_topic_type(
        self,
        command: dict[str, Any],
        fallback_topic_type: str = "",
    ) -> str:
        if command.get("action") in GENERIC_SOURCE_ACTIONS:
            return ""
        return fallback_topic_type or self.live_match.state.snapshot().get("topic_type", "")

    def clone_cached_result(self, cached_result: dict[str, Any], text: str) -> dict[str, Any]:
        cloned = deepcopy(cached_result)
        stamped = self._now_iso()
        cloned["input_item"]["title"] = text
        cloned["input_item"]["topic"] = text
        cloned["input_item"]["published_at"] = stamped
        cloned["input_item"]["detected_at"] = stamped
        cloned["input_item"]["summary"] = f"Fans are reacting to this local talking point: {text}."
        cloned["input_item"]["context"] = cloned["input_item"]["summary"]
        cloned["record"]["title"] = text
        cloned["record"]["published_at"] = stamped
        cloned["record"]["summary"] = cloned["input_item"]["summary"]
        cloned["record"]["why_people_care"] = cloned["input_item"]["summary"]
        cloned["overlay_payload"]["generated_at"] = stamped
        cloned["overlay_payload"]["subheadline"] = text
        cloned["overlay_payload"]["record"]["title"] = text
        cloned["overlay_payload"]["record"]["why_people_care"] = cloned["input_item"]["summary"]
        cloned["overlay_payload"]["visual_queries"] = list(cloned["visual_queries"])
        cloned["overlay_payload"]["visual_plan"] = deepcopy(cloned["visual_plan"])
        cloned["overlay_payload"]["layout_mode"] = cloned["visual_plan"]["layout_mode"]
        cloned["overlay_payload"]["visual_category"] = cloned["visual_plan"]["visual_category"]
        cloned["overlay_payload"]["subject"] = cloned["visual_plan"]["subject"]
        cloned["overlay_payload"]["display_text"] = cloned["visual_plan"]["display_text"]
        self._apply_cache_source(cloned)
        cloned["timeline_entry"]["timestamp"] = stamped
        cloned["timeline_entry"]["input_text"] = text
        return cloned

    def observe_text(self, text: str) -> dict[str, Any]:
        resolved_entities = [item.__dict__ for item in self.asset_fetcher.resolve_entities(text)]
        self.memory.observe_text(text, resolved_entities)
        return {
            "memory_state": self.memory.snapshot(),
            "resolved_entities": resolved_entities,
        }

    def _build_input_item(self, text: str, resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        entities = [item["name"] for item in resolved_entities] or self._infer_entities(text)
        summary = f"Fans are reacting to this local talking point: {text}."
        detected_at = self._now_iso()
        return {
            "input_type": "social",
            "platform": "local",
            "source": "studio_input",
            "source_categories": ["live_studio"],
            "title": text,
            "topic": text,
            "link": "local://host-dashboard",
            "published_at": detected_at,
            "summary": summary,
            "context": summary,
            "fan_reaction": ["live commentary", "studio desk"],
            "emotion": self._infer_emotion(text),
            "entities": entities,
            "detected_at": detected_at,
            "category": "live_studio",
            "meme_search_queries": [],
            "matched_categories": ["football"] if entities else ["general"],
        }

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    def _stable_record_id(self, text: str) -> str:
        digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
        return f"item_{digest}"

    def _build_content_record(self, item: dict[str, Any]) -> dict[str, Any]:
        entities = item.get("entities", [])
        primary_subject = entities[0] if entities else item["title"].split("?")[0].strip()
        secondary_subject = entities[1] if len(entities) > 1 else ""
        return {
            "id": self._stable_record_id(f"{item['title']}|{item['published_at']}"),
            "platform": item["platform"],
            "input_type": item["input_type"],
            "source": item["source"],
            "source_categories": item["source_categories"],
            "matched_categories": item["matched_categories"],
            "title": item["title"],
            "link": item["link"],
            "published_at": item["published_at"],
            "summary": item["summary"],
            "entities": entities,
            "event_type": "analysis",
            "tone": item["emotion"],
            "why_people_care": item["summary"],
            "social_input": {
                "platform": item["platform"],
                "topic": item["topic"],
                "context": item["context"],
                "fan_reaction": item["fan_reaction"],
                "emotion": item["emotion"],
                "source_url": item["link"],
                "detected_at": item["detected_at"],
                "category": item["category"],
                "post_count": "",
                "related_terms": [],
                "meme_search_queries": [],
            },
            "primary_subject": primary_subject,
            "secondary_subject": secondary_subject,
            "club_or_team": primary_subject if item.get("matched_categories") == ["football"] else "",
            "player_or_manager": primary_subject if primary_subject and primary_subject not in {"Brazil", "Portugal", "Croatia"} else "",
            "action": item["title"],
            "stakes": item["summary"],
            "confidence_score": 0.82 if entities else 0.68,
            "hashtags": ["#Football"] if entities else ["#General"],
            "safety_notes": ["Local-first live producer data."],
        }

    def _classify_visual_intent(self, record: dict[str, Any]) -> dict[str, Any]:
        return classify_visual_intent(record)

    def _build_visual_queries(self, record: dict[str, Any], intent: dict[str, Any]) -> list[str]:
        return build_visual_queries(record, intent)

    def _effective_text(
        self,
        text: str,
        command: dict[str, Any],
        memory_state: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
    ) -> str:
        action = command.get("action")
        if action == "compare_context" and memory_state.get("current_comparison"):
            left, right = memory_state["current_comparison"][:2]
            return f"Compare {left} and {right}"
        if action == "focus_current_player" and memory_state.get("current_player"):
            return f"Pull up {memory_state['current_player']}"
        if action == "show_current_article" and memory_state.get("current_article"):
            return f"Show article about {memory_state['current_article']}"
        if action == "focus_subject" and resolved_entities:
            return f"Pull up {resolved_entities[0]['name']}"
        active_topic = memory_state.get("active_topic", {})
        sports = active_topic.get("sports") or {}
        match_title = f"{sports.get('home_team', '')} vs {sports.get('away_team', '')}".strip(" vs ")
        topic_title = active_topic.get("title", active_topic.get("topic_title", ""))
        if action == "show_match" and match_title:
            return f"Show score for {match_title}"
        if action == "show_match_stats" and match_title:
            return f"Show {match_title} match stats"
        if action == "show_key_events" and match_title:
            return f"Show key events for {match_title}"
        if action == "show_momentum" and match_title:
            return f"Show momentum for {match_title}"
        if action == "show_lineup" and match_title:
            return f"Show lineup for {match_title}"
        if action == "show_changes" and (match_title or topic_title):
            return f"What changed in {match_title or topic_title}"
        if action == "refresh_match" and match_title:
            return f"Refresh {match_title}"
        if action == "start_match":
            return f"Start match {command.get('target', text)}"
        if action == "start_topic":
            return f"Start topic {command.get('target', text)}"
        if action == "show_topic" and topic_title:
            return f"Show topic {topic_title}"
        if action == "show_context" and topic_title:
            return f"Show context for {topic_title}"
        if action == "show_latest" and topic_title:
            return f"Show latest on {topic_title}"
        if action == "show_sources" and topic_title:
            return f"Show sources for {topic_title}"
        if action == "show_timeline" and topic_title:
            return f"Show timeline for {topic_title}"
        if action == "show_key_points" and topic_title:
            return f"Show key points for {topic_title}"
        if action == "show_people" and topic_title:
            return f"Show people involved in {topic_title}"
        if action == "show_topic_comparison" and topic_title:
            return f"Show comparison for {topic_title}"
        if action == "show_topic_changes" and topic_title:
            return f"What changed in {topic_title}"
        if action == "refresh_topic" and topic_title:
            return f"Refresh topic {topic_title}"
        if action == "compare_match_role" and match_title:
            return f"Compare the wingers in {match_title}"
        return text

    def _process_shortcut_command(
        self,
        text: str,
        command: dict[str, Any],
        memory_state: dict[str, Any],
    ) -> dict[str, Any] | None:
        action = command.get("action")
        if action == "history_back":
            restored = self.memory.restore_relative(-1)
            return self._restore_result(text, restored, memory_state, "Restored previous visual.")
        if action == "history_forward":
            restored = self.memory.restore_relative(1)
            return self._restore_result(text, restored, memory_state, "Restored next visual.")
        if action == "relayout_current":
            restored = deepcopy(self.memory.current_visual)
            if restored:
                restored["layout_mode"] = command.get("layout_mode") or restored.get("layout_mode", "top_left_card")
                if restored.get("card"):
                    restored["card"]["layout_mode"] = restored["layout_mode"]
            return self._restore_result(text, restored, memory_state, "Updated current layout.")
        if action in {"pause_visuals", "resume_visuals"}:
            return self._restore_result(text, deepcopy(self.memory.current_visual), memory_state, "Updated visual control state.")
        if action == "clear_overlay":
            return self._clear_result(text, memory_state, action="clear_overlay")
        if action in {"end_match", "end_topic"}:
            self.live_match.clear()
            self.memory.active_topic = {}
            cleared_state = deepcopy(memory_state)
            cleared_state["active_topic"] = {}
            return self._clear_result(text, cleared_state, reason="Active topic cleared.", action=action)
        return None

    def _guard_topic_commands(
        self,
        text: str,
        command: dict[str, Any],
        memory_state: dict[str, Any],
    ) -> dict[str, Any] | None:
        action = command.get("action", "")
        if action not in TOPIC_REQUIRED_ACTIONS:
            return None
        if action == "compare_context" and memory_state.get("current_comparison"):
            return None
        active_topic = memory_state.get("active_topic", {})
        if active_topic.get("title") or active_topic.get("topic_title"):
            if action not in {"show_match", "show_score", "show_match_stats", "show_key_events", "show_momentum", "show_lineup", "show_changes", "refresh_match", "compare_match_role"}:
                return None
            if active_topic.get("topic_type") == "sports_match":
                return None
        if active_topic.get("title") or active_topic.get("topic_title"):
            return self._topic_notice_result(
                text,
                memory_state,
                action=action,
                message="This isn't a sports topic. Try 'show sources' or 'show latest'.",
                headline="This isn't a sports topic.",
            )
        return self._topic_notice_result(
            text,
            memory_state,
            action=action,
            message="Start a topic first.",
            headline="Start a topic first.",
        )

    def _restore_result(
        self,
        text: str,
        restored_overlay: dict[str, Any] | None,
        memory_state: dict[str, Any],
        reason: str,
    ) -> dict[str, Any]:
        generated_at = self._now_iso()
        if not restored_overlay:
            return self._clear_result(text, memory_state, reason="No stored visual to restore.")
        overlay_payload = deepcopy(restored_overlay)
        overlay_payload["generated_at"] = generated_at
        overlay_payload.setdefault("active_topic", memory_state.get("active_topic", {}))
        visual_plan = deepcopy(overlay_payload.get("visual_plan", {}))
        timeline_entry = {
            "timestamp": generated_at,
            "input_text": text,
            "record_id": overlay_payload.get("record", {}).get("id", ""),
            "entities": overlay_payload.get("record", {}).get("entities", []),
            "event_type": overlay_payload.get("record", {}).get("event_type", "restore"),
            "visual_type": "restore",
            "visual_category": overlay_payload.get("visual_category", visual_plan.get("visual_category", "topic_card")),
            "placeholder_id": overlay_payload.get("selected_visual", {}).get("placeholder_id", ""),
            "headline": overlay_payload.get("headline", ""),
            "command_action": "restore",
        }
        result = {
            "input_item": {"title": text, "topic": text},
            "record": overlay_payload.get("record", {}),
            "visual_intent": {"visual_type": "restore"},
            "visual_plan": visual_plan,
            "visual_queries": overlay_payload.get("visual_queries", []),
            "overlay_payload": overlay_payload,
            "timeline_entry": timeline_entry,
            "command": {"action": "restore"},
            "assets": overlay_payload.get("assets", {}),
            "memory_state": memory_state,
            "status_message": reason,
            "producer_brain": {
                "decision": "restore_previous",
                "reason": reason,
                "attention_score": 1.0,
                "attention": {},
                "current_focus": overlay_payload.get("subject", ""),
                "pending_visual": overlay_payload.get("visual_category", ""),
                "cooldown_timer_ms": 0.0,
            },
        }
        self.memory.log_command({"action": "restore"}, text)
        self.memory.apply_result(result)
        result["memory_state"] = self.memory.snapshot()
        self.producer_brain.note_visual_change(result)
        result["producer_brain"]["brain_state"] = self.producer_brain.snapshot()
        return result

    def _clear_result(self, text: str, memory_state: dict[str, Any], reason: str = "Cleared overlay.", action: str = "clear_overlay") -> dict[str, Any]:
        generated_at = self._now_iso()
        result = {
            "input_item": {"title": text, "topic": text},
            "record": {"id": "", "title": text, "entities": []},
            "visual_intent": {"visual_type": "clear"},
            "visual_plan": {
                "layout_mode": "top_left_card",
                "visual_category": "clear",
                "template_name": "topic_card",
                "subject": "",
                "reason": reason,
                "suggested_queries": [],
                "display_text": "",
                "confidence": 1.0,
                "required_assets": [],
                "priority": "urgent",
                "detected_entities": [],
                "memory_topic": memory_state.get("current_topic", ""),
            },
            "visual_queries": [],
            "overlay_payload": {
                "generated_at": generated_at,
                "headline": "",
                "subheadline": "",
                "layout_mode": "top_left_card",
                "visual_category": "clear",
                "subject": "",
                "display_text": "",
                "fields": {},
                "slots": [],
                "card": {},
                "record": {"id": "", "title": text, "entities": []},
                "visual_intent": {"visual_type": "clear"},
                "visual_plan": {},
                "visual_queries": [],
                "selected_visual": {"type": "placeholder_card", "placeholder_id": ""},
                "assets": {},
                "memory_state": memory_state,
                "command": {"action": action},
                "transition": "fade",
                "active_topic": deepcopy(memory_state.get("active_topic", {})),
                "topic_status": memory_state.get("active_topic", {}).get("current_status", ""),
                "topic_type": memory_state.get("active_topic", {}).get("topic_type", ""),
                "topic_entities": memory_state.get("active_topic", {}).get("primary_entities", []) + memory_state.get("active_topic", {}).get("secondary_entities", []),
                "latest_update": memory_state.get("active_topic", {}).get("latest_known_update", ""),
                "topic_data_source": deepcopy(memory_state.get("active_topic", {}).get("source_metadata", {})),
                "topic_last_updated": memory_state.get("active_topic", {}).get("last_updated", ""),
            },
            "timeline_entry": {
                "timestamp": generated_at,
                "input_text": text,
                "record_id": "",
                "entities": [],
                "event_type": "clear",
                "visual_type": "clear",
                "visual_category": "clear",
                "placeholder_id": "",
                "headline": "Overlay cleared",
                "command_action": action,
            },
            "command": {"action": action},
            "assets": {},
            "memory_state": memory_state,
            "status_message": reason,
            "producer_brain": {
                "decision": "clear_overlay" if action == "clear_overlay" else "clear_active_topic",
                "reason": reason,
                "attention_score": 1.0,
                "attention": {},
                "current_focus": "",
                "pending_visual": "",
                "cooldown_timer_ms": 0.0,
            },
        }
        self.memory.log_command({"action": action}, text)
        return result

    def _topic_notice_result(self, text: str, memory_state: dict[str, Any], action: str, message: str, headline: str) -> dict[str, Any]:
        generated_at = self._now_iso()
        active_topic = deepcopy(memory_state.get("active_topic", {}))
        no_topic = message == "Start a topic first."
        subheadline = "No active topic." if no_topic else "Active topic type mismatch."
        sentence = "Try: start topic AI browser antitrust fight or start Brazil Japan." if no_topic else "Try 'show sources' or 'show latest'."
        overlay_payload = {
            "generated_at": generated_at,
            "headline": headline,
            "subheadline": subheadline,
            "layout_mode": "top_left_card",
            "visual_category": "notice",
            "subject": "",
            "display_text": headline,
            "fields": {
                "angle": headline,
                "sentence": sentence,
                "subtitle": subheadline,
            },
            "slots": [],
            "card": {
                "id": "topic-required-card",
                "label": "No Active Topic",
                "type": "notice",
                "emoji": "•",
                "accent": "#64748B",
                "background": "linear-gradient(135deg, rgba(15,23,42,0.92) 0%, rgba(30,41,59,0.86) 100%)",
                "layout_mode": "top_left_card",
                "visual_category": "notice",
                "template_name": "topic_card",
            },
            "record": {"id": "", "title": text, "entities": []},
            "visual_intent": {"visual_type": "idle"},
            "visual_plan": {
                "layout_mode": "top_left_card",
                "visual_category": "notice",
                "template_name": "topic_card",
                "subject": "",
                "display_text": headline,
            },
            "visual_queries": [],
            "selected_visual": {"type": "placeholder_card", "placeholder_id": "topic-required-card"},
            "assets": {},
            "data_source": {"kind": "local", "label": "LOCAL", "provider": "notice_card", "timestamp": generated_at, "is_live": False, "is_stale": False},
            "memory_state": memory_state,
            "command": {"action": action},
            "transition": "fade",
            "active_topic": {} if no_topic else active_topic,
            "topic_status": active_topic.get("current_status", ""),
            "topic_type": active_topic.get("topic_type", ""),
            "topic_entities": active_topic.get("entities", active_topic.get("primary_entities", []) + active_topic.get("secondary_entities", [])),
            "latest_update": active_topic.get("latest_known_update", ""),
            "topic_data_source": {"kind": "local", "label": "LOCAL", "provider": "notice_card", "timestamp": generated_at, "is_live": False, "is_stale": False},
            "topic_last_updated": active_topic.get("last_updated", ""),
        }
        return {
            "input_item": {"title": text, "topic": text},
            "record": overlay_payload["record"],
            "visual_intent": overlay_payload["visual_intent"],
            "visual_plan": overlay_payload["visual_plan"],
            "visual_queries": [],
            "overlay_payload": overlay_payload,
            "timeline_entry": {
                "timestamp": generated_at,
                "input_text": text,
                "record_id": "",
                "entities": [],
                "event_type": "idle",
                "visual_type": "idle",
                "visual_category": "notice",
                "placeholder_id": "topic-required-card",
                "headline": message,
                "command_action": action,
            },
            "command": {"action": action},
            "assets": {},
            "memory_state": memory_state,
            "status_message": message,
            "producer_brain": {
                "decision": "keep_current",
                "reason": "No compatible active topic is set for this command.",
                "attention_score": 0.0,
                "attention": {},
                "current_focus": "",
                "pending_visual": "",
                "cooldown_timer_ms": 0.0,
            },
            "skip_history": True,
        }

    def _hold_result(
        self,
        *,
        text: str,
        effective_text: str,
        memory_state: dict[str, Any],
        restored_overlay: dict[str, Any],
        reason: str,
        producer_state: dict[str, Any],
    ) -> dict[str, Any]:
        generated_at = self._now_iso()
        overlay_payload = deepcopy(restored_overlay)
        overlay_payload["generated_at"] = generated_at
        overlay_payload["producer_brain"] = producer_state
        visual_plan = deepcopy(overlay_payload.get("visual_plan", {}))
        result = {
            "input_item": {"title": text, "topic": effective_text},
            "record": overlay_payload.get("record", {}),
            "visual_intent": overlay_payload.get("visual_intent", {"visual_type": "hold"}),
            "visual_plan": visual_plan,
            "visual_queries": overlay_payload.get("visual_queries", []),
            "overlay_payload": overlay_payload,
            "timeline_entry": {
                "timestamp": generated_at,
                "input_text": text,
                "effective_text": effective_text,
                "record_id": overlay_payload.get("record", {}).get("id", ""),
                "entities": overlay_payload.get("record", {}).get("entities", []),
                "event_type": overlay_payload.get("record", {}).get("event_type", "hold"),
                "visual_type": "hold",
                "visual_category": overlay_payload.get("visual_category", visual_plan.get("visual_category", "")),
                "template_name": visual_plan.get("template_name", ""),
                "placeholder_id": overlay_payload.get("selected_visual", {}).get("placeholder_id", ""),
                "headline": overlay_payload.get("headline", ""),
                "layout_mode": overlay_payload.get("layout_mode", "top_left_card"),
                "command_action": "producer_hold",
            },
            "command": {"action": "producer_hold"},
            "assets": overlay_payload.get("assets", {}),
            "memory_state": memory_state,
            "status_message": reason,
            "producer_brain": producer_state,
            "skip_history": True,
        }
        return result

    def _build_result(
        self,
        *,
        text: str,
        effective_text: str,
        item: dict[str, Any],
        record: dict[str, Any],
        intent: dict[str, Any],
        command: dict[str, Any],
        visual_plan: dict[str, Any],
        queries: list[str],
        assets: dict[str, Any],
        selected_visual: dict[str, Any],
        placeholder_card: dict[str, Any],
        memory_before: dict[str, Any],
        live_match: dict[str, Any],
        producer_state: dict[str, Any],
        resolved_data: dict[str, Any],
    ) -> dict[str, Any]:
        generated_at = self._now_iso()
        match_state = live_match.get("match_state", {})
        overlay_fields = live_match.get("overlay_hint", {}).get("fields") or placeholder_card["fields"]
        current_card = self._current_card_metadata(visual_plan, assets, resolved_data)
        overlay_payload = {
            "generated_at": generated_at,
            "headline": placeholder_card["headline"],
            "subheadline": placeholder_card["subheadline"],
            "layout_mode": visual_plan["layout_mode"],
            "visual_category": visual_plan["visual_category"],
            "subject": visual_plan["subject"],
            "display_text": visual_plan["display_text"],
            "fields": overlay_fields,
            "slots": placeholder_card["slots"],
            "card": placeholder_card,
            "record": {
                "id": record["id"],
                "title": record["title"],
                "entities": record["entities"],
                "event_type": record["event_type"],
                "tone": record["tone"],
                "primary_subject": record["primary_subject"],
                "secondary_subject": record["secondary_subject"],
                "club_or_team": record["club_or_team"],
                "why_people_care": record["why_people_care"],
            },
            "visual_intent": intent,
            "visual_plan": visual_plan,
            "visual_queries": queries,
            "selected_visual": {
                **selected_visual,
                "placeholder_id": placeholder_card["id"],
                "choice_reason": selected_visual.get(
                    "choice_reason",
                    f"Selected local visual treatment for {visual_plan['template_name']}",
                ),
            },
            "assets": assets,
            "data_source": deepcopy(current_card.get("data_source", {})),
            "provider_used": current_card.get("provider_used", ""),
            "data_timestamp": current_card.get("last_updated", ""),
            "data_confidence": assets.get("metadata", {}).get("data_confidence", 0.0),
            "fallback_chain": deepcopy(current_card.get("fallback_chain", [])),
            "field_sources": deepcopy(assets.get("metadata", {}).get("field_sources", {})),
            "resolved_entity": assets.get("metadata", {}).get("resolved_entity", ""),
            "is_live_data": bool(current_card.get("data_source", {}).get("is_live", False)),
            "is_stale_data": bool(current_card.get("data_source", {}).get("is_stale", True)),
            "player_image": assets.get("player_image", ""),
            "team_badge": assets.get("team_badge", ""),
            "flag": assets.get("flag", ""),
            "logo": assets.get("logo", ""),
            "article_thumbnail": assets.get("article_thumbnail", ""),
            "fallback_used": bool(assets.get("fallback_used", False)),
            "match_state": match_state,
            "match_event": live_match.get("event", {}),
            "memory_state": memory_before,
            "producer_brain": producer_state,
            "command": command,
            "transition": "crossfade" if visual_plan["visual_category"] == "comparison" else "fade",
            "active_topic": deepcopy(live_match.get("active_topic", {})),
            "topic_status": live_match.get("active_topic", {}).get("current_status", ""),
            "topic_type": live_match.get("active_topic", {}).get("topic_type", ""),
            "topic_entities": live_match.get("active_topic", {}).get("entities", live_match.get("active_topic", {}).get("primary_entities", []) + live_match.get("active_topic", {}).get("secondary_entities", [])),
            "latest_update": live_match.get("active_topic", {}).get("latest_known_update", ""),
            "topic_data_source": deepcopy(live_match.get("active_topic", {}).get("source_metadata", {})),
            "topic_last_updated": live_match.get("active_topic", {}).get("last_updated", ""),
            "current_card": current_card,
        }
        if live_match.get("active_topic", {}).get("topic_type") == "sports_match":
            overlay_payload["match_status"] = match_state.get("status", "")
            overlay_payload["score"] = match_state.get("score", "")
            overlay_payload["clock_or_status"] = match_state.get("minute", "") or match_state.get("status", "")
            overlay_payload["match_data_source"] = deepcopy(match_state.get("data_source", {}))
            overlay_payload["match_last_updated"] = match_state.get("last_updated", "")
        else:
            overlay_payload["match_state"] = {}
            overlay_payload["match_event"] = {}

        timeline_entry = {
            "timestamp": generated_at,
            "input_text": text,
            "effective_text": effective_text,
            "record_id": record["id"],
            "entities": record["entities"],
            "event_type": record["event_type"],
            "visual_type": intent["visual_type"],
            "visual_category": visual_plan["visual_category"],
            "template_name": visual_plan["template_name"],
            "placeholder_id": placeholder_card["id"],
            "headline": overlay_payload["headline"],
            "layout_mode": visual_plan["layout_mode"],
            "command_action": command.get("action", "auto_visual"),
            "data_source_label": overlay_payload.get("data_source", {}).get("label", "UNKNOWN"),
            "provider_used": overlay_payload.get("provider_used", ""),
            "active_topic_title": overlay_payload.get("active_topic", {}).get("title", overlay_payload.get("active_topic", {}).get("topic_title", "")),
        }

        return {
            "input_item": item,
            "record": record,
            "visual_intent": intent,
            "visual_plan": visual_plan,
            "visual_queries": queries,
            "overlay_payload": overlay_payload,
            "timeline_entry": timeline_entry,
            "command": command,
            "assets": assets,
            "memory_state": memory_before,
            "producer_brain": producer_state,
        }

    def _sanitize_visible_assets(self, assets: dict[str, Any]) -> dict[str, Any]:
        sanitized = deepcopy(assets)
        for key in ("image", "badge", "flag", "logo", "thumbnail", "player_image", "team_badge", "article_thumbnail"):
            value = str(sanitized.get(key, "") or "")
            if self._is_placeholder_asset(value):
                sanitized[key] = ""
        comparison_assets = []
        for item in list(sanitized.get("comparison_assets", [])):
            cleaned = deepcopy(item)
            for key in ("image", "badge", "flag", "logo", "thumbnail", "player_image", "team_badge", "article_thumbnail"):
                value = str(cleaned.get(key, "") or "")
                if self._is_placeholder_asset(value):
                    cleaned[key] = ""
            comparison_assets.append(cleaned)
        if comparison_assets:
            sanitized["comparison_assets"] = comparison_assets
        return sanitized

    def _is_placeholder_asset(self, value: str) -> bool:
        lowered = value.lower()
        if not lowered:
            return False
        if "/placeholder/" in lowered:
            return True
        name = lowered.rsplit("/", 1)[-1]
        return name.startswith("generic-") or "placeholder" in name

    def _strict_source_mode_enabled(self) -> bool:
        value = (os.getenv("STRICT_SOURCE_MODE", "false") or "false").strip().lower()
        return value not in {"0", "false", "off", "no"}

    def _strict_source_block(
        self,
        *,
        result: dict[str, Any],
        resolved_data: dict[str, Any],
        command: dict[str, Any],
        memory_state: dict[str, Any],
        text: str,
        effective_text: str,
    ) -> dict[str, Any] | None:
        if not self._strict_source_mode_enabled():
            return None

        overlay = result.get("overlay_payload", {})
        current_card = overlay.get("current_card", {})
        if overlay.get("visual_category") == "notice":
            return None
        source = dict(current_card.get("data_source", {}))
        label = str(source.get("label", "UNKNOWN") or "UNKNOWN")
        action = command.get("action", "")
        topic_type = overlay.get("active_topic", {}).get("topic_type", "")
        fallback_chain = deepcopy(current_card.get("fallback_chain", overlay.get("fallback_chain", [])))
        previous_overlay = deepcopy(memory_state.get("current_visual", {}))
        previous_source = dict(previous_overlay.get("data_source", {}))
        same_topic = (
            previous_overlay.get("active_topic", {}).get("title", previous_overlay.get("active_topic", {}).get("topic_title", ""))
            == overlay.get("active_topic", {}).get("title", overlay.get("active_topic", {}).get("topic_title", ""))
        )

        reason = ""
        blocked_label = label

        if label not in STRICT_SOURCE_ALLOWED_LABELS:
            reason = "No reliable source-backed update found."
        elif label == "UNKNOWN":
            reason = "No reliable source-backed update found."
        elif label == "SNAPSHOT":
            reason = "Snapshot data is blocked in strict mode."
        elif label == "CACHE":
            reason = self._strict_cache_reason(source, current_card)
        elif label == "RSS":
            reason = self._strict_rss_reason(action, resolved_data)

        image_reason = self._strict_image_reason(
            overlay=overlay,
            current_card=current_card,
        )
        if not reason and image_reason:
            reason = image_reason

        if not reason and topic_type == "sports_match" and action in {"show_match", "show_score", "show_match_stats", "show_key_events", "show_momentum", "show_lineup", "show_changes", "refresh_match"}:
            if label not in {"LIVE DATA", "CACHE"}:
                reason = "No reliable live match data found."
            elif label == "CACHE" and source.get("origin_label") not in {"LIVE DATA", "RSS"}:
                reason = "No reliable live match data found."

        if not reason and previous_source.get("label") == "LIVE DATA" and same_topic and action not in STRICT_SOURCE_ALLOWED_ACTIONS:
            if label in {"RSS", "SNAPSHOT", "UNKNOWN"}:
                reason = "Strict mode blocked a downgrade from live data."
            elif label == "CACHE" and source.get("origin_label") not in {"LIVE DATA"}:
                reason = "Strict mode blocked a downgrade from live data."

        if not reason:
            return None

        blocked = deepcopy(result)
        blocked["attempted_overlay_payload"] = deepcopy(result.get("overlay_payload", {}))
        blocked["skip_overlay_update"] = True
        blocked["skip_history"] = True
        blocked["status_message"] = (
            "No reliable source-backed people found."
            if action == "show_people"
            else "No reliable source-backed update found."
        )
        blocked["strict_source_notice"] = {
            "blocked": True,
            "strict_source_mode": True,
            "reason": reason,
            "blocked_source_label": blocked_label,
            "blocked_image_source": deepcopy(current_card.get("image_source", {})),
            "provider_used": current_card.get("provider_used", overlay.get("provider_used", "")),
            "fallback_chain": fallback_chain,
            "previous_overlay_preserved": bool(previous_overlay),
        }
        blocked["timeline_entry"]["blocked_by_source_policy"] = True
        blocked["timeline_entry"]["blocked_reason"] = reason
        blocked["timeline_entry"]["data_source_label"] = blocked_label
        blocked["timeline_entry"]["provider_used"] = current_card.get("provider_used", overlay.get("provider_used", ""))
        blocked["producer_brain"] = {
            **blocked.get("producer_brain", {}),
            "decision": "keep_current",
            "reason": reason,
        }

        if previous_overlay:
            blocked["overlay_payload"] = deepcopy(previous_overlay)
            blocked["overlay_payload"]["generated_at"] = self._now_iso()
        else:
            blocked["overlay_payload"] = {
                "generated_at": self._now_iso(),
                "headline": "",
                "subheadline": "",
                "layout_mode": "top_left_card",
                "visual_category": "",
                "card": {},
                "record": {},
                "visual_queries": [],
                "active_topic": deepcopy(result.get("overlay_payload", {}).get("active_topic", {})),
                "current_card": {},
            }
        blocked["overlay_payload"]["source_strict_mode"] = True
        blocked["overlay_payload"]["source_strict_blocked"] = True
        blocked["overlay_payload"]["blocked_reason"] = reason
        blocked["overlay_payload"]["last_failed_source_attempt"] = deepcopy(blocked["strict_source_notice"])
        return blocked

    def _strict_cache_reason(self, source: dict[str, Any], current_card: dict[str, Any]) -> str:
        timestamp = str(source.get("timestamp") or current_card.get("last_updated") or "")
        if not timestamp:
            return "Cached result is missing a timestamp."
        parsed = parse_datetime(timestamp)
        if parsed is None:
            return "Cached result timestamp is invalid."
        if datetime.now(timezone.utc) - parsed.astimezone(timezone.utc) > timedelta(minutes=15):
            return "Cached result is too old for strict mode."
        if source.get("origin_label") in {"SNAPSHOT", "UNKNOWN", "LOCAL"}:
            return f"Cached {source.get('origin_label', 'UNKNOWN')} result is blocked in strict mode."
        return ""

    def _strict_rss_reason(self, action: str, resolved_data: dict[str, Any]) -> str:
        article = dict(resolved_data.get("article", {}))
        stories = list(resolved_data.get("stories", []))
        urls = [str(item.get("url", "") or "").strip() for item in stories if str(item.get("url", "") or "").strip()]
        article_url = str(article.get("url", "") or "").strip()
        if article_url:
            urls.insert(0, article_url)
        if not urls:
            return "RSS result is missing source URLs."
        if action in STRICT_SOURCE_RSS_ACTIONS and not urls:
            return "No reliable source-backed update found."
        return ""

    def _strict_image_reason(self, *, overlay: dict[str, Any], current_card: dict[str, Any]) -> str:
        image_source = dict(current_card.get("image_source", {}))
        if not image_source:
            return ""

        category = str(overlay.get("visual_category", "") or "")
        role = str(image_source.get("role", "image") or "image")
        local_path = str(image_source.get("local_path", "") or "")
        image_url = str(image_source.get("image_url", "") or "")
        source_url = str(image_source.get("source_url", "") or "")
        source_name = str(image_source.get("source_name", "") or "")
        license_label = str(image_source.get("license_label", "") or "")
        provider_used = str(image_source.get("provider_used", "") or "")
        article_url = str(image_source.get("article_url", "") or "")
        data_source = str(image_source.get("data_source", current_card.get("data_source", {}).get("label", "")) or "")
        is_placeholder = bool(image_source.get("is_placeholder", False))

        if not local_path and not image_url:
            return ""
        if is_placeholder:
            return f"Placeholder image for {role} is blocked in strict mode."
        if data_source == "CACHE" or provider_used == "decision_cache":
            if not source_url or not (source_name or license_label):
                return f"Cached image for {role} is missing source provenance."
            return ""
        if local_path:
            return ""
        if provider_used == "api_football":
            if not source_url:
                return f"Provider image for {role} is missing a source URL."
            return ""
        if role == "article_thumbnail" or category == "article":
            if not article_url:
                return "Article thumbnail is blocked without a real article URL."
        if "wikimedia.org" in source_url or "commons.wikimedia.org" in source_url:
            if not license_label:
                return f"Wikimedia image for {role} is missing license metadata."
            return ""
        if not source_url:
            return f"Image for {role} is missing a source URL."
        if not (source_name or license_label):
            return f"Image for {role} is missing source or license metadata."
        return ""

    def _remember_blocked_topic(self, result: dict[str, Any]) -> None:
        attempted = result.get("attempted_overlay_payload", {})
        active_topic = attempted.get("active_topic")
        if active_topic:
            self.memory.active_topic = deepcopy(active_topic)

    def _current_card_metadata(
        self,
        visual_plan: dict[str, Any],
        assets: dict[str, Any],
        resolved_data: dict[str, Any],
    ) -> dict[str, Any]:
        metadata = assets.get("metadata", {})
        data_source = deepcopy(metadata.get("data_source", {}))
        provider_used = metadata.get("provider_used", "")
        fallback_chain = deepcopy(metadata.get("fallback_chain", []))
        last_updated = metadata.get("data_timestamp", "")
        category = visual_plan.get("visual_category", "")
        stories = list(resolved_data.get("stories", []))

        if category in {"article", "timeline", "comparison"} and stories:
            first_story = next(
                (story for story in stories if str(story.get("url", "") or "").strip()),
                stories[0],
            )
            if resolved_data.get("data_source", {}).get("label") == "CACHE":
                data_source = {
                    "kind": "cache",
                    "label": "CACHE",
                    "origin_label": str(resolved_data.get("data_source", {}).get("origin_label", "RSS") or "RSS"),
                    "provider": "resolver_cache",
                    "timestamp": (
                        str(first_story.get("timestamp", "") or "")
                        or str(resolved_data.get("data_timestamp", "") or "")
                        or str(resolved_data.get("cached_at", "") or "")
                        or str(resolved_data.get("resolved_at", "") or "")
                    ),
                    "is_live": False,
                    "is_stale": True,
                    "url": str(first_story.get("url", "") or ""),
                }
                provider_used = "resolver_cache"
                last_updated = str(
                    data_source.get("timestamp", "")
                    or resolved_data.get("cached_at", "")
                    or resolved_data.get("resolved_at", "")
                )
            else:
                data_source = {
                    "kind": "rss",
                    "label": "RSS",
                    "provider": "rss_fetcher",
                    "timestamp": str(first_story.get("timestamp", "") or ""),
                    "is_live": False,
                    "is_stale": True,
                    "url": str(first_story.get("url", "") or ""),
                }
                provider_used = "rss_fetcher"
                last_updated = data_source.get("timestamp", "")
        elif category == "article" and resolved_data.get("article"):
            article = resolved_data.get("article", {})
            data_source = {
                "kind": "rss",
                "label": "RSS",
                "provider": resolved_data.get("provider_used", metadata.get("provider_used", "rss_articles")),
                "timestamp": str(article.get("publish_time", "") or article.get("updated_at", "") or ""),
                "is_live": False,
                "is_stale": True,
                "url": str(article.get("url", "") or ""),
            }
            provider_used = data_source["provider"]
            last_updated = data_source["timestamp"]

        return {
            "data_source": data_source,
            "provider_used": provider_used,
            "fallback_chain": fallback_chain,
            "last_updated": last_updated,
            "cached_at": str(resolved_data.get("cached_at", "") or ""),
            "resolved_at": str(resolved_data.get("resolved_at", "") or ""),
            "source_urls": [
                str(story.get("url", "") or "").strip()
                for story in stories
                if str(story.get("url", "") or "").strip()
            ],
            "image_source": deepcopy(metadata.get("image_source", {})),
            "image_sources": deepcopy(metadata.get("image_sources", [])),
            "article_url": str(metadata.get("article_url", "") or ""),
        }

    def _apply_cache_source(self, result: dict[str, Any]) -> None:
        overlay = result.get("overlay_payload", {})
        data_source = dict(overlay.get("data_source", {}))
        data_source.setdefault("origin_label", data_source.get("label", "UNKNOWN"))
        data_source["kind"] = "cache"
        data_source["label"] = "CACHE"
        data_source["provider"] = "decision_cache"
        data_source["is_live"] = False
        data_source["is_stale"] = True
        overlay["data_source"] = data_source
        overlay["provider_used"] = "decision_cache"
        overlay["is_live_data"] = False
        overlay["is_stale_data"] = True
        overlay["fallback_chain"] = [{"provider": "decision_cache", "status": "hit"}, *list(overlay.get("fallback_chain", []))]
        overlay["current_card"] = {
            "data_source": data_source,
            "provider_used": "decision_cache",
            "fallback_chain": list(overlay.get("fallback_chain", [])),
            "last_updated": overlay.get("data_timestamp", overlay.get("generated_at", self._now_iso())),
        }
        if overlay.get("card"):
            overlay["card"]["data_source"] = data_source
            overlay["card"]["source_label"] = "CACHE"
        if result.get("assets"):
            result["assets"].setdefault("metadata", {})
            result["assets"]["metadata"]["data_source"] = data_source
            result["assets"]["metadata"]["provider_used"] = "decision_cache"
            result["assets"]["metadata"]["is_live"] = False
            result["assets"]["metadata"]["is_stale"] = True
        if result.get("timeline_entry"):
            result["timeline_entry"]["data_source_label"] = "CACHE"
            result["timeline_entry"]["provider_used"] = "decision_cache"

    def _merge_resolved_entities(self, record: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> None:
        if not resolved_entities:
            return
        names = [item["name"] for item in resolved_entities]
        record["entities"] = names
        if not record.get("primary_subject"):
            record["primary_subject"] = names[0]
        if len(names) > 1:
            record["secondary_subject"] = names[1]
        primary_type = resolved_entities[0].get("entity_type", "")
        if primary_type in {"club", "country"}:
            record["club_or_team"] = names[0]
        if primary_type in {"player", "manager"}:
            record["player_or_manager"] = names[0]

    def _infer_entities(self, text: str) -> list[str]:
        lowered = text.lower()
        return [entity for key, entity in self.entity_lookup.items() if key in lowered][:4]

    def _infer_emotion(self, text: str) -> str:
        lowered = text.lower()
        for emotion, terms in EMOTION_HINTS.items():
            if any(term in lowered for term in terms):
                return emotion
        return "reaction"

    def _query_key(self, record: dict[str, Any], intent: dict[str, Any]) -> str:
        return "|".join(
            [
                str(record.get("title", "")).strip().lower(),
                str(intent.get("visual_type", "")).strip().lower(),
                ",".join(record.get("entities", [])),
            ]
        )
