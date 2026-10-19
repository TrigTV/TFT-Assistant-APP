import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import duckdb

from services.data import database as database_module
from services.data.database import SchemaMismatch, TftDatabase
from services.data.normalizer import normalize_match
from services.data.parser import parse_match

from .samples import match_bytes

NOW = datetime(2026, 10, 8, 12, 0)


def normalized(match_id="NA1_100"):
    return normalize_match(parse_match(match_bytes(match_id)), source_file="x.json", ingested_at=NOW)


def log(match_id="NA1_100", status="inserted"):
    return {"match_id": match_id, "raw_sha256": "abc", "source_file": "x.json", "schema_version": 1,
            "processed_at": NOW, "status": status, "warnings": None, "error": None}


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "tft.duckdb"

    def tearDown(self):
        self._tmp.cleanup()

    def test_creates_tables_and_schema_version(self):
        with TftDatabase(self.path, now=lambda: NOW) as db:
            self.assertEqual(db.schema_version, 1)
            self.assertEqual(db.counts(), dict.fromkeys(
                ["matches", "participants", "units", "unit_items", "traits", "augments", "ingestion_log"], 0))
            info = db.con.execute("SELECT created_at, source FROM dataset_info").fetchone()
            self.assertEqual(info[0], NOW)

    def test_refuses_a_database_from_another_schema_version(self):
        TftDatabase(self.path).close()
        con = duckdb.connect(str(self.path))
        con.execute("UPDATE dataset_info SET schema_version = 2")
        con.close()
        with self.assertRaisesRegex(SchemaMismatch, "schema version 2"):
            TftDatabase(self.path)

    def test_write_match_and_rewrite_replaces_it(self):
        with TftDatabase(self.path) as db:
            db.write_match(normalized(), log())
            counts = db.counts()
            self.assertEqual((counts["matches"], counts["participants"], counts["units"], counts["augments"]),
                             (1, 8, 36, 24))
            db.write_match(normalized(), log())  # e.g. raw file changed: old rows are replaced, not doubled
            self.assertEqual(db.counts(), counts)

    def test_failed_insert_rolls_back_the_whole_match(self):
        with TftDatabase(self.path) as db:
            n = normalized()
            n.traits.append(dict(n.traits[0]))  # duplicate primary key: traits insert fails midway
            with self.assertRaises(duckdb.ConstraintException):
                db.write_match(n, log())
            self.assertEqual(set(db.counts().values()), {0})

    def test_interruption_mid_match_leaves_nothing_behind(self):
        with TftDatabase(self.path) as db:
            real_insert = db._insert

            def insert(table, rows):
                if table == "units":
                    raise KeyboardInterrupt
                real_insert(table, rows)

            with mock.patch.object(db, "_insert", insert), self.assertRaises(KeyboardInterrupt):
                db.write_match(normalized(), log())
            self.assertEqual(set(db.counts().values()), {0})
            db.write_match(normalized(), log())
            self.assertEqual(db.counts()["matches"], 1)

    def test_write_log_removes_an_older_inserted_copy(self):
        with TftDatabase(self.path) as db:
            db.write_match(normalized(), log())
            db.write_log(log(status="invalid"))
            counts = db.counts()
            self.assertEqual((counts["matches"], counts["units"], counts["ingestion_log"]), (0, 0, 1))
            self.assertEqual(db.ingested()["NA1_100"], ("abc", 1, "invalid"))

    def test_parquet_export(self):
        with TftDatabase(self.path) as db:
            db.write_match(normalized("NA1_100"), log("NA1_100"))
            db.write_match(normalized("NA1_101"), log("NA1_101"))
            paths = db.export_parquet(Path(self._tmp.name) / "parquet")
            self.assertEqual(sorted(p.name for p in paths),
                             ["augments.parquet", "matches.parquet", "participants.parquet", "traits.parquet",
                              "unit_items.parquet", "units.parquet"])
            participants = Path(self._tmp.name) / "parquet/participants.parquet"
            n = db.con.execute(f"SELECT count(*) FROM read_parquet('{participants.as_posix()}')").fetchone()[0]
            self.assertEqual(n, 16)
