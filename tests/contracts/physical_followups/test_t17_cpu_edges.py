"""Additional synthetic edge tests for scripts.t17_cpu.project.

Public-safe, pure in-memory tests only. No host probes, OS reads, live clocks,
real identifiers, filesystem writes, network, or activation.
"""

from __future__ import annotations

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from importlib import import_module
import io
import unittest
from unittest.mock import patch

from tests.contracts.physical_followups import test_t17_cpu as base

try:
    gate = import_module("scripts.t17_cpu")
except ModuleNotFoundError as error:
    if error.name != "scripts.t17_cpu":
        raise
    gate = None


NS = base.NS
US = base.US
INT64_MAX = (1 << 63) - 1


class _SubDict(dict):
    pass


class _SubList(list):
    pass


class _SubInt(int):
    pass


class _SubStr(str):
    pass


class _SubFloat(float):
    pass


class CpuEdgeCases(unittest.TestCase):
    """Focused edge cases covering exact contract decisions in d2cf88a77."""

    def setUp(self):
        self.assertIsNotNone(gate, "missing scripts.t17_cpu.project")

    def call_pure(self, ctx, snaps):
        saved = deepcopy((ctx, snaps))
        buf = io.StringIO()
        with ExitStack() as stack, redirect_stdout(buf), redirect_stderr(buf):
            guards = [stack.enter_context(patch(t, side_effect=AssertionError(t))) for t in base.IMPURE]
            result = gate.project(ctx, snaps)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual(buf.getvalue(), "")
        self.assertEqual((ctx, snaps), saved)
        return result

    def test_exact_return_schema_types_and_copy_isolation(self):
        ctx, snaps = base.make_sequence([3 * NS, 6 * NS, 9 * NS],
                                        diagnostics={"host_busy_pct": 12.5, "cpus": [1, 2]})
        proj = self.call_pure(ctx, snaps)
        self.assertIsNotNone(proj)
        self.assertEqual(
            set(proj.keys()),
            {"schema", "scope", "t0", "census_begin_ns", "census", "qualifying_indices", "intervals"},
        )
        self.assertIs(type(proj["t0"]), int)
        self.assertIs(type(proj["census_begin_ns"]), int)
        self.assertEqual(len(proj["census"]), 3)
        self.assertEqual(len(proj["intervals"]), 3)
        for row in proj["census"]:
            self.assertEqual(set(row.keys()), {"start", "end", "top_foreign_pct"})
            self.assertIs(type(row["top_foreign_pct"]), float)
        for row in proj["intervals"]:
            self.assertEqual(set(row.keys()), {"start", "end", "top_foreign_pct", "qualifies"})
            self.assertIs(type(row["top_foreign_pct"]), float)
            self.assertIs(type(row["qualifies"]), bool)
        # Mutating returned containers cannot mutate caller inputs or alias census/intervals.
        proj["scope"]["uid"] = 999
        proj["census"][0]["start"][0] = 0
        self.assertEqual(ctx["scope"]["uid"], base.UID)
        self.assertNotEqual(proj["intervals"][0]["start"][0], 0)

    def test_whole_sequence_counter_regression_before_trailing_samples_refuses(self):
        # 4 intervals: intervals 1, 2, 3 are clean, but interval 0 has a 1-ns counter regression.
        ctx, snaps = base.make_sequence([0, 3 * NS, 3 * NS, 3 * NS])
        snaps[1]["processes"][2]["cpu_ns"] = snaps[0]["processes"][2]["cpu_ns"] - 1
        self.assertIsNone(self.call_pure(ctx, snaps))

    def test_carry_over_veto_preserves_observed_maximum_and_allows_recovery(self):
        # 5 intervals (6 snaps): interval 0 offender at 40% departs in interval 1 (observed max 7.5%),
        # intervals 2, 3, 4 are clean -> qualifying_indices [2, 3, 4], interval 1 preserves 7.5!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS, 3 * NS, 3 * NS],
                                        pcpus=["5.0", "7.5", "5.0", "5.0", "5.0"])
        offender_b = (base.T0_BASE - 3600) * 10**6
        snaps[0]["processes"].append(dict(pid=552, birth_us=offender_b, ppid=1, uid=0, pcpu="0.0", cpu_ns=0))
        snaps[1]["processes"].append(dict(pid=552, birth_us=offender_b, ppid=1, uid=0, pcpu="5.0", cpu_ns=24 * NS))
        proj = self.call_pure(ctx, snaps)
        self.assertIsNotNone(proj)
        self.assertEqual(proj["qualifying_indices"], [2, 3, 4])
        self.assertIs(proj["intervals"][0]["qualifies"], False)
        self.assertGreaterEqual(proj["intervals"][0]["top_foreign_pct"], 40.0)
        self.assertIs(proj["intervals"][1]["qualifies"], False)
        self.assertEqual(proj["intervals"][1]["top_foreign_pct"], 7.5)
        self.assertEqual(proj["census"][0]["start"], snaps[2]["finished"][:2])

    def test_clock_divergence_cancellation_cumulative_drift_and_exact_edge(self):
        # Exact 100 ms sleep offset passes.
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        for snap in snaps[1:]:
            snap["started"][2] += 100_000_000
            snap["finished"][2] += 100_000_000
        self.assertIsNotNone(self.call_pure(ctx, snaps))

        # Cancelling +60 ms then -60 ms across endpoints (each <= 60 ms from first, spread 120 ms > 100 ms) refuses!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps[0]["finished"][2] += 60_000_000
        snaps[1]["finished"][2] -= 60_000_000
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Cumulative +40 ms per step (+120 ms total across S0..S3, each step <= 40 ms) refuses!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        for idx, snap in enumerate(snaps):
            snap["started"][2] += idx * 40_000_000
            snap["finished"][2] += idx * 40_000_000
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Negative divergence (-100_000_001 ns) refuses!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        for snap in snaps[1:]:
            snap["started"][2] -= 100_000_001
            snap["finished"][2] -= 100_000_001
        self.assertIsNone(self.call_pure(ctx, snaps))

    def test_signed_wall_steps_and_all_three_clocks_advance(self):
        # Forward wall step +40 s while monotonic only advances 30 s cannot earn 60 s credit!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        for snap in snaps[1:]:
            snap["started"][0] += 40 * NS
            snap["finished"][0] += 40 * NS
            snap["started"][1] -= 30 * NS
            snap["finished"][1] -= 30 * NS
            snap["started"][2] -= 30 * NS
            snap["finished"][2] -= 30 * NS
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Backward wall step inside a snapshot refuses.
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps[1]["finished"][0] = snaps[1]["started"][0] - 1
        self.assertIsNone(self.call_pure(ctx, snaps))

        # monotonic_raw failing to strictly advance between snapshots refuses.
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps[1]["started"][2] = snaps[0]["finished"][2]
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Process born after snapshot finished[0] (future birth) refuses.
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps[1]["processes"].append(dict(pid=610, birth_us=snaps[1]["finished"][0] // US + 1,
                                          ppid=1, uid=0, pcpu="0.0", cpu_ns=0))
        self.assertIsNone(self.call_pure(ctx, snaps))

    def test_fresh_source_digest_at_each_boundary(self):
        for i, j in ((0, 1), (0, 3), (1, 2)):
            ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
            snaps[j]["source_sha256"] = snaps[i]["source_sha256"]
            self.assertIsNone(self.call_pure(ctx, snaps))
        for bad in ("0" * 64, base.digest("upper").upper(), "a" * 63):
            ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
            snaps[2]["source_sha256"] = bad
            self.assertIsNone(self.call_pure(ctx, snaps))

    def test_surviving_uid_change_whole_history_reuse_and_pid0_pid1_invariants(self):
        # Surviving process changing UID (including in earlier interval 0) refuses!
        for new_uid in (base.UID, base.NOBODY_UID):
            ctx, snaps = base.make_sequence([24 * NS, 3 * NS, 3 * NS, 3 * NS])
            snaps[1]["processes"][2]["uid"] = new_uid
            self.assertIsNone(self.call_pure(ctx, snaps))

        # Return after apparent departure (present S0, absent S1, returns S2 with same birth) refuses!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        b0 = (base.T0_BASE - 3600) * 10**6
        row0 = dict(pid=560, birth_us=b0, ppid=1, uid=0, pcpu="0.0", cpu_ns=100)
        snaps[0]["processes"].append(deepcopy(row0))
        snaps[2]["processes"].append(deepcopy(row0))
        snaps[3]["processes"].append(deepcopy(row0))
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Time-reversed PID reuse across an intermediate gap refuses!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps[0]["processes"].append(dict(pid=561, birth_us=b0, ppid=1, uid=0, pcpu="0.0", cpu_ns=100))
        snaps[2]["processes"].append(dict(pid=561, birth_us=b0 - 1, ppid=1, uid=0, pcpu="0.0", cpu_ns=100))
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Valid PID reuse across a gap (b1 > b0 and born after S1.started) passes!
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps[0]["processes"].append(dict(pid=562, birth_us=b0, ppid=1, uid=0, pcpu="0.0", cpu_ns=100))
        b1 = snaps[1]["started"][0] // US + 1000
        snaps[2]["processes"].append(dict(pid=562, birth_us=b1, ppid=1, uid=0, pcpu="1.0", cpu_ns=1000))
        snaps[3]["processes"].append(dict(pid=562, birth_us=b1, ppid=1, uid=0, pcpu="1.0", cpu_ns=2000))
        self.assertIsNotNone(self.call_pure(ctx, snaps))

        # PID 1 birth_us change refuses.
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps[2]["processes"][0]["birth_us"] += 1
        self.assertIsNone(self.call_pure(ctx, snaps))

        # PID 0 present consistently with quiet CPU passes; PID 0 appearing late or disappearing refuses.
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        for i, snap in enumerate(snaps):
            snap["processes"].append(dict(pid=0, birth_us=0, ppid=0, uid=0, pcpu="0.0", cpu_ns=i * NS))
        self.assertIsNotNone(self.call_pure(ctx, snaps))
        snaps_drop = deepcopy(snaps)
        snaps_drop[2]["processes"] = [p for p in snaps_drop[2]["processes"] if p["pid"] != 0]
        self.assertIsNone(self.call_pure(ctx, snaps_drop))
        ctx_new0, snaps_new0 = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps_new0[1]["processes"].append(dict(pid=0, birth_us=0, ppid=0, uid=0, pcpu="0.0", cpu_ns=0))
        self.assertIsNone(self.call_pure(ctx_new0, snaps_new0))

    def test_bounded_ordinary_json_diagnostics_without_coercion(self):
        # Cycle in diagnostics refuses without RecursionError.
        cyc_d: dict = {}
        cyc_d["self"] = cyc_d
        cyc_l: list = []
        cyc_l.append(cyc_l)
        deep: dict = {}
        cur = deep
        for _ in range(18):
            nxt: dict = {}
            cur["n"] = nxt
            cur = nxt
        wide = {f"k{i}": i for i in range(4100)}

        for bad in (
            [], "diag", 1, True, {"v": float("nan")}, {"v": float("inf")}, {"v": -float("inf")},
            {"v": (1, 2)}, {"v": {1, 2}}, {"v": b"bytes"}, {"v": Decimal("1.0")},
            {"v": Fraction(1, 2)}, {"v": _SubInt(1)}, {"v": _SubStr("x")}, {"v": _SubFloat(1.0)},
            {"v": _SubList([1])}, {"v": _SubDict(a=1)}, _SubDict(a=1),
            {"v": "\ud800"}, {"\ud800": 1}, {"k" * 257: 1}, {"v": "x" * 4097},
            {"v": 1 << 64}, cyc_d, {"c": cyc_l}, deep, wide,
        ):
            ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
            snaps[1]["diagnostics"] = bad
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(buf):
                res = gate.project(ctx, snaps)
            self.assertEqual(buf.getvalue(), "")
            self.assertIsNone(res)

    def test_sub_ulp_pcpu_int64_cpu_ns_and_no_subclass_coercion(self):
        # Sub-ULP below 30 whose binary64 ceiling hits 30.0 must fail closed.
        self.assertIsNone(self.call_pure(*base.make_sequence([0, 0, 0], pcpus=["29.99999999999999999999", "0.0", "0.0"])))
        # Exact 64-byte valid decimal passes; 65-byte refuses.
        self.assertIsNotNone(self.call_pure(*base.make_sequence([0, 0, 0], pcpus=["29." + "0" * 61, "0.0", "0.0"])))
        self.assertIsNone(self.call_pure(*base.make_sequence([0, 0, 0], pcpus=["29." + "0" * 62, "0.0", "0.0"])))

        # Signed 64-bit cpu_ns boundaries: 0 and INT64_MAX (with delta 0) pass; -1 and INT64_MAX+1 refuse.
        ctx, snaps = base.make_sequence([0, 0, 0])
        for snap in snaps:
            snap["processes"][2]["cpu_ns"] = INT64_MAX
        self.assertIsNotNone(self.call_pure(ctx, snaps))
        for bad_cpu in (-1, INT64_MAX + 1, 0.0, True):
            ctx, snaps = base.make_sequence([0, 0, 0])
            snaps[1]["processes"][2]["cpu_ns"] = bad_cpu
            self.assertIsNone(self.call_pure(ctx, snaps))

        # Built-in subclasses rejected everywhere (no coercion).
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        self.assertIsNone(self.call_pure(_SubDict(ctx), snaps))
        self.assertIsNone(self.call_pure(ctx, _SubList(snaps)))
        ctx2, snaps2 = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        ctx2["scope"]["uid"] = _SubInt(base.UID)
        self.assertIsNone(self.call_pure(ctx2, snaps2))
        ctx3, snaps3 = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        snaps3[1]["processes"][2]["pcpu"] = _SubStr("5.0")
        self.assertIsNone(self.call_pure(ctx3, snaps3))

    def test_legal_band_and_allowed_t0_exact_edges(self):
        for clock, ok in (
            ("02:34:59", False), ("02:35:00", True), ("10:50:00", True), ("10:50:01", False),
            ("13:14:59", False), ("13:15:00", True), ("22:47:10", True), ("22:47:11", False),
        ):
            t0 = int(datetime.fromisoformat(f"2026-12-19T{clock}-08:00").timestamp())
            ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS], t0_s=t0)
            res = self.call_pure(ctx, snaps)
            self.assertIs(res is not None, ok, clock)

        # Exact allowed_t0 tight pin [t0, t0] passes; [t0+1, t0+1] and [t0-1, t0-1] refuse.
        ctx, snaps = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
        ctx["allowed_t0"] = [base.T0_BASE, base.T0_BASE]
        self.assertIsNotNone(self.call_pure(ctx, snaps))
        for bad_allowed in ([base.T0_BASE + 1, base.T0_BASE + 10], [base.T0_BASE - 10, base.T0_BASE - 1]):
            ctx_b, snaps_b = base.make_sequence([3 * NS, 3 * NS, 3 * NS])
            ctx_b["allowed_t0"] = bad_allowed
            self.assertIsNone(self.call_pure(ctx_b, snaps_b))


if __name__ == "__main__":
    unittest.main()
