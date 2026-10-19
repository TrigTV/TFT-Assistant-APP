"""One parsed Riot match -> rows for every match table. No database knowledge.

Rows are dicts keyed by the column names in schema.py. Only known fields are
read; anything else Riot sends stays in the raw JSON. Riot's identifiers
(character_id, item and trait names) are kept exactly as given.
Run validator.validate_match first: this assumes a match that is not INVALID.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from services.riot.archive import patch_from_version  # same rule the collector records

from .parser import ParsedMatch
from .schema import BOT_PUUID, SCHEMA_VERSION


@dataclass
class NormalizedMatch:
    match: dict
    participants: list[dict] = field(default_factory=list)
    units: list[dict] = field(default_factory=list)
    unit_items: list[dict] = field(default_factory=list)
    traits: list[dict] = field(default_factory=list)
    augments: list[dict] = field(default_factory=list)

    def rows(self) -> dict[str, list[dict]]:
        """Table name -> rows, parent tables first."""
        return {"matches": [self.match], "participants": self.participants, "units": self.units,
                "unit_items": self.unit_items, "traits": self.traits, "augments": self.augments}


def epoch_ms_to_utc(ms: int | None) -> datetime | None:
    """Riot epoch milliseconds -> naive UTC datetime (DuckDB TIMESTAMP)."""
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, timezone.utc).replace(tzinfo=None)


def normalize_match(match: ParsedMatch, *, source_file: str, ingested_at: datetime) -> NormalizedMatch:
    info, mid = match.info, match.match_id
    out = NormalizedMatch(match={
        "match_id": mid,
        "data_version": match.metadata.get("data_version"),
        "game_id": info.get("gameId"),
        "game_version": info.get("game_version"),
        "patch": patch_from_version(info.get("game_version")),  # None for "TFT Unreal Version ?.?.?.?"
        "queue_id": info.get("queue_id", info.get("queueId")),
        "tft_set_number": info.get("tft_set_number"),
        "tft_set_core_name": info.get("tft_set_core_name"),
        "tft_game_type": info.get("tft_game_type"),
        "map_id": info.get("mapId"),
        "end_of_game_result": info.get("endOfGameResult"),
        "game_creation": epoch_ms_to_utc(info.get("gameCreation")),
        "game_datetime": epoch_ms_to_utc(info["game_datetime"]),
        "game_length": info.get("game_length"),
        "participant_count": len(match.participants),
        "source_file": source_file,
        "raw_sha256": match.raw_sha256,
        "ingested_at": ingested_at,
        "schema_version": SCHEMA_VERSION,
    })

    for pi, p in enumerate(match.participants):
        key = {"match_id": mid, "participant_index": pi}
        companion = p.get("companion") or {}
        out.participants.append({
            **key,
            "puuid": p["puuid"],
            "is_bot": p["puuid"] == BOT_PUUID,
            "placement": p["placement"],
            "win": p.get("win"),
            "level": p.get("level"),
            "last_round": p.get("last_round"),
            "gold_left": p.get("gold_left"),
            "players_eliminated": p.get("players_eliminated"),
            "total_damage_to_players": p.get("total_damage_to_players"),
            "time_eliminated": p.get("time_eliminated"),
            "companion_id": companion.get("content_ID"),
            "companion_item_id": companion.get("item_ID"),
            "companion_skin_id": companion.get("skin_ID"),
        })
        for ui, u in enumerate(p.get("units") or []):
            items = u.get("itemNames") or []
            out.units.append({**key, "unit_index": ui, "character_id": u["character_id"],
                              "rarity": u.get("rarity"), "tier": u.get("tier"), "item_count": len(items)})
            out.unit_items += [{**key, "unit_index": ui, "item_slot": slot, "item_id": item}
                               for slot, item in enumerate(items, 1)]
        out.traits += [{**key, "trait_name": t["name"], "num_units": t.get("num_units"), "style": t.get("style"),
                        "tier_current": t.get("tier_current"), "tier_total": t.get("tier_total")}
                       for t in p.get("traits") or []]
        out.augments += [{**key, "augment_slot": slot, "augment_id": a}
                         for slot, a in enumerate(p.get("augments") or [], 1)]
    return out
