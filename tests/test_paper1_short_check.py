"""Exercise the short-paper checker on synthetic manuscripts and ledgers."""

from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import paper1_short_check as check


SOURCE_LINE = "The published comparison gives 46.63 J at the rails."
SOURCE = f"# Results\n\n{SOURCE_LINE}\n"
SENTENCE = "The gap was 46.63 J."
ROW = ("w1-001", "46.63", SENTENCE, "copy", "full.md", "Results", SOURCE_LINE, "")
COPY_MARKER = ("FILL-1", "verdict", "registered-fill", "supported / unclear", "")
PICK_ROWS = [
    ("RULE-2", "short form", "branch-a", "short paragraph", "when first branch selected"),
    ("RULE-2", "long form", "branch-b", "long paragraph", "when second branch selected"),
]


def unsourced(id, printed, context, kind="structural"):
    return (id, printed, context, kind, "", "", "", "")


def derived(id, printed, context, derivation):
    return (id, printed, context, "derived", "", "", "", derivation)


def operand(id, printed):
    excerpt = f"The published input to the formula is {printed} J at the rails."
    return (id, printed, "", "copy", "full.md", "Results", excerpt, "")


class ShortPaperCheckTests(unittest.TestCase):
    def setUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.short = self.root / "short.md"
        self.sources = self.root / "sources.tsv"
        self.markers = self.root / "markers.tsv"

    def tsv(self, path, columns, rows):
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t")
            writer.writerow(columns)
            writer.writerows(rows)

    def fixture(self, paper, rows, *, source=SOURCE, mode="final", markers=None):
        self.short.write_text(paper, encoding="utf-8")
        (self.root / "full.md").write_text(source, encoding="utf-8")
        self.tsv(self.sources, check.SOURCE_COLUMNS, rows)
        paths = []
        if markers is not None:
            self.tsv(self.markers, check.MARKER_COLUMNS, markers)
            paths.append(self.markers)
        stdout = StringIO()
        args = ["--short", str(self.short), "--sources", str(self.sources),
                "--repo-root", str(self.root), "--mode", mode, "--json"]
        for path in paths:
            args.extend(["--markers", str(path)])
        with redirect_stdout(stdout):
            status = check.main(args)
        report = json.loads(stdout.getvalue())
        self.assertEqual(status, bool(report["failures"]))
        return report

    def codes(self, report, *codes):
        self.assertCountEqual([item["code"] for item in report["failures"]], codes)

    # Deleting the uncovered-numeral check accepts the unledgered table cell.
    def test_table_cell_has_line_and_column(self):
        paper = f"{SENTENCE}\n\n| Value |\n| --- |\n| 7 |\n"
        report = self.fixture(paper, [ROW])
        self.codes(report, "uncovered")
        self.assertEqual(report["failures"][0]["location"]["line"], 5)
        self.assertEqual(report["failures"][0]["location"]["column"], 3)
        table_row = unsourced("w1-002", "7", "| 7 |")
        self.codes(self.fixture(paper, [ROW, table_row]))

    # Ignoring case or word boundaries can lend a count proof to the wrong token.
    def test_number_word_count(self):
        paper = "Three models were run near the stone wall."
        excerpt = "Three models were run: Apple, Peach and Pear."
        row = ("w1-001", "Three", paper, "count", "full.md", "Results", excerpt, "")
        source = "# Results\n\n" + excerpt
        report = self.fixture(paper, [row], source=source)
        self.codes(report)
        self.assertEqual([n["printed"] for n in report["numerals"]], ["Three"])
        self.codes(self.fixture(paper, [row], source=source.replace("Three", "three")), "excerpt_missing")

    # Counting masked contents, or masking the alt caption too, changes this inventory.
    def test_caption_and_markdown_exclusions(self):
        caption = "![Figure 1. Power path.](figures/phase-(model-8).svg)"
        paper = (
            "<!-- 300 and {{COPY: IGNORE | 31}} -->\n"
            + "\x60\x60\x60python\n<!-- 901\nx = 902\n\x60\x60\x60\n"
            + "~~~~\n500\n~~~\n600\n~~~~\n"
            + "Compare [the report](appendix-19.md#s12) and https://example.org/paper20.\n"
            + caption
        )
        figure = unsourced("w1-001", "1", caption)
        report = self.fixture(paper, [figure])
        self.codes(report)
        self.assertEqual([(n["printed"], n["line"], n["column"]) for n in report["numerals"]],
                         [("1", 12, 10)])
        self.codes(self.fixture(paper, []), "uncovered")

    # Searching for printed text without its context accepts a row naming a missing sentence.
    def test_missing_context(self):
        bad_row = ("w1-002", "46.63", "The comparison was 46.63 J.", *ROW[3:])
        self.codes(self.fixture(SENTENCE, [ROW, bad_row]), "context_missing")
        self.codes(self.fixture(SENTENCE, [ROW]))

    # Accepting a matching substring inside a short-paper token lets a stale row cover nothing.
    def test_context_without_whole_occurrence(self):
        long = "The gap was 146.63 J."
        long_line = SOURCE_LINE.replace("46.63", "146.63")
        good = ("w1-002", "146.63", long, "copy", "full.md", "Results", long_line, "")
        bad = (ROW[0], ROW[1], long, *ROW[3:])
        source = SOURCE + long_line + "\n"
        self.codes(self.fixture(long, [good, bad], source=source), "row_covers_nothing")
        self.codes(self.fixture(long, [good], source=source))

    # Taking one match for a repeated context loses an occurrence or assigns it silently.
    def test_repeated_numbers_need_distinct_rows(self):
        paper = f"{SENTENCE}\n{SENTENCE}"
        twin = ("w2-001", *ROW[1:])
        self.codes(self.fixture(paper, [ROW]), "context_ambiguous")
        self.codes(self.fixture(SENTENCE, [ROW, twin]), "duplicate_coverage")
        report = self.fixture(paper, [ROW, twin])
        self.codes(report)
        self.assertEqual([n["row"] for n in report["numerals"]], [ROW[0], twin[0]])
        distinct = "A different instrument also gave 46.63 J."
        self.codes(self.fixture(f"{SENTENCE}\n{distinct}", [ROW, (*twin[:2], distinct, *twin[3:])]))

    # Ignoring row IDs lets a derivation silently resolve to the wrong occurrence.
    def test_duplicate_id(self):
        self.codes(self.fixture(SENTENCE, [ROW, ROW]), "duplicate_id")
        self.codes(self.fixture(SENTENCE, [ROW]))

    # A string-substring copy check accepts both a leading digit and a trailing decimal place.
    def test_source_number_must_be_whole_and_exact(self):
        for printed, wrong, excerpt_end in (
            ("46.63", "146.63", " J at the rails."),
            ("5.77", "5.770", " J at the rails."),
            ("5.77", "5.770", ""),
        ):
            with self.subTest(printed=printed, wrong=wrong, excerpt_end=excerpt_end):
                paper = f"The gap was {printed} J."
                prefix = "The published comparison gives "
                excerpt = prefix + wrong + excerpt_end
                if not excerpt_end:
                    excerpt = prefix + printed  # Deliberately clips the last digit of the source token.
                row = (ROW[0], printed, paper, *ROW[3:6], excerpt, "")
                self.codes(self.fixture(paper, [row], source=f"# Results\n{prefix}{wrong} J at the rails.\n"),
                           "source_token")
                fixed = (*row[:6], prefix + printed + excerpt_end, "")
                self.codes(self.fixture(paper, [fixed], source=f"# Results\n{prefix}{printed} J at the rails.\n"))

    # Dropping locator scoping accepts an excerpt found only in a different section.
    def test_source_heading_bounds(self):
        wrong_scope = f"# Results\nNo comparison here.\n# Another section\n{SOURCE_LINE}\n"
        self.codes(self.fixture(SENTENCE, [ROW], source=wrong_scope), "excerpt_missing")
        self.codes(self.fixture(SENTENCE, [ROW], source=SOURCE))
        self.codes(self.fixture(SENTENCE, [ROW], source=wrong_scope.replace("Results", "Discussion")),
                   "locator_missing")
        self.codes(self.fixture(SENTENCE, [ROW], source=SOURCE + "\n# Results\n"),
                   "locator_ambiguous")

    # A first-match source search overlooks a duplicate excerpt under the same locator.
    def test_excerpt_uniqueness_under_trailing_caption(self):
        line = "| rail | 46.63 | published measurement |"
        caption = "*Table 4. Primary rail comparison.*"
        another = "*Table 5. Separate comparison.*"
        row = (*ROW[:5], "Table 4. Primary", line, "")
        source = f"# Results\n\n{line}\n<!-- attribution note -->\n\n{caption}\n\n{line}\n\n{another}\n"
        self.codes(self.fixture(SENTENCE, [row], source=source))
        self.codes(self.fixture(SENTENCE, [row], source=source.replace(line, f"{line}\n{line}", 1)),
                   "excerpt_ambiguous")

    # Accepting a short excerpt undermines the minimum locator-context check.
    def test_excerpt_minimum_length(self):
        self.codes(self.fixture(SENTENCE, [(*ROW[:6], "46.63", "")]), "excerpt_format")
        self.codes(self.fixture(SENTENCE, [ROW]))

    # Treating a ledger source as optional or permitting paths outside the root accepts fabricated provenance.
    def test_source_file_required_and_bounded(self):
        bad = (*ROW[:4], "missing.md", *ROW[5:])
        self.codes(self.fixture(SENTENCE, [bad]), "source_read")
        bad = (*ROW[:4], "../full.md", *ROW[5:])
        self.codes(self.fixture(SENTENCE, [bad]), "source_path")
        self.codes(self.fixture(SENTENCE, [ROW]))

    # Normalizing text beyond numeral units would overlook a sign or a thousands separator.
    def test_signed_and_grouped_copy_with_percent_unit(self):
        paper = "The change was −1,046.63%."
        excerpt = "The published change was −1,046.63% on this reading."
        row = (ROW[0], "−1,046.63", paper, *ROW[3:6], excerpt, "")
        source = "# Results\n" + excerpt
        self.codes(self.fixture(paper, [row], source=source))
        wrong = excerpt.replace("−1,046.63", "-1046.63")
        self.codes(self.fixture(paper, [(*row[:6], wrong, "")], source="# Results\n" + wrong),
                   "source_token")

    # A unit check that applies only to adjacent tokens or only to names lets a measured range hide.
    def test_units_cannot_hide_under_name_or_structural(self):
        for text, nums in (("From 5 to 10 J.", ("5", "10")), ("Share was 36%.", ("36",)),
                           ("Clock stayed at 10 MHz.", ("10",)), ("It took three seconds.", ("three",)),
                           ("It decoded at 25 tokens/s.", ("25",))):
            for kind in ("name", "structural"):
                with self.subTest(text=text, kind=kind):
                    rows = [unsourced(f"w1-{i:03}", n, text, kind) for i, n in enumerate(nums, 1)]
                    self.codes(self.fixture(text, rows), *["unit_without_source"] * len(nums))
        table_line = "| 46.63 |"
        table = f"| Energy (J) |\n| --- |\n{table_line}"
        bad_table_row = unsourced("w1-001", "46.63", table_line)
        self.codes(self.fixture(table, [bad_table_row]), "unit_without_source")
        self.codes(self.fixture(table, [(*ROW[:2], table_line, *ROW[3:])]))
        paper = "The M3 Max used 4-bit parameters. See Figure 1."
        rows = [
            unsourced("w1-001", "3", "The M3 Max used 4-bit parameters.", "name"),
            unsourced("w1-002", "4", "The M3 Max used 4-bit parameters.", "name"),
            unsourced("w1-003", "1", "See Figure 1."),
        ]
        report = self.fixture(paper, rows)
        self.codes(report)
        self.assertEqual([entry["kind"] for entry in report["census"]], ["name", "name", "structural"])

    # Replacing half-even by half-up causes this legitimate tie to fail.
    def test_exact_tie_is_flag_with_both_roundings(self):
        for result, inputs, candidates in (
            ("1.2", ("15", "12"), ("1.2", "1.3")),
            ("−1.2", ("−15", "12"), ("-1.3", "-1.2")),
        ):
            with self.subTest(result=result):
                rows = [operand("w1-001", inputs[0]), operand("w1-002", inputs[1])]
                text = f"The ratio was {result}."
                clause = "w1-001 / w1-002; 1 dp"
                source = "# Results\n" + "\n".join(row[6] for row in rows)
                wrong = "1.3" if result == "1.2" else "−1.3"
                bad_text = text.replace(result, wrong)
                self.codes(self.fixture(bad_text, rows + [derived("w1-003", wrong, bad_text, clause)],
                                        source=source), "derived_value")
                report = self.fixture(text, rows + [derived("w1-003", result, text, clause)], source=source)
                self.codes(report)
                self.assertEqual([item["code"] for item in report["flags"]], ["rounding_tie"])
                self.assertTrue(report["flags"][0]["message"].endswith(" and ".join(candidates)))

    # Rounding a recurring quotient before multiplying can turn an exact tie into a non-tie.
    def test_division_is_exact_until_rounding(self):
        operands = [operand("w1-001", "25"), operand("w1-002", "60"), operand("w1-003", "3")]
        source = "# Results\n" + "\n".join(row[6] for row in operands)
        paper = "The ratio was 1.2."
        row = derived("w1-004", "1.2", paper, "w1-001 / w1-002 * w1-003; 1 dp")
        report = self.fixture(paper, operands + [row], source=source)
        self.codes(report)
        self.assertEqual([item["code"] for item in report["flags"]], ["rounding_tie"])

    # Skipping operand coverage, operator precedence, function arity or precision admits an invalid derivation.
    def test_derived_references_and_grammar(self):
        result = "The computed gap was 93.26 J."
        paper = f"{SENTENCE}\n{result}"
        good = "abs(-(max(w1-001, min(w1-001, w1-001)) + w1-001 * +w1-001 / w1-001)); 2 dp"
        for bad in (
            good.replace("w1-001", "w1-999", 1),
            good.replace("2 dp", "3 dp"),
            "w1-001 / (w1-001 - w1-001); 2 dp",
            "abs(w1-001, w1-001); 2 dp",
            "w1-001 + 46.63; 2 dp",
            "w1-002; 2 dp",
        ):
            with self.subTest(bad=bad):
                row = derived("w1-002", "93.26", result, bad)
                self.codes(self.fixture(paper, [ROW, row]), "derivation")
        self.codes(self.fixture(paper, [ROW, derived("w1-002", "93.26", result, good)]))

    # Treating every blank context as an operand silently accepts an unused copy row.
    def test_source_only_operand_must_be_used(self):
        row = operand("w1-001", "2")
        source = f"# Results\n{row[6]}\n"
        self.codes(self.fixture("The paper is empty.", [row], source=source), "row_covers_nothing")
        result = "The result was 2."
        self.codes(self.fixture(result, [row, derived("w1-002", "2", result, "w1-001; 0 dp")], source=source))

    # Comparing a derived row to a dependency's unrounded value changes a printed result.
    def test_derived_dependencies_use_proven_printed_values(self):
        first = "The first result was 47 J."
        second = "The second result was 0.37 J."
        rows = [
            ROW, derived("w1-002", "47", first, "w1-001; 0 dp"),
            derived("w1-003", "0.37", second, "w1-002 - w1-001; 2 dp"),
        ]
        self.codes(self.fixture(f"{SENTENCE}\n{first}\n{second}", rows))

    # Omitting the marker registry check accepts an unregistered COPY, and omitting the final-mode guard leaves it in print.
    def test_copy_marker_registry_and_final_mode(self):
        masked = "Result: {{COPY: FILL-1 | choice among 3 outcomes}}."
        self.codes(self.fixture(masked, [], mode="masked"), "marker_entry")
        self.codes(self.fixture(masked, [], mode="masked", markers=[COPY_MARKER]))
        self.codes(self.fixture(masked, [], mode="final", markers=[COPY_MARKER]), "marker_in_final")
        self.codes(self.fixture("Result: supported.", [], mode="final"))

    # Checking only the first PICK alternative misses an unledgered number in its sibling.
    def test_pick_checks_every_branch_and_condition(self):
        first = "First branch was shown in Figure 1."
        second = "Second branch was shown in Figure 2."
        paper = f"{{{{PICK: RULE-2}}}}\n{first}\n{{{{OR}}}}\n{second}\n{{{{END}}}}\n"
        rows = [unsourced("w1-001", "1", first), unsourced("w1-002", "2", second)]
        self.codes(self.fixture(paper, rows[:1], mode="masked", markers=PICK_ROWS), "uncovered")
        self.codes(self.fixture(paper, rows, mode="masked", markers=PICK_ROWS[:1]), "marker_entry")
        self.codes(self.fixture(paper, rows, mode="masked", markers=PICK_ROWS))
        self.codes(self.fixture(paper.removesuffix("{{END}}\n"), rows, mode="masked", markers=PICK_ROWS),
                   "marker_syntax")
        self.codes(self.fixture(first, rows[:1], mode="masked", markers=PICK_ROWS), "marker_unused")

    # Swallowing a marker token with invalid fields makes an incomplete fill pass.
    def test_malformed_marker(self):
        self.codes(self.fixture("{{COPY: FILL-1}}", [], mode="masked"), "marker_syntax")
        self.codes(self.fixture("{{COPY: FILL-1 | verdict}}", [], mode="masked", markers=[COPY_MARKER]))

    # Suppressing the source input errors turns a missing ledger or broken header into success.
    def test_missing_and_malformed_ledgers(self):
        self.short.write_text("No numerals.", encoding="utf-8")
        missing = check.check_paper(self.short, [], self.root, "final", [])
        self.assertEqual([issue.code for issue in missing.failures], ["sources_missing"])
        missing = check.check_paper(self.short, [self.sources], self.root, "final", [])
        self.assertEqual([issue.code for issue in missing.failures], ["ledger_read"])
        self.tsv(self.sources, ("wrong",), [])
        header = check.check_paper(self.short, [self.sources], self.root, "final", [])
        self.assertEqual([issue.code for issue in header.failures], ["ledger_header"])
        self.codes(self.fixture("No numerals.", [("w1-001",)]), "ledger_fields")
        self.codes(self.fixture("No numerals.", []))


if __name__ == "__main__":
    unittest.main()
