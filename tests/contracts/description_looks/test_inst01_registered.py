"""The registered route of lm-inst-01 on invented books (fix round 1 of PR #986, under RL-230).

What the look's own ledger layout demands and the frozen suite's synthetic layout cannot show: the lead's typed span
index and its seven-row match (RL-230 section 1.3), the audited freeze-2 reader behind one function and the five
values stage 1 commits (section 2.2), the mandatory RL-194 pins, a Check item's labelled offload-manifest field,
operational roles decided before any open, the row-7 sample and the cold pass's lists (section 6.3, RL-190
sections 3.1 and 3.5), the one-way ledger row, and what main's lm-ctl-01 reader makes of this ledger.

Every record, digest, item number and stamp here is invented. Nothing reads a custody root.
"""
from __future__ import annotations

from decimal import Decimal
import hashlib
import json
import linecache
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock

from joulewise.cadence_looks import description as reader
from joulewise.cadence_looks import description_freeze2 as freeze2
from joulewise.cadence_looks import description_pin_a as pin_a
from joulewise.cadence_looks import description_prints as prints
from joulewise.cadence_looks import description_spans as spans
from joulewise.cadence_looks import description_verify as verify
from joulewise.cadence_looks import description_worker as worker
from joulewise.cadence_looks.custody_pins import SCHEMA as PIN_SCHEMA, offload_manifest_bytes_sha256

from . import frozen_suite
from . import native_fixture as native
from . import test_inst01_builder as builder

frozen = frozen_suite.frozen_module("test_desc_looks_acceptance")
rl190 = frozen_suite.frozen_module("test_desc_looks_rl190")
ROOT, INST = frozen_suite.ROOT, "lm-inst-01"
ISSUED = 1_800_000_000
STAMP = "-20261117T003858Z"
SAMPLED = "f2-inst-02/L001"
WINDOW = "13:14-13:15"


def attempt_of(key, *more):
    """The attempt ID the launcher builds for the span holding ``key`` (and ``more`` legs of the same kit)."""
    kit_id, leg_id = key.split("/")
    return spans.launcher_stem(kit_id, [leg_id, *(item.split("/")[1] for item in more)]) + "-a1"


def stamp(offset):
    return {"epoch_s": ISSUED + 60.5 + offset, "monotonic_ns": int(offset * 1e9)}


def pin_a_attempt(op):
    """One attempt row as pin A's run_leg appends it (PA:413-416), from an invented typed leg record."""
    return {"attempt": 1, "started_epoch_s": ISSUED + 100.25, "ended_epoch_s": ISSUED + 100.25 + op["wall_s"],
            "wall_s": op["wall_s"], "os_batch_wait_s": 0, "contaminated": op["loaded_flag"],
            "redo_reason": "cpu_load" if op["loaded_flag"] else None, "redone": False,
            "os_load": {"seconds": 0, "max_busy_cores": 0.1, "max_gap_s": 1.0},
            "leg_status": op["leg_status"], "output_dir": f"legs/{op['leg_id']}/runtime"}


def runner_admits(op, typed):
    """Pin A's own ``leg_admitted`` (legs.py:426-433) on the invented leg."""
    return (not op["loaded_flag"] and op["leg_status"] == "complete" and op["g0_outcome"] == "released"
            and op["decode_cap_reached"] is True and typed["power_mode"] == "Automatic")


def pin_a_leg_record(typed, op, plan, turn_start_ns=None):
    """A leg record in pin A's shape (PA:435-437): spec, attempts, and the runtime result's kept members. A leg
    that did not complete carries the nulls pin A's runtime writes there."""
    complete = op["leg_status"] == "complete"
    result = {"leg_id": op["leg_id"], "leg_status": op["leg_status"],
              "bundle": f"runs/cadence-{typed['kit_id']}-{op['leg_id']}", "turn_start_ns": turn_start_ns,
              "turn_end_ns": None if turn_start_ns is None else turn_start_ns + 15 * native.NS,
              "member_status": "succeeded", "g0_outcome": op["g0_outcome"],
              "g0_released": op["g0_outcome"] == "released", "g0_wait_s": 300, "g0_timeout_s": 1200, "quiet_s": 600,
              "prefill_chars": 1000, "prefill_tokens": op["prefill_tokens"], "decode_cap": plan["decode_tokens"],
              "decode_tokens": op["decode_tokens"] if complete else None,
              "decode_cap_reached": op["decode_cap_reached"], "os_level_max": 0, "pm_nominal": True,
              "incomplete_reasons": [], "ac_powermode": {"value": 0 if typed["power_mode"] == "Automatic" else 2},
              "quiet_spans_ns": op["quiet_spans_ns"], "config_sha256": "c" * 64, "g0_shape": "own",
              "g0_role": "capture", "g0_reference_source": None, "g0_reference_record_sha256": None}
    spec = {"schema": "joulewise.cadence_leg_spec.v1", "campaign_id": typed["kit_id"], "leg_id": op["leg_id"],
            "seed": 1, "start_band": "q600", "prefill_tokens": plan["prefill_tokens"], "prefill_chars": 1000,
            "decode_tokens": plan["decode_tokens"], "quiet_s": 600, "budget_s": op["leg_budget_s"]}
    return {"schema": pin_a.LEG_RECORD_SCHEMA, "spec": spec, "attempts": [pin_a_attempt(op)], "result": result}


def pin_a_step(name, offset, rc=0):
    return {"name": name, "started": stamp(offset), "rc": rc, "result": {"rc": rc}, "ended": stamp(offset + 1)}


def pin_a_receipt(typed, ops, streams=()):
    """A span receipt in pin A's shape (PA:317-323, 396, 433, 551-559), from an invented typed receipt and its
    legs' invented typed records, in roster order. ``ops`` holds the legs that ran. Pin A appends a leg's row when
    the leg starts (PA:396), so a span that closed between legs has a row for each leg before the close and none
    after; its ``rc`` and ``span_result`` say so and judge nothing. ``streams`` are the meter feed's files, as
    (path below the span, bytes): the runner lists each with its sha256 (PA:528-542)."""
    feeds = {"hazards": {"files": []}}
    if streams:
        feeds["meter"] = {"stop": {"rc": 0}, "files": [
            {"path": "hazards/meter/monitor.log", "sha256": "d" * 64},
            *({"path": path, "sha256": frozen.sha(payload)} for path, payload in streams)]}
    legs = typed["legs"]
    ran = [leg for leg in legs if leg in ops]
    rows = [{"leg_id": leg, "attempts": [pin_a_attempt(ops[leg])], "budget_s": ops[leg]["leg_budget_s"],
             "summary": {"leg_id": leg, "admitted": runner_admits(ops[leg], typed), "wall_s": ops[leg]["wall_s"],
                         "budget_s": ops[leg]["leg_budget_s"], "attempts": 1}} for leg in ran]
    whole = len(ran) == len(legs)
    return {"schema": pin_a.RECEIPT_SCHEMA, "runner_kind": "cadence-legs-v1.1", "mock": False, "started": stamp(0),
            "deadline": ISSUED + 9000, "work_reserve_s": 600,
            "kit": {"campaign_id": typed["kit_id"], "sha256": typed["kit_sha256"], "frozen_commit": typed["runner_pin"]},
            "roster": list(legs), "batch_windows": [WINDOW],
            "steps": [pin_a_step("plan", 1), pin_a_step("soak", 2),
                      *(pin_a_step(f"{leg}.a1", 10 + n) for n, leg in enumerate(ran))],
            "legs": rows, "feeds": feeds, "rc": 0 if whole else 2, "soak_reference": "soak/invented-reference",
            "span_result": "complete" if whole else "partial", "legs_finished": len(ran), "legs_planned": len(legs),
            "load_redos_used": 0, "ended": stamp(5000)}


class IndexedWorld(frozen.World):
    """The frozen World as the registered look takes its inputs (RL-230, RL-232, RL-233). Each span's receipt and
    leg records are in pin A's own shape and in a directory named by its issued attempt ID; no per-span issue
    projection and no desk projection exists; every file of a span's offload is pinned and an invented Check item
    names the offload manifest in its labelled field; and the manifest pins the one input record, whose
    ``span_index`` member holds the index rows and whose ``row7`` member is the row-7 carrier (RL-234 section 7.2).

    Stage 2's files are pin A's too (RL-234 section 2): each leg that held its 600 s has a run bundle below its
    span's directory, and each span one receipt-listed meter stream, from ``native_fixture``. The three value
    files of the frozen fixtures are not in the copy. A span's legs follow one another on the monotonic clock.

    ``unrun`` names positions whose span closed before their leg started: the receipt keeps them on its roster and
    has no row for them, no leg record and no stream exist, and the roster carries each as a drop the lead's
    typed item authorizes against that receipt's bytes (``ended_without_member``) or the final queue
    (``queue_retired`` for ``queue_only`` positions), under RL-190 section 3.1."""
    PINS = "inputs/lm-inst-01.pins.json"
    RECORD = "inputs/lm-inst-01.input-record.json"
    SAMPLE = (SAMPLED,)
    stamped = ()
    unrun = ()
    queue_only = ()
    edit_receipt = staticmethod(lambda world, attempt, receipt: None)
    edit_leg_record = staticmethod(lambda world, key, record: None)
    edit_refs = staticmethod(lambda world, refs: None)
    edit_pins = staticmethod(lambda world, document: None)
    edit_index = staticmethod(lambda world, rows: None)
    edit_record = staticmethod(lambda world, record: None)
    edit_manifest = staticmethod(lambda world, manifest: None)
    edit_cold = staticmethod(lambda world, cold: None)
    edit_bundle = staticmethod(lambda world, key, bundle: None)
    edit_stream = staticmethod(lambda world, attempt, stream: None)
    edit_files = staticmethod(lambda world, key, files: None)
    printed = staticmethod(lambda digest: f"{digest[:8]}…{digest[-5:]}")
    check_text = staticmethod(lambda span, printed: f"encrypted cloud offload, manifest {len(span['files'])} files; "
                              f"enc sha256 `{'e' * 8}…{'e' * 4}`, manifest sha256 `{printed}`; done")

    def __init__(self, *args, **options):
        self.spans, self.issued, self.bundles, self.streams = {}, {}, {}, {}
        super().__init__(*args, **options)

    def named(self, name, rel, doc):
        if name == "host_chain":            # the last write before the close snapshot is sealed
            self.to_pin_a()
        if name == "roster":
            self.register()
        if name == "cold":
            doc = dict(doc, ruling="RL-900002", bindings={
                "manifest_sha256": doc["manifest_sha256"],
                "input_record_sha256": frozen.sha((self.repo / self.RECORD).read_bytes())})
            type(self).edit_cold(self, doc)
        return super().named(name, rel, doc)

    def to_pin_a(self):
        """Rewrite every member span, in the book and in the copy, as pin A left it."""
        groups = {}
        for refs in self.rows:
            if "receipt" in refs:
                groups.setdefault(refs["receipt"], []).append(refs)
        for receipt_path, members in groups.items():
            old = (self.repo / receipt_path).parent
            typed = frozen.read(old / "runner_receipt.json")
            keys = {refs["key"].split("/")[1]: refs["key"] for refs in members}
            attempt = spans.launcher_stem(typed["kit_id"], typed["legs"]) + "-a1"
            directory = attempt + (STAMP if set(keys.values()) & set(self.stamped) else "")
            self.issued[directory] = typed          # what the lead issued: the index is written from this
            ran = {leg: key for leg, key in keys.items() if key not in self.unrun}
            # Each leg that ran keeps its typed record's quiet spans, moved to its own place on the span's clock.
            ops, quiet = {}, {}
            for place, leg in enumerate(typed["legs"]):
                if leg in ran:
                    op = self.records[ran[leg]][0]
                    shift = native.FIRST_QUIET_NS + place * native.LEG_SPACING_NS
                    ops[leg] = dict(op, quiet_spans_ns=[[low + shift, high + shift] for low, high in op["quiet_spans_ns"]])
                    quiet[leg] = next((low for low, high in ops[leg]["quiet_spans_ns"] if high - low >= reader.HOLD_NS),
                                      None)
            tokens = {leg: op["decode_tokens"] if op["leg_status"] == "complete" else 0 for leg, op in ops.items()}
            bundles, stream = native.span(typed["kit_id"], {leg: (quiet[leg], tokens[leg]) for leg in ops
                                                            if quiet[leg] is not None}) if any(
                value is not None for value in quiet.values()) else ({}, None)
            streams = []
            if stream is not None:
                type(self).edit_stream(self, attempt, stream)
                self.streams[attempt] = stream
                streams.append(("hazards/meter/stream-001.jsonl", stream.payload()))
            receipt = pin_a_receipt(typed, ops, streams)
            type(self).edit_receipt(self, attempt, receipt)
            records = {}
            for leg, key in ran.items():
                op, _, plan, _ = self.records[key]
                turn = bundles[leg].times.turn_start if leg in bundles else None
                records[leg] = pin_a_leg_record(typed, ops[leg], plan, turn)
                type(self).edit_leg_record(self, key, records[leg])
            shutil.rmtree(old)
            new, target = self.repo / "ops" / directory, self.copy / directory
            frozen.put(new / "runner_receipt.json", receipt)
            frozen.put(target / "runner_receipt.json", (new / "runner_receipt.json").read_bytes())
            for path, payload in streams:
                frozen.put(target / path, payload)
            for refs in members:
                key = refs["key"]
                kit_id, leg = key.split("/")
                self.spans[key] = (attempt, directory)
                shutil.rmtree(self.copy / key)          # the frozen fixture's three value files: no custody holds them
                if key in self.unrun:
                    self.end_without_member(refs, f"ops/{directory}/runner_receipt.json")
                else:
                    name = f"legs/{leg}/leg_record.json"
                    frozen.put(new / name, records[leg])
                    frozen.put(target / name, (new / name).read_bytes())
                    if leg in bundles:
                        type(self).edit_bundle(self, key, bundles[leg])
                        self.bundles[key] = bundles[leg]
                        files = bundles[leg].files()
                        type(self).edit_files(self, key, files)
                        for member, payload in files.items():
                            frozen.put(target / "legs" / leg / "runtime" / bundles[leg].name / member, payload)
                    refs.clear()
                    refs.update(key=key, receipt=f"ops/{directory}/runner_receipt.json",
                                leg_record=f"ops/{directory}/{name}")
                    type(self).edit_refs(self, refs)
                if not any((self.copy / kit_id).iterdir()):
                    (self.copy / kit_id).rmdir()

    def end_without_member(self, refs, receipt_path):
        """The roster row, the declaration and the lead's typed item of a position its span closed before."""
        key = refs["key"]
        reason, role, witness = "ended_without_member", "receipt", receipt_path
        if key in self.queue_only:
            reason, role, witness = "queue_retired", "queue", "ops/drop-evidence/final-queue.json"
            frozen.put(self.repo / witness, {"queue_id": "invented-final", "final": True,
                                             "unrun": sorted(self.queue_only)})
        number = 900002 + len(self.dropped)
        header = dict(schema="joulewise.run_state_item.v1", owner="lead", number=number, issued_epoch_s=1800000000,
                      expires_epoch_s=None, status="ISSUED", sets=[], supersedes=[])
        item = (f"{number}. **Invented terminal declaration for {key}.**\n\n"
                f"```item\n{json.dumps(header, sort_keys=True)}\n```\n\n"
                f"The lead declares {key} dropped:{reason}. No member exists or will exist. "
                f"Evidence {witness} sha256={frozen.sha((self.repo / witness).read_bytes())}.\n")
        state = self.repo / "RUN_STATE.md"
        top, rest = state.read_text(encoding="utf-8").split("\n", 1)
        frozen.put(state, f"{top}\n{item}\n{rest}".encode("utf-8"))
        frozen.put(self.repo / "drops" / f"{key}.json",
                   dict(key=key, status="dropped", reason=reason, authority="lead",
                        typed_item_ref={"path": "RUN_STATE.md", "number": number}, **{role: witness}))
        self.dropped[key] = reason
        del self.records[key]
        self.good.pop(key, None)
        refs.clear()
        refs.update(key=key, drop=f"drops/{key}.json")

    def register(self):
        pins = []
        for number, folder in enumerate(sorted(self.copy.iterdir()), start=1):
            files = [{"path": path.relative_to(folder).as_posix(), "sha256": frozen.sha(path.read_bytes()),
                      "size": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()]
            span = {"span_id": folder.name, "runner_commit": self.issued[folder.name]["runner_pin"],
                    "close_item": 100 + 2 * number - 1, "check_item": 100 + 2 * number, "files": files}
            span["offload_manifest_sha256"] = offload_manifest_bytes_sha256(span)
            pins.append(span)
        document = {"schema": PIN_SCHEMA, "spans": pins}
        type(self).edit_pins(self, document)
        rows, checks = [], []
        for number, span in enumerate(document["spans"], start=1):
            printed = type(self).printed(span["offload_manifest_sha256"])
            checks.append(f"{span['check_item']}. **Invented Check of {span['span_id']}.** "
                          f"{type(self).check_text(span, printed)}\n\n"
                          f"{span['close_item']}. **Invented close of {span['span_id']}.**\n")
            issued = self.issued[span["span_id"]]
            digest = issued["kit_sha256"]
            rows.append({"attempt_id": span["span_id"].removesuffix(STAMP), "kit_id": issued["kit_id"],
                         "kit_sha256": digest,
                         "kit_sha256_printed": [{"item": number, "text": f"{digest[:8]}…{digest[-4:]}"}],
                         "frozen_pin": issued["runner_pin"], "legs": issued["legs"],
                         "issue_item": {"number": number, "issued_epoch_s": ISSUED},
                         "check_item": {"number": span["check_item"], "issued_epoch_s": ISSUED + 10_000},
                         "offload_manifest_sha256_printed": printed,
                         "offload_manifest_files_printed": len(span["files"]),
                         "batch_window_check_printed": WINDOW})
        type(self).edit_index(self, rows)
        self.index_rows = rows
        attempts = list(dict.fromkeys(row["attempt_id"] for row in rows))
        sample = [attempt for attempt in attempts if attempt in {self.spans[key][0] for key in self.SAMPLE}]

        def reference(role, attempt):       # {path, sha256, selector}, as PR #988's module writes one
            return {"path": f"desk/{attempt}/{role}.json", "sha256": frozen.sha(f"{role} {attempt}".encode()),
                    "selector": None}
        record = {"schema": "joulewise.lm_inst_01_input_record.v1", "look_id": INST, "status": "final",
                  "span_index": rows, "arg_named_spans": [row["attempt_id"] for row in rows],
                  "row7": {"rule": "invented: RL-179 register row 7", "required_spans": [], "seed": 230,
                           "sample": sample, "piece1_hand_read": {},
                           "records": [{"span_id": attempt, "q1": reference("q1", attempt),
                                        "desk_final": reference("desk_final", attempt),
                                        "hand_table": reference("hand_table", attempt) if attempt in sample else None}
                                       for attempt in attempts]}}
        type(self).edit_record(self, record)
        written = {self.PINS: frozen.wire(document), self.RECORD: frozen.wire(record)}
        for name, payload in written.items():
            frozen.put(self.repo / name, payload)
        state = self.repo / "RUN_STATE.md"
        state.write_bytes(state.read_bytes() + "\n".join(reversed(checks)).encode())
        manifest = frozen.read(self.man)
        manifest["inputs"] = {
            "pins": {"path": self.PINS, "sha256": frozen.sha(written[self.PINS])},
            "record": {"path": self.RECORD, "sha256": frozen.sha(written[self.RECORD])},
            "row7_sample": sample}
        manifest["freeze2"]["coefficients_sha256"] = self.freeze["freeze2_sha256"]
        manifest["outputs"]["counts"] = ["n_legs", reader.INTERVAL_LEDGER_COUNT]
        schema = reader.PIN_PATHS["manifest_schema"]
        frozen.put(self.repo / schema, (ROOT / schema).read_bytes())
        manifest["code_pins"]["manifest_schema"]["sha256"] = frozen.sha((ROOT / schema).read_bytes())
        type(self).edit_manifest(self, manifest)
        frozen.put(self.man, manifest)
        self.reg = self.book.seal("invented final registration: pins and the input record with its span index")


def indexed(base, *, change=None, world_type=IndexedWorld, **seams):
    kind = type("Indexed", (world_type,), {name: staticmethod(seam) if callable(seam) else seam
                                          for name, seam in seams.items()})
    return kind(base / "world", INST, change)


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


def canonical_sha256(rows):
    """The index's hash as its own writer (PR #988's module) computes it."""
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def index_row(**changes):
    return dict({"attempt_id": "cq-f2-inst-02-l003-l004-a1", "kit_id": "f2-inst-02", "kit_sha256": "a" * 64,
                 "kit_sha256_printed": [{"item": 5, "text": "aaaaaaaa…aaaa"}, {"item": 9, "text": "a" * 64}],
                 "frozen_pin": "b" * 40, "legs": ["L003", "L004"],
                 "issue_item": {"number": 5, "issued_epoch_s": 10}, "check_item": {"number": 9, "issued_epoch_s": 90},
                 "offload_manifest_sha256_printed": "cccccccc…cccc", "offload_manifest_files_printed": 41,
                 "batch_window_check_printed": "02:00-02:35"}, **changes)


def load_index(*rows, **record):
    return spans.SpanIndex(frozen.wire({"schema": "invented.input-record", "span_index": list(rows), **record}))


class SpanIndex(builder.Scratch):
    """RL-230 section 1.3 and register row 1, RL-232 sections 2.2 and 2.3, RL-233 section 1.6: the span ID is the
    issued attempt ID, from the one index the input record holds, under the seven rows, once on the closed
    roster; a refusal names the span and the failed row."""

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
            self.assertEqual(record["batch_windows"], [WINDOW])
            self.assertEqual(record["row7_sample"], attempt == attempt_of(SAMPLED))
        # The stamped directory is the attempt ID, a hyphen and one UTC stamp: still that attempt's span.
        self.assertTrue(snapshot.provenance[attempt_of("f2-inst-03/L002")]["receipt"].startswith(
            f"ops/{attempt_of('f2-inst-03/L002')}{STAMP}/"))
        builder.Schemas.check(self, "stage1_schema", document)

    def test_the_one_index_is_the_input_records_span_index_member(self):
        w = indexed(self.base)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        self.assertEqual(set(snapshot.span_index.rows), {row["attempt_id"] for row in w.index_rows})
        self.assertEqual(snapshot.span_index.canonical_sha256, canonical_sha256(w.index_rows))
        self.assertEqual(snapshot.input_bindings, {
            "record": frozen.sha((w.repo / IndexedWorld.RECORD).read_bytes()),
            "span_index": canonical_sha256(w.index_rows)})
        self.assertNotIn("span_index", reader.PRODUCTION_INPUTS)
        self.assertFalse((ROOT / "docs/process/cadence/looks/lm-inst-01.span-index.schema.json").exists())
        for label, edit in (("no member", lambda world, record: record.pop("span_index")),
                            ("an empty list", lambda world, record: record.update(span_index=[])),
                            ("not a list", lambda world, record: record.update(span_index={"rows": []}))):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                with self.assertRaisesRegex(reader.Refusal, "the input record holds no non-empty span_index list"):
                    reader.Snapshot(indexed(Path(base).resolve(), edit_record=edit).repo, INST, "stage1")

    def refused(self, pattern, **seams):
        with tempfile.TemporaryDirectory() as base:
            w = indexed(Path(base).resolve(), **seams)
            with self.assertRaisesRegex(reader.Refusal, pattern):
                gates(w.repo)

    def test_register_row_1_refusals_name_the_span_and_the_row(self):
        target, other = attempt_of(SAMPLED), "f2-inst-03/L002"

        def row(rows, attempt=target):
            return next(item for item in rows if item["attempt_id"] == attempt)

        def receipt_edit(change):
            def edit(world, attempt, receipt):
                if attempt == target:
                    change(receipt)
            return edit

        def drop_row(world, rows):
            rows.remove(row(rows, attempt_of(other)))

        def second_row(world, rows):
            rows.append(dict(row(rows)))

        def other_leg(world, rows):
            row(rows, attempt_of(other)).update(attempt_id="cq-f2-inst-03-l003-a1", legs=["L003"])

        def issued_kit(world, rows):              # the index still says what was issued
            row(rows).update(kit_id="f2-inst-02")

        def kit_digest(world, rows):
            row(rows).update(kit_sha256="7" * 64, kit_sha256_printed=[{"item": row(rows)["issue_item"]["number"],
                                                                       "text": "77777777…7777"}])

        def check_number(world, rows):
            row(rows)["check_item"]["number"] += 100

        def printed_digit(world, rows):
            printed = row(rows)["offload_manifest_sha256_printed"]
            row(rows)["offload_manifest_sha256_printed"] = ("0" if printed[0] != "0" else "1") + printed[1:]

        def file_count(world, rows):
            row(rows)["offload_manifest_files_printed"] += 1
        cases = {
            "missing row": (rf"{other}: the roster leg has no span index row", {"edit_index": drop_row}),
            "two rows for one attempt": (rf"{target}: two span index rows", {"edit_index": second_row}),
            "a roster that differs in a leg": (rf"{other}: the roster leg has no span index row",
                                               {"edit_index": other_leg}),
            "another kit": (rf"{target}: .*row 2 \(kit\)", {
                "edit_receipt": receipt_edit(lambda receipt: receipt["kit"].update(campaign_id="f2-inst-03")),
                "edit_index": issued_kit}),
            "a wrong kit digest": (rf"{target}: .*row 3 \(kit sha256\)", {"edit_index": kit_digest}),
            "a wrong pin": (rf"{target}: .*row 4 \(frozen pin\)",
                            {"edit_index": lambda world, rows: row(rows).update(frozen_pin="9" * 40)}),
            "started before the issue": (rf"{target}: .*row 6 .*started", {
                "edit_receipt": receipt_edit(lambda receipt: receipt["started"].update(epoch_s=ISSUED - 1))}),
            "started after the Check": (rf"{target}: .*row 6 .*started", {
                "edit_receipt": receipt_edit(lambda receipt: receipt["started"].update(epoch_s=ISSUED + 10_001))}),
            # RL-232 section 2.2: row 6 refuses another window, two windows and none.
            "another window": (rf"{target}: .*row 6 .*one window the Check item printed", {
                "edit_receipt": receipt_edit(lambda receipt: receipt.update(batch_windows=["02:00-02:35"]))}),
            "two windows": (rf"{target}: .*row 6 .*one window the Check item printed", {
                "edit_receipt": receipt_edit(lambda receipt: receipt.update(batch_windows=[WINDOW, "02:00-02:35"]))}),
            "no window": (rf"{target}: .*row 6 .*one window the Check item printed", {
                "edit_receipt": receipt_edit(lambda receipt: receipt.update(batch_windows=[]))}),
            "another Check item": (rf"{target}: .*row 7 .*different Check items", {"edit_index": check_number}),
            "a broken manifest-digest chain": (rf"{target}: .*row 7 .*printed character", {"edit_index": printed_digit}),
            # RL-232 section 2.3: row 7 refuses a wrong line count with both digests right.
            "a wrong line count": (rf"{target}: .*row 7 .*line count", {"edit_index": file_count}),
        }
        for label, (pattern, seams) in cases.items():
            with self.subTest(label):
                self.refused(pattern, **seams)

    def test_the_match_row_by_row(self):
        index = load_index(index_row())
        row = index.for_directory("cq-f2-inst-02-l003-l004-a1")
        receipt = {"kit_id": "f2-inst-02", "kit_sha256": "a" * 64, "runner_pin": "b" * 40, "legs": ["L003", "L004"],
                   "started_epoch_s": 50, "batch_windows": ["02:00-02:35"]}
        chain = "c" * 8 + "0" * 52 + "c" * 4
        match = dict(directory="cq-f2-inst-02-l003-l004-a1", kit_sha256="a" * 64, kit_pin="b" * 40,
                     receipt_sha256="d" * 64, pinned=("d" * 64, chain, 9, "cccccccc…cccc", 41))
        self.assertEqual(spans.match_span(row, receipt=receipt, **match), ("cq-f2-inst-02-l003-l004-a1", 1))
        self.assertEqual(index.for_directory("cq-f2-inst-02-l003-l004-a1-20261119T215600Z"), row)
        for label, change, pattern in (
                ("out of order", {"receipt": dict(receipt, legs=["L004", "L003"])}, r"row 5 \(leg IDs in order\)"),
                ("another receipt", {"receipt_sha256": "e" * 64}, r"row 7 .*offload manifest lists"),
                ("no pins", {"pinned": None}, r"row 7 .*pins no inputs"),
                ("another manifest", {"pinned": ("d" * 64, "f" * 64, 9, "cccccccc…cccc", 41)}, r"row 7 .*printed character"),
                ("one line fewer", {"pinned": ("d" * 64, chain, 9, "cccccccc…cccc", 40)}, r"row 7 .*line count")):
            with self.subTest(label):
                arguments = dict(match, receipt=receipt)
                arguments.update(change)
                with self.assertRaisesRegex(reader.Refusal, "cq-f2-inst-02-l003-l004-a1: .*" + pattern):
                    spans.match_span(row, **arguments)
        with self.assertRaisesRegex(reader.Refusal, r"row 1 .*0 index rows fit"):
            index.for_directory("cq-f2-inst-02-l003-l004-a1-yesterday")

    def test_index_rows_are_typed_and_closed(self):
        self.assertEqual(set(load_index(index_row()).rows), {"cq-f2-inst-02-l003-l004-a1"})
        piece1 = index_row(attempt_id="cq-f2-inst-p1-a1", kit_id="f2-inst-01", legs=["L001", "L002", "L003"])
        self.assertEqual(spans.attempt_number("cq-f2-inst-p1-a1"), 1)
        self.assertEqual(set(load_index(piece1).rows), {"cq-f2-inst-p1-a1"})
        for label, row in (
                ("prose attempt", index_row(attempt_id="f2-inst-02 L003-L004")),
                ("not the launcher's name for its legs", index_row(attempt_id="cq-f2-inst-02-l003-a1")),
                ("another kit's name", index_row(attempt_id="cq-f2-inst-03-l003-l004-a1")),
                ("short digest", index_row(kit_sha256="a" * 12)),
                ("short pin", index_row(frozen_pin="2d347f721")),
                ("a gap in the legs", index_row(attempt_id="cq-f2-inst-02-l003-l005-a1", legs=["L003", "L005"])),
                ("legs out of kit order", index_row(attempt_id="cq-f2-inst-02-l004-l003-a1", legs=["L004", "L003"])),
                ("Check before issue", index_row(check_item={"number": 9, "issued_epoch_s": 5})),
                ("Check numbered before issue", index_row(check_item={"number": 4, "issued_epoch_s": 90})),
                ("untyped item", index_row(issue_item=5)),
                ("a printed kit digest that differs", index_row(kit_sha256_printed=[{"item": 5, "text": "aaaaaaab…aaaa"}])),
                ("a printed kit digest of another item", index_row(kit_sha256_printed=[{"item": 7, "text": "a" * 64}])),
                ("no printed kit digest", index_row(kit_sha256_printed=[])),
                ("prose digest", index_row(offload_manifest_sha256_printed="see the Check")),
                ("no file count", index_row(offload_manifest_files_printed=0)),
                ("prose window", index_row(batch_window_check_printed="2 am")),
                ("an extra member", index_row(note="x")),
                ("the old index format", {key: value for key, value in index_row(leg_ids=["L003", "L004"]).items()
                                         if key != "legs"})):
            with self.subTest(label), self.assertRaises(reader.Refusal):
                load_index(row)
        with self.assertRaisesRegex(reader.Refusal, "in two span index rows"):
            load_index(index_row(), index_row(attempt_id="cq-f2-inst-02-l004-a1", legs=["L004"],
                                              check_item={"number": 11, "issued_epoch_s": 95}))
        with self.assertRaisesRegex(reader.Refusal, "Check item is named by two"):
            load_index(index_row(), index_row(attempt_id="cq-f2-inst-02-l005-a1", legs=["L005"]))
        with self.assertRaisesRegex(reader.Refusal, "carries two digests"):
            load_index(index_row(), index_row(attempt_id="cq-f2-inst-02-l005-a1", legs=["L005"], kit_sha256="e" * 64,
                                              kit_sha256_printed=[{"item": 5, "text": "e" * 64}],
                                              check_item={"number": 11, "issued_epoch_s": 95}))

    def test_a_record_other_than_the_pinned_one_refuses(self):
        def other_bytes(world, manifest):
            manifest["inputs"]["record"]["sha256"] = "5" * 64
        w = indexed(self.base, edit_manifest=other_bytes)
        with self.assertRaisesRegex(reader.Refusal, "inputs.record differs from the sha256 the manifest pins"):
            reader.Snapshot(w.repo, INST, "stage1")

    def test_an_index_row_with_no_receipt_refuses(self):
        def extra(world, rows):
            like = next(item for item in rows if item["kit_id"] == "f2-inst-03")
            rows.append(dict(like, attempt_id="cq-f2-inst-03-l009-a1", legs=["L009"],
                             check_item={"number": 999, "issued_epoch_s": ISSUED + 10_000}))
        self.refused(r"cq-f2-inst-03-l009-a1: span index row has no receipt", edit_index=extra)


def decoded(value):
    """``value`` as stage 1 decodes a record's bytes."""
    return reader.decode(frozen.wire(value), parse_float=Decimal)


class PinAFrontEnd(builder.Scratch):
    """RL-233 section 1: stage 1 parses pin A's own receipt and leg record by section 1.3's table, refuses by
    sections 1.2 and 1.4, and reads a leg that did not complete by section 1.5. Every record is invented, in the
    shape pin A's writer lines give (scripts/cadence_legs_runner.py at 2d347f721: 317-323, 396, 413-416, 433-437,
    504-508, 551-560)."""
    SPAN = "cq-f2-inst-02-l003-l004-a1"
    TYPED = {"kit_id": "f2-inst-02", "kit_sha256": "a" * 64, "runner_pin": "b" * 40, "legs": ["L003", "L004"],
             "power_mode": "Automatic"}
    PLAN = {"prefill_tokens": 2000, "decode_tokens": 128}

    def op(self, leg="L003", **changes):
        return dict({"leg_id": leg, "leg_status": "complete", "g0_outcome": "released",
                     "quiet_spans_ns": [[5, 600_000_000_005]], "loaded_flag": False, "decode_tokens": 128,
                     "decode_cap_reached": True, "prefill_tokens": 2003, "wall_s": 1200, "leg_budget_s": 1500,
                     "over_time_budget": False}, **changes)

    def records(self, ops=None, **typed):
        typed = dict(self.TYPED, **typed)
        ops = ops or {leg: self.op(leg) for leg in typed["legs"]}
        return pin_a_receipt(typed, ops), {leg: pin_a_leg_record(typed, op, self.PLAN) for leg, op in ops.items()}

    def receipt(self, record):
        return pin_a.receipt(decoded(record), span=self.SPAN, attempt=spans.attempt_number(self.SPAN))

    def leg(self, receipt, record, leg="L003"):
        return pin_a.leg(decoded(record), self.receipt(receipt)["leg_rows"].get(leg), leg, span=self.SPAN)

    def reasons(self, receipt, record, leg="L003"):
        op = self.leg(receipt, record, leg)
        return reader.eligibility_reasons(op, dict(self.receipt(receipt), power_mode=op["power_mode"]),
                                          self.PLAN["decode_tokens"])

    def refuses(self, member, call):
        with self.assertRaisesRegex(reader.Refusal, rf"^{self.SPAN}: pin-A record member {member}: "):
            call()

    def test_the_table_row_by_row(self):
        ops = {"L003": self.op("L003"), "L004": self.op("L004", loaded_flag=True, wall_s=1600, over_time_budget=True)}
        receipt, legs = self.records(ops)
        typed = self.receipt(receipt)
        # kit_id, kit_sha256, runner_pin and the roster: copied from kit.* and roster.
        self.assertEqual({name: typed[name] for name in ("kit_id", "kit_sha256", "runner_pin", "legs")},
                         {name: self.TYPED[name] for name in ("kit_id", "kit_sha256", "runner_pin", "legs")})
        # started and batch_windows: copied.
        self.assertEqual((typed["started_epoch_s"], typed["batch_windows"]), (Decimal("1800000060.5"), [WINDOW]))
        # attempt: the -a<N> of the index row's attempt ID. The receipt has none.
        self.assertNotIn("attempt", receipt)
        self.assertEqual(typed["attempt"], 1)
        self.assertEqual(pin_a.receipt(decoded(receipt), span="cq-f2-inst-02-l003-l004-a2", attempt=spans.attempt_number(
            "cq-f2-inst-02-l003-l004-a2"))["attempt"], 2)
        # closed and fresh_soak: derived, below. Leg members: copied from result.*, the attempt and the spec.
        self.assertEqual((typed["closed"], typed["fresh_soak"]), (True, True))
        for leg, op in ops.items():
            projected = self.leg(receipt, legs[leg], leg)
            self.assertEqual({name: projected[name] for name in op}, op)
            self.assertEqual(projected["power_mode"], "Automatic")
        self.assertEqual(self.leg(receipt, legs["L004"], "L004")["runner_admitted"], False)
        self.assertEqual(self.reasons(receipt, legs["L003"]), [])
        self.assertEqual(self.reasons(receipt, legs["L004"], "L004"), ["loaded"])

    def test_closed_is_the_receipt_written_last_with_ended(self):
        receipt, _ = self.records()
        self.assertIs(self.receipt(dict(receipt, rc=2, span_result="partial", error="invented"))["closed"], True)
        self.assertIs(self.receipt({key: value for key, value in receipt.items() if key != "ended"})["closed"], False)
        self.assertIs(self.receipt(dict(receipt, ended=None))["closed"], False)

    def test_fresh_soak_is_one_soak_step_with_rc_0_before_the_first_leg_step_and_a_reference(self):
        receipt, _ = self.records()
        steps = receipt["steps"]
        soak = next(step for step in steps if step["name"] == "soak")
        self.assertIs(self.receipt(receipt)["fresh_soak"], True)
        waited = [steps[0], dict(soak, name="soak-blackout-wait"), dict(soak, name="before-soak-meter"), *steps[1:]]
        self.assertIs(self.receipt(dict(receipt, steps=waited))["fresh_soak"], True)
        for label, change in (
                ("no soak step", {"steps": [step for step in steps if step is not soak]}),
                ("two soak steps", {"steps": [steps[0], soak, soak, *steps[2:]]}),
                ("soak rc 1", {"steps": [steps[0], dict(soak, rc=1), *steps[2:]]}),
                ("soak rc null", {"steps": [steps[0], dict(soak, rc=None), *steps[2:]]}),
                ("soak rc false", {"steps": [steps[0], dict(soak, rc=False), *steps[2:]]}),
                ("soak after the first leg step", {"steps": [steps[0], *steps[2:], soak]}),
                ("soak after a leg's wait", {"steps": [steps[0], dict(soak, name="L003-blackout-wait"), soak, *steps[2:]]}),
                ("no soak reference", {"soak_reference": None}),
                ("an empty soak reference", {"soak_reference": ""}),
                ("steps not a list", {"steps": {"soak": soak}})):
            with self.subTest(label):
                self.assertIs(self.receipt(dict(receipt, **change))["fresh_soak"], False)

    def test_power_mode_is_automatic_only_for_the_integer_zero(self):
        receipt, legs = self.records()
        record = legs["L003"]
        self.assertEqual(self.leg(receipt, record)["power_mode"], "Automatic")
        for label, mode in (("high power", {"value": 2}), ("null value", {"value": None}), ("no value", {}),
                            ("null", None), ("text", {"value": "0"}), ("a float", {"value": 0.5}),
                            ("a boolean", {"value": False}), ("a bare integer", 0)):
            with self.subTest(label):
                other = dict(record, result=dict(record["result"], ac_powermode=mode))
                self.assertEqual(self.reasons(receipt, other), ["wrong_mode"])
        absent = dict(record, result={key: value for key, value in record["result"].items() if key != "ac_powermode"})
        self.assertEqual(self.reasons(receipt, absent), ["wrong_mode"])

    def test_wall_budget_and_the_over_time_flag(self):
        for wall, over in ((1499.75, False), (1500, False), (1500.25, True)):
            with self.subTest(wall=wall):
                receipt, legs = self.records({"L003": self.op(wall_s=wall), "L004": self.op("L004")})
                projected = self.leg(receipt, legs["L003"])
                self.assertEqual((projected["wall_s"], projected["leg_budget_s"], projected["over_time_budget"]),
                                 (Decimal(str(wall)), 1500, over))
                self.assertEqual(self.reasons(receipt, legs["L003"]), [])        # wall time judges nothing

    def test_receipt_refusals_name_the_span_and_the_member(self):
        receipt, _ = self.records()
        cases = {
            "schema": [{"schema": "joulewise.cadence_span_receipt.v2"}, {"schema": None}],
            "mock": [{"mock": True}, {"mock": None}, {"mock": 0}],
            "kit": [{"kit": None}, {"kit": dict(receipt["kit"], sha256=None)}, {"kit": dict(receipt["kit"], frozen_commit=7)}],
            "roster": [{"roster": None}, {"roster": []}, {"roster": ["L003", "L003"]}, {"roster": ["L003", "third"]}],
            r"started\.epoch_s": [{"started": None}, {"started": {"epoch_s": None}}, {"started": {"epoch_s": "noon"}}],
            "batch_windows": [{"batch_windows": None}, {"batch_windows": ["2 am"]}, {"batch_windows": [1314]}],
            "legs": [{"legs": None}, {"legs": [receipt["legs"][1], receipt["legs"][0]]}, {"legs": [receipt["legs"][1]]},
                     {"legs": ["L003"]}],
        }
        for member, changes in cases.items():
            for change in changes:
                with self.subTest(member=member, change=sorted(change)):
                    self.refuses(member, lambda: self.receipt(dict(receipt, **change)))
        without = {key: value for key, value in receipt.items() if key != "schema"}
        self.refuses("schema", lambda: self.receipt(without))
        self.refuses("schema", lambda: pin_a.kit_id(decoded(without), span=self.SPAN))
        self.assertEqual(pin_a.kit_id(decoded(receipt), span=self.SPAN), "f2-inst-02")

    def test_leg_refusals_name_the_span_and_the_member(self):
        receipt, legs = self.records()
        record = legs["L003"]

        def with_attempt(document, **changes):
            return dict(document, attempts=[dict(document["attempts"][0], **changes)])

        def row(**changes):
            rows = [dict(item) for item in receipt["legs"]]
            rows[0] = dict(rows[0], **changes) if "attempts" in changes or "budget_s" in changes or "summary" in changes \
                else with_attempt(rows[0], **changes)
            return dict(receipt, legs=rows)
        second = dict(record["attempts"][0], attempt=2)
        cases = (
            ("L003 schema", receipt, dict(record, schema="joulewise.cadence_leg_record.v2")),
            ("L003 spec.leg_id", receipt, dict(record, spec=dict(record["spec"], leg_id="L004"))),
            # Other than one attempt row, on either side; redone true (RLD:16396: never re-run).
            ("L003 leg record attempts", receipt, dict(record, attempts=[record["attempts"][0], second])),
            ("L003 leg record attempts", receipt, dict(record, attempts=[])),
            ("L003 receipt row attempts", row(attempts=[receipt["legs"][0]["attempts"][0], second]), record),
            (r"L003 leg record attempts\[0\]\.redone", receipt, with_attempt(record, redone=True)),
            (r"L003 receipt row attempts\[0\]\.redone", row(redone=True), record),
            (r"L003 leg record attempts\[0\]\.redone", receipt, with_attempt(record, redone=None)),
            # contaminated differing between the leg record and the receipt row (RLD:23050).
            (r"L003 attempts\[0\]\.contaminated", receipt, with_attempt(record, contaminated=True)),
            (r"L003 attempts\[0\]\.contaminated", row(contaminated=True), record),
            (r"L003 leg record attempts\[0\]\.contaminated", receipt, with_attempt(record, contaminated=None)),
            # The planner allowance: spec.budget_s, equal to the receipt row's.
            (r"L003 spec\.budget_s", receipt, dict(record, spec=dict(record["spec"], budget_s=1400))),
            (r"L003 spec\.budget_s", row(budget_s=1400), record),
            (r"L003 spec\.budget_s", receipt, dict(record, spec=dict(record["spec"], budget_s=None))),
            (r"L003 attempts\[0\]\.wall_s", receipt, with_attempt(record, wall_s=None)),
            ("L003 result", receipt, dict(record, result=None)),
            (r"L003 result\.leg_status", receipt, dict(record, result=dict(record["result"], leg_status=1))),
        )
        for member, receipt_document, leg_document in cases:
            with self.subTest(member=member):
                self.refuses(member, lambda: self.leg(receipt_document, leg_document))
        # A null or mistyped member on a complete leg.
        for member, bad in (("g0_outcome", [None, 3]), ("quiet_spans_ns", [None, "600 s", [[0]], [[9, 3]], [[0.5, 9.5]]]),
                            ("decode_tokens", [None, "128", 127.5, -1, True]), ("decode_cap_reached", [None, 1, "yes"]),
                            ("prefill_tokens", [None, "2003"])):
            for value in bad:
                with self.subTest(member=member, value=value):
                    other = dict(record, result=dict(record["result"], **{member: value}))
                    self.refuses(rf"L003 result\.{member}", lambda: self.leg(receipt, other))
        # A leg with no row in its span's receipt.
        self.refuses("L004 receipt row", lambda: pin_a.leg(decoded(legs["L004"]), None, "L004", span=self.SPAN))

    def test_a_leg_that_did_not_complete_reads_its_nulls_as_failed_checks(self):
        # RL-233 section 1.5: not a malformed record. not_qualified in RL-193 section 4's order, realised decode 0.
        stopped = self.op(leg_status="g0_unreleased", g0_outcome="timeout", quiet_spans_ns=[], decode_tokens=0,
                          decode_cap_reached=False, prefill_tokens=None)
        receipt, legs = self.records({"L003": stopped, "L004": self.op("L004")})
        record = legs["L003"]
        self.assertEqual((record["result"]["decode_tokens"], record["result"]["prefill_tokens"]), (None, None))
        projected = self.leg(receipt, record)
        self.assertEqual({name: projected[name] for name in stopped}, stopped)
        self.assertEqual(self.reasons(receipt, record), ["incomplete", "unreleased", "short_hold", "short", "cap_not_reached"])
        nulls = dict(record, result=dict(record["result"], leg_status=None, g0_outcome=None, quiet_spans_ns=None,
                                         decode_cap_reached=None))
        projected = self.leg(receipt, nulls)
        self.assertEqual((projected["leg_status"], projected["g0_outcome"], projected["quiet_spans_ns"],
                          projected["decode_tokens"], projected["decode_cap_reached"], projected["prefill_tokens"]),
                         ("", "", [], 0, False, None))
        self.assertEqual(self.reasons(receipt, nulls)[0], "incomplete")
        # A member that is there and mistyped is still a malformed record, on any leg.
        mistyped = dict(record, result=dict(record["result"], decode_tokens="none"))
        self.refuses(r"L003 result\.decode_tokens", lambda: self.leg(receipt, mistyped))

    def test_the_census_reads_pin_a_records_and_gives_the_fixtures_dispositions(self):
        w = indexed(self.base)
        receipt = frozen.read(w.repo / "ops" / attempt_of(SAMPLED) / "runner_receipt.json")
        self.assertEqual((receipt["schema"], "span_id" in receipt), (pin_a.RECEIPT_SCHEMA, False))
        snapshot, document, qualified, _ = gates(w.repo)
        self.assertTrue(snapshot.pin_a_records)
        self.assertEqual({key: row["disposition"] for key, row in document["positions"].items() if key in w.records},
                         {key: record[3] for key, record in w.records.items()})
        self.assertEqual({row["disposition"] for row in document["positions"].values()} - {"qualified"},
                         {"not_qualified:loaded", "not_qualified:short", "not_qualified:incomplete",
                          "dropped:queue_retired"})
        stopped = next(key for key, record in w.records.items() if record[3] == "not_qualified:incomplete")
        self.assertEqual(document["positions"][stopped]["reasons"],
                         ["incomplete", "unreleased", "short_hold", "short", "cap_not_reached"])
        builder.Schemas.check(self, "stage1_schema", document)

    def test_a_three_leg_span_takes_each_legs_index_from_the_receipts_roster(self):
        w = indexed(self.base, change="split", SAMPLE=("f2-inst-01/L001",))
        piece1 = "cq-f2-inst-p1-a1"
        self.assertEqual({w.spans[f"f2-inst-01/L00{n}"] for n in (1, 2, 3)}, {(piece1, piece1)})
        self.assertEqual(frozen.read(w.repo / "ops" / piece1 / "runner_receipt.json")["roster"], ["L001", "L002", "L003"])
        snapshot, document, _, _ = gates(w.repo)
        for index, leg in enumerate(("L001", "L002", "L003")):
            row = document["positions"][f"f2-inst-01/{leg}"]
            self.assertEqual((row["span_id"], row["attempt"], row["span_leg_index"]), (piece1, 1, index))
        self.assertEqual(snapshot.provenance[piece1]["legs"], ["L001", "L002", "L003"])

    def census_refuses(self, pattern, **seams):
        with tempfile.TemporaryDirectory() as base:
            w = indexed(Path(base).resolve(), **seams)
            snapshot = reader.Snapshot(w.repo, INST, "stage1")
            with self.assertRaisesRegex(reader.Refusal, pattern):
                reader.census(snapshot)
            return w

    def test_section_1_4_refusals_stop_the_census_and_give_no_leg_a_disposition(self):
        target, leg = attempt_of(SAMPLED), SAMPLED.split("/")[1]

        def on_receipt(change):
            def edit(world, attempt, receipt):
                if attempt == target:
                    change(receipt)
            return edit

        def on_leg(change):
            def edit(world, key, record):
                if key == SAMPLED:
                    change(record)
            return edit
        cases = {
            "mock not false": (rf"{target}: pin-A record member mock",
                               {"edit_receipt": on_receipt(lambda receipt: receipt.update(mock=True))}),
            "a second attempt row": (rf"{target}: pin-A record member {leg} leg record attempts", {
                "edit_leg_record": on_leg(lambda record: record["attempts"].append(dict(record["attempts"][0], attempt=2)))}),
            "redone": (rf"{target}: pin-A record member {leg} receipt row attempts\[0\]\.redone", {
                "edit_receipt": on_receipt(lambda receipt: receipt["legs"][0]["attempts"][0].update(redone=True))}),
            "contaminated differs": (rf"{target}: pin-A record member {leg} attempts\[0\]\.contaminated", {
                "edit_leg_record": on_leg(lambda record: record["attempts"][0].update(contaminated=True))}),
            "a null on a complete leg": (rf"{target}: pin-A record member {leg} result\.decode_tokens", {
                "edit_leg_record": on_leg(lambda record: record["result"].update(decode_tokens=None))}),
            "qualified but not admitted by the runner": (rf"{target}: pin-A record member {leg} summary\.admitted", {
                "edit_receipt": on_receipt(lambda receipt: receipt["legs"][0]["summary"].update(admitted=False))}),
            "qualified with no runner verdict": (rf"{target}: pin-A record member {leg} summary\.admitted", {
                "edit_receipt": on_receipt(lambda receipt: receipt["legs"][0].pop("summary"))}),
            "no fresh soak": (rf"^{target}: pin-A record member steps soak, soak_reference: no fresh soak", {
                "edit_receipt": on_receipt(lambda receipt: receipt.update(soak_reference=None))}),
            "not closed": ("receipt does not close its issued roster",
                           {"edit_receipt": on_receipt(lambda receipt: receipt.pop("ended"))}),
        }
        for label, (pattern, seams) in cases.items():
            with self.subTest(label):
                self.census_refuses(pattern, **seams)

    def test_section_1_2_with_inputs_only_pin_a_records_are_admitted(self):
        target = attempt_of(SAMPLED)

        def typed_receipt(world, attempt, receipt):
            if attempt == target:
                typed = world.records[SAMPLED][1]
                receipt.clear()
                receipt.update(typed, started_epoch_s=ISSUED + 60, batch_windows=[WINDOW])
                receipt.pop("span_id")

        def typed_leg(world, key, record):
            if key == SAMPLED:
                typed = world.records[SAMPLED][0]
                record.clear()
                record.update(typed)
        self.census_refuses(rf"{target}: pin-A record member schema: not a pin-A span receipt", edit_receipt=typed_receipt)
        self.census_refuses(rf"{target}: pin-A record member L001 schema: not a pin-A leg record", edit_leg_record=typed_leg)

    def test_a_refusal_writes_no_stage1_through_the_cli(self):
        def mock_run(world, attempt, receipt):
            if attempt == attempt_of(SAMPLED):
                receipt["mock"] = True
        w = indexed(self.base, edit_receipt=mock_run)
        code, out, err, events = frozen.invoke(w, "stage1")
        self.assertEqual((code, out), (2, b""))
        self.assertIn(f"{attempt_of(SAMPLED)}: pin-A record member mock: not false".encode(), err)
        self.assertFalse(w.stage.exists())
        self.assertFalse([event for event in events if event[0] == "open"], events)

    def test_without_an_index_a_pin_a_receipt_has_no_attempt_and_refuses(self):
        def pin_a_bytes(world, refs):
            if refs["key"] == "f2-inst-02/L001":
                typed = frozen.read(world.repo / refs["receipt"])
                op = frozen.read(world.repo / refs["leg_record"])
                frozen.put(world.repo / refs["receipt"], pin_a_receipt(typed, {"L001": op}))
        w = builder.world(self.base, edit=pin_a_bytes)
        with self.assertRaisesRegex(reader.Refusal, r"runner_receipt\.json: a pin-A receipt takes its attempt from the span index"):
            builder.census(w)


class ClosesBeforeALeg(builder.Scratch):
    """The four findings of the gate's review of fix round 2 (PR #986 at 587a05f86), each from the gate's own
    probe: a span pin A closed before one of its legs or before all of them, and a leg it stopped after a turn.
    The record shapes are the probe's. Here they pass through the real Snapshot: its pins, the seven-row index
    match and the lead's typed drop item in RUN_STATE.md."""
    SOLO = "f2-inst-03/L002"          # a one-leg span of the fixture layout
    LAST = "f2-inst-01/L003"          # the last leg of the three-leg span the "split" layout builds
    PIECE1 = "cq-f2-inst-p1-a1"
    SPLIT = {"change": "split", "SAMPLE": ("f2-inst-01/L001",)}

    def test_a_span_that_closed_between_legs_completes_stage_1(self):
        # Finding 1: two legs ran, the span closed, and the lead's typed item drops the third against the receipt.
        w = indexed(self.base, unrun=(self.LAST,), **self.SPLIT)
        receipt = frozen.read(w.repo / "ops" / self.PIECE1 / "runner_receipt.json")
        self.assertEqual((receipt["roster"], [row["leg_id"] for row in receipt["legs"]]),
                         (["L001", "L002", "L003"], ["L001", "L002"]))
        self.assertFalse((w.repo / "ops" / self.PIECE1 / "legs" / "L003").exists())
        snapshot, document, qualified, _ = gates(w.repo)
        positions = document["positions"]
        self.assertEqual(positions[self.LAST], {"disposition": "dropped:ended_without_member", "loaded_flag": None,
                                                "drop": f"drops/{self.LAST}.json"})
        # The roster stays whole: it gives each leg that ran its index, and the evidence its three legs.
        for index, leg in enumerate(("L001", "L002")):
            row = positions[f"f2-inst-01/{leg}"]
            self.assertEqual((row["span_id"], row["span_leg_index"], row["disposition"]),
                             (self.PIECE1, index, w.records[f"f2-inst-01/{leg}"][3]))
        self.assertEqual(snapshot.provenance[self.PIECE1]["legs"], ["L001", "L002", "L003"])
        self.assertNotIn(self.LAST, qualified)
        self.assertEqual(document["counts"], {"n_legs": sum(record[3] == "qualified" for record in w.records.values())})
        self.assertEqual(document["by_kit"]["f2-inst-01"]["reasons"]["dropped"]["ended_without_member"], 1)
        builder.Schemas.check(self, "stage1_schema", document)

    def test_a_receipt_row_with_no_leg_record_establishes_no_drop(self):
        # A stop inside a leg leaves a receipt row and no leg record. That shape is before the research lead
        # (ruling-4); until it rules, the position is not unrun and its drop refuses, as in round 2.
        def stopped_inside(world, attempt, receipt):
            if attempt == self.PIECE1:
                receipt["legs"].append({"leg_id": "L003", "attempts": [], "budget_s": receipt["legs"][0]["budget_s"]})
                receipt["steps"].append(pin_a_step("L003.a1", 30, rc=3))
        w = indexed(self.base, unrun=(self.LAST,), edit_receipt=stopped_inside, **self.SPLIT)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        with self.assertRaisesRegex(reader.Refusal, "drop witness does not establish this position as unrun"):
            reader.census(snapshot)
        self.assertEqual((snapshot.positions, snapshot.provenance), (None, None))

    def test_an_issued_position_with_no_receipt_row_is_terminal_only_as_an_authorized_drop(self):
        span, key = "cq-f2-inst-01-l001-l002-a1", "f2-inst-01/L002"
        ran = {"f2-inst-01/L001": {"disposition": "qualified"}}
        reader._account_unrun({**ran, key: {"disposition": "dropped:ended_without_member"}}, {span: [key]})
        reader._account_unrun(ran, {span: ()})
        for label, positions in (("a member", {**ran, key: {"disposition": "not_qualified:incomplete"}}),
                                 ("absent", ran)):
            with self.subTest(label):
                with self.assertRaisesRegex(reader.Refusal, rf"^{span}: issued position {key} has no receipt row "
                                                             "and no authorized drop$"):
                    reader._account_unrun(positions, {span: [key]})

    def test_a_span_that_closed_with_no_member_owes_its_fresh_soak(self):
        # Finding 2: a receipt used as a drop witness also goes through the fresh-soak check.
        target = attempt_of(self.SOLO)

        def failed_plan(receipt):             # the gate's probe: the plan failed; no soak, no leg
            del receipt["soak_reference"]
            receipt.update(steps=[pin_a_step("plan", 1, rc=2), pin_a_step("restore", 2)], rc=2, span_result="failed")
        shapes = {"closed after a failed plan": failed_plan,
                  "no soak reference": lambda receipt: receipt.update(soak_reference=None),
                  "a soak that failed": lambda receipt: receipt["steps"][1].update(rc=1)}
        for label, change in shapes.items():
            with self.subTest(label):
                def edit(world, attempt, receipt, change=change):
                    if attempt == target:
                        change(receipt)
                w = indexed(self.base / label.replace(" ", "-"), unrun=(self.SOLO,), edit_receipt=edit)
                self.assertEqual(frozen.read(w.repo / "ops" / target / "runner_receipt.json")["legs"], [])
                snapshot = reader.Snapshot(w.repo, INST, "stage1")
                with self.assertRaisesRegex(reader.Refusal, rf"^{target}: pin-A record member steps soak, "
                                                             "soak_reference: no fresh soak for the issued span"):
                    reader.census(snapshot)
                self.assertEqual((snapshot.positions, snapshot.provenance), (None, None))

    def test_the_stage1_evidence_has_a_row_for_a_span_that_closed_with_no_member(self):
        # Finding 3: with its soak and its authorized drop the span is accepted, and the lead's span-by-span
        # comparison (RL-233 section 1.6) finds it in the evidence like every other row of the index.
        n = registered(self.base, unrun=(self.SOLO,))
        target = attempt_of(self.SOLO)
        snapshot, document = stage1_committed(n)
        self.assertEqual(document["positions"][self.SOLO]["disposition"], "dropped:ended_without_member")
        evidence = json.loads(n.evidence.read_bytes())
        index = {row["attempt_id"]: row for row in n.world.index_rows}
        self.assertIn(target, index)
        self.assertEqual(set(evidence["spans"]), set(index))
        receipt = n.repo / "ops" / target / "runner_receipt.json"
        self.assertEqual(evidence["spans"][target], {
            "span_id_source": "issued_item", "receipt": f"ops/{target}/runner_receipt.json",
            "receipt_sha256": frozen.sha(receipt.read_bytes()), "legs": ["L002"], "row7_sample": False,
            "issue_item": index[target]["issue_item"]["number"], "check_item": index[target]["check_item"]["number"],
            "batch_windows": [WINDOW]})
        schema = json.loads((ROOT / "docs/process/cadence/looks/lm-inst-01.stage1-evidence.schema.json").read_bytes())
        self.assertEqual(builder.schema_errors(evidence, schema, schema.get("$defs", {})), [])

    def test_the_row7_sample_may_not_name_a_span_with_no_member(self):
        w = indexed(self.base, unrun=(self.SOLO,), SAMPLE=(self.SOLO,))
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        with self.assertRaisesRegex(reader.Refusal, "the row-7 sample names a span with no member on the roster"):
            reader.census(snapshot)

    def test_a_leg_stopped_after_a_turn_realises_a_decode_of_zero(self):
        # Finding 4 (RL-233 section 1.5): pin A can write ``incomplete`` beside a token count. The predicates
        # read the copied count; the leg's realised decode is 0.
        target = attempt_of(SAMPLED)

        def stopped(world, key, record):
            if key == SAMPLED:
                record["result"].update(leg_status="incomplete", decode_tokens=31, decode_cap_reached=False)
                record["attempts"][0]["leg_status"] = "incomplete"

        def not_admitted(world, attempt, receipt):
            if attempt == target:
                receipt["legs"][0]["attempts"][0]["leg_status"] = "incomplete"
                receipt["legs"][0]["summary"]["admitted"] = False
        w = indexed(self.base, edit_leg_record=stopped, edit_receipt=not_admitted)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        document, qualified = reader.census(snapshot)
        row = document["positions"][SAMPLED]
        self.assertEqual((row["disposition"], row["reasons"]),
                         ("not_qualified:incomplete", ["incomplete", "short", "cap_not_reached"]))
        self.assertNotIn(SAMPLED, qualified)
        kit, kit_sha = reader._kits(snapshot)["f2-inst-02"]
        refs = next(refs for refs in snapshot.roster["rows"] if refs["key"] == SAMPLED)
        _, (op, _, _, _, detail) = reader._member(snapshot, refs, kit, kit_sha)
        self.assertEqual((op["decode_tokens"], detail["realised_decode_tokens"]), (31, 0))
        # A complete leg keeps its count.
        self.assertTrue(qualified)
        for op, _, _, _, detail in qualified.values():
            self.assertEqual(detail["realised_decode_tokens"], op["decode_tokens"])
            self.assertGreater(detail["realised_decode_tokens"], 0)


class GroupedPinAWorld(IndexedWorld):
    """The independent gate-r3b fixture: all 36 positions in 18 issued spans."""

    TRIPLE = tuple(f"f2-inst-01/L{leg:03}" for leg in (1, 2, 3))
    PAIR = tuple(f"f2-inst-03/L{leg:03}" for leg in (5, 6))
    PAIR_ATTEMPT = attempt_of(*PAIR)
    ZERO = "f2-inst-02/L004"
    zero_leg = None
    missing_drop = None
    receipt_differs_from_pin = False

    @staticmethod
    def layout(look):
        assert look == INST
        # Keep the frozen world's deliberately non-ordered rows.
        positions = [(1, 5)] + [(kit, leg) for kit in (1, 2, 3) for leg in range(1, 13)
                                if (kit, leg) not in {(1, 5), (1, 11), (1, 12)}]
        return [(kit, leg, 1, index % 10) for index, (kit, leg) in enumerate(positions)]

    def to_pin_a(self):
        by_position = {row["key"]: row for row in self.rows}
        for kit, sizes in ((1, (3, 2, 1, 2, 2, 2)), (2, (2,) * 6), (3, (2,) * 6)):
            first_leg = 1
            for size in sizes:
                legs = [f"L{leg:03}" for leg in range(first_leg, first_leg + size)]
                rows = [by_position[f"f2-inst-{kit:02}/{leg}"] for leg in legs]
                first = rows[0]["receipt"]
                path = self.repo / first
                frozen.put(path, dict(frozen.read(path), legs=legs))
                for row in rows[1:]:
                    shutil.rmtree((self.repo / row["receipt"]).parent)
                    row["receipt"] = first
                first_leg += size
        if self.zero_leg:
            op, receipt, plan, _ = self.records[self.zero_leg]
            op.update(leg_status="incomplete", decode_tokens=0, decode_cap_reached=False)
            self.records[self.zero_leg] = (op, receipt, plan, "not_qualified:incomplete")
            self.good.pop(self.zero_leg)
        super().to_pin_a()
        if self.receipt_differs_from_pin:
            path = self.repo / "ops" / self.PAIR_ATTEMPT / "runner_receipt.json"
            path.write_bytes(path.read_bytes() + b"\n")

    def end_without_member(self, refs, receipt_path):
        key = refs["key"]
        if key == self.missing_drop:
            self.rows.remove(refs)
            del self.records[key]
            self.good.pop(key, None)
            return
        super().end_without_member(refs, receipt_path)


class IndexedEmptyCloses(builder.Scratch):
    TRIPLE, PAIR = GroupedPinAWorld.TRIPLE, GroupedPinAWorld.PAIR
    ATTEMPT = GroupedPinAWorld.PAIR_ATTEMPT

    def make_book(self, **options):
        with mock.patch.object(frozen, "layout", GroupedPinAWorld.layout):
            return registered(self.base, world_type=GroupedPinAWorld, **options)

    def check_evidence(self, n, document):
        evidence = frozen.read(n.evidence)
        index = {row["attempt_id"]: row for row in n.world.index_rows}
        self.assertEqual((len(n.world.index_rows), len(index)), (18, 18))
        self.assertEqual(set(evidence["spans"]), set(index))
        self.assertEqual(evidence["stage1_sha256"], frozen.sha(n.stage.read_bytes()))
        self.assertEqual(frozen.read(n.stage), document)
        sample = {n.world.spans[key][0] for key in n.world.SAMPLE}
        directories = dict(n.world.spans.values())
        for span, row in index.items():
            receipt = f"ops/{directories[span]}/runner_receipt.json"
            self.assertEqual(evidence["spans"][span], {
                "span_id_source": "issued_item", "receipt": receipt,
                "receipt_sha256": frozen.sha((n.repo / receipt).read_bytes()),
                "legs": row["legs"], "row7_sample": span in sample,
                "issue_item": row["issue_item"]["number"], "check_item": row["check_item"]["number"],
                "batch_windows": [row["batch_window_check_printed"]],
            })
        schema = frozen.read(ROOT / reader.CONTROL / f"{INST}.stage1-evidence.schema.json")
        self.assertEqual(builder.schema_errors(evidence, schema, schema.get("$defs", {})), [])

    def check_refusal(self, n, message):
        snapshot = reader.Snapshot(n.repo, INST, "stage1")
        with self.assertRaisesRegex(reader.Refusal, message):
            reader.census(snapshot)
        self.assertEqual((snapshot.positions, snapshot.provenance), (None, None))
        self.assertFalse(n.stage.exists() or n.evidence.exists())

    def check_empty_pair(self, n, dispositions):
        _, directory = n.world.spans[self.PAIR[0]]
        receipt = frozen.read(n.repo / "ops" / directory / "runner_receipt.json")
        self.assertEqual((receipt["roster"], receipt["legs"]), (["L005", "L006"], []))
        _, document = stage1_committed(n)
        self.assertEqual([document["positions"][key]["disposition"] for key in self.PAIR], dispositions)
        self.check_evidence(n, document)

    def test_partial_prefix_two_unrun_mixed_drop_witnesses(self):
        first, second, third = self.TRIPLE
        n = self.make_book(unrun=(second, third), queue_only=(second,))
        receipt = frozen.read(n.repo / "ops" / attempt_of(*self.TRIPLE) / "runner_receipt.json")
        self.assertEqual([row["leg_id"] for row in receipt["legs"]], ["L001"])
        self.assertEqual(receipt["roster"], ["L001", "L002", "L003"])
        self.assertEqual((receipt["legs_finished"], receipt["legs_planned"]), (1, 3))
        _, document = stage1_committed(n)
        positions = document["positions"]
        self.assertEqual((positions[first]["span_leg_index"], positions[first]["disposition"]), (0, "qualified"))
        self.assertEqual([positions[key]["disposition"] for key in (second, third)],
                         ["dropped:queue_retired", "dropped:ended_without_member"])
        self.check_evidence(n, document)

    def test_empty_pair_missing_reference_gets_named_refusal(self):
        def edit(world, attempt, receipt):
            if attempt == self.ATTEMPT:
                self.assertEqual(receipt["legs"], [])
                receipt["soak_reference"] = None
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR[:1], edit_receipt=edit)
        self.check_refusal(n, rf"^{self.ATTEMPT}: .*steps soak, soak_reference: no fresh soak")

    def test_empty_pair_mixed_witnesses_has_one_evidence_row(self):
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR[:1])
        self.check_empty_pair(n, ["dropped:queue_retired", "dropped:ended_without_member"])

    def test_empty_pair_final_queue_only_has_one_evidence_row(self):
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR)
        for key in self.PAIR:
            drop = frozen.read(n.repo / f"drops/{key}.json")
            self.assertIn("queue", drop)
            self.assertNotIn("receipt", drop)
        self.check_empty_pair(n, ["dropped:queue_retired"] * 2)

    def test_incomplete_with_explicit_zero_after_release(self):
        zero = GroupedPinAWorld.ZERO
        n = self.make_book(zero_leg=zero)
        snapshot, document = stage1_committed(n)
        row = document["positions"][zero]
        self.assertEqual(row["disposition"], "not_qualified:incomplete")
        self.assertEqual(row["reasons"], ["incomplete", "short", "cap_not_reached"])
        self.assertEqual(row["span_leg_index"], 1)
        kit, digest = reader._kits(snapshot)[zero.split("/")[0]]
        refs = next(item for item in snapshot.roster["rows"] if item["key"] == zero)
        _, (parsed, _, _, _, detail) = reader._member(snapshot, refs, kit, digest)
        self.assertEqual((parsed["decode_tokens"], detail["realised_decode_tokens"]), (0, 0))
        self.check_evidence(n, document)

    def test_stamped_empty_close_is_admitted_from_the_index(self):
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR, stamped=self.PAIR)
        self.assertEqual(n.world.spans[self.PAIR[0]], (self.ATTEMPT, self.ATTEMPT + STAMP))
        self.check_empty_pair(n, ["dropped:queue_retired"] * 2)

    def test_indexed_receipt_without_ended_is_not_an_empty_close(self):
        def remove_ended(world, attempt, receipt):
            if attempt == self.ATTEMPT:
                self.assertEqual(receipt["legs"], [])
                del receipt["ended"]

        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR, stamped=self.PAIR, edit_receipt=remove_ended)
        self.check_refusal(n, rf"^{self.ATTEMPT}: indexed receipt is not an empty close$")

    def test_one_position_missing_a_terminal_drop_refuses(self):
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR[:1], missing_drop=self.PAIR[1])
        self.check_refusal(n, rf"^{self.ATTEMPT}: issued position {self.PAIR[1]} has no receipt row "
                              "and no authorized drop$")

    def test_queue_only_empty_close_without_fresh_soak_refuses(self):
        def edit(world, attempt, receipt):
            if attempt == self.ATTEMPT:
                next(step for step in receipt["steps"] if step["name"] == "soak")["rc"] = 1
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR, edit_receipt=edit)
        self.check_refusal(n, rf"^{self.ATTEMPT}: .*steps soak, soak_reference: no fresh soak")

    def test_empty_close_with_receipt_bytes_differing_from_the_pin_refuses(self):
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR, receipt_differs_from_pin=True)
        self.check_refusal(n, "operational bytes differ from their Check-time pin")

    def test_empty_close_absent_from_index_refuses(self):
        def omit(world, rows):
            rows[:] = [row for row in rows if row["attempt_id"] != self.ATTEMPT]
        n = self.make_book(unrun=self.PAIR, queue_only=self.PAIR, edit_index=omit)
        self.check_refusal(n, "unlisted operational bundle for admitted kit")


class PinnedInputs(builder.Scratch):
    """RL-194 conditions 1 to 3, RL-194a section 1 and RL-194b, on a book whose manifest pins its inputs. Under
    RL-233 section 1.2 such a book holds pin A's records, so these moved here from the builder module."""

    def native_files(self, w, key):
        """One file of the leg's run bundle and its span's meter stream, as the verified copy holds them."""
        directory = w.copy / w.spans[key][1]
        return {"a bundle member": directory / "legs" / key.split("/")[1] / "runtime" / w.bundles[key].name
                / "power_trace.csv", "the meter stream": directory / "hazards" / "meter" / "stream-001.jsonl"}

    def test_pinned_census_scores_and_counts_mismatches(self):
        w = indexed(self.base)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        self.assertEqual(set(snapshot.input_spans), {directory for _, directory in w.spans.values()})
        document, qualified = reader.census(snapshot)
        self.assertEqual(document["counts"], {"n_legs": len(w.good)})
        sources = reader.verify_gates(snapshot, qualified)
        tables = reader.score(snapshot, sources, qualified, lambda: None)
        self.assertEqual(set(tables["hold"]), set(w.good))
        self.assertTrue(all(type(row["gpu_rail"]["mean_w"]) is float for row in tables["hold"].values()))
        self.assertTrue(all(type(row["dc_in"]["mean_w"]) is float for row in tables["hold"].values()))
        self.assertEqual(reader.interval_ledger_mismatches(tables), 0)
        # RL-234 section 2: the sources are pin A's files and nothing else. No file of the frozen fixtures' three
        # is in the copy, and stage 2 wrote none.
        for key in qualified:
            self.assertEqual(set(sources[key]), {"bundle", "streams"})
            self.assertEqual(tuple(sources[key]["bundle"]), pin_a.BUNDLE_MEMBERS)
        names = {path.name for path in w.copy.rglob("*") if path.is_file()}
        self.assertFalse(names & {"support.json", "dc_points.csv"}, names)      # `power_trace.csv` is pin A's own

    def test_a_changed_stream_fails_the_hash_only_verifier_before_the_census(self):
        for number, label in enumerate(("a bundle member", "the meter stream")):
            with self.subTest(label):
                w = indexed(self.base / str(number))
                stream = self.native_files(w, sorted(w.good)[0])[label]
                stream.write_bytes(stream.read_bytes() + b"9999,1\n")
                with mock.patch.object(reader, "census", side_effect=AssertionError("census ran")):
                    with self.assertRaises(verify.PinRefusal):
                        reader.Snapshot(w.repo, INST, "stage1")

    def test_a_stream_changed_after_the_verifier_refuses_at_its_stage2_open(self):
        for number, label in enumerate(("a bundle member", "the meter stream")):
            for phase in ("stage 2", "the stamps-only pass"):
                with self.subTest(label, phase=phase):
                    w = indexed(self.base / f"{number}-{phase[:5].strip()}")
                    snapshot, _, qualified, sources = gates(w.repo)
                    stream = self.native_files(w, sorted(qualified)[0])[label]
                    payload = stream.read_bytes()
                    stream.write_bytes(payload[:-2] + b"9\n")           # the same size, other bytes
                    with self.assertRaises(verify.PinRefusal):
                        if phase == "stage 2":
                            reader.score(snapshot, sources, qualified, lambda: None)
                        else:                                       # a custody failure is no leg's "site"
                            reader.stamps_pass(snapshot, sources, qualified)

    def test_a_native_file_the_copy_or_the_receipt_does_not_carry_refuses_at_the_gates(self):
        """Each bundle member and each receipt-listed stream is owed a pin and a line in the copy attestation, and
        a stream's pin is the sha256 its receipt lists. A file the look would open and nothing vouches for stops
        stage 1 too: no leg is scored round it."""
        key = SAMPLED

        def absent(world, key_, files):
            if key_ == key:
                del files["logs/runtime.log"]

        def another_stream(world, attempt, receipt):
            if attempt == attempt_of(key):
                next(item for item in receipt["feeds"]["meter"]["files"]
                     if item["path"].endswith("stream-001.jsonl"))["sha256"] = "5" * 64

        def no_bundle(world, key_, record):
            if key_ == key:
                record["result"]["bundle"] = "runs/another-name"
        cases = {"a member the copy does not hold": ({"edit_files": absent}, "copy verification omits a per-leg input"),
                 "a stream the receipt lists under another digest": ({"edit_receipt": another_stream},
                                                                     "differs from the sha256 its receipt lists"),
                 "a bundle of another name": ({"edit_leg_record": no_bundle}, "bundle")}
        for number, (label, (seams, pattern)) in enumerate(cases.items()):
            with self.subTest(label):
                w = indexed(self.base / str(number), **seams)
                snapshot = reader.Snapshot(w.repo, INST, "stage1")
                _, qualified = reader.census(snapshot)
                with self.assertRaisesRegex(reader.Refusal, pattern):
                    reader.verify_gates(snapshot, qualified)

    def test_a_receipt_passes_its_pin_before_it_is_decoded(self):
        def wrong_pin(world, document):
            span = document["spans"][0]
            next(item for item in span["files"] if item["path"] == "runner_receipt.json")["sha256"] = "0" * 64
            span["offload_manifest_sha256"] = offload_manifest_bytes_sha256(span)
            world.unpinned = f"ops/{span['span_id']}/runner_receipt.json"
        w = indexed(self.base, edit_pins=wrong_pin)

        def agree(root, raw):       # past the verifier, stage 1 still checks the bytes it is about to parse
            return frozen.wire({"status": "pass", "digests": {
                name: {"pinned_sha256": entry["sha256"], "observed_sha256": entry["sha256"]}
                for name, entry in verify.inventory(json.loads(raw)).items()}})
        with mock.patch.object(verify, "run_verifier", side_effect=agree):
            snapshot = reader.Snapshot(w.repo, INST, "stage1")
        seen, real = [], reader.decode

        def spy(payload, **options):
            seen.append(payload)
            return real(payload, **options)
        with mock.patch.object(reader, "decode", side_effect=spy):
            with self.assertRaisesRegex(reader.Refusal, "Check-time pin"):
                reader.census(snapshot)
        self.assertNotIn((w.repo / w.unpinned).read_bytes(), seen)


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
        self.assertEqual(evidence["span_index_sha256"], canonical_sha256(n.world.index_rows))
        self.assertEqual(evidence["input_record_sha256"], frozen.sha((n.repo / IndexedWorld.RECORD).read_bytes()))
        self.assertEqual({record["span_id_source"] for record in evidence["spans"].values()}, {"issued_item"})
        schema = json.loads((ROOT / "docs/process/cadence/looks/lm-inst-01.stage1-evidence.schema.json").read_bytes())
        self.assertEqual(builder.schema_errors(evidence, schema, schema.get("$defs", {})), [])
        # RL-233 section 3.1: a batch window in the evidence is HH:MM-HH:MM.
        span = next(iter(evidence["spans"]))
        for window in ("2 am", "13:14", "24:00-25:00", "13:14-13:15 "):
            other = dict(evidence, spans=dict(evidence["spans"], **{span: dict(evidence["spans"][span],
                                                                               batch_windows=[window])}))
            self.assertTrue(builder.schema_errors(other, schema, schema.get("$defs", {})), window)
        try:
            from jsonschema.validators import validator_for
        except ImportError:
            return
        self.assertTrue(validator_for(schema)(schema).is_valid(evidence))

    def test_a_half_bound_registered_manifest_passes_no_gate(self):
        # Six frozen cases (test_v2_native_inst_*) construct a Snapshot and a census on this layout from a
        # manifest with no inputs, so the refusal is at the gates: before stage 1 is written, before the
        # reservation, and before any scoring path is returned (RL-233 section 3.4).
        def without(name):
            def edit(world, manifest):
                section, _, member = name.partition(".")
                del manifest[section][member]
            return edit
        cases = {"no row-7 sample": (without("inputs.row7_sample"), "must pin its inputs"),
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

    def test_inputs_without_the_input_record_refuse_at_the_manifest(self):
        # RL-233 section 1.6: the one index is the record's. A manifest that pins inputs and no record has none.
        def edit(world, manifest):
            del manifest["inputs"]["record"]
        n = registered(self.base, edit_manifest=edit)
        with self.assertRaisesRegex(reader.Refusal, "final manifest validator refused"):
            reader.Snapshot(n.repo, INST, "stage1")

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
        self.assertEqual({path.name for path in n.private.iterdir()}, set(reader.CUSTODY_NAMES))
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
        # RL-233 section 4.2: the revision the reader's gate accepted. No description stage runs on cf0b47868.
        self.assertEqual(freeze2.READER_COMMIT, "308000f1e8376b90163001c2dbd0549eb48688fd")
        self.assertEqual(freeze2.READER_PATH, "joulewise/cadence_looks/manifest.py")
        self.assertEqual(freeze2.READER_SHA256, "3ab9b139e6844e4e75f2dbc70d6595ac7199ad12eeb8508c8db961542620512c")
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

    def test_row_7_is_the_input_records_member(self):
        """RL-234 section 7.2: one row7 entry per index span with a Q1 and a desk-final, a hand table on exactly
        the manifest's sample, and that sample the record's own. Nothing opens a referenced file."""
        sampled, other = attempt_of(SAMPLED), attempt_of("f2-inst-03/L002")

        def entry(record, attempt):
            return next(item for item in record["row7"]["records"] if item["span_id"] == attempt)

        def edit(change):
            return lambda world, record: change(record)
        cases = {
            "no row7 member": (lambda record: record.pop("row7"), "holds no row7 member"),
            "no records list": (lambda record: record["row7"].update(records={}), "holds no row7 member"),
            "a span with no entry": (lambda record: record["row7"]["records"].pop(), "not one entry per index span"),
            "an entry twice": (lambda record: record["row7"]["records"].append(dict(record["row7"]["records"][0])),
                               "not one entry per index span"),
            "entries out of index order": (lambda record: record["row7"]["records"].reverse(),
                                           "not one entry per index span, in index order"),
            "an entry for no index span": (lambda record: record["row7"]["records"][0].update(span_id="cq-x-l001-a1"),
                                           "not one entry per index span"),
            "no Q1": (lambda record: entry(record, other).update(q1=None), rf"{other} has no q1 reference"),
            "a Q1 with no digest": (lambda record: entry(record, other)["q1"].pop("sha256"),
                                    rf"{other} has no q1 reference"),
            "no desk-final": (lambda record: entry(record, sampled).pop("desk_final"),
                              rf"{sampled} has no desk_final reference"),
            "a hand table that is no reference": (lambda record: entry(record, sampled).update(hand_table="passed"),
                                                  rf"{sampled}: hand_table is not a reference"),
            "a sampled span with no hand table": (lambda record: entry(record, sampled).update(hand_table=None),
                                                  "hand_table is not on exactly the spans of inputs.row7_sample"),
            "a hand table off the sample": (
                lambda record: entry(record, other).update(hand_table=dict(entry(record, sampled)["hand_table"])),
                "hand_table is not on exactly the spans of inputs.row7_sample"),
            "another sample list": (lambda record: record["row7"].update(sample=[sampled, other]),
                                    "inputs.row7_sample is not the record's own sample"),
            "no sample list": (lambda record: record["row7"].pop("sample"),
                               "inputs.row7_sample is not the record's own sample"),
        }
        w = indexed(self.base / "ok")
        gates(w.repo)
        record = frozen.read(w.repo / w.RECORD)
        self.assertEqual([item["span_id"] for item in record["row7"]["records"]],
                         [row["attempt_id"] for row in record["span_index"]])
        self.assertEqual(record["row7"]["sample"], [sampled])
        for number, (label, (change, pattern)) in enumerate(cases.items()):
            with self.subTest(label):
                broken = indexed(self.base / str(number), edit_record=edit(change))
                with mock.patch.object(reader, "census", side_effect=AssertionError("census ran")):
                    with self.assertRaisesRegex(reader.Refusal, f"input record row7.*{pattern}"):
                        reader.Snapshot(broken.repo, INST, "stage1")

    def test_no_desk_projection_is_read_on_the_registered_route(self):
        """RL-234 section 7.2 drops ``ops/<dir>/<role>.json``: no position may name one, sampled or not, and the
        registered world holds none."""
        w = indexed(self.base / "ok")
        self.assertFalse([path for path in (w.repo / "ops").rglob("*.json") if path.stem in reader.DESK_RECORDS])
        for refs in frozen.read(w.repo / "roster.json")["rows"]:
            self.assertFalse(set(refs) & set(reader.DESK_RECORDS), refs)
        for number, key in enumerate((SAMPLED, "f2-inst-03/L002")):
            for role in reader.DESK_RECORDS:
                def carried(world, refs, key=key, role=role):
                    if refs["key"] == key:
                        path = Path(refs["receipt"]).parent / f"{role}.json"
                        frozen.put(world.repo / path, {"span_id": attempt_of(key), "passed": True, "final": True})
                        refs[role] = str(path)
                with self.subTest(key, role=role):
                    with self.assertRaisesRegex(reader.Refusal, "invalid position source inventory"):
                        gates(indexed(self.base / f"{number}-{role}", edit_refs=carried).repo)

    def test_a_manifest_with_no_sample_cannot_check_the_row_7_member(self):
        def unbound(world, manifest):
            del manifest["inputs"]["row7_sample"]
        w = indexed(self.base, edit_manifest=unbound)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        with self.assertRaisesRegex(reader.Refusal, r"inputs name no row-7 sample.*RL-234 section 7\.2"):
            reader.census(snapshot)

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
    """Gate M5 and RL-233 section 5: an enclosing earlier row covers a later query, and the rail sum integrates
    each triple by its positive overlap, as the GPU rail does, with no tolerance and no refusal."""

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
        # The ledger holds the recorded literal itself: membership is exact on what was written (RL-192).
        ledger = [list(row) for row in leg.meta["rail_intervals"]]
        if set(rails) == set(prints.RAILS):
            ledger = [[Decimal(start), row[1]] if row[0] == 300 else row for row in ledger]
        else:
            ledger = sorted(ledger + [[Decimal(start), 301]])
        leg.meta["rail_intervals"] = ledger

    def test_rl233_5_the_rail_sum_integrates_as_the_gpu_rail_does(self):
        # With CPU and ANE at zero the rail sum equals the pinned step-3 Trace on the GPU rows exactly, with dust
        # overlap and with gross overlap. Every number is a binary fraction, so the pinned reader's binary64
        # sum is exact and "exactly" is equality of doubles, not a tolerance.
        pinned = frozen.fixture_step3()
        for label, start in (("no overlap", "300"), ("dust", "299.9999997615814208984375"), ("gross", "299.5")):
            with self.subTest(label):
                leg = builder.one_leg(self.base / label)
                for number, row in enumerate(leg.rows[frozen.RAIL_FILE]):
                    if row["source"] == "powermetrics":
                        row["power_w"] = "0" if row["rail"] != "gpu_power" else str(8 + (number % 7) * 0.25)
                if label != "no overlap":
                    self.overlapped(leg, start, prints.RAILS)
                signal = leg.signal()
                trace = pinned.Trace(pinned.load_gpu_trace(str(leg.folder)))
                overlap = 300 - float(start)
                for a, b in ((0, 600), (290, 310), (299, 301), (299, 300.5), (298.5, 301.5)):
                    expected = trace.energy(a, b)
                    self.assertEqual(signal.energy("rail_sum", a, b), expected, (a, b))
                    self.assertEqual(signal.energy("gpu_rail", a, b), expected, (a, b))
                if overlap:
                    # The shared time is counted in both rows, as the pinned Trace counts it: its coverage
                    # "may exceed 1" (RL-185 section 4's reader, RLD:21093).
                    self.assertEqual(trace.coverage(299, 301), (2 + overlap) / 2)
                self.assertIsInstance(builder.report(leg)["hold"]["rail_sum"]["mean_w"], float)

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

        def inputs_without_record(world, manifest):
            del manifest["inputs"]["record"]

        def separate_index(world, manifest):          # RL-233 section 1.6: there is no index file of its own
            manifest["inputs"]["span_index"] = dict(manifest["inputs"]["record"])

        def repeated_sample(world, manifest):
            manifest["inputs"]["row7_sample"] *= 2

        def prose_sample(world, manifest):
            manifest["inputs"]["row7_sample"] = ["f2-inst-02 L005-L006"]

        def short_digest(world, manifest):
            manifest["freeze2"]["coefficients_sha256"] = "58977b06…075e"

        def unknown_slot(world, manifest):
            manifest["inputs"]["authority"] = "authority/freeze.json"
        for edit in (count_without_pins, pins_without_count, inputs_without_record, separate_index, repeated_sample,
                     prose_sample, short_digest, unknown_slot):
            with self.subTest(edit.__name__), self.assertRaises(dispatch.ManifestError):
                self.validate(edit)
