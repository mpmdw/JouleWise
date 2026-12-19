"""Synthetic phase, stage and slot boundaries on the producer clock for each field."""

from __future__ import annotations

import math
import unittest

from scripts import t17_structure
from tests.contracts.physical_followups import test_t17_structure as st
from tests.contracts.physical_followups import test_t17_terminal as fx

NS = 10**9


def check_rejected(case: unittest.TestCase, ctx, files, label: str):
    probe = fx.Probe(ctx, files)
    probe.check(case, t17_structure.clean, False, structure=True)
    case.assertEqual(probe.called, [], f"{label}: smoke must not run on impossible timing")


class PhaseContainment(unittest.TestCase):
    """RED tests for duration/phase containment in scripts/t17_structure.py."""

    def test_setup_plus_cooldown_exceeds_pre_prefill_monotonic_span(self):
        """Reject L002 setup+cooldown=95.25 s despite only 81.99 s before prefill_start."""
        ctx, files = st.structure()
        sidecar = files[st.sidecar(2)]
        sidecar["slot_phase_wall_s"].update(setup=0.25, cooldown=95.0, benchmark=45.0, export=0.25)
        check_rejected(self, ctx, files, "L002 setup+cooldown=95.25 > 81.99")

        # Sharp boundary: 10 ns over prefill_start.monotonic_before_s - S0/NS
        ctx2, files2 = st.structure()
        sc2 = files2[st.sidecar(2)]
        step2 = files2[fx.RECEIPT]["steps"][fx.step_index(files2, "L002.a1")]
        pre_span = sc2["timing"]["prefill_start"]["monotonic_before_s"] - step2["started"]["monotonic_ns"] / NS
        sc2["slot_phase_wall_s"].update(setup=0.25, cooldown=pre_span - 0.25 + 1e-8, benchmark=45.0, export=0.25)
        check_rejected(self, ctx2, files2, "setup+cooldown 10 ns over pre_before - S0")

    def test_export_exceeds_post_decode_monotonic_span(self):
        """Reject L002 export=50.0 s despite only 37.259 s after decode_end."""
        ctx, files = st.structure()
        sidecar = files[st.sidecar(2)]
        sidecar["slot_phase_wall_s"].update(setup=0.25, cooldown=5.1, benchmark=70.0, export=50.0)
        check_rejected(self, ctx, files, "L002 export=50.0 > 37.259")

        # Sharp boundary: 10 ns over (S1 + 1)/NS - decode_end.monotonic_after_s
        ctx2, files2 = st.structure()
        sc2 = files2[st.sidecar(2)]
        step2 = files2[fx.RECEIPT]["steps"][fx.step_index(files2, "L002.a1")]
        post_span = (step2["ended"]["monotonic_ns"] + 1) / NS - sc2["timing"]["decode_end"]["monotonic_after_s"]
        sc2["slot_phase_wall_s"].update(setup=0.25, cooldown=5.1, benchmark=70.0, export=post_span + 1e-8)
        check_rejected(self, ctx2, files2, "export 10 ns over (S1+1)/NS - decode_end")

    def test_slot_phase_sum_exceeds_monotonic_step_span(self):
        """Reject L002 slot_phase_wall_s sum=150.35 s inside 150.25 s monotonic step."""
        ctx, files = st.structure()
        sidecar = files[st.sidecar(2)]
        # Sum = 150.35 <= attempt.wall_s (150.375), but > monotonic step span (150.25)!
        sidecar["slot_phase_wall_s"].update(setup=0.25, cooldown=5.1, benchmark=144.75, export=0.25)
        check_rejected(self, ctx, files, "L002 sum=150.35 > 150.25 monotonic step")

        # Sharp boundary: 10 ns over (S1 - S0 + 1)/NS
        ctx2, files2 = st.structure()
        sc2 = files2[st.sidecar(2)]
        step2 = files2[fx.RECEIPT]["steps"][fx.step_index(files2, "L002.a1")]
        step_span = (step2["ended"]["monotonic_ns"] - step2["started"]["monotonic_ns"] + 1) / NS
        sc2["slot_phase_wall_s"].update(setup=0.25, cooldown=5.1, benchmark=step_span - 5.6 + 1e-8, export=0.25)
        check_rejected(self, ctx2, files2, "slot sum 10 ns over monotonic step span")

    def test_phase_wait_exceeds_available_monotonic_time_large_period(self):
        """Reject minimum monotonic phase wait (~499.6365 s) > 81.99 s since step start."""
        ctx, files = st.structure()
        sc = files[st.sidecar(2)]
        spec = fx.schedule()["legs"][1]
        ref = sc["phase_reference"]
        start_epoch = sc["stamps"]["prefill_start_s"]
        period = 500.0
        phase = spec["phase_cmd"]
        quiet = sc["stamps"]["quiet_start_s"]
        earliest = quiet + 0.65
        # Period 500.0 s with phase origin just before earliest forces a ~499.6 s monotonic wait.
        epoch = quiet - 0.3635 - phase * period
        origin = epoch + phase * period
        target = origin + math.ceil((earliest - origin) / period) * period
        self.assertGreater(target - quiet, 400.0)
        ref.update(epoch_s=epoch, period_s=period, lower_epoch_s=epoch - 0.0001, upper_epoch_s=epoch + 0.0001)
        sc["start_target_epoch_s"] = target
        sc["projected_start_fraction"] = ((start_epoch - epoch) / period) % 1.0
        check_rejected(self, ctx, files, "phase wait > 400 s inside 81.99 s pre-prefill span")

    def test_phase_wait_ordinary_grid_impossible_short_step_lead(self):
        """Reject unchanged 0.125 s grid, minimum sleep 0.699 s despite only 0.1 s since step start."""
        ctx, files = st.structure()
        step2 = files[fx.RECEIPT]["steps"][fx.step_index(files, "L002.a1")]
        sc = files[st.sidecar(2)]
        # Shift prefill_start monotonic_before/after so prefill_start is only 0.1 s after step start
        # (keeping all monotonic ordering and wall ordering intact, setup=0, cooldown=0!)
        step_mono_s = step2["started"]["monotonic_ns"] / NS
        old_pre = sc["timing"]["prefill_start"]["monotonic_after_s"]
        shift = (old_pre - step_mono_s) - 0.1
        for p in sc["timing"].values():
            p["monotonic_before_s"] -= shift
            p["monotonic_after_s"] -= shift
        # Rebind ordering mono_ns consistently in row, sidecar, check, row_file
        ticks = {k: p["monotonic_after_s"] for k, p in sc["timing"].items()}
        order = dict(
            fence_call_mono_ns=round(ticks["prefill_fence_enter"] * 1e9),
            fence_return_mono_ns=round(ticks["prefill_complete"] * 1e9),
            decode_submit_mono_ns=round(ticks["decode_submit"] * 1e9),
            decode_submissions_before_fence=0,
        )
        gap = (order["decode_submit_mono_ns"] - order["fence_return_mono_ns"]) / 1e6
        sc["ordering"] = order
        sc["realized_gap_ms"] = gap
        sc["decode_prep_remaining_ms"] = (ticks["prefill_complete"] + 1.0 - ticks["decode_ready"]) * 1000
        sc["submit_call_ms"] = (ticks["decode_submitted"] - ticks["decode_submit"]) * 1000
        sc["slot_phase_wall_s"].update(setup=0.0, cooldown=0.0, benchmark=45.0, export=0.25)
        files[st.ROWS][2]["ordering"] = dict(order)
        files[st.row_file(2)]["ordering"] = dict(order)
        files[st.CHECKS]["runs"][1].update(
            ordering=dict(order),
            realized_gap_ms=gap,
            decode_prep_remaining_ms=sc["decode_prep_remaining_ms"],
            submit_call_ms=sc["submit_call_ms"],
        )
        # Check: wait_s = 0.699 s, overshoot = 0.001 s -> 0.700 s > 0.1 s available since step start!
        self.assertGreater(sc["start_target_epoch_s"] - sc["stamps"]["quiet_start_s"], 0.65)
        check_rejected(self, ctx, files, "ordinary 0.125 s grid 0.700 s wait inside 0.1 s step lead")

        # Also test combined setup + cooldown + wait + overshoot exceeding prefill_start - S0
        ctx2, files2 = st.structure()
        sc2 = files2[st.sidecar(2)]
        step2b = files2[fx.RECEIPT]["steps"][fx.step_index(files2, "L002.a1")]
        pre_after_span = sc2["timing"]["prefill_start"]["monotonic_after_s"] - step2b["started"]["monotonic_ns"] / NS
        # setup + cooldown = pre_after_span - 0.2 (passes M2a since < pre_before - S0, but + 0.7 s wait > pre_after_span!)
        sc2["slot_phase_wall_s"].update(setup=0.25, cooldown=pre_after_span - 0.45, benchmark=45.0, export=0.25)
        check_rejected(self, ctx2, files2, "setup+cooldown+phase_wait exceeds prefill_start - S0")

    def test_stage_wall_s_sum_and_pre_post_wall_containment(self):
        """Reject stage_wall_s exceeds same-clock wall bounds."""
        # W1: sum(stage_wall_s) = 165.0 > step wall span 150.25 (each individual <= 150.375)
        ctx, files = st.structure()
        files[st.sidecar(2)]["stage_wall_s"] = dict(prepare=80.0, cleanup=50.0, reduce=35.0)
        check_rejected(self, ctx, files, "W1: sum(stage_wall_s) > step wall span")

        # W2: pre-measured_run stage prepare=85.0 > quiet_start_s - step_start_epoch_s (81.29 s)
        ctx2, files2 = st.structure()
        files2[st.sidecar(2)]["stage_wall_s"] = dict(prepare=85.0, cleanup=1.0, reduce=0.5)
        check_rejected(self, ctx2, files2, "W2: pre-measured_run stage > quiet_start - step_start")

        # W3: post-measured_run stages cleanup+reduce=40.0 > step_end_epoch_s - decode_end_epoch_s (37.259 s)
        ctx3, files3 = st.structure()
        files3[st.sidecar(2)]["stage_wall_s"] = dict(prepare=2.0, cleanup=25.0, reduce=15.0)
        check_rejected(self, ctx3, files3, "W3: post-measured_run stages > step_end - decode_end")

    def test_measured_run_stage_must_enclose_request_wall_span(self):
        """Reject measured_run stage shorter than tokenize+generation_setup+(decode_end-quiet_start)."""
        ctx, files = st.structure()
        sc = files[st.sidecar(2)]
        # decode_end.epoch_s - quiet_start_s = 31.701 s; measured_run = 20.0 s is impossible!
        sc["stage_wall_s"] = dict(prepare=2.0, measured_run=20.0, cleanup=1.0, reduce=0.5)
        check_rejected(self, ctx, files, "W4: measured_run=20.0 < decode_end - quiet_start (31.701)")

        # measured_run covers decode_end - quiet_start (31.701) alone, but NOT + tokenize (5.0) + generation_setup (2.0)!
        ctx2, files2 = st.structure()
        sc2 = files2[st.sidecar(2)]
        sc2["request_phase_wall_s"].update(tokenize=5.0, generation_setup=2.0)
        sc2["stage_wall_s"] = dict(prepare=2.0, measured_run=35.0, cleanup=1.0, reduce=0.5)
        check_rejected(self, ctx2, files2, "W4: measured_run=35.0 < tokenize+gen_setup+(decode_end-quiet_start)=38.701")

    def test_request_phase_wall_s_pre_phases_exceed_pre_quiet_wall_span(self):
        """Reject tokenize+generation_setup exceed quiet_start_s - step_start_epoch_s."""
        ctx, files = st.structure()
        sc = files[st.sidecar(2)]
        # tokenize + generation_setup = 90.0 > quiet_start_s - step_start_epoch_s (81.29 s)
        sc["request_phase_wall_s"].update(tokenize=50.0, generation_setup=40.0)
        check_rejected(self, ctx, files, "W2: tokenize+generation_setup=90.0 > 81.29")

        # Combined pre_stages (prepare=50.0) + tokenize (40.0) = 90.0 > 81.29 (each alone <= 81.29)
        ctx2, files2 = st.structure()
        sc2 = files2[st.sidecar(2)]
        sc2["stage_wall_s"] = dict(prepare=50.0, cleanup=1.0, reduce=0.5)
        sc2["request_phase_wall_s"].update(tokenize=40.0)
        check_rejected(self, ctx2, files2, "W2: pre_stages+tokenize=90.0 > 81.29")

    def test_exact_stage_partition_and_separate_clocks(self):
        ctx, files = st.structure()
        s = files[st.sidecar(2)]
        step = files[fx.RECEIPT]["steps"][fx.step_index(files, "L002.a1")]
        start, end = (step[k]["epoch_s"] for k in ("started", "ended"))
        quiet = s["stamps"]["quiet_start_s"]
        decoded = s["timing"]["decode_end"]["epoch_s"]
        # Ordered, contiguous stages. Never subtract a wall from a monotonic stamp.
        ready = start + 65.1
        s["stage_wall_s"] = dict(
            validate=0.5, prepare=2.0, idle_baseline=(ready - 5.0) - (start + 2.5), warmup=5.0,
            measured_run=decoded - ready, idle_drift_sentinel=10.0, cleanup=20.0, reduce=end - (decoded + 30),
        )
        s["request_phase_wall_s"].update(tokenize=10.0, generation_setup=quiet - (ready + 10.0))
        fx.Probe(ctx, files).check(self, t17_structure.clean, True, structure=True, invoked=True)

    def test_floor_of_step_end_nanoseconds_allows_a_fraction_of_a_tick(self):
        for nanoseconds, ok in ((0.9, True), (2.0, False)):
            with self.subTest(ns=nanoseconds):
                ctx, files = st.structure()
                s = files[st.sidecar(2)]
                step = files[fx.RECEIPT]["steps"][fx.step_index(files, "L002.a1")]
                start = step["started"]["monotonic_ns"] / NS
                end = (step["ended"]["monotonic_ns"] + nanoseconds) / NS
                self.assertEqual(int(end * NS) == step["ended"]["monotonic_ns"], ok)
                before = start + 6
                after = s["timing"]["decode_end"]["monotonic_after_s"]
                s["slot_phase_wall_s"].update(setup=1.0, cooldown=5.0, benchmark=after - before,
                                             export=end - after)
                fx.Probe(ctx, files).check(self, t17_structure.clean, ok, structure=True, invoked=ok)
