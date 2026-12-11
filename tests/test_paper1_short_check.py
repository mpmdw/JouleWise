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
from tests.git_fixture import init_git_fixture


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
            init_git_fixture(self.root, "-q")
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

    # The excerpt itself still has to match verbatim, even when its numeral folds case.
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
                   "source_dirty", "excerpt_missing")
        self.codes(self.fixture(SENTENCE, [ROW], source=None), "source_dirty")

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
                         [{"excerpt": excerpt.replace("5.77", "⟦5.77⟧"),
                           "column": "Scatter floor (J)", "source_unit": None}])

    def test_units_cannot_hide_under_names_or_structural_labels(self):
        for printed, text in (
            ("146.63J", "Decode used 146.63J more."),
            ("146.63-J", "A 146.63-J gap separated them."),
            ("2,048-token", "We used a 2,048-token prompt."),
            ("100ms", "Records arrive every 100ms."),
            ("9x", "Decode cost 9x as much."),
            ("9×", "Decode cost 9× as much."),
            ("36pp", "The share grew 36pp."),
            ("100b", "The record held 100b."),
        ):
            with self.subTest(printed=printed):
                codes = ("row_covers_nothing", "uncovered") if printed == "9×" else ("unit_without_source",)
                self.codes(self.fixture(text, [unsourced("w1-001", printed, text, "name")]), *codes)
        for text, printed in (("## 146.63 J separates the models", "146.63"),
                              ("## 146.63 times the baseline", "146.63"),
                              ("See Table 4 and 5 J.", "5"),
                              ("See Section 4 and 250\u00a0ms.", "250")):
            with self.subTest(text=text):
                report = self.fixture(text, [unsourced("w1-001", printed, text)])
                self.assertIn("unit_without_source", [issue["code"] for issue in report["failures"]])
        for token in ("KM003C", "4-bit", "SHA-256", "python3 -m"):
            with self.subTest(token=token):
                text = f"Use {token} here."
                printed = token.split()[0]
                self.codes(self.fixture(text, [unsourced("w1-001", printed, text, "name")]))

    def test_copy_units_are_case_sensitive_symbols_with_listed_word_aliases(self):
        for paper_unit, source_unit in (
            ("mJ", "J"), ("s", "ms"), ("‰", "%"), ("pp", "%"), ("°C", "°F"),
            ("bytes", "bits"), ("%", "percentage points"),
            ("joules", "J"), ("second", "s"), ("Milliseconds", "ms"), ("percent", "%"),
        ):
            with self.subTest(paper_unit=paper_unit, source_unit=source_unit):
                text = f"The published value was 46.63 {paper_unit}."
                excerpt = f"The published comparison gives 46.63 {source_unit}."
                row = (ROW[0], "46.63", text, "copy", *ROW[4:6], excerpt, "")
                equal = (paper_unit, source_unit) in {
                    ("joules", "J"), ("second", "s"), ("Milliseconds", "ms"), ("percent", "%"),
                }
                self.codes(self.fixture(text, [row], source="# Results\n" + excerpt),
                           *(() if equal else ("source_unit",)))

    def test_single_numeral_review_shows_unit_on_either_side(self):
        for paper_unit, source_unit in (("J", None), (None, "J")):
            with self.subTest(paper_unit=paper_unit):
                text = f"The gap was 46.63 {paper_unit or 'at the rails'}."
                excerpt = f"The published gap was 46.63 {source_unit or 'at the rails'}."
                row = (ROW[0], "46.63", text, *ROW[3:6], excerpt, "")
                report = self.fixture(text, [row], source="# Results\n" + excerpt)
                self.codes(report)
                entry, = report["copy_review"]
                self.assertEqual(entry["paper_unit"], paper_unit)
                self.assertEqual(entry["matches"][0]["source_unit"], source_unit)

    def test_copy_and_count_review_exactly_two_source_numerals(self):
        for kind in ("copy", "count"):
            with self.subTest(kind=kind):
                text = "The count is 12."
                excerpt = "| Boreal model | 10 | 12 |"
                source = ("# Results\n\n| Zone | Sessions | Models |\n| --- | --- | --- |\n"
                          + excerpt)
                row = (ROW[0], "12", text, kind, *ROW[4:6], excerpt, "")
                report = self.fixture(text, [row], source=source)
                self.codes(report)
                entry, = report["copy_review"]
                self.assertEqual(entry["kind"], kind)
                self.assertEqual(entry["matches"][0]["column"], "Models")
                self.assertIn("⟦12⟧", entry["matches"][0]["excerpt"])

    def test_pinned_source_revision_and_dirty_index_or_worktree(self):
        self.commit_source(SOURCE)
        revision = self.git("rev-parse", "HEAD").stdout.decode().strip()
        clean = self.fixture(SENTENCE, [ROW], source=None)
        self.codes(clean)
        self.assertEqual(clean["revision"], revision)
        report = check.Report(revision=revision)
        stdout = StringIO()
        with redirect_stdout(stdout):
            check.show(report)
        self.assertIn(revision, stdout.getvalue().splitlines()[0])

        self.git("update-index", "--assume-unchanged", self.full.name)
        self.full.write_text(SOURCE.replace("46.63", "46.70"), encoding="utf-8")
        self.codes(self.fixture(SENTENCE, [ROW], source=None), "source_dirty")
        self.git("update-index", "--no-assume-unchanged", self.full.name)
        self.git("add", "--", self.full.name)
        self.full.write_text(SOURCE, encoding="utf-8")
        self.codes(self.fixture(SENTENCE, [ROW], source=None), "source_dirty")

    def test_unsupported_numerals_cannot_disappear_from_coverage(self):
        for glyph in ("１４６", "١٤٦", "𝟏𝟒𝟔", "½", "⑨", "Ⅻ", "&frac12;", "&#49;"):
            with self.subTest(glyph=glyph):
                report = self.fixture(f"It used {glyph} J.", [])
                self.assertIn("unsupported_numeral", [issue["code"] for issue in report["failures"]])
        self.codes(self.fixture("Visible text. <!-- nothing to scan: ½ -->", []))

    def test_ambiguous_dash_is_flagged_without_changing_the_copy(self):
        for dash in ("–", "‑", "－"):
            with self.subTest(dash=dash):
                text = f"The change was {dash}46.63 J."
                report = self.fixture(text, [(*ROW[:2], text, *ROW[3:])])
                self.codes(report)
                self.assertEqual([flag["code"] for flag in report["flags"]], ["ambiguous_minus"])
        excerpt = "The published comparison gives –46.63 J at the rails."
        marked_source = self.fixture(SENTENCE, [(*ROW[:6], excerpt, "")], source="# Results\n" + excerpt)
        self.codes(marked_source)
        self.assertEqual([flag["code"] for flag in marked_source["flags"]], ["ambiguous_minus"])
        report = self.fixture("The range is 5.77–10.18 J.", [])
        self.assertFalse(report["flags"])

    def test_disallowed_paper_sources(self):
        self.commit_source(SOURCE)
        for relative in ("docs/paper/paper1/short_markers.tsv", "docs/paper/paper1/short_fill_templates.tsv",
                         "docs/paper/paper1/drafts/nested/draft.md", "docs/paper/paper1/variants/variant.md",
                         "docs/paper/paper1/short_derivations.txt", "build/paper1-short.md"):
            with self.subTest(relative=relative):
                path = self.root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(SOURCE, encoding="utf-8")
                self.git("add", "--", relative)
                self.git("commit", "-qm", "Track potential source")
                self.codes(self.fixture(SENTENCE, [(*ROW[:4], relative, *ROW[5:])]), "source_path")

    def test_number_word_case_and_copy_one_include_source_only_operands(self):
        text = "One device used two inputs."
        excerpt = "one device used Two inputs for processing."
        rows = [(f"w1-00{i}", word, text, "copy", *ROW[4:6], excerpt, "")
                for i, word in enumerate(("One", "two"), 1)]
        self.codes(self.fixture(text, rows, source="# Results\n" + excerpt))
        evidence = "The published design retained One reference device."
        source_only = ("w1-001", "one", "", "copy", *ROW[4:6], evidence, "")
        text = "The converted quantity was 10."
        rows = [source_only, derived("w1-002", "10", text, "w1-001 * 10; 0 dp nearest")]
        self.codes(self.fixture(text, rows, source="# Results\n" + evidence))

    def test_structural_series_inline_indices_and_ordinal_labels(self):
        examples = (
            ("Study 2 covers the extension.", "2"),
            ("| Replication 1 |", "1"),
            ("Repeat step 2 for the other phase.", "2"),
            ("See Figure 2a for context.", "2a"),
            ("See Figure 2b for context.", "2b"),
            ("Appendix C has the formula.", "C"),
            ("Use the following: (1) a bracket.", "1"),
            ("First, set up the fixture.", "First"),
            ("Third, repeat the comparison.", "Third"),
            ("The 21st entry is a repeat.", "21st"),
            ("See (Holm, 1581).", "1581"),
        )
        for text, printed in examples:
            with self.subTest(text=text):
                report = self.fixture(text, [unsourced("w1-001", printed, text)])
                self.codes(report)
                self.assertEqual(report["census"][0]["printed"], printed)
        self.codes(self.fixture("Third, repeat the comparison.", []))
        self.codes(self.fixture("The lap used a third of the time.", []), "uncovered")
        text = "Use (1) a bracket and (2) a beam."
        self.codes(self.fixture(text, [unsourced("w1-001", "1", text), unsourced("w1-002", "2", text)]))
        text = "The program reported (141) failures."
        self.codes(self.fixture(text, [unsourced("w1-001", "141", text)]),
                   "structural_position", "uncovered")

    def test_only_year_is_structural_inside_author_citation(self):
        text = "Gaps differ (decode gap 146.63 J, following Holm 1979) in both."
        row = unsourced("w1-001", "1979", text)
        report = self.fixture(text, [row, unsourced("w1-002", "146.63", text)])
        self.codes(report, "structural_position", "uncovered")
        self.assertEqual([entry["printed"] for entry in report["census"]], ["1979"])
        text = "See (Trial Seven, 1979)."
        rows = [unsourced("w1-001", "1979", text), unsourced("w1-002", "Seven", text)]
        report = self.fixture(text, rows)
        self.codes(report, "structural_position", "uncovered")
        self.assertEqual([entry["printed"] for entry in report["census"]], ["1979"])

    def test_markdown_does_not_hide_a_quantity_in_literal_prose(self):
        for text in (r"Use \<!-- 146.63 J --> here.", "<!--> A visible 146.63 J. <!-- x -->",
                     "The interval [141.35, 151.91](146.63 J more) held."):
            with self.subTest(text=text):
                report = self.fixture(text, [])
                self.assertIn("146.63", [number["printed"] for number in report["numerals"]])
        text = "The median share was\n38. The remainder went elsewhere."
        self.codes(self.fixture(text, [unsourced("w1-001", "38", "38. The remainder went elsewhere.")]),
                   "structural_position", "uncovered")
        text = "The interval [141, 152] J excludes zero."
        self.codes(self.fixture(text, [unsourced("w1-001", "141", text), unsourced("w1-002", "152", text)]),
                   "unit_without_source", "unit_without_source", "uncovered")  # "zero" also needs a row.

    def test_distinct_ten_power_spellings_copy_as_whole_tokens(self):
        for shown, excerpt_token in ((r"1.2 \times 10^{-15}", "1.2 × 10⁻¹⁵"),
                                     ("10^{9}", "10⁹"), ("10^9", "10⁹"),
                                     ("10⁹", "10^{9}")):
            with self.subTest(shown=shown, source=excerpt_token):
                text = f"The published value was ${shown}$."
                excerpt = f"Mark the published value as {excerpt_token} for review."
                row = (ROW[0], excerpt_token, text, *ROW[3:6], excerpt, "")
                report = self.fixture(text, [row], source="# Results\n" + excerpt)
                self.codes(report)
                self.assertEqual([number["printed"] for number in report["numerals"]], [shown])

    def test_enumerated_counts_are_listed_and_measured_counts_still_need_sources(self):
        text = "We used three instruments: rails, meter and gauge."
        row = (ROW[0], "three", text, "count", "", "", "", "enumerated: rails; meter; gauge")
        report = self.fixture(text, [row])
        self.codes(report)
        self.assertEqual(report["enumerations"][0]["items"], ["rails", "meter", "gauge"])
        for invalid in ((*row[:-1], "enumerated: rails; gauge"),
                        (*row[:-1], "enumerated: rails; ; gauge"),
                        (*row[:4], *ROW[4:7], row[-1])):
            self.codes(self.fixture(text, [invalid]), "enumeration")
        for noun in ("sessions", "runs", "models", "tokens", "records"):
            with self.subTest(noun=noun):
                text = f"We used three newly recorded {noun}: A, B and C."
                # A clipped context cannot disguise the counted noun.
                self.codes(self.fixture(text, [(*row[:2], "We used three", *row[3:])]), "enumeration")
        text = "Of the models, we kept three: A, B and C."
        self.codes(self.fixture(text, [(*row[:2], text, *row[3:])]), "enumeration")

    def test_svg_sources_use_visible_text_labels_not_coordinates_or_metadata(self):
        self.commit_source(SOURCE)
        relative = "docs/paper/paper1/figures/floor.svg"
        svg = self.root / relative
        svg.parent.mkdir(parents=True)
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<text x="99.99">1.2 <tspan>J</tspan><title>Hidden 80.50 J</title></text>'
            '<defs><text>Hidden 55.55 J</text></defs><text display="none">Hidden 11.11 J</text>'
            '<!-- <text>Comment 22.22 J</text> --></svg>', encoding="utf-8",
        )
        self.git("add", "--", relative)
        self.git("commit", "-qm", "Track schematic labels")
        row = (ROW[0], "1.2", "Schematic gap: 1.2 J.", "copy", relative, "text", "1.2 J", "")
        self.codes(self.fixture(row[2], [row]))
        for printed, excerpt in (("99.99", 'x="99.99"'), ("80.50", "Hidden 80.50 J"),
                                 ("55.55", "Hidden 55.55 J"), ("11.11", "Hidden 11.11 J"),
                                 ("22.22", "Comment 22.22 J")):
            with self.subTest(printed=printed):
                text = f"Schematic gap: {printed} J."
                self.codes(self.fixture(text, [(row[0], printed, text, *row[3:6], excerpt, "")]),
                           "excerpt_missing")

    def test_mutant_wrong_sign_in_source_copy(self):
        text = "The signed change was -46.63 J."
        self.codes(self.fixture(text, [(ROW[0], "-46.63", text, *ROW[3:])]), "source_token")

    def test_mutant_bare_numeral_in_multiword_name(self):
        text = "Decode 46.63 more."
        self.codes(self.fixture(text, [unsourced("w1-001", "Decode 46.63", text, "name")]),
                   "row_covers_nothing", "uncovered")

    def test_mutant_reference_year_outside_references_or_citation(self):
        text = "- Related configuration used 2048."
        self.codes(self.fixture("# Results\n\n" + text, [unsourced("w1-001", "2048", text)]),
                   "structural_position", "uncovered")

    def test_mutant_heading_number_in_plain_paragraph(self):
        text = "146.63 separates the models."
        self.codes(self.fixture(text, [unsourced("w1-001", "146.63", text)]),
                   "structural_position", "uncovered")

    def test_mutant_negative_source_exponent_cannot_be_flipped(self):
        token = "1.2 × 10⁻¹⁵"
        for printed, codes in ((token, ()), ("1.2 × 10^15", ("derived_value",))):
            with self.subTest(printed=printed):
                text = f"The derived value is {printed}."
                rows = [operand("w1-001", token), derived("w1-002", printed, text, "w1-001 * 1; 1 dp nearest")]
                source = "# Results\n" + rows[0][6]
                self.codes(self.fixture(text, rows, source=source), *codes)

    def test_mutant_negative_divisor_keeps_rounding_direction(self):
        text = "The quotient is -2."
        inputs = [operand("w1-001", "5"), operand("w1-002", "-2")]
        row = derived("w1-003", "-2", text, "w1-001 / w1-002; 0 dp nearest")
        source = "# Results\n" + "\n".join(entry[6] for entry in inputs)
        report = self.fixture(text, [*inputs, row], source=source)
        self.codes(report)
        self.assertIn("tie between -3 and -2", report["flags"][0]["message"])

    def test_final_refuses_lowercase_and_single_brace_markers(self):
        for text in ("{{copy: K | wording}}", "{PICK: K}"):
            with self.subTest(text=text):
                self.codes(self.fixture(text, []), "marker_in_final")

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
