from __future__ import annotations

from typing import Any


QUOTE_TERMS = ("what did", "quote", "said", "say", "statement", "reaction quote")
STAT_TERMS = ("stats", "stat", "numbers", "ranking", "record", "table", "standings", "xg")
ARTICLE_TERMS = ("article", "source", "report", "story", "piece", "write-up")
COMPARISON_TERMS = ("compare", "versus", "vs", "better than")
LINEUP_TERMS = ("lineup", "starting xi", "formation")
FIXTURE_TERMS = ("fixture", "when do they play", "next match")
HISTORY_TERMS = ("history", "previously", "before", "last time")
TRANSFER_TERMS = ("transfer", "deal", "bid", "signing")
INJURY_TERMS = ("injury", "injured", "fitness")
QUOTE_LAYOUTS = {"quote": "top_left_card"}


def _subject(text: str, entities: list[dict[str, Any]]) -> str:
    names = [entity.get("name", "") for entity in entities if entity.get("name")]
    if len(names) >= 2:
        return " vs ".join(names[:2])
    if names:
        return names[0]
    return text.strip().rstrip("?")


def _template_name(category: str, entities: list[dict[str, Any]]) -> str:
    if category == "comparison":
        return "comparison_card"
    if category == "quote":
        return "quote_card"
    if category == "stat":
        return "stats_card"
    if category == "article":
        return "article_card"
    if category == "timeline":
        return "timeline_card"
    if category == "fixture":
        return "fixture_card"
    if category == "standings":
        return "standings_card"
    if category == "lineup":
        return "formation_card"
    if entities:
        entity_type = entities[0].get("entity_type", "")
        if entity_type == "player":
            return "player_card"
        if entity_type in {"club", "country"}:
            return "team_card" if entity_type == "club" else "country_card"
        if entity_type == "competition":
            return "competition_card"
    return "topic_card"


def _required_assets(template_name: str, entities: list[dict[str, Any]]) -> list[str]:
    requirements = {
        "player_card": ["image", "flag", "thumbnail"],
        "team_card": ["logo", "badge", "thumbnail"],
        "country_card": ["flag", "badge", "thumbnail"],
        "competition_card": ["logo", "badge"],
        "quote_card": ["image", "thumbnail"],
        "stats_card": ["logo", "flag"],
        "comparison_card": ["logo", "flag", "thumbnail"],
        "article_card": ["thumbnail", "logo"],
        "timeline_card": ["thumbnail"],
        "fixture_card": ["logo", "badge"],
        "formation_card": ["badge", "thumbnail"],
        "standings_card": ["logo", "badge"],
        "topic_card": ["thumbnail"],
    }
    required = requirements.get(template_name, ["thumbnail"])
    if len(entities) >= 2 and "comparison_card" != template_name:
        required = [*required, "thumbnail"]
    return required


def _queries(text: str, subject: str, category: str, template_name: str) -> list[str]:
    base = subject or text.strip()
    queries = [base]
    suffix = {
        "quote": ["quote", "said"],
        "stat": ["stats", "record"],
        "article": ["article", "report"],
        "comparison": ["comparison", "vs analysis"],
        "fixture": ["fixture", "next match"],
        "lineup": ["lineup", "formation"],
        "standings": ["standings", "table"],
        "timeline": ["timeline", "history"],
    }.get(category, [template_name.replace("_", " ")])
    queries.extend(f"{base} {item}" for item in suffix)
    seen: set[str] = set()
    deduped: list[str] = []
    for query in queries:
        normalized = query.strip().lower()
        if normalized and normalized not in seen:
            seen.add(normalized)
            deduped.append(query.strip())
    return deduped[:4]


def build_visual_plan(
    text: str,
    record: dict[str, Any],
    resolved_entities: list[dict[str, Any]] | None = None,
    command: dict[str, Any] | None = None,
    memory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    lowered = text.lower().strip()
    entities = resolved_entities or [{"name": item, "entity_type": "unknown"} for item in (record.get("entities") or [])]
    subject = _subject(text, entities)
    layout_mode = command.get("layout_mode") if command else ""
    priority = "normal"

    if command and command.get("action") == "compare_context":
        category = "comparison"
        reason = "Natural command asked to compare the current context."
        confidence = 0.95
    elif command and command.get("action") == "force_category":
        category = command.get("target", "topic_card")
        reason = f"Natural command explicitly asked for a {category.replace('_', ' ')} view."
        confidence = 0.95
    elif command and command.get("target") == "standings_card":
        category = "standings"
        reason = "Natural command explicitly asked for standings."
        confidence = 0.97
    elif command and command.get("target") == "lineup_card":
        category = "lineup"
        reason = "Natural command explicitly asked for a lineup."
        confidence = 0.97
    elif any(term in lowered for term in QUOTE_TERMS):
        category = "quote"
        reason = "Sentence asks for what someone said."
        confidence = 0.93
    elif any(term in lowered for term in STAT_TERMS):
        category = "stat"
        reason = "Sentence asks for stats, numbers, or rankings."
        confidence = 0.92
    elif any(term in lowered for term in ARTICLE_TERMS):
        category = "article"
        reason = "Sentence explicitly asks for an article or source."
        confidence = 0.9
    elif len(entities) >= 2 and any(term in lowered for term in COMPARISON_TERMS):
        category = "comparison"
        reason = "Sentence compares two subjects."
        confidence = 0.94
    elif any(term in lowered for term in LINEUP_TERMS):
        category = "lineup"
        reason = "Sentence asks for lineup or formation context."
        confidence = 0.88
    elif any(term in lowered for term in FIXTURE_TERMS):
        category = "fixture"
        reason = "Sentence asks for fixture context."
        confidence = 0.87
    elif any(term in lowered for term in HISTORY_TERMS):
        category = "timeline"
        reason = "Sentence asks for historical sequence or timeline context."
        confidence = 0.84
    elif any(term in lowered for term in TRANSFER_TERMS):
        category = "article"
        reason = "Transfer talk works best as a source-led or article visual first."
        confidence = 0.8
        priority = "high"
    elif any(term in lowered for term in INJURY_TERMS):
        category = "stat"
        reason = "Injury talk benefits from a compact stats or status card first."
        confidence = 0.79
    elif entities:
        entity_type = entities[0].get("entity_type")
        category = "topic_card"
        reason = f"Sentence centers on a known {entity_type or 'entity'}."
        confidence = 0.86
    else:
        category = "topic_card"
        reason = "Sentence is a general talking point without a stronger visual cue."
        confidence = 0.7

    template_name = _template_name(category, entities)
    if not layout_mode:
        layout_mode = "side_card" if category == "comparison" else "top_left_card"
    display_text = {
        "quote": f"Quote focus: {subject}",
        "stat": f"Stat check: {subject}",
        "article": f"Source card: {subject}",
        "comparison": f"Comparison: {subject}",
        "timeline": f"Timeline: {subject}",
        "fixture": f"Fixture: {subject}",
        "lineup": f"Lineup: {subject}",
        "standings": f"Standings: {subject}",
    }.get(category, f"{subject} visual")

    if command and command.get("action") in {"history_back", "history_forward"}:
        priority = "urgent"
    elif category in {"quote", "stat", "comparison", "article"}:
        priority = "high"

    return {
        "layout_mode": layout_mode,
        "visual_category": category,
        "template_name": template_name,
        "subject": subject,
        "reason": reason,
        "suggested_queries": _queries(text, subject, category, template_name),
        "display_text": display_text,
        "confidence": confidence,
        "required_assets": _required_assets(template_name, entities),
        "priority": priority,
        "detected_entities": entities,
        "memory_topic": (memory or {}).get("current_topic", ""),
    }
