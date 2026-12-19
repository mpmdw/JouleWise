"""Refusals and custody checks for calibration follow-ups. No issuance authority."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import hashlib
import json
from pathlib import Path
from typing import Any

from joulewise import authentication_io, battery_float, calibration_ledger as ledger

_MAX_METADATA_DEPTH = 128
_MISSING = object()


def _is_non_string_iterable(value: Any) -> bool:
    return (not isinstance(value, (str, bytes, bytearray, memoryview, Mapping))
            and isinstance(value, Iterable))


def usable_identifier(value: Any) -> bool:
    """Return True only for a non-empty, non-blank string identifier."""
    return isinstance(value, str) and bool(value.strip())


def restricted_build(epoch: Mapping[str, Any], t1: Mapping[str, Any]) -> bool:
    """Missing, malformed and restricted build identities cannot authorize a legacy read."""
    for binding in (epoch, t1):
        if not isinstance(binding, Mapping):
            return True
        build = binding.get("os_build")
        if not isinstance(build, str) or not build.strip() or "25g429" in build.casefold():
            return True
    return False


def restricted_metadata(value: Any) -> bool:
    """Look for the build even outside the expected registration and catalog fields."""
    def unsupported(node: Any) -> bool:
        return (not isinstance(node, (str, bytes)) and
                (isinstance(node, Iterable) or hasattr(type(node), "__getitem__")))

    # A Mapping's values() may implement lookup of every scalar. Walk
    # metadata first, without looking up a lazy member's bound. A deferred
    # scalar also cannot smuggle a container through the metadata pass.
    deferred = []

    def children_of(mapping):
        for key in mapping:
            if key == "b_fiducial_s":
                deferred.append(mapping)
            else:
                yield mapping[key]

    try:
        if not isinstance(value, (Mapping, list, tuple)):
            return unsupported(value)
        active: set[int] = set()
        # Maps id(container) -> (container, max_child_depth) once proven clean.
        # Retaining the container prevents id() reuse during traversal and avoids
        # exponential re-traversal on shared DAG structures.
        checked: dict[int, tuple[Any, int]] = {}
        # Stack frame: [container, child_iterator, max_child_height]
        stack: list[list[Any]] = []

        def enter(node: Any) -> bool:
            marker = id(node)
            depth = len(stack)
            if marker in active or depth >= _MAX_METADATA_DEPTH:
                return True
            cached = checked.get(marker)
            if cached is not None:
                sub_height = cached[1]
                if depth + sub_height >= _MAX_METADATA_DEPTH:
                    return True
                if stack:
                    stack[-1][2] = max(stack[-1][2], sub_height + 1)
                return False
            if isinstance(node, Mapping):
                if "os_build" in node and restricted_build(node, node):
                    return True
                children = iter(node.values()) if isinstance(node, dict) else children_of(node)
            else:
                children = iter(node)
            active.add(marker)
            stack.append([node, children, 0])
            return False

        if enter(value):
            return True
        while stack:
            node, children, sub_height = stack[-1]
            child = next(children, _MISSING)
            if child is _MISSING:
                stack.pop()
                marker = id(node)
                active.discard(marker)
                checked[marker] = (node, sub_height)
                if stack:
                    stack[-1][2] = max(stack[-1][2], sub_height + 1)
                continue
            if isinstance(child, (Mapping, list, tuple)):
                if enter(child):
                    return True
            elif unsupported(child):
                return True
        return any(unsupported(owner["b_fiducial_s"]) for owner in deferred)
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return True


def restricted_observation(row: Any) -> bool:
    """Refuse missing, malformed or restricted build identity on an observation."""
    try:
        return (restricted_build(row.identity_epoch, row.t1_bindings)
                or restricted_metadata(row.identity_epoch)
                or restricted_metadata(row.t1_bindings))
    except (AttributeError, KeyError, TypeError, RecursionError):
        return True


def restricted_session_objects(sessions: Iterable[Any]) -> bool:
    """Check every finalized observation carried on supplied session objects.

    A session object does not retain opening-receipt epochs for unused
    reservations; this supplements, and never replaces, the whole-snapshot gate.
    """
    try:
        if not _is_non_string_iterable(sessions):
            return True
        for session in sessions:
            slots = session.finalized_slots
            if not isinstance(slots, Mapping):
                return True
            if any(restricted_observation(row) for row in slots.values()):
                return True
        return False
    except (AttributeError, KeyError, TypeError, RecursionError):
        return True


def restricted_sessions(snapshot: ledger.CalibrationLedgerSnapshot,
                        session_ids: Sequence[str] | None = None) -> bool:
    """Scan either named reservations or every possible registration input, without I/O."""
    try:
        if session_ids is None:
            named: set[str] | None = None
        else:
            if (not isinstance(session_ids, Sequence)
                    or isinstance(session_ids, (str, bytes, bytearray, memoryview))):
                return True
            named = set()
            for name in session_ids:
                if not usable_identifier(name):
                    return True
                named.add(name)
        receipts = snapshot.receipts
        if not _is_non_string_iterable(receipts):
            return True
        for receipt in receipts:
            if named is not None and receipt.get("session_id") not in named:
                continue
            if receipt.get("event") == ledger.BRACKET_SESSION_OPEN_EVENT:
                slots = receipt["slots"]
                if not slots or not isinstance(slots, Mapping):
                    return True
                for slot in slots.values():
                    if (restricted_build(slot["identity_epoch"], slot["t1_bindings"])
                            or restricted_metadata(slot["identity_epoch"])
                            or restricted_metadata(slot["t1_bindings"])):
                        return True
                if restricted_metadata(receipt):
                    return True
            elif receipt.get("event") == ledger.BRACKET_SESSION_FINALIZATION_EVENT:
                if (restricted_build(receipt["identity_epoch"], receipt["t1_bindings"])
                        or restricted_metadata(receipt["identity_epoch"])
                        or restricted_metadata(receipt["t1_bindings"])
                        or restricted_metadata(receipt)):
                    return True
            elif restricted_metadata(receipt):
                return True
        observations = snapshot.observations
        if not _is_non_string_iterable(observations):
            return True
        if any(restricted_observation(row)
               for row in observations
               if named is None or row.bracket_session_id in named):
            return True
        sessions = snapshot.bracket_sessions
        if not _is_non_string_iterable(sessions):
            return True
        selected = [
            session for session in sessions
            if named is None or session.session_id in named
        ]
        if restricted_session_objects(selected):
            return True
        by_id = getattr(snapshot, "bracket_session_by_id", None)
        if by_id is not None:
            if not isinstance(by_id, Mapping):
                return True
            mapped = [
                session for key, session in by_id.items()
                if named is None or key in named or session.session_id in named
            ]
            if restricted_session_objects(mapped):
                return True
        return False
    except (AttributeError, KeyError, TypeError, RecursionError):
        return True


def terminal_in_prefix(
    snapshot: ledger.CalibrationLedgerSnapshot,
    session: ledger.CalibrationBracketSession,
    sequence: int,
    digest: str,
) -> bool:
    """Bind to an actual prefix of the checked physical chain, allowing later appends."""
    try:
        first = session.capability_sequence
        committed = snapshot.committed_head_sequence
        if (type(sequence) is not int or type(first) is not int or type(committed) is not int
                or not 0 < first < sequence <= committed <= snapshot.head_sequence
                or not ledger._physical_chain_contains_pin(snapshot.receipts, (sequence, digest))
                or not ledger._physical_chain_contains_pin(snapshot.receipts, (
                    first, session.capability_receipt_digest))
                or not ledger._physical_chain_contains_pin(snapshot.receipts, (
                    committed, snapshot.committed_head_digest))):
            return False
        opening = snapshot.receipts[first - 1]
        if (opening.get("event") != ledger.BRACKET_SESSION_OPEN_EVENT
                or opening.get("session_id") != session.session_id):
            return False
        if session.state == "finalized":
            last = session.finalized_slots.get(session.terminal_slot)
            if last is None:
                return False
            terminal = last.receipt_digest
            event = ledger.BRACKET_SESSION_FINALIZATION_EVENT
        elif session.state == "aborted":
            last = None
            terminal = session.abort_receipt_digest
            event = ledger.BRACKET_SESSION_ABORT_EVENT
        else:
            return False
        if not terminal:
            return False
        terminal_indices = [
            index
            for index, receipt in enumerate(snapshot.receipts[first:sequence], first + 1)
            if receipt.get("receipt_digest") == terminal
            and receipt.get("session_id") == session.session_id
            and receipt.get("event") == event
            and type(receipt.get("sequence")) is int
            and receipt.get("sequence") == index
            and (session.state == "aborted"
                 or (receipt.get("slot") == session.terminal_slot
                     and receipt.get("attempt_id") == last.attempt_id))
        ]
        if len(terminal_indices) != 1:
            return False
        terminal_index = terminal_indices[0]
        # Every finalized slot must appear in strict declared order within
        # (first, terminal_index] (strictly before abort, and ending at terminal_slot).
        slot_indices: dict[str, int] = {}
        for slot, row in session.finalized_slots.items():
            matches = [
                index
                for index, receipt in enumerate(snapshot.receipts[first:terminal_index], first + 1)
                if receipt.get("event") == ledger.BRACKET_SESSION_FINALIZATION_EVENT
                and receipt.get("session_id") == session.session_id
                and receipt.get("slot") == slot
                and receipt.get("attempt_id") == row.attempt_id
                and receipt.get("receipt_digest") == row.receipt_digest
                and type(receipt.get("sequence")) is int
                and receipt.get("sequence") == index
            ]
            if len(matches) != 1:
                return False
            idx = matches[0]
            if session.state == "aborted":
                if not idx < terminal_index:
                    return False
            elif slot == session.terminal_slot:
                if idx != terminal_index:
                    return False
            elif not idx < terminal_index:
                return False
            slot_indices[slot] = idx
        declared = session.declared_slots
        if (set(slot_indices) != set(declared[:len(slot_indices)])
                or (session.state == "finalized" and len(slot_indices) != len(declared))):
            return False
        ordered_indices = [slot_indices[slot] for slot in declared[:len(slot_indices)]]
        if any(earlier >= later for earlier, later in zip(ordered_indices, ordered_indices[1:])):
            return False
        slot_index_set = set(ordered_indices)
        for index, receipt in enumerate(snapshot.receipts, 1):
            if receipt.get("session_id") != session.session_id:
                continue
            kind = receipt.get("event")
            if kind == ledger.BRACKET_SESSION_OPEN_EVENT and index != first:
                return False
            if kind == ledger.BRACKET_SESSION_FINALIZATION_EVENT and index not in slot_index_set:
                return False
            if kind == ledger.BRACKET_SESSION_ABORT_EVENT:
                if session.state != "aborted" or index != terminal_index:
                    return False
        return True
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
        return False


def _same_attempts(
    snapshot: ledger.CalibrationLedgerSnapshot,
    session: ledger.CalibrationBracketSession,
    verdict: battery_float.AuthenticatedVerdict,
) -> bool:
    """Bind the full reservation, including unused slots, and every recorded attempt."""
    try:
        if (not session.finalized_slots or type(session.capability_sequence) is not int
                or session.capability_sequence <= 0
                or not ledger._physical_chain_contains_pin(snapshot.receipts, (
                    session.capability_sequence, session.capability_receipt_digest))):
            return False
        opening = snapshot.receipts[session.capability_sequence - 1]
        declared = session.declared_slots
        if (opening["event"] != ledger.BRACKET_SESSION_OPEN_EVENT
                or opening["session_id"] != session.session_id
                or ledger.session_kind_of_open_receipt(opening) != session.session_kind
                or ledger.declared_slots_of_open_receipt(opening) != declared
                or set(opening["slots"]) != set(declared)):
            return False
        reserved = {slot: opening["slots"][slot]["attempt_id"] for slot in declared}
        if len(set(reserved.values())) != len(declared):
            return False
        finalized = {slot: row.attempt_id for slot, row in session.finalized_slots.items()}
        if (reserved != session.slot_attempt_ids or len(verdict.slots) != len(finalized)
                or {row.slot: row.attempt_id for row in verdict.slots} != finalized
                or set(finalized) != set(declared[:len(finalized)])
                or (session.state == "finalized") != (len(finalized) == len(declared))):
            return False
        expected_rows: set[tuple[str, str, int, str]] = set()
        previous_sequence = session.capability_sequence
        for slot in declared[:len(finalized)]:
            row = session.finalized_slots[slot]
            if (row.bracket_session_id != session.session_id or row.bracket_slot != slot
                    or row.attempt_id != reserved[slot]
                    or type(row.sequence) is not int
                    or row.sequence <= previous_sequence
                    or not ledger._physical_chain_contains_pin(snapshot.receipts, (
                        row.sequence, row.receipt_digest))):
                return False
            previous_sequence = row.sequence
            receipt = snapshot.receipts[row.sequence - 1]
            if (receipt["event"] != ledger.BRACKET_SESSION_FINALIZATION_EVENT
                    or receipt["session_id"] != session.session_id
                    or receipt["slot"] != slot or receipt["attempt_id"] != row.attempt_id):
                return False
            expected_rows.add((slot, row.attempt_id, row.sequence, row.receipt_digest))
        reserved_attempts = set(reserved.values())
        session_observations = [
            row for row in snapshot.observations
            if row.bracket_session_id == session.session_id or row.attempt_id in reserved_attempts
        ]
        # Compare only membership and receipt coordinates. Equality on a
        # complete observation would consult the stored bound lexeme.
        observation_rows = [
            (row.bracket_slot, row.attempt_id, row.sequence, row.receipt_digest)
            for row in session_observations
            if row.bracket_session_id == session.session_id and type(row.sequence) is int
        ]
        if (len(session_observations) != len(expected_rows)
                or len(observation_rows) != len(expected_rows)
                or set(observation_rows) != expected_rows):
            return False
        receipt_rows = [
            (receipt.get("slot"), receipt.get("attempt_id"), index, receipt.get("receipt_digest"))
            for index, receipt in enumerate(snapshot.receipts, 1)
            if receipt.get("event") == ledger.BRACKET_SESSION_FINALIZATION_EVENT
            and (receipt.get("session_id") == session.session_id
                 or receipt.get("attempt_id") in reserved_attempts)
        ]
        if (len(receipt_rows) != len(expected_rows)
                or set(receipt_rows) != expected_rows
                or any(snapshot.receipts[index - 1].get("session_id") != session.session_id
                       or type(snapshot.receipts[index - 1].get("sequence")) is not int
                       or snapshot.receipts[index - 1].get("sequence") != index
                       for _, _, index, _ in receipt_rows)):
            return False
        return True
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
        return False


def consistent_named_session(snapshot: Any, session_id: Any) -> Any | None:
    """Return the one session a name identifies in every supplied view, else None.

    A loader builds the session map, the session list, the opening receipt and
    the observation list from the same receipts. A direct caller may not have.
    This reads identifiers, slot names and receipt coordinates only. It opens
    nothing and never compares whole observations, which would consult a bound.
    """
    try:
        if not usable_identifier(session_id):
            return None
        by_id = snapshot.bracket_session_by_id
        listed = snapshot.bracket_sessions
        receipts = snapshot.receipts
        observations = snapshot.observations
        if (not isinstance(by_id, Mapping) or not _is_non_string_iterable(listed)
                or not _is_non_string_iterable(receipts)
                or not _is_non_string_iterable(observations)):
            return None
        session = by_id.get(session_id)
        if session is None or session.session_id != session_id:
            return None
        # The name is the session's own identifier, once in the map and once in the list.
        if [key for key, item in by_id.items()
                if item is session or item.session_id == session_id] != [session_id]:
            return None
        same = [item for item in listed if item is session or item.session_id == session_id]
        if len(same) != 1 or same[0] is not session:
            return None
        # Exactly one opening, at the capability sequence, declaring every slot.
        first = session.capability_sequence
        declared = session.declared_slots
        if (type(first) is not int or first <= 0 or not _is_non_string_iterable(declared)):
            return None
        declared = tuple(declared)
        if (not declared or len(set(declared)) != len(declared)
                or not all(usable_identifier(slot) for slot in declared)):
            return None
        openings = [
            (index, receipt) for index, receipt in enumerate(receipts, 1)
            if receipt.get("event") == ledger.BRACKET_SESSION_OPEN_EVENT
            and receipt.get("session_id") == session_id
        ]
        if len(openings) != 1:
            return None
        index, opening = openings[0]
        slots = opening["slots"]
        if (index != first or type(opening.get("sequence")) is not int
                or opening["sequence"] != first
                or not usable_identifier(session.capability_receipt_digest)
                or opening["receipt_digest"] != session.capability_receipt_digest
                or ledger.declared_slots_of_open_receipt(opening) != declared
                or not isinstance(slots, Mapping) or len(slots) != len(declared)
                or set(slots) != set(declared)):
            return None
        reserved = {slot: slots[slot]["attempt_id"] for slot in declared}
        if (not all(usable_identifier(attempt) for attempt in reserved.values())
                or len(set(reserved.values())) != len(declared)
                or not isinstance(session.slot_attempt_ids, Mapping)
                or dict(session.slot_attempt_ids) != reserved):
            return None
        # The finalized rows are exactly the listed observations for this session.
        finalized = session.finalized_slots
        if not isinstance(finalized, Mapping):
            return None
        expected = set()
        for slot, row in finalized.items():
            if (slot not in reserved or row.bracket_slot != slot
                    or row.bracket_session_id != session_id
                    or row.attempt_id != reserved[slot]
                    or type(row.sequence) is not int or not usable_identifier(row.receipt_digest)):
                return None
            expected.add((slot, row.attempt_id, row.sequence, row.receipt_digest))
        attempts = set(reserved.values())
        listed_rows = [
            row for row in observations
            if row.bracket_session_id == session_id or row.attempt_id in attempts
        ]
        found = [
            (row.bracket_slot, row.attempt_id, row.sequence, row.receipt_digest)
            for row in listed_rows if row.bracket_session_id == session_id and type(row.sequence) is int
        ]
        if (len(listed_rows) != len(expected) or len(found) != len(expected)
                or set(found) != expected):
            return None
        return session
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
        return None


def authenticate_harvest(
    root: Path | str, *, snapshot: ledger.CalibrationLedgerSnapshot,
    session_id: str, preregistration_sha256: str,
) -> battery_float.AuthenticatedVerdict:
    """Check a committed battery verdict against its terminal session and ledger.

    The recorded status governs, including a non-pass. This authenticates no
    registration or comparison and grants no permission to read member values.
    """
    def refuse(reason: str) -> battery_float.BatteryVerdictRefusal:
        return battery_float.BatteryVerdictRefusal("record_unauthenticated", session_id, reason)

    try:
        # A refusal list binds whatever validity flag a caller also supplies, and
        # the name must identify one consistent session before the replay.
        session = (None if snapshot.refusal_reasons
                   else consistent_named_session(snapshot, session_id))
        if (not snapshot.valid or snapshot.ledger_schema != ledger.LEDGER_SCHEMA
                or session is None or session.session_kind != ledger.SESSION_KIND_DERIVATION
                or session.state not in ("finalized", "aborted") or not session.finalized_slots):
            raise refuse("requires a terminal derivation session in a valid ledger")
        verdict = battery_float.authenticate_committed_verdict(
            root, session=session, preregistration_sha256=preregistration_sha256,
        )
        # The frozen result omits the policy, state and ledger pin. Consume
        # those fields only from the exact bytes authenticated by the seam.
        label = "follow-up battery harvest verdict"
        raw = authentication_io.read_authentication_input_nofollow(
            root, battery_float.verdict_relative_path(session_id), grammar="json", label=label,
        )
        if hashlib.sha256(raw).hexdigest() != verdict.file_sha256:
            raise refuse("verdict bytes changed during authentication")
        authentication_io.ensure_grammar_verdict(raw, verdict.file_sha256, "json", False, label)
        record = json.loads(raw)
        if (record["policy_id"] != battery_float.POLICY_ID
                or record["session_kind"] != session.session_kind
                or record["session_state"] != session.state
                or not _same_attempts(snapshot, session, verdict)):
            raise refuse("policy, session or attempt mismatch")
        head = record["ledger_head"]
        if not terminal_in_prefix(snapshot, session, head["sequence"], head["head_digest"]):
            raise refuse("verdict ledger prefix does not authenticate terminal session")
        return verdict
    except (authentication_io.V2AuthenticationInputError, AttributeError, IndexError,
            KeyError, OSError, TypeError, ValueError, RecursionError) as error:
        raise refuse("missing or malformed harvest evidence") from error
