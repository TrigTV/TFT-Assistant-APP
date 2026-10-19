"""Check the TFT database is internally consistent and print what it contains.

    python scripts/validate_database.py

Runs the integrity checks (keys, orphans, counts, ingestion log, schema
version, raw files unchanged), then a distribution report. Exit code 0 means
every check passed.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.data import SchemaMismatch, TftDatabase  # noqa: E402
from services.data.integrity import report, run_checks  # noqa: E402

DB_PATH = ROOT / "storage/processed/tft.duckdb"


def main(argv=None, db_path: Path = DB_PATH, raw_root: Path = ROOT, out=sys.stdout) -> int:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
                            ).parse_args(argv)
    if not db_path.is_file():
        print(f"No database at {db_path}. Run scripts/build_database.py first.", file=out)
        return 2
    try:
        db = TftDatabase(db_path)
    except SchemaMismatch as e:
        print(e, file=out)
        return 2
    with db:
        results = run_checks(db, raw_root=raw_root)
        print("TFT DATABASE VALIDATION\n", file=out)
        for r in results:
            detail = "" if r.passed else f"  ({r.violations} violation{'s' if r.violations != 1 else ''})"
            print(f"{'PASS' if r.passed else 'FAIL'}  {r.name}{detail}", file=out)
        print("\n" + report(db), file=out)
    ok = all(r.passed for r in results)
    print(f"\n{'PASS' if ok else 'FAIL'}", file=out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
