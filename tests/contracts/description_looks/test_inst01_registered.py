"""The registered route of lm-inst-01 on invented books (fix round 1 of PR #986, under RL-230).

What the look's own ledger layout demands and the frozen suite's synthetic layout cannot show: the lead's typed span
index and its seven-row match (RL-230 section 1.3), the audited freeze-2 reader behind one function and the five
values stage 1 commits (section 2.2), the mandatory RL-194 pins, a Check item's labelled offload-manifest field,
operational roles decided before any open, the row-7 sample and the cold pass's lists (section 6.3, RL-190
sections 3.1 and 3.5), the one-way ledger row, and what main's lm-ctl-01 reader makes of this ledger.

Every record, digest, item number and stamp here is invented. Nothing reads a custody root.
"""
from __future__ import annotations

import json
import linecache
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock

from joulewise.cadence_looks import description as reader
from joulewise.cadence_looks import description_freeze2 as freeze2
from joulewise.cadence_looks import description_prints as prints
from joulewise.cadence_looks import description_spans as spans
from joulewise.cadence_looks import description_worker as worker
from joulewise.cadence_looks.custody_pins import SCHEMA as PIN_SCHEMA, offload_manifest_bytes_sha256

from . import frozen_suite
from . import test_inst01_builder as builder

frozen = frozen_suite.frozen_module("test_desc_looks_acceptance")
rl190 = frozen_suite.frozen_module("test_desc_looks_rl190")
ROOT, INST = frozen_suite.ROOT, "lm-inst-01"
ISSUED = 1_800_000_000
STAMP = "-20261117T003858Z"
SAMPLED = "f2-inst-02/L001"


def attempt_of(key):
    kit_id, leg_id = key.split("/")
    return f"cq-{kit_id}-{leg_id.lower()}-a1"


class IndexedWorld(frozen.World):
    """The frozen World as the registered look takes its inputs: a span's directory is its issued attempt ID, its
    receipt carries no span_id, no per-span issue projection exists, row-7 desk records exist for the named sample
    only, every file of a span's offload is pinned and an invented Check item names the offload manifest in its
    labelled field, and the manifest pins the lead's span index and the one input record."""
    PINS = "inputs/lm-inst-01.pins.json"
    INDEX = "inputs/lm-inst-01.span-index.json"
    RECORD = "inputs/lm-inst-01.input-record.json"
    SAMPLE = (SAMPLED,)
    stamped = ()
    edit_receipt = staticmethod(lambda world, key, receipt: None)
    edit_refs = staticmethod(lambda world, refs: None)
    edit_pins = staticmethod(lambda world, document: None)
    edit_index = staticmethod(lambda world, document: None)
    edit_manifest = staticmethod(lambda world, manifest: None)
    edit_cold = staticmethod(lambda world, cold: None)
    printed = staticmethod(lambda digest: f"{digest[:8]}…{digest[-5:]}")
    check_text = staticmethod(lambda span, printed: f"round-trip ok; enc sha256 `{'e' * 8}…{'e' * 4}`, "
                              f"manifest sha256 `{printed}`; done")

    def __init__(self, *args, **options):
        self.spans = {}
        super().__init__(*args, **options)

    def leg(self, kit, pos, *rest):
        refs = super().leg(kit, pos, *rest)
        key = refs["key"]
        kit_id, leg_id = key.split("/")
        attempt = attempt_of(key)
        directory = attempt + (STAMP if key in self.stamped else "")
        old = (self.repo / refs["receipt"]).parent
        new = old.with_name(directory)
        old.rename(new)
        receipt = frozen.read(new / "runner_receipt.json")
        del receipt["span_id"]
        receipt.update(started_epoch_s=ISSUED + 60, batch_windows=["13:14-13:15"])
        type(self).edit_receipt(self, key, receipt)
        frozen.put(new / "runner_receipt.json", receipt)
        (new / "issue.json").unlink()
        del refs["issue"]
        for role in reader.DESK_RECORDS:
            if key in self.SAMPLE:
                frozen.put(new / f"{role}.json", dict(frozen.read(new / f"{role}.json"), span_id=attempt))
            else:
                (new / f"{role}.json").unlink()
                del refs[role]
        for role in set(refs) - {"key"}:
            refs[role] = refs[role].replace(f"ops/{old.name}/", f"ops/{directory}/")
        type(self).edit_refs(self, refs)
        doc, _, plan, disposition = self.records[key]
        self.records[key] = (doc, receipt, plan, disposition)
        self.spans[key] = (attempt, directory)
        target = self.copy / directory
        (target / "legs").mkdir(parents=True)
        (self.copy / key).rename(target / "legs" / leg_id)
        for name in ("runner_receipt.json", f"legs/{leg_id}/leg_record.json"):
            frozen.put(target / name, (new / name).read_bytes())
        if not any((self.copy / kit_id).iterdir()):
            (self.copy / kit_id).rmdir()
        return refs

    def named(self, name, rel, doc):
        if name == "roster":
            self.register()
        if name == "cold":
            doc = dict(doc, ruling="RL-900002", bindings={
                "manifest_sha256": doc["manifest_sha256"],
                "input_record_sha256": frozen.sha((self.repo / self.RECORD).read_bytes())})
            type(self).edit_cold(self, doc)
        return super().named(name, rel, doc)

    def register(self):
        pins = []
        for number, folder in enumerate(sorted(self.copy.iterdir()), start=1):
            receipt = frozen.read(folder / "runner_receipt.json")
            files = [{"path": path.relative_to(folder).as_posix(), "sha256": frozen.sha(path.read_bytes()),
                      "size": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()]
            span = {"span_id": folder.name, "runner_commit": receipt["runner_pin"], "close_item": 2 * number - 1,
                    "check_item": 2 * number, "files": files}
            span["offload_manifest_sha256"] = offload_manifest_bytes_sha256(span)
            pins.append(span)
        document = {"schema": PIN_SCHEMA, "spans": pins}
        type(self).edit_pins(self, document)
        rows, checks = [], []
        for span in document["spans"]:
            printed = type(self).printed(span["offload_manifest_sha256"])
            checks.append(f"{span['check_item']}. **Invented Check of {span['span_id']}.** "
                          f"{type(self).check_text(span, printed)}\n\n"
                          f"{span['close_item']}. **Invented close of {span['span_id']}.**\n")
            receipt = frozen.read(self.copy / span["span_id"] / "runner_receipt.json")
            rows.append({"attempt_id": span["span_id"].removesuffix(STAMP), "kit_id": receipt["kit_id"],
                         "kit_sha256": receipt["kit_sha256"], "frozen_pin": receipt["runner_pin"],
                         "leg_ids": receipt["legs"],
                         "issue_item": {"number": 1000 + span["check_item"], "issued_epoch_s": ISSUED},
                         "check_item": {"number": span["check_item"], "issued_epoch_s": ISSUED + 10_000},
                         "offload_manifest_digest": printed})
        index = {"schema": spans.INDEX_SCHEMA, "look_id": INST, "spans": rows}
        type(self).edit_index(self, index)
        self.index_document = index
        written = {self.PINS: frozen.wire(document), self.INDEX: frozen.wire(index),
                   self.RECORD: frozen.wire({"schema": "invented.input-record", "spans": len(rows)})}
        for name, payload in written.items():
            frozen.put(self.repo / name, payload)
        state = self.repo / "RUN_STATE.md"
        state.write_bytes(state.read_bytes() + "\n".join(reversed(checks)).encode())
        manifest = frozen.read(self.man)
        manifest["inputs"] = {
            "pins": {"path": self.PINS, "sha256": frozen.sha(written[self.PINS])},
            "span_index": {"path": self.INDEX, "sha256": frozen.sha(written[self.INDEX])},
            "record": {"path": self.RECORD, "sha256": frozen.sha(written[self.RECORD])},
            "row7_sample": [self.spans[key][0] for key in self.SAMPLE]}
        manifest["freeze2"]["coefficients_sha256"] = self.freeze["freeze2_sha256"]
        manifest["outputs"]["counts"] = ["n_legs", reader.INTERVAL_LEDGER_COUNT]
        schema = reader.PIN_PATHS["manifest_schema"]
        frozen.put(self.repo / schema, (ROOT / schema).read_bytes())
        manifest["code_pins"]["manifest_schema"]["sha256"] = frozen.sha((ROOT / schema).read_bytes())
        type(self).edit_manifest(self, manifest)
        frozen.put(self.man, manifest)
        self.reg = self.book.seal("invented final registration: pins, span index, input record")


def indexed(base, **seams):
    kind = type("Indexed", (IndexedWorld,), {name: staticmethod(seam) if callable(seam) else seam
                                              for name, seam in seams.items()})
    return kind(base / "world", INST)


def native_path(name):
    if name.startswith("manifests/"):
        return f"{reader.CAMPAIGN}/looks/{Path(name).stem}.manifest.json"
    return f"{reader.CAMPAIGN}/{name}" if name.startswith("kits/") else name


def registered(base, *, ledger_edit=None, **seams):
    """An IndexedWorld projected onto the look's own layout: the ledger under docs/process/cadence/looks, the
    manifest and kits under the audit evidence path, and an ``origin`` whose main is this book's."""
    w = indexed(base, **seams)
    root = base / "main"
    book = builder.MainBook(root)

    def project(commit):
        names = subprocess.check_output(["git", "-C", str(w.repo), "ls-tree", "-rz", "--name-only", commit])
        for name in filter(None, names.decode().split("\0")):
            if name != "LOOKS.json":
                frozen.put(root / native_path(name), (w.repo / name).read_bytes())
    project(w.receipts)
    receipts = book.seal("invented native receipts")
    project(w.reg)
    frozen.put(root / "REGISTRATION", b"invented final registration\n")
    registration = book.seal("invented native final registration")
    project(w.book.head)
    for name in ("authority/copy.json", "roster.json"):
        frozen.put(root / name, dict(frozen.read(root / name), receipt_commit=receipts))
    (root / "public" / INST).mkdir(parents=True)
    row = dict(w.row, manifest_path=native_path(w.row["manifest_path"]), registration_commit=registration,
               input_hashes={native_path(name): frozen.sha((root / native_path(name)).read_bytes())
                             for name in w.row["input_hashes"]})
    ledger = {"schema": reader.LEDGER_SCHEMA, "looks": [row]}
    if ledger_edit:
        ledger_edit(ledger)
    path = root / reader.CONTROL / "LOOKS.json"
    frozen.put(path, ledger)
    book.seal("invented native admission")
    with (book.git / "config").open("ab") as config:
        config.write(f'[remote "origin"]\n\turl = {root}\n'.encode())
    return SimpleNamespace(world=w, base=w.base, repo=root, book=book, row=row, ledger=path, look=INST,
                           copy=w.copy, private=w.private, public=root / "public" / INST / "PUBLIC.json",
                           stage=root / reader.CONTROL / "stage1" / f"{INST}.json",
                           evidence=root / reader.CONTROL / "stage1" / f"{INST}.evidence.json")


def gates(repo, stage="stage1"):
    snapshot = reader.Snapshot(repo, INST, stage)
    document, qualified = reader.census(snapshot)
    sources = reader.verify_gates(snapshot, qualified)
    return snapshot, document, qualified, sources


def bind(n, *, event=False, evidence=True, **changes):
    """What the lead commits after stage 1: the artifact (and its evidence record), then the row that names it."""
    artifact = n.book.seal("invented: stage one and its evidence")
    row = dict(n.row, status="stage1_committed", stage1_path=n.stage.relative_to(n.repo).as_posix(),
               stage1_sha256=frozen.sha(n.stage.read_bytes()), stage1_commit=artifact)
    if evidence:
        row["stage1_evidence_sha256"] = frozen.sha(n.evidence.read_bytes())
    row.update(changes)
    ledger = {"schema": reader.LEDGER_SCHEMA, "looks": [row]}
    if event:
        ledger["events"] = [{"kind": "stage1", "look_id": INST, "stage1_sha256": row["stage1_sha256"],
                             "n_legs": frozen.read(n.stage)["counts"]["n_legs"], "manifest_sha256": row["sha256"]}]
        if isinstance(event, dict):
            ledger["events"][0].update(event)
    frozen.put(n.ledger, ledger)
    n.row = row
    return n.book.seal("invented: bind stage one")


def stage1_committed(n):
    snapshot, document, _, _ = gates(n.repo)
    worker._commit_stage1(snapshot, document)
    return snapshot, document


class SpanIndex(builder.Scratch):
    """RL-230 section 1.3 and register row 1: the span ID is the issued attempt ID, from one pinned index, under
    the seven rows, once on the closed roster; a refusal names the span and the failed row."""

    def test_every_span_takes_its_id_from_the_index_and_stage1_records_issued_item(self):
        w = indexed(self.base, stamped=("f2-inst-03/L002",))
        snapshot, document, qualified, _ = gates(w.repo)
        self.assertIsNotNone(snapshot.span_index)
        self.assertEqual(document["counts"], {"n_legs": len(w.good)})
        for key, (attempt, _) in w.spans.items():
            self.assertEqual(document["positions"][key]["span_id"], attempt)
            self.assertEqual(document["positions"][key]["attempt"], 1)
        self.assertEqual(set(snapshot.provenance), {attempt for attempt, _ in w.spans.values()})
        for attempt, record in snapshot.provenance.items():
            self.assertEqual(record["span_id_source"], "issued_item")
            self.assertEqual(record["batch_windows"], ["13:14-13:15"])        # recorded, never judged (row 6)
            self.assertEqual(record["row7_sample"], attempt == attempt_of(SAMPLED))
        # The stamped directory is the attempt ID, a hyphen and one UTC stamp: still that attempt's span.
        self.assertTrue(snapshot.provenance[attempt_of("f2-inst-03/L002")]["receipt"].startswith(
            f"ops/{attempt_of('f2-inst-03/L002')}{STAMP}/"))
        builder.Schemas.check(self, "stage1_schema", document)

    def test_the_index_file_fits_its_committed_schema(self):
        w = indexed(self.base)
        schema = json.loads((ROOT / "docs/process/cadence/looks/lm-inst-01.span-index.schema.json").read_bytes())
        self.assertEqual(builder.schema_errors(w.index_document, schema, schema["$defs"]), [])
        self.assertTrue(builder.schema_errors(dict(w.index_document, extra=1), schema, schema["$defs"]))
        try:
            from jsonschema.validators import validator_for
        except ImportError:
            return
        self.assertTrue(validator_for(schema)(schema).is_valid(w.index_document))

    def refused(self, pattern, **seams):
        with tempfile.TemporaryDirectory() as base:
            w = indexed(Path(base).resolve(), **seams)
            with self.assertRaisesRegex(reader.Refusal, pattern):
                gates(w.repo)

    def test_register_row_1_refusals_name_the_span_and_the_row(self):
        target = attempt_of(SAMPLED)

        def row(document):
            return next(item for item in document["spans"] if item["attempt_id"] == target)

        other = "f2-inst-03/L002"

        def drop_row(world, document):
            document["spans"].remove(next(item for item in document["spans"]
                                          if item["attempt_id"] == attempt_of(other)))

        def second_row(world, document):
            document["spans"].append(dict(row(document)))

        def other_leg(world, document):
            row(document)["leg_ids"] = ["L002"]

        def other_kit(world, key, receipt):
            if key == SAMPLED:
                receipt["kit_id"] = "f2-inst-03"

        def issued_kit(world, document):          # the index still says what was issued
            row(document)["kit_id"] = "f2-inst-02"

        def kit_digest(world, document):
            row(document)["kit_sha256"] = "7" * 64

        def pin(world, document):
            row(document)["frozen_pin"] = "9" * 40

        def early(world, key, receipt):
            if key == SAMPLED:
                receipt["started_epoch_s"] = ISSUED - 1

        def late(world, key, receipt):
            if key == SAMPLED:
                receipt["started_epoch_s"] = ISSUED + 10_001

        def no_windows(world, key, receipt):
            if key == SAMPLED:
                del receipt["batch_windows"]

        def check_number(world, document):
            row(document)["check_item"]["number"] += 100

        def printed_digit(world, document):
            printed = row(document)["offload_manifest_digest"]
            row(document)["offload_manifest_digest"] = ("0" if printed[0] != "0" else "1") + printed[1:]

        def own_span_id(world, key, receipt):
            if key == SAMPLED:
                receipt["span_id"] = "another-span"
        cases = {
            "missing row": (rf"{other}: the roster leg has no span index row", {"edit_index": drop_row}),
            "two rows for one attempt": (rf"{target}: two span index rows", {"edit_index": second_row}),
            "a roster that differs in a leg": (rf"{SAMPLED}: the roster leg has no span index row",
                                               {"edit_index": other_leg}),
            "another kit": (rf"{target}: .*row 2 \(kit\)", {"edit_receipt": other_kit, "edit_index": issued_kit}),
            "a wrong kit digest": (rf"{target}: .*row 3 \(kit sha256\)", {"edit_index": kit_digest}),
            "a wrong pin": (rf"{target}: .*row 4 \(frozen pin\)", {"edit_index": pin}),
            "started before the issue": (rf"{target}: .*row 6 \(time\)", {"edit_receipt": early}),
            "started after the Check": (rf"{target}: .*row 6 \(time\)", {"edit_receipt": late}),
            "no batch_windows": (rf"{target}: .*row 6 \(time\): batch_windows", {"edit_receipt": no_windows}),
            "another Check item": (rf"{target}: .*row 7", {"edit_index": check_number}),
            "a broken manifest-digest chain": (rf"{target}: .*row 7 .*printed character", {"edit_index": printed_digit}),
            "a receipt with another span_id": (rf"{target}: the receipt carries another span ID", {"edit_receipt": own_span_id}),
        }
        for label, (pattern, seams) in cases.items():
            with self.subTest(label):
                self.refused(pattern, **seams)

    def test_a_roster_out_of_order_refuses_at_row_5(self):
        index = spans.SpanIndex(frozen.wire({"schema": spans.INDEX_SCHEMA, "look_id": INST, "spans": [{
            "attempt_id": "cq-f2-inst-02-l003-l004-a1", "kit_id": "f2-inst-02", "kit_sha256": "a" * 64,
            "frozen_pin": "b" * 40, "leg_ids": ["L003", "L004"],
            "issue_item": {"number": 5, "issued_epoch_s": 10}, "check_item": {"number": 9, "issued_epoch_s": 90},
            "offload_manifest_digest": "c" * 64}]}))
        row = index.for_directory("cq-f2-inst-02-l003-l004-a1")
        receipt = {"kit_id": "f2-inst-02", "kit_sha256": "a" * 64, "runner_pin": "b" * 40, "legs": ["L003", "L004"],
                   "started_epoch_s": 50, "batch_windows": []}
        proof = ("d" * 64, "c" * 64, 9, "c" * 64)
        match = dict(directory="cq-f2-inst-02-l003-l004-a1", kit_sha256="a" * 64, kit_pin="b" * 40,
                     receipt_sha256="d" * 64, pinned=proof)
        self.assertEqual(spans.match_span(row, receipt=receipt, **match), ("cq-f2-inst-02-l003-l004-a1", 1))
        with self.assertRaisesRegex(reader.Refusal, r"cq-f2-inst-02-l003-l004-a1: .*row 5 \(leg IDs in order\)"):
            spans.match_span(row, receipt=dict(receipt, legs=["L004", "L003"]), **match)
        with self.assertRaisesRegex(reader.Refusal, r"row 7 .*offload manifest lists"):
            spans.match_span(row, receipt=receipt, **dict(match, receipt_sha256="e" * 64))
        with self.assertRaisesRegex(reader.Refusal, r"row 7 .*pins no inputs"):
            spans.match_span(row, receipt=receipt, **dict(match, pinned=None))
        with self.assertRaisesRegex(reader.Refusal, r"row 1 .*0 index rows fit"):
            index.for_directory("cq-f2-inst-02-l003-l004-a1-yesterday")

    def test_index_rows_are_typed_and_closed(self):
        good = {"attempt_id": "cq-f2-inst-p1-a1", "kit_id": "f2-inst-01", "kit_sha256": "a" * 64,
                "frozen_pin": "b" * 40, "leg_ids": ["L001", "L002", "L003"],
                "issue_item": {"number": 406, "issued_epoch_s": 10}, "check_item": {"number": 411, "issued_epoch_s": 90},
                "offload_manifest_digest": "1068c24b…9d64"}

        def load(*rows, **document):
            return spans.SpanIndex(frozen.wire({"schema": spans.INDEX_SCHEMA, "look_id": INST, "spans": list(rows),
                                                **document}))
        self.assertEqual(set(load(good).rows), {"cq-f2-inst-p1-a1"})
        for label, row in (("prose attempt", dict(good, attempt_id="f2-inst-p1")),
                           ("short digest", dict(good, kit_sha256="a" * 12)),
                           ("short pin", dict(good, frozen_pin="2d347f721")),
                           ("a gap in the legs", dict(good, leg_ids=["L001", "L003"])),
                           ("legs out of kit order", dict(good, leg_ids=["L002", "L001"])),
                           ("Check before issue", dict(good, check_item={"number": 411, "issued_epoch_s": 5})),
                           ("untyped item", dict(good, issue_item=406)),
                           ("prose digest", dict(good, offload_manifest_digest="see the Check")),
                           ("an extra member", dict(good, note="x"))):
            with self.subTest(label), self.assertRaises(reader.Refusal):
                load(row)
        with self.assertRaises(reader.Refusal):
            load()
        with self.assertRaisesRegex(reader.Refusal, "in two span index rows"):
            load(good, dict(good, attempt_id="cq-f2-inst-01-l003-a1", leg_ids=["L003"]))

    def test_an_index_other_than_the_pinned_one_refuses(self):
        def other_bytes(world, manifest):
            manifest["inputs"]["span_index"]["sha256"] = "5" * 64
        w = indexed(self.base, edit_manifest=other_bytes)
        with self.assertRaisesRegex(reader.Refusal, "span_index differs from the sha256 the manifest pins"):
            reader.Snapshot(w.repo, INST, "stage1")

    def test_an_index_row_with_no_receipt_and_a_receipt_with_no_row_refuse(self):
        def extra(world, document):
            document["spans"].append(dict(document["spans"][0], attempt_id="cq-f2-inst-03-l009-a1",
                                          kit_id="f2-inst-03", leg_ids=["L009"]))
        self.refused(r"cq-f2-inst-03-l009-a1: span index row has no receipt", edit_index=extra)


class LabelledCheck(builder.Scratch):
    """Gate M4, RL-194 condition 2 and RL-230 section 1.3 row 7: only the Check item's labelled offload-manifest
    field binds a span's pins."""

    def test_the_labelled_field_is_read_full_or_abbreviated(self):
        digest = "1068c24b" + "0" * 52 + "9d64"
        for text, printed in ((f"enc sha256 `00e4d273…c024`, manifest sha256 `1068c24b…9d64`; iCloud", "1068c24b…9d64"),
                              (f"offload manifest sha256 {digest}", digest),
                              ("manifest sha256 1068c24b...9d64.", "1068c24b...9d64")):
            with self.subTest(text=text):
                self.assertEqual(spans.check_item_digest(text), printed)
                self.assertTrue(spans.printed_matches(printed, digest))
        self.assertFalse(spans.printed_matches("1068c24b…9d65", digest))
        for text in ("receipt sha256 `1068c24b…9d64`", "manifest 90 files; enc sha256 `00e4d273…c024`",
                     "manifest sha256 `1068c24b…9d64` and manifest sha256 `2068c24b…9d64`"):
            with self.subTest(text=text), self.assertRaises(reader.Refusal):
                spans.check_item_digest(text)

    def test_the_right_digest_elsewhere_in_the_item_does_not_bind(self):
        # The gate's probe: the Check prints the right digest as some other field, and a conflicting digest in
        # the labelled field. main's helper finds the digest "anywhere in the item"; this look does not.
        def conflicting(span, printed):
            return (f"receipt sha256 `{span['offload_manifest_sha256']}`, "
                    f"manifest sha256 `{'f' * 8}…{'f' * 5}`")
        from joulewise.cadence_looks.custody_pins import check_chain_problems
        w = indexed(self.base, check_text=conflicting)
        pins = json.loads((w.repo / IndexedWorld.PINS).read_bytes())
        self.assertEqual(check_chain_problems(pins, (w.repo / "RUN_STATE.md").read_text()), [])
        with self.assertRaisesRegex(reader.Refusal, r"labelled `manifest sha256` field"):
            reader.Snapshot(w.repo, INST, "stage1")

    def test_an_unlabelled_digest_does_not_bind(self):
        w = indexed(self.base, check_text=lambda span, printed: f"sha256 `{span['offload_manifest_sha256']}`")
        with self.assertRaisesRegex(reader.Refusal, r"0 labelled digests"):
            reader.Snapshot(w.repo, INST, "stage1")


class RegisteredRoute(builder.Scratch):
    """Gates H3 and H7: on the look's own ledger layout nothing starts without the pins, the span index, the input
    record, the row-7 sample, freeze 2's coefficient digest and RL-194b's public count."""

    def test_stage1_gates_pass_and_the_evidence_record_carries_the_five_values(self):
        n = registered(self.base)
        snapshot, document = stage1_committed(n)
        self.assertTrue(snapshot.native)
        self.assertEqual(n.stage.read_bytes(), reader.canonical(document))
        evidence = json.loads(n.evidence.read_bytes())
        self.assertEqual(n.evidence.read_bytes(), reader.canonical(evidence))
        self.assertEqual(set(evidence["freeze2"]), set(freeze2.EVIDENCE))
        self.assertEqual(evidence["freeze2"]["coefficients_sha256"], n.world.freeze["freeze2_sha256"])
        self.assertEqual(evidence["freeze2"]["main_commit"], snapshot.book.head)
        self.assertEqual(evidence["stage1_sha256"], frozen.sha(n.stage.read_bytes()))
        self.assertEqual(evidence["span_index_sha256"], frozen.sha((n.repo / IndexedWorld.INDEX).read_bytes()))
        self.assertEqual(evidence["input_record_sha256"], frozen.sha((n.repo / IndexedWorld.RECORD).read_bytes()))
        self.assertEqual({record["span_id_source"] for record in evidence["spans"].values()}, {"issued_item"})
        schema = json.loads((ROOT / "docs/process/cadence/looks/lm-inst-01.stage1-evidence.schema.json").read_bytes())
        self.assertEqual(builder.schema_errors(evidence, schema, schema.get("$defs", {})), [])
        try:
            from jsonschema.validators import validator_for
        except ImportError:
            return
        self.assertTrue(validator_for(schema)(schema).is_valid(evidence))

    def test_an_unpinned_or_half_bound_registered_manifest_passes_no_gate(self):
        # Six frozen cases (test_v2_native_inst_*) construct a Snapshot and a census on this layout from a
        # manifest with no inputs, so the refusal is at the gates: before stage 1 is written, before the
        # reservation, and before any scoring path is returned.
        def without(*names):
            def edit(world, manifest):
                for name in names:
                    section, _, member = name.partition(".")
                    if member:
                        del manifest[section][member]
                    else:
                        del manifest[section]
                if "inputs" in names:
                    manifest["outputs"]["counts"] = ["n_legs"]
            return edit
        cases = {"no span index": (without("inputs.span_index", "inputs.row7_sample"), "must pin its inputs"),
                 "no input record": (without("inputs.record"), "must pin its inputs"),
                 "no row-7 sample": (without("inputs.row7_sample"), "must pin its inputs"),
                 "no coefficient digest": (without("freeze2.coefficients_sha256"), "coefficient digest")}
        for label, (edit, pattern) in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                n = registered(Path(base).resolve(), edit_manifest=edit)
                with self.assertRaisesRegex(reader.Refusal, pattern):
                    reader.Snapshot(n.repo, INST, "stage1").require_registered_bindings()
                with self.assertRaises(reader.Refusal):
                    gates(n.repo)
                code, out, err, events = frozen.invoke(n, "stage1")
                self.assertEqual((code, out), (2, b""), err)
                self.assertFalse(n.stage.exists() or n.evidence.exists() or n.private.exists())

    def test_a_registered_manifest_with_no_pins_at_all_passes_no_gate(self):
        # Gate H3. The frozen World's own manifest, receipts and roster, on the look's ledger layout.
        w = builder.world(self.base)
        root = self.base / "main"
        book = builder.MainBook(root)
        names = subprocess.check_output(["git", "-C", str(w.repo), "ls-tree", "-rz", "--name-only", w.book.head])
        for name in filter(None, names.decode().split("\0")):
            if name != "LOOKS.json":
                frozen.put(root / native_path(name), (w.repo / name).read_bytes())
        registration = book.seal("invented native registration")
        frozen.put(root / "note", b"invented receipts\n")
        receipts = book.seal("invented native receipts")
        for name in ("authority/copy.json", "roster.json"):
            frozen.put(root / name, dict(frozen.read(root / name), receipt_commit=receipts))
        (root / "public" / INST).mkdir(parents=True)
        row = dict(w.row, manifest_path=native_path(w.row["manifest_path"]), registration_commit=registration,
                   input_hashes={native_path(name): frozen.sha((root / native_path(name)).read_bytes())
                                 for name in w.row["input_hashes"]})
        frozen.put(root / reader.CONTROL / "LOOKS.json", {"schema": reader.LEDGER_SCHEMA, "looks": [row]})
        book.seal("invented native admission")
        snapshot = reader.Snapshot(root, INST, "stage1")
        self.assertTrue(snapshot.native)
        self.assertIsNone(snapshot.input_files)
        _, qualified = reader.census(snapshot)                       # the frozen native cases get this far
        with self.assertRaisesRegex(reader.Refusal, "must pin its inputs"):
            reader.verify_gates(snapshot, qualified)

    def test_a_manifest_that_pins_inputs_must_declare_the_public_count(self):
        def one_count(world, manifest):
            manifest["outputs"]["counts"] = ["n_legs"]
        n = registered(self.base, edit_manifest=one_count)
        with self.assertRaisesRegex(reader.Refusal, "final manifest validator refused"):
            reader.Snapshot(n.repo, INST, "stage1")

    def test_a_pending_code_pin_refuses(self):
        def pending(world, manifest):
            manifest["code_pins"]["reader"]["sha256"] = "PENDING:CODE"
        n = registered(self.base, edit_manifest=pending)
        with self.assertRaisesRegex(reader.Refusal, "wrong manifest pin"):
            reader.Snapshot(n.repo, INST, "stage1")

    def test_the_cli_runs_stage1_and_stage2_reaches_its_reservation(self):
        n = registered(self.base)
        with rl190.device(boundary=True):
            code, out, err, events = frozen.invoke(n, "stage1")
        self.assertEqual((code, out, err), (0, b"", b""))
        self.assertFalse([event for event in events if event[0] in ("open", "reservation_attempt")], events)
        self.assertTrue(n.stage.is_file() and n.evidence.is_file())
        bind(n, event=True)
        with rl190.device(boundary=True):
            code, out, err, events = frozen.invoke(n, "stage2")
        self.assertEqual((code, out), (2, b""), err)
        self.assertEqual([event[0] for event in events if event[0] in ("open", "reservation_attempt")],
                         ["reservation_attempt"], (events, err))

    def test_the_cli_publishes_the_public_record_with_the_mismatch_count(self):
        n = registered(self.base)
        self.assertEqual(frozen.invoke(n, "stage1")[:3], (0, b"", b""))
        commit = bind(n)
        code, out, err, _ = frozen.invoke(n, "stage2")
        self.assertEqual((code, out, err), (0, b"", b""))
        document = frozen.read(n.stage)
        self.assertEqual(frozen.read(n.public), {
            "look_id": INST, "manifest_sha256": n.row["sha256"], "commit": commit,
            "stage1_sha256": n.row["stage1_sha256"], "n_legs": document["counts"]["n_legs"],
            reader.INTERVAL_LEDGER_COUNT: 0})
        self.assertEqual({path.name for path in (n.private / "RESTRICTED").iterdir()}, set(reader.CUSTODY_NAMES))
        self.assertEqual(frozen.invoke(n, "stage2")[0], 2)          # one reservation for the look id

    def stage2(self, n):
        snapshot, document, _, _ = gates(n.repo, "stage2")
        snapshot.check_stage1(document)
        snapshot.check_stage1_evidence(document)
        return snapshot

    def test_stage2_requires_stage1s_last_three_freeze_values(self):
        n = registered(self.base)
        stage1_committed(n)
        bind(n)
        snapshot = self.stage2(n)                 # main has moved on by two commits since stage 1: a descendant
        recorded = json.loads(n.evidence.read_bytes())["freeze2"]
        self.assertNotEqual(recorded["main_commit"], snapshot.freeze2["main_commit"])
        self.assertEqual({name: recorded[name] for name in freeze2.STABLE},
                         {name: snapshot.freeze2[name] for name in freeze2.STABLE})
        for name, value in (("public_sha256", "4" * 64), ("decision_source", "RL-221")):
            def now(snapshot, name=name, value=value):
                return dict(recorded, main_commit=snapshot.book.head, **{name: value})
            with self.subTest(name), mock.patch.object(reader, "freeze2_authority", now):
                with self.assertRaisesRegex(reader.Refusal, "freeze 2 changed after stage 1"):
                    self.stage2(n)

    def test_stage2_requires_stage1s_main_to_be_in_its_own_history(self):
        n = registered(self.base)
        stage1_committed(n)
        tip = n.book.head
        n.book.head = n.row["registration_commit"]
        payload = {name: path.read_bytes() for name, path in (("stage", n.stage), ("evidence", n.evidence))}
        sibling = n.book.seal("invented: a commit that never reaches main")
        n.book.head = tip
        evidence = json.loads(payload["evidence"])
        frozen.put(n.evidence, reader.canonical(dict(evidence, freeze2=dict(evidence["freeze2"], main_commit=sibling))))
        bind(n)
        with self.assertRaisesRegex(reader.Refusal, "not in this main's history"):
            self.stage2(n)

    def test_stage2_refuses_an_unbound_or_other_evidence_record(self):
        for label, options, pattern in (("row does not bind it", {"evidence": False}, "does not bind the stage-1 evidence"),
                                        ("other bytes", {"stage1_evidence_sha256": "6" * 64}, "differs")):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                n = registered(Path(base).resolve())
                stage1_committed(n)
                bind(n, **options)
                with self.assertRaisesRegex(reader.Refusal, pattern):
                    self.stage2(n)

    def test_a_stage1_event_must_say_what_the_row_and_the_census_say(self):
        for label, event, accepted in (("agreeing", True, True), ("another count", {"n_legs": 1}, False),
                                       ("another digest", {"stage1_sha256": "2" * 64}, False)):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                n = registered(Path(base).resolve())
                stage1_committed(n)
                bind(n, event=event)
                if accepted:
                    self.stage2(n)
                else:
                    with self.assertRaisesRegex(reader.Refusal, "stage1 event disagrees"):
                        self.stage2(n)


class Freeze2Reader(builder.Scratch):
    """RL-230 section 2.2 and register row 2: one function, the audited bytes from a clean export of their pinned
    commit, no fallback, and no file of the look's own tree. These tests run the real function; the audited
    commit is stood in for by an invented reader commit of the same shape."""
    READER = '''
import json, subprocess
from pathlib import Path
class ManifestError(ValueError):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))
def freeze2_authority(repo, *, expected_coefficients_sha256=None):
    answer = json.loads((Path(repo) / "invented-reader-answer.json").read_text())
    if "refuse" in answer:
        raise ManifestError(answer["refuse"])
    main = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "refs/remotes/origin/main"], text=True).strip()
    if expected_coefficients_sha256 is not None and answer["coefficients_sha256"] != expected_coefficients_sha256:
        raise ManifestError(["freeze 2: the issued coefficient commitment differs from the published one"])
    return {"look_id": "lm-interim-01"}, dict(answer, main_commit=answer.get("main_commit", main))
'''

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(reader, "freeze2_authority", builder.REAL_FREEZE2)
        patcher.start()
        self.addCleanup(patcher.stop)

    def reader_commit(self, repo, answer, source=None):
        """Put an invented reader commit into ``repo``'s object store, off main, and pin it."""
        source = self.READER if source is None else source
        side = frozen.Book(self.base / f"reader-{len(list(self.base.iterdir()))}")
        for name, payload in (("joulewise/__init__.py", b""), ("joulewise/cadence_looks/__init__.py", b""),
                              ("joulewise/cadence_looks/manifest.py", source.encode())):
            frozen.put(side.path / name, payload)
        commit = side.seal("invented reader commit")
        subprocess.run(["git", "-C", str(repo), "fetch", "--quiet", str(side.path), "refs/heads/main"], check=True,
                       capture_output=True)
        frozen.put(Path(repo) / "invented-reader-answer.json", answer)
        for name, value in (("READER_COMMIT", commit), ("READER_SHA256", frozen.sha(source.encode()))):
            patcher = mock.patch.object(freeze2, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return commit

    def answer(self, coefficients, **changes):
        return dict({"look_id": "lm-interim-01", "public_sha256": "a" * 64, "coefficients_sha256": coefficients,
                     "decision_source": "yes"}, **changes)

    def test_the_pinned_reader_is_the_audited_successor(self):
        self.assertEqual(freeze2.READER_COMMIT, "cf0b478686151af37ec8d0481e9f6ae151e034cb")
        self.assertEqual(freeze2.READER_PATH, "joulewise/cadence_looks/manifest.py")
        self.assertEqual(freeze2.READER_SHA256, "9c440a6ecfa975e3c9cb7c5db3a7c0c5a3d002b8b1b0199f0ac32e94196966be")
        self.assertEqual(freeze2.EVIDENCE, ("look_id", "main_commit", "public_sha256", "coefficients_sha256",
                                            "decision_source"))
        self.assertEqual(freeze2.STABLE, freeze2.EVIDENCE[2:])
        self.assertNotIn("freeze", reader.AUTHORITY)
        source = (ROOT / "joulewise/cadence_looks/description.py").read_text()
        self.assertNotIn("authority/freeze.json", source)

    def test_the_exported_reader_decides_and_returns_five_values(self):
        book = frozen.Book(self.base / "main")
        frozen.put(book.path / "note", b"invented main\n")
        head = book.seal("invented main")
        self.reader_commit(book.path, self.answer("c" * 64))
        self.assertEqual(freeze2.audited_freeze2(book.path, "c" * 64), {
            "look_id": "lm-interim-01", "main_commit": head, "public_sha256": "a" * 64,
            "coefficients_sha256": "c" * 64, "decision_source": "yes"})
        with self.assertRaisesRegex(reader.Refusal, "freeze 2 is not in effect: .*coefficient commitment differs"):
            freeze2.audited_freeze2(book.path, "d" * 64)                    # a wrong pinned hash refuses
        with self.assertRaisesRegex(reader.Refusal, "pins no coefficient digest"):
            freeze2.audited_freeze2(book.path, None)

    def test_reader_refusals_and_malformed_answers_refuse(self):
        for label, answer, pattern in (
                ("the reader refuses", {"refuse": ["freeze 2: the public report is not committed on origin/main"]},
                 "freeze 2 is not in effect: freeze 2: the public report is not committed"),
                ("an extra value", self.answer("c" * 64, coefficient_bytes="x"), "malformed evidence"),
                ("another look", self.answer("c" * 64, look_id="lm-inst-01"), "malformed evidence"),
                ("a prose source", self.answer("c" * 64, decision_source="the lead said so"), "malformed evidence")):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                self.base = Path(base).resolve()
                book = frozen.Book(self.base / "main")
                frozen.put(book.path / "note", b"invented main\n")
                book.seal("invented main")
                self.reader_commit(book.path, answer)
                with self.assertRaisesRegex(reader.Refusal, pattern):
                    freeze2.audited_freeze2(book.path, "c" * 64)

    def test_other_bytes_or_an_absent_commit_refuse(self):
        book = frozen.Book(self.base / "main")
        frozen.put(book.path / "note", b"invented main\n")
        book.seal("invented main")
        self.reader_commit(book.path, self.answer("c" * 64))
        with mock.patch.object(freeze2, "READER_SHA256", "0" * 64):
            with self.assertRaisesRegex(reader.Refusal, "not the audited bytes"):
                freeze2.audited_freeze2(book.path, "c" * 64)
        with mock.patch.object(freeze2, "READER_COMMIT", "1" * 40):
            with self.assertRaisesRegex(reader.Refusal, "audited reader commit .* is not in this repository"):
                freeze2.audited_freeze2(book.path, "c" * 64)

    def test_a_tree_with_only_the_fixture_record_refuses(self):
        # Register row 2: authority/freeze.json authorizes nothing. The frozen World holds that file and an
        # effective record in it; with the real function and no pinned digest the look refuses.
        w = builder.world(self.base)
        self.assertEqual(frozen.read(w.repo / "authority/freeze.json")["twin_agrees"], "yes")
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        _, qualified = reader.census(snapshot)
        with self.assertRaisesRegex(reader.Refusal, "pins no coefficient digest"):
            reader.verify_gates(snapshot, qualified)

    def test_the_executor_takes_freeze2_from_the_reader_and_not_from_its_own_tree(self):
        def denied(world, name, rel, doc):
            return dict(doc, twin_agrees="no") if name == "freeze" else doc

        class Denied(IndexedWorld):
            def named(self, name, rel, doc):
                return super().named(name, rel, denied(self, name, rel, doc))
        w = Denied(self.base / "world", INST)
        self.assertEqual(frozen.read(w.repo / "authority/freeze.json")["twin_agrees"], "no")
        self.reader_commit(w.repo, self.answer(w.freeze["freeze2_sha256"]))
        # The answer file is not a committed input and no executor code reads it: only the reader does.
        snapshot, _, _, _ = gates(w.repo)
        self.assertEqual(snapshot.freeze2["coefficients_sha256"], w.freeze["freeze2_sha256"])
        self.assertEqual(snapshot.freeze2["main_commit"], snapshot.book.head)
        frozen.put(w.repo / "invented-reader-answer.json", self.answer("9" * 64))
        with self.assertRaisesRegex(reader.Refusal, "freeze 2"):
            gates(w.repo)

    def test_a_read_on_another_main_refuses(self):
        w = indexed(self.base)
        self.reader_commit(w.repo, self.answer(w.freeze["freeze2_sha256"], main_commit="3" * 40))
        with self.assertRaisesRegex(reader.Refusal, "a main this run did not authenticate"):
            gates(w.repo)


class Roles(builder.Scratch):
    """Gate H4: a role's path is settled from the string before anything is opened, each role has a closed path
    form, and no scoring file's name fits one."""

    def test_no_scoring_name_fits_any_role(self):
        for role in spans.ROLE_PATHS:
            for name in ("ops/cq-f2-inst-01-l001-a1/legs/L001/power_trace.csv",
                         "ops/cq-f2-inst-01-l001-a1/legs/L001/dc_points.csv",
                         "ops/cq-f2-inst-01-l001-a1/legs/L001/support.json", "ops/cq-f2-inst-01-l001-a1/support.json",
                         "ops/../authority/copy.json", "/etc/passwd", "ops/x/legs/L001/leg_record.json/..", ""):
                with self.subTest(role=role, name=name), self.assertRaises(reader.Refusal):
                    spans.role_path(role, name)
        self.assertEqual(spans.role_path("receipt", "ops/cq-f2-inst-p1-a1/runner_receipt.json"),
                         "ops/cq-f2-inst-p1-a1/runner_receipt.json")
        self.assertEqual(spans.role_path("drop_queue", "ops/drop-evidence/final-queue.json"),
                         "ops/drop-evidence/final-queue.json")

    def spied(self, w):
        opened = []
        real = reader.read_exact

        def spy(path):
            opened.append(Path(path).relative_to(w.repo).as_posix() if Path(path).is_relative_to(w.repo) else str(path))
            return real(path)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        with mock.patch.object(reader, "read_exact", side_effect=spy):
            with self.assertRaisesRegex(reader.Refusal, "operational role|position|drop"):
                reader.census(snapshot)
        return opened

    def test_a_member_reference_to_a_scoring_file_is_refused_before_any_open(self):
        target = "f2-inst-02/L001"
        for role in ("receipt", "leg_record", "hand_table"):
            for pinned_world in (False, True):
                with self.subTest(role=role, pinned=pinned_world), tempfile.TemporaryDirectory() as base:
                    planted = {}

                    def plant(world, refs, role=role, planted=planted):
                        if refs["key"] != target:
                            return
                        folder = (world.repo / refs["receipt"]).parent
                        stream = folder / "legs" / "L001" / "power_trace.csv"
                        frozen.put(stream, b"interval_start_s,power_w\n0,123.456\n")
                        planted.update(stream=stream.relative_to(world.repo).as_posix(),
                                       position={folder.relative_to(world.repo).as_posix() + "/" + name
                                                 for name in ("runner_receipt.json", "issue.json",
                                                              "legs/L001/leg_record.json", "hand_table.json",
                                                              "q1.json", "desk_final.json")})
                        refs[role] = planted["stream"]
                    if pinned_world:
                        w = indexed(Path(base).resolve(), edit_refs=plant, SAMPLE=(target,))
                    else:
                        w = builder.world(Path(base).resolve(), edit=plant)
                    opened = self.spied(w)
                    self.assertNotIn(planted["stream"], opened)
                    # Nothing of the position was opened either: the whole reference set is judged first.
                    self.assertFalse(planted["position"] & set(opened), opened)

    def test_a_drop_reference_outside_its_role_is_refused_before_any_open(self):
        key = "f2-inst-03/L012"
        for label in ("declaration", "witness"):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                planted = "ops/drop-evidence/dc_points.csv"

                class Planted(frozen.World):
                    def named(self, name, rel, doc, label=label):
                        if name == "roster":
                            frozen.put(self.repo / planted, b"epoch_s,watts\n0,123.456\n")
                            declaration = frozen.read(self.repo / "drops" / (key + ".json"))
                            if label == "witness":
                                frozen.put(self.repo / "drops" / (key + ".json"), dict(declaration, queue=planted))
                            else:
                                next(row for row in self.rows if row["key"] == key)["drop"] = planted
                        return super().named(name, rel, doc)
                w = Planted(Path(base).resolve() / "world", INST)
                self.assertNotIn(planted, self.spied(w))


class ColdPassAndSample(builder.Scratch):
    """Gate M1: row-7 evidence is owed on the manifest's named sample (RL-230 section 6.3 item 1), and the cold
    pass is the named ruling whose separate drop and not-qualified lists are this census's (RL-190 3.1, 3.5)."""

    def test_desk_records_are_required_on_the_sample_and_only_there(self):
        def carried(world, refs):
            if refs["key"] == "f2-inst-03/L002":            # not sampled: a desk reference there is an error
                refs["hand_table"] = str(Path(refs["receipt"]).parent / "hand_table.json")

        def failed(world, refs):
            if refs["key"] == SAMPLED:
                path = world.repo / refs["hand_table"]
                frozen.put(path, dict(frozen.read(path), passed=False))

        def missing(world, refs):
            if refs["key"] == SAMPLED:
                del refs["q1"]
        gates(indexed(self.base / "ok").repo)
        for label, seam, pattern in (("unsampled span with a desk record", carried, "invalid position source inventory"),
                                     ("sampled span whose hand table failed", failed, "desk evidence does not prove"),
                                     ("sampled span without its Q1", missing, "invalid position source inventory")):
            with self.subTest(label):
                with self.assertRaisesRegex(reader.Refusal, pattern):
                    gates(indexed(self.base / label.replace(" ", "-"), edit_refs=seam).repo)

    def test_the_sample_names_spans_of_the_roster(self):
        def unknown(world, manifest):
            manifest["inputs"]["row7_sample"] = ["cq-f2-inst-03-l009-a1"]
        w = indexed(self.base, edit_manifest=unknown)
        with self.assertRaisesRegex(reader.Refusal, "row-7 sample names a span the index does not hold"):
            reader.Snapshot(w.repo, INST, "stage1")

    def test_the_cold_pass_lists_are_the_census_lists(self):
        def collapsed(world, cold):
            cold["dropped"] = dict(cold["dropped"], **cold.pop("not_qualified"))

        def wrong_reason(world, cold):
            cold["not_qualified"] = dict.fromkeys(cold["not_qualified"], "wrong_mode")

        def one_fewer(world, cold):
            cold["dropped"] = dict(list(cold["dropped"].items())[1:])
        for label, seam in (("collapsed lists", collapsed), ("wrong reason", wrong_reason), ("one fewer drop", one_fewer)):
            with self.subTest(label):
                with self.assertRaisesRegex(reader.Refusal, "cold pass lists other"):
                    gates(indexed(self.base / label.replace(" ", "-"), edit_cold=seam).repo)

    def test_on_the_registered_route_the_cold_pass_names_its_ruling_and_binds_the_input_record(self):
        def unnamed(world, cold):
            del cold["ruling"]

        def prose(world, cold):
            cold["ruling"] = "the cold pass"

        def other_record(world, cold):
            cold["bindings"]["input_record_sha256"] = "8" * 64

        def no_lists(world, cold):
            del cold["dropped"]
        for label, seam, pattern in (("unnamed", unnamed, "names no ruling"), ("prose", prose, "names no ruling"),
                                     ("another input record", other_record, "does not bind this manifest and its input record"),
                                     ("no drop list", no_lists, "cold pass lists other dropped")):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                n = registered(Path(base).resolve(), edit_cold=seam)
                with self.assertRaisesRegex(reader.Refusal, pattern):
                    gates(n.repo)


class LedgerHistory(builder.Scratch):
    """Gate M3: the row's history runs one way. The pointer to the artifact's commit is gained at most once and
    never lost, the row never says stage 1 is committed before its artifact is, and nothing follows the complete
    row but itself."""

    def staged(self):
        w = builder.world(self.base)
        self.assertEqual(frozen.invoke(w, "stage1")[0], 0)
        document = frozen.read(w.stage)
        final = dict(status="stage1_committed", stage1_path=str(w.stage.relative_to(w.repo)),
                     stage1_sha256=frozen.sha(w.stage.read_bytes()))
        return w, document, dict(w.row), final

    def write(self, w, row, label):
        w.row = row
        frozen.World.save_row(w)
        return w.book.seal("invented ledger step: " + label)

    def stage2(self, w, document):
        reader.Snapshot(w.repo, INST, "stage2").check_stage1(document)

    def test_one_gain_is_admitted_with_or_without_the_unpointed_step(self):
        w, document, committed, final = self.staged()
        artifact = w.book.seal("invented: stage one artifact")
        self.write(w, dict(committed, **final, stage1_commit=artifact), "bound")
        self.stage2(w, document)
        with tempfile.TemporaryDirectory() as base:
            self.base = Path(base).resolve()
            w, document, committed, final = self.staged()
            artifact = self.write(w, dict(committed, **final), "unpointed, with the artifact")    # the frozen case
            self.write(w, dict(committed, **final, stage1_commit=artifact), "bound")
            self.stage2(w, document)

    def test_a_lost_pointer_a_regression_or_a_later_change_refuses(self):
        def lost_and_regained(w, committed, final, artifact):
            bound = dict(committed, **final, stage1_commit=artifact)
            self.write(w, bound, "bound")
            self.write(w, dict(committed, **final), "pointer removed")
            self.write(w, bound, "pointer restored")

        def back_to_committed(w, committed, final, artifact):
            bound = dict(committed, **final, stage1_commit=artifact)
            self.write(w, bound, "bound")
            self.write(w, committed, "back to committed")
            self.write(w, bound, "bound again")

        def other_binding_first(w, committed, final, artifact):
            self.write(w, dict(dict(committed, **final), stage1_sha256="5" * 64, stage1_commit=artifact),
                       "another digest")
            self.write(w, dict(committed, **final, stage1_commit=artifact), "bound")
        for step in (lost_and_regained, back_to_committed, other_binding_first):
            with self.subTest(step.__name__), tempfile.TemporaryDirectory() as base:
                self.base = Path(base).resolve()
                w, document, committed, final = self.staged()
                step(w, committed, final, w.book.seal("invented: stage one artifact"))
                with self.assertRaisesRegex(reader.Refusal, "went backwards|changed after commitment"):
                    self.stage2(w, document)

    def test_the_row_may_not_call_stage1_committed_before_its_artifact_is(self):
        w, document, committed, final = self.staged()
        payload = w.stage.read_bytes()
        w.stage.unlink()
        self.write(w, dict(committed, **final), "unpointed, before the artifact exists")
        frozen.put(w.stage, payload)
        artifact = w.book.seal("invented: stage one artifact")
        self.write(w, dict(committed, **final, stage1_commit=artifact), "bound")
        with self.assertRaisesRegex(reader.Refusal, "before its artifact was"):
            self.stage2(w, document)

    def test_stage1_binds_to_the_unbroken_run_of_its_row(self):
        w = builder.world(self.base)
        row = dict(w.row)
        first = reader.Snapshot(w.repo, INST, "stage1").commit
        self.write(w, dict(row, public_root="public-elsewhere"), "a revised prerequisite")
        (w.repo / "public-elsewhere" / INST).mkdir(parents=True)
        second = self.write(w, row, "the first row again")
        self.assertNotEqual(reader.Snapshot(w.repo, INST, "stage1").commit, first)
        self.assertEqual(reader.Snapshot(w.repo, INST, "stage1").commit, second)


class ControlsLedger(builder.Scratch):
    """Gate H6: main's own lm-ctl-01 reader (controls_book, controls_manifest, unchanged) over the ledger this
    executor requires. The file contract holds. The ledger contract does not, in two places, and neither can be
    met from this side: see the run report."""

    def setUp(self):
        super().setUp()
        from joulewise.cadence_looks import controls_book, controls_manifest
        self.controls_book, self.controls_manifest = controls_book, controls_manifest

    def executor_history(self):
        """What this executor's two stages require of one look ledger (RL-193 section 5 item 7): the row as stage
        1 ran on it, the artifact, then the row that names the artifact's commit. Returned with a stage1 event."""
        w = builder.world(self.base / "executor")
        document, _ = builder.census(w)
        frozen.put(w.stage, reader.canonical(document))
        committed = dict(w.row)
        w.bind()
        reader.Snapshot(w.repo, INST, "stage2").check_stage1(document)       # the executor accepts this history
        event = {"kind": "stage1", "look_id": INST, "stage1_sha256": w.row["stage1_sha256"],
                 "n_legs": document["counts"]["n_legs"], "manifest_sha256": w.row["sha256"]}
        return w, document, committed, dict(w.row), event

    def main_ledger(self, name, steps, artifact):
        """A book with main's ledger path, holding ``steps`` (each a ledger document, or None for a commit that
        leaves the ledger alone and adds the stage-1 artifact), as successive first-parent commits."""
        book = builder.MainBook(self.base / name)
        frozen.put(book.path / "note", b"invented main\n")
        revisions = []
        for step in steps:
            if step is None:
                frozen.put(book.path / self.controls_book.INSTRUMENT_STAGE1, artifact)
            else:
                frozen.put(book.path / self.controls_book.LOOKS, step)
            revisions.append(book.seal("invented ledger step"))
        with (book.git / "config").open("ab") as config:
            config.write(f'[remote "origin"]\n\turl = {self.controls_book.ORIGIN}\n'.encode())
        return book, revisions

    def read_by_ctl(self, book):
        """Run main's Authority over ``book``: (the source line of its first refusal, the events it admitted)."""
        sites, events = [], []
        require, event = self.controls_book._require, self.controls_book._event

        def spy(condition):
            if not condition and not sites:
                frame = sys._getframe(1)
                sites.append(linecache.getline(frame.f_code.co_filename, frame.f_lineno).strip())
            require(condition)

        def seen(row):
            event(row)
            events.append(dict(row))
        with mock.patch.object(self.controls_book, "_require", spy), \
                mock.patch.object(self.controls_book, "_event", seen):
            with self.assertRaises(self.controls_book.GateRefusal):
                self.controls_book.Authority(self.controls_book.Book(book.path))
        return sites[0], events

    def ledger(self, row, *events):
        return {"schema": reader.LEDGER_SCHEMA, "looks": [row], "events": list(events)}

    def test_conflict_1_ctl_refuses_the_row_transition_this_executor_requires(self):
        w, document, committed, bound, event = self.executor_history()
        book, _ = self.main_ledger("rl193", [self.ledger(committed), None, self.ledger(bound, event)],
                                   reader.canonical(document))
        site, events = self.read_by_ctl(book)
        self.assertEqual(site, "_require(instrument == instrument_row)")
        self.assertEqual(events, [])                                  # refused before the event was read

    def test_an_unchanged_row_and_its_stage1_event_are_what_ctl_consumes(self):
        # The same bound row, introduced once and never changed (the form RL-193's own frozen control uses), with
        # the event. ctl's reader passes the instrument row and the event, and stops only for want of a ctl row,
        # which this book does not have. Its member reader then takes this executor's stage-1 artifact.
        w, document, committed, bound, event = self.executor_history()
        artifact = reader.canonical(document)
        book, revisions = self.main_ledger("unchanged", [None, self.ledger(bound, event)], artifact)
        site, events = self.read_by_ctl(book)
        self.assertEqual(site, "_require(self.revision is not None and self.instrument_revision is not None)")
        self.assertEqual(events, [event])
        history = [dict(event, revision=revisions[-1], status="committed")]
        manifest = w.man.read_bytes()
        members = self.controls_manifest._instrument_members(
            {revisions[-1]: {"instrument_stage1": artifact}}, history,
            {"ledger_commit": revisions[-1], "stage1_sha256": event["stage1_sha256"]},
            json.loads(manifest), frozen.sha(manifest))
        self.assertEqual(set(members), {key for key, row in document["positions"].items()
                                        if row["disposition"] == "qualified"})

    def test_conflict_2_ctl_refuses_an_instrument_event_of_more_than_twelve_legs(self):
        # RL-193 section 6 records 34 of 36 admitted. The synthetic as-run census has 35.
        w = rl190.AsRun(self.base / "as-run", INST)
        document, _ = builder.census(w)
        self.assertGreater(document["counts"]["n_legs"], 12)
        event = {"kind": "stage1", "look_id": INST, "stage1_sha256": frozen.sha(reader.canonical(document)),
                 "n_legs": document["counts"]["n_legs"], "manifest_sha256": w.row["sha256"]}
        row = dict(w.row, status="stage1_committed")
        book, _ = self.main_ledger("count", [None, self.ledger(row, event)], reader.canonical(document))
        site, events = self.read_by_ctl(book)
        self.assertEqual(site, '_require(type(row["n_legs"]) is int and 0 <= row["n_legs"] <= 12)')
        self.assertEqual(events, [])
        self.controls_book._event(dict(event, n_legs=12))            # within ctl's bound the same event passes


class RailGeometry(builder.Scratch):
    """Gate M5: an enclosing earlier row covers a later query; overlapping rail-sum triples are not summed twice."""

    def test_a_longer_earlier_row_that_encloses_the_query_is_not_a_gap(self):
        support = prints.RailSupport([(0, 100), (10, 20), (30, 35)])
        self.assertEqual(list(support.gaps(30, 40)), [])              # (0, 100) covers it; round 0 reported a gap
        self.assertEqual(list(support.gaps(40, 120)), [(100, 120)])
        self.assertEqual(list(prints.RailSupport([(0, 10), (20, 30)]).gaps(5, 25)), [(10, 20)])
        self.assertEqual(list(prints.RailSupport([]).gaps(0, 1)), [(0, 1)])

    def overlapped(self, leg, start, rails):
        """Move the start of the interval at 300 s earlier on ``rails``, in the recording and in the ledger."""
        def early(row):
            if row["source"] == "powermetrics" and float(row["interval_start_s"]) == 300 and row["rail"] in rails:
                row["interval_start_s"] = start
            return row
        leg.rows[frozen.RAIL_FILE] = [early(dict(row)) for row in leg.rows[frozen.RAIL_FILE]]
        ledger = [list(row) for row in leg.meta["rail_intervals"]]
        if set(rails) == set(prints.RAILS):
            ledger = [[float(start), row[1]] if row[0] == 300 else row for row in ledger]
        else:
            ledger = sorted(ledger + [[float(start), 301]])
        leg.meta["rail_intervals"] = ledger

    def test_rail_sum_triples_that_share_time_beyond_float_dust_stop_the_look(self):
        leg = builder.one_leg(self.base / "dust")
        self.overlapped(leg, "299.9999996", prints.RAILS)
        self.assertIsInstance(builder.report(leg)["hold"]["rail_sum"]["mean_w"], float)
        leg = builder.one_leg(self.base / "beyond")
        self.overlapped(leg, "299.99", prints.RAILS)
        with self.assertRaisesRegex(reader.Refusal, "rail_sum: recorded intervals share time beyond float dust"):
            builder.report(leg)

    def test_the_gpu_rail_alone_keeps_the_pinned_readers_row_by_row_integration(self):
        leg = builder.one_leg(self.base)
        self.overlapped(leg, "299.99", ("gpu_power",))
        tables = builder.report(leg)
        self.assertIsInstance(tables["hold"]["gpu_rail"]["mean_w"], float)


class Dispatcher(builder.Scratch):
    """Gate H7, code side: the v2 schema and the dispatcher take RL-194b's public count and the three new slots."""

    def validate(self, edit, final=True):
        from joulewise.cadence_looks import manifest_dispatch as dispatch
        w = indexed(self.base / f"m{len(list(self.base.iterdir()))}", edit_manifest=edit)
        return dispatch.validate_v2(w.man.read_bytes(), final=final)

    def test_the_registered_slots_validate(self):
        document = self.validate(lambda world, manifest: None)
        self.assertEqual(set(document["inputs"]), set(reader.PRODUCTION_INPUTS))
        self.assertEqual(document["outputs"]["counts"], ["n_legs", reader.INTERVAL_LEDGER_COUNT])
        self.assertRegex(document["freeze2"]["coefficients_sha256"], "^[0-9a-f]{64}$")

    def test_refusals(self):
        from joulewise.cadence_looks import manifest_dispatch as dispatch

        def count_without_pins(world, manifest):
            del manifest["inputs"]

        def pins_without_count(world, manifest):
            manifest["outputs"]["counts"] = ["n_legs"]

        def sample_without_index(world, manifest):
            del manifest["inputs"]["span_index"]

        def repeated_sample(world, manifest):
            manifest["inputs"]["row7_sample"] *= 2

        def prose_sample(world, manifest):
            manifest["inputs"]["row7_sample"] = ["f2-inst-02 L005-L006"]

        def short_digest(world, manifest):
            manifest["freeze2"]["coefficients_sha256"] = "58977b06…075e"

        def unknown_slot(world, manifest):
            manifest["inputs"]["authority"] = "authority/freeze.json"
        for edit in (count_without_pins, pins_without_count, sample_without_index, repeated_sample, prose_sample,
                     short_digest, unknown_slot):
            with self.subTest(edit.__name__), self.assertRaises(dispatch.ManifestError):
                self.validate(edit)
