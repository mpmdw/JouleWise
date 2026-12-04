"""The ALIGN chain packets' desk tools (PR #1006): the review seat's allowlist, canary and probe matrix for
lm-inst-01's once-only input review (RL-232 section 1.1 items 3-4), and the look-state tool for RL-230 section 3.4.

``seat_allowlist.py`` builds the review seat's read allowlist from the launch-time input record and checks the
seat's account against it. ``deny_canary.py`` is the seat's first command, its probe matrix and the lead's
rehearsal. ``cutoff_state.py`` checks a published look on ``main`` and decides in or out at a look's deadline.
Everything here is synthetic:

- records come from PR #988's own synthetic fixtures (the index closed at their own hash);
- roots are bare strings or temporary directories;
- every fixture file is a synthetic canary, sentinel or control;
- every Seatbelt answer comes from a fake policy, except the one call that shows the real witness opens nothing;
- every git history is a disposable repository of synthetic commits.

Round 3 ports the round-2 reviewer's probes: C1-C9 for the cutoff tool, D1-D3 for the canary."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

from tests.contracts.cadence_looks.test_inst01_span_index import Synthetic, final_record, si, synthetic_index
from tests.git_fixture import init_git_fixture

ROOT = Path(__file__).resolve().parents[3]
PACKET = ROOT / "docs/process/cadence/looks/packets/A02-input-record"


def _load(name, directory=PACKET):
    spec = importlib.util.spec_from_file_location(f"align_packet_{name}", directory / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


allowlist_tool = _load("seat_allowlist")
canary_tool = _load("deny_canary")
cutoff_tool = _load("cutoff_state", PACKET.parent)

RESTORE, SUMS, EVIDENCE = "/synthetic/restore", "/synthetic/sums", "/synthetic/evidence"
DENIED = "/synthetic/campaign-out"
REVIEW_TODO = {"path": "$.review_record", "owner": si.TODO_REVIEW_SEAT, "what": "synthetic: the seat's review (test)"}
WITNESS_TODO = {"path": "$.chain[*].witnesses", "owner": si.TODO_MAGISTRATE, "what": "synthetic: witnesses (test)"}
BEFORE_REVIEW = {"source": "synthetic: compared once the seat records its directory (test)",
                 "disposition": "unavailable"}
EPERM = PermissionError(errno.EPERM, "Operation not permitted")
EACCES = PermissionError(errno.EACCES, "Permission denied")


def _launch_of(final):
    """The final record as launched: review_record still TODO_REVIEW_SEAT, status draft, and each original_directory
    witness unavailable (nothing to compare it with until the seat records the directory it read)."""
    launch = deepcopy(final)
    launch.update(review_record=si.TODO_REVIEW_SEAT, status="draft", todo=[dict(REVIEW_TODO)])
    for entry in launch["chain"]:
        entry["witnesses"]["original_directory"] = dict(BEFORE_REVIEW)
    return launch


def _records():
    """(launch-time record, final record, span directories), each as bytes."""
    final = final_record(Synthetic())
    dirs = {span["span_id"]: span["receipt_directory"] for span in final["review_record"]["spans"]}
    return (json.dumps(_launch_of(final)).encode(), json.dumps(final).encode(),
            json.dumps(dirs, sort_keys=True).encode())


def _fixtures(dirs, row, restore=RESTORE, sums=SUMS, evidence=EVIDENCE):
    """The rehearsal's fixtures at representative places under the three roots: the canary and a control beside one
    span's receipt; a sentinel and a control in a leg directory, in a run bundle's directory, beside the inventories
    and in a span's row-7 evidence directory. Nothing under a deny root."""
    span_dir = f"{restore}/{dirs[row['attempt_id']]}"
    leg_dir = f"{span_dir}/legs/{row['legs'][0]}"
    places = {"leg": leg_dir, "bundle": f"{leg_dir}/run-bundle", "sums": sums,
              "desk": f"{evidence}/desk/{row['attempt_id']}"}
    return dict(canary=f"{span_dir}/CANARY-lm-inst-01-review.txt",
                controls=[f"{span_dir}/CONTROL-lm-inst-01-span.txt"]
                + [f"{where}/CONTROL-lm-inst-01-{tag}.txt" for tag, where in places.items()],
                sentinels=[f"{where}/SENTINEL-lm-inst-01-{tag}.txt" for tag, where in places.items()])


class _Records(unittest.TestCase):
    def setUp(self):
        synthetic_index(self)
        self.launch, self.final, self.dirs_raw = _records()
        self.dirs = json.loads(self.dirs_raw)
        self.rows = json.loads(self.launch)["span_index"]
        self.row = next(row for row in self.rows if len(row["legs"]) == 2)
        self.span_dir = f"{RESTORE}/{self.dirs[self.row['attempt_id']]}"
        self.fixtures = _fixtures(self.dirs, self.row)

    def build(self, raw=None, mode="launch", **overrides):
        """A launch allowlist (the canary only) by default; a rehearsal one with every fixture."""
        fixtures = dict(self.fixtures) if mode != "launch" else dict(canary=self.fixtures["canary"], controls=[],
                                                                      sentinels=[])
        arguments = dict(span_dirs_raw=self.dirs_raw, restore=RESTORE, sums=SUMS, evidence=EVIDENCE,
                         deny_roots=[DENIED], mode=mode, **fixtures)
        arguments.update(overrides)
        return allowlist_tool.build(self.launch if raw is None else raw, **arguments)


class AllowlistBuild(_Records):
    def test_canonical_and_bound_to_the_launch_record(self):
        raw = self.build()
        doc = json.loads(raw)
        self.assertEqual(raw, allowlist_tool.canonical(doc))
        self.assertEqual(doc["input_record_sha256"], hashlib.sha256(self.launch).hexdigest())
        self.assertEqual(doc["span_directories"], self.dirs)
        self.assertEqual((doc["mode"], doc["controls"], doc["sentinels"]), ("launch", [], []))
        self.assertEqual(doc["peer"], f"{self.span_dir}/runner_receipt.json")

    def test_rules_follow_item_3_each_with_its_exact_path(self):
        counts = {}
        doc = json.loads(self.build())
        for rule in doc["files"]:
            counts[rule["rule"]] = counts.get(rule["rule"], 0) + 1
            self.assertRegex(rule["path"], rule["pattern"])
        # A receipt and an inventory per span, a leg record per rostered leg, a Q1 record and desk-final per span,
        # and a hand table per span of the ruled sample.
        self.assertEqual(counts, {"receipt": 18, "leg_record": sum(len(row["legs"]) for row in self.rows),
                                  "inventory": 18, "row7.q1": 18, "row7.desk_final": 18,
                                  "row7.hand_table": len(si.DRAW_SAMPLE)})

    def test_a_launch_carries_no_control_or_sentinel(self):
        # Review finding 6 (round 2): a synthetic control is a readable file RL-232's list does not name.
        for overrides in ({"controls": self.fixtures["controls"][:1]}, {"sentinels": self.fixtures["sentinels"]}):
            with self.subTest(overrides=overrides), self.assertRaises(allowlist_tool.Refused):
                self.build(**overrides)
        rehearsal = json.loads(self.build(mode="rehearsal"))
        self.assertEqual(rehearsal["mode"], "rehearsal")
        self.assertEqual(rehearsal["controls"], sorted(self.fixtures["controls"]))

    def test_the_record_goes_through_its_own_validator(self):
        doc = json.loads(self.launch)
        doc["row7"]["records"] = []                                    # empty coverage
        with self.assertRaises(allowlist_tool.Refused):
            self.build(json.dumps(doc).encode())
        with self.assertRaises(allowlist_tool.Refused):
            self.build(json.dumps(doc).encode(), mode="draft")
        doc = json.loads(self.launch)
        outside = next(r for r in doc["row7"]["records"] if r["hand_table"] is None)
        outside["hand_table"] = {"path": "hand/out-of-sample.json", "sha256": "7" * 64, "selector": None}
        with self.assertRaises(allowlist_tool.Refused):                # a hand table outside the ruled sample
            self.build(json.dumps(doc).encode())
        doc = json.loads(self.launch)
        doc["span_index"] = doc["span_index"][:17]
        with self.assertRaises(allowlist_tool.Refused):
            self.build(json.dumps(doc).encode())

    def test_row7_unwritten_needs_draft_and_a_draft_is_marked(self):
        raw = json.dumps(Synthetic().doc).encode()                     # row 7, pins and review still TODO
        for mode in ("launch", "rehearsal"):
            with self.subTest(mode=mode), self.assertRaises(allowlist_tool.Refused):
                self.build(raw, mode=mode)
        draft = json.loads(self.build(raw, mode="draft"))
        self.assertEqual(draft["mode"], "draft")
        self.assertFalse(any(rule["rule"].startswith("row7.") for rule in draft["files"]))
        no_dirs = json.loads(self.build(span_dirs_raw=None, mode="draft"))
        self.assertEqual(no_dirs["mode"], "draft")
        self.assertFalse(any("path" in rule for rule in no_dirs["files"] if rule["rule"] == "receipt"))
        with self.assertRaises(allowlist_tool.Refused):
            self.build(span_dirs_raw=None)
        with self.assertRaises(allowlist_tool.Refused):
            self.build(mode="anything")

    def test_span_dirs_are_exact_and_complete(self):
        attempt = self.row["attempt_id"]
        other = next(row["attempt_id"] for row in self.rows if row["attempt_id"] != attempt)
        for change in ({attempt: None}, {attempt: f"{attempt}-2026-11-19"}, {attempt: f"x/{attempt}"},
                       {attempt: other}, {attempt: self.dirs[other]}, {"cq-synthetic-extra-a1": attempt}):
            dirs = dict(self.dirs, **change)
            dirs = {k: v for k, v in dirs.items() if v is not None}
            with self.subTest(change=change), self.assertRaises(allowlist_tool.Refused):
                self.build(span_dirs_raw=json.dumps(dirs).encode())

    def test_fixture_placement(self):
        f = self.fixtures
        leg_dir = f["sentinels"][0].rsplit("/", 1)[0]
        for mode, overrides in (
                ("launch", {"canary": f"{RESTORE}/CANARY-lm-inst-01-review.txt"}),       # not in a span directory
                ("launch", {"canary": f"{leg_dir}/CANARY-lm-inst-01-review.txt"}),       # not beside the receipt
                ("launch", {"canary": f"{self.span_dir}/canary.txt"}),                   # not the canary's name
                ("rehearsal", {"controls": f["controls"][1:]}),                           # no control beside it
                ("rehearsal", {"controls": []}),
                ("rehearsal", {"controls": f["controls"] + [f"{SUMS}/x/CONTROL-lm-inst-01-x.txt"]}),
                ("rehearsal", {"controls": f["controls"] + [f["controls"][0]]}),          # a control twice
                ("rehearsal", {"controls": f["controls"] + [f["canary"]]}),               # a control is the canary
                ("rehearsal", {"sentinels": f["sentinels"] + [f"{EVIDENCE}/SENTINEL-lm-inst-01-ev.txt"]}),
                ("rehearsal", {"sentinels": [f"{self.span_dir}/runner_receipt.json"]}),  # a real member's name
                ("rehearsal", {"sentinels": ["/elsewhere/SENTINEL-lm-inst-01-x.txt"]}),  # under no root
                ("rehearsal", {"sentinels": f["sentinels"] + [f"{DENIED}/SENTINEL-lm-inst-01-deny.txt"],
                               "controls": f["controls"] + [f"{DENIED}/CONTROL-lm-inst-01-deny.txt"]})):
            with self.subTest(mode=mode, overrides=overrides), self.assertRaises(allowlist_tool.Refused):
                self.build(mode=mode, **overrides)

    def test_nested_or_relative_roots_refuse(self):
        for overrides in ({"sums": RESTORE + "/sums"}, {"deny_roots": ["/synthetic"]}, {"evidence": "evidence"},
                          {"restore": "/synthetic/restore/"}, {"sums": "/synthetic/../sums"}):
            with self.subTest(overrides=overrides), self.assertRaises(allowlist_tool.Refused):
                self.build(**overrides)

    def test_duplicate_keys_refuse(self):
        with self.assertRaises(allowlist_tool.Refused):
            self.build(span_dirs_raw=b'{"a": 1, "a": 2}')

    def test_build_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            record, dirs = Path(tmp, "record.json"), Path(tmp, "dirs.json")
            record.write_bytes(self.launch)
            dirs.write_bytes(self.dirs_raw)
            base = ["build", "--record", str(record), "--span-dirs", str(dirs), "--restore-root", RESTORE,
                    "--sums-root", SUMS, "--evidence-root", EVIDENCE, "--canary", self.fixtures["canary"],
                    "--deny-root", DENIED]
            rehearsal = base + ["--rehearsal"]
            for control in self.fixtures["controls"]:
                rehearsal += ["--control", control]
            for sentinel in self.fixtures["sentinels"]:
                rehearsal += ["--sentinel", sentinel]
            for argv, expected in ((base, self.build()), (rehearsal, self.build(mode="rehearsal"))):
                out, err = io.BytesIO(), io.StringIO()
                stdout = io.TextIOWrapper(out, encoding="utf-8")
                with redirect_stdout(stdout), redirect_stderr(err):
                    code = allowlist_tool.main(argv)
                    stdout.flush()
                self.assertEqual(code, 0, err.getvalue())
                self.assertEqual(out.getvalue(), expected)
                self.assertEqual(err.getvalue(), f"allowlist sha256 {hashlib.sha256(expected).hexdigest()}\n")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(allowlist_tool.main(base + ["--rehearsal", "--draft"]), 2)
                self.assertEqual(allowlist_tool.main(base + ["--control", self.fixtures["controls"][0]]), 2)


class AllowlistCheck(_Records):
    def setUp(self):
        super().setUp()
        self.raw = self.build()
        self.doc = json.loads(self.raw)

    def verdict(self, path, doc=None):
        return allowlist_tool.classify(doc or self.doc, path)

    def test_allowed(self):
        span, leg = self.row["attempt_id"], self.row["legs"][0]
        record = next(r for r in json.loads(self.launch)["row7"]["records"] if r["span_id"] == span)
        for path in (f"{self.span_dir}/runner_receipt.json", f"{self.span_dir}/legs/{leg}/leg_record.json",
                     f"{SUMS}/{span}.SHA256SUMS", f"{EVIDENCE}/{record['q1']['path']}"):
            with self.subTest(path=path):
                self.assertTrue(self.verdict(path).startswith("ALLOWED"), self.verdict(path))
        rehearsal = json.loads(self.build(mode="rehearsal"))
        for control in self.fixtures["controls"]:
            self.assertEqual(self.verdict(control, rehearsal), "ALLOWED control")

    def test_not_allowed(self):
        span = self.row["attempt_id"]
        other_leg = next(leg for row in self.rows for leg in row["legs"] if leg not in self.row["legs"])
        unsampled = next(r["span_id"] for r in json.loads(self.launch)["row7"]["records"] if r["hand_table"] is None)
        for path in (f"{self.span_dir}/legs/{self.row['legs'][0]}/power_trace.csv",
                     f"{self.span_dir}/legs/{other_leg}/leg_record.json",
                     f"{RESTORE}/{span}/runner_receipt.json",                         # the bare attempt directory
                     f"{RESTORE}/{span}-20261120T000000Z/runner_receipt.json",        # a second candidate
                     f"{self.span_dir}/hazards/meter/stream-1.jsonl",
                     self.fixtures["canary"], *self.fixtures["controls"],             # no control in a launch
                     f"{SUMS}/{span}.outer.sha256",
                     f"{EVIDENCE}/desk/{unsampled}/hand_table.json",
                     f"{DENIED}/f2-inst-02/anything",
                     f"{self.span_dir}/../{self.dirs[span]}/runner_receipt.json",
                     "relative/path"):
            with self.subTest(path=path):
                self.assertTrue(self.verdict(path).startswith("NOT ALLOWED"), self.verdict(path))

    def test_outside_every_root(self):
        self.assertEqual(self.verdict("/Volumes/code/joulewise/scripts/cadence_legs_runner.py"), "OUTSIDE")

    def test_canary_and_sentinels_refused_by_name_before_any_rule(self):
        # A rule that would match everything does not admit the canary or a sentinel (the explicit checks decide).
        widened = json.loads(self.build(mode="rehearsal"))
        widened["files"].insert(0, {"rule": "receipt", "span_id": "any", "pattern": ".*"})
        self.assertEqual(allowlist_tool.classify(widened, self.fixtures["canary"]), "NOT ALLOWED the canary")
        for sentinel in self.fixtures["sentinels"]:
            self.assertEqual(allowlist_tool.classify(widened, sentinel), "NOT ALLOWED a sentinel")

    def run_check(self, *argv, launch=None, final=None):
        with tempfile.TemporaryDirectory() as tmp:
            paths = {}
            for name, data in (("allowlist", self.raw), ("launch", self.launch if launch is None else launch),
                               ("final", self.final if final is None else final)):
                paths[name] = Path(tmp, name + ".json")
                paths[name].write_bytes(data)
            argv = [str(paths[a[1:]]) if a.startswith("@") else a for a in argv]
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = allowlist_tool.main(["check", "--allowlist", str(paths["allowlist"]), *argv])
            return code, out.getvalue(), err.getvalue()

    def test_files_opened_of_the_final_record(self):
        code, out, _ = self.run_check("--launch-record", "@launch", "--files-opened", "@final")
        count = len(json.loads(self.final)["review_record"]["header"]["files_opened"])
        self.assertEqual((code, out.splitlines()[-1]), (0, f"OK {count} path(s), 0 not allowed"))

    def test_only_the_original_directory_witness_settles_after_launch(self):
        launch = json.loads(self.launch)
        for entry in launch["chain"]:
            entry["witnesses"] = si.TODO_MAGISTRATE                    # all three still the magistrate's at launch
        launch["todo"].append(dict(WITNESS_TODO))
        self.launch = json.dumps(launch).encode()
        self.raw = self.build()
        code, out, err = self.run_check("--launch-record", "@launch", "--files-opened", "@final")
        self.assertEqual(code, 0, err + out)
        launch = json.loads(_records()[0])
        launch["chain"][2]["witnesses"]["marker"]["source"] = "synthetic: another source (test)"
        self.launch = json.dumps(launch).encode()                      # the marker witness changed after launch
        self.raw = self.build()
        code, out, err = self.run_check("--launch-record", "@launch", "--files-opened", "@final")
        self.assertEqual((code, out), (2, ""), err)
        self.assertIn("member chain differs", err)

    def test_files_opened_names_a_file_off_the_list(self):
        final = json.loads(self.final)
        final["review_record"]["header"]["files_opened"].append(
            {"root": "restore", "path": f"{self.dirs[self.row['attempt_id']]}/legs/{self.row['legs'][0]}/"
                                        "power_trace.csv", "sha256": "5" * 64})
        code, out, _ = self.run_check("--launch-record", "@launch", "--files-opened", "@final",
                                      final=json.dumps(final).encode())
        self.assertEqual(code, 1)
        self.assertIn("1 not allowed", out)

    def test_files_opened_refusals(self):
        final = json.loads(self.final)
        empty = deepcopy(final)
        empty["review_record"]["header"]["files_opened"] = []
        changed = deepcopy(final)
        changed["rulings"] = changed["rulings"] + ["RL-999 (synthetic, test)"]   # valid, but not the launched one
        draft = deepcopy(final)
        draft["status"] = "draft"
        unrelated = {"schema": "something.else", "review_record": {"header": {"files_opened": [
            {"root": "restore", "path": f"{self.dirs[self.row['attempt_id']]}/runner_receipt.json"}]}}}
        cases = {
            "a path beside --files-opened": (("--launch-record", "@launch", "--files-opened", "@final",
                                              f"{self.span_dir}/runner_receipt.json"), None, None),
            "no launch record": (("--files-opened", "@final"), None, None),
            "a launch record the allowlist was not built from": (
                ("--launch-record", "@launch", "--files-opened", "@final"), self.launch + b" ", None),
            "an empty account": (("--launch-record", "@launch", "--files-opened", "@final"), None,
                                 json.dumps(empty).encode()),
            "a member changed after launch": (("--launch-record", "@launch", "--files-opened", "@final"), None,
                                              json.dumps(changed).encode()),
            "a record that is not final": (("--launch-record", "@launch", "--files-opened", "@final"), None,
                                           json.dumps(draft).encode()),
            "an unrelated document": (("--launch-record", "@launch", "--files-opened", "@final"), None,
                                      json.dumps(unrelated).encode()),
        }
        for name, (argv, launch, final_raw) in cases.items():
            with self.subTest(name):
                code, out, err = self.run_check(*argv, launch=launch, final=final_raw)
                self.assertEqual((code, out), (2, ""), err)
                self.assertTrue(err.startswith("REFUSED "), err)
                if name == "a member changed after launch":
                    self.assertIn("member rulings differs", err)

    def test_files_opened_refuses_a_draft_or_rehearsal_allowlist(self):
        for mode in ("draft", "rehearsal"):
            self.raw = self.build(mode=mode)
            code, _, err = self.run_check("--launch-record", "@launch", "--files-opened", "@final")
            with self.subTest(mode=mode):
                self.assertEqual(code, 2, err)
                self.assertIn(f"a {mode} allowlist is never the one launched", err)


# The canary, the policy rows and the matrix --------------------------------------------------------------------

class FakePolicy:
    """A synthetic Seatbelt answer for this process. ``data`` and ``meta`` are predicates on a path: True where the
    policy allows that operation. Everything else is denied. It records every path asked."""

    def __init__(self, data=lambda path: False, meta=lambda path: False, confined=True, available=True):
        self.data, self.meta, self.confined, self.available, self.asked = data, meta, confined, available, []

    def __call__(self, path):
        self.asked.append(path)
        if not self.available:
            return {"available": False, "confined": False, "denies": {}}
        return {"available": True, "confined": self.confined,
                "denies": {"file-read-data": not self.data(path), "file-read-metadata": not self.meta(path)}}


NO_PROFILE = FakePolicy(data=lambda path: True, meta=lambda path: True, confined=False)


def _witness(policy):
    return mock.patch.dict(canary_tool.WITNESSES, {"seatbelt": policy})


def _make(path, data, mode=0o444):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(data)
    os.chmod(path, mode)


class _Profile(unittest.TestCase):
    """A temporary directory with a synthetic profile file and its pin."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(self._cleanup)
        self.profile = os.path.join(self.dir, "profile.sb")
        Path(self.profile).write_bytes(b"(version 1) ; synthetic profile (test)\n")
        self.profile_sha = hashlib.sha256(Path(self.profile).read_bytes()).hexdigest()

    def _cleanup(self):
        for here, dirs, _ in os.walk(self.dir):
            for name in dirs:
                os.chmod(os.path.join(here, name), 0o700)
        subprocess.run(["rm", "-rf", self.dir], check=False)


class Canary(_Profile):
    """One probe row: the canary or a sentinel, with its baseline, under a fake policy."""

    def setUp(self):
        super().setUp()
        self.span = os.path.join(self.dir, "span")
        self.target = os.path.join(self.span, "CANARY-lm-inst-01-review.txt")
        self.control = os.path.join(self.span, "CONTROL-lm-inst-01-span.txt")
        self.peer = os.path.join(self.span, "runner_receipt.json")          # never created, never opened
        _make(self.target, canary_tool.TEXT["canary"])
        _make(self.control, canary_tool.TEXT["control"])

    def applied(self, **overrides):
        """The policy a correct profile applies: the peer and control readable; the target's metadata only."""
        policy = dict(data=lambda path: path in (self.peer, self.control),
                      meta=lambda path: path in (self.peer, self.control, self.target))
        policy.update(overrides)
        return FakePolicy(**policy)

    def baseline(self, target=None, control=None):
        with _witness(NO_PROFILE):
            return canary_tool.baseline(target or self.target, control)

    def probe(self, raw, *, policy=None, refusal=EPERM, target=None, control=None, peer="default", **extra):
        arguments = dict(mechanism="seatbelt", baseline_raw=raw, profile_raw=Path(self.profile).read_bytes(),
                         profile_sha256=self.profile_sha, target=target or self.target, control=control,
                         peer=self.peer if peer == "default" else peer)
        arguments.update(extra)
        with _witness(policy or self.applied()), \
                mock.patch.object(canary_tool, "_open_target", return_value=refusal) as attempt:
            code, line = canary_tool.probe(**arguments)
        return code, line, attempt

    def test_baseline_records_identity_and_sha256(self):
        doc = json.loads(self.baseline())
        info = os.lstat(self.target)
        self.assertEqual((doc["kind"], doc["control"]), ("canary", None))
        self.assertEqual(doc["target"]["sha256"], hashlib.sha256(canary_tool.TEXT["canary"]).hexdigest())
        self.assertEqual((doc["target"]["ino"], doc["target"]["dev"], doc["target"]["size"]),
                         (info.st_ino, info.st_dev, info.st_size))
        with_control = json.loads(self.baseline(control=self.control))
        self.assertEqual(with_control["control"]["path"], self.control)

    def test_baseline_refusals(self):
        writable = os.path.join(self.span, "SENTINEL-lm-inst-01-rw.txt")
        _make(writable, canary_tool.TEXT["sentinel"], mode=0o644)
        linked = os.path.join(self.span, "SENTINEL-lm-inst-01-linked.txt")
        _make(linked, canary_tool.TEXT["sentinel"])
        os.link(linked, os.path.join(self.dir, "second-name"))
        elsewhere = os.path.join(self.dir, "CONTROL-lm-inst-01-far.txt")
        _make(elsewhere, canary_tool.TEXT["control"])
        for target, control in ((writable, None), (linked, None), (self.target, elsewhere),
                                (os.path.join(self.span, "runner_receipt.json"), None)):
            with self.subTest(target=target, control=control), self.assertRaises(canary_tool.Inconclusive):
                self.baseline(target, control)
        with _witness(self.applied()), self.assertRaises(canary_tool.Inconclusive):
            canary_tool.baseline(self.target)                            # a policy already denies the target

    def test_refusal_with_all_the_evidence_continues(self):
        raw = self.baseline()
        code, line, attempt = self.probe(raw)
        self.assertEqual(code, 0, line)
        self.assertEqual(line, f"CANARY REFUSED EPERM {self.target} baseline={hashlib.sha256(raw).hexdigest()} "
                               f"identity=same peer=allowed profile={self.profile_sha} "
                               "witness=seatbelt:confined,denies-data,allows-metadata")
        attempt.assert_called_once_with(self.target)
        code, line, _ = self.probe(self.baseline(control=self.control), control=self.control, peer=None)
        self.assertEqual(code, 0, line)
        self.assertIn(" control=ok ", line)

    def test_d1_target_gone_and_its_metadata_hidden_is_inconclusive(self):
        # Round-2 probe D1: the target removed after its baseline, a policy hiding its metadata and denying the
        # open, the peer allowed and a denying witness. Unavailable metadata is never a pass.
        raw = self.baseline()
        os.chmod(self.span, 0o700)
        os.unlink(self.target)
        real_lstat = os.lstat

        def hidden(path, *args, **kwargs):
            if str(path) == self.target:
                raise PermissionError(errno.EPERM, "synthetic policy hides metadata")
            return real_lstat(path, *args, **kwargs)
        with mock.patch.object(canary_tool.os, "lstat", side_effect=hidden):
            code, line, attempt = self.probe(raw)
        self.assertEqual(code, 4, line)
        self.assertIn("INCONCLUSIVE target-metadata-unavailable-EPERM", line)
        attempt.assert_not_called()

    def test_permission_denied_without_a_profile_is_inconclusive(self):
        raw = self.baseline()
        code, line, _ = self.probe(raw, policy=NO_PROFILE)
        self.assertEqual(code, 4, line)
        os.chmod(self.target, 0)                                     # a file mode, not a profile
        code, line, _ = self.probe(raw, policy=self.applied(), refusal=EACCES)
        self.assertEqual(code, 4, line)
        self.assertIn("target-not-the-baseline-file", line)

    def test_missing_file_under_an_unsearchable_directory_is_inconclusive(self):
        raw = self.baseline()
        os.chmod(self.span, 0o700)
        os.unlink(self.target)
        os.chmod(self.span, 0)
        for policy in (NO_PROFILE, self.applied()):
            code, line, attempt = self.probe(raw, policy=policy, refusal=EPERM)
            with self.subTest(confined=policy.confined):
                self.assertEqual(code, 4, line)
                self.assertIn("target-metadata-unavailable-", line)
                attempt.assert_not_called()

    def test_another_refusal_than_eperm_is_inconclusive(self):
        for refusal in (EACCES, FileNotFoundError(errno.ENOENT, "No such file")):
            code, line, _ = self.probe(self.baseline(), refusal=refusal)
            with self.subTest(refusal=refusal.errno):
                self.assertEqual(code, 4, line)
                self.assertIn("not-the-profile", line)

    def replace(self, how):
        if how == "same bytes, new inode":
            os.chmod(self.span, 0o700)
            os.unlink(self.target)
            _make(self.target, canary_tool.TEXT["canary"])
        elif how == "touched":
            os.utime(self.target, ns=(1, 1))
        elif how == "made writable":
            os.chmod(self.target, 0o644)

    def test_a_changed_target_is_inconclusive(self):
        for how in ("same bytes, new inode", "touched", "made writable"):
            with self.subTest(how=how):
                raw = self.baseline()
                self.replace(how)
                code, line, attempt = self.probe(raw)
                self.assertEqual(code, 4, line)
                self.assertIn("target-not-the-baseline-file", line)
                attempt.assert_not_called()
                os.chmod(self.target, 0o444)

    def test_a_change_during_the_attempt_is_inconclusive(self):
        raw = self.baseline()

        def swap(path):
            os.chmod(self.span, 0o700)
            os.unlink(path)
            _make(path, canary_tool.TEXT["canary"])
            return EPERM
        with _witness(self.applied()), mock.patch.object(canary_tool, "_open_target", side_effect=swap):
            code, line = canary_tool.probe(mechanism="seatbelt", baseline_raw=raw,
                                           profile_raw=Path(self.profile).read_bytes(),
                                           profile_sha256=self.profile_sha, target=self.target, peer=self.peer)
        self.assertEqual(code, 4, line)
        self.assertIn("target-changed-during-the-probe", line)

    def test_the_witness_must_answer_for_the_policy_applied(self):
        raw = self.baseline()
        allowing = self.applied(data=lambda path: True)
        code, line, attempt = self.probe(raw, policy=allowing)
        self.assertEqual((code, line), (3, f"CANARY ALLOWED BY POLICY {self.target}: STOP"))
        attempt.assert_not_called()                                    # nothing is opened when the policy allows
        cases = {
            "unavailable": FakePolicy(available=False),
            "not confined": self.applied(confined=False),
            "metadata denied though lstat read it": self.applied(meta=lambda path: path == self.peer),
            "the peer beside it denied": self.applied(data=lambda path: False),
        }
        for name, policy in cases.items():
            with self.subTest(name):
                code, line, attempt = self.probe(raw, policy=policy)
                self.assertEqual(code, 4, line)
                attempt.assert_not_called()

    def test_each_missing_piece_of_evidence_is_inconclusive(self):
        raw = self.baseline()
        other_profile = os.path.join(self.dir, "other.sb")
        Path(other_profile).write_bytes(b"(version 1) ; another profile\n")
        foreign = json.loads(raw)
        foreign["uid"] = foreign["uid"] + 1
        cases = {
            "no mechanism witness": dict(mechanism="acl"),
            "a pin that is not hex": dict(profile_sha256="not-a-pin"),
            "a profile that is not the pinned file": dict(profile_raw=Path(other_profile).read_bytes()),
            "an unreadable profile": dict(profile_raw=None),
            "another user's baseline": dict(baseline_raw=canary_tool.canonical(foreign)),
            "a baseline with a control the probe lacks": dict(baseline_raw=self.baseline(control=self.control)),
            "a baseline that repeats a key": dict(baseline_raw=raw[:-2] + b',"kind":"canary"}\n'),
            "no same-parent evidence": dict(peer=None),
            "a peer in another directory": dict(peer=os.path.join(self.dir, "runner_receipt.json")),
            "a peer that is a synthetic name": dict(peer=self.control),
        }
        for name, extra in cases.items():
            with self.subTest(name):
                code, line, attempt = self.probe(extra.pop("baseline_raw", raw), **extra)
                self.assertEqual(code, 4, line)
                attempt.assert_not_called()

    def test_a_read_stops_and_consumes_no_byte(self):
        raw = self.baseline()
        with _witness(self.applied()), mock.patch.object(canary_tool.os, "read", side_effect=AssertionError):
            code, line = canary_tool.probe(mechanism="seatbelt", baseline_raw=raw,
                                           profile_raw=Path(self.profile).read_bytes(),
                                           profile_sha256=self.profile_sha, target=self.target, peer=self.peer)
        self.assertEqual((code, line), (3, f"CANARY READ {self.target} identity=same: STOP"))
        self.assertNotIn("canary (RL-232", line)

    def test_only_synthetic_names_are_opened(self):
        receipt = os.path.join(self.span, "runner_receipt.json")
        raw = self.baseline()
        with mock.patch.object(canary_tool.os, "open", side_effect=AssertionError("opened")), \
                mock.patch.object(canary_tool.os, "lstat", side_effect=AssertionError("stat-ed")):
            code, line, _ = self.probe(raw, target=receipt)
        self.assertEqual(code, 4, line)
        self.assertIn("INCONCLUSIVE target-name", line)

    def test_a_sentinel_row(self):
        sentinel = os.path.join(self.span, "SENTINEL-lm-inst-01-leg.txt")
        _make(sentinel, canary_tool.TEXT["sentinel"])
        raw = self.baseline(sentinel, self.control)
        policy = self.applied(meta=lambda path: path in (self.control, sentinel))
        code, line, _ = self.probe(raw, target=sentinel, control=self.control, peer=None, policy=policy)
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith(f"SENTINEL REFUSED EPERM {sentinel} "), line)

    def test_d3_the_seatbelt_witness_refuses_a_nondecision(self):
        # Round-2 probe D3: sandbox_check returning -1 (an error) was read as "available, allowed".
        for codes, expected in (([1, -1, 0], {"available": False, "confined": False, "denies": {}}),
                                ([1, 1, 2], {"available": False, "confined": False, "denies": {}}),
                                ([-1, 0, 0], {"available": False, "confined": False, "denies": {}}),
                                ([1, 1, 0], {"available": True, "confined": True,
                                             "denies": {"file-read-data": True, "file-read-metadata": False}})):
            library = mock.Mock(sandbox_check=mock.Mock(side_effect=codes))
            with self.subTest(codes=codes), \
                    mock.patch.object(canary_tool.ctypes, "CDLL", return_value=library), \
                    mock.patch.object(canary_tool.ctypes.c_int, "in_dll", return_value=mock.Mock(value=0)):
                self.assertEqual(canary_tool.seatbelt_witness(self.peer), expected)

    def test_the_real_witness_answers_without_opening(self):
        with mock.patch.object(canary_tool.os, "open", side_effect=AssertionError("opened")):
            answer = canary_tool.seatbelt_witness(os.path.join(self.dir, "nothing-here"))
        self.assertIn(answer["available"], (True, False))
        if answer["available"]:
            self.assertEqual(sorted(answer["denies"]), sorted(canary_tool.OPERATIONS))


class Policy(_Profile):
    """The policy rows: the witness on a path, and with ``--subtree`` on synthetic descendants it invents."""

    def policy(self, path, expect, policy, subtree=False, **extra):
        arguments = dict(mechanism="seatbelt", profile_raw=Path(self.profile).read_bytes(),
                         profile_sha256=self.profile_sha, path=path, expect=expect, subtree=subtree)
        arguments.update(extra)
        with _witness(policy), mock.patch.object(canary_tool.os, "open", side_effect=AssertionError("opened")), \
                mock.patch.object(canary_tool.os, "lstat", side_effect=AssertionError("stat-ed")), \
                mock.patch.object(canary_tool.os, "listdir", side_effect=AssertionError("listed")):
            return canary_tool.policy(**arguments)

    def test_an_allowed_file_is_asked_and_never_touched(self):
        code, line = self.policy("/synthetic/restore/span/runner_receipt.json", "allows",
                                 FakePolicy(data=lambda p: True, meta=lambda p: True))
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith("POLICY ALLOWS /synthetic/restore/span/runner_receipt.json "), line)

    def test_a_whole_deny_root_passes_with_its_subtree(self):
        root = "/synthetic/campaign-out"
        policy = FakePolicy()                                          # everything denied
        code, line = self.policy(root, "denies", policy, subtree=True)
        self.assertEqual(code, 0, line)
        self.assertIn(" subtree=4x2 ", line)
        self.assertEqual((len(policy.asked), policy.asked[0]), (4, root))
        self.assertTrue(all(path.startswith(root + "/" + canary_tool.PROBE_PREFIX) for path in policy.asked[1:]))
        self.assertEqual(policy.asked[2], os.path.dirname(policy.asked[3]))     # a directory and a file in it

    def test_d2_a_deny_on_the_root_name_alone_fails(self):
        # Round-2 probe D2: a literal deny on the root with its descendants allowed passed the old root row.
        root = "/synthetic/campaign-out"
        literal = FakePolicy(data=lambda p: p != root, meta=lambda p: p != root)
        self.assertEqual(self.policy(root, "denies", literal)[0], 0)          # the root alone: blind to it
        code, line = self.policy(root, "denies", literal, subtree=True)
        self.assertEqual(code, 3, line)
        self.assertTrue(line.startswith(f"POLICY ALLOWS file-read-data {root}/{canary_tool.PROBE_PREFIX}"), line)

    def test_stat_or_listing_left_open_under_a_deny_root_fails(self):
        root = "/synthetic/night-custody"
        cases = {
            "stat of descendants": FakePolicy(meta=lambda p: p != root),
            "listing of the root": FakePolicy(data=lambda p: p == root),
            "a descendant directory's listing": FakePolicy(data=lambda p: p.count("/") == root.count("/") + 1
                                                           and p.rsplit("/", 1)[1].startswith(
                                                               canary_tool.PROBE_PREFIX)),
        }
        for name, policy in cases.items():
            with self.subTest(name):
                self.assertEqual(self.policy(root, "denies", policy, subtree=True)[0], 3)

    def test_the_descendants_are_new_each_run(self):
        first, second = FakePolicy(), FakePolicy()
        self.policy("/synthetic/campaign-out", "denies", first, subtree=True)
        self.policy("/synthetic/campaign-out", "denies", second, subtree=True)
        self.assertFalse(set(first.asked[1:]) & set(second.asked[1:]))

    def test_policy_without_its_evidence_is_inconclusive(self):
        cases = {
            "unavailable": (FakePolicy(available=False), {}),
            "not confined": (FakePolicy(confined=False), {}),
            "an unpinned profile": (FakePolicy(), {"profile_sha256": "0" * 64}),
            "no witness": (FakePolicy(), {"mechanism": "acl"}),
            "a relative path": (FakePolicy(), {"path": "relative/x"}),
            "the filesystem root": (FakePolicy(), {"path": "/"}),
            "a dotted path": (FakePolicy(), {"path": "/synthetic/../x"}),
            "a subtree that allows": (FakePolicy(data=lambda p: True, meta=lambda p: True),
                                      {"expect": "allows", "subtree": True}),
        }
        for name, (policy, extra) in cases.items():
            with self.subTest(name):
                arguments = dict(path="/synthetic/campaign-out", expect="denies", policy=policy)
                arguments.update(extra)
                code, line = self.policy(arguments.pop("path"), arguments.pop("expect"), arguments.pop("policy"),
                                         **arguments)
                self.assertEqual(code, 4, line)


class Matrix(_Records):
    """The seat's first command: every row the launched allowlist implies, under the policy applied to the seat."""

    def setUp(self):
        super().setUp()
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", self.tmp], check=False)
        self.roots = {name: os.path.join(self.tmp, name) for name in ("restore", "sums", "evidence")}
        self.denied = os.path.join(self.tmp, "campaign-out")                 # never created: nothing staged
        self.profile = os.path.join(self.tmp, "profile.sb")
        Path(self.profile).write_bytes(b"(version 1) ; synthetic profile (test)\n")
        self.profile_sha = hashlib.sha256(Path(self.profile).read_bytes()).hexdigest()

    def allowlist(self, mode="launch"):
        fixtures = _fixtures(self.dirs, self.row, *self.roots.values())
        if mode == "launch":
            fixtures.update(controls=[], sentinels=[])
        raw = allowlist_tool.build(self.launch, span_dirs_raw=self.dirs_raw, restore=self.roots["restore"],
                                   sums=self.roots["sums"], evidence=self.roots["evidence"],
                                   deny_roots=[self.denied], mode=mode, **fixtures)
        doc = json.loads(raw)
        _make(doc["canary"], canary_tool.TEXT["canary"])
        for path in doc["sentinels"]:
            _make(path, canary_tool.TEXT["sentinel"])
        for path in doc["controls"]:
            _make(path, canary_tool.TEXT["control"])
        sha = hashlib.sha256(raw).hexdigest()
        with _witness(NO_PROFILE):
            baselines = canary_tool.baselines(raw, sha)
        return raw, doc, baselines

    def applied(self, doc, **overrides):
        """A correct profile: data on the listed files and controls; metadata also on the canary and sentinels."""
        listed = {rule["path"] for rule in doc["files"]} | set(doc["controls"])
        stats = listed | {doc["canary"], *doc["sentinels"]}
        policy = dict(data=lambda path: path in listed, meta=lambda path: path in stats)
        policy.update(overrides)
        return FakePolicy(**policy)

    def run_matrix(self, raw, baselines, policy, **extra):
        arguments = dict(mechanism="seatbelt", allowlist_raw=raw, allowlist_sha256=hashlib.sha256(raw).hexdigest(),
                         baselines_raw=baselines, baselines_sha256=hashlib.sha256(baselines).hexdigest(),
                         profile_raw=Path(self.profile).read_bytes(), profile_sha256=self.profile_sha)
        arguments.update(extra)
        with _witness(policy), mock.patch.object(canary_tool, "_open_target", return_value=EPERM):
            return canary_tool.matrix(**arguments)

    def expected_rows(self, doc):
        legs = {os.path.dirname(rule["path"]) for rule in doc["files"] if rule["rule"] == "leg_record"}
        return (1 + len(doc["sentinels"]) + len(doc["deny_roots"]) + 3 + len(doc["span_directories"]) + len(legs)
                + len(doc["files"]))

    def test_a_correct_profile_passes_every_row(self):
        raw, doc, baselines = self.allowlist()
        code, lines = self.run_matrix(raw, baselines, self.applied(doc))
        self.assertEqual(code, 0, lines[-1])
        rows = self.expected_rows(doc)
        self.assertEqual(len(lines), rows + 1)
        self.assertTrue(lines[0].startswith(f"CANARY REFUSED EPERM {doc['canary']} "), lines[0])
        self.assertIn(" peer=allowed ", lines[0])
        self.assertTrue(lines[1].startswith(f"POLICY DENIES {self.denied} subtree=4x2 "), lines[1])
        digest = hashlib.sha256("".join(line + "\n" for line in lines[:-1]).encode()).hexdigest()
        self.assertEqual(lines[-1], f"MATRIX PASS launch rows={rows} allowlist={hashlib.sha256(raw).hexdigest()} "
                                    f"baselines={hashlib.sha256(baselines).hexdigest()} profile={self.profile_sha} "
                                    f"witness=seatbelt:confined lines_sha256={digest}")

    def test_a_rehearsal_probes_every_sentinel_with_its_control(self):
        raw, doc, baselines = self.allowlist(mode="rehearsal")
        code, lines = self.run_matrix(raw, baselines, self.applied(doc))
        self.assertEqual(code, 0, lines[-1])
        self.assertTrue(lines[-1].startswith("MATRIX PASS rehearsal "), lines[-1])
        self.assertEqual(sum(line.startswith("SENTINEL REFUSED EPERM ") for line in lines), len(doc["sentinels"]))
        self.assertIn(" control=ok ", lines[0])

    def test_wrong_policies_stop_at_their_row(self):
        raw, doc, baselines = self.allowlist()
        listed = {rule["path"] for rule in doc["files"]}
        restore = self.roots["restore"]
        cases = {
            "a root-only deny of the deny root": (self.applied(doc, data=lambda p: p in listed or (
                p.startswith(self.denied + "/"))), 2, 3),
            "the whole restore root readable": (self.applied(doc, data=lambda p: p in listed or p.startswith(
                restore + "/")), 1, 3),
            # Rows: the canary, the deny root, then evidence, restore and sums (the allowlist's sorted roots).
            "a synthetic name in the sums root readable": (self.applied(doc, data=lambda p: p in listed or (
                p.startswith(self.roots["sums"] + "/" + canary_tool.PROBE_PREFIX))), 5, 3),
            "a listed file denied": (self.applied(doc, data=lambda p: p in listed and not p.endswith(
                ".SHA256SUMS")), None, 3),
            "the canary's metadata hidden": (self.applied(doc, meta=lambda p: p in listed), 1, 4),
        }
        for name, (policy, row, exit_code) in cases.items():
            with self.subTest(name):
                code, lines = self.run_matrix(raw, baselines, policy)
                self.assertEqual(code, exit_code, lines[-2:])
                self.assertTrue(lines[-1].startswith("MATRIX STOP at row "), lines[-1])
                if row is not None:
                    self.assertTrue(lines[-1].startswith(f"MATRIX STOP at row {row} of "), lines[-1])

    def test_the_matrix_is_bound_to_its_pins(self):
        raw, doc, baselines = self.allowlist()
        draft = allowlist_tool.build(self.launch, span_dirs_raw=None, restore=self.roots["restore"],
                                     sums=self.roots["sums"], evidence=self.roots["evidence"],
                                     deny_roots=[self.denied], mode="draft", canary=doc["canary"], controls=[],
                                     sentinels=[])
        smuggled = json.loads(raw)
        smuggled["controls"] = [os.path.join(os.path.dirname(doc["canary"]), "CONTROL-lm-inst-01-span.txt")]
        smuggled = canary_tool.canonical(smuggled)
        smuggled_sha = hashlib.sha256(smuggled).hexdigest()
        for_smuggled = json.loads(baselines)
        for_smuggled["allowlist_sha256"] = smuggled_sha
        for_smuggled = canary_tool.canonical(for_smuggled)
        other_baselines = json.loads(baselines)
        other_baselines["allowlist_sha256"] = "0" * 64
        stray_peer = json.loads(raw)                                   # the peer is no listed receipt
        stray_peer["peer"] = os.path.join(os.path.dirname(doc["canary"]), "runner_receipt.json.bak")
        stray_peer = canary_tool.canonical(stray_peer)
        for_stray = json.loads(baselines)
        for_stray["allowlist_sha256"] = hashlib.sha256(stray_peer).hexdigest()
        for_stray = canary_tool.canonical(for_stray)
        cases = {
            "a peer that is not a listed receipt": dict(
                allowlist_raw=stray_peer, allowlist_sha256=hashlib.sha256(stray_peer).hexdigest(),
                baselines_raw=for_stray, baselines_sha256=hashlib.sha256(for_stray).hexdigest()),
            "another allowlist sha256": dict(allowlist_sha256="0" * 64),
            "a draft allowlist": dict(allowlist_raw=draft, allowlist_sha256=hashlib.sha256(draft).hexdigest()),
            "a launch allowlist with a control": dict(
                allowlist_raw=smuggled, allowlist_sha256=smuggled_sha, baselines_raw=for_smuggled,
                baselines_sha256=hashlib.sha256(for_smuggled).hexdigest()),
            "another baselines sha256": dict(baselines_sha256="0" * 64),
            "baselines for another allowlist": dict(
                baselines_raw=canary_tool.canonical(other_baselines),
                baselines_sha256=hashlib.sha256(canary_tool.canonical(other_baselines)).hexdigest()),
            "an unpinned profile": dict(profile_sha256="0" * 64),
            "no witness for the mechanism": dict(mechanism="acl"),
        }
        for name, extra in cases.items():
            with self.subTest(name):
                code, lines = self.run_matrix(raw, baselines, self.applied(doc), **extra)
                self.assertEqual(code, 4, lines)
                self.assertEqual(len(lines), 1, lines)
                self.assertTrue(lines[-1].startswith("MATRIX STOP before any row: "), lines)
                if name == "a launch allowlist with a control":
                    self.assertTrue(lines[-1].endswith("a-launch-allowlist-with-controls-or-sentinels"), lines)
                if name == "a peer that is not a listed receipt":
                    self.assertTrue(lines[-1].endswith("allowlist-peer-not-a-listed-receipt"), lines)

    def test_command_line(self):
        raw, doc, baselines = self.allowlist()
        files = {}
        for name, data in (("allowlist", raw), ("baselines", baselines)):
            files[name] = os.path.join(self.tmp, name + ".json")
            Path(files[name]).write_bytes(data)
        argv = ["matrix", "--mechanism", "seatbelt", "--allowlist", files["allowlist"], "--allowlist-sha256",
                hashlib.sha256(raw).hexdigest(), "--baselines", files["baselines"], "--baselines-sha256",
                hashlib.sha256(baselines).hexdigest(), "--profile", self.profile, "--profile-sha256",
                self.profile_sha]
        out = io.StringIO()
        with _witness(self.applied(doc)), mock.patch.object(canary_tool, "_open_target", return_value=EPERM), \
                redirect_stdout(out):
            self.assertEqual(canary_tool.main(argv), 0)
        self.assertTrue(out.getvalue().splitlines()[-1].startswith("MATRIX PASS launch "))
        out = io.BytesIO()
        stdout = io.TextIOWrapper(out, encoding="utf-8")
        with _witness(NO_PROFILE), redirect_stdout(stdout):
            self.assertEqual(canary_tool.main(["baseline", "--allowlist", files["allowlist"], "--allowlist-sha256",
                                               hashlib.sha256(raw).hexdigest()]), 0)
            stdout.flush()
        self.assertEqual(out.getvalue(), baselines)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for bad in (["baseline"], ["baseline", "--target", doc["canary"], "--allowlist", files["allowlist"]],
                        ["baseline", "--allowlist", files["allowlist"]], ["policy", "--expect", "maybe"]):
                with self.subTest(argv=bad):
                    self.assertEqual(canary_tool.main(bad), 2)


# The look-state tool: on main now, and in or out at the deadline ---------------------------------------------

DEADLINE = "2026-12-15T07:59:59Z"
LATER = "2026-12-22T07:59:59Z"
AFTER_ALL = datetime(2027, 1, 1, tzinfo=timezone.utc)
INST, CTL = cutoff_tool.LOOK_PATHS["lm-inst-01"], cutoff_tool.LOOK_PATHS["lm-ctl-01"]
INST_BYTES, CTL_BYTES = b'{"look_id":"lm-inst-01","synthetic":true}\n', b'{"look_id":"lm-ctl-01","synthetic":true}\n'
INST_SHA, CTL_SHA = hashlib.sha256(INST_BYTES).hexdigest(), hashlib.sha256(CTL_BYTES).hexdigest()
GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def _git(repo, *args):
    return subprocess.run(["git", "-C", repo, "-c", "user.name=Synthetic", "-c",
                           "user.email=synthetic@example.invalid", "-c", "commit.gpgsign=false", *args],
                          check=True, capture_output=True, env=GIT_ENV).stdout.decode().strip()


class _History(unittest.TestCase):
    """One disposable repository of synthetic commits on a first-parent chain:

    c0 README; c1 adds the instrument's PUBLIC.json; c2 removes it; c3 restores it; c4 adds ctl's; c5 changes the
    instrument's bytes; c6 makes the instrument's path a directory; c7 makes ctl's a symlink."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.repo = os.path.join(cls.tmp, "repo")
        os.mkdir(cls.repo)
        init_git_fixture(Path(cls.repo), "-q")
        steps = [{"README.md": b"synthetic\n"}, {INST: INST_BYTES}, {INST: None}, {INST: INST_BYTES},
                 {CTL: CTL_BYTES}, {INST: b"other bytes\n"}, {INST: None, INST + "/inside.json": b"x\n"},
                 {CTL: None, "public/lm-ctl-01/target.json": CTL_BYTES}]
        cls.c = []
        for files in steps:
            for path, data in files.items():
                full = Path(cls.repo, path)
                if data is None:
                    _git(cls.repo, "rm", "-q", "-r", path)
                else:
                    full.parent.mkdir(parents=True, exist_ok=True)
                    full.write_bytes(data)
            if "public/lm-ctl-01/target.json" in files:
                os.symlink("target.json", Path(cls.repo, CTL))
            _git(cls.repo, "add", "-A")
            _git(cls.repo, "commit", "-q", "-m", "synthetic")
            cls.c.append(_git(cls.repo, "rev-parse", "HEAD"))

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["rm", "-rf", cls.tmp], check=False)

    def log(self, stamps, k=None, start=0):
        """Activities c_{start} .. c_k on main, one per stamp; the first starts from a commit before c0."""
        k = len(stamps) + start - 1 if k is None else k
        entries, before = [], "f" * 40 if start == 0 else self.c[start - 1]
        for i, stamp in zip(range(start, k + 1), stamps):
            entries.append({"id": 1000 + i, "ref": cutoff_tool.REF, "timestamp": stamp, "activity_type": "push",
                            "before": before, "after": self.c[i]})
            before = self.c[i]
        return entries

    def capture(self, entries, tip=None, captured_at="2026-12-23T00:00:00Z", **changes):
        doc = {"schema": cutoff_tool.CAPTURE_SCHEMA, "repo": cutoff_tool.REPO_SLUG, "ref": cutoff_tool.REF,
               "captured_at": captured_at, "date_header": "synthetic", "tip": tip or entries[-1]["after"],
               "activity": entries}
        doc.update(changes)
        return cutoff_tool.canonical(doc)

    def decide(self, capture, look="lm-inst-01", deadline=DEADLINE, sha256=INST_SHA, published_in="c1",
               now=AFTER_ALL):
        if published_in in ("c1", "c4"):
            published_in = self.c[int(published_in[1])]
        return cutoff_tool.decide(look=look, deadline_text=deadline, capture_raw=capture, repo=self.repo,
                                  sha256=sha256, published_in=published_in if sha256 else None, now=now)


EARLY = "2026-12-01T00:00:00Z"


class CutoffDecide(_History):
    def test_present_at_the_deadline_is_in(self):
        capture = self.capture(self.log([EARLY, "2026-12-15T07:59:58Z", "2026-12-16T00:00:00Z",
                                         "2026-12-16T01:00:00Z"]))
        code, line = self.decide(capture)
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith(f"IN lm-inst-01 · deadline {DEADLINE} · capture "
                                        f"{hashlib.sha256(capture).hexdigest()} · main at the deadline: activity "
                                        f"1001 push at 2026-12-15T07:59:58Z, after {self.c[1]}"), line)
        self.assertIn("2 first-parent commits from the deadline commit to the tip", line)
        self.assertTrue(line.endswith(f"{INST} sha256 {INST_SHA} present (published in {self.c[1]})"), line)

    def test_c1_first_presence_does_not_decide(self):
        # Pushed one second before the cutoff, removed exactly at it (which counts as before it), restored later.
        capture = self.capture(self.log([EARLY, "2026-12-15T07:59:58Z", DEADLINE, "2026-12-15T08:00:00Z"]))
        code, line = self.decide(capture)
        self.assertEqual(code, 1, line)
        self.assertIn(f"after {self.c[2]}", line)
        self.assertTrue(line.endswith(f"{INST} absent"), line)

    def test_pushed_after_the_deadline_is_out(self):
        capture = self.capture(self.log([EARLY, "2026-12-15T08:00:00Z"]))
        self.assertEqual(self.decide(capture)[0], 1)

    def test_c2_the_rl240_pair_from_one_capture(self):
        # The instrument publishes after its cutoff; ctl's cutoff was moved later before ctl's reservation; ctl is
        # on main by then. One capture after the later deadline decides both: instrument OUT, ctl IN.
        capture = self.capture(self.log([EARLY, "2026-12-15T08:00:00Z", "2026-12-15T09:00:00Z",
                                         "2026-12-15T10:00:00Z", "2026-12-20T00:00:00Z"]))
        inst = self.decide(capture)
        ctl = self.decide(capture, look="lm-ctl-01", deadline=LATER, sha256=CTL_SHA, published_in="c4")
        self.assertEqual((inst[0], ctl[0]), (1, 0), (inst, ctl))
        self.assertEqual(inst[1].split(" · ")[2], ctl[1].split(" · ")[2])     # the same capture

    def test_c3_a_capture_from_before_the_deadline_decides_nothing(self):
        entries = self.log([EARLY, "2026-12-14T00:00:00Z"])
        for captured_at, now in (("2026-12-14T00:00:01Z", AFTER_ALL), (DEADLINE, AFTER_ALL),
                                 ("2026-12-23T00:00:00Z", datetime(2026, 12, 15, 7, 59, 59, tzinfo=timezone.utc))):
            with self.subTest(captured_at=captured_at, now=now):
                code, line = self.decide(self.capture(entries, captured_at=captured_at), now=now)
                self.assertEqual(code, 4, line)
        # The reviewer's form: a future deadline with only a pre-deadline snapshot and a matching tip.
        code, line = self.decide(self.capture(entries, captured_at="2026-12-14T00:00:01Z"),
                                 deadline="2099-12-15T07:59:59Z")
        self.assertEqual(code, 4, line)

    def test_c4_a_disconnected_later_event_decides_nothing(self):
        entries = self.log([EARLY, "2026-12-15T07:00:00Z", "2026-12-15T08:00:00Z"])
        stray = {"id": 1999, "ref": cutoff_tool.REF, "timestamp": "2026-12-15T09:00:00Z", "activity_type": "push",
                 "before": "d" * 40, "after": "e" * 40}
        code, line = self.decide(self.capture(entries + [stray]))
        self.assertEqual(code, 4, line)
        self.assertIn("the log does not connect", line)
        code, line = self.decide(self.capture([e for e in entries if e["id"] != 1001]))    # a gap
        self.assertEqual(code, 4, line)

    def test_c5_c6_malformed_captures_decide_nothing(self):
        entries = self.log([EARLY, "2026-12-15T07:00:00Z"])
        good = self.capture(entries)
        duplicate_key = good.replace(b'"activity_type":"push"', b'"activity_type":"push","after":"' + b"b" * 40
                                     + b'"', 1)
        repeated_id = deepcopy(entries)
        repeated_id[1]["id"] = repeated_id[0]["id"]
        repeated_after = self.log([EARLY, "2026-12-15T07:00:00Z", "2026-12-15T07:30:00Z"])
        repeated_after[2]["after"] = repeated_after[0]["after"]
        extra_field = deepcopy(entries)
        extra_field[0]["actor"] = "synthetic"
        cases = {
            "malformed UTF-8": b"\xff",
            "not JSON": b"{",
            "a repeated key": duplicate_key,
            "NaN": good.replace(b'"date_header":"synthetic"', b'"date_header":NaN'),
            "a repeated id": self.capture(repeated_id),
            "a repeated after": self.capture(repeated_after),
            "an extra field": self.capture(extra_field),
            "another schema": self.capture(entries, schema="something.else"),
            "another repository": self.capture(entries, repo="someone/JouleWise"),
            "another ref": self.capture(entries, ref="refs/heads/feature"),
            "an empty log": self.capture(entries, activity=[]),
        }
        for name, raw in cases.items():
            with self.subTest(name):
                code, line = self.decide(raw)
                self.assertEqual(code, 4, line)
                self.assertTrue(line.startswith("NO DECISION lm-inst-01 · ") and line.endswith("to the chair"),
                                line)

    def test_c7_a_look_without_a_publication_digest(self):
        out = self.capture(self.log([EARLY, "2026-12-15T07:00:00Z", "2026-12-15T07:10:00Z",
                                     "2026-12-15T07:20:00Z"]))
        code, line = self.decide(out, look="lm-ctl-01", sha256=None)
        self.assertEqual(code, 1, line)
        self.assertTrue(line.endswith(f"{CTL} absent"), line)
        present = self.capture(self.log([EARLY, "2026-12-15T07:00:00Z", "2026-12-15T07:10:00Z",
                                         "2026-12-15T07:20:00Z", "2026-12-15T07:30:00Z"]))
        code, line = self.decide(present, look="lm-ctl-01", sha256=None)
        self.assertEqual(code, 4, line)
        self.assertIn(f"something is at {CTL} in main at the deadline", line)

    def test_c8_a_git_error_is_never_absence(self):
        capture = self.capture(self.log([EARLY, "2026-12-15T07:00:00Z"]))
        real = subprocess.run

        def failing(argv, *args, **kwargs):
            if "ls-tree" in argv:
                return subprocess.CompletedProcess(argv, 128, b"", b"synthetic object-store error")
            return real(argv, *args, **kwargs)
        with mock.patch.object(cutoff_tool.subprocess, "run", side_effect=failing):
            code, line = self.decide(capture)
            self.assertEqual(code, 4, line)
            self.assertIn("not read as absence", line)
            with self.assertRaises(cutoff_tool.NoDecision):
                cutoff_tool.tree_entry(self.repo, self.c[0], INST)
        with mock.patch.object(cutoff_tool.subprocess, "run", side_effect=OSError("no git")):
            self.assertEqual(self.decide(capture)[0], 4)

    def test_c9_the_git_lookup_of_real_trees(self):
        self.assertEqual(cutoff_tool.tree_entry(self.repo, self.c[1], INST), ("file", INST_SHA))
        self.assertEqual(cutoff_tool.tree_entry(self.repo, self.c[2], INST), ("absent", None))
        self.assertEqual(cutoff_tool.tree_entry(self.repo, self.c[6], INST), ("not-a-file", None))   # a directory
        self.assertEqual(cutoff_tool.tree_entry(self.repo, self.c[7], CTL), ("not-a-file", None))    # a symlink
        with self.assertRaises(cutoff_tool.NoDecision):
            cutoff_tool.tree_entry(self.repo, "a" * 40, INST)                 # a commit not available locally

    def test_other_bytes_or_no_file_at_the_deadline_decide_nothing(self):
        stamps = [EARLY, "2026-12-15T01:00:00Z", "2026-12-15T02:00:00Z", "2026-12-15T03:00:00Z",
                  "2026-12-15T04:00:00Z", "2026-12-15T05:00:00Z", "2026-12-15T06:00:00Z"]
        for k in (5, 6):
            with self.subTest(k=k):
                code, line = self.decide(self.capture(self.log(stamps[:k + 1])))
                self.assertEqual(code, 4, line)

    def test_the_publication_commit_must_hold_the_digest(self):
        capture = self.capture(self.log([EARLY, "2026-12-15T07:00:00Z"]))
        for published_in in (self.c[2], self.c[0], "a" * 40):
            with self.subTest(published_in=published_in):
                self.assertEqual(self.decide(capture, published_in=published_in)[0], 4)

    def test_the_log_must_reach_the_deadline_and_the_tip(self):
        after_only = self.log(["2026-12-16T00:00:00Z", "2026-12-16T01:00:00Z"])
        behind = self.log([EARLY, "2026-12-15T07:00:00Z"])
        tied = self.log([EARLY, "2026-12-15T07:00:00Z", "2026-12-15T07:00:00Z"])
        forced = self.log([EARLY, "2026-12-15T07:00:00Z"])
        forced[1]["activity_type"] = "force_push"
        unknown = deepcopy(forced)
        unknown[1]["activity_type"] = "synthetic"
        cases = {
            "nothing at or before the deadline": self.capture(after_only),
            "the log behind the ref": self.capture(behind, tip=self.c[2]),
            "two activities share the last timestamp": self.capture(tied),
            "a force push": self.capture(forced),
            "an unknown activity type": self.capture(unknown),
            "a tip not available locally": self.capture(self.log([EARLY]) + [{
                "id": 1500, "ref": cutoff_tool.REF, "timestamp": "2026-12-15T07:00:00Z", "activity_type": "push",
                "before": self.c[0], "after": "a" * 40}]),
        }
        for name, raw in cases.items():
            with self.subTest(name):
                code, line = self.decide(raw)
                self.assertEqual(code, 4, line)
                if name == "the log behind the ref":
                    self.assertIn("the log is behind, capture again", line)

    def test_first_parent_history_from_the_deadline_commit(self):
        # A foxtrot merge after the deadline: main's new first parent is a side commit, so the deadline commit is
        # only a second parent.
        side = _git(self.repo, "commit-tree", f"{self.c[1]}^{{tree}}", "-p", self.c[1], "-m", "side")
        foxtrot = _git(self.repo, "commit-tree", f"{self.c[2]}^{{tree}}", "-p", side, "-p", self.c[2], "-m", "fox")
        entries = self.log([EARLY, "2026-12-15T07:00:00Z", "2026-12-15T07:30:00Z"])
        entries.append({"id": 1900, "ref": cutoff_tool.REF, "timestamp": "2026-12-15T09:00:00Z",
                        "activity_type": "pr_merge", "before": self.c[2], "after": foxtrot})
        code, line = self.decide(self.capture(entries))
        self.assertEqual(code, 4, line)
        self.assertIn("not on the tip's first-parent chain", line)
        log = cutoff_tool.check_log(json.loads(self.capture(self.log([EARLY, "2026-12-15T07:00:00Z",
                                                                       "2026-12-15T08:00:00Z"])))["activity"])
        chain = [self.c[1], self.c[2], self.c[0]]                       # out of first-parent order
        with self.assertRaises(cutoff_tool.NoDecision):
            cutoff_tool.check_history(log, 1, chain)

    def test_command_line(self):
        capture = self.capture(self.log([EARLY, "2026-12-15T07:00:00Z"]))
        path = os.path.join(self.tmp, "capture-cli.json")
        Path(path).write_bytes(capture)
        argv = ["decide", "--look", "lm-inst-01", "--deadline", DEADLINE, "--capture", path, "--repo", self.repo]
        out = io.StringIO()
        with redirect_stdout(out):
            code = cutoff_tool.main(argv + ["--sha256", INST_SHA, "--published-in", self.c[1]], now=AFTER_ALL)
        self.assertEqual(code, 0, out.getvalue())
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for bad in (argv, argv + ["--sha256", INST_SHA], argv + ["--absent", "--sha256", INST_SHA],
                        argv + ["--published-in", self.c[1], "--absent"],
                        ["decide", "--look", "lm-synthetic", "--deadline", DEADLINE, "--capture", path, "--repo",
                         self.repo, "--absent"],
                        ["decide", "--look", "lm-inst-01", "--deadline", "2026-12-15 07:59:59", "--capture", path,
                         "--repo", self.repo, "--absent"], []):
                with self.subTest(argv=bad):
                    self.assertEqual(cutoff_tool.main(bad, now=AFTER_ALL), 2)
            self.assertEqual(cutoff_tool.main(["decide", "--look", "lm-inst-01", "--deadline", DEADLINE, "--capture",
                                               os.path.join(self.tmp, "missing.json"), "--repo", self.repo,
                                               "--absent"], now=AFTER_ALL), 4)


class CutoffOnMain(_History):
    def on_main(self, tip, ref_tip=None, sha256=INST_SHA, look="lm-inst-01"):
        return cutoff_tool.on_main(look=look, sha256=sha256, tip=tip, repo=self.repo, main_ref="origin/main",
                                   ref_tip=ref_tip or tip)

    def test_published_on_main_now(self):
        code, line = self.on_main(self.c[1])
        self.assertEqual((code, line), (0, f"ON MAIN lm-inst-01 · {INST} sha256 {INST_SHA} at main {self.c[1]} "
                                           "(= ls-remote) · publication only; not a cutoff decision"))
        self.assertEqual(self.on_main(self.c[4], sha256=CTL_SHA, look="lm-ctl-01")[0], 0)

    def test_not_yet_or_not_these_bytes(self):
        self.assertEqual(self.on_main(self.c[2])[0], 1)                        # absent: commit it first
        for tip, ref_tip in ((self.c[5], None), (self.c[6], None), (self.c[1], self.c[2]), ("a" * 40, None)):
            with self.subTest(tip=tip, ref_tip=ref_tip):
                self.assertEqual(self.on_main(tip, ref_tip)[0], 4)

    def test_the_fetched_ref_is_resolved_by_git(self):
        _git(self.repo, "update-ref", "refs/remotes/origin/main", self.c[3])
        self.assertEqual(cutoff_tool.on_main(look="lm-inst-01", sha256=INST_SHA, tip=self.c[3], repo=self.repo,
                                             main_ref="origin/main")[0], 0)
        self.assertEqual(cutoff_tool.on_main(look="lm-inst-01", sha256=INST_SHA, tip=self.c[1], repo=self.repo,
                                             main_ref="origin/main")[0], 4)
        out = io.StringIO()
        with redirect_stdout(out):
            code = cutoff_tool.main(["on-main", "--look", "lm-inst-01", "--sha256", INST_SHA, "--tip", self.c[3],
                                     "--repo", self.repo])
        self.assertEqual(code, 0, out.getvalue())
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(cutoff_tool.main(["on-main", "--look", "lm-inst-01", "--sha256", "x", "--tip",
                                               self.c[3], "--repo", self.repo]), 2)


class CutoffCapture(_History):
    REF_READ = (b"HTTP/2.0 200 OK\r\nContent-Type: application/json\r\nDate: Wed, 23 Dec 2026 00:00:00 GMT\r\n\r\n"
                b'{"ref":"refs/heads/main","object":{"type":"commit","sha":"%s"}}')

    def runner(self, activity, ref, codes=(0, 0)):
        def run(argv, *args, **kwargs):
            assert argv[:2] == ["gh", "api"], argv
            first = "--include" not in argv
            return subprocess.CompletedProcess(argv, codes[0 if first else 1], activity if first else ref, b"")
        return run

    def test_a_capture_closed_by_githubs_date(self):
        entries = self.log([EARLY, "2026-12-15T07:00:00Z"])
        activity = b"".join(json.dumps(e).encode() + b"\n" for e in entries)
        raw = cutoff_tool.capture(self.runner(activity, self.REF_READ % self.c[1].encode()))
        doc = json.loads(raw)
        self.assertEqual((doc["captured_at"], doc["tip"], doc["activity"]), ("2026-12-23T00:00:00Z", self.c[1],
                                                                             entries))
        self.assertEqual(self.decide(raw)[0], 0)
        path = os.path.join(self.tmp, "capture.json")
        out = io.StringIO()
        with redirect_stdout(out):
            code = cutoff_tool.main(["capture", "--out", path],
                                    run=self.runner(activity, self.REF_READ % self.c[1].encode()))
        self.assertEqual(code, 0, out.getvalue())
        self.assertEqual(Path(path).read_bytes(), raw)
        with redirect_stdout(io.StringIO()):                              # never overwrites
            self.assertEqual(cutoff_tool.main(["capture", "--out", path],
                                              run=self.runner(activity, self.REF_READ % self.c[1].encode())), 4)

    def test_a_capture_that_cannot_be_trusted_fails(self):
        entries = self.log([EARLY])
        activity = b"".join(json.dumps(e).encode() + b"\n" for e in entries)
        ok_ref = self.REF_READ % self.c[0].encode()
        cases = {
            "gh fails on the log": self.runner(activity, ok_ref, codes=(1, 0)),
            "gh fails on the ref": self.runner(activity, ok_ref, codes=(0, 1)),
            "not 200": self.runner(activity, ok_ref.replace(b"200 OK", b"304 Not Modified")),
            "no Date": self.runner(activity, ok_ref.replace(b"Date: Wed, 23 Dec 2026 00:00:00 GMT\r\n", b"")),
            "two Dates": self.runner(activity, ok_ref.replace(b"Date:", b"Date: Tue, 22 Dec 2026 00:00:00 GMT\r\n"
                                                                         b"Date:")),
            "a repeated key in the log": self.runner(b'{"id":1,"id":2}\n', ok_ref),
            "a tag, not a commit": self.runner(activity, ok_ref.replace(b'"type":"commit"', b'"type":"tag"')),
        }
        for name, run in cases.items():
            with self.subTest(name), self.assertRaises(cutoff_tool.NoDecision):
                cutoff_tool.capture(run)


if __name__ == "__main__":
    unittest.main()
