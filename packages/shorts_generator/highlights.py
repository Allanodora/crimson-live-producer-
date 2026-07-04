"""Local highlight detection using transcript heuristics with optional Ollama reranking."""
import re
from typing import Dict, List, Tuple

from .local.llm import rerank_highlights_with_ollama

TRIGGER_PHRASES = {
    "show this": 18,
    "pull up": 16,
    "look at": 12,
    "according to": 10,
    "real or cap": 22,
    "put this on screen": 20,
    "nobody talks about": 18,
    "here's the thing": 8,
    "the truth is": 10,
    "you won't believe": 15,
    "crazy": 6,
    "insane": 6,
    "secret": 12,
    "mistake": 9,
}


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _window_score(segments: List[Dict], start_idx: int, end_idx: int) -> Tuple[int, str, str]:
    chosen = segments[start_idx:end_idx]
    joined = _normalize_text(" ".join(segment.get("text", "") for segment in chosen))
    lower = joined.lower()
    score = 35
    reasons = []

    word_count = len(joined.split())
    duration = max(1.0, chosen[-1]["end"] - chosen[0]["start"])
    density = word_count / duration
    score += min(18, int(density * 3))
    if density > 2.6:
        reasons.append("dense delivery")

    if "?" in joined:
        score += 6
        reasons.append("question hook")
    if re.search(r"\b\d+[%x]?\b", joined):
        score += 8
        reasons.append("specific claim")
    if re.search(r"\b(i was wrong|i changed my mind|turns out|actually)\b", lower):
        score += 10
        reasons.append("reversal")
    if re.search(r"\b(but|however|except|until)\b", lower):
        score += 6
        reasons.append("tension")

    trigger_hits = []
    for phrase, weight in TRIGGER_PHRASES.items():
        if phrase in lower:
            score += weight
            trigger_hits.append(phrase)
    if trigger_hits:
        reasons.append("trigger phrase")

    hook_sentence = joined.split(".")[0].strip() if "." in joined else joined
    hook_sentence = hook_sentence[:160].strip(" -")
    reason = ", ".join(reasons[:3]) if reasons else "strong standalone moment"
    return max(0, min(100, score)), hook_sentence or joined[:160], reason


def _candidate_windows(segments: List[Dict], min_clip_seconds: int, max_clip_seconds: int) -> List[Dict]:
    candidates = []
    total = len(segments)
    for start_idx in range(total):
        start_time = float(segments[start_idx]["start"])
        for end_idx in range(start_idx + 1, total + 1):
            end_time = float(segments[end_idx - 1]["end"])
            duration = end_time - start_time
            if duration < min_clip_seconds:
                continue
            if duration > max_clip_seconds:
                break
            score, hook_sentence, virality_reason = _window_score(segments, start_idx, end_idx)
            text = _normalize_text(" ".join(seg.get("text", "") for seg in segments[start_idx:end_idx]))
            candidates.append(
                {
                    "title": hook_sentence[:70] or f"Highlight {len(candidates) + 1}",
                    "start_time": start_time,
                    "end_time": end_time,
                    "score": score,
                    "hook_sentence": hook_sentence,
                    "virality_reason": virality_reason,
                    "transcript_text": text,
                }
            )
            if len(candidates) >= 300:
                return candidates
    return candidates


def dedupe_highlights(highlights: List[Dict]) -> List[Dict]:
    ranked = sorted(highlights, key=lambda item: int(item.get("score", 0)), reverse=True)
    kept: List[Dict] = []
    for item in ranked:
        start = float(item["start_time"])
        end = float(item["end_time"])
        duration = max(0.001, end - start)
        overlap_found = False
        for kept_item in kept:
            overlap = min(end, float(kept_item["end_time"])) - max(start, float(kept_item["start_time"]))
            if overlap <= 0:
                continue
            if overlap / duration > 0.55:
                overlap_found = True
                break
        if not overlap_found:
            kept.append(item)
    return kept


def get_highlights(
    transcript: Dict,
    num_clips: int = 5,
    min_clip_seconds: int = 25,
    max_clip_seconds: int = 55,
) -> Dict:
    segments = transcript.get("segments", [])
    if not segments:
        return {"highlights": []}

    candidates = _candidate_windows(segments, min_clip_seconds=min_clip_seconds, max_clip_seconds=max_clip_seconds)
    deduped = dedupe_highlights(candidates)
    reranked = rerank_highlights_with_ollama(
        deduped[: max(num_clips * 3, 10)],
        transcript_excerpt="\n".join(
            f"[{segment['start']:.1f}] {segment['text']}" for segment in segments[:150]
        ),
    )
    final_ranked = dedupe_highlights(reranked + deduped[max(num_clips * 3, 10):])
    cleaned = []
    for item in final_ranked[: max(num_clips * 2, 10)]:
        cleaned.append(
            {
                "title": item["title"],
                "start_time": item["start_time"],
                "end_time": item["end_time"],
                "score": item["score"],
                "hook_sentence": item["hook_sentence"],
                "virality_reason": item["virality_reason"],
            }
        )
    return {"highlights": cleaned}
