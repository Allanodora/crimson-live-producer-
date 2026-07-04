from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

from ..pipeline_utils import now_iso, strip_html, to_iso_or_blank
from .common import detect_visual_type, http_get


SUBREDDITS = [
    "soccercirclejerk",
    "soccer",
    "Gunners",
    "chelseafc",
    "PremierLeague",
    "footballmemes",
    "soccermemes",
]


def build_queries(record: dict) -> list[str]:
    if record.get("visual_queries"):
        return list(record["visual_queries"])
    title = record.get("title", "")
    main = record.get("primary_subject", "")
    team = record.get("club_or_team", "")
    return [
        f"{title} meme",
        f"{team or main} meme",
        f"{main or team} reaction",
        "football fan reaction meme",
    ]


def target_subreddits(record: dict) -> list[str]:
    text = f"{record.get('title', '')} {record.get('summary', '')} {record.get('club_or_team', '')}".lower()
    targets = ["soccercirclejerk", "soccer"]
    if "arsenal" in text or "gunners" in text:
        targets.append("Gunners")
    if "chelsea" in text:
        targets.append("chelseafc")
    if "premier" in text or "man city" in text or "england" in text:
        targets.append("PremierLeague")
    if "meme" in text or "reaction" in text or "controversy" in text:
        targets.append("footballmemes")
    deduped: list[str] = []
    for subreddit in targets:
        if subreddit in SUBREDDITS and subreddit not in deduped:
            deduped.append(subreddit)
    return deduped or ["soccercirclejerk", "soccer"]


def search(record: dict, config: dict[str, Any]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    per_query = config.get("max_candidates_per_query", 4)
    for subreddit in target_subreddits(record):
        for query in build_queries(record)[:2]:
            url = f"https://www.reddit.com/r/{subreddit}/search.json?q={quote_plus(query)}&restrict_sr=1&sort=relevance&t=year&limit={per_query}"
            try:
                payload = http_get(url, config).json()
            except Exception:
                continue
            for child in payload.get("data", {}).get("children", []):
                data = child.get("data", {})
                image_url = ""
                if data.get("preview", {}).get("images"):
                    image_url = data["preview"]["images"][0]["source"]["url"].replace("&amp;", "&")
                elif str(data.get("url", "")).lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    image_url = data["url"]
                if not image_url:
                    continue
                title = data.get("title", "")
                caption = data.get("selftext", "")[:280]
                results.append(
                    {
                        "source_platform": "reddit",
                        "source_url": f"https://reddit.com{data.get('permalink', '')}",
                        "source_account_or_subreddit": subreddit,
                        "caption_or_post_text": caption or title,
                        "image_url": image_url,
                        "query_used": f"r/{subreddit} {query}",
                        "source_title": title,
                        "visual_source_type": detect_visual_type(f"{title} {caption} reddit meme reaction"),
                        "social_score": int(data.get("ups", 0) or 0),
                        "source_rank": 3,
                        "rights_review_note": "Review before posting. Reddit screenshots or images may need attribution and context review.",
                    }
                )
        for listing in ["hot"]:
            url = f"https://www.reddit.com/r/{subreddit}/{listing}.json?limit={per_query}"
            if listing == "top":
                url = f"{url}&t=month"
            try:
                payload = http_get(url, config).json()
            except Exception:
                continue
            for child in payload.get("data", {}).get("children", []):
                data = child.get("data", {})
                image_url = ""
                if data.get("preview", {}).get("images"):
                    image_url = data["preview"]["images"][0]["source"]["url"].replace("&amp;", "&")
                elif str(data.get("url", "")).lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    image_url = data["url"]
                if not image_url:
                    continue
                title = data.get("title", "")
                caption = data.get("selftext", "")[:280]
                results.append(
                    {
                        "source_platform": "reddit",
                        "source_url": f"https://reddit.com{data.get('permalink', '')}",
                        "source_account_or_subreddit": subreddit,
                        "caption_or_post_text": caption or title,
                        "image_url": image_url,
                        "query_used": f"r/{subreddit} {listing}",
                        "source_title": title,
                        "visual_source_type": detect_visual_type(f"{title} {caption} reddit meme reaction {listing}"),
                        "social_score": int(data.get("ups", 0) or 0),
                        "source_rank": 3,
                        "rights_review_note": "Review before posting. Reddit screenshots or images may need attribution and context review.",
                    }
                )
    return results


def search_trends(config: dict[str, Any], limit: int = 12) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    per_query = min(4, max(2, limit))
    for subreddit in ["soccercirclejerk", "soccer", "footballmemes", "soccermemes"]:
        url = f"https://www.reddit.com/r/{subreddit}/hot/.json?limit={per_query}"
        try:
            payload = http_get(url, config).json()
        except Exception:
            continue
        for child in payload.get("data", {}).get("children", []):
            data = child.get("data", {})
            title = (data.get("title", "") or "").strip()
            if not title:
                continue
            context = (data.get("selftext", "") or title).strip()
            items.append(
                {
                    "topic": title[:180],
                    "context": context[:280],
                    "platform": "reddit",
                    "source": f"r/{subreddit}",
                    "source_url": f"https://reddit.com{data.get('permalink', '')}",
                    "detected_at": now_iso(),
                    "category": "football_subreddit",
                    "post_count": str(data.get("ups", "") or ""),
                    "related_terms": [subreddit],
                    "entities": [],
                    "caption_or_post_text": context[:280],
                    "meme_search_queries": [],
                    "fan_reaction_guess": [],
                    "emotion_guess": "",
                }
            )
            if len(items) >= limit:
                return items

    rss_feeds = [
        ("r/soccer hot", "https://www.reddit.com/r/soccer/hot/.rss"),
        ("r/soccercirclejerk hot", "https://www.reddit.com/r/soccercirclejerk/hot/.rss"),
    ]
    try:
        import feedparser
        import requests
    except Exception:
        return items
    for source_name, url in rss_feeds:
        try:
            response = requests.get(url, timeout=config.get("download_timeout", 5), headers={"User-Agent": config["user_agent"]})
            response.raise_for_status()
        except Exception:
            continue
        feed = feedparser.parse(response.content)
        for entry in feed.entries[:3]:
            title = (entry.get("title", "") or "").strip()
            if not title:
                continue
            summary = strip_html(entry.get("summary", "") or entry.get("description", "") or "")
            items.append(
                {
                    "topic": title[:180],
                    "context": (summary or title)[:280],
                    "platform": "reddit",
                    "source": source_name,
                    "source_url": (entry.get("link", "") or "").strip(),
                    "detected_at": to_iso_or_blank(entry.get("published", "") or entry.get("updated", "")) or now_iso(),
                    "category": "football_subreddit",
                    "post_count": "",
                    "related_terms": [source_name],
                    "entities": [],
                    "caption_or_post_text": summary[:280],
                    "meme_search_queries": [],
                    "fan_reaction_guess": [],
                    "emotion_guess": "",
                }
            )
            if len(items) >= limit:
                return items
    return items
