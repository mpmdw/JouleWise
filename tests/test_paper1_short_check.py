"""Exercise the short-paper checker on synthetic manuscripts and ledgers."""

from contextlib import redirect_stdout
import csv
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scripts import paper1_short_check as check


SOURCE_LINE = "The published comparison gives 46.63 J at the rails."
SOURCE = f"# Results\n\n{SOURCE_LINE}\n"
SENTENCE = "The gap was 46.63 J."
ROW = ("w1-001", "46.63", SENTENCE, "copy", "full.md", "Results", SOURCE_LINE, "")
COPY_MARKER = ("FILL-1", "verdict", "registered-fill", "supported / unclear", "")
PICK_ROW = ("RULE-2", "result wording", "branch-a and branch-b", "short | long",
            "1 if branch-a is selected; 2 if branch-b is selected")
PICK_ROWS = [PICK_ROW]
PICK_PAPER = "{{PICK: RULE-2}} Short. {{OR}} Long. {{END}}"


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
        self.full = self.root / "full.md"
        self.committed_source = None
        self.git_env = {
            **os.environ, "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "commit.gpgsign=false",
             "-C", str(self.root), *args], check=True, capture_output=True, env=self.git_env,
        )

    def commit_source(self, source):
        if source == self.committed_source:
            return
        if not (self.root / ".git").exists():
            self.git("init", "-q")
        self.full.write_text(source, encoding="utf-8")
        self.git("add", "--", self.full.name)
        if self.git("diff", "--cached", "--name-only").stdout:
            self.git("commit", "-qm", "Record synthetic source")
        self.committed_source = source

    def tsv(self, path, columns, rows):
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", quoting=csv.QUOTE_NONE, quotechar=None)
            writer.writerow(columns)
            writer.writerows(rows)

    def fixture(self, paper, rows, *, source=SOURCE, mode="final", markers=None, marker_columns=None):
        self.short.write_text(paper, encoding="utf-8")
        if source is not None and any(row[3:5] in (("copy", "full.md"), ("count", "full.md"))
                                      for row in rows):
            self.commit_source(source)
        self.tsv(self.sources, check.SOURCE_COLUMNS, rows)
        paths = []
        if markers is not None:
            self.tsv(self.markers, marker_columns or check.MARKER_COLUMNS, markers)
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
        excerpt = "The report records 7 further observations."
        table_row = ("w1-002", "7", "| 7 |", "copy", "full.md", "Results", excerpt, "")
        self.codes(self.fixture(paper, [ROW, table_row], source=SOURCE + excerpt + "\n"))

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
            + "Compare [the report](appendix-19.md#s12) and https://example.org/paper20.\n"
            + caption
        )
        figure = unsourced("w1-001", "1", caption)
        report = self.fixture(paper, [figure])
        self.codes(report)
        self.assertEqual([(n["printed"], n["line"], n["column"]) for n in report["numerals"]],
                         [("1", 3, 10)])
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
        (self.root / "nested").mkdir()
        self.codes(self.fixture(SENTENCE, [(*ROW[:4], "nested/../full.md", *ROW[5:])]), "source_path")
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

    def test_quantity_cannot_hide_under_a_name_or_structure(self):
        for text, printed in (
            ("Decode used 146.63 more joules than prefill.", "146.63"),
            (r"Decode drew $146.63\,\mathrm{J}$ more.", "146.63"),
            ("Decode cost nine times as much.", "nine"),
            ("The gap grew by 3.2 pp.", "3.2"),
            ("It decoded at 25 tok/s.", "25"),
            ("The share was 36 per cent.", "36"),
        ):
            with self.subTest(text=text):
                self.codes(self.fixture(text, [unsourced("w1-001", printed, text, "name")]),
                           "row_covers_nothing", "uncovered")
                self.codes(self.fixture(text, [unsourced("w1-001", printed, text)]),
                           "structural_position", "uncovered")
        for header in ("Energy, J", "Energy [J]", "Energy / J", "Energy (J)"):
            with self.subTest(header=header):
                table_row = "| Qwen3-8B | 146.63 (n = 3) |"
                paper = f"| Model | {header} |\n| --- | --- |\n{table_row}"
                rows = [unsourced("w1-001", "Qwen3-8B", table_row, "name"),
                        unsourced("w1-002", "146.63", table_row),
                        unsourced("w1-003", "3", table_row)]
                self.codes(self.fixture(paper, rows), "structural_position", "structural_position",
                           "uncovered", "uncovered")

    def test_units_are_scanner_metadata(self):
        text = "From 5 to 10 J.\n\n| Energy (J) |\n| --- |\n| 46.63 |"
        self.assertEqual([(n.printed, n.unit) for n in check.find_numerals(text, units=True)],
                         [("5", "J"), ("10", "J"), ("46.63", "J")])

    def test_whole_names_cover_each_attached_number(self):
        names = ["M3 Max", "Qwen3-8B", "4-bit", "Llama-3.3-70B", "USB-C", "Mac15,9", "Llama-3.3-70B-Instruct†"]
        text = "From Apple " + ", ".join(names) + "."
        rows = [unsourced(f"w1-{i:03}", name, text, "name") for i, name in enumerate(names, 1)]
        report = self.fixture(text, rows)
        self.codes(report)
        self.assertEqual([entry["printed"] for entry in report["census"]], names)
        self.assertEqual({n["row"] for n in report["numerals"]},
                         {row[0] for row in rows if any(char.isdecimal() for char in row[1])})
        partial = "An Apple M3 Max laptop."
        self.codes(self.fixture(partial, [unsourced("w1-001", "M3 Max", partial, "name")]))
        for printed in ("8B", "Qwen3"):
            text = "The Qwen3-8B model."
            self.codes(self.fixture(text, [unsourced("w1-001", printed, text, "name")]),
                       "row_covers_nothing", "uncovered", "uncovered")

    def test_structural_positions_are_local(self):
        examples = [
            ("2. **Point floor** from 2 data sets.", "2", "2"),
            ("## 4.1 Timing comparison", "4.1", None),
            ("See Tables S5 and S10.", "S10", "S5"),
            ("See Appendix F.7.", "F.7", None),
            ("See Fig. 2a.", "2", None),
            ("See §4.2 and Equation 4.5.", "4.2", "4.5"),
            ("See [4, 5].", "4", "5"),
            ("See (Smith et al., 2024).", "2024", None),
            ("See [^8].", "8", None),
        ]
        for text, printed, uncovered in examples:
            with self.subTest(text=text):
                report = self.fixture(text, [unsourced("w1-001", printed, text)])
                self.codes(report, *(["uncovered"] if uncovered else []))
                self.assertEqual(report["census"][0]["printed"], printed)
                if uncovered:
                    self.assertEqual(report["failures"][0]["message"], f"Uncovered numeral {uncovered!r}")

    def test_unclosed_html_comment_is_a_failure(self):
        paper = "Use the arrow <!-- to the left.\n\nDecode used 146.63 J and 99.9 W.\n"
        self.codes(self.fixture(paper, []), "comment_unclosed", "uncovered", "uncovered")

    def test_comment_delimiter_in_inline_code_is_text(self):
        paper = "Write \x60<!--\x60 to hide text.\n\nDecode used 146.63 J.\n"
        self.codes(self.fixture(paper, []), "uncovered")
        self.codes(self.fixture("Write \x60\x60<!-- \x60 46.63\x60\x60.\n\n" + SENTENCE,
                                [("w1-002", "46.63", "Write \x60\x60<!-- \x60 46.63\x60\x60.", *ROW[3:]), ROW]))

    def test_fenced_code_is_forbidden(self):
        paper = "\x60\x60\x60\nModel  Decode (J)\n8B     146.63\n\x60\x60\x60\n"
        for prefix in ("", "> "):
            with self.subTest(prefix=prefix):
                text = "".join(prefix + line for line in paper.splitlines(keepends=True))
                self.codes(self.fixture(text, []), "fenced_code")
        self.codes(self.fixture("~~~\n900\n", []), "fenced_code")

    def test_source_comments_fences_and_fill_markers_cannot_supply_copy(self):
        excerpt = "the gap was 99.99 J at the rails"
        text = "The gap was 99.99 J."
        row = ("w1-001", "99.99", text, *ROW[3:6], excerpt, "")
        for template in ("<!-- draft note: {} -->", "\x60\x60\x60\n{}\n\x60\x60\x60",
                         "{{{{FILL: ID | {} }}}}", "{{{{FILL: ID |\n{}\n}}}}"):
            with self.subTest(template=template):
                self.codes(self.fixture(text, [row], source=SOURCE + template.format(excerpt)),
                           "excerpt_missing")

    def test_source_must_be_the_committed_file_and_not_an_input(self):
        sentence = "The gap was 99.99 J at the rails today."
        paper = "# Results\n\n" + sentence
        row = ("w1-001", "99.99", sentence, "copy", "short.md", "Results", sentence, "")
        self.commit_source(SOURCE)
        self.short.write_text(paper, encoding="utf-8")
        self.git("add", "--", self.short.name)
        self.git("commit", "-qm", "Track the paper")
        self.codes(self.fixture(paper, [row]), "source_path")
        for path, failure in (("scratch.md", "source_read"), ("w1-front/evidence.md", "source_path"),
                              ("sources.tsv", "source_path"), ("SOURCES-w9.tsv", "source_path")):
            with self.subTest(path=path):
                file = self.root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(paper, encoding="utf-8")
                if path != "scratch.md":
                    self.git("add", "--", path)
                    self.git("commit", "-qm", "Track an excluded source")
                self.codes(self.fixture(paper, [(*row[:4], path, *row[5:])]), failure)
        self.full.write_text(paper, encoding="utf-8")
        self.codes(self.fixture(paper, [(*row[:4], "full.md", *row[5:])], source=None),
                   "excerpt_missing")
        self.codes(self.fixture(SENTENCE, [ROW], source=None))

    def test_number_word_inventory_and_optional_one(self):
        probe = ("Decode used twice the energy of prefill and half the time; thirty sessions, "
                 "a hundred runs, a third, tenfold.")
        report = self.fixture(probe, [])
        self.codes(report, *["uncovered"] * 6)
        self.assertEqual([n["printed"] for n in report["numerals"]],
                         ["twice", "half", "thirty", "hundred", "third", "tenfold"])
        text = ("zero one two twenty forty fifty sixty seventy eighty ninety thousand quarter "
                "thrice double triple dozen eight-fold arbitraryfold first second")
        self.assertEqual([n.printed for n in check.find_numerals(text)],
                         text.split()[:1] + text.split()[2:-2])
        self.codes(self.fixture("A run is one inference request, an example of a unit.", []))
        text = "One model was retained."
        excerpt = "One model was retained for final verification."
        row = ("w1-001", "One", text, "count", *ROW[4:6], excerpt, "")
        self.codes(self.fixture(text, [row], source=f"# Results\n{excerpt}\n"))

    def test_copy_review_marks_matching_column(self):
        excerpt = "| Qwen3-8B | 146.63 | 5.77 |"
        source = ("# Results\n\n| Model | Decode (J) | Scatter floor (J) |\n"
                  "| --- | --- | --- |\n" + excerpt + "\n\n*Table 4. Floors.*\n")
        text = "The decode energy of the larger model was 5.77 J."
        row = ("w1-001", "5.77", text, "copy", "full.md", "Table 4.", excerpt, "")
        report = self.fixture(text, [row], source=source)
        self.codes(report)
        self.assertEqual(report["copy_review"][0]["context"], text)
        self.assertEqual(report["copy_review"][0]["matches"],
                         [{"excerpt": excerpt.replace("5.77", "⟦5.77⟧"), "column": "Scatter floor (J)"}])

    def test_scientific_notation_copies_as_one_numeral(self):
        for printed in ("1.2 × 10⁻¹⁵", "1.2 × 10^−15", "1.2 × 10^{-15}", "2³", "10⁹", "25G83"):
            with self.subTest(printed=printed):
                text = f"The recorded figure was {printed}."
                source = f"# Results\n\n| decode | 6 of 10 | 146.63 | 10.18 | {printed} | directional |\n"
                row = ("w1-001", printed, text, *ROW[3:6], f"| 146.63 | 10.18 | {printed} | directional |", "")
                report = self.fixture(text, [row], source=source)
                self.codes(report)
                self.assertEqual([n["printed"] for n in report["numerals"]], [printed])

    def test_signs_have_only_minus_normalization(self):
        text = "The value was −0.422 J and the uncertainty was ±1.6 J."
        positive = "The uncertainty estimate was ± 1.6 J."
        negative = "The recorded value was -0.422 J."
        rows = [("w1-001", "−0.422", text, *ROW[3:6], negative, ""),
                ("w1-002", "1.6", text, *ROW[3:6], positive, "")]
        self.codes(self.fixture(text, rows, source=f"# Results\n{negative}\n{positive}\n"))
        wrong = (*rows[1][:1], "±1.6", *rows[1][2:])
        self.codes(self.fixture(text, [rows[0], wrong], source=f"# Results\n{negative}\n{positive}\n"),
                   "row_covers_nothing", "uncovered", "source_token")

    def test_hyphen_minus_cannot_be_dropped(self):
        paper = "The gap was -5.77 J."
        excerpt = "The reported magnitude was 5.77 J."
        row = ("w1-001", "5.77", paper, *ROW[3:6], excerpt, "")
        self.codes(self.fixture(paper, [row], source=f"# Results\n{excerpt}\n"),
                   "row_covers_nothing", "uncovered")

    # Replacing half-even by half-up causes this legitimate tie to fail.
    def test_exact_tie_is_flag_with_both_roundings(self):
        for result, inputs, candidates in (
            ("1.2", ("15", "12"), ("1.2", "1.3")),
            ("−1.2", ("−15", "12"), ("-1.3", "-1.2")),
        ):
            with self.subTest(result=result):
                rows = [operand("w1-001", inputs[0]), operand("w1-002", inputs[1])]
                text = f"The ratio was {result}."
                clause = "w1-001 / w1-002; 1 dp nearest"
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
        row = derived("w1-004", "1.2", paper, "w1-001 / w1-002 * w1-003; 1 dp nearest")
        report = self.fixture(paper, operands + [row], source=source)
        self.codes(report)
        self.assertEqual([item["code"] for item in report["flags"]], ["rounding_tie"])

    # Skipping operand coverage, operator precedence, function arity or precision admits an invalid derivation.
    def test_derived_references_and_grammar(self):
        result = "The computed gap was 93.26 J."
        paper = f"{SENTENCE}\n{result}"
        good = "abs(-(max(w1-001, min(w1-001, w1-001)) + w1-001 * +w1-001 / w1-001)); 2 dp nearest"
        for bad in (
            good.replace("w1-001", "w1-999", 1),
            good.replace("2 dp", "3 dp"),
            "w1-001 / (w1-001 - w1-001); 2 dp nearest",
            "abs(w1-001, w1-001); 2 dp nearest",
            "w1-001 + 46.63; 2 dp nearest",
            "w1-002; 2 dp nearest",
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
        self.codes(self.fixture(result, [row, derived("w1-002", "2", result, "w1-001; 0 dp nearest")], source=source))

    # Comparing a derived row to a dependency's unrounded value changes a printed result.
    def test_derived_rows_cannot_be_operands(self):
        first = "The first result was 47 J."
        second = "The second result was 0.37 J."
        rows = [
            ROW, derived("w1-002", "47", first, "w1-001; 0 dp nearest"),
            derived("w1-003", "0.37", second, "w1-002 - w1-001; 2 dp nearest"),
        ]
        self.codes(self.fixture(f"{SENTENCE}\n{first}\n{second}", rows), "derivation")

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
        self.codes(self.fixture(paper, rows, mode="masked", markers=[]), "marker_entry")
        self.codes(self.fixture(paper, rows, mode="masked", markers=PICK_ROWS))
        self.codes(self.fixture(paper.removesuffix("{{END}}\n"), rows, mode="masked", markers=PICK_ROWS),
                   "marker_syntax")
        self.codes(self.fixture(first, rows[:1], mode="masked", markers=PICK_ROWS), "marker_unused")

    # Swallowing a marker token with invalid fields makes an incomplete fill pass.
    def test_malformed_marker(self):
        self.codes(self.fixture("{{COPY: FILL-1}}", [], mode="masked"), "marker_syntax")
        self.codes(self.fixture("{{COPY: FILL-1 | verdict}}", [], mode="masked", markers=[COPY_MARKER]))

    def test_derivation_logs_source_only_inputs_and_allows_algebra_for_review(self):
        base = operand("w1-001", "5.77")
        source = f"# Results\n{base[6]}\n"
        paper = "Decode used 3 times the energy of prefill."
        expression = "w1-001 / w1-001 + w1-001 / w1-001 + w1-001 / w1-001; 0 dp nearest"
        rows = [base, derived("w1-002", "3", paper, expression)]
        report = self.fixture(paper, rows, source=source)
        self.codes(report)
        self.assertEqual(report["derivations"], [
            {"id": "w1-002", "printed": "3", "context": paper, "expression": expression,
             "operands": {"w1-001": "5.77"}, "result": "3", "error": None},
        ])
        self.assertEqual([n["row"] for n in report["numerals"]], ["w1-002"])
        edited = self.fixture(paper, rows, source=SOURCE)
        self.codes(edited, "excerpt_missing", "derivation")
        self.assertIsNone(edited["derivations"][0]["result"])

    def test_copy_operand_with_missing_context_cannot_supply_value(self):
        result = "The result was 46.63 J."
        derivation = derived("w1-002", "46.63", result, "w1-001; 2 dp nearest")
        self.codes(self.fixture(result, [ROW, derivation]), "context_missing", "derivation")

    def test_non_source_kinds_cannot_feed_a_derivation(self):
        paper = "Configuration 146.63 drew 146.63 J."
        name = unsourced("w1-001", "146.63", paper, "name")
        result = derived("w1-010", "146.63", paper, "w1-001; 2 dp nearest")
        report = self.fixture(paper, [name, result])
        self.assertIn("must be a copy or count row", report["derivations"][0]["error"])
        first, second = "See Figure 2.", "The computed result was 2."
        rows = [unsourced("w1-001", "2", first), derived("w1-002", "2", second, "w1-001; 0 dp nearest")]
        report = self.fixture(f"{first}\n{second}", rows)
        self.codes(report, "derivation")
        self.assertIn("must be a copy or count row", report["derivations"][0]["error"])

    def test_conversion_literals_and_required_rounding_modes(self):
        excerpt = "For the two measured models its median was 0.36 to 0.38"
        source = f"# Results\n{excerpt} at the input.\n"
        base = ("w1-001", "0.36", "", "copy", "full.md", "Results", excerpt, "")
        paper = "The processor accounted for 36% of it."
        for expression in ("w1-001 * 100; 0 dp nearest", "w1-001 ÷ 0.01, 0dp nearest",
                           "w1-001 × 1000 ÷ 10; 0 dp nearest", "w1-001 * 10 * 10 0 dp nearest"):
            with self.subTest(expression=expression):
                self.codes(self.fixture(paper, [base, derived("w1-002", "36", paper, expression)], source=source))
        for expression in ("w1-001 * 100; 0 dp", "w1-001 * 20; 0 dp nearest", "100; 0 dp nearest"):
            with self.subTest(expression=expression):
                self.assertIn("derivation", [
                    item["code"] for item in
                    self.fixture(paper, [base, derived("w1-002", "36", paper, expression)], source=source)["failures"]
                ])
        for sign, mode, printed in (("", "up", "0.4"), ("", "down", "0.3"),
                                     ("−", "up", "−0.3"), ("−", "down", "−0.4")):
            with self.subTest(sign=sign, mode=mode):
                paper = f"The recorded limit was {printed}."
                expr = f"{sign}w1-001; 1 dp {mode}"
                report = self.fixture(paper, [base, derived("w1-002", printed, paper, expr)], source=source)
                self.codes(report)
                self.assertFalse(report["flags"])

    def test_tsv_keeps_literal_leading_quote_and_reads_after_bad_row(self):
        sentence = "The decode workload used 512 forward passes."
        excerpt = '"512 decode forward passes, one of which'
        rows = [("w1-003",), ("w1-002", "512", sentence, *ROW[3:6], excerpt, ""), ROW]
        source = SOURCE + excerpt + " was rejected.\n"
        self.codes(self.fixture(f"{sentence}\n{SENTENCE}", rows, source=source), "ledger_fields")

    def test_copy_marker_table_separator_and_spaces_in_key(self):
        for key in ("CT[Qwen3-14B][rails]", "CT[Active or resident][rest]", "left { arm"):
            for bar in (r"\|", "|"):
                with self.subTest(key=key, bar=bar):
                    marker = f"{{{{COPY: {key} {bar} verdict}}}}"
                    text = f"| Model | Result |\n| --- | --- |\n| a | {marker} |" if bar == r"\|" else marker
                    self.codes(self.fixture(text, [], mode="masked",
                                            markers=[(key, "verdict", "compact-table cell", "a | b", "")]))

    def test_marker_ledger_uses_one_bare_key_and_allows_referenced_inputs(self):
        columns = ("marker", "what", "source", "possible values", "rule")
        pick = ("RULE-2", "result wording", "A1B[rest]", "short | long",
                "1 if A1B[rest] is true; 2 if A1B[rest] is false; exactly one holds, else refuse")
        aux = ("A1B[rest]", "predicate input", "branch-a", "true | false", "")
        self.codes(self.fixture(PICK_PAPER, [], mode="masked", markers=[pick, aux], marker_columns=columns))
        self.codes(self.fixture(PICK_PAPER, [], mode="masked", markers=[pick, pick, aux]),
                   "marker_entry")
        unrelated = ("A1B[rails]", *aux[1:])
        self.codes(self.fixture(PICK_PAPER, [], mode="masked", markers=[pick, aux, unrelated]),
                   "marker_unused")
        self.codes(self.fixture(PICK_PAPER, [], mode="masked", markers=[pick, aux],
                                marker_columns=("marker", "what", "source (long header)", *columns[3:])),
                   "ledger_header", "marker_entry")

    def test_pick_rejects_identical_conditions(self):
        duplicate_conditions = (*PICK_ROW[:4], "1 if branch-a is selected; 2 if branch-a is selected")
        self.codes(self.fixture(PICK_PAPER, [], mode="masked", markers=[duplicate_conditions]), "marker_entry")
        self.codes(self.fixture(PICK_PAPER, [], mode="masked", markers=PICK_ROWS))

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
