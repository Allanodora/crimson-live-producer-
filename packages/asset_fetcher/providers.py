from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import EntityRecord


PACKAGE_ROOT = Path(__file__).resolve().parent
ASSET_DIR = PACKAGE_ROOT / "assets"

PLAYER_ROWS: list[dict[str, Any]] = [
    {
        "entity_id": "player:cristiano-ronaldo",
        "name": "Cristiano Ronaldo",
        "entity_type": "player",
        "country": "Portugal",
        "club": "Al Nassr",
        "aliases": ["Ronaldo", "Cristiano", "CR7"],
        "metadata": {"caption": "Portugal captain and global goal-scoring reference.", "quote": "No verified local quote loaded yet."},
    },
    {
        "entity_id": "player:lionel-messi",
        "name": "Lionel Messi",
        "entity_type": "player",
        "country": "Argentina",
        "club": "Inter Miami",
        "aliases": ["Messi", "Leo Messi", "Lionel Andres Messi"],
        "metadata": {"caption": "Argentina captain and generational playmaker.", "quote": "No verified local quote loaded yet."},
    },
    {
        "entity_id": "player:bruno-fernandes",
        "name": "Bruno Fernandes",
        "entity_type": "player",
        "country": "Portugal",
        "club": "Manchester United",
        "aliases": ["Bruno", "Fernandes"],
        "metadata": {"caption": "Portugal playmaker and Manchester United creator."},
    },
    {
        "entity_id": "manager:roberto-martinez",
        "name": "Roberto Martinez",
        "entity_type": "manager",
        "country": "Portugal",
        "aliases": ["Martinez", "Roberto Martinez"],
        "metadata": {"caption": "Portugal manager and tactical decision maker."},
    },
]

CLUB_ROWS: list[dict[str, Any]] = [
    {
        "entity_id": "club:manchester-united",
        "name": "Manchester United",
        "entity_type": "club",
        "country": "England",
        "aliases": ["Man United", "United", "Manchester Utd"],
        "metadata": {"caption": "Premier League club with a global audience."},
    },
    {
        "entity_id": "club:psg",
        "name": "Paris Saint-Germain",
        "entity_type": "club",
        "country": "France",
        "aliases": ["PSG", "Paris"],
        "metadata": {"caption": "French giant and transfer-market magnet."},
    },
]

COUNTRY_ROWS: list[dict[str, Any]] = [
    {
        "entity_id": "country:portugal",
        "name": "Portugal",
        "entity_type": "country",
        "aliases": ["Portuguese", "Selecao"],
        "metadata": {"caption": "Portugal national team context and flag package.", "ranking": "UEFA contender"},
    },
    {
        "entity_id": "country:croatia",
        "name": "Croatia",
        "entity_type": "country",
        "aliases": ["Croatian"],
        "metadata": {"caption": "Croatia national team context and recent tournament pedigree.", "source": "UEFA Match Centre"},
    },
    {
        "entity_id": "country:brazil",
        "name": "Brazil",
        "entity_type": "country",
        "aliases": ["Brazilian", "Selecao Brasileira"],
        "metadata": {"caption": "Brazil national team conversation starter.", "form": "Elite"},
    },
    {
        "entity_id": "country:france",
        "name": "France",
        "entity_type": "country",
        "aliases": ["French", "Les Bleus"],
        "metadata": {"caption": "France national team context with tournament-winning pedigree.", "ranking": "Top tier"},
    },
    {
        "entity_id": "country:england",
        "name": "England",
        "entity_type": "country",
        "aliases": ["English", "Three Lions"],
        "metadata": {"caption": "England national team context and major-tournament pressure.", "ranking": "UEFA contender"},
    },
]

COMPETITION_ROWS: list[dict[str, Any]] = [
    {
        "entity_id": "competition:euro-2024",
        "name": "UEFA Euro",
        "entity_type": "competition",
        "country": "Europe",
        "aliases": ["Euros", "Euro", "European Championship"],
        "metadata": {"caption": "European international tournament context.", "source": "UEFA"},
    },
    {
        "entity_id": "competition:world-cup",
        "name": "FIFA World Cup",
        "entity_type": "competition",
        "aliases": ["World Cup"],
        "metadata": {"caption": "Global football tournament reference.", "source": "FIFA"},
    },
]

ALIAS_MAP: dict[str, list[str]] = {
    "player:cristiano-ronaldo": ["cr7", "ronaldo", "cristiano"],
    "player:lionel-messi": ["messi", "leo messi", "lionel messi"],
    "player:bruno-fernandes": ["bruno", "fernandes"],
    "manager:roberto-martinez": ["martinez", "roberto martinez"],
    "club:manchester-united": ["man united", "manchester utd", "united"],
    "club:psg": ["psg", "paris", "paris saint-germain"],
    "country:portugal": ["portugal", "portuguese"],
    "country:croatia": ["croatia", "croatian"],
    "country:brazil": ["brazil", "brazilian"],
    "country:france": ["france", "french", "les bleus"],
    "country:england": ["england", "english", "three lions"],
    "competition:euro-2024": ["euro", "euros", "uefa euro"],
    "competition:world-cup": ["world cup", "fifa world cup"],
}


def load_entity_records() -> list[EntityRecord]:
    rows = [*PLAYER_ROWS, *CLUB_ROWS, *COUNTRY_ROWS, *COMPETITION_ROWS]
    return [
        EntityRecord(
            entity_id=row["entity_id"],
            name=row["name"],
            entity_type=row["entity_type"],
            country=row.get("country", ""),
            competition=row.get("competition", ""),
            club=row.get("club", ""),
            aliases=tuple(row.get("aliases", [])),
            metadata=row.get("metadata", {}),
        )
        for row in rows
    ]


def load_alias_map() -> dict[str, list[str]]:
    return {key.lower(): value[:] for key, value in ALIAS_MAP.items()}


def asset_path(*parts: str) -> str:
    return str(ASSET_DIR.joinpath(*parts))
