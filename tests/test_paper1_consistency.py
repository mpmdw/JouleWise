"""Synthetic Markdown only. The public draft's open editorial work is a separate run."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import textwrap
import unittest
from unittest import mock

from docs.paper.paper1 import build_fill_index
from scripts import paper1_consistency as checker
from tests.git_fixture import init_git_fixture


def md(text):
    return textwrap.dedent(text).lstrip("\n")


class ProseTests(unittest.TestCase):
    def test_reference_targets_include_supplements_captions_and_nested_sections(self):
        paper = md("""
            ## 1. Introduction
            See Tables 1–3, Figure S1, Sections 2.1 and 2.2 and §2.
            Compare Appendix B.1. The registration's §74 and §75 are external.
            See [Table S1](supplements/tables.md#table-s1).

            ## 2. Results
            ### 2.1 First
            *Table 1. First estimate.*
            **Table 2.** Another display.
            ### 2.2 Second

            Table 3. Another display.

            ## Appendix A. Terms
            ## Appendix B. Supporting information
            ### B.1 Worked example
            <!-- Table 77 is a future table. -->
            \x60\x60\x60md
            Table 99 is an example citation.
            \x60\x60\x60
        """)
        supplement = md("""
            ## S1. Supplementary tables
            ### Table S1. Fixture
            ![Figure S1. Supplementary schematic.](figure.svg)
        """)
        self.assertEqual(list(checker.prose_findings({"paper1.md": paper, "supplements/tables.md": supplement})), [])

    def test_missing_tables_sections_figures_and_range_member(self):
        paper = md("""
            ## 1. Introduction
            See Tables 1–3, Figure 8, §2.1 and Section 2.2.
            {{FILL: FUTURE | Table 2. Planned display.}}

            ## 2. Results
            *Table 1. Display.*
            *Table 3. Display.*
        """)
        findings = list(checker.prose_findings({"paper1.md": paper}))
        self.assertCountEqual(
            [f.message for f in findings if f.code == "unresolved-reference"],
            ["Figure 8 has no manuscript target",
             "Section 2.1 has no manuscript target", "Section 2.2 has no manuscript target"],
        )
        self.assertEqual([f.message for f in findings if f.code == "pending-target"],
                         ["Table 2 is pending (FILL marker FUTURE)"])
        self.assertFalse([f for f in findings if f.code == "caption-order"])

    def test_local_references_survive_abbreviations_wrapping_and_numeric_lists(self):
        paper = md("""
            ## 1. Introduction
            See Fig. 7, §12 of the manuscript, and Table 2, 16.
            The pending result is shown in
            Table 15. It has not been rendered.
            *Table 2. Existing display.*
            See Table [P1-FUTURE].
            See the §9 entries for this manuscript's notes.
        """)
        findings = list(checker.prose_findings({"paper1.md": paper}))
        self.assertCountEqual([f.message for f in findings if f.level == "error"], [
            "Figure 7 has no manuscript target", "Section 12 has no manuscript target",
            "Table 16 has no manuscript target", "Table 15 has no manuscript target",
            "Section 9 has no manuscript target",
        ])
        self.assertEqual([f.message for f in findings if f.code == "pending-target"],
                         ["Table [P1-FUTURE] is pending (a FILL placeholder)"])

    def test_registration_provisions_and_figure_panels_are_not_dangling(self):
        paper = md("""
            ## 1. Introduction
            Drawn in Fig. 1b, Figure 1A and Figures 1a–c.
            The repair (§17-R3) and §17-R1 to R12 are on the record.
            The replication's other §17 entries are elsewhere.
            | See Registration §17 item 5 and §15 | Registered scope |
            | The defaults of the §17 entries (RL-6) | Ruling |
            | The replication registration's release procedure, as its §17 entries amend it |

            ![Figure 1. The fixture's panels.](fixture.svg)

            *Figure 1. Caption for the same display.*
        """)
        self.assertEqual(list(checker.prose_findings({"paper1.md": paper})), [])

    def test_number_sequences_distinguish_duplicates_gaps_and_order(self):
        paper = md("""
            ## 1. Introduction
            *Table 4. Later number first.*
            *Table 1. Earlier number second.*
            *Table 1. A different display with the same number.*
            *Table M1. Separate numbering series.*
            *Table V1. Separate numbering series.*
            *Table 4a. A letter-suffixed table.*
            ## 1. Second heading with the same number
            ![Figure 1. First display.](first.svg)
            *Figure 1. Caption for the first display.*
            ![Figure 1. A second display.](second.svg)
            *Figure 1. Caption for the second display.*
        """)
        findings = list(checker.prose_findings({"paper1.md": paper}))
        self.assertCountEqual([(f.code, f.level, f.line) for f in findings], [
            ("caption-duplicate", "error", 4),
            ("caption-duplicate", "error", 11),
            ("section-duplicate", "error", 8),
            ("caption-order", "warning", 2),
            ("caption-order", "warning", 3),
        ])

    def test_non_evidence_sections_still_check_references_and_wording(self):
        paper = md("""
            ## Abstract
            The value is 2.15 J.
            ## 1. Results
            ## References
            See Table 15.
            ## Appendix A. Synthetic examples
            This always returns 2.15 J. See §9.
        """)
        findings = list(checker.prose_findings({"paper1.md": paper}))
        self.assertCountEqual([(f.code, f.line) for f in findings], [
            ("unresolved-reference", 5), ("unresolved-reference", 7),
            ("overclaim", 7), ("summary-number", 2),
        ])
        self.assertNotIn("2.15", next(f.message for f in findings if f.code == "summary-number"))

    def test_typed_pending_markers_are_reported_outside_comments(self):
        line = 'On a second configuration of ⟨HOST: "one" | "another", per a comparison⟩, we collected runs.'
        paper = md(f"""
            ## 1. Outlook
            {line}
            It was read on ⟨date⟩ and ⟨lowercase: slot⟩.
            <!-- ⟨HOST: "one" | "another"⟩ in a source note is not printed. -->
        """)
        findings = list(checker.prose_findings({"paper1.md": paper}))
        self.assertEqual([(f.level, f.code, f.line, f.column) for f in findings],
                         [("warning", "pending-marker", 2, line.index("⟨") + 1)])
        self.assertIn("HOST", findings[0].message)

    def test_numbers_match_table_header_units_and_exclude_other_summaries(self):
        paper = md("""
            ## Abstract
            Table 1 gives 12.50 J, 1.50 × 10⁻³ J/token and 4 J.
            The value is 7.0 J, the limit is 8 W and there were 3,000 requests.
            The abstract uses 777 items and cites [99] and fixture-2026-12-04.md.
            ### Context
            An additional value is .25 s.
            ## 1. Introduction
            The introduction repeats 777 items and 12.5 J.
            ## 2. Results
            | Energy (J) | Energy per token (J/token) | Descriptive contrast (J) |
            | --- | --- | --- |
            | 12.50 | 1.50e-3 | 4 |
            *Table 1. Fixture.*
            An unrelated row has 7.00 J, 8 J and 3000 requests.
            ## 3. Conclusion
            The conclusion reports 4 J.
            ## References
            Source 777 items.
        """)
        findings = list(checker.prose_findings({"paper1.md": paper, "supplement.md": "The duration is 0.25 s."},
                                              redact_numbers=False))
        warnings = [f for f in findings if f.code == "summary-number"]
        self.assertEqual(
            [(f.line, f.message.split(" has ")[0]) for f in warnings],
            [(3, "7.0 j"), (3, "8 w"), (4, "777"), (8, "777"), (8, "12.5 j")],
        )

    def test_numbers_link_to_the_table_named_in_their_sentence(self):
        paper = md("""
            ## Abstract
            Table 1 gives 2 J. Table 2 gives 2 J. Table 2 also gives 3 J.
            ## 1. Results
            *Table 1. First result.*

            | Energy (J) |
            | --- |
            | 2 |

            *Table 2. Second result.*

            | Energy (J) |
            | --- |
            | 3 |
        """)
        findings = list(checker.prose_findings({"paper1.md": paper}))
        self.assertEqual([(f.code, f.column) for f in findings], [("summary-number", 34)])

    def test_editorial_warnings_roster_unit_boundaries_and_wording(self):
        paper = md("""
            ## Abstract
            Four held-out models were used, including Qwen3-9B.
            The result proves the trend and always repeats.
            ## 1. Results
            | Role | Model |
            | --- | --- |
            | fit | Qwen3-8B, 4-bit |
            | held out, dense | Qwen3-8B, 8-bit |
            | held out, MoE | Qwen3-30B-A3B, 4-bit |

            Two held-out models: Qwen3-8B at 8 bits and Qwen3-30B-A3B.
            One held-out model, Qwen3-8B, is discussed here.
            The held-out checkpoints include Qwen3-8B at 3 bits.
            The boundaries are rails, DC input and adapter rest.
            | Term | Rails | DC in | Rest |
            | --- | --- | --- | --- |
            | Energy per token (ms) | 9 | 9 | 9 |
            | Dominance ratio (J) | 3 | 3 | 3 |
            | R (GB) | 2 | 2 | 2 |

            <!-- Always is allowed in an editorial note. -->
        """)
        findings = list(checker.prose_findings({"paper1.md": paper}))
        self.assertTrue(all(f.level == "warning" for f in findings))
        self.assertEqual(
            [(f.code, f.line) for f in findings if f.code != "summary-number"],
            [("overclaim", 3), ("overclaim", 3), ("print-unit", 17), ("print-unit", 18),
             ("boundary-labels", 14), ("boundary-labels", 15), ("model-count", 2),
             ("model-name", 2), ("model-name", 13), ("summary-model", 2)],
        )

    def test_provenance_checks_ruling_headings_line_spans_and_git_syntax(self):
        paper = md("""
            Text references RL-1, RL-2a, RL‑99, and RLD:2–4.
            <!-- RLD:4–6 and RL-77. -->
            [ruling](RESEARCH-LEAD-DECISIONS.md#L2-L50).
            commit \x6023456ab\x60; [pin](https://github.com/mpmdw/JouleWise/blob/34567ab/docs/test.md).
            at 45678ab; \x6056789ab:docs/test.md\x60; commit 67890ab is missing.
            SHA-256 \x60abcdef123\x60; session (activation 88c501e5); Qwen3-8B at revision 7a123b9…
            output digest (\x60c06ee7c8…\x60). [upstream](https://example.test/blob/d5a0b4a/paper.md).
            See RLs 1 and 237, commit hash \x60deadbee1\x60 and https://github.com/mpmdw/JouleWise/pull/9/commits/badbee2
        """)
        ruling = "# Fixture\n\n# RL-1. First\n## **RL-2a. Amend**\nRefers to RL-99.\n"
        checked_shas = []

        def is_commit(sha):
            checked_shas.append(sha)
            return sha not in {"67890ab", "deadbee1", "badbee2"}

        findings = list(checker.citation_findings({"paper1.md": paper}, ruling, is_commit))
        self.assertEqual(checked_shas, ["23456ab", "34567ab", "45678ab", "56789ab", "67890ab", "deadbee1", "badbee2"])
        self.assertCountEqual(
            [(f.code, f.line) for f in findings],
            [("ruling-id", 1), ("ruling-id", 2), ("ruling-line", 2), ("ruling-line", 3), ("commit-sha", 5),
             ("ruling-id", 8), ("commit-sha", 8), ("commit-sha", 8)],
        )


S10_PAPER = md("""
    ## 6. Results

    | Model | Phase | Mean energy (J) | Interval (J) |
    |---|---|---|---|
    | Qwen3-1.7B | decode | 10.00 | [9.00, 11.00] |
    | Qwen3-1.7B | prefill (2,048) | 20.00 | [19.00, 21.00] |
    | Qwen3-8B | decode | 40.00 | [39.00, 41.00] |
    | Qwen3-8B | prefill (2,048) | 50.00 | [49.00, 51.00] |

    *Table 2. Synthetic phase energies.*

    | Model | Phase | Floor gate (J) |
    |---|---|---|
    | Qwen3-1.7B | decode | 1.00 |
    | Qwen3-1.7B | prefill (2,048) | 2.00 |
    | Qwen3-8B | decode | 2.00 |
    | Qwen3-8B | prefill (2,048) | 4.00 |

    *Table 3. Synthetic floors.*

    | Contrast (8B − 1.7B) | d̄ (J) |
    |---|---|
    | decode | 30.00 |
    | prefill (2,048) | 30.00 |

    *Table 5. Synthetic contrasts.*

    | Model | Phase | Rails' share |
    |---|---|---|
    | Qwen3-1.7B | decode | 0.50 |
    | Qwen3-1.7B | prefill (2,048) | 0.50 |
    | Qwen3-8B | decode | 0.50 |
    | Qwen3-8B | prefill (2,048) | 0.50 |
    <!-- a comment between a table and its caption is masked -->

    *Table 18. Synthetic shares.*

    ## Appendix H. Supplement

    **ALPHA (Qwen3-1.7B).**

    | Quantity | Primary | Between-session summary (n sessions): mean, standard deviation |
    |---|---|---|
    | Mean energy, decode (J) | 10.00 | 4 sessions: 10.00, 0.010 |
    | Mean energy, prefill (2,048) (J) | 20.00 | 4 sessions: 20.00, 0.020 |
    | Whole-machine energy per phase, decode (J) | 20.00 | 4 sessions: 20.01, 0.010 |
    | Whole-machine energy per phase, prefill (2,048) (J) | 40.00 | 4 sessions: 40.01, 0.010 |

    **BETA (Qwen3-8B).**

    | Quantity | Primary | Between-session summary (n sessions): mean, standard deviation |
    |---|---|---|
    | Mean energy, decode (J) | 40.00 | 4 sessions: 40.00, 0.040 |
    | Mean energy, prefill (2,048) (J) | 50.00 | 4 sessions: 50.00, 0.100 |
    | Whole-machine energy per phase, decode (J) | 80.00 | 4 sessions: 80.01, 0.010 |
    | Whole-machine energy per phase, prefill (2,048) (J) | 100.00 | 4 sessions: 100.01, 0.010 |

    **GAMMA (contrast, Qwen3-8B − Qwen3-1.7B).**

    | Quantity | Primary | Between-session summary (n sessions): mean, standard deviation |
    |---|---|---|
    | d̄, decode (J) | 30.00 | 4 sessions: 30.00, 0.300 |
    | d̄, prefill (2,048) (J) | 30.00 | 4 sessions: 30.00, 0.600 |

    *Table 6. Synthetic sessions.*

    | Model | Phase | h (J) | B (J) |
    |---|---|---|---|
    | Qwen3-1.7B | decode | 0.10 | 2.00 |
    | Qwen3-1.7B | prefill (2,048) | 0.20 | 3.00 |
    | Qwen3-8B | decode | 0.40 | 4.00 |
    | Qwen3-8B | prefill (2,048) | 0.50 | 6.00 |

    *Table S5. Synthetic interval components.*

    | Quantity | Formula and operands | Values | Quoted as |
    |---|---|---|---|
    | Interval half-width over the mean | (upper − lower) ÷ 2 ÷ m, Table 2 | 10%, 5.0%, 2.5%, 2.0% | ±2.0% to ±10% |
    | Recorded bounds over statistical half-width | B ÷ h, Table S5 | 20.0, 15.0, 10.0, 12.0 | 10 to 20 times |
    | Detection floor over the mean | floor gate ÷ m, Tables 3 and 2 | 10%, 10%, 5.0%, 8.0% | 5% to 10% |
    | Between-session standard deviation of a contrast over its mean | Table 6, four sessions: 0.300 ÷ 30.00, 0.600 ÷ 30.00 (computed and compared) | 1.0% (decode), 2.0% (prefill) | 1.0% and 2.0% |
    | Between-session standard deviation of a phase energy over its mean | Table 6, four sessions (single-source) | 0.10%, 0.10%, 0.10%, 0.20% | "under 0.3%", with the label |
    | Contrast over its floor gate | d̄ ÷ the larger floor gate of its two sides, Tables 5 and 3 | 15.0 (decode), 7.50 (prefill) | 15.0 and 7.50 times |
    | Rails over DC input, gross, per phase, primary block | m ÷ whole-machine energy, Tables 2 and 6 | 0.50, 0.50, 0.50, 0.50 | Table 18 only |

    *Table S10. Synthetic derived figures.*
""")


class SectionAnchorTests(unittest.TestCase):
    PAPER = """
        ## 6. Results
        ### 6.8 Replication

        ## Appendix E. Timeline
        ### E.0 Changes to this manuscript after the primary release
        On 1 December a new Section 6.9 was added.

        ## Appendix H. Part 1 in full
        ### H.9 What Part 1 establishes
        %s
        Six statements.
    """

    def found(self, anchor, extra=""):
        paper = md(self.PAPER % anchor + extra)
        return [(f.level, f.code, f.line) for f in checker.prose_findings({"paper1.md": paper})]

    def test_builder_anchor_is_the_section_target(self):
        found = self.found('<a id="paper-section-6.9"></a>')
        self.assertNotIn("unresolved-reference", [code for _, code, _ in found])
        self.assertEqual([f for f in found if f[2] == 10], [])  # the anchor itself is in sequence after 6.8

    def test_without_the_anchor_the_reference_is_unresolved(self):
        self.assertIn(("error", "unresolved-reference", 6), self.found(""))

    def test_a_heading_with_the_anchored_number_is_a_duplicate(self):
        found = self.found('<a id="paper-section-6.9"></a>', "\n### 6.9 N1\n")
        self.assertIn("section-duplicate", [code for _, code, _ in found])

    def test_only_an_empty_section_anchor_counts(self):
        found = self.found('<a id="paper-table-6.9"></a>')
        self.assertIn(("error", "unresolved-reference", 6), found)


class TableS10Tests(unittest.TestCase):
    def findings(self, paper):
        return [(f.code, f.message) for f in checker.table_s10_findings("paper1.md", paper)]

    def test_rows_recompute_from_the_tables_they_name(self):
        self.assertEqual(self.findings(S10_PAPER), [])
        self.assertEqual(self.findings(S10_PAPER.replace("*Table S10.", "*Table S11.")), [])

    def test_each_mismatch_is_an_error_on_its_row(self):
        cases = {
            "| 10%, 5.0%, 2.5%, 2.0% |": ("| 10%, 5.0%, 2.6%, 2.0% |", "Interval half-width over the mean", "Values"),
            "| Qwen3-8B | prefill (2,048) | 0.50 | 6.00 |": (
                "| Qwen3-8B | prefill (2,048) | 0.50 | 6.10 |", "Recorded bounds", "Values"),
            "| ±2.0% to ±10% |": ("| ±2.0% to ±11% |", "Interval half-width over the mean", "quoted range"),
            "0.300 ÷ 30.00, 0.600": ("0.310 ÷ 30.00, 0.600", "contrast over its mean", "operands it prints"),
            "| 30.00 | 4 sessions: 30.00, 0.600 |": (
                "| 30.00 | 4 sessions: 30.00, 0.700 |", "contrast over its mean", "Values"),
            "4 sessions: 50.00, 0.100": ("4 sessions: 50.00, 0.110", "phase energy over its mean", "Values"),
            '"under 0.3%"': ('"under 0.2%"', "phase energy over its mean", "not under"),
            "| 15.0 and 7.50 times |": ("| 15.0 and 7.40 times |", "Contrast over its floor gate", "quoted values"),
            "| Qwen3-8B | prefill (2,048) | 0.50 |\n": (
                "| Qwen3-8B | prefill (2,048) | 0.51 |\n", "Rails over DC input", "Table 18"),
            "| Whole-machine energy per phase, decode (J) | 80.00 |": (
                "| Whole-machine energy per phase, decode (J) | 81.00 |", "Rails over DC input", "Values"),
        }
        for old, (new, row, words) in cases.items():
            with self.subTest(old=old):
                self.assertEqual(S10_PAPER.count(old), 1)
                found = self.findings(S10_PAPER.replace(old, new))
                self.assertEqual(len(found), 1, found)
                self.assertEqual(found[0][0], "table-s10")
                self.assertIn(row, found[0][1])
                self.assertIn(words, found[0][1])

    def test_unknown_rows_and_missing_operand_tables_fail(self):
        unknown = S10_PAPER.replace("| Contrast over its floor gate |", "| Contrast over its gate |")
        self.assertEqual([code for code, _ in self.findings(unknown)], ["table-s10"])
        self.assertIn("no recompute recipe", self.findings(unknown)[0][1])
        missing = S10_PAPER.replace("*Table S5. Synthetic interval components.*", "Interval components.")
        found = self.findings(missing)
        self.assertEqual(len(found), 1)
        self.assertIn("Table S5 is missing", found[0][1])


N1_FORM = ("A phase-edge check (N1: a 1 s pause) was registered on 4 December 2026 and had not been run when this "
           "paper was printed. The N1 check was added on 4 December 2026. N1 was registered before any N1 run.")
N1_PAPER = f"""## 9. Limitations

**Pulse-to-inference transfer is untested.** The bound comes from pulses. It could be too narrow.
{N1_FORM}
<!-- a comment that names N1 is not printed -->

## Appendix K

| Threat | What it cannot test |
|---|---|
| **Rail gain** | The gain. |
| **Pulse-to-inference transfer** (rails) | Whether inference edges behave like pulse edges. {N1_FORM} The coverage was not established. |
"""


class N1FormTests(unittest.TestCase):
    def findings(self, paper):
        return [(f.code, f.line, f.message) for f in checker.n1_form_findings("paper1.md", paper)]

    def test_the_same_n1_sentences_in_section_9_and_table_14_pass(self):
        self.assertEqual(self.findings(N1_PAPER), [])
        self.assertEqual(self.findings(N1_PAPER.replace("| **Pulse-to-inference transfer** (rails)", "| **Other**")), [])

    def test_a_different_form_or_a_stale_cell_is_an_error_on_the_row(self):
        row = N1_PAPER.splitlines().index(next(l for l in N1_PAPER.splitlines() if l.startswith("| **Pulse-to"))) + 1
        changed = {
            "form in the cell": N1_PAPER.replace(
                "edges. A phase-edge check (N1: a 1 s pause) was registered on 4 December 2026 and had not been run",
                "edges. A phase-edge check (N1: a 1 s pause) was designed but not run for this print and had not been run"),
            "stale cell": N1_PAPER.replace(
                f"edges. {N1_FORM}", "edges. The inserted-gap experiment was not run."),
            "label dropped in Section 9": N1_PAPER.replace(
                f"narrow.\n{N1_FORM}", "narrow.\n" + N1_FORM.replace(" N1 was registered before any N1 run.", "")),
        }
        for case, paper in changed.items():
            with self.subTest(case=case):
                self.assertNotEqual(paper, N1_PAPER)
                found = self.findings(paper)
                self.assertEqual([(code, line) for code, line, _ in found], [("n1-form", row)], found)


class FillTests(unittest.TestCase):
    def test_generated_index_covers_variants_supplements_and_repeated_sites(self):
        names = build_fill_index.input_names(
            ["DRAFT_NOTES.md", "variants/README.md", "variants/tierX_fixture.md",
             "supplements/README.md", "supplements/table.md", "supplement-method.md"]
        )
        self.assertEqual(names, ["paper1.md", "supplement-method.md", "supplements/table.md",
                                 "variants/tierX_fixture.md"])
        documents = {
            "paper1.md": "{{FILL: SHARED | Short}}\n{{FILL: SHARED | Long description}}\n",
            "supplements/table.md": "| {{FILL: SUP \\| Cell}} |\n",
            "variants/tierX_fixture.md": "<!-- {{FILL: HIST | Older branch}} -->\n{{FILL: <id> | example}}",
        }
        generated, counts = build_fill_index.render_index(documents, "")
        self.assertEqual(counts, (4, 2, 3, 3))
        self.assertIn("paper1.md:1, paper1.md:2", generated)
        self.assertIn("| \x60SUP\x60 | Cell |", generated)
        self.assertEqual(checker.index_findings(documents, generated, generated), [])
        self.assertEqual(
            [f.code for f in checker.index_findings(documents, generated.replace("paper1.md:2", "paper1.md:3"),
                                                   generated)], ["fill-stale"],
        )
        stale = generated.replace("| \x60SUP\x60", "| \x60ORPHAN\x60")
        stale += "\n| \x60HIST\x60 | duplicate |\n"
        self.assertCountEqual(
            [(f.code, f.file) for f in checker.index_findings(documents, stale, generated)],
            [("fill-missing", "supplements/table.md"), ("fill-orphan", "fill_index.md"),
             ("fill-duplicate", "fill_index.md")],
        )

    def test_malformed_fill_is_a_hard_error(self):
        documents = {"paper1.md": "{{FILL: TRUNCATED}}\n{{ FILL: A | spaced }}\n{{fill: B | lower}}"}
        generated, _ = build_fill_index.render_index(documents, "")
        findings = checker.index_findings(documents, generated, generated)
        self.assertEqual([(f.level, f.code, f.line) for f in findings],
                         [("error", "fill-malformed", i) for i in (1, 2, 3)])


class CliTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        init_git_fixture(self.root, "-q")
        self.write(checker.RULINGS, "# RL-1. Fixture ruling\n")
        self.pin = self.commit("Pin synthetic rulings")
        self.write(checker.PIN_FILE, self.pin + "\n")
        self.write(build_fill_index.REGISTRY, "")
        self.generator = Path(build_fill_index.__file__).read_text(encoding="utf-8")
        self.write(checker.GENERATOR, self.generator)

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
             "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args], cwd=self.root,
            capture_output=True, text=True, check=True,
        ).stdout.strip()

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def paper(self, text):
        self.write(checker.PAPER / checker.MANUSCRIPT, text)
        generated, _ = build_fill_index.render_index({"paper1.md": text}, "")
        self.write(checker.PAPER / checker.INDEX, generated)
        return generated

    def audit(self, *args):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as summary:
            rc = checker.main(["--root", str(self.root), "--json", *args])
        return rc, json.loads(out.getvalue()), summary.getvalue()

    def test_revision_and_worktree_stay_at_pin_after_a_later_ruling_is_committed(self):
        paper = f"## Abstract\nA conclusion always holds.\n## 1. Body\nRL-1 at commit {self.pin[:9]}.\n"
        generated = self.paper(paper + "RL-99, RLD:2 and RL-100.\n")
        self.write(checker.RULINGS, "# RL-1. Fixture ruling\n## RL-99. Later ruling\n")
        committed = self.commit("Add a later ruling and cite it in the fixture")
        self.git("update-ref", checker.RULINGS_REF, committed)
        stdout = subprocess.run(
            [sys.executable, "-B", str(checker.ROOT / checker.GENERATOR), "--stdout"],
            cwd=self.root, capture_output=True, text=True, check=True,
        ).stdout
        self.assertEqual(stdout, generated)

        for rev_args in (["--revision", "HEAD"], []):
            with self.subTest(mode=rev_args):
                rc, report, summary = self.audit(*rev_args)
                self.assertEqual((rc, report["errors"], report["warnings"]), (1, 3, 1))
                self.assertEqual(report["revision"], committed if rev_args else None)
                self.assertEqual(report["rulings_pin"], self.pin)
                self.assertIn("3 error(s), 1 warning(s)", summary)
                codes = [f["code"] for f in report["findings"] if f["level"] == "error"]
                self.assertEqual(codes, ["ruling-after-pin", "ruling-line", "ruling-id"])
                self.assertIn(committed, report["findings"][0]["message"])

        with redirect_stdout(StringIO()):
            self.assertEqual(checker.main(["--root", str(self.root), "--refresh-rulings-pin"]), 0)
        rc, report, _ = self.audit()
        self.assertEqual((rc, report["errors"], report["rulings_pin"]), (1, 1, committed))
        self.assertEqual(report["findings"][0]["code"], "ruling-id")

    def test_refresh_rejects_rewrites_and_divergent_history(self):
        self.write(checker.RULINGS, "# RL-1. Rewritten ruling\n")
        self.git("update-ref", checker.RULINGS_REF, self.commit("Rewrite the old ruling"))
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(checker.main(["--root", str(self.root), "--refresh-rulings-pin"]), 1)
        self.assertIn("rewrites text", output.getvalue())
        self.git("checkout", "--orphan", "unrelated")
        self.git("update-ref", checker.RULINGS_REF, self.commit("Independent audit history"))
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(checker.main(["--root", str(self.root), "--refresh-rulings-pin"]), 1)
        self.assertIn("does not descend", output.getvalue())
        self.assertEqual((self.root / checker.PIN_FILE).read_text(), self.pin + "\n")

    def test_revision_with_a_different_generator_still_checks_ids(self):
        self.paper("## 1. Results\n{{FILL: ONE | Description}}.\n")
        self.write(checker.GENERATOR, "raise RuntimeError('Do not execute arbitrary revision code')\n")
        index = self.root / checker.PAPER / checker.INDEX
        self.write(checker.PAPER / checker.INDEX, index.read_text().replace("Description", "Old wording"))
        revision = self.commit("Independent generator and index wording")
        rc, report, _ = self.audit("--revision", revision)
        self.assertEqual((rc, report["errors"], report["warnings"]), (0, 0, 1))
        self.assertEqual(report["findings"][0]["code"], "fill-generator-revision")

        self.write(checker.PAPER / checker.INDEX, index.read_text().replace("ONE", "OTHER"))
        missing = self.commit("Stale marker IDs")
        rc, report, _ = self.audit("--revision", missing)
        self.assertEqual((rc, report["errors"], report["warnings"]), (1, 2, 1))
        self.assertEqual({f["code"] for f in report["findings"]},
                         {"fill-generator-revision", "fill-missing", "fill-orphan"})

    def test_only_tables_a_fetched_open_pr_adds_can_satisfy_pending_refs(self):
        self.paper("## 1. Body\n*Table 1. Previously present.*\n")
        base = self.commit("Paper on main")
        self.git("update-ref", "refs/remotes/origin/main", base)
        self.paper("## 1. Body\n*Table 1. Previously present.*\n*Table 2. Added by the PR.*\n")
        self.git("update-ref", "refs/pull/77/head", self.commit("Paper PR with a new table"))
        self.paper("## 1. Body\nSee Tables 1, 2 and 3.\n")
        rc, report, _ = self.audit("--pending-table-pr", "77")
        self.assertEqual((rc, report["errors"], report["warnings"]), (1, 2, 1))
        self.assertEqual([f["message"] for f in report["findings"]], [
            "Table 1 has no manuscript target", "Table 3 has no manuscript target", "Table 2 is pending (PR #77)",
        ])

    def test_commit_citations_share_one_git_lookup_and_fall_back_when_it_fails(self):
        for number in (4827, 11742):  # The object IDs of these two blobs both start with 51d2738.
            self.write(f"{number}.txt", f"{number}\n")
        blob, replaced = (self.git("hash-object", "-w", f"{number}.txt") for number in (4827, 11742))
        self.assertEqual((blob[:7], replaced[:7]), ("51d2738", "51d2738"))
        # Honoring this replacement would make the second blob look like a commit.
        self.git("update-ref", f"refs/replace/{replaced}", self.pin)
        self.git("tag", "-am", "Annotated", "v1", self.pin)
        tag, tree = self.git("rev-parse", "v1"), self.git("rev-parse", self.pin + "^{tree}")
        good = [self.pin, self.pin[:9], self.pin[:7].upper()]
        bad = [blob, "51d2738", "0" * 39 + "1", "deadbee1", tree, tag, replaced, "DEADBEE1", "deadbee1"]
        documents = {
            "paper1.md": "## 1. Body\n" + "".join(f"See commit {sha}.\n" for sha in [*bad, *good]),
            "supplements/a.md": f"## S1. Extra\ncommit deadbee3, commit {good[0]}, commit 51d2738\n"
                                "{{FILL: ONE | at commit deadbee2}}\n",
        }
        for name, text in documents.items():
            self.write(checker.PAPER / name, text)
        index, _ = build_fill_index.render_index(documents, "")
        self.write(checker.PAPER / checker.INDEX, index)
        index_line = next(i for i, line in enumerate(index.splitlines(), 1) if "deadbee2" in line)
        expected = [
            ("fill_index.md", index_line, "deadbee2"),
            *(("paper1.md", i, sha) for i, sha in enumerate(bad, 2)),
            *(("supplements/a.md", line, sha) for line, sha in ((2, "deadbee3"), (2, "51d2738"), (3, "deadbee2"))),
        ]
        unique = len({sha.lower() for _, _, sha in expected} | {sha.lower() for sha in good})

        real_git = checker.git
        batch_results = {
            "answered": lambda result: result,
            "failed": lambda result: subprocess.CompletedProcess(result.args, 128, result.stdout),
            "cut short": lambda result: subprocess.CompletedProcess(result.args, 0, result.stdout[:40]),
        }
        for case, change in batch_results.items():
            calls = []

            def git(root, *args, **options):
                result = real_git(root, *args, **options)
                if args[0] != "cat-file" or args[1] == "blob":
                    return result
                calls.append(args[1])
                return change(result) if args[1].startswith("--batch-check") else result

            with self.subTest(batch=case), mock.patch.object(checker, "git", git):
                rc, report, _ = self.audit()
                self.assertEqual(rc, 1)
                self.assertEqual(
                    [(f["code"], f["file"], f["line"], f["message"]) for f in report["findings"]],
                    [("commit-sha", file, line, f"{sha} does not uniquely resolve to a repository commit")
                     for file, line, sha in expected])
                self.assertEqual(calls, ["--batch-check=%(objecttype)"] + ["-t"] * (0 if case == "answered" else unique))


if __name__ == "__main__":
    unittest.main()
