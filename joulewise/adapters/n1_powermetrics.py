"""N1 projection of the existing powermetrics clock map."""

from __future__ import annotations

import math
from pathlib import Path
import statistics

from joulewise.adapters.n1_timing import PhaseReference
from joulewise.adapters.powermetrics import (
    PowermetricsTelemetryAdapter,
    anchor_records_from_powermetrics,
    parse_powermetrics_records,
)
from joulewise.schemas import BenchmarkConfig
from joulewise.uncertainty_evidence import (
    ACTIVE_CAPTURE_ANCHOR_METHOD,
    resolve_clock_evidence_deriver,
)
from joulewise.validation import finite_float


def phase_reference(sampler, config: BenchmarkConfig, observed_origin: Path) -> PhaseReference:
    """Project a sampler grid from complete live timing records before the request."""
    first = sampler._first_parse_stamp
    path = sampler._capture_path
    if first is None or path is None or sampler._pre_spawn_stamp is None:
        raise ValueError("N1 sampler has no completed first record")
    observed = first.epoch_s
    # A span runs one sampler per member. The dispatcher supplies a single
    # sidecar path so all fallback rows use the same first observation.
    try:
        with observed_origin.open("x") as handle:
            handle.write(f"{observed:.9f}\n")
    except FileExistsError:
        observed = finite_float(float(observed_origin.read_text()), "N1 observed origin")

    period = sampler._interval_ms(config) / 1000
    try:
        count = sampler._advance_stream_cursor(path)
        data = sampler._read_completed_stream_frames(path, start=0, count=count)
        records = parse_powermetrics_records(data)
    except (OSError, ValueError):
        return PhaseReference(observed, period, "first_observed_record", None, None)
    if len(records) >= 8:
        period = statistics.median(record.elapsed_ns / 1e9 for record in records[-8:])
    if period <= 0:
        raise ValueError("N1 sampler reported a non-positive period")
    now = sampler._clock.stamp()
    evidence, point = resolve_clock_evidence_deriver(ACTIVE_CAPTURE_ANCHOR_METHOD)(
        stamps={
            "pre_spawn": sampler._pre_spawn_stamp, "first_parse": first,
            "sampling_started": now, "sampling_stopped": now, "post_parse": now,
        },
        records=anchor_records_from_powermetrics(records),
    )
    if point is None:
        return PhaseReference(observed, period, "first_observed_record", None, None)
    clock = evidence["clock_anchor"]
    relative_end = math.fsum(record.elapsed_ns / 1e9 for record in records[1:])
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
        if result.ok and not self._admission_sampling_start_requested:
            self.reference = phase_reference(self, config, self.observed_origin)
        return result
