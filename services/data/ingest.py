"""Raw archive -> database, one match at a time, only for files not processed yet.

    raw file -> already in ingestion_log with the same hash? skip
             -> parse -> validate -> normalize -> one transaction

A file is skipped when it was inserted, or found invalid, from the same bytes
under the same schema version. Files that failed for an unexpected reason are
tried again on the next build. Stopping mid-build loses at most the match in
progress, whose transaction never commits.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .database import TftDatabase, utc_now
from .normalizer import normalize_match
from .parser import ParseError, parse_match, sha256
from .schema import SCHEMA_VERSION
from .validator import INVALID, WARNING, validate_match

DONE = ("inserted", "invalid")


@dataclass
class BuildStats:
    raw_found: int = 0
    already_processed: int = 0
    validated: int = 0       # passed validation (VALID or WARNING)
    inserted: int = 0
    warnings: int = 0        # inserted matches that carried at least one warning
    invalid: int = 0
    failed: int = 0
    issue_codes: Counter = field(default_factory=Counter)
    problems: dict[str, str] = field(default_factory=dict)   # match_id -> why it was not inserted
    rows: dict[str, int] = field(default_factory=dict)       # table -> total rows after the build

    def summary(self, db_path: str | None = None) -> str:
        lines = ["TFT DATABASE BUILD", ""]
        lines += [f"{name:<22} {value:>7}" for name, value in (
            ("Raw matches found", self.raw_found), ("Already processed", self.already_processed),
            ("Validated", self.validated), ("Inserted", self.inserted), ("Warnings", self.warnings),
            ("Invalid", self.invalid), ("Failed", self.failed))]
        if self.issue_codes:
            lines += ["", "Issues: " + ", ".join(f"{c} {n}" for c, n in self.issue_codes.most_common())]
        for mid, why in list(self.problems.items())[:10]:
            lines.append(f"  {mid}: {why}")
        if self.rows:
            lines.append("")
            lines += [f"{name:<22} {self.rows.get(table, 0):>7}" for name, table in (
                ("Matches", "matches"), ("Participants", "participants"), ("Units", "units"),
                ("Items", "unit_items"), ("Traits", "traits"), ("Augments", "augments"))]
        if db_path:
            lines += ["", "Database:", db_path]
        return "\n".join(lines)


def build_database(db: TftDatabase, raw_root: str | os.PathLike = "storage/raw/riot", *,
                   source_root: str | os.PathLike | None = None, limit: int | None = None,
                   now: Callable = utc_now, progress: Callable[[str], None] = lambda msg: None) -> BuildStats:
    """raw_root holds matches/ (and match_meta/ or manifest.jsonl with collection checksums).
    limit: process at most this many unprocessed files (for a small first run)."""
    stats = BuildStats()
    files = sorted((Path(raw_root) / "matches").glob("*.json"))
    stats.raw_found = len(files)
    checksums = collected_checksums(raw_root)
    done = db.ingested()
    todo = []
    for path in files:
        prior = done.get(path.stem)
        if prior and prior[2] in DONE and prior[1] == SCHEMA_VERSION and prior[0] == sha256(path.read_bytes()):
            stats.already_processed += 1
        else:
            todo.append(path)
    if limit is not None:
        todo = todo[:limit]
    if todo:
        progress(f"Processing {len(todo)} raw match file(s)...")

    for i, path in enumerate(todo, 1):
        _ingest_one(db, path, stats, checksums, _source(path, source_root), now())
        if i % 100 == 0 or i == len(todo):
            progress(f"  {i}/{len(todo)}")
    if todo:
        db.touch()
    stats.rows = db.counts()
    return stats


def _ingest_one(db: TftDatabase, path: Path, stats: BuildStats, checksums: dict, source: str, now) -> None:
    raw = path.read_bytes()
    log = {"match_id": path.stem, "raw_sha256": sha256(raw), "source_file": source,
           "schema_version": SCHEMA_VERSION, "processed_at": now, "status": None, "warnings": None, "error": None}

    def reject(status: str, error: str, code: str):
        stats.issue_codes[code] += 1
        stats.problems[path.stem] = error
        if status == "invalid":
            stats.invalid += 1
        else:
            stats.failed += 1
        db.write_log({**log, "status": status, "error": error})

    try:
        match = parse_match(raw)
    except ParseError as e:
        return reject("invalid", str(e), "unparseable")

    result = validate_match(match, expected_match_id=path.stem, expected_sha256=checksums.get(path.stem))
    stats.issue_codes.update(i.code for i in result.issues)
    if result.status == INVALID:
        stats.invalid += 1
        stats.problems[path.stem] = "; ".join(i.message for i in result.errors)
        db.write_log({**log, "status": "invalid", "error": stats.problems[path.stem],
                      "warnings": _json_issues(result.warnings)})
        return
    stats.validated += 1

    try:
        db.write_match(normalize_match(match, source_file=source, ingested_at=now),
                       {**log, "status": "inserted", "warnings": _json_issues(result.warnings)})
    except Exception as e:  # a bug or a database error: keep going, retry this file next build
        return reject("failed", f"{type(e).__name__}: {e}", "failed")
    stats.inserted += 1
    if result.status == WARNING:
        stats.warnings += 1


def collected_checksums(raw_root: str | os.PathLike) -> dict[str, str]:
    """match_id -> sha256 recorded by the collector when it saved the raw file.

    The collector writes match_meta/<id>.json (raw_sha256). Archives collected
    before that have one manifest.jsonl line per match (sha256) instead.
    """
    root, sums = Path(raw_root), {}
    manifest = root / "manifest.jsonl"
    if manifest.is_file():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
                sums[record["match_id"]] = record["sha256"]
            except (ValueError, KeyError, TypeError):
                continue  # a line cut short by a crash
    for path in (root / "match_meta").glob("*.json"):
        try:
            record = json.loads(path.read_bytes())
            sums[record["match_id"]] = record["raw_sha256"]
        except (ValueError, KeyError, TypeError):
            continue
    return sums


def _json_issues(issues) -> str | None:
    return json.dumps([{"code": i.code, "message": i.message} for i in issues]) if issues else None


def _source(path: Path, root) -> str:
    if root is not None:
        try:
            return Path(os.path.relpath(path, root)).as_posix()
        except ValueError:  # Windows: different drive
            pass
    return path.as_posix()
