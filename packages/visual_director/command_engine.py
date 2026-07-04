from __future__ import annotations

from typing import Any


LAYOUT_KEYWORDS = {
    "top left": "top_left_card",
    "top-left": "top_left_card",
    "lower third": "lower_third",
    "side card": "side_card",
    "fullscreen": "full_screen_card",
    "full screen": "full_screen_card",
}


def interpret_command(text: str, memory: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
    lowered = text.lower().strip()
    active_topic = memory.get("active_topic", {})
    has_active_topic = bool(active_topic.get("title") or active_topic.get("topic_title"))
    active_match = bool(active_topic.get("topic_type") == "sports_match" or (active_topic.get("sports") or {}).get("home_team"))
    command = {
        "action": "auto_visual",
        "target": "",
        "layout_mode": "",
        "contextual": False,
    }

    for phrase, layout_mode in LAYOUT_KEYWORDS.items():
        if lowered == phrase or lowered.endswith(f" {phrase}"):
            command["layout_mode"] = layout_mode
            if lowered in {phrase, f"show {phrase}"}:
                command["action"] = "relayout_current"
                command["contextual"] = True
                return command

    if lowered in {"go back", "previous", "previous topic", "previous visual", "back"}:
        return {"action": "history_back", "target": "", "layout_mode": "", "contextual": True}
    if lowered in {"next", "next topic", "next visual"}:
        return {"action": "history_forward", "target": "", "layout_mode": "", "contextual": True}
    if lowered.startswith("start topic ") or lowered.startswith("set topic "):
        target = text.split(" ", 2)[2].strip() if len(text.split(" ", 2)) >= 3 else text
        return {"action": "start_topic", "target": target, "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("start match ") or lowered.startswith("set match "):
        target = text.split(" ", 2)[2].strip() if len(text.split(" ", 2)) >= 3 else text
        return {"action": "start_match", "target": target, "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("start ") and len(lowered.split()) >= 3:
        target = text.split(" ", 1)[1].strip()
        return {"action": "start_match", "target": target, "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("we are covering "):
        return {"action": "start_topic", "target": text[16:].strip(), "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("today we are talking about "):
        return {"action": "start_topic", "target": text[27:].strip(), "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("we are watching "):
        return {"action": "start_match", "target": text[16:].strip(), "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show score", "score"}:
        return {"action": "show_match", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show stats", "stats"}:
        return {"action": "show_match_stats", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show key events", "key events"}:
        return {"action": "show_key_events", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show momentum", "momentum"}:
        return {"action": "show_momentum", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("show lineup") or lowered == "lineup":
        return {"action": "show_lineup", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"refresh match"}:
        return {"action": "refresh_match", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"end match"}:
        return {"action": "end_match", "target": "", "layout_mode": "", "contextual": True}
    if lowered in {"end topic"}:
        return {"action": "end_topic", "target": "", "layout_mode": "", "contextual": True}
    if lowered in {"hide", "hide overlay", "clear", "clear overlay"}:
        return {"action": "clear_overlay", "target": "", "layout_mode": "", "contextual": True}
    if lowered in {"pause visuals", "pause"}:
        return {"action": "pause_visuals", "target": "", "layout_mode": "", "contextual": True}
    if lowered in {"resume visuals", "resume"}:
        return {"action": "resume_visuals", "target": "", "layout_mode": "", "contextual": True}
    if lowered in {"fullscreen", "full screen"}:
        return {"action": "relayout_current", "target": "", "layout_mode": "full_screen_card", "contextual": True}
    if lowered.startswith("compare them") or lowered in {"compare"}:
        if active_match:
            return {"action": "compare_context", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
        if has_active_topic:
            return {"action": "show_topic_comparison", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
        return {"action": "compare_context", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if active_match and lowered in {"show match"}:
        return {"action": "show_match", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if active_match and lowered in {"what changed"}:
        return {"action": "show_changes", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if active_match and lowered in {"compare the wingers"}:
        return {"action": "compare_match_role", "target": "wingers", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show topic"}:
        return {"action": "show_topic", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show context", "pull up context"}:
        return {"action": "show_context", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show latest", "give me latest"}:
        return {"action": "show_latest", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show sources", "where is this from"}:
        return {"action": "show_sources", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show timeline"}:
        return {"action": "show_timeline", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show key points"}:
        return {"action": "show_key_points", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show people involved", "who is involved"}:
        return {"action": "show_people", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"show comparison"}:
        return {"action": "show_topic_comparison", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered in {"refresh topic"}:
        return {"action": "refresh_topic", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
    if lowered == "what changed" and has_active_topic:
        return {
            "action": "show_changes" if active_match else "show_topic_changes",
            "target": "",
            "layout_mode": command["layout_mode"],
            "contextual": True,
        }
    if lowered.startswith("show him") or lowered.startswith("pull up him") or lowered.startswith("show her") or lowered.startswith("pull up her"):
        return {"action": "focus_current_player", "target": memory.get("current_player", ""), "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("show article") or lowered == "article":
        return {"action": "show_current_article", "target": memory.get("current_article", ""), "layout_mode": command["layout_mode"], "contextual": True}
    if lowered.startswith("show standings") or lowered == "standings" or lowered == "table":
        return {"action": "force_template", "target": "standings_card", "layout_mode": command["layout_mode"], "contextual": False}
    if lowered.startswith("show quote") or lowered == "quote":
        return {"action": "force_category", "target": "quote", "layout_mode": command["layout_mode"], "contextual": False}
    if lowered.startswith("show stats ") or lowered.startswith("stats "):
        return {"action": "force_category", "target": "stat", "layout_mode": command["layout_mode"], "contextual": False}
    if lowered.startswith("show source") or lowered.startswith("show report"):
        return {"action": "force_category", "target": "article", "layout_mode": command["layout_mode"], "contextual": False}
    if lowered.startswith("show them"):
        if memory.get("current_comparison"):
            return {"action": "compare_context", "target": "", "layout_mode": command["layout_mode"], "contextual": True}
        return {"action": "focus_subject", "target": memory.get("current_team", "") or memory.get("current_country", ""), "layout_mode": command["layout_mode"], "contextual": True}
    if (lowered.startswith("pull up ") or lowered.startswith("show ")) and not any(
        token in lowered for token in ("stats", "stat", "article", "compare", "lineup", "standings", "quote", "said")
    ):
        command["action"] = "focus_subject"
        command["layout_mode"] = command["layout_mode"]
        command["target"] = resolved_entities[0]["name"] if resolved_entities else text
        return command
    return command
