"""Synthetic-fixture tests for the N1 frozen analysis (joulewise/n1_edge_analysis.py).

Every fixture here is simulated: a piecewise-constant rail waveform (quiet,
prefill, decode, gap, dwell) is averaged over powermetrics-like records of
about 130 ms, so the prefill energy of every run is known exactly. No bundle,
custody file or measured value is read. The registration is
docs/registrations/n1_edge_v1.md; section numbers below point there.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import statistics
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from joulewise import n1_edge_analysis as n1
from joulewise.bundle_read import TracePoint, Window

REPO = Path(__file__).resolve().parents[1]
REGISTRATION = REPO / "docs" / "registrations" / "n1_edge_v1.md"
EPOCH = 1_765_000_000.0
RECORD_W = 0.130
RECORD_JITTER = 0.004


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
    after_quiet = quiet_start + 0.4
    # The live phase wait: the next record append after the quiet, then
    # phase times the recent median record width.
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
        self.bundles[span_dir / bundle] = n1.BundleRecords(
            records=sim.records, m_s=0.002, s_s=0.0005,
            prefill_windows=[Window(sim.stamps["prefill_start_s"], sim.stamps["prefill_end_s"])],
            decode_windows=[Window(sim.stamps["decode_start_s"], sim.stamps["decode_end_s"])],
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
    """Monte-Carlo value of the registered estimand (§6.6).

    beta = (stratified E[A_native]) - E[T_sync1000]. Prefill work has the same
    distribution in both arms, so this equals the stratified mean of
    (A - prefill) minus the mean of (true [t_s, t_d] energy - prefill).
    """

    strata: dict[str, list[float]] = {key: [] for key in n1.REALIZED_STRATA}
    gapped: list[float] = []
    for index in range(runs):
        phase = n1.PHASES[index % 4]
        sim = simulate_run(rng, profile, "native", phase, EPOCH)
        run = make_run(sim, "qwen3-1p7b", workload, "native", phase)
        strata[run.values["r.base"]].append(run.values["A.base"] - sim.true_prefill_j)
        other = simulate_run(rng, profile, "sync1000", phase, EPOCH)
        gapped.append(other.window_j - other.true_prefill_j)
    native = statistics.fmean(statistics.fmean(values) for values in strata.values())
    return native - statistics.fmean(gapped)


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

    def test_clopper_pearson_closed_forms(self) -> None:
        low, high = n1.clopper_pearson_one_sided(0, 60, 0.95)
        self.assertEqual(low, 0.0)
        self.assertAlmostEqual(high, 1 - 0.05 ** (1 / 60), places=9)
        low, high = n1.clopper_pearson_one_sided(60, 60, 0.95)
        self.assertAlmostEqual(low, 0.05 ** (1 / 60), places=9)
        self.assertEqual(high, 1.0)

    def test_e3_words(self) -> None:
        self.assertEqual(n1.e3_word(0, 140, 0, 140, True)[0], n1.E3_WITHIN)
        self.assertEqual(n1.e3_word(30, 140, 0, 140, True)[0], n1.E3_OUTSIDE)
        self.assertEqual(n1.e3_word(7, 140, 0, 140, True)[0], n1.INDETERMINATE)
        self.assertEqual(n1.e3_word(0, 59, 0, 59, True)[0], n1.NOT_ESTIMABLE)
        self.assertEqual(n1.e3_word(0, 140, 0, 140, False)[0], n1.NOT_ESTIMABLE)
        self.assertEqual(n1.e3_word(0, 100, 20, 120, True)[0], n1.NOT_ESTIMABLE)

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
        self.assertIn("inside the timing allowance of 2.31 J", text)
        self.assertIn(n1.SENTENCE_SCOPE, text)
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
        self.assertIn("more than the timing allowance", " ".join(record["sentences"]))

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
        self.assertIn("native kept 15 < 16", cell["reasons"])
        self.assertIn("could not estimate it", " ".join(record["sentences"]))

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
        for code in ("n1.token_mismatch", "n1.quiet_cpu", "n1.submission_before_fence",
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
        self.assertIn("N1 ran on macOS build 25A100; Part 1's sessions ran on build 24G90.",
                      record["sentences"])

    def test_enclosure_and_transfer_with_brackets(self) -> None:
        calls = {"n": 0}

        def fitter(run: n1.Run, b_s: float) -> list[dict]:
            calls["n"] += 1
            edges = ["decode_rise"] + (["prefill_fall"] if run.workload == "P2048" else [])
            return [{"edge": e, "detected": True, "worst_s": 0.001, "exceeds": False} for e in edges]

        record = Collection(self.root / "e", 37, 5.0, bracket="accepted", b_s=0.01).analyse(fitter=fitter)
        self.assertEqual(calls["n"], 96)
        self.assertEqual(record["E3"]["n"], 144)
        self.assertEqual(record["E3"]["word"], n1.E3_WITHIN)
        for key, value in record["E2"]["pairs"].items():
            self.assertIn(value["word"], (n1.ENCLOSED, n1.PARTIAL), key)
            self.assertNotEqual(value["word"], n1.VIOLATED)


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
                self.assertLess(abs(edge["residual_s"]), 0.01, edge)
                self.assertFalse(edge["exceeds"], edge)
            self.assertTrue(all(e["exceeds"] for e in n1.edge_residuals(run, 1e-6)))


class RegistrationConsistencyTests(unittest.TestCase):
    """The registration quotes the code's sentences and cites current hashes."""

    def setUp(self) -> None:
        self.text = REGISTRATION.read_text(encoding="utf-8")

    def test_sentence_templates_are_registered_verbatim(self) -> None:
        templates = [
            n1.SENTENCE_E1_LEAD, *n1.SENTENCE_E1_TAIL.values(), n1.SENTENCE_E1_NOT_ESTIMABLE,
            n1.SENTENCE_SCOPE, n1.SENTENCE_A0, n1.SENTENCE_E3, n1.SENTENCE_E3_NOT_ESTIMABLE,
            n1.SENTENCE_E2_VIOLATED, n1.SENTENCE_OS_BUILD, n1.SENTENCE_QUIET_CPU_UNOBSERVED,
        ]
        flat = re.sub(r"\s+", " ", self.text)
        for template in templates:
            self.assertIn(re.sub(r"\s+", " ", template.strip()), flat, template)

    def test_cited_hashes_match_the_files(self) -> None:
        for path in ("joulewise/n1_edge_analysis.py", "docs/registrations/n1_edge_v1.schema.json"):
            digest = hashlib.sha256((REPO / path).read_bytes()).hexdigest()
            self.assertRegex(self.text, rf"`{re.escape(path)}`[^\n]*`{digest}`")

    def test_registered_constants(self) -> None:
        self.assertEqual(n1.TAU_J[("qwen3-1p7b", "decode")], 1.69)
        self.assertEqual(n1.TAU_J[("qwen3-1p7b", "prefill")], 2.31)
        self.assertEqual(n1.TAU_J[("qwen3-8b", "decode")], 2.39)
        self.assertEqual(n1.TAU_J[("qwen3-8b", "prefill")], 2.41)
        for value in n1.TAU_J.values():
            self.assertIn(f"{value:.2f} J", self.text)


if __name__ == "__main__":
    unittest.main()
