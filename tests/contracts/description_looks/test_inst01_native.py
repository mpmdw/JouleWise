"""lm-inst-01 stage 2's native intake (RL-234), item by item of the ruling.

Every file is invented: ``native_fixture`` writes a leg's run bundle and its span's meter stream in pin A's
shapes, and the registered worlds are ``test_inst01_registered``'s. No custody, energy, power, meter or transcript
file is opened. Section 7.2 (the row-7 carrier) is tested in that module's ``ColdPassAndSample``.

| Class | RL-234 |
|---|---|
| ``Clock`` | section 1: ``k``, the 100 ms bound, DC-in's join, RL-202's tests on the capture, exact stamps |
| ``Members``, ``PreTurnPeriods`` | section 2: each ``support`` member, in memory, on main's decoder bytes |
| ``Candidates`` | section 3: token guards, the sidecar's time and error rows, D.4's completion line |
| ``Ledger`` | section 4: the in-memory interval ledger from the stamps phase |
| ``Watts`` | section 5: the exact rational and the binary64 guard |
| ``StampsPass``, ``ValueBlind`` | section 6: the pass as its own process, its one file, RL-195's probe |
| ``Deviations`` | section 8: the five rows and RL-236's piece-1 section |
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from functools import cache
import hashlib
import io
import json
import math
import os
from pathlib import Path
import stat
import sys
import unittest
from unittest import mock

from joulewise.align.apple import sampler
from joulewise.cadence_looks import controls_time_fields as lexer
from joulewise.cadence_looks import description as reader
from joulewise.cadence_looks import description_inputs as inputs
from joulewise.cadence_looks import description_native as native
from joulewise.cadence_looks import description_prints as prints
from joulewise.external import km003c_parse as meter

from . import native_fixture as nf
from . import test_inst01_builder as builder
from . import test_inst01_registered as registered

ROOT, INST, SAMPLED = registered.ROOT, registered.INST, registered.SAMPLED
frozen = registered.frozen
KEY = "f2-inst-01/L001"
QUIET = nf.FIRST_QUIET_NS
DECODER = ("joulewise/external/km003c_parse.py", "1c909f80a1ff14e76bd15f36251cf4302ee3198d727edb70d0a881851b5f6fc9")
MAPPING = ("joulewise/align/apple/sampler.py", "988e335f81613f19de904c29a83a073ebbfdaf2a4f213f05f218fa3ff2a4a233")
DEVIATIONS = "docs/process/cadence/looks/lm-inst-01-DEVIATIONS.md"
NOTICE = "REFUSE description look before read: {}\n"


@cache
def step3():
    return reader.step3_reader()


class Bytes:
    """A verified-byte source: what a ``PinnedInput`` serves."""

    def __init__(self, payload):
        self.payload = payload

    def open(self, mode="rb", **_):
        return io.BytesIO(self.payload)


def model(legs=1, tokens=128):
    """({leg ID: Bundle}, Stream) of one invented span."""
    return nf.span("f2-inst-01", {f"L00{place + 1}": (QUIET + place * nf.LEG_SPACING_NS, tokens)
                                  for place in range(legs)})


def leg(bundle, *streams, files=None, quiet_shift=0, prefill=256, key=KEY, **changes):
    """The intake of one leg, as ``description.native_legs`` builds it from the census and the pinned files."""
    t = bundle.times
    quiet = t.quiet + quiet_shift
    op = {"quiet_spans_ns": [[quiet, quiet + 600 * nf.NS]], "decode_tokens": t.tokens,
          "native": {"turn_start_ns": t.turn_start, "bundle": bundle.name}}
    op.update(changes)
    detail = (op, {}, None, None, {"nominal_prefill_tokens": prefill, "realised_decode_tokens": t.tokens})
    members = bundle.files() if files is None else files
    return native.Leg(key, detail, {member: Bytes(payload) for member, payload in members.items()},
                      [native.Stream(f"hazards/meter/stream-{number:03d}.jsonl", Bytes(stream.payload()))
                       for number, stream in enumerate(streams, start=1)])


def scored(intake):
    return prints.printed(intake.values(lambda: None, step3()))


def anchors(bundle):
    return bundle.metadata["uncertainty_evidence"]["clock_anchor"]


def tokens_of(bundle):
    return [event for event in bundle.events if event["event_type"] == "token"]


def readings_of(bundle):
    return [row for row in bundle.sidecar if row["kind"] == "reading" and row["error"] is None]


class Native(unittest.TestCase):
    def setUp(self):
        self.bundles, self.stream = model()
        self.bundle = self.bundles["L001"]
        self.times = self.bundle.times

    def site(self, intake):
        with self.assertRaises(native.NativeRefusal) as caught:
            intake.stamps()
        self.assertIn(caught.exception.site, native.SITES)
        self.assertEqual(str(caught.exception).split(":")[0], f"native intake, {caught.exception.site}")
        return caught.exception.site


# ------------------------------------------------------------------------------------------- section 1: clock
class Clock(Native):
    def test_k_is_pin_as_stamp_mapping_on_the_episodes_pair_with_no_evidence(self):
        calls, real = [], sampler.stamp_mapping

        def spy(stamps, **options):
            calls.append((stamps, options))
            return real(stamps, **options)
        with mock.patch.object(native, "stamp_mapping", spy):
            intake = leg(self.bundle, self.stream).stamps()
        (stamps, options), = calls
        self.assertEqual(options, {"episode_domain": native.EPISODE_DOMAIN})        # and no anchor evidence
        pair = self.bundle.episode["hardware"]["paired_clock_stamps_ns"]
        self.assertEqual(stamps, tuple(sampler._restore_stamp(row) for row in pair))
        k = -real(stamps, episode_domain=native.EPISODE_DOMAIN)[0].offset_ns
        self.assertEqual((type(k), k), (int, nf.WALL_NS))
        # It serves the quiet span and the leg record's turn start (section 1.3).
        self.assertEqual(intake.support["turn_start_s"], Fraction(self.times.turn_start + k, nf.NS))
        self.assertEqual(intake.trace_detail[0]["quiet_spans_ns"], [[QUIET + k, QUIET + 600 * nf.NS + k]])
        self.assertEqual(intake.detail[0]["quiet_spans_ns"], [[QUIET, QUIET + 600 * nf.NS]])

    def test_k_moves_what_is_recorded_on_another_clock_and_nothing_recorded_on_the_trace_clock(self):
        def k(bundle):
            pair = bundle.episode["hardware"]["paired_clock_stamps_ns"]
            return -sampler.stamp_mapping(tuple(sampler._restore_stamp(row) for row in pair),
                                          episode_domain=native.EPISODE_DOMAIN)[0].offset_ns
        before, k_before = leg(self.bundle, self.stream).stamps().support, k(self.bundle)
        shift = 16 * nf.GRID_NS
        for row in self.bundle.episode["hardware"]["paired_clock_stamps_ns"]:
            row["epoch_ns"] += shift
        after, k_after = leg(self.bundle, self.stream).stamps().support, k(self.bundle)
        self.assertLess(abs(k_after - k_before - shift), 1024)             # pin A's mapping, in its own binary64
        moved = Fraction(k_after - k_before, nf.NS)
        self.assertEqual(after["turn_start_s"], before["turn_start_s"] + moved)
        self.assertEqual(after["meter_times"], [stamp + moved for stamp in before["meter_times"]])
        for name in ("first_token_s", "last_token_s", "warmup_stage_raw_s", "completion_log_raw_s",
                     "sampling_started_raw_s", "sidecar_times", "rail_intervals"):
            self.assertEqual(after[name], before[name], name)

    def test_a_leg_over_the_100_ms_bound_returns(self):
        """Section 1.4: over the clock_anchor stamps and the episode's pair, the largest ``E - M_before`` less the
        smallest ``E - M_after``. A leg over 100,000,000 ns returns; it is not nulled."""
        self.assertEqual(native.CLOCK_BOUND_NS, 100_000_000)
        pair = self.bundle.episode["hardware"]["paired_clock_stamps_ns"]
        # The extremes are the pair's own integers: the first stamp 1 ms early, the second late by the rest.
        pair[0]["epoch_ns"] -= 1_000_000
        room = 100_000_000 - 2 * nf.GRID_NS - 1_000_000
        pair[1]["epoch_ns"] += room
        leg(self.bundle, self.stream).stamps()                              # at the bound: read
        pair[1]["epoch_ns"] += 1
        intake = leg(self.bundle, self.stream)
        self.assertEqual(self.site(intake), "clock.bound")
        self.assertIsNone(intake.support)                                   # no member is built: nothing to null

    def test_the_bound_is_over_the_anchor_stamps_too(self):
        for name in anchors(self.bundle)["clock_stamps"]:
            with self.subTest(name):
                bundle = model()[0]["L001"]
                anchors(bundle)["clock_stamps"][name]["epoch_s"] += 0.25
                self.assertEqual(self.site(leg(bundle, self.stream)), "clock.bound")
        anchors(self.bundle)["clock_stamps"]["post_parse"]["epoch_s"] += 0.0625
        leg(self.bundle, self.stream).stamps()

    def test_a_paired_stamp_is_owed_on_each_side_of_the_hold(self):
        # The stamps before the hold end at the capture's start, and those after it begin with the episode.
        self.assertEqual(self.site(leg(self.bundle, self.stream, quiet_shift=-100 * nf.NS)), "clock.bound")
        self.assertEqual(self.site(leg(self.bundle, self.stream, quiet_shift=100 * nf.NS)), "clock.bound")

    def test_the_anchors_status_is_a_printed_fact_and_no_gate(self):
        anchors(self.bundle).update(status="unresolved", trace_fallback_method="wall_clock_first_sample")
        intake = leg(self.bundle, self.stream).stamps()
        self.assertEqual((intake.facts["anchor_status"], intake.facts["trace_fallback_method"]),
                         ("unresolved", "wall_clock_first_sample"))

    def test_dc_in_is_the_fitted_raw_time_less_o_plus_k(self):
        decoded = meter.parse_bytes(self.stream.payload())                  # the pinned decoder's own clock fit
        self.assertEqual(len(decoded.host_ns), len(self.stream.samples))
        with mock.patch.object(meter, "raw_anchor_offset_ns", wraps=meter.raw_anchor_offset_ns) as offset:
            support = leg(self.bundle, self.stream).stamps().support
        offset.assert_called_once_with(mock.ANY, mock.ANY, allow_unclosed=False)
        self.assertEqual(support["meter_times"],
                         [Fraction(raw - nf.RAW_NS + nf.WALL_NS, nf.NS) for raw in decoded.host_ns])
        # ``o`` is the stream's own header pair: 7 ns more of it is 7 ns less on every sample.
        self.stream.header["start_raw_ns"] += 7
        self.stream.trailer["end_raw_ns"] += 7
        self.assertEqual(leg(self.bundle, self.stream).stamps().support["meter_times"],
                         [stamp - Fraction(7, nf.NS) for stamp in support["meter_times"]])

    def test_an_unclosed_or_disagreeing_stream_has_no_offset(self):
        def no_trailer(stream):
            stream.trailer = None

        def apart(stream):
            stream.trailer["end_raw_ns"] += 1_000_001
        for label, change in (("no trailer", no_trailer), ("anchors over 1 ms apart", apart)):
            with self.subTest(label):
                bundles, stream = model()
                change(stream)
                intake = leg(bundles["L001"], stream).stamps()
                self.assertEqual((intake.support["meter_times"], intake.facts["meter_clean"]), ([], False))
        self.stream.trailer["end_raw_ns"] += 1_000_000                      # the decoder's own limit
        intake = leg(self.bundle, self.stream).stamps()
        self.assertTrue(intake.support["meter_times"] and intake.facts["meter_clean"])

    def test_rl202s_tests_are_on_the_captures_extent(self):
        """RL-202 section 1.4 on ``sampling_started`` to ``sampling_stopped`` (section 1.6 here)."""
        t = self.times
        start, end = t.capture_start, t.capture_end + 2 * nf.GRID_NS        # monotonic_before to monotonic_after

        def exact(first, last):
            return nf.Stream(first, last, [t])
        intake = leg(self.bundle, exact(start, end)).stamps()
        self.assertEqual((intake.facts["meter_present"], intake.facts["meter_clean"]), (True, True))
        self.assertEqual(self.site(leg(self.bundle, exact(start + 1, end))), "stream.none")
        self.assertFalse(leg(self.bundle, exact(start, end - 1)).stamps().facts["meter_clean"])
        # Two streams over one capture: hold and return (RL-202 `ambiguous_overlap`).
        self.assertEqual(self.site(leg(self.bundle, exact(start, end), exact(start - nf.NS, end + nf.NS))),
                         "stream.ambiguous_overlap")
        # An earlier stream that stopped before the capture is not the leg's: the latest start at or before it is.
        earlier, later = exact(start - 500 * nf.NS, start - 400 * nf.NS), exact(start - 50 * nf.NS, end)
        earlier.header["start_real_ns"] += 3600 * nf.NS
        intake = leg(self.bundle, earlier, later).stamps()
        self.assertEqual(intake.stream.name, "hazards/meter/stream-002.jsonl")
        self.assertEqual(intake.support["meter_counts"]["decoded"], len(later.samples))

    def test_the_wall_clock_is_a_boot_identity_check_only(self):
        for label, change, site in (
                ("4.9 s apart", lambda header: header.update(start_real_ns=header["start_real_ns"] + 4_900_000_000),
                 None),
                ("5.1 s apart", lambda header: header.update(start_real_ns=header["start_real_ns"] - 5_100_000_000),
                 "stream.boot_mismatch"),
                ("no wall stamp", lambda header: header.pop("start_real_ns"), "stream.boot_mismatch")):
            with self.subTest(label):
                bundles, stream = model()
                reference = leg(bundles["L001"], stream).stamps().support["meter_times"]
                change(stream.header)
                intake = leg(bundles["L001"], stream)
                if site is None:
                    self.assertEqual(intake.stamps().support["meter_times"], reference)     # it places nothing
                else:
                    self.assertEqual(self.site(intake), site)

    def test_every_overlapping_stream_must_match_the_capture_boot(self):
        t = self.times
        start, end = t.capture_start, t.capture_end + 2 * nf.GRID_NS
        during, late = start + 50 * nf.NS, end + 100 * nf.NS
        for label, first, last, overlaps in (
                ("starts during the capture", during, late, True),
                ("starts during the capture and has no trailer", during, None, True),
                ("covers the capture alongside the chosen stream", start - 50 * nf.NS, late, True),
                ("ends exactly at the capture's start", start - 300 * nf.NS, start, True),
                ("ends 1 ns before the capture", start - 300 * nf.NS, start - 1, False),
                ("starts exactly at the capture's end", end, late, True),
                ("starts 1 ns after the capture", end + 1, late, False)):
            with self.subTest(label):
                other = nf.Stream(first, late if last is None else last, [t])
                other.header["start_real_ns"] += 3600 * nf.NS
                if last is None:
                    other.trailer = None
                intake = leg(self.bundle, self.stream, other)
                if overlaps:
                    self.assertEqual(self.site(intake), "stream.boot_mismatch")
                else:
                    self.assertTrue(intake.stamps().facts["meter_clean"])

    def test_stamps_are_integers_or_the_exact_decimals_of_their_literals(self):
        """Section 1.7. Nothing in ``support`` is a float, the module converts none, and a literal keeps every
        digit."""
        with mock.patch.object(native, "float", side_effect=AssertionError("a float conversion"), create=True):
            support = leg(self.bundle, self.stream).stamps().support

        def leaves(value):
            if isinstance(value, dict):
                value = list(value.values())
            if isinstance(value, list):
                for item in value:
                    yield from leaves(item)
            else:
                yield value
        kinds = {type(value) for value in leaves(support)}
        self.assertLessEqual(kinds, {int, Fraction, Decimal, str, bool}, kinds)
        long = "1764000704.000000000000000000001"
        self.assertEqual(native.project('{"timestamp_s": %s, "x": 1.5}' % long, {"timestamp_s": native.DEC},
                                        "events.line"), {"timestamp_s": Decimal(long)})
        wide = 2 ** 63 + 1
        self.assertEqual(native.project('{"wall_ns": %d}' % wide, {"wall_ns": native.INT}, "sidecar.rows"),
                         {"wall_ns": wide})
        for text in ('{"wall_ns": 1.0}', '{"wall_ns": 1e3}', '{"wall_ns": "1"}', '{"wall_ns": 1, "wall_ns": 1}',
                     '{"wall_ns": NaN}', '{"wall_ns": 1} 2'):
            with self.subTest(text), self.assertRaises(native.NativeRefusal):
                native.project(text, {"wall_ns": native.INT}, "sidecar.rows")
        # The first token's stamp is the event's own literal, to the digit.
        first = tokens_of(self.bundle)[0]["timestamp_s"]
        self.assertEqual(support["first_token_s"].as_tuple(), Decimal(repr(first)).as_tuple())


# ----------------------------------------------------------------------------------------- section 2: members
class Members(Native):
    def test_each_member_is_as_section_2_rules(self):
        self.stream.trailer.update(bad=3, usb_errors=2)
        support = leg(self.bundle, self.stream).stamps().support
        t = self.times
        wall = lambda ns: Decimal(ns + nf.WALL_NS).scaleb(-9)                                # noqa: E731
        self.assertEqual(set(support), {
            "rail_manifest", "rail_intervals", "sample_period_s", "turn_start_s", "first_token_s", "last_token_s",
            "warmup_stage_raw_s", "completion_log_raw_s", "sampling_started_raw_s", "clock", "sidecar_times",
            "meter_times", "meter_present", "meter_clean", "meter_counts", "host_fan_keys"})
        self.assertNotIn("rail_missing", support)
        self.assertEqual(support["clock"], {"trace_anchor_s": 0, "raw_anchor_s": 0})
        self.assertEqual(support["sample_period_s"], {
            "pre_turn": {"rail": 1, "dc": Fraction(meter.STEP_MS[self.stream.header["rate_idx"]], 1000), "sidecar": 1},
            "rail_edge": 1, "dc_edge": Fraction(1, 2)})
        self.assertEqual(support["rail_manifest"], list(nf.RAILS))
        self.assertEqual(support["rail_intervals"], [[wall(start), wall(end)] for start, end, _ in self.bundle.frames])
        self.assertEqual(support["turn_start_s"], Fraction(t.turn_start + nf.WALL_NS, nf.NS))
        self.assertEqual((support["first_token_s"], support["last_token_s"]),
                         tuple(Decimal(repr(tokens_of(self.bundle)[place]["timestamp_s"])) for place in (0, -1)))
        self.assertEqual((support["warmup_stage_raw_s"], support["sampling_started_raw_s"],
                          support["completion_log_raw_s"]), (wall(t.stage), wall(t.capture_start), wall(t.completion)))
        self.assertEqual(support["sidecar_times"],
                         [Fraction(row["finished"]["wall_ns"], nf.NS) for row in readings_of(self.bundle)])
        self.assertEqual(support["host_fan_keys"], list(nf.FAN_KEYS))
        self.assertEqual(support["meter_counts"],
                         {"decoded": len(support["meter_times"]), "bad": 3, "usb_errors": 2})
        self.assertEqual((support["meter_present"], support["meter_clean"]), (True, True))
        self.assertEqual(len(support["meter_times"]), len(self.stream.samples))             # every kept sample

    def test_the_rail_period_is_the_configs_and_the_manifest_the_metadatas(self):
        self.bundle.config["sampling"]["power_hz"] = 4.0
        self.bundle.metadata["device"]["rail_manifest"] = ["gpu_power", "cpu_power", "ane_power"]
        intake = leg(self.bundle, self.stream).stamps()
        periods = intake.support["sample_period_s"]
        self.assertEqual((periods["pre_turn"]["rail"], periods["rail_edge"]), (Fraction(1, 4), Fraction(1, 4)))
        self.assertEqual(intake.support["rail_manifest"], ["gpu_power", "cpu_power", "ane_power"])
        for label, change, site in (
                ("no rate", lambda bundle: bundle.config["sampling"].pop("power_hz"), "config.power_hz"),
                ("a zero rate", lambda bundle: bundle.config["sampling"].update(power_hz=0.0), "config.power_hz"),
                ("no manifest", lambda bundle: bundle.metadata["device"].pop("rail_manifest"),
                 "metadata.rail_manifest"),
                ("no anchor", lambda bundle: bundle.metadata.pop("uncertainty_evidence"), "metadata.clock_anchor"),
                ("no capture stamp", lambda bundle: anchors(bundle)["clock_stamps"].pop("sampling_stopped"),
                 "metadata.clock_anchor"),
                ("no episode pair", lambda bundle: bundle.episode["hardware"].pop("paired_clock_stamps_ns"),
                 "align_episode.paired_clock_stamps_ns"),
                ("one episode stamp", lambda bundle: bundle.episode["hardware"]["paired_clock_stamps_ns"].pop(),
                 "align_episode.paired_clock_stamps_ns")):
            with self.subTest(label):
                bundle = model()[0]["L001"]
                change(bundle)
                self.assertEqual(self.site(leg(bundle, self.stream)), site)

    def test_rail_intervals_are_the_powermetrics_rows_of_the_three_rails(self):
        files = self.bundle.files()
        start, end = (nf.literal(self.times.capture_start + nf.WALL_NS - offset) + ".0"
                      for offset in (5 * nf.NS, 4 * nf.NS))
        extra = "".join(",".join(row) + "\r\n" for row in (
            (end, "7.5", "smc", "gpu_power", start, end),                   # another source
            (end, "0.25", "powermetrics", "dram_power", start, end)))       # a rail the look does not read
        files["power_trace.csv"] += extra.encode()
        intake = leg(self.bundle, self.stream, files=files).stamps()
        reference = leg(self.bundle, self.stream).stamps()
        self.assertEqual(intake.support["rail_intervals"], reference.support["rail_intervals"])
        self.assertFalse(intake.ledger_mismatch)
        for label, payload in (("another header", files["power_trace.csv"].replace(b"power_w", b"watts", 1)),
                               ("a short row", files["power_trace.csv"] + b"1,2,3\r\n"),
                               ("not UTF-8", files["power_trace.csv"] + b"\xff\r\n")):
            with self.subTest(label):
                changed = dict(files, **{"power_trace.csv": payload})
                self.assertEqual(self.site(leg(self.bundle, self.stream, files=changed)), "power_trace.rows")

    def test_meter_present_and_meter_clean(self):
        end = self.times.capture_end + 2 * nf.GRID_NS

        def closes_at(at):
            return lambda stream: stream.trailer.update(end_mono_ns=at, end_raw_ns=at + nf.RAW_NS)

        def without(stream):
            stream.trailer = None

        def absent(stream):
            stream.header.update(status="absent", reason="no device")
            stream.polls = []

        def empty(stream):
            stream.polls = []
        cases = {
            "as recorded": (lambda stream: None, True, True),
            "stopped by its duration": (lambda stream: stream.trailer.update(stop_reason="duration"), True, True),
            "stopped by a signal": (lambda stream: stream.trailer.update(stop_reason="signal 15"), True, True),
            "closed at the capture's end": (closes_at(end), True, True),
            "closed before the capture's end": (closes_at(end - 1), True, False),
            "no trailer": (without, True, False),
            "an abnormal stop": (lambda stream: stream.trailer.update(stop_reason="usb error"), True, False),
            "no stop reason": (lambda stream: stream.trailer.pop("stop_reason"), True, False),
            "anchors over 1 ms apart": (
                lambda stream: stream.trailer.update(end_raw_ns=stream.trailer["end_raw_ns"] + 1_000_001), True, False),
            "a header that says absent": (absent, False, False),
            "no sample": (empty, False, False),
        }
        for label, (change, present, clean) in cases.items():
            with self.subTest(label):
                bundles, stream = model()
                change(stream)
                intake = leg(bundles["L001"], stream).stamps()
                self.assertEqual((intake.facts["meter_present"], intake.facts["meter_clean"]), (present, clean))
                self.assertEqual((intake.support["meter_present"], intake.support["meter_clean"]), (present, clean))
                tables = scored(intake)
                reason = None if present and clean else "meter_contaminated" if present else "meter_absent"
                if reason is None:
                    self.assertIs(type(tables["hold"]["dc_in"]["mean_w"]), float)
                else:
                    self.assertEqual(tables["hold"]["dc_in"]["mean_w"], {"value": None, "reason": reason})
                    self.assertEqual(tables["turn"]["energy_j"]["dc_in"], {"value": None, "reason": reason})
                self.assertIs(type(tables["hold"]["gpu_rail"]["mean_w"]), float)            # the rails stand

    def test_pin_a_recorded_absence_prints_regardless_of_extent(self):
        t = self.times
        start = t.capture_start

        def absent_at(at):
            # Pin A writes the absent header and immediately writes a trailer, with no polls.
            stream = nf.Stream(at, at + 5_000_000)
            stream.header.update(status="absent", reason="no device", init_errors=["no device"], init_attempts=1)
            stream.trailer["stop_reason"] = "absent"
            return stream

        stopped = nf.Stream(start - 600 * nf.NS, start - 300 * nf.NS, [t])
        stopped.trailer["stop_reason"] = "consecutive USB errors"
        restart = start - 200 * nf.NS
        cases = (
            ("one absent restart before capture", [stopped, absent_at(restart)], 2),
            ("absent restarts through capture", [stopped, *(absent_at(restart + i * 30 * nf.NS) for i in range(30))], 8),
            ("sole absent stream before capture", [absent_at(start - 60 * nf.NS)], 1),
        )
        for label, streams, selected in cases:
            with self.subTest(label):
                intake = leg(self.bundle, *streams).stamps()
                self.assertEqual(intake.stream.name, f"hazards/meter/stream-{selected:03d}.jsonl")
                self.assertEqual((intake.facts["meter_present"], intake.facts["meter_clean"]), (False, False))
                self.assertEqual(intake.support["meter_times"], [])
                tables = scored(intake)
                absent = prints.missing("meter_absent")
                self.assertEqual(tables["hold"]["dc_in"]["mean_w"], absent)
                self.assertEqual(tables["turn"]["energy_j"]["dc_in"], absent)

    def test_a_stream_the_lexer_or_the_trailer_reader_refuses(self):
        def other_schema(stream):
            stream.header["schema"] = "joulewise.km003c_stream.v0"

        def wrong_count(stream):            # an ``n`` unequal to its record count
            stream.errors.append(stream.poll_line(stream.polls[-1]).replace('"n":2', '"n":3'))

        def mistyped_count(stream):
            stream.trailer["bad"] = "none"
        for label, change in (("another schema", other_schema), ("a poll whose n is not its record count", wrong_count),
                              ("a mistyped error count", mistyped_count)):
            with self.subTest(label):
                bundles, stream = model()
                change(stream)
                self.assertIn(self.site(leg(bundles["L001"], stream)), ("stream.fields", "stream.trailer"))

    def test_every_member_is_built_in_memory_and_no_file_is_written(self):
        step3()
        intake = leg(self.bundle, self.stream)
        refuse = AssertionError("the intake touched the file system")
        with mock.patch("builtins.open", side_effect=refuse), mock.patch("io.open", side_effect=refuse), \
                mock.patch("os.open", side_effect=refuse), mock.patch("os.mkdir", side_effect=refuse), \
                mock.patch("os.replace", side_effect=refuse), mock.patch("os.rename", side_effect=refuse), \
                mock.patch("pathlib.Path.open", side_effect=refuse):
            tables = scored(intake.stamps())
        self.assertIs(type(tables["hold"]["dc_in"]["mean_w"]), float)
        self.assertEqual(set(intake.paths), {"power_trace.csv", "dc_points.csv"})
        # ``power_trace.csv`` is the bundle's verified bytes; ``dc_points.csv`` is never a file.
        with intake.paths["power_trace.csv"].open(newline="") as stream:
            self.assertEqual(stream.read().encode(), self.bundle.files()["power_trace.csv"])
        with intake.paths["dc_points.csv"].open(newline="") as stream:
            self.assertEqual(stream.readline(), "epoch_s,watts\n")

    def test_mains_decoder_bytes_serve_both_phases(self):
        for path, digest in (DECODER, MAPPING):
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest, path)
            self.assertEqual(reader.EXECUTABLE_DEPENDENCIES[path], digest, path)
        self.assertIs(native.meter, meter)
        self.assertEqual(Path(meter.__file__).resolve(), (ROOT / DECODER[0]).resolve())
        self.assertEqual(Path(sampler.__file__).resolve(), (ROOT / MAPPING[0]).resolve())
        names = ("sample_times", "clock_fit", "samples", "parse_bytes", "parse", "load", "integrate")
        real = {name: getattr(meter, name) for name in names}
        calls = []

        def spy(name):
            def call(*args, **kwargs):
                calls.append(name)
                return real[name](*args, **kwargs)
            return call
        with mock.patch.multiple(meter, **{name: spy(name) for name in names}):
            intake = leg(self.bundle, self.stream).stamps()
            self.assertEqual(sorted(set(calls)), ["clock_fit", "sample_times"])            # the time view only
            del calls[:]
            scored(intake)
            self.assertIn("samples", calls)
            self.assertFalse({"parse_bytes", "parse", "load", "integrate"} & set(calls), calls)


class PreTurnPeriods(Native):
    """Section 2: the consumer takes a period per channel before the turn. A scalar ``hold`` keeps its meaning,
    so no fixture of the frozen suite moves."""

    def oracle(self):
        decoded = meter.parse_bytes(self.stream.payload())
        return nf.oracle(self.bundle, self.stream, decoded.host_ns)

    def printed(self, periods):
        support, paths, detail = self.oracle()
        support["sample_period_s"] = periods
        return prints.print_leg(prints.Signals(support, paths, lambda: None, step3()), detail)

    def test_a_scalar_hold_is_one_period_for_all_three_channels(self):
        half = Decimal("0.5")
        scalar = self.printed({"hold": 1, "rail_edge": 1, "dc_edge": half})
        each = self.printed({"pre_turn": {"rail": 1, "dc": 1, "sidecar": 1}, "rail_edge": 1, "dc_edge": half})
        self.assertEqual(scalar, each)
        self.assertIs(type(scalar["hold"]["dc_in"]["mean_w"]), float)

    def test_coverage_counts_each_channel_against_its_own_period(self):
        half, quarter = Decimal("0.5"), Decimal("0.25")
        native_periods = {"pre_turn": {"rail": 1, "dc": half, "sidecar": 1}, "rail_edge": 1, "dc_edge": half}
        self.assertIs(type(self.printed(native_periods)["hold"]["dc_in"]["mean_w"]), float)
        # DC-in recorded at half the rate its own period expects fails DC-in's coverage, and no rail's.
        thin = self.printed(dict(native_periods, pre_turn=dict(native_periods["pre_turn"], dc=quarter)))
        self.assertEqual(thin["hold"]["dc_in"]["mean_w"], {"value": None, "reason": "coverage"})
        self.assertIs(type(thin["hold"]["gpu_rail"]["mean_w"]), float)
        # One scalar period at that rate would have failed the rails and the sidecar with it.
        scalar = self.printed({"hold": quarter, "rail_edge": 1, "dc_edge": half})
        self.assertEqual(scalar["hold"]["gpu_rail"]["mean_w"], {"value": None, "reason": "coverage"})
        # The sidecar's own period: twice as fast an expectation fails every channel's interval.
        sidecar = self.printed(dict(native_periods, pre_turn=dict(native_periods["pre_turn"], sidecar=half)))
        self.assertEqual(sidecar["hold"]["gpu_rail"]["mean_w"], {"value": None, "reason": "coverage"})

    def test_the_form_is_closed(self):
        support, paths, _ = self.oracle()
        edges = {"rail_edge": 1, "dc_edge": Decimal("0.5")}
        cases = {
            "both forms": ({"hold": 1, "pre_turn": {"rail": 1, "dc": 1, "sidecar": 1}},
                           "invalid pre-turn sample periods"),
            "a channel short": ({"pre_turn": {"rail": 1, "dc": 1}}, "invalid pre-turn sample periods"),
            "a channel more": ({"pre_turn": {"rail": 1, "dc": 1, "sidecar": 1, "hold": 1}},
                               "invalid pre-turn sample periods"),
            "a zero period": ({"pre_turn": {"rail": 1, "dc": 0, "sidecar": 1}}, "invalid sample period"),
        }
        for label, (periods, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(prints.Refusal, message):
                prints.Signals(dict(support, sample_period_s=dict(edges, **periods)), paths, lambda: None, step3())


# -------------------------------------------------------------------------------------- section 3: candidates
class Candidates(Native):
    def refused(self, cases):
        for label, (change, site) in cases.items():
            with self.subTest(label):
                bundle = model()[0]["L001"]
                options = change(bundle)
                intake = leg(bundle, self.stream, **(options if isinstance(options, dict) else {}))
                if site is None:
                    intake.stamps()
                else:
                    self.assertEqual(self.site(intake), site)

    def test_the_interim_looks_token_guards(self):
        """Section 3.3: one turn, contiguous indices from 0, non-decreasing stamps, count == decode_tokens."""
        def drop(bundle, event):
            bundle.events.remove(event)

        def from_one(bundle):
            for event in tokens_of(bundle):
                event["metadata"]["index"] += 1

        def swap(bundle):
            a, b = tokens_of(bundle)[3:5]
            a["timestamp_s"], b["timestamp_s"] = b["timestamp_s"], a["timestamp_s"]

        def level(bundle):
            a, b = tokens_of(bundle)[3:5]
            b["timestamp_s"] = a["timestamp_s"]

        def second_turn(bundle):
            last = tokens_of(bundle)[-1]["timestamp_s"]
            bundle.events.extend(bundle.event(0, "token", "decode", {"index": index, "align_turn_index": 1})
                                 | {"timestamp_s": last + 1 + index / 50} for index in range(8))

        def no_tokens(bundle):
            for event in tokens_of(bundle):
                bundle.events.remove(event)
        self.refused({
            "as recorded": (lambda bundle: None, None),
            "equal stamps": (level, None),
            "an index missing": (lambda bundle: drop(bundle, tokens_of(bundle)[5]), "events.token"),
            "the last index missing": (lambda bundle: drop(bundle, tokens_of(bundle)[-1]), "events.token"),
            "indices from 1": (from_one, "events.token"),
            "a stamp that goes back": (swap, "events.token"),
            "a second turn": (second_turn, "events.token"),
            "no token": (no_tokens, "events.token"),
            "a token with no index": (lambda bundle: tokens_of(bundle)[2]["metadata"].pop("index"), "events.token"),
            "an index that is no integer": (lambda bundle: tokens_of(bundle)[2]["metadata"].update(index=2.0),
                                            "events.token"),
            "one more than the leg record's decode_tokens": (lambda bundle: {"decode_tokens": bundle.times.tokens + 1},
                                                             "events.token"),
            "one fewer": (lambda bundle: {"decode_tokens": bundle.times.tokens - 1}, "events.token"),
            "a line that is no event": (lambda bundle: bundle.events.append([1, 2]), "events.line"),
        })

    def test_the_first_and_last_token_are_index_0_and_the_highest(self):
        support = leg(self.bundle, self.stream).stamps().support
        tokens = tokens_of(self.bundle)
        self.assertEqual((tokens[0]["metadata"]["index"], tokens[-1]["metadata"]["index"]), (0, self.times.tokens - 1))
        self.assertEqual((support["first_token_s"], support["last_token_s"]),
                         (Decimal(repr(tokens[0]["timestamp_s"])), Decimal(repr(tokens[-1]["timestamp_s"]))))

    def test_d4s_stage_and_sampling_events_are_one_each(self):
        def twice(kind):
            def change(bundle):
                event = next(event for event in bundle.events if event["event_type"] == kind)
                bundle.events.append(dict(event, timestamp_s=event["timestamp_s"] + 1))
            return change

        def none(kind):
            def change(bundle):
                bundle.events[:] = [event for event in bundle.events if event["event_type"] != kind]
            return change

        def another_phase(bundle):
            next(event for event in bundle.events if event["event_type"] == "stage_completed")["phase"] = "measured_run"
        self.refused({
            "no stage event": (none("stage_completed"), "events.stage"),
            "two stage events": (twice("stage_completed"), "events.stage"),
            "a stage of another phase only": (another_phase, "events.stage"),
            "no sampling_started": (none("sampling_started"), "events.sampling_started"),
            "two sampling_started": (twice("sampling_started"), "events.sampling_started"),
        })

    def test_d4s_completion_line_is_one_or_none(self):
        t = self.times
        self.bundle.log.append((t.completion + nf.NS, "completed 1 warmup run(s) and more"))    # not the line
        with_line = leg(self.bundle, self.stream).stamps()
        self.assertEqual(with_line.support["completion_log_raw_s"],
                         Decimal(f"{nf.seconds(t.completion + nf.WALL_NS):.6f}"))
        self.assertEqual(scored(with_line)["edges"]["completion_to_stage_s"], 5.0)
        bundle = model()[0]["L001"]
        bundle.log = [row for row in bundle.log if "completed" not in row[1]]
        without = leg(bundle, self.stream).stamps()
        self.assertNotIn("completion_log_raw_s", without.support)
        edges = scored(without)["edges"]
        self.assertEqual((edges["fallback"], edges["completion_to_stage_s"]),
                         (True, {"value": None, "reason": "no_completion_log"}))
        bundle = model()[0]["L001"]
        bundle.log.append((t.completion + nf.NS, "completed 2 warmup run(s)"))
        self.assertEqual(self.site(leg(bundle, self.stream)), "runtime_log.completion")

    def test_the_sidecars_time_is_finished_wall_ns_and_error_rows_are_skipped(self):
        reference = leg(self.bundle, self.stream).stamps().support["sidecar_times"]
        first = readings_of(self.bundle)[0]
        self.assertEqual(reference[0], Fraction(first["finished"]["wall_ns"], nf.NS))
        self.assertNotEqual(first["finished"]["wall_ns"], first["started"]["wall_ns"])
        # An error row is no reading: not counted, and its stamps are not looked at.
        inside = self.times.quiet + 300 * nf.NS
        failed = self.bundle.row("reading", inside, {"source": "smc", "sensors": {}}, error="smc read failed")
        failed["finished"] = {"wall_ns": None}
        other = dict(self.bundle.row("reading", inside, {"watts": 3}), module="power", finished={})
        self.bundle.sidecar[400:400] = [failed, other]
        self.assertEqual(leg(self.bundle, self.stream).stamps().support["sidecar_times"], reference)

        def no_stamp(bundle):
            readings_of(bundle)[7]["finished"].pop("wall_ns")

        def back(bundle):
            a, b = readings_of(bundle)[7:9]
            a["finished"], b["finished"] = b["finished"], a["finished"]

        def two_sessions(bundle):
            bundle.sidecar.append(dict(bundle.sidecar[0]))

        def no_session(bundle):
            bundle.sidecar[:] = [row for row in bundle.sidecar if row["kind"] != "session_start"]
        self.refused({
            "a reading with no finished.wall_ns": (no_stamp, "sidecar.rows"),
            "stamps that go back": (back, "sidecar.rows"),
            "a row that is no object": (lambda bundle: bundle.sidecar.append("reading"), "sidecar.rows"),
            "two session_start rows": (two_sessions, "sidecar.session_start"),
            "no session_start row": (no_session, "sidecar.session_start"),
            "a policy with no fan keys": (lambda bundle: bundle.sidecar[0]["values"]["thermal"].pop("fan_keys"),
                                          "sidecar.session_start"),
        })

    def test_fan_keys_and_sensor_names_are_the_session_start_rows(self):
        policy = self.bundle.sidecar[0]["values"]["thermal"]
        self.assertEqual(self.bundle.sidecar[0]["kind"], "session_start")
        policy.update(fan_keys=["F1Ac"], record_keys=["Tf08", "F0Ac"])
        intake = leg(self.bundle, self.stream).stamps()
        self.assertEqual(intake.support["host_fan_keys"], ["F1Ac"])                 # not the episode's copy
        self.assertEqual(self.bundle.episode["hardware"]["thermal"]["policy"]["sensors"]["fan_keys"], list(nf.FAN_KEYS))
        self.assertEqual(intake._sensors.names, ("F0Ac", "TV0h", "TV1h", "Tf08"))
        self.assertEqual(scored(intake)["gain"]["mean_fan_rpm"], 1300.0)

    def test_the_leg_record_supplies_the_turn_start_and_the_quiet_span(self):
        self.assertEqual(self.site(leg(self.bundle, self.stream, native={"turn_start_ns": None})),
                         "leg_record.turn_start_ns")
        self.assertEqual(self.site(leg(self.bundle, self.stream, quiet_spans_ns=[[QUIET, QUIET + 599 * nf.NS]])),
                         "leg_record.quiet_spans_ns")


# ------------------------------------------------------------------------------------------ section 4: ledger
class Ledger(builder.Scratch):
    def test_stage_2_prints_what_the_model_written_by_hand_prints(self):
        """The whole intake against the consumer fed straight from the model: the rail bounds, the stamps, the
        sidecar times, the hold's readings and each sample's exact watts, none of them through the intake."""
        bundles, stream = model(legs=2)
        decoded = meter.parse_bytes(stream.payload())
        shared = native.Stream("hazards/meter/stream-001.jsonl", Bytes(stream.payload()))
        for name, prefill in (("L001", 256), ("L002", 19458)):
            with self.subTest(name):
                intake = leg(bundles[name], stream, prefill=prefill, key=f"f2-inst-01/{name}")
                intake.streams = [shared]                                   # one stream object for the span's legs
                got = scored(intake.stamps())
                support, paths, detail = nf.oracle(bundles[name], stream, decoded.host_ns, prefill=prefill)
                want = prints.print_leg(prints.Signals(support, paths, lambda: None, step3()), detail)
                self.assertEqual(got, want)
                self.assertFalse(intake.ledger_mismatch)
        # Values a reader can check by hand on the first leg: the hold's GPU rail cycles 1, 1.125, 1.25 W; DC-in
        # holds 20 V at 0.5, 0.501 and 0.502 A; the fans read 1200 to 1230 and 1300 rpm.
        got = scored(leg(bundles["L001"], stream).stamps())
        self.assertEqual((got["hold"]["gpu_rail"]["mean_w"], got["hold"]["dc_in"]["mean_w"]), (1.125, 10.02))
        self.assertEqual(got["hold"]["dc_in"]["kept"], [60, 15, 4])
        self.assertEqual(got["gain"]["mean_fan_rpm"], 1257.5)
        self.assertEqual(got["gain"]["mean_start_c"], {"TV0h": 40.125, "TV1h": 41.5, "Tf08": 35.25})
        self.assertEqual(got["edges"]["completion_to_stage_s"], 5.0)

    def test_the_ledger_stands_before_any_value_of_the_leg_is_converted(self):
        bundles, stream = model()
        intake = leg(bundles["L001"], stream)
        with mock.patch.object(native, "_watts", side_effect=AssertionError("a value was decoded")), \
                mock.patch.object(native._Sensors, "readings", side_effect=AssertionError("a reading was converted")), \
                mock.patch.object(prints, "leg_values", side_effect=AssertionError("a value print ran")), \
                mock.patch.object(prints.Signals, "interval_values", side_effect=AssertionError("a value was read")):
            intake.stamps()
        self.assertFalse(intake.ledger_mismatch)
        self.assertIsNone(intake.stream._watts)
        self.assertIsNone(intake._points.watts)
        with intake.paths["dc_points.csv"].open() as rows:                  # the ledger's stamps, and no watts yet
            lines = rows.read().split("\n")
        self.assertEqual(len(lines) - 2, len(stream.samples))
        self.assertTrue(all(line.endswith(",") for line in lines[1:-1]))
        scored(intake)
        self.assertEqual(len(intake._points.watts), len(stream.samples))

    def test_every_leg_of_a_span_has_its_ledger_before_a_value_of_the_span_is_converted(self):
        w = registered.indexed(self.base, change="split", SAMPLE=("f2-inst-01/L001",))
        snapshot, _, qualified, sources = registered.gates(w.repo)
        together = [key for key in qualified if w.spans[key][0] == w.spans["f2-inst-01/L002"][0]]
        self.assertEqual(sorted(together), ["f2-inst-01/L002", "f2-inst-01/L003"])
        order, real = [], {name: getattr(native.Leg, name) for name in ("stamps", "values")}
        decode = native._watts

        def stamps(self):
            order.append(("stamps", self.key))
            return real["stamps"](self)

        def values(self, mark_read, pinned):
            order.append(("values", self.key))
            return real["values"](self, mark_read, pinned)

        def decoded(times, payload):
            order.append(("decode", None))
            return decode(times, payload)
        with mock.patch.object(native.Leg, "stamps", stamps), mock.patch.object(native.Leg, "values", values), \
                mock.patch.object(native, "_watts", decoded):
            tables = reader.score(snapshot, sources, qualified, lambda: None)
        self.assertEqual(set(tables["hold"]), set(qualified))
        span = [entry for entry in order if entry[1] in together or entry[0] == "decode"]
        first = span.index(("stamps", together[0]))
        self.assertEqual([entry for entry in span[first:first + 4]],
                         [("stamps", together[0]), ("stamps", together[1]), ("values", together[0]), ("decode", None)])
        self.assertEqual(sum(entry == ("decode", None) for entry in order), len({w.spans[key][0] for key in qualified}))
        self.assertEqual(reader.interval_ledger_mismatches(tables), 0)

    def test_a_ledger_mismatch_nulls_the_leg_is_counted_and_returns_from_the_pass(self):
        real = native.Leg._rails

        def one_short(self):
            payload, intervals = real(self)
            return payload, intervals[:-1]
        bundles, stream = model()
        with mock.patch.object(native.Leg, "_rails", one_short):
            intake = leg(bundles["L001"], stream).stamps()
            self.assertTrue(intake.ledger_mismatch)
            tables = scored(intake)
        null = prints.missing(prints.INTERVAL_LEDGER_MISMATCH)
        self.assertEqual({name: table for name, table in tables.items()}, dict.fromkeys(tables, null))
        self.assertEqual(reader.interval_ledger_mismatches({"hold": {KEY: tables["hold"]}}), 1)
        w = registered.indexed(self.base)
        snapshot, _, qualified, sources = registered.gates(w.repo)
        with mock.patch.object(native.Leg, "_rails", one_short):
            record = reader.stamps_pass(snapshot, sources, qualified)
        counts = record["counts"]
        self.assertEqual((counts["legs"], counts["readable"], counts["sites"]), (2, 0, {"consumer.ledger_mismatch": 2}))


# ------------------------------------------------------------------------------------------- section 5: watts
class Watts(Native):
    def setUp(self):
        super().setUp()
        # Two products no binary64 holds exactly, and a negative current.
        first, second = self.stream.polls[10]["records"]
        self.stream.polls[10]["records"] = [(first[0], 19_999_999, 1_234_567), (second[0], 5_000_001, -250_001)]
        self.recorded = [(volts, amps) for poll in self.stream.polls for _, volts, amps in poll["records"]]

    def decoder(self, change):
        real = meter.samples

        def mutant(header, batches):
            decoded = real(header, batches)
            change(decoded)
            return decoded
        return mock.patch.object(meter, "samples", mutant)

    def watts(self):
        return native.Stream("hazards/meter/stream-001.jsonl", Bytes(self.stream.payload())).watts()

    def test_watts_are_the_exact_rational_of_the_two_recorded_integers(self):
        watts = self.watts()
        self.assertEqual(len(watts), len(self.recorded))
        for literal, (volts, amps) in zip(watts, self.recorded):
            self.assertRegex(literal, r"\A-?[0-9]+\.[0-9]{12}\Z")
            self.assertEqual(Fraction(literal), Fraction(volts * amps, 10 ** 12))
        place = self.recorded.index((19_999_999, 1_234_567))
        self.assertEqual(watts[place], "24.691338765433")                   # 19,999,999 x 1,234,567 / 10^12
        self.assertNotEqual(Fraction(watts[place]), Fraction((19_999_999 / 1e6) * (1_234_567 / 1e6)))
        self.assertEqual(watts[place + 1], "-1.250005250001")

    def test_the_binary64_guard_is_on_every_kept_sample(self):
        def ulp(member, place):
            def change(decoded):
                values = getattr(decoded, member)
                values[place] = math.nextafter(values[place], math.inf)
            return change

        def millivolts(decoded):
            decoded.vbus_v[:] = [value * 1000 for value in decoded.vbus_v]
        self.watts()                                                        # the pinned decoder agrees
        middle = len(self.recorded) // 2
        for label, change in (("the first volts", ulp("vbus_v", 0)), ("the last volts", ulp("vbus_v", -1)),
                              ("a current in the middle", ulp("ibus_a", middle)),
                              ("the last current", ulp("ibus_a", -1)), ("another scale", millivolts)):
            with self.subTest(label), self.decoder(change):
                with self.assertRaises(native.NativeRefusal) as caught:
                    self.watts()
                self.assertEqual(caught.exception.site, "stream.value_guard")
                self.assertEqual(str(caught.exception), "native intake, stream.value_guard: the pinned decoder "
                                                        "disagrees with the recorded integers")

    def test_a_refusing_guard_stops_stage_2_and_prints_nothing(self):
        intake = leg(self.bundle, self.stream).stamps()
        with self.decoder(lambda decoded: decoded.ibus_a.__setitem__(3, decoded.ibus_a[3] + 1e-9)):
            with self.assertRaises(native.NativeRefusal):
                intake.values(lambda: None, step3())

    def test_a_value_decode_that_keeps_another_count_is_meter_contaminated(self):
        def one_fewer(decoded):
            for member in ("dev_ms", "vbus_v", "ibus_a", "batch"):
                getattr(decoded, member).pop()
        intake = leg(self.bundle, self.stream).stamps()
        with self.decoder(one_fewer):
            tables = scored(intake)
        null = {"value": None, "reason": "meter_contaminated"}
        self.assertEqual((tables["hold"]["dc_in"]["mean_w"], tables["turn"]["energy_j"]["dc_in"]), (null, null))
        self.assertIs(type(tables["hold"]["gpu_rail"]["mean_w"]), float)
        self.assertIsNone(intake._points.watts)                             # and no watts were attached

    def test_the_value_pass_reads_the_polls_the_time_view_read(self):
        stream = native.Stream("hazards/meter/stream-001.jsonl", Bytes(self.stream.payload()))
        times = stream.times()
        other = model()[1]
        other.polls[10]["records"] = [(counter + 1, volts, amps) for counter, volts, amps in other.polls[10]["records"]]
        with self.assertRaises(native.NativeRefusal) as caught:
            native._watts(times, other.payload())
        self.assertEqual(caught.exception.site, "stream.decode")


# ------------------------------------------------------------------------------------ section 6: the stamps pass
PLANTED = {"power_w": "8642.03125", "smc": "97531.59375", "sidecar": "86421.40625", "idle": "75319.21875",
           "event": "64208.84375", "config": "53197.46875"}
PLANTED_MICROVOLTS, PLANTED_MICROAMPS = 1_515_870_810, 1_010_580_540


def planted_numbers():
    """Every number a reader could make of a planted member, as exact rationals."""
    volts, amps = PLANTED_MICROVOLTS, PLANTED_MICROAMPS
    return sorted({str(Fraction(text)) for text in PLANTED.values()} | {str(value) for value in (
        Fraction(volts), Fraction(amps), Fraction(volts, 10 ** 6), Fraction(amps, 10 ** 6), Fraction(volts / 1e6),
        Fraction(amps / 1e6), Fraction(volts * amps), Fraction(volts * amps, 10 ** 12),
        Fraction((volts / 1e6) * (amps / 1e6)))})


def plant_bundle(bundle):
    """Section 6.2's "never" members of a run bundle, each given a number found nowhere else: ``power_w``, a
    sidecar reading's ``values``, an event's other ``metadata`` (the idle baseline's mean among them), and members
    of the three JSON documents the intake does not name."""
    value = {name: float(text) for name, text in PLANTED.items()}
    for _, _, watts in bundle.frames:
        watts.update(dict.fromkeys(watts, PLANTED["power_w"]))
    bundle.metadata["idle_baseline"]["power_w_mean"] = value["idle"]
    anchors(bundle)["effective_clock_anchor_bound_s"] = value["config"]
    bundle.config["sampling"]["telemetry_hz"] = value["config"]
    bundle.episode["hardware"]["thermal"]["policy"]["margin_c"] = value["config"]
    for event in bundle.events:
        event["metadata"]["planted"] = value["event"]
        if "idle_baseline" in event["metadata"]:
            event["metadata"]["idle_baseline"]["power_w_mean"] = value["idle"]
    for row in bundle.sidecar:
        if row["kind"] == "reading":
            sensors = row["values"]["sensors"]
            sensors.update(dict.fromkeys(sensors, value["sidecar"]))
            for reading in row["values"]["readings"].values():
                reading["value"] = value["sidecar"]
        elif row["kind"] == "align_thermal_gate":
            row["values"]["margin_c"] = value["sidecar"]


def plant_stream(stream):
    """Bytes 4 to 11 of every sample record (Vbus, Ibus) and two SMC values of every poll."""
    for poll in stream.polls:
        poll["records"] = [(counter, PLANTED_MICROVOLTS, PLANTED_MICROAMPS) for counter, _, _ in poll["records"]]
        poll["smc"] = dict(poll["smc"], PDTR=float(PLANTED["smc"]), PSTR=float(PLANTED["smc"]))


def planted_texts():
    return (*PLANTED.values(), nf.SAMPLE.pack(0, 0, PLANTED_MICROVOLTS, PLANTED_MICROAMPS, 0, 0, 0, 0)[4:12].hex())


# RL-195 condition 1.1's probe. A profile hook: it sees every Python call of the process, so it holds whatever
# reader runs, the pinned one or a changed one. It reports (a) each function of this checkout once, by file and
# qualified name, and (b) a planted number wherever one is returned by any function or held in a local of a
# function of this checkout when it returns. Text is not a number: a line or a cell may be held as written.
VALUE_PROBE = r'''
from decimal import Decimal as _Decimal
from fractions import Fraction as _Fraction


class ValueProbe:
    NUMBERS = (int, float, _Decimal, _Fraction)
    SEQUENCES = (list, tuple, set, frozenset)
    PLAIN = (str, bytes, bool, type(None))

    MARKER = "/joulewise/"

    def __init__(self, planted, report):
        self.planted = frozenset(_Fraction(text) for text in planted)
        self.report = report
        self.called, self.leaked = set(), set()

    def holds(self, value, budget):
        stack = [value]
        while stack and budget > 0:
            budget -= 1
            item = stack.pop()
            kind = type(item)
            if kind in self.NUMBERS:
                try:
                    if item in self.planted:
                        return True
                except (TypeError, ValueError, OverflowError):
                    pass
            elif kind in self.SEQUENCES:
                stack.extend(item if len(item) <= budget else list(item)[:budget])
            elif kind is dict:
                stack.extend(list(item.values())[:budget])
        return False

    def __call__(self, frame, event, arg):
        if event not in ("call", "return"):
            return
        code = frame.f_code
        where = code.co_filename.replace("\\", "/")
        inside = self.MARKER in where
        where = where.rsplit(self.MARKER, 1)[1] if inside else where
        if event == "call":
            if inside:
                key = (where, getattr(code, "co_qualname", code.co_name))
                if key not in self.called:
                    self.called.add(key)
                    self.report("called", *key)
            return
        found = None
        if type(arg) not in self.PLAIN and self.holds(arg, 512):
            found = "returned"
        elif inside:
            for name, value in list(frame.f_locals.items()):
                if type(value) not in self.PLAIN and self.holds(value, 64):
                    found = "held in " + name
                    break
        if found:
            key = (found, where, getattr(code, "co_qualname", code.co_name))
            if key not in self.leaked:
                self.leaked.add(key)
                self.report("leak", *key)
'''
STAMP_FUNCTIONS = {
    ("cadence_looks/controls_time_fields.py", "stream_fields"), ("cadence_looks/controls_time_fields.py", "rail_rows"),
    ("external/km003c_parse.py", "sample_times"), ("external/km003c_parse.py", "clock_fit"),
    ("external/km003c_parse.py", "raw_anchor_offset_ns"), ("align/apple/sampler.py", "stamp_mapping"),
    ("cadence_looks/description_native.py", "Leg.stamps"), ("cadence_looks/description_prints.py", "leg_stamps")}
VALUE_FUNCTIONS = {
    *(("external/km003c_parse.py", name) for name in ("samples", "parse_bytes", "parse", "load", "integrate")),
    *(("cadence_looks/description_native.py", name) for name in ("_watts", "Stream.watts", "_Sensors.readings",
                                                                 "Leg.values")),
    *(("cadence_looks/description_prints.py", name) for name in (
        "leg_values", "print_leg", "exact", "_hold", "Signals.interval_values", "Signals._rail_values_in",
        "Signals._meter_rows", "Signals.energy", "Signals.average", "Signals.cross")),
    ("cadence_looks/description.py", "score")}


THIS = Path(__file__).name


class Probed:
    """The probe on this process, around one call. A frame of this test file is no reader."""

    def __init__(self):
        namespace = {}
        exec(VALUE_PROBE, namespace)
        self.events = []
        self.probe = namespace["ValueProbe"](planted_numbers(), lambda *event: self.events.append(event))

    def __enter__(self):
        sys.setprofile(self.probe)
        return self

    def __exit__(self, *_):
        sys.setprofile(None)

    @property
    def leaks(self):
        return [event[1:] for event in self.events if event[0] == "leak" and not event[2].endswith(THIS)]

    @property
    def called(self):
        return {tuple(event[1:]) for event in self.events if event[0] == "called"}


def planted_model():
    bundles, stream = model()
    plant_bundle(bundles["L001"])
    plant_stream(stream)
    return bundles["L001"], stream


class ValueBlind(Native):
    """Section 6.2: the stamps phase converts stamps, counts and status members, and never ``power_w``, bytes 2 to
    19 of a sample record, an SMC value, a sidecar reading's ``values`` or an event's other ``metadata``. RL-195's
    probe is the test, with the guards of main's lexer tests beside it; each is shown to catch a converting
    reader."""

    def test_the_stamps_phase_converts_no_planted_value(self):
        plain = leg(self.bundle, self.stream).stamps()
        bundle, stream = planted_model()
        payload = b"".join(bundle.files().values()) + stream.payload()
        for text in planted_texts():
            self.assertIn(text.encode(), payload)                           # the values are in the bytes it reads
        intake = leg(bundle, stream)
        with Probed() as probed:
            intake.stamps()
        self.assertEqual(probed.leaks, [])
        self.assertLessEqual(STAMP_FUNCTIONS, probed.called)
        self.assertFalse(VALUE_FUNCTIONS & probed.called, VALUE_FUNCTIONS & probed.called)
        # Readings move no stamp, no count and no status.
        self.assertEqual(intake.support, plain.support)
        self.assertEqual(intake.facts, plain.facts)

    def test_the_probe_reports_stage_2s_value_phase(self):
        # Not vacuous: the same probe on the phase that does convert them finds the planted values.
        bundle, stream = planted_model()
        intake = leg(bundle, stream).stamps()
        step3()
        with Probed() as probed:
            try:
                intake.values(lambda: None, step3())
            except prints.Refusal:
                pass                                                        # planted readings need not print
        self.assertTrue(probed.leaks)
        self.assertTrue(VALUE_FUNCTIONS & probed.called)
        self.assertIn(("external/km003c_parse.py", "samples"), probed.called)

    MUTANTS = {             # one changed reader per class of section 6.2's "never" list
        "power_w": ("_rails", """
def mutant(self):
    for row in lexer.rail_rows(_read(self.bundle["power_trace.csv"])):
        reading = Decimal(row[1])
    return REAL(self)
"""),
        "a sample record past its counter": ("_meter", """
def mutant(self, capture, wall_minus_mono, k):
    out = REAL(self, capture, wall_minus_mono, k)
    line = next(line for line in _text(self.stream._bytes(), "stream.fields").split(chr(10)) if '"k":"b"' in line)
    record = next(meter.SAMPLE.iter_unpack(bytes.fromhex(re.search('"p":"([0-9a-f]+)"', line).group(1))))
    return out
"""),
        "an SMC value": ("_meter", """
def mutant(self, capture, wall_minus_mono, k):
    out = REAL(self, capture, wall_minus_mono, k)
    line = next(line for line in _text(self.stream._bytes(), "stream.fields").split(chr(10)) if '"k":"b"' in line)
    project(line, {"smc": Map(DEC)}, "stream.fields")
    return out
"""),
        "the value decode, early": ("_meter", """
def mutant(self, capture, wall_minus_mono, k):
    out = REAL(self, capture, wall_minus_mono, k)
    self.stream.watts()
    return out
"""),
        "a sidecar reading's values": ("_sidecar", """
def mutant(self, hold):
    times, held, fans, names = REAL(self, hold)
    _Sensors(names, fans, held).readings()
    return times, held, fans, names
"""),
        "an event's other metadata": ("_events", """
def mutant(self, decode_tokens):
    for line in _lines(_read(self.bundle["events.jsonl"]), "events.line"):
        project(line, {"metadata": {"planted": DEC}}, "events.line")
    return REAL(self, decode_tokens)
"""),
        "a whole document": ("_clock", """
def mutant(self, quiet):
    document = json.loads(_read(self.bundle["metadata.json"]))
    return REAL(self, quiet)
"""),
    }

    @staticmethod
    def changed(name, source):
        """A replacement for ``Leg.<name>``, compiled as code of the intake's own file."""
        namespace = dict(vars(native), REAL=getattr(native.Leg, name))
        exec(compile(source, native.__file__, "exec"), namespace)
        return namespace["mutant"]

    def test_the_probe_catches_a_converting_reader(self):
        for label, (name, source) in self.MUTANTS.items():
            with self.subTest(label):
                bundle, stream = planted_model()
                intake = leg(bundle, stream)
                with mock.patch.object(native.Leg, name, self.changed(name, source)), Probed() as probed:
                    intake.stamps()
                self.assertTrue(probed.leaks, label)

    # -- the guards of main's lexer tests (tests/contracts/cadence_looks/test_ctl_dc_certificates.py), on this intake
    @staticmethod
    def refusing(convert, argument=0, texts=None):
        texts = planted_texts() if texts is None else texts

        def guarded(*args, **kwargs):
            value = args[argument] if len(args) > argument else None
            if isinstance(value, (str, bytes)) and any(text in str(value) for text in texts):
                raise AssertionError("a planted value was converted")
            return convert(*args, **kwargs)
        return guarded

    def guards(self, seen):
        class Unread:
            """A rail reading the stamps phase must pass along without looking at it."""

            def __init__(self, text):
                self.text = text

            def _interpreted(self, *_):
                raise AssertionError("a rail reading was interpreted")
            __float__ = __int__ = __index__ = __str__ = __format__ = __bool__ = __hash__ = __eq__ = __lt__ = \
                __len__ = __add__ = __iter__ = __bytes__ = _interpreted

        class Packed:
            """A poll's packed samples: only each 20-byte record's two counter bytes may be read."""

            def __init__(self, raw):
                self.raw = raw

            def __len__(self):
                return len(self.raw)

            def __getitem__(self, index):
                if type(index) is not int or index % lexer.SAMPLE_BYTES not in (0, 1):
                    raise AssertionError("a packed measurement offset was read")
                seen.append("counter")
                return self.raw[index]

        class GuardedBytes:
            fromhex = staticmethod(lambda text: Packed(bytes.fromhex(text)))
        rows = lexer.rail_rows

        def guarded_rows(payload):
            for row in rows(payload):
                seen.append("rail")
                yield [row[0], Unread(row[1]), *row[2:]]
        refuse = AssertionError("a value function ran in the stamps phase")
        take = native._take

        def guarded_take(tokens, token, form, depth):
            if form in (native.INT, native.DEC, native.TEXT) and any(text in token[1] for text in planted_texts()):
                raise AssertionError("the projector converted a planted value")
            return take(tokens, token, form, depth)
        return (
            mock.patch("json.loads", self.refusing(json.loads)),
            mock.patch.object(native, "_take", guarded_take),
            mock.patch.object(native, "float", side_effect=refuse, create=True),
            # The lexer holds a poll's payload as the hex text it is, and reads two bytes of each record of it.
            mock.patch.object(lexer, "_convert",
                              self.refusing(lexer._convert, argument=1, texts=tuple(PLANTED.values()))),
            mock.patch.object(lexer, "bytes", GuardedBytes, create=True),
            mock.patch.object(lexer, "rail_rows", guarded_rows),
            *(mock.patch.object(meter, name, side_effect=refuse)
              for name in ("samples", "parse_bytes", "parse", "load", "integrate")),
            mock.patch.object(native, "_watts", side_effect=refuse),
            mock.patch.object(native._Sensors, "readings", side_effect=refuse),
            mock.patch.object(prints, "leg_values", side_effect=refuse),
            mock.patch.object(prints, "exact", side_effect=refuse),
            mock.patch.object(prints.Signals, "interval_values", side_effect=refuse))

    def guarded(self, intake, seen):
        patches = self.guards(seen)
        for patch in patches:
            patch.start()
        try:
            return intake.stamps()
        finally:
            for patch in reversed(patches):
                patch.stop()

    def test_the_stamps_phase_passes_every_guard(self):
        plain = leg(self.bundle, self.stream).stamps()
        bundle, stream = planted_model()
        seen = []
        intake = self.guarded(leg(bundle, stream), seen)
        self.assertIn("rail", seen)
        self.assertIn("counter", seen)
        self.assertEqual((intake.support, intake.facts), (plain.support, plain.facts))

    def test_the_guards_catch_a_converting_reader(self):
        real = {name: getattr(native.Leg, name) for name in ("_rails", "_meter", "_events")}

        def rails(self):
            for row in lexer.rail_rows(native._read(self.bundle["power_trace.csv"])):
                float(row[1])
            return real["_rails"](self)

        def smc(self, capture, wall_minus_mono, k):
            line = next(line for line in native._text(self.streams[0]._bytes(), "stream.fields").split("\n")
                        if '"k":"b"' in line)
            native.project(line, {"smc": native.Map(native.DEC)}, "stream.fields")
            return real["_meter"](self, capture, wall_minus_mono, k)

        def decoded(self, capture, wall_minus_mono, k):
            out = real["_meter"](self, capture, wall_minus_mono, k)
            self.stream.watts()
            return out

        def events(self, decode_tokens):
            for line in native._lines(native._read(self.bundle["events.jsonl"]), "events.line"):
                json.loads(line)
            return real["_events"](self, decode_tokens)
        for label, (name, mutant) in {"power_w": ("_rails", rails), "an SMC value": ("_meter", smc),
                                      "the value decode": ("_meter", decoded),
                                      "a whole event": ("_events", events)}.items():
            with self.subTest(label):
                bundle, stream = planted_model()
                with mock.patch.object(native.Leg, name, mutant), self.assertRaises(AssertionError):
                    self.guarded(leg(bundle, stream), [])
        # A lexer that reads Vbus from the packed samples fails the packed guard.
        source = ("def _counters(text, where):\n"
                  "    raw = bytes.fromhex(text)\n"
                  "    volts = [int.from_bytes(raw[i + 4:i + 8], 'little') for i in range(0, len(raw), SAMPLE_BYTES)]\n"
                  "    return tuple(raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), SAMPLE_BYTES))\n")
        changed = {}
        exec(source, vars(lexer), changed)
        bundle, stream = planted_model()
        with mock.patch.object(lexer, "_counters", changed["_counters"]), self.assertRaises(AssertionError):
            self.guarded(leg(bundle, stream), [])


class StampsPass(builder.Scratch):
    """RL-234 section 6 and RL-236: before stage 1, one private file per manifest and a canonical notice."""

    READABLE_COUNTS = {"legs": 2, "readable": 2, "sites": {}, "meter_present": {"true": 2},
                       "meter_clean": {"true": 2}, "anchor_status": {"bounded": 2},
                       "trace_fallback_method": {"null": 2}}

    @staticmethod
    def planted(**seams):
        return dict({"edit_bundle": lambda world, key, bundle: plant_bundle(bundle),
                     "edit_stream": lambda world, attempt, stream: plant_stream(stream)}, **seams)

    @staticmethod
    def native_files(w, keys):
        """The files of the copy a pass over ``keys`` reads, relative to the copy."""
        wanted = []
        for key in keys:
            directory, leg_id = w.spans[key][1], key.split("/")[1]
            wanted += [f"{directory}/legs/{leg_id}/runtime/{w.bundles[key].name}/{member}"
                       for member in registered.pin_a.BUNDLE_MEMBERS]
            wanted.append(f"{directory}/hazards/meter/stream-001.jsonl")
        return wanted

    def record(self, w, stage="stage1"):
        snapshot, _, qualified, sources = registered.gates(w.repo, stage)
        return snapshot, reader.stamps_pass(snapshot, sources, qualified)

    def test_the_record_is_section_6_3s_and_carries_no_stamp_and_no_count_of_samples(self):
        w = registered.indexed(self.base)
        snapshot, record = self.record(w)
        row = {"readable": True, "site": None, "meter_present": True, "meter_clean": True, "anchor_status": "bounded",
               "trace_fallback_method": None}
        self.assertEqual(record, {
            "schema": "joulewise.cadence_description_stamps_pass.v1", "look_id": INST,
            "manifest_sha256": snapshot.row["sha256"], "input_record_sha256": frozen.sha((w.repo / w.RECORD).read_bytes()),
            "positions_sha256": frozen.sha(reader.canonical(snapshot.positions)), "counts": self.READABLE_COUNTS,
            "legs": {key: row for key in sorted(w.good)}})
        self.assertEqual(list(record["legs"]), sorted(w.good))
        # No stamp and no sample count: beside the leg count and the digest, words, flags and nulls.
        for entry in record["legs"].values():
            self.assertTrue(all(value is None or type(value) in (bool, str) for value in entry.values()), entry)

        def no_float(text):
            raise AssertionError(f"a float in the record: {text}")
        self.assertEqual(json.loads(reader.canonical(record), parse_float=no_float), record)

    def test_what_returns_under_section_6_4(self):
        """Each return of section 6.4 the single-stream world can hold; two streams over one capture is
        ``Clock.test_rl202s_tests_are_on_the_captures_extent``."""
        key = SAMPLED

        def on_bundle(change):
            return {"edit_bundle": lambda world, key_, bundle: change(bundle) if key_ == key else None}

        def unreadable(world, key_, files):
            if key_ == key:
                files["events.jsonl"] += b'{"timestamp_s": 1,\n'

        def another_boot(world, attempt, stream):
            if attempt == registered.attempt_of(key):
                stream.header["start_real_ns"] += 3600 * nf.NS

        def no_stage(bundle):
            bundle.events[:] = [event for event in bundle.events if event["event_type"] != "stage_completed"]

        def late(bundle):
            anchors(bundle)["clock_stamps"]["post_parse"]["epoch_s"] += 0.5
        returns = {
            "a member the reader cannot read": ({"edit_files": unreadable}, "events.line"),
            "a leg over section 1.4's bound": (on_bundle(late), "clock.bound"),
            "token events that fail section 3.3": (on_bundle(lambda bundle: bundle.events.remove(tokens_of(bundle)[4])),
                                                   "events.token"),
            "boot_mismatch": ({"edit_stream": another_boot}, "stream.boot_mismatch"),
            "two completion lines": (on_bundle(lambda bundle: bundle.log.append(bundle.log[1])),
                                     "runtime_log.completion"),
            "no stage event": (on_bundle(no_stage), "events.stage"),
        }
        for number, (label, (seams, site)) in enumerate(returns.items()):
            with self.subTest(label):
                w = registered.indexed(self.base / str(number), **seams)
                _, record = self.record(w)
                counts = record["counts"]
                self.assertEqual((counts["legs"], counts["readable"], counts["sites"]), (2, 1, {site: 1}))
                self.assertEqual({name: record["legs"][key][name] for name in ("readable", "site")},
                                 {"readable": False, "site": site})
                other = next(name for name in record["legs"] if name != key)
                self.assertEqual((record["legs"][other]["readable"], record["legs"][other]["site"]), (True, None))

    def test_the_pass_is_stage_2s_own_stamps_phase(self):
        w = registered.indexed(self.base)
        snapshot, _, qualified, sources = registered.gates(w.repo)
        calls, real = [], native.Leg.stamps

        def stamps(self):
            calls.append(self.key)
            return real(self)
        opened, real_open = set(), inputs.PinnedInput.open

        def spy(self, *args, **kwargs):
            opened.add(self.path.relative_to(w.copy).as_posix())
            return real_open(self, *args, **kwargs)
        with mock.patch.object(native.Leg, "stamps", stamps), mock.patch.object(inputs.PinnedInput, "open", spy), \
                mock.patch.object(native.Leg, "values", side_effect=AssertionError("a value phase ran")), \
                mock.patch.object(native, "_watts", side_effect=AssertionError("a value was decoded")):
            reader.stamps_pass(snapshot, sources, qualified)
            self.assertEqual(sorted(calls), sorted(qualified))
        # What it opens: the qualified legs' bundle members and their spans' streams, through their pins.
        self.assertEqual(opened, set(self.native_files(w, qualified)))
        del calls[:]
        with mock.patch.object(native.Leg, "stamps", stamps):
            reader.score(snapshot, sources, qualified, lambda: None)
        self.assertEqual(sorted(calls), sorted(qualified))

    def test_a_manifest_that_pins_no_inputs_has_no_pass(self):
        w = frozen.World(self.base / "world", INST)
        snapshot = reader.Snapshot(w.repo, INST, "stamps")
        _, qualified = reader.census(snapshot)
        with self.assertRaisesRegex(reader.Refusal, "the manifest pins no inputs"):
            reader.stamps_pass(snapshot, {}, qualified)

    # ------------------------------------------------------------------------------- the worker's `stamps` stage
    def destination(self, n):
        return n.private.with_name(f"stamps-pass.{n.row['sha256']}.json")

    def assert_notice(self, out, payload):
        record = json.loads(payload)
        self.assertEqual(out, reader.canonical({
            "look_id": INST, "manifest_sha256": record["manifest_sha256"],
            "input_record_sha256": record["input_record_sha256"], "positions_sha256": record["positions_sha256"],
            "record_sha256": hashlib.sha256(payload).hexdigest(), "counts": record["counts"],
        }))
        for key in record["legs"]:
            self.assertNotIn(key.encode(), out)

    def test_the_stage_runs_as_its_own_process_before_the_reservation(self):
        n = registered.registered(self.base)
        self.assertEqual(n.row["status"], "committed")
        with registered.rl190.device(boundary=True):
            code, out, err, events = frozen.invoke(n, "stamps")
        self.assertEqual((code, err), (0, b""))
        self.assertFalse([event for event in events if event[0] == "reservation_attempt"], events)
        self.assertFalse(os.path.lexists(n.private))                        # no reservation exists
        self.assertFalse(n.stage.exists() or n.evidence.exists() or n.public.exists())
        destination = self.destination(n)
        self.assertEqual(list(destination.parent.iterdir()), [destination])
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
        _, expected = self.record(n)
        payload = destination.read_bytes()
        self.assertEqual(payload, reader.canonical(expected))
        self.assertEqual(expected["counts"], self.READABLE_COUNTS)
        self.assert_notice(out, payload)
        written = {event[1] for event in events if event[0] == "write"}
        self.assertEqual(written, {str(destination)})
        # One record: a second pass refuses and leaves the first as it was.
        self.assertEqual(frozen.invoke(n, "stamps")[:3],
                         (2, b"", NOTICE.format("a stamps-only pass record already exists").encode()))
        self.assertEqual(destination.read_bytes(), payload)
        self.assertEqual(frozen.invoke(n, "stage1")[:3], (0, b"", b""))
        self.assertEqual(frozen.sha(reader.canonical(frozen.read(n.stage)["positions"])), expected["positions_sha256"])

    def test_the_stage_refuses_a_stage1_committed_row_before_opening_a_leg(self):
        n = registered.registered(self.base)
        self.assertEqual(frozen.invoke(n, "stage1")[:3], (0, b"", b""))
        registered.bind(n)
        code, out, err, events = frozen.invoke(n, "stamps")
        self.assertEqual((code, out, err), (2, b"", NOTICE.format("wrong look ledger status").encode()))
        self.assertFalse([event for event in events if event[0] in ("open", "write", "reservation_attempt")], events)
        self.assertEqual(list(self.destination(n).parent.iterdir()), [])

    def test_a_revised_committed_manifest_gets_its_own_record(self):
        n = registered.registered(self.base)
        self.assertEqual(frozen.invoke(n, "stamps")[0], 0)
        original = self.destination(n)
        original_bytes = original.read_bytes()

        manifest_path = n.row["manifest_path"]
        manifest = frozen.read(n.repo / manifest_path)
        input_ref = manifest["inputs"]["record"]
        input_path = n.repo / input_ref["path"]
        record = frozen.read(input_path)
        record["row7"]["rule"] = "revised invented row-7 description"
        frozen.put(input_path, record)
        input_ref["sha256"] = frozen.sha(input_path.read_bytes())
        frozen.put(n.repo / manifest_path, manifest)
        manifest_sha = frozen.sha((n.repo / manifest_path).read_bytes())
        registration = n.book.seal("invented revised registration")
        hashes = dict(n.row["input_hashes"], **{manifest_path: manifest_sha, input_ref["path"]: input_ref["sha256"]})
        n.row = dict(n.row, sha256=manifest_sha, registration_commit=registration, input_hashes=hashes)
        frozen.put(n.ledger, {"schema": reader.LEDGER_SCHEMA, "looks": [n.row]})
        n.book.seal("invented revised commitment")

        code, out, err, _ = frozen.invoke(n, "stamps")
        self.assertEqual((code, err), (0, b""))
        revised = self.destination(n)
        self.assertNotEqual(original, revised)
        self.assertEqual(set(revised.parent.iterdir()), {original, revised})
        self.assertEqual(original.read_bytes(), original_bytes)
        self.assertEqual(frozen.read(revised)["input_record_sha256"], input_ref["sha256"])
        self.assert_notice(out, revised.read_bytes())

    def test_a_leg_that_returns_stops_the_stage_and_is_in_the_record(self):
        def torn(world, key, files):
            if key == SAMPLED:
                files["events.jsonl"] += b'{"timestamp_s": 1,\n'
        n = registered.registered(self.base, edit_files=torn)
        code, out, err, _ = frozen.invoke(n, "stamps")
        self.assertEqual((code, err), (2, NOTICE.format(
            "stamps-only pass: 1 of 2 legs return before the reservation (RL-234 section 6.4)").encode()))
        payload = self.destination(n).read_bytes()
        record = json.loads(payload)
        self.assertEqual(record["counts"], dict(self.READABLE_COUNTS, readable=1, sites={"events.line": 1},
                                                meter_present={"true": 1, "null": 1},
                                                meter_clean={"true": 1, "null": 1}))
        self.assert_notice(out, payload)
        self.assertEqual(record["legs"][SAMPLED]["site"], "events.line")
        self.assertFalse(os.path.lexists(n.private))

    def test_a_bundle_member_missing_from_the_copy_stops_the_worker(self):
        def absent(world, key, files):
            if key == SAMPLED:
                del files["logs/runtime.log"]

        n = registered.registered(self.base, edit_files=absent)
        path = next(name for name in self.native_files(n.world, (SAMPLED,)) if name.endswith("/logs/runtime.log"))
        code, out, err, events = frozen.invoke(n, "stamps")
        expected = NOTICE.format(f"copy verification omits a per-leg input: {path}").encode()
        self.assertEqual((code, out, err), (2, b"", expected))
        self.assertFalse([event for event in events if event[0] in ("open", "reservation_attempt")], events)
        self.assertEqual(list(self.destination(n).parent.iterdir()), [])

    def test_stream_stopped_before_capture_returns_from_the_stamps_worker(self):
        def stop_before_capture(world, attempt, stream):
            if attempt == registered.attempt_of(SAMPLED):
                # The registered fixture's stream normally starts 60 s before this capture.
                start = stream.header["start_mono_ns"] + 60 * nf.NS
                stopped = nf.Stream(start - 400 * nf.NS, start - 100 * nf.NS)
                stream.header, stream.polls, stream.trailer = stopped.header, stopped.polls, stopped.trailer

        n = registered.registered(self.base, edit_stream=stop_before_capture)
        code, out, err, events = frozen.invoke(n, "stamps")
        self.assertEqual((code, err), (2, NOTICE.format(
            "stamps-only pass: 1 of 2 legs return before the reservation (RL-234 section 6.4)").encode()))
        payload = self.destination(n).read_bytes()
        record = json.loads(payload)
        self.assert_notice(out, payload)
        self.assertEqual(record["counts"], dict(self.READABLE_COUNTS, readable=1, sites={"stream.none": 1},
                                                meter_present={"true": 1, "null": 1},
                                                meter_clean={"true": 1, "null": 1}))
        self.assertEqual(record["legs"][SAMPLED], {"readable": False, "site": "stream.none", "meter_present": None,
                                                  "meter_clean": None, "anchor_status": "bounded",
                                                  "trace_fallback_method": None})
        self.assertFalse([event for event in events if event[0] == "reservation_attempt"], events)
        self.assertFalse(n.stage.exists() or n.public.exists() or n.private.exists())

        bundles, covering = model()
        covering.header.pop("start_raw_ns")
        intake = leg(bundles["L001"], covering).stamps()
        self.assertEqual(scored(intake)["hold"]["dc_in"]["mean_w"], prints.missing("meter_contaminated"))

    def test_stage_2_runs_after_the_pass_and_does_not_read_its_record(self):
        n = registered.registered(self.base)
        code, out, err, _ = frozen.invoke(n, "stamps")
        self.assertEqual((code, err), (0, b""))
        destination = self.destination(n)
        self.assert_notice(out, destination.read_bytes())
        self.assertEqual(frozen.invoke(n, "stage1")[:3], (0, b"", b""))
        registered.bind(n)
        destination.write_bytes(b"not a record\n")
        audit = f'''
def reject_pass_read(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)) and os.fsdecode(args[0]) == {str(destination)!r}:
        raise AssertionError("stage 2 opened the stamps-only record")
sys.addaudithook(reject_pass_read)
'''
        with mock.patch.dict(frozen.invoke.__globals__, PROBE=frozen.PROBE + audit):
            self.assertEqual(frozen.invoke(n, "stage2")[:3], (0, b"", b""))
        self.assertTrue(n.public.is_file())
        self.assertEqual({path.name for path in n.private.iterdir()}, set(reader.CUSTODY_NAMES))
        self.assertEqual(destination.read_bytes(), b"not a record\n")
        self.assertEqual(frozen.invoke(n, "stamps")[0], 2)                  # and no pass after the reservation

    def test_rl195s_probe_on_the_process_of_the_pass(self):
        """RL-195 condition 1.1 on the worker itself: every value member of every file the pass opens holds a
        planted number, the probe is installed in the child before its first import, and it reports nothing."""
        n = registered.registered(self.base / "planted", **self.planted())
        plain = registered.registered(self.base / "plain")
        child = VALUE_PROBE + f"_probe = ValueProbe({planted_numbers()!r}, log)\nsys.setprofile(_probe)\n"
        with mock.patch.dict(frozen.invoke.__globals__, PROBE=frozen.PROBE + child):
            code, out, err, events = frozen.invoke(n, "stamps")
        self.assertEqual((code, err), (0, b""))
        self.assertEqual([event for event in events if event[0] == "leak"], [])
        called = {tuple(event[1:]) for event in events if event[0] == "called"}
        self.assertLessEqual(STAMP_FUNCTIONS | {("cadence_looks/description.py", "stamps_pass")}, called)
        self.assertFalse(VALUE_FUNCTIONS & called, VALUE_FUNCTIONS & called)
        # The planted values are in the bytes it read, and they move nothing the pass prints.
        ours = json.loads(self.destination(n).read_bytes())
        payload = b"".join((n.copy / name).read_bytes() for name in self.native_files(n.world, ours["legs"]))
        for text in planted_texts():
            self.assertIn(text.encode(), payload)
        self.assert_notice(out, self.destination(n).read_bytes())
        code, out, err, _ = frozen.invoke(plain, "stamps")
        self.assertEqual((code, err), (0, b""))
        self.assert_notice(out, self.destination(plain).read_bytes())
        theirs = json.loads(self.destination(plain).read_bytes())
        self.assertEqual((ours["legs"], ours["counts"]), (theirs["legs"], theirs["counts"]))
        self.assertEqual(ours["counts"], self.READABLE_COUNTS)
        for text in planted_texts():
            self.assertNotIn(text.encode(), self.destination(n).read_bytes())

    def test_the_probe_in_the_child_reports_stage_2(self):
        # The same child-side probe is not vacuous: on stage 2, which converts the values, it reports them.
        n = registered.registered(self.base, **self.planted())
        self.assertEqual(frozen.invoke(n, "stage1")[:3], (0, b"", b""))
        registered.bind(n)
        child = VALUE_PROBE + f"_probe = ValueProbe({planted_numbers()!r}, log)\nsys.setprofile(_probe)\n"
        with mock.patch.dict(frozen.invoke.__globals__, PROBE=frozen.PROBE + child):
            _, _, _, events = frozen.invoke(n, "stage2")
        self.assertTrue([event for event in events if event[0] == "leak"])
        self.assertIn(["called", "external/km003c_parse.py", "samples"], events)


# -------------------------------------------------------------------------------------- section 8: deviations
class Deviations(unittest.TestCase):
    ROWS = (
        "DC-in is joined by the stream's RAW and monotonic pairs and `k`, not by the interim look's header offset.",
        "The hold's start and `turn_start_s` are the leg record's monotonic stamps plus `k`. The interim look read "
        "the turn's wall stamp from a transcript-class file (`CLR:456-460`).",
        "The interval ledger is an in-memory stamps decode, not RL-194b's pinned file.",
        "A stamps-only pass runs before the reservation.",
        "`rail_missing` is not supplied, the `clock` shift is zero, and coverage counts each channel against its own "
        "period in place of one `hold` period.",
    )

    def test_the_five_rows_and_piece_1_section_are_verbatim(self):
        document = (ROOT / DEVIATIONS).read_text(encoding="utf-8")
        lines = document.split("\n")
        numbered = [line for line in lines if line[:3] in {f"{number}. " for number in range(1, 10)}]
        self.assertEqual(numbered, [f"{number}. {row}" for number, row in enumerate(self.ROWS, start=1)])
        self.assertIn("RL-234 section 8", "\n".join(lines))
        self.assertIn("2026-12-03", "\n".join(lines))
        piece = ("## 2026-11-19: RL-190 section 3.3\n\n"
                 "Piece 1's hand-read (RS411) was signed late. Queue b and the two later kits ran before the signature "
                 "(RS465). The order of an operational gate was missed; no blinding rule was touched (RLD:22443-22445).\n")
        self.assertEqual(document[document.rfind("\n## ") + 1:], piece)


if __name__ == "__main__":
    unittest.main()
