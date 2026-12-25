"""Exact load search for separate cumulative counters on a common grid."""

from fractions import Fraction
from heapq import heapify, heappop, heapreplace
from itertools import accumulate, chain

__all__ = ["solve_levels"]

_Row = tuple[Fraction, ...]
_Band = tuple[_Row, _Row]
_Bands = tuple[_Band, ...]
_Span = tuple[int, int]


class _Schedule:
    """Allocate energy in order of the next binding lower limit."""

    def __init__(self, bands: _Bands) -> None:
        self.bands = bands
        self.value = [low[0] for low, _ in bands]
        self.due = [0] * len(bands)

    def _deadline(self, i: int) -> int:
        # Each cursor crosses each edge at most once. len(low) means
        # additional energy on this meter never becomes mandatory.
        low, _ = self.bands[i]
        while self.due[i] < len(low) and low[self.due[i]] <= self.value[i]:
            self.due[i] += 1
        return self.due[i]

    def fill(self, edge: int, room: Fraction) -> tuple[Fraction, int]:
        """Return unused capacity and the latest deadline served."""
        ready = [(self._deadline(i), i) for i, (_, high) in enumerate(self.bands)
                 if self.value[i] < high[edge]]
        heapify(ready)
        last = len(self.bands[0][0])
        while room and ready:
            last, i = ready[0]
            low, high = self.bands[i]
            limit = high[edge]
            if last < len(low):
                limit = min(limit, low[last])
            goal = min(limit, self.value[i] + room)
            if goal <= self.value[i]:
                raise ArithmeticError("counter allocation made no progress")
            room -= goal - self.value[i]
            self.value[i] = goal
            if goal == high[edge]:
                heappop(ready)
            elif room:
                heapreplace(ready, (self._deadline(i), i))
        return room, last


def _overloads(bands: _Bands, mean: Fraction) -> list[_Span]:
    """Find disjoint runs whose forced energy exceeds capacity at the mean."""
    n = len(bands[0][0]) - 1
    schedule = _Schedule(bands)
    latest = [n + 1] * (n + 1)
    missed = [False] * (n + 1)
    for edge in range(1, n + 1):
        spare, last = schedule.fill(edge, mean)
        if not spare:
            latest[edge] = last
        for i, (low, _) in enumerate(bands):
            if schedule.value[i] < low[edge]:
                missed[edge] = True
                schedule.value[i] = low[edge]

    # Trace each miss back to the last window with spare capacity or
    # a later deadline. All energy served or missed since then is trapped.
    runs = []
    end = n
    while end:
        if not missed[end]:
            end -= 1
            continue
        start = end
        while start and latest[start] <= end:
            start -= 1
        if not 0 < end - start < n:
            raise ArithmeticError("invalid overload interval")
        runs.append((start, end))
        end = start
    runs.reverse()
    return runs


def _mandatory(bands: _Bands, start: int, end: int) -> _Bands:
    """Keep only the energy forced into windows [start, end)."""
    fixed = []
    for low, high in bands:
        first, last = high[start], low[end]
        if first < last:
            fixed.append((tuple(max(first, v) for v in low[start:end + 1]),
                          tuple(min(last, v) for v in high[start:end + 1])))
    return tuple(fixed)


def _remove(band: _Band, runs: list[_Span]) -> _Band:
    """Join each run's endpoints and subtract its forced energy thereafter."""
    low, high = band
    left, right = [], []
    removed = Fraction()
    at = 0
    for start, end in runs:
        left.extend(v - removed for v in low[at:start])
        right.extend(v - removed for v in high[at:start + 1])
        removed += max(Fraction(), low[end] - high[start])
        left.append(low[end] - removed)
        at = end + 1
    left.extend(v - removed for v in low[at:])
    right.extend(v - removed for v in high[at:])
    return tuple(left), tuple(right)


def _flatten(bands: _Bands, n: int) -> _Row:
    """Minimize squared loads with both endpoint readings fixed per meter."""
    out = [Fraction()] * n
    pending = [(bands, tuple(range(n)))]
    while pending:
        part, windows = pending.pop()
        total = sum((low[-1] - low[0] for low, _ in part), Fraction())
        if not total:
            continue
        mean = total / len(windows)
        runs = _overloads(part, mean)
        if not runs:
            for i in windows:
                out[i] = mean
            continue

        # Each run can be solved alone. The remaining windows must stay
        # together because a meter's allowance can span several gaps.
        rest = []
        at = 0
        for start, end in runs:
            if not at <= start < end <= len(windows) or (at and start == at):
                raise ArithmeticError("invalid overload split")
            rest.extend(windows[at:start])
            pending.append((_mandatory(part, start, end), windows[start:end]))
            at = end
        rest.extend(windows[at:])
        if not rest:
            raise ArithmeticError("overload split left no other windows")
        pending.append((tuple(_remove(band, runs) for band in part), tuple(rest)))
    return tuple(out)


def _balance(least: _Row, most: _Row) -> Fraction:
    """Smallest level equal to the mean after clipping to the two profiles."""
    if max(least) <= min(most):
        return max(least)
    # Sum of clipped loads minus n times the level is piecewise linear.
    # At each breakpoint one clipped term leaves or enters the fixed sum.
    fixed = sum(least, Fraction())
    count = len(least)
    events = [(v, -1) for v in least] + [(v, 1) for v in most]
    events.sort()
    for value, change in events:
        if count <= 0:
            raise ArithmeticError("invalid counter balance slope")
        if fixed <= count * value:
            return fixed / count
        fixed += change * value
        count += change
    raise ArithmeticError("no balancing level for counter loads")


def _assign(bands: _Bands, loads: _Row) -> tuple[_Row, ...]:
    """Start with the smallest total that can meet all future lower limits."""
    prefix = accumulate(loads, initial=Fraction())
    start = max(sum(low[j] for low, _ in bands) - gain for j, gain in enumerate(prefix))
    schedule = _Schedule(bands)
    paths: list[list[Fraction]] = [[] for _ in bands]
    extra = start - sum(schedule.value)
    for edge, gain in enumerate(chain((extra,), loads)):
        spare, _ = schedule.fill(edge, gain)
        if spare:
            raise ArithmeticError("counter load exceeds available energy")
        for i, (low, _) in enumerate(bands):
            if schedule.value[i] < low[edge]:
                raise ArithmeticError("counter allocation missed a lower limit")
            paths[i].append(schedule.value[i])
    return tuple(map(tuple, paths))


def solve_levels(bands: _Bands) -> tuple[_Row, tuple[_Row, ...], _Span]:
    """Return total increments, one path per meter and a tight peak span.

    Each input pair holds tightened lower and upper readings at every
    edge in joules. All windows have equal duration. The chosen profile
    minimizes both population variance and peak of the summed increments.
    """
    n = len(bands[0][0]) - 1
    least = _flatten(_mandatory(bands, 0, n), n)
    # Requiring every available joule to land on the grid fixes the
    # other pair of endpoints. Neither profile pools the meters' limits.
    full = tuple((low[:-1] + high[-1:], low[:1] + high[1:]) for low, high in bands)
    most = _flatten(full, n)
    if any(a > b for a, b in zip(least, most, strict=True)):
        raise ArithmeticError("inconsistent counter load profiles")
    mean = _balance(least, most)
    loads = tuple(min(max(mean, a), b) for a, b in zip(least, most, strict=True))
    if sum(loads) != n * mean:
        raise ArithmeticError("counter loads do not balance")

    # A constant result can hide a shorter interval forcing the peak.
    peak = max(least)
    start = least.index(peak)
    end = start + 1
    while end < n and least[end] == peak:
        end += 1
    return loads, _assign(bands, loads), (start, end)
