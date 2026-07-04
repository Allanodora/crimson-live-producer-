from __future__ import annotations

from typing import Any


TEMPLATE_GUARDS: dict[str, dict[str, Any]] = {
    "drake_choice": {
        "requires_any": ["vs", "instead of", "rather", "prefer", "over ", "choose"],
        "fallback": "reaction_image",
    },
    "label_people": {
        "requires_any": ["distract", "tempt", "ignore", "choose", "prefer", "new thing", "chasing", "looking at"],
        "fallback": "reaction_image",
    },
    "comment_section": {
        "requires_any": ["comment", "reply", "fans react", "timeline", "quote tweet", "thread"],
        "fallback": "reaction_image",
    },
    "multi_panel": {
        "requires_any": ["then", "meanwhile", "stages", "panel", "escalates", "step 1", "step 2"],
        "fallback": "reaction_image",
    },
    "reaction_top_bottom": {
        "requires_any": [],
        "fallback": "reaction_image",
    },
}


def classify_visual_intent(record: dict) -> dict[str, Any]:
    text = " ".join(
        [
            record.get("title", ""),
            record.get("summary", ""),
            record.get("setup_text", ""),
            record.get("punchline_text", ""),
            record.get("caption_short", ""),
            record.get("visual_idea", ""),
            record.get("meme_format", ""),
        ]
    ).lower()
    meme_format = (record.get("meme_format", "") or "").lower()
    if any(term in text for term in ["reply", "comment", "thread", "quote tweet"]) or "comment" in meme_format:
        visual_type = "comment_screenshot"
    elif any(term in text for term in ["vs", "instead of", "prefer", "rather than", "not x but y"]):
        visual_type = "meme_template"
    elif any(term in text for term in ["court", "judge", "official statement", "controversy", "verdict"]):
        visual_type = "pop_culture_still"
    elif any(term in text for term in ["fans", "supporters", "crowd", "usmnt", "arsenal", "chelsea", "england"]):
        visual_type = "football_fan_reaction"
    elif any(term in text for term in ["gif", "giphy", "tenor", "reaction gif"]):
        visual_type = "gif_still"
    elif any(term in text for term in ["movie", "celebrity", "famous", "pop culture"]):
        visual_type = "pop_culture_still"
    elif any(term in text for term in ["reaction", "panic", "crying", "worried", "shocked", "praying"]):
        visual_type = "reaction_image"
    else:
        visual_type = "generic_fallback"

    preferred_sources = {
        "meme_template": ["meme_sites", "knowyourmeme", "reddit", "x", "instagram", "giphy", "tenor", "web"],
        "football_fan_reaction": ["reddit", "x", "instagram", "giphy", "tenor", "meme_sites", "knowyourmeme", "web"],
        "comment_screenshot": ["reddit", "x", "instagram", "meme_sites", "knowyourmeme", "web"],
        "pop_culture_still": ["knowyourmeme", "meme_sites", "reddit", "giphy", "tenor", "x", "instagram", "web"],
        "gif_still": ["giphy", "tenor", "reddit", "x", "instagram", "knowyourmeme", "web"],
        "reaction_image": ["reddit", "x", "instagram", "giphy", "tenor", "meme_sites", "knowyourmeme", "web"],
        "generic_fallback": ["reddit", "meme_sites", "knowyourmeme", "x", "instagram", "giphy", "tenor", "web"],
    }[visual_type]

    return {
        "visual_type": visual_type,
        "preferred_sources": preferred_sources,
        "emotion": record.get("tone", "") or record.get("caption_style", "") or "reaction",
        "template_guard_context": text,
    }


def guard_template_usage(record: dict, template_name: str, template_type: str) -> tuple[bool, str]:
    context = " ".join(
        [
            record.get("title", ""),
            record.get("summary", ""),
            record.get("setup_text", ""),
            record.get("punchline_text", ""),
            record.get("caption_short", ""),
        ]
    ).lower()
    if template_type == "drake_choice":
        comparison_markers = [
            " vs ",
            "versus",
            "instead of",
            "rather than",
            "prefer",
            "choose between",
            "choosing",
            "picked",
            "pick one",
        ]
        if any(marker in context for marker in comparison_markers):
            return True, "template guard passed"
        return False, "template guard failed for drake_choice"
    if template_type == "label_people":
        temptation_markers = [
            "distract",
            "tempt",
            "ignore",
            "choosing the new thing",
            "chasing",
            "looking at",
            "heads turned",
        ]
        if any(marker in context for marker in temptation_markers):
            return True, "template guard passed"
        return False, "template guard failed for label_people"
    guard = TEMPLATE_GUARDS.get(template_type, TEMPLATE_GUARDS["reaction_top_bottom"])
    required = guard.get("requires_any", [])
    if not required:
        return True, "no special guard needed"
    if any(term in context for term in required):
        return True, "template guard passed"
    return False, f"template guard failed for {template_type}"
