"""Exercise PDF source selection and short-paper routing without a PDF toolchain."""

import json
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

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
        self.root = Path(temp.name)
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

        def check_pdfs(work, names, targets, links):
            self.assertEqual(targets["paper-appendix-a"], names[-1])
            self.assertEqual(targets["paper-section-1"], names[0])
            self.assertTrue(all((work / name).is_file() for name in names))
            return dict.fromkeys(names, 1)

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
                self.assertEqual(report["pages"], {"paper1-short.pdf": 1})
                self.assertEqual(report["main_text_words"], 5)
                self.assertEqual(report["abstract_words"], 0)
                self.assertEqual(len(rendered), 1)
                self.assertEqual(rendered[0]["meta"]["twocolumn"]["c"], layout == "twocolumn")
                latex = list(paper_pdf.elements(rendered[0]["blocks"], "RawInline"))
                self.assertIn(["latex", r"\hyperlink{paper-appendix-a}{"], latex)
                self.assertIn(["latex", r"\hyperlink{paper-section-1}{"], latex)
                self.assertEqual(sorted(path.name for path in self.output.glob("*.pdf")),
                                 ["paper1-short.pdf"])

    def test_explicit_short_profile_uses_same_output_for_renamed_source(self):
        report, _ = self.render("synthetic.md", "--short-paper")
        self.assertEqual(report["pages"], {"paper1-short.pdf": 1})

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
        self.assertEqual(len(row[1]), 2)
        self.assertEqual(paper_pdf.plain(row[1][1][4]), "{{COPY: CT[Model-14B][rails] | masked table value}}")
        self.assertIn(r"E_{\mathrm{DC}}", [tex for _, tex in paper_pdf.elements(blocks, "Math")])
        with patch.object(paper_pdf, "stage_image") as stage:
            _, parts, targets, _, figures = paper_pdf.partition(
                document, FIXTURE, self.root, None, False, {}, False, short=True,
            )
        self.assertEqual(figures, 1)
        self.assertEqual(stage.call_args.args[0], FIXTURE.parent / "figures/example.svg")
        self.assertEqual(targets["paper-appendix-a"], "supplement")
        # The table and figure labels also appear in the captions.
        self.assertEqual(paper_pdf.expected_reference_links(parts["main"], targets, short=True),
                         {"paper-section-1": 1, "paper-table-1": 2, "paper-figure-1": 2,
                          "paper-appendix-a": 1})
        self.assertIn("{{PICK: synthetic rule}} Keep this. {{OR}} Keep that. {{END}}",
                      [paper_pdf.plain(block) for block in parts["main"]])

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


if __name__ == "__main__":
    unittest.main()
