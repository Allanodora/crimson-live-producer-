from __future__ import annotations

from pathlib import Path

from src.visual_cache import image_sha1, mark_rejected, mark_selected
from src.visual_intent import guard_template_usage


def infer_candidate_template_type(candidate: dict) -> str:
    text = " ".join(
        [
            candidate.get("template_name", ""),
            candidate.get("source_title", ""),
            candidate.get("caption_or_post_text", ""),
            candidate.get("query_used", ""),
        ]
    ).lower()
    if "drake" in text or "hotline bling" in text:
        return "drake_choice"
    if "distracted boyfriend" in text:
        return "label_people"
    if any(term in text for term in ["same picture", "expanding brain", "gru", "panel"]):
        return "multi_panel"
    if any(term in text for term in ["comment", "reply", "thread", "quote tweet"]):
        return "comment_section"
    return candidate.get("template_type", "")


def _score_candidate(record: dict, candidate: dict) -> tuple[float, str]:
    score = 0.0
    reasons: list[str] = []
    emotion = (candidate.get("guessed_emotion", "") or "").lower()
    tone = (record.get("tone", "") or "").lower()
    text = f"{record.get('title', '')} {record.get('summary', '')} {record.get('caption_short', '')}".lower()
    candidate_text = " ".join(
        [
            candidate.get("source_platform", ""),
            candidate.get("source_account_or_subreddit", ""),
            candidate.get("caption_or_post_text", ""),
            candidate.get("visual_source_type", ""),
            candidate.get("source_url", ""),
            candidate.get("query_used", ""),
            candidate.get("source_title", ""),
            candidate.get("guessed_use_case", ""),
        ]
    ).lower()
    source_platform = (candidate.get("source_platform", "") or "").lower()
    visual_type = (candidate.get("visual_type", "") or "").lower()
    width = int(candidate.get("width", 0) or 0)
    height = int(candidate.get("height", 0) or 0)
    social_score = int(candidate.get("social_score", 0) or 0)
    source_rank = int(candidate.get("source_rank", 0) or 0)
    recognizability_score = 0.1
    reaction_strength_score = 0.15
    meme_familiarity_score = 0.1

    if width >= 900 and height >= 900:
        score += 3.0
        reasons.append("high resolution")
    elif width >= 640 and height >= 640:
        score += 1.8
        reasons.append("usable resolution")
    else:
        score -= 2.5
        reasons.append("too small")

    if emotion and emotion in tone:
        score += 2.5
        reasons.append("emotion matches")
        reaction_strength_score += 0.2

    if source_platform == "x":
        score += 3.0
        recognizability_score += 0.2
        meme_familiarity_score += 0.2
        reasons.append("x-first source priority")
    elif source_platform == "instagram":
        score += 2.7
        recognizability_score += 0.18
        meme_familiarity_score += 0.18
        reasons.append("instagram-first source priority")
    elif source_platform == "reddit":
        score += 2.5
        recognizability_score += 0.16
        meme_familiarity_score += 0.18
        reasons.append("reddit meme source")
    elif source_platform == "meme_sites":
        score += 2.2
        recognizability_score += 0.24
        meme_familiarity_score += 0.3
        reasons.append("known meme template source")
    elif source_platform == "knowyourmeme":
        score += 2.1
        recognizability_score += 0.22
        meme_familiarity_score += 0.28
        reasons.append("know your meme reference source")
    elif source_platform in {"giphy", "tenor"}:
        score += 1.8
        meme_familiarity_score += 0.2
        reasons.append("reaction-gif source")
    elif source_platform == "web":
        score -= 1.4
        reasons.append("generic web fallback")

    if candidate.get("template_type") and not candidate.get("template_guard_passed", False):
        score -= 6.0
        reasons.append("template guard failed")
    elif candidate.get("template_type"):
        score += 1.2
        reasons.append("template guard passed")

    if social_score >= 5000:
        score += 1.8
        reasons.append("strong social proof")
    elif social_score >= 500:
        score += 1.0
        reasons.append("good social proof")

    if source_rank:
        score += max(0.0, 2.0 - 0.25 * source_rank)
        reasons.append("preferred source ordering")

    if any(term in candidate_text for term in ["famous", "viral", "meme", "reaction", "movie", "celebrity", "internet"]):
        recognizability_score += 0.28
        meme_familiarity_score += 0.25
        score += 2.0
        reasons.append("recognizable meme language")
    if any(term in candidate_text for term in ["fan", "crowd", "face", "expression", "side eye", "stare", "crying", "praying", "shocked"]):
        reaction_strength_score += 0.3
        score += 1.8
        reasons.append("strong facial or crowd reaction")
    if any(term in candidate_text for term in ["stock", "landscape", "scenery", "nature", "travel"]):
        score -= 3.0
        reasons.append("looks generic or stock-like")
        recognizability_score -= 0.08
    if any(term in candidate_text for term in ["press conference", "sponsor", "sponsor wall", "holding football", "archive", "archival", "corporate", "newswire", "stadium shot"]):
        score -= 3.4
        reasons.append("news or sponsor photo")
    if any(term in candidate_text for term in ["getty", "shutterstock", "istock", "adobestock", "alamy"]):
        score -= 4.0
        reasons.append("stock or rights-heavy source")
    if any(term in candidate_text for term in ["unknown", "plain scenery", "generic", "stock photo"]):
        score -= 2.5
        reasons.append("weak meme familiarity")

    if "court" in text and any(term in candidate_text for term in ["court", "judge", "trial", "gavel"]):
        score += 3.0
        reasons.append("courtroom match")
        meme_familiarity_score += 0.2
    if "rumor" in text and any(term in candidate_text for term in ["clown", "facepalm", "skeptic", "tired"]):
        score += 2.5
        reasons.append("rumor reaction match")
        meme_familiarity_score += 0.15
    if ("fitness" in text or "injury" in text or "gamble" in text) and any(term in candidate_text for term in ["stress", "fan", "anxious", "pray", "worried", "nervous"]):
        score += 3.0
        reasons.append("injury scare reaction match")
        reaction_strength_score += 0.2
    if ("drop points" in text or "game in hand" in text or "late goal" in text) and any(term in candidate_text for term in ["cry", "shock", "fan", "devastated", "crowd"]):
        score += 3.0
        reasons.append("collapse reaction match")
        reaction_strength_score += 0.2
    if any(term in candidate_text for term in ["reaction", "fan", "crowd", "face", "supporter", "stadium"]):
        score += 1.2
        reasons.append("reaction-friendly visual")
    if any(term in candidate_text for term in ["reel", "circlejerk", "memes", "meme page", "shitpost", "fan cam"]):
        score += 1.7
        meme_familiarity_score += 0.18
        reasons.append("already meme-native source")

    aspect = width / max(1, height)
    if 0.7 <= aspect <= 1.4:
        score += 1.4
        reasons.append("caption-friendly framing")
    else:
        score -= 0.8
        reasons.append("awkward framing")

    if any(term in candidate_text for term in ["meme", "template", "caption", "demotivational", "ecard"]):
        score -= 1.5
        reasons.append("likely already text-heavy")

    if visual_type in {"reaction_image", "football_fan_reaction", "pop_culture_still"}:
        score += 1.5
        reasons.append("visual intent match")
    elif visual_type == "meme_template":
        score += 1.1
        reasons.append("meme template candidate")
    elif visual_type == "generic_fallback":
        score -= 1.6
        reasons.append("generic fallback visual")

    recognizability_score = max(0.0, min(1.0, recognizability_score))
    reaction_strength_score = max(0.0, min(1.0, reaction_strength_score))
    meme_familiarity_score = max(0.0, min(1.0, meme_familiarity_score))
    average_signal = (recognizability_score + reaction_strength_score + meme_familiarity_score) / 3
    if source_platform == "meme_sites" and meme_familiarity_score >= 0.6:
        visual_kind = "recognizable pop culture"
    elif average_signal >= 0.72:
        visual_kind = "recognizable pop culture"
    elif average_signal >= 0.45:
        visual_kind = "generic reaction image"
    else:
        visual_kind = "weak or generic visual"

    candidate["recognizability_score"] = recognizability_score
    candidate["reaction_strength_score"] = reaction_strength_score
    candidate["meme_familiarity_score"] = meme_familiarity_score
    candidate["visual_kind"] = visual_kind

    return score, ", ".join(reasons)


def select_best_visual(record: dict, candidates: list[dict], index: dict, used_visuals: dict | None = None) -> dict | None:
    ranked: list[tuple[float, dict, str]] = []
    used_visuals = used_visuals or {"source_urls": set(), "image_hashes": set(), "template_keys": set()}
    for candidate in candidates:
        template_type = infer_candidate_template_type(candidate)
        if template_type:
            candidate["template_type"] = template_type
        if template_type:
            template_name = candidate.get("template_name", "") or candidate.get("source_title", "") or candidate.get("caption_or_post_text", "")
            candidate["template_name"] = template_name
            guard_passed, guard_reason = guard_template_usage(record, template_name, template_type)
            candidate["template_guard_passed"] = guard_passed
            candidate["template_guard_reason"] = guard_reason
            if not guard_passed:
                candidate["why_chosen"] = guard_reason
                mark_rejected(index, record["id"], candidate, guard_reason)
                continue

        candidate_source_url = candidate.get("source_url", "")
        candidate_local_path = Path(candidate.get("local_path", ""))
        candidate_hash = ""
        if candidate_local_path.exists():
            try:
                candidate_hash = image_sha1(candidate_local_path)
            except OSError:
                candidate_hash = ""
        template_key = ""
        if candidate.get("source_platform") == "meme_sites":
            template_key = candidate_source_url or candidate.get("source_title", "")

        if candidate_source_url and candidate_source_url in used_visuals.get("source_urls", set()):
            candidate["why_chosen"] = "already used source url in this run"
            candidate["duplicate_avoided"] = True
            continue
        if candidate_hash and candidate_hash in used_visuals.get("image_hashes", set()):
            candidate["why_chosen"] = "already used image hash in this run"
            candidate["duplicate_avoided"] = True
            continue
        if template_key and template_key in used_visuals.get("template_keys", set()):
            candidate["why_chosen"] = "already used meme template in this run"
            candidate["duplicate_avoided"] = True
            continue

        score, reason = _score_candidate(record, candidate)
        candidate["why_chosen"] = reason
        if score < 0:
            mark_rejected(index, record["id"], candidate, reason or "ranked too low")
            continue
        ranked.append((score, candidate, reason))

    if not ranked:
        return None

    ranked.sort(key=lambda row: row[0], reverse=True)
    best_score, best_candidate, reason = ranked[0]
    best_candidate["why_chosen"] = f"{reason} | score {best_score:.2f}"
    best_candidate["duplicate_avoided"] = False
    best_candidate["image_hash"] = image_sha1(Path(best_candidate["local_path"])) if Path(best_candidate["local_path"]).exists() else ""
    selected_path = mark_selected(index, record["id"], best_candidate)
    best_candidate["selected_path"] = str(selected_path)
    return best_candidate
