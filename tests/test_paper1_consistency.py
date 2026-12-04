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
from unittest.mock import patch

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
            ["Table 2 has no manuscript target", "Figure 8 has no manuscript target",
             "Section 2.1 has no manuscript target", "Section 2.2 has no manuscript target"],
        )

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
        findings = list(checker.prose_findings({"paper1.md": paper, "supplement.md": "The duration is 0.25 s."}))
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
            Text references RL-1, RL-2a, RL-99, and RLD:2–4.
            <!-- RLD:4–6 and RL-77. -->
            [ruling](RESEARCH-LEAD-DECISIONS.md#L2-L50).
            commit \x6023456ab\x60; [pin](https://github.com/mpmdw/JouleWise/blob/34567ab/docs/test.md).
            at 45678ab; \x6056789ab:docs/test.md\x60; commit 67890ab is missing.
            SHA-256 \x60abcdef123\x60; session (activation 88c501e5); Qwen3-8B at revision 7a123b9…
            output digest (\x60c06ee7c8…\x60). [upstream](https://example.test/blob/d5a0b4a/paper.md).
        """)
        ruling = "# Fixture\n\n## RL-1. First\n## **RL-2a. Amend**\nRefers to RL-99.\n"
        checked_shas = []

        def is_commit(sha):
            checked_shas.append(sha)
            return sha != "67890ab"

        findings = list(checker.citation_findings({"paper1.md": paper}, ruling, is_commit))
        self.assertEqual(checked_shas, ["23456ab", "34567ab", "45678ab", "56789ab", "67890ab"])
        self.assertCountEqual(
            [(f.code, f.line) for f in findings],
            [("ruling-id", 1), ("ruling-id", 2), ("ruling-line", 2), ("ruling-line", 3), ("commit-sha", 5)],
        )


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
        documents = {"paper1.md": "{{FILL: TRUNCATED}}"}
        generated, _ = build_fill_index.render_index(documents, "")
        findings = checker.index_findings(documents, generated, generated)
        self.assertEqual([(f.level, f.code) for f in findings], [("error", "fill-malformed")])


class CliTests(unittest.TestCase):
    def test_revision_worktree_pin_and_exit_contract(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)

            def write(path, text):
                file = root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text, encoding="utf-8")

            def git(*args):
                return subprocess.run(
                    ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                     "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args], cwd=root,
                    capture_output=True, text=True, check=True,
                ).stdout.strip()

            init_git_fixture(root, "-q")
            write(checker.RULINGS, "## RL-1. Fixture ruling\n")
            git("add", "--all")
            git("commit", "-qm", "Pin synthetic rulings")
            pin = git("rev-parse", "HEAD")

            paper = f"## Abstract\nA conclusion always holds.\n## 1. Body\nRL-1 at commit {pin[:9]}.\n"
            write(checker.PAPER / checker.MANUSCRIPT, paper)
            write(build_fill_index.REGISTRY, "")
            generated, _ = build_fill_index.render_index({"paper1.md": paper}, "")
            write(checker.PAPER / checker.INDEX, generated)
            stdout = subprocess.run(
                [sys.executable, "-B", str(checker.ROOT / checker.PAPER / "build_fill_index.py"), "--stdout"],
                cwd=root, capture_output=True, text=True, check=True,
            ).stdout
            self.assertEqual(stdout, generated)
            git("add", "--all")
            git("commit", "-qm", "Add the fixture")
            committed = git("rev-parse", "HEAD")
            write(checker.RULINGS, "## RL-99. A later mutable ruling\n")
            write(checker.PAPER / checker.MANUSCRIPT, paper + "RL-99, RLD:2 and Figure 99.\n")

            for rev_args, expected_rc, expected_errors in ((["--revision", "HEAD"], 0, 0), ([], 1, 3)):
                with (
                    patch.object(checker, "RULINGS_PIN", pin),
                    redirect_stdout(StringIO()) as json_out,
                    redirect_stderr(StringIO()) as summary,
                ):
                    rc = checker.main(["--root", directory, "--json", *rev_args])
                report = json.loads(json_out.getvalue())
                self.assertEqual(rc, expected_rc)
                self.assertEqual(report["revision"], committed if rev_args else None)
                self.assertEqual(report["rulings_pin"], pin)
                self.assertEqual(report["errors"], expected_errors)
                self.assertEqual(report["warnings"], 1)
                self.assertIn(f"{expected_errors} error(s), 1 warning(s)", summary.getvalue())


if __name__ == "__main__":
    unittest.main()
