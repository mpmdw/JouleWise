"""Refusals and custody checks for calibration follow-ups. No issuance authority."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from joulewise import authentication_io, battery_float, calibration_ledger as ledger


def restricted_build(epoch: Mapping[str, Any], t1: Mapping[str, Any]) -> bool:
    """Missing, malformed and restricted build identities cannot authorize a legacy read."""
    for binding in (epoch, t1):
        if not isinstance(binding, Mapping):
            return True
        build = binding.get("os_build")
        if not isinstance(build, str) or not build.strip() or build.strip().upper() == "25G429":
            return True
    return False


def restricted_metadata(value: Any) -> bool:
    """Look for the build even outside the expected registration and catalog fields."""
    if isinstance(value, Mapping):
        if "os_build" in value and restricted_build(value, value):
            return True
        return any(restricted_metadata(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(restricted_metadata(v) for v in value)
    return False


def restricted_sessions(snapshot: ledger.CalibrationLedgerSnapshot,
                        session_ids: Sequence[str] | None = None) -> bool:
    """Scan either named reservations or every possible registration input, without I/O."""
    named = None if session_ids is None else set(session_ids)
    try:
        for receipt in snapshot.receipts:
            if named is not None and receipt.get("session_id") not in named:
                continue
            if receipt.get("event") == ledger.BRACKET_SESSION_OPEN_EVENT:
                slots = receipt["slots"]
                if not slots or not isinstance(slots, Mapping):
                    return True
                for slot in slots.values():
                    if restricted_build(slot["identity_epoch"], slot["t1_bindings"]):
                        return True
            elif receipt.get("event") == ledger.BRACKET_SESSION_FINALIZATION_EVENT:
                if restricted_build(receipt["identity_epoch"], receipt["t1_bindings"]):
                    return True
            elif named is None and restricted_metadata(receipt):
                return True
        return any(restricted_build(row.identity_epoch, row.t1_bindings)
                   for row in snapshot.observations
                   if named is None or row.bracket_session_id in named)
    except (AttributeError, KeyError, TypeError, RecursionError):
        return True


def terminal_in_prefix(
    snapshot: ledger.CalibrationLedgerSnapshot,
    session: ledger.CalibrationBracketSession,
    sequence: int,
    digest: str,
) -> bool:
    """Bind to an actual prefix of the checked physical chain, allowing later appends."""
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
        terminal = session.abort_receipt_digest
        event = ledger.BRACKET_SESSION_ABORT_EVENT
    else:
        return False
    return bool(terminal) and any(
        receipt.get("receipt_digest") == terminal
        and receipt.get("session_id") == session.session_id
        and receipt.get("event") == event
        and (session.state == "aborted" or receipt.get("slot") == session.terminal_slot)
        for receipt in snapshot.receipts[session.capability_sequence:sequence]
    )


def _same_attempts(
    snapshot: ledger.CalibrationLedgerSnapshot,
    session: ledger.CalibrationBracketSession,
    verdict: battery_float.AuthenticatedVerdict,
) -> bool:
    """Bind the full reservation, including unused slots, and every recorded attempt."""
    if (not session.finalized_slots or session.capability_sequence <= 0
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
    finalized = {slot: row.attempt_id for slot, row in session.finalized_slots.items()}
    if (reserved != session.slot_attempt_ids or len(verdict.slots) != len(finalized)
            or {row.slot: row.attempt_id for row in verdict.slots} != finalized
            or set(finalized) != set(declared[:len(finalized)])
            or (session.state == "finalized") != (len(finalized) == len(declared))):
        return False
    for slot, row in session.finalized_slots.items():
        if (row.bracket_session_id != session.session_id or row.bracket_slot != slot
                or row.attempt_id != reserved[slot] or row.sequence <= session.capability_sequence
                or not ledger._physical_chain_contains_pin(snapshot.receipts, (
                    row.sequence, row.receipt_digest))):
            return False
        receipt = snapshot.receipts[row.sequence - 1]
        if (receipt["event"] != ledger.BRACKET_SESSION_FINALIZATION_EVENT
                or receipt["session_id"] != session.session_id
                or receipt["slot"] != slot or receipt["attempt_id"] != row.attempt_id):
            return False
    return True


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
        session = snapshot.bracket_session_by_id.get(session_id)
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
