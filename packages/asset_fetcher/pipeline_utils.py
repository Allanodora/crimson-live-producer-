from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any


TOKEN_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "has",
    "have",
    "if",
    "in",
    "into",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "was",
    "were",
    "will",
    "with",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_text(value: str) -> str:
    return " ".join((value or "").lower().split())


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def parse_datetime(value: str) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None

    for candidate in [raw, raw.replace("Z", "+00:00")]:
        try:
            parsed = datetime.fromisoformat(candidate)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    try:
        parsed = parsedate_to_datetime(raw)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        return None


def to_iso_or_blank(value: str) -> str:
    parsed = parse_datetime(value)
    if not parsed:
        return ""
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9']+", normalize_text(text))
    return [token for token in tokens if token not in TOKEN_STOPWORDS and len(token) > 2]


def jaccard_similarity(left: str, right: str) -> float:
    left_tokens = set(tokenize(left))
    right_tokens = set(tokenize(right))
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def stable_record_id(source: str, title: str, published_at: str) -> str:
    digest = hashlib.sha1(f"{source}|{title}|{published_at}".encode("utf-8")).hexdigest()[:10]
    return f"item_{digest}"


def hashtagify(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 ]+", " ", value or "")
    parts = [part for part in cleaned.title().split() if part]
    return "#" + "".join(parts[:3]) if parts else ""
