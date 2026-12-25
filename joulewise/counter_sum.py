"""Least variation and peak of total power on a shared time grid.

Each cumulative energy counter measures a distinct part of one total.
All limits must apply together. The calculation assumes no further joint
constraints or instantaneous power cap. It does not synchronize clocks.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import pairwise

from ._counter_levels import solve_levels
from .counter_budget import CounterLimits
from .counter_floor import _edge_bands, _observations

__all__ = ["CounterSeries", "CounterSumFloor", "minimum_total_counter_power"]

_Path = tuple[Fraction, ...]


@dataclass(frozen=True, slots=True, init=False)
class CounterSeries:
    """One ordered stream on an explicitly named time base."""

    readings: tuple[CounterLimits, ...]
    clock: str

    def __init__(self, readings: Iterable[CounterLimits], *, clock: str):
        if type(clock) is not str or not clock.strip():
            raise ValueError("clock must identify the common time base")
        rows = tuple(readings)
        _observations(rows)
        object.__setattr__(self, "readings", rows)
        object.__setattr__(self, "clock", clock)


def _check_series(series: tuple[CounterSeries, ...], start: int, stop: int) -> None:
    if len(series) < 2:
        raise ValueError("need at least two counter series")
    scopes = set()
    for i, stream in enumerate(series):
        if type(stream) is not CounterSeries:
            raise ValueError(f"expected a CounterSeries at index {i}")
        if stream.clock != series[0].clock:
            raise ValueError(f"series {i} must use the same clock as series 0")
        rows = stream.readings
        if rows[0].scope in scopes:
            raise ValueError(f"series {i} repeats a scope")
        scopes.add(rows[0].scope)
        if rows[0].at_ns > start or rows[-1].at_ns < stop:
            raise ValueError(f"series {i} must bracket the entire grid")


def _check_vector(values: _Path, length: int) -> None:
    if (type(values) is not tuple or len(values) != length
            or any(type(v) is not Fraction or v < 0 for v in values)):
        raise ArithmeticError("invalid energy vector")


def _check_plateaus(path: _Path, low: _Path, high: _Path, prices: _Path) -> None:
    """Check every feasible prefix decrease and suffix increase at constant height.

    prices[i] is the centered total for the window ending at edge i.
    Moving edges a through b up by one costs prices[a] - prices[b+1].
    A move down has the opposite cost. A feasible path minimizes the
    linear cost if neither kind of move can decrease it.
    """
    first = 0
    while first < len(path):
        last = first
        while last + 1 < len(path) and path[last + 1] == path[first]:
            last += 1
        for i in range(first, last + 1):
            if path[i] == low[i]:
                break
            if prices[i + 1] < prices[first]:
                raise ArithmeticError("a prefix decrease lowers variance")
        for i in range(last, first - 1, -1):
            if path[i] == high[i]:
                break
            if prices[i] < prices[last + 1]:
                raise ArithmeticError("a suffix increase lowers variance")
        first = last + 1


def _verify(
    bands: tuple[tuple[_Path, _Path], ...], n: int, loads: _Path,
    paths: tuple[_Path, ...], span: tuple[int, int],
) -> None:
    """Check the proposed witnesses without invoking the search."""
    _check_vector(loads, n)
    if type(paths) is not tuple or len(paths) != len(bands):
        raise ArithmeticError("expected one path per counter")
    if (type(span) is not tuple or len(span) != 2
            or any(type(i) is not int for i in span) or not 0 <= span[0] < span[1] <= n):
        raise ArithmeticError("invalid peak interval")
    left, right = span
    forced = Fraction()
    total = [Fraction()] * n
    mean = sum(loads) / n
    prices = (Fraction(), *(v - mean for v in loads), Fraction())
    for path, (low, high) in zip(paths, bands, strict=True):
        _check_vector(path, n + 1)
        if any(not lo <= v <= hi for lo, v, hi in zip(low, path, high, strict=True)):
            raise ArithmeticError("counter outside the grid limits")
        for i, (before, after) in enumerate(pairwise(path)):
            if after < before:
                raise ArithmeticError("decreasing counter path")
            total[i] += after - before
        _check_plateaus(path, low, high, prices)
        forced += max(Fraction(), low[right] - high[left])
    if tuple(total) != loads:
        raise ArithmeticError("increments do not add up")
    if forced != (right - left) * max(loads):
        raise ArithmeticError("interval does not certify the peak")


def _history(
    rows: tuple[CounterLimits, ...], path: _Path, start: int, width: int,
) -> _Path:
    """Extend the witness through every observation, including outside the grid."""
    result = []
    level = Fraction()
    n = len(path) - 1
    for row in rows:
        j, offset = divmod(row.at_ns - start, width)
        if j >= 0:
            level = max(level, path[min(j, n)])
        level = max(level, row.low_j)
        next_edge = max(0, j + bool(offset))
        if level > row.high_j or (next_edge <= n and level > path[next_edge]):
            raise ArithmeticError("cannot extend the witness through a reading")
        result.append(level)
    return tuple(result)


@dataclass(frozen=True, slots=True, init=False)
class CounterSumFloor:
    """One joint history attaining both minima.

    counter_j and edge_j have one row per series in input order.
    peak_span is a half-open interval of zero-based window indices.
    Energy forced into that interval certifies the least possible peak.
    """

    series: tuple[CounterSeries, ...]
    start_ns: int
    window_ns: int
    windows: int
    counter_j: tuple[_Path, ...] = field(init=False)
    edge_j: tuple[_Path, ...] = field(init=False)
    window_means_w: _Path = field(init=False)
    minimum_variance_w2: Fraction = field(init=False)
    minimum_peak_mean_w: Fraction = field(init=False)
    peak_span: tuple[int, int] = field(init=False)

    def __init__(
        self, series: Iterable[CounterSeries], *, start_ns: int, window_ns: int, windows: int,
    ):
        if type(start_ns) is not int:
            raise ValueError("start_ns must be an integer")
        if type(window_ns) is not int or window_ns <= 0:
            raise ValueError("window_ns must be a positive integer")
        if type(windows) is not int or windows <= 0:
            raise ValueError("windows must be a positive integer")
        streams = tuple(series)
        _check_series(streams, start_ns, start_ns + windows * window_ns)

        # Keep the search in joules. Project each meter separately, since
        # the sum of feasible edge bands can allow impossible allocations.
        bands = []
        for stream in streams:
            rows = stream.readings
            bounds = _edge_bands(rows, _observations(rows), start_ns, window_ns,
                                 windows, Fraction(1))
            low, high = zip(*bounds, strict=True)
            bands.append((low, high))
        limits = tuple(bands)
        loads, paths, span = solve_levels(limits)
        _verify(limits, windows, loads, paths, span)
        readings = tuple(_history(stream.readings, path, start_ns, window_ns)
                         for stream, path in zip(streams, paths, strict=True))
        seconds = Fraction(window_ns, 1_000_000_000)
        means = tuple(v / seconds for v in loads)
        center = sum(means) / windows
        variance = sum((v - center) ** 2 for v in means) / windows

        object.__setattr__(self, "series", streams)
        object.__setattr__(self, "start_ns", start_ns)
        object.__setattr__(self, "window_ns", window_ns)
        object.__setattr__(self, "windows", windows)
        object.__setattr__(self, "counter_j", readings)
        object.__setattr__(self, "edge_j", paths)
        object.__setattr__(self, "window_means_w", means)
        object.__setattr__(self, "minimum_variance_w2", variance)
        object.__setattr__(self, "minimum_peak_mean_w", max(means))
        object.__setattr__(self, "peak_span", span)


def minimum_total_counter_power(
    series: Iterable[CounterSeries], *, start_ns: int, window_ns: int, windows: int,
) -> CounterSumFloor:
    """Minimize the population variance and peak of summed window means.

    Every series must bracket the grid. Observations may be asynchronous
    on the common clock. The caller must ensure that clocks really agree,
    contributions are disjoint and all cumulative limits hold jointly.
    A zero variance permits constant total means even when the individual
    means change. The returned history is one possibility under the limits.
    """
    return CounterSumFloor(series, start_ns=start_ns, window_ns=window_ns, windows=windows)
