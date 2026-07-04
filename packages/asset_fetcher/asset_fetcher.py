from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import requests

from packages.trendstage_watch.source_fetchers import google_trends, rss_feed_manager, rss_fetcher

from .asset_resolver import AssetResolver
from .cache import ensure_directories
from .config import DEFAULT_VISUAL_SOURCE_CONFIG, VISUAL_CACHE_RAW_DIR
from .models import AssetBundle, EntityRecord, ResolvedEntity
from .pipeline_utils import normalize_text
from .providers import asset_path, load_alias_map, load_entity_records
from .resolver import build_alias_index, resolve_entities
from .sources import giphy_source, instagram_source, knowyourmeme_source, reddit_source, tenor_source, web_source, x_source
from .visual_cache import build_candidate_metadata, cached_selected_path, load_cache_index, register_candidate, save_cache_index
from .visual_intent import classify_visual_intent
from .visual_query_builder import build_visual_queries
from .visual_ranker import select_best_visual


PACKAGE_ROOT = Path(__file__).resolve().parent
ASSET_ROOT = PACKAGE_ROOT / "assets"


def _bundle_for(record: EntityRecord) -> AssetBundle:
    asset_key = record.entity_id.split(":", 1)[-1]
    entity_type = record.entity_type
    title = record.name
    subtitle_parts = [part for part in (record.club, record.country, record.competition) if part]
    subtitle = " • ".join(subtitle_parts[:2]) or entity_type.replace("_", " ").title()
    caption = record.metadata.get("caption", f"Local {entity_type.replace('_', ' ')} reference")

    image = asset_path("players", f"{asset_key}.svg")
    logo = asset_path("logos", f"{asset_key}.svg")
    flag = asset_path("flags", f"{asset_key}.svg")
    thumbnail = asset_path("articles", f"{asset_key}.svg")
    if not Path(image).exists():
        image = asset_path("placeholder", "generic-topic.svg")
    if not Path(logo).exists():
        logo = asset_path("placeholder", "generic-logo.svg")
    if not Path(flag).exists():
        flag = asset_path("placeholder", "generic-flag.svg")
    if not Path(thumbnail).exists():
        thumbnail = asset_path("placeholder", "generic-thumb.svg")
    badge = asset_path("teams", f"{asset_key}.svg")
    if not Path(badge).exists():
        badge = logo if entity_type in {"club", "competition"} else flag

    return AssetBundle(
        entity_id=record.entity_id,
        title=title,
        subtitle=subtitle,
        caption=caption,
        asset_type=entity_type,
        image=image,
        logo=logo,
        flag=flag,
        badge=badge,
        thumbnail=thumbnail,
        metadata={
            "entity_type": entity_type,
            "country": record.country,
            "club": record.club,
            "competition": record.competition,
            **record.metadata,
        },
    )


class AssetFetcher:
    def __init__(self) -> None:
        ensure_directories()
        self.records = load_entity_records()
        self.alias_map = load_alias_map()
        self.record_by_id: dict[str, EntityRecord] = {record.entity_id: record for record in self.records}
        self.alias_index = build_alias_index(self.records, self.alias_map)
        self.bundle_by_id = {record.entity_id: _bundle_for(record) for record in self.records}
        self.asset_resolver = AssetResolver()
        self.placeholder = {
            "image": asset_path("placeholder", "generic-topic.svg"),
            "logo": asset_path("placeholder", "generic-logo.svg"),
            "flag": asset_path("placeholder", "generic-flag.svg"),
            "badge": asset_path("placeholder", "generic-badge.svg"),
            "thumbnail": asset_path("placeholder", "generic-thumb.svg"),
        }
        self.config = dict(DEFAULT_VISUAL_SOURCE_CONFIG)
        self._resolve_cache: dict[str, list[ResolvedEntity]] = {}
        self._query_cache: dict[str, list[str]] = {}
        self.provider_registry: dict[str, Callable[[dict[str, Any], dict[str, Any]], list[dict[str, str]]]] = {
            "reddit": reddit_source.search,
            "x": x_source.search,
            "instagram": instagram_source.search,
            "giphy": giphy_source.search,
            "tenor": tenor_source.search,
            "knowyourmeme": knowyourmeme_source.search,
            "web": web_source.search,
        }

    def resolve_entities(self, text: str) -> list[ResolvedEntity]:
        cache_key = normalize_text(text)
        cached = self._resolve_cache.get(cache_key)
        if cached is not None:
            return deepcopy(cached)
        resolved = resolve_entities(text, self.alias_index)
        self._resolve_cache[cache_key] = deepcopy(resolved)
        return resolved

    def bundle_for_entity(self, entity_id: str) -> dict[str, Any]:
        bundle = self.bundle_by_id.get(entity_id)
        if bundle is None:
            return {
                "entity_id": entity_id,
                "title": entity_id,
                "subtitle": "Reference visual",
                "caption": "Reference visual from the local library.",
                "asset_type": "reference",
                **self.placeholder,
                "metadata": {},
            }
        payload = deepcopy(bundle.__dict__)
        record = self.record_by_id.get(entity_id)
        if record is not None:
            resolved_assets = self.asset_resolver.resolve(
                entity_name=record.name,
                entity_id=record.entity_id,
                entity_type=record.entity_type,
                aliases=record.aliases,
                country=record.country,
                club=record.club,
                competition=record.competition,
            )
            primary_image = resolved_assets.player_image
            if not primary_image and record.entity_type in {"country", "club", "competition"}:
                primary_image = resolved_assets.team_badge or resolved_assets.logo or resolved_assets.flag
            payload["image"] = primary_image or payload["image"]
            payload["badge"] = resolved_assets.team_badge or payload["badge"]
            payload["flag"] = resolved_assets.flag or payload["flag"]
            payload["logo"] = resolved_assets.logo or payload["logo"]
            payload["thumbnail"] = resolved_assets.article_thumbnail or payload["thumbnail"] or payload["image"]
            payload["player_image"] = resolved_assets.player_image
            payload["team_badge"] = resolved_assets.team_badge
            payload["article_thumbnail"] = resolved_assets.article_thumbnail
            payload["fallback_used"] = resolved_assets.fallback_used
            payload["metadata"]["resolved_assets"] = {
                "player_image": resolved_assets.player_image,
                "team_badge": resolved_assets.team_badge,
                "flag": resolved_assets.flag,
                "logo": resolved_assets.logo,
                "article_thumbnail": resolved_assets.article_thumbnail,
            }
        return payload

    def fetch_feed_candidates(self, subject: str, limit: int = 5) -> list[dict[str, Any]]:
        try:
            stories = rss_fetcher.fetch_all()
        except Exception:
            return []
        tokens = {token for token in normalize_text(subject).split() if len(token) > 2}
        ranked: list[dict[str, Any]] = []
        for story in stories:
            haystack = normalize_text(f"{story.get('title', '')} {story.get('description', '')}")
            if not tokens or any(token in haystack for token in tokens):
                ranked.append(story)
        return ranked[:limit]

    def validate_feed_catalog(self) -> list[dict[str, Any]]:
        try:
            return rss_feed_manager.validate_all_feeds()
        except Exception:
            return []

    def topic_expansion_queries(self, subject: str) -> list[str]:
        try:
            related = google_trends.fetch_related_queries(subject)
        except Exception:
            return []
        queries: list[str] = []
        for item in related:
            title = str(item.get("title", "")).strip()
            if title:
                queries.append(title)
        return queries[:4]

    def select_assets(
        self,
        visual_plan: dict[str, Any],
        resolved_entities: list[ResolvedEntity],
        text: str,
        *,
        record: dict[str, Any] | None = None,
        resolved_data: dict[str, Any] | None = None,
        allow_network: bool = False,
        topic_type: str = "",
    ) -> dict[str, Any]:
        content_record = deepcopy(record or {})
        intent = classify_visual_intent(content_record)
        query_key = self._query_key(text, visual_plan, resolved_entities)
        if query_key in self._query_cache:
            queries = list(self._query_cache[query_key])
            query_cache_hit = True
        else:
            queries = self._merged_queries(text, content_record, visual_plan, intent)
            self._query_cache[query_key] = list(queries)
            query_cache_hit = False
        content_record["visual_queries"] = list(queries)

        bundle = self._base_bundle(visual_plan, resolved_entities, text)
        live_data = deepcopy(resolved_data or {})
        if live_data:
            bundle["metadata"]["live_data"] = live_data
            bundle["metadata"]["data_source"] = deepcopy(live_data.get("data_source", {}))
            bundle["metadata"]["provider_used"] = live_data.get("provider_used", "")
            bundle["metadata"]["data_timestamp"] = live_data.get("data_timestamp", "")
            bundle["metadata"]["is_live"] = bool(live_data.get("is_live", False))
            bundle["metadata"]["is_stale"] = bool(live_data.get("is_stale", True))
            bundle["metadata"]["fallback_chain"] = deepcopy(live_data.get("fallback_chain", []))
            bundle["metadata"]["field_sources"] = deepcopy(live_data.get("field_sources", {}))
            bundle["metadata"]["resolved_entity"] = live_data.get("resolved_entity", "")
            bundle["metadata"]["data_confidence"] = live_data.get("confidence", 0.0)
            player_data = live_data.get("player", {})
            team_data = live_data.get("team", {})
            quote_data = live_data.get("quote", {})
            article_data = live_data.get("article", {})
            match_data = live_data.get("match", {})
            if player_data:
                bundle["subtitle"] = player_data.get("club", bundle.get("subtitle", ""))
                bundle["caption"] = player_data.get("position", bundle.get("caption", ""))
                bundle["metadata"].update(player_data)
            if team_data:
                bundle["subtitle"] = team_data.get("league", bundle.get("subtitle", ""))
                bundle["caption"] = team_data.get("last_result", bundle.get("caption", ""))
                bundle["metadata"].update(team_data)
            if quote_data:
                bundle["metadata"]["quote"] = quote_data.get("quote", bundle["metadata"].get("quote", ""))
                bundle["metadata"]["quote_source"] = quote_data.get("source", "")
                bundle["metadata"]["quote_date"] = quote_data.get("date", "")
            if article_data:
                bundle["caption"] = article_data.get("summary", bundle.get("caption", ""))
                bundle["metadata"]["source"] = article_data.get("source", bundle["metadata"].get("source", ""))
                bundle["metadata"]["article_headline"] = article_data.get("headline", "")
                bundle["metadata"]["article_publish_time"] = article_data.get("publish_time", "")
                bundle["metadata"]["article_url"] = article_data.get("url", "")
                bundle["metadata"]["article_thumbnail_source"] = {
                    "source_url": article_data.get("thumbnail_source_url", "") or article_data.get("url", ""),
                    "source_name": article_data.get("thumbnail_source_name", "") or article_data.get("source", ""),
                    "license_label": article_data.get("thumbnail_license_label", ""),
                }
                if article_data.get("thumbnail"):
                    bundle["article_thumbnail"] = bundle.get("article_thumbnail") or article_data.get("thumbnail", "")
            if match_data:
                bundle["metadata"]["match"] = match_data
            bundle = self._apply_live_team_fallback(bundle, visual_plan, resolved_entities, live_data)
        if visual_plan.get("visual_category") == "comparison" and len(resolved_entities) >= 2:
            bundle["comparison_assets"] = [
                self.bundle_for_entity(resolved_entities[0].entity_id),
                self.bundle_for_entity(resolved_entities[1].entity_id),
            ]

        provider_trace: list[dict[str, Any]] = []
        selected_visual = self._local_selected_visual(bundle, visual_plan)
        supporting_stories: list[dict[str, Any]] = []

        if allow_network:
            selected_visual, provider_trace = self._fetch_remote_visual(
                content_record,
                visual_plan,
                bundle,
                queries,
                intent,
            )
            if visual_plan.get("visual_category") in {"article", "quote", "stat", "comparison"}:
                supporting_stories = self.fetch_feed_candidates(visual_plan.get("subject", text))
                if supporting_stories:
                    first_story = supporting_stories[0]
                    bundle["metadata"]["source"] = first_story.get("source", bundle["metadata"].get("source", ""))
                    bundle["caption"] = first_story.get("description", bundle["caption"])
                    bundle["metadata"]["article_url"] = first_story.get("url", "")
                    if visual_plan.get("visual_category") == "quote" and not bundle["metadata"].get("quote"):
                        bundle["metadata"]["quote"] = first_story.get("title", "")
        else:
            provider_trace.append({"provider": "local_assets", "status": "selected"})
            for provider_name in intent.get("preferred_sources", []):
                if provider_name != "local_assets" and provider_name in self.provider_registry:
                    provider_trace.append({"provider": provider_name, "status": "skipped", "reason": "network disabled"})

        if selected_visual.get("selected_path"):
            bundle["image"] = selected_visual["selected_path"]
            bundle["thumbnail"] = selected_visual["selected_path"]
            bundle["metadata"]["selected_visual_path"] = selected_visual["selected_path"]

        if supporting_stories:
            bundle["metadata"]["supporting_stories"] = supporting_stories

        bundle["resolved_entities"] = [entity.__dict__ for entity in resolved_entities]
        bundle["query_plan"] = {
            "queries": queries,
            "cache_hit": query_cache_hit,
            "builder": "crimson_visual_query_builder",
            "planner_subject": visual_plan.get("subject", ""),
        }
        bundle["selected_visual"] = selected_visual
        bundle["visual_intent"] = intent
        bundle["provider_trace"] = provider_trace
        bundle["supporting_stories"] = supporting_stories
        bundle["player_image"] = bundle.get("player_image") or bundle.get("image", "")
        bundle["team_badge"] = bundle.get("team_badge") or bundle.get("badge", "")
        bundle["article_thumbnail"] = bundle.get("article_thumbnail") or bundle.get("thumbnail", "")
        bundle["fallback_used"] = bool(bundle.get("fallback_used", False))
        image_sources = self._collect_image_sources(bundle, selected_visual, live_data, visual_plan)
        bundle["metadata"]["image_sources"] = image_sources
        bundle["metadata"]["image_source"] = self._primary_image_source(image_sources)
        if topic_type == "sports_match":
            bundle["article_thumbnail"] = ""
            bundle.get("metadata", {}).pop("article_thumbnail_source", None)
            bundle.get("metadata", {}).pop("article_url", None)
        return bundle

    def _query_key(
        self,
        text: str,
        visual_plan: dict[str, Any],
        resolved_entities: list[ResolvedEntity],
    ) -> str:
        entity_key = "|".join(entity.entity_id for entity in resolved_entities[:3])
        return "|".join(
            [
                normalize_text(text),
                visual_plan.get("visual_category", ""),
                visual_plan.get("template_name", ""),
                entity_key,
            ]
        )

    def _merged_queries(
        self,
        text: str,
        record: dict[str, Any],
        visual_plan: dict[str, Any],
        intent: dict[str, Any],
    ) -> list[str]:
        queries = list(visual_plan.get("suggested_queries", []))
        queries.extend(build_visual_queries(record, intent))
        if visual_plan.get("confidence", 1.0) < 0.8:
            queries.extend(self.topic_expansion_queries(visual_plan.get("subject", text)))
        deduped: list[str] = []
        seen: set[str] = set()
        for query in queries:
            normalized = normalize_text(query)
            if normalized and normalized not in seen:
                seen.add(normalized)
                deduped.append(query.strip())
        return deduped[:10]

    def _base_bundle(
        self,
        visual_plan: dict[str, Any],
        resolved_entities: list[ResolvedEntity],
        text: str,
    ) -> dict[str, Any]:
        if resolved_entities:
            bundle = self.bundle_for_entity(resolved_entities[0].entity_id)
        else:
            bundle = {
                "entity_id": "",
                "title": visual_plan.get("subject") or text,
                "subtitle": visual_plan.get("template_name", "Topic Card"),
                "caption": visual_plan.get("display_text", text),
                "asset_type": "reference",
                **self.placeholder,
                "metadata": {},
            }
        return bundle

    def _apply_live_team_fallback(
        self,
        bundle: dict[str, Any],
        visual_plan: dict[str, Any],
        resolved_entities: list[ResolvedEntity],
        live_data: dict[str, Any],
    ) -> dict[str, Any]:
        if live_data.get("provider_used") != "api_football":
            return bundle
        if resolved_entities and resolved_entities[0].confidence >= 0.97:
            return bundle

        match_data = deepcopy(live_data.get("match", {}))
        team_data = deepcopy(live_data.get("team", {}))
        if not match_data and not team_data:
            return bundle

        home_team = match_data.get("home_team", "")
        away_team = match_data.get("away_team", "")
        fallback_title = visual_plan.get("subject", "") or team_data.get("name", "") or bundle.get("title", "")
        if home_team and away_team:
            fallback_title = f"{home_team} vs {away_team}"
        bundle["entity_id"] = ""
        bundle["title"] = fallback_title or bundle.get("title", "")
        bundle["subtitle"] = team_data.get("league", "") or match_data.get("competition", "") or bundle.get("subtitle", "")
        bundle["caption"] = match_data.get("score", "") or team_data.get("last_result", "") or bundle.get("caption", "")

        logo_map = self._live_logo_map(match_data.get("lineups", []))
        preferred_team = team_data.get("name", "") or home_team
        preferred_logo = logo_map.get(normalize_text(preferred_team), "")
        if preferred_logo:
            bundle["logo"] = preferred_logo
            bundle["badge"] = preferred_logo
            if not bundle.get("image") or bundle.get("image") == self.placeholder["image"]:
                bundle["image"] = preferred_logo

        bundle["metadata"]["live_team_fallback"] = True
        bundle["metadata"]["provider_team_name"] = preferred_team
        bundle["metadata"]["provider_match_title"] = fallback_title
        return bundle

    def _live_logo_map(self, lineups: list[dict[str, Any]]) -> dict[str, str]:
        logos: dict[str, str] = {}
        for lineup in lineups or []:
            team = lineup.get("team", {}) or {}
            name = normalize_text(team.get("name", ""))
            logo = str(team.get("logo", "") or "")
            if name and logo:
                logos[name] = logo
        return logos

    def _local_selected_visual(self, bundle: dict[str, Any], visual_plan: dict[str, Any]) -> dict[str, Any]:
        image_value = str(bundle.get("image", "") or "")
        is_remote = image_value.startswith("http://") or image_value.startswith("https://")
        return {
            "type": "local_asset_bundle",
            "source_platform": "local_assets",
            "selected_path": "",
            "image_url": bundle.get("image", ""),
            "source_url": image_value if is_remote else "",
            "source_title": "API-Football" if bundle.get("metadata", {}).get("provider_used") == "api_football" and is_remote else "Local Approved Asset",
            "license_label": "PROVIDER IMAGE" if bundle.get("metadata", {}).get("provider_used") == "api_football" and is_remote else "LOCAL APPROVED ASSET",
            "cached_at": bundle.get("metadata", {}).get("data_timestamp", ""),
            "query_used": visual_plan.get("subject", ""),
            "choice_reason": "Selected local asset bundle from the resolved entity catalog.",
            "visual_type": visual_plan.get("template_name", ""),
        }

    def _fetch_remote_visual(
        self,
        record: dict[str, Any],
        visual_plan: dict[str, Any],
        bundle: dict[str, Any],
        queries: list[str],
        intent: dict[str, Any],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        index = load_cache_index()
        event_id = record.get("id") or self._query_key(record.get("title", ""), visual_plan, [])
        cached = cached_selected_path(index, event_id)
        provider_trace: list[dict[str, Any]] = []
        if cached and Path(cached).exists():
            selected = index.get("events", {}).get(event_id, {}).get("selected", {})
            return (
                {
                        "type": "cached_visual",
                        "source_platform": selected.get("source_platform", ""),
                        "selected_path": selected.get("selected_path", ""),
                        "image_url": selected.get("image_url", ""),
                        "source_url": selected.get("source_url", ""),
                        "source_title": selected.get("source_title", "") or selected.get("source_platform", ""),
                        "license_label": selected.get("safe_to_use_review_note", "") or selected.get("rights_review_note", ""),
                        "cached_at": selected.get("retrieved_at", ""),
                        "query_used": selected.get("query_used", ""),
                        "choice_reason": selected.get("why_chosen", "Loaded cached visual selection."),
                        "visual_type": selected.get("visual_type", ""),
                    },
                [{"provider": "visual_cache", "status": "hit"}],
            )

        provider_order = [name for name in intent.get("preferred_sources", []) if name in self.provider_registry]
        provider_order += [name for name in self.provider_registry if name not in provider_order]
        search_record = deepcopy(record)
        search_record["visual_queries"] = list(queries)
        used_visuals = {"source_urls": set(), "image_hashes": set(), "template_keys": set()}

        for provider_name in provider_order:
            adapter = self.provider_registry.get(provider_name)
            if adapter is None:
                continue
            try:
                results = adapter(search_record, self.config)
            except Exception as exc:
                provider_trace.append({"provider": provider_name, "status": "error", "reason": str(exc)})
                continue
            provider_trace.append({"provider": provider_name, "status": "ok", "count": len(results)})
            for result in results:
                image_url = result.get("image_url", "")
                source_url = result.get("source_url", "")
                candidate_hash = f"{abs(hash(f'{source_url}|{image_url}')) % (10**10)}"
                local_path = self._download_image(image_url, event_id, candidate_hash)
                if local_path is None:
                    continue
                candidate = build_candidate_metadata(
                    event_id=event_id,
                    source_platform=result.get("source_platform", provider_name),
                    source_account_or_subreddit=result.get("source_account_or_subreddit", ""),
                    caption_or_post_text=result.get("caption_or_post_text", ""),
                    image_url=image_url,
                    visual_source_type=result.get("visual_source_type", "image_post"),
                    rights_review_note=result.get("rights_review_note", "Review before posting."),
                    source_url=source_url,
                    origin_url=source_url,
                    source_title=result.get("source_title", ""),
                    query_used=result.get("query_used") or " | ".join(queries[:2]),
                    local_path=local_path,
                    file_type=local_path.suffix.lstrip("."),
                    guessed_emotion=record.get("tone", "") or intent.get("emotion", "reaction"),
                    guessed_use_case=visual_plan.get("display_text", visual_plan.get("subject", "")),
                    safe_note=result.get("rights_review_note", "Review before posting."),
                    visual_type=result.get("visual_type", intent.get("visual_type", "")),
                    template_name=result.get("template_name", ""),
                    template_type=result.get("template_type", ""),
                    template_guard_passed=bool(result.get("template_guard_passed", False)),
                    template_guard_reason=result.get("template_guard_reason", ""),
                    social_score=int(result.get("social_score", 0) or 0),
                    source_rank=int(result.get("source_rank", provider_order.index(provider_name) + 1) or 0),
                )
                register_candidate(index, event_id, candidate)

            selected = select_best_visual(record, index.get("events", {}).get(event_id, {}).get("candidates", []), index, used_visuals)
            if selected:
                save_cache_index(index)
                return (
                    {
                        "type": "provider_visual",
                        "source_platform": selected.get("source_platform", ""),
                        "selected_path": selected.get("selected_path", ""),
                        "image_url": selected.get("image_url", ""),
                        "source_url": selected.get("source_url", ""),
                        "source_title": selected.get("source_title", "") or selected.get("source_platform", ""),
                        "license_label": selected.get("safe_to_use_review_note", "") or selected.get("rights_review_note", ""),
                        "cached_at": selected.get("retrieved_at", ""),
                        "query_used": selected.get("query_used", ""),
                        "choice_reason": selected.get("why_chosen", ""),
                        "visual_type": selected.get("visual_type", ""),
                    },
                    provider_trace,
                )

        save_cache_index(index)
        return self._local_selected_visual(bundle, visual_plan), provider_trace

    def _collect_image_sources(
        self,
        bundle: dict[str, Any],
        selected_visual: dict[str, Any],
        live_data: dict[str, Any],
        visual_plan: dict[str, Any],
    ) -> list[dict[str, Any]]:
        data_source = dict(live_data.get("data_source", bundle.get("metadata", {}).get("data_source", {})))
        provider_used = str(live_data.get("provider_used") or bundle.get("metadata", {}).get("provider_used", "") or selected_visual.get("source_platform", "")).strip()
        timestamp = str(
            live_data.get("data_timestamp")
            or bundle.get("metadata", {}).get("data_timestamp", "")
            or selected_visual.get("cached_at", "")
            or ""
        )
        article_url = str(bundle.get("metadata", {}).get("article_url", "") or "")
        selected_path = str(selected_visual.get("selected_path", "") or "")
        selected_image_url = str(selected_visual.get("image_url", "") or "")
        selected_source_url = str(selected_visual.get("source_url", "") or "")
        selected_source_title = str(selected_visual.get("source_title", "") or "")
        selected_license = str(selected_visual.get("license_label", "") or "")

        sources: list[dict[str, Any]] = []
        for role, value in (
            ("player_image", bundle.get("player_image", "")),
            ("team_badge", bundle.get("team_badge", "")),
            ("flag", bundle.get("flag", "")),
            ("logo", bundle.get("logo", "")),
            ("article_thumbnail", bundle.get("article_thumbnail", "")),
        ):
            path_value = str(value or "")
            if not path_value:
                continue
            role_source = {}
            if role == "article_thumbnail":
                role_source = dict(bundle.get("metadata", {}).get("article_thumbnail_source", {}))
            source = self._image_source_metadata(
                role=role,
                value=path_value,
                provider_used=provider_used,
                data_source_label=str(data_source.get("label", "UNKNOWN") or "UNKNOWN"),
                timestamp=timestamp,
                source_url=role_source.get("source_url", "") or (selected_source_url if path_value == selected_image_url or path_value == selected_path else ""),
                source_name=role_source.get("source_name", "") or selected_source_title,
                license_label=role_source.get("license_label", "") or selected_license,
                article_url=article_url,
                cached_at=str(selected_visual.get("cached_at", "") or ""),
            )
            sources.append(source)

        if selected_image_url or selected_path:
            primary_value = selected_path or selected_image_url
            primary = self._image_source_metadata(
                role="primary_image",
                value=primary_value,
                provider_used=provider_used,
                data_source_label=str(data_source.get("label", "UNKNOWN") or "UNKNOWN"),
                timestamp=timestamp,
                source_url=selected_source_url or (selected_image_url if selected_image_url.startswith("http") else ""),
                source_name=selected_source_title,
                license_label=selected_license,
                article_url=article_url,
                cached_at=str(selected_visual.get("cached_at", "") or ""),
            )
            sources.append(primary)

        deduped: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in sources:
            key = "|".join([item.get("role", ""), item.get("local_path", ""), item.get("image_url", ""), item.get("source_url", "")])
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)
        return deduped

    def _primary_image_source(self, image_sources: list[dict[str, Any]]) -> dict[str, Any]:
        if not image_sources:
            return {}
        for role in ("primary_image", "player_image", "team_badge", "article_thumbnail", "logo", "flag"):
            for source in image_sources:
                if source.get("role") == role and not source.get("is_placeholder", False):
                    return deepcopy(source)
        return {}

    def _image_source_metadata(
        self,
        *,
        role: str,
        value: str,
        provider_used: str,
        data_source_label: str,
        timestamp: str,
        source_url: str,
        source_name: str,
        license_label: str,
        article_url: str,
        cached_at: str,
    ) -> dict[str, Any]:
        parsed = urlparse(value)
        is_remote = parsed.scheme in {"http", "https"}
        local_path = "" if is_remote else value
        image_url = value if is_remote else ""
        placeholder = self._is_placeholder_value(value)

        if local_path and not source_name:
            source_name = "Local Approved Asset"
        if local_path and not license_label:
            license_label = "LOCAL APPROVED ASSET"
        if is_remote and provider_used == "api_football" and not source_name:
            source_name = "API-Football"
        if is_remote and provider_used == "api_football" and not license_label:
            license_label = "PROVIDER IMAGE"

        return {
            "role": role,
            "image_url": image_url,
            "local_path": local_path,
            "source_url": source_url or (image_url if provider_used == "api_football" else ""),
            "source_name": source_name,
            "license_label": license_label,
            "provider_used": provider_used,
            "data_source": data_source_label,
            "timestamp": timestamp,
            "cached_at": cached_at or timestamp,
            "article_url": article_url,
            "is_placeholder": placeholder,
        }

    def _is_placeholder_value(self, value: str) -> bool:
        lowered = value.lower()
        if "/placeholder/" in lowered:
            return True
        name = Path(lowered).name
        return name.startswith("generic-") or "placeholder" in name

    def _download_image(self, url: str, event_id: str, candidate_id: str) -> Path | None:
        try:
            response = requests.get(
                url,
                timeout=self.config["download_timeout"],
                headers={"User-Agent": self.config["user_agent"]},
                stream=True,
            )
            response.raise_for_status()
        except Exception:
            return None
        content_type = response.headers.get("Content-Type", "image/jpeg")
        if not content_type.startswith("image/"):
            return None
        ext = ".jpg"
        if "png" in content_type:
            ext = ".png"
        elif "webp" in content_type:
            ext = ".webp"
        target = VISUAL_CACHE_RAW_DIR / f"{event_id}_{candidate_id}{ext}"
        with target.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if chunk:
                    handle.write(chunk)
        return target


_ASSET_FETCHER: AssetFetcher | None = None


def get_asset_fetcher() -> AssetFetcher:
    global _ASSET_FETCHER
    if _ASSET_FETCHER is None:
        _ASSET_FETCHER = AssetFetcher()
    return _ASSET_FETCHER
