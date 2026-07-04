from __future__ import annotations

from importlib import import_module
from typing import Any

__all__ = ["FastVisualDirector", "TimelineStore", "process_sentence"]


def __getattr__(name: str) -> Any:
    if name == "process_sentence":
        return import_module(".director", __name__).process_sentence
    if name == "FastVisualDirector":
        return import_module(".live", __name__).FastVisualDirector
    if name == "TimelineStore":
        return import_module(".timeline", __name__).TimelineStore
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
