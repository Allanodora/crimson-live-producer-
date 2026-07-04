from __future__ import annotations

import os
import ssl
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote_plus, urlencode, urlparse
from urllib.request import Request, urlopen
import json
import re

import certifi

from packages.asset_fetcher.pipeline_utils import normalize_text, read_json
from packages.generic_sources import GenericTopicResolver

from .cache import TTLCache


DATA_ROOT = Path(__file__).resolve().parent / "data"
LOCAL_SNAPSHOT_PATH = DATA_ROOT / "football_snapshot.json"
API_FOOTBALL_DEFAULT_BASE_URL = "https://v3.football.api-sports.io"
API_FOOTBALL_TEAM_ALIASES = {
    "cape verde": "cape verde islands",
    "cabo verde": "cape verde islands",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _safe_int(value: Any) -> int | str:
    try:
        if value in {"", None}:
            return ""
        return int(str(value).strip())
    except (TypeError, ValueError):
        return ""


def _age_from_birthdate(value: str) -> int | str:
    if not value:
        return ""
    try:
        year, month, day = (int(part) for part in value.split("-", 2))
        today = datetime.now(timezone.utc).date()
        age = today.year - year - ((today.month, today.day) < (month, day))
        return age if age > 0 else ""
    except (TypeError, ValueError):
        return ""


class DataProvider(Protocol):
    def resolve(self, record: dict[str, Any], visual_plan: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        ...


def provider_env_config() -> dict[str, str]:
    configured = (os.getenv("FOOTBALL_API_PROVIDER", "thesportsdb") or "thesportsdb").strip().lower()
    return {
        "configured_provider": configured,
        "api_key": (os.getenv("FOOTBALL_API_KEY", "") or "").strip(),
        "base_url": (os.getenv("FOOTBALL_API_BASE_URL", "") or "").strip().rstrip("/"),
    }


class LocalFootballDataProvider:
    def __init__(self) -> None:
        self.snapshot = read_json(LOCAL_SNAPSHOT_PATH, {"players": {}, "teams": {}, "quotes": {}, "matches": {}})

    def resolve(self, record: dict[str, Any], visual_plan: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        player: dict[str, Any] = {}
        team: dict[str, Any] = {}
        quote: dict[str, Any] = {}
        match: dict[str, Any] = {}

        for entity in resolved_entities:
            entity_id = entity.get("entity_id", "")
            entity_type = entity.get("entity_type", "")
            if entity_type in {"player", "manager"} and not player:
                player = deepcopy(self.snapshot.get("players", {}).get(entity_id, {}))
                quote = deepcopy(self.snapshot.get("quotes", {}).get(entity_id, {})) or quote
            if entity_type in {"club", "country", "competition"} and not team:
                team = deepcopy(self.snapshot.get("teams", {}).get(entity_id, {}))
                if not quote:
                    quote = deepcopy(self.snapshot.get("quotes", {}).get(entity_id, {}))

        subject = visual_plan.get("subject", "")
        match_key = normalize_text(subject).replace(" vs ", "|")
        match = deepcopy(self.snapshot.get("matches", {}).get(match_key, {}))
        if not match and len(resolved_entities) >= 2:
            alt = "|".join(sorted(normalize_text(entity.get("name", "")) for entity in resolved_entities[:2]))
            match = deepcopy(self.snapshot.get("matches", {}).get(alt, {}))

        return {
            "player": player,
            "team": team,
            "quote": quote,
            "match": match,
            "article": {},
            "provider": "local_football_snapshot",
            "status": "ok" if any([player, team, quote, match]) else "miss",
            "source_kind": "snapshot",
        }


class TheSportsDbLiveProvider:
    def __init__(self) -> None:
        config = provider_env_config()
        self.api_key = config["api_key"]
        self.provider_name = config["configured_provider"]
        self.base_url = config["base_url"]
        self.cache = TTLCache(ttl_seconds=60.0)
        self.last_error = ""

    def resolve(self, record: dict[str, Any], visual_plan: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        if self.provider_name not in {"thesportsdb", ""}:
            return self._empty("unsupported")
        if not self.api_key:
            return self._empty("unavailable")
        if not self._api_root:
            return self._empty("unavailable")

        player: dict[str, Any] = {}
        team: dict[str, Any] = {}
        match: dict[str, Any] = {}
        try:
            entity_names = [entity.get("name", "") for entity in resolved_entities if entity.get("name")]
            entity_types = {entity.get("entity_type", "") for entity in resolved_entities}
            if len(entity_names) >= 2 and entity_types.intersection({"club", "country"}):
                match = self.get_live_match(entity_names[0], entity_names[1])
            for entity in resolved_entities:
                entity_type = entity.get("entity_type", "")
                name = entity.get("name", "")
                if entity_type in {"player", "manager"} and not player:
                    player = self.get_player(name)
                if entity_type in {"club", "country", "competition"} and not team:
                    team = self.get_team(name)
            subject = visual_plan.get("subject", "")
            if not player and visual_plan.get("visual_category") in {"quote", "topic_card", "stat"}:
                player = self.get_player(subject)
            if not team and visual_plan.get("visual_category") in {"stat", "standings", "topic_card"}:
                team = self.get_team(subject)
        except Exception as exc:
            self.last_error = str(exc)
            return {**self._empty("error"), "error": str(exc)}

        return {
            "player": player,
            "team": team,
            "quote": {},
            "match": match,
            "article": {},
            "provider": "the_sports_db_live",
            "status": "ok" if any([player, team, match]) else "miss",
            "source_kind": "live",
        }

    @property
    def _api_root(self) -> str:
        if self.base_url:
            return self.base_url
        if not self.api_key:
            return ""
        return f"https://www.thesportsdb.com/api/v1/json/{self.api_key}"

    def _empty(self, status: str) -> dict[str, Any]:
        return {
            "player": {},
            "team": {},
            "quote": {},
            "match": {},
            "article": {},
            "provider": "the_sports_db_live",
            "status": status,
            "source_kind": "live",
        }

    def debug_status(self) -> dict[str, Any]:
        return {
            "configured_provider": self.provider_name,
            "selected_provider_class": self.__class__.__name__,
            "api_key_present": bool(self.api_key),
            "base_url": self._api_root or self.base_url,
            "last_error": self.last_error,
        }

    def _get_json(self, endpoint: str) -> dict[str, Any]:
        cache_key = endpoint
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        request = Request(f"{self._api_root}/{endpoint}", headers={"User-Agent": "CrimsonLiveProducer/0.1"})
        try:
            with urlopen(request, timeout=3.0) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
            payload = {}
        self.cache.set(cache_key, payload)
        return payload

    def get_player(self, player_name: str, team_name: str = "") -> dict[str, Any]:
        if not player_name:
            return {}
        payload = self._get_json(f"searchplayers.php?p={quote_plus(player_name)}")
        players = payload.get("player") or []
        if team_name:
            team_key = normalize_text(team_name)
            players = [item for item in players if team_key in normalize_text(item.get("strTeam", ""))]
        if not players:
            return {}
        selected = players[0]
        return {
            "name": selected.get("strPlayer", player_name),
            "age": _age_from_birthdate(selected.get("dateBorn", "")),
            "club": selected.get("strTeam", ""),
            "country": selected.get("strNationality", ""),
            "position": selected.get("strPosition", ""),
            "goals": _safe_int(selected.get("intGoals", "")),
            "assists": "",
            "appearances": _safe_int(selected.get("intLoved", "")),
            "source": "TheSportsDB",
            "updated_at": _now_iso(),
        }

    def get_team(self, team_name: str) -> dict[str, Any]:
        if not team_name:
            return {}
        payload = self._get_json(f"searchteams.php?t={quote_plus(team_name)}")
        teams = payload.get("teams") or []
        if not teams:
            return {}
        selected = teams[0]
        team_id = selected.get("idTeam", "")
        last_result = ""
        next_fixture = ""
        if team_id:
            last_payload = self._get_json(f"eventslast.php?id={quote_plus(team_id)}")
            next_payload = self._get_json(f"eventsnext.php?id={quote_plus(team_id)}")
            last_events = last_payload.get("results") or []
            next_events = next_payload.get("events") or []
            if last_events:
                last = last_events[0]
                last_result = f"{last.get('strHomeTeam', '')} {last.get('intHomeScore', '')}-{last.get('intAwayScore', '')} {last.get('strAwayTeam', '')}".strip()
            if next_events:
                upcoming = next_events[0]
                next_fixture = f"{upcoming.get('strHomeTeam', '')} vs {upcoming.get('strAwayTeam', '')}".strip()
        return {
            "name": selected.get("strTeam", team_name),
            "league": selected.get("strLeague", ""),
            "recent_form": "",
            "next_fixture": next_fixture,
            "last_result": last_result,
            "standings_position": "",
            "source": "TheSportsDB",
            "updated_at": _now_iso(),
        }

    def get_live_match(self, team_a: str, team_b: str) -> dict[str, Any]:
        payload = self._get_json("eventslive.php?s=Soccer")
        events = payload.get("event") or payload.get("events") or []
        key_a = normalize_text(team_a)
        key_b = normalize_text(team_b)
        for event in events:
            home = normalize_text(event.get("strHomeTeam", ""))
            away = normalize_text(event.get("strAwayTeam", ""))
            if key_a in {home, away} and key_b in {home, away}:
                score = f"{event.get('strHomeTeam', '')} {event.get('intHomeScore', '')}-{event.get('intAwayScore', '')} {event.get('strAwayTeam', '')}".strip()
                return {
                    "score": score,
                    "minute": str(event.get("strProgress", "") or "").strip(),
                    "possession": "",
                    "shots": "",
                    "xg": "",
                    "cards": "",
                    "corners": "",
                    "source": "TheSportsDB",
                    "updated_at": _now_iso(),
                }
        return {}


class ApiFootballLiveProvider:
    def __init__(self) -> None:
        config = provider_env_config()
        self.api_key = config["api_key"]
        self.provider_name = config["configured_provider"]
        self.base_url = config["base_url"] or API_FOOTBALL_DEFAULT_BASE_URL
        self.cache = TTLCache(ttl_seconds=45.0)
        self.last_error = ""
        self.ssl_context = ssl.create_default_context(cafile=certifi.where())

    def resolve(self, record: dict[str, Any], visual_plan: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        if self.provider_name != "api_football":
            return self._empty("unsupported")
        if not self.api_key:
            self.last_error = "FOOTBALL_API_KEY is missing"
            return self._empty("unavailable")

        try:
            fixture = self._resolve_fixture(record, visual_plan, resolved_entities)
            if not fixture:
                self.last_error = ""
                return self._empty("no_live_fixture")

            fixture_id = fixture.get("fixture", {}).get("id")
            stats_payload = self._get_json("/fixtures/statistics", {"fixture": fixture_id}) if fixture_id else {}
            events_payload = self._get_json("/fixtures/events", {"fixture": fixture_id}) if fixture_id else {}
            lineups_payload = self._get_json("/fixtures/lineups", {"fixture": fixture_id}) if fixture_id else {}

            match = self._normalize_match(fixture, stats_payload, events_payload, lineups_payload)
            team = self._normalize_team(fixture, stats_payload)
            return {
                "player": {},
                "team": team,
                "quote": {},
                "match": match,
                "article": {},
                "provider": "api_football",
                "status": "ok",
                "source_kind": "live",
            }
        except Exception as exc:
            self.last_error = str(exc)
            return {**self._empty("error"), "error": str(exc)}

    def debug_status(self) -> dict[str, Any]:
        return {
            "configured_provider": self.provider_name,
            "selected_provider_class": self.__class__.__name__,
            "api_key_present": bool(self.api_key),
            "base_url": self.base_url,
            "last_error": self.last_error,
        }

    def get_live_match(self, home: str, away: str) -> dict[str, Any]:
        if self.provider_name != "api_football":
            return {"ok": False, "status": "unsupported", **self.debug_status()}
        if not self.api_key:
            return {"ok": False, "status": "unavailable", **self.debug_status()}
        try:
            fixture = self._find_fixture(home, away)
            if not fixture:
                return {
                    "ok": True,
                    "status": "no_live_fixture",
                    "message": "provider ok, no live fixture found",
                    "provider": "api_football",
                    **self.debug_status(),
                }
            fixture_id = fixture.get("fixture", {}).get("id")
            stats_payload = self._get_json("/fixtures/statistics", {"fixture": fixture_id}) if fixture_id else {}
            events_payload = self._get_json("/fixtures/events", {"fixture": fixture_id}) if fixture_id else {}
            lineups_payload = self._get_json("/fixtures/lineups", {"fixture": fixture_id}) if fixture_id else {}
            return {
                "ok": True,
                "status": "ok",
                "provider": "api_football",
                "fixture": fixture,
                "match": self._normalize_match(fixture, stats_payload, events_payload, lineups_payload),
                "team": self._normalize_team(fixture, stats_payload),
                **self.debug_status(),
            }
        except Exception as exc:
            self.last_error = str(exc)
            return {"ok": False, "status": "error", "provider": "api_football", "error": str(exc), **self.debug_status()}

    def _empty(self, status: str) -> dict[str, Any]:
        return {
            "player": {},
            "team": {},
            "quote": {},
            "match": {},
            "article": {},
            "provider": "api_football",
            "status": status,
            "source_kind": "live",
        }

    def _get_json(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        query = urlencode({key: value for key, value in params.items() if value not in {"", None}})
        cache_key = f"{endpoint}?{query}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        url = f"{self.base_url}{endpoint}"
        if query:
            url = f"{url}?{query}"
        request = Request(
            url,
            headers={
                "User-Agent": "CrimsonLiveProducer/0.1",
                "x-apisports-key": self.api_key,
            },
        )
        with urlopen(request, timeout=4.0, context=self.ssl_context) as response:
            payload = json.loads(response.read().decode("utf-8"))
        self.cache.set(cache_key, payload)
        return payload

    def _resolve_fixture(self, record: dict[str, Any], visual_plan: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        names = [entity.get("name", "") for entity in resolved_entities if entity.get("name")]
        entity_types = {entity.get("entity_type", "") for entity in resolved_entities}
        if len(names) >= 2 and entity_types.intersection({"club", "country"}):
            fixture = self._find_fixture(names[0], names[1])
            if fixture:
                return fixture
        for candidate in self._fixture_search_candidates(record, visual_plan):
            teams = self._extract_subject_teams(candidate)
            if len(teams) == 2:
                fixture = self._find_fixture(teams[0], teams[1])
                if fixture:
                    return fixture
        return {}

    def _fixture_search_candidates(self, record: dict[str, Any], visual_plan: dict[str, Any]) -> list[str]:
        candidates: list[str] = []
        for key in ("subject", "display_text"):
            value = str(visual_plan.get(key, "") or "").strip()
            if value:
                candidates.append(value)
        for key in ("title", "primary_subject"):
            value = str(record.get(key, "") or "").strip()
            if value:
                candidates.append(value)
        return candidates

    def _extract_subject_teams(self, subject: str) -> list[str]:
        normalized = self._strip_match_prefix(str(subject or ""))
        normalized = normalized.replace(" versus ", " vs ")
        if " vs " not in normalized.lower():
            return []
        parts = re.split(r"\bvs\b", normalized, flags=re.I)
        if len(parts) != 2:
            return []
        return [part.strip(" -") for part in parts if part.strip(" -")]

    def _strip_match_prefix(self, value: str) -> str:
        lowered = value.lower().strip()
        for prefix in ("start match ", "show score for ", "show lineup for ", "show key events for ", "show momentum for ", "refresh "):
            if lowered.startswith(prefix):
                return value[len(prefix):].strip()
        if lowered.endswith(" match stats") and lowered.startswith("show "):
            return value[5:-12].strip()
        if lowered.startswith("what changed in "):
            return value[16:].strip()
        return value.strip()

    def _canonical_team_name(self, value: str) -> str:
        normalized = normalize_text(value)
        return API_FOOTBALL_TEAM_ALIASES.get(normalized, normalized)

    def _find_fixture(self, home: str, away: str) -> dict[str, Any]:
        home_key = self._canonical_team_name(home)
        away_key = self._canonical_team_name(away)
        search_windows = [
            {"live": "all"},
            {"team": home},
            {"team": away},
            {"date": datetime.now(timezone.utc).date().isoformat()},
        ]
        for params in search_windows:
            payload = self._get_json("/fixtures", params)
            for fixture in payload.get("response", []) or []:
                teams = fixture.get("teams", {})
                home_name = self._canonical_team_name(teams.get("home", {}).get("name", ""))
                away_name = self._canonical_team_name(teams.get("away", {}).get("name", ""))
                if {home_key, away_key} == {home_name, away_name}:
                    return fixture
        return {}

    def _normalize_match(
        self,
        fixture: dict[str, Any],
        stats_payload: dict[str, Any],
        events_payload: dict[str, Any],
        lineups_payload: dict[str, Any],
    ) -> dict[str, Any]:
        teams = fixture.get("teams", {})
        fixture_info = fixture.get("fixture", {})
        league = fixture.get("league", {})
        status = fixture_info.get("status", {})
        home_team = teams.get("home", {}).get("name", "")
        away_team = teams.get("away", {}).get("name", "")
        goals = fixture.get("goals", {})
        score = f"{home_team} {goals.get('home', 0)}-{goals.get('away', 0)} {away_team}".strip()
        stats = self._merge_stats(stats_payload)
        cards = self._count_event_type(events_payload, {"Card"})
        corners = self._pick_stat(stats, "Corner Kicks")
        return {
            "match_id": str(fixture_info.get("id", "") or ""),
            "home_team": home_team,
            "away_team": away_team,
            "competition": league.get("name", ""),
            "kickoff": fixture_info.get("date", ""),
            "score": score,
            "minute": str(status.get("elapsed", "") or ""),
            "clock_or_status": str(status.get("elapsed", "") or status.get("short", "") or status.get("long", "") or ""),
            "status": str(status.get("short", "") or status.get("long", "") or ""),
            "possession": self._pick_stat(stats, "Ball Possession"),
            "shots": self._join_stat_values(stats, ["Total Shots"]),
            "shots_on_target": self._pick_stat(stats, "Shots on Goal"),
            "xg": self._pick_stat(stats, "Expected Goals"),
            "cards": str(cards) if cards else "",
            "corners": corners,
            "events": deepcopy(events_payload.get("response", []) or []),
            "lineups": deepcopy(lineups_payload.get("response", []) or []),
            "source": "API-Football",
            "updated_at": _now_iso(),
        }

    def _normalize_team(self, fixture: dict[str, Any], stats_payload: dict[str, Any]) -> dict[str, Any]:
        teams = fixture.get("teams", {})
        league = fixture.get("league", {})
        home_team = teams.get("home", {}).get("name", "")
        away_team = teams.get("away", {}).get("name", "")
        stats = self._merge_stats(stats_payload)
        return {
            "name": home_team or away_team,
            "league": league.get("name", ""),
            "recent_form": "",
            "next_fixture": f"{home_team} vs {away_team}".strip(" vs"),
            "last_result": "",
            "standings_position": "",
            "source": "API-Football",
            "updated_at": _now_iso(),
            "possession": self._pick_stat(stats, "Ball Possession"),
        }

    def _merge_stats(self, stats_payload: dict[str, Any]) -> dict[str, list[str]]:
        merged: dict[str, list[str]] = {}
        for team_stats in stats_payload.get("response", []) or []:
            for item in team_stats.get("statistics", []) or []:
                stat_type = str(item.get("type", "")).strip()
                stat_value = "" if item.get("value") is None else str(item.get("value"))
                if stat_type:
                    merged.setdefault(stat_type, []).append(stat_value)
        return merged

    def _pick_stat(self, stats: dict[str, list[str]], stat_name: str) -> str:
        values = [value for value in stats.get(stat_name, []) if value not in {"", "None"}]
        return " / ".join(values[:2])

    def _join_stat_values(self, stats: dict[str, list[str]], names: list[str]) -> str:
        parts = [self._pick_stat(stats, name) for name in names]
        parts = [part for part in parts if part]
        return " | ".join(parts)

    def _count_event_type(self, events_payload: dict[str, Any], names: set[str]) -> int:
        count = 0
        for event in events_payload.get("response", []) or []:
            detail = str(event.get("type", "") or "")
            if detail in names:
                count += 1
        return count


class UnsupportedLiveProvider:
    def __init__(self) -> None:
        config = provider_env_config()
        self.provider_name = config["configured_provider"]
        self.base_url = config["base_url"]
        self.last_error = f"Unsupported live provider: {self.provider_name}"

    def resolve(self, record: dict[str, Any], visual_plan: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "player": {},
            "team": {},
            "quote": {},
            "match": {},
            "article": {},
            "provider": self.provider_name or "unknown_live_provider",
            "status": "unsupported",
            "source_kind": "live",
            "error": self.last_error,
        }

    def debug_status(self) -> dict[str, Any]:
        return {
            "configured_provider": self.provider_name,
            "selected_provider_class": self.__class__.__name__,
            "api_key_present": bool((os.getenv("FOOTBALL_API_KEY", "") or "").strip()),
            "base_url": self.base_url,
            "last_error": self.last_error,
        }


class RssArticleProvider:
    def __init__(self) -> None:
        self.resolver = GenericTopicResolver()

    def resolve(self, record: dict[str, Any], visual_plan: dict[str, Any], resolved_entities: list[dict[str, Any]]) -> dict[str, Any]:
        result = self.resolver.resolve(record, visual_plan, resolved_entities)
        result["provider"] = "generic_topic_resolver"
        return result


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, DataProvider] = {}

    def provider(self, name: str) -> DataProvider:
        existing = self._providers.get(name)
        if existing is not None:
            return existing
        if name == "live_football":
            configured = provider_env_config()["configured_provider"]
            if configured == "api_football":
                instance = ApiFootballLiveProvider()
            elif configured in {"thesportsdb", ""}:
                instance = TheSportsDbLiveProvider()
            else:
                instance = UnsupportedLiveProvider()
        elif name == "local_football":
            instance = LocalFootballDataProvider()
        elif name == "rss_articles":
            instance = RssArticleProvider()
        else:
            raise KeyError(name)
        self._providers[name] = instance
        return instance

    def live_provider_status(self) -> dict[str, Any]:
        provider = self.provider("live_football")
        if hasattr(provider, "debug_status"):
            return provider.debug_status()  # type: ignore[no-any-return]
        return {
            "configured_provider": provider_env_config()["configured_provider"],
            "selected_provider_class": provider.__class__.__name__,
            "api_key_present": bool(provider_env_config()["api_key"]),
            "base_url": provider_env_config()["base_url"],
            "last_error": "",
        }
