"""Same-load meter comparisons using only synthetic interval averages."""

from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import product
import math
import statistics
import unittest

from joulewise.power_reference import PowerInterval, compare_power_windows


def readings(watts, width=1, start=0):
    return [PowerInterval(start + i * width, start + (i + 1) * width, power)
            for i, power in enumerate(watts)]


def compare(meter, reference, width=1, windows=2, start=0):
    return compare_power_windows(
        meter=meter, reference=reference, start_ns=start, window_ns=width, windows=windows,
    )


class ReferenceTests(unittest.TestCase):
    def test_paired_power_uses_elapsed_duration_at_any_origin(self):
        for start in (-31, 23, 2**62 + 7):
            with self.subTest(start=start):
                out = compare(readings([17, 9], 5, start), readings([9, 11], 5, start),
                              width=5, start=start)
                self.assertEqual(out.mean_difference_w, 3)
                self.assertEqual(out.paired_difference_variance_w2, 25)
                self.assertEqual(out.mean_squared_difference_w2, 34)

    def test_equal_totals_and_variances_can_hide_opposite_swings(self):
        step = 100_000_000
        meter = readings([30, 10] * 10, step)
        reference = readings([10, 10, 30, 30] * 10, step // 2)
        fast = compare(iter(meter), iter(reference), step, 20)
        slow = compare(meter, reference, 10 * step)
        for view in (fast, slow):
            self.assertEqual(view.reference_j, 40)
            self.assertEqual(view.meter_j, 40)
            self.assertEqual(view.energy_difference_j, 0)
            self.assertEqual(view.variance_difference_w2, 0)
        self.assertEqual(fast.reference_variance_w2, 100)
        self.assertEqual(fast.variance_ratio, 1)
        self.assertEqual(fast.mean_squared_difference_w2, 400)
        self.assertEqual(fast.worst_window.start_ns, 0)  # earliest tie
        self.assertEqual(fast.worst_window.difference_j, 2)
        self.assertEqual(fast.worst_window.relative_difference, 2)
        self.assertEqual(fast.windows[1].relative_difference, Fraction(-2, 3))
        self.assertEqual(slow.meter_variance_w2, 0)
        self.assertIsNone(slow.variance_ratio)
        self.assertEqual(slow.mean_squared_difference_w2, 0)

    def test_uneven_native_intervals_are_weighted_by_duration(self):
        # One channel has 1+3 ns, then 4 ns. The other has 4 ns, then 2+2.
        meter = [PowerInterval(-3, -2, 1), PowerInterval(-2, 1, 5), PowerInterval(1, 5, 2)]
        ref = [PowerInterval(-3, 1, 3), PowerInterval(1, 3, 3), PowerInterval(3, 5, 7)]
        out = compare(meter, ref, 4, start=-3)
        self.assertEqual([(w.start_ns, w.end_ns, w.meter_w, w.reference_w) for w in out.windows],
                         [(-3, 1, 4, 3), (1, 5, 2, 5)])
        self.assertEqual(out.meter_j, Fraction(24, 10**9))
        self.assertEqual(out.energy_difference_j, Fraction(-8, 10**9))
        self.assertEqual(out.reference_j, Fraction(32, 10**9))
        self.assertEqual(out.energy_fraction, Fraction(-1, 4))
        self.assertEqual(out.meter_variance_w2, 1)
        self.assertEqual(out.reference_variance_w2, 1)
        self.assertEqual(out.variance_ratio, 1)
        self.assertEqual(out.worst_window, out.windows[1])
        self.assertEqual(out.worst_window.difference_w, -3)
        self.assertEqual(out.worst_window.difference_j, Fraction(-12, 10**9))
        self.assertEqual(out.mean_squared_difference_w2, 5)

    def test_flat_and_zero_reference_preserve_absolute_differences(self):
        out = compare(readings([0, 6]), readings([0, 0]))
        self.assertIsNone(out.variance_ratio)
        self.assertIsNone(out.energy_fraction)
        self.assertEqual(out.variance_difference_w2, 9)
        self.assertEqual(out.worst_window.difference_w, 6)
        for window in out.windows:
            self.assertIsNone(window.relative_difference)
        mixed = compare(readings([2, 2]), readings([0, 4]))
        self.assertIsNone(mixed.windows[0].relative_difference)
        self.assertEqual(mixed.windows[1].relative_difference, Fraction(-1, 2))
        self.assertEqual(mixed.energy_fraction, 0)
        self.assertEqual(mixed.variance_ratio, 0)
        self.assertEqual(mixed.variance_difference_w2, -4)

    def test_exact_arithmetic_at_clock_and_power_extremes(self):
        t, p = 2**63 - 2, 2**60
        out = compare(readings([p, p+2], start=t), readings([p, p+1], start=t), start=t)
        self.assertEqual(out.worst_window.start_ns, t + 1)
        self.assertEqual(out.energy_difference_j, Fraction(1, 10**9))
        self.assertEqual(out.variance_ratio, 4)
        q = math.ulp(0.0)
        tiny = compare(readings([0, q]), readings([0, 2*q]))
        self.assertEqual(tiny.variance_ratio, Fraction(1, 4))
        self.assertEqual(tiny.mean_squared_difference_w2, Fraction(q)**2 / 2)

    def test_against_unit_time_expansion(self):
        for values in product((0, 2, 5), repeat=5):
            a, b, c, d, e = values
            meter = [PowerInterval(0, 1, a), PowerInterval(1, 3, b), PowerInterval(3, 6, c)]
            reference = readings([d, e], 3)
            out = compare(meter, reference, width=3)
            raw = [a, b, b, c, c, c]
            means = [statistics.mean(map(Fraction, raw[i:i+3])) for i in (0, 3)]
            self.assertEqual(out.meter_j, Fraction(sum(raw), 10**9))
            self.assertEqual(out.meter_variance_w2, statistics.pvariance(means))
            self.assertEqual(out.reference_variance_w2, statistics.pvariance([d, e]))
            self.assertEqual(abs(out.worst_window.difference_w), max(abs(means[0]-d), abs(means[1]-e)))

    def test_each_stream_must_cover_the_declared_grid_exactly(self):
        good = readings([1, 2], 2)
        for sample in (
            [], good[:1], good[1:], good[::-1], good + [PowerInterval(4, 5, 1)],
            [PowerInterval(-1, 2, 0), good[1]],  # early
            [PowerInterval(1, 2, 0), good[1]],   # late
            [PowerInterval(0, 1, 0), good[1]],   # gap
            [good[0], PowerInterval(1, 4, 0)],   # overlap
            [good[0], PowerInterval(2, 3, 0)],   # incomplete tail
            [good[0], PowerInterval(2, 5, 0)],   # past end
            [PowerInterval(0, 3, 5), PowerInterval(3, 4, 5)],  # straddles edge
            [PowerInterval(0, 4, 1)],  # a whole-run mean cannot be divided
            [good[0], good[0], good[1]],
            [PowerInterval(0, 0, 2), *good],
            [PowerInterval(0, -1, 2), *good],
            [PowerInterval(0, -1, 2), PowerInterval(-1, 2, 0), good[1]],
            [good[0], PowerInterval(2, 1, 2), PowerInterval(1, 4, 0)],  # reverses above zero
        ):
            with self.subTest(sample=sample):
                for pair in ((sample, good), (good, sample), (sample, sample)):
                    with self.assertRaises(ValueError):
                        compare(*pair, width=2)

    def test_reject_invalid_native_values(self):
        good = readings([1, 2])
        class Integer(int):
            pass

        class Float(float):
            pass

        for value in (-1, True, False, math.nan, math.inf, -math.inf, "3", None, 1j,
                      Integer(2), Float(3), -math.ulp(0.0), -0.01, Fraction(-1, 3),
                      Decimal("-1e-400"), Decimal("Infinity"), Decimal("-Infinity"),
                      Decimal("sNaN"), Decimal("NaN")):
            bad = readings([1, value])
            for pair in ((bad, good), (good, bad)):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    compare(*pair)
        for record in (1, None, (0, 1, 0), PowerInterval(0.0, 1, 2),
                       PowerInterval(False, 1, 1), PowerInterval(0, True, 1),
                       PowerInterval(0, 1.0, 1)):
            bad = [record, good[1]]
            for pair in ((bad, good), (good, bad)):
                with self.subTest(record=record), self.assertRaises(ValueError):
                    compare(*pair)

    def test_reject_invalid_plan_before_consuming_either_stream(self):
        def unread():
            raise AssertionError("input consumed")
            yield

        for name, values in (("start", [False, True, 0., None]),
                             ("width", [0, -1, False, True, 1.0]),
                             ("windows", [0, -1, 1, False, True, 2.0])):
            for value in values:
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    compare(unread(), unread(), **{name: value})

    def test_decimal_support_and_no_implicit_rounding_or_tolerance(self):
        meter = readings([0, 2], 2)

        def measure(convert):
            reference = [PowerInterval(0, 1, convert("0.1")),
                         PowerInterval(1, 2, convert("0.2")),
                         PowerInterval(2, 4, convert("0.15"))]
            return compare(meter, reference, width=2)

        with localcontext() as context:
            context.prec = 1
            for convert in (Decimal, Fraction):
                exact = measure(convert)
                self.assertEqual(exact.reference_variance_w2, 0)
                self.assertIsNone(exact.variance_ratio)
                self.assertEqual(exact.mean_difference_w, Fraction(17, 20))
                self.assertEqual(exact.paired_difference_variance_w2, 1)
        binary = measure(float)
        self.assertEqual(binary.reference_variance_w2, Fraction(1, 2**114))
        self.assertEqual(binary.variance_ratio, 2**114)
        steady = compare(readings([4.1] * 10), readings([4.1] * 2, 5), width=5)
        self.assertEqual(steady.mean_squared_difference_w2, 0)
        self.assertIsNone(steady.variance_ratio)

    def test_signed_extrema_break_ties_by_earliest_window(self):
        meter = readings([10, 5, 15, 5, 15])
        ref = readings([10] * 5)
        out = compare(meter, ref, windows=5)
        self.assertEqual(out.lowest, out.windows[1])
        self.assertEqual(out.highest, out.windows[2])
        self.assertEqual(out.worst_window, out.lowest)
        swapped = compare(ref, meter, windows=5)
        self.assertEqual(swapped.worst_window, swapped.highest)
        self.assertEqual(swapped.lowest.start_ns, out.highest.start_ns)
        tie = compare(readings([Decimal("10.1"), Decimal("20.1")]), readings([10, 20]))
        self.assertEqual(tie.worst_window.start_ns, 0)
        self.assertEqual(tie.lowest, tie.highest)
        self.assertEqual(tie.lowest.difference_w, Fraction(1, 10))

    def test_offset_gain_order_and_smoothed_small_swings(self):
        step = 100_000_000
        ref = readings([19, 21, 59, 61], step)
        for levels, bias, ratio, spread in (
            ([21, 23, 61, 63], 2, 1, 0),
            ([29.5, 30.5, 49.5, 50.5], 0, Fraction(1, 4), Fraction(401, 4)),
            ([61, 59, 21, 19], 0, 1, 1604),
            ([20, 20, 60, 60], 0, Fraction(400, 401), 1),
        ):
            with self.subTest(levels=levels):
                out = compare(readings(levels, step), ref, step, 4)
                self.assertEqual(out.reference_j, 16)
                self.assertEqual(out.reference_variance_w2, 401)
                self.assertEqual(out.mean_difference_w, bias)
                self.assertEqual(out.variance_ratio, ratio)
                self.assertEqual(out.paired_difference_variance_w2, spread)
                self.assertEqual(out.mean_squared_difference_w2, bias**2 + spread)
                self.assertEqual(out.energy_fraction, Fraction(bias, 40))

    def test_window_start_can_hide_or_expose_ten_joules(self):
        step = 500_000_000
        meter = readings([30, 50, 50, 30, 30, 50], step)
        ref = readings([40] * 6, step)
        hidden = compare(meter, ref, 2 * step, 3)
        self.assertEqual(hidden.mean_squared_difference_w2, 0)
        shifted = compare(meter[1:5], ref[1:5], 2 * step, start=step)
        self.assertEqual(shifted.energy_difference_j, 0)
        self.assertEqual(shifted.lowest.difference_j, -10)
        self.assertEqual(shifted.highest.difference_j, 10)
        self.assertEqual(shifted.highest.relative_difference, Fraction(1, 4))

    def test_coarsening_hides_changes_inside_windows_even_with_positive_variance(self):
        meter = readings([10, 30, 10, 50])
        ref = readings([30, 10, 50, 10])
        fine = compare(meter, ref, windows=4)
        self.assertEqual(fine.mean_squared_difference_w2, 1000)
        coarse = compare(meter, ref, width=2)
        self.assertEqual(coarse.reference_variance_w2, 25)
        self.assertEqual(coarse.variance_ratio, 1)
        self.assertEqual(coarse.mean_squared_difference_w2, 0)
        measured = [PowerInterval(w.start_ns, w.end_ns, w.meter_w) for w in fine.windows]
        baseline = [PowerInterval(w.start_ns, w.end_ns, w.reference_w) for w in fine.windows]
        self.assertEqual(compare(measured, baseline, width=2), coarse)

    def test_immutable_exact_results_and_keyword_only_arguments(self):
        stream = readings([1, 5])
        with self.assertRaises(TypeError):
            compare_power_windows(stream, stream, 0, 1, 2)
        out = compare(stream, stream)
        self.assertIsInstance(out.windows, tuple)
        with self.assertRaises(FrozenInstanceError):
            stream[0].mean_w = 2
        with self.assertRaises(FrozenInstanceError):
            out.meter_j = 1
        window = out.windows[1]
        with self.assertRaises(FrozenInstanceError):
            window.meter_w = 2
        self.assertEqual(window.meter_j, Fraction(5, 10**9))
        self.assertEqual(window.reference_j, Fraction(5, 10**9))
        for field in (out.energy_difference_j, out.energy_fraction, out.mean_difference_w,
                      out.paired_difference_variance_w2, out.variance_difference_w2, out.variance_ratio,
                      out.meter_j, out.reference_j, out.meter_variance_w2, out.reference_variance_w2,
                      out.mean_squared_difference_w2, window.meter_w, window.reference_w,
                      window.meter_j, window.reference_j, window.difference_j,
                      window.difference_w, window.relative_difference):
            self.assertIs(type(field), Fraction)
        zeros = compare(readings([-0.0, Decimal("-0")]), readings([0, 0]))
        self.assertIsNone(zeros.energy_fraction)
        self.assertIsNone(zeros.variance_ratio)

    def test_reject_unusable_streams_before_reading_either(self):
        for side in ("meter", "reference"):
            valid = iter(readings([1, 2]))
            with self.assertRaisesRegex(ValueError, side):
                compare(**{side: None, "meter" if side == "reference" else "reference": valid})
            self.assertEqual(next(valid).start_ns, 0)
        duplicated = iter([PowerInterval(i, i + 1, 7) for i in (0, 0, 1, 1)])
        with self.assertRaisesRegex(ValueError, "iterator"):
            compare(duplicated, duplicated)
        self.assertEqual(next(duplicated).start_ns, 0)

    def test_iterators_check_middle_and_trailing_records_on_both_sides(self):
        good = readings([3, 7, 2], width=2)
        for bad in (good + [None], good + [PowerInterval(6, 7, 1)],
                    [good[0], PowerInterval(2, 5, 7), PowerInterval(5, 6, 7)],
                    [good[0], PowerInterval(2, 3, 7), good[2]], good[:-1]):
            for side, left, right in (("meter", bad, good), ("reference", good, bad)):
                with self.subTest(side=side, bad=bad), self.assertRaisesRegex(ValueError, side):
                    compare(iter(left), iter(right), width=2, windows=3)

    def test_shared_omission_at_last_internal_boundary(self):
        # Both streams can end on time while failing to mark an internal edge.
        missing = [PowerInterval(0, 1, 3), PowerInterval(1, 3, 3)]
        with self.assertRaisesRegex(ValueError, "meter record 2 crosses .*2 ns"):
            compare(missing, missing, windows=3)

    def test_stream_stops_reading_at_first_extra_interval(self):
        def extended():
            yield from readings([2, 3, 4])
            raise AssertionError("read past first extra record")

        for side in ("meter", "reference"):
            good = readings([2, 3])
            left, right = (extended(), good) if side == "meter" else (good, extended())
            with self.assertRaisesRegex(ValueError, f"{side} record 3 .*2 ns"):
                compare(left, right)

    def test_decimal_expansion_limit_is_checked_before_conversion(self):
        valid = readings([0, 0])
        for exponent in (-10_001, 10_001):
            extreme = readings([Decimal(f"1e{exponent}"), 0])
            for side, left, right in (("reference", valid, extreme), ("meter", extreme, valid)):
                with self.subTest(exponent=exponent, side=side):
                    with self.assertRaisesRegex(ValueError, f"{side}.*exponent"):
                        compare(left, right)

        # The guard is inclusive and the check never rounds the input.
        limits = readings([Decimal("1e-10000"), Decimal("1e10000")])
        out = compare(limits, valid)
        self.assertEqual(out.windows[0].meter_w, Fraction(1, 10**10_000))
        self.assertEqual(out.windows[1].meter_w, 10**10_000)
