"""Check counter arithmetic for channels sharing one positive elapsed time.

Only negative differences use a declared wrap amount, exactly once. Adding
that number as watts is a units diagnostic, never a physical correction.
For a modulo counter, interpreting the sign requires in-range readings
and a true energy increment strictly below one full range.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from typing import Literal

from ._power_value import Reading as Number, nonnegative

__all__ = ["Bounds", "Channel", "Clock", "compare"]

Clock = Literal["rational", "integer"]


def _number(value: Number, field: str) -> Fraction:
    return nonnegative(value, field, "numbers")


@dataclass(frozen=True, slots=True, init=False)
class Bounds:
    """A nonempty interval of nonnegative W or ns, according to the field."""

    low: Fraction
    high: Fraction
    low_closed: bool
    high_closed: bool

    def __init__(self, low: Number, high: Number, *, low_closed: bool = True,
                 high_closed: bool = True):
        if type(low_closed) is not bool or type(high_closed) is not bool:
            raise ValueError("endpoint flags must be booleans")
        lo, hi = _number(low, "low"), _number(high, "high")
        if lo > hi or (lo == hi and not (low_closed and high_closed)):
            raise ValueError("bounds must describe a nonempty interval")
        object.__setattr__(self, "low", lo)
        object.__setattr__(self, "high", hi)
        object.__setattr__(self, "low_closed", low_closed)
        object.__setattr__(self, "high_closed", high_closed)

    @property
    def witness(self) -> Fraction:
        """Choose the low end if included, otherwise the midpoint. No fit ranking."""
        return self.low if self.low_closed else (self.low + self.high) / 2


def _bounds(value: Bounds | Number, field: str) -> Bounds:
    if type(value) is Bounds:
        return value
    number = _number(value, field)
    return Bounds(number, number)


@dataclass(frozen=True, slots=True, init=False)
class Channel:
    """One pair of counter readings and its reported mean power."""

    before_uj: int
    after_uj: int
    power_w: Bounds | None
    rollover_uj: int | None

    def __init__(self, before_uj: int, after_uj: int, power_w: Bounds | Number | None,
                 rollover_uj: int | None = None):
        for count in (before_uj, after_uj):
            if type(count) is not int or count < 0:
                raise ValueError("counter readings must be nonnegative integers in µJ")
        if rollover_uj is not None and (type(rollover_uj) is not int or rollover_uj <= 0):
            raise ValueError("rollover_uj must be a positive integer when supplied")
        power = None if power_w is None else _bounds(power_w, "power_w")
        object.__setattr__(self, "before_uj", before_uj)
        object.__setattr__(self, "after_uj", after_uj)
        object.__setattr__(self, "power_w", power)
        object.__setattr__(self, "rollover_uj", rollover_uj)

    @property
    def within_rollover(self) -> bool | None:
        """Are both readings below the supplied amount? None if unspecified."""
        if self.rollover_uj is None:
            return None
        return max(self.before_uj, self.after_uj) < self.rollover_uj


def _clip(window: Bounds | None, cut: Fraction, lower: bool, closed: bool) -> Bounds | None:
    """Intersect with t >= cut or t <= cut, optionally excluding equality."""
    if window is None:
        return None
    lo, hi = window.low, window.high
    lc, hc = window.low_closed, window.high_closed
    if lower and cut >= lo:
        lc = closed and (cut > lo or lc)
        lo = cut
    elif not lower and cut <= hi:
        hc = closed and (cut < hi or hc)
        hi = cut
    else:
        return window
    if lo > hi or (lo == hi and not (lc and hc)):
        return None
    return Bounds(lo, hi, low_closed=lc, high_closed=hc)


def _intersect(a: Bounds | None, b: Bounds | None) -> Bounds | None:
    if b is None:
        return None
    return _clip(_clip(a, b.low, True, b.low_closed), b.high, False, b.high_closed)


def _clock(window: Bounds | None, clock: Clock) -> Bounds | None:
    if window is None or clock == "rational":
        return window
    lo = ceil(window.low) if window.low_closed else floor(window.low) + 1
    hi = floor(window.high) if window.high_closed else ceil(window.high) - 1
    return Bounds(lo, hi) if lo <= hi else None


def _fit(time: Bounds | None, power: Bounds, change: int, offset: int,
         clock: Clock) -> Bounds | None:
    # Since t > 0, lo <= a/t + b <= hi gives two inequalities of the
    # form c*t <= r. A strict power endpoint makes that inequality strict.
    a = 1000 * change
    for c, r, closed in ((power.low - offset, a, power.low_closed),
                         (offset - power.high, -a, power.high_closed)):
        if c == 0:
            if r < 0 or (r == 0 and not closed):
                return None
        else:
            time = _clip(time, r / c, c < 0, closed)
    return _clock(time, clock)


@dataclass(frozen=True, slots=True)
class Windows:
    """Feasible durations per recipe. None means no feasible duration."""

    energy_ns: Bounds | None
    offset_ns: Bounds | None

    def __post_init__(self) -> None:
        for value in (self.energy_ns, self.offset_ns):
            if value is not None and type(value) is not Bounds:
                raise ValueError("a window must be Bounds or None")

    @property
    def overlap_ns(self) -> Bounds | None:
        """Times allowing both recipes, possibly at different powers."""
        return _intersect(self.energy_ns, self.offset_ns)


@dataclass(frozen=True, slots=True)
class ChannelResult:
    """Output record returned by compare, including the unchanged inputs."""

    name: str
    channel: Channel
    missing: tuple[str, ...]
    windows: Windows | None

    @property
    def delta_uj(self) -> int:
        return self.channel.after_uj - self.channel.before_uj


@dataclass(frozen=True, slots=True)
class Comparison:
    """Output record. elapsed_ns is the clock restriction of supplied_elapsed_ns."""

    clock: Clock
    supplied_elapsed_ns: Bounds
    elapsed_ns: Bounds | None
    channels: tuple[ChannelResult, ...]
    tested: Windows | None

    @property
    def out_of_range(self) -> tuple[str, ...]:
        """Names with an endpoint at or above a declared counter range."""
        return tuple(row.name for row in self.channels if row.channel.within_rollover is False)

    @property
    def common(self) -> Windows | None:
        """Require complete evidence before reporting an all-channel result."""
        return None if any(row.missing for row in self.channels) else self.tested

    @property
    def verdict(self) -> str:
        """Arithmetic compatibility only, including out-of-range sensitivity trials."""
        if self.elapsed_ns is None:
            return "no_time"
        joint = self.common
        if joint is None:
            return "incomplete"
        if joint.energy_ns is None:
            return "inconsistent" if joint.offset_ns is None else "offset_only"
        if joint.offset_ns is None:
            return "energy_only"
        return "ambiguous" if any(row.delta_uj < 0 for row in self.channels) else "ordinary"


def compare(channels: Mapping[str, Channel], elapsed_ns: Bounds | Number, *,
            clock: Clock) -> Comparison:
    """Intersect each recipe across one simultaneous interval, without imputation.

    An integer clock restricts durations to whole ns. A rational clock retains
    fractional ns. The tested windows use only channels with all needed fields.
    Check out_of_range before interpreting a wrap. A nondecreasing channel is
    treated as unwrapped, even if the supplied amount is small.
    """
    if type(clock) is not str or clock not in ("rational", "integer"):
        raise ValueError("choose clock='rational' or clock='integer'")
    elapsed = _bounds(elapsed_ns, "elapsed_ns")
    if elapsed.low == 0 and elapsed.low_closed:
        raise ValueError("elapsed_ns must exclude zero")
    time = _clock(elapsed, clock)
    if not isinstance(channels, Mapping) or not (expected := len(channels)):
        raise ValueError("supply a nonempty mapping of channel names to Channel values")
    rows = []
    seen = set()
    joint = None
    for name, channel in channels.items():
        if type(name) is not str or not name.strip() or type(channel) is not Channel:
            raise ValueError("each entry needs a nonblank name and a Channel")
        if name in seen:
            raise ValueError("a channel name occurred twice")
        seen.add(name)
        d = channel.after_uj - channel.before_uj
        m = channel.rollover_uj if d < 0 else 0
        missing = []
        if channel.power_w is None:
            missing.append("power_w")
        if m is None:
            missing.append("rollover_uj")
        windows = None
        if channel.power_w is not None and m is not None:
            energy = _fit(time, channel.power_w, d + m, 0, clock)
            offset = _fit(time, channel.power_w, d, m, clock) if d < 0 else energy
            windows = Windows(energy, offset)
            if joint is None:
                joint = windows
            else:
                joint = Windows(_intersect(joint.energy_ns, energy),
                                _intersect(joint.offset_ns, offset))
        rows.append(ChannelResult(name, channel, tuple(missing), windows))
    if len(rows) != expected:
        raise ValueError("channel count changed during comparison")
    return Comparison(clock, elapsed, time, tuple(rows), joint)
