"""Blind archive replay at cross-source and build-metadata boundaries."""

from copy import deepcopy
import unittest

from joulewise import calibration_ledger as ledger, followup_calibration as fcal
from joulewise.followup_archive import verify_references
from tests.contracts.physical_followups import test_followup_archive as arc
from tests.contracts.physical_followups import test_followup_lineage as fx


class ReservationBindings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = arc.Packet()

    def refuse_before_read(self, packet):
        reads = []

        def observed(events):
            reads.append(True)
            yield from events

        streams = {route: observed(events) for route, events in packet.streams.items()}
        with self.assertRaises(ValueError) as caught:
            verify_references(**packet.inputs(streams=streams))
        self.assertEqual(caught.exception.args, ("archive_ledger",))
        self.assertFalse(reads)

    def check_build(self, packet, branch, expected):
        physical = ledger._scan_physical_ledger(packet.sources[branch][0])
        self.assertFalse(physical.reasons)
        obs, sessions, issues = ledger._attempts_and_observations(physical.receipts)
        self.assertFalse(set(issues) - {"calibration_ledger_bracket_session_open"})
        snapshot = ledger.CalibrationLedgerSnapshot(
            ledger_schema=ledger.LEDGER_SCHEMA,
            ledger_path=ledger.DEFAULT_LEDGER_PATH,
            head_sequence=len(physical.receipts),
            head_digest=physical.receipts[-1]["receipt_digest"],
            receipts=tuple(physical.receipts),
            observations=tuple(obs),
            refusal_reasons=tuple(sorted(issues)),
            bracket_sessions=tuple(sessions),
        )
        self.assertIs(fcal.restricted_sessions(snapshot), expected)
        result = verify_references(**packet.inputs())
        self.assertIs(result.sources[branch].target_seen, expected)

    def test_legal_slot_names_do_not_hide_builds_or_create_spurious_ones(self):
        for name in ("custody_locator", "exact_bound_lexeme_s"):
            for build in ("25G429", "25G4290"):
                with self.subTest(name=name, build=build):
                    self.assertTrue(ledger.is_declared_slot_name(name))
                    packet = deepcopy(self.base)
                    opening = fx.night(end="open")[0]
                    opening["declared_slots"] = ["d01", name]
                    slot = opening["slots"].pop("d02")
                    slot["expected_time_role"] = name
                    slot["t1_bindings"] = {**fx.T1, "os_build": build}
                    opening["slots"][name] = slot
                    rows = fx.append_operation(packet.rows[3][:402], opening)
                    packet.rows[3] = rows
                    packet.replace_export(3, (fx.encode(rows), *packet.seed[1:]))
                    packet.docs[3]["attempts"][-2].update(claim=None, final=None, links={})
                    packet.streams[packet.packed] = [
                        event for event in packet.streams[packet.packed]
                        if "/open-pre/" not in event[1]
                    ]
                    self.check_build(packet, 3, build == "25G429")

    def test_control_targets_remain_visible_after_abandonment(self):
        for field in ("custody_locator", "exact_bound_lexeme_s"):
            for nested in ({"os_build": "25G429"}, [{"os_build": " "}],
                           {"inner": {"os_build": None}}):
                with self.subTest(field=field, target=nested):
                    packet = deepcopy(self.base)
                    rows = packet.rows[0]
                    core = dict(schema_version=ledger.RECEIPT_SCHEMA,
                                ledger_schema=ledger.LEDGER_SCHEMA, event="reservation",
                                attempt_id="private-intent", identity_epoch=fx.EPOCH,
                                t1_bindings=fx.T1)
                    core[field] = nested
                    intent = ledger._new_append_intent(
                        receipts=rows, byte_offset=len(fx.encode(rows)), target_core=core,
                        operation_key=ledger._operation_key_for_core(core),
                    )
                    rows.append(intent)
                    offset = len(fx.encode(rows))
                    rows.append(ledger._new_abandonment_receipt(
                        receipts=rows, residue_start_offset=offset, residue=b"",
                        receipt_offset=offset, reason_code="private-reason",
                        active_intent=intent, actor_type="operator",
                        actor_identity="private-operator", attestation_reason="private-attest",
                    ))
                    packet.replace_export(0)
                    self.check_build(packet, 0, True)

    def test_cross_source_capture_time_must_agree_without_comparing_bounds(self):
        for changed in (False, True):
            with self.subTest(changed=changed):
                packet = deepcopy(self.base)
                other = arc.capture(packet.rows[1], "left", "copy")
                final = other[-1]
                final["exact_bound_lexeme_s"] = "uninterpreted"
                if changed:
                    final["capture_wall_time_s"] = "999"
                final["receipt_digest"] = ledger._receipt_digest(final)
                packet.rows[1] = other
                packet.replace_export(1)
                packet.docs[1]["attempts"].append(
                    dict(at=405, slot=None, claim=None, final=406,
                         links=dict.fromkeys(arc.NAMES, packet.loose))
                )
                if changed:
                    self.refuse_before_read(packet)
                else:
                    self.assertEqual(verify_references(**packet.inputs()).authority, "unresolved")

    def test_import_inputs_agree_even_at_unrelated_receipt_positions(self):
        for field in (None, "disposition_table", "custody_manifest"):
            with self.subTest(changed=field):
                packet = deepcopy(self.base)
                packet.rows[0] = arc.capture(packet.rows[0][:402], "left", "copy",
                                             historical=True)
                packet.replace_export(0)
                other = arc.capture(packet.rows[1], "left", "copy", historical=True)
                reservation, final = other[-2:]
                if field:
                    reservation["historical_import_input_sha256"][field] = arc.H(b"other")
                    reservation["receipt_digest"] = ledger._receipt_digest(reservation)
                    final["predecessor_digest"] = reservation["receipt_digest"]
                    final["receipt_digest"] = ledger._receipt_digest(final)
                packet.rows[1] = other
                packet.replace_export(1)
                packet.docs[1]["attempts"].append(
                    dict(at=405, slot=None, claim=None, final=406,
                         links=dict.fromkeys(arc.NAMES, packet.loose))
                )
                if field:
                    self.refuse_before_read(packet)
                else:
                    self.assertEqual(verify_references(**packet.inputs()).authority, "unresolved")

    def test_unfilled_slot_cannot_reuse_a_standalone_or_other_session_attempt(self):
        for label in ("left", "closed-post"):
            with self.subTest(label=label):
                packet = deepcopy(self.base)
                original = (packet.rows[0][402] if label == "left"
                            else packet.rows[4][403]["slots"]["post"])
                rows = packet.rows[3][:402]
                for row in packet.rows[3][403::2]:
                    if row["event"] == ledger.BRACKET_SESSION_OPEN_EVENT:
                        row["slots"]["post"].update(
                            {key: original[key] for key in
                             ("attempt_id", "custody_locator", "identity_epoch", "t1_bindings")}
                        )
                    rows = fx.append_operation(rows, row)
                packet.rows[3] = rows
                packet.replace_export(3, (fx.encode(rows), *packet.seed[1:]))
                self.refuse_before_read(packet)
