import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from services.patches.calendar import CalendarError, PatchCalendar, PatchRow, load_calendar

HEADER = "patch,client_version,released_on,source,drop_evidence,label_confidence\n"


def row(patch, released, client="16.0"):
    return PatchRow(patch, client, released, "Patch notes (placeholder)", "", "inferred")


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


CAL = PatchCalendar([row("18.3", date(2026, 9, 23), "16.19"), row("18.4", date(2026, 10, 7), "16.20")])


class AssignTests(unittest.TestCase):
    def test_goes_live_at_midnight_pacific(self):
        # 2026-10-07 00:00 PDT is 07:00 UTC.
        self.assertEqual(CAL.assign(utc(2026, 10, 7, 6, 59)).patch, "18.3")
        self.assertEqual(CAL.assign(utc(2026, 10, 7, 7, 0)).patch, "18.4")

    def test_first_day_is_boundary(self):
        self.assertEqual(CAL.assign(utc(2026, 10, 7, 12)).confidence, "boundary")
        self.assertEqual(CAL.assign(utc(2026, 10, 8, 7, 0)).confidence, "normal")

    def test_carries_client_version(self):
        self.assertEqual(CAL.assign(utc(2026, 10, 1)).client_version, "16.19")

    def test_never_guesses_outside_the_calendar(self):
        before = CAL.assign(utc(2026, 9, 1))
        self.assertEqual((before.patch, before.confidence, before.reason), (None, "none", "before_calendar"))
        after = CAL.assign(utc(2026, 10, 22))
        self.assertEqual((after.patch, after.reason), (None, "after_calendar"))
        self.assertEqual(CAL.assign(utc(2026, 10, 20)).patch, "18.4")

    def test_naive_times_are_utc(self):
        self.assertEqual(CAL.assign(datetime(2026, 10, 7, 7, 0)).patch, "18.4")

    def test_rejects_bad_calendars(self):
        with self.assertRaises(CalendarError):
            PatchCalendar([])
        with self.assertRaises(CalendarError):
            PatchCalendar([row("18.3", date(2026, 9, 23)), row("18.4", date(2026, 9, 23))])
        with self.assertRaises(CalendarError):
            PatchCalendar([row("18.3", date(2026, 9, 23)), row("18.3", date(2026, 10, 7))])


class LoadTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cal.csv"
            p.write_text(text, encoding="utf-8")
            return load_calendar(p)

    def test_loads_the_checked_in_calendar(self):
        cal = load_calendar()
        self.assertEqual([r.patch for r in cal.rows], ["18.2", "18.3", "18.4", "18.5", "18.6", "18.7", "19.1", "19.2"])
        self.assertTrue(all(r.released_on.weekday() in (1, 2, 3) for r in cal.rows))   # Riot: Tuesday to Thursday

    def test_rejects_bad_rows(self):
        cases = {
            "patch,released_on\n18.4,2026-10-07\n": "missing columns",
            HEADER + "18.4,16.20,2026-10-07,,,inferred\n": "source are required",
            HEADER + "18.4,16.20,10/07/2026,x,,inferred\n": "YYYY-MM-DD",
            HEADER + "18.4,16.20,2026-10-07,x,,maybe\n": "confirmed or inferred",
        }
        for text, message in cases.items():
            with self.subTest(message=message), self.assertRaisesRegex(CalendarError, message):
                self.load(text)
