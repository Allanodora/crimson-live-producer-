from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
import re

from packages.asset_fetcher.pipeline_utils import normalize_text, parse_datetime
from packages.data_resolver.cache import TTLCache

from .rss_provider import GoogleNewsRssProvider, TrendStageRssProvider, dedupe_by_url
from .topic_scorer import GenericTopicScorer
from .trends_provider import TrendStageTrendsProvider


class GenericTopicResolver:
    def __init__(
        self,
        rss_provider: TrendStageRssProvider | None = None,
        news_provider: GoogleNewsRssProvider | None = None,
        trends_provider: TrendStageTrendsProvider | None = None,
        scorer: GenericTopicScorer | None = None,
    ) -> None:
        self.rss_provider = rss_provider or TrendStageRssProvider()
        self.news_provider = news_provider or GoogleNewsRssProvider()
        self.trends_provider = trends_provider or TrendStageTrendsProvider()
        self.scorer = scorer or GenericTopicScorer()
        self.cache = TTLCache(ttl_seconds=180.0)

    def resolve(
        self,
        record: dict[str, Any],
        visual_plan: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
    ) -> dict[str, Any]:
        resolved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        subject = str(visual_plan.get("subject") or record.get("title") or "").strip()
        if not subject:
            result = self._empty("miss")
            result["resolved_at"] = resolved_at
            return result
        cache_key = normalize_text(subject)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return deepcopy(cached)

        configured_stories = self.rss_provider.fetch_all(limit_per_feed=20)
        google_news_stories = self.news_provider.search(subject, limit=12)
        trend_queries = self.trends_provider.fetch_related_queries(subject)
        stories = dedupe_by_url([*configured_stories, *google_news_stories])
        ranked = self._rank_stories(subject, stories, resolved_entities, trend_queries)
        if not ranked:
            result = self._empty("miss")
            result["fallback_chain"] = [
                {"provider": "trendstage_rss", "status": "miss"},
                {"provider": "google_news_rss", "status": "miss"},
                {"provider": "google_trends", "status": "skipped" if not trend_queries else "ok"},
            ]
            result["resolved_at"] = resolved_at
            self.cache.set(cache_key, result)
            return deepcopy(result)

        first = ranked[0]
        people = self._extract_people(ranked, subject)
        key_points = []
        for story in ranked[:5]:
            point = str(story.get("title", "") or story.get("description", "")).strip()
            if point and point not in key_points:
                key_points.append(point)

        article = {
            "headline": first.get("title", ""),
            "source": first.get("source", ""),
            "publish_time": first.get("timestamp", ""),
            "thumbnail": first.get("thumbnail", ""),
            "thumbnail_source_url": first.get("thumbnail_source_url", "") or first.get("url", ""),
            "thumbnail_source_name": first.get("thumbnail_source_name", "") or first.get("source", ""),
            "thumbnail_license_label": first.get("thumbnail_license_label", ""),
            "summary": first.get("description", "") or first.get("title", ""),
            "url": first.get("url", ""),
        }
        result = {
            "article": article,
            "quote": {
                "speaker": subject,
                "quote": first.get("title", ""),
                "source": first.get("source", ""),
                "date": first.get("timestamp", ""),
                "url": first.get("url", ""),
            } if visual_plan.get("visual_category") == "quote" else {},
            "stories": [
                {
                    "title": story.get("title", ""),
                    "description": story.get("description", ""),
                    "source": story.get("source", ""),
                    "timestamp": story.get("timestamp", ""),
                    "url": story.get("url", ""),
                    "thumbnail": story.get("thumbnail", ""),
                    "thumbnail_source_url": story.get("thumbnail_source_url", "") or story.get("url", ""),
                    "thumbnail_source_name": story.get("thumbnail_source_name", "") or story.get("source", ""),
                    "thumbnail_license_label": story.get("thumbnail_license_label", ""),
                    "score": story.get("_score", 0),
                }
                for story in ranked[:8]
            ],
            "topic_key_points": key_points,
            "topic_people": people,
            "trend_queries": trend_queries[:6],
            "provider": "generic_topic_resolver",
            "status": "ok",
            "source_kind": "rss",
            "resolved_at": resolved_at,
            "fallback_chain": [
                {"provider": "trendstage_rss", "status": "ok" if configured_stories else "miss"},
                {"provider": "google_news_rss", "status": "ok" if google_news_stories else "miss"},
                {"provider": "google_trends", "status": "ok" if trend_queries else "skipped"},
            ],
        }
        self.cache.set(cache_key, result)
        return deepcopy(result)

    def _rank_stories(
        self,
        subject: str,
        stories: list[dict[str, Any]],
        resolved_entities: list[dict[str, Any]],
        trend_queries: list[str],
    ) -> list[dict[str, Any]]:
        subject_phrase = normalize_text(subject)
        subject_tokens = {token for token in re.split(r"[^a-z0-9]+", subject_phrase) if len(token) > 2}
        query_tokens = {token for item in trend_queries for token in re.split(r"[^a-z0-9]+", normalize_text(item)) if len(token) > 2}
        entity_names = {normalize_text(item.get("name", "")) for item in resolved_entities if item.get("name")}
        ranked: list[dict[str, Any]] = []
        for story in stories:
            url = str(story.get("url", "") or "").strip()
            title = str(story.get("title", "") or "").strip()
            source = str(story.get("source", "") or "").strip()
            if not url or not title or not source:
                continue
            haystack = normalize_text(f"{title} {story.get('description', '')}")
            haystack_tokens = {token for token in re.split(r"[^a-z0-9]+", haystack) if token}
            match_score = 0
            if subject_phrase and subject_phrase in haystack:
                match_score += 8
            match_score += sum(2 for token in subject_tokens if token in haystack_tokens)
            match_score += sum(1 for token in query_tokens if token in haystack_tokens)
            match_score += sum(3 for name in entity_names if name and name in haystack)
            scored = self.scorer.score(story)
            total = match_score + int(scored.get("score", 0))
            if total < 12:
                continue
            candidate = deepcopy(story)
            candidate["_score"] = total
            ranked.append(candidate)
        ranked.sort(key=lambda item: (-int(item.get("_score", 0)), -self._timestamp_sort(item.get("timestamp", ""))))
        return ranked

    def _extract_people(self, stories: list[dict[str, Any]], subject: str) -> list[str]:
        subject_tokens = {token for token in re.split(r"[^A-Za-z0-9]+", subject) if len(token) > 2}
        found: list[str] = []
        for story in stories[:8]:
            text = f"{story.get('title', '')} {story.get('description', '')}"
            for candidate in re.findall(r"\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}|[A-Z]{2,}(?:\s+[A-Z]{2,})*)\b", text):
                cleaned = candidate.strip()
                if not cleaned or cleaned.lower() in {"rss", "bbc", "npr", "usa"}:
                    continue
                words = cleaned.split()
                if len(words) == 1 and words[0] in subject_tokens:
                    continue
                if cleaned not in found:
                    found.append(cleaned)
        return found[:8]

    def _timestamp_sort(self, value: str) -> float:
        parsed = parse_datetime(str(value or ""))
        if parsed is None:
            return 0.0
        return parsed.astimezone(timezone.utc).timestamp()

    def _empty(self, status: str) -> dict[str, Any]:
        return {
            "article": {},
            "quote": {},
            "stories": [],
            "topic_key_points": [],
            "topic_people": [],
            "trend_queries": [],
            "provider": "generic_topic_resolver",
            "status": status,
            "source_kind": "rss",
            "resolved_at": "",
            "fallback_chain": [],
        }
