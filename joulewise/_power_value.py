"""Exact, nonnegative readings used by offline power and energy comparisons."""

import math
from decimal import Decimal
from fractions import Fraction

Reading = int | float | Decimal | Fraction
Watts = Reading


def nonnegative(value: Reading, field: str, units: str) -> Fraction:
    """Keep decimal readings decimal and binary floats exact, without rounding."""
    finite = (type(value) in (int, Fraction)
              or (type(value) is float and math.isfinite(value))
              or (type(value) is Decimal and value.is_finite()))
    if not (finite and value >= 0):
        raise ValueError(f"{field} needs finite nonnegative {units}")
    # A short decimal literal can otherwise expand to a huge numerator or
    # denominator. This limits conversion work, not the physical value.
    if type(value) is Decimal and abs(value.as_tuple().exponent) > 10_000:
        raise ValueError(f"{field} needs a Decimal exponent between -10000 and 10000")
    return Fraction(value)


def exact_watts(power: Watts, field: str) -> Fraction:
    return nonnegative(power, field, "watts")
