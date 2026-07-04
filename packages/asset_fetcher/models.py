from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EntityRecord:
    entity_id: str
    name: str
    entity_type: str
    country: str = ""
    competition: str = ""
    club: str = ""
    aliases: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ResolvedEntity:
    entity_id: str
    name: str
    entity_type: str
    match: str
    confidence: float
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AssetBundle:
    entity_id: str
    title: str
    subtitle: str
    caption: str
    asset_type: str
    image: str = ""
    logo: str = ""
    flag: str = ""
    badge: str = ""
    thumbnail: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
