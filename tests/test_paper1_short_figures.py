"""Check byte-for-byte regeneration of the short paper's generated figures."""

from decimal import Decimal
from itertools import combinations
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from xml.etree import ElementTree


PAPER_DIR = Path(__file__).resolve().parents[1] / "docs" / "paper" / "paper1"
FIGURES = PAPER_DIR / "figures"
SUMMARY = FIGURES / "build_fig_p1s_study1_summary.py"
PHASE_BUILD = FIGURES / "build_fig_p1s_phase_split.py"
PHASE_SVG = "fig_p1s_phase_split.svg"
SVG = "{http://www.w3.org/2000/svg}"
BRIEF_FIGURES = (
    ("overlap_floor", ("build_fig_p1s_overlap_floor.py",), "resolution-floor"),
    ("study2_envelope", ("build_fig_p1s_study2_envelope.py",), "rails-and-bytes"),
    ("protocol_pipeline", ("build_fig_p1s_protocol_pipeline.py",), "principled-protocol"),
    ("study1_summary_brief", (SUMMARY.name, "--brief"), "resolution-floor"),
)

# Bounding-box estimates using Helvetica advances, with extra width for font
# fallback. Combining marks do not advance the pen. The vertical bounds include
# accents and descenders, even on labels containing only capital letters.
HELVETICA = dict(zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    (667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,
     722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611,
     556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,
     556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500),
    strict=True,
))
HELVETICA.update({
    **dict.fromkeys(" .,;:!|", 278), **dict.fromkeys("0123456789–†", 556),
    **dict.fromkeys("()-[]", 333), **dict.fromkeys("±×−=", 584),
    "_": 556, "/": 278, "—": 1000, "%": 889, "²": 333, "³": 333, "ⁿ": 440,
})
NUMERAL = re.compile(r"[0-9²³ⁿ]")


def pieces(element):
    yield element, element.text or ""
    for child in element:
        yield from pieces(child)
        yield element, child.tail or ""


def box(element, size, bold):
    width = 0
    for node, content in pieces(element):
        chars = [char for char in content if not unicodedata.combining(char)]
        if "code" in node.get("class", "").split():
            width += len(chars) * size * .63
        else:
            weight = 1.12 if bold else 1.05
            width += weight * size * sum(HELVETICA.get(char, 700) for char in chars) / 1000
    anchor = {"start": 0, "middle": .5, "end": 1}[element.attrib["text-anchor"]]
    x, y = (float(element.attrib[attribute]) for attribute in ("x", "y"))
    left = x - anchor * width
    return left, y - .82 * size, left + width, y + .22 * size


def normalize_formula(text):
    return text.replace("2^n", "2ⁿ").replace("2^3", "2³")


def prints(line, literal):
    pattern = r"(?<!\w)(?<!\d[.,])" + re.escape(literal) + r"(?!\w|[.,]\d)"
    return re.search(pattern, normalize_formula(line)) is not None


class Paper1ShortFiguresTest(unittest.TestCase):
    def test_study1_summary_matches_svg(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SUMMARY), "--check"], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_study1_summary_check_detects_changed_table_cell(self):
        manuscript = (PAPER_DIR / "paper1-short.md").read_text(encoding="utf-8")
        original, = (line for line in manuscript.splitlines()
                     if line.startswith("| Replication 1 | decode |"))
        cells = original.split(" | ")
        cells[-2] = str(Decimal(cells[-2]) + 1)  # Applicable floor (J)
        edited = manuscript.replace(original, " | ".join(cells), 1)
        with tempfile.TemporaryDirectory() as tmp:
            paper = Path(tmp) / "paper1-short.md"
            paper.write_text(edited, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SUMMARY), "--check", "--paper", str(paper)],
                capture_output=True, text=True,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("differs from the generated SVG", result.stderr)

    def test_phase_split_matches_svg(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                [sys.executable, "-B", str(PHASE_BUILD), tmp], check=True, capture_output=True
            )
            self.assertEqual((Path(tmp) / PHASE_SVG).read_bytes(), (FIGURES / PHASE_SVG).read_bytes())

    def test_brief_figures_match_generators(self):
        for name, generator, _ in BRIEF_FIGURES:
            with self.subTest(figure=name):
                script, *args = generator
                result = subprocess.run(
                    [sys.executable, "-B", str(FIGURES / script), *args, "--check"],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_brief_figure_numbers_match_their_papers(self):
        sources = {
            name: (PAPER_DIR / name).read_text(encoding="utf-8").splitlines()
            for name in ("paper1-short.md", "paper1.md")
        }
        for name, _, brief in BRIEF_FIGURES:
            brief_lines = (PAPER_DIR / f"paper1-brief-{brief}.md").read_text(encoding="utf-8").splitlines()
            root = ElementTree.parse(FIGURES / f"fig_p1s_{name}.svg").getroot()
            for label in root.iter(SVG + "text"):
                for node, content in pieces(label):
                    citation = node.get("data-source")
                    with self.subTest(figure=name, label=content, source=citation):
                        if not citation:
                            self.assertIsNone(NUMERAL.search(content), "numeral lacks a source")
                            continue
                        source, line = citation.split(":")
                        self.assertTrue(prints(sources[source][int(line) - 1], content),
                                        f"{content!r} is absent from {citation}")
                        draft_line = int(node.attrib["data-brief-line"])
                        if brief == "rails-and-bytes":
                            # Keep checking the superseded schematic against the
                            # current worked example and decision rules as well.
                            draft_line = {
                                "two or three": 59, "H1 requires complete fit cells": 59,
                                "all three": 69, "Study 2": 51, "Appendix I.3": 57,
                            }.get(content, 137)
                        self.assertTrue(prints(brief_lines[draft_line - 1], content),
                                        f"{content!r} is absent from {brief}:{draft_line}")

        draft = (PAPER_DIR / "paper1-brief-rails-and-bytes.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^!\[Figure (\d+):.*?\]\((.*?)\)(.*)$", draft, re.M), [
            ("1", "figures/fig_p1_power_path.svg", ""),
            ("2", "figures/fig_p1s_envelope_recipe.svg", "{.column}"),
        ])
        self.assertEqual(re.findall(r"^\*Figure (\d+)\. ", draft, re.M), ["1", "2", "3"])
        self.assertIn("*Figure 1. Schematic (no data).", draft)
        self.assertIn("*Figure 2. Synthetic worked schematic (invented energies, no measured data)", draft)
        self.assertIn("*Figure 3. Measured gross processor-rails decode energy per forward pass", draft)
        self.assertNotIn("bytes-h1-compact", draft)  # Caption only until fill.

        def numbered_labels(filename):
            root = ElementTree.parse(FIGURES / filename).getroot()
            labels = ("".join(label.itertext()) for label in root.iter(SVG + "text"))
            return [label for label in labels if NUMERAL.search(label)]

        self.assertEqual(numbered_labels("fig_p1_power_path.svg"),
                         ["140 W adapter", "50 samples per second", "Laptop (Apple M3 Max)"])
        # The recipe has plain labels, without data-source spans. Pin the ticks
        # separately from the scientific values checked against both manuscripts.
        self.assertEqual(numbered_labels("fig_p1s_envelope_recipe.svg"), [
            "1", "2", "3", "4", "5", "0.03", "0.05", "0.07", "2³ = 8 least-squares lines",
            "Fit 1 (1.7B)", "Fit 2 (4B)", "Fit 3 (8B)", "(b) Zoom at test b = 1.9378 GB (30B-A3B)",
            "1.8", "1.9", "2.0", "2.1", "0.035", "0.037", "0.039", "0.041",
            "[0.036672, 0.038672]", "[0.037, 0.039]", "1 of 8 lines", "(need not hit all 3 fits)",
            "(Resident size starts at 0.181187, Time at 0.050714 — both above)",
        ])
        lines = draft.splitlines()
        for source_line, draft_line, literals in (
            (48, 152, ("140 W", "M3 Max")), (368, 152, ("50 Hz",)),
            (260, 73, ("Qwen3-1.7B",)), (261, 74, ("Qwen3-4B",)),
            (262, 75, ("Qwen3-8B",)), (267, 80, ("Qwen3-30B-A3B",)),
            (254, 63, ("2³ = 8", "1.9378")),
            (254, 59, ("[0.036672, 0.038672]", "0.181187", "0.050714",
                       "two or three", "H1 requires complete fit cells")),
            (254, 137, ("0.038", "0.001")),
        ):
            for literal in literals:
                with self.subTest(brief="rails-and-bytes", line=draft_line, label=literal):
                    self.assertTrue(prints(sources["paper1-short.md"][source_line - 1], literal))
                    self.assertTrue(prints(lines[draft_line - 1], literal))
        self.assertIn("[0.037, 0.039]", lines[58])
        self.assertIn("all three", lines[68])

    def test_brief_figures_text_fits_full_width(self):
        # paper_pdf.py uses a double-column float and .97 of its line width.
        # paper1.tex has letter paper, with .72-inch margins on each side.
        print_width = .97 * (8.5 - 2 * .72)
        for name, _, _ in BRIEF_FIGURES:
            with self.subTest(figure=name):
                root = ElementTree.parse(FIGURES / f"fig_p1s_{name}.svg").getroot()
                _, _, width, height = map(float, root.attrib["viewBox"].split())
                css = root.findtext(SVG + "style")
                font_sizes = {
                    style: float(size) for style, size in
                    re.findall(r"(text|\.\w+)\{[^}]*?font-size:([\d.]+)px", css)
                }
                boxes = []
                for label in root.iter(SVG + "text"):
                    self.assertNotIn("transform", label.attrib)
                    classes = label.get("class", "").split()
                    size = max((font_sizes.get("." + cls, font_sizes["text"]) for cls in classes),
                               default=font_sizes["text"])
                    content = "".join(label.itertext())
                    self.assertGreaterEqual(size * print_width * 72 / width, 7, content)
                    bounds = box(label, size, bool(set(classes) & {"heading", "bold", "warning"}))
                    self.assertTrue(0 <= bounds[0] < bounds[2] <= width, (content, bounds))
                    self.assertTrue(0 <= bounds[1] < bounds[3] <= height, (content, bounds))
                    boxes.append((bounds, content))
                for (a, first), (b, second) in combinations(boxes, 2):
                    overlaps = max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])
                    self.assertFalse(overlaps, f"{first!r} {a} overlaps {second!r} {b}")
