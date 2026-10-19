import json
import unittest
from datetime import datetime

from services.data.normalizer import normalize_match
from services.data.parser import parse_match
from services.data.schema import TABLES

from .samples import match_dict

NOW = datetime(2026, 10, 8, 12, 0)


def normalize(data: dict):
    return normalize_match(parse_match(json.dumps(data).encode()), source_file="m.json", ingested_at=NOW)


class NormalizerTests(unittest.TestCase):
    def test_rows_have_exactly_the_schema_columns(self):
        for table, rows in normalize(match_dict()).rows().items():
            for row in rows:
                self.assertEqual(list(row), TABLES[table].column_names, table)

    def test_match_row(self):
        m = normalize(match_dict("NA1_100")).match
        self.assertEqual(m["match_id"], "NA1_100")
        self.assertEqual((m["patch"], m["queue_id"], m["tft_set_number"], m["participant_count"]),
                         ("15.19", 1100, 99, 8))
        self.assertEqual(m["game_datetime"], datetime(2025, 9, 30, 3, 13, 20))  # 1759202000000 ms, UTC
        self.assertEqual((m["source_file"], m["ingested_at"], m["schema_version"]), ("m.json", NOW, 1))

    def test_unpatched_version_gives_null_patch(self):
        d = match_dict()
        d["info"]["game_version"] = "TFT Unreal Version ?.?.?.?"
        self.assertIsNone(normalize(d).match["patch"])

    def test_participants_units_items_traits_augments(self):
        n = normalize(match_dict())
        self.assertEqual(len(n.participants), 8)
        p = n.participants[2]
        self.assertEqual((p["participant_index"], p["puuid"], p["placement"], p["is_bot"]), (2, "puuid-2", 3, False))

        # participant i has i+1 units; unit u holds u % 4 items
        self.assertEqual(len(n.units), sum(range(1, 9)))
        unit = [u for u in n.units if u["participant_index"] == 7 and u["unit_index"] == 3][0]
        self.assertEqual((unit["character_id"], unit["item_count"]), ("TFT_Unit3", 3))
        items = [i for i in n.unit_items if i["participant_index"] == 7 and i["unit_index"] == 3]
        self.assertEqual([(i["item_slot"], i["item_id"]) for i in items],
                         [(1, "TFT_Item0"), (2, "TFT_Item1"), (3, "TFT_Item2")])

        self.assertEqual(len(n.traits), 16)  # inactive traits are kept
        self.assertIn(0, {t["style"] for t in n.traits})
        self.assertEqual([(a["augment_slot"], a["augment_id"]) for a in n.augments if a["participant_index"] == 0],
                         [(1, "TFT_Augment0_1"), (2, "TFT_Augment0_2"), (3, "TFT_Augment0_3")])

    def test_bots_keep_their_own_rows(self):
        d = match_dict()
        for p in d["info"]["participants"][6:]:
            p["puuid"] = "BOT"
        n = normalize(d)
        self.assertEqual([p["is_bot"] for p in n.participants], [False] * 6 + [True] * 2)
        self.assertEqual(len({(p["match_id"], p["participant_index"]) for p in n.participants}), 8)

    def test_missing_optional_and_unknown_fields(self):
        d = match_dict()
        d["info"]["participants"][0].pop("augments")
        d["info"]["participants"][0].pop("companion")
        d["info"]["participants"][0]["brand_new_field"] = {"x": 1}
        n = normalize(d)
        self.assertIsNone(n.participants[0]["companion_id"])
        self.assertFalse([a for a in n.augments if a["participant_index"] == 0])
