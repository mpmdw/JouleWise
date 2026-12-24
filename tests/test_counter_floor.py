"""Synthetic single-counter bounds on equal-duration window means."""

import unittest
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise, product

from joulewise.counter_budget import CounterLimits
from joulewise.counter_floor import CounterFloor, minimum_counter_power


SECOND = 1_000_000_000
SCOPE = "inlet A, common clock"
OTHER_SCOPES = ("inlet A, auxiliary clock", "inlet B, common clock", SCOPE.lower(), "other inlet")


def readings(bands, width=SECOND, start=0):
    return [CounterLimits(start + i * width, lo, hi, scope=SCOPE)
            for i, (lo, hi) in enumerate(bands)]


class CounterFloorTests(unittest.TestCase):
    def check_witness(self, rows):
        result = minimum_counter_power(iter(rows))
        self.assertEqual(result.readings, tuple(rows))
        self.assertEqual(result.start_ns, rows[0].at_ns)
        self.assertEqual(result.windows, len(rows) - 1)
        self.assertEqual(result.window_ns, rows[1].at_ns - rows[0].at_ns)
        self.assertEqual(result.edge_j, result.counter_j)
        path = result.counter_j
        self.assertIs(type(path), tuple)
        for row, value in zip(rows, path, strict=True):
            self.assertIs(type(value), Fraction)
            self.assertLessEqual(row.low_j, value)
            self.assertLessEqual(value, row.high_j)
        watts = result.window_means_w
        self.assertIs(type(watts), tuple)
        for (a, b), (left, right), power in zip(pairwise(path), pairwise(rows), watts, strict=True):
            self.assertIs(type(power), Fraction)
            self.assertGreaterEqual(b, a)
            self.assertEqual((b - a) * SECOND, power * (right.at_ns - left.at_ns))
        n = len(watts)
        variance = sum(w * w for w in watts) / n - (sum(watts) / n) ** 2
        self.assertIs(type(result.minimum_variance_w2), Fraction)
        self.assertEqual(result.minimum_variance_w2, variance)
        self.assertIs(type(result.minimum_peak_mean_w), Fraction)
        self.assertEqual(result.minimum_peak_mean_w, max(watts))
        return result

    def test_one_window_has_zero_variance_and_a_forced_peak(self):
        result = self.check_witness(readings([(1, 3), (8, 10)], width=2_500_000_000))
        self.assertEqual(result.minimum_variance_w2, 0)
        self.assertEqual(result.minimum_peak_mean_w, 2)

    def test_overlapping_bands_allow_standing_still(self):
        for bands in ([(0, 1)] * 3, [(0, 99)] * 3, [(2, 10), (3, 6), (1, 5)]):
            with self.subTest(bands=bands):
                result = self.check_witness(readings(bands))
                self.assertEqual(result.window_means_w, (0, 0))

    def test_common_intersection_is_one_point(self):
        result = self.check_witness(readings([(5, 9), (1, 5), (2, 8)]))
        self.assertEqual(result.counter_j, (5, 5, 5))

    def test_choose_least_peak_among_flat_profiles(self):
        for middle, peak in (((1, 4), Fraction(1, 2)), ((3, 5), 1)):
            with self.subTest(middle=middle):
                result = self.check_witness(readings([(0, 2), middle, (3, 5)]))
                self.assertEqual(result.window_means_w, (peak, peak))

    def test_only_one_flat_profile_fits(self):
        result = self.check_witness(readings([(0, 1), (4, 5), (7, 8), (9, 10)]))
        self.assertEqual(result.counter_j, (1, 4, 7, 10))

    def test_forced_pause_uses_population_variance(self):
        result = self.check_witness(readings([(0, 0), (3, 3), (3, 3)]))
        self.assertEqual(result.minimum_variance_w2, Fraction(9, 4))
        self.assertEqual(result.minimum_peak_mean_w, 3)

    def test_falling_limits_can_force_a_plateau_without_a_reset(self):
        bands = [(0, 0), (0, 20), (5, 10), (1, 5), (6, 6)]
        result = self.check_witness(readings(bands))
        self.assertEqual(result.counter_j, (0, Fraction(5, 2), 5, 5, 6))
        self.assertEqual(result.minimum_variance_w2, Fraction(9, 8))

    def test_free_ends_can_both_be_interior(self):
        result = self.check_witness(readings([(0, 5), (3, 3), (7, 7), (7, 7), (8, 14)]))
        self.assertEqual(result.counter_j, (1, 3, 7, 7, 9))
        self.assertEqual(result.minimum_variance_w2, 2)

    def test_least_peak_alone_does_not_minimize_variance(self):
        # Every choice in [5, 10] gives a peak of 5 W. Only its midpoint
        # spreads the remaining energy equally over the last two bins.
        result = self.check_witness(readings([(0, 0), (5, 5), (5, 10), (10, 10)]))
        self.assertEqual(result.window_means_w, (5, Fraction(5, 2), Fraction(5, 2)))
        self.assertEqual(result.minimum_variance_w2, Fraction(25, 18))

    def test_wider_limits_can_allow_a_line_through_repeated_peaks(self):
        exact = self.check_witness(readings([(0, 0), (3, 3), (3, 3), (6, 6)]))
        wider = self.check_witness(readings([(0, 1), (2, 4), (2, 4), (5, 7)]))
        self.assertEqual(exact.minimum_variance_w2, 2)
        self.assertEqual(wider.window_means_w, (Fraction(4, 3),) * 3)

    def test_fractional_joules_and_clock_units_at_large_offsets(self):
        offset = Fraction(10**60 + 1, 97)
        step = Fraction(3, 7)
        levels = [offset + i * step for i in (0, 1, 4)]
        for width in (1, 19, 12 * SECOND):
            with self.subTest(width=width):
                rows = readings(zip(levels, levels), width, start=-(10**30))
                result = self.check_witness(rows)
                unit = step * SECOND / width
                self.assertEqual(result.minimum_peak_mean_w, 3 * unit)
                self.assertEqual(result.minimum_variance_w2, unit**2)

    def test_binary_and_decimal_tenths_remain_distinct(self):
        end = Decimal("0.2")
        result = self.check_witness(readings([(0, 0), (.1, .1), (end, end)]))
        self.assertEqual(result.minimum_variance_w2, (Fraction(.1) - Fraction(1, 10))**2)

    def test_combining_windows_can_hide_repeated_peaks(self):
        rows = readings((2 * (i // 2), 2 * (i // 2)) for i in range(257))
        fine = self.check_witness(rows)
        coarse = self.check_witness(rows[::2])
        self.assertEqual(fine.minimum_peak_mean_w, 2)
        self.assertEqual(fine.minimum_variance_w2, 1)
        self.assertEqual(coarse.minimum_peak_mean_w, 1)
        self.assertEqual(coarse.minimum_variance_w2, 0)

    def test_result_preserves_original_readings_and_is_frozen(self):
        rows = readings([(1, 3), (0, 8), (2, 5)])
        original = tuple(rows)
        result = minimum_counter_power(rows)
        rows.clear()
        self.assertEqual(result.readings, original)
        for field in ("readings", "counter_j"):
            with self.subTest(field=field), self.assertRaises(FrozenInstanceError):
                setattr(result, field, ())

    def test_small_bands_against_all_feasible_vertex_directions(self):
        # Every vertex consists of constant runs pinned to input endpoints.
        # Integer paths thus include all vertices, even for overlapping bands.
        choices = ((0, 0), (0, 3), (1, 2), (3, 3), (4, 5))
        for bands in product(choices, repeat=4):
            with self.subTest(bands=bands):
                rows = readings(bands)
                paths = [p for p in product(*(range(a, b + 1) for a, b in bands))
                         if p[0] <= p[1] <= p[2] <= p[3]]
                if not paths:
                    with self.assertRaises(ValueError):
                        minimum_counter_power(rows)
                    continue
                result = self.check_witness(rows)
                # The maximum window must cover every forced interval average.
                forced = [(rows[j].low_j - rows[i].high_j) / (j - i)
                          for j in range(1, len(rows)) for i in range(j)]
                self.assertEqual(result.minimum_peak_mean_w, max(0, *forced))
                # Variance is convex. Its directional derivative toward every
                # vertex must be nonnegative, including for a fractional optimum.
                watts = result.window_means_w
                mean = sum(watts) / len(watts)
                centered = [w - mean for w in watts]
                norm = sum(z * z for z in centered)
                for p in paths:
                    terms = zip(centered, pairwise(p), strict=True)
                    inner = sum(z * (b - a) for z, (a, b) in terms)
                    self.assertGreaterEqual(inner, norm)


class InvalidInputs(unittest.TestCase):
    def test_need_at_least_two_readings(self):
        for n in (0, 1):
            with self.subTest(n=n), self.assertRaisesRegex(ValueError, "at least two"):
                minimum_counter_power(readings([(0, 1)] * n))

    def test_malformed_first_or_later_record(self):
        class OtherCounter(CounterLimits):
            pass

        first, last = readings([(0, 0), (2, 3)])
        other = OtherCounter(SECOND, 2, 3, scope=SCOPE)
        for rows in ((None, last), (first, False), (first, other)):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, "CounterLimits"):
                minimum_counter_power(iter(rows))

    def test_last_reading_must_share_scope(self):
        # A different clock at the same inlet also changes the scope.
        for scope in OTHER_SCOPES:
            rows = readings([(0, 0), (1, 1)])
            rows.append(CounterLimits(2 * SECOND, 2, 2, scope=scope))
            with self.subTest(scope=scope), self.assertRaisesRegex(ValueError, "reading 2 .*scope"):
                minimum_counter_power(rows)

    def test_duplicate_or_reversed_edges(self):
        for times in ((1, 1), (2, 1), (0, 1, 1), (0, 1, 0)):
            with self.subTest(times=times), self.assertRaisesRegex(ValueError, "strictly increase"):
                minimum_counter_power(CounterLimits(t, 1, 2, scope=SCOPE) for t in times)

    def test_missing_edge_or_one_nanosecond_of_drift(self):
        # Put the last reading back on schedule after either an early
        # or a late observation. The outer edges alone cannot reveal it.
        for times in ((0, 2, 6), (0, SECOND, 2 * SECOND + 1), (-4, -1, 1),
                      (0, 2, 3, 6), (0, 2, 5, 6)):
            with self.subTest(times=times), self.assertRaisesRegex(ValueError, "uniform grid"):
                minimum_counter_power(CounterLimits(t, 0, 1, scope=SCOPE) for t in times)

    def test_immediate_and_nonadjacent_falls(self):
        for bands in ([(4, 9), (1, 3)], [(10, 11), (0, 20), (8, 9)]):
            error = f"reading {len(bands) - 1}, check for a reset or wrap"
            with self.subTest(bands=bands), self.assertRaisesRegex(ValueError, error):
                minimum_counter_power(readings(bands))


class IntermediateObservations(unittest.TestCase):
    def test_observations_on_either_side_of_an_uncertain_edge(self):
        a, b, c = readings([(0, 0), (0, 10), (10, 10)], start=-SECOND)
        self.assertEqual(minimum_counter_power([a, b, c]).minimum_variance_w2, 0)
        early = CounterLimits(-SECOND // 2, 8, 8, scope=SCOPE)
        late = CounterLimits(SECOND // 2, 2, 2, scope=SCOPE)
        for rows, path, powers in (
            ([a, early, b, c], (0, 8, 8, 10), (8, 2)),
            ([a, b, late, c], (0, 2, 2, 10), (2, 8)),
        ):
            with self.subTest(path=path):
                r = minimum_counter_power(iter(rows), window_ns=SECOND)
                self.assertEqual(r.readings, tuple(rows))
                self.assertEqual(r.window_ns, SECOND)
                self.assertEqual(r.counter_j, path)
                self.assertEqual(r.window_means_w, powers)
                self.assertEqual(r.minimum_variance_w2, 9)
                self.assertEqual(r.minimum_peak_mean_w, 8)
        with self.assertRaisesRegex(ValueError, "reading 3, check for a reset or wrap"):
            minimum_counter_power([a, early, b, late, c], window_ns=SECOND)

    def test_reconstruct_every_observation_on_a_fractional_grid(self):
        # At 0, 3 and 6 ns the least peak is 10^9/6 W. Fractional joules
        # between the edges must never make the counter run backwards.
        rows = readings([(0, 0), (0, 3), (Fraction(1, 4), 1), (0, 1),
                         (0, 1), (0, 1), (1, 1)], width=1, start=10**30)
        r = minimum_counter_power(rows, window_ns=3)
        self.assertEqual(r.window_means_w, (Fraction(SECOND, 6),) * 2)
        self.assertEqual(r.minimum_variance_w2, 0)
        self.assertEqual(r.minimum_peak_mean_w, Fraction(SECOND, 6))
        self.assertEqual(r.counter_j[::3], (0, Fraction(1, 2), 1))
        self.assertEqual(len(r.counter_j), len(rows))
        for row, y in zip(rows, r.counter_j, strict=True):
            self.assertIs(type(y), Fraction)
            self.assertTrue(row.low_j <= y <= row.high_j)
        self.assertEqual(r.counter_j, tuple(sorted(r.counter_j)))

    def test_coarsening_preserves_the_finer_constraints(self):
        rows = readings([(0, 5), (7, 9), (4, 8), (11, 11), (11, 11)])
        r = minimum_counter_power(rows, window_ns=2 * SECOND)
        self.assertEqual(r.counter_j[::2], (5, 8, 11))
        self.assertEqual(r.minimum_peak_mean_w, Fraction(3, 2))
        self.assertEqual(r.minimum_variance_w2, 0)

    def test_interior_readings_can_rule_out_flat_power_at_the_requested_scale(self):
        rows = [CounterLimits(t * SECOND // 10, a, b, scope=SCOPE) for t, a, b in
                [(0, 0, 1), (6, 5, 6), (10, 0, 11), (20, 0, 11), (24, 5, 6), (30, 10, 11)]]
        edges = [r for r in rows if not r.at_ns % SECOND]
        plain = minimum_counter_power(edges)
        self.assertEqual(plain, minimum_counter_power(edges, window_ns=SECOND))
        self.assertEqual(plain.window_means_w, (3, 3, 3))
        full = minimum_counter_power(rows, window_ns=SECOND)
        self.assertEqual(full.counter_j, (1, 5, 5, 6, 6, 10))
        self.assertEqual(full.window_means_w, (4, 1, 4))
        self.assertEqual(full.minimum_variance_w2, 2)
        self.assertEqual(full.minimum_peak_mean_w, 4)

    def test_endpoint_conditions_use_the_tightened_limits(self):
        # A later upper limit constrains the start. An earlier lower
        # limit constrains the end. Both can bind at the optimum.
        for times, bands, powers in (
            ((0, 1, 2, 4), [(0, 4), (0, 1), (5, 5), (6, 6)], (4, 1)),
            ((0, 2, 3, 4), [(0, 0), (1, 1), (5, 6), (2, 6)], (1, 4)),
        ):
            with self.subTest(times=times):
                rows = [CounterLimits(t * SECOND // 2, a, b, scope=SCOPE)
                        for t, (a, b) in zip(times, bands, strict=True)]
                r = minimum_counter_power(rows, window_ns=SECOND)
                self.assertEqual(r.window_means_w, powers)
                self.assertEqual(r.minimum_variance_w2, Fraction(9, 4))
                self.assertEqual(r.minimum_peak_mean_w, 4)

    def test_a_late_reading_must_not_move_back_to_an_edge(self):
        first, middle, last = readings([(0, 0), (0, 10), (10, 10)])
        late = CounterLimits(SECOND + 1, 10, 10, scope=SCOPE)
        r = minimum_counter_power([first, middle, late, last], window_ns=SECOND)
        self.assertEqual(r.counter_j, (0, 5, 10, 10))
        self.assertEqual(r.minimum_variance_w2, 0)

    def test_averaging_the_finest_solution_can_overstate_variance(self):
        rows = readings([(0, 0), (6, 12), (0, 12), (0, 12), (12, 12)])
        self.assertEqual(minimum_counter_power(rows).window_means_w, (6, 2, 2, 2))
        coarse = minimum_counter_power(rows, window_ns=2 * SECOND)
        self.assertEqual(coarse.window_means_w, (3, 3))
        self.assertEqual(coarse.minimum_variance_w2, 0)

    def test_a_late_final_reading_does_not_supply_the_missing_edge(self):
        rows = readings([(0, 0), (1, 1)], width=SECOND + 1)
        with self.assertRaisesRegex(ValueError, "missing grid edge before reading 1"):
            minimum_counter_power(rows, window_ns=SECOND)

    def test_width_and_grid_checks(self):
        rows = readings([(0, 0), (0, 2), (1, 2)], 3)
        for width in [0, -2, True, 3.0, Fraction(3), "3"]:
            with self.subTest(width=width), self.assertRaisesRegex(ValueError, "window_ns"):
                minimum_counter_power(rows, window_ns=width)
        for width in [4, 7, 1]:
            with self.subTest(width=width), self.assertRaisesRegex(ValueError, "grid"):
                minimum_counter_power(rows, window_ns=width)
        with self.assertRaisesRegex(ValueError, "missing grid edge"):
            minimum_counter_power(readings([(0, 0), (3, 3)], 10**40), window_ns=1)
        for scope in OTHER_SCOPES:
            rows[1] = CounterLimits(3, 1, 1, scope=scope)
            with self.subTest(scope=scope), self.assertRaisesRegex(ValueError, "reading 1 .*scope"):
                minimum_counter_power(rows, window_ns=6)

    def test_can_only_construct_a_solved_history(self):
        rows = readings([(0, 0), (0, 8), (2, 2)])
        r = minimum_counter_power(rows)
        self.assertEqual(CounterFloor(rows), r)
        with self.assertRaises(TypeError):
            CounterFloor(rows, counter_j=(0, 0, 2))
        with self.assertRaises((TypeError, ValueError)):
            replace(r, minimum_variance_w2=42)
        other = readings([(0, 0), (1, 1), (4, 4)])
        self.assertEqual(replace(r, readings=other), minimum_counter_power(other))


class AsynchronousGrid(unittest.TestCase):
    def test_only_actual_observations_retained(self):
        ms = 1_000_000
        rows = [CounterLimits(t * ms, a, b, scope=SCOPE) for t, a, b in
                [(0, 0, 1), (600, 5, 6), (2400, 5, 6), (3000, 10, 11)]]
        r = minimum_counter_power(iter(rows), start_ns=0, window_ns=SECOND, windows=3)
        self.assertEqual(r.readings, tuple(rows))
        self.assertEqual(r.counter_j, (1, 5, 6, 10))
        self.assertEqual(r.edge_j, (1, 5, 6, 10))
        self.assertEqual(r.window_means_w, (4, 1, 4))
        self.assertEqual(r.minimum_variance_w2, 2)
        self.assertEqual(r.minimum_peak_mean_w, 4)

    def test_no_observation_falls_on_an_edge(self):
        times = [-1, 1, SECOND - 1, 2 * SECOND + 1, 3 * SECOND - 1, 3 * SECOND + 1]
        offset = -(10**30)
        values = [0, 1, 5, 6, 10, 100]
        rows = [CounterLimits(offset + t, v, v, scope=SCOPE)
                for t, v in zip(times, values, strict=True)]
        r = minimum_counter_power(rows, start_ns=offset, window_ns=SECOND, windows=3)
        self.assertEqual((r.start_ns, r.window_ns, r.windows), (offset, SECOND, 3))
        self.assertEqual(r.counter_j, tuple(values))
        self.assertEqual(r.edge_j, (1, 5, 6, 10))
        self.assertEqual(r.window_means_w, (4, 1, 4))
        self.assertTrue(all(type(v) is Fraction for v in r.edge_j))

    def test_all_consumption_could_be_outside_the_grid(self):
        rows = readings([(2, 3), (17, 18)], width=7, start=-1)
        r = minimum_counter_power(rows, start_ns=0, window_ns=1, windows=5)
        self.assertEqual(r.edge_j, (2,) * 6)
        self.assertEqual(r.window_means_w, (0,) * 5)
        self.assertEqual(r.counter_j, (2, 17))
        self.assertEqual(r.minimum_peak_mean_w, 0)

    def test_forced_changes_outside_the_grid_do_not_set_the_mean(self):
        rows = readings([(0, 0), (10, 10), (0, 30), (0, 30), (12, 12), (20, 20)])
        r = minimum_counter_power(rows, start_ns=SECOND, window_ns=SECOND, windows=3)
        self.assertEqual(r.window_means_w, (Fraction(2, 3),) * 3)
        self.assertEqual(r.edge_j, r.counter_j[1:-1])
        self.assertEqual(r.minimum_variance_w2, 0)

    def test_outside_readings_tighten_the_ends(self):
        # Without the outer observations a line of slope 4 fits.
        # With them the first bin can absorb at most 1 J, the third 2 J.
        rows = readings([(7, 8), (1, 8), (8, 8), (12, 12), (12, 18), (13, 14)])
        self.assertEqual(minimum_counter_power(rows[1:-1]).minimum_variance_w2, 0)
        r = minimum_counter_power(rows, start_ns=SECOND, window_ns=SECOND, windows=3)
        self.assertEqual(r.edge_j, (7, 8, 12, 14))
        self.assertEqual(r.counter_j, (7, 7, 8, 12, 14, 14))
        self.assertEqual(r.window_means_w, (1, 4, 2))
        # A reset after the last requested window invalidates the trace.
        rows.append(CounterLimits(6 * SECOND, 8, 9, scope=SCOPE))
        with self.assertRaisesRegex(ValueError, "reading 6"):
            minimum_counter_power(rows, start_ns=SECOND, window_ns=SECOND, windows=3)

    def test_single_window_with_and_without_a_forced_increase(self):
        for end, mean in [(4, 0), (10, 2)]:
            rows = readings([(0, 50), (3, 4), (end, end), (0, 12)])
            r = minimum_counter_power(rows, window_ns=3 * SECOND)
            self.assertEqual(r.minimum_peak_mean_w, mean)
            self.assertEqual(r.window_means_w, (r.minimum_peak_mean_w,))
            self.assertEqual(r.minimum_variance_w2, 0)
            self.assertEqual(r.edge_j, (4, end))
            self.assertEqual(r.counter_j, (4, 4, end, end))

    def test_change_or_reinfer_the_grid(self):
        rows = readings([(0, 0), (3, 3), (3, 3), (7, 7), (8, 8)])
        r = minimum_counter_power(rows)
        wide = replace(r, window_ns=2 * SECOND, windows=2)
        self.assertEqual(wide.window_means_w, (Fraction(3, 2), Fraction(5, 2)))
        self.assertEqual(wide, minimum_counter_power(rows, window_ns=2 * SECOND))
        self.assertEqual(replace(wide, start_ns=None, window_ns=None, windows=None), r)
        with self.assertRaisesRegex(ValueError, "bracket"):
            replace(r, window_ns=2 * SECOND)

    def test_unobserved_edge_optimality_over_original_vertices(self):
        # Every vertex consists of constant runs tied to integer limits.
        # Include the unobserved edges at 1 and 5 in the independent check.
        for mid in [(0, 0), (1, 3), (4, 4)]:
            bands = [(0, 1), (0, 4), (0, 2), mid, (2, 4), (0, 4), (3, 4)]
            rows = [r for i, r in enumerate(readings(bands)) if i not in (1, 5)]
            r = minimum_counter_power(rows, start_ns=SECOND, window_ns=2 * SECOND, windows=2)
            a, b = r.window_means_w
            forced = max(0, mid[0] - 2, 2 - mid[1])
            self.assertEqual(r.minimum_peak_mean_w, Fraction(forced, 2))
            found = False
            for p in product(*(range(lo, hi + 1) for lo, hi in bands)):
                if any(x > y for x, y in pairwise(p)):
                    continue
                c, d = (Fraction(y - x, 2) for x, y in pairwise(p[1::2]))
                self.assertGreaterEqual((a - b) * (c - d), (a - b)**2)
                found = True
            self.assertTrue(found)


class GridInputChecks(unittest.TestCase):
    def test_bad_grid_arguments_do_not_consume_readings(self):
        class Int(int):
            pass

        def unexpected():
            self.fail("consumed a reading")
            yield

        for bad in (0, -1, True, False, 1.0, Int(1), "2"):
            with self.subTest(window_ns=bad), self.assertRaisesRegex(ValueError, "window_ns"):
                minimum_counter_power(unexpected(), window_ns=bad)
            with self.subTest(windows=bad), self.assertRaisesRegex(ValueError, "windows"):
                minimum_counter_power(unexpected(), start_ns=0, window_ns=1, windows=bad)
        for start in (False, 0.0, Int(0), None):
            with self.subTest(start=start), self.assertRaisesRegex(ValueError, "start_ns"):
                minimum_counter_power(unexpected(), start_ns=start, window_ns=1, windows=1)
        for kwargs in [dict(start_ns=0), dict(start_ns=0, window_ns=1),
                       dict(start_ns=0, windows=2), dict(windows=1)]:
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, "together"):
                minimum_counter_power(unexpected(), **kwargs)

    def test_grid_must_be_bracketed(self):
        rows = readings([(0, 0), (3, 3)], 100)
        for start, count in [(-1, 1), (1, 100), (0, 10**40)]:
            with self.subTest(start=start, count=count):
                with self.assertRaisesRegex(ValueError, "bracket"):
                    minimum_counter_power(rows, start_ns=start, window_ns=1, windows=count)

    def test_order_inside_a_window_and_partial_tail(self):
        for times in [(0, 2, 2, 3), (0, 2, 1, 3)]:
            rows = [CounterLimits(t, 0, 1, scope=SCOPE) for t in times]
            with self.subTest(times=times), self.assertRaisesRegex(ValueError, "increase at reading 2"):
                minimum_counter_power(rows, window_ns=3)
        rows = [CounterLimits(t, 0, 1, scope=SCOPE) for t in (0, 3, 4)]
        with self.assertRaisesRegex(ValueError, "last reading"):
            minimum_counter_power(rows, window_ns=3)

    def test_first_of_multiple_conflicts(self):
        rows = readings([(5, 5), (0, 10), (1, 2), (0, 0)])
        with self.assertRaisesRegex(ValueError, "reading 2,"):
            minimum_counter_power(rows)

    def test_need_an_iterable(self):
        for source in (None, CounterLimits(0, 0, 1, scope=SCOPE)):
            with self.subTest(source=source), self.assertRaises(TypeError):
                minimum_counter_power(source)
