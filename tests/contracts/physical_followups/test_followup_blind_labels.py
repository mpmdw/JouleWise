"""Blind inventory and independent stops on synthetic final rows."""

import unittest
from zoneinfo import ZoneInfo

from joulewise.followup_blind import reduce_blind
from tests.contracts.physical_followups.test_followup_blind import (
    CELL, CLUSTER, FRAME, INVALID, METHOD, WALL, ZONE, clock_failure, search, series,
)

BUDGET = 1_710_000
BYPASS = ("invalid_anchor_bypass", 0)
UNRESOLVED = "clock_anchor_unresolved"
BAD_ANCHOR = (METHOD, "bounded", False, None, None)


def timeout(cells):
    return search(trigger=WALL, cells=cells, failed=True, all_detected=False, fits=())


class BlindLabels(unittest.TestCase):
    def check_row(self, decision, stops, label, **changes):
        seal, windows = series(1)
        windows[0]["rows"][0].update(changes)
        result = reduce_blind(seal, windows, pacific=ZoneInfo(ZONE))
        self.assertEqual(result["decision"], decision)
        self.assertEqual(result["stops"], tuple(sorted(stops)))
        self.assertEqual(result["slots"], (label,) + ("candidate",) * 11 + ("pending",) * 24)
        self.assertEqual(result["raw_valid"], 12 if label in ("candidate", "unresolved") else 11)
        self.assertIsNone(result["retained"])
        return result["usable"], result["supported"]

    def test_validity_adds_evidence_to_a_failed_wall_replay(self):
        for cells, decision, extra in (
            (855_000, "PAUSE", ()),
            (855_001, "VOID", ("STOP-R9-RATIO",)),
        ):
            with self.subTest(cells=cells, disposition="valid"):
                counts = self.check_row(decision, ("STOP-EVIDENCE", "STOP-WALL-REPLAY", *extra),
                                        "candidate", replay=timeout(cells))
                self.assertEqual(counts, (None, None))
            with self.subTest(cells=cells, disposition=INVALID):
                counts = self.check_row(decision, ("STOP-WALL-REPLAY", *extra), INVALID,
                                        disposition=INVALID, replay=timeout(cells))
                self.assertEqual(counts, (11, None))

    def test_replay_timeout_requires_affirmative_exclusion_of_original_timeout(self):
        self.check_row("PAUSE", ("STOP-EVIDENCE",), INVALID, disposition=INVALID,
                       capture=None, replay=timeout(0))
        self.check_row("VOID", ("STOP-WALL-CAPTURE",), INVALID, disposition=INVALID,
                       capture=(WALL, 0), replay=timeout(0))

    def test_unknown_recording_with_proved_frame_failure(self):
        for elapsed, stop in (
            ((), "STOP-R9-FRAME"),
            ((FRAME,), "STOP-R9-FRAME"),
            ((1, 150_000_001), "STOP-CANDIDATE-FRAME"),
            ((1, 150_000_000, 150_000_001), "STOP-CANDIDATE-FRAME"),
            ((1, 99_999_999, 100_000_000), "STOP-CANDIDATE-FRAME"),
        ):
            with self.subTest(elapsed=elapsed):
                counts = self.check_row("PAUSE", ("STOP-EVIDENCE", stop), "unresolved",
                                        recording=None, elapsed_ns=elapsed)
                self.assertEqual(counts, (None, None))

    def test_candidate_remains_visible_without_proof_of_clock_or_frame_failure(self):
        for elapsed in (None, (1, 100_000_000), (1, 150_000_000)):
            with self.subTest(elapsed=elapsed):
                counts = self.check_row("PAUSE", ("STOP-EVIDENCE",), "candidate",
                                        recording=None, elapsed_ns=elapsed)
                self.assertEqual(counts, (None, None))
        absent = dict(elapsed_ns=None, anchor=None, capture=None, replay=None)
        self.assertEqual(self.check_row("PAUSE", ("STOP-EVIDENCE",), "candidate",
                                        recording=None, **absent), (None, None))
        self.assertEqual(self.check_row("PAUSE", ("STOP-EVIDENCE",), "candidate",
                                        recording=False, **absent), (11, 11))
        self.assertEqual(self.check_row("AFTER_W1", (), INVALID, disposition=INVALID,
                                        recording=False, **absent), (11, 11))
        # A known recording with a slow frame still has a visible candidate.
        self.assertEqual(self.check_row("PAUSE", ("STOP-CANDIDATE-FRAME",), "candidate",
                                        elapsed_ns=(1, 150_000_001)), (11, 11))

    def test_unknown_recording_preserves_invalid_dispositions(self):
        for disposition in (INVALID, "systematic-invalid", "abandoned"):
            for elapsed, extra in (((1,), ("STOP-R9-FRAME",)), ((1, 150_000_001), ())):
                with self.subTest(disposition=disposition, elapsed=elapsed):
                    counts = self.check_row("PAUSE", ("STOP-EVIDENCE", *extra), disposition,
                                            disposition=disposition, recording=None, elapsed_ns=elapsed)
                    self.assertEqual(counts, (11, None))

    def test_unknown_recording_with_independent_anchor_proof(self):
        for anchor, extra in (
            ((METHOD, "unknown", False, UNRESOLVED, CLUSTER[0]), ()),
            ((METHOD, "unknown", False, UNRESOLVED, "clock_rate_limit_exceeded"),
             ("STOP-CLOCK-EXTREME",)),
        ):
            with self.subTest(anchor=anchor):
                counts = self.check_row("PAUSE", ("STOP-EVIDENCE", *extra), "unresolved",
                                        recording=None, elapsed_ns=None, anchor=anchor,
                                        capture=BYPASS, replay=UNRESOLVED)
                self.assertEqual(counts, (None, None))
        self.check_row("PAUSE", ("STOP-CLOCK-EXTREME", "STOP-EVIDENCE"), "unresolved",
                       recording=None, anchor=BAD_ANCHOR)

    def test_unknown_recording_preserves_triggers_without_a_frame_or_anchor_failure(self):
        for changes, stops in (
            (dict(capture=(WALL, 0)), ("STOP-WALL-CAPTURE",)),
            (dict(replay=search(trigger=CELL, cells=BUDGET, all_detected=False, fits=())),
             ("STOP-R9-CELL", "STOP-R9-RATIO")),
        ):
            with self.subTest(phase=next(iter(changes))):
                totals = self.check_row("VOID", ("STOP-EVIDENCE", *stops), "candidate",
                                        recording=None, **changes)
                self.assertEqual(totals, (None, None))

    def test_cell_trigger_and_failed_flag_are_disjoint(self):
        for failed, extra in ((False, ()), (True, ("STOP-EVIDENCE",))):
            with self.subTest(failed=failed):
                replay = search(trigger=CELL, cells=BUDGET, failed=failed, all_detected=False, fits=())
                self.check_row("VOID", ("STOP-R9-CELL", "STOP-R9-RATIO", *extra), INVALID,
                               disposition=INVALID, replay=replay)

    def test_wall_must_precede_cell_exhaustion_in_either_search(self):
        for cells, extra in (
            (BUDGET - 1, ()),
            (BUDGET, ("STOP-EVIDENCE",)),
            (BUDGET + 1, ("STOP-EVIDENCE",)),
        ):
            with self.subTest(cells=cells, phase="capture"):
                self.check_row("VOID", ("STOP-R9-RATIO", "STOP-WALL-CAPTURE", *extra), INVALID,
                               disposition=INVALID, capture=(WALL, cells))
            with self.subTest(cells=cells, phase="replay"):
                self.check_row("VOID", ("STOP-R9-RATIO", "STOP-WALL-REPLAY", *extra), INVALID,
                               disposition=INVALID, replay=timeout(cells))

    def test_last_cell_may_finish_the_search_without_a_trigger(self):
        for cells, extra in ((BUDGET, ()), (BUDGET + 1, ("STOP-EVIDENCE",))):
            with self.subTest(cells=cells):
                self.check_row("VOID", ("STOP-R9-RATIO", *extra), INVALID,
                               disposition=INVALID, replay=search(cells=cells))

    def test_capture_and_replay_agreement_is_independent_of_bad_anchor(self):
        for anchor in (None, BAD_ANCHOR):
            for capture, replay, extra in (
                ("no_projection", search(), ()),
                (BYPASS, UNRESOLVED, ()),
                (BYPASS, search(), ("STOP-EVIDENCE",)),
                ("no_projection", UNRESOLVED, ("STOP-EVIDENCE",)),
            ):
                with self.subTest(anchor=anchor, capture=capture, unresolved=replay == UNRESOLVED):
                    counts = self.check_row("PAUSE", ("STOP-CLOCK-EXTREME", *extra), INVALID,
                                            disposition=INVALID, anchor=anchor,
                                            capture=capture, replay=replay)
                    self.assertEqual(counts, (11, None))

    def test_absent_recording_cannot_supply_a_trigger_for_another_row(self):
        seal, windows = series(1)
        absent, other = windows[0]["rows"][:2]
        absent.update(disposition=INVALID, recording=False, elapsed_ns=None, anchor=None,
                      capture=(WALL, 0), replay=None)
        with self.assertRaisesRegex(ValueError, "^blind_input$"):
            reduce_blind(seal, windows, pacific=ZoneInfo(ZONE))
        other.update(recording=None, replay=search(cells=855_001))
        result = reduce_blind(seal, windows, pacific=ZoneInfo(ZONE))
        self.assertEqual(result, dict(decision="VOID", stops=("STOP-EVIDENCE", "STOP-R9-RATIO"),
                                      raw_valid=None, usable=None, supported=None, retained=None,
                                      slots=("unresolved",) * 12 + ("pending",) * 24))

    def test_independent_stops_survive_on_an_adverse_day(self):
        seal, windows = series(1)
        day = windows[0]
        day.update(battery="battery_float_confounded", clocks=((0, 0), (1, 100_000_002)))
        rows = day["rows"]
        rows[0].update(recording=None, elapsed_ns=(1, 150_000_001), capture=(WALL, 0))
        rows[1].update(recording=None, elapsed_ns=(), replay=timeout(0))
        rows[2].update(disposition=INVALID, anchor=None, elapsed_ns=(1, 150_000_001),
                       replay=search(trigger=CELL, cells=BUDGET, all_detected=False, fits=()))
        for row, detail in zip(rows[3:6], CLUSTER[:3]):
            clock_failure(row, detail)
        result = reduce_blind(seal, windows, pacific=ZoneInfo(ZONE))
        self.assertEqual(result["decision"], "VOID")
        self.assertEqual(result["stops"], (
            "STOP-BATTERY-FAIL", "STOP-CADENCE-CLUSTER", "STOP-CANDIDATE-FRAME",
            "STOP-CLOCK-CLUSTER", "STOP-CLOCK-EXTREME", "STOP-CLOCK-SLEEP",
            "STOP-EVIDENCE", "STOP-R9-CELL", "STOP-R9-FRAME", "STOP-R9-RATIO",
            "STOP-WALL-CAPTURE", "STOP-WALL-REPLAY",
        ))
        self.assertEqual(result["slots"], ("unresolved",) * 2 + (INVALID,) * 4
                         + ("candidate",) * 6 + ("pending",) * 24)
        self.assertEqual((result["raw_valid"], result["usable"], result["supported"],
                          result["retained"]), (8, 0, 0, None))

    def test_known_totals_preserve_floors_and_day_cadence_alongside_void(self):
        seal, windows = series()
        for day in windows:
            # Seven slow ordinary-invalid recordings still enter the daily median.
            for row in day["rows"][5:]:
                row.update(disposition=INVALID, elapsed_ns=(1, 150_000_001))
        windows[0]["rows"][-1].update(replay=search(cells=855_001))
        result = reduce_blind(seal, windows, pacific=ZoneInfo(ZONE))
        self.assertEqual(result["decision"], "VOID")
        self.assertEqual(result["stops"], (
            "STOP-CADENCE", "STOP-CADENCE-CLUSTER", "STOP-EVIDENCE", "STOP-FUTILITY",
            "STOP-MEMBERS", "STOP-R9-RATIO", "STOP-SUPPORT",
        ))
        self.assertEqual(result["slots"], (("candidate",) * 5 + (INVALID,) * 7) * 3)
        self.assertEqual((result["raw_valid"], result["usable"], result["supported"],
                          result["retained"]), (15, 15, 15, None))
