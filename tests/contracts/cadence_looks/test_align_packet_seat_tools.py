"""Exercise the packet allowlist with fabricated records and payloads."""

from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from joulewise.cadence_looks import custody_pins, inst01_span_index as si

ROOT = Path(__file__).resolve().parents[3]
PACKET = ROOT / "docs/process/cadence/looks/packets"


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


allowlist_tool = _load(PACKET / "A02-input-record/seat_allowlist.py")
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
                    command="synthetic seat commands", date="synthetic date", files_opened=opened),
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
        self.support = {"meta/launch-record.json": digest(self.launch), "meta/span-dirs.json": digest(self.dirs)}

    def inputs(self):
        return self.launch, self.dirs, allowlist_tool.manifest_bytes(self.support)

    def build(self):
        return allowlist_tool.staging_manifest(*self.inputs())[2]

    def check(self, final=None, manifest=None, pin=None):
        manifest = self.build() if manifest is None else manifest
        return allowlist_tool.check_account(*self.inputs(), manifest, pin or digest(manifest),
                                            encode(self.final if final is None else final))

    def test_exact_copy_in_allowlist(self):
        executing = allowlist_tool.load_manifest(self.build())
        self.assertEqual(executing, self.support | {p: digest(raw) for p, raw in self.payload.items()})
        self.assertEqual(len([p for p in executing if p.endswith("runner_receipt.json")]), 18)
        self.assertEqual(len([p for p in executing if p.endswith("leg_record.json")]), 36)

    def test_primary_paths_need_independent_pins(self):
        self.support["restore/extra"] = "f" * 64
        with self.assertRaises(allowlist_tool.Refused):
            self.build()

    def test_support_binds_the_exact_staged_record_and_map(self):
        for name in ("meta/launch-record.json", "meta/span-dirs.json"):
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
        one = allowlist_tool.manifest_bytes(self.support)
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

    def test_manifest_must_match_launch_pin_and_derived_bytes(self):
        with self.assertRaisesRegex(allowlist_tool.Refused, "allowlist differs"):
            self.check(pin="c" * 64)
        entries = allowlist_tool.load_manifest(self.build())
        for label, different in (("subset", self.support), ("superset", entries | {"meta/extra": "f" * 64})):
            with self.subTest(label=label), self.assertRaisesRegex(allowlist_tool.Refused, "allowlist differs"):
                self.check(manifest=allowlist_tool.manifest_bytes(different))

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

    def test_other_valid_receipt_directory_refuses(self):
        launch = json.loads(self.launch)
        launch_entry = launch["chain"][0]
        final_entry = self.final["chain"][0]
        for entry in (launch_entry, final_entry):
            entry["original_directory"] = si.GONE
            entry["witnesses"]["original_directory"]["disposition"] = "unavailable"
        self.launch = encode(launch)
        self.support["meta/launch-record.json"] = digest(self.launch)
        review_span = self.final["review_record"]["spans"][0]
        review_span["receipt_directory"] = f"{review_span['span_id']}-20261119T051501Z"
        # The canonical record is still valid. Only the launched directory binding can refuse it.
        si.load_record(encode(self.final), final=True)
        with self.assertRaisesRegex(allowlist_tool.Refused, "receipt_directory is not the launched one"):
            self.check()


@unittest.skipUnless(shutil.which("bash") and shutil.which("shasum"), "copy-in commands require Bash and shasum")
class CopyIn(unittest.TestCase):
    def test_copy_in_lists_and_refuses_non_regular_entries(self):
        sandbox = (PACKET / "A02-input-record/04-sandbox.md").read_text()
        check = sandbox.split("```bash\n", 1)[1].split("```", 1)[0]
        with tempfile.TemporaryDirectory() as scratch:
            seat = Path(scratch)
            inputs = seat / "inputs"
            inputs.mkdir()
            admitted = inputs / "admitted"
            payload = b"synthetic\n"
            admitted.write_bytes(payload)
            target = seat / "synthetic-source"
            target.write_bytes(payload)
            allow = seat / "allow.sha"
            allow.write_bytes(allowlist_tool.manifest_bytes({admitted.name: digest(payload)}))

            def verify():
                return subprocess.run(["bash", "-c", check], cwd=seat, env={**os.environ, "allow": str(allow)},
                                      capture_output=True, text=True, timeout=10)

            self.assertEqual(verify().returncode, 0)
            for name in ("extra", "admitted"):
                entry = inputs / name
                if entry == admitted:
                    admitted.unlink()
                for kind in ("symlink", "FIFO"):
                    with self.subTest(name=name, kind=kind):
                        if kind == "symlink":
                            entry.symlink_to(target)
                        else:
                            os.mkfifo(entry)
                        result = verify()
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(f"non-regular inputs/{name}", result.stdout)
                        entry.unlink()
