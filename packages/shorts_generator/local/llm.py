"""Optional local LLM backend via Ollama."""
import json
from typing import List, Optional
from urllib import error, request

from ..config import OLLAMA_BASE_URL, OLLAMA_MODEL


def ollama_available(model: Optional[str] = None) -> bool:
    chosen_model = (model or OLLAMA_MODEL).strip()
    if not chosen_model:
        return False
    try:
        with request.urlopen(f"{OLLAMA_BASE_URL}/api/tags", timeout=2) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return False
    models = payload.get("models", [])
    return any((item.get("name") or "").split(":")[0] == chosen_model.split(":")[0] for item in models)


def call_ollama(prompt: str, model: Optional[str] = None) -> str:
    chosen_model = (model or OLLAMA_MODEL).strip()
    if not chosen_model:
        raise RuntimeError("OLLAMA_MODEL is not set.")

    payload = json.dumps(
        {
            "model": chosen_model,
            "stream": False,
            "prompt": prompt,
            "format": "json",
        }
    ).encode("utf-8")
    req = request.Request(
        f"{OLLAMA_BASE_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except error.URLError as exc:
        raise RuntimeError(f"Could not reach Ollama at {OLLAMA_BASE_URL}: {exc}") from exc

    return str(body.get("response") or "").strip()


def rerank_highlights_with_ollama(highlights: List[dict], transcript_excerpt: str) -> List[dict]:
    if not highlights or not ollama_available():
        return highlights

    prompt = (
        "You are ranking candidate short-form video clips for YouTube Shorts.\n"
        "Return JSON only in the form {\"scores\":[{\"index\":0,\"score_delta\":0,\"note\":\"...\"}]}.\n"
        "Adjust score_delta between -15 and +15 based on hook strength, payoff, clarity, controversy, "
        "and whether the clip works standalone.\n\n"
        f"Transcript excerpt:\n{transcript_excerpt[:5000]}\n\n"
        f"Candidates:\n{json.dumps(highlights, indent=2)}"
    )
    raw = call_ollama(prompt)
    parsed = json.loads(raw)
    deltas = {
        int(item.get("index")): int(item.get("score_delta", 0))
        for item in parsed.get("scores", [])
        if isinstance(item, dict)
    }
    reranked = []
    for idx, item in enumerate(highlights):
        delta = deltas.get(idx, 0)
        new_score = max(0, min(100, int(item.get("score", 0)) + delta))
        reranked.append({**item, "score": new_score, "llm_delta": delta})
    return reranked
