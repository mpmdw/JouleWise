"""Registration targets, terminal prefixes, bracket membership and nested metadata."""

from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise import battery_float, calibration_ledger as ledger, followup_calibration as guard
from scripts import (
    epoch_equivalence_check as witness,
    issue_calibration_acceptance_generation as issuer,
)
from tests import test_acc_25g83_rev6 as rev6


EPOCH_83 = dict(issuer.REVISION_FIVE_EPOCH)
EPOCH_429 = {**EPOCH_83, "os_build": "25G429"}
PM_SHA = "a" * 64
T1_83 = {**EPOCH_83, "mlx_version": "0.31.2", "powermetrics_sha256": PM_SHA}
T1_429 = {**EPOCH_429, "mlx_version": "0.31.2", "powermetrics_sha256": PM_SHA}
PREREG_DIGEST = "f" * 64


def _obs(
    sid: str,
    slot: str,
    aid: str,
    seq: int,
    digest: str,
    epoch: dict,
    t1: dict,
    bound: str = "0.025",
) -> ledger.LedgerObservation:
    return ledger.LedgerObservation(
        sequence=seq,
        receipt_digest=digest,
        attempt_id=aid,
        content_id="3" * 64,
        artifact_sha256={"manifest.json": "1" * 64, "instrument_evidence.json": "2" * 64},
        identity_epoch=epoch,
        t1_bindings=t1,
        capture_wall_time_s="1797700000",
        exact_bound_lexeme_s=bound,
        disposition="valid",
        custody_locator="/nonexistent/synthetic/custody",
        observation_kind="live-capture",
        bracket_session_id=sid,
        bracket_slot=slot,
    )


def _prereg_file(folder: Path, name: str, *, os_build: str, revision_six: bool = False) -> tuple[Path, str]:
    text = (
        f"# Synthetic Pre-Registration\n"
        f"os_build: {os_build}\n"
        f"/usr/bin/powermetrics sha256 in force is {PM_SHA}\n"
    )
    if revision_six:
        block = rev6.declaration()
        block["identity_epoch"] = {**EPOCH_83, "os_build": os_build}
        text += "\n# Revision 6 (sealed synthetic)\n\n```json\n" + json.dumps(block) + "\n```\n"
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def _clean_single_session_snapshot(root: Path, sid: str, *, epoch: dict, t1: dict) -> ledger.CalibrationLedgerSnapshot:
    obs = _obs(sid, "d01", "a1", 2, "b" * 64, epoch, t1)
    open_r = {
        "sequence": 1,
        "receipt_digest": "a" * 64,
        "event": ledger.BRACKET_SESSION_OPEN_EVENT,
        "session_id": sid,
        "session_kind": ledger.SESSION_KIND_DERIVATION,
        "declared_slots": ["d01"],
        "slots": {"d01": {"attempt_id": "a1", "identity_epoch": epoch, "t1_bindings": t1}},
    }
    fin_r = {
        "sequence": 2,
        "receipt_digest": "b" * 64,
        "event": ledger.BRACKET_SESSION_FINALIZATION_EVENT,
        "session_id": sid,
        "slot": "d01",
        "attempt_id": "a1",
        "identity_epoch": epoch,
        "t1_bindings": t1,
    }
    sess = ledger.CalibrationBracketSession(
        session_id=sid,
        window_id="w1",
        plan_id="p1",
        plan_sha256="c" * 64,
        evidence_root_id="e1",
        runs_root="/nonexistent/runs",
        capability_receipt_digest="a" * 64,
        capability_sequence=1,
        slot_attempt_ids={"d01": "a1"},
        state="finalized",
        finalized_slots={"d01": obs},
        session_kind=ledger.SESSION_KIND_DERIVATION,
        declared_slots=("d01",),
    )
    return ledger.CalibrationLedgerSnapshot(
        ledger_schema=ledger.LEDGER_SCHEMA,
        ledger_path=root / "ledger.jsonl",
        head_sequence=2,
        head_digest="b" * 64,
        receipts=(open_r, fin_r),
        observations=(obs,),
        refusal_reasons=(),
        bracket_sessions=(sess,),
        committed_head_sequence=2,
        committed_head_digest="b" * 64,
    )


class RegistrationBuildEdges(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()

    def test_check_dry_run_refuses_25g429_preregistration_before_battery_replay(self):
        sid = "d079-25g83-s1"
        snap = _clean_single_session_snapshot(self.root, sid, epoch=EPOCH_83, t1=T1_83)
        prereg_429, sha_429 = _prereg_file(self.root, "prereg_429.md", os_build="25G429")
        prereg_83, sha_83 = _prereg_file(self.root, "prereg_83.md", os_build="25G83")

        def run_check(prereg_path: Path | None, sha: str | None, session_ids: list[str]):
            args = SimpleNamespace(
                acceptance=Path("/unused"),
                ledger=self.root / "ledger.jsonl",
                head_pin=self.root / "pin.json",
                repo_root=self.root,
                preregistration=prereg_path,
                preregistration_sha256=sha,
                session_ids=session_ids,
                battery_confounded_session_id=[],
                harvest_record=[],
            )
            out = io.StringIO()
            with (
                patch.object(
                    issuer,
                    "load_calibration_acceptance_bound",
                    return_value={
                        "artifact_role": "issued",
                        "acceptance_id": issuer.ACTIVE_ACCEPTANCE_ID,
                        "identity_epoch": EPOCH_83,
                    },
                ),
                patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
                patch.object(issuer, "observe_machine", return_value=dict(T1_83)),
                patch.object(
                    issuer,
                    "authenticate_battery_epoch",
                    side_effect=AssertionError("must not replay battery for 25G429 preregistration"),
                ) as auth,
                redirect_stdout(out),
            ):
                rc = issuer.check(args)
            return rc, out.getvalue(), auth.called

        # Restricted preregistration in Revision-5 dry-run refuses before battery replay.
        rc, printed, called = run_check(prereg_429, sha_429, [sid])
        self.assertEqual(rc, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertFalse(called)
        self.assertIn("25G429", printed)
        self.assertNotIn("0.025", printed)

        # Watch-only with restricted preregistration also refuses (rc 3), while
        # pure host-identity watch without preregistration retains its original rc 0.
        rc_watch_429, _, _ = run_check(prereg_429, sha_429, [])
        self.assertEqual(rc_watch_429, 3)
        rc_watch_plain, _, _ = run_check(None, None, [])
        self.assertEqual(rc_watch_plain, 0)

        # Positive historical control: 25G83 preregistration reaches dry-run normally.
        with self.assertRaisesRegex(AssertionError, "must not replay"):
            run_check(prereg_83, sha_83, [sid])

    def test_battery_verdict_refuses_25g429_preregistration_and_mixed_history_before_probes(self):
        sid = "d079-25g83-s1"
        snap = _clean_single_session_snapshot(self.root, sid, epoch=EPOCH_83, t1=T1_83)
        pin_path = self.root / battery_float.LEDGER_HEAD_PIN
        pin_path.parent.mkdir(parents=True, exist_ok=True)
        pin_path.write_text("{}", encoding="utf-8")

        for build in ("25G429", "25g429"):
            prereg, sha = _prereg_file(self.root, f"prereg_{build}.md", os_build=build)
            args = SimpleNamespace(
                session_id=sid,
                ledger=self.root / "ledger.jsonl",
                head_pin=pin_path,
                repo_root=self.root,
                preregistration=prereg,
                preregistration_sha256=sha,
            )
            with (
                patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
                patch.object(battery_float, "predates_battery_float", side_effect=AssertionError("probe reached")),
                patch.object(battery_float, "verdict_record", side_effect=AssertionError("verdict reached")),
                self.assertRaisesRegex(issuer.PrepareRefusal, "25G429"),
            ):
                issuer._battery_verdict(args)

        # Mixed history: an unrelated 25G429 session in the same ledger also refuses before probes.
        prereg_83, sha_83 = _prereg_file(self.root, "prereg_83.md", os_build="25G83")
        other_obs = _obs("other-429", "d01", "a2", 4, "d" * 64, EPOCH_429, T1_429)
        mixed_snap = replace(snap, observations=(*snap.observations, other_obs))
        args_83 = SimpleNamespace(
            session_id=sid,
            ledger=self.root / "ledger.jsonl",
            head_pin=pin_path,
            repo_root=self.root,
            preregistration=prereg_83,
            preregistration_sha256=sha_83,
        )
        with (
            patch.object(issuer, "load_calibration_ledger_snapshot", return_value=mixed_snap),
            patch.object(battery_float, "predates_battery_float", side_effect=AssertionError("probe reached")),
            self.assertRaisesRegex(issuer.PrepareRefusal, "25G429"),
        ):
            issuer._battery_verdict(args_83)

        # Positive historical control: clean 25G83 preregistration + clean 25G83 snapshot reaches predates check.
        with (
            patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
            patch.object(battery_float, "predates_battery_float", return_value=True),
            self.assertRaisesRegex(issuer.PrepareRefusal, "pre-A-R5b"),
        ):
            issuer._battery_verdict(args_83)


class BracketSessionMembershipEdges(unittest.TestCase):
    def test_restricted_sessions_checks_bracket_sessions_and_session_map(self):
        sid = "d079-epoch-25g83-r6-20261219T0000Z"
        slots12 = tuple(f"d{i:02d}" for i in range(1, 13))
        obs_429 = _obs(sid, "d01", "a1", 2, "b" * 64, EPOCH_429, T1_429)
        obs_83_bad_t1 = _obs(sid, "d01", "a1", 2, "b" * 64, EPOCH_83, T1_429)
        obs_83 = _obs(sid, "d01", "a1", 2, "b" * 64, EPOCH_83, T1_83)

        def make_sess(row):
            return ledger.CalibrationBracketSession(
                session_id=sid,
                window_id="w1",
                plan_id="p1",
                plan_sha256="c" * 64,
                evidence_root_id="e1",
                runs_root="/nonexistent/runs",
                capability_receipt_digest="a" * 64,
                capability_sequence=1,
                slot_attempt_ids={s: f"a{i}" for i, s in enumerate(slots12, 1)},
                state="finalized",
                finalized_slots={"d01": row},
                session_kind=ledger.SESSION_KIND_DERIVATION,
                declared_slots=slots12,
            )

        sess_429 = make_sess(obs_429)
        sess_bad_t1 = make_sess(obs_83_bad_t1)
        sess_83 = make_sess(obs_83)

        snap_429 = ledger.CalibrationLedgerSnapshot(
            ledger_schema=ledger.LEDGER_SCHEMA,
            ledger_path=Path("/nonexistent/l.jsonl"),
            head_sequence=2,
            head_digest="b" * 64,
            receipts=(),
            observations=(),
            refusal_reasons=(),
            bracket_sessions=(sess_429,),
            committed_head_sequence=2,
            committed_head_digest="b" * 64,
        )
        self.assertTrue(guard.restricted_sessions(snap_429))
        self.assertTrue(guard.restricted_sessions(snap_429, [sid]))

        # Also catch an inconsistent bracket_session_by_id mapping on a synthetic snapshot.
        snap_map_only = SimpleNamespace(
            receipts=(),
            observations=(),
            bracket_sessions=(),
            bracket_session_by_id={sid: sess_429},
        )
        self.assertTrue(guard.restricted_sessions(snap_map_only))
        self.assertTrue(guard.restricted_sessions(snap_map_only, [sid]))

        with (
            patch.object(battery_float, "authenticate_committed_verdict", side_effect=AssertionError("replay reached")),
            self.assertRaisesRegex(issuer.PrepareRefusal, "25G429"),
        ):
            issuer.authenticate_battery_epoch(
                snap_429, [sid], repo_root=Path("/nonexistent"),
                target_epoch=EPOCH_83, preregistration_sha256=PREREG_DIGEST,
            )

        snap_bad_t1 = replace(snap_429, bracket_sessions=(sess_bad_t1,))
        with (
            patch.object(battery_float, "predates_battery_float", side_effect=AssertionError("probe reached")),
            self.assertRaisesRegex(issuer.PrepareRefusal, "25G429"),
        ):
            issuer._battery_computed_set(snap_bad_t1, {"other-session"}, EPOCH_83, {})

        with self.assertRaisesRegex(issuer.PrepareRefusal, "25G429"):
            issuer.revision_six_sessions(snap_429, [sid], rev6.declaration())

        with self.assertRaisesRegex(witness.EquivalenceRefusal, "25G429"):
            witness.resolve_session(snap_429, sid)

        # Positive historical control: clean 25G83 bracket_sessions passes restricted_sessions and revision_six_sessions.
        snap_83 = replace(snap_429, bracket_sessions=(sess_83,))
        self.assertFalse(guard.restricted_sessions(snap_83))
        self.assertEqual(issuer.revision_six_sessions(snap_83, [sid], rev6.declaration()), (sess_83,))


class TerminalPrefixEdges(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()

    def _write_verdict(self, sid: str, *, state: str, head_seq: int, head_digest: str, slots: list[tuple[str, str]]):
        rel = battery_float.verdict_relative_path(sid)
        vpath = self.root / rel
        vpath.parent.mkdir(parents=True, exist_ok=True)
        vdoc = {
            "schema": battery_float.VERDICT_SCHEMA,
            "policy_id": battery_float.POLICY_ID,
            "session_id": sid,
            "session_kind": ledger.SESSION_KIND_DERIVATION,
            "session_state": state,
            "identity_epoch": EPOCH_429,
            "preregistration_sha256": PREREG_DIGEST,
            "ledger_head": {"sequence": head_seq, "head_digest": head_digest},
            "status": "pass",
            "slots": [{"slot": s, "attempt_id": a, "verdict": "pass"} for s, a in slots],
        }
        vbytes = (json.dumps(vdoc, sort_keys=True) + "\n").encode("utf-8")
        vpath.write_bytes(vbytes)
        return battery_float.AuthenticatedVerdict(
            session_id=sid,
            preregistration_sha256=PREREG_DIGEST,
            status="pass",
            slots=tuple(
                battery_float.AuthenticatedSlot(s, a, "pass", (), None, None, None, None, None, "2" * 64)
                for s, a in slots
            ),
            file_sha256=hashlib.sha256(vbytes).hexdigest(),
            commit="d" * 40,
        )

    def test_post_abort_and_out_of_order_finalizations_refuse_in_terminal_prefix_and_harvest(self):
        sid = "d079-epoch-25g429-s1"
        r1 = {
            "sequence": 1, "receipt_digest": "1" * 64,
            "event": ledger.BRACKET_SESSION_OPEN_EVENT, "session_id": sid,
            "session_kind": ledger.SESSION_KIND_DERIVATION,
            "declared_slots": ["d01", "d02", "d03"],
            "slots": {
                "d01": {"attempt_id": "a1", "identity_epoch": EPOCH_429, "t1_bindings": T1_429},
                "d02": {"attempt_id": "a2", "identity_epoch": EPOCH_429, "t1_bindings": T1_429},
                "d03": {"attempt_id": "a3", "identity_epoch": EPOCH_429, "t1_bindings": T1_429},
            },
        }
        r2 = {
            "sequence": 2, "receipt_digest": "2" * 64,
            "event": ledger.BRACKET_SESSION_FINALIZATION_EVENT, "session_id": sid,
            "slot": "d01", "attempt_id": "a1", "identity_epoch": EPOCH_429, "t1_bindings": T1_429,
        }
        r3_abort = {
            "sequence": 3, "receipt_digest": "3" * 64,
            "event": ledger.BRACKET_SESSION_ABORT_EVENT, "session_id": sid,
        }
        r4_late = {
            "sequence": 4, "receipt_digest": "4" * 64,
            "event": ledger.BRACKET_SESSION_FINALIZATION_EVENT, "session_id": sid,
            "slot": "d02", "attempt_id": "a2", "identity_epoch": EPOCH_429, "t1_bindings": T1_429,
        }
        obs1 = _obs(sid, "d01", "a1", 2, "2" * 64, EPOCH_429, T1_429)
        obs2_late = _obs(sid, "d02", "a2", 4, "4" * 64, EPOCH_429, T1_429)
        sess_bad = ledger.CalibrationBracketSession(
            session_id=sid, window_id="w1", plan_id="p1", plan_sha256="c" * 64,
            evidence_root_id="e1", runs_root="/nonexistent/r",
            capability_receipt_digest="1" * 64, capability_sequence=1,
            slot_attempt_ids={"d01": "a1", "d02": "a2", "d03": "a3"},
            state="aborted", abort_receipt_digest="3" * 64, abort_reason="window_exhausted",
            finalized_slots={"d01": obs1, "d02": obs2_late},
            session_kind=ledger.SESSION_KIND_DERIVATION, declared_slots=("d01", "d02", "d03"),
        )
        snap_bad = ledger.CalibrationLedgerSnapshot(
            ledger_schema=ledger.LEDGER_SCHEMA, ledger_path=self.root / "l.jsonl",
            head_sequence=4, head_digest="4" * 64, receipts=(r1, r2, r3_abort, r4_late),
            observations=(obs1, obs2_late), refusal_reasons=(), bracket_sessions=(sess_bad,),
            committed_head_sequence=4, committed_head_digest="4" * 64,
        )
        verdict_bad = self._write_verdict(
            sid, state="aborted", head_seq=3, head_digest="3" * 64,
            slots=[("d01", "a1"), ("d02", "a2")],
        )
        self.assertFalse(guard.terminal_in_prefix(snap_bad, sess_bad, 3, "3" * 64))
        with (
            patch.object(battery_float, "authenticate_committed_verdict", return_value=verdict_bad),
            self.assertRaises(battery_float.BatteryVerdictRefusal),
        ):
            guard.authenticate_harvest(self.root, snapshot=snap_bad, session_id=sid,
                                       preregistration_sha256=PREREG_DIGEST)

        # Out-of-order finalized session: terminal_slot d02 at seq 2, d01 at seq 3.
        r1_two = {**r1, "declared_slots": ["d01", "d02"], "slots": {k: r1["slots"][k] for k in ("d01", "d02")}}
        r2_d02 = {**r4_late, "sequence": 2, "receipt_digest": "2" * 64}
        r3_d01 = {**r2, "sequence": 3, "receipt_digest": "3" * 64}
        obs_d02 = _obs(sid, "d02", "a2", 2, "2" * 64, EPOCH_429, T1_429)
        obs_d01 = _obs(sid, "d01", "a1", 3, "3" * 64, EPOCH_429, T1_429)
        sess_ooo = replace(
            sess_bad, state="finalized", abort_receipt_digest=None, abort_reason=None,
            slot_attempt_ids={"d01": "a1", "d02": "a2"},
            finalized_slots={"d01": obs_d01, "d02": obs_d02},
            declared_slots=("d01", "d02"),
        )
        snap_ooo = replace(
            snap_bad, head_sequence=3, head_digest="3" * 64,
            receipts=(r1_two, r2_d02, r3_d01), observations=(obs_d02, obs_d01),
            bracket_sessions=(sess_ooo,), committed_head_sequence=3, committed_head_digest="3" * 64,
        )
        self.assertFalse(guard.terminal_in_prefix(snap_ooo, sess_ooo, 2, "2" * 64))
        self.assertFalse(guard.terminal_in_prefix(snap_ooo, sess_ooo, 3, "3" * 64))

        # Positive control: valid ordered aborted session with later unrelated append, plus blinded lexeme.
        class Blinded(str):
            def __eq__(self, other):
                raise AssertionError("bound value compared")
            def __hash__(self):
                raise AssertionError("bound value hashed")

        r3_d02 = {**r4_late, "sequence": 3, "receipt_digest": "3" * 64}
        r4_abort = {**r3_abort, "sequence": 4, "receipt_digest": "4" * 64}
        r5_other = {
            "sequence": 5, "receipt_digest": "5" * 64,
            "event": ledger.BRACKET_SESSION_OPEN_EVENT, "session_id": "later-session",
            "session_kind": ledger.SESSION_KIND_DERIVATION,
            "declared_slots": ["d01"],
            "slots": {"d01": {"attempt_id": "b1", "identity_epoch": EPOCH_429, "t1_bindings": T1_429}},
        }
        o1 = _obs(sid, "d01", "a1", 2, "2" * 64, EPOCH_429, T1_429, bound=Blinded("0.025"))
        o2 = _obs(sid, "d02", "a2", 3, "3" * 64, EPOCH_429, T1_429, bound=Blinded("0.025"))
        sess_ok = replace(
            sess_bad, abort_receipt_digest="4" * 64,
            finalized_slots={"d01": o1, "d02": o2},
        )
        snap_ok = replace(
            snap_bad, head_sequence=5, head_digest="5" * 64,
            receipts=(r1, r2, r3_d02, r4_abort, r5_other), observations=(o1, o2),
            bracket_sessions=(sess_ok,), committed_head_sequence=5, committed_head_digest="5" * 64,
        )
        verdict_ok = self._write_verdict(
            sid, state="aborted", head_seq=4, head_digest="4" * 64,
            slots=[("d01", "a1"), ("d02", "a2")],
        )
        self.assertTrue(guard.terminal_in_prefix(snap_ok, sess_ok, 4, "4" * 64))
        self.assertTrue(guard._same_attempts(snap_ok, sess_ok, verdict_ok))
        with patch.object(battery_float, "authenticate_committed_verdict", return_value=verdict_ok):
            self.assertEqual(
                guard.authenticate_harvest(self.root, snapshot=snap_ok, session_id=sid,
                                           preregistration_sha256=PREREG_DIGEST),
                verdict_ok,
            )

        # Compatibility control (test_epoch_continuation shifted-sequence snapshot):
        # row.sequence shifted while receipt_digest matches snapshot.receipts stays valid in terminal_in_prefix.
        sess_shifted = replace(
            sess_ok,
            finalized_slots={"d01": replace(o1, sequence=102), "d02": replace(o2, sequence=103)},
        )
        self.assertTrue(guard.terminal_in_prefix(snap_ok, sess_shifted, 4, "4" * 64))


class NestingAndCycleEdges(unittest.TestCase):
    def test_deeply_nested_and_cyclic_inputs_refuse_without_recursion_error(self):
        deep: dict = {"os_build": "25G83"}
        for _ in range(1500):
            deep = {"nested": deep}
        cyclic: dict = {"os_build": "25G83"}
        cyclic["self"] = cyclic

        self.assertTrue(guard.restricted_metadata(deep))
        self.assertTrue(guard.restricted_metadata(cyclic))

        # Positive control: shared DAG reference (not a cycle) is permitted for 25G83.
        shared = dict(EPOCH_83)
        self.assertFalse(guard.restricted_metadata({"a": shared, "b": shared, "list": [shared, shared]}))

        empty_snap = SimpleNamespace(receipts=(), observations=(), bracket_sessions=())
        for bad_decl in (deep, cyclic, {**rev6.declaration(), "extra": deep}):
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_sessions(empty_snap, (), bad_decl)
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_count_replay((), {}, bad_decl, set())
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_records([], (), bad_decl, repo_root=Path("/nonexistent"))
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_start_conditions({}, Path("/nonexistent"), bad_decl)
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_campaign_record((), {}, bad_decl, {})
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_close_record(SimpleNamespace(repo_root="/nonexistent"), (), {}, bad_decl, {})

        with self.assertRaises(issuer.PrepareRefusal):
            issuer.revision_six_count_replay((), {"s1": deep}, rev6.declaration(), set())
        with self.assertRaises(issuer.PrepareRefusal):
            issuer.revision_six_start_conditions(deep, Path("/nonexistent"), rev6.declaration())

        # Deeply nested JSON text in revision_six_declaration refuses cleanly without RecursionError.
        deep_json = "[" * 1500 + "]" * 1500
        deep_md = "# Revision 6 (sealed synthetic)\n\n```json\n" + deep_json + "\n```\n"
        with self.assertRaises(issuer.PrepareRefusal):
            issuer.revision_six_declaration(deep_md)


if __name__ == "__main__":
    unittest.main()
