"""Single control receipts may separate otherwise paired ledger writes."""

import unittest

from joulewise.followup_blind import reduce_blind
from joulewise.followup_timing import project_timing
from tests.contracts.physical_followups.test_followup_blind import (
    INVALID, WALL, end_early, search,
)
from tests.contracts.physical_followups.test_followup_timing import PACIFIC, invented_series
from tests.contracts.physical_followups.test_followup_timing_blind import paired


def moved(pin, delta):
    return pin[0] + delta, pin[1]


def shifted(position, delta, *, successor=False):
    """Insert a gap before the indicated receipt. Reattach the resulting timing facts."""
    seal, days = invented_series(2 if successor else 1)
    windows = paired(days, seal)
    first = windows[0]
    if position in ("abort", "claim"):
        end_early(first, 6)
        if position == "claim":
            first["claimed"] = "d07"
            first["rows"][6]["disposition"] = "pending"
            first["terminal"] = moved(first["terminal"], 2)
    for i, (day, window) in enumerate(zip(days, windows, strict=True)):
        if i:
            window["prior"] = day["prior"] = day["edges"][0]["pin"] = first["terminal"]
        if i or position == "opening":
            window["opening"] += delta
            day["opening"] = moved(day["opening"], delta)
        if i or position in ("opening", "d01", "d04"):
            for row in window["rows"][3 if position == "d04" else 0:]:
                row["sequence"] += delta
        day["d01"]["pin"] = window["rows"][0]["sequence"], day["d01"]["pin"][1]
        terminal = moved(window["terminal"], delta)
        window["terminal"] = day["terminal"] = day["edges"][1]["pin"] = terminal

    projected = project_timing(seal, days, pacific=PACIFIC)
    for window, facts in zip(windows, projected, strict=True):
        assert facts["actual"] == window["scheduled"] and facts["clocks"] is not None
        window.update(facts)
    return seal, windows


class ReceiptSurplus(unittest.TestCase):
    POSITIONS = ("opening", "d01", "d04", "abort", "claim", "terminal")

    def test_positive_surplus_keeps_all_positions_and_stops(self):
        for position in self.POSITIONS:
            for delta in (1, 2):
                with self.subTest(position=position, delta=delta):
                    seal, windows = shifted(position, delta)
                    out = reduce_blind(seal, windows, pacific=PACIFIC)
                    count = 6 if position in ("abort", "claim") else 12
                    pending = int(position == "claim")
                    self.assertEqual(out["decision"], "PAUSE")
                    self.assertEqual(out["stops"], ("STOP-EVIDENCE",))
                    self.assertEqual(out["slots"], ("candidate",) * count + ("pending",) * pending
                                     + ("unused",) * (12 - count - pending) + ("pending",) * 24)
                    self.assertEqual(out["raw_valid"], count)
                    total = None if pending else count
                    self.assertEqual((out["usable"], out["supported"]), (total, total))
                    self.assertIsNone(out["retained"])

    def test_negative_gap_is_an_impossible_receipt_order(self):
        for position in self.POSITIONS:
            with self.subTest(position=position):
                seal, windows = shifted(position, -1)
                with self.assertRaisesRegex(ValueError, "^blind_input$") as caught:
                    reduce_blind(seal, windows, pacific=PACIFIC)
                self.assertIsNone(caught.exception.__cause__)
                self.assertIsNone(caught.exception.__context__)

    def test_trailing_control_is_next_prior(self):
        seal, windows = shifted("terminal", 1, successor=True)
        self.assertEqual(windows[1]["prior"][0], 453)
        out = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((out["decision"], out["stops"]), ("PAUSE", ("STOP-EVIDENCE",)))
        self.assertEqual(out["slots"], ("candidate",) * 24 + ("pending",) * 12)
        self.assertEqual((out["raw_valid"], out["usable"], out["supported"]), (24,) * 3)

    def test_odd_gap_does_not_hide_battery_or_independent_void(self):
        seal, windows = shifted("opening", 1)
        first = windows[0]
        first["battery"] = "battery_float_confounded"
        paused = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual(paused["decision"], "PAUSE")
        self.assertEqual(paused["stops"], ("STOP-BATTERY-FAIL", "STOP-EVIDENCE"))
        self.assertEqual((paused["raw_valid"], paused["usable"], paused["supported"]), (12, 0, 0))
        first["rows"][2].update(disposition=INVALID, capture=(WALL, 855_001), replay=None)
        first["clocks"] = ((0, 0), (1_000_000_000, 1_100_000_001))
        void = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual(void["decision"], "VOID")
        self.assertEqual(void["stops"], ("STOP-BATTERY-FAIL", "STOP-CLOCK-SLEEP", "STOP-EVIDENCE",
                                         "STOP-R9-RATIO", "STOP-WALL-CAPTURE"))
        self.assertEqual(void["slots"], ("candidate",) * 2 + (INVALID,) + ("candidate",) * 9
                         + ("pending",) * 24)
        self.assertEqual((void["raw_valid"], void["usable"], void["supported"]), (11, 0, 0))

    def test_finalized_surplus_preserves_breach_and_real_counts(self):
        seal, windows = shifted("terminal", 1)
        windows[0]["rows"][0].update(replay=search(cells=855_001))
        windows[0]["clocks"] = ((0, 0), (1_000_000_000, 1_100_000_001))
        void = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual(void["decision"], "VOID")
        self.assertEqual(void["stops"], ("STOP-CLOCK-SLEEP", "STOP-EVIDENCE", "STOP-R9-RATIO"))
        self.assertEqual((void["raw_valid"], void["usable"], void["supported"]), (12, 11, 11))
