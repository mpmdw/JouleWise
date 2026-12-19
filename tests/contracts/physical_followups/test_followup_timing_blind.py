"""Synthetic producer-to-reducer cases. No permission, importer or real evidence."""

import unittest

from joulewise.followup_blind import reduce_blind
from joulewise.followup_timing import project_timing
from tests.contracts.physical_followups.test_followup_blind import (
    INVALID, WALL, counts, series,
)
from tests.contracts.physical_followups.test_followup_timing import (
    PACIFIC, digest, invented_series,
)


def paired(days, seal):
    """Use one roster and one ordered set of synthetic physical receipt pins."""
    _, windows = series(len(days))
    projections = project_timing(seal, days, pacific=PACIFIC)
    for day, window, fields in zip(days, windows, projections, strict=True):
        window.update(registration=day["registration"], session=day["session"],
                      prior=day["prior"], opening=day["opening"][0],
                      terminal=day["terminal"], **fields)
        for row, key in zip(window["rows"], day["attempts"], strict=True):
            row.update(attempt=key, content=digest("content-" + key))
        assert window["rows"][0]["sequence"] == day["d01"]["pin"][0]
        assert window["rows"][-1]["sequence"] == day["terminal"][0]
    return windows


class TimingBlind(unittest.TestCase):
    def test_clock_boundaries_and_calendar_round_trip(self):
        seal, days = invented_series()
        windows = paired(days, seal)
        for n, expected in enumerate(("BEFORE_W1", "AFTER_W1", "AFTER_W2", "BLIND_CLOSE")):
            decision = reduce_blind(seal, windows[:n], pacific=PACIFIC)
            self.assertEqual(decision["decision"], expected)
            self.assertEqual(decision["retained"], 36 if n == 3 else None)
            self.assertEqual(decision["stops"], ())
        # Meet both floors exactly with an ordinary-invalid first capture.
        for window, usable, supported in zip(windows, (6, 1, 12), (6, 6, 12), strict=True):
            counts(window, usable, supported)
        rows = windows[0]["rows"]
        rows[0]["disposition"], rows[6]["disposition"] = INVALID, "valid"
        rows[0]["replay"], rows[6]["replay"] = rows[6]["replay"], rows[0]["replay"]
        result = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((result["decision"], result["retained"], result["supported"]),
                         ("BLIND_CLOSE", 19, 24))
        self.assertEqual(result["slots"][0], INVALID)

    def test_repeated_same_boot_interval_cannot_close(self):
        seal, days = invented_series()
        for day in days[1:]:
            day["boot"] = days[0]["boot"]
            for edge in day["edges"]:
                edge["boot"] = day["boot"]
        windows = paired(days, seal)
        result = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((result["decision"], result["retained"]), ("PAUSE", None))
        self.assertIn("STOP-EVIDENCE", result["stops"])

    def test_missing_or_conflicting_stamp_cannot_be_repaired_by_other_days(self):
        for failure in ("stamp", "reused", "missing", "sleep"):
            with self.subTest(failure=failure):
                seal, days = invented_series()
                if failure == "stamp":
                    days[0]["d01"]["proof"]["sampling_started_epoch_s"] = "1"
                elif failure == "reused":
                    seq, _ = days[2]["d01"]["pin"]
                    days[2]["d01"]["pin"] = (seq, days[0]["d01"]["pin"][1])
                elif failure == "missing":
                    days[0]["edges"] = days[0]["edges"][:1]
                else:
                    days[0]["edges"][1]["monotonic_raw_ns"] += 100_000_001
                windows = paired(days, seal)
                result = reduce_blind(seal, windows, pacific=PACIFIC)
                self.assertEqual(result["decision"], "PAUSE")
                self.assertIsNone(result["retained"])
                self.assertIn("STOP-EVIDENCE", result["stops"])
                if failure == "sleep":
                    self.assertIn("STOP-CLOCK-SLEEP", result["stops"])
                windows[-1]["rows"][-1]["capture"] = (WALL, 1)
                adverse = reduce_blind(seal, windows, pacific=PACIFIC)
                self.assertEqual(adverse["decision"], "VOID")
                self.assertIn("STOP-WALL-CAPTURE", adverse["stops"])

    def test_unrepresentable_instant_never_swallows_bound_void(self):
        for text in ("9999-12-31T23:59:59-08:00", "0001-01-01T00:00:00+00:00"):
            with self.subTest(text=text):
                seal, windows = series(2)
                windows[0]["actual"] = text
                with self.assertRaisesRegex(ValueError, "^blind_input$") as caught:
                    reduce_blind(seal, windows, pacific=PACIFIC)
                self.assertIsNone(caught.exception.__context__)
                windows[1]["rows"][1].update(capture=(WALL, 855_001))
                verdict = reduce_blind(seal, windows, pacific=PACIFIC)
                self.assertEqual(verdict["decision"], "VOID")
                self.assertEqual(verdict["stops"],
                                 ("STOP-EVIDENCE", "STOP-R9-RATIO", "STOP-WALL-CAPTURE"))
                self.assertEqual(verdict["slots"], ("unresolved",) * 24 + ("pending",) * 12)
                self.assertIsNone(verdict["raw_valid"])

    def test_unrepresentable_future_date_rejects_before_the_first_slot(self):
        seal, _ = series(0)
        seal["roster"][-1].update(date="9999-12-31", scheduled="9999-12-31T23:00:00-08:00")
        with self.assertRaisesRegex(ValueError, "^blind_input$") as caught:
            reduce_blind(seal, (), pacific=PACIFIC)
        self.assertIsNone(caught.exception.__context__)
