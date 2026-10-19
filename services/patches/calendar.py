"""Assign a TFT patch to a match from its start time.

Riot's match records carry no usable patch ("TFT Unreal Version ?.?.?.?"), so
the patch comes from data/patch_calendar.csv: one row per patch, released on a
date (usually a Wednesday). A patch is taken to go live at 00:00 Pacific on
its release date. Regional rollout and maintenance make the first hours
uncertain, so matches within BOUNDARY of a release are marked "boundary".

A match is never given a guessed patch: before the first row, or more than
MAX_PATCH_LENGTH after the latest release (a newer patch has probably shipped
but isn't in the calendar yet), the patch is None with a reason.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
BOUNDARY = timedelta(hours=24)
MAX_PATCH_LENGTH = timedelta(days=14)   # Riot's usual two-week cadence
REQUIRED_COLUMNS = ("patch", "client_version", "released_on", "source", "drop_evidence", "label_confidence")
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "patch_calendar.csv"


class CalendarError(ValueError):
    pass


@dataclass(frozen=True)
class PatchRow:
    patch: str                # TFT patch label, e.g. "18.4"
    client_version: str       # game client / CommunityDragon folder, e.g. "16.20"
    released_on: date         # Pacific date the patch went live
    source: str               # where the date came from
    drop_evidence: str        # maintenance notice, server downtime, etc.; may be empty
    label_confidence: str     # "confirmed" or "inferred"

    @property
    def starts_utc(self) -> datetime:
        return datetime.combine(self.released_on, time(0), PACIFIC).astimezone(timezone.utc)


@dataclass(frozen=True)
class PatchAssignment:
    patch: str | None
    client_version: str | None
    confidence: str           # normal | boundary | none
    reason: str | None = None


class PatchCalendar:
    def __init__(self, rows: list[PatchRow]):
        if not rows:
            raise CalendarError("Patch calendar has no rows")
        self.rows = sorted(rows, key=lambda r: r.released_on)
        for a, b in zip(self.rows, self.rows[1:]):
            if a.released_on == b.released_on:
                raise CalendarError(f"Patches {a.patch} and {b.patch} share a release date")
        if len({r.patch for r in rows}) != len(rows):
            raise CalendarError("Patch labels must be unique")

    def assign(self, started_at: datetime) -> PatchAssignment:
        """Patch for a match that started at `started_at` (naive values are UTC)."""
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        current = None
        for row in self.rows:
            if row.starts_utc <= started_at:
                current = row
        if current is None:
            return PatchAssignment(None, None, "none", "before_calendar")
        if current is self.rows[-1] and started_at - current.starts_utc > MAX_PATCH_LENGTH:
            return PatchAssignment(None, None, "none", "after_calendar")
        confidence = "boundary" if started_at - current.starts_utc < BOUNDARY else "normal"
        return PatchAssignment(current.patch, current.client_version, confidence)


def load_calendar(path: Path = DEFAULT_PATH) -> PatchCalendar:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise CalendarError(f"{path.name} is missing columns: {', '.join(missing)}")
        rows = []
        for n, r in enumerate(reader, start=2):
            if not r["patch"].strip() or not r["source"].strip():
                raise CalendarError(f"{path.name} line {n}: patch and source are required")
            if r["label_confidence"] not in ("confirmed", "inferred"):
                raise CalendarError(f"{path.name} line {n}: label_confidence must be confirmed or inferred")
            try:
                released = date.fromisoformat(r["released_on"])
            except ValueError:
                raise CalendarError(f"{path.name} line {n}: released_on must be YYYY-MM-DD") from None
            rows.append(PatchRow(r["patch"].strip(), r["client_version"].strip(), released,
                                 r["source"].strip(), r["drop_evidence"].strip(), r["label_confidence"]))
    return PatchCalendar(rows)
