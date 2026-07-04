from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

from .common import detect_visual_type, extract_meta_preview, search_duckduckgo


def search(record: dict, config: dict[str, Any]) -> list[dict[str, str]]:
    queries = list(record.get("visual_queries", [])) or ["reaction gif meme", "football reaction gif"]
    results: list[dict[str, str]] = []
    for query in queries[:2]:
        search_query = f"site:giphy.com {query}"
        try:
            links = search_duckduckgo(search_query, config)
        except Exception:
            continue
        for link in links[: config.get("max_candidates_per_query", 4)]:
            if "giphy.com" not in link:
                continue
            meta = extract_meta_preview(link, config)
            image_url = meta.get("og:image") or meta.get("twitter:image", "")
            title = meta.get("og:title", "")
            caption = meta.get("og:description", "")
            if not image_url:
                continue
            results.append(
                {
                    "source_platform": "giphy",
                    "source_url": link,
                    "source_account_or_subreddit": "giphy",
                    "caption_or_post_text": caption or title,
                    "image_url": image_url,
                    "query_used": search_query,
                    "source_title": title,
                    "visual_source_type": detect_visual_type(f"{title} {caption} giphy reaction gif"),
                    "source_rank": 5,
                    "rights_review_note": "Review before posting. Giphy still thumbnail used as reaction reference.",
                }
            )
    return results
