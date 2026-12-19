"""Synthetic, offline 25G429 identity, lineage and before-read contracts."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from functools import partial
import io
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from joulewise import battery_float as battery
from joulewise import calibration_bracketing as bracket
from joulewise import calibration_epoch_continuation as continuation
from joulewise import calibration_ledger as ledger
from joulewise import whole_window
try:
    from joulewise.followup_calibration import authenticate_harvest
except ModuleNotFoundError as error:
    if error.name != "joulewise.followup_calibration":
        raise
    authenticate_harvest = None
from scripts import epoch_equivalence_check as witness
from scripts import issue_calibration_acceptance_generation as generation
from scripts import issue_epoch_continuation as issuer
from tests.fixtures.epoch_bootstrap import build as fixture
from tests.fixtures.epoch_continuation.build import (
    CONTINUED_EPOCH, build_issued_continuation,
)

SUCCESSOR = {**fixture.TARGET_EPOCH, "os_build": "25G429"}
GOOD = fixture.Slot("0.025")
SESSION = fixture.SESSION_ID
PREDECESSOR = bracket.EPOCH_25G83_R2_ACCEPTANCE_BOUND_PATH
LEGACY_DIGEST = fixture.PREREGISTRATION_SHA256
LEGACY_REGISTRATION = PREDECESSOR.parent / "preregistration_d079_epoch_25g83_rev1.md"


def snapshot(files):
    state = ledger.load_calibration_ledger_snapshot(
        files["ledger"], files["pin"], require_committed_pin=True,
        verify_custody=False, mode="read_replay", repo_root=files["root"],
    )
    if state.refusal_reasons:
        raise AssertionError(f"invalid test setup: {state.refusal_reasons}")
    return state


def replay(files):
    state = snapshot(files)
    if authenticate_harvest is None:
        # Before the build, exercise the legacy seam to expose what is missing.
        return battery.authenticate_committed_verdict(
            files["root"], session=state.bracket_session_by_id[SESSION],
            preregistration_sha256=LEGACY_DIGEST,
        )
    return authenticate_harvest(
        files["root"], snapshot=state, session_id=SESSION,
        preregistration_sha256=LEGACY_DIGEST,
    )


class DisposableLedger(unittest.TestCase):
    def setUp(self):
        environment = dict(os.environ)
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_OBJECT_DIRECTORY"):
            environment.pop(key, None)
        environment.update(GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0",
                           GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                           GIT_TERMINAL_PROMPT="0")
        self.enterContext(patch.dict(os.environ, environment, clear=True))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def make_night(self, first=GOOD, *, record=True, **kwargs):
        t1 = {**fixture.T1_BINDINGS, **SUCCESSOR,
              "protocol_sha256": bracket.protocol_sha256(bracket.PROTOCOL_ID)}
        return fixture.build_derivation_ledger(
            self.root / "night", [first, *([GOOD] * 11)], verdict_records=record,
            session_epoch=SUCCESSOR, t1_bindings=t1, **kwargs,
        )

    def assert_blind_refusal(self, files, *, tool=issuer, acceptance=PREDECESSOR,
                             registration=LEGACY_DIGEST):
        out = self.root / "unissued.json"
        argv = ["--session-id", SESSION, "--ledger", str(files["ledger"]),
                "--head-pin", str(files["pin"]), "--repo-root", str(files["root"]),
                "--acceptance", str(acceptance), "--out", str(out)]
        if tool is issuer:
            argv = ["prepare-candidate", *argv, "--d102-addendum-date", "2026-09-10"]
            if registration is not None:
                argv.extend(["--preregistration-sha256", registration])
        stdout, stderr = io.StringIO(), io.StringIO()
        with (redirect_stdout(stdout), redirect_stderr(stderr),
              patch.object(tool, "_read_member_evidence",
                           wraps=tool._read_member_evidence) as read):
            rc = tool.main(argv)
        result = (rc, read.call_count, out.exists(),
                  GOOD.b_fiducial_s in stdout.getvalue() + stderr.getvalue())
        self.assertEqual(result, (3, 0, False, False),
                         "Expected refusal, zero primary member reads, no output file and no B text")


class NewBuildBeforeAnyValue(DisposableLedger):
    def test_stricter_battery_consumer_is_required(self):
        self.assertIsNotNone(authenticate_harvest)

    def test_legacy_registration_epoch_refuses_before_statistics(self):
        with self.assertRaises(generation.PrepareRefusal):
            generation.registration_target_epoch(snapshot(self.make_night()), [SESSION])

    def test_old_directive_date_without_registration_is_insufficient(self):
        files = self.make_night()
        self.assertEqual(replay(files).status, "pass")
        self.assert_blind_refusal(files, registration=None)

    def test_old_25g83_registration_cannot_qualify_25g429(self):
        files = self.make_night()
        self.assertEqual(replay(files).status, "pass")
        self.assert_blind_refusal(files)

    def test_unpinned_registration_digest_is_insufficient(self):
        files = self.make_night()
        self.assert_blind_refusal(files, registration="0" * 64)

    def test_older_issued_acceptance_cannot_replace_active_n24(self):
        files = self.make_night()
        self.assert_blind_refusal(files, acceptance=bracket.ANCHOR_V3_R8_ACCEPTANCE_BOUND_PATH)

    def test_old_s9_cannot_read_the_new_session_even_with_its_own_r7(self):
        self.assert_blind_refusal(self.make_night(), tool=witness,
                                  acceptance=bracket.ANCHOR_V3_R7_ACCEPTANCE_BOUND_PATH)

    def test_s9_wont_authenticate_n24(self):
        self.assert_blind_refusal(self.make_night(), tool=witness)

    def test_missing_harvest_record(self):
        files = self.make_night(record=False)
        with self.assertRaises(battery.BatteryVerdictRefusal):
            replay(files)
        self.assert_blind_refusal(files)

    def test_verdict_added_in_a_later_commit_cannot_backfill_the_pin(self):
        files = self.make_night(record=False)
        fixture.write_verdict_record(files, SESSION)
        fixture._commit(files["root"], "synthetic late verdict")
        with self.assertRaises(battery.BatteryVerdictRefusal) as error:
            replay(files)
        self.assertEqual(error.exception.code, "record_unauthenticated")
        self.assert_blind_refusal(files)

    def test_battery_confounded_slot_invalidates_entire_window(self):
        files = self.make_night(fixture.Slot("0.025", battery_mode="charging"))
        self.assertEqual(replay(files).status, "battery_float_confounded")
        self.assert_blind_refusal(files)

    def test_missing_battery_pair_on_invalid_slot_also_refuses(self):
        files = self.make_night(fixture.Slot("0.025", disposition="ordinary-invalid",
                                             battery_mode="missing"))
        self.assertEqual(replay(files).status, "battery_float_evidence_missing")
        self.assert_blind_refusal(files)

    def test_lost_battery_bytes_are_a_custody_refusal(self):
        files = self.make_night()
        first = snapshot(files).observations[0]
        raw = Path(first.custody_locator) / "raw/battery_float.pre.ioreg"
        self.assertTrue(raw.is_file() and self.root in raw.resolve().parents)
        raw.write_bytes(b"fixture damage")
        with self.assertRaises(battery.BatteryVerdictRefusal) as error:
            replay(files)
        self.assertEqual(error.exception.code, "custody_failure")
        self.assert_blind_refusal(files)

    def test_unresolved_slot_on_a_second_build_invalidates_the_session(self):
        # Construct a genuine ledger with d01 reserved AND finalized on the
        # second build. Its B is in range but the stored anchor is unresolved.
        reserve = fixture.append_bracket_session_receipt
        finalize = fixture.finalize_bracket_session_slot

        def other_build(record):
            for field in ("identity_epoch", "t1_bindings"):
                record[field] = {**record[field], "os_build": "25G99"}

        def reserve_slots(*args, **kwargs):
            other_build(kwargs["slots"]["d01"])
            return reserve(*args, **kwargs)

        def finalize_slot(*args, **kwargs):
            if kwargs["slot"] == "d01":
                other_build(kwargs)
            return finalize(*args, **kwargs)

        with (patch.object(fixture, "append_bracket_session_receipt", reserve_slots),
              patch.object(fixture, "finalize_bracket_session_slot", finalize_slot)):
            files = self.make_night(fixture.Slot("0.025", unresolved_detail="affine_clock_fit_empty"),
                                    record=False)
        state = snapshot(files)
        self.assertEqual({row.identity_epoch["os_build"] for row in state.observations},
                         {"25G99", "25G429"})
        self.assert_blind_refusal(files)

    def test_t1_changes_even_without_six_field_identity_change(self):
        reserve = fixture.append_bracket_session_receipt
        finalize = fixture.finalize_bracket_session_slot

        def change_tool(record):
            record["t1_bindings"] = {**record["t1_bindings"], "mlx_version": "test-drift"}

        def reserve_slots(*args, **kwargs):
            change_tool(kwargs["slots"]["d01"])
            return reserve(*args, **kwargs)

        def finalize_slot(*args, **kwargs):
            if kwargs["slot"] == "d01":
                change_tool(kwargs)
            return finalize(*args, **kwargs)

        with (patch.object(fixture, "append_bracket_session_receipt", reserve_slots),
              patch.object(fixture, "finalize_bracket_session_slot", finalize_slot)):
            files = self.make_night()
        state = snapshot(files)
        self.assertTrue(all(dict(row.identity_epoch) == SUCCESSOR for row in state.observations))
        self.assertEqual(len({row.t1_bindings["mlx_version"] for row in state.observations}), 2)
        self.assertEqual(replay(files).status, "pass")
        self.assert_blind_refusal(files)

    def test_systematic_failure_never_reaches_statistics(self):
        self.assert_blind_refusal(self.make_night(
            fixture.Slot("0.025", disposition="systematic-invalid")))

    def test_open_session_remains_closed_to_readers(self):
        self.assert_blind_refusal(self.make_night(fill_slots=8))

    def test_old_recorder_cannot_write_new_epoch_under_old_registration(self):
        files = self.make_night(record=False)
        stream = io.StringIO()
        with redirect_stdout(stream):
            rc = generation.main([
                "battery-verdict", "--session-id", SESSION, "--ledger", str(files["ledger"]),
                "--head-pin", str(files["pin"]), "--repo-root", str(files["root"]),
                "--preregistration", str(LEGACY_REGISTRATION),
                "--preregistration-sha256", LEGACY_DIGEST,
            ])
        self.assertEqual(rc, 3)
        self.assertNotIn(GOOD.b_fiducial_s, stream.getvalue())
        self.assertFalse((files["root"] / battery.verdict_relative_path(SESSION)).exists())


class Lineage(DisposableLedger):
    def test_identical_member_bytes_and_height_do_not_identify_a_history(self):
        # Two real, independently committed synthetic chains. Never synthesize a
        # snapshot, edit a pin, modify the registered continuation or forge a row.
        # Make repeated synthetic battery observations byte-identical.
        self.enterContext(patch.object(battery, "observe", partial(
            battery.observe, monotonic_ns=lambda: 100_000_000_000)))
        first = self.root / "original"
        historical = bracket.ANCHOR_V3_R8_ACCEPTANCE_BOUND_PATH
        issued, registry = build_issued_continuation(first, acceptance_path=historical)
        artifact = bracket.load_calibration_acceptance_bound(historical)
        record = registry[issued["continuation_id"]]["path"]
        original = first / "night"
        original_files = {"root": original, "runs": original / "runs",
                          "pin": original / battery.LEDGER_HEAD_PIN,
                          "ledger": original / "runs/calibration_observation_ledger.jsonl"}
        a = snapshot(original_files)
        b = snapshot(fixture.build_derivation_ledger(
            self.root / "alternate", [GOOD] * 12, verdict_records=True,
            session_epoch=CONTINUED_EPOCH,
            t1_bindings={**fixture.T1_BINDINGS, **CONTINUED_EPOCH},
        ))
        self.assertEqual(a.head_sequence, b.head_sequence)
        self.assertNotEqual(a.head_digest, b.head_digest)
        self.assertEqual([(x.attempt_id, x.content_id) for x in a.observations],
                         [(x.attempt_id, x.content_id) for x in b.observations])
        self.assertEqual(continuation.authenticate_epoch_continuation(
            record, artifact, a, registry=registry).verdict, "pass")
        # A child of the true history must still authenticate at its original
        # height. Simply testing equality with today's tip is incorrect.
        fixture.add_session(original_files, "later", [GOOD] * 12, verdict_records=True)
        descendant = snapshot(original_files)
        self.assertGreater(descendant.head_sequence, a.head_sequence)
        self.assertEqual(descendant.receipts[a.head_sequence - 1]["receipt_digest"], a.head_digest)
        self.assertEqual(continuation.authenticate_epoch_continuation(
            record, artifact, descendant, registry=registry).verdict, "pass")
        with self.assertRaises(continuation.ContinuationRefusal):
            continuation.authenticate_epoch_continuation(record, artifact, b, registry=registry)

    def test_window_record_cannot_name_another_attempt(self):
        # One mistaken field at harvest, before the ordinary single adding commit.
        original = battery.verdict_record

        def wrong_attempt(*args, **kwargs):
            record = original(*args, **kwargs)
            record["slots"][0]["attempt_id"] = record["slots"][1]["attempt_id"]
            return record

        with patch.object(battery, "verdict_record", side_effect=wrong_attempt):
            files = self.make_night()
        with self.assertRaises(battery.BatteryVerdictRefusal):
            replay(files)

    def test_window_record_cannot_name_another_kind_or_policy(self):
        original = battery.verdict_record
        def wrong_identity(*args, **kwargs):
            value = original(*args, **kwargs)
            value["session_kind"] = "bracket"
            value["policy_id"] = "other"
            return value
        with patch.object(battery, "verdict_record", side_effect=wrong_identity):
            files = self.make_night()
        with self.assertRaises(battery.BatteryVerdictRefusal):
            replay(files)

    def test_window_record_cannot_name_another_terminal_state(self):
        original = battery.verdict_record

        def wrong_state(*args, **kwargs):
            record = original(*args, **kwargs)
            record["session_state"] = "aborted"
            return record

        with patch.object(battery, "verdict_record", side_effect=wrong_state):
            files = self.make_night()
        self.assertEqual(snapshot(files).bracket_session_by_id[SESSION].state, "finalized")
        with self.assertRaises(battery.BatteryVerdictRefusal):
            replay(files)


class ArithmeticAndFreshness(unittest.TestCase):
    def test_predecessor_pins_and_unissued_build(self):
        artifact = bracket.load_calibration_acceptance_bound(PREDECESSOR)
        self.assertEqual(artifact["acceptance_id"], bracket.EPOCH_25G83_R2_ACCEPTANCE_ID)
        self.assertEqual(artifact["identity_epoch"], fixture.TARGET_EPOCH)
        prospective = artifact["prospective_rederivation"]
        self.assertEqual(prospective["protocol_sha256"], bracket.protocol_sha256(bracket.PROTOCOL_ID))
        self.assertEqual(prospective["estimator_code_sha256"], bracket._current_estimator_code_sha256())
        self.assertNotIn(SUCCESSOR, continuation.acceptance_judged_epochs(artifact, registry={}))

    def test_conditional_n24_comparison_at_and_just_over_both_limits(self):
        rule = continuation.continuation_rule(bracket.load_calibration_acceptance_bound(PREDECESSOR))
        self.assertEqual((rule["level_screen_s"], rule["operative_bracket_screen_s"]),
                         ("0.036462861644980", "0.014531"))
        top = Decimal(rule["level_screen_s"])
        bottom = top - Decimal(rule["operative_bracket_screen_s"])
        tiny = Decimal("1e-20")
        retained = [str(bottom), *["0.025"] * 4, str(top)]
        cases = [(retained, "pass"), (retained[1:], "inconclusive"),
                 (["0.025"] * 5 + [str(top + tiny)], "fail"),
                 ([str(bottom - tiny), *retained[1:]], "fail")]
        for values, expected in cases:
            with self.subTest(expected=expected, values=values):
                self.assertEqual(continuation.equivalence_statistics(values, rule)["verdict"], expected)
        self.assertTrue(continuation.envelope_holds_over_all_valid(retained, rule))
        for unresolved in (top + tiny, bottom - tiny):
            self.assertFalse(continuation.envelope_holds_over_all_valid(
                [*retained, str(unresolved)], rule))

    def test_frequency_gate_uses_actual_stream_limit(self):
        from joulewise.hazards import clock
        # Synthetic T=400 s gives exactly 5.0 ms for a 3 ppm frequency.
        thresholds = {**clock.DEFAULT_THRESHOLDS, "t_stream_max_s": 400}
        word = 3 * clock.FREQUENCY_SCALE
        for sign in (-1, 1):
            self.assertTrue(clock.frequency_bound(sign * word, thresholds)["passes"])
            self.assertFalse(clock.frequency_bound(sign * (word + 1), thresholds)["passes"])
            self.assertFalse(clock.frequency_bound(
                sign * word, {**thresholds, "t_stream_max_s": 401})["passes"])

    @staticmethod
    def member(build="25G429", digest="a" * 64):
        return {"environment": {"build_version": build, "power_source": "AC",
                                "power": {"adapter_watts": 96, "adapter_description": "test"}},
                "instrument_calibration": {"artifact_sha256": digest}}

    def freshness(self, members, at):
        reference = whole_window.neg8_freshness_bindings_from_metadata(self.member())
        observation = whole_window.build_neg8_freshness_observation(members, evaluated_at_s=at)
        return whole_window.evaluate_neg8_bound_freshness(
            {"freshness": {"max_age_s": 86400, "derived_at_s": 1000, "bindings": reference}},
            observation,
        )

    def test_neg8_inclusive_24h_and_disclosure_are_distinct_from_build_admission(self):
        self.assertEqual(self.freshness([self.member()], 87400)["decision"], "fresh")
        self.assertEqual(self.freshness([self.member()], math.nextafter(87400., math.inf))["decision"], "stale")
        self.assertEqual(self.freshness([self.member()], 999)["decision"], "stale")
        changed = self.freshness([self.member(build="25G83")], 1001)
        self.assertEqual(changed["decision"], "fresh")
        self.assertIn("os_build_change", changed["disclosed_binding_changes"])
        for digest in (None, "b" * 64):
            self.assertEqual(self.freshness([self.member(digest=digest)], 1001)["decision"], "stale")
            self.assertEqual(self.freshness([self.member(), self.member(digest=digest)], 1001)["decision"], "stale")


if __name__ == "__main__":
    unittest.main()
