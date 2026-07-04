from __future__ import annotations

from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path
from typing import Iterable

from .config import ASSET_DIR
from .pipeline_utils import normalize_text


@dataclass(frozen=True)
class ResolvedAssetSet:
    player_image: str = ""
    team_badge: str = ""
    flag: str = ""
    logo: str = ""
    article_thumbnail: str = ""
    fallback_used: bool = False


def _key(value: str) -> str:
    cleaned = normalize_text(value).replace(" ", "-")
    return "".join(ch for ch in cleaned if ch.isalnum() or ch == "-").strip("-")


class AssetResolver:
    def __init__(self, asset_root: Path | None = None) -> None:
        self.asset_root = asset_root or ASSET_DIR
        self.asset_dirs = {
            "player_image": self.asset_root / "players",
            "team_badge": self.asset_root / "teams",
            "flag": self.asset_root / "flags",
            "logo": self.asset_root / "logos",
            "article_thumbnail": self.asset_root / "articles",
        }
        self._cache: dict[str, ResolvedAssetSet] = {}
        self._indexes = {kind: self._index_directory(path) for kind, path in self.asset_dirs.items()}

    def resolve(
        self,
        *,
        entity_name: str,
        entity_id: str = "",
        entity_type: str = "",
        aliases: Iterable[str] = (),
        country: str = "",
        club: str = "",
        competition: str = "",
    ) -> ResolvedAssetSet:
        cache_key = "|".join(
            [
                entity_id.lower(),
                _key(entity_name),
                _key(country),
                _key(club),
                _key(competition),
            ]
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        alias_keys = self._candidate_keys(entity_name, entity_id, aliases, country, club, competition)
        player_image = self._best_match("player_image", alias_keys if entity_type in {"player", "manager"} else [])
        team_badge = self._best_match("team_badge", alias_keys)
        flag = self._best_match("flag", [country, entity_name, *aliases])
        logo = self._best_match("logo", [club, competition, entity_name, *aliases])
        article_thumbnail = self._best_match("article_thumbnail", alias_keys)

        if entity_type in {"country", "competition"} and not team_badge:
            team_badge = self._best_match("team_badge", [entity_name, country, *aliases])
        if entity_type in {"country", "competition"} and not logo:
            logo = team_badge
        if entity_type in {"club"} and not logo:
            logo = team_badge
        if entity_type in {"player", "manager"} and not flag:
            flag = self._best_match("flag", [country])

        resolved = ResolvedAssetSet(
            player_image=player_image,
            team_badge=team_badge,
            flag=flag,
            logo=logo,
            article_thumbnail=article_thumbnail,
            fallback_used=not any([player_image, team_badge, flag, logo, article_thumbnail]),
        )
        self._cache[cache_key] = resolved
        return resolved

    def _candidate_keys(
        self,
        entity_name: str,
        entity_id: str,
        aliases: Iterable[str],
        country: str,
        club: str,
        competition: str,
    ) -> list[str]:
        values = [entity_name, country, club, competition, *aliases]
        if entity_id and ":" in entity_id:
            values.append(entity_id.split(":", 1)[1])
        deduped: list[str] = []
        seen: set[str] = set()
        for value in values:
            normalized = _key(value)
            if normalized and normalized not in seen:
                seen.add(normalized)
                deduped.append(normalized)
        return deduped

    def _index_directory(self, directory: Path) -> dict[str, Path]:
        if not directory.exists():
            return {}
        index: dict[str, Path] = {}
        for path in directory.iterdir():
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".svg"}:
                index[_key(path.stem)] = path
        return index

    def _best_match(self, kind: str, values: Iterable[str]) -> str:
        index = self._indexes.get(kind, {})
        if not index:
            return ""
        candidates = [_key(value) for value in values if _key(value)]
        for candidate in candidates:
            match = index.get(candidate)
            if match is not None:
                return str(match)
        universe = list(index.keys())
        for candidate in candidates:
            matches = get_close_matches(candidate, universe, n=1, cutoff=0.82)
            if matches:
                return str(index[matches[0]])
        return ""
