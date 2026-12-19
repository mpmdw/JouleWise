"""Named-session joins: one session, one reservation, one consistent view.

Synthetic and offline. Sessions, receipts and observations are built in memory
from the ledger's own dataclasses. Nothing is appended, loaded, mounted or read
from Git. The frozen battery replay is replaced at its single entry and the
member reader is a counting stand-in, so no evidence file exists or is opened.

The named session must agree with its own opening and listed rows.
Every class carries admissible controls that must keep passing.
"""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise import authentication_io, battery_float
from joulewise import calibration_ledger as ledger
from joulewise import followup_calibration as followup
from joulewise.calibration_bracketing import REVISION_FIVE_EPOCH
from scripts import epoch_equivalence_check as equivalence
from scripts import issue_epoch_continuation as continuation

REVISION_FIVE = dict(REVISION_FIVE_EPOCH)                    # 25G83
OTHER_OLD = {**REVISION_FIVE, "os_build": "25G72"}           # an older build S9 may judge
RESTRICTED = {**REVISION_FIVE, "os_build": "25G429"}
REGISTRATION = "6" * 64
ENVELOPE = {"level_screen_s": "1", "bracket_screen_s": "1"}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def t1(epoch):
    return {**epoch, "mlx_version": "0.31.2", "powermetrics_sha256": "e" * 64}


def night(name, *, epoch, declared=12, filled=None, first=1):
    """One terminal derivation session and the snapshot that holds only it."""
    slots = tuple(f"d{index:02d}" for index in range(1, declared + 1))
    filled = declared if filled is None else filled
    attempts = {slot: f"{name}-{slot}" for slot in slots}
    opening = {
        "sequence": first, "event": ledger.BRACKET_SESSION_OPEN_EVENT, "session_id": name,
        "session_kind": ledger.SESSION_KIND_DERIVATION, "declared_slots": list(slots),
        "receipt_digest": sha(name + " open"),
        "slots": {slot: {"attempt_id": attempt, "identity_epoch": dict(epoch), "t1_bindings": t1(epoch)}
                  for slot, attempt in attempts.items()}}
    receipts, rows = [opening], {}
    for offset, slot in enumerate(slots[:filled], 1):
        attempt = attempts[slot]
        digests = {"manifest.json": sha(attempt + " manifest"),
                   "instrument_evidence.json": sha(attempt + " evidence")}
        rows[slot] = ledger.LedgerObservation(
            sequence=first + offset, receipt_digest=sha(attempt + " final"), attempt_id=attempt,
            content_id=ledger.content_id_from_artifact_hashes(digests), artifact_sha256=digests,
            identity_epoch=dict(epoch), t1_bindings=t1(epoch), capture_wall_time_s=None,
            exact_bound_lexeme_s="0.001", disposition="valid", custody_locator="/synthetic/" + attempt,
            bracket_session_id=name, bracket_slot=slot)
        receipts.append({
            "sequence": first + offset, "event": ledger.BRACKET_SESSION_FINALIZATION_EVENT,
            "session_id": name, "slot": slot, "attempt_id": attempt,
            "receipt_digest": rows[slot].receipt_digest,
            "identity_epoch": dict(epoch), "t1_bindings": t1(epoch)})
    abort = None
    if filled < declared:
        abort = sha(name + " abort")
        receipts.append({"sequence": first + filled + 1, "event": ledger.BRACKET_SESSION_ABORT_EVENT,
                         "session_id": name, "receipt_digest": abort})
    session = ledger.CalibrationBracketSession(
        session_id=name, window_id="w-" + name, plan_id="p-" + name, plan_sha256="d" * 64,
        evidence_root_id="synthetic", runs_root="/synthetic",
        capability_receipt_digest=opening["receipt_digest"], capability_sequence=first,
        slot_attempt_ids=attempts, state="aborted" if abort else "finalized", finalized_slots=rows,
        abort_receipt_digest=abort, abort_reason="window_exhausted" if abort else None,
        session_kind=ledger.SESSION_KIND_DERIVATION, declared_slots=slots)
    head = receipts[-1]
    snapshot = ledger.CalibrationLedgerSnapshot(
        ledger_schema=ledger.LEDGER_SCHEMA, ledger_path=Path("/synthetic/ledger"),
        head_sequence=head["sequence"], head_digest=head["receipt_digest"], receipts=tuple(receipts),
        observations=tuple(rows.values()), refusal_reasons=(), bracket_sessions=(session,),
        committed_head_sequence=head["sequence"], committed_head_digest=head["receipt_digest"])
    return session, snapshot


def joined(first, second):
    """The second night appended to the first as a later authentic extension."""
    head = second.receipts[-1]
    return replace(
        first, receipts=first.receipts + second.receipts,
        observations=first.observations + second.observations,
        bracket_sessions=first.bracket_sessions + second.bracket_sessions,
        head_sequence=head["sequence"], head_digest=head["receipt_digest"],
        committed_head_sequence=head["sequence"], committed_head_digest=head["receipt_digest"])


def view(snapshot, **changes):
    """A caller-built snapshot whose session map need not follow its session list."""
    fields = {name: getattr(snapshot, name) for name in (
        "ledger_schema", "ledger_path", "head_sequence", "head_digest", "receipts", "observations",
        "refusal_reasons", "bracket_sessions", "committed_head_sequence", "committed_head_digest")}
    fields.update(valid=True, bracket_session_by_id=dict(snapshot.bracket_session_by_id))
    fields.update(changes)
    return SimpleNamespace(**fields)


def without_last_slot(session):
    """The same session id with its last finalized slot left out."""
    last = list(session.finalized_slots)[-1]
    return replace(session, finalized_slots={
        slot: row for slot, row in session.finalized_slots.items() if slot != last})


def reopened(snapshot, change):
    """The snapshot with its first (opening) receipt replaced by change(opening)."""
    opening = json.loads(json.dumps(snapshot.receipts[0]))
    return replace(snapshot, receipts=(change(opening), *snapshot.receipts[1:]))


def restrict_unused(opening):
    last = list(opening["slots"])[-1]
    opening["slots"][last]["t1_bindings"] = t1(RESTRICTED)
    return opening


def drop_unused(opening):
    del opening["slots"][list(opening["slots"])[-1]]
    return opening


class EquivalenceWitnessJoin(unittest.TestCase):
    """S9: the judged session is the one named, with its whole reservation in view."""

    def setUp(self):
        self.session, self.snapshot = night("night", epoch=OTHER_OLD, declared=12, filled=6)
        self.reads = []

        def member(observation):
            self.reads.append(observation.attempt_id)
            return {"b_fiducial_s": observation.exact_bound_lexeme_s}, {}

        self.enterContext(patch.object(equivalence, "_read_member_evidence", side_effect=member))
        self.enterContext(patch.object(equivalence, "anchor_v3_replay_outcome", return_value=(True, None)))

    def evaluate(self, snapshot, name="night", session=None):
        self.reads.clear()
        return equivalence.evaluate_session(
            self.session if session is None else session, name, ENVELOPE, snapshot=snapshot)

    def assert_refused(self, snapshot, name="night", session=None):
        with self.assertRaises(equivalence.EquivalenceRefusal):
            self.evaluate(snapshot, name, session)
        self.assertEqual(self.reads, [], "no member evidence is read before the refusal")

    # ---- admissible controls ----

    def test_control_complete_old_night_is_judged(self):
        record = self.evaluate(self.snapshot)
        self.assertEqual((record["verdict"], record["m"], record["session"]["session_id"], len(self.reads)),
                         (equivalence.VERDICT_PASS, 6, "night", 6))

    def test_control_later_authentic_extension_stays_eligible(self):
        _, later = night("later", epoch=OTHER_OLD, declared=2, first=9)
        record = self.evaluate(joined(self.snapshot, later))
        self.assertEqual((record["verdict"], len(self.reads)), (equivalence.VERDICT_PASS, 6))

    def test_control_consistent_caller_view_is_judged(self):
        record = self.evaluate(view(self.snapshot))
        self.assertEqual((record["verdict"], len(self.reads)), (equivalence.VERDICT_PASS, 6))

    def test_control_existing_refusals_hold(self):
        self.assert_refused(None)
        self.assert_refused(reopened(self.snapshot, restrict_unused))
        self.assert_refused(replace(self.snapshot, refusal_reasons=("synthetic_refusal",)))
        self.assert_refused(self.snapshot, name="absent")

    # ---- alias: the map key is not the session's own id ----

    def test_alias_key_cannot_hide_the_sessions_own_restricted_reservation(self):
        hidden = reopened(self.snapshot, restrict_unused)
        self.assertTrue(followup.restricted_sessions(hidden, ["night"]))
        self.assert_refused(view(hidden, bracket_session_by_id={"alias": self.session}), name="alias")

    def test_alias_key_is_refused_even_on_a_clean_history(self):
        self.assert_refused(view(self.snapshot, bracket_session_by_id={"alias": self.session}), name="alias")

    # ---- the opening receipt is the only place unused reservations are recorded ----

    def test_missing_opening_receipt_refuses(self):
        for label, receipts in (("opening removed", self.snapshot.receipts[1:]), ("no receipts", ())):
            with self.subTest(case=label):
                self.assert_refused(replace(self.snapshot, receipts=receipts))

    def test_opening_that_omits_a_declared_slot_refuses(self):
        self.assert_refused(reopened(self.snapshot, drop_unused))

    def test_second_opening_for_the_same_session_refuses(self):
        extra = dict(self.snapshot.receipts[0], sequence=len(self.snapshot.receipts) + 1,
                     receipt_digest=sha("second open"))
        self.assert_refused(replace(self.snapshot, receipts=(*self.snapshot.receipts, extra)))

    # ---- duplicate and conflicting session views ----

    def test_two_different_session_objects_under_one_id_refuse(self):
        partial = without_last_slot(self.session)
        for label, sessions, judged in (("complete listed last", (partial, self.session), self.session),
                                        ("partial listed last", (self.session, partial), partial)):
            with self.subTest(case=label):
                self.assert_refused(replace(self.snapshot, bracket_sessions=sessions), session=judged)

    def test_session_list_and_session_map_must_agree(self):
        partial = without_last_slot(self.session)
        for label, sessions in (("list holds a different object", (partial,)), ("list is empty", ())):
            with self.subTest(case=label):
                self.assert_refused(view(self.snapshot, bracket_sessions=sessions,
                                         bracket_session_by_id={"night": self.session}))

    def test_finalized_row_missing_from_the_observation_list_refuses(self):
        self.assert_refused(replace(self.snapshot, observations=self.snapshot.observations[:-1]))

    def test_observation_coordinates_must_have_exact_integer_sequences(self):
        row, *rest = self.snapshot.observations
        changed = replace(row, sequence=float(row.sequence))
        self.assert_refused(replace(self.snapshot, observations=(changed, *rest)))

    def test_opening_position_must_bind_the_sessions_own_receipt(self):
        self.assert_refused(reopened(self.snapshot, lambda opening: {
            **opening, "receipt_digest": sha("another opening")}))

    def test_continuation_requires_the_same_consistent_view(self):
        args = SimpleNamespace(acceptance="/synthetic/prior", session_id="alias")
        snapshot = view(self.snapshot, bracket_session_by_id={"alias": self.session},
                        observation_by_attempt=self.snapshot.observation_by_attempt)
        with patch.object(continuation.acceptance_module, "load_calibration_acceptance_bound",
                          return_value={"artifact_role": "issued"}), \
             patch.object(continuation, "continuation_rule", return_value={}), \
             patch.object(continuation, "_load_snapshot", return_value=snapshot), \
             patch.object(continuation, "_read_member_evidence", side_effect=AssertionError) as reader:
            with self.assertRaises(continuation.ContinuationRefusal):
                continuation.derive_record(args)
        reader.assert_not_called()

    # ---- identifiers ----

    def test_unusable_session_name_is_a_refusal_not_an_error(self):
        for name in ("", " ", None, 5, ["night"], ("night",)):
            with self.subTest(name=name):
                key = name if isinstance(name, (str, int, tuple, type(None))) else "night"
                self.assert_refused(view(self.snapshot, bracket_session_by_id={key: self.session}), name=name)


class FollowupHarvestJoin(unittest.TestCase):
    """authenticate_harvest: the verdict binds one session object and one reservation."""

    def setUp(self):
        self.session, self.snapshot = night("night", epoch=REVISION_FIVE, declared=3, filled=2)
        self.replays = []
        self.record = {
            "schema": battery_float.VERDICT_SCHEMA, "policy_id": battery_float.POLICY_ID,
            "session_id": "night", "session_kind": self.session.session_kind,
            "session_state": self.session.state, "status": "pass",
            "ledger_head": {"sequence": self.snapshot.head_sequence, "head_digest": self.snapshot.head_digest}}
        raw = json.dumps(self.record, sort_keys=True).encode()

        def replay(root, *, session, preregistration_sha256):
            # Stand-in for the frozen replay at its one entry: the committed
            # record names the two attempts that were finalized.
            self.replays.append(session)
            return battery_float.AuthenticatedVerdict(
                session_id=session.session_id, preregistration_sha256=preregistration_sha256, status="pass",
                slots=tuple(battery_float.AuthenticatedSlot(
                    slot=slot, attempt_id=row.attempt_id, verdict="pass", reasons=(),
                    pre_raw_sha256=None, post_raw_sha256=None, pre_update_age_s=None,
                    post_update_age_s=None, delta_q_mah=None,
                    instrument_evidence_sha256=row.artifact_sha256["instrument_evidence.json"])
                    for slot, row in self.session.finalized_slots.items()),
                file_sha256=hashlib.sha256(raw).hexdigest(), commit="c" * 40)

        self.enterContext(patch.object(battery_float, "authenticate_committed_verdict", side_effect=replay))
        def committed_bytes(root, relative, **options):
            # Only this night's verdict file exists.
            if relative != battery_float.verdict_relative_path("night"):
                raise OSError("no such synthetic verdict")
            return raw

        self.enterContext(patch.object(authentication_io, "read_authentication_input_nofollow",
                                       side_effect=committed_bytes))
        self.enterContext(patch.object(authentication_io, "ensure_grammar_verdict", return_value=None))

    def authenticate(self, snapshot, name="night"):
        return followup.authenticate_harvest(
            Path("/synthetic"), snapshot=snapshot, session_id=name, preregistration_sha256=REGISTRATION)

    def assert_refused(self, snapshot, name="night"):
        with self.assertRaises(battery_float.BatteryVerdictRefusal):
            self.authenticate(snapshot, name)

    # ---- admissible controls ----

    def test_control_consistent_history_returns_the_recorded_verdict(self):
        for label, snapshot in (("ledger snapshot", self.snapshot), ("caller view", view(self.snapshot))):
            with self.subTest(case=label):
                verdict = self.authenticate(snapshot)
                self.assertEqual((verdict.status, [row.attempt_id for row in verdict.slots]),
                                 ("pass", ["night-d01", "night-d02"]))

    def test_control_later_authentic_extension_stays_eligible(self):
        _, later = night("later", epoch=REVISION_FIVE, declared=1, first=5)
        self.assertEqual(self.authenticate(joined(self.snapshot, later)).status, "pass")

    def test_control_existing_membership_refusals_hold(self):
        self.assert_refused(replace(self.snapshot, observations=self.snapshot.observations[:-1]))
        self.assert_refused(replace(self.snapshot, observations=(
            *self.snapshot.observations, self.snapshot.observations[0])))
        self.assert_refused(reopened(self.snapshot, lambda opening: {
            **opening, "slots": {**opening["slots"], "d03": {**opening["slots"]["d03"],
                                                               "attempt_id": "different"}}}))
        self.assert_refused(replace(self.snapshot, bracket_sessions=(
            self.session, without_last_slot(self.session))))
        self.assert_refused(self.snapshot, name="absent")

    # ---- alias, duplicates and conflicting views ----

    def test_alias_key_refuses_before_the_frozen_replay(self):
        self.assert_refused(view(self.snapshot, bracket_session_by_id={"alias": self.session}), name="alias")
        self.assertEqual(self.replays, [], "refused before the frozen replay")

    def test_control_alias_key_never_returns_a_verdict(self):
        # Today the exact-byte re-read under the named path stops an alias,
        # after the replay. This must keep holding whatever else changes.
        self.assert_refused(view(self.snapshot, bracket_session_by_id={"alias": self.session}), name="alias")

    def test_two_different_session_objects_under_one_id_refuse(self):
        self.assert_refused(replace(self.snapshot, bracket_sessions=(
            without_last_slot(self.session), self.session)))

    def test_session_list_and_session_map_must_agree(self):
        for label, sessions in (("list holds a different object", (without_last_slot(self.session),)),
                                ("list is empty", ())):
            with self.subTest(case=label):
                self.assert_refused(view(self.snapshot, bracket_sessions=sessions,
                                         bracket_session_by_id={"night": self.session}))

    # ---- identifiers in the reservation ----

    def test_unused_reservation_needs_a_usable_attempt_identifier(self):
        for label, attempt in (("blank", " "), ("missing", None), ("not text", 7)):
            with self.subTest(attempt=label):
                snapshot = reopened(self.snapshot, lambda opening: {
                    **opening, "slots": {**opening["slots"], "d03": {**opening["slots"]["d03"],
                                                                       "attempt_id": attempt}}})
                session = replace(self.session, slot_attempt_ids={**self.session.slot_attempt_ids,
                                                                  "d03": attempt})
                self.session = session
                try:
                    self.assert_refused(replace(snapshot, bracket_sessions=(session,)))
                finally:
                    self.session = self.snapshot.bracket_sessions[0]

    def test_opening_receipt_sequence_must_be_an_exact_integer(self):
        for label, sequence in (("boolean", True), ("float", 1.0)):
            with self.subTest(sequence=label):
                self.assert_refused(reopened(self.snapshot, lambda opening: {**opening, "sequence": sequence}))

    def test_ledger_refusal_cannot_be_hidden_by_a_valid_flag(self):
        self.assert_refused(view(self.snapshot, refusal_reasons=("synthetic",)))
        self.assertEqual(self.replays, [])
