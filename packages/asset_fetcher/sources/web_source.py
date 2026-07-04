from __future__ import annotations

from typing import Any

from .common import detect_visual_type, extract_meta_preview, search_duckduckgo


def build_queries(record: dict) -> list[str]:
    if record.get("visual_queries"):
        return list(record["visual_queries"])
    title = record.get("title", "")
    context = record.get("social_input", {}).get("context") or record.get("summary", "")
    return [
        f"{title} meme reaction image",
        f"{context} viral reaction image",
        "football meme reaction image",
    ]


def search(record: dict, config: dict[str, Any]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for query in build_queries(record)[: config.get("max_queries_per_item", 3)]:
        try:
            links = search_duckduckgo(query, config)
        except Exception:
            continue
        for link in links[: config.get("max_candidates_per_query", 3)]:
            meta = extract_meta_preview(link, config)
            image_url = meta.get("og:image") or meta.get("twitter:image", "")
            if not image_url:
                continue
            caption = meta.get("og:description", "")
            title = meta.get("og:title", "")
            results.append(
                {
                    "source_platform": "web",
                    "source_url": link,
                    "source_account_or_subreddit": "",
                    "caption_or_post_text": caption or title,
                    "image_url": image_url,
                    "query_used": query,
                    "source_title": title,
                    "visual_source_type": detect_visual_type(f"{title} {caption} web reaction image"),
                    "source_rank": 8,
                    "rights_review_note": "Review before posting. Generic web image is a fallback and needs rights/context review.",
                }
            )
    return results
