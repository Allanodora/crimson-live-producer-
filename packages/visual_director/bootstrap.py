from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES_DIR = REPO_ROOT / "packages"


def configure_import_paths() -> None:
    for path in [
        REPO_ROOT,
        PACKAGES_DIR,
        PACKAGES_DIR / "crimson_engine",
        PACKAGES_DIR / "trendstage_watch",
    ]:
        text = str(path)
        if text not in sys.path:
            sys.path.insert(0, text)

