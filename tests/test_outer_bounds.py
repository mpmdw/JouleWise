"""Sharp power bounds when the span starts or ends inside a reading."""

import unittest
from fractions import Fraction as F
from itertools import accumulate, combinations, pairwise, product, starmap
from statistics import pvariance

from joulewise.power_bounds import PowerChannel, bound_power_variance
from joulewise.power_reference import PowerInterval as I


NS = 1_000_000_000


def bounds(*loads, start=0, width=2, n=2):
    channels = [PowerChannel(cap, starmap(I, rows)) for cap, rows in loads]
    return bound_power_variance(*channels, start_ns=start, window_ns=width, windows=n)


def packed(cap, a, b, watts, edges):
    """Cumulative W ns if this reading is spent as early or as late as possible."""
    energy = F(watts) * (b - a)

    def most(duration):
        if duration <= 0:
            return F(0)
        return energy if cap is None else min(energy, F(cap) * duration)

    return {
        tuple(most(t - a) for t in edges),
        tuple(energy - most(b - t) for t in edges),
    }


def split_every_edge(cap, watts):
    return cap, [(2*j - 1, 2*j + 1, w) for j, w in enumerate(watts)]


class OuterBoundsTests(unittest.TestCase):
    def check(self, *loads, start=0, width=2, n=2):
        r = bounds(*loads, start=start, width=width, n=n)
        self.assertEqual((r.start_ns, r.window_ns, r.windows), (start, width, n))

        # Each reading cuts at most one edge. Its two packings therefore
        # generate every split by interpolation. Enumerate tiny cases only.
        edges = range(start, start + (n + 1)*width, width)
        choices = [packed(cap, *row, edges) for cap, rows in loads for row in rows]
        paths = [tuple(sum(col)/width for col in zip(*parts, strict=True))
                 for parts in product(*choices)]
        bands = [(min(col), max(col)) for col in zip(*paths, strict=True)]
        traces = [tuple(b - a for a, b in pairwise(s)) for s in paths]
        totals = [sum(x) for x in traces]
        self.assertEqual((r.minimum_mean_w, r.maximum_mean_w), (min(totals)/n, max(totals)/n))
        self.assertEqual((r.minimum_energy_j, r.maximum_energy_j),
                         (min(totals)*width/NS, max(totals)*width/NS))
        self.assertEqual(r.maximum_peak_mean_w, max(map(max, traces)))
        self.assertEqual(r.maximum.variance_w2, max(map(pvariance, traces)))

        # Any consecutive run forces a peak at least as high as its least
        # average. Check that the strongest of these bounds is attainable.
        floor = max(min(s[j] - s[i] for s in paths)/(j - i)
                    for i, j in combinations(range(n + 1), 2))
        self.assertEqual(r.minimum_peak_mean_w, floor)
        reachable = bands[0][1]
        for lo, hi in bands[1:]:
            reachable = min(hi, reachable + floor)
            self.assertGreaterEqual(reachable, lo)

        for value in (r.minimum_mean_w, r.maximum_mean_w, r.minimum_energy_j,
                      r.maximum_energy_j, r.minimum_peak_mean_w, r.maximum_peak_mean_w):
            self.assertIs(type(value), F)
        for example in (r.minimum, r.maximum):
            x = example.window_means_w
            self.assertIsInstance(x, tuple)
            self.assertEqual(len(x), n)
            self.assertTrue(all(type(w) is F and w >= 0 for w in x))
            self.assertIs(type(example.before_j), F)
            self.assertIs(type(example.variance_w2), F)
            self.assertEqual(example.variance_w2, pvariance(x))
            path = accumulate(x, initial=example.before_j * NS / width)
            for j, (s, (lo, hi)) in enumerate(zip(path, bands, strict=True)):
                self.assertTrue(lo <= s <= hi, (j, s, lo, hi))

        # For a convex quadratic, no downhill direction to any corner
        # certifies the global minimum, even when both outer ends move.
        x = r.minimum.window_means_w
        mean = sum(x)/n
        for y in traces:
            slope = sum((a - mean)*(b - a) for a, b in zip(x, y, strict=True))
            self.assertGreaterEqual(slope, 0, (x, y))
        return r

    def test_different_means_and_two_strictly_interior_ends(self):
        # Windows (a, 0, 4, b) with a in [0, 5] and b in [0, 3].
        rows = [(-NS, NS, F(5, 2)), (NS, 2*NS, 0), (2*NS, 3*NS, 4), (3*NS, 5*NS, F(3, 2))]
        r = self.check((None, rows), width=NS, n=4)
        self.assertEqual((r.minimum.window_means_w, r.minimum.before_j), ((2, 0, 4, 2), 3))
        self.assertEqual((r.maximum.window_means_w, r.maximum.before_j), ((5, 0, 4, 0), 0))
        self.assertEqual((r.minimum.variance_w2, r.maximum.variance_w2), (2, F(83, 16)))

    def test_start_choice_changes_the_maximum(self):
        # Keeping only the greatest sum of squares would discard (0, 3).
        rows = [(-1, 2, F(2, 3)), (2, 3, 4), (3, 5, 1)]
        r = self.check((None, rows))
        self.assertEqual(r.maximum.window_means_w, (0, 3))
        self.assertEqual(r.maximum.before_j, F(2, NS))

    def test_flat_traces_can_have_different_peaks(self):
        # Flat at any level in [5/2, 3]. The least span mean is even lower.
        r = self.check(split_every_edge(None, (1, 2, 5, 4)), n=3)
        self.assertEqual(r.minimum.variance_w2, 0)
        self.assertEqual((r.minimum_mean_w, r.minimum_peak_mean_w), (F(7, 3), F(5, 2)))

    def test_peak_can_exceed_every_maximum_variance_peak(self):
        r = self.check(split_every_edge(None, (1, 3, 5, 4)), n=3)
        self.assertEqual(r.maximum.window_means_w, (0, 8, 0))
        self.assertEqual(r.maximum_peak_mean_w, 9)

    def test_fractional_peak_run_and_free_ends_in_both_directions(self):
        powers = (3, 1, 1, 5, 1, 2, 4)
        m, p = F(7, 3), F(5, 2)
        x = (m, 2, p, p, m, m)
        for readings, expected in ((powers, x), (powers[::-1], x[::-1])):
            r = self.check(split_every_edge(6, readings), n=6)
            self.assertEqual(r.minimum.window_means_w, expected)
            self.assertEqual(r.minimum.variance_w2, F(1, 36))

    def test_one_end_cut_with_and_without_a_ceiling(self):
        for rows in ([(-1, 3, F(3, 2)), (3, 6, 1)], [(0, 3, 1), (3, 7, F(3, 2))]):
            self.assertEqual(self.check((None, rows), width=3).minimum.variance_w2, 0)
            self.assertEqual(self.check((2, rows), width=3).minimum.variance_w2, F(1, 36))

    def test_asynchronous_meters_add_their_own_pre_span_energy(self):
        a = 3, [(-6, 0, F(5, 2)), (0, 4, 1), (4, 10, 2), (10, 14, F(5, 2))]
        b = None, [(-4, 1, 1), (1, 6, 0), (6, 9, F(1, 2)), (9, 15, 1)]
        for loads in ((a, b), (b, a)):
            self.check(*loads, start=-3, width=5, n=3)

    def test_saturation_fixes_nonzero_before_even_with_long_overhangs(self):
        a = 2, [(-20, 4, 2), (4, 24, 2)]
        b = None, [(-5, 4, 0), (4, 9, 0)]
        r = self.check(a, b, start=1, width=3)
        self.assertEqual(r.minimum.before_j, F(42, NS))
        self.assertEqual(r.minimum.window_means_w, (2, 2))
        self.assertEqual(r.minimum, r.maximum)

    def test_almost_saturated_edge_still_has_nonzero_width(self):
        d = F(1, 2**60)
        w = 2 - d/2
        r = self.check((2, [(-2, 2, w), (2, 4, w)]))
        self.assertEqual(r.minimum.before_j, (4 - d)/NS)
        self.assertEqual((r.minimum.variance_w2, r.maximum.variance_w2), (0, d*d/16))

    def test_guide_example(self):
        ms = 1_000_000

        def samples(first, step, means):
            return [((first + j*step)*ms, (first + (j+1)*step)*ms, w)
                    for j, w in enumerate(means)]

        a = 10, samples(-200, 1000, [4, 2, 8, 3, 5])
        b = None, samples(-1000, 2000, [1, 0, 3])
        r = self.check(a, b, width=NS, n=4)
        self.assertEqual((r.minimum_energy_j, r.maximum_energy_j), (15, 27))
        self.assertEqual((r.minimum_mean_w, r.maximum_mean_w), (F(15, 4), F(27, 4)))
        self.assertEqual((r.minimum_peak_mean_w, r.maximum_peak_mean_w), (6, 11))
        self.assertEqual((r.minimum.variance_w2, r.maximum.variance_w2), (F(1, 2), F(299, 16)))
        self.assertEqual(r.minimum.window_means_w, (5, 4, 6, 5))
        self.assertEqual(r.maximum.window_means_w, (8, 0, 10, 1))
        self.assertEqual((r.minimum.before_j, r.maximum.before_j), (1, 0))

    def test_one_constraint_can_force_multiple_corners_on_either_side(self):
        # The 30 W reading is shared between two windows. The least peak
        # forces 15 W in both, and each side has several changes of slope.
        load = split_every_edge(None, [1, 2, 4, 8, 16, 1, 30, 1, 16, 8, 4, 2, 1])
        r = bounds(load, n=12)
        half = (3, 4, 8, F(17, 2), F(17, 2), 15)
        self.assertEqual(r.minimum.window_means_w, half + half[::-1])
        self.assertEqual(r.minimum.variance_w2, F(271, 18))
        self.assertEqual(r.minimum_peak_mean_w, 15)

    def test_small_exhaustive_streams(self):
        for cap, powers in product((None, 3), product((0, 1, 3), repeat=4)):
            with self.subTest(cap=cap, powers=powers):
                self.check(split_every_edge(cap, powers), n=3)

    def test_coverage_is_required_for_each_meter_without_padding(self):
        good = None, [(-1, 2, 1), (2, 5, 1)]
        for rows in (
            [(1, 2, 1), (2, 5, 1)], [(-1, 2, 1), (2, 3, 1)],
            [(-1, 1, 1), (2, 5, 1)], [(-1, 2, 1), (1, 4, 1)],
            [(-1, 0, 1), (0, 2, 1), (2, 5, 1)], [(-1, 2, 1), (2, 4, 1), (4, 5, 1)],
            [(-3, -1, 1), *good[1]], [*good[1], (5, 6, 1)],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                bounds(good, (None, rows))

    def test_outer_edges_count_even_for_zero_energy(self):
        for rows in ([(-1, 3, 0), (3, 4, 0)], [(0, 1, 0), (1, 5, 0)],
                     [(-1, 4, 0)], [(0, 5, 0)], [(-1, 5, 0)]):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, "multiple"):
                bounds((0, rows))

    def test_double_cut_at_end_is_reported_before_any_later_reading(self):
        # The second interval crosses 2 and 4 ns. Counting the next
        # reading toward this span could raise the peak from 2 to 5/2 W.
        def readings():
            yield 0, 1, 0
            yield 1, 5, 1
            self.fail("read past the first invalid interval")

        with self.assertRaisesRegex(ValueError, "channel 0 record 2 crosses multiple"):
            bounds((None, readings()))
        with self.assertRaisesRegex(ValueError, "channel 1 record 3 exceeds"):
            bounds((None, [(0, 4, 1)]), (1, [(0, 1, 1), (1, 2, 1), (2, 4, 2)]))

    def test_validate_both_overhanging_means(self):
        for w in (True, -1, F(2) + F(1, 2**60)):
            for left, right in ((w, 1), (1, w)):
                with self.subTest(left=left, right=right), self.assertRaises(ValueError):
                    bounds((2, [(-1, 2, left), (2, 5, right)]))

    def test_bad_grid_and_endpoints_with_otherwise_complete_coverage(self):
        # Interpreting True as one would otherwise give a valid grid or reading.
        for width, rows in ((True, [(0, 2, 1)]), (1, [(0, True, 1), (1, 2, 1)]),
                            (2, [(0, 1, 1), (1, 0, 1), (0, 2, 1), (2, 4, 1)])):
            with self.subTest(width=width, rows=rows), self.assertRaises(ValueError):
                bounds((None, rows), width=width)

    def test_late_jump_forces_peak_after_two_uncertain_edges(self):
        # Cumulative levels 0, [0,1], [1,3], 8 force at least 5 W at the end.
        rows = [(-1, 1, 0), (1, 3, 1), (3, 5, 2), (5, 6, 10)]
        r = bounds((None, rows), n=3)
        self.assertEqual(r.minimum_peak_mean_w, 5)
        self.assertEqual(r.minimum.window_means_w, (1, 2, 5))

    def test_sub_float_bends_in_both_directions(self):
        d = F(1, 2**60)
        for last in (1 - d, 1 + d):
            rows = [(-1, 1, 3), (1, 2, 1), (2, 3, last)]
            r = bounds((3, rows), width=1, n=3)
            self.assertEqual(r.minimum.window_means_w, (3, 1, last))
            self.assertEqual(r.minimum, r.maximum)

    def test_fractional_ceiling_and_nearly_tied_terminal_choices(self):
        # The second window ranges from zero to 3/2 W. Its high end wins
        # by less than one binary64 step in the two variances.
        d = F(1, 2**60)
        first = F(3, 4) - d
        r = bounds((F(3, 2), [(0, 2, first), (2, 6, F(3, 4))]))
        self.assertEqual(r.maximum.window_means_w, (first, F(3, 2)))
        self.assertEqual(r.maximum.variance_w2, (F(3, 4) + d)**2 / 4)

    def test_each_meter_overhangs_a_different_end(self):
        # First window in [3,5], second in [1,3], independently.
        a = 2, [(-2, 2, 1), (2, 4, 1)]
        b = None, [(0, 2, 3), (2, 6, 1)]
        for loads in ((a, b), (b, a)):
            r = bounds(*loads)
            self.assertEqual((r.minimum_mean_w, r.maximum_mean_w), (2, 4))
            self.assertEqual(r.minimum.window_means_w, (3, 3))
            self.assertEqual(r.maximum.window_means_w, (5, 1))


if __name__ == "__main__":
    unittest.main()
