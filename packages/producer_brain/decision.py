from __future__ import annotations

from typing import Any


CRITICAL_EVENT_TYPES = {"goal", "red"}
COOLDOWN_MS = 4200.0
DIRECT_COMMAND_ACTIONS = {
    "start_match",
    "show_match",
    "show_score",
    "show_match_stats",
    "show_key_events",
    "show_momentum",
    "show_changes",
    "refresh_match",
    "compare_match_role",
    "start_topic",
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


def choose_visual_action(
    attention: dict[str, Any],
    visual_plan: dict[str, Any],
    command: dict[str, Any],
    current_visual: dict[str, Any],
    now_ms: float,
    last_visual_change_ms: float,
    live_event: dict[str, Any] | None = None,
) -> dict[str, Any]:
    event_type = (live_event or {}).get("event_type", "")
    current_plan = current_visual.get("visual_plan", {}) if current_visual else {}
    current_category = current_visual.get("visual_category", current_plan.get("visual_category", ""))
    candidate_category = visual_plan.get("visual_category", "")
    current_subject = current_visual.get("subject", current_plan.get("subject", ""))
    candidate_subject = visual_plan.get("subject", "")
    same_visual = (
        current_category == candidate_category
        and bool(current_category)
        and current_subject.lower() == candidate_subject.lower()
    )
    cooldown_remaining_ms = max(0.0, COOLDOWN_MS - max(0.0, now_ms - last_visual_change_ms))
    action = command.get("action", "auto_visual")

    if not current_visual:
        return _decision("show_new_card", "No active overlay yet.", attention, visual_plan, 0.0)
    if event_type in CRITICAL_EVENT_TYPES:
        return _decision("priority_override", f"Urgent {event_type} event overrides cooldown.", attention, visual_plan, cooldown_remaining_ms)
    if action in {"history_back", "history_forward", "relayout_current"}:
        return _decision("follow_command", "Direct producer command takes precedence.", attention, visual_plan, 0.0)
    if action in DIRECT_COMMAND_ACTIONS:
        return _decision("replace_visual", "Explicit topic command overrides cooldown.", attention, visual_plan, 0.0)
    if action in {"focus_current_player", "focus_subject", "show_current_article", "compare_context"}:
        return _decision("replace_visual", "Contextual producer command overrides cooldown.", attention, visual_plan, 0.0)
    if action == "force_template":
        return _decision("replace_visual", "Explicit producer request overrides cooldown.", attention, visual_plan, cooldown_remaining_ms)
    if action == "force_category" and attention["visual_change_score"] >= 0.35:
        return _decision("replace_visual", "Category request is strong enough to update the current card.", attention, visual_plan, cooldown_remaining_ms)
    if same_visual and attention["visual_change_score"] < 0.9:
        return _decision("keep_current", "Visual already matches the active focus.", attention, visual_plan, cooldown_remaining_ms)
    if action != "auto_visual" and current_subject and candidate_subject and current_subject.lower() == candidate_subject.lower() and current_category != candidate_category:
        return _decision("replace_visual", "Same subject, better card type for the current moment.", attention, visual_plan, cooldown_remaining_ms)
    if current_subject and candidate_subject and current_subject.lower() == candidate_subject.lower() and current_category in {"stat", "quote", "article"} and attention["priority_band"] == "commentary":
        return _decision("keep_current", "Stay on the stronger card while commentary remains on the same subject.", attention, visual_plan, cooldown_remaining_ms)
    if cooldown_remaining_ms > 0 and attention["priority_band"] == "commentary" and attention["visual_change_score"] < 0.72:
        return _decision("keep_current", "Cooldown active for low-priority commentary.", attention, visual_plan, cooldown_remaining_ms)
    if attention["visual_change_score"] < 0.48:
        return _decision("no_change", "Attention score too low to justify a switch.", attention, visual_plan, cooldown_remaining_ms)
    if event_type in {"substitution", "penalty", "var", "injury", "yellow"}:
        return _decision("temporary_visual", f"Temporary {event_type} card should appear.", attention, visual_plan, cooldown_remaining_ms)
    return _decision("replace_visual", "New focus is strong enough to justify a switch.", attention, visual_plan, cooldown_remaining_ms)


def _decision(
    decision: str,
    reason: str,
    attention: dict[str, Any],
    visual_plan: dict[str, Any],
    cooldown_remaining_ms: float,
) -> dict[str, Any]:
    return {
        "decision": decision,
        "reason": reason,
        "attention": attention,
        "attention_score": attention["visual_change_score"],
        "pending_visual": f"{visual_plan.get('visual_category', 'unknown')}:{visual_plan.get('subject', '')}".rstrip(":"),
        "cooldown_timer_ms": round(cooldown_remaining_ms, 1),
    }
