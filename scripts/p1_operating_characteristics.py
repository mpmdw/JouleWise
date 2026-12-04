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


@dataclass(frozen=True)
class Cell:
    # Table 2: location. Table 3: A, reference counts and gates.
    # Table S5: h, g in joule-equivalent units, interpolation and the B drift term.
    model: str
    phase: str
    mean: float
    abs_gate: float
    cmp_gate: float
    allowance: float
    reference_repeats: int
    reference_quads: int
    h: float
    g: float
    interpolation: float
    drift_term: float

    @cached_property
    def sigma(self):
        nr, nq = self.reference_repeats, self.reference_quads
        return self.h / (T975[min(nr, nq) - 1] * math.sqrt(0.04 / nr + 0.16 / nq))

    @cached_property
    def shared_width(self):
        n = self.reference_quads
        repeatability = round(T975[n - 1], 3) * self.sigma * math.sqrt(1 + 1 / n)
        return max(0.0, (self.cmp_gate - self.allowance) / small_sample_guard_factor(n)
                   - repeatability)

    @property
    def printed_gate(self):
        return max(self.abs_gate, self.cmp_gate)


CELLS = (
    Cell("1.7B", "decode", 51.21, 5.77, 2.97, 0.973, 10, 8, 0.0980, 1.69, 0.0, 0.486),
    Cell("1.7B", "prefill", 26.25, 8.22, 3.41, 0.973, 9, 8, 0.132, 2.31, 0.0, 0.486),
    Cell("8B", "decode", 198.36, 10.18, 3.80, 1.17, 7, 7, 0.153, 2.39, 0.0, 0.581),
    Cell("8B", "prefill", 128.28, 8.84, 4.39, 1.17, 9, 6, 0.102, 2.41, 0.0, 0.581),
)
CONTRAST_ALLOWANCE = max(cell.allowance for cell in CELLS)


def drift_profile(kind, t):
    if kind == "linear":
        return t - 0.5
    if kind == "curved":
        return 0.5 - 4 * (t - 0.5) ** 2
    return 0.0


def run_errors(rng, correlation, drift, sigmas, allowance):
    """One stationary standardized noise stream through both halves of a pack."""
    innovation = math.sqrt(1 - correlation ** 2)
    standardized = rng.gauss(0, 1)
    last = len(sigmas) - 1
    errors = []
    for position, sigma in enumerate(sigmas):
        errors.append(sigma * standardized + allowance * drift_profile(drift, position / last))
        standardized = correlation * standardized + innovation * rng.gauss(0, 1)
    return errors


def keep_indices(rng, n):
    return tuple(sorted(rng.sample(range(PLANNED), n)))


def retained_quads(values, indices):
    return [values[4 * index:4 * index + 4] for index in indices]


def quad_sides(quad):
    a1, b1, b2, a2 = quad
    return (a1 + a2) / 2, (b1 + b2) / 2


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
    bounds = dict(zip(BOUND_KINDS, (cell.g, cell.interpolation, cell.drift_term), strict=True))
    rows = [{"member": {"ordinal": ordinal, "bundle_id": f"synthetic-{ordinal}"},
             "energy_j": values[ordinal - 1], "bounds_j": bounds, "phase": cell.phase,
             "tokens": tokens}
            for ordinal in repeat_ordinals + tuple(itertools.chain.from_iterable(quad_ordinals))]
    return estimate_reported_cell(rows, kept)


def common_mode_numerator(deltas, width):
    # With zero local width, the twin's enumeration visits only two distinct
    # vertices. Evaluate each with its own point kernel.
    return max(point_floor([delta + sign * width for delta in deltas], "comparative")[
        "point_unguarded_floor_j"] for sign in (-1, 1))


def floor_results(cell, values, repeats, quads, *, check_replay=False):
    abs_values = [values[i] for i in repeats]
    deltas = [b - a for a, b in map(quad_sides, retained_quads(values[PLANNED:], quads))]
    shared = cell.shared_width
    widths = [shared] * len(quads)
    absolute = absolute_false_effect_floor(abs_values, admissible_half_widths_j=[cell.g] * len(repeats))
    comparative = comparative_false_effect_floor(deltas, admissible_half_widths_j=widths)
    common = common_mode_numerator(deltas, shared)
    if check_replay:
        local = [0.0] * len(quads)
        replay = floor_estimate(deltas, widths, "comparative", shared=widths, local=local)
        shifted = [[delta + sign * shared for delta in deltas] for sign in (-1, 1)]
        enumerated = max(corner_max(values, local, "comparative") for values in shifted)
        if common != replay["common_mode_numerator_j"] or common != enumerated:
            raise ArithmeticError("common-mode two-vertex calculation disagrees with twin")
    point_cmp = max(comparative.max_abs_deviation_j, comparative.prediction_component_j)
    point_abs = max(absolute.max_abs_deviation_j, absolute.prediction_component_j)
    twin_point = point_floor(deltas, "comparative")["point_unguarded_floor_j"]
    ratios = ((absolute.corner_widened_unguarded_floor_j, point_abs),
              (comparative.corner_widened_unguarded_floor_j, point_cmp),
              (common, twin_point))
    passes = [dominance_ratio(corner_widened_unguarded_floor_j=num,
                             point_unguarded_floor_j=den)["passes"] for num, den in ratios]
    floors = [result.unguarded_floor_j * small_sample_guard_factor(result.n) + cell.allowance
              for result in (absolute, comparative)]
    return (*floors, max(floors)), all(passes)


def contrast_inputs(low, high, quads, offset, multiplier):
    difference = multiplier * max(low.printed_gate, high.printed_gate)
    midpoint = (low.mean + high.mean) / 2
    truth_a, truth_b = midpoint - difference / 2, midpoint + difference / 2
    bounds = (
        DeterministicBoundTerm(BOUND_KINDS[0], low.g, high.g),
        DeterministicBoundTerm(BOUND_KINDS[1], low.interpolation, high.interpolation),
        DeterministicBoundTerm(BOUND_KINDS[2], CONTRAST_ALLOWANCE / 2, CONTRAST_ALLOWANCE / 2),
    )
    return [PairedObservation(
        f"synthetic-quad-{i}", truth_a + a + offset * low.g, truth_b + b + offset * high.g,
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
        twin = contrast_stats(estimate.paired_values, estimate.deterministic_bound_total)
        if word != evaluate_outcome(twin, gate, rejected):
            raise ArithmeticError("contrast word disagrees with twin")
        words.append(word)
    return words


def nuisance_world(task):
    index, correlation, drift, n, draws = task
    rng = random.Random(SEED + index)
    coverage = {offset: [[0, 0] for _ in CELLS] for offset in OFFSETS}
    outcomes = {(offset, effect): [Counter(), Counter()]
                for offset, effect in itertools.product(OFFSETS, EFFECTS)}
    floor_draws = [[[], [], []] for _ in CELLS]
    branch_a = branch_changes = 0
    prior_branch = None
    contrasts = list(zip(CELLS[:2], CELLS[2:], strict=True))
    contrast_sigmas = [sigma for low, high in contrasts
                       for sigma in (low.sigma, high.sigma, high.sigma, low.sigma) * PLANNED]
    for draw in range(draws):
        floors_by_cell = []
        passes = []
        for model_index in (0, 2):
            halves = CELLS[model_index:model_index + 2]
            errors = run_errors(rng, correlation, drift, [c.sigma for c in halves for _ in range(50)],
                                halves[0].allowance)
            for half, cell in enumerate(halves):
                repeats, quads = keep_indices(rng, n), keep_indices(rng, n)
                values = [cell.mean + error for error in errors[half * 50:half * 50 + 50]]
                estimate = reported_cell(cell, values, repeats, quads)
                floors, cell_passes = floor_results(cell, values, repeats, quads, check_replay=draw == 0)
                cell_index = model_index + half
                for offset in OFFSETS:
                    # A common translation shifts m alone and cancels from both floor forms.
                    error = abs(estimate.mean_j + offset * cell.g - cell.mean)
                    coverage[offset][cell_index][0] += error <= estimate.h_j
                    coverage[offset][cell_index][1] += error <= estimate.h_j + estimate.B_j
                for series, value in zip(floor_draws[cell_index], floors, strict=True):
                    series.append(value)
                floors_by_cell.append(floors[-1])
                passes.append(cell_passes)
        branch = all(passes)
        branch_a += branch
        if draw % 2:
            branch_changes += branch != prior_branch
        prior_branch = branch

        errors = run_errors(rng, correlation, drift, contrast_sigmas, CONTRAST_ALLOWANCE)
        quads = [retained_quads(errors[half * 40:half * 40 + 40], keep_indices(rng, n))
                 for half in range(2)]
        gates = [max(a, b) for a, b in zip(floors_by_cell[:2], floors_by_cell[2:], strict=True)]
        for (offset, effect), counts in outcomes.items():
            observations = [contrast_inputs(low, high, kept, offset, effect)
                            for (low, high), kept in zip(contrasts, quads, strict=True)]
            for count, word in zip(counts, contrast_words(observations, gates), strict=True):
                count[word] += 1

    def percentiles(values):
        ordered = sorted(values)
        return [ordered[math.ceil(p * draws) - 1] for p in (0.05, 0.5, 0.95)]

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


def markdown_table(headers, rows):
    def row(cells):
        return "| " + " | ".join(map(str, cells)) + " |"

    return "\n".join((row(headers), row(["---"] * len(headers)), *(row(cells) for cells in rows)))


def noise_label(correlation):
    return "Independent" if correlation == 0 else "AR(1), ρ = 0.5"


def render_markdown(results):
    parts = [
        "# Appendix L. The registered rules on simulated sessions",
        "Simulated sessions test the rules’ arithmetic under the stated assumptions "
        "and say nothing about whether the timing bound is right.",
        "## Assumptions",
        "Each draw generated two floor packs and one contrast pack. Each floor pack had a decode "
        "half and a 2,048-token prefill half, each with ten repeats followed by ten null quads "
        "of four runs on the same model. Each half of the contrast pack had ten quads in "
        "1.7B, 8B, 8B, 1.7B order. We drew the same number of kept units in every stratum and "
        "half, sampling positions uniformly without replacement independently of the run values. "
        "A quad was always kept or dropped whole.",
        "The four floor-cell means are the Table 2 means. All quantities in the next table except "
        "the kept counts are in joules. The printed floor inputs and reference kept counts come "
        "from Table 3. The interval components and timing scale come from Table S5.",
        markdown_table(
            ("Model", "Phase", "Mean", "Printed absolute floor", "Printed comparative floor",
             "Printed gate", "Whole drift allowance A", "Reference n (repeat / quad)",
             "Printed h", "Timing scale g", "Interpolation", "Drift term in B", "Run σ",
             "Null-quad shared width"),
            ((c.model, c.phase, f"{c.mean:.2f}", f"{c.abs_gate:.2f}", f"{c.cmp_gate:.2f}",
              f"{c.printed_gate:.2f}", f"{c.allowance:g}",
              f"{c.reference_repeats} / {c.reference_quads}", f"{c.h:.3f}",
              f"{c.g:.2f}", f"{c.interpolation:.2f}", f"{c.drift_term:.3f}",
              f"{c.sigma:.4f}", f"{c.shared_width:.4f}") for c in CELLS),
        ),
        "**Noise.** We assumed normal run noise. For each cell we chose the marginal standard "
        "deviation σ so the independent-run variance of the stratified mean, "
        "σ² × (0.04/nᵣ + 0.16/nᵦ), gives the printed h at the reference counts after "
        "multiplication of the standard error by Student's t at min(nᵣ, nᵦ) − 1 degrees of "
        "freedom. The term 0.16 includes averaging four runs in a quad. Each pack used its own "
        "independent stream. The standardized errors were either independent or stationary AR(1) "
        "with lag-one correlation 0.5, carried through both halves of a pack. We scaled each run "
        "by its model and phase σ.",
        "**Drift.** We spaced member runs equally across each pack on a time coordinate t from "
        "0 to 1. The three additive drifts were zero, A × (t − 0.5), and "
        "A × (0.5 − 4(t − 0.5)²). The linear and curved profiles both have range A. "
        "Each floor pack used its own printed A and the contrast pack used the larger allowance, "
        "1.17 J. The recorded allowances stayed fixed in all three worlds. For the reported-cell "
        "intervals we used the separately rounded Table S5 drift term. Reference-run screens and "
        "load-correlated exclusions were outside this simulation.",
        "**Timing.** We moved every edge in a pack by the same fraction of the allowed movement "
        "in a world. We modelled the resulting per-run energy shift as 0, g/2 or g, with g equal "
        "to the cell's printed first-kind average. The absolute floor used g as each run's timing "
        "half-width. In a null quad we assumed that the two positions could respond differently "
        "to separate movements of the onset and offset. Their responses to moving both edges "
        "together were equal, so the injected offset cancelled from the null difference. For the "
        "shared null-quad width, we took the printed comparative floor, removed A and divided by "
        "the guard at its reference count, then subtracted the zero-mean normal prediction term "
        "at that count and σ, with zero as a lower limit. This sets the width under an additive "
        "prediction model. We set the local width to zero. The contrast's recorded timing allowance "
        "was the sum of the two sides' g values and its recorded drift allowance was 1.17 J.",
        "**True differences.** We centred each pair of contrast means on the midpoint of its two "
        "Table 2 means. The true 8B minus 1.7B difference was the stated multiple of the larger "
        "printed Table 3 gate for that phase, 10.18 J in decode and 8.84 J in prefill. Each "
        "contrast decision used the gate estimated from that draw's simulated floor packs. "
        "The two phases always formed one Holm family of directional contrasts at α = 0.05. "
        "Section 4.8 specifies four outcome words for this family, which has no equivalence margin.",
        "**Arithmetic.** We used the frozen reported-cell, absolute and comparative floor, guard, "
        "paired estimator, Holm, claim and dominance-ratio functions. The common-mode replay "
        "used the plain arithmetic in the independent Block 5 recomputation because the primary "
        "replay requires an authenticated calibration bracket. With zero local width the two "
        "shared signs give the only distinct vertices. The twin point-floor function evaluates "
        "both. We checked those results against its full floor and corner enumerations on the "
        "first draw of every noise, drift and kept-count setting for all four cells. The twin "
        "contrast statistics and outcome word were also evaluated in every draw.",
        f"**Draws.** We used {results[0]['sessions']:,} independent draws in each of the "
        "648 worlds, with base seed 24604. The offset and true-difference settings reused the "
        "same draws within each noise, drift and kept-count setting. Within a world, consecutive "
        "disjoint pairs of draws estimated how often the dominance branch changed. Branch A "
        "required all eight independently widened ratios and all four common-mode ratios to "
        "reach two. Branch B covered the other draws.",
        "## Spread of the simulated floors",
        "Each entry gives the 5th, 50th and 95th percentiles in J, including the "
        "small-sample guard and whole drift allowance. The gate is the larger of the two "
        "forms in each draw. The distributions are shared by all offsets and true differences "
        "for the same noise, drift and kept count. The common shift cancels from the null "
        "differences and the centred repeat deviations. The true contrast difference enters "
        "only the contrast pack.",
    ]
    cell_labels = [f"{c.model} {c.phase}" for c in CELLS]
    for form, title in enumerate(("Absolute floor", "Comparative floor", "Floor gate")):
        parts.extend((
            f"### {title}",
            markdown_table(
                ("Noise", "Drift", "Kept", *cell_labels),
                ((noise_label(r["correlation"]), r["drift"], r["kept"],
                  *(" / ".join(f"{q:.2f}" for q in cell[form]) for cell in r["floor_percentiles"]))
                 for r in results),
            ),
        ))

    parts.extend((
        "## Coverage, outcome words and branch changes",
        "All rates are percentages. Each coverage entry gives coverage of m ± h and "
        "m ± (h + B), in that order, against the corresponding assumed floor-cell mean. "
        "Each contrast entry gives the rates of *not estimable*, *not resolvable*, "
        "*unresolved* and *direction supported*, in that order. The true difference column "
        "is a multiple of the printed gate for each phase. Branch A is its share of "
        "draws. Branch change is the share of disjoint draw pairs with different branches.",
    ))

    def percentages(counts, denominator):
        return " / ".join(f"{100 * count / denominator:.2f}" for count in counts)

    for correlation, drift, offset in itertools.product(CORRELATIONS, DRIFTS, OFFSETS):
        offset_label = dict(zip(OFFSETS, ("0", "g/2", "g"), strict=True))[offset]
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
                    *(percentages(counts, sessions) for counts in world["coverage"] + world["outcomes"]),
                    percentages([result["branch_a"]], sessions),
                    percentages([result["branch_changes"]], sessions // 2),
                ))
        parts.extend((
            f"### {noise_label(correlation)}, {drift} drift, offset {offset_label}",
            markdown_table(("Kept", "True difference", *cell_labels, "Decode words",
                            "Prefill words", "Branch A", "Branch change"), rows),
        ))
    return "\n\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-j", "--workers", type=int, choices=(1, 2), default=1)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    results = simulate(workers=args.workers)
    if args.format == "markdown":
        print(render_markdown(results), end="")
    else:
        print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
