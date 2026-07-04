from __future__ import annotations

from typing import Any, Callable

from .director import direct_visual_decision, prepare_conversation


class ProducerBrain:
    def __init__(self, clock: Callable[[], float]) -> None:
        self.clock = clock
        self.current_topic = ""
        self.previous_topic = ""
        self.active_entities: list[str] = []
        self.active_match = ""
        self.active_article = ""
        self.active_player = ""
        self.active_comparison: list[str] = []
        self.current_focus = ""
        self.last_visual_change_ms = 0.0
        self.previous_visual: dict[str, Any] = {}
        self._active_topic_title = ""

    def prepare(
        self,
        text: str,
        memory_state: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return prepare_conversation(text, memory_state, resolved_entities)

    def decide(
        self,
        *,
        text: str,
        visual_plan: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
        memory_state: dict[str, Any],
        command: dict[str, Any],
        current_visual: dict[str, Any],
        live_event: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        decision = direct_visual_decision(
            text=text,
            visual_plan=visual_plan,
            resolved_entities=resolved_entities,
            memory_state=memory_state,
            command=command,
            current_visual=current_visual,
            last_visual_change_ms=self.last_visual_change_ms,
            live_event=live_event,
            clock=self.clock,
        )
        self.current_focus = decision.get("current_focus", "") or self.current_focus
        return decision

    def note_visual_change(self, result: dict[str, Any]) -> None:
        memory_state = result.get("memory_state", {})
        visual_plan = result.get("visual_plan", {})
        overlay = result.get("overlay_payload", {})

        new_active_topic = overlay.get("active_topic", {}) or {}
        new_title = new_active_topic.get("title") or new_active_topic.get("topic_title")
        if new_title and new_title != self._active_topic_title:
            self.active_article = ""
            self.active_player = ""
            self.active_comparison = []
            self.active_match = ""
        if new_title:
            self._active_topic_title = new_title

        self.previous_topic = self.current_topic
        self.current_topic = visual_plan.get("subject", "") or memory_state.get("current_topic", self.current_topic)
        self.active_entities = [entity.get("name", "") for entity in result.get("assets", {}).get("resolved_entities", []) if entity.get("name")]
        self.active_article = memory_state.get("current_article", self.active_article)
        self.active_player = memory_state.get("current_player", self.active_player)
        self.active_comparison = list(memory_state.get("current_comparison", self.active_comparison))
        self.active_match = result.get("overlay_payload", {}).get("match_state", {}).get("score", self.active_match)
        self.previous_visual = result.get("overlay_payload", {})
        self.last_visual_change_ms = self.clock() * 1000

    def snapshot(self) -> dict[str, Any]:
        return {
            "current_topic": self.current_topic,
            "previous_topic": self.previous_topic,
            "active_entities": list(self.active_entities),
            "active_match": self.active_match,
            "active_article": self.active_article,
            "active_player": self.active_player,
            "active_comparison": list(self.active_comparison),
            "current_focus": self.current_focus,
            "last_visual_change_ms": round(self.last_visual_change_ms, 1),
        }
