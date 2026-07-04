from __future__ import annotations

import re
from typing import Any


EVENT_TERMS: list[tuple[str, tuple[str, ...], float]] = [
    ("goal", ("goal", "scores", "scored", "equaliser", "winner", "puts them ahead"), 0.95),
    ("save", ("save", "saved", "keeper denies", "stops it"), 0.84),
    ("chance", ("big chance", "close chance", "through on goal", "hits the post"), 0.78),
    ("corner", ("corner", "set piece", "from the flag"), 0.82),
    ("penalty", ("penalty", "spot kick", "from the spot"), 0.92),
    ("yellow", ("yellow", "booked", "booking"), 0.88),
    ("red", ("red card", "sent off", "straight red"), 0.94),
    ("var", ("var", "review", "checked by var"), 0.83),
    ("injury", ("injury", "injured", "treatment", "fitness concern"), 0.79),
    ("substitution", ("substitution", "subbed", "comes off", "comes on", "replaced by"), 0.9),
    ("halftime", ("half time", "halftime", "at the break"), 0.96),
    ("fulltime", ("full time", "fulltime", "final whistle"), 0.97),
]


def detect_event(text: str) -> dict[str, Any]:
    lowered = text.lower().strip()
    for event_type, terms, confidence in EVENT_TERMS:
        if any(term in lowered for term in terms):
            return {
                "event_type": event_type,
                "confidence": confidence,
                "minute": _extract_minute(text),
                "score": _extract_score(text),
            }
    return {
        "event_type": "",
        "confidence": 0.0,
        "minute": _extract_minute(text),
        "score": _extract_score(text),
    }


def _extract_minute(text: str) -> str:
    match = re.search(r"\b(\d{1,3})(?:\+(\d{1,2}))?['’]", text)
    if not match:
        match = re.search(r"\b(\d{1,3})(?:st|nd|rd|th)? minute\b", text, re.I)
    if not match:
        return ""
    base = match.group(1)
    extra = match.group(2) if match.lastindex and match.lastindex >= 2 else None
    return f"{base}+{extra}'" if extra else f"{base}'"


def _extract_score(text: str) -> str:
    match = re.search(r"\b(\d)\s*[-:]\s*(\d)\b", text)
    if not match:
        return ""
    return f"{match.group(1)}-{match.group(2)}"
