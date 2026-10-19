"""Synthetic 8-player matches built from the Riot-shaped fixture."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from tests.riot.fakes import fixture_bytes

_BASE = json.loads(fixture_bytes("match_NA1_5000000003.json"))


def match_dict(match_id: str = "NA1_100", players: int = 8) -> dict:
    """A full lobby: participant i has placement i+1, i+1 units (each with up to 3 items),
    two traits (one inactive) and three augments."""
    data = copy.deepcopy(_BASE)
    data["metadata"]["match_id"] = match_id
    data["info"]["gameId"] = int(match_id.split("_")[1])
    template = data["info"]["participants"][0]
    participants = []
    for i in range(players):
        p = copy.deepcopy(template)
        p["puuid"] = f"puuid-{i}"
        p["placement"] = i + 1
        p["win"] = i < 4
        p["units"] = [{"character_id": f"TFT_Unit{u}", "itemNames": [f"TFT_Item{k}" for k in range(u % 4)],
                       "name": "", "rarity": u % 5, "tier": 1 + u % 3} for u in range(i + 1)]
        p["traits"] = [{"name": "TFT_TraitA", "num_units": 4, "style": 2, "tier_current": 2, "tier_total": 3},
                       {"name": "TFT_TraitB", "num_units": 1, "style": 0, "tier_current": 0, "tier_total": 2}]
        p["augments"] = [f"TFT_Augment{i}_{k}" for k in range(1, 4)]
        participants.append(p)
    data["info"]["participants"] = participants
    data["metadata"]["participants"] = [p["puuid"] for p in participants]
    return data


def match_bytes(match_id: str = "NA1_100", **kw) -> bytes:
    return json.dumps(match_dict(match_id, **kw)).encode()


def write_raw(raw_root: Path, match_id: str, body: bytes | None = None) -> Path:
    path = raw_root / "matches" / f"{match_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body if body is not None else match_bytes(match_id))
    return path
