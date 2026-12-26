"""Synthetic N1 timing, cadence envelope and schedule checks."""

from collections import Counter
from contextlib import ExitStack, redirect_stdout
from dataclasses import asdict
from datetime import date, datetime, timedelta
import io
from importlib.util import find_spec
from itertools import takewhile
import json
import math
import os
from pathlib import Path
import plistlib
import random
import re
from statistics import median
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise.adapters import n1_timing
from joulewise import n1_edge_analysis
from joulewise.adapters.mlx_runtime import MlxRuntimeAdapter
from joulewise.adapters.n1_mlx import N1MlxAdapter
from joulewise.adapters.n1_powermetrics import N1PowermetricsAdapter, phase_reference
from joulewise.adapters.n1_timing import EdgeOptions, PhaseReference, QUIET_WAIT_S, start_phase, whole_quiet_records
from joulewise.adapters.powermetrics import (
    PowermetricsTelemetryAdapter, anchor_records_from_powermetrics, parse_powermetrics_records,
)
from joulewise.bundle_read import TracePoint
from joulewise.cadence import kit, legs, meter, n1_edge as n1, queue
from joulewise.clock import FakeClock, SystemClock
from joulewise.interfaces import AdapterResult
from joulewise.schemas import AdmissionFailureAction, IdleBaseline, MeasurementQuality, RunStatus, TelemetryBackend
from joulewise.uncertainty_evidence import ACTIVE_CAPTURE_ANCHOR_METHOD, resolve_clock_evidence_deriver
from scripts import cadence_legs_runner as runner, launch_cadence_span as launcher, n1_edge_kit, n1_leg_runtime
from tests.test_mlx_runtime import FakeTokenizer, make_config


FROZEN = {"commit": "a" * 40, "paths": {"scripts/cadence_legs_runner.py": "b" * 64}}
WINDOW = [legs.parse_window(n1.BATCH_WINDOW)]
SOAK_WINDOW = [legs.parse_window(n1.SOAK_WINDOW)]
DATES = tuple(date(2026, 12, day) for day in (5, 5, 6, 6, 7))
REGISTRATION = Path(__file__).resolve().parents[1] / "docs/registrations/n1_edge_v1.md"


def epoch(local):
    return datetime.fromisoformat(local).replace(tzinfo=legs.LOCAL_ZONE).timestamp()


class RecordingClock(FakeClock):
    def __init__(self, *, first_wait_lateness_ms=0):
        super().__init__(1000)
        self.first_wait_lateness_ms = first_wait_lateness_ms
        self.wakes = []

    def sleep(self, seconds):
        if not self.wakes:
            seconds += self.first_wait_lateness_ms / 1000
        super().sleep(seconds)
        self.wakes.append(self.stamp().monotonic_after_s)


def sample_gap(clock, gap_ms, prepare_decode, synchronize=lambda _stream: None):
    events = {}
    mx = SimpleNamespace(argmax=lambda *args, **kwargs: "token", eval=lambda *args: None,
                         synchronize=synchronize)
    sampler = n1_timing.SynchronizedSampler(
        None, mx, "stream", clock, gap_ms, lambda e: events.__setitem__(e.phase, e.metadata), lambda: 0,
    )
    sampler("prefill")
    prepare_decode()
    sampler("lookahead")
    return events


class GapDeadlineTests(unittest.TestCase):
    def test_gap_is_anchored_to_fence_return_across_preparation_and_overrun(self):
        self.assertEqual(n1_timing.GAP_PREP_LEAD_MS, 20)
        for prep_ms, expected_gap, sleep_count in (
            (0, 1000, 2), (8, 1000, 2), (12, 1000, 2), (19.9, 1000, 2),
            (22, 1002, 1), (30, 1010, 1),
        ):
            with self.subTest(prep_ms=prep_ms):
                clock = RecordingClock()
                events = sample_gap(clock, 1000, lambda: FakeClock.sleep(clock, prep_ms / 1000))
                order = n1_leg_runtime._ordering(events)
                self.assertEqual(order["decode_submit_mono_ns"] - order["fence_return_mono_ns"],
                                 expected_gap * 1_000_000)
                self.assertEqual(clock.wakes, [1000.980, 1001.000][:sleep_count])
                self.assertEqual(events["gap_idle_end"]["prep_lead_ms"], 20)
                self.assertAlmostEqual(events["decode_ready"]["remaining_ms"], 20 - prep_ms)

    def test_first_wait_lateness_does_not_move_the_gap_deadline(self):
        for lateness_ms, prep_ms, remaining_ms, gap_ms in (
            (2, 8, 10, 1000),
            (8, 8, 4, 1000),
            (19, 0, 1, 1000),
            (19, 8, -7, 1007),
        ):
            with self.subTest(lateness_ms=lateness_ms, prep_ms=prep_ms):
                clock = RecordingClock(first_wait_lateness_ms=lateness_ms)
                events = sample_gap(clock, 1000, lambda: FakeClock.sleep(clock, prep_ms / 1000))
                fence_s = events["prefill_complete"]["monotonic_after_s"]
                self.assertAlmostEqual(clock.wakes[0] - fence_s, (980 + lateness_ms) / 1000)
                order = n1_leg_runtime._ordering(events)
                self.assertEqual(order["decode_submit_mono_ns"] - order["fence_return_mono_ns"],
                                 gap_ms * 1_000_000)
                self.assertAlmostEqual(events["decode_ready"]["remaining_ms"], remaining_ms)
                self.assertEqual(clock.wakes[1:], [fence_s + 1] if remaining_ms > 0 else [])

    def test_latency_before_the_fence_return_moves_the_deadline(self):
        clock = RecordingClock()
        events = sample_gap(clock, 1000, lambda: None, lambda _stream: FakeClock.sleep(clock, .012))
        order = n1_leg_runtime._ordering(events)
        self.assertEqual(order["decode_submit_mono_ns"] - order["fence_return_mono_ns"], 1_000_000_000)
        self.assertAlmostEqual(clock.wakes[0] - events["prefill_complete"]["monotonic_after_s"], .980)

    def test_sync0_does_not_wait_or_emit_decode_ready(self):
        clock = RecordingClock()
        events = sample_gap(clock, 0, lambda: None)
        self.assertEqual(clock.wakes, [])
        self.assertEqual(list(events), ["prefill_submit", "prefill_fence_enter", "prefill_complete",
                                        "gap_idle_end", "decode_submit"])

    def test_four_real_clock_gaps_under_host_preparation_latency(self):
        def prepare_decode():
            end = time.perf_counter() + .008
            while time.perf_counter() < end:
                pass

        clock = SystemClock()
        for attempt in range(4):
            with self.subTest(attempt=attempt):
                if sys.platform == "linux":
                    self._check_linux_gap(clock, prepare_decode)
                    continue
                order = n1_leg_runtime._ordering(sample_gap(clock, 1000, prepare_decode))
                gap_ns = order["decode_submit_mono_ns"] - order["fence_return_mono_ns"]
                tolerance_ns = 1_000_000 if n1_timing._uses_critical_timer(clock) else 5_000_000
                self.assertLessEqual(abs(gap_ns - 1_000_000_000), tolerance_ns)

    def _check_linux_gap(self, clock, prepare_decode):
        # Linux uses time.sleep. Measure only time spent inside that call
        # beyond the requested interval. Keep both absolute targets pinned:
        # moving either one can otherwise hide the original 8 ms regression.
        sleep, wait = time.sleep, n1_timing.sleep_until
        deadlines = []
        late_ns = []

        def observed_sleep(seconds):
            start = time.monotonic_ns()
            # The sleep itself must also target the same deadline. An
            # unrelated earlier delay cannot excuse asking for more time.
            self.assertLessEqual(start + round(seconds * 1e9),
                                 round(deadlines[-1] * 1e9) + 5_000_000)
            sleep(seconds)
            end = time.monotonic_ns()
            # Count only an overrun that crosses the deadline. An earlier
            # short sleep can run late without delaying submission.
            late_ns[-1] = max(0, min(end - start - round(seconds * 1e9),
                                     end - round(deadlines[-1] * 1e9)))

        def observed_wait(clock, deadline):
            deadlines.append(deadline)
            late_ns.append(None)
            with patch.object(time, "sleep", observed_sleep):
                wait(clock, deadline)

        def observed_prepare():
            self.assertEqual(len(deadlines), 1)
            prepare_decode()
            self.assertEqual(len(deadlines), 1)

        with patch.object(n1_timing, "sleep_until", observed_wait):
            events = sample_gap(clock, 1000, observed_prepare)
        target = events["prefill_complete"]["monotonic_after_s"] + 1
        self.assertEqual(len(deadlines), 2)
        self.assertAlmostEqual(deadlines[0], target - .020, delta=1e-6)
        self.assertAlmostEqual(deadlines[1], target, delta=1e-6)
        order = n1_leg_runtime._ordering(events)
        gap_ns = order["decode_submit_mono_ns"] - order["fence_return_mono_ns"]
        # The first wait ends 20 ms early and preparation needs 8 ms.
        # Up to 12 ms of lateness on that wait costs no time at submission.
        # When the final wait sleeps, the first wait's delay has already
        # been absorbed. Only one wake can be responsible for lateness.
        overrun = late_ns[1]
        if overrun is None:
            overrun = max(0, (late_ns[0] or 0) - 12_000_000)
        self.assertGreaterEqual(gap_ns, 1_000_000_000)
        self.assertLessEqual(gap_ns - 1_000_000_000 - overrun, 5_000_000,
                             (gap_ns, late_ns))


class TimingTests(unittest.TestCase):
    def test_grid_is_captured_at_handoff_instead_of_idle_sampler_start(self):
        clock = FakeClock(1000)
        reference = PhaseReference(1000, .1, "projected_sampler_map", 999.99, 1000.01)
        config = make_config()
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(PowermetricsTelemetryAdapter, "start_sampling", return_value=AdapterResult(ok=True)),
            patch("joulewise.adapters.n1_powermetrics.phase_reference", return_value=reference) as observe,
        ):
            origin = Path(directory) / "synthetic-origin"
            sampler = N1PowermetricsAdapter(clock, origin)
            sampler._first_parse_stamp = clock.stamp()
            sampler._admission_sampling_start_requested = True
            self.assertTrue(sampler.start_sampling(config).ok)
            self.assertIsNone(sampler.reference)
            self.assertEqual(float(origin.read_text()), 1000.0)
            observe.assert_not_called()
            sampler._admission_sampling_start_requested = False
            self.assertTrue(sampler.start_sampling(config).ok)
            self.assertIs(sampler.reference, reference)
            observe.assert_called_once_with(sampler, origin)

    def execute(self, arm, *, version="0.31.3", early_submissions=False, phase=.5, prep_ms=0, tokens=3):
        clock = FakeClock(1000)
        calls = []
        stream = object()
        def sync(selected):
            calls.append(("synchronize", clock.now(), selected))
            clock.sleep(.007)

        def async_eval(label):
            calls.append(({"prefill": "prefill_async_eval", "decode": "decode_async_eval"}.get(label, "async_eval"),
                          clock.now()))
            if label == "decode":
                clock.sleep(.003)

        mx = SimpleNamespace(
            eval=lambda *arrays: calls.append(("eval_cache" if isinstance(arrays[0], list) else "eval", clock.now())),
            async_eval=async_eval,
            synchronize=sync,
        )
        generation = SimpleNamespace(mx=mx, generation_stream=stream)

        def generate(_model, _tokenizer, _prompt, max_tokens, sampler=None):
            if arm in ("sync0", "sync1000"):
                generation.mx.eval(["prompt cache"])
                if early_submissions:
                    generation.mx.eval("unexpected graph")
                    generation.mx.async_eval("unexpected lookahead")
                sampler("prefill")
                generation.mx.async_eval("prefill")
                clock.sleep(prep_ms / 1000)
                for index in range(max_tokens):
                    sampler("lookahead")
                    generation.mx.async_eval("decode")
                    clock.sleep(.011)
                    yield SimpleNamespace(token=index, text=str(index), finish_reason=None)
            else:
                self.assertIs(sampler, original_sampler)
                for index in range(max_tokens):
                    yield SimpleNamespace(token=index, text=str(index), finish_reason=None)

        generation.generate_step = generate
        original_sampler = lambda logits: f"lazy:{logits}"
        reference = PhaseReference(1000, .125, "projected_sampler_map", 999.99, 1000.01)
        adapter = (
            MlxRuntimeAdapter(clock) if arm is None else
            N1MlxAdapter(clock, EdgeOptions(arm, phase), SimpleNamespace(reference=reference), 4)
        )
        adapter._mlx_lm = SimpleNamespace(__version__=version, stream_generate=generate)
        adapter._model = object()
        adapter._tokenizer = FakeTokenizer()
        with patch.object(MlxRuntimeAdapter, "_sampler_for_generation", return_value=(original_sampler, {})), patch(
            "joulewise.adapters.n1_mlx.importlib.import_module",
            return_value=generation,
        ):
            result = adapter.run_workload(make_config(workload_profile={"output_tokens": tokens}))
        self.assertEqual(adapter._tokenizer.eos_token_ids, {99})
        self.assertIs(generation.mx, mx)
        return result, calls, stream

    def test_synchronized_pause_precedes_decode_lookahead(self):
        for arm, intended in (("sync0", 0), ("sync1000", 1)):
            with self.subTest(arm=arm):
                result, calls, stream = self.execute(arm)
                stamps = {e.phase: e for e in result.events if e.event_type == "n1_timing"}
                self.assertAlmostEqual(stamps["prefill_start"].metadata["projected_grid_fraction"], .5)
                self.assertEqual([c[0] for c in calls[:5]],
                                 ["eval_cache", "eval", "synchronize", "prefill_async_eval", "decode_async_eval"])
                self.assertIs(calls[2][2], stream)
                self.assertAlmostEqual(calls[4][1] - calls[2][1], intended + .007)
                self.assertLessEqual(stamps["prefill_submit"].timestamp_s, stamps["prefill_complete"].timestamp_s)
                self.assertLessEqual(stamps["prefill_complete"].timestamp_s, stamps["decode_submit"].timestamp_s)
                self.assertLessEqual(stamps["decode_submit"].timestamp_s, stamps["host_first_token"].timestamp_s)
                decode_calls = [c[1] for c in calls if c[0] == "decode_async_eval"]
                self.assertEqual(len(decode_calls), 3)
                self.assertEqual(sum(e.phase == "decode_submitted" for e in result.events), 1)
                self.assertAlmostEqual(stamps["decode_submitted"].timestamp_s, decode_calls[0] + .003)
                self.assertLess(stamps["decode_submitted"].timestamp_s, decode_calls[1])
                self.assertEqual(result.output_token_count, 3)
                ordering = n1_leg_runtime._ordering({name: event.metadata for name, event in stamps.items()})
                self.assertEqual(ordering["decode_submissions_before_fence"], 0)
                self.assertEqual(ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"],
                                 int(intended * 1e9))
                self.assertEqual(ordering["fence_return_mono_ns"] - ordering["fence_call_mono_ns"], 7_000_000)
                physical = {(e.event_type, e.phase): e.timestamp_s for e in result.events}
                self.assertEqual(physical["phase_end", "prefill"], stamps["prefill_complete"].timestamp_s)
                self.assertEqual(physical["phase_start", "decode"], stamps["decode_submit"].timestamp_s)
                self.assertGreater(stamps["host_first_token"].timestamp_s, physical["phase_start", "decode"])

    def test_unexpected_submissions_are_observed_and_version_is_pinned(self):
        result, calls, _ = self.execute("sync0", early_submissions=True)
        ordering = next(e for e in result.events if e.event_type == "n1_timing" and e.phase == "decode_submit")
        self.assertEqual(ordering.metadata["decode_submissions_before_fence"], 2)
        self.assertEqual([call[0] for call in calls[:5]], ["eval_cache", "eval", "async_eval", "eval", "synchronize"])
        with self.assertRaisesRegex(ValueError, "mlx-lm 0.31.3"):
            self.execute("sync0", version="0.31.2")

    def test_native_preserves_stock_generation_and_names(self):
        legacy, calls, _ = self.execute(None)
        with patch("joulewise.adapters.n1_mlx.SynchronizedSampler", side_effect=AssertionError):
            native, native_calls, _ = self.execute("native")
        self.assertEqual(calls, native_calls)
        self.assertEqual(legacy.output_artifacts["response.txt"], native.output_artifacts["response.txt"])
        self.assertEqual(legacy.workload_provenance, native.workload_provenance)
        self.assertEqual(
            [(event.event_type, event.phase, event.metadata) for event in legacy.events],
            [(event.event_type, event.phase, event.metadata) for event in native.events
             if event.event_type != "n1_timing"],
        )

    def test_row_uses_final_support_and_preserves_reference(self):
        native, _, _ = self.execute("native")
        phase = next(e for e in native.events if e.event_type == "n1_timing" and e.phase == "prefill_start")
        prefill = phase.timestamp_s
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events = [{"event_type": event.event_type, "phase": event.phase, "metadata": event.metadata,
                       "timestamp_s": event.timestamp_s}
                      for event in native.events]
            (root / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events))
            support_start = prefill - .05
            (root / "metadata.json").write_bytes(n1.encode({"uncertainty_evidence": {"clock_anchor": {
                "status": "bounded", "first_sample_end_point_epoch_s": support_start,
                "admissible_lower_epoch_s": support_start - .01, "admissible_upper_epoch_s": support_start + .02,
            }}}))
            trace = root / "power_trace.csv"
            trace.write_text(
                "interval_start_s,interval_end_s\n"
                f"999.95,1000.05\n1000.05,1000.2\n1000.05,1000.2\n1000.2,1000.35\n1000.35,{support_start}\n"
                f"{support_start},{prefill + .15}\n"
            )
            row = n1_leg_runtime.timing_row(root)
            self.assertEqual(row["output_tokens"], 3)
            self.assertAlmostEqual(row["projected_start_fraction"], .5)
            self.assertAlmostEqual(row["realized_start_support"]["fraction"], .25)
            self.assertAlmostEqual(row["realized_start_support"]["same_support_lower_fraction"], .15)
            self.assertAlmostEqual(row["realized_start_support"]["same_support_upper_fraction"], .3)
            self.assertEqual(row["whole_quiet_records"], 3)
            self.assertEqual(row["stamps"]["prefill_start_s"], row["timing"]["prefill_start"]["epoch_s"])
            self.assertIsNone(row["ordering"])
            self.assertIsNone(row["decode_prep_remaining_ms"])
            self.assertIsNone(row["submit_call_ms"])

            trace.write_text("interval_start_s,interval_end_s\n"
                             f"999.95,1000.15\n1000.15,1000.35\n1000.35,{support_start}\n"
                             f"{support_start},{prefill + .15}\n")
            self.assertEqual(n1_leg_runtime.timing_row(root)["whole_quiet_records"], 2)

            quiet_start = phase.metadata["quiet_start_s"]
            boundaries = [quiet_start + i * (prefill - quiet_start) / 5 for i in range(5)] + [prefill]
            trace.write_text("interval_start_s,interval_end_s\n" + "".join(
                f"{start},{end}\n" for start, end in zip(boundaries, boundaries[1:])
            ) + f"{prefill},{prefill + .15}\n")
            self.assertEqual(n1_leg_runtime.timing_row(root)["whole_quiet_records"], 5)

    def write_smoke_leg(self, output, spec, prep_ms):
        row = n1.run_row(spec, "completed")
        bundle = output / "legs" / spec["leg_id"] / "runtime" / "bundle"
        bundle.mkdir(parents=True)
        result, _, _ = self.execute(spec["arm"], phase=spec["phase_cmd"], prep_ms=prep_ms, tokens=512)
        (bundle / "events.jsonl").write_text("".join(json.dumps(asdict(event)) + "\n" for event in result.events))
        config = {"run_id": row["run_id"]}
        config_bytes = n1_edge_analysis._config_bytes(config)
        (bundle / "config.json").write_bytes(config_bytes)
        (bundle / "metadata.json").write_bytes(n1.encode(config | {
            "config_sha256": n1.digest(config_bytes), "git_commit": FROZEN["commit"],
            "uncertainty_evidence": {"clock_anchor": {
                "status": "bounded", "first_sample_end_point_epoch_s": 999.5,
                "admissible_lower_epoch_s": 999.499, "admissible_upper_epoch_s": 999.501,
            }},
        }))
        boundaries = [999.5 + i * .125 for i in range(81)]
        (bundle / "power_trace.csv").write_text("interval_start_s,interval_end_s\n" + "".join(
            f"{start},{end}\n" for start, end in zip(boundaries, boundaries[1:])
        ))
        timing = n1_leg_runtime.timing_row(bundle)
        timing["cooldown"] = "first_run_exempt" if row["seq"] == 1 else "recovered"
        n1_leg_runtime.write_sidecar(bundle.parent / "n1-timing.json", timing)
        row.update(bundle=bundle.relative_to(output).as_posix(), stamps=timing["stamps"],
                   ordering=timing["ordering"], output_tokens=timing["output_tokens"],
                   output_token_ids_sha256=timing["token_ids_sha256"])
        if spec["arm"] != "native":
            # Only the synthetic telemetry anchor is supplied. Use the frozen
            # reader for the actual event file, phase windows and sync bindings.
            context = SimpleNamespace(telemetry_is_powermetrics=True, unresolved=False, bundle_bound_s=.001,
                                      edge_span_s=.001, curve=[TracePoint(1000, 1)])
            with patch.object(n1_edge_analysis, "_derive_anchor_context", return_value=context):
                loaded = n1_edge_analysis.load_bundle_records(bundle, config, FROZEN["commit"])
            run = n1_edge_analysis.Run(row, "S0", row["model"], row["workload"], row["arm"], output)
            n1_edge_analysis._check_witnesses(run, loaded)
            self.assertIn("decode_submitted", loaded.timing)
        return row

    def test_smoke_gate_uses_the_new_writers_and_rejects_a_preparation_overrun(self):
        schedule = n1.schedule(n1.MASTER_SEED, 0)
        smoke_kit = n1.make_kit(schedule, FROZEN, "c" * 64)
        kit_bytes = n1.encode(smoke_kit)
        affected = next(spec["leg_id"] for spec in schedule["legs"] if spec["arm"] == "sync1000")
        steps = [f"{verb}-{feed}" for verb in ("start", "stop") for feed in ("agents", "volumes", "meter")]
        for prep_ms, expected_rc, expected_stdout in ((8, 0, ""), (30, 1, "smoke_no_go\n")):
            with self.subTest(prep_ms=prep_ms), tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
                kit_path = output / "kit.json"
                kit_path.write_bytes(kit_bytes)
                rows = {
                    spec["leg_id"]: self.write_smoke_leg(output, spec, prep_ms if spec["leg_id"] == affected else 0)
                    for spec in schedule["legs"]
                }
                record = {
                    "kit": {"sha256": n1.digest(kit_bytes), "frozen_commit": FROZEN["commit"]},
                    "rc": 0, "mock": False, "ended": True, "soak_reference": "synthetic",
                    "steps": [{"name": name, "rc": 0} for name in (*steps, "soak", "restore")],
                    "legs": [{"leg_id": leg, "attempts": [{"wall_s": 100}]} for leg in rows],
                    "meter": {"present": True, "proven_stopped": True, "polls": 1, "bad_polls": 0, "usb_errors": 0},
                    "span_result": {"fault": False},
                }
                n1_leg_runtime.write_sidecar(output / runner.RECEIPT_NAME, record)
                runner.write_n1_rows(output, record, rows, SimpleNamespace(mock=True, n1_builds=None), smoke_kit)
                runner.write_n1_smoke(output, record, rows)
                checks = n1_leg_runtime.read_sidecar(output / "n1-smoke-checks.json")
                self.assertEqual(checks["sync1000_gap_pass"], expected_rc == 0)
                timing = next(entry for entry in checks["runs"] if entry["leg_id"] == affected)
                self.assertAlmostEqual(timing["decode_prep_remaining_ms"], 20 - prep_ms)
                self.assertAlmostEqual(timing["submit_call_ms"], 3)
                args = ["--smoke", str(output / n1.ROWS_NAME), "--smoke-kit", str(kit_path),
                        "--production-root", str(output)]
                with (patch.object(n1_edge_analysis.shutil, "disk_usage", return_value=SimpleNamespace(free=10**12)),
                      redirect_stdout(io.StringIO()) as out):
                    self.assertEqual(n1_edge_analysis.main(args), expected_rc)
                self.assertEqual(out.getvalue(), expected_stdout)

    @staticmethod
    def _scheduled_collections(count):
        roster = [spec for span in range(1, 5) for spec in n1.schedule(n1.MASTER_SEED, span)["legs"]]
        rng = random.Random(238)
        epoch_start = 1_765_000_000.0
        for _ in range(count):
            scheduled = []
            for spec in roster:
                starts, ends = [], []
                boundary = epoch_start
                for _ in range(20):
                    starts.append(boundary)
                    boundary += .130 + rng.uniform(-.004, .004)
                    ends.append(boundary)
                supports = list(zip(starts, ends, strict=True))
                quiet_start = epoch_start + 1.30 + rng.uniform(0, .130)
                preceding = [(a, b) for a, b in supports if b <= quiet_start - .20][-8:]
                reference = PhaseReference(preceding[-1][1], median(b - a for a, b in preceding),
                                           "projected_sampler_map", None, None)
                options = EdgeOptions(spec["arm"], spec["phase_cmd"], spec["seed"])
                stamp = start_phase(FakeClock(quiet_start), options, reference)
                scheduled.append((spec, stamp, supports))
            yield scheduled

    def test_real_start_scheduling_preserves_e1_quiet_complete_cases(self):
        self.assertEqual(QUIET_WAIT_S, 0.65)
        if REGISTRATION.is_file():
            with REGISTRATION.open(encoding="utf-8") as lines:
                self.assertIsNotNone(next((line for line in lines if line.startswith("### 3.2 ")), None))
                section = "".join(takewhile(lambda line: not line.startswith("#"), lines))
            match = re.search(r"at\s+least\s+(\d+(?:\.\d+)?)\s+s\s+after quiet starts", section)
            self.assertIsNotNone(match)
            self.assertEqual(float(match[1]), QUIET_WAIT_S)

        minimum_wait = float("inf")
        for collection, scheduled in enumerate(self._scheduled_collections(128)):
            complete = Counter()
            for spec, stamp, supports in scheduled:
                wait = stamp.timestamp_s - stamp.metadata["quiet_start_s"]
                self.assertGreaterEqual(wait, QUIET_WAIT_S, (collection, spec["leg_id"]))
                minimum_wait = min(minimum_wait, wait)
                if whole_quiet_records(supports, stamp.metadata["quiet_start_s"], stamp.timestamp_s) >= 3:
                    complete[spec["model"], spec["workload"], spec["arm"]] += 1
            for model, workload in n1.CELLS:
                for arm in n1.ARMS:
                    self.assertGreaterEqual(complete[model, workload, arm], 16, (collection, model, workload, arm))
        self.assertLess(minimum_wait, QUIET_WAIT_S + 0.001)

    def test_paired_estimator_with_real_start_scheduling(self):
        if find_spec("joulewise.n1_edge_analysis") is None:
            self.skipTest("paired #1008 analysis is absent from the harness checkout")
        from joulewise import n1_edge_analysis as analysis
        from tests.test_n1_edge_analysis import profiles

        toy_profiles = profiles(5.0)
        waveform_rng = random.Random(243)
        for collection, scheduled in enumerate(self._scheduled_collections(32)):
            replay = []
            for spec, stamp, supports in scheduled:
                if spec["arm"] in {"native", "sync1000"}:
                    profile = toy_profiles[spec["model"], spec["workload"]]
                    run = self._scheduled_e1_run(analysis, spec, profile, stamp, supports, waveform_rng)
                    analysis.compute_run_values(run)
                    replay.append(run)
            for model, workload in n1.CELLS:
                result = analysis.beta_for_pair(replay, (model, workload))
                self.assertTrue(result["estimable"], (collection, model, workload, result.get("reasons")))

    @staticmethod
    def _scheduled_e1_run(analysis, spec, profile, stamp, supports, rng):
        from tests.test_n1_edge_analysis import _segments_energy, _supports

        prefill_start = stamp.timestamp_s
        prefill_duration = profile.prefill_s * (1 + rng.uniform(-.01, .01))
        prefill_watts = (profile.prefill_w * profile.prefill_s + rng.gauss(0, profile.prefill_sd_j)) / prefill_duration
        prefill_done = prefill_start + prefill_duration
        if spec["arm"] == "native":
            prefill_end = prefill_done + profile.marker_lag_s
            decode_start = prefill_end + .00001
            decode_on = prefill_done
            fence_call = None
        else:
            prefill_end = prefill_done + .0004
            decode_start = prefill_end + 1 + rng.uniform(-.002, .002)
            decode_on = decode_start
            fence_call = prefill_done - .0002
        decode_end = decode_on + profile.decode_s
        segments = [(prefill_start, prefill_done, prefill_watts), (decode_on, decode_end, profile.decode_w)]
        supports = supports + _supports(rng, supports[-1][1], decode_end + 2)
        stamps = {"quiet_start_s": stamp.metadata["quiet_start_s"], "prefill_start_s": prefill_start,
                  "prefill_end_s": prefill_end, "decode_start_s": decode_start, "decode_end_s": decode_end,
                  "fence_call_s": fence_call}
        run = analysis.Run(row={"stamps": stamps}, span_id="S1", model=spec["model"], workload=spec["workload"],
                           arm=spec["arm"], phase_cmd=spec["phase_cmd"])
        run.records = [TracePoint(t=b, power_w=_segments_energy(segments, a, b, profile.idle_w) / (b - a),
                                  support_start_s=a, support_end_s=b) for a, b in supports]
        run.m_s, run.s_s = .002, .0005
        return run

    def test_phase_reference_uses_last_endpoint_and_bounded_tail_parse(self):
        sampler = N1PowermetricsAdapter(FakeClock(1070), Path("unused"))
        sampler._pre_spawn_stamp = FakeClock(999.9).stamp()
        sampler._first_parse_stamp = FakeClock(1000.2).stamp()
        endpoint_ns = 1_000_150_000_000
        frames = []
        for index in range(500):
            width = (129 + index % 3) * 1_000_000
            if index:
                endpoint_ns += width
            frames.append(plistlib.dumps({
                "elapsed_ns": width, "is_delta": True,
                "timestamp": datetime(1970, 1, 1) + timedelta(seconds=endpoint_ns // 10**9),
                "unrelated": {"timestamp": datetime(1970, 1, 1), "elapsed_ns": 1},
                "processor": {"cpu_power": 1000, "cpu_energy": width // 1_000_000,
                              "gpu_power": 0, "gpu_energy": 0, "ane_power": 0, "ane_energy": 0,
                              "nested": {"cpu_power": 999, "cpu_energy": 999}},
            }))
        captures = b"\0".join(frames)
        native = anchor_records_from_powermetrics(parse_powermetrics_records(captures))
        now = sampler._clock.stamp()
        _, point = resolve_clock_evidence_deriver(ACTIVE_CAPTURE_ANCHOR_METHOD)(
            stamps={"pre_spawn": sampler._pre_spawn_stamp, "first_parse": sampler._first_parse_stamp,
                    "sampling_started": now, "sampling_stopped": now, "post_parse": now}, records=native,
        )
        self.assertIsNotNone(point)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = sampler._capture_path = root / "synthetic.plist"
            origin = root / "origin.txt"
            path.write_bytes(captures + b"\0<incomplete>")
            sampler._initialize_stream_cursor(path)
            with patch.object(sampler, "_read_completed_stream_frames", wraps=sampler._read_completed_stream_frames) as read:
                reference = phase_reference(sampler, origin)
                read.assert_called_once_with(path, start=484, count=16)
            self.assertEqual(reference.method, "projected_sampler_map")
            self.assertAlmostEqual(reference.epoch_s, point + sum(r.elapsed_ns for r in native[1:]) / 1e9)
            self.assertEqual(reference.period_s, .13)
            path.write_bytes(b"\0".join(frames[:8]) + b"\0")
            sampler._initialize_stream_cursor(path)
            sampler._first_parse_stamp = FakeClock(1001.2).stamp()
            reference = phase_reference(sampler, origin)
            self.assertEqual(reference, PhaseReference(1000.2, .13, "first_observed_record", None, None))


class LeewayClock(FakeClock):
    """A FakeClock whose sleeps wake ``leeway(request)`` late, as macOS timer coalescing does."""

    def __init__(self, start, leeway):
        super().__init__(start)
        self.leeway = leeway
        self.requests = []

    def sleep(self, seconds):
        self.requests.append(seconds)
        super().sleep(seconds + self.leeway(seconds))


def host_leeway(cap_s):
    """RUN_STATE 766 / A3: (i) a fixed leeway on long sleeps, (ii) 50 % proportional on short ones."""
    return lambda seconds: min(cap_s, 0.5 * seconds)


def e8858b3fd_sleep_until(clock, deadline):
    """The sleep_until of pin e8858b3fd (S0 NO-GO, RUN_STATE 766), kept only to show the model reproduces it."""
    remaining = deadline - clock.stamp().monotonic_after_s
    if remaining > 0.003:
        clock.sleep(remaining - 0.003)
    while (remaining := deadline - clock.stamp().monotonic_after_s) > 0:
        clock.sleep(min(0.0005, remaining))


KQ = {"KQ_FILTER_TIMER": -7, "KQ_EV_ADD": 0x1, "KQ_EV_ONESHOT": 0x10, "KQ_EV_ERROR": 0x4000}


class TimerQueue:
    """A fake kqueue on a FakeClock. Arming records one one-shot timer; a wait advances the clock to its
    fire time plus ``late(request, wait_index)`` and returns it. ``calls`` keeps every control() call."""

    def __init__(self, clock, late=lambda request, index: 0.0, refuse=False, error_at=None, wrong_event=False):
        self.clock, self.late, self.refuse, self.error_at, self.wrong_event = clock, late, refuse, error_at, wrong_event
        self.calls, self.armed, self.waits, self.closed = [], None, 0, False

    def control(self, changes, max_events, timeout):
        self.calls.append((changes, max_events, timeout))
        if changes:
            (timer,) = changes
            if self.refuse:
                raise OSError(22, "Invalid argument")
            if self.error_at == "register":
                return [SimpleNamespace(ident=0, filter=KQ["KQ_FILTER_TIMER"], flags=KQ["KQ_EV_ERROR"], data=22)]
            self.armed = (self.clock.stamp().monotonic_after_s + timer.data / 1e9, timer.data / 1e9)
            return []
        fire_at, request = self.armed
        self.armed = None
        late = self.late(request, self.waits)
        self.waits += 1
        self.clock.sleep(max(0.0, fire_at - self.clock.stamp().monotonic_after_s + late))
        if self.error_at == "wait":
            return [SimpleNamespace(ident=0, filter=KQ["KQ_FILTER_TIMER"], flags=KQ["KQ_EV_ERROR"], data=5)]
        return [SimpleNamespace(ident=3 if self.wrong_event else 0, filter=KQ["KQ_FILTER_TIMER"],
                                flags=KQ["KQ_EV_ADD"] | KQ["KQ_EV_ONESHOT"], data=1)]

    def close(self):
        self.closed = True


def fake_kqueue(**options):
    """Route every clock through the critical-timer path, on TimerQueue fakes bound to each clock."""
    queues = []
    stack = ExitStack()
    for name, value in KQ.items():
        stack.enter_context(patch.object(n1_timing.select, name, value, create=True))
    stack.enter_context(patch.object(n1_timing.select, "kevent", lambda *a: SimpleNamespace(
        ident=a[0], filter=a[1], flags=a[2], fflags=a[3], data=a[4]), create=True))
    clocks = []
    stack.enter_context(patch.object(n1_timing, "_uses_critical_timer", lambda clock: clocks.append(clock) or True))
    stack.enter_context(patch.object(n1_timing.select, "kqueue", lambda: queues.append(
        TimerQueue(clocks[-1], **options)) or queues[-1], create=True))
    return stack, queues


class SleepUntilTests(unittest.TestCase):
    START = 1_800_000_000.0
    # The fake-kqueue tests use a small epoch, so float resolution (about 1e-13 s) cannot fake an early wake.
    FAKE_START = 1000.0
    # 0.65-1.0 s phase waits, the 1 s sync gap, short remainders, and one that rounds to zero at this epoch.
    WAITS = (0.65, 0.7, 0.8, 0.9, 1.0, 1.2, 0.0145, 0.002, 0.001, 0.0009, 2e-9)

    def waits(self):
        rng = random.Random(766)
        return self.WAITS + tuple(rng.uniform(0, 1.2) for _ in range(200))

    def overshoot(self, clock, wait, function=n1_timing.sleep_until):
        deadline = clock.stamp().monotonic_after_s + wait
        function(clock, deadline)
        return clock.stamp().monotonic_after_s - deadline

    def test_the_leeway_model_reproduces_the_e8858b3fd_no_go(self):
        # RUN_STATE 766: every phase wait 7.09-7.17 ms late. A 10.1 ms cap gives 7.1 ms; 7 ms gives 4 ms.
        for cap, late in ((0.0101, 0.0071), (0.007, 0.004)):
            for wait in (0.65, 0.8, 1.0):
                with self.subTest(cap=cap, wait=wait):
                    over = self.overshoot(LeewayClock(self.START, host_leeway(cap)), wait, e8858b3fd_sleep_until)
                    self.assertAlmostEqual(over, late, delta=1e-6)
                    # The MBP's leeway puts every wait outside the 0-5 ms phase_wait bar.
                    self.assertEqual(over > 0.005, cap > 0.008)

    def test_one_registration_and_one_wait_cover_the_whole_remainder(self):
        # 0.25 ms is the worst critical-timer lateness measured on the Air; 4.9 ms is just inside the bar.
        for late in (0.0, 0.0001, 0.00025, 0.0049):
            for wait in self.waits():
                with self.subTest(late=late, wait=wait):
                    clock = FakeClock(self.FAKE_START)
                    stack, queues = fake_kqueue(late=lambda request, index, late=late: late)
                    with stack:
                        deadline = clock.stamp().monotonic_after_s + wait
                        remaining = deadline - clock.stamp().monotonic_after_s
                        n1_timing.sleep_until(clock, deadline)
                    over = clock.stamp().monotonic_after_s - deadline
                    (queue,) = queues
                    self.assertTrue(queue.closed)
                    if remaining <= 0:
                        self.assertEqual(queue.calls, [])
                        continue
                    (arm, arm_count, arm_timeout), (wait_changes, wait_count, wait_timeout) = queue.calls
                    (timer,) = arm
                    # Registration only: zero output slots, no wait. Wait only: no changes, so no re-arm.
                    self.assertEqual((arm_count, arm_timeout), (0, 0))
                    self.assertEqual((wait_changes, wait_count, wait_timeout), (None, 1, None))
                    self.assertEqual((timer.ident, timer.filter, timer.flags, timer.fflags),
                                     (0, -7, 0x11, n1_timing._NOTE_NSECONDS | n1_timing._NOTE_CRITICAL))
                    self.assertEqual(timer.fflags, 0x24)
                    self.assertEqual(timer.data, max(1, math.ceil(remaining * 1e9)))
                    self.assertGreaterEqual(over, 0.0)
                    self.assertAlmostEqual(over, late, delta=2.5e-7)

    def test_a_wait_that_ends_early_waits_again_for_the_remainder_and_never_returns_early(self):
        for first in (0.4, 0.01, 1e-6):
            for wait in (0.65, 1.0, 0.002):
                with self.subTest(first=first, wait=wait):
                    clock = FakeClock(self.FAKE_START)
                    early = lambda request, index, first=first: -first * request if index == 0 else 0.0
                    stack, queues = fake_kqueue(late=early)
                    with stack:
                        over = self.overshoot(clock, wait)
                    self.assertGreaterEqual(over, 0.0)
                    self.assertEqual(queues[0].waits, 2)
                    self.assertEqual(len(queues[0].calls), 4)

    def test_a_timer_that_keeps_ending_early_raises_after_max_timer_waits(self):
        clock = FakeClock(self.FAKE_START)
        stack, queues = fake_kqueue(late=lambda request, index: -0.5 * request)
        with stack, self.assertRaises(n1_timing.TimerError):
            n1_timing.sleep_until(clock, clock.stamp().monotonic_after_s + 0.65)
        self.assertEqual(queues[0].waits, n1_timing.MAX_TIMER_WAITS)
        self.assertTrue(queues[0].closed)

    def test_a_refused_timer_raises_at_registration_and_is_never_retried(self):
        for options, error in (({"refuse": True}, OSError), ({"error_at": "register"}, n1_timing.TimerError),
                               ({"error_at": "wait"}, n1_timing.TimerError),
                               ({"wrong_event": True}, n1_timing.TimerError)):
            with self.subTest(**options):
                clock = FakeClock(self.FAKE_START)
                stack, queues = fake_kqueue(**options)
                with stack, self.assertRaises(error):
                    n1_timing.sleep_until(clock, clock.stamp().monotonic_after_s + 0.02)
                (queue,) = queues
                self.assertTrue(queue.closed)
                self.assertEqual(len(queue.calls), 1 if "refuse" in options or options.get("error_at") == "register" else 2)

    def test_the_phase_wait_and_each_sync_gap_deadline_take_one_timer_wait(self):
        mx = SimpleNamespace(argmax=lambda logprobs, axis: "token", eval=lambda *a: None,
                             synchronize=lambda stream: None)
        for late in (0.0, 0.00025):
            for phase in n1_timing.PHASES:
                with self.subTest(late=late, phase=phase):
                    clock = FakeClock(self.FAKE_START)
                    stack, queues = fake_kqueue(late=lambda request, index, late=late: late)
                    with stack:
                        reference = PhaseReference(self.FAKE_START - 0.5, 0.35, "projected_sampler_map", None, None)
                        event = start_phase(clock, EdgeOptions("sync1000", phase), reference)
                        stamps = {}
                        sampler = n1_timing.SynchronizedSampler(
                            None, mx, "stream", clock, 1000, lambda e: stamps.__setitem__(e.phase, e.metadata), lambda: 0)
                        sampler("logprobs")
                        sampler("logprobs")
                    self.assertEqual([queue.waits for queue in queues], [1, 1, 1])
                    self.assertGreaterEqual(event.metadata["wait_overshoot_ms"], 0.0)
                    self.assertLessEqual(event.metadata["wait_overshoot_ms"], 1.0)
                    ordering = n1_leg_runtime._ordering(stamps)
                    gap_ms = (ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"]) / 1e6
                    self.assertGreaterEqual(gap_ms, 1000.0)
                    self.assertLessEqual(gap_ms, 1001.0)

    def test_any_other_clock_sleeps_the_whole_remainder_and_never_returns_early(self):
        clock = LeewayClock(self.FAKE_START, lambda seconds: 0.0)
        self.assertEqual(self.overshoot(clock, 0.8), 0.0)
        self.assertEqual(len(clock.requests), 1)
        self.assertAlmostEqual(clock.requests[0], 0.8, delta=1e-9)
        rng = random.Random(1043)
        for wait in self.waits():
            with self.subTest(wait=wait):
                clock = LeewayClock(self.START, lambda seconds: -rng.uniform(0, 0.9) * seconds)
                self.assertGreaterEqual(self.overshoot(clock, wait), 0.0)

    def test_only_the_real_system_clock_on_macos_waits_on_the_critical_timer(self):
        waited = []

        class Subclass(SystemClock):
            pass

        def timer(clock, deadline):
            waited.append(deadline)
            while clock.stamp().monotonic_after_s < deadline:
                time.sleep(deadline - clock.stamp().monotonic_after_s)
            return 1

        with patch.object(n1_timing, "_timer_wait_until", timer):
            for platform, clock, expected in (("darwin", SystemClock(), True), ("linux", SystemClock(), False),
                                              ("darwin", Subclass(), False), ("darwin", FakeClock(5), False)):
                with self.subTest(platform=platform, clock=type(clock).__name__), patch.object(
                        n1_timing.sys, "platform", platform):
                    waited.clear()
                    deadline = clock.stamp().monotonic_after_s + 0.003
                    n1_timing.sleep_until(clock, deadline)
                    self.assertGreaterEqual(clock.stamp().monotonic_after_s, deadline)
                    self.assertEqual(bool(waited), expected)

    def test_the_preflight_timer_check_refuses_off_macos(self):
        with patch.object(n1_timing.sys, "platform", "linux"), self.assertRaises(n1_timing.TimerError):
            n1_timing.critical_timer_check(0.01)


@unittest.skipUnless(sys.platform == "darwin", "the macOS kernel's kqueue timer")
class CriticalTimerKernelTests(unittest.TestCase):
    """The real kernel timer: refused registrations, signals during a wait, and CPU per wait."""

    def test_a_timer_the_kernel_refuses_raises_at_once_without_spinning(self):
        clock = SystemClock()
        # Two time units at once (NOTE_SECONDS | NOTE_NSECONDS): xnu refuses the timer with EINVAL.
        with patch.object(n1_timing, "_NOTE_NSECONDS", 0x5):
            cpu = time.thread_time()
            with self.assertRaises(OSError) as raised:
                n1_timing.sleep_until(clock, clock.stamp().monotonic_after_s + 0.05)
            cpu = time.thread_time() - cpu
        self.assertEqual(raised.exception.errno, 22)
        self.assertLess(cpu, 0.005)

    def test_signals_during_a_wait_do_not_re_arm_the_timer(self):
        import signal
        import threading
        clock = SystemClock()
        fired = []
        main = threading.main_thread().ident
        if threading.get_ident() != main:
            self.skipTest("signals reach only the main thread")
        stop = threading.Event()

        def sender():
            for _ in range(4):
                n1_timing.sleep_until(clock, clock.stamp().monotonic_after_s + 0.03)
                if stop.is_set():
                    return
                signal.pthread_kill(main, signal.SIGALRM)

        prior = signal.signal(signal.SIGALRM, lambda signum, frame: fired.append(signum))
        thread = threading.Thread(target=sender)
        try:
            thread.start()
            deadline = clock.stamp().monotonic_after_s + 0.15
            waits = n1_timing._timer_wait_until(clock, deadline)
            late_ms = (clock.stamp().monotonic_after_s - deadline) * 1000
        finally:
            stop.set()
            thread.join()
            signal.signal(signal.SIGALRM, prior)
        self.assertGreaterEqual(len(fired), 2)
        self.assertEqual(waits, 1)
        # A re-armed relative timer would end about 4 x 30 ms late; the bar is 0-5 ms.
        self.assertGreaterEqual(late_ms, 0.0)
        self.assertLessEqual(late_ms, 5.0)

    def test_one_wait_blocks_once_and_uses_little_cpu(self):
        import resource
        clock = SystemClock()
        before = resource.getrusage(resource.RUSAGE_SELF)
        deadline = clock.stamp().monotonic_after_s + 0.3
        waits = n1_timing._timer_wait_until(clock, deadline)
        after = resource.getrusage(resource.RUSAGE_SELF)
        cpu = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
        self.assertEqual(waits, 1)
        self.assertGreaterEqual(clock.stamp().monotonic_after_s, deadline)
        # A busy wait would spend about 300 ms; one blocking wait spends well under 5 ms.
        self.assertLess(cpu, 0.005)

    def test_the_preflight_timer_check_passes_here(self):
        result = n1_timing.critical_timer_check(0.3)
        self.assertEqual((result["ok"], result["waits"]), (True, 1))
        self.assertEqual(result["refused_timer"], "OSError errno 22")


@unittest.skipUnless(sys.platform == "darwin" and os.environ.get("JOULEWISE_N1_REAL_CLOCK") == "1",
                     "real-clock timing on macOS only; set JOULEWISE_N1_REAL_CLOCK=1 (A3 run report evidence)")
class RealClockTests(unittest.TestCase):
    """The real SystemClock, the real start_phase and SynchronizedSampler, and an mx stand-in.

    JOULEWISE_N1_REAL_CLOCK_OUT names a JSON file for the run report's evidence.
    """

    def test_phase_waits_and_sync_gaps_meet_the_smoke_bars_on_the_real_clock(self):
        import resource
        clock = SystemClock()
        mx = SimpleNamespace(argmax=lambda logprobs, axis: "token", eval=lambda *a: None,
                             synchronize=lambda stream: None)
        waits, gaps = [], []
        rng = random.Random(1000)
        for index in range(120):
            now = clock.stamp().epoch_s
            # A 0.35 s grid puts every target 0.65-1.0 s after the quiet start.
            reference = PhaseReference(now - rng.uniform(0, 10), 0.35, "projected_sampler_map", None, None)
            before = resource.getrusage(resource.RUSAGE_SELF)
            event = start_phase(clock, EdgeOptions("sync1000", n1_timing.PHASES[index % 4]), reference)
            after = resource.getrusage(resource.RUSAGE_SELF)
            waits.append({"wait_s": event.metadata["target_epoch_s"] - event.metadata["quiet_start_s"],
                          "overshoot_ms": event.metadata["wait_overshoot_ms"],
                          "cpu_us": ((after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)) * 1e6})
        for _ in range(24):
            stamps = {}
            sampler = n1_timing.SynchronizedSampler(
                None, mx, "stream", clock, 1000, lambda e: stamps.__setitem__(e.phase, e.metadata), lambda: 0)
            sampler("logprobs")
            sampler("logprobs")
            ordering = n1_leg_runtime._ordering(stamps)
            gaps.append((ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"]) / 1e6)
        evidence = {
            "platform": sys.platform, "python": sys.version.split()[0], "pid": os.getpid(),
            "thread_qos": _thread_qos(), "waits": waits, "sync1000_gaps_ms": gaps,
            "max_wait_overshoot_ms": max(item["overshoot_ms"] for item in waits),
            "min_wait_overshoot_ms": min(item["overshoot_ms"] for item in waits),
            "sync1000_gap_range_ms": [min(gaps), max(gaps)],
            "median_cpu_us_per_phase_wait": median(item["cpu_us"] for item in waits),
        }
        if os.environ.get("JOULEWISE_N1_REAL_CLOCK_OUT"):
            Path(os.environ["JOULEWISE_N1_REAL_CLOCK_OUT"]).write_text(json.dumps(evidence, indent=1) + "\n")
        self.assertTrue(all(0.65 <= item["wait_s"] <= 1.0 for item in waits))
        for item in waits:
            self.assertGreaterEqual(item["overshoot_ms"], 0.0)
            self.assertLessEqual(item["overshoot_ms"], 5.0)  # phase_wait: 0-5 ms (§10)
        for gap in gaps:
            self.assertLessEqual(abs(gap - 1000), 5.0)  # sync1000: 1000 ± 5 ms (§10)


def _thread_qos():
    """Name the calling thread's QoS class (macOS), for the real-clock evidence."""
    import ctypes
    import ctypes.util
    libc = ctypes.CDLL(ctypes.util.find_library("c"))
    libc.pthread_self.restype = ctypes.c_void_p
    qos, relative = ctypes.c_uint(), ctypes.c_int()
    libc.pthread_get_qos_class_np(ctypes.c_void_p(libc.pthread_self()), ctypes.byref(qos), ctypes.byref(relative))
    return {0x21: "user-interactive", 0x19: "user-initiated", 0x15: "default", 0x11: "utility",
            0x09: "background", 0x00: "unspecified"}.get(qos.value, hex(qos.value))


class LegTests(unittest.TestCase):
    def test_cooldown_precedes_the_next_measurement_and_uses_a_frozen_anchor(self):
        policy = SimpleNamespace(cooldown=SimpleNamespace(cap_s=300, require_thermal_nominal=True),
                                 idle_admission=SimpleNamespace(enabled=True, on_fail=AdmissionFailureAction.FLAG),
                                 post_window_sampling_dwell_s=1.0)
        specs = n1.schedule(n1.MASTER_SEED, 1)["legs"]
        pins = {"configs": {f"{m}/{w}": {"sha256": "e" * 64} for m, w in n1.CELLS},
                "policy": {"sha256": "f" * 64}}
        invocations = []

        def measure(config, out, clock, *, registry, extra_metadata):
            seq = int(config.run_id[-3:])
            invocations.append(("measure", seq, extra_metadata))
            suspect = seq == 3
            bundle = out / config.run_id
            bundle.mkdir()
            (bundle / "metadata.json").write_bytes(n1.encode({
                "campaign_policy": {"sha256": "f" * 64},
                "environment_admission": {"critical_environment_passed": True, "decision": "admitted",
                                          "reference_provenance_present": True,
                                          "per_run_environment_evaluation": {"snapshot_sha256": "d" * 64}},
            }))
            baseline = IdleBaseline(float(seq), 0, 57.6, 576, TelemetryBackend.POWERMETRICS,
                                    idle_window_suspect=suspect)
            quality = MeasurementQuality(10, idle_window_suspect=suspect, runtime_cleanup_ok=seq != 3,
                                         cooldown_cap_hit=(extra_metadata or {}).get("cooldown_cap_hit"))
            return bundle, SimpleNamespace(status=RunStatus.SUCCEEDED, failure_reason=None,
                                           idle_baseline=baseline, measurement_quality=quality)

        def gate(telemetry, baseline, config, clock, *, run_id, policy):
            seq = int(config.run_id[-3:])
            invocations.append(("cooldown", seq, baseline.power_w_mean))
            return {"result": "cap_hit" if seq == 3 else "recovered"}

        def timing(bundle):
            seq = int(bundle.name[-3:])
            return {"output_tokens": 511 if seq == 4 else 512, "token_ids_sha256": "a" * 64,
                    "stamps": {}, "ordering": None,
                    "phase_reference": {"method": "first_observed_record" if seq == 3 else "projected_sampler_map"}}

        with (
            tempfile.TemporaryDirectory() as directory, patch.dict(os.environ),
            patch.object(n1, "read_inputs", return_value=(pins, None)),
            patch.object(n1, "pinned_input", return_value=(Path(directory) / "pinned.json", b"{}")),
            patch.object(n1_leg_runtime.BenchmarkConfig, "from_mapping", return_value=make_config()),
            patch.object(n1_leg_runtime.CampaignPolicy, "from_mapping", return_value=policy),
            patch.object(n1_leg_runtime, "validate_workload"),
            patch.object(n1_leg_runtime, "SystemClock", return_value=FakeClock(1000)),
            patch.object(n1_leg_runtime, "run_benchmark", side_effect=measure),
            patch.object(n1_leg_runtime, "timing_row", side_effect=timing),
            patch.object(n1_leg_runtime.adapters, "resolve_telemetry", return_value=(object(), None)),
            patch.object(n1_leg_runtime, "cooldown_gate", side_effect=gate),
        ):
            root = Path(directory)

            def run(spec, span):
                node = span / "legs" / spec["leg_id"]
                node.mkdir(parents=True)
                path = node / "spec.json"
                path.write_bytes(n1.encode(spec))
                args = SimpleNamespace(leg_spec=path, inputs=root / "inputs.json", inputs_sha256=None,
                                       output=node / "runtime", observed_origin=span / "origin.txt")
                self.assertEqual(n1_leg_runtime.run_leg(args), 0)
                return json.loads((args.output / n1_leg_runtime.ROW_NAME).read_text())

            span = root / "span"
            first, second, third, fourth = [run(spec, span) for spec in specs[:4]]
            self.assertEqual(invocations, [
                ("measure", 1, None), ("cooldown", 2, 1.0), ("measure", 2, None),
                ("cooldown", 3, 2.0), ("measure", 3, {"cooldown_cap_hit": True}),
                ("cooldown", 4, 1.0), ("measure", 4, None),
            ])
            self.assertEqual(json.loads((span / "n1-cooldown/after-000.json").read_text())["result"], "first_run_exempt")
            self.assertEqual(json.loads((span / "n1-cooldown/after-002.json").read_text())["result"], "cap_hit")
            self.assertEqual(json.loads((span / "n1-cooldown/after-003.json").read_text())["reference_selection"],
                             "frozen_clean_anchor")
            self.assertEqual(first["status"], "completed")
            self.assertEqual(second["status"], "completed")
            self.assertEqual(second["part1_exclusions"], [])
            self.assertEqual(third["status"], "completed")
            self.assertEqual(third["part1_exclusions"], ["cooldown_cap_hit", "idle_window_suspect", "runtime_cleanup_ok"])
            self.assertTrue(third["phase_fallback"])
            self.assertEqual(fourth["status"], "failed")
            self.assertIsNone(fourth["bundle"])
            flagged = run(specs[1], root / "missing-anchor-flag")
            self.assertEqual(flagged["part1_exclusions"], ["campaign_cooldown_evidence_missing"])
            self.assertEqual(invocations[-1], ("measure", 2, {"environment_admission_failed": True}))
            policy.idle_admission.on_fail = AdmissionFailureAction.ABORT
            refused = run(specs[1], root / "missing-anchor-abort")
            self.assertEqual(refused["status"], "failed")
            self.assertEqual(refused["part1_exclusions"], ["campaign_cooldown_evidence_missing"])
            self.assertEqual(len(invocations), 8)


class SoakTests(unittest.TestCase):
    def test_pin_a_modules_stay_private_to_cadence(self):
        for module in ("budget", "endpoint", "smc_reader", "stop_precedence", "thermal", "thermal_desk",
                       "thermal_gates", "workload", "xml_tool_calls"):
            with self.subTest(module=module):
                self.assertIsNone(find_spec(f"joulewise.align.apple.{module}"))
                self.assertIsNotNone(find_spec(f"joulewise.align.apple.cadence_{module}"))

    def test_n1_soak_child_resolves_production_idle_at_head(self):
        from joulewise.align.apple import cadence_r1_runtime as runtime, cadence_smc_reader as smc
        from scripts import cadence_r1_rehearsal as rehearsal

        class TimedClock(FakeClock):
            def __init__(self):
                super().__init__(1000)
                self.callbacks = []

            def sleep(self, seconds):
                super().sleep(seconds)
                for callback in self.callbacks:
                    callback()

        class HostStub(runtime.ProductionBackend):
            def __init__(self, config):
                self.config, self.clock = config, TimedClock()

            def monotonic(self):
                return self.clock.now()

            def run_cmd(self, argv):
                return SimpleNamespace(returncode=0, stdout=f"{os.getpid()} 1 0.0 synthetic\n")

            def ticker(self, callback):
                self.clock.callbacks.append(callback)
                return lambda: self.clock.callbacks.remove(callback)

            def session(self, policy, outputs_dir, run_id, *, pm_status=False):
                managed = super().session(policy, outputs_dir, run_id, pm_status=pm_status)
                self.clock.callbacks.append(managed.session.sample)
                managed.on_close = lambda: self.clock.callbacks.remove(managed.session.sample)
                return managed

        def invoke(argv):
            self.assertEqual(Path(argv[2]).name, "cadence_r1_runtime.py")
            self.assertIn("--cadence-n1-soak", argv)
            buf = io.StringIO()
            rc = runtime.main(argv[3:], backend_factory=HostStub, stdout=buf)
            return SimpleNamespace(returncode=rc, stdout=buf.getvalue(), stderr="")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            soak = {"schema": runtime.CONFIG_SCHEMA, "backend": "production",
                    "templates": dict.fromkeys(("d_spam", "d_bank", "model_30b", "x_g"), "missing-template.json"),
                    "sensors": {"s_fast": "T001", "s_slow": "T002", "fan_keys": [], "r0_sha256": "a" * 64}}
            raw = n1.encode(soak)
            (root / "soak.json").write_bytes(raw)
            binding = {"path": "soak.json", "sha256": n1.digest(raw)}
            manifest = n1.encode({"schema": n1.INPUTS_SCHEMA, "part1_os_build": "synthetic",
                                  "soak_config": binding, "policy": binding,
                                  "configs": {f"{m}/{w}": binding for m, w in n1.CELLS}})
            (root / "inputs.json").write_bytes(manifest)
            reader = SimpleNamespace(read=lambda keys: {"values": {key: 28.0 for key in keys}}, close=lambda: None)
            with (
                patch.object(rehearsal, "_run", side_effect=invoke),
                patch.object(rehearsal, "wait_outside_os_batch"),
                patch.object(smc, "Reader", return_value=reader),
                patch.object(runtime, "R1_REGISTRATION", root / "missing-registration.json"),
            ):
                rc = runner.main(["soak-child", "--output", str(root / "soak"), "--inputs", str(root / "inputs.json"),
                                  "--n1-inputs-sha256", n1.digest(manifest)])
            self.assertEqual(rc, 0)
            self.assertTrue((root / "soak/soak_reference.json").is_file())


class KitTests(unittest.TestCase):
    def test_schedule_balanced_and_seeded(self):
        actual = [n1.schedule(n1.MASTER_SEED, i) for i in range(5)]
        self.assertEqual(actual, [n1.schedule(n1.MASTER_SEED, i) for i in range(5)])
        self.assertNotEqual(actual, [n1.schedule("different seed", i) for i in range(5)])
        self.assertEqual([len(s["legs"]) for s in actual], [12, 72, 72, 72, 72])
        self.assertEqual({r["arm"] for r in actual[0]["legs"]}, set(n1.ARMS))
        self.assertEqual({r["phase_cmd"] for r in actual[0]["legs"]}, set(n1.PHASES))
        self.assertEqual({(r["model"], r["workload"]) for r in actual[0]["legs"]},
                         {("qwen3-1p7b", "P2048"), ("qwen3-8b", "D42")})
        self.assertEqual([{leg["phase_cmd"] for leg in actual[0]["legs"][i:i+6]} for i in (0, 6)],
                         [{0.0, .5}, {.25, .75}])
        self.assertEqual(n1.digest(n1.encode(actual)), "816cd65d407b3a03a0dfc07aed9571ee72cee7d4516a3eb92eeb7421c5a728c0")
        self.assertEqual(n1.COOLDOWN_CAP_S, 300)
        cells = [("qwen3-1p7b", "P2048"), ("qwen3-8b", "P2048"), ("qwen3-1p7b", "D42"), ("qwen3-8b", "D42")]
        for index, order in enumerate(("abcd", "bdac", "cadb", "dcba"), 1):
            blocks = actual[index]["legs"][::18]
            self.assertEqual([(r["model"], r["workload"]) for r in blocks],
                             [cells[ord(letter) - ord("a")] for letter in order])
            counts = Counter((r["arm"], r["phase_cmd"]) for r in actual[index]["legs"][:18])
            for arm in n1.ARMS:
                self.assertEqual([counts[arm, phase] for phase in n1.PHASES],
                                 [2 if i in (index - 1, index % 4) else 1 for i in range(4)])
        counts = Counter(
            (r["model"], r["workload"], r["arm"], r["phase_cmd"])
            for s in actual[1:] for r in s["legs"]
        )
        self.assertEqual(len(counts), 48)
        self.assertEqual(set(counts.values()), {6})

    def test_s1_requires_25_gb_free_on_output_volume(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(n1.shutil, "disk_usage") as usage:
            root = Path(directory).resolve()
            output = root / "new" / "span"
            usage.return_value = SimpleNamespace(free=24_999_999_999)
            with self.assertRaisesRegex(ValueError, "25 GB"):
                n1.require_s1_disk({"span": 1}, output)
            usage.assert_called_once_with(root)
            usage.return_value = SimpleNamespace(free=25_000_000_000)
            n1.require_s1_disk({"span": 1}, output)
            n1.require_s1_disk({"span": 0}, output)
            self.assertEqual(usage.call_count, 2)

    def test_content_addressed_queue_validates_and_refuses_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kwargs = dict(output=root, frozen=FROZEN, inputs_sha256="c" * 64, seed=n1.MASTER_SEED,
                          dates=DATES, expires_at="2026-12-08T03:00:00-08:00")
            index = n1_edge_kit.generate(**kwargs)
            self.assertEqual(index, n1_edge_kit.generate(**kwargs))
            for path in root.iterdir():
                self.assertTrue(path.name.endswith(n1.digest(path.read_bytes()) + ".json"))
            queue_path = root / index["queue"]["path"]
            frozen_queue = queue.load_queue(queue_path, root)
            self.assertEqual([len(row["legs"]) for row in frozen_queue["spans"]], [12, 72, 72, 72, 72])
            path = root / index["kits"]["n1-edge-s1"]["path"]
            doc, _ = kit.load_kit(path)
            altered = json.loads(n1.encode(doc))
            altered["legs"][0]["phase_cmd"] = .125
            with self.assertRaises(kit.KitError):
                n1.validate_kit(altered)
            path.with_name(f"schedule-{doc['schedule_sha256']}.json").unlink()
            with self.assertRaises(kit.KitError):
                kit.load_kit(path)

    def test_pin_a_full_fence_and_mock_close(self):
        doc = n1.make_kit(n1.schedule(n1.MASTER_SEED, 1), FROZEN, "c" * 64)
        phase = epoch("2026-12-05T13:18")
        plan = legs.plan_span(doc, t0_epoch=phase, windows=WINDOW)
        self.assertEqual(plan["leg_cap_s"], n1.LEG_CAP_S)
        self.assertEqual(plan["redo_quota"], 0)
        self.assertEqual(legs.fence_problems(plan, WINDOW, SOAK_WINDOW), [])
        with self.assertRaises(legs.PlanError):
            legs.plan_span(doc, t0_epoch=phase, windows=SOAK_WINDOW)
        with self.assertRaises(legs.PlanError):
            legs.plan_span(doc, t0_epoch=phase, windows=WINDOW, leg_ids=["L001"])
        midday = legs.plan_span(doc, t0_epoch=epoch("2026-12-05T11:00"), windows=WINDOW)
        self.assertTrue(legs.fence_problems(midday, WINDOW, SOAK_WINDOW))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic"
            rc, desk, stops, _ = runner.run_mock(
                kit=doc, kit_sha256="b" * 64, output=path, t0_epoch=phase, windows=WINDOW,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(len(desk["legs"]), 72)
            self.assertEqual(stops, [])
            receipt = json.loads((path / runner.RECEIPT_NAME).read_bytes())
            self.assertFalse(receipt["brackets"])
            self.assertEqual(receipt["e3_status"], "not_estimable")
            self.assertNotIn("arm", desk["legs"][0])
            rows = [json.loads(line) for line in (path / n1.ROWS_NAME).read_text().splitlines()]
            schema = json.loads((Path(__file__).resolve().parents[1] /
                                 "docs/registrations/n1_edge_v1.schema.json").read_text())["$defs"]
            self.assertEqual(set(rows[0]), set(schema["span_row"]["required"]))
            self.assertEqual(rows[0]["bracket"], {"status": "not_wired", "b_s": None})
            self.assertEqual(rows[0]["span_id"], "S1")
            self.assertEqual([row["seq"] for row in rows[1:]], list(range(1, 73)))
            self.assertTrue(all(row["status"] == "completed" and set(row) == set(schema["run_row"]["required"])
                                for row in rows[1:]))

    def test_slot_overrun_preserves_the_remaining_roster(self):
        doc = n1.make_kit(n1.schedule(n1.MASTER_SEED, 0), FROZEN, "c" * 64)
        t0 = epoch("2026-12-05T13:18")
        plan = legs.plan_span(doc, t0_epoch=t0, windows=WINDOW)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic"
            deps = runner.mock_deps(path, runner.FakeClock(t0))
            original = deps.run_leg

            def reaches_cap(attempt_dir, *args, **kwargs):
                if attempt_dir.parent.name == "L001":
                    deps.clock.sleep(n1.LEG_CAP_S)
                    raise runner.N1SlotCap("synthetic slot cap", 3)
                return original(attempt_dir, *args, **kwargs)
            deps.run_leg = reaches_cap
            rc = runner.run_span(kit=doc, kit_sha256="b" * 64, output=path, windows=WINDOW,
                                 deadline=runner.launch_deadline(plan), deps=deps)
            rows = [json.loads(line) for line in (path / n1.ROWS_NAME).read_text().splitlines()]
            self.assertEqual(rc, 0)
            self.assertEqual(rows[0]["close_status"], "clean")
            self.assertEqual(rows[0]["counted"], False)
            self.assertEqual([row["status"] for row in rows[1:]], ["over_cap"] + ["completed"] * 11)
            self.assertIsNone(rows[1]["bundle"])
            smoke = json.loads((path / "n1-smoke-checks.json").read_text())
            self.assertTrue(smoke["soak_pass"])
            self.assertFalse(smoke["sync1000_gap_pass"])
            self.assertEqual(smoke["runs"][0]["slot_wall_s"], n1.LEG_CAP_S)
            self.assertGreater(smoke["runs"][0]["disk_bytes"], 0)

            failed_path = Path(tmp) / "refused"
            deps = runner.mock_deps(failed_path, runner.FakeClock(t0))
            def teardown_failure(*args, **kwargs):
                raise runner.SpanRefusal("synthetic teardown failure")

            deps.run_leg = teardown_failure
            rc = runner.run_span(kit=doc, kit_sha256="b" * 64, output=failed_path, windows=WINDOW,
                                 deadline=runner.launch_deadline(plan), deps=deps)
            failed = [json.loads(line) for line in (failed_path / n1.ROWS_NAME).read_text().splitlines()]
            self.assertNotEqual(rc, 0)
            self.assertEqual(failed[0]["close_status"], "not_clean")
            self.assertEqual([row["status"] for row in failed[1:]], ["failed"] + ["not_started"] * 11)

    def test_smoke_applies_gap_and_phase_wait_thresholds(self):
        rows = {spec["leg_id"]: n1.run_row(spec, "completed") for spec in n1.schedule(n1.MASTER_SEED, 0)["legs"]}
        affected = next(leg_id for leg_id, row in rows.items() if row["arm"] == "sync1000")
        record = {"legs": [], "steps": [{"name": "soak", "rc": 0}], "soak_reference": "synthetic"}
        phase_times = {"slot_phase_wall_s": {"benchmark": 180}, "stage_wall_s": {"warmup": 2},
                       "request_phase_wall_s": {"prefill": 0.1}}
        for realized, overshoot, count, gap_pass, phase_pass in (
            (995, 5, 3, True, True), (1005, 0, 3, True, True), (1005.01, 5.01, 3, False, False),
            (994.99, 3, 3, False, True), (1000, 0, 2, True, False), (1000, 0, None, True, False),
        ):
            with self.subTest(realized=realized, count=count), tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
                for leg_id in rows:
                    attempt = output / "legs" / leg_id / "runtime"
                    attempt.mkdir(parents=True)
                    timing = {"realized_gap_ms": 1000, "phase_wait_overshoot_ms": 0, "whole_quiet_records": 3}
                    timing.update(phase_times)
                    if affected == leg_id:
                        timing.update(realized_gap_ms=realized, phase_wait_overshoot_ms=overshoot, whole_quiet_records=count)
                    (attempt / "n1-timing.json").write_bytes(n1.encode(timing))
                runner.write_n1_smoke(output, record, rows)
                smoke = json.loads((output / "n1-smoke-checks.json").read_text())
                self.assertEqual(smoke["sync1000_gap_pass"], gap_pass)
                self.assertEqual(smoke["quiet_records_pass"], count == 3)
                self.assertEqual(smoke["phase_wait_pass"], phase_pass)
                for run in smoke["runs"]:
                    self.assertTrue({"slot_phase_wall_s", "benchmark_stage_wall_s", "request_phase_wall_s"}.isdisjoint(run))

    def test_legacy_runner_argv_bytes_unchanged(self):
        args = SimpleNamespace(python_bin=Path("/bin/python"), repo=Path("/repo"), kit=Path("/kit"),
                               output=Path("/out"), legs="L001", batch_window=n1.BATCH_WINDOW,
                               deadline=12345, pmset_bin="/bin/pmset")
        expected = (b'["/bin/python", "/repo/scripts/cadence_legs_runner.py", "run", "--kit", "/kit", '
                    b'"--output", "/out", "--legs", "L001", "--batch-window", "02:00-02:35", '
                    b'"--deadline", "12345", "--pmset-bin", "/bin/pmset"]')
        self.assertEqual(json.dumps(launcher.runner_argv(args)).encode(), expected)

    def test_legacy_mock_bytes_match_pin_a_for_both_kinds(self):
        # Synthetic output digests from the unmodified pin-A runner at 2d347f721.
        expected = {
            "cadence-legs-v1": ("1b182c07535dd13060a8418e47c585195", "26a1b808cab12b4c5d21d12cdb70ecd"),
            "cadence-legs-v1.1": ("22a7b75b96a62ba64f19753f8667a724", "161e05af7adea9b04df4049caa8ded6a"),
        }
        files = ["runner_receipt.json", "span_plan.json", "chain-stages.jsonl",
                 "legs/L001/leg_spec.json", "legs/L001/leg_record.json", "legs/L001/leg_summary.json"]
        for kind, digest_parts in expected.items():
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                leg = {"leg_id": "L001", "seed": 17, "start_band": "q0"}
                if kind == "cadence-legs-v1.1":
                    leg.update(prefill_tokens=2048, decode_tokens=512, g0_shape="span")
                fixture = {
                    "campaign_id": "synthetic", "runner": {"kind": kind}, "legs": [leg],
                    "leg_defaults": {"prefill_tokens": 2048, "decode_tokens": 512},
                    "span_template": {"legs_per_span": 1, "soak_s": 1950, "fixed_overhead_s": 1200,
                                      "leg_budget_s": 1750, "leg_worst_case_s": 2700, "redo_quota": 0},
                    "frozen": {"commit": "a" * 40}, "desk": {"adapter": "leg-summary-v1"},
                    "stop_rules": n1.STOP_RULES,
                }
                out_dir = Path(tmp) / "run"
                rc, _, _, _ = runner.run_mock(
                    kit=fixture, kit_sha256="c" * 64, output=out_dir,
                    t0_epoch=epoch("2026-12-05T13:18"), windows=WINDOW,
                )
                self.assertEqual(rc, 0)
                rows = [(out_dir / file).read_bytes().replace(str(out_dir).encode(), b"$OUT") for file in files]
                self.assertEqual(n1.digest(b"\0".join(rows)), "".join(digest_parts))


class MeterTests(unittest.TestCase):
    def test_meter_readiness_requires_a_fresh_complete_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stream = root / "stream-001.jsonl"
            header = {"k": "h", "status": "streaming", "start_raw_ns": 99_000_000_000,
                      "start_mono_ns": 99_000_000_000}
            stale = {"k": "b", "n": 1, "p": "0" * 40, "rx": 70_000_000_000}
            fresh = stale | {"rx": 99_500_000_000}
            stream.write_text(json.dumps(header) + "\n" + json.dumps(stale) + "\n" + json.dumps(fresh))
            liveness = meter.MeterLiveness(root, clock=lambda: 100, raw_clock=lambda: 100_000_000_000)
            liveness.check()
            self.assertEqual(liveness.last_sample, 70)
            with stream.open("a") as handle:
                handle.write("\n")
            supervisor = SimpleNamespace(poll=lambda: None, process=SimpleNamespace(poll=lambda: None))
            with patch.object(meter.time, "monotonic", return_value=100):
                self.assertEqual(meter.await_meter_ready(supervisor, liveness),
                                 {"ready": True, "last_sample_monotonic_s": 99.5})
