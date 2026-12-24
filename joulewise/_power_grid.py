"""Internal helpers for complete windows of interval means."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fractions import Fraction
from typing import TypeVar

from joulewise._power_value import Watts, exact_watts


@dataclass(frozen=True)
class PowerInterval:
    """Average watts on [start_ns, end_ns) on the common clock."""

    start_ns: int
    end_ns: int
    mean_w: Watts


_Record = TypeVar("_Record")


def as_iterator(channel: str, records: Iterable[_Record]) -> Iterator[_Record]:
    try:
        return iter(records)
    except TypeError as exc:
        raise ValueError(f"{channel} must be iterable") from exc


def interval_means(
    channel: str, intervals: Iterator[PowerInterval], start_ns: int, window_ns: int, windows: int,
) -> Iterator[Fraction]:
    """Require exact tiling of every window. Exhaust this iterator to check the last edge."""
    expected = start_ns
    edge = start_ns + window_ns
    end_ns = start_ns + windows * window_ns
    energy = Fraction(0)  # watt nanoseconds
    for i, record in enumerate(intervals, 1):
        if expected == end_ns:
            raise ValueError(f"{channel} record {i} extends beyond requested end at {end_ns} ns")
        if not isinstance(record, PowerInterval):
            raise ValueError(f"{channel} expected a PowerInterval at record {i}")
        left, right, power = record.start_ns, record.end_ns, record.mean_w
        if type(left) is not int or type(right) is not int or right <= left:
            raise ValueError(f"{channel} needs increasing integer endpoints at record {i}")
        if left != expected:
            raise ValueError(f"{channel} expected record {i} to start at {expected} ns")
        if right > edge:
            raise ValueError(f"{channel} record {i} crosses the window edge at {edge} ns")
        watts = exact_watts(power, f"{channel} record {i}")
        energy += watts * (right - left)
        expected = right
        if right == edge:
            yield energy / window_ns
            energy = Fraction(0)
            edge += window_ns
    if expected != end_ns:
        raise ValueError(f"{channel} stopped at {expected} ns, expected {end_ns} ns")
