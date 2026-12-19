"""Exercise PDF source selection and short-paper routing without a PDF toolchain."""

import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.git_fixture import init_git_fixture

BUILD = Path(__file__).resolve().parents[1] / "docs/paper/build"
FIXTURE = Path(__file__).with_name("fixtures") / "paper_pdf/short-fixture.md"
with patch.object(sys, "path", [str(BUILD), *sys.path]):
    import paper_pdf


SOURCE = """# Synthetic paper

## 1. Methods

See Appendix A.

## References

1. Synthetic reference.

## Appendix A. Check

See Section 1.
"""


def inlines(text):
    return paper_pdf.words(text)


def header(level, identifier, text):
    return paper_pdf.node("Header", [level, [identifier, [], []], inlines(text)])


def paragraph(text):
    return paper_pdf.node("Para", inlines(text))


def table_with_cell(block):
    cell = [None, None, 1, 1, [block]]
    head = [None, [[None, [cell]]]]
    return paper_pdf.node("Table", [["", [], []], None, [[None, None]], head, [], [None, []]])


def first_table_cell(table):
    return next(paper_pdf.row_inventory(table["c"]))[1][0][4][0]


class PaperPdfProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()  # macOS temp paths pass through a symlink
        self.output = self.root / "output"

    def render(self, name, *flags, layout="twocolumn"):
        source = self.root / name
        source.write_text(SOURCE, encoding="utf-8")
        document = {"blocks": [
            header(1, "synthetic-paper", "Synthetic paper"),
            header(2, "methods", "1. Methods"),
            paragraph("See Appendix A."),
            header(2, "references", "References"),
            paper_pdf.node("OrderedList", [[1, {"t": "DefaultStyle"}, {"t": "DefaultDelim"}],
                                           [[paragraph("Synthetic reference.")]]]),
            header(2, "appendix-a", "Appendix A. Check"),
            paragraph("See Section 1."),
        ]}
        rendered = []

        def command(tool, *args, data=None, **kwargs):
            if tool == "pandoc" and args[:2] == ("-f", paper_pdf.READER):
                self.assertEqual(data, SOURCE)
                return json.dumps(document)
            if tool == "pandoc" and args[:2] == ("-f", "json"):
                rendered.append(json.loads(data))
                return ""
            self.assertEqual(args, ("--version",))
            return f"{tool} synthetic version"

        def compile_pdf(name, tex, work, expected_rows, expected_blocks, env):
            (work / f"{name}.pdf").write_bytes(b"synthetic")
            return (r"\newlabel{paper-brief-references-end}{{}{1}{}{Item.1}{}}" "\n"
                    r"\newlabel{paper-brief-appendix-start}{{}{2}{}{Item.1}{}}")

        def check_pdfs(work, names, targets, links, *, repository_urls):
            self.assertEqual(targets["paper-appendix-a"], names[-1])
            self.assertEqual(targets["paper-section-1"], names[0])
            self.assertTrue(all((work / name).is_file() for name in names))
            short_twocolumn = layout == "twocolumn" and len(names) == 1
            return dict.fromkeys(names, 2 if short_twocolumn else 1)

        with (
            patch.object(paper_pdf, "command", side_effect=command),
            patch.object(paper_pdf, "lay_out_tex", return_value=""),
            patch.object(paper_pdf, "compile_pdf", side_effect=compile_pdf),
            patch.object(paper_pdf, "check_pdfs", side_effect=check_pdfs),
            patch("builtins.print"),
        ):
            status = paper_pdf.main([str(source), "--layout", layout,
                                     "--output-dir", str(self.output), *flags])
        self.assertEqual(status, 0)
        return json.loads((self.output / "render-report.json").read_text()), rendered

    def test_short_filename_builds_one_pdf_with_internal_appendix_links(self):
        for layout in ("arxiv", "twocolumn"):
            with self.subTest(layout=layout):
                report, rendered = self.render(paper_pdf.SHORT_PAPER.name, layout=layout)
                self.assertEqual(report["pages"], {"paper1-short.pdf": 2 if layout == "twocolumn" else 1})
                self.assertEqual(report["main_text_words"], 5)
                self.assertEqual(report["abstract_words"], 0)
                self.assertEqual(len(rendered), 1)
                self.assertEqual(rendered[0]["meta"]["twocolumn"]["c"], layout == "twocolumn")
                latex = list(paper_pdf.elements(rendered[0]["blocks"], "RawInline"))
                self.assertIn(["latex", r"\hyperlink{paper-appendix-a}{"], latex)
                self.assertIn(["latex", r"\hyperlink{paper-section-1}{"], latex)
                if layout == "twocolumn":
                    self.assertEqual(report["body_pages"], 1)
                    self.assertEqual(report["references_end_page"], 1)
                    self.assertEqual(report["appendix_start_page"], 2)
                    self.assertIn(["latex", r"\label{paper-brief-references-end}"], latex)
                    raw_blocks = list(paper_pdf.elements(rendered[0]["blocks"], "RawBlock"))
                    boundary = raw_blocks.index(["latex", r"\clearpage"])
                    self.assertEqual(raw_blocks[boundary + 1],
                                     ["latex", r"\label{paper-brief-appendix-start}"])
                else:
                    self.assertNotIn("body_pages", report)
                    self.assertNotIn(["latex", r"\label{paper-brief-references-end}"], latex)
                self.assertEqual(sorted(path.name for path in self.output.glob("*.pdf")),
                                 ["paper1-short.pdf"])

    def test_explicit_short_profile_uses_same_output_for_renamed_source(self):
        report, _ = self.render("synthetic.md", "--short-paper")
        self.assertEqual(report["pages"], {"paper1-short.pdf": 2})

    def test_body_count_includes_float_pages_after_references(self):
        aux = (r"\newlabel{paper-brief-references-end}{{}{4}{}{Item.1}{}}" "\n"
               r"\newlabel{paper-brief-appendix-start}{{}{6}{}{Item.1}{}}")
        self.assertEqual(paper_pdf.brief_page_counts(aux, 7, True),
                         {"body_pages": 5, "references_end_page": 4, "appendix_start_page": 6})
        with self.assertRaisesRegex(paper_pdf.BuildError, "inconsistent brief PDF page labels"):
            paper_pdf.brief_page_counts(aux, 5, True)
        with self.assertRaisesRegex(paper_pdf.BuildError, "expected one PDF page label"):
            paper_pdf.brief_page_counts("", 5, True)

    def test_short_twocolumn_keeps_wide_and_column_floats_without_page_switches(self):
        def table(columns):
            block = table_with_cell(paragraph("Heading"))
            content = block["c"]
            content[2] *= columns
            content[2] = [column.copy() for column in content[2]]
            content[3][1][0][1] *= columns
            content[4] = [[None, 0, [], content[3][1] * 11]]
            return block

        def illustration(number, classes, attributes):
            return paper_pdf.node("Para", [paper_pdf.node("Image", [
                ["", classes, attributes], inlines(f"Figure {number}. Example."), ["test.svg", ""],
            ])])

        (self.root / "test.svg").touch()
        document = {"blocks": [
            header(1, "synthetic", "Synthetic"),
            table(8), paragraph("Table 1. Wide table."),
            table(2), paragraph("Table 2. Column table."),
            illustration(1, [], []), illustration(2, ["column"], []),
            illustration(3, [], [["width", "45%"]]),
        ]}
        with patch.object(paper_pdf, "stage_image"):
            _, parts, _, rows, _ = paper_pdf.partition(
                document, self.root / "brief.md", self.root, None, False, {}, False,
                short=True, short_twocolumn=True,
            )
        self.assertEqual(rows, {1: 12, 2: 12})
        raw_blocks = [value for _, value in paper_pdf.elements(parts["main"], "RawBlock")]
        self.assertIn(r"\PaperBeginTable{1}", raw_blocks)
        self.assertIn(r"\PaperBeginColumnTable{2}", raw_blocks)
        self.assertNotIn(r"\PaperWideStart", raw_blocks)

        table_tex = (r"\begin{longtable}[]{p{.5\columnwidth}}\toprule Heading \\" "\n"
                     r"\midrule\endhead\bottomrule\noalign{}\endlastfoot Data \\" "\n"
                     r"\end{longtable}")
        tex = paper_pdf.lay_out_tex("\n".join(
            table_tex if block["t"] == "Table" else block["c"][1]
            for block in parts["main"] if block["t"] in {"Table", "RawBlock"}
        ), True, set(rows), short=True)
        self.assertIn(r"\begin{table*}[!tp]", tex)
        self.assertIn(r"\begin{table}[!htbp]", tex)
        self.assertIn(r"\begin{tabular}{p{.5\textwidth}}", tex)
        self.assertIn(r"\begin{tabular}{p{.5\columnwidth}}", tex)
        self.assertEqual(tex.count(r"\begin{figure*}[!tp]"), 1)
        self.assertEqual(tex.count(r"\begin{figure}[!htbp]"), 2)
        for marker in (r"\onecolumn", r"\twocolumn", r"\endhead"):
            self.assertNotIn(marker, tex)

    def test_default_source_selects_full_manuscript(self):
        with patch.object(paper_pdf, "build") as build:
            self.assertEqual(paper_pdf.main(["--layout", "twocolumn"]), 0)
        args = build.call_args.args[0]
        self.assertEqual(args.source, paper_pdf.PAPER)
        self.assertFalse(args.short_paper)
        self.assertEqual(args.output_dir, BUILD / "out/twocolumn")

    def test_full_filename_keeps_split_editions_and_external_links(self):
        report, rendered = self.render(paper_pdf.PAPER.name)
        self.assertEqual(report["pages"], {"paper1.pdf": 1, "paper1-supplement.pdf": 1})
        self.assertNotIn("main_text_words", report)
        latex = list(paper_pdf.elements(rendered[0]["blocks"], "RawInline"))
        self.assertIn(["latex", r"\href{paper1-supplement.pdf\#paper-appendix-a}{"], latex)

    def test_short_full_report_reference_runs_are_plain_text(self):
        text = ("Full report, Section 1 and Appendix B. Compare the full report’s Table 1, "
                "Appendix A, and Table 8. See full report Table 9; see Section 1, "
                "Table 1, Figure 1 and Appendix A. The full report. See Section 1. "
                "See the registration, Section 0.11.")
        block = paragraph(text)
        targets = dict.fromkeys(("paper-section-1", "paper-appendix-a", "paper-table-1",
                                 "paper-figure-1"), "main")
        expected = dict.fromkeys(targets, 1)
        expected["paper-section-1"] = 2
        self.assertEqual(paper_pdf.expected_reference_links(block, targets, short=True), expected)
        rewritten = paper_pdf.rewrite(block, targets, "main", True, {}, None, None, None, False, short=True)
        self.assertEqual(paper_pdf.plain(rewritten), text)
        links = [tex for _, tex in paper_pdf.elements(rewritten, "RawInline") if tex.startswith(r"\hyperlink")]
        self.assertCountEqual(links, [rf"\hyperlink{{{name}}}{{" for name in targets] +
                              [r"\hyperlink{paper-section-1}{"])
        with self.assertRaisesRegex(paper_pdf.BuildError, "paper-appendix-b"):
            paper_pdf.expected_reference_links(block, targets)
        with self.assertRaisesRegex(paper_pdf.BuildError, "paper-section-99"):
            paper_pdf.expected_reference_links(paragraph("See Section 99."), targets, short=True)

    def test_word_counts_use_section_bounds_and_count_printed_words(self):
        image = paper_pdf.node("Image", [["", [], []], inlines("Figure 1. Hidden alternate wording."),
                                        ["figures/example.svg", ""]])
        blocks = [
            header(1, "title", "A title"),
            header(2, "abstract", "Abstract"),
            paragraph("A well-formed example at 2.5."),
            header(2, "preface", "Preface"),
            paragraph("Outside both counts."),
            header(2, "methods", "1. Methods"),
            paragraph("About 3.75. {{COPY: key | omitted words}}"),
            paragraph("{{PICK: choose one}} First. {{OR}} Second. {{END}} JWPaperFill0End"),
            paper_pdf.node("Table", [paragraph("Uncounted table cells")]),
            paper_pdf.node("Para", [image]),
            paragraph("Figure 1. Printed caption."),
            paragraph("Table 1. Printed caption."),
            header(2, "references", "References"),
            paragraph("Uncounted references."),
            header(2, "appendix-a", "Appendix A. Check"),
            paragraph("Uncounted appendix paragraph."),
        ]
        self.assertEqual(paper_pdf.short_word_counts(blocks), {"main_text_words": 10, "abstract_words": 5})

    def test_short_table_wraps_masked_keys_and_keeps_decimal_numbers_together(self):
        text = "{{COPY: CT[Model-14B][rails] | masked value}} 2.5"
        table = table_with_cell(paragraph(text))
        short = paper_pdf.rewrite(table, {}, "main", True, {}, None, None, None, False, short=True)
        full = paper_pdf.rewrite(table, {}, "main", True, {}, None, None, None, False)
        short_cell = first_table_cell(short)
        self.assertEqual(paper_pdf.plain(short_cell), text)
        self.assertIn("2.5", list(paper_pdf.elements(short_cell, "Str")))
        self.assertIn("Model-", list(paper_pdf.elements(short_cell, "Str")))
        self.assertIn(r"\allowbreak{}", [tex for _, tex in paper_pdf.elements(short_cell, "RawInline")])
        self.assertEqual(full, table)

    def test_short_table_can_take_its_label_from_the_preceding_heading(self):
        for caption in ([], [paragraph("Table D1. Crosswalk.")]):
            with self.subTest(caption=caption):
                document = {"blocks": [header(1, "title", "Paper"),
                                       header(2, "appendix-d", "Appendix D. Tables"),
                                       paragraph("See Table D1."),
                                       header(3, "crosswalk", "Table D1. Crosswalk"),
                                       table_with_cell(paragraph("Column")), *caption]}
                _, parts, targets, rows, _ = paper_pdf.partition(
                    document, self.root / "paper.md", self.root, None, False, {}, False, short=True,
                )
                self.assertEqual(targets["paper-table-d1"], "supplement")
                self.assertEqual(rows, {1: 1})
                self.assertEqual(paper_pdf.expected_reference_links(parts["supplement"], targets, short=True),
                                 {"paper-table-d1": 1 + len(caption)})

    def test_short_appendix_b_quotes_preserve_external_text_and_local_links_outside(self):
        quoted = [*inlines("See Section 8.3 and "),
                  paper_pdf.node("Link", [["", [], []], inlines("Table 1"), ["#other-table", ""]])]
        cell = paper_pdf.node("Para", [
            paper_pdf.node("Quoted", [{"t": "DoubleQuote"}, quoted]), *inlines(" See Section 1."),
        ])
        document = {"blocks": [header(1, "title", "Paper"),
                               header(2, "methods", "1. Methods"),
                               header(2, "appendix-b", "Appendix B. Registered wording"),
                               table_with_cell(cell)]}
        _, parts, targets, _, _ = paper_pdf.partition(
            document, self.root / "paper.md", self.root, None, False, {}, False, short=True,
        )
        self.assertEqual(paper_pdf.expected_reference_links(parts["supplement"], targets, short=True),
                         {"paper-section-1": 1})
        rendered = paper_pdf.rewrite(parts["supplement"], targets, "supplement", True,
                                     {}, None, None, None, False, short=True)
        quote, = paper_pdf.elements(rendered, "Quoted")
        self.assertEqual(paper_pdf.plain(quote[1]), "See Section 8.3 and Table 1")
        self.assertFalse(list(paper_pdf.elements(quote[1], "Link")))
        self.assertFalse(list(paper_pdf.elements(quote[1], "RawInline")))

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc to parse the Markdown fixture")
    def test_fixture_parses_the_manuscript_shapes(self):
        source = FIXTURE.read_text(encoding="utf-8")
        document, placeholders, refs, tables = paper_pdf.read_source(source, False)
        self.assertEqual((placeholders, refs, tables), ({}, 1, 1))
        blocks = document["blocks"]
        # Methods heading 2, local pointers 10, full-report pointers 15,
        # energy sentence 6, branch alternatives 4, table caption 4.
        self.assertEqual(paper_pdf.short_word_counts(blocks), {"main_text_words": 41, "abstract_words": 5})
        table, = paper_pdf.elements(blocks, "Table")
        _, row = paper_pdf.row_inventory(table)
        self.assertEqual(len(row[1]), 3)
        self.assertEqual(paper_pdf.plain(row[1][1][4]), "{{COPY: CT[Model-14B][rails] | masked table value}}")
        self.assertIn(r"E_{\mathrm{DC}}", [tex for _, tex in paper_pdf.elements(blocks, "Math")])
        with patch.object(paper_pdf, "stage_image") as stage:
            _, parts, targets, _, figures = paper_pdf.partition(
                document, FIXTURE, self.root, None, False, {}, False, short=True,
            )
        self.assertEqual(figures, 1)
        self.assertEqual(stage.call_args.args[0], FIXTURE.parent / "figures/tall.svg")
        self.assertEqual(targets["paper-appendix-a"], "supplement")
        # The table and figure labels also appear in the captions.
        self.assertEqual(paper_pdf.expected_reference_links(parts["main"], targets, short=True),
                         {"paper-section-1": 1, "paper-table-1": 2, "paper-figure-1": 2,
                          "paper-appendix-a": 1})
        self.assertIn("{{PICK: synthetic rule}} Keep this. {{OR}} Keep that. {{END}}",
                      [paper_pdf.plain(block) for block in parts["main"]])

    @unittest.skipUnless(shutil.which("pandoc"), "requires Pandoc to emit the fixture's LaTeX")
    def test_short_latex_aligns_rows_and_reserves_room_for_the_tall_figure_caption(self):
        document, *_ = paper_pdf.read_source(FIXTURE.read_text(encoding="utf-8"), False)
        with patch.object(paper_pdf, "stage_image"):
            _, parts, _, rows, _ = paper_pdf.partition(
                document, FIXTURE, self.root, None, False, {}, False, short=True,
            )
        table, = paper_pdf.elements(parts["main"], "Table")
        label, marker, prose = (column[1]["c"] for column in table[2])
        self.assertGreater(prose, 0.5)
        self.assertGreater(prose, marker)
        self.assertGreater(label, 0.1)
        self.assertAlmostEqual(label + marker + prose, 1.0)
        rendered = paper_pdf.command("pandoc", "-f", "json", "-t", "latex", "--wrap=none",
                                     data=json.dumps({**document, "blocks": parts["main"]}), input_mode=True)
        tex = paper_pdf.lay_out_tex(rendered, False, set(rows), short=True)
        self.assertIn(r"\leavevmode\PaperTableRow{1}{2}Model-14B", tex)
        self.assertIn(r"\begin{minipage}[t]{\linewidth}", tex)
        self.assertNotIn(r"\begin{minipage}[b]", tex)
        self.assertIn(r"\endhead", tex)
        self.assertIn(r"\begin{lrbox}{\PaperFigureCaption}", tex)
        self.assertIn(r"width=\linewidth,height=\dimexpr\textheight-"
                      r"\ht\PaperFigureCaption-\dp\PaperFigureCaption-2\baselineskip", tex)
        self.assertIn(r"\usebox{\PaperFigureCaption}", tex)
        self.assertNotIn(r".48\textheight", tex)

    @unittest.skipUnless(shutil.which("pandoc") and shutil.which("git"), "requires Pandoc and Git")
    def test_short_repository_links_use_one_pin_and_reject_untracked_targets(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

        init_git_fixture(self.root, "-q")
        source = self.root / FIXTURE.name
        source.write_bytes(FIXTURE.read_bytes())
        git("add", source.name)
        identity = ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid")
        git(*identity, "commit", "-qm", "First revision")
        first = git("rev-parse", "HEAD")
        (self.root / "new-file.md").write_text("tracked only at HEAD", encoding="utf-8")
        git("add", "new-file.md")
        git(*identity, "commit", "-qm", "Built revision")
        head = git("rev-parse", "HEAD")

        for declared in ("", f"\n## Appendix D. Sources\n\nSource revision: {first}\n"):
            original = source.read_text(encoding="utf-8") + declared
            document, *_ = paper_pdf.read_source(original, False)
            chosen, urls = paper_pdf.pin_short_links(document, original, source, self.root, head)
            self.assertEqual(chosen, first if declared else head)
            self.assertEqual(urls, {f"https://github.com/mpmdw/JouleWise/blob/{chosen}/{source.name}#L1"})
            image, = paper_pdf.elements(document["blocks"], "Image")
            self.assertEqual(image[2][0], "figures/tall.svg")

        # Pandoc's YAML reader interprets unquoted digit-only scalars as numbers.
        digits = "12345" * 8
        original = f"---\nSource revision: {digits}\n---\n\n" + SOURCE
        document, *_ = paper_pdf.read_source(original, False)
        self.assertEqual(paper_pdf.declared_revision(document, original), digits)

        original = FIXTURE.with_name("missing-link.md").read_text(encoding="utf-8")
        (self.root / "missing-source.md").write_text("untracked", encoding="utf-8")
        document, *_ = paper_pdf.read_source(original, False)
        with self.assertRaisesRegex(paper_pdf.BuildError, rf":5: link 'missing-source\.md#L9'.*{head}"):
            paper_pdf.pin_short_links(document, original, source, self.root, head)
        missing_at_pin = original.replace("missing-source.md", "new-file.md")
        document, *_ = paper_pdf.read_source(missing_at_pin, False)
        with self.assertRaisesRegex(paper_pdf.BuildError, rf":5: link 'new-file\.md#L9'.*{first}"):
            paper_pdf.pin_short_links(document, missing_at_pin, source, self.root, first)

    def test_image_resolution_preserves_the_two_source_boundaries(self):
        manuscript_dir = self.root / "manuscript"
        manuscript_dir.mkdir()
        local = manuscript_dir / "figures" / "local.svg"
        shared = self.root / "figures" / "shared.svg"
        alias = manuscript_dir / "alias.svg"
        alias.symlink_to(shared)
        source = manuscript_dir / "synthetic.md"

        self.assertEqual(paper_pdf.manuscript_image(source, "figures/local.svg", "1", None, False),
                         local)
        self.assertEqual(paper_pdf.manuscript_image(source, "../figures/shared.svg", "1", None, True),
                         shared)
        for target in ("../figures/shared.svg", "%2e%2e/figures/shared.svg", "alias.svg"):
            with self.subTest(target=target):
                with self.assertRaisesRegex(paper_pdf.BuildError, "outside the source directory"):
                    paper_pdf.manuscript_image(source, target, "1", None, False)
        # A source directory reached through a symlink (macOS temp paths, a linked checkout) is the same directory.
        linked = self.root / "linked"
        linked.symlink_to(manuscript_dir, target_is_directory=True)
        self.assertEqual(paper_pdf.manuscript_image(linked / "synthetic.md", "figures/local.svg", "1", None, False),
                         local)


if __name__ == "__main__":
    unittest.main()
