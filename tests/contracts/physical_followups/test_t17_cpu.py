"""Synthetic contracts and mathematical counterexamples for T17 S0 3x60s CPU census.

Public-safe, pure in-memory tests only. No host probes, OS process reads,
real identifiers, filesystem writes, network, or activation.
"""

from __future__ import annotations

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime
from fractions import Fraction
import hashlib
from importlib import import_module
import io
import math
import struct
import unittest
from unittest.mock import patch

from joulewise.hazards import base as hazard_base
from joulewise.hazards import contention
from scripts import t17_census, t17_launch, t17_storage, t17_terminal
from tests.contracts.physical_followups import test_t17_census as census_fx
from tests.contracts.physical_followups import test_t17_launch as launch_fx
from tests.contracts.physical_followups import test_t17_storage as storage_fx

try:
    gate = import_module("scripts.t17_cpu")
except ModuleNotFoundError as error:
    if error.name != "scripts.t17_cpu":
        raise
    gate = None


NS = 1_000_000_000
US = 1_000
QUANTUM_NS = 10_000_000  # 0.01 s Darwin ps TIME hundredths quantum
NOBODY_UID = 0xFFFFFFFE  # 4294967294: Darwin uid_t(-2)
BOOT = storage_fx.BOOT.lower()
UID = 901
OWNER_PID = 301
FOREIGN_PID = 410
T0_BASE = int(datetime.fromisoformat("2026-12-19T03:00:00-08:00").timestamp())
MONO_ORIGIN = 1_000_000 * NS
RAW_OFFSET = 5_000 * NS
IMPURE = (
    "builtins.open", "io.open", "os.open", "os.system", "os.kill",
    "subprocess.Popen", "socket.socket", "time.time", "time.monotonic_ns", "time.sleep",
)


def digest(label: str) -> str:
    return hashlib.sha256(("t17-cpu-fixture/" + label).encode()).hexdigest()


def stamp3(wall_ns: int, *, mono_shift: int = 0, raw_shift: int = 0) -> list[int]:
    mono = MONO_ORIGIN + (wall_ns - T0_BASE * NS) + mono_shift
    return [wall_ns, mono, mono + RAW_OFFSET + raw_shift]


def ceil_float(value: Fraction) -> float:
    f = float(value)
    return math.nextafter(f, math.inf) if Fraction(f) < value else f


def make_sequence(
    deltas_ns: list[int],
    *,
    pcpus: list[str] | None = None,
    t0_s: int = T0_BASE,
    gap_ns: int = 60 * NS,
    duration_ns: int = 20_000_000,
    owner_delta_ns: int = 20_000_000,
    owner_pcpu: str = "0.1",
    foreign_uid: int = 0,
    diagnostics: dict | None = None,
) -> tuple[dict, list[dict]]:
    n = len(deltas_ns)
    pcpus = pcpus or ["5.0"] * n
    step_ns = gap_ns + duration_ns
    last_start = t0_s * NS + 100_000_000 - duration_ns
    first_start = last_start - n * step_ns
    owner_birth = (first_start // NS - 1000) * 10**6
    done_w = first_start - 2 * NS
    begin_w = first_start - 300 * NS
    off_w = first_start - 700 * NS
    ctx = dict(
        scope=dict(attempt="T17-S0-a1", boot=BOOT, uid=UID,
                   release_sha256=digest("release"), reservation_sha256=digest("reservation")),
        preflight_begin=stamp3(begin_w)[:2],
        preflight_done=stamp3(done_w)[:2],
        network_off_ns=stamp3(off_w)[:2],
        storage_pre_tick_ns=stamp3(done_w)[1] - NS,
        allowed_t0=[t0_s - 300, t0_s + 300],
        owner=dict(pid=OWNER_PID, birth_us=owner_birth),
    )
    snaps = []
    cum_foreign, cum_owner, cum_init = 1_000_000_000, 100_000_000, 500_000_000
    for i in range(n + 1):
        w = first_start + i * step_ns
        if i > 0:
            cum_foreign += deltas_ns[i - 1]
            cum_owner += owner_delta_ns
            cum_init += 10_000_000
        s0 = stamp3(w)
        s1 = [c + duration_ns for c in s0]
        procs = [
            dict(pid=1, birth_us=(t0_s - 86_400) * 10**6, ppid=0, uid=0, pcpu="0.0", cpu_ns=cum_init),
            dict(pid=OWNER_PID, birth_us=owner_birth, ppid=1, uid=UID,
                 pcpu=owner_pcpu if i > 0 else "0.0", cpu_ns=cum_owner),
            dict(pid=FOREIGN_PID, birth_us=(t0_s - 3600) * 10**6, ppid=1, uid=foreign_uid,
                 pcpu=pcpus[i - 1] if i > 0 else "0.0", cpu_ns=cum_foreign),
        ]
        snaps.append(dict(boot=BOOT, started=s0, finished=s1, processes=procs,
                          source_sha256=digest(f"snap-{i}"), diagnostics=deepcopy(diagnostics)))
    return ctx, snaps


def _hsnap(start_s: float, end_s: float, rows: list[tuple], *, host=None) -> contention.Snapshot:
    s = hazard_base.Stamp(T0_BASE * NS + int(start_s * NS), MONO_ORIGIN + int(start_s * NS),
                          MONO_ORIGIN + int(start_s * NS))
    f = hazard_base.Stamp(T0_BASE * NS + int(end_s * NS), MONO_ORIGIN + int(end_s * NS),
                          MONO_ORIGIN + int(end_s * NS))
    parsed = {(pid, ls): dict(pid=pid, ppid=ppid, start_identity=ls, start_epoch_s=ep,
                              command=cmd, cumulative_cpu_seconds=cpu)
              for pid, ppid, ls, ep, cpu, cmd in rows}
    return contention.Snapshot(started=s, finished=f, rows=parsed, raw=None, error=None, host=host)


class MathematicalAndHistoricalCounterexamples(unittest.TestCase):
    """Inert executable counterexamples exercising unchanged existing code."""

    def test_host_tick_aliasing_and_post_host_cancellation_refute_absolute_coverage(self):
        # (A) 100 Hz statclock periodic aliasing: task executes for 4.9 ms inside each 10 ms period
        # phase-aligned strictly between tick instants -> 29.4 CPU-s over 60 s (49% >= 30%), yet 0 busy ticks!
        period_ms, work_ms, total_ms = 10.0, 4.9, 60_000
        tick_instants = [k * period_ms for k in range(int(total_ms / period_ms))]
        busy_ticks = sum(1 for t in tick_instants if (t % period_ms) >= 2.0 and (t % period_ms) < 2.0 + work_ms)
        true_cpu_s = (total_ms / period_ms) * (work_ms / 1000.0)
        self.assertEqual(busy_ticks, 0)
        self.assertAlmostEqual(true_cpu_s / 60.0, 0.49, places=6)

        # (B) Post-host surviving CPU cancels a 50% departed process in host_busy - sum(ps_deltas):
        # host reads at [0.0, 60.0] see departed D's 30 CPU-s (3000 ticks); surviving P burns +32 CPU-s
        # on 16 cores during [60.0, 62.0] AFTER host_after was read -> unattributed = 30 - 32 < 0!
        ls, ep = "Sat Dec 19 02:50:00 2026", float(T0_BASE - 600)
        h0 = [[0, 0, 100_000, 0] for _ in range(16)]
        h1 = [[3_000 if i == 0 else 0, 0, 106_000 - (3_000 if i == 0 else 0), 0] for i in range(16)]
        s0 = _hsnap(0.0, 0.02, [(1, 0, ls, ep, 1.0, "launchd"), (OWNER_PID, 1, ls, ep, 0.0, "owner"),
                                (411, 1, ls, ep, 0.0, "departedD"), (412, 1, ls, ep, 0.0, "survP")], host=h0)
        s1 = _hsnap(60.0, 62.0, [(1, 0, ls, ep, 1.0, "launchd"), (OWNER_PID, 1, ls, ep, 0.0, "owner"),
                                 (412, 1, ls, ep, 32.0, "survP")], host=h1)
        res = contention.interval(s0, s1, tree_roots=[OWNER_PID], include_kernel_task=True, limit=0.60)
        self.assertIs(res["clean"], True)
        self.assertLess(res["unattributed_cpu_s_per_s"], 0.0)

    def test_pcpu_vs_time_delta_complementary_modes_and_fixed_60s_anti_dilution(self):
        # Early 20 s 100% burst + 40 s idle: 60 s TIME delta = 33.33% (>= 30%),
        # while 1-min exponentially decaying pcpu decays to ~14.5% (< 30%).
        decayed_pcpu = (1.0 - math.exp(-20.0 / 60.0)) * math.exp(-40.0 / 60.0) * 100.0
        self.assertGreater(20.0 / 60.0, 0.30)
        self.assertLess(decayed_pcpu, 30.0)
        # Fixed-60 s denominator defeats interval stretching: 20 s burst in a 300 s stretched interval
        # averages to 6.67% over 300 s, yet charges 33.33% (>= 30%) to the fixed 60 s nominal span.
        self.assertLess(20.0 / 300.0, 0.30)
        self.assertGreater(20.0 / 60.0, 0.30)

    def test_contention_disagreements_and_same_second_lstart_reuse(self):
        ls, ep = "Sat Dec 19 02:59:00 2026", float(T0_BASE - 60)
        # Exact 30.0%: contention uses '>' (clean=True), t17_launch requires '< 30' (None).
        r_eq = contention.interval(
            _hsnap(0.0, 0.0, [(OWNER_PID, 1, ls, ep, 0.0, "o"), (FOREIGN_PID, 1, ls, ep, 0.0, "w")]),
            _hsnap(60.0, 60.0, [(OWNER_PID, 1, ls, ep, 0.0, "o"), (FOREIGN_PID, 1, ls, ep, 18.0, "w")]),
            tree_roots=[OWNER_PID], include_kernel_task=True, limit=0.30,
        )
        self.assertIs(r_eq["clean"], True)
        lc = launch_fx.ctx()
        lp = launch_fx.prepared(lc)
        lp["census"][0]["top_foreign_pct"] = r_eq["max_outside"]["cpu_s_per_s"] * 100.0
        self.assertIsNone(t17_launch.prepared(lc, lp))

        # Same-second PID reuse defeats (pid, lstart): 30.33% proc B passes as 29.50%.
        r_reuse = contention.interval(
            _hsnap(0.1, 0.1, [(OWNER_PID, 1, ls, ep, 0.0, "o"), (FOREIGN_PID, 1, ls, ep, 0.50, "A")]),
            _hsnap(60.1, 60.1, [(OWNER_PID, 1, ls, ep, 0.0, "o"), (FOREIGN_PID, 1, ls, ep, 18.20, "B")]),
            tree_roots=[OWNER_PID], include_kernel_task=True, limit=0.30,
        )
        self.assertIs(r_reuse["clean"], True)
        self.assertLess(r_reuse["max_outside"]["cpu_s_per_s"], 0.30)

        # contention.Dwell skips a regressed interval across a gap rejected by t17_launch.
        dwell = contention.Dwell({"cpu_limit_s_per_s": 0.30, "interval_s": 60, "clean_s": 180, "cap_s": 600},
                                 started_ns=0)
        for a, b, ok, err, u in ((0, 60 * NS, True, None, []),
                                 (60 * NS, 120 * NS, None, contention.REGRESSED_COUNTER_ERROR, [{"reason": "counter regressed"}]),
                                 (120 * NS, 180 * NS, True, None, []), (180 * NS, 240 * NS, True, None, [])):
            dwell.add({"interval": {"monotonic_ns": [a, b]}, "clean": ok, "error": err,
                       "outside_over_limit": [], "aggregate_over_limit": False, "unaccounted": u})
        self.assertTrue(dwell.ready)

    def test_darwin_nobody_uid_signed_int32_trap(self):
        raw = struct.pack("<I", NOBODY_UID)
        self.assertEqual(struct.unpack("<i", raw)[0], -2)
        self.assertEqual(struct.unpack("<I", raw)[0], 4294967294)

    def test_unchanged_t17_guards_baseline(self):
        lc = launch_fx.ctx()
        self.assertEqual(t17_launch.prepared(lc, launch_fx.prepared(lc)), launch_fx.expected(lc))
        self.assertIs(t17_storage.prepared(storage_fx.context(), storage_fx.original(), storage_fx.before()), True)
        self.assertIs(t17_census.clean(*census_fx.boundary("dispatch")), True)


class CpuAdmissionContract(unittest.TestCase):
    """Failing red tests for scripts.t17_cpu.project(ctx, snapshots)."""

    def setUp(self):
        self.assertIsNotNone(gate, "missing scripts.t17_cpu.project")

    def call_pure(self, ctx, snaps):
        saved = deepcopy((ctx, snaps))
        buf = io.StringIO()
        with ExitStack() as stack, redirect_stdout(buf), redirect_stderr(buf):
            guards = [stack.enter_context(patch(t, side_effect=AssertionError(t))) for t in IMPURE]
            result = gate.project(ctx, snaps)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual(buf.getvalue(), "")
        self.assertEqual((ctx, snaps), saved)
        return result

    def test_clean_projection_and_unchanged_guard_interoperability(self):
        ctx, snaps = make_sequence([6 * NS, 9 * NS, 3 * NS], pcpus=["10.0", "15.0", "5.0"])
        proj = self.call_pure(ctx, snaps)
        self.assertIsInstance(proj, dict)
        self.assertEqual(proj["schema"], "joulewise.t17.s0.a1.cpu_census.v1")
        self.assertEqual(proj["scope"], ctx["scope"])
        self.assertEqual(proj["t0"], T0_BASE)
        self.assertEqual(proj["qualifying_indices"], [0, 1, 2])
        self.assertEqual(proj["census_begin_ns"], proj["census"][0]["start"][1])

        # Plug directly into unchanged scripts.t17_launch.prepared and scripts.t17_storage.prepared.
        lc = launch_fx.ctx(t=proj["t0"], age=10)
        lc.update(ctx["scope"], owner_birth_us=ctx["owner"]["birth_us"], allowed_t0=ctx["allowed_t0"])
        self.assertEqual(lc["owner_pid"], ctx["owner"]["pid"])
        bw, bm = ctx["preflight_begin"]
        lc["reservation_begin"] = [bw - 500 * NS, bm - 500 * NS]
        # Cover the complete permitted T0 range, even when this fixture arms early.
        lc["last_arm"] = ctx["allowed_t0"][1]
        end_s = lc["last_arm"] + 600 + 10970 + lc["recovery_s"]
        lc["reservation_end"] = [end_s * NS, bm - 500 * NS + (end_s * NS - (bw - 500 * NS))]
        lp = launch_fx.prepared(lc)
        lp["begin"], lp["done"], lp["census"] = list(ctx["preflight_begin"]), list(ctx["preflight_done"]), deepcopy(proj["census"])
        lp["network_off"].update(epoch_s=ctx["network_off_ns"][0] / NS, monotonic_s=ctx["network_off_ns"][1] / NS)
        aw = lc["armed_at"] * NS
        am = proj["census"][2]["end"][1] + (aw - proj["census"][2]["end"][0])
        lp["at_arm"], lp["dispatch"] = [aw, am], [aw + 2 * NS, am + 2 * NS]
        self.assertIsNone(t17_launch.prepared(dict(lc, last_arm=lc["armed_at"]), lp))
        self.assertEqual(t17_launch.prepared(lc, lp), launch_fx.expected(lc))

        sc, so, sp = storage_fx.context(), storage_fx.original(), storage_fx.before()
        shift = ctx["storage_pre_tick_ns"] - sp["sample"]["tick"]
        sc["reserved_ns"] = lc["reservation_begin"][1]
        for obj in (sc, so, sp):
            obj["bound"].update({k: lc[k] for k in t17_terminal.BINDINGS})
        so["tick"] += shift
        sp["unmount"]["started_ns"] += shift
        sp["unmount"]["ended_ns"] += shift
        sp["started_ns"] += shift
        sp["sample"]["tick"] += shift
        sp["preflight_begin_ns"], sp["census_begin_ns"] = ctx["preflight_begin"][1], proj["census_begin_ns"]
        self.assertIs(t17_storage.prepared(sc, so, sp), True)

    def test_both_independent_conjuncts_observer_included_and_no_aggregate_cap(self):
        # Endpoint pcpu >= 30 fails even if TIME delta is 0.
        self.assertIsNone(self.call_pure(*make_sequence([0, 0, 0], pcpus=["5.0", "30.0", "5.0"])))
        # TIME delta >= 30% fails even if endpoint pcpu is 5.0.
        self.assertIsNone(self.call_pure(*make_sequence([0, 18 * NS, 0], pcpus=["5.0", "5.0", "5.0"])))
        # Observer itself is NOT exempted (fails on either pcpu >= 30 or TIME delta >= 30%).
        self.assertIsNone(self.call_pure(*make_sequence([0, 0, 0], owner_pcpu="30.0")))
        self.assertIsNone(self.call_pure(*make_sequence([0, 0, 0], owner_delta_ns=18 * NS)))
        # No aggregate cap: 10 processes each at 25.0% (250% total) pass.
        ctx, snaps = make_sequence([0, 0, 0], pcpus=["0.0", "0.0", "0.0"])
        for i, snap in enumerate(snaps):
            for k in range(10):
                snap["processes"].append(dict(
                    pid=700 + k, birth_us=(T0_BASE - 3600) * 10**6, ppid=1, uid=0,
                    pcpu="25.0" if i > 0 else "0.0", cpu_ns=i * 15 * NS,
                ))
        proj = self.call_pure(ctx, snaps)
        self.assertIsNotNone(proj)
        self.assertTrue(all(25.0 <= item["top_foreign_pct"] < 30.0 for item in proj["census"]))

    def test_exact_decimal_pcpu_quantum_and_directed_ceiling_rounding(self):
        # Exact decimal < 30: 29.999 passes, 30.0 fails, malformed pcpu refuses.
        self.assertIsNotNone(self.call_pure(*make_sequence([0, 0, 0], pcpus=["29.999", "29.999", "29.999"])))
        for bad in ("30.0", "30", "-0.1", "NaN", "inf", "1e1", " 5.0", "1\n", "٢.٥", "1"*65, "", 5.0, True):
            self.assertIsNone(self.call_pure(*make_sequence([0, 0, 0], pcpus=[bad, "0.0", "0.0"])))
        # +0.01 s Darwin ps TIME quantum: 17.99 s + 0.01 s = 18.00 s -> 30.0% -> FAILS.
        self.assertIsNone(self.call_pure(*make_sequence([17_990_000_000, 0, 0], pcpus=["0.0", "0.0", "0.0"])))
        # 17.94 s + 0.01 s = 17.95 s -> 29.916666...% -> PASSES with ceiling float >= exact Fraction.
        proj = self.call_pure(*make_sequence([17_940_000_000, 0, 0], pcpus=["0.0", "0.0", "0.0"]))
        self.assertIsNotNone(proj)
        exact = Fraction(100 * (17_940_000_000 + QUANTUM_NS), 60 * NS)
        self.assertEqual(proj["census"][0]["top_foreign_pct"], ceil_float(exact))
        self.assertGreaterEqual(Fraction(proj["census"][0]["top_foreign_pct"]), exact)

    def test_fixed_60s_denominator_prevents_stretch_and_midpoint_dilution(self):
        # Stretched 300 s interval with 18.0 s CPU (6% over 300 s, 30% over fixed 60 s) FAILS!
        self.assertIsNone(self.call_pure(*make_sequence([18 * NS, 0, 0], gap_ns=300 * NS, pcpus=["0.0"] * 3)))
        # Stretched 300 s interval with 12.0 s CPU charges >= 20% to fixed 60 s (NOT 4%) and PASSES.
        proj = self.call_pure(*make_sequence([12 * NS, 0, 0], gap_ns=300 * NS, pcpus=["0.0"] * 3))
        self.assertIsNotNone(proj)
        self.assertGreaterEqual(proj["census"][0]["top_foreign_pct"], 20.0)
        # Non-overlapping inner span < 60 s (58 s gap + 2 s duration = 60 s midpoint) REFUSES.
        self.assertIsNone(self.call_pure(*make_sequence([0, 0, 0], gap_ns=58 * NS, duration_ns=2 * NS)))

    def test_cross_uid_completeness_and_darwin_nobody_unsigned_uid(self):
        # Darwin built-in nobody (0xFFFFFFFE = 4294967294), UID_MAX (2147483647), root (0), other UIDs.
        for uid in (0, 88, UID + 1, 2147483647, NOBODY_UID):
            self.assertIsNotNone(self.call_pure(*make_sequence([6 * NS, 6 * NS, 6 * NS], foreign_uid=uid)))
            self.assertIsNone(self.call_pure(*make_sequence([18 * NS, 0, 0], foreign_uid=uid)))
        # Signed -2 or invalid high uids or bool refuse.
        for bad_uid in (-2, -1, 2147483648, 0xFFFFFFFD, 0xFFFFFFFF, 1 << 32, True):
            self.assertIsNone(self.call_pure(*make_sequence([0, 0, 0], foreign_uid=bad_uid)))
        # Unreadable cpu_ns=None (EPERM) or missing PID 1 refuses; optional PID 0 is charged normally.
        ctx, snaps = make_sequence([0, 0, 0])
        snaps[1]["processes"][2]["cpu_ns"] = None
        self.assertIsNone(self.call_pure(ctx, snaps))
        ctx, snaps = make_sequence([0, 0, 0])
        snaps[1]["processes"] = [p for p in snaps[1]["processes"] if p["pid"] != 1]
        self.assertIsNone(self.call_pure(ctx, snaps))
        ctx, snaps = make_sequence([0, 0, 0])
        for i, snap in enumerate(snaps):
            snap["processes"].append(dict(pid=0, birth_us=0, ppid=0, uid=0, pcpu="0.0", cpu_ns=i * 19 * NS))
        self.assertIsNone(self.call_pure(ctx, snaps))

    def test_pid_birth_reuse_missed_process_regression_and_departed_offender(self):
        # Same-second PID reuse: proc A (cpu 0.5 s) departs, proc B reuses PID 550 with b2 > b1
        # and burns 18.2 s -> must NOT subtract A's 0.5 s -> FAILS!
        ctx, snaps = make_sequence([0, 0, 0], pcpus=["0.0"] * 3)
        w0 = snaps[0]["started"][0]
        snaps[0]["processes"].append(dict(pid=550, birth_us=w0 // US - 100_000, ppid=1, uid=0, pcpu="0.0", cpu_ns=500_000_000))
        for i in range(1, 4):
            snaps[i]["processes"].append(dict(pid=550, birth_us=w0 // US + 400_000, ppid=1, uid=0,
                                              pcpu="5.0", cpu_ns=18_200_000_000))
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Pre-existing process missed by before snapshot -> incomplete -> None.
        ctx, snaps = make_sequence([0, 0, 0])
        snaps[1]["processes"].append(dict(pid=551, birth_us=snaps[0]["started"][0] // US - 10,
                                          ppid=1, uid=0, pcpu="0.0", cpu_ns=0))
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Counter regression (zombie -> 0) in trailing 3 refuses (never skipped).
        ctx, snaps = make_sequence([0, 0, 0])
        snaps[2]["processes"][2]["cpu_ns"] = snaps[1]["processes"][2]["cpu_ns"] - 1
        self.assertIsNone(self.call_pure(ctx, snaps))

        # Prior-interval offender (>= 30% in interval 0) departing in interval 1 breaks interval 1 -> None!
        ctx, snaps = make_sequence([0, 0, 0, 0], pcpus=["0.0"] * 4)
        offender_b = (T0_BASE - 3600) * 10**6
        snaps[0]["processes"].append(dict(pid=552, birth_us=offender_b, ppid=1, uid=0, pcpu="0.0", cpu_ns=0))
        snaps[1]["processes"].append(dict(pid=552, birth_us=offender_b, ppid=1, uid=0, pcpu="40.0", cpu_ns=24 * NS))
        # Offender absent in snaps[2..4] -> interval 1 cannot qualify -> only 2 trailing quiet intervals!
        self.assertIsNone(self.call_pure(ctx, snaps))

    def test_isolated_diagnostics_never_gate_pass_or_fail(self):
        ctx_a, snaps_a = make_sequence([3 * NS, 3 * NS, 3 * NS], diagnostics=None)
        ctx_b, snaps_b = make_sequence([3 * NS, 3 * NS, 3 * NS],
                                       diagnostics={"host_busy_pct": 999.0, "unattributed_pct": 99.0})
        proj_a, proj_b = self.call_pure(ctx_a, snaps_a), self.call_pure(ctx_b, snaps_b)
        self.assertIsNotNone(proj_a)
        self.assertIsNotNone(proj_b)
        self.assertEqual(proj_a["census"], proj_b["census"])
        # Diagnostics cannot clear a hard-gate failure.
        ctx_bad, snaps_bad = make_sequence([18 * NS, 0, 0], diagnostics={"clean": True, "host_busy_pct": 0.0})
        self.assertIsNone(self.call_pure(ctx_bad, snaps_bad))

    def test_earlier_busy_preserved_and_non_trailing_dirty_refuses(self):
        ctx, snaps = make_sequence([24 * NS, 6 * NS, 3 * NS, 3 * NS], pcpus=["40.0", "5.0", "5.0", "5.0"])
        proj = self.call_pure(ctx, snaps)
        self.assertIsNotNone(proj)
        self.assertEqual(len(proj["intervals"]), 4)
        self.assertIs(proj["intervals"][0]["qualifies"], False)
        self.assertEqual(proj["qualifying_indices"], [1, 2, 3])
        self.assertEqual(proj["census"][0]["start"], snaps[1]["finished"][:2])
        self.assertEqual(proj["census_begin_ns"], snaps[1]["finished"][1])
        # Trailing dirty or short sequence refuses.
        self.assertIsNone(self.call_pure(*make_sequence([3 * NS, 3 * NS, 3 * NS, 24 * NS])))
        self.assertIsNone(self.call_pure(*make_sequence([3 * NS, 3 * NS])))

    def test_sleep_clocks_off_settle_preflight_budget_and_legal_band(self):
        # Sleep divergence > 0.1 s (even in earlier interval) refuses.
        ctx, snaps = make_sequence([24 * NS, 3 * NS, 3 * NS, 3 * NS])
        for snap in snaps[1:]:
            snap["started"][2] += 100_000_001
            snap["finished"][2] += 100_000_001
        self.assertIsNone(self.call_pure(ctx, snaps))

        # D-186 OFF settle < 600 s (wall or mono), done > S0, storage tick >= S0, preflight > 3600 s.
        for idx in (0, 1):
            ctx, snaps = make_sequence([3 * NS, 3 * NS, 3 * NS])
            ctx["preflight_done"][idx] = snaps[0]["started"][idx] + 1
            self.assertIsNone(self.call_pure(ctx, snaps))
            ctx, snaps = make_sequence([3 * NS, 3 * NS, 3 * NS])
            ctx["network_off_ns"][idx] = snaps[0]["started"][idx] - 600 * NS + 1
            self.assertIsNone(self.call_pure(ctx, snaps))
            ctx, snaps = make_sequence([3 * NS, 3 * NS, 3 * NS])
            ctx["preflight_begin"][idx] = snaps[-1]["finished"][idx] - 3600 * NS - 1
            self.assertIsNone(self.call_pure(ctx, snaps))
        ctx, snaps = make_sequence([3 * NS, 3 * NS, 3 * NS])
        ctx["storage_pre_tick_ns"] = snaps[0]["started"][1]
        self.assertIsNone(self.call_pure(ctx, snaps))
        # Illegal PST band t0 refuses.
        bad_t0 = int(datetime.fromisoformat("2026-12-19T10:50:01-08:00").timestamp())
        self.assertFalse(t17_terminal._legal_plan(bad_t0))
        self.assertIsNone(self.call_pure(*make_sequence([3 * NS, 3 * NS, 3 * NS], t0_s=bad_t0)))

    def test_topology_owner_presence_and_strict_closed_keys(self):
        ctx, snaps = make_sequence([3 * NS, 3 * NS, 3 * NS])
        self.assertIsNotNone(self.call_pure(ctx, snaps))
        for mutate in (
            lambda c, s: c.update(observers=[]),
            lambda c, s: c.update(ignore_names=["claude"]),
            lambda c, s: c["scope"].update(boot=BOOT.upper()),
            lambda c, s: c["scope"].update(uid=True),
            lambda c, s: s[0]["processes"][1].update(uid=UID + 1),
            lambda c, s: s[0]["processes"][2].update(comm="claude"),
            lambda c, s: s[0]["processes"].append(deepcopy(s[0]["processes"][2])),
            lambda c, s: s[0]["processes"].append(dict(pid=800, birth_us=s[0]["processes"][2]["birth_us"] - 1,
                                                       ppid=FOREIGN_PID, uid=0, pcpu="0.0", cpu_ns=0)),
        ):
            cm, sm = deepcopy((ctx, snaps))
            mutate(cm, sm)
            self.assertIsNone(self.call_pure(cm, sm))


if __name__ == "__main__":
    unittest.main()
