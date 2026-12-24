"""Sharp lower bounds on equal-duration mean power from one energy counter.

Assume a nondecreasing counter, jointly valid closed intervals and no
instantaneous power cap. The calculation is offline. It neither aligns
clocks nor establishes the accuracy of a particular instrument.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import accumulate

from .counter_budget import CounterLimits
from .power_bounds import _example, _minimum, _steepest

__all__ = ["CounterFloor", "minimum_counter_power"]


def _observations(rows: tuple[CounterLimits, ...]) -> list[Fraction]:
    """Check the original limits and return their running lower bounds."""
    if len(rows) < 2:
        raise ValueError("need at least two counter readings")
    low = []
    for i, row in enumerate(rows):
        if type(row) is not CounterLimits:
            raise ValueError(f"expected CounterLimits at reading {i}")
        if row.scope != rows[0].scope:
            raise ValueError(f"reading {i} must have the same scope as reading 0")
        if i and row.at_ns <= rows[i - 1].at_ns:
            raise ValueError(f"observation times must strictly increase at reading {i}")
        low.append(max(low[-1], row.low_j) if low else row.low_j)
        if low[i] > row.high_j:
            raise ValueError(f"no nondecreasing counter fits at reading {i}, "
                             "check for a reset or wrap")
    return low


def _observed_grid(rows: tuple[CounterLimits, ...], width: int | None) -> tuple[int, int]:
    """Infer width and count only on a grid with every edge observed."""
    start = rows[0].at_ns
    if width is None:
        width = rows[1].at_ns - start
        for i, row in enumerate(rows):
            if row.at_ns != start + i * width:
                raise ValueError(f"reading {i} must be on a uniform grid")
        return width, len(rows) - 1

    # Never allocate using a window count inferred from two distant times.
    count = 0
    for i, row in enumerate(rows[1:], 1):
        expected = start + (count + 1) * width
        if row.at_ns > expected:
            raise ValueError(f"missing grid edge before reading {i}")
        if row.at_ns == expected:
            count += 1
    if start + count * width != rows[-1].at_ns:
        raise ValueError("last reading must be on the grid")
    return width, count


def _edge_bands(
    rows: tuple[CounterLimits, ...], low: list[Fraction],
    start: int, width: int, windows: int, seconds: Fraction,
) -> list[tuple[Fraction, Fraction]]:
    """Scale cumulative joules so consecutive differences are watts."""
    high = list(accumulate((r.high_j for r in reversed(rows)), min))[::-1]
    bands = []
    i = 0
    for j in range(windows + 1):
        edge = start + j * width
        # The last reading at or before this edge sets its running low.
        # The first at or after sets its remaining high. Never round times.
        while rows[i].at_ns < edge:
            i += 1
        left = i if rows[i].at_ns == edge else i - 1
        bands.append((low[left] / seconds, high[i] / seconds))
    return bands


def _solve(
    bands: list[tuple[Fraction, Fraction]], seconds: Fraction,
) -> tuple[tuple[Fraction, ...], tuple[Fraction, ...], Fraction, Fraction]:
    """Apply the interval solver to two or more tightened edge bands.

    Both limits are nondecreasing. Adjacent bands can overlap. Handle
    a common intersection here so the shared hull always has a strictly
    positive forced span. Even a single window gives two distinct ends.
    """
    if bands[-1][0] <= bands[0][1]:
        peak = Fraction()
        path = [bands[-1][0]] * len(bands)
    else:
        peak, a, b = _steepest(bands)
        if peak <= 0 or a >= b or bands[b][0] - bands[a][1] != peak * (b - a):
            raise ArithmeticError("no interval certifies the proposed peak")
        path = _minimum(bands, peak, a, b)

    example = _example(bands, path, seconds, minimize=True)
    if min(example.window_means_w) < 0 or max(example.window_means_w) != peak:
        raise ArithmeticError("inconsistent counter increments or peak")
    edges = tuple(y * seconds for y in path)
    return edges, example.window_means_w, example.variance_w2, peak


@dataclass(frozen=True, slots=True, init=False)
class CounterFloor:
    """One attaining history. Other histories can have different means.

    counter_j follows every original observation in order. edge_j gives
    the counter at each requested edge, including both ends. Replacing
    fields solves again on the stored grid unless a new grid is supplied.
    """

    readings: tuple[CounterLimits, ...]
    start_ns: int
    window_ns: int
    windows: int
    counter_j: tuple[Fraction, ...] = field(init=False)
    edge_j: tuple[Fraction, ...] = field(init=False)
    window_means_w: tuple[Fraction, ...] = field(init=False)
    minimum_variance_w2: Fraction = field(init=False)
    minimum_peak_mean_w: Fraction = field(init=False)

    def __init__(
        self, readings: Iterable[CounterLimits], *, start_ns: int | None = None,
        window_ns: int | None = None, windows: int | None = None,
    ):
        if window_ns is not None and (type(window_ns) is not int or window_ns <= 0):
            raise ValueError("window_ns must be a positive integer")
        if start_ns is not None or windows is not None:
            if (type(start_ns) is not int or type(windows) is not int
                    or windows <= 0 or window_ns is None):
                raise ValueError("supply integer start_ns, positive window_ns "
                                 "and positive integer windows together")

        rows = tuple(readings)
        low = _observations(rows)
        if start_ns is None:
            start_ns = rows[0].at_ns
            window_ns, windows = _observed_grid(rows, window_ns)
        assert window_ns is not None and windows is not None
        if start_ns < rows[0].at_ns or start_ns + windows * window_ns > rows[-1].at_ns:
            raise ValueError("readings must bracket the entire grid")

        seconds = Fraction(window_ns, 1_000_000_000)
        bands = _edge_bands(rows, low, start_ns, window_ns, windows, seconds)
        edges, means, variance, peak = _solve(bands, seconds)

        # Before the first edge follow the running lower limit. From
        # each edge on, also respect the most recent solved edge value.
        for i, row in enumerate(rows):
            j = (row.at_ns - start_ns) // window_ns
            if j >= 0:
                low[i] = max(low[i], edges[min(j, windows)])
            if not row.low_j <= low[i] <= row.high_j:
                raise ArithmeticError("counter outside a reading interval")

        object.__setattr__(self, "readings", rows)
        object.__setattr__(self, "start_ns", start_ns)
        object.__setattr__(self, "window_ns", window_ns)
        object.__setattr__(self, "windows", windows)
        object.__setattr__(self, "counter_j", tuple(low))
        object.__setattr__(self, "edge_j", edges)
        object.__setattr__(self, "window_means_w", means)
        object.__setattr__(self, "minimum_variance_w2", variance)
        object.__setattr__(self, "minimum_peak_mean_w", peak)


def minimum_counter_power(
    readings: Iterable[CounterLimits], *, start_ns: int | None = None,
    window_ns: int | None = None, windows: int | None = None,
) -> CounterFloor:
    """Find the least population variance and least peak of window means.

    Supply ordered cumulative energy limits on one boundary and clock.
    By default all readings are equally spaced edges. With window_ns
    alone, supply readings at every edge from the first to the last and
    optionally inside each window. With all three grid arguments, edges
    can fall between observations. Readings must bracket the grid.

    All observations apply, even outside the grid. A zero variance allows
    equal window means. Power may still change within a window. The minima
    are exact under the limits, without a cap on instantaneous power.
    """
    return CounterFloor(readings, start_ns=start_ns, window_ns=window_ns, windows=windows)
