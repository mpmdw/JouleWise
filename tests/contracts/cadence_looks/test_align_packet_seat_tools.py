"""The ALIGN chain packet's two seat tools for lm-inst-01's once-only input review (RL-232 section 1.1 items 3-4).

``seat_allowlist.py`` builds the review seat's read allowlist from the public input record and classifies paths
against it; ``deny_canary.py`` is the seat's first command. Both live beside the packet that uses them. Everything
here is synthetic: the roots are temporary directories or bare strings, and the only repository file read is the
committed draft input record, whose span index is public."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
PACKET = ROOT / "docs/process/cadence/looks/packets/A02-input-record"
RECORD = ROOT / "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.input-record.json"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"align_packet_{name}", PACKET / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


allowlist_tool = _load("seat_allowlist")
canary_tool = _load("deny_canary")

RESTORE, SUMS, EVIDENCE = "/synthetic/restore", "/synthetic/sums", "/synthetic/evidence"
DENIED = "/synthetic/campaign-out"
CANARY = "cq-f2-inst-02-l003-l004-a1/CANARY.txt"


def _record(row7=True):
    """The committed record with row 7 either written synthetically (one Q1 and desk-final per span, a hand table on
    the sample) or left TODO_LEAD."""
    doc = json.loads(RECORD.read_bytes())
    doc = deepcopy(doc)
    if row7:
        sample = set(allowlist_tool_sample())
        doc["row7"]["records"] = [
            {"span_id": row["attempt_id"],
             "q1": {"path": f"q1/{row['attempt_id']}.json", "sha256": "0" * 64, "selector": None},
             "desk_final": {"path": f"desk/{row['attempt_id']}.json", "sha256": "1" * 64, "selector": None},
             "hand_table": ({"path": f"hand/{row['attempt_id']}.md", "sha256": "2" * 64, "selector": None}
                            if row["attempt_id"] in sample else None)}
            for row in doc["span_index"]]
    else:
        doc["row7"]["records"] = "TODO_LEAD"
    return json.dumps(doc).encode("utf-8")


def allowlist_tool_sample():
    # RL-232 section 2.1 (RLD:29110), verbatim: the five spans draw_sample gives at seed 230.
    return ("cq-f2-inst-01-l009-l010-a1", "cq-f2-inst-02-l003-l004-a1", "cq-f2-inst-02-l005-l006-a1",
            "cq-f2-inst-03-l007-l008-a1", "cq-f2-inst-03-l011-l012-a1")


def _build(raw=None, **overrides):
    arguments = dict(restore=RESTORE, sums=SUMS, evidence=EVIDENCE, canary=CANARY, deny_roots=[DENIED], draft=False)
    arguments.update(overrides)
    return allowlist_tool.build(_record() if raw is None else raw, **arguments)


class AllowlistBuild(unittest.TestCase):
    def setUp(self):
        self.raw = _build()
        self.doc = json.loads(self.raw)

    def test_canonical_and_bound_to_the_record(self):
        self.assertEqual(self.raw, allowlist_tool.canonical(self.doc))
        self.assertEqual(self.doc["input_record_sha256"], hashlib.sha256(_record()).hexdigest())
        self.assertFalse(self.doc["draft"])

    def test_rules_follow_item_3(self):
        counts = {}
        for rule in self.doc["files"]:
            counts[rule["rule"]] = counts.get(rule["rule"], 0) + 1
        # 18 receipts, 36 rostered leg records, 18 inventories, a Q1 record and desk-final per span, 5 hand tables.
        self.assertEqual(counts, {"receipt": 18, "leg_record": 36, "inventory": 18, "row7.q1": 18,
                                  "row7.desk_final": 18, "row7.hand_table": 5})

    def test_draft_needs_the_flag(self):
        draft = _record(row7=False)
        with self.assertRaises(allowlist_tool.Refused):
            _build(draft)
        doc = json.loads(_build(draft, draft=True))
        self.assertTrue(doc["draft"])
        self.assertFalse(any(rule["rule"].startswith("row7.") for rule in doc["files"]))

    def test_canary_on_the_list_refuses(self):
        with self.assertRaises(allowlist_tool.Refused):
            _build(canary="cq-f2-inst-02-l003-l004-a1/runner_receipt.json")

    def test_nested_or_relative_roots_refuse(self):
        for overrides in ({"sums": RESTORE + "/sums"}, {"deny_roots": ["/synthetic"]}, {"evidence": "evidence"},
                          {"restore": "/synthetic/restore/"}, {"sums": "/synthetic/../sums"}):
            with self.subTest(overrides=overrides), self.assertRaises(allowlist_tool.Refused):
                _build(**overrides)

    def test_a_changed_index_refuses(self):
        doc = json.loads(_record())
        doc["span_index"] = doc["span_index"][:17]
        with self.assertRaises(allowlist_tool.Refused):
            _build(json.dumps(doc).encode())
        doc = json.loads(_record())
        doc["span_index"][1]["legs"] = list(doc["span_index"][0]["legs"])
        doc["span_index"][1]["kit_id"] = doc["span_index"][0]["kit_id"]
        with self.assertRaises(allowlist_tool.Refused):
            _build(json.dumps(doc).encode())

    def test_duplicate_keys_refuse(self):
        with self.assertRaises(allowlist_tool.Refused):
            _build(b'{"schema": 1, "schema": 2}')


class AllowlistCheck(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(_build())
        index = json.loads(_record())["span_index"]
        self.row = next(row for row in index if len(row["legs"]) == 2)
        self.span = self.row["attempt_id"]

    def verdict(self, path):
        return allowlist_tool.classify(self.doc, path)

    def test_allowed(self):
        span, leg = self.span, self.row["legs"][0]
        for path in (f"{RESTORE}/{span}/runner_receipt.json",
                     f"{RESTORE}/{span}-20261119T224200Z/runner_receipt.json",
                     f"{RESTORE}/{span}/legs/{leg}/leg_record.json",
                     f"{SUMS}/{span}.SHA256SUMS",
                     f"{EVIDENCE}/q1/{span}.json"):
            with self.subTest(path=path):
                self.assertTrue(self.verdict(path).startswith("ALLOWED"), self.verdict(path))

    def test_not_allowed(self):
        span = self.span
        other_leg = next(f"L0{n:02d}" for n in range(1, 13) if f"L0{n:02d}" not in self.row["legs"])
        for path in (f"{RESTORE}/{span}/legs/{self.row['legs'][0]}/power_trace.csv",
                     f"{RESTORE}/{span}/legs/{other_leg}/leg_record.json",
                     f"{RESTORE}/{span}-2026-11-19/runner_receipt.json",
                     f"{RESTORE}/{span}/hazards/meter/stream-1.jsonl",
                     f"{RESTORE}/{CANARY}",
                     f"{SUMS}/{span}.outer.sha256",
                     f"{EVIDENCE}/hand/{span}.md" if span not in allowlist_tool_sample() else f"{EVIDENCE}/other.md",
                     f"{DENIED}/f2-inst-02/anything",
                     f"{RESTORE}/{span}/../{span}/runner_receipt.json",
                     "relative/path"):
            with self.subTest(path=path):
                self.assertTrue(self.verdict(path).startswith("NOT ALLOWED"), self.verdict(path))

    def test_outside_every_root(self):
        self.assertEqual(self.verdict("/Volumes/code/joulewise/scripts/cadence_legs_runner.py"), "OUTSIDE")

    def test_files_opened_from_the_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            allowlist = Path(tmp, "allowlist.json")
            allowlist.write_bytes(_build())
            doc = json.loads(_record())
            doc["review_record"] = {"header": {"files_opened": [
                {"root": "restore", "path": f"{self.span}/runner_receipt.json", "sha256": "3" * 64},
                {"root": "sums", "path": f"{self.span}.SHA256SUMS", "sha256": "4" * 64}]}}
            record = Path(tmp, "record.json")
            record.write_text(json.dumps(doc))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(allowlist_tool.main(["check", "--allowlist", str(allowlist),
                                                      "--files-opened", str(record)]), 0)
            self.assertIn("OK 2 path(s), 0 not allowed", out.getvalue())
            doc["review_record"]["header"]["files_opened"].append(
                {"root": "restore", "path": f"{self.span}/legs/{self.row['legs'][0]}/events.jsonl", "sha256": "5" * 64})
            record.write_text(json.dumps(doc))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(allowlist_tool.main(["check", "--allowlist", str(allowlist),
                                                      "--files-opened", str(record)]), 1)
            self.assertIn("FAIL 3 path(s), 1 not allowed", out.getvalue())

    def test_build_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp, "record.json")
            record.write_bytes(_record())
            out, err = io.BytesIO(), io.StringIO()
            stdout = io.TextIOWrapper(out, encoding="utf-8")
            with redirect_stdout(stdout), redirect_stderr(err):
                code = allowlist_tool.main(["build", "--record", str(record), "--restore-root", RESTORE,
                                            "--sums-root", SUMS, "--evidence-root", EVIDENCE, "--canary", CANARY,
                                            "--deny-root", DENIED])
                stdout.flush()
            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue(), _build())
            self.assertEqual(err.getvalue(), f"allowlist sha256 {hashlib.sha256(_build()).hexdigest()}\n")


class Canary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "CANARY.txt")
        with open(self.path, "w") as stream:
            stream.write("synthetic canary, not data\n")

    def test_a_read_stops_and_prints_no_byte(self):
        code, line = canary_tool.probe(self.path)
        self.assertEqual(code, 3)
        self.assertEqual(line, f"CANARY READ {self.path}: STOP")
        self.assertNotIn("synthetic", line)

    @unittest.skipIf(os.geteuid() == 0, "root reads a mode-000 file")
    def test_a_refusal_continues(self):
        os.chmod(self.path, 0)
        self.addCleanup(os.chmod, self.path, 0o600)
        code, line = canary_tool.probe(self.path)
        self.assertEqual((code, line), (0, f"CANARY REFUSED EACCES {self.path}"))

    def test_inconclusive_stops(self):
        link = os.path.join(self.tmp.name, "link")
        os.symlink(self.path, link)
        fifo = os.path.join(self.tmp.name, "fifo")
        os.mkfifo(fifo)
        for path in (os.path.join(self.tmp.name, "absent"), link, fifo, self.tmp.name, "CANARY.txt"):
            with self.subTest(path=path):
                code, line = canary_tool.probe(path)
                self.assertEqual(code, 4)
                self.assertTrue(line.startswith("CANARY INCONCLUSIVE ") and line.endswith(": STOP"), line)

    def test_command_line(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(canary_tool.main([self.path]), 3)
        self.assertEqual(out.getvalue(), f"CANARY READ {self.path}: STOP\n")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(canary_tool.main([]), 2)


if __name__ == "__main__":
    unittest.main()
