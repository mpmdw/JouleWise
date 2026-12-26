"""Paper fill and independent reader tests using a size-bounded synthetic release."""
import ast
from contextlib import redirect_stderr
import hashlib
import os
from copy import deepcopy
from functools import cached_property
from io import StringIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

from scripts import bytes_fill as fill


ROOT = Path(__file__).resolve().parents[1]
LINEAGE = "e44018e4916ea80ded3f2b7929d8ad0e026ea4dd"
IN_LINEAGE = (ROOT / "tests/test_bytes_agreement.py").is_file()
if IN_LINEAGE:
    from joulewise import bytes_analysis as analysis
    from scripts import bytes_twin as fixture_twin
    from tests import test_bytes_agreement as agreement
    from tests.test_bytes_agreement import archive_campaign, compare_campaign, run_both


SHARED_GROUP = "test_fill_and_directional"


def load_tests(loader, suite, pattern):
    # The acquisition and synthetic campaign stack stays on its protected
    # lineage. Elsewhere, run the unchanged assertions with this checkout's
    # renderer in the pinned fixture tree, in isolated processes.
    cases = inner_classes() if IN_LINEAGE else (PinnedLineageTests, LineageGroupTests)
    return unittest.TestSuite(loader.loadTestsFromTestCase(case) for case in cases)


def inner_classes():
    """Every test class in this module, present or future, that belongs in the pinned tree."""
    return [value for value in globals().values() if isinstance(value, type) and issubclass(value, unittest.TestCase)
            and value not in (PinnedLineageTests, LineageGroupTests)]


def lineage_groups():
    """Map each PinnedLineageTests method to the inner tests it runs.

    Each golden builds its own campaign, so it can run alone. Everything else
    stays together to share the FillTests fixture.
    """
    loader = unittest.TestLoader()
    groups = {SHARED_GROUP: []}
    for case in inner_classes():
        for method in loader.getTestCaseNames(case):
            group = method if issubclass(case, GoldenCampaignTests) else SHARED_GROUP
            groups.setdefault(group, []).append(f"tests.test_bytes_fill.{case.__name__}.{method}")
    wrappers = loader.getTestCaseNames(PinnedLineageTests)
    shared = groups[SHARED_GROUP]
    if (sorted(wrappers) != sorted(groups) or not shared or len(shared) != len(set(shared))
            or any(len(names) != 1 for group, names in groups.items() if group != SHARED_GROUP)):
        raise AssertionError(f"Each inner test needs exactly one wrapper: wrappers {wrappers}, groups {groups}")
    return groups


class PinnedLineageTests(unittest.TestCase):
    """One method per lineage_groups() key, so that shards can run the groups in parallel."""

    def test_fill_and_directional(self):
        run_lineage_suite(self._testMethodName)

    def test_refused_and_mixed_withholding_campaign(self):
        run_lineage_suite(self._testMethodName)

    def test_resident_campaign(self):
        run_lineage_suite(self._testMethodName)

    def test_withheld_campaign(self):
        run_lineage_suite(self._testMethodName)


class PassedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test.id())


def run_lineage_group(group, report):
    """In the pinned tree's process, run one group and report the tests that passed."""
    suite = unittest.defaultTestLoader.loadTestsFromNames(lineage_groups()[group])
    warnings = None if sys.warnoptions else "default"
    result = unittest.TextTestRunner(resultclass=PassedResult, warnings=warnings).run(suite)
    write(Path(report), result.passed)
    return int(not result.wasSuccessful())


def run_lineage_suite(group):
    names = lineage_groups()[group]
    with tempfile.TemporaryDirectory(prefix="bytes-fill-lineage-") as tmp:
        # The pinned export validator requires canonical archive paths. On macOS
        # the default temporary root can be an alias under /var.
        root = Path(tmp).resolve(strict=True)
        # Git registers a worktree by its basename, so concurrent groups need different ones.
        checkout = root / root.name
        report = root / "passed.json"
        subprocess.run(["git", "worktree", "add", "--detach", "--quiet", str(checkout), LINEAGE],
                       cwd=ROOT, check=True)
        try:
            (checkout / "tests/__init__.py").touch()
            for path in ("scripts/bytes_fill.py", "scripts/bytes_fill_twin.py", "scripts/bytes_fill_apply.py",
                         "scripts/bytes_fill_compact.py", "tests/test_bytes_fill.py",
                         "docs/paper/paper1/build_fill_index.py"):
                staged = checkout / path
                staged.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, staged)
            run = subprocess.run(
                [sys.executable, "-B", "-c", "import sys; from tests import test_bytes_fill as inner; "
                 "sys.exit(inner.run_lineage_group(*sys.argv[1:]))", group, str(report)], cwd=checkout,
                env=os.environ | {"JW_B5_SYNTHETIC_ONLY": "1", "PYTHONPATH": str(checkout), "TMPDIR": str(root)},
                capture_output=True, text=True, check=False)
            passed = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None
            if run.returncode or passed != names:
                # Indent the inner log so its status lines cannot pass for the outer runner's.
                raise AssertionError(f"{group} exited {run.returncode}: expected {names}, passed {passed}\n"
                                     + textwrap.indent(run.stdout + run.stderr, "    "))
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(checkout)], cwd=ROOT, check=True)


class LineageGroupTests(unittest.TestCase):
    """Check the grouping and its launcher without building a campaign."""
    module = sys.modules[__name__]

    def test_fixture_paths_keep_pathlib_containment(self):
        names = (".", "..", "/", "//", "/p", "/p/a", "/p/ab", "/p/../a", "p", "p/a", "p/ab", "é/中")
        for name in names:
            ordinary, fixture = Path(name), _FixturePath(name)
            self.assertEqual(ordinary, fixture)
            self.assertEqual(tuple(ordinary.parents), fixture.parents)
            for other in map(Path, names):
                with self.subTest(name=name, other=other):
                    self.assertEqual(ordinary.is_relative_to(other), fixture.is_relative_to(other))

    def test_wrappers_run_every_default_loaded_test_once(self):
        loader = unittest.TestLoader()
        with mock.patch.object(self.module, "load_tests", lambda loader, suite, pattern: suite):
            loaded = [case for suite in loader.loadTestsFromModule(self.module) for case in suite]
        expected = [f"tests.test_bytes_fill.{type(case).__name__}.{case._testMethodName}" for case in loaded
                    if type(case) not in (PinnedLineageTests, LineageGroupTests)]
        with mock.patch.object(self.module, "run_lineage_suite") as launch:
            result = loader.loadTestsFromTestCase(PinnedLineageTests).run(unittest.TestResult())
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors + result.unexpectedSuccesses)
        self.assertFalse(result.skipped)
        self.assertFalse(result.expectedFailures)
        groups = lineage_groups()
        self.assertCountEqual([name for call in launch.call_args_list for name in groups[call.args[0]]], expected)

    def test_new_class_joins_the_shared_group(self):
        new = type("NewTests", (unittest.TestCase,), {"test_new": lambda self: None})
        with mock.patch.object(self.module, "NewTests", new, create=True):
            self.assertIn("tests.test_bytes_fill.NewTests.test_new", lineage_groups()[SHARED_GROUP])

    def test_bad_partition_stops_every_group_before_launch(self):
        def noop(case):
            pass

        repeated = type("RepeatedGoldens", (GoldenCampaignTests,), {})
        groups = lineage_groups()
        for name, change in {
            "golden without wrapper": mock.patch.object(GoldenCampaignTests, "test_new_world", noop, create=True),
            "wrapper without golden": mock.patch.object(PinnedLineageTests, "test_old_world", noop, create=True),
            "repeated class": mock.patch.object(self.module, "Alias", DirectionalTests, create=True),
            "repeated goldens": mock.patch.object(self.module, "RepeatedGoldens", repeated, create=True),
            "empty shared group": mock.patch.object(self.module, "inner_classes", lambda: [GoldenCampaignTests]),
        }.items():
            with change, mock.patch.object(subprocess, "run") as launch:
                for group in groups:
                    with self.subTest(name=name, group=group), self.assertRaisesRegex(AssertionError, "one wrapper"):
                        run_lineage_suite(group)
                launch.assert_not_called()

    def test_no_definition_is_shadowed(self):
        # The loader cannot see a test whose name a later definition reuses.
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        for scope in (tree, *(node for node in tree.body if isinstance(node, ast.ClassDef))):
            names = [node.name for node in scope.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))]
            self.assertCountEqual(names, set(names))

    def test_only_passing_tests_are_reported(self):
        class Probe(unittest.TestCase):
            def test_pass(self):
                pass

            def test_skip(self):
                self.skipTest("synthetic")

            def test_subtest_failure(self):
                with self.subTest():
                    self.fail("synthetic")

        suite = unittest.TestLoader().loadTestsFromTestCase(Probe)
        result = unittest.TextTestRunner(StringIO(), resultclass=PassedResult).run(suite)
        self.assertEqual(result.passed, [Probe("test_pass").id()])

    def test_launcher_requires_the_exact_report_and_stays_quiet(self):
        names = lineage_groups()[SHARED_GROUP]
        checkouts = []

        def launch(reported, returncode=0):
            def run(command, **kwargs):
                if command[:3] == ["git", "worktree", "add"]:
                    checkouts.append(Path(command[5]))
                    (checkouts[-1] / "tests").mkdir(parents=True)
                elif command[0] == sys.executable:
                    if reported is not None:
                        write(Path(command[-1]), reported)
                    return subprocess.CompletedProcess(command, returncode, "", "Ran 1 test\n\nOK\n")
                return subprocess.CompletedProcess(command, 0)

            with mock.patch.object(subprocess, "run", run), redirect_stderr(StringIO()) as stderr:
                run_lineage_suite(SHARED_GROUP)
            self.assertEqual(stderr.getvalue(), "")

        launch(names)
        for reported, returncode in ((names[1:], 0), (names + names[:1], 0), ([], 0), (None, 0), (names, 1)):
            with self.subTest(reported=reported, returncode=returncode), \
                    self.assertRaisesRegex(AssertionError, r"(?m)^    OK$"):
                launch(reported, returncode)
        self.assertEqual(len({checkout.name for checkout in checkouts}), 6)


PAPER1_INDEX = "6ee4cbd2f:docs/paper/paper1/fill_index.md"
MAIN_OWNED = {"P1-BY-END", "P1-BY-MANIFEST", "P1-RELEASE-BYTES"}
LEAD_FILLED = {
    "P1-BY-FIG-S1", "P1-BY-FIG-S2",
    "P1-BY-X5-AR-rails", "P1-BY-X5-AR-dc", "P1-BY-X5-AR-rest",
}
NO_REAL_CASE = ("Every held-out model had at least one computed pass at every boundary, so the labelling rule of "
                "deviation BY-LABEL-1 applied to no real model.")
CAPTION_WORDING = (
    "† Per-request decode durations of this model's pass-1 session were read and published "
    "before the stage-1 commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. "
    "The model stays in the registered families."
)
ACTIVE_WORDING = (
    "The registered answer is therefore `active`. The answer records the resident-size line's "
    "overprediction on all three MoE models. It does not by itself show that the bytes line succeeded:"
)
PRECEDENCE = ("The registered rule checks the resident pattern first, so it prints `active` whether or not "
              "the bytes line also misses.")
TWO_MISSES = ("At this boundary the bytes line also underpredicts all three MoE models: each measured interval "
              "lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither "
              "line predicts these models within the registered uncertainty.")
RL235_NOTE = (
    "The first stage-2 comparison stopped: 4 of 268,086 fields were above the bar, all of them the meter "
    "attribution floor of one held-out model's first pass on its flagged-inclusive lines, at DC input and at rest. "
    "The stop was attributed from the registration's text and the programs, from field names and counts alone, "
    "before anyone had read a held-out value (deviation BY-AGREE-2). The analysis and the twin agreed on that floor. "
    "The comparison program was also comparing it with the twin's floor for the primary line, which is a different "
    "quantity. That second comparison was removed for flagged-inclusive lines, for the meter floor and for the rails "
    "floor, which shared it and had not differed. Neither implementation, no output and no commitment changed, and "
    "only the comparison was run again. The counts above are from the corrected program (`aaaaaaaa…`)."
)


def write(path, value):
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")


def inventory(directory):
    path = directory / "analysis-output.sha256"
    rows = [f"{fill.digest(member)}  {member.name}\n" for member in sorted(directory.glob("*.json"))]
    path.write_text("".join(rows), encoding="ascii")
    return fill.digest(path)


class _FixturePath(type(Path())):
    """The synthetic exporter asks about the same inventory paths for every bundle.

    Keep pathlib's containment algorithm and reuse its immutable parent paths for
    the life of each path. No file contents, directory listings or stats are cached.
    """

    @cached_property
    def parents(self):
        return tuple(super().parents)


def build(root):
    with mock.patch.object(agreement.export_runs, "Path", _FixturePath):
        manifest = archive_campaign(root, non_claim=False, release="none", pass_duration_scales=(.18, .24),
                                    subpack_sessions=True, uncollected_sessions=("bytes-s4-p2",), battery_assist=True)
    write(root / "manifest.json", manifest)
    run_both(root, manifest)
    if sum(path.stat().st_size for path in root.rglob("*") if path.is_file()) >= 200_000_000:
        raise AssertionError("synthetic fixture exceeded 200 MB")
    comparison = compare_campaign(root)
    if comparison.above():
        raise AssertionError("registered comparer did not pass the synthetic fixture")
    return comparison


def release_fixture(root, comparison):
    out = root / "out"
    analysis = out / "a-held"
    record = fill.load_json(analysis / "analysis_record.json")
    heads = record["stage1_verification"]
    attempts = {}
    reports = {}
    for stage in ("blinded-post", "heldout"):
        counts = {"compared": 0, "equal": 0, "under_bar": 0, "above_bar": 0}
        for row in comparison.rows:
            if row["stage"] == stage:
                counts["compared"] += 1
                counts[row["status"]] += 1
        summary = {stage: {"total": counts, "boundaries": {}}}
        path = out / f"{stage}-counts.json"
        write(path, summary)
        reports[stage] = path
        digest = fill.digest(path)
        attempts[stage] = {"counts": summary, "sha256": digest, "summary_sha256": digest}

    containment = {
        stage: {"rows_held": entry["counts"][stage]["total"]["compared"],
                "rows_new": entry["counts"][stage]["total"]["compared"], "rows_left_over": 0}
        for stage, entry in attempts.items()
    }
    containment_path = out / "containment.json"
    write(containment_path, {"heldout": containment["heldout"]})
    release = {
        "event_a": {"commit": heads["stage1_commit"], "github_push_utc": heads["pushed_utc"],
                    "predictions_sha256": record["predictions_sha256"]},
        "event_b": {"ref": "refs/heads/records/2026-11-bytes-stage1"},
        "manifest_sha256": record["manifest_sha256"],
        "key_release": {"released_utc": "2026-11-02T10:01:00+00:00"},
        "outputs": {"analysis_sha256": inventory(analysis), "analysis_inventory": "analysis-output.sha256",
                    "twin_sha256": fill.digest(out / "t-2.json"), "comparisons": attempts},
        "evaluating_code": {"bytes_analysis_sha256": record["bytes_analysis_sha256"],
                            "comparer_code_sha256": "a" * 64},
        "registration_sha256": {"bytes_pack_v1": hashlib.sha256(b"synthetic registration").hexdigest()},
        "rl235": {"deviation": "BY-AGREE-2", "hold": {"above_bar": 4, "compared": 268086},
                  "comparer_sha256_at_h": "a" * 64, "phases": {
            stage: {"held": entry, "new": entry, "containment": {stage: containment[stage]}}
            for stage, entry in attempts.items()}},
        "second_commitment": None,
    }
    release_path = out / "release-record.json"
    write(release_path, release)
    return release, release_path, reports, containment_path


def write_paper_index(root):
    path = root / "fill_index.md"
    path.write_bytes(subprocess.check_output(["git", "show", PAPER1_INDEX], cwd=ROOT))
    return path


def fill_command(root, record, out):
    stages = root / "out"
    return [
        sys.executable, str(ROOT / "scripts/bytes_fill.py"), "--fill-index", str(root / "fill_index.md"),
        "--analysis", str(stages / "a-held"),
        "--twin", str(stages / "t-2.json"), "--expect-analysis-sha256",
        fill.digest(stages / "a-held/analysis-output.sha256"), "--release-record", str(record),
        "--expect-release-sha256", fill.digest(record),
        "--predictions", str(stages / "a-fit/predictions.json"), "--out", str(out),
    ]


class FillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix="bytes-fill-")
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.analysis = cls.root / "out/a-held"
        cls.twin = cls.root / "out/t-2.json"
        cls.index = write_paper_index(cls.root)
        cls.release, cls.release_path, cls.reports, cls.containment = release_fixture(cls.root, build(cls.root))

    def run_fill(self, name, **arguments):
        destination = self.root / name
        command = fill_command(self.root, self.release_path, destination)
        for option, value in arguments.items():
            flag = "--" + option.replace("_", "-")
            if flag in command:
                command[command.index(flag) + 1] = str(value)
            else:
                command.extend((flag, str(value)))
        if "release_record" in arguments and "expect_release_sha256" not in arguments:
            command[command.index("--expect-release-sha256") + 1] = fill.digest(arguments["release_record"])
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False), destination

    def test_all_fill_index_slots_and_reader_pass(self):
        result, destination = self.run_fill("full", comparison_report=self.reports["heldout"],
                                            containment=self.containment)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        slots = fill.load_json(destination / "slots.json")
        index = self.index.read_text(encoding="utf-8")
        expected = set(re.findall(r"^\| `(P1-(?:BY-[^\x60]+|ABS-PART2|RELEASE-BYTES))` \|", index, re.M))
        self.assertEqual(expected, slots.keys() | LEAD_FILLED)
        self.assertFalse(slots.keys() & (MAIN_OWNED | LEAD_FILLED))
        self.assertEqual(set(slots[fill.AR_MISSES]), set(fill.BOUNDARIES))
        for prose in slots[fill.AR_MISSES].values():
            self.assertEqual(prose.count("bytes envelope"), 3)
        self.assertIn("deviation BY-AGREE-2", slots["P1-BY-TWIN"]["deviation"])
        self.assertIn("Llama-3.3-70B†", slots["P1-BY-H1-WORDS-rails"])
        self.assertIn("HC3", slots["P1-BY-H2-TABLE"])
        self.assertIn("without assisted members", slots["P1-BY-TABLE"])
        self.assertTrue(slots["P1-BY-ONEPASS"]["rails"])
        self.assertTrue(slots["P1-BY-H2-TWOPASS"])
        self.assertEqual({row["line"] for row in slots["P1-BY-H2-TWOPASS"]},
                         {"sensitivity: models with two computed passes only"})
        markdown = (destination / "tables.md").read_text()
        for slot in fill.TABLE_IDS:
            self.assertIn(slots[slot], markdown)
            self.assertIn(CAPTION_WORDING, slots[slot])
        self.assertIn("Each fit-cell endpoint envelope (registered term: prediction interval) "
                      "propagates fit-point uncertainty only.", slots["P1-BY-H1-TABLE"])
        report = fill.load_json(destination / "reader-check.json")
        self.assertGreater(report["compared"], 0)
        self.assertEqual(report["equal"], report["compared"])
        self.assertEqual((report["differing"], report["differing_slot_ids"]), (0, []))
        self.assertEqual(report["unavailable_fit_cells"], 0)
        self.assertEqual(slots["P1-BY-TWIN"]["deviation"], RL235_NOTE)
        self.assertEqual(slots["P1-BY-SESSIONS"], "HOLD session census unavailable")
        self.assertNotIn("BY-LABEL-1", json.dumps(slots["P1-BY-COMMIT"]))
        self.assertEqual(slots["P1-BY-LINES"]["timing"],
                         "The BYTES predictions were public on GitHub by 1 November 2026 at 10:01:00 UTC, "
                         "before the stage-2 release.")
        event = self.release["event_a"]
        self.assertEqual(slots["P1-BY-LINES"]["predictions SHA-256"], event["predictions_sha256"][:8] + "…")
        self.assertEqual(slots["P1-BY-LINES"]["commit"], event["commit"][:8] + "…")
        self.assertEqual(set(slots["P1-BY-H2-RHO-ALT"]), {"DC input", "rest"})
        self.assertIn("Label-offset ρ = ", slots["P1-BY-H2-RHO-ALT"]["DC input"])
        self.assertIn("P₀ or c (W)", slots["P1-BY-H2-TABLE"])
        self.assertIn("OLS lower", slots["P1-BY-H2-TABLE"])
        self.assertIn(NO_REAL_CASE, markdown)
        self.assertTrue(slots["P1-ABS-PART2"].startswith("The H1 words of the held-out models were "))
        self.assertIn(ACTIVE_WORDING, slots["P1-ABS-PART2"])
        self.assertIn(PRECEDENCE, slots["P1-BY-CONCLUSION"])
        self.assertIn(
            "The word is a predictive comparison of three frozen lines fitted on three dense models. "
            "A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), "
            "so the word does not identify which physical traffic sets the energy.", slots["P1-BY-CONCLUSION"])
        self.assertTrue(slots["P1-BY-CONCLUSION"].startswith("The H1 words of the three MoE models were "))
        self.assertIn("The registered active-or-resident results were `active` at the rails, "
                      "`active` at the DC input and `active` for the rest.", slots["P1-BY-CONCLUSION"])
        self.assertTrue(slots["P1-BY-CONCLUSION"].endswith(
            "Dense held-out models test linearity over the format-derived bytes range; "
            "their small rival splits do not identify the hypothesis."))
        self.assertIn("The fitted slopes in J per format-derived GB were", slots["P1-BY-CONCLUSION"])
        self.assertIn("| rest |", slots["P1-BY-H1-TABLE"])

    def test_stale_fill_index_holds(self):
        text = self.index.read_text(encoding="utf-8")
        rows = text.splitlines(keepends=True)
        fit_range = next(row for row in rows if row.startswith("| `P1-BY-FITRANGE` |"))
        x5_rest = next(row for row in rows if row.startswith("| `P1-BY-X5-AR-rest` |"))
        stale_indexes = {
            "missing-renderer-slot": text.replace(fit_range, ""),
            "missing-lead-slot": text.replace(x5_rest, ""),
            "unexpected-slot": text + fit_range.replace("`P1-BY-FITRANGE`", "`P1-BY-UNREVIEWED`", 1),
            "duplicate-id": text + fit_range,
        }
        for name, stale in stale_indexes.items():
            with self.subTest(name=name):
                path = self.root / f"{name}.md"
                path.write_text(stale, encoding="utf-8")
                result, destination = self.run_fill(name, fill_index=path)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", "HOLD fill index\n"))
                self.assertFalse(destination.exists())
        with self.subTest(name="missing-flag"):
            destination = self.root / "missing-index-flag"
            command = fill_command(self.root, self.release_path, destination)
            flag = command.index("--fill-index")
            del command[flag:flag + 2]
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertIn("required: --fill-index", result.stderr)
            self.assertFalse(destination.exists())

    def test_fill_index_digest_pins_complete_bytes_rows_only(self):
        text = self.index.read_text(encoding="utf-8")
        rows = [line for line in text.splitlines()
                if re.match(r"^\| `P1-(?:BY-|ABS-PART2`|RELEASE-BYTES`)", line)]
        expected = hashlib.sha256(("\n".join(rows) + "\n").encode("utf-8")).hexdigest()
        result, _ = self.run_fill("pinned-index", fill_index_sha=expected)
        self.assertEqual((result.returncode, result.stderr), (0, ""))

        edited = self.root / "edited-index.md"
        edited.write_bytes(("An unrelated line\n" + text).replace("\n", "\r\n").encode("utf-8"))
        result, _ = self.run_fill("pinned-index-unrelated-edit", fill_index=edited, fill_index_sha=expected)
        self.assertEqual((result.returncode, result.stderr), (0, ""))

        row = next(line for line in rows if line.startswith("| `P1-BY-AR-rest` |"))
        edited.write_text(text.replace(row, row.replace("` | ", "` | Edited instruction. ", 1)), encoding="utf-8")
        result, destination = self.run_fill("stale-index-digest", fill_index=edited, fill_index_sha=expected)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", "HOLD fill index digest\n"))
        self.assertFalse(destination.exists())

    def test_inventory_hash_mismatch_holds(self):
        result, destination = self.run_fill("bad-digest", expect_analysis_sha256="0" * 64)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, "", "HOLD analysis-output inventory\n"))
        self.assertFalse(destination.exists())

    def test_inventory_member_mismatch_holds(self):
        source = self.root / "member-mismatch"
        source.mkdir()
        (source / "h1.json").write_text("[]\n")
        expected = inventory(source)
        (source / "h1.json").write_text("{}\n")
        result, _ = self.run_fill("bad-member", analysis=source, expect_analysis_sha256=expected)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD analysis-output inventory\n"))

    def test_record_analysis_digest_must_equal_expected_inventory_digest(self):
        record = deepcopy(self.release)
        record["outputs"]["analysis_sha256"] = "f" * 64
        path = self.root / "release-other-inventory.json"
        write(path, record)
        result, destination = self.run_fill("release-inventory-mismatch", release_record=path)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD release record binding\n"))
        self.assertFalse(destination.exists())

    def test_release_record_has_its_own_digest_binding(self):
        result, destination = self.run_fill("release-digest-mismatch", expect_release_sha256="f" * 64)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD release record digest\n"))
        self.assertFalse(destination.exists())

    def test_wrong_rl235_census_holds(self):
        record = deepcopy(self.release)
        record["rl235"]["hold"]["compared"] -= 1
        path = self.root / "release-other-hold.json"
        write(path, record)
        result, destination = self.run_fill("rl235-mismatch", release_record=path)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD RL-235 attribution\n"))
        self.assertFalse(destination.exists())

    def test_zero_comparisons_hold(self):
        for stage in ("blinded-post", "heldout"):
            with self.subTest(stage=stage):
                record = deepcopy(self.release)
                counts = record["outputs"]["comparisons"][stage]["counts"][stage]["total"]
                counts.update(dict.fromkeys(counts, 0))
                self.assert_release_holds(f"zero-compared-{stage}", record, "release record binding")

    def test_above_bar_release_comparisons_hold(self):
        record = deepcopy(self.release)
        counts = record["outputs"]["comparisons"]["heldout"]["counts"]["heldout"]["total"]
        counts["above_bar"] = 1
        counts["equal"] -= 1
        self.assert_release_holds("above-bar-release", record, "release agreement")

    def test_release_chronology_holds(self):
        record = deepcopy(self.release)
        record["event_a"]["github_push_utc"] = record["key_release"]["released_utc"]
        self.assert_release_holds("chronology", record, "release chronology")

    def test_second_commitment_holds(self):
        record = deepcopy(self.release)
        record["second_commitment"] = {"predictions_sha256": "b" * 64}
        self.assert_release_holds("second-commitment", record, "post-agreement alternative inputs")

    def test_unequal_rl235_comparer_digests_hold_at_attribution_gate(self):
        record = deepcopy(self.release)
        record["rl235"]["comparer_sha256_at_h"] = "b" * 64
        self.assert_release_holds("comparer-contradiction", record, "RL-235 attribution")

    def assert_release_holds(self, name, record, gate):
        path = self.root / f"{name}-release.json"
        write(path, record)
        result, destination = self.run_fill(name, release_record=path)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", f"HOLD {gate}\n"))
        self.assertFalse(destination.exists())

    def test_per_run_only_inventory_refused(self):
        source = self.root / "per-run-only"
        source.mkdir()
        # Correctly hashed opaque rows still cannot supply the required tables.
        write(source / "per-run.json", [{"run_id": "synthetic-row", "energy_j": 1}])
        result, destination = self.run_fill("per-run-only-output", analysis=source,
                                            expect_analysis_sha256=inventory(source))
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, "", "HOLD analysis printed-table records\n"))
        self.assertFalse(destination.exists())

    def test_reader_flags_a_bound_above_bar_difference(self):
        source = fill.load_json(self.twin)
        model = next(iter(source["cells"]))
        point = source["cells"][model]["passes_mean"]["boundaries"]["rails"]["quantities"]["gross"]
        point["E_dec_j"] += 1
        self.assert_twin_holds("planted", source, "P1-BY-TABLE")

    def test_reader_ignores_a_renderer_supplied_energy_bar(self):
        class WideBarCell(fill.Cell):
            bar = 1e9

        slots, projected, tables, directions, frozen = self.evaluate_case(lambda points, frozen: None)
        output = fill.load_json(self.twin)
        model = next(iter(output["cells"]))
        point = output["cells"][model]["passes_mean"]["boundaries"]["rails"]["quantities"]["gross"]
        label = fill.twin_model_label(output["manifest"][model]["model"])
        row = tables[0]["rails", *fill.PRIMARY, label, "pass mean"]
        cell = row["m"]
        row["m"] = WideBarCell(cell.value, cell.decimals)
        point["E_dec_j"] += 50
        check = self.check_reader(slots, projected, tables, directions, frozen, output)
        self.assertEqual((check["differing"], check["differing_slot_ids"]), (1, ["P1-BY-TABLE"]))

    def test_fit_range_uses_admitted_tau_at_the_fit_endpoint(self):
        output = fill.load_json(self.twin)
        model = next(model for model in output["cells"] if model not in fill.twin.FIT_SET)
        name = output["manifest"][model]["model"]
        points = fill.load_json(self.analysis / "model_estimates.json")
        rails = [p for p in points if fill.group(p) == ("rails", *fill.PRIMARY)]
        endpoint = min(p["time"] for p in rails if p["role"] == "fit")
        target = next(p for p in rails if p["model"] == name)
        target["time"] = endpoint
        twin_point = output["cells"][model]["passes_mean"]["boundaries"]["rails"]["quantities"]["gross"]
        twin_point["tau_s_per_step"] = endpoint - 1e-12  # Neon's sub-bar endpoint probe.

        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            edge = Path(tmp)
            analysis_path = edge / "analysis"
            analysis_path.mkdir()
            for member in self.analysis.glob("*.json"):
                if member.name != "model_estimates.json":
                    (analysis_path / member.name).hardlink_to(member)
            write(analysis_path / "model_estimates.json", points)
            twin_path = edge / "twin.json"
            write(twin_path, output)
            record = deepcopy(self.release)
            record["outputs"].update(analysis_sha256=inventory(analysis_path), twin_sha256=fill.digest(twin_path))
            release_path = edge / "release.json"
            write(release_path, record)
            result, destination = self.run_fill("fit-range-endpoint", analysis=analysis_path, twin=twin_path,
                                                expect_analysis_sha256=record["outputs"]["analysis_sha256"],
                                                release_record=release_path)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        slots = fill.load_json(destination / "slots.json")
        self.assertEqual(slots["P1-BY-FITRANGE"]["rails"][fill.model_label(name)]["τ"], "in range")
        self.assertEqual(fill.load_json(destination / "reader-check.json")["differing"], 0)

    def test_reader_flags_a_bound_moe_direction_difference(self):
        source = fill.load_json(self.twin)
        models = source["h1"]["rails"]["passes_mean"]["models"]
        check = next(check for model in fixture_twin.MOE for check in models[model]["checks"].values()
                     if check["miss"] is not None)
        check["miss"] = "prediction_below" if check["miss"] == "prediction_above" else "prediction_above"
        self.assert_twin_holds("planted-direction", source, fill.AR_MISSES)

    def test_reader_checks_the_twin_answer_word(self):
        source = fill.load_json(self.twin)
        word = source["h1"]["rails"]["passes_mean"]["active_or_resident"]
        word["answer"] = "mixed" if word["answer"] == "active" else "active"
        self.assert_twin_holds("planted-answer", source, "P1-BY-AR-rails")

    def test_twin_only_slot_mismatch_holds(self):
        independent = fill.reader_slots

        def changed_wording(*args):
            slots = independent(*args)
            slots["P1-BY-CONCLUSION"] += " Synthetic change to the reader's wording."
            return slots

        destination = self.root / "twin-only-wording"
        stderr = StringIO()
        with mock.patch.object(fill, "reader_slots", changed_wording), redirect_stderr(stderr):
            status = fill.main(fill_command(self.root, self.release_path, destination)[2:])
        self.assertEqual((status, stderr.getvalue()), (1, "HOLD reader check\n"))
        self.assertEqual({p.name for p in destination.iterdir()}, {"reader-check.json"})
        check = fill.load_json(destination / "reader-check.json")
        self.assertEqual((check["differing"], check["differing_slot_ids"]), (1, ["P1-BY-CONCLUSION"]))

    def test_reader_only_note_mismatch_holds(self):
        independent = fill.reader_outcome_notes

        def changed_note(*args):
            return independent(*args) + ["Extra sentence in the reader's Table 9 notes."]

        destination = self.root / "twin-only-note"
        stderr = StringIO()
        with mock.patch.object(fill, "reader_outcome_notes", changed_note), redirect_stderr(stderr):
            status = fill.main(fill_command(self.root, self.release_path, destination)[2:])
        self.assertEqual((status, stderr.getvalue()), (1, "HOLD reader check\n"))
        self.assertEqual({p.name for p in destination.iterdir()}, {"reader-check.json"})
        check = fill.load_json(destination / "reader-check.json")
        self.assertEqual((check["differing"], check["differing_slot_ids"]), (1, ["P1-BY-H1-TABLE"]))

    def test_reader_holds_on_derivative_sign_or_relative_difference(self):
        for change, factor in (("sign", -1), ("relative", 1.000002)):
            with self.subTest(change=change):
                source = fill.load_json(self.twin)
                row = source["h2"]["dc_input"]["passes_mean"]["resident_extended"]["rho_j_per_GB"]["offset"]
                self.assertNotEqual(row["d_beta_d_delta_per_ms"], 0)
                row["d_beta_d_delta_per_ms"] *= factor
                self.assert_twin_holds(f"derivative-{change}", source, "P1-BY-H2-TABLE")

    def assert_twin_holds(self, name, source, slot):
        twin = self.root / f"{name}-twin.json"
        write(twin, source)
        try:
            record = self.root / f"{name}-release.json"
            release = {**self.release, "outputs": {**self.release["outputs"], "twin_sha256": fill.digest(twin)}}
            write(record, release)
            result, destination = self.run_fill(name, twin=twin, release_record=record)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", "HOLD reader check\n"))
            self.assertEqual({p.name for p in destination.iterdir()}, {"reader-check.json"})
            check = fill.load_json(destination / "reader-check.json")
            self.assertEqual(check["differing"], 1)
            self.assertEqual(check["differing_slot_ids"], [slot])
        finally:
            twin.unlink()

    def test_unaccounted_for_moe_point_holds_cleanly(self):
        source = self.root / "missing-h1"
        shutil.copytree(self.analysis, source)
        records = fill.load_json(source / "h1.json")
        missing = next(row for row in records if row["pass_id"] == "mean" and row["boundary"] == "rails"
                       and (row["basis"], row["selection"]) == fill.PRIMARY
                       and fixture_twin.canon(row["model"]) in fixture_twin.MOE)
        records.remove(missing)
        write(source / "h1.json", records)
        result, destination = self.run_fill("missing-h1-output", analysis=source,
                                            expect_analysis_sha256=inventory(source))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", "HOLD MoE directional checks\n"))
        self.assertFalse(destination.exists())

    def evaluate_case(self, revise):
        points = fill.load_json(self.analysis / "model_estimates.json")
        frozen = fill.load_json(self.root / "out/a-fit/predictions.json")
        revise(points, frozen)
        raw = {"model_estimates": points, "analysis_record": fill.load_json(self.analysis / "analysis_record.json"),
               **analysis.evaluate(points, frozen)}
        projected = {name.removesuffix(".json"): fill.project(raw[name.removesuffix(".json")], shape)
                     for name, shape in fill.ANALYSIS_READS.items()}
        tables = (fill.primary_table8(projected["model_estimates"]), fill.primary_table9(projected),
                  fill.primary_table10(projected))
        printed = tuple(fill.table_markdown(i, rows) for i, rows in enumerate(tables))
        directions = fill.primary_ar_misses(projected)
        slots = fill.result_slots(projected, tables, printed, directions)
        return slots, projected, tables, directions, frozen

    def test_evaluate_mixed_and_boundary_specific_headline(self):
        def revise(points, frozen):
            set_synthetic_envelopes(points, frozen)
            for point in moe_points(points, "rails"):
                if point["model"].startswith("Qwen3-Next"):
                    point.update(e=2, lower=0.75, upper=3.25)
            next(row for row in frozen["rival_lines"] if fill.group(row) == ("rest", *fill.PRIMARY))["lines"] = None

        slots, *_ = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "`mixed`")
        self.assertEqual(slots["P1-BY-AR-dc"], "`active`")
        self.assertIn("`mixed` at the rails and `active` at the DC input", slots["P1-ABS-PART2"])
        self.assertIn("At the rails, the registered answer is `mixed`:", slots["P1-ABS-PART2"])
        self.assertIn("The registered active-or-resident results were `mixed` at the rails and `active` at the DC input, "
                      "with no active-or-resident answer at the rest boundary.", slots["P1-BY-CONCLUSION"])
        self.assertIn("H1 requires complete fit cells for the rest.", slots["P1-BY-CONCLUSION"])

    def test_evaluate_time_only_and_unresolved_keep_the_h1_caveat(self):
        def revise(points, frozen):
            for row in frozen["rival_lines"]:
                if (row["basis"], row["selection"]) == fill.PRIMARY:
                    row["lines"] = {h: {"line": [e, 0], "corners": [[e, 0]]}
                                    for h, e in (("bytes", 1), ("resident", 3), ("time", 2))}
            for point in points:
                if point["role"] == "heldout" and (point["basis"], point["selection"]) == fill.PRIMARY:
                    point.update(e=2, lower=1.75, upper=3.25 if point["model"].startswith("Llama") else 2.25)

        slots, _, tables, _, _ = self.evaluate_case(revise)
        words = {row["word"].value for (_, _, line), row in tables[1].items() if line == "pass mean"}
        self.assertEqual(words, {"time", "unresolved"})
        caveat = ("The word is a predictive comparison of three frozen lines fitted on three dense models. "
                  "A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), "
                  "so the word does not identify which physical traffic sets the energy.")
        for slot in ("P1-ABS-PART2", "P1-BY-CONCLUSION"):
            self.assertIn(caveat, slots[slot])

    def test_evaluate_both_patterns_and_touching_endpoints(self):
        def revise(points, frozen):
            set_synthetic_envelopes(points, frozen)
            for point in moe_points(points, "DC input"):
                point.update(e=2, lower=1, upper=3)

        slots, _, tables, directions, _ = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "`active`")
        self.assertIn(ACTIVE_WORDING, slots["P1-BY-CONCLUSION"])
        self.assertIn(PRECEDENCE + " " + TWO_MISSES, slots["P1-BY-CONCLUSION"])
        self.assertEqual(slots["P1-BY-CONCLUSION"].count(TWO_MISSES), 1)
        for (boundary, model), row in directions.items():
            if boundary == "DC input":
                self.assertTrue(all(cell.value == "overlap" for cell in row.values()))
                self.assertEqual(tables[1][boundary, model, "pass mean"]["word"].value, "unresolved")

    def test_active_with_only_some_bytes_envelopes_below_omits_the_headline_caveat(self):
        for below in (1, 2):
            with self.subTest(below=below):
                def revise(points, frozen):
                    set_synthetic_envelopes(points, frozen)
                    for point in list(moe_points(points, "rails"))[below:]:
                        point.update(lower=1, upper=2.25)
                    for point in moe_points(points, "DC input"):
                        point.update(lower=1, upper=2.25)
                    for row in frozen["rival_lines"]:
                        if fill.group(row) == ("rest", *fill.PRIMARY):
                            row["lines"] = None

                slots, _, _, directions, _ = self.evaluate_case(revise)
                self.assertEqual(slots["P1-BY-AR-rails"], "`active`")
                self.assertEqual(sum(cells["bytes"] == fill.Cell("below") for (b, _), cells in directions.items()
                                     if b == "rails"), below)
                for slot in ("P1-ABS-PART2", "P1-BY-CONCLUSION"):
                    self.assertNotIn(TWO_MISSES, slots[slot])

    def test_evaluate_missing_point_uses_a4_and_unruled_history_holds(self):
        def revise(points, frozen):
            point = next(moe_points(points, "rails"))
            point.update(status="unavailable", reason="all passes refused", pass_status="no_pass", n_passes=0)
            for item in point["passes"]:
                item.update(status="unavailable", reason="fewer than five kept units per stratum")

        slots, projected, *_ = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "no answer (2 of the three MoE models had a point)")
        self.assertIn("no active-or-resident answer at the rails", slots["P1-ABS-PART2"])
        self.assertIn("At the rails no active-or-resident answer is printed.", fill.outcome_notes(projected))
        refused = next(p for p in moe_points(projected["model_estimates"], "rails") if p["pass_status"] == "no_pass")
        model = fill.model_label(refused["model"])
        reason = refused["passes"][0]["reason"]
        prefix = f"{model} has no point and no H1 word at the rails: one pass was collected for it, and "
        suffix = (". Its row in Table 9 carries the status `missing`, which in that table means only that "
                  "there is no H1 word (deviation BY-LABEL-1).")
        for pass_id, status, cause in (
                (1, "unavailable", f"that pass was refused ({reason})"),
                (1, "missing", "the withheld rows of that pass were missing (flag `bytes.withheld_missing`)"),
                (2, "unavailable", f"that pass was refused ({reason})")):
            with self.subTest(pass_id=pass_id, status=status):
                refused["passes"] = [{"status": status, "pass_id": pass_id, "reason": reason, "withheld_row_count": 0}]
                self.assertIn(prefix + cause + suffix, fill.outcome_notes(projected).split("\n\n"))
                twin_output = fill.load_json(self.twin)
                twin_passes = fill.twin_table8(twin_output)
                key = ("rails", *fill.PRIMARY, model)
                twin_passes[key + ("pass mean",)]["pass status"] = "no pass"
                twin_passes.pop(key + (f"pass {3 - pass_id}",), None)
                twin_passes[key + (f"pass {pass_id}",)] = {"status": status, "reason": reason}
                self.assertIn(prefix + cause + suffix, fill.reader_outcome_notes(twin_output, twin_passes))
        for history in ([], [{"pass_id": 1, "status": "computed"}]):
            with self.subTest(history=history):
                refused["passes"] = history
                with self.assertRaisesRegex(fill.Hold, re.escape(f"unruled no-point pass history for {model} at rails")):
                    fill.outcome_notes(projected)

    def test_evaluate_two_missing_points_join_a4_with_and(self):
        def revise(points, frozen):
            for point in sorted(moe_points(points, "rails"), key=lambda p: p["model"])[:2]:
                point.update(status="unavailable", reason="all passes refused", pass_status="no_pass", n_passes=0)
                for item in point["passes"]:
                    item.update(status="unavailable", reason="fewer than five kept units per stratum")

        slots, projected, *_ = self.evaluate_case(revise)
        self.assertIn("Qwen3-30B-A3B (all passes refused) and Qwen3-Next-80B-A3B (all passes refused) had no point.",
                      fill.outcome_notes(projected))
        self.assertEqual(slots["P1-BY-FITRANGE"]["rails"]["Qwen3-30B-A3B"],
                         dict.fromkeys(("b", "R", "τ"), "unavailable (all passes refused)"))

    def test_evaluate_missing_fit_cell_measured_only_and_reader_count(self):
        def revise(points, frozen):
            next(row for row in frozen["rival_lines"] if fill.group(row) == ("rails", *fill.PRIMARY))["lines"] = None

        slots, projected, tables, directions, frozen = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "no answer (H1 requires complete fit cells)")
        self.assertEqual(slots["P1-BY-H1-WORDS-rails"], "H1 requires complete fit cells")
        self.assertNotIn("rails", slots["P1-BY-LOGR"])
        self.assertNotIn("At the rails no active-or-resident answer is printed.", fill.outcome_notes(projected))
        self.assertIn("The registered active-or-resident results were no active-or-resident answer at the rails, "
                      "`active` at the DC input and `active` for the rest.", slots["P1-BY-CONCLUSION"])
        self.assertIn("H1 requires complete fit cells at the rails.", slots["P1-BY-CONCLUSION"])
        for (boundary, _, _), row in tables[1].items():
            if boundary == "rails":
                self.assertEqual(set(row), {"reason", "measured", "measured lower", "measured upper"})
                self.assertEqual(row["reason"].value, "H1 requires complete fit cells")
        twin_output = fill.load_json(self.twin)
        block = twin_output["h1"]["rails"]["passes_mean"]
        block.update(status="refused_fit_set_incomplete", models={},
                     active_or_resident={"answer": "missing", "reason": "H1 requires complete fit cells"})
        block.pop("lines")
        result = self.check_reader(slots, projected, tables, directions, frozen, twin_output)
        self.assertEqual(result["unavailable_fit_cells"], 1)
        self.assertEqual(result["differing_slot_ids"], [])

    def test_incomplete_fit_suppresses_no_real_case_when_a_pass_is_missing(self):
        def revise(points, frozen):
            next(r for r in frozen["rival_lines"] if fill.group(r) == ("rails", *fill.PRIMARY))["lines"] = None
            point = next(p for p in points if p["role"] == "heldout" and fill.group(p) == ("rails", *fill.PRIMARY))
            point.update(status="unavailable", reason="all passes refused", pass_status="no_pass", n_passes=0)
            for item in point["passes"]:
                item.update(status="unavailable", reason="fewer than five kept units per stratum")

        _, projected, *_ = self.evaluate_case(revise)
        self.assertEqual(fill.outcome_notes(projected), "")

    def check_reader(self, slots, projected, tables, directions, frozen, twin_output):
        attempts = {stage + " (corrected comparer)": fill.comparison_summary(entry["counts"])
                    for stage, entry in self.release["outputs"]["comparisons"].items()}
        slots.update(fill.release_slots(self.release, projected, frozen, attempts))
        return fill.reader_check(tables, directions, twin_output, projected, slots,
                                 (self.release, projected, frozen), fill.outcome_notes(projected))

    def test_undefined_log_prints_status(self):
        def revise(points, frozen):
            point = next(x for x in points if x["model"].startswith("Llama")
                         and fill.group(x) == ("rails", *fill.PRIMARY))
            point.update(e=-1, lower=-1.25, upper=-0.75)

        slots, _, tables, _, _ = self.evaluate_case(revise)
        expected = "null (status `undefined_nonpositive`)"
        self.assertEqual(tables[1]["rails", "Llama-3.3-70B†", "pass mean"]["R ln ratio"].text(), expected)
        self.assertEqual(slots["P1-BY-LOGR"]["rails"]["Llama-3.3-70B†"],
                         f"b: {expected}, R: {expected}, τ: {expected}")

    def test_evaluate_offset_unavailability_uses_issued_reasons(self):
        def revise(points, frozen):
            point = next(p for p in points if fill.group(p) == ("DC input", *fill.PRIMARY) and p["n_passes"] == 1)
            point.update(meter_offset_bound_w=None, systematics_flag="synthetic bound unavailable",
                         sensitivity_flag="synthetic sensitivity unavailable")

        slots, projected, tables, directions, frozen = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-H2-RHO-ALT"]["DC input"],
                         "Label-offset alternative unavailable (synthetic bound unavailable).")
        row = tables[2]["DC input", *fill.PRIMARY, "primary", "resident_extended", "P₀"]
        self.assertEqual(row["label-offset status"].value, "synthetic bound unavailable")
        self.assertEqual(row["sensitivity_flag"].value, "synthetic sensitivity unavailable")
        self.assertNotIn("offset lower", row)

        twin_output = fill.load_json(self.twin)
        point = next(p for p in projected["model_estimates"]
                     if fill.group(p) == ("DC input", *fill.PRIMARY) and p["pass_status"] == "one_pass")
        model = fixture_twin.canon(point["model"])
        quantities = twin_output["cells"][model]["passes_mean"]["boundaries"]["dc_input"]["quantities"]["gross"]
        quantities.update(meter_offset_bound_w=None, meter_offset_bound_flag="twin synthetic bound reason",
                          meter_offset_sensitivity_flag="twin synthetic sensitivity reason")
        alpha = twin_output["multiplicity"]["H2"]["dc_input"]["passes_mean"]["alpha_per_interval"]
        twin_fits = fill.twin.h2_fits(fill.twin_points(twin_output, "dc_input", "gross"), alpha, offset_terms_apply=True)
        twin_output["h2"]["dc_input"]["passes_mean"].update(twin_fits)
        result = self.check_reader(slots, projected, tables, directions, frozen, twin_output)
        self.assertEqual(result["differing_slot_ids"], [])

    def test_evaluate_rho_alternative_uses_the_offset_decision(self):
        def revise(points, frozen):
            primary = [p for p in points if fill.group(p) == ("DC input", *fill.PRIMARY)]
            for i, point in enumerate(primary):
                point.update(power=100 + 2 * point["BW"] + 4 * point["resident"] / point["time"] + 0.01 * (i % 3),
                             meter_offset_bound_w=1e6)

        slots, projected, *_ = self.evaluate_case(revise)
        row = next(r for r in projected["h2"]
                   if (fill.group(r), r["analysis"]) == (("DC input", *fill.PRIMARY), "primary"))
        self.assertIs(row["resident_adds_nothing"], False)
        self.assertIs(row["resident_adds_nothing_offset"], True)
        self.assertEqual(slots["P1-BY-H2-REG"]["DC input"], "the fitted ρ interval lies wholly above zero")
        self.assertTrue(slots["P1-BY-H2-RHO-ALT"]["DC input"].endswith(" J/GB. Resident adds nothing."))

    def test_twin_rest_refit_handles_a_missing_rails_predictor(self):
        output = fill.load_json(self.twin)
        model = next(iter(output["cells"]))
        output["cells"][model]["passes_mean"]["boundaries"]["rails"]["quantities"]["idle_subtracted"]["status"] = "missing"
        fit = ("rest", "idle-subtracted secondary", "primary", "primary", "rest", "fit")
        self.assertEqual(fill.twin_table10(output)[fit]["status"], "refused")

    def test_committed_lines_use_unsigned_zero_in_both_paths(self):
        frozen = fill.load_json(self.root / "out/a-fit/predictions.json")
        row = next(r for r in frozen["rival_lines"] if fill.group(r) == ("rails", *fill.PRIMARY))
        row["lines"]["bytes"] = {"line": [-1e-9, -1e-9], "corners": [[-1e-9, -1e-9], [-1e-8, -1e-8]]}
        output = fill.load_json(self.twin)
        output["h1"]["rails"]["passes_mean"]["lines"]["bytes"] = {
            "central": {"a": -1e-9, "s": -1e-9},
            "corners": [{"a": -1e-9, "s": -1e-9}, {"a": -1e-8, "s": -1e-8}],
        }
        record = {"analysis_record": fill.load_json(self.analysis / "analysis_record.json")}
        primary = fill.committed_lines(frozen)["rails"]["b"]
        reader = fill.reader_provenance(output, self.release, record, frozen)["P1-BY-LINES"]["registered"]["rails"]["b"]
        expected = {"intercept": "0.000000", "slope": "0.000000",
                    "intercept range": ["0.000000"] * 2, "slope range": ["0.000000"] * 2}
        self.assertEqual(primary, expected)
        self.assertEqual(reader, expected)

    def test_evaluate_two_pass_interval_count_is_distinct_from_borrowed_divisor(self):
        for retained in (4, 0):
            with self.subTest(retained=retained):
                def revise(points, frozen):
                    eligible = [p for p in points if fill.group(p) == ("DC input", *fill.PRIMARY)]
                    for i, point in enumerate(eligible):
                        point.update(n_passes=2 if i < retained else 1)

                slots, projected, tables, _, _ = self.evaluate_case(revise)
                matching = [r for r in slots["P1-BY-H2-TWOPASS"]
                            if (r["boundary"], r["basis"], r["selection"]) == ("DC input", *fill.PRIMARY)]
                if not retained:
                    self.assertEqual(matching, [])
                    self.assertNotIn(("DC input", *fill.PRIMARY, "two_pass_sensitivity", "two_term", "fit"), tables[2])
                    continue
                primary, sensitivity = [r for r in projected["h2"] if fill.group(r) == ("DC input", *fill.PRIMARY)]
                self.assertEqual(len(matching), 1)
                self.assertEqual(matching[0]["intervals emitted"], len(sensitivity["sensitivity_intervals"]))
                self.assertEqual(matching[0]["divisor"], primary["k"])
                self.assertNotEqual(matching[0]["divisor"], matching[0]["intervals emitted"])


def moe_points(points, boundary):
    return (p for p in points if p["moe"] and fill.group(p) == (boundary, *fill.PRIMARY))


def set_synthetic_envelopes(points, frozen):
    for row in frozen["rival_lines"]:
        if (row["basis"], row["selection"]) == fill.PRIMARY and row["boundary"] in ("rails", "DC input"):
            row["lines"] = {h: {"line": [value, 0], "corners": [[value, 0]]}
                            for h, value in (("bytes", 1), ("resident", 3), ("time", 2))}
    for boundary in ("rails", "DC input"):
        for point in moe_points(points, boundary):
            point.update(e=2, lower=1.75, upper=2.25)


class DirectionalTests(unittest.TestCase):
    def test_slot_sources_stop_names_every_slot(self):
        with self.assertRaises(fill.Hold) as stopped:
            with fill.slot_sources("P1-BY-AR", "P1-BY-H1-TABLE", "P1-BY-H2"):
                raise KeyError("synthetic missing field")
        self.assertEqual(str(stopped.exception), "paper slot sources for P1-BY-AR, P1-BY-H1-TABLE, P1-BY-H2")

    def directional_fixture(self, time_prediction, *, missing=False):
        centers = {"bytes": 1, "resident": 3, "time": time_prediction}
        predictions = {h: {"line": (v, 0), "corners": [(v, 0)]} for h, v in centers.items()}
        twin_lines = {h: {"central": {"a": v, "s": 0}, "corners": [{"a": v, "s": 0}]}
                      for h, v in centers.items()}
        basis, selection = fill.PRIMARY
        names = fixture_twin.MOE
        point = {**dict.fromkeys(centers, 1), "e": 2, "lower": 1.75, "upper": 2.25}
        results = {}
        h1 = []
        model_estimates = []
        twin_boundaries = {}
        for boundary, twin_boundary in agreement.BMAP.items():
            available = names[:-1] if missing and boundary == "rails" else names
            data = {name: analysis.h1_point(predictions, point) for name in available}
            expected = {name: {"x": dict.fromkeys(centers, 1), "e": 2, "w": .25, "kind": "moe"}
                        for name in available}
            twin_boundaries[twin_boundary] = {"passes_mean": fixture_twin.h1_words(twin_lines, expected)}
            if len(available) == 3:
                results[boundary] = analysis.active_or_resident(list(data.items()))
            for name in names:
                labels = {"boundary": boundary, "basis": basis, "selection": selection, "model": name}
                if name in data:
                    measure = {"status": "computed"}
                    word = data[name]
                else:
                    reason = "all passes refused"
                    measure = {"status": "unavailable", "reason": reason}
                    word = {"status": "missing", "reason": reason}
                    twin_boundaries[twin_boundary]["passes_mean"]["models"][name] = word
                model_estimates.append({**labels, "moe": True, **measure})
                h1.append({**labels, "role": "heldout", "pass_id": "mean", **word})
        primary = {"model_estimates": model_estimates, "h1": h1, "unavailable": []}
        peer = {"h1": twin_boundaries, "roster": dict.fromkeys(names, {"kind": "moe"}),
                "manifest": {name: {"model": name} for name in names}}
        rendered = fill.primary_ar_misses(primary)
        self.assertEqual({key: {r: v.value for r, v in row.items()} for key, row in rendered.items()},
                         fill.twin_ar_misses(peer))
        return rendered, results, peer

    def test_both_patterns_keep_the_registered_active_precedence(self):
        rendered, words, peer = self.directional_fixture(3)
        for boundary, twin_boundary in agreement.BMAP.items():
            self.assertEqual(words[boundary]["answer"], "active")
            self.assertTrue(all(row["resident_above"] and row["bytes_below"] for row in words[boundary]["misses"]))
            self.assertEqual(peer["h1"][twin_boundary]["passes_mean"]["active_or_resident"]["answer"], "active")
            for model in fixture_twin.MOE:
                self.assertEqual({r: v.value for r, v in rendered[boundary, fill.model_label(model)].items()},
                                 {"bytes": "below", "resident": "above", "time": "above"})

    def test_time_only_overlap(self):
        rendered, words, peer = self.directional_fixture(2)
        self.assertEqual(words["rails"]["answer"], "active")
        for model in fixture_twin.MOE:
            self.assertEqual(peer["h1"]["rails"]["passes_mean"]["models"][model]["word"], "time")
            self.assertEqual({r: v.value for r, v in rendered["rails", fill.model_label(model)].items()},
                             {"bytes": "below", "resident": "above", "time": "overlap"})

    def test_missing_moe_point_refuses_direction_in_both_readers(self):
        rendered, words, peer = self.directional_fixture(2, missing=True)
        self.assertNotIn("rails", words)
        self.assertEqual(peer["h1"]["rails"]["passes_mean"]["active_or_resident"]["answer"], "missing")
        self.assertEqual(rendered["rails", fill.model_label(fixture_twin.MOE[-1])],
                         {"reason": fill.Cell("all passes refused")})

    def test_print_precision_matches_registered_bars_and_uses_unsigned_zero(self):
        self.assertEqual(fill.Cell(-0.0000001, 6).text(), "0.000000")
        self.assertEqual(fill.Cell(-1.0, -2).text(), "0")
        self.assertEqual(fill.Cell(3_700_001, "g").text(), "3700000")
        self.assertEqual(fill.Cell(-0.0000365096, "diagnostic").text(), "-0.0000365096")
        for half in (0, 0.000000000052, 0.00000199, 0.000003, 0.2, 3.5, 999.8):
            row = {"h": half, "B": 0, "P̄ half-width": half}
            key = ("rails", *fill.PRIMARY, "synthetic model", "pass mean")
            self.assertEqual(fill.reader_cell_bar(8, key, "m", row, {}), agreement.bar_energy(half))
            self.assertEqual(fill.reader_cell_bar(8, key, "e", row, {}), agreement.bar_energy(half / fill.twin.DECODE_STEPS))
            self.assertEqual(fill.reader_cell_bar(8, key, "P̄", row, {}), agreement.bar_power(half))
            self.assertEqual(fill.reader_cell_bar(8, key, "τ", row, {}), agreement.bar_no_half_width(2, 2, "time"))
            interval = {"HC3 lower": -half, "HC3 upper": half}
            self.assertEqual(fill.reader_cell_bar(10, (), "estimate", interval, {}), agreement.bar_coefficient(half))
            self.assertEqual(fill.reader_cell_bar(10, (), "HC3 SE", interval, {}), agreement.bar_h2_printed(half))

    def test_fit_range_uses_full_precision_and_nearest_endpoint(self):
        fit = {f"fit-{value}": {"role": "fit", "status": "computed",
                                **dict.fromkeys(("bytes", "resident", "time"), value)} for value in (1, 2, 3)}
        models = {**fit, "held": {"role": "heldout", "status": "computed",
                                  "bytes": 0.9999999, "resident": 3, "time": 3.76}}
        self.assertEqual(fill.primary_fit_ranges({"rails": models})["rails"]["held"],
                         {"b": "outside (0.9999999×)", "R": "in range", "τ": "outside (1.25×)"})
        fit["fit-3"]["status"] = "unavailable"
        self.assertEqual(fill.primary_fit_ranges({"rails": models})["rails"]["held"],
                         dict.fromkeys(("b", "R", "τ"), "unavailable (H1 requires complete fit cells)"))


class GoldenCampaignTests(unittest.TestCase):
    def render(self, case):
        with tempfile.TemporaryDirectory(prefix=f"bytes-fill-{case}-") as directory:
            root = Path(directory) / case
            world, seed, defects, knobs, missing_stores = agreement.CAMPAIGNS[case]
            if case == "resident":
                # Use the ordered sub-packs to exercise a real blinded-post
                # comparison as well as the resident outcome in stage 2.
                knobs = {**knobs, "subpack_sessions": True}
            campaign = (world, seed, defects, knobs, missing_stores)
            with (
                mock.patch.object(agreement, "PASS_SCALES", (.18, .24)),
                mock.patch.dict(agreement.CAMPAIGNS, {case: campaign}),
                mock.patch.object(agreement.export_runs, "Path", _FixturePath),
            ):
                manifest = agreement.build(root, case)
            run_both(root, manifest)
            size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
            self.assertLess(size, 200_000_000)
            comparison = compare_campaign(root)
            self.assertFalse(comparison.above())
            _, release, _, _ = release_fixture(root, comparison)
            write_paper_index(root)
            out = root / "fill"
            result = subprocess.run(fill_command(root, release, out), cwd=ROOT, capture_output=True, text=True)
            report = fill.load_json(out / "reader-check.json") if (out / "reader-check.json").exists() else None
            self.assertEqual(result.returncode, 0, (result.stderr, report))
            return (out / "tables.md").read_text(), fill.load_json(out / "slots.json")

    def test_refused_and_mixed_withholding_campaign(self):
        markdown, slots = self.render("no_point_labels")
        self.assertEqual(slots["P1-BY-AR-rails"], "no answer (2 of the three MoE models had a point)")
        for location in ("at the rails", "at the rest boundary"):
            self.assertIn(
                f"Qwen3-32B has no point and no H1 word {location}: both of its passes were refused "
                "(pass 1: fewer than five kept units per stratum; pass 2: fewer than five kept units per stratum). "
                "The model is not labelled `missing`. Its row in Table 9 carries the status `missing`, which in that "
                "table means only that there is no H1 word (deviation BY-LABEL-1).", markdown)
            self.assertIn(
                f"Llama-3.3-70B† has no point and no H1 word {location}: the withheld rows of pass 1 were missing "
                "(flag `bytes.withheld_missing`) and pass 2 was refused (fewer than five kept units per stratum).",
                markdown)
        self.assertIn("Qwen3-Next-80B-A3B (all passes refused) had no point.", markdown)
        self.assertIn("The registered family size, 21 checks per boundary, is unchanged.", markdown)
        self.assertIn("no H1 word; the reason column says whether the model's rows were withheld-missing "
                      "or its passes refused.", slots["P1-BY-H1-TABLE"])
        self.assertNotIn(NO_REAL_CASE, markdown)
        self.assertIn("no word", slots["P1-BY-H1-OTHER6-rails"])
        self.assertNotIn("`no word`", slots["P1-BY-H1-OTHER6-rails"])

    def test_withheld_campaign(self):
        markdown, slots = self.render("withheld")
        for location in ("at the rails", "at the rest boundary"):
            self.assertIn(
                f"Qwen3.5-122B-A10B has no point and no H1 word {location}: the withheld rows of both of its "
                "passes were missing (flag `bytes.withheld_missing`; 50 and 50 withheld rows recorded in the export "
                "sidecars). The model prints `missing`.", markdown)
        self.assertIn(
            "At the rest boundary no active-or-resident answer is printed. The answer is defined over "
            "the H1 results of all three MoE models, and Qwen3.5-122B-A10B (withheld rows missing) had no point. "
            "The words of the MoE models that do have a point are in Table 9 and are read one model at a time. "
            "No statement about active versus resident bytes is made at this boundary.", markdown)
        self.assertEqual(slots["P1-BY-ONEPASS"]["rails"]["Qwen3-30B-A3B"]["pass 2"], "withheld rows missing")
        self.assertEqual(slots["P1-BY-AR-rest"], "no answer (2 of the three MoE models had a point)")
        self.assertIn("No active-or-resident answer at the rails and no active-or-resident answer at the DC input.",
                      slots["P1-ABS-PART2"])
        self.assertIn("No active-or-resident answer at the rails, no active-or-resident answer at the DC input "
                      "and no active-or-resident answer at the rest boundary.", slots["P1-BY-CONCLUSION"])

    def test_resident_campaign(self):
        markdown, slots = self.render("resident")
        self.assertIn(NO_REAL_CASE, markdown)
        self.assertEqual(slots["P1-BY-AR-rails"], "`resident`")
        self.assertIn(
            "The registered answer is therefore `resident`. The answer records the bytes line's underprediction. "
            "It does not by itself show that the resident line succeeded;", slots["P1-BY-CONCLUSION"])
        self.assertIn("bytes envelope missed below the measured interval", slots[fill.AR_MISSES]["rails"])
