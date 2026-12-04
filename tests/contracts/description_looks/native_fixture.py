"""Invented native files of a pin-A leg and of its span's meter stream, for the tests of RL-234's intake.

Every stamp, value, key and digest is made up here. The shapes are pin A's, read from its source at ``2d347f721``:
``bundle.py:1003-1011`` (events), ``controller.py:2468, 3877`` (the runtime log), ``thermal.py:113-128`` (the
sidecar journal), ``km003c_monitor.py:153-250`` (the stream), ``powermetrics.py:533-541, 588`` (the clock anchor),
``workload.py:735`` (the episode's paired stamps) and ``bundle.py:58-63`` (the rail columns).

The model is coarse so a leg costs little: rails at 1 Hz, DC-in at 2 samples per second (rate index 0), the
sidecar at 1 Hz. Monotonic time M is integer nanoseconds. Wall time is ``M + WALL_NS`` and CLOCK_MONOTONIC_RAW is
``M + RAW_NS``, both exactly; paired stamps lie on a 1/512 s grid, so pin A's ``stamp_mapping`` returns
``-WALL_NS`` with no rounding and the leg's ``k`` is ``WALL_NS``.

A test changes a model before it asks for bytes: ``Bundle`` and ``Stream`` keep their records as plain lists.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import io
import json
import struct

NS = 1_000_000_000
WALL_NS = 1_764_000_000 * NS            # wall clock less monotonic
RAW_NS = 5 * NS                         # CLOCK_MONOTONIC_RAW less monotonic: the stream's offset ``o``
GRID_NS = NS // 512                     # 1953125 ns: exact in binary64 seconds beside a 2026 epoch
LEG_SPACING_NS = 1000 * NS              # a span's legs follow one another on M
FIRST_QUIET_NS = 100 * NS
RAILS = ("cpu_power", "gpu_power", "ane_power")
RAIL_COLUMNS = ("timestamp_s", "power_w", "source", "rail", "interval_start_s", "interval_end_s")
FAN_KEYS, SENSOR_KEYS = ("F0Ac", "F1Ac"), ("TV0h", "TV1h", "Tf08")
SMC_KEYS = ("B0AC", "B0AV", "PDTR", "PSTR", "PPBR")
SAMPLE = struct.Struct("<HHiiHHHH")
STEP_MS = 500                           # rate index 0
HOLD_MICROVOLTS, HOLD_MICROAMPS, TURN_MICROAMPS = 20_000_000, 500_000, 1_500_000


def seconds(ns):
    """A nanosecond stamp as the float its writer would hold."""
    return ns / NS


def literal(ns):
    """The exact decimal seconds of a nanosecond stamp."""
    return format(Decimal(ns).scaleb(-9).normalize(), "f")


def paired(ns):
    """A wall read bracketed by two monotonic reads, as integer nanoseconds (``sampler.py:45-53``)."""
    return {"epoch_ns": ns + GRID_NS + WALL_NS, "monotonic_before_ns": ns, "monotonic_after_ns": ns + 2 * GRID_NS,
            "wall_resolution_ns": 1000, "monotonic_resolution_ns": 1}


def paired_seconds(ns):
    return {"epoch_s": seconds(ns + GRID_NS + WALL_NS), "monotonic_before_s": seconds(ns),
            "monotonic_after_s": seconds(ns + 2 * GRID_NS), "wall_resolution_s": 1e-06,
            "monotonic_resolution_s": 1e-09}


class Times:
    """One leg's stamps on M, from its quiet span's start and its token count."""

    def __init__(self, quiet_ns, tokens):
        self.quiet, self.tokens = quiet_ns, tokens
        self.completion = quiet_ns - 20 * NS             # the log's completion line
        self.stage = quiet_ns - 15 * NS                  # the stage event, 5 s later by construction
        self.pre_spawn, self.first_parse = quiet_ns - 14 * NS, quiet_ns - 12 * NS
        self.capture_start = quiet_ns - 10 * NS          # sampling_started
        self.episode_start = quiet_ns + 601 * NS
        self.turn_start = quiet_ns + 602 * NS
        self.first_token = quiet_ns + 604 * NS
        self.token_step = NS // 50
        self.last_token = self.first_token + max(tokens - 1, 0) * self.token_step
        self.episode_end = quiet_ns + 618 * NS
        self.capture_end = quiet_ns + 630 * NS           # sampling_stopped
        self.post_parse = quiet_ns + 631 * NS

    def in_turn(self, ns):
        return self.turn_start <= ns < self.last_token + NS


class Bundle:
    """One leg's run bundle, ``runs/cadence-<campaign>-<leg>`` below the leg's ``runtime`` directory."""

    def __init__(self, kit_id, leg_id, quiet_ns, tokens):
        self.name = f"runs/cadence-{kit_id}-{leg_id}"
        self.times = t = Times(quiet_ns, tokens)
        self.config = {"run_id": f"cadence-{kit_id}-{leg_id}", "sampling": {"power_hz": 1.0, "telemetry_hz": 1.0}}
        self.metadata = {
            "run_id": self.config["run_id"], "device": {"model": "invented", "rail_manifest": list(RAILS)},
            "idle_baseline": {"power_w_mean": 7.25, "samples": 30},
            "uncertainty_evidence": {"clock_anchor": {
                "status": "bounded", "method": "invented_capture_anchor.v1", "effective_clock_anchor_bound_s": 0.004,
                "clock_stamps": {"pre_spawn": paired_seconds(t.pre_spawn),
                                 "first_parse": paired_seconds(t.first_parse),
                                 "sampling_started": paired_seconds(t.capture_start),
                                 "sampling_stopped": paired_seconds(t.capture_end),
                                 "post_parse": paired_seconds(t.post_parse)}}}}
        self.episode = {"episode_id": f"invented-{leg_id}", "hardware": {
            "paired_clock_stamps_ns": [paired(t.episode_start), paired(t.episode_end)],
            "thermal": {"policy": {"sensors": {"fan_keys": list(FAN_KEYS)}}}}}
        self.events = [
            self.event(t.completion - 100 * NS, "run_started", "setup", {"idle_baseline": {"power_w_mean": 7.25}}),
            self.event(t.stage, "stage_completed", "warmup", {"warmup_runs": 1, "warmup_seconds": 5.0}),
            self.event(t.capture_start, "sampling_started", "measured_run", {}),
            self.event(t.turn_start, "phase_start", "prefill", {"prompt_tokens": 256}),
            *(self.event(t.first_token + index * t.token_step, "token", "decode",
                         {"index": index, "align_turn_index": 0}) for index in range(tokens)),
            self.event(t.last_token + NS // 100, "phase_end", "decode", {"emitted_tokens": tokens})]
        self.log = [(t.completion - 30 * NS, "starting 1 warmup run(s)"), (t.completion, "completed 1 warmup run(s)"),
                    (t.capture_start, "sampling started")]
        # One frame per second over the capture, three rails each with the frame's bounds.
        self.frames = []
        for index in range((t.capture_end - t.capture_start) // NS):
            start = t.capture_start + index * NS
            hot = t.in_turn(start)
            self.frames.append((start, start + NS, {
                "cpu_power": "4.0" if hot else "2.5",
                "gpu_power": "9.0" if hot else ("1.0", "1.125", "1.25")[index % 3], "ane_power": "0.5"}))
        policy = {"s_fast": "TV0h", "s_slow": "TV1h", "fan_keys": list(FAN_KEYS), "r0_sha256": "0" * 64,
                  "record_keys": ["Tf08"]}
        self.sidecar = [self.row("session_start", t.capture_start - 3 * NS, {"thermal": policy})]
        for index in range((t.post_parse - t.first_parse) // NS):
            sensors = {"F0Ac": 1200.0 + 10 * (index % 4), "F1Ac": 1300.0, "TV0h": 40.0 + 0.25 * (index % 2),
                       "TV1h": 41.5, "Tf08": 35.25}
            self.sidecar.append(self.row("reading", t.first_parse + index * NS + NS // 2, {
                "source": "smc", "sensors": sensors, "errors": {},
                "units": {key: "rpm" if key in FAN_KEYS else "degC" for key in sensors},
                "readings": {key: {"value": value, "error": None} for key, value in sensors.items()}}))
        self.sidecar.insert(5, self.row("align_thermal_gate", t.quiet - NS, {"gate": "g0", "margin_c": 3.5}))
        self.sidecar.append(self.row("session_end", t.post_parse + NS, {"coverage": {"period_s": 1.0},
                                                                         "collector_error": None}))
        for sequence, row in enumerate(self.sidecar, start=1):
            row["seq"] = sequence

    @staticmethod
    def event(ns, kind, phase, metadata):
        return {"timestamp_s": seconds(ns + WALL_NS), "event_type": kind, "phase": phase, "message": kind,
                "metadata": metadata}

    @staticmethod
    def row(kind, ns, values, error=None):
        """A sidecar journal row whose reading finished at ``ns`` on M (``thermal.py:119-121``)."""
        def stamp(at):
            return {"wall_ns": at + WALL_NS, "monotonic_ns": at, "monotonic_raw_ns": at + RAW_NS}
        return {"schema": "joulewise.align_thermal.v1", "module": "temperature", "kind": kind, "session": "align-1",
                "seq": 0, "started": stamp(ns - NS // 1000), "finished": stamp(ns), "values": values, "raw": [],
                "error": error}

    def rail_rows(self):
        return [(literal(end + WALL_NS) + ".0", watts[rail], "powermetrics", rail, literal(start + WALL_NS) + ".0",
                 literal(end + WALL_NS) + ".0") for start, end, watts in self.frames for rail in RAILS]

    def files(self):
        """{member: bytes}, as the bundle's writers serialize them."""
        rails = io.StringIO(newline="")
        rails.write(",".join(RAIL_COLUMNS) + "\r\n")
        rails.writelines(",".join(row) + "\r\n" for row in self.rail_rows())
        return {
            "config.json": json.dumps(self.config, indent=2, sort_keys=True).encode(),
            "metadata.json": json.dumps(self.metadata, indent=2, sort_keys=True).encode(),
            "outputs/align_episode.json": json.dumps(self.episode, sort_keys=True).encode(),
            "events.jsonl": "".join(json.dumps(event) + "\n" for event in self.events).encode(),
            "logs/runtime.log": "".join(f"{seconds(ns + WALL_NS):.6f} {message}\n"
                                        for ns, message in self.log).encode(),
            "power_trace.csv": rails.getvalue().encode(),
            "outputs/align_thermal.jsonl": "".join(json.dumps(row, sort_keys=True, allow_nan=False) + "\n"
                                                   for row in self.sidecar).encode()}


class Stream:
    """One span's meter stream: a header, one poll a second of two samples, and a trailer. ``turns`` are the
    legs' ``Times``; the current is higher inside a turn."""

    def __init__(self, start_ns, end_ns, turns=()):
        self.header = {
            "k": "h", "schema": "joulewise.km003c_stream.v1", "status": "streaming", "reason": None,
            "model": "POWER-Z KM003C", "vid": "5fc9", "pid": "0063", "rate_idx": 0, "sps": 2, "poll_s": 1.0,
            "qos": "default", "init_errors": [], "process_id": 4242, "smc_keys": list(SMC_KEYS),
            "smc_units": {"B0AC": "mA", "B0AV": "mV", "PDTR": "W", "PSTR": "W", "PPBR": "W"},
            "start_raw_ns": start_ns + RAW_NS, "start_mono_ns": start_ns, "start_real_ns": start_ns + WALL_NS}
        self.first_sample = start_ns + 2 * NS
        self.polls, self.samples = [], []       # samples: (M ns, microvolts, microamps), in order
        count = (end_ns - self.first_sample) // (STEP_MS * 1_000_000)
        for index in range(count - count % 2):
            at = self.first_sample + index * STEP_MS * 1_000_000
            amps = TURN_MICROAMPS if any(turn.in_turn(at) for turn in turns) else HOLD_MICROAMPS + 1000 * (index % 3)
            self.samples.append((at, HOLD_MICROVOLTS, amps))
            if index % 2:
                received = at + RAW_NS + 1_000_000          # a constant 1 ms after the newest sample
                records = [((STEP_MS * j) % 65536, *self.samples[j][1:]) for j in (index - 1, index)]
                self.polls.append({"tx": received - 500_000, "rx": received, "rt": received - RAW_NS + WALL_NS,
                                   "records": records,
                                   "smc": {"B0AC": 0, "B0AV": 12600, "PDTR": 10.5, "PSTR": 9.75, "PPBR": 0.0}})
        self.errors = []
        self.trailer = {"k": "t", "polls": len(self.polls), "empties": 0, "bad": 0, "usb_errors": 0,
                        "elapsed_s": seconds(end_ns - start_ns), "end_raw_ns": end_ns + RAW_NS, "end_mono_ns": end_ns,
                        "maxrss": 30_000_000, "nvcsw": 10, "nivcsw": 2, "utime_s": 0.5, "stime_s": 0.25,
                        "stop_reason": "stop file"}

    @staticmethod
    def poll_line(poll):
        """The monitor's own format string (``km003c_monitor.py:207-208``)."""
        payload = b"".join(SAMPLE.pack(counter, 0, volts, amps, 0, 0, 0, 0) for counter, volts, amps in poll["records"])
        smc = ",".join(f'"{key}":{json.dumps(value)}' for key, value in poll["smc"].items())
        return ('{"k":"b","tx":%d,"rx":%d,"rt":%d,"n":%d,"p":"%s","smc":{%s}}'
                % (poll["tx"], poll["rx"], poll["rt"], len(poll["records"]), payload.hex(), smc))

    def lines(self):
        lines = [json.dumps(self.header, sort_keys=True), *map(self.poll_line, self.polls), *self.errors]
        if self.trailer is not None:
            lines.append(json.dumps(self.trailer, sort_keys=True))
        return lines

    def payload(self):
        return ("\n".join(self.lines()) + "\n").encode()


def span(kit_id, legs):
    """The bundles and the one stream of a span. ``legs`` maps each leg ID to (quiet span start on M, tokens), in
    the span's order. Returns ({leg ID: Bundle}, Stream)."""
    bundles = {leg_id: Bundle(kit_id, leg_id, quiet, tokens) for leg_id, (quiet, tokens) in legs.items()}
    turns = [bundle.times for bundle in bundles.values()]
    stream = Stream(min(turn.capture_start for turn in turns) - 60 * NS,
                    max(turn.capture_end for turn in turns) + 60 * NS, turns)
    return bundles, stream


class Text:
    """A file the consumer opens as text, held in memory."""

    def __init__(self, text):
        self.text = text

    def open(self, mode="r", *, encoding="utf-8", newline=""):
        return io.StringIO(self.text, newline=newline)


def oracle(bundle, stream, sample_times_ns, *, prefill=256):
    """(support, paths, detail) for the consumer, written from the model and never through the intake: the rail
    bounds, the token and D.4 stamps, the sidecar times, the hold's readings and each sample's exact watts are the
    model's own. ``sample_times_ns`` are the stream's sample times on CLOCK_MONOTONIC_RAW, which only a decoder's
    clock fit can give; a test takes them from the pinned decoder's whole-stream parse."""
    t = bundle.times
    wall = lambda ns: Decimal(ns + WALL_NS).scaleb(-9)                               # noqa: E731
    readings = [row for row in bundle.sidecar if row["kind"] == "reading" and row["error"] is None]
    hold = (t.quiet + WALL_NS, t.quiet + 600 * NS + WALL_NS)
    tokens = [event for event in bundle.events if event["event_type"] == "token"]
    stamps = [Decimal(ns - RAW_NS + WALL_NS).scaleb(-9) for ns in sample_times_ns]
    watts = [format(Decimal(volts * amps).scaleb(-12), "f") for _, volts, amps in stream.samples]
    support = {
        "rail_manifest": list(RAILS),
        "rail_intervals": [[wall(start), wall(end)] for start, end, _ in bundle.frames],
        "sample_period_s": {"pre_turn": {"rail": 1, "dc": Decimal("0.5"), "sidecar": 1}, "rail_edge": 1,
                            "dc_edge": Decimal("0.5")},
        "turn_start_s": wall(t.turn_start),
        "first_token_s": Decimal(repr(tokens[0]["timestamp_s"])),
        "last_token_s": Decimal(repr(tokens[-1]["timestamp_s"])),
        "warmup_stage_raw_s": wall(t.stage), "completion_log_raw_s": wall(t.completion),
        "sampling_started_raw_s": wall(t.capture_start), "clock": {"trace_anchor_s": 0, "raw_anchor_s": 0},
        "sidecar_times": [Fraction(row["finished"]["wall_ns"], NS) for row in readings],
        "meter_times": stamps, "meter_present": True, "meter_clean": True,
        "meter_counts": {"decoded": len(stamps), "bad": 0, "usb_errors": 0}, "host_fan_keys": list(FAN_KEYS),
        "sensors": [{"fan_keys": {key: Fraction(repr(row["values"]["sensors"][key])) for key in FAN_KEYS},
                     **{key: Fraction(repr(row["values"]["sensors"][key])) for key in SENSOR_KEYS}}
                    for row in readings if hold[0] <= row["finished"]["wall_ns"] < hold[1]]}
    rails = ",".join(RAIL_COLUMNS) + "\r\n" + "".join(",".join(row) + "\r\n" for row in bundle.rail_rows())
    points = "epoch_s,watts\n" + "".join(f"{format(stamp, 'f')},{value}\n" for stamp, value in zip(stamps, watts))
    detail = ({"quiet_spans_ns": [[t.quiet + WALL_NS, t.quiet + 600 * NS + WALL_NS]]}, None, None, None,
              {"nominal_prefill_tokens": prefill, "realised_decode_tokens": t.tokens})
    return support, {"power_trace.csv": Text(rails), "dc_points.csv": Text(points)}, detail
