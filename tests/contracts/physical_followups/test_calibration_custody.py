"""Additional offline witnesses for the physical follow-up calibration contract."""

from contextlib import redirect_stdout
from functools import partial
import hashlib
import io
import json
from pathlib import Path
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


class ExpandedMembership(DisposableLedger):
    def test_implicit_battery_owners_must_be_checked_before_any_replay(self):
        registration = self.root / "historical.md"
        registration.write_text(LEGACY_REGISTRATION.read_text().split("# Revision 6 (", 1)[0])
        sha = hashlib.sha256(registration.read_bytes()).hexdigest()
        write = fixture._write_session

        def other_build(*args):
            if args[3] == "implicit":
                return write(*args[:-1], {**args[-1], "os_build": "25G429"})
            return write(*args)

        for i, slot in enumerate((fixture.Slot("0.025", disposition="ordinary-invalid"),
                                  fixture.Slot("0.025", battery_mode="charging"))):
            with self.subTest(i=i), patch.object(fixture, "_write_session", side_effect=other_build):
                files = fixture.build_derivation_ledger(
                    self.root / str(i), [GOOD], verdict_records=True, preregistration_sha256=sha,
                    second_session=("implicit", [slot]))
                snap = snapshot(files)
                self.assertEqual(generation.registration_target_epoch(snap, [SESSION]), fixture.TARGET_EPOCH)
                with (patch.object(battery, "predates_battery_float",
                                   wraps=battery.predates_battery_float) as probe,
                      patch.object(battery, "authenticate_committed_verdict",
                                   wraps=battery.authenticate_committed_verdict) as auth,
                      patch.object(generation, "observe_machine", return_value=dict(fixture.T1_BINDINGS)),
                      patch.object(generation, "_read_member_evidence",
                                   wraps=generation._read_member_evidence) as reader,
                      redirect_stdout(io.StringIO()) as out):
                    code = generation.main([
                        "check", "--ledger", str(files["ledger"]), "--head-pin", str(files["pin"]),
                        "--repo-root", str(files["root"]), "--session-ids", SESSION,
                        "--preregistration", str(registration), "--preregistration-sha256", sha])
                    self.assertEqual(code, generation.DRY_RUN_INADMISSIBLE_EXIT)
                    self.assertIn("25G429", out.getvalue())
                    self.assertNotIn(GOOD.b_fiducial_s, out.getvalue())
                    with self.assertRaises(generation.PrepareRefusal):
                        generation.authenticate_battery_epoch(snap, [SESSION], repo_root=files["root"],
                            target_epoch=fixture.TARGET_EPOCH, preregistration_sha256=sha)
                    with self.assertRaises(generation.PrepareRefusal):
                        generation._battery_computed_set(snap, {SESSION}, fixture.TARGET_EPOCH, {})
                    probe.assert_not_called()
                    auth.assert_not_called()
                    reader.assert_not_called()

    def test_catalog_mapping_is_mandatory_before_opening_members(self):
        import copy
        corpus = self.root / "corpus"
        files = fixture.build_derivation_ledger(
            self.root / "night", [GOOD], custody_parent=corpus, session_epoch=SUCCESSOR,
            t1_bindings={**fixture.T1_BINDINGS, "os_build": "25G429"})
        row = snapshot(files).observations[0]
        member = dict(member_id=row.attempt_id,
                      source_directory=str(Path(row.custody_locator).relative_to(corpus)),
                      manifest_sha256=row.artifact_sha256["manifest.json"],
                      instrument_evidence_sha256=row.artifact_sha256["instrument_evidence.json"],
                      b_fiducial_s=row.exact_bound_lexeme_s)
        prior = dict(session_id=SESSION, content_id=row.content_id,
                     disposition="valid", attempt_id=row.attempt_id, epoch_id="selected")
        artifact = dict(identity_epoch=fixture.TARGET_EPOCH,
                        derivation_corpus=dict(members=[member]),
                        prior_observation_set=dict(epoch_catalog={"selected": SUCCESSOR},
                                                   observations=[prior]))
        path = self.root / "candidate.json"
        for case in ("stale", "absent", "dangling", "different", "t1", "registered", "duplicate",
                     "partial", "second_epoch", "unknown_row", "bad_header", "bad_t1",
                     "wrong_t1", "bad_interval", "float_interval", "blank_field"):
            with self.subTest(case=case):
                doc = copy.deepcopy(artifact)
                if case == "absent":
                    del doc["identity_epoch"]
                elif case != "stale":
                    catalog = doc["prior_observation_set"]["epoch_catalog"]
                    catalog["selected"] = fixture.TARGET_EPOCH
                    if case == "bad_header":
                        doc["registered_generation_row"] = None
                    if case in ("bad_t1", "wrong_t1"):
                        t1 = [] if case == "bad_t1" else {"os_build": "25B99"}
                        doc["prior_observation_set"]["observations"][0]["t1_bindings"] = t1
                    if case == "bad_interval":
                        catalog["selected"] = doc["identity_epoch"] = dict(
                            fixture.TARGET_EPOCH, sampling_interval_ms=True)
                    if case == "float_interval":
                        catalog["selected"] = dict(fixture.TARGET_EPOCH, sampling_interval_ms=100.0)
                    if case == "blank_field":
                        catalog["selected"] = doc["identity_epoch"] = dict(
                            fixture.TARGET_EPOCH, power_policy=" ")
                    if case == "partial":
                        catalog["selected"] = doc["identity_epoch"] = {"os_build": "25G83"}
                    if case == "second_epoch":
                        doc["registered_generation_row"] = {"identity_epoch": CONTINUED_EPOCH}
                    if case == "unknown_row":
                        doc["prior_observation_set"]["observations"][0]["identity_epoch"] = CONTINUED_EPOCH
                    if case == "different":
                        catalog["selected"] = CONTINUED_EPOCH
                    if case == "dangling":
                        catalog.clear()
                    if case == "t1":
                        doc["prior_observation_set"]["observations"][0]["t1_bindings"] = SUCCESSOR
                    if case == "registered":
                        doc["registered_generation_row"] = {"identity_epoch": SUCCESSOR}
                raw = json.dumps(doc)
                if case == "duplicate":
                    raw = '{"identity_epoch":' + json.dumps(SUCCESSOR) + ',' + raw[1:]
                path.write_text(raw)
                with (redirect_stdout(io.StringIO()) as out,
                      patch.object(generation, "_read_nofollow_bytes",
                                   wraps=generation._read_nofollow_bytes) as reader):
                    self.assertEqual(generation.main(["verify-members", "--artifact", str(path),
                                                       "--corpus-root", str(corpus)]), 3)
                    self.assertNotIn("PASS", out.getvalue())
                    reader.assert_not_called()

    def test_direct_equivalence_evaluation_also_needs_resolved_snapshot(self):
        write = fixture.append_bracket_session_receipt

        def inject(*args, **kwargs):
            slot = kwargs["slots"]["d12"]
            slot["t1_bindings"] = dict(slot["t1_bindings"], os_build="25G429")
            return write(*args, **kwargs)

        with patch.object(fixture, "append_bracket_session_receipt", side_effect=inject):
            files = fixture.build_derivation_ledger(
                self.root / "night", [GOOD] * 12, fill_slots=11, abort_reason="window_exhausted",
                session_epoch=CONTINUED_EPOCH, t1_bindings={**fixture.T1_BINDINGS, **CONTINUED_EPOCH})
        snap = snapshot(files)
        envelope = witness.reference_envelope(bracket.ANCHOR_V3_R7_ACCEPTANCE_BOUND_PATH)
        for keyword in ({}, {"snapshot": snap}):
            with (self.subTest(supplied=bool(keyword)), patch.object(witness, "_read_member_evidence",
                  wraps=witness._read_member_evidence) as read):
                with self.assertRaises(witness.EquivalenceRefusal):
                    witness.evaluate_session(snap.bracket_session_by_id[SESSION], SESSION, envelope, **keyword)
                read.assert_not_called()

    def test_blind_metadata_and_prefix_refusals_are_total(self):
        from dataclasses import replace
        from joulewise import followup_calibration as guard

        snap = snapshot(self.make_night())
        session = snap.bracket_session_by_id[SESSION]
        for seq in (-1, 0, True, snap.head_sequence):
            with self.subTest(seq=seq):
                altered = replace(session, capability_sequence=seq)
                self.assertFalse(guard.terminal_in_prefix(snap, altered, snap.head_sequence, snap.head_digest))
        uncommitted = replace(snap, committed_head_sequence=snap.head_sequence - 1,
                              committed_head_digest=snap.receipts[-2]["receipt_digest"])
        self.assertFalse(guard.terminal_in_prefix(uncommitted, session, snap.head_sequence, snap.head_digest))
        for os_build in ("25g429", "25G429 "):
            self.assertTrue(guard.restricted_build(fixture.TARGET_EPOCH, {"os_build": os_build}))
        opening = snap.receipts[session.capability_sequence - 1]
        for slots in (None, {}, {"d01": {"identity_epoch": []}}):
            altered = replace(snap, receipts=(dict(opening, slots=slots),))
            self.assertTrue(guard.restricted_sessions(altered, [SESSION]))
