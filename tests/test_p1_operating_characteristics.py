"""Synthetic controls for the RL-246 §7.4 simulation harness."""

import itertools
import math
import random
import statistics
import unittest
from unittest.mock import patch

from joulewise.detection_floor import (
    absolute_false_effect_floor,
    comparative_false_effect_floor,
)
from scripts import p1_operating_characteristics as op


class OperatingCharacteristicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.independent = op.nuisance_world((0, 0.0, "none", 5, 16))
        cls.correlated = op.nuisance_world((33, 0.5, "curved", 8, 16))

    def test_timing_translation_changes_only_the_reported_location(self):
        cell = op.CELLS[0]
        rng = random.Random(42)
        values = [cell.mean + rng.gauss(0, cell.sigma) for _ in range(50)]
        shifted = [value + cell.first_kind_bound for value in values]
        repeats = (0, 1, 3, 5, 8, 9)
        quads = (0, 3, 4, 6, 7, 9)
        original = op.reported_cell(cell, values, repeats, quads)
        moved = op.reported_cell(cell, shifted, repeats, quads)
        self.assertEqual((original.n_r, original.n_b, original.df), (6, 6, 5))
        self.assertAlmostEqual(moved.mean_j - original.mean_j, cell.first_kind_bound)
        self.assertAlmostEqual(original.h_j, moved.h_j)
        self.assertAlmostEqual(original.B_j, cell.first_kind_bound + cell.interpolation + cell.drift_term)
        self.assertEqual(original.B_j, moved.B_j)

        floors, branch = op.floor_results(cell, values, repeats, quads, check_replay=True)
        shifted_floors, shifted_branch = op.floor_results(cell, shifted, repeats, quads)
        for before, after in zip(floors, shifted_floors, strict=True):
            self.assertAlmostEqual(before, after)
        self.assertEqual(branch, shifted_branch)

        absolute = absolute_false_effect_floor(
            [values[i] for i in repeats], admissible_half_widths_j=[cell.first_kind_bound] * len(repeats))
        deltas = [b - a for a, b in map(op.quad_sides, op.retained_quads(values[10:], quads))]
        comparative = comparative_false_effect_floor(
            deltas, admissible_half_widths_j=[cell.null_width] * len(quads))
        self.assertAlmostEqual(floors[0], absolute.guarded_floor_j + cell.allowance)
        self.assertAlmostEqual(floors[1], comparative.guarded_floor_j + cell.allowance)
        self.assertEqual(floors[2], max(floors[:2]))

    def test_registered_quad_cancels_linear_but_not_quadratic_drift(self):
        times = (0, 0.1, 0.2, 0.3)
        linear_a, linear_b = op.quad_sides([op.drift_profile("linear", t) for t in times])
        curved_a, curved_b = op.quad_sides([op.drift_profile("curved", t) for t in times])
        self.assertAlmostEqual(linear_b - linear_a, 0.0)
        self.assertAlmostEqual(curved_b - curved_a, 0.08)
        self.assertEqual(op.retained_quads(list(range(40)), (1, 8)), [[4, 5, 6, 7], [32, 33, 34, 35]])

    def test_assumption_scales_use_the_printed_reference_counts(self):
        for cell in op.CELLS:
            n_r, n_b = cell.reference_repeats, cell.reference_quads
            ref_se = cell.sigma * math.sqrt(0.04 / n_r + 0.16 / n_b)
            self.assertAlmostEqual(op.T975[min(n_r, n_b) - 1] * ref_se, cell.h)

    def test_frozen_comparative_medians_match_table_3_within_two_millijoules(self):
        # The targets and reference counts are Table 3's printed rows.
        for index, (cell, (n, printed)) in enumerate(zip(
            op.CELLS, ((8, 2.97), (8, 3.41), (7, 3.80), (6, 4.39)), strict=True
        )):
            with self.subTest(model=cell.model, phase=cell.phase):
                self.assertEqual(cell.reference_quads, n)
                rng = random.Random(24641 + index)
                observed = statistics.median(
                    comparative_false_effect_floor(
                        [rng.gauss(0, cell.sigma) for _ in range(n)],
                        admissible_half_widths_j=[cell.null_width] * n,
                    ).guarded_floor_j + cell.allowance for _ in range(512))
                self.assertAlmostEqual(observed, printed, delta=0.002)

    def test_holm_uses_both_phases_and_true_effect_uses_the_printed_gate(self):
        quads = [[0.0, 0.0, 0.0, 0.0]] * 5
        pairs = ((op.CELLS[0], op.CELLS[2]), (op.CELLS[1], op.CELLS[3]))
        observations = [op.contrast_inputs(a, b, quads, 0.0, 2.0) for a, b in pairs]
        for rows, gate in zip(observations, (10.18, 8.84), strict=True):
            self.assertAlmostEqual(rows[0].value_b - rows[0].value_a, 2.0 * gate)
        with patch.object(op, "holm_adjust", wraps=op.holm_adjust) as adjust:
            self.assertEqual(op.contrast_words(observations, [10.18, 8.84]),
                             ["direction_supported", "direction_supported"])
            self.assertEqual(adjust.call_args.args[0], {"decode": 0.0, "prefill": 0.0})
            self.assertEqual(adjust.call_args.kwargs, {"m": 2})

    def test_holm_uses_five_percent_for_directional_words(self):
        observations = [
            [op.PairedObservation(f"b{i}", 0.0, delta) for i, delta in enumerate(deltas)]
            for deltas in ([1.0, 2.0, 3.0, 4.0, 5.0], [7.0] * 5)
        ]
        self.assertEqual(op.contrast_words(observations, [1.0, 1.0]),
                         ["direction_supported", "direction_supported"])

    def test_coverage_widens_h_by_b(self):
        counts = [0, 0]
        for error in (0.50, 1.75, 2.25):
            op.add_coverage(counts, error, 0.50, 1.50)
        self.assertEqual(counts, [1, 2])

    def test_branch_changes_use_consecutive_disjoint_draw_pairs(self):
        branches = [(False,), (False,), (True,), (True,), (False,), (True,)]
        self.assertEqual(op.branch_counts(branches), ([3], [1]))

    def test_small_grid_pins_rates_phase_order_and_percentiles(self):
        def world(result, offset, effect):
            return next(w for w in result["worlds"] if (w["offset"], w["effect"]) == (offset, effect))

        baseline = world(self.independent, 0.0, 1.5)
        self.assertEqual(baseline["coverage"], [[16, 16], [16, 16], [15, 16], [14, 16]])
        self.assertEqual(baseline["outcomes"], [[0, 4, 0, 12], [0, 16, 0, 0]])
        self.assertEqual(self.independent["branch_a"], [0, 0, 7])
        self.assertEqual(self.independent["branch_changes"], [0, 0, 5])
        self.assertIn("| Independent | none | 5 | 0.00–43.75 | 0.00–62.50 |",
                      op.render_markdown([self.independent]))

        baseline = world(self.correlated, 0.0, 1.0)
        shifted = world(self.correlated, 1.0, 1.0)
        self.assertEqual(baseline["coverage"], [[10, 16], [13, 16], [8, 16], [11, 16]])
        self.assertEqual(shifted["coverage"], [[0, 16]] * 4)
        self.assertEqual(baseline["outcomes"], [[0, 0, 0, 16], [0, 13, 0, 3]])
        self.assertEqual(shifted["outcomes"], [[0, 0, 0, 16], [0, 9, 0, 7]])
        self.assertEqual(self.correlated["branch_a"], [0, 7, 16])
        self.assertEqual(self.correlated["branch_changes"], [0, 5, 0])
        self.assertIn("| AR(1), ρ = 0.5 | curved | 8 | 0.00–100.00 | 0.00–62.50 |",
                      op.render_markdown([self.correlated]))
        self.assertEqual([round(x, 6) for x in self.correlated["floor_percentiles"][0][2]],
                         [6.581144, 6.805665, 7.211691])

    def test_registered_word_columns_match_the_rendered_phase_rates(self):
        self.assertEqual(op.WORDS,
                         ("not_estimable", "not_resolvable", "unresolved", "direction_supported"))
        world = {"offset": 0.0, "effect": 1.0, "coverage": [[16, 16]] * 4,
                 "outcomes": [[1, 2, 3, 10], [4, 5, 6, 1]]}
        rendered = op.render_markdown([{**self.independent, "worlds": [world]}])
        self.assertIn("rates of *not estimable*, *not resolvable*, *unresolved* and "
                      "*direction supported*, in that order", rendered)
        self.assertIn("Decode words (%) | Prefill words (%)", rendered)
        self.assertIn("| 6.25 / 12.50 / 18.75 / 62.50 | 25.00 / 31.25 / 37.50 / 6.25 |",
                      rendered)

    def test_every_world_is_printed_with_complete_probability_denominators(self):
        results = op.simulate(draws=2)
        actual = set()
        for result in results:
            self.assertTrue(all(0 <= count <= 1 for count in result["branch_changes"]))
            self.assertTrue(all(0 <= count <= 2 for count in result["branch_a"]))
            for cell in result["floor_percentiles"]:
                for quantiles in cell:
                    self.assertEqual(sorted(quantiles), quantiles)
            for world in result["worlds"]:
                actual.add((result["correlation"], result["drift"], result["kept"],
                            world["offset"], world["effect"]))
                for h, widened in world["coverage"]:
                    self.assertTrue(0 <= h <= widened <= 2)
                for outcomes in world["outcomes"]:
                    self.assertEqual(sum(outcomes), 2)
        expected = set(itertools.product(op.CORRELATIONS, op.DRIFTS, op.COUNTS, op.OFFSETS, op.EFFECTS))
        self.assertEqual(len(actual), 648)
        self.assertEqual(actual, expected)
        with patch.object(op, "DRAWS", 2):
            probes = op.simulate_probes(workers=1)
        self.assertEqual({(p["correlation"], p["variant"]) for p in probes},
                         {(0.0, "t5"), (0.0, "screen"), (0.5, "t5"), (0.5, "screen")})
        appendix = op.render_markdown(results, probes)
        self.assertIn("say nothing about whether the timing bound is right.", appendix.split("\n\n")[1])
        self.assertIn("## Sensitivity to assumptions", appendix)
        self.assertEqual(appendix.count("| Kept | True difference |"), 18)
        self.assertEqual(sum(line.startswith(tuple(f"| {n} | " for n in op.COUNTS))
                             for line in appendix.splitlines()), 648)

    def test_fixed_seed_replays(self):
        task = (7, 0.5, "curved", 6, 4)
        self.assertEqual(op.nuisance_world(task), op.nuisance_world(task))


if __name__ == "__main__":
    unittest.main()
