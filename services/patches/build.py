"""Fill the patch tables (patches, match_patch, ref_*) of an existing database.

Every run replaces their contents in one transaction, from:
- the patch calendar (which patch each match was played on), and
- the CommunityDragon file of each patch, stored at
  <cdragon_root>/<client_version>/en_us.json with a meta.json holding its SHA-256.

Names are looked up for every ID the matches use. An ID missing from a patch's
file is filled from the nearest later patch that has it, and name_source_patch
records that. IDs found nowhere are counted, never dropped or invented.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from services.data.database import TftDatabase
from services.data.schema import MATCH_PATCH, PATCHES, REF_ITEMS, REF_TRAITS, REF_UNITS

from .calendar import PatchCalendar
from .names import PatchNames, parse_names


class CdragonFileError(RuntimeError):
    pass


@dataclass
class PatchBuildReport:
    matches_by_patch: dict[str, int] = field(default_factory=dict)   # "18.4 (boundary)" -> count
    missing_files: list[str] = field(default_factory=list)            # client versions not downloaded
    coverage: dict[str, dict[str, tuple[int, int, int]]] = field(default_factory=dict)
    # patch -> kind -> (named from own file, named from a later file, unnamed)

    def lines(self) -> list[str]:
        out = ["Matches by patch"] + [f"  {k:<24}{v:>6}" for k, v in sorted(self.matches_by_patch.items())]
        if self.missing_files:
            out.append("Not downloaded: " + ", ".join(self.missing_files))
        out.append("Name coverage (own file / later file / unnamed)")
        for patch, kinds in sorted(self.coverage.items()):
            out.append(f"  {patch}: " + "; ".join(f"{k} {a}/{b}/{c}" for k, (a, b, c) in kinds.items()))
        return out


def load_cdragon(cdragon_root: Path, client_version: str) -> tuple[bytes, str] | None:
    """(body, sha256) of a downloaded file, or None. Raises if it no longer matches its recorded hash."""
    folder = cdragon_root / client_version
    body_path, meta_path = folder / "en_us.json", folder / "meta.json"
    if not body_path.is_file():
        return None
    body = body_path.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    if meta_path.is_file():
        recorded = json.loads(meta_path.read_text(encoding="utf-8")).get("sha256")
        if recorded and recorded != digest:
            raise CdragonFileError(f"{body_path} changed since download (sha256 {digest}, recorded {recorded})")
    return body, digest


def build_patch_tables(db: TftDatabase, calendar: PatchCalendar, cdragon_root: Path) -> PatchBuildReport:
    report = PatchBuildReport()
    con = db.con
    set_names = {r[0] for r in con.execute(
        "SELECT DISTINCT tft_set_core_name FROM matches WHERE tft_set_core_name IS NOT NULL").fetchall()}

    # Which patch each match was played on.
    match_rows = []
    for match_id, started in con.execute(
            "SELECT match_id, coalesce(game_creation, game_datetime) FROM matches ORDER BY match_id").fetchall():
        a = calendar.assign(started)
        match_rows.append({"match_id": match_id, "patch": a.patch, "confidence": a.confidence, "reason": a.reason})
        key = f"{a.patch or 'none'} ({a.confidence if a.patch else a.reason})"
        report.matches_by_patch[key] = report.matches_by_patch.get(key, 0) + 1

    # Names per patch, from each patch's own CommunityDragon file.
    names: dict[str, PatchNames] = {}
    patch_rows = []
    for row in calendar.rows:
        loaded = load_cdragon(cdragon_root, row.client_version)
        if loaded is None:
            report.missing_files.append(row.client_version)
        else:
            names[row.patch] = parse_names(loaded[0], set_names)
        patch_rows.append({"patch": row.patch, "client_version": row.client_version,
                           "released_on": row.released_on,
                           "starts_utc": row.starts_utc.replace(tzinfo=None),
                           "source": row.source, "drop_evidence": row.drop_evidence or None,
                           "label_confidence": row.label_confidence,
                           "cdragon_sha256": loaded[1] if loaded else None})

    used = {
        "units": {r[0] for r in con.execute("SELECT DISTINCT character_id FROM units").fetchall()},
        "items": {r[0] for r in con.execute("SELECT DISTINCT item_id FROM unit_items").fetchall()},
        "traits": {r[0] for r in con.execute("SELECT DISTINCT trait_name FROM traits").fetchall()},
    }
    order = [r.patch for r in calendar.rows]
    ref = {"units": [], "items": [], "traits": []}
    for i, patch in enumerate(order):
        if patch not in names:
            continue
        candidates = [p for p in order[i:] if p in names]     # own file first, then later ones
        report.coverage[patch] = {}
        for kind, ids in used.items():
            own = later = unnamed = 0
            for id_ in sorted(ids):
                source = next((p for p in candidates if id_ in getattr(names[p], kind)), None)
                if source is None:
                    unnamed += 1
                    continue
                own, later = (own + 1, later) if source == patch else (own, later + 1)
                ref[kind].append(_ref_row(kind, patch, id_, getattr(names[source], kind)[id_], source))
            report.coverage[patch][kind] = (own, later, unnamed)

    db.replace_tables({PATCHES.name: patch_rows, MATCH_PATCH.name: match_rows, REF_UNITS.name: ref["units"],
                       REF_ITEMS.name: ref["items"], REF_TRAITS.name: ref["traits"]})
    return report


def _ref_row(kind: str, patch: str, id_: str, entry: dict, source: str) -> dict:
    if kind == "units":
        return {"patch": patch, "character_id": id_, "name": entry["name"], "cost": entry.get("cost"),
                "traits": json.dumps(entry.get("traits") or []), "name_source_patch": source}
    if kind == "items":
        return {"patch": patch, "item_id": id_, "name": entry["name"], "name_source_patch": source}
    return {"patch": patch, "trait_name": id_, "name": entry["name"],
            "breakpoints": json.dumps(entry.get("breakpoints") or []), "name_source_patch": source}
