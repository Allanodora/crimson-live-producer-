from __future__ import annotations

import hashlib
import mimetypes
import shutil
from pathlib import Path
from typing import Any

from PIL import Image

from src.pipeline_config import (
    VISUAL_CACHE_INDEX_PATH,
    VISUAL_CACHE_RAW_DIR,
    VISUAL_CACHE_REJECTED_DIR,
    VISUAL_CACHE_SELECTED_DIR,
)
from src.pipeline_utils import now_iso, read_json, write_json


def load_cache_index() -> dict[str, Any]:
    payload = read_json(VISUAL_CACHE_INDEX_PATH, {"events": {}, "sources": {}})
    payload.setdefault("events", {})
    payload.setdefault("sources", {})
    return payload


def save_cache_index(index: dict[str, Any]) -> None:
    write_json(VISUAL_CACHE_INDEX_PATH, index)


def candidate_key(source_url: str, query_used: str) -> str:
    digest = hashlib.sha1(f"{source_url}|{query_used}".encode("utf-8")).hexdigest()[:16]
    return digest


def infer_extension(content_type: str, source_url: str) -> str:
    guessed = mimetypes.guess_extension(content_type.split(";")[0].strip()) if content_type else None
    if guessed in {".jpe", ".jpeg"}:
        return ".jpg"
    if guessed:
        return guessed
    suffix = Path(source_url).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
        return ".jpg" if suffix == ".jpeg" else suffix
    return ".jpg"


def inspect_image(path: Path) -> tuple[int, int, str]:
    with Image.open(path) as image:
        return image.width, image.height, image.format or "unknown"


def image_sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def event_candidates(index: dict[str, Any], event_id: str) -> list[dict[str, Any]]:
    return index.get("events", {}).get(event_id, {}).get("candidates", [])


def register_candidate(index: dict[str, Any], event_id: str, candidate: dict[str, Any]) -> None:
    event = index.setdefault("events", {}).setdefault(event_id, {"candidates": [], "selected": None})
    if any(existing.get("candidate_id") == candidate.get("candidate_id") for existing in event["candidates"]):
        return
    event["candidates"].append(candidate)


def mark_selected(index: dict[str, Any], event_id: str, candidate: dict[str, Any]) -> Path:
    event = index.setdefault("events", {}).setdefault(event_id, {"candidates": [], "selected": None})
    source_path = Path(candidate["local_path"])
    suffix = source_path.suffix or ".jpg"
    target = VISUAL_CACHE_SELECTED_DIR / f"{event_id}{suffix}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_path, target)
    event["selected"] = {
        "candidate_id": candidate.get("candidate_id"),
        "selected_path": str(target),
        "selected_at": now_iso(),
        "source_platform": candidate.get("source_platform", ""),
        "source_account_or_subreddit": candidate.get("source_account_or_subreddit", ""),
        "caption_or_post_text": candidate.get("caption_or_post_text", ""),
        "image_url": candidate.get("image_url", ""),
        "visual_source_type": candidate.get("visual_source_type", ""),
        "rights_review_note": candidate.get("rights_review_note", ""),
        "source_url": candidate.get("source_url", ""),
        "origin_url": candidate.get("origin_url", ""),
        "source_title": candidate.get("source_title", ""),
        "query_used": candidate.get("query_used", ""),
        "why_chosen": candidate.get("why_chosen", ""),
        "visual_kind": candidate.get("visual_kind", ""),
        "visual_type": candidate.get("visual_type", ""),
        "template_name": candidate.get("template_name", ""),
        "template_type": candidate.get("template_type", ""),
        "template_guard_passed": candidate.get("template_guard_passed", False),
        "template_guard_reason": candidate.get("template_guard_reason", ""),
        "source_rank": candidate.get("source_rank", 0),
        "social_score": candidate.get("social_score", 0),
        "duplicate_avoided": candidate.get("duplicate_avoided", False),
        "recognizability_score": candidate.get("recognizability_score", 0.0),
        "reaction_strength_score": candidate.get("reaction_strength_score", 0.0),
        "meme_familiarity_score": candidate.get("meme_familiarity_score", 0.0),
    }
    return target


def mark_rejected(index: dict[str, Any], event_id: str, candidate: dict[str, Any], reason: str) -> None:
    event = index.setdefault("events", {}).setdefault(event_id, {"candidates": [], "selected": None})
    rejected = event.setdefault("rejected", [])
    entry = dict(candidate)
    entry["reason"] = reason
    rejected.append(entry)
    source_path = Path(candidate.get("local_path", ""))
    if source_path.exists():
        target = VISUAL_CACHE_REJECTED_DIR / source_path.name
        if not target.exists():
            shutil.copy2(source_path, target)


def cached_selected_path(index: dict[str, Any], event_id: str) -> str:
    selected = index.get("events", {}).get(event_id, {}).get("selected") or {}
    return selected.get("selected_path", "")


def build_candidate_metadata(
    *,
    event_id: str,
    source_platform: str,
    source_account_or_subreddit: str,
    caption_or_post_text: str,
    image_url: str,
    visual_source_type: str,
    rights_review_note: str,
    source_url: str,
    origin_url: str,
    source_title: str,
    query_used: str,
    local_path: Path,
    file_type: str,
    guessed_emotion: str,
    guessed_use_case: str,
    safe_note: str,
    visual_type: str = "",
    template_name: str = "",
    template_type: str = "",
    template_guard_passed: bool = False,
    template_guard_reason: str = "",
    social_score: int = 0,
    source_rank: int = 0,
) -> dict[str, Any]:
    width, height, detected_type = inspect_image(local_path)
    return {
        "event_id": event_id,
        "candidate_id": candidate_key(source_url, query_used),
        "source_platform": source_platform,
        "source_account_or_subreddit": source_account_or_subreddit,
        "caption_or_post_text": caption_or_post_text,
        "image_url": image_url,
        "visual_source_type": visual_source_type,
        "rights_review_note": rights_review_note,
        "source_url": source_url,
        "origin_url": origin_url,
        "source_title": source_title,
        "query_used": query_used,
        "local_path": str(local_path),
        "width": width,
        "height": height,
        "file_type": file_type or detected_type,
        "guessed_emotion": guessed_emotion,
        "guessed_use_case": guessed_use_case,
        "visual_type": visual_type,
        "template_name": template_name,
        "template_type": template_type,
        "template_guard_passed": template_guard_passed,
        "template_guard_reason": template_guard_reason,
        "social_score": social_score,
        "source_rank": source_rank,
        "safe_to_use_review_note": safe_note,
        "retrieved_at": now_iso(),
    }
