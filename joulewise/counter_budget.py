"""Bound unexplained energy across one unwrapped cumulative counter.

All reading and budget intervals must hold jointly. This offline calculation
does not infer the source of an excess, verify a meter or authenticate a log.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

from ._power_value import Reading, nonnegative

__all__ = ["CounterLimits", "EnergyBudget", "EnergySpan", "Allocation",
           "CounterAudit", "audit_counter_budget"]


def _stamp(value: int) -> None:
    if type(value) is not int:
        raise ValueError("times must be integer nanoseconds on one clock")


def _scope(value: str) -> None:
    if type(value) is not str or not value.strip():
        raise ValueError("scope must name a meter boundary and clock")


@dataclass(frozen=True, slots=True, init=False)
class CounterLimits:
    """Closed limits on true cumulative energy at one instant."""

    at_ns: int
    low_j: Fraction
    high_j: Fraction
    scope: str

    def __init__(self, at_ns: int, low_j: Reading, high_j: Reading, *, scope: str):
        _stamp(at_ns)
        _scope(scope)
        lo = nonnegative(low_j, "counter low", "joules")
        hi = nonnegative(high_j, "counter high", "joules")
        if lo > hi:
            raise ValueError("reversed counter limits")
        object.__setattr__(self, "at_ns", at_ns)
        object.__setattr__(self, "low_j", lo)
        object.__setattr__(self, "high_j", hi)
        object.__setattr__(self, "scope", scope)


@dataclass(frozen=True, slots=True, init=False)
class EnergyBudget:
    """Closed limits on declared energy in one gap. None removes the upper limit."""

    start_ns: int
    end_ns: int
    low_j: Fraction
    high_j: Fraction | None
    scope: str

    def __init__(self, start_ns: int, end_ns: int, low_j: Reading,
                 high_j: Reading | None, *, scope: str):
        _stamp(start_ns)
        _stamp(end_ns)
        _scope(scope)
        if start_ns >= end_ns:
            raise ValueError("a budget must cover a positive duration")
        lo = nonnegative(low_j, "budget low", "joules")
        hi = None if high_j is None else nonnegative(high_j, "budget high", "joules")
        if hi is not None and lo > hi:
            raise ValueError("reversed budget limits")
        object.__setattr__(self, "start_ns", start_ns)
        object.__setattr__(self, "end_ns", end_ns)
        object.__setattr__(self, "low_j", lo)
        object.__setattr__(self, "high_j", hi)
        object.__setattr__(self, "scope", scope)


@dataclass(frozen=True, slots=True)
class EnergySpan:
    """A discrepancy proved by the two endpoints and intervening budgets."""

    start_ns: int
    end_ns: int
    energy_j: Fraction

    def __post_init__(self) -> None:
        _stamp(self.start_ns)
        _stamp(self.end_ns)
        amount = nonnegative(self.energy_j, "span", "joules")
        if self.start_ns >= self.end_ns or not amount:
            raise ValueError("a discrepancy needs positive duration and energy")
        object.__setattr__(self, "energy_j", amount)


@dataclass(frozen=True, slots=True)
class Allocation:
    """One possible history, aligned with the input readings and gaps."""

    counter_j: tuple[Fraction, ...]
    declared_j: tuple[Fraction, ...]

    def __post_init__(self) -> None:
        path, work = self.counter_j, self.declared_j
        if (type(path) is not tuple or type(work) is not tuple or len(path) < 2
                or len(work) != len(path) - 1):
            raise ValueError("need two or more readings and one declaration per gap in tuples")
        for series in (path, work):
            if any(type(v) is not Fraction or v < 0 for v in series):
                raise ValueError("allocation values must be nonnegative fractions")
        for i, amount in enumerate(work):
            if amount > path[i + 1] - path[i]:
                raise ValueError(f"declaration exceeds the rise in gap {i}")

    @property
    def extra_j(self) -> Fraction:
        """Total increment after subtracting this allocation's declared work."""
        return self.counter_j[-1] - self.counter_j[0] - sum(self.declared_j)


@dataclass(frozen=True, slots=True)
class CounterAudit:
    """Result record returned by audit_counter_budget.

    Check under first. If nonempty, both extremes are absent and any
    over spans diagnose conflicting limits only. Direct construction
    does not run the audit.
    """

    readings: tuple[CounterLimits, ...]
    budgets: tuple[EnergyBudget, ...]
    over: tuple[EnergySpan, ...]
    under: tuple[EnergySpan, ...]
    minimum: Allocation | None
    maximum: Allocation | None


def _excess(times: Sequence[int], low: Sequence[Fraction], high: Sequence[Fraction],
            caps: Iterable[Fraction | None]) -> tuple[tuple[EnergySpan, ...], list[Fraction]]:
    """Propagate the highest reachable reading. Pay only forced excess."""
    reach = [high[0]]
    spans: list[EnergySpan] = []
    start = times[0]
    for i, cap in enumerate(caps, 1):
        if cap is None or reach[-1] + cap >= high[i]:
            # The high endpoint binds. Spare allowance cannot pass it.
            start = times[i]
            reach.append(high[i])
        else:
            value = reach[-1] + cap
            if value < low[i]:
                amount = low[i] - value
                if spans and spans[-1].start_ns == start:
                    amount += spans.pop().energy_j
                spans.append(EnergySpan(start, times[i], amount))
                value = low[i]
                if value == high[i]:
                    # An exact reading also pins the start of the next span.
                    start = times[i]
            reach.append(value)
    return tuple(spans), reach


def audit_counter_budget(readings: Iterable[CounterLimits],
                         budgets: Iterable[EnergyBudget]) -> CounterAudit:
    """Find the least and most nonnegative extra energy compatible with all limits.

    One budget must cover each successive pair of readings in input order.
    Each increment is declared energy plus an unknown nonnegative amount.
    Under spans rule out the model. In that case even a nonempty over
    list cannot establish extra energy. Otherwise over spans prove the
    minimum extra energy. Spans within each list have disjoint interiors.
    """
    rows, gaps = tuple(readings), tuple(budgets)
    if len(rows) < 2 or len(gaps) != len(rows) - 1:
        raise ValueError("need at least two counter readings and one budget per gap")
    for i, row in enumerate(rows):
        if type(row) is not CounterLimits:
            raise ValueError(f"expected CounterLimits at reading {i}")
    floor = rows[0].low_j
    for i, gap in enumerate(gaps):
        if type(gap) is not EnergyBudget:
            raise ValueError(f"expected EnergyBudget at gap {i}")
        left, right = rows[i], rows[i + 1]
        if not left.scope == right.scope == gap.scope:
            raise ValueError(f"gap {i} and its readings must share one scope")
        if (gap.start_ns, gap.end_ns) != (left.at_ns, right.at_ns):
            raise ValueError(f"gap {i} must match consecutive readings in time order")
        if right.high_j < floor:
            raise ValueError(f"no nondecreasing counter fits at reading {i + 1}, "
                             "check for a reset or wrap")
        floor = max(floor, right.low_j)

    times = [r.at_ns for r in rows]
    low, high = [r.low_j for r in rows], [r.high_j for r in rows]
    need = tuple(g.low_j for g in gaps)
    over, reach = _excess(times, low, high, (g.high_j for g in gaps))
    # A required rise in the counter is a cap on the rise of its negative.
    under, _ = _excess(times, [-v for v in high], [-v for v in low], (-v for v in need))
    if under:
        return CounterAudit(rows, gaps, over, under, None, None)

    # Lower earlier readings where necessary to leave room for later minima.
    # Each changed gap ends up at its minimum, so this adds no excess.
    for i in reversed(range(len(gaps))):
        reach[i] = min(reach[i], reach[i + 1] - need[i])
    declared = []
    for i, gap in enumerate(gaps):
        delta = reach[i + 1] - reach[i]
        declared.append(delta if gap.high_j is None else min(delta, gap.high_j))
    least = Allocation(tuple(reach), tuple(declared))

    # Start as low as possible and end as high as possible.
    path = [low[0]]
    for i, n in enumerate(need, 1):
        path.append(max(low[i], path[-1] + n))
    path[-1] = high[-1]
    most = Allocation(tuple(path), need)
    return CounterAudit(rows, gaps, over, under, least, most)
