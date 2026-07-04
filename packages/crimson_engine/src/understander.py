from __future__ import annotations

import re
from typing import Any

from src.pipeline_utils import hashtagify, stable_record_id, strip_html


KNOWN_ENTITIES = [
    "Chelsea",
    "FIFA",
    "Premier League",
    "World Cup",
    "England",
    "Arsenal",
    "Manchester City",
    "Manchester United",
    "Liverpool",
    "Tottenham",
    "Barcelona",
    "Real Madrid",
    "PSG",
    "AC Milan",
    "Leicester",
    "Wolves",
    "England",
    "Argentina",
    "Uruguay",
    "Saudi Arabia",
]

TEAM_ENTITIES = {
    "Chelsea",
    "England",
    "Arsenal",
    "Manchester City",
    "Manchester United",
    "Liverpool",
    "Tottenham",
    "Barcelona",
    "Real Madrid",
    "PSG",
    "AC Milan",
    "Leicester",
    "Wolves",
    "Argentina",
    "Uruguay",
    "Saudi Arabia",
}
GENERIC_ENTITIES = {"FIFA", "Premier League", "World Cup"}
PLACEHOLDER_ENTITIES = {"Team", "Player", "Manager", "Fans"}
BAD_PERSON_TERMS = {
    "world cup",
    "premier league",
    "league one",
    "kansas city",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}

VAGUE_MARKERS = [
    "things to know",
    "round-up",
    "live blog",
    "live updates",
    "morning briefing",
    "quiz",
    "daily",
    "gossip",
    "live reaction",
    "key stats",
    "what's it really like",
    "what’s it really like",
]
TRANSFER_MARKERS = ["transfer", "rumour", "rumor", "linked", "interest", "bid", "talks", "set to sign", "move for"]
CONFIRMED_TRANSFER_MARKERS = [
    "announce signing",
    "announced the signing",
    "officially joined",
    "completes move",
    "completed move",
    "joins real madrid",
    "signing of",
]
CONTROVERSY_MARKERS = ["slammed", "backlash", "controversy", "controversial", "blame", "charged", "accused", "statement"]
REPEAT_MARKERS = ["again", "another", "repeat", "same old", "still", "once more", "not doing this again"]
BACKFIRE_MARKERS = ["backfired", "aged badly", "five months after being sacked", "did not survive", "failed after"]
LOSS_MARKERS = ["loss", "lose", "lost", "defeat", "defeated", "embarrassing", "crisis", "collapse", "knocked out", "heavy defeat"]
WIN_MARKERS = ["win", "won", "winner", "beat", "victory", "impressed", "inspired", "masterclass", "hero", "stuns", "surprised"]
INJURY_MARKERS = ["injury", "injured", "fitness", "hamstring", "ankle", "knee", "out for", "doubt"]
MANAGERIAL_MARKERS = ["head coach", "coach", "appointed", "sacked", "agrees to become", "takes charge", "unveil"]
IMPORTANT_NON_FUNNY_MARKERS = ["world cup", "fifa", "premier league", "final", "title race", "explained", "breakdown"]

TONE_MAP = {
    "transfer_rumor": "skeptical",
    "match_loss": "agonized",
    "standout_performance": "celebratory",
    "controversy": "debate",
    "backfire": "sharp",
    "repeat_cycle": "exasperated",
    "injury_update": "concerned",
    "managerial_change": "analytical",
    "analysis_update": "informative",
    "unknown": "cautious",
}


def clean_summary(summary: str) -> str:
    return strip_html(summary)


def contains_any_marker(text: str, markers: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(marker)}\b", text) for marker in markers)


def title_is_clear(title: str) -> bool:
    normalized = title.strip()
    return len(normalized) >= 12 and not contains_any_marker(normalized.lower(), VAGUE_MARKERS)


def extract_entities(text: str) -> list[str]:
    found: list[str] = []
    lowered = text.lower()
    for entity in KNOWN_ENTITIES:
        if entity.lower() in lowered:
            found.append(entity)
    return found[:6]


def extract_named_people(text: str) -> list[str]:
    matches = re.findall(r"\b[A-ZÀ-ÖØ-Þ][\w'’.-]+(?:\s+[A-ZÀ-ÖØ-Þ][\w'’.-]+){0,2}\b", text)
    blocked = {value.lower() for value in (TEAM_ENTITIES | GENERIC_ENTITIES | {"The Crimson Chin Post"})}
    people: list[str] = []
    for match in matches:
        candidate = match.strip()
        normalized = candidate.lower()
        if normalized in blocked:
            continue
        if candidate in {"The", "A", "An"} or normalized.startswith("i'"):
            continue
        if any(term in normalized for term in BAD_PERSON_TERMS):
            continue
        if len(candidate.split()) == 1 and len(candidate) <= 2:
            continue
        if candidate not in people:
            people.append(candidate)
    return people[:4]


def extract_club_or_team(entities: list[str], text: str) -> str:
    for entity in entities:
        if entity in TEAM_ENTITIES:
            return entity

    for team in TEAM_ENTITIES:
        if re.search(rf"\b{re.escape(team)}\b", text):
            return team
    return ""


def detect_event_type(title: str, summary: str) -> str:
    text = f"{title} {summary}".lower()

    if contains_any_marker(text, VAGUE_MARKERS):
        return "unknown"

    if contains_any_marker(text, CONFIRMED_TRANSFER_MARKERS):
        return "analysis_update"
    if contains_any_marker(text, TRANSFER_MARKERS):
        return "transfer_rumor"
    if contains_any_marker(text, BACKFIRE_MARKERS):
        return "backfire"
    if contains_any_marker(text, REPEAT_MARKERS) and (
        contains_any_marker(text, TRANSFER_MARKERS + INJURY_MARKERS + MANAGERIAL_MARKERS) or contains_any_marker(text, ["rumour", "rumor"])
    ):
        return "repeat_cycle"
    if contains_any_marker(text, CONTROVERSY_MARKERS):
        return "controversy"
    if contains_any_marker(text, INJURY_MARKERS):
        return "injury_update"
    if contains_any_marker(text, LOSS_MARKERS):
        return "match_loss"
    if contains_any_marker(text, WIN_MARKERS) or (contains_any_marker(text, ["draw"]) and contains_any_marker(text, ["world cup"])):
        return "standout_performance"
    if contains_any_marker(text, MANAGERIAL_MARKERS):
        return "managerial_change"
    if contains_any_marker(text, IMPORTANT_NON_FUNNY_MARKERS):
        return "analysis_update"
    return "unknown"


def detect_social_event_type(item: dict[str, Any], fallback_summary: str) -> str:
    text = " ".join(
        [
            item.get("topic", ""),
            item.get("context", ""),
            " ".join(item.get("fan_reaction", [])),
            item.get("emotion", ""),
        ]
    ).lower()
    if contains_any_marker(text, TRANSFER_MARKERS):
        return "transfer_rumor"
    if contains_any_marker(text, CONTROVERSY_MARKERS) or "debate" in text or "case closed" in text:
        return "controversy"
    if contains_any_marker(text, INJURY_MARKERS):
        return "injury_update"
    if contains_any_marker(text, BACKFIRE_MARKERS) or "talking big" in text:
        return "backfire"
    if contains_any_marker(text, LOSS_MARKERS) or "drop points" in text or "another loss" in text or "concedes late" in text:
        return "match_loss"
    if contains_any_marker(text, WIN_MARKERS) or "dominates all game" in text or "preseason win" in text:
        return "standout_performance"
    if contains_any_marker(text, MANAGERIAL_MARKERS) or "trust the process" in text:
        return "managerial_change"
    if "again" in text or "overreact" in text or "game in hand" in text:
        return "repeat_cycle"
    if fallback_summary:
        return detect_event_type(item.get("title", ""), fallback_summary)
    return "unknown"


def infer_action(title: str, summary: str, event_type: str) -> str:
    text = f"{title} {summary}".lower()
    if event_type == "managerial_change":
        return "managerial appointments" if " as " in title.lower() or " unveil " in text else "managerial change"
    if event_type == "injury_update":
        if "fitness" in text or "fit" in text:
            return "says he is ready despite fitness risk"
        return "availability update"
    if event_type == "controversy":
        if "cleared" in text or "case" in text:
            return "disciplinary decision sparks argument"
        return "controversy drives backlash"
    if event_type == "standout_performance":
        if "rescue" in text or "rescues" in text or "winner" in text:
            return "delivers the decisive moment"
        return "big performance swings the story"
    if event_type == "transfer_rumor":
        return "transfer rumor picks up noise"
    if event_type == "match_loss":
        return "bad result deepens the pressure"
    if event_type == "backfire":
        return "old take backfires"
    if event_type == "repeat_cycle":
        return "same old storyline returns"
    if "joins" in text or "joined" in text or "signing" in text:
        return "club move becomes official"
    return "important development changes the conversation"


def infer_stakes(
    event_type: str,
    primary_subject: str,
    secondary_subject: str,
    club_or_team: str,
    player_or_manager: str,
    title: str,
    summary: str,
) -> str:
    text = f"{title} {summary}".lower()
    club_label = club_or_team or primary_subject or secondary_subject or "the club"
    player_label = player_or_manager.split(",")[0] if player_or_manager else primary_subject

    if event_type == "managerial_change":
        if secondary_subject and secondary_subject != primary_subject:
            return f"both clubs are trying to change direction before the pressure gets worse"
        return f"{club_label} are betting this appointment changes the direction before the pressure turns ugly"
    if event_type == "injury_update":
        if "world cup" in text and club_or_team:
            return f"{club_or_team} need {player_label} available for the bigger tournament picture"
        return f"{club_label} need clarity because one fitness call can change the entire mood around kickoff"
    if event_type == "controversy":
        return f"the argument now is whether the official decision actually settles anything for {club_label}"
    if event_type == "standout_performance":
        return f"moments like this decide who gets remembered as the reason {club_label} stayed alive or took control"
    if event_type == "transfer_rumor":
        return f"fans care because the move could change expectations, but the evidence still has to hold up"
    if event_type == "match_loss":
        return f"supporters are reacting because results like this quickly change the pressure around {club_label}"
    if event_type == "backfire":
        return f"the fallout matters because the old confidence now looks badly out of step with reality"
    if event_type == "repeat_cycle":
        return f"the audience is exhausted because this feels like the same mistake getting repackaged again"
    return f"the tension is about what this says regarding the direction and pressure around {club_label}"


def extract_subject_details(title: str, summary: str, entities: list[str], event_type: str) -> dict[str, str]:
    text = f"{title} {summary}"
    lower_title = title.lower()
    teams = [entity for entity in entities if entity in TEAM_ENTITIES]
    title_people = extract_named_people(title)
    summary_people = extract_named_people(summary)
    people = list(title_people)
    for candidate in summary_people:
        if candidate not in people:
            people.append(candidate)
    people.sort(key=lambda candidate: (0 if " " in candidate else 1, 0 if candidate in title_people else 1, len(candidate)))
    club_or_team = extract_club_or_team(entities, text)
    player_or_manager = ", ".join(people[:2])

    primary = people[0] if people else (teams[0] if teams else (entities[0] if entities else "This story"))
    secondary = teams[1] if len(teams) > 1 else (teams[0] if teams and teams[0] != primary else "")

    if event_type == "managerial_change":
        if teams:
            primary = teams[0]
        if len(teams) > 1:
            secondary = teams[1]
    elif event_type == "injury_update":
        if people:
            primary = people[0]
        if club_or_team and club_or_team != primary:
            secondary = club_or_team
    elif event_type == "controversy":
        if people:
            primary = people[0]
        elif club_or_team:
            primary = club_or_team
        if not secondary and club_or_team and club_or_team != primary:
            secondary = club_or_team
    elif " joins " in f" {lower_title} " or " joined " in f" {lower_title} ":
        if people:
            primary = people[0]
        if club_or_team and club_or_team != primary:
            secondary = club_or_team
    elif event_type == "analysis_update" and club_or_team:
        primary = club_or_team
        if people and people[0] != primary:
            secondary = people[0]

    if secondary == primary:
        secondary = ""

    action = infer_action(title, summary, event_type)
    stakes = infer_stakes(event_type, primary, secondary, club_or_team, player_or_manager, title, summary)

    return {
        "primary_subject": primary,
        "secondary_subject": secondary,
        "club_or_team": club_or_team,
        "player_or_manager": player_or_manager,
        "action": action,
        "stakes": stakes,
    }


def why_people_care(event_type: str, entities: list[str], title: str) -> str:
    subject = ", ".join(entities[:2]) or "fans"
    explanations = {
        "transfer_rumor": f"{subject} moves drive attention because supporters immediately debate whether the claim is real and what it would change.",
        "match_loss": f"{subject} is under pressure because a poor result changes the mood, the table, or the narrative around the team.",
        "standout_performance": f"{subject} matters because someone delivered a result or performance people will keep talking about.",
        "controversy": f"{subject} is drawing attention because the story creates blame, outrage, or a fight over who was right.",
        "backfire": f"{subject} matters because an old expectation collided hard with what actually happened.",
        "repeat_cycle": f"{subject} matters because the audience has seen this exact storyline before and is already reacting to the repeat.",
        "injury_update": f"{subject} matters because availability changes shape lineups, expectations, and fan mood.",
        "managerial_change": f"{subject} matters because leadership decisions can immediately change the story around a club.",
        "analysis_update": f"{subject} matters because the story is important enough that the audience needs a clean explanation, not a forced joke.",
        "unknown": f"{subject} might care, but the story still needs a clearer event framing before it becomes draft-worthy.",
    }
    return explanations.get(event_type, title)


def build_safety_notes(event_type: str) -> list[str]:
    notes = ["Keep the wording faithful to the source headline and summary."]
    if event_type == "transfer_rumor":
        notes.append("Do not present rumor language as a confirmed deal.")
    if event_type in {"controversy", "backfire"}:
        notes.append("Avoid implying guilt or certainty beyond the source report.")
    if event_type == "injury_update":
        notes.append("Do not mock injuries or invent a recovery timeline.")
    return notes


def build_hashtags(entities: list[str], matched_categories: list[str]) -> list[str]:
    tags = [hashtagify(entity) for entity in entities[:3]] + [hashtagify(category) for category in matched_categories[:3]]
    unique: list[str] = []
    for tag in tags:
        if tag and tag not in unique:
            unique.append(tag)
    return unique[:6]


def summarize_event(title: str, summary: str) -> str:
    if not summary:
        return ""
    first_sentence = summary.split(".")[0].strip()
    if not first_sentence:
        return summary[:220].strip()
    return f"{title}. {first_sentence}."


def score_confidence(item: dict[str, Any], event_type: str, entities: list[str], summary: str) -> float:
    score = 0.18
    if title_is_clear(item.get("title", "")):
        score += 0.16
    if summary:
        score += 0.16
    if len(summary) > 80:
        score += 0.08
    if event_type != "unknown":
        score += 0.18
    if entities:
        score += min(0.12, len(entities) * 0.04)
    if item.get("published_at"):
        score += 0.05
    if item.get("link", "").startswith("http"):
        score += 0.05
    if item.get("matched_categories"):
        score += 0.08
    combined_text = f"{item.get('title', '').lower()} {summary.lower()}"
    if contains_any_marker(combined_text, VAGUE_MARKERS):
        score -= 0.25
    return max(0.0, min(1.0, round(score, 2)))


def build_content_record(item: dict[str, Any]) -> dict[str, Any]:
    input_type = item.get("input_type", "rss")
    summary = clean_summary(item.get("summary", "") or item.get("context", ""))
    title = (item.get("title", "") or item.get("topic", "") or "").strip()
    text_blob = f"{title} {summary}"
    entities = item.get("entities", []) or extract_entities(text_blob)
    event_type = detect_social_event_type(item, summary) if input_type in {"social", "trends"} else detect_event_type(title, summary)
    record_id = stable_record_id(item.get("source", ""), title, item.get("published_at", ""))
    subject_details = extract_subject_details(title, summary, entities, event_type)
    if input_type == "social" and item.get("entities"):
        explicit_entities = [value for value in item.get("entities", []) if value]
        if explicit_entities:
            subject_details["primary_subject"] = explicit_entities[0]
        if len(explicit_entities) > 1:
            subject_details["secondary_subject"] = explicit_entities[1]
        if explicit_entities and explicit_entities[0] in TEAM_ENTITIES:
            subject_details["club_or_team"] = explicit_entities[0]
        if explicit_entities and explicit_entities[0] not in TEAM_ENTITIES and explicit_entities[0] not in PLACEHOLDER_ENTITIES:
            subject_details["player_or_manager"] = explicit_entities[0]
    summary_text = summary if input_type in {"social", "trends"} else summarize_event(title, summary)
    why_care = item.get("context", "") if input_type in {"social", "trends"} else why_people_care(event_type, entities, title)

    return {
        "id": record_id,
        "platform": item.get("platform", ""),
        "input_type": input_type,
        "source": item.get("source", ""),
        "source_categories": item.get("source_categories", []),
        "matched_categories": item.get("matched_categories", []),
        "title": title,
        "link": item.get("link", ""),
        "published_at": item.get("published_at", ""),
        "summary": summary_text,
        "entities": entities,
        "event_type": event_type,
        "tone": item.get("emotion", "") or TONE_MAP.get(event_type, "cautious"),
        "why_people_care": why_care,
        "social_input": {
            "platform": item.get("platform", ""),
            "topic": item.get("topic", title),
            "context": item.get("context", summary),
            "fan_reaction": item.get("fan_reaction", []),
            "emotion": item.get("emotion", ""),
            "source_url": item.get("link", ""),
            "detected_at": item.get("detected_at", item.get("published_at", "")),
            "category": item.get("category", ""),
            "post_count": item.get("post_count", ""),
            "related_terms": item.get("related_terms", []),
            "meme_search_queries": item.get("meme_search_queries", []),
        }
        if input_type in {"social", "trends"}
        else {},
        "primary_subject": subject_details["primary_subject"],
        "secondary_subject": subject_details["secondary_subject"],
        "club_or_team": subject_details["club_or_team"],
        "player_or_manager": subject_details["player_or_manager"],
        "action": subject_details["action"],
        "stakes": subject_details["stakes"],
        "meme_concept": {},
        "meme_format": "",
        "asset_filename": "",
        "asset_category": "",
        "visual_source_platform": "",
        "visual_source_account": "",
        "visual_caption_or_post_text": "",
        "visual_source_type": "",
        "rights_review_note": "",
        "visual_source_url": "",
        "visual_query_used": "",
        "visual_local_path": "",
        "visual_choice_reason": "",
        "visual_fallback_used": True,
        "visual_metaphor": "",
        "setup_text": "",
        "punchline_text": "",
        "on_screen_text": [],
        "required_assets": [],
        "asset_style": "",
        "postability_score": 0.0,
        "meme_readability_score": 0.0,
        "punchline_score": 0.0,
        "context_match_score": 0.0,
        "visual_simplicity_score": 0.0,
        "visual_idea": "",
        "recognizability_score": 0.0,
        "reaction_strength_score": 0.0,
        "meme_familiarity_score": 0.0,
        "visual_kind": "",
        "layout_layers": [],
        "meme_angle": "",
        "best_format": "",
        "template_used": "",
        "confidence_score": score_confidence(item, event_type, entities, summary),
        "pass_fail_reason": "pending_angle_match",
        "caption": "",
        "hook": "",
        "debate_question": "",
        "caption_style": "",
        "caption_structure_used": "",
        "repeated_phrase_warning": "",
        "hashtags": build_hashtags(entities, item.get("matched_categories", [])),
        "safety_notes": build_safety_notes(event_type),
        "caption_short": "",
        "caption_long": "",
        "title_option": "",
    }


def understand_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [build_content_record(item) for item in items]
