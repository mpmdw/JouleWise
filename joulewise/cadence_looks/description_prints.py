"""The lm-inst-01 prints: one leg's interval admission and its hold, turn, gain and edge values.

Nothing here knows a ledger, a manifest or a custody root. ``Signals`` is one leg's time base and the only way
to a recorded value: every print asks ``interval_values`` for its own interval, and that call judges the stream
(RL-191 section 1.1 ranks 1 to 3), then the interval's counts and gaps (ranks 4 and 5), from stamps alone,
before any ``power_w`` or ``watts`` field of that interval is retrieved (RL-181 section 2.3, RL-189 section 4).
Arithmetic is in exact rationals of the recorded literals and becomes a float once, at print (RL-192).
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
import io
from itertools import accumulate
import json
import math
import re
from statistics import mean, variance

CHANNELS = ("gpu_rail", "rail_sum", "dc_in")
RAILS = ("cpu_power", "gpu_power", "ane_power")
RAIL_CHANNELS = {"cpu_rail": "cpu_power", "gpu_rail": "gpu_power", "ane_rail": "ane_power"}
WIDTHS = (10, 40, 128)
NS_PER_SECOND = 1_000_000_000
HOLD_NS = 600 * NS_PER_SECOND
MIN_SAMPLE_COVERAGE_PERCENT = 99            # RL-166 Q7, applied to each description print by RL-181
SIDECAR_GAP_NS = 2 * NS_PER_SECOND          # U1 for the sidecar and for DC-in
RECOVERY_WINDOW_S = 10                      # RL-188 section 4.2: contiguous 10 s windows from the common anchor
INTERVAL_LEDGER_MISMATCH = "interval_ledger_mismatch"
PRE_TURN_CHANNELS = ("rail", "dc", "sidecar")
RAIL_CSV_COLUMNS = ("interval_start_s", "interval_end_s", "timestamp_s", "source", "rail", "power_w")
# RL-194b puts the ledger mismatch above RL-191 section 1.1's eight ranks; the value class follows the refusals.
REASON_RANK = (INTERVAL_LEDGER_MISMATCH, "rail_manifest", "meter_absent", "meter_contaminated", "coverage",
               "meter_gap", "nonpositive_level", "nonpositive_denominator", "crossed_before_span",
               "crossing_unobserved", "over 1 s", "stream_end")
# RL-202 section 3: the null reasons hold.json can carry are a closed list, made from this source and equal to
# the list lm-ctl-01 pins (lm-ctl-01.hold-reasons.v1.json). The whole-member form is the ledger mismatch alone.
HOLD_LEAF_REASONS = frozenset(("coverage", "fewer_than_two", "meter_absent", "meter_contaminated", "meter_gap",
                               "rail_manifest"))


class Refusal(ValueError):
    """An absent, inconsistent or unauthorized description binding."""


class IntervalLedgerMismatch(Refusal):
    """The recording holds an interval or a stamp that its ledger omits (RL-194b case i)."""


def require(condition, message):
    if not condition:
        raise Refusal(message)


def number(value):
    return isinstance(value, Fraction) or (type(value) in (int, float) and math.isfinite(value))


def missing(reason, bound=None):
    null = {"value": None, "reason": reason}
    if bound is not None:
        null["bound_s"] = bound
    return null


def ranked(*operands):
    """The refused operand that RL-191 section 1.1 prints, or None when none is refused."""
    refused = [item for item in operands if isinstance(item, dict)]
    known = [item for item in refused if item["reason"] in REASON_RANK]
    return min(known, key=lambda item: REASON_RANK.index(item["reason"])) if known else None


def _unique(pairs):
    out = {}
    for name, value in pairs:
        require(name not in out, "duplicate JSON field")
        out[name] = value
    return out


def _no_constant(_text):
    raise Refusal("nonfinite JSON token")


def decode(payload, **kwargs):
    return json.loads(payload.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_no_constant, **kwargs)


# ------------------------------------------------------------------------------------------- exact time and value
def time_ns(seconds):
    """A recorded time on the nanosecond clock: an int where the literal allows, else the exact rational."""
    if type(seconds) is int:
        return seconds * NS_PER_SECOND
    if not isinstance(seconds, Fraction):
        require(isinstance(seconds, Decimal) or number(seconds), "invalid timestamp")
        seconds = seconds if isinstance(seconds, Decimal) else Decimal(str(seconds))
        require(seconds.is_finite(), "invalid timestamp")
        seconds = Fraction(seconds)
    ticks = seconds * NS_PER_SECOND
    return ticks.numerator if ticks.denominator == 1 else ticks


def seconds_of(ns):
    """The seconds form handed to ``interval_values``: an int for whole seconds, else exact."""
    if isinstance(ns, Fraction):
        return ns / NS_PER_SECOND
    whole, rest = divmod(ns, NS_PER_SECOND)
    return Decimal(ns).scaleb(-9) if rest else whole


def exact(text):
    """RL-192 section 1 item 1: the exact rational of a recorded literal."""
    value = Decimal(text)
    require(value.is_finite(), "invalid numeric stream value")
    return Fraction(value)


def _series(values):
    require(type(values) is list, "invalid sample stamps")
    stamps = [time_ns(value) for value in values]
    require(all(a < b for a, b in zip(stamps, stamps[1:])), "invalid ordered sample stamps")
    return stamps


@dataclass(frozen=True)
class Root:
    """The square root of an exact rational; it becomes a float once, correctly rounded, at print."""
    squared: Fraction

    def __float__(self):
        n, d = self.squared.numerator, self.squared.denominator
        if n == 0:
            return 0.0
        # Scale so the integer root carries well over 53 bits, then round to odd: the sticky bit makes the
        # final correctly rounded division exact (the method of CPython's statistics._float_sqrt_of_frac).
        shift = max(0, 2 * 64 - (n.bit_length() - d.bit_length())) // 2 + 1
        scaled = n << (2 * shift)
        root = math.isqrt(scaled // d)
        root |= root * root * d != scaled
        return root / (1 << shift)


def deviation(samples):
    return Root(Fraction(variance(samples))) if len(samples) >= 2 else missing("fewer_than_two")


def printed(value):
    if isinstance(value, (Fraction, Root)):
        return float(value)
    if isinstance(value, dict):
        return {key: printed(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [printed(item) for item in value]
    return value


# -------------------------------------------------------------------------------------------- the support ledger
_JSON_TOKEN = re.compile(rb'"(?:[^"\\]|\\.)*"|[{}\[\],:]')


@dataclass(frozen=True)
class SensorSpan:
    start: int
    end: int
    names: tuple


def _support_metadata(stream):
    """The support ledger with its ``sensors`` member left undecoded: (metadata, the member's byte span).

    The sensor readings are values of the hold's sidecar interval, so they are decoded only after that interval
    is admitted. Their names (not their numbers) are indexed here for the refused form of the print.
    """
    payload = stream.read()
    depth, key, expect_key = [], None, False
    begin = span = None
    names = set()
    previous = None
    for match in _JSON_TOKEN.finditer(payload):
        symbol = payload[match.start():match.start() + 1]
        if len(depth) == 1 and depth[0] == b"{":
            if symbol == b'"' and expect_key:
                key, expect_key = decode(match.group()), False
            elif symbol == b":" and key == "sensors" and begin is None:
                begin = match.end()
            elif symbol in b",}":
                if begin is not None:
                    require(span is None, "duplicate JSON field")
                    span, begin = SensorSpan(begin, match.start(), ()), None
                key, expect_key = None, True
        elif begin is not None and depth == [b"{", b"[", b"{"] and symbol == b'"' and previous in (b"{", b","):
            name = decode(match.group())
            if name != "fan_keys":
                names.add(name)
        if symbol in b"{[":
            depth.append(symbol)
            expect_key = len(depth) == 1 and symbol == b"{"
        elif symbol in b"}]":
            require(depth and depth.pop() == (b"{" if symbol == b"}" else b"["), "unbalanced support JSON")
        previous = symbol
    require(not depth, "unbalanced support JSON")
    if span is not None:
        span = SensorSpan(span.start, span.end, tuple(sorted(names)))
        payload = payload[:span.start] + b"null" + payload[span.end:]
    metadata = decode(payload, parse_float=Decimal)
    require(type(metadata) is dict, "support metadata is not a JSON object")
    return metadata, span


class RailSupport:
    """One rail channel's recorded intervals, in order."""

    def __init__(self, bounds):
        self.bounds = bounds
        self.starts = [left for left, _ in bounds]
        # The furthest end among the rows up to each one. An earlier, longer row may enclose later ones, so
        # the last row that starts before a time is not the last row that covers it.
        self.reach = list(accumulate((right for _, right in bounds), max))

    def __iter__(self):
        # (starts, bounds) in seconds: the interval evidence an admission observer may compare with its own.
        return iter(([seconds_of(left) for left in self.starts],
                     [(seconds_of(left), seconds_of(right)) for left, right in self.bounds]))

    def gaps(self, start, stop):
        """Uncovered runs of [start, stop)."""
        edge = start
        for left, right in self.bounds[bisect_right(self.reach, start):]:     # every row before ends by ``start``
            if right <= start:
                continue
            if left >= stop:
                break
            if edge < left:
                yield edge, left
            edge = max(edge, min(right, stop))
        if edge < stop:
            yield edge, stop


def _count(times, a, b):
    return bisect_left(times, b) - bisect_left(times, a)


# ------------------------------------------------------------------------------------------------- one leg's time base
class Signals:
    """A leg's ledger, its recorded stamps, and the single gateway to its values."""

    def __init__(self, support, paths, mark_read, pinned, *, sensor_source=None, has_input_pins=False):
        self.meta = support
        self.paths = paths
        self.mark_read = mark_read
        self.pinned = pinned
        self.has_input_pins = has_input_pins
        # ``sensor_source`` is the fixture's (stream, byte span) of an undecoded ``sensors`` member, or an object
        # with ``names`` and ``readings()`` (the native intake's): either way nothing is decoded before admission.
        self._sensor_source = sensor_source
        if sensor_source is None:
            self.sensor_names = tuple(sorted({name for record in support.get("sensors") or ()
                                              if isinstance(record, dict) for name in record if name != "fan_keys"}))
        else:
            self.sensor_names = (sensor_source[1] if isinstance(sensor_source, tuple) else sensor_source).names
        self.sum_admitted = support["rail_manifest"] == list(RAILS)       # RL-185 section 4, in order
        periods = support["sample_period_s"]
        self.periods_ns = {name: time_ns(periods[name]) for name in ("rail_edge", "dc_edge")}
        if "pre_turn" in periods:
            # RL-234 section 2: no native number is "the hold period". Each channel is counted against its own
            # period before the turn: the rails', DC-in's and the sidecar's.
            require("hold" not in periods and periods["pre_turn"].keys() == set(PRE_TURN_CHANNELS),
                    "invalid pre-turn sample periods")
            self.pre_turn_ns = {channel: time_ns(periods["pre_turn"][channel]) for channel in PRE_TURN_CHANNELS}
        else:
            # A scalar ``hold`` keeps its meaning: one period for all three before the turn.
            self.periods_ns["hold"] = time_ns(periods["hold"])
            self.pre_turn_ns = dict.fromkeys(PRE_TURN_CHANNELS, self.periods_ns["hold"])
        require(all(period > 0 for period in (*self.periods_ns.values(), *self.pre_turn_ns.values())),
                "invalid sample period")
        self.stamps_ns = {name: time_ns(support[name]) for name in (
            "turn_start_s", "first_token_s", "last_token_s", "warmup_stage_raw_s", "completion_log_raw_s",
            "sampling_started_raw_s") if support.get(name) is not None}
        self.turn_ns = self.stamps_ns["turn_start_s"]
        clock = support.get("clock")
        self.clock_shift_ns = None if clock is None else time_ns(clock["trace_anchor_s"]) - time_ns(clock["raw_anchor_s"])
        self.sidecar_ns = _series(support["sidecar_times"])
        self.meter_ns = _series(support["meter_times"])        # the ledger's stamps until the recording is indexed
        self.meter_clean = self._meter_is_clean(len(self.meter_ns))
        bounds = [tuple(time_ns(edge) for edge in row) for row in support["rail_intervals"]]
        require(all(len(row) == 2 and row[0] < row[1] for row in bounds)
                and all(a < b for a, b in zip(bounds, bounds[1:])), "invalid support interval ledger")
        declared_gaps = {}
        for rail, gaps in support.get("rail_missing", {}).items():
            declared_gaps[rail] = [tuple(time_ns(edge) for edge in gap) for gap in gaps]
            require(rail in RAILS and all(len(gap) == 2 and gap[0] < gap[1] for gap in declared_gaps[rail]),
                    "invalid missing-rail support")
        self._ledger_rails = {rail: {(a, b) for a, b in bounds
                                     if not any(a < stop and b > start for start, stop in declared_gaps.get(rail, ()))}
                              for rail in RAILS}
        self._started = False
        self._rail_rows = None          # ((left, right), rail) -> (row number, stamp, identity)
        self._rail_support = None       # channel -> RailSupport of the recorded intervals
        self._rail_end = None
        self._meter_tokens = None       # the recorded epoch_s literals once the DC file has been indexed
        self._rail_values = {}
        self._meter_values = {}

    # ---------------------------------------------------------------------------------------- stream-level facts
    def _meter_marked_clean(self):
        return self.meta["meter_present"] is True and self.meta["meter_clean"] is True

    def _meter_is_clean(self, *admissible_counts):
        counts = self.meta["meter_counts"]
        whole = lambda value: type(value) is int and value >= 0                              # noqa: E731
        return (self._meter_marked_clean() and whole(counts["decoded"]) and counts["decoded"] in admissible_counts
                and whole(counts["bad"]) and whole(counts["usb_errors"]))

    def _stream_refusal(self, channel):
        if channel == "rail_sum" and not self.sum_admitted:
            return "rail_manifest"
        if channel == "dc_in" and not self.meter_clean:
            return "meter_absent" if self.meta["meter_present"] is False else "meter_contaminated"
        return None

    # ------------------------------------------------------------------------------------- structure, never values
    def _open(self, name):
        if not self._started:
            self._started = True
            self.mark_read()
        return self.paths[name].open(encoding="utf-8", newline="")

    def _rail_reader(self, stream):
        # Columns are taken by name, as the pinned step-3 loader takes them: the bundle writer's order is not
        # the order of this module's tuple.
        reader = csv.DictReader(stream)
        require(sorted(reader.fieldnames or ()) == sorted(RAIL_CSV_COLUMNS), "wrong rail file columns")
        return reader

    def _index_rails(self):
        """Every recorded powermetrics interval against the ledger, by identity and stamp only."""
        if self._rail_rows is not None:
            return
        rows, end = {}, None
        recorded = {rail: [] for rail in RAILS}
        with self._open("power_trace.csv") as stream:
            for row_number, row in enumerate(self._rail_reader(stream)):
                if row["source"] != "powermetrics":
                    continue
                identity = tuple(row[field] for field in RAIL_CSV_COLUMNS[:-1])
                left, right, stamp = (time_ns(Decimal(text)) for text in identity[:3])
                rail = row["rail"]
                if rail not in RAILS:
                    if left < right:        # an ancillary rail still shows the capture's end, and judges nothing
                        end = right if end is None else max(end, right)
                    continue
                require(left < right and left <= stamp <= right, "invalid rail interval")
                end = right if end is None else max(end, right)
                require(((left, right), rail) not in rows, "repeated rail in the same interval")
                if (left, right) not in self._ledger_rails[rail]:
                    raise IntervalLedgerMismatch("recorded rail interval is absent from its ledger")
                rows[(left, right), rail] = (row_number, stamp, identity)
                recorded[rail].append((left, right))
        support = {}
        for channel, rail in RAIL_CHANNELS.items():
            # Recorded bounds are compared as written (RL-192). The writer derives each start from its end in
            # binary64, so neighbours may overlap by float dust; they are integrated row by row, as the pinned
            # step-3 Trace integrates them, and are not a refusal.
            support[channel] = RailSupport(sorted(recorded[rail]))
        # A rail-sum sample needs every listed rail on the same start and end (RL-185 section 4).
        support["rail_sum"] = RailSupport(sorted(set.intersection(*(set(recorded[rail]) for rail in RAILS))))
        self._rail_rows, self._rail_support, self._rail_end = rows, support, end

    def _index_meter(self):
        """The recorded DC-in stamps against the ledger. The ledger is an upper bound: a slot with no recording
        is missing coverage (RL-194b case ii), and a recorded stamp the ledger omits is the mismatch (case i)."""
        if self._meter_tokens is not None:
            return
        with self._open("dc_points.csv") as stream:
            reader = csv.DictReader(stream)
            require(sorted(reader.fieldnames or ()) == ["epoch_s", "watts"], "wrong decoded point columns")
            tokens = [row["epoch_s"] for row in reader]
        stamps = [time_ns(Decimal(text)) for text in tokens]
        if not set(stamps) <= set(self.meter_ns):
            raise IntervalLedgerMismatch("recorded DC-in stamp is absent from its ledger")
        require(all(a < b for a, b in zip(stamps, stamps[1:])), "invalid recorded DC stamp order")
        # The decoder's count may be the ledger's or the recording's; neither supplies an observation.
        self.meter_clean = self._meter_is_clean(len(self.meter_ns), len(stamps))
        self.meter_ns, self._meter_tokens = stamps, tokens

    def reconcile(self):
        """Confined leg intake: recorded identities against the ledger before any value of the leg (RL-194b).

        Under RL-194 pins the DC-in file is a pinned input and its stamps are reconciled whatever the presence
        and cleanliness flags say, so a flag cannot hide an omission. Without pins only a stream marked present
        and clean is opened; an absent or contaminated stream's file stays closed (RL-191 section 1.2).
        """
        self._index_rails()
        if self.has_input_pins or self._meter_marked_clean():
            self._index_meter()

    def recovery_start(self):
        """RL-188 section 4.2: the latest first observed time among the look's channels, from stamps alone."""
        self._index_rails()
        first = [self._rail_support[channel].starts[0] for channel in CHANNELS[:2]
                 if self._rail_support[channel].starts]
        if self.meter_ns and (self._meter_tokens is not None or self.meta["meter_present"] is True):
            first.append(self.meter_ns[0])
        return max(first, default=None)

    def stream_end(self, channel):
        if channel == "dc_in":
            return self.meter_ns[-1] if self.meter_ns else None
        self._index_rails()
        return self._rail_end

    # ------------------------------------------------------------------------------------------ interval admission
    def _minimum(self, a, b, slow, fast):
        """99 % of the samples the interval's nominal periods expect, summed across the cadence change:
        ``slow`` is the channel's period before the turn and ``fast`` its period from the turn on."""
        split = min(b, max(a, self.turn_ns))
        return -(-MIN_SAMPLE_COVERAGE_PERCENT * ((split - a) * fast + (b - split) * slow) // (100 * slow * fast))

    def _coverage_passes(self, channel, a, b, rail_support):
        before = self.pre_turn_ns
        if channel == "dc_in":
            if _count(self.meter_ns, a, b) < self._minimum(a, b, before["dc"], self.periods_ns["dc_edge"]):
                return False
        elif rail_support:
            minimum = self._minimum(a, b, before["rail"], self.periods_ns["rail_edge"])
            if any(_count(rail.starts, a, b) < minimum for rail in rail_support):
                return False
        return _count(self.sidecar_ns, a, b) >= self._minimum(a, b, before["sidecar"], before["sidecar"])

    def _meter_brackets(self, a, b):
        left, right = bisect_right(self.meter_ns, a) - 1, bisect_left(self.meter_ns, b)
        return (left, right) if left >= 0 and right < len(self.meter_ns) else None

    def _interval_refusal(self, channel, a, b, rail_support):
        """Counts, then gaps, on the print's own interval (seconds): a reason, or None when it is admitted."""
        a, b = time_ns(a), time_ns(b)
        if not self._coverage_passes(channel, a, b, rail_support):
            return "coverage"
        lo, hi = max(0, bisect_right(self.sidecar_ns, a) - 1), bisect_left(self.sidecar_ns, b)
        side = self.sidecar_ns[lo:hi + 1]
        if (not side or side[0] - a > SIDECAR_GAP_NS or b - side[-1] > SIDECAR_GAP_NS
                or any(y - x > SIDECAR_GAP_NS for x, y in zip(side, side[1:]))):
            return "meter_gap"
        if channel == "dc_in":
            brackets = self._meter_brackets(a, b)
            if brackets is None or any(self.meter_ns[i + 1] - self.meter_ns[i] > SIDECAR_GAP_NS
                                       for i in range(*brackets)):
                return "meter_gap"
        # RL-191 section 1.7: an uncovered rail run is cut at the cadence change, each part against its own limit.
        slow = max(NS_PER_SECOND, 5 * self.pre_turn_ns["rail"])
        fast = max(NS_PER_SECOND, 5 * self.periods_ns["rail_edge"])
        for rail in rail_support:
            for left, right in rail.gaps(a, b):
                split = min(right, max(left, self.turn_ns))
                if split - left > slow or right - split > fast:
                    return "meter_gap"
        return None

    def _interval_quality(self, channel, a, b):
        start, stop = time_ns(a), time_ns(b)
        require(start < stop, "invalid print interval")
        require(channel in (*RAIL_CHANNELS, "rail_sum", "dc_in", "sidecar"), "unknown channel")
        if channel == "dc_in" and self._meter_tokens is None and self._meter_marked_clean():
            # The ledger bounds the recording from above: an interval its stamps cannot cover is refused
            # without opening the file. Otherwise the recording is indexed before anything is classified.
            if self.meter_clean and not self._coverage_passes(channel, start, stop, ()):
                return "coverage"
            self._index_meter()
        if reason := self._stream_refusal(channel):
            return reason
        names = (*RAIL_CHANNELS, "rail_sum") if channel == "rail_sum" else (channel,) if channel in RAIL_CHANNELS else ()
        if names:
            self._index_rails()
        return self._interval_refusal(channel, a, b, [self._rail_support[name] for name in names])

    def _interval_null(self, channel, a, b):
        reason = self._interval_quality(channel, a, b)
        return None if reason is None else missing(reason)

    # ------------------------------------------------------------------------------------- values, after admission
    def interval_values(self, channel, interval):
        """Admit ``interval`` (seconds) for ``channel``, then return its rows on the nanosecond clock: rail rows
        (left, right, watts, stamp), DC-in segments (left, right, watts at left, watts at right), or the sidecar's
        sensor readings. A refused interval returns its null and no value of it is retrieved."""
        a, b = interval
        if refused := self._interval_null(channel, a, b):
            return refused
        if channel == "sidecar":
            if self._sensor_source is None:
                return self.meta.get("sensors") or []
            if not isinstance(self._sensor_source, tuple):
                return self._sensor_source.readings()
            stream, span = self._sensor_source
            stream.seek(span.start)
            return decode(stream.read(span.end - span.start), parse_float=exact, parse_int=exact)
        start, stop = time_ns(a), time_ns(b)
        return self._meter_rows(start, stop) if channel == "dc_in" else self._rail_values_in(channel, start, stop)

    def _rail_values_in(self, channel, a, b):
        chosen = [bounds for bounds in self._rail_support[channel].bounds if bounds[1] > a and bounds[0] < b]
        # RL-233 section 5: the rail sum integrates as the GPU rail does, each triple by its positive overlap
        # with the print's interval, with no tolerance and no refusal. It is the same file and the same row
        # parse (RL-185 section 4), and the GPU rail's rule is the pinned step-3 Trace's.
        rails = RAILS if channel == "rail_sum" else (RAIL_CHANNELS[channel],)
        wanted = {self._rail_rows[bounds, rail][0]: (bounds, rail)
                  for bounds in chosen for rail in rails if (bounds, rail) not in self._rail_values}
        gpu = {}
        if wanted:
            with self._open("power_trace.csv") as stream:
                for row_number, row in enumerate(self._rail_reader(stream)):
                    key = wanted.pop(row_number, None)
                    if key is None:
                        continue
                    require(self._rail_rows[key][2] == tuple(row[field] for field in RAIL_CSV_COLUMNS[:-1]),
                            "rail identity changed after admission")
                    text = str(row["power_w"])
                    if key[1] == "gpu_power":
                        gpu[key] = text
                    else:
                        self._rail_values[key] = exact(text)
                    if not wanted:
                        break
            require(not wanted, "rail row disappeared after admission")
        if gpu:
            self._check_pinned_gpu(gpu)
            self._rail_values.update((key, exact(text)) for key, text in gpu.items())
        stamp_rail = "gpu_power" if channel == "rail_sum" else rails[0]
        return [(left, right, sum(self._rail_values[(left, right), rail] for rail in rails),
                 self._rail_rows[(left, right), stamp_rail][1]) for left, right in chosen]

    def _check_pinned_gpu(self, literals):
        """RL-192 section 1 item 1's guard: float(text) is the pinned step-3 loader's value on every admitted
        GPU row, or the look refuses. The loader reads the same literals through its own row parse."""
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(RAIL_CSV_COLUMNS)
        expected = []
        for key, text in literals.items():
            left, right, stamp, source, rail = self._rail_rows[key][2]
            writer.writerow((left, right, stamp, source, rail, text))
            expected.append(tuple(map(float, (left, right, text, stamp))))
        buffer.seek(0)
        self.pinned.open = lambda *_args, **_kwargs: buffer
        try:
            projected = self.pinned.load_gpu_trace(".")
        finally:
            del self.pinned.open
        require(projected == sorted(expected), "pinned GPU reader disagrees with source literals")

    def _meter_rows(self, a, b):
        lo, hi = self._meter_brackets(a, b)
        wanted = {i for i in range(lo, hi + 1) if i not in self._meter_values}
        if wanted:
            with self._open("dc_points.csv") as stream:
                for i, row in enumerate(csv.DictReader(stream)):
                    if i in wanted:
                        require(self._meter_tokens[i] == row["epoch_s"], "decoder stamp changed after admission")
                        self._meter_values[i] = exact(str(row["watts"]))
                        wanted.discard(i)
                        if not wanted:
                            break
            require(not wanted, "decoder point disappeared after admission")
        return [(self.meter_ns[i], self.meter_ns[i + 1], self._meter_values[i], self._meter_values[i + 1])
                for i in range(lo, hi)]

    def _energy(self, channel, a, b, baseline):
        """Joules above ``baseline`` on [a, b] (seconds): rails constant on their intervals, DC-in the trapezoid
        between consecutive samples cut at the ends (RL-181 section 2.4)."""
        rows = self.interval_values(channel, (a, b))
        if isinstance(rows, dict):
            return rows
        start, stop = time_ns(a), time_ns(b)
        if channel != "dc_in":
            return sum(((watts - baseline) * (min(right, stop) - max(left, start))
                        for left, right, watts, _ in rows), Fraction()) / NS_PER_SECOND
        doubled = Fraction()
        for left, right, low, high in rows:
            lo, hi = max(left, start), min(right, stop)
            slope = (high - low) / (right - left)
            doubled += (2 * (low - baseline) + slope * (lo + hi - 2 * left)) * (hi - lo)
        return doubled / (2 * NS_PER_SECOND)

    def energy(self, channel, a, b, *, baseline=0):
        return printed(self._energy(channel, a, b, Fraction(baseline)))

    def average(self, channel, a, b, *, exact=False):
        energy = self._energy(channel, a, b, 0)
        value = energy * NS_PER_SECOND / (time_ns(b) - time_ns(a)) if number(energy) else energy
        return value if exact else printed(value)

    def cross(self, channel, a, b, threshold, *, falls=False):
        crossing = self._cross_ns(channel, time_ns(a), time_ns(b), threshold, falls=falls)
        return crossing if isinstance(crossing, dict) else printed(Fraction(crossing, NS_PER_SECOND))

    def _cross_ns(self, channel, a, b, threshold, *, falls=False):
        """RL-188 section 4.1 as amended by RL-191 section 1.6: the time of the first crossing in the span."""
        rows = self.interval_values(channel, (seconds_of(a), seconds_of(b)))
        if isinstance(rows, dict):
            return rows
        threshold = threshold if isinstance(threshold, Fraction) else exact(str(threshold))
        across = (lambda watts: watts <= threshold) if falls else (lambda watts: watts >= threshold)
        if channel != "dc_in":
            # A rail crosses at the start of the first interval of [a, b) whose mean is across.
            for index, (left, _, watts, _) in enumerate(rows):
                if across(watts):
                    return missing("crossed_before_span") if index == 0 else left
            return missing("crossing_unobserved")
        # DC-in is linear between samples; the span is closed, and sample k - 1 must lie in it too.
        points = [(rows[0][0], rows[0][2]), *((right, high) for _, right, _, high in rows)] if rows else []
        inside = [(t, watts) for t, watts in points if a <= t <= b]
        for index, (t, watts) in enumerate(inside):
            if across(watts):
                if index == 0:
                    return missing("crossed_before_span")
                before, low = inside[index - 1]
                return before + (threshold - low) / (watts - low) * (t - before)
        return missing("crossing_unobserved")


# ------------------------------------------------------------------------------------------------------- the prints
def _hold(signal, start):
    result = {}
    for channel in CHANNELS:
        row = {"mean_w": signal.average(channel, seconds_of(start), seconds_of(start + HOLD_NS), exact=True),
               "kept": [], "dropped": []}
        for width in WIDTHS:
            windows, reasons = [], []
            for index in range(600 // width):               # an incomplete last window is dropped, not counted
                a = start + index * width * NS_PER_SECOND
                value = signal.average(channel, seconds_of(a), seconds_of(a + width * NS_PER_SECOND), exact=True)
                if number(value):
                    windows.append((Fraction((2 * index + 1) * width, 2), value))
                else:
                    reasons.append(value["reason"])
            if reasons:
                row.setdefault("drop_reasons", {})[str(width)] = reasons
            row[f"sd{width}_w"] = deviation([value for _, value in windows])
            row["kept"].append(len(windows))
            row["dropped"].append(600 // width - len(windows))
            if width == 10:
                row["drift_w_per_600s"] = _drift(windows)
        result[channel] = row
    return result


def _closed_hold(hold):
    """The writer fails closed on a hold reason outside the list (RL-202 section 3)."""
    for channel in CHANNELS:
        row = hold[channel]
        used = {value["reason"] for value in row.values() if isinstance(value, dict) and "reason" in value}
        used.update(reason for reasons in row.get("drop_reasons", {}).values() for reason in reasons)
        require(used <= HOLD_LEAF_REASONS, "hold reason outside the closed list")
    return hold


def _drift(windows):
    """Least-squares slope of the 10 s window means on their midpoints, in W per 600 s."""
    if len(windows) < 2:
        return missing("fewer_than_two")
    x_mid, y_mid = mean(x for x, _ in windows), mean(y for _, y in windows)
    return 600 * sum((x - x_mid) * (y - y_mid) for x, y in windows) / sum((x - x_mid) ** 2 for x, _ in windows)


def _above_hold(signal, channel, hold, start, stop, *, average):
    """Energy (or mean power) above the leg's own hold mean; the print's own interval refuses first."""
    if not number(hold):
        return signal._interval_null(channel, seconds_of(start), seconds_of(stop)) or hold
    energy = signal._energy(channel, seconds_of(start), seconds_of(stop), hold)
    return energy * NS_PER_SECOND / (stop - start) if average and number(energy) else energy


def _ratios(levels):
    """DC-in over each rail channel on equal limits; a refused or nonpositive operand nulls the value and both
    operands print (RL-181 section 2.4, RL-191 section 1.3)."""
    numerator = levels["dc_in"]
    out = {}
    for channel in CHANNELS[:2]:
        denominator = levels[channel]
        ratio = {"numerator": numerator, "denominator": denominator}
        if number(numerator) and number(denominator) and denominator > 0:
            ratio["value"] = numerator / denominator
        else:
            # `nonpositive_denominator` says both sides were read, so it prints only under an admitted numerator.
            other = missing("nonpositive_denominator") if number(denominator) and denominator <= 0 else denominator
            ratio.update(missing((ranked(numerator, other) or missing("missing_operand"))["reason"]))
        out[channel] = ratio
    return out


def _sensors(keys, readings, names):
    if isinstance(readings, dict):
        return readings, dict.fromkeys(names, readings)
    as_exact = lambda value: value if isinstance(value, Fraction) else exact(str(value))     # noqa: E731
    rpm, sensors = [], defaultdict(list)
    for record in readings:
        fans = record.get("fan_keys")
        if keys and isinstance(fans, dict) and all(key in fans and number(fans[key]) for key in keys):
            rpm.append(mean(as_exact(fans[key]) for key in keys))
        for name, value in record.items():
            if name != "fan_keys":
                sensors[name].extend([as_exact(value)] if number(value) else [])
    return (mean(rpm) if rpm else missing("no_complete_fan_reading"),
            {name: mean(values) if values else missing("no_numeric_sensor_reading")
             for name, values in sensors.items()})


def _recovery(signal, channel, anchor, origin, hold, spread, stop):
    """RL-188 section 4.2 with RL-189 section 4.1 and RL-190 section 3.8: (print, reasons of skipped windows)."""
    skipped = []
    for operand in (hold, spread):      # no threshold: the hold's own reason prints, and nothing is searched
        if isinstance(operand, dict):
            return missing(operand["reason"]), skipped
    if anchor is None:
        return missing("coverage"), skipped
    window = RECOVERY_WINDOW_S * NS_PER_SECOND
    last_end = anchor
    for index in range(max(0, (stop - anchor) // window)):
        a = anchor + index * window
        last_end = a + window
        value = signal.average(channel, seconds_of(a), seconds_of(last_end), exact=True)
        if not number(value):               # neither passes nor fails: skipped and counted, with its reason
            skipped.append("gap_over_u1" if value["reason"] == "meter_gap" else value["reason"])
        elif value <= hold or (value - hold) ** 2 <= 4 * spread.squared:      # RL-192 section 1 item 4
            elapsed = Fraction(a - origin, NS_PER_SECOND)
            return (missing("under", elapsed) if index == 0 else elapsed), skipped
    return missing("not returned", Fraction(last_end - origin, NS_PER_SECOND)), skipped


def _lag(dc, rail, *, decode_end=False):
    if not isinstance(dc, dict) and not isinstance(rail, dict):
        return Fraction(dc - rail, NS_PER_SECOND)
    refused = ranked(dc, rail) or missing("missing_operand")
    return missing("over 1 s", 1) if decode_end and refused["reason"] == "crossing_unobserved" else refused


def _no_threshold(signal, channel, start, stop, level):
    """A crossing with no threshold: its own interval's refusal, else the level's, else the level is not positive."""
    return (signal._interval_null(channel, seconds_of(start), seconds_of(stop))
            or (level if isinstance(level, dict) else missing("nonpositive_level")))


def _rail_return(signal, channel, last, end, baseline):
    """RL-191 section 1.5: B is the capture's recorded end less the last token, from stamps alone."""
    if end is None or end <= last:
        return missing(signal._stream_refusal(channel) or "no_tail")
    if number(baseline):
        crossing = signal._cross_ns(channel, last, end, baseline, falls=True)
        if number(crossing):
            return Fraction(crossing - last, NS_PER_SECOND)
        reason = "stream_end" if crossing["reason"] == "crossing_unobserved" else crossing["reason"]
    else:
        reason = (signal._interval_null(channel, seconds_of(last), seconds_of(end)) or baseline)["reason"]
    return missing(reason, Fraction(end - last, NS_PER_SECOND))


def _edges(signal, hold, decode, turn, first, last, quiet, prompt):
    stamps, shift = signal.stamps_ns, signal.clock_shift_ns
    fallback = "completion_log_raw_s" not in stamps
    stage = stamps["warmup_stage_raw_s"] + shift
    # RL-175 D.4: the mapped completion-log stamp, or the stage event less 5.000 s when the log has none.
    origin = stage - 5 * NS_PER_SECOND if fallback else stamps["completion_log_raw_s"] + shift
    anchor = signal.recovery_start()
    observed_from = anchor if anchor is not None else stamps["sampling_started_raw_s"] + shift
    recovery, skipped, skip_reasons, rise, onset, fall, censor = {}, {}, {}, {}, {}, {}, {}
    tail_end = last + NS_PER_SECOND
    midpoint = Fraction(turn + first, 2)
    for channel in CHANNELS:
        baseline = hold[channel]["mean_w"]
        end = signal.stream_end(channel)
        stop = min(quiet + HOLD_NS, end) if end is not None else anchor
        recovery[channel], reasons = _recovery(signal, channel, anchor, origin, baseline, hold[channel]["sd10_w"], stop)
        skipped[channel] = len(reasons)
        if reasons:
            skip_reasons[channel] = reasons
        if prompt == 256:
            rise[channel] = onset[channel] = missing("prefill shorter than the level window")
        else:
            level = _above_hold(signal, channel, baseline, midpoint, first, average=True)
            if number(level) and level > 0:
                tenth, half, ninety = (signal._cross_ns(channel, turn, first, baseline + part * level)
                                       for part in (Fraction(1, 10), Fraction(1, 2), Fraction(9, 10)))
                rise[channel], onset[channel] = _lag(ninety, tenth), half
            else:
                rise[channel] = onset[channel] = _no_threshold(signal, channel, turn, first, level)
        plateau = decode[channel]
        if number(baseline) and number(plateau) and plateau > 0:
            fall[channel] = signal._cross_ns(channel, last, tail_end, baseline + plateau / 2, falls=True)
        else:
            fall[channel] = _no_threshold(signal, channel, last, tail_end, plateau)
        if channel != "dc_in":
            censor[channel] = _rail_return(signal, channel, last, end, baseline)
    gap = stage - origin
    result = {
        "fallback": fallback,
        "gap_outside": not fallback and not 4_500_000_000 <= gap <= 5_500_000_000,
        "completion_to_stage_s": missing("no_completion_log") if fallback else Fraction(gap, NS_PER_SECOND),
        "unobserved_s": Fraction(observed_from - origin, NS_PER_SECOND),
        "recovery_s": recovery, "rail_return_censor_s": censor,
        "recovery_resolution_s": dict.fromkeys(CHANNELS, RECOVERY_WINDOW_S),
        "recovery_skipped_windows": skipped,
        "resolution_s": {channel: Fraction(signal.periods_ns[period], NS_PER_SECOND)
                         for channel, period in zip(CHANNELS, ("rail_edge", "rail_edge", "dc_edge"))},
        "rise_s": rise,
        "onset_lag_s": ({channel: onset[channel] for channel in CHANNELS[:2]} if prompt == 256 else
                        {channel: _lag(onset["dc_in"], onset[channel]) for channel in CHANNELS[:2]}),
        "decode_end_lag_s": {channel: _lag(fall["dc_in"], fall[channel], decode_end=True) for channel in CHANNELS[:2]},
    }
    if skip_reasons:
        result["recovery_skip_reasons"] = skip_reasons
    return result


def leg_stamps(signal, detail):
    """What a leg's prints stand on that is no value: the recorded identities against the ledger, the turn's
    three stamps in order, and the hold's start. Returns (turn start, first token, last token, hold start)."""
    signal.reconcile()
    turn_start, first, last = (signal.stamps_ns[name] for name in ("turn_start_s", "first_token_s", "last_token_s"))
    require(turn_start < first < last, "invalid projected turn stamps")
    quiet = next(lo for lo, hi in detail[0]["quiet_spans_ns"] if hi - lo >= HOLD_NS)
    return turn_start, first, last, quiet


def leg_values(signal, detail):
    """One qualified leg's four tables, exact; ``detail`` is its stage-1 (leg record, ..., token row)."""
    try:
        signal.reconcile()
    except IntervalLedgerMismatch:
        # RL-194b: every print of the leg is null with this reason; the leg stays in n_legs and the look goes on.
        return {name: missing(INTERVAL_LEDGER_MISMATCH) for name in ("hold", "turn", "gain", "edges")}
    op, row = detail[0], detail[-1]
    turn_start, first, last, quiet = leg_stamps(signal, detail)
    hold = _closed_hold(_hold(signal, quiet))
    baseline = {channel: hold[channel]["mean_w"] for channel in CHANNELS}
    energy = {channel: _above_hold(signal, channel, baseline[channel], turn_start, last + NS_PER_SECOND, average=False)
              for channel in CHANNELS}
    if "reference_source_leg_id" in op:                # RL-190 section 3.2: whose reference this leg carries
        hold["reference_source_leg_id"] = op["reference_source_leg_id"]
    prompt = row["nominal_prefill_tokens"]
    decode = {channel: _above_hold(signal, channel, baseline[channel], first, last, average=True)
              for channel in CHANNELS}
    long_prefill = long_gain = missing("not_long_prefill")
    if prompt == 19458:
        long_prefill = {channel: _above_hold(signal, channel, baseline[channel], turn_start, first, average=True)
                        for channel in CHANNELS}
        long_gain = _ratios(long_prefill)
    floors = {}
    for channel, watts in decode.items():
        floors[channel] = []
        for width in WIDTHS:
            spread = hold[channel][f"sd{width}_w"]
            floor = ranked(watts, spread) or missing("decode_or_sd_undefined")
            if isinstance(spread, Root) and number(watts) and watts > 0:
                # One SD of a w-second window, in joules, over the leg's decode joules above hold per token.
                factor = width * row["realised_decode_tokens"] * NS_PER_SECOND / (watts * (last - first))
                floor = Root(spread.squared * factor ** 2)
            floors[channel].append(floor)
    readings = signal.interval_values("sidecar", (seconds_of(quiet), seconds_of(quiet + HOLD_NS)))
    fan, sensors = _sensors(signal.meta["host_fan_keys"], readings, signal.sensor_names)
    idle = (baseline["dc_in"] - baseline["rail_sum"] if number(baseline["dc_in"]) and number(baseline["rail_sum"])
            else ranked(baseline["dc_in"], baseline["rail_sum"]) or missing("missing_operand"))
    return {
        "hold": hold,
        "turn": {"energy_j": energy, "dc_tail_cut": True, "ratios": _ratios(energy)},
        "gain": {"decode_w": decode, "long_prefill_w": long_prefill, "decode_gain": _ratios(decode),
                 "long_prefill_gain": long_gain, "idle_dc_minus_sum_w": idle, "mean_fan_rpm": fan,
                 "mean_start_c": sensors, "floor_tokens": floors},
        "edges": _edges(signal, hold, decode, turn_start, first, last, quiet, prompt),
    }


def print_leg(signal, detail, instrument=True):
    require(instrument is True, "only the instrument look lm-inst-01 is built here")
    return printed(leg_values(signal, detail))
