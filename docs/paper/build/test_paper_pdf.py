"""PDF renderer regression checks using synthetic manuscript content."""

from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BUILDER = Path(__file__).with_name("build_paper.py")
SOURCE = r"""# Synthetic venue draft

## Abstract

A draft marker {{FILL: DEMO | replace with reviewed prose}}.

## 1. Methods

See Table 1, Table S1, Appendix A, and reference [1].
Inline math \(x^2\) and a display follow.

\[
y = \frac{1}{2}
\]

| Input | Output |
| --- | --- |
| Synthetic | OutputCheck |

*Table 1. Main table.*

| Term | Definition |
| --- | --- |
| Synthetic | SupplementCheck |

*Table S1. Supplemental table.*

## References

1. Synthetic Author. *Synthetic paper* (2025).

## Appendix A. Details

See Section 1, Table 1, and [1].
"""
RESOLVED = SOURCE.replace("{{FILL: DEMO | replace with reviewed prose}}", "resolved")


class PaperPdfTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="paper-pdf-test-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "fixture.md"

    def render(self, source, *flags, layout="arxiv", as_paper=False):
        self.source.write_text(source, encoding="utf-8")
        launcher = [BUILDER, "pdf"]
        if as_paper:
            launcher = [
                "-c",
                "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
                "import paper_pdf; paper_pdf.PAPER = Path(sys.argv[2]); "
                "raise SystemExit(paper_pdf.main(sys.argv[2:]))",
                BUILDER.parent,
            ]
        return subprocess.run(
            [sys.executable, "-B", *launcher, self.source, "--layout", layout,
             "--engine", os.environ.get("PAPER_TEST_ENGINE", "xelatex"),
             "--output-dir", self.root / layout, *flags],
            capture_output=True, text=True, check=False,
        )

    def test_draft_and_split(self):
        from pypdf import PdfReader

        result = self.render(SOURCE, layout="twocolumn")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = self.root / "twocolumn"
        report = json.loads((out / "render-report.json").read_text())
        self.assertEqual(report["tables"], 2)
        self.assertEqual(report["table_rows"], 4)
        self.assertEqual(report["bibliography_entries"], 1)
        self.assertEqual(report["fills"], 1)
        self.assertGreater(report["cross_reference_links"], 0)
        self.assertGreater(report["text_blocks"], 0)
        main = "".join(page.extract_text() for page in PdfReader(out / "paper1.pdf").pages)
        supplement = "".join(page.extract_text() for page in PdfReader(out / "paper1-supplement.pdf").pages)
        self.assertIn("FILL: DEMO", main)
        self.assertIn("OutputCheck", main)
        self.assertIn("SupplementCheck", supplement)
        self.assertNotIn("SupplementCheck", main)

    def test_final_refusal_and_success(self):
        draft = self.render(SOURCE)
        self.assertEqual(draft.returncode, 0, draft.stderr)
        out = self.root / "arxiv"
        self.assertTrue((out / "paper1.pdf").exists())
        refused = self.render(SOURCE, "--final")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("FILL marker(s) remain", refused.stderr)
        self.assertFalse((out / "paper1.pdf").exists())
        self.assertFalse((out / "render-report.json").exists())

        final = self.render(RESOLVED, "--final")
        self.assertEqual(final.returncode, 0, final.stderr)
        report = json.loads((self.root / "arxiv" / "render-report.json").read_text())
        self.assertFalse(report["draft"])
        self.assertGreaterEqual(report["pages"]["paper1.pdf"], 1)

    def test_final_refuses_opening_and_closing_branch_wrappers(self):
        for marker in (
            "**[BRANCH 7.5.W1 — worked example]** Text.",
            "Text. **[BRANCH 7.5.W2 — worked example]** More text.",
            "Text. **[END BRANCH 7.5.W2]**",
        ):
            with self.subTest(marker=marker):
                result = self.render(RESOLVED.replace("A draft marker resolved.", marker), "--final")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("editorial branch wrappers remain", result.stderr)

    def test_final_requires_authored_bytes_figures_and_is_reproducible(self):
        from pypdf import PdfReader

        figures = self.root / "approved-assets"
        figures.mkdir()
        svg = self.root / "synthetic.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">'
            '<path d="M5 45 L95 5" stroke="black"/></svg>',
            encoding="utf-8",
        )
        for filename in ("bytes-h1.pdf", "bytes-h2.pdf"):
            subprocess.run(
                ["rsvg-convert", "--format=pdf", "--output", figures / filename, svg],
                check=True, capture_output=True,
            )
        manuscript = RESOLVED.replace("## References", "## 7.5 Results\n\n## References")
        options = ("--final", "--figure-dir", figures)
        refused = self.render(manuscript, *options, as_paper=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("manuscript needs authored figure blocks for 6, 7", refused.stderr)

        authored = manuscript.replace(
            "## References",
            "![Figure 6. Nonprinting alt text.](figures/bytes-h1.pdf)\n\n"
            "*Figure 6. Authored first caption.*\n\n"
            "![Figure 7. Authored second caption.](figures/bytes-h2.pdf)\n\n"
            "## References",
        )
        out = self.root / "arxiv" / "paper1.pdf"
        final = self.render(authored, *options, as_paper=True)
        self.assertEqual(final.returncode, 0, final.stderr)
        first_pdf = out.read_bytes()
        text = " ".join(page.extract_text() for page in PdfReader(out).pages)
        self.assertIn("Authored first caption.", text)
        self.assertIn("Authored second caption.", text)
        self.assertNotIn("Nonprinting alt text", text)
        self.assertNotIn("Figure 6 pending", text)
        self.assertNotIn("BYTES held-out", text)
        repeat = self.render(authored, *options, as_paper=True)
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertTrue(out.read_bytes() == first_pdf, "identical inputs produced different PDF bytes")

    def test_rejects_unresolved_references_and_citations(self):
        for known, unknown, anchor in (
            ("Table 1,", "Table 91,", "paper-table-91"),
            ("reference [1]", "reference [91]", "paper-ref-91"),
            ("Appendix A,", "Appendix B,", "paper-appendix-b"),
        ):
            with self.subTest(anchor=anchor):
                result = self.render(SOURCE.replace(known, unknown, 1))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("unresolved cross-reference or citation " + anchor, result.stderr)

    def test_prefixed_reference_range_checks_the_intermediate_target(self):
        source = SOURCE.replace("Table S1,", "Tables S1–S3,").replace(
            "## References",
            "| Term | Definition |\n| --- | --- |\n| Third | Synthetic |\n\n"
            "*Table S3. Third table.*\n\n## References",
        )
        result = self.render(source)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unresolved cross-reference or citation paper-table-s2", result.stderr)

    def test_pdf_link_check_requires_an_annotation(self):
        from pypdf import PdfWriter
        from paper_pdf import BuildError, check_pdfs

        writer = PdfWriter()
        writer.add_blank_page(width=100, height=50)
        writer.add_named_destination("paper-section-1", 0)
        name = "synthetic.pdf"
        with (self.root / name).open("wb") as output:
            writer.write(output)
        with self.assertRaisesRegex(BuildError, "lost 1 cross-reference or citation link"):
            check_pdfs(self.root, [name], {"paper-section-1": name},
                       {name: Counter({"paper-section-1": 1})})


if __name__ == "__main__":
    unittest.main()
