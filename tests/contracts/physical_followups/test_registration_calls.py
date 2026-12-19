"""The registration boundary also applies to direct calls on synthetic histories."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from joulewise import battery_float, followup_calibration as guard
from scripts import issue_calibration_acceptance_generation as issuer
from tests import test_acc_25g83_rev6 as rev6
from tests.contracts.physical_followups.test_calibration_25g429 import (
    GOOD, LEGACY_DIGEST, SESSION, SUCCESSOR, fixture, snapshot,
)


class DirectCalls(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()

    def ledger(self, *, build=None, slots=1, **extra):
        epoch = fixture.TARGET_EPOCH if build is None else build
        files = fixture.build_derivation_ledger(
            self.folder / "fixture", [GOOD] * slots, verdict_records=True,
            session_epoch=epoch, t1_bindings={**fixture.T1_BINDINGS, **epoch}, **extra)
        return files["root"], snapshot(files)

    def test_direct_battery_rejects_restricted_or_malformed_target(self):
        root, state = self.ledger()
        with patch.object(battery_float, "authenticate_committed_verdict",
                          wraps=battery_float.authenticate_committed_verdict) as replay:
            for target in (SUCCESSOR, {}, None, {**SUCCESSOR, "os_build": " 25g429 "}):
                with self.subTest(target=target), self.assertRaises(issuer.PrepareRefusal):
                    issuer.authenticate_battery_epoch(
                        state, [SESSION], repo_root=root, target_epoch=target,
                        preregistration_sha256=LEGACY_DIGEST)
            replay.assert_not_called()
            approved = issuer.authenticate_battery_epoch(
                state, [SESSION], repo_root=root, target_epoch=fixture.TARGET_EPOCH,
                preregistration_sha256=LEGACY_DIGEST)
            self.assertEqual([v.status for v in approved.verdicts], ["pass"])
            self.assertEqual(replay.call_count, 1)

    def test_direct_replay_checks_last_session_first(self):
        block = rev6.declaration()
        first, second = (rev6.session(i).session_id for i in (1, 2))
        _, state = self.ledger(slots=12, session_id=first,
                               second_session=(second, [GOOD] * 12),
                               second_session_epoch=fixture.TARGET_EPOCH)
        sessions = state.bracket_sessions
        records = {}
        for session in sessions:
            captures = [{
                "slot": i, "capture_id": row.attempt_id, "content_id": row.content_id,
                "disposition": row.classification_disposition, "has_recording": True,
                "cap_trigger": None, "cells": 1, "ratio": 1 / block["pins"]["cap_cells"],
                "median_frame_reported": True, "median_frame_ms": 132, "counted": True,
            } for i, row in enumerate(session.finalized_slots.values(), 1)]
            records[session.session_id] = {"r9": {
                "slots": 12, "harness_sha256": block["pins"]["harness_sha256"],
                "rule_ref": "CAP-COUNCIL-25G83-01 R9 as amended; Revision 6 §4",
                "captures": captures, "counted": 12, "valid": 12,
            }}
        with patch.object(issuer, "_read_nofollow_bytes", wraps=issuer._read_nofollow_bytes) as read:
            good = issuer.revision_six_count_replay(sessions, records, block, set())
            self.assertEqual(good["decision"], "CLOSE_AND_DERIVE")
            self.assertEqual(read.call_count, 24)
            last = sessions[1]
            key = last.terminal_slot
            row = last.finalized_slots[key]
            for field in ("identity_epoch", "t1_bindings"):
                bad = replace(row, **{field: {**getattr(row, field), "os_build": "25G429"}})
                mixed = [sessions[0], replace(last, finalized_slots={**last.finalized_slots, key: bad})]
                read.reset_mock()
                with self.subTest(field=field):
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_count_replay(mixed, records, block, set())
                    read.assert_not_called()

    def test_direct_record_reader_checks_before_harvest(self):
        root, state = self.ledger(build=SUCCESSOR)
        with patch.object(issuer, "_revision_six_json", side_effect=AssertionError), \
                patch.object(Path, "read_bytes", side_effect=AssertionError):
            with self.assertRaisesRegex(issuer.PrepareRefusal, "25G429"):
                issuer.revision_six_records([root / "missing"], state.bracket_sessions,
                                            rev6.declaration(), repo_root=root)

    def test_bad_slot_selectors_are_not_empty_or_partial_scans(self):
        _, state = self.ledger(build=SUCCESSOR)
        for names in (SESSION, b"bad", ("",), (None,), ([],), 42):
            with self.subTest(names=names):
                self.assertTrue(guard.restricted_sessions(state, names))

    def test_corpus_cannot_match_two_absences(self):
        epoch = fixture.TARGET_EPOCH
        artifact = {"identity_epoch": epoch, "prior_observation_set": {"epoch_catalog": {"e": epoch}}}
        prior = {"disposition": "valid", "epoch_id": "e"}
        for value in (None, " ", 42, False):
            member = {} if value is None else {"member_id": value}
            row = prior if value is None else {**prior, "attempt_id": value}
            with self.subTest(value=value), self.assertRaises(ValueError):
                issuer._check_corpus_identities(artifact, [member], [row])
        issuer._check_corpus_identities(artifact, [{"member_id": "a"}], [{**prior, "attempt_id": "a"}])

    def test_consistent_but_incomplete_views_cannot_hide_a_finalization(self):
        root, state = self.ledger(slots=4, fill_slots=2, abort_reason="window_exhausted")
        session = state.bracket_session_by_id[SESSION]
        verdict = guard.authenticate_harvest(root, snapshot=state, session_id=SESSION,
                                             preregistration_sha256=LEGACY_DIGEST)
        self.assertTrue(guard._same_attempts(state, session, verdict))
        partial = replace(session, finalized_slots={"d01": session.finalized_slots["d01"]})
        shorter = replace(verdict, slots=verdict.slots[:1])
        self.assertFalse(guard._same_attempts(state, partial, shorter))
        # The receipt and observation representations are separate required witnesses.
        fewer = replace(state, observations=state.observations[:-1])
        self.assertFalse(guard._same_attempts(fewer, partial, shorter))
        self.assertFalse(guard._same_attempts(fewer, session, verdict))

    def test_membership_does_not_compare_bound_values(self):
        class Blinded(str):
            def __eq__(self, other):
                raise AssertionError("comparison of a blind value")

        root, state = self.ledger()
        session = state.bracket_session_by_id[SESSION]
        verdict = guard.authenticate_harvest(root, snapshot=state, session_id=SESSION,
                                             preregistration_sha256=LEGACY_DIGEST)
        views = tuple(replace(row, exact_bound_lexeme_s=Blinded("unavailable"))
                      for row in state.observations)
        self.assertTrue(guard._same_attempts(replace(state, observations=views), session, verdict))
        duplicate = replace(state, observations=views + views)
        self.assertFalse(guard._same_attempts(duplicate, session, verdict))
