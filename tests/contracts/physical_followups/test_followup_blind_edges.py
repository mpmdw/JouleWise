"""Supplemental adversarial contract tests for joulewise.followup_blind.

All identifiers, dates, timings, digests, and outcomes are purely synthetic.
"""

from __future__ import annotations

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
    "affine_clock_fit_empty",
    "rate_aware_native_set_empty",
    "affine_clock_residual_exceeded",
    "admissible_interval_empty",
    "first_parse_lag_exceeded",
    "effective_clock_anchor_bound_exceeded",
)
EXTREME_CODE = "clock_rate_limit_exceeded"
DATES = ("2031-03-08", "2031-03-09", "2031-03-11")
INVALID = "ordinary-invalid"
WALL = "wall_deadline"
CELL = "evaluated_cell_budget"
FRAME = 125_000_000


class SubInt(int):
    pass


class SubStr(str):
    pass


class SubDict(dict):
    pass


class SubTuple(tuple):
    pass


class Trap:
    def _boom(self, *args, **kwargs):
        raise AssertionError("untrusted value was inspected")

    __repr__ = __str__ = __bool__ = __eq__ = __hash__ = _boom


class CollidingKeyTrap:
    """Hashable dict key colliding with 'registration' that explodes once armed."""

    def __init__(self, target_key: str = "registration"):
        self._hash = hash(target_key)
        self.armed = False

    def __hash__(self):
        return self._hash

    def __eq__(self, other):
        if self.armed:
            raise AssertionError("untrusted key __eq__ was invoked")
        return self is other

    def _boom(self, *args, **kwargs):
        raise AssertionError("untrusted key was inspected")

    __repr__ = __str__ = __bool__ = _boom


def digest(label: str) -> str:
    return sha256(label.encode("utf-8")).hexdigest()


def search(**changes):
    base = {
        "trigger": None,
        "cells": 1,
        "failed": False,
        "all_detected": True,
        "fits": (True,) * 59,
    }
    base.update(changes)
    return base


def make_series(n: int = 3):
    roster = tuple(
        {
            "session": f"syn-{i}",
            "date": day,
            "scheduled": day + "T08:00:00" + ("-08:00" if i == 0 else "-07:00"),
            "attempts": tuple(f"syn-{i}-{j}" for j in range(12)),
        }
        for i, day in enumerate(DATES)
    )
    seal = {
        "registration": digest("syn-reg"),
        "build": "25G429",
        "zone": ZONE,
        "base": (402, digest("syn-base")),
        "roster": roster,
    }
    prior = seal["base"]
    windows = []
    for i, plan in enumerate(roster[:n]):
        opening = prior[0] + 2
        terminal = (opening + 48, digest(plan["session"]))
        rows = tuple(
            {
                "slot": f"d{j:02d}",
                "attempt": key,
                "sequence": opening + 4 * j,
                "content": digest(key),
                "disposition": "valid",
                "recording": True,
                "elapsed_ns": (400_000_000, FRAME, FRAME),
                "anchor": (METHOD, "bounded", True, None, None),
                "capture": "no_projection",
                "replay": search(),
            }
            for j, key in enumerate(plan["attempts"], 1)
        )
        start = plan["scheduled"]
        windows.append({
            "registration": seal["registration"],
            "session": plan["session"],
            "prior": prior,
            "opening": opening,
            "terminal": terminal,
            "state": "finalized",
            "abort_reason": None,
            "claimed": None,
            "scheduled": start,
            "actual": start,
            "battery": "pass",
            "clocks": ((0, 5), (8_000_000_000_000, 8_000_000_000_005)),
            "rows": rows,
        })
        prior = terminal
    return seal, tuple(windows)


def clock_failure(row, detail: str) -> None:
    row.update(
        disposition=INVALID,
        anchor=(METHOD, "unknown", False, "clock_anchor_unresolved", detail),
        capture=("invalid_anchor_bypass", 0),
        replay="clock_anchor_unresolved",
    )


def end_early(window, n: int, state: str = "window_exhausted") -> None:
    rows = window["rows"]
    suffix = "pending" if state == "open" else "unused"
    window.update(
        state="open" if state == "open" else "aborted",
        abort_reason=None if state == "open" else state,
        rows=rows[:n]
        + tuple(
            {"slot": r["slot"], "attempt": r["attempt"], "disposition": suffix}
            for r in rows[n:]
        ),
        terminal=None if state == "open" else (window["opening"] + 4 * n + 2, digest(f"abort-{n}")),
    )
    if not n:
        window.update(actual=None, battery=None)
    if state == "open":
        window.update(battery=None)


class BlindAdversarialEdges(unittest.TestCase):
    def setUp(self):
        self.pacific = ZoneInfo("America/Los_Angeles")
        self.reduce = import_module("joulewise.followup_blind").reduce_blind

    def assert_reject(self, pair):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            try:
                self.reduce(*pair, pacific=self.pacific)
            except ValueError as exc:
                self.assertEqual(exc.args, ("blind_input",))
                self.assertIsNone(exc.__cause__)
                self.assertIsNone(exc.__context__)
            else:
                self.fail("expected ValueError('blind_input')")
        self.assertEqual(out.getvalue(), "")

    def assert_result(self, pair, decision, *, stops=None, required=(), **expected):
        before = deepcopy(pair)
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            res = self.reduce(*pair, pacific=self.pacific)
            self.assertEqual(res, self.reduce(*pair, pacific=self.pacific))
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(pair, before)
        self.assertEqual(res["decision"], decision)
        if stops is not None:
            self.assertEqual(res["stops"], tuple(sorted(stops)))
        if required:
            self.assertLessEqual(set(required), set(res["stops"]))
        for k, v in expected.items():
            self.assertIs(type(res[k]), type(v), k)
            self.assertEqual(res[k], v, k)
        return res

    def test_subclasses_rejected_everywhere(self):
        seal, windows = make_series(1)
        self.assert_reject((SubDict(seal), windows))
        self.assert_reject((seal, SubTuple(windows)))

        cases = [
            lambda s, w: s.update(registration=SubStr(s["registration"])),
            lambda s, w: s.update(build=SubStr("25G429")),
            lambda s, w: s.update(zone=SubStr(ZONE)),
            lambda s, w: s.update(base=(SubInt(402), s["base"][1])),
            lambda s, w: s.update(base=SubTuple(s["base"])),
            lambda s, w: s.update(roster=SubTuple(s["roster"])),
            lambda s, w: w[0].update(opening=SubInt(w[0]["opening"])),
            lambda s, w: w[0].update(clocks=((SubInt(0), 5), (10, 15))),
            lambda s, w: w[0].update(battery=SubStr("pass")),
            lambda s, w: w[0]["rows"][0].update(sequence=SubInt(w[0]["rows"][0]["sequence"])),
            lambda s, w: w[0]["rows"][0].update(elapsed_ns=(SubInt(FRAME), FRAME)),
            lambda s, w: w[0]["rows"][0].update(elapsed_ns=SubTuple((FRAME, FRAME))),
            lambda s, w: w[0]["rows"][0].update(anchor=SubTuple(w[0]["rows"][0]["anchor"])),
            lambda s, w: w[0]["rows"][0].update(capture=SubStr("no_projection")),
            lambda s, w: w[0]["rows"][0].update(replay=SubDict(w[0]["rows"][0]["replay"])),
            lambda s, w: w[0]["rows"][0]["replay"].update(cells=SubInt(1)),
            lambda s, w: w[0]["rows"][0]["replay"].update(fits=SubTuple((True,) * 59)),
        ]
        for idx, mutate in enumerate(cases):
            with self.subTest(idx=idx):
                s, w = make_series(1)
                mutate(s, w)
                self.assert_reject((s, w))

    def test_trap_objects_never_inspected_on_reject_or_void_salvage(self):
        # Trap in colliding key or value without void -> clean ValueError without calling Trap dunders.
        seal, windows = make_series(2)
        bad_w = dict(windows[1])
        key1 = CollidingKeyTrap("registration")
        bad_w[key1] = Trap()
        key1.armed = True
        self.assert_reject((seal, (windows[0], bad_w)))

        bad_r = dict(windows[0]["rows"][1])
        key2 = CollidingKeyTrap("slot")
        bad_r[key2] = Trap()
        key2.armed = True
        w0 = dict(windows[0], rows=(windows[0]["rows"][0], bad_r) + windows[0]["rows"][2:])
        self.assert_reject((seal, (w0,)))

        # Trap in sibling window while window 0 has proved bound void -> VOID without touching Trap.
        seal, windows = make_series(2)
        windows[0]["rows"][4].update(disposition=INVALID, capture=(WALL, 0), replay=None)
        corrupt_w1 = dict(windows[1])
        corrupt_w1["opaque"] = Trap()
        key3 = CollidingKeyTrap("registration")
        corrupt_w1[key3] = Trap()
        key3.armed = True
        res = self.reduce(seal, (windows[0], corrupt_w1), pacific=self.pacific)
        self.assertEqual(res["decision"], "VOID")
        self.assertEqual(res["stops"], ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"))
        self.assertEqual(res["slots"], ("unresolved",) * 24 + ("pending",) * 12)
        self.assertIsNone(res["raw_valid"])
        self.assertIsNone(res["usable"])
        self.assertIsNone(res["supported"])
        self.assertIsNone(res["retained"])

        # Trap inside malformed replay dict with cells > 855_000 is NOT a valid witness -> reject!
        seal, windows = make_series(1)
        windows[0]["rows"][0]["replay"]["cells"] = 855_001
        windows[0]["rows"][0]["replay"]["pulses"] = Trap()
        self.assert_reject((seal, windows))

    def test_void_salvage_with_non_dict_sibling_and_extra_row_and_unbound_rejects(self):
        # Earlier window completely non-dict; later window has bound void witness.
        seal, windows = make_series(2)
        windows[1]["rows"][2].update(replay=search(cells=855_001))
        res = self.reduce(seal, (None, windows[1]), pacific=self.pacific)
        self.assertEqual(res["decision"], "VOID")
        self.assertEqual(res["stops"], ("STOP-EVIDENCE", "STOP-R9-RATIO"))
        self.assertEqual(res["slots"], ("unresolved",) * 24 + ("pending",) * 12)

        # Extra 13th row appended to a window containing a bound void witness -> VOID preserved.
        seal, windows = make_series(1)
        windows[0]["rows"][3].update(disposition=INVALID, capture=(CELL, 1_710_000), replay=None)
        windows[0]["rows"] = windows[0]["rows"] + ({"extra": "junk"},)
        res = self.reduce(seal, windows, pacific=self.pacific)
        self.assertEqual(res["decision"], "VOID")
        self.assertEqual(res["stops"], ("STOP-EVIDENCE", "STOP-R9-CELL", "STOP-R9-RATIO"))

        # Invalid seal cannot salvage void.
        bad_seal = dict(seal, build="25G83")
        self.assert_reject((bad_seal, windows))

        # Unbound void cases must all reject.
        for mutate in (
            lambda s, w: w[0].update(registration=digest("wrong-reg")),
            lambda s, w: w[0].update(session="unknown-session"),
            lambda s, w: w[0]["rows"][3].update(attempt=s["roster"][0]["attempts"][4]),
            lambda s, w: w[0]["rows"][3].update(content="not-a-digest"),
            lambda s, w: w[0]["rows"][3].update(recording=False),
            lambda s, w: w[0]["rows"][3].update(capture=("invalid_anchor_bypass", 855_001)),
        ):
            s, w = make_series(1)
            w[0]["rows"][3].update(disposition=INVALID, capture=(WALL, 855_001), replay=None)
            del w[0]["rows"][0]["replay"]
            mutate(s, w)
            self.assert_reject((s, w))

    def test_pacific_dst_fall_fold_spring_gap_and_strict_lexemes(self):
        # Fall fold: scheduled fold 1 (-08:00) vs actual fold 0 (-07:00) is 1 hour EARLY -> PAUSE.
        seal, windows = make_series(3)
        seal["roster"][2]["date"] = "2031-11-02"
        seal["roster"][2]["scheduled"] = "2031-11-02T01:30:00-08:00"
        windows[2]["scheduled"] = "2031-11-02T01:30:00-08:00"
        windows[2]["actual"] = "2031-11-02T01:30:00-07:00"
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",))

        # Exact match in fold 1 -> BLIND_CLOSE.
        windows[2]["actual"] = "2031-11-02T01:30:00-08:00"
        self.assert_result((seal, windows), "BLIND_CLOSE", stops=(), retained=36)

        # Exact spring-forward 1-second adjacency: 01:59:59-08:00 -> 03:00:00-07:00.
        seal, windows = make_series(2)
        seal["roster"][1]["scheduled"] = "2031-03-09T01:59:59-08:00"
        windows[1]["scheduled"] = "2031-03-09T01:59:59-08:00"
        windows[1]["actual"] = "2031-03-09T03:00:00-07:00"
        self.assert_result((seal, windows), "AFTER_W2", stops=())

        # Strict lexeme rejections (newline, unicode digits, fractional, compact offset, uppercase hex).
        for bad_ts in (
            "2031-03-09T03:00:00-07:00\n",
            "2031-03-09t03:00:00-07:00",
            "2031-03-09 03:00:00-07:00",
            "2031-03-09T03:00:00.000-07:00",
            "2031-03-09T03:00:00-0700",
            "2031-03-09T02:00:00-08:00",
            "2031-03-09T02:00:00-07:00",
            "\u0662\u0660\u0663\u0661-03-09T03:00:00-07:00",
        ):
            with self.subTest(bad_ts=bad_ts):
                s, w = make_series(2)
                w[1]["actual"] = bad_ts
                self.assert_reject((s, w))

        # Trailing newline in date or uppercase hex in digest.
        s, _ = make_series(0)
        s["roster"][2]["date"] = "2031-03-11\n"
        self.assert_reject((s, ()))

        s, _ = make_series(0)
        s["registration"] = s["registration"].upper()
        self.assert_reject((s, ()))

        s, _ = make_series(0)
        s["registration"] = s["registration"] + "\n"
        self.assert_reject((s, ()))

    def test_exact_rational_medians_and_record_zero_and_empty_recordings(self):
        # Quarter-nanosecond window median of recording medians.
        seal, windows = make_series(1)
        rows = windows[0]["rows"]
        for r in rows[:6]:
            r["elapsed_ns"] = (1, 149_999_999, 150_000_000)  # median 149_999_999.5
        for r in rows[6:]:
            r["disposition"] = INVALID
            r["elapsed_ns"] = (1, 150_000_000, 150_000_001)  # median 150_000_000.5
        # Window median = (149_999_999.5 + 150_000_000.5) / 2 = 150_000_000 exact -> no STOP-CADENCE!
        res = self.assert_result((seal, windows), "PAUSE", stops=("STOP-CADENCE-CLUSTER",), supported=6, usable=6)
        self.assertNotIn("STOP-CADENCE", res["stops"])

        # Bump one median by 0.5 ns -> window median becomes 150_000_000.25 -> STOP-CADENCE!
        rows[5]["elapsed_ns"] = (1, 150_000_000, 150_000_000)  # median 150_000_000
        self.assert_result(
            (seal, windows), "PAUSE",
            stops=("STOP-CADENCE", "STOP-CADENCE-CLUSTER"), supported=6, usable=6,
        )

        # Ordinary-invalid row below 100 ms does NOT trigger STOP-CANDIDATE-FRAME, earns 0 support.
        seal, windows = make_series(1)
        windows[0]["rows"][0].update(disposition=INVALID, elapsed_ns=(FRAME, 99_999_999, 100_000_000))
        self.assert_result((seal, windows), "AFTER_W1", stops=(), raw_valid=11, usable=11, supported=11)

        # Record 0 invalid -> rejected even though records[1:] are valid.
        for bad_r0 in (0, -1, False, 1.5, None):
            s, w = make_series(1)
            w[0]["rows"][0]["elapsed_ns"] = (bad_r0, FRAME, FRAME)
            self.assert_reject((s, w))

        # All finalized rows have recording=False (ordinary-invalid) -> empty medians list handled cleanly.
        seal, windows = make_series(1)
        for r in windows[0]["rows"]:
            r.update(disposition=INVALID, recording=False, elapsed_ns=None, anchor=None, capture=None, replay=None)
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-FUTILITY",), raw_valid=0, usable=0, supported=0)

        # recording=False with any non-None measurement field -> rejected.
        for field, value in (
            ("elapsed_ns", (FRAME, FRAME)),
            ("anchor", (METHOD, "bounded", True, None, None)),
            ("capture", "no_projection"),
            ("replay", search()),
        ):
            s, w = make_series(1)
            w[0]["rows"][0].update(
                disposition=INVALID, recording=False,
                elapsed_ns=None, anchor=None, capture=None, replay=None,
            )
            w[0]["rows"][0][field] = value
            self.assert_reject((s, w))

    def test_sequence_surplus_odd_gaps_and_dangling_claim_no_false_futility(self):
        # Even surplus before opening -> PAUSE with STOP-EVIDENCE (never false clean).
        seal, windows = make_series(1)
        w = windows[0]
        w["opening"] += 2
        for r in w["rows"]:
            r["sequence"] += 2
        w["terminal"] = (w["terminal"][0] + 2, w["terminal"][1])
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",))

        # Even surplus mid-window before d04 -> PAUSE with STOP-EVIDENCE.
        seal, windows = make_series(1)
        w = windows[0]
        for r in w["rows"][3:]:
            r["sequence"] += 2
        w["terminal"] = (w["terminal"][0] + 2, w["terminal"][1])
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",))

        # Finalized window with trailing control surplus (+2) -> PAUSE with STOP-EVIDENCE.
        seal, windows = make_series(1)
        w = windows[0]
        w["terminal"] = (w["terminal"][0] + 2, w["terminal"][1])
        self.assert_result(
            (seal, windows), "PAUSE", stops=("STOP-EVIDENCE",),
            raw_valid=12, usable=12, supported=12,
        )

        # Finalized window with terminal before d12.sequence (-1) -> rejected.
        seal, windows = make_series(1)
        w = windows[0]
        w["terminal"] = (w["terminal"][0] - 1, w["terminal"][1])
        self.assert_reject((seal, windows))

        # Aborted or open with 12 finals -> rejected.
        for st, reason, term in (
            ("aborted", "window_exhausted", (454, digest("ab"))),
            ("open", None, None),
        ):
            s, w = make_series(1)
            w[0].update(state=st, abort_reason=reason, terminal=term)
            self.assert_reject((s, w))

        # Non-contiguous final after unused suffix -> rejected.
        seal, windows = make_series(1)
        w = windows[0]
        rows = list(w["rows"])
        rows[5] = {"slot": "d06", "attempt": rows[5]["attempt"], "disposition": "unused"}
        w["rows"] = tuple(rows)
        self.assert_reject((seal, windows))

        # Window following an open window -> rejected (no prior terminal pin).
        seal, windows = make_series(2)
        end_early(windows[0], 6, "open")
        self.assert_reject((seal, windows))

        # Aborted window with 5 valid finals + dangling claim on d06:
        # must PAUSE with STOP-EVIDENCE and unknown counts, NOT infer STOP-FUTILITY.
        seal, windows = make_series(1)
        w = windows[0]
        end_early(w, 5, "window_exhausted")
        w["claimed"] = "d06"
        w["rows"][5]["disposition"] = "pending"
        w["terminal"] = (w["terminal"][0] + 2, digest("dangling-5"))
        res = self.assert_result(
            (seal, windows), "PAUSE", stops=("STOP-EVIDENCE",),
            raw_valid=5, usable=None, supported=None, retained=None,
            slots=("candidate",) * 5 + ("pending",) + ("unused",) * 6 + ("pending",) * 24,
        )
        self.assertNotIn("STOP-FUTILITY", res["stops"])

    def test_partial_replay_breach_and_anchor_and_replay_contradictions(self):
        # A ledger-valid row also lacks the required converged replay.
        seal, windows = make_series(1)
        windows[0]["rows"][0].update(
            replay=search(trigger=WALL, cells=855_001, failed=True, all_detected=False, fits=())
        )
        self.assert_result((seal, windows), "VOID",
                           stops=("STOP-EVIDENCE", "STOP-R9-RATIO", "STOP-WALL-REPLAY"))

        # Replay wall timeout with failed=False -> contradictory (adds STOP-EVIDENCE).
        seal, windows = make_series(1)
        windows[0]["rows"][0].update(
            replay=search(trigger=WALL, cells=100, failed=False, all_detected=False, fits=())
        )
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE", "STOP-WALL-REPLAY"))

        # Replay cells > 0 with empty fits -> contradictory (STOP-EVIDENCE).
        seal, windows = make_series(1)
        windows[0]["rows"][0].update(
            disposition=INVALID,
            replay=search(cells=5, fits=(), all_detected=False),
        )
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",))

        # Replay 60 fits (> 59) -> contradictory (STOP-EVIDENCE).
        seal, windows = make_series(1)
        windows[0]["rows"][0].update(
            disposition=INVALID,
            replay=search(fits=(True,) * 60, all_detected=True),
        )
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",))

        # Replay 0 cells with 59 False fits on ordinary-invalid -> clean non-support; on valid -> pause.
        seal, windows = make_series(1)
        windows[0]["rows"][0].update(
            disposition=INVALID,
            replay=search(cells=0, fits=(False,) * 59, all_detected=False),
        )
        self.assert_result((seal, windows), "AFTER_W1", stops=(), usable=11, supported=11)

        windows[0]["rows"][0]["disposition"] = "valid"
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",), usable=None, supported=None)

        # 2 cluster-only unresolved + 1 extreme unresolved in same day -> BOTH clock stops.
        seal, windows = make_series(1)
        clock_failure(windows[0]["rows"][0], CLUSTER[0])
        clock_failure(windows[0]["rows"][1], CLUSTER[1])
        clock_failure(windows[0]["rows"][2], EXTREME_CODE)
        self.assert_result(
            (seal, windows), "PAUSE",
            stops=("STOP-CLOCK-CLUSTER", "STOP-CLOCK-EXTREME"),
            usable=9, supported=9,
        )

        # Valid row with resolved stored anchor but unresolved replay -> unresolved slot + STOP-EVIDENCE.
        seal, windows = make_series(1)
        windows[0]["rows"][0]["replay"] = "clock_anchor_unresolved"
        res = self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",), raw_valid=12)
        self.assertEqual(res["slots"][0], "unresolved")

    def test_adverse_battery_day_and_non_curable_prefix_stops(self):
        # Battery-failed W1 gives exact STOP-BATTERY-FAIL without spurious STOP-FUTILITY or STOP-CADENCE,
        # while still collecting STOP-CADENCE-CLUSTER.
        seal, windows = make_series(1)
        w = windows[0]
        w["battery"] = "battery_float_confounded"
        for r in w["rows"][:2]:
            r["disposition"] = INVALID
            r["elapsed_ns"] = (FRAME, 151_000_000)
        res = self.assert_result(
            (seal, windows), "PAUSE",
            stops=("STOP-BATTERY-FAIL", "STOP-CADENCE-CLUSTER"),
            raw_valid=10, usable=0, supported=0,
        )
        self.assertNotIn("STOP-FUTILITY", res["stops"])
        self.assertNotIn("STOP-CADENCE", res["stops"])

        # W2 STOP-SUPPORT cannot be cured by a 12/12 W3, and W3 adds STOP-EVIDENCE.
        seal, windows = make_series(3)
        for r in windows[0]["rows"][6:]:
            r.update(disposition=INVALID, replay=search(all_detected=False, fits=(True,) * 58 + (False,)))
        for r in windows[1]["rows"][1:]:
            r.update(disposition=INVALID)
        for r in windows[1]["rows"][5:]:
            r.update(replay=search(all_detected=False, fits=(True,) * 58 + (False,)))
        self.assert_result(
            (seal, windows), "PAUSE",
            stops=("STOP-EVIDENCE", "STOP-SUPPORT"),
            raw_valid=19, usable=19, supported=23, retained=None,
        )

    # Exact thresholds, representation limits and structural pauses.
    # Each case isolates one rule: nothing else in the input stops or refuses.

    def beside_malformed_start(self, **row):
        """One window whose start is malformed, so only the bounded scan can answer."""
        seal, windows = make_series(1)
        windows[0]["actual"] = 7
        windows[0]["rows"][3].update(disposition=INVALID, **row)
        return seal, windows

    def stops_of(self, pair):
        return self.reduce(*pair, pacific=self.pacific)["stops"]

    def test_half_budget_equality_passes_in_reduction_and_scan(self):
        for cells, breach in ((855_000, False), (855_001, True)):
            with self.subTest(cells=cells):
                seal, windows = make_series(1)
                windows[0]["rows"][3].update(disposition=INVALID, capture=(WALL, cells))
                res = self.assert_result((seal, windows), "VOID", required=("STOP-WALL-CAPTURE",))
                self.assertEqual("STOP-R9-RATIO" in res["stops"], breach)
                res = self.assert_result(self.beside_malformed_start(capture=(WALL, cells)),
                                         "VOID", required=("STOP-WALL-CAPTURE",))
                self.assertEqual("STOP-R9-RATIO" in res["stops"], breach)
        # A trigger-free replay at exactly half is no witness at all.
        self.assert_reject(self.beside_malformed_start(replay=search(cells=855_000)))
        self.assert_result(self.beside_malformed_start(replay=search(cells=855_001)),
                           "VOID", required=("STOP-R9-RATIO",))

    def test_scan_accepts_exactly_64_rows_and_64_keys(self):
        for extra, kept in ((52, True), (53, False)):
            with self.subTest(rows=12 + extra):
                seal, windows = self.beside_malformed_start(capture=(WALL, 1))
                windows[0]["rows"] += tuple({"extra": i} for i in range(extra))
                if kept:
                    self.assert_result((seal, windows), "VOID", required=("STOP-WALL-CAPTURE",))
                else:
                    self.assert_reject((seal, windows))
        for extra, kept in ((51, True), (52, False)):
            with self.subTest(window_keys=13 + extra):
                seal, windows = self.beside_malformed_start(capture=(WALL, 1))
                windows[0].update({f"extra-{i}": None for i in range(extra)})
                if kept:
                    self.assert_result((seal, windows), "VOID", required=("STOP-WALL-CAPTURE",))
                else:
                    self.assert_reject((seal, windows))

    def test_foreign_key_disqualifies_only_that_scanned_replay(self):
        bound = {"trigger": CELL, "cells": 1_710_000}
        self.assert_result(self.beside_malformed_start(replay=dict(bound)),
                           "VOID", required=("STOP-R9-CELL",))
        self.assert_reject(self.beside_malformed_start(replay={**bound, "extra": 1}))
        # The capture witness on the same row still stands.
        self.assert_result(
            self.beside_malformed_start(capture=(WALL, 1), replay={**bound, "extra": 1}),
            "VOID", stops=("STOP-EVIDENCE", "STOP-WALL-CAPTURE"))

    def test_representation_limits_accept_the_largest_allowed_input(self):
        seal, windows = make_series(1)
        windows[0]["rows"][0]["elapsed_ns"] = (400_000_000,) + (FRAME,) * 65_535
        self.assert_result((seal, windows), "AFTER_W1", stops=(), usable=12)
        windows[0]["rows"][0]["elapsed_ns"] += (FRAME,)
        self.assert_reject((seal, windows))

        # 64 fit flags are representable. What they mean is decided elsewhere.
        seal, windows = make_series(1)
        windows[0]["rows"][0].update(disposition=INVALID, replay=search(fits=(True,) * 64))
        self.assertEqual(len(self.reduce(seal, windows, pacific=self.pacific)["slots"]), 36)
        windows[0]["rows"][0]["replay"] = search(fits=(True,) * 65)
        self.assert_reject((seal, windows))

        for field in ("session", "attempt"):
            for length, accepted in ((256, True), (257, False)):
                with self.subTest(field=field, length=length):
                    seal, _ = make_series(0)
                    plan = seal["roster"][2]
                    if field == "session":
                        plan["session"] = "s" * length
                    else:
                        plan["attempts"] = plan["attempts"][:11] + ("a" * length,)
                    if accepted:
                        self.assert_result((seal, ()), "BEFORE_W1", stops=())
                    else:
                        self.assert_reject((seal, ()))

    def test_two_sessions_cannot_share_a_date(self):
        seal, _ = make_series(0)
        self.assert_result((seal, ()), "BEFORE_W1", stops=())
        seal["roster"][1].update(date=DATES[0], scheduled=DATES[0] + "T09:00:00-08:00")
        self.assert_reject((seal, ()))

    def test_slow_cluster_starts_strictly_above_150_ms(self):
        seal, windows = make_series(1)
        for row in windows[0]["rows"][:2]:
            row["elapsed_ns"] = (400_000_000, 150_000_000, 150_000_000)
        self.assert_result((seal, windows), "AFTER_W1", stops=(), usable=12)
        for row in windows[0]["rows"][:2]:
            row.update(disposition=INVALID, elapsed_ns=(400_000_000, 150_000_000, 150_000_001))
        self.assertIn("STOP-CADENCE-CLUSTER", self.stops_of((seal, windows)))

    def test_day_median_is_never_taken_over_an_incomplete_or_adverse_day(self):
        def slow_day(finals=12):
            seal, windows = make_series(1)
            for row in windows[0]["rows"][:7]:
                row.update(disposition=INVALID, elapsed_ns=(400_000_000, 200_000_000, 200_000_000))
            if finals < 12:
                end_early(windows[0], finals)
            return seal, windows

        self.assertIn("STOP-CADENCE", self.stops_of(slow_day()))  # control: a complete passing day

        seal, windows = slow_day()
        windows[0]["battery"] = "battery_float_confounded"
        self.assertNotIn("STOP-CADENCE", self.stops_of((seal, windows)))

        seal, windows = slow_day()
        windows[0]["rows"][11]["recording"] = None
        self.assertNotIn("STOP-CADENCE", self.stops_of((seal, windows)))

        seal, windows = slow_day(9)
        windows[0].update(state="open", abort_reason=None, terminal=None)
        for row in windows[0]["rows"][9:]:
            row["disposition"] = "pending"
        self.assertNotIn("STOP-CADENCE", self.stops_of((seal, windows)))

        seal, windows = slow_day(9)
        windows[0]["rows"][9]["disposition"] = "pending"
        sequence, pin = windows[0]["terminal"]
        windows[0].update(claimed="d10", terminal=(sequence + 2, pin))
        self.assertNotIn("STOP-CADENCE", self.stops_of((seal, windows)))

        for pair in (slow_day(), (seal, windows)):
            self.assertIn("STOP-CADENCE-CLUSTER", self.stops_of(pair))

    def test_open_session_and_empty_exhaustion_each_pause_on_their_own(self):
        # Battery, clocks and the start are all supplied, so only the named rule can pause.
        seal, windows = make_series(1)
        end_early(windows[0], 5, "open")
        windows[0]["battery"] = "pass"
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",))

        seal, windows = make_series(2)
        end_early(windows[1], 0)
        windows[1].update(actual=windows[1]["scheduled"], battery="pass")
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",))
        seal, windows = make_series(2)  # control: one final makes the same early end clean
        end_early(windows[1], 1)
        self.assert_result((seal, windows), "AFTER_W2", stops=())

    def test_empty_day_with_unknown_battery_keeps_counts_unknown(self):
        seal, windows = make_series(1)
        end_early(windows[0], 0)
        self.assertIsNone(windows[0]["battery"])
        self.assert_result((seal, windows), "PAUSE", stops=("STOP-EVIDENCE",),
                           raw_valid=0, usable=None, supported=None)


if __name__ == "__main__":
    unittest.main()
