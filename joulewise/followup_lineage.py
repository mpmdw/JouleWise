"""Private structural comparison of supplied calibration exports (D-109).

Pin provenance and completeness of the supplied inventory belong to the caller.
Even exact agreement confers no authority. Never inspect member data here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
import json
from typing import Any

from joulewise import authentication_io, calibration_ledger as ledger


_Export = tuple[bytes | None, bytes | None, bytes | None]
_Pin = tuple[int, str]
_Row = dict[str, Any]
_RESERVATIONS = {"reservation", ledger.HISTORICAL_IMPORT_RESERVATION_EVENT}
_FINALS = {"finalization", ledger.HISTORICAL_IMPORT_FINALIZATION_EVENT,
           ledger.BRACKET_SESSION_FINALIZATION_EVENT}


def _check_inputs(
    sources: Sequence[_Export], max_bytes: int, max_records: int, max_pairs: int,
) -> list[_Export]:
    """Finish all limits before decoding any JSON or allocating a pair table."""
    if (not isinstance(sources, Sequence) or isinstance(sources, (str, bytes, bytearray, memoryview))
            or not sources
            or any(type(n) is not int or n < 0 for n in (max_bytes, max_records, max_pairs))):
        raise ValueError("lineage_input")
    if len(sources) * (len(sources) - 1) // 2 > max_pairs:
        raise ValueError("lineage_budget")
    exports = []
    distinct = set()
    for item in sources:
        if not isinstance(item, Sequence) or len(item) != 3:
            raise ValueError("lineage_input")
        raw, committed, working = item
        for value in (raw, committed, working):
            if value is not None:
                if type(value) is not bytes:
                    raise ValueError("lineage_input")
                max_bytes -= len(value)
                if max_bytes < 0:
                    raise ValueError("lineage_budget")
        if raw is not None and raw not in distinct:
            distinct.add(raw)
            max_records -= raw.count(b"\n") + int(bool(raw) and not raw.endswith(b"\n"))
            if max_records < 0:
                raise ValueError("lineage_budget")
        exports.append((raw, committed, working))
    return exports


def _pin(raw: bytes | None) -> _Pin | None:
    if raw is None:
        return None
    try:
        authentication_io._strict_json(raw, "lineage pin")
        return ledger._head_pin(json.loads(raw))
    except (authentication_io.V2AuthenticationInputError, ValueError, OverflowError, RecursionError):
        return None


def _ordinal(table: dict, key: object) -> int:
    return table.setdefault(key, len(table) + 1)


class _Identities:
    """Separate reservation identity, content identity and classification."""

    def __init__(self) -> None:
        self.attempts = {}
        self.contents = {}
        self.epochs = {}
        self.bindings = {}
        self.attempt_bindings = defaultdict(set)
        self.outcomes = defaultdict(set)
        self.classes = defaultdict(set)
        self.owners = defaultdict(set)

    def identity(self, row: Mapping[str, Any]) -> tuple[int, int, int]:
        attempt = _ordinal(self.attempts, row["attempt_id"])
        epoch = _ordinal(self.epochs, ledger.canonical_json_bytes(row["identity_epoch"]))
        t1 = _ordinal(self.bindings, ledger.canonical_json_bytes(row["t1_bindings"]))
        self.attempt_bindings[attempt].add((epoch, t1))
        return attempt, epoch, t1

    def finalize(self, row: Mapping[str, Any]) -> tuple[int | None, str]:
        attempt, epoch, _ = self.identity(row)
        classification = "unresolved" if row["disposition"] == "abandoned" else row["disposition"]
        content = None
        if row["content_id"] is not None:
            content = _ordinal(self.contents, row["content_id"])
            self.classes[content].add((epoch, classification))
            self.owners[content].add(attempt)
        self.outcomes[attempt].add((content, classification))
        return content, classification

    def conflicts(self) -> _Row:
        def multiple(groups):
            return {key for key, values in groups.items() if len(values) > 1}

        return {
            "attempt_conflicts": sorted(multiple(self.attempt_bindings) | multiple(self.outcomes)),
            "content_conflicts": sorted(multiple(self.classes)),
            "copies": sorted(multiple(self.owners)),
        }


@dataclass
class _History:
    # Index zero is genesis. The comparison never serializes these digests.
    digests: list[str]
    intents: list[int | None]
    attempts: list[_Row]
    sessions: list[_Row]
    issues: list[str]

    @property
    def head(self) -> int:
        return len(self.digests) - 1

    def contains(self, pin: _Pin) -> bool:
        sequence, digest = pin
        return sequence <= self.head and self.digests[sequence] == digest

    def relation(self, pin: _Pin) -> str:
        if self.contains(pin):
            return "exact" if self.head == pin[0] else "physical_ahead"
        return "physical_behind" if self.head < pin[0] else "divergent"

    def state(self, count: int) -> _Row:
        def active(row, end):
            return row["at"] <= count and (row[end] is None or row[end] > count)

        return {
            "open": [s["at"] for s in self.sessions if active(s, "terminal")],
            "pending": [a["at"] for a in self.attempts if a["slot"] is None and active(a, "final")],
            "intent": self.intents[count],
        }


def _intents(physical) -> list[int | None]:
    """Trace the operation in flight after each admitted record, including bridges."""
    trace: list[int | None] = [None]
    active = None
    for receipt, offset in zip(physical.receipts, physical.offsets):
        event = receipt["event"]
        if event == ledger.APPEND_INTENT_EVENT:
            active = receipt
        elif event == ledger.ABANDONMENT_EVENT:
            # A residue bridge leaves the operation in flight. For a contiguous
            # quarantine use the scanner's malformed-target exception verbatim.
            if active is not None and receipt["residue_start_offset"] == offset:
                _, active = ledger._control_state_admits(
                    receipt, receipts=(), offset=offset, active_intent=active,
                    protocol_active=True, expected_sequence=receipt["sequence"],
                    predecessor_digest=receipt["predecessor_digest"],
                )
        else:
            active = None
        trace.append(active["sequence"] if active is not None else None)
    return trace


def _claim_matches(row, session, receipts, positions) -> bool:
    """Only show a claim for the next slot of an open, matching session."""
    at = row["sequence"]
    if (session is None or at <= session.capability_sequence
            or (session.abort_receipt_digest and at >= positions[session.abort_receipt_digest])
            or not ledger._session_identity_matches(row, receipts[session.capability_sequence - 1])):
        return False
    completed = sum(item.sequence < at for item in session.finalized_slots.values())
    return (completed < len(session.declared_slots)
            and row["slot"] == session.declared_slots[completed]
            and row["attempt_id"] == session.slot_attempt_ids[row["slot"]])


def _scan(raw: bytes, identities: _Identities) -> _History | None:
    try:
        physical = ledger._scan_physical_ledger(raw)
        receipts = physical.receipts
        observations, sessions, reasons = ledger._attempts_and_observations(receipts)
    except (TypeError, ValueError, KeyError, IndexError, OverflowError, RecursionError):
        # Some malformed JSON types, numeric tokens or nesting depths prevent
        # even a prefix result. Do not infer genesis or echo parser details.
        return None
    reasons.update(physical.reasons)
    if any(not raw.startswith(ledger.canonical_json_bytes(row) + b"\n", offset)
           for row, offset in zip(receipts, physical.offsets)):
        reasons.add("noncanonical")

    # The reducer deliberately withholds open-session completions from its
    # observation list. Use its session tables for those coordinates too.
    by_open = {session.capability_sequence: session for session in sessions}
    by_session = {session.session_id: session for session in sessions}
    finalized: dict[int, int | None] = {
        row.sequence: None for row in observations if row.bracket_session_id is None
    }
    finalized.update((row.sequence, session.capability_sequence)
                     for session in sessions for row in session.finalized_slots.values())
    positions = {row["receipt_digest"]: row["sequence"] for row in receipts}
    attempts, windows = [], []
    reserved = {}

    def reserve(at, fields, slot=None, status="pending"):
        attempt, epoch, t1 = identities.identity(fields)
        item = dict(at=at, slot=slot, claim=None, final=None, attempt=attempt,
                    content=None, epoch=epoch, t1=t1, disposition=status)
        attempts.append(item)
        reserved.setdefault((at if slot is not None else None, fields["attempt_id"]), item)

    for row in receipts:
        event, at = row["event"], row["sequence"]
        if event in _RESERVATIONS:
            reserve(at, row)
        elif event == ledger.BRACKET_SESSION_OPEN_EVENT:
            declared = ledger.declared_slots_of_open_receipt(row)
            session = by_open.get(at)
            state, terminal = "open", None
            if session is not None:
                state = session.state
                if state == "finalized":
                    terminal = session.finalized_slots[session.terminal_slot].sequence
                elif state == "aborted":
                    terminal = positions[session.abort_receipt_digest]
            windows.append(dict(at=at, kind=ledger.session_kind_of_open_receipt(row),
                                declared=len(declared), state=state, terminal=terminal))
            for index, slot in enumerate(declared, 1):
                reserve(at, row["slots"][slot], index, "unused" if state == "aborted" else "reserved")
        elif event == ledger.BRACKET_SESSION_SLOT_CLAIM_EVENT:
            session = by_session.get(row["session_id"])
            if _claim_matches(row, session, receipts, positions):
                item = reserved[session.capability_sequence, row["attempt_id"]]
                if item["claim"] is None:
                    item["claim"] = at
        elif event in _FINALS:
            content, disposition = identities.finalize(row)
            if at in finalized:
                item = reserved[finalized[at], row["attempt_id"]]
                item.update(final=at, content=content, disposition=disposition)
    digests = [ledger.GENESIS_DIGEST, *(row["receipt_digest"] for row in receipts)]
    return _History(digests, _intents(physical), attempts, windows, sorted(reasons))


def _source(export: _Export, history: _History | None, baseline: _Pin) -> _Row:
    raw, committed, working = export
    pin = _pin(committed)
    if pin is None:
        relation = "missing" if committed is None else "invalid"
    else:
        relation = "unavailable" if history is None else history.relation(pin)
    if _pin(working) is None:
        same = "missing" if working is None else "invalid"
    elif pin is None:
        same = "unavailable"
    else:
        same = "identical" if working == committed else "different"
    result = dict(committed=None if pin is None else pin[0], pin_relation=relation, working_pin=same)
    if history is None:
        issue = "missing" if raw is None else "calibration_ledger_malformed"
        return dict(result, head=None, baseline=None, state=None, issues=[issue], sessions=[], attempts=[])
    return dict(result, head=history.head, baseline=history.contains(baseline),
                state=history.state(history.head), issues=list(history.issues),
                sessions=[dict(s) for s in history.sessions], attempts=[dict(a) for a in history.attempts])


def _pair(left: _History | None, right: _History | None) -> _Row:
    if left is None or right is None:
        return dict(common=None, relation="unavailable", state=None)
    common = left.head if left is right else 0
    limit = min(left.head, right.head)
    while common < limit and left.digests[common + 1] == right.digests[common + 1]:
        common += 1
    if left.head == right.head == common:
        relation = "equal"
    elif left.head == common:
        relation = "left_prefix"
    elif right.head == common:
        relation = "right_prefix"
    else:
        relation = "fork"
    return dict(common=common, relation=relation, state=left.state(common))


def inventory_lineage(
    sources: Sequence[_Export], *, baseline: bytes, max_bytes: int, max_records: int, max_pairs: int,
) -> _Row:
    """Compare (ledger, committed pin, working pin) triples in input order.

    None means missing evidence. Limits count supplied triple bytes, physical
    lines per distinct ledger and unordered source pairs. Pin equality is
    relative to the admitted chain. Inspect issues even for an exact match.
    """
    exports = _check_inputs(sources, max_bytes, max_records, max_pairs)
    cutoff = _pin(baseline) if type(baseline) is bytes else None
    if cutoff is None:
        raise ValueError("lineage_input")
    identities = _Identities()
    histories: dict[bytes | None, _History | None] = {None: None}
    results = []
    for export in exports:
        raw = export[0]
        if raw not in histories:
            histories[raw] = _scan(raw, identities)
        results.append(_source(export, histories[raw], cutoff))

    pairs = []
    for i, j in combinations(range(len(exports)), 2):
        left, right = exports[i][0], exports[j][0]
        same = None if left is None or right is None else left == right
        pairs.append(dict(left=i, right=j, same_bytes=same, **_pair(histories[left], histories[right])))
    return dict(authority="unresolved", sources=results, pairs=pairs, **identities.conflicts())
