"""Additional offline witnesses for the physical follow-up calibration contract."""

from contextlib import redirect_stdout
from functools import partial
import hashlib
import io
import json
from unittest.mock import patch

from joulewise import authentication_io, battery_float as battery
from joulewise import calibration_bracketing as bracket
from joulewise import calibration_epoch_continuation as continuation
from joulewise.followup_calibration import authenticate_harvest
from scripts import epoch_equivalence_check as witness
from scripts import issue_calibration_acceptance_generation as generation
from tests.contracts.physical_followups.test_calibration_25g429 import (
    CONTINUED_EPOCH, GOOD, LEGACY_DIGEST, LEGACY_REGISTRATION, PREDECESSOR, SESSION,
    SUCCESSOR, DisposableLedger, build_issued_continuation, fixture, replay, snapshot,
)


class LegacyReaders(DisposableLedger):
    def test_only_unused_reservation_t1_names_25g429(self):
        reserve = fixture.append_bracket_session_receipt

        def reserve_slots(*args, **kwargs):
            slot = kwargs["slots"]["d12"]
            slot["t1_bindings"] = {**slot["t1_bindings"], "os_build": "25G429"}
            return reserve(*args, **kwargs)

        with patch.object(fixture, "append_bracket_session_receipt", reserve_slots):
            files = fixture.build_derivation_ledger(
                self.root / "night", [GOOD] * 12, fill_slots=11, abort_reason="window_exhausted",
                session_epoch=CONTINUED_EPOCH, t1_bindings={**fixture.T1_BINDINGS, **CONTINUED_EPOCH},
            )
        state = snapshot(files)
        self.assertEqual(len(state.observations), 11)
        self.assertEqual({row.t1_bindings["os_build"] for row in state.observations}, {"25G99"})
        self.assert_blind_refusal(files)
        self.assert_blind_refusal(files, tool=witness, acceptance=bracket.ANCHOR_V3_R7_ACCEPTANCE_BOUND_PATH)
        with self.assertRaises(generation.PrepareRefusal):
            generation.registration_target_epoch(state, [SESSION])

    def test_verify_members_stops_before_opening_tagged_corpus(self):
        artifact = self.root / "candidate.json"
        artifact.write_text(json.dumps({
            "identity_epoch": SUCCESSOR,
            "derivation_corpus": {"members": [{"member_id": "one", "source_directory": "dir"}]},
            "prior_observation_set": {"observations": []},
        }))
        with (patch.object(generation, "_verify_corpus_member") as read,
              redirect_stdout(io.StringIO())):
            self.assertEqual(generation.main([
                "verify-members", "--artifact", str(artifact), "--corpus-root", str(self.root),
            ]), 3)
            read.assert_not_called()

    def test_named_later_or_confounded_session_blocks_before_first_read(self):
        files = fixture.build_derivation_ledger(
            self.root / "night", [GOOD] * 12, second_session=("other", [GOOD] * 12),
            second_session_epoch=SUCCESSOR, verdict_records=True,
        )
        state = snapshot(files)
        self.assertEqual(generation.registration_target_epoch(state, [SESSION]), fixture.TARGET_EPOCH)
        output = self.root / "candidate.json"
        with (patch.object(generation, "_read_member_evidence") as read,
              patch.object(generation, "_authenticated_predecessor") as predecessor,
              patch.object(battery, "authenticate_committed_verdict") as replay_verdict):
            for named, excluded in (([SESSION, "other"], []), ([SESSION], ["other"])):
                code, lines = generation.registration_dry_run(
                    state, named, confounded_ids=excluded, preregistration_sha256=LEGACY_DIGEST,
                )
                self.assertEqual(code, generation.DRY_RUN_INADMISSIBLE_EXIT)
                self.assertNotIn(GOOD.b_fiducial_s, "\n".join(lines))
            stream = io.StringIO()
            with redirect_stdout(stream):
                code = generation.main([
                    "prepare-candidate", "--ledger", str(files["ledger"]),
                    "--head-pin", str(files["pin"]), "--repo-root", str(files["root"]),
                    "--registration-session-id", SESSION, "--battery-confounded-session-id", "other",
                    "--preregistration", str(LEGACY_REGISTRATION), "--preregistration-sha256", LEGACY_DIGEST,
                    "--predecessor-acceptance", str(PREDECESSOR), "--d125-ruling", "fixture",
                    "--out", str(output),
                ])
            self.assertEqual(code, 3)
            self.assertIn("25G429", stream.getvalue())
            self.assertNotIn(GOOD.b_fiducial_s, stream.getvalue())
            self.assertFalse(output.exists())
            read.assert_not_called()
            predecessor.assert_not_called()
            replay_verdict.assert_not_called()


class HarvestCustody(DisposableLedger):
    def test_aborted_window_keeps_its_recorded_nonpass_after_later_extension(self):
        files = self.make_night(fixture.Slot("0.025", battery_mode="charging"),
                                fill_slots=9, abort_reason="window_exhausted")
        before = replay(files)
        self.assertEqual(before.status, "battery_float_confounded")
        self.assertEqual(len(before.slots), 9)
        fixture.add_session(files, "later", [GOOD] * 12, verdict_records=True)
        self.assertEqual(replay(files), before)

    def test_committed_harvest_does_not_identify_an_equal_height_alternate_ledger(self):
        self.enterContext(patch.object(battery, "observe", partial(
            battery.observe, monotonic_ns=lambda: 100_000_000_000)))
        original = self.make_night()
        other = fixture.build_derivation_ledger(
            self.root / "alternate", [GOOD] * 12, session_epoch=SUCCESSOR, verdict_records=True,
            t1_bindings={**fixture.T1_BINDINGS, **SUCCESSOR,
                         "protocol_sha256": bracket.protocol_sha256(bracket.PROTOCOL_ID)},
        )
        first, second = snapshot(original), snapshot(other)
        self.assertEqual(first.head_sequence, second.head_sequence)
        self.assertNotEqual(first.head_digest, second.head_digest)
        self.assertEqual(replay(original), battery.authenticate_committed_verdict(
            original["root"], session=second.bracket_session_by_id[SESSION],
            preregistration_sha256=LEGACY_DIGEST,
        ))
        with self.assertRaises(battery.BatteryVerdictRefusal):
            authenticate_harvest(original["root"], snapshot=second, session_id=SESSION,
                                 preregistration_sha256=LEGACY_DIGEST)

    def test_followup_must_recheck_exact_bytes_even_if_json_is_equivalent(self):
        files = self.make_night()
        original = authentication_io.read_authentication_input_nofollow

        def changed(directory, relative, **kwargs):
            raw = original(directory, relative, **kwargs)
            return raw + b" " if relative == battery.verdict_relative_path(SESSION) else raw

        with patch.object(authentication_io, "read_authentication_input_nofollow", side_effect=changed):
            with self.assertRaises(battery.BatteryVerdictRefusal):
                replay(files)


class ContinuationPrefix(DisposableLedger):
    def test_real_receipt_before_the_last_finalization_is_not_a_terminal_pin(self):
        historical = bracket.ANCHOR_V3_R8_ACCEPTANCE_BOUND_PATH
        issued, registry = build_issued_continuation(self.root, acceptance_path=historical)
        artifact = bracket.load_calibration_acceptance_bound(historical)
        root = self.root / "night"
        state = snapshot({"root": root, "pin": root / battery.LEDGER_HEAD_PIN,
                          "ledger": root / "runs/calibration_observation_ledger.jsonl"})
        earlier = state.receipts[-2]
        issued["evidence"]["ledger"].update(head_sequence=earlier["sequence"],
                                             head_digest=earlier["receipt_digest"])
        issued.pop("derivation_sha256")
        issued["derivation_sha256"] = bracket._canonical_sha256(issued)
        entry = registry[issued["continuation_id"]]
        raw = (json.dumps(issued, indent=2) + "\n").encode()
        entry["path"].write_bytes(raw)
        entry["file_sha256"] = hashlib.sha256(raw).hexdigest()
        diagnostic = continuation.authenticate_epoch_continuation(
            entry["path"], artifact, None, registry=registry,
        )
        self.assertEqual(diagnostic.ledger_cross_check, "skipped_no_ledger_snapshot")
        with self.assertRaises(continuation.ContinuationRefusal):
            continuation.authenticate_epoch_continuation(entry["path"], artifact, state, registry=registry)
