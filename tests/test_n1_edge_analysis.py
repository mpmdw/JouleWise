"""Synthetic-fixture tests for the N1 frozen analysis (joulewise/n1_edge_analysis.py).

Every fixture here is simulated: a piecewise-constant rail waveform (quiet,
prefill, decode, gap, dwell) is averaged over powermetrics-like records of
about 130 ms, so the prefill energy of every run is known exactly. No bundle,
custody file or measured value is read. The registration is
docs/registrations/n1_edge_v1.md; section numbers below point there.
"""

from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import math
import os
import random
import re
import statistics
import subprocess
import tempfile
import unittest
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from joulewise import n1_edge_analysis as n1
from joulewise.bundle_read import TracePoint, Window
from tests.git_fixture import init_git_fixture

REPO = Path(__file__).resolve().parents[1]
REGISTRATION = REPO / "docs" / "registrations" / "n1_edge_v1.md"
EPOCH = 1_765_000_000.0
RECORD_W = 0.130
RECORD_JITTER = 0.004
REGISTERED_QUIET_S = 0.65
SHORT_QUIET_PROBE_S = 0.40


@dataclass(frozen=True)
class Profile:
    """Planning-scale synthetic powers (W) and durations (s); not measured."""

    idle_w: float
    prefill_w: float
    decode_w: float
    prefill_s: float
    decode_s: float
    prefill_sd_j: float = 0.4
    marker_lag_s: float = 0.004
    tail_s: float = 0.0
    tail_w: float = 0.0


def profiles(delta_w: float) -> dict[tuple[str, str], Profile]:
    """One profile per (model, workload); ``delta_w`` = prefill minus decode power."""

    return {
        ("qwen3-1p7b", "D42"): Profile(6.0, 25.0 + delta_w, 25.0, 0.035, 2.0, prefill_sd_j=0.05),
        ("qwen3-1p7b", "P2048"): Profile(6.0, 25.0 + delta_w, 25.0, 1.2, 2.0),
        ("qwen3-8b", "D42"): Profile(6.0, 30.0 + delta_w, 30.0, 0.070, 2.5, prefill_sd_j=0.05),
        ("qwen3-8b", "P2048"): Profile(6.0, 30.0 + delta_w, 30.0, 3.0, 2.5),
    }


@dataclass
class SimRun:
    records: list[TracePoint]
    stamps: dict[str, float | None]
    ordering: dict[str, int] | None
    true_prefill_j: float
    window_j: float


def _supports(rng: random.Random, start: float, end: float) -> list[tuple[float, float]]:
    """Jittered contiguous record supports of about 130 ms."""

    out: list[tuple[float, float]] = []
    a = start
    while a < end:
        b = a + RECORD_W + rng.uniform(-RECORD_JITTER, RECORD_JITTER)
        out.append((a, b))
        a = b
    return out


def _segments_energy(segments: list[tuple[float, float, float]], a: float, b: float, idle: float) -> float:
    covered = 0.0
    energy = 0.0
    for s, e, p in segments:
        overlap = max(0.0, min(b, e) - max(a, s))
        covered += overlap
        energy += overlap * p
    return energy + idle * ((b - a) - covered)


def simulate_run(rng: random.Random, profile: Profile, arm: str, phase: float, origin: float) -> SimRun:
    """One request. Prefill power varies by run so prefill energy has SD ~ prefill_sd_j."""

    first = origin
    supports = _supports(rng, first, first + 1.6 + profile.prefill_s * 1.02 + 1.01 + profile.decode_s + 2.5)
    quiet_start = first + 1.0
    after_quiet = quiet_start + REGISTERED_QUIET_S
    # Convenient synthetic grid; the projected-grid shortage has its own probe.
    boundary = next(b for _a, b in supports if b >= after_quiet)
    t_s = boundary + phase * RECORD_W + rng.uniform(0.0, 0.002)
    prefill_j = profile.prefill_w * profile.prefill_s + rng.gauss(0.0, profile.prefill_sd_j)
    prefill_s = profile.prefill_s * (1.0 + rng.uniform(-0.01, 0.01))
    prefill_w = prefill_j / prefill_s
    t_c = t_s + prefill_s
    if arm == "native":
        t_e = t_c + profile.marker_lag_s
        t_r = t_e + 0.00001
        decode_on = t_c
        fence_call = None
    else:
        fence_call = t_c - 0.0002
        t_e = t_c + 0.0004
        gap = 1.0 + rng.uniform(-0.002, 0.002) if arm == "sync1000" else 0.0002
        t_r = t_e + gap
        decode_on = t_r
    t_z = decode_on + profile.decode_s
    segments = [(t_s, t_c, prefill_w), (decode_on, t_z, profile.decode_w)]
    if profile.tail_s and arm == "sync1000":
        segments.append((t_c, t_c + profile.tail_s, profile.tail_w))
    end = t_z + 2.0
    records = [
        TracePoint(t=b, power_w=_segments_energy(segments, a, b, profile.idle_w) / (b - a),
                   support_start_s=a, support_end_s=b)
        for a, b in supports
        if a < end
    ]
    stamps = {
        "quiet_start_s": quiet_start,
        "prefill_start_s": t_s,
        "prefill_end_s": t_e,
        "decode_start_s": t_r,
        "decode_end_s": t_z,
        "fence_call_s": fence_call,
    }
    ordering = None
    if arm != "native":
        call = 10_000_000_000
        ret = call + int((t_e - fence_call) * 1e9)
        ordering = {
            "fence_call_mono_ns": call,
            "fence_return_mono_ns": ret,
            "decode_submit_mono_ns": ret + int((t_r - t_e) * 1e9),
            "decode_submissions_before_fence": 0,
        }
    true_prefill = prefill_j + (profile.tail_w - profile.idle_w) * profile.tail_s * (arm == "sync1000")
    window = _segments_energy(segments, t_s, t_e, profile.idle_w)
    return SimRun(records, stamps, ordering, true_prefill, window)


class Collection:
    """A full synthetic collection written as rows files plus an in-memory loader."""

    def __init__(self, root: Path, seed: int, delta_w: float, *, bracket: str = "not_wired",
                 b_s: float | None = None, profile_overrides=None, spans=n1.COUNTED_SPANS):
        self.root = root
        self.rng = random.Random(seed)
        self.profiles = profiles(delta_w)
        if profile_overrides:
            self.profiles.update(profile_overrides)
        self.bundles: dict[Path, n1.BundleRecords] = {}
        self.truth: dict[str, float] = {}
        self.paths: list[Path] = []
        self.runs: dict[str, dict] = {}
        for span_id in spans:
            span_dir = root / span_id
            span_dir.mkdir(parents=True)
            rows = [self.span_row(span_id, bracket, b_s)]
            for seq, (model, workload, arm, phase) in enumerate(n1.registered_roster(span_id), start=1):
                rows.append(self.run_row(span_dir, span_id, seq, model, workload, arm, phase))
            path = span_dir / "n1_rows.jsonl"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            self.paths.append(path)

    @staticmethod
    def span_row(span_id: str, bracket: str, b_s: float | None) -> dict:
        return {
            "schema": n1.ROWS_SCHEMA_ID, "kind": "span", "span_id": span_id,
            "counted": span_id != "S0", "kit_sha256": "a" * 64, "n1_pin": "b" * 40,
            "master_seed": n1.MASTER_SEED, "os_build": "25A100", "part1_os_build": "25A100",
            "span_exclusion": None, "close_status": "clean",
            "bracket": {"status": bracket, "b_s": b_s},
        }

    def run_row(self, span_dir: Path, span_id: str, seq: int, model: str, workload: str,
                arm: str, phase: float) -> dict:
        run_id = f"{span_id}-{seq:03d}"
        sim = simulate_run(self.rng, self.profiles[(model, workload)], arm, phase,
                           EPOCH + 1000.0 * len(self.runs))
        bundle = f"bundles/{run_id}"
        token_hash = hashlib.sha256(f"{model}/{workload}".encode()).hexdigest()
        timing = {
            "prefill_start": {"epoch_s": sim.stamps["prefill_start_s"], "quiet_start_s": sim.stamps["quiet_start_s"]},
            "decode_end": {"output_tokens": 512, "token_ids_sha256": token_hash},
        }
        if sim.ordering is not None:
            for phase_name, epoch_name, mono_name in (
                ("prefill_fence_enter", "fence_call_s", "fence_call_mono_ns"),
                ("prefill_complete", "prefill_end_s", "fence_return_mono_ns"),
                ("decode_submit", "decode_start_s", "decode_submit_mono_ns"),
            ):
                timing[phase_name] = {
                    "epoch_s": sim.stamps[epoch_name], "monotonic_after_s": sim.ordering[mono_name] / 1e9,
                    "decode_submissions_before_fence": 0,
                }
        self.bundles[span_dir / bundle] = n1.BundleRecords(
            records=sim.records, m_s=0.002, s_s=0.0005,
            prefill_windows=[Window(sim.stamps["prefill_start_s"], sim.stamps["prefill_end_s"])],
            decode_windows=[Window(sim.stamps["decode_start_s"], sim.stamps["decode_end_s"])],
            run_id=run_id, timing=timing,
        )
        self.truth[run_id] = sim.true_prefill_j
        row = {
            "schema": n1.ROWS_SCHEMA_ID, "kind": "run", "span_id": span_id, "seq": seq,
            "run_id": run_id, "model": model, "workload": workload, "arm": arm,
            "phase_cmd": phase, "gap_ms_cmd": 1000 if arm == "sync1000" else 0,
            "status": "completed", "bundle": bundle, "part1_exclusions": [],
            "battery_assist": False, "quiet_cpu_ok": True, "phase_fallback": False,
            "output_tokens": 512, "output_token_ids_sha256": hashlib.sha256(
                f"{model}/{workload}".encode()).hexdigest(),
            "stamps": sim.stamps, "ordering": sim.ordering,
        }
        self.runs[run_id] = row
        return row

    def rewrite(self, mutate) -> None:
        """Apply ``mutate(row)`` to every run row and rewrite the files."""

        for path in self.paths:
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            rows = [mutate(row) if row["kind"] == "run" else row for row in rows]
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def loader(self, bundle: Path) -> n1.BundleRecords:
        return self.bundles[bundle]

    def analyse(self, fitter=None) -> dict:
        kwargs = {"loader": self.loader}
        if fitter is not None:
            kwargs["fitter"] = fitter
        return n1.analyse(n1.read_rows(self.paths), **kwargs)


def make_run(sim: SimRun, model: str, workload: str, arm: str, phase: float) -> n1.Run:
    run = n1.Run(row={"stamps": sim.stamps}, span_id="S1", model=model, workload=workload,
                 arm=arm, phase_cmd=phase)
    run.records = sim.records
    run.m_s = 0.002
    run.s_s = 0.0005
    n1.compute_run_values(run)
    return run


def target_beta(rng: random.Random, profile: Profile, workload: str, runs: int = 2000) -> float:
    """Monte Carlo expectation of the observed-arm estimand for this fixture."""
    strata = {
        arm: {key: [] for key in n1.REALIZED_STRATA}
        for arm in ("native", "sync1000")
    }
    for index in range(runs):
        phase = n1.PHASES[index % 4]
        for arm, key in (("native", "A.base"), ("sync1000", "T.base")):
            sim = simulate_run(rng, profile, arm, phase, EPOCH)
            run = make_run(sim, "qwen3-1p7b", workload, arm, phase)
            strata[arm][run.values["r.base"]].append(run.values[key])
    means = [statistics.fmean(statistics.fmean(values) for values in bins.values()) for bins in strata.values()]
    return means[0] - means[1]


class QuietLevelRuleTests(unittest.TestCase):
    """§6.2: T recovers the prefill energy exactly when quiet is flat."""

    def test_gapped_prefill_is_exact_on_flat_quiet(self) -> None:
        rng = random.Random(1)
        for workload in ("P2048", "D42"):
            profile = profiles(10.0)[("qwen3-1p7b", workload)]
            for phase in n1.PHASES:
                sim = simulate_run(rng, profile, "sync1000", phase, EPOCH)
                run = make_run(sim, "qwen3-1p7b", workload, "sync1000", phase)
                for variant in ("base", "V1"):
                    self.assertAlmostEqual(run.values[f"T.{variant}"], sim.window_j, places=5)

    def test_native_held_average_error_matches_step_model(self) -> None:
        # One record of width w holds the edge at fraction f: the held-average
        # error is -f(1-f) w (P_pre - P_dec) (registration §6.4 planning model).
        w, f, p_pre, p_dec, idle = 0.13, 0.3, 40.0, 20.0, 5.0
        records = []
        a = EPOCH
        for index in range(20):
            b = a + w
            records.append((a, b))
            a = b
        t_s = records[5][0]
        t_c = records[10][0] + f * w

        def power(a: float, b: float) -> float:
            segments = [(t_s, t_c, p_pre), (t_c, records[-1][1], p_dec)]
            return _segments_energy(segments, a, b, idle) / (b - a)

        curve = [TracePoint(t=b, power_w=power(a, b), support_start_s=a, support_end_s=b) for a, b in records]
        estimate = n1.q_window_energy(curve, t_s, t_c, before=n1.QuietSide(records[0][0], t_s), after=None)
        truth = p_pre * (t_c - t_s)
        self.assertAlmostEqual(estimate - truth, -f * (1 - f) * w * (p_pre - p_dec), places=5)

    def test_single_record_holding_both_edges(self) -> None:
        records = [TracePoint(t=EPOCH + (i + 1) * 0.13, power_w=5.0, support_start_s=EPOCH + i * 0.13,
                              support_end_s=EPOCH + (i + 1) * 0.13) for i in range(10)]
        a, b = records[4].support_start_s, records[4].support_end_s
        t_s, t_d = a + 0.03, a + 0.07
        energy = 5.0 * (t_s - a) + 50.0 * (t_d - t_s) + 7.0 * (b - t_d)
        records[4] = TracePoint(t=b, power_w=energy / (b - a), support_start_s=a, support_end_s=b)
        records[5] = TracePoint(t=records[5].t, power_w=7.0, support_start_s=records[5].support_start_s,
                                support_end_s=records[5].support_end_s)
        value = n1.q_window_energy(records, t_s, t_d, before=n1.QuietSide(EPOCH, t_s),
                                   after=n1.QuietSide(t_d, EPOCH + 2.0))
        self.assertAlmostEqual(value, 50.0 * (t_d - t_s), places=5)

    def test_quiet_side_must_hold_a_whole_record(self) -> None:
        records = [TracePoint(t=EPOCH + (i + 1) * 0.13, power_w=5.0, support_start_s=EPOCH + i * 0.13,
                              support_end_s=EPOCH + (i + 1) * 0.13) for i in range(10)]
        t_s = EPOCH + 0.13 * 2 + 0.05
        with self.assertRaises(n1.N1Refusal) as raised:
            n1.q_window_energy(records, t_s, t_s + 0.5, before=n1.QuietSide(EPOCH + 0.2, t_s), after=None)
        self.assertEqual(raised.exception.code, "n1.quiet_side_unresolved")


class StatisticsTests(unittest.TestCase):
    def test_t_multiplier_and_bonferroni_level(self) -> None:
        self.assertAlmostEqual(n1.t_multiplier(0.975, 10), 2.228138852, places=6)
        self.assertAlmostEqual(n1.E1_QUANTILE, 1 - 0.05 / 8)

    def test_welch_df_matches_hand_value(self) -> None:
        # Two components (c, n): (1.0, 5) and (2.0, 9): (3^2)/(1/4 + 4/8) = 12.
        self.assertEqual(n1.welch_df([(1.0, 5), (2.0, 9)]), 12)

    def test_welch_does_not_square_the_original_scale(self) -> None:
        self.assertEqual(n1.welch_df([(1e240, 5), (2e240, 9)]), 12)

    def test_e1_words(self) -> None:
        self.assertEqual(n1.e1_word((-1.0, 1.0), 1.69), n1.WITHIN)
        self.assertEqual(n1.e1_word((-1.0, 1.69), 1.69), n1.INDETERMINATE)
        self.assertEqual(n1.e1_word((-3.0, -1.70), 1.69), n1.OUTSIDE)
        self.assertEqual(n1.e1_word((-3.0, -1.69), 1.69), n1.INDETERMINATE)


class SchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = n1._load_schema()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_schema_enums_are_the_registered_constants(self) -> None:
        run = self.schema["$defs"]["run_row"]["properties"]
        self.assertEqual(tuple(run["model"]["enum"]), n1.MODELS)
        self.assertEqual(tuple(run["workload"]["enum"]), n1.WORKLOADS)
        self.assertEqual(tuple(run["arm"]["enum"]), n1.ARMS)
        self.assertEqual(tuple(run["phase_cmd"]["enum"]), n1.PHASES)
        self.assertEqual(run["schema"]["const"], n1.ROWS_SCHEMA_ID)
        spans = self.schema["$defs"]["span_id"]["enum"]
        self.assertEqual(tuple(spans[1:]), n1.COUNTED_SPANS)

    def _row(self) -> dict:
        collection = Collection(Path(self.tmp.name) / "c", 3, 5.0, spans=("S1",))
        rows = [json.loads(line) for line in collection.paths[0].read_text().splitlines()[1:]]
        return next(row for row in rows if row["arm"] == "native")

    def test_valid_and_invalid_rows(self) -> None:
        row = self._row()
        self.assertEqual(n1._schema_problems(row, self.schema, self.schema, "r"), [])
        broken = [
            {**row, "extra": 1},
            {key: value for key, value in row.items() if key != "ordering"},
            {**row, "arm": "sync500"},
            {**row, "phase_cmd": True},
            {**row, "seq": 0},
            {**row, "output_token_ids_sha256": "XYZ"},
            {**row, "stamps": {**row["stamps"], "prefill_start_s": "now"}},
        ]
        for candidate in broken:
            self.assertNotEqual(n1._schema_problems(candidate, self.schema, self.schema, "r"), [], candidate)

    def test_semantic_rules(self) -> None:
        row = self._row()
        self.assertEqual(row["arm"], "native")
        self.assertEqual(n1._row_semantic_problems(row), [])
        self.assertTrue(n1._row_semantic_problems({**row, "status": "failed"}))
        self.assertTrue(n1._row_semantic_problems({**row, "gap_ms_cmd": 1000}))
        ordering = {"fence_call_mono_ns": 1, "fence_return_mono_ns": 2,
                    "decode_submit_mono_ns": 3, "decode_submissions_before_fence": 0}
        self.assertTrue(n1._row_semantic_problems({**row, "ordering": ordering}))
        self.assertEqual(n1._row_semantic_problems(
            {**row, "arm": "sync1000", "gap_ms_cmd": 1000, "ordering": ordering}), [])

    def test_roster_departures_are_disclosed_not_refused(self) -> None:
        collection = Collection(Path(self.tmp.name) / "r", 4, 5.0, spans=("S1",))
        lines = collection.paths[0].read_text().splitlines()
        collection.paths[0].write_text("\n".join(lines[:-1]) + "\n")
        record = collection.analyse()
        self.assertEqual(record["roster_deviations"], [
            "S1: seq is not 1..72", "S1: run design differs from the registered roster"])


class RosterTests(unittest.TestCase):
    """§3.3: the registered randomization."""

    def test_counted_roster_is_balanced_and_latin(self) -> None:
        cells = {}
        first_blocks = []
        for span_id in n1.COUNTED_SPANS:
            roster = n1.registered_roster(span_id)
            self.assertEqual(len(roster), 72)
            for item in roster:
                cells[item] = cells.get(item, 0) + 1
            first_blocks.append([roster[18 * b][:2] for b in range(4)])
            for arm_pair in {(m, w, a) for m, w, a, _ in roster}:
                self.assertEqual(sum(1 for item in roster if item[:3] == arm_pair), 6)
        self.assertEqual(len(cells), 48)
        self.assertEqual(set(cells.values()), {6})
        for position in range(4):
            self.assertEqual(len({blocks[position] for blocks in first_blocks}), 4)

    def test_roster_is_deterministic_and_seeded(self) -> None:
        self.assertEqual(n1.registered_roster("S2"), n1.registered_roster("S2"))
        self.assertNotEqual(n1.registered_roster("S2"), n1.registered_roster("S2", "other-seed"))
        smoke = n1.registered_roster("S0")
        self.assertEqual(len(smoke), 12)
        self.assertEqual({item[2] for item in smoke}, set(n1.ARMS))
        self.assertEqual({item[3] for item in smoke}, set(n1.PHASES))


class PowerModelCheckTests(unittest.TestCase):
    """§9: simulated designs at ~130 ms with known truth."""

    def test_e1_interval_coverage(self) -> None:
        designs = 200
        profile = profiles(15.0)[("qwen3-1p7b", "P2048")]
        truth = target_beta(random.Random(11), profile, "P2048")
        rng = random.Random(12)
        covered = 0
        for _design in range(designs):
            runs = []
            for arm in ("native", "sync1000"):
                for phase in n1.PHASES:
                    for _ in range(6):
                        sim = simulate_run(rng, profile, arm, phase, EPOCH)
                        runs.append(make_run(sim, "qwen3-1p7b", "P2048", arm, phase))
            result = n1.beta_for_pair(runs, ("qwen3-1p7b", "P2048"))
            self.assertTrue(result["estimable"], result.get("reasons"))
            half = result["h_j"] + result["a_id_j"]
            covered += abs(result["beta_j"] - truth) <= half
        self.assertGreaterEqual(covered / designs, 0.95)

    def test_tail_shows_up_in_identification_allowance(self) -> None:
        tail = Profile(6.0, 40.0, 25.0, 1.2, 2.0, tail_s=0.08, tail_w=20.0)
        flat = Profile(6.0, 40.0, 25.0, 1.2, 2.0)
        allowances = []
        for profile in (flat, tail):
            rng = random.Random(21)
            runs = []
            for arm in ("native", "sync1000"):
                for phase in n1.PHASES:
                    for _ in range(6):
                        runs.append(make_run(simulate_run(rng, profile, arm, phase, EPOCH),
                                             "qwen3-1p7b", "P2048", arm, phase))
            allowances.append(n1.beta_for_pair(runs, ("qwen3-1p7b", "P2048"))["a_id_j"])
        self.assertGreater(allowances[1], allowances[0])


class DecisionScenarioTests(unittest.TestCase):
    """Full pipeline on synthetic collections: rows -> words -> sentences."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_within_case(self) -> None:
        record = Collection(self.root / "w", 31, 5.0).analyse()
        words = {(c["model"], c["phase"]): c["word"] for c in record["E1"]}
        self.assertEqual(set(words.values()), {n1.WITHIN}, record["E1"])
        self.assertEqual(record["counts"]["kept"], 288)
        self.assertEqual(record["E3"]["word"], n1.NOT_ESTIMABLE)
        text = " ".join(record["sentences"])
        self.assertIn("inside the Part 1 comparison threshold of 2.31 J", text)
        self.assertIn(n1.SENTENCE_SCOPE, text)
        self.assertIn("under a working assumption of independent runs", text)
        self.assertIsNone(record["part1_limitations"])
        self.assertEqual(record["counts"]["quiet_cpu_unobserved_kept_by_arm"],
                         {"native": 0, "sync0": 0, "sync1000": 0})
        # Request-window contention is never observed: the limitation prints anyway.
        self.assertIn(n1.SENTENCE_QUIET_CPU_UNOBSERVED.format(
            n=0, kept=288, native=0, sync0=0, sync1000=0), record["sentences"])

    def test_unobserved_contention_is_counted_per_arm_and_disclosed(self) -> None:
        collection = Collection(self.root / "q", 37, 5.0)
        sync_ids = [rid for rid, row in collection.runs.items() if row["arm"] == "sync1000"][:3]
        native_id = next(rid for rid, row in collection.runs.items() if row["arm"] == "native")

        def mutate(row: dict) -> dict:
            if row["arm"] == "sync0" or row["run_id"] in sync_ids:
                return {**row, "quiet_cpu_ok": None}
            if row["run_id"] == native_id:  # unobserved but excluded elsewhere: not counted
                return {**row, "quiet_cpu_ok": None, "output_token_ids_sha256": "0" * 64}
            return row

        collection.rewrite(mutate)
        record = collection.analyse()
        counts = record["counts"]
        self.assertEqual(counts["kept"], 287)  # null never excludes; the token mismatch does
        self.assertEqual(counts["kept_by_arm"], {"native": 95, "sync0": 96, "sync1000": 96})
        self.assertEqual(counts["quiet_cpu_unobserved_kept_by_arm"],
                         {"native": 0, "sync0": 96, "sync1000": 3})
        self.assertNotIn("n1.quiet_cpu", counts["exclusions"])
        expected = n1.SENTENCE_QUIET_CPU_UNOBSERVED.format(
            n=99, kept=287, native=0, sync0=96, sync1000=3)
        self.assertIn(expected, record["sentences"])
        self.assertLess(record["sentences"].index(n1.SENTENCE_SCOPE),
                        record["sentences"].index(expected))

    def test_outside_case(self) -> None:
        record = Collection(self.root / "o", 32, 300.0).analyse()
        prefill = [c for c in record["E1"] if c["phase"] == "prefill"]
        for cell in prefill:
            self.assertEqual(cell["word"], n1.OUTSIDE, cell)
            self.assertLess(cell["beta_j"], -cell["tau_j"])
        self.assertIn("outside the Part 1 comparison threshold", " ".join(record["sentences"]))
        outside = [cell for cell in record["E1"] if cell["word"] == n1.OUTSIDE]
        limitation = n1.SENTENCE_OUTSIDE_LIMITATION.format(
            cells=n1._join([n1._cell_name(cell) for cell in outside])
        )
        self.assertEqual(record["part1_limitations"], limitation)
        for cell, sentence in zip(record["E1"], record["sentences"][1:5], strict=True):
            self.assertEqual(limitation in sentence, cell["word"] == n1.OUTSIDE)

    def test_indeterminate_case(self) -> None:
        # Monte-Carlo beta* is about -2.31 J (the 1.7B prefill tau) at dP = 122 W.
        record = Collection(self.root / "i", 33, 122.0).analyse()
        cell = next(c for c in record["E1"] if (c["model"], c["phase"]) == ("qwen3-1p7b", "prefill"))
        self.assertEqual(cell["word"], n1.INDETERMINATE, cell)

    def test_not_estimable_when_kept_minimum_fails(self) -> None:
        collection = Collection(self.root / "n", 34, 5.0)
        dropped = {"count": 0}

        def drop(row: dict) -> dict:
            if (row["model"], row["workload"], row["arm"]) == ("qwen3-8b", "P2048", "native") and dropped["count"] < 9:
                dropped["count"] += 1
                return {**row, "status": "failed", "bundle": None}
            return row

        collection.rewrite(drop)
        record = collection.analyse()
        cell = next(c for c in record["E1"] if (c["model"], c["phase"]) == ("qwen3-8b", "prefill"))
        self.assertEqual(cell["word"], n1.NOT_ESTIMABLE)
        self.assertIn("native complete cases 15 < 16", cell["reasons"])
        self.assertIn("could not estimate the observed-arm contrast", " ".join(record["sentences"]))

    def test_structural_exclusions(self) -> None:
        collection = Collection(self.root / "x", 35, 5.0)
        native_ids = [rid for rid, row in collection.runs.items() if row["arm"] == "native"][:2]
        edits = {
            native_ids[0]: lambda r: {**r, "output_token_ids_sha256": "0" * 64},
            native_ids[1]: lambda r: {**r, "quiet_cpu_ok": False},
        }
        sync_ids = [rid for rid, row in collection.runs.items() if row["arm"] == "sync1000"][:3]
        edits[sync_ids[0]] = lambda r: {**r, "ordering": {**r["ordering"], "decode_submissions_before_fence": 1}}
        edits[sync_ids[1]] = lambda r: {**r, "ordering": {**r["ordering"], "decode_submit_mono_ns": r["ordering"]["fence_return_mono_ns"] + 900_000_000}}
        edits[sync_ids[2]] = lambda r: {**r, "ordering": None}
        collection.rewrite(lambda row: edits.get(row["run_id"], lambda r: r)(row))
        record = collection.analyse()
        exclusions = record["counts"]["exclusions"]
        for code in ("n1.token_witness_mismatch", "n1.quiet_cpu", "n1.submission_before_fence",
                     "n1.gap_realized_off", "n1.ordering_unverified"):
            self.assertEqual(exclusions.get(code), 1, (code, exclusions))
        readmitted = record["labelled_lines"]["with_load_correlated_exclusions_readmitted"]
        self.assertEqual(len(readmitted), 4)

    def test_os_build_change_excludes_later_spans_and_disclosure(self) -> None:
        collection = Collection(self.root / "b", 36, 5.0)
        for path in collection.paths:
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            if rows[0]["span_id"] == "S4":
                rows[0]["os_build"] = "25B200"
            rows[0]["part1_os_build"] = "24G90"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        record = collection.analyse()
        self.assertEqual(record["spans"]["S4"]["exclusion"], "os_build_change")
        disclosure = "N1 ran on macOS build 25A100. Part 1's sessions ran on build 24G90."
        self.assertTrue(all(sentence.endswith(disclosure) for sentence in record["sentences"]))

    def test_enclosure_and_transfer_with_brackets(self) -> None:
        calls = {"n": 0}

        def fitter(run: n1.Run, b_s: float) -> list[dict]:
            calls["n"] += 1
            edges = ["decode_rise"] + (["prefill_fall"] if run.workload == "P2048" else [])
            return [{"edge": e, "detected": True, "interval_s": [-0.001, 0.001]} for e in edges]

        record = Collection(self.root / "e", 37, 5.0, bracket="accepted", b_s=0.01).analyse(fitter=fitter)
        self.assertEqual(calls["n"], 96)
        self.assertEqual(record["E3"]["attempted"], 144)
        self.assertEqual(record["E3"]["word"], n1.DESCRIPTIVE)
        for key, value in record["E2"]["pairs"].items():
            self.assertEqual(value["word"], n1.ENCLOSED, key)
            self.assertNotEqual(value["word"], n1.VIOLATED)
        pooled, table = record["sentences"][-1].split("\n\n", 1)
        self.assertEqual(pooled, n1.SENTENCE_E3.format(**record["E3"]))
        self.assertIn("| S1 | qwen3-1p7b | P2048 | prefill_fall |", table)
        self.assertIn("| S4 | qwen3-8b | D42 | decode_rise |", table)
        without_table = deepcopy(record)
        without_table["E3"]["by_span_model_workload_edge"] = {}
        self.assertNotIn(pooled, "\n".join(n1.render_sentences(without_table)))
        self.assertNotIn("enclosure", record["sentences"][0])


class EdgeFitTests(unittest.TestCase):
    """§7.2: Part 1's unmodified rectangle fit on synthetic gapped runs."""

    def test_fitted_edges_sit_near_the_stamps(self) -> None:
        rng = random.Random(41)
        profile = Profile(6.0, 45.0, 30.0, 1.5, 2.0)
        for phase in (0.0, 0.5):
            sim = simulate_run(rng, profile, "sync1000", phase, EPOCH)
            run = make_run(sim, "qwen3-1p7b", "P2048", "sync1000", phase)
            edges = n1.edge_residuals(run, 0.05)
            self.assertEqual([e["edge"] for e in edges], ["prefill_fall", "decode_rise"])
            for edge in edges:
                self.assertTrue(edge["detected"], edge)
                low, high = edge["interval_s"]
                self.assertLess(max(abs(low), abs(high)), 0.05, edge)
                self.assertGreaterEqual(high - low + 1e-12, 2 * run.m_s)
            spans = {"S1": {"counted": True, "bracket": {"status": "accepted", "b_s": 1e-6}}}
            result = n1.e3_transfer([run], spans)
            self.assertEqual(result["attempted"], 2)
            self.assertEqual(result["within"], 0)


class RegistrationConsistencyTests(unittest.TestCase):
    """The registration quotes the code's sentences and cites current hashes."""

    def setUp(self) -> None:
        self.text = REGISTRATION.read_text(encoding="utf-8")

    def test_sentence_templates_are_registered_verbatim(self) -> None:
        templates = [
            n1.SENTENCE_E1_LEAD, *n1.SENTENCE_E1_TAIL.values(), n1.SENTENCE_E1_NOT_ESTIMABLE,
            n1.SENTENCE_SCOPE, n1.SENTENCE_A0, n1.SENTENCE_A0_UNFLAGGED,
            n1.SENTENCE_A0_D42, n1.SENTENCE_A0_UNAVAILABLE,
            n1.SENTENCE_E3, n1.SENTENCE_E3_NOT_ESTIMABLE, *n1.HEADLINE_E1.values(), n1.SENTENCE_TRANSFER,
            n1.SENTENCE_E1_INDEPENDENCE, n1.SENTENCE_OUTSIDE_LIMITATION, n1.SENTENCE_LABEL,
            n1.SENTENCE_PREREGISTERED, n1.SENTENCE_TABLE_S5_MISMATCH, n1.SENTENCE_ABSENT_DATE_RULE,
            n1.SENTENCE_E2_VIOLATED, n1.SENTENCE_OS_BUILD, n1.SENTENCE_QUIET_CPU_UNOBSERVED,
            n1.SENTENCE_RECORD_REFUSAL,
        ]
        flat = re.sub(r"\s+", " ", self.text)
        for template in templates:
            self.assertIn(re.sub(r"\s+", " ", template.strip()), flat, template)

    def test_cited_hashes_match_the_files(self) -> None:
        n1.check_registered_pins(self.text.encode())
        section = self.text.split("## 13. Freeze record", 1)[1].split("## 14.", 1)[0]
        paths = re.findall(r"^\| [^|]+ \| `([^`]+)` \| `[0-9a-f]{64}` \|$", section, re.M)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in paths:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((REPO / path).read_bytes())
            for path in ("joulewise/n1_edge_analysis.py", "docs/registrations/n1_edge_v1.schema.json",
                         "scripts/paper/partial_record_enclosure.py"):
                target = root / path
                original = target.read_bytes()
                with self.subTest(path=path), target.open("ab") as handle:
                    handle.write(b"\n")
                with self.assertRaisesRegex(n1.N1Refusal, re.escape(path)):
                    n1.check_registered_pins(self.text.encode(), root)
                target.write_bytes(original)

    def test_registered_constants(self) -> None:
        self.assertEqual(n1.TAU_J[("qwen3-1p7b", "decode")], 1.69)
        self.assertEqual(n1.TAU_J[("qwen3-1p7b", "prefill")], 2.31)
        self.assertEqual(n1.TAU_J[("qwen3-8b", "decode")], 2.39)
        self.assertEqual(n1.TAU_J[("qwen3-8b", "prefill")], 2.41)
        for value in n1.TAU_J.values():
            self.assertIn(f"{value:.2f} J", self.text)


class AdversarialReviewTests(unittest.TestCase):
    """Executing review probes under the revised registered estimands."""

    setUp = DecisionScenarioTests.setUp

    def code(self, code, operation):
        with self.assertRaises(n1.N1Refusal) as caught:
            operation()
        self.assertEqual(caught.exception.code, code)

    def test_missing_arm_all_excluded_and_deterministic_replay(self):
        # P01, P02, P16
        c = Collection(self.root / "missing", 31, 5.0)
        c.rewrite(lambda r: dict(r, status="not_started", bundle=None) if r["arm"] == "sync1000" else r)
        first = c.analyse()
        self.assertTrue(all(cell["word"] == n1.NOT_ESTIMABLE for cell in first["E1"]))
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(c.analyse(), sort_keys=True))
        with patch.object(c, "loader", side_effect=AssertionError("excluded span read")):
            for path in c.paths:
                rows = path.read_text().splitlines()
                rows[0] = json.dumps(dict(json.loads(rows[0]), span_exclusion="identity_mismatch"))
                path.write_text("\n".join(rows) + "\n")
            excluded = c.analyse()
        self.assertEqual(excluded["counts"]["kept"], 0)
        c.paths.reverse()
        reordered = n1.analyse(n1.read_rows(c.paths), loader=c.loader)
        excluded["inputs"]["rows_files"].reverse()
        self.assertEqual(reordered, excluded)

    def test_duplicate_sequence_run_and_bundle_replay(self):
        # P03/P04. Fifteen genuine native runs remain before the replay.
        c = Collection(self.root / "replay", 34, 5.0)
        candidates = [r for r in c.runs.values()
                      if (r["model"], r["workload"], r["arm"]) == ("qwen3-8b", "P2048", "native")]
        lost = {r["run_id"] for r in candidates[:9]}
        c.rewrite(lambda r: dict(r, status="failed", bundle=None) if r["run_id"] in lost else r)
        result = c.analyse()["E1"][3]
        self.assertEqual(result["counts"]["native_kept"], 15)
        self.assertEqual(result["word"], n1.NOT_ESTIMABLE)

        row = candidates[9]
        path = next(path for path in c.paths if path.parent.name == row["span_id"])
        original = path.read_text()
        for replay, code in (
            (row, "rows_duplicate_seq"),
            (dict(row, seq=73), "rows_duplicate_run_id"),
            (dict(row, seq=73, run_id="new-id", bundle="./" + row["bundle"]), "rows_duplicate_bundle"),
        ):
            path.write_text(original + json.dumps(replay) + "\n")
            self.code(code, lambda: n1.read_rows(c.paths))
        path.write_text(original)

        bundle = path.parent / row["bundle"]
        bundle.mkdir(parents=True)
        alias = path.parent / "alias"
        alias.symlink_to(bundle, target_is_directory=True)
        path.write_text(original + json.dumps(dict(row, seq=73, run_id="new-id", bundle="alias")) + "\n")
        self.code("rows_duplicate_bundle", lambda: n1.read_rows(c.paths))

    def test_excluded_span_bad_majority_and_native_tie(self):
        # P06/P19/P21. Voter changes are also made to the synthetic bundle witness.
        c = Collection(self.root / "voters", 31, 5.0, spans=("S1", "S2"))
        pair = ("qwen3-1p7b", "P2048")
        bad = "3" * 64
        key = "/".join(pair)
        s1 = [r for r in c.runs.values()
              if (r["span_id"], r["arm"], r["model"], r["workload"]) == ("S1", "native", *pair)]
        good = s1[0]["output_token_ids_sha256"]
        s2 = c.paths[1]
        lines = s2.read_text().splitlines()
        lines[0] = json.dumps(dict(json.loads(lines[0]), span_exclusion="identity_mismatch"))
        s2.write_text("\n".join(lines) + "\n")

        def retag(row, block=None):
            bundle = c.root / row["span_id"] / row["bundle"]
            evidence = c.bundles[bundle].timing["decode_end"]
            evidence["token_ids_sha256"] = bad
            return dict(row, output_token_ids_sha256=bad, **(block or {}))

        c.rewrite(lambda r: retag(r) if r["span_id"] == "S2" and r["arm"] == "native" else r)
        result = c.analyse()
        self.assertEqual(result["counts"]["kept"], 72)
        self.assertEqual(result["token_references"][key]["sha256"], good)
        bad_ids = {r["run_id"] for r in s1[:4]}
        c.rewrite(lambda r: retag(r, {"part1_exclusions": ["cooldown_cap_hit"]})
                  if r["run_id"] in bad_ids and r["seq"] != s1[0]["seq"] else
                  retag(r, {"output_tokens": 511}) if r["run_id"] == s1[0]["run_id"] else r)
        result = c.analyse()
        self.assertEqual(result["token_references"][key]["votes"], {good: 2})
        self.assertEqual(result["counts"]["exclusions"]["part1.cooldown_cap_hit"], 3)
        c.rewrite(lambda r: retag(r) if r["run_id"] == s1[4]["run_id"] else r)
        result = c.analyse()
        self.assertEqual(result["token_references"][key]["status"], "tie")
        self.assertEqual(result["token_references"][key]["votes"], {good: 1, bad: 1})
        # Fourteen otherwise eligible rows hit the tie, plus the wrong-count row.
        self.assertEqual(result["counts"]["exclusions"]["n1.token_mismatch"], 15)
        self.assertEqual(result["counts"]["kept"], 54)

    def test_stamp_bundle_binding_and_admission_precedence(self):
        # P26/P30, plus the cold review's 50 ms replay.
        c = Collection(self.root / "stamps", 31, 5.0, spans=("S1",))
        row = next(r for r in c.runs.values() if r["arm"] == "sync1000" and r["workload"] == "P2048")
        base = c.paths[0].parent
        bundle = c.loader(base / row["bundle"])

        def admit(candidate, loaded=bundle):
            run = n1.Run(candidate, "S1", row["model"], row["workload"], row["arm"], row["phase_cmd"], base)
            n1.structural_admission(run, lambda _: loaded)
            return run.reasons

        def stamp(name, value):
            return dict(row, stamps=dict(row["stamps"]) | {name: value})

        def order(**values):
            return dict(row, ordering=row["ordering"] | values)

        self.assertEqual(admit(row), [])
        for name in ("prefill_end_s", "decode_start_s", "fence_call_s", "quiet_start_s"):
            self.assertEqual(admit(stamp(name, row["stamps"][name] + (0.05 if name == "prefill_end_s" else -0.05))), ["n1.stamp_bundle_mismatch"])
        self.assertEqual(admit(dict(row, status="over_cap", part1_exclusions=["clock"])), ["status.over_cap"])
        self.assertEqual(admit(dict(stamp("fence_call_s", None), part1_exclusions=["clock"])), ["part1.clock"])
        self.assertEqual(admit(stamp("fence_call_s", None)), ["n1.sync_stamp_missing"])
        self.assertEqual(admit(stamp("decode_start_s", row["stamps"]["prefill_start_s"])), ["n1.stamp_order"])
        self.assertEqual(admit(dict(row, ordering=None)), ["n1.ordering_unverified"])
        self.assertEqual(admit(order(decode_submissions_before_fence=1, fence_call_mono_ns=10**18)),
                         ["n1.submission_before_fence"])
        self.assertEqual(admit(order(fence_call_mono_ns=10**18)), ["n1.ordering_violated"])
        self.assertEqual(admit(dict(row, output_tokens=511)), ["n1.token_mismatch"])
        self.assertEqual(admit(row, replace(bundle, decode_windows=[])), ["n1.stamp_bundle_mismatch"])
        self.assertEqual(admit(row, replace(bundle, run_id="different")), ["n1.run_identity_mismatch"])
        self.assertEqual(admit(dict(row, quiet_cpu_ok=False)), ["n1.quiet_cpu"])
        for delta in (-20_000_001, -20_000_000, 20_000_000, 20_000_001):
            endpoint = row["ordering"]["fence_return_mono_ns"] + 10**9 + delta
            # Update only the monotonic witness. The registered equality gate
            # distinguishes a coherent stamp from a boundary-passing mismatch.
            timing = deepcopy(bundle.timing)
            timing["decode_submit"]["monotonic_after_s"] = endpoint / 1e9
            expected = "n1.gap_realized_off" if abs(delta) > 20_000_000 else "n1.clock_delta_mismatch"
            self.assertEqual(admit(order(decode_submit_mono_ns=endpoint), replace(bundle, timing=timing)),
                             [expected])
            if abs(delta) == 20_000_000:
                candidate = order(decode_submit_mono_ns=endpoint)
                submit = row["stamps"]["prefill_end_s"] + 1 + delta / 1e9
                candidate["stamps"] = dict(row["stamps"], decode_start_s=submit)
                timing["decode_submit"]["epoch_s"] = submit
                decode = Window(submit, bundle.decode_windows[0].end_s)
                loaded = replace(bundle, timing=timing, decode_windows=[decode])
                self.assertEqual(admit(candidate, loaded), [])
        run = n1.Run(row, "S1", row["model"], row["workload"], "sync1000", row["phase_cmd"], base)

        def unreadable(_):
            raise n1.N1Refusal("part1.anchor_not_bounded")

        n1.structural_admission(run, unreadable)
        self.assertEqual(run.reasons, ["part1.anchor_not_bounded"])

    def test_collection_discloses_one_short_v1_and_keeps_base_row(self):
        # P22/P32: unlike the earlier toy replay, one row has only two whole records.
        c = Collection(self.root / "v1-collection", 31, 5.0)
        for row in c.runs.values():
            if row["arm"] != "native" or row["phase_cmd"] != 0.75:
                continue
            path = c.root / row["span_id"] / row["bundle"]
            bundle = c.bundles[path]
            start = row["stamps"]["prefill_start_s"]
            quiet = start - SHORT_QUIET_PROBE_S
            if sum(n1._whole_inside(point, quiet, start) for point in bundle.records) == 2:
                break
        else:
            self.fail("fixture has no short projected-grid run")
        bundle.timing["prefill_start"]["quiet_start_s"] = quiet
        c.rewrite(lambda r: dict(r, stamps=r["stamps"] | {"quiet_start_s": quiet})
                  if r["run_id"] == row["run_id"] else r)
        result = c.analyse()
        self.assertEqual(result["counts"]["kept"], 288)
        cell = next(cell for cell in result["E1"]
                    if (cell["model"], cell["source_workload"]) == (row["model"], row["workload"]))
        self.assertEqual(cell["counts"]["native_v1_unavailable"], 1)
        self.assertEqual(cell["counts"]["native_complete"], 23)
        self.assertTrue(all(cell["word"] == n1.WITHIN for cell in result["E1"]))

    def test_missing_dwell_and_interior_support(self):
        # P08/P09. Dwell loss is explicit descriptive missingness only.
        c = Collection(self.root / "geometry", 31, 5.0, spans=("S1",))
        rows = [r for r in c.runs.values() if r["arm"] == "native" and r["workload"] == "P2048"
                and r["model"] == "qwen3-8b"]
        dwell, hole, near, short = rows[:4]
        for row, mode in ((dwell, "dwell"), (hole, "hole"), (near, "near"), (short, "short")):
            path = c.root / row["span_id"] / row["bundle"]
            bundle = c.bundles[path]
            stamps = row["stamps"]
            start = n1._containing(bundle.records, stamps["prefill_start_s"])
            if mode == "dwell":
                end = n1._containing(bundle.records, stamps["decode_end_s"])
                records = bundle.records[:end + 1]
                self.assertGreater(records[-1].support_end_s, stamps["decode_end_s"] + bundle.m_s)
            elif mode == "short":
                records = [p for p in bundle.records if p.support_start_s > stamps["quiet_start_s"]]
            else:
                remove = start + (7 if mode == "hole" else 1)
                records = [p for i, p in enumerate(bundle.records) if i != remove]
            c.bundles[path] = replace(bundle, records=records)
        result = c.analyse()
        reasons = {entry["run_id"]: entry["codes"] for entry in result["run_admission"]}
        self.assertEqual(reasons[dwell["run_id"]], [])
        self.assertEqual(reasons[hole["run_id"]], ["n1.record_coverage"])
        self.assertEqual(reasons[near["run_id"]], ["n1.record_gap"])
        self.assertEqual(reasons[short["run_id"]], ["n1.record_coverage"])
        self.assertEqual(result["descriptives"]["qwen3-8b/P2048"]["E6_missing_by_arm"]["native"], 1)

    def test_extreme_finite_values_refuse_estimator(self):
        # P15
        c = Collection(self.root / "extreme", 31, 5.0)
        for index, (path, bundle) in enumerate(c.bundles.items()):
            if index % 2:
                c.bundles[path] = replace(bundle, records=[
                    replace(record, power_w=record.power_w * 1e154) for record in bundle.records
                ])
        out = c.analyse()
        json.dumps(out, allow_nan=False)
        self.assertTrue(all(cell["word"] == n1.NOT_ESTIMABLE for cell in out["E1"]))

    def test_flags_cover_unknown_battery_and_matched_sensitivity(self):
        # P23
        c = Collection(self.root / "flags", 31, 5.0)
        row = next(r for r in c.runs.values() if r["arm"] == "native")
        c.rewrite(lambda r: dict(r, battery_assist=True, quiet_cpu_ok=False, phase_fallback=True)
                  if r["run_id"] == row["run_id"] else dict(r, battery_assist=None))
        result = c.analyse()
        self.assertEqual(result["counts"]["phase_fallback"], 1)
        self.assertEqual(result["counts"]["exclusions"], {"n1.quiet_cpu": 1})
        index = next(i for i, (model, _, workload, _) in enumerate(n1.CELLS)
                     if (model, workload) == (row["model"], row["workload"]))
        lines = result["labelled_lines"]
        self.assertEqual(lines["with_load_correlated_exclusions_readmitted"][index]["counts"]["native_kept"], 24)
        self.assertIn("envelope_matched_both_arms", lines)
        c.rewrite(lambda r: dict(r, battery_assist=True, quiet_cpu_ok=True)
                  if r["run_id"] == row["run_id"] else r)
        result = c.analyse()
        self.assertEqual(result["counts"]["battery_assist_kept_by_arm"]["native"], {"yes": 1, "no": 0, "unknown": 95})
        self.assertEqual(result["labelled_lines"]["excluding_observed_battery_assist"][index]["counts"]["native_kept"], 23)

    def test_headline_and_limitations_do_not_claim_transport(self):
        # P18/P20/P24 and the surviving headline mutation's replacement.
        result = Collection(self.root / "texts", 31, 5.0).analyse()
        self.assertIn(n1.SENTENCE_TRANSFER, result["sentences"])
        self.assertEqual(" ".join(result["sentences"]).count(n1.SENTENCE_PART1_LIMIT), 1)
        result["E1"][1]["a0"] = {"computed": True, "flagged": False, "d_j": 0, "interval_j": [-3, 4]}
        self.assertIn(n1.SENTENCE_A0_UNFLAGGED.format(d="0.00", lo="-3.00", hi="4.00"),
                      n1.render_sentences(result)[2])
        result["E1"][1]["a0"] = {"computed": True, "flagged": True, "d_j": 3, "interval_j": [2, 4]}
        result["E2"]["violated_runs"] = 1
        sentences = n1.render_sentences(result)
        self.assertIn(n1.HEADLINE_E1["all_within"], sentences[0])
        self.assertIn(n1.SENTENCE_E2_VIOLATED.format(k=1), sentences[0])
        self.assertIn(n1.SENTENCE_A0_D42, sentences[1])
        self.assertIn(n1.SENTENCE_A0.format(d="3.00", lo="2.00", hi="4.00"), sentences[2])
        self.assertNotIn(n1.SENTENCE_TRANSFER, sentences)
        self.assertEqual(sentences.count(n1.SENTENCE_PART1_LIMIT), 1)
        pair = result["descriptives"]["qwen3-1p7b/P2048"]
        self.assertTrue(any(value is not None for value in pair["step_by_realized_quadrant_j"]))
        self.assertEqual(len(pair["beta_by_realized_quadrant_j"]), 4)
        headlines = set()
        for mode in (n1.WITHIN, n1.OUTSIDE, n1.INDETERMINATE, n1.NOT_ESTIMABLE):
            for cell in result["E1"]:
                cell["word"] = mode
            headlines.add(n1.render_headline(result))
        self.assertEqual(len(headlines), 4)

    def test_printed_e1_precision_preserves_decision_near_the_threshold(self):
        for word, interval, expected in (
            (n1.WITHIN, (-2.3051, 2.3051), "[-2.305, 2.305]"),
            (n1.OUTSIDE, (2.3101, 2.331), "[2.3101, 2.3310]"),
            (n1.INDETERMINATE, (-2.31, 2.31), "[-2.31, 2.31]"),
        ):
            with self.subTest(word=word):
                cell = {"model": "qwen3-1p7b", "phase": "prefill", "tau_j": 2.31,
                        "beta_j": statistics.mean(interval), "interval_j": interval, "word": word}
                self.assertIn(expected, n1._format_e1(cell))


class EstimandReviewTests(unittest.TestCase):
    PAIR = ("qwen3-1p7b", "P2048")

    def test_common_weights_shift_sign_and_envelope_minimum(self):
        # P05 and M02, M07, M09, M10. Both arms have differential retention.
        runs = []
        for arm, counts, powers in (("native", (12, 4), (0, 8)), ("sync1000", (4, 12), (1, 5))):
            key = "A" if arm == "native" else "T"
            for bin_, count, value in zip(n1.REALIZED_STRATA, counts, powers):
                for index in range(count):
                    run = n1.Run({}, "S1", self.PAIR[0], "D42", arm, 0)
                    run.values = {f"{key}.{v}": value for v in n1.VARIANTS}
                    run.values.update({f"r.{v}": bin_ for v in n1.VARIANTS})
                    run.values["envelope_matched"] = True
                    if arm == "native" and bin_ == "edge" and index < 2:
                        run.values["r.V3+"] = "center"
                    runs.append(run)
        result = n1.beta_for_pair(runs, (self.PAIR[0], "D42"))
        self.assertEqual(result["beta_j"], 1)
        self.assertAlmostEqual(result["variants_beta_j"]["V3+"], -1 / 3)
        self.assertEqual(n1.e1_cells(runs)[0]["beta_j"], -1)
        for run in runs[1:12]:
            run.values["envelope_matched"] = False
        self.assertFalse(n1.beta_for_pair(runs, (self.PAIR[0], "D42"))["estimable"])

    def test_paired_gapped_total_variance_and_step_curve(self):
        # P10/M15. A gapped T shared as a constant across native runs drops variance.
        runs = []
        for arm in ("native", "sync1000"):
            for index in range(4):
                run = n1.Run({"stamps": {"prefill_start_s": 0, "prefill_end_s": 1,
                                        "decode_start_s": 2, "decode_end_s": 3}},
                             "S1", *self.PAIR, arm, index / 4)
                run.values = {"q.base": index, "r.base": "edge" if index in (0, 3) else "center"}
                if arm == "native":
                    run.values.update({"Tot": 15, "A.base": 3, "O": 3, "f": 0.125 + index / 4,
                                       "edge_width_s": 0.2})
                else:
                    run.values.update({"D": 2, "T.base": 4 + index})
                runs.append(run)
        entry = n1.descriptives(runs)["/".join(self.PAIR)]
        line = entry["E6_decode_perturbation"]
        self.assertEqual(line["estimate_j"], -7.5)
        self.assertAlmostEqual(line["interval95_j"][0], -7.5 - 3.182446305 * math.sqrt(5 / 12), places=7)
        self.assertEqual(entry["beta_by_realized_quadrant_j"], [-1, -2, -3, -4])
        self.assertAlmostEqual(entry["step_by_realized_quadrant_j"][0], -0.125 * 0.875 * 0.2 * 3.5)
        runs[-1].values["D"] = None
        entry = n1.descriptives(runs)["/".join(self.PAIR)]
        self.assertEqual(entry["E6_missing_by_arm"]["sync1000"], 1)
        self.assertEqual(entry["E6_decode_perturbation"]["estimate_j"], -8)

    def test_totals_compare_by_phase_without_false_native_failure(self):
        # P13/P28 and cold H3. The gapped mean can exceed an exact enclosure.
        records = [TracePoint(i + 1, 1, i, i + 1) for i in range(5)]
        runs = []
        for phase, total, identity in ((0, 1, "n1"), (0.25, 3, "n2")):
            run = n1.Run({"run_id": identity, "stamps": {"prefill_start_s": 1, "decode_end_s": 2}},
                         "S1", *self.PAIR, "native", phase, records=records, m_s=0, s_s=0)
            run.values = {"Tot": total}
            runs.append(run)
        for phase, total in ((0, 3), (0.25, 7)):
            run = n1.Run({}, "S1", *self.PAIR, "sync1000", phase)
            run.values = {"D": 2, "T.base": total - 2}
            runs.append(run)
        spans = {"S1": {"bracket": {"status": "accepted", "b_s": 0}}}
        pair = n1.e2_enclosure(runs, spans)["pairs"]["/".join(self.PAIR)]
        self.assertEqual(pair["word"], n1.VIOLATED)
        first, second = pair["runs"]
        self.assertEqual((first["L"], first["U"], first["status"]), (1, 1, n1.ENCLOSED))
        self.assertEqual(first["gapped_mean_total_j"], 3)
        self.assertEqual(second["gapped_mean_total_j"], 7)
        self.assertAlmostEqual(pair["identified_share"], (1 + 1 / 3) / 2)
        runs[1].values["Tot"] = None
        pair = n1.e2_enclosure(runs, spans)["pairs"]["/".join(self.PAIR)]
        self.assertEqual((pair["word"], pair["unavailable_native"]), (n1.ENCLOSED, 1))

    def test_clusters_overlaps_and_missing_fits_are_descriptive(self):
        # P12. Hundreds of apparent successes cannot certify a rate.
        runs = [n1.Run({}, f"S{i}", *self.PAIR, "sync1000", 0)
                for i in range(1, 5) for _ in range(24)]
        spans = {span: {"counted": True, "bracket": {"status": "accepted", "b_s": 0.01}} for span in n1.COUNTED_SPANS}

        def fit(run, _bound):
            fixture = {
                "S1": [{"edge": "decode_rise", "detected": True, "interval_s": [-0.01, 0.01]}],
                "S2": [{"edge": "decode_rise", "detected": True, "interval_s": [0, 0.02]}],
                "S3": [{"edge": "decode_rise", "detected": True, "interval_s": [0.02, 0.03]}],
                "S4": [],
            }
            return fixture[run.span_id]

        result = n1.e3_transfer(runs, spans, fit)
        self.assertEqual(result["word"], n1.DESCRIPTIVE)
        self.assertTrue({"within": 24, "outside": 24, "undetected": 120,
                         "unresolved": 144, "attempted": 192}.items() <= result.items())
        self.assertEqual(result["by_span_model_workload_edge"]["S2/qwen3-1p7b/P2048/decode_rise"]["overlap"], 24)
        self.assertNotIn("clopper_pearson_one_sided_95", result)
        self.assertEqual(n1.e3_transfer([], spans, fit)["word"], n1.NOT_ESTIMABLE)

    def test_short_projected_grid_and_common_complete_case_minimum(self):
        # P07/P22/P27/P32. The deliberately short wait leaves two records.
        width = 0.13
        t_s = (math.ceil(SHORT_QUIET_PROBE_S / width - 0.75) + 0.75) * width
        t_e = t_s + 0.1
        supports = [(i * width, (i + 1) * width) for i in range(-6, 35)]
        records = [TracePoint(b, 3 + (i % 5), a, b) for i, (a, b) in enumerate(supports)]
        self.assertAlmostEqual(t_s, 0.4875)
        self.assertEqual(sum(0.00001 <= a and b <= t_s for a, b in supports), 2)
        stamps = {"quiet_start_s": 0.00001, "prefill_start_s": t_s, "prefill_end_s": t_e,
                  "decode_start_s": t_e + 0.001, "decode_end_s": 2.0}
        run = n1.Run({"stamps": stamps}, "S1", *self.PAIR, "native", 0.75,
                     records=records, m_s=0.002, s_s=0)
        n1.compute_run_values(run)
        self.assertIn("A.base", run.values)
        self.assertNotIn("A.V1", run.values)
        self.assertEqual(
            n1.beta_for_pair([run] * 16, self.PAIR)["counts"]["native_v1_unavailable"], 16
        )
        # At exactly three whole records the varying-level median is used.
        quiet = n1.QuietSide(0, t_s)
        straddler = n1._containing(records, t_s)
        self.assertEqual(n1._level(records, straddler, "before", quiet, "late"), 5)

    def test_registered_wait_leaves_three_whole_records_on_the_projected_grid(self):
        # Project once from observed widths, then vary actual support widths.
        rng = random.Random(48)
        for trial in range(128):
            anchor = 1.0
            quiet = anchor + (trial / 128) * 0.122
            period = statistics.median(rng.uniform(0.122, 0.138) for _ in range(8))
            bounds = [anchor]
            for _ in range(8):
                bounds.append(bounds[-1] + rng.uniform(0.122, 0.138))
            for phase in n1.PHASES:
                origin = anchor + phase * period
                cycles = math.ceil((quiet + REGISTERED_QUIET_S - origin) / period)
                start = origin + cycles * period
                whole = sum(quiet <= a and b <= start for a, b in zip(bounds, bounds[1:]))
                self.assertGreaterEqual(whole, 3, (trial, phase))

    def test_endpoint_matching_and_negative_rule_are_literal(self):
        # P25/P29. Point bin may differ from the two endpoints.
        records = [TracePoint(i + 1, 6, i, i + 1) for i in range(-8, 9)]
        run = n1.Run({"stamps": {"quiet_start_s": -7, "prefill_start_s": -3.9, "prefill_end_s": 0.5,
                                 "decode_start_s": 0.51, "decode_end_s": 3.9}},
                     "S1", *self.PAIR, "native", 0, records=records, m_s=0.4, s_s=0)
        n1.compute_run_values(run)
        self.assertEqual([run.values[f"r.{v}"] for v in ("V3-", "base", "V3+")],
                         ["edge", "center", "edge"])
        self.assertTrue(run.values["envelope_matched"])
        q_records = [TracePoint(1, 50, 0, 1), TracePoint(2, 1, 1, 2), TracePoint(3, 20, 2, 3)]
        energy = n1.q_window_energy(q_records, 1.5, 1.6, before=n1.QuietSide(0, 1.5),
                                    after=n1.QuietSide(1.6, 3))
        self.assertAlmostEqual(energy, 1 - 50 * 0.5 - 20 * 0.4)

    def test_one_record_tail_is_unidentified(self):
        # Cold H1. Identical observed supports and energy, different physical splits.
        points = [TracePoint((i + 1) / 8, 38 if i == 0 else 6, i / 8, (i + 1) / 8)
                  for i in range(-5, 6)]
        for variant in ("adjacent", "late"):
            self.assertAlmostEqual(n1.q_window_energy(
                points, 0, 0.0625, before=n1.QuietSide(-0.5, 0), after=n1.QuietSide(0.0625, 0.75),
                variant=variant), 4.375)
        self.assertAlmostEqual((70 - 38) * 0.0625, 2)


class CommitmentReviewTests(unittest.TestCase):
    """Trusted bytes, exact dates and production entry-point refusals."""

    setUp = DecisionScenarioTests.setUp
    code = AdversarialReviewTests.code

    def attempt(self, identity, check, *, armed=None, completed=72, rows=True):
        return {
            "id": identity, "armed_at": check - 10 if armed is None else armed,
            "receipt_at": check - 1, "checked_at": check,
            "close_status": "clean" if completed == 72 else "not_clean",
            "completed": completed, "span_exclusion": None,
            "rows": {"path": f"{identity}/n1_rows.jsonl", "sha256": "0" * 64} if rows else None,
        }

    def test_first_s4_check_controls_retry_and_late_runs(self):
        cutoff = n1.COLLECTION_DEADLINE
        commit = "0" * 40
        close = {"schema": "n1-edge-v1/close/1", "freeze_commit": commit, "closed_at": cutoff - 5,
                 "slots": {
                     "S1": [self.attempt("first", cutoff - 50, completed=35),
                            self.attempt("retry", cutoff - 10)],
                     "S2": [self.attempt("competing-first", cutoff - 50, completed=35),
                            self.attempt("competing-retry", cutoff - 6)],
                     "S3": [self.attempt("late", cutoff - 4)],
                     "S4": [self.attempt("close", cutoff - 5, completed=35, rows=False),
                            self.attempt("s4-retry", cutoff + 20)],
                 }}
        selected, decisions = n1._close_selection(close, commit, cutoff - 100, cutoff + 30)
        self.assertEqual({span: a["id"] for span, a in selected.items()},
                         {"S1": "retry", "S2": "competing-first"})
        self.assertEqual(decisions, {"first": "superseded", "retry": "selected",
                                     "competing-first": "selected", "competing-retry": "competing_attempt",
                                     "late": "unchecked_or_late", "close": "rows_missing",
                                     "s4-retry": "competing_attempt"})
        close["slots"]["S1"][1]["checked_at"] = cutoff
        close["slots"]["S3"][0]["checked_at"] = cutoff - 5
        selected, _ = n1._close_selection(close, commit, cutoff - 100, cutoff + 30)
        self.assertEqual(selected["S1"]["id"], "first")
        self.assertIn("S3", selected)
        close["closed_at"] = cutoff
        self.code("close_manifest_invalid", lambda: n1._close_selection(close, commit, cutoff - 100, cutoff + 30))
        close["slots"]["S4"] = []
        self.assertIn("S3", n1._close_selection(close, commit, cutoff - 100, cutoff + 30)[0])

    def test_row_validate_path_exact_integers_and_cli_refusals(self):
        # P11/P14/P17/P31. Invalid data must refuse before any loader.
        c = Collection(self.root / "cli", 31, 5.0, spans=("S0",))
        path = c.paths[0]
        original = path.read_text()
        rows = [json.loads(line) for line in original.splitlines()]
        row = rows[1]
        row["seq"] = float(row["seq"])
        path.write_text("".join(json.dumps(item) + "\n" for item in rows))
        self.assertIs(type(n1.read_rows([path]).runs[0][0]["seq"]), int)
        path.write_text(path.read_text().replace('"seq": 1.0', '"seq": 1.00000000000000001'))
        self.code("rows_schema_invalid", lambda: n1.read_rows([path]))
        outside = self.root / "outside"
        outside.mkdir()
        link = path.parent / "escape"
        link.symlink_to(outside, target_is_directory=True)
        for edits in (
            {"bundle": str(outside)}, {"bundle": "../escape"}, {"bundle": "escape"},
            {"bundle": ""}, {"extra": False}, {"arm": "bad"}, {"phase_cmd": True},
            {"part1_exclusions": ["duplicate", "duplicate"]}, {"gap_ms_cmd": 17},
            {"status": "failed"}, {"stamps": row["stamps"] | {"prefill_start_s": 10**400}},
            {"stamps": row["stamps"] | {"prefill_start_s": float("inf")}},
        ):
            with self.subTest(edits=edits.keys()):
                path.write_text("".join(json.dumps(item) + "\n" for item in [rows[0], row | edits, *rows[2:]]))
                with redirect_stdout(io.StringIO()) as out, patch.object(n1, "analyse", side_effect=AssertionError):
                    self.assertEqual(n1.main(["--smoke", str(path)]), 1)
                self.assertEqual(out.getvalue(), "rows_schema_invalid\n")
        path.write_text(original)
        with redirect_stdout(io.StringIO()) as out, patch.object(n1, "analyse", side_effect=AssertionError):
            self.assertEqual(n1.main(["--smoke", str(path)]), 1)
        self.assertEqual(out.getvalue(), "smoke_only\n")
        self.assertFalse((path.parent / "n1-analysis-record.json").exists())
        checks = self.root / "checks.json"
        checks.write_text(json.dumps(dict.fromkeys(n1.SMOKE_CHECKS, True)))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(n1.main(["--smoke", str(path), "--smoke-checks", str(checks)]), 0)
        self.assertEqual(out.getvalue(), "")
        checks.write_text(json.dumps(dict.fromkeys(n1.SMOKE_CHECKS, False)))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(n1.main(["--smoke", str(path), "--smoke-checks", str(checks)]), 1)
        self.assertEqual(out.getvalue(), "smoke_no_go\n")

    def test_smoke_projection_enforces_circular_spread_and_operational_checks(self):
        c = Collection(self.root / "op-smoke", 31, 5.0, spans=("S0",))
        timing = []
        for row in c.runs.values():
            timing.append((row, {"phase_wait_pass": True, "slot_wall_s": 200}, {
                "realized_start_support": {"fraction": row["phase_cmd"]},
                "phase_reference": {"method": "projected_sampler_map"},
                "cooldown": "first_run_exempt" if row["seq"] == 1 else "recovered",
            }, {"uncertainty_evidence": {"clock_anchor": {"status": "bounded"}}}))
        checks = {"phase_wait_pass": True, "soak_pass": True}
        steps = {f"{action}-{feed}": 0 for action in ("start", "stop") for feed in ("agents", "volumes", "meter")}
        steps.update(soak=0, restore=0)
        receipt = {"meter": {"present": True, "proven_stopped": True,
                             "polls": 1, "bad_polls": 0, "usb_errors": 0},
                   "span_result": {"fault": False}, "rc": 0}
        def project():
            return n1._smoke_predicates(timing, receipt, steps, checks, 530, 25_000_000_000)

        self.assertEqual(project(), dict.fromkeys(n1.SMOKE_CHECKS, True))
        row, _, entry, _ = timing[0]
        peer = next(other for other, *_ in timing if
                    (other["arm"], other["model"], other["workload"]) ==
                    (row["arm"], row["model"], row["workload"]) and other is not row)
        entry["realized_start_support"]["fraction"] = (peer["phase_cmd"] + 0.8) % 1
        self.assertFalse(project()["realized_start_spread"])
        receipt["meter"]["usb_errors"] = 1
        self.assertFalse(project()["feed_health"])

    def _pin(self, relative, payload):
        raw = json.dumps(payload).encode()
        (self.root / relative).write_bytes(raw)
        return {"path": relative, "sha256": hashlib.sha256(raw).hexdigest()}

    def _freeze(self):
        pin = "b" * 40
        config = json.loads((REPO / "configs/examples/mock_local.json").read_text())
        freeze = {
            "schema": "n1-edge-v1/freeze/1", "analysis_commit": "a" * 40, "n1_pin": pin,
            "part1_os_build": "25A100", "configs": {}, "kits": {},
        }
        for span in ("S0", *n1.COUNTED_SPANS):
            design = n1.registered_roster(span)
            kit = {
                "span": int(span[1:]), "master_seed": n1.MASTER_SEED, "frozen": {"commit": pin},
                "legs": [
                    {"leg_id": f"L{seq:03d}", "campaign_id": n1._campaign_id(span),
                     **dict(zip(("model", "workload", "arm", "phase_cmd"), item, strict=True))}
                    for seq, item in enumerate(design, 1)
                ],
            }
            freeze["kits"][span] = self._pin(f"kit-{span}.json", kit)
        for model in n1.MODELS:
            for workload in n1.WORKLOADS:
                freeze["configs"][f"{model}/{workload}"] = self._pin(f"{model}-{workload}.json", config)
        return freeze

    def test_production_analysis_refuses_an_in_file_freeze_addendum(self):
        def git(*args, **kwargs):
            return PublicationTests.git(self, *args, **kwargs)

        init_git_fixture(self.root, "-q")
        path = self.root / n1.REGISTRATION_PATH
        path.parent.mkdir(parents=True)
        path.write_bytes(REGISTRATION.read_bytes())
        git("add", n1.REGISTRATION_PATH)
        git("commit", "-q", "-m", "Synthetic registration", when="2026-12-04T05:00:00-08:00")
        analysis_commit = git("rev-parse", "HEAD").decode().strip()

        freeze = self._freeze()
        freeze.update(analysis_commit=analysis_commit, n1_pin=analysis_commit)
        for span, pin in freeze["kits"].items():
            kit = json.loads((self.root / pin["path"]).read_text())
            kit["frozen"]["commit"] = analysis_commit
            freeze["kits"][span] = self._pin(pin["path"], kit)
        (self.root / n1.FREEZE_PATH).write_text(json.dumps(freeze))
        path.write_bytes(path.read_bytes() + b"\n## Synthetic in-file freeze addendum\n")
        git("add", n1.REGISTRATION_PATH, n1.FREEZE_PATH)
        git("commit", "-q", "-m", "Synthetic freeze and addendum", when="2026-12-05T05:00:00-08:00")
        freeze_commit = git("rev-parse", "HEAD").decode().strip()
        close = {"schema": "n1-edge-v1/close/1", "freeze_commit": freeze_commit,
                 "closed_at": n1.COLLECTION_DEADLINE,
                 "slots": {span: [] for span in n1.COUNTED_SPANS}}
        (self.root / n1.CLOSE_PATH).write_text(json.dumps(close))
        git("add", n1.CLOSE_PATH)
        git("commit", "-q", "-m", "Synthetic close", when="2026-12-11T05:00:00-08:00")
        close_commit = git("rev-parse", "HEAD").decode().strip()

        with (patch.object(n1, "REPO_ROOT", self.root), redirect_stdout(io.StringIO()) as stdout,
              patch.object(n1, "load_bundle_records", side_effect=AssertionError("bundle read"))):
            self.assertEqual(n1.main(["--collection", str(self.root), "--freeze", freeze_commit,
                                      "--close", close_commit]), 1)
        result = json.loads((self.root / "n1-analysis-record.json").read_text())
        self.assertEqual(result["refusal"], {"code": "freeze_code_mismatch", "detail": n1.REGISTRATION_PATH})
        self.assertEqual(result["sentences"], [n1.SENTENCE_RECORD_REFUSAL.format(code="freeze_code_mismatch")])
        self.assertEqual(stdout.getvalue(), "N1 analysis record ready for publication.\n")

    def test_committed_cli_fails_closed_on_pin_config_kit_roster_and_bytes(self):
        freeze = self._freeze()
        collection = Collection(self.root, 31, 5.0, spans=("S1",))
        path = collection.paths[0]
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[0]["kit_sha256"] = freeze["kits"]["S1"]["sha256"]
        for row in rows[1:]:
            row["run_id"] = f"n1-edge-s1-l{row['seq']:03d}"
        cutoff = n1.COLLECTION_DEADLINE
        freeze_id, close_id = "c" * 40, "d" * 40
        first = self.attempt("S1", cutoff - 50)
        close = {"schema": "n1-edge-v1/close/1", "freeze_commit": freeze_id, "closed_at": cutoff,
                 "slots": {"S1": [first], "S2": [], "S3": [], "S4": []}}
        target = self.root / "n1-analysis-record.json"
        called = []

        def load(bundle, config, pin):
            loaded = collection.loader(bundle)
            called.append((config["run_id"], pin))
            return replace(loaded, run_id=config["run_id"])

        def committed(_sha, name):
            if name == n1.REGISTRATION_PATH:
                return REGISTRATION.read_bytes()
            return json.dumps(freeze if name == n1.FREEZE_PATH else close).encode()

        def run():
            with (patch.object(n1, "_commit_timestamp", side_effect=lambda sha: cutoff if sha == close_id else cutoff - 200),
                  patch.object(n1, "_git", return_value=b""), patch.object(n1, "_committed", side_effect=committed),
                  patch.object(n1, "load_bundle_records", side_effect=load), redirect_stdout(io.StringIO()) as stdout):
                status = n1.main(["--collection", str(self.root), "--freeze", freeze_id, "--close", close_id])
            self.assertEqual(stdout.getvalue(), "N1 analysis record ready for publication.\n")
            return status, json.loads(target.read_text())

        def write(rows_to_write, *, rebind=True):
            path.write_text("".join(json.dumps(row) + "\n" for row in rows_to_write))
            if rebind:
                first["rows"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()

        write(rows)
        baseline = run()
        self.assertEqual(baseline[0], 0, baseline)
        self.assertEqual(baseline[1]["counts"]["kept"], 72)
        self.assertEqual(len(called), 72)
        self.assertTrue(all(pin == freeze["n1_pin"] for _, pin in called))
        self.assertEqual(baseline[1]["inputs"]["commitments"]["selection"],
                         {"S1": "S1", "S2": None, "S3": None, "S4": None})
        self.assertEqual(baseline[1]["inputs"]["commitments"]["n1_pin"], freeze["n1_pin"])
        self.assertEqual(baseline[1]["inputs"]["commitments"]["kit_sha256_by_span"],
                         {span: kit["sha256"] for span, kit in freeze["kits"].items()})
        first_output = target.read_bytes()
        with redirect_stdout(io.StringIO()), patch("sys.stderr", new=io.StringIO()):
            self.assertEqual(n1.main(["--collection", str(self.root), "--freeze", freeze_id, "--close", close_id]), 2)
        self.assertEqual(target.read_bytes(), first_output)
        target.unlink()
        called.clear()
        for key, replacement, expected in (
            ("n1_pin", "1" * 40, "freeze_span_identity_mismatch"),
            ("kit_sha256", "1" * 64, "freeze_span_identity_mismatch"),
            ("master_seed", "wrong", "close_rows_mismatch"),
        ):
            write([dict(rows[0]) | {key: replacement}, *rows[1:]])
            status, result = run()
            self.assertEqual((status, result["refusal"]["code"]), (1, expected))
            target.unlink()
        write(rows)
        write([rows[0], rows[1] | {"output_tokens": 511}, *rows[2:]], rebind=False)
        self.assertEqual(run()[1]["refusal"]["code"], "close_rows_digest_mismatch")
        target.unlink()
        write(rows)
        cfg = self.root / freeze["configs"]["qwen3-1p7b/P2048"]["path"]
        cfg.write_bytes(cfg.read_bytes() + b" ")
        self.assertEqual(run()[1]["refusal"]["code"], "freeze_identity_invalid")
        self.assertEqual(called, [])

    def test_bundle_wrong_run_config_or_pin_refuses_before_anchor(self):
        bundle = self.root / "bundle"
        bundle.mkdir()
        config = {"run_id": "synthetic", "test": True}
        raw = n1._config_bytes(config)
        (bundle / "config.json").write_bytes(raw)
        meta = {"run_id": config["run_id"], "config_sha256": hashlib.sha256(raw).hexdigest(),
                "git_commit": "b" * 40}
        path = bundle / "metadata.json"
        path.write_text(json.dumps(meta))
        with patch.object(n1, "_derive_anchor_context", side_effect=AssertionError("read anchor")):
            self.code("n1.run_identity_mismatch",
                      lambda: n1.load_bundle_records(bundle, config | {"test": False}, "b" * 40))
            self.code("n1.run_identity_mismatch", lambda: n1.load_bundle_records(bundle, config, "a" * 40))
            path.write_text(json.dumps(meta | {"config_sha256": "0" * 64}))
            self.code("n1.run_identity_mismatch", lambda: n1.load_bundle_records(bundle, config, "b" * 40))


class PublicationTests(unittest.TestCase):
    """RL-243 selects from Git trees and structural receipts only."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        repo_patch = patch.object(n1, "REPO_ROOT", self.root)
        repo_patch.start()
        self.addCleanup(repo_patch.stop)
        init_git_fixture(self.root, "-q", "--initial-branch=main")
        self.git("commit", "-q", "--allow-empty", "-m", "Before registration", when="2026-12-03T09:00:00-08:00")
        self.before_registration = self.sha()
        self.git("checkout", "-q", "-b", "registration")
        self.commit_file(n1.REGISTRATION_PATH, "Synthetic registration", "2026-12-03T12:00:00-08:00")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "registration", "-m", "Register N1", when="2026-12-04T05:00:00-08:00",
                 author_when="2026-12-03T12:00:00-08:00")
        self.registration = self.sha()
        self.registered_at = self.epoch("2026-12-04T05:00:05-08:00")
        self.printed_at = self.epoch("2026-12-16T00:00:00-08:00")
        self.receipt = self.root / "receipt.json"
        self.write_receipt(False)

    def git(self, *args, when=None, author_when=None):
        env = os.environ.copy()
        if when is not None:
            env.update(GIT_AUTHOR_DATE=author_when or when, GIT_COMMITTER_DATE=when)
        return subprocess.check_output(
            ["git", "-C", str(self.root), "-c", "user.name=N1 Test", "-c", "user.email=n1@example.invalid", *args],
            env=env,
        )

    def sha(self):
        return self.git("rev-parse", "HEAD").decode().strip()

    def commit_file(self, path, content, when):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        self.git("add", path)
        self.git("commit", "-q", "-m", f"Add {path}", when=when)
        return self.sha()

    @staticmethod
    def epoch(when):
        return int(datetime.fromisoformat(when).timestamp())

    def write_receipt(self, closed, analysed=None, **fields):
        self.receipt.write_text(json.dumps({
            "schema": "n1-edge-v1/publication-receipt/2",
            "counted_span_closed": closed,
            "counted_run_collected": closed,
            "analysis_output_at": None if analysed is None else self.epoch(analysed),
            "close_commit": None,
            "record_commit": None,
        } | fields))

    def commit_close(self, completed=1, **fields):
        deadline = n1.COLLECTION_DEADLINE
        attempt = {"id": "test-s1", "armed_at": deadline - 100, "receipt_at": deadline - 20,
                   "checked_at": deadline - 10, "close_status": "not_clean", "completed": completed,
                   "span_exclusion": None, "rows": None}
        close = {"schema": "n1-edge-v1/close/1", "closed_at": deadline, "freeze_commit": self.registration,
                 "slots": {span: [attempt] if span == "S1" else [] for span in n1.COUNTED_SPANS}}
        return self.commit_file(n1.CLOSE_PATH, json.dumps(close | fields), "2026-12-11T05:00:00-08:00")

    def select(self, *, printed=None, cutoff=None, **kwargs):
        defaults = {"cutoff_main": cutoff or self.registration, "print_main": printed or self.registration,
                    "magistrate_receipt": self.receipt, "registered_at": self.registered_at,
                    "printed_at": self.printed_at}
        return n1.publication_disposition(**(defaults | kwargs))

    def test_a_registration_absent(self):
        result = self.select(printed=self.before_registration, cutoff=self.before_registration,
                             magistrate_receipt=None, registered_at=None)
        self.assertEqual(result["form"], "a")
        self.assertEqual(result["sentence"],
                         "A phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on "
                         "the same laptop and stack) was designed but not run for this print.")
        self.assertNotIn(n1.SENTENCE_PREREGISTERED, result["label"])

    def test_b_registered_without_counted_close(self):
        result = self.select(cutoff=self.before_registration)
        self.assertEqual(result["form"], "b")
        self.assertEqual(result["sentence"],
                         "A phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on "
                         "the same laptop and stack) was registered on 4 December 2026 and had not been run when "
                         "this paper was printed.")
        self.assertIn(n1.SENTENCE_PREREGISTERED, result["label"])

    def test_c_closed_without_analysis_output(self):
        self.write_receipt(True)
        result = self.select()
        self.assertEqual(result["form"], "c")
        self.assertEqual(result["sentence"],
                         "A phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on "
                         "the same laptop and stack) was registered on 4 December 2026 and its runs were collected. "
                         "Their energy had not been analysed when this paper was printed, and this paper reports no "
                         "number from it. That it is absent was decided by date, by a rule fixed before any N1 run.")
        self.write_receipt(False)
        commit = self.commit_close()
        self.assertEqual(self.select(printed=commit), result)
        self.assertEqual(self.select(printed=commit, close_commit=commit), result)
        self.write_receipt(False, close_commit=commit)
        self.assertEqual(self.select(), result)

    def test_d_analysis_output_absent_at_cutoff(self):
        self.write_receipt(True, "2026-12-11T18:00:00-08:00")
        result = self.select()
        self.assertEqual(result["form"], "d")
        self.assertEqual(result["sentence"],
                         "A phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on "
                         "the same laptop and stack) was registered on 4 December 2026, run, and analysed on "
                         "11 December 2026, but its public record was not on the project's main branch at this "
                         "paper's cutoff of 14 December 2026, so this paper reports no result from it. "
                         "That it is absent was decided by date, by a rule fixed before any N1 run.")
        late = self.commit_file(n1.PUBLICATION_RECORD_PATH, "synthetic output", "2026-12-15T08:00:00-08:00")
        with patch.object(n1, "_committed", side_effect=AssertionError("late record read")):
            self.assertEqual(self.select(printed=late), result)
            self.assertEqual(self.select(record_commit=late), result)
            self.write_receipt(True, "2026-12-11T18:00:00-08:00", record_commit=late)
            self.assertEqual(self.select(), result)

    def test_cutoff_tree_includes_structured_refusal_without_reading_it(self):
        cutoff = self.commit_file(n1.PUBLICATION_RECORD_PATH, '{"refusal":{"code":"synthetic"}}',
                                  "2026-12-14T23:59:59-08:00")
        with patch.object(n1, "_committed", side_effect=AssertionError("record read")), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(n1.main(["--publication", "--cutoff-main", cutoff, "--print-main", cutoff,
                                      "--table-s5-differs"]), 0)
        self.assertEqual(json.loads(out.getvalue()), {
            "form": "included", "sentence": None, "label": " ".join(
                [n1.SENTENCE_LABEL, n1.SENTENCE_PREREGISTERED, n1.SENTENCE_TABLE_S5_MISMATCH]
            ),
        })

    def test_post_cutoff_commit_and_non_main_print_history_refuse(self):
        late = self.commit_file(n1.PUBLICATION_RECORD_PATH, "synthetic", "2026-12-15T00:00:00-08:00")
        with self.assertRaisesRegex(n1.N1Refusal, "later than the cutoff"):
            self.select(cutoff=late, printed=late)
        with self.assertRaisesRegex(n1.N1Refusal, "merge-base"):
            self.select(printed=self.before_registration)

    def test_empty_or_missing_committed_record(self):
        empty = self.commit_file(n1.PUBLICATION_RECORD_PATH, "", "2026-12-14T23:59:59-08:00")
        self.assertEqual(self.select(cutoff=empty, printed=empty)["form"], "b")
        self.write_receipt(True, "2026-12-11T18:00:00-08:00", record_commit=empty)
        with self.assertRaisesRegex(n1.N1Refusal, "lacks or disagrees"):
            self.select(printed=empty)

    def test_registration_absence_conflicting_evidence_refuses(self):
        with self.assertRaisesRegex(n1.N1Refusal, "registration absent"):
            self.select(printed=self.before_registration, cutoff=self.before_registration, registered_at=None)
        with self.assertRaisesRegex(n1.N1Refusal, "magistrate receipt required"):
            self.select(magistrate_receipt=None)

    def test_receipt_is_closed_and_analysis_time_is_bounded(self):
        for edit in (
            {"schema": "n1-edge-v1/publication-receipt/1"}, {"extra_outcome": "synthetic"},
            {"counted_span_closed": 1}, {"counted_run_collected": 1}, {"analysis_output_at": True},
            {"analysis_output_at": self.epoch("2026-12-03T08:00:00-08:00")},
            {"analysis_output_at": self.epoch("2026-12-17T08:00:00-08:00")},
        ):
            with self.subTest(edit=edit):
                self.write_receipt(True, **edit)
                with self.assertRaisesRegex(n1.N1Refusal, "publication_evidence_invalid"):
                    self.select()
        self.write_receipt(True, "2026-12-11T04:00:00-08:00")
        close = self.commit_close()
        with self.assertRaisesRegex(n1.N1Refusal, "predates the committed close"):
            self.select(printed=close)

    def test_late_record_discovered_on_main_requires_analysis_date(self):
        close = self.commit_close()
        late = self.commit_file(n1.PUBLICATION_RECORD_PATH, "synthetic output", "2026-12-15T08:00:00-08:00")
        with self.assertRaisesRegex(n1.N1Refusal, "prior analysis date"):
            self.select(printed=late)
        self.write_receipt(True, "2026-12-11T06:00:00-08:00", close_commit=close, record_commit=late)
        result = self.select(printed=late, table_s5_differs=True)
        self.assertEqual(result["form"], "d")
        self.assertIn(n1.SENTENCE_TABLE_S5_MISMATCH, result["label"])
        with self.assertRaisesRegex(n1.N1Refusal, "disagrees with the receipt"):
            self.select(printed=late, record_commit=close)

    def test_close_manifest_is_validated_and_zero_completions_do_not_print_c(self):
        malformed = self.commit_close(schema="wrong")
        with self.assertRaisesRegex(n1.N1Refusal, "close_manifest_invalid"):
            self.select(printed=malformed)
        zero = self.commit_close(completed=0)
        with self.assertRaisesRegex(n1.N1Refusal, "no collected runs"):
            self.select(printed=zero)
        self.write_receipt(True)
        with self.assertRaisesRegex(n1.N1Refusal, "checked counts are zero"):
            self.select(printed=zero)

    def test_unchecked_terminal_receipt_does_not_disappear(self):
        deadline = n1.COLLECTION_DEADLINE
        unchecked = {"id": "unchecked", "armed_at": deadline - 60, "receipt_at": deadline - 5,
                     "checked_at": None, "close_status": None, "completed": None,
                     "span_exclusion": None, "rows": None}
        slots = {span: [unchecked] if span == "S1" else [] for span in n1.COUNTED_SPANS}
        commit = self.commit_close(slots=slots)
        # A span closed without evidence of completed runs. Neither (b) nor
        # (c) can truthfully describe it.
        with self.assertRaisesRegex(n1.N1Refusal, "no collected runs"):
            self.select(printed=commit)

    def test_registration_date_uses_first_main_activity_even_after_fast_forward(self):
        # The registration was authored and committed a day before main moved.
        self.git("checkout", "-qb", "ff-main", self.before_registration)
        fast_forward = self.commit_file(n1.REGISTRATION_PATH, "Synthetic fast-forward registration",
                                        "2026-12-03T12:00:00-08:00")
        actual_entry = self.epoch("2026-12-05T00:10:00-08:00")
        self.assertIn("registered on 5 December 2026",
                      self.select(cutoff=fast_forward, printed=fast_forward, registered_at=actual_entry)["sentence"])

    def test_registration_evidence_precedes_print_and_uses_original_addition(self):
        early = self.epoch("2026-12-04T04:30:00-08:00")
        with self.assertRaisesRegex(n1.N1Refusal, "chronological order"):
            self.select(registered_at=early)
        self.git("rm", n1.REGISTRATION_PATH)
        self.git("commit", "-qm", "Synthetic deletion", when="2026-12-06T05:00:00-08:00")
        restored = self.commit_file(n1.REGISTRATION_PATH, "Synthetic restoration", "2026-12-07T05:00:00-08:00")
        self.assertIn("registered on 4 December 2026", self.select(printed=restored)["sentence"])


if __name__ == "__main__":
    unittest.main()
