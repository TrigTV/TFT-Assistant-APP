"""Database integrity checks and the distribution report for validate_database.py.

Each check is a query that counts violations; zero means PASS. The report is
plain counts (matches, players, queues, placements) that make parser mistakes
obvious. Nothing here computes meta statistics.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .database import TftDatabase
from .schema import QUEUE_NAMES, SCHEMA_VERSION, STANDARD_PARTICIPANTS

# (description, SQL counting violations)
CHECKS = (
    ("No duplicate match IDs",
     "SELECT count(*) - count(DISTINCT match_id) FROM matches"),
    ("No duplicate participant keys",
     "SELECT count(*) - count(DISTINCT (match_id, participant_index)) FROM participants"),
    ("Every match has its participants",
     """SELECT count(*) FROM matches m
        WHERE m.participant_count <> (SELECT count(*) FROM participants p WHERE p.match_id = m.match_id)"""),
    ("Every participant belongs to a match",
     "SELECT count(*) FROM participants p ANTI JOIN matches m USING (match_id)"),
    ("Every unit belongs to a participant",
     "SELECT count(*) FROM units u ANTI JOIN participants p USING (match_id, participant_index)"),
    ("Every item belongs to a unit",
     "SELECT count(*) FROM unit_items i ANTI JOIN units u USING (match_id, participant_index, unit_index)"),
    ("Unit item counts match item rows",
     """SELECT count(*) FROM units u
        WHERE u.item_count <> (SELECT count(*) FROM unit_items i WHERE i.match_id = u.match_id
                               AND i.participant_index = u.participant_index AND i.unit_index = u.unit_index)"""),
    ("Every trait belongs to a participant",
     "SELECT count(*) FROM traits t ANTI JOIN participants p USING (match_id, participant_index)"),
    ("Every augment belongs to a participant",
     "SELECT count(*) FROM augments a ANTI JOIN participants p USING (match_id, participant_index)"),
    ("Placements within 1..participants",
     """SELECT count(*) FROM participants p JOIN matches m USING (match_id)
        WHERE p.placement NOT BETWEEN 1 AND m.participant_count"""),
    ("Every match has an 'inserted' log entry with its hash",
     """SELECT count(*) FROM matches m LEFT JOIN ingestion_log l USING (match_id)
        WHERE l.status IS DISTINCT FROM 'inserted' OR l.raw_sha256 <> m.raw_sha256"""),
    ("Every 'inserted' log entry has its match",
     "SELECT count(*) FROM ingestion_log l ANTI JOIN matches m USING (match_id) WHERE l.status = 'inserted'"),
    (f"All rows are schema version {SCHEMA_VERSION}",
     f"""SELECT (SELECT count(*) FROM matches WHERE schema_version <> {SCHEMA_VERSION})
              + (SELECT count(*) FROM ingestion_log WHERE schema_version <> {SCHEMA_VERSION})"""),
)


@dataclass(frozen=True)
class CheckResult:
    name: str
    violations: int

    @property
    def passed(self) -> bool:
        return self.violations == 0


def run_checks(db: TftDatabase, *, raw_root: str | Path | None = None) -> list[CheckResult]:
    """raw_root: when given, also re-hash every source file to prove the raw archive is unchanged."""
    results = [CheckResult(name, db.con.execute(sql).fetchone()[0]) for name, sql in CHECKS]
    if db.schema_version != SCHEMA_VERSION:
        results.append(CheckResult(f"Database is schema version {SCHEMA_VERSION}", 1))
    if raw_root is not None:
        changed = 0
        for source, sha in db.con.execute("SELECT source_file, raw_sha256 FROM matches").fetchall():
            path = Path(raw_root) / source
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                changed += 1
        results.append(CheckResult("Raw files unchanged since ingestion", changed))
    return results


def report(db: TftDatabase) -> str:
    q = lambda sql: db.con.execute(sql).fetchall()  # noqa: E731
    one = lambda sql: q(sql)[0][0]  # noqa: E731
    matches = one("SELECT count(*) FROM matches")
    participants = one("SELECT count(*) FROM participants")
    lines = [
        f"{'Matches':<26} {matches:>7}",
        f"{'Participants':<26} {participants:>7}",
        f"{'Average players/match':<26} {participants / matches if matches else 0:>7.2f}",
        f"{'Unique players':<26} {one('SELECT count(DISTINCT puuid) FROM participants WHERE NOT is_bot'):>7}",
        f"{'Bot participants':<26} {one('SELECT count(*) FROM participants WHERE is_bot'):>7}",
    ]
    log = dict(q("SELECT status, count(*) FROM ingestion_log GROUP BY status"))
    lines.append(f"{'Rejected raw files':<26} {log.get('invalid', 0) + log.get('failed', 0):>7}")

    def section(title, rows, label=str):
        lines.extend(["", title] + [f"  {label(k):<24} {str(n):>10}" for k, n in rows])

    section("Sets", q("SELECT tft_set_number, count(*) FROM matches GROUP BY 1 ORDER BY 1"),
            lambda s: f"Set {s}")
    section("Patches", q("SELECT patch, count(*) FROM matches GROUP BY 1 ORDER BY 2 DESC"),
            lambda p: p or "unknown")
    section("Queues", q("SELECT queue_id, count(*) FROM matches GROUP BY 1 ORDER BY 2 DESC"),
            lambda qid: f"{QUEUE_NAMES.get(qid, 'unknown')} ({qid})")
    section("Game dates", q("SELECT 'first', min(game_datetime)::DATE FROM matches UNION ALL "
                            "SELECT 'last', max(game_datetime)::DATE FROM matches"))
    section(f"Placements ({STANDARD_PARTICIPANTS}-player matches)",
            q(f"""SELECT placement, count(*) FROM participants JOIN matches USING (match_id)
                  WHERE participant_count = {STANDARD_PARTICIPANTS} GROUP BY 1 ORDER BY 1"""))
    per = " UNION ALL ".join(
        f"SELECT '{label}', round((SELECT count(*) FROM {table}) / greatest(count(*), 1), 2) FROM participants"
        for label, table in (("units", "units"), ("items", "unit_items"), ("traits", "traits"),
                             ("augments", "augments")))
    section("Rows per participant", q(per))
    return "\n".join(lines)
