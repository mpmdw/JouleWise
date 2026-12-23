"""Transport stress cases. No USB, clock or hardware calls."""

import json
import math
import unittest

from joulewise.external import km003c_parse as meter
from joulewise.external.km003c_transport import audit_transport, poll_margin
from tests.external.test_km003c_parse import Synthetic, fixture


def stream(count=20, *, size=63, period_ms=200, configured_ms=200, rtt_ms=1):
    sim = Synthetic(rate_idx=3)
    sim.lines[0]["poll_s"] = configured_ms / 1000
    for index in range(count):
        sim.poll(size)
        rx = sim.start_ns + (index + 1) * period_ms * 10**6
        sim.lines[-1].update(rx=rx, tx=rx - rtt_ms * 10**6)
    payload = "".join(json.dumps(line) + "\n" for line in sim.lines)
    return meter.parse_bytes(payload.encode())


class TransportTests(unittest.TestCase):
    def test_capacity_at_all_rates(self):
        self.assertEqual(poll_margin(2, .2), 62.6)
        self.assertEqual(poll_margin(10, .2), 61)
        self.assertEqual(poll_margin(50, .2), 53)
        self.assertEqual(poll_margin(1000, .2), -137)
        self.assertEqual(poll_margin(1000, .063), 0)
        self.assertEqual(poll_margin(1000, .04), 23)

    def test_all_full_backlog_can_fool_residual_and_drop_checks(self):
        s = stream()
        self.assertEqual(meter.drops(s.samples)["dropped"], 0)
        self.assertAlmostEqual(s.fit.stats["excess_latency_ms_max"], 0)
        self.assertEqual(s.samples.dev_ms[-1], 1259)
        self.assertAlmostEqual((s.host_ns[-1] - s.host_ns[0]) / 1e9, 1.259 * 200 / 63)
        out = audit_transport(s)
        self.assertEqual(out["full_replies"], 20)
        self.assertEqual(out["configured_spare_samples"], -137)
        self.assertEqual(out["mean_rx_gap_ms"], 200)
        self.assertGreater(out["clock_rate_ppm"], 2_000_000)
        self.assertIn("configured_over_capacity", out["cautions"])
        self.assertIn("mean_spacing_over_capacity", out["cautions"])
        self.assertIn("unfiltered_clock_fit", out["cautions"])

    def test_observed_backlog_despite_plausible_setting(self):
        out = audit_transport(stream(configured_ms=40))
        self.assertIn("mean_spacing_over_capacity", out["cautions"])
        self.assertNotIn("configured_over_capacity", out["cautions"])

    def test_no_capacity_margin_at_equality(self):
        out = audit_transport(stream(period_ms=63, configured_ms=63))
        self.assertIn("no_configured_margin", out["cautions"])
        self.assertNotIn("mean_spacing_over_capacity", out["cautions"])

    def test_no_filtered_points_despite_uncapped_replies(self):
        out = audit_transport(stream(size=40, period_ms=40, configured_ms=40, rtt_ms=3))
        self.assertEqual(out["full_replies"], 0)
        self.assertIn("unfiltered_clock_fit", out["cautions"])

    def test_both_clock_rate_directions_with_user_limit(self):
        for interval in (38, 42):
            s = stream(size=40, period_ms=interval, configured_ms=40)
            self.assertTrue(s.fit.stats["filtered"])
            fitted = abs(s.fit.stats["clock_rate_ppm"])
            self.assertAlmostEqual(fitted, 50000)
            self.assertIn("clock_rate_outside_limit",
                          audit_transport(s, max_abs_rate_ppm=100)["cautions"])
            self.assertNotIn("clock_rate_outside_limit",
                             audit_transport(s, max_abs_rate_ppm=fitted)["cautions"])
            self.assertIsNone(audit_transport(s)["max_abs_rate_ppm"])
            for bad in (-1, True, math.inf, math.nan, "100"):
                with self.assertRaises(ValueError):
                    audit_transport(s, max_abs_rate_ppm=bad)

    def test_nonpositive_or_nonfinite_fitted_rate_is_invalid(self):
        s = stream(size=40, period_ms=40, configured_ms=40)
        for ppm in (-math.inf, math.nan, math.inf, -1_000_001, -1_000_000):
            s.fit.stats["clock_rate_ppm"] = ppm
            self.assertIn("invalid_clock_rate", audit_transport(s)["cautions"])
        s.fit.stats["clock_rate_ppm"] = math.nextafter(-1_000_000., 0.)
        self.assertNotIn("invalid_clock_rate", audit_transport(s)["cautions"])

    def test_gap_warning_survives_a_short_mean_spacing(self):
        s = stream(count=4, size=40, period_ms=40, configured_ms=40)
        s.batches[1]["tx"] += 25_000_000
        s.batches[1]["rx"] += 25_000_000
        s.errors.append({"k": "e"})
        s.samples.dev_ms[-1] += 2
        out = audit_transport(s)
        self.assertIn("long_gap", out["cautions"])
        self.assertIn("sample_gaps", out["cautions"])
        self.assertIn("protocol_errors", out["cautions"])
        self.assertNotIn("mean_spacing_over_capacity", out["cautions"])
        self.assertEqual(out["dropped"], 2)

    def test_overlapping_replies(self):
        s = stream(count=2)
        s.batches[1]["tx"] = s.batches[0]["rx"] - 1
        with self.assertRaises(ValueError):
            audit_transport(s)

    def test_single_reply_and_absence(self):
        out = audit_transport(stream(count=1))
        self.assertIsNone(out["mean_rx_gap_ms"])
        self.assertIsNone(out["max_rx_gap_ms"])
        self.assertIsNone(out["clock_rate_ppm"])
        self.assertIn("no_clock_fit", out["cautions"])
        for payload in (b'', b'{"k":"h","status":"absent"}\n'):
            with self.assertRaises(ValueError):
                audit_transport(meter.parse_bytes(payload))

    def test_slice_distinguishes_full_replies_from_loss(self):
        out = audit_transport(fixture("redelivery1000_slice.jsonl"))
        self.assertEqual(out["configured_spare_samples"], 23)
        self.assertEqual((out["polls"], out["full_replies"]), (30, 1))
        self.assertEqual((out["kept"], out["duplicates"], out["dropped"]), (1200, 27, 0))
        self.assertEqual(out["cautions"], ["full_reply", "duplicates", "missing_trailer"])
        self.assertAlmostEqual(out["max_rx_gap_ms"], 48.177125)
        self.assertNotIn("unfiltered_clock_fit", out["cautions"])

    def test_normal_recording_keeps_empty_poll_and_has_no_capacity_warning(self):
        out = audit_transport(fixture("repo_live_50sps.jsonl"))
        self.assertEqual((out["polls"], out["kept"]), (101, 1000))
        self.assertEqual(out["cautions"], [])
        self.assertEqual(out["configured_spare_samples"], 53)
        self.assertLess(out["mean_rx_gap_ms"], 201)

    def test_bad_arguments_and_malformed_metadata(self):
        for rate in (True, 50., 100, 0, None):
            with self.assertRaises(ValueError):
                poll_margin(rate, .2)
        for interval in (False, 0., -1, math.inf, math.nan, "0.1"):
            with self.assertRaises(ValueError):
                poll_margin(50, interval)
        s = stream(count=2)
        s.header["sps"] = 50
        with self.assertRaises(ValueError):
            audit_transport(s)
        s.header["sps"] = 1000
        for change in ({"n": 62}, {"n": -1}, {"n": 64}, {"tx": s.batches[0]["rx"] + 1}):
            original = s.batches[0].copy()
            s.batches[0].update(change)
            with self.assertRaises(ValueError):
                audit_transport(s)
            s.batches[0] = original
