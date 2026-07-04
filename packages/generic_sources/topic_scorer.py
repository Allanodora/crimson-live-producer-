from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any


SCORING_WEIGHTS = {
    "has_numbers": 15,
    "has_source": 10,
    "is_debatable": 15,
    "is_trending": 15,
    "emotional_trigger": 10,
    "recency": 10,
    "pundit_quote": 5,
    "core_relevant": 10,
    "has_villain": 3,
    "visual_ready": 2,
    "story_potential": 15,
    "has_take_angle": 10,
    "cross_pollination": 10,
    "not_clickbait": 10,
}


class GenericTopicScorer:
    number_patterns = [
        r"\d+%",
        r"\d+\s*(goals?|points?|errors?|wins?|losses?|million|billion)",
        r"#\d+",
        r"\d+/\d+",
        r"\$[\d,]+",
    ]
    clickbait_patterns = [
        r"you won't believe",
        r"what happens next",
        r"mind.?blow",
        r"secret",
        r"leaked",
    ]
    debatable_patterns = [
        r"debate",
        r"controvers",
        r"agree|disagree",
        r"overrated|underrated",
        r"antitrust",
        r"lawsuit",
    ]
    emotional_words = {
        "meltdown", "rage", "furious", "shocked", "stunned", "insane", "wild", "outrage", "scandal", "drama", "slammed", "blasted",
    }

    def score(self, content: dict[str, Any]) -> dict[str, Any]:
        title = str(content.get("title", "") or "").lower()
        description = str(content.get("description", "") or "").lower()
        full_text = f"{title} {description}"
        score = 0
        flags: list[str] = []

        if self._match_any(full_text, self.number_patterns):
            score += SCORING_WEIGHTS["has_numbers"]
            flags.append("has_stats")
        if bool(content.get("url")):
            score += SCORING_WEIGHTS["has_source"]
            flags.append("has_source")
        if self._match_any(full_text, self.debatable_patterns):
            score += SCORING_WEIGHTS["is_debatable"]
            flags.append("debatable")
        if content.get("is_trending"):
            score += SCORING_WEIGHTS["is_trending"]
            flags.append("trending")
        if any(word in full_text for word in self.emotional_words):
            score += SCORING_WEIGHTS["emotional_trigger"]
            flags.append("emotional")
        if content.get("has_image"):
            score += SCORING_WEIGHTS["visual_ready"]
            flags.append("visual_ready")
        if any(token in full_text for token in ("because", "however", "after", "amid", "following", "backlash", "response")):
            score += SCORING_WEIGHTS["story_potential"]
            flags.append("story_potential")
        if any(token in full_text for token in ("here's why", "explained", "what happened", "key points", "timeline")):
            score += SCORING_WEIGHTS["has_take_angle"]
            flags.append("take_angle")
        if not self._match_any(full_text, self.clickbait_patterns):
            score += SCORING_WEIGHTS["not_clickbait"]
            flags.append("legit")
        score += self._recency_score(content.get("timestamp"))
        return {
            "content": content,
            "score": min(score, 100),
            "tier": 1 if score >= 70 else (2 if score >= 45 else 0),
            "flags": flags,
            "verdict": "PASS_T1" if score >= 70 else ("PASS_T2" if score >= 45 else "FAIL"),
        }

    def _match_any(self, text: str, patterns: list[str]) -> bool:
        return any(re.search(pattern, text, re.I) for pattern in patterns)

    def _recency_score(self, timestamp: Any) -> int:
        if not timestamp:
            return 0
        try:
            if isinstance(timestamp, str):
                parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            else:
                parsed = timestamp
            age_hours = (datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds() / 3600
        except Exception:
            return 0
        if age_hours <= 24:
            return SCORING_WEIGHTS["recency"]
        if age_hours <= 48:
            return SCORING_WEIGHTS["recency"] // 2
        if age_hours <= 72:
            return SCORING_WEIGHTS["recency"] // 4
        return 0
