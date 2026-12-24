"""Compare two measurements of one load on a declared, common time grid.

This offline diagnostic accepts interval averages only. It cannot establish
clock alignment, sensor response, electrical boundaries or reference accuracy.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from joulewise._power_grid import PowerInterval as PowerInterval, as_iterator, interval_means


@dataclass(frozen=True)
class WindowComparison:
    """All differences are meter minus reference."""

    start_ns: int
    end_ns: int
    meter_w: Fraction
    reference_w: Fraction

    @property
    def meter_j(self) -> Fraction:
        return self.meter_w * (self.end_ns - self.start_ns) / 1_000_000_000

    @property
    def reference_j(self) -> Fraction:
        return self.reference_w * (self.end_ns - self.start_ns) / 1_000_000_000

    @property
    def difference_w(self) -> Fraction:
        return self.meter_w - self.reference_w

    @property
    def difference_j(self) -> Fraction:
        return self.meter_j - self.reference_j

    @property
    def relative_difference(self) -> Fraction | None:
        """Signed fraction of reference power. Undefined at zero reference."""
        return self.difference_w / self.reference_w if self.reference_w else None


@dataclass(frozen=True)
class PowerComparison:
    """Agreement at one scale, with population variances over equal-width windows."""

    windows: tuple[WindowComparison, ...]
    meter_j: Fraction
    reference_j: Fraction
    meter_variance_w2: Fraction
    reference_variance_w2: Fraction
    mean_squared_difference_w2: Fraction

    @property
    def energy_difference_j(self) -> Fraction:
        return self.meter_j - self.reference_j

    @property
    def energy_fraction(self) -> Fraction | None:
        """Signed energy difference divided by the reference total, if nonzero."""
        return self.energy_difference_j / self.reference_j if self.reference_j else None

    @property
    def mean_difference_w(self) -> Fraction:
        elapsed_ns = self.windows[-1].end_ns - self.windows[0].start_ns
        return self.energy_difference_j * 1_000_000_000 / elapsed_ns

    @property
    def paired_difference_variance_w2(self) -> Fraction:
        """How much the paired differences vary after removing their mean."""
        return self.mean_squared_difference_w2 - self.mean_difference_w**2

    @property
    def variance_difference_w2(self) -> Fraction:
        return self.meter_variance_w2 - self.reference_variance_w2

    @property
    def variance_ratio(self) -> Fraction | None:
        """Meter variance divided by reference variance, if the latter is positive."""
        if self.reference_variance_w2 <= 0:
            return None
        return self.meter_variance_w2 / self.reference_variance_w2

    @property
    def lowest(self) -> WindowComparison:
        """First window with the smallest signed difference."""
        return min(self.windows, key=lambda window: window.difference_w)

    @property
    def highest(self) -> WindowComparison:
        """First window with the largest signed difference."""
        return max(self.windows, key=lambda window: window.difference_w)

    @property
    def worst_window(self) -> WindowComparison:
        """First window with the largest absolute difference."""
        return max(self.windows, key=lambda window: abs(window.difference_w))


def compare_power_windows(
    *,
    meter: Iterable[PowerInterval],
    reference: Iterable[PowerInterval],
    start_ns: int,
    window_ns: int,
    windows: int,
) -> PowerComparison:
    """Compare simultaneous readings of the same physical quantity.

    Both streams must exactly tile the requested span in time order. Their
    native intervals may differ. No interval may cross a comparison edge.
    Use a separate call and fresh iterables for each time scale.

    Inputs use built-in integers for nanoseconds and counts, and finite
    nonnegative int, float, Decimal or Fraction for watts. Decimal exponents
    must be between -10000 and 10000 inclusive. Use Decimal on
    original decimal readings to avoid binary rounding. Results are exact
    fractions of the supplied numbers. Only window means are compared.
    No clock alignment, uncertainty or tolerance is inferred.
    """
    if type(start_ns) is not int:
        raise ValueError("start_ns must be an integer")
    if type(window_ns) is not int or window_ns <= 0:
        raise ValueError("window_ns must be a positive integer")
    if type(windows) is not int or windows < 2:
        raise ValueError("need at least two complete windows")
    meter_stream = as_iterator("meter", meter)
    reference_stream = as_iterator("reference", reference)
    if meter_stream is reference_stream:
        raise ValueError("meter and reference cannot share one iterator")
    pairs = []
    measured = interval_means("meter", meter_stream, start_ns, window_ns, windows)
    baseline = interval_means("reference", reference_stream, start_ns, window_ns, windows)
    for indicated, ref in zip(measured, baseline, strict=True):
        pairs.append(WindowComparison(start_ns, start_ns + window_ns, indicated, ref))
        start_ns += window_ns

    meter_sum = sum(p.meter_w for p in pairs)
    reference_sum = sum(p.reference_w for p in pairs)
    seconds = Fraction(window_ns, 1_000_000_000)
    return PowerComparison(
        windows=tuple(pairs),
        meter_j=meter_sum * seconds,
        reference_j=reference_sum * seconds,
        meter_variance_w2=sum(p.meter_w**2 for p in pairs) / windows - (meter_sum / windows)**2,
        reference_variance_w2=sum(p.reference_w**2 for p in pairs) / windows - (reference_sum / windows)**2,
        mean_squared_difference_w2=sum(p.difference_w**2 for p in pairs) / windows,
    )
