from __future__ import annotations

from typing import Any


HIGH_PRIORITY_EVENTS = {"goal", "red", "breaking_news"}
MEDIUM_PRIORITY_CATEGORIES = {"stat", "quote", "article", "comparison", "standings", "fixture", "lineup"}


def compute_attention_scores(
    text: str,
    visual_plan: dict[str, Any],
    resolved_entities: list[dict[str, Any]],
    memory_state: dict[str, Any],
    live_event: dict[str, Any] | None = None,
) -> dict[str, Any]:
    lowered = text.lower()
    subject = visual_plan.get("subject", "")
    current_topic = memory_state.get("current_topic", "")
    event_type = (live_event or {}).get("event_type", "")
    visual_category = visual_plan.get("visual_category", "")

    topic_score = 0.85 if subject else 0.45
    entity_score = min(1.0, 0.35 + (0.2 * len(resolved_entities))) if resolved_entities else 0.15

    if subject and current_topic and subject.lower() == current_topic.lower():
        novelty_score = 0.2
    elif resolved_entities:
        prior_names = {item.get("name", "").lower() for item in memory_state.get("mentioned_entities", [])}
        novelty_score = 0.35 if any(entity.get("name", "").lower() in prior_names for entity in resolved_entities) else 0.82
    else:
        novelty_score = 0.55 if subject and current_topic and subject.lower() != current_topic.lower() else 0.32

    importance_score = _importance_score(visual_category, lowered, event_type)
    urgency_score = _urgency_score(lowered, event_type)
    visual_change_score = round(
        (topic_score * 0.14)
        + (entity_score * 0.18)
        + (novelty_score * 0.2)
        + (importance_score * 0.24)
        + (urgency_score * 0.24),
        3,
    )

    return {
        "topic_score": round(topic_score, 3),
        "entity_score": round(entity_score, 3),
        "novelty_score": round(novelty_score, 3),
        "importance_score": round(importance_score, 3),
        "urgency_score": round(urgency_score, 3),
        "visual_change_score": visual_change_score,
        "priority_band": _priority_band(visual_category, event_type),
    }


def _importance_score(visual_category: str, lowered: str, event_type: str) -> float:
    if event_type in HIGH_PRIORITY_EVENTS:
        return 1.0
    if visual_category in MEDIUM_PRIORITY_CATEGORIES:
        return 0.76
    if any(token in lowered for token in ("goal", "red card", "breaking", "urgent")):
        return 0.98
    if any(token in lowered for token in ("stats", "ranking", "record", "quote", "article", "compare")):
        return 0.78
    return 0.42


def _urgency_score(lowered: str, event_type: str) -> float:
    if event_type in {"goal", "red"}:
        return 1.0
    if event_type in {"substitution", "penalty", "var", "injury", "yellow"}:
        return 0.82
    if "breaking" in lowered:
        return 0.96
    if any(token in lowered for token in ("now", "live", "just", "immediately")):
        return 0.74
    return 0.3


def _priority_band(visual_category: str, event_type: str) -> str:
    if event_type in HIGH_PRIORITY_EVENTS:
        return "critical"
    if visual_category in MEDIUM_PRIORITY_CATEGORIES or event_type in {"substitution", "yellow", "penalty", "var", "injury"}:
        return "important"
    return "commentary"
