"""Adversarial timing cases beyond the frozen contract. Synthetic records only."""

import ast
from copy import deepcopy
from datetime import datetime
from decimal import Inexact, Rounded, localcontext
from pathlib import Path
import unittest
from zoneinfo import TZPATH, ZoneInfo

from joulewise import followup_timing
from joulewise.followup_timing import project_timing
from tests.contracts.physical_followups import test_followup_timing as fx

PACIFIC, PAIRS, SCHEDULE, digest = fx.PACIFIC, fx.PAIRS, fx.SCHEDULE, fx.digest
EPOCH = int(datetime.fromisoformat(SCHEDULE[0]).timestamp())


class Hostile:
    """Any rendering, comparison, hashing or truth test of this value fails."""

    def _fail(self, *_):
        raise AssertionError("unexpected use of an opaque value")

    __repr__ = __str__ = __bool__ = __eq__ = __ne__ = __lt__ = __gt__ = _fail
    __len__ = __iter__ = __int__ = __float__ = __index__ = __format__ = _fail
    __hash__ = None


class Text(str):
    pass


class Whole(int):
    pass


class Real(float):
    pass


class Pair(tuple):
    pass


class Record(dict):
    pass


class Zone(ZoneInfo):
    pass


class TimingEdges(unittest.TestCase):
    def setUp(self):
        self.seal, self.days = fx.invented_series()
        self.day = self.days[0]
        self.row = self.day["d01"]
        self.proof = self.row["proof"]
        self.start, self.end = self.day["edges"]

    def run_all(self, days=None, seal=None, zone=PACIFIC):
        return project_timing(self.seal if seal is None else seal,
                              self.days if days is None else days, pacific=zone)

    def facts(self, index=0, **kwargs):
        result = self.run_all(**kwargs)[index]
        return result["actual"], result["clocks"]

    def refuse(self, **kwargs):
        try:
            self.run_all(**kwargs)
        except ValueError as caught:
            error = caught
        else:
            self.fail("accepted")
        self.assertIs(type(error), ValueError)
        self.assertEqual(error.args, ("timing_input",))
        self.assertIsNone(error.__cause__)
        self.assertIsNone(error.__context__)
        frames = []
        trace = error.__traceback__
        while trace is not None:
            frames.append(trace.tb_frame.f_code.co_name)
            trace = trace.tb_next
        self.assertEqual(frames[-1], "project_timing")  # no inner frame keeps evidence

    def stamp(self, receipt, evidence=None, embedded=None, events=None, day=None):
        row = (self.day if day is None else day)["d01"]
        row["capture_wall_time_s"] = receipt
        row["proof"].update(
            capture_wall_time_s=receipt if evidence is None else evidence,
            sampling_started_epoch_s=receipt if embedded is None else embedded,
            events_min_s=float(receipt) if events is None else events)

    # Refusal hygiene and exact types

    def test_refusal_carries_no_cause_context_or_inner_frame(self):
        self.refuse(seal=None, days=[])
        self.refuse(seal={**self.seal, "build": Hostile()})
        self.refuse(days=(Hostile(),))
        self.refuse(days=Hostile())
        self.refuse(seal=Hostile())
        self.refuse(zone=Hostile())
        self.refuse(zone=None)
        self.refuse(zone="America/Los_Angeles")

    def test_subclasses_never_stand_in_for_built_in_types(self):
        self.refuse(seal=Record(self.seal))
        self.refuse(days=Pair(self.days))
        self.refuse(days=(Record(self.day),))
        self.refuse(zone=Zone("America/Los_Angeles"))
        # Minimal systems may omit backward links. Keep the same Pacific
        # transition bytes and change only the key presented to the verifier.
        for root in TZPATH:
            zone_file = Path(root) / fx.ZONE
            if zone_file.is_file():
                break
        else:
            from importlib.resources import files
            zone_file = files("tzdata.zoneinfo.America").joinpath("Los_Angeles")
        with zone_file.open("rb") as stream:
            self.refuse(zone=ZoneInfo.from_file(stream, key="US/Pacific"))
        for key, value in (("registration", Text(self.seal["registration"])),
                           ("build", Text("25G429")), ("zone", Text(fx.ZONE)),
                           ("base", Pair(self.seal["base"])),
                           ("base", (Whole(402), self.seal["base"][1])),
                           ("base", (402, Text(self.seal["base"][1]))),
                           ("base", (402.0, self.seal["base"][1])),
                           ("roster", Pair(self.seal["roster"]))):
            self.refuse(seal={**self.seal, key: value}, days=())
        for key, value in (("session", Text(self.day["session"])),
                           ("date", Text(SCHEDULE[0][:10])), ("scheduled", Text(SCHEDULE[0])),
                           ("attempts", Pair(self.day["attempts"])),
                           ("attempts", (Text(self.day["attempts"][0]),) + self.day["attempts"][1:])):
            seal = deepcopy(self.seal)
            seal["roster"][0][key] = value
            self.refuse(seal=seal, days=())
        for key, value in (("session", Text(self.day["session"])),
                           ("registration", Text(self.day["registration"])),
                           ("scheduled", Text(SCHEDULE[0])), ("attempts", list(self.day["attempts"])),
                           ("plan", Text(self.day["plan"])), ("plan", self.day["plan"].upper()),
                           ("plan", self.day["plan"][:63]), ("plan", None),
                           ("prior", Pair(self.day["prior"])), ("prior", list(self.day["prior"])),
                           ("opening", (Whole(self.day["opening"][0]), self.day["opening"][1])),
                           ("opening", None), ("opening", self.day["opening"] + (1,)),
                           ("terminal", (True, self.day["terminal"][1])),
                           ("terminal", (float(self.day["terminal"][0]), self.day["terminal"][1])),
                           ("terminal", (self.day["terminal"][0], self.day["terminal"][1].upper())),
                           ("terminal", False), ("terminal", ())):
            self.refuse(days=({**self.day, key: value},))

    def test_hostile_values_are_never_rendered_compared_or_hashed(self):
        for owner, keys in ((self.seal, fx.deepcopy(tuple(self.seal))),
                            (self.seal["roster"][2], ("session", "date", "attempts", "scheduled")),
                            (self.day, ("registration", "session", "scheduled", "attempts", "plan",
                                        "prior", "opening", "terminal", "d01", "edges"))):
            for key in keys:
                old, owner[key] = owner[key], Hostile()
                self.refuse()
                owner[key] = old
        for owner, keys, unknown in (
                (self.day, ("boot",), 1),
                (self.row, ("session", "slot", "attempt", "capture_wall_time_s"), 0),
                (self.proof, ("validation_id", "capture_wall_time_s",
                              "sampling_started_epoch_s", "events_min_s"), 0),
                (self.start, ("phase", "registration", "session", "plan", "boot",
                              "monotonic_ns", "monotonic_raw_ns"), 1),
                (self.end, ("phase", "boot", "monotonic_ns", "monotonic_raw_ns"), 1)):
            for key in keys:
                old, owner[key] = owner[key], Hostile()
                expected = [SCHEDULE[0], PAIRS]
                expected[unknown] = None
                self.assertEqual(self.facts(), tuple(expected), key)
                owner[key] = old
        for owner, key in ((self.row, "pin"), (self.row, "artifacts"), (self.proof, "artifacts"),
                           (self.start, "pin"), (self.end, "source")):
            old = owner[key]
            for inner in ((Hostile(),) * len(old), (Hostile(),), ()):
                owner[key] = inner
                if owner is self.row and key == "pin" and len(inner) != 2:
                    self.refuse()
                else:
                    self.assertIn(None, self.facts(), key)
            owner[key] = Hostile()
            self.refuse()
            owner[key] = old
        self.assertEqual(self.facts(), (SCHEDULE[0], PAIRS))

    def test_foreign_keys_and_wrong_containers_refuse(self):
        class Key:
            def __hash__(self):
                return hash("phase")
            def __eq__(self, other):
                raise AssertionError("unexpected key comparison")

        edge = dict(self.end)
        del edge["phase"]
        edge[Key()] = "end"
        self.refuse(days=({**self.day, "edges": (self.start, edge)},))
        for owner in (self.seal, self.day, self.row, self.proof, self.start):
            first = next(iter(owner))
            owner[first.encode()] = owner.pop(first)
            self.refuse()
            owner[first] = owner.pop(first.encode())
        for changes in (dict(d01=()), dict(d01=False), dict(d01=[self.row]),
                        dict(d01={**self.row, "proof": ()}), dict(d01={**self.row, "proof": False}),
                        dict(d01={**self.row, "pin": None}),
                        dict(d01={**self.row, "pin": list(self.row["pin"])}),
                        dict(d01={**self.row, "artifacts": list(self.row["artifacts"])}),
                        dict(d01={**self.row, "artifacts": None}),
                        dict(d01={**self.row, "proof": {**self.proof, "artifacts": None}}),
                        dict(edges=None), dict(edges=[self.start, self.end]),
                        dict(edges=(self.start, None)), dict(edges=(self.start, (self.end,))),
                        dict(edges=({**self.start, "pin": None}, self.end)),
                        dict(edges=({**self.start, "pin": list(self.start["pin"])}, self.end)),
                        dict(edges=(self.start, {**self.end, "source": list(fx.SOURCES)})),
                        dict(edges=(self.start, {**self.end, "source": "CLOCK_UPTIME_RAW"}))):
            self.refuse(days=({**self.day, **changes},))
        # A malformed record refuses even where its fact is already unknown.
        self.refuse(days=({**self.day, "terminal": None, "edges": ({},)},))
        self.refuse(days=({**self.day, "d01": {**self.row, "proof": {}}},))

    def test_tuple_contents_are_witnesses_not_shapes(self):
        deep = ()
        for _ in range(5000):
            deep = (deep,)
        for pin in (self.start["pin"] + (1,), (), deep, (self.start["pin"][1], self.start["pin"][0]),
                    (Whole(self.start["pin"][0]), self.start["pin"][1])):
            self.assertEqual(self.facts(days=({**self.day, "edges": ({**self.start, "pin": pin}, self.end)},)),
                             (SCHEDULE[0], None))
        for source in (fx.SOURCES + ("CLOCK_REALTIME",), fx.SOURCES[:1], deep, (),
                       (Text(fx.SOURCES[0]), fx.SOURCES[1]), ("clock_uptime_raw", fx.SOURCES[1])):
            edge = {**self.end, "source": source}
            self.assertEqual(self.facts(days=({**self.day, "edges": (self.start, edge)},)),
                             (SCHEDULE[0], None))
        good = self.row["artifacts"]
        for where in ("artifacts", "proof"):  # order is part of the receipt triple
            row = deepcopy(self.row)
            (row if where == "artifacts" else row["proof"])["artifacts"] = good[::-1]
            self.assertEqual(self.facts(days=({**self.day, "d01": row},)), (None, PAIRS))
        for artifacts in (good[:2], good + good[:1], (), deep,
                          (good[0].upper(),) + good[1:], (Text(good[0]),) + good[1:]):
            for where in ("row", "proof", "both"):
                row = deepcopy(self.row)
                if where != "proof":
                    row["artifacts"] = artifacts
                if where != "row":
                    row["proof"]["artifacts"] = artifacts
                self.assertEqual(self.facts(days=({**self.day, "d01": row},)), (None, PAIRS))

    # Seal and schedule

    def test_schedule_extremes_refuse_without_overflow(self):
        for scheduled in ("0000-01-01T00:00:00-08:00", "0001-01-01T00:00:00-08:00",
                          "9999-12-31T23:59:59-08:00", "9999-12-31T23:59:59-23:59",
                          "2031-03-08T08:00:00-24:00", "2031-03-08T08:00:00-99:99",
                          "2031-03-08T07:60:00-08:60", "2031-03-08T08:00:60-08:00",
                          "2031-03-08T24:00:00-08:00", "2031-03-08T16:00:00+00:00",
                          "2031-03-08T08:00:00\u221208:00", "2031-03-08t08:00:00-08:00",
                          "2031-03-08T08:00:00-08:00\n", "\uff12031-03-08T08:00:00-08:00",
                          "2031-03-08T08:00:00-08:00:00", b"2031-03-08T08:00:00-08:00", 1930752000):
            seal = deepcopy(self.seal)
            seal["roster"][0]["scheduled"] = scheduled
            self.refuse(seal=seal, days=())
        for dates in (("2031-03-08", "2031-03-08"), ("2031-03-09", "2031-03-08")):
            seal = deepcopy(self.seal)
            for entry, day in zip(seal["roster"], dates):
                entry.update(date=day, scheduled=day + "T08:00:00-08:00")
            self.refuse(seal=seal, days=())
        for date in ("2031-3-08", "2031-03-08 ", "\u0662031-03-08", "0000-03-08", "2031-13-08"):
            seal = deepcopy(self.seal)
            seal["roster"][0]["date"] = date
            self.refuse(seal=seal, days=())

    def test_seal_pins_and_digests_are_strict(self):
        good = self.seal["base"][1]
        for base in ((402,), (402, good, good), (402, good.upper()), (402, good[:63]),
                     (402, good + "0"), (402, good[:63] + "g"), (402, good[:63] + "\n"),
                     (402, None), (0, good), (-402, good), ("402", good), None):
            self.refuse(seal={**self.seal, "base": base}, days=())
        for registration in (good.upper(), good[:63] + "\u0661", "", None, 0):
            self.refuse(seal={**self.seal, "registration": registration}, days=())
        self.refuse(seal={k: v for k, v in self.seal.items() if k != "zone"}, days=())
        seal = deepcopy(self.seal)
        del seal["roster"][1]["date"]
        self.refuse(seal=seal, days=())

    # Order and linkage

    def test_missed_and_open_sessions_in_every_position(self):
        a, b, c = self.days
        missing = [dict(scheduled=s, actual=None, clocks=None) for s in SCHEDULE]
        self.assertEqual(self.run_all(days=(None, None, None)), tuple(missing))
        self.assertEqual(self.run_all(days=(None,)), (missing[0],))
        relinked = deepcopy(b)
        relinked["prior"] = relinked["edges"][0]["pin"] = self.seal["base"]
        self.assertEqual(self.run_all(days=(None, relinked)),
                         (missing[0], dict(scheduled=SCHEDULE[1], actual=SCHEDULE[1], clocks=PAIRS)))
        self.refuse(days=(None, b))  # prior must be the unchanged base
        skipped = deepcopy(c)
        skipped["prior"] = skipped["edges"][0]["pin"] = a["terminal"]
        self.assertEqual(self.run_all(days=(a, None, skipped))[2],
                         dict(scheduled=SCHEDULE[2], actual=SCHEDULE[2], clocks=PAIRS))
        self.refuse(days=(a, None, c))
        opened = {**a, "terminal": None}
        self.assertEqual(self.run_all(days=(opened, None)),
                         (dict(scheduled=SCHEDULE[0], actual=SCHEDULE[0], clocks=None), missing[1]))
        for later in (skipped, c, {**c, "prior": opened["opening"]}, {**c, "prior": self.seal["base"]}):
            self.refuse(days=(opened, None, later))
        self.refuse(days=(opened, {**b, "prior": opened["opening"]}))

    def test_receipt_digests_never_repeat_across_the_prefix(self):
        a, b, c = self.days
        for target, source in (("opening", a["prior"]), ("opening", a["opening"]),
                               ("opening", a["terminal"]), ("terminal", a["prior"]),
                               ("terminal", a["opening"]), ("terminal", a["terminal"])):
            bad = {**c, target: (c[target][0], source[1])}
            self.refuse(days=(a, b, bad))
        self.refuse(days=({**a, "terminal": (a["terminal"][0], a["prior"][1])},))
        for changes in (dict(opening=(a["prior"][0], digest("o"))),
                        dict(opening=(a["prior"][0] - 1, digest("o"))),
                        dict(terminal=(a["opening"][0], digest("t"))),
                        dict(terminal=(a["opening"][0] - 1, digest("t")))):
            self.refuse(days=({**a, **changes},))

    def test_d01_aliases_and_bounds_leave_only_actual_unknown(self):
        a, b, c = self.days
        opening, terminal = a["opening"][0], a["terminal"][0]
        for pin, actual in (((opening + 1, self.row["pin"][1]), SCHEDULE[0]),
                            ((terminal - 1, self.row["pin"][1]), SCHEDULE[0]),
                            ((opening, self.row["pin"][1]), None),
                            ((terminal, self.row["pin"][1]), None),
                            ((terminal + 9, self.row["pin"][1]), None),
                            ((opening - 1, self.row["pin"][1]), None),
                            ((opening + 4, c["terminal"][1]), None),
                            ((opening + 4, b["opening"][1]), None),
                            ((opening + 4, self.seal["base"][1]), None),
                            ((opening + 4, self.row["pin"][1].upper()), None),
                            ((float(opening + 4), self.row["pin"][1]), None),
                            ((True, self.row["pin"][1]), None)):
            self.row["pin"] = pin
            result = self.run_all()
            self.assertEqual((result[0]["actual"], result[0]["clocks"]), (actual, PAIRS), pin)
            self.assertEqual(result[1:], tuple(dict(scheduled=s, actual=s, clocks=PAIRS)
                                               for s in SCHEDULE[1:]))
        # The same receipt digest claimed by two days starts neither of them.
        self.row["pin"] = (opening + 4, b["d01"]["pin"][1])
        self.assertEqual([r["actual"] for r in self.run_all()], [None, None, SCHEDULE[2]])
        self.assertEqual([r["clocks"] for r in self.run_all()], [PAIRS] * 3)
        # An open session bounds d01 only from below.
        a.update(terminal=None, edges=(self.start,))
        self.row["pin"] = (opening + 10**9, digest("late final"))
        self.assertEqual(self.facts(days=(a,)), (SCHEDULE[0], None))

    # A damaged claimant still claims its digest

    def damaged_sequences(self, good):
        # Labels keep an opaque value out of any subtest description.
        return (("zero", 0), ("negative", -1), ("bool", True), ("past u64", 2**64),
                ("float", float(good)), ("text", str(good)), ("none", None),
                ("int subclass", Whole(good)), ("opaque", Hostile()))

    def expect_unknown_starts(self, days, unknown, label):
        expected = tuple(dict(scheduled=s, actual=None if i in unknown else s, clocks=PAIRS)
                         for i, s in enumerate(SCHEDULE))
        with self.subTest(label=label, unknown=sorted(unknown)):
            self.assertEqual(self.run_all(days=days), expected)

    def test_damaged_claimant_still_blocks_a_shared_d01_digest(self):
        # One receipt digest on two d01 pins dates neither day. An unusable
        # sequence on one claimant never settles the receipt for the other.
        for damaged, intact in ((0, 1), (1, 0), (0, 2), (2, 0), (1, 2), (2, 1)):
            sequence, shared = self.days[intact]["d01"]["pin"]
            for label, value in self.damaged_sequences(sequence):
                days = deepcopy(self.days)
                days[damaged]["d01"]["pin"] = (value, shared)
                self.expect_unknown_starts(days, {damaged, intact},
                                           f"{label}, day {damaged} damaged, day {intact} intact")
        # A legitimate odd offset on the intact claimant earns no exception.
        for damaged, intact in ((0, 1), (1, 0)):
            days = deepcopy(self.days)
            shared = days[intact]["d01"]["pin"][1]
            days[intact]["d01"]["pin"] = (days[intact]["opening"][0] + 1, shared)
            days[damaged]["d01"]["pin"] = (0, shared)
            self.expect_unknown_starts(days, {damaged, intact}, f"odd intact offset on day {intact}")
        # Two damaged claimants and one intact claimant of the same digest.
        days = deepcopy(self.days)
        shared = days[2]["d01"]["pin"][1]
        days[0]["d01"]["pin"], days[1]["d01"]["pin"] = (0, shared), (True, shared)
        self.expect_unknown_starts(days, {0, 1, 2}, "two damaged claimants")
        self.assertEqual(self.days, fx.invented_series()[1])

    def test_either_position_of_a_pair_claims_an_exact_digest(self):
        # Independent control. The same damage under its own digest costs only that day.
        for damaged in range(3):
            sequence = self.days[damaged]["d01"]["pin"][0]
            for label, value in self.damaged_sequences(sequence):
                days = deepcopy(self.days)
                days[damaged]["d01"]["pin"] = (value, digest("unshared receipt"))
                self.expect_unknown_starts(days, {damaged}, f"{label}, own digest, day {damaged}")
        # Bad arity is a shape failure. A reversed pair still claims its digest.
        for damaged, intact in ((0, 1), (1, 0), (2, 0)):
            sequence, shared = self.days[intact]["d01"]["pin"]
            for pin in ((sequence, shared, shared), (shared,), ()):
                days = deepcopy(self.days)
                days[damaged]["d01"]["pin"] = pin
                self.refuse(days=days)
            days = deepcopy(self.days)
            days[damaged]["d01"]["pin"] = (shared, sequence)
            self.expect_unknown_starts(days, {intact, damaged}, "reversed pair")
            for label, pin in (("uppercase", (sequence, shared.upper())),
                               ("short", (sequence, shared[:63])),
                               ("text subclass", (sequence, Text(shared)))):
                days = deepcopy(self.days)
                days[damaged]["d01"]["pin"] = pin
                self.expect_unknown_starts(days, {damaged}, f"{label}, day {damaged}")
        # Legitimate odd offsets with distinct digests keep every date.
        days = deepcopy(self.days)
        for day, offset in zip(days, (1, 3, 47), strict=True):
            day["d01"]["pin"] = (day["opening"][0] + offset, day["d01"]["pin"][1])
        self.expect_unknown_starts(days, set(), "odd offsets, distinct digests")

    # Largest representable inputs are accepted, not refused

    def test_longest_identity_and_sixteen_edges_are_accepted(self):
        for field in ("session", "attempt"):
            for length, accepted in ((256, True), (257, False)):
                with self.subTest(field=field, length=length):
                    seal = deepcopy(self.seal)
                    plan = seal["roster"][2]
                    if field == "session":
                        plan["session"] = "s" * length
                    else:
                        plan["attempts"] = plan["attempts"][:11] + ("a" * length,)
                    if accepted:
                        self.assertEqual(self.run_all(days=(), seal=seal), ())
                    else:
                        self.refuse(days=(), seal=seal)
        # Sixteen edges repeat a boundary: the clock pair is unknown, the day still projects.
        self.day["edges"] = (self.start, self.end) * 8
        self.assertEqual(self.facts(), (SCHEDULE[0], None))
        self.assertEqual(self.run_all()[1:], tuple(dict(scheduled=s, actual=s, clocks=PAIRS)
                                                    for s in SCHEDULE[1:]))
        self.day["edges"] += (self.start,)
        self.refuse()

    # Decimal stamps

    def test_equal_decimals_in_any_json_spelling_agree(self):
        spellings = (f"{EPOCH}", f"{EPOCH}.0", f"{EPOCH}.000000000000", f"{EPOCH // 1000}e3",
                     f"{EPOCH // 1000}E+3", f"{EPOCH // 1000}.000e03", f"{EPOCH}000e-3",
                     f"{EPOCH}000E-0003", "1.930752e9", "0.1930752e10", "0.001930752E+12")
        for receipt in spellings:
            for other in spellings:
                self.stamp(receipt, other, receipt, float(EPOCH))
                self.assertEqual(self.facts(), (SCHEDULE[0], PAIRS), (receipt, other))
        for near in (f"{EPOCH}.{'0' * 30}1", f"{EPOCH}000000001e-9", f"{EPOCH - 1}.{'9' * 30}"):
            self.assertEqual(float(near), float(EPOCH))
            for place in range(3):
                tokens = [spellings[0]] * 3
                tokens[place] = near
                self.stamp(*tokens, float(EPOCH))
                self.assertEqual(self.facts(), (None, PAIRS), (near, place))
        self.stamp("0", "0.0", "0e0", 0.0)
        self.assertEqual(self.facts()[0], "1969-12-31T16:00:00-08:00")
        self.stamp("0.000", "0e999", "0E-999", 1.0)
        self.assertEqual(self.facts()[0], "1969-12-31T16:00:00-08:00")
        self.stamp("1e-9999999", events=1.0)
        self.assertEqual(self.facts()[0], "1969-12-31T16:00:00-08:00")
        self.stamp("253402300799.999", events=253402300799.0)
        self.assertEqual(self.facts()[0], "9999-12-31T15:59:59-08:00")

    def test_strict_bounded_syntax_and_range(self):
        token = f"{EPOCH}.5"
        for bad in ("-0", "-0.0", "+" + token, "." + "5", "5.", "1e", "1e+", "1e1.0", "0x10", "1,5",
                    "00", "0" + token, token + "\n", "\n" + token, token + "\x00", token + "f",
                    "1930752000\uff10", "\u0661930752000", "1e\u0661", "Infinity", "inf", "nan",
                    "1" + "0" * 12, "1e13", "253402300800", "253402300799e1", "9" * 64,
                    "1" + "0" * 400, "1e" + "9" * 61, "9e999999999999", "0." + "0" * 63 + "1",
                    "1." + "0" * 63, token.encode(), bytearray(token.encode()), Text(token),
                    (token,), [token], float(token)):
            for field in ("receipt", "evidence", "embedded"):
                self.stamp(token)
                owner = self.row if field == "receipt" else self.proof
                key = "sampling_started_epoch_s" if field == "embedded" else "capture_wall_time_s"
                owner[key] = bad
                self.assertEqual(self.facts(), (None, PAIRS), (bad, field))
            if type(bad) is str:
                self.stamp(bad, events=float(EPOCH))
                self.assertEqual(self.facts(), (None, PAIRS), bad)
        longest = "1930752000." + "0" * 53
        self.assertEqual(len(longest), 64)
        self.stamp(longest)
        self.assertEqual(self.facts(), (SCHEDULE[0], PAIRS))
        self.stamp(longest + "0")  # agreeing in all three places is still out of bounds
        self.assertEqual(self.facts(), (None, PAIRS))
        for negative in ("-0", "-0.0", "-0e0", "-0.000"):  # a sign is never a writer stamp
            self.stamp(negative, events=0.0)
            self.assertEqual(self.facts(), (None, PAIRS), negative)

    def test_floor_is_exact_under_any_decimal_context(self):
        midnight = 1797753600
        cases = ((f"{midnight - 1}.{'9' * 40}", "2026-12-19T23:59:59-08:00"),
                 (f"{midnight - 1}{'9' * 40}e-40", "2026-12-19T23:59:59-08:00"),
                 (f"0.{midnight - 1}{'9' * 30}E10", "2026-12-19T23:59:59-08:00"),
                 (f"{midnight}.{'0' * 40}", "2026-12-20T00:00:00-08:00"),
                 (f"{midnight}.{'0' * 39}1", "2026-12-20T00:00:00-08:00"))
        with localcontext() as ctx:
            ctx.prec = 1
            ctx.Emin, ctx.Emax = -1, 1
            ctx.traps[Inexact] = ctx.traps[Rounded] = True
            for receipt, actual in cases:
                self.assertEqual(float(receipt), float(midnight))  # binary64 cannot tell them apart
                self.stamp(receipt, events=float(midnight) + 0.5)
                self.assertEqual(self.facts(), (actual, PAIRS), receipt)
        self.stamp(cases[0][0], cases[3][0], cases[0][0], float(midnight))
        self.assertEqual(self.facts(), (None, PAIRS))

    def test_transitions_and_both_folds_from_the_floored_second(self):
        spring = int(datetime.fromisoformat("2031-03-09T10:00:00+00:00").timestamp())
        fall = int(datetime.fromisoformat("2031-11-02T09:00:00+00:00").timestamp())
        for receipt, actual in ((f"{spring - 1}.999999", "2031-03-09T01:59:59-08:00"),
                                (f"{spring}.000001", "2031-03-09T03:00:00-07:00"),
                                (f"{fall - 3600}.5", "2031-11-02T01:00:00-07:00"),
                                (f"{fall - 1}.999999999", "2031-11-02T01:59:59-07:00"),
                                (f"{fall}", "2031-11-02T01:00:00-08:00"),
                                (f"{fall + 3599}.75", "2031-11-02T01:59:59-08:00"),
                                (f"{fall + 3600}", "2031-11-02T02:00:00-08:00")):
            self.stamp(receipt)
            self.assertEqual(self.facts(), (actual, PAIRS), receipt)

    def test_event_minimum_is_an_exact_finite_nonnegative_float(self):
        token = f"{EPOCH}.25"
        for events, ok in ((EPOCH + 1.25, True), (EPOCH - 0.75, True), (EPOCH + 1.5, False),
                           (EPOCH - 1.0, False), (Real(EPOCH), False), (EPOCH, False),
                           (token, False), (complex(EPOCH), False), ((float(EPOCH),), False)):
            self.stamp(token, events=events)
            self.assertEqual(self.facts(), (SCHEDULE[0] if ok else None, PAIRS), events)
        for events, ok in ((0.0, True), (1.5, True), (1.5000001, False), (-0.25, False),
                           (-1e-300, False), (float("-inf"), False)):
            self.stamp("0.5", events=events)
            self.assertEqual(self.facts()[0], "1969-12-31T16:00:00-08:00" if ok else None, events)

    # Whole-session clocks

    def test_clock_range_boot_form_and_phase(self):
        top = 2**64 - 1
        self.start.update(monotonic_ns=0, monotonic_raw_ns=0)
        self.end.update(monotonic_ns=top, monotonic_raw_ns=top)
        self.assertEqual(self.facts(), (SCHEDULE[0], ((0, 0), (top, top))))
        for key in ("monotonic_ns", "monotonic_raw_ns"):
            for value in (top + 1, 2**200, Whole(top), True, float(top), None, "0"):
                self.assertEqual(self.facts(days=({**self.day, "edges": (self.start, {**self.end, key: value})},)),
                                 (SCHEDULE[0], None))
        boot = self.day["boot"]
        for bad in (boot.upper(), "{" + boot + "}", boot.replace("-", ""), boot + "\n", " " + boot,
                    boot[:-1], boot[:-1] + "g", boot[:-1] + "\u0661", "urn:uuid:" + boot,
                    Text(boot), boot.encode(), 0, False, None, (boot,)):
            self.start["boot"] = self.end["boot"] = self.day["boot"] = bad
            self.assertEqual(self.facts(), (SCHEDULE[0], None), bad)
        self.start["boot"] = self.end["boot"] = self.day["boot"] = boot
        for phase in ("START", "begin", "", None, 0, Text("start"), b"start", ("start",)):
            self.assertEqual(self.facts(days=({**self.day, "edges": ({**self.start, "phase": phase}, self.end)},)),
                             (SCHEDULE[0], None))
        for edge, key in ((self.start, "boot"), (self.end, "boot")):
            self.assertEqual(self.facts(days=({**self.day, "edges": tuple(
                {**e, key: self.days[1]["boot"]} if e is edge else e for e in (self.start, self.end))},)),
                (SCHEDULE[0], None))

    def test_cross_session_conflicts_keep_dates_and_lose_both_clock_pairs(self):
        # Keep all original pairs through the comparison. One bad pair
        # cannot hide a second conflict by clearing an earlier result.
        for axis in ("monotonic_ns", "monotonic_raw_ns"):
            for gap in (-1, 0, 1):
                with self.subTest(axis=axis, gap=gap):
                    days = deepcopy(self.days)
                    first, second, third = days
                    second["boot"] = first["boot"]
                    for edge in second["edges"]:
                        edge["boot"] = first["boot"]
                        for name in ("monotonic_ns", "monotonic_raw_ns"):
                            edge[name] += PAIRS[1][0] + (gap if axis == name else 1)
                    result = self.run_all(days=days)
                    self.assertEqual([r["actual"] for r in result], list(SCHEDULE))
                    self.assertEqual([r["clocks"] is None for r in result], [gap <= 0, gap <= 0, False])
        for day in self.days:
            day["boot"] = self.day["boot"]
            for edge in day["edges"]:
                edge["boot"] = self.day["boot"]
        self.assertEqual([r["clocks"] for r in self.run_all()], [None] * 3)

    def test_reappearing_boot_checks_across_a_different_or_missed_day(self):
        a, b, c = self.days
        c["boot"] = a["boot"]
        for edge in c["edges"]:
            edge["boot"] = a["boot"]
        for middle in (b, None):
            if middle is None:
                c["prior"] = c["edges"][0]["pin"] = a["terminal"]
            rows = self.run_all(days=(a, middle, c))
            self.assertEqual([r["clocks"] for r in rows], [None, None if middle is None else PAIRS, None])

    def test_one_boot_may_span_sessions_and_swapped_pins_fail(self):
        boot = self.day["boot"]
        step = PAIRS[1][0] + 1
        for i, day in enumerate(self.days):
            day["boot"] = boot
            for edge in day["edges"]:
                edge["boot"] = boot
                edge["monotonic_ns"] += i * step
                edge["monotonic_raw_ns"] += i * step
        self.assertEqual([r["clocks"] for r in self.run_all()],
                         [tuple((m + i * step, r + i * step) for m, r in PAIRS) for i in range(3)])
        swapped = ({**self.start, "pin": self.end["pin"]}, {**self.end, "pin": self.start["pin"]})
        self.assertEqual(self.facts(days=({**self.day, "edges": swapped},)), (SCHEDULE[0], None))
        for pin in (self.day["opening"], self.row["pin"], (self.day["terminal"][0] - 1, self.day["terminal"][1])):
            self.assertEqual(self.facts(days=({**self.day, "edges": (self.start, {**self.end, "pin": pin})},)),
                             (SCHEDULE[0], None))
        self.assertEqual(self.facts(days=({**self.day, "edges": (self.start, self.end) * 2},)),
                         (SCHEDULE[0], None))

    # Independence, freshness and purity

    def test_each_fact_and_day_is_independent(self):
        expected = [[s, PAIRS] for s in SCHEDULE]
        self.days[0]["d01"]["proof"] = None
        self.days[1]["boot"] = None
        self.days[2]["d01"] = None
        self.days[2]["edges"] = ()
        expected[0][0] = expected[1][1] = None
        expected[2] = [None, None]
        result = self.run_all()
        self.assertEqual([[r["actual"], r["clocks"]] for r in result], expected)
        self.assertEqual([r["scheduled"] for r in result], list(SCHEDULE))
        self.assertEqual([list(r) for r in result], [["scheduled", "actual", "clocks"]] * 3)

    def test_results_are_fresh_exact_and_repeatable(self):
        before = deepcopy((self.seal, self.days))
        first = self.run_all()
        self.assertIs(type(first), tuple)
        for row in first:
            self.assertIs(type(row), dict)
            self.assertIs(type(row["scheduled"]), str)
            self.assertIs(type(row["actual"]), str)
            self.assertIs(type(row["clocks"]), tuple)
            for pair in row["clocks"]:
                self.assertIs(type(pair), tuple)
                self.assertEqual([type(n) for n in pair], [int, int])
        first[0]["clocks"] = first[0]["actual"] = "changed"
        first[1].clear()
        self.assertEqual(self.run_all(), tuple(dict(scheduled=s, actual=s, clocks=PAIRS) for s in SCHEDULE))
        self.assertEqual((self.seal, self.days), before)
        for n in range(4):
            self.assertEqual(self.run_all(days=self.days[:n]), self.run_all()[:n])

    def test_module_is_import_only_and_pure(self):
        tree = ast.parse(Path(followup_timing.__file__).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module)
        self.assertEqual(imported, {"datetime", "re", "zoneinfo"})
        used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        used |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(used & {"open", "print", "exec", "eval", "__import__", "input",
                                 "now", "utcnow", "today", "fromtimestamp", "time", "localtime",
                                 "getattr", "repr", "format", "Decimal", "isinstance"})
        self.assertEqual([n for n in vars(followup_timing) if not n.startswith("_")
                          and n not in {"date", "datetime", "timedelta", "timezone", "re", "ZoneInfo"}],
                         ["BUILD", "ZONE", "BASE_SEQUENCE", "SOURCES", "project_timing"])


if __name__ == "__main__":
    unittest.main()
