"""Paper figures exercised against the real analysis's synthetic outputs."""
from __future__ import annotations

from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import bytes_figures as figures


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/bytes_figures.py"
FIXTURE = ROOT / "tests/fixtures/bytes_figures"
MATPLOTLIB = importlib.util.find_spec("matplotlib") is not None


def _cli(source, output):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), str(source), "--out", str(output)],
                          capture_output=True, text=True, check=False, timeout=35)


class BytesFigureInputsTest(unittest.TestCase):
    def test_schema_preserves_primary_intervals_words_and_model_roster(self):
        h1 = json.loads((FIXTURE / "h1.json").read_text())
        for panel in figures.load_panels(FIXTURE):
            with self.subTest(boundary=panel.boundary):
                self.assertEqual(len(panel.held_out), 7)
                self.assertEqual(sum(row.moe for row in panel.held_out), 3)
                self.assertEqual(len(panel.power_points), 10)
                self.assertEqual(panel.moe_answer, "active")
                for plotted in panel.held_out:
                    (source,) = [row for row in h1 if row["model"] == plotted.model
                                 and row["boundary"] == panel.boundary and row["selection"] == "primary"
                                 and row["basis"] == "gross primary" and row["pass_id"] == "mean"]
                    self.assertEqual(plotted.word, source["word"])
                    for check in source["checks"]:
                        hypothesis = check["hypothesis"]
                        self.assertEqual(plotted.measured, figures.Interval(
                            check["measured"], check["measured_lower"], check["measured_upper"]))
                        self.assertEqual(plotted.predictions[hypothesis], figures.Interval(
                            check["predicted"], check["prediction_lower"], check["prediction_upper"]))
                        self.assertEqual(plotted.log_ratios[hypothesis], check["log_ratio"])
                    if plotted.moe:
                        self.assertGreater(plotted.predictions["resident"].lower, plotted.measured.upper)

    def test_hc3_band_uses_covariance_including_cross_terms(self):
        band = figures.Band(5, 2, (1, -.25, -.25, .25), 2)
        # X = (1, 4) gives 1 - 2 + 4 = 3 for the fitted-mean variance.
        center, lower, upper = band.at(4)
        self.assertEqual(center, 13)
        self.assertAlmostEqual(lower, 13 - 2 * 3**.5)
        self.assertAlmostEqual(upper, 13 + 2 * 3**.5)

    def test_missing_required_files_refuse_before_creating_output(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "analysis"
            source.mkdir()
            output = Path(temp) / "figures"
            for name in figures.REQUIRED_FILES:
                with self.subTest(missing=name):
                    for present in figures.REQUIRED_FILES:
                        if present != name:
                            shutil.copyfile(FIXTURE / present, source / present)
                    (source / name).unlink(missing_ok=True)
                    result = _cli(source, output)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn(f"missing required analysis files: {name}", result.stderr)
                    self.assertFalse(output.exists())


@unittest.skipUnless(MATPLOTLIB, "requires the project's analysis extra")
class BytesFigureRenderTest(unittest.TestCase):
    def test_cli_writes_vector_pdfs_and_pngs_with_repeatable_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outputs = [root / name for name in ("first", "second")]
            expected = {f"{stem}.{ext}" for stem in figures.STEMS for ext in ("pdf", "png")}
            for output in outputs:
                result = _cli(FIXTURE, output)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual({p.name for p in output.iterdir()}, expected)
            for name in sorted(expected):
                with self.subTest(figure=name):
                    first, second = ((output / name).read_bytes() for output in outputs)
                    self.assertEqual(first, second)
                    if name.endswith(".pdf"):
                        self.assertTrue(first.startswith(b"%PDF-"))
                        self.assertTrue(first.rstrip().endswith(b"%%EOF"))
                        self.assertNotIn(b"/Subtype /Image", first)
                    else:
                        self.assertTrue(first.startswith(b"\x89PNG\r\n\x1a\n"))
                    self.assertGreater(len(first), 1_000)

    def test_nonpositive_intervals_and_undefined_log_ratios_have_explicit_marks(self):
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import pyplot as plt

        panel, *others = figures.load_panels(FIXTURE)
        first, *remaining = panel.held_out
        row = replace(first, measured=figures.Interval(.02, -.01, .04),
                      predictions={**first.predictions, "resident": figures.Interval(-.01, -.02, 0)},
                      log_ratios={**first.log_ratios, "resident": None})
        panels = (replace(panel, held_out=(row, *remaining)), *others)
        fig_a = figures.figure_a(plt, panels)
        self.addCleanup(plt.close, fig_a)
        self.assertTrue(all(ax.get_yscale() == "log" for ax in fig_a.axes))
        self.assertIn("v", {line.get_marker() for line in fig_a.axes[0].lines})
        self.assertIn("x", {line.get_marker() for line in fig_a.axes[0].lines})
        fig_c = figures.figure_c(plt, panels)
        self.addCleanup(plt.close, fig_c)
        self.assertTrue(any("undefined log ratios" in label.get_text() for label in fig_c.texts))
        self.assertTrue(any(not line.get_clip_on() for line in fig_c.axes[0].lines))


if __name__ == "__main__":
    unittest.main()
