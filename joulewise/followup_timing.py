"""Project authenticated timing facts for the 25G429 blind reducer.

Contract: docs/design/physical-followups-timing.md. The caller authenticates
every record first. This module only projects them. It grants no authority,
decides nothing, and never reads a file, a clock or raw evidence.

Two outcomes are kept apart. A malformed seal, record shape, identity, order
or linkage refuses the whole call with ``ValueError("timing_input")``. A
witness value that is missing, invalid or in disagreement leaves only its own
fact unknown (``None``), independently of the other fact and of other days.
"""

from datetime import date, datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

BUILD = "25G429"
ZONE = "America/Los_Angeles"
BASE_SEQUENCE = 402
SOURCES = ("CLOCK_UPTIME_RAW", "CLOCK_MONOTONIC_RAW")

_SEAL = ("registration", "build", "zone", "base", "roster")
_ENTRY = ("session", "date", "attempts", "scheduled")
_DAY = ("registration", "session", "scheduled", "attempts", "plan", "prior",
        "opening", "terminal", "boot", "d01", "edges")
_FINAL = ("session", "slot", "attempt", "pin", "artifacts", "capture_wall_time_s", "proof")
_PROOF = ("validation_id", "artifacts", "capture_wall_time_s",
          "sampling_started_epoch_s", "events_min_s")
_EDGE = ("phase", "registration", "session", "plan", "pin", "boot", "source",
         "monotonic_ns", "monotonic_raw_ns")

_HEX = frozenset("0123456789abcdef")
_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_INSTANT = re.compile(_DATE.pattern + r"T([0-9]{2}):([0-9]{2}):([0-9]{2})([+-])([0-9]{2}):([0-9]{2})")
_NUMBER = re.compile(r"(0|[1-9][0-9]*)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?")
_BOOT = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_NO_BOOT = "00000000-0000-0000-0000-000000000000"
_ID_CHARS = 256
_MAX_EDGES = 16
_NUMBER_CHARS = 64  # far above any writer token, small enough to bound all work
_LAST_SECOND = 253402300799  # 9999-12-31T23:59:59Z
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_NS_LIMIT = 2**64  # one unsigned 64-bit counter


class _Refused(Exception):
    """Internal signal. It never leaves this module."""


def _need(ok):
    if ok is not True:
        raise _Refused


def _record(value, keys):
    # Check key types first so no foreign __eq__ or __hash__ ever runs.
    _need(type(value) is dict and len(value) == len(keys)
          and all(type(key) is str for key in value) and all(key in value for key in keys))


def _same(value, known):
    """Exact-type equality against an already validated str, int or tuple."""
    if type(known) is tuple:
        return (type(value) is tuple and len(value) == len(known)
                and all(map(_same, value, known)))
    return type(value) is type(known) and value == known


def _text(value):
    return type(value) is str and 0 < len(value) <= _ID_CHARS and value.strip() != ""


def _digest(value):
    return type(value) is str and len(value) == 64 and _HEX.issuperset(value)


def _pin(value):
    return (type(value) is tuple and len(value) == 2 and type(value[0]) is int
            and 0 < value[0] < _NS_LIMIT and _digest(value[1]))


def _civil(text, pacific):
    """True for a whole-second Pacific instant that survives a UTC round trip."""
    match = _INSTANT.fullmatch(text) if type(text) is str else None
    if match is None:
        return False
    year, month, day, hour, minute, second = map(int, match.group(1, 2, 3, 4, 5, 6))
    offset = timedelta(hours=int(match[8]), minutes=int(match[9]))
    try:
        zone = timezone(-offset if match[7] == "-" else offset)
        local = datetime(year, month, day, hour, minute, second, tzinfo=zone).astimezone(pacific)
        return local.isoformat(timespec="seconds") == text
    except (ValueError, OverflowError):
        return False


def _seal(seal, pacific):
    _record(seal, _SEAL)
    _need(type(pacific) is ZoneInfo and _same(pacific.key, ZONE))
    base, roster = seal["base"], seal["roster"]
    _need(_digest(seal["registration"]) and _same(seal["build"], BUILD)
          and _same(seal["zone"], ZONE) and _pin(base) and base[0] == BASE_SEQUENCE
          and type(roster) is tuple and len(roster) == 3)
    sessions, attempts, dates = [], [], []
    for entry in roster:
        _record(entry, _ENTRY)
        day, slots = entry["date"], entry["attempts"]
        match = _DATE.fullmatch(day) if type(day) is str else None
        _need(match is not None and _text(entry["session"])
              and type(slots) is tuple and len(slots) == 12 and all(map(_text, slots)))
        try:
            dates.append(date(*map(int, match.groups())))
        except ValueError:
            raise _Refused from None
        _need(_civil(entry["scheduled"], pacific) and entry["scheduled"][:10] == day)
        sessions.append(entry["session"])
        attempts.extend(slots)
    _need(len(set(sessions)) == 3 and len(set(attempts)) == 36
          and dates[0] < dates[1] < dates[2])
    return roster


def _shape(day):
    """Closed records and tuple containers. Witness contents are judged later."""
    _record(day, _DAY)
    final, edges = day["d01"], day["edges"]
    _need(type(edges) is tuple and len(edges) <= _MAX_EDGES)
    for edge in edges:
        _record(edge, _EDGE)
        _need(type(edge["pin"]) is tuple and type(edge["source"]) is tuple)
    if final is not None:
        _record(final, _FINAL)
        _need(type(final["pin"]) is tuple and len(final["pin"]) == 2
              and type(final["artifacts"]) is tuple)
        if final["proof"] is not None:
            _record(final["proof"], _PROOF)
            _need(type(final["proof"]["artifacts"]) is tuple)


def _decimal(token):
    """Exact (digits, exponent, floor) of a nonnegative JSON number, or None.

    Integer arithmetic only, so no context, rounding or overflow can apply.
    """
    if type(token) is not str or len(token) > _NUMBER_CHARS:
        return None
    match = _NUMBER.fullmatch(token)
    if match is None:
        return None
    digits = match[1] + (match[2] or "")
    exponent = int(match[3] or "0") - len(match[2] or "")
    significant = digits.rstrip("0")
    if not significant:
        return 0, 0, 0
    exponent += len(digits) - len(significant)
    value = int(significant)
    if exponent >= 0:
        if exponent > 12:
            return None
        second = value * 10**exponent
    else:
        second = value // 10**-exponent if -exponent <= _NUMBER_CHARS else 0
    return (value, exponent, second) if second <= _LAST_SECOND else None


def _actual(day, taken, pacific):
    final, opening, terminal = day["d01"], day["opening"], day["terminal"]
    proof = None if final is None else final["proof"]
    if proof is None:
        return None
    pin, attempt, artifacts = final["pin"], day["attempts"][0], final["artifacts"]
    if not (_same(final["session"], day["session"]) and _same(final["slot"], "d01")
            and _same(final["attempt"], attempt) and _same(proof["validation_id"], attempt)
            and _pin(pin) and opening[0] < pin[0] and taken.count(pin[1]) == 1
            and (terminal is None or pin[0] < terminal[0])
            and len(artifacts) == 3 and all(map(_digest, artifacts))
            and _same(proof["artifacts"], artifacts)):
        return None
    receipt = final["capture_wall_time_s"]
    stamp, events = _decimal(receipt), proof["events_min_s"]
    if (stamp is None or stamp != _decimal(proof["capture_wall_time_s"])
            or stamp != _decimal(proof["sampling_started_epoch_s"])
            or type(events) is not float or not events >= 0.0
            or not abs(float(receipt) - events) <= 1.0):
        return None
    # Floor first, then convert. Sub-second digits can never carry the date.
    try:
        text = (_EPOCH + timedelta(seconds=stamp[2])).astimezone(pacific).isoformat(timespec="seconds")
    except (ValueError, OverflowError):
        return None
    return text if _INSTANT.fullmatch(text) else None


def _clocks(day):
    edges, terminal = day["edges"], day["terminal"]
    boot = day["boot"]
    if (terminal is None or len(edges) != 2 or type(boot) is not str
            or _BOOT.fullmatch(boot) is None or boot == _NO_BOOT):
        return None
    pairs = []
    for edge, phase, pin in zip(edges, ("start", "end"), (day["prior"], terminal)):
        pair = edge["monotonic_ns"], edge["monotonic_raw_ns"]
        if not (_same(edge["phase"], phase) and _same(edge["pin"], pin)
                and _same(edge["source"], SOURCES)
                and all(_same(edge[key], day[key])
                        for key in ("registration", "session", "plan", "boot"))
                and all(type(ns) is int and 0 <= ns < _NS_LIMIT for ns in pair)):
            return None
        pairs.append(pair)
    start, end = pairs
    return (start, end) if start[0] < end[0] and start[1] < end[1] else None


def _project(seal, days, pacific):
    roster = _seal(seal, pacific)
    _need(type(days) is tuple and len(days) <= 3)
    prior, closed = seal["base"], True
    taken = [prior[1]]  # every receipt digest in the supplied prefix
    for entry, day in zip(roster, days):
        if day is None:
            continue  # a missed session leaves the prior pin unchanged
        _need(closed)  # nothing links through an open session
        _shape(day)
        opening, terminal = day["opening"], day["terminal"]
        _need(_same(day["registration"], seal["registration"])
              and all(_same(day[key], entry[key]) for key in ("session", "scheduled", "attempts"))
              and _digest(day["plan"]) and _same(day["prior"], prior)
              and _pin(opening) and prior[0] < opening[0] and opening[1] not in taken)
        taken.append(opening[1])
        if terminal is None:
            closed = False
        else:
            _need(_pin(terminal) and opening[0] < terminal[0] and terminal[1] not in taken)
            taken.append(terminal[1])
            prior = terminal
    # A d01 digest that repeats any receipt or another d01 identifies no start.
    # Even a swapped or damaged pair claims every exact digest it contains.
    taken += [value for day in days if day is not None and day["d01"] is not None
              for value in day["d01"]["pin"] if _digest(value)]
    pairs = [None if day is None else _clocks(day) for day in days]
    conflicts = set()
    for later, interval in enumerate(pairs):
        if interval is None:
            continue
        for earlier in range(later):
            prior_pair = pairs[earlier]
            if prior_pair is None or days[earlier]["boot"] != days[later]["boot"]:
                continue
            # Use the original intervals throughout, even after a conflict.
            if any(start <= end for start, end in zip(interval[0], prior_pair[1])):
                conflicts.update((earlier, later))
    return tuple(
        dict(scheduled=entry["scheduled"],
             actual=None if day is None else _actual(day, taken, pacific),
             clocks=None if i in conflicts else pairs[i])
        for i, (entry, day) in enumerate(zip(roster, days)))


def project_timing(seal, days, *, pacific):
    """Return one ``scheduled, actual, clocks`` dict per supplied day, in order."""
    try:
        return _project(seal, days, pacific)
    except Exception:
        pass  # raise below, outside the handler, so no cause or context survives
    try:
        raise ValueError("timing_input") from None
    except ValueError as exc:
        exc.__context__ = None
        raise
