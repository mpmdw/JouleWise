"""A power trace can move because of activity or a different allocation."""

import unittest
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction
from enum import StrEnum

from joulewise.power_reference import PowerInterval
from joulewise.power_stages import (
    ConfigurationSummary, PowerStage, VisitSummary, summarize_power_stages,
)


def windows(values, start_ns=0, width_ns=1_000_000_000):
    return [PowerInterval(start_ns + i * width_ns, start_ns + (i + 1) * width_ns, v)
            for i, v in enumerate(values)]


def report(*streams, start_ns=0, window_ns=1_000_000_000, stages=None):
    if stages is None:
        stages = (PowerStage("A", start_ns + window_ns), PowerStage("B", start_ns + 2 * window_ns))
    return summarize_power_stages(*streams, start_ns=start_ns, window_ns=window_ns, stages=stages)


class PowerStagesTests(unittest.TestCase):
    def test_return_visit_and_unequal_durations(self):
        # In visit order: [1,3], [10,10,10], [6]. Window-weighted means
        # for A, B and the entire span are 10/3, 10 and 20/3 respectively.
        stages = [PowerStage("A", 2), PowerStage("B", 5), PowerStage("A", 6)]
        s = report(windows([1, 3, 10, 10, 10, 6], width_ns=1), stages=iter(stages), window_ns=1)
        self.assertEqual(s.total.windows, 6)
        self.assertEqual(s.total.mean_w, Fraction(20, 3))
        self.assertEqual(s.total.energy_j, Fraction(40, 10**9))
        self.assertEqual(s.total.peak_mean_w, 10)
        self.assertEqual(s.total.variance_w2, Fraction(346, 6) - Fraction(400, 9))
        self.assertEqual([(v.label, v.start_ns, v.end_ns, v.windows) for v in s.visits],
                         [("A", 0, 2, 2), ("B", 2, 5, 3), ("A", 5, 6, 1)])
        self.assertEqual([(v.label, v.windows, v.mean_w) for v in s.configurations],
                         [("A", 3, Fraction(10, 3)), ("B", 3, 10)])
        self.assertEqual(s.visits[0].variance_w2, 1)
        self.assertEqual(s.visits[2].variance_w2, 0)
        self.assertEqual(s.configurations[0].variance_w2, Fraction(38, 9))
        self.assertEqual(s.configurations[0].peak_mean_w, 6)
        self.assertEqual(s.configurations[1].energy_j, Fraction(30, 10**9))
        self.assertEqual(s.within_visit_w2, Fraction(1, 3))
        self.assertEqual(s.between_visits_w2, Fraction(16, 9))
        self.assertEqual(s.between_configurations_w2, Fraction(100, 9))
        self.assertEqual(s.total.variance_w2,
                         s.within_visit_w2 + s.between_visits_w2 + s.between_configurations_w2)

    def test_opposing_loads_cancel_within_one_visit(self):
        # Neither input is steady during A, but the paired total is 7, 7, 2.
        stages = [PowerStage("A", 2), PowerStage("B", 3)]
        s = report(windows([0, 7, 1], width_ns=1), windows([7, 0, 1], width_ns=1),
                   window_ns=1, stages=stages)
        self.assertEqual([v.peak_mean_w for v in s.visits], [7, 2])
        self.assertEqual([v.variance_w2 for v in s.visits], [0, 0])
        self.assertEqual(s.total.peak_mean_w, 7)
        self.assertEqual(s.total.variance_w2, Fraction(50, 9))
        self.assertEqual(s.within_visit_w2, 0)
        self.assertEqual(s.between_configurations_w2, Fraction(50, 9))

    def test_peak_can_precede_the_end_of_every_visit(self):
        plan = [PowerStage("A", 2), PowerStage("B", 4), PowerStage("A", 6)]
        s = report(windows([12, 1, 9, 4, 8, 2], width_ns=1), stages=plan, window_ns=1)
        self.assertEqual(s.total.peak_mean_w, 12)
        self.assertEqual([c.peak_mean_w for c in s.configurations], [12, 9])
        self.assertEqual([v.peak_mean_w for v in s.visits], [12, 9, 8])

    def test_same_label_can_have_separate_visits(self):
        stages = [PowerStage("A", 2), PowerStage("A", 4)]
        s = report(windows([0, 2, 8, 10], width_ns=1), stages=stages, window_ns=1)
        self.assertEqual(len(s.configurations), 1)
        self.assertEqual(len(s.visits), 2)
        self.assertEqual((s.within_visit_w2, s.between_visits_w2, s.between_configurations_w2),
                         (1, 16, 0))
        self.assertEqual(s.configurations[0].variance_w2, 17)

    def test_sum_of_simultaneous_loads_preserves_covariance(self):
        a = windows([0, 7])
        flat = report(a, windows([7, 0]))
        self.assertEqual(flat.total.variance_w2, 0)
        self.assertEqual(flat.total.energy_j, 14)
        rising = report(a, a)
        self.assertEqual(rising.between_configurations_w2, 49)
        self.assertEqual(rising.between_visits_w2, 0)
        self.assertEqual(rising.within_visit_w2, 0)
        self.assertEqual(rising.total.peak_mean_w, 14)

    def test_native_support_may_differ_but_cannot_be_split(self):
        fine = (PowerInterval(l, r, x) for l, r, x in [(-4, -3, 2), (-3, 0, 6), (0, 4, 4)])
        wide = iter([PowerInterval(-4, 0, 2), PowerInterval(0, 4, 3)])
        s = report(fine, wide, start_ns=-4, window_ns=4)
        self.assertEqual(s.total.mean_w, 7)
        self.assertEqual(s.total.energy_j, Fraction(56, 10**9))
        self.assertEqual(s.total.variance_w2, 0)
        with self.assertRaises(ValueError):
            report([PowerInterval(-4, 1, 2), PowerInterval(1, 4, 5)], start_ns=-4, window_ns=4)

    def test_labels_have_first_appearance_order(self):
        stages = [PowerStage(a, i) for i, a in enumerate(("Z", "b", "A", "Z", "b"), 1)]
        s = report(windows(range(5), width_ns=1), stages=stages, window_ns=1)
        self.assertEqual([x.label for x in s.configurations], ["Z", "b", "A"])
        self.assertEqual([x.windows for x in s.configurations], [2, 2, 1])
        self.assertEqual(s.total.energy_j, sum(c.energy_j for c in s.configurations))

    def test_exact_small_contributions_and_offsets(self):
        huge = 2**200
        s = report(windows([huge, huge]), windows([Decimal("0.1"), Fraction(3, 10)]))
        self.assertEqual(s.total.mean_w, huge + Fraction(1, 5))
        self.assertEqual(s.total.variance_w2, Fraction(1, 100))
        self.assertEqual(s.between_configurations_w2, Fraction(1, 100))
        f = report(windows([.1, Decimal("0.1")]))
        self.assertEqual(f.total.variance_w2, (Fraction(.1) - Fraction(1, 10))**2 / 4)
        self.assertIsInstance(s.total.mean_w, Fraction)
        self.assertIsInstance(s.total.variance_w2, Fraction)

    def test_records_must_fill_exact_span_on_every_channel(self):
        good = windows([4, 5], width_ns=2)
        for bad in (None, [], good[:-1], good[1:], good[::-1], good + [PowerInterval(4, 5, 1)],
                    [PowerInterval(0, 1, 1), good[1]], [good[0], PowerInterval(1, 4, 1)],
                    [good[0], object()], [good[0], PowerInterval(2, 4, -1)],
                    [good[0], PowerInterval(2, 4, float("nan"))],
                    [good[0], PowerInterval(2, 4, True)]):
            for channels in ((good, bad), (bad, good)):
                with self.subTest(channels=channels), self.assertRaises(ValueError):
                    report(*channels, window_ns=2)

    def test_channel_reading_waits_for_all_iterators_then_advances_by_window(self):
        seen = []

        def channel(label):
            for interval in windows([3, 4, 5], width_ns=1):
                seen.append((label, interval.start_ns))
                yield interval

        with self.assertRaisesRegex(ValueError, "channel 1 must be iterable"):
            report(channel("a"), None)
        self.assertEqual(seen, [])

        stages = [PowerStage("A", 1), PowerStage("B", 3)]
        report(channel("a"), channel("b"), window_ns=1, stages=stages)
        for i in range(3):
            self.assertCountEqual(seen[2 * i:2 * i + 2], [("a", i), ("b", i)])

    def test_exhaust_all_inputs_even_when_last_window_closed(self):
        def invalid_tail():
            yield from windows([1, 4])
            raise RuntimeError("reader failed")
        for channels in ((invalid_tail(), windows([2, 3])), (windows([2, 3]), invalid_tail())):
            with self.assertRaisesRegex(RuntimeError, "reader failed"):
                report(*channels)

    def test_bad_plan_is_rejected_before_reading(self):
        def untouched():
            raise AssertionError("consumed data")
            yield
        a, b = PowerStage("A", 2), PowerStage("B", 4)
        for stages in (None, (), (a,), (a, a), (b, a), (a, "B"), (a, PowerStage("A", 3)),
                       (PowerStage("a", 0), b), (PowerStage("a", -2), b),
                       (PowerStage("a", 2.0), b), (PowerStage("a", True), b),
                       *((PowerStage(x, 2), b) for x in ("", " ", " A", "B ", None, 3, []))):
            with self.subTest(stages=stages), self.assertRaises(ValueError):
                summarize_power_stages(untouched(), stages=stages, start_ns=0, window_ns=2)

    def test_grid_types_when_each_value_would_fit(self):
        class Integer(int):
            pass

        class Label(str):
            pass

        samples = windows([2, 3], width_ns=1)
        for start, width, label, end in (
            (0, 1, "A", True), (0, 1, "A", Integer(1)),
            (Integer(0), 1, "A", 1), (0, Integer(1), "A", 1),
            (0, 1, Label("A"), 1),
        ):
            stages = (PowerStage(label, end), PowerStage("B", 2))
            with self.subTest(start=start, width=width, stages=stages), self.assertRaises(ValueError):
                report(samples, start_ns=start, window_ns=width, stages=stages)

    def test_schedule_and_results_are_immutable(self):
        plan = (PowerStage("A", 1), PowerStage("B", 2))
        s = report(windows([2, 3], width_ns=1), window_ns=1, stages=plan)
        self.assertIsInstance(s.visits, tuple)
        self.assertIsInstance(s.configurations, tuple)
        for record, field in ((plan[0], "end_ns"), (s, "total"), (s.total, "windows"),
                              (s.visits[0], "label"), (s.configurations[0], "label")):
            with self.subTest(record=record), self.assertRaises(FrozenInstanceError):
                setattr(record, field, getattr(record, field))

    def test_reader_errors_keep_their_original_type(self):
        def broken():
            yield PowerStage("one", 2)
            raise TypeError("could not read the next stage")
        with self.assertRaisesRegex(TypeError, "could not read the next stage"):
            report(windows([1, 1], width_ns=2), window_ns=2, stages=broken())

    def test_schedule_snapshots_fields_before_requesting_the_next_item(self):
        class Once(PowerStage):
            def __getattribute__(self, field):
                if field in ("end_ns", "label"):
                    if field in fields:
                        raise AssertionError("stage fields were read again")
                    fields.add(field)
                return super().__getattribute__(field)

        fields = set()

        def plan():
            yield Once("A", 1)
            self.assertEqual(fields, {"end_ns", "label"})
            fields.clear()
            yield Once("B", 2)
            self.assertEqual(fields, {"end_ns", "label"})

        s = report(windows([2, 4], width_ns=1), window_ns=1, stages=plan())
        self.assertEqual([v.label for v in s.visits], ["A", "B"])
        self.assertEqual(fields, {"end_ns", "label"})
        self.assertEqual(s.total.windows, 2)

    def test_visit_is_not_a_pooled_configuration(self):
        s = report(windows([0, 0]))
        self.assertIsInstance(s.visits[0], VisitSummary)
        self.assertNotIsInstance(s.visits[0], ConfigurationSummary)
        self.assertIsInstance(s.configurations[0], ConfigurationSummary)
        for entry in (s.total, *s.visits, *s.configurations):
            for value in (entry.peak_mean_w, entry.mean_w, entry.energy_j, entry.variance_w2):
                self.assertIs(type(value), Fraction)
                self.assertEqual(value, 0)
        for value in (s.within_visit_w2, s.between_visits_w2, s.between_configurations_w2):
            self.assertIs(type(value), Fraction)
            self.assertEqual(value, 0)

    def test_built_in_labels_are_case_sensitive(self):
        class Label(StrEnum):
            A = "A"
        for bad in (Label.A, "a\t", "\nb"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                report(windows([1, 2], width_ns=1), window_ns=1,
                       stages=[PowerStage(bad, 1), PowerStage("b", 2)])
        s = report(windows([1, 2], width_ns=1), window_ns=1,
                   stages=[PowerStage("a", 1), PowerStage("A", 2)])
        self.assertEqual([c.label for c in s.configurations], ["a", "A"])

    def test_repeated_placement_on_a_shifted_two_channel_grid(self):
        start = 2**62 + 3
        second = 1_000_000_000
        s = report(windows([8, 12, 9, 14, 16, 18], start), windows([2, 2, 13, 2, 2, 2], start),
                   start_ns=start, stages=[PowerStage("A", start + 2*second),
                                           PowerStage("split", start + 3*second),
                                           PowerStage("A", start + 6*second)])
        self.assertEqual(s.total.energy_j, 100)
        self.assertEqual(s.total.variance_w2, Fraction(140, 9))
        self.assertEqual([v.energy_j for v in s.visits], [24, 22, 54])
        self.assertEqual([v.mean_w for v in s.visits], [12, 22, 18])
        self.assertEqual([v.start_ns - start for v in s.visits], [0, 2*second, 3*second])
        self.assertEqual(s.within_visit_w2, Fraction(8, 3))
        self.assertEqual(s.between_visits_w2, Fraction(36, 5))
        self.assertEqual(s.between_configurations_w2, Fraction(256, 45))

    def test_missing_load_and_bad_grid(self):
        with self.assertRaises(ValueError):
            report()
        for field, value in (("start_ns", 0.0), ("start_ns", False),
                             ("window_ns", 0), ("window_ns", -1), ("window_ns", True),
                             ("window_ns", 1.0), ("window_ns", None)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                report(windows([1, 2], width_ns=1), stages=[PowerStage("A", 1), PowerStage("B", 2)],
                       **{"window_ns": 1, field: value})

    def test_shared_iterators_are_rejected_before_reading(self):
        it = iter(windows([1, 2]))
        with self.assertRaisesRegex(ValueError, "iterator"):
            report(it, windows([1, 2]), it)
        self.assertEqual(len(list(it)), 2)
