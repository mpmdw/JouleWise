"""Synthetic checks for the shared time zone, blind stops and fallback inventory."""

from __future__ import annotations

import ast
from copy import deepcopy
from datetime import datetime
import inspect
from io import BytesIO
import struct
import traceback
import unittest
from zoneinfo import ZoneInfo

from joulewise import followup_blind, followup_timing
from joulewise.followup_blind import reduce_blind
from joulewise.followup_timing import project_timing
from tests.contracts.physical_followups.test_followup_blind import (
    CELL, CLUSTER, FRAME, INVALID, METHOD, WALL, counts, end_early, search, series,
)
from tests.contracts.physical_followups.test_followup_timing import (
    PACIFIC, assign_stamp, digest, invented_series,
)

EXPECTED_RESULT_KEYS = frozenset({
    "decision", "stops", "slots", "raw_valid", "usable", "supported", "retained",
})


class Hostile:
    """Any rendering, comparison, hashing, or truth test fails immediately."""

    def _boom(self, *args, **kwargs):
        raise AssertionError("untrusted value was inspected")

    __repr__ = __str__ = __bool__ = __eq__ = __ne__ = __lt__ = __gt__ = _boom
    __len__ = __iter__ = __int__ = __float__ = __index__ = __format__ = _boom
    __hash__ = None


class CollidingKeyTrap:
    """Hash-colliding non-str key that fails if __eq__ is ever invoked."""

    def __init__(self, target_key: str):
        self._hash = hash(target_key)
        self.armed = False

    def __hash__(self) -> int:
        return self._hash

    def __eq__(self, other: object) -> bool:
        if self.armed:
            raise AssertionError("foreign key __eq__ was invoked")
        return self is other

    def _boom(self, *args, **kwargs):
        raise AssertionError("foreign key was inspected")

    __repr__ = __str__ = __bool__ = _boom


class SubZoneInfo(ZoneInfo):
    pass


def _fixed_pst8_tzif_bytes() -> bytes:
    """Minimal in-memory TZif v2 payload with fixed UTC-8 (no DST, no I/O)."""
    hdr = b"TZif2" + b"\x00" * 15 + struct.pack(">6I", 0, 0, 0, 0, 1, 4)
    body = struct.pack(">iBB", -28800, 0, 0) + b"PST\x00"
    return hdr + body + hdr + body + b"\nPST8\n"


def _paired_synthetic(seal, days, *, pacific):
    """Build synthetic blind windows from synthetic timing projections only."""
    _, windows = series(len(days))
    projections = project_timing(seal, days, pacific=pacific)
    for day, window, fields in zip(days, windows, projections, strict=True):
        window.update(
            registration=day["registration"],
            session=day["session"],
            prior=day["prior"],
            opening=day["opening"][0],
            terminal=day["terminal"],
            **fields,
        )
        for row, attempt in zip(window["rows"], day["attempts"], strict=True):
            row.update(attempt=attempt, content=digest("content-" + attempt))
    return windows


def _zoneinfo_calls(module) -> list[str]:
    """Return any AST Call sites invoking ZoneInfo or ZoneInfo.* in module."""
    tree = ast.parse(inspect.getsource(module))
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "ZoneInfo":
            hits.append(f"line {node.lineno}: ZoneInfo(...)")
        elif isinstance(func, ast.Attribute) and (
            func.attr == "ZoneInfo"
            or (isinstance(func.value, ast.Name) and func.value.id == "ZoneInfo")
        ):
            hits.append(f"line {node.lineno}: {ast.unparse(func)}(...)")
    return hits


class FollowupV2Contract(unittest.TestCase):
    """Shared invariants for followup_timing and followup_blind."""

    def _assert_scrubbed_refusal(self, expected_msg: str, entry_name: str, fn, *args, **kwargs):
        try:
            fn(*args, **kwargs)
        except ValueError as caught:
            err = caught
        else:
            self.fail(f"expected ValueError({expected_msg!r})")
        self.assertIs(type(err), ValueError)
        self.assertEqual(err.args, (expected_msg,))
        self.assertIsNone(err.__cause__)
        self.assertIsNone(err.__context__)
        self.assertTrue(err.__suppress_context__)
        frames = []
        tb = err.__traceback__
        while tb is not None:
            frames.append(tb.tb_frame.f_code.co_name)
            tb = tb.tb_next
        self.assertEqual(frames[-1], entry_name)
        return err

    def _assert_salvage(
        self,
        seal,
        windows,
        expected_stops: tuple[str, ...],
        expected_unresolved: int,
        *,
        pacific=PACIFIC,
        check_unmutated: bool = True,
    ):
        """Enforce full V13 salvage invariants on every fallback VOID."""
        before = deepcopy((seal, windows)) if check_unmutated else None
        first = reduce_blind(seal, windows, pacific=pacific)
        second = reduce_blind(seal, windows, pacific=pacific)
        self.assertEqual(first, second)
        if check_unmutated:
            self.assertEqual((seal, windows), before)
        self.assertIs(type(first), dict)
        self.assertEqual(set(first), EXPECTED_RESULT_KEYS)
        self.assertEqual(first["decision"], "VOID")
        self.assertIs(type(first["stops"]), tuple)
        self.assertIn("STOP-EVIDENCE", first["stops"])
        self.assertEqual(first["stops"], tuple(sorted(set(first["stops"]))))
        self.assertEqual(first["stops"], expected_stops)
        self.assertIs(type(first["slots"]), tuple)
        self.assertEqual(len(first["slots"]), 36)
        self.assertLessEqual(set(first["slots"]), {"unresolved", "pending"})
        expected_slots = ("unresolved",) * expected_unresolved + ("pending",) * (36 - expected_unresolved)
        self.assertEqual(first["slots"], expected_slots)
        for key in ("raw_valid", "usable", "supported", "retained"):
            self.assertIsNone(first[key], key)
        return first

    # Z1-Z6: Explicit authenticated preloaded Pacific zone

    def test_zone_contract_explicit_pacific_and_no_internal_zoneinfo_calls(self):
        # Z6: Neither module calls ZoneInfo(...) anywhere (import or call time).
        for module in (followup_blind, followup_timing):
            self.assertEqual(_zoneinfo_calls(module), [], module.__name__)

        # Z1: Keyword-only pacific parameter is required on reduce_blind.
        sig = inspect.signature(reduce_blind)
        self.assertIn("pacific", sig.parameters)
        param = sig.parameters["pacific"]
        self.assertEqual(param.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(param.default, inspect.Parameter.empty)
        seal0, _ = series(0)
        with self.assertRaises(TypeError):
            reduce_blind(seal0, ())  # type: ignore[call-arg]

        # Z4: One synthetic in-memory fixed -08:00 ZoneInfo drives both modules.
        fixed_pst = ZoneInfo.from_file(BytesIO(_fixed_pst8_tzif_bytes()), key="America/Los_Angeles")
        seal, days = invented_series(2)
        custom_sched = "2031-03-09T08:00:00-08:00"
        seal["roster"][1]["scheduled"] = custom_sched
        days[1]["scheduled"] = custom_sched
        assign_stamp(days[1], datetime.fromisoformat(custom_sched).timestamp())
        seal["roster"][2]["scheduled"] = "2031-11-02T01:30:00-08:00"

        windows = _paired_synthetic(seal, days, pacific=fixed_pst)
        verdict = reduce_blind(seal, windows, pacific=fixed_pst)
        self.assertEqual(verdict["decision"], "AFTER_W2")
        self.assertEqual(verdict["stops"], ())

        # Z5: The Z4 seal refuses under standard Pacific rules in both modules.
        self._assert_scrubbed_refusal(
            "timing_input", "project_timing",
            project_timing, seal, days, pacific=PACIFIC,
        )
        self._assert_scrubbed_refusal(
            "blind_input", "reduce_blind",
            reduce_blind, seal, windows, pacific=PACIFIC,
        )

        # Z2 & Z3: None, str, alias key, subclass, and keyless from_file refuse even with a void.
        alias_zone = ZoneInfo.from_file(BytesIO(_fixed_pst8_tzif_bytes()), key="US/Pacific")
        keyless_zone = ZoneInfo.from_file(BytesIO(_fixed_pst8_tzif_bytes()))
        windows[0]["rows"][0].update(disposition=INVALID, capture=(WALL, 10), replay=None)
        for bad_zone in (None, "America/Los_Angeles", alias_zone, keyless_zone, SubZoneInfo("America/Los_Angeles")):
            with self.subTest(bad_zone=repr(bad_zone)):
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind",
                    reduce_blind, seal, windows, pacific=bad_zone,
                )
        self._assert_scrubbed_refusal(
            "timing_input", "project_timing",
            project_timing, seal, (), pacific=keyless_zone,
        )

    # V1, V9, V10, V11, V12, V13: Non-string keys, extra windows, and bounded oversize skip

    def test_void_salvage_non_string_keys_extra_windows_and_oversize_skip(self):
        # V1: Extra int or colliding trap key on window or row never erases bound VOID.
        for target in ("window_int", "window_trap", "row_int", "row_trap"):
            with self.subTest(target=target):
                seal, windows = series(1)
                w0 = dict(windows[0])
                rows = list(w0["rows"])
                r0 = dict(rows[0], disposition=INVALID, capture=(WALL, 300), replay=None)
                rows[0] = r0
                w0["rows"] = tuple(rows)
                has_trap = target.endswith("_trap")
                if target == "window_int":
                    w0[42] = None
                elif target == "window_trap":
                    key = CollidingKeyTrap("registration")
                    w0[key] = Hostile()
                    key.armed = True
                elif target == "row_int":
                    r0[42] = None
                else:
                    key = CollidingKeyTrap("slot")
                    r0[key] = Hostile()
                    key.armed = True
                self._assert_salvage(
                    seal, (w0,), ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), 12,
                    check_unmutated=not has_trap,
                )

        # V9: Oversize sibling window (73 keys or 65 rows) or sibling row (70 keys) is skipped,
        # preserving bound VOID in eligible W1.
        with self.subTest(v9="w2_73_keys"):
            seal, windows = series(2)
            windows[0]["rows"][0].update(disposition=INVALID, capture=(WALL, 300), replay=None)
            w2_73_keys = deepcopy(windows[1])
            for i in range(60):
                w2_73_keys[f"extra_{i}"] = i
            self.assertEqual(len(w2_73_keys), 73)
            self._assert_salvage(seal, (windows[0], w2_73_keys), ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), 24)

        with self.subTest(v9="w2_65_rows"):
            seal, windows = series(2)
            windows[0]["rows"][0].update(disposition=INVALID, capture=(WALL, 300), replay=None)
            w2_65_rows = deepcopy(windows[1])
            w2_65_rows["rows"] = w2_65_rows["rows"] + ({"k": 1},) * 53
            self.assertEqual(len(w2_65_rows["rows"]), 65)
            self._assert_salvage(seal, (windows[0], w2_65_rows), ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), 24)

        with self.subTest(v9="sibling_row_70_keys"):
            seal, windows = series(1)
            windows[0]["rows"][0].update(disposition=INVALID, capture=(WALL, 300), replay=None)
            w1_sibling_70_keys = deepcopy(windows[0])
            sib_row = dict(w1_sibling_70_keys["rows"][1])
            for i in range(60):
                sib_row[f"extra_{i}"] = i
            self.assertEqual(len(sib_row), 70)
            w1_sibling_70_keys["rows"] = (w1_sibling_70_keys["rows"][0], sib_row) + w1_sibling_70_keys["rows"][2:]
            self._assert_salvage(seal, (w1_sibling_70_keys,), ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), 12)

        # V10: Witness inside an oversize 65-row tuple, 73-key window, or 70-key row is skipped -> refuse.
        seal, windows = series(1)
        windows[0]["rows"][0].update(disposition=INVALID, capture=(WALL, 10), replay=None)
        w_65_rows = deepcopy(windows[0])
        w_65_rows["rows"] = w_65_rows["rows"] + ({"k": 1},) * 53
        w_73_keys = deepcopy(windows[0])
        for i in range(60):
            w_73_keys[f"extra_{i}"] = i
        w_row_70 = deepcopy(windows[0])
        r0_70 = dict(w_row_70["rows"][0])
        for i in range(60):
            r0_70[f"extra_{i}"] = i
        w_row_70["rows"] = (r0_70,) + w_row_70["rows"][1:]
        for label, bad_win in (("rows_65", w_65_rows), ("window_73_keys", w_73_keys), ("row_70_keys", w_row_70)):
            with self.subTest(v10=label):
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind",
                    reduce_blind, seal, (bad_win,), pacific=PACIFIC,
                )

        # V11: W1 void + 15 None entries (16 total) -> VOID, 36 unresolved.
        with self.subTest(v11="windows_16_with_void"):
            self._assert_salvage(
                seal, (windows[0],) + (None,) * 15, ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), 36,
            )

        # V12: W1 void + 16 None entries (17 total) or non-tuple outer list -> refuse.
        for label, bad_windows in (
            ("windows_17", (windows[0],) + (None,) * 16),
            ("windows_list", [windows[0]]),
        ):
            with self.subTest(v12=label):
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind",
                    reduce_blind, seal, bad_windows, pacific=PACIFIC,
                )

    # V2-V8, V13: Replay witness boundaries and non-witnesses

    def test_void_salvage_replay_boundaries_and_non_witnesses(self):
        # V2 & V3: Closed-key replay with damaged/missing sibling fields proves R9 stops.
        for label, mutate, has_hostile in (
            ("fits_none", lambda r: r.update(fits=None), False),
            ("failed_int", lambda r: r.update(failed=1), False),
            ("fits_hostile", lambda r: r.update(fits=Hostile()), True),
            ("fits_missing", lambda r: r.pop("fits"), False),
            ("fits_list", lambda r: r.update(fits=[]), False),
            ("all_detected_missing", lambda r: r.pop("all_detected"), False),
        ):
            with self.subTest(replay_case=label):
                seal, windows = series(1)
                row = windows[0]["rows"][0]
                rep = search(trigger=CELL, cells=1_710_000, failed=False, all_detected=False, fits=())
                mutate(rep)
                row.update(disposition=INVALID, capture="no_projection", replay=rep)
                self._assert_salvage(
                    seal, windows, ("STOP-EVIDENCE", "STOP-R9-CELL", "STOP-R9-RATIO"), 12,
                    check_unmutated=not has_hostile,
                )
                row["capture"] = (WALL, 0)
                self._assert_salvage(
                    seal, windows,
                    ("STOP-EVIDENCE", "STOP-R9-CELL", "STOP-R9-RATIO", "STOP-WALL-CAPTURE"),
                    12,
                    check_unmutated=not has_hostile,
                )

        # V4: Foreign key 'pulses' disqualifies replay without touching Hostile; capture still salvages.
        with self.subTest(v4="foreign_pulses_refuse"):
            seal, windows = series(1)
            row = windows[0]["rows"][0]
            row["replay"]["cells"] = 855_001
            row["replay"]["pulses"] = Hostile()
            self._assert_scrubbed_refusal(
                "blind_input", "reduce_blind", reduce_blind, seal, windows, pacific=PACIFIC,
            )
        with self.subTest(v4="foreign_pulses_plus_capture_wall"):
            seal, windows = series(1)
            row = windows[0]["rows"][0]
            row["replay"]["cells"] = 855_001
            row["replay"]["pulses"] = Hostile()
            row["capture"] = (WALL, 0)
            self._assert_salvage(
                seal, windows, ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), 12, check_unmutated=False,
            )

        # V5: Replay missing cells or missing trigger is never a witness.
        for missing_key in ("cells", "trigger"):
            with self.subTest(v5_missing=missing_key):
                seal, windows = series(1)
                rep = search(trigger=CELL, cells=1_710_000, failed=False, all_detected=False, fits=())
                del rep[missing_key]
                windows[0]["rows"][0].update(disposition=INVALID, capture="no_projection", replay=rep)
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind", reduce_blind, seal, windows, pacific=PACIFIC,
                )

        # V6: Replay wall_deadline with fits=None: 5 cells refuses; 855,001 cells salvages STOP-R9-RATIO.
        with self.subTest(v6="wall_5_cells_refuse"):
            seal, windows = series(1)
            windows[0]["rows"][0].update(
                disposition=INVALID, capture="no_projection",
                replay=search(trigger=WALL, cells=5, failed=True, all_detected=False, fits=None),
            )
            self._assert_scrubbed_refusal(
                "blind_input", "reduce_blind", reduce_blind, seal, windows, pacific=PACIFIC,
            )
        with self.subTest(v6="wall_855001_cells_void"):
            seal, windows = series(1)
            windows[0]["rows"][0].update(
                disposition=INVALID, capture="no_projection",
                replay=search(trigger=WALL, cells=855_001, failed=True, all_detected=False, fits=None),
            )
            self._assert_salvage(seal, windows, ("STOP-EVIDENCE", "STOP-R9-RATIO"), 12)

        # V7: Non-witness capture/replay shapes and recording=False refuse cleanly.
        for label, mutate in (
            ("cap_3tuple", lambda r: r.update(capture=(WALL, 10, 0), replay=None)),
            ("cap_list", lambda r: r.update(capture=[WALL, 10], replay=None)),
            ("cap_bool_count", lambda r: r.update(capture=(WALL, True), replay=None)),
            ("cap_bypass_900k", lambda r: r.update(capture=("invalid_anchor_bypass", 900_000), replay=None)),
            ("rep_unknown_trig", lambda r: r.update(replay=search(trigger="other", cells=900_000))),
            ("recording_false_wall", lambda r: r.update(
                recording=False, elapsed_ns=None, anchor=None, capture=(WALL, 10), replay=None,
            )),
        ):
            with self.subTest(v7=label):
                seal, windows = series(1)
                windows[0]["rows"][0].update(disposition=INVALID)
                mutate(windows[0]["rows"][0])
                del windows[0]["rows"][1]["replay"]
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind", reduce_blind, seal, windows, pacific=PACIFIC,
                )

        # V8: Unbound wall capture beside one malformed field refuses cleanly.
        for label, mutate in (
            ("wrong_reg", lambda s, w: w[0].update(registration=digest("other-reg"))),
            ("unsealed_session", lambda s, w: w[0].update(session="unsealed")),
            ("other_slot_attempt", lambda s, w: w[0]["rows"][0].update(attempt=s["roster"][0]["attempts"][1])),
            ("non_digest_content", lambda s, w: w[0]["rows"][0].update(content="not-a-digest")),
        ):
            with self.subTest(v8=label):
                seal, windows = series(1)
                windows[0]["rows"][0].update(disposition=INVALID, capture=(WALL, 10), replay=None)
                del windows[0]["rows"][1]["replay"]
                mutate(seal, windows)
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind", reduce_blind, seal, windows, pacific=PACIFIC,
                )

    # S1-S6: Fallback 36 positions prefix closure

    def test_fallback_36_positions_prefix_closure(self):
        # S1-S6: Fallback 36 positions prefix closure
        seal, windows = series(3)
        w1, w2, w3 = windows
        w1_bad = deepcopy(w1)
        w1_bad["rows"][0].update(disposition=INVALID, capture=(WALL, 10), replay=None)
        del w1_bad["rows"][1]["replay"]

        w2_void = deepcopy(w2)
        w2_void["rows"][1].update(disposition=INVALID, capture=(WALL, 10), replay=None)

        w3_void = deepcopy(w3)
        w3_void["rows"][0].update(disposition=INVALID, capture=(WALL, 10), replay=None)

        w1_void = deepcopy(w1)
        w1_void["rows"][0].update(disposition=INVALID, capture=(WALL, 10), replay=None)
        w3_wrong_reg = deepcopy(w3)
        w3_wrong_reg["registration"] = digest("wrong-reg")

        cases = (
            ("S1_w1_bad", (w1_bad,), 12),
            ("S2_w2_only", (w2_void,), 24),
            ("S2_none_w2", (None, w2_void), 24),
            ("S3_w3_only", (w3_void,), 36),
            ("S3_w1_w3", (w1, w3_void), 36),
            ("S3_four_none", (w1, w2, w3_void, None), 36),
            ("S3_four_dup", (w1, w2, w3_void, deepcopy(w1)), 36),
            ("S4_w3_clean_w1_void", (w3, w1_void), 36),
            ("S5_w3_wrong_reg_w1_void", (w3_wrong_reg, w1_void), 24),
            ("S6_w1_void_dup", (w1_void, deepcopy(w1_void)), 24),
        )
        for label, seq, unresolved in cases:
            with self.subTest(pos=label):
                self._assert_salvage(seal, seq, ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), unresolved)

    # O1-O5: Open and stopped session boundaries

    def test_open_and_stopped_session_boundaries(self):
        # O1: (open_W1,) with 5 finals -> PAUSE, STOP-EVIDENCE, counts None, 31 pending.
        with self.subTest(case="O1"):
            seal, windows = series(1)
            end_early(windows[0], 5, "open")
            res = reduce_blind(seal, windows, pacific=PACIFIC)
            self.assertEqual(res["decision"], "PAUSE")
            self.assertEqual(res["stops"], ("STOP-EVIDENCE",))
            self.assertIsNone(res["usable"])
            self.assertIsNone(res["supported"])
            self.assertIsNone(res["retained"])
            self.assertEqual(res["slots"], ("candidate",) * 5 + ("pending",) * 31)

        # O2: (open_W1, W2) refuses in both reduce_blind and project_timing.
        with self.subTest(case="O2_blind"):
            seal, windows = series(2)
            end_early(windows[0], 5, "open")
            self._assert_scrubbed_refusal(
                "blind_input", "reduce_blind", reduce_blind, seal, windows, pacific=PACIFIC,
            )
        with self.subTest(case="O2_timing"):
            t_seal, t_days = invented_series(2)
            open_d1 = {**t_days[0], "terminal": None, "edges": (t_days[0]["edges"][0],)}
            self._assert_scrubbed_refusal(
                "timing_input", "project_timing", project_timing, t_seal, (open_d1, t_days[1]), pacific=PACIFIC,
            )

        # O3: (open_W1_void, W2) and (open_W1, W2_void) -> VOID, 24 unresolved / 12 pending.
        for void_idx in (0, 1):
            with self.subTest(case=f"O3_void_in_{void_idx}"):
                s, w = series(2)
                end_early(w[0], 5, "open")
                w[void_idx]["rows"][0].update(disposition=INVALID, capture=(WALL, 10), replay=None)
                self._assert_salvage(s, w, ("STOP-EVIDENCE", "STOP-WALL-CAPTURE"), 24)

        # O4: (open_W1, W2 with battery non-pass) refuses (no pause salvage).
        with self.subTest(case="O4"):
            seal, windows = series(2)
            end_early(windows[0], 5, "open")
            windows[1]["battery"] = "battery_float_confounded"
            self._assert_scrubbed_refusal(
                "blind_input", "reduce_blind", reduce_blind, seal, windows, pacific=PACIFIC,
            )

        # O5: W1 foreign abort followed by linked clean W2 -> PAUSE with STOP-EVIDENCE.
        with self.subTest(case="O5"):
            seal, windows = series(2)
            end_early(windows[0], 6, "writer_exit_before_slot_finalization")
            shift = windows[0]["terminal"][0] - windows[1]["prior"][0]
            windows[1]["prior"] = windows[0]["terminal"]
            windows[1]["opening"] += shift
            for row in windows[1]["rows"]:
                row["sequence"] += shift
            windows[1]["terminal"] = (windows[1]["terminal"][0] + shift, windows[1]["terminal"][1])
            res_o5 = reduce_blind(seal, windows, pacific=PACIFIC)
            self.assertEqual(res_o5["decision"], "PAUSE")
            self.assertIn("STOP-EVIDENCE", res_o5["stops"])

    # X1-X9: Third-date window_exhausted close and hold rules

    def test_third_date_window_exhausted_close_and_holds(self):
        def make_w3(w1_pair, w2_pair, n_finals, reason="window_exhausted"):
            seal, windows = series(3)
            counts(windows[0], *w1_pair)
            counts(windows[1], *w2_pair)
            end_early(windows[2], n_finals, reason)
            return seal, windows

        # X1: W1+W2 = 19/24, W3 exhausted after 1 valid final -> BLIND_CLOSE, 20 retained, 11 unused.
        seal, windows = make_w3((12, 12), (7, 12), 1)
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"], res["retained"], res["supported"]),
                         ("BLIND_CLOSE", (), 20, 25))
        self.assertEqual(res["slots"][24:], ("retained",) + ("unused",) * 11)

        # X2: W1+W2 = 19/24, W3 exhausted after 1 unsupported invalid final -> BLIND_CLOSE, 19 retained, 24 support.
        seal, windows = make_w3((12, 12), (7, 12), 1)
        windows[2]["rows"][0].update(
            disposition=INVALID,
            replay=search(all_detected=False, fits=(True,) * 58 + (False,)),
        )
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"], res["retained"], res["supported"]),
                         ("BLIND_CLOSE", (), 19, 24))
        self.assertEqual(res["slots"][24:], (INVALID,) + ("unused",) * 11)

        # X3: W3 exhausted with 0 finals -> PAUSE, STOP-EVIDENCE.
        seal, windows = make_w3((12, 12), (7, 12), 0)
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual(res["decision"], "PAUSE")
        self.assertIn("STOP-EVIDENCE", res["stops"])

        # X4: W3 foreign abort reason, 5 finals -> PAUSE, STOP-EVIDENCE.
        seal, windows = make_w3((12, 12), (7, 12), 5, "writer_exit_before_slot_finalization")
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual(res["decision"], "PAUSE")
        self.assertIn("STOP-EVIDENCE", res["stops"])

        # X5: W3 exhausted, 1 final, 18 usable / 25 support total -> PAUSE, STOP-MEMBERS.
        seal, windows = make_w3((12, 12), (5, 12), 1)
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"], res["retained"]), ("PAUSE", ("STOP-MEMBERS",), None))

        # X6: W3 exhausted, 1 final, 23 usable / 23 support total -> PAUSE, STOP-SUPPORT.
        seal, windows = make_w3((12, 12), (10, 10), 1)
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"], res["retained"]), ("PAUSE", ("STOP-SUPPORT",), None))

        # X7: W3 exhausted, 3 finals, dangling claim on d04 -> PAUSE, STOP-EVIDENCE, counts None.
        seal, windows = make_w3((12, 12), (7, 12), 3)
        windows[2]["claimed"] = "d04"
        windows[2]["rows"][3]["disposition"] = "pending"
        seq, dig = windows[2]["terminal"]
        windows[2]["terminal"] = (seq + 2, dig)
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual(res["decision"], "PAUSE")
        self.assertIn("STOP-EVIDENCE", res["stops"])
        self.assertIsNone(res["usable"])
        self.assertIsNone(res["supported"])
        self.assertIsNone(res["retained"])

        # X8: W3 exhausted, 3 finals, actual=None -> PAUSE, STOP-EVIDENCE.
        seal, windows = make_w3((12, 12), (7, 12), 3)
        windows[2]["actual"] = None
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual(res["decision"], "PAUSE")
        self.assertIn("STOP-EVIDENCE", res["stops"])

        # X9: W1+W2 = 24/24, W3 exhausted, 11 valid finals -> BLIND_CLOSE, 35 retained, 1 unused.
        seal, windows = make_w3((12, 12), (12, 12), 11)
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"], res["retained"], res["supported"]),
                         ("BLIND_CLOSE", (), 35, 35))
        self.assertEqual(res["slots"][24:], ("retained",) * 11 + ("unused",))

    # F1-F11: Exact floor boundaries and close-identity invariant

    def test_floor_boundaries_and_close_identity(self):
        cases = (
            (((5, 12),), "PAUSE", ("STOP-FUTILITY",), None),                       # F1
            (((6, 6),), "AFTER_W1", (), None),                                     # F2
            (((6, 12), (0, 12)), "PAUSE", ("STOP-FUTILITY",), None),               # F3
            (((6, 6), (1, 6)), "AFTER_W2", (), None),                              # F4
            (((6, 6), (1, 5)), "PAUSE", ("STOP-SUPPORT",), None),                  # F5
            (((6, 6), (1, 6), (12, 12)), "BLIND_CLOSE", (), 19),                   # F6
            (((6, 6), (1, 6), (11, 12)), "PAUSE", ("STOP-MEMBERS",), None),        # F7
            (((7, 7), (1, 5), (11, 11)), "PAUSE", ("STOP-SUPPORT",), None),        # F8
            (((6, 6), (1, 6), (11, 11)), "PAUSE", ("STOP-MEMBERS", "STOP-SUPPORT"), None),  # F9
            (((12, 12), (12, 12)), "AFTER_W2", (), None),                          # F10
        )
        for pairs, expected_dec, expected_stops, expected_ret in cases:
            with self.subTest(pairs=pairs):
                seal, windows = series(len(pairs))
                for w, (u, s) in zip(windows, pairs, strict=True):
                    counts(w, u, s)
                res = reduce_blind(seal, windows, pacific=PACIFIC)
                self.assertEqual((res["decision"], res["stops"], res["retained"]),
                                 (expected_dec, expected_stops, expected_ret))
                if expected_dec != "BLIND_CLOSE":
                    self.assertNotIn("retained", res["slots"])

        # F11: Every (u1, u2, u3) with u1 >= 6 and full 12/12/12 support preserves close identity.
        seal, base_windows = series(3)
        for u1 in range(6, 13):
            for u2 in range(0, 13):
                w1, w2, w3 = deepcopy(base_windows)
                counts(w1, u1, 12)
                counts(w2, u2, 12)
                mid = reduce_blind(seal, (w1, w2), pacific=PACIFIC)
                self.assertNotIn("retained", mid["slots"])
                self.assertIsNone(mid["retained"])
                for u3 in range(0, 13):
                    w3_cur = deepcopy(w3)
                    counts(w3_cur, u3, 12)
                    res = reduce_blind(seal, (w1, w2, w3_cur), pacific=PACIFIC)
                    total = u1 + u2 + u3
                    if u1 + u2 >= 7 and total >= 19:
                        self.assertEqual(res["decision"], "BLIND_CLOSE")
                        self.assertEqual(res["raw_valid"], total)
                        self.assertEqual(res["usable"], total)
                        self.assertEqual(res["retained"], total)
                        self.assertEqual(res["slots"].count("retained"), total)
                    else:
                        self.assertEqual(res["decision"], "PAUSE")
                        self.assertIsNone(res["retained"])
                        self.assertNotIn("retained", res["slots"])

    # Independent stops on recording=None, valid non-convergent replay, inconsistent-anchor replay

    def test_independent_stops_on_incomplete_and_contradictory_rows(self):
        # recording=None with valid slow elapsed_ns -> STOP-CANDIDATE-FRAME + STOP-EVIDENCE.
        seal, windows = series(1)
        windows[0]["rows"][0].update(recording=None, elapsed_ns=(FRAME, 160_000_000, 160_000_000))
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"]), ("PAUSE", ("STOP-CANDIDATE-FRAME", "STOP-EVIDENCE")))
        self.assertEqual(res["slots"][0], "unresolved")

        # recording=None with extreme unresolved anchor -> STOP-CLOCK-EXTREME + STOP-EVIDENCE.
        seal, windows = series(1)
        windows[0]["rows"][0].update(
            disposition=INVALID, recording=None,
            anchor=(METHOD, "unknown", False, "clock_anchor_unresolved", "clock_rate_limit_exceeded"),
            capture=("invalid_anchor_bypass", 0), replay="clock_anchor_unresolved",
        )
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"]), ("PAUSE", ("STOP-CLOCK-EXTREME", "STOP-EVIDENCE")))

        # recording=None with valid unresolved anchor -> slot labeled unresolved.
        seal, windows = series(1)
        windows[0]["rows"][0].update(
            disposition="valid", recording=None,
            anchor=(METHOD, "unknown", False, "clock_anchor_unresolved", CLUSTER[0]),
            capture=("invalid_anchor_bypass", 0), replay="clock_anchor_unresolved",
        )
        self.assertEqual(reduce_blind(seal, windows, pacific=PACIFIC)["slots"][0], "unresolved")

        # 2 recording=True + 1 recording=None cluster unresolved anchors -> STOP-CLOCK-CLUSTER.
        seal, windows = series(1)
        for idx in range(3):
            windows[0]["rows"][idx].update(
                disposition=INVALID, recording=(idx < 2 or None),
                anchor=(METHOD, "unknown", False, "clock_anchor_unresolved", CLUSTER[idx]),
                capture=("invalid_anchor_bypass", 0), replay="clock_anchor_unresolved",
            )
        self.assertEqual(reduce_blind(seal, windows, pacific=PACIFIC)["stops"],
                         ("STOP-CLOCK-CLUSTER", "STOP-EVIDENCE"))

        # recording=None with anchor=None must not fabricate STOP-CLOCK-EXTREME.
        seal, windows = series(1)
        windows[0]["rows"][0].update(
            disposition=INVALID, recording=None, elapsed_ns=None,
            anchor=None, capture=None, replay=None,
        )
        self.assertEqual(reduce_blind(seal, windows, pacific=PACIFIC)["stops"], ("STOP-EVIDENCE",))

        # Ledger-valid row with non-convergent/incomplete deterministic replay adds STOP-EVIDENCE & unknown counts.
        for replay_fields, expected_stops in (
            (dict(trigger=CELL, cells=1_710_000, failed=False, all_detected=False, fits=()),
             ("STOP-EVIDENCE", "STOP-R9-CELL", "STOP-R9-RATIO")),
            (dict(trigger=None, cells=855_001, all_detected=False, fits=(True,) * 58 + (False,)),
             ("STOP-EVIDENCE", "STOP-R9-RATIO")),
        ):
            seal, windows = series(1)
            windows[0]["rows"][0].update(disposition="valid", capture="no_projection", replay=search(**replay_fields))
            res = reduce_blind(seal, windows, pacific=PACIFIC)
            self.assertEqual((res["decision"], res["stops"]), ("VOID", expected_stops))
            self.assertIsNone(res["usable"])
            self.assertIsNone(res["supported"])

        # Inconsistent anchor + contradictory replay dict -> BOTH STOP-CLOCK-EXTREME and STOP-EVIDENCE.
        seal, windows = series(1)
        windows[0]["rows"][0].update(
            disposition=INVALID,
            anchor=(METHOD + ".bad", "bounded", True, None, None),
            replay=search(trigger=None, cells=0, failed=False, all_detected=True, fits=(True,) * 60),
        )
        res = reduce_blind(seal, windows, pacific=PACIFIC)
        self.assertEqual((res["decision"], res["stops"]), ("PAUSE", ("STOP-CLOCK-EXTREME", "STOP-EVIDENCE")))

    # Ambient exception scrubbing, shared seal consistency, and normal representation bounds

    def test_refusal_scrubs_ambient_context_and_enforces_shared_bounds(self):
        # Ambient caller exception context must be completely scrubbed in both modules.
        seal, _ = series(0)
        t_seal, _ = invented_series(0)
        secret = "CALLER_PRIVATE_CONTEXT_8a1e4c"
        for msg, entry, call in (
            ("blind_input", "reduce_blind", lambda: reduce_blind({}, (), pacific=PACIFIC)),
            ("blind_input", "reduce_blind", lambda: reduce_blind(seal, (None,), pacific=PACIFIC)),
            ("timing_input", "project_timing", lambda: project_timing({}, (), pacific=PACIFIC)),
            ("timing_input", "project_timing", lambda: project_timing(t_seal, [], pacific=PACIFIC)),
        ):
            with self.subTest(ambient=entry, msg=msg):
                try:
                    raise RuntimeError(secret)
                except RuntimeError:
                    err = self._assert_scrubbed_refusal(msg, entry, call)
                self.assertNotIn(secret, "".join(traceback.format_exception(err)))

        # Shared whitespace-only IDs and >256-char IDs refused identically by both modules.
        for bad_id in ("   ", "s" * 257):
            for field in ("session", "attempt"):
                ts, _ = invented_series(0)
                bs, _ = series(0)
                if field == "session":
                    ts["roster"][2]["session"] = bad_id
                    bs["roster"][2]["session"] = bad_id
                else:
                    ts["roster"][2]["attempts"] = (bad_id,) + ts["roster"][2]["attempts"][1:]
                    bs["roster"][2]["attempts"] = (bad_id,) + bs["roster"][2]["attempts"][1:]
                self._assert_scrubbed_refusal(
                    "timing_input", "project_timing", project_timing, ts, (), pacific=PACIFIC,
                )
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind", reduce_blind, bs, (), pacific=PACIFIC,
                )

        # Unsigned 64-bit bounds and normal oversize bounds (elapsed_ns, fits, edges).
        top = 2**64 - 1
        s_ok, w_ok = series(1)
        w_ok[0]["clocks"] = ((0, 0), (top, top))
        self.assertEqual(reduce_blind(s_ok, w_ok, pacific=PACIFIC)["decision"], "AFTER_W1")

        for label, mutate in (
            ("clocks_u64", lambda w: w[0].update(clocks=((0, 0), (top + 1, top + 1)))),
            ("elapsed_u64", lambda w: w[0]["rows"][0].update(elapsed_ns=(FRAME, top + 1))),
            ("cells_u64", lambda w: w[0]["rows"][0]["replay"].update(cells=top + 1)),
            ("elapsed_len_65537", lambda w: w[0]["rows"][0].update(elapsed_ns=(FRAME,) * 65_537)),
            ("fits_len_65", lambda w: w[0]["rows"][0]["replay"].update(fits=(True,) * 65)),
        ):
            with self.subTest(bound=label):
                s, w = series(1)
                mutate(w)
                self._assert_scrubbed_refusal(
                    "blind_input", "reduce_blind", reduce_blind, s, w, pacific=PACIFIC,
                )

        t_seal, days = invented_series(1)
        days[0]["edges"] = (days[0]["edges"][0],) * 17
        self._assert_scrubbed_refusal(
            "timing_input", "project_timing", project_timing, t_seal, days, pacific=PACIFIC,
        )


if __name__ == "__main__":
    unittest.main()
