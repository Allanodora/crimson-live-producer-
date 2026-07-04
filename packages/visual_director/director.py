from __future__ import annotations

from typing import Any

from .live import FastVisualDirector


def process_sentence(text: str) -> dict[str, Any]:
    processed = FastVisualDirector().process(text)
    return processed["result"]
