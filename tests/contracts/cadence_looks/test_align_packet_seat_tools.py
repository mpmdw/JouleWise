"""Exercise the packet tools with fabricated records, payloads and Git histories."""

from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from joulewise.cadence_looks import custody_pins, inst01_span_index as si
from tests.git_fixture import init_git_fixture

ROOT = Path(__file__).resolve().parents[3]
PACKET = ROOT / "docs/process/cadence/looks/packets"


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


allowlist_tool = _load(PACKET / "A02-input-record/seat_allowlist.py")
publication_tool = _load(PACKET / "cutoff_state.py")
digest = allowlist_tool.digest
encode = lambda doc: json.dumps(doc, sort_keys=True).encode("utf-8")


def synthetic():
    """A fabricated roster with the validator's required shape and sample, and bytes for each admitted path."""
    rows, chain, pins, evidence, reviewed = [], [], [], [], []
    directories, payload = {}, {}
    pairs = [[n, n + 1] for n in range(1, 13, 2)]
    for kit_number, kit in enumerate(si.KITS):
        groups = [[1, 2, 3], [4], *pairs[2:]] if kit_number == 0 else pairs
        kit_sha = digest(kit.encode())
        for position, numbers in enumerate(groups):
            legs = [f"L{n:03d}" for n in numbers]
            attempt = si.expected_attempt_id(kit, legs)
            directory = f"{attempt}-20261119T051500Z"
            directories[attempt] = directory
            issue = ([406, 449, 450, 451, 452, 453] if kit_number == 0
                     else [456, 457, 458, 459, 460, 461] if kit_number == 1
                     else [474, 475, 476, 477, 478, 479])[position]
            close = si.PIECE1_HAND_READ["check_item"] if attempt == si.PIECE1 else 540 + len(rows)
            epoch = si.PIECE1_HAND_READ["signed_issued_epoch_s"] + issue - 473
            names = [si.RECEIPT_ENTRY, *(f"legs/{leg}/leg_record.json" for leg in legs)]
            files = []
            for name in names:
                raw = encode({"synthetic": f"{attempt}/{name}"})
                payload[f"restore/{directory}/{name}"] = raw
                files.append({"path": name, "sha256": digest(raw), "size": len(raw)})
            sums = b"".join(f"{f['sha256']}  ./{f['path']}\n".encode() for f in files)
            sums_sha = digest(sums)
            payload[f"sums/{attempt}.SHA256SUMS"] = sums
            rows.append(dict(attempt_id=attempt, kit_id=kit, kit_sha256=kit_sha, frozen_pin=si.FROZEN_PIN,
                             legs=legs, kit_sha256_printed=[{"item": issue, "text": kit_sha}],
                             issue_item={"number": issue, "issued_epoch_s": epoch},
                             check_item={"number": close, "issued_epoch_s": epoch + 5},
                             offload_manifest_sha256_printed=f"{sums_sha[:8]}…{sums_sha[-5:]}",
                             offload_manifest_files_printed=len(files), batch_window_check_printed="12:34-12:35"))
            pin = dict(span_id=attempt, runner_commit=si.FROZEN_PIN, close_item=close, check_item=650,
                       offload_manifest_sha256=sums_sha)
            pins.append(dict(pin, files=files))
            reviewed.append(dict(pin, receipt_directory=directory, receipt_sha256=files[0]["sha256"],
                                 rows={str(n): "pass" for n in si.ROWS}))
            chain.append(dict(attempt_id=attempt, sums_sha256=sums_sha, sums_line_count=len(files),
                              marker_sha256=si.MISSING, marker_manifest_sha256=si.MISSING,
                              marker_enc_sha256=si.MISSING, outer_sha256_lines=si.MISSING,
                              original_directory=directory,
                              witnesses={name: {"source": "synthetic", "disposition": "unavailable"}
                                         for name in si.WITNESSES}))
            refs = {}
            for role in si.ROW7_ROLES:
                name = f"{role}/{attempt}.json"
                if role == "hand_table" and attempt not in si.DRAW_SAMPLE:
                    refs[role] = None
                else:
                    raw = encode({"synthetic": name})
                    payload[f"evidence/{name}"] = raw
                    refs[role] = {"path": name, "sha256": digest(raw), "selector": None}
            evidence.append(dict(span_id=attempt, **refs))
    launch = dict(schema=si.SCHEMA, look_id=si.LOOK_ID, status="draft", rulings=["synthetic"],
                  sources={"synthetic": "fixture"}, span_index=rows, arg_named_spans=[], chain=chain,
                  pins={"schema": custody_pins.SCHEMA, "spans": pins},
                  row7=dict(rule="synthetic", required_spans=[entry["attempt_id"] for entry in si.LOST],
                            seed=si.DRAW_SEED, sample=list(si.DRAW_SAMPLE), records=evidence,
                            piece1_hand_read=si.PIECE1_HAND_READ),
                  lost_positions=list(si.LOST), review_record=si.TODO_REVIEW_SEAT,
                  todo=[{"path": "$.review_record", "owner": si.TODO_REVIEW_SEAT, "what": "synthetic review"}])
    final = deepcopy(launch)
    final.update(status="final", todo=[])
    for entry in final["chain"]:
        entry["witnesses"]["original_directory"]["disposition"] = "agrees"
    opened = []
    for path, raw in payload.items():
        root, name = path.split("/", 1)
        opened.append({"root": root, "path": name, "sha256": digest(raw)})
    final["review_record"] = dict(
        header=dict(pin_list_sha256=si.canonical_sha256(launch["pins"]),
                    **{key: "a" * 64 for key in si.SEAT_PINS}, seat_model="gpt-6.2-sol", seat_family="openai",
                    command="synthetic guest commands", date="synthetic date", files_opened=opened),
        spans=reviewed,
        receipts=[dict(span_id=row["attempt_id"], verdict="admissible",
                       **{key: {"shape": "synthetic", "writer": "scripts/writer.py:1"} for key in si.F_KEYS})
                  for row in rows],
        sources=[dict(span_id=r["span_id"], desk_final_sha256=r["desk_final"]["sha256"],
                      desk_verdict="admissible", seat_verdict="admissible") for r in evidence],
        hand_tables=[dict(span_id=r["span_id"], desk_final_sha256=r["desk_final"]["sha256"],
                          hand_table_sha256=r["hand_table"]["sha256"], agreement="agrees")
                     for r in evidence if r["hand_table"] is not None],
    )
    return launch, final, directories, payload


class Allowlist(unittest.TestCase):
    def setUp(self):
        launch, self.final, dirs, self.payload = synthetic()
        closed_index = patch.object(si, "INDEX_SHA256", si.canonical_sha256(launch["span_index"]))
        closed_index.start()
        self.addCleanup(closed_index.stop)
        self.launch = encode(launch)
        self.dirs = encode(dirs)
        self.support = {"meta/launch-record.json": digest(self.launch), "meta/span-dirs.json": digest(self.dirs),
                        "meta/absent-roots.txt": digest(b"/Users/edr\n/Volumes/JW-EXT\n")}

    def inputs(self):
        return self.launch, self.dirs, allowlist_tool.manifest_bytes(self.support)

    def build(self, role="executing"):
        return allowlist_tool.staging_manifest(role, *self.inputs())[2]

    def check(self, final=None, manifest=None, pin=None):
        manifest = self.build() if manifest is None else manifest
        return allowlist_tool.check_account(*self.inputs(), manifest, pin or digest(manifest),
                                            encode(self.final if final is None else final))

    def test_separate_role_manifests(self):
        executing = allowlist_tool.load_manifest(self.build())
        reader = allowlist_tool.load_manifest(self.build("reader"))
        self.assertEqual(reader, self.support)
        self.assertEqual(executing, reader | {p: digest(raw) for p, raw in self.payload.items()})
        self.assertEqual(len([p for p in executing if p.endswith("runner_receipt.json")]), 18)
        self.assertEqual(len([p for p in executing if p.endswith("leg_record.json")]), 36)

    def test_primary_paths_need_independent_pins(self):
        self.support["restore/extra"] = "f" * 64
        with self.assertRaises(allowlist_tool.Refused):
            self.build()
        with self.assertRaises(allowlist_tool.Refused):
            self.build("reader")

    def test_support_binds_the_exact_staged_record_and_map(self):
        for name in ("meta/launch-record.json", "meta/span-dirs.json", "meta/absent-roots.txt"):
            with self.subTest(name=name):
                value = self.support.pop(name)
                with self.assertRaises(allowlist_tool.Refused):
                    self.build()
                self.support[name] = value

    def test_record_validator_and_exact_directory_map(self):
        launch = json.loads(self.launch)
        launch["row7"]["records"] = []
        with self.assertRaises(si.Refused):
            allowlist_tool.launch_inputs(encode(launch), self.dirs)
        launch["row7"]["records"] = si.TODO_LEAD
        launch["todo"].append({"path": "$.row7.records", "owner": si.TODO_LEAD, "what": "synthetic"})
        with self.assertRaises(allowlist_tool.Refused):
            allowlist_tool.launch_inputs(encode(launch), self.dirs)
        for dirs in (b"{}", self.dirs.replace(b"20261119", b"20261199"), self.dirs.replace(b"-a1-", b"-a1/")):
            with self.subTest(dirs=dirs[:50]), self.assertRaises(allowlist_tool.Refused):
                allowlist_tool.launch_inputs(self.launch, dirs)

    def test_manifest_format_and_collisions(self):
        one = self.build("reader")
        for raw in (b"", one[:-1], one + one, b"\n".join(reversed(one.splitlines())) + b"\n"):
            with self.assertRaises(allowlist_tool.Refused):
                allowlist_tool.load_manifest(raw)
        for names in (("meta/../escape",), ("meta/a", "meta/a/b"), ("meta/A/one", "meta/a/two")):
            raw = allowlist_tool.manifest_bytes({path: "0" * 64 for path in names})
            with self.subTest(names=names), self.assertRaises(allowlist_tool.Refused):
                allowlist_tool.load_manifest(raw)

    def test_account_checks_every_path_and_digest(self):
        self.assertEqual(self.check(), len(self.payload))
        for changed in ({"path": "offlist.json"}, {"sha256": "e" * 64}):
            final = deepcopy(self.final)
            final["review_record"]["header"]["files_opened"][0].update(changed)
            with self.assertRaisesRegex(allowlist_tool.Refused, "files_opened path or digest"):
                self.check(final)
        self.final["review_record"]["header"]["files_opened"] = []
        with self.assertRaises(si.Refused):
            self.check()

    def test_manifest_must_match_receipt_and_derived_bytes(self):
        with self.assertRaises(allowlist_tool.Refused):
            self.check(pin="c" * 64)
        with self.assertRaises(allowlist_tool.Refused):
            self.check(manifest=self.build("reader"))

    def test_final_is_bound_to_original_and_exact_map(self):
        final = deepcopy(self.final)
        final["rulings"] = ["different"]
        with self.assertRaisesRegex(allowlist_tool.Refused, "rulings"):
            self.check(final)
        launch = json.loads(self.launch)
        launch["chain"][0]["witnesses"]["marker"]["source"] = "another witness"
        self.launch = encode(launch)
        self.support["meta/launch-record.json"] = digest(self.launch)
        with self.assertRaisesRegex(allowlist_tool.Refused, "chain"):
            self.check()


class Publication(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name)
        init_git_fixture(self.repo, "-q")
        self.look = "lm-inst-01"
        self.path = self.repo / publication_tool.LOOK_PATHS[self.look]
        self.artifact = self.repo / "approved.json"
        self.payload = b'{"synthetic":"original"}\n'
        self.artifact.write_bytes(self.payload)
        self.c0 = self.commit()
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(self.payload)
        self.publication = self.commit()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=Synthetic", "-c",
                               "user.email=synthetic@example.invalid", "-c", "commit.gpgsign=false", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "synthetic")
        return self.git("rev-parse", "HEAD")

    def verify(self, tip, *, fetched=None, approved_sha=None, published_in=None):
        self.git("update-ref", publication_tool.MAIN_REF, fetched or tip)
        return publication_tool.on_main(look=self.look, sha256=approved_sha or digest(self.payload),
                                        tip=tip, repo=self.repo, published_in=published_in or self.publication,
                                        artifact=self.artifact)

    def test_both_look_paths_bind_the_publication_commit_and_blob(self):
        for self.look in publication_tool.LOOK_PATHS:
            with self.subTest(look=self.look):
                self.path = self.repo / publication_tool.LOOK_PATHS[self.look]
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_bytes(self.payload)
                self.publication = self.git("rev-parse", "HEAD") if self.look == "lm-inst-01" else self.commit()
                (self.repo / "later").write_text(self.look)
                tip = self.commit()
                code, line = self.verify(tip)
                self.assertEqual(code, 0, line)
                self.assertIn(f"blob {self.git('rev-parse', f'{tip}:{self.path.relative_to(self.repo)}')}", line)
                self.assertIn(f"publication commit {self.publication}", line)

    def test_absence_wrong_type_and_wrong_bytes_are_distinct(self):
        self.path.unlink()
        absent = self.commit()
        self.assertEqual(self.verify(absent)[0], 1)
        self.path.symlink_to(self.artifact)
        self.assertEqual(self.verify(self.commit())[0], 4)
        self.path.unlink()
        self.path.write_bytes(b"different")
        self.assertEqual(self.verify(self.commit())[0], 4)

    def test_stale_ref_or_unbound_commit_or_digest_refuses(self):
        self.assertEqual(self.verify(self.publication, fetched=self.c0)[0], 4)
        self.assertEqual(self.verify(self.publication, published_in=self.c0)[0], 4)
        self.assertEqual(self.verify(self.publication, approved_sha="a" * 64)[0], 4)
