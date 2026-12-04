"""Guard the B6 fill checker's pending set against the filled BYTES release slot.

PR #991 filled P1-RELEASE-BYTES, but fill_check_b6.py still listed it as pending,
so the checker failed on main with "P1-RELEASE-BYTES is pending but not a
placeholder" (review of PR #998 round 2, R8). The checker reads a custody path,
so this test inspects its source statically and never imports or runs it.
"""

import ast
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "docs/paper/paper1/fill_check_b6.py"
PAPER = ROOT / "docs/paper/paper1/paper1.md"
GUARDED = ("P1-ABS-PART1", "P1-RECOMPUTE", "P1-RELEASE-BYTES")


def _assigned_literal(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} is not assigned at module level")


def _guard_loop(tree):
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.For)
            and isinstance(node.iter, ast.Tuple)
            and any(
                isinstance(element, ast.Constant) and element.value == "P1-ABS-PART1"
                for element in node.iter.elts
            )
        ):
            return node
    raise AssertionError("no guard loop over a tuple containing P1-ABS-PART1")


class FillCheckB6PendingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = CHECKER.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        pat_node = next(
            node for node in cls.tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "PAT" for t in node.targets)
        )
        call = pat_node.value
        cls.fill_pattern = re.compile(ast.literal_eval(call.args[0]), re.S)
        paper = PAPER.read_text(encoding="utf-8")
        cls.fill_ids = {m.group(1).strip() for m in cls.fill_pattern.finditer(paper)}

    def test_pending_names_only_the_unfilled_b6_slot(self):
        self.assertEqual(_assigned_literal(self.tree, "PENDING"), {"P1-B6-DISCLOSURES"})

    def test_every_pending_id_is_still_a_placeholder(self):
        for fid in _assigned_literal(self.tree, "PENDING"):
            self.assertIn(fid, self.fill_ids)

    def test_filled_release_slot_is_guarded_against_reintroduction(self):
        loop = _guard_loop(self.tree)
        self.assertEqual(ast.literal_eval(loop.iter), GUARDED)
        messages = [
            ast.unparse(node.args[0])
            for node in ast.walk(loop)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "fail"
        ]
        self.assertEqual(messages, ["f'{fid} is still a placeholder'"])

    def test_guarded_ids_are_not_placeholders_in_the_manuscript(self):
        for fid in GUARDED:
            self.assertNotIn(fid, self.fill_ids)


if __name__ == "__main__":
    unittest.main()
