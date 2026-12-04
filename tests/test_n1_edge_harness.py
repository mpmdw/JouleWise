"""Synthetic N1 timing, cadence envelope and schedule checks."""

from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise.adapters.mlx_runtime import MlxRuntimeAdapter
from joulewise.adapters.n1_mlx import N1MlxAdapter
from joulewise.adapters.n1_powermetrics import N1PowermetricsAdapter
from joulewise.adapters.n1_timing import EdgeOptions, PhaseReference
from joulewise.adapters.powermetrics import PowermetricsTelemetryAdapter
from joulewise.cadence import kit, legs, meter, n1_edge as n1, queue
from joulewise.clock import FakeClock
from joulewise.interfaces import AdapterResult
from scripts import cadence_legs_runner as runner, launch_cadence_span as launcher, n1_edge_kit, n1_leg_runtime
from tests.test_mlx_runtime import FakeTokenizer, make_config


FROZEN = {"commit": "a" * 40, "paths": {"scripts/cadence_legs_runner.py": "b" * 64}}
WINDOW = [legs.parse_window(n1.BATCH_WINDOW)]
SOAK_WINDOW = [legs.parse_window(n1.SOAK_WINDOW)]
DATES = tuple(date(2026, 12, day) for day in (5, 5, 6, 6, 7))


def epoch(local):
    return datetime.fromisoformat(local).replace(tzinfo=legs.LOCAL_ZONE).timestamp()


class TimingTests(unittest.TestCase):
    def test_grid_is_captured_at_handoff_instead_of_idle_sampler_start(self):
        clock = FakeClock(1000)
        reference = PhaseReference(1000, .1, "projected_sampler_map", 999.99, 1000.01)
        sampler = N1PowermetricsAdapter(clock, Path("synthetic-origin"))
        config = make_config()
        with patch.object(PowermetricsTelemetryAdapter, "start_sampling", return_value=AdapterResult(ok=True)), patch(
            "joulewise.adapters.n1_powermetrics.phase_reference", return_value=reference,
        ) as observe:
            sampler._admission_sampling_start_requested = True
            self.assertTrue(sampler.start_sampling(config).ok)
            self.assertIsNone(sampler.reference)
            observe.assert_not_called()
            sampler._admission_sampling_start_requested = False
            self.assertTrue(sampler.start_sampling(config).ok)
            self.assertIs(sampler.reference, reference)
            observe.assert_called_once_with(sampler, config, Path("synthetic-origin"))

    def execute(self, arm):
        clock = FakeClock(1000)
        calls = []
        stream = object()
        mx = SimpleNamespace(
            eval=lambda *arrays: calls.append(("eval", clock.now())),
            synchronize=lambda selected: calls.append(("synchronize", clock.now(), selected)),
        )

        def generate(_model, _tokenizer, _prompt, max_tokens, sampler=None):
            if arm in ("sync0", "sync1000"):
                sampler("prefill")
                calls.append(("prefill_async_eval", clock.now()))
                for index in range(max_tokens):
                    sampler("lookahead")
                    calls.append(("decode_async_eval", clock.now()))
                    yield SimpleNamespace(token=index, text=str(index), finish_reason=None)
            else:
                self.assertIs(sampler, original_sampler)
                for index in range(max_tokens):
                    yield SimpleNamespace(token=index, text=str(index), finish_reason=None)

        original_sampler = lambda logits: f"lazy:{logits}"
        reference = PhaseReference(1000, .1, "projected_sampler_map", 999.99, 1000.01)
        adapter = (
            MlxRuntimeAdapter(clock) if arm is None else
            N1MlxAdapter(clock, EdgeOptions(arm, .5), SimpleNamespace(reference=reference), 4)
        )
        adapter._mlx_lm = SimpleNamespace(__version__="0.31.3", stream_generate=generate)
        adapter._model = object()
        adapter._tokenizer = FakeTokenizer()
        with patch.object(MlxRuntimeAdapter, "_sampler_for_generation", return_value=(original_sampler, {})), patch(
            "joulewise.adapters.n1_mlx.importlib.import_module",
            return_value=SimpleNamespace(mx=mx, generation_stream=stream),
        ):
            result = adapter.run_workload(make_config())
        self.assertEqual(adapter._tokenizer.eos_token_ids, {99})
        return result, calls, stream

    def test_synchronized_pause_precedes_decode_lookahead(self):
        for arm, intended in (("sync0", 0), ("sync1000", 1)):
            with self.subTest(arm=arm):
                result, calls, stream = self.execute(arm)
                stamps = {e.phase: e for e in result.events if e.event_type == "n1_timing"}
                self.assertAlmostEqual(stamps["prefill_start"].metadata["projected_realized_fraction"], .5)
                self.assertEqual([c[0] for c in calls[:4]],
                                 ["eval", "synchronize", "prefill_async_eval", "decode_async_eval"])
                self.assertIs(calls[1][2], stream)
                self.assertAlmostEqual(calls[3][1] - calls[1][1], intended)
                self.assertLessEqual(stamps["prefill_submit"].timestamp_s, stamps["prefill_complete"].timestamp_s)
                self.assertLessEqual(stamps["prefill_complete"].timestamp_s, stamps["decode_submit"].timestamp_s)
                self.assertLessEqual(stamps["decode_submit"].timestamp_s, stamps["host_first_token"].timestamp_s)
                self.assertEqual(len([c for c in calls if c[0] == "decode_async_eval"]), 3)
                self.assertEqual(result.output_token_count, 3)
                ordering = n1_leg_runtime._ordering({name: event.metadata for name, event in stamps.items()})
                self.assertEqual(ordering["decode_submissions_before_fence"], 0)
                self.assertEqual(ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"],
                                 int(intended * 1e9))

    def test_native_preserves_stock_generation_and_names(self):
        legacy, calls, _ = self.execute(None)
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
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events = [{"event_type": event.event_type, "phase": event.phase, "metadata": event.metadata,
                       "timestamp_s": event.timestamp_s}
                      for event in native.events]
            (root / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events))
            (root / "metadata.json").write_bytes(n1.encode({"uncertainty_evidence": {"clock_anchor": {
                "status": "bounded", "first_sample_end_point_epoch_s": 1000.4,
                "admissible_lower_epoch_s": 1000.39, "admissible_upper_epoch_s": 1000.42,
            }}}))
            (root / "power_trace.csv").write_text("interval_start_s,interval_end_s\n1000.4,1000.6\n")
            row = n1_leg_runtime.timing_row(root)
            self.assertEqual(row["output_tokens"], 3)
            self.assertAlmostEqual(row["projected_start_fraction"], .5)
            self.assertAlmostEqual(row["realized_start_support"]["fraction"], .25)
            self.assertAlmostEqual(row["realized_start_support"]["same_support_lower_fraction"], .15)
            self.assertAlmostEqual(row["realized_start_support"]["same_support_upper_fraction"], .3)
            self.assertEqual(row["stamps"]["prefill_start_s"], row["timing"]["prefill_start"]["epoch_s"])
            self.assertIsNone(row["ordering"])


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

    def test_failed_span_writes_the_entire_registered_roster(self):
        doc = n1.make_kit(n1.schedule(n1.MASTER_SEED, 0), FROZEN, "c" * 64)
        t0 = epoch("2026-12-05T13:18")
        plan = legs.plan_span(doc, t0_epoch=t0, windows=WINDOW)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic"
            deps = runner.mock_deps(path, runner.FakeClock(t0))
            def reaches_cap(*args, **kwargs):
                raise runner.N1SlotCap("synthetic slot cap", 3)
            deps.run_leg = reaches_cap
            rc = runner.run_span(kit=doc, kit_sha256="b" * 64, output=path, windows=WINDOW,
                                 deadline=runner.launch_deadline(plan), deps=deps)
            rows = [json.loads(line) for line in (path / n1.ROWS_NAME).read_text().splitlines()]
            self.assertEqual(rc, 3)
            self.assertEqual(rows[0]["close_status"], "not_clean")
            self.assertEqual(rows[0]["counted"], False)
            self.assertEqual([row["status"] for row in rows[1:]], ["over_cap"] + ["not_started"] * 11)
            self.assertTrue(all(row["bundle"] is None for row in rows[1:]))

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
