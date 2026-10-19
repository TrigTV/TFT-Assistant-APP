import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from services.data.database import TftDatabase
from services.data.normalizer import normalize_match
from services.data.parser import parse_match
from services.patches.build import CdragonFileError, build_patch_tables
from services.patches.calendar import PatchCalendar, PatchRow
from services.patches.names import NamesError, parse_names
from tests.data.samples import match_dict

NOW = datetime(2026, 10, 8, 12, 0)
SET = "TFTSet18"
CALENDAR = PatchCalendar([
    PatchRow("18.3", "16.19", date(2026, 9, 23), "Patch notes (placeholder)", "", "inferred"),
    PatchRow("18.4", "16.20", date(2026, 10, 7), "Patch notes (placeholder)", "", "inferred"),
])
UNITS = [f"TFT_Unit{u}" for u in range(8)]
ITEMS = [f"TFT_Item{k}" for k in range(3)]
TRAITS = ["TFT_TraitA", "TFT_TraitB"]


def cdragon(units, items, traits, set_name=SET) -> bytes:
    return json.dumps({
        "items": [{"apiName": i, "name": f"Item {i}"} for i in items],
        "setData": [
            {"mutator": "TFTSet16", "champions": [{"apiName": "TFT_Unit0", "name": "Wrong set"}], "traits": []},
            {"mutator": set_name,
             "champions": [{"apiName": u, "name": f"Unit {u}", "cost": 2, "traits": ["A"]} for u in units],
             "traits": [{"apiName": t, "name": f"Trait {t}", "effects": [{"minUnits": 2}, {"minUnits": 4}]}
                        for t in traits]},
        ],
        "sets": {},
    }).encode()


class NamesTests(unittest.TestCase):
    def test_reads_only_the_matching_set(self):
        names = parse_names(cdragon(UNITS, ITEMS, TRAITS), {SET})
        self.assertEqual(names.units["TFT_Unit0"]["name"], "Unit TFT_Unit0")
        self.assertEqual(names.traits["TFT_TraitA"]["breakpoints"], [2, 4])
        self.assertEqual(names.items["TFT_Item1"], {"name": "Item TFT_Item1"})

    def test_rejects_other_shapes(self):
        for body in (b"{nope", b"[]", b'{"items": []}'):
            with self.subTest(body=body), self.assertRaises(NamesError):
                parse_names(body, {SET})


class BuildTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.cdragon_root = tmp / "cdragon"
        self.db = TftDatabase(tmp / "tft.duckdb", now=lambda: NOW)
        # One match on 18.3, one in 18.4's first day, one after the calendar ends.
        for mid, started in (("NA1_1", datetime(2026, 10, 1)), ("NA1_2", datetime(2026, 10, 7, 12)),
                             ("NA1_3", datetime(2026, 11, 30))):
            data = match_dict(mid)
            data["info"]["tft_set_core_name"] = SET
            ms = int(started.replace(tzinfo=timezone.utc).timestamp() * 1000)
            data["info"]["gameCreation"] = data["info"]["game_datetime"] = ms
            n = normalize_match(parse_match(json.dumps(data).encode()), source_file="x.json", ingested_at=NOW)
            self.db.write_match(n, {"match_id": mid, "raw_sha256": "abc", "source_file": "x.json",
                                    "schema_version": 1, "processed_at": NOW, "status": "inserted",
                                    "warnings": None, "error": None})

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def save(self, version, body, sha=None):
        folder = self.cdragon_root / version
        folder.mkdir(parents=True)
        (folder / "en_us.json").write_bytes(body)
        (folder / "meta.json").write_text(json.dumps({"sha256": sha or hashlib.sha256(body).hexdigest()}))

    def test_assigns_patches_and_fills_names_from_later_files(self):
        self.save("16.19", cdragon(UNITS[:-1], ITEMS, TRAITS))    # 18.3's file lacks TFT_Unit7
        self.save("16.20", cdragon(UNITS, ITEMS, TRAITS[:1]))     # 18.4's file lacks TFT_TraitB
        report = build_patch_tables(self.db, CALENDAR, self.cdragon_root)
        q = self.db.con.execute

        self.assertEqual(q("SELECT match_id, patch, confidence, reason FROM match_patch ORDER BY 1").fetchall(),
                         [("NA1_1", "18.3", "normal", None), ("NA1_2", "18.4", "boundary", None),
                          ("NA1_3", None, "none", "after_calendar")])
        self.assertEqual(q("SELECT name, name_source_patch FROM ref_units WHERE patch = '18.3' "
                           "AND character_id = 'TFT_Unit7'").fetchone(), ("Unit TFT_Unit7", "18.4"))
        self.assertIsNone(q("SELECT * FROM ref_traits WHERE patch = '18.4' AND trait_name = 'TFT_TraitB'")
                          .fetchone())
        self.assertEqual(report.coverage["18.3"]["units"], (7, 1, 0))
        self.assertEqual(report.coverage["18.4"]["traits"], (1, 0, 1))
        self.assertEqual(q("SELECT count(*) FROM patches WHERE cdragon_sha256 IS NOT NULL").fetchone(), (2,))

    def test_rerun_replaces_rather_than_appends(self):
        self.save("16.19", cdragon(UNITS, ITEMS, TRAITS))
        build_patch_tables(self.db, CALENDAR, self.cdragon_root)
        build_patch_tables(self.db, CALENDAR, self.cdragon_root)
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM match_patch").fetchone(), (3,))
        self.assertEqual(self.db.con.execute("SELECT count(*) FROM ref_units").fetchone(), (8,))

    def test_reports_missing_files_and_leaves_match_tables_alone(self):
        report = build_patch_tables(self.db, CALENDAR, self.cdragon_root)
        self.assertEqual(report.missing_files, ["16.19", "16.20"])
        self.assertEqual(self.db.counts()["matches"], 3)

    def test_refuses_a_file_that_changed_since_download(self):
        self.save("16.19", cdragon(UNITS, ITEMS, TRAITS), sha="0" * 64)
        with self.assertRaises(CdragonFileError):
            build_patch_tables(self.db, CALENDAR, self.cdragon_root)
