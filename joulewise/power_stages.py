"""Partition variation in simultaneous power into visits and configurations."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from joulewise._power_grid import PowerInterval, as_iterator, interval_means


@dataclass(frozen=True)
class PowerStage:
    """A visit starts where the previous visit ended. The end is exclusive."""

    label: str
    end_ns: int


@dataclass(frozen=True)
class PowerSummary:
    """Population statistics for equal-duration means of combined power."""

    windows: int
    mean_w: Fraction
    variance_w2: Fraction
    peak_mean_w: Fraction
    energy_j: Fraction


@dataclass(frozen=True)
class ConfigurationSummary(PowerSummary):
    """Pool all windows assigned this label across one or more visits."""

    label: str


@dataclass(frozen=True)
class VisitSummary(PowerSummary):
    """One contiguous span in the supplied schedule."""

    label: str
    start_ns: int
    end_ns: int


@dataclass(frozen=True)
class StageVariance:
    """The last three terms sum exactly to total.variance_w2."""

    total: PowerSummary
    visits: tuple[VisitSummary, ...]
    configurations: tuple[ConfigurationSummary, ...]
    within_visit_w2: Fraction
    between_visits_w2: Fraction  # Differences among visit means within labels.
    between_configurations_w2: Fraction


@dataclass
class _Totals:
    windows: int = 0
    watts: Fraction = Fraction()
    squares: Fraction = Fraction()
    peak: Fraction = Fraction()

    def add(self, value: Fraction) -> None:
        self.windows += 1
        self.watts += value
        self.squares += value**2
        self.peak = max(self.peak, value)

    def combine(self, other: _Totals) -> None:
        self.windows += other.windows
        self.watts += other.watts
        self.squares += other.squares
        self.peak = max(self.peak, other.peak)

    def summary(self, seconds: Fraction) -> PowerSummary:
        mean = self.watts / self.windows
        return PowerSummary(self.windows, mean, self.squares / self.windows - mean**2,
                            self.peak, self.watts * seconds)


def _schedule(stages: Iterable[PowerStage], start_ns: int, window_ns: int) -> tuple[PowerStage, ...]:
    plan = []
    previous = start_ns
    for stage in as_iterator("stages", stages):
        if not isinstance(stage, PowerStage):
            raise ValueError("each stage must be a PowerStage")
        label, end = stage.label, stage.end_ns
        if type(label) is not str or not label or label != label.strip():
            raise ValueError("each label must be a nonempty string without surrounding whitespace")
        if type(end) is not int or end <= previous or (end - previous) % window_ns:
            raise ValueError("each end_ns must be a strictly increasing integer grid edge")
        plan.append(PowerStage(label, end))
        previous = end
    if len(plan) < 2:
        raise ValueError("need at least two visits")
    return tuple(plan)


def summarize_power_stages(
    *channels: Iterable[PowerInterval],
    start_ns: int,
    window_ns: int,
    stages: Iterable[PowerStage],
) -> StageVariance:
    """Describe a complete schedule with a fixed, disjoint set of loads.

    Each channel must exactly tile every window in order, from start_ns to the
    end of the last stage. No readings can straddle an edge, and no timestamps
    or missing loads are inferred. Inputs use the same units and types as
    compare_power_windows. Sum simultaneous channel means before taking moments.

    Each stage is one visit, even when the previous label is identical.
    Configurations appear in order of first visit. Weight by windows, not by
    visits. One-window visits give zero within-visit variance by construction.
    This calculation establishes neither service equivalence nor causality.
    """
    if not channels:
        raise ValueError("supply at least one channel")
    if type(start_ns) is not int or type(window_ns) is not int or window_ns <= 0:
        raise ValueError("need integer start_ns and positive integer window_ns")
    plan = _schedule(stages, start_ns, window_ns)
    count = (plan[-1].end_ns - start_ns) // window_ns
    streams = [as_iterator(f"channel {i}", c) for i, c in enumerate(channels)]
    if len({id(it) for it in streams}) != len(streams):
        raise ValueError("channels cannot share an iterator")
    means = [interval_means(f"channel {i}", it, start_ns, window_ns, count)
             for i, it in enumerate(streams)]

    seconds = Fraction(window_ns, 1_000_000_000)
    total = _Totals()
    current = _Totals()
    pooled: dict[str, _Totals] = {}
    visits: list[VisitSummary] = []
    left = edge = start_ns
    # Exhaust every stream, including the validation after its final yield.
    for row in zip(*means, strict=True):
        current.add(sum(row, Fraction()))
        edge += window_ns
        stage = plan[len(visits)]
        if edge == stage.end_ns:
            total.combine(current)
            pooled.setdefault(stage.label, _Totals()).combine(current)
            summary = current.summary(seconds)
            visits.append(VisitSummary(**vars(summary), label=stage.label, start_ns=left, end_ns=edge))
            current = _Totals()
            left = edge

    overall = total.summary(seconds)
    configurations = {k: ConfigurationSummary(**vars(v.summary(seconds)), label=k)
                      for k, v in pooled.items()}
    within = sum(v.windows * v.variance_w2 for v in visits) / count
    repeated = sum(v.windows * (v.mean_w - configurations[v.label].mean_w)**2 for v in visits) / count
    between = sum(c.windows * (c.mean_w - overall.mean_w)**2 for c in configurations.values()) / count
    return StageVariance(overall, tuple(visits), tuple(configurations.values()), within, repeated, between)
