"""Sharp bounds on power swings when the meter and reporting windows differ."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

from joulewise._power_grid import PowerInterval as PowerInterval, as_iterator
from joulewise._power_value import Watts, exact_watts


@dataclass(frozen=True)
class PowerChannel:
    """A disjoint load. Use None if no instantaneous ceiling is established."""

    ceiling_w: Watts | None
    intervals: Iterable[PowerInterval]


@dataclass(frozen=True)
class VarianceExample:
    """One attaining set of window means and its initial energy coordinate.

    before_j sums the parts of the first readings before the span starts.
    This energy determines the cumulative path and is excluded from the span.
    """

    variance_w2: Fraction
    window_means_w: tuple[Fraction, ...]
    before_j: Fraction


@dataclass(frozen=True)
class VarianceBounds:
    """Sharp marginal ranges. Different endpoints can require different paths."""

    start_ns: int
    window_ns: int
    windows: int
    minimum_energy_j: Fraction
    maximum_energy_j: Fraction
    minimum_mean_w: Fraction
    maximum_mean_w: Fraction
    minimum: VarianceExample
    maximum: VarianceExample
    minimum_peak_mean_w: Fraction
    maximum_peak_mean_w: Fraction


_Band = tuple[Fraction, Fraction]
_Point = tuple[Fraction, Fraction]


def _edges(
    name: str, records: Iterator[PowerInterval], ceiling: Fraction | None,
    start: int, width: int, stop: int,
) -> Iterator[_Band]:
    """Possible cumulative watt-nanoseconds at all edges, including both ends."""
    total = Fraction()
    previous = None
    edge = start
    for i, record in enumerate(records, 1):
        where = f"{name} record {i}"
        if edge > stop:
            raise ValueError(f"{where} falls entirely after the requested span")
        if not isinstance(record, PowerInterval):
            raise ValueError(f"{where} must be a PowerInterval")
        a, b = record.start_ns, record.end_ns
        if type(a) is not int or type(b) is not int or a >= b:
            raise ValueError(f"{where} needs strictly increasing integer endpoints")
        if previous is None:
            if not a <= start < b:
                raise ValueError(f"{where} must contain the start of the span")
        elif a != previous:
            raise ValueError(f"{where} must start at {previous} ns")
        power = exact_watts(record.mean_w, where)
        if ceiling is not None and power > ceiling:
            raise ValueError(f"{where} exceeds the instantaneous ceiling")
        energy = power * (b - a)
        if edge == a:
            yield total, total
            edge += width
        if edge <= stop and edge < b:
            # One strict cut is independent of every other cut. A second
            # cut would couple the two choices through the reading's energy.
            if edge < stop and edge + width < b:
                raise ValueError(f"{where} crosses multiple grid edges")
            if ceiling is None:
                lo, hi = Fraction(), energy
            else:
                lo = max(Fraction(), energy - ceiling * (b - edge))
                hi = min(energy, ceiling * (edge - a))
            yield total + lo, total + hi
            edge += width
        total += energy
        previous = b
        if b == edge and edge <= stop:
            yield total, total
            edge += width
    if edge <= stop:
        raise ValueError(f"{name} does not cover the requested span")


def _slope(a: _Point, b: _Point) -> Fraction:
    return (b[1] - a[1]) / (b[0] - a[0])


def _extend(hull: deque[_Point], point: _Point, *, lower: bool) -> None:
    """Keep decreasing slopes for lower limits, increasing ones for upper limits."""
    while len(hull) >= 2:
        a, b = hull[-2], hull[-1]
        old, new = _slope(a, b), _slope(b, point)
        if (old > new if lower else old < new):
            break
        hull.pop()
    hull.append(point)


def _steepest(bands: list[_Band]) -> tuple[Fraction, int, int]:
    """Find the greatest forced mean between any earlier high and later low."""
    hull = deque([(Fraction(), bands[0][1])])
    best = (Fraction(-1), 0, 1)
    for k, (lo, hi) in enumerate(bands[1:], 1):
        x = Fraction(k)
        target = (x, lo)
        # Once the next corner does as well, the first cannot set a new record.
        while len(hull) > 1 and _slope(hull[1], target) >= _slope(hull[0], target):
            hull.popleft()
        rate = _slope(hull[0], target)
        if rate > best[0]:
            best = rate, int(hull[0][0]), k
        _extend(hull, (x, hi), lower=False)
    return best


def _taut(nodes: list[tuple[Fraction, Fraction, Fraction]]) -> Iterator[Fraction]:
    """Interpolate the taut path through vertical bands with fixed ends."""
    origin = nodes[0][0], nodes[0][1]
    lower, upper = deque([origin]), deque([origin])
    corners = [origin]
    for x, a, b in nodes[1:]:
        _extend(lower, (x, a), lower=True)
        _extend(upper, (x, b), lower=False)
        # When no straight continuation fits both limits, the nearer
        # constraint is a corner. The opposite hull has just two vertices.
        while _slope(lower[0], lower[1]) > _slope(upper[0], upper[1]):
            near, far = (lower, upper) if lower[1][0] < upper[1][0] else (upper, lower)
            near.popleft()
            far[0] = near[0]
            corners.append(near[0])
    corners.append((nodes[-1][0], nodes[-1][1]))
    index = 0
    for x, _, _ in nodes:
        while corners[index + 1][0] < x:
            index += 1
        a, b = corners[index], corners[index + 1]
        yield a[1] + (x - a[0]) * _slope(a, b)


def _minimum(bands: list[_Band], rate: Fraction, i: int, k: int) -> list[Fraction]:
    """Cut at a forced run. Look back at all other edges from its midpoint.

    The interval i..k stays straight. In reciprocal distance the remaining
    edges wrap around from the last to the first with fixed ends at k and i.
    The guide derives the change of coordinates and the optimality check.
    """
    twice_height = bands[i][1] + bands[k][0]
    loop = [*range(k, len(bands)), *range(i + 1)]
    nodes = []
    for j in loop:
        gap = 2 * j - i - k
        a, b = ((2 * y - twice_height) / gap for y in bands[j])
        if j in (i, k):
            a = b = rate
        nodes.append((Fraction(-1, gap), min(a, b), max(a, b)))
    path = [bands[i][1] + rate * (j - i) for j in range(len(bands))]
    for j, y in zip(loop, _taut(nodes), strict=True):
        path[j] = (twice_height + y * (2 * j - i - k)) / 2
    return path


def _maximum(bands: list[_Band]) -> list[Fraction]:
    """Maximize over corners. Keep the first edge fixed in each pass."""
    n = len(bands) - 1
    best = Fraction(-1)
    answer: list[Fraction] = []
    for start in bands[0]:
        scores = {start: Fraction()}
        parents = []
        for band in bands[1:]:
            # With both endpoints fixed, maximizing squared differences
            # also maximizes variance. Retain the best predecessor per end.
            step = {b: max((v + (b - a)**2, a) for a, v in scores.items()) for b in band}
            parents.append({b: pair[1] for b, pair in step.items()})
            scores = {b: pair[0] for b, pair in step.items()}
        for end, score in scores.items():
            variance = score / n - ((end - start) / n)**2
            if variance > best:
                best = variance
                answer = [end]
                for previous in reversed(parents):
                    answer.append(previous[answer[-1]])
                answer.reverse()
    return answer


def _example(
    bands: list[_Band], path: list[Fraction], seconds: Fraction, *, minimize: bool,
) -> VarianceExample:
    means = tuple(b - a for a, b in pairwise(path))
    mean = (path[-1] - path[0]) / len(means)
    # The variance gradient at an edge is proportional to the difference
    # of the adjacent powers. At an outer edge substitute the span mean.
    # On a minimum, every feasible move must have nonnegative derivative.
    for (a, b), y, left, right in zip(bands, path, (mean, *means), (*means, mean), strict=True):
        if not a <= y <= b:
            raise ArithmeticError("path outside feasible limits")
        if minimize and ((left > right and y != a) or (left < right and y != b)):
            raise ArithmeticError("path fails minimum variance condition")
    variance = sum((w - mean)**2 for w in means) / len(means)
    return VarianceExample(variance, means, path[0] * seconds)


def bound_power_variance(
    *channels: PowerChannel,
    start_ns: int,
    window_ns: int,
    windows: int,
) -> VarianceBounds:
    """Return sharp marginal bounds on combined equal-window means and variance.

    Supply contiguous exact interval means on a single clock for disjoint
    loads. The first reading must contain start_ns and the last must contain
    the instant just before the end. Each reading may contain at most one
    grid edge strictly inside it, counting the two ends of the span.

    Assume arbitrary nonnegative power independently across loads and
    readings. A finite ceiling limits instantaneous power on its own load.
    Without a ceiling, a reading's entire energy can fall on either side of
    a cut. A sampled maximum or nominal rating does not establish a ceiling.

    The examples are attainable window means, with no probabilities. This
    does not reconstruct faster variation, validate timing or calibration,
    or handle coupled constraints. Peak refers to the largest window mean.
    """
    if not channels:
        raise ValueError("supply at least one power channel")
    if type(start_ns) is not int or type(window_ns) is not int or window_ns <= 0:
        raise ValueError("need integer start_ns and positive integer window_ns")
    if type(windows) is not int or windows < 2:
        raise ValueError("windows must be an integer of at least two")
    stop = start_ns + window_ns * windows
    streams = []
    seen = set()
    for i, channel in enumerate(channels):
        name = f"channel {i}"
        if not isinstance(channel, PowerChannel):
            raise ValueError(f"{name} must be a PowerChannel")
        cap = None if channel.ceiling_w is None else exact_watts(channel.ceiling_w, f"{name} ceiling")
        it = as_iterator(name, channel.intervals)
        if id(it) in seen:
            raise ValueError("channels cannot share an iterator")
        seen.add(id(it))
        streams.append(_edges(name, it, cap, start_ns, window_ns, stop))

    # Energy divided by window duration gives coordinates whose successive
    # differences are the combined window means in watts.
    bands: list[_Band] = []
    for group in zip(*streams, strict=True):
        bands.append((sum(a for a, _ in group) / window_ns, sum(b for _, b in group) / window_ns))
    seconds = Fraction(window_ns, 1_000_000_000)
    least = bands[-1][0] - bands[0][1]
    most = bands[-1][1] - bands[0][0]
    peak, i, k = _steepest(bands)
    low = _example(bands, _minimum(bands, peak, i, k), seconds, minimize=True)
    high = _example(bands, _maximum(bands), seconds, minimize=False)
    if max(low.window_means_w) != peak:
        raise ArithmeticError("path fails minimum peak condition")
    greatest_peak = max(right[1] - left[0] for left, right in pairwise(bands))
    return VarianceBounds(start_ns, window_ns, windows, least * seconds, most * seconds,
                          least / windows, most / windows, low, high, peak, greatest_peak)
