import unittest
from datetime import datetime

import numpy as np

from services.analytics import build_vocabulary, load_boards
from services.analytics.features import board_parts
from services.data.database import TftDatabase
from services.data.normalizer import normalize_match
from services.data.parser import parse_match
from tests.data.samples import match_bytes

from .synthetic import lobbies

NOW = datetime(2026, 12, 22)


class LoadBoardsTests(unittest.TestCase):
    def setUp(self):
        with TftDatabase(":memory:") as db:
            match = normalize_match(parse_match(match_bytes("NA1_100")), source_file="x.json", ingested_at=NOW)
            db.write_match(match, {"match_id": "NA1_100", "raw_sha256": "a", "source_file": "x.json",
                                   "schema_version": 1, "processed_at": NOW, "status": "inserted",
                                   "warnings": None, "error": None})
            self.boards, self.other_set = load_boards(db.con, 99), load_boards(db.con, 19)

    def test_one_row_per_board_of_the_asked_set(self):
        self.assertEqual((len(self.boards), len(self.other_set)), (8, 0))
        self.assertEqual(list(self.boards.players["board"]), list(range(8)))

    def test_parts_of_a_known_board(self):
        # Participant 7 has units 0-7: stars 1,2,3,1,2,3,1,2 and items 0,1,2,3,0,1,2,3; one of two traits is active.
        parts = board_parts(self.boards)
        last = parts[parts["board"] == 7].groupby("part", observed=True)["value"].sum()
        self.assertEqual({k: last[f"total {k}"] for k in
                          ("units", "upgraded units", "items", "items on one-stars", "active traits")},
                         {"units": 8, "upgraded units": 5, "items": 12, "items on one-stars": 5, "active traits": 1})
        self.assertEqual((last["TFT_Unit3"], last["TFT_Item0 on TFT_Unit3"], last["TFT_TraitA tier 2"]), (1, 1, 1))
        self.assertNotIn("TFT_TraitB tier 0", last.index)


class VocabularyTests(unittest.TestCase):
    def test_rare_and_unknown_parts_are_ignored(self):
        boards = lobbies(48)
        few, many = build_vocabulary(boards, np.arange(4)), build_vocabulary(boards, np.arange(len(boards)))
        self.assertNotIn("Sword", few.parts.index)
        self.assertIn("Sword", many.parts.index)
        self.assertEqual(few.matrix(boards).shape, (len(boards), len(few.parts)))
        held = many.matrix(boards)[:, many.parts.index.get_loc("Sword")].toarray().ravel()
        self.assertEqual(held.sum(), (boards.items["item"] == "Sword").sum())


if __name__ == "__main__":
    unittest.main()
