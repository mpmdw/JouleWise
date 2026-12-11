"""Exercise PDF source selection and short-paper routing without a PDF toolchain."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1] / "docs/paper/build"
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

    def test_word_count_excludes_table_cells_and_unprinted_image_alt(self):
        image = paper_pdf.node("Image", [["", [], []], inlines("Figure 1. Hidden alternate wording."),
                                        ["example.svg", ""]])
        blocks = [
            header(1, "title", "A title"),
            header(2, "abstract", "Abstract"),
            paragraph("A well-formed example."),
            paper_pdf.node("Table", [paragraph("Uncounted table cells")]),
            paper_pdf.node("Para", [image]),
            paragraph("Figure 1. Printed caption."),
            header(2, "appendix", "Appendix"),
            paragraph("Uncounted appendix paragraph."),
        ]
        self.assertEqual(paper_pdf.main_text_word_count(blocks, {}), 8)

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
