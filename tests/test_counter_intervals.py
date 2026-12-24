"""Synthetic checks for a single interval shared across counter channels."""

import unittest
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction as F
from itertools import product

from joulewise.counter_intervals import Bounds, Channel, Windows, compare


def one(channel, elapsed=2000, clock="rational"):
    return compare({"a": channel}, elapsed, clock=clock)


def point(value):
    return Bounds(value, value)


class ComparisonTests(unittest.TestCase):
    def test_elapsed_endpoint_stays_open_at_an_equal_closed_power_limit(self):
        channel = Channel(0, 3, Bounds(1, 2))
        for elapsed in (Bounds(1500, 3000, low_closed=False),
                        Bounds(1500, 3000, high_closed=False)):
            with self.subTest(elapsed=elapsed):
                result = one(channel, elapsed)
                self.assertEqual(result.common, Windows(elapsed, elapsed))
                self.assertEqual(result.common.overlap_ns, elapsed)

    def test_only_one_falling_counter_can_leave_both_explanations_open(self):
        inputs = {"fall": Channel(9, 3, 2, 10), "rise": Channel(0, 3, Bounds(1, 5))}
        for names in (("fall", "rise"), ("rise", "fall")):
            with self.subTest(names=names):
                result = compare({k: inputs[k] for k in names}, Bounds(500, 3000),
                                 clock="integer")
                self.assertEqual(result.common, Windows(point(2000), point(750)))
                self.assertEqual(result.verdict, "ambiguous")

    def test_single_microjoule_drop_uses_both_rollover_recipes(self):
        result = one(Channel(3, 2, 2, 5), Bounds(1, 3000))
        self.assertEqual(result.channels[0].delta_uj, -1)
        self.assertEqual(result.common, Windows(point(2000), point(F(1000, 3))))
        self.assertEqual(result.verdict, "ambiguous")

    def test_one_microjoule_range_can_report_two_zeros(self):
        result = one(Channel(0, 0, 0, 1))
        self.assertEqual(result.out_of_range, ())
        self.assertEqual(result.common, Windows(point(2000), point(2000)))
        self.assertEqual(result.verdict, "ordinary")

    def test_shifted_clock_and_two_ordinary_anchors(self):
        inputs = {
            "x": Channel(0, 5, 2),
            "y": Channel(20, 29, Decimal("3.6")),
            "fall": Channel(9, 3, Decimal("1.6"), 10),
        }
        self.assertEqual(compare(inputs, 2499, clock="integer").verdict, "inconsistent")
        result = compare(inputs, Bounds(2499, 2501), clock="integer")
        self.assertEqual(result.verdict, "energy_only")
        self.assertEqual(result.common, Windows(point(2500), None))
        self.assertEqual(result.common.energy_ns.witness, 2500)
        inputs["fall"] = Channel(9, 3, Decimal("7.6"), 10)
        result = compare(inputs, Bounds(2499, 2501), clock="integer")
        self.assertEqual(result.verdict, "offset_only")
        self.assertEqual(result.common, Windows(None, point(2500)))
        self.assertEqual(result.channels[-1].delta_uj, -6)

    def test_two_different_witnesses_and_each_possible_anchor(self):
        inputs = {"fall": Channel(9, 3, 2, 10)}
        time = Bounds(500, 3000)
        result = compare(inputs, time, clock="integer")
        self.assertEqual(result.verdict, "ambiguous")
        self.assertEqual(result.common, Windows(point(2000), point(750)))
        self.assertIsNone(result.common.overlap_ns)
        for anchor, expected in ((Channel(0, 5, F(5, 2)), "energy_only"),
                                 (Channel(0, 3, 4), "offset_only")):
            result = compare(dict(inputs, anchor=anchor), time, clock="integer")
            self.assertEqual(result.verdict, expected)

    def test_one_microsecond_tie_and_wide_power_band_overlap(self):
        tie = one(Channel(9, 3, 4, 10), Bounds(900, 1100))
        self.assertEqual(tie.verdict, "ambiguous")
        self.assertEqual(tie.common.overlap_ns, point(1000))
        broad = one(Channel(9, 3, Bounds(2, 7), 10))
        self.assertEqual(broad.verdict, "ambiguous")
        self.assertEqual(broad.common.overlap_ns, point(2000))

    def test_individual_matches_cannot_mix_times(self):
        channels = {"a": Channel(0, 1, 1), "b": Channel(3, 7, 2),
                    "fall": Channel(9, 3, 2, 10)}
        result = compare(channels, Bounds(500, 3000), clock="rational")
        for row in result.channels:
            self.assertIsNotNone(row.windows.energy_ns)
            self.assertIsNotNone(row.windows.offset_ns)
        self.assertEqual(result.common, Windows(None, None))
        self.assertEqual(result.verdict, "inconsistent")

    def test_cannot_mix_recipes_within_one_row(self):
        result = compare({"a": Channel(9, 3, 2, 10), "b": Channel(9, 3, 7, 10)},
                         2000, clock="integer")
        self.assertEqual(result.verdict, "inconsistent")
        self.assertEqual(result.common, Windows(None, None))

    def test_different_rollover_amounts_and_reordered_channels(self):
        channels = {"a": Channel(9, 3, 2, 10), "b": Channel(18, 3, 3, 21),
                    "steady": Channel(8, 8, 0)}
        for order in (channels, dict(reversed(channels.items()))):
            result = compare(order, Bounds(700, 2100), clock="integer")
            self.assertEqual(result.common, Windows(point(2000), None))
            self.assertEqual(result.verdict, "energy_only")
            self.assertEqual(tuple(item.name for item in result.channels), tuple(order))

    def test_joint_witness_must_satisfy_every_channel(self):
        channels = {"a": Channel(0, 12, Bounds(3, 6, high_closed=False)),
                    "b": Channel(1, 7, Bounds(2, 4, low_closed=False))}
        result = compare(channels, Bounds(1000, 5000), clock="rational")
        joint = Bounds(2000, 3000, low_closed=False, high_closed=False)
        self.assertEqual(result.common, Windows(joint, joint))
        self.assertTrue(2000 < result.common.energy_ns.witness < 3000)
        self.assertEqual(result.verdict, "ordinary")

    def test_touching_open_intervals_have_no_common_time(self):
        left = Channel(0, 4, Bounds(2, 4, low_closed=False))
        right = Channel(0, 8, Bounds(2, 4))
        result = compare({"a": left, "b": right}, Bounds(1000, 4000), clock="rational")
        self.assertEqual(result.verdict, "inconsistent")
        closed = Channel(0, 4, Bounds(2, 4))
        result = compare({"a": closed, "b": right}, Bounds(1000, 4000), clock="rational")
        self.assertEqual(result.common.overlap_ns, point(2000))

    def test_decreasing_and_increasing_curves_respect_strict_bounds(self):
        decreasing = Channel(0, 12, Bounds(3, 6, low_closed=False, high_closed=False))
        increasing = Channel(19, 7, Bounds(14, 17, low_closed=False, high_closed=False), 20)
        time = Bounds(0, 5000, low_closed=False)
        for mode, wanted in (("rational", Bounds(2000, 4000, low_closed=False,
                                                 high_closed=False)),
                             ("integer", Bounds(2001, 3999))):
            self.assertEqual(one(decreasing, time, mode).common.energy_ns, wanted)
            self.assertEqual(one(increasing, time, mode).common.offset_ns, wanted)
        self.assertIsNone(one(increasing, 4000).common.offset_ns)
        self.assertIsNone(one(increasing, 2000).common.offset_ns)

    def test_rational_and_integer_domains_are_distinct(self):
        t = Bounds(F(1, 10), 2)
        counter = Channel(0, 1, 3000)
        self.assertEqual(one(counter, t).common.energy_ns, point(F(1, 3)))
        self.assertEqual(one(counter, t, "integer").verdict, "inconsistent")
        between = Bounds(6, 7, low_closed=False, high_closed=False)
        result = one(counter, between, "integer")
        self.assertEqual(result.verdict, "no_time")
        self.assertIsNone(result.elapsed_ns)
        self.assertEqual(one(Channel(0, 0, 0), Bounds(F(1, 3), F(10, 3)),
                             "integer").common.energy_ns, Bounds(1, 3))

    def test_missing_power_and_missing_rollover_are_not_matches(self):
        result = compare({"known": Channel(0, 1, 1), "missing": Channel(0, 0, None),
                          "unknown": Channel(4, 1, 0), "both": Channel(7, 2, None)},
                         Bounds(500, 2000), clock="integer")
        self.assertEqual(result.verdict, "incomplete")
        self.assertEqual(result.tested, Windows(point(1000), point(1000)))
        self.assertIsNone(result.common)
        self.assertEqual([r.missing for r in result.channels],
                         [(), ("power_w",), ("rollover_uj",), ("power_w", "rollover_uj")])
        self.assertTrue(all(r.windows is None for r in result.channels[1:]))
        empty = one(Channel(1, 0, 0))
        self.assertEqual(empty.verdict, "incomplete")
        self.assertIsNone(empty.tested)
        self.assertIsNone(empty.common)

    def test_partial_contradiction_stays_visible_without_full_verdict(self):
        channels = {"a": Channel(0, 1, 1), "b": Channel(0, 2, 1),
                    "unspecified": Channel(9, 3, 2)}
        result = compare(channels, Bounds(500, 3000), clock="integer")
        self.assertEqual(result.verdict, "incomplete")
        self.assertIsNone(result.common)
        self.assertEqual(result.tested, Windows(None, None))

    def test_zero_difference_and_zero_readings(self):
        time = Bounds(1, 9000)
        for reading in (0, Bounds(0, 1), Decimal("-0")):
            result = one(Channel(100, 100, reading, 2), time)
            self.assertEqual(result.common, Windows(time, time))
            self.assertEqual(result.verdict, "ordinary")
        for reading in (1, Bounds(0, 1, low_closed=False)):
            self.assertEqual(one(Channel(0, 0, reading), time).verdict, "inconsistent")
        self.assertEqual(one(Channel(0, 1, 0), time).verdict, "inconsistent")
        self.assertEqual(one(Channel(10, 4, 0, 6), time).common, Windows(time, point(1000)))
        self.assertEqual(one(Channel(10, 4, 0, 3), time).common, Windows(None, point(2000)))
        self.assertEqual(one(Channel(10, 4, 6, 6), time).verdict, "inconsistent")
        self.assertEqual(one(Channel(10, 4, 1, 6), 1200).verdict, "offset_only")

    def test_large_counter_exact_decimal_and_binary_inputs(self):
        base = 10**100
        decimal = one(Channel(base, base + 1, Decimal("0.1")), 10_000)
        self.assertEqual(decimal.verdict, "ordinary")
        self.assertEqual(one(Channel(base, base + 1, 0.1), 10_000).verdict, "inconsistent")
        self.assertEqual(one(Channel(0, 1, F(1000) / F(0.1)), 0.1).verdict, "ordinary")
        self.assertEqual(one(Channel(0, 1, 10000), Decimal("0.1")).verdict, "ordinary")
        wrap = 10**65
        self.assertEqual(one(Channel(wrap, 1, F(1, 2), wrap)).verdict, "energy_only")

    def test_inputs_and_results_are_immutable(self):
        inputs = {"a": Channel(0, 1, 1)}
        result = compare(inputs, 1000, clock="integer")
        inputs.clear()
        self.assertEqual(result.channels[0].name, "a")
        for obj, field in ((result, "tested"), (result.channels[0], "name"),
                           (result.tested, "energy_ns"), (result.elapsed_ns, "low"),
                           (Channel(1, 2, 1), "before_uj")):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, field, None)


class ProvenanceTests(unittest.TestCase):
    def test_inputs_and_snapped_ticks_can_be_reviewed_separately(self):
        elapsed = Bounds(F(3, 2), 4, high_closed=False)
        b = Bounds(100, 2000)
        inputs = {"x": Channel(0, 1, b, 3)}
        check = compare(inputs, elapsed, clock="integer")
        self.assertEqual(check.elapsed_ns, Bounds(2, 3))
        self.assertEqual(check.supplied_elapsed_ns, elapsed)
        self.assertEqual(check.channels[0].channel, inputs["x"])
        inputs.clear()
        self.assertEqual(check.channels[0].channel.power_w, b)
        self.assertTrue(check.channels[0].channel.within_rollover)
        self.assertEqual(check.out_of_range, ())
        self.assertEqual(check.common.energy_ns.witness, 2)
        self.assertEqual(one(Channel(0, 1, None), 1000).supplied_elapsed_ns, point(1000))

    def test_empty_clock_retains_both_bounds_and_input_channels(self):
        time = Bounds(0, 1, low_closed=False, high_closed=False)
        check = one(Channel(3, 2, None, 3), time, "integer")
        self.assertEqual(check.verdict, "no_time")
        self.assertEqual(check.supplied_elapsed_ns, time)
        self.assertIsNone(check.elapsed_ns)
        self.assertEqual(check.out_of_range, ("a",))
        self.assertEqual(check.channels[0].missing, ("power_w",))

    def test_range_flags_cover_both_endpoints_and_incomplete_rows(self):
        inputs = {"under": Channel(9, 0, 1, 10), "equal": Channel(1, 10, 9, 10),
                  "above": Channel(100, 95, 25, 10), "absent": Channel(0, 1, 1),
                  "missing": Channel(10, 1, None, 10)}
        result = compare(inputs, 1000, clock="integer")
        self.assertEqual(result.out_of_range, ("equal", "above", "missing"))
        self.assertIsNone(inputs["absent"].within_rollover)
        self.assertEqual(result.verdict, "incomplete")
        self.assertEqual(one(inputs["above"], 200).verdict, "energy_only")
        self.assertEqual(one(Channel(10, 4, 1, 3), 3000).verdict, "offset_only")
        self.assertFalse(one(Channel(10, 4, 1, 3), 3000).channels[0].channel.within_rollover)

    def test_in_range_positive_difference_can_have_wrapped(self):
        # Energy changes 4 and 16 at 2,000 ns both wrap once. A comparison
        # assuming changes below 10 cannot distinguish this from offset math.
        inputs = {"a": Channel(9, 3, 2, 10), "b": Channel(2, 8, 8, 10)}
        for c in inputs.values():
            self.assertEqual(c.before_uj + 2 * c.power_w.low, c.after_uj + c.rollover_uj)
        check = compare(inputs, Bounds(500, 3000), clock="integer")
        self.assertEqual(check.out_of_range, ())
        self.assertEqual(check.verdict, "offset_only")
        self.assertEqual(check.common.offset_ns, point(750))
        self.assertIsNone(check.common.energy_ns)
        self.assertEqual(compare(inputs, 2000, clock="integer").verdict, "inconsistent")

    def test_witness_is_a_feasible_value(self):
        self.assertEqual(Bounds(0, 100).witness, 0)
        self.assertEqual(Bounds(2, 5, low_closed=False).witness, F(7, 2))

    def test_windows_reject_unusable_values_at_construction(self):
        for v in ("bad", 3, False, (1, 2), object()):
            with self.assertRaises(ValueError):
                Windows(point(1), v)
            with self.assertRaises(ValueError):
                Windows(v, None)

    def test_large_decimal_endpoints_are_exact_without_text_conversion(self):
        power = Decimal("1E-4997")
        time = Decimal("1E+5000")
        check = one(Channel(1, 2, power), time)
        self.assertEqual(check.verdict, "ordinary")
        self.assertTrue(check.common.energy_ns.witness == 10**5000)
        self.assertTrue(check.channels[0].channel.power_w.low == F(1, 10**4997))
        for v in ("0E10001", "0E-10001"):
            with self.assertRaisesRegex(ValueError, "exponent"):
                Channel(1, 1, Decimal(v))


class ValidationTests(unittest.TestCase):
    def test_requires_exact_builtin_integers(self):
        class Count(int):
            pass

        for value in (True, False, Count(2), -1, 0.0, F(2), Decimal("2"), "2", [], None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    one(Channel(value, 0, None))
                with self.assertRaises(ValueError):
                    one(Channel(0, value, None))
                if value is not None:
                    with self.assertRaises(ValueError):
                        one(Channel(1, 1, None, value))
        with self.assertRaises(ValueError):
            one(Channel(2, 1, 0, 0))

    def test_rejects_bad_numbers_in_every_position(self):
        for value in (True, False, -1, "2", complex(2), [], float("nan"), float("inf"),
                      -float("inf"), Decimal("sNaN"), Decimal("Infinity"),
                      Decimal("1E10001"), Decimal("1E-10001")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    one(Channel(1, 0, value))
                with self.assertRaises(ValueError):
                    one(Channel(0, 1, 2), value)
                with self.assertRaises(ValueError):
                    Bounds(0, value)
                with self.assertRaises(ValueError):
                    Bounds(value, 0)

    def test_invalid_time_ranges_and_missing_clock(self):
        class Clock(str):
            pass

        channel = Channel(0, 1, 2)
        for time in (None, 0, Bounds(0, 1), (-1, 2)):
            with self.assertRaises(ValueError):
                one(channel, time)
        for mode in (True, None, "nearest", "integer_ns", [], Clock("integer")):
            with self.assertRaises(ValueError):
                one(channel, 1, mode)
        with self.assertRaises(TypeError):
            compare({"a": channel}, 1)
        with self.assertRaises(TypeError):
            compare({"a": channel}, clock="integer")

    def test_errors_identify_scalar_units(self):
        with self.assertRaisesRegex(ValueError, "elapsed_ns"):
            one(Channel(0, 0, 0), -1)
        with self.assertRaisesRegex(ValueError, "power_w"):
            Channel(0, 0, Decimal("NaN"))

    def test_missing_and_repeated_names_in_a_custom_mapping(self):
        class Readings(dict):
            def items(self):
                return iter(values)

        one_value = ("a", Channel(1, 1, 0))
        for values in ([], [one_value, one_value], [one_value]):
            with self.subTest(items=len(values)), self.assertRaises(ValueError):
                compare(Readings(a=one_value[1], b=one_value[1]), 1000, clock="integer")

    def test_invalid_bounds_and_channel_map(self):
        for flag, value in product(("low_closed", "high_closed"), (0, 1, None)):
            with self.subTest(flag=flag, value=value), self.assertRaises(ValueError):
                Bounds(1, 2, **{flag: value})
        for kwargs in ({"low_closed": 1}, {"high_closed": None},
                       {"low_closed": False}, {"high_closed": False}):
            with self.assertRaises(ValueError):
                Bounds(1, 1, **kwargs)
        with self.assertRaises(ValueError):
            Bounds(2, 1)
        for mapping in ({}, [], None, {" ": Channel(1, 1, 0)}, {1: Channel(1, 1, 0)},
                        {"a": (0, 1, 1)}, {"a": None}):
            with self.assertRaises(ValueError):
                compare(mapping, 1000, clock="integer")


def contains(window, t):
    return (window is not None
            and (t > window.low or (window.low_closed and t == window.low))
            and (t < window.high or (window.high_closed and t == window.high)))


def direct(channel, t, energy):
    delta = channel.after_uj - channel.before_uj
    power = F(1000 * delta, t)
    if delta < 0:
        power += F(1000 * channel.rollover_uj, t) if energy else channel.rollover_uj
    return contains(channel.power_w, power)


class OracleTests(unittest.TestCase):
    def test_integer_grid_against_direct_evaluation_at_each_tick(self):
        cases = 0
        for delta, rollover, (a, b), lc, hc in product(
                (-7, -3, 0, 5), (3, 7, 750), ((0, 1), (0, 250), (250, 750), (750, 1500)),
                (True, False), (True, False)):
            channel = Channel(7, 7 + delta, Bounds(a, b, low_closed=lc, high_closed=hc),
                              rollover)
            result = one(channel, Bounds(F(1, 2), F(41, 2)), "integer")
            for energy, window in ((True, result.common.energy_ns), (False, result.common.offset_ns)):
                matches = [t for t in range(1, 21) if direct(channel, t, energy)]
                expected = Bounds(min(matches), max(matches)) if matches else None
                self.assertEqual(window, expected, (channel, energy))
                if window is not None:
                    self.assertIn(window.witness, matches)
                cases += 1
        self.assertEqual(cases, 384)

    def test_rational_clock_against_direct_multichannel_evaluation(self):
        # Each curve is constant or monotone. Enumerate all boundary crossings,
        # returned endpoints and one probe in every gap, including strict edges.
        time = Bounds(F(1, 3), F(12_001, 3), high_closed=False)
        for delta, roll, lc, hc in product((-6, -2, 0, 4), (2, 4, 9), (True, False),
                                           (True, False)):
            channels = {
                "primary": Channel(6, 6 + delta, Bounds(0, 6, low_closed=lc, high_closed=hc), roll),
                "other": Channel(0, 3, Bounds(1, 4, high_closed=lc)),
                "fall": Channel(6, 2, Bounds(1, 6, low_closed=hc), 7),
            }
            result = compare(channels, time, clock="rational")
            for energy, window in ((True, result.common.energy_ns), (False, result.common.offset_ns)):
                probes = {time.low, time.high}
                for channel in channels.values():
                    d = channel.after_uj - channel.before_uj
                    m = channel.rollover_uj if d < 0 else 0
                    for w in (channel.power_w.low, channel.power_w.high):
                        if energy or w != m:
                            if energy and w == 0:
                                continue
                            root = F(1000 * (d + m), w) if energy else F(1000 * d, w - m)
                            if root > 0:
                                probes.add(root)
                if window is not None:
                    probes.update((window.low, window.witness, window.high))
                    self.assertTrue(contains(window, window.witness))
                sorted_probes = sorted(probes)
                probes.update((a + b) / 2 for a, b in zip(sorted_probes, sorted_probes[1:]))
                for t in probes:
                    expected = contains(time, t) and all(
                        direct(ch, t, energy) for ch in channels.values())
                    self.assertEqual(contains(window, t), expected, (channels, t, energy))


if __name__ == "__main__":
    unittest.main()
