"""lm-inst-01 stage 2's native intake (RL-234): one leg's ``support``, built in memory from the files pin A wrote.

No custody holds the three per-leg files of the acceptance suite's fixtures (RL-233 section 2), so under ``inputs``
stage 2 reads each qualified leg from its own run bundle and its span's meter stream. Nothing here writes a file.

The print clock is the trace clock, the clock the rail rows are recorded on (section 1.1). Rail rows, ``token``
events, RL-175 D.4's three stamps and the sidecar's ``wall_ns`` are on it as recorded (1.2). One integer per leg,
``k``, places a monotonic stamp on it: ``-offset_ns`` of pin A's ``stamp_mapping`` on the episode's two paired
stamps, with no anchor evidence (1.3). It serves the quiet span and ``turn_start_ns``. DC-in is the decoder's
fitted time on CLOCK_MONOTONIC_RAW, less the stream's own offset ``o``, plus ``k`` (1.5). Stamps are integers or
the exact decimals of their literals; none passes through a float outside the pinned ``stamp_mapping`` (1.7).

Two phases, per leg:

``Leg.stamps`` converts stamps, counts and status members only (section 6.2): it builds ``support`` and runs the
consumer's steps that read no value member. It never converts ``power_w``, bytes 2 to 19 of a sample record, an
SMC value, a sidecar reading's ``values`` or an event's other ``metadata``. The stamps-only pass before the
reservation is this function and nothing more; stage 2 runs the same function on the same bytes.

``Leg.values`` runs in stage 2 only, after every leg of the span has its ledger: DC-in watts as the exact rational
``v * i / 10**12`` of the two recorded integers, under the binary64 guard against the pinned decoder (section 5),
and the hold's sensor readings once the consumer has admitted the hold's sidecar interval.

| ``support`` member | Source (section 2 unless named) |
|---|---|
| ``rail_manifest`` | ``metadata.json`` ``device.rail_manifest`` |
| ``rail_intervals`` | ``power_trace.csv`` stamp columns of the ``powermetrics`` rows of the three rails (section 4) |
| ``rail_missing`` | not supplied |
| ``clock`` | ``{0, 0}`` |
| ``sample_period_s`` | rails ``1 / sampling.power_hz`` (``config.json``), DC-in ``STEP_MS[rate_idx]``, sidecar 1 s |
| ``turn_start_s`` | leg record ``result.turn_start_ns`` plus ``k`` |
| ``first_token_s``, ``last_token_s`` | ``events.jsonl`` ``token`` events of index 0 and the highest index (3.1 to 3.3) |
| ``warmup_stage_raw_s``, ``sampling_started_raw_s`` | ``events.jsonl``, the one event of each |
| ``completion_log_raw_s`` | ``logs/runtime.log``, the line "completed N warmup run(s)"; absent with no line (3.5) |
| ``sidecar_times`` | ``outputs/align_thermal.jsonl`` ``finished.wall_ns`` of ``reading`` rows with no error (3.4) |
| ``host_fan_keys``, the sensor names | that journal's ``session_start`` row |
| ``meter_times`` | each kept sample of the counter-only decode: fitted time, less ``o``, plus ``k`` |
| ``meter_counts`` | ``decoded`` the length of ``meter_times``; ``bad``, ``usb_errors`` the trailer's, 0 with none |
| ``meter_present``, ``meter_clean`` | as section 2's table rules them, on the leg's stream |

A refusal is a ``NativeRefusal``. Its ``site`` names the file and the member, never a value.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from fractions import Fraction
import io
import json
import re

from joulewise.align.apple.sampler import _restore_stamp, stamp_mapping
from joulewise.external import km003c_parse as meter

from . import controls_time_fields as lexer
from . import description_prints as prints
from .description_prints import CHANNELS, HOLD_NS, NS_PER_SECOND, RAILS, IntervalLedgerMismatch, Refusal, Signals

STREAM_SCHEMA = "joulewise.km003c_stream.v1"
EPISODE_DOMAIN = "joulewise.monotonic:lm-inst-01"
CLOCK_BOUND_NS = 100_000_000                # section 1.4: one rail period, RL-202 section 1.3's cap
BOOT_TOLERANCE_NS = 5 * NS_PER_SECOND       # RL-202 section 1.4 item 2
SIDECAR_PERIOD_S = 1                        # pin A's constant (thermal.py:170)
NORMAL_STOPS = ("duration", "stop file")    # and any "signal N": the interim look's own test
STAMP_MEMBERS = ("epoch_ns", "monotonic_before_ns", "monotonic_after_ns", "wall_resolution_ns",
                 "monotonic_resolution_ns")
_COMPLETION = re.compile(r"([0-9]+\.[0-9]{6}) completed [0-9]+ warmup run\(s\)")
_TRAILER_LINE = re.compile(r'"k"\s*:\s*"t"')
# What the stamps-only pass may name as a leg's first refusal (section 6.3). Section 6.4's returns are among them.
SITES = ("leg_record.turn_start_ns", "leg_record.quiet_spans_ns", "align_episode.paired_clock_stamps_ns",
         "metadata.rail_manifest", "metadata.clock_anchor", "clock.bound",
         "config.power_hz", "power_trace.rows", "events.line", "events.token", "events.stage",
         "events.sampling_started", "runtime_log.completion", "sidecar.rows", "sidecar.session_start",
         "stream.fields", "stream.trailer", "stream.none", "stream.boot_mismatch", "stream.ambiguous_overlap",
         "stream.decode", "stream.value_guard", "consumer.stamps", "consumer.ledger_mismatch", "input.bytes")


class NativeRefusal(Refusal):
    """A leg whose native files cannot be read as RL-234 rules them."""

    def __init__(self, site, why):
        assert site in SITES, site
        super().__init__(f"native intake, {site}: {why}")
        self.site = site


def need(condition, site, why):
    if not condition:
        raise NativeRefusal(site, why)


# ------------------------------------------------------------------------------------------- the projector
# A closed JSON reader: it converts the members a form names and lexes past every other value. A number becomes an
# int or the exact Decimal of its literal, never a float.
TEXT, INT, DEC, FLAG = "text", "int", "dec", "flag"
_LEX = re.compile(r'[ \t\n\r]*(?:(?P<s>"(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*")'
                  r'|(?P<n>-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?)'
                  r'|(?P<l>true|false|null)|(?P<p>[{}\[\],:]))')
_END = ("end", "")
_MAX_DEPTH = 64
_MAX_EXPONENT = 30                          # a stamp or a reading; a literal far outside is not one


class Map:
    """An object whose every member takes one form."""

    def __init__(self, form):
        self.form = form


class _Unreadable(Exception):
    pass


def _lex(text):
    position = 0
    while True:
        found = _LEX.match(text, position)
        if found is None:
            if text[position:].strip(" \t\n\r"):
                raise _Unreadable
            return
        position = found.end()
        yield found.lastgroup, found.group(found.lastgroup)


def _must(condition):
    if not condition:
        raise _Unreadable


def _skip(tokens, token, depth):
    """Lex past one value. Nothing of it is converted."""
    kind, text = token
    if kind in ("s", "n", "l"):
        return
    _must(kind == "p" and text in "{[" and depth < _MAX_DEPTH)
    close = ("p", "}" if text == "{" else "]")
    item = next(tokens, _END)
    if item == close:
        return
    while True:
        if text == "{":
            _must(item[0] == "s" and next(tokens, _END) == ("p", ":"))
            item = next(tokens, _END)
        _skip(tokens, item, depth + 1)
        separator = next(tokens, _END)
        if separator == close:
            return
        _must(separator == ("p", ","))
        item = next(tokens, _END)


def _take(tokens, token, form, depth):
    kind, text = token
    if form is FLAG:                        # set or null, and nothing more of the value
        _skip(tokens, token, depth)
        return token != ("l", "null")
    if token == ("l", "null"):
        return None
    if form is TEXT:
        _must(kind == "s")
        return json.loads(text)
    if form is INT:
        _must(kind == "n" and not set(text) & set(".eE"))
        return int(text)
    if form is DEC:
        _must(kind == "n")
        value = Decimal(text)
        _must(abs(value.adjusted()) <= _MAX_EXPONENT)
        return value
    _must(depth < _MAX_DEPTH)
    if isinstance(form, list):
        _must(token == ("p", "["))
        out = []
        item = next(tokens, _END)
        if item == ("p", "]"):
            return out
        while True:
            out.append(_take(tokens, item, form[0], depth + 1))
            separator = next(tokens, _END)
            if separator == ("p", "]"):
                return out
            _must(separator == ("p", ","))
            item = next(tokens, _END)
    _must(token == ("p", "{"))
    out = {}
    item = next(tokens, _END)
    if item == ("p", "}"):
        return out
    seen = set()
    while True:
        _must(item[0] == "s" and next(tokens, _END) == ("p", ":"))
        name = json.loads(item[1])
        _must(name not in seen)
        seen.add(name)
        value = next(tokens, _END)
        if isinstance(form, Map):
            out[name] = _take(tokens, value, form.form, depth + 1)
        elif name in form:
            out[name] = _take(tokens, value, form[name], depth + 1)
        else:
            _skip(tokens, value, depth + 1)
        separator = next(tokens, _END)
        if separator == ("p", "}"):
            return out
        _must(separator == ("p", ","))
        item = next(tokens, _END)


def project(text, form, site):
    """The members of the JSON document ``text`` that ``form`` names. An absent member is absent; a null is None."""
    try:
        tokens = _lex(text)
        value = _take(tokens, next(tokens, _END), form, 0)
        _must(next(tokens, _END) is _END)
        return value
    except (_Unreadable, ValueError, InvalidOperation, RecursionError):
        raise NativeRefusal(site, "not the JSON its writer writes") from None


def _text(payload, site):
    try:
        return payload.decode("utf-8")
    except UnicodeError:
        raise NativeRefusal(site, "not UTF-8") from None


def _lines(payload, site):
    return [line for line in _text(payload, site).split("\n") if line.strip()]


def _stream_lines(payload, site):
    """A stream's lines as main's lexer and the decoder read them: a truncated last line is no line."""
    lines = _text(payload, site).split("\n")
    return [line for number, line in enumerate(lines, 1)
            if line.strip() and not (number == len(lines) and lexer.scan_line(line) is None)]


def _member(document, *path):
    for name in path:
        document = document.get(name) if type(document) is dict else None
    return document


# -------------------------------------------------------------------------------------------- names and sources
def _read(source, site="input.bytes"):
    with source.open("rb") as stream:
        payload = stream.read()
    need(type(payload) is bytes, site, "not bytes")
    return payload


def _stamp(ns):
    """An integer nanosecond stamp as the seconds the consumer takes: exact."""
    return Fraction(ns, NS_PER_SECOND)


def _token(ns):
    return format(Decimal(ns).scaleb(-9), "f")


def normal_stop(reason):
    return type(reason) is str and (reason in NORMAL_STOPS or reason.startswith("signal "))


# -------------------------------------------------------------------------------------------- one meter stream
class Stream:
    """One receipt-listed stream. ``times`` is its counter-only view; ``watts`` its kept samples' exact products."""

    def __init__(self, name, source):
        self.name, self._source = name, source
        self._payload = self._times = self._watts = None

    def _bytes(self):
        if self._payload is None:
            self._payload = _read(self._source)
        return self._payload

    def times(self):
        """The time view (RL-202 section 1.6): header and trailer clock pairs, each poll's stamps and count, the
        device counters and the fit computed from them, and the trailer's stop reason and two error counts."""
        if self._times is None:
            self._times = _StreamTimes(self.name, self._bytes())
        return self._times

    def watts(self):
        """Stage 2 only. Each kept sample's watts as a terminating-decimal literal: the exact ``v * i / 10**12``
        of the recorded microvolts and microamps (section 5). On every kept sample the pinned decoder's
        ``vbus_v`` and ``ibus_a`` equal ``v / 1e6`` and ``i / 1e6`` in binary64, or the look refuses."""
        if self._watts is None:
            self._watts = _watts(self.times(), self._bytes())
        return self._watts


class _StreamTimes:
    def __init__(self, name, payload):
        site = "stream.fields"
        try:
            view = lexer.stream_fields(payload, name)
        except lexer.TimeFieldError:
            raise NativeRefusal(site, "main's time-only lexer refuses a line") from None
        header, trailer, polls = view["header"], view["trailer"], view["polls"]
        need(header is not None and header.get("schema") == STREAM_SCHEMA, site, "not a native meter stream")
        need(header.get("status") in ("streaming", "absent"), site, "invalid status")
        need(type(header.get("rate_idx")) is int and header["rate_idx"] in meter.STEP_MS, site, "invalid rate")
        batches = [row for row in polls if row.get("seq")]
        need(all(type(row.get("rx")) is int for row in polls)
             and all(type(row.get("tx")) is int and type(row.get("n")) is int and row["n"] == len(row["seq"])
                     for row in batches)
             and not any(row.get("n") and not row.get("seq") for row in polls)
             and not any("tx" in row and row["tx"] > row["rx"] for row in polls), site, "malformed poll")
        self.header, self.trailer, self.polls = header, trailer, polls
        self.streaming = header["status"] == "streaming"
        self.step_ms = meter.STEP_MS[header["rate_idx"]]
        self.start_mono, self.start_real = header.get("start_mono_ns"), header.get("start_real_ns")
        self.end_mono = trailer.get("end_mono_ns") if trailer is not None else None
        self.offset = meter.raw_anchor_offset_ns(header, trailer, allow_unclosed=False)
        self.stop_reason, self.bad, self.usb_errors = self._trailer_members(payload, trailer is not None)
        self.batches = sorted(batches, key=lambda row: row["rx"])
        self.counters = meter.sample_times(header, self.batches) if self.streaming else None
        self.raw_ns = None
        if self.counters is not None and self.counters.dev_ms:
            try:
                fit = meter.clock_fit(self.counters, self.batches)
            except ValueError:
                fit = None
            if fit is not None:
                self.raw_ns = [fit.host_ns(counter) for counter in self.counters.dev_ms]
        self.present = self.streaming and bool(self.counters.dev_ms)

    @staticmethod
    def _trailer_members(payload, has_trailer):
        """The trailer's ``stop_reason``, ``bad`` and ``usb_errors``, which main's lexer checks and does not return."""
        site = "stream.trailer"
        form = {"k": TEXT, "stop_reason": TEXT, "bad": INT, "usb_errors": INT}
        found = [row for row in (project(line, form, site) for line in _stream_lines(payload, site)
                                 if _TRAILER_LINE.search(line)) if type(row) is dict and row.get("k") == "t"]
        need(len(found) == (1 if has_trailer else 0), site, "the trailer line is not the one the lexer found")
        if not found:
            return None, 0, 0
        need(type(found[0].get("bad")) is int and type(found[0].get("usb_errors")) is int, site,
             "bad or usb_errors is not an integer")
        return found[0].get("stop_reason"), found[0]["bad"], found[0]["usb_errors"]


def _watts(times, payload):
    site = "stream.decode"
    form = {"k": TEXT, "tx": INT, "rx": INT, "n": INT, "p": TEXT}
    polls = [row for row in (project(line, form, site) for line in _stream_lines(payload, site))
             if type(row) is dict and row.get("k") == "b"]
    need(len(polls) == len(times.polls), site, "the value pass sees other polls than the time view")
    batches = []
    for row, seen in zip(polls, times.polls):
        need(all(row.get(name) == seen.get(name) for name in ("tx", "rx", "n")) and type(row.get("p")) is str,
             site, "a poll differs from the time view")
        if row["p"]:
            batches.append(row)
    batches.sort(key=lambda row: row["rx"])
    need(len(batches) == len(times.batches), site, "the value pass sees other batches than the time view")
    decoded = meter.samples(times.header, batches)
    # Which records the decoder keeps is the decoder's to say: its own time logic, one record at a time.
    records, singles = [], []
    for batch, seen in zip(batches, times.batches):
        unpacked = list(meter.SAMPLE.iter_unpack(bytes.fromhex(batch["p"])))
        need(tuple(record[0] for record in unpacked) == tuple(seen["seq"]), site, "a payload's counters changed")
        records.extend((record[2], record[3]) for record in unpacked)
        singles.extend({"seq": (record[0],), "rx": batch["rx"]} for record in unpacked)
    kept = meter.sample_times(times.header, singles)
    if len(decoded.dev_ms) != len(times.counters.dev_ms):
        return [None] * len(decoded.dev_ms)             # the counts differ: DC-in is contaminated, and no watts
    need(decoded.dev_ms == times.counters.dev_ms == kept.dev_ms, site, "the value decode keeps other samples")
    literals = []
    for sample, record in enumerate(kept.batch):
        volts, amps = records[record]
        need(decoded.vbus_v[sample] == volts / 1e6 and decoded.ibus_a[sample] == amps / 1e6, "stream.value_guard",
             "the pinned decoder disagrees with the recorded integers")
        literals.append(format(Decimal(volts * amps).scaleb(-12), "f"))
    return literals


class _Points:
    """``dc_points.csv`` as the consumer opens it, never written: the ledger's stamps, and each sample's watts once
    stage 2 has decoded them. Until then the ``watts`` cells are empty, so nothing can convert one."""

    def __init__(self, tokens):
        self.tokens, self.watts = tokens, None

    def open(self, mode="r", *, encoding="utf-8", newline=""):
        watts = self.watts if self.watts is not None else [""] * len(self.tokens)
        rows = "".join(f"{stamp},{value}\n" for stamp, value in zip(self.tokens, watts))
        return io.StringIO("epoch_s,watts\n" + rows)


class _Held:
    """Verified bytes the consumer opens as text."""

    def __init__(self, payload):
        self.payload = payload

    def open(self, mode="r", *, encoding="utf-8", newline=""):
        return io.TextIOWrapper(io.BytesIO(self.payload), encoding=encoding, newline=newline)


class _Sensors:
    """The hold's sensor readings. ``readings`` converts them, and the consumer asks only after it has admitted
    the hold's sidecar interval; the stamps phase holds the rows unconverted."""

    def __init__(self, names, fan_keys, rows):
        self.names, self._fans, self._rows = tuple(sorted(names)), tuple(fan_keys), rows

    def readings(self):
        records = []
        for line in self._rows:
            sensors = _member(project(line, {"values": {"sensors": Map(DEC)}}, "sidecar.rows"), "values", "sensors")
            need(type(sensors) is dict, "sidecar.rows", "a reading has no sensors member")
            exact = {name: None if value is None else Fraction(value) for name, value in sensors.items()}
            records.append({"fan_keys": {key: exact.get(key) for key in self._fans},
                            **{name: exact.get(name) for name in self.names}})
        return records


# ------------------------------------------------------------------------------------------------------ one leg
class Leg:
    """One qualified leg's native intake. ``bundle`` maps each run-bundle member to a verified-byte source
    (an object whose ``open("rb")`` serves bytes already checked against their pin); ``streams`` are the span's
    receipt-listed ``Stream`` objects, shared by its legs."""

    def __init__(self, key, detail, bundle, streams):
        self.key, self.detail, self.bundle, self.streams = key, detail, bundle, streams
        # What the stamps-only pass prints for the leg beside its site (section 6.3). No stamp and no count.
        self.facts = {"meter_present": None, "meter_clean": None, "anchor_status": None,
                      "trace_fallback_method": None}
        self.support = self.trace_detail = self.paths = self.stream = None
        self.ledger_mismatch = False
        self._sensors = self._points = None

    def _json(self, member, form, site):
        return project(_text(_read(self.bundle[member]), site), form, site)

    # ----------------------------------------------------------------------------------------------- the clock
    def _clock(self, quiet):
        """(k, the capture's extent on M as exact ns). Refuses over section 1.4's bound."""
        site = "align_episode.paired_clock_stamps_ns"
        pair = _member(self._json("outputs/align_episode.json", {"hardware": {"paired_clock_stamps_ns": [
            dict.fromkeys(STAMP_MEMBERS, INT)]}}, site), "hardware", "paired_clock_stamps_ns")
        need(type(pair) is list and len(pair) == 2 and all(
            type(row) is dict and all(type(row.get(name)) is int for name in STAMP_MEMBERS) for row in pair),
            site, "not the episode's two paired stamps")
        try:
            mapping, _ = stamp_mapping(tuple(_restore_stamp(row) for row in pair), episode_domain=EPISODE_DOMAIN)
        except (ArithmeticError, ValueError):
            raise NativeRefusal(site, "pin A's stamp_mapping refuses the pair") from None
        k = -mapping.offset_ns
        need(type(k) is int, site, "the mapping's offset is not an integer")

        site = "metadata.clock_anchor"
        form = {"device": {"rail_manifest": [TEXT]}, "uncertainty_evidence": {"clock_anchor": {
            "status": TEXT, "trace_fallback_method": TEXT,
            "clock_stamps": Map(dict.fromkeys(("epoch_s", "monotonic_before_s", "monotonic_after_s"), DEC))}}}
        metadata = self._json("metadata.json", form, site)
        anchor = _member(metadata, "uncertainty_evidence", "clock_anchor")
        need(type(anchor) is dict, site, "no clock anchor record")
        self.facts.update(anchor_status=anchor.get("status"), trace_fallback_method=anchor.get("trace_fallback_method"))
        manifest = _member(metadata, "device", "rail_manifest")
        need(type(manifest) is list and all(type(rail) is str for rail in manifest), "metadata.rail_manifest",
             "not a list of rail names")
        recorded = anchor.get("clock_stamps")
        need(type(recorded) is dict and all(
            type(row) is dict and all(type(row.get(name)) is Decimal for name in
                                      ("epoch_s", "monotonic_before_s", "monotonic_after_s"))
            for row in recorded.values()) and {"sampling_started", "sampling_stopped"} <= recorded.keys(),
            site, "clock_stamps does not hold sampling_started and sampling_stopped as paired stamps")
        exact = {name: tuple(Fraction(row[member]) * NS_PER_SECOND for member in
                             ("epoch_s", "monotonic_before_s", "monotonic_after_s"))
                 for name, row in recorded.items()}
        stamps = [*exact.values(), *((row["epoch_ns"], row["monotonic_before_ns"], row["monotonic_after_ns"])
                                     for row in pair)]
        need(all(before <= after for _, before, after in stamps), site, "a paired stamp's bracket is reversed")
        # Section 1.4: the hold lies before the episode's first stamp, and paired stamps on both sides bound k.
        spread = max(epoch - before for epoch, before, _ in stamps) - min(epoch - after for epoch, _, after in stamps)
        need(spread <= CLOCK_BOUND_NS, "clock.bound", "the paired stamps spread over 100,000,000 ns")
        need(any(after <= quiet for _, _, after in stamps)
             and any(before >= quiet + HOLD_NS for _, before, _ in stamps), "clock.bound",
             "no paired stamp on each side of the hold")
        capture = (exact["sampling_started"][1], exact["sampling_stopped"][2])
        need(capture[0] < capture[1], site, "the capture's extent is empty")
        first = exact["sampling_started"]
        return k, manifest, capture, first[0] - first[1]

    # ----------------------------------------------------------------------------------------------- the files
    def _rails(self):
        site = "power_trace.rows"
        payload = _read(self.bundle["power_trace.csv"])
        bounds = set()
        try:
            for _, _, source, rail, start, end in lexer.rail_rows(payload):
                if source == "powermetrics" and rail in RAILS:
                    bounds.add((Decimal(start), Decimal(end)))
        except (lexer.TimeFieldError, InvalidOperation):
            raise NativeRefusal(site, "not the rail rows pin A writes") from None
        need(all(edge.is_finite() and abs(edge.adjusted()) <= _MAX_EXPONENT for row in bounds for edge in row),
             site, "a stamp that is not a time")
        return payload, [list(row) for row in sorted(bounds)]

    def _events(self, decode_tokens):
        tokens, stages, started = [], [], []
        for line in _lines(_read(self.bundle["events.jsonl"]), "events.line"):
            event = project(line, {"timestamp_s": DEC, "event_type": TEXT, "phase": TEXT}, "events.line")
            need(type(event) is dict, "events.line", "not an event")
            kind, stamp = event.get("event_type"), event.get("timestamp_s")
            if kind == "token":
                index = _member(project(line, {"metadata": {"index": INT}}, "events.token"), "metadata", "index")
                tokens.append((index, stamp))
            elif kind == "stage_completed" and event.get("phase") == "warmup":
                stages.append(stamp)
            elif kind == "sampling_started":
                started.append(stamp)
        # Section 3.3, the interim look's guards: one turn, indices contiguous from 0, stamps not decreasing, and
        # as many as the leg record's decode_tokens. A second turn's indices would repeat, so the second guard
        # is the first as well.
        need(bool(tokens) and [index for index, _ in tokens] == list(range(len(tokens))), "events.token",
             "token indices are not contiguous from 0")
        need(all(type(stamp) is Decimal for _, stamp in tokens)
             and all(a <= b for (_, a), (_, b) in zip(tokens, tokens[1:])), "events.token", "token stamps decrease")
        need(len(tokens) == decode_tokens, "events.token", "the token count is not the leg record's decode_tokens")
        need(len(stages) == 1 and type(stages[0]) is Decimal, "events.stage", "not one warmup stage event")
        need(len(started) == 1 and type(started[0]) is Decimal, "events.sampling_started",
             "not one sampling_started event")
        return tokens[0][1], tokens[-1][1], stages[0], started[0]

    def _completion(self):
        """RL-175 D.4: the log line "completed N warmup run(s)". One line or none; two return."""
        site = "runtime_log.completion"
        found = [match for match in map(_COMPLETION.fullmatch, _text(_read(self.bundle["logs/runtime.log"]), site)
                                        .split("\n")) if match]
        need(len(found) <= 1, site, "two completion lines")
        return Decimal(found[0][1]) if found else None

    def _sidecar(self, hold):
        """(reading times, the hold's rows unconverted, fan keys, sensor names)."""
        site = "sidecar.rows"
        times, held, sessions = [], [], []
        for line in _lines(_read(self.bundle["outputs/align_thermal.jsonl"]), site):
            row = project(line, {"module": TEXT, "kind": TEXT, "error": FLAG, "finished": {"wall_ns": INT}}, site)
            need(type(row) is dict, site, "not a journal row")
            if row.get("module") != "temperature":
                continue
            if row.get("kind") == "session_start":
                sessions.append(line)
            elif row.get("kind") == "reading" and row.get("error") is not True:
                stamp = _member(row, "finished", "wall_ns")
                need(type(stamp) is int, site, "a reading has no finished.wall_ns")
                times.append(stamp)
                if hold <= stamp < hold + HOLD_NS:
                    held.append(line)
        need(all(a < b for a, b in zip(times, times[1:])), site, "reading stamps do not increase")
        site = "sidecar.session_start"
        need(len(sessions) == 1, site, "not one session_start row")
        policy = _member(project(sessions[0], {"values": {"thermal": {
            "s_fast": TEXT, "s_slow": TEXT, "fan_keys": [TEXT], "record_keys": [TEXT]}}}, site), "values", "thermal")
        need(type(policy) is dict and type(policy.get("s_fast")) is str and type(policy.get("s_slow")) is str
             and all(type(policy.get(name, [])) is list and all(type(key) is str for key in policy.get(name, []))
                     for name in ("fan_keys", "record_keys")) and "fan_keys" in policy,
             site, "the thermal policy's key lists are missing or mistyped")
        fans = list(policy["fan_keys"])
        names = [key for key in dict.fromkeys((policy["s_fast"], policy["s_slow"], *policy.get("record_keys", ())))
                 if key not in fans]
        return times, held, fans, names

    def _meter(self, capture, wall_minus_mono, k):
        """The leg's stream (section 2): the receipt-listed one with the latest ``start_mono_ns`` at or before the
        capture's start. RL-236a applies RL-202's boot test to every stream overlapping the capture."""
        start, end = capture
        views = [(stream, stream.times()) for stream in self.streams]
        overlapping = [view for _, view in views if type(view.start_mono) is int and view.start_mono <= end
                       and (view.end_mono is None or view.end_mono >= start)]
        for view in overlapping:
            # A boot mismatch takes precedence over stream selection and ambiguity (RL-236a item 1).
            need(type(view.start_real) is int
                 and abs((view.start_real - view.start_mono) - wall_minus_mono) <= BOOT_TOLERANCE_NS,
                 "stream.boot_mismatch", "the stream and the capture are not of one boot")
        before = [(view.start_mono, stream, view) for stream, view in views
                  if type(view.start_mono) is int and view.start_mono <= start]
        covering = [view for _, _, view in before if type(view.end_mono) is int and view.end_mono >= end]
        need(len(covering) <= 1, "stream.ambiguous_overlap", "two streams cover one capture")
        need(bool(before), "stream.none", "no receipt-listed stream starts at or before the capture")
        latest = max(first for first, _, _ in before)
        chosen = [(stream, view) for first, stream, view in before if first == latest]
        # RL-236b: a chosen absent header records absence even when its trailer precedes the capture.
        recorded_absence = len(chosen) == 1 and not chosen[0][1].streaming
        need(bool(overlapping) or recorded_absence, "stream.none", "no receipt-listed stream overlaps the capture")
        need(len(chosen) == 1, "stream.ambiguous_overlap", "two streams start together")
        stream, view = chosen[0]
        mapped = view.present and view.offset is not None and view.raw_ns is not None
        clean = (view.trailer is not None and normal_stop(view.stop_reason) and type(view.end_mono) is int
                 and view.end_mono >= end and view.offset is not None and view.raw_ns is not None)
        self.facts.update(meter_present=view.present, meter_clean=clean)
        times = [raw - view.offset + k for raw in view.raw_ns] if mapped else []
        self.stream = stream
        return times, view

    # ------------------------------------------------------------------------------------------ the two phases
    def stamps(self):
        """The stamps phase: ``support``, and every consumer step that reads no value member."""
        op = self.detail[0]
        turn = _member(op, "native", "turn_start_ns")
        need(type(turn) is int and turn >= 0, "leg_record.turn_start_ns", "null or mistyped")
        quiet = next((low for low, high in op["quiet_spans_ns"] if high - low >= HOLD_NS), None)
        need(quiet is not None, "leg_record.quiet_spans_ns", "no quiet span of 600 s")
        k, manifest, capture, wall_minus_mono = self._clock(quiet)
        hertz = _member(self._json("config.json", {"sampling": {"power_hz": DEC}}, "config.power_hz"),
                        "sampling", "power_hz")
        need(type(hertz) is Decimal and hertz.is_finite() and hertz > 0, "config.power_hz", "null or mistyped")
        rail_period = 1 / Fraction(hertz)
        rail_payload, intervals = self._rails()
        first, last, stage, started = self._events(op["decode_tokens"])
        completion = self._completion()
        sidecar, held, fans, names = self._sidecar(quiet + k)
        meter_times, view = self._meter(capture, wall_minus_mono, k)
        dc_period = Fraction(view.step_ms, 1000)
        self.support = {
            "rail_manifest": manifest, "rail_intervals": intervals,
            "sample_period_s": {"pre_turn": {"rail": rail_period, "dc": dc_period, "sidecar": SIDECAR_PERIOD_S},
                                "rail_edge": rail_period, "dc_edge": dc_period},
            "turn_start_s": _stamp(turn + k), "first_token_s": first, "last_token_s": last,
            "warmup_stage_raw_s": stage, "sampling_started_raw_s": started,
            "clock": {"trace_anchor_s": 0, "raw_anchor_s": 0},
            "sidecar_times": [_stamp(stamp) for stamp in sidecar],
            "meter_times": [_stamp(stamp) for stamp in meter_times],
            "meter_present": self.facts["meter_present"], "meter_clean": self.facts["meter_clean"],
            "meter_counts": {"decoded": len(meter_times), "bad": view.bad, "usb_errors": view.usb_errors},
            "host_fan_keys": fans,
        }
        if completion is not None:
            self.support["completion_log_raw_s"] = completion
        # The quiet span is on M in the leg record; the consumer reads it on the trace clock.
        self.trace_detail = (dict(op, quiet_spans_ns=[[low + k, high + k] for low, high in op["quiet_spans_ns"]]),
                             *self.detail[1:])
        self._points = _Points([_token(stamp) for stamp in meter_times])
        self._sensors = _Sensors(names, fans, held)
        self.paths = {"power_trace.csv": _Held(rail_payload), "dc_points.csv": self._points}
        self._consumer_steps(quiet + k)
        return self

    def _signal(self, support, mark_read, pinned):
        return Signals(support, self.paths, mark_read, pinned, sensor_source=self._sensors, has_input_pins=True)

    def _consumer_steps(self, hold):
        """The consumer's steps on stamps alone: the ledger against the recorded identities, the turn's order,
        and each channel's admission on the hold. A null it finds is the print's; a refusal is the leg's."""
        try:
            signal = self._signal(self.support, lambda: None, None)
            try:
                prints.leg_stamps(signal, self.trace_detail)
            except IntervalLedgerMismatch:
                self.ledger_mismatch = True             # RL-194b: the consumer nulls the leg; the pass returns it
                return
            a, b = prints.seconds_of(hold), prints.seconds_of(hold + HOLD_NS)
            for channel in (*CHANNELS, "sidecar"):
                signal._interval_null(channel, a, b)
            signal.recovery_start()
            for channel in CHANNELS:
                signal.stream_end(channel)
        except NativeRefusal:
            raise
        except Refusal:
            raise NativeRefusal("consumer.stamps", "the consumer refuses the leg's stamps") from None

    def values(self, mark_read, pinned):
        """Stage 2: the leg's four tables. The stream's values are decoded here and nowhere earlier."""
        support = self.support
        if self.facts["meter_present"] and self.facts["meter_clean"]:
            watts = self.stream.watts()
            # Section 2: the value decode's kept count must equal the ledger's, or DC-in is meter_contaminated.
            # The consumer's own count test decides it (``_meter_is_clean``).
            support = dict(support, meter_counts=dict(support["meter_counts"], decoded=len(watts)))
            if len(watts) == len(self._points.tokens):
                self._points.watts = watts
        return prints.leg_values(self._signal(support, mark_read, pinned), self.trace_detail)
