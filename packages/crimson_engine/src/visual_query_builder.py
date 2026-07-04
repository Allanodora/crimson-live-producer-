from __future__ import annotations

from src.pipeline_utils import normalize_text


def build_visual_queries(record: dict, intent: dict) -> list[str]:
    topic = record.get("title", "")
    setup = record.get("setup_text", "")
    punchline = record.get("punchline_text", "")
    emotion = record.get("tone", "") or intent.get("emotion", "")
    team = record.get("club_or_team", "") or record.get("primary_subject", "")
    visual_idea = record.get("visual_idea", "")
    event_type = record.get("event_type", "")
    trend_queries = record.get("social_input", {}).get("meme_search_queries", []) or []
    queries: list[str] = []

    queries.extend(trend_queries[:6])

    if event_type == "injury_update":
        queries.extend(
            [
                "stressed football fan meme",
                "football fans praying reaction meme",
                "anxious reaction meme",
                "famous worried reaction image",
                "nervous movie reaction meme",
                f"{team} fans injury scare meme",
            ]
        )
    elif event_type == "transfer_rumor":
        queries.extend(
            [
                "clown makeup meme",
                "falling for it again meme",
                "transfer window meme",
                "tired football fan meme",
                "show me the receipts meme",
                f"{team} transfer rumor meme",
            ]
        )
    elif event_type == "controversy":
        queries.extend(
            [
                "courtroom reaction meme",
                "internet court meme",
                "side eye reaction meme",
                "judge reaction meme",
                "online debate meme",
                f"{team} controversy meme",
            ]
        )
    else:
        queries.extend(
            [
                f"{topic} meme",
                f"{team} fans reaction meme",
                "football fan reaction meme",
                "famous reaction image meme",
                "pop culture reaction still",
            ]
        )

    if intent.get("visual_type") == "meme_template":
        queries.extend(["imgflip meme template", "know your meme template", "popular meme template"])
    elif intent.get("visual_type") == "football_fan_reaction":
        queries.extend(["football crowd reaction meme", "football fans crying meme", "football fans praying meme"])
    elif intent.get("visual_type") == "comment_screenshot":
        queries.extend(["reddit comment meme", "twitter replies meme", "quote tweet reaction"])
    elif intent.get("visual_type") == "pop_culture_still":
        queries.extend(["movie reaction meme", "famous side eye reaction", "celebrity reaction still"])
    elif intent.get("visual_type") == "gif_still":
        queries.extend(["giphy reaction still", "tenor reaction still", "gif reaction meme"])

    for extra in [setup, punchline, visual_idea]:
        compact = " ".join((extra or "").split()).strip()
        if compact and len(compact.split()) <= 8:
            queries.append(f"{compact} meme")

    deduped: list[str] = []
    for query in queries:
        cleaned = normalize_text(query)
        if cleaned and cleaned not in [normalize_text(item) for item in deduped]:
            deduped.append(query)
    return deduped[:14]
