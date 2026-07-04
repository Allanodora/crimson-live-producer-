from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

from src.pipeline_utils import jaccard_similarity, normalize_text, parse_datetime, tokenize


def _is_newer(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_dt = parse_datetime(left.get("published_at", ""))
    right_dt = parse_datetime(right.get("published_at", ""))
    if left_dt and right_dt:
        return left_dt > right_dt
    return bool(left_dt) and not bool(right_dt)


def _prefer_record(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    if left.get("confidence_score", 0.0) != right.get("confidence_score", 0.0):
        return left if left.get("confidence_score", 0.0) > right.get("confidence_score", 0.0) else right
    return left if _is_newer(left, right) else right


def _similar_topic(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_title = left.get("title", "")
    right_title = right.get("title", "")
    jaccard = jaccard_similarity(left_title, right_title)
    ratio = SequenceMatcher(None, normalize_text(left_title), normalize_text(right_title)).ratio()

    shared_entities = set(entity.lower() for entity in left.get("entities", [])) & set(
        entity.lower() for entity in right.get("entities", [])
    )
    same_event = left.get("event_type") == right.get("event_type")
    both_short = len(tokenize(left_title)) <= 4 and len(tokenize(right_title)) <= 4

    return jaccard >= 0.72 or ratio >= 0.86 or (same_event and bool(shared_entities) and not both_short)


def dedupe_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    exact_map: dict[str, dict[str, Any]] = {}
    removed: list[dict[str, Any]] = []

    for record in records:
        normalized_title = normalize_text(record.get("title", ""))
        existing = exact_map.get(normalized_title)
        if not existing:
            exact_map[normalized_title] = record
            continue

        winner = _prefer_record(existing, record)
        loser = record if winner is existing else existing
        loser["pass_fail_reason"] = f"exact_duplicate_of:{winner['id']}"
        loser["duplicate_of"] = winner["id"]
        removed.append(loser)
        exact_map[normalized_title] = winner

    kept = list(exact_map.values())
    final_records: list[dict[str, Any]] = []

    for record in kept:
        similar = next((candidate for candidate in final_records if _similar_topic(candidate, record)), None)
        if not similar:
            final_records.append(record)
            continue

        winner = _prefer_record(similar, record)
        loser = record if winner is similar else similar
        loser["pass_fail_reason"] = f"near_duplicate_of:{winner['id']}"
        loser["duplicate_of"] = winner["id"]
        removed.append(loser)

        if winner is record:
            final_records = [winner if item["id"] == similar["id"] else item for item in final_records]

    final_records.sort(key=lambda item: (item.get("confidence_score", 0.0), item.get("published_at", "")), reverse=True)
    return final_records, removed
