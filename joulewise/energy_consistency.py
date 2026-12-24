"""Check whether a single energy can satisfy several rounded summaries.

The caller states the units, intervals and scope. No file, acquisition,
source identity or previously registered result is read or modified here.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from joulewise._power_value import Reading, nonnegative

RowName = Literal["energy", "power", "tokens", "responses"]
SkipReason = Literal["missing", "incomplete", "scope", "zero denominator"]


def _check_scope(scope: str | None, name: str = "scope") -> None:
    if scope is not None and (type(scope) is not str or not scope.strip()):
        raise ValueError(f"{name} needs a nonblank scope label or None")


@dataclass(frozen=True)
class Reported:
    """A closed interval in the units of the argument, labelled by its producer."""

    low: Reading
    high: Reading
    scope: str | None


@dataclass(frozen=True)
class Count:
    """A reported exact count of output tokens or responses."""

    value: int
    scope: str | None


@dataclass(frozen=True)
class EnergyRange:
    """Possible joules. The upper end is included, the lower end may be open."""

    low_j: Fraction
    high_j: Fraction
    includes_low: bool


@dataclass(frozen=True)
class EnergyWitness:
    """One set of values reproducing the same joules in every used row."""

    energy_j: Fraction
    mean_w: Fraction | None
    elapsed_s: Fraction | None
    j_per_token: Fraction | None
    j_per_response: Fraction | None


@dataclass(frozen=True)
class EnergyCheck:
    """Inspect skipped even on a fit. Only rows constrain the common energy.

    A conflict names the highest floor then the lowest ceiling. For an equal
    floor an open end wins. Remaining ties follow row order, energy, power,
    tokens, then responses. With fewer than two rows all three optional
    results are absent. A witness uses the highest feasible energy and the
    longest feasible duration at that energy.
    """

    scope: str | None
    status: Literal["compatible", "incompatible", "insufficient"]
    rows: tuple[tuple[RowName, EnergyRange], ...]
    skipped: tuple[tuple[RowName, SkipReason], ...]
    feasible: EnergyRange | None = None
    witness: EnergyWitness | None = None
    conflict: tuple[RowName, RowName] | None = None


@dataclass(frozen=True)
class _Term:
    low: Fraction
    high: Fraction
    scope: str | None


def _interval(field: Reported | None, name: str, units: str) -> _Term | None:
    if field is None:
        return None
    if type(field) is not Reported:
        raise ValueError(f"{name} needs a reported interval in {units}")
    _check_scope(field.scope, name)
    low = nonnegative(field.low, f"{name} low", units)
    high = nonnegative(field.high, f"{name} high", units)
    if low > high:
        raise ValueError(f"{name} has a reversed interval in {units}")
    return _Term(low, high, field.scope)


def _count(field: Count | None, name: str) -> _Term | None:
    if field is None:
        return None
    if type(field) is not Count or type(field.value) is not int or field.value < 0:
        raise ValueError(f"{name} needs a labelled nonnegative integer count")
    _check_scope(field.scope, name)
    value = Fraction(field.value)
    return _Term(value, value, field.scope)


def check_energy_consistency(
    *,
    scope: str | None,
    energy_j: Reported | None = None,
    mean_w: Reported | None = None,
    elapsed_s: Reported | None = None,
    j_per_token: Reported | None = None,
    tokens: Count | None = None,
    j_per_response: Reported | None = None,
    responses: Count | None = None,
) -> EnergyCheck:
    """Check four independent descriptions of the same total energy.

    The scope label must identify the same run set, time window, measured
    equipment, idle convention and aggregation. Use time-weighted mean
    watts and pooled energy per output token or response. Treat the reported
    bands as independent. Only positive durations may realize a mean.

    Invalid inputs raise ValueError before skipping any rows. A supplied
    elapsed_s interval must allow positive time, even without mean_w.
    Omit unknown times. A zero work count is valid but its ratio is undefined.

    A row with no inputs is "missing" and one missing a partner is
    "incomplete". Next, "scope" excludes unknown or unequal labels.
    Labels match exactly and None never matches, even against None.
    Finally a zero count gives "zero denominator". Inspect skipped for
    gaps in coverage. Agreement cannot establish accuracy, correct labels
    or completeness.
    """
    _check_scope(scope)
    duration = _interval(elapsed_s, "elapsed_s", "s")
    if duration is not None and duration.high == 0:
        raise ValueError("elapsed_s must allow a strictly positive duration")
    pairs: tuple[tuple[RowName, _Term | None, _Term | None], ...] = (
        ("energy", _interval(energy_j, "energy_j", "J"), _Term(Fraction(1), Fraction(1), scope)),
        ("power", _interval(mean_w, "mean_w", "W"), duration),
        ("tokens", _interval(j_per_token, "j_per_token", "J/token"), _count(tokens, "tokens")),
        ("responses", _interval(j_per_response, "j_per_response", "J/response"),
         _count(responses, "responses")),
    )
    used: dict[RowName, EnergyRange] = {}
    skipped: list[tuple[RowName, SkipReason]] = []
    factors: dict[RowName, tuple[_Term, _Term]] = {}
    for name, ratio, size in pairs:
        if ratio is None or size is None:
            missing = ratio is None and (size is None or name == "energy")
            skipped.append((name, "missing" if missing else "incomplete"))
        elif scope is None or ratio.scope != scope or size.scope != scope:
            skipped.append((name, "scope"))
        elif size.high == 0:
            skipped.append((name, "zero denominator"))
        else:
            # A positive rate times a strictly positive duration cannot
            # attain zero even when the time interval includes zero.
            closed = size.low > 0 or ratio.low == 0
            used[name] = EnergyRange(ratio.low * size.low, ratio.high * size.high, closed)
            factors[name] = (ratio, size)

    rows = tuple(used.items())
    unused = tuple(skipped)
    if len(used) < 2:
        return EnergyCheck(scope, "insufficient", rows, unused)

    # At equal lower limits an open end is the tighter constraint.
    lower = max(used, key=lambda k: (used[k].low_j, not used[k].includes_low))
    upper = min(used, key=lambda k: used[k].high_j)
    low, high = used[lower].low_j, used[upper].high_j
    includes_low = used[lower].includes_low
    if low > high or (low == high and not includes_low):
        return EnergyCheck(scope, "incompatible", rows, unused, conflict=(lower, upper))

    # At the highest shared energy choose the largest feasible duration.
    # A positive power floor caps that duration at energy divided by floor.
    watts = seconds = None
    if "power" in factors:
        rate, duration = factors["power"]
        seconds = min(duration.high, high / rate.low) if rate.low else duration.high
        watts = high / seconds
    witness = EnergyWitness(
        high, watts, seconds,
        high / factors["tokens"][1].high if "tokens" in factors else None,
        high / factors["responses"][1].high if "responses" in factors else None,
    )
    return EnergyCheck(scope, "compatible", rows, unused, EnergyRange(low, high, includes_low), witness)
