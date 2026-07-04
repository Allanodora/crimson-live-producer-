from __future__ import annotations

import re
from difflib import SequenceMatcher, get_close_matches
from typing import Iterable

from .models import EntityRecord, ResolvedEntity


GENERIC_CLUB_TOKENS = {
    "united",
    "city",
    "fc",
    "sc",
    "sporting",
    "athletic",
    "rovers",
    "town",
    "county",
}


def _normalize(value: str) -> str:
    return " ".join((value or "").lower().split())


def _phrase_tokens(value: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", _normalize(value))


def _meaningful_tokens(value: str) -> list[str]:
    return [token for token in _phrase_tokens(value) if token not in GENERIC_CLUB_TOKENS]


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_text = _normalize(text)
    normalized_phrase = _normalize(phrase)
    if not normalized_text or not normalized_phrase:
        return False
    pattern = rf"(?<![a-z0-9']){re.escape(normalized_phrase)}(?![a-z0-9'])"
    return re.search(pattern, normalized_text) is not None


def _reject_generic_club_match(record: EntityRecord, alias: str) -> bool:
    if record.entity_type != "club":
        return False
    tokens = _phrase_tokens(alias)
    return bool(tokens) and not _meaningful_tokens(alias)


def build_alias_index(records: Iterable[EntityRecord], alias_map: dict[str, list[str]]) -> dict[str, EntityRecord]:
    index: dict[str, EntityRecord] = {}
    for record in records:
        names = {record.name.lower(), *(alias.lower() for alias in record.aliases)}
        for alias in alias_map.get(record.entity_id.lower(), []):
            names.add(alias.lower())
        for name in names:
            index[name] = record
    return index


def resolve_entities(text: str, alias_index: dict[str, EntityRecord]) -> list[ResolvedEntity]:
    lowered = _normalize(text)
    resolved: list[ResolvedEntity] = []
    seen_ids: set[str] = set()

    for alias, record in alias_index.items():
        if record.entity_id in seen_ids:
            continue
        if not _contains_phrase(lowered, alias):
            continue
        if _reject_generic_club_match(record, alias):
            continue
        confidence = 0.99 if alias == record.name.lower() else 0.94
        resolved.append(
            ResolvedEntity(
                entity_id=record.entity_id,
                name=record.name,
                entity_type=record.entity_type,
                match=alias,
                confidence=confidence,
                metadata=record.metadata,
            )
        )
        seen_ids.add(record.entity_id)

    if resolved:
        return sorted(resolved, key=lambda item: item.confidence, reverse=True)

    tokens = [token.strip(" ?!,.") for token in lowered.split() if token.strip(" ?!,.")]
    if not tokens:
        return []

    universe = list(alias_index.keys())
    for size in range(min(4, len(tokens)), 0, -1):
        for start in range(0, len(tokens) - size + 1):
            candidate = " ".join(tokens[start : start + size])
            matches = get_close_matches(candidate, universe, n=1, cutoff=0.84)
            if not matches:
                continue
            alias = matches[0]
            record = alias_index[alias]
            if record.entity_id in seen_ids:
                continue
            if record.entity_type == "club":
                if _reject_generic_club_match(record, alias):
                    continue
                if not _meaningful_tokens(candidate):
                    continue
            confidence = max(0.75, SequenceMatcher(None, candidate, alias).ratio())
            resolved.append(
                ResolvedEntity(
                    entity_id=record.entity_id,
                    name=record.name,
                    entity_type=record.entity_type,
                    match=candidate,
                    confidence=confidence,
                    metadata=record.metadata,
                )
            )
            seen_ids.add(record.entity_id)

    return sorted(resolved, key=lambda item: item.confidence, reverse=True)
