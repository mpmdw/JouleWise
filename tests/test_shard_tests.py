"""Correctness invariants for the module-atomic unittest shard runner."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT / "tests"
sys.path.insert(0, os.fspath(ROOT / "scripts"))

import shard_tests  # noqa: E402


def _suite_modules(suite) -> set[str]:
    modules = set()
    stack = [suite]
    while stack:
        item = stack.pop()
        if isinstance(item, unittest.TestSuite):
            stack.extend(item)
            continue
        module = item.__class__.__module__
        if module.startswith(("test_", "align.")):
            module = f"tests.{module}"
        modules.add(module)
    return modules


def _unittest_discover_module_set() -> set[str]:
    """Inspect unittest's discovered suite without executing any test."""

    old_path = list(sys.path)
    try:
        loader = unittest.TestLoader()
        suite = loader.discover(os.fspath(TESTS_DIR))
    finally:
        sys.path[:] = old_path
    if loader.errors:
        raise AssertionError(f"unittest discovery errors: {loader.errors}")
    return _qualified(_suite_modules(suite))


def _qualified(modules) -> set[str]:
    """``discover -s tests`` names modules relative to tests/, including any
    nested package; the shard manifest names all of them relative to ROOT."""
    return {m if m.startswith("tests.") else f"tests.{m}" for m in modules}


UNTIMED_ALLOWANCE_KEY = "untimed_module_allowance"


def _untimed_allowance_rules(payload) -> dict[str, dict]:
    """Validate and return the timing map's ``untimed_module_allowance`` rules.

    Each non-``_`` key is a module-name prefix (``tests.align.`` covers that
    package; ``tests.test_qwen4`` covers top-level modules with that stem).
    A rule carries ``max_source_bytes`` and a nonempty ``reason``.
    """

    block = payload.get(UNTIMED_ALLOWANCE_KEY, {})
    if not isinstance(block, dict):
        raise AssertionError(f"{UNTIMED_ALLOWANCE_KEY} must be a JSON object")
    rules = {}
    for prefix, rule in block.items():
        if prefix.startswith("_"):
            continue
        if not prefix.startswith("tests.") or len(prefix) <= len("tests."):
            raise AssertionError(f"allowance prefix {prefix!r} must name tests.<something>")
        if not isinstance(rule, dict):
            raise AssertionError(f"allowance for {prefix!r} must be a JSON object")
        limit = rule.get("max_source_bytes")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise AssertionError(f"allowance for {prefix!r} needs a positive max_source_bytes")
        reason = rule.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise AssertionError(f"allowance for {prefix!r} needs a nonempty reason")
        rules[prefix] = rule
    return rules


def _untimed_allowance_violations(modules, timings, exemptions, rules, root: Path):
    """Return discovered modules with no weight that no allowance covers.

    A module without a weight is packed at ``unknown_module_weight_seconds``.
    That is acceptable only for a module under an allowed prefix whose source
    file is no larger than the rule's ``max_source_bytes``; everything else
    needs a measured weight or a documented exemption.
    """

    violations = set()
    for module in set(modules) - set(timings) - set(exemptions):
        source = root.joinpath(*module.split(".")).with_suffix(".py")
        if not any(
            module.startswith(prefix)
            and source.stat().st_size <= rule["max_source_bytes"]
            for prefix, rule in rules.items()
        ):
            violations.add(module)
    return violations


class ShardPartitionInvariantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = shard_tests.discover_test_modules()
        cls.timings = shard_tests.load_timing_map()
        cls.discover_set = _unittest_discover_module_set()

    def test_union_is_full_discover_set_and_partitions_are_disjoint(self):
        self.assertEqual(set(self.modules), self.discover_set)
        for shard_count in (1, 2, 4, 8):
            with self.subTest(shards=shard_count):
                partitions = shard_tests.partition_modules(
                    self.modules, self.timings, shard_count
                )
                flattened = [module for partition in partitions for module in partition]
                self.assertEqual(set(flattened), self.discover_set)
                self.assertEqual(len(flattened), len(self.discover_set))
                self.assertEqual(len(flattened), len(set(flattened)))

    def test_every_discovered_module_has_timing_or_documented_exemption(self):
        """Every module is weighed, exempted, or inside a documented allowance.

        Modules land on many lanes at once, so the allowance lets a small new
        module under a declared prefix (today tests.align. and tests.test_qwen4)
        merge before a CI harvest weighs it, packed at the documented
        unknown_module_weight_seconds.  A module above the size bound, or
        outside every prefix, still fails here until it carries a weight.
        """

        payload = shard_tests._load_timings_payload(shard_tests.DEFAULT_TIMINGS_PATH)
        exemptions = payload.get("timing_exemptions", {})
        self.assertIsInstance(exemptions, dict)
        for module, reason in exemptions.items():
            with self.subTest(module=module):
                self.assertIsInstance(reason, str)
                self.assertTrue(reason.strip())
                self.assertNotIn(module, self.timings)
                # An exemption expires with its module: deleting the test
                # module must also delete the exemption entry.
                self.assertIn(
                    module,
                    self.discover_set,
                    "timing_exemptions names a module that no longer exists",
                )
        rules = _untimed_allowance_rules(payload)
        self.assertEqual(
            _untimed_allowance_violations(
                self.modules, self.timings, exemptions, rules, ROOT
            ),
            set(),
        )

    def test_untimed_allowance_admits_only_small_modules_under_a_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tests/align").mkdir(parents=True)
            (root / "tests/align/test_small.py").write_bytes(b"#" * 100)
            (root / "tests/align/test_large.py").write_bytes(b"#" * 101)
            (root / "tests/test_other.py").write_bytes(b"#" * 10)
            (root / "tests/test_timed.py").write_bytes(b"#" * 10_000)
            modules = (
                "tests.align.test_small",
                "tests.align.test_large",
                "tests.test_other",
                "tests.test_timed",
            )
            rules = _untimed_allowance_rules(
                {
                    UNTIMED_ALLOWANCE_KEY: {
                        "_doc": "ignored",
                        "tests.align.": {"max_source_bytes": 100, "reason": "r"},
                    }
                }
            )
            violations = _untimed_allowance_violations(
                modules, {"tests.test_timed": 1.0}, {}, rules, root
            )
        self.assertEqual(violations, {"tests.align.test_large", "tests.test_other"})
        for bad in (
            {"tests.align.": {"max_source_bytes": 0, "reason": "r"}},
            {"tests.align.": {"max_source_bytes": True, "reason": "r"}},
            {"tests.align.": {"max_source_bytes": 100, "reason": " "}},
            {"align.": {"max_source_bytes": 100, "reason": "r"}},
            [],
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(AssertionError):
                    _untimed_allowance_rules({UNTIMED_ALLOWANCE_KEY: bad})

    def test_partition_is_deterministic(self):
        for shard_count in (1, 2, 4, 8):
            with self.subTest(shards=shard_count):
                first = shard_tests.partition_modules(
                    self.modules, self.timings, shard_count
                )
                second = shard_tests.partition_modules(
                    tuple(reversed(self.modules)),
                    dict(reversed(self.timings.items())),
                    shard_count,
                )
                self.assertEqual(first, second)

    def test_unknown_modules_use_median_weight_deterministically(self):
        timings = {"tests.test_heavy": 9.0, "tests.test_light": 1.0}
        modules = (
            "tests.test_new_b",
            "tests.test_light",
            "tests.test_new_a",
            "tests.test_heavy",
        )
        self.assertEqual(shard_tests.default_module_weight(timings), 5.0)
        expected = (
            ("tests.test_heavy", "tests.test_light"),
            ("tests.test_new_a", "tests.test_new_b"),
        )
        self.assertEqual(shard_tests.partition_modules(modules, timings, 2), expected)
        self.assertEqual(
            shard_tests.partition_modules(tuple(reversed(modules)), timings, 2), expected
        )

        with self.subTest(case="more shards than modules"):
            with self.assertRaisesRegex(ValueError, "refusing to create empty shards"):
                shard_tests.partition_modules(("tests.test_only",), {}, 2)


class SchedulingOverlayTests(unittest.TestCase):
    """shard_seconds_by_module reweighs full CI packing, never the quick tier."""

    BASE = {"tests.test_a": 1.0, "tests.test_b": 3.0}

    def read(self, payload, reader=shard_tests.load_timing_map, **options):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "timings.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return reader(path, **options)

    def test_overlay_is_opt_in_and_replaces_or_adds_only_named_modules(self):
        payload = {
            "seconds_by_module": self.BASE,
            "shard_seconds_by_module": {"tests.test_b": 90, "tests.test_new": 7.5},
        }
        self.assertEqual(self.read(payload), self.BASE)
        scheduled = self.read(payload, scheduling=True)
        self.assertEqual(
            scheduled, {"tests.test_a": 1.0, "tests.test_b": 90.0, "tests.test_new": 7.5}
        )
        self.assertTrue(all(type(weight) is float for weight in scheduled.values()))
        # The median fallback for unmeasured modules keeps its meaning.
        self.assertEqual(self.read(payload, shard_tests.conservative_unknown_weight), 2.0)

    def test_absent_or_empty_overlay_leaves_the_base_weights(self):
        for extra in ({}, {"shard_seconds_by_module": {}}):
            with self.subTest(extra=extra):
                payload = {"seconds_by_module": self.BASE, **extra}
                self.assertEqual(self.read(payload, scheduling=True), self.BASE)

    def test_checked_in_default_weights_are_seconds_by_module(self):
        payload = json.loads(shard_tests.DEFAULT_TIMINGS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(shard_tests.load_timing_map(), payload["seconds_by_module"])

    def test_malformed_overlay_is_refused_only_when_scheduling(self):
        for overlay, pattern in (
            (None, "shard_seconds_by_module must be a JSON object"),
            ([], "shard_seconds_by_module must be a JSON object"),
            (True, "shard_seconds_by_module must be a JSON object"),
            ({"": 1.0}, "nonempty strings"),
            *(({"tests.test_a": value}, "must be numeric .in shard_seconds_by_module")
              for value in (True, False, None, "9", [9])),
            *(({"tests.test_a": value}, "finite and positive .in shard_seconds_by_module")
              for value in (0, -1.0, float("inf"), float("nan"), 10**400)),
        ):
            with self.subTest(overlay=str(overlay)[:60]):
                payload = {
                    "seconds_by_module": self.BASE,
                    "shard_seconds_by_module": overlay,
                }
                self.assertEqual(self.read(payload), self.BASE)
                with self.assertRaisesRegex(ValueError, pattern):
                    self.read(payload, scheduling=True)

    def test_overlay_cannot_stand_in_for_the_base_map(self):
        for payload, pattern in (
            ([], "must contain a JSON object"),
            ({"shard_seconds_by_module": self.BASE}, "nonempty seconds_by_module"),
            ({"seconds_by_module": {"tests.test_a": True}}, "must be numeric"),
        ):
            for scheduling in (False, True):
                with self.subTest(payload=payload, scheduling=scheduling):
                    with self.assertRaisesRegex(ValueError, pattern):
                        self.read(payload, scheduling=scheduling)


class WorkerLanePlanTests(unittest.TestCase):
    """plan_worker_lanes and the precomputed groups run_units_in_workers accepts."""

    A, B, C, NEW = (f"tests.test_{name}" for name in ("a", "b", "c", "new"))
    X, Y = "tests.test_m.T.test_x", "tests.test_m.T.test_y"
    UNITS = (A, B, C, NEW, X, Y)
    WEIGHTS = {A: 40.0, B: 35.0, C: 10.0, X: 30.0, Y: 20.0}  # NEW is unmeasured

    def plan(self, batches=(), *, units=UNITS, weights=WEIGHTS, shards=2, workers=2):
        return shard_tests.plan_worker_lanes(
            units, weights, shards, workers, unknown_weight=9.0, batches=batches
        )

    def test_lanes_are_packed_globally_and_paired_by_total_cost(self):
        # Pair the 50-second batch with the 19-second worker containing NEW.
        expected = (((self.X, self.Y), (self.C, self.NEW)), ((self.A,), (self.B,)))
        self.assertEqual(self.plan([[self.X, self.Y]]), expected)
        self.assertEqual(
            self.plan(
                [(self.Y, self.X)],
                units=reversed(self.UNITS),
                weights=dict(reversed(self.WEIGHTS.items())),
            ),
            expected,
        )

    def test_two_heaviest_lanes_are_separate_even_if_the_packer_finishes_out_of_order(self):
        weights = dict(zip(self.UNITS, [40, 35, 35, 34, 30, 20]))
        # Initial bin order gives [40, 55, 35, 64]. A fixed stride puts 55 and 64 together.
        totals = [[sum(weights[u] for u in lane) for lane in shard]
                  for shard in self.plan(weights=weights)]
        self.assertEqual(totals, [[64, 35], [55, 40]])

    def test_invalid_fallback_is_rejected_even_when_every_timing_is_known(self):
        for weight in (None, True, 0, -1, float("inf"), float("nan")):
            with self.subTest(weight=weight), self.assertRaises(ValueError):
                shard_tests.plan_worker_lanes([self.A], self.WEIGHTS, 1, 1, unknown_weight=weight)
            with self.subTest(worker=weight), self.assertRaises(ValueError):
                shard_tests.run_units_in_workers(
                    [self.A], self.WEIGHTS, 1, 1, 1, unknown_weight=weight, groups=[[self.A]]
                )

    def test_bad_batches_and_layouts_are_refused(self):
        malformed = "list of nonempty unit ids"
        for case, batches, pattern in (
            ("overlap", [[self.X, self.Y], [self.Y, self.A]], "more than once: .*test_y"),
            ("repeat in a batch", [[self.X, self.X]], "more than once: .*test_x"),
            ("typo", [[self.X, self.Y + "z"]], "not in the unit list: .*test_yz"),
            ("flat list", [self.X, self.Y], malformed),
            ("mapping", {(self.X, self.Y): 1}, "list of groups"),
            ("empty", [[]], "must not be empty"),
            ("non-string", [[self.X, 1]], malformed),
            ("blank", [[self.X, ""]], malformed),
        ):
            with self.subTest(case=case), self.assertRaisesRegex(ValueError, pattern):
                self.plan(batches)
        for case, options, pattern in (
            ("duplicate unit", {"units": (*self.UNITS, self.A)}, "duplicates"),
            ("empty workers", {"shards": 4}, "refusing to create empty workers"),
            ("no workers", {"workers": 0}, "at least 1"),
            ("bad weight", {"weights": {self.A: 0.0}}, "finite and positive"),
            ("boolean", {"weights": {self.A: True}}, "finite and positive"),
            ("overflow", {"weights": {self.X: 1e308, self.Y: 1e308},
                          "batches": [[self.X, self.Y]]}, "finite and positive"),
        ):
            with self.subTest(case=case), self.assertRaisesRegex(ValueError, pattern):
                self.plan(**options)

    def test_precomputed_groups_run_without_repacking(self):
        # Install the host-command guard before Popen is replaced, not during.
        shard_tests._ensure_import_paths()
        launched = []

        class FakePopen:
            returncode = 0

            def __init__(self, argv, **_kwargs):
                path = Path(argv[argv.index("--units-file") + 1])
                launched.append(json.loads(path.read_text(encoding="utf-8")))
                self.stdout = io.StringIO(
                    "SHARD SUMMARY index=1/2 modules=1 tests=1 failures=0 "
                    "errors=0 skipped=0 result=PASS\n"
                )

            def wait(self):
                return self.returncode

        def run(groups, workers=2):
            return shard_tests.run_units_in_workers(
                assigned, self.WEIGHTS, 2, 1, workers, unknown_weight=9.0, groups=groups
            )

        groups = ((self.A, self.B), (self.Y,))
        assigned = [unit for group in groups for unit in group]
        output = io.StringIO()
        with (
            mock.patch.object(shard_tests.subprocess, "Popen", FakePopen),
            mock.patch.object(shard_tests, "run_units", return_value=0) as run_units,
            redirect_stdout(output),
        ):
            self.assertEqual(run(groups), 0)
            # Repacking these units by weight would separate A (40) from B (35).
            self.assertEqual(launched, [[self.A, self.B], [self.Y]])
            self.assertIn("WORKER ESTIMATES 75.000,20.000", output.getvalue())
            launched.clear()
            for case, bad, pattern in (
                ("missing", [[self.A], [self.Y]], "missing: .*test_b"),
                ("repeated", [[self.A, self.B], [self.Y, self.B]], "more than once"),
                ("foreign", [[self.A, self.B], [self.Y, self.C]], "not in the unit list"),
                ("empty", [assigned, []], "must not be empty"),
                ("mapping", dict.fromkeys(groups), "list of groups"),
                ("wrong count", [assigned], "1 worker groups for 2 workers"),
            ):
                with self.subTest(case=case), self.assertRaisesRegex(ValueError, pattern):
                    run(bad)
            self.assertEqual(launched, [])
            run_units.assert_not_called()
            self.assertEqual(run([assigned], workers=1), 0)
            run_units.assert_called_once_with(assigned, 2, 1)


class NestedPackageDiscoveryTests(unittest.TestCase):
    def test_nested_modules_match_discovery_and_execute_once_in_shards(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tests_dir = root / "tests"
            nested = tests_dir / "shard_nested_fixture"
            deeper = nested / "deeper"
            deeper.mkdir(parents=True)
            for package in (nested, deeper):
                (package / "__init__.py").touch()
            execution_log = root / "executed.txt"
            relative_files = (
                "test_shard_top_fixture.py",
                "shard_nested_fixture/test_child.py",
                "shard_nested_fixture/deeper/test_grandchild.py",
            )
            for relative in relative_files:
                (tests_dir / relative).write_text(
                    "from pathlib import Path\n"
                    "import unittest\n"
                    "class FixtureTests(unittest.TestCase):\n"
                    "    def test_once(self):\n"
                    f"        with Path({str(execution_log)!r}).open('a') as log:\n"
                    "            log.write(__name__ + '\\n')\n",
                    encoding="utf-8",
                )
            expected_imports = {
                "test_shard_top_fixture",
                "shard_nested_fixture.test_child",
                "shard_nested_fixture.deeper.test_grandchild",
            }
            expected_modules = {f"tests.{name}" for name in expected_imports}
            with (
                mock.patch.dict(sys.modules),
                mock.patch.object(sys, "path", list(sys.path)),
                mock.patch.object(shard_tests, "ROOT", root),
                mock.patch.object(shard_tests, "DEFAULT_TESTS_DIR", tests_dir),
            ):
                loader = unittest.TestLoader()
                suite = loader.discover(os.fspath(tests_dir))
                self.assertEqual(loader.errors, [])
                self.assertEqual(suite.countTestCases(), len(expected_modules))
                self.assertEqual(_qualified(_suite_modules(suite)), expected_modules)
                modules = shard_tests.discover_test_modules(tests_dir, root=root)
                self.assertEqual(set(modules), expected_modules)
                self.assertEqual(len(modules), len(expected_modules))
                timings = dict.fromkeys(modules, 1.0)
                for shard_count in (1, 2, 3):
                    with self.subTest(shards=shard_count):
                        execution_log.write_text("", encoding="utf-8")
                        partitions = shard_tests.partition_modules(
                            modules, timings, shard_count
                        )
                        for index, partition in enumerate(partitions, 1):
                            with redirect_stdout(io.StringIO()):
                                exit_code = shard_tests.run_shard(
                                    partition, shard_count, index
                                )
                            self.assertEqual(exit_code, 0)
                        executed = execution_log.read_text(
                            encoding="utf-8"
                        ).splitlines()
                        self.assertEqual(set(executed), expected_imports)
                        self.assertEqual(len(executed), len(expected_imports))

    def test_already_qualified_module_names_are_preserved(self):
        case = type(
            "FixtureTests", (unittest.TestCase,),
            {"__module__": "tests.align.test_fixture"},
        )
        self.assertEqual(
            _suite_modules(unittest.TestSuite([case()])), {"tests.align.test_fixture"}
        )


class ShardExitStatusTests(unittest.TestCase):
    def _assert_pattern_sensitive_load_tests_matches_discover_count(self):
        module_name = "shard_fixture_pattern_sensitive"
        fixture_module = types.ModuleType(module_name)

        def passing_test(self):
            pass

        fixture_case = type(
            "PatternSensitiveTests",
            (unittest.TestCase,),
            {
                "__module__": module_name,
                "test_first": passing_test,
                "test_second": passing_test,
            },
        )
        fixture_module.PatternSensitiveTests = fixture_case
        observed_patterns = []

        def load_tests(loader, standard_tests, pattern):
            observed_patterns.append(pattern)
            if pattern == "test*.py":
                return standard_tests
            return loader.suiteClass()

        fixture_module.load_tests = load_tests
        discover_loader = unittest.TestLoader()
        discover_count = discover_loader.loadTestsFromModule(
            fixture_module, pattern="test*.py"
        ).countTestCases()

        output = io.StringIO()
        with (
            mock.patch.dict(sys.modules, {module_name: fixture_module}),
            mock.patch.object(
                shard_tests, "discover_test_modules", return_value=(module_name,)
            ),
            mock.patch.object(
                shard_tests, "load_timing_map", return_value={module_name: 1.0}
            ),
            redirect_stdout(output),
        ):
            exit_code = shard_tests.main(["--shards", "1", "--index", "1"])

        self.assertEqual(discover_count, 2)
        self.assertEqual(
            observed_patterns,
            ["test*.py", "test*.py"],
        )
        self.assertEqual(exit_code, 0)
        self.assertIn(f"MODULE PASS {module_name} tests={discover_count}", output.getvalue())

    def test_failing_module_makes_shard_exit_nonzero(self):
        module_name = "shard_fixture_failing_module"
        fixture_module = types.ModuleType(module_name)

        def fail_test(self):
            self.fail("intentional shard-runner fixture failure")

        fixture_case = type(
            "IntentionalFailure",
            (unittest.TestCase,),
            {"__module__": module_name, "test_failure": fail_test},
        )
        fixture_module.IntentionalFailure = fixture_case

        output = io.StringIO()
        with (
            mock.patch.dict(sys.modules, {module_name: fixture_module}),
            mock.patch.object(
                shard_tests, "discover_test_modules", return_value=(module_name,)
            ),
            mock.patch.object(
                shard_tests, "load_timing_map", return_value={module_name: 1.0}
            ),
            redirect_stdout(output),
        ):
            exit_code = shard_tests.main(["--shards", "1", "--index", "1"])

        self.assertNotEqual(exit_code, 0)
        self.assertIn(f"MODULE FAIL {module_name}", output.getvalue())
        self.assertIn("result=FAIL", output.getvalue())

        checks = (
            (
                "pattern-sensitive load_tests",
                self._assert_pattern_sensitive_load_tests_matches_discover_count,
            ),
            ("zero-module shard", self._assert_zero_module_shard_fails_closed),
            (
                "excess shard count",
                self._assert_cli_rejects_more_shards_than_discovered_modules,
            ),
            ("out-of-range index", self._assert_cli_rejects_index_outside_shard_range),
            (
                "unimportable module",
                self._assert_unimportable_assigned_module_fails_closed,
            ),
            ("four-shard union", self._assert_four_shard_cli_routes_full_disjoint_union),
        )
        for case, check in checks:
            with self.subTest(case=case):
                check()

    def _assert_zero_module_shard_fails_closed(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = shard_tests.run_shard((), 1, 1)

        self.assertNotEqual(exit_code, 0)
        self.assertIn("SHARD ERROR assigned zero modules", output.getvalue())
        self.assertIn("modules=0 tests=0", output.getvalue())
        self.assertIn("result=FAIL", output.getvalue())

    def _assert_cli_rejects_more_shards_than_discovered_modules(self):
        modules = ("shard_fixture_one", "shard_fixture_two")
        stderr = io.StringIO()
        with (
            mock.patch.object(
                shard_tests, "discover_test_modules", return_value=modules
            ),
            mock.patch.object(
                shard_tests,
                "load_timing_map",
                return_value={module: 1.0 for module in modules},
            ) as load_timings,
            redirect_stdout(io.StringIO()),
            mock.patch("sys.stderr", stderr),
        ):
            exit_code = shard_tests.main(["--shards", "3", "--index", "3"])

        self.assertNotEqual(exit_code, 0)
        self.assertIn("shard count 3 exceeds discovered module count 2", stderr.getvalue())
        load_timings.assert_not_called()

    def _assert_cli_rejects_index_outside_shard_range(self):
        for argv in (
            ["--shards", "4", "--index", "5"],
            ["--shards", "4", "--index", "0"],
        ):
            with self.subTest(argv=argv):
                with (
                    self.assertRaises(SystemExit) as raised,
                    mock.patch("sys.stderr", io.StringIO()),
                ):
                    shard_tests.main(argv)
                self.assertNotEqual(raised.exception.code, 0)

    def _assert_unimportable_assigned_module_fails_closed(self):
        module_name = "shard_fixture_module_that_does_not_exist"
        output = io.StringIO()
        with (
            mock.patch.object(
                shard_tests, "discover_test_modules", return_value=(module_name,)
            ),
            mock.patch.object(
                shard_tests, "load_timing_map", return_value={module_name: 1.0}
            ),
            redirect_stdout(output),
        ):
            exit_code = shard_tests.main(["--shards", "1", "--index", "1"])

        self.assertNotEqual(exit_code, 0)
        self.assertIn(f"MODULE LOAD ERROR {module_name}", output.getvalue())
        self.assertIn("modules=1 tests=0", output.getvalue())
        self.assertIn("errors=1", output.getvalue())
        self.assertIn("result=FAIL", output.getvalue())

    def _assert_four_shard_cli_routes_full_disjoint_union(self):
        modules = tuple(f"shard_fixture_{index}" for index in range(8))
        timings = {module: float(index + 1) for index, module in enumerate(modules)}
        assigned = []

        def record_shard(shard_modules, shard_count, shard_index):
            assigned.append((shard_index, tuple(shard_modules)))
            return 0

        for index in range(1, 5):
            with (
                mock.patch.object(
                    shard_tests, "discover_test_modules", return_value=modules
                ),
                mock.patch.object(
                    shard_tests, "load_timing_map", return_value=timings
                ),
                mock.patch.object(shard_tests, "run_shard", side_effect=record_shard),
            ):
                exit_code = shard_tests.main(
                    ["--shards", "4", "--index", str(index)]
                )
            self.assertEqual(exit_code, 0)

        self.assertEqual([index for index, _ in assigned], [1, 2, 3, 4])
        flattened = [module for _, shard in assigned for module in shard]
        self.assertEqual(set(flattened), set(modules))
        self.assertEqual(len(flattened), len(set(flattened)))


if __name__ == "__main__":
    unittest.main()
