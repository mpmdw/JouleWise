"""N1 projection of the existing powermetrics clock map."""

from __future__ import annotations

from datetime import datetime, timedelta
import math
import mmap
from pathlib import Path
import re
import statistics

from joulewise.adapters.n1_timing import PhaseReference
from joulewise.adapters.powermetrics import (
    PowermetricsTelemetryAdapter,
    anchor_records_from_powermetrics,
    parse_powermetrics_records,
)
from joulewise.uncertainty_evidence import (
    ACTIVE_CAPTURE_ANCHOR_METHOD,
    NativeAnchorRecord,
    resolve_clock_evidence_deriver,
)
from joulewise.validation import finite_float


_TIMING_KEYS = (b"elapsed_ns", b"timestamp", b"is_delta")
_POWER_KEYS = (b"cpu_power", b"gpu_power", b"ane_power")
_ENERGY_KEYS = (b"cpu_energy", b"gpu_energy", b"ane_energy")
_ANCHOR_KEYS = _TIMING_KEYS + _POWER_KEYS + _ENERGY_KEYS
_ANCHOR_FIELDS = re.compile(
    rb"(?m)^([ \t]*)<key>(" + b"|".join(_ANCHOR_KEYS) + rb")</key>\s*"
    rb"(?:<(integer|real|date)>([^<]+)</\3>|<(true|false)\s*/>)"
)
_PROCESSOR = re.compile(rb"(?m)^([ \t]*)<key>processor</key>\s*<dict>")
_EPOCH = datetime.fromisoformat("1970-01-01T00:00:00+00:00")


def _anchor_fields(stream, start, end):
    processor = min(_PROCESSOR.finditer(stream, start, end), key=lambda match: len(match[1]), default=None)
    if processor is None:
        raise ValueError("missing powermetrics processor dictionary")
    root_pad = processor[1]
    stop = stream.find(b"\n" + root_pad + b"</dict>", processor.end(), end)
    if stop == -1:
        raise ValueError("unclosed powermetrics processor dictionary")

    fields = {}
    rails = {}
    for match in _ANCHOR_FIELDS.finditer(stream, start, end):
        pad, key, _, value, flag = match.groups()
        if key in _TIMING_KEYS and pad == root_pad:
            if key in fields:
                raise ValueError("duplicate powermetrics timing field")
            fields[key] = value or flag
        elif key not in _TIMING_KEYS and processor.end() < match.start() < stop:
            rails.setdefault(pad, {}).setdefault(key, []).append(value)
    if not rails:
        raise ValueError("invalid powermetrics rail field depth")
    for key, values in rails[min(rails, key=len)].items():
        if len(values) != 1:
            raise ValueError("duplicate powermetrics rail field")
        fields[key] = values[0]
    if fields.keys() != set(_ANCHOR_KEYS):
        raise ValueError("missing powermetrics anchor field")
    return fields


def _anchor_prefix(path, boundaries):
    """Read only clock-map scalars from older frames, without decoding their plists."""
    if not boundaries:
        return []
    records = []
    with path.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as stream:
        start = 0
        for end in boundaries:
            fields = _anchor_fields(stream, start, end)
            elapsed = int(fields[b"elapsed_ns"])
            date = datetime.fromisoformat(fields[b"timestamp"].decode("ascii").replace("Z", "+00:00"))
            timestamp_ns = (date - _EPOCH) // timedelta(microseconds=1) * 1000
            records.append(NativeAnchorRecord(
                elapsed_s=elapsed / 1e9, native_timestamp_s=timestamp_ns / 1e9,
                power_w=math.fsum(float(fields[key]) for key in _POWER_KEYS) / 1000,
                energy_j=math.fsum(int(fields[key]) for key in _ENERGY_KEYS) / 1000,
                is_delta=fields[b"is_delta"] == b"true", elapsed_ns=elapsed,
                native_timestamp_ns=timestamp_ns,
            ))
            start = end + 1
    return records


def _span_observed_origin(observed_origin: Path, observed: float) -> float:
    # All runs in the span share the earliest successful sampler readiness.
    try:
        with observed_origin.open("x") as handle:
            handle.write(f"{observed:.9f}\n")
    except FileExistsError:
        return finite_float(float(observed_origin.read_text()), "N1 observed origin")
    return observed


def phase_reference(sampler, observed_origin: Path) -> PhaseReference:
    """Project a sampler grid from complete live timing records before the request."""
    first = sampler._first_parse_stamp
    path = sampler._capture_path
    if first is None or path is None or sampler._pre_spawn_stamp is None:
        raise ValueError("N1 sampler has no completed first record")
    observed = _span_observed_origin(observed_origin, first.epoch_s)

    records = sampler._pre_idle_records[-8:]
    prefix_count = 0
    try:
        count = sampler._advance_stream_cursor(path)
        prefix_count = max(0, count - 16)
        data = sampler._read_completed_stream_frames(path, start=prefix_count, count=count - prefix_count)
        records = parse_powermetrics_records(data)
    except (OSError, ValueError):
        tail_available = False
    else:
        tail_available = len(records) == count - prefix_count
    if not records or any(record.elapsed_ns <= 0 for record in records[-8:]):
        raise ValueError("N1 has no usable sampler record widths")
    period = statistics.median(record.elapsed_ns / 1e9 for record in records[-8:])
    fallback = PhaseReference(observed, period, "first_observed_record", None, None)
    if not tail_available:
        return fallback
    try:
        native = _anchor_prefix(path, sampler._stream_frame_boundaries[:prefix_count])
    except (OSError, ValueError, TypeError):
        return fallback
    native.extend(anchor_records_from_powermetrics(records))
    now = sampler._clock.stamp()
    evidence, point = resolve_clock_evidence_deriver(ACTIVE_CAPTURE_ANCHOR_METHOD)(
        stamps={
            "pre_spawn": sampler._pre_spawn_stamp, "first_parse": first,
            "sampling_started": now, "sampling_stopped": now, "post_parse": now,
        },
        records=native,
    )
    if point is None:
        return fallback
    clock = evidence["clock_anchor"]
    relative_end = sum(record.elapsed_ns for record in native[1:]) / 1e9
    return PhaseReference(
        point + relative_end, period, "projected_sampler_map",
        clock["admissible_lower_epoch_s"] + relative_end,
        clock["admissible_upper_epoch_s"] + relative_end,
    )


class N1PowermetricsAdapter(PowermetricsTelemetryAdapter):
    """Capture the N1 grid at measured-session handoff, before the start marker."""

    def __init__(self, clock, observed_origin: Path):
        super().__init__(clock)
        self.observed_origin = observed_origin
        self.reference: PhaseReference | None = None

    def start_sampling(self, config, context=None):
        result = super().start_sampling(config, context)
        if result.ok:
            if self._admission_sampling_start_requested:
                if self._first_parse_stamp is not None:
                    _span_observed_origin(self.observed_origin, self._first_parse_stamp.epoch_s)
            else:
                self.reference = phase_reference(self, self.observed_origin)
        return result
