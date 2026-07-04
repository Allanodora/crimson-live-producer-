from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable
from urllib.parse import quote_plus
import re
import xml.etree.ElementTree as ET

import requests

from .image_extractor import extract_image_metadata


FEEDS = [
    {"url": "https://feeds.bbci.co.uk/sport/football/rss.xml", "source": "bbc_sport", "category": "football", "core_boost": True},
    {"url": "https://www.theguardian.com/football/rss", "source": "guardian_football", "category": "football", "core_boost": True},
    {"url": "https://www.skysports.com/rss/12040", "source": "sky_sports", "category": "football", "core_boost": True},
    {"url": "https://www.espn.com/espn/rss/news", "source": "espn", "category": "football", "core_boost": True},
    {"url": "https://www.mirror.co.uk/sport/football/rss.xml", "source": "mirror", "category": "football", "core_boost": True},
    {"url": "https://www.xxlmag.com/feed/", "source": "xxl", "category": "hiphop", "core_boost": False},
    {"url": "https://www.hotnewhiphop.com/rss.xml", "source": "hotnewhiphop", "category": "hiphop", "core_boost": False},
    {"url": "https://techcrunch.com/feed/", "source": "techcrunch", "category": "ai_tech", "core_boost": False},
    {"url": "https://www.theverge.com/rss/index.xml", "source": "the_verge", "category": "ai_tech", "core_boost": False},
    {"url": "https://feeds.feedburner.com/venturebeat/SZYF", "source": "venturebeat", "category": "ai_tech", "core_boost": False},
    {"url": "https://www.wired.com/feed/rss", "source": "wired", "category": "ai_tech", "core_boost": False},
    {"url": "https://feeds.arstechnica.com/arstechnica/technology-lab", "source": "ars_technica", "category": "ai_tech", "core_boost": False},
    {"url": "https://news.ycombinator.com/rss", "source": "hackernews", "category": "ai_tech", "core_boost": False},
    {"url": "https://feeds.bbci.co.uk/news/rss.xml", "source": "bbc_news", "category": "trending_general", "core_boost": False},
    {"url": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml", "source": "nytimes", "category": "trending_general", "core_boost": False},
    {"url": "https://feeds.npr.org/1001/rss.xml", "source": "npr", "category": "trending_general", "core_boost": False},
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; CrimsonLiveProducer/1.0)"}


def parse_date(date_str: str) -> datetime | None:
    if not date_str:
        return None
    try:
        return parsedate_to_datetime(date_str).astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        pass
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


class TrendStageRssProvider:
    def __init__(self, requester: Callable[..., Any] | None = None, feeds: list[dict[str, Any]] | None = None) -> None:
        self.requester = requester or requests.get
        self.feeds = list(feeds or FEEDS)

    def fetch_feed(self, feed_config: dict[str, Any], *, limit: int = 20) -> list[dict[str, Any]]:
        try:
            response = self.requester(feed_config["url"], headers=HEADERS, timeout=10)
            response.raise_for_status()
        except Exception:
            return []

        try:
            root = ET.fromstring(response.content)
        except ET.ParseError:
            return []

        is_atom = root.tag in ("{http://www.w3.org/2005/Atom}feed", "feed")
        if is_atom:
            items = root.findall("{http://www.w3.org/2005/Atom}entry")
        else:
            items = root.findall(".//item")

        stories: list[dict[str, Any]] = []
        for item in items[:limit]:
            if is_atom:
                title = (item.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
                description_html = (item.findtext("{http://www.w3.org/2005/Atom}summary") or "").strip()
                link_el = item.find("{http://www.w3.org/2005/Atom}link")
                link = (link_el.get("href", "") if link_el is not None else "").strip()
                pub_date = (item.findtext("{http://www.w3.org/2005/Atom}updated") or "").strip()
            else:
                title = (item.findtext("title") or "").strip()
                description_html = (item.findtext("description") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()

            if not title or not link:
                continue

            description = re.sub(r"<[^>]+>", "", description_html).strip()[:500]
            image_meta = extract_image_metadata(
                item=item,
                description_html=description_html,
                article_url=link,
                source_name=feed_config["source"],
            )
            timestamp = parse_date(pub_date) or datetime.now(timezone.utc).replace(tzinfo=None)
            stories.append(
                {
                    "title": title,
                    "description": description,
                    "source": feed_config["source"],
                    "category": feed_config["category"],
                    "timestamp": timestamp.isoformat(),
                    "url": link,
                    "thumbnail": image_meta.get("thumbnail", ""),
                    "thumbnail_source_url": image_meta.get("source_url", ""),
                    "thumbnail_source_name": image_meta.get("source_name", ""),
                    "thumbnail_license_label": image_meta.get("license_label", ""),
                    "has_graph": False,
                    "has_image": bool(image_meta.get("thumbnail")),
                    "is_trending": False,
                    "core_relevant": bool(feed_config.get("core_boost", False)),
                    "engagement": {"likes": 0, "shares": 0, "comments": 0},
                }
            )
        return stories

    def fetch_all(self, *, limit_per_feed: int = 20) -> list[dict[str, Any]]:
        all_stories: list[dict[str, Any]] = []
        for feed in self.feeds:
            all_stories.extend(self.fetch_feed(feed, limit=limit_per_feed))
        return dedupe_by_url(all_stories)


class GoogleNewsRssProvider:
    def __init__(self, requester: Callable[..., Any] | None = None) -> None:
        self.requester = requester or requests.get

    def search(self, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
        normalized = " ".join((query or "").split()).strip()
        if not normalized:
            return []
        url = f"https://news.google.com/rss/search?q={quote_plus(normalized)}&hl=en-US&gl=US&ceid=US:en"
        provider = TrendStageRssProvider(self.requester, feeds=[{"url": url, "source": "google_news", "category": "trending_general", "core_boost": False}])
        return provider.fetch_feed(provider.feeds[0], limit=limit)


def dedupe_by_url(stories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for story in stories:
        url = str(story.get("url", "") or "").strip()
        if not url:
            continue
        if url in seen_urls:
            continue
        seen_urls.add(url)
        deduped.append(story)
    return deduped
