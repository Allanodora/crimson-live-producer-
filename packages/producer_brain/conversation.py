from __future__ import annotations

from typing import Any


def resolve_conversation_context(
    text: str,
    memory_state: dict[str, Any],
    resolved_entities: list[dict[str, Any]],
) -> dict[str, Any]:
    lowered = " ".join(text.lower().strip().split())
    focus = infer_current_focus(memory_state, resolved_entities)
    active_entities = _active_entities(memory_state, resolved_entities)

    rewritten = text
    reference_kind = ""
    player = memory_state.get("current_player", "")
    team = memory_state.get("current_team", "") or memory_state.get("current_country", "")
    article = memory_state.get("current_article", "")
    comparison = memory_state.get("current_comparison", [])
    active_topic = memory_state.get("active_topic", {})
    topic_title = active_topic.get("title", active_topic.get("topic_title", ""))
    sports = active_topic.get("sports") or {}
    match_title = f"{sports.get('home_team', '')} vs {sports.get('away_team', '')}".strip(" vs ")

    if lowered.startswith(("show him", "pull up him", "show her", "pull up her")) or " this player" in f" {lowered}" or " that player" in f" {lowered}":
        if player:
            rewritten = f"Pull up {player}"
            reference_kind = "player"
    elif lowered.startswith(("show them", "pull up them")):
        if len(comparison) >= 2:
            rewritten = f"Compare {comparison[0]} and {comparison[1]}"
            reference_kind = "comparison"
        elif team:
            rewritten = f"Pull up {team}"
            reference_kind = "team"
    elif lowered.startswith("compare them"):
        if len(comparison) >= 2:
            rewritten = f"Compare {comparison[0]} and {comparison[1]}"
            reference_kind = "comparison"
    elif "that article" in lowered or lowered.startswith("show article") or lowered == "article":
        if article:
            rewritten = f"Pull up article about {article}"
            reference_kind = "article"
    elif lowered.startswith("the coach") or lowered.endswith(" the coach") or "show the coach" in lowered:
        if team:
            rewritten = f"Pull up {team} coach"
            reference_kind = "coach"
    elif lowered in {"stats", "show stats"} and team:
        rewritten = f"Show {team} stats"
        reference_kind = "stats"
    elif lowered in {"show score", "show match"} and match_title:
        rewritten = f"Show score for {match_title}"
        reference_kind = "match"
    elif lowered in {"show latest", "show context", "show topic"} and topic_title:
        rewritten = f"Show topic {topic_title}"
        reference_kind = "topic"
    elif lowered in {"quote", "show quote"} and player:
        rewritten = f"What did {player} say?"
        reference_kind = "quote"
    elif lowered in {"standings", "show standings", "table"} and team:
        rewritten = f"Show standings for {team}"
        reference_kind = "standings"
    elif lowered in {"lineup", "show lineup"} and team:
        rewritten = f"Show lineup for {team}"
        reference_kind = "lineup"
    elif "they" in lowered and not resolved_entities:
        if team:
            rewritten = _replace_first(text, "they", team)
            reference_kind = "team_context"

    return {
        "effective_text": rewritten,
        "reference_kind": reference_kind,
        "current_focus": focus,
        "active_entities": active_entities,
    }


def infer_current_focus(memory_state: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> str:
    if resolved_entities:
        return resolved_entities[0].get("name", "")
    if memory_state.get("current_player"):
        return memory_state["current_player"]
    if memory_state.get("current_article"):
        return memory_state["current_article"]
    if memory_state.get("active_topic", {}).get("title") or memory_state.get("active_topic", {}).get("topic_title"):
        return memory_state["active_topic"].get("title") or memory_state["active_topic"]["topic_title"]
    if memory_state.get("current_comparison"):
        return " vs ".join(memory_state["current_comparison"][:2])
    if memory_state.get("current_team"):
        return memory_state["current_team"]
    if memory_state.get("current_topic"):
        return memory_state["current_topic"]
    return ""


def _active_entities(memory_state: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> list[str]:
    names = [entity.get("name", "") for entity in resolved_entities if entity.get("name")]
    if not names:
        names = [
            memory_state.get("current_player", ""),
            memory_state.get("current_team", ""),
            memory_state.get("current_country", ""),
            memory_state.get("current_article", ""),
        ]
    if memory_state.get("current_comparison"):
        names.extend(memory_state["current_comparison"][:2])
    return [name for index, name in enumerate(names) if name and name not in names[:index]]


def _replace_first(text: str, needle: str, replacement: str) -> str:
    lowered = text.lower()
    start = lowered.find(needle)
    if start < 0:
        return text
    end = start + len(needle)
    return f"{text[:start]}{replacement}{text[end:]}"
