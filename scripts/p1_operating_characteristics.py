#!/usr/bin/env python3
"""RL-246 §7.4 simulation. Takes no data inputs and writes only to stdout."""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import statistics
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from joulewise.analysis_engine import ABBA_ESTIMATOR_ID
from joulewise.analysis_engine.claims import evaluate_claim
from joulewise.analysis_engine.estimators import (
    DeterministicBoundTerm,
    PairedObservation,
    estimate_paired_blocks,
)
from joulewise.analysis_engine.multiplicity import holm_adjust
from joulewise.b5_analysis.kept_units import CellKeptUnits, ReportedCellKept
from joulewise.detection_floor import (
    absolute_false_effect_floor,
    comparative_false_effect_floor,
    small_sample_guard_factor,
)
from joulewise.dominance_closeout import dominance_ratio
from joulewise.paper_reported_energy import BOUND_KINDS, T975, estimate_reported_cell
from scripts.independent_recompute_b5 import (
    contrast_stats,
    corner_max,
    evaluate_outcome,
    floor_estimate,
    point_floor,
)

SEED = 24604
DRAWS = 2000
CORRELATIONS = (0.0, 0.5)
DRIFTS = ("none", "linear", "curved")
OFFSETS = (0.0, 0.5, 1.0)
COUNTS = tuple(range(5, 11))
EFFECTS = (0.0, 0.5, 1.0, 1.5, 2.0, 4.0)
PHASES = ("decode", "prefill")
WORDS = ("not_estimable", "not_resolvable", "unresolved", "direction_supported")
PLANNED = 10
LOCAL_SHARES = (0.0, 0.5, 1.0)
PROBE_SEED_OFFSET = 30001
CALIBRATION_SEED = 24641
CALIBRATION_DRAWS = 512
CALIBRATION_TOLERANCE_J = 0.002


@dataclass(frozen=True)
class Cell:
    # Table 2: location. Table 3: A, reference counts and gates.
    # Table S5: h, the first-kind bound, interpolation and the B drift term.
    model: str
    phase: str
    mean: float
    abs_gate: float
    cmp_gate: float
    allowance: float
    reference_repeats: int
    reference_quads: int
    h: float
    first_kind_bound: float
    interpolation: float
    drift_term: float
    null_width: float

    @cached_property
    def sigma(self):
        nr, nq = self.reference_repeats, self.reference_quads
        return self.h / (T975[min(nr, nq) - 1] * math.sqrt(0.04 / nr + 0.16 / nq))

    @property
    def printed_gate(self):
        return max(self.abs_gate, self.cmp_gate)


CELLS = (
    Cell("1.7B", "decode", 51.21, 5.77, 2.97, 0.973, 10, 8, 0.0980, 1.69, 0.0, 0.486, 0.38754),
    Cell("1.7B", "prefill", 26.25, 8.22, 3.41, 0.973, 9, 8, 0.132, 2.31, 0.0, 0.486, 0.46017),
    Cell("8B", "decode", 198.36, 10.18, 3.80, 1.17, 7, 7, 0.153, 2.39, 0.0, 0.581, 0.40687),
    Cell("8B", "prefill", 128.28, 8.84, 4.39, 1.17, 9, 6, 0.102, 2.41, 0.0, 0.581, 0.57452),
)
CONTRAST_ALLOWANCE = max(cell.allowance for cell in CELLS)


def calibrate_null_width(cell, seed):
    """Bisect the total null-quad width against the frozen guarded floor."""
    rng = random.Random(seed)
    n = cell.reference_quads
    nulls = [[rng.gauss(0, cell.sigma) for _ in range(n)] for _ in range(CALIBRATION_DRAWS)]

    def median_floor(width):
        return statistics.median(
            comparative_false_effect_floor(deltas, admissible_half_widths_j=[width] * n)
            .guarded_floor_j + cell.allowance for deltas in nulls)

    lower, upper = 0.0, 1.0
    if not median_floor(lower) < cell.cmp_gate < median_floor(upper):
        raise ArithmeticError("Table 3 comparative floor is outside the calibration bracket")
    for _ in range(16):
        midpoint = (lower + upper) / 2
        if median_floor(midpoint) < cell.cmp_gate:
            lower = midpoint
        else:
            upper = midpoint
    width = round((lower + upper) / 2, 5)
    median = median_floor(width)
    if abs(median - cell.cmp_gate) > CALIBRATION_TOLERANCE_J:
        raise ArithmeticError("frozen comparative median missed the Table 3 target")
    return width, median


def drift_profile(kind, t):
    if kind == "linear":
        return t - 0.5
    if kind == "curved":
        return 0.5 - 4 * (t - 0.5) ** 2
    return 0.0


def run_errors(rng, correlation, drift, sigmas, allowance, *, heavy_tail=False):
    """One stationary standardized noise stream through both halves of a pack."""
    def noise():
        value = rng.gauss(0, 1)
        if heavy_tail:
            return value * math.sqrt(3 / rng.gammavariate(2.5, 2))
        return value

    innovation = math.sqrt(1 - correlation ** 2)
    standardized = noise()
    if heavy_tail and correlation:
        for _ in range(32):
            standardized = correlation * standardized + innovation * noise()
    last = len(sigmas) - 1
    errors = []
    for position, sigma in enumerate(sigmas):
        errors.append(sigma * standardized + allowance * drift_profile(drift, position / last))
        standardized = correlation * standardized + innovation * noise()
    return errors


def keep_indices(rng, n, scores=None):
    if scores is not None:
        center = statistics.median(scores)
        return tuple(sorted(sorted(range(PLANNED), key=lambda i: abs(scores[i] - center))[:n]))
    return tuple(sorted(rng.sample(range(PLANNED), n)))


def retained_quads(values, indices):
    return [values[4 * index:4 * index + 4] for index in indices]


def quad_sides(quad):
    a1, b1, b2, a2 = quad
    return (a1 + a2) / 2, (b1 + b2) / 2


def quad_difference(quad):
    a, b = quad_sides(quad)
    return b - a


def reported_cell(cell, values, repeats, quads):
    repeat_ordinals = tuple(i + 1 for i in repeats)
    quad_ordinals = tuple(tuple(range(11 + 4 * i, 15 + 4 * i)) for i in quads)
    kept = ReportedCellKept(
        CellKeptUnits("synthetic", True, {"repeat": 10, "quad": 10},
                      {"repeat": 5, "quad": 5}, {}, (), len(repeats), len(quads)),
        repeat_ordinals,
        tuple(i for i in range(1, 11) if i not in repeat_ordinals),
        quad_ordinals,
        tuple(tuple(range(11 + 4 * i, 15 + 4 * i)) for i in range(10) if i not in quads),
    )
    prompt = 2048 if cell.phase == "prefill" else 42
    tokens = {"source": "runtime_observed", "output": 512, "total": prompt + 512,
              "prompt_realized": prompt, "tokenize_end": prompt, "prefill_start": prompt,
              "tokenizer_sha256": "0" * 64, "output_policy_sha256": "0" * 64}
    bounds = dict(zip(BOUND_KINDS, (cell.first_kind_bound, cell.interpolation, cell.drift_term), strict=True))
    rows = [{"member": {"ordinal": ordinal, "bundle_id": f"synthetic-{ordinal}"},
             "energy_j": values[ordinal - 1], "bounds_j": bounds, "phase": cell.phase,
             "tokens": tokens}
            for ordinal in repeat_ordinals + tuple(itertools.chain.from_iterable(quad_ordinals))]
    return estimate_reported_cell(rows, kept)


def common_mode_numerator(deltas, shared, local):
    ordered = sorted(deltas)
    n = len(ordered)
    shared_offsets = (-shared, shared) if shared else (0.0,)
    split_indices = range(n + 1) if local else (0,)
    # At a fixed count of positive local signs the mean is fixed. Assign the
    # positive signs to the largest deltas to maximize the sample variance.
    # The two uniform local signs include the largest absolute delta.
    return max(
        point_floor([delta + offset + (-local if i < split else local)
                     for i, delta in enumerate(ordered)], "comparative")["point_unguarded_floor_j"]
        for offset in shared_offsets for split in split_indices
    )


def floor_results(cell, values, repeats, quads, *, check_replay=False):
    abs_values = [values[i] for i in repeats]
    deltas = list(map(quad_difference, retained_quads(values[PLANNED:], quads)))
    widths = [cell.null_width] * len(quads)
    absolute = absolute_false_effect_floor(
        abs_values, admissible_half_widths_j=[cell.first_kind_bound] * len(repeats))
    comparative = comparative_false_effect_floor(deltas, admissible_half_widths_j=widths)
    point_cmp = max(comparative.max_abs_deviation_j, comparative.prediction_component_j)
    point_abs = max(absolute.max_abs_deviation_j, absolute.prediction_component_j)
    independent_passes = all(dominance_passes(num, den) for num, den in (
        (absolute.corner_widened_unguarded_floor_j, point_abs),
        (comparative.corner_widened_unguarded_floor_j, point_cmp),
    ))
    floors = [result.unguarded_floor_j * small_sample_guard_factor(result.n) + cell.allowance
              for result in (absolute, comparative)]
    passes = []
    if not independent_passes and not check_replay:
        return (*floors, max(floors)), (False,) * len(LOCAL_SHARES)
    replay_point = point_floor(deltas, "comparative")["point_unguarded_floor_j"]
    for local_share in LOCAL_SHARES:
        shared, local = (1 - local_share) * cell.null_width, local_share * cell.null_width
        numerator = common_mode_numerator(deltas, shared, local)
        if check_replay:
            shared_widths, local_widths = [shared] * len(quads), [local] * len(quads)
            replay = floor_estimate(deltas, widths, "comparative", shared=shared_widths, local=local_widths)
            shifted = [[delta + sign * shared for delta in deltas] for sign in (-1, 1)]
            enumerated = max(corner_max(values, local_widths, "comparative") for values in shifted)
            if not all(math.isclose(numerator, candidate, abs_tol=1e-12, rel_tol=0)
                       for candidate in (replay["common_mode_numerator_j"], enumerated)):
                raise ArithmeticError("common-mode vertices disagree with the second implementation")
        passes.append(independent_passes and dominance_passes(numerator, replay_point))
    return (*floors, max(floors)), tuple(passes)


def dominance_passes(numerator, point):
    return dominance_ratio(corner_widened_unguarded_floor_j=numerator,
                           point_unguarded_floor_j=point)["passes"]


def contrast_inputs(low, high, quads, offset, multiplier):
    difference = multiplier * max(low.printed_gate, high.printed_gate)
    midpoint = (low.mean + high.mean) / 2
    truth_a, truth_b = midpoint - difference / 2, midpoint + difference / 2
    bounds = (
        DeterministicBoundTerm(BOUND_KINDS[0], low.first_kind_bound, high.first_kind_bound),
        DeterministicBoundTerm(BOUND_KINDS[1], low.interpolation, high.interpolation),
        DeterministicBoundTerm(BOUND_KINDS[2], CONTRAST_ALLOWANCE / 2, CONTRAST_ALLOWANCE / 2),
    )
    return [PairedObservation(
        f"synthetic-quad-{i}", truth_a + a + offset * low.first_kind_bound,
        truth_b + b + offset * high.first_kind_bound,
        deterministic_terms=bounds,
    ) for i, (a, b) in enumerate(map(quad_sides, quads))]


def contrast_words(observations, gates):
    estimates = [estimate_paired_blocks(rows, estimator=ABBA_ESTIMATOR_ID) for rows in observations]
    adjusted = holm_adjust(dict(zip(PHASES, (e.raw_p for e in estimates), strict=True)), m=2)
    words = []
    for phase, estimate, gate in zip(PHASES, estimates, gates, strict=True):
        rejected = adjusted[phase] <= 0.05
        word = evaluate_claim(
            estimate=estimate.estimate,
            metrology_aware_ci95=vars(estimate.metrology_aware_ci95),
            decision_interval=vars(estimate.decision_interval),
            floor_gate_j=gate,
            adjusted_rejected=rejected,
        )["outcome"]
        second = contrast_stats(estimate.paired_values, estimate.deterministic_bound_total)
        if word != evaluate_outcome(second, gate, rejected):
            raise ArithmeticError("contrast word disagrees with the second implementation")
        words.append(word)
    return words


def branch_counts(draws):
    by_split = list(zip(*draws, strict=True))
    return (
        [sum(branches) for branches in by_split],
        [sum(left != right for left, right in zip(branches[::2], branches[1::2], strict=True))
         for branches in by_split],
    )


def add_coverage(counts, error, h, bound):
    counts[0] += error <= h
    counts[1] += error <= h + bound


def nuisance_world(task, *, offsets=OFFSETS, effects=EFFECTS, heavy_tail=False, screened=False):
    index, correlation, drift, n, draws = task
    rng = random.Random(SEED + index)
    coverage = {offset: [[0, 0] for _ in CELLS] for offset in offsets}
    outcomes = {(offset, effect): [Counter(), Counter()]
                for offset, effect in itertools.product(offsets, effects)}
    floor_draws = [[[], [], []] for _ in CELLS]
    branch_draws = []
    contrasts = list(zip(CELLS[:2], CELLS[2:], strict=True))
    contrast_sigmas = [sigma for low, high in contrasts
                       for sigma in (low.sigma, high.sigma, high.sigma, low.sigma) * PLANNED]
    for draw in range(draws):
        floors_by_cell = []
        passes = []
        for model_index in (0, 2):
            halves = CELLS[model_index:model_index + 2]
            errors = run_errors(rng, correlation, drift, [c.sigma for c in halves for _ in range(50)],
                                halves[0].allowance, heavy_tail=heavy_tail)
            for half, cell in enumerate(halves):
                values = [cell.mean + error for error in errors[half * 50:half * 50 + 50]]
                repeats = keep_indices(rng, n, values[:PLANNED] if screened else None)
                quads = keep_indices(rng, n, list(map(quad_difference, retained_quads(
                    values[PLANNED:], range(PLANNED)))) if screened else None)
                estimate = reported_cell(cell, values, repeats, quads)
                floors, cell_passes = floor_results(cell, values, repeats, quads, check_replay=draw == 0)
                cell_index = model_index + half
                for offset in offsets:
                    # A common translation shifts m alone and cancels from both floor forms.
                    error = abs(estimate.mean_j + offset * cell.first_kind_bound - cell.mean)
                    add_coverage(coverage[offset][cell_index], error, estimate.h_j, estimate.B_j)
                for series, value in zip(floor_draws[cell_index], floors, strict=True):
                    series.append(value)
                floors_by_cell.append(floors[-1])
                passes.append(cell_passes)
        branch_draws.append(tuple(all(cells_pass) for cells_pass in zip(*passes, strict=True)))

        errors = run_errors(rng, correlation, drift, contrast_sigmas, CONTRAST_ALLOWANCE,
                            heavy_tail=heavy_tail)
        quads = []
        for half in range(2):
            values = errors[half * 40:half * 40 + 40]
            indices = keep_indices(rng, n, list(map(quad_difference, retained_quads(
                values, range(PLANNED)))) if screened else None)
            quads.append(retained_quads(values, indices))
        gates = [max(a, b) for a, b in zip(floors_by_cell[:2], floors_by_cell[2:], strict=True)]
        for (offset, effect), counts in outcomes.items():
            observations = [contrast_inputs(low, high, kept, offset, effect)
                            for (low, high), kept in zip(contrasts, quads, strict=True)]
            for count, word in zip(counts, contrast_words(observations, gates), strict=True):
                count[word] += 1

    def percentiles(values):
        ordered = sorted(values)
        return [ordered[math.ceil(p * draws) - 1] for p in (0.05, 0.5, 0.95)]

    branch_a, branch_changes = branch_counts(branch_draws)
    return {
        "correlation": correlation, "drift": drift, "kept": n, "sessions": draws,
        "branch_a": branch_a, "branch_changes": branch_changes,
        "floor_percentiles": [[percentiles(series) for series in cell] for cell in floor_draws],
        "worlds": [{"offset": offset, "effect": effect, "coverage": coverage[offset],
                    "outcomes": [[count[word] for word in WORDS] for count in counts]}
                   for (offset, effect), counts in outcomes.items()],
    }


def simulate(*, draws=DRAWS, workers=1):
    if draws < 2 or draws % 2:
        raise ValueError("draws must be a positive, even session count")
    if workers not in (1, 2):
        raise ValueError("workers must be 1 or 2")
    tasks = [(index, correlation, drift, kept, draws)
             for index, (correlation, drift, kept) in
             enumerate(itertools.product(CORRELATIONS, DRIFTS, COUNTS))]
    if workers == 1:
        return list(map(nuisance_world, tasks))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(nuisance_world, tasks))


def probe_world(task):
    index, correlation, variant = task
    result = nuisance_world((PROBE_SEED_OFFSET + index, correlation, "none", 8, DRAWS),
                            offsets=(0.0,), effects=(1.0,),
                            heavy_tail=variant == "t5", screened=variant == "screen")
    return {"variant": variant, **result}


def simulate_probes(workers):
    tasks = [(index, correlation, variant) for index, (correlation, variant) in
             enumerate(itertools.product(CORRELATIONS, ("t5", "screen")))]
    if workers == 1:
        return list(map(probe_world, tasks))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(probe_world, tasks))


def markdown_table(headers, rows):
    def row(cells):
        return "| " + " | ".join(map(str, cells)) + " |"

    return "\n".join((row(headers), row(["---"] * len(headers)), *(row(cells) for cells in rows)))


def noise_label(correlation):
    return "Independent" if correlation == 0 else "AR(1), ρ = 0.5"


def percentage(count, sessions):
    return f"{100 * count / sessions:.2f}"


def percentage_range(counts, sessions):
    return f"{percentage(min(counts), sessions)}–{percentage(max(counts), sessions)}"


def sensitivity_paragraph(results, probes):
    def at_one_gate(result, offset=0.0):
        return next(w for w in result["worlds"] if w["offset"] == offset and w["effect"] == 1)

    baseline = [r for r in results if r["drift"] == "none" and r["kept"] == 8]
    variants = {(p["correlation"], p["variant"]): p for p in probes}

    def prefill_support(result):
        return percentage(at_one_gate(result)["outcomes"][1][3], result["sessions"])

    def all_local_rate(r):
        return percentage(r["branch_a"][-1], r["sessions"])

    def coverage_span(fractions):
        lower, upper = f"{100 * min(fractions):.2f}", f"{100 * max(fractions):.2f}"
        return f"{lower}%" if lower == upper else f"{lower}–{upper}%"

    def signed_change(value):
        return f"{value:+.2f}".replace("-", "−")

    def coverage_changes(variant):
        return [
            100 * (new[0] / probe["sessions"] - old[0] / r["sessions"])
            for r in baseline
            for probe in (variants[r["correlation"], variant],)
            for old, new in zip(at_one_gate(r)["coverage"], at_one_gate(probe)["coverage"], strict=True)
        ]

    def gate_changes(variant):
        return [
            changed[2][1] - original[2][1]
            for r in baseline
            for original, changed in zip(
                r["floor_percentiles"], variants[r["correlation"], variant]["floor_percentiles"], strict=True
            )
        ]

    tails = coverage_changes("t5")
    screen = coverage_changes("screen")
    screen_gates = gate_changes("screen")
    no_offset = [count[0] / r["sessions"] for r in baseline for count in at_one_gate(r)["coverage"]]
    shifted = [count[0] / r["sessions"] for r in baseline for offset in (0.5, 1.0)
               for count in at_one_gate(r, offset)["coverage"]]
    absolute_ratios = [
        next(r for r in results if r["correlation"] == 0 and r["drift"] == "none"
             and r["kept"] == cell.reference_repeats)["floor_percentiles"][index][0][1] / cell.printed_gate
        for index, cell in enumerate(CELLS)
    ]
    first_probe_seed = SEED + PROBE_SEED_OFFSET
    sentences = [
        "We probed each assumption with eight kept units and no drift.",
        f"Each noise and selection probe used {probes[0]['sessions']:,} draws at zero offset.",
        f"The independent-noise probes used seed {first_probe_seed} for Student-t innovations and "
        f"{first_probe_seed + 1} for screening.",
        f"The AR(1) probes used seed {first_probe_seed + 2} for Student-t innovations and "
        f"{first_probe_seed + 3} for screening.",
        "Variance-matched Student-t innovations with five degrees of freedom changed m ± h coverage "
        f"by at most {max(map(abs, tails)):.2f} percentage points across the four cells and both correlation settings.",
        "Those innovations changed the cell gate medians by at most "
        f"{max(map(abs, gate_changes('t5'))):.2f} J.",
        "The value-dependent screen dropped the two repeats farthest from their stratum median in energy.",
        "It also dropped the two quads farthest from their stratum median in quad difference.",
        f"The screen changed m ± h coverage by {signed_change(min(screen))} to {signed_change(max(screen))} points.",
        f"It changed the cell gate medians by {signed_change(min(screen_gates))} "
        f"to {signed_change(max(screen_gates))} J.",
        "With independent noise and no drift at the Table 3 repeat counts, the simulated absolute-floor "
        f"medians were {min(absolute_ratios):.2f}–{max(absolute_ratios):.2f} times the printed gates.",
        "At a true difference equal to the printed gate, the registered rule compares the estimated "
        "difference with a simulated gate that varies across draws.",
    ]
    for r, label in zip(baseline, ("independent noise", "AR(1) noise"), strict=True):
        t5 = variants[r["correlation"], "t5"]
        screen = variants[r["correlation"], "screen"]
        shared, _, local = r["branch_a"]
        sentences.extend((
            f"At that difference with {label}, prefill gave *direction supported* in "
            f"{prefill_support(r)}% of the normal, uniform-selection draws.",
            f"With {label}, the prefill rate was {prefill_support(t5)}% under Student-t innovations.",
            f"With {label}, the prefill rate was {prefill_support(screen)}% under the value-dependent screen.",
            f"With {label}, the screen changed all-local Branch A from "
            f"{all_local_rate(r)}% to {all_local_rate(screen)}%.",
            f"With {label}, moving from all shared to all local changed Branch A from "
            f"{percentage(shared, r['sessions'])}% to {percentage(local, r['sessions'])}%.",
        ))
    sentences.extend((
        f"At zero energy shift, m ± h coverage was {coverage_span(no_offset)} across these cells and settings.",
        f"At either E₁/2 or E₁, m ± h coverage was {coverage_span(shifted)}.",
        "The E₁ shift assumes a common timing displacement attains the first-kind energy bound.",
        "A real common timing displacement may shift energy by much less than E₁.",
    ))
    return " ".join(sentences)


def render_markdown(results, probes=()):
    parts = [
        "# Appendix L. The registered rules on simulated sessions",
        "Simulated sessions test the rules’ arithmetic under the stated assumptions "
        "and say nothing about whether the timing bound is right.",
        "## Assumptions",
        "Each draw generated two floor packs and one contrast pack. Each floor pack had a decode "
        "half and a 2,048-token prefill half, each with ten repeats followed by ten null quads "
        "of four runs on the same model. Each half of the contrast pack had ten quads in "
        "1.7B, 8B, 8B, 1.7B order. We drew the same number of kept units in every stratum and half. "
        "We sampled positions uniformly without replacement independently of the run values. "
        "A quad was always kept or dropped whole.",
        "The four floor-cell means are the Table 2 means. The printed floor inputs and reference "
        "kept counts come from Table 3. The interval components come from Table S5.",
        markdown_table(
            ("Model", "Phase", "Mean (J)", "Printed absolute floor (J)", "Printed comparative floor (J)",
             "Printed gate (J)", "Whole drift allowance A (J)", "Reference n (repeat / quad)",
             "Printed h (J)", "First-kind bound E₁ (J)", "Interpolation (J)", "Drift term in B (J)",
             "Run σ (J)", "Total null-quad half-width (J)"),
            ((c.model, c.phase, f"{c.mean:.2f}", f"{c.abs_gate:.2f}", f"{c.cmp_gate:.2f}",
              f"{c.printed_gate:.2f}", f"{c.allowance:g}",
              f"{c.reference_repeats} / {c.reference_quads}", f"{c.h:.3f}",
              f"{c.first_kind_bound:.2f}", f"{c.interpolation:.2f}", f"{c.drift_term:.3f}",
              f"{c.sigma:.4f}", f"{c.null_width:.5f}") for c in CELLS),
        ),
        "**Noise.** We assumed normal run noise. The independent-run variance of the stratified mean "
        "is σ² × (0.04/n_r + 0.16/n_b). The term 0.16 includes averaging four runs in a quad. "
        "We chose σ in each cell to reproduce the printed h at the reference counts. The Student "
        "t multiplier uses min(n_r, n_b) − 1 degrees of freedom. Each pack used its own noise stream. "
        "We used independent standardized errors or a stationary AR(1) stream with lag-one correlation 0.5. "
        "The stream continued through both halves of a pack. We scaled each run by its model and phase σ.",
        "**Drift.** We spaced member runs equally across each pack on a time coordinate t from "
        "0 to 1. The three additive drifts were zero, A × (t − 0.5), and "
        "A × (0.5 − 4(t − 0.5)²). The linear and curved profiles both have range A. "
        "Each floor pack used its own printed A. The contrast pack used the larger allowance, 1.17 J. "
        "The recorded allowances stayed fixed in all three drift settings. The reported-cell intervals "
        "used the separately rounded Table S5 drift term.",
        "**Timing.** We modelled one common timing offset per pack. "
        "We used 0, E₁/2 or E₁ as the resulting per-run energy shift. E₁ is the cell's first-kind "
        "average in Table S5. The absolute floor used E₁ as each run's timing half-width. "
        "The two sides of each null quad received the same injected shift. Their difference therefore "
        "cancels the shift. The contrast's recorded timing allowance was the sum of the two sides' "
        "E₁ values. Its recorded drift allowance was 1.17 J.",
        "**Null-quad widths.** Each target was the printed Table 3 comparative floor. We bisected "
        "the total half-width to match the median frozen guarded floor plus A to that target. "
        "Each calibration used the Table 3 quad count. "
        f"We used {CALIBRATION_DRAWS:,} draws of independent normal null differences with standard deviation σ in each cell. "
        f"The cell seeds were {CALIBRATION_SEED}–{CALIBRATION_SEED + len(CELLS) - 1} in table order. "
        "We held the draws fixed during bisection. "
        f"The frozen medians matched the printed floors within {CALIBRATION_TOLERANCE_J:g} J on those draws.",
        # Fresh-draw values come from the Opus delta review of f9da0cae6, §4.
        "On the independent, no-drift grid at the Table 3 quad counts, the comparative medians were "
        "2.95, 3.42, 3.78 and 4.40 J in table order. In a separate check with 4,000 fresh draws per cell, "
        "the medians differed from the printed floors by −0.027, +0.017, −0.012 and −0.001 J. "
        "That check used seeds 99001–99004 in table order. For 1.7B decode, the approximate 95% interval "
        "for the median was 2.935–2.952 J. It excludes the 2.97 J target. For 1.7B prefill, the interval "
        "was 3.417–3.437 J. It excludes the 3.41 J target.",
        "The printed tables give no shared/local split. The branch rates show the range across all shared, "
        "half local and all local. The split leaves the floor gates, outcome words and coverage unchanged.",
        "**True differences.** We centred each pair of contrast means on the midpoint of its two "
        "Table 2 means. The true 8B minus 1.7B difference was the stated multiple of the larger "
        "printed Table 3 gate for that phase, 10.18 J in decode and 8.84 J in prefill. Each "
        "contrast decision used the gate estimated from that draw's simulated floor packs. "
        "The two phases always formed one Holm family of directional contrasts at α = 0.05. "
        "Section 4.8 specifies four outcome words for this family. The family has no equivalence margin.",
        "**Arithmetic.** We used the frozen reported-cell, absolute and comparative floor, guard, "
        "paired estimator, Holm, claim and dominance-ratio functions. The primary common-mode replay "
        "requires an authenticated calibration bracket. We used the second implementation of the core "
        "arithmetic for that replay. We checked the equal-width corner calculation against its full "
        "enumeration on the first draw of every noise, drift and kept-count setting for all four cells "
        "and all three splits. The outcome words agreed with the second implementation in every draw.",
        f"**Draws.** We used {results[0]['sessions']:,} independent draws in each of the 36 noise, "
        f"drift and kept-count settings. The base seed was {SEED}. Each setting reused its draws "
        "across its 18 offset and true-difference worlds. Within a world, consecutive "
        "disjoint pairs of draws estimated how often the dominance branch changed. Branch A "
        "required all eight independently widened ratios and all four common-mode ratios to "
        "reach two. Branch B covered the other draws.",
        "Monte Carlo standard errors are at most 1.12 percentage points for rates from 2,000 draws "
        "and 1.59 points for branch-change rates from 1,000 pairs. The standard error of a difference "
        "between two independent 2,000-draw rates is at most 1.59 points. The bound is 2.24 points "
        "when the rates share draws.",
    ]
    if probes:
        parts.extend(("## Sensitivity to assumptions", sensitivity_paragraph(results, probes)))
    parts.extend((
        "## Spread of the simulated floors",
        "Each entry gives the 5th, 50th and 95th percentiles. The floors include the small-sample "
        "guard and whole drift allowance. The gate is the larger of the two forms in each draw. "
        "The distributions apply to every offset and true difference at the same noise, drift and kept count.",
    ))
    cell_labels = [f"{c.model} {c.phase}" for c in CELLS]
    for form, title in enumerate(("Absolute floor", "Comparative floor", "Floor gate")):
        parts.extend((
            f"### {title}",
            markdown_table(
                ("Noise", "Drift", "Kept", *(f"{label} (J)" for label in cell_labels)),
                ((noise_label(r["correlation"]), r["drift"], r["kept"],
                  *(" / ".join(f"{q:.2f}" for q in cell[form]) for cell in r["floor_percentiles"]))
                 for r in results),
            ),
        ))

    parts.extend((
        "## Dominance branches",
        "The Branch A column gives the share of draws in branch A. Branch change gives the share of disjoint draw pairs with "
        "different branches. The rates apply to every offset and true difference at the same noise, "
        "drift and kept count. The branch-change range covers only the three tested splits, and under "
        "AR(1) Branch A crosses 50% between the half-local and all-local splits.",
        markdown_table(
            ("Noise", "Drift", "Kept", "Branch A range (%)", "Branch change range (%)"),
            ((noise_label(r["correlation"]), r["drift"], r["kept"],
              percentage_range(r["branch_a"], r["sessions"]),
              percentage_range(r["branch_changes"], r["sessions"] // 2)) for r in results),
        ),
        "## Coverage and outcome words",
        "Each coverage entry gives coverage of m ± h and "
        "m ± (h + B), in that order, against the corresponding assumed floor-cell mean. "
        "Each contrast entry gives the rates of *not estimable*, *not resolvable*, "
        "*unresolved* and *direction supported*, in that order. The true difference column "
        "is a multiple of the printed gate for each phase.",
    ))
    if probes and all(counts[0] == counts[2] == 0 for result in results
                      for world in result["worlds"] for counts in world["outcomes"]):
        parts.append("The grid gave only *not resolvable* and *direction supported*.")

    for correlation, drift, offset in itertools.product(CORRELATIONS, DRIFTS, OFFSETS):
        offset_label = dict(zip(OFFSETS, ("0", "E₁/2", "E₁"), strict=True))[offset]
        drift_label = "no drift" if drift == "none" else f"{drift} drift"
        rows = []
        for result in results:
            if (result["correlation"], result["drift"]) != (correlation, drift):
                continue
            sessions = result["sessions"]
            for world in result["worlds"]:
                if world["offset"] != offset:
                    continue
                rows.append((
                    result["kept"], f"{world['effect']:g}",
                    *(" / ".join(percentage(count, sessions) for count in counts)
                      for counts in world["coverage"] + world["outcomes"]),
                ))
        parts.extend((
            f"### {noise_label(correlation)}, {drift_label}, energy shift {offset_label}",
            markdown_table(("Kept", "True difference", *(f"{label} coverage (%)" for label in cell_labels),
                            "Decode words (%)", "Prefill words (%)"), rows),
        ))
    return "\n\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-j", "--workers", type=int, choices=(1, 2), default=1)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--calibrate", action="store_true", help="recompute the four total null-quad widths")
    args = parser.parse_args()
    if args.calibrate:
        print(json.dumps([calibrate_null_width(cell, CALIBRATION_SEED + index)
                          for index, cell in enumerate(CELLS)]))
        return
    results = simulate(workers=args.workers)
    probes = simulate_probes(args.workers)
    if args.format == "markdown":
        print(render_markdown(results, probes), end="")
    else:
        print(json.dumps({"results": results, "probes": probes}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
