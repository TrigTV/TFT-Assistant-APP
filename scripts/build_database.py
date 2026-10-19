"""Build or update the TFT database from the raw match archive (Milestone 3).

    python scripts/build_database.py --limit 20     # small first run
    python scripts/build_database.py                # everything not processed yet
    python scripts/build_database.py --rebuild      # delete the database and rebuild from raw

Reads storage/raw/riot/matches/, validates and normalizes each match not yet
processed, and writes it to storage/processed/tft.duckdb in its own
transaction. Then exports every table to storage/processed/parquet/.
Raw files are only read. Stopping mid-build is safe: run it again to continue.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.data import SchemaMismatch, TftDatabase, build_database  # noqa: E402

RAW = ROOT / "storage/raw/riot"
PROCESSED = ROOT / "storage/processed"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--limit", type=int, help="process at most this many new raw files")
    p.add_argument("--rebuild", action="store_true", help="delete the database first and rebuild from raw")
    p.add_argument("--no-parquet", action="store_true", help="skip the Parquet export")
    args = p.parse_args(argv)

    db_path = PROCESSED / "tft.duckdb"
    if args.rebuild:
        for f in (db_path, db_path.with_name(db_path.name + ".wal")):
            f.unlink(missing_ok=True)
    try:
        db = TftDatabase(db_path)
    except SchemaMismatch as e:
        print(e)
        return 2

    with db:
        try:
            stats = build_database(db, RAW, source_root=ROOT, limit=args.limit,
                                   progress=lambda m: print(m, flush=True))
        except KeyboardInterrupt:
            print("\nStopped. Every match written so far is complete; run again to continue.")
            return 130
        print("\n" + stats.summary(_shown(db_path)))
        if not args.no_parquet:
            paths = db.export_parquet(PROCESSED / "parquet")
            print(f"\nParquet: {_shown(paths[0].parent)} ({len(paths)} tables)")
    return 1 if stats.failed else 0


def _shown(path: Path) -> str:
    try:
        return Path(os.path.relpath(path, ROOT)).as_posix()
    except ValueError:
        return str(path)


if __name__ == "__main__":
    sys.exit(main())
