"""PDF renderer regression checks using synthetic manuscript content."""

from base64 import b64decode
from collections import Counter
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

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
        profile = ["--paper1"] if as_paper else []
        return subprocess.run(
            [sys.executable, "-B", BUILDER, "pdf", self.source, "--layout", layout,
             "--output-dir", self.root / layout, *profile, *flags],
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
        self.assertGreater(report["shipped_text_blocks"], 0)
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
            "Text. **BRANCH 7.5.W4 — worked example**",
        ):
            with self.subTest(marker=marker):
                result = self.render(RESOLVED.replace("A draft marker resolved.", marker), "--final")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("editorial branch wrappers remain", result.stderr)
        ordinary = RESOLVED.replace(
            "A draft marker resolved.",
            "**Branch** coverage in a dead end branch and [branch predictor] prose. "
            "See the [supporting description](notes.md).",
        )
        result = self.render(ordinary, "--final", "--no-repo-links")
        self.assertEqual(result.returncode, 0, result.stderr)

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
            (figures / filename).with_suffix(".caption.md").write_text("Reviewed sidecar.", encoding="utf-8")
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
        missing = self.render(authored, "--final", as_paper=True)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("manuscript Figure 6 asset is missing", missing.stderr)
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

    def test_bytes_sidecars_and_split_h1_work_in_the_final_build(self):
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import DecodedStreamObject, NameObject

        figures = self.root / "approved-assets"
        figures.mkdir()
        for stem in ("bytes-h1", "bytes-h1-dc", "bytes-h2"):
            writer = PdfWriter()
            page = writer.add_blank_page(width=470, height=310)
            contents = DecodedStreamObject()
            contents.set_data(b"5 5 460 300 re S\n")
            page[NameObject("/Contents")] = writer._add_object(contents)
            with (figures / f"{stem}.pdf").open("wb") as output:
                writer.write(output)
            (figures / f"{stem}.caption.md").write_text(f"Caption supplement for {stem}.", encoding="utf-8")
        (figures / "bytes-h1-dc.png").write_bytes(b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACAQAAAABazTCJAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC"
        ))
        for rails_number, dc_suffix in (("6", None), ("6", "pdf"), ("6a", "pdf"), ("6", "png")):
            with self.subTest(rails=rails_number, dc_suffix=dc_suffix):
                dc_block = (f"![Figure 6b. Explicit DC figure.](figures/bytes-h1-dc.{dc_suffix})\n\n"
                            if dc_suffix else "")
                source = RESOLVED.replace(
                    "## References",
                    "See Figure 6, Figure 6a and Figure 6b.\n\n"
                    f"![Figure {rails_number}. Rails alt text.](figures/bytes-h1.pdf)\n\n"
                    f"*Figure {rails_number}. Authored rails caption.*\n\n"
                    + dc_block
                    + "![Figure 7. Authored fit caption.](figures/bytes-h2.pdf)\n\n"
                    "## References",
                )
                result = self.render(source, "--final", "--figure-dir", figures, as_paper=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                pdf = PdfReader(self.root / "arxiv" / "paper1.pdf")
                for name in ("paper-figure-6", "paper-figure-6a", "paper-figure-6b"):
                    self.assertIn(name, pdf.named_destinations)
                body = " ".join(" ".join(page.extract_text().split()) for page in pdf.pages)
                self.assertIn("Figure 6a. Authored rails caption. Caption supplement for bytes-h1.", body)
                self.assertEqual(body.count("Caption supplement for bytes-h1-dc."), 1)
                self.assertEqual(body.count("Caption supplement for bytes-h2."), 1)

    def test_final_refuses_missing_and_blank_bytes_sidecars(self):
        figures = self.root / "approved-assets"
        figures.mkdir()
        assets = {
            "bytes-h1": "6", "bytes-h1-dc": "6b", "bytes-h2": "7",
            "fig-c-log-ratios": "8", "fig-s1-h1-rest": "S1",
        }
        for stem in assets:
            (figures / f"{stem}.pdf").touch()
            (figures / f"{stem}.caption.md").write_text("A reviewed caption.", encoding="utf-8")
        png_stem = "fig-s1-h1-rest"
        (figures / f"{png_stem}.png").touch()
        for stem in assets:
            # Exercise both authored and auto-injected DC figures.
            variants = ((False, "pdf"), (True, "pdf")) if stem == "bytes-h1-dc" else ((False, "pdf"),)
            if stem == png_stem:
                variants += ((False, "png"),)
            for explicit_dc, suffix in variants:
                source = RESOLVED.replace("## References", "".join(
                    f"![Figure {number}. Review fixture.](figures/{name}.{suffix if name == stem else 'pdf'})\n\n"
                    for name, number in assets.items() if explicit_dc or name != "bytes-h1-dc"
                ) + "## References")
                sidecar = figures / f"{stem}.caption.md"
                for content in (None, "", " \n\t"):
                    with self.subTest(asset=stem, suffix=suffix, explicit_dc=explicit_dc, content=content):
                        if content is None:
                            sidecar.unlink()
                        else:
                            sidecar.write_text(content, encoding="utf-8")
                        result = self.render(source, "--final", "--figure-dir", figures, as_paper=True)
                        self.assertEqual(result.returncode, 1, result.stderr)
                        self.assertIn(f"missing or empty caption sidecar {sidecar.name}", result.stderr)
                sidecar.write_text("A reviewed caption.", encoding="utf-8")

    def test_html_note_preserves_anchor_links_and_script_nodes(self):
        from paper_pdf import elements, read_source
        from pypdf import PdfReader

        source = RESOLVED.replace(
            "A draft marker resolved.",
            'Note<sup>[1](#note-x)</sup> and <a href="#note-x">another link</a>. '
            'Rate 10<sup>6</sup>.<br />H<sub>2</sub>O.',
        ).replace(
            "See Section 1, Table 1, and [1].",
            '<a id="note-x"></a><sup>1</sup> Synthetic note.',
        )
        document, _, _, _ = read_source(source, True)
        blocks = document["blocks"]
        self.assertEqual(len(list(elements(blocks, "Superscript"))), 3)
        self.assertEqual(len(list(elements(blocks, "Subscript"))), 1)
        result = self.render(source, "--final", "--supplement-title", "Approved supplement label",
                             layout="twocolumn")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = self.root / "twocolumn"
        main = PdfReader(out / "paper1.pdf")
        supplement = PdfReader(out / "paper1-supplement.pdf")
        self.assertIn("note-x", supplement.named_destinations)
        self.assertIn("Approved supplement label", supplement.pages[0].extract_text())
        actions = [
            entry.get_object().get("/A", {})
            for page in main.pages for entry in (page["/Annots"] if "/Annots" in page else [])
        ]
        self.assertEqual(sum(action.get("/S") == "/GoToR" and action.get("/D") == "note-x"
                             for action in actions), 2)

    def test_unicode_scripts_in_a_heading_are_typeset(self):
        from pypdf import PdfReader

        source = RESOLVED.replace("## Appendix A. Details\n",
                                  "## Appendix A. Details\n\n### Energy shift E₁/2 and x²\n")
        result = self.render(source, layout="twocolumn")
        self.assertEqual(result.returncode, 0, result.stderr)
        supplement = "".join(page.extract_text() for page in
                             PdfReader(self.root / "twocolumn" / "paper1-supplement.pdf").pages)
        self.assertIn("Energy shift E", supplement)

    def test_unsupported_html_refuses(self):
        result = self.render(RESOLVED.replace("A draft marker resolved.", "<kbd>Example</kbd>"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported raw HTML", result.stderr)

    def test_shipout_check_rejects_a_dropped_link_free_paragraph(self):
        import re
        import paper_pdf

        prose = "Synthetic prose for the shipout check."
        self.source.write_text(RESOLVED.replace("A draft marker resolved.", prose))
        layout_tex = paper_pdf.lay_out_tex

        def drop_paragraph(*args):
            tex = layout_tex(*args)
            tex, count = re.subn(re.escape(prose) + r"\\PaperTextBlock\{\d+\}", "", tex)
            self.assertEqual(count, 1)
            return tex

        errors = io.StringIO()
        with patch.object(paper_pdf, "lay_out_tex", drop_paragraph), redirect_stderr(errors):
            code = paper_pdf.main([str(self.source), "--layout", "arxiv",
                                   "--output-dir", str(self.root / "mutated")])
        self.assertEqual(code, 1)
        self.assertIn("PDF text block mismatch: 1 missing", errors.getvalue())

    def test_source_revision_flags_uncommitted_bytes(self):
        from paper_pdf import source_revision

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

        git("init", "-q")
        self.source.write_text(RESOLVED)
        git("add", self.source.name)
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "Synthetic manuscript")
        self.assertFalse(source_revision(self.source, self.source.read_bytes())[3])
        self.source.write_text(RESOLVED + "\nExtra prose.\n")
        repo, revision, _, dirty = source_revision(self.source, self.source.read_bytes())
        self.assertEqual(repo.resolve(), self.root.resolve())
        self.assertEqual(revision, git("rev-parse", "HEAD"))
        self.assertTrue(dirty)

    def test_caption_only_figure_and_prefixed_table(self):
        source = RESOLVED.replace("Table S1,", "Table V1, Figure 5b,").replace(
            "## References", "*Figure 5. Authored figure caption.*\n\n## References",
        ).replace("*Table S1.", "*Table V1.")
        result = self.render(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        from pypdf import PdfReader

        reader = PdfReader(self.root / "arxiv" / "paper1.pdf")
        self.assertIn("paper-table-v1", reader.named_destinations)
        self.assertIn("paper-figure-5", reader.named_destinations)
        final = self.render(source, "--final")
        self.assertNotEqual(final.returncode, 0)
        self.assertIn("Figure 5 caption needs an image block", final.stderr)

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
