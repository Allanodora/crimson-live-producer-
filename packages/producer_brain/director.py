from __future__ import annotations

from time import perf_counter
from typing import Any

from .attention import compute_attention_scores
from .conversation import resolve_conversation_context
from .decision import choose_visual_action


def prepare_conversation(
    text: str,
    memory_state: dict[str, Any],
    resolved_entities: list[dict[str, Any]],
) -> dict[str, Any]:
    return resolve_conversation_context(text, memory_state, resolved_entities)


def direct_visual_decision(
    *,
    text: str,
    visual_plan: dict[str, Any],
    resolved_entities: list[dict[str, Any]],
    memory_state: dict[str, Any],
    command: dict[str, Any],
    current_visual: dict[str, Any],
    last_visual_change_ms: float,
    live_event: dict[str, Any] | None = None,
    clock: callable = perf_counter,
) -> dict[str, Any]:
    now_ms = clock() * 1000
    attention = compute_attention_scores(text, visual_plan, resolved_entities, memory_state, live_event=live_event)
    decision = choose_visual_action(
        attention,
        visual_plan,
        command,
        current_visual,
        now_ms,
        last_visual_change_ms,
        live_event=live_event,
    )
    return {
        **decision,
        "current_focus": resolve_conversation_context(text, memory_state, resolved_entities)["current_focus"],
        "evaluated_at_ms": round(now_ms, 1),
    }
