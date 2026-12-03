"""RL-183 §2.3 source census of production freeze-2 and coefficient-file routes."""

import ast
from collections import Counter
from pathlib import Path
import subprocess
import unittest


REPO = Path(__file__).resolve().parents[2]
READER_NAMES = {"freeze2_authority", "freeze2_commitment", "predict_frozen"}
COEFFICIENT_PATH_NAMES = {"coefficients.json", "--coefficients"}


class _Routes(ast.NodeVisitor):
    def __init__(self):
        self.scope = "<module>"
        self.references = Counter()

    def generic_visit(self, node):
        scope = self.scope
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            self.scope = node.name if scope == "<module>" else f"{scope}.{node.name}"
        super().generic_visit(node)
        self.scope = scope

    def _reader_reference(self, name):
        if name in READER_NAMES:
            self.references[self.scope, name] += 1

    def visit_Name(self, node):
        self._reader_reference(node.id)

    def visit_Attribute(self, node):
        self._reader_reference(node.attr)
        self.generic_visit(node)

    def visit_alias(self, node):
        self._reader_reference(node.name)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and (node.value in COEFFICIENT_PATH_NAMES
                                            or node.value.endswith("/coefficients.json")):
            self.references[self.scope, node.value] += 1


class Freeze2Census(unittest.TestCase):
    def test_production_reader_and_coefficient_routes(self):
        tracked = subprocess.check_output(
            ["git", "ls-files", "-z", "--", "*.py", ":!tests/**"], cwd=REPO,
        ).decode().split("\0")
        found = Counter()
        for path in filter(None, tracked):
            source = (REPO / path).read_text(encoding="utf-8")
            if any(marker in source for marker in READER_NAMES | COEFFICIENT_PATH_NAMES):
                routes = _Routes()
                routes.visit(ast.parse(source, filename=path))
                found.update({(path, scope, name): count for (scope, name), count in routes.references.items()})

        print("\nFreeze-2 and coefficient-file routes (tracked production Python):", flush=True)
        for (path, scope, name), count in sorted(found.items()):
            print(f"  {path}:{scope} -> {name} ({count})", flush=True)

        self.assertEqual(found, Counter([
            ("joulewise/cadence_looks/manifest.py", "freeze2_commitment", "freeze2_authority"),
            ("scripts/cadence_look_manifest.py", "_main", "freeze2_authority"),
            ("joulewise/cadence_looks/fit_interim.py", "predict_frozen", "freeze2_commitment"),
            ("joulewise/cadence_looks/fit_interim.py", "predict_frozen", "coefficients.json"),
            # Filename registry and stage-2 publication/twin handoff precede freeze-2 consumption.
            ("joulewise/cadence_looks/interim_release.py", "<module>", "coefficients.json"),
            ("joulewise/cadence_looks/interim_twin.py", "run", "coefficients.json"),
            ("joulewise/cadence_looks/interim_twin.py", "run", "--coefficients"),
            ("scripts/cadence_look_run.py", "finish_stage2", "coefficients.json"),
        ]))
