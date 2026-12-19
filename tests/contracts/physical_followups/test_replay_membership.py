"""Synthetic checks of count and dependence before reading member values.

No ledger I/O, writer, Git, mount, subprocess, or hardware fixtures.
All spies sit at the first primary read (_read_nofollow_bytes) or first bound read
(BlindedMember["b_fiducial_s"] and issuer.Decimal).
"""

from __future__ import annotations

from collections import UserDict, UserList, deque
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal, localcontext
import hashlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise import calibration_ledger as ledger
from joulewise.uncertainty_evidence import CLOCK_METHOD_V3
from scripts import issue_calibration_acceptance_generation as issuer


EPOCH_83 = dict(issuer.REVISION_FIVE_EPOCH)
EPOCH_429 = {**EPOCH_83, "os_build": "25G429"}
PM_SHA = "e" * 64
T1_83 = {**EPOCH_83, "mlx_version": "0.31.2", "powermetrics_sha256": PM_SHA}
T1_429 = {**EPOCH_429, "mlx_version": "0.31.2", "powermetrics_sha256": PM_SHA}
HARNESS_SHA = "5" * 64
RULE_REF = "CAP-COUNCIL-25G83-01 R9 as amended; Revision 6 §4"


class _CustomSequence(Sequence):
    """Minimal non-builtin Sequence (not list/tuple) for container traversal checks."""

    def __init__(self, items):
        self._items = tuple(items)

    def __getitem__(self, index):
        return self._items[index]

    def __len__(self):
        return len(self._items)


class BlindedMember(dict):
    """Member mapping recording every access to b_fiducial_s."""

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


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _obs(
    sid: str,
    slot: str,
    seq: int,
    *,
    epoch: dict = EPOCH_83,
    t1: dict = T1_83,
    aid: str | None = None,
    bound: str = "0.025",
    disposition: str = "valid",
) -> tuple[ledger.LedgerObservation, bytes]:
    aid = aid or f"{sid}-{slot}"
    ev = json.dumps(
        {"clock_anchor": {"method": CLOCK_METHOD_V3}, "clock_anchor_resolved": True, "attempt_id": aid},
        sort_keys=True,
    ).encode("utf-8")
    digests = {
        "manifest.json": _sha((aid + "-m").encode("utf-8")),
        "instrument_evidence.json": _sha(ev),
        "raw/powermetrics.plist": _sha((aid + "-p").encode("utf-8")),
    }
    row = ledger.LedgerObservation(
        sequence=seq,
        receipt_digest=_sha((aid + "-r").encode("utf-8")),
        attempt_id=aid,
        content_id=ledger.content_id_from_artifact_hashes(digests),
        artifact_sha256=digests,
        identity_epoch=dict(epoch),
        t1_bindings=dict(t1),
        capture_wall_time_s="1797700000",
        exact_bound_lexeme_s=bound,
        disposition=disposition,
        custody_locator=f"/SYNTH/{aid}",
        observation_kind="live-capture",
        bracket_session_id=sid,
        bracket_slot=slot,
    )
    return row, ev


def _session(sid: str, *, n: int = 12, epoch: dict = EPOCH_83, t1: dict = T1_83, offset: int = 0):
    slots = tuple(f"d{i:02d}" for i in range(1, n + 1))
    rows: dict[str, ledger.LedgerObservation] = {}
    evidence: dict[str, bytes] = {}
    for idx, slot in enumerate(slots, 1):
        row, ev = _obs(sid, slot, offset + 1 + idx, epoch=epoch, t1=t1)
        rows[slot] = row
        evidence[row.custody_locator] = ev
    sess = ledger.CalibrationBracketSession(
        session_id=sid,
        window_id="w-" + sid,
        plan_id="p-" + sid,
        plan_sha256="d" * 64,
        evidence_root_id="e1",
        runs_root="/SYNTH",
        capability_receipt_digest=_sha((sid + "-open").encode("utf-8")),
        capability_sequence=offset + 1,
        slot_attempt_ids={s: rows[s].attempt_id for s in slots},
        state="finalized",
        finalized_slots=rows,
        session_kind=ledger.SESSION_KIND_DERIVATION,
        declared_slots=slots,
    )
    return sess, evidence


def _r9_entry(sess, *, include_session_id: bool = True) -> dict:
    captures = [
        {
            "slot": idx,
            "capture_id": row.attempt_id,
            "content_id": row.content_id,
            "disposition": row.classification_disposition,
            "has_recording": True,
            "cap_trigger": None,
            "cells": 1,
            "ratio": 0.01,
            "median_frame_reported": True,
            "median_frame_ms": 125,
            "counted": True,
        }
        for idx, row in enumerate(sess.finalized_slots.values(), 1)
    ]
    r9 = {
        "slots": 12,
        "harness_sha256": HARNESS_SHA,
        "rule_ref": RULE_REF,
        "captures": captures,
        "counted": len(captures),
        "valid": len(captures),
    }
    if include_session_id:
        r9["session_id"] = sess.session_id
    return {"r9": r9}


def _declaration(epoch: dict = EPOCH_83) -> dict:
    return {
        "identity_epoch": dict(epoch),
        "pins": {
            "harness_sha256": HARNESS_SHA,
            "cap_cells": 100,
            "ledger_head_pin_at_first_window": {"sequence": 0, "digest": "0" * 64},
        },
        "sessions": {
            "session_id_pattern": "^[AB]$",
            "declared_slots_per_session": 12,
        },
    }


def _timing(prev: str | None = None) -> dict:
    return {
        "start": "2026-10-01T00:00:00Z" if prev is None else "2026-10-02T00:00:00Z",
        "end": "2026-10-01T01:00:00Z" if prev is None else "2026-10-02T01:00:00Z",
        "previous_window_session_id": prev,
        "start_to_start_interval": None if prev is None else 86400,
        "inter_window_gap": None if prev is None else 82800,
    }


def _dependence_inputs():
    spec = (
        ("A", "d01", "A-d01", 2, "0.021"),
        ("A", "d02", "A-d02", 3, "0.023"),
        ("A", "d03", "A-d03", 4, "0.025"),
        ("B", "d01", "B-d01", 6, "0.022"),
        ("B", "d02", "B-d02", 7, "0.024"),
        ("B", "d03", "B-d03", 8, "0.026"),
    )
    observations = [
        _obs(sid, slot, seq, aid=aid, bound=bound)[0]
        for sid, slot, aid, seq, bound in spec
    ]
    members = [{"member_id": aid, "b_fiducial_s": bound} for _, _, aid, _, bound in spec]
    records = {"A": {"timing": _timing(None)}, "B": {"timing": _timing("A")}}
    screen = Decimal("0.014531")
    within = {"prediction_99_within_window_two_draw_s": "0.008"}
    ceiling_terms = {"Q99": Decimal("0.010"), "predecessor": Decimal("0.009")}
    return members, observations, records, screen, within, ceiling_terms


class RevisionSixCountReplayContracts(unittest.TestCase):
    """Direct-call contracts for revision_six_count_replay."""

    def setUp(self):
        self.s_a, self.ev_a = _session("A", offset=0)
        self.s_b, self.ev_b = _session("B", offset=13)
        self.evidence = {**self.ev_a, **self.ev_b}
        self.decl = _declaration()

    def _run_replay(self, sessions, records, *, declaration=None, adverse_ids=None):
        reads: list[tuple[str, str]] = []

        def fake_read(root, rel):
            reads.append((str(root), rel))
            return self.evidence[str(root)]

        decl = self.decl if declaration is None else declaration
        adverse = set() if adverse_ids is None else adverse_ids
        with patch.object(issuer, "_read_nofollow_bytes", side_effect=fake_read):
            result = issuer.revision_six_count_replay(sessions, records, decl, adverse)
        return result, reads

    def test_admissible_controls_preserved(self):
        rec_ab = {"A": _r9_entry(self.s_a), "B": _r9_entry(self.s_b)}

        # 1. Single window -> NEXT_WINDOW (12 reads)
        r1, reads1 = self._run_replay([self.s_a], {"A": _r9_entry(self.s_a)})
        self.assertEqual((r1["decision"], r1["counted"], r1["members"], len(reads1)), ("NEXT_WINDOW", 12, 12, 12))

        # 2. Two windows -> CLOSE_AND_DERIVE (24 reads)
        r2, reads2 = self._run_replay([self.s_a, self.s_b], rec_ab)
        self.assertEqual((r2["decision"], r2["counted"], r2["members"], len(reads2)), ("CLOSE_AND_DERIVE", 24, 24, 24))

        # 3. Prospective empty replay (sessions=()) -> NEXT_WINDOW (0 reads)
        r0, reads0 = self._run_replay((), {})
        self.assertEqual((r0["decision"], r0["counted"], r0["members"], len(reads0)), ("NEXT_WINDOW", 0, 0, 0))

        # 4. Historical prefix replay: sessions[:1] with superset records (test_acc_25g83_rev6 compatibility)
        rp, readsp = self._run_replay([self.s_a], rec_ab)
        self.assertEqual((rp["decision"], rp["counted"], len(readsp)), ("NEXT_WINDOW", 12, 12))

        # 5. Compatibility with test_registration_calls.py: r9 omitting optional "session_id"
        rec_no_inner = {"A": _r9_entry(self.s_a, include_session_id=False)}
        rni, readsni = self._run_replay([self.s_a], rec_no_inner)
        self.assertEqual((rni["decision"], rni["counted"], len(readsni)), ("NEXT_WINDOW", 12, 12))

        # 6. Non-set adverse_ids (frozenset, tuple) and duck-typed SimpleNamespace session
        duck_a = SimpleNamespace(
            session_id=self.s_a.session_id,
            state=self.s_a.state,
            declared_slots=self.s_a.declared_slots,
            finalized_slots=self.s_a.finalized_slots,
            abort_reason=None,
        )
        rduck, _ = self._run_replay([duck_a], rec_ab, adverse_ids=frozenset())
        self.assertEqual(rduck["counted"], 12)

        # 7. Negative controls: restricted last slot & restricted declaration (0 reads)
        bad_b = replace(
            self.s_b,
            finalized_slots={
                **self.s_b.finalized_slots,
                "d12": replace(self.s_b.finalized_slots["d12"], t1_bindings=dict(T1_429)),
            },
        )
        reads_held: list[tuple[str, str]] = []
        with patch.object(issuer, "_read_nofollow_bytes", side_effect=lambda r, rel: reads_held.append((str(r), rel))):
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_count_replay([self.s_a, bad_b], rec_ab, self.decl, set())
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_count_replay([self.s_a], rec_ab, _declaration(EPOCH_429), set())
        self.assertEqual(reads_held, [])

    def test_duplicate_session_id_refuses_before_first_primary_read(self):
        """Duplicate session in direct replay must refuse with zero primary reads."""
        dup_copy = replace(self.s_b, session_id="A")
        for label, sessions, records in (
            ("same_object_twice", [self.s_a, self.s_a], {"A": _r9_entry(self.s_a)}),
            ("distinct_objects_same_id", [self.s_a, dup_copy], {"A": _r9_entry(self.s_a)}),
        ):
            with self.subTest(case=label):
                reads: list[tuple[str, str]] = []
                with patch.object(issuer, "_read_nofollow_bytes",
                                  side_effect=lambda r, rel: (reads.append((str(r), rel)), self.evidence[str(r)])[1]):
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_count_replay(sessions, records, self.decl, set())
                self.assertEqual(reads, [], "primary evidence read before duplicate-session refusal")

    def test_cross_session_duplicate_attempt_and_row_ownership_refuse_before_reads(self):
        """Cross-session duplicate attempt_id and mismatched row session/slot refuse with 0 reads."""
        # Cross-session duplicate attempt_id on window B d12 (matching r9)
        reused = replace(self.s_b.finalized_slots["d12"], attempt_id=self.s_a.finalized_slots["d12"].attempt_id)
        s_b_dup_aid = replace(self.s_b, finalized_slots={**self.s_b.finalized_slots, "d12": reused})
        # Row whose bracket_session_id belongs to A, transplanted into B
        wrong_sid_row = replace(self.s_b.finalized_slots["d12"], bracket_session_id="A")
        s_b_wrong_sid = replace(self.s_b, finalized_slots={**self.s_b.finalized_slots, "d12": wrong_sid_row})
        # Row whose bracket_slot disagrees with its finalized_slots key
        wrong_slot_row = replace(self.s_b.finalized_slots["d12"], bracket_slot="d01")
        s_b_wrong_slot = replace(self.s_b, finalized_slots={**self.s_b.finalized_slots, "d12": wrong_slot_row})

        cases = (
            ("same_attempt_twice", [self.s_a, s_b_dup_aid], {"A": _r9_entry(self.s_a), "B": _r9_entry(s_b_dup_aid)}),
            ("row_wrong_session_id", [self.s_a, s_b_wrong_sid], {"A": _r9_entry(self.s_a), "B": _r9_entry(s_b_wrong_sid)}),
            ("row_wrong_bracket_slot", [self.s_a, s_b_wrong_slot], {"A": _r9_entry(self.s_a), "B": _r9_entry(s_b_wrong_slot)}),
        )
        for label, sessions, records in cases:
            with self.subTest(case=label):
                reads: list[tuple[str, str]] = []
                with patch.object(issuer, "_read_nofollow_bytes",
                                  side_effect=lambda r, rel: (reads.append((str(r), rel)), self.evidence[str(r)])[1]):
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_count_replay(sessions, records, self.decl, set())
                self.assertEqual(reads, [], "primary evidence read before attempt/ownership refusal")

    def test_wrong_inner_r9_session_id_and_missing_second_record_refuse_before_reads(self):
        """Mismatched r9['session_id'] and missing/malformed records[sid] refuse before reading window 1."""
        rec_wrong_inner = {"A": _r9_entry(self.s_a), "B": _r9_entry(self.s_b)}
        rec_wrong_inner["B"]["r9"]["session_id"] = "A"

        rec_blank_inner = {"A": _r9_entry(self.s_a), "B": _r9_entry(self.s_b)}
        rec_blank_inner["B"]["r9"]["session_id"] = " "

        rec_missing_b = {"A": _r9_entry(self.s_a)}

        for label, records in (
            ("wrong_inner_session_id", rec_wrong_inner),
            ("blank_inner_session_id", rec_blank_inner),
            ("missing_second_window_record", rec_missing_b),
        ):
            with self.subTest(case=label):
                reads: list[tuple[str, str]] = []
                with patch.object(issuer, "_read_nofollow_bytes",
                                  side_effect=lambda r, rel: (reads.append((str(r), rel)), self.evidence[str(r)])[1]):
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_count_replay([self.s_a, self.s_b], records, self.decl, set())
                self.assertEqual(reads, [], "primary evidence read before record/session_id refusal")

    def test_malformed_adverse_ids_selector_refuses_before_reads(self):
        """Bare string, mapping, or blank adverse_ids must refuse with zero primary reads."""
        rec_a = {"A": _r9_entry(self.s_a)}
        rec_a_adverse = {"A": _r9_entry(self.s_a)}
        rec_a_adverse["A"]["r9"]["counted"] = 0
        rec_a_adverse["A"]["r9"]["valid"] = 0
        for cap in rec_a_adverse["A"]["r9"]["captures"]:
            cap["counted"] = False
        for label, bad_adverse, records in (
            ("bare_string_substring_match", "AB", rec_a_adverse),
            ("bare_string_nonmatch", "BC", rec_a),
            ("blank_element", {" "}, rec_a),
            ("mapping", {"B": True}, rec_a),
        ):
            with self.subTest(case=label):
                reads: list[tuple[str, str]] = []
                with patch.object(issuer, "_read_nofollow_bytes",
                                  side_effect=lambda r, rel: (reads.append((str(r), rel)), self.evidence[str(r)])[1]):
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_count_replay([self.s_a], records, self.decl, bad_adverse)
                self.assertEqual(reads, [], "primary evidence read before adverse_ids refusal")

    def test_non_builtin_sequence_hiding_25g429_refuses_before_reads(self):
        """RD-1 (HIGH): UserList / custom Sequence hiding 25G429 in records or declaration refuses with 0 reads."""
        rec_userlist = {"A": {**_r9_entry(self.s_a), "rows": UserList([EPOCH_429])}}
        decl_userlist = {**self.decl, "extra": UserList([EPOCH_429])}
        rec_custom_seq = {"A": {**_r9_entry(self.s_a), "rows": _CustomSequence([EPOCH_429])}}
        for label, records, decl in (
            ("records_userlist", rec_userlist, self.decl),
            ("declaration_userlist", {"A": _r9_entry(self.s_a)}, decl_userlist),
            ("records_custom_sequence", rec_custom_seq, self.decl),
        ):
            with self.subTest(case=label):
                reads: list[tuple[str, str]] = []
                with patch.object(issuer, "_read_nofollow_bytes",
                                  side_effect=lambda r, rel: (reads.append((str(r), rel)), self.evidence[str(r)])[1]):
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_count_replay([self.s_a], records, decl, set())
                self.assertEqual(reads, [], "25G429 in non-builtin sequence bypassed gate and read primary evidence")


class RevisionSixDependenceContracts(unittest.TestCase):
    """Direct-call contracts for revision_six_dependence."""

    def test_admissible_controls_preserved(self):
        members, observations, records, screen, within, ceiling_terms = _dependence_inputs()

        # 1. Standard 2-window x 3-slot 25G83 control (exact precision)
        res = issuer.revision_six_dependence(members, observations, records, screen, within, ceiling_terms)
        self.assertEqual([w["member_count"] for w in res["windows"]], [3, 3])
        self.assertEqual(res["rho1_pairs"], 4)
        with localcontext() as ctx:
            ctx.prec = issuer.DECIMAL_WORK_PRECISION
            expected_ratio = str((Decimal("0.024") - Decimal("0.023")) / screen)
        self.assertEqual(res["window_median_range_divided_by_S"], expected_ratio)

        # 2. Zero-member null session (timing=None), zero-member adverse session (timing={...}),
        #    unselected ordinary-invalid 25G83 row, SimpleNamespace rows, UserDict members, generators
        records_with_null_and_adverse = {
            "NULL0": {"timing": None},
            "ADV0": {"timing": _timing(None)},
            **records,
        }
        unselected_invalid = _obs("B", "d04", 9, aid="B-d04", disposition="ordinary-invalid")[0]
        duck_obs = [
            SimpleNamespace(
                attempt_id=r.attempt_id,
                identity_epoch=dict(r.identity_epoch),
                t1_bindings=dict(r.t1_bindings),
                bracket_session_id=r.bracket_session_id,
                bracket_slot=r.bracket_slot,
                disposition=r.disposition,
            )
            for r in (*observations, unselected_invalid)
        ]
        userdict_members = (UserDict(m) for m in members)
        res_ext = issuer.revision_six_dependence(
            userdict_members, (o for o in duck_obs), records_with_null_and_adverse,
            screen, within, ceiling_terms,
        )
        self.assertEqual([w["session_id"] for w in res_ext["windows"]], ["ADV0", "A", "B"])
        self.assertEqual([w["member_count"] for w in res_ext["windows"]], [0, 3, 3])
        self.assertEqual(res_ext["window_median_range_divided_by_S"], expected_ratio)

        # 3. Negative controls: restricted unused, restricted nested, duplicate member (0 reads)
        extra_429 = _obs("Z", "d01", 20, epoch=EPOCH_429, t1=T1_429)[0]
        for label, m_arg, o_arg, r_arg in (
            ("restricted_unused", members, [*observations, extra_429], records),
            ("restricted_nested", members, observations, {**records, "tags": {"rows": [EPOCH_429]}}),
            ("double_member", [*members, dict(members[0])], observations, records),
        ):
            with self.subTest(held=label):
                b_reads: list[str] = []
                wrapped = [BlindedMember(m, b_reads) for m in m_arg]
                with patch.object(issuer, "Decimal", wraps=Decimal) as dec_spy:
                    with self.assertRaises(issuer.PrepareRefusal):
                        issuer.revision_six_dependence(wrapped, o_arg, r_arg, screen, within, ceiling_terms)
                self.assertEqual((dec_spy.call_count, b_reads), (0, []))

    def _assert_refuses_blind(self, members, observations, records, screen, within, ceiling_terms):
        b_reads: list[str] = []
        wrapped = [BlindedMember(m, b_reads) for m in members]
        with patch.object(issuer, "Decimal", wraps=Decimal) as dec_spy:
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.revision_six_dependence(wrapped, observations, records, screen, within, ceiling_terms)
        self.assertEqual(dec_spy.call_count, 0, "Decimal converted B before gate refusal")
        self.assertEqual(b_reads, [], "b_fiducial_s read before gate refusal")

    def test_non_builtin_sequence_hiding_25g429_refuses_before_b_read(self):
        """RD-1 (HIGH): UserList, deque, and custom Sequence hiding 25G429 must refuse before B read."""
        members, observations, records, screen, within, ceiling_terms = _dependence_inputs()
        cases = (
            ("records_userlist", members, {**records, "B": {**records["B"], "rows": UserList([EPOCH_429])}}),
            ("records_deque", members, {**records, "B": {**records["B"], "rows": deque([EPOCH_429])}}),
            ("records_custom_seq", members, {**records, "B": {**records["B"], "rows": _CustomSequence([EPOCH_429])}}),
            ("member_userlist", [*members[:-1], {**members[-1], "tags": UserList([EPOCH_429])}], records),
        )
        for label, m_arg, r_arg in cases:
            with self.subTest(case=label):
                self._assert_refuses_blind(m_arg, observations, r_arg, screen, within, ceiling_terms)

    def test_unmapped_window_missing_timing_and_null_timing_refuse_before_b_read(self):
        """Every selected member's session must exist in records with non-null timing."""
        members, observations, records, screen, within, ceiling_terms = _dependence_inputs()
        cases = (
            ("last_window_unmapped", {"A": records["A"]}),
            ("missing_timing_key", {"A": records["A"], "B": {}}),
            ("null_timing_on_selected_window", {"A": records["A"], "B": {"timing": None}}),
        )
        for label, bad_records in cases:
            with self.subTest(case=label):
                self._assert_refuses_blind(members, observations, bad_records, screen, within, ceiling_terms)

    def test_duplicate_slot_within_window_refuses_before_b_read(self):
        """Duplicate (bracket_session_id, bracket_slot) must refuse before B read."""
        members, observations, records, screen, within, ceiling_terms = _dependence_inputs()
        dup_selected = [*observations[:-1], replace(observations[-1], bracket_slot="d02")]
        dup_unselected = [
            *observations,
            _obs("B", "d03", 99, aid="B-d03-dup", disposition="ordinary-invalid")[0],
        ]
        for label, bad_obs in (
            ("duplicate_slot_selected", dup_selected),
            ("duplicate_slot_with_unselected", dup_unselected),
        ):
            with self.subTest(case=label):
                self._assert_refuses_blind(members, bad_obs, records, screen, within, ceiling_terms)

    def test_conflicting_sampler_or_epoch_metadata_refuses_before_b_read(self):
        """Member/observation T1 or epoch conflicts beyond os_build must refuse before B read."""
        members, observations, records, screen, within, ceiling_terms = _dependence_inputs()
        cases = (
            (
                "member_t1_conflicting_sampler",
                [*members[:-1], {**members[-1], "t1_bindings": {**T1_83, "powermetrics_sha256": "9" * 64}}],
                observations,
            ),
            (
                "member_t1_conflicting_mlx",
                [*members[:-1], {**members[-1], "t1_bindings": {**T1_83, "mlx_version": "0.99.0"}}],
                observations,
            ),
            (
                "member_epoch_conflicting_hw",
                [*members[:-1], {**members[-1], "identity_epoch": {**EPOCH_83, "hardware_model": "Mac99,1"}}],
                observations,
            ),
            (
                "obs_internal_epoch_vs_t1_hw_conflict",
                members,
                [*observations[:-1], replace(observations[-1], t1_bindings={**T1_83, "hardware_model": "Mac99,1"})],
            ),
        )
        for label, m_arg, o_arg in cases:
            with self.subTest(case=label):
                self._assert_refuses_blind(m_arg, o_arg, records, screen, within, ceiling_terms)
