from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "sources.json"
MEME_ASSETS_CONFIG_PATH = ROOT / "config" / "meme_assets.json"
VISUAL_SOURCES_CONFIG_PATH = ROOT / "config" / "visual_sources.json"
COLLECTED_PATH = ROOT / "data" / "collected.json"
RECORDS_PATH = ROOT / "data" / "content_records.json"
SOCIAL_INPUTS_PATH = ROOT / "data" / "social_inputs.json"
TRENDING_INPUTS_PATH = ROOT / "data" / "trending_inputs.json"
MANUAL_TREND_EXPORTS_DIR = ROOT / "data" / "manual_trend_exports"
SKIPPED_PATH = ROOT / "output" / "skipped_items.json"
GENERATED_PATH = ROOT / "output" / "generated_items.json"
RUN_SUMMARY_PATH = ROOT / "output" / "run_summary.json"
USED_VISUALS_PATH = ROOT / "output" / "used_visuals.json"
QUALITY_REPORT_PATH = ROOT / "output" / "quality_report.md"
REVIEW_DASHBOARD_PATH = ROOT / "output" / "review_dashboard.html"
VALIDATION_REPORT_PATH = ROOT / "output" / "validation_report.json"
VISUAL_REPORT_PATH = ROOT / "output" / "visual_report.md"
PENDING_REVIEW_DIR = ROOT / "drafts" / "pending_review"
APPROVED_DIR = ROOT / "drafts" / "approved"
REJECTED_DIR = ROOT / "drafts" / "rejected"
VISUAL_CACHE_DIR = ROOT / "assets" / "visual_cache"
VISUAL_CACHE_RAW_DIR = VISUAL_CACHE_DIR / "raw"
VISUAL_CACHE_SELECTED_DIR = VISUAL_CACHE_DIR / "selected"
VISUAL_CACHE_REJECTED_DIR = VISUAL_CACHE_DIR / "rejected"
VISUAL_CACHE_INDEX_PATH = VISUAL_CACHE_DIR / "index.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "brand_name": "THE CRIMSON CHIN POST",
    "confidence_threshold": 0.72,
    "max_items_per_run": 6,
    "max_collected_items": 80,
    "default_source_mode": "auto",
    "source_priority": ["trends", "rss", "social"],
    "allow_reused_templates": False,
    "quality_gates": {
        "confidence_score": 0.72,
        "postability_score": 0.72,
        "meme_readability_score": 0.75,
        "punchline_score": 0.70,
        "visual_simplicity_score": 0.75,
    },
    "output_formats_enabled": {
        "image": True,
        "video": False,
        "caption": True,
        "metadata": True,
    },
    "templates_enabled": [
        "REAL OR CAP?",
        "PAIN METER",
        "INTERNET COURT",
        "THIS AGED BADLY",
        "WE ARE NOT DOING THIS AGAIN",
        "BREAKING DOWN WHAT HAPPENED",
        "WHO COOKED HERE?",
    ],
    "keywords": {},
    "social_inputs_enabled": True,
    "feeds": [],
}

REQUIRED_RECORD_FIELDS = [
    "id",
    "source",
    "title",
    "link",
    "published_at",
    "summary",
    "entities",
    "event_type",
    "tone",
    "why_people_care",
    "platform",
    "input_type",
    "social_input",
    "meme_concept",
    "meme_format",
    "asset_filename",
    "asset_category",
    "visual_source_platform",
    "visual_source_account",
    "visual_caption_or_post_text",
    "visual_source_type",
    "rights_review_note",
    "visual_source_url",
    "visual_query_used",
    "visual_local_path",
    "visual_choice_reason",
    "visual_fallback_used",
    "visual_metaphor",
    "setup_text",
    "punchline_text",
    "on_screen_text",
    "required_assets",
    "asset_style",
    "postability_score",
    "meme_readability_score",
    "punchline_score",
    "context_match_score",
    "visual_simplicity_score",
    "visual_idea",
    "recognizability_score",
    "reaction_strength_score",
    "meme_familiarity_score",
    "visual_kind",
    "layout_layers",
    "primary_subject",
    "secondary_subject",
    "club_or_team",
    "player_or_manager",
    "action",
    "stakes",
    "meme_angle",
    "best_format",
    "template_used",
    "confidence_score",
    "pass_fail_reason",
    "caption",
    "hook",
    "debate_question",
    "caption_style",
    "caption_structure_used",
    "repeated_phrase_warning",
    "hashtags",
    "safety_notes",
]


def load_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    config = dict(DEFAULT_CONFIG)
    config.update(raw)

    default_outputs = dict(DEFAULT_CONFIG["output_formats_enabled"])
    default_outputs.update(raw.get("output_formats_enabled", {}))
    config["output_formats_enabled"] = default_outputs

    quality_gates = dict(DEFAULT_CONFIG["quality_gates"])
    quality_gates.update(raw.get("quality_gates", {}))
    config["quality_gates"] = quality_gates

    keywords = raw.get("keywords", {})
    if isinstance(keywords, list):
        keywords = {"general": keywords}
    config["keywords"] = keywords
    return config


def ensure_directories() -> None:
    for directory in [
        ROOT / "assets",
        ROOT / "assets" / "meme_templates",
        ROOT / "assets" / "reaction_images",
        ROOT / "assets" / "movie_stills",
        ROOT / "assets" / "backgrounds",
        VISUAL_CACHE_DIR,
        VISUAL_CACHE_RAW_DIR,
        VISUAL_CACHE_SELECTED_DIR,
        VISUAL_CACHE_REJECTED_DIR,
        ROOT / "config",
        ROOT / "data",
        MANUAL_TREND_EXPORTS_DIR,
        ROOT / "drafts",
        ROOT / "output",
        ROOT / "templates",
        PENDING_REVIEW_DIR,
        APPROVED_DIR,
        REJECTED_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)


def all_draft_dirs() -> list[Path]:
    return [PENDING_REVIEW_DIR, APPROVED_DIR, REJECTED_DIR]
