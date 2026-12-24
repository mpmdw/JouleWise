"""Invented ranges on equal-duration windows. No sensor or clock evidence."""
from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext
from fractions import Fraction as F
from itertools import combinations_with_replacement, permutations, product
from math import inf, nan
import unittest

from joulewise.power_ranges import PowerRange, bound_unpaired_ranges
from joulewise.power_variance import bound_unpaired_power


def ranges(values, radius=0):
    return [PowerRange(x - radius, x + radius) for x in values]


def bounds(first, second, *, width=10**9, cap=None):
    return bound_unpaired_ranges(first, second, window_ns=width, threshold_w=cap)


class PowerRangeTests(unittest.TestCase):
    def test_unknown_pairing_and_uncertain_magnitudes_together(self):
        def compare(error):
            a = bounds(ranges([9, 9, 10, 10], error), ranges([10, 10, 11, 11], error), cap=25)
            b = bounds(ranges([5, 10, 11, 16], error), ranges([8, 9, 10, 11], error), cap=25)
            return a, b

        a, b = compare(F(1, 2))
        self.assertEqual(a.mean_w, (19, 21))
        self.assertEqual(a.energy_j, (76, 84))
        self.assertEqual(a.energy_j, b.energy_j)
        self.assertEqual(a.peak_mean_w, (19, 22))
        self.assertEqual(b.peak_mean_w, (23, 28))
        self.assertEqual(a.windows_over, (0, 0))
        self.assertEqual(b.windows_over, (0, 1))
        self.assertEqual(a.variance_w2, (0, 4))
        self.assertEqual(b.variance_w2, (F(9, 2), 34))
        self.assertLess(a.variance_w2[1], b.variance_w2[0])
        a, b = compare(F(11, 20))
        self.assertEqual(a.variance_w2[1], F(441, 100))
        self.assertEqual(b.variance_w2[0], F(841, 200))
        self.assertGreater(a.variance_w2[1], b.variance_w2[0])

    def test_point_ranges_recover_the_known_marginal_calculation(self):
        for a, b in product(combinations_with_replacement(range(3), 3), repeat=2):
            known = bound_unpaired_power(a, b, window_ns=7, threshold_w=2)
            out = bounds(iter(ranges(a)), iter(ranges(b)), width=7, cap=2)
            self.assertEqual(out.windows, 3)
            self.assertEqual(out.window_ns, 7)
            self.assertEqual(out.mean_w, (known.mean_w,) * 2)
            self.assertEqual(out.energy_j, (known.energy_j,) * 2)
            self.assertEqual(out.peak_mean_w, known.peak_mean_w)
            self.assertEqual(out.variance_w2, known.variance_w2)
            self.assertEqual(out.threshold_w, known.threshold_w)
            self.assertEqual(out.windows_over, known.windows_over)

    def test_equal_means_can_occur_inside_an_interval(self):
        # For minimum variance the outer ranges select 0 and 5, and the
        # middle range needs the interior point 2.5.
        uncertain = [PowerRange(0, 0), PowerRange(1, 6), PowerRange(5, 6)]
        out = bounds(uncertain, ranges([0] * 3))
        self.assertEqual(out.variance_w2, (F(25, 6), 8))
        self.assertIsNone(out.threshold_w)
        self.assertIsNone(out.windows_over)

    def test_full_intersection_and_equal_endpoints(self):
        first = [PowerRange(0, 4), PowerRange(0, 2), PowerRange(2, 4)]
        second = ranges([0, 0, 0])
        out = bounds(first, second, cap=2)
        self.assertEqual(out.variance_w2, (0, F(32, 9)))
        self.assertEqual(out.peak_mean_w, (2, 4))
        self.assertEqual(out.windows_over, (0, 2))
        self.assertEqual(out, bounds(second[::-1], first[::-1], cap=2))

    def test_zero_is_valid_and_strict_comparison_excludes_ties(self):
        zero = PowerRange(0, 0)
        out = bounds([zero, zero], [zero, PowerRange(0, 1)], cap=0)
        self.assertEqual(out.variance_w2, (0, F(1, 4)))
        self.assertEqual(out.windows_over, (0, 1))
        self.assertEqual(out.energy_j, (0, 1))
        self.assertEqual(out, bounds([zero, zero], [PowerRange(0, 1), zero], cap=Decimal("-0")))

    def test_exact_mixed_numeric_inputs(self):
        first = [PowerRange(Decimal("0.1"), F(1, 10)), PowerRange(0.5, 0.5)]
        second = [PowerRange(Decimal("0.2"), F(1, 5))] * 2
        out = bounds(first, second, cap=Decimal("0.3"))
        self.assertEqual(out.windows_over, (1, 1))
        self.assertEqual(out.mean_w, (F(1, 2),) * 2)
        self.assertEqual(out.variance_w2, (F(1, 25),) * 2)
        self.assertEqual(out.energy_j, (1, 1))
        for field in (out.mean_w, out.variance_w2, out.peak_mean_w, out.energy_j):
            for x in field:
                self.assertIs(type(x), F)
        self.assertIs(type(out.threshold_w), F)
        large = 2**80
        out = bounds(ranges([large, large + 1]), ranges([0, 0]), cap=large)
        self.assertEqual(out.variance_w2, (F(1, 4),) * 2)
        self.assertEqual(out.windows_over, (1, 1))

    def test_all_small_three_window_answers_against_expansion(self):
        # For three windows with integer endpoints the minimizing coordinate,
        # if interior, can be the midpoint of two endpoints, or a shared end.
        # Exhaustive half-watt steps suffice. Enumerate both pairings and
        # possible values of each sum, independent of the ordering proof.
        possibilities = (PowerRange(0, 0), PowerRange(0, 1), PowerRange(1, 2))
        channels = list(combinations_with_replacement(possibilities, 3))
        for a, b in combinations_with_replacement(channels, 2):
            possible = set()
            for order in set(permutations(b)):
                steps = [range(2 * (x.low_w + y.low_w), 2 * (x.high_w + y.high_w) + 1)
                         for x, y in zip(a, order)]
                possible.update(product(*steps))
            out = bounds(a, b, cap=2)
            sums = [sum(row) for row in possible]
            peaks = [max(row) for row in possible]
            hits = [sum(v > 4 for v in row) for row in possible]
            scores = [sum((x-y)**2 for i, x in enumerate(row) for y in row[:i])
                      for row in possible]
            self.assertEqual(out.variance_w2, (F(min(scores), 36), F(max(scores), 36)))
            self.assertEqual(out.energy_j, (F(min(sums), 2), F(max(sums), 2)))
            self.assertEqual(out.peak_mean_w, (F(min(peaks), 2), F(max(peaks), 2)))
            self.assertEqual(out.windows_over, (min(hits), max(hits)))

    def test_invalid_requests_and_endpoints(self):
        class IntSubclass(int):
            pass

        valid = ranges([1, 2])
        for width in (0, -1, True, 1.0, None, IntSubclass(1)):
            with self.subTest(width=width), self.assertRaises(ValueError):
                bounds(valid, valid, width=width)
        for value in (-1, True, False, nan, inf, -inf, Decimal("NaN"), Decimal("sNaN"),
                      Decimal("Infinity"), Decimal("-Infinity"), Decimal("-NaN"),
                      Decimal("-sNaN"), F(-1, 2), "2", IntSubclass(1)):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    bounds(valid, valid, cap=value)
                for item in (PowerRange(value, 3), PowerRange(0, value)):
                    for first, second in ((valid, [item, item]), ([item, item], valid)):
                        with self.assertRaises(ValueError):
                            bounds(first, second)
        for bad in (None, [], valid[:1], [1, 2], [PowerRange(3, 2)] * 2, valid * 2):
            for first, second in ((bad, valid), (valid, bad)):
                with self.subTest(first=first, second=second), self.assertRaises(ValueError):
                    bounds(first, second)
        with self.assertRaises(ValueError):
            bounds(valid[:1], valid[:1])

    def test_invalid_parameters_leave_both_inputs_unread(self):
        valid = ranges([2, 3])
        for options in ({"width": 0}, {"cap": -1}):
            first, second = iter(valid), iter(valid)
            with self.subTest(options=options), self.assertRaises(ValueError):
                bounds(first, second, **options)
            self.assertEqual(list(first), valid)
            self.assertEqual(list(second), valid)

    def test_keyword_only_parameters_and_frozen_result(self):
        valid = ranges([1, 2])
        for args in ((10,), (10, 2)):
            with self.assertRaises(TypeError):
                bound_unpaired_ranges(valid, valid, *args)
        result = bounds(valid, valid)
        with self.assertRaises(FrozenInstanceError):
            result.windows = 3

    def test_reject_shared_iterator_before_reading_and_preserve_other_stream(self):
        valid = ranges([2, 3])
        it = iter(valid)
        with self.assertRaisesRegex(ValueError, "iterator"):
            bounds(it, it)
        self.assertEqual(list(it), valid)
        for side in ("first", "second"):
            valid_stream = iter(valid)
            args = (None, valid_stream) if side == "first" else (valid_stream, None)
            with self.assertRaisesRegex(ValueError, side):
                bounds(*args)
            self.assertEqual(list(valid_stream), valid)

    def test_strict_nesting_invalidates_the_ordering_shortcut(self):
        # A general missing reading [0, 80] surrounding an exact reading
        # cannot be treated as a smaller indication in one sort and a
        # larger one in the other.
        # In the last example only the second pair is nested. Blindly
        # keeping this order gives a maximum of 122/9 instead of 14 W².
        for bad in ([PowerRange(30, 30), PowerRange(0, 80)],
                    [PowerRange(0, 10), PowerRange(2, 5), PowerRange(6, 12)],
                    [PowerRange(0, 1), PowerRange(2, 9), PowerRange(3, 5)]):
            fixed = ranges([0] * len(bad))
            for a, b in ((bad, fixed), (fixed, bad)):
                with self.assertRaisesRegex(ValueError, "nest"):
                    bounds(a, b)

    def test_maximum_requires_three_lower_endpoints(self):
        # The least dispersed choice is (1, 1, 1, 10). The unique most
        # dispersed choice is (0, 0, 0, 20).
        first = [PowerRange(0, 1)] * 3 + [PowerRange(10, 20)]
        zero = ranges([0] * 4)
        self.assertEqual(bounds(first, zero).variance_w2, (F(243, 16), 75))

    def test_non_dyadic_interior_and_fixed_ranges_on_both_sides(self):
        # With three pinned points 0, 6 and 7, the fourth settles at 13/3.
        free = PowerRange(1, 6)
        first = [PowerRange(6, 6), free, PowerRange(0, 0), PowerRange(7, 7)]
        zero = ranges([0] * 4)
        result = bounds(first, zero)
        self.assertEqual(result.variance_w2, (F(43, 6), F(37, 4)))
        self.assertEqual(result, bounds(zero, first[::-1]))

    def test_equal_lower_endpoints_require_upper_tie_break(self):
        first = [PowerRange(0, 4), PowerRange(0, 2)]
        second = ranges([10, 0])
        self.assertEqual(bounds(first, second).variance_w2, (9, 49))
        points = [PowerRange(0, 0), PowerRange(0, 2), PowerRange(0, 3)]
        self.assertEqual(bounds(points, ranges([0] * 3)).variance_w2, (0, 2))

    def test_binary_threshold_and_decimal_context(self):
        with localcontext() as ctx:
            ctx.prec = 1
            for trap in ctx.traps:
                ctx.traps[trap] = True
            first = [PowerRange(Decimal("0.1"), Decimal("0.1"))] * 2
            zero = ranges([-0.0, Decimal("-0")])
            higher = bounds(first, zero, cap=0.1)
            self.assertEqual(higher.threshold_w, F(0.1))
            self.assertEqual(higher.windows_over, (0, 0))
            self.assertEqual(bounds(ranges([0.1] * 2), zero, cap=Decimal("0.1")).windows_over, (2, 2))

    def test_decimal_expansion_limit_for_readings_and_threshold(self):
        zero = ranges([0, 0])
        for exp in (-10_000, 10_000):
            value = Decimal(f"1e{exp}")
            out = bounds([PowerRange(value, value)] * 2, zero, cap=value)
            self.assertEqual(out.mean_w, (F(value),) * 2)
            self.assertEqual(out.windows_over, (0, 0))
        for exp in (-10_001, 10_001):
            value = Decimal(f"1e{exp}")
            for record in (PowerRange(0, value), PowerRange(value, value)):
                for first, second in ((zero, [record, record]), ([record, record], zero)):
                    with self.subTest(exp=exp), self.assertRaisesRegex(ValueError, "exponent"):
                        bounds(first, second)
            with self.assertRaisesRegex(ValueError, "threshold.*exponent"):
                bounds(zero, zero, cap=value)
