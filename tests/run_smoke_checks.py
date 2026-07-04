from __future__ import annotations

import importlib
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGES_DIR = REPO_ROOT / "packages"

# Preserve unchanged import expectations.
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(PACKAGES_DIR))
sys.path.insert(0, str(PACKAGES_DIR / "crimson_engine"))
sys.path.insert(0, str(PACKAGES_DIR / "trendstage_watch"))


MODULES = [
    "shorts_generator.pipeline",
    "shorts_generator.highlights",
    "shorts_generator.notes",
    "shorts_generator.exports",
    "shorts_generator.captions",
    "shorts_generator.longform",
    "shorts_generator.local.transcriber",
    "shorts_generator.local.clipper",
    "shorts_generator.local.llm",
    "src.pipeline_utils",
    "src.deduper",
    "src.angle_picker",
    "src.understander",
    "src.visual_intent",
    "src.visual_query_builder",
    "src.visual_cache",
    "src.visual_ranker",
    "src.emoji_render",
    "snapcaption.pro_caption_timing",
    "snapcaption.addons.smart_caption_placement.engine",
    "trendstage_watch.scoring.content_scorer",
    "trendstage_watch.scoring.two_tier_scorer",
    "trendstage_watch.source_fetchers.rss_fetcher",
    "trendstage_watch.source_fetchers.rss_feed_manager",
    "trendstage_watch.source_fetchers.google_trends",
    "trendstage_watch.pipeline.ai_writer",
    "agent_memory.memory_plugins",
]


def main() -> int:
    failures: list[tuple[str, str]] = []
    for name in MODULES:
        try:
            importlib.import_module(name)
            print(f"OK  {name}")
        except Exception as exc:  # noqa: BLE001
            failures.append((name, f"{type(exc).__name__}: {exc}"))
            print(f"FAIL {name} -> {type(exc).__name__}: {exc}")

    try:
        from tests.test_notes_and_highlights import (  # type: ignore
            test_generate_auto_jamie_notes_detects_phrases,
            test_get_highlights_returns_ranked_candidates,
        )
    except Exception as exc:  # noqa: BLE001
        failures.append(("copied tests import", f"{type(exc).__name__}: {exc}"))
        print(f"FAIL copied tests import -> {type(exc).__name__}: {exc}")
        test_generate_auto_jamie_notes_detects_phrases = None
        test_get_highlights_returns_ranked_candidates = None

    if test_generate_auto_jamie_notes_detects_phrases is not None:
        try:
            test_generate_auto_jamie_notes_detects_phrases()
            print("OK  copied test_generate_auto_jamie_notes_detects_phrases")
        except Exception as exc:  # noqa: BLE001
            failures.append(("copied test_generate_auto_jamie_notes_detects_phrases", str(exc)))
            print(f"FAIL copied test_generate_auto_jamie_notes_detects_phrases -> {exc}")

    if test_get_highlights_returns_ranked_candidates is not None:
        try:
            test_get_highlights_returns_ranked_candidates()
            print("OK  copied test_get_highlights_returns_ranked_candidates")
        except Exception as exc:  # noqa: BLE001
            failures.append(("copied test_get_highlights_returns_ranked_candidates", str(exc)))
            print(f"FAIL copied test_get_highlights_returns_ranked_candidates -> {exc}")

    try:
        import tests  # noqa: F401
        print("OK  tests package import")
    except Exception as exc:  # noqa: BLE001
        failures.append(("tests package import", f"{type(exc).__name__}: {exc}"))
        print(f"FAIL tests package import -> {type(exc).__name__}: {exc}")

    if failures:
        print("\nFailures:")
        for name, err in failures:
            print(f"- {name}: {err}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
