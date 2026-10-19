"""Display names from a CommunityDragon TFT file (<patch>/cdragon/tft/en_us.json).

The file has a flat `items` list and a `setData` list with one entry per set
variant; the variant whose `mutator` equals the match's tft_set_core_name
(e.g. "TFTSet18") holds that set's champions and traits. CommunityDragon is a
community project, so names are reference data, not Riot's word.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field


class NamesError(ValueError):
    pass


@dataclass
class PatchNames:
    units: dict[str, dict] = field(default_factory=dict)    # character_id -> {name, cost, traits}
    items: dict[str, dict] = field(default_factory=dict)    # item_id -> {name}
    traits: dict[str, dict] = field(default_factory=dict)   # trait_name -> {name, breakpoints}


def parse_names(body: bytes, set_core_names: set[str]) -> PatchNames:
    try:
        data = json.loads(body)
    except ValueError:
        raise NamesError("CommunityDragon file is not JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list) \
            or not isinstance(data.get("setData"), list):
        raise NamesError("CommunityDragon file has no items/setData lists")

    names = PatchNames()
    for item in data["items"]:
        if item.get("apiName") and item.get("name"):
            names.items[item["apiName"]] = {"name": item["name"]}
    for variant in data["setData"]:
        if variant.get("mutator") not in set_core_names:
            continue
        for unit in variant.get("champions") or []:
            if unit.get("apiName") and unit.get("name"):
                names.units[unit["apiName"]] = {"name": unit["name"], "cost": unit.get("cost"),
                                                "traits": list(unit.get("traits") or [])}
        for trait in variant.get("traits") or []:
            if trait.get("apiName") and trait.get("name"):
                breakpoints = [e.get("minUnits") for e in trait.get("effects") or [] if e.get("minUnits")]
                names.traits[trait["apiName"]] = {"name": trait["name"], "breakpoints": breakpoints}
    return names
