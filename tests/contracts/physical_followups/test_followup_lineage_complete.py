"""Blind synthetic lineage comparisons, including discarded and disputed receipts."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import unittest
from unittest.mock import patch

from joulewise import calibration_ledger as ledger
from joulewise.followup_lineage import inventory_lineage
from tests.contracts.physical_followups.test_followup_lineage import (
    EPOCH,
    LIMITS,
    T1,
    append_operation,
    capture,
    encode,
    export,
    hashes,
    head,
    night,
    pin,
    quarantine,
)


BLINDING_FORBIDDEN_RE = r"private-|[a-f0-9]{32}|locator|artifact|sha256|digest|lexeme|bound"
LARGE_LIMITS = dict(max_bytes=5_000_000, max_records=2_500, max_pairs=100)


def sha(tag: str) -> str:
    return hashlib.sha256(tag.encode("utf-8")).hexdigest()


def standalone_res(
    prefix,
    attempt: str,
    *,
    epoch=EPOCH,
    binding=T1,
    locator: str = "private-locator",
    historical: bool = False,
):
    rows = list(prefix)
    event = (
        ledger.HISTORICAL_IMPORT_RESERVATION_EVENT
        if historical
        else "reservation"
    )
    provenance = (
        {"custody_manifest": "a" * 64, "disposition_table": "b" * 64}
        if historical
        else None
    )
    rows.append(
        ledger._new_receipt(
            sequence=len(rows) + 1,
            predecessor_digest=head(rows),
            event=event,
            attempt_id=attempt,
            historical_import_input_sha256=provenance,
            artifacts={},
            content_id=None,
            identity_epoch=epoch,
            t1_bindings=binding,
            custody_locator=locator,
            disposition="pending",
            capture_wall_time_s=None,
            exact_bound_lexeme_s=None,
        )
    )
    return rows


def standalone_fin(
    prefix,
    attempt: str,
    *,
    tag: str | None = "a",
    extra_artifacts: dict[str, str] | None = None,
    status: str = "valid",
    epoch=EPOCH,
    binding=T1,
    bound: str | None = "private-nonnumeric",
    locator: str = "private-locator",
    historical: bool = False,
):
    rows = list(prefix)
    artifacts = {**hashes(tag), **(extra_artifacts or {})}
    event = (
        ledger.HISTORICAL_IMPORT_FINALIZATION_EVENT
        if historical
        else "finalization"
    )
    rows.append(
        ledger._new_receipt(
            sequence=len(rows) + 1,
            predecessor_digest=head(rows),
            event=event,
            attempt_id=attempt,
            historical_import_input_sha256=None,
            artifacts=artifacts,
            content_id=ledger.content_id_from_artifact_hashes(artifacts),
            identity_epoch=epoch,
            t1_bindings=binding,
            custody_locator="" if status == "abandoned" and tag is None else locator,
            disposition=status,
            capture_wall_time_s=None if status == "abandoned" and tag is None else "101",
            exact_bound_lexeme_s=None if status == "abandoned" and tag is None else bound,
        )
    )
    return rows


def session_identity(
    *,
    sid: str = "private-session",
    window: str = "private-window",
    plan: str = "private-plan",
    plan_sha: str = "a" * 64,
    runs_root: str = "private-root",
    evidence_root: str = "private-evidence",
):
    return dict(
        session_id=sid,
        window_id=window,
        plan_id=plan,
        plan_sha256=plan_sha,
        runs_root=runs_root,
        evidence_root_id=evidence_root,
    )


def open_session(
    prefix,
    *,
    identity=None,
    kind: str = "derivation",
    slot_names=("d01", "d02"),
    attempt_prefix: str = "private-s-",
    epoch=EPOCH,
    binding=T1,
):
    rows = list(prefix)
    ident = session_identity() if identity is None else identity
    names = ("pre", "post") if kind == "bracket" else tuple(slot_names)
    slots = {
        name: dict(
            attempt_id=f"{attempt_prefix}{name}",
            custody_locator=f"private-path-{name}",
            expected_time_role=name,
            identity_epoch=epoch,
            t1_bindings=binding,
        )
        for name in names
    }
    extra = dict(session_kind=kind, declared_slots=list(names)) if kind == "derivation" else {}
    rows.append(
        ledger._new_bracket_session_record(
            sequence=len(rows) + 1,
            predecessor_digest=head(rows),
            event=ledger.BRACKET_SESSION_OPEN_EVENT,
            session_identity=ident,
            fields=dict(slots=slots, **extra),
        )
    )
    return rows


def claim_slot(prefix, *, identity, slot: str, attempt: str, claim_id: str = "private-claim"):
    rows = list(prefix)
    rows.append(
        ledger._new_bracket_session_record(
            sequence=len(rows) + 1,
            predecessor_digest=head(rows),
            event=ledger.BRACKET_SESSION_SLOT_CLAIM_EVENT,
            session_identity=identity,
            fields=dict(slot=slot, attempt_id=attempt, claim_id=claim_id),
        )
    )
    return rows


def finalize_slot(
    prefix,
    *,
    identity,
    slot: str,
    attempt: str,
    tag: str | None = "slot-tag",
    extra_artifacts: dict[str, str] | None = None,
    status: str = "valid",
    epoch=EPOCH,
    binding=T1,
    locator: str | None = None,
    bound: str = "private-nonnumeric",
):
    rows = list(prefix)
    artifacts = {**hashes(tag), **(extra_artifacts or {})}
    rows.append(
        ledger._new_bracket_session_record(
            sequence=len(rows) + 1,
            predecessor_digest=head(rows),
            event=ledger.BRACKET_SESSION_FINALIZATION_EVENT,
            session_identity=identity,
            fields=dict(
                slot=slot,
                attempt_id=attempt,
                artifact_sha256=artifacts,
                content_id=ledger.content_id_from_artifact_hashes(artifacts),
                disposition=status,
                custody_locator=f"private-path-{slot}" if locator is None else locator,
                identity_epoch=epoch,
                t1_bindings=binding,
                capture_wall_time_s="101",
                exact_bound_lexeme_s=bound,
            ),
        )
    )
    return rows


def abort_session(prefix, *, identity, finalized_slots, unused_slots, reason="private-reason"):
    rows = list(prefix)
    rows.append(
        ledger._new_bracket_session_record(
            sequence=len(rows) + 1,
            predecessor_digest=head(rows),
            event=ledger.BRACKET_SESSION_ABORT_EVENT,
            session_identity=identity,
            fields=dict(
                finalized_slots=list(finalized_slots),
                unused_slots=list(unused_slots),
                reason=reason,
            ),
        )
    )
    return rows


def bridge_with_residue(prefix, residue: bytes, *, active_intent=None):
    """Build (raw_bytes, receipts_list) with an authenticated abandon-tail bridge."""
    before = encode(prefix)
    if residue == b"":
        legacy_journal = {
            "path": "private-journal",
            "length": 4,
            "sha256": sha("private-jtail"),
            "observed_tail_hex": b"tail".hex(),
            "observed_tail_sha256": hashlib.sha256(b"tail").hexdigest(),
        }
        bridge = ledger._new_abandonment_receipt(
            receipts=prefix,
            residue_start_offset=len(before),
            residue=b"",
            receipt_offset=len(before),
            reason_code="private-code",
            active_intent=active_intent,
            actor_type="operator",
            actor_identity="private-operator",
            attestation_reason="private-reason",
            legacy_journal=legacy_journal,
        )
        raw = before + encode([bridge])
    else:
        sep = b"" if residue.endswith(b"\n") else b"\n"
        receipt_offset = len(before) + len(residue) + len(sep)
        bridge = ledger._new_abandonment_receipt(
            receipts=prefix,
            residue_start_offset=len(before),
            residue=residue,
            receipt_offset=receipt_offset,
            reason_code="private-code",
            active_intent=active_intent,
            actor_type="operator",
            actor_identity="private-operator",
            attestation_reason="private-reason",
        )
        raw = before + residue + sep + encode([bridge])
    return raw, [*prefix, bridge]


def append_governed_at_raw(raw_so_far: bytes, receipts, target):
    """Append an authenticated intent + target after an arbitrary physical offset."""
    core = ledger._target_core(target)
    intent = ledger._new_append_intent(
        receipts=receipts,
        byte_offset=len(raw_so_far),
        target_core=core,
        operation_key=ledger._operation_key_for_core(core),
    )
    committed = ledger._intent_target_receipt(
        intent,
        sequence=len(receipts) + 2,
        predecessor_digest=intent["receipt_digest"],
    )
    new_rows = [*receipts, intent, committed]
    return raw_so_far + encode([intent, committed]), new_rows


def build_common_402_prefix():
    """Build 402 valid receipts: 196 historical imports (392) + 2 bracket sessions (10)."""
    rows = []
    for i in range(196):
        rows = capture(
            rows,
            attempt=f"private-hist-{i:03d}",
            tag=f"hist-{i:03d}",
            historical=True,
        )
    for k in range(2):
        ident = session_identity(
            sid=f"private-base-sess-{k}",
            window=f"private-base-win-{k}",
            plan=f"private-base-plan-{k}",
        )
        rows = open_session(
            rows,
            identity=ident,
            kind="bracket",
            attempt_prefix=f"private-base-{k}-",
        )
        for slot in ("pre", "post"):
            aid = f"private-base-{k}-{slot}"
            rows = claim_slot(
                rows,
                identity=ident,
                slot=slot,
                attempt=aid,
                claim_id=f"private-base-claim-{k}-{slot}",
            )
            rows = finalize_slot(
                rows,
                identity=ident,
                slot=slot,
                attempt=aid,
                tag=f"base-{k}-{slot}",
            )
    assert len(rows) == 402
    return rows


def assert_strictly_blind_no_io(test_case: unittest.TestCase, fn):
    stdout, stderr = io.StringIO(), io.StringIO()

    def forbidden(*args, **kwargs):
        raise AssertionError("lineage comparison attempted forbidden external I/O")

    with (
        redirect_stdout(stdout),
        redirect_stderr(stderr),
        patch("builtins.open", forbidden),
        patch("pathlib.Path.open", forbidden),
        patch.object(ledger, "read_authentication_input", forbidden),
        patch.object(ledger, "artifact_hashes", forbidden),
        patch.object(ledger.subprocess, "run", forbidden),
    ):
        report = fn()
    test_case.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
    test_case.assertEqual(report["authority"], "unresolved")
    text = json.dumps(report, allow_nan=False)
    test_case.assertNotRegex(text, BLINDING_FORBIDDEN_RE)
    return report


class TestDiscriminatoryControls(unittest.TestCase):
    """Passing controls on pinned head 4ba66453 validating fixtures and baseline invariants."""

    def test_control_baseline_five_clean_branches_from_402_common_receipts(self):
        base = build_common_402_prefix()
        b0 = base
        b1 = capture(capture(capture(capture(capture(base, attempt="private-b1-1", tag="b1-1"),
                                             attempt="private-b1-2", tag="b1-2"),
                                     attempt="private-b1-3", tag="b1-3"),
                             attempt="private-b1-4", tag="b1-4"),
                     attempt="private-b1-5", tag="b1-5")
        b2 = capture(capture(capture(capture(base, attempt="private-b2-1", tag="b2-1"),
                                     attempt="private-b2-2", tag="b2-2"),
                             attempt="private-b2-3", tag="b2-3"),
                     attempt="private-b2-4", tag="b2-4")
        b3 = capture(capture(capture(base, attempt="private-b3-1", tag="b3-1"),
                             attempt="private-b3-2", tag="b3-2"),
                     attempt="private-b3-3", tag="b3-3")
        b4 = capture(capture(base, attempt="private-b4-1", tag="b4-1"),
                     attempt="private-b4-2", tag="b4-2")
        exports = [
            export(b0),
            export(b1),
            (encode(b2), pin(b0), pin(b2)),
            export(b3),
            export(b4),
        ]
        report = assert_strictly_blind_no_io(
            self,
            lambda: inventory_lineage(exports, baseline=pin(base), **LARGE_LIMITS),
        )
        self.assertEqual([s["head"] for s in report["sources"]], [402, 412, 410, 408, 406])
        self.assertTrue(all(s["baseline"] is True and s["issues"] == [] for s in report["sources"]))
        self.assertEqual(
            [s["pin_relation"] for s in report["sources"]],
            ["exact", "exact", "physical_ahead", "exact", "exact"],
        )
        self.assertEqual(len(report["pairs"]), 10)
        for pair in report["pairs"]:
            self.assertEqual(pair["common"], 402)
            expected = "left_prefix" if pair["left"] == 0 else "fork"
            self.assertEqual(pair["relation"], expected)

    def test_control_no_bound_or_locator_comparison_or_leak(self):
        a = capture(bound="private-bound-1", locator="private-loc-1")
        b = capture(bound="private-bound-2", locator="private-loc-2")
        report = assert_strictly_blind_no_io(
            self,
            lambda: inventory_lineage([export(a), export(b)], baseline=pin([]), **LIMITS),
        )
        self.assertEqual(report["sources"][0]["attempts"], report["sources"][1]["attempts"])
        self.assertEqual(report["attempt_conflicts"], [])
        self.assertEqual(report["pairs"][0]["relation"], "fork")

    def test_control_generic_bad_json_tail_already_preserves_prefix(self):
        a = capture(attempt="private-shared", tag="one")
        b = capture(attempt="private-shared", tag="two")
        raw_a, pin_a, _ = export(a)
        report = inventory_lineage(
            [(raw_a + b"not-json\n", pin_a, pin_a), export(b)],
            baseline=pin([]),
            **LIMITS,
        )
        s0 = report["sources"][0]
        self.assertEqual(s0["head"], 2)
        self.assertIn("calibration_ledger_malformed", s0["issues"])
        self.assertIn("calibration_ledger_recovery_required", s0["issues"])
        self.assertEqual(report["pairs"][0]["common"], 1)
        self.assertEqual(report["pairs"][0]["relation"], "fork")
        self.assertEqual(report["attempt_conflicts"], [1])

    def test_control_single_pass_scan_on_duplicate_exports(self):
        item = export(capture())
        with patch.object(
            ledger, "_scan_physical_ledger", wraps=ledger._scan_physical_ledger
        ) as scan:
            report = inventory_lineage([item] * 4, baseline=pin([]), **LIMITS)
        self.assertEqual(scan.call_count, 1)
        self.assertTrue(all(p["same_bytes"] and p["relation"] == "equal" for p in report["pairs"]))

    def test_control_alias_coercion_distinct_ordinals(self):
        h1 = capture(epoch={**EPOCH, "sampling_interval_ms": 1})
        h2 = capture(epoch={**EPOCH, "sampling_interval_ms": 1.0})
        h3 = capture(epoch={**EPOCH, "sampling_interval_ms": True})
        report = inventory_lineage(
            [export(h1), export(h2), export(h3)],
            baseline=pin([]),
            **LIMITS,
        )
        epochs = [s["attempts"][0]["epoch"] for s in report["sources"]]
        self.assertEqual(len(set(epochs)), 3)
        self.assertEqual(report["attempt_conflicts"], [1])

    def test_control_pair_symmetry_and_input_order_invariance(self):
        root = capture()
        ext = capture(root, attempt="private-ext", tag="ext")
        fwd = inventory_lineage([export(root), export(ext)], baseline=pin(root), **LIMITS)
        rev = inventory_lineage([export(ext), export(root)], baseline=pin(root), **LIMITS)
        self.assertEqual(fwd["pairs"][0]["relation"], "left_prefix")
        self.assertEqual(rev["pairs"][0]["relation"], "right_prefix")
        self.assertEqual(fwd["pairs"][0]["common"], rev["pairs"][0]["common"])
        self.assertEqual(fwd["authority"], "unresolved")
        self.assertEqual(rev["authority"], "unresolved")


class TestLineageV2Contract(unittest.TestCase):
    """Tier 2 v2 addendum contract tests (MUST FAIL RED on pinned head 4ba66453)."""

    def compare(self, *inputs, baseline=None, **limits):
        return inventory_lineage(
            inputs,
            baseline=pin([]) if baseline is None else baseline,
            **{**LARGE_LIMITS, **limits},
        )

    def assert_witness_invariants(self, report):
        seen_attempts = {
            row["attempt"]
            for s in report["sources"]
            for row in (*s["attempts"], *s["finals"])
        }
        seen_contents = {
            row["content"]
            for s in report["sources"]
            for row in s["finals"]
            if row["content"] is not None
        }
        self.assertTrue(set(report["attempt_conflicts"]) <= seen_attempts)
        self.assertTrue(set(report["content_conflicts"]) <= seen_contents)
        self.assertTrue(set(report["copies"]) <= seen_contents)

    # --- R1: Disputed / orphan / duplicate / epoch-mismatched finals witnesses ---

    def test_orphan_finalization_witnessed_without_manufacturing_reservation(self):
        orphan = standalone_fin([], "private-orphan", tag="shared", status="ordinary-invalid")
        real = capture(attempt="private-real", tag="shared", status="valid")
        report = assert_strictly_blind_no_io(
            self, lambda: self.compare(export(orphan), export(real))
        )
        s0, s1 = report["sources"]
        self.assertEqual(s0["attempts"], [])
        self.assertIn("attempt_origins", s0)
        self.assertIn("finals", s0)
        self.assertEqual(s0["attempt_origins"], [])
        self.assertEqual(len(s0["finals"]), 1)
        f0 = s0["finals"][0]
        self.assertEqual(
            (f0["at"], f0["session"], f0["slot"], f0["origin"], f0["disposition"], f0["status"]),
            (1, None, None, "live", "ordinary-invalid", "disputed"),
        )
        self.assertIsNotNone(f0["content"])
        self.assertIsNotNone(f0["vector"])
        self.assertEqual(s1["finals"][0]["status"], "accepted")
        self.assertEqual(f0["content"], s1["finals"][0]["content"])
        self.assertEqual(report["copies"], [f0["content"]])
        self.assertEqual(report["content_conflicts"], [f0["content"]])
        self.assert_witness_invariants(report)

    def test_duplicate_and_conflicting_finals_witnessed_and_distinguished(self):
        b1 = capture(attempt="private-a1", tag="orig1", status="valid")
        b1 = standalone_fin(b1, "private-a1", tag="dup-shared", status="valid")
        b2 = capture(attempt="private-a2", tag="orig2", status="valid")
        b2 = standalone_fin(b2, "private-a2", tag="dup-shared", status="ordinary-invalid")
        report = assert_strictly_blind_no_io(
            self, lambda: self.compare(export(b1), export(b2))
        )
        for src, expected_dup_disp in zip(report["sources"], ("valid", "ordinary-invalid")):
            self.assertEqual(len(src["attempts"]), 1)
            self.assertEqual(src["attempts"][0]["final"], 2)
            self.assertIn("finals", src)
            self.assertEqual(len(src["finals"]), 2)
            self.assertEqual((src["finals"][0]["at"], src["finals"][0]["status"]), (2, "accepted"))
            self.assertEqual(
                (src["finals"][1]["at"], src["finals"][1]["disposition"], src["finals"][1]["status"]),
                (3, expected_dup_disp, "disputed"),
            )
        dup_content = report["sources"][0]["finals"][1]["content"]
        self.assertEqual(dup_content, report["sources"][1]["finals"][1]["content"])
        self.assertEqual(report["content_conflicts"], [dup_content])
        self.assertEqual(report["copies"], [dup_content])
        self.assert_witness_invariants(report)

    def test_standalone_final_epoch_and_t1_mismatch_witnessed_explicitly(self):
        e2 = {**EPOCH, "os_build": "private-other-os"}
        t2 = {**T1, "powermetrics_sha256": "c" * 64}
        r0 = standalone_res([], "private-a1", epoch=EPOCH, binding=T1)
        r0 = standalone_fin(r0, "private-a1", tag="shared", epoch=e2, binding=t2)
        r1 = capture(attempt="private-a2", tag="shared", epoch=EPOCH, binding=T1)
        report = assert_strictly_blind_no_io(
            self, lambda: self.compare(export(r0), export(r1))
        )
        s0, s1 = report["sources"]
        self.assertEqual((s0["attempts"][0]["epoch"], s0["attempts"][0]["t1"]), (1, 1))
        self.assertIn("finals", s0)
        f0 = s0["finals"][0]
        self.assertEqual((f0["at"], f0["status"]), (2, "accepted"))
        self.assertNotEqual(f0["epoch"], s0["attempts"][0]["epoch"])
        self.assertNotEqual(f0["t1"], s0["attempts"][0]["t1"])
        self.assertEqual(s1["finals"][0]["epoch"], 1)
        self.assertEqual(report["attempt_conflicts"], [s0["attempts"][0]["attempt"]])
        self.assertEqual(report["content_conflicts"], [f0["content"]])
        self.assert_witness_invariants(report)

    def test_bracket_session_rejected_final_witnessed_as_disputed(self):
        ident = session_identity()
        e2 = {**EPOCH, "os_build": "private-bad-os"}
        rows = open_session([], identity=ident, attempt_prefix="private-b-")
        rows = claim_slot(rows, identity=ident, slot="d01", attempt="private-b-d01")
        rows = finalize_slot(
            rows, identity=ident, slot="d01", attempt="private-b-d01", tag="bad-epoch", epoch=e2
        )
        report = assert_strictly_blind_no_io(self, lambda: self.compare(export(rows)))
        src = report["sources"][0]
        self.assertIn("calibration_ledger_bracket_session_conflict", src["issues"])
        self.assertIsNone(src["attempts"][0]["final"])
        self.assertEqual(src["attempts"][0]["disposition"], "reserved")
        self.assertIn("finals", src)
        self.assertIn("session_ordinals", src)
        self.assertEqual(len(src["finals"]), 1)
        f0 = src["finals"][0]
        self.assertEqual(
            (f0["at"], f0["session"], f0["slot"], f0["status"]),
            (3, src["session_ordinals"][0], 1, "disputed"),
        )
        self.assertNotEqual(f0["epoch"], src["attempts"][0]["epoch"])
        self.assertEqual(report["attempt_conflicts"], [src["attempts"][0]["attempt"]])
        self.assert_witness_invariants(report)

    # --- R2: Genuine business state at every prefix; rejected opens/reservations ---

    def test_rejected_duplicate_session_open_never_active_and_reused_attempt_final_witnessed(self):
        id1 = session_identity(sid="private-s1")
        id2 = session_identity(sid="private-s2", window="private-w2")
        base = open_session([], identity=id1, attempt_prefix="private-a-")
        base = finalize_slot(base, identity=id1, slot="d01", attempt="private-a-d01", tag="t1")
        base = finalize_slot(base, identity=id1, slot="d02", attempt="private-a-d02", tag="t2")
        # duplicate session_id after finalized session
        dup_sid = open_session(base, identity=id1, attempt_prefix="private-dup-")
        # fresh session_id reusing declared attempt + admitted finalization
        reused = open_session(base, identity=id2, attempt_prefix="private-a-")
        reused = finalize_slot(
            reused, identity=id2, slot="d01", attempt="private-a-d01", tag="t-conflict"
        )
        report = assert_strictly_blind_no_io(
            self, lambda: self.compare(export(dup_sid), export(reused))
        )
        s_dup, s_reused = report["sources"]
        for src in (s_dup, s_reused):
            self.assertNotIn("calibration_ledger_bracket_session_open", src["issues"])
            self.assertIn("calibration_ledger_bracket_session_conflict", src["issues"])
            self.assertEqual(src["state"]["open"], [])
            self.assertEqual(src["sessions"][0]["state"], "finalized")
            self.assertEqual(src["sessions"][1]["state"], "rejected")
            self.assertIsNone(src["sessions"][1]["terminal"])
            self.assertEqual(
                [a["disposition"] for a in src["attempts"][2:]],
                ["rejected", "rejected"],
            )
        self.assertEqual(s_dup["session_ordinals"][0], s_dup["session_ordinals"][1])
        self.assertNotEqual(s_reused["session_ordinals"][0], s_reused["session_ordinals"][1])
        disputed = s_reused["finals"][-1]
        self.assertEqual(
            (disputed["at"], disputed["session"], disputed["slot"], disputed["status"]),
            (5, s_reused["session_ordinals"][1], None, "disputed"),
        )
        self.assertEqual(report["attempt_conflicts"], [s_reused["attempts"][0]["attempt"]])
        self.assert_witness_invariants(report)

    def test_rejected_duplicate_standalone_reservation_never_pending_at_any_prefix(self):
        e2 = {**EPOCH, "os_build": "private-drift-os"}
        # duplicate reservation after finalization
        after_fin = capture(attempt="private-a1", tag="t1")
        after_fin = standalone_res(after_fin, "private-a1", epoch=e2)
        # Duplicate reservation while first is still pending, then finalized
        while_pend_p2 = standalone_res([], "private-a2")
        while_pend_p2 = standalone_res(while_pend_p2, "private-a2")
        while_pend_full = standalone_fin(while_pend_p2, "private-a2", tag="t2")
        report = assert_strictly_blind_no_io(
            self,
            lambda: self.compare(export(after_fin), export(while_pend_p2), export(while_pend_full)),
        )
        s_after, s_pend2, s_pend_full = report["sources"]
        self.assertNotIn("calibration_ledger_pending", s_after["issues"])
        self.assertIn("calibration_ledger_attempt_conflict", s_after["issues"])
        self.assertEqual(s_after["state"]["pending"], [])
        self.assertEqual(s_after["attempts"][1]["disposition"], "rejected")
        self.assertEqual(s_pend2["state"]["pending"], [1])
        self.assertEqual(s_pend2["attempts"][1]["disposition"], "rejected")
        self.assertEqual(s_pend_full["state"]["pending"], [])
        pair_12 = next(p for p in report["pairs"] if (p["left"], p["right"]) == (1, 2))
        self.assertEqual(pair_12["common"], 2)
        self.assertEqual(pair_12["state"]["pending"], [1])
        self.assertIn(s_after["attempts"][0]["attempt"], report["attempt_conflicts"])
        self.assert_witness_invariants(report)

    def test_mismatched_origin_final_rejected_and_reservation_stays_pending(self):
        rows = standalone_res([], "private-mixed", historical=True)
        rows = standalone_fin(rows, "private-mixed", tag="x", historical=False)
        report = assert_strictly_blind_no_io(self, lambda: self.compare(export(rows)))
        src = report["sources"][0]
        self.assertIn("calibration_ledger_attempt_conflict", src["issues"])
        self.assertIn("calibration_ledger_pending", src["issues"])
        self.assertEqual(src["state"]["pending"], [1])
        self.assertEqual(src["attempts"][0]["disposition"], "pending")
        self.assertIsNone(src["attempts"][0]["final"])
        self.assertIn("attempt_origins", src)
        self.assertIn("finals", src)
        self.assertEqual(src["attempt_origins"], ["historical"])
        self.assertEqual(
            (src["finals"][0]["at"], src["finals"][0]["origin"], src["finals"][0]["status"]),
            (2, "live", "disputed"),
        )
        self.assertEqual(report["attempt_conflicts"], [1])
        self.assert_witness_invariants(report)

    # --- R3: Authenticated quarantine bridge coordinate + byte count only ---

    def test_quarantine_bridge_marked_by_coordinate_and_byte_count_without_interpreting_residue(self):
        legacy = capture(attempt="private-a1", tag="t1")
        # Under the legacy protocol such a continuation enters the physical
        # chain. A later abandonment cannot retroactively hide it.
        continuation = capture(legacy, attempt="private-a1", tag="other-content")
        raw, alleged = bridge_with_residue(legacy, encode(continuation[len(legacy):]))
        legacy_report = self.compare((raw, pin(alleged), pin(alleged)))
        source = legacy_report["sources"][0]
        self.assertEqual(source["head"], len(continuation))
        self.assertIn("calibration_ledger_chain_conflict", source["issues"])
        self.assertEqual(legacy_report["attempt_conflicts"], [1])
        self.assertEqual(source["bridges"], [])
        # With a governed prefix, the same kind of ungoverned continuation
        # is inadmissible. Only an authenticated bridge may cross the gap.
        base = append_operation(append_operation([], legacy[0]), legacy[1])
        conflict_receipts = capture(base, attempt="private-a1", tag="other-content")[len(base):]
        receipt_residue = encode(conflict_receipts)
        noise_residue = b"private-noise"
        raw_noise, rows_noise = bridge_with_residue(base, noise_residue)
        raw_receipts, rows_receipts = bridge_with_residue(base, receipt_residue)
        raw_zero, rows_zero = bridge_with_residue(base, b"")
        report = assert_strictly_blind_no_io(
            self,
            lambda: self.compare(
                export(base),
                (raw_noise, pin(rows_noise), pin(rows_noise)),
                (raw_receipts, pin(rows_receipts), pin(rows_receipts)),
                (raw_zero, pin(rows_zero), pin(rows_zero)),
            ),
        )
        clean, noise, bridged_receipts, contiguous = report["sources"]
        self.assertIn("bridges", clean)
        self.assertIn("finals", clean)
        self.assertEqual(clean["bridges"], [])
        self.assertEqual(noise["bridges"], [{"at": 5, "bytes": len(noise_residue)}])
        self.assertEqual(bridged_receipts["bridges"], [{"at": 5, "bytes": len(receipt_residue)}])
        self.assertEqual(contiguous["bridges"], [{"at": 5, "bytes": 0}])
        for src in (clean, noise, bridged_receipts, contiguous):
            self.assertEqual(src["issues"], [])
            self.assertEqual(src["attempts"], clean["attempts"])
            self.assertEqual(src["finals"], clean["finals"])
        self.assertEqual(report["attempt_conflicts"], [])
        self.assertEqual(report["content_conflicts"], [])
        self.assertEqual(report["copies"], [])

    # --- R4: Prefix, semantic conflicts, bridges & suffix under type/int/nesting failures ---

    def test_type_integer_and_nesting_tail_failures_preserve_prefix_conflicts_and_suffix_status(self):
        # Prefix carries both a content conflict and a noncanonical admitted line
        base_a = capture(attempt="private-shared", tag="one", status="valid")
        base_a = capture(base_a, attempt="private-copy", tag="one", status="ordinary-invalid")
        raw_a = encode(base_a).replace(b'"sequence":2', b'"sequence":1,"sequence":2', 1)
        base_b = capture(attempt="private-shared", tag="two", status="valid")
        template_row = dict(standalone_res(base_a, "private-bad")[-1])
        bad_disp_dict = ledger.canonical_json_bytes({**template_row, "disposition": {}}) + b"\n"
        bad_nan = (
            ledger.canonical_json_bytes(template_row).replace(b'"private-epoch"', b"NaN", 1) + b"\n"
        )
        bad_nested = (
            ledger.canonical_json_bytes(template_row).replace(
                b'"private-epoch"', b"[" * 1200 + b"1" + b"]" * 1200, 1
            )
            + b"\n"
        )
        bad_suffixes = [
            ("bracket_event_list", b'{"schema_version":"joulewise.calibration_window_bracket_session.v1","event":[]}\n'),
            ("receipt_disposition_dict", bad_disp_dict),
            ("int_over_4300_digits", b'{"x":' + b"9" * 5000 + b"}\n"),
            ("deep_nesting_recursion", bad_nested),
            ("nonfinite_nan_float", bad_nan),
        ]
        for label, suffix_bytes in bad_suffixes:
            with self.subTest(failure_mode=label):
                with patch.object(
                    ledger, "_scan_physical_ledger", wraps=ledger._scan_physical_ledger
                ) as scan:
                    report = assert_strictly_blind_no_io(
                        self,
                        lambda s=suffix_bytes: self.compare(
                            (raw_a + s, pin(base_a), pin(base_a)),
                            export(base_b),
                            baseline=pin(base_a[:1]),
                        ),
                    )
                self.assertEqual(scan.call_count, 2)
                s0 = report["sources"][0]
                self.assertEqual(s0["head"], 4)
                self.assertTrue(s0["baseline"])
                self.assertEqual(s0["pin_relation"], "exact")
                self.assertIn("suffix", s0)
                self.assertEqual(s0["suffix"], {"status": "malformed", "bytes": len(suffix_bytes)})
                for issue in (
                    "calibration_ledger_malformed",
                    "calibration_ledger_recovery_required",
                    "calibration_ledger_content_conflict",
                    "noncanonical",
                ):
                    self.assertIn(issue, s0["issues"])
                self.assertEqual(report["pairs"][0]["common"], 1)
                self.assertEqual(report["pairs"][0]["relation"], "fork")
                self.assertIn(1, report["attempt_conflicts"])
                self.assertIn(1, report["content_conflicts"])
                self.assert_witness_invariants(report)

    def test_bridged_type_integer_and_nesting_residue_preserves_full_chain_single_pass(self):
        prefix = capture(attempt="private-a1", tag="t1")
        bad_line = dict(standalone_res(prefix, "private-bad")[-1])
        bad_nested = (
            ledger.canonical_json_bytes(bad_line).replace(
                b'"private-epoch"', b"[" * 1200 + b"1" + b"]" * 1200, 1
            )
            + b"\n"
        )
        bad_line["event"] = []
        multi_residue = (
            ledger.canonical_json_bytes(bad_line)
            + b"\n"
            + b'{"x":' + b"9" * 5000 + b"}\n"
            + bad_nested
        )
        raw_bridged, rows_bridged = bridge_with_residue(prefix, multi_residue)
        post_res = standalone_res(rows_bridged, "private-after")[-1]
        raw_full, rows_full = append_governed_at_raw(raw_bridged, rows_bridged, post_res)
        post_fin = standalone_fin(rows_full, "private-after", tag="t-after")[-1]
        raw_full, rows_full = append_governed_at_raw(raw_full, rows_full, post_fin)
        with patch.object(
            ledger, "_scan_physical_ledger", wraps=ledger._scan_physical_ledger
        ) as scan:
            report = assert_strictly_blind_no_io(
                self,
                lambda: self.compare(
                    (raw_full, pin(rows_full), pin(rows_full)),
                    baseline=pin(prefix),
                ),
            )
        self.assertEqual(scan.call_count, 1)
        src = report["sources"][0]
        self.assertEqual(src["head"], 7)
        self.assertTrue(src["baseline"])
        self.assertEqual(src["pin_relation"], "exact")
        self.assertEqual(src["issues"], [])
        self.assertEqual(src["bridges"], [{"at": 3, "bytes": len(multi_residue)}])
        self.assertEqual(src["suffix"], {"status": "clean", "bytes": 0})
        self.assertEqual(len(src["attempts"]), 2)
        self.assertEqual(src["attempts"][1]["final"], 7)
        self.assertEqual(len(src["finals"]), 2)

    def test_clean_unresolved_intent_and_chain_conflict_suffix_statuses(self):
        clean_rows = capture()
        intent_rows = append_operation([], clean_rows[0])[:-1]
        # Valid receipt shape with wrong predecessor -> calibration_ledger_chain_conflict
        wrong_chain = capture(attempt="private-other", tag="other")[1:2]
        wrong_bytes = encode(wrong_chain)
        raw_clean, pin_clean, _ = export(clean_rows)
        report = assert_strictly_blind_no_io(
            self,
            lambda: self.compare(
                (None, pin_clean, pin_clean),
                export(clean_rows),
                export(intent_rows),
                (raw_clean + wrong_bytes, pin_clean, pin_clean),
            ),
        )
        missing, clean, intent_only, chain_bad = report["sources"]
        for key in ("suffix", "finals", "bridges", "claims", "session_ordinals", "attempt_origins"):
            self.assertIn(key, missing)
        self.assertIsNone(missing["suffix"])
        self.assertEqual(missing["finals"], [])
        self.assertEqual(missing["bridges"], [])
        self.assertEqual(missing["claims"], [])
        self.assertEqual(missing["session_ordinals"], [])
        self.assertEqual(missing["attempt_origins"], [])
        self.assertEqual(clean["suffix"], {"status": "clean", "bytes": 0})
        self.assertEqual(intent_only["suffix"], {"status": "unresolved", "bytes": 0})
        self.assertEqual(chain_bad["suffix"], {"status": "unresolved", "bytes": len(wrong_bytes)})
        self.assertIn("calibration_ledger_chain_conflict", chain_bad["issues"])

    # --- R5: Artifact digest vectors, live vs historical origin, session identity ordinal ---

    def test_differing_artifact_digest_vectors_flagged_per_attempt_without_leaking_inputs(self):
        r1 = standalone_res([], "private-a1")
        r1 = standalone_fin(
            r1, "private-a1", tag="same",
            extra_artifacts={"raw/powermetrics.plist": sha("private-plist-1")},
        )
        r2 = standalone_res([], "private-a1")
        r2 = standalone_fin(
            r2, "private-a1", tag="same",
            extra_artifacts={"raw/powermetrics.plist": sha("private-plist-2")},
        )
        # Abandoned content=None with empty {} vs nonempty partial non-content hash
        ab_empty = standalone_fin(standalone_res([], "private-ab"), "private-ab", tag=None, status="abandoned")
        ab_partial = standalone_fin(
            standalone_res([], "private-ab"),
            "private-ab",
            tag=None,
            extra_artifacts={"events.jsonl": sha("private-ev")},
            status="abandoned",
        )
        report = assert_strictly_blind_no_io(
            self,
            lambda: self.compare(export(r1), export(r2), export(ab_empty), export(ab_partial)),
        )
        s0, s1, s2, s3 = report["sources"]
        self.assertIn("finals", s0)
        self.assertEqual(s0["finals"][0]["content"], s1["finals"][0]["content"])
        self.assertNotEqual(s0["finals"][0]["vector"], s1["finals"][0]["vector"])
        self.assertIsNone(s2["finals"][0]["content"])
        self.assertIsNone(s2["finals"][0]["vector"])
        self.assertIsNone(s3["finals"][0]["content"])
        self.assertIsNotNone(s3["finals"][0]["vector"])
        self.assertEqual(report["attempt_conflicts"], [1, 2])
        self.assertEqual(report["content_conflicts"], [])
        self.assertEqual(report["copies"], [])
        self.assert_witness_invariants(report)

    def test_historical_vs_live_origin_distinguished_for_finalized_and_pending_attempts(self):
        live_fin = capture(attempt="private-a1", tag="same", historical=False)
        hist_fin = capture(attempt="private-a1", tag="same", historical=True)
        live_pend = standalone_res([], "private-p1", historical=False)
        hist_pend = standalone_res([], "private-p1", historical=True)
        report = assert_strictly_blind_no_io(
            self,
            lambda: self.compare(
                export(live_fin), export(hist_fin), export(live_pend), export(hist_pend)
            ),
        )
        s_lf, s_hf, s_lp, s_hp = report["sources"]
        self.assertIn("attempt_origins", s_lf)
        self.assertIn("finals", s_lf)
        self.assertEqual(s_lf["attempt_origins"], ["live"])
        self.assertEqual(s_hf["attempt_origins"], ["historical"])
        self.assertEqual(s_lf["finals"][0]["origin"], "live")
        self.assertEqual(s_hf["finals"][0]["origin"], "historical")
        self.assertEqual(s_lp["attempt_origins"], ["live"])
        self.assertEqual(s_hp["attempt_origins"], ["historical"])
        self.assertEqual(report["attempt_conflicts"], [1, 2])
        self.assertEqual(report["content_conflicts"], [])
        self.assertEqual(report["copies"], [])
        self.assert_witness_invariants(report)

    def test_opaque_session_identity_ordinal_links_redeclared_sessions_across_forks(self):
        same_id = session_identity(sid="private-win-s", window="private-win-w")
        other_id = session_identity(sid="private-other-s", window="private-other-w")
        f0 = open_session([], identity=same_id, slot_names=("d01", "d02"), attempt_prefix="private-f0-")
        f0 = finalize_slot(f0, identity=same_id, slot="d01", attempt="private-f0-d01", tag="f0-1")
        f1 = open_session(
            [], identity=same_id, slot_names=("d01", "d02", "d03"), attempt_prefix="private-f1-"
        )
        f1 = finalize_slot(f1, identity=same_id, slot="d01", attempt="private-f1-d01", tag="f1-1")
        f2 = open_session([], identity=other_id, slot_names=("d01", "d02"), attempt_prefix="private-f2-")
        report = assert_strictly_blind_no_io(
            self, lambda: self.compare(export(f0), export(f1), export(f2))
        )
        s0, s1, s2 = report["sources"]
        self.assertIn("session_ordinals", s0)
        self.assertIn("finals", s0)
        self.assertEqual(s0["session_ordinals"], [1])
        self.assertEqual(s1["session_ordinals"], [1])
        self.assertEqual(s2["session_ordinals"], [2])
        self.assertEqual(s0["finals"][0]["session"], 1)
        self.assertEqual(s1["finals"][0]["session"], 1)

    def test_bound_lexeme_and_custody_locator_differences_do_not_trigger_conflicts(self):
        a = capture(bound="private-bound-alpha", locator="private-loc-alpha")
        b = capture(bound="private-bound-beta", locator="private-loc-beta")
        report = assert_strictly_blind_no_io(
            self, lambda: self.compare(export(a), export(b))
        )
        self.assertEqual(report["sources"][0]["attempts"], report["sources"][1]["attempts"])
        self.assertIn("finals", report["sources"][0])
        self.assertIn("attempt_origins", report["sources"][0])
        self.assertEqual(report["sources"][0]["finals"], report["sources"][1]["finals"])
        self.assertEqual(report["sources"][0]["attempt_origins"], report["sources"][1]["attempt_origins"])
        self.assertEqual(report["attempt_conflicts"], [])

    # --- R6: Baseline included in max_bytes before parsing ---

    def test_baseline_bytes_counted_in_max_bytes_before_parsing(self):
        item = export(capture())
        base_pin = pin([])
        exact_bytes = sum(map(len, item)) + len(base_pin)
        with patch.object(
            ledger, "_scan_physical_ledger", wraps=ledger._scan_physical_ledger
        ) as scan:
            with self.assertRaisesRegex(ValueError, "lineage_budget"):
                inventory_lineage(
                    [item],
                    baseline=base_pin,
                    max_bytes=exact_bytes - 1,
                    max_records=10,
                    max_pairs=10,
                )
            # Huge malformed baseline MUST fail budget BEFORE JSON decoding
            with self.assertRaisesRegex(ValueError, "lineage_budget"):
                inventory_lineage(
                    [item],
                    baseline=b"{" * 100_000,
                    max_bytes=exact_bytes + 1_000,
                    max_records=10,
                    max_pairs=10,
                )
            scan.assert_not_called()
            report = inventory_lineage(
                [item],
                baseline=base_pin,
                max_bytes=exact_bytes,
                max_records=10,
                max_pairs=10,
            )
            self.assertEqual(scan.call_count, 1)
            self.assertEqual(report["sources"][0]["head"], 2)

    # --- R7: Claim boundary ambiguities ---

    def test_claim_boundary_forks_claimed_abort_unclaimed_final_and_intent_for_claim(self):
        ident = session_identity()
        opened = open_session([], identity=ident, attempt_prefix="private-c-")
        claimed_a = claim_slot(
            opened, identity=ident, slot="d01", attempt="private-c-d01", claim_id="private-cid-1"
        )
        claimed_fin = finalize_slot(
            claimed_a, identity=ident, slot="d01", attempt="private-c-d01", tag="c-fin"
        )
        claimed_abort = abort_session(
            claimed_a, identity=ident, finalized_slots=[], unused_slots=["d01", "d02"]
        )
        claimed_alt_cid = claim_slot(
            opened, identity=ident, slot="d01", attempt="private-c-d01", claim_id="private-cid-2"
        )
        unclaimed_fin = finalize_slot(
            opened, identity=ident, slot="d01", attempt="private-c-d01", tag="c-fin"
        )
        intent_for_claim = append_operation(opened, claimed_a[-1])[:-1]

        report = assert_strictly_blind_no_io(
            self,
            lambda: self.compare(
                export(claimed_a),
                export(claimed_fin),
                export(claimed_abort),
                export(claimed_alt_cid),
                export(unclaimed_fin),
                export(intent_for_claim),
            ),
        )
        s_open, s_fin, s_abort, s_alt, s_unclaimed, s_intent = report["sources"]
        # Open claimed-unfinalized
        self.assertEqual((s_open["attempts"][0]["claim"], s_open["attempts"][0]["disposition"]), (2, "reserved"))
        self.assertIn("claims", s_open)
        self.assertIn("finals", s_unclaimed)
        self.assertIn("suffix", s_intent)
        self.assertEqual(len(s_open["claims"]), 1)
        self.assertEqual(s_open["claims"][0]["status"], "accepted")
        # Claimed then aborted preserves claim coordinate while slot is unused
        self.assertEqual((s_abort["attempts"][0]["claim"], s_abort["attempts"][0]["disposition"]), (2, "unused"))
        self.assertIsNone(s_abort["attempts"][1]["claim"])
        # Alternate claim_id produces distinct opaque claim ordinal
        self.assertNotEqual(s_open["claims"][0]["claim"], s_alt["claims"][0]["claim"])
        # Finalized without prior claim
        self.assertIsNone(s_unclaimed["attempts"][0]["claim"])
        self.assertEqual(s_unclaimed["claims"], [])
        self.assertEqual(s_unclaimed["finals"][0]["status"], "accepted")
        # Uncommitted intent targeting claim is never an admitted claim
        self.assertIsNone(s_intent["attempts"][0]["claim"])
        self.assertEqual(s_intent["claims"], [])
        self.assertEqual(s_intent["state"]["intent"], 2)
        self.assertEqual(s_intent["suffix"], {"status": "unresolved", "bytes": 0})
        # Pair between claimed_fin and claimed_abort shares common=2 (claimed boundary)
        pair_12 = next(p for p in report["pairs"] if (p["left"], p["right"]) == (1, 2))
        self.assertEqual((pair_12["common"], pair_12["relation"]), (2, "fork"))
        self.assertEqual(pair_12["state"]["open"], [1])

    def test_disputed_duplicate_out_of_order_post_abort_and_orphan_claims_witnessed(self):
        ident = session_identity(sid="private-s1")
        orphan_id = session_identity(sid="private-orphan-s")
        # Duplicate claim + out-of-order d02 claim before d01 finalized + post-abort claim
        rows = open_session([], identity=ident, attempt_prefix="private-dc-")
        rows = claim_slot(rows, identity=ident, slot="d01", attempt="private-dc-d01", claim_id="private-c1")
        rows = claim_slot(rows, identity=ident, slot="d01", attempt="private-dc-d01", claim_id="private-c2")
        rows = claim_slot(rows, identity=ident, slot="d02", attempt="private-dc-d02", claim_id="private-c3")
        rows = abort_session(rows, identity=ident, finalized_slots=[], unused_slots=["d01", "d02"])
        rows = claim_slot(rows, identity=ident, slot="d02", attempt="private-dc-d02", claim_id="private-c4")
        # Orphan claim on its own ledger
        orphan_claim = claim_slot(
            [], identity=orphan_id, slot="d01", attempt="private-orphan-att", claim_id="private-c-orph"
        )
        report = assert_strictly_blind_no_io(
            self, lambda: self.compare(export(rows), export(orphan_claim))
        )
        s0, s1 = report["sources"]
        self.assertEqual(s0["attempts"][0]["claim"], 2)
        self.assertIsNone(s0["attempts"][1]["claim"])
        self.assertIn("claims", s0)
        self.assertIn("claims", s1)
        self.assertEqual(
            [(c["at"], c["slot"], c["status"]) for c in s0["claims"]],
            [(2, 1, "accepted"), (3, 1, "disputed"), (4, 2, "disputed"), (6, 2, "disputed")],
        )
        self.assertEqual(s1["attempts"], [])
        self.assertEqual(len(s1["claims"]), 1)
        self.assertEqual((s1["claims"][0]["at"], s1["claims"][0]["slot"], s1["claims"][0]["status"]), (1, None, "disputed"))
        self.assertEqual(report["attempt_conflicts"], [])

    # --- R8: Five divergent histories from 402 common receipts end-to-end ---

    def test_five_divergent_histories_from_402_common_receipts_full_accounting_and_blinding(self):
        base = build_common_402_prefix()
        # Branch 0 (402): exact baseline
        b0_exp = export(base)

        # Branch 1 (406): open derivation session with d01 finalized and d02 claimed only
        id_b1 = session_identity(sid="private-b1-sess", window="private-b1-win")
        b1 = open_session(base, identity=id_b1, attempt_prefix="private-b1-")
        b1 = claim_slot(b1, identity=id_b1, slot="d01", attempt="private-b1-d01", claim_id="private-b1-c1")
        b1 = finalize_slot(b1, identity=id_b1, slot="d01", attempt="private-b1-d01", tag="b1-d01")
        b1 = claim_slot(b1, identity=id_b1, slot="d02", attempt="private-b1-d02", claim_id="private-b1-c2")
        b1_exp = export(b1)

        # Branch 2 (407): bridged malformed residue (event:[] + 5000-digit int) + governed capture + stale committed pin
        bad_res_line = b'{"schema_version":"joulewise.calibration_window_bracket_session.v1","event":[]}\n' + b'{"n":' + b"9" * 5000 + b"}\n"
        raw_b2, rows_b2 = bridge_with_residue(base, bad_res_line)
        t_res = standalone_res(rows_b2, "private-b2-after")[-1]
        raw_b2, rows_b2 = append_governed_at_raw(raw_b2, rows_b2, t_res)
        t_fin = standalone_fin(rows_b2, "private-b2-after", tag="b2-after")[-1]
        raw_b2, rows_b2 = append_governed_at_raw(raw_b2, rows_b2, t_fin)
        b2_exp = (raw_b2, pin(base), pin(rows_b2))

        # Branch 3 (406): conflicting artifact vector + duplicate disputed final + rejected duplicate open
        b3 = standalone_res(base, "private-fork-att")
        b3 = standalone_fin(
            b3, "private-fork-att", tag="fork-same",
            extra_artifacts={"raw/powermetrics.plist": sha("private-v1")},
        )
        b3 = standalone_fin(b3, "private-fork-att", tag="fork-dup", status="ordinary-invalid")
        b3 = open_session(
            b3,
            identity=session_identity(
                sid="private-base-sess-0", window="private-base-win-0", plan="private-base-plan-0"
            ),
            kind="bracket",
            attempt_prefix="private-dup-open-",
        )
        b3_exp = export(b3)

        # Branch 4 (404 + malformed event:[] tail): historical-vs-live origin + different vector on private-fork-att
        b4 = standalone_res(base, "private-fork-att", historical=True)
        b4 = standalone_fin(
            b4, "private-fork-att", tag="fork-same",
            extra_artifacts={"raw/powermetrics.plist": sha("private-v2")},
            historical=True,
        )
        tail_bad = b'{"schema_version":"joulewise.calibration_window_bracket_session.v1","event":[]}\n'
        b4_exp = (encode(b4) + tail_bad, pin(b4), pin(b4))

        with patch.object(
            ledger, "_scan_physical_ledger", wraps=ledger._scan_physical_ledger
        ) as scan:
            report = assert_strictly_blind_no_io(
                self,
                lambda: self.compare(
                    b0_exp, b1_exp, b2_exp, b3_exp, b4_exp, baseline=pin(base)
                ),
            )

        self.assertEqual(scan.call_count, 5)
        self.assertEqual([s["head"] for s in report["sources"]], [402, 406, 407, 406, 404])
        self.assertTrue(all(s["baseline"] is True for s in report["sources"]))
        self.assertEqual(
            [s["pin_relation"] for s in report["sources"]],
            ["exact", "exact", "physical_ahead", "exact", "exact"],
        )
        # Branch 1: open session with d02 claimed-unfinalized
        self.assertEqual(report["sources"][1]["state"]["open"], [403])
        self.assertEqual(report["sources"][1]["attempts"][-1]["claim"], 406)
        self.assertEqual(report["sources"][1]["attempts"][-1]["disposition"], "reserved")
        # Branch 2: bridge recorded cleanly without interpreting residue
        self.assertEqual(report["sources"][2]["bridges"], [{"at": 403, "bytes": len(bad_res_line)}])
        self.assertEqual(report["sources"][2]["issues"], [])
        self.assertEqual(report["sources"][2]["suffix"], {"status": "clean", "bytes": 0})
        # Branch 3: rejected duplicate open never in state.open; duplicate final disputed
        self.assertEqual(report["sources"][3]["state"]["open"], [])
        self.assertEqual(report["sources"][3]["sessions"][-1]["state"], "rejected")
        self.assertEqual(report["sources"][3]["finals"][-1]["status"], "disputed")
        # Branch 4: verified prefix preserved despite event:[] suffix
        self.assertEqual(report["sources"][4]["suffix"], {"status": "malformed", "bytes": len(tail_bad)})
        self.assertIn("calibration_ledger_malformed", report["sources"][4]["issues"])
        self.assertEqual(report["sources"][4]["finals"][-1]["origin"], "historical")
        # All 10 pairs preserve common == 402
        self.assertEqual(len(report["pairs"]), 10)
        for pair in report["pairs"]:
            self.assertEqual(pair["common"], 402)
            self.assertEqual(pair["relation"], "left_prefix" if pair["left"] == 0 else "fork")
        # Shared attempt private-fork-att flagged in attempt_conflicts and witnessed
        fork_attempt = report["sources"][4]["finals"][-1]["attempt"]
        self.assertIn(fork_attempt, report["attempt_conflicts"])
        self.assert_witness_invariants(report)


if __name__ == "__main__":
    unittest.main()
