"""Reweight complete request slots and check against explicit schedule replay."""

import unittest
from collections import Counter
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction as F
from itertools import chain, product
from types import MappingProxyType

from joulewise.power_reference import PowerInterval
from joulewise.power_stages import (
    PowerMix, PowerStage, VisitSummary, summarize_power_mix, summarize_power_stages,
)


def capture(slots, *, width=10**9, start=0):
    """Make a trace with one visit per slot, including repeated adjacent labels."""
    t = start
    stages = []
    readings = []
    for label, values in slots:
        for value in values:
            readings.append(PowerInterval(t, t + width, value))
            t += width
        stages.append(PowerStage(label, t))
    return summarize_power_stages(readings, start_ns=start, window_ns=width, stages=stages)


class PowerMixTests(unittest.TestCase):
    def test_guide_reversal(self):
        # Identical recorded moments can hide opposite preferences at new mixes.
        profiles = {
            "together": (30, (10, 10, 10, 10)),
            "split": (10, (30, 30, 10, 10)),
        }
        for label, count, seconds, joules, mean, within, between, total in [
            ("together", 2, 2, F(100, 3), F(50, 3), 0, F(800, 9), F(800, 9)),
            ("split", 2, 2, F(100, 3), F(50, 3), F(200, 3), F(200, 9), F(800, 9)),
            ("together", 1, F(5, 2), 35, 14, 0, 64, 64),
            ("split", 1, F(5, 2), 45, 18, 80, 16, 96),
            ("together", 4, F(8, 5), 32, 20, 0, 100, 100),
            ("split", 4, F(8, 5), 24, 15, 50, 25, 75),
        ]:
            with self.subTest(label=label, count=count):
                short, long = profiles[label]
                trace = capture([("S", [short]), ("L", long), ("S", [short])])
                mix = summarize_power_mix(trace.visits, requests={"S": count, "L": 1})
                self.assertEqual(mix, PowerMix(seconds, joules, mean, within, between))
                self.assertEqual(mix.variance_w2, total)
                for field in (*vars(mix).values(), mix.variance_w2):
                    self.assertIs(type(field), F)
                with self.assertRaises(FrozenInstanceError):
                    mix.mean_w = F(1)

    def test_repeats_share_requests_equally_even_when_lengths_differ(self):
        visits = capture([("a", [2, 4]), ("a", [9]), ("b", [1, 1, 7])]).visits
        expected = PowerMix(F(2), F(8), F(4), F(13, 3), F(5))
        for a, b in [(2, 1), (F(2, 13), F(1, 13)), (.5, .25),
                     (Decimal("0.6"), Decimal("0.3")), (10**120, 5 * 10**119)]:
            mix = summarize_power_mix(reversed(visits), requests=MappingProxyType({"b": b, "a": a}))
            self.assertEqual(mix, expected)
        # A zero weight leaves both of a's visits. Their different means still matter.
        self.assertEqual(summarize_power_mix(visits, requests={"a": 1, "b": 0}),
                         PowerMix(F(3, 2), F(15, 2), F(5), F(2, 3), F(8)))

    def test_pooling_agrees_with_repeated_raw_windows(self):
        labels = ("a", "b", "c")
        groups = ([("a", [1, 4]), ("a", [0]), ("a", [9, 12, 4])],
                  [("b", [0, 0, 0]), ("b", [7, 4])],
                  [("c", [2, 5, 6, 9])])
        trace = capture(chain.from_iterable(groups), width=7, start=-12)
        for counts in product(range(3), repeat=3):
            if not any(counts):
                continue
            # Scale by six so each visit gets an integer number of slots.
            rows = [slot for group, w in zip(groups, counts)
                    for slot in group for _ in range(6 * w // len(group))]
            replay = capture(rows, width=7, start=103)
            got = summarize_power_mix(trace.visits, requests=dict(zip(labels, counts)))
            self.assertEqual(got.mean_slot_s, F(replay.total.windows * 7, len(rows) * 10**9))
            self.assertEqual(got.energy_per_slot_j, replay.total.energy_j / len(rows))
            self.assertEqual(got.mean_w, replay.total.mean_w)
            self.assertEqual(got.within_slot_w2, replay.within_visit_w2)
            self.assertEqual(got.between_slots_w2, replay.between_visits_w2
                             + replay.between_configurations_w2)
            self.assertEqual(got.variance_w2, replay.total.variance_w2)

    def test_peak_constrains_both_ends_of_the_variance_range(self):
        # The first four-window visit minimizes and the second maximizes
        # variance at 10 W summed across the four means and a 4 W peak.
        a, b = capture([("a", [4, 2, 2, 2]), ("b", [4, 4, 2, 0])]).visits
        self.assertEqual((a.variance_w2, b.variance_w2), (F(3, 4), F(11, 4)))
        for visit in (a, b):
            got = summarize_power_mix([visit], requests={visit.label: 1})
            self.assertEqual(got.variance_w2, visit.variance_w2)
        for variance in (a.variance_w2 - F(1, 10**30), b.variance_w2 + F(1, 10**30)):
            with self.assertRaisesRegex(ValueError, "variance"):
                summarize_power_mix([replace(a, variance_w2=variance)], requests={"a": 1})
        one = capture([("only", [9]), ("idle", [0])]).visits[0]
        with self.assertRaisesRegex(ValueError, "variance"):
            summarize_power_mix([replace(one, variance_w2=F(1))], requests={"only": 1})

    def test_sum_simultaneous_loads_before_reweighting(self):
        def readings(values):
            return (PowerInterval(i, i + 1, x) for i, x in enumerate(values))

        # Identical per-device moments. Loads alternate for a and coincide for b.
        trace = summarize_power_stages(
            readings([0, 6, 0, 6]), readings([6, 0, 0, 6]),
            start_ns=0, window_ns=1, stages=[PowerStage("a", 2), PowerStage("b", 4)],
        )
        mixed = summarize_power_mix(trace.visits, requests={"a": 3, "b": 1})
        self.assertEqual(mixed.mean_w, 6)
        self.assertEqual(mixed.within_slot_w2, 9)
        self.assertEqual(mixed.between_slots_w2, 0)
        self.assertEqual(mixed.energy_per_slot_j, F(12, 10**9))

    def test_recordings_may_have_unrelated_clocks(self):
        a = capture([("first", [0]), ("rest", [0])], start=-100).visits[0]
        b = capture([("first", [3]), ("rest", [0])], start=91).visits[0]
        self.assertEqual(summarize_power_mix([a], requests={"first": 1}),
                         PowerMix(F(1), F(0), F(0), F(0), F(0)))
        self.assertEqual(summarize_power_mix([a, b], requests={"first": 1}),
                         PowerMix(F(1), F(3, 2), F(3, 2), F(0), F(9, 4)))

    def test_decimal_and_binary_float_weights_keep_their_values(self):
        a, b = capture([("a", [1]), ("b", [0])]).visits
        for weight in (.1, Decimal(".1")):
            result = summarize_power_mix([a, b], requests={"a": weight, "b": 1})
            self.assertEqual(result.mean_w, F(weight) / (F(weight) + 1))

    def test_requires_a_positive_mix_with_the_same_labels(self):
        class Key(StrEnum):
            A = "a"
        visits = capture([("a", [1]), ("b", [2])]).visits
        for invalid in (None, 3, [("a", 1), ("b", 1)], {}, {"a": 1},
                        {"a": 0, "b": 0}, {"a": 1, "b": 2, "c": 0},
                        {Key.A: 1, "b": 1}, {"a": 1, 2: 1}):
            with self.subTest(requests=invalid), self.assertRaises(ValueError):
                summarize_power_mix(visits, requests=invalid)
        for w in (-1, True, None, "2", float("inf"), float("nan"), Decimal("-0.01"),
                  Decimal("sNaN"), F(-1, 2), Decimal("1e10001")):
            with self.subTest(w=w), self.assertRaises(ValueError):
                summarize_power_mix(visits, requests={"a": 2, "b": w})

    def test_snapshots_each_input_field_before_advancing_the_iterator(self):
        counts = Counter()

        class Once(VisitSummary):
            def __getattribute__(self, name):
                if name in VisitSummary.__dataclass_fields__:
                    counts[name] += 1
                    if counts[name] > 1:
                        raise AssertionError(f"second read of {name}")
                return super().__getattribute__(name)

        a, b = capture([("a", [2, 4]), ("b", [6])]).visits

        def source():
            yield Once(**vars(a))
            self.assertEqual(counts, Counter(vars(a).keys()))
            yield b

        self.assertEqual(summarize_power_mix(source(), requests={"a": 1, "b": 1}),
                         summarize_power_mix([a, b], requests={"a": 1, "b": 1}))

    def test_rejects_invalid_fields_even_when_moments_would_balance(self):
        class Label(StrEnum):
            A = "a"

        class Count(int):
            pass

        class Power(F):
            pass

        a, idle = capture([("a", [1]), ("idle", [0, 0])]).visits
        for change in [
            dict(mean_w=F(-1), peak_mean_w=F(-1), energy_j=F(-1)),
            dict(label=Label.A), dict(windows=Count(1)), dict(start_ns=Count(0)),
            dict(end_ns=Count(a.end_ns)),
            *({k: Power(v)} for k, v in vars(a).items() if type(v) is F),
            *({k: float(v)} for k, v in vars(a).items() if type(v) is F),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize_power_mix([replace(a, **change)], requests={"a": 1})
        for change in [dict(variance_w2=F(1)), dict(end_ns=idle.start_ns - 2 * 10**9)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize_power_mix([replace(idle, **change)], requests={"idle": 1})

    def test_rejects_incompatible_or_inconsistent_visits_even_at_zero_weight(self):
        report = capture([("a", [1]), ("b", [2, 4])])
        a, b = report.visits
        for invalid in ([], None, [report.total], report.configurations, ["a", b]):
            with self.assertRaises(ValueError):
                summarize_power_mix(invalid, requests={"a": 1, "b": 1})
        for change in [
            dict(label=""), dict(label=" b"), dict(label=None), dict(windows=True),
            dict(windows=0), dict(start_ns=False), dict(end_ns=b.start_ns),
            dict(end_ns=b.end_ns + 1), dict(end_ns=float(b.end_ns)),
            dict(windows=1, peak_mean_w=F(3), variance_w2=F(0)),  # different width
            dict(energy_j=F(5)), dict(mean_w=3.0), dict(variance_w2=F(-1)),
            dict(peak_mean_w=F(2)), dict(peak_mean_w=F(7)),
            dict(variance_w2=F(0)), dict(variance_w2=F(2)),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize_power_mix([a, replace(b, **change)], requests={"a": 1, "b": 0})


if __name__ == "__main__":
    unittest.main()
