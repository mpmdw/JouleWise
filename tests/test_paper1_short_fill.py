"""Synthetic coverage of the short paper's checked copy and selection step."""
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
from itertools import product
from decimal import Decimal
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
FIT_MODELS = ("Qwen3-1.7B", "Qwen3-4B", "Qwen3-8B")
TABLE_SIZES = dict(zip((*FIT_MODELS, *MODELS), (
    ("1.232", "0.968"), ("2.603", "2.263"), ("4.597", "4.608"), ("8.248", "8.308"),
    ("18.596", "18.430"), ("39.852", "39.688"), ("8.381", "8.703"),
    ("1.938", "17.175"), ("2.166", "44.844"), ("5.281", "68.691"),
), strict=True))
# The registered manifest's own decimal spelling of b_GB and R_GB, which the
# compact table copies (frozen Study 2 source, configs/bytes/bytes_manifest.json
# at 8a5496581; registration constants, not results). Table 5 prints them to
# three decimals, so the fill must accept these strings for TABLE_SIZES.
REGISTERED_SIZES = dict(zip((*FIT_MODELS, *MODELS), (
    ("1.23224384", "0.968001536"), ("2.602660256", "2.262920192"), ("4.597412096", "4.607731712"),
    ("8.24769824", "8.30778368"), ("18.596074304", "18.429667328"), ("39.85233152", "39.68835584"),
    ("8.381462784", "8.70294528"), ("1.937847424", "17.174622208"), ("2.165723776", "44.84406016"),
    ("5.280525504", "68.690732544"),
), strict=True))
X5_HEADER = {"analysis": "x5-packwide", "selection": "primary", "basis": "gross primary",
             "table": "Table [P1-PACKWIDE]"}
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
HEADLINE_TEXT = {
    "AA": "Across the three MoE models, the registered answer was `active` at both the processor rails and DC input (size in memory over-predicted all three, without showing that active bytes succeeded)",
    "RR": "Across the three MoE models, the registered answer was `resident` at both the processor rails and DC input (active bytes under-predicted all three, without showing that size in memory succeeded)",
    "MM": "Across the three MoE models, the registered answer was `mixed` at both the processor rails and DC input (size in memory did not over-predict all three, and active bytes did not under-predict all three), so neither point separates the two lines",
    "NN": "Across the three MoE models, no answer was registered at the processor rails or DC input because a required model point was missing, so neither point separates active bytes from size in memory",
    "AR": "Across the three MoE models, the registered answer was `active` at the processor rails (size in memory over-predicted all three) and `resident` at DC input (active bytes under-predicted all three), with neither showing that the competing line succeeded",
    "RA": "Across the three MoE models, the registered answer was `resident` at the processor rails (active bytes under-predicted all three) and `active` at DC input (size in memory over-predicted all three), with neither showing that the competing line succeeded",
    "AM": "Across the three MoE models, the registered answer was `active` at the processor rails (size in memory over-predicted all three, without showing that active bytes succeeded) and `mixed` at DC input (size in memory did not over-predict all three, and active bytes did not under-predict all three)",
    "MA": "Across the three MoE models, the registered answer was `mixed` at the processor rails (size in memory did not over-predict all three, and active bytes did not under-predict all three) and `active` at DC input (size in memory over-predicted all three, without showing that active bytes succeeded)",
    "RM": "Across the three MoE models, the registered answer was `resident` at the processor rails (active bytes under-predicted all three, without showing that size in memory succeeded) and `mixed` at DC input (size in memory did not over-predict all three, and active bytes did not under-predict all three)",
    "MR": "Across the three MoE models, the registered answer was `mixed` at the processor rails (size in memory did not over-predict all three, and active bytes did not under-predict all three) and `resident` at DC input (active bytes under-predicted all three, without showing that size in memory succeeded)",
    "AN": "Across the three MoE models, the registered answer was `active` at the processor rails (size in memory over-predicted all three, without showing that active bytes succeeded), while no answer was registered at DC input because a required model point was missing",
    "NA": "Across the three MoE models, no answer was registered at the processor rails because a required model point was missing, while the registered answer was `active` at DC input (size in memory over-predicted all three, without showing that active bytes succeeded)",
    "RN": "Across the three MoE models, the registered answer was `resident` at the processor rails (active bytes under-predicted all three, without showing that size in memory succeeded), while no answer was registered at DC input because a required model point was missing",
    "NR": "Across the three MoE models, no answer was registered at the processor rails because a required model point was missing, while the registered answer was `resident` at DC input (active bytes under-predicted all three, without showing that size in memory succeeded)",
    "MN": "Across the three MoE models, the registered answer was `mixed` at the processor rails (size in memory did not over-predict all three, and active bytes did not under-predict all three), while no answer was registered at DC input because a required model point was missing",
    "NM": "Across the three MoE models, no answer was registered at the processor rails because a required model point was missing, while the registered answer was `mixed` at DC input (size in memory did not over-predict all three, and active bytes did not under-predict all three)",
}
SUFFIX_TEXT = {
    "": "",
    "rails": "; at the processor rails, active bytes also under-predicted all three, so neither line predicts the three models within registered uncertainty",
    "DC input": "; at DC input, active bytes also under-predicted all three, so neither line predicts the three models within registered uncertainty",
    "rails,DC input": "; at both points, active bytes also under-predicted all three, so neither line predicts the three models within registered uncertainty",
}
REMAINDER_TEXT = (
    "For the remainder (DC input minus processor rails), the registered MoE answer was `{}`.",
    "For the remainder (DC input minus processor rails), the registered MoE answer was `active`, and the bytes "
    "line also under-predicted all three MoE models, so neither line predicts them within the registered uncertainty.",
    "For the remainder (DC input minus processor rails), the record gives {}.",
)
PACKWIDE_TEXT = (
    "A post hoc Study 2-wide sensitivity was specified and could not be computed.",
    "In a post hoc sensitivity using a single Study 2-wide divisor, the MoE answers were {} at the processor "
    "rails, {} at the DC input, and {} for the remainder (full report, Section 7.5).",
)
REFUSAL_STDOUT = (b"Exact reproduction of the registered words, answers and primary intervals failed, "
                  b"so Table [P1-PACKWIDE] is unavailable.\n")
HEADLINE_MARKER = "{{COPY: S7-HEADLINE | Study 2's one-sentence result}}"
REMAINDER_MARKER = "{{COPY: CT[Active or resident][rest] | "
VERDICT_MARKER = "{{COPY: CT[Qwen3-14B][rails] \\| verdict}}"
REMAINDER_BLOCK = re.compile(r"\{\{PICK: S7-REMAINDER\}\}(.*?)\{\{END\}\}", re.S)
PACKWIDE_BLOCK = re.compile(r"\{\{PICK: S7-PACKWIDE\}\}(.*?)\{\{END\}\}", re.S)


def world(outcomes):
    groups = {}
    cells = {}
    for col, (point, state) in enumerate(zip(POINTS, outcomes, strict=True)):
        answer, both, incomplete, compact_answer = ISSUED[state]
        missing_count = {"N0": 3, "N1": 2, "N2": 1}.get(state, 0)
        groups[point] = {"answer": answer, "both": both, "incomplete": incomplete,
                         "words": {} if incomplete else dict.fromkeys(MODELS, "missing"),
                         "missing_moe": [f"{model} (synthetic)" for model in MODELS[4:4 + missing_count]]}
        if incomplete:
            groups[point]["missing_fit"] = ["Synthetic fit model: synthetic refusal"]
        cells[f"CT[Active or resident][{point}]"] = compact_answer
        for row, model in enumerate(MODELS):
            cells[f"CT[{model}][{point}]"] = ("H1 requires complete fit cells" if state == "F"
                else f"missing (synthetic row {row} column {col})")
    return groups, cells


def checked_slots(groups):
    slots = {}
    for point, short in zip(POINTS, ("rails", "dc", "rest"), strict=True):
        group = groups[point]
        if group["incomplete"]:
            value = "no answer (H1 requires complete fit cells)"
        elif group["answer"] == "missing":
            count = 3 - len(group["missing_moe"])
            value = f"no answer ({count} of the three MoE models had a point)"
        else:
            value = f"`{group['answer']}`"
        slots[f"P1-BY-AR-{short}"] = value
    return slots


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
        "slots.json": write_json(bundle / "slots.json", checked_slots(groups)),
    }
    write_json(bundle / "apply-ready.json", {"schema": 1, "sha256": pins})

    columns = ("model", "role", "routed experts", "b (GB)", "R (GB)", "rails", "DC input", "rest")
    rows = [[model, "fit", "", *REGISTERED_SIZES[model], "", "", ""] for model in FIT_MODELS]
    for model in (*MODELS, "Active or resident"):
        rows.append([model, "heldout" if model in MODELS else "", "", *REGISTERED_SIZES.get(model, ("", "")),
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
        "| " + " | ".join(str(field).replace("|", "\\|").replace("\n", "<br>") for field in line) + " |\n"
        for line in lines).encode())


class SelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paper = PAPER.read_bytes().decode()
        cls.templates = fill.read_templates(fill.TEMPLATES)

    def test_author_template_digest(self):
        self.assertEqual(sha256(fill.TEMPLATES.read_bytes()).hexdigest(),
                         "8737343e71faa0f9db65d8f722d6cd9f979f6c3a4525918b1db319c89bb591a3",
                         "Re-read the template rows against the registered branches, then update the SHA-256.")

    def test_512_worlds_both_packwide_arms_against_lookup_oracle(self):
        original_lines = self.paper.splitlines()
        headline_sites = [i for i, line in enumerate(original_lines) if HEADLINE_MARKER in line]
        remainder_sites = [i for i, line in enumerate(original_lines) if REMAINDER_BLOCK.search(line)]
        packwide_sites = [i for i, line in enumerate(original_lines) if PACKWIDE_BLOCK.search(line)]
        self.assertEqual(len(headline_sites), 3)
        self.assertEqual(len(remainder_sites), 2)
        self.assertEqual(len(packwide_sites), 1)
        used = set()
        count = 0
        packwide_values = ("active", "resident", "mixed")
        variations = list(product(packwide_values, repeat=3))
        for i, (rails, dc, rest) in enumerate(product(STATES, repeat=3)):
            for computed in (True, False):
                packwide = {}
                copies = []
                for point, state, answer in zip(POINTS, (rails, dc, rest),
                                                variations[i % len(variations)], strict=True):
                    registered, _, _, compact_answer = ISSUED[state]
                    if registered == "missing":
                        answer = "missing"
                        copies.append(compact_answer)
                    else:
                        copies.append(f"`{answer}`")
                    packwide[point] = {"registered": registered, "packwide": answer}
                groups, cells = world((rails, dc, rest))
                with self.subTest(rails=rails, dc=dc, rest=rest, computed=computed):
                    filled = fill.render(self.paper, groups, checked_slots(groups), cells, LEAD,
                                         self.templates, packwide if computed else None, sizes=REGISTERED_SIZES)
                    base, _, suffix = HEADLINE_ORACLE[rails].split()[STATES.index(dc)].partition("/")
                    suffix_key = SUFFIX_ORACLE[suffix]
                    headline = HEADLINE_TEXT[base] + SUFFIX_TEXT[suffix_key] + "."
                    used.add((base, suffix_key))
                    remainder = REMAINDER_TEXT[REMAINDER_ORACLE[rest]].format(ISSUED[rest][3])
                    sensitivity = PACKWIDE_TEXT[computed].format(*copies)
                    output_lines = filled.splitlines()
                    for site in set(headline_sites + remainder_sites + packwide_sites):
                        expected = original_lines[site].replace(HEADLINE_MARKER, headline)
                        expected = REMAINDER_BLOCK.sub(remainder, expected)
                        expected = PACKWIDE_BLOCK.sub(sensitivity, expected)
                        self.assertEqual(output_lines[site], expected)
                    self.assertNotIn("{{", filled)
                    count += 1
        self.assertEqual(count, 1024)
        self.assertEqual(len(used), 25)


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
        self.x5 = self.root / "x5.stdout"
        self.x5.write_bytes(REFUSAL_STDOUT)
        self.x5_sha = sha256(REFUSAL_STDOUT).hexdigest()
        self.templates = self.root / "templates.tsv"
        self.templates.write_bytes(fill.TEMPLATES.read_bytes())

    def invoke(self, output=None):
        command = ["--manuscript", str(self.source), "--bundle", str(self.bundle),
                   "--lead-text", str(self.lead), "--templates", str(self.templates),
                   "--x5", str(self.x5), self.x5_sha,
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

    def write_x5(self, labels, *, registered_overrides=None, header_changes=None):
        registered = {point: self.groups[point]["answer"] for point in POINTS}
        registered.update(registered_overrides or {})
        self.x5_sha = write_json(self.x5, X5_HEADER | (header_changes or {}) | {"boundaries": [
            {"boundary": point, "answer": {"registered": registered[point], "packwide": answer}}
            for point, answer in zip(POINTS, labels, strict=True)
        ]})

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

    def test_remainder_census_rejects_duplicate_dormant_selectors(self):
        write_bundle(self.bundle, self.groups, self.cells)
        block = REMAINDER_BLOCK.search(self.paper)
        answer, _, missing = block[1].split("{{OR}}")
        self.replace_source(self.paper.replace(block[1], "{{OR}}".join((answer, missing, missing))))
        self.assert_refusal("select exactly one")

    def test_routing_stays_with_arm_if_authored_order_changes(self):
        write_bundle(self.bundle, self.groups, self.cells)
        original = re.search(r"(\{\{PICK: S7-REMAINDER\}\})(.*?)(\{\{END\}\})", self.paper, re.S)
        swapped = original[1] + "{{OR}}".join(reversed(original[2].split("{{OR}}"))) + original[3]
        self.replace_source(self.paper.replace(original[0], swapped))
        self.assertEqual(self.invoke(), (0, ""))
        self.assertIn("the registered MoE answer was `active`.", self.dest.read_text())

    def test_repeated_remainder_site_cannot_select_different_prose(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.replace_source(self.paper.replace("For the remainder (DC input minus processor rails), "
                                               "the registered MoE answer was",
                                               "The remainder's registered MoE answer was", 1))
        self.assert_refusal("Repeated PICK sites select different text")

    def test_pick_structure_refusals(self):
        write_bundle(self.bundle, self.groups, self.cells)
        computed, refused = PACKWIDE_BLOCK.search(self.paper)[1].split("{{OR}}")
        cases = (
            ("unknown PICK block", self.paper.replace("PICK: S7-PACKWIDE", "PICK: OTHER")),
            ("missing a required PICK block", PACKWIDE_BLOCK.sub("", self.paper)),
            ("missing, malformed, or extra marker block", self.paper + "{{OTHER}}"),
            ("select exactly one", self.paper.replace(computed, refused)),
            ("select exactly one", self.paper.replace(refused, computed)),
            ("each boundary once, in order", self.paper.replace("X5-AR-dc", "X5-AR-rails")),
            ("pack-wide alternative contains a malformed marker",
             self.paper.replace(refused, refused + "{{OTHER}}")),
            ("outside its PICK block", self.paper + "{{COPY: X5-AR-rest | misplaced}}"),
        )
        for message, modified in cases:
            with self.subTest(message=message):
                self.replace_source(modified)
                self.assert_refusal(message)

    def test_x5_no_answer_formats_both_reasons(self):
        self.groups, self.cells = world(("N0", "N1", "F"))
        write_bundle(self.bundle, self.groups, self.cells)
        self.write_x5(("missing", "no answer", "missing"))
        self.assertEqual(self.invoke(), (0, ""))
        self.assertIn(PACKWIDE_TEXT[1].format(ISSUED["N0"][3], ISSUED["N1"][3], ISSUED["F"][3]),
                      self.dest.read_text())

    def test_x5_registered_answer_must_match_at_each_boundary(self):
        write_bundle(self.bundle, self.groups, self.cells)
        for point, checked, different in zip(POINTS, ("active", "resident", "active"),
                                             ("resident", "active", "mixed"), strict=True):
            with self.subTest(point=point):
                self.write_x5(("mixed", "active", "resident"), registered_overrides={point: different})
                self.assert_refusal(f"registered answer at {point} is {different!r}. "
                                    f"The checked branch input says {checked!r}")

    def test_x5_requires_the_registered_field(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.write_x5(("mixed", "active", "resident"))
        record = json.loads(self.x5.read_bytes())
        del record["boundaries"][1]["answer"]["registered"]
        self.x5_sha = write_json(self.x5, record)
        self.assert_refusal("registered answer at DC input is None. The checked branch input says 'resident'")

    def test_x5_registered_no_answer_uses_the_exact_tool_label(self):
        self.groups, self.cells = world(("Ab", "N1", "A"))
        write_bundle(self.bundle, self.groups, self.cells)
        self.write_x5(("active", "missing", "resident"), registered_overrides={"DC input": "no answer"})
        self.assert_refusal("registered answer at DC input is 'no answer'. The checked branch input says 'missing'")

    def test_x5_cannot_add_an_answer(self):
        self.groups, self.cells = world(("N0", "N1", "F"))
        write_bundle(self.bundle, self.groups, self.cells)
        for index, point in enumerate(POINTS):
            with self.subTest(point=point):
                labels = ["missing"] * 3
                labels[index] = "mixed"
                self.write_x5(labels)
                self.assert_refusal(f"at {point} changes answer availability (registered 'missing', pack-wide 'mixed')")

    def test_x5_cannot_remove_an_answer(self):
        write_bundle(self.bundle, self.groups, self.cells)
        for index, point in enumerate(POINTS):
            for label in ("missing", "no answer"):
                with self.subTest(point=point, label=label):
                    labels = ["mixed"] * 3
                    labels[index] = label
                    self.write_x5(labels)
                    self.assert_refusal(f"at {point} changes answer availability "
                                        f"(registered {self.groups[point]['answer']!r}, pack-wide {label!r})")

    def test_x5_requires_its_fixed_tool_header(self):
        write_bundle(self.bundle, self.groups, self.cells)
        for field, value in X5_HEADER.items():
            with self.subTest(field=field):
                self.write_x5(("mixed", "active", "resident"), header_changes={field: value + " "})
                self.assert_refusal(f"X5 input requires {field} to equal {value!r}")

    def test_x5_digest_must_match_even_for_exact_refusal_output(self):
        write_bundle(self.bundle, self.groups, self.cells)
        self.x5_sha = "0" * 64
        self.assert_refusal("X5 input differs from its supplied digest")

    def test_x5_refusal_must_be_the_exact_tool_output(self):
        write_bundle(self.bundle, self.groups, self.cells)
        cases = (b"", REFUSAL_STDOUT[:-1], REFUSAL_STDOUT[:-1] + b"\r\n",
                 REFUSAL_STDOUT[:-1] + b" \n", REFUSAL_STDOUT.replace(b"unavailable", b"available"))
        for raw in cases:
            with self.subTest(raw=raw):
                self.x5.write_bytes(raw)
                self.x5_sha = sha256(raw).hexdigest()
                self.assert_refusal("checked inputs could not be filled")

    def test_x5_requires_regular_file(self):
        write_bundle(self.bundle, self.groups, self.cells)
        target = self.x5.rename(self.root / "target.stdout")
        self.x5.symlink_to(target)
        self.assert_refusal("X5 input must be a regular file")

    def test_x5_rejects_missing_duplicate_or_unknown_boundaries(self):
        write_bundle(self.bundle, self.groups, self.cells)
        for points in (("rails", "rest"), ("rails", "rails", "DC input", "rest"),
                       ("rails", "rest", "other")):
            with self.subTest(points=points):
                self.x5_sha = write_json(self.x5, X5_HEADER | {"boundaries": [
                    {"boundary": point, "answer": {"registered": "active", "packwide": "active"}}
                    for point in points
                ]})
                self.assert_refusal("X5 input requires exactly one answer per boundary")

    def test_x5_rejects_unknown_answer_label(self):
        write_bundle(self.bundle, self.groups, self.cells)
        for label in ("refused", "unresolved"):
            with self.subTest(label=label):
                self.write_x5(("active", label, "mixed"))
                self.assert_refusal("X5 input has an unknown answer label")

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

    def test_table_rejects_repeated_model_rows(self):
        write_bundle(self.bundle, self.groups, self.cells)
        for label in ("Qwen3-1.7B, 4-bit", "Qwen3-14B, 4-bit"):
            with self.subTest(label=label):
                row = next(line for line in self.paper.splitlines(keepends=True)
                           if line.startswith(f"| {label} |"))
                self.replace_source(self.paper.replace(row, row * 2, 1))
                self.assert_refusal("Table 5 repeats a Study 2 row")

    def test_table_sizes_are_the_registered_values_rounded_to_the_printed_decimals(self):
        # Every printed pair is its registered value rounded to nearest at three decimals.
        fill.check_sizes(TABLE_SIZES, REGISTERED_SIZES)
        refuse = re.escape("Table 5 b (GB) or R (GB) cells differ")
        cases = {
            "last digit up": ("1.233", "0.968"),
            "last digit down": ("1.231", "0.968"),
            "truncated, not rounded": ("1.232", "0.969"),
            "fewer decimals but wrong": ("1.3", "0.968"),
            "not a plain decimal": ("1.232 GB", "0.968"),
        }
        for label, pair in cases.items():
            with self.subTest(label=label), self.assertRaisesRegex(fill.Refusal, refuse):
                fill.check_sizes(TABLE_SIZES | {FIT_MODELS[0]: pair}, REGISTERED_SIZES)
        with self.subTest("printed decimals beyond the source"), self.assertRaisesRegex(fill.Refusal, refuse):
            fill.check_sizes({"m": ("1.2320", "0.968")}, {"m": ("1.232", "0.968001536")})
        with self.subTest("tie"), self.assertRaisesRegex(fill.Refusal, refuse):
            fill.check_sizes({"m": ("1.232", "0.968")}, {"m": ("1.2325", "0.968001536")})
        with self.subTest("tie, other neighbour"), self.assertRaisesRegex(fill.Refusal, refuse):
            fill.check_sizes({"m": ("1.233", "0.968")}, {"m": ("1.2325", "0.968001536")})
        with self.subTest("missing model"), self.assertRaisesRegex(fill.Refusal, refuse):
            fill.check_sizes({k: v for k, v in TABLE_SIZES.items() if k != MODELS[0]}, REGISTERED_SIZES)

    def test_table_size_edit_in_the_paper_refuses_through_the_cli(self):
        write_bundle(self.bundle, self.groups, self.cells)
        for model in (FIT_MODELS[0], MODELS[1]):
            for value in TABLE_SIZES[model]:
                bumped = str(Decimal(value) + Decimal("0.001"))
                with self.subTest(model=model, value=value):
                    self.replace_source(self.paper.replace(f"| {value} |", f"| {bumped} |", 1))
                    self.assert_refusal("Table 5 b (GB) or R (GB) cells differ")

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

    def test_compact_answer_count_must_equal_checked_slot(self):
        self.groups, self.cells = world(("Ab", "R", "N1"))
        self.cells["CT[Active or resident][rest]"] = ISSUED["N0"][3]
        write_bundle(self.bundle, self.groups, self.cells)
        self.assert_refusal("answer cell disagrees")

    def test_compact_verdict_word_must_equal_checked_word(self):
        self.groups["rails"]["words"]["Llama-3.3-70B†"] = "time"
        write_bundle(self.bundle, self.groups, self.cells)
        self.assert_refusal("compact verdict cell disagrees")

    def test_compact_missing_verdict_requires_parenthesized_reason(self):
        self.cells["CT[Qwen3-14B][rails]"] = "missing ()"
        write_bundle(self.bundle, self.groups, self.cells)
        self.assert_refusal("compact verdict cell disagrees")

    def test_compact_incomplete_fit_verdict_requires_fit_reason(self):
        self.groups, self.cells = world(("Ab", "R", "F"))
        self.cells["CT[Qwen3-14B][rest]"] = "missing (synthetic fit reason)"
        write_bundle(self.bundle, self.groups, self.cells)
        self.assert_refusal("compact verdict cell disagrees")

    def test_branch_verdict_words_cover_the_heldout_models(self):
        del self.groups["rails"]["words"]["Llama-3.3-70B†"]
        write_bundle(self.bundle, self.groups, self.cells)
        self.assert_refusal("checked verdict words have missing or extra models")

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

    def test_slots_digest_must_match_even_when_decoded_slots_are_unchanged(self):
        write_bundle(self.bundle, self.groups, self.cells)
        path = self.bundle / "slots.json"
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
