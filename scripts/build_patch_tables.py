"""Fill the patch tables of the TFT database and print name coverage.

    python scripts/fetch_patch_data.py    # first, once per new patch
    python scripts/build_patch_tables.py

Replaces patches, match_patch, ref_units, ref_items and ref_traits from
data/patch_calendar.csv and storage/raw/cdragon/. Match tables are untouched.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.data import SchemaMismatch, TftDatabase  # noqa: E402
from services.patches import load_calendar  # noqa: E402
from services.patches.build import build_patch_tables  # noqa: E402

DB_PATH = ROOT / "storage/processed/tft.duckdb"
CDRAGON_ROOT = ROOT / "storage/raw/cdragon"


def main(argv=None, db_path: Path = DB_PATH, cdragon_root: Path = CDRAGON_ROOT, out=sys.stdout) -> int:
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
        report = build_patch_tables(db, load_calendar(), cdragon_root)
    print("\n".join(report.lines()), file=out)
    return 1 if report.missing_files else 0


if __name__ == "__main__":
    sys.exit(main())
