"""Synthetic whole-trace counter accounting, independent of all measurements."""

import unittest
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction
from itertools import product

from joulewise.counter_budget import (
    Allocation, CounterLimits, EnergyBudget, EnergySpan, audit_counter_budget,
)


SCOPE = "inlet A, common clock"
OTHER_SCOPES = ("inlet A, auxiliary clock", "inlet B, common clock", SCOPE.lower(), "x")


def reading(at, low, high, scope=SCOPE):
    return CounterLimits(at, low, high, scope=scope)


def budget(start, end, low, high, scope=SCOPE):
    return EnergyBudget(start, end, low, high, scope=scope)


def audit(limits, work):
    return audit_counter_budget(
        (reading(i, *row) for i, row in enumerate(limits)),
        (budget(i, i + 1, *gap) for i, gap in enumerate(work)),
    )


class CounterBudgetTests(unittest.TestCase):
    def check_allocations(self, result, minimum, maximum):
        for allocation, cost in ((result.minimum, minimum), (result.maximum, maximum)):
            self.assertEqual(allocation.extra_j, cost)
            self.assertIs(type(allocation.extra_j), Fraction)
            totals = allocation.counter_j
            for row, value in zip(result.readings, totals, strict=True):
                self.assertLessEqual(row.low_j, value)
                self.assertLessEqual(value, row.high_j)
            for i, (gap, value) in enumerate(zip(result.budgets, allocation.declared_j, strict=True)):
                self.assertLessEqual(gap.low_j, value)
                if gap.high_j is not None:
                    self.assertLessEqual(value, gap.high_j)
                self.assertLessEqual(value, totals[i + 1] - totals[i])
        self.assertFalse(result.under)
        self.assertEqual(sum(span.energy_j for span in result.over), minimum)

    def test_burst_fits_every_gap_and_the_total(self):
        limits = [(v - 2, v + 2) for v in (100, 108, 120, 132, 144, 152, 160)]
        gaps = [(8, 10)] * 6
        for i in range(6):
            self.assertEqual(audit(limits[i:i + 2], [gaps[i]]).minimum.extra_j, 0)
        self.assertEqual(audit(limits[::6], [(48, 60)]).minimum.extra_j, 0)
        result = audit(limits, gaps)
        self.assertEqual(result.over, (EnergySpan(1, 4, 2),))
        self.check_allocations(result, 2, 16)

    def test_all_lower_limits_bind_across_a_long_drop_in_headroom(self):
        result = audit([(0, 80), (1, 90), (1, 91), (6, 6)], [(1, None), (2, 40), (3, 3)])
        self.check_allocations(result, 0, 0)
        self.assertEqual(result.minimum.counter_j, (0, 1, 3, 6))

    def test_late_minimum_limits_an_earlier_choice(self):
        result = audit([(0, 1), (2, 9), (5, 5)], [(0, 1), (3, 7)])
        self.check_allocations(result, 0, 2)
        self.assertEqual(result.minimum.counter_j, (1, 2, 5))

    def test_two_forced_jumps_before_the_next_binding_upper_limit(self):
        result = audit([(3, 5), (9, 12), (15, 20)], [(1, 3), (1, 3)])
        self.assertEqual(result.over, (EnergySpan(0, 2, 4),))
        self.check_allocations(result, 4, 15)

    def test_only_the_later_span_absorbs_two_forced_jumps(self):
        result = audit([(0, 0), (2, 2), (4, 6), (9, 12)], [(0, 1)] * 3)
        self.assertEqual(result.over, (EnergySpan(0, 1, 1), EnergySpan(1, 3, 5)))
        self.check_allocations(result, 6, 12)

    def test_disjoint_spans_and_unused_allowance(self):
        result = audit([(x, x) for x in (4, 9, 10, 18, 26)],
                       [(0, 4), (0, 20), (0, 4), (0, 6)])
        self.check_allocations(result, 7, 22)
        self.assertEqual(result.over, (EnergySpan(0, 1, 1), EnergySpan(2, 3, 4), EnergySpan(3, 4, 2)))

    def test_unknown_upper_breaks_a_span_without_erasing_a_minimum(self):
        result = audit([(0, 0), (4, 5), (12, 13), (18, 20)], [(0, 1), (3, None), (0, 2)])
        self.check_allocations(result, 6, 17)
        self.assertEqual(result.over, (EnergySpan(0, 1, 3), EnergySpan(2, 3, 3)))

    def test_exact_reading_separates_spans_across_clean_gaps(self):
        over = audit([(0, 0), (10, 10), (15, 16), (20, 21), (30, 30)],
                     [(0, 3), (0, 5), (0, 5), (0, 3)])
        self.assertEqual(over.over, (EnergySpan(0, 1, 7), EnergySpan(1, 4, 7)))
        self.check_allocations(over, 14, 30)
        under = audit([(0, 0), (0, 0), (4, 5), (9, 10), (10, 10)], [(5, 5)] * 4)
        self.assertEqual(under.under, (EnergySpan(0, 1, 5), EnergySpan(1, 4, 5)))
        self.assertIsNone(under.minimum)
        self.assertIsNone(under.maximum)

    def test_shortfalls_share_an_uncertain_reading(self):
        result = audit([(0, 0), (1, 2), (2, 4)], [(4, None), (3, 5)])
        self.assertEqual(result.under, (EnergySpan(0, 2, 3),))
        self.assertFalse(result.over)

    def test_lowering_an_earlier_reading_preserves_a_forced_jump(self):
        result = audit([(0, 10), (0, 20), (25, 25), (26, 26)], [(15, None), (0, 1), (1, 1)])
        self.assertEqual(result.over, (EnergySpan(1, 2, 4),))
        self.assertEqual(result.minimum.counter_j, (5, 20, 25, 26))
        self.check_allocations(result, 4, 10)

    def test_guide_histories_in_nanoseconds(self):
        second = 1_000_000_000
        values = (100, 108, 120, 132, 144, 152, 160)
        rows = [reading(i * second, v - 2, v + 2) for i, v in enumerate(values)]
        gaps = [budget(a.at_ns, b.at_ns, 8, 10) for a, b in zip(rows, rows[1:])]
        result = audit_counter_budget(rows, gaps)
        self.assertEqual(result.over, (EnergySpan(second, 4 * second, 2),))
        self.assertEqual(result.minimum.counter_j, (102, 110, 120, 130, 142, 152, 162))
        self.assertEqual(result.minimum.declared_j, (8, 10, 10, 10, 10, 10))
        self.assertEqual(result.maximum.counter_j, (98, 106, 118, 130, 142, 150, 162))
        self.assertEqual(result.maximum.declared_j, (8,) * 6)
        self.check_allocations(result, 2, 16)

    def test_binary_tenths_can_rule_out_the_decimal_model(self):
        binary = audit([(x, x) for x in (0, .1, .2, .3)], [(.1, .1)] * 3)
        self.assertEqual(binary.under, (EnergySpan(2, 3, Fraction(1, 2**55)),))
        self.assertIsNone(binary.minimum)
        ticks = [Fraction(i, 10) for i in range(4)]
        self.check_allocations(audit([(x, x) for x in ticks], [(ticks[1], ticks[1])] * 3), 0, 0)

    def test_longer_rational_paths_against_direct_enumeration(self):
        # Enumerate paths on a fifth-joule grid. Every limit and all sums
        # land on that grid. Compare with attainable extrema in joules.
        for n in range(4, 7):
            rows = [(2 * i, 2 * i + (i % 3)) for i in range(n)]
            paths = list(product(*(range(a, b + 1) for a, b in rows)))
            for gaps in product(((0, 1), (2, 3), (3, None)), repeat=n - 1):
                choices = []
                for p in paths:
                    deltas = [b - a for a, b in zip(p, p[1:])]
                    if all(d >= lo for d, (lo, _) in zip(deltas, gaps)):
                        least = sum(max(0, d - hi) for d, (_, hi) in zip(deltas, gaps)
                                    if hi is not None)
                        most = p[-1] - p[0] - sum(lo for lo, _ in gaps)
                        choices.append((least, most))
                result = audit([(Fraction(a, 5), Fraction(b, 5)) for a, b in rows],
                               [(Fraction(a, 5), None if b is None else Fraction(b, 5))
                                for a, b in gaps])
                if choices:
                    self.check_allocations(result, Fraction(min(lo for lo, _ in choices), 5),
                                           Fraction(max(hi for _, hi in choices), 5))
                else:
                    self.assertTrue(result.under)
                    self.assertIsNone(result.minimum)
                    self.assertIsNone(result.maximum)

    def test_tight_boundaries_touch(self):
        result = audit([(2, 2), (2, 2), (2, 6)], [(0, 0), (4, None)])
        self.assertFalse(result.over)
        self.check_allocations(result, 0, 0)

    def test_lost_interval_is_explicit(self):
        result = audit([(7, 9), (12, 16)], [(0, None)])
        self.check_allocations(result, 0, 9)
        self.assertIsNone(result.budgets[0].high_j)

    def test_overlapping_readings_can_decrease_on_display(self):
        self.check_allocations(audit([(8, 11), (7, 9)], [(0, 0)]), 0, 1)

    def test_contradictory_lower_limits_suppress_both_extremes(self):
        result = audit([(1, 3), (1, 9), (4, 6)], [(3, 4), (3, None)])
        self.assertIsNone(result.minimum)
        self.assertIsNone(result.maximum)
        self.assertEqual(result.under, (EnergySpan(0, 2, 1),))
        self.assertFalse(result.over)

    def test_over_and_under_do_not_cancel(self):
        result = audit([(0, 0), (6, 6), (6, 6)], [(3, 3), (3, 3)])
        self.assertEqual(result.over, (EnergySpan(0, 1, 3),))
        self.assertEqual(result.under, (EnergySpan(1, 2, 3),))
        self.assertIsNone(result.minimum)
        self.assertIsNone(result.maximum)

    def test_clock_units_are_labels_without_a_duration_multiplier(self):
        rows = [reading(-400, 2, 2), reading(3, 8, 8), reading(10**27, 8, 10)]
        work = [budget(-400, 3, 2, 3), budget(3, 10**27, 0, None)]
        result = audit_counter_budget(iter(rows), iter(work))
        self.assertEqual(result.over, (EnergySpan(-400, 3, 3),))
        self.check_allocations(result, 3, 6)
        self.assertEqual(result.readings, tuple(rows))
        self.assertEqual(result.budgets, tuple(work))

    def test_no_rounding_away_tiny_excess(self):
        high = 10**30
        step = Fraction(1, 10**33)
        top = high + Fraction(1, 10) + step
        result = audit([(high, high), (top, top)], [(0, Decimal("0.1"))])
        self.check_allocations(result, step, Fraction(1, 10) + step)
        self.assertEqual(result.over[0].energy_j, step)

    def test_binary_float_is_exact(self):
        self.check_allocations(audit([(0, 0), (.1, .1)], [(0, Decimal(".1"))]),
                               Fraction(.1) - Fraction(1, 10), Fraction(.1))

    def test_immutable_records_and_result(self):
        rows = [reading(0, 1, 2), reading(1, 2, 3)]
        gaps = [budget(0, 1, 0, 0)]
        result = audit_counter_budget(rows, gaps)
        rows.clear()
        gaps.clear()
        self.check_allocations(result, 0, 2)
        for item, key in [(result, "minimum"), (result.minimum, "declared_j"),
                          (result.readings[0], "low_j"), (result.budgets[0], "end_ns")]:
            with self.subTest(key=key), self.assertRaises(FrozenInstanceError):
                setattr(item, key, None)

    def test_small_lattice_against_all_monotone_paths(self):
        # Enumerate candidate readings directly. With integer limits the optima
        # here are integers. The witnesses above also check every constraint.
        ranges = ((0, 0), (0, 2), (1, 1), (1, 3), (2, 3))
        for limits in product(ranges, repeat=3):
            paths = [p for p in product(*(range(lo, hi + 1) for lo, hi in limits))
                     if p[0] <= p[1] <= p[2]]
            if not paths:
                with self.assertRaises(ValueError):
                    audit(limits, [(0, None)] * 2)
                continue
            for work in product(((0, 0), (0, 1), (1, 2), (2, None)), repeat=2):
                with self.subTest(limits=limits, work=work):
                    result = audit(limits, work)
                    choices = []
                    for a, b, c in paths:
                        deltas = (b - a, c - b)
                        if any(d < g[0] for d, g in zip(deltas, work)):
                            continue
                        choices.append((sum(max(0, d - hi) for d, (_, hi) in zip(deltas, work)
                                            if hi is not None), c - a - sum(lo for lo, _ in work)))
                    for spans, direction in ((result.over, 1), (result.under, -1)):
                        last = 0
                        for span in spans:
                            i, j = span.start_ns, span.end_ns
                            self.assertLessEqual(last, i)
                            self.assertLess(i, j)
                            self.assertGreater(span.energy_j, 0)
                            if direction == 1:
                                gap = limits[j][0] - limits[i][1] - sum(x[1] for x in work[i:j])
                            else:
                                gap = limits[i][0] - limits[j][1] + sum(x[0] for x in work[i:j])
                            self.assertEqual(span.energy_j, gap)
                            last = j
                    if choices:
                        self.check_allocations(result, min(lo for lo, _ in choices),
                                               max(hi for _, hi in choices))
                    else:
                        self.assertTrue(result.under)
                        self.assertIsNone(result.minimum)
                        self.assertIsNone(result.maximum)


class InvalidInputs(unittest.TestCase):
    def test_record_subclasses_and_positional_scope(self):
        class OtherCounter(CounterLimits):
            pass

        class OtherBudget(EnergyBudget):
            pass

        rows = [reading(0, 0, 1), reading(1, 2, 2)]
        with self.assertRaisesRegex(ValueError, "reading 1"):
            audit_counter_budget([rows[0], OtherCounter(1, 2, 2, scope=SCOPE)], [budget(0, 1, 0, 2)])
        with self.assertRaisesRegex(ValueError, "gap 0"):
            audit_counter_budget(rows, [OtherBudget(0, 1, 0, 2, scope=SCOPE)])
        with self.assertRaises(TypeError):
            CounterLimits(0, 1, 1, SCOPE)
        with self.assertRaises(TypeError):
            EnergyBudget(0, 1, 1, 1, SCOPE)

    def test_reject_malformed_witnesses(self):
        class Series(tuple):
            pass

        class Ratio(Fraction):
            pass

        zero, one = Fraction(0), Fraction(1)
        for path, work in (
            ((), ()), ((zero,), ()), ((zero, one), (one, zero)),
            ([zero, one], (one,)), ((zero, one), [one]),
            (Series((zero, one)), (one,)), ((zero, one), Series((one,))),
            ((Ratio(0), one), (one,)), ((zero, one), (Ratio(1),)),
            ((zero, one), (2 * one,)), ((one, 2 * one), (2 * one,)),
            ((zero, one), (-one,)), ((zero, 1), (zero,)),
        ):
            with self.subTest(path=path, work=work), self.assertRaises(ValueError):
                Allocation(path, work)
        for span in ((1, 1, 1), (1, 0, 1), (0, 1, 0), (0, 1, -1), (True, 2, 1), (0, True, 1)):
            with self.assertRaises(ValueError):
                EnergySpan(*span)
        self.assertIs(type(EnergySpan(0, 1, 1).energy_j), Fraction)

    def test_unused_energy_cannot_cover_a_different_gap(self):
        # Each total fits, but one declaration exceeds its own increment.
        for path, work, index in (
            ((0, 1, 3), (2, 0), 0),
            ((0, 1, 2), (0, 2), 1),
            ((0, 1, 2, 3), (0, 2, 0), 1),
            ((0, 2, 1, 3), (1, 0, 1), 1),  # Even zero work cannot justify a drop.
            ((1, 0, 3), (0, 1), 0),
            ((0, 3, 2), (1, 0), 1),
        ):
            with self.subTest(path=path, work=work):
                with self.assertRaisesRegex(ValueError, rf"\bgap {index}\b"):
                    Allocation(tuple(map(Fraction, path)), tuple(map(Fraction, work)))

    def test_missing_and_extra_budgets(self):
        for n, m in ((0, 0), (1, 0), (2, 0), (3, 1), (2, 2)):
            with self.subTest(n=n, m=m), self.assertRaises(ValueError):
                audit([(0, 1)] * n, [(0, 1)] * m)

    def test_contradiction_earlier_than_the_previous_reading(self):
        with self.assertRaisesRegex(ValueError, "reading 2.*reset or wrap"):
            audit([(10, 11), (0, 20), (8, 9)], [(0, None)] * 2)

    def test_scope_must_agree_on_every_reading_and_budget(self):
        rows = [reading(0, 1, 1), reading(1, 2, 2)]
        gaps = [budget(0, 1, 0, 2)]
        for scope in OTHER_SCOPES:
            for r, g in (([reading(0, 1, 1, scope), rows[1]], gaps),
                         ([rows[0], reading(1, 2, 2, scope)], gaps),
                         (rows, [budget(0, 1, 0, 2, scope)])):
                with self.subTest(readings=r, budgets=g):
                    with self.assertRaisesRegex(ValueError, "gap 0.*scope"):
                        audit_counter_budget(r, g)

    def test_scope_cannot_be_empty(self):
        class Label(str):
            pass
        for label in (None, False, Label("meter"), ["meter"], "", " \t"):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    reading(1, 1, 2, label)
                with self.assertRaises(ValueError):
                    budget(0, 1, 0, 2, label)

    def test_budget_requires_positive_duration(self):
        for end in (2, 1):
            with self.subTest(end=end), self.assertRaisesRegex(ValueError, "positive duration"):
                budget(2, end, 0, 1)

    def test_later_gap_index(self):
        rows = [reading(i, i, i) for i in range(3)]
        first = budget(0, 1, 0, 1)
        # A matching final reading and budget must still agree with the preceding reading.
        for scope in OTHER_SCOPES:
            for last, label in ((scope, SCOPE), (SCOPE, scope), (scope, scope)):
                with self.subTest(last=last, label=label):
                    limits = [*rows[:2], reading(2, 2, 2, last)]
                    work = [first, budget(1, 2, 0, 1, label)]
                    with self.assertRaisesRegex(ValueError, r"\bgap 1\b.*scope"):
                        audit_counter_budget(limits, work)
        with self.assertRaisesRegex(ValueError, r"\bgap 1\b.*match"):
            audit_counter_budget(rows, [first, budget(1, 3, 0, 1)])

    def test_gap_edges(self):
        for a, b, x, y in ((1, 1, 0, 1), (1, 0, 0, 1), (0, 1, 0, 2), (0, 1, -1, 1)):
            with self.subTest(edges=(a, b, x, y)), self.assertRaisesRegex(ValueError, "gap 0"):
                audit_counter_budget([reading(a, 0, 2), reading(b, 0, 3)], [budget(x, y, 0, 1)])

    def test_invalid_records(self):
        rows, work = [reading(0, 0, 0), reading(1, 0, 1)], [budget(0, 1, 0, 1)]
        for r, g in (([rows[0], None], work), (rows, [(0, 1, 0, 1)])):
            with self.assertRaises(ValueError):
                audit_counter_budget(r, g)

    def test_time_types(self):
        class Stamp(int):
            pass
        for v in (True, 1., Fraction(1), Decimal(1), "1", None, Stamp(1)):
            with self.subTest(value=v):
                with self.assertRaises(ValueError):
                    reading(v, 0, 1)
                with self.assertRaises(ValueError):
                    budget(v, 2, 0, 1)
                with self.assertRaises(ValueError):
                    budget(0, v, 0, 1)

    def test_bad_units_and_limits(self):
        class Count(int):
            pass
        class Approx(float):
            pass

        class Dec(Decimal):
            pass

        class Ratio(Fraction):
            pass

        self.assertEqual(reading(0, -0., Decimal("-0.0")).high_j, 0)
        invalid = [-1, True, False, Approx(.5), Dec("1"), Ratio(1), float("inf"), float("nan"), "1",
                   Decimal("sNaN"), Decimal("1e-10001"), Decimal("1e10001"), Count(1)]
        for left, right in [(2, 1), (None, 4), *[(v, 4) for v in invalid], *[(0, v) for v in invalid]]:
            with self.subTest(limits=(left, right)):
                with self.assertRaises(ValueError):
                    reading(1, left, right)
                with self.assertRaises(ValueError):
                    budget(0, 1, left, right)
        with self.assertRaises(ValueError):
            reading(1, 1, None)
