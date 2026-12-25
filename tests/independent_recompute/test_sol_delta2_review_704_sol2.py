"""Synthetic second-delta review of bea480f29..131369801, seat sol2.

R704-S2-2 (a refusal reported as a hold) is fixed, and ReleaseExitTests covers it. R704-S2-1 (finite source gate is
not transport usability) is a disclosed inherited limit (DLE-5: the recompute exposes no transport status), pinned as
fail-closed. Its witnesses, and those for the deliberately conservative hold at the bar boundary, are in
test_sol_delta2_review_704_sol1.py and test_sol_delta3_review_704_sol1.py. They do not authorize unsealing.
"""
import ast
import hashlib
import sys
import unittest
from unittest import mock

from .support import ROOT
from .test_comparator import DECODE
from .test_floor_limit import CELL_A, with_floor_limit
from .test_input_gate import CODED, GateCase
from . import test_release_b5 as release_support


class IndependenceTests(unittest.TestCase):
    def test_recompute_hash_and_stdlib_imports_are_unchanged(self):
        raw = (ROOT / "scripts/independent_recompute_b5.py").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "d49103e884ccae47242b8efb91ea1f5764e4505a4ad5e54558cc42a399a2e4e0")
        tree = ast.parse(raw)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                names = [node.module.split(".")[0]]
            else:
                continue
            self.assertLessEqual(set(names), sys.stdlib_module_names)
        self.assertFalse([node for node in ast.walk(tree)
                          if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                          and node.func.id in {"__import__", "exec", "eval"}])


class CopyEvidenceTests(GateCase):
    def test_empty_extra_container_in_copied_metadata_is_not_invisible(self):
        _, fill = with_floor_limit(self)
        fill["floor"]["point_floor_diagnostics"][CELL_A]["absolute"]["extra"] = {}
        code, _, result = self.exit_code(CODED)
        self.assertEqual(code, 2)
        self.assertTrue(any(row["family"] == "floor_limit_copy" and row["reason"] == "copy_extra"
                            for row in result["coverage"]["unbound"]))


class ReleaseExitTests(unittest.TestCase):
    def stage(self, exit_code, with_undetermined=True):
        # Isolate stage (c): fake process output only. Neither the recompute nor
        # any custody is read. This is a process/output consistency witness.
        import json
        import tempfile
        from pathlib import Path
        rel = release_support.rel
        key = f"{DECODE}/floor/limit_decision/{CELL_A}/absolute"
        result = {"counts": {"count": {"pass": 1, "fail": 0}},
                  "coverage": {"unmapped": [], "nonfinite": [], "uncovered_numeric": [], "absent_sources": []},
                  "structure_flags": [], "limit_undetermined": [key] if with_undetermined else []}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def run(argv, restricted, name):
                (root / "comparison.json").write_text(json.dumps(result))
                return exit_code
            with mock.patch.object(rel, "run_program", run), mock.patch.object(rel, "comparator_argv", return_value=[]):
                return rel.stage_compare(None, None, None, root, sys.executable)

    def test_exit_one_with_undetermined_rows_is_a_hold(self):
        status, reason, disagreement = self.stage(1)
        self.assertEqual((status["exit"], reason, disagreement), (1, "within_bar_undetermined", True))

    def test_exit_two_without_undetermined_rows_is_a_refusal(self):
        status, reason, disagreement = self.stage(2, with_undetermined=False)
        self.assertEqual((status["exit"], reason, disagreement), (2, "comparator_refused", False))

    def test_exit_two_with_undetermined_rows_stays_a_refusal(self):
        # R704-S2-2: a failed process must outrank its written partial summary.
        status, reason, disagreement = self.stage(2)
        self.assertEqual(status["exit"], 2)
        self.assertEqual((reason, disagreement), ("comparator_refused", False))

    def test_exit_two_with_a_family_failure_stays_a_refusal(self):
        # The same precedence for the older disagreement branch (refused > hold > agree).
        import json
        import tempfile
        from pathlib import Path
        rel = release_support.rel
        result = {"counts": {"count": {"pass": 1, "fail": 1}},
                  "coverage": {"unmapped": ["fill:x"], "nonfinite": [], "uncovered_numeric": [], "absent_sources": []},
                  "structure_flags": [], "limit_undetermined": []}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def run(argv, restricted, name):
                (root / "comparison.json").write_text(json.dumps(result))
                return 2
            with mock.patch.object(rel, "run_program", run), mock.patch.object(rel, "comparator_argv", return_value=[]):
                status, reason, disagreement = rel.stage_compare(None, None, None, root, sys.executable)
        self.assertEqual((status["exit"], reason, disagreement), (2, "comparator_refused", False))


if __name__ == "__main__":
    unittest.main()
