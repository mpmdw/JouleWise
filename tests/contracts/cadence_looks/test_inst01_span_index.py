"""lm-inst-01's span index (RL-230 section 1.3) and input record (RL-230 section 6.3 item 1).

The committed record is checked against public RUN_STATE and the draft manifest. The seven-row match is exercised on
synthetic receipts only: each synthetic span gets a synthetic offload manifest, and the synthetic record's printed
digests are made from those, because no real receipt or inventory is opened here (register row 1's test, RL-230)."""

import ast
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import os
import shutil
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

from joulewise.cadence_looks import custody_pins
from joulewise.cadence_looks import inst01_span_index as si

ROOT = Path(__file__).resolve().parents[3]
LOOKS = ROOT / "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks"
RECORD = LOOKS / "lm-inst-01.input-record.json"
MANIFEST = LOOKS / "lm-inst-01.manifest.json"
RUN_STATE = ROOT / "RUN_STATE.md"
# RL-232 section 1.2 and section 2.1, verbatim: the closed index's canonical sha256, and the five spans draw_sample
# gives at seed 230.
RULED_INDEX_SHA256 = "089434c2fecd9948421336e3e0a20b042f92c1085b3ca757e97feac9734bb62e"
RULED_SAMPLE = ["cq-f2-inst-01-l009-l010-a1", "cq-f2-inst-02-l003-l004-a1", "cq-f2-inst-02-l005-l006-a1",
                "cq-f2-inst-03-l007-l008-a1", "cq-f2-inst-03-l011-l012-a1"]
# The leg record the pin-A runner names for each leg; the synthetic inventories list one per leg.
LEG_RECORD = "legs/{leg}/leg_record.json"
COMMITTED = si.load_record(RECORD.read_bytes())         # read once, under the module's own INDEX_SHA256


def committed():
    return deepcopy(COMMITTED)


def index_closed_at(digest):
    """Close the index at ``digest`` for the duration (RL-232 section 1.2's hash, or a synthetic record's)."""
    return mock.patch.object(si, "INDEX_SHA256", digest)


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


def sums_for(receipt_bytes, files, receipt_entry=si.RECEIPT_ENTRY, seed="", legs=()):
    """A synthetic inventory: the receipt, each leg's leg record (as the pin-A runner names it), then filler files."""
    lines = [f"{hashlib.sha256(receipt_bytes).hexdigest()}  ./{receipt_entry}\n"]
    names = [LEG_RECORD.format(leg=leg) for leg in legs][:files - 1]
    names += [f"legs/L{number:03d}/file{number}.json" for number in range(files - 1 - len(names))]
    for number, name in enumerate(names):
        digest = hashlib.sha256(f"synthetic {seed} {number}".encode()).hexdigest()
        lines.append(f"{digest}  ./{name}\n")
    return "".join(lines).encode("utf-8")


def abbreviate(digest):
    return f"{digest[:8]}…{digest[-4:]}"


class Synthetic:
    """A synthetic record equal to the committed one but for its printed offload-manifest digests, and one
    candidate per span whose manifest those digests abbreviate. Its index is therefore not RL-232's: a test reads a
    synthetic record with the index closed at SYNTHETIC_INDEX_SHA256 (synthetic_index), never at the ruled hash."""

    def __init__(self):
        self.doc = committed()
        self.candidates = []
        for row in self.doc["span_index"]:
            receipt = encode(synthetic_receipt(row))
            sums = sums_for(receipt, row["offload_manifest_files_printed"], seed=row["attempt_id"], legs=row["legs"])
            row["offload_manifest_sha256_printed"] = abbreviate(hashlib.sha256(sums).hexdigest())
            self.candidates.append(si.Candidate(f"{row['attempt_id']}-20261119T051500Z", receipt, sums))
        with index_closed_at(si.canonical_sha256(self.doc["span_index"])):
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
                                                                seed=attempt, legs=row["legs"])
        if reprint:
            row["offload_manifest_sha256_printed"] = abbreviate(hashlib.sha256(manifest_bytes).hexdigest())
        self.candidates[index] = si.Candidate(directory or old.directory, data, manifest_bytes)

    def project(self):
        return si.project(self.doc, manifest(), self.candidates)


def rows_of(refusals, span):
    return sorted({r["row"] for r in refusals if r["span"] == span}, key=str)


L005 = "cq-f2-inst-02-l005-l006-a1"
P1 = si.PIECE1
SYNTHETIC_INDEX_SHA256 = si.canonical_sha256(Synthetic().doc["span_index"])     # every Synthetic() has this index


def synthetic_index(test):
    """Read synthetic records for the rest of ``test``: the index closed at the synthetic records' own hash."""
    patcher = index_closed_at(SYNTHETIC_INDEX_SHA256)
    patcher.start()
    test.addCleanup(patcher.stop)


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
        with index_closed_at(si.canonical_sha256(doc["span_index"])):
            self.assertEqual(si.record_problems(doc), [])          # well formed but for RL-232's closing hash,
        self.assertTrue(any("closes by hash" in p for p in si.record_problems(doc)))     # which refuses it too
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
        self.assertTrue(any("copy bullets naming the span's cloud copy are in items [450]" in p for p in found), found)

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
        self.assertTrue(any("cq-f2-inst-01-l004-l005-a1: the copy line's manifest clause does not print exactly this file "
                            "count" in p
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
        self.assertTrue(any("l007-l008-a1: the receipt line prints a kit-labelled digest that is not this kit's" in p
                            for p in found), found)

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
        synthetic_index(self)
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


TOP_ITEM = max(si.typed_state(RUN_STATE.read_text(encoding="utf-8")).headers)
ADDENDUM = TOP_ITEM + 27     # a later lead item that prints each inventory's digest in full (the RS593 pattern)
ADDENDUM_EPOCH = 1796000000
SEED = si.DRAW_SEED
SAMPLE = list(si.DRAW_SAMPLE)
AGREES = {"source": "synthetic: read at the close (test)", "disposition": "agrees"}
SEAT_PINS = {name: hashlib.sha256(f"synthetic {name} (test)".encode()).hexdigest() for name in si.SEAT_PINS}


def evidence(attempt, role):
    return {"path": f"desk/{attempt}/{role}.json", "sha256": hashlib.sha256(f"{attempt}/{role}".encode()).hexdigest(),
            "selector": None}


def opened_files(doc):
    """files_opened for the synthetic seat, a typed list: per span its receipt, each leg record and its inventory,
    then row 7's files."""
    pins = {span["span_id"]: span for span in doc["pins"]["spans"]}
    out = []
    for row, span in zip(doc["span_index"], doc["review_record"]["spans"]):
        files = {f["path"]: f["sha256"] for f in pins[row["attempt_id"]]["files"]}
        for name in [si.RECEIPT_ENTRY] + [LEG_RECORD.format(leg=leg) for leg in row["legs"]]:
            out.append({"root": "restore", "path": f"{span['receipt_directory']}/{name}", "sha256": files[name]})
        out.append({"root": "sums", "path": f"{row['attempt_id']}.SHA256SUMS",
                    "sha256": pins[row["attempt_id"]]["offload_manifest_sha256"]})
    refs = {(ref["path"], ref["sha256"]): None for r in doc["row7"]["records"]
            for ref in (r["q1"], r["desk_final"], r["hand_table"]) if ref is not None}
    return out + [{"root": "evidence", "path": path, "sha256": sha} for path, sha in refs]


def hand_tables(records, agreement="agrees"):
    """The synthetic seat's comparison of each sampled hand table with that span's desk-final."""
    return [{"span_id": r["span_id"], "hand_table_sha256": r["hand_table"]["sha256"],
             "desk_final_sha256": r["desk_final"]["sha256"], "agreement": agreement}
            for r in records if r["hand_table"] is not None]


def refresh_review(doc):
    """Recompute the seat's files_opened and hand-table comparisons after a test changes row 7."""
    doc["review_record"]["header"]["files_opened"] = opened_files(doc)
    doc["review_record"]["hand_tables"] = hand_tables(doc["row7"]["records"])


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
                               "original_directory": candidate.directory,
                               "witnesses": {name: dict(AGREES) for name in si.WITNESSES}}
        seen = by_span[row["attempt_id"]]
        reviewed.append({"span_id": row["attempt_id"], "runner_commit": row["frozen_pin"],
                         "close_item": row["check_item"]["number"], "check_item": ADDENDUM,
                         "offload_manifest_sha256": digest, "receipt_directory": seen["receipt_directory"],
                         "receipt_sha256": seen["receipt_sha256"], "rows": dict(seen["rows"])})
    doc["pins"] = {"schema": custody_pins.SCHEMA, "spans": spans}
    records = [{"span_id": row["attempt_id"], "q1": evidence(row["attempt_id"], "q1"),
                "desk_final": evidence(row["attempt_id"], "desk_final"),
                "hand_table": evidence(row["attempt_id"], "hand_table") if row["attempt_id"] in SAMPLE else None}
               for row in doc["span_index"]]
    doc["row7"].update(seed=SEED, sample=list(SAMPLE), records=records)
    doc["review_record"] = {
        "header": {"pin_list_sha256": si.canonical_sha256(doc["pins"]), **SEAT_PINS, "seat_model": "gpt-6.2-sol",
                   "seat_family": "openai", "command": "python3 -m ...", "files_opened": [],
                   "date": "2026-12-02"},
        "spans": reviewed,
        "receipts": [{"span_id": row["attempt_id"],
                      **{f: {"shape": f"synthetic {f} shape (test)",
                             "writer": f"scripts/cadence_legs_runner.py:{300 + n}"} for n, f in enumerate(si.F_KEYS)},
                      "verdict": "admissible"} for row in doc["span_index"]],
        "sources": [{"span_id": r["span_id"], "desk_final_sha256": r["desk_final"]["sha256"],
                     "desk_verdict": "admissible", "seat_verdict": "admissible"} for r in records],
        "hand_tables": []}
    refresh_review(doc)
    doc["todo"] = []
    doc["status"] = "final"
    return doc


def item_text(number, epoch, title, lines, owner="lead", status="ISSUED"):
    header = json.dumps({"expires_epoch_s": None, "issued_epoch_s": epoch, "number": number, "owner": owner,
                         "schema": "joulewise.run_state_item.v1", "sets": [], "status": status,
                         "supersedes": []}, sort_keys=True)
    return f"{number}. **{title}**\n\n```item\n{header}\n```\n\n" + "".join(f"{line}\n" for line in lines) + "\n"


def with_items(text, *blocks):
    """RUN_STATE with typed item blocks inserted at the top of the typed region (newest first), as
    scripts/run_state_add.py places them, so the repository's typed-item parser still validates it."""
    marker = text.index("<!-- RUN_STATE TYPED ITEMS:")
    end = text.index("\n", marker) + 1
    ordered = sorted(blocks, key=lambda block: -int(block.split(".", 1)[0]))
    return text[:end] + "\n" + "".join(ordered) + text[end:].lstrip("\n")


def final_run_state(doc):
    """Public RUN_STATE with the synthetic record's printed digests in place of the real ones (the synthetic spans'
    inventories are not the real ones), plus a synthetic addendum item in the RS593 form."""
    text = RUN_STATE.read_text(encoding="utf-8")
    for real, row in zip(committed()["span_index"], doc["span_index"]):
        old = f"manifest sha256 `{real['offload_manifest_sha256_printed']}`"
        assert text.count(old) == 1, old
        text = text.replace(old, f"manifest sha256 `{row['offload_manifest_sha256_printed']}`")
    addendum = [f"  - **{span['span_id'][3:-3]}** (attempt `{span['span_id']}`, close RS{span['close_item']}, "
                f"{len(span['files'])} files): offload manifest `{span['offload_manifest_sha256']}`. Synthetic."
                for span in doc["pins"]["spans"]]
    return with_items(text, item_text(ADDENDUM, ADDENDUM_EPOCH, "Synthetic addendum", ["- **Spans** (18):", *addendum]))


class TestFinalRecord(unittest.TestCase):
    def setUp(self):
        synthetic_index(self)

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
        doc["review_record"]["hand_tables"][0]["agreement"] = "disagrees"
        self.assertEqual(si.record_problems(doc), [])
        self.assertTrue(si.record_problems(doc, final=True))

    def test_member_order_is_not_significant_and_bad_shapes_do_not_crash(self):
        with index_closed_at(RULED_INDEX_SHA256):           # the committed record, read at the ruled hash
            doc = deepcopy(committed())
            row = doc["span_index"][2]
            row["issue_item"] = {"issued_epoch_s": row["issue_item"]["issued_epoch_s"],
                                 "number": row["issue_item"]["number"]}
            self.assertEqual(si.record_problems(doc), [])
            for mutate in (lambda d: d["span_index"][0]["kit_sha256_printed"][0].update(text=["651d1815"]),
                           lambda d: d["row7"].update(sample=[{"span": 1}]),
                           lambda d: d["row7"].update(records=[{"span_id": []}]),
                           lambda d: d["lost_positions"][0].update(cell=[]),
                           lambda d: d.update(review_record={"header": [], "spans": {}, "receipts": 1,
                                                             "sources": None})):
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

    def test_a_window_list_that_is_empty_malformed_or_not_the_printed_one_refuses_row_six(self):
        for windows in ([], ["invalid"], [None], ["02:00-02:35", 7]):
            synthetic = Synthetic()
            synthetic.replace(L005, receipt=synthetic_receipt(synthetic.row(L005), batch_windows=windows))
            self.refused(synthetic, L005, 6)
        # RL-232 section 2.2: the printed window and a second one is not one window equal to the Check's print.
        synthetic = Synthetic()
        synthetic.replace(L005, receipt=synthetic_receipt(synthetic.row(L005), batch_windows=["02:00-02:35",
                                                                                              "13:14-13:15"]))
        self.refused(synthetic, L005, 6)
        projection, refusals = Synthetic().project()
        self.assertEqual(refusals, [])
        self.assertEqual(next(s for s in projection["spans"] if s["span_id"] == L005)["batch_windows"],
                         ["02:00-02:35"])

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

    def test_a_wrong_line_count_refuses_row_seven_with_both_digests_right(self):
        # RL-232 section 2.3: a pass needs both digest links and the Check's printed file count (90 for L005).
        for files in (89, 91):
            synthetic = Synthetic()
            receipt = synthetic.candidates[synthetic.position(L005)].receipt_bytes
            synthetic.replace(L005, sums=sums_for(receipt, files, seed=L005))     # the printed digest follows it
            manifest_bytes = synthetic.candidates[synthetic.position(L005)].offload_manifest_bytes
            self.assertTrue(si.printed_matches(synthetic.row(L005)["offload_manifest_sha256_printed"],
                                               hashlib.sha256(manifest_bytes).hexdigest()))
            self.assertEqual(dict(custody_pins.parse_offload_manifest(manifest_bytes))[si.RECEIPT_ENTRY],
                             hashlib.sha256(receipt).hexdigest())
            refusals = self.refused(synthetic, L005, 7)
            self.assertEqual(rows_of(refusals, L005), [7], refusals)
            self.assertIn("line count is not the file count the Check printed", refusals[0]["shape"])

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

    def test_the_draw_is_ruled_by_rl232(self):
        self.assertIn("RL-232 section 2.1", si.DRAW_RULING)
        self.assertEqual((si.DRAW_SEED, list(si.DRAW_SAMPLE)), (230, RULED_SAMPLE))

    def test_validate_and_verify_public(self):
        code, text = self.run_main("validate", str(RECORD))
        self.assertEqual(code, 0, text)
        code, text = self.run_main("validate", str(RECORD), "--final")
        self.assertEqual(code, 2, text)
        code, text = self.run_main("verify-public", str(RECORD), "--run-state", str(RUN_STATE), "--manifest",
                                   str(MANIFEST))
        self.assertEqual(code, 0, text)
        # RL-232 section 1.2 removes validate --final --run-state and verify-public --as-of.
        for argv in (("validate", str(RECORD), "--final", "--run-state", str(RUN_STATE)),
                     ("verify-public", str(RECORD), "--run-state", str(RUN_STATE), "--as-of", "1")):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.run_main(*argv)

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
        """``project`` on a layout(): its record is synthetic, so the index is closed at the synthetic hash."""
        with index_closed_at(SYNTHETIC_INDEX_SHA256):
            return self.run_main("project", str(tmp / "record.json"), "--manifest", str(MANIFEST), "--root",
                                 str(root), "--sums", str(sums), "--out", str(tmp / "p.json"))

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



class TestGateFindings(unittest.TestCase):
    """The false accepts of the first RL-230 section 5 gate (Sol 6.2, seat gate-r1 on e1e34e0af), each now refused."""

    def setUp(self):
        self.run_state = RUN_STATE.read_text(encoding="utf-8")
        synthetic_index(self)

    def public(self, doc=None, text=None):
        return si.public_problems(doc if doc is not None else committed(), text if text is not None else self.run_state)

    def scoped(self, number, old, new):
        items = si.run_state_items(self.run_state)
        self.assertIn(old, items[number])
        return self.run_state.replace(items[number], items[number].replace(old, new, 1))

    # HIGH: an incomplete census never projects
    def cli(self):
        return TestCommandLine()

    def test_an_uninspectable_entry_refuses_the_census(self):
        synthetic = Synthetic()
        runner = self.cli()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = runner.layout(tmp, synthetic)
            hidden = root / "uninspectable"
            hidden.mkdir()
            (hidden / si.RECEIPT_ENTRY).write_bytes(b"{}")
            hidden.chmod(0)
            try:
                if os.access(hidden, os.R_OK):
                    self.skipTest("running with privileges that read a mode-0 directory")
                code, text = runner.project(tmp, root, sums)
            finally:
                hidden.chmod(0o700)
            self.assertEqual(code, 2, text)
            self.assertTrue(text.startswith("REFUSED census: root entry"), text)
            self.assertNotIn("uninspectable", text)
            self.assertFalse((tmp / "p.json").exists())

    def test_a_symlink_entry_in_the_root_is_an_unindexed_candidate(self):
        synthetic = Synthetic()
        runner = self.cli()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = runner.layout(tmp, synthetic)
            elsewhere = tmp / "elsewhere"
            elsewhere.mkdir()
            (root / "pointer").symlink_to(elsewhere)
            code, text = runner.project(tmp, root, sums)
            self.assertEqual(code, 2, text)
            self.assertIn("row 1: a receipt directory no index row fits", text)
            self.assertFalse((tmp / "p.json").exists())

    # MED: the path opened is the path given, spelled exactly
    def test_dot_and_dotdot_components_refuse_before_normalizing(self):
        synthetic = Synthetic()
        runner = self.cli()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = runner.layout(tmp, synthetic)
            (tmp / "link").symlink_to(tmp / "sums")
            for root_arg, sums_arg, word in (
                    (f"{tmp}/link/../root", sums, "root"), (f"{tmp}/missing/../root", sums, "root"),
                    (f"{tmp}/./root", sums, "root"), (root, f"{tmp}/link/../sums", "sums"),
                    (root, f"{tmp}/missing/../sums", "sums")):
                code, text = runner.project(tmp, root_arg, sums_arg)
                self.assertEqual(code, 2, (root_arg, sums_arg, text))
                self.assertTrue(text.startswith(f"REFUSED {word}"), text)
                self.assertFalse((tmp / "p.json").exists())

    def test_a_receipt_or_inventory_spelled_in_another_case_refuses_row_seven(self):
        synthetic = Synthetic()
        first = synthetic.candidates[0].directory
        runner = self.cli()
        for side in ("receipt", "inventory"):
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp).resolve()
                root, sums = runner.layout(tmp, synthetic)
                path = root / first / si.RECEIPT_ENTRY if side == "receipt" else sums / f"{P1}.SHA256SUMS"
                path.rename(path.with_name("interim"))
                path.with_name("interim").rename(path.with_name(path.name.upper()))
                code, text = runner.project(tmp, root, sums)
                self.assertEqual(code, 2, (side, text))
                self.assertIn(f"{P1} row 7", text, side)
                self.assertFalse((tmp / "p.json").exists())

    # HIGH: a final record's pins chain to their addendum (custody_pins; verify-public is the lead's aid)
    def test_a_final_record_verifies_against_its_addendum(self):
        doc = final_record(Synthetic())
        self.assertEqual(si.record_problems(doc, final=True), [])
        self.assertEqual(self.public(doc, final_run_state(doc)), [])

    # MED: prints are read by label and clause, and every copy assertion counts
    def test_a_kit_digest_relabelled_queue_is_found(self):
        found = self.public(text=self.scoped(467, "kit sha `cfd03677\u2026ed65`", "queue sha `cfd03677\u2026ed65`"))
        self.assertTrue(any("l005-l006-a1.kit_sha256_printed: item 467: a form of this kit's digest is printed under "
                            "a label that is not a kit label" in p for p in found), found)

    def test_a_wrong_kit_labelled_digest_beside_a_true_one_is_found(self):
        found = self.public(text=self.scoped(457, "kit sha `cfd03677\u2026ed65` and frozen",
                                             "kit sha `00000000\u2026ffff` and frozen"))
        self.assertTrue(any("l001-l002-a1: the receipt line prints a kit-labelled digest that is not this kit's" in p
                            for p in found), found)

    def test_a_kit_named_label_with_another_kits_digest_is_found(self):
        found = self.public(text=self.scoped(456, "Leaf diff against f2-inst-01 (`651d1815",
                                             "Leaf diff against f2-inst-02 (`651d1815"))
        self.assertTrue(any("does not match the kit its label names" in p for p in found), found)

    def test_a_file_count_under_another_noun_is_found(self):
        found = self.public(text=self.scoped(467, "manifest 90 files", "archive 90 files"))
        self.assertTrue(any("l005-l006-a1: the copy line's manifest clause does not print exactly this file count" in p
                            for p in found), found)

    def test_two_copy_bullets_in_another_item_are_both_counted(self):
        items = si.run_state_items(self.run_state)
        line = next(l for l in items[411].split("\n") if l.startswith("- **Copy"))
        text = with_items(self.run_state, item_text(48399, 1799999999, "Synthetic duplicate copy", [line, line]))
        found = self.public(text=text)
        self.assertTrue(any("p1-a1.check_item: the copy bullets naming the span's cloud copy are in items "
                            "[411, 48399, 48399]" in p for p in found), found)

    # LOW: the piece-1 deviation is the module's, tied to RS473
    def test_the_piece1_deviation_cannot_be_reversed(self):
        doc = deepcopy(committed())
        doc["row7"]["piece1_hand_read"]["deviation"] = "Signed before later issues."
        with index_closed_at(RULED_INDEX_SHA256):
            self.assertTrue(any("piece1_hand_read" in p for p in si.record_problems(doc)))
        found = self.public(text=self.scoped(473, '"issued_epoch_s": 1795146711,', '"issued_epoch_s": 1795146712,'))
        self.assertTrue(any("piece1_hand_read: the signing item does not carry" in p for p in found), found)
        found = self.public(text=self.scoped(473, "the piece-1 signature is late", "the piece-1 signature is on time"))
        self.assertTrue(any("does not record the signature as late" in p for p in found), found)

    # HIGH: a row-7 file serves one role, and the sample is the ruled draw
    def test_one_opaque_file_for_every_slot_is_refused(self):
        doc = final_record(Synthetic())
        shared = {"path": "desk/one.json", "sha256": "b" * 64, "selector": None}
        for record in doc["row7"]["records"]:
            for role in si.ROW7_ROLES:
                if record[role] is not None:
                    record[role] = dict(shared)
        found = si.record_problems(doc, final=True)
        self.assertTrue(any("one file named for two roles" in p for p in found), found)

    def test_a_shared_files_selector_names_its_span(self):
        doc = final_record(Synthetic())
        for record in doc["row7"]["records"]:
            record["q1"] = {"path": "desk/q1-all.json", "sha256": "b" * 64,
                            "selector": {"field": "span_id", "equals": record["span_id"]}}
        refresh_review(doc)
        self.assertEqual(si.record_problems(doc, final=True), [])
        doc["row7"]["records"][1]["q1"]["selector"]["equals"] = P1
        self.assertTrue(si.record_problems(doc, final=True))

    def test_the_review_must_compare_row7s_desk_final(self):
        doc = final_record(Synthetic())
        doc["review_record"]["sources"][2]["desk_final_sha256"] = "d" * 64
        self.assertTrue(any("compared desk-final is not row 7's" in p for p in si.record_problems(doc, final=True)))

    def test_the_sample_is_the_ruled_draw(self):
        doc = final_record(Synthetic())
        doc["row7"]["sample"] = si.TODO_LEAD
        self.assertTrue(si.record_problems(doc, final=True))
        doc = final_record(Synthetic())
        doc["row7"]["sample"] = [row["attempt_id"] for row in doc["span_index"]]
        for record in doc["row7"]["records"]:
            if record["hand_table"] is None:
                record["hand_table"] = evidence(record["span_id"], "hand_table")
        refresh_review(doc)
        found = si.record_problems(doc, final=True)
        self.assertTrue(any("row7.sample: RL-232 section 2.1's sample" in p for p in found), found)
        self.assertTrue(any("a hand table for exactly the sampled spans" in p for p in found), found)

    # MED: second records carry provenance and their disposition, and a contradiction holds
    def test_contradicting_outer_lines_are_recorded_and_hold(self):
        doc = final_record(Synthetic())
        entry = doc["chain"][0]
        entry["outer_sha256_lines"] = ["0" * 64 + line[64:] for line in entry["outer_sha256_lines"]]
        found = si.record_problems(doc, final=True)
        self.assertTrue(any("witnesses.outer_sha256: recorded agrees" in p for p in found), found)
        self.assertTrue(any("witnesses.marker: recorded agrees" in p for p in found), found)   # its enc line too
        entry["witnesses"]["outer_sha256"]["disposition"] = "contradicts"
        entry["witnesses"]["marker"]["disposition"] = "contradicts"
        found = si.record_problems(doc, final=True)
        self.assertTrue(found and all("returns to the research lead" in p for p in found), found)
        doc["status"] = "draft"
        self.assertEqual(si.record_problems(doc), [])

    def test_unavailable_witnesses_need_a_source_and_are_not_agreement(self):
        doc = final_record(Synthetic())
        for entry in doc["chain"]:
            entry.update(marker_sha256=si.MISSING, marker_manifest_sha256=si.MISSING, marker_enc_sha256=si.MISSING,
                         outer_sha256_lines=si.MISSING, original_directory=si.GONE)
        found = si.record_problems(doc, final=True)
        self.assertTrue(any("recorded agrees, but the record's values make it unavailable" in p for p in found))
        for entry in doc["chain"]:
            entry["witnesses"] = {name: {"source": None, "disposition": "unavailable"} for name in si.WITNESSES}
        self.assertTrue(any("witnesses" in p for p in si.record_problems(doc, final=True)))
        for entry in doc["chain"]:
            entry["witnesses"] = {name: {"source": "RS655: none for f2-inst", "disposition": "unavailable"}
                                  for name in si.WITNESSES}
        self.assertEqual(si.record_problems(doc, final=True), [])

    def test_a_restored_directory_that_is_not_the_original_contradicts(self):
        doc = final_record(Synthetic())
        doc["chain"][3]["original_directory"] = doc["span_index"][3]["attempt_id"]
        found = si.record_problems(doc, final=True)
        self.assertTrue(any("chain[3].witnesses.original_directory: recorded agrees" in p for p in found), found)

    # LOW: malformed records return problems, never raise
    def test_malformed_final_records_do_not_raise(self):
        mutations = (
            lambda d: d["pins"]["spans"][0].update(span_id=[]),
            lambda d: d["pins"]["spans"][0].update(span_id={"a": 1}),
            lambda d: d["review_record"]["header"]["files_opened"].append({}),
            lambda d: d["review_record"]["header"].update(files_opened=[[]]),
            lambda d: d["review_record"]["header"]["files_opened"][0].update(path=[]),
            lambda d: d["review_record"]["header"].update(brief_sha256=[]),
            lambda d: d["review_record"]["receipts"][0]["F01"].update(files=[{}]),
            lambda d: d["pins"]["spans"][0]["files"][0].update(path="\ud800"),
            lambda d: d["review_record"].update(evidence=None),
            lambda d: d["review_record"]["spans"][0].update(receipt_directory=[]),
            lambda d: d["review_record"]["sources"][0].update(span_id={}),
            lambda d: d["row7"]["records"][0].update(span_id=[]),
            lambda d: d["row7"]["records"][0]["q1"].update(path=[]),
            lambda d: d["row7"]["records"][0]["q1"].update(selector=[]),
            lambda d: d["row7"].update(draw={"kind": "attestation", "item": []}),
            lambda d: d["chain"][0].update(witnesses=[]),
            lambda d: d["chain"][0]["witnesses"].update(marker=[]),
            lambda d: d["chain"][0].update(original_directory=[]),
            lambda d: d["chain"][0].update(outer_sha256_lines=[[], {}]),
        )
        for number, mutate in enumerate(mutations):
            doc = final_record(Synthetic())
            mutate(doc)
            self.assertTrue(si.record_problems(doc, final=True), number)


class TestGateRound2(unittest.TestCase):
    """The false accepts of the second RL-230 section 5 gate (Sol 6.2, seat gate-r2 on 1f1b43ad5), each now refused."""

    def setUp(self):
        self.run_state = RUN_STATE.read_text(encoding="utf-8")
        synthetic_index(self)

    def public(self, doc=None, text=None):
        return si.public_problems(doc if doc is not None else committed(), text if text is not None else self.run_state)

    def scoped(self, number, old, new, text=None):
        text = text if text is not None else self.run_state
        items = si.run_state_items(text)
        self.assertIn(old, items[number])
        return text.replace(items[number], items[number].replace(old, new, 1))

    def final(self, doc):
        return si.record_problems(doc, final=True)

    # HIGH 1: one file is one path
    def test_identical_bytes_under_two_paths_are_refused(self):
        doc = final_record(Synthetic())
        doc["row7"]["records"][3]["q1"]["sha256"] = doc["row7"]["records"][4]["q1"]["sha256"]
        refresh_review(doc)
        self.assertTrue(any("one sha256 named under two paths" in p for p in self.final(doc)))

    # HIGH 2: the draw replays from its seed
    def test_the_draw_replays_from_the_seed(self):
        rows = committed()["span_index"]
        sample = si.draw_sample(SEED, rows)
        self.assertEqual(sample, si.draw_sample(SEED, deepcopy(rows)))
        self.assertTrue({lost["attempt_id"] for lost in si.LOST} <= set(sample))
        self.assertEqual(len(sample), 5)
        kit_of = {row["attempt_id"]: row["kit_id"] for row in rows}
        self.assertEqual(sorted(kit_of[a] for a in sample), ["f2-inst-01", "f2-inst-02", "f2-inst-02", "f2-inst-03",
                                                             "f2-inst-03"])
        self.assertNotEqual({tuple(si.draw_sample(seed, rows)) for seed in range(40)}, {tuple(sample)})

    # MED 3: RUN_STATE's typed items validate
    def test_an_item_with_two_typed_headers_is_refused(self):
        items = si.run_state_items(self.run_state)
        block = items[461][items[461].index("```item"):]
        block = block[:block.index("```\n", 3) + 4]
        text = self.scoped(461, block, block + "\n" + block)
        found = self.public(text=text)
        self.assertTrue(any(p.startswith("RUN_STATE: its typed items do not validate") for p in found), found)

    # MED 4: contradictory prints
    def test_a_kit_named_versioned_label_with_another_kits_digest_is_found(self):
        text = self.scoped(449, "Kit `f2-inst-01.v1.1` sha256 `651d1815…6f2b`",
                           "Kit `f2-inst-01.v1.1` sha256 `cfd03677…ed65`")
        found = self.public(text=text)
        self.assertTrue(any("item 449: a kit-labelled form does not match the kit its label names" in p
                            for p in found), found)
        text = self.scoped(449, "Kit `f2-inst-01.v1.1` sha256 `651d1815…6f2b`",
                           "Kit `f2-stab-01.v1` sha256 `651d1815…6f2b`")
        self.assertTrue(any("under a label that names another kit" in p for p in self.public(text=text)))

    def test_another_campaign_on_the_receipt_line_is_found(self):
        found = self.public(text=self.scoped(479, "campaign f2-inst-03 and frozen", "campaign f2-inst-02 and frozen"))
        self.assertTrue(any("l007-l008-a1: the receipt line names a kit or campaign that is not this row's" in p
                            for p in found), found)

    def test_a_wrong_pin_on_the_issue_heading_is_found(self):
        found = self.public(text=self.scoped(406, "detached pin `2d347f721552fe03bdd19f113e7bad7a7c24908e`",
                                             "detached pin `2d347f721552fe03bdd19f113e7bad7a7c24908f`"))
        self.assertTrue(any("p1-a1.issue_item: the issue clause asserts a pin that is not this row's" in p
                            for p in found), found)

    def test_an_unquoted_copy_bullet_is_counted(self):
        items = si.run_state_items(self.run_state)
        line = next(l for l in items[411].split("\n") if l.startswith("- **Copy"))
        unquoted = line.replace("`JouleWise-offload/cq-f2-inst-p1-a1`", "JouleWise-offload/cq-f2-inst-p1-a1")
        self.assertNotEqual(unquoted, line)
        text = with_items(self.run_state, item_text(48399, 1799999999, "Synthetic duplicate copy", [unquoted]))
        found = self.public(text=text)
        self.assertTrue(any("p1-a1.check_item: the copy bullets naming the span's cloud copy are in items "
                            "[411, 48399]" in p for p in found), found)

    def test_the_unquoted_rs472_label_is_a_kit_label(self):
        line = "Check the kit sha256 " + committed()["span_index"][-1]["kit_sha256"] + " and the queue hashes"
        self.assertEqual(si._kit_label(line, line.index("2868")), "")

    # MED 5: the review header names the ruled seat, and files_opened is a typed list
    def test_the_seat_is_the_ruled_one_and_files_opened_is_typed(self):
        cases = {
            "a Gemini seat": lambda d: d["review_record"]["header"].update(seat_model="gemini-4-neon",
                                                                           seat_family="google"),
            "a Sol 6.1 seat": lambda d: d["review_record"]["header"].update(seat_model="gpt-6.1-sol"),
            "files opened as bare paths": lambda d: d["review_record"]["header"].update(files_opened=[
                f["path"] for f in d["review_record"]["header"]["files_opened"]]),
        }
        for name, mutate in cases.items():
            doc = final_record(Synthetic())
            mutate(doc)
            self.assertTrue(self.final(doc), name)

    # MED 6: a comparison that never ran is not agreement
    def test_a_marker_without_its_manifest_digest_is_not_agreement(self):
        doc = final_record(Synthetic())
        doc["chain"][0]["marker_manifest_sha256"] = si.MISSING
        found = self.final(doc)
        self.assertTrue(any("witnesses.marker: recorded agrees, but the record's values make it unavailable" in p
                            for p in found), found)
        doc["chain"][0]["witnesses"]["marker"] = {"source": "marker read at the close (test): no manifest field",
                                                  "disposition": "unavailable"}
        self.assertEqual(self.final(doc), [])
        doc["chain"][0]["marker_enc_sha256"] = "f" * 64          # the encrypted-archive comparison still runs
        self.assertTrue(any("witnesses.marker: recorded unavailable, but the record's values make it contradicts" in p
                            for p in self.final(doc)))

    # MED 7: malformed finals return problems
    def test_malformed_values_return_problems_and_fixed_entries_keep_their_types(self):
        cases = (
            lambda d: d["pins"]["spans"][0]["files"][1].update(path="legs/\ud800.json"),
            lambda d: d["sources"].update(deep=json.loads("[" * 5000 + "]" * 5000)),
            lambda d: d["row7"]["piece1_hand_read"].update(signed_issued_epoch_s=1795146711.0),
            lambda d: d["lost_positions"][0].update(remaining_in_cell=3.0),
            lambda d: d["lost_positions"][1]["cell"].update(nominal_prefill_tokens=256.0),
        )
        for number, mutate in enumerate(cases):
            doc = final_record(Synthetic())
            mutate(doc)
            self.assertTrue(self.final(doc), number)
        with self.assertRaises(si.Refused):
            si.load_record(b"[" * 100000 + b"]" * 100000)

    # LOW 8: an indexed entry that cannot be inspected refuses the census, not row 7
    def test_an_uninspectable_indexed_directory_refuses_the_census(self):
        synthetic = Synthetic()
        runner = TestCommandLine()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = runner.layout(tmp, synthetic)
            span = root / synthetic.candidates[0].directory
            span.chmod(0)
            try:
                if os.access(span, os.R_OK):
                    self.skipTest("running with privileges that read a mode-0 directory")
                code, text = runner.project(tmp, root, sums)
            finally:
                span.chmod(0o700)
            self.assertEqual(code, 2, text)
            self.assertTrue(text.startswith("REFUSED census: root entry"), text)
            self.assertNotIn(P1, text)
            self.assertFalse((tmp / "p.json").exists())

    # LOW 9: the piece-1 events are kept apart and each is checked
    def test_the_piece1_events_are_each_checked(self):
        piece = deepcopy(si.PIECE1_HAND_READ)
        rows = committed()["span_index"]
        self.assertEqual(si._piece1_record_problems(piece, rows), [])
        self.assertNotIn("f2-inst-03 ran or were issued", piece["deviation"])
        for change in (lambda p: p["issued_before"].update({"f2-inst-03": 474}),
                       lambda p: p["issued_before"].update({"f2-inst-02": 457}),
                       lambda p: p["first_issued_after"].update({"f2-inst-02": 456})):
            mutated = deepcopy(piece)
            change(mutated)
            self.assertTrue(si._piece1_record_problems(mutated, rows))
        found = self.public(text=self.scoped(465, "eligible at rank 2", "queued at rank 2"))
        self.assertTrue(any("item 465 does not make f2-inst-03 eligible" in p for p in found), found)
        found = self.public(text=self.scoped(465, '"issued_epoch_s": 1795126600,', '"issued_epoch_s": 1795146800,'))
        self.assertTrue(any("item 465 does not make f2-inst-03 eligible" in p for p in found), found)


class TestGateRound3(unittest.TestCase):
    """The false accepts of the third RL-230 section 5 gate (Sol 6.2, seat gate-r3 on eb793e879), each now refused."""

    def setUp(self):
        self.run_state = RUN_STATE.read_text(encoding="utf-8")
        synthetic_index(self)

    def public(self, doc=None, text=None, **kwargs):
        return si.public_problems(doc if doc is not None else committed(), text if text is not None else self.run_state,
                                  **kwargs)

    def scoped(self, number, old, new, text=None):
        text = text if text is not None else self.run_state
        items = si.run_state_items(text)
        self.assertIn(old, items[number])
        return text.replace(items[number], items[number].replace(old, new, 1))

    def final(self, doc):
        return si.record_problems(doc, final=True)

    # HIGH 1: each sampled hand table is compared with the desk-final, and a disagreement holds
    def test_every_sampled_hand_table_has_a_bound_comparison(self):
        doc = final_record(Synthetic())
        doc["review_record"]["hand_tables"] = []
        found = self.final(doc)
        self.assertTrue(any("one comparison per sampled hand table" in p for p in found), found)
        doc = final_record(Synthetic())
        doc["review_record"]["hand_tables"][1]["desk_final_sha256"] = doc["review_record"]["hand_tables"][0][
            "desk_final_sha256"]
        found = self.final(doc)
        self.assertTrue(any("1 comparison(s) not of that span's row-7 hand table and desk-final" in p for p in found),
                        found)
        doc = final_record(Synthetic())
        doc["review_record"]["hand_tables"][0]["agreement"] = "disagrees"
        self.assertTrue(any("a hand table disagrees" in p for p in self.final(doc)))
        doc["status"] = "draft"
        self.assertEqual(si.record_problems(doc), [])
        doc = final_record(Synthetic())
        del doc["review_record"]["hand_tables"]
        self.assertTrue(self.final(doc))

    # MED 3: each public assertion is read from the clause it describes
    def test_an_unquoted_wrong_pin_or_a_wrong_generic_kit_digest_on_the_issue_line_is_found(self):
        at = "span_index[8] cq-f2-inst-02-l005-l006-a1.issue_item"
        found = self.public(text=self.scoped(461, "seq 5, attempt 1.", "seq 5, attempt 1, pin 2d347f7aa."))
        self.assertTrue(any(p.startswith(at) and "asserts a pin that is not this row's" in p for p in found), found)
        found = self.public(text=self.scoped(461, "seq 5, attempt 1.", "seq 5, attempt 1, kit sha256 `deadbeef…0000`."))
        self.assertTrue(any(p.startswith(at) and "prints a kit digest that is not this row's kit's" in p
                            for p in found), found)
        found = self.public(text=self.scoped(461, "seq 5, attempt 1.", "seq 5, attempt 1, kit sha256 `cfd03677…ed65`."))
        self.assertFalse(any(p.startswith(at) and "kit digest that is not" in p for p in found), found)

    def test_a_whole_campaign_token_on_the_receipt_line_is_compared(self):
        at = "cq-f2-inst-03-l007-l008-a1: the receipt line names a kit or campaign that is not this row's"
        for new in ("campaign f2-inst-04 and frozen", "campaign f2-inst-03x and frozen", "campaign f2-stab-15 and frozen"):
            found = self.public(text=self.scoped(479, "campaign f2-inst-03 and frozen", new))
            self.assertTrue(any(at in p for p in found), (new, found))
        found = self.public(text=self.scoped(479, "frozen commit `2d347f721` asserted", "frozen commit 2d347f7aa asserted"))
        self.assertTrue(any("l007-l008-a1: the receipt line does not assert this pin" in p for p in found), found)

    def test_the_check_heading_and_receipt_subject_name_the_copy_bullets_span(self):
        at = "span_index[15] cq-f2-inst-03-l007-l008-a1"
        found = self.public(text=self.scoped(479, "f2-inst-03-l007-l008 CHECK", "f2-inst-03-l009-l010 CHECK"))
        self.assertIn(f"{at}: the Check item's heading does not check this span, and only it", found)
        found = self.public(text=self.scoped(479, "**f2-inst-03-l007-l008 (item 478) Check",
                                             "**f2-inst-03-l009-l010 (item 478) Check"))
        self.assertIn(f"{at}: the Check item's receipt line is not under the bullet that checks this span", found)
        found = self.public(text=self.scoped(411, "(item 406) CHECK", "(item 405) CHECK"))
        self.assertIn("span_index[0] cq-f2-inst-p1-a1: the Check item's heading does not check this span, and only it",
                      found)

    # MED 5: no agreement before both directory names exist
    def test_the_original_directory_cannot_agree_before_the_review(self):
        doc = final_record(Synthetic())
        doc["review_record"] = si.TODO_REVIEW_SEAT
        doc["status"] = "draft"
        doc["todo"] = [{"path": "$.review_record", "owner": si.TODO_REVIEW_SEAT, "what": "the seat's record"}]
        found = si.record_problems(doc)
        self.assertEqual(len([p for p in found if p.endswith("witnesses.original_directory: recorded agrees, but the "
                                                             "record's values make it unavailable")]), 18, found)
        for entry in doc["chain"]:
            entry["witnesses"]["original_directory"]["disposition"] = "unavailable"
        self.assertEqual(si.record_problems(doc), [])

    # LOW 6: the decoder's limits are explicit and hold for receipts
    def test_receipts_outside_the_decoder_limits_refuse_row_seven(self):
        for payload in (b"[" * 1500 + b"]" * 1500, b"[" * 17 + b"]" * 17, b'"\\ud800"', b"1e1000", b"-1e400"):
            synthetic = Synthetic()
            raw = encode(synthetic_receipt(synthetic.row(L005)))
            self.assertEqual(raw.count(b'"mock": true'), 1)
            synthetic.replace(L005, receipt_bytes=raw.replace(b'"mock": true', b'"mock": true, "unused": ' + payload))
            _, refusals = synthetic.project()
            self.assertEqual(rows_of(refusals, L005), [7], (payload[:20], refusals))
        synthetic = Synthetic()
        raw = encode(synthetic_receipt(synthetic.row(L005)))
        synthetic.replace(L005, receipt_bytes=raw.replace(b'"mock": true', b'"mock": true, "unused": '
                                                          + b"[" * 14 + b"]" * 14))
        self.assertEqual(synthetic.project()[1], [])
        for raw in (b"[" * 20000 + b"]" * 20000, b'{"a": "\\udfff"}', b'{"a": 1e999}', b'{"a": "[[[[", "b": 1}'):
            try:
                si.strict_json(raw, max_depth=3)
            except ValueError:
                self.assertNotEqual(raw, b'{"a": "[[[[", "b": 1}')
            else:
                self.assertEqual(raw, b'{"a": "[[[[", "b": 1}')     # brackets inside a string are not depth

    # LOW 7: a fitting directory that cannot be reopened refuses by its census ordinal
    def test_a_reopen_failure_carries_the_census_ordinal(self):
        synthetic = Synthetic()
        runner = TestCommandLine()
        real = si._directory
        seen = {}

        def flaky(path, dir_fd=None):
            if dir_fd is not None and path == synthetic.candidates[3].directory:
                seen[path] = seen.get(path, 0) + 1
                if seen[path] == 2:
                    raise PermissionError("injected")
            return real(path, dir_fd=dir_fd)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = runner.layout(tmp, synthetic)
            total = len(os.listdir(root))
            ordinal = sorted(os.listdir(root)).index(synthetic.candidates[3].directory) + 1
            with mock.patch.object(si, "_directory", flaky):
                code, text = runner.project(tmp, root, sums)
            self.assertEqual(code, 2, text)
            self.assertTrue(text.startswith(f"REFUSED census: root entry {ordinal} of {total} cannot be opened after "
                                            "its census (PermissionError)"), text)
            self.assertNotIn(synthetic.candidates[3].directory, text)
            self.assertFalse((tmp / "p.json").exists())

    # LOW 8: the checkout-only parser is imported only where RUN_STATE is read
    def test_the_module_loads_without_the_scripts_package(self):
        tree = ast.parse(Path(si.__file__).read_text(encoding="utf-8"))
        top = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        self.assertFalse(any(isinstance(node, ast.ImportFrom) and (node.module or "").startswith("scripts")
                             for node in top))
        with mock.patch.dict(sys.modules, {"scripts": None, "scripts.run_state_items": None}), \
                index_closed_at(RULED_INDEX_SHA256):
            with self.assertRaises(si.Refused):
                si.typed_state(self.run_state)
            runner = TestCommandLine()
            code, text = runner.run_main("verify-public", str(RECORD), "--run-state", str(RUN_STATE))
            self.assertEqual(code, 2, text)
            self.assertIn("runs only from a repository checkout", text)
            code, text = runner.run_main("validate", str(RECORD))
            self.assertEqual(code, 0, text)


class TestRL232(unittest.TestCase):
    """RL-232 (research lead, 2026-12-02), the narrowed spec: the index closed by hash (section 1.2), the three header
    pins (section 1.1 item 1), the draw at seed 230 (section 2.1), row 6's one window (2.2), row 7's line count (2.3),
    what a final record refuses (section 3 item 5), and gate round 4's crash and outer.sha256 fixes (section 3 item
    1). No real receipt, inventory or row-7 file is opened."""

    def validate_file(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"
            path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            return TestCommandLine().run_main("validate", str(path))

    # Section 1.2: validate refuses an index whose canonical sha256 is not RL-232's
    def test_the_index_is_closed_by_rl232s_hash(self):
        self.assertEqual(si.INDEX_SHA256, RULED_INDEX_SHA256)
        self.assertEqual(si.canonical_sha256(committed()["span_index"]), RULED_INDEX_SHA256)
        changes = {
            "a printed form dropped": lambda rows: rows[0]["kit_sha256_printed"].pop(),
            "another printed window": lambda rows: rows[5].update(batch_window_check_printed="02:00-02:36"),
            "another file count": lambda rows: rows[0].update(offload_manifest_files_printed=125),
            "another Check epoch": lambda rows: rows[0]["check_item"].update(
                issued_epoch_s=rows[0]["check_item"]["issued_epoch_s"] + 1),
        }
        for name, change in changes.items():
            doc = committed()
            change(doc["span_index"])
            self.assertEqual(si.index_problems(doc["span_index"]), [], name)       # still a well-formed index
            self.assertTrue(any("closes by hash" in p for p in si.record_problems(doc)), name)
            code, text = self.validate_file(doc)
            self.assertEqual(code, 2, (name, text))
            self.assertIn("closes by hash", text)

    # Section 2.1: draw_sample at seed 230 gives the five RL-232 lists, and the record names exactly those
    def test_draw_sample_at_230_gives_rl232s_five(self):
        rows = committed()["span_index"]
        self.assertEqual(si.draw_sample(230, rows), RULED_SAMPLE)
        required = {lost["attempt_id"] for lost in si.LOST}       # the procedure, recomputed here
        chosen = set(required)
        for kit in si.KITS:
            pool = [row["attempt_id"] for row in rows if row["kit_id"] == kit and row["attempt_id"] not in required]
            chosen.add(min(pool, key=lambda attempt: hashlib.sha256(
                f"lm-inst-01.row7-draw.v1|230|{attempt}".encode("utf-8")).hexdigest()))
        self.assertEqual([row["attempt_id"] for row in rows if row["attempt_id"] in chosen], RULED_SAMPLE)

    def test_another_seed_or_sample_refuses(self):
        rows = committed()["span_index"]
        other = next(seed for seed in range(231, 400) if si.draw_sample(seed, rows) != RULED_SAMPLE)
        draft = committed()
        draft["row7"].update(seed=230, sample=list(RULED_SAMPLE))
        draft["todo"] = [entry for entry in draft["todo"] if entry["path"] not in ("$.row7.seed", "$.row7.sample")]
        self.assertEqual(si.record_problems(draft), [])
        cases = (("another seed", 231, RULED_SAMPLE), ("the seed as a float", 230.0, RULED_SAMPLE),
                 ("the seed as text", "230", RULED_SAMPLE), ("the seed as a boolean", True, RULED_SAMPLE),
                 ("another seed's sample", 230, si.draw_sample(other, rows)),
                 ("another seed and its own sample", other, si.draw_sample(other, rows)),
                 ("four of the five", 230, RULED_SAMPLE[:4]), ("the five out of order", 230, RULED_SAMPLE[::-1]),
                 ("every span", 230, [row["attempt_id"] for row in rows]))
        for name, seed, sample in cases:
            doc = deepcopy(draft)
            doc["row7"].update(seed=seed, sample=list(sample))
            found = si.record_problems(doc)
            self.assertTrue(any(p.startswith(("row7.seed:", "row7.sample:")) for p in found), (name, found))
        with index_closed_at(SYNTHETIC_INDEX_SHA256):
            doc = final_record(Synthetic())
            self.assertEqual(si.record_problems(doc, final=True), [])
            doc["row7"]["seed"] = other
            self.assertTrue(any(p.startswith("row7.seed:") for p in si.record_problems(doc, final=True)))

    # Section 2.2: row 6 refuses another window, two windows and none; the named spans pass on 13:14-13:15 only
    def test_row_six_refuses_another_window_two_windows_and_none(self):
        printed = Synthetic().row(L005)["batch_window_check_printed"]
        self.assertEqual(printed, "02:00-02:35")
        cases = (("another window", ["04:17-04:59"]), ("the named spans' window", [si.ARG_NAMED]),
                 ("the printed window twice", [printed, printed]), ("a second window", [printed, "04:17-04:59"]),
                 ("no window", []))
        for name, windows in cases:
            synthetic = Synthetic()
            synthetic.replace(L005, receipt=synthetic_receipt(synthetic.row(L005), batch_windows=windows))
            projection, refusals = synthetic.project()
            self.assertIsNone(projection, name)
            self.assertEqual(rows_of(refusals, L005), [6], (name, refusals))
            self.assertNotIn("04:17", json.dumps(refusals), name)

    def test_the_two_named_spans_pass_on_their_printed_window_only(self):
        named = committed()["arg_named_spans"]
        projection, refusals = Synthetic().project()
        self.assertEqual(refusals, [])
        self.assertEqual({s["span_id"]: s["batch_windows"] for s in projection["spans"] if s["span_id"] in named},
                         {span: [si.ARG_NAMED] for span in named})
        for span in named:
            synthetic = Synthetic()
            synthetic.replace(span, receipt=synthetic_receipt(synthetic.row(span), batch_windows=["02:00-02:35"]))
            _, refusals = synthetic.project()
            self.assertEqual(rows_of(refusals, span), [6], refusals)

    # Section 2.3: row 7 refuses a wrong line count with both digests right, by span and row, printing no count
    def test_a_wrong_line_count_refuses_row_seven_through_the_command_line(self):
        synthetic = Synthetic()
        receipt = synthetic.candidates[synthetic.position(L005)].receipt_bytes
        synthetic.replace(L005, sums=sums_for(receipt, 89, seed=L005))
        runner = TestCommandLine()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            root, sums = runner.layout(tmp, synthetic)
            with index_closed_at(si.canonical_sha256(synthetic.doc["span_index"])):
                code, text = runner.run_main("project", str(tmp / "record.json"), "--manifest", str(MANIFEST),
                                             "--root", str(root), "--sums", str(sums), "--out", str(tmp / "p.json"))
            self.assertFalse((tmp / "p.json").exists())
        self.assertEqual(code, 2, text)
        self.assertIn(f"{L005} row 7: the offload manifest's line count is not the file count the Check printed",
                      text)
        self.assertEqual(text.count(" row "), 1, text)
        self.assertNotIn("89", text)

    # Section 1.1 item 1: the brief, sandbox-profile and output pins
    def test_the_three_pins_may_wait_for_the_seat_in_a_draft_only(self):
        synthetic_index(self)
        doc = final_record(Synthetic())
        doc["status"] = "draft"
        for name in si.SEAT_PINS:
            doc["review_record"]["header"][name] = si.TODO_REVIEW_SEAT
        doc["todo"] = [{"path": f"$.review_record.header.{name}", "owner": si.TODO_REVIEW_SEAT,
                        "what": "synthetic (test)"} for name in si.SEAT_PINS]
        self.assertEqual(si.record_problems(doc), [])
        doc["status"] = "final"
        found = si.record_problems(doc, final=True)
        self.assertTrue(any(p.startswith("review_record.header: pin_list_sha256; brief_sha256") for p in found), found)
        self.assertTrue(any("carries no TODO token" in p for p in found), found)
        doc["status"] = "draft"
        doc["review_record"]["header"]["output_sha256"] = "A" * 64
        doc["todo"] = doc["todo"][:2]
        self.assertTrue(any(p.startswith("review_record.header:") for p in si.record_problems(doc)))

    # Section 3 item 5: a final record refuses on any TODO, any hold, a missing pin of the three, a seat other than
    # Sol 6.2, a changed index or a hand table off the sample
    def test_a_final_record_refuses_each_case_of_section_3_item_5(self):
        synthetic_index(self)
        self.assertEqual(si.record_problems(final_record(Synthetic()), final=True), [])

        def todo(path, owner, change):
            def mutate(doc):
                change(doc)
                doc["todo"] = [{"path": path, "owner": owner, "what": "synthetic (test)"}]
            return mutate

        def off_sample(doc):
            record = next(r for r in doc["row7"]["records"] if r["span_id"] not in SAMPLE)
            record["hand_table"] = evidence(record["span_id"], "hand_table")
            refresh_review(doc)

        def header(**changes):
            return lambda doc: doc["review_record"]["header"].update(**changes)

        cases = {
            "a TODO pin": todo("$.review_record.header.sandbox_sha256", si.TODO_REVIEW_SEAT,
                               header(sandbox_sha256=si.TODO_REVIEW_SEAT)),
            "a TODO chain value": todo("$.chain[*].marker_sha256", si.TODO_MAGISTRATE,
                                       lambda doc: doc["chain"][0].update(marker_sha256=si.TODO_MAGISTRATE)),
            "a TODO seed": todo("$.row7.seed", si.TODO_LEAD, lambda doc: doc["row7"].update(seed=si.TODO_LEAD)),
            "a TODO review": todo("$.review_record", si.TODO_REVIEW_SEAT,
                                  lambda doc: doc.update(review_record=si.TODO_REVIEW_SEAT)),
            "a failed row": lambda doc: doc["review_record"]["spans"][4]["rows"].update({"7": "fail"}),
            "an inadmissible receipt": lambda doc: doc["review_record"]["receipts"][3].update(verdict="inadmissible"),
            "differing verdicts": lambda doc: doc["review_record"]["sources"][1].update(seat_verdict="inadmissible"),
            "a disagreeing hand table": lambda doc: doc["review_record"]["hand_tables"][2].update(
                agreement="disagrees"),
            "a contradicting second record": lambda doc: (
                doc["chain"][1].update(marker_manifest_sha256="0" * 64),
                doc["chain"][1]["witnesses"]["marker"].update(disposition="contradicts")),
            "an Opus seat": header(seat_model="claude-opus-5-5", seat_family="anthropic"),
            "a Mythos seat": header(seat_model="claude-mythos-5-2", seat_family="anthropic"),
            "a Sol 6.1 seat": header(seat_model="gpt-6.1-sol"),
            "a Gemini seat": header(seat_model="gemini-4-neon", seat_family="google"),
            "a changed index": lambda doc: doc["span_index"][5].update(batch_window_check_printed="02:00-02:36"),
            "a hand table off the sample": off_sample,
        }
        for name in si.SEAT_PINS:
            cases[f"no {name}"] = lambda doc, name=name: doc["review_record"]["header"].pop(name)
            cases[f"{name} null"] = header(**{name: None})
            cases[f"{name} short"] = header(**{name: "a" * 63})
            cases[f"{name} uppercase"] = header(**{name: "A" * 64})
        for name, mutate in cases.items():
            doc = final_record(Synthetic())
            mutate(doc)
            self.assertTrue(si.record_problems(doc, final=True), name)
            code, text = self.validate_file(doc)
            self.assertEqual(code, 2, (name, text))

    # Section 3 item 1: gate round 4's crashes (a null desk-final, an unbounded writer line) and outer.sha256's form
    def test_a_null_desk_final_or_a_long_writer_line_does_not_raise(self):
        synthetic_index(self)
        for role in ("desk_final", "q1"):
            doc = final_record(Synthetic())
            next(r for r in doc["row7"]["records"] if r["hand_table"] is not None)[role] = None
            found = si.record_problems(doc, final=True)                 # a TypeError at round 4
            self.assertTrue(any(p.startswith("row7.records:") for p in found), (role, found))
            code, text = self.validate_file(doc)
            self.assertEqual(code, 2, text)
            self.assertTrue(text.startswith("REFUSED row7.records:"), text)
        doc = final_record(Synthetic())
        doc["review_record"]["receipts"][2]["F03"]["writer"] = "scripts/cadence_legs_runner.py:" + "9" * 5000
        # A ValueError at round 4. The line is no longer read as a number: its truth is the reader's (RL-232 1.1).
        self.assertEqual(si.record_problems(doc, final=True), [])
        doc["review_record"]["receipts"][2]["F03"].update(classes=["absent"], files=[])    # the removed members
        self.assertTrue(any(p.startswith("review_record.receipts:") for p in si.record_problems(doc, final=True)))

    def test_outer_lines_as_rs347s_recipe_writes_them_are_compared_by_name(self):
        synthetic_index(self)
        stage = "/synthetic/stage"
        doc = final_record(Synthetic())
        for entry in doc["chain"]:
            plan = entry["attempt_id"]
            entry["outer_sha256_lines"] = [f"{'e' * 64}  {stage}/{plan}/{plan}.tgz.enc",
                                           f"{entry['sums_sha256']}  {stage}/{plan}/{plan}.SHA256SUMS"]
        self.assertEqual(si.record_problems(doc, final=True), [])
        lines = doc["chain"][0]["outer_sha256_lines"]
        lines[1] = "0" * 64 + lines[1][64:]                     # the named line still binds its digest
        found = si.record_problems(doc, final=True)
        self.assertTrue(any("chain[0].witnesses.outer_sha256: recorded agrees" in p for p in found), found)
        for names in ((f"{stage}/{P1}.tgz.enc", f"{stage}/{P1}.SHA256SUMS.bak"),
                      (f"{stage}/{P1}.tgz.enc/", f"{stage}/{P1}.SHA256SUMS"),
                      (f"{stage}/{P1}.SHA256SUMS", f"{stage}/{P1}.SHA256SUMS"),
                      (f"{P1}.tgz.enc/x", f"{P1}.SHA256SUMS")):
            doc = final_record(Synthetic())
            sums = doc["chain"][0]["sums_sha256"]
            doc["chain"][0]["outer_sha256_lines"] = [f"{'e' * 64}  {names[0]}", f"{sums}  {names[1]}"]
            found = si.record_problems(doc, final=True)
            self.assertTrue(any(p.startswith("chain[0].outer_sha256_lines: one line for <plan>.SHA256SUMS")
                                for p in found), (names, found))



class TestGateRound5(unittest.TestCase):
    """Sol gate round 5 (2026-12-03): the command's own input and output paths are opened without following a
    symlink, and an output path that is not a regular file refuses with exit 2 instead of raising. Synthetic only."""

    def setUp(self):
        self.cli = TestCommandLine()
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root, self.sums = self.cli.layout(self.tmp, Synthetic())

    def project(self, manifest=None, out=None):
        with index_closed_at(SYNTHETIC_INDEX_SHA256):
            return self.cli.run_main("project", str(self.tmp / "record.json"), "--manifest", str(manifest or MANIFEST),
                                     "--root", str(self.root), "--sums", str(self.sums),
                                     "--out", str(out or self.tmp / "p.json"))

    def test_a_manifest_symlink_refuses(self):
        link = self.tmp / "manifest-link.json"
        link.symlink_to(MANIFEST)
        code, text = self.project(manifest=link)
        self.assertEqual(code, 2, text)
        self.assertIn("REFUSED an input file cannot be read", text)
        self.assertFalse((self.tmp / "p.json").exists())

    def test_an_output_symlink_refuses_and_leaves_its_target_untouched(self):
        sentinel = self.tmp / "sentinel.txt"
        sentinel.write_text("keep\n")
        link = self.tmp / "out-link.json"
        link.symlink_to(sentinel)
        code, text = self.project(out=link)
        self.assertEqual(code, 2, text)
        self.assertIn("REFUSED the output path", text)
        self.assertEqual(sentinel.read_text(), "keep\n")

    def test_an_output_directory_refuses_without_raising(self):
        directory = self.tmp / "out-dir"
        directory.mkdir()
        code, text = self.project(out=directory)
        self.assertEqual(code, 2, text)
        self.assertIn("REFUSED the output path", text)

    def test_a_symlinked_parent_refuses_for_the_manifest_and_the_output(self):
        real = self.tmp / "real"
        real.mkdir()
        (real / "manifest.json").write_bytes(MANIFEST.read_bytes())
        sentinel = real / "p.json"
        sentinel.write_text("keep\n")
        hop = self.tmp / "hop"
        hop.symlink_to(real, target_is_directory=True)
        code, text = self.project(manifest=hop / "manifest.json")
        self.assertEqual(code, 2, text)
        self.assertIn("REFUSED an input file cannot be read", text)
        code, text = self.project(out=hop / "p.json")
        self.assertEqual(code, 2, text)
        self.assertIn("REFUSED the output path", text)
        self.assertEqual(sentinel.read_text(), "keep\n")

    def test_an_existing_regular_output_is_replaced(self):
        out = self.tmp / "p.json"
        out.write_text("x" * 100000)
        code, text = self.project(out=out)
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(out.read_text())["counts"], {"spans": 18, "legs": 36})


def different_last_character(text):
    return text[:-1] + ("0" if text[-1] != "0" else "1")


class TestManifestBinding(unittest.TestCase):
    def setUp(self):
        self.attempt = "cq-f2-inst-02-l001-l002-a1"
        self.enc = hashlib.sha256(b"synthetic archive").hexdigest()
        self.manifest = {"kits": []}
        self.candidates = []
        rows, chain = [], []
        signed_epoch = si.PIECE1_HAND_READ["signed_issued_epoch_s"]
        for kit, first_issue in zip(si.KITS, (447, 456, 474), strict=True):
            kit_digest = hashlib.sha256(f"synthetic {kit}".encode()).hexdigest()
            self.manifest["kits"].append({"kit_id": kit, "sha256": kit_digest})
            boundaries = (1, 4, 5, 7, 9, 11, 13) if kit == si.KITS[0] else (1, 3, 5, 7, 9, 11, 13)
            for number, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
                legs = [f"L{leg:03d}" for leg in range(start, end)]
                attempt = si.expected_attempt_id(kit, legs)
                issue = first_issue + 2 * number
                issue, check = (406, 411) if attempt == si.PIECE1 else (issue, issue + 1)
                epoch = signed_epoch + (issue - 473) * 100
                receipt = json.dumps({"kit": {"campaign_id": kit, "sha256": kit_digest,
                                              "frozen_commit": si.FROZEN_PIN},
                                      "roster": legs, "legs": [{"leg_id": leg} for leg in legs],
                                      "started": {"epoch_s": epoch + 1}, "batch_windows": ["02:00-02:01"]}).encode()
                pin = {"path": si.RECEIPT_ENTRY, "sha256": hashlib.sha256(receipt).hexdigest(), "size": len(receipt)}
                span = {"span_id": attempt, "runner_commit": si.FROZEN_PIN, "close_item": check, "check_item": check,
                        "files": [pin]}
                sums = custody_pins.offload_manifest_bytes(span)
                digest = hashlib.sha256(sums).hexdigest()
                printed = f"{digest[:8]}…{digest[-4:]}"
                entry = dict.fromkeys(si.CHAIN_KEYS, si.TODO_MAGISTRATE) | {"attempt_id": attempt}
                if attempt == self.attempt:
                    printed = different_last_character(printed)
                    self.position = len(rows)
                    self.exception = {"attempt_id": attempt, "check_item": check, "printed": printed,
                                      "sums_sha256": digest, "enc_printed": f"{self.enc[:8]}…{self.enc[-4:]}",
                                      "ruling": "synthetic ruling"}
                    self.span = span | {"offload_manifest_sha256": digest}
                    entry.update(sums_sha256=digest, sums_line_count=1, marker_sha256="a" * 64,
                                 marker_manifest_sha256=digest, marker_enc_sha256=self.enc,
                                 outer_sha256_lines=[f"{self.enc}  /synthetic/{attempt}.tgz.enc",
                                                     f"{digest}  {attempt}.SHA256SUMS"])
                rows.append({"attempt_id": attempt, "kit_id": kit, "kit_sha256": kit_digest,
                             "kit_sha256_printed": [{"item": issue, "text": kit_digest}],
                             "frozen_pin": si.FROZEN_PIN, "legs": legs,
                             "issue_item": {"number": issue, "issued_epoch_s": epoch},
                             "check_item": {"number": check, "issued_epoch_s": epoch + 100},
                             "offload_manifest_files_printed": 1, "offload_manifest_sha256_printed": printed,
                             "batch_window_check_printed": "02:00-02:01"})
                chain.append(entry)
                self.candidates.append(si.Candidate(attempt, receipt, sums))
        self.doc = {"schema": si.SCHEMA, "look_id": si.LOOK_ID, "status": "draft", "rulings": ["synthetic ruling"],
                    "sources": {"source": "synthetic"}, "span_index": rows, "arg_named_spans": [], "chain": chain,
                    "pins": {"schema": custody_pins.SCHEMA, "spans": [self.span]},
                    "row7": {"rule": "synthetic rule", "required_spans": [entry["attempt_id"] for entry in si.LOST],
                             "seed": si.TODO_LEAD, "sample": si.TODO_LEAD, "records": si.TODO_LEAD,
                             "piece1_hand_read": deepcopy(si.PIECE1_HAND_READ)},
                    "lost_positions": deepcopy(list(si.LOST)), "review_record": si.TODO_REVIEW_SEAT}
        self.doc["todo"] = [{"path": path, "owner": token, "what": "synthetic placeholder"}
                            for path, token in sorted(si._todo_owner(self.doc))]
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.record = Path(folder) / "record.json"

    def validate(self, doc):
        self.record.write_text(json.dumps(doc), encoding="utf-8")
        output = io.StringIO()
        with mock.patch.object(si, "INDEX_SHA256", si.canonical_sha256(doc["span_index"])), redirect_stdout(output):
            code = si.main(["validate", str(self.record)])
        return code, output.getvalue()

    def assert_misprint_refused(self, doc, exceptions):
        with mock.patch.object(si, "MISPRINT_BOUND", exceptions):
            code, output = self.validate(doc)
            self.assertEqual(code, 2, output)
            self.assertIn(f"chain[{self.position}].sums_sha256: differs from the Check's printed digest", output)
            self.assertIn("pins.spans[0]: its offload manifest does not match the Check's printed digest",
                          si._pins_problems(doc, doc["span_index"], final=False))
            projection, refusals = si.project(doc, self.manifest, self.candidates)
            self.assertIsNone(projection)
            self.assertEqual(refusals, [{
                "span": self.attempt, "row": 7,
                "shape": "the offload manifest's sha256 differs from the Check's printed digest",
            }])

    def test_ruled_synthetic_misprint_passes_validate_pins_and_row_seven(self):
        with mock.patch.object(si, "MISPRINT_BOUND", (self.exception,)):
            code, output = self.validate(self.doc)
            self.assertEqual(code, 0, output)
            self.assertEqual(si._pins_problems(self.doc, self.doc["span_index"], final=False), [])
            projection, refusals = si.project(self.doc, self.manifest, self.candidates)
            self.assertEqual(refusals, [])
            self.assertEqual(projection["spans"][self.position]["rows"]["7"], "pass")

    def test_tampering_refuses_with_the_existing_printed_digest_messages(self):
        original = self.doc["chain"][self.position]
        outer_enc, outer_sums = original["outer_sha256_lines"]
        digest = original["sums_sha256"]
        other_digest = different_last_character(digest[:9]) + digest[9:]
        other_enc = different_last_character(self.enc)
        changed_prefix = ("0" if self.enc[0] != "0" else "1") + self.enc[1:]
        cases = (
            ("pinned digest", {}, {}, {"sums_sha256": other_digest}),
            ("chain digest", {}, {"sums_sha256": other_digest}, {}),
            ("marker manifest missing", {}, {"marker_manifest_sha256": si.MISSING}, {}),
            ("marker manifest different", {}, {"marker_manifest_sha256": other_digest}, {}),
            ("archive print different", {}, {"marker_enc_sha256": other_enc}, {}),
            ("archive missing", {}, {"marker_enc_sha256": si.MISSING}, {}),
            ("archive not in marker", {}, {"marker_enc_sha256": si.NOT_IN_MARKER}, {}),
            ("outer missing", {}, {"outer_sha256_lines": si.MISSING}, {}),
            ("outer manifest different", {}, {"outer_sha256_lines": [outer_enc, other_digest + outer_sums[64:]]}, {}),
            ("outer archive different", {}, {"outer_sha256_lines": [other_enc + outer_enc[64:], outer_sums]}, {}),
            ("outer archive under a different name", {}, {"outer_sha256_lines": [outer_enc + ".other", outer_sums]}, {}),
            ("outer third line", {}, {"outer_sha256_lines": [outer_enc, outer_sums, outer_sums]}, {}),
            ("outer object", {}, {"outer_sha256_lines": {outer_enc: None, outer_sums: None}}, {}),
            ("exception for another row", {}, {}, {"attempt_id": self.doc["span_index"][0]["attempt_id"]}),
            ("row printed form different", {"offload_manifest_sha256_printed": self.exception["printed"][:-1]}, {}, {}),
            ("row Check item different", {"check_item": self.doc["span_index"][self.position]["check_item"]
                                          | {"number": self.exception["check_item"] + 50}}, {}, {}),
            # A changed archive digest in both records still has to match both ends of the close-day print.
            ("archive suffix and outer agree", {}, {"marker_enc_sha256": other_enc,
                                                    "outer_sha256_lines": [other_enc + outer_enc[64:], outer_sums]}, {}),
            ("archive prefix and outer agree", {}, {"marker_enc_sha256": changed_prefix,
                                                    "outer_sha256_lines": [changed_prefix + outer_enc[64:], outer_sums]}, {}),
        )
        for name, row_changes, chain_changes, exception_changes in cases:
            with self.subTest(change=name):
                doc = deepcopy(self.doc)
                doc["span_index"][self.position].update(row_changes)
                doc["chain"][self.position].update(chain_changes)
                self.assert_misprint_refused(doc, (self.exception | exception_changes,))

    def test_marker_and_outer_archive_must_equal_each_other_even_when_both_match_the_print(self):
        outer_enc, outer_sums = self.doc["chain"][self.position]["outer_sha256_lines"]
        other_enc = different_last_character(self.enc[:21]) + self.enc[21:]
        self.assertTrue(si.printed_matches(self.exception["enc_printed"], self.enc))
        self.assertTrue(si.printed_matches(self.exception["enc_printed"], other_enc))
        for changed, changes in (
                ("marker", {"marker_enc_sha256": other_enc}),
                ("outer", {"outer_sha256_lines": [other_enc + outer_enc[64:], outer_sums]})):
            with self.subTest(changed=changed):
                doc = deepcopy(self.doc)
                doc["chain"][self.position].update(changes)
                self.assert_misprint_refused(doc, (self.exception,))

    def test_row_identity_and_archive_print_must_match_the_same_exception(self):
        other = self.doc["span_index"][0]
        other_enc = hashlib.sha256(b"another synthetic archive").hexdigest()
        own_entry = self.exception | {"enc_printed": f"{other_enc[:8]}…{other_enc[-4:]}"}
        other_entry = self.exception | {"attempt_id": other["attempt_id"], "check_item": other["check_item"]["number"],
                                        "printed": other["offload_manifest_sha256_printed"], "sums_sha256": "f" * 64}
        for entries in ((own_entry, other_entry), (other_entry, own_entry)):
            with self.subTest(first=entries[0]["attempt_id"]):
                self.assert_misprint_refused(self.doc, entries)

    def test_chain_attempt_cannot_supply_the_outer_basenames(self):
        doc = deepcopy(self.doc)
        other = doc["span_index"][0]["attempt_id"]
        digest = self.exception["sums_sha256"]
        doc["chain"][self.position].update(attempt_id=other, outer_sha256_lines=[f"{self.enc}  {other}.tgz.enc",
                                                                               f"{digest}  {other}.SHA256SUMS"])
        self.assert_misprint_refused(doc, (self.exception,))

    def test_outer_lines_require_exact_basenames_and_complete_line_format(self):
        outer_enc, outer_sums = self.doc["chain"][self.position]["outer_sha256_lines"]
        for case, lines in (
                ("basename prefix", [f"{self.enc}  /synthetic/x{self.attempt}.tgz.enc",
                                     f"{self.exception['sums_sha256']}  x{self.attempt}.SHA256SUMS"]),
                ("binary mode", [f"{self.enc} *{self.attempt}.tgz.enc", outer_sums]),
                ("tab", [f"{self.enc}\t{self.attempt}.tgz.enc", outer_sums]),
                ("trailing newline", [outer_enc + "\n", outer_sums])):
            with self.subTest(case=case):
                doc = deepcopy(self.doc)
                doc["chain"][self.position]["outer_sha256_lines"] = lines
                self.assert_misprint_refused(doc, (self.exception,))

    def test_uppercase_archive_digest_in_marker_and_outer_is_refused(self):
        doc = deepcopy(self.doc)
        outer_enc, outer_sums = doc["chain"][self.position]["outer_sha256_lines"]
        enc = self.enc.upper()
        doc["chain"][self.position].update(marker_enc_sha256=enc, outer_sha256_lines=[enc + outer_enc[64:], outer_sums])
        self.assert_misprint_refused(doc, (self.exception,))

    def test_absent_or_malformed_chain_entry_refuses_without_raising(self):
        row = self.doc["span_index"][self.position]
        with mock.patch.object(si, "MISPRINT_BOUND", (self.exception,)):
            for chain_entry in (None, [], si.TODO_MAGISTRATE):
                with self.subTest(chain_entry=chain_entry):
                    self.assertFalse(si.manifest_bound(row, self.exception["sums_sha256"], chain_entry))


class TestRuledMisprints(unittest.TestCase):
    def test_printed_matches_still_refuses_both_real_pairs(self):
        for entry in si.MISPRINT_BOUND:
            with self.subTest(attempt=entry["attempt_id"]):
                self.assertFalse(si.printed_matches(entry["printed"], entry["sums_sha256"]))

    def test_exactly_the_two_draft_rows_are_listed(self):
        rows = [COMMITTED["span_index"][index] for index in (9, 15)]
        self.assertEqual([(e["attempt_id"], e["check_item"], e["printed"]) for e in si.MISPRINT_BOUND],
                         [(r["attempt_id"], r["check_item"]["number"], r["offload_manifest_sha256_printed"]) for r in rows])
        run_state = RUN_STATE.read_text(encoding="utf-8")
        for entry in si.MISPRINT_BOUND:
            with self.subTest(item=entry["check_item"]):
                check = custody_pins.run_state_item(run_state, entry["check_item"])
                self.assertIn(f"enc sha256 `{entry['enc_printed']}`", check or "")

    def test_full_inventory_pins_match_their_public_chain_entries(self):
        item = custody_pins.run_state_item(RUN_STATE.read_text(encoding="utf-8"), 741)
        self.assertIsNotNone(item)
        for entry in si.MISPRINT_BOUND:
            attempt = entry["attempt_id"]
            with self.subTest(attempt=attempt):
                digests = re.findall(
                    rf"(?m)^  - chain\[\d+\] `{re.escape(attempt)}`: printed `[^`]+`; "
                    r"SHA256SUMS sha256 `([0-9a-f]{64})`",
                    item,
                )
                self.assertEqual(digests, [entry["sums_sha256"]])


if __name__ == "__main__":
    unittest.main()
