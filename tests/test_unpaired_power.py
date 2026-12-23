"""Independent permutation checks for the two-load planning calculation."""

from fractions import Fraction
from itertools import combinations_with_replacement, permutations, product
import math
import unittest

from joulewise.bundle_read import TracePoint
from joulewise.power_variance import audit_power_variance, bound_unpaired_power


class UnpairedPowerTests(unittest.TestCase):
    def test_one_meter_cannot_identify_coincidence(self):
        watts = [60, 20] * 4
        bounds = bound_unpaired_power(watts, watts, window_ns=50_000_000, threshold_w=110)
        self.assertEqual((bounds.windows, bounds.window_ns), (8, 50_000_000))
        self.assertEqual((bounds.mean_w, bounds.energy_j), (80, 32))
        self.assertEqual(bounds.variance_w2, (0, 1600))
        self.assertEqual(bounds.peak_mean_w, (80, 120))
        self.assertEqual(bounds.windows_over, (0, 4))
        self.assertEqual(bounds.threshold_w, 110)

    def test_variance_and_exceedance_can_need_different_pairings(self):
        a = [0, 1, 2]
        result = bound_unpaired_power(a, a, window_ns=1, threshold_w=2)
        # Equal ranks give [0, 2, 4]. Pairing 1 with 2 both ways gives two hits.
        self.assertEqual(result.windows_over, (0, 2))
        self.assertEqual(result.variance_w2, (0, Fraction(8, 3)))
        self.assertEqual(result.energy_j, Fraction(6, 10**9))

    def test_every_extreme_against_all_permutations(self):
        # Compare to explicit joint histories. This oracle uses pairwise
        # squared differences, not the production ordering argument.
        for left, right in product(combinations_with_replacement(range(3), 4), repeat=2):
            rows = [tuple(x + y for x, y in zip(left, perm)) for perm in permutations(right)]
            variances = [Fraction(sum((a-b)**2 for a in row for b in row), 32) for row in rows]
            peaks = list(map(max, rows))
            for cap in range(5):
                out = bound_unpaired_power(left, right, window_ns=10, threshold_w=cap)
                hits = [sum(w > cap for w in row) for row in rows]
                self.assertEqual(out.windows_over, (min(hits), max(hits)))
                self.assertEqual(out.peak_mean_w, (min(peaks), max(peaks)))
                self.assertEqual(out.variance_w2, (min(variances), max(variances)))
                self.assertEqual(out.mean_w, Fraction(sum(rows[0]), 4))

    def test_aligned_trace_is_one_feasible_history(self):
        def trace(xs):
            return [TracePoint(i + 1, x, i, i + 1) for i, x in enumerate(xs)]

        a, b = [3, 7, 0, 2], [1, 2, 5, 0]
        actual = audit_power_variance(trace(a), trace(b))
        out = bound_unpaired_power(iter(a), iter(b), window_ns=10**9)
        self.assertEqual(out.energy_j, actual.energy_j)
        self.assertLess(out.variance_w2[0], actual.native.variance_w2)
        self.assertGreater(out.variance_w2[1], actual.native.variance_w2)
        self.assertIsNone(out.windows_over)
        self.assertIsNone(out.threshold_w)
        self.assertEqual(bound_unpaired_power(b[::-1], a, window_ns=10**9), out)

    def test_constant_channel_and_strict_threshold(self):
        out = bound_unpaired_power([0, 0], [0, 2], window_ns=10, threshold_w=0)
        self.assertEqual(out.variance_w2, (1, 1))
        self.assertEqual(out.windows_over, (1, 1))
        self.assertEqual(out.peak_mean_w, (2, 2))

    def test_keep_sub_ulp_differences_and_binary_inputs_exact(self):
        big = float(2**60)
        out = bound_unpaired_power([big, big], [0, 1], window_ns=1, threshold_w=big)
        self.assertEqual(out.windows_over, (1, 1))
        self.assertEqual(out.peak_mean_w, (2**60 + 1,) * 2)
        self.assertEqual(out.variance_w2, (Fraction(1, 4),) * 2)
        x = math.nextafter(0., 1.)
        tiny = bound_unpaired_power([x, 0], [0, 0], window_ns=1)
        self.assertEqual(tiny.variance_w2, (Fraction(x)**2 / 4,) * 2)

    def test_no_truncation_or_empty_data(self):
        for a, b in (([], []), ([1], [2]), ([0, 1, 2], [0, 1]), ([0, 1], [0, 1, 2])):
            with self.assertRaises(ValueError):
                bound_unpaired_power(a, b, window_ns=1)

    def test_reject_invalid_values_and_bad_window(self):
        for bad in (True, -1, math.inf, -math.inf, math.nan, "12", Fraction(2), TracePoint(1, 2)):
            with self.assertRaises(ValueError):
                bound_unpaired_power([1, bad], [1, 2], window_ns=1)
            with self.assertRaises(ValueError):
                bound_unpaired_power([1, 2], [bad, 2], window_ns=1)
            with self.assertRaises(ValueError):
                bound_unpaired_power([1, 2], [1, 2], window_ns=1, threshold_w=bad)
        for bad in (0, -1, True, 1., "1000", None):
            with self.assertRaises(ValueError):
                bound_unpaired_power([1, 2], [1, 2], window_ns=bad)
