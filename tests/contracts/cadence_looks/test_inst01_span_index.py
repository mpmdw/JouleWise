"""lm-inst-01's span index (RL-230 section 1.3) and input record (RL-230 section 6.3 item 1).

The committed record is checked against public RUN_STATE and the draft manifest. The seven-row match is exercised on
synthetic receipts only: each synthetic span gets a synthetic offload manifest, and the synthetic record's printed
digests are made from those, because no real receipt or inventory is opened here (register row 1's test, RL-230)."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from joulewise.cadence_looks import custody_pins
from joulewise.cadence_looks import inst01_span_index as si

ROOT = Path(__file__).resolve().parents[3]
LOOKS = ROOT / "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks"
RECORD = LOOKS / "lm-inst-01.input-record.json"
MANIFEST = LOOKS / "lm-inst-01.manifest.json"
RUN_STATE = ROOT / "RUN_STATE.md"


def committed():
    return si.load_record(RECORD.read_bytes())


def manifest():
    return si.strict_json(MANIFEST.read_bytes())


def synthetic_receipt(row, **changes):
    issue, check = row["issue_item"]["issued_epoch_s"], row["check_item"]["issued_epoch_s"]
    receipt = {"schema": "synthetic.receipt", "mock": True, "rc": 0,
               "started": {"epoch_s": issue + 60.25, "monotonic_ns": 1}, "ended": {"epoch_s": check - 60.0},
               "kit": {"campaign_id": row["kit_id"], "sha256": row["kit_sha256"], "frozen_commit": row["frozen_pin"]},
               "roster": list(row["legs"]), "batch_windows": [row["batch_window_check_printed"]],
               "legs": [{"leg_id": leg, "attempts": []} for leg in row["legs"]]}
    receipt.update(changes)
    return receipt


def encode(receipt):
    return (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode("utf-8")


def sums_for(receipt_bytes, files, receipt_entry=si.RECEIPT_ENTRY, seed=""):
    lines = [f"{hashlib.sha256(receipt_bytes).hexdigest()}  ./{receipt_entry}\n"]
    for number in range(files - 1):
        digest = hashlib.sha256(f"synthetic {seed} {number}".encode()).hexdigest()
        lines.append(f"{digest}  ./legs/L{number:03d}/file{number}.json\n")
    return "".join(lines).encode("utf-8")


def abbreviate(digest):
    return f"{digest[:8]}…{digest[-4:]}"


class Synthetic:
    """A synthetic record equal to the committed one but for its printed offload-manifest digests, and one
    candidate per span whose manifest those digests abbreviate."""

    def __init__(self):
        self.doc = deepcopy(committed())
        self.candidates = []
        for row in self.doc["span_index"]:
            receipt = encode(synthetic_receipt(row))
            sums = sums_for(receipt, row["offload_manifest_files_printed"], seed=row["attempt_id"])
            row["offload_manifest_sha256_printed"] = abbreviate(hashlib.sha256(sums).hexdigest())
            self.candidates.append(si.Candidate(f"{row['attempt_id']}-20261119T051500Z", receipt, sums))
        assert si.record_problems(self.doc) == []

    def row(self, attempt):
        return next(row for row in self.doc["span_index"] if row["attempt_id"] == attempt)

    def position(self, attempt):
        return next(n for n, row in enumerate(self.doc["span_index"]) if row["attempt_id"] == attempt)

    def replace(self, attempt, *, receipt=None, receipt_bytes=None, sums=None, directory=None, reprint=True):
        """Swap one span's candidate; the printed digest follows the new manifest unless ``reprint`` is False."""
        index = self.position(attempt)
        row, old = self.doc["span_index"][index], self.candidates[index]
        data = receipt_bytes if receipt_bytes is not None else (encode(receipt) if receipt is not None
                                                                else old.receipt_bytes)
        manifest_bytes = sums if sums is not None else sums_for(data, row["offload_manifest_files_printed"],
                                                                seed=attempt)
        if reprint:
            row["offload_manifest_sha256_printed"] = abbreviate(hashlib.sha256(manifest_bytes).hexdigest())
        self.candidates[index] = si.Candidate(directory or old.directory, data, manifest_bytes)

    def project(self):
        return si.project(self.doc, manifest(), self.candidates)


def rows_of(refusals, span):
    return sorted({r["row"] for r in refusals if r["span"] == span}, key=str)


L005 = "cq-f2-inst-02-l005-l006-a1"
P1 = si.PIECE1


class TestCommittedRecord(unittest.TestCase):
    def test_draft_validates_and_has_eighteen_rows_over_thirty_six_positions(self):
        doc = committed()
        self.assertEqual(doc["status"], "draft")
        self.assertEqual(len(doc["span_index"]), 18)
        self.assertEqual(len(si.index_by_leg(doc)), 36)
        self.assertEqual(doc["span_index"][0]["attempt_id"], P1)
        self.assertEqual(doc["arg_named_spans"], ["cq-f2-inst-03-l005-l006-a1", "cq-f2-inst-03-l007-l008-a1"])
        self.assertEqual({row["frozen_pin"] for row in doc["span_index"]}, {"2d347f721552fe03bdd19f113e7bad7a7c24908e"})

    def test_every_index_field_is_in_public_run_state(self):
        self.assertEqual(si.public_problems(committed(), RUN_STATE.read_text(encoding="utf-8")), [])

    def test_kit_digests_are_the_draft_manifests(self):
        self.assertEqual(si.manifest_problems(committed(), manifest()), [])

    def test_final_refuses_the_draft_and_every_todo_is_listed(self):
        doc = committed()
        problems = si.record_problems(doc, final=True)
        self.assertTrue(any("TODO token" in p for p in problems), problems)
        owners = {entry["owner"] for entry in doc["todo"]}
        self.assertEqual(owners, {si.TODO_MAGISTRATE, si.TODO_LEAD, si.TODO_REVIEW_SEAT})
        self.assertFalse(si._todo_owner(doc["span_index"]))

    def test_index_by_leg_numbers_from_one_in_roster_order(self):
        legs = si.index_by_leg(committed())
        self.assertEqual(legs[("f2-inst-01", "L003")], (P1, 3))
        self.assertEqual(legs[("f2-inst-01", "L006")], ("cq-f2-inst-01-l006-a1", 1))
        self.assertEqual(legs[("f2-inst-02", "L006")], (L005, 2))
        self.assertNotIn(("f2-inst-01", "L013"), legs)


class TestPublicTamper(unittest.TestCase):
    def setUp(self):
        self.run_state = RUN_STATE.read_text(encoding="utf-8")

    def problems(self, mutate):
        doc = deepcopy(committed())
        mutate(doc)
        self.assertEqual(si.record_problems(doc), [])
        return si.public_problems(doc, self.run_state)

    def test_a_wrong_issued_epoch_is_found(self):
        def mutate(doc):
            doc["span_index"][3]["issue_item"]["issued_epoch_s"] += 1
        self.assertTrue(any("typed header" in p for p in self.problems(mutate)))

    def test_the_refused_start_item_is_not_the_issuer(self):
        def mutate(doc):
            row = doc["span_index"][8]
            row["issue_item"] = {"number": 458, "issued_epoch_s": 1795114498}
            row["kit_sha256_printed"] = [e for e in row["kit_sha256_printed"] if e["item"] != 461]
        found = self.problems(mutate)
        self.assertTrue(any("items with an ISSUED line naming the span are [461]" in p for p in found), found)

    def test_one_changed_printed_character_is_found(self):
        def mutate(doc):
            row = doc["span_index"][17]
            text = row["offload_manifest_sha256_printed"]
            row["offload_manifest_sha256_printed"] = text[:-1] + ("0" if text[-1] != "0" else "1")
        self.assertTrue(any("offload-manifest digest" in p for p in self.problems(mutate)))

    def test_a_wrong_check_item_is_found(self):
        def mutate(doc):
            doc["span_index"][1]["check_item"] = {"number": 451, "issued_epoch_s": 1795077214}
            doc["span_index"][2]["check_item"] = {"number": 452, "issued_epoch_s": 1795084568}
            for row in doc["span_index"][1:3]:
                row["kit_sha256_printed"] = [e for e in row["kit_sha256_printed"]
                                             if e["item"] == row["issue_item"]["number"]]
        found = self.problems(mutate)
        self.assertTrue(any("print the span's cloud copy are [450]" in p for p in found), found)

    def test_an_omitted_printed_form_is_found(self):
        def mutate(doc):
            row = doc["span_index"][0]
            row["kit_sha256_printed"] = [e for e in row["kit_sha256_printed"] if len(e["text"]) != 64]
        found = self.problems(mutate)
        self.assertTrue(any("1 unlisted" in p for p in found), found)

    def test_a_copy_count_is_read_from_the_spans_copy_line(self):
        items = si.run_state_items(self.run_state)
        old = items[450]
        line = next(l for l in old.split("\n") if "JouleWise-offload/cq-f2-inst-01-l004-l005-a1`" in l)
        new = old.replace(line, line.replace("manifest 90 files", "manifest 91 files")) + "\n- 90 files elsewhere.\n"
        tampered = self.run_state.replace(old, new)
        found = si.public_problems(committed(), tampered)
        self.assertTrue(any("cq-f2-inst-01-l004-l005-a1: the copy line does not print exactly this file count" in p
                            for p in found), found)

    def tampered(self, number, old, new):
        items = si.run_state_items(self.run_state)
        text = items[number]
        self.assertIn(old, text)
        return si.public_problems(committed(), self.run_state.replace(text, text.replace(old, new, 1)))

    def test_a_wrong_pin_on_the_receipt_line_is_found(self):
        found = self.tampered(450, "frozen commit `2d347f721`", "frozen commit `2d347f722`")
        self.assertTrue(any("l004-l005-a1: the receipt line does not assert this pin" in p for p in found), found)

    def test_an_issuer_that_is_not_typed_issued_is_found(self):
        found = self.tampered(461, '"status": "ISSUED"', '"status": "DRAFT"')
        self.assertTrue(any("typed status is not ISSUED" in p for p in found), found)

    def test_a_wrong_leading_character_in_a_printed_kit_digest_is_found(self):
        found = self.tampered(479, "28684221\u2026cf25", "38684221\u2026cf25")
        self.assertTrue(any("kit_sha256_printed" in p for p in found), found)

    def test_a_window_moved_off_the_receipt_line_is_found(self):
        items = si.run_state_items(self.run_state)
        text = items[479]
        receipt = si._labelled_line(text, "Receipt:")
        moved = text.replace(receipt, receipt.replace("batch window `13:14-13:15`", "batch window recorded")) + \
            "\n- Note: batch window `13:14-13:15` elsewhere.\n"
        found = si.public_problems(committed(), self.run_state.replace(text, moved))
        self.assertTrue(any("l007-l008-a1: the receipt line does not print exactly this batch window" in p
                            for p in found), found)

    def test_a_copy_record_relabelled_as_a_note_is_found(self):
        found = self.tampered(450, "- **Copy (row 14, at once):**", "- Note:")
        self.assertTrue(any("l004-l005-a1: the Check item does not carry one '- **Copy' line" in p for p in found),
                        found)

    def test_a_float_typed_epoch_is_found(self):
        found = self.tampered(451, '"issued_epoch_s": 1795077214,', '"issued_epoch_s": 1795077214.0,')
        self.assertTrue(any("l006-a1.check_item: item 451's typed header" in p for p in found), found)

    def test_a_reversed_piece1_roster_is_found(self):
        found = self.tampered(406, "Roster L001,L002,L003;", "Roster L003,L002,L001;")
        self.assertTrue(any("cq-f2-inst-p1-a1.legs" in p for p in found), found)

    def test_a_later_citation_of_a_cloud_path_is_not_a_second_copy(self):
        items = si.run_state_items(self.run_state)
        later = items[673]
        cited = later + "\n- Cited: `JouleWise-offload/cq-f2-inst-01-l006-a1` was copied in item 451.\n"
        self.assertEqual(si.public_problems(committed(), self.run_state.replace(later, cited)), [])

    def test_a_kit_file_with_other_bytes_is_refused(self):
        self.assertTrue(si.kit_file_problems(committed(), {"f2-inst-02": b"{}"}))


class TestRecordStructure(unittest.TestCase):
    def test_two_rows_for_one_attempt_refuse(self):
        doc = deepcopy(committed())
        doc["span_index"].append(deepcopy(doc["span_index"][4]))
        problems = si.record_problems(doc)
        self.assertTrue(any("attempt ID in two rows" in p for p in problems), problems)
        self.assertTrue(any("18 rows" in p for p in problems), problems)
        with self.assertRaises(si.Refused):
            si.load_record(json.dumps(doc).encode())

    def test_a_missing_row_refuses(self):
        doc = deepcopy(committed())
        del doc["span_index"][5]
        problems = si.record_problems(doc)
        self.assertTrue(any("L001-L012 once each" in p for p in problems), problems)

    def test_legs_that_skip_a_position_or_name_another_attempt_refuse(self):
        doc = deepcopy(committed())
        doc["span_index"][1]["legs"] = ["L004", "L006"]
        self.assertTrue(any("consecutive" in p for p in si.record_problems(doc)))
        doc = deepcopy(committed())
        doc["span_index"][1]["attempt_id"] = "cq-f2-inst-01-l004-l005-a2"
        self.assertTrue(si.record_problems(doc))

    def test_a_pin_other_than_the_kits_own_refuses_even_when_index_and_receipt_agree(self):
        doc = deepcopy(committed())
        for row in doc["span_index"]:
            row["frozen_pin"] = "1" * 40
        self.assertTrue(any("frozen_pin" in p for p in si.record_problems(doc)))
        synthetic = Synthetic()
        row = synthetic.row(L005)
        row["frozen_pin"] = "1" * 40
        kit = dict(synthetic_receipt(row)["kit"], frozen_commit="1" * 40)
        synthetic.replace(L005, receipt=synthetic_receipt(row, kit=kit))
        projection, refusals = synthetic.project()
        self.assertIsNone(projection)
        self.assertIn(4, rows_of(refusals, L005))

    def test_the_lost_positions_are_the_two_ruled(self):
        doc = deepcopy(committed())
        doc["lost_positions"] = doc["lost_positions"][:1]
        self.assertTrue(any("exactly the two ruled entries" in p for p in si.record_problems(doc)))

    def test_a_printed_kit_digest_that_differs_refuses(self):
        doc = deepcopy(committed())
        doc["span_index"][0]["kit_sha256_printed"][1]["text"] = "651d1815…6f2c"
        self.assertTrue(any("every printed character" in p for p in si.record_problems(doc)))

    def test_arg_named_spans_must_be_the_check_printed_ones(self):
        doc = deepcopy(committed())
        doc["arg_named_spans"] = doc["arg_named_spans"][:1]
        self.assertTrue(any("arg_named_spans" in p for p in si.record_problems(doc)))

    def test_lost_position_cell_count_follows_the_layout(self):
        doc = deepcopy(committed())
        doc["lost_positions"][0]["remaining_in_cell"] = 4
        self.assertTrue(any("lost_positions" in p for p in si.record_problems(doc)))
        self.assertEqual(committed()["lost_positions"], [dict(entry) for entry in si.LOST])

    def test_an_unlisted_todo_refuses(self):
        doc = deepcopy(committed())
        doc["todo"] = [entry for entry in doc["todo"] if entry["path"] != "$.row7.seed"]
        self.assertTrue(any("$.row7.seed" in p for p in si.record_problems(doc)))

    def test_a_filled_chain_entry_must_match_the_printed_digest_and_count(self):
        synthetic = Synthetic()
        doc = synthetic.doc
        good = hashlib.sha256(synthetic.candidates[0].offload_manifest_bytes).hexdigest()
        doc["chain"][0]["sums_sha256"] = good
        doc["chain"][0]["sums_line_count"] = doc["span_index"][0]["offload_manifest_files_printed"]
        self.assertEqual(si.record_problems(doc), [])
        doc["chain"][0]["sums_sha256"] = "0" * 64
        self.assertTrue(any("printed digest" in p for p in si.record_problems(doc)))
        doc["chain"][0]["sums_sha256"] = good
        doc["chain"][0]["sums_line_count"] = 3
        self.assertTrue(any("sums_line_count" in p for p in si.record_problems(doc)))


ADDENDUM = 700          # a later lead item that prints each inventory's digest in full (the RS593 pattern)


def final_record(synthetic):
    """The synthetic record with every TODO filled as a final record would carry it."""
    doc = synthetic.doc
    spans, reviewed = [], []
    projection, refusals = synthetic.project()
    assert refusals == [], refusals
    by_span = {span["span_id"]: span for span in projection["spans"]}
    for index, (row, candidate) in enumerate(zip(doc["span_index"], synthetic.candidates)):
        sums = candidate.offload_manifest_bytes
        digest = hashlib.sha256(sums).hexdigest()
        lines = custody_pins.parse_offload_manifest(sums)
        spans.append({"span_id": row["attempt_id"], "runner_commit": row["frozen_pin"],
                      "close_item": row["check_item"]["number"], "check_item": ADDENDUM,
                      "offload_manifest_sha256": digest,
                      "files": [{"path": path, "sha256": sha, "size": 100} for path, sha in lines]})
        doc["chain"][index] = {"attempt_id": row["attempt_id"], "sums_sha256": digest, "sums_line_count": len(lines),
                               "marker_sha256": "c" * 64, "marker_manifest_sha256": digest,
                               "marker_enc_sha256": "e" * 64,
                               "outer_sha256_lines": [f"{digest}  {row['attempt_id']}.SHA256SUMS",
                                                      f"{'e' * 64}  {row['attempt_id']}.tgz.enc"],
                               "original_directory": candidate.directory}
        seen = by_span[row["attempt_id"]]
        reviewed.append({"span_id": row["attempt_id"], "runner_commit": row["frozen_pin"],
                         "close_item": row["check_item"]["number"], "check_item": ADDENDUM,
                         "offload_manifest_sha256": digest, "receipt_directory": seen["receipt_directory"],
                         "receipt_sha256": seen["receipt_sha256"], "rows": dict(seen["rows"])})
    doc["pins"] = {"schema": custody_pins.SCHEMA, "spans": spans}
    sample = [P1, L005, "cq-f2-inst-03-l007-l008-a1"]
    ref = {"path": "desk/x.json", "sha256": "a" * 64}
    doc["row7"].update(seed=2026120101, sample=sample,
                       records=[{"span_id": row["attempt_id"], "q1": ref, "desk_final": ref,
                                 "hand_table": ref if row["attempt_id"] in sample else None}
                                for row in doc["span_index"]])
    shape = {"shape": "as the writer spells it", "writer": "scripts/cadence_legs_runner.py:319"}
    doc["review_record"] = {
        "header": {"pin_list_sha256": si.canonical_sha256(doc["pins"]), "seat_model": "gpt-6.2-sol",
                   "seat_family": "openai", "command": "python3 -m ...", "files_opened": ["x/runner_receipt.json"],
                   "date": "2026-12-02"},
        "spans": reviewed,
        "receipts": [{"span_id": row["attempt_id"], **{f"F0{n}": dict(shape) for n in range(1, 6)},
                      "verdict": "admissible"} for row in doc["span_index"]],
        "sources": [{"span_id": row["attempt_id"], "desk_verdict": "admissible", "seat_verdict": "admissible"}
                    for row in doc["span_index"]]}
    doc["review_record"]["header"]["files_opened"] = [f"{span['receipt_directory']}/{si.RECEIPT_ENTRY}"
                                                      for span in reviewed]
    doc["todo"] = []
    doc["status"] = "final"
    return doc


class TestFinalRecord(unittest.TestCase):
    def test_a_filled_record_is_final_and_projects(self):
        synthetic = Synthetic()
        doc = final_record(synthetic)
        self.assertEqual(si.record_problems(doc, final=True), [])
        self.assertEqual(synthetic.project()[1], [])

    def test_holds_do_not_make_a_draft_invalid(self):
        doc = final_record(Synthetic())
        doc["status"] = "draft"
        doc["review_record"]["receipts"][3]["verdict"] = "inadmissible"
        doc["review_record"]["spans"][4]["rows"]["6"] = "fail"
        self.assertEqual(si.record_problems(doc), [])
        self.assertTrue(si.record_problems(doc, final=True))

    def test_member_order_is_not_significant_and_bad_shapes_do_not_crash(self):
        doc = deepcopy(committed())
        row = doc["span_index"][2]
        row["issue_item"] = {"issued_epoch_s": row["issue_item"]["issued_epoch_s"], "number": row["issue_item"]["number"]}
        self.assertEqual(si.record_problems(doc), [])
        for mutate in (lambda d: d["span_index"][0]["kit_sha256_printed"][0].update(text=["651d1815"]),
                       lambda d: d["row7"].update(sample=[{"span": 1}]),
                       lambda d: d["row7"].update(records=[{"span_id": []}]),
                       lambda d: d["lost_positions"][0].update(cell=[]),
                       lambda d: d.update(review_record={"header": [], "spans": {}, "receipts": 1, "sources": None})):
            doc = deepcopy(committed())
            mutate(doc)
            self.assertTrue(si.record_problems(doc))

    def test_final_refuses_missing_or_wrong_evidence(self):
        cases = {
            "empty review": lambda d: d.update(review_record={}),
            "review left to the seat": lambda d: d.update(review_record=si.TODO_REVIEW_SEAT),
            "builder's family": lambda d: d["review_record"]["header"].update(seat_family="Anthropic"),
            "pin list hash": lambda d: d["review_record"]["header"].update(pin_list_sha256="b" * 64),
            "desk and seat disagree": lambda d: d["review_record"]["sources"][1].update(seat_verdict="inadmissible"),
            "both inadmissible": lambda d: d["review_record"]["sources"][1].update(
                seat_verdict="inadmissible", desk_verdict="inadmissible"),
            "an unknown source verdict": lambda d: d["review_record"]["sources"][0].update(
                seat_verdict="unknown", desk_verdict="unknown"),
            "a failed match row": lambda d: d["review_record"]["spans"][4]["rows"].update({"6": "fail"}),
            "no match rows": lambda d: d["review_record"]["spans"][4].update(rows={}),
            "a receipt digest that is not its pin": lambda d: d["review_record"]["spans"][2].update(
                receipt_sha256="d" * 64),
            "a receipt directory row 1 refuses": lambda d: d["review_record"]["spans"][2].update(
                receipt_directory="elsewhere"),
            "no files opened": lambda d: d["review_record"]["header"].update(files_opened=[]),
            "arbitrary outer lines": lambda d: d["chain"][0].update(outer_sha256_lines=["a  x", "b  y"]),
            "q1 and desk-final for the sample only": lambda d: d["row7"].update(
                records=[r for r in d["row7"]["records"] if r["hand_table"] is not None]),
            "a sample without kit 01": lambda d: (d["row7"].update(sample=d["row7"]["sample"][1:]),
                                                  d["row7"]["records"][0].update(hand_table=None)),
            "comparisons for the sample only": lambda d: d["review_record"].update(
                sources=[s for s in d["review_record"]["sources"] if s["span_id"] in d["row7"]["sample"]]),
            "a Claude-family seat": lambda d: d["review_record"]["header"].update(seat_model="claude-opus-5-5",
                                                                                 seat_family="anthropic"),
            "a family that is not the model's": lambda d: d["review_record"]["header"].update(seat_family="Claude"),
            "an unknown seat model": lambda d: d["review_record"]["header"].update(seat_model="Opus 5.5"),
            "an open list without every receipt": lambda d: d["review_record"]["header"].update(
                files_opened=d["review_record"]["header"]["files_opened"][:1]),
            "a missing marker with field values": lambda d: d["chain"][0].update(marker_sha256=si.MISSING),
            "outer lines on unrelated names": lambda d: d["chain"][0].update(
                outer_sha256_lines=[f"{d['chain'][0]['sums_sha256']}  archive.bin", f"{'e' * 64}  other"]),
            "a lost-position sentence changed": lambda d: d["lost_positions"][0].update(
                flag_before_read="The leg was read first and re-run."),
            "a lost-position cause item dropped": lambda d: d["lost_positions"][1].update(cause_items=[479]),
            "a hand table off the sample": lambda d: d["row7"]["records"][1].update(
                hand_table={"path": "h.json", "sha256": "a" * 64}),
            "a lost position with another flag": lambda d: d["lost_positions"][0].update(runner_flag="g0_timeout"),
            "a lost position counted by a boolean": lambda d: d["lost_positions"][0].update(remaining_in_cell=True),
            "a lost position cell with a leg twice": lambda d: d["lost_positions"][1]["cell"].update(
                legs=["L002", "L004", "L007", "L007"]),
            "a check item before the close": lambda d: d["pins"]["spans"][2].update(check_item=1),
            "an inadmissible receipt": lambda d: d["review_record"]["receipts"][3].update(verdict="inadmissible"),
            "a writer that is not file:line": lambda d: d["review_record"]["receipts"][0]["F03"].update(writer="x"),
            "no row-7 records": lambda d: d["row7"].update(records=[]),
            "a sample without a required span": lambda d: d["row7"].update(sample=[P1]),
            "a close item that is not the Check": lambda d: d["pins"]["spans"][2].update(close_item=999),
            "a lost position removed": lambda d: d.update(lost_positions=d["lost_positions"][1:]),
            "a pin list without the receipt": lambda d: d["pins"]["spans"][0]["files"].__setitem__(
                0, {"path": "other.json", "sha256": "c" * 64, "size": 1}),
        }
        for name, mutate in cases.items():
            doc = final_record(Synthetic())
            mutate(doc)
            self.assertTrue(si.record_problems(doc, final=True), name)


class TestMatch(unittest.TestCase):
    def test_all_eighteen_spans_pass_and_index_from_the_roster(self):
        projection, refusals = Synthetic().project()
        self.assertEqual(refusals, [])
        self.assertEqual(projection["counts"], {"spans": 18, "legs": 36})
        spans = {span["span_id"]: span for span in projection["spans"]}
        self.assertEqual({span["span_id_source"] for span in spans.values()}, {si.SPAN_ID_SOURCE})
        self.assertEqual(spans[P1]["legs"], [{"leg_id": "L001", "index_1based": 1}, {"leg_id": "L002", "index_1based": 2},
                                             {"leg_id": "L003", "index_1based": 3}])
        self.assertEqual(spans[L005]["issued_item"], {"number": 461, "issued_epoch_s": 1795122995})
        self.assertTrue(all(set(span["rows"].values()) == {"pass"} for span in spans.values()))

    def test_the_two_1314_spans_are_recorded_by_name_and_not_refused(self):
        projection, refusals = Synthetic().project()
        self.assertEqual(refusals, [])
        named = {s["span_id"]: s["batch_windows"] for s in projection["spans"] if s["arg_named"]}
        self.assertEqual(named, {"cq-f2-inst-03-l005-l006-a1": ["13:14-13:15"],
                                 "cq-f2-inst-03-l007-l008-a1": ["13:14-13:15"]})

    def test_a_bare_attempt_directory_fits_row_one(self):
        synthetic = Synthetic()
        synthetic.replace(P1, directory=P1)
        self.assertEqual(synthetic.project()[1], [])

    def refused(self, synthetic, span, row):
        projection, refusals = synthetic.project()
        self.assertIsNone(projection)
        self.assertIn(row, rows_of(refusals, span), refusals)
        return refusals

    def test_a_missing_receipt_refuses_row_one(self):
        synthetic = Synthetic()
        del synthetic.candidates[synthetic.position(L005)]
        self.refused(synthetic, L005, 1)

    def test_a_second_candidate_refuses_row_one(self):
        synthetic = Synthetic()
        twin = synthetic.candidates[synthetic.position(L005)]
        synthetic.candidates.append(si.Candidate(f"{L005}-20261119T211500Z", twin.receipt_bytes,
                                                 twin.offload_manifest_bytes))
        refusals = self.refused(synthetic, L005, 1)
        self.assertTrue(any("second candidate" in r["shape"] for r in refusals))

    def test_an_unindexed_directory_or_a_malformed_stamp_refuses(self):
        for name in (f"{L005}-2026111T211500Z", f"{L005}-20261340T000000Z", f"{L005}-20261119T211500z",
                     f"{L005}x", "cq-f2-inst-04-l001-l002-a1", f"{L005}-20261119T211500Z-2"):
            synthetic = Synthetic()
            synthetic.replace(L005, directory=name)
            projection, refusals = synthetic.project()
            self.assertIsNone(projection, name)
            self.assertIn(1, rows_of(refusals, L005), name)
            self.assertTrue(any(r["span"].startswith("candidate[") and r["row"] == 1 for r in refusals), name)
            self.assertNotIn(name, json.dumps(refusals), name)

    def test_wrong_kit_identity_refuses_rows_two_three_and_four(self):
        cases = ((2, {"campaign_id": "f2-inst-03"}), (3, {"sha256": "1" * 64}),
                 (4, {"frozen_commit": "2d347f721"}), (4, {"frozen_commit": "2d347f721552fe03bdd19f113e7bad7a7c24908f"}))
        for row_number, change in cases:
            synthetic = Synthetic()
            row = synthetic.row(L005)
            kit = dict(synthetic_receipt(row)["kit"], **change)
            synthetic.replace(L005, receipt=synthetic_receipt(row, kit=kit))
            self.refused(synthetic, L005, row_number)

    def test_a_manifest_whose_kit_digest_is_not_the_rows_refuses_row_three(self):
        synthetic = Synthetic()
        other = manifest()
        other["kits"][1]["sha256"] = "2" * 64
        projection, refusals = si.project(synthetic.doc, other, synthetic.candidates)
        self.assertIsNone(projection)
        self.assertIn(3, rows_of(refusals, L005))
        self.assertNotIn(3, rows_of(refusals, P1))

    def test_a_manifest_without_a_kit_refuses_row_three_for_its_spans_only(self):
        synthetic = Synthetic()
        for mutate in (lambda kits: kits.pop(2), lambda kits: kits[2].update(sha256=None),
                       lambda kits: kits.append(dict(kits[2])),
                       lambda kits: kits.append({"kit_id": "f2-inst-03", "sha256": "9" * 64, "note": "conflict"})):
            other = manifest()
            mutate(other["kits"])
            projection, refusals = si.project(synthetic.doc, other, synthetic.candidates)
            self.assertIsNone(projection)
            spans = {r["span"] for r in refusals}
            self.assertEqual(spans, {row["attempt_id"] for row in synthetic.doc["span_index"]
                                     if row["kit_id"] == "f2-inst-03"})
            self.assertEqual({r["row"] for r in refusals}, {3})
        projection, refusals = si.project(synthetic.doc, {}, synthetic.candidates)
        self.assertEqual(len({r["span"] for r in refusals}), 18)

    def test_a_roster_that_differs_in_a_leg_or_in_order_refuses_row_five(self):
        for roster, shape in ((["L005", "L007"], "in a leg"), (["L006", "L005"], "another order"), (["L005"], "in a leg")):
            synthetic = Synthetic()
            row = synthetic.row(L005)
            synthetic.replace(L005, receipt=synthetic_receipt(row, roster=roster))
            refusals = self.refused(synthetic, L005, 5)
            self.assertTrue(any(shape in r["shape"] for r in refusals), (roster, refusals))

    def test_leg_rows_that_are_not_a_prefix_of_the_roster_refuse_row_five(self):
        synthetic = Synthetic()
        row = synthetic.row(L005)
        synthetic.replace(L005, receipt=synthetic_receipt(row, legs=[{"leg_id": "L006"}]))
        self.refused(synthetic, L005, 5)

    def test_a_leg_row_in_two_receipts_refuses_one_to_one(self):
        synthetic = Synthetic()
        other = "cq-f2-inst-02-l007-l008-a1"
        row = synthetic.row(other)
        synthetic.replace(other, receipt=synthetic_receipt(row, legs=[{"leg_id": "L007"}, {"leg_id": "L008"},
                                                                         {"leg_id": "L006"}]))
        projection, refusals = synthetic.project()
        self.assertIsNone(projection)
        self.assertIn("one-to-one", rows_of(refusals, L005))

    def test_start_outside_the_issue_and_check_times_refuses_row_six(self):
        for offset in (-120.0, None):
            synthetic = Synthetic()
            row = synthetic.row(L005)
            epoch = row["issue_item"]["issued_epoch_s"] + offset if offset else row["check_item"]["issued_epoch_s"] + 1
            synthetic.replace(L005, receipt=synthetic_receipt(row, started={"epoch_s": epoch, "monotonic_ns": 1}))
            self.refused(synthetic, L005, 6)

    def test_a_window_list_that_is_empty_or_malformed_refuses_row_six_and_a_formed_one_is_recorded(self):
        for windows in ([], ["invalid"], [None], ["02:00-02:35", 7]):
            synthetic = Synthetic()
            synthetic.replace(L005, receipt=synthetic_receipt(synthetic.row(L005), batch_windows=windows))
            self.refused(synthetic, L005, 6)
        synthetic = Synthetic()
        synthetic.replace(L005, receipt=synthetic_receipt(synthetic.row(L005), batch_windows=["02:00-02:35",
                                                                                              "13:14-13:15"]))
        projection, refusals = synthetic.project()
        self.assertEqual(refusals, [])
        self.assertEqual(next(s for s in projection["spans"] if s["span_id"] == L005)["batch_windows"],
                         ["02:00-02:35", "13:14-13:15"])

    def test_missing_files_refuse_row_seven_for_their_span(self):
        for receipt, sums in ((None, b"x"), (b"{}", None)):
            synthetic = Synthetic()
            index = synthetic.position(L005)
            old = synthetic.candidates[index]
            synthetic.candidates[index] = si.Candidate(old.directory, receipt if receipt is None else old.receipt_bytes,
                                                       sums if sums is None else old.offload_manifest_bytes)
            projection, refusals = synthetic.project()
            self.assertIsNone(projection)
            self.assertEqual(rows_of(refusals, L005), [7], refusals)

    def test_start_on_either_bound_is_admitted(self):
        for key in ("issue_item", "check_item"):
            synthetic = Synthetic()
            row = synthetic.row(L005)
            started = {"epoch_s": row[key]["issued_epoch_s"], "monotonic_ns": 1}
            synthetic.replace(L005, receipt=synthetic_receipt(row, started=started))
            self.assertEqual(synthetic.project()[1], [], key)

    def test_an_absent_field_refuses_on_the_row_it_serves(self):
        cases = (("started", 6), ("batch_windows", 6), ("roster", 5), ("legs", 5), ("kit", 2))
        for field, row_number in cases:
            synthetic = Synthetic()
            receipt = synthetic_receipt(synthetic.row(L005))
            del receipt[field]
            synthetic.replace(L005, receipt=receipt)
            refusals = self.refused(synthetic, L005, row_number)
            self.assertTrue(any("absent field" in r["shape"] for r in refusals), field)
        for field, row_number in (("campaign_id", 2), ("sha256", 3), ("frozen_commit", 4)):
            synthetic = Synthetic()
            receipt = synthetic_receipt(synthetic.row(L005))
            del receipt["kit"][field]
            synthetic.replace(L005, receipt=receipt)
            self.refused(synthetic, L005, row_number)
        synthetic = Synthetic()
        synthetic.replace(L005, receipt=synthetic_receipt(synthetic.row(L005), started={"epoch_s": float("nan")}))
        self.refused(synthetic, L005, 7)            # NaN is not strict JSON: the bytes refuse before any row

    def test_a_broken_manifest_digest_chain_refuses_row_seven(self):
        # The receipt changed after the inventory was written.
        synthetic = Synthetic()
        index = synthetic.position(L005)
        old = synthetic.candidates[index]
        changed = encode(synthetic_receipt(synthetic.row(L005), rc=1))
        synthetic.candidates[index] = si.Candidate(old.directory, changed, old.offload_manifest_bytes)
        refusals = self.refused(synthetic, L005, 7)
        self.assertTrue(any("entry for them" in r["shape"] for r in refusals))
        # The inventory changed after the Check printed its digest.
        synthetic = Synthetic()
        old = synthetic.candidates[index]
        sums = old.offload_manifest_bytes.replace(b"./legs/L000/", b"./legs/L999/")
        synthetic.replace(L005, sums=sums, reprint=False)
        refusals = self.refused(synthetic, L005, 7)
        self.assertTrue(any("printed digest" in r["shape"] for r in refusals))
        # One printed character differs.
        synthetic = Synthetic()
        row = synthetic.row(L005)
        text = row["offload_manifest_sha256_printed"]
        row["offload_manifest_sha256_printed"] = ("f" if text[0] != "f" else "e") + text[1:]
        self.refused(synthetic, L005, 7)
        # The receipt is not an entry of the inventory, or the inventory is not its own line form.
        synthetic = Synthetic()
        receipt = synthetic.candidates[index].receipt_bytes
        synthetic.replace(L005, sums=sums_for(receipt, 90, receipt_entry="other.json", seed=L005))
        self.refused(synthetic, L005, 7)
        synthetic = Synthetic()
        crlf = synthetic.candidates[index].offload_manifest_bytes.replace(b"\n", b"\r\n")
        synthetic.replace(L005, sums=crlf)
        self.refused(synthetic, L005, 7)
        # Bytes altered after the inventory and a field nulled: row 7 refuses and nothing of the receipt is read.
        synthetic = Synthetic()
        old = synthetic.candidates[index]
        nulled = encode(synthetic_receipt(synthetic.row(L005), started={"epoch_s": None}))
        synthetic.candidates[index] = si.Candidate(old.directory, nulled, old.offload_manifest_bytes)
        _, refusals = synthetic.project()
        self.assertEqual(rows_of(refusals, L005), [7], refusals)

    def test_the_file_count_binds_the_record_not_the_projection(self):
        # RL-230 row 7 is two digest links; the count is checked where the record binds the inventory (chain, pins).
        synthetic = Synthetic()
        receipt = synthetic.candidates[synthetic.position(L005)].receipt_bytes
        synthetic.replace(L005, sums=sums_for(receipt, 89, seed=L005))
        self.assertEqual(synthetic.project()[1], [])

    def test_a_filled_sums_digest_must_be_the_inventory_hashed(self):
        synthetic = Synthetic()
        index = synthetic.position(P1)
        digest = hashlib.sha256(synthetic.candidates[index].offload_manifest_bytes).hexdigest()
        synthetic.doc["chain"][index]["sums_sha256"] = digest
        self.assertEqual(synthetic.project()[1], [])
        other = encode(synthetic_receipt(synthetic.row(P1), rc=7))
        sums = sums_for(other, synthetic.row(P1)["offload_manifest_files_printed"], seed=P1)
        synthetic.replace(P1, receipt_bytes=other, sums=sums, reprint=False)
        synthetic.row(P1)["offload_manifest_sha256_printed"] = abbreviate(hashlib.sha256(sums).hexdigest())
        self.refused(synthetic, P1, 7)

    def test_receipt_bytes_that_are_not_strict_json_refuse(self):
        synthetic = Synthetic()
        raw = synthetic.candidates[synthetic.position(L005)].receipt_bytes
        doubled = raw.replace(b'"mock": true,', b'"mock": true, "mock": false,')
        self.assertNotEqual(doubled, raw)
        synthetic.replace(L005, receipt_bytes=doubled)
        self.refused(synthetic, L005, 7)

    def test_a_refusal_carries_no_value_read_from_a_receipt(self):
        synthetic = Synthetic()
        row = synthetic.row(L005)
        secret = "3" * 64
        kit = dict(synthetic_receipt(row)["kit"], sha256=secret, frozen_commit="9" * 40)
        synthetic.replace(L005, receipt=synthetic_receipt(row, kit=kit, roster=["L011", "L012"]))
        _, refusals = synthetic.project()
        text = json.dumps(refusals)
        self.assertNotIn(secret, text)
        self.assertNotIn("9" * 40, text)
        self.assertNotIn("L011", text)
        synthetic = Synthetic()
        row = synthetic.row(P1)
        legs = [{"leg_id": leg} for leg in row["legs"]] + [{"leg_id": "L777"}]
        synthetic.replace(P1, receipt=synthetic_receipt(row, legs=legs, roster=row["legs"] + ["L777"]))
        _, refusals = synthetic.project()
        self.assertIn("one-to-one", rows_of(refusals, P1))
        self.assertNotIn("L777", json.dumps(refusals))

    def test_one_refusal_withholds_every_span(self):
        synthetic = Synthetic()
        del synthetic.candidates[0]
        projection, refusals = synthetic.project()
        self.assertIsNone(projection)
        self.assertEqual({r["span"] for r in refusals}, {P1})


class TestHelpers(unittest.TestCase):
    def test_printed_matches_every_printed_character(self):
        full = hashlib.sha256(b"x").hexdigest()
        self.assertTrue(si.printed_matches(full, full))
        self.assertTrue(si.printed_matches(f"{full[:8]}…{full[-4:]}", full))
        self.assertTrue(si.printed_matches(f"{full[:8]}...{full[-5:]}", full))
        self.assertTrue(si.printed_matches(f"{full[:4]}…{full[-4:]}", full))
        self.assertFalse(si.printed_matches(f"{full[:3]}…{full[-4:]}", full))
        last, first = ("1" if full[-1] == "0" else "0"), ("1" if full[0] == "0" else "0")
        self.assertFalse(si.printed_matches(f"{full[:8]}…{full[-4:-1]}{last}", full))
        self.assertFalse(si.printed_matches(f"{first}{full[1:8]}…{full[-4:]}", full))
        self.assertFalse(si.printed_matches(f"{full[:40]}…{full[-24:]}", full))
        self.assertFalse(si.printed_matches(full[:63], full))
        self.assertFalse(si.printed_matches(f"{full[:8].upper()}…{full[-4:]}", full))

    def test_directory_fits(self):
        self.assertTrue(si.directory_fits(P1, P1))
        self.assertTrue(si.directory_fits(f"{P1}-20261118T003858Z", P1))
        self.assertFalse(si.directory_fits(f"{P1}-20261118T003858Z", "cq-f2-inst-p1-a2"))
        self.assertFalse(si.directory_fits(f"{P1}-20261118T243858Z", P1))
        self.assertFalse(si.directory_fits(f"{P1}20261118T003858Z", P1))

    def test_offload_manifest_parse_is_custody_pins(self):
        receipt = encode({"a": 1})
        rows = custody_pins.parse_offload_manifest(sums_for(receipt, 3))
        self.assertEqual(rows[0], (si.RECEIPT_ENTRY, hashlib.sha256(receipt).hexdigest()))


class TestCommandLine(unittest.TestCase):
    def run_main(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = si.main(list(argv))
        return code, out.getvalue()

    def test_validate_and_verify_public(self):
        code, text = self.run_main("validate", str(RECORD))
        self.assertEqual(code, 0, text)
        code, text = self.run_main("validate", str(RECORD), "--final")
        self.assertEqual(code, 2, text)
        code, text = self.run_main("verify-public", str(RECORD), "--run-state", str(RUN_STATE), "--manifest",
                                   str(MANIFEST))
        self.assertEqual(code, 0, text)

    def layout(self, tmp, synthetic):
        root, sums = tmp / "root", tmp / "sums"
        root.mkdir()
        sums.mkdir()
        (root / ".records").mkdir()                     # dot entries are not candidates
        for candidate in synthetic.candidates:
            (root / candidate.directory).mkdir()
            (root / candidate.directory / si.RECEIPT_ENTRY).write_bytes(candidate.receipt_bytes)
            attempt = si.STAMPED.fullmatch(candidate.directory).group(1)
            (sums / f"{attempt}.SHA256SUMS").write_bytes(candidate.offload_manifest_bytes)
        (tmp / "record.json").write_text(json.dumps(synthetic.doc, ensure_ascii=False), encoding="utf-8")
        return root, sums

    def project(self, tmp, root, sums):
        return self.run_main("project", str(tmp / "record.json"), "--manifest", str(MANIFEST), "--root", str(root),
                             "--sums", str(sums), "--out", str(tmp / "p.json"))

    def test_project_reads_every_entry_of_the_root_and_writes_only_when_nothing_refuses(self):
        synthetic = Synthetic()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = self.layout(tmp, synthetic)
            code, text = self.project(tmp, root, sums)
            self.assertEqual(code, 0, text)
            projection = json.loads((tmp / "p.json").read_text())
            self.assertEqual(projection["counts"], {"spans": 18, "legs": 36})
            self.assertEqual(projection["input_record_sha256"],
                             hashlib.sha256((tmp / "record.json").read_bytes()).hexdigest())
            (tmp / "p.json").unlink()
            # A second directory that fits an attempt cannot be left out: the root is read whole.
            twin = root / f"{L005}-20261119T211500Z"
            twin.mkdir()
            (twin / si.RECEIPT_ENTRY).write_bytes(synthetic.candidates[synthetic.position(L005)].receipt_bytes)
            code, text = self.project(tmp, root, sums)
            self.assertEqual(code, 2, text)
            self.assertIn(f"{L005} row 1: a second candidate", text)
            self.assertFalse((tmp / "p.json").exists())

    def test_project_refuses_symlinks_and_missing_files_by_span_and_row(self):
        synthetic = Synthetic()
        first = synthetic.candidates[0].directory
        cases = {
            "a span directory that is a symlink": lambda root, sums: (
                (root / first).rename(root.parent / "moved"), (root / first).symlink_to(root.parent / "moved")),
            "a receipt that is a symlink": lambda root, sums: (
                (root / first / si.RECEIPT_ENTRY).rename(root.parent / "r.json"),
                (root / first / si.RECEIPT_ENTRY).symlink_to(root.parent / "r.json")),
            "a missing receipt": lambda root, sums: (root / first / si.RECEIPT_ENTRY).unlink(),
            "a missing inventory": lambda root, sums: (sums / f"{P1}.SHA256SUMS").unlink(),
            "an inventory that is a symlink": lambda root, sums: (
                (sums / f"{P1}.SHA256SUMS").rename(root.parent / "s"), (sums / f"{P1}.SHA256SUMS").symlink_to(
                    root.parent / "s")),
        }
        for name, mutate in cases.items():
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp).resolve()
                root, sums = self.layout(tmp, synthetic)
                mutate(root, sums)
                code, text = self.project(tmp, root, sums)
                self.assertEqual(code, 2, (name, text))
                self.assertIn(f"{P1} row 7", text, name)
                self.assertFalse((tmp / "p.json").exists(), name)

    def test_project_refuses_symlinks_on_the_way_to_root_or_sums(self):
        synthetic = Synthetic()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = self.layout(tmp, synthetic)
            (tmp / "via").symlink_to(root)
            (tmp / "up").symlink_to(tmp)
            for root_arg, sums_arg, word in ((tmp / "via", sums, "root"), (tmp / "up" / "root", sums, "root"),
                                             (root, tmp / "up" / "sums", "sums")):
                code, text = self.project(tmp, root_arg, sums_arg)
                self.assertEqual(code, 2, (root_arg, text))
                self.assertTrue(text.startswith(f"REFUSED {word}"), text)
                self.assertFalse((tmp / "p.json").exists())

    def test_project_census_reads_only_fitting_entries_and_refuses_unindexed_receipts(self):
        synthetic = Synthetic()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = self.layout(tmp, synthetic)
            (root / "SHA256SUMS").write_bytes(b"not a candidate\n")         # an unrelated file is ignored
            (root / "notes").mkdir()                                           # so is a directory with no receipt
            code, text = self.project(tmp, root, sums)
            self.assertEqual(code, 0, text)
            (tmp / "p.json").unlink()
            for name in ("renamed-span", ".hidden-span"):
                (root / name).mkdir()
                (root / name / si.RECEIPT_ENTRY).write_bytes(b"{}")
                code, text = self.project(tmp, root, sums)
                self.assertEqual(code, 2, (name, text))
                self.assertIn("row 1: a receipt directory no index row fits", text)
                self.assertNotIn(name, text)
                (root / name / si.RECEIPT_ENTRY).unlink()
                (root / name).rmdir()

    def test_project_does_not_block_on_a_fifo(self):
        synthetic = Synthetic()
        first = synthetic.candidates[0].directory
        for where in ("receipt", "sums"):
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp).resolve()
                root, sums = self.layout(tmp, synthetic)
                target = root / first / si.RECEIPT_ENTRY if where == "receipt" else sums / f"{P1}.SHA256SUMS"
                target.unlink()
                os.mkfifo(target)
                code, text = self.project(tmp, root, sums)
                self.assertEqual(code, 2, (where, text))
                self.assertIn(f"{P1} row 7", text)


if __name__ == "__main__":
    unittest.main()
