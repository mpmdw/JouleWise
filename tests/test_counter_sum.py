"""Examples and independent checks of total power across cumulative counters."""

import unittest
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction as F
from itertools import pairwise, product
from unittest.mock import patch

from joulewise.counter_budget import CounterLimits
from joulewise.counter_floor import minimum_counter_power
from joulewise.counter_sum import (
    CounterSeries, CounterSumFloor, _history, _verify, minimum_total_counter_power,
)


SECOND = 1_000_000_000


def stream(name, *values, width=SECOND, start=0, clock="clock"):
    def reading(i, value):
        a, b = value if isinstance(value, tuple) else (value, value)
        return CounterLimits(start + i * width, a, b, scope=name)
    return CounterSeries((reading(i, x) for i, x in enumerate(values)), clock=clock)


def solve(*series, n=2, width=SECOND, start=0):
    return minimum_total_counter_power(iter(series), start_ns=start, window_ns=width, windows=n)


class Examples(unittest.TestCase):
    def test_individual_variation_can_cancel(self):
        a = stream("A", 0, 0, 8)
        b = stream("B", 5, 13, 13)
        for s in a, b:
            self.assertEqual(minimum_counter_power(s.readings).minimum_variance_w2, 16)
        result = solve(a, b)
        self.assertEqual(result.window_means_w, (8, 8))
        self.assertEqual(result.minimum_variance_w2, 0)
        self.assertEqual(result.minimum_peak_mean_w, 8)

    def test_relaxing_to_one_counter_would_require_a_decrease(self):
        a = stream("A", 5, 7, 8, 12, 13)
        b = stream("B", *[(0, 1)] * 5)
        relaxed = stream("total", *((r.low_j, r.high_j + 1) for r in a.readings))
        one = minimum_counter_power(relaxed.readings)
        self.assertEqual((one.minimum_variance_w2, one.minimum_peak_mean_w), (F(3, 16), 3))
        self.assertEqual(one.window_means_w, (2, 2, 3, 2))
        both = solve(a, b, n=4)
        self.assertEqual(both.window_means_w, (2, F(3, 2), 4, F(3, 2)))
        self.assertEqual(both.minimum_variance_w2, F(17, 16))
        self.assertEqual(both.minimum_peak_mean_w, 4)
        self.assertEqual(both.peak_span, (2, 3))
        self.assertEqual(both.edge_j[1], (0, 0, F(1, 2), F(1, 2), 1))

    def test_separated_peaks_preserve_the_intervening_energy(self):
        # The second counter has no readings between its equal endpoints.
        # Removing both peaks must leave the original increments in the gap.
        for readings, expected, variance in (
            ((0, 2, 2, 3, 5), (2, 0, 1, 2), F(11, 16)),
            ((0, 4, 5, 5, 9, 11), (4, 1, 0, 4, 2), F(64, 25)),
        ):
            with self.subTest(readings=readings):
                n = len(expected)
                idle = stream("B", 0, 0, width=n * SECOND)
                result = solve(stream("A", *readings), idle, n=n)
                self.assertEqual(result.window_means_w, expected)
                self.assertEqual(result.minimum_variance_w2, variance)
                self.assertEqual(result.minimum_peak_mean_w, max(expected))
                self.assertEqual(result.edge_j, (readings, (0,) * (n + 1)))

    def test_a_flat_run_can_extend_to_the_last_edge(self):
        # Lowering the final reading on its own would run counter A backward.
        with self.subTest(side="prefix"):
            a = stream("A", 0, (0, 1), width=2 * SECOND)
            b = stream("B", 0, 0, 2)
            prefix = solve(a, b)
            self.assertEqual(prefix.edge_j[0], (0, 1, 1))
            self.assertEqual(prefix.window_means_w, (1, 2))
            self.assertEqual(prefix.minimum_variance_w2, F(1, 4))
            self.assertEqual(prefix.minimum_peak_mean_w, 2)

        with self.subTest(side="suffix"):
            a = stream("A", 0, 0, (2, 5), (2, 5))
            b = stream("B", 0, 0, 0, 3)
            suffix = solve(a, b, n=3)
            self.assertEqual(suffix.edge_j[0], (0, 0, 2, 2))
            self.assertEqual(suffix.window_means_w, (0, 2, 3))
            self.assertEqual(suffix.minimum_variance_w2, F(14, 9))
            self.assertEqual(suffix.minimum_peak_mean_w, 3)

    def test_first_flat_uses_full_allowance(self):
        a = stream("A", 5, 7, 8, 12, 13)
        for width, flat in ((F(799, 100), False), (8, True), (80, True)):
            result = solve(a, stream("B", *[(0, width)] * 5), n=4)
            self.assertEqual(result.minimum_variance_w2 == 0, flat)
            self.assertEqual(result.minimum_peak_mean_w, 4)
            if flat:
                self.assertEqual(result.window_means_w, (4,) * 4)

    def test_one_window(self):
        a = stream("A", (4, 9), (5, 14))
        b = stream("B", (2, 3), (5, 6))
        r = solve(a, b, n=1)
        self.assertEqual((r.minimum_variance_w2, r.minimum_peak_mean_w), (0, 2))
        self.assertEqual(r.peak_span, (0, 1))
        self.assertEqual(r.edge_j[0][0], r.edge_j[0][1])

    def test_smallest_of_many_flat_solutions(self):
        a = stream("A", 0, (0, 10), (2, 10))
        b = stream("B", (0, 4), (1, 9), (1, 16))
        result = solve(a, b)
        self.assertEqual(result.window_means_w, (1, 1))
        self.assertEqual(result.peak_span, (0, 2))
        self.assertEqual(result.minimum_peak_mean_w, 1)
        self.assertEqual(result.minimum_variance_w2, 0)

    def test_zero_is_possible(self):
        s = [stream(str(i), (3, 6), (1, 4), (4, 8)) for i in range(3)]
        result = solve(*s)
        self.assertEqual(result.window_means_w, (0, 0))
        self.assertEqual(result.edge_j, ((4, 4, 4),) * 3)
        self.assertEqual(result.minimum_peak_mean_w, 0)
        self.assertEqual(result.minimum_variance_w2, 0)

    def test_interior_and_exterior_readings(self):
        # Each meter reports on its own grid. The common grid runs from -5 to +5.
        a = stream("A", 1, 2, 8, 9, 10, 11, 12, width=2, start=-6)
        b = stream("B", 3, 3, 4, 4, 5, 5, width=3, start=-7)
        r = solve(a, b, width=5, start=-5)
        self.assertEqual(r.counter_j, ((1, 2, 8, 9, 10, 11, 12), (3, 3, 4, 4, 5, 5)))
        self.assertEqual(r.edge_j, ((2, 9, 12), (3, 4, 5)))
        self.assertEqual(r.window_means_w, (8 * 200_000_000, 4 * 200_000_000))
        self.assertEqual(r.minimum_variance_w2, 4 * 200_000_000**2)
        self.assertEqual(r.minimum_peak_mean_w, 8 * 200_000_000)

    def test_exterior_limits_constrain_the_witness(self):
        a = stream("A", 10, (0, 12), (0, 20), (14, 30), 14)
        b = stream("B", 0, 0, 0)
        r = solve(a, b, n=1, start=SECOND, width=SECOND)
        self.assertEqual(r.minimum_peak_mean_w, 0)
        self.assertGreaterEqual(r.edge_j[0][0], 10)
        self.assertLessEqual(r.edge_j[0][-1], 14)
        self.assertEqual(r.counter_j[0][1:3], r.edge_j[0])

    def test_exterior_limits_can_remove_a_flat_solution(self):
        # The two observations outside the grid limit the available rise to 1 J.
        a = stream("A", 0, 4, 4)
        b = stream("B", 10, (0, 20), (0, 20), (0, 20), 11, start=-SECOND)
        tight = solve(a, b)
        loose = solve(a, replace(b, readings=b.readings[1:4]))
        self.assertEqual(tight.window_means_w, (4, 1))
        self.assertEqual(loose.window_means_w, (4, 4))
        self.assertEqual(tight.minimum_variance_w2, F(9, 4))

    def test_fractional_unit_scaling_and_offset(self):
        for width in (1, 7, 3 * SECOND, 7 * SECOND // 2):
            start = -(10**26)
            k = F(5, 17)
            a = stream("A", 10**18, 10**18 + k, 10**18 + k, width=width, start=start)
            b = stream("B", 1, 1, 1, width=width, start=start)
            r = solve(a, b, start=start, width=width)
            peak = k * SECOND / width
            self.assertEqual(r.window_means_w, (peak, 0))
            self.assertEqual(r.minimum_variance_w2, peak**2 / 4)
            self.assertEqual(r.minimum_peak_mean_w, peak)
            for value in (*r.window_means_w, r.minimum_variance_w2, r.minimum_peak_mean_w,
                          *r.counter_j[0], *r.edge_j[1]):
                self.assertIs(type(value), F)

    def test_late_peak_in_flat_solution(self):
        n = 256
        fixed = stream("base", *([0] * n), 3)
        other = [stream(str(i), *[(0, 200)] * (n + 1)) for i in range(6)]
        r = solve(*other, fixed, n=n)
        self.assertEqual(r.window_means_w, (3,) * n)
        self.assertEqual(r.peak_span, (n - 1, n))
        self.assertEqual(solve(fixed, *other, n=n).window_means_w, r.window_means_w)

    def test_immutable_records(self):
        a, b = stream("a", 0, 0, 4), stream("b", 0, 0, 0)
        inputs = [a, b]
        r = CounterSumFloor(inputs, start_ns=0, window_ns=SECOND, windows=2)
        inputs.clear()
        self.assertEqual(r.series, (a, b))
        self.assertEqual(r, solve(a, b))
        with self.assertRaises(FrozenInstanceError):
            r.windows = 0
        with self.assertRaises(FrozenInstanceError):
            a.clock = "later"
        self.assertEqual(replace(r, windows=1).window_means_w, (0,))
        self.assertEqual(replace(r, window_ns=2 * SECOND, windows=1).window_means_w, (2,))
        with self.assertRaises((TypeError, ValueError)):
            replace(r, minimum_variance_w2=F())


class InvalidInputs(unittest.TestCase):
    def setUp(self):
        self.a = stream("A", 0, 2, 3)
        self.b = stream("B", 0, 1, 4)

    def test_series_roster(self):
        for rows in ((), (self.a,), (self.a, self.a), (self.a, self.b, self.a),
                     (self.a, self.b, self.b),
                     (self.a, self.b.readings), (None, self.a)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                solve(*rows)

    def test_scopes_use_exact_labels_not_series_identity(self):
        also_a = stream("A", 1, 4, 8)
        for i, rows in enumerate(((self.a, also_a), (self.a, self.b, also_a)), 1):
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, f"series {i}.*scope"):
                solve(*rows)
        result = solve(self.a, stream("a", 1, 2, 3), stream("A ", 3, 4, 5))
        self.assertEqual(result.window_means_w, (4, 3))

    def test_input_types_and_positions(self):
        class DerivedSeries(CounterSeries):
            pass

        other = DerivedSeries(stream("C", 0, 1, 3).readings, clock="clock")
        for i in range(3):
            rows = [self.a, self.b]
            rows.insert(i, other)
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, f"index {i}"):
                solve(*rows)

    def test_clock(self):
        for clock in (None, "", " \t", True, b"a", 1):
            with self.assertRaisesRegex(ValueError, "clock"):
                replace(self.b, clock=clock)
        for clock in ("Clock", "z", "clock "):
            with self.assertRaisesRegex(ValueError, "clock"):
                solve(self.a, replace(self.b, clock=clock))

        for clock in ("Clock", "late", "clock "):
            with self.subTest(clock=clock), self.assertRaisesRegex(ValueError, "series 2.*clock"):
                solve(self.a, self.b, stream("C", 0, 1, 2, clock=clock))

    def test_scope_and_order(self):
        rows = self.a.readings
        for changed in ([], rows[:1], [rows[0], None], rows[::-1], [rows[0], *rows],
                        [rows[0], self.b.readings[1], rows[2]], [*rows[:2], self.b.readings[2]]):
            with self.assertRaises(ValueError):
                CounterSeries(changed, clock="clock")

    def test_contradiction_off_grid(self):
        for values in ((3, (0, 5), 2), (3, 2, 4, 5, 6), (0, 1, 4, 3, 5), (0, 1, 2, 4, 3)):
            with self.assertRaisesRegex(ValueError, "nondecreasing"):
                stream("A", *values)

    def test_bad_grid(self):
        for x in (1., True, False, F(1), "2", None):
            with self.assertRaisesRegex(ValueError, "start_ns"):
                solve(self.a, self.b, start=x)
        for x in (0, -1, 1., True, F(1), "2", None):
            with self.assertRaisesRegex(ValueError, "windows"):
                solve(self.a, self.b, n=x)
            with self.assertRaisesRegex(ValueError, "window_ns"):
                solve(self.a, self.b, width=x)

    def test_invalid_parameters_do_not_consume_inputs(self):
        class Label(str):
            pass

        class Count(int):
            pass

        def unread():
            self.fail("attempted to read before validating arguments")
            yield

        for clock in ("", Label("clock")):
            with self.assertRaisesRegex(ValueError, "clock"):
                CounterSeries(unread(), clock=clock)
        for key in ("start_ns", "window_ns", "windows"):
            for x in (None, Count(1)):
                params = dict(start_ns=0, window_ns=SECOND, windows=2)
                params[key] = x
                with self.subTest(key=key, x=x), self.assertRaisesRegex(ValueError, key):
                    minimum_total_counter_power(unread(), **params)

    def test_each_stream_brackets_whole_grid_before_allocation(self):
        for offset in (1, -1):
            short = stream("B", 0, 1, 2, start=offset)
            for i, pair in enumerate(((short, self.a), (self.a, short))):
                with self.subTest(i=i, offset=offset), self.assertRaisesRegex(
                        ValueError, f"series {i}.*bracket"):
                    solve(*pair)
        huge = stream("X", 0, 1, width=10**40)
        with patch("joulewise.counter_sum._edge_bands", side_effect=AssertionError):
            for i, pair in enumerate(((self.b, huge), (huge, self.b))):
                with self.assertRaisesRegex(ValueError, f"series {i}.*bracket"):
                    solve(*pair, n=10**40, width=1)


def _raw_cost(readings, grid, prices):
    """Small independent oracle over the original times, including off-grid rows.

    Linear cost has a minimizing vertex. Each constant block of a vertex
    must touch an observation limit or it could move a little in both
    directions. Enumerate only these levels and keep the cheapest prefix.
    """
    limits = {r.at_ns: (r.low_j, r.high_j) for r in readings}
    levels = sorted({x for pair in limits.values() for x in pair})
    cost = {levels[0]: F()}
    weight = dict(zip(grid, (p - q for p, q in pairwise((0, *prices, 0))), strict=True))
    for time in sorted(set(grid) | limits.keys()):
        lo, hi = limits.get(time, (levels[0], levels[-1]))
        cost = {
            v: min(c for u, c in cost.items() if u <= v) + weight.get(time, 0) * v
            for v in levels if lo <= v <= hi and min(cost) <= v
        }
    return min(cost.values())


class IndependentChecks(unittest.TestCase):
    def check_history(self, result):
        n = result.windows
        times = [result.start_ns + i * result.window_ns for i in range(n + 1)]
        counters = [stream.readings for stream in result.series]
        gains = [F()] * n
        for rows, edges, observations in zip(counters, result.edge_j, result.counter_j,
                                               strict=True):
            history = dict(zip(times, edges, strict=True))
            for row, value in zip(rows, observations, strict=True):
                self.assertLessEqual(row.low_j, value)
                self.assertLessEqual(value, row.high_j)
                self.assertEqual(history.setdefault(row.at_ns, value), value)
            self.assertTrue(all(history[a] <= history[b] for a, b in pairwise(sorted(history))))
            gains = [v + b - a for v, (a, b) in zip(gains, pairwise(edges), strict=True)]

        means = tuple(gain * SECOND / result.window_ns for gain in gains)
        self.assertEqual(result.window_means_w, means)
        mean = sum(means) / n
        self.assertEqual(result.minimum_variance_w2, sum(v*v for v in means) / n - mean**2)
        self.assertEqual(result.minimum_peak_mean_w, max(means))

        # The centered loads are the gradient of variance up to a positive
        # constant. Their dot product must already be minimal on each meter.
        prices = [w - mean for w in means]
        best = sum(_raw_cost(meter, times, prices) for meter in counters)
        self.assertEqual(best, sum(p * g for p, g in zip(prices, gains, strict=True)))
        i, j = result.peak_span
        self.assertTrue(0 <= i < j <= n)
        forced = sum(max(F(), max(r.low_j for r in meter if r.at_ns <= times[j])
                         - min(r.high_j for r in meter if r.at_ns >= times[i]))
                     for meter in counters)
        self.assertEqual(forced, max(gains) * (j - i))

    def test_asynchronous_meters_against_raw_oracle(self):
        for x, y, z in product(range(4), repeat=3):
            a = stream("a", 0, (0, x), (x, x + 1), (x, x + 3), width=5, start=-1)
            b = stream("b", (0, 2), (F(y, 3), 3), y + 1, width=8, start=-4)
            c = stream("c", 1, (1, 1 + z), 1 + z, (1, 6), 6, width=3)
            with self.subTest(x=x, y=y, z=z):
                self.check_history(solve(a, b, c, n=3, width=4))

    def test_running_limits_before_between_and_after_edges(self):
        a = stream("A", 2, (0, 3), 2, 4, (2, 4), 4, (0, 10), (0, 10), (0, 10),
                   width=2, start=-1)
        b = stream("B", 0, 4, 4, width=6, start=2)
        result = solve(a, b, width=6, start=2)
        self.assertEqual(result.start_ns, 2)
        self.assertEqual(result.edge_j[0], (2, 4, 10))
        self.check_history(result)

    def test_two_separate_overloads(self):
        a = stream("A", 0, 4, 4, 8, 8)
        b = stream("B", 0, 0, 0, 0, 0)
        result = solve(a, b, n=4)
        self.assertEqual(result.window_means_w, (4, 0, 4, 0))
        self.check_history(result)

    def test_disjoint_gaps_share_one_allowance(self):
        # The middle spike splits the grid. Only 2 J in total are free
        # to raise the two outer windows, even after that split.
        a = stream("A", 0, 0, 5, 5)
        b = stream("B", 0, (0, 2), (0, 2), 2)
        result = solve(a, b, n=3)
        self.assertEqual(result.window_means_w, (1, 5, 1))
        self.assertEqual(result.edge_j[1], (0, 1, 1, 2))
        self.check_history(result)

    def test_split_meter_and_reversed_time(self):
        # A pair of scaled copies spans exactly the original convex set
        # of histories. Reversing time and complementing energy flips
        # the order of the increments without changing either optimum.
        a = stream("A", (1, 2), (0, 4), (9, 11), (6, 12), 14, (15, 22))
        b = stream("B", 1, (0, 3), (1, 6), 3, (3, 6), 5)
        base = solve(a, b, n=5)
        self.assertGreater(base.minimum_variance_w2, 0)
        self.check_history(base)
        pieces = [stream(str(w), *((r.low_j*w, r.high_j*w) for r in a.readings))
                  for w in (F(2, 7), F(5, 7))]
        for order in ((b, *pieces), (*reversed(pieces), b)):
            result = solve(*order, n=5)
            self.assertEqual(result.window_means_w, base.window_means_w)
            self.check_history(result)
        reverse = [stream(s.readings[0].scope,
                          *((50 - r.high_j, 50 - r.low_j) for r in reversed(s.readings)))
                   for s in (b, a)]
        result = solve(*reverse, n=5)
        self.assertEqual(result.window_means_w, base.window_means_w[::-1])
        self.assertEqual(result.minimum_variance_w2, base.minimum_variance_w2)
        self.check_history(result)

    def test_tied_deadlines_and_optional_initial_energy(self):
        a = stream("A", (0, 2), (1, 2), 4, 4)
        b = stream("B", (1, 3), (1, 3), 5, 5)
        c = stream("C", (2, 7), (2, 8), (4, 8), (7, 9))
        for order in ((a, b, c), (c, b, a), (b, a, c)):
            result = solve(*order, n=3)
            # A and B have to contribute 4 J together in window two.
            # They can rise by the same amount beforehand. C can supply
            # all of window three by starting at 4 J and ending at 8 J.
            self.assertEqual(result.window_means_w, (4, 4, 4))
            self.check_history(result)

    def test_different_denominators_and_many_levels(self):
        a = stream("A", *(F(i, i + 97) for i in range(128)))
        b = stream("B", *(F(i**2, 101) for i in range(128)))
        result = solve(a, b, n=127)
        self.assertEqual(result.edge_j, result.counter_j)
        self.assertEqual(result.minimum_peak_mean_w, F(253, 101) + F(97, 223 * 224))
        self.assertEqual(result.peak_span, (126, 127))


class CertificateFailures(unittest.TestCase):
    def setUp(self):
        self.a = stream("A", 0, (0, 4), (0, 4), 4)
        self.b = stream("B", 0, 0, 0, 0)
        self.fixed = (F(),) * 4

    def reject(self, message, loads, path, span=(0, 3)):
        witness = (tuple(map(F, loads)), (tuple(map(F, path)), self.fixed), span)
        with patch("joulewise.counter_sum.solve_levels", return_value=witness):
            with self.assertRaisesRegex(ArithmeticError, message):
                solve(self.a, self.b, n=3)

    def test_feasible_costlier_history_with_right_peak(self):
        # A forced first-bin spike on B fixes the peak. Moving A's two
        # unequal loads closer together still improves variance.
        b = stream("B", 0, 9, 9, 9)
        for path, message in (((0, 0, 4, 4), "prefix"), ((0, 0, 0, 4), "suffix")):
            gains = [y - x for x, y in pairwise(path)]
            gains[0] += 9
            result = (tuple(map(F, gains)), (tuple(map(F, path)), (F(),) + (F(9),) * 3),
                      (0, 1))
            with patch("joulewise.counter_sum.solve_levels", return_value=result):
                with self.assertRaisesRegex(ArithmeticError, message):
                    solve(self.a, b, n=3)
            loads, paths, span = result
            swapped = (loads, paths[::-1], span)
            with patch("joulewise.counter_sum.solve_levels", return_value=swapped):
                with self.assertRaisesRegex(ArithmeticError, message):
                    solve(b, self.a, n=3)

    def test_rejects_equal_price_at_one_edge_but_not_across_plateau(self):
        b = stream("B", 0, 0, 2, 2)
        for band, mid, message in (((0, 2), 2, "prefix"), ((1, 3), 1, "suffix")):
            a = stream("A", 0, band, band, 3)
            loads = tuple(map(F, (mid, 2, 3 - mid)))
            paths = (tuple(map(F, (0, mid, mid, 3))), (F(), F(), F(2), F(2)))
            with patch("joulewise.counter_sum.solve_levels", return_value=(loads, paths, (1, 2))):
                with self.assertRaisesRegex(ArithmeticError, message):
                    solve(a, b, n=3)

    def test_free_endpoint_must_use_centered_prices(self):
        for raw, chosen, spike in ((((0, 1), 1, 1), 1, 0), ((0, 0, (0, 1)), 0, 2)):
            a = stream("A", *raw)
            b = stream("B", 0, spike, 2)
            paths = ((F(chosen),) * 3, (F(), F(spike), F(2)))
            loads = (F(spike), F(2 - spike))
            span = (0, 1) if spike else (1, 2)
            with patch("joulewise.counter_sum.solve_levels", return_value=(loads, paths, span)):
                with self.assertRaisesRegex(ArithmeticError, "prefix|suffix"):
                    solve(a, b)

    def test_constant_but_not_the_lowest_peak(self):
        self.a = stream("A", 0, (0, 3), (0, 3), (0, 3))
        self.reject("certify the peak", (1, 1, 1), (0, 1, 2, 3))

    def test_interval_only_certifies_a_smaller_local_peak(self):
        a = stream("A", 0, 1, 3)
        b = stream("B", 0, 0, 0)
        result = ((F(1), F(2)), ((F(), F(1), F(3)), (F(),) * 3), (0, 1))
        with patch("joulewise.counter_sum.solve_levels", return_value=result):
            with self.assertRaisesRegex(ArithmeticError, "certify the peak"):
                solve(a, b)

    def test_certificate_rejects_each_side_before_restoring_observations(self):
        # These witnesses balance and the first window certifies the peak.
        # Only one side of A's limits can reject each at the edge check.
        paths = ((F(), F(), F(2)), (F(), F(2), F(2)))
        for fixed in ((F(1), F(1), F(2)), (F(), F(), F(1))):
            bands = ((fixed, fixed), (paths[1], paths[1]))
            with self.assertRaises(ArithmeticError):
                _verify(bands, 2, (F(2), F(2)), paths, (0, 1))

    def test_bad_paths_and_totals(self):
        self.reject("grid limits", (0, 1, 2), (0, 0, 1, 3))
        self.reject("grid limits", (0, 1, 4), (0, 0, 1, 5))
        self.reject("decreasing", (1, 1, 2), (0, 2, 1, 4))
        self.reject("add up", (2, 2, 2), (0, 0, 2, 4))
        self.reject("energy vector", (1, -1, 4), (0, 2, 2, 4))
        for span in ((-1, 2), (1, 1), (0, 4), (False, 1), [0, 3], (0,)):
            with self.subTest(span=span):
                self.reject("peak interval", (2, 2, 2), (0, 0, 2, 4), span=span)

    def test_invalid_extension_at_an_intermediate_reading(self):
        # Exercise both guards independently of upstream certificate checks.
        rows = stream("A", 1, 2, 4).readings
        for path in ((F(3), F(4)), (F(1), F(1))):
            with self.assertRaisesRegex(ArithmeticError, "extend"):
                _history(rows[1:2], path, 0, 2 * SECOND)

    def test_peak_indices_must_be_plain_integers(self):
        class Index(int):
            pass

        # Use a valid single-window optimum so only the index type can fail.
        path = (F(), F(1))
        bands = ((path, path), (path, path))
        _verify(bands, 1, (F(2),), (path, path), (0, 1))
        for end in (True, Index(1)):
            with self.assertRaisesRegex(ArithmeticError, "peak interval"):
                _verify(bands, 1, (F(2),), (path, path), (0, end))

    def test_wrong_shape_type_or_count(self):
        class OtherFraction(F):
            pass

        value = F(4, 3)
        valid = (F(), value, 2 * value, 3 * value)
        mutable = ((value,) * 3, (valid, self.fixed), [0, 3])
        with patch("joulewise.counter_sum.solve_levels", return_value=mutable):
            with self.assertRaises(ArithmeticError):
                solve(self.a, self.b, n=3)
        for loads, paths in (
            ([value] * 3, (valid, self.fixed)),
            ((value,) * 3, [valid, self.fixed]),
            ((OtherFraction(4, 3),) * 3, (valid, self.fixed)),
            ((value,) * 3, (valid, (OtherFraction(),) * 4)),
            ((value,) * 2, (valid, self.fixed)),
            ((value,) * 3, (valid,)),
            ((value,) * 3, (valid[:-1], self.fixed)),
            ((value,) * 3, (valid, (0.,) * 4)),
            ((value,) * 3, (valid, list(self.fixed))),
            ((float(value),) * 3, (valid, self.fixed)),
        ):
            with self.subTest(loads=loads, paths=paths):
                with patch("joulewise.counter_sum.solve_levels", return_value=(loads, paths, (0, 3))):
                    with self.assertRaises(ArithmeticError):
                        solve(self.a, self.b, n=3)
