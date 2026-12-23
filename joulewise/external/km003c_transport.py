"""Offline checks for KM003C reply capacity and clock-fit interpretation.

Use a Stream from km003c_parse. No device access, changes to the fit or
admission decisions. Even an empty list of cautions cannot establish
sensor bandwidth, physical accuracy, clock precision or complete capture.
"""

from __future__ import annotations

import math

from joulewise.external import km003c_parse as meter


def poll_margin(sps: int, poll_s: float) -> float:
    """Unused slots per reply at nominal cadence, ignoring repeats and stalls."""
    if type(sps) is not int or sps not in (1000 // ms for ms in meter.STEP_MS.values()):
        raise ValueError("unsupported samples per second")
    if type(poll_s) not in (int, float) or poll_s <= 0:
        raise ValueError("poll_s must be a positive number")
    try:
        arrivals = sps * float(poll_s)
    except OverflowError as exc:
        raise ValueError("poll interval out of range") from exc
    if not math.isfinite(arrivals):
        raise ValueError("poll interval out of range")
    return meter.RESPONSE_CAP - arrivals


def audit_transport(
    stream: meter.Stream, *, max_abs_rate_ppm: float | None = None
) -> dict:
    """Compare nominal production with reply capacity on the host clock.

    Count all valid replies including empty ones. A full reply may carry
    repeats. A long gap may be followed by catch-up. Neither proves loss.
    RX spacing uses receipt times directly, independent of the fitted rate.
    If supplied, max_abs_rate_ppm is an independent limit on the absolute
    fitted rate error relative to nominal. No tolerance is assumed by default.
    The parser sorts replies and can ignore a truncated last line. This
    diagnostic does not validate the original file or authenticate a run.
    """
    if max_abs_rate_ppm is not None and (
        type(max_abs_rate_ppm) not in (int, float)
        or not 0 <= max_abs_rate_ppm < math.inf
    ):
        raise ValueError("rate limit must be finite and nonnegative")
    if not stream.present or not stream.batches:
        raise ValueError("need a recorded stream with meter samples")
    samples = stream.samples
    sps = stream.header.get("sps")
    margin = poll_margin(sps, stream.header.get("poll_s"))
    if samples.step_ms * sps != 1000:
        raise ValueError("sample rate differs from the device step")
    cap = meter.RESPONSE_CAP
    first = previous = longest = None
    full = 0
    for batch in stream.batches:
        n, tx, rx = (batch.get(key) for key in ("n", "tx", "rx"))
        if type(n) is not int or not 0 <= n <= cap:
            raise ValueError("invalid reply count")
        payload = batch.get("p")
        if type(payload) is not str or len(bytes.fromhex(payload)) != n * meter.SAMPLE.size:
            raise ValueError("reply count differs from payload size")
        if type(tx) is not int or type(rx) is not int or not 0 <= tx <= rx:
            raise ValueError("invalid poll timestamps")
        if previous is None:
            first = rx
        else:
            if tx < previous or rx <= previous:
                raise ValueError("overlapping or non-increasing polls")
            longest = max(longest or 0, rx - previous)
        previous = rx
        full += n == cap

    polls = len(stream.batches)
    span = previous - first
    capacity_ns = cap * samples.step_ms * 1_000_000
    gaps = meter.drops(samples)
    fit = stream.fit
    cautions = []
    if margin < 0:
        cautions.append("configured_over_capacity")
    elif margin == 0:
        cautions.append("no_configured_margin")
    if span > (polls - 1) * capacity_ns:
        cautions.append("mean_spacing_over_capacity")
    if longest is not None and longest > capacity_ns:
        cautions.append("long_gap")
    if full:
        cautions.append("full_reply")
    if fit is None:
        cautions.append("no_clock_fit")
    else:
        if not fit.stats["filtered"]:
            cautions.append("unfiltered_clock_fit")
        ppm = fit.stats["clock_rate_ppm"]
        if not math.isfinite(ppm) or ppm <= -1_000_000:
            cautions.append("invalid_clock_rate")
        elif max_abs_rate_ppm is not None and abs(ppm) > max_abs_rate_ppm:
            cautions.append("clock_rate_outside_limit")
    if stream.errors:
        cautions.append("protocol_errors")
    if samples.duplicates:
        cautions.append("duplicates")
    if gaps["dropped"] or gaps["irregular_gaps"]:
        cautions.append("sample_gaps")
    if stream.trailer is None:
        cautions.append("missing_trailer")
    return {
        "sps": sps,
        "polls": polls,
        "configured_spare_samples": margin,
        "full_replies": full,
        "mean_rx_gap_ms": span / (polls - 1) / 1e6 if polls > 1 else None,
        "max_rx_gap_ms": longest / 1e6 if longest is not None else None,
        "max_abs_rate_ppm": max_abs_rate_ppm,
        "clock_rate_ppm": fit.stats["clock_rate_ppm"] if fit else None,
        "duplicates": samples.duplicates,
        **gaps,
        "cautions": cautions,
    }
