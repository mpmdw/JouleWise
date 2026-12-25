"""Partition simultaneous power by visit and configuration, and reweight service slots."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction

from joulewise._power_grid import PowerInterval, as_iterator, interval_means
from joulewise._power_value import Reading, nonnegative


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


@dataclass(frozen=True)
class PowerMix:
    """Power over equal windows and energy per assigned request in a chosen mix."""

    mean_slot_s: Fraction
    energy_per_slot_j: Fraction
    mean_w: Fraction
    within_slot_w2: Fraction
    between_slots_w2: Fraction

    @property
    def variance_w2(self) -> Fraction:
        """Include differences between slot means, even for repeated labels."""
        return self.within_slot_w2 + self.between_slots_w2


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


def _snapshot_visit(slot: VisitSummary) -> VisitSummary:
    if not isinstance(slot, VisitSummary):
        raise ValueError("each slot must be a VisitSummary")
    # Read the input fields once. Validate and use exactly those same values.
    return VisitSummary(slot.windows, slot.mean_w, slot.variance_w2, slot.peak_mean_w,
                        slot.energy_j, slot.label, slot.start_ns, slot.end_ns)


def _slot_width(slot: VisitSummary) -> int:
    if type(slot.label) is not str or not slot.label or slot.label != slot.label.strip():
        raise ValueError("each slot needs a nonempty label without surrounding whitespace")
    n = slot.windows
    if (type(n) is not int or n < 1 or type(slot.start_ns) is not int
            or type(slot.end_ns) is not int or slot.end_ns <= slot.start_ns):
        raise ValueError("each slot needs positive windows and increasing integer times")
    duration = slot.end_ns - slot.start_ns
    if duration % n:
        raise ValueError("slot windows must span a whole number of nanoseconds")
    values = (slot.mean_w, slot.variance_w2, slot.peak_mean_w, slot.energy_j)
    if not all(type(x) is Fraction and x >= 0 for x in values):
        raise ValueError("use exact nonnegative summaries from summarize_power_stages")
    if slot.mean_w * duration != slot.energy_j * 1_000_000_000:
        raise ValueError("energy must agree with the slot mean and length")
    # One window attains the peak. At fixed sum the other windows have the
    # least spread when equal, and the most when filled to the peak in turn.
    total = n * slot.mean_w
    peak = slot.peak_mean_w
    if not slot.mean_w <= peak <= total:
        raise ValueError("inconsistent slot peak")
    low = peak**2 + (total - peak)**2 / max(1, n - 1)
    full, rest = divmod(total, peak) if peak else (0, Fraction())
    high = full * peak**2 + rest**2
    if not low <= n * (slot.variance_w2 + slot.mean_w**2) <= high:
        raise ValueError("inconsistent slot variance")
    return duration // n


def summarize_power_mix(
    visits: Iterable[VisitSummary], *, requests: Mapping[str, Reading],
) -> PowerMix:
    """Reweight complete service slots from summarize_power_stages.

    Each label's relative request count is split equally among its recorded
    visits. Joules average over requests. Watts and variance average over time.
    Supply one allocation at a time, including idle tails and failed slots.
    Every slot must use the same equipment boundary and averaging width.
    This calculation assumes that changing the mix leaves each slot unchanged.
    """
    slots = tuple(_snapshot_visit(slot) for slot in as_iterator("visits", visits))
    if not slots:
        raise ValueError("supply at least one visit")
    if len({_slot_width(slot) for slot in slots}) != 1:
        raise ValueError("all visits must share one averaging window width")
    if not isinstance(requests, Mapping):
        raise ValueError("requests must map labels to nonnegative weights")
    repeats = Counter(v.label for v in slots)
    weights = dict(requests)
    if any(type(k) is not str for k in weights) or repeats.keys() != weights.keys():
        raise ValueError("requests must name exactly the recorded labels")
    counts = {k: nonnegative(w, f"weight for {k!r}", "requests") for k, w in weights.items()}
    assigned = sum(counts.values())
    if not assigned:
        raise ValueError("at least one request weight must be positive")

    share = {k: counts[k] / n for k, n in repeats.items()}
    times = [share[v.label] * (v.end_ns - v.start_ns) for v in slots]
    total_ns = sum(times)

    def over_time(values: Iterable[Fraction]) -> Fraction:
        return sum(t * x for t, x in zip(times, values, strict=True)) / total_ns

    seconds = total_ns / assigned / 1_000_000_000
    mean = over_time(v.mean_w for v in slots)
    within = over_time(v.variance_w2 for v in slots)
    between = over_time((v.mean_w - mean)**2 for v in slots)
    return PowerMix(seconds, mean * seconds, mean, within, between)
