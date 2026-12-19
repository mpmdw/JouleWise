"""Offline receipt-lineage contract. Every byte is manufactured in memory."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import unittest
from unittest.mock import patch

from joulewise import calibration_ledger as ledger

try:
    from joulewise.followup_lineage import inventory_lineage
except ModuleNotFoundError as error:
    if error.name != "joulewise.followup_lineage":
        raise
    inventory_lineage = None


EPOCH = {key: "private-epoch" for key in ledger.IDENTITY_EPOCH_FIELDS}
T1 = {key: "private-binding" for key in ledger.T1_FIELDS}
LIMITS = dict(max_bytes=2_000_000, max_records=100, max_pairs=100)


def encode(rows):
    return b"".join(ledger.canonical_json_bytes(row) + b"\n" for row in rows)


def head(rows):
    return rows[-1]["receipt_digest"] if rows else ledger.GENESIS_DIGEST


def pin(rows):
    return ledger.canonical_json_bytes(dict(
        ledger_schema=ledger.LEDGER_SCHEMA, sequence=len(rows), head_digest=head(rows),
    ))


def export(rows):
    return encode(rows), pin(rows), pin(rows)


def hashes(tag):
    return {} if tag is None else {
        name: hashlib.sha256((name + tag).encode()).hexdigest()
        for name in ledger.CONTENT_ID_ARTIFACTS
    }


def capture(prefix=(), *, attempt="private-a", tag="a", status="valid", epoch=EPOCH,
            binding=T1, bound="private-nonnumeric", locator="private-locator", historical=False):
    rows = list(prefix)
    for final in (False, True):
        artifacts = hashes(tag) if final else {}
        event = "finalization" if final else "reservation"
        provenance = None
        if historical:
            event = (ledger.HISTORICAL_IMPORT_FINALIZATION_EVENT if final
                     else ledger.HISTORICAL_IMPORT_RESERVATION_EVENT)
            if not final:
                provenance = {"custody_manifest": "a" * 64, "disposition_table": "b" * 64}
        rows.append(ledger._new_receipt(
            sequence=len(rows) + 1, predecessor_digest=head(rows),
            event=event, attempt_id=attempt, historical_import_input_sha256=provenance,
            artifacts=artifacts, content_id=ledger.content_id_from_artifact_hashes(artifacts),
            identity_epoch=epoch, t1_bindings=binding, custody_locator=locator,
            disposition=status if final else "pending", capture_wall_time_s="101" if final else None,
            exact_bound_lexeme_s=bound if final else None,
        ))
    return rows


def night(prefix=(), *, kind="derivation", end="finalized", last="b"):
    """Two declared attempts. First is always finalized, second depends on end."""
    rows = list(prefix)
    identity = dict(session_id="private-session", window_id="private-window",
                    plan_id="private-plan", plan_sha256="a" * 64,
                    runs_root="private-root", evidence_root_id="private-evidence")
    names = ("d01", "d02") if kind == "derivation" else ("pre", "post")
    slots = {name: dict(attempt_id="private-" + name, custody_locator="private-path-" + name,
                        expected_time_role=name, identity_epoch=EPOCH, t1_bindings=T1)
             for name in names}

    def add(event, **fields):
        rows.append(ledger._new_bracket_session_record(
            sequence=len(rows) + 1, predecessor_digest=head(rows), event=event,
            session_identity=identity, fields=fields,
        ))

    extra = dict(session_kind=kind, declared_slots=list(names)) if kind == "derivation" else {}
    add(ledger.BRACKET_SESSION_OPEN_EVENT, slots=slots, **extra)
    for index, name in enumerate(names):
        if index == 1 and end != "finalized":
            if end == "aborted":
                add(ledger.BRACKET_SESSION_ABORT_EVENT, finalized_slots=[names[0]],
                    unused_slots=[names[1]], reason="private-reason")
            break
        attempt = slots[name]["attempt_id"]
        add(ledger.BRACKET_SESSION_SLOT_CLAIM_EVENT, slot=name,
            attempt_id=attempt, claim_id="private-claim-" + name)
        artifacts = hashes(last if index else "first")
        add(ledger.BRACKET_SESSION_FINALIZATION_EVENT, slot=name, attempt_id=attempt,
            artifact_sha256=artifacts, content_id=ledger.content_id_from_artifact_hashes(artifacts),
            disposition="valid", custody_locator=slots[name]["custody_locator"],
            identity_epoch=EPOCH, t1_bindings=T1, capture_wall_time_s="101",
            exact_bound_lexeme_s="private-nonnumeric")
    return rows


def append_operation(prefix, target):
    """Use the real writer's pure constructors for a durable intent and its target."""
    core = ledger._target_core(target)
    intent = ledger._new_append_intent(
        receipts=prefix, byte_offset=len(encode(prefix)), target_core=core,
        operation_key=ledger._operation_key_for_core(core),
    )
    return [*prefix, intent, ledger._intent_target_receipt(
        intent, sequence=len(prefix) + 2, predecessor_digest=intent["receipt_digest"],
    )]


def quarantine(prefix):
    """A valid control receipt after a torn tail, with a physical byte gap."""
    before = encode(prefix)
    residue = b"private-torn"
    bridge = ledger._new_abandonment_receipt(
        receipts=prefix, residue_start_offset=len(before), residue=residue,
        receipt_offset=len(before) + len(residue) + 1, reason_code="private-code",
        active_intent=None, actor_type="operator", actor_identity="private-operator",
        attestation_reason="private-reason",
    )
    current = pin([*prefix, bridge])
    return before + residue + b"\n" + encode([bridge]), current, current


class ExistingLedgerSemantics(unittest.TestCase):
    """Positive controls also run before the comparison helper exists."""

    def test_open_session_hides_a_final_from_observations(self):
        physical = ledger._scan_physical_ledger(encode(night(end="open")))
        self.assertFalse(physical.reasons)
        observations, sessions, issues = ledger._attempts_and_observations(physical.receipts)
        self.assertEqual(issues, {"calibration_ledger_bracket_session_open"})
        self.assertEqual(observations, [])
        self.assertEqual(list(sessions[0].finalized_slots), ["d01"])

    def test_distinct_valid_equal_height_histories_share_attempts_and_content(self):
        first = capture()
        second = capture(locator="private-other")
        self.assertNotEqual(head(first), head(second))
        for rows in (first, second):
            physical = ledger._scan_physical_ledger(encode(rows))
            self.assertFalse(physical.reasons)
            observations, _, issues = ledger._attempts_and_observations(physical.receipts)
            self.assertFalse(issues)
            self.assertEqual(observations[0].attempt_id, first[-1]["attempt_id"])
            self.assertEqual(observations[0].content_id, first[-1]["content_id"])

    def test_control_records_and_quarantine_are_physical_receipts(self):
        rows = append_operation([], capture()[0])
        rows = append_operation(rows, capture()[1])
        physical = ledger._scan_physical_ledger(encode(rows))
        self.assertEqual((len(physical.receipts), physical.reasons), (4, set()))
        torn = ledger._scan_physical_ledger(encode(rows[:-1]))
        self.assertIn("calibration_ledger_recovery_required", torn.reasons)
        self.assertIsNotNone(torn.active_intent)
        physical = ledger._scan_physical_ledger(quarantine(rows)[0])
        self.assertEqual((len(physical.receipts), physical.reasons), (5, set()))

    def test_both_session_forms_and_early_close_replay(self):
        for kind in ("bracket", "derivation"):
            for state in ("finalized", "aborted"):
                physical = ledger._scan_physical_ledger(encode(night(kind=kind, end=state)))
                self.assertFalse(physical.reasons)
                _, sessions, issues = ledger._attempts_and_observations(physical.receipts)
                self.assertFalse(issues)
                self.assertEqual((sessions[0].session_kind, sessions[0].state), (kind, state))

    def test_import_and_duplicate_content_classification_are_reduced_separately(self):
        history = capture(historical=True)
        for rows, expected in ((history, set()), (capture(history, attempt="private-b",
                status="systematic-invalid"), {"calibration_ledger_content_conflict"})):
            physical = ledger._scan_physical_ledger(encode(rows))
            self.assertFalse(physical.reasons)
            observed, _, issues = ledger._attempts_and_observations(physical.receipts)
            self.assertTrue(observed[0].is_historical_import)
            self.assertEqual(issues, expected)

    def test_snapshot_committed_field_is_only_the_working_pin_after_git_mismatch(self):
        first = capture()
        extended = capture(first, attempt="private-b", tag="b")
        with (patch.object(ledger, "read_authentication_input",
                           side_effect=[pin(extended), encode(extended)]),
              patch.object(ledger, "_committed_pin_bytes", return_value=pin(first))):
            snapshot = ledger.load_calibration_ledger_snapshot(
                require_committed_pin=True, verify_custody=False, mode="read_replay",
            )
        self.assertEqual(snapshot.refusal_reasons, ("calibration_ledger_head_uncommitted",))
        self.assertEqual(snapshot.committed_head_sequence, len(extended))
        self.assertEqual(snapshot.committed_head_digest, head(extended))


class LineageInventory(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(inventory_lineage, "the blind multi-source comparison is missing")

    def compare(self, *inputs, baseline=None, **limits):
        return inventory_lineage(inputs, baseline=pin([]) if baseline is None else baseline,
                                 **{**LIMITS, **limits})

    def test_shorter_forks_copies_and_prefixes_are_all_reported(self):
        root = capture()
        left = capture(root, attempt="private-left", tag="left")
        longer = capture(left, attempt="private-later", tag="later")
        right = capture(root, attempt="private-right", tag="right")
        exports = list(map(export, (root, left, longer, right, right)))
        report = self.compare(*exports, baseline=pin(root))
        self.assertEqual(report["authority"], "unresolved")
        self.assertEqual([item["head"] for item in report["sources"]], [2, 4, 6, 4, 4])
        self.assertTrue(all(item["baseline"] and not item["issues"] for item in report["sources"]))
        self.assertEqual([(row["left"], row["right"], row["common"], row["relation"])
                          for row in report["pairs"]], [
            (0, 1, 2, "left_prefix"), (0, 2, 2, "left_prefix"), (0, 3, 2, "left_prefix"),
            (0, 4, 2, "left_prefix"), (1, 2, 4, "left_prefix"), (1, 3, 2, "fork"),
            (1, 4, 2, "fork"), (2, 3, 2, "fork"), (2, 4, 2, "fork"), (3, 4, 4, "equal"),
        ])
        self.assertEqual(report["copies"], [])
        reverse = self.compare(export(longer), export(root))["pairs"][0]
        self.assertEqual(reverse["relation"], "right_prefix")

    def test_equal_height_and_identical_attempt_and_content_do_not_prove_descent(self):
        a, b = capture(), capture(locator="private-elsewhere")
        report = self.compare(export(a), export(b), baseline=pin(a))
        pair = report["pairs"][0]
        self.assertEqual((pair["common"], pair["relation"], pair["same_bytes"]), (0, "fork", False))
        self.assertEqual([s["baseline"] for s in report["sources"]], [True, False])
        self.assertEqual(report["sources"][0]["attempts"], report["sources"][1]["attempts"])

    def test_working_pin_cannot_conceal_stale_committed_pin_or_sibling_history(self):
        root = capture()
        full = capture(root, attempt="private-later", tag="later")
        sibling = capture(root, attempt="private-other", tag="other")
        report = self.compare(
            (encode(full), pin(root), pin(full)), (encode(full), pin(sibling), pin(full)),
            (encode(root), pin(full), pin(full)), (encode(full), pin(full), pin(full) + b" "),
            export(full), baseline=pin(full),
        )
        self.assertEqual([(s["committed"], s["pin_relation"], s["working_pin"])
                          for s in report["sources"]], [
            (2, "physical_ahead", "different"), (4, "divergent", "different"),
            (4, "physical_behind", "identical"), (4, "exact", "different"),
            (4, "exact", "identical"),
        ])
        self.assertTrue(report["pairs"][0]["same_bytes"])
        self.assertEqual(report["authority"], "unresolved")

    def test_missing_ledger_and_unusable_pins_are_never_bootstrapped(self):
        raw, good, _ = export(capture())
        repeated = good.replace(b'"sequence":2', b'"sequence":1,"sequence":2')
        self.assertNotEqual(repeated, good)
        report = self.compare(
            (None, good, good), (raw, None, good), (raw, repeated, good), (raw, good, None),
            (raw, good, b"broken"), (raw, pin([]), pin([])),
        )
        missing, absent, invalid, no_work, bad_work, genesis = report["sources"]
        self.assertIsNone(missing["head"])
        self.assertIsNone(missing["baseline"])
        self.assertIn("missing", missing["issues"])
        self.assertEqual(report["pairs"][0]["relation"], "unavailable")
        self.assertEqual(absent["pin_relation"], "missing")
        self.assertEqual(invalid["pin_relation"], "invalid")
        self.assertEqual((no_work["working_pin"], bad_work["working_pin"]), ("missing", "invalid"))
        self.assertEqual(genesis["pin_relation"], "physical_ahead")
        with self.assertRaises(ValueError):
            self.compare(export(capture()), baseline=pin([]).replace(b'"sequence":0', b'"sequence":false'))

    def test_same_sequence_different_content_and_shared_pending_reservation(self):
        a, b = capture(tag="one"), capture(tag="two")
        report = self.compare(export(a), export(b), export(a[:1]))
        pair = report["pairs"][0]
        self.assertEqual((pair["relation"], pair["common"]), ("fork", 1))
        self.assertEqual(pair["state"], {"open": [], "pending": [1], "intent": None})
        first, second, pending = (s["attempts"][0] for s in report["sources"])
        self.assertEqual((first["final"], second["final"]), (2, 2))
        self.assertEqual(first["attempt"], second["attempt"])
        self.assertNotEqual(first["content"], second["content"])
        self.assertEqual(report["attempt_conflicts"], [first["attempt"]])
        self.assertEqual(pending["disposition"], "pending")
        self.assertIn("calibration_ledger_pending", report["sources"][2]["issues"])

    def test_distinct_attempts_and_contradictory_content_classifications(self):
        base = capture()
        copies = capture(attempt="private-copy")
        for change in (dict(status="ordinary-invalid"), dict(epoch={**EPOCH, "os_build": "other"})):
            with self.subTest(change=change):
                other = capture(attempt="private-other", **change)
                report = self.compare(export(base), export(copies), export(other))
                a, b, c = (s["attempts"][0] for s in report["sources"])
                self.assertEqual(len({a["attempt"], b["attempt"], c["attempt"]}), 3)
                self.assertEqual(a["content"], c["content"])
                self.assertEqual(report["copies"], [a["content"]])
                self.assertEqual(report["content_conflicts"], [a["content"]])
                self.assertEqual(report["attempt_conflicts"], [])
        drift = capture(binding={**T1, "powermetrics_sha256": "b" * 64})
        report = self.compare(export(base), export(drift))
        a, b = (s["attempts"][0] for s in report["sources"])
        self.assertEqual(a["epoch"], b["epoch"])
        self.assertNotEqual(a["t1"], b["t1"])
        self.assertEqual(report["attempt_conflicts"], [a["attempt"]])

    def test_finalized_aborted_and_open_branches_have_exact_terminals_and_slots(self):
        later = capture(night(), attempt="private-later", tag="later")
        report = self.compare(export(later), export(night(end="aborted")), export(night(end="open")))
        closed, aborted, active = report["sources"]
        for source, state, terminal in ((closed, "finalized", 5), (aborted, "aborted", 4),
                                        (active, "open", None)):
            self.assertEqual(source["sessions"], [
                dict(at=1, kind="derivation", declared=2, state=state, terminal=terminal),
            ])
        self.assertEqual(report["pairs"][0]["common"], 3)
        self.assertEqual(report["pairs"][0]["state"], {"open": [1], "pending": [], "intent": None})
        self.assertIn("calibration_ledger_bracket_session_open", active["issues"])
        self.assertEqual([(a["at"], a["slot"], a["claim"], a["final"], a["disposition"])
                          for a in active["attempts"]], [
            (1, 1, 2, 3, "valid"), (1, 2, None, None, "reserved"),
        ])
        self.assertEqual(aborted["attempts"][-1]["disposition"], "unused")
        self.assertEqual(closed["attempts"][1]["final"], 5)
        self.assertEqual(closed["attempts"][2]["final"], 7)
        self.assertEqual(report["attempt_conflicts"], [])
        bracket = self.compare(export(night(kind="bracket")))["sources"][0]
        self.assertEqual(bracket["sessions"][0]["kind"], "bracket")

    def test_control_intent_is_never_a_final_and_bridge_is_not_a_phantom_row(self):
        rows = append_operation([], capture()[0])
        rows = append_operation(rows, capture()[1])
        report = self.compare(export(rows[:-1]), export(rows), quarantine(rows))
        pending, clean, bridged = report["sources"]
        self.assertEqual((pending["head"], clean["head"], bridged["head"]), (3, 4, 5))
        self.assertIn("calibration_ledger_recovery_required", pending["issues"])
        self.assertEqual(report["pairs"][0]["state"], {"open": [], "pending": [2], "intent": 3})
        self.assertIsNone(pending["attempts"][0]["final"])
        self.assertEqual(clean["attempts"][0]["final"], 4)
        self.assertEqual(bridged["attempts"], clean["attempts"])
        self.assertEqual(bridged["issues"], [])

    def test_abandoned_terminal_retains_content_or_explicit_absence(self):
        left = capture(status="abandoned")
        right = capture(status="abandoned", tag=None)
        report = self.compare(export(left), export(right))
        a, b = (s["attempts"][0] for s in report["sources"])
        self.assertEqual((a["disposition"], b["disposition"]), ("unresolved", "unresolved"))
        self.assertIsNotNone(a["content"])
        self.assertIsNone(b["content"])
        self.assertEqual(report["attempt_conflicts"], [a["attempt"]])

    def test_semantic_conflict_after_import_is_retained_despite_a_matching_pin(self):
        history = capture(historical=True)
        other = capture(history, attempt="private-b", status="systematic-invalid")
        report = self.compare(export(history), export(other))
        first, second = report["sources"]
        self.assertEqual(first["attempts"][0]["disposition"], "valid")
        self.assertEqual(second["attempts"][1]["disposition"], "systematic-invalid")
        self.assertIn("calibration_ledger_content_conflict", second["issues"])
        self.assertEqual(second["pin_relation"], "exact")
        self.assertEqual(report["content_conflicts"], [first["attempts"][0]["content"]])

    def test_residue_and_noncanonical_admitted_bytes_cannot_pass_as_clean_copies(self):
        raw, good, _ = export(capture())
        duplicate = raw.replace(b'"sequence":2', b'"sequence":1,"sequence":2')
        self.assertNotEqual(raw, duplicate)
        report = self.compare((raw, good, good), (raw + b"torn", good, good), (duplicate, good, good))
        clean, tail, altered = report["sources"]
        self.assertEqual(clean["issues"], [])
        self.assertIn("calibration_ledger_recovery_required", tail["issues"])
        self.assertIn("noncanonical", altered["issues"])
        self.assertFalse(any(pair["same_bytes"] for pair in report["pairs"]))

    def test_budget_and_duplicate_export_accounting_precede_replay(self):
        item = export(night())
        inputs = (item,) * 6
        limits = dict(max_bytes=6 * sum(map(len, item)) + len(pin([])), max_records=5, max_pairs=15)
        with patch.object(ledger, "_scan_physical_ledger", wraps=ledger._scan_physical_ledger) as scan:
            for field in limits:
                with self.subTest(limit=field), self.assertRaisesRegex(ValueError, "lineage_budget"):
                    self.compare(*inputs, **{**limits, field: limits[field] - 1})
            scan.assert_not_called()
            report = self.compare(*inputs, **limits)
            self.assertEqual((len(report["sources"]), len(report["pairs"])), (6, 15))
            self.assertEqual(scan.call_count, 1)

    def test_only_blind_coordinates_and_local_ordinals_leave_the_function(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        before = export(capture(bound="private-one"))
        after = export(capture(bound="private-two"))

        def forbidden(*args, **kwargs):
            raise AssertionError("lineage comparison attempted external I/O")

        with (redirect_stdout(stdout), redirect_stderr(stderr),
              patch("builtins.open", forbidden), patch("pathlib.Path.open", forbidden),
              patch.object(ledger, "read_authentication_input", forbidden),
              patch.object(ledger, "artifact_hashes", forbidden),
              patch.object(ledger.subprocess, "run", forbidden)):
            self.assertEqual(self.compare(before), self.compare(after))
            report = self.compare(before, export(night(end="aborted")))
        self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
        self.assertEqual(set(report), {
            "authority", "sources", "pairs", "attempt_conflicts", "content_conflicts", "copies",
        })
        for source in report["sources"]:
            for row in source["attempts"]:
                self.assertEqual(set(row), {
                    "at", "slot", "claim", "final", "attempt", "content", "epoch", "t1", "disposition",
                })
                for key in ("attempt", "content", "epoch", "t1"):
                    if key == "content" and row[key] is None:
                        continue
                    self.assertIs(type(row[key]), int)
                    self.assertIn(row[key], range(1, 4))
        text = json.dumps(report, allow_nan=False)
        self.assertNotRegex(text, r"private-|[a-f0-9]{32}|locator|artifact|sha256|digest|lexeme|bound")


if __name__ == "__main__":
    unittest.main()
