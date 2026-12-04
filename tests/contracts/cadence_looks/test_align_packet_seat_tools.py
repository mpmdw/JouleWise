"""The ALIGN chain packet's two seat tools for lm-inst-01's once-only input review (RL-232 section 1.1 items 3-4).

``seat_allowlist.py`` builds the review seat's read allowlist from the launch-time input record and checks the
seat's account against it; ``deny_canary.py`` is the seat's first command and the lead's probe matrix. Both live
beside the packet that uses them. Everything here is synthetic: records come from PR #988's own synthetic fixtures
(the index closed at their own hash), roots are bare strings or temporary directories, and every fixture file is a
synthetic canary, sentinel or control."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from tests.contracts.cadence_looks.test_inst01_span_index import Synthetic, final_record, si, synthetic_index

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


def _fixtures(dirs, row):
    """Canary, controls and sentinels at representative paths under the three roots: beside one span's receipt, in a
    leg directory beside its leg record, in a run bundle's directory, beside the inventories and in a span's row-7
    evidence directory. Nothing under a deny root."""
    span_dir = f"{RESTORE}/{dirs[row['attempt_id']]}"
    leg_dir = f"{span_dir}/legs/{row['legs'][0]}"
    bundle_dir = f"{leg_dir}/run-bundle"
    desk_dir = f"{EVIDENCE}/desk/{row['attempt_id']}"
    places = {"leg": leg_dir, "bundle": bundle_dir, "sums": SUMS, "desk": desk_dir}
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

    def build(self, raw=None, **overrides):
        arguments = dict(span_dirs_raw=self.dirs_raw, restore=RESTORE, sums=SUMS, evidence=EVIDENCE,
                         deny_roots=[DENIED], draft=False, **self.fixtures)
        arguments.update(overrides)
        return allowlist_tool.build(self.launch if raw is None else raw, **arguments)


class AllowlistBuild(_Records):
    def test_canonical_and_bound_to_the_launch_record(self):
        raw = self.build()
        doc = json.loads(raw)
        self.assertEqual(raw, allowlist_tool.canonical(doc))
        self.assertEqual(doc["input_record_sha256"], hashlib.sha256(self.launch).hexdigest())
        self.assertEqual(doc["span_directories"], self.dirs)
        self.assertIs(doc["draft"], False)

    def test_rules_follow_item_3(self):
        counts = {}
        for rule in json.loads(self.build())["files"]:
            counts[rule["rule"]] = counts.get(rule["rule"], 0) + 1
        # A receipt and an inventory per span, a leg record per rostered leg, a Q1 record and desk-final per span,
        # and a hand table per span of the ruled sample.
        self.assertEqual(counts, {"receipt": 18, "leg_record": sum(len(row["legs"]) for row in self.rows),
                                  "inventory": 18, "row7.q1": 18, "row7.desk_final": 18,
                                  "row7.hand_table": len(si.DRAW_SAMPLE)})

    def test_the_record_goes_through_its_own_validator(self):
        doc = json.loads(self.launch)
        doc["row7"]["records"] = []                                    # empty coverage
        with self.assertRaises(allowlist_tool.Refused):
            self.build(json.dumps(doc).encode())
        with self.assertRaises(allowlist_tool.Refused):
            self.build(json.dumps(doc).encode(), draft=True)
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
        doc = Synthetic().doc                                          # row 7, pins and review still TODO
        raw = json.dumps(doc).encode()
        with self.assertRaises(allowlist_tool.Refused):
            self.build(raw)
        draft = json.loads(self.build(raw, draft=True))
        self.assertIs(draft["draft"], True)
        self.assertFalse(any(rule["rule"].startswith("row7.") for rule in draft["files"]))
        no_dirs = json.loads(self.build(span_dirs_raw=None, draft=True))
        self.assertIs(no_dirs["draft"], True)
        with self.assertRaises(allowlist_tool.Refused):
            self.build(span_dirs_raw=None)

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
        for overrides in (
                {"canary": f"{RESTORE}/CANARY-lm-inst-01-review.txt"},                  # not in a span directory
                {"canary": f"{leg_dir}/CANARY-lm-inst-01-review.txt"},                  # not beside the receipt
                {"canary": f"{self.span_dir}/canary.txt"},                               # not the canary's name
                {"controls": f["controls"][1:]},                                         # no control beside it
                {"controls": f["controls"] + [f"{SUMS}/x/CONTROL-lm-inst-01-x.txt"]},    # a control beside nothing
                {"controls": f["controls"] + [f["controls"][0]]},                        # a control twice
                {"controls": f["controls"] + [f["canary"]]},                             # a control is the canary
                {"sentinels": f["sentinels"] + [f"{EVIDENCE}/SENTINEL-lm-inst-01-ev.txt"]},  # no control
                {"sentinels": [f"{self.span_dir}/runner_receipt.json"]},                 # a real member's name
                {"sentinels": ["/elsewhere/SENTINEL-lm-inst-01-x.txt"]},                 # under no root
                {"sentinels": f["sentinels"] + [f"{DENIED}/SENTINEL-lm-inst-01-deny.txt"],   # staged in a deny root
                 "controls": f["controls"] + [f"{DENIED}/CONTROL-lm-inst-01-deny.txt"]}):
            with self.subTest(overrides=overrides), self.assertRaises(allowlist_tool.Refused):
                self.build(**overrides)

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
            argv = ["build", "--record", str(record), "--span-dirs", str(dirs), "--restore-root", RESTORE,
                    "--sums-root", SUMS, "--evidence-root", EVIDENCE, "--canary", self.fixtures["canary"],
                    "--deny-root", DENIED]
            for control in self.fixtures["controls"]:
                argv += ["--control", control]
            for sentinel in self.fixtures["sentinels"]:
                argv += ["--sentinel", sentinel]
            out, err = io.BytesIO(), io.StringIO()
            stdout = io.TextIOWrapper(out, encoding="utf-8")
            with redirect_stdout(stdout), redirect_stderr(err):
                code = allowlist_tool.main(argv)
                stdout.flush()
            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue(), self.build())
            self.assertEqual(err.getvalue(), f"allowlist sha256 {hashlib.sha256(self.build()).hexdigest()}\n")


class AllowlistCheck(_Records):
    def setUp(self):
        super().setUp()
        self.raw = self.build()
        self.doc = json.loads(self.raw)

    def verdict(self, path):
        return allowlist_tool.classify(self.doc, path)

    def test_allowed(self):
        span, leg = self.row["attempt_id"], self.row["legs"][0]
        record = next(r for r in json.loads(self.launch)["row7"]["records"] if r["span_id"] == span)
        for path in (f"{self.span_dir}/runner_receipt.json", f"{self.span_dir}/legs/{leg}/leg_record.json",
                     f"{SUMS}/{span}.SHA256SUMS", f"{EVIDENCE}/{record['q1']['path']}", *self.fixtures["controls"]):
            with self.subTest(path=path):
                self.assertTrue(self.verdict(path).startswith("ALLOWED"), self.verdict(path))

    def test_not_allowed(self):
        span = self.row["attempt_id"]
        other_leg = next(leg for row in self.rows for leg in row["legs"] if leg not in self.row["legs"])
        unsampled = next(r["span_id"] for r in json.loads(self.launch)["row7"]["records"] if r["hand_table"] is None)
        for path in (f"{self.span_dir}/legs/{self.row['legs'][0]}/power_trace.csv",
                     f"{self.span_dir}/legs/{other_leg}/leg_record.json",
                     f"{RESTORE}/{span}/runner_receipt.json",                         # the bare attempt directory
                     f"{RESTORE}/{span}-20261120T000000Z/runner_receipt.json",        # a second candidate
                     f"{self.span_dir}/hazards/meter/stream-1.jsonl",
                     self.fixtures["canary"], *self.fixtures["sentinels"],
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
        widened = deepcopy(self.doc)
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

    def test_files_opened_refuses_a_draft_allowlist(self):
        self.raw = self.build(draft=True)
        code, _, err = self.run_check("--launch-record", "@launch", "--files-opened", "@final")
        self.assertEqual(code, 2, err)


CONFINED = {"available": True, "confined": True, "denies_target": True}
UNCONFINED = {"available": True, "confined": False, "denies_target": False}
EPERM = PermissionError(errno.EPERM, "Operation not permitted")
EACCES = PermissionError(errno.EACCES, "Permission denied")


def _witness(result):
    return mock.patch.dict(canary_tool.WITNESSES, {"seatbelt": lambda path: dict(result)})


class Canary(unittest.TestCase):
    """Synthetic canary, sentinel and control files in a temporary directory; the profile's witness and the
    target's refusal are substituted where the test needs a profile this host cannot apply."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "span")
        os.mkdir(self.dir)
        self.target = self.write("CANARY-lm-inst-01-review.txt", canary_tool.TEXT["canary"])
        self.control = self.write("CONTROL-lm-inst-01-span.txt", canary_tool.TEXT["control"])
        self.profile = os.path.join(self.tmp.name, "profile.sb")
        with open(self.profile, "wb") as stream:
            stream.write(b"(version 1) ; synthetic profile (test)\n")
        self.profile_sha = hashlib.sha256(b"(version 1) ; synthetic profile (test)\n").hexdigest()

    def profile_bytes(self):
        return Path(self.profile).read_bytes()

    def write(self, name, data, directory=None):
        path = os.path.join(directory or self.dir, name)
        with open(path, "wb") as stream:
            stream.write(data)
        return path

    def baseline(self, target=None, control=None):
        with _witness(UNCONFINED):
            return canary_tool.baseline(target or self.target, control or self.control)

    def probe(self, baseline_raw, *, witness=CONFINED, refusal=EPERM, target=None, control=None, profile=None,
              profile_sha=None, mechanism="seatbelt"):
        with _witness(witness), mock.patch.object(canary_tool, "_open_target", return_value=refusal):
            return canary_tool.probe(
                mechanism=mechanism, baseline_raw=baseline_raw,
                profile_raw=(self.profile_bytes() if profile is None else profile),
                profile_sha256=profile_sha or self.profile_sha, target=target or self.target,
                control=control or self.control)

    def test_baseline_records_the_synthetic_pair(self):
        doc = json.loads(self.baseline())
        self.assertEqual((doc["kind"], doc["target"]["path"], doc["control"]["path"]),
                         ("canary", self.target, self.control))
        self.assertEqual(doc["target"]["sha256"], hashlib.sha256(canary_tool.TEXT["canary"]).hexdigest())

    def test_refusal_with_all_the_evidence_continues(self):
        raw = self.baseline()
        code, line = self.probe(raw)
        self.assertEqual(code, 0, line)
        self.assertEqual(line, f"CANARY REFUSED EPERM {self.target} baseline={hashlib.sha256(raw).hexdigest()} "
                               f"control=ok profile={self.profile_sha} witness=seatbelt:confined,denies")

    @unittest.skipIf(os.geteuid() == 0, "root reads a mode-000 file")
    def test_permission_denied_without_a_profile_is_inconclusive(self):
        raw = self.baseline()
        os.chmod(self.target, 0)
        self.addCleanup(os.chmod, self.target, 0o600)
        with _witness(UNCONFINED):          # no profile: the file mode refuses, nothing else
            code, line = canary_tool.probe(mechanism="seatbelt", baseline_raw=raw,
                                           profile_raw=self.profile_bytes(),
                                           profile_sha256=self.profile_sha, target=self.target, control=self.control)
        self.assertEqual(code, 4, line)
        # Even with no baseline and no profile at all, a mode-000 file proves nothing.
        code, line = canary_tool.probe(mechanism="seatbelt", baseline_raw=b"", profile_raw=None,
                                       profile_sha256=self.profile_sha, target=self.target, control=self.control)
        self.assertEqual(code, 4, line)
        # And a baseline cannot be taken of it: the baseline is a full read.
        with self.assertRaises(canary_tool.Inconclusive):
            self.baseline()

    @unittest.skipIf(os.geteuid() == 0, "root reads a mode-000 file")
    def test_the_file_mode_refusing_with_a_witness_present_is_still_inconclusive(self):
        # The real open fails with EACCES (the file mode). A witness claiming denial does not turn it into EPERM.
        raw = self.baseline()
        doc = json.loads(raw)
        os.chmod(self.target, 0)
        self.addCleanup(os.chmod, self.target, 0o600)
        info = os.lstat(self.target)
        doc["target"].update(mode=info.st_mode, ctime_ns=info.st_ctime_ns)     # as if the mode were 000 at baseline
        forged = canary_tool.canonical(doc)
        with _witness(CONFINED):
            code, line = canary_tool.probe(mechanism="seatbelt", baseline_raw=forged,
                                           profile_raw=self.profile_bytes(),
                                           profile_sha256=self.profile_sha, target=self.target, control=self.control)
        self.assertEqual(code, 4, line)
        self.assertIn("refused-by-EACCES-not-the-profile", line)

    @unittest.skipIf(os.geteuid() == 0, "root searches a mode-000 directory")
    def test_missing_file_under_an_unsearchable_directory_is_inconclusive(self):
        raw = self.baseline()
        os.unlink(self.target)
        os.chmod(self.dir, 0)
        self.addCleanup(os.chmod, self.dir, 0o700)
        for witness in (CONFINED, UNCONFINED):
            with self.subTest(witness=witness):
                code, line = self.probe(raw, witness=witness, refusal=EACCES)
                self.assertEqual(code, 4, line)

    def test_each_missing_piece_of_evidence_is_inconclusive(self):
        raw = self.baseline()
        doc = json.loads(raw)
        other_user = dict(doc, uid=doc["uid"] + 1)
        cases = {
            "refused by the file mode": dict(refusal=EACCES),
            "no witness for the mechanism": dict(mechanism="acl"),
            "the witness says unconfined": dict(witness=UNCONFINED),
            "the witness is unavailable": dict(witness={"available": False, "confined": False,
                                                       "denies_target": False}),
            "confined but the policy allows it": dict(witness={"available": True, "confined": True,
                                                               "denies_target": False}),
            "another profile file": dict(profile=b"(version 1) ; another\n"),
            "a malformed pin": dict(profile_sha="ABC"),
        }
        for name, overrides in cases.items():
            with self.subTest(name):
                code, line = self.probe(raw, **overrides)
                self.assertEqual(code, 4, line)
                self.assertTrue(line.startswith("CANARY INCONCLUSIVE ") and line.endswith(": STOP"), line)
        sentinel = self.write("SENTINEL-lm-inst-01-x.txt", canary_tool.TEXT["sentinel"])
        for name, baseline_raw in (("another user's baseline", json.dumps(other_user).encode()),
                                   ("no baseline", b""), ("another document", b'{"schema": "x"}'),
                                   ("another target's baseline", self.baseline(target=sentinel))):
            with self.subTest(name):
                self.assertEqual(self.probe(baseline_raw)[0], 4)

    def replace(self, path, kind):
        """Put another file with the same bytes at ``path`` (created first, so it is another inode)."""
        fresh = self.write("fresh.tmp", canary_tool.TEXT[kind])
        os.replace(fresh, path)

    def test_a_changed_fixture_is_inconclusive(self):
        raw = self.baseline()
        self.replace(self.target, "canary")
        code, line = self.probe(raw)
        self.assertEqual(code, 4, line)
        self.assertIn("target-changed-since-baseline", line)
        raw = self.baseline()
        self.replace(self.control, "control")
        code, line = self.probe(raw)
        self.assertEqual(code, 4, line)
        self.assertIn("control-changed", line)
        raw = self.baseline()
        os.unlink(self.target)              # missing now, and the directory is searchable: ENOENT, not the profile
        code, line = self.probe(raw)
        self.assertEqual(code, 4, line)
        self.assertIn("target-ENOENT", line)

    def test_a_read_stops_and_prints_no_byte(self):
        raw = self.baseline()
        with _witness(CONFINED):            # a witness that claims denial does not outrank a read that succeeds
            code, line = canary_tool.probe(mechanism="seatbelt", baseline_raw=raw,
                                           profile_raw=self.profile_bytes(),
                                           profile_sha256=self.profile_sha, target=self.target, control=self.control)
        self.assertEqual((code, line), (3, f"CANARY READ {self.target}: STOP"))
        self.assertNotIn("not data", line)

    def test_only_synthetic_names_are_opened(self):
        real = self.write("hold.json", b"{}\n")
        with mock.patch.object(canary_tool.os, "open", side_effect=AssertionError("opened")):
            with self.assertRaises(canary_tool.Inconclusive):
                canary_tool.baseline(real, self.control)
            code, line = self.probe(b"{}", target=real)
        self.assertEqual(code, 4, line)
        self.assertIn("target-name", line)
        wrong = self.write("SENTINEL-lm-inst-01-size.txt", b"other bytes\n")
        with self.assertRaises(canary_tool.Inconclusive):
            canary_tool.baseline(wrong, self.control)
        elsewhere = os.path.join(self.tmp.name, "CONTROL-lm-inst-01-span.txt")
        with open(elsewhere, "wb") as stream:
            stream.write(canary_tool.TEXT["control"])
        with self.assertRaises(canary_tool.Inconclusive):
            canary_tool.baseline(self.target, elsewhere)          # a control in another directory

    def test_a_sentinel_row(self):
        sentinel = self.write("SENTINEL-lm-inst-01-leg.txt", canary_tool.TEXT["sentinel"])
        raw = self.baseline(target=sentinel)
        code, line = self.probe(raw, target=sentinel)
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith(f"SENTINEL REFUSED EPERM {sentinel} "), line)

    def test_baseline_refuses_under_a_denying_policy(self):
        with _witness(CONFINED), self.assertRaises(canary_tool.Inconclusive):
            canary_tool.baseline(self.target, self.control)

    def test_the_seatbelt_witness_answers_without_opening(self):
        with mock.patch.object(canary_tool.os, "open", side_effect=AssertionError("opened")):
            result = canary_tool.seatbelt_witness(self.target)
        self.assertEqual(set(result), {"available", "confined", "denies_target"})
        self.assertTrue(all(type(value) is bool for value in result.values()))
        if sys.platform != "darwin":
            self.assertFalse(result["available"])

    def policy(self, path, expect, witness=CONFINED, **overrides):
        arguments = dict(mechanism="seatbelt", profile_raw=self.profile_bytes(), profile_sha256=self.profile_sha,
                         path=path, expect=expect)
        arguments.update(overrides)
        with _witness(witness), mock.patch.object(canary_tool.os, "open", side_effect=AssertionError("opened")), \
                mock.patch.object(canary_tool.os, "lstat", side_effect=AssertionError("stat-ed")):
            return canary_tool.policy(**arguments)

    def test_policy_queries_a_real_path_without_touching_it(self):
        root = "/synthetic/campaign-out"
        self.assertEqual(self.policy(root, "denies"),
                         (0, f"POLICY DENIES {root} profile={self.profile_sha} witness=seatbelt:confined"))
        allows = {"available": True, "confined": True, "denies_target": False}
        receipt = "/synthetic/restore/span/runner_receipt.json"
        self.assertEqual(self.policy(receipt, "allows", allows)[0], 0)
        self.assertEqual(self.policy(receipt, "denies", allows),
                         (3, f"POLICY ALLOWS {receipt} expected=denies: STOP"))
        self.assertEqual(self.policy(root, "allows")[0], 3)

    def test_policy_without_its_evidence_is_inconclusive(self):
        root = "/synthetic/campaign-out"
        for name, (witness, overrides) in {
                "unconfined": (UNCONFINED, {}),
                "no witness": ({"available": False, "confined": False, "denies_target": False}, {}),
                "another mechanism": (CONFINED, {"mechanism": "acl"}),
                "another profile file": (CONFINED, {"profile_raw": b"(version 1)\n"}),
                "no profile file": (CONFINED, {"profile_raw": None}),
                "a relative path": (CONFINED, {"path": "campaign-out"}),
                "an unnormalised path": (CONFINED, {"path": "/synthetic/../campaign-out"}),
                "an unknown expectation": (CONFINED, {"expect": "maybe"})}.items():
            with self.subTest(name):
                arguments = dict(path=root, expect="denies", witness=witness)
                arguments.update(overrides)
                code, line = self.policy(**arguments)
                self.assertEqual(code, 4, line)
                self.assertTrue(line.startswith("POLICY INCONCLUSIVE ") and line.endswith(": STOP"), line)

    def test_command_line(self):
        out, err = io.BytesIO(), io.StringIO()
        stdout = io.TextIOWrapper(out, encoding="utf-8")
        with _witness(UNCONFINED), redirect_stdout(stdout), redirect_stderr(err):
            self.assertEqual(canary_tool.main(["baseline", "--target", self.target, "--control", self.control]), 0)
            stdout.flush()
        baseline_path = os.path.join(self.tmp.name, "baseline.json")
        with open(baseline_path, "wb") as stream:
            stream.write(out.getvalue())
        argv = ["probe", "--mechanism", "seatbelt", "--baseline", baseline_path, "--profile", self.profile,
                "--profile-sha256", self.profile_sha, "--target", self.target, "--control", self.control]
        text = io.StringIO()
        with _witness(CONFINED), mock.patch.object(canary_tool, "_open_target", return_value=EPERM), \
                redirect_stdout(text):
            self.assertEqual(canary_tool.main(argv), 0)
        self.assertTrue(text.getvalue().startswith(f"CANARY REFUSED EPERM {self.target} "))
        text = io.StringIO()
        with _witness(CONFINED), redirect_stdout(text):
            self.assertEqual(canary_tool.main(["policy", "--mechanism", "seatbelt", "--profile", self.profile,
                                               "--profile-sha256", self.profile_sha, "--expect", "denies",
                                               "--path", "/synthetic/campaign-out"]), 0)
        self.assertTrue(text.getvalue().startswith("POLICY DENIES /synthetic/campaign-out "))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(canary_tool.main([]), 2)
            self.assertEqual(canary_tool.main(["policy", "--mechanism", "seatbelt", "--profile", self.profile,
                                               "--profile-sha256", self.profile_sha, "--expect", "maybe",
                                               "--path", "/x"]), 2)
            self.assertEqual(canary_tool.main(["baseline", "--target", "relative.txt", "--control", "c"]), 4)


def _commit(n):
    return f"{n:040x}"


class CutoffState(unittest.TestCase):
    """The packets' at-deadline check (RL-230 section 3.4 items 2 and 5) on synthetic activity logs. Trees are a
    dict {commit: sha256 of PUBLIC.json, or None when absent}; no git and no network."""

    DEADLINE = "2026-12-15T07:59:59Z"
    PATH = "docs/process/cadence/looks/synthetic/PUBLIC.json"
    SHA = hashlib.sha256(b"synthetic PUBLIC.json (test)\n").hexdigest()

    def history(self, *steps):
        """steps: (timestamp, tree state); each push starts from the one before."""
        entries, trees, previous = [], {}, _commit(1)
        trees[previous] = None
        for n, (stamp, state) in enumerate(steps, start=2):
            after = _commit(n)
            trees[after] = state
            entries.append({"id": 100 + n, "timestamp": stamp, "activity_type": "push", "ref": "refs/heads/main",
                            "before": previous, "after": after})
            previous = after
        return entries, trees

    def run_main(self, entries, trees, tip=None, deadline=None, drop=()):
        lines = [json.dumps(e) for e in entries if e["id"] not in drop]

        def lookup(commit, path):
            if commit not in trees:
                return "missing", None
            return ("absent", None) if trees[commit] is None else ("file", trees[commit])
        with tempfile.TemporaryDirectory() as tmp:
            activity = Path(tmp, "activity.jsonl")
            activity.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = cutoff_tool.main(["--look", "lm-synthetic", "--activity", str(activity), "--deadline",
                                         deadline or self.DEADLINE, "--path", self.PATH, "--sha256", self.SHA,
                                         "--repo", tmp], lookup=lookup,
                                        tip=tip if tip is not None else entries[-1]["after"])
        return code, out.getvalue().strip()

    def test_present_at_the_deadline_is_in(self):
        entries, trees = self.history(("2026-12-15T07:59:58Z", self.SHA), ("2026-12-15T09:00:00Z", self.SHA))
        code, line = self.run_main(entries, trees)
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith(f"IN lm-synthetic · deadline {self.DEADLINE} · main at the deadline: "
                                        f"activity 102 push at 2026-12-15T07:59:58Z, after {_commit(2)}"), line)

    def test_first_presence_does_not_decide(self):
        # The reviewer's case: published one second before the cutoff, removed at it, restored later.
        entries, trees = self.history(("2026-12-15T07:59:58Z", self.SHA), (self.DEADLINE, None),
                                      ("2026-12-15T08:30:00Z", self.SHA))
        code, line = self.run_main(entries, trees)
        self.assertEqual(code, 1, line)
        self.assertIn(f"after {_commit(3)}", line)
        self.assertTrue(line.endswith(f"{self.PATH} absent"), line)

    def test_pushed_after_the_deadline_is_out(self):
        entries, trees = self.history(("2026-12-15T07:00:00Z", None), ("2026-12-15T08:00:00Z", self.SHA))
        self.assertEqual(self.run_main(entries, trees)[0], 1)

    def test_each_look_reads_its_own_deadline(self):
        # A later controlling deadline for one look (moved by Ed before its reservation) takes a later tree.
        entries, trees = self.history(("2026-12-15T07:00:00Z", None), ("2026-12-20T07:00:00Z", self.SHA))
        self.assertEqual(self.run_main(entries, trees)[0], 1)
        self.assertEqual(self.run_main(entries, trees, deadline="2026-12-22T07:59:59Z")[0], 0)

    def test_no_decision_without_the_history_or_the_tree(self):
        entries, trees = self.history(("2026-12-15T07:00:00Z", self.SHA), ("2026-12-15T08:00:00Z", self.SHA),
                                      ("2026-12-15T09:00:00Z", self.SHA))
        other = dict(trees, **{_commit(2): hashlib.sha256(b"other").hexdigest()})
        tied = deepcopy(entries)
        tied[1].update(timestamp="2026-12-15T07:00:00Z")
        malformed = deepcopy(entries)
        malformed[0]["timestamp"] = "2026-12-15T07:00:00.123Z"
        other_ref = deepcopy(entries)
        other_ref[0]["ref"] = "refs/heads/feature"
        repeated = deepcopy(entries)
        repeated[2]["id"] = repeated[1]["id"]
        cases = {
            "nothing at or before the deadline": (entries[1:], trees, {}),
            "a gap after the chosen tree": (entries, trees, {"drop": (103,)}),
            "the log behind main's tip": (entries, trees, {"tip": _commit(9)}),
            "the chosen commit not fetched": (entries, {k: v for k, v in trees.items() if k != _commit(2)}, {}),
            "other bytes at the path": (entries, other, {}),
            "two trees at the last timestamp": (tied, trees, {}),
            "a malformed timestamp": (malformed, trees, {}),
            "another ref": (other_ref, trees, {}),
            "a repeated id": (repeated, trees, {}),
        }
        for name, (log, tree, extra) in cases.items():
            with self.subTest(name):
                code, line = self.run_main(log, tree, **extra)
                self.assertEqual(code, 4, line)
                self.assertTrue(line.startswith("NO DECISION lm-synthetic ") and line.endswith("to the chair"), line)

    def test_bad_usage(self):
        with redirect_stderr(io.StringIO()):
            for argv in ([], ["--look", "x", "--activity", "a", "--deadline", "2026-12-15 07:59:59", "--path",
                              self.PATH, "--sha256", self.SHA, "--repo", "."],
                         ["--look", "x", "--activity", "a", "--deadline", self.DEADLINE, "--path", "/abs/PUBLIC.json",
                          "--sha256", self.SHA, "--repo", "."]):
                with self.subTest(argv=argv):
                    self.assertEqual(cutoff_tool.main(argv, lookup=lambda c, p: ("missing", None), tip=""), 2)


if __name__ == "__main__":
    unittest.main()
