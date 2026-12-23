"""Offline time variance of simultaneous, non-overlapping power channels.

Only complete interval means on an identical time grid are admissible.
The caller establishes clock alignment, electrical boundaries and sensor
response. Nothing here estimates those properties or changes a run bundle.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from joulewise.bundle_read import TracePoint


@dataclass(frozen=True)
class PowerScale:
    """Population variance over time at one averaging scale."""

    windows: int
    shortest_s: float
    longest_s: float
    peak_mean_w: float
    variance_w2: float


@dataclass(frozen=True)
class PowerVariance:
    """The channel variances and twice the sum of covariances use native windows."""

    duration_s: float
    energy_j: float
    mean_w: float
    native: PowerScale
    grouped: PowerScale
    channel_variances_w2: tuple[float, ...]
    covariance_term_w2: float
    upper_variance_w2: float | None


def _number(value: object, field: str) -> Fraction:
    if type(value) is int or (type(value) is float and math.isfinite(value)):
        return Fraction(value)
    raise ValueError(f"{field} must be a finite int or float")


def _result(value: Fraction) -> float:
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("power statistic overflows float range") from exc
    if value and result == 0:
        raise ValueError("power statistic underflows float range")
    return result


def _interval(point: TracePoint) -> tuple[Fraction, Fraction, Fraction]:
    if not isinstance(point, TracePoint):
        raise ValueError("channels must contain TracePoint records")
    start = _number(point.support_start_s, "support start")
    end = _number(point.support_end_s, "support end")
    if start >= end or _number(point.t, "timestamp") != end:
        raise ValueError("each interval needs positive duration and an end timestamp")
    watts = _number(point.power_w, "power")
    if watts < 0:
        raise ValueError("power must be nonnegative")
    return start, end, watts


def audit_power_variance(
    *channels: Iterable[TracePoint],
    group_size: int = 1,
    ceiling_w: float | None = None,
) -> PowerVariance:
    """Compare native power variation against merging consecutive records.

    Accept one or more aligned streams in watts on a common clock in seconds.
    Each group contains exactly group_size records. No cropping, interpolation
    or partial groups. The reported durations describe the actual time grid.

    For exact interval means, native variance is the minimum compatible
    instantaneous variance. An independently justified limit on *total*
    instantaneous power M gives an upper bound mean * (M - mean). With no
    limit a positive mean admits unbounded variance. Results round to float.
    """
    if not channels or type(group_size) is not int or group_size < 1:
        raise ValueError("supply channels and a positive integer group_size")
    limit = _number(ceiling_w, "ceiling") if ceiling_w is not None else None

    # Inputs are binary rationals. Keep energy and second moments exact so
    # even large common offsets cannot erase a smaller channel's variation.
    energies = [Fraction(0)] * len(channels)
    second_moments = [Fraction(0)] * len(channels)
    total_time = system_second_moment = peak = Fraction(0)
    grouped: list[tuple[Fraction, Fraction]] = []
    group_time = group_energy = Fraction(0)
    previous = None
    flat_groups = True
    count = 0
    for count, row in enumerate(zip(*channels, strict=True), start=1):
        intervals = [_interval(point) for point in row]
        start, end, _ = intervals[0]
        width = end - start
        if previous is None:
            shortest = longest = width
        elif previous != start:
            raise ValueError(f"gap or overlap at record {count}")
        previous = end
        shortest = min(shortest, width)
        longest = max(longest, width)

        total_w = Fraction(0)
        for index, (left, right, watts) in enumerate(intervals):
            if left != start or right != end:
                raise ValueError(f"misaligned channel {index} at record {count}")
            energies[index] += width * watts
            second_moments[index] += width * watts * watts
            total_w += watts
        if limit is not None and total_w > limit:
            raise ValueError(f"total interval mean exceeds ceiling at record {count}")
        peak = max(peak, total_w)
        total_time += width
        system_second_moment += width * total_w * total_w
        if group_size > 1:
            if not group_time:
                first_w = total_w
            elif total_w != first_w:
                flat_groups = False
            group_time += width
            group_energy += width * total_w
            if count % group_size == 0:
                grouped.append((group_time, group_energy))
                group_time = group_energy = Fraction(0)

    if count < 2 * group_size or count % group_size:
        raise ValueError("need at least two complete groups with no remainder")

    energy = sum(energies)
    mean = energy / total_time
    variance = system_second_moment / total_time - mean**2
    individual = tuple(s / total_time - (e / total_time)**2 for s, e in zip(second_moments, energies))
    # Nonnegative power with zero time mean must be zero almost everywhere.
    upper = mean * (limit - mean) if limit is not None else None
    if not mean:
        upper = Fraction(0)
    native = PowerScale(count, _result(shortest), _result(longest), _result(peak), _result(variance))
    coarse = native
    if grouped:
        # Sum centered contributions. Exact summation across arbitrary group
        # denominators would grow an increasingly large common denominator.
        widths = [dt for dt, _ in grouped]
        # Averages cannot increase time variance. Preserve exact equality
        # for flat groups and bound last-bit rounding on other inputs.
        grouped_variance = native.variance_w2
        if not flat_groups:
            terms = ((e - mean * dt)**2 / (dt * total_time) for dt, e in grouped)
            try:
                grouped_variance = min(native.variance_w2, math.fsum(map(_result, terms)))
            except OverflowError as exc:
                raise ValueError("grouped variance overflows float range") from exc
        coarse = PowerScale(
            len(grouped), _result(min(widths)), _result(max(widths)),
            _result(max(e / dt for dt, e in grouped)),
            grouped_variance,
        )
    return PowerVariance(
        _result(total_time), _result(energy), _result(mean), native, coarse,
        tuple(map(_result, individual)), _result(variance - sum(individual)),
        None if upper is None else _result(upper),
    )
