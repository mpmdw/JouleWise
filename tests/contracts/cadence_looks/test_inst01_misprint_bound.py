"""RL-249 draft coverage using synthetic records and public Check prints only."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from joulewise.cadence_looks import custody_pins, inst01_span_index as si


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
        folder = self.enterContext(TemporaryDirectory())
        self.record = Path(folder) / "record.json"

    def validate(self, doc):
        self.record.write_text(json.dumps(doc), encoding="utf-8")
        output = io.StringIO()
        with patch.object(si, "INDEX_SHA256", si.canonical_sha256(doc["span_index"])), redirect_stdout(output):
            code = si.main(["validate", str(self.record)])
        return code, output.getvalue()

    def test_ruled_synthetic_misprint_passes_validate_pins_and_row_seven(self):
        with patch.object(si, "MISPRINT_BOUND", (self.exception,)):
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
            with self.subTest(change=name), patch.object(si, "MISPRINT_BOUND", (self.exception | exception_changes,)):
                doc = deepcopy(self.doc)
                doc["span_index"][self.position].update(row_changes)
                doc["chain"][self.position].update(chain_changes)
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


class TestRuledMisprints(unittest.TestCase):
    def test_printed_matches_still_refuses_both_real_pairs(self):
        for entry in si.MISPRINT_BOUND:
            with self.subTest(attempt=entry["attempt_id"]):
                self.assertFalse(si.printed_matches(entry["printed"], entry["sums_sha256"]))

    def test_exactly_the_two_draft_rows_are_listed(self):
        # Draft span_index[9] and span_index[15], cross-checked with the public Checks and their archive prints.
        self.assertEqual([(e["attempt_id"], e["check_item"], e["printed"], e["enc_printed"]) for e in si.MISPRINT_BOUND],
                         [("cq-f2-inst-02-l007-l008-a1", 469, "b6506ac9…e026", "d149507d…0f9f"),
                          ("cq-f2-inst-03-l007-l008-a1", 479, "ad362205…7c97", "aabea6df…04a4")])
