"""Typed accounting on five synthetic, immutable histories. No access to real artifacts."""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import is_dataclass
import gc
import io
import json
import unittest
from unittest.mock import patch

from joulewise import calibration_ledger as ledger
from joulewise import followup_calibration as fcal
from joulewise import followup_archive as archive_mod
from joulewise.followup_archive import verify_references
from tests.contracts.physical_followups import test_followup_archive as arc
from tests.contracts.physical_followups import test_followup_lineage as fx


FORBIDDEN_POSITIVE_RE = r"\b(verified|complete|pass|passed|eligible)\b"
FORBIDDEN_BLIND_RE = r"private-|locator|lexeme|bound"


def _add_aborted_claimed(seed, label: str, reason: str = "private-abort-reason"):
    """Build a governed bracket session with slot 1 finalized, slot 2 claimed then aborted."""
    rows = arc.bracket(seed, label, "open")
    opening = rows[len(seed) + 1]
    ident = {k: opening[k] for k in ledger._SESSION_IDENTITY_KEYS}
    post_aid = opening["slots"]["post"]["attempt_id"]
    claim_row = ledger._new_bracket_session_record(
        sequence=len(rows) + 1,
        predecessor_digest=fx.head(rows),
        event=ledger.BRACKET_SESSION_SLOT_CLAIM_EVENT,
        session_identity=ident,
        fields=dict(slot="post", attempt_id=post_aid, claim_id="private-claim-post"),
    )
    rows = fx.append_operation(rows, claim_row)
    abort_row = ledger._new_bracket_session_record(
        sequence=len(rows) + 1,
        predecessor_digest=fx.head(rows),
        event=ledger.BRACKET_SESSION_ABORT_EVENT,
        session_identity=ident,
        fields=dict(finalized_slots=["pre"], unused_slots=["post"], reason=reason),
    )
    return fx.append_operation(rows, abort_row)


def _add_aborted_unclaimed(seed, label: str, reason: str = "window_exhausted"):
    """Build a governed bracket session with slot 1 finalized, slot 2 unclaimed then aborted."""
    rows = arc.bracket(seed, label, "open")
    opening = rows[len(seed) + 1]
    ident = {k: opening[k] for k in ledger._SESSION_IDENTITY_KEYS}
    abort_row = ledger._new_bracket_session_record(
        sequence=len(rows) + 1,
        predecessor_digest=fx.head(rows),
        event=ledger.BRACKET_SESSION_ABORT_EVENT,
        session_identity=ident,
        fields=dict(finalized_slots=["pre"], unused_slots=["post"], reason=reason),
    )
    return fx.append_operation(rows, abort_row)


class TestArchiveV2Controls(unittest.TestCase):
    """Discriminatory baseline controls (PASS on bb10aba5 and must stay green in v2)."""

    @classmethod
    def setUpClass(cls):
        cls.base = arc.Packet()

    def setUp(self):
        self.p = deepcopy(self.base)

    def test_bounds_never_reach_the_build_scan(self):
        scan = fcal.restricted_metadata
        calls = 0

        def checked(value):
            nonlocal calls
            calls += 1
            pending = [value]
            while pending:
                item = pending.pop()
                if isinstance(item, Mapping):
                    self.assertNotIn("exact_bound_lexeme_s", item)
                    self.assertNotIn("custody_locator", item)
                    pending.extend(item.values())
                elif isinstance(item, (tuple, list)):
                    pending.extend(item)
            return scan(value)

        with patch.object(fcal, "restricted_metadata", checked):
            verify_references(**self.p.inputs())
        self.assertGreater(calls, 0)

    def _refuse(self, expected_code: str, **changes):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out), self.assertRaises(ValueError) as ctx:
            verify_references(**self.p.inputs(**changes))
        self.assertEqual(ctx.exception.args, (expected_code,))
        self.assertIsNone(ctx.exception.__cause__)
        self.assertIsNone(ctx.exception.__context__)
        self.assertEqual(out.getvalue(), "")

    def test_control_distinct_attempts_same_content_differing_auxiliary_hashes_allowed(self):
        p = self.p
        alt = b"\xff\x00private-payload/copy-alt-aux/events.jsonl"
        final1 = p.rows[1][-1]
        final1["artifact_sha256"]["events.jsonl"] = arc.H(alt)
        final1["receipt_digest"] = ledger._receipt_digest(final1)
        p.replace_export(1)
        p.streams[p.packed] = [
            arc.event(e[1], alt) if e[0] == "member" and e[1] == "packed/root/right/events.jsonl" else e
            for e in p.streams[p.packed]
        ]
        res = verify_references(**p.inputs())
        authority = res.authority if hasattr(res, "authority") else res["authority"]
        self.assertEqual(authority, "unresolved")

    def test_control_six_fixed_refusal_codes_enforced_quietly(self):
        # 1. archive_input: four sources instead of five
        data = self.p.inputs()
        self._refuse(
            "archive_input",
            sources=data["sources"][:4],
            references=data["references"][:4],
            expected_sha256=data["expected_sha256"][:4],
        )
        # 2. archive_budget: metadata budget 1 byte short
        self._refuse("archive_budget", max_metadata=10)
        # 3. archive_ledger: classified final carrying only primary pair (2 of 5 hashes)
        p = self.p = deepcopy(self.base)
        p.rows[0][-1]["artifact_sha256"] = {k: arc.table("copy")[k] for k in arc.PRIMARY}
        p.rows[0][-1]["receipt_digest"] = ledger._receipt_digest(p.rows[0][-1])
        p.replace_export(0)
        self._refuse("archive_ledger")
        # 4. archive_reference: bytes delivered for an unfilled open slot (unowed)
        p = self.p = deepcopy(self.base)
        p.docs[3]["attempts"][-1]["links"] = dict.fromkeys(arc.NAMES, p.packed)
        self._refuse("archive_reference")
        # 5. archive_unavailable: missing owed file in open session's finalized slot
        p = self.p = deepcopy(self.base)
        p.streams[p.packed] = [e for e in p.streams[p.packed] if not (e[0] == "member" and "/open-pre/events.jsonl" in e[1])]
        self._refuse("archive_unavailable")
        # 6. archive_mismatch: wrong bytes for one owed file
        p = self.p = deepcopy(self.base)
        p.streams[p.packed] = [
            arc.event(e[1], b"wrong-bytes") if e[0] == "member" and e[1] == "packed/root/right/events.jsonl" else e
            for e in p.streams[p.packed]
        ]
        self._refuse("archive_mismatch")


class TestArchiveV2Contract(unittest.TestCase):
    """A successful byte account must leave all authority unresolved."""

    @classmethod
    def setUpClass(cls):
        cls.base = arc.Packet()

    def setUp(self):
        self.p = deepcopy(self.base)

    def _refuse_quiet(self, expected_code: str, **changes):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            with self.assertRaises(ValueError) as ctx:
                verify_references(**self.p.inputs(**changes))
            gc.collect()
        self.assertEqual(ctx.exception.args, (expected_code,))
        self.assertIsNone(ctx.exception.__cause__)
        self.assertIsNone(ctx.exception.__context__)
        self.assertEqual(out.getvalue(), "", f"Leaked output/stderr: {out.getvalue()!r}")

    # --- 1. Frozen typed account, roster, anti-bool, anti-positive-words, blinding ---

    def test_typed_immutable_account_anti_bool_roster_and_no_positive_words(self):
        inputs = self.p.inputs()
        account = verify_references(**inputs)
        # Must be a typed frozen dataclass, never a dict/Mapping/bool
        self.assertTrue(hasattr(archive_mod, "ArchiveByteAccount"), "ArchiveByteAccount type missing")
        self.assertIs(type(account), archive_mod.ArchiveByteAccount)
        self.assertTrue(is_dataclass(account))
        self.assertFalse(isinstance(account, (bool, Mapping)))
        self.assertEqual(account.authority, "unresolved")
        self.assertEqual(account.roster, inputs["expected_sha256"])
        self.assertEqual(
            (account.distinct_attempts, account.distinct_contents, account.members),
            (208, 206, 1035),
        )
        # Testing truthiness MUST refuse
        with self.assertRaises(TypeError):
            bool(account)
        # Frozen immutability across account, source, and register records
        with self.assertRaises(AttributeError):
            account.authority = "resolved"  # type: ignore[misc]
        with self.assertRaises(AttributeError):
            account.sources[0].target_seen = True  # type: ignore[misc]
        self.assertTrue(len(account.register) > 0)
        with self.assertRaises(AttributeError):
            account.register[0].flag = "other"  # type: ignore[misc]
        # Default Packet() register: pin_physical_ahead + uncommitted_suffix on branches 3 & 4,
        # session_open on (3, 404, 1), open_reserved on (3, 404, 2)
        reg = {(e.source, e.at, e.slot, e.flag) for e in account.register}
        self.assertEqual(
            reg,
            {
                (3, None, None, "pin_physical_ahead"),
                (3, 404, 1, "session_open"),
                (3, 404, 1, "uncommitted_suffix"),
                (3, 404, 2, "open_reserved"),
                (3, 404, 2, "uncommitted_suffix"),
                (4, None, None, "pin_physical_ahead"),
                (4, 404, 1, "uncommitted_suffix"),
                (4, 404, 2, "uncommitted_suffix"),
            },
        )
        # No forbidden positive/authority words or leaked identifiers anywhere
        self.assertNotRegex(repr(account).lower(), FORBIDDEN_POSITIVE_RE)
        blind_view = repr((account.authority, account.sources, account.register))
        self.assertNotRegex(blind_view, FORBIDDEN_BLIND_RE)
        self.assertNotRegex(blind_view, r"[a-f0-9]{32}")
        # Bound lexeme invariance: changing bound lexeme produces identical account
        self.p.rows[0] = arc.capture(self.p.rows[0][:402], "left", "copy", bound="private-other-bound")
        self.p.replace_export(0)
        other = verify_references(**self.p.inputs())
        self.assertEqual(other.sources, account.sources)
        self.assertEqual(other.register, account.register)

    # --- 2. Body close fault containment across all refusal paths & late cleanup ---

    def test_body_close_fault_containment_across_all_refusal_paths_and_late_cleanup(self):
        def suspended_faulty_body(tag: str, data: bytes):
            def gen():
                try:
                    yield len(data)
                    yield data[:2]
                    yield data[2:]
                finally:
                    raise OSError(f"private-close-leak-{tag}")

            it = gen()
            declared = next(it)
            return declared, it

        cases = [
            ("budget_declared", "archive_budget", dict(max_body_bytes=0)),
            ("bad_path", "archive_reference", {}),
            ("duplicate_member", "archive_reference", {}),
            ("bad_size_bool", "archive_input", {}),
            ("mid_budget", "archive_budget", {}),
            ("mid_mismatch", "archive_mismatch", {}),
            ("late_body_eof", "archive_unavailable", {}),
            ("late_stream_after_end", "archive_unavailable", {}),
            ("member_after_end", "archive_unavailable", {}),
            ("bad_close_property", "archive_budget", {"max_body_bytes": 0}),
            ("interrupted_close", "archive_reference", {}),
            ("reader_cancel", "archive_unavailable", {}),
            ("reader_init_fault", "archive_unavailable", {}),
        ]
        for mode, expected_code, extra in cases:
            with self.subTest(mode=mode):
                self.p = deepcopy(self.base)
                route = self.p.loose if mode in ("budget_declared", "mid_budget", "bad_close_property") else self.p.packed
                base_items = list(self.p.streams[route])
                _, r_path, _, r_chunks = base_items[0]
                r_bytes = b"".join(r_chunks)
                extra_kw = dict(extra)
                if mode == "mid_budget":
                    extra_kw["max_body_bytes"] = len(r_bytes) - 1

                def make_stream(m=mode, items=base_items, pth=r_path, raw=r_bytes):
                    if m == "budget_declared":
                        n, body = suspended_faulty_body(m, raw)
                        yield ("member", pth, n, body)
                        yield from items[1:]
                    elif m == "bad_path":
                        n, body = suspended_faulty_body(m, raw)
                        yield ("member", "../private-escape", n, body)
                        yield from items[1:]
                    elif m == "duplicate_member":
                        yield items[0]
                        n, body = suspended_faulty_body(m, raw)
                        yield ("member", pth, n, body)
                        yield from items[1:]
                    elif m == "bad_size_bool":
                        _, body = suspended_faulty_body(m, raw)
                        yield ("member", pth, True, body)
                        yield from items[1:]
                    elif m == "mid_budget":
                        # Declared size fits budget, actual body overflows and raises on close
                        def overflow_gen():
                            try:
                                yield len(raw) - 1
                                yield raw[:2]
                                yield raw[2:]
                            finally:
                                raise OSError("private-close-leak-mid-budget")

                        it = overflow_gen()
                        n = next(it)
                        yield ("member", pth, n, it)
                        yield from items[1:]
                    elif m == "mid_mismatch":
                        def mismatch_gen():
                            try:
                                yield len(raw)
                                yield raw[:2]
                                yield raw[2:] + b"X"
                            finally:
                                raise OSError("private-close-leak-mid-mismatch")

                        it = mismatch_gen()
                        n = next(it)
                        yield ("member", pth, n, it)
                        yield from items[1:]
                    elif m == "late_body_eof":
                        def late_body():
                            yield raw
                            raise OSError("private-late-body-fault")

                        yield ("member", pth, len(raw), late_body())
                        yield from items[1:]
                    elif m == "member_after_end":
                        yield from items
                        n, body = suspended_faulty_body(m, raw)
                        yield ("member", pth, n, body)
                    elif m == "bad_close_property":
                        class Fault:
                            @property
                            def close(self):
                                raise OSError("private-close-lookup")
                        yield ("member", pth, len(raw), Fault())
                    elif m == "interrupted_close":
                        class Fault:
                            def close(self):
                                raise BaseException("private-close-interrupt")
                        yield ("member", "../fault", len(raw), Fault())
                    elif m in ("reader_cancel", "reader_init_fault"):
                        class Reader:
                            def __iter__(self):
                                if m == "reader_init_fault":
                                    raise BaseException("private-reader-init")
                                return self

                            def __next__(self):
                                raise BaseException("private-reader-cancel")
                        yield ("member", pth, len(raw), Reader())
                    elif m == "late_stream_after_end":
                        yield from items
                        raise OSError("private-late-stream-fault")

                streams = {**self.p.streams, route: make_stream()}
                self._refuse_quiet(expected_code, streams=streams, **extra_kw)

    # --- 3. Discordant same-attempt across routes (aux hash, locator, origin) ---

    def test_discordant_same_attempt_aux_hash_locator_and_origin_refused_before_streams(self):
        for mode in ("aux_hash", "locator", "origin"):
            with self.subTest(mode=mode):
                self.p = p = deepcopy(self.base)
                if mode == "aux_hash":
                    alt_events = b"\xff\x00private-payload/copy-contradiction/events.jsonl"
                    rows1 = deepcopy(p.rows[0])
                    rows1[-1]["artifact_sha256"]["events.jsonl"] = arc.H(alt_events)
                    rows1[-1]["receipt_digest"] = ledger._receipt_digest(rows1[-1])
                    p.rows[1] = rows1
                    p.replace_export(1)
                    p.docs[1]["attempts"][-1]["links"] = dict.fromkeys(arc.NAMES, p.packed)
                    p.streams[p.packed] = [
                        arc.event(
                            "packed/root/left/" + e[1].removeprefix("packed/root/right/"),
                            alt_events if e[1].endswith("/events.jsonl") else arc.payload("copy", e[1].removeprefix("packed/root/right/")),
                        )
                        if e[0] == "member" and e[1].startswith("packed/root/right/")
                        else e
                        for e in p.streams[p.packed]
                    ]
                elif mode == "locator":
                    # Same attempt_id="private-left" on branch 1 at a DIFFERENT original locator "vault/right"
                    rows1 = arc.capture(p.rows[1][:402], "right", "copy")
                    rows1[-2]["attempt_id"] = rows1[-1]["attempt_id"] = "private-left"
                    rows1[-2]["receipt_digest"] = ledger._receipt_digest(rows1[-2])
                    rows1[-1]["predecessor_digest"] = rows1[-2]["receipt_digest"]
                    rows1[-1]["receipt_digest"] = ledger._receipt_digest(rows1[-1])
                    p.rows[1] = rows1
                    p.replace_export(1)
                elif mode == "origin":
                    # Same attempt_id="private-left" live on branch 0 vs historical on branch 1
                    p.rows[1] = arc.capture(p.rows[1][:402], "left", "copy", historical=True)
                    p.replace_export(1)
                    p.docs[1]["attempts"][-1]["links"] = dict.fromkeys(arc.NAMES, p.packed)
                    p.streams[p.packed] = [
                        (e[0], e[1].replace("packed/root/right/", "packed/root/left/"), *e[2:])
                        if e[0] == "member" and e[1].startswith("packed/root/right/")
                        else e
                        for e in p.streams[p.packed]
                    ]

                touched = []

                def sentinel(items):
                    for item in items:
                        touched.append(True)
                        yield item

                self._refuse_quiet(
                    "archive_ledger",
                    streams={k: sentinel(v) for k, v in p.streams.items()},
                )
                self.assertFalse(touched)

    # --- 4. Nested identity container refusal & control receipt 25G429 parity ---

    def test_nested_identity_container_refused_and_control_receipt_25g429_flagged(self):
        # 4a. Container-valued field inside identity_epoch or t1_bindings -> archive_ledger before streams
        for field_name, container_val in (
            ("identity_epoch", {"hardware_model": {"os_build": " 25g429 "}}),
            ("t1_bindings", {"powermetrics_sha256": ["25G429"]}),
        ):
            with self.subTest(container=field_name):
                self.p = p = deepcopy(self.base)
                kw = (
                    dict(epoch={**fx.EPOCH, **container_val})
                    if field_name == "identity_epoch"
                    else dict(binding={**fx.T1, **container_val})
                )
                p.rows[2] = arc.capture(p.rows[2][:402], "invalid", "bad", status="ordinary-invalid", **kw)
                p.replace_export(2)
                touched = []

                def sentinel(items):
                    for item in items:
                        touched.append(True)
                        yield item

                self._refuse_quiet(
                    "archive_ledger",
                    streams={k: sentinel(v) for k, v in p.streams.items()},
                )
                self.assertFalse(touched)

        # 4b. Admitted malformed append-intent naming 25G429 + contiguous abandon-tail -> target_seen=True
        self.p = p = deepcopy(self.base)
        base_rows = list(p.rows[0])
        bad_core = {
            "schema_version": ledger.RECEIPT_SCHEMA,
            "ledger_schema": ledger.LEDGER_SCHEMA,
            "event": "reservation",
            "attempt_id": "private-malformed-intent",
            "identity_epoch": {**fx.EPOCH, "os_build": "25G429"},
            "t1_bindings": dict(fx.T1),
        }
        intent = ledger._new_append_intent(
            receipts=base_rows,
            byte_offset=len(fx.encode(base_rows)),
            target_core=bad_core,
            operation_key=ledger._operation_key_for_core(bad_core),
        )
        rows_with_intent = [*base_rows, intent]
        abandon = ledger._new_abandonment_receipt(
            receipts=rows_with_intent,
            residue_start_offset=len(fx.encode(rows_with_intent)),
            residue=b"",
            receipt_offset=len(fx.encode(rows_with_intent)),
            reason_code="private-malformed",
            active_intent=intent,
            actor_type="operator",
            actor_identity="private-operator",
            attestation_reason="private-reason",
        )
        p.rows[0] = [*rows_with_intent, abandon]
        p.replace_export(0)
        # Positive control: legacy restricted_sessions returns True
        phys = ledger._scan_physical_ledger(p.sources[0][0])
        self.assertEqual(phys.reasons, set())
        obs, sess, _ = ledger._attempts_and_observations(phys.receipts)
        snap = ledger.CalibrationLedgerSnapshot(
            ledger_schema=ledger.LEDGER_SCHEMA,
            ledger_path=ledger.DEFAULT_LEDGER_PATH,
            head_sequence=len(phys.receipts),
            head_digest=phys.receipts[-1]["receipt_digest"],
            receipts=tuple(phys.receipts),
            observations=tuple(obs),
            refusal_reasons=(),
            bracket_sessions=tuple(sess),
        )
        self.assertTrue(fcal.restricted_sessions(snap))
        account = verify_references(**p.inputs())
        self.assertTrue(hasattr(account, "sources"), "expected typed ArchiveByteAccount")
        self.assertTrue(account.sources[0].target_seen)

    # --- 5. Occurrence classes, claimed-then-aborted, pending, open_claimed, abort reason classes ---

    def test_unresolved_register_for_open_pending_claimed_abort_and_abort_reason_classes(self):
        p = self.p
        seed = p.rows[0][:402]
        # Branch 0: add pending standalone reservation at 405
        p.rows[0] = arc.capture(p.rows[0], "pending", "pending")[:-1]
        p.replace_export(0)
        p.docs[0]["attempts"].append(dict(at=405, slot=None, claim=None, final=None, links={}))
        # Branch 2: open bracket session with slot 2 CLAIMED (open_claimed) pinned at seed 402
        rows_oc = arc.bracket(seed, "open-cl", "open")
        op_oc = rows_oc[len(seed) + 1]
        ident_oc = {k: op_oc[k] for k in ledger._SESSION_IDENTITY_KEYS}
        claim_oc = ledger._new_bracket_session_record(
            sequence=len(rows_oc) + 1,
            predecessor_digest=fx.head(rows_oc),
            event=ledger.BRACKET_SESSION_SLOT_CLAIM_EVENT,
            session_identity=ident_oc,
            fields=dict(slot="post", attempt_id=op_oc["slots"]["post"]["attempt_id"], claim_id="private-claim-oc"),
        )
        p.rows[2] = fx.append_operation(rows_oc, claim_oc)
        p.replace_export(2, (fx.encode(p.rows[2]), p.seed[1], p.seed[2]))
        p.docs[2]["attempts"] = p.docs[2]["attempts"][:201] + [
            dict(at=404, slot=1, claim=406, final=408, links=dict.fromkeys(arc.NAMES, p.packed)),
            dict(at=404, slot=2, claim=410, final=None, links={}),
        ]
        p.streams[p.packed] = [
            e for e in p.streams[p.packed] if not (e[0] == "member" and e[1].startswith("packed/root/invalid/"))
        ]
        end_p = p.streams[p.packed].pop()
        for name in arc.NAMES:
            p.streams[p.packed].append(arc.event("packed/root/open-cl-pre/" + name, arc.payload("open-cl-first", name)))
        p.streams[p.packed].append(end_p)
        # Branch 3: claimed-then-aborted slot 2 (reason="private-custom" -> "other"), pinned at seed 402
        p.rows[3] = _add_aborted_claimed(seed, "open", reason="private-custom-abort")
        p.replace_export(3, (fx.encode(p.rows[3]), p.seed[1], p.seed[2]))
        p.docs[3]["attempts"][-1]["claim"] = 410
        # Branch 4: unclaimed-then-aborted slot 2 (reason="window_exhausted" -> "window_exhausted"), exact pin
        p.rows[4] = _add_aborted_unclaimed(seed, "closed", reason="window_exhausted")
        p.replace_export(4)
        p.docs[4]["attempts"][-1].update(claim=None, final=None, links={})
        p.streams[p.loose] = [e for e in p.streams[p.loose] if not (e[0] == "member" and e[1].startswith("closed-post/"))]

        account = verify_references(**p.inputs())
        self.assertTrue(hasattr(account, "register"), "expected typed ArchiveByteAccount with register")
        reg = {(e.source, e.at, e.slot, e.flag) for e in account.register}
        # Pending standalone -> register row
        self.assertIn((0, 405, None, "pending"), reg)
        self.assertEqual(account.sources[0].unresolved, 1)
        # Open claimed slot -> open_claimed + session_open on slot 1
        self.assertIn((2, 404, 1, "session_open"), reg)
        self.assertIn((2, 404, 2, "open_claimed"), reg)
        self.assertEqual(account.sources[2].unresolved, 1)
        # Claimed-then-aborted -> unresolved flag aborted_claimed (NOT plain resolved unused!)
        self.assertIn((3, 404, 2, "aborted_claimed"), reg)
        self.assertEqual((account.sources[3].unused, account.sources[3].unresolved), (0, 1))
        self.assertEqual([(a.at, a.reason) for a in account.sources[3].aborts], [(412, "other")])
        # Unclaimed-then-aborted -> plain resolved unused (NO unresolved register row!)
        self.assertFalse(any(e.source == 4 and e.flag in ("aborted_claimed", "open_reserved", "open_claimed") for e in account.register))
        self.assertEqual((account.sources[4].unused, account.sources[4].unresolved), (1, 0))
        self.assertEqual([(a.at, a.reason) for a in account.sources[4].aborts], [(410, "window_exhausted")])
        # No raw abort reason text leaked
        self.assertNotRegex(repr((account.sources, account.register)), r"private-custom-abort")

    # --- 6. Partial (0/2/5-hash) abandoned finals: every named hash owed, always unresolved ---

    def test_partial_and_full_abandoned_finals_owe_every_named_hash_and_stay_unresolved(self):
        # 6a. 0-hash abandoned with links={} -> accepted with abandoned register row + unresolved=1
        with self.subTest(case="abandoned_0_hash_accepted"):
            self.p = p = deepcopy(self.base)
            p.rows[2][-1].update(disposition="abandoned", content_id=None, artifact_sha256={})
            p.rows[2][-1]["receipt_digest"] = ledger._receipt_digest(p.rows[2][-1])
            p.replace_export(2)
            p.docs[2]["attempts"][-1]["links"] = {}
            p.streams[p.packed] = [e for e in p.streams[p.packed] if not (e[0] == "member" and e[1].startswith("packed/root/invalid/"))]
            try:
                acct0 = verify_references(**p.inputs())
            except ValueError as err:
                self.fail(f"0-hash abandoned with links={{}} must produce account, got {err!r}")
            self.assertTrue(hasattr(acct0, "register"), "expected typed ArchiveByteAccount")
            self.assertIn((2, 403, None, "abandoned"), {(e.source, e.at, e.slot, e.flag) for e in acct0.register})
            self.assertEqual(acct0.sources[2].unresolved, 1)

        # 6b. 0-hash abandoned with unowed links -> archive_reference
        with self.subTest(case="abandoned_0_hash_unowed_links_refused"):
            self.p = p = deepcopy(self.base)
            p.rows[2][-1].update(disposition="abandoned", content_id=None, artifact_sha256={})
            p.rows[2][-1]["receipt_digest"] = ledger._receipt_digest(p.rows[2][-1])
            p.replace_export(2)
            self._refuse_quiet("archive_reference")

        # 6c. 2-hash abandoned (primary pair only): owes exactly those 2 files; missing 1 -> archive_unavailable; both present -> unresolved
        with self.subTest(case="abandoned_2_hash_partial"):
            self.p = p = deepcopy(self.base)
            two_hashes = {k: arc.table("bad")[k] for k in arc.PRIMARY}
            p.rows[2][-1].update(
                disposition="abandoned",
                artifact_sha256=two_hashes,
                content_id=ledger.content_id_from_artifact_hashes(two_hashes),
            )
            p.rows[2][-1]["receipt_digest"] = ledger._receipt_digest(p.rows[2][-1])
            p.replace_export(2)
            p.docs[2]["attempts"][-1]["links"] = dict.fromkeys(arc.PRIMARY, p.packed)
            p.streams[p.packed] = [
                e for e in p.streams[p.packed]
                if not (e[0] == "member" and e[1].startswith("packed/root/invalid/") and e[1].removeprefix("packed/root/invalid/") not in arc.PRIMARY)
            ]
            try:
                acct2 = verify_references(**p.inputs())
            except ValueError as err:
                self.fail(f"2-hash abandoned with both owed files must produce account, got {err!r}")
            self.assertTrue(hasattr(acct2, "register"), "expected typed ArchiveByteAccount")
            self.assertIn((2, 403, None, "abandoned"), {(e.source, e.at, e.slot, e.flag) for e in acct2.register})
            self.assertEqual(acct2.sources[2].unresolved, 1)
            # Drop 1 of the 2 owed files -> archive_unavailable
            p.streams[p.packed] = [e for e in p.streams[p.packed] if not (e[0] == "member" and e[1].endswith("/invalid/manifest.json"))]
            self._refuse_quiet("archive_unavailable")

        # 6d. 5-hash abandoned: verifies all 5 and STILL stays unresolved in register
        with self.subTest(case="abandoned_5_hash_stays_unresolved"):
            self.p = p = deepcopy(self.base)
            p.rows[2] = arc.capture(p.rows[2][:402], "invalid", "bad", status="abandoned")
            p.replace_export(2)
            acct5 = verify_references(**p.inputs())
            self.assertTrue(hasattr(acct5, "register"), "expected typed ArchiveByteAccount")
            self.assertIn((2, 403, None, "abandoned"), {(e.source, e.at, e.slot, e.flag) for e in acct5.register})
            self.assertEqual(acct5.sources[2].unresolved, 1)

    # --- 7. Pin validity: mid-session pin, intent pin, non-seed ahead, uncommitted_suffix ---

    def test_pin_validity_mid_session_non_seed_ahead_and_uncommitted_suffix_register(self):
        # 7a. Committed pin landing on non-terminal open-session receipt 408 -> archive_ledger (case 13)
        with self.subTest(case="mid_session_pin_refused"):
            self.p = p = deepcopy(self.base)
            p.replace_export(3)  # pins at head 408 (pre finalization of open session!)
            self._refuse_quiet("archive_ledger")

        # 7b. Committed pin landing on an append-intent receipt -> archive_ledger (case 13)
        with self.subTest(case="intent_pin_refused"):
            self.p = p = deepcopy(self.base)
            intent_pin = fx.pin(p.rows[4][:403])  # seq 403 is append-intent
            p.replace_export(4, (fx.encode(p.rows[4]), intent_pin, intent_pin))
            self._refuse_quiet("archive_ledger")

        # 7c. Physical chain ahead of a non-seed pin (408 on branch 4) -> archive_ledger (case 12)
        with self.subTest(case="non_seed_ahead_refused"):
            self.p = p = deepcopy(self.base)
            mid_pin = fx.pin(p.rows[4][:408])
            p.replace_export(4, (fx.encode(p.rows[4]), mid_pin, mid_pin))
            self._refuse_quiet("archive_ledger")

        # 7d. Exact pin on terminal finalized session (branch 4 at 412) clears pin_physical_ahead & uncommitted_suffix
        with self.subTest(case="terminal_exact_vs_seed_physical_ahead"):
            self.p = p = deepcopy(self.base)
            p.replace_export(4)  # exact pin at terminal 412
            acct = verify_references(**p.inputs())
            self.assertTrue(hasattr(acct, "register"), "expected typed ArchiveByteAccount")
            self.assertEqual(acct.sources[4].pin_relation, "exact")
            self.assertFalse(any(e.source == 4 for e in acct.register))
            # Branch 3 still physical_ahead of 402 seed -> retains pin_physical_ahead + uncommitted_suffix
            reg3 = {(e.at, e.slot, e.flag) for e in acct.register if e.source == 3}
            self.assertIn((None, None, "pin_physical_ahead"), reg3)
            self.assertIn((404, 1, "uncommitted_suffix"), reg3)
            self.assertIn((404, 2, "uncommitted_suffix"), reg3)


if __name__ == "__main__":
    unittest.main()
