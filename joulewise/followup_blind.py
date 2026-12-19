"""Pure daily blinded calibration decision engine for 25G429.

Import-only deterministic reducer over closed, caller-authenticated blind
projections. Performs no I/O, host reads, clock reads, logging, or input
mutation, and grants no registration, capture, replay, or release authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
import re
from typing import Any, NoReturn, Sequence
from zoneinfo import ZoneInfo


REQUIRED_BUILD = "25G429"
REQUIRED_ZONE_NAME = "America/Los_Angeles"
REQUIRED_BASE_SEQUENCE = 402

U64_LIMIT = 2**64
MAX_ID_CHARS = 256
MAX_ELAPSED_RECORDS = 65_536
MAX_FITS_LEN = 64
MAX_SALVAGE_WINDOWS = 16
MAX_SALVAGE_ROWS = 64
MAX_SALVAGE_DICT_KEYS = 64

ANCHOR_METHOD = "powermetrics_native_second_rate_aware_set_membership_v1"
ANCHOR_UNRESOLVED_REASON = "clock_anchor_unresolved"
CAPTURE_NO_PROJECTION = "no_projection"
CAPTURE_ANCHOR_BYPASS = "invalid_anchor_bypass"
REPLAY_ANCHOR_UNRESOLVED = "clock_anchor_unresolved"
ABORT_WINDOW_EXHAUSTED = "window_exhausted"

TRIGGER_WALL = "wall_deadline"
TRIGGER_CELL = "evaluated_cell_budget"
SEARCH_TRIGGERS = frozenset({TRIGGER_WALL, TRIGGER_CELL})

CELL_RATIO_LIMIT = 855_000
CELL_BUDGET_LIMIT = 1_710_000
REQUIRED_FIT_COUNT = 59
SLEEP_LIMIT_NS = 100_000_000
CADENCE_MIN_NS = Fraction(100_000_000, 1)
CADENCE_MAX_NS = Fraction(150_000_000, 1)

SLOT_NAMES = tuple(f"d{index:02d}" for index in range(1, 13))
SLOT_INDEX_BY_NAME = {name: idx for idx, name in enumerate(SLOT_NAMES)}

SEAL_KEYS = frozenset({"registration", "build", "zone", "base", "roster"})
ROSTER_KEYS = frozenset({"session", "date", "scheduled", "attempts"})
WINDOW_KEYS = frozenset({
    "registration", "session", "prior", "opening", "terminal", "state",
    "abort_reason", "claimed", "scheduled", "actual", "battery", "clocks", "rows",
})
SUFFIX_ROW_KEYS = frozenset({"slot", "attempt", "disposition"})
FINAL_ROW_KEYS = frozenset({
    "slot", "attempt", "disposition", "sequence", "content",
    "recording", "elapsed_ns", "anchor", "capture", "replay",
})
REPLAY_KEYS = frozenset({"trigger", "cells", "failed", "all_detected", "fits"})
_SALVAGE_WINDOW_KEYS = frozenset({"registration", "session", "rows"})
_SALVAGE_ROW_KEYS = frozenset({"slot", "attempt", "content", "recording", "capture", "replay"})

WINDOW_STATES = frozenset({"finalized", "aborted", "open"})
BATTERY_STATUSES = frozenset({
    "pass", "battery_float_confounded", "battery_float_evidence_missing",
})
FINAL_DISPOSITIONS = frozenset({
    "valid", "ordinary-invalid", "systematic-invalid", "abandoned",
})
SUFFIX_DISPOSITIONS = frozenset({"unused", "pending"})

CLUSTER_ANCHOR_DETAILS = frozenset({
    "affine_clock_fit_empty",
    "rate_aware_native_set_empty",
    "affine_clock_residual_exceeded",
    "admissible_interval_empty",
    "first_parse_lag_exceeded",
    "effective_clock_anchor_bound_exceeded",
})

VOID_STOPS = frozenset({
    "STOP-R9-CELL",
    "STOP-R9-RATIO",
    "STOP-WALL-CAPTURE",
})

_DIGEST_RE = re.compile(r"^[0-9a-f]{64}\Z", re.ASCII)
_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", re.ASCII)
_ISO_LOCAL_RE = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}\Z",
    re.ASCII,
)


class _BlindInputError(Exception):
    """Internal sentinel separating malformed input from runtime errors."""


def _fail_input() -> NoReturn:
    raise _BlindInputError()


def _is_valid_pacific(pacific: Any) -> bool:
    return (
        type(pacific) is ZoneInfo
        and type(pacific.key) is str
        and pacific.key == REQUIRED_ZONE_NAME
    )


def _is_u64(value: Any) -> bool:
    return type(value) is int and 0 <= value < U64_LIMIT


def _is_pos_u64(value: Any) -> bool:
    return type(value) is int and 0 < value < U64_LIMIT


def _is_nonempty_str(value: Any) -> bool:
    return type(value) is str and 0 < len(value) <= MAX_ID_CHARS and len(value.strip()) > 0


def _is_digest(value: Any) -> bool:
    return type(value) is str and len(value) == 64 and _DIGEST_RE.match(value) is not None


def _is_pin(value: Any) -> bool:
    return (
        type(value) is tuple
        and len(value) == 2
        and _is_pos_u64(value[0])
        and _is_digest(value[1])
    )


def _is_closed_dict(obj: Any, expected_keys: frozenset[str]) -> bool:
    if type(obj) is not dict or len(obj) != len(expected_keys):
        return False
    for key in obj:
        if type(key) is not str or key not in expected_keys:
            return False
    return True


def _extract_str_fields(obj: Any, wanted: frozenset[str]) -> dict[str, Any] | None:
    """Extract exact-str keys from a bounded plain dict without hashing/comparing foreign keys."""
    if type(obj) is not dict or len(obj) > MAX_SALVAGE_DICT_KEYS:
        return None
    extracted: dict[str, Any] = {}
    for key, value in obj.items():
        if type(key) is str and key in wanted:
            extracted[key] = value
    return extracted


def _parse_date(value: Any) -> date | None:
    if type(value) is not str or len(value) != 10 or _DATE_RE.match(value) is None:
        return None
    year = int(value[0:4])
    month = int(value[5:7])
    day = int(value[8:10])
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _parse_pacific_instant(value: Any, pacific: ZoneInfo) -> tuple[date, datetime] | None:
    """Validate canonical offset-bearing local ISO timestamp via UTC round-trip."""
    if type(value) is not str or len(value) != 25 or _ISO_LOCAL_RE.match(value) is None:
        return None
    year = int(value[0:4])
    month = int(value[5:7])
    day = int(value[8:10])
    hour = int(value[11:13])
    minute = int(value[14:16])
    second = int(value[17:19])
    sign = 1 if value[19] == "+" else -1
    off_h = int(value[20:22])
    off_m = int(value[23:25])
    if off_h > 23 or off_m > 59:
        return None
    offset = timezone(timedelta(minutes=sign * (off_h * 60 + off_m)))
    try:
        local_dt = datetime(year, month, day, hour, minute, second, tzinfo=offset)
        utc_dt = local_dt.astimezone(timezone.utc)
        round_trip = utc_dt.astimezone(pacific)
    except (ValueError, OverflowError):
        # Offset changes can cross a year boundary outside datetime's range.
        # Let ordinary validation preserve any separate bound void witness.
        return None
    if round_trip.isoformat(timespec="seconds") != value:
        return None
    return round_trip.date(), utc_dt


def _exact_median(values: Sequence[int | Fraction]) -> Fraction:
    ordered = sorted(values)
    count = len(ordered)
    mid = count // 2
    if count % 2 == 1:
        item = ordered[mid]
        return item if isinstance(item, Fraction) else Fraction(item, 1)
    left = ordered[mid - 1]
    right = ordered[mid]
    left_f = left if isinstance(left, Fraction) else Fraction(left, 1)
    right_f = right if isinstance(right, Fraction) else Fraction(right, 1)
    return (left_f + right_f) / 2


def _validate_elapsed_ns(value: Any) -> tuple[int, ...] | None:
    if value is None:
        return None
    if type(value) is not tuple or len(value) > MAX_ELAPSED_RECORDS:
        _fail_input()
    for item in value:
        if not _is_pos_u64(item):
            _fail_input()
    return value


def _validate_anchor_shape(value: Any) -> tuple[str, str, bool, str | None, str | None] | None:
    if value is None:
        return None
    if type(value) is not tuple or len(value) != 5:
        _fail_input()
    method, status, resolved, reason, detail = value
    if not _is_nonempty_str(method) or not _is_nonempty_str(status):
        _fail_input()
    if type(resolved) is not bool:
        _fail_input()
    if reason is not None and not _is_nonempty_str(reason):
        _fail_input()
    if detail is not None and not _is_nonempty_str(detail):
        _fail_input()
    return value


def _validate_capture_shape(value: Any) -> str | tuple[str, int] | None:
    if value is None:
        return None
    if type(value) is str:
        if value != CAPTURE_NO_PROJECTION:
            _fail_input()
        return value
    if type(value) is tuple and len(value) == 2:
        trigger, cells = value
        if type(trigger) is not str or not _is_u64(cells):
            _fail_input()
        if trigger in SEARCH_TRIGGERS:
            return value
        if trigger == CAPTURE_ANCHOR_BYPASS and cells == 0:
            return value
    _fail_input()


def _is_valid_replay_dict(value: Any) -> bool:
    if not _is_closed_dict(value, REPLAY_KEYS):
        return False
    trigger = value["trigger"]
    if trigger is not None and (type(trigger) is not str or trigger not in SEARCH_TRIGGERS):
        return False
    if not _is_u64(value["cells"]):
        return False
    if type(value["failed"]) is not bool or type(value["all_detected"]) is not bool:
        return False
    fits = value["fits"]
    if type(fits) is not tuple or len(fits) > MAX_FITS_LEN:
        return False
    for fit in fits:
        if type(fit) is not bool:
            return False
    return True


def _validate_replay_shape(value: Any) -> str | dict[str, Any] | None:
    if value is None:
        return None
    if type(value) is str:
        if value != REPLAY_ANCHOR_UNRESOLVED:
            _fail_input()
        return value
    if _is_valid_replay_dict(value):
        return value
    _fail_input()


@dataclass(frozen=True)
class _RosterPlan:
    session: str
    planned_date: date
    scheduled_str: str
    scheduled_utc: datetime
    attempts: tuple[str, ...]


@dataclass(frozen=True)
class _SealInfo:
    registration: str
    base_pin: tuple[int, str]
    roster: tuple[_RosterPlan, ...]
    by_session: dict[str, _RosterPlan]
    index_by_session: dict[str, int]


def _parse_seal(seal: Any, pacific: ZoneInfo) -> _SealInfo | None:
    if not _is_closed_dict(seal, SEAL_KEYS):
        return None
    registration = seal["registration"]
    if not _is_digest(registration):
        return None
    if type(seal["build"]) is not str or seal["build"] != REQUIRED_BUILD:
        return None
    if type(seal["zone"]) is not str or seal["zone"] != REQUIRED_ZONE_NAME:
        return None
    base = seal["base"]
    if not _is_pin(base) or base[0] != REQUIRED_BASE_SEQUENCE:
        return None
    roster_raw = seal["roster"]
    if type(roster_raw) is not tuple or len(roster_raw) != 3:
        return None

    plans: list[_RosterPlan] = []
    seen_sessions: set[str] = set()
    seen_attempts: set[str] = set()
    prev_date: date | None = None

    for entry in roster_raw:
        if not _is_closed_dict(entry, ROSTER_KEYS):
            return None
        session = entry["session"]
        if not _is_nonempty_str(session) or session in seen_sessions:
            return None
        seen_sessions.add(session)

        planned_date = _parse_date(entry["date"])
        if planned_date is None:
            return None
        if prev_date is not None and planned_date <= prev_date:
            return None
        prev_date = planned_date

        parsed_scheduled = _parse_pacific_instant(entry["scheduled"], pacific)
        if parsed_scheduled is None or parsed_scheduled[0] != planned_date:
            return None

        attempts = entry["attempts"]
        if type(attempts) is not tuple or len(attempts) != 12:
            return None
        for attempt in attempts:
            if not _is_nonempty_str(attempt) or attempt in seen_attempts:
                return None
            seen_attempts.add(attempt)

        plans.append(_RosterPlan(
            session=session,
            planned_date=planned_date,
            scheduled_str=entry["scheduled"],
            scheduled_utc=parsed_scheduled[1],
            attempts=attempts,
        ))

    roster_tuple = tuple(plans)
    return _SealInfo(
        registration=registration,
        base_pin=base,
        roster=roster_tuple,
        by_session={plan.session: plan for plan in roster_tuple},
        index_by_session={plan.session: idx for idx, plan in enumerate(roster_tuple)},
    )


def _scan_salvage_replay(replay: Any, found: set[str]) -> None:
    if type(replay) is not dict or len(replay) > len(REPLAY_KEYS):
        return
    trigger: Any = None
    has_trigger = False
    cells: Any = None
    has_cells = False
    for key, value in replay.items():
        if type(key) is not str or key not in REPLAY_KEYS:
            return  # Foreign or non-str key disqualifies this replay record alone.
        if key == "trigger":
            trigger = value
            has_trigger = True
        elif key == "cells":
            cells = value
            has_cells = True
    if not (has_trigger and has_cells):
        return
    if trigger is not None and (type(trigger) is not str or trigger not in SEARCH_TRIGGERS):
        return
    if not _is_u64(cells):
        return
    if trigger == TRIGGER_CELL:
        found.add("STOP-R9-CELL")
    if cells > CELL_RATIO_LIMIT:
        found.add("STOP-R9-RATIO")


def _scan_bound_void_witnesses(
    seal_info: _SealInfo,
    windows: tuple[Any, ...],
) -> tuple[set[str], set[int]]:
    """Extract proved void stops and witnessed roster dates via bounded scan."""
    found: set[str] = set()
    witnessed_dates: set[int] = set()
    for window in windows:
        w_fields = _extract_str_fields(window, _SALVAGE_WINDOW_KEYS)
        if w_fields is None:
            continue
        reg = w_fields.get("registration")
        if type(reg) is not str or reg != seal_info.registration:
            continue
        session = w_fields.get("session")
        if type(session) is not str or session not in seal_info.by_session:
            continue
        rows = w_fields.get("rows")
        if type(rows) is not tuple or len(rows) > MAX_SALVAGE_ROWS:
            continue
        plan = seal_info.by_session[session]
        witnessed_dates.add(seal_info.index_by_session[session])

        for row in rows:
            r_fields = _extract_str_fields(row, _SALVAGE_ROW_KEYS)
            if r_fields is None:
                continue
            slot = r_fields.get("slot")
            if type(slot) is not str or slot not in SLOT_INDEX_BY_NAME:
                continue
            attempt = r_fields.get("attempt")
            if type(attempt) is not str or attempt != plan.attempts[SLOT_INDEX_BY_NAME[slot]]:
                continue
            if not _is_digest(r_fields.get("content")):
                continue
            if r_fields.get("recording") is False:
                continue

            capture = r_fields.get("capture")
            if type(capture) is tuple and len(capture) == 2:
                cap_trig, cap_cells = capture
                if (
                    type(cap_trig) is str
                    and cap_trig in SEARCH_TRIGGERS
                    and _is_u64(cap_cells)
                ):
                    if cap_trig == TRIGGER_WALL:
                        found.add("STOP-WALL-CAPTURE")
                    elif cap_trig == TRIGGER_CELL:
                        found.add("STOP-R9-CELL")
                    if cap_cells > CELL_RATIO_LIMIT:
                        found.add("STOP-R9-RATIO")

            _scan_salvage_replay(r_fields.get("replay"), found)
    return found, witnessed_dates


def _unresolved_header(anchor) -> bool:
    # A missing detail prevents agreement, but does not erase the reason.
    return anchor is not None and anchor[:4] == (
        ANCHOR_METHOD, "unknown", False, ANCHOR_UNRESOLVED_REASON
    )


def _classify_anchor(
    anchor: tuple[str, str, bool, str | None, str | None] | None,
) -> tuple[str, str | None]:
    """Classify anchor into ('resolved' | 'unresolved' | 'inconsistent', detail)."""
    if anchor is None:
        return "inconsistent", None
    method, status, resolved, reason, detail = anchor
    if (
        method == ANCHOR_METHOD
        and status == "bounded"
        and resolved is True
        and reason is None
        and detail is None
    ):
        return "resolved", None
    if _unresolved_header(anchor) and detail is not None:
        return "unresolved", detail
    return "inconsistent", None


def _and_tri(left: bool | None, right: bool | None) -> bool | None:
    """Three-valued conjunction: False dominates Unknown (None)."""
    if left is False or right is False:
        return False
    if left is None or right is None:
        return None
    return True


def _check_void_and_trigger_stops(
    capture: str | tuple[str, int] | None,
    replay: str | dict[str, Any] | None,
    stops: set[str],
) -> None:
    if type(capture) is tuple:
        cap_trig, cap_cells = capture
        if cap_trig == TRIGGER_WALL:
            stops.add("STOP-WALL-CAPTURE")
            if cap_cells >= CELL_BUDGET_LIMIT:
                stops.add("STOP-EVIDENCE")
        elif cap_trig == TRIGGER_CELL:
            stops.add("STOP-R9-CELL")
            if cap_cells != CELL_BUDGET_LIMIT:
                stops.add("STOP-EVIDENCE")
        if cap_cells > CELL_RATIO_LIMIT:
            stops.add("STOP-R9-RATIO")

    if type(replay) is dict:
        rep_trig = replay["trigger"]
        rep_cells = replay["cells"]
        if rep_trig == TRIGGER_CELL:
            stops.add("STOP-R9-CELL")
            if rep_cells != CELL_BUDGET_LIMIT:
                stops.add("STOP-EVIDENCE")
        elif rep_trig == TRIGGER_WALL:
            if rep_cells >= CELL_BUDGET_LIMIT:
                stops.add("STOP-EVIDENCE")
            if capture == CAPTURE_NO_PROJECTION or capture == (TRIGGER_CELL, CELL_BUDGET_LIMIT):
                stops.add("STOP-WALL-REPLAY")
            elif not (type(capture) is tuple and capture[0] == TRIGGER_WALL):
                stops.add("STOP-EVIDENCE")
        elif rep_cells > CELL_BUDGET_LIMIT:
            stops.add("STOP-EVIDENCE")
        if rep_cells > CELL_RATIO_LIMIT:
            stops.add("STOP-R9-RATIO")


@dataclass(frozen=True)
class _RowOutcome:
    slot_label: str
    is_valid: bool
    supported: bool | None
    usable: bool | None
    recording_median: Fraction | None
    has_missing_median: bool
    has_unknown_recording: bool
    is_unresolved_anchor: bool
    sequence: int


def _evaluate_final_row(
    row: dict[str, Any],
    expected_slot: str,
    expected_attempt: str,
    prev_seq: int,
    seen_contents: set[str],
    battery_pass: bool | None,
    stops: set[str],
) -> _RowOutcome:
    if not _is_closed_dict(row, FINAL_ROW_KEYS):
        _fail_input()
    if type(row["slot"]) is not str or row["slot"] != expected_slot:
        _fail_input()
    if type(row["attempt"]) is not str or row["attempt"] != expected_attempt:
        _fail_input()
    disposition = row["disposition"]
    if type(disposition) is not str or disposition not in FINAL_DISPOSITIONS:
        _fail_input()

    sequence = row["sequence"]
    if not _is_pos_u64(sequence):
        _fail_input()
    gap = sequence - (prev_seq + 4)
    if gap < 0:
        _fail_input()
    if gap > 0:
        stops.add("STOP-EVIDENCE")

    content = row["content"]
    if not _is_digest(content) or content in seen_contents:
        _fail_input()
    seen_contents.add(content)

    recording = row["recording"]
    if recording is not None and type(recording) is not bool:
        _fail_input()

    elapsed_ns = _validate_elapsed_ns(row["elapsed_ns"])
    anchor = _validate_anchor_shape(row["anchor"])
    capture = _validate_capture_shape(row["capture"])
    replay = _validate_replay_shape(row["replay"])

    is_valid = disposition == "valid"
    if disposition in {"systematic-invalid", "abandoned"}:
        stops.add("STOP-EVIDENCE")

    if recording is False:
        if (
            elapsed_ns is not None
            or anchor is not None
            or capture is not None
            or replay is not None
        ):
            _fail_input()
        if is_valid:
            stops.add("STOP-EVIDENCE")
        label = "candidate" if is_valid else disposition
        return _RowOutcome(
            slot_label=label,
            is_valid=is_valid,
            supported=False,
            usable=False,
            recording_median=None,
            has_missing_median=False,
            has_unknown_recording=False,
            is_unresolved_anchor=False,
            sequence=sequence,
        )

    _check_void_and_trigger_stops(capture, replay, stops)

    if recording is None:
        stops.add("STOP-EVIDENCE")
        rec_median: Fraction | None = None
        has_missing_median = False
        valid_proved_failure = False
        if elapsed_ns is not None:
            if len(elapsed_ns) < 2:
                stops.add("STOP-R9-FRAME")
                has_missing_median = True
                if is_valid:
                    valid_proved_failure = True
            else:
                rec_median = _exact_median(elapsed_ns[1:])
                if is_valid and not (CADENCE_MIN_NS <= rec_median <= CADENCE_MAX_NS):
                    stops.add("STOP-CANDIDATE-FRAME")
                    valid_proved_failure = True

        is_unresolved_anchor = False
        if anchor is not None:
            anchor_state, anchor_detail = _classify_anchor(anchor)
            is_unresolved_anchor = _unresolved_header(anchor)
            if anchor_state == "inconsistent":
                stops.add("STOP-CLOCK-EXTREME")
                if is_valid:
                    valid_proved_failure = True
            elif anchor_state == "unresolved":
                if anchor_detail not in CLUSTER_ANCHOR_DETAILS:
                    stops.add("STOP-CLOCK-EXTREME")
                if is_valid:
                    valid_proved_failure = True

        if is_valid and (
            replay == REPLAY_ANCHOR_UNRESOLVED
            or (type(capture) is tuple and capture[0] == CAPTURE_ANCHOR_BYPASS)
        ):
            valid_proved_failure = True

        if is_valid:
            label = "unresolved" if valid_proved_failure else "candidate"
        else:
            label = disposition
        supported = _and_tri(battery_pass, None)
        usable = _and_tri(supported, is_valid)
        return _RowOutcome(
            slot_label=label,
            is_valid=is_valid,
            supported=supported,
            usable=usable,
            recording_median=rec_median,
            has_missing_median=has_missing_median,
            has_unknown_recording=True,
            is_unresolved_anchor=is_unresolved_anchor,
            sequence=sequence,
        )

    # recording is True
    rec_median = None
    has_missing_median = False
    cadence_covered: bool | None
    if elapsed_ns is None or len(elapsed_ns) < 2:
        stops.add("STOP-R9-FRAME")
        has_missing_median = True
        cadence_covered = None
    else:
        rec_median = _exact_median(elapsed_ns[1:])
        cadence_covered = CADENCE_MIN_NS <= rec_median <= CADENCE_MAX_NS
        if is_valid and not cadence_covered:
            stops.add("STOP-CANDIDATE-FRAME")

    anchor_state, anchor_detail = _classify_anchor(anchor)
    is_unresolved_anchor = _unresolved_header(anchor)
    valid_contradictory_anchor = False

    if anchor_state == "inconsistent":
        stops.add("STOP-CLOCK-EXTREME")
        if is_valid:
            stops.add("STOP-EVIDENCE")
            valid_contradictory_anchor = True
    elif anchor_state == "unresolved":
        if anchor_detail not in CLUSTER_ANCHOR_DETAILS:
            stops.add("STOP-CLOCK-EXTREME")
        if is_valid:
            stops.add("STOP-EVIDENCE")
            valid_contradictory_anchor = True

    anchor_capture_replay_support: bool | None = _evaluate_evidence_agreement(
        anchor_state=anchor_state,
        capture=capture,
        replay=replay,
        disposition=disposition,
        stops=stops,
    )

    if is_valid and anchor_state == "resolved":
        if (
            replay == REPLAY_ANCHOR_UNRESOLVED
            or (type(capture) is tuple and capture[0] == CAPTURE_ANCHOR_BYPASS)
        ):
            valid_contradictory_anchor = True

    if disposition in {"systematic-invalid", "abandoned"}:
        # Unexpected dispositions pause for review and never earn support credit.
        if anchor_capture_replay_support is True:
            anchor_capture_replay_support = None

    supported = _and_tri(battery_pass, _and_tri(cadence_covered, anchor_capture_replay_support))
    usable = _and_tri(supported, is_valid)

    if is_valid:
        slot_label = "unresolved" if valid_contradictory_anchor else "candidate"
    else:
        slot_label = disposition

    return _RowOutcome(
        slot_label=slot_label,
        is_valid=is_valid,
        supported=supported,
        usable=usable,
        recording_median=rec_median,
        has_missing_median=has_missing_median,
        has_unknown_recording=False,
        is_unresolved_anchor=is_unresolved_anchor,
        sequence=sequence,
    )


def _evaluate_evidence_agreement(
    *,
    anchor_state: str,
    capture: str | tuple[str, int] | None,
    replay: str | dict[str, Any] | None,
    disposition: str,
    stops: set[str],
) -> bool | None:
    """Validate anchor/capture/replay agreement and return support tri-state."""
    is_valid = disposition == "valid"

    if anchor_state == "unresolved":
        consistent = True
        if capture is None:
            stops.add("STOP-EVIDENCE")
            consistent = False
        elif not (type(capture) is tuple and capture == (CAPTURE_ANCHOR_BYPASS, 0)):
            stops.add("STOP-EVIDENCE")
            consistent = False
        if replay is None:
            stops.add("STOP-EVIDENCE")
            consistent = False
        elif replay != REPLAY_ANCHOR_UNRESOLVED:
            stops.add("STOP-EVIDENCE")
            consistent = False
        if is_valid or not consistent:
            return None
        return False

    if anchor_state == "inconsistent":
        if capture is None or replay is None:
            stops.add("STOP-EVIDENCE")
        else:
            capture_bypass = type(capture) is tuple and capture[0] == CAPTURE_ANCHOR_BYPASS
            replay_unresolved = replay == REPLAY_ANCHOR_UNRESOLVED
            if capture_bypass != replay_unresolved:
                stops.add("STOP-EVIDENCE")
        if type(replay) is dict:
            _evaluate_replay_dict(replay, is_valid=is_valid, stops=stops)
        return None

    # anchor_state == "resolved"
    capture_ok: bool | None
    if capture == CAPTURE_NO_PROJECTION:
        capture_ok = True
    elif capture is None:
        stops.add("STOP-EVIDENCE")
        capture_ok = None
    elif type(capture) is tuple and capture[0] == CAPTURE_ANCHOR_BYPASS:
        stops.add("STOP-EVIDENCE")
        capture_ok = None
    else:
        # Record the void separately. A contradictory trigger does not
        # establish a known contribution to a cumulative floor.
        trigger, cells = capture
        if (is_valid
                or (trigger == TRIGGER_CELL and cells != CELL_BUDGET_LIMIT)
                or (trigger == TRIGGER_WALL and cells >= CELL_BUDGET_LIMIT)):
            stops.add("STOP-EVIDENCE")
            capture_ok = None
        else:
            capture_ok = False

    replay_ok: bool | None
    if replay is None:
        stops.add("STOP-EVIDENCE")
        replay_ok = None
    elif replay == REPLAY_ANCHOR_UNRESOLVED:
        stops.add("STOP-EVIDENCE")
        replay_ok = None
    else:
        assert type(replay) is dict
        replay_ok = _evaluate_replay_dict(replay, is_valid=is_valid, stops=stops)

    return _and_tri(capture_ok, replay_ok)


def _evaluate_replay_dict(
    replay: dict[str, Any],
    *,
    is_valid: bool,
    stops: set[str],
) -> bool | None:
    trig = replay["trigger"]
    cells = replay["cells"]
    failed = replay["failed"]
    all_detected = replay["all_detected"]
    fits = replay["fits"]

    if trig == TRIGGER_CELL:
        if failed or fits or all_detected or is_valid or cells != CELL_BUDGET_LIMIT:
            stops.add("STOP-EVIDENCE")
            return None
        return False

    if trig == TRIGGER_WALL:
        if not failed or fits or all_detected or is_valid:
            stops.add("STOP-EVIDENCE")
        return None

    # trig is None
    if failed:
        stops.add("STOP-EVIDENCE")
        return None

    expected_all = len(fits) > 0 and all(fits)
    contradictory = (
        all_detected != expected_all
        or len(fits) > REQUIRED_FIT_COUNT
        or cells > CELL_BUDGET_LIMIT
        or (not any(fits) and cells > 0)
        or (any(fits) and cells == 0)
    )
    if contradictory:
        stops.add("STOP-EVIDENCE")
        return None

    is_complete_support = (
        1 <= cells <= CELL_RATIO_LIMIT
        and len(fits) == REQUIRED_FIT_COUNT
        and all_detected
        and all(fits)
    )
    if is_complete_support:
        return True

    if cells > CELL_RATIO_LIMIT:
        is_converged_detection = (
            len(fits) == REQUIRED_FIT_COUNT
            and all_detected
            and all(fits)
        )
        if is_valid and not is_converged_detection:
            stops.add("STOP-EVIDENCE")
            return None
        return False

    if is_valid:
        stops.add("STOP-EVIDENCE")
        return None

    # Trigger-free, non-failed, internally consistent partial/empty fit on an
    # invalid row is verified non-support.
    return False


def _validate_clocks(clocks: Any, stops: set[str]) -> None:
    if clocks is None:
        stops.add("STOP-EVIDENCE")
        return
    if type(clocks) is not tuple or len(clocks) != 2:
        _fail_input()
    start, end = clocks
    if (
        type(start) is not tuple
        or len(start) != 2
        or type(end) is not tuple
        or len(end) != 2
    ):
        _fail_input()
    a0, c0 = start
    a1, c1 = end
    if any(not _is_u64(v) for v in (a0, c0, a1, c1)):
        _fail_input()
    if a1 <= a0 or c1 <= c0:
        _fail_input()
    sleep_delta = (c1 - a1) - (c0 - a0)
    if abs(sleep_delta) > SLEEP_LIMIT_NS:
        stops.add("STOP-CLOCK-SLEEP")


def _count_final_prefix(rows: Any) -> int:
    if type(rows) is not tuple or len(rows) != 12:
        _fail_input()
    n_finals = 0
    seen_suffix = False
    for row in rows:
        if type(row) is not dict:
            _fail_input()
        if len(row) == len(FINAL_ROW_KEYS):
            if seen_suffix:
                _fail_input()
            n_finals += 1
        elif len(row) == len(SUFFIX_ROW_KEYS):
            seen_suffix = True
        else:
            _fail_input()
    return n_finals


def _validate_suffix_rows(
    rows: tuple[dict[str, Any], ...],
    n_finals: int,
    *,
    plan: _RosterPlan,
    state: str,
    claimed: str | None,
) -> list[str]:
    labels: list[str] = []
    for index in range(n_finals, 12):
        row = rows[index]
        if not _is_closed_dict(row, SUFFIX_ROW_KEYS):
            _fail_input()
        if type(row["slot"]) is not str or row["slot"] != SLOT_NAMES[index]:
            _fail_input()
        if type(row["attempt"]) is not str or row["attempt"] != plan.attempts[index]:
            _fail_input()
        disp = row["disposition"]
        if type(disp) is not str or disp not in SUFFIX_DISPOSITIONS:
            _fail_input()
        if state == "open":
            if disp != "pending":
                _fail_input()
        else:  # aborted
            expected_disp = "pending" if (claimed is not None and index == n_finals) else "unused"
            if disp != expected_disp:
                _fail_input()
        labels.append(disp)
    return labels


@dataclass(frozen=True)
class _WindowOutcome:
    stops: set[str]
    slots: tuple[str, ...]
    raw_valid: int
    usable: int | None
    supported: int | None
    terminal: tuple[int, str] | None
    battery_pass: bool


def _evaluate_window(
    window: Any,
    plan: _RosterPlan,
    seal_info: _SealInfo,
    expected_prior: tuple[int, str] | None,
    seen_terminal_digests: set[str],
    seen_contents: set[str],
    prior_had_stop: bool,
    pacific: ZoneInfo,
) -> _WindowOutcome:
    if not _is_closed_dict(window, WINDOW_KEYS):
        _fail_input()
    if type(window["registration"]) is not str or window["registration"] != seal_info.registration:
        _fail_input()
    if type(window["session"]) is not str or window["session"] != plan.session:
        _fail_input()

    prior = window["prior"]
    if expected_prior is None or not _is_pin(prior) or prior != expected_prior:
        _fail_input()

    stops: set[str] = set()
    if prior_had_stop:
        stops.add("STOP-EVIDENCE")

    opening = window["opening"]
    if not _is_pos_u64(opening):
        _fail_input()
    opening_gap = opening - (prior[0] + 2)
    if opening_gap < 0:
        _fail_input()
    if opening_gap > 0:
        stops.add("STOP-EVIDENCE")

    state = window["state"]
    if type(state) is not str or state not in WINDOW_STATES:
        _fail_input()

    terminal = window["terminal"]
    abort_reason = window["abort_reason"]
    claimed = window["claimed"]

    if state == "open":
        if terminal is not None or abort_reason is not None:
            _fail_input()
        stops.add("STOP-EVIDENCE")
    elif state == "finalized":
        if not _is_pin(terminal) or abort_reason is not None or claimed is not None:
            _fail_input()
    else:  # aborted
        if not _is_pin(terminal) or not _is_nonempty_str(abort_reason):
            _fail_input()

    if terminal is not None:
        if terminal[1] in seen_terminal_digests:
            _fail_input()
        seen_terminal_digests.add(terminal[1])

    if type(window["scheduled"]) is not str or window["scheduled"] != plan.scheduled_str:
        _fail_input()

    actual = window["actual"]
    if actual is None:
        stops.add("STOP-EVIDENCE")
    else:
        parsed_actual = _parse_pacific_instant(actual, pacific)
        if parsed_actual is None:
            _fail_input()
        actual_date, actual_utc = parsed_actual
        if actual_date != plan.planned_date or actual_utc < plan.scheduled_utc:
            stops.add("STOP-EVIDENCE")

    battery = window["battery"]
    if battery is None:
        battery_pass: bool | None = None
        stops.add("STOP-EVIDENCE")
    elif type(battery) is str and battery in BATTERY_STATUSES:
        if battery == "pass":
            battery_pass = True
        else:
            battery_pass = False
            stops.add("STOP-BATTERY-FAIL")
    else:
        _fail_input()

    _validate_clocks(window["clocks"], stops)

    rows = window["rows"]
    n_finals = _count_final_prefix(rows)

    if state == "finalized" and n_finals != 12:
        _fail_input()
    if state in {"aborted", "open"} and n_finals == 12:
        _fail_input()

    expected_claimed_slot = SLOT_NAMES[n_finals] if n_finals < 12 else None
    if claimed is not None:
        if type(claimed) is not str or claimed != expected_claimed_slot:
            _fail_input()
        stops.add("STOP-EVIDENCE")

    if state == "aborted":
        if abort_reason != ABORT_WINDOW_EXHAUSTED or n_finals == 0:
            stops.add("STOP-EVIDENCE")

    slot_labels: list[str] = []
    raw_valid = 0
    usable_count = 0
    supported_count = 0
    usable_unknown = False
    supported_unknown = False
    recording_medians: list[Fraction] = []
    has_missing_median = False
    has_unknown_recording = False
    unresolved_anchors = 0
    prev_seq = opening

    for index in range(n_finals):
        outcome = _evaluate_final_row(
            rows[index],
            expected_slot=SLOT_NAMES[index],
            expected_attempt=plan.attempts[index],
            prev_seq=prev_seq,
            seen_contents=seen_contents,
            battery_pass=battery_pass,
            stops=stops,
        )
        prev_seq = outcome.sequence
        slot_labels.append(outcome.slot_label)
        if outcome.is_valid:
            raw_valid += 1
        if outcome.supported is None:
            supported_unknown = True
        elif outcome.supported:
            supported_count += 1
        if outcome.usable is None:
            usable_unknown = True
        elif outcome.usable:
            usable_count += 1
        if outcome.recording_median is not None:
            recording_medians.append(outcome.recording_median)
        if outcome.has_missing_median:
            has_missing_median = True
        if outcome.has_unknown_recording:
            has_unknown_recording = True
        if outcome.is_unresolved_anchor:
            unresolved_anchors += 1

    slot_labels.extend(
        _validate_suffix_rows(rows, n_finals, plan=plan, state=state, claimed=claimed)
    )

    # Validate terminal sequence against last operation sequence.
    if state == "finalized":
        assert terminal is not None
        term_gap = terminal[0] - prev_seq
        if term_gap < 0:
            _fail_input()
        if term_gap > 0:
            stops.add("STOP-EVIDENCE")
    elif state == "aborted":
        assert terminal is not None
        min_terminal_seq = prev_seq + (2 if claimed is not None else 0) + 2
        term_gap = terminal[0] - min_terminal_seq
        if term_gap < 0:
            _fail_input()
        if term_gap > 0:
            stops.add("STOP-EVIDENCE")

    # An open session or dangling claim leaves unfinished pending slots;
    # final counts are unknown and never infer a shortfall.
    if state == "open" or claimed is not None:
        usable_unknown = True
        supported_unknown = True

    # Missing battery makes counts unknown if any finalized row was not excluded.
    if battery_pass is None and n_finals == 0:
        usable_unknown = True
        supported_unknown = True

    if unresolved_anchors >= 3:
        stops.add("STOP-CLOCK-CLUSTER")

    slow_count = sum(1 for med in recording_medians if med > CADENCE_MAX_NS)
    if slow_count >= 2:
        stops.add("STOP-CADENCE-CLUSTER")

    can_compute_day_cadence = (
        battery_pass is True
        and state != "open"
        and claimed is None
        and not has_missing_median
        and not has_unknown_recording
        and len(recording_medians) > 0
    )
    if can_compute_day_cadence:
        if _exact_median(recording_medians) > CADENCE_MAX_NS:
            stops.add("STOP-CADENCE")

    return _WindowOutcome(
        stops=stops,
        slots=tuple(slot_labels),
        raw_valid=raw_valid,
        usable=None if usable_unknown else usable_count,
        supported=None if supported_unknown else supported_count,
        terminal=terminal,
        battery_pass=battery_pass is True,
    )


def _apply_floor_stops(
    window_count: int,
    *,
    all_passing: bool,
    cum_usable: int | None,
    cum_supported: int | None,
    stops: set[str],
) -> None:
    if not all_passing:
        return
    if window_count == 1:
        if cum_usable is not None and cum_usable < 6:
            stops.add("STOP-FUTILITY")
    elif window_count == 2:
        if cum_usable is not None and cum_usable < 7:
            stops.add("STOP-FUTILITY")
        if cum_supported is not None and cum_supported < 12:
            stops.add("STOP-SUPPORT")
    elif window_count == 3:
        if cum_supported is not None and cum_supported < 24:
            stops.add("STOP-SUPPORT")
        if cum_usable is not None and cum_usable < 19:
            stops.add("STOP-MEMBERS")


def _evaluate_prefix(
    seal_info: _SealInfo,
    windows: tuple[Any, ...],
    pacific: ZoneInfo,
) -> dict[str, Any]:
    stops: set[str] = set()
    slots: list[str] = []
    seen_terminal_digests: set[str] = {seal_info.base_pin[1]}
    seen_contents: set[str] = set()
    expected_prior: tuple[int, str] | None = seal_info.base_pin

    raw_valid = 0
    cum_usable: int | None = 0
    cum_supported: int | None = 0
    all_passing = True

    for index, window in enumerate(windows):
        prior_had_stop = bool(stops)
        outcome = _evaluate_window(
            window,
            plan=seal_info.roster[index],
            seal_info=seal_info,
            expected_prior=expected_prior,
            seen_terminal_digests=seen_terminal_digests,
            seen_contents=seen_contents,
            prior_had_stop=prior_had_stop,
            pacific=pacific,
        )
        stops.update(outcome.stops)
        slots.extend(outcome.slots)
        raw_valid += outcome.raw_valid
        if cum_usable is None or outcome.usable is None:
            cum_usable = None
        else:
            cum_usable += outcome.usable
        if cum_supported is None or outcome.supported is None:
            cum_supported = None
        else:
            cum_supported += outcome.supported
        all_passing = all_passing and outcome.battery_pass
        expected_prior = outcome.terminal

        _apply_floor_stops(
            index + 1,
            all_passing=all_passing,
            cum_usable=cum_usable,
            cum_supported=cum_supported,
            stops=stops,
        )

    slots.extend(["pending"] * (36 - len(slots)))

    if stops & VOID_STOPS:
        decision = "VOID"
    elif stops:
        decision = "PAUSE"
    else:
        decision = ("BEFORE_W1", "AFTER_W1", "AFTER_W2", "BLIND_CLOSE")[len(windows)]

    if decision == "BLIND_CLOSE":
        final_slots = tuple("retained" if label == "candidate" else label for label in slots)
        retained: int | None = cum_usable
    else:
        final_slots = tuple(slots)
        retained = None

    return {
        "decision": decision,
        "stops": tuple(sorted(stops)),
        "slots": final_slots,
        "raw_valid": raw_valid,
        "usable": cum_usable,
        "supported": cum_supported,
        "retained": retained,
    }


def reduce_blind(seal: Any, windows: Any, *, pacific: Any) -> dict[str, Any]:
    """Evaluate a complete blinded 25G429 calibration prefix without side effects."""
    seal_info: _SealInfo | None = None
    try:
        if _is_valid_pacific(pacific):
            seal_info = _parse_seal(seal, pacific)
        if seal_info is not None and type(windows) is tuple and len(windows) <= 3:
            return _evaluate_prefix(seal_info, windows, pacific)
    except Exception:
        pass

    if (
        seal_info is not None
        and type(windows) is tuple
        and 1 <= len(windows) <= MAX_SALVAGE_WINDOWS
    ):
        void_stops, witnessed_dates = _scan_bound_void_witnesses(seal_info, windows)
        if void_stops:
            max_covered = max(witnessed_dates | {min(len(windows), 3) - 1})
            unresolved_slots = 12 * (max_covered + 1)
            return {
                "decision": "VOID",
                "stops": tuple(sorted(void_stops | {"STOP-EVIDENCE"})),
                "slots": (
                    ("unresolved",) * unresolved_slots
                    + ("pending",) * (36 - unresolved_slots)
                ),
                "raw_valid": None,
                "usable": None,
                "supported": None,
                "retained": None,
            }

    try:
        raise ValueError("blind_input") from None
    except ValueError as exc:
        exc.__context__ = None
        raise
