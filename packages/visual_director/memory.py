from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConversationMemory:
    current_topic: str = ""
    previous_topics: list[str] = field(default_factory=list)
    mentioned_entities: list[dict[str, Any]] = field(default_factory=list)
    current_player: str = ""
    current_team: str = ""
    current_country: str = ""
    current_competition: str = ""
    current_article: str = ""
    current_comparison: list[str] = field(default_factory=list)
    active_topic: dict[str, Any] = field(default_factory=dict)
    current_visual: dict[str, Any] = field(default_factory=dict)
    visual_history: list[dict[str, Any]] = field(default_factory=list)
    history_index: int = -1
    command_log: list[dict[str, Any]] = field(default_factory=list)

    def snapshot(self) -> dict[str, Any]:
        return {
            "current_topic": self.current_topic,
            "previous_topics": list(self.previous_topics[-8:]),
            "mentioned_entities": deepcopy(self.mentioned_entities[-8:]),
            "current_player": self.current_player,
            "current_team": self.current_team,
            "current_country": self.current_country,
            "current_competition": self.current_competition,
            "current_article": self.current_article,
            "current_comparison": list(self.current_comparison),
            "active_topic": deepcopy(self.active_topic),
            "current_visual": deepcopy(self.current_visual),
            "command_log": deepcopy(self.command_log[-12:]),
            "history_depth": len(self.visual_history),
            "history_index": self.history_index,
        }

    def log_command(self, command: dict[str, Any], raw_text: str) -> None:
        self.command_log.append(
            {
                "raw_text": raw_text,
                "action": command.get("action", "auto_visual"),
                "target": command.get("target", ""),
                "layout_mode": command.get("layout_mode", ""),
            }
        )
        self.command_log = self.command_log[-24:]

    def apply_result(self, result: dict[str, Any]) -> None:
        overlay = deepcopy(result["overlay_payload"])
        visual_plan = result.get("visual_plan", {})
        assets = overlay.get("assets", {})
        new_active_topic = deepcopy(overlay.get("active_topic", self.active_topic))
        old_title = self.active_topic.get("title") or self.active_topic.get("topic_title")
        new_title = new_active_topic.get("title") or new_active_topic.get("topic_title")
        if new_title and new_title != old_title:
            self._reset_topic_scoped_state()

        topic = visual_plan.get("subject") or overlay.get("headline", "")
        if topic and topic != self.current_topic:
            if self.current_topic:
                self.previous_topics.append(self.current_topic)
            self.current_topic = topic
            self.previous_topics = self.previous_topics[-24:]

        entities = assets.get("resolved_entities", [])
        if entities:
            self.mentioned_entities.extend(deepcopy(entities))
            self.mentioned_entities = self.mentioned_entities[-24:]

        for entity in entities:
            entity_type = entity.get("entity_type")
            name = entity.get("name", "")
            if entity_type == "player":
                self.current_player = name
            elif entity_type == "manager":
                self.current_player = name
            elif entity_type == "club":
                self.current_team = name
            elif entity_type == "country":
                self.current_country = name
                if not self.current_team:
                    self.current_team = name
            elif entity_type == "competition":
                self.current_competition = name

        if visual_plan.get("template_name") == "article_card":
            self.current_article = topic
        if visual_plan.get("visual_category") == "comparison":
            self.current_comparison = [item.get("name", "") for item in entities[:2] if item.get("name")]

        self.active_topic = new_active_topic

        self.current_visual = overlay
        if not result.get("skip_history"):
            self.visual_history.append(deepcopy(overlay))
            self.visual_history = self.visual_history[-48:]
            self.history_index = len(self.visual_history) - 1

    def _reset_topic_scoped_state(self) -> None:
        self.current_player = ""
        self.current_team = ""
        self.current_country = ""
        self.current_competition = ""
        self.current_article = ""
        self.current_comparison = []
        self.mentioned_entities = []

    def observe_text(self, text: str, resolved_entities: list[dict[str, Any]]) -> None:
        topic = " ".join(str(text or "").strip().split())
        if topic:
            self.current_topic = topic
        if resolved_entities:
            self.mentioned_entities.extend(deepcopy(resolved_entities))
            self.mentioned_entities = self.mentioned_entities[-24:]
        for entity in resolved_entities:
            entity_type = entity.get("entity_type")
            name = entity.get("name", "")
            if entity_type in {"player", "manager"} and name:
                self.current_player = name
            elif entity_type == "club" and name:
                self.current_team = name
            elif entity_type == "country" and name:
                self.current_country = name
                if not self.current_team:
                    self.current_team = name
            elif entity_type == "competition" and name:
                self.current_competition = name

    def restore_relative(self, offset: int) -> dict[str, Any] | None:
        if not self.visual_history:
            return None
        target_index = self.history_index + offset
        if target_index < 0 or target_index >= len(self.visual_history):
            return None
        self.history_index = target_index
        self.current_visual = deepcopy(self.visual_history[target_index])
        return deepcopy(self.current_visual)
