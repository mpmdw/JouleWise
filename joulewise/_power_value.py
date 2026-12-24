"""Exact, nonnegative readings used by offline power comparisons."""

import math
from decimal import Decimal
from fractions import Fraction

Watts = int | float | Decimal | Fraction


def exact_watts(power: Watts, field: str) -> Fraction:
    """Keep decimal readings decimal and binary floats exact, without rounding."""
    finite = (type(power) in (int, Fraction)
              or (type(power) is float and math.isfinite(power))
              or (type(power) is Decimal and power.is_finite()))
    if not (finite and power >= 0):
        raise ValueError(f"{field} needs finite nonnegative watts")
    # A short decimal literal can otherwise expand to a huge numerator or
    # denominator. This limits conversion work, not the physical power.
    if type(power) is Decimal and abs(power.as_tuple().exponent) > 10_000:
        raise ValueError(f"{field} needs a Decimal exponent between -10000 and 10000")
    return Fraction(power)
