"""Offline timing diagnostics for windows of a parsed KM003C recording.

Counts expected timestamps on the fitted grid, including at the edges.
No physical averaging width, power interpolation, or energy is assumed.
Use audit_transport separately to check whether the fit is plausible.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Iterable
from itertools import pairwise

from joulewise.external import km003c_parse as meter


def _first_slot(fit: meter.Fit, step: int, boundary: int) -> int:
    """First grid index with a rounded host timestamp >= boundary.

    Negative indices extend the grid before the first retained sample.
    Compare using the parser's rounding even at exact nanosecond ties.
    """
    lo, hi = -1, 1
    while fit.host_ns(lo * step) >= boundary:
        lo *= 2
    while fit.host_ns(hi * step) < boundary:
        hi *= 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if fit.host_ns(mid * step) < boundary:
            lo = mid
        else:
            hi = mid
    return hi


def _max_gap(times: list[int], start: int, stop: int) -> int:
    if not times:
        return stop - start
    edges = max(times[0] - start, stop - times[-1])
    return max(edges, max((b - a for a, b in pairwise(times)), default=0))


def _finite(value) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _paired(values: dict) -> bool:
    voltage = values.get("B0AV")
    return _finite(values.get("B0AC")) and _finite(voltage) and voltage > 0


def _validate(stream: meter.Stream) -> None:
    fit = stream.fit
    if not stream.present or fit is None:
        raise ValueError("need a recorded meter stream with a clock fit")
    step = stream.samples.step_ms
    if type(step) is not int or step not in meter.STEP_MS.values():
        raise ValueError("unsupported device step")
    if (not _finite(fit.a_ns) or not 0 <= fit.a_ns < 2**63
            or not _finite(fit.b_ns_per_ms) or not 1 <= fit.b_ns_per_ms * step < 2**63):
        raise ValueError("invalid clock fit")

    # Adjacent *unobserved* ticks must stay distinct too. Allow a conservative
    # 16 binary64 spacings at the signed clock limit for counter conversion,
    # multiplication, addition and rounding of both endpoints. At a crossing
    # each clock operand is below 2**64 in magnitude. This resolution floor
    # (32,768 ns) is well below the shortest nominal period (1,000,000 ns).
    if fit.b_ns_per_ms * step < 16 * math.ulp(float(2**63)):
        raise ValueError("insufficient clock precision for the fitted grid")

    dev, host = stream.samples.dev_ms, stream.host_ns
    if not len(dev) == len(host) == len(stream.watts) or dev[0] != 0:
        raise ValueError("inconsistent sample vectors")
    # A strictly increasing fitted time also implies increasing counters.
    previous_host = -1
    for counter, t in zip(dev, host):
        if (type(counter) is not int or not 0 <= counter < 2**63
                or counter % step or type(t) is not int or t <= previous_host
                or fit.host_ns(counter) != t):
            raise ValueError("samples must follow one increasing fitted device grid")
        previous_host = t
    polls = stream.poll_ns
    if (len(polls) != len(stream.smc) or any(not isinstance(row, dict) for row in stream.smc)
            or any(type(t) is not int or t < 0 for t in polls)
            or any(a >= b for a, b in pairwise(polls))):
        raise ValueError("need one sensor record per increasing poll timestamp")


def audit_windows(stream: meter.Stream, windows: Iterable[tuple[int, int]]) -> list[dict]:
    """Run audit_window for each supplied pair, checking the stream once."""
    _validate(stream)
    return [_audit(stream, start, stop) for start, stop in windows]


def audit_window(stream: meter.Stream, start_ns: int, stop_ns: int) -> dict:
    """Describe a half-open CLOCK_MONOTONIC_RAW window, in nanoseconds.

    Compare actual timestamps to an uninterrupted device grid, anchored at
    the first retained sample and mapped by the same fit. Missing slots are
    conditional on that grid continuing through the requested interval.
    Absolute clock offset, true acquisition bounds and meter response remain
    unknown. Run once for each target and once for each baseline.

    Battery pairs count polls with numeric current and positive voltage.
    Repeated polls need not be independent battery updates. Both maximum gaps
    include the distance to either boundary, or the full window if empty.
    No threshold, hardware profile or acceptance decision is applied.
    """
    _validate(stream)
    return _audit(stream, start_ns, stop_ns)


def _audit(stream: meter.Stream, start_ns: int, stop_ns: int) -> dict:
    if (type(start_ns) is not int or type(stop_ns) is not int
            or not 0 <= start_ns < stop_ns < 2**63):
        raise ValueError("need increasing nonnegative signed 64-bit nanoseconds")
    fit, step = stream.fit, stream.samples.step_ms
    dev, host, polls = stream.samples.dev_ms, stream.host_ns, stream.poll_ns
    first = _first_slot(fit, step, start_ns)
    end = _first_slot(fit, step, stop_ns)
    i, j = bisect_left(host, start_ns), bisect_left(host, stop_ns)
    count = j - i
    missing = end - first - count
    leading = trailing = interior = None
    if count:
        leading = dev[i] // step - first
        trailing = end - 1 - dev[j - 1] // step
        interior = missing - leading - trailing

    p, q = bisect_left(polls, start_ns), bisect_left(polls, stop_ns)
    pairs = [polls[k] for k in range(p, q) if _paired(stream.smc[k])]
    cautions = []
    if not count:
        cautions.append("no_samples")
    if missing:
        cautions.append("missing_slots")
    if not pairs:
        cautions.append("battery_unread")
    elif len(pairs) != q - p:
        cautions.append("battery_partial")
    return {
        "start_ns": start_ns, "stop_ns": stop_ns,
        "expected_slots": end - first, "samples": count,
        "missing_slots": missing, "leading_missing": leading,
        "interior_missing": interior, "trailing_missing": trailing,
        "max_sample_gap_ns": _max_gap(host[i:j], start_ns, stop_ns),
        "polls": q - p, "battery_pairs": len(pairs),
        "max_battery_gap_ns": _max_gap(pairs, start_ns, stop_ns),
        "cautions": cautions,
    }
