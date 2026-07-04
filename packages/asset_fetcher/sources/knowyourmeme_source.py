from __future__ import annotations

from typing import Any

from .common import detect_visual_type, extract_meta_preview, search_duckduckgo


def search(record: dict, config: dict[str, Any]) -> list[dict[str, str]]:
    queries = list(record.get("visual_queries", [])) or [f"{record.get('title', '')} meme template"]
    results: list[dict[str, str]] = []
    for query in queries[:2]:
        search_query = f"site:knowyourmeme.com {query}"
        try:
            links = search_duckduckgo(search_query, config)
        except Exception:
            continue
        for link in links[: config.get("max_candidates_per_query", 4)]:
            if "knowyourmeme.com" not in link:
                continue
            meta = extract_meta_preview(link, config)
            image_url = meta.get("og:image") or meta.get("twitter:image", "")
            title = meta.get("og:title", "")
            caption = meta.get("og:description", "")
            if not image_url:
                continue
            results.append(
                {
                    "source_platform": "knowyourmeme",
                    "source_url": link,
                    "source_account_or_subreddit": "knowyourmeme",
                    "caption_or_post_text": caption or title,
                    "image_url": image_url,
                    "query_used": search_query,
                    "source_title": title,
                    "visual_source_type": detect_visual_type(f"{title} {caption} know your meme template reaction"),
                    "visual_type": "meme_template",
                    "source_rank": 3,
                    "rights_review_note": "Review before posting. Know Your Meme result is a reference/template candidate, not an automatic repost.",
                }
            )
    return results
