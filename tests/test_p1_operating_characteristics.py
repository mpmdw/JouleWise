"""Synthetic controls for the RL-246 §7.4 simulation harness."""

import itertools
import math
import random
import unittest
from unittest.mock import patch

from joulewise.detection_floor import (
    absolute_false_effect_floor,
    comparative_false_effect_floor,
    small_sample_guard_factor,
)
from scripts import p1_operating_characteristics as op


class OperatingCharacteristicsTests(unittest.TestCase):
    def test_timing_translation_changes_only_the_reported_location(self):
        cell = op.CELLS[0]
        rng = random.Random(42)
        values = [cell.mean + rng.gauss(0, cell.sigma) for _ in range(50)]
        shifted = [value + cell.g for value in values]
        repeats = (0, 1, 3, 5, 8, 9)
        quads = (0, 3, 4, 6, 7, 9)
        original = op.reported_cell(cell, values, repeats, quads)
        moved = op.reported_cell(cell, shifted, repeats, quads)
        self.assertEqual((original.n_r, original.n_b, original.df), (6, 6, 5))
        self.assertAlmostEqual(moved.mean_j - original.mean_j, cell.g)
        self.assertAlmostEqual(original.h_j, moved.h_j)
        self.assertAlmostEqual(original.B_j, cell.g + cell.interpolation + cell.drift_term)
        self.assertEqual(original.B_j, moved.B_j)

        floors, branch = op.floor_results(cell, values, repeats, quads, check_replay=True)
        shifted_floors, shifted_branch = op.floor_results(cell, shifted, repeats, quads)
        for before, after in zip(floors, shifted_floors, strict=True):
            self.assertAlmostEqual(before, after)
        self.assertEqual(branch, shifted_branch)

        absolute = absolute_false_effect_floor([values[i] for i in repeats],
                                               admissible_half_widths_j=[cell.g] * len(repeats))
        deltas = [b - a for a, b in map(op.quad_sides, op.retained_quads(values[10:], quads))]
        comparative = comparative_false_effect_floor(
            deltas, admissible_half_widths_j=[cell.shared_width] * len(quads))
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
            prediction = round(op.T975[n_b - 1], 3) * cell.sigma * math.sqrt(1 + 1 / n_b)
            self.assertAlmostEqual((prediction + cell.shared_width)
                                   * small_sample_guard_factor(n_b) + cell.allowance, cell.cmp_gate)
            self.assertLess(cell.shared_width, 2 * cell.g)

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

    def test_every_world_is_printed_with_complete_probability_denominators(self):
        results = op.simulate(draws=2)
        actual = set()
        for result in results:
            self.assertLessEqual(result["branch_changes"], 1)
            self.assertLessEqual(result["branch_a"], 2)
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
        appendix = op.render_markdown(results)
        self.assertIn("say nothing about whether the timing bound is right.", appendix.split("\n\n")[1])
        self.assertEqual(appendix.count("| Kept | True difference |"), 18)
        self.assertEqual(sum(line.startswith(tuple(f"| {n} | " for n in op.COUNTS))
                             for line in appendix.splitlines()), 648)

    def test_fixed_seed_replays(self):
        task = (7, 0.5, "curved", 6, 4)
        self.assertEqual(op.nuisance_world(task), op.nuisance_world(task))


if __name__ == "__main__":
    unittest.main()
