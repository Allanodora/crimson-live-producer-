# Migration Report

## 1. What Was Copied

### Direct copy clusters

- `shorts_generator/`
  - `__init__.py`
  - `config.py`
  - `highlights.py`
  - `notes.py`
  - `exports.py`
  - `captions.py`
  - `longform.py`
  - `pipeline.py`
  - `local/__init__.py`
  - `local/transcriber.py`
  - `local/clipper.py`
  - `local/llm.py`
- `SnapCaption`
  - `pro_caption_timing.py`
  - `addons/smart_caption_placement/__init__.py`
  - `addons/smart_caption_placement/engine.py`
- `Crimson Live Jamie`
  - `lib/db.js`
  - `lib/profanity.js`
  - `lib/ratelimit.js`
- `TrendStage watch`
  - `config.py`
  - `scoring/content_scorer.py`
  - `scoring/two_tier_scorer.py`
  - `source_fetchers/rss_fetcher.py`
  - `source_fetchers/rss_feed_manager.py`
  - `source_fetchers/google_trends.py`
  - `pipeline/ai_writer.py`
- `Crimson engine src cluster`
  - `src/__init__.py`
  - `src/pipeline_utils.py`
  - `src/deduper.py`
  - `src/angle_picker.py`
  - `src/understander.py`
  - `src/visual_intent.py`
  - `src/visual_query_builder.py`
  - `src/visual_ranker.py`
  - `src/emoji_render.py`
- `agent memory`
  - `memory_plugins.py`

### Supporting dependency copies to preserve unchanged imports

- `src/visual_cache.py`
- `src/pipeline_config.py`

These two were copied so `src.visual_ranker` can still import unchanged.

### Tests and repo scaffolding

- `tests/test_notes_and_highlights.py`
- `tests/run_smoke_checks.py`
- package `__init__.py` files
- `.gitignore`
- `README.md`

## 2. Where It Was Placed

- `shorts_generator/*` → `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/shorts_generator/`
- `SnapCaption` reusable core → `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/snapcaption/`
- `Crimson Live Jamie` reusable libs → `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/live_jamie/lib/`
- `TrendStage watch` reusable modules → `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/trendstage_watch/`
- `Crimson engine src cluster` → `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/crimson_engine/src/`
- `agent memory` → `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/agent_memory/`
- copied tests → `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/tests/`

## 3. Any Imports That Still Need Adapters

### Path bootstrap still required

- The unchanged Crimson cluster still imports `src.*`.
  - Current workaround: add `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/crimson_engine` to `PYTHONPATH`.
- `trendstage_watch/scoring/*.py` still expects `import config as CONFIG`.
  - Current workaround: add `/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/trendstage_watch` to `PYTHONPATH`.

### Environment dependencies still required

- `shorts_generator.*` requires `python-dotenv`.
- `src.visual_cache`, `src.visual_ranker`, `src.emoji_render` require `Pillow`.
- `snapcaption.addons.smart_caption_placement.engine` requires `numpy`.
- `trendstage_watch.source_fetchers.*` requires `requests`.
- `trendstage_watch/source_fetchers/google_trends.py` will also need `pytrends` at runtime when executed.
- `packages/live_jamie/lib/db.js` requires `better-sqlite3` at runtime.

### Not adapted yet by design

- No package renames were applied.
- No imports were rewritten.
- No dependency installers were added.
- No runtime integration layer exists yet for the future `visual_director`.

## 4. What Tests Still Pass

### Passed

- `python3 -m py_compile` passed for all copied Python modules and test files.
- `node --check` passed for:
  - `packages/live_jamie/lib/db.js`
  - `packages/live_jamie/lib/profanity.js`
  - `packages/live_jamie/lib/ratelimit.js`
- `tests/run_smoke_checks.py` successfully imported:
  - `src.pipeline_utils`
  - `src.deduper`
  - `src.angle_picker`
  - `src.understander`
  - `src.visual_intent`
  - `src.visual_query_builder`
  - `snapcaption.pro_caption_timing`
  - `trendstage_watch.scoring.content_scorer`
  - `trendstage_watch.scoring.two_tier_scorer`
  - `trendstage_watch.pipeline.ai_writer`
  - `agent_memory.memory_plugins`
  - `tests` package

### Blocked by missing environment dependencies

- `shorts_generator.*` imports blocked by missing `dotenv`
- `src.visual_cache`, `src.visual_ranker`, `src.emoji_render` blocked by missing `PIL`
- `snapcaption.addons.smart_caption_placement.engine` blocked by missing `numpy`
- `trendstage_watch.source_fetchers.*` blocked by missing `requests`
- copied `tests/test_notes_and_highlights.py` import blocked indirectly by missing `dotenv`

## 5. What Modules Are Reference-Only

These were intentionally not copied into the new repo because they are too coupled to old app structure, UI, or incomplete orchestration:

- `/Users/allanodora/Documents/crimson content engine/src/collector.py`
- `/Users/allanodora/Documents/crimson content engine/src/trend_collector.py`
- `/Users/allanodora/Documents/crimson content engine/src/asset_registry.py`
- `/Users/allanodora/Documents/crimson content engine/src/visual_retriever.py`
- `/Users/allanodora/Documents/crimson content engine/src/generator_image.py`
- `/Users/allanodora/Documents/crimson content engine/src/generator_video.py`
- `/Users/allanodora/Documents/crimson content engine/src/meme_director.py`
- `/Users/allanodora/Documents/crimson content engine/fikir-overlay/server.js`
- `/Users/allanodora/Projects/SnapCaption/src/caption_studio_app.py`
- `/Users/allanodora/Projects/SnapCaption-Pipeline/pipeline.py`
- `/Users/allanodora/Downloads/crimson-command-center-v1/app/main.py`
- `/Users/allanodora/Projects/agent-crimson/app/football_tools.py`
- `/Users/allanodora/Projects/agent-crimson/app/skills_loader.py`
- `/Users/allanodora/Downloads/footy-banter-local/backend/server.js`
- `/Users/allanodora/Downloads/footy-banter-local/backend/feeds.js`
- `/Users/allanodora/Desktop/multi-space/main.js`
- `/Users/allanodora/Desktop/multi-space/preload.js`

## 6. The Next Missing Module

- `visual_director`

This repo now has the migrated building blocks, but it does not yet have the clean orchestration module that should choose visuals, route rendering, and connect the migrated content-analysis stack to the migrated video/caption stack.
