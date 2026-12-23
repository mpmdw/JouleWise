"""Offline sensitivity of a single split in an interval-average power trace.

This module has no role in bundle admission, calibration or published metrics.
See docs/guides/phase_resolution.md for assumptions and a worked example.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field

from joulewise.bundle_read import TracePoint


@dataclass(frozen=True)
class EnergyTransfer:
    """Signed change to the earlier side in joules. The later side loses as much."""

    low_j: float
    high_j: float

    @classmethod
    def _from_amounts(cls, loss: float, gain: float) -> EnergyTransfer:
        # Keep a transfer of zero from being displayed as a decrease.
        return cls(-loss if loss else 0.0, gain or 0.0)

    @property
    def max_abs_j(self) -> float:
        return max(abs(self.low_j), abs(self.high_j))


@dataclass(frozen=True)
class _Cut:
    """Record containing one possible split. At a join both widths are zero."""

    start: float
    split: float
    end: float
    watts: float

    def allowance(self, limit: float) -> float:
        # Both pieces must accommodate the same transfer. Compute this
        # locally, since subtracting large prefix sums can erase it.
        shorter = min(self.split - self.start, self.end - self.split)
        return _product(limit, _product(self.watts, shorter))


@dataclass(frozen=True)
class SplitAudit:
    """Assigned energies of the supplied block and three alternative ranges."""

    total_j: float
    assigned_before_j: float
    assigned_after_j: float
    timing_only: EnergyTransfer
    within_record_only: EnergyTransfer
    joint: EnergyTransfer
    _earliest: _Cut = field(repr=False)
    _latest: _Cut = field(repr=False)

    def fixed_with_relative_limit(self, fraction: float) -> EnergyTransfer:
        """What if instantaneous power stays within ±fraction of its record mean?

        Keep the split fixed and power nonnegative. For example, 0.5 allows
        half to one and a half times the mean. The caller owns this assumption.
        """
        limit = _relative_limit(fraction)
        left = -self.within_record_only.low_j
        right = self.within_record_only.high_j
        # Both portions must accommodate the same transfer, and the donor
        # cannot give more than its assigned energy. Constant power on each
        # side separately attains either extreme.
        amount = _product(limit, min(left, right))
        return EnergyTransfer._from_amounts(min(left, amount), min(right, amount))

    def joint_with_relative_limit(self, fraction: float) -> EnergyTransfer:
        """Allow both the timing band and the same power limit in every record."""
        limit = _relative_limit(fraction)
        if not limit:
            return self.timing_only
        # The minimum is at the earliest split, the maximum at the latest.
        # At each endpoint only its own cut record can shift more energy
        # than constant power would. The donor still cannot go below zero.
        loss = -self.timing_only.low_j + self._earliest.allowance(limit)
        gain = self.timing_only.high_j + self._latest.allowance(limit)
        return EnergyTransfer._from_amounts(min(-self.joint.low_j, loss), min(self.joint.high_j, gain))


def _relative_limit(fraction: float) -> float:
    limit = _number(fraction, "fraction")
    if limit < 0:
        raise ValueError("fraction must be nonnegative")
    return limit


def _number(value: object, field: str) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            x = float(value)
        except OverflowError:
            pass
        else:
            if math.isfinite(x) and x == value:
                return x
    raise ValueError(f"{field} must be a finite, representable number")


def _product(x: float, y: float) -> float:
    value = x * y
    if x and y and value < sys.float_info.min:
        raise ValueError("positive energy is too small for normal floating-point precision")
    return value


def audit_split(
    records: Iterable[TracePoint],
    *,
    split_s: float,
    earliest_s: float | None = None,
    latest_s: float | None = None,
) -> SplitAudit:
    """Check one shared edge of two phases using complete, contiguous records.

    Supply summed gross means and times in seconds on one clock. Each optional
    limit defaults to the split. All three times must lie in the supplied block.
    The assigned energies use constant power in each record, as does a timing
    change alone. The other two ranges allow any nonnegative instantaneous
    power consistent with each exact record mean, at the original split or
    anywhere in the band, respectively. They describe compatible allocations,
    without estimating clock or sensor error.
    """
    mid = _number(split_s, "split_s")
    lo = mid if earliest_s is None else _number(earliest_s, "earliest_s")
    hi = mid if latest_s is None else _number(latest_s, "latest_s")
    cells: list[tuple[float, float, float]] = []
    for i, point in enumerate(records):
        if not isinstance(point, TracePoint):
            raise ValueError(f"record {i} must be a TracePoint")
        start = _number(point.support_start_s, "support_start_s")
        end = _number(point.support_end_s, "support_end_s")
        watts = _number(point.power_w, "power_w")
        if not (start < end and math.isfinite(end - start) and _number(point.t, "t") == end):
            raise ValueError(f"record {i} needs positive finite duration and an end timestamp")
        if watts < 0:
            raise ValueError(f"record {i} has negative power")
        if cells and start != cells[-1][1]:
            previous = cells[-1][1]
            issue = "gap" if start > previous else "overlap or out-of-order record"
            raise ValueError(
                f"record {i} breaks contiguous coverage ({issue}, "
                f"{abs(start - previous)!r} s between {previous!r} and {start!r})"
            )
        cells.append((start, end, watts))

    if not cells or not cells[0][0] <= lo <= mid <= hi <= cells[-1][1]:
        raise ValueError("the ordered split limits must be covered by the records")

    def energy(left: float, right: float) -> float:
        try:
            total = math.fsum(
                _product(watts, min(b, right) - max(a, left))
                for a, b, watts in cells
                if a < right and b > left
            )
        except OverflowError as exc:
            raise ValueError("energy exceeds floating-point range") from exc
        if not math.isfinite(total):
            raise ValueError("energy exceeds floating-point range")
        return total

    def cut(t: float) -> _Cut:
        # At a join all records fall entirely on one side or the other.
        for a, b, watts in cells:
            if a < t < b:
                return _Cut(a, t, b, watts)
        return _Cut(t, t, t, 0.0)

    def transfer(left: float, right: float) -> EnergyTransfer:
        # Integrate the moved portion directly to avoid subtracting large totals.
        return EnergyTransfer._from_amounts(energy(left, mid), energy(mid, right))

    # Cumulative energy cannot decrease. At the earliest possible split all
    # energy of a cut record can lie after it, and at the latest, before it.
    # Each extremum uses the cut record once even if the entire band fits in it.
    early, fixed, late = cut(lo), cut(mid), cut(hi)
    return SplitAudit(
        total_j=energy(cells[0][0], cells[-1][1]),
        assigned_before_j=energy(cells[0][0], mid),
        assigned_after_j=energy(mid, cells[-1][1]),
        timing_only=transfer(lo, hi),
        within_record_only=transfer(fixed.start, fixed.end),
        joint=transfer(early.start, late.end),
        _earliest=early,
        _latest=late,
    )
