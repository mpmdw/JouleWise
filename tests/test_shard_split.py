"""Correctness invariants for unit-atomic (per-test) shard splitting.

tests/test_shard_tests.py pins the module-atomic contract; this module covers
the opt-in split path added beside it.  The load-bearing property is the
coverage one: resolving every unit of every shard back to test ids must
reconstruct exactly the set of tests a whole-module run would have executed,
because anything missing from that set is a test no shard runs and no gate
reports.  It matters more here than it would with a hand-written unit list,
since the remainder unit is COMPUTED -- nothing in the timing map spells out
which tests it covers.
"""

from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, os.fspath(ROOT / "scripts"))

import shard_tests  # noqa: E402


ALPHA = "tests.shard_split_fixture_alpha"
BETA = "tests.shard_split_fixture_beta"
ALPHA_METHODS = ("test_one", "test_three", "test_two")
ALPHA_HEAVY = ("test_one",)
BETA_METHODS = ("test_only",)


def _import_name(canonical: str) -> str:
    """Mirror discover's tests/-relative import name without importing."""

    prefix = "tests."
    return canonical[len(prefix) :] if canonical.startswith(prefix) else canonical


def _make_fixture_module(canonical, method_names, *, recorder=None, alias=None):
    """Build a TestCase-bearing module object; nothing is written to disk."""

    import_name = _import_name(canonical)
    module = types.ModuleType(import_name)

    def _make_test(method_name):
        def test(self):
            if recorder is not None:
                recorder.append(f"{canonical}.{method_name}")

        return test

    namespace = {"__module__": import_name}
    for method_name in method_names:
        namespace[method_name] = _make_test(method_name)
    case = type("FixtureTests", (unittest.TestCase,), namespace)
    setattr(module, alias or "FixtureTests", case)
    return module


def _ids(canonical, method_names, class_name="FixtureTests"):
    return tuple(f"{canonical}.{class_name}.{name}" for name in sorted(method_names))


def _declared(canonical, method_names, *, seconds=100.0):
    return {
        unit_id: seconds + index
        for index, unit_id in enumerate(_ids(canonical, method_names))
    }


def _declaration(canonical, method_names, *, seconds=100.0, remainder=5.0):
    """Declare `method_names` explicitly; every other test rides the remainder."""

    declaration = {
        "granularity": "test",
        "reason": "fixture",
        "declared": _declared(canonical, method_names, seconds=seconds),
    }
    if remainder is not None:
        declaration["remainder_weight_seconds"] = remainder
    return {canonical: declaration}


def _remainder(canonical):
    return f"{canonical}{shard_tests.REMAINDER_SUFFIX}"


@contextmanager
def _installed(*modules):
    """Make fixture modules importable under their tests/-relative names."""

    installed = {module.__name__: module for module in modules}
    with mock.patch.dict(sys.modules, installed):
        yield


@contextmanager
def _discovered(*canonical_names):
    with mock.patch.object(
        shard_tests, "discover_test_modules", return_value=tuple(canonical_names)
    ):
        yield


@contextmanager
def _split_map(splits):
    with mock.patch.object(
        shard_tests, "load_split_declarations", return_value=splits
    ):
        yield


def _write_timings(directory, **extra):
    payload = {"seconds_by_module": {"tests.test_a": 1.0, "tests.test_b": 3.0}}
    payload.update(extra)
    path = Path(directory) / "timings.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _resolved_test_ids(units, splits):
    """Resolve scheduled units back to the test ids a shard would run."""

    resolved = []
    for module, declaration in splits.items():
        owned = [
            unit
            for unit in units
            if unit == _remainder(module) or unit.startswith(f"{module}.")
        ]
        if owned:
            resolved.extend(
                shard_tests.resolve_units_to_test_ids(
                    module,
                    owned,
                    shard_tests.discover_test_ids(module),
                    declaration["declared"],
                )
            )
    return resolved


class ConservativeUnknownWeightTests(unittest.TestCase):
    def test_checked_in_map_declares_a_weight_above_the_median(self):
        payload = json.loads(
            (ROOT / "scripts" / "test_timings.json").read_text(encoding="utf-8")
        )
        declared = float(payload["unknown_module_weight_seconds"])
        self.assertEqual(shard_tests.conservative_unknown_weight(), declared)
        # The whole point of the separate accessor: the pinned median fallback
        # would price an unmeasured module far below an average one.
        self.assertGreater(
            declared, shard_tests.default_module_weight(shard_tests.load_timing_map())
        )

    def test_absent_key_falls_back_to_the_median(self):
        with tempfile.TemporaryDirectory() as directory:
            path = _write_timings(directory)
            self.assertEqual(
                shard_tests.conservative_unknown_weight(path),
                shard_tests.default_module_weight(shard_tests.load_timing_map(path)),
            )

    def test_present_but_invalid_key_is_refused(self):
        for value in (0, -1.0, "fast", True):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as directory:
                path = _write_timings(directory, unknown_module_weight_seconds=value)
                with self.assertRaisesRegex(
                    ValueError, "unknown_module_weight_seconds"
                ):
                    shard_tests.conservative_unknown_weight(path)


class SplitDeclarationLoadingTests(unittest.TestCase):
    def test_checked_in_declarations_load_and_still_match_their_modules(self):
        """Guard the real timing map, not just synthetic fixtures.

        Without this, a declared id that gets renamed only bites whoever next
        runs with --split.  Here it fails the suite the moment the rename
        lands, which is the point of the guard.  An empty split_modules block
        passes trivially, so this holds before anything is declared too.

        A module that is not in this tree is accepted only as a FORWARD
        declaration carrying ``awaiting_lane`` (the lane that adds it, so the
        timing map can be ready before that lane merges); anything else naming
        an absent module is a typo or a stale entry and fails.  Once the module
        is discovered its declaration is verified in full, and the marker must
        be gone: awaiting_lane expires when the module arrives.
        """

        splits = shard_tests.load_split_declarations()
        discovered_modules = set(shard_tests.discover_test_modules())
        self.assertEqual(
            shard_tests.forward_declaration_problems(splits, discovered_modules),
            [],
        )
        for module, declaration in splits.items():
            with self.subTest(module=module):
                if module not in discovered_modules:
                    continue
                self.assertEqual(declaration["granularity"], "test")
                self.assertIsNone(
                    shard_tests.verify_split_declaration(
                        module, declaration["declared"]
                    )
                )

    def test_checked_in_declarations_schedule_every_test_exactly_once(self):
        modules = shard_tests.discover_test_modules()
        # Forward declarations (awaiting_lane, module not in this tree) are
        # inert here exactly as in CI; the guard above polices them.
        declarations = shard_tests.load_split_declarations()
        splits = {
            module: declaration
            for module, declaration in declarations.items()
            if module in set(modules)
        }
        if not splits:
            self.skipTest("no split_modules declared in the checked-in timing map")
        unknown_weight = shard_tests.conservative_unknown_weight()
        units, weights = shard_tests.expand_units(
            modules,
            shard_tests.load_timing_map(scheduling=True),
            splits,
            unknown_weight=unknown_weight,
        )
        exclusive = set(json.loads(shard_tests.DEFAULT_TIMINGS_PATH.read_text())["exclusive_modules"])
        ordinary = [u for u in units if shard_tests._owning_module(u, modules) not in exclusive]
        # Batch every split module whole, including exclusive and dormant ones,
        # so batching real units is tested even if the map declares no batches.
        fully_batched = {}
        for module, declaration in declarations.items():
            owned = tuple(
                u for u in units if u == _remainder(module) or u.startswith(f"{module}.")
            )
            batch = owned or (*declaration["declared"], _remainder(module))
            fully_batched[module] = {**declaration, "batches": (batch,)}
        self.assertTrue(shard_tests.split_worker_batches(fully_batched, ordinary))
        shuffler = random.Random(0)

        def shuffled(values):
            values = list(values)
            return shuffler.sample(values, len(values))

        # The checked-in map comes last: the coverage check below uses its plan.
        for case, batch_source, shards in (
            ("every split batched", fully_batched, 31),
            ("odd shard count", declarations, 31),
            ("checked-in batches", declarations, 32),
        ):
            with self.subTest(case=case):
                batches = shard_tests.split_worker_batches(batch_source, ordinary)
                plan = shard_tests.plan_worker_lanes(
                    ordinary, weights, shards, 4, unknown_weight=unknown_weight, batches=batches
                )
                self.assertEqual([len(shard) for shard in plan], [4] * shards)
                lanes = [set(lane) for shard in plan for lane in shard]
                self.assertTrue(all(lanes))
                for batch in batches:
                    self.assertEqual(sum(set(batch) <= lane for lane in lanes), 1, batch)
                ordered = [unit for shard in plan for lane in shard for unit in lane]
                self.assertCountEqual(ordered, ordinary)
                self.assertEqual(
                    shard_tests.plan_worker_lanes(
                        shuffled(ordinary), dict(shuffled(weights.items())), shards, 4,
                        unknown_weight=unknown_weight,
                        batches=[shuffled(batch) for batch in shuffled(batches)],
                    ),
                    plan,
                )
        for module, declaration in splits.items():
            with self.subTest(module=module):
                owned = [
                    unit
                    for unit in (units if module in exclusive else ordered)
                    if unit == _remainder(module) or unit.startswith(f"{module}.")
                ]
                executed = shard_tests.resolve_units_to_test_ids(
                    module,
                    owned,
                    shard_tests.discover_test_ids(module),
                    declaration["declared"],
                )
                self.assertEqual(
                    sorted(executed), sorted(shard_tests.discover_test_ids(module))
                )
                self.assertNotIn(
                    module, weights, "a split module must not also pack whole"
                )

    def test_valid_declaration_round_trips_with_float_weights(self):
        with tempfile.TemporaryDirectory() as directory:
            path = _write_timings(
                directory, split_modules=_declaration(ALPHA, ALPHA_HEAVY)
            )
            loaded = shard_tests.load_split_declarations(path)
        self.assertEqual(set(loaded), {ALPHA})
        self.assertEqual(loaded[ALPHA]["granularity"], "test")
        self.assertEqual(loaded[ALPHA]["reason"], "fixture")
        self.assertEqual(loaded[ALPHA]["declared"], _declared(ALPHA, ALPHA_HEAVY))
        self.assertEqual(loaded[ALPHA]["remainder_weight_seconds"], 5.0)
        for weight in loaded[ALPHA]["declared"].values():
            self.assertIsInstance(weight, float)

    def test_awaiting_lane_is_optional_and_round_trips(self):
        block = _declaration(ALPHA, ALPHA_HEAVY)
        with tempfile.TemporaryDirectory() as directory:
            path = _write_timings(directory, split_modules=block)
            self.assertIsNone(
                shard_tests.load_split_declarations(path)[ALPHA]["awaiting_lane"]
            )
        block[ALPHA]["awaiting_lane"] = "lane/example-adds-alpha"
        with tempfile.TemporaryDirectory() as directory:
            path = _write_timings(directory, split_modules=block)
            loaded = shard_tests.load_split_declarations(path)
        self.assertEqual(loaded[ALPHA]["awaiting_lane"], "lane/example-adds-alpha")

    def test_awaiting_lane_expires_once_the_module_is_discovered(self):
        """A forward marker on a module that has arrived is stale and fails."""

        waiting = {ALPHA: {"awaiting_lane": "lane/example-adds-alpha"}}
        settled = {ALPHA: {"awaiting_lane": None}}
        problems = shard_tests.forward_declaration_problems(waiting, {ALPHA, BETA})
        self.assertEqual(len(problems), 1)
        self.assertIn(ALPHA, problems[0])
        self.assertIn("awaiting_lane", problems[0])
        self.assertIn("lane/example-adds-alpha", problems[0])
        self.assertEqual(
            shard_tests.forward_declaration_problems(settled, {ALPHA, BETA}), []
        )

    def test_absent_module_needs_awaiting_lane(self):
        waiting = {ALPHA: {"awaiting_lane": "lane/example-adds-alpha"}}
        unmarked = {ALPHA: {"awaiting_lane": None}}
        self.assertEqual(shard_tests.forward_declaration_problems(waiting, {BETA}), [])
        problems = shard_tests.forward_declaration_problems(unmarked, {BETA})
        self.assertEqual(len(problems), 1)
        self.assertIn("names no awaiting_lane", problems[0])

    def test_remainder_weight_is_optional(self):
        with tempfile.TemporaryDirectory() as directory:
            path = _write_timings(
                directory,
                split_modules=_declaration(ALPHA, ALPHA_HEAVY, remainder=None),
            )
            loaded = shard_tests.load_split_declarations(path)
        self.assertIsNone(loaded[ALPHA]["remainder_weight_seconds"])

    def test_batches_are_optional_and_round_trip(self):
        one, three = _ids(ALPHA, ALPHA_METHODS[:2])
        for batches in (None, [[_remainder(ALPHA), one]], [[one, three]]):
            block = _declaration(ALPHA, ALPHA_METHODS[:2])
            if batches is not None:
                block[ALPHA]["batches"] = batches
            with self.subTest(batches=batches), tempfile.TemporaryDirectory() as directory:
                path = _write_timings(directory, split_modules=block)
                self.assertEqual(
                    shard_tests.load_split_declarations(path)[ALPHA]["batches"],
                    tuple(map(tuple, batches or ())),
                )

    def test_malformed_batches_fail_closed(self):
        one, three = _ids(ALPHA, ALPHA_METHODS[:2])
        undeclared = f"{ALPHA}.FixtureTests.test_two"
        foreign = "may name only this module's declared test ids"
        for case, batches, pattern in (
            ("null", None, "list of groups"),
            ("mapping", {one: three}, "list of groups"),
            ("no batches", [], "at least 2 units"),
            ("flat list", [one, three], "list of nonempty unit ids"),
            ("non-string", [[one, True]], "list of nonempty unit ids"),
            ("blank", [[one, ""]], "list of nonempty unit ids"),
            ("empty batch", [[]], "must not be empty"),
            ("single unit", [[one]], "at least 2 units"),
            ("repeat in a batch", [[one, one]], "more than once: .*test_one"),
            ("overlap", [[one, three], [three, _remainder(ALPHA)]],
             "more than once: .*test_three"),
            ("undeclared test", [[one, undeclared]], foreign),
            ("another module's test", [[one, *_ids(BETA, BETA_METHODS)]], foreign),
            ("another module's remainder", [[one, _remainder(BETA)]], foreign),
            ("whole module", [[one, ALPHA]], foreign),
        ):
            block = _declaration(ALPHA, ALPHA_METHODS[:2])
            block[ALPHA]["batches"] = batches
            # A forward declaration is dormant, but its batches must be valid too.
            block[ALPHA]["awaiting_lane"] = "lane/example-adds-alpha"
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                path = _write_timings(directory, split_modules=block)
                with self.assertRaisesRegex(ValueError, pattern):
                    shard_tests.load_split_declarations(path)

    def test_documentation_keys_are_ignored(self):
        block = _declaration(ALPHA, ALPHA_HEAVY)
        block["_note"] = "why these modules are split"
        block[ALPHA]["_measured"] = "2026-08-23 hosted CI"
        with tempfile.TemporaryDirectory() as directory:
            path = _write_timings(directory, split_modules=block)
            loaded = shard_tests.load_split_declarations(path)
        self.assertEqual(set(loaded), {ALPHA})

    def test_malformed_declarations_fail_closed(self):
        declared = _declared(ALPHA, ALPHA_HEAVY)
        cases = (
            ("not an object", [], "must be a JSON object"),
            ("declaration not an object", {ALPHA: []}, "must be a JSON object"),
            (
                "wrong granularity",
                {ALPHA: {"granularity": "class", "reason": "r", "declared": declared}},
                "granularity",
            ),
            (
                "missing granularity",
                {ALPHA: {"reason": "r", "declared": declared}},
                "granularity",
            ),
            (
                "blank reason",
                {ALPHA: {"granularity": "test", "reason": "  ", "declared": declared}},
                "'reason'",
            ),
            (
                "missing declared",
                {ALPHA: {"granularity": "test", "reason": "r"}},
                "'declared'",
            ),
            (
                "empty declared",
                {ALPHA: {"granularity": "test", "reason": "r", "declared": {}}},
                "'declared'",
            ),
            (
                "superseded units key",
                {ALPHA: {"granularity": "test", "reason": "r", "units": declared}},
                "unrecognized keys",
            ),
            (
                "blank awaiting_lane",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": declared,
                        "awaiting_lane": " ",
                    }
                },
                "awaiting_lane",
            ),
            (
                "non-string awaiting_lane",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": declared,
                        "awaiting_lane": True,
                    }
                },
                "awaiting_lane",
            ),
            (
                "foreign unit id",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": {f"{BETA}.FixtureTests.test_only": 1.0},
                    }
                },
                "must begin with",
            ),
            (
                "module id as unit id",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": {f"{ALPHA}.": 1.0},
                    }
                },
                "names no test",
            ),
            (
                "nonpositive weight",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": {f"{ALPHA}.FixtureTests.test_one": 0},
                    }
                },
                "finite and positive",
            ),
            (
                "non-numeric weight",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": {f"{ALPHA}.FixtureTests.test_one": "slow"},
                    }
                },
                "must be numeric",
            ),
            (
                "nonpositive remainder weight",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": declared,
                        "remainder_weight_seconds": 0,
                    }
                },
                "remainder_weight_seconds",
            ),
            (
                "non-numeric remainder weight",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": declared,
                        "remainder_weight_seconds": "rest",
                    }
                },
                "remainder_weight_seconds",
            ),
            (
                "unrecognized key",
                {
                    ALPHA: {
                        "granularity": "test",
                        "reason": "r",
                        "declared": declared,
                        "remaindr_weight_seconds": 5.0,
                    }
                },
                "unrecognized keys",
            ),
        )
        for case, block, pattern in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                path = _write_timings(directory, split_modules=block)
                with self.assertRaisesRegex(ValueError, pattern):
                    shard_tests.load_split_declarations(path)


class SplitVerificationTests(unittest.TestCase):
    def test_discovered_ids_are_canonical_and_complete(self):
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            discovered = shard_tests.discover_test_ids(ALPHA)
        self.assertEqual(discovered, frozenset(_ids(ALPHA, ALPHA_METHODS)))

    def test_declaration_naming_a_subset_verifies(self):
        # Undeclared tests are expected: the remainder unit carries them, which
        # is what keeps a newly added test from needing a timing-map edit.
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            self.assertIsNone(
                shard_tests.verify_split_declaration(ALPHA, _ids(ALPHA, ALPHA_HEAVY))
            )
            self.assertIsNone(
                shard_tests.verify_split_declaration(ALPHA, _ids(ALPHA, ALPHA_METHODS))
            )

    def test_vanished_declared_id_is_named_and_explained(self):
        ghost_id = f"{ALPHA}.FixtureTests.test_renamed_away"
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            with self.assertRaises(ValueError) as raised:
                shard_tests.verify_split_declaration(
                    ALPHA, [*_ids(ALPHA, ALPHA_HEAVY), ghost_id]
                )
        message = str(raised.exception)
        self.assertIn(ALPHA, message)
        self.assertIn(ghost_id, message)
        self.assertIn("DECLARED BUT MISSING", message)
        self.assertIn("remainder", message)
        self.assertIn("scripts/test_timings.json", message)

    def test_unaddressable_test_class_is_refused(self):
        # An id unittest could not resolve back to its test is worse than no
        # split at all, so discovery refuses to mint one.
        module = _make_fixture_module(ALPHA, ALPHA_METHODS, alias="RenamedAlias")
        with _installed(module):
            with self.assertRaisesRegex(ValueError, "not splittable by test id"):
                shard_tests.discover_test_ids(ALPHA)


class UnitExpansionTests(unittest.TestCase):
    def test_undeclared_modules_stay_module_atomic(self):
        units, weights = shard_tests.expand_units(
            (BETA, "tests.test_unmeasured"),
            {BETA: 4.0},
            {},
            unknown_weight=9.0,
        )
        self.assertEqual(units, (BETA, "tests.test_unmeasured"))
        self.assertEqual(weights, {BETA: 4.0, "tests.test_unmeasured": 9.0})

    def test_declared_module_expands_to_declared_ids_plus_one_remainder(self):
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            units, weights = shard_tests.expand_units(
                (ALPHA,),
                {ALPHA: 1000.0},
                _declaration(ALPHA, ALPHA_HEAVY),
                unknown_weight=9.0,
            )
        self.assertEqual(units, (*_ids(ALPHA, ALPHA_HEAVY), _remainder(ALPHA)))
        self.assertEqual(weights[_remainder(ALPHA)], 5.0)
        self.assertEqual(weights[_ids(ALPHA, ALPHA_HEAVY)[0]], 100.0)
        self.assertNotIn(ALPHA, weights)

    def test_remainder_is_omitted_when_every_test_is_declared(self):
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            units, weights = shard_tests.expand_units(
                (ALPHA,), {}, _declaration(ALPHA, ALPHA_METHODS), unknown_weight=9.0
            )
        self.assertEqual(units, _ids(ALPHA, ALPHA_METHODS))
        self.assertNotIn(_remainder(ALPHA), weights)

    def test_remainder_without_a_weight_is_priced_as_the_whole_module(self):
        # Over-reserving idles a shard; under-reserving overruns the job.
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            _, measured = shard_tests.expand_units(
                (ALPHA,),
                {ALPHA: 1000.0},
                _declaration(ALPHA, ALPHA_HEAVY, remainder=None),
                unknown_weight=9.0,
            )
            _, unmeasured = shard_tests.expand_units(
                (ALPHA,),
                {},
                _declaration(ALPHA, ALPHA_HEAVY, remainder=None),
                unknown_weight=9.0,
            )
        self.assertEqual(measured[_remainder(ALPHA)], 1000.0)
        self.assertEqual(unmeasured[_remainder(ALPHA)], 9.0)

    def test_vanished_declared_id_stops_expansion(self):
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS[:2])):
            with self.assertRaisesRegex(ValueError, "DECLARED BUT MISSING"):
                shard_tests.expand_units(
                    (ALPHA,),
                    {},
                    _declaration(ALPHA, ALPHA_METHODS),
                    unknown_weight=9.0,
                )

    def test_declaration_for_an_unscheduled_module_is_inert(self):
        # CI schedules a filtered subset (exclusive modules run in their own
        # jobs), so a declaration outside the passed list must not break it.
        units, weights = shard_tests.expand_units(
            (BETA,), {BETA: 4.0}, _declaration(ALPHA, ALPHA_HEAVY), unknown_weight=9.0
        )
        self.assertEqual(units, (BETA,))
        self.assertEqual(weights, {BETA: 4.0})

    def test_only_scheduled_batches_are_active_and_each_stays_on_one_worker(self):
        dormant = "tests.shard_split_fixture_absent"
        batch = (*_ids(ALPHA, ALPHA_HEAVY), _remainder(ALPHA))
        splits = {
            **_declaration(ALPHA, ALPHA_HEAVY),
            **_declaration(dormant, ALPHA_HEAVY),
        }
        self.assertEqual(shard_tests.split_worker_batches(splits, batch), ())
        splits[ALPHA]["batches"] = (batch,)
        splits[dormant]["awaiting_lane"] = "lane/example-adds-absent"
        splits[dormant]["batches"] = (
            (*_ids(dormant, ALPHA_HEAVY), _remainder(dormant)),
        )
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            units, weights = shard_tests.expand_units(
                (ALPHA, BETA), {BETA: 4.0}, splits, unknown_weight=9.0
            )
        batches = shard_tests.split_worker_batches(splits, units)
        self.assertEqual(batches, (batch,))
        self.assertEqual(
            shard_tests.plan_worker_lanes(
                units, weights, 1, 2, unknown_weight=9.0, batches=batches
            ),
            ((batch, (BETA,)),),
        )
        # An exclusive module's units are not in the ordinary unit list.
        self.assertEqual(shard_tests.split_worker_batches(splits, (BETA,)), ())

    def test_a_batch_naming_a_vanished_remainder_is_refused(self):
        splits = _declaration(ALPHA, ALPHA_METHODS)
        splits[ALPHA]["batches"] = (
            (*_ids(ALPHA, ALPHA_HEAVY), _remainder(ALPHA)),
        )
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            units, weights = shard_tests.expand_units(
                (ALPHA,), {}, splits, unknown_weight=9.0
            )
        with self.assertRaisesRegex(ValueError, "not in the unit list: .*::remainder"):
            shard_tests.plan_worker_lanes(
                units, weights, 1, 2, unknown_weight=9.0,
                batches=shard_tests.split_worker_batches(splits, units),
            )

    def test_every_test_id_lands_in_exactly_one_shard(self):
        splits = _declaration(ALPHA, ALPHA_HEAVY)
        with _installed(
            _make_fixture_module(ALPHA, ALPHA_METHODS),
            _make_fixture_module(BETA, BETA_METHODS),
        ):
            discovered_ids = shard_tests.discover_test_ids(ALPHA)
            units, weights = shard_tests.expand_units(
                (BETA, ALPHA), {BETA: 4.0}, splits, unknown_weight=9.0
            )
            # One declared heavy test + one remainder + one whole module.
            self.assertEqual(len(units), 3)
            for shard_count in (1, 2, 3):
                with self.subTest(shards=shard_count):
                    partitions = shard_tests.partition_modules(
                        units, weights, shard_count, unknown_weight=9.0
                    )
                    scheduled = [unit for shard in partitions for unit in shard]
                    self.assertEqual(len(scheduled), len(set(scheduled)))
                    self.assertEqual(set(scheduled), set(units))

                    # Resolve every shard's units back to the tests it runs.
                    executed = [
                        test_id
                        for shard in partitions
                        for test_id in _resolved_test_ids(shard, splits)
                    ]
                    self.assertEqual(sorted(executed), sorted(discovered_ids))
                    self.assertEqual(len(executed), len(set(executed)))
                    self.assertEqual(
                        [unit for unit in scheduled if unit == BETA], [BETA]
                    )

    def test_a_new_test_joins_the_remainder_with_no_timing_map_edit(self):
        # The reason the declaration is a subset rather than an enumeration.
        splits = _declaration(ALPHA, ALPHA_HEAVY)
        grown = (*ALPHA_METHODS, "test_added_yesterday")
        with _installed(_make_fixture_module(ALPHA, grown)):
            units, weights = shard_tests.expand_units(
                (ALPHA,), {}, splits, unknown_weight=9.0
            )
            executed = _resolved_test_ids(units, splits)
        self.assertEqual(sorted(executed), sorted(_ids(ALPHA, grown)))
        self.assertIn(f"{ALPHA}.FixtureTests.test_added_yesterday", executed)
        self.assertEqual(set(units), {*_ids(ALPHA, ALPHA_HEAVY), _remainder(ALPHA)})

    def test_expansion_and_partitioning_are_order_independent(self):
        declaration = _declaration(ALPHA, ALPHA_METHODS[:2])
        reversed_declaration = {
            ALPHA: {
                **declaration[ALPHA],
                "declared": dict(reversed(declaration[ALPHA]["declared"].items())),
            }
        }
        with _installed(
            _make_fixture_module(ALPHA, ALPHA_METHODS),
            _make_fixture_module(BETA, BETA_METHODS),
        ):
            first_units, first_weights = shard_tests.expand_units(
                (ALPHA, BETA), {BETA: 4.0}, declaration, unknown_weight=9.0
            )
            second_units, second_weights = shard_tests.expand_units(
                (BETA, ALPHA), {BETA: 4.0}, reversed_declaration, unknown_weight=9.0
            )
        self.assertEqual(first_units, second_units)
        self.assertEqual(first_weights, second_weights)
        for shard_count in (1, 2, 3, 4):
            with self.subTest(shards=shard_count):
                self.assertEqual(
                    shard_tests.partition_modules(
                        first_units, first_weights, shard_count, unknown_weight=9.0
                    ),
                    shard_tests.partition_modules(
                        tuple(reversed(second_units)),
                        dict(reversed(second_weights.items())),
                        shard_count,
                        unknown_weight=9.0,
                    ),
                )

    def test_duplicate_and_invalid_inputs_are_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicates"):
            shard_tests.expand_units((BETA, BETA), {}, {}, unknown_weight=9.0)
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            shard_tests.expand_units((BETA,), {}, {}, unknown_weight=0.0)


class RunUnitsTests(unittest.TestCase):
    def test_only_the_assigned_declared_test_id_executes(self):
        executed = []
        assigned = _ids(ALPHA, ALPHA_HEAVY)
        output = io.StringIO()
        with (
            _installed(_make_fixture_module(ALPHA, ALPHA_METHODS, recorder=executed)),
            _discovered(ALPHA, BETA),
            _split_map(_declaration(ALPHA, ALPHA_HEAVY)),
            redirect_stdout(output),
        ):
            exit_code = shard_tests.run_units(assigned, 4, 2)

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertEqual(executed, [f"{ALPHA}.test_one"])
        self.assertIn(f"MODULE START {ALPHA}", text)
        self.assertIn(
            f"MODULE PASS {ALPHA} tests=1 failures=0 errors=0 skipped=0 ", text
        )
        self.assertIn(f"units=1/{len(ALPHA_METHODS)}", text)
        self.assertIn(
            "SHARD SUMMARY index=2/4 modules=1 tests=1 failures=0 errors=0 "
            "skipped=0 result=PASS",
            text,
        )
        self.assertIsNotNone(shard_tests.SHARD_SUMMARY_RE.search(text))

    def test_remainder_unit_runs_exactly_the_undeclared_tests(self):
        executed = []
        output = io.StringIO()
        with (
            _installed(_make_fixture_module(ALPHA, ALPHA_METHODS, recorder=executed)),
            _discovered(ALPHA, BETA),
            _split_map(_declaration(ALPHA, ALPHA_HEAVY)),
            redirect_stdout(output),
        ):
            exit_code = shard_tests.run_units((_remainder(ALPHA),), 4, 3)

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertEqual(
            executed, [f"{ALPHA}.test_three", f"{ALPHA}.test_two"]
        )
        self.assertIn(f"MODULE PASS {ALPHA} tests=2 ", text)
        self.assertIn(f"units=2/{len(ALPHA_METHODS)}", text)
        self.assertIn("SHARD SUMMARY index=3/4 modules=1 tests=2 ", text)

    def test_whole_module_and_test_id_units_coexist_in_one_shard(self):
        executed = []
        assigned = (BETA, *_ids(ALPHA, ALPHA_HEAVY))
        output = io.StringIO()
        with (
            _installed(
                _make_fixture_module(ALPHA, ALPHA_METHODS, recorder=executed),
                _make_fixture_module(BETA, BETA_METHODS, recorder=executed),
            ),
            _discovered(ALPHA, BETA),
            _split_map(_declaration(ALPHA, ALPHA_HEAVY)),
            redirect_stdout(output),
        ):
            exit_code = shard_tests.run_units(assigned, 2, 1)

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertEqual(sorted(executed), [f"{ALPHA}.test_one", f"{BETA}.test_only"])
        # Alphabetical module order, and only the split module carries units=.
        self.assertLess(
            text.index(f"MODULE START {ALPHA}"), text.index(f"MODULE START {BETA}")
        )
        self.assertRegex(
            text,
            rf"MODULE PASS {ALPHA} tests=1 failures=0 errors=0 skipped=0 "
            rf"seconds=\d+\.\d{{3}} units=1/{len(ALPHA_METHODS)}\n",
        )
        self.assertRegex(
            text,
            rf"MODULE PASS {BETA} tests=1 failures=0 errors=0 skipped=0 "
            r"seconds=\d+\.\d{3}\n",
        )
        self.assertIn("SHARD SUMMARY index=1/2 modules=2 tests=2 ", text)

    def test_zero_units_fails_closed(self):
        output = io.StringIO()
        with _discovered(ALPHA, BETA), redirect_stdout(output):
            exit_code = shard_tests.run_units((), 1, 1)

        self.assertNotEqual(exit_code, 0)
        self.assertIn("SHARD ERROR assigned zero modules", output.getvalue())
        self.assertIn("modules=0 tests=0", output.getvalue())
        self.assertIn("result=FAIL", output.getvalue())

    def test_unimportable_module_fails_closed(self):
        missing = "tests.shard_split_fixture_absent"
        output = io.StringIO()
        with _discovered(missing), redirect_stdout(output):
            exit_code = shard_tests.run_units((missing,), 1, 1)

        text = output.getvalue()
        self.assertNotEqual(exit_code, 0)
        self.assertIn(f"MODULE LOAD ERROR {missing}", text)
        self.assertIn(f"MODULE FAIL {missing} tests=0 failures=0 errors=1", text)
        self.assertIn("modules=1 tests=0", text)
        self.assertIn("result=FAIL", text)

    def test_unresolvable_declared_id_fails_closed(self):
        # A vanished id is kept rather than dropped, so the shard errors loudly
        # instead of quietly running one test fewer.
        ghost = f"{ALPHA}.FixtureTests.test_removed"
        output = io.StringIO()
        with (
            _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)),
            _discovered(ALPHA),
            _split_map(_declaration(ALPHA, ALPHA_HEAVY)),
            redirect_stdout(output),
        ):
            exit_code = shard_tests.run_units((ghost,), 1, 1)

        self.assertNotEqual(exit_code, 0)
        self.assertIn("result=FAIL", output.getvalue())


class SplitCliTests(unittest.TestCase):
    def _run_main(self, argv, *, splits, recorder_name):
        calls = []

        def record(units, shard_count, shard_index):
            calls.append((shard_index, tuple(units)))
            return 0

        other = "run_units" if recorder_name == "run_shard" else "run_shard"
        with (
            _installed(
                _make_fixture_module(ALPHA, ALPHA_METHODS),
                _make_fixture_module(BETA, BETA_METHODS),
            ),
            _discovered(ALPHA, BETA),
            mock.patch.object(
                shard_tests, "load_timing_map", return_value={ALPHA: 300.0, BETA: 4.0}
            ),
            mock.patch.object(
                shard_tests, "load_split_declarations", return_value=splits
            ) as load_splits,
            mock.patch.object(
                shard_tests, "conservative_unknown_weight", return_value=9.0
            ),
            mock.patch.object(shard_tests, recorder_name, side_effect=record),
            mock.patch.object(shard_tests, other) as forbidden,
            redirect_stdout(io.StringIO()),
        ):
            exit_code = shard_tests.main(argv)
            forbidden.assert_not_called()
            splits_loaded = load_splits.called
        return exit_code, calls, splits_loaded

    def test_default_cli_path_stays_module_atomic(self):
        exit_code, calls, splits_loaded = self._run_main(
            ["--shards", "2", "--index", "1"],
            splits=_declaration(ALPHA, ALPHA_HEAVY),
            recorder_name="run_shard",
        )
        self.assertEqual(exit_code, 0)
        self.assertFalse(
            splits_loaded, "--split is opt-in; declarations must be ignored"
        )
        self.assertEqual(calls, [(1, (ALPHA,))])

    def test_split_cli_routes_every_test_id_exactly_once(self):
        splits = _declaration(ALPHA, ALPHA_HEAVY)
        collected = []
        for index in (1, 2):
            exit_code, calls, splits_loaded = self._run_main(
                ["--shards", "2", "--index", str(index), "--split"],
                splits=splits,
                recorder_name="run_units",
            )
            self.assertEqual(exit_code, 0)
            self.assertTrue(splits_loaded)
            collected.extend(calls)

        self.assertEqual([index for index, _ in collected], [1, 2])
        scheduled = [unit for _, units in collected for unit in units]
        self.assertEqual(len(scheduled), len(set(scheduled)))
        self.assertEqual(
            set(scheduled), {BETA, _remainder(ALPHA), *_ids(ALPHA, ALPHA_HEAVY)}
        )
        with _installed(_make_fixture_module(ALPHA, ALPHA_METHODS)):
            executed = [
                test_id
                for _, units in collected
                for test_id in _resolved_test_ids(units, splits)
            ]
        self.assertEqual(sorted(executed), sorted(_ids(ALPHA, ALPHA_METHODS)))

    def test_split_flag_reaches_worker_children(self):
        # A worker run fans out to child processes; if the flag stops here the
        # parent silently reverts to whole-module scheduling.
        class _FakePopen:
            argv_log = []

            def __init__(self, argv, cwd=None, stdout=None, stderr=None, text=None):
                type(self).argv_log.append(list(argv))
                index = argv[argv.index("--index") + 1]
                shards = argv[argv.index("--shards") + 1]
                stdout.write(
                    f"SHARD SUMMARY index={index}/{shards} modules=1 tests=1 "
                    "failures=0 errors=0 skipped=0 result=PASS\n"
                )
                self.returncode = 0

            def wait(self):
                return self.returncode

        for split in (False, True):
            with self.subTest(split=split):
                _FakePopen.argv_log = []
                with (
                    mock.patch.object(shard_tests.subprocess, "Popen", _FakePopen),
                    redirect_stdout(io.StringIO()),
                ):
                    exit_code = shard_tests.run_workers(2, split=split)
                self.assertEqual(exit_code, 0)
                self.assertEqual(len(_FakePopen.argv_log), 2)
                for argv in _FakePopen.argv_log:
                    self.assertEqual("--split" in argv, split)

        with (
            _discovered(ALPHA, BETA),
            mock.patch.object(shard_tests, "run_workers", return_value=0) as workers,
            redirect_stdout(io.StringIO()),
        ):
            shard_tests.main(["--workers", "2", "--split"])
        workers.assert_called_once_with(2, split=True)

    def test_split_cli_reports_a_vanished_declared_id(self):
        stderr = io.StringIO()
        with (
            _installed(_make_fixture_module(ALPHA, ALPHA_METHODS[:2])),
            _discovered(ALPHA, BETA),
            mock.patch.object(
                shard_tests, "load_timing_map", return_value={ALPHA: 30.0, BETA: 4.0}
            ),
            _split_map(_declaration(ALPHA, ALPHA_METHODS)),
            mock.patch.object(shard_tests, "run_units") as run_units,
            mock.patch("sys.stderr", stderr),
            redirect_stdout(io.StringIO()),
        ):
            exit_code = shard_tests.main(["--shards", "2", "--index", "1", "--split"])

        self.assertEqual(exit_code, 2)
        run_units.assert_not_called()
        self.assertIn("DECLARED BUT MISSING", stderr.getvalue())


class TestTimeoutTests(unittest.TestCase):
    """RL-127: a per-test limit that names the overrunning test (JW_TEST_TIMEOUT_SECONDS)."""

    def test_limit_is_read_from_the_environment_and_unset_means_none(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(shard_tests.TEST_TIMEOUT_ENV, None)
            self.assertIsNone(shard_tests.test_timeout_seconds())
        with mock.patch.dict(os.environ, {shard_tests.TEST_TIMEOUT_ENV: "900"}):
            self.assertEqual(shard_tests.test_timeout_seconds(), 900.0)
        for value in ("fast", "0", "-1", "inf", "nan"):
            with self.subTest(value=value), mock.patch.dict(
                os.environ, {shard_tests.TEST_TIMEOUT_ENV: value}
            ):
                with self.assertRaisesRegex(ValueError, shard_tests.TEST_TIMEOUT_ENV):
                    shard_tests.test_timeout_seconds()

    @unittest.skipUnless(hasattr(sys, "monitoring"), "needs sys.monitoring")
    def test_watchdog_thread_reads_no_clock(self):
        # A clock inventory test traces every clock call in every thread
        # (tests/b5_analysis/test_leaf_whole_window.py ClockGuard); the
        # watchdog's own reads made it flaky on PR #764. It waits on its
        # condition with a timeout instead, and no shard_tests frame may call
        # a time function while it is armed, re-armed and disarmed.
        import inspect
        source = inspect.getsource(shard_tests._TestWatchdog)
        for name in ("monotonic", "perf_counter", "time.time", "_watchdog_clock"):
            self.assertNotIn(name, source)
        # Same mechanism as the ClockGuard inventory: a sys.monitoring CALL
        # tracer, run in a subprocess, sees every thread, including calls
        # through names bound at import (which a mock.patch of time.monotonic
        # cannot intercept), and leaves no watchdog thread in this process.
        code = (
            "import sys, time; sys.path.insert(0, 'scripts'); import shard_tests\n"
            "clocks = {time.time, time.time_ns, time.monotonic, time.monotonic_ns,\n"
            "          time.perf_counter, time.perf_counter_ns}\n"
            "seen = []; m = sys.monitoring; tool = next(n for n in range(6) if m.get_tool(n) is None)\n"
            "m.use_tool_id(tool, 'wd-clock')\n"
            "def called(code, _o, fn, _a):\n"
            "    try:\n"
            "        if fn in clocks and code.co_filename.endswith('shard_tests.py'): seen.append(code.co_qualname)\n"
            "    except TypeError: pass\n"
            "m.register_callback(tool, m.events.CALL, called); m.set_events(tool, m.events.CALL)\n"
            "dog = shard_tests._TestWatchdog(30)\n"
            "for i in range(20): dog.arm('t%d' % i); time.sleep(0.005)\n"
            "dog.disarm(); time.sleep(0.05); m.set_events(tool, 0); print(sorted(set(seen)))\n"
        )
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT,
                                capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "[]")

    def test_expiry_names_the_label_dumps_stacks_and_exits_124(self):
        code = (
            "import sys, time; sys.path.insert(0, 'scripts'); import shard_tests; "
            "dog = shard_tests._TestWatchdog(0.3); "
            "dog.arm('tests.fixture.SlowTests.test_hangs'); time.sleep(30)"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True,
            text=True, timeout=25,
        )
        self.assertEqual(result.returncode, shard_tests.TEST_TIMEOUT_EXIT_CODE)
        self.assertIn(
            "TEST TIMEOUT tests.fixture.SlowTests.test_hangs exceeded 0.3 s "
            "(JW_TEST_TIMEOUT_SECONDS)",
            result.stdout,
        )
        self.assertIn("TEST TIMEOUT tests.fixture.SlowTests.test_hangs", result.stderr)
        self.assertIn("Thread", result.stderr)  # faulthandler's all-threads dump

    def test_a_patched_time_monotonic_neither_feeds_nor_stops_the_watchdog(self):
        # tests/test_run_night.py patches time.monotonic with a two-value
        # side_effect; the watchdog must keep its own clock.
        code = (
            "import sys, time; from unittest import mock; sys.path.insert(0, 'scripts'); "
            "import shard_tests; dog = shard_tests._TestWatchdog(0.5); "
            "patch = mock.patch.object(time, 'monotonic', side_effect=[100.0, 350.0]); "
            "patch.start(); dog.arm('tests.fixture.PatchedClock.test_x'); "
            "[dog.arm('tests.fixture.PatchedClock.test_x') for _ in range(3)]; "
            "assert time.monotonic() == 100.0 and time.monotonic() == 350.0; "
            "time.sleep(30)"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True,
            text=True, timeout=25,
        )
        self.assertEqual(
            result.returncode, shard_tests.TEST_TIMEOUT_EXIT_CODE, result.stdout + result.stderr
        )
        self.assertIn("TEST TIMEOUT tests.fixture.PatchedClock.test_x", result.stdout)

    def test_rearming_and_disarming_keep_the_process_alive(self):
        code = (
            "import sys, time; sys.path.insert(0, 'scripts'); import shard_tests; "
            "dog = shard_tests._TestWatchdog(0.5); "
            "[(dog.arm('t%d' % i), time.sleep(0.2)) for i in range(5)]; "
            "dog.disarm(); time.sleep(1.0); print('alive')"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True,
            text=True, timeout=25,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "alive")

    def test_run_units_arms_each_phase_and_a_nested_run_leaves_the_owner_alone(self):
        events = []

        class RecordingWatchdog:
            def __init__(self, seconds):
                self.seconds = seconds

            def arm(self, label, seconds=None):
                events.append(("arm", label))

            def disarm(self):
                events.append(("disarm",))

        executed = []
        with (
            mock.patch.dict(os.environ, {shard_tests.TEST_TIMEOUT_ENV: "900"}),
            mock.patch.object(shard_tests, "_TestWatchdog", RecordingWatchdog),
            mock.patch.object(shard_tests, "_WATCHDOG", None),
            mock.patch.object(shard_tests, "_WATCHDOG_CLAIMED", False),
            _installed(_make_fixture_module(ALPHA, ALPHA_METHODS, recorder=executed)),
            _discovered(ALPHA, BETA),
            redirect_stdout(io.StringIO()),
        ):
            exit_code = shard_tests.run_units((ALPHA,), 1, 1)
            # The outer owner claimed it; a run nested inside a test gets none.
            owner = shard_tests._claim_watchdog()
            self.assertIsNotNone(owner)
            self.assertIsNone(shard_tests._claim_watchdog())
            shard_tests._release_watchdog(owner)
        self.assertEqual(exit_code, 0)
        labels = [event[1] for event in events if event[0] == "arm"]
        self.assertEqual(labels[0], f"module {ALPHA} (import and load)")
        for test_id in _ids(_import_name(ALPHA), ALPHA_METHODS):
            self.assertIn(test_id, labels)
            self.assertIn(
                f"fixtures after {test_id} (class or module setUp/tearDown)", labels
            )
        self.assertEqual(events[-1], ("disarm",))

    def test_named_overrides_name_real_tests_and_replace_the_default(self):
        # Exercise both name forms even when the last real overrun is split.
        synthetic = "tests.shard_split_fixture_alpha.FixtureTests.test_one"
        with mock.patch.dict(shard_tests.TEST_TIMEOUT_OVERRIDES_SECONDS, {synthetic: 1234.0}):
            for name in (synthetic, _import_name(synthetic)):
                self.assertEqual(shard_tests._test_limit_seconds(name, 900.0), 1234.0)
        for test_id, seconds in shard_tests.TEST_TIMEOUT_OVERRIDES_SECONDS.items():
            with self.subTest(test_id=test_id):
                module = test_id.rsplit(".", 2)[0]
                self.assertIn(test_id, shard_tests.discover_test_ids(module))
                # Either id form (unittest's import name or the canonical one).
                self.assertEqual(shard_tests._test_limit_seconds(test_id, 900.0), seconds)
                self.assertEqual(
                    shard_tests._test_limit_seconds(test_id[len("tests."):], 900.0), seconds
                )
                self.assertLess(seconds, 60 * 60)  # inside the shard job's timeout
        self.assertEqual(shard_tests._test_limit_seconds("tests.test_x.T.test_y", 900.0), 900.0)

    def test_an_override_sets_the_reported_limit(self):
        code = (
            "import sys, time; sys.path.insert(0, 'scripts'); import shard_tests; "
            "dog = shard_tests._TestWatchdog(30); "
            "dog.arm('tests.fixture.Named.test_slow', 0.4); time.sleep(30)"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True,
            text=True, timeout=25,
        )
        self.assertEqual(result.returncode, shard_tests.TEST_TIMEOUT_EXIT_CODE)
        self.assertIn("TEST TIMEOUT tests.fixture.Named.test_slow exceeded 0.4 s", result.stdout)

    def test_no_limit_means_no_watchdog(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(shard_tests.TEST_TIMEOUT_ENV, None)
            self.assertIsNone(shard_tests._claim_watchdog())


class _ScriptedPopen:
    """Popen stand-in: each child prints a scripted output and exits."""

    scripts = []
    launched = []

    def __init__(self, argv, cwd=None, env=None, stdout=None, stderr=None, text=None,
                 errors=None):
        units_path = Path(argv[argv.index("--units-file") + 1])
        units = json.loads(units_path.read_text(encoding="utf-8"))
        number = len(type(self).launched) + 1
        type(self).launched.append({"argv": list(argv), "units": units, "env": env})
        lines, self.returncode = type(self).scripts[number - 1]
        self.stdout = io.StringIO("".join(line + "\n" for line in lines))

    def wait(self):
        return self.returncode


def _summary(index, shards, *, modules=1, tests=2, result="PASS"):
    failures = 0 if result == "PASS" else 1
    return (
        f"SHARD SUMMARY index={index}/{shards} modules={modules} tests={tests} "
        f"failures={failures} errors=0 skipped=0 result={result}"
    )


class ShardWorkerTests(unittest.TestCase):
    UNITS = ("tests.test_a", "tests.test_b", "tests.test_c", "tests.test_d")
    WEIGHTS = {"tests.test_a": 40.0, "tests.test_b": 30.0, "tests.test_c": 20.0,
               "tests.test_d": 10.0}

    def run_workers(self, scripts, workers=2):
        _ScriptedPopen.scripts = scripts
        _ScriptedPopen.launched = []
        output = io.StringIO()
        with (
            mock.patch.object(shard_tests.subprocess, "Popen", _ScriptedPopen),
            mock.patch.dict(os.environ, {"JW_TEST_HOST_GUARD_REPORT": "/tmp/parent.jsonl"}),
            redirect_stdout(output),
        ):
            code = shard_tests.run_units_in_workers(
                self.UNITS, self.WEIGHTS, 6, 3, workers, unknown_weight=26.98
            )
        return code, output.getvalue()

    def test_units_are_dealt_disjointly_and_completely_by_weight(self):
        code, text = self.run_workers(
            [(["MODULE PASS tests.test_a", _summary(3, 6, modules=2)], 0),
             (["MODULE PASS tests.test_b", _summary(3, 6, modules=2)], 0)]
        )
        self.assertEqual(code, 0)
        dealt = [launch["units"] for launch in _ScriptedPopen.launched]
        self.assertEqual(sorted(u for units in dealt for u in units), sorted(self.UNITS))
        self.assertEqual(dealt, [["tests.test_a", "tests.test_d"], ["tests.test_b", "tests.test_c"]])
        for launch in _ScriptedPopen.launched:
            argv = launch["argv"]
            self.assertEqual(argv[argv.index("--shards") + 1], "6")
            self.assertEqual(argv[argv.index("--index") + 1], "3")
            self.assertEqual(launch["env"]["PYTHONUNBUFFERED"], "1")
            # Each worker gets its own host-command-guard report.
            self.assertNotIn("JW_TEST_HOST_GUARD_REPORT", launch["env"])
        self.assertIn("WORKER ESTIMATES 50.000,50.000", text)
        self.assertIn("[w1/2] MODULE PASS tests.test_a", text)
        self.assertIn("[w2/2] MODULE PASS tests.test_b", text)
        # Only the aggregate summary is unprefixed, so it is the one a parser finds.
        match = shard_tests.SHARD_SUMMARY_RE.search(text)
        self.assertEqual(match.group(0), _summary(3, 6, modules=4, tests=4))
        self.assertEqual(len(shard_tests.SHARD_SUMMARY_RE.findall(text)), 1)

    def test_a_child_without_a_passing_summary_fails_the_shard(self):
        for scripts, reason in (
            ([(["TEST TIMEOUT tests.test_b.T.test_x exceeded 900 s"], 124)], "exit=124 summary=missing"),
            ([([_summary(3, 6, result="FAIL")], 1)], "exit=1 summary=FAIL"),
            ([([_summary(3, 6)], 1)], "exit=1 summary=PASS"),
        ):
            with self.subTest(reason=reason):
                code, text = self.run_workers([([_summary(3, 6)], 0), *scripts])
                self.assertEqual(code, 1)
                self.assertIn(f"WORKER 2/2 FAILED {reason}", text)
                self.assertTrue(text.rstrip().endswith("result=FAIL"))

    def test_the_childs_last_summary_counts_not_one_a_test_printed(self):
        nested = _summary(9, 9, modules=7, tests=999)
        code, text = self.run_workers(
            [([nested, "MODULE PASS tests.test_a", _summary(3, 6, modules=2)], 0),
             ([_summary(3, 6, modules=2)], 0)]
        )
        self.assertEqual(code, 0)
        self.assertIn(_summary(3, 6, modules=4, tests=4), text)

    def test_one_worker_or_one_unit_runs_in_process(self):
        with mock.patch.object(shard_tests, "run_units", return_value=0) as run_units:
            self.assertEqual(
                shard_tests.run_units_in_workers(
                    self.UNITS, self.WEIGHTS, 6, 2, 1, unknown_weight=26.98
                ),
                0,
            )
            self.assertEqual(
                shard_tests.run_units_in_workers(
                    ("tests.test_a",), self.WEIGHTS, 6, 2, 4, unknown_weight=26.98
                ),
                0,
            )
        self.assertEqual(
            run_units.call_args_list,
            [mock.call(list(self.UNITS), 6, 2), mock.call(["tests.test_a"], 6, 2)],
        )

    def test_units_file_cli_runs_exactly_the_listed_units(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "units.json"
            path.write_text(json.dumps(["tests.test_a", "tests.test_b::remainder"]))
            with (
                mock.patch.object(shard_tests, "run_units", return_value=0) as run_units,
                mock.patch.object(
                    shard_tests, "discover_test_modules", return_value=self.UNITS * 2
                ),
            ):
                code = shard_tests.main(
                    ["--units-file", str(path), "--shards", "6", "--index", "4"]
                )
            self.assertEqual(code, 0)
            run_units.assert_called_once_with(
                ["tests.test_a", "tests.test_b::remainder"], 6, 4
            )
            path.write_text(json.dumps({"not": "a list"}))
            with (
                mock.patch.object(shard_tests, "run_units") as run_units,
                mock.patch.object(
                    shard_tests, "discover_test_modules", return_value=self.UNITS * 2
                ),
                mock.patch("sys.stderr", new_callable=io.StringIO),
            ):
                self.assertEqual(
                    shard_tests.main(["--units-file", str(path), "--shards", "6", "--index", "4"]),
                    2,
                )
            run_units.assert_not_called()


class CalibrationExitPartitionTests(unittest.TestCase):
    def test_complete_disjoint_parts_keep_all_corpus_checks_together(self):
        from tests import calibration_exit_parts as parts

        expected = unittest.defaultTestLoader.loadTestsFromModule(parts.exits)
        corpus = list(parts.partition("corpus"))
        separate = list(parts.partition("independent"))
        self.assertCountEqual(
            [case.id() for group in expected for case in group],
            [case.id() for case in corpus + separate],
        )
        self.assertTrue({case.id() for case in corpus}.isdisjoint(case.id() for case in separate))
        self.assertEqual(len(separate), 4)
        self.assertLessEqual({
            "test_parameterized_durable_public_cli_witnesses",
            "test_correct_preflight_registry_executes_every_correction_surface",
            "test_every_hard_stop_has_pre_handler_preservation_evidence",
            "test_enum_inventory_and_discovered_executed_witnesses_are_exact_sets_per_class",
        }, {case._testMethodName for case in corpus})

    def test_package_first_import_still_guards_each_test(self):
        # Unlike python -m unittest, the partition command imports tests first.
        probe = """
from tests import calibration_exit_parts, host_command_guard
import unittest

class Probe(unittest.TestCase):
    def test_guard(self):
        self.assertEqual(host_command_guard._active_test, self.id())

unittest.main()
"""
        result = subprocess.run([sys.executable, "-B", "-c", probe], cwd=ROOT,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)


class WorkflowShardSlotTests(unittest.TestCase):
    """Review F2: a matrix slot is retired only when it is above SHARD_COUNT."""

    def layout(self, name):
        """Return a workflow's test job text, its shard and worker counts, and its
        matrix slots for a full range and for a range that runs no shards."""

        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        job = text.split("\n  test:\n", 1)[1].split("\n  calibration-exits-exclusive:\n", 1)[0]
        count = int(re.search(r'SHARD_COUNT: "(\d+)"', job).group(1))
        workers = int(re.search(r'SHARD_WORKERS: "(\d+)"', job).group(1))
        matrix = re.search(
            r"\n        shard: \$\{\{ fromJSON\(needs\.changes\.outputs\.code == 'true'"
            r" && '(\[[\d,]+\])' \|\| '(\[[\d,]+\])'\) \}\}\n", job)
        self.assertIsNotNone(matrix, name)
        full, skipped = map(json.loads, matrix.groups())
        return job, count, workers, full, skipped

    def test_both_workflows_cover_ordinary_units_once_across_workers(self):
        layouts = [self.layout(name)[1:] for name in ("ci.yml", "ci-reusable.yml")]
        self.assertEqual(layouts[0], layouts[1])
        count, workers, slots, skipped = layouts[0]
        self.assertEqual((count, workers), (32, 4))
        self.assertEqual(slots, list(range(1, 33)))
        self.assertEqual(skipped, list(range(1, 13)))
        exclusive = json.loads(shard_tests.DEFAULT_TIMINGS_PATH.read_text())["exclusive_modules"]
        ordinary = set(shard_tests.discover_test_modules()) - set(exclusive)
        splits = {m: d for m, d in shard_tests.load_split_declarations().items() if m in ordinary}
        units, weights = shard_tests.expand_units(
            ordinary, shard_tests.load_timing_map(scheduling=True), splits,
            unknown_weight=shard_tests.conservative_unknown_weight(),
        )
        plan = shard_tests.plan_worker_lanes(
            units, weights, count, workers, unknown_weight=shard_tests.conservative_unknown_weight(),
            batches=shard_tests.split_worker_batches(splits, units),
        )
        # Follow the matrix, not the plan: a shard without a slot would never run.
        scheduled = []
        for slot in slots:
            for group in plan[slot - 1]:
                scheduled.extend(_resolved_test_ids(group, splits))
                scheduled.extend(m for m in group if m in ordinary)
        expected = list(ordinary - set(splits))
        for module in splits:
            expected.extend(shard_tests.discover_test_ids(module))
        self.assertCountEqual(scheduled, expected)

    def test_slot_conditions_follow_shard_count_and_the_retired_step_checks_it(self):
        for name in ("ci.yml", "ci-reusable.yml"):
            with self.subTest(workflow=name):
                job, count, _, slots, skipped = self.layout(name)
                self.assertNotRegex(job, r"matrix\.shard\s*(<=|>|<|>=)\s*\d")
                # The short matrix must never run part of the plan: every step
                # after the placeholder needs code == 'true', as the full matrix does.
                conditions = re.findall(r"\n        if: (.*)", job)
                self.assertEqual(len(conditions), job.count("\n      - "))
                self.assertEqual(conditions[0], "needs.changes.outputs.code != 'true'")
                live = "needs.changes.outputs.code == 'true' && matrix.shard "
                self.assertEqual(conditions[1], live + "> fromJSON(env.SHARD_COUNT)")
                self.assertEqual(set(conditions[2:]), {live + "<= fromJSON(env.SHARD_COUNT)"})
                self.assertIn('if [ "$SLOT" -le "$SHARD_COUNT" ]; then', job)
                self.assertIn("exit 1", job)
                for values in (slots, skipped):
                    self.assertEqual(values, list(range(1, len(values) + 1)))
                self.assertLessEqual(count, len(slots))


if __name__ == "__main__":
    unittest.main()
