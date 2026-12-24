"""Offline time coverage. All inputs are synthetic or recorded parser tests."""

import json
import math
import unittest
from dataclasses import replace

from joulewise.external import km003c_parse as meter
from joulewise.external.km003c_transport import audit_transport
from joulewise.external.km003c_windows import audit_window, audit_windows
from tests.external.test_km003c_parse import MS, NS, Synthetic, fixture


def stream(polls=50, *, count=10, skip_at=None, smc=None, **clock):
    sim = Synthetic(**clock)
    for i in range(polls):
        sim.poll(count, skip=(skip_at or {}).get(i, 0), smc=smc, vbus=20, watts=30)
    sim.lines.append({"k": "t", "polls": polls})
    return meter.parse_bytes(b"".join((json.dumps(x) + "\n").encode() for x in sim.lines))


class WindowTests(unittest.TestCase):
    def test_leading_gap_is_the_longest(self):
        s = stream()
        first = s.host_ns[0]
        for slots in (3, 11, 47):
            with self.subTest(slots=slots):
                start = first - slots * 20_000_000
                out = audit_window(s, start, first + 40_000_001)
                self.assertEqual(out["leading_missing"], slots)
                self.assertEqual(out["trailing_missing"], 0)
                self.assertEqual(out["interior_missing"], 0)
                self.assertEqual(out["max_sample_gap_ns"], first - start)
                self.assertEqual(out["samples"], 3)

    def test_missing_tail_with_no_drops_or_transport_caution(self):
        s = stream(smc={})
        t = s.host_ns[0]
        self.assertEqual(audit_transport(s)["cautions"], [])
        self.assertEqual(meter.integrate(s.host_ns, s.watts, t, t + 20*NS), (600, 500))
        out = audit_window(s, t, t + 20*NS)
        self.assertEqual((out["expected_slots"], out["samples"]), (1000, 500))
        self.assertEqual((out["missing_slots"], out["trailing_missing"]), (500, 500))
        self.assertEqual(out["max_sample_gap_ns"], 10*NS + 20*MS)
        self.assertEqual((out["polls"], out["battery_pairs"]), (50, 0))
        self.assertEqual(out["max_battery_gap_ns"], 20*NS)
        self.assertEqual(out["cautions"], ["missing_slots", "battery_unread"])

    def test_leading_interior_and_trailing_losses(self):
        s = stream(skip_at={25: 3})
        t = s.host_ns[0]
        out = audit_window(s, t - 2*20*MS, t + 507*20*MS)
        self.assertEqual(out["missing_slots"], 9)
        self.assertEqual((out["leading_missing"], out["interior_missing"],
                          out["trailing_missing"]), (2, 3, 4))
        self.assertEqual(out["max_sample_gap_ns"], 5*20*MS)
        self.assertGreaterEqual(out["max_battery_gap_ns"], 260*MS)
        self.assertEqual(out["cautions"], ["missing_slots"])

    def test_empty_is_distinct_from_no_grid_tick(self):
        s = stream()
        t = s.host_ns[0]
        for lo, hi, expected in ((t-NS, t, 50), (t+1, t+20*MS, 0), (t+20*NS, t+21*NS, 50)):
            out = audit_window(s, lo, hi)
            self.assertEqual(out["missing_slots"], expected)
            self.assertEqual(out["expected_slots"], expected)
            self.assertEqual(out["samples"], 0)
            self.assertIsNone(out["leading_missing"])
            self.assertIsNone(out["trailing_missing"])
            self.assertIsNone(out["interior_missing"])
            self.assertEqual(out["max_sample_gap_ns"], hi-lo)
            self.assertIn("no_samples", out["cautions"])
            self.assertEqual("missing_slots" in out["cautions"], bool(expected))

    def test_rounding_and_half_open_edges_for_every_rate(self):
        for rate in meter.STEP_MS:
            for slope in (999777.125, 1000123.875):
                s = stream(rate_idx=rate, b_ns_per_ms=slope, count=3)
                t, u = s.host_ns[13], s.host_ns[104]
                for a in (-1, 0, 1):
                    for b in (-1, 0, 1):
                        out = audit_window(s, t+a, u+b)
                        count = 91 - (a > 0) + (b > 0)
                        self.assertEqual((out["samples"], out["expected_slots"]), (count, count))
                        self.assertEqual(out["missing_slots"], 0)

    def test_one_sample_and_no_poll_in_window(self):
        s = stream()
        a = s.host_ns[0]
        out = audit_window(s, a, a+1)
        self.assertEqual((out["samples"], out["expected_slots"]), (1, 1))
        self.assertEqual(out["max_sample_gap_ns"], 1)
        self.assertEqual(out["polls"], 0)
        self.assertEqual(out["cautions"], ["battery_unread"])

    def test_far_extrapolation_does_not_enumerate_empty_slots(self):
        s = stream(rate_idx=3)
        t = s.host_ns[0]
        out = audit_window(s, t, t + 10**16)
        self.assertEqual(out["trailing_missing"], 10**10 - 500)

    def test_missing_battery_is_not_zero_current(self):
        s = stream()
        t, u = s.poll_ns[0], s.poll_ns[4]
        out = audit_window(s, t, u)
        self.assertEqual((out["polls"], out["battery_pairs"]), (4, 4))
        self.assertEqual(out["max_battery_gap_ns"], 200*MS)
        self.assertEqual(out["cautions"], [])
        for key, bad in (("B0AC", None), ("B0AC", True), ("B0AC", math.nan),
                         ("B0AV", 0), ("B0AV", -1), ("B0AV", "12"), ("B0AV", math.inf)):
            original = s.smc[1][key]
            s.smc[1][key] = bad
            out = audit_window(s, t, u)
            self.assertEqual(out["battery_pairs"], 3)
            self.assertEqual(out["max_battery_gap_ns"], 400*MS)
            self.assertEqual(out["cautions"], ["battery_partial"])
            s.smc[1][key] = original

    def test_recording_start_and_first_sample_are_different_origins(self):
        s = fixture("repo_live_50sps.jsonl")
        origins = [s.header["start_raw_ns"], s.host_ns[0]]
        windows = [(t, t + 20*NS) for t in origins]
        reports = audit_windows(s, iter(windows))
        self.assertEqual(reports, [audit_window(s, *w) for w in windows])
        self.assertEqual([r["expected_slots"] for r in reports], [1000, 1000])
        self.assertEqual([r["leading_missing"] for r in reports], [1, 0])
        self.assertEqual([r["samples"] for r in reports], [999, 1000])
        with self.assertRaises(ValueError):
            audit_windows(s, [windows[0], (100, 100)])

    def test_battery_pairs_can_be_sparse_even_if_all_polls_have_them(self):
        s = stream()
        start = s.host_ns[0]
        out = audit_window(s, start, start + 20*NS)
        self.assertEqual(out["polls"], out["battery_pairs"])
        self.assertEqual(out["max_battery_gap_ns"], 10*NS + 20*MS)
        self.assertEqual(out["cautions"], ["missing_slots"])

    def test_worked_example_and_recorded_slices(self):
        s = fixture("repo_live_50sps.jsonl")
        t = s.host_ns[0]
        for a, b, count, pairs in ((0, 10, 500, 50), (12, 17, 250, 25)):
            out = audit_window(s, t+a*NS, t+b*NS)
            self.assertEqual((out["samples"], out["expected_slots"]), (count, count))
            self.assertEqual(out["battery_pairs"], pairs)
            self.assertEqual(out["cautions"], [])
        for name in ("plain50_slice.jsonl", "redelivery1000_slice.jsonl"):
            s = fixture(name)
            out = audit_window(s, s.host_ns[0], s.host_ns[-1]+1)
            self.assertEqual(out["samples"], len(s.host_ns))
            self.assertEqual(out["missing_slots"], 0)
            self.assertEqual(out["cautions"], ["battery_unread"])

    def test_invalid_boundaries_and_no_fit(self):
        s = stream()
        for start, end in ((0, 0), (5, 4), (True, 2), (0, True), (0, 2.), (-1, 1), (0, 2**63)):
            with self.assertRaises(ValueError):
                audit_window(s, start, end)
        for absent in (stream(1), meter.parse_bytes(b"")):
            with self.assertRaises(ValueError):
                audit_window(absent, 0, NS)
        for bad in (0, -1, math.inf, math.nan):
            s.fit.b_ns_per_ms = bad
            with self.assertRaises(ValueError):
                audit_window(s, 0, NS)

    def test_rounding_collapses_distinct_device_ticks(self):
        s = stream(rate_idx=3)
        s.fit.a_ns = float(2**57)
        s.fit.b_ns_per_ms = 1.
        s.host_ns = [s.fit.host_ns(d) for d in s.samples.dev_ms]
        self.assertEqual(s.host_ns[0], s.host_ns[1])
        with self.assertRaises(ValueError):
            audit_window(s, 2**57, 2**57 + NS)

    def test_unobserved_grid_ticks_can_collapse_despite_distinct_samples(self):
        for start, skip, boundary in ((10**16, 1, 10**16), (0, 0, 2**62)):
            sim = Synthetic(start_ns=start, rate_idx=3, b_ns_per_ms=1., latency_ms=0.)
            sim.poll(1, rtt_ms=0.)
            sim.poll(1, rtt_ms=0., skip=skip)
            payload = "".join(json.dumps(row) + "\n" for row in sim.lines)
            s = meter.parse_bytes(payload.encode())
            self.assertLess(s.host_ns[0], s.host_ns[1])
            with self.assertRaisesRegex(ValueError, "precision"):
                audit_window(s, boundary, boundary + 1)

    def test_spacing_at_the_precision_floor(self):
        s = stream(rate_idx=3)
        self.assertEqual(s.samples.step_ms, 1)
        floor = 32_768.0
        for step in (math.nextafter(floor, 0.0), floor, math.nextafter(floor, math.inf)):
            with self.subTest(step=step):
                fit = replace(s.fit, a_ns=2**43, b_ns_per_ms=step)
                shifted = replace(s, fit=fit, host_ns=[fit.host_ns(t) for t in s.samples.dev_ms])
                window = (shifted.host_ns[0], shifted.host_ns[21])
                if step < floor:
                    with self.assertRaisesRegex(ValueError, "precision"):
                        audit_windows(shifted, [window])
                else:
                    out, = audit_windows(shifted, [window])
                    self.assertEqual((out["samples"], out["expected_slots"]), (21, 21))

    def test_batch_checks_stream_before_reading_windows(self):
        def unexpected():
            self.fail("invalid stream should fail before reading windows")
            yield (1, 2)

        s = stream()
        for bad in (replace(s, fit=None), replace(s, watts=[]), replace(s, smc=s.smc[1:])):
            for windows in ([], unexpected(), [(1, 2)]):
                with self.assertRaises(ValueError):
                    audit_windows(bad, windows)

    def test_one_millisecond_grid_at_largest_supported_clock(self):
        s = stream(rate_idx=3, start_ns=0, latency_ms=0., count=10)
        end = 2**63 - 1
        out = audit_window(s, end - 10**9, end)
        self.assertEqual(out["expected_slots"], 1000)

    def test_bad_counters_and_inconsistent_vectors(self):
        for case in ("moved", "off_grid", "duplicate", "truncated", "polls", "unsorted"):
            s = stream()
            if case == "moved":
                s.host_ns[3] += 1
            if case == "off_grid":
                s.samples.dev_ms[3] += 1
                s.host_ns[3] = s.fit.host_ns(s.samples.dev_ms[3])
            if case == "duplicate":
                s.samples.dev_ms[3] = s.samples.dev_ms[2]
                s.host_ns[3] = s.host_ns[2]
            if case == "truncated":
                s.watts.pop()
            if case == "polls":
                s.smc.pop()
            if case == "unsorted":
                s.poll_ns[2] = s.poll_ns[1] - 1
            with self.assertRaises(ValueError, msg=case):
                audit_window(s, 0, NS)
