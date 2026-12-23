"""Invented interval means only. No collectors, meter streams or study data."""

from fractions import Fraction
from itertools import product
import math
import statistics
import unittest

from joulewise.bundle_read import TracePoint
from joulewise.power_variance import audit_power_variance
from joulewise.reduce import _integrate


def trace(watts, edges=None):
    if edges is None:
        edges = range(len(watts) + 1)
    return [TracePoint(b, w, a, b) for w, a, b in zip(watts, edges, edges[1:])]


class PowerVarianceTests(unittest.TestCase):
    def test_same_energy_opposite_covariance(self):
        a = trace([60, 20] * 4)
        for b, expected, cross in ((a, 1600, 800), (a[::-1], 0, -800)):
            other = trace([point.power_w for point in b])
            out = audit_power_variance(iter(a), iter(other))
            self.assertEqual(out.energy_j, 640)
            self.assertEqual(out.channel_variances_w2, (400, 400))
            self.assertEqual(out.covariance_term_w2, cross)
            self.assertEqual(out.native.variance_w2, expected)
            self.assertEqual(out.grouped, out.native)
            self.assertIsNone(out.upper_variance_w2)

    def test_coarsening_reverses_preference(self):
        edges = [i / 20 for i in range(9)]
        a = trace([60, 20] * 4, edges)
        b = trace([50] * 4 + [30] * 4, edges)
        fast = audit_power_variance(a, a, group_size=2)
        slow = audit_power_variance(b, b, group_size=2)
        for result in (fast, slow):
            self.assertAlmostEqual(result.energy_j, 32)
            self.assertEqual(result.native.windows, 8)
            self.assertEqual(result.grouped.windows, 4)
            self.assertAlmostEqual(result.grouped.shortest_s, .1)
            self.assertAlmostEqual(result.grouped.longest_s, .1)
        self.assertEqual(fast.native.peak_mean_w, 120)
        self.assertAlmostEqual(fast.grouped.peak_mean_w, 80)
        self.assertAlmostEqual(fast.native.variance_w2, 1600)
        self.assertAlmostEqual(fast.grouped.variance_w2, 0)
        self.assertEqual(slow.native.variance_w2, 400)
        self.assertEqual(slow.grouped.variance_w2, 400)

    def test_group_by_duration_preserves_whole_interval_energy(self):
        points = trace([0, 8, 12, 0], [-3, -2, 1, 2, 3])
        out = audit_power_variance(points, group_size=2)
        self.assertEqual(out.energy_j, _integrate(points, -3, 3))
        self.assertEqual(out.duration_s, 6)
        self.assertEqual(out.mean_w, 6)
        self.assertEqual(out.native.variance_w2, 20)
        self.assertEqual(out.grouped.variance_w2, 0)
        self.assertEqual(out.grouped.peak_mean_w, 6)
        self.assertEqual((out.grouped.shortest_s, out.grouped.longest_s), (2, 4))

    def test_grouping_can_never_introduce_variance_by_roundoff(self):
        for values in ([0, 0, 3, 3, 7, 7], [0, 0, 1, 1, 5, 5]):
            out = audit_power_variance(trace(values), group_size=2)
            self.assertEqual(out.grouped.variance_w2, out.native.variance_w2)

    def test_three_channels_against_expanded_time_grid(self):
        edges = (3, 4, 7, 9, 13)
        for row in product((0, 2, 9), repeat=4):
            rows = (row, row[::-1], (1, 2, 1, 3))
            out = audit_power_variance(*(trace(r, edges) for r in rows), group_size=2)
            expanded = [[w for w, a, b in zip(r, edges, edges[1:]) for _ in range(b - a)]
                        for r in rows]
            pooled = [sum(ws) for ws in zip(*expanded)]
            expected = statistics.pvariance(pooled)
            self.assertAlmostEqual(out.native.variance_w2, expected)
            self.assertEqual(out.energy_j, sum(pooled))
            self.assertAlmostEqual(out.covariance_term_w2,
                                   expected - sum(map(statistics.pvariance, expanded)))
            means = [statistics.mean(pooled[:4])] * 4 + [statistics.mean(pooled[4:])] * 6
            self.assertAlmostEqual(out.grouped.variance_w2, statistics.pvariance(means))
            self.assertLessEqual(out.grouped.variance_w2, out.native.variance_w2)

    def test_ceiling_bounds_all_compatible_waveforms(self):
        # Each tuple is a fine-scale nonnegative power history. Some stay flat
        # inside both records, others attain the bound with 0 W and 4 W.
        for fine in product(range(5), repeat=4):
            means = [sum(fine[:2]) / 2, sum(fine[2:]) / 2]
            out = audit_power_variance(trace(means), ceiling_w=4)
            actual = statistics.pvariance(fine)
            self.assertLessEqual(out.native.variance_w2, actual)
            self.assertLessEqual(actual, out.upper_variance_w2)
            if set(fine) <= {0, 4}:
                self.assertEqual(actual, out.upper_variance_w2)

    def test_ceiling_checks_native_total_before_coarsening(self):
        a = trace([2, 0, 1, 1])
        with self.assertRaisesRegex(ValueError, "ceiling"):
            audit_power_variance(a, a, group_size=2, ceiling_w=3)

    def test_zero_mean_nonnegative_load_cannot_hide_variation(self):
        out = audit_power_variance(trace([0, 0]))
        self.assertEqual(out.upper_variance_w2, 0)
        self.assertEqual(out.covariance_term_w2, 0)

    def test_large_baseline_and_small_channel(self):
        big = float(2**60)
        out = audit_power_variance(trace([big] * 4), trace([0, 1, 2, 3]), group_size=2)
        self.assertEqual(out.native.variance_w2, 1.25)
        self.assertEqual(out.grouped.variance_w2, 1)
        self.assertEqual(out.covariance_term_w2, 0)

    def test_no_truncation_or_inferred_clock_correction(self):
        first = trace([1, 2])
        for other in ([], first[:1], first + trace([3], (2, 3)), trace([1, 2], (1, 2, 3)),
                      trace([1, 2], (0, math.nextafter(1, 2), 2))):
            with self.subTest(other=other), self.assertRaises(ValueError):
                audit_power_variance(first, other)

    def test_refuse_bad_support_even_when_grouped(self):
        for bad in (object(), TracePoint(2, 1), TracePoint(3, 1, 1, 2),
                    TracePoint(1, 1, 1, 1), TracePoint(.5, 1, 1, .5),
                    TracePoint(2, 1, 1.01, 2), TracePoint(2, 1, .99, 2),
                    TracePoint(2, 1, True, 2), TracePoint(True, 1, 1, 2),
                    TracePoint(math.inf, 1, 1, math.inf)):
            points = trace([1] * 4)
            points[1] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit_power_variance(points, group_size=2)

    def test_malformed_values(self):
        for x in (True, None, "1", math.nan, math.inf, -1, Fraction(1, 2)):
            with self.subTest(power=x), self.assertRaises(ValueError):
                audit_power_variance(trace([0, x]))
            if x is not None:
                with self.subTest(ceiling=x), self.assertRaises(ValueError):
                    audit_power_variance(trace([0, 0]), ceiling_w=x)

    def test_need_two_complete_windows(self):
        for args in ((), ([],), (trace([1]),)):
            with self.assertRaises(ValueError):
                audit_power_variance(*args)
        for size in (0, 1.0, True, -1, 3, 4, 5):
            with self.subTest(size=size), self.assertRaises(ValueError):
                audit_power_variance(trace([1, 2, 3, 4]), group_size=size)

    def test_unrepresentable_results_do_not_silently_flatten(self):
        for value in (1e200, 1e-200):
            with self.assertRaises(ValueError):
                audit_power_variance(trace([0, value]))
