"""PDF renderer regression checks using synthetic manuscript content."""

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


class PaperPdfTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="paper-pdf-test-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "fixture.md"

    def render(self, source, *flags, layout="arxiv"):
        self.source.write_text(source, encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-B", BUILDER, "pdf", self.source, "--layout", layout,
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
        main = "".join(page.extract_text() for page in PdfReader(out / "paper1.pdf").pages)
        supplement = "".join(page.extract_text() for page in PdfReader(out / "paper1-supplement.pdf").pages)
        self.assertIn("FILL: DEMO", main)
        self.assertIn("OutputCheck", main)
        self.assertIn("SupplementCheck", supplement)
        self.assertNotIn("SupplementCheck", main)

    def test_final_refusal_and_success(self):
        refused = self.render(SOURCE, "--final")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("FILL marker(s) remain", refused.stderr)
        self.assertFalse((self.root / "arxiv" / "paper1.pdf").exists())

        final = self.render(SOURCE.replace("{{FILL: DEMO | replace with reviewed prose}}", "resolved"), "--final")
        self.assertEqual(final.returncode, 0, final.stderr)
        report = json.loads((self.root / "arxiv" / "render-report.json").read_text())
        self.assertFalse(report["draft"])
        self.assertGreaterEqual(report["pages"]["paper1.pdf"], 1)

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


if __name__ == "__main__":
    unittest.main()
