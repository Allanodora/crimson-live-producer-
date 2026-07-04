from __future__ import annotations

from pathlib import Path
from typing import Any


PACKAGE_ROOT = Path(__file__).resolve().parent
ASSET_DIR = PACKAGE_ROOT / "assets"
VISUAL_CACHE_DIR = ASSET_DIR / "visual_cache"
VISUAL_CACHE_RAW_DIR = VISUAL_CACHE_DIR / "raw"
VISUAL_CACHE_SELECTED_DIR = VISUAL_CACHE_DIR / "selected"
VISUAL_CACHE_REJECTED_DIR = VISUAL_CACHE_DIR / "rejected"
VISUAL_CACHE_INDEX_PATH = VISUAL_CACHE_DIR / "index.json"

DEFAULT_VISUAL_SOURCE_CONFIG: dict[str, Any] = {
    "enabled_sources": [
        "local_assets",
        "reddit",
        "x",
        "instagram",
        "giphy",
        "tenor",
        "knowyourmeme",
        "web",
    ],
    "download_timeout": 4,
    "max_queries_per_item": 2,
    "max_candidates_per_query": 4,
    "min_width": 600,
    "min_height": 600,
    "user_agent": "crimson-live-producer/0.1",
}


def ensure_directories() -> None:
    for directory in [
        ASSET_DIR,
        VISUAL_CACHE_DIR,
        VISUAL_CACHE_RAW_DIR,
        VISUAL_CACHE_SELECTED_DIR,
        VISUAL_CACHE_REJECTED_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)
