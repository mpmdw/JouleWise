"""Synthetic checks for the offline split diagnostic."""

import itertools
import math
import sys
import unittest

from joulewise.bundle_read import TracePoint, Window
from joulewise.phase_resolution import audit_split
from joulewise.reduce import _integrate
from scripts.paper.partial_record_enclosure import enclose_phase


def record(start, end, watts):
    return TracePoint(end, watts, start, end)


EXAMPLE = (record(0, .20, 20), record(.20, .33, 42.5), record(.33, .50, 25))


class SplitTests(unittest.TestCase):
    def assertRange(self, interval, low, high):
        self.assertAlmostEqual(interval.low_j, low)
        self.assertAlmostEqual(interval.high_j, high)
        self.assertAlmostEqual(interval.max_abs_j, max(abs(low), abs(high)))

    def test_timing_cannot_resolve_where_the_middle_record_spent_its_energy(self):
        result = audit_split(iter(EXAMPLE), split_s=.265, earliest_s=.22, latest_s=.31)
        self.assertAlmostEqual(result.assigned_before_j, 6.7625)
        self.assertAlmostEqual(result.assigned_after_j, 7.0125)
        self.assertAlmostEqual(result.total_j, 13.775)
        self.assertRange(result.timing_only, -1.9125, 1.9125)
        self.assertRange(result.within_record_only, -2.7625, 2.7625)
        self.assertEqual(result.joint, result.within_record_only)
        self.assertLess(result.assigned_before_j + result.timing_only.high_j, 9)
        self.assertGreater(result.assigned_before_j + result.joint.high_j, 9)

        # Both profiles give the same reported mean of 42.5 W.
        for left, right, change in ((85, 0, 2.7625), (0, 85, -2.7625)):
            trace = [EXAMPLE[0], record(.20, .265, left), record(.265, .33, right), EXAMPLE[2]]
            self.assertAlmostEqual(_integrate(trace, 0, .265), result.assigned_before_j + change)
            self.assertAlmostEqual(_integrate(trace, .265, .50), result.assigned_after_j - change)

    def test_split_on_record_boundary(self):
        result = audit_split(EXAMPLE, split_s=.20, earliest_s=.155, latest_s=.245)
        self.assertRange(result.timing_only, -.9, 1.9125)
        self.assertRange(result.within_record_only, 0, 0)
        self.assertRange(result.joint, -4, 5.525)

    def test_fixed_prefix_agrees_with_existing_enclosure_on_shared_domain(self):
        for t in (.15, .20, .265, .33, .41, .50):
            with self.subTest(t=t):
                out = audit_split(EXAMPLE, split_s=t)
                fixed = enclose_phase("first", [(list(EXAMPLE), [Window(0, t)])])
                self.assertAlmostEqual(out.assigned_before_j, fixed["point_j"])
                self.assertRange(
                    out.within_record_only,
                    fixed["lower_j"] - fixed["point_j"],
                    fixed["upper_j"] - fixed["point_j"],
                )

    def test_joint_can_exceed_the_sum_of_separate_maxima(self):
        out = audit_split([record(0, 1, 100), record(1, 2, 1)], split_s=1, earliest_s=.99)
        self.assertRange(out.timing_only, -1, 0)
        self.assertRange(out.within_record_only, 0, 0)
        self.assertRange(out.joint, -100, 0)

    def test_true_join_and_one_float_step_inside_have_different_support(self):
        trace = [record(0, .3, 20), record(.3, .5, 40)]
        join = audit_split(trace, split_s=trace[0].t)
        near = audit_split(trace, split_s=.1 + .2)
        self.assertRange(join.within_record_only, 0, 0)
        self.assertAlmostEqual(near.within_record_only.high_j, 8)
        self.assertLess(near.fixed_with_relative_limit(.5).max_abs_j, 1e-12)

    def test_zero_transfers_have_unsigned_zero_for_display(self):
        out = audit_split(EXAMPLE, split_s=.20)
        for interval in (out.timing_only, out.within_record_only, out.fixed_with_relative_limit(-0.0)):
            self.assertEqual(math.copysign(1, interval.low_j), 1)
            self.assertEqual(math.copysign(1, interval.high_j), 1)
            self.assertEqual(math.copysign(1, interval.max_abs_j), 1)

    def test_band_ends_on_boundaries_do_not_admit_adjacent_records(self):
        result = audit_split(EXAMPLE, split_s=.25, earliest_s=.20, latest_s=.33)
        self.assertRange(result.timing_only, -2.125, 3.4)
        self.assertEqual(result.joint, result.timing_only)
        self.assertEqual(result.joint, result.within_record_only)

    def test_conditional_power_limit_at_the_fixed_split(self):
        result = audit_split(EXAMPLE, split_s=.25, earliest_s=.18, latest_s=.38)
        self.assertRange(result.fixed_with_relative_limit(0), 0, 0)
        self.assertRange(result.fixed_with_relative_limit(.5), -1.0625, 1.0625)
        self.assertRange(result.fixed_with_relative_limit(1), -2.125, 2.125)
        self.assertRange(result.fixed_with_relative_limit(2), -2.125, 3.4)
        self.assertRange(audit_split(EXAMPLE, split_s=.20).fixed_with_relative_limit(1), 0, 0)

    def test_joint_limit_can_change_the_budget_decision(self):
        out = audit_split(EXAMPLE, split_s=.265, earliest_s=.22, latest_s=.31)
        limited = out.joint_with_relative_limit(.5)
        self.assertRange(limited, -2.3375, 2.3375)
        self.assertLess(out.assigned_before_j + out.fixed_with_relative_limit(.5).high_j, 9)
        self.assertLess(out.assigned_before_j + out.timing_only.high_j, 9)
        self.assertAlmostEqual(out.assigned_before_j + limited.high_j, 9.1)
        self.assertEqual(out.joint_with_relative_limit(0), out.timing_only)
        self.assertEqual(out.joint_with_relative_limit(100), out.joint)

    def test_bounded_profiles_across_a_join(self):
        # Enumerate one-second power histories. Integer bounds and totals
        # let integer profiles attain both extremes at each integer split.
        trace = [record(0, 3, 2), record(3, 5, 4)]
        nominal = (0, 2, 4, 6, 10, 14)
        times = range(6)
        for fraction in (0, .5, 1, 2):
            def profiles(mean, n):
                levels = range(max(0, int((1 - fraction) * mean)), int((1 + fraction) * mean) + 1)
                return [p for p in itertools.product(levels, repeat=n) if sum(p) == n * mean]

            histories = [a + b for a in profiles(2, 3) for b in profiles(4, 2)]
            totals = [[sum(p[:t]) for p in histories] for t in times]
            for lo, mid, hi in itertools.combinations_with_replacement(times, 3):
                with self.subTest(fraction=fraction, times=(lo, mid, hi)):
                    out = audit_split(trace, split_s=mid, earliest_s=lo, latest_s=hi)
                    shifts = [value - nominal[mid] for row in totals[lo:hi+1] for value in row]
                    bound = out.joint_with_relative_limit(fraction)
                    self.assertRange(bound, min(shifts), max(shifts))
                    if lo == hi:
                        self.assertEqual(bound, out.fixed_with_relative_limit(fraction))

    def test_joint_limit_preserves_a_small_transfer_after_a_large_record(self):
        out = audit_split([record(0, 1, 1e24), record(1, 2, 1)], split_s=1.5, earliest_s=1.25)
        self.assertRange(out.joint_with_relative_limit(.5), -.375, .25)

    def test_all_bounded_integer_profiles_at_one_join(self):
        # Each one-second subinterval has integer watts. The mean of the
        # five is 2 W. Only check the split after the first two seconds.
        out = audit_split([record(0, 5, 2)], split_s=2)
        for allowance in range(5):
            watts = range(max(0, 2-allowance), 3+allowance)
            shifts = [sum(p[:2])-4 for p in itertools.product(watts, repeat=5) if sum(p)==10]
            self.assertRange(out.fixed_with_relative_limit(allowance / 2), min(shifts), max(shifts))

    def test_move_into_both_neighbors(self):
        result = audit_split(EXAMPLE, split_s=.265, earliest_s=.18, latest_s=.35)
        self.assertRange(result.timing_only, -3.1625, 3.2625)
        self.assertRange(result.joint, -6.7625, 7.0125)

    def test_single_record_and_zero_timing_error(self):
        result = audit_split([record(-1, 0, 8)], split_s=-.75)
        self.assertRange(result.timing_only, 0, 0)
        self.assertRange(result.within_record_only, -2, 6)
        self.assertEqual(result.joint, result.within_record_only)

    def test_small_transfer_survives_large_energy_outside_the_band(self):
        result = audit_split([record(0, 1, 1e24), record(1, 2, 1)], split_s=1.5, earliest_s=1.25)
        self.assertRange(result.timing_only, -.25, 0)
        self.assertRange(result.joint, -.5, .5)

    def test_enumerate_all_energy_placements_and_all_integer_bands(self):
        # Allocate the whole energy of each record to one of its one-second
        # subintervals. These choices attain both extremes at integer times.
        # The oracle counts packets, without using overlap widths or snapping.
        cells = ((-2, 1, 2), (1, 3, 7), (3, 4, 0), (4, 6, 1))
        trace = [record(*cell) for cell in cells]
        packets = [(b - a) * w for a, b, w in cells]
        choices = list(itertools.product(*(range(a, b) for a, b, _ in cells)))
        flat = [w for a, b, w in cells for _ in range(a, b)]
        times = range(-2, 7)
        profiles = {t: [sum(p for s, p in zip(locations, packets) if s < t)
                        for locations in choices] for t in times}
        nominal = {t: sum(flat[:t+2]) for t in times}
        for lo, mid, hi in itertools.combinations_with_replacement(times, 3):
            with self.subTest(lo=lo, mid=mid, hi=hi):
                out = audit_split(trace, split_s=mid, earliest_s=lo, latest_s=hi)
                base = nominal[mid]
                self.assertEqual(out.assigned_before_j, base)
                self.assertEqual(out.assigned_after_j, sum(packets) - base)
                self.assertRange(out.timing_only, nominal[lo] - base, nominal[hi] - base)
                self.assertRange(out.within_record_only, min(profiles[mid]) - base, max(profiles[mid]) - base)
                possible = [v - base for t in range(lo, hi+1) for v in profiles[t]]
                self.assertRange(out.joint, min(possible), max(possible))


class InvalidInputTests(unittest.TestCase):
    def test_empty_point_samples_bad_support_and_wrong_order(self):
        for trace in ([], [TracePoint(1, 2)], [TracePoint(1, 2, 0)], [TracePoint(2, 2, 0, 1)],
                      [record(0, 0, 1)], [record(2, 0, 1)], [record(0, 1, -1)],
                      EXAMPLE[::-1], [EXAMPLE[0], EXAMPLE[0]], [None]):
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                audit_split(trace, split_s=.1)

    def test_even_one_float_step_gap_or_overlap_is_ambiguous(self):
        for direction in (0, 2):
            trace = [record(0, 1, 1), record(math.nextafter(1., direction), 2, 1)]
            with self.subTest(direction=direction), self.assertRaises(ValueError):
                audit_split(trace, split_s=1.)

    def test_separate_epoch_arithmetic_reports_gap_instead_of_repairing_it(self):
        origin = 1.79e9
        ends = [origin + t for t in (0, .1, .2)]
        trace = [record(t - dt, t, 40) for t, dt in zip(ends, (.13, .1, .1))]
        self.assertEqual(trace[2].support_start_s - ends[1], math.ulp(origin))
        with self.assertRaisesRegex(ValueError, "record 2.*gap.*2.38418579"):
            audit_split(trace, split_s=origin + .05)

    def test_compensating_gap_and_overlap_can_pass_checks_of_totals(self):
        trace = [record(0, 1, 2), record(1.125, 2.125, 2), record(2, 3, 2)]
        self.assertEqual(_integrate(trace, 0, 3), 6)
        with self.assertRaises(ValueError):
            audit_split(trace, split_s=1.75)

    def test_band_must_be_ordered_and_covered(self):
        for lo, mid, hi in ((-.01, .1, .3), (0, .1, .51), (.2, .1, .3), (.1, .3, .2)):
            with self.subTest(times=(lo, mid, hi)), self.assertRaises(ValueError):
                audit_split(EXAMPLE, split_s=mid, earliest_s=lo, latest_s=hi)

    def test_reject_non_numeric_and_non_finite_inputs(self):
        for value in (False, True, "0.2", math.inf, -math.inf, math.nan, 10**400):
            for key in ("t", "support_start_s", "support_end_s", "power_w"):
                params = dict(t=1., support_start_s=0., support_end_s=1., power_w=1.)
                params[key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    audit_split([TracePoint(**params)], split_s=.25)
            for key in ("split_s", "earliest_s", "latest_s"):
                params = dict(split_s=.25)
                params[key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    audit_split(EXAMPLE, **params)

    def test_refuse_unrepresentable_duration_product_and_sum(self):
        for trace in ([record(-1e308, 1e308, 0)], [record(0, 2, 1e308)],
                      [record(0, 1, 1e308), record(1, 2, 1e308)], [record(0, .5, 5e-324)]):
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                audit_split(trace, split_s=0)
        with self.assertRaises(ValueError):
            audit_split([record(0, 1, 1e308), record(1, 2, 1e308)], split_s=1)
        with self.assertRaises(ValueError):
            audit_split([record(0, 1.25, 5e-324)], split_s=.625)

    def test_refuse_a_positive_subnormal_transfer(self):
        out = audit_split([record(0, 2, sys.float_info.min)], split_s=1)
        for bound in (out.fixed_with_relative_limit, out.joint_with_relative_limit):
            with self.assertRaisesRegex(ValueError, "normal floating-point"):
                bound(.5)

    def test_invalid_relative_limits(self):
        out = audit_split(EXAMPLE, split_s=.25)
        for limit in (True, -1, "0.5", None, math.nan, math.inf):
            for bound in (out.fixed_with_relative_limit, out.joint_with_relative_limit):
                with self.subTest(limit=limit, method=bound.__name__), self.assertRaises(ValueError):
                    bound(limit)
