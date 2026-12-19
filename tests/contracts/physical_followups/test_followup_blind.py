"""Tier 2 contract. All identities, dates, timings and outcomes are invented."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
from io import StringIO
import unittest
from zoneinfo import ZoneInfo

ZONE = "America/Los_Angeles"
METHOD = "powermetrics_native_second_rate_aware_set_membership_v1"
CLUSTER = (
    "affine_clock_fit_empty", "rate_aware_native_set_empty", "affine_clock_residual_exceeded",
    "admissible_interval_empty", "first_parse_lag_exceeded", "effective_clock_anchor_bound_exceeded",
)
EXTREME = (
    "wall_minus_monotonic_span_exceeded", "wall_minus_monotonic_rate_exceeded",
    "clock_rate_limit_exceeded", "clock_fit_unbounded", "clock_stamp_unavailable",
    "clock_stamp_invalid", "clock_fit_span_insufficient", "native_timestamps_non_monotone",
    "native_rollover_anomalous", "no_native_second_rollover", "native_records_unavailable",
    "native_exact_inputs_unavailable", "native_label_not_whole_second", "native_record_malformed",
    "native_record_not_delta_aggregate", "native_energy_counter_unavailable",
    "native_energy_power_inconsistent", "numeric_padding_insufficient",
)
WRAPPERS = ("anchor_method_not_v3", "clock_anchor_not_marked_resolved", "clock_anchor_unresolved")
DATES = ("2031-03-08", "2031-03-09", "2031-03-11")
INVALID = "ordinary-invalid"
WALL = "wall_deadline"
CELL = "evaluated_cell_budget"
FRAME = 125_000_000


def digest(label):
    return sha256(label.encode()).hexdigest()


def search(**changes):
    fields = dict(trigger=None, cells=1, failed=False, all_detected=True, fits=(True,) * 59)
    return {**fields, **changes}


def series(n=3):
    roster = tuple(dict(session=f"private-{i}", date=day,
                        scheduled=day+"T08:00:00"+("-08:00" if i == 0 else "-07:00"),
                        attempts=tuple(f"private-{i}-{j}" for j in range(12)))
                   for i, day in enumerate(DATES))
    seal = dict(registration=digest("private"), build="25G429", zone=ZONE,
                base=(402, digest("prefix")), roster=roster)
    prior = seal["base"]
    windows = []
    for i, plan in enumerate(roster[:n]):
        opening = prior[0] + 2
        terminal = (opening + 48, digest(plan["session"]))
        rows = tuple(dict(slot=f"d{j:02d}", attempt=key, sequence=opening + 4*j,
                          content=digest(key), disposition="valid", recording=True,
                          elapsed_ns=(400_000_000, FRAME, FRAME), anchor=(METHOD, "bounded", True, None, None),
                          capture="no_projection", replay=search())
                     for j, key in enumerate(plan["attempts"], 1))
        start = plan["date"] + "T08:00:00" + ("-08:00" if i == 0 else "-07:00")
        windows.append(dict(registration=seal["registration"], session=plan["session"],
                            prior=prior, opening=opening, terminal=terminal, state="finalized",
                            abort_reason=None, claimed=None,
                            scheduled=start, actual=start, battery="pass", rows=rows,
                            clocks=((0, 5), (8_000_000_000_000, 8_000_000_000_005))))
        prior = terminal
    return seal, tuple(windows)


def counts(window, usable, supported):
    """A spurious plateau with all pulses detected can support the cap test."""
    assert 0 <= usable <= supported <= 12
    for row in window["rows"][usable:]:
        row.update(disposition=INVALID)
    for row in window["rows"][supported:]:
        row.update(replay=search(all_detected=False, fits=(True,) * 58 + (False,)))


def clock_failure(row, detail):
    row.update(disposition=INVALID,
               anchor=(METHOD, "unknown", False, "clock_anchor_unresolved", detail),
               capture=("invalid_anchor_bypass", 0), replay="clock_anchor_unresolved")


def end_early(window, n, state="window_exhausted"):
    rows = window["rows"]
    suffix = "pending" if state == "open" else "unused"
    window.update(state="open" if state == "open" else "aborted",
                  abort_reason=None if state == "open" else state,
                  rows=rows[:n] + tuple(dict(slot=r["slot"], attempt=r["attempt"],
                                             disposition=suffix) for r in rows[n:]),
                  terminal=None if state == "open" else
                  (window["opening"] + 4*n + 2, digest("abort")))
    if not n:
        window.update(actual=None, battery=None)
    if state == "open":
        window.update(battery=None)


class BlindContract(unittest.TestCase):
    def setUp(self):
        self.pacific = ZoneInfo("America/Los_Angeles")
        try:
            self.reduce = import_module("joulewise.followup_blind").reduce_blind
        except ModuleNotFoundError as exc:
            if exc.name not in {"joulewise", "joulewise.followup_blind"}:
                raise
            self.fail("missing import-only blind reducer")

    def check(self, pair, decision, *required, **expected):
        before = deepcopy(pair)
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            result = self.reduce(*pair, pacific=self.pacific)
            self.assertEqual(result, self.reduce(*pair, pacific=self.pacific))
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(pair, before)
        self.assertIs(type(result), dict)
        self.assertEqual(set(result), {"decision", "stops", "slots", "raw_valid",
                                       "supported", "usable", "retained"})
        self.assertEqual(result["decision"], decision)
        self.assertIs(type(result["slots"]), tuple)
        self.assertIs(type(result["stops"]), tuple)
        self.assertEqual(len(result["slots"]), 36)
        self.assertLessEqual(set(result["slots"]), {"pending", "unused", INVALID, "systematic-invalid",
                                                      "abandoned",
                                                      "candidate", "retained", "unresolved"})
        self.assertEqual(result["stops"], tuple(sorted(set(result["stops"]))))
        self.assertLessEqual(set(required), set(result["stops"]))
        if decision not in {"PAUSE", "VOID"}:
            self.assertEqual(result["stops"], ())
        if decision != "BLIND_CLOSE":
            self.assertIsNone(result["retained"])
            self.assertNotIn("retained", result["slots"])
        for key, value in expected.items():
            self.assertIs(type(result[key]), type(value))
            self.assertEqual(result[key], value, key)
        self.assertFalse(set(result["stops"]) - {
            "STOP-EVIDENCE", "STOP-R9-CELL", "STOP-R9-RATIO", "STOP-WALL-CAPTURE",
            "STOP-WALL-REPLAY", "STOP-BATTERY-FAIL", "STOP-R9-FRAME", "STOP-CADENCE",
            "STOP-CADENCE-CLUSTER", "STOP-CANDIDATE-FRAME", "STOP-CLOCK-SLEEP",
            "STOP-CLOCK-CLUSTER", "STOP-CLOCK-EXTREME", "STOP-FUTILITY", "STOP-SUPPORT",
            "STOP-MEMBERS",
        })
        self.assertNotIn("private-", repr(result))
        return result

    def reject(self, pair):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out), self.assertRaises(ValueError) as caught:
            self.reduce(*pair, pacific=self.pacific)
        self.assertEqual(caught.exception.args, ("blind_input",))
        self.assertEqual(out.getvalue(), "")

    def test_prefix_and_no_early_close(self):
        for n, name in enumerate(("BEFORE_W1", "AFTER_W1", "AFTER_W2", "BLIND_CLOSE")):
            with self.subTest(n=n):
                size = 12*n
                self.check(series(n), name, raw_valid=size, supported=size, usable=size,
                           retained=36 if n == 3 else None,
                           slots=("retained" if n == 3 else "candidate",)*size
                           + ("pending",)*(36-size))

    def test_both_independent_floors_and_futility(self):
        for cases, verdict, stops in (
            (((5, 12),), "PAUSE", ("STOP-FUTILITY",)),
            (((6, 6),), "AFTER_W1", ()),
            (((6, 6), (0, 6)), "PAUSE", ("STOP-FUTILITY",)),
            (((6, 6), (1, 5)), "PAUSE", ("STOP-SUPPORT",)),
            (((6, 6), (1, 6)), "AFTER_W2", ()),
            (((6, 6), (1, 6), (12, 12)), "BLIND_CLOSE", ()),
            (((6, 6), (2, 6), (11, 11)), "PAUSE", ("STOP-SUPPORT",)),
            (((6, 6), (1, 6), (11, 12)), "PAUSE", ("STOP-MEMBERS",)),
        ):
            with self.subTest(cases=cases):
                pair = series(len(cases))
                for window, case in zip(pair[1], cases):
                    counts(window, *case)
                n, support = map(sum, zip(*cases))
                result = self.check(pair, verdict, *stops, raw_valid=n, usable=n,
                                    supported=support, retained=n if verdict == "BLIND_CLOSE" else None)
                self.assertEqual(result["stops"], stops)
                if verdict == "BLIND_CLOSE":
                    self.assertEqual(result["slots"], ("retained",)*6 + (INVALID,)*6
                                     + ("retained",) + (INVALID,)*11 + ("retained",)*12)

    def test_no_valid_exclusions_even_affine(self):
        # Hypothetical compatibility branch. The current writer records
        # unresolved captures as ordinary-invalid, never as valid.
        pair = series(1)
        window = pair[1][0]
        counts(window, 6, 12)
        row = window["rows"][0]
        clock_failure(row, CLUSTER[0])
        row.update(disposition="valid")
        result = self.check(pair, "PAUSE", "STOP-EVIDENCE", raw_valid=6)
        self.assertEqual(result["slots"][0], "unresolved")
        row.update(anchor=(*row["anchor"][:-1], CLUSTER[1]))
        result = self.check(pair, "PAUSE", "STOP-EVIDENCE")
        self.assertEqual(result["slots"][0], "unresolved")

    def test_actual_anchor_partition_on_invalid_rows(self):
        for code in CLUSTER + EXTREME + WRAPPERS + ("private-new-detail",):
            with self.subTest(code=code):
                pair = series(1)
                rows = pair[1][0]["rows"]
                clock_failure(rows[0], code)
                if code in CLUSTER:
                    clock_failure(rows[1], code)
                    result = self.check(pair, "AFTER_W1", usable=10, supported=10)
                    self.assertEqual(result["slots"][:2], (INVALID, INVALID))
                    clock_failure(rows[2], code)
                    self.check(pair, "PAUSE", "STOP-CLOCK-CLUSTER")
                else:
                    self.check(pair, "PAUSE", "STOP-CLOCK-EXTREME")

    def test_no_resolved_anchor_inferred_from_a_flag_or_missing_status(self):
        pair = series(1)
        row = pair[1][0]["rows"][0]
        for anchor in (None, (METHOD + ".1", "bounded", True, None, None),
                       (METHOD, "bounded", False, None, None),
                       (METHOD, "unknown", True, "clock_anchor_unresolved", None),
                       (METHOD, "bounded", True, "clock_anchor_unresolved", CLUSTER[0])):
            row["anchor"] = anchor
            self.check(pair, "PAUSE", "STOP-CLOCK-EXTREME")

    def test_clock_clusters_are_per_date_and_include_mixed_reasons(self):
        pair = series()
        for w in pair[1]:
            for r, code in zip(w["rows"][:2], CLUSTER):
                clock_failure(r, code)
        self.check(pair, "BLIND_CLOSE", usable=30, supported=30, retained=30)
        clock_failure(pair[1][2]["rows"][2], CLUSTER[2])
        self.check(pair, "PAUSE", "STOP-CLOCK-CLUSTER")

    def test_absolute_sleep_difference_and_unobserved_clock(self):
        pair = series(1)
        w = pair[1][0]
        for delta in (-100_000_000, 100_000_000, -100_000_001, 100_000_001):
            w["clocks"] = ((10, 25), (10**14, 10**14 + 15 + delta))
            if abs(delta) == 100_000_000:
                self.check(pair, "AFTER_W1")
            else:
                self.check(pair, "PAUSE", "STOP-CLOCK-SLEEP")
        w["clocks"] = None
        self.check(pair, "PAUSE", "STOP-EVIDENCE")

    def test_interval_endpoints_even_medians_and_no_trimming(self):
        pair = series(1)
        row = pair[1][0]["rows"][0]
        for x in (100_000_000, 150_000_000):
            row["elapsed_ns"] = (900_000_000, x-1, x+1)
            self.check(pair, "AFTER_W1", supported=12)
        for a, b in ((99_999_999, 100_000_000), (150_000_000, 150_000_001)):
            row["elapsed_ns"] = (FRAME, a, b)
            result = self.check(pair, "PAUSE", "STOP-CANDIDATE-FRAME", supported=11)
            self.assertEqual(result["slots"][0], "candidate")

    def test_window_is_median_of_recording_medians_and_slow_cluster_is_separate(self):
        pair = series(1)
        rows = pair[1][0]["rows"]
        counts(pair[1][0], 6, 12)
        for r in rows[:6]:
            r["elapsed_ns"] = (FRAME,) + (149_000_000,)*8
        for r in rows[6:]:
            r["elapsed_ns"] = (FRAME, 151_000_000)
        result = self.check(pair, "PAUSE", "STOP-CADENCE-CLUSTER", supported=6)
        self.assertNotIn("STOP-CADENCE", result["stops"])
        rows[0]["elapsed_ns"] = (FRAME, 149_000_001)
        self.check(pair, "PAUSE", "STOP-CADENCE-CLUSTER", "STOP-CADENCE")
        for r in rows[7:]:
            r["elapsed_ns"] = (FRAME, FRAME)
        self.check(pair, "AFTER_W1", supported=11)
        rows[7]["elapsed_ns"] = (FRAME, 150_000_001)
        self.check(pair, "PAUSE", "STOP-CADENCE-CLUSTER")

    def test_explicit_absence_unreadable_recording_and_unknown_are_different(self):
        pair = series(1)
        row = pair[1][0]["rows"][0]
        for lengths in (None, (), (FRAME,)):
            row.update(elapsed_ns=lengths, replay=None)
            self.check(pair, "PAUSE", "STOP-R9-FRAME", supported=None, usable=None)
        row.update(disposition=INVALID, recording=False,
                   elapsed_ns=None, anchor=None, capture=None)
        self.check(pair, "AFTER_W1", supported=11, usable=11)
        row.update(recording=None)
        self.check(pair, "PAUSE", "STOP-EVIDENCE", supported=None)
        row.update(recording=False, disposition="valid")
        self.check(pair, "PAUSE", "STOP-EVIDENCE")
        row.update(recording=True, disposition=INVALID,
                   elapsed_ns=(FRAME, FRAME), anchor=(METHOD, "bounded", True, None, None),
                   replay=search())
        self.check(pair, "PAUSE", "STOP-EVIDENCE", supported=None)
        row.update(replay=search(trigger=WALL, failed=True, fits=(), all_detected=False))
        outcome = self.check(pair, "PAUSE", "STOP-EVIDENCE")
        self.assertNotIn("STOP-WALL-REPLAY", outcome["stops"])

    def test_unknown_cannot_become_a_shortfall_or_a_subset_median(self):
        pair = series(2)
        a, b = pair[1]
        counts(a, 6, 6)
        counts(b, 1, 6)
        rows = b["rows"]
        rows[0].update(elapsed_ns=None, replay=None)
        result = self.check(pair, "PAUSE", "STOP-R9-FRAME", supported=None, usable=None)
        self.assertFalse({"STOP-FUTILITY", "STOP-SUPPORT"}.intersection(result["stops"]))
        for row in rows[6:]:
            row["elapsed_ns"] = (FRAME, 151_000_000)
        result = self.check(pair, "PAUSE", "STOP-R9-FRAME", "STOP-CADENCE-CLUSTER")
        self.assertNotIn("STOP-CADENCE", result["stops"])
        rows[-1].update(replay=search(cells=855_001))
        self.check(pair, "VOID", "STOP-R9-FRAME", "STOP-R9-RATIO")

    def test_replay_completeness_is_positive_evidence(self):
        pair = series(1)
        row = pair[1][0]["rows"][-1]
        row.update(disposition=INVALID)
        for fields in (dict(fits=(True,)*58),
                       dict(fits=(True,)*58 + (False,), all_detected=False),
                       dict(cells=0, fits=(), all_detected=False)):
            row.update(replay=search(**fields))
            self.check(pair, "AFTER_W1", supported=11)
        for bad in (None, search(failed=True),
                    search(all_detected=False), search(fits=(True,)*58 + (False,))):
            row.update(replay=bad)
            self.check(pair, "PAUSE", "STOP-EVIDENCE")
        row.update(disposition="valid", replay=search(cells=0))
        self.check(pair, "PAUSE", "STOP-EVIDENCE")

    def test_first_adverse_or_unknown_is_a_hold_and_cannot_erase_cell_stop(self):
        pair = series(1)
        w = pair[1][0]
        for status in ("battery_float_confounded", "battery_float_evidence_missing"):
            w["battery"] = status
            self.check(pair, "PAUSE", "STOP-BATTERY-FAIL", raw_valid=12, supported=0, usable=0)
        w["battery"] = None
        self.check(pair, "PAUSE", "STOP-EVIDENCE", supported=None, usable=None)
        w["battery"] = "battery_float_confounded"
        w["rows"][-1].update(replay=search(cells=855_001))
        self.check(pair, "VOID", "STOP-BATTERY-FAIL", "STOP-R9-RATIO")

    def test_deadlines_are_distinct_and_success_cannot_erase_capture_failure(self):
        pair = series(1)
        row = pair[1][0]["rows"][-1]
        timeout = search(trigger=WALL, cells=0, failed=True, fits=(), all_detected=False)
        row.update(replay=timeout)
        result = self.check(pair, "PAUSE", "STOP-WALL-REPLAY", raw_valid=12)
        self.assertNotIn("STOP-WALL-CAPTURE", result["stops"])
        row.update(disposition=INVALID, capture=(WALL, 0))
        for later in (None, search(), timeout):
            row.update(replay=later)
            result = self.check(pair, "VOID", "STOP-WALL-CAPTURE", raw_valid=11)
            self.assertEqual(result["slots"][11], INVALID)
            self.assertNotIn("STOP-WALL-REPLAY", result["stops"])

    def test_deterministic_work_limit_at_both_phases_and_on_invalid_rows(self):
        pair = series(1)
        row = pair[1][0]["rows"][0]
        row.update(replay=search(cells=855_000))
        self.check(pair, "AFTER_W1", supported=12)
        row.update(replay=search(cells=855_001))
        self.check(pair, "VOID", "STOP-R9-RATIO")
        row.update(disposition=INVALID,
                   replay=search(trigger=CELL, cells=1_710_000, all_detected=False, fits=()))
        self.check(pair, "VOID", "STOP-R9-CELL", "STOP-R9-RATIO")
        row.update(capture=(CELL, 1_710_000), replay=None)
        self.check(pair, "VOID", "STOP-R9-CELL", "STOP-R9-RATIO")
        row.update(capture=(WALL, 855_001))
        self.check(pair, "VOID", "STOP-WALL-CAPTURE", "STOP-R9-RATIO")

    def test_pending_open_null_and_proved_unused_suffix(self):
        pair = series(1)
        w = pair[1][0]
        end_early(w, 6)
        self.check(pair, "AFTER_W1", usable=6, supported=6,
                   slots=("candidate",)*6 + ("unused",)*6 + ("pending",)*24)
        w["rows"][-1].update(attempt="substitute")
        self.reject(pair)
        w["rows"][-1].update(attempt=pair[0]["roster"][0]["attempts"][-1], disposition="pending")
        self.reject(pair)
        for n, state in ((0, "window_exhausted"), (5, "open")):
            pair = series(1)
            end_early(pair[1][0], n, state)
            self.check(pair, "PAUSE", "STOP-EVIDENCE")
        pair = series(1)
        end_early(pair[1][0], 3, "open")
        pair[1][0]["rows"][2].update(disposition=INVALID,
                                     capture=(WALL, 0), replay=None)
        self.check(pair, "VOID", "STOP-WALL-CAPTURE")

    def test_distinct_ordered_dates_and_pacific_round_trip(self):
        pair = series()
        seal, windows = pair
        w = windows[1]
        w.update(scheduled="2031-03-09T01:58:00-08:00", actual="2031-03-09T03:00:00-07:00")
        seal["roster"][1]["scheduled"] = w["scheduled"]
        self.check(pair, "BLIND_CLOSE")
        for field in ("actual", "scheduled"):
            for value in ("2031-03-09T02:30:00-08:00", "2031-03-09T03:00:00-08:00",
                          "2031-03-09T01:00:00Z", "2031-03-09T01:00:00"):
                changed = deepcopy(pair)
                changed[1][1][field] = value
                self.reject(changed)
        for stamp in ("2031-03-08T23:59:59-08:00", "2031-03-10T00:00:00-07:00",
                      "2031-03-09T01:57:59-08:00", None):
            changed = deepcopy(pair)
            changed[1][1]["actual"] = stamp
            self.check(changed, "PAUSE", "STOP-EVIDENCE", raw_valid=36)
        self.reject((seal, (windows[0], {**w, "scheduled": "2031-03-09T01:57:59-08:00"})))
        seal["roster"][1]["scheduled"] = "2031-03-09T23:59:59-07:00"
        w.update(scheduled="2031-03-09T23:59:59-07:00", actual="2031-03-09T23:59:59-07:00")
        self.check(pair, "BLIND_CLOSE")
        seal["roster"][2]["date"] = "2031-11-02"
        seal["roster"][2]["scheduled"] = "2031-11-02T01:30:00-07:00"
        windows[2].update(scheduled="2031-11-02T01:30:00-07:00", actual="2031-11-02T01:30:00-08:00")
        self.check(pair, "BLIND_CLOSE")
        for day in ("2031-03-09", "2031-03-07", "2031-02-29", "20310311"):
            seal["roster"][2]["date"] = day
            self.reject((seal, ()))

    def test_intent_and_target_positions(self):
        for n in (1, 6, 12):
            with self.subTest(n=n):
                seal, windows = series(1)
                w = windows[0]
                if n < 12:
                    end_early(w, n)
                opening = seal["base"][0] + 2
                self.assertEqual(w["opening"], opening)
                self.assertEqual(w["terminal"][0], opening + 4*n + (2 if n < 12 else 0))
                for j, item in enumerate(w["rows"][:n], 1):
                    self.assertEqual(item["sequence"], opening + 4*j)
                self.check((seal, windows), "PAUSE" if n < 6 else "AFTER_W1")
                for delta in (-1, 1):
                    for field in ("opening", "sequence", "terminal"):
                        bad = deepcopy(w)
                        if field == "opening":
                            bad[field] += delta
                        elif field == "terminal":
                            seq, value = bad[field]
                            bad[field] = (seq + delta, value)
                        else:
                            bad["rows"][0][field] += delta
                        # Positive +1 at terminal is an authentic single-control
                        # surplus (abort surplus or finalized trailing control),
                        # which pauses with STOP-EVIDENCE; negative gaps and
                        # unshifted +1 on opening/sequence (causing -1 on the
                        # next receipt) remain impossible order and refuse.
                        if field == "terminal" and delta == 1:
                            self.check((seal, (bad,)), "PAUSE", "STOP-EVIDENCE")
                        else:
                            self.reject((seal, (bad,)))

    def test_reject_pin_reuse_and_contradictory_timestamp_order(self):
        seal, windows = series(2)
        a, b = windows
        for change in (dict(terminal=(b["terminal"][0], a["terminal"][1])),
                       dict(terminal=(b["terminal"][0], seal["base"][1])),
                       dict(clocks=((10, 15), (9, 16))),
                       dict(clocks=((10, 15), (11, 15)))):
            self.reject((seal, (a, {**b, **change})))

    def test_physical_order_pin_roster_and_no_window_after_a_stop(self):
        seal, windows = series()
        a, b, c = windows
        for seq in ((b,), (a, c), (b, a, c), (a, b, b), windows + (a,)):
            self.reject((seal, seq))
        for changes in (dict(prior=(a["terminal"][0], digest("different"))),
                        dict(opening=a["terminal"][0]), dict(registration=digest("other")),
                        dict(session=c["session"]), dict(terminal=a["terminal"]),
                        dict(rows=b["rows"][::-1]), dict(rows=b["rows"][:-1])):
            self.reject((seal, (a, {**b, **changes})))
        for changes in (dict(sequence=b["opening"]), dict(sequence=c["opening"]),
                        dict(sequence=b["rows"][1]["sequence"]),
                        dict(attempt=a["rows"][0]["attempt"]), dict(slot="d02"),
                        dict(content=a["rows"][0]["content"])):
            changed = deepcopy(windows)
            changed[1]["rows"][0].update(**changes)
            self.reject((seal, changed))
        counts(a, 5, 12)
        self.check((seal, windows), "PAUSE", "STOP-FUTILITY", "STOP-EVIDENCE")
        seal, windows = series(2)
        windows[0]["rows"][0].update(replay=search(cells=855_001))
        self.check((seal, windows), "VOID", "STOP-R9-RATIO", "STOP-EVIDENCE")

    def test_seal_validation_includes_all_future_assignments_before_w1(self):
        seal, _ = series()
        for changes in (dict(build="25G83"), dict(zone="US/Pacific"), dict(base=(403, digest("x"))),
                        dict(roster=seal["roster"][:2]), dict(registration="a"*63)):
            self.reject(({**seal, **changes}, ()))
        for changes in (dict(attempts=seal["roster"][0]["attempts"]),
                        dict(attempts=("x",)*12), dict(attempts=("x",)*13),
                        dict(session=seal["roster"][1]["session"]),
                        dict(scheduled="2031-03-10T09:00:00-07:00"),
                        dict(scheduled="2031-03-11T09:00:00-08:00"),
                        dict(scheduled=None)):
            bad = deepcopy(seal)
            bad["roster"][2].update(**changes)
            self.reject((bad, ()))

    def test_closed_schema_exact_types_and_no_covert_values_or_second_attempt(self):
        class Trap:
            def __repr__(self):
                raise AssertionError("decoded or disclosed an opaque value")

            __str__ = __bool__ = __eq__ = __repr__

        for depth, key, value in (
            (0, "authorized", True), (0, "roster", []), (1, "opening", True),
            (1, "battery", "PASS"), (1, "clocks", ((0, 0), (1, True))),
            (1, "summary", Trap()), (1, "rows", []), (2, "recording", 1),
            (2, "anchor", (METHOD, "bounded", 1, None, None)),
            (2, "sequence", 405.0), (2, "elapsed_ns", (False, FRAME)),
            (2, "elapsed_ns", (1, float("nan"))), (2, "capture", (WALL, True)),
            (2, "exceeds_prior_level_screen", Trap()), (2, "b_fiducial_s", Trap()),
            (2, "acceptance_preflight", Trap()), (2, "disposition", "excluded"),
            (2, "reason", "no_recording"),
            (3, "fits", (1,)*59), (3, "failed", 0), (3, "all_detected", 1),
            (3, "cells", True), (3, "cells", -1), (3, "cells", float("inf")),
            (3, "trigger", "other"), (3, "retry", search()), (3, "pulses", Trap()),
        ):
            with self.subTest(depth=depth, key=key):
                seal, windows = series(1)
                w = windows[0]
                r = w["rows"][0]
                (seal, w, r, r["replay"])[depth][key] = value
                self.reject((seal, windows))
        pair = series(1)
        del pair[1][0]["rows"][0]["replay"]["trigger"]
        self.reject(pair)

    def test_foreign_abort_surplus_and_unfinished_claim_do_not_look_clean(self):
        pair = series(1)
        w = pair[1][0]
        end_early(w, 8, "writer_exit_before_slot_finalization")
        self.check(pair, "PAUSE", "STOP-EVIDENCE", slots=("candidate",)*8
                   + ("unused",)*4 + ("pending",)*24)
        w.update(claimed="d09", terminal=(w["terminal"][0]+2, digest("dangling")))
        w["rows"][8]["disposition"] = "pending"
        self.check(pair, "PAUSE", "STOP-EVIDENCE", slots=("candidate",)*8
                   + ("pending",) + ("unused",)*3 + ("pending",)*24)
        w.update(abort_reason="window_exhausted")
        self.check(pair, "PAUSE", "STOP-EVIDENCE")
        w.update(claimed=None)
        w["rows"][8]["disposition"] = "unused"
        self.check(pair, "PAUSE", "STOP-EVIDENCE")
        w.update(terminal=(w["terminal"][0]-2, digest("clean")))
        self.check(pair, "AFTER_W1")
        pair = series(1)
        w = pair[1][0]
        end_early(w, 7, "open")
        w.update(claimed="d08")
        self.check(pair, "PAUSE", "STOP-EVIDENCE", slots=("candidate",)*7
                   + ("pending",)*29)

    def test_genuine_unexpected_dispositions_are_retained(self):
        for disposition in ("systematic-invalid", "abandoned"):
            pair = series(1)
            row = pair[1][0]["rows"][0]
            row.update(disposition=disposition)
            outcome = self.check(pair, "PAUSE", "STOP-EVIDENCE", raw_valid=11)
            self.assertEqual(outcome["slots"][0], disposition)
            row.update(capture=(WALL, 0))
            self.check(pair, "VOID", "STOP-WALL-CAPTURE", "STOP-EVIDENCE")

    def test_corruption_never_cancels_independent_void_evidence(self):
        for source, bad_window, bad_slot in ((0, 0, 1), (0, 1, 2), (1, 0, 0)):
            pair = series(2)
            windows = pair[1]
            row = windows[source]["rows"][3]
            row.update(disposition=INVALID, capture=(WALL, 855_001), replay=None)
            broken = windows[bad_window]["rows"][bad_slot]
            del broken["replay"]
            self.check(pair, "VOID", "STOP-WALL-CAPTURE", "STOP-R9-RATIO", "STOP-EVIDENCE",
                       raw_valid=None, usable=None, supported=None,
                       slots=("unresolved",)*24+("pending",)*12)
            row.update(capture="no_projection", replay=search(trigger=CELL, cells=1_710_000))
            self.check(pair, "VOID", "STOP-R9-CELL", "STOP-EVIDENCE")
            row.update(attempt="unbound")
            self.reject(pair)

    def test_unresolved_cannot_replay_as_resolved_or_vice_versa(self):
        pair = series(1)
        row = pair[1][0]["rows"][0]
        clock_failure(row, CLUSTER[0])
        row.update(replay=search())
        self.check(pair, "PAUSE", "STOP-EVIDENCE")
        row.update(capture="no_projection")
        self.check(pair, "PAUSE", "STOP-EVIDENCE")
        row.update(anchor=(METHOD, "bounded", True, None, None),
                   replay="clock_anchor_unresolved")
        self.check(pair, "PAUSE", "STOP-EVIDENCE")
        row.update(capture=("invalid_anchor_bypass", 0))
        self.check(pair, "PAUSE", "STOP-EVIDENCE")

    def test_wall_replay_after_an_independent_cell_stop(self):
        pair = series(1)
        row = pair[1][0]["rows"][0]
        row.update(disposition=INVALID, capture=(CELL, 1_710_000),
                   replay=search(cells=100, trigger=WALL, failed=True, fits=(), all_detected=False))
        self.check(pair, "VOID", stops=("STOP-R9-CELL", "STOP-R9-RATIO", "STOP-WALL-REPLAY"))
        row.update(capture=(CELL, 10))
        self.check(pair, "VOID", stops=("STOP-EVIDENCE", "STOP-R9-CELL"))
        row.update(capture=(WALL, 0))
        self.check(pair, "VOID", stops=("STOP-WALL-CAPTURE",))

    def test_a_contradiction_is_not_a_measured_shortfall(self):
        for change, void in ((dict(capture=(WALL, 0)), "STOP-WALL-CAPTURE"),
                             (dict(capture=(CELL, 1_710_000)), "STOP-R9-CELL"),
                             (dict(capture=(CELL, 10)), "STOP-R9-CELL"),
                             (dict(replay=search(cells=1_710_001)), "STOP-R9-RATIO")):
            with self.subTest(change=change):
                pair = series(1)
                window = pair[1][0]
                counts(window, 6, 12)
                window["rows"][0].update(change)
                result = self.check(pair, "VOID", void, "STOP-EVIDENCE", supported=None, usable=None)
                self.assertNotIn("STOP-FUTILITY", result["stops"])
                window["battery"] = "battery_float_evidence_missing"
                self.check(pair, "VOID", void, "STOP-EVIDENCE", "STOP-BATTERY-FAIL",
                           supported=0, usable=0)

    def test_cell_trigger_flags_and_counts_cannot_invent_non_support(self):
        for change in (dict(capture=(CELL, 10)), dict(capture=(WALL, 1_710_000)),
                       dict(replay=search(trigger=CELL, cells=1_710_000)),
                       dict(replay=search(trigger=CELL, cells=10, fits=(), all_detected=False))):
            with self.subTest(change=change):
                pair = series(2)
                for w in pair[1]:
                    counts(w, 6, 6)
                row = pair[1][1]["rows"][5]
                row.update(disposition=INVALID, **change)
                result = self.check(pair, "VOID", "STOP-EVIDENCE", supported=None)
                self.assertNotIn("STOP-SUPPORT", result["stops"])
        # An ordinary-invalid capture with a real cell stop independently excludes support.
        pair = series(1)
        pair[1][0]["rows"][0].update(disposition=INVALID, capture=(CELL, 1_710_000))
        self.check(pair, "VOID", "STOP-R9-CELL", supported=11, usable=11)

    def test_unresolved_header_counts_even_when_detail_is_missing(self):
        pair = series(1)
        for row, reason in zip(pair[1][0]["rows"][:3], (*CLUSTER[:2], None)):
            clock_failure(row, reason)
        self.check(pair, "PAUSE", "STOP-CLOCK-CLUSTER", "STOP-CLOCK-EXTREME", supported=None)
        pair[1][0]["rows"][2]["anchor"] = None
        result = self.check(pair, "PAUSE", "STOP-CLOCK-EXTREME")
        self.assertNotIn("STOP-CLOCK-CLUSTER", result["stops"])

    def test_positive_work_requires_some_detection_without_a_trigger(self):
        pair = series()
        row = pair[1][-1]["rows"][-1]
        row.update(disposition=INVALID, replay=search(cells=100_001, all_detected=False, fits=(False,) * 59))
        self.check(pair, "PAUSE", "STOP-EVIDENCE", supported=None)
        row["replay"]["cells"] = 0
        self.check(pair, "BLIND_CLOSE", supported=35, retained=35)
        row.update(replay=search(cells=1))
        self.check(pair, "BLIND_CLOSE", supported=36, retained=35)

    def test_later_passing_day_does_not_reenable_floors_after_nonpass(self):
        for index in (0, 1):
            with self.subTest(excluded=index):
                pair = series()
                first, second, third = pair[1]
                counts(first, 6, 12)
                counts(third, 5, 12)
                pair[1][index]["battery"] = "battery_float_evidence_missing"
                # The supplied continuation after a stop itself requires review.
                self.check(pair, "PAUSE", stops=("STOP-BATTERY-FAIL", "STOP-EVIDENCE"), supported=24,
                           usable=(17 if index == 0 else 11))

    def test_known_cell_count_contradictions_void_and_hold(self):
        pair = series(1)
        row = pair[1][0]["rows"][0]
        row.update(disposition=INVALID, capture=(CELL, 10), replay=None)
        self.check(pair, "VOID", "STOP-R9-CELL", "STOP-EVIDENCE")
        row.update(capture="no_projection", replay=search(trigger=CELL, cells=855_000))
        self.check(pair, "VOID", "STOP-R9-CELL", "STOP-EVIDENCE")

    def test_opaque_ids_and_digests_must_not_select_or_weight_members(self):
        a = series()
        b = deepcopy(a)
        for i, w in enumerate(b[1]):
            for j, r in enumerate(w["rows"]):
                r["content"] = digest(f"alternate-{i}-{j}")
        for current in (a, b):
            counts(current[1][0], 9, 11)
            counts(current[1][1], 8, 8)
            counts(current[1][2], 7, 9)
        self.assertEqual(self.check(a, "BLIND_CLOSE", retained=24),
                         self.check(b, "BLIND_CLOSE", retained=24))

    def test_input_failure_never_chains_or_echoes_untrusted_text(self):
        pair = series(1)
        pair[1][0].update(actual="private-input")
        try:
            self.reduce(*pair, pacific=self.pacific)
        except ValueError as error:
            self.assertIsNone(error.__cause__)
            self.assertIsNone(error.__context__)
            self.assertEqual(error.args, ("blind_input",))
        else:
            self.fail("unparseable timestamp accepted")
