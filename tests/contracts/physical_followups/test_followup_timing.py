"""Proposed physical_followups timing contract. Synthetic records only."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime
from decimal import localcontext
from hashlib import sha256
from importlib import import_module
from io import StringIO
import json
import math
import unittest
from zoneinfo import ZoneInfo

from joulewise.clock import FakeClock
from joulewise.powermetrics_fiducial import capture_wall_time_from_events
from joulewise.uncertainty_evidence import (
    ACTIVE_CAPTURE_ANCHOR_METHOD, STAMP_ORDER, resolve_clock_evidence_deriver,
)

ZONE = "America/Los_Angeles"
PACIFIC = ZoneInfo(ZONE)
SOURCES = ("CLOCK_UPTIME_RAW", "CLOCK_MONOTONIC_RAW")
SCHEDULE = (
    "2031-03-08T08:00:00-08:00",
    "2031-03-09T01:59:59-08:00",
    "2031-11-02T01:30:00-07:00",
)
PAIRS = ((0, 41), (7_700_000_000_001, 7_700_000_000_042))


def digest(label):
    return sha256(label.encode("ascii")).hexdigest()


def number_token(value):
    # Preserve the writer's number token, without first parsing it as binary64.
    return json.loads(json.dumps(value, allow_nan=False), parse_float=str, parse_int=str)


def writer_stamps(epoch, delay):
    # Same stamp call, independent event read and embedded stamp as the writer.
    # Zero native records exercises the unresolved branch without a capture.
    clock = FakeClock(epoch)
    stamps = {name: clock.stamp() for name in STAMP_ORDER[:3]}
    capture = stamps["sampling_started"].epoch_s
    clock.sleep(delay)
    events = [dict(timestamp_s=clock.now(), event_type="sampling_started",
                   phase="instrument_validation", message="sampling_started", metadata={})]
    clock.sleep(1.0)
    stamps.update({name: clock.stamp() for name in STAMP_ORDER[3:]})
    events.append(dict(timestamp_s=clock.now(), event_type="sampling_stopped",
                       phase="instrument_validation", message="sampling_stopped", metadata={}))
    raw = b"".join(json.dumps(row, sort_keys=True).encode() + b"\n" for row in events)
    derive = resolve_clock_evidence_deriver(ACTIVE_CAPTURE_ANCHOR_METHOD)
    evidence, _ = derive(stamps=stamps, records=())
    embedded = evidence["clock_anchor"]["clock_stamps"]["sampling_started"]["epoch_s"]
    return str(capture), number_token(capture), number_token(embedded), capture_wall_time_from_events(raw)


def assign_stamp(day, epoch, delay=0.0):
    receipt, evidence, embedded, minimum = writer_stamps(epoch, delay)
    row = day["d01"]
    row["capture_wall_time_s"] = receipt
    row["proof"].update(capture_wall_time_s=evidence, sampling_started_epoch_s=embedded,
                        events_min_s=minimum)


def invented_series(n=3):
    roster = tuple(dict(session=f"demo-{i}", date=s[:10], scheduled=s,
                        attempts=tuple(f"demo-{i}-d{slot:02}" for slot in range(1, 13)))
                   for i, s in enumerate(SCHEDULE, 1))
    seal = dict(registration=digest("registration"), build="25G429", zone=ZONE,
                base=(402, digest("prefix")), roster=roster)
    prior = seal["base"]
    days = []
    for i, entry in enumerate(roster[:n], 1):
        session = entry["session"]
        boot = f"00112233-4455-4677-8899-aabbccddee{i:02}"
        plan = digest("plan" + session)
        opening = (prior[0] + 2, digest("opening" + session))
        terminal = (opening[0] + 48, digest("terminal" + session))
        artifacts = tuple(digest(kind + session) for kind in ("manifest", "evidence", "events"))
        attempt = entry["attempts"][0]
        row = dict(session=session, slot="d01", attempt=attempt,
                   pin=(opening[0] + 4, digest("receipt" + session)), artifacts=artifacts,
                   proof=dict(validation_id=attempt, artifacts=artifacts))
        edges = tuple(dict(phase=phase, registration=seal["registration"], session=session,
                           plan=plan, pin=pin, boot=boot, source=SOURCES,
                           monotonic_ns=mono, monotonic_raw_ns=raw)
                      for phase, pin, (mono, raw) in zip(("start", "end"), (prior, terminal),
                                                        PAIRS, strict=True))
        day = dict(registration=seal["registration"], session=session, scheduled=entry["scheduled"],
                   attempts=entry["attempts"], plan=plan, prior=prior, opening=opening,
                   terminal=terminal, boot=boot, d01=row, edges=edges)
        assign_stamp(day, datetime.fromisoformat(entry["scheduled"]).timestamp())
        days.append(day)
        prior = terminal
    return seal, tuple(days)


def abort_after(day, finals):
    # A separate abort receipt follows the finalization prefix.
    pin = (day["opening"][0] + 4 * finals + 2, digest("abort"))
    day["terminal"] = pin
    day["edges"][1]["pin"] = pin
    if not finals:
        day["d01"] = None


class TimingContract(unittest.TestCase):
    def setUp(self):
        self.seal, self.days = invented_series()
        self.day = self.days[0]
        self.row = self.day["d01"]
        self.proof = self.row["proof"]
        self.start, self.end = self.day["edges"]
        self.project = import_module("joulewise.followup_timing").project_timing

    def check(self, *, actual=SCHEDULE[0], clocks=PAIRS, day=None):
        target = self.day if day is None else day
        result = self.project(self.seal, (target,), pacific=PACIFIC)
        self.assertEqual(result, (dict(scheduled=self.seal["roster"][0]["scheduled"],
                                       actual=actual, clocks=clocks),))
        self.assertIs(type(result[0]), dict)

    def refuse(self, seal=None, days=None, zone=PACIFIC):
        with self.assertRaisesRegex(ValueError, "^timing_input$"):
            self.project(self.seal if seal is None else seal,
                         self.days if days is None else days, pacific=zone)

    def test_fixed_schedule_prefix_no_output_or_mutation(self):
        original = deepcopy((self.seal, self.days))
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            for n in (0, 1, 2, 3, 3):
                expected = tuple(dict(scheduled=s, actual=s, clocks=PAIRS) for s in SCHEDULE[:n])
                self.assertEqual(self.project(self.seal, self.days[:n], pacific=PACIFIC), expected)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual((self.seal, self.days), original)

    def test_validate_all_dates_and_attempts_even_before_first_day(self):
        roster = self.seal["roster"]
        for changes in (dict(zone="UTC"), dict(build="25G83"), dict(registration="A"*64),
                        dict(base=(403, digest("other"))), dict(base=(True, digest("x"))),
                        dict(roster=roster[:2]), dict(roster=list(roster))):
            self.refuse({**self.seal, **changes}, ())
        for changes in (dict(session=roster[0]["session"]), dict(date=roster[1]["date"]),
                        dict(date="2031-02-29"), dict(date="20311102"),
                        dict(attempts=roster[2]["attempts"][:11]),
                        dict(attempts=roster[2]["attempts"][:11] + roster[0]["attempts"][:1]),
                        dict(attempts=("",) + roster[2]["attempts"][1:]),
                        dict(attempts=("dup",) * 12)):
            seal = deepcopy(self.seal)
            seal["roster"][2].update(**changes)
            self.refuse(seal, ())

    def test_pacific_schedule_must_round_trip_at_seconds(self):
        self.refuse(zone=ZoneInfo("UTC"))
        for scheduled in ("2031-03-09T02:30:00-08:00", "2031-03-09T03:00:00-08:00",
                          "2031-03-09T01:59:59-07:00", "2031-03-09T01:59:59",
                          "2031-03-09T01:59:59Z", "2031-03-09T01:59:59.000-08:00",
                          "2031-03-09T01:59-08:00", "2031-03-09 01:59:59-08:00",
                          "2031-03-08T23:59:59-08:00", "2031-03-09T01:59:59-0800", None):
            seal = deepcopy(self.seal)
            seal["roster"][1]["scheduled"] = scheduled
            self.refuse(seal, ())

    def test_swaps_repeats_wrong_priors_and_changed_plan_schedule(self):
        a, b, c = self.days
        for days in ((b, a), (c,), (a, a), (a, c), self.days + (c,), list(self.days)):
            self.refuse(days=days)
        for changes in (dict(session=c["session"]), dict(registration=digest("other")),
                        dict(attempts=b["attempts"][::-1]), dict(plan="bad"),
                        dict(prior=(b["prior"][0], digest("other branch"))),
                        dict(opening=b["prior"]), dict(terminal=b["opening"]),
                        dict(scheduled="2031-03-09T01:59:58-08:00")):
            self.refuse(days=(a, {**b, **changes}))
        self.refuse(days=({**a, "terminal": None}, b))

    def test_missed_assignment_and_unobserved_future(self):
        missing = dict(scheduled=SCHEDULE[1], actual=None, clocks=None)
        result = self.project(self.seal, (self.day, None), pacific=PACIFIC)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[1], missing)

    def test_abort_before_d01_does_not_substitute_a_later_slot(self):
        abort_after(self.day, 0)
        self.check(actual=None)
        self.day["d01"] = {**self.row, "slot": "d02", "attempt": self.day["attempts"][1]}
        self.check(actual=None)

    def test_abort_after_two_finals_keeps_original_d01_and_whole_session_edges(self):
        abort_after(self.day, 2)
        self.check()

    def test_open_prefix_keeps_finalized_d01_but_no_end_is_inferred(self):
        self.day.update(terminal=None, edges=(self.start,))
        self.check(clocks=None)
        self.day["d01"] = None
        self.check(actual=None, clocks=None)

    def test_authentic_early_or_off_date_start_remains_observable(self):
        for actual in ("2031-03-08T07:59:59-08:00", "2031-03-09T00:00:05-08:00"):
            assign_stamp(self.day, datetime.fromisoformat(actual).timestamp())
            self.check(actual=actual)

    def test_writer_stamp_floors_before_midnight_even_if_event_is_tomorrow(self):
        epoch = math.nextafter(1797753600.0, 0.0)
        assign_stamp(self.day, epoch, 0.25)
        self.assertEqual(self.row["capture_wall_time_s"], "1797753599.9999998")
        self.assertGreater(self.proof["events_min_s"], 1797753600.0)
        with localcontext() as ctx:
            ctx.prec = 6
            self.check(actual="2026-12-19T23:59:59-08:00")
        assign_stamp(self.day, 1797753600.0)
        self.check(actual="2026-12-20T00:00:00-08:00")

    def test_actual_spring_gap_and_both_fall_offsets(self):
        assign_stamp(self.days[1], datetime.fromisoformat(SCHEDULE[1]).timestamp() + 1)
        for offset in ("-07:00", "-08:00"):
            instant = "2031-11-02T01:30:00" + offset
            self.seal["roster"][2]["scheduled"] = self.days[2]["scheduled"] = instant
            assign_stamp(self.days[2], datetime.fromisoformat(instant).timestamp())
            result = self.project(self.seal, self.days, pacific=PACIFIC)
            self.assertEqual(result[1]["actual"], "2031-03-09T03:00:00-07:00")
            self.assertEqual(result[2]["actual"], instant)
            self.assertEqual(result[2]["scheduled"], instant)
        self.seal["roster"][2]["scheduled"] = self.days[2]["scheduled"] = SCHEDULE[2]
        self.assertEqual(self.project(self.seal, self.days, pacific=PACIFIC)[2]["actual"],
                         "2031-11-02T01:30:00-08:00")

    def test_same_stamp_three_places_and_independent_minimum(self):
        epoch = datetime.fromisoformat(SCHEDULE[0]).timestamp()
        assign_stamp(self.day, epoch, 1.0)
        self.check()
        self.proof["events_min_s"] = math.nextafter(epoch + 1.0, math.inf)
        self.check(actual=None)
        self.proof["events_min_s"] = epoch - 1.0
        self.check()
        self.proof["events_min_s"] = math.nextafter(epoch - 1.0, 0.0)
        self.check(actual=None)
        for owner, field in ((self.row, "capture_wall_time_s"), (self.proof, "capture_wall_time_s"),
                             (self.proof, "sampling_started_epoch_s")):
            assign_stamp(self.day, epoch)
            owner[field] += "00000001"  # distinct decimal, identical binary64
            self.assertEqual(float(owner[field]), epoch)
            self.check(actual=None)
        assign_stamp(self.day, epoch)
        self.proof["capture_wall_time_s"] += "00"
        self.check()

    def test_d01_identity_and_artifact_bindings(self):
        for changes in (dict(attempt=self.day["attempts"][1]), dict(slot="d02"),
                        dict(session=self.days[1]["session"]), dict(pin=self.day["opening"]),
                        dict(pin=self.day["terminal"]), dict(proof=None),
                        dict(proof=self.days[1]["d01"]["proof"])):
            self.check(day={**self.day, "d01": {**self.row, **changes}}, actual=None)
        for key in ("artifacts", "validation_id"):
            for i in range(3 if key == "artifacts" else 1):
                proof = deepcopy(self.proof)
                if key == "artifacts":
                    old = proof[key]
                    proof[key] = old[:i] + (digest("wrong"),) + old[i+1:]
                else:
                    proof[key] = self.day["attempts"][1]
                self.check(day={**self.day, "d01": {**self.row, "proof": proof}}, actual=None)

    def test_bad_time_facts_do_not_erase_a_sound_clock_pair(self):
        for value in ("NaN", "Infinity", "-Infinity", "", " 1", "1_000", "1.", "01", "١",
                      "1e999999999", "-1", None, True, 1.0, float("nan"), 1):
            row = deepcopy(self.row)
            row["capture_wall_time_s"] = value
            row["proof"].update(capture_wall_time_s=value, sampling_started_epoch_s=value)
            self.check(day={**self.day, "d01": row}, actual=None)
        for value in (None, True, 1, "1.0", float("nan"), math.inf, -math.inf, -0.25):
            self.proof["events_min_s"] = value
            self.check(actual=None)

    def test_lexeme_and_type_errors_with_otherwise_matching_times(self):
        token = self.row["capture_wall_time_s"]
        for value in (" " + token, "+" + token, "0" + token, token + " ",
                      token[:2] + "_" + token[2:], float(token), int(float(token))):
            self.assertEqual(float(value), self.proof["events_min_s"])
            row = deepcopy(self.row)
            row["capture_wall_time_s"] = value
            self.check(day={**self.day, "d01": row}, actual=None)
        self.proof["events_min_s"] = int(float(token))
        self.check(actual=None)

    def test_an_unknown_earlier_fact_never_suppresses_later_timing(self):
        self.proof["events_min_s"] = None
        self.days[1]["edges"] = ()
        result = self.project(self.seal, self.days, pacific=PACIFIC)
        self.assertEqual(result, (
            dict(scheduled=SCHEDULE[0], actual=None, clocks=PAIRS),
            dict(scheduled=SCHEDULE[1], actual=SCHEDULE[1], clocks=None),
            dict(scheduled=SCHEDULE[2], actual=SCHEDULE[2], clocks=PAIRS),
        ))

    def test_missing_repeated_reversed_or_foreign_boundaries(self):
        other = self.days[1]["edges"]
        for edges in ((), (self.end,), (self.start,), (self.end, self.start),
                      (self.start, self.start), (self.end, self.end),
                      (self.start, self.end, self.end), other, (self.start, other[1])):
            self.check(day={**self.day, "edges": edges}, clocks=None)

    def test_both_edges_must_match_plan_launch_boot_and_original_pins(self):
        for edge in self.day["edges"]:
            for key, bad in (("session", "other"), ("registration", digest("other")),
                             ("plan", digest("other")), ("pin", (edge["pin"][0], digest("fork"))),
                             ("boot", None), ("boot", "bad"), ("boot", self.days[1]["boot"]),
                             ("source", ("CLOCK_MONOTONIC", "CLOCK_MONOTONIC_RAW")),
                             ("source", SOURCES[::-1])):
                old = edge[key]
                edge[key] = bad
                self.check(clocks=None)
                edge[key] = old
        for other in (None, self.days[1]["boot"]):
            self.check(day={**self.day, "boot": other}, clocks=None)
        self.start["boot"] = self.end["boot"] = self.day["boot"] = "bad"
        self.check(clocks=None)

    def test_ns_are_exact_increasing_integers_in_both_series(self):
        class Counter(int):
            pass
        for key in ("monotonic_ns", "monotonic_raw_ns"):
            for value in (None, -1, False, 1.0, "1", Counter(1), math.inf, float("nan")):
                self.check(day={**self.day, "edges": ({**self.start, key: value}, self.end)},
                           clocks=None)
            for back in (0, 1):
                edge = {**self.start, key: self.end[key] + back}
                self.check(day={**self.day, "edges": (edge, self.end)}, clocks=None)

    def test_preserve_both_signs_and_low_bits_without_classification(self):
        base = 2**55
        for change in (-100_000_001, -100_000_000, 0, 100_000_000, 100_000_001):
            self.start.update(monotonic_ns=base, monotonic_raw_ns=base + 123_456_789)
            self.end.update(monotonic_ns=base + 10**12, monotonic_raw_ns=base + 10**12 + 123_456_789 + change)
            self.check(clocks=((base, base + 123_456_789),
                               (base + 10**12, base + 10**12 + 123_456_789 + change)))

    def test_aliases_cannot_cross_receipt_boundaries(self):
        for field in ("prior", "opening", "terminal"):
            pin = (self.row["pin"][0], self.day[field][1])
            self.check(day={**self.day, "d01": {**self.row, "pin": pin}}, actual=None)
        for target, prior in (("opening", "prior"), ("terminal", "opening")):
            bad = deepcopy(self.day)
            bad[target] = bad[target][0], bad[prior][1]
            self.refuse(days=(bad,))
        self.start["pin"] = float(self.start["pin"][0]), self.start["pin"][1]
        self.check(clocks=None)

    def test_zero_boot_and_malformed_edges(self):
        self.start["boot"] = self.end["boot"] = self.day["boot"] = "00000000-0000-0000-0000-000000000000"
        self.check(clocks=None)
        del self.end["phase"]
        self.refuse(days=(self.day,))

    def test_no_raw_fields_or_custom_objects_reach_the_projection(self):
        class Opaque:
            def __repr__(self):
                raise AssertionError("unexpected rendering")
            def __bool__(self):
                raise AssertionError("unexpected evaluation")

        for owner in (self.seal, self.seal["roster"][1], self.day, self.start, self.row, self.proof):
            owner["unexpected"] = Opaque()
            self.refuse()
            del owner["unexpected"]
        bad = deepcopy(self.day)
        del bad["edges"]
        self.refuse(days=(bad,))


if __name__ == "__main__":
    unittest.main()
