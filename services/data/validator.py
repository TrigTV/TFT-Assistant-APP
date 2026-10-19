"""Catch data problems before they reach the database.

Each issue is a WARNING (the match is stored, the issue is logged) or INVALID
(the match is kept out of the database entirely). Unknown fields are warnings:
the normalizer ignores them and they stay available in the raw JSON.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .parser import ParsedMatch
from .schema import BOT_PUUID, QUEUE_NAMES, STANDARD_PARTICIPANTS

VALID, WARNING, INVALID = "VALID", "WARNING", "INVALID"

# Every field we have seen from Riot, normalized or deliberately left in the raw JSON.
# A field outside these sets is new: worth a warning, never a crash.
KNOWN_FIELDS = {
    "match": {"metadata", "info"},
    "metadata": {"data_version", "match_id", "participants"},
    "info": {"endOfGameResult", "gameCreation", "gameId", "game_datetime", "game_length", "game_version",
             "mapId", "participants", "product_id", "queueId", "queue_id", "tft_game_type",
             "tft_set_core_name", "tft_set_number"},
    "participant": {"augments", "companion", "gold_left", "last_round", "level", "missions", "placement",
                    "players_eliminated", "puuid", "riotIdGameName", "riotIdTagline", "time_eliminated",
                    "total_damage_to_players", "units", "traits", "win", "partner_group_id"},
    "unit": {"character_id", "itemNames", "name", "rarity", "tier", "items", "chosen"},
    "trait": {"name", "num_units", "style", "tier_current", "tier_total"},
}

# Fields that must have this type when present (None is allowed: the column is nullable).
_INT_FIELDS = {
    "info": ("game_datetime", "gameCreation", "gameId", "queue_id", "tft_set_number", "mapId"),
    "participant": ("level", "last_round", "gold_left", "players_eliminated", "total_damage_to_players"),
    "unit": ("rarity", "tier"),
    "trait": ("num_units", "style", "tier_current", "tier_total"),
}


@dataclass(frozen=True)
class Issue:
    level: str   # WARNING or INVALID
    code: str
    message: str


@dataclass
class ValidationResult:
    match_id: str | None
    issues: list[Issue] = field(default_factory=list)
    unknown_fields: dict[str, set] = field(default_factory=dict)  # kind -> new field names

    @property
    def status(self) -> str:
        if any(i.level == INVALID for i in self.issues):
            return INVALID
        return WARNING if self.issues else VALID

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == WARNING]

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == INVALID]

    def add(self, level: str, code: str, message: str) -> None:
        self.issues.append(Issue(level, code, message))


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validate_match(match: ParsedMatch, *, expected_match_id: str | None = None,
                   expected_sha256: str | None = None) -> ValidationResult:
    """expected_match_id comes from the filename; expected_sha256 from the collection manifest."""
    r = ValidationResult(match.match_id)
    _check_match(r, match, expected_match_id, expected_sha256)
    for kind, names in r.unknown_fields.items():  # one warning per kind, not one per unit
        r.add(WARNING, "unknown_field", f"{kind} has new field(s): {', '.join(sorted(names))}")
    return r


def _check_match(r: ValidationResult, match: ParsedMatch, expected_match_id, expected_sha256) -> None:
    info = match.info

    if expected_match_id is not None and match.match_id != expected_match_id:
        r.add(INVALID, "match_id_mismatch", f"file is named {expected_match_id} but contains {match.match_id}")
    if expected_sha256 is not None and match.raw_sha256 != expected_sha256:
        r.add(INVALID, "checksum_mismatch", "raw file differs from the checksum recorded when it was collected")

    _check_unknown(r, "match", match.data)
    _check_unknown(r, "metadata", match.metadata)
    _check_unknown(r, "info", info)
    _check_types(r, "info", info, "info")
    if not _is_int(info.get("game_datetime")):
        r.add(INVALID, "missing_field", "info.game_datetime is missing")
    if info.get("game_length") is not None and not _is_number(info["game_length"]):
        r.add(INVALID, "bad_type", "info.game_length is not a number")
    queue = info.get("queue_id")
    if _is_int(queue) and queue not in QUEUE_NAMES:
        r.add(WARNING, "unknown_queue", f"queue_id {queue} is not a known queue")

    participants = match.participants
    count = len(participants)
    if count == 0:
        r.add(INVALID, "no_participants", "info.participants is empty")
        return
    if count != STANDARD_PARTICIPANTS:
        r.add(WARNING, "participant_count", f"{count} participants (standard is {STANDARD_PARTICIPANTS})")

    puuids, placements = Counter(), Counter()
    for i, p in enumerate(participants):
        where = f"participants[{i}]"
        if not isinstance(p, dict):
            r.add(INVALID, "bad_type", f"{where} is not an object")
            continue
        _check_unknown(r, "participant", p)
        _check_types(r, "participant", p, where)
        puuid = p.get("puuid")
        if not isinstance(puuid, str) or not puuid:
            r.add(INVALID, "missing_field", f"{where}.puuid is missing")
        else:
            puuids[puuid] += 1
        placement = p.get("placement")
        if not _is_int(placement):
            r.add(INVALID, "missing_field", f"{where}.placement is missing")
        elif not 1 <= placement <= count:
            r.add(INVALID, "placement_out_of_range", f"{where}.placement {placement} is outside 1-{count}")
        else:
            placements[placement] += 1
        if p.get("time_eliminated") is not None and not _is_number(p["time_eliminated"]):
            r.add(INVALID, "bad_type", f"{where}.time_eliminated is not a number")
        _check_units(r, p.get("units"), where)
        _check_traits(r, p.get("traits"), where)
        augments = p.get("augments", [])
        if not isinstance(augments, list) or not all(isinstance(a, str) and a for a in augments):
            r.add(INVALID, "bad_type", f"{where}.augments is not a list of IDs")

    dupes = [k for k, n in puuids.items() if n > 1 and k != BOT_PUUID]
    if dupes:
        r.add(INVALID, "duplicate_puuid", f"{len(dupes)} PUUID(s) appear more than once")
    if puuids[BOT_PUUID]:
        r.add(WARNING, "bots", f"{puuids[BOT_PUUID]} bot participant(s)")
    if any(n > 1 for n in placements.values()):
        r.add(WARNING, "shared_placement", "two or more participants share a placement")


def _check_units(r: ValidationResult, units, where: str) -> None:
    if not isinstance(units, list):
        r.add(INVALID, "missing_field", f"{where}.units is not a list")
        return
    for j, u in enumerate(units):
        uw = f"{where}.units[{j}]"
        if not isinstance(u, dict):
            r.add(INVALID, "bad_type", f"{uw} is not an object")
            continue
        _check_unknown(r, "unit", u)
        _check_types(r, "unit", u, uw)
        if not isinstance(u.get("character_id"), str) or not u["character_id"]:
            r.add(INVALID, "missing_field", f"{uw}.character_id is missing")
        items = u.get("itemNames", [])
        if not isinstance(items, list) or not all(isinstance(x, str) and x for x in items):
            r.add(INVALID, "bad_type", f"{uw}.itemNames is not a list of IDs")


def _check_traits(r: ValidationResult, traits, where: str) -> None:
    if not isinstance(traits, list):
        r.add(INVALID, "missing_field", f"{where}.traits is not a list")
        return
    names = Counter()
    for j, t in enumerate(traits):
        tw = f"{where}.traits[{j}]"
        if not isinstance(t, dict):
            r.add(INVALID, "bad_type", f"{tw} is not an object")
            continue
        _check_unknown(r, "trait", t)
        _check_types(r, "trait", t, tw)
        if not isinstance(t.get("name"), str) or not t["name"]:
            r.add(INVALID, "missing_field", f"{tw}.name is missing")
        else:
            names[t["name"]] += 1
    if any(n > 1 for n in names.values()):
        r.add(INVALID, "duplicate_trait", f"{where} lists the same trait twice")


def _check_unknown(r: ValidationResult, kind: str, obj: dict) -> None:
    unknown = set(obj) - KNOWN_FIELDS[kind]
    if unknown:
        r.unknown_fields.setdefault(kind, set()).update(unknown)


def _check_types(r: ValidationResult, kind: str, obj: dict, where: str) -> None:
    for name in _INT_FIELDS[kind]:
        v = obj.get(name)
        if v is not None and not _is_int(v):
            r.add(INVALID, "bad_type", f"{where}.{name} is not an integer")
