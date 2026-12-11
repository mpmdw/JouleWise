"""Synthetic coverage of the short paper's checked copy and selection step."""
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
from itertools import product
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from scripts import paper1_short_fill as fill


PAPER = Path(__file__).resolve().parents[1] / "docs/paper/paper1/paper1-short.md"
POINTS = ("rails", "DC input", "rest")
MODELS = ("Qwen3-14B", "Qwen3-32B", "Llama-3.3-70B†", "Qwen3-8B-8bit", "Qwen3-30B-A3B",
          "Qwen3-Next-80B-A3B", "Qwen3.5-122B-A10B")
LEAD = {"N1-FORM": "Synthetic instrument disclosure.", "P1-AVAIL": "Synthetic availability text."}
STATES = ("A", "Ab", "R", "M", "N0", "N1", "N2", "F")
# Answer, raw bytes-below-all-three flag, incomplete fit, compact answer.
ISSUED = {
    "A": ("active", False, False, "active"),
    "Ab": ("active", True, False, "active"),
    "R": ("resident", True, False, "resident"),
    "M": ("mixed", False, False, "mixed"),
    "N0": ("missing", False, False, "no answer (0 of the three MoE models had a point)"),
    "N1": ("missing", False, False, "no answer (1 of the three MoE models had a point)"),
    "N2": ("missing", False, False, "no answer (2 of the three MoE models had a point)"),
    "F": ("missing", False, True, "no answer (H1 requires complete fit cells)"),
}
# Plain oracle. Each cell gives the base template ID and any suffix ID.
HEADLINE_ORACLE = dict(zip(STATES, (
    "AA AA/d AR AM AN AN AN AN",
    "AA/r AA/b AR/r AM/r AN/r AN/r AN/r AN/r",
    "RA RA/d RR RM RN RN RN RN",
    "MA MA/d MR MM MN MN MN MN",
    "NA NA/d NR NM NN NN NN NN",
    "NA NA/d NR NM NN NN NN NN",
    "NA NA/d NR NM NN NN NN NN",
    "NA NA/d NR NM NN NN NN NN",
), strict=True))
SUFFIX_ORACLE = {"": "", "r": "rails", "d": "DC input", "b": "rails,DC input"}
REMAINDER_ORACLE = {"A": 0, "Ab": 1, "R": 0, "M": 0, "N0": 2, "N1": 2, "N2": 2, "F": 2}
HEADLINE_MARKER = "{{COPY: S7-HEADLINE | Study 2's one-sentence result}}"
REMAINDER_MARKER = "{{COPY: CT[Active or resident][rest] | "
VERDICT_MARKER = "{{COPY: CT[Qwen3-14B][rails] \\| verdict}}"


def world(outcomes):
    groups = {}
    cells = {}
    for col, (point, state) in enumerate(zip(POINTS, outcomes, strict=True)):
        answer, both, incomplete, compact_answer = ISSUED[state]
        groups[point] = {"answer": answer, "both": both, "incomplete": incomplete}
        if incomplete:
            groups[point]["missing_fit"] = ["Synthetic fit model: synthetic refusal"]
        cells[f"CT[Active or resident][{point}]"] = compact_answer
        for row, model in enumerate(MODELS):
            cells[f"CT[{model}][{point}]"] = ("H1 requires complete fit cells" if state == "F"
                else f"missing (synthetic row {row} column {col})")
    return groups, cells


def write_json(path, data):
    raw = json.dumps(data, ensure_ascii=False).encode()
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


def write_bundle(bundle, groups, cells, *, reader_changes=None, compact_changes=None):
    bundle.mkdir()
    check = {"compared": 1, "equal": 1, "differing": 0, "differing_slot_ids": []}
    pins = {
        "branch-inputs.json": write_json(bundle / "branch-inputs.json", {"boundaries": groups}),
        "reader-check.json": write_json(bundle / "reader-check.json", check | (reader_changes or {})),
    }
    write_json(bundle / "apply-ready.json", {"schema": 1, "sha256": pins})

    columns = ("model", "role", "routed experts", "b (GB)", "R (GB)", "rails", "DC input", "rest")
    rows = [["Synthetic fit " + name, "fit", "", "1.00", "2.00", "", "", ""] for name in "ABC"]
    for model in (*MODELS, "Active or resident"):
        rows.append([model, "heldout" if model in MODELS else "", "", "", "",
                     *(cells[f"CT[{model}][{point}]"] for point in POINTS)])
    trace = [{"text": value, "sources": []} for row in rows for value in row]
    write_json(bundle / "compact-table.json", {
        "columns": columns,
        "rows": [dict(zip(columns, trace[offset:offset + len(columns)], strict=True))
                 for offset in range(0, len(trace), len(columns))],
    })
    exact = {"compared": 88, "differing": 0, "differing_cells": []}
    write_json(bundle / "compact-reader-check.json", exact | (compact_changes or {}))
    lines = [columns, ["---"] * 8, *rows]
    (bundle / "compact-table.md").write_bytes("".join(
        "| " + " | ".join(field.replace("|", "\\|").replace("\n", "<br>") for field in line) + " |\n"
        for line in lines).encode())


class SelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paper = PAPER.read_bytes().decode()
        cls.templates = fill.read_templates(fill.TEMPLATES)

    def test_512_worlds_against_lookup_oracle(self):
        rows = [line.split("\t") for line in fill.TEMPLATES.read_text().splitlines()[1:]]
        text_by_key = {(kind, key): text for kind, key, text in rows}
        masked_pick = re.search(r"\{\{PICK: S7-REMAINDER\}\}(.*?)\{\{END\}\}", self.paper, re.S)[1]
        remainder_by_index = [arm.strip() for arm in masked_pick.split("{{OR}}")]
        original_lines = self.paper.splitlines()
        headline_sites = [i for i, line in enumerate(original_lines) if HEADLINE_MARKER in line]
        self.assertEqual(len(headline_sites), 3)
        used = set()
        count = 0
        for rails, dc, rest in product(STATES, repeat=3):
            with self.subTest(rails=rails, dc=dc, rest=rest):
                groups, cells = world((rails, dc, rest))
                filled = fill.render(self.paper, groups, cells, LEAD, self.templates)
                base, _, suffix = HEADLINE_ORACLE[rails].split()[STATES.index(dc)].partition("/")
                headline = text_by_key["headline", base]
                used.add(("headline", base))
                if suffix:
                    suffix_key = SUFFIX_ORACLE[suffix]
                    headline += text_by_key["suffix", suffix_key]
                    used.add(("suffix", suffix_key))
                headline += "."
                selected = REMAINDER_ORACLE[rest]
                issued = ISSUED[rest][3]
                remainder = remainder_by_index[selected].replace(
                    REMAINDER_MARKER + "answer word}}", f"`{issued}`").replace(
                    REMAINDER_MARKER + "no-answer cell}}", issued)
                output_lines = filled.splitlines()
                for site in headline_sites:
                    expected = original_lines[site].replace(HEADLINE_MARKER, headline)
                    if "{{PICK:" in expected:
                        expected = expected.replace("{{PICK: S7-REMAINDER}}" + masked_pick + "{{END}}", remainder)
                    self.assertEqual(output_lines[site], expected)
                self.assertNotIn("{{", filled)
                count += 1
        self.assertEqual(count, 512)
        self.assertEqual(used, text_by_key.keys())


class CliTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "masked.md"
        self.paper = PAPER.read_bytes().decode()
        self.source.write_bytes(self.paper.encode())
        self.dest = self.root / "filled.md"
        self.groups, self.cells = world(("Ab", "R", "A"))
        self.bundle = self.root / "bundle"
        self.lead = self.root / "lead.json"
        write_json(self.lead, LEAD)
        self.templates = self.root / "templates.tsv"
        self.templates.write_bytes(fill.TEMPLATES.read_bytes())

    def invoke(self, output=None):
        command = ["--manuscript", str(self.source), "--bundle", str(self.bundle),
                   "--lead-text", str(self.lead), "--templates", str(self.templates),
                   "--out", str(output or self.dest)]
        stderr = StringIO()
        with redirect_stderr(stderr):
            status = fill.main(command)
        return status, stderr.getvalue()

    def assert_refusal(self, message):
        status, error = self.invoke()
        self.assertEqual(status, 1)
        self.assertIn(message, error)
        self.assertFalse(self.dest.exists())

    def replace_source(self, new_text):
        self.assertNotEqual(new_text, self.paper)
        self.source.write_bytes(new_text.encode())

    def test_filled_table_copies_markdown_escaping_and_lead_text(self):
        self.cells["CT[Qwen3-14B][rails]"] = "missing (synthetic A | B)"
        write_bundle(self.bundle, self.groups, self.cells)
        self.assertEqual(self.invoke(), (0, ""))
        filled = self.dest.read_text()
        self.assertIn("| missing (synthetic A \\| B) |", filled)
        self.assertIn("| active | resident | active |", filled)
        self.assertIn(LEAD["N1-FORM"], filled)
        self.assertIn(LEAD["P1-AVAIL"], filled)
        self.assertEqual(self.source.read_bytes(), self.paper.encode())

    def test_unknown_copy_key_refuses_even_in_an_unselected_arm(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.replace_source(self.paper.replace(REMAINDER_MARKER + "no-answer cell}}",
                                             "{{COPY: OTHER | no-answer cell}}"))
        self.assert_refusal("COPY key has no input")

    def test_extra_input_key_refuses(self):
        write_bundle(self.bundle, self.groups, self.cells)
        without = re.sub(r"\{\{COPY: P1-AVAIL .*?\}\} ", "", self.paper)
        self.replace_source(without)
        self.assert_refusal("input key has no manuscript COPY marker")

    def test_malformed_marker_in_unselected_arm_refuses(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.replace_source(self.paper.replace("| no-answer cell}}.", "| no-answer cell}} {{OTHER}}."))
        self.assert_refusal("remainder alternative contains a malformed marker")

    def test_marker_introduced_from_lead_input_refuses(self):
        write_bundle(self.bundle, self.groups, self.cells)
        write_json(self.lead, LEAD | {"N1-FORM": "Synthetic {{COPY: X | leftover}}."})
        self.assert_refusal("marker remains after filling")

    def test_no_remainder_arm_fires(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.replace_source(self.paper.replace("| answer word}}", "| no-answer cell}}"))
        self.assert_refusal("select exactly one")

    def test_two_remainder_arms_fire(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.replace_source(self.paper.replace("| no-answer cell}}", "| answer word}}"))
        self.assert_refusal("select exactly one")

    def test_routing_stays_with_arm_if_authored_order_changes(self):
        write_bundle(self.bundle, self.groups, self.cells)
        original = re.search(r"(\{\{PICK: S7-REMAINDER\}\})(.*?)(\{\{END\}\})", self.paper, re.S)
        swapped = original[1] + "{{OR}}".join(reversed(original[2].split("{{OR}}"))) + original[3]
        self.replace_source(self.paper.replace(original[0], swapped))
        self.assertEqual(self.invoke(), (0, ""))
        self.assertIn("the registered answer was `active`.", self.dest.read_text())

    def test_missing_headline_row_refuses_even_if_unused_in_this_world(self):
        write_bundle(self.bundle, self.groups, self.cells)
        text = self.templates.read_text()
        self.templates.write_text(re.sub(r"^headline\tNN[^\n]*\n", "", text, flags=re.M))
        self.assert_refusal("no template row")

    def test_unreachable_template_refuses(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.templates.write_bytes(self.templates.read_bytes() + b"headline\tZZ\tSynthetic unreachable\n")
        self.assert_refusal("template row is unreachable")

    def test_table_placement_must_agree_even_when_strings_are_equal(self):
        self.cells["CT[Qwen3-14B][DC input]"] = self.cells["CT[Qwen3-14B][rails]"]
        write_bundle(self.bundle, self.groups, self.cells)
        dc = VERDICT_MARKER.replace("[rails]", "[DC input]")
        swapped = self.paper.replace(VERDICT_MARKER, "$PLACEHOLDER$").replace(dc, VERDICT_MARKER)
        self.replace_source(swapped.replace("$PLACEHOLDER$", dc))
        self.assert_refusal("COPY key is in the wrong cell")

    def test_table_comparison_runs_on_actual_filled_sites(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.replace_source(self.paper.replace(VERDICT_MARKER + " |", VERDICT_MARKER + "  |"))
        self.assert_refusal("Filled Table 5 differs")

    def test_table_json_to_markdown_difference_refuses(self):
        write_bundle(self.bundle, self.groups, self.cells)
        path = self.bundle / "compact-table.md"
        path.write_bytes(path.read_bytes().replace(b"synthetic row", b"Synthetic row", 1))
        self.assert_refusal("Compact-table JSON and Markdown differ")

    def test_compact_reader_must_pass(self):
        write_bundle(self.bundle, self.groups, self.cells, compact_changes={"differing": 1})
        self.assert_refusal("lacks a passing compact-table reader check")

    def test_branch_answer_disagrees_with_compact_refuses(self):
        self.cells["CT[Active or resident][rails]"] = "mixed"
        write_bundle(self.bundle, self.groups, self.cells)
        self.assert_refusal("answer cell disagrees")

    def test_incomplete_fit_without_full_report_reason_refuses(self):
        self.groups, self.cells = world(("Ab", "R", "F"))
        self.groups["rest"]["missing_fit"] = []
        write_bundle(self.bundle, self.groups, self.cells)
        self.assert_refusal("incomplete-fit branch lacks")

    def test_reader_must_pass_even_with_valid_digest(self):
        write_bundle(self.bundle, self.groups, self.cells, reader_changes={"differing": 1})
        self.assert_refusal("lacks a passing reader check")

    def test_branch_digest_must_match(self):
        write_bundle(self.bundle, self.groups, self.cells)
        path = self.bundle / "branch-inputs.json"
        path.write_bytes(path.read_bytes() + b" ")
        self.assert_refusal("differs from its bundle digest")

    def test_existing_and_in_place_outputs_are_preserved(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.dest.write_bytes(b"Synthetic pre-existing output")
        self.assertEqual(self.invoke()[0], 1)
        self.assertEqual(self.dest.read_bytes(), b"Synthetic pre-existing output")
        self.assertEqual(self.invoke(self.source)[0], 1)
        self.assertEqual(self.source.read_bytes(), self.paper.encode())


if __name__ == "__main__":
    unittest.main()
