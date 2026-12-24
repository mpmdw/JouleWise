"""Sharp limits for complete interval readings that cross window edges."""

import unittest
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction as F
from itertools import accumulate

from joulewise.power_bounds import PowerChannel, PowerInterval, bound_power_variance
from joulewise.power_reference import PowerInterval as I


def trace(cap, *data):
    return PowerChannel(cap, [I(*part) for part in data])


def limits(*channels, start=0, width=2, n=2):
    return bound_power_variance(*channels, start_ns=start, window_ns=width, windows=n)


class VarianceBoundsTests(unittest.TestCase):
    def verify(self, result, low, high, edges):
        self.assertEqual((result.minimum.variance_w2, result.maximum.variance_w2), (low, high))
        self.assertEqual(result.windows, len(edges))
        self.assertEqual(result.minimum_mean_w, result.maximum_mean_w)
        self.assertEqual(result.minimum_energy_j, result.maximum_energy_j)
        for example in (result.minimum, result.maximum):
            self.assertEqual(example.before_j, 0)
            watts = example.window_means_w
            self.assertIsInstance(watts, tuple)
            self.assertTrue(all(type(w) is F and w >= 0 for w in watts))
            self.assertIs(type(example.variance_w2), F)
            self.assertEqual(len(watts), result.windows)
            self.assertEqual(sum(watts) / len(watts), result.minimum_mean_w)
            self.assertEqual(sum(watts) * result.window_ns / 1_000_000_000, result.minimum_energy_j)
            actual = sum((w - result.minimum_mean_w)**2 for w in watts) / len(watts)
            self.assertEqual(actual, example.variance_w2)
            for j, (x, (a, b)) in enumerate(zip(accumulate(watts), edges, strict=True)):
                self.assertTrue(a <= x <= b)
                if example is result.maximum:
                    self.assertIn(x, (a, b))
                elif j + 1 < len(watts):
                    # The derivative at each free edge vanishes. At a bound
                    # only moves away from that bound are available.
                    if watts[j] > watts[j + 1]:
                        self.assertEqual(a, x)
                    if watts[j] < watts[j + 1]:
                        self.assertEqual(b, x)

    def test_flat_paths_need_not_have_the_same_mean(self):
        load = trace(None, (-5, 5, 2), (5, 15, 2), (15, 25, 2))
        result = limits(load, width=10)
        self.assertEqual(result.minimum.variance_w2, 0)
        self.assertEqual(result.minimum_peak_mean_w, 1)
        self.assertEqual(result.maximum_peak_mean_w, 4)
        self.assertEqual(result.minimum_mean_w, 1)
        self.assertEqual(result.maximum_mean_w, 3)
        self.assertEqual(result.maximum.variance_w2, 4)
        self.assertEqual(result.minimum.window_means_w, (1, 1))

    def test_entire_two_windows(self):
        result = limits(trace(2, (0, 4, 1)))
        self.assertEqual(result.minimum_mean_w, 1)
        self.assertEqual(result.minimum_energy_j, F(1, 250_000_000))
        self.assertEqual(result.minimum.window_means_w, (1, 1))
        self.assertEqual(set(result.maximum.window_means_w), {0, 2})
        self.verify(result, 0, 1, [(0, 2), (2, 2)])

    def test_aggregate_before_squaring(self):
        a = trace(2, (0, 4, 1))
        self.verify(limits(a, a), 0, 4, [(0, 4), (4, 4)])
        fixed = trace(4, (0, 2, 4), (2, 4, 0))
        self.verify(limits(a, fixed), 1, 9, [(4, 6), (6, 6)])
        self.verify(limits(fixed, trace(4, (0, 2, 0), (2, 4, 4))), 0, 0, [(4, 4), (8, 8)])

    def test_independent_window_ranges_too_wide(self):
        # Two pairs have different conserved totals even when all four
        # windows separately admit the overall mean of one.
        result = limits(trace(2, (0, 4, F(1, 2)), (4, 8, F(3, 2))), n=4)
        self.verify(result, F(1, 4), F(1, 2), [(0, 1), (1, 1), (2, 3), (4, 4)])

    def test_three_connected_crossings(self):
        result = limits(trace(2, (0, 7, F(4, 7)), (7, 9, 1), (9, 16, F(10, 7))), n=4, width=4)
        self.verify(result, F(1, 16), F(5, 8), [(0, 1), (1, F(3, 2)), (2, 3), (4, 4)])
        self.assertEqual(result.minimum.window_means_w, (F(3, 4), F(3, 4), F(5, 4), F(5, 4)))

    def test_fractional_slopes_and_mixed_numbers(self):
        g = trace(3, (1, 3, Decimal("3")), (3, 9, F(4, 3)))
        result = limits(g, start=1, width=4)
        self.assertEqual((result.start_ns, result.window_ns), (1, 4))
        self.verify(result, 0, F(25, 16), [(F(3, 2), 3), (F(7, 2), F(7, 2))])
        t = trace(1, (0, 1, .1), (1, 4, .1))
        self.assertEqual(limits(t).minimum_mean_w, F(.1))

    def test_largest_peak_requires_a_different_path(self):
        # The most variable trace has [4, 0, 4] W. A feasible [1, 5, 2] W
        # reaches a higher peak but a lower population variance.
        result = limits(trace(6, (0, 1, 2), (1, 3, 3), (3, 5, 2), (5, 6, 4)), n=3)
        self.verify(result, 0, F(32, 9), [(1, 4), (4, 6), (8, 8)])
        self.assertEqual(result.maximum.window_means_w, (4, 0, 4))
        self.assertEqual(result.minimum_peak_mean_w, F(8, 3))
        self.assertEqual(result.maximum_peak_mean_w, 5)

    def test_peak_can_be_forced_in_the_middle(self):
        a = trace(10, (0, 1, 0), (1, 3, 1), (3, 5, 10), (5, 7, 1), (7, 8, 0))
        result = limits(a, n=4)
        self.assertEqual((result.minimum_peak_mean_w, result.maximum_peak_mean_w), (5, 6))
        self.assertIs(type(result.maximum_peak_mean_w), F)
        self.assertGreater(result.minimum_peak_mean_w, result.minimum_mean_w)

    def test_different_caps_force_one_shape(self):
        a = trace(1, (-2, 1, 1), (1, 2, 0))
        b = trace(0, (-2, 2, 0))
        self.verify(limits(a, b, start=-2), F(1, 16), F(1, 16), [(1, 1), (F(3, 2), F(3, 2))])

    def test_one_pass_and_large_origin(self):
        t, w = 2**70, 10**24
        data = (I(t + i, t + i + 1, w + (i > 1)) for i in range(4))
        a = limits(PowerChannel(w + 1, data), start=t)
        self.verify(a, F(1, 4), F(1, 4), [(w, w), (2*w + 1, 2*w + 1)])

    def test_boundary_contact_and_ties(self):
        result = limits(trace(2, (0, 4, 1), (4, 6, 0), (6, 8, 2), (8, 12, 1)), n=6)
        self.verify(result, F(1, 3), 1, [(0, 2), (2, 2), (2, 2), (4, 4), (4, 6), (6, 6)])

    def test_no_recursion_at_many_alternating_contacts(self):
        n = 2100
        a = PowerChannel(1, (I(i, i+1, i % 2) for i in range(n)))
        r = limits(a, width=1, n=n)
        self.assertEqual(r.minimum.variance_w2, F(1, 4))
        self.assertEqual(r.minimum, r.maximum)

    def test_incomplete_or_multiple_crossings(self):
        for data in ([], [(1, 4, 1)], [(0, 1, 1), (2, 4, 1)], [(0, 2, 1), (1, 4, 1)],
                     [(0, 2, 1), (2, 2, 1), (2, 4, 1)], [(0, 3, 1)], [(0, 5, 1)],
                     [(0, 4, 1), (4, 5, 1)], [(0, 2, 1), (2, 4., 1)], [(False, 4, 1)]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                limits(trace(2, *data))
        with self.assertRaisesRegex(ValueError, "multiple"):
            limits(trace(2, (0, 5, 1), (5, 6, 1)), n=3)

    def test_invalid_channel(self):
        for args in ((), ([],), (PowerChannel(1, 5),), (PowerChannel(1, [0]),),
                     (trace(1, (0, 4, 1)), trace(2, (0, 2, 1)))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                limits(*args)
        once = iter([I(0, 4, 1)])
        with self.assertRaisesRegex(ValueError, "share"):
            limits(PowerChannel(2, once), PowerChannel(1, once))

    def test_validate_grid_and_channels_before_reading_any(self):
        for fault in ("grid", "channel", "ceiling", "iterable", "shared"):
            with self.subTest(fault=fault):
                rows = (I(0, 2, 1), I(2, 4, 1))
                a, b = iter(rows), iter(rows)
                first = PowerChannel(1, a)
                second = PowerChannel(1, b)
                last = {
                    "grid": PowerChannel(1, rows),
                    "channel": rows,
                    "ceiling": PowerChannel(-1, rows),
                    "iterable": PowerChannel(1, None),
                    "shared": PowerChannel(None, a),
                }[fault]
                with self.assertRaises(ValueError):
                    limits(first, second, last, width=0 if fault == "grid" else 2)
                self.assertEqual(tuple(a), rows)
                self.assertEqual(tuple(b), rows)

    def test_public_intervals_and_frozen_records(self):
        self.assertIs(PowerInterval, I)
        load = PowerChannel(None, (PowerInterval(0, 4, 1),))
        result = limits(load)
        with self.assertRaises(FrozenInstanceError):
            load.ceiling_w = 0
        with self.assertRaises(FrozenInstanceError):
            result.windows = 1
        with self.assertRaises(FrozenInstanceError):
            result.maximum.before_j = F(0)
        self.assertIsInstance(result.minimum.window_means_w, tuple)

    def test_invalid_bounds(self):
        for cap, power in [(2, 3), (1, F(2**60 + 1, 2**60)), (0, .001)]:
            with self.assertRaises(ValueError):
                limits(trace(cap, (0, 4, power)))
        for x in (-1, True, '1', float('inf'), float('nan'), Decimal('sNaN'), Decimal('0E-10001')):
            with self.subTest(x=x):
                with self.assertRaises(ValueError):
                    limits(trace(x, (0, 4, 0)))
                with self.assertRaises(ValueError):
                    limits(trace(1, (0, 4, x)))

    def test_two_corners_forced_by_final_total(self):
        a = trace(3, (0, 1, 3), (1, 3, 1), (3, 5, F(1, 2)), (5, 6, 0))
        r = limits(a, n=3)
        self.assertEqual(r.minimum.window_means_w, (F(3, 2), 1, F(1, 2)))
        self.assertEqual(r.minimum.variance_w2, F(1, 6))

    def test_peak_in_middle_requires_right_predecessor(self):
        a = trace(2, (0, 1, 1), (1, 3, 1), (3, 5, 1), (5, 6, 0))
        r = limits(a, n=3)
        self.assertEqual(r.maximum.window_means_w, (F(1, 2), 2, 0))
        self.assertEqual(r.maximum.variance_w2, F(13, 18))
        self.assertEqual(r.maximum_peak_mean_w, 2)

    def test_first_and_last_windows_set_peak(self):
        for a, b in ((2, 1), (1, 2)):
            with self.subTest(a=a):
                r = limits(trace(3, (0, 2, a), (2, 4, b)))
                self.assertEqual((r.minimum_peak_mean_w, r.maximum_peak_mean_w), (2, 2))

    def test_sub_float_change_in_channel_mean(self):
        d = F(1, 2**60)
        a = trace(1, (0, 2, d), (2, 4, 0))
        fixed = limits(a, trace(1, (0, 4, 1)))
        self.verify(fixed, d**2 / 4, d**2 / 4, [(1 + d, 1 + d), (2 + d, 2 + d)])
        free = limits(a, trace(2, (0, 4, 1)))
        self.verify(free, 0, (1 + d/2)**2, [(d, 2 + d), (2 + d, 2 + d)])
        self.assertEqual((free.minimum_peak_mean_w, free.maximum_peak_mean_w), (1 + d/2, 2 + d))

    def test_three_channels_and_saturation(self):
        a = trace(1, (0, 4, 1))
        b = trace(2, (0, 2, 2), (2, 4, 0))
        c = trace(2, (0, 2, 0), (2, 4, 2))
        for channels in ((a, b, c), (b, c, a), (c, a, b)):
            r = limits(*channels)
            self.verify(r, 0, 0, [(3, 3), (6, 6)])
            self.assertEqual((r.minimum_peak_mean_w, r.maximum_peak_mean_w), (3, 3))

    def test_mid_interval_crosses_two_edges_and_trailing_record(self):
        with self.assertRaisesRegex(ValueError, "multiple"):
            limits(trace(0, (0, 1, 0), (1, 5, 0), (5, 6, 0)), n=3)
        a = trace(1, (0, 4, 1))
        b = trace(2, (0, 2, 1), (2, 4, 0), (4, 5, 0))
        with self.assertRaises(ValueError):
            limits(a, b)

    def test_no_ceiling_can_use_all_energy_on_either_side(self):
        # Only one unit of duration before the edge. The entire 9 W ns
        # is still possible there without an instantaneous power bound.
        a = trace(None, (0, 2, 0), (2, 5, 3), (5, 6, 0))
        r = limits(a, width=3)
        self.verify(r, 0, F(9, 4), [(0, 3), (3, 3)])
        self.assertEqual((r.minimum_peak_mean_w, r.maximum_peak_mean_w), (F(3, 2), 3))
        known = limits(trace(3, (0, 2, 0), (2, 5, 3), (5, 6, 0)), width=3)
        self.verify(known, F(1, 4), F(1, 4), [(1, 1), (3, 3)])

    def test_no_ceiling_and_known_ceiling_are_local_to_each_input(self):
        a = trace(None, (0, 4, 1))
        b = trace(3, (0, 2, 3), (2, 4, 0))
        for channels in ((a, b), (b, a)):
            r = limits(*channels)
            self.verify(r, F(1, 4), F(25, 4), [(3, 5), (5, 5)])
            self.assertEqual((r.minimum_peak_mean_w, r.maximum_peak_mean_w), (3, 5))
        with self.assertRaises(ValueError):
            limits(a, trace(0, (0, 4, 1)))
        with self.assertRaises(ValueError):
            limits(trace(None, (0, 4, -1)))

    def test_uncapped_alignment_and_zero(self):
        a = trace(None, (0, 2, 1), (2, 6, 0), (6, 8, 1))
        r = limits(a, n=4)
        self.verify(r, F(1, 4), F(1, 4), [(1, 1), (1, 1), (1, 1), (2, 2)])
        with self.assertRaisesRegex(ValueError, "multiple"):
            limits(trace(None, (0, 6, 1)), n=3)

    def test_bad_grid(self):
        class DerivedInt(int):
            pass

        # Each value is valid as a plain integer. In particular, True
        # alone would also fail the two-window minimum.
        for key, value, field in (("n", 2, "windows"), ("start", 0, "start_ns"),
                                  ("width", 2, "window_ns")):
            with self.subTest(field=field):
                rows = iter([I(0, 4, 1)])
                with self.assertRaisesRegex(ValueError, field):
                    limits(PowerChannel(2, rows), **{key: DerivedInt(value)})
                self.assertEqual(list(rows), [I(0, 4, 1)])
        for start, end in ((DerivedInt(0), 4), (0, DerivedInt(4))):
            with self.subTest(start_type=type(start)), self.assertRaisesRegex(ValueError, "endpoints"):
                limits(trace(2, (start, end, 1)))

        for params in ({'start':False}, {'start':0.0}, {'width':True}, {'width':0},
                       {'width':-1}, {'n':True}, {'n':2.0}, {'n':1}, {'n':-1}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                limits(trace(2, (0, 4, 1)), **params)


if __name__ == '__main__':
    unittest.main()
