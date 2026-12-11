"""Check byte-for-byte regeneration of the short paper's generated figures."""

from decimal import Decimal
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PAPER_DIR = Path(__file__).resolve().parents[1] / "docs" / "paper" / "paper1"
FIGURES = PAPER_DIR / "figures"
SUMMARY = FIGURES / "build_fig_p1s_study1_summary.py"
PHASE_BUILD = FIGURES / "build_fig_p1s_phase_split.py"
PHASE_SVG = "fig_p1s_phase_split.svg"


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
