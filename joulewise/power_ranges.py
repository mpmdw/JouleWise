"""Conditional bounds for two disjoint inputs with uncertain window means.

Each range must cover its own window's possible mean. The caller establishes
common duration, coverage and comparability of the two lists. The calculation
assumes all endpoint choices, interior points and pairings are possible.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

from joulewise._power_value import Watts, exact_watts
from joulewise.power_variance import _over_counts


@dataclass(frozen=True)
class PowerRange:
    """Closed lower and upper bounds in watts on one complete window mean."""

    low_w: Watts
    high_w: Watts


@dataclass(frozen=True)
class UnpairedRangeBounds:
    """Inclusive extrema over pairings and power choices for both channels.

    Each pair is ordered (minimum, maximum).
    Variance is the population variance over the equal-duration windows.
    Different extrema may require different choices. Intermediate values
    need not be attainable.
    """

    windows: int
    window_ns: int
    mean_w: tuple[Fraction, Fraction]
    variance_w2: tuple[Fraction, Fraction]
    peak_mean_w: tuple[Fraction, Fraction]
    threshold_w: Fraction | None
    windows_over: tuple[int, int] | None

    @property
    def energy_j(self) -> tuple[Fraction, Fraction]:
        seconds = Fraction(self.windows * self.window_ns, 1_000_000_000)
        return self.mean_w[0] * seconds, self.mean_w[1] * seconds


def _stream(values: Iterable[PowerRange], label: str) -> Iterator[PowerRange]:
    try:
        return iter(values)
    except TypeError as exc:
        raise ValueError(f"{label} must be iterable") from exc


def _ordered(values: Iterator[PowerRange], label: str) -> tuple[list[Fraction], list[Fraction]]:
    spans = []
    for i, record in enumerate(values, 1):
        if not isinstance(record, PowerRange):
            raise ValueError(f"{label} needs a PowerRange at position {i}")
        lo = exact_watts(record.low_w, f"{label} lower endpoint {i}")
        hi = exact_watts(record.high_w, f"{label} upper endpoint {i}")
        if hi < lo:
            raise ValueError(f"{label} upper endpoint below lower at position {i}")
        spans.append((lo, hi))
    spans.sort()
    lower = [lo for lo, _ in spans]
    upper = [hi for _, hi in spans]
    if any(x > y for x, y in pairwise(upper)):
        raise ValueError(f"{label} has strictly nested ranges")
    return lower, upper


def _minimum_variance(spans: list[tuple[Fraction, Fraction]]) -> Fraction:
    # At the optimum every value is the common center clipped to its
    # range. Between consecutive endpoints the center equals the mean
    # of the endpoints still pinning a value. A shared point gives zero.
    count = len(spans)
    total = sum(lo for lo, _ in spans)
    events = [(lo, -1) for lo, _ in spans] + [(hi, 1) for _, hi in spans]
    for edge, change in sorted(events):
        if total <= count * edge:
            center = total / count
            deviations = (min(hi, max(lo, center)) - center for lo, hi in spans)
            return sum(d*d for d in deviations) / len(spans)
        count += change
        total += edge * change
    raise AssertionError("a minimizing center lies between the outer endpoints")


def _maximum_variance(spans: list[tuple[Fraction, Fraction]]) -> Fraction:
    # Both endpoints are nondecreasing. A sorted maximizer chooses lower
    # endpoints below the mean, upper endpoints above it. Try every split.
    n = len(spans)
    total = sum(hi for _, hi in spans)
    squares = sum(hi**2 for _, hi in spans)
    best = n * squares - total**2
    for lo, hi in spans:
        total += lo - hi
        squares += lo**2 - hi**2
        best = max(best, n * squares - total**2)
    return best / n**2


def bound_unpaired_ranges(
    first: Iterable[PowerRange],
    second: Iterable[PowerRange],
    *,
    window_ns: int,
    threshold_w: Watts | None = None,
) -> UnpairedRangeBounds:
    """Bound sums over two lists with arbitrary pairing and bounded readings.

    Each list must sort by both endpoints at once. Overlap and ties are
    allowed. A range strictly inside another on both sides is refused.
    Every start, duration and range must be justified separately. No
    physical coverage, clock alignment or error allowance is inferred.

    Results preserve exact input values, including binary float values.
    Decimal exponents must be between -10000 and 10000 inclusive.
    windows_over uses strict greater-than and counts complete windows.
    """
    if type(window_ns) is not int or window_ns <= 0:
        raise ValueError("window_ns must be a positive integer")
    threshold = None if threshold_w is None else exact_watts(threshold_w, "threshold")
    a = _stream(first, "first")
    b = _stream(second, "second")
    if a is b:
        raise ValueError("channels cannot share one iterator")
    al, ah = _ordered(a, "first")
    bl, bh = _ordered(b, "second")
    n = len(al)
    if n < 2 or n != len(bl):
        raise ValueError("need two equal lists of at least two window ranges")

    # Sorting any feasible realization on each channel preserves its
    # membership in the ordered ranges. For the realized values, opposite
    # ranks minimize variance. Equal ranks maximize it.
    opposite = [(al[i]+bl[-1-i], ah[i]+bh[-1-i]) for i in range(n)]
    equal = [(al[i]+bl[i], ah[i]+bh[i]) for i in range(n)]
    hits = None
    if threshold is not None:
        hits = _over_counts(al, bl, threshold)[0], _over_counts(ah, bh, threshold)[1]
    return UnpairedRangeBounds(
        windows=n,
        window_ns=window_ns,
        mean_w=((sum(al)+sum(bl))/n, (sum(ah)+sum(bh))/n),
        variance_w2=(_minimum_variance(opposite), _maximum_variance(equal)),
        peak_mean_w=(max(lo for lo, _ in opposite), equal[-1][1]),
        threshold_w=threshold,
        windows_over=hits,
    )
