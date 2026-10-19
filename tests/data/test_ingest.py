import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import validate_database
from services.data.database import TftDatabase
from services.data.ingest import build_database, collected_checksums
from services.data.integrity import run_checks

from .samples import match_bytes, match_dict, write_raw


class IngestTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.raw = self.root / "raw"
        self.db_path = self.root / "tft.duckdb"

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, **kw):
        with TftDatabase(self.db_path) as db:
            stats = build_database(db, self.raw, source_root=self.root, **kw)
            checks = run_checks(db, raw_root=self.root)
        self.assertTrue(all(c.passed for c in checks), [c for c in checks if not c.passed])
        return stats


class BuildTests(IngestTestCase):
    def test_builds_from_raw_and_leaves_raw_untouched(self):
        paths = [write_raw(self.raw, f"NA1_{n}") for n in (100, 101, 102)]
        before = [p.read_bytes() for p in paths]
        stats = self.build()
        self.assertEqual((stats.raw_found, stats.validated, stats.inserted, stats.invalid, stats.failed),
                         (3, 3, 3, 0, 0))
        self.assertEqual((stats.rows["matches"], stats.rows["participants"], stats.rows["augments"]), (3, 24, 72))
        self.assertEqual([p.read_bytes() for p in paths], before)
        self.assertIn("Inserted                     3", stats.summary())

    def test_second_build_skips_everything_and_new_files_are_incremental(self):
        for n in (100, 101):
            write_raw(self.raw, f"NA1_{n}")
        self.build()
        again = self.build()
        self.assertEqual((again.already_processed, again.inserted), (2, 0))

        write_raw(self.raw, "NA1_102")
        more = self.build()
        self.assertEqual((more.already_processed, more.inserted, more.rows["matches"]), (2, 1, 3))

    def test_limit_then_resume(self):
        for n in range(100, 105):
            write_raw(self.raw, f"NA1_{n}")
        self.assertEqual(self.build(limit=2).inserted, 2)
        rest = self.build()
        self.assertEqual((rest.already_processed, rest.inserted, rest.rows["matches"]), (2, 3, 5))

    def test_interrupted_build_resumes_without_partial_matches(self):
        for n in range(100, 104):
            write_raw(self.raw, f"NA1_{n}")
        calls = []
        real = TftDatabase.write_match

        def flaky(db, normalized, log):
            calls.append(1)
            if len(calls) == 3:
                raise KeyboardInterrupt
            real(db, normalized, log)

        with mock.patch.object(TftDatabase, "write_match", flaky), self.assertRaises(KeyboardInterrupt):
            self.build()
        resumed = self.build()
        self.assertEqual((resumed.already_processed, resumed.inserted, resumed.rows["matches"]), (2, 2, 4))

    def test_bad_files_are_kept_out_and_logged(self):
        write_raw(self.raw, "NA1_100")
        write_raw(self.raw, "NA1_101", b"{corrupt")
        write_raw(self.raw, "NA1_102", match_bytes("NA1_999"))  # wrong match in the file
        stats = self.build()
        self.assertEqual((stats.inserted, stats.invalid, stats.rows["matches"]), (1, 2, 1))
        self.assertEqual(set(stats.problems), {"NA1_101", "NA1_102"})
        with TftDatabase(self.db_path) as db:
            log = {m: s for m, _, _, s in [(k, *v) for k, v in db.ingested().items()]}
        self.assertEqual(log, {"NA1_100": "inserted", "NA1_101": "invalid", "NA1_102": "invalid"})
        self.assertEqual(self.build().already_processed, 3)  # invalid files are not re-examined

    def test_warnings_are_counted_and_stored(self):
        d = match_dict("NA1_100")
        d["info"]["queue_id"] = 1220
        write_raw(self.raw, "NA1_100", json.dumps(d).encode())
        stats = self.build()
        self.assertEqual((stats.inserted, stats.warnings), (1, 1))
        with TftDatabase(self.db_path) as db:
            stored = db.con.execute("SELECT warnings FROM ingestion_log").fetchone()[0]
        self.assertEqual(json.loads(stored)[0]["code"], "unknown_queue")

    def test_unexpected_failure_is_retried_next_build(self):
        write_raw(self.raw, "NA1_100")
        with mock.patch("services.data.ingest.normalize_match", side_effect=RuntimeError("bug")):
            stats = self.build()
        self.assertEqual((stats.failed, stats.rows["matches"]), (1, 0))
        retry = self.build()
        self.assertEqual((retry.already_processed, retry.inserted), (0, 1))

    def test_changed_raw_file_is_reingested(self):
        write_raw(self.raw, "NA1_100")
        self.build()
        d = match_dict("NA1_100", players=2)
        write_raw(self.raw, "NA1_100", json.dumps(d).encode())
        stats = self.build()
        self.assertEqual((stats.inserted, stats.rows["matches"], stats.rows["participants"]), (1, 1, 2))

    def test_rebuild_from_empty_database_gives_same_rows(self):
        for n in (100, 101):
            write_raw(self.raw, f"NA1_{n}")
        first = self.build().rows
        self.db_path.unlink()
        self.assertEqual(self.build().rows, first)


class ChecksumTests(IngestTestCase):
    def test_reads_match_meta_and_legacy_manifest(self):
        (self.raw / "match_meta").mkdir(parents=True)
        (self.raw / "match_meta/NA1_1.json").write_text(json.dumps({"match_id": "NA1_1", "raw_sha256": "a"}))
        (self.raw / "manifest.jsonl").write_text(
            json.dumps({"match_id": "NA1_1", "sha256": "old"}) + "\n" +
            json.dumps({"match_id": "NA1_2", "sha256": "b"}) + "\n" + '{"match_id": "NA1_')
        self.assertEqual(collected_checksums(self.raw), {"NA1_1": "a", "NA1_2": "b"})

    def test_raw_file_changed_since_collection_is_invalid(self):
        body = match_bytes("NA1_100")
        write_raw(self.raw, "NA1_100", body)
        (self.raw / "match_meta").mkdir()
        (self.raw / "match_meta/NA1_100.json").write_text(json.dumps(
            {"match_id": "NA1_100", "raw_sha256": hashlib.sha256(body + b" ").hexdigest()}))
        stats = self.build()
        self.assertEqual((stats.invalid, stats.issue_codes["checksum_mismatch"]), (1, 1))


class ValidateScriptTests(IngestTestCase):
    def test_pass_and_detects_tampered_raw(self):
        write_raw(self.raw, "NA1_100")
        self.build()
        out = io.StringIO()
        self.assertEqual(validate_database.main([], db_path=self.db_path, raw_root=self.root, out=out), 0)
        text = out.getvalue()
        for line in ("PASS  Every item belongs to a unit", "Matches                          1", "\nPASS"):
            self.assertIn(line, text)

        write_raw(self.raw, "NA1_100", match_bytes("NA1_100") + b"\n")
        out = io.StringIO()
        self.assertEqual(validate_database.main([], db_path=self.db_path, raw_root=self.root, out=out), 1)
        self.assertIn("FAIL  Raw files unchanged since ingestion  (1 violation)", out.getvalue())
