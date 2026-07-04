from __future__ import annotations

from typing import Any

from ..pipeline_utils import now_iso
from .common import detect_visual_type, extract_meta_preview, safe_account_from_url, search_duckduckgo


def build_queries(record: dict) -> list[str]:
    if record.get("visual_queries"):
        return list(record["visual_queries"])
    title = record.get("title", "")
    main = record.get("primary_subject", "")
    team = record.get("club_or_team", "")
    return [
        f"site:instagram.com {title} meme",
        f"site:instagram.com football memes {main or team}",
        f"site:instagram.com football fans reaction meme",
        f"site:instagram.com/reel {team or main} football meme"
    ]


def search(record: dict, config: dict[str, Any]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for query in build_queries(record)[: min(3, config.get("max_queries_per_item", 5))]:
        try:
            links = search_duckduckgo(query, config)
        except Exception:
            continue
        for link in links[: config.get("max_candidates_per_query", 4)]:
            if "instagram.com" not in link:
                continue
            if not any(part in link for part in ["/p/", "/reel/", "/reels/"]):
                continue
            meta = extract_meta_preview(link, config)
            image_url = meta.get("og:image") or meta.get("twitter:image", "")
            if not image_url:
                continue
            caption = meta.get("og:description", "")
            title = meta.get("og:title", "")
            results.append(
                {
                    "source_platform": "instagram",
                    "source_url": link,
                    "source_account_or_subreddit": safe_account_from_url(link),
                    "caption_or_post_text": caption or title,
                    "image_url": image_url,
                    "query_used": query,
                    "source_title": title,
                    "visual_source_type": detect_visual_type(f"{title} {caption} instagram reel meme reaction"),
                    "source_rank": 2,
                    "rights_review_note": "Review before posting. Instagram media may require permission and context check.",
                }
            )
    return results


def build_trend_queries() -> list[str]:
    return [
        "site:instagram.com World Cup meme",
        "site:instagram.com World Cup fans reaction",
        "site:instagram.com/reel World Cup meme",
        "site:instagram.com VAR meme football",
        "site:instagram.com late goal meme football",
    ]


def search_trends(config: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for query in build_trend_queries():
        try:
            links = search_duckduckgo(query, config)
        except Exception:
            continue
        for link in links[:3]:
            if "instagram.com" not in link:
                continue
            meta = extract_meta_preview(link, config)
            title = (meta.get("og:title", "") or "").strip()
            description = (meta.get("og:description", "") or "").strip()
            topic = title or description or query.replace("site:instagram.com", "").strip()
            if not topic:
                continue
            items.append(
                {
                    "topic": topic[:180],
                    "context": description[:280] or topic[:280],
                    "platform": "instagram",
                    "source": "Instagram search",
                    "source_url": link,
                    "detected_at": now_iso(),
                    "category": "football_meme_page",
                    "post_count": "",
                    "related_terms": [value for value in [safe_account_from_url(link)] if value],
                    "entities": [],
                    "caption_or_post_text": description[:280],
                    "meme_search_queries": [],
                    "fan_reaction_guess": [],
                    "emotion_guess": "",
                }
            )
            if len(items) >= limit:
                return items
    return items
