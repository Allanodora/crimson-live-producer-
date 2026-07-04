from __future__ import annotations

import json
import os
import time
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from packages.asset_fetcher import get_asset_fetcher
from packages.asset_fetcher.models import EntityRecord
from packages.data_resolver import get_data_resolver
from packages.data_resolver.resolver import DataResolver
from packages.data_resolver.providers import ApiFootballLiveProvider, ProviderRegistry
from packages.generic_sources import GenericTopicResolver
from packages.asset_fetcher.resolver import build_alias_index, resolve_entities
from packages.producer_brain import ProducerBrain
from packages.visual_director import process_sentence
from packages.visual_director.live import FastVisualDirector
from packages.visual_director.planner import build_visual_plan
from packages.visual_director.timeline import TimelineStore
from services.api.live_session import LiveSession
from services.api.server import ControlState, detect_producer_request, handle_demo_text, handle_transcript, split_live_sentences


class FakeFastProcessor:
    def __init__(self) -> None:
        self.process_calls = 0
        self.query_key = "fake-query-key"

    def process(self, text: str, query_cache=None, clock=None) -> dict:
        self.process_calls += 1
        time.sleep(0.03)
        result = {
            "input_item": {"title": text, "topic": text},
            "record": {"title": text, "id": "record-1", "entities": ["Brazil"]},
            "visual_intent": {"visual_type": "football_fan_reaction"},
            "visual_queries": ["Brazil meme"],
            "overlay_payload": {
                "headline": "Brazil Fan Check",
                "subheadline": text,
                "visual_category": "topic_card",
                "layout_mode": "top_left_card",
                "card": {"id": "football-fan-reaction"},
                "selected_visual": {"placeholder_id": "football-fan-reaction"},
            },
            "timeline_entry": {
                "input_text": text,
                "headline": "Brazil Fan Check",
                "placeholder_id": "football-fan-reaction",
            },
        }
        return {
            "result": result,
            "timings": {
                "input_item_ms": 2.0,
                "record_ms": 10.0,
                "intent_ms": 8.0,
                "queries_ms": 6.0,
                "placeholder_ms": 2.0,
            },
            "query_cache_hit": False,
            "query_key": self.query_key,
        }

    def clone_cached_result(self, cached_result: dict, text: str) -> dict:
        cloned = deepcopy(cached_result)
        cloned["input_item"]["title"] = text
        cloned["record"]["title"] = text
        cloned["overlay_payload"]["subheadline"] = text
        cloned["timeline_entry"]["input_text"] = text
        return cloned


class FakeLiveFootballProvider:
    def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
        return {
            "player": {},
            "team": {
                "name": "Portugal",
                "league": "UEFA Nations League",
                "recent_form": "W-W-W-W-W",
                "next_fixture": "Portugal vs Spain",
                "last_result": "Portugal 3-0 Croatia",
                "standings_position": "1st",
                "source": "FakeLiveFeed",
                "updated_at": "2026-07-03T08:00:00+00:00",
            },
            "quote": {},
            "match": {},
            "article": {},
            "provider": "fake_live_provider",
            "status": "ok",
            "source_kind": "live",
        }


class FakeLineupLiveProvider:
    def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
        return {
            "player": {},
            "team": {
                "name": "Brazil",
                "league": "World Cup",
                "recent_form": "",
                "next_fixture": "Brazil vs Japan",
                "last_result": "",
                "standings_position": "",
                "source": "FakeLineupFeed",
                "updated_at": "2026-07-04T00:00:00+00:00",
            },
            "quote": {},
            "match": {
                "score": "Brazil 1-0 Japan",
                "minute": "67",
                "possession": "62% / 38%",
                "shots": "11 / 4",
                "xg": "",
                "cards": "1",
                "corners": "5 / 2",
                "lineups": [
                    {
                        "team": {"name": "Brazil"},
                        "formation": "4-3-3",
                        "coach": {"name": "Dorival Junior"},
                        "startXI": [{"player": {"name": name}} for name in ["Alisson", "Danilo", "Marquinhos", "Bruno Guimaraes", "Vinicius Junior"]],
                        "substitutes": [{"player": {"name": name}} for name in ["Martinelli", "Joao Gomes", "Endrick", "Bremer"]],
                    },
                    {
                        "team": {"name": "Japan"},
                        "formation": "4-2-3-1",
                        "coach": {"name": "Hajime Moriyasu"},
                        "startXI": [{"player": {"name": name}} for name in ["Suzuki", "Tomiyasu", "Ito", "Kamada", "Mitoma"]],
                        "substitutes": [{"player": {"name": name}} for name in ["Minamino", "Doan", "Kubo", "Tanaka"]],
                    },
                ],
                "source": "FakeLineupFeed",
                "updated_at": "2026-07-04T00:00:00+00:00",
            },
            "article": {},
            "provider": "fake_lineup_provider",
            "status": "ok",
            "source_kind": "live",
        }


class FakeNoSourceLiveProvider:
    def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
        return {
            "player": {},
            "team": {},
            "quote": {},
            "match": {},
            "article": {},
            "provider": "fake_no_source_live",
            "status": "no_live_fixture",
            "source_kind": "live",
        }


class FakeNoLineupLiveProvider:
    def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
        return {
            "player": {},
            "team": {
                "name": "Brazil",
                "league": "World Cup",
                "recent_form": "",
                "next_fixture": "Brazil vs Japan",
                "last_result": "",
                "standings_position": "",
                "source": "FakeNoLineupFeed",
                "updated_at": "2026-07-04T00:00:00+00:00",
            },
            "quote": {},
            "match": {
                "score": "Brazil 1-0 Japan",
                "minute": "67",
                "clock_or_status": "67",
                "status": "2H",
                "home_team": "Brazil",
                "away_team": "Japan",
                "competition": "World Cup",
                "match_id": "fixture-123",
                "kickoff": "2026-07-04T00:00:00+00:00",
                "lineups": [],
                "source": "FakeNoLineupFeed",
                "updated_at": "2026-07-04T00:00:00+00:00",
            },
            "article": {},
            "provider": "fake_no_lineup_provider",
            "status": "ok",
            "source_kind": "live",
        }


class FakeSnapshotMatchProvider:
    def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
        return {
            "player": {},
            "team": {
                "name": "Brazil",
                "league": "Friendly",
                "recent_form": "",
                "next_fixture": "Brazil vs Japan",
                "last_result": "",
                "standings_position": "",
                "source": "LocalSnapshot",
                "updated_at": "2026-07-04T00:00:00+00:00",
            },
            "quote": {},
            "match": {
                "score": "Brazil 0-0 Japan",
                "minute": "",
                "clock_or_status": "pre_match",
                "status": "pre_match",
                "home_team": "Brazil",
                "away_team": "Japan",
                "competition": "Friendly",
                "match_id": "",
                "kickoff": "",
                "lineups": [],
                "source": "LocalSnapshot",
                "updated_at": "2026-07-04T00:00:00+00:00",
            },
            "article": {},
            "provider": "local_football_snapshot",
            "status": "ok",
            "source_kind": "snapshot",
        }


class FakeRssNoUrlProvider:
    def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
        return {
            "article": {
                "headline": "AI browser fight latest",
                "source": "FakeFeed",
                "publish_time": "2026-07-04T00:00:00+00:00",
                "thumbnail": "",
                "summary": "Source missing URL.",
                "url": "",
            },
            "quote": {},
            "stories": [
                {
                    "title": "AI browser fight latest",
                    "description": "Source missing URL.",
                    "source": "FakeFeed",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "url": "",
                }
            ],
            "topic_key_points": ["AI browser fight latest"],
            "topic_people": ["CEO Example"],
            "provider": "fake_rss_no_url",
            "status": "ok",
            "source_kind": "rss",
        }


class FakeRssWithUrlProvider:
    def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
        return {
            "article": {
                "headline": "AI browser fight latest",
                "source": "FakeFeed",
                "publish_time": "2026-07-04T00:00:00+00:00",
                "thumbnail": "",
                "summary": "Source has URL.",
                "url": "https://example.com/story",
            },
            "quote": {},
            "stories": [
                {
                    "title": "AI browser fight latest",
                    "description": "Source has URL.",
                    "source": "FakeFeed",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "url": "https://example.com/story",
                }
            ],
            "topic_key_points": ["AI browser fight latest"],
            "topic_people": ["CEO Example"],
            "provider": "fake_rss_with_url",
            "status": "ok",
            "source_kind": "rss",
        }


class FakeUrlResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> "FakeUrlResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


class StubGenericRssProvider:
    def fetch_all(self, limit_per_feed: int = 20) -> list[dict]:
        return [
            {
                "title": "AI browser antitrust fight heats up",
                "description": "OpenAI and Google face new antitrust pressure.",
                "source": "BBC",
                "timestamp": "2026-07-04T00:00:00+00:00",
                "url": "https://example.com/ai-antitrust",
                "thumbnail": "https://example.com/thumb.jpg",
                "thumbnail_source_url": "https://example.com/ai-antitrust",
                "thumbnail_source_name": "BBC",
                "thumbnail_license_label": "",
                "has_image": True,
                "is_trending": True,
            },
            {
                "title": "AI browser antitrust fight heats up",
                "description": "Duplicate URL should be removed.",
                "source": "NPR",
                "timestamp": "2026-07-04T00:05:00+00:00",
                "url": "https://example.com/ai-antitrust",
                "thumbnail": "",
                "thumbnail_source_url": "",
                "thumbnail_source_name": "",
                "thumbnail_license_label": "",
                "has_image": False,
                "is_trending": False,
            },
            {
                "title": "Timeline grows around AI browser antitrust fight",
                "description": "Regulators and browser makers react.",
                "source": "TechCrunch",
                "timestamp": "2026-07-04T01:00:00+00:00",
                "url": "https://example.com/timeline",
                "thumbnail": "",
                "thumbnail_source_url": "",
                "thumbnail_source_name": "",
                "thumbnail_license_label": "",
                "has_image": False,
                "is_trending": False,
            },
            {
                "title": "Unsourced mention should be ignored",
                "description": "No URL present.",
                "source": "BadFeed",
                "timestamp": "2026-07-04T02:00:00+00:00",
                "url": "",
                "thumbnail": "",
                "thumbnail_source_url": "",
                "thumbnail_source_name": "",
                "thumbnail_license_label": "",
                "has_image": False,
                "is_trending": False,
            },
        ]


class StubGenericNewsProvider:
    def search(self, query: str, limit: int = 10) -> list[dict]:
        return [
            {
                "title": "Latest on AI browser antitrust fight",
                "description": "Google News result with a valid source URL.",
                "source": "google_news",
                "timestamp": "2026-07-04T03:00:00+00:00",
                "url": "https://example.com/google-news-story",
                "thumbnail": "",
                "thumbnail_source_url": "",
                "thumbnail_source_name": "",
                "thumbnail_license_label": "",
                "has_image": False,
                "is_trending": True,
            }
        ]


class StubGenericTrendsProvider:
    def fetch_related_queries(self, topic: str) -> list[str]:
        return ["browser antitrust", "openai antitrust"]


def fake_api_football_argentina_live_urlopen(request, timeout=0, context=None):  # type: ignore[no-untyped-def]
    full_url = request.full_url
    if "/fixtures?" in full_url:
        payload = {
            "response": [
                {
                    "fixture": {
                        "id": 999,
                        "date": "2026-07-03T20:00:00+00:00",
                        "status": {"elapsed": 73, "short": "2H", "long": "Second Half"},
                    },
                    "league": {"name": "World Cup"},
                    "teams": {
                        "home": {"name": "Argentina"},
                        "away": {"name": "Cape Verde Islands"},
                    },
                    "goals": {"home": 2, "away": 1},
                }
            ]
        }
    elif "/fixtures/statistics?" in full_url:
        payload = {
            "response": [
                {
                    "team": {"name": "Argentina"},
                    "statistics": [
                        {"type": "Ball Possession", "value": "58%"},
                        {"type": "Total Shots", "value": 12},
                        {"type": "Shots on Goal", "value": 6},
                        {"type": "Corner Kicks", "value": 7},
                    ],
                },
                {
                    "team": {"name": "Cape Verde Islands"},
                    "statistics": [
                        {"type": "Ball Possession", "value": "42%"},
                        {"type": "Total Shots", "value": 8},
                        {"type": "Shots on Goal", "value": 3},
                        {"type": "Corner Kicks", "value": 2},
                    ],
                },
            ]
        }
    elif "/fixtures/events?" in full_url:
        payload = {
            "response": [
                {"type": "Goal", "team": {"name": "Argentina"}},
                {"type": "Card", "team": {"name": "Cape Verde Islands"}},
            ]
        }
    elif "/fixtures/lineups?" in full_url:
        payload = {
            "response": [
                {
                    "team": {"name": "Argentina"},
                    "formation": "4-3-3",
                    "coach": {"name": "Lionel Scaloni"},
                    "startXI": [{"player": {"name": "Emi Martinez"}}],
                    "substitutes": [{"player": {"name": "Julian Alvarez"}}],
                },
                {
                    "team": {"name": "Cape Verde Islands"},
                    "formation": "4-2-3-1",
                    "coach": {"name": "Bubista"},
                    "startXI": [{"player": {"name": "Vozinha"}}],
                    "substitutes": [{"player": {"name": "Bebe"}}],
                },
            ]
        }
    else:
        payload = {"response": []}
    return FakeUrlResponse(payload)


def fake_api_football_loudoun_live_urlopen(request, timeout=0, context=None):  # type: ignore[no-untyped-def]
    full_url = request.full_url
    if "/fixtures?" in full_url:
        payload = {
            "response": [
                {
                    "fixture": {
                        "id": 1493559,
                        "date": "2026-07-03T23:30:00+00:00",
                        "status": {"elapsed": 57, "short": "2H", "long": "Second Half"},
                    },
                    "league": {"name": "USL Championship"},
                    "teams": {
                        "home": {"name": "Loudoun United"},
                        "away": {"name": "Sporting JAX"},
                    },
                    "goals": {"home": 0, "away": 1},
                }
            ]
        }
    elif "/fixtures/statistics?" in full_url:
        payload = {"response": []}
    elif "/fixtures/events?" in full_url:
        payload = {
            "response": [
                {"type": "Goal", "team": {"name": "Sporting JAX"}},
            ]
        }
    elif "/fixtures/lineups?" in full_url:
        payload = {
            "response": [
                {
                    "team": {"name": "Loudoun United", "logo": "https://media.api-sports.io/football/teams/3999.png"},
                    "formation": "3-4-1-2",
                    "coach": {"name": "Anthony Limbrick"},
                    "startXI": [{"player": {"name": "E. Bandre"}}],
                    "substitutes": [{"player": {"name": "A. Souper"}}],
                },
                {
                    "team": {"name": "Sporting JAX", "logo": "https://media.api-sports.io/football/teams/25959.png"},
                    "formation": "4-2-3-1",
                    "coach": {"name": "Sporting JAX Coach"},
                    "startXI": [{"player": {"name": "C. Olivares"}}],
                    "substitutes": [{"player": {"name": "J. McGuire"}}],
                },
            ]
        }
    else:
        payload = {"response": []}
    return FakeUrlResponse(payload)


class DemoPipelineTest(unittest.TestCase):
    def _strict_image_block(
        self,
        image_source: dict,
        *,
        data_source_label: str = "LIVE DATA",
        previous_overlay: dict | None = None,
        visual_category: str = "topic_card",
    ) -> dict | None:
        director = FastVisualDirector()
        result = {
            "overlay_payload": {
                "visual_category": visual_category,
                "provider_used": image_source.get("provider_used", ""),
                "active_topic": {},
                "current_card": {
                    "data_source": {"label": data_source_label},
                    "provider_used": image_source.get("provider_used", ""),
                    "fallback_chain": [],
                    "last_updated": image_source.get("timestamp", ""),
                    "image_source": dict(image_source),
                    "image_sources": [dict(image_source)],
                    "article_url": image_source.get("article_url", ""),
                },
            },
            "timeline_entry": {},
            "producer_brain": {},
        }
        return director._strict_source_block(
            result=result,
            resolved_data={},
            command={"action": "focus_subject"},
            memory_state={"current_visual": previous_overlay or {}},
            text="Pull up example",
            effective_text="Pull up example",
        )

    def test_detect_producer_request_flags_commands_only(self) -> None:
        self.assertEqual(detect_producer_request("pull up the latest", {})["command"]["action"], "show_latest")
        self.assertEqual(detect_producer_request("can you show sources", {})["command"]["action"], "show_sources")
        self.assertEqual(detect_producer_request("show me the sources", {})["command"]["action"], "show_sources")
        self.assertEqual(detect_producer_request("show lineup", {"topic_type": "sports_match"})["command"]["action"], "show_lineup")
        self.assertEqual(detect_producer_request("what changed", {"topic_type": "sports_match"})["command"]["action"], "show_changes")
        self.assertIsNone(detect_producer_request("Brazil look nervous right now", {}))

    def test_sentence_to_overlay_and_timeline(self) -> None:
        text = "Brazil are playing too relaxed"

        direct = process_sentence(text)
        self.assertEqual(direct["record"]["title"], text)
        self.assertIn("Brazil", direct["record"]["entities"])
        self.assertEqual(direct["overlay_payload"]["selected_visual"]["type"], "local_asset_bundle")
        self.assertTrue(direct["overlay_payload"]["card"]["id"])
        self.assertEqual(direct["visual_plan"]["visual_category"], "topic_card")
        self.assertEqual(direct["visual_plan"]["layout_mode"], "top_left_card")
        self.assertEqual(direct["overlay_payload"]["visual_plan"]["visual_category"], direct["visual_plan"]["visual_category"])
        self.assertEqual(direct["overlay_payload"]["layout_mode"], "top_left_card")
        self.assertEqual(direct["overlay_payload"]["headline"], "Brazil")
        self.assertEqual(direct["overlay_payload"]["card"]["visual_category"], "topic_card")
        self.assertEqual(direct["overlay_payload"]["assets"]["title"], "Brazil")
        self.assertEqual(direct["visual_plan"]["template_name"], "country_card")
        self.assertTrue(direct["overlay_payload"]["assets"]["query_plan"]["queries"])
        self.assertIn("memory_state", direct)
        self.assertIn("command", direct)

        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FakeFastProcessor())
            api_result = handle_demo_text(text, session)
            overlay = store.load_current_overlay()
            timeline = store.list_entries()

            self.assertEqual(api_result["record"]["title"], text)
            self.assertEqual(overlay["headline"], api_result["overlay_payload"]["headline"])
            self.assertEqual(
                overlay["selected_visual"]["placeholder_id"],
                api_result["overlay_payload"]["selected_visual"]["placeholder_id"],
            )
            self.assertEqual(timeline[-1]["input_text"], text)
            self.assertEqual(
                timeline[-1]["placeholder_id"],
                api_result["timeline_entry"]["placeholder_id"],
            )

    def test_auto_overlay_pause_and_clear(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FakeFastProcessor())
            control_state = ControlState(auto_overlay_enabled=False)

            first = handle_demo_text("Brazil are playing too relaxed", session, control_state)
            self.assertFalse(first["auto_overlay_enabled"])
            self.assertEqual(store.load_current_overlay(), {})
            self.assertEqual(store.list_entries()[-1]["headline"], first["timeline_entry"]["headline"])

            control_state.auto_overlay_enabled = True
            second = handle_demo_text("Chelsea look brilliant today", session, control_state)
            self.assertEqual(
                store.load_current_overlay()["headline"],
                second["overlay_payload"]["headline"],
            )

            store.clear_current_overlay()
            self.assertEqual(store.load_current_overlay(), {})

    def test_repeated_inputs_use_cache_and_improve_latency(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            processor = FakeFastProcessor()
            session = LiveSession(store, processor=processor)

            first = session.process_text("Brazil are playing too relaxed")
            second = session.process_text("Brazil are playing too relaxed")
            snapshot = session.performance_snapshot()

            self.assertEqual(processor.process_calls, 1)
            self.assertFalse(first["performance"]["decision_cache_hit"])
            self.assertTrue(second["performance"]["decision_cache_hit"])
            self.assertGreater(first["performance"]["input_latency_ms"], second["performance"]["input_latency_ms"])
            self.assertEqual(snapshot["cache"]["decision_hits"], 1)
            self.assertEqual(snapshot["cache"]["decision_misses"], 1)

    def test_visual_planner_heuristics(self) -> None:
        expectations = [
            ("Brazil are playing too relaxed", "topic_card", "top_left_card"),
            ("What did Ronaldo say?", "quote", "top_left_card"),
            ("Show Portugal stats", "stat", "top_left_card"),
            ("Pull up the article about Croatia", "article", "top_left_card"),
            ("Compare Portugal and Croatia", "comparison", "side_card"),
        ]

        for text, expected_category, expected_layout in expectations:
            direct = process_sentence(text)
            self.assertEqual(direct["visual_plan"]["visual_category"], expected_category)
            self.assertEqual(direct["overlay_payload"]["visual_category"], expected_category)
            self.assertEqual(direct["overlay_payload"]["layout_mode"], expected_layout)

        record = {"entities": ["Ronaldo"], "primary_subject": "Ronaldo"}
        quote_plan = build_visual_plan("What did Ronaldo say?", record, resolved_entities=[{"name": "Cristiano Ronaldo", "entity_type": "player"}])
        self.assertEqual(quote_plan["visual_category"], "quote")

    def test_asset_fetcher_alias_and_bundle_resolution(self) -> None:
        fetcher = get_asset_fetcher()
        resolved = fetcher.resolve_entities("CR7 is slowing the game down")
        self.assertTrue(resolved)
        self.assertEqual(resolved[0].name, "Cristiano Ronaldo")
        bundle = fetcher.select_assets(
            {
                "visual_category": "topic_card",
                "template_name": "player_card",
                "subject": "Cristiano Ronaldo",
            },
            resolved,
            "CR7 is slowing the game down",
        )
        self.assertEqual(bundle["title"], "Cristiano Ronaldo")
        self.assertEqual(bundle["asset_type"], "player")
        self.assertTrue(bundle["image"].endswith(".svg"))
        self.assertEqual(bundle["selected_visual"]["type"], "local_asset_bundle")
        self.assertTrue(bundle["query_plan"]["queries"])
        self.assertIn("/assets/players/", bundle["player_image"])
        self.assertIn("/assets/flags/portugal.svg", bundle["flag"])
        self.assertFalse(bundle["fallback_used"])

    def test_club_resolver_rejects_generic_suffix_only_matches(self) -> None:
        records = [
            EntityRecord(
                entity_id="club:manchester-united",
                name="Manchester United",
                entity_type="club",
                country="England",
                aliases=("Man United", "United", "Manchester Utd"),
            ),
            EntityRecord(
                entity_id="club:manchester-city",
                name="Manchester City",
                entity_type="club",
                country="England",
                aliases=("Man City", "City"),
            ),
            EntityRecord(
                entity_id="club:sporting-cp",
                name="Sporting CP",
                entity_type="club",
                country="Portugal",
                aliases=("Sporting", "Sporting Lisbon"),
            ),
        ]
        alias_index = build_alias_index(records, {})

        loudoun = resolve_entities("we are watching Loudoun United vs Sporting JAX", alias_index)
        self.assertEqual(loudoun, [])

        sporting_jax = resolve_entities("Sporting JAX are pressing high", alias_index)
        self.assertEqual(sporting_jax, [])

        man_united = resolve_entities("Manchester United are under pressure", alias_index)
        self.assertEqual(man_united[0].name, "Manchester United")

        man_city = resolve_entities("Manchester City keep the ball well", alias_index)
        self.assertEqual(man_city[0].name, "Manchester City")

    def test_real_local_assets_flow_into_overlay_payload(self) -> None:
        ronaldo = process_sentence("Pull up Ronaldo")
        self.assertIn("/assets/players/cristiano-ronaldo.svg", ronaldo["overlay_payload"]["player_image"])
        self.assertIn("/assets/flags/portugal.svg", ronaldo["overlay_payload"]["flag"])
        self.assertFalse(ronaldo["overlay_payload"]["fallback_used"])

        portugal_stats = process_sentence("Show Portugal stats")
        self.assertIn("/assets/teams/portugal.svg", portugal_stats["overlay_payload"]["team_badge"])
        self.assertIn("/assets/flags/portugal.svg", portugal_stats["overlay_payload"]["flag"])

        croatia_article = process_sentence("Pull up article about Croatia")
        self.assertIn("/assets/articles/croatia.svg", croatia_article["overlay_payload"]["article_thumbnail"])

        comparison = process_sentence("Compare Portugal and Croatia")
        comparison_assets = comparison["overlay_payload"]["assets"]["comparison_assets"]
        self.assertIn("/assets/teams/portugal.svg", comparison_assets[0]["team_badge"])
        self.assertIn("/assets/teams/croatia.svg", comparison_assets[1]["team_badge"])

    def test_data_resolver_and_overlay_use_real_data(self) -> None:
        resolver = get_data_resolver()
        resolver.cache._store.clear()
        resolved_data = resolver.resolve(
            {"title": "Show Portugal stats"},
            {"visual_category": "stat", "subject": "Portugal"},
            [{"entity_id": "country:portugal", "name": "Portugal", "entity_type": "country"}],
        )
        self.assertEqual(resolved_data["team"]["name"], "Portugal")
        self.assertEqual(resolved_data["team"]["league"], "UEFA Nations League")
        self.assertFalse(resolved_data["cache_hit"])
        self.assertEqual(resolved_data["data_source"]["label"], "SNAPSHOT")
        self.assertEqual(resolved_data["provider_used"], "local_football_snapshot")

        cached = resolver.resolve(
            {"title": "Show Portugal stats"},
            {"visual_category": "stat", "subject": "Portugal"},
            [{"entity_id": "country:portugal", "name": "Portugal", "entity_type": "country"}],
        )
        self.assertTrue(cached["cache_hit"])
        self.assertEqual(cached["data_source"]["label"], "CACHE")

        stats_result = process_sentence("Show Portugal stats")
        slots = stats_result["overlay_payload"]["fields"]["slots"]
        self.assertEqual(slots[0]["value"], "W-W-D-W-L")
        self.assertEqual(slots[1]["value"], "Portugal vs Spain")
        self.assertEqual(slots[2]["value"], "Final")
        self.assertIn(stats_result["overlay_payload"]["data_source"]["label"], {"SNAPSHOT", "CACHE"})

        quote_result = process_sentence("What did Ronaldo say?")
        self.assertNotIn("pending", quote_result["overlay_payload"]["fields"]["quote_text"].lower())
        self.assertIn("Cristiano Ronaldo", quote_result["overlay_payload"]["fields"]["attribution"])

        article_result = process_sentence("Pull up article about Croatia")
        self.assertNotIn("placeholder", article_result["overlay_payload"]["fields"]["source"].lower())
        self.assertTrue(article_result["overlay_payload"]["fields"]["summary"])

    def test_data_resolver_prefers_live_provider_and_marks_source(self) -> None:
        resolver = get_data_resolver()
        resolver.cache._store.clear()
        original_live = resolver.providers._providers.get("live_football")
        resolver.providers._providers["live_football"] = FakeLiveFootballProvider()
        try:
            resolved_data = resolver.resolve(
                {"title": "Show Portugal stats"},
                {"visual_category": "stat", "subject": "Portugal", "confidence": 0.92},
                [{"entity_id": "country:portugal", "name": "Portugal", "entity_type": "country", "confidence": 0.99}],
            )
            self.assertEqual(resolved_data["team"]["source"], "FakeLiveFeed")
            self.assertEqual(resolved_data["data_source"]["label"], "LIVE DATA")
            self.assertEqual(resolved_data["provider_used"], "fake_live_provider")
            self.assertFalse(resolved_data["is_stale"])
            self.assertEqual(resolved_data["fallback_chain"][0]["provider"], "live_football")
        finally:
            resolver.cache._store.clear()
            if original_live is None:
                resolver.providers._providers.pop("live_football", None)
            else:
                resolver.providers._providers["live_football"] = original_live

    def test_api_football_env_selects_api_football_provider(self) -> None:
        with patch.dict(os.environ, {"FOOTBALL_API_PROVIDER": "api_football", "FOOTBALL_API_KEY": "test-key"}, clear=False):
            registry = ProviderRegistry()
            provider = registry.provider("live_football")
            self.assertIsInstance(provider, ApiFootballLiveProvider)
            status = registry.live_provider_status()
            self.assertEqual(status["configured_provider"], "api_football")
            self.assertEqual(status["selected_provider_class"], "ApiFootballLiveProvider")
            self.assertTrue(status["api_key_present"])

    def test_api_football_missing_key_does_not_crash(self) -> None:
        with patch.dict(os.environ, {"FOOTBALL_API_PROVIDER": "api_football"}, clear=False):
            original_key = os.environ.pop("FOOTBALL_API_KEY", None)
            try:
                provider = ProviderRegistry().provider("live_football")
                resolved = provider.resolve(
                    {"title": "Brazil vs Japan"},
                    {"visual_category": "stat", "subject": "Brazil vs Japan"},
                    [{"name": "Brazil", "entity_type": "country"}, {"name": "Japan", "entity_type": "country"}],
                )
                self.assertEqual(resolved["provider"], "api_football")
                self.assertEqual(resolved["status"], "unavailable")
            finally:
                if original_key is not None:
                    os.environ["FOOTBALL_API_KEY"] = original_key

    def test_api_football_mocked_fixture_maps_to_live_data(self) -> None:
        def fake_urlopen(request, timeout=0, context=None):  # type: ignore[no-untyped-def]
            full_url = request.full_url
            if "/fixtures?" in full_url:
                payload = {
                    "response": [
                        {
                            "fixture": {"id": 123, "status": {"elapsed": 67, "short": "2H"}},
                            "league": {"name": "World Cup"},
                            "teams": {"home": {"name": "Brazil"}, "away": {"name": "Japan"}},
                            "goals": {"home": 1, "away": 0},
                        }
                    ]
                }
            elif "/fixtures/statistics?" in full_url:
                payload = {
                    "response": [
                        {"team": {"name": "Brazil"}, "statistics": [{"type": "Ball Possession", "value": "62%"}, {"type": "Total Shots", "value": 11}, {"type": "Corner Kicks", "value": 5}]},
                        {"team": {"name": "Japan"}, "statistics": [{"type": "Ball Possession", "value": "38%"}, {"type": "Total Shots", "value": 4}, {"type": "Corner Kicks", "value": 2}]},
                    ]
                }
            elif "/fixtures/events?" in full_url:
                payload = {"response": [{"type": "Card"}, {"type": "Goal"}]}
            elif "/fixtures/lineups?" in full_url:
                payload = {"response": [{"team": {"name": "Brazil"}}, {"team": {"name": "Japan"}}]}
            else:
                payload = {"response": []}
            return FakeUrlResponse(payload)

        with patch.dict(os.environ, {"FOOTBALL_API_PROVIDER": "api_football", "FOOTBALL_API_KEY": "test-key"}, clear=False):
            with patch("packages.data_resolver.providers.urlopen", side_effect=fake_urlopen):
                resolver = DataResolver()
                resolved = resolver.resolve(
                    {"title": "show score"},
                    {"visual_category": "stat", "subject": "Brazil vs Japan"},
                    [{"name": "Brazil", "entity_type": "country"}, {"name": "Japan", "entity_type": "country"}],
                )
                self.assertEqual(resolved["data_source"]["label"], "LIVE DATA")
                self.assertEqual(resolved["provider_used"], "api_football")
                self.assertEqual(resolved["match"]["source"], "API-Football")
                self.assertEqual(resolved["fallback_chain"][0]["status"], "ok")

    def test_demo_start_match_uses_direct_live_lookup_path(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            session.reset()
            with patch.dict(os.environ, {"FOOTBALL_API_PROVIDER": "api_football", "FOOTBALL_API_KEY": "test-key"}, clear=False):
                with patch("packages.data_resolver.providers.urlopen", side_effect=fake_api_football_argentina_live_urlopen):
                    started = handle_demo_text("we are watching Argentina vs Cape Verde Islands", session, control_state)
                    self.assertEqual(started["command"]["action"], "start_match")
                    self.assertEqual(started["overlay_payload"]["data_source"]["label"], "LIVE DATA")
                    self.assertEqual(started["overlay_payload"]["provider_used"], "api_football")
                    sports = started["overlay_payload"]["active_topic"]["sports"]
                    self.assertEqual(sports["home_team"], "Argentina")
                    self.assertEqual(sports["away_team"], "Cape Verde Islands")
                    self.assertEqual(sports["score"], "Argentina 2-1 Cape Verde Islands")
                    self.assertEqual(sports["match_id"], "999")
                    self.assertEqual(started["overlay_payload"]["clock_or_status"], "73")

                    score = handle_demo_text("show score", session, control_state)
                    self.assertEqual(score["overlay_payload"]["data_source"]["label"], "LIVE DATA")
                    self.assertEqual(score["overlay_payload"]["provider_used"], "api_football")
                    self.assertEqual(score["overlay_payload"]["active_topic"]["sports"]["match_id"], "999")

                    lineup = handle_demo_text("show lineup", session, control_state)
                    self.assertEqual(lineup["overlay_payload"]["data_source"]["label"], "LIVE DATA")
                    self.assertEqual(lineup["overlay_payload"]["provider_used"], "api_football")
                    self.assertEqual(lineup["overlay_payload"]["visual_category"], "lineup")

    def test_live_match_does_not_inherit_false_famous_club_entity_metadata(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            session.reset()
            with patch.dict(os.environ, {"FOOTBALL_API_PROVIDER": "api_football", "FOOTBALL_API_KEY": "test-key"}, clear=False):
                with patch("packages.data_resolver.providers.urlopen", side_effect=fake_api_football_loudoun_live_urlopen):
                    result = handle_demo_text("we are watching Loudoun United vs Sporting JAX", session, control_state)
                    self.assertNotEqual(result["overlay_payload"].get("resolved_entity"), "Manchester United")
                    self.assertNotEqual(result["overlay_payload"]["assets"].get("title"), "Manchester United")
                    self.assertEqual(result["overlay_payload"]["provider_used"], "api_football")
                    self.assertEqual(result["overlay_payload"]["active_topic"]["sports"]["match_id"], "1493559")

    def test_strict_mode_blocks_unknown_source_and_keeps_previous_overlay(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            with TemporaryDirectory() as temp_dir:
                store = TimelineStore(Path(temp_dir))
                session = LiveSession(store, processor=FastVisualDirector())
                control_state = ControlState()
                director = session.processor
                assert director is not None
                director.data_resolver.cache._store.clear()
                director.data_resolver.providers._providers["live_football"] = FakeLineupLiveProvider()
                good = handle_demo_text("we are watching Brazil vs Japan", session, control_state)
                self.assertEqual(good["overlay_payload"]["data_source"]["label"], "LIVE DATA")
                previous_headline = store.load_current_overlay()["headline"]

                director.data_resolver.cache._store.clear()
                director.data_resolver.providers._providers["live_football"] = FakeNoSourceLiveProvider()
                director.data_resolver.providers._providers["local_football"] = FakeSnapshotMatchProvider()
                blocked = handle_demo_text("show score", session, control_state)
                self.assertTrue(blocked["strict_source_notice"]["blocked"])
                self.assertEqual(blocked["status_message"], "No reliable source-backed update found.")
                self.assertEqual(store.load_current_overlay()["headline"], previous_headline)
                self.assertEqual(session.performance_snapshot()["last_blocked_reason"], blocked["strict_source_notice"]["reason"])

    def test_strict_mode_allows_wikimedia_image_with_source_url(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            blocked = self._strict_image_block(
                {
                    "role": "primary_image",
                    "image_url": "https://upload.wikimedia.org/example/ronaldo.jpg",
                    "local_path": "",
                    "source_url": "https://commons.wikimedia.org/wiki/File:Cristiano_Ronaldo.jpg",
                    "source_name": "Wikimedia Commons",
                    "license_label": "CC BY-SA 4.0",
                    "provider_used": "wikimedia_commons",
                    "data_source": "RSS",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "cached_at": "2026-07-04T00:00:00+00:00",
                    "article_url": "https://example.com/story",
                    "is_placeholder": False,
                },
                data_source_label="LIVE DATA",
            )
            self.assertIsNone(blocked)

    def test_strict_mode_allows_local_approved_asset_image(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            blocked = self._strict_image_block(
                {
                    "role": "primary_image",
                    "image_url": "",
                    "local_path": "/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/asset_fetcher/assets/players/cristiano-ronaldo.svg",
                    "source_url": "",
                    "source_name": "Local Approved Asset",
                    "license_label": "LOCAL APPROVED ASSET",
                    "provider_used": "local_assets",
                    "data_source": "LIVE DATA",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "cached_at": "2026-07-04T00:00:00+00:00",
                    "article_url": "",
                    "is_placeholder": False,
                },
            )
            self.assertIsNone(blocked)

    def test_strict_mode_allows_api_football_logo_image(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            blocked = self._strict_image_block(
                {
                    "role": "team_badge",
                    "image_url": "https://media.api-sports.io/football/teams/33.png",
                    "local_path": "",
                    "source_url": "https://media.api-sports.io/football/teams/33.png",
                    "source_name": "API-Football",
                    "license_label": "PROVIDER IMAGE",
                    "provider_used": "api_football",
                    "data_source": "LIVE DATA",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "cached_at": "2026-07-04T00:00:00+00:00",
                    "article_url": "",
                    "is_placeholder": False,
                },
            )
            self.assertIsNone(blocked)

    def test_strict_mode_allows_cached_image_with_source_url(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            fresh_timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
            blocked = self._strict_image_block(
                {
                    "role": "primary_image",
                    "image_url": "https://upload.wikimedia.org/example/cache.jpg",
                    "local_path": "/tmp/crimson-cache/example.jpg",
                    "source_url": "https://commons.wikimedia.org/wiki/File:Example.jpg",
                    "source_name": "Wikimedia Commons",
                    "license_label": "CC BY 4.0",
                    "provider_used": "decision_cache",
                    "data_source": "CACHE",
                    "timestamp": fresh_timestamp,
                    "cached_at": fresh_timestamp,
                    "article_url": "",
                    "is_placeholder": False,
                },
                data_source_label="CACHE",
            )
            self.assertIsNone(blocked)

    def test_strict_mode_blocks_image_without_source_url(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            blocked = self._strict_image_block(
                {
                    "role": "primary_image",
                    "image_url": "https://example.com/random.jpg",
                    "local_path": "",
                    "source_url": "",
                    "source_name": "Unknown scraper",
                    "license_label": "",
                    "provider_used": "web_source",
                    "data_source": "LIVE DATA",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "cached_at": "2026-07-04T00:00:00+00:00",
                    "article_url": "",
                    "is_placeholder": False,
                },
            )
            self.assertIsNotNone(blocked)
            self.assertIn("missing a source URL", blocked["strict_source_notice"]["reason"])

    def test_strict_mode_blocks_placeholder_image(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            blocked = self._strict_image_block(
                {
                    "role": "primary_image",
                    "image_url": "",
                    "local_path": "/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/asset_fetcher/assets/placeholder/generic-topic.svg",
                    "source_url": "",
                    "source_name": "Placeholder",
                    "license_label": "PLACEHOLDER",
                    "provider_used": "local_assets",
                    "data_source": "LIVE DATA",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "cached_at": "2026-07-04T00:00:00+00:00",
                    "article_url": "",
                    "is_placeholder": True,
                },
            )
            self.assertIsNotNone(blocked)
            self.assertIn("Placeholder image", blocked["strict_source_notice"]["reason"])

    def test_strict_mode_keeps_previous_overlay_when_image_blocked(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            previous_overlay = {
                "headline": "Previous Good Overlay",
                "data_source": {"label": "LIVE DATA"},
                "active_topic": {},
            }
            blocked = self._strict_image_block(
                {
                    "role": "primary_image",
                    "image_url": "",
                    "local_path": "/Users/allanodora/Documents/crimson content engine/crimson-live-producer/packages/asset_fetcher/assets/placeholder/generic-topic.svg",
                    "source_url": "",
                    "source_name": "Placeholder",
                    "license_label": "PLACEHOLDER",
                    "provider_used": "local_assets",
                    "data_source": "LIVE DATA",
                    "timestamp": "2026-07-04T00:00:00+00:00",
                    "cached_at": "2026-07-04T00:00:00+00:00",
                    "article_url": "",
                    "is_placeholder": True,
                },
                previous_overlay=previous_overlay,
            )
            assert blocked is not None
            self.assertEqual(blocked["overlay_payload"]["headline"], "Previous Good Overlay")
            self.assertTrue(blocked["strict_source_notice"]["previous_overlay_preserved"])

    def test_strict_mode_blocks_snapshot_source(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            director = FastVisualDirector()
            director.data_resolver.cache._store.clear()
            director.data_resolver.providers._providers["live_football"] = FakeNoSourceLiveProvider()
            director.data_resolver.providers._providers["local_football"] = FakeSnapshotMatchProvider()
            result = director.process("we are watching Brazil vs Japan")["result"]
            self.assertTrue(result["strict_source_notice"]["blocked"])
            self.assertIn("No reliable source-backed update found.", result["status_message"])

    def test_strict_mode_blocks_rss_without_url(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            director = FastVisualDirector()
            director.data_resolver.cache._store.clear()
            director.data_resolver.providers._providers["rss_articles"] = FakeRssNoUrlProvider()
            director.process("start topic AI browser antitrust fight")
            result = director.process("show latest")["result"]
            self.assertTrue(result["strict_source_notice"]["blocked"])
            self.assertIn("missing source URLs", result["strict_source_notice"]["reason"])

    def test_strict_mode_allows_rss_with_url(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            director = FastVisualDirector()
            director.data_resolver.cache._store.clear()
            director.data_resolver.providers._providers["rss_articles"] = FakeRssWithUrlProvider()
            director.process("start topic AI browser antitrust fight")
            result = director.process("show latest")["result"]
            self.assertNotIn("strict_source_notice", result)
            self.assertEqual(result["overlay_payload"]["data_source"]["label"], "RSS")

    def test_show_people_strict_mode_allows_source_backed_people_with_timestamp(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            director = FastVisualDirector()
            director.data_resolver.cache._store.clear()
            director.data_resolver.providers._providers["rss_articles"] = FakeRssWithUrlProvider()
            director.process("start topic AI browser antitrust fight")
            result = director.process("show people involved")["result"]
            self.assertNotIn("strict_source_notice", result)
            self.assertEqual(result["overlay_payload"]["data_source"]["label"], "RSS")
            self.assertEqual(result["overlay_payload"]["current_card"]["provider_used"], "rss_fetcher")
            self.assertTrue(result["overlay_payload"]["current_card"]["last_updated"])
            self.assertTrue(result["overlay_payload"]["current_card"]["source_urls"])

    def test_show_people_strict_mode_blocks_people_without_source_metadata(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            director = FastVisualDirector()
            director.data_resolver.cache._store.clear()
            director.data_resolver.providers._providers["rss_articles"] = FakeRssNoUrlProvider()
            director.process("start topic AI browser antitrust fight")
            result = director.process("show people involved")["result"]
            self.assertTrue(result["strict_source_notice"]["blocked"])
            self.assertEqual(result["status_message"], "No reliable source-backed people found.")

    def test_generic_topic_resolver_returns_source_backed_articles_and_dedupes_urls(self) -> None:
        resolver = GenericTopicResolver(
            rss_provider=StubGenericRssProvider(),
            news_provider=StubGenericNewsProvider(),
            trends_provider=StubGenericTrendsProvider(),
        )
        result = resolver.resolve(
            {"title": "AI browser antitrust fight"},
            {"visual_category": "article", "subject": "AI browser antitrust fight"},
            [],
        )
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["article"]["url"].startswith("https://"))
        urls = [item["url"] for item in result["stories"]]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertTrue(all(item["url"].startswith("https://") for item in result["stories"]))
        self.assertTrue(all(point in {item["title"] for item in result["stories"]} for point in result["topic_key_points"]))

    def test_show_sources_keeps_actual_urls_for_generic_topics(self) -> None:
        director = FastVisualDirector()
        director.data_resolver.cache._store.clear()
        director.data_resolver.providers._providers["rss_articles"] = FakeRssWithUrlProvider()
        director.process("start topic AI browser antitrust fight")
        result = director.process("show sources")["result"]
        self.assertEqual(result["overlay_payload"]["data_source"]["label"], "RSS")
        self.assertEqual(result["overlay_payload"]["active_topic"]["sources"][0]["url"], "https://example.com/story")
        points = result["overlay_payload"]["fields"]["columns"][0]["points"]
        self.assertTrue(any("https://example.com/story" in point for point in points))

    def test_strict_mode_blocks_no_live_fixture_fake_score(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            director = FastVisualDirector()
            director.data_resolver.cache._store.clear()
            director.data_resolver.providers._providers["live_football"] = FakeNoSourceLiveProvider()
            director.data_resolver.providers._providers["local_football"] = FakeSnapshotMatchProvider()
            director.process("start Brazil Japan")
            result = director.process("show score")["result"]
            self.assertTrue(result["strict_source_notice"]["blocked"])
            self.assertIn("No reliable", result["status_message"])

    def test_demo_mode_allows_snapshot_when_strict_mode_disabled(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "false"}, clear=False):
            director = FastVisualDirector()
            director.data_resolver.cache._store.clear()
            director.data_resolver.providers._providers["live_football"] = FakeNoSourceLiveProvider()
            director.data_resolver.providers._providers["local_football"] = FakeSnapshotMatchProvider()
            result = director.process("we are watching Brazil vs Japan")["result"]
            self.assertNotIn("strict_source_notice", result)
            self.assertEqual(result["overlay_payload"]["data_source"]["label"], "SNAPSHOT")

    def test_unsupported_provider_does_not_silently_choose_thesportsdb(self) -> None:
        with patch.dict(os.environ, {"FOOTBALL_API_PROVIDER": "made_up_provider"}, clear=False):
            registry = ProviderRegistry()
            provider = registry.provider("live_football")
            status = registry.live_provider_status()
            self.assertEqual(status["configured_provider"], "made_up_provider")
            self.assertEqual(status["selected_provider_class"], "UnsupportedLiveProvider")
            resolved = provider.resolve(
                {"title": "show score"},
                {"visual_category": "stat", "subject": "Brazil vs Japan"},
                [{"name": "Brazil", "entity_type": "country"}, {"name": "Japan", "entity_type": "country"}],
            )
            self.assertEqual(resolved["status"], "unsupported")
            self.assertNotEqual(resolved["provider"], "the_sports_db_live")

    def test_memory_and_commands_restore_context(self) -> None:
        director = FastVisualDirector()
        first = director.process("Pull up Ronaldo")["result"]
        second = director.process("Show him")["result"]
        compare = director.process("Compare Portugal and Croatia")["result"]
        restored = director.process("Go back")["result"]

        self.assertEqual(first["visual_plan"]["template_name"], "player_card")
        self.assertEqual(second["visual_plan"]["template_name"], "player_card")
        self.assertEqual(second["overlay_payload"]["assets"]["title"], "Cristiano Ronaldo")
        self.assertEqual(compare["visual_plan"]["visual_category"], "comparison")
        self.assertEqual(restored["command"]["action"], "restore")
        self.assertEqual(restored["overlay_payload"]["headline"], second["overlay_payload"]["headline"])

    def test_cache_key_bypasses_contextual_commands(self) -> None:
        director = FastVisualDirector()
        director.process("Pull up Ronaldo")
        self.assertIsNone(director.cache_key("Show him"))
        self.assertIsNone(director.cache_key("Go back"))
        self.assertIsNone(director.cache_key("That article"))
        self.assertIsNone(director.cache_key("This player"))
        self.assertIsNotNone(director.cache_key("Show Portugal stats"))

    def test_natural_command_aliases_work(self) -> None:
        director = FastVisualDirector()
        director.process("Pull up Ronaldo")
        director.process("Compare Portugal and Croatia")

        self.assertEqual(director.process("show her")["result"]["overlay_payload"]["headline"], "Cristiano Ronaldo")
        self.assertEqual(director.process("compare")["result"]["visual_plan"]["visual_category"], "comparison")
        self.assertEqual(director.process("Show Portugal stats")["result"]["visual_plan"]["visual_category"], "stat")
        self.assertEqual(director.process("fullscreen")["result"]["command"]["action"], "restore")

    def test_live_match_goal_and_substitution_cards(self) -> None:
        director = FastVisualDirector()
        goal = director.process("Portugal goal against Croatia, 1-0 in the 67th minute")["result"]
        self.assertEqual(goal["visual_plan"]["template_name"], "goal_card")
        self.assertEqual(goal["overlay_payload"]["match_state"]["score"], "1-0")
        self.assertEqual(goal["overlay_payload"]["match_state"]["minute"], "67'")

        substitution = director.process("Portugal make a substitution, Ronaldo comes off for Bruno Fernandes in the 72nd minute")["result"]
        self.assertEqual(substitution["visual_plan"]["template_name"], "substitution_card")
        self.assertEqual(substitution["overlay_payload"]["match_state"]["minute"], "72'")
        self.assertTrue(substitution["overlay_payload"]["match_state"]["substitutions"])

    def test_live_match_scoreboard_and_history_restore(self) -> None:
        director = FastVisualDirector()
        goal = director.process("Portugal goal against Croatia, 1-0 in the 67th minute")["result"]
        scoreboard = director.process("Corner for Croatia in the 70th minute")["result"]
        restored = director.process("Go back")["result"]

        self.assertEqual(scoreboard["visual_plan"]["template_name"], "scoreboard_card")
        self.assertEqual(scoreboard["overlay_payload"]["match_state"]["score"], "1-0")
        self.assertEqual(scoreboard["overlay_payload"]["match_state"]["minute"], "70'")
        self.assertEqual(restored["overlay_payload"]["headline"], goal["overlay_payload"]["headline"])
        self.assertEqual(goal["overlay_payload"]["match_state"]["score"], "1-0")

    def test_producer_brain_pronoun_resolution_and_dashboard_metadata(self) -> None:
        director = FastVisualDirector()
        first = director.process("Pull up Ronaldo")["result"]
        second = director.process("Show him")["result"]

        self.assertEqual(second["overlay_payload"]["headline"], first["overlay_payload"]["headline"])
        self.assertEqual(second["producer_brain"]["decision"], "replace_visual")
        self.assertEqual(second["producer_brain"]["current_focus"], "Cristiano Ronaldo")
        self.assertIn("brain_state", second["producer_brain"])

    def test_producer_brain_visual_cooldown_keeps_current_visual(self) -> None:
        director = FastVisualDirector()
        first = director.process("Show Portugal stats")["result"]
        second = director.process("Portugal still look a bit flat")["result"]

        self.assertEqual(first["overlay_payload"]["visual_category"], "stat")
        self.assertEqual(second["producer_brain"]["decision"], "keep_current")
        self.assertEqual(second["overlay_payload"]["visual_category"], "stat")
        self.assertGreater(second["producer_brain"]["cooldown_timer_ms"], 0)

    def test_producer_brain_priority_override_on_goal(self) -> None:
        director = FastVisualDirector()
        director.process("Brazil are playing too relaxed")
        goal = director.process("Portugal goal against Croatia, 1-0 in the 67th minute")["result"]

        self.assertEqual(goal["producer_brain"]["decision"], "priority_override")
        self.assertEqual(goal["visual_plan"]["template_name"], "goal_card")

    def test_producer_brain_go_back_and_repeat_commentary(self) -> None:
        director = FastVisualDirector()
        first = director.process("Pull up Ronaldo")["result"]
        director.process("Show Portugal stats")["result"]
        director.process("Portugal still look a bit flat")["result"]
        restored = director.process("Go back")["result"]

        self.assertEqual(restored["producer_brain"]["decision"], "restore_previous")
        self.assertEqual(restored["overlay_payload"]["headline"], first["overlay_payload"]["headline"])

    def test_producer_brain_tracks_focus_in_memory_order(self) -> None:
        clock_values = iter([1.0, 2.0, 3.0])
        brain = ProducerBrain(lambda: next(clock_values))
        prepared = brain.prepare("Show him", {"current_player": "Cristiano Ronaldo", "current_comparison": []}, [])
        self.assertEqual(prepared["effective_text"], "Pull up Cristiano Ronaldo")

    def test_starting_sports_match_clears_generic_article_focus(self) -> None:
        director = FastVisualDirector()
        director.process("Show article about AI browser antitrust fight")
        result = director.process("Start match TSV Hartberg vs Ujpest")
        focus = result["result"]["producer_brain"]["current_focus"]
        self.assertNotIn("antitrust", focus.lower())

    def test_starting_generic_topic_clears_sports_state(self) -> None:
        director = FastVisualDirector()
        director.process("Start match Brazil vs Argentina")
        result = director.process("Start topic AI browser antitrust fight")
        memory_state = result["result"]["memory_state"]
        self.assertEqual(memory_state.get("current_team", ""), "")

    def test_sports_card_never_includes_rss_article_thumbnail(self) -> None:
        director = FastVisualDirector()
        director.process("Start match Brazil vs Argentina")
        result = director.process("Compare them")
        overlay = result["result"]["overlay_payload"]
        self.assertEqual(overlay.get("article_thumbnail", ""), "")

    def test_generic_card_never_includes_live_match_state(self) -> None:
        director = FastVisualDirector()
        director.process("Start match Brazil vs Argentina")
        result = director.process("Start topic AI browser antitrust fight")
        overlay = result["result"]["overlay_payload"]
        self.assertEqual(overlay.get("match_state", {}).get("home_team", ""), "")

    def test_split_live_sentences_filters_fillers(self) -> None:
        sentences = split_live_sentences("um Brazil are playing too relaxed. you know show him. uh.")
        self.assertEqual(sentences, ["Brazil are playing too relaxed", "show him"])

    def test_transcript_request_triggers_latest_card(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("start topic AI browser antitrust fight", session, control_state)
            result = handle_transcript("pull up the latest on this", session, control_state)
            self.assertTrue(result["detected_request"])
            self.assertEqual(result["command"]["action"], "show_latest")
            self.assertTrue(result["overlay_changed"])

    def test_transcript_show_sources_triggers_sources(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("start topic AI browser antitrust fight", session, control_state)
            result = handle_transcript("show sources", session, control_state)
            self.assertTrue(result["detected_request"])
            self.assertEqual(result["command"]["action"], "show_sources")

    def test_transcript_show_me_the_sources_triggers_sources(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("start topic AI browser antitrust fight", session, control_state)
            result = handle_transcript("show me the sources", session, control_state)
            self.assertTrue(result["detected_request"])
            self.assertEqual(result["command"]["action"], "show_sources")

    def test_transcript_show_lineup_triggers_lineup_command(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("we are watching Brazil vs Japan", session, control_state)
            result = handle_transcript("show lineup", session, control_state)
            self.assertTrue(result["detected_request"])
            self.assertEqual(result["command"]["action"], "show_lineup")

    def test_transcript_normal_commentary_does_not_change_overlay(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("start topic AI browser antitrust fight", session, control_state)
            before = store.load_current_overlay()
            result = handle_transcript("I don't know man this story feels weird", session, control_state)
            after = store.load_current_overlay()
            self.assertFalse(result["detected_request"])
            self.assertFalse(result["overlay_changed"])
            self.assertEqual(before, after)

    def test_non_final_transcript_does_not_update_overlay(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("start topic AI browser antitrust fight", session, control_state)
            before = store.load_current_overlay()
            result = handle_transcript("show latest", session, control_state, final=False)
            after = store.load_current_overlay()
            self.assertFalse(result["final"])
            self.assertFalse(result["detected_request"])
            self.assertFalse(result["overlay_changed"])
            self.assertFalse(result["blocked_by_source_gate"])
            self.assertEqual(before, after)

    def test_voice_ask_mode_off_prevents_transcript_overlay_change(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState(voice_ask_mode=False)
            handle_demo_text("start topic AI browser antitrust fight", session, control_state)
            before = store.load_current_overlay()
            result = handle_transcript("pull up the latest on this", session, control_state)
            after = store.load_current_overlay()
            self.assertTrue(result["detected_request"])
            self.assertEqual(result["action_taken"], "voice_ask_off")
            self.assertFalse(result["overlay_changed"])
            self.assertFalse(result["blocked_by_source_gate"])
            self.assertEqual(before, after)

    def test_transcript_score_uses_active_sports_topic(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("we are watching Brazil vs Japan", session, control_state)
            result = handle_transcript("what's the score", session, control_state)
            self.assertTrue(result["detected_request"])
            self.assertEqual(result["command"]["action"], "show_match")
            self.assertEqual(result["overlay_payload"]["active_topic"]["topic_type"], "sports_match")

    def test_transcript_sports_command_during_generic_topic_returns_notice(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("start topic Uganda election update", session, control_state)
            result = handle_transcript("what's the score", session, control_state)
            self.assertTrue(result["detected_request"])
            self.assertEqual(result["overlay_payload"]["headline"], "This isn't a sports topic.")

    def test_transcript_clear_and_go_back_work(self) -> None:
        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            control_state = ControlState()
            handle_demo_text("Pull up Ronaldo", session, control_state)
            handle_demo_text("Show Portugal stats", session, control_state)
            back = handle_transcript("go back", session, control_state)
            self.assertEqual(back["command"]["action"], "restore")
            cleared = handle_transcript("clear that", session, control_state)
            self.assertEqual(cleared["command"]["action"], "clear_overlay")

    def test_transcript_strict_source_block_keeps_previous_overlay(self) -> None:
        with patch.dict(os.environ, {"STRICT_SOURCE_MODE": "true"}, clear=False):
            with TemporaryDirectory() as temp_dir:
                store = TimelineStore(Path(temp_dir))
                session = LiveSession(store, processor=FastVisualDirector())
                control_state = ControlState()
                director = session.processor
                assert director is not None
                director.data_resolver.cache._store.clear()
                director.data_resolver.providers._providers["live_football"] = FakeLineupLiveProvider()
                handle_demo_text("we are watching Brazil vs Japan", session, control_state)
                before = store.load_current_overlay()

                director.data_resolver.cache._store.clear()
                director.data_resolver.providers._providers["live_football"] = FakeNoSourceLiveProvider()
                director.data_resolver.providers._providers["local_football"] = FakeSnapshotMatchProvider()
                result = handle_transcript("show score", session, control_state)
                after = store.load_current_overlay()

                self.assertTrue(result["detected_request"])
                self.assertTrue(result["blocked_by_source_gate"])
                self.assertFalse(result["overlay_changed"])
                self.assertEqual(after["headline"], before["headline"])
                self.assertEqual(result["status_message"], "No reliable source-backed update found.")

    def test_simulated_commentary_session_stays_stable(self) -> None:
        commentary = [
            "Portugal are knocking the ball around too slowly",
            "show them",
            "What did Ronaldo say?",
            "Croatia are dropping deeper now",
            "Show Portugal stats",
            "Portugal goal against Croatia, 1-0 in the 67th minute",
            "That should settle them down",
            "go back",
            "Compare Portugal and Croatia",
            "Corner for Croatia in the 70th minute",
            "show article",
            "Pull up article about Croatia",
            "Show lineup",
            "Portugal make a substitution, Ronaldo comes off for Bruno Fernandes in the 72nd minute",
        ]

        with TemporaryDirectory() as temp_dir:
            store = TimelineStore(Path(temp_dir))
            session = LiveSession(store, processor=FastVisualDirector())
            for line in commentary:
                result = session.process_text(line)
                self.assertTrue(result["overlay_payload"])
                self.assertIn("producer_brain", result)
            snapshot = session.performance_snapshot()
            self.assertGreaterEqual(len(store.list_entries()), len(commentary))
            self.assertIn("speech_to_planner_ms", snapshot["last_pipeline_phases_ms"])
            self.assertGreaterEqual(snapshot["cache"]["decision_misses"], 1)

    def test_live_topic_mode_starts_active_match_and_uses_context(self) -> None:
        director = FastVisualDirector()
        started = director.process("start Brazil Japan")["result"]
        self.assertEqual(started["overlay_payload"]["active_topic"]["topic_type"], "sports_match")
        self.assertEqual(started["overlay_payload"]["active_topic"]["sports"]["home_team"], "Brazil")
        self.assertEqual(started["overlay_payload"]["active_topic"]["sports"]["away_team"], "Japan")
        self.assertEqual(started["overlay_payload"]["active_topic"]["title"], "Brazil vs Japan")

        stats = director.process("show stats")["result"]
        self.assertEqual(stats["command"]["action"], "show_match_stats")
        self.assertEqual(stats["overlay_payload"]["active_topic"]["title"], "Brazil vs Japan")
        self.assertEqual(stats["visual_plan"]["template_name"], "stats_card")

    def test_live_topic_mode_keeps_source_truth_in_match_context(self) -> None:
        director = FastVisualDirector()
        director.process("start Portugal Croatia")
        score = director.process("show score")["result"]
        self.assertIn(score["overlay_payload"]["data_source"]["label"], {"SNAPSHOT", "LIVE DATA", "CACHE", "UNKNOWN"})
        self.assertTrue("fallback_chain" in score["overlay_payload"])
        self.assertEqual(score["overlay_payload"]["active_topic"]["topic_type"], "sports_match")

    def test_show_lineup_uses_live_provider_lineups_when_available(self) -> None:
        director = FastVisualDirector()
        original_live = director.data_resolver.providers._providers.get("live_football")
        director.data_resolver.cache._store.clear()
        director.data_resolver.providers._providers["live_football"] = FakeLineupLiveProvider()
        try:
            director.process("we are watching Brazil vs Japan")
            lineup = director.process("show lineup")["result"]
            self.assertEqual(lineup["command"]["action"], "show_lineup")
            self.assertEqual(lineup["overlay_payload"]["visual_category"], "lineup")
            self.assertEqual(lineup["overlay_payload"]["data_source"]["label"], "LIVE DATA")
            self.assertEqual(lineup["overlay_payload"]["provider_used"], "fake_lineup_provider")
            columns = lineup["overlay_payload"]["fields"]["columns"]
            self.assertEqual(columns[0]["title"], "Brazil")
            self.assertIn("Formation 4-3-3", columns[0]["points"][0])
            self.assertIn("Coach Dorival Junior", columns[0]["points"][1])
        finally:
            director.data_resolver.cache._store.clear()
            if original_live is None:
                director.data_resolver.providers._providers.pop("live_football", None)
            else:
                director.data_resolver.providers._providers["live_football"] = original_live

    def test_show_lineup_without_lineups_falls_back_to_useful_match_visual(self) -> None:
        director = FastVisualDirector()
        original_live = director.data_resolver.providers._providers.get("live_football")
        director.data_resolver.cache._store.clear()
        director.data_resolver.providers._providers["live_football"] = FakeNoLineupLiveProvider()
        try:
            director.process("we are watching Brazil vs Japan")
            lineup = director.process("show lineup")["result"]
            self.assertEqual(lineup["command"]["action"], "show_lineup")
            self.assertNotEqual(lineup["overlay_payload"]["visual_category"], "lineup")
            self.assertIn(lineup["overlay_payload"]["visual_category"], {"stat", "timeline", "comparison"})
            flattened = json.dumps(lineup["overlay_payload"]["fields"])
            self.assertNotIn("No reliable lineup data available", flattened)
            self.assertNotIn("Provider did not return live lineups", flattened)
        finally:
            director.data_resolver.cache._store.clear()
            if original_live is None:
                director.data_resolver.providers._providers.pop("live_football", None)
            else:
                director.data_resolver.providers._providers["live_football"] = original_live

    def test_obs_payload_does_not_expose_placeholder_image_paths(self) -> None:
        director = FastVisualDirector()
        director.process("start topic AI browser antitrust fight")
        result = director.process("show latest")["result"]
        overlay = result["overlay_payload"]
        visible_assets = [
            str(overlay.get("player_image", "") or ""),
            str(overlay.get("team_badge", "") or ""),
            str(overlay.get("flag", "") or ""),
            str(overlay.get("logo", "") or ""),
            str(overlay.get("article_thumbnail", "") or ""),
        ]
        self.assertTrue(all("/placeholder/" not in value for value in visible_assets))
        self.assertTrue(all("generic-" not in value for value in visible_assets))

    def test_generic_people_request_falls_back_to_source_card_when_people_unavailable(self) -> None:
        class FakeRssWithUrlNoPeopleProvider:
            def resolve(self, record: dict, visual_plan: dict, resolved_entities: list[dict]) -> dict:
                return {
                    "article": {
                        "headline": "AI browser fight latest",
                        "source": "FakeFeed",
                        "publish_time": "2026-07-04T00:00:00+00:00",
                        "thumbnail": "",
                        "summary": "Source has URL.",
                        "url": "https://example.com/story",
                    },
                    "quote": {},
                    "stories": [
                        {
                            "title": "AI browser fight latest",
                            "description": "Source has URL.",
                            "source": "FakeFeed",
                            "timestamp": "2026-07-04T00:00:00+00:00",
                            "url": "https://example.com/story",
                        }
                    ],
                    "topic_key_points": ["AI browser fight latest"],
                    "topic_people": [],
                    "provider": "fake_rss_with_url_no_people",
                    "status": "ok",
                    "source_kind": "rss",
                }

        director = FastVisualDirector()
        director.data_resolver.cache._store.clear()
        director.data_resolver.providers._providers["rss_articles"] = FakeRssWithUrlNoPeopleProvider()
        director.process("start topic AI browser antitrust fight")
        people = director.process("show people involved")["result"]
        self.assertIn(people["visual_plan"]["template_name"], {"timeline_card", "article_card", "topic_card"})
        self.assertNotEqual(people["overlay_payload"]["visual_category"], "comparison")

    def test_current_card_source_is_not_inherited_from_sports_topic(self) -> None:
        director = FastVisualDirector()
        started = director.process("we are watching Brazil vs Japan")["result"]
        self.assertEqual(started["overlay_payload"]["topic_data_source"]["label"], "SNAPSHOT")

        latest = director.process("show latest")["result"]
        self.assertEqual(latest["overlay_payload"]["active_topic"]["topic_type"], "sports_match")
        self.assertEqual(latest["overlay_payload"]["current_card"]["data_source"]["label"], "RSS")
        self.assertEqual(latest["overlay_payload"]["data_source"]["label"], "RSS")
        self.assertEqual(latest["overlay_payload"]["topic_data_source"]["label"], "SNAPSHOT")

        stats = director.process("show stats")["result"]
        self.assertIn(stats["overlay_payload"]["current_card"]["data_source"]["label"], {"SNAPSHOT", "LIVE DATA", "CACHE"})
        self.assertIn(stats["overlay_payload"]["data_source"]["label"], {"SNAPSHOT", "LIVE DATA", "CACHE"})

        sources = director.process("show sources")["result"]
        self.assertEqual(sources["overlay_payload"]["current_card"]["data_source"]["label"], "RSS")
        self.assertEqual(sources["overlay_payload"]["data_source"]["label"], "RSS")

    def test_live_topic_mode_refresh_and_end_topic(self) -> None:
        director = FastVisualDirector()
        director.process("start topic OpenAI board drama")
        refreshed = director.process("refresh topic")["result"]
        self.assertEqual(refreshed["command"]["action"], "refresh_topic")
        self.assertTrue(refreshed["overlay_payload"]["topic_last_updated"] or refreshed["overlay_payload"]["fallback_chain"])

        ended = director.process("end topic")["result"]
        self.assertEqual(ended["overlay_payload"]["active_topic"], {})
        self.assertEqual(ended["command"]["action"], "end_topic")
        self.assertEqual(ended["status_message"], "Active topic cleared.")

    def test_live_topic_mode_supports_generic_topic_commands(self) -> None:
        director = FastVisualDirector()
        started = director.process("start topic AI browser antitrust fight")["result"]
        self.assertEqual(started["overlay_payload"]["active_topic"]["title"], "AI browser antitrust fight")

        latest = director.process("show latest")["result"]
        self.assertEqual(latest["command"]["action"], "show_latest")
        self.assertEqual(latest["visual_plan"]["template_name"], "article_card")

        sources = director.process("show sources")["result"]
        self.assertEqual(sources["visual_plan"]["template_name"], "timeline_card")

        people = director.process("show people involved")["result"]
        self.assertEqual(people["visual_plan"]["template_name"], "comparison_card")

    def test_generic_topic_has_no_sports_fields_and_keeps_source_truth(self) -> None:
        director = FastVisualDirector()
        started = director.process("today we are talking about AI browser antitrust fight")["result"]
        overlay = started["overlay_payload"]
        self.assertEqual(overlay["active_topic"]["topic_type"], "generic")
        self.assertIsNone(overlay["active_topic"]["sports"])
        self.assertNotIn("score", overlay)
        self.assertNotIn("match_status", overlay)

        latest = director.process("show latest")["result"]
        self.assertIn(latest["overlay_payload"]["data_source"]["label"], {"RSS", "CACHE", "UNKNOWN"})
        self.assertNotIn("score", latest["overlay_payload"])

    def test_no_active_topic_returns_start_topic_first_card(self) -> None:
        director = FastVisualDirector()
        result = director.process("show latest")["result"]
        self.assertEqual(result["command"]["action"], "show_latest")
        self.assertEqual(result["status_message"], "Start a topic first.")
        self.assertEqual(result["overlay_payload"]["headline"], "Start a topic first.")
        self.assertEqual(result["overlay_payload"]["active_topic"], {})
        self.assertEqual(result["overlay_payload"]["data_source"]["label"], "LOCAL")

    def test_no_active_topic_compare_them_uses_shared_notice_path(self) -> None:
        director = FastVisualDirector()
        result = director.process("compare them")["result"]
        self.assertEqual(result["status_message"], "Start a topic first.")
        self.assertEqual(result["overlay_payload"]["visual_category"], "notice")
        self.assertEqual(result["overlay_payload"]["data_source"]["label"], "LOCAL")

    def test_end_match_uses_clean_action_label(self) -> None:
        director = FastVisualDirector()
        director.process("we are watching Brazil vs Japan")
        ended = director.process("end match")["result"]
        self.assertEqual(ended["command"]["action"], "end_match")
        self.assertEqual(ended["overlay_payload"]["active_topic"], {})

    def test_sports_command_during_generic_topic_returns_notice(self) -> None:
        director = FastVisualDirector()
        director.process("today we are talking about Uganda election update")
        result = director.process("show score")["result"]
        self.assertEqual(result["status_message"], "This isn't a sports topic. Try 'show sources' or 'show latest'.")
        self.assertEqual(result["overlay_payload"]["visual_category"], "notice")
        self.assertEqual(result["overlay_payload"]["data_source"]["label"], "LOCAL")

    def test_natural_aliases_work_for_topic_and_match_mode(self) -> None:
        director = FastVisualDirector()
        topic = director.process("we are covering AI browser antitrust fight")["result"]
        self.assertEqual(topic["command"]["action"], "start_topic")
        self.assertEqual(topic["overlay_payload"]["active_topic"]["title"], "AI browser antitrust fight")

        latest = director.process("give me latest")["result"]
        self.assertEqual(latest["command"]["action"], "show_latest")

        sources = director.process("where is this from")["result"]
        self.assertEqual(sources["command"]["action"], "show_sources")

        people = director.process("who is involved")["result"]
        self.assertEqual(people["command"]["action"], "show_people")

        match = director.process("we are watching Brazil vs Japan")["result"]
        self.assertEqual(match["command"]["action"], "start_match")

        score = director.process("score")["result"]
        self.assertEqual(score["command"]["action"], "show_match")

    def test_generic_topic_changes_without_prior_snapshot_is_honest(self) -> None:
        director = FastVisualDirector()
        director.process("start topic AI browser antitrust fight")
        result = director.process("what changed")["result"]
        columns = result["overlay_payload"]["fields"]["columns"]
        points = columns[0]["points"]
        self.assertIn("No prior snapshot to compare yet.", points)

    def test_dashboard_payload_keeps_active_topic_metadata(self) -> None:
        director = FastVisualDirector()
        result = director.process("start topic AI browser antitrust fight")["result"]
        overlay = result["overlay_payload"]
        self.assertIn("active_topic", overlay)
        self.assertIn("topic_type", overlay)
        self.assertIn("topic_data_source", overlay)
        self.assertIn("fallback_chain", overlay)

    def test_generic_topic_state_shape_matches_mvp_contract(self) -> None:
        director = FastVisualDirector()
        result = director.process("start topic Uganda election update")["result"]
        active = result["overlay_payload"]["active_topic"]
        self.assertEqual(active["topic_type"], "generic")
        self.assertIn("title", active)
        self.assertIn("entities", active)
        self.assertIn("started_at", active)
        self.assertIn("last_updated", active)
        self.assertIsNone(active["sports"])

    def test_sports_topic_has_nested_sports_shape(self) -> None:
        director = FastVisualDirector()
        result = director.process("we are watching Brazil vs Japan")["result"]
        sports = result["overlay_payload"]["active_topic"]["sports"]
        self.assertEqual(result["overlay_payload"]["active_topic"]["topic_type"], "sports_match")
        self.assertEqual(set(sports.keys()), {"home_team", "away_team", "score", "clock_or_status", "competition", "match_id", "kickoff"})

    def test_sports_command_during_generic_topic_returns_notice(self) -> None:
        director = FastVisualDirector()
        director.process("start topic Uganda election update")
        result = director.process("show score")["result"]
        self.assertEqual(result["overlay_payload"]["visual_category"], "notice")
        self.assertEqual(result["status_message"], "This isn't a sports topic. Try 'show sources' or 'show latest'.")
        self.assertEqual(result["overlay_payload"]["data_source"]["label"], "LOCAL")

    def test_compare_them_with_single_entity_is_graceful(self) -> None:
        director = FastVisualDirector()
        director.process("start topic Uganda election update")
        result = director.process("compare them")["result"]
        self.assertEqual(result["command"]["action"], "show_topic_comparison")
        columns = result["overlay_payload"]["fields"]["columns"]
        self.assertIn("Comparison target unresolved", columns[1]["title"])

    def test_what_changed_without_prior_snapshot_is_honest(self) -> None:
        director = FastVisualDirector()
        director.process("start topic Uganda election update")
        result = director.process("what changed")["result"]
        points = result["overlay_payload"]["fields"]["columns"][0]["points"]
        self.assertIn("No prior snapshot to compare yet.", points[0])


if __name__ == "__main__":
    unittest.main()
