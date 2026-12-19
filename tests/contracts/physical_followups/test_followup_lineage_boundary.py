"""Blind inventory must leave the ordinary ledger reader's recursion budget intact."""

from collections import defaultdict
import json
import sys
import unittest
from unittest.mock import patch

from joulewise import authentication_io, calibration_ledger as ledger, followup_lineage
from joulewise.followup_lineage import inventory_lineage
from tests.contracts.physical_followups.test_followup_lineage import (
    LIMITS, capture, encode, pin, quarantine,
)
from tests.contracts.physical_followups.test_followup_lineage_complete import (
    abort_session, bridge_with_residue, claim_slot, finalize_slot, open_session, session_identity, standalone_res,
)


class LineageBoundaries(unittest.TestCase):
    def test_default_scan_keeps_decoder_and_validator_headroom(self):
        # An extra frame here changes which deeply nested receipts can be read.
        # Measure relative to this invocation so the runner and recursion limit
        # do not determine the outcome. Exercise a real row and a bridge.
        raw, _, _ = quarantine(capture())
        depths = defaultdict(set)

        def observe(function):
            def observed(*args, **kwargs):
                # Exclude this observation wrapper itself.
                depth = start - authentication_io._python_stack_headroom() - 1
                depths[function.__name__].add(depth)
                return function(*args, **kwargs)
            return observed

        with patch.multiple(
            ledger,
            _decode_line=observe(ledger._decode_line),
            _valid_receipt_shape=observe(ledger._valid_receipt_shape),
            _valid_control_receipt_shape=observe(ledger._valid_control_receipt_shape),
        ):
            start = authentication_io._python_stack_headroom()
            result = ledger._scan_physical_ledger(raw)

        self.assertEqual(len(result.receipts), 3)
        self.assertFalse(result.reasons)
        # The ordinary scan calls directly. Bridge search adds just its own frame.
        self.assertEqual(dict(depths), {
            "_decode_line": {1, 2},
            "_valid_receipt_shape": {1},
            "_valid_control_receipt_shape": {2},
        })

    def test_oversized_export_shape_has_fixed_public_refusal(self):
        # A range is constant-space even when len() would overflow Py_ssize_t.
        large = range(sys.maxsize + 1)
        for inputs in ([large], large):
            with self.subTest(outer=inputs is large):
                with self.assertRaises(ValueError) as refusal:
                    inventory_lineage(inputs, baseline=pin([]), **LIMITS)
                self.assertEqual(refusal.exception.args, ("lineage_input",))

    def test_quarantine_cannot_make_the_ordinary_reader_accept_a_decoder_fault(self):
        prefix = capture()
        raw, rows = bridge_with_residue(prefix, b"unreadable\n")
        start = len(encode(prefix))
        decode = ledger._decode_line

        def failing(data, offset, end):
            if offset == start:
                raise ValueError("synthetic parser failure")
            return decode(data, offset, end)

        with patch.object(ledger, "_decode_line", failing):
            result = inventory_lineage([(raw, pin(rows), pin(rows))], baseline=pin(prefix), **LIMITS)
            self.assertEqual(result["authority"], "unresolved")
            source, = result["sources"]
            self.assertEqual(source["bridges"], [{"at": 3, "bytes": len(b"unreadable\n")}])
            self.assertEqual(source["suffix"], {"status": "clean", "bytes": 0})
            with self.assertRaisesRegex(ValueError, "^synthetic parser failure$"):
                ledger._parse_ledger(raw)
            self.assertIsNone(followup_lineage._scan(raw, followup_lineage._Identities()))

    def test_refused_abort_is_an_open_conflict_in_both_readers(self):
        ident = session_identity()
        opened = open_session([], identity=ident)
        claimed = claim_slot(opened, identity=ident, slot="d01", attempt="fixture-d01")
        rows = abort_session(claimed, identity=ident, finalized_slots=["d01"], unused_slots=["d02"])
        raw = encode(rows)
        strict = followup_lineage._scan(raw, followup_lineage._Identities())
        result = inventory_lineage([(raw, pin(rows), pin(rows))], baseline=pin([]), **LIMITS)
        source, = result["sources"]
        self.assertEqual(source["head"], 3)
        self.assertIn("calibration_ledger_bracket_session_conflict", source["issues"])
        self.assertEqual(source["issues"], strict.issues)
        self.assertIsNone(source["sessions"][0]["terminal"])
        self.assertEqual(source["state"]["open"], [1])
        self.assertEqual(source["finals"], [])

    def test_unstable_sequence_lengths_are_input_refusals_before_pin_parsing(self):
        class DifferentLength(list):
            def __len__(self):
                return self.declared

        triple = (b"", None, None)
        for inner in (False, True):
            for delta in (-1, 1):
                with self.subTest(inner=inner, delta=delta):
                    values = DifferentLength(triple if inner else [triple] * 2)
                    if not inner:
                        values.declared = 2 + delta
                    else:
                        values.declared = 3
                        if delta < 0:
                            values.pop()
                        else:
                            values.append(None)
                    with patch.object(followup_lineage, "_pin", side_effect=AssertionError("parsed early")):
                        with self.assertRaisesRegex(ValueError, "^lineage_input$"):
                            inventory_lineage([values] if inner else values, baseline=pin([]), **LIMITS)

    def test_salvage_is_private_to_inventory_at_both_secondary_parse_sites(self):
        rows = capture()
        # Bridge search attempts to validate this control before checking
        # predecessor or sequence. Canonicalization must reject nonfinite JSON.
        control = dict(ledger_schema=ledger.LEDGER_SCHEMA, schema_version=ledger.CONTROL_SCHEMA,
                       predecessor_digest="0" * 64, receipt_digest="0" * 64, sequence=1, event="x",
                       invalid=float("nan"))
        candidate = b"junk\n" + json.dumps(control).encode() + b"\n"
        # A valid intent envelope with an invalid field in its embedded target.
        target = dict(standalone_res(rows, "private-target")[-1], disposition={})
        core = ledger._target_core(target)
        intent = ledger._new_append_intent(receipts=rows, byte_offset=len(encode(rows)),
                                            target_core=core, operation_key=ledger._operation_key_for_core(core))
        self.assertTrue(ledger._valid_control_receipt_shape(intent))
        for residue, error in ((candidate, ValueError), (encode([intent]), TypeError)):
            with self.subTest(error=error):
                raw, bridged = bridge_with_residue(rows, residue)
                report = inventory_lineage([(raw, pin(bridged), None)], baseline=pin(rows), **LIMITS)
                self.assertEqual(report["authority"], "unresolved")
                self.assertEqual(report["sources"][0]["head"], 3)
                self.assertEqual(report["sources"][0]["bridges"], [{"at": 3, "bytes": len(residue)}])
                with self.assertRaises(error):
                    ledger._parse_ledger(raw)
                self.assertIsNone(followup_lineage._scan(raw, followup_lineage._Identities()))


    def test_unfinished_record_and_declared_arity_count_before_parsing(self):
        class Declared(tuple):
            def __len__(self):
                return arity

        class Blob(bytes):
            pass

        def refuse(export, baseline, code="input", **changes):
            with patch.object(followup_lineage, "_pin", side_effect=AssertionError("parsed early")):
                with self.assertRaisesRegex(ValueError, "^lineage_" + code + "$"):
                    inventory_lineage([export], baseline=baseline, **dict(LIMITS, **changes))

        base = pin([])
        empty = (b"", None, None)
        for arity in (2, 4):
            refuse(Declared(empty), base)
        for key in LIMITS:
            refuse(empty, base, **{key: True})
        refuse((b"a\nb", None, None), base, "budget", max_records=1)
        refuse(empty, Blob(base))
        for idx in range(3):
            parts = list(empty)
            parts[idx] = Blob(b"")
            refuse(tuple(parts), base)

    def test_bridge_search_skips_nested_decoder_fault_without_losing_prefix(self):
        rows = capture()
        bad_line = b'{"a":' + b"[" * 200_000 + b"]" * 200_000 + b"}\n"
        residue = b"junk\n" + bad_line
        raw, _ = bridge_with_residue(rows, residue)
        source = self._one(raw)
        self.assertEqual((source["head"], source["suffix"]["status"]), (3, "clean"))
        self.assertEqual(source["bridges"], [{"at": 3, "bytes": len(residue)}])

    def _one(self, raw):
        report = inventory_lineage([(raw, None, None)], baseline=pin([]), **LIMITS)
        self.assertEqual(report["authority"], "unresolved")
        return report["sources"][0]

    @staticmethod
    def _intent(rows, name, **changes):
        target = standalone_res(rows, name)[-1]
        core = dict(ledger._target_core(target), **changes)
        return ledger._new_append_intent(
            receipts=rows, byte_offset=len(encode(rows)), target_core=core,
            operation_key=ledger._operation_key_for_core(core),
        )

    def test_malformed_target_never_erases_or_replaces_an_in_flight_intent(self):
        rows = capture()
        invalid = self._intent(rows, "private-bad", disposition={})
        lone = self._one(encode([*rows, invalid]))
        self.assertEqual((lone["head"], lone["suffix"]["status"]), (2, "malformed"))
        self.assertIn("calibration_ledger_malformed", lone["issues"])

        active = self._intent(rows, "private-active")
        held = [*rows, active]
        invalid = self._intent(held, "private-next", disposition={})
        for named, head, status in ((None, 3, "malformed"), (active, 4, "unresolved")):
            raw, _ = bridge_with_residue(held, encode([invalid]), active_intent=named)
            source = self._one(raw)
            self.assertEqual((source["head"], source["suffix"]["status"]), (head, status))
            self.assertEqual(source["state"]["intent"], 3)
            self.assertEqual(len(source["bridges"]), int(named is not None))

        # A residue bridge preserves the original intent, even if it names it.
        raw, _ = bridge_with_residue(held, b"torn", active_intent=active)
        source = self._one(raw)
        self.assertEqual((source["head"], source["state"]["intent"]), (4, 3))

    def test_contiguous_abandonment_consumes_the_named_malformed_target_intent(self):
        rows = capture()
        invalid = self._intent(rows, "private-intent", disposition="private-invalid")
        held = [*rows, invalid]
        offset = len(encode(held))
        close = ledger._new_abandonment_receipt(
            receipts=held, residue_start_offset=offset, receipt_offset=offset,
            residue=b"", reason_code="private-code", active_intent=invalid,
            actor_type="operator", actor_identity="private-operator", attestation_reason="private-reason",
        )
        source = self._one(encode([*held, close]))
        self.assertEqual((source["head"], source["state"]["intent"]), (4, None))
        self.assertEqual(source["suffix"]["status"], "clean")

    def test_an_unused_slot_cannot_be_claimed_after_session_abort(self):
        identity = session_identity()
        rows = open_session([], identity=identity)
        rows = claim_slot(rows, identity=identity, slot="d01", attempt="private-s-d01", claim_id="c1")
        rows = finalize_slot(rows, identity=identity, slot="d01", attempt="private-s-d01", tag="t")
        rows = abort_session(rows, identity=identity, finalized_slots=["d01"], unused_slots=["d02"])
        rows = claim_slot(rows, identity=identity, slot="d02", attempt="private-s-d02", claim_id="c2")
        source = self._one(encode(rows))
        self.assertEqual([c["status"] for c in source["claims"]], ["accepted", "disputed"])
        self.assertIn("calibration_ledger_bracket_session_conflict", source["issues"])
