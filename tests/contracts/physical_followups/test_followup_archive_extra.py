"""Synthetic archive faults beyond the frozen cases. No reader or external inputs."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import unittest
from unittest.mock import patch

from joulewise import calibration_ledger as ledger
from joulewise.followup_archive import verify_references
from tests.contracts.physical_followups import test_followup_archive as arc
from tests.contracts.physical_followups import test_followup_lineage as fx


class ReferenceFaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = arc.Packet()

    def setUp(self):
        self.p = deepcopy(self.base)

    def check(self, **changes):
        return verify_references(**self.p.inputs(**changes))

    def refuse(self, code, **changes):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output), self.assertRaises(ValueError) as ctx:
            self.check(**changes)
        self.assertEqual(ctx.exception.args, ("archive_" + code,))
        self.assertIsNone(ctx.exception.__context__)
        self.assertIsNone(ctx.exception.__cause__)
        self.assertEqual(output.getvalue(), "")

    def test_exact_inputs_and_missing_metadata(self):
        data = self.p.inputs()
        for key in ("seed", "sources", "references", "expected_sha256", "routes", "proofs", "streams"):
            with self.subTest(key=key):
                self.refuse("input", **{key: list(data[key])})
        for key in arc.LIMITS:
            self.refuse("input", **{key: -1})
        for value in (None, bytearray(data["seed"][1]), b""):
            self.refuse("input", seed=(data["seed"][0], value, data["seed"][2]))

    def test_line_limit_charges_repeated_physical_bytes_and_unfinished_tail_first(self):
        p = self.p
        sources = (p.seed,) * 4 + ((p.seed[0] + b"tail", *p.seed[1:]),)
        with patch.object(ledger, "_scan_physical_ledger") as scan:
            self.refuse("budget", sources=sources, max_records=402 * 6)
            scan.assert_not_called()

    def test_repeated_or_changed_provenance_even_under_new_roster(self):
        p = self.p
        old = p.docs[1]["export"]["evidence"]
        p.docs[1]["export"]["evidence"] = p.docs[0]["export"]["evidence"]
        del p.proofs[old]
        self.refuse("reference")
        self.p = p = deepcopy(self.base)
        p.docs[4]["seed"]["evidence"] = p.proof("other-seed")
        self.refuse("reference")

    def test_late_branch_error_must_not_open_any_reader(self):
        p = self.p
        p.docs[-1]["attempts"][-1]["links"]["manifest.json"] = arc.H(b"absent")
        reads = []

        def reader():
            reads.append(True)
            raise RuntimeError("private-reader")
            yield

        self.refuse("reference", streams={key: reader() for key in p.streams})
        self.assertFalse(reads)

    def test_later_shared_ancestor_across_all_five_is_not_the_seed(self):
        p = self.p
        shared = arc.capture(p.rows[0][:402], "common", "common")[:-1]
        p.rows = [arc.capture(shared, "left", "copy"), arc.capture(shared, "right", "copy"),
                  arc.capture(shared, "invalid", "bad", status="ordinary-invalid"),
                  arc.bracket(shared, "open", "open"), arc.bracket(shared, "closed", "finalized")]
        for i, doc in enumerate(p.docs):
            p.replace_export(i)
            for item in doc["attempts"][201:]:
                for key in ("at", "claim", "final"):
                    if item[key] is not None:
                        item[key] += 1
            doc["attempts"].insert(201, dict(at=403, slot=None, claim=None, final=None, links={}))
        self.refuse("ledger")

    def test_only_byte_identical_seed_can_lag(self):
        p = self.p
        raw, pin, _ = p.sources[4]
        p.replace_export(4, (raw, pin + b"\n", pin + b"\n"))
        self.refuse("ledger")
        later = fx.pin(p.rows[4][:408])
        p.replace_export(4, (raw, later, later))
        self.refuse("ledger")

    def test_authenticated_quarantine_keeps_physical_offsets_and_receipt_coordinates(self):
        p = self.p
        triple = fx.quarantine(p.rows[0])
        bridge = triple[0].splitlines()[-1]
        p.rows[0].append(json.loads(bridge))
        p.replace_export(0, triple)
        result = self.check()
        self.assertEqual((result.sources[0].head, result.members), (405, 1035))
        p.replace_export(0, (triple[0].replace(bridge, b" " + bridge), *triple[1:]))
        self.refuse("ledger")

    def test_unfinished_intent_is_not_a_pending_reservation(self):
        p = self.p
        p.rows[3] = p.rows[3][:-1]
        p.replace_export(3)
        p.docs[3]["attempts"][-2].update(final=None, links={})
        p.streams[p.packed] = [e for e in p.streams[p.packed] if "/open-pre/" not in e[1]]
        self.refuse("ledger")

    def test_open_derivation_slot_and_no_inferred_claim(self):
        p = self.p
        with patch.object(fx, "hashes", side_effect=lambda tag: arc.table("open-" + tag)):
            opening, _, final = fx.night(kind="derivation", end="open")
        opening["slots"]["d01"]["custody_locator"] = final["custody_locator"] = "vault/open-pre"
        opening["slots"]["d02"]["custody_locator"] = "vault/open-post"
        opening["slots"]["d02"]["identity_epoch"] = {**fx.EPOCH, "os_build": "25G429"}
        p.rows[3] = fx.append_operation(fx.append_operation(p.rows[3][:402], opening), final)
        p.replace_export(3, (fx.encode(p.rows[3]), p.seed[1], p.seed[2]))
        item = p.docs[3]["attempts"][-2]
        item.update(claim=None, final=406)
        source = self.check().sources[3]
        self.assertEqual((source.open, source.target_seen, source.finals), ((404,), True, 202))
        item.update(claim=405)
        self.refuse("reference")

    def test_type_strict_epoch_and_t1_even_when_python_compares_equal(self):
        for field in ("identity_epoch", "t1_bindings"):
            self.p = p = deepcopy(self.base)
            reservation, final = p.rows[2][-2:]
            key = next(iter(reservation[field]))
            reservation[field] = {**reservation[field], key: 1}
            final[field] = {**final[field], key: True}
            self.assertEqual(reservation[field], final[field])
            reservation["receipt_digest"] = ledger._receipt_digest(reservation)
            final["predecessor_digest"] = reservation["receipt_digest"]
            final["receipt_digest"] = ledger._receipt_digest(final)
            p.replace_export(2)
            self.refuse("ledger")

    def test_partial_abandoned_evidence_stays_unresolved(self):
        p = self.p
        final = p.rows[2][-1]
        final.update(disposition="abandoned", content_id=None, artifact_sha256={})
        final["receipt_digest"] = ledger._receipt_digest(final)
        p.replace_export(2)
        self.refuse("reference")  # unowed links for an empty abandoned final

    def test_absolute_origin_exact_match_and_zero_byte_primary(self):
        p = self.p
        reservation, final = p.rows[0][-2:]
        reservation["custody_locator"] = final["custody_locator"] = "/vault/left"
        reservation["receipt_digest"] = ledger._receipt_digest(reservation)
        final["predecessor_digest"] = reservation["receipt_digest"]
        final["artifact_sha256"]["manifest.json"] = arc.H(b"")
        final["content_id"] = ledger.content_id_from_artifact_hashes(final["artifact_sha256"])
        final["receipt_digest"] = ledger._receipt_digest(final)
        p.replace_export(0)
        route = p.reroute(p.route("loose", "copy"), origin="/vault/left", evidence=p.proof("copy"))
        p.docs[0]["attempts"][-1]["links"] = dict.fromkeys(arc.NAMES, route)
        p.streams[p.loose] = [e for e in p.streams[p.loose] if not e[1].startswith("left/")]
        for name in arc.NAMES:
            body = () if name == "manifest.json" else (arc.payload("copy", name),)
            p.streams[route].append(("member", "copy/" + name, sum(map(len, body)), body))
        p.streams[route].append(("end", "loose", p.proof("copy"), None))
        self.assertEqual(self.check().distinct_contents, 207)
        p.reroute(route, origin="vault/left")
        self.refuse("reference")

    def test_size_budget_applies_to_actual_delivery_too(self):
        p = self.p
        total = sum(event[2] for seq in p.streams.values() for event in seq[:-1])
        seq = p.streams[p.packed]
        seq[-2] = (*seq[-2][:3], (*seq[-2][3], b"x"))
        self.refuse("budget", max_body_bytes=total)
        self.refuse("mismatch", max_body_bytes=total + 1)

    def test_private_reader_and_parser_exceptions_leave_no_chain_or_output(self):
        p = self.p

        def fault(items):
            yield from items
            raise ValueError("private-path private-hash private-lexeme")

        self.refuse("unavailable", streams={**p.streams, p.loose: fault(p.streams[p.loose])})
        seq = p.streams[p.packed]
        seq[0] = (*seq[0][:3], fault(seq[0][3]))
        self.refuse("unavailable")
        refs = (b'{"private-field":"\xff"}', *p.inputs()["references"][1:])
        self.refuse("input", references=refs, expected_sha256=tuple(map(arc.H, refs)))

    def test_broken_reader_cleanup_on_early_refusal_stays_quiet(self):
        p = self.p

        def broken():
            try:
                yield ("member", "../bad", 0, ())
            finally:
                raise RuntimeError("private-cleanup")

        self.refuse("reference", streams={**p.streams, p.packed: broken()})
        seq = p.streams[p.packed]
        seq[0] = (*seq[0][:3], broken())
        self.refuse("input")

    def test_conflicting_hash_for_shared_member_refuses_before_streams(self):
        p = self.p
        reservation, final = p.rows[1][-2:]
        reservation["custody_locator"] = final["custody_locator"] = "vault/left"
        reservation["receipt_digest"] = ledger._receipt_digest(reservation)
        final["predecessor_digest"] = reservation["receipt_digest"]
        final["artifact_sha256"]["events.jsonl"] = arc.H(b"different")
        final["receipt_digest"] = ledger._receipt_digest(final)
        p.replace_export(1)
        p.docs[1]["attempts"][-1]["links"] = dict.fromkeys(arc.NAMES, p.loose)
        p.streams[p.packed] = [e for e in p.streams[p.packed] if "/right/" not in e[1]]
        self.refuse("reference")

    def test_build_warning_consistent_with_legacy_reader_on_unfilled_slot(self):
        for version in ("25g429", " 25G429\t", "25G4290"):
            with self.subTest(version=version):
                self.p = p = deepcopy(self.base)
                rows = p.rows[3][:402]
                for target in p.rows[3][403::2]:
                    if target["event"] == ledger.BRACKET_SESSION_OPEN_EVENT:
                        target["slots"]["post"]["t1_bindings"]["os_build"] = version
                    rows = fx.append_operation(rows, target)
                p.rows[3] = rows
                p.replace_export(3, (fx.encode(p.rows[3]), p.seed[1], p.seed[2]))
                self.assertIs(self.check().sources[3].target_seen, version != "25G4290")
