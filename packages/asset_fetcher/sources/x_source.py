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
        f"site:x.com {title} meme",
        f"site:twitter.com {title} meme",
        f"site:x.com {main or team} fans reaction meme",
        f"site:x.com football fans reaction meme"
    ]


def search(record: dict, config: dict[str, Any]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for query in build_queries(record)[: min(3, config.get("max_queries_per_item", 5))]:
        try:
            links = search_duckduckgo(query, config)
        except Exception:
            continue
        for link in links[: config.get("max_candidates_per_query", 4)]:
            if not any(host in link for host in ["x.com/", "twitter.com/"]):
                continue
            if "/status/" not in link:
                continue
            meta = extract_meta_preview(link, config)
            image_url = meta.get("og:image") or meta.get("twitter:image", "")
            if not image_url:
                continue
            caption = meta.get("og:description", "")
            title = meta.get("og:title", "")
            results.append(
                {
                    "source_platform": "x",
                    "source_url": link,
                    "source_account_or_subreddit": safe_account_from_url(link),
                    "caption_or_post_text": caption or title,
                    "image_url": image_url,
                    "query_used": query,
                    "source_title": title,
                    "visual_source_type": detect_visual_type(f"{title} {caption} tweet meme reaction"),
                    "source_rank": 1,
                    "rights_review_note": "Review before posting. Original X/Twitter media may require permission and context check.",
                }
            )
    return results


def build_trend_queries() -> list[str]:
    return [
        'site:x.com World Cup meme',
        'site:x.com "World Cup reaction"',
        'site:x.com "World Cup fans reaction"',
        'site:x.com "World Cup Twitter reaction"',
        'site:x.com "VAR meme" football',
        'site:x.com "referee meme" football',
        'site:x.com "late goal meme" football',
        'site:x.com "draw reaction meme" football',
        'site:x.com "upset reaction meme" football',
        'site:twitter.com "World Cup Reddit meme"',
    ]


def search_trends(config: dict[str, Any], limit: int = 10) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for query in build_trend_queries():
        try:
            links = search_duckduckgo(query, config)
        except Exception:
            continue
        for link in links[: max(2, min(4, limit))]:
            if not any(host in link for host in ["x.com/", "twitter.com/"]):
                continue
            meta = extract_meta_preview(link, config)
            title = (meta.get("og:title", "") or "").strip()
            description = (meta.get("og:description", "") or "").strip()
            topic = title or description or query.replace("site:x.com", "").replace("site:twitter.com", "").strip()
            if not topic:
                continue
            items.append(
                {
                    "topic": topic[:180],
                    "context": description[:280] or topic[:280],
                    "platform": "x",
                    "source": "X search",
                    "source_url": link,
                    "detected_at": now_iso(),
                    "category": "football_social_trend",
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
