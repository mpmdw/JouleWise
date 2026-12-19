"""Synthetic dependence diagnostics and explicit registration target checks."""

from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import replace
from decimal import Decimal, localcontext
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise import battery_float, calibration_ledger as ledger
from scripts import (
    harvest_window,
    issue_calibration_acceptance_generation as issuer,
)
from tests import test_acc_25g83_rev6 as rev6


EPOCH_83 = dict(issuer.REVISION_FIVE_EPOCH)
EPOCH_429 = {**EPOCH_83, "os_build": "25G429"}
PM_SHA = "a" * 64
T1_83 = {**EPOCH_83, "mlx_version": "0.31.2", "powermetrics_sha256": PM_SHA}
T1_429 = {**EPOCH_429, "mlx_version": "0.31.2", "powermetrics_sha256": PM_SHA}


class BlindedMember(dict):
    """Member mapping that records every read of b_fiducial_s."""

    def __init__(self, data: dict, reads: list[str]):
        super().__init__(data)
        self._reads = reads

    def __getitem__(self, key):
        if key == "b_fiducial_s":
            self._reads.append(super().__getitem__("member_id"))
        return super().__getitem__(key)

    def get(self, key, default=None):
        if key == "b_fiducial_s":
            self._reads.append(super().__getitem__("member_id"))
        return super().get(key, default)


def _obs(
    sid: str,
    slot: str,
    aid: str,
    seq: int,
    epoch: dict,
    t1: dict,
    bound: str = "0.025",
    disposition: str = "valid",
    locator: str = "/nonexistent/synthetic/custody",
) -> ledger.LedgerObservation:
    digest = f"{seq:064x}"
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
        disposition=disposition,
        custody_locator=locator,
        observation_kind="live-capture",
        bracket_session_id=sid,
        bracket_slot=slot,
    )


def _dependence_inputs():
    """Minimal clean 2-window x 3-slot 25G83 corpus for revision_six_dependence."""
    spec = (
        ("w1", "d01", "w1-d01", 2, "0.021"),
        ("w1", "d02", "w1-d02", 3, "0.023"),
        ("w1", "d03", "w1-d03", 4, "0.025"),
        ("w2", "d01", "w2-d01", 6, "0.022"),
        ("w2", "d02", "w2-d02", 7, "0.024"),
        ("w2", "d03", "w2-d03", 8, "0.026"),
    )
    observations = [
        _obs(sid, slot, aid, seq, dict(EPOCH_83), dict(T1_83), bound=bound)
        for sid, slot, aid, seq, bound in spec
    ]
    members = [{"member_id": aid, "b_fiducial_s": bound} for _, _, aid, _, bound in spec]
    records = {
        "w1": {
            "timing": {
                "start": "2026-10-01T00:00:00Z",
                "end": "2026-10-01T01:00:00Z",
                "previous_window_session_id": None,
                "start_to_start_interval": None,
                "inter_window_gap": None,
            }
        },
        "w2": {
            "timing": {
                "start": "2026-10-02T00:00:00Z",
                "end": "2026-10-02T01:00:00Z",
                "previous_window_session_id": "w1",
                "start_to_start_interval": 86400,
                "inter_window_gap": 82800,
            }
        },
    }
    screen = Decimal("0.014531")
    within = {"prediction_99_within_window_two_draw_s": "0.008"}
    ceiling_terms = {"Q99": Decimal("0.010"), "predecessor": Decimal("0.009")}
    return members, observations, records, screen, within, ceiling_terms


def _write_prereg(folder: Path, name: str, text: str) -> tuple[Path, str]:
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def _rev5_text(*os_builds: str, include_pm: bool = True) -> str:
    lines = ["# Synthetic Pre-Registration"]
    for build in os_builds:
        lines.append(f"os_build: {build}")
    if include_pm:
        lines.append(f"/usr/bin/powermetrics sha256 in force is {PM_SHA}")
    return "\n".join(lines) + "\n"


def _rev6_text(*, prose_build: str, json_build: str) -> str:
    block = rev6.declaration()
    block["identity_epoch"] = {**EPOCH_83, "os_build": json_build}
    return (
        _rev5_text(prose_build)
        + "\n# Revision 6 (sealed synthetic)\n\n```json\n"
        + json.dumps(block)
        + "\n```\n"
    )


class RevisionSixDependenceGate(unittest.TestCase):
    def test_positive_historical_25g83_dependence_arithmetic_preserved(self):
        members, observations, records, screen, within, ceiling_terms = _dependence_inputs()
        result = issuer.revision_six_dependence(
            members, observations, records, screen, within, ceiling_terms,
        )
        self.assertEqual(len(result["windows"]), 2)
        self.assertEqual([w["member_count"] for w in result["windows"]], [3, 3])
        self.assertEqual([w["median_s"] for w in result["windows"]], ["0.023", "0.024"])
        self.assertEqual(result["rho1_pairs"], 4)
        self.assertEqual(result["Q99"], "0.010")
        self.assertEqual(result["Q99_within"], "0.008")
        self.assertEqual(result["ceiling_set_by"], ["Q99"])
        with localcontext() as ctx:
            ctx.prec = issuer.DECIMAL_WORK_PRECISION
            expected_ratio = str((Decimal("0.024") - Decimal("0.023")) / screen)
        self.assertEqual(result["window_median_range_divided_by_S"], expected_ratio)

    def test_restricted_last_or_unreferenced_observation_refuses_before_first_b_conversion(self):
        base_members, base_obs, records, screen, within, ceiling_terms = _dependence_inputs()
        cases = []
        # 1. Restricted identity_epoch on last member observation
        obs_last_epoch = [*base_obs[:-1], replace(base_obs[-1], identity_epoch=dict(EPOCH_429))]
        cases.append(("last_member_epoch", base_members, obs_last_epoch))
        # 2. Restricted t1_bindings on last member observation (identity_epoch still 25G83)
        obs_last_t1 = [*base_obs[:-1], replace(base_obs[-1], t1_bindings=dict(T1_429))]
        cases.append(("last_member_t1", base_members, obs_last_t1))
        # 3. Clean members, but trailing unreferenced/invalid observation is 25G429
        extra = _obs("w2", "d04", "w2-d04", 9, dict(EPOCH_429), dict(T1_429),
                     disposition="ordinary-invalid")
        cases.append(("unreferenced_trailing_obs", base_members, [*base_obs, extra]))
        # 4. Reversed member order while restricted observation sits last
        cases.append(("reversed_member_order", list(reversed(base_members)), obs_last_t1))
        # 5. Case / outer-whitespace / blank / missing build variants on last observation
        for label, bad_build in (("case_ws", " 25g429 "), ("blank", " "), ("missing", None)):
            bad_t1 = dict(T1_83)
            if bad_build is None:
                bad_t1.pop("os_build")
            else:
                bad_t1["os_build"] = bad_build
            cases.append((f"variant_{label}", base_members, [*base_obs[:-1], replace(base_obs[-1], t1_bindings=bad_t1)]))

        for name, members, observations in cases:
            with self.subTest(case=name):
                b_reads: list[str] = []
                blinded_members = [BlindedMember(m, b_reads) for m in members]
                with patch.object(issuer, "Decimal", wraps=Decimal) as dec_spy:
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_dependence(
                            blinded_members, observations, records, screen, within, ceiling_terms,
                        )
                self.assertEqual(dec_spy.call_count, 0, "Decimal converted B before identity gate")
                self.assertEqual(b_reads, [], "b_fiducial_s read before identity gate")

    def test_restricted_member_or_record_metadata_and_malformed_inputs_refuse_before_b_conversion(self):
        base_members, base_obs, base_records, screen, within, ceiling_terms = _dependence_inputs()
        deep: dict = {"os_build": "25G83"}
        for _ in range(1500):
            deep = {"nested": deep}
        cyclic: dict = {"os_build": "25G83"}
        cyclic["self"] = cyclic

        cases = [
            ("restricted_last_member_meta",
             [*base_members[:-1], {**base_members[-1], "t1_bindings": dict(T1_429)}],
             base_obs, base_records),
            ("restricted_last_record_meta",
             base_members, base_obs,
             {**base_records, "w2": {**base_records["w2"], "extra": {"os_build": "25G429"}}}),
            ("deep_nested_record_meta",
             base_members, base_obs, {**base_records, "w2": {**base_records["w2"], "deep": deep}}),
            ("cyclic_member_meta",
             [*base_members[:-1], {**base_members[-1], "cycle": cyclic}],
             base_obs, base_records),
            ("string_members_container", "w1-d01", base_obs, base_records),
            ("string_observations_container", base_members, "obs", base_records),
            ("non_mapping_records", base_members, base_obs, []),
        ]
        for name, members, observations, records in cases:
            with self.subTest(case=name):
                b_reads: list[str] = []
                wrapped = ([BlindedMember(m, b_reads) for m in members]
                           if isinstance(members, list) else members)
                with patch.object(issuer, "Decimal", wraps=Decimal) as dec_spy:
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_dependence(
                            wrapped, observations, records, screen, within, ceiling_terms,
                        )
                self.assertEqual(dec_spy.call_count, 0, "Decimal converted B before gate")
                self.assertEqual(b_reads, [], "b_fiducial_s read before gate")


class ProactiveRegistrationPinEdges(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()

    def _clean_25g83_snapshot(
        self,
        sid: str,
        *,
        plan_id: str = "plan-25g83-1",
        plan_sha256: str = "c" * 64,
        runs_root: str | None = None,
        slot_count: int = 1,
    ) -> ledger.CalibrationLedgerSnapshot:
        runs = runs_root or str(self.root / "repo" / "runs")
        slots = tuple(f"d{i:02d}" for i in range(1, slot_count + 1))
        obs_list = []
        receipts = [{
            "sequence": 1,
            "receipt_digest": f"{1:064x}",
            "event": ledger.BRACKET_SESSION_OPEN_EVENT,
            "session_id": sid,
            "session_kind": ledger.SESSION_KIND_DERIVATION,
            "declared_slots": list(slots),
            "slots": {
                s: {"attempt_id": f"{sid}-{s}", "identity_epoch": dict(EPOCH_83), "t1_bindings": dict(T1_83)}
                for s in slots
            },
        }]
        for idx, s in enumerate(slots, 2):
            aid = f"{sid}-{s}"
            locator = str(Path(runs) / "instrument_validation" / aid)
            row = _obs(sid, s, aid, idx, dict(EPOCH_83), dict(T1_83), locator=locator)
            obs_list.append(row)
            receipts.append({
                "sequence": idx,
                "receipt_digest": row.receipt_digest,
                "event": ledger.BRACKET_SESSION_FINALIZATION_EVENT,
                "session_id": sid,
                "slot": s,
                "attempt_id": aid,
                "identity_epoch": dict(EPOCH_83),
                "t1_bindings": dict(T1_83),
            })
        sess = ledger.CalibrationBracketSession(
            session_id=sid,
            window_id="w1",
            plan_id=plan_id,
            plan_sha256=plan_sha256,
            evidence_root_id="e1",
            runs_root=runs,
            capability_receipt_digest=f"{1:064x}",
            capability_sequence=1,
            slot_attempt_ids={s: f"{sid}-{s}" for s in slots},
            state="finalized",
            finalized_slots={row.bracket_slot: row for row in obs_list},
            session_kind=ledger.SESSION_KIND_DERIVATION,
            declared_slots=slots,
        )
        head_seq = len(receipts)
        head_digest = receipts[-1]["receipt_digest"]
        return ledger.CalibrationLedgerSnapshot(
            ledger_schema=ledger.LEDGER_SCHEMA,
            ledger_path=self.root / "ledger.jsonl",
            head_sequence=head_seq,
            head_digest=head_digest,
            receipts=tuple(receipts),
            observations=tuple(obs_list),
            refusal_reasons=(),
            bracket_sessions=(sess,),
            committed_head_sequence=head_seq,
            committed_head_digest=head_digest,
        )

    def _build_harvest_env(self, case_name: str, *, prereg_text: str, revision6: bool = False):
        case_dir = self.root / case_name
        repo = case_dir / "repo"
        runs = repo / "runs"
        night_root = case_dir / "night-custody"
        archive_dest = case_dir / "archive"
        (night_root / "night").mkdir(parents=True)
        (runs / "instrument_validation").mkdir(parents=True)
        (repo / "configs/calibration").mkdir(parents=True)

        sid = "d079-epoch-25g83-r6-20261001T0001Z" if revision6 else "d079-25g83-s1"
        prereg_path, prereg_sha = _write_prereg(repo / "configs/calibration", "prereg.md", prereg_text)
        cal_plan = night_root / "calibration_plan.json"
        cal_plan_bytes = json.dumps({"plan_id": "cal-plan-1"}).encode("utf-8")
        cal_plan.write_bytes(cal_plan_bytes)
        cal_plan_sha = hashlib.sha256(cal_plan_bytes).hexdigest()

        wrapper = night_root / "run_chain.zsh"
        wrapper_text = "\n".join([
            "#!/bin/zsh",
            f"export SESSION_ID={sid}",
            f"export PLAN={cal_plan}",
            "export PLAN_ID=cal-plan-1",
            f"export PLAN_SHA256={cal_plan_sha}",
            f"export RUNS_ROOT={runs}",
            f"export CALIBRATION_LEDGER={runs / 'ledger.jsonl'}",
            f"export LEDGER_HEAD_PIN={repo / 'configs/calibration/calibration_ledger_head.json'}",
            f"export WINDOW_CUSTODY_ROOT={night_root}",
        ]) + "\n"
        wrapper.write_text(wrapper_text, encoding="utf-8")
        wrapper_sha = hashlib.sha256(wrapper.read_bytes()).hexdigest()
        sidecar = night_root / "run_chain.zsh.sha256"
        sidecar.write_text(f"{wrapper_sha}  {wrapper.name}\n", encoding="utf-8")

        head_sha = "e" * 40
        plan_doc = {
            "schema": "joulewise.night_plan.v2",
            "schema_version": 2,
            "plan_id": "night-plan-1",
            "receipt_class": "DIAGNOSTIC_NO_PACK",
            "t0_epoch_s": 1_790_000_000,
            "window_max_s": 3600,
            "authored_epoch_s": 1_789_999_000,
            "repo_head": head_sha,
            "measurement_root": str(repo),
            "measurement_head": head_sha,
            "chain_path": str(wrapper),
            "chain_sha256_path": str(sidecar),
            "custody_root": str(night_root),
            "registration_path": str(prereg_path),
        }
        plan_path = night_root / "night_plan.json"
        plan_path.write_text(json.dumps(plan_doc), encoding="utf-8")
        (night_root / "night/courier.sent").write_text("ok\n", encoding="utf-8")
        (night_root / "night/chain.exited").write_text("0\n", encoding="utf-8")
        if revision6:
            (night_root / "night/start_conditions.json").write_text(
                json.dumps({
                    "schema": "joulewise.revision6.start_conditions.v1",
                    "session_id": sid,
                    "result": "admitted",
                }),
                encoding="utf-8",
            )
            (night_root / "night/chain.exited").write_text(
                json.dumps({
                    "epoch_s": 1_790_003_500,
                    "monotonic_ns": 1_000_000_000,
                    "boot_id": "10101010-1010-4010-8010-101010101010",
                }),
                encoding="utf-8",
            )

        snap = self._clean_25g83_snapshot(
            sid,
            plan_id="cal-plan-1",
            plan_sha256=cal_plan_sha,
            runs_root=str(runs),
            slot_count=12 if revision6 else 1,
        )
        args = SimpleNamespace(
            plan=plan_path,
            custody=archive_dest,
            preregistration=prereg_path,
            preregistration_sha256=prereg_sha,
            session_ids=[sid],
            prior_harvest_record=[],
            uninstall=False,
        )

        def fake_runner(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 0, head_sha + "\n", "")

        return args, snap, fake_runner, archive_dest, sid

    def test_positive_historical_25g83_pins_preserved_across_check_harvest_and_battery_verdict(self):
        sid = "d079-25g83-s1"
        snap = self._clean_25g83_snapshot(sid)
        prereg_83, sha_83 = _write_prereg(self.root, "prereg_83.md", _rev5_text("25G83"))

        # 1. check() watch-only without preregistration -> rc 0
        watch_args = SimpleNamespace(
            acceptance=Path("/unused"), ledger=self.root / "ledger.jsonl",
            head_pin=self.root / "pin.json", repo_root=self.root,
            preregistration=None, preregistration_sha256=None,
            session_ids=[], battery_confounded_session_id=[], harvest_record=[],
        )
        with (
            patch.object(issuer, "load_calibration_acceptance_bound", return_value={
                "artifact_role": "issued", "acceptance_id": issuer.ACTIVE_ACCEPTANCE_ID,
                "identity_epoch": EPOCH_83,
            }),
            patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
            patch.object(issuer, "observe_machine", return_value=dict(T1_83)),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(issuer.check(watch_args), 0)

        # 2. check() with clean 25G83 preregistration + --session-ids reaches registration_dry_run
        check_args = SimpleNamespace(
            **{**vars(watch_args), "preregistration": prereg_83,
               "preregistration_sha256": sha_83, "session_ids": [sid]},
        )
        with (
            patch.object(issuer, "load_calibration_acceptance_bound", return_value={
                "artifact_role": "issued", "acceptance_id": issuer.ACTIVE_ACCEPTANCE_ID,
                "identity_epoch": EPOCH_83,
            }),
            patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
            patch.object(issuer, "observe_machine", return_value=dict(T1_83)),
            patch.object(issuer, "registration_dry_run", return_value=(0, ["ok"])) as dry_spy,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(issuer.check(check_args), 0)
        self.assertEqual(dry_spy.call_count, 1)

        # 3. _battery_verdict() with clean 25G83 preregistration reaches predates_battery_float
        pin_path = self.root / battery_float.LEDGER_HEAD_PIN
        pin_path.parent.mkdir(parents=True, exist_ok=True)
        pin_path.write_text("{}", encoding="utf-8")
        bv_args = SimpleNamespace(
            session_id=sid, ledger=self.root / "ledger.jsonl", head_pin=pin_path,
            repo_root=self.root, preregistration=prereg_83, preregistration_sha256=sha_83,
        )
        with (
            patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
            patch.object(battery_float, "predates_battery_float", return_value=True) as pre_spy,
            self.assertRaisesRegex(issuer.PrepareRefusal, "pre-A-R5b"),
        ):
            issuer._battery_verdict(bv_args)
        self.assertEqual(pre_spy.call_count, 1)

        # 4. harvest() with clean 25G83 preregistration (both Rev 5 and Rev 6) reaches replay
        for label, text, is_rev6 in (
            ("pos-rev5-25g83", _rev5_text("25G83"), False),
            ("pos-rev6-25g83", _rev6_text(prose_build="25G83", json_build="25G83"), True),
        ):
            with self.subTest(harvest_positive=label):
                h_args, h_snap, runner, _, _ = self._build_harvest_env(
                    label, prereg_text=text, revision6=is_rev6,
                )
                with (
                    patch.object(harvest_window, "load_calibration_ledger_snapshot", return_value=h_snap),
                    patch.object(battery_float, "authenticate_committed_verdict",
                                 side_effect=RuntimeError("POSITIVE_REACHED_REPLAY")) as auth_spy,
                    self.assertRaisesRegex(RuntimeError, "POSITIVE_REACHED_REPLAY"),
                ):
                    harvest_window.harvest(
                        h_args, runner=runner,
                        census=lambda parents: SimpleNamespace(clear=True),
                        now=lambda: 1_790_005_000,
                    )
                self.assertEqual(auth_spy.call_count, 1)

    def test_check_refuses_malformed_or_conflicting_preregistration_before_dry_run_interpretation(self):
        sid = "d079-epoch-25g83-r6-20261001T0001Z"
        snap = self._clean_25g83_snapshot(sid, slot_count=12)
        cases = (
            ("missing_os_build", _rev5_text()),
            ("conflicting_prose_builds", _rev5_text("25G83", "25G429")),
            ("rev6_prose_25g429_vs_json_25g83", _rev6_text(prose_build="25G429", json_build="25G83")),
        )
        for label, text in cases:
            with self.subTest(case=label):
                prereg_path, prereg_sha = _write_prereg(self.root, f"check_{label}.md", text)
                args = SimpleNamespace(
                    acceptance=Path("/unused"), ledger=self.root / "ledger.jsonl",
                    head_pin=self.root / "pin.json", repo_root=self.root,
                    preregistration=prereg_path, preregistration_sha256=prereg_sha,
                    session_ids=[sid], battery_confounded_session_id=[], harvest_record=[],
                )
                out = io.StringIO()
                with (
                    patch.object(issuer, "load_calibration_acceptance_bound", return_value={
                        "artifact_role": "issued", "acceptance_id": issuer.ACTIVE_ACCEPTANCE_ID,
                        "identity_epoch": EPOCH_83,
                    }),
                    patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
                    patch.object(issuer, "observe_machine", return_value=dict(T1_83)),
                    patch.object(issuer, "registration_dry_run",
                                 wraps=issuer.registration_dry_run) as r5_dry,
                    patch.object(issuer, "revision_six_dry_run",
                                 wraps=issuer.revision_six_dry_run) as r6_dry,
                    patch.object(issuer, "authenticate_battery_epoch",
                                 side_effect=AssertionError("battery replay reached")) as auth_spy,
                    redirect_stdout(out),
                ):
                    rc = issuer.check(args)
                self.assertEqual(rc, issuer.DRY_RUN_INADMISSIBLE_EXIT)
                self.assertEqual(r5_dry.call_count, 0, "registration_dry_run interpreted snapshot")
                self.assertEqual(r6_dry.call_count, 0, "revision_six_dry_run interpreted snapshot")
                self.assertEqual(auth_spy.call_count, 0)
                self.assertNotIn("admissible for prepare-candidate: yes", out.getvalue())

    def test_battery_verdict_refuses_malformed_or_conflicting_preregistration_before_probes(self):
        sid = "d079-25g83-s1"
        snap = self._clean_25g83_snapshot(sid)
        pin_path = self.root / battery_float.LEDGER_HEAD_PIN
        pin_path.parent.mkdir(parents=True, exist_ok=True)
        pin_path.write_text("{}", encoding="utf-8")

        cases = (
            ("missing_os_build", _rev5_text()),
            ("conflicting_prose_builds", _rev5_text("25G83", "25G429")),
            ("rev6_prose_25g83_vs_json_25g429", _rev6_text(prose_build="25G83", json_build="25G429")),
        )
        for label, text in cases:
            with self.subTest(case=label):
                prereg_path, prereg_sha = _write_prereg(self.root, f"bv_{label}.md", text)
                args = SimpleNamespace(
                    session_id=sid, ledger=self.root / "ledger.jsonl", head_pin=pin_path,
                    repo_root=self.root, preregistration=prereg_path, preregistration_sha256=prereg_sha,
                )
                with (
                    patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snap),
                    patch.object(battery_float, "predates_battery_float",
                                 side_effect=AssertionError("predates probe reached")) as pre_spy,
                    patch.object(battery_float, "verdict_record",
                                 side_effect=AssertionError("verdict_record reached")) as vr_spy,
                    self.assertRaises(issuer.PrepareRefusal),
                ):
                    issuer._battery_verdict(args)
                self.assertEqual((pre_spy.call_count, vr_spy.call_count), (0, 0))

    def test_harvest_refuses_restricted_malformed_or_conflicting_preregistration_before_interpretation(self):
        cases = (
            ("rev5_restricted_25g429", _rev5_text("25G429"), False),
            ("rev5_restricted_lower", _rev5_text("25g429"), False),
            ("rev5_missing_os_build", _rev5_text(), False),
            ("rev5_conflicting_prose", _rev5_text("25G83", "25G429"), False),
            ("rev6_prose_25g429_vs_json_25g83", _rev6_text(prose_build="25G429", json_build="25G83"), True),
        )
        for label, text, is_rev6 in cases:
            with self.subTest(case=label):
                h_args, h_snap, runner, archive_dest, sid = self._build_harvest_env(
                    f"harv-{label}", prereg_text=text, revision6=is_rev6,
                )
                with (
                    patch.object(harvest_window, "load_calibration_ledger_snapshot", return_value=h_snap),
                    patch.object(battery_float, "authenticate_committed_verdict",
                                 side_effect=AssertionError("verdict replay reached")) as auth_spy,
                    patch.object(harvest_window, "capture_rows",
                                 side_effect=AssertionError("capture_rows reached")) as cap_spy,
                    patch.object(harvest_window, "r9_window",
                                 side_effect=AssertionError("r9_window reached")) as r9_spy,
                    patch.object(issuer, "registration_dry_run",
                                 side_effect=AssertionError("registration_dry_run reached")) as dry_spy,
                    patch.object(issuer, "revision_six_count_replay",
                                 side_effect=AssertionError("count_replay reached")) as replay_spy,
                    self.assertRaises((harvest_window.HarvestRefusal, issuer.PrepareRefusal)) as caught,
                ):
                    harvest_window.harvest(
                        h_args, runner=runner,
                        census=lambda parents: SimpleNamespace(clear=True),
                        now=lambda: 1_790_005_000,
                    )
                self.assertEqual(
                    (auth_spy.call_count, cap_spy.call_count, r9_spy.call_count,
                     dry_spy.call_count, replay_spy.call_count),
                    (0, 0, 0, 0, 0),
                )
                self.assertFalse(archive_dest.exists())
                # Refusal emits no inventory path or digest.
                self.assertNotIn(str(self.root), str(caught.exception))
                self.assertNotIn(sid, str(caught.exception))


class ReplayCoverage(unittest.TestCase):
    def test_all_replay_sites_have_one_current_disposition(self):
        root = Path(__file__).resolve().parents[3]
        rows = json.loads((root / "tests/fixtures/custody_read_replay_allowlist.json").read_text())
        text = (root / "docs/design/physical-followups-calibration-custody.md").read_text()
        _, table = text.split("| Source | Function | Ordinal | Class |\n|---|---|---|---|\n")
        classes = {"GATE", "NAMED", "WRITER", "STEWARD", "CAMPAIGN", "BRACKET",
                   "METADATA", "ARCHIVE", "FIXTURE"}
        listed = []
        for line in table.split("\n\n", 1)[0].splitlines():
            source, function, ordinal, disposition = line.strip("| ").split(" | ")
            self.assertIn(disposition, classes)
            listed.append((source.strip("`"), function.strip("`"), int(ordinal)))
        self.assertCountEqual(listed, [(r["file"], r["function"], r["ordinal"]) for r in rows])
        self.assertEqual(len(listed), len(set(listed)))


if __name__ == "__main__":
    unittest.main()
