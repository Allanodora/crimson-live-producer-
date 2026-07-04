from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from packages.asset_fetcher.pipeline_utils import normalize_text

from .cache import TTLCache
from .providers import ProviderRegistry


class DataResolver:
    def __init__(self) -> None:
        self.cache = TTLCache(ttl_seconds=300.0)
        self.providers = ProviderRegistry()

    def resolve(
        self,
        record: dict[str, Any],
        visual_plan: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
        active_topic_type: str = "",
    ) -> dict[str, Any]:
        cache_key = self._cache_key(record, visual_plan, resolved_entities)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return self._mark_cached(cached)

        live_result = self.providers.provider("live_football").resolve(record, visual_plan, resolved_entities)
        article_result = {"article": {}, "quote": {}, "stories": [], "topic_key_points": [], "topic_people": [], "provider": "rss_articles", "status": "skipped", "source_kind": "rss"}
        if self._should_query_rss(record, visual_plan, resolved_entities, active_topic_type):
            article_result = self.providers.provider("rss_articles").resolve(record, visual_plan, resolved_entities)
        snapshot_result = self.providers.provider("local_football").resolve(record, visual_plan, resolved_entities)

        player = live_result.get("player") or snapshot_result.get("player", {})
        team = live_result.get("team") or snapshot_result.get("team", {})
        match = live_result.get("match") or snapshot_result.get("match", {})
        quote = live_result.get("quote") or article_result.get("quote") or snapshot_result.get("quote", {})
        article = live_result.get("article") or article_result.get("article", {})
        field_sources = {
            "player": self._field_source("player", live_result, article_result, snapshot_result, bool(player)),
            "team": self._field_source("team", live_result, article_result, snapshot_result, bool(team)),
            "match": self._field_source("match", live_result, article_result, snapshot_result, bool(match)),
            "quote": self._field_source("quote", live_result, article_result, snapshot_result, bool(quote)),
            "article": self._field_source("article", live_result, article_result, snapshot_result, bool(article)),
        }
        primary_source = self._primary_source(visual_plan.get("visual_category", ""), field_sources)
        merged = {
            "player": player,
            "team": team,
            "match": match,
            "quote": quote,
            "article": article,
            "resolved_entity": resolved_entities[0].get("name", "") if resolved_entities else visual_plan.get("subject", ""),
            "confidence": resolved_entities[0].get("confidence", visual_plan.get("confidence", 0.0)) if resolved_entities else visual_plan.get("confidence", 0.0),
            "data_source": primary_source,
            "field_sources": field_sources,
            "provider_used": primary_source.get("provider", ""),
            "data_timestamp": primary_source.get("timestamp", ""),
            "resolved_at": str(article_result.get("resolved_at", "") or self._now_iso()),
            "cached_at": "",
            "is_live": primary_source.get("is_live", False),
            "is_stale": not primary_source.get("is_live", False),
            "fallback_chain": [
                {"provider": "live_football", "status": live_result.get("status", "unknown")},
                {"provider": "rss_articles", "status": article_result.get("status", "skipped")},
                {"provider": "resolver_cache", "status": "miss"},
                {"provider": "local_football_snapshot", "status": snapshot_result.get("status", "miss")},
            ],
            "provider_trace": [
                {"provider": live_result.get("provider", "live_football"), "status": live_result.get("status", "unknown")},
                {"provider": article_result.get("provider", "rss_articles"), "status": article_result.get("status", "skipped")},
                {"provider": snapshot_result.get("provider", "local_football_snapshot"), "status": snapshot_result.get("status", "miss")},
            ],
            "stories": deepcopy(article_result.get("stories", [])),
            "topic_key_points": list(article_result.get("topic_key_points", [])),
            "topic_people": list(article_result.get("topic_people", [])),
            "cache_hit": False,
        }
        self.cache.set(cache_key, merged)
        return deepcopy(merged)

    def _mark_cached(self, cached: dict[str, Any]) -> dict[str, Any]:
        hydrated = deepcopy(cached)
        source = dict(hydrated.get("data_source", {}))
        source.setdefault("origin_label", source.get("label", "UNKNOWN"))
        if not source.get("timestamp"):
            source["timestamp"] = (
                str(hydrated.get("data_timestamp", "") or "")
                or str(hydrated.get("resolved_at", "") or "")
                or self._first_story_timestamp(hydrated.get("stories", []))
            )
        source["kind"] = "cache"
        source["label"] = "CACHE"
        source["provider"] = "resolver_cache"
        source["is_live"] = False
        source["is_stale"] = True
        hydrated["data_source"] = source
        hydrated["provider_used"] = "resolver_cache"
        hydrated["cached_at"] = self._now_iso()
        if not hydrated.get("data_timestamp"):
            hydrated["data_timestamp"] = str(source.get("timestamp", "") or hydrated["cached_at"])
        hydrated["is_live"] = False
        hydrated["is_stale"] = True
        hydrated["cache_hit"] = True
        fallback_chain = list(hydrated.get("fallback_chain", []))
        hydrated["fallback_chain"] = [{"provider": "resolver_cache", "status": "hit"}, *fallback_chain]
        provider_trace = list(hydrated.get("provider_trace", []))
        hydrated["provider_trace"] = [{"provider": "resolver_cache", "status": "hit"}, *provider_trace]
        return hydrated

    def _field_source(
        self,
        field_name: str,
        live_result: dict[str, Any],
        article_result: dict[str, Any],
        snapshot_result: dict[str, Any],
        has_value: bool,
    ) -> dict[str, Any]:
        if has_value and live_result.get(field_name):
            return self._source_metadata("live", live_result.get("provider", "live_football"), live_result[field_name])
        if has_value and article_result.get(field_name):
            return self._source_metadata("rss", article_result.get("provider", "rss_articles"), article_result[field_name])
        if has_value and snapshot_result.get(field_name):
            return self._source_metadata("snapshot", snapshot_result.get("provider", "local_football_snapshot"), snapshot_result[field_name])
        return self._source_metadata("unknown", "", {})

    def _primary_source(self, visual_category: str, field_sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
        preferred_fields = {
            "quote": ["quote", "article", "player", "team"],
            "article": ["article", "quote", "team", "player"],
            "comparison": ["article", "quote", "match", "team", "player"],
            "stat": ["match", "player", "team"],
            "lineup": ["match", "team"],
            "standings": ["team", "match"],
            "topic_card": ["player", "team", "match", "article"],
        }.get(visual_category, ["player", "team", "match", "article", "quote"])
        for field_name in preferred_fields:
            source = field_sources.get(field_name, {})
            if source.get("kind") != "unknown":
                return source
        return self._source_metadata("unknown", "", {})

    def _source_metadata(self, kind: str, provider: str, payload: dict[str, Any]) -> dict[str, Any]:
        timestamp = ""
        for key in ("updated_at", "publish_time", "date"):
            value = payload.get(key, "")
            if value:
                timestamp = str(value)
                break
        return {
            "kind": kind,
            "label": {
                "live": "LIVE DATA",
                "rss": "RSS",
                "cache": "CACHE",
                "snapshot": "SNAPSHOT",
                "local": "LOCAL",
                "unknown": "UNKNOWN",
            }.get(kind, kind.upper()),
            "provider": provider,
            "timestamp": timestamp,
            "is_live": kind == "live",
            "is_stale": kind != "live",
        }

    def _cache_key(
        self,
        record: dict[str, Any],
        visual_plan: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
    ) -> str:
        entity_key = "|".join(entity.get("entity_id", "") for entity in resolved_entities[:3])
        return "|".join(
            [
                normalize_text(record.get("title", "")),
                visual_plan.get("visual_category", ""),
                visual_plan.get("subject", ""),
                entity_key,
            ]
        )

    def _should_query_rss(
        self,
        record: dict[str, Any],
        visual_plan: dict[str, Any],
        resolved_entities: list[dict[str, Any]],
        active_topic_type: str = "",
    ) -> bool:
        if active_topic_type == "sports_match":
            return False
        category = visual_plan.get("visual_category", "")
        entity_types = {entity.get("entity_type", "") for entity in resolved_entities}
        is_sports_pair = len(resolved_entities) >= 2 and bool(entity_types.intersection({"club", "country"}))
        if is_sports_pair:
            return False
        if category in {"article", "quote", "timeline", "comparison"}:
            return True
        if category == "topic_card" and not is_sports_pair:
            return True
        if not resolved_entities and visual_plan.get("subject", record.get("title", "")):
            return True
        return False

    def _first_story_timestamp(self, stories: list[dict[str, Any]]) -> str:
        for story in stories:
            timestamp = str(story.get("timestamp", "") or "").strip()
            if timestamp:
                return timestamp
        return ""

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


_DATA_RESOLVER: DataResolver | None = None


def get_data_resolver() -> DataResolver:
    global _DATA_RESOLVER
    if _DATA_RESOLVER is None:
        _DATA_RESOLVER = DataResolver()
    return _DATA_RESOLVER
