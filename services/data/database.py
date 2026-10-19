"""The DuckDB database: tables, schema version, transactional writes, Parquet export.

Each match is written in one transaction together with its ingestion_log row:
either the match and every child row land, or none of them do.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from .normalizer import NormalizedMatch
from .schema import ALL_TABLES, DATASET_INFO, INGESTION_LOG, MATCH_TABLES, SCHEMA_VERSION, SOURCE, TABLES


def utc_now() -> datetime:
    """Naive UTC, matching the TIMESTAMP columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SchemaMismatch(RuntimeError):
    """The database was built with a different schema version than this code."""


class TftDatabase:
    def __init__(self, path: str | os.PathLike = "storage/processed/tft.duckdb", *, now=utc_now):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._now = now
        self.con = duckdb.connect(str(self.path))
        self._init_schema()

    def close(self) -> None:
        self.con.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # --- schema --------------------------------------------------------------------

    def _init_schema(self) -> None:
        for table in ALL_TABLES:
            self.con.execute(table.create_sql())
        row = self.con.execute("SELECT schema_version FROM dataset_info WHERE id = 1").fetchone()
        if row is None:
            now = self._now()
            self._insert(DATASET_INFO.name, [{"id": 1, "schema_version": SCHEMA_VERSION, "created_at": now,
                                             "last_updated_at": now, "source": SOURCE}])
        elif row[0] != SCHEMA_VERSION:
            raise SchemaMismatch(f"{self.path} was built with schema version {row[0]}; this code writes "
                                 f"version {SCHEMA_VERSION}. Rebuild it from the raw archive (--rebuild).")

    @property
    def schema_version(self) -> int:
        return self.con.execute("SELECT schema_version FROM dataset_info WHERE id = 1").fetchone()[0]

    # --- reads -------------------------------------------------------------------------

    def ingested(self) -> dict[str, tuple[str, int, str]]:
        """match_id -> (raw_sha256, schema_version, status) for every raw file already processed."""
        return {mid: (sha, ver, status) for mid, sha, ver, status in self.con.execute(
            "SELECT match_id, raw_sha256, schema_version, status FROM ingestion_log").fetchall()}

    def counts(self) -> dict[str, int]:
        return {t.name: self.con.execute(f"SELECT count(*) FROM {t.name}").fetchone()[0]
                for t in (*MATCH_TABLES, INGESTION_LOG)}

    # --- writes --------------------------------------------------------------------------

    def write_match(self, normalized: NormalizedMatch, log: dict) -> None:
        """Insert one match and its log row atomically, replacing any earlier version of it."""
        mid = normalized.match["match_id"]
        self._transaction(lambda: (
            self._delete_match(mid),
            [self._insert(table, rows) for table, rows in normalized.rows().items()],
            self._insert(INGESTION_LOG.name, [log]),
        ))

    def write_log(self, log: dict) -> None:
        """Record a raw file that was not inserted (invalid or failed), removing any older copy of it."""
        self._transaction(lambda: (self._delete_match(log["match_id"]), self._insert(INGESTION_LOG.name, [log])))

    def replace_tables(self, rows_by_table: dict[str, list[dict]]) -> None:
        """Replace the full contents of derived tables in one transaction."""
        self._transaction(lambda: [(self.con.execute(f"DELETE FROM {name}"), self._insert(name, rows))
                                   for name, rows in rows_by_table.items()])

    def touch(self) -> None:
        self.con.execute("UPDATE dataset_info SET last_updated_at = ? WHERE id = 1", [self._now()])

    def _transaction(self, fn) -> None:
        self.con.execute("BEGIN TRANSACTION")
        try:
            fn()
        except BaseException:
            self.con.execute("ROLLBACK")
            raise
        self.con.execute("COMMIT")

    def _delete_match(self, match_id: str) -> None:
        for table in (*reversed(MATCH_TABLES), INGESTION_LOG):
            self.con.execute(f"DELETE FROM {table.name} WHERE match_id = ?", [match_id])

    def _insert(self, table: str, rows: list[dict]) -> None:
        """One multi-row INSERT per table; far faster in DuckDB than executemany."""
        if not rows:
            return
        cols = TABLES[table].column_names
        placeholders = "(" + ", ".join("?" * len(cols)) + ")"
        for start in range(0, len(rows), 500):
            chunk = rows[start:start + 500]
            sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES " + ", ".join([placeholders] * len(chunk))
            self.con.execute(sql, [row[c] for row in chunk for c in cols])

    # --- export --------------------------------------------------------------------------

    def export_parquet(self, out_dir: str | os.PathLike) -> list[Path]:
        """Write every match table to <out_dir>/<table>.parquet, ordered by key for stable output."""
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        paths = []
        for table in MATCH_TABLES:
            path = out / f"{table.name}.parquet"
            target = str(path).replace("'", "''")
            self.con.execute(f"COPY (SELECT * FROM {table.name} ORDER BY {', '.join(table.primary_key)}) "
                             f"TO '{target}' (FORMAT parquet)")
            paths.append(path)
        return paths
