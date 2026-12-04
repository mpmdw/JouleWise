"""Paper figures exercised against the real analysis's synthetic outputs."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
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
BOUNDARIES = ("rails", "DC input", "rest")
HEADINGS = ("Rails", "DC input (USB-C input plus battery term)", "Rest")
LINES = {"bytes": "Active-bytes line", "resident": "Resident-size line", "time": "Time line"}
BOTH_TEXT = "Measured energy per pass lay below what resident size predicts and above what active bytes predict."


def _cli(source, output, *options):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), str(source), "--out", str(output), *options],
                          capture_output=True, text=True, check=False, timeout=35)


def _read(name):
    return json.loads((FIXTURE / name).read_text())


def _selected(rows, boundary):
    return [row for row in rows if row["boundary"] == boundary and row["selection"] == "primary"
            and row["basis"] == "gross primary"]


def _held_out(rows, boundary):
    return {row["model"]: row for row in _selected(rows, boundary)
            if row["role"] == "heldout" and row["pass_id"] == "mean"}


def _fixture_copy(directory, **data):
    for filename in figures.REQUIRED_FILES:
        if Path(filename).stem in data:
            (directory / filename).write_text(json.dumps(data[Path(filename).stem]))
        else:
            shutil.copyfile(FIXTURE / filename, directory / filename)


def _artists(items):
    return {item.get_gid(): item for item in items if item.get_gid() is not None}


def _direction(check):
    # Trace the closed-interval decision back to the analysis output.
    if check["prediction_lower"] > check["measured_upper"]:
        return "above"
    if check["prediction_upper"] < check["measured_lower"]:
        return "below"
    return "overlapping"


def _within_printed_precision(printed, value):
    number = Decimal(printed)
    unit = Decimal(1).scaleb(number.as_tuple().exponent)
    return abs(Decimal(str(value)) - number) <= unit / 2 + Decimal("1e-15")


class BytesFigureInputsTest(unittest.TestCase):
    def test_schema_preserves_primary_intervals_words_and_model_roster(self):
        h1, estimates = _read("h1.json"), _read("model_estimates.json")
        for panel in figures.load_analysis(FIXTURE, allow_synthetic=True).panels:
            with self.subTest(boundary=panel.boundary):
                self.assertEqual(len(panel.held_out), 7)
                self.assertEqual(sum(row.moe for row in panel.held_out), 3)
                self.assertEqual(len(panel.power_points), 10)
                self.assertEqual(panel.moe_answer, "active")
                source = _held_out(h1, panel.boundary)
                points = _selected(estimates, panel.boundary)
                by_model = {row["model"]: row for row in points}
                for plotted in panel.held_out:
                    row = source[plotted.model]
                    self.assertEqual(plotted.word, row["word"])
                    self.assertEqual(plotted.pass_status, row["pass_status"])
                    for check in row["checks"]:
                        name = check["hypothesis"]
                        prediction = plotted.predictions[name]
                        self.assertEqual(plotted.measured, figures.Interval(
                            check["measured"], check["measured_lower"], check["measured_upper"]))
                        self.assertEqual(prediction.interval, figures.Interval(
                            check["predicted"], check["prediction_lower"], check["prediction_upper"]))
                        self.assertEqual(prediction.log_ratio, check["log_ratio"])
                        fit_x = [p[name] for p in points if p["role"] == "fit"]
                        x = by_model[plotted.model][name]
                        if min(fit_x) <= x <= max(fit_x):
                            self.assertIsNone(prediction.fit_ratio)
                        else:
                            self.assertAlmostEqual(prediction.fit_ratio, x / min(fit_x, key=lambda v: abs(x - v)))
                    if plotted.moe:
                        self.assertEqual(plotted.predictions["resident"].direction, "above")
                for point in panel.power_points:
                    self.assertEqual((point.bw, point.power),
                                     (by_model[point.model]["BW"], by_model[point.model]["power"]))

    def test_fit_range_includes_endpoints_and_interval_contact_counts_as_overlap(self):
        h1, estimates = _read("h1.json"), _read("model_estimates.json")
        (point, *_) = [row for row in _selected(estimates, "rails") if row["role"] == "heldout"]
        by_model = _held_out(h1, "rails")
        row = by_model[point["model"]]
        check = next(c for c in row["checks"] if c["hypothesis"] == "bytes")
        edge = check["measured_upper"]
        check.update(prediction_lower=edge, predicted=edge, prediction_upper=edge, consistent=True)
        fit_bytes = [p["bytes"] for p in _selected(estimates, "rails") if p["role"] == "fit"]
        point["bytes"] = max(fit_bytes)
        missing_fit = figures._held_out(point, None, {})
        self.assertEqual(missing_fit.measured, figures.Interval(point["e"], point["lower"], point["upper"]))
        self.assertFalse(missing_fit.predictions)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            _fixture_copy(directory, h1=h1, model_estimates=estimates)
            panel = figures.load_analysis(directory, allow_synthetic=True).panels[0]
            (plotted,) = [r for r in panel.held_out if r.model == point["model"]]
            self.assertIsNone(plotted.predictions["bytes"].fit_ratio)
            self.assertEqual(plotted.predictions["bytes"].direction, "overlapping")

    def test_registered_coefficient_rounding_handles_half_width_carry(self):
        interval = figures.Interval(.21, .1101, .3099)
        self.assertEqual(figures._coefficient_text(interval), ["0.21", "0.11", "0.31"])

    def test_missing_required_files_refuse_before_creating_output(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "analysis"
            source.mkdir()
            output = Path(temp) / "figures"
            for name in figures.REQUIRED_FILES:
                with self.subTest(missing=name):
                    _fixture_copy(source)
                    (source / name).unlink()
                    result = _cli(source, output, "--synthetic")
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn(f"missing required analysis files: {name}", result.stderr)
                    self.assertFalse(output.exists())

    def test_provenance_guards_synthetic_and_requires_heldout_stage(self):
        with tempfile.TemporaryDirectory() as temp:
            source, output = Path(temp) / "analysis", Path(temp) / "figures"
            source.mkdir()
            _fixture_copy(source)
            result = _cli(source, output)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("synthetic analysis requires --synthetic", result.stderr)
            for stage in ("fit", "blinded", "all"):
                (source / "analysis_record.json").write_text(json.dumps({
                    **_read("analysis_record.json"), "stage": stage, "synthetic": False,
                }))
                result = _cli(source, output, "--synthetic")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("figures require the held-out analysis stage", result.stderr)
            self.assertFalse(output.exists())


@unittest.skipUnless(MATPLOTLIB, "requires the project's analysis extra")
class BytesFigureRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import pyplot as plt

        cls.plt = plt
        cls.analysis = figures.load_analysis(FIXTURE, allow_synthetic=True)

    def test_cli_writes_vector_pdfs_pngs_and_provenance_with_repeatable_bytes(self):
        import matplotlib

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outputs = [root / name for name in ("first", "second")]
            expected = {f"{stem}.{ext}" for stem in figures.STEMS for ext in ("pdf", "png")}
            for output in outputs:
                result = _cli(FIXTURE, output, "--synthetic")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual({p.name for p in output.iterdir()}, expected | {"figure_provenance.json"})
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
            provenance, repeated = ((path / "figure_provenance.json").read_bytes() for path in outputs)
            self.assertEqual(provenance, repeated)
            record = _read("analysis_record.json")
            self.assertEqual(json.loads(provenance), {
                **record, "matplotlib_version": matplotlib.__version__,
                "bytes_figures_sha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
                "input_sha256": {name: hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest()
                                 for name in figures.REQUIRED_FILES},
            })

    def test_h1_draws_boundary_titles_shared_scale_and_exact_intervals(self):
        h1, moe, estimates = _read("h1.json"), _read("moe.json"), _read("model_estimates.json")
        main = figures.figure_a(self.plt, self.analysis)
        self.addCleanup(self.plt.close, main)
        rest = figures.figure_a(self.plt, self.analysis, supplement=True)
        self.addCleanup(self.plt.close, rest)
        self.assertEqual(len(main.axes), 2)
        self.assertEqual(len(rest.axes), 1)
        self.assertEqual(main.axes[0].get_ylim(), main.axes[1].get_ylim())
        self.assertTrue(main.axes[0].get_shared_y_axes().joined(*main.axes))
        for fig in (main, rest):
            self.assertIn("SYNTHETIC", [text.get_text() for text in fig.texts])
        for ax, boundary, title in zip([*main.axes, *rest.axes], BOUNDARIES, HEADINGS):
            self.assertEqual(ax.get_title(loc="left"), title)
            self.assertEqual(ax.get_yscale(), "log")
            source = _held_out(h1, boundary)
            keys = _selected(estimates, boundary)
            by_model = {r["model"]: r for r in keys}
            (answer,) = _selected(moe, boundary)
            self._trace_moe_heading(ax, source, answer)
            lines, bars = _artists(ax.lines), _artists(ax.collections)
            for model, row in source.items():
                checks = {check["hypothesis"]: check for check in row["checks"]}
                (tick,) = [label.get_text() for label in ax.get_xticklabels()
                           if label.get_text().replace("\n", " ").startswith(model + " ")]
                self.assertIn(row["word"], tick.splitlines())
                self.assertIn({1: "1 pass", 2: "2 passes"}[row["n_passes"]], tick.splitlines())
                arrows = {"overlapping": "↔", "above": "↑", "below": "↓"}
                self.assertEqual(tick.splitlines()[-2], "  ".join(
                    f"{key}{arrows[_direction(checks[line])]}" for key, line in zip("BRT", LINES)))
                ratios = []
                for initial, name in zip("BRT", LINES):
                    fit = [key[name] for key in keys if key["role"] == "fit"]
                    value = by_model[model][name]
                    ratios.append(f"{initial} in" if min(fit) <= value <= max(fit) else
                                  f"{initial}×{value / min(fit, key=lambda x: abs(value - x)):.2g}")
                self.assertEqual(tick.splitlines()[-1], "  ".join(ratios))
                measured = checks["bytes"]
                series = {"measured": (measured, "measured", "measured_lower", "measured_upper")}
                series.update({name: (check, "predicted", "prediction_lower", "prediction_upper")
                               for name, check in checks.items()})
                for name, (check, center, low, high) in series.items():
                    line = lines[f"{model}:{name}:centre"]
                    bar = bars[f"{model}:{name}:interval"]
                    x = line.get_xdata()[0]
                    self.assertEqual(line.get_ydata()[0], check[center])
                    self.assertEqual(bar.get_segments()[0].tolist(), [[x, check[low]], [x, check[high]]])
                    hollow = row["n_passes"] == 1 if name == "measured" else check["consistent"]
                    self.assertEqual(line.get_markerfacecolor() == "white", hollow)

    def _trace_moe_heading(self, ax, h1, answer):
        heading = _artists(ax.texts)["moe-reading"].get_text()
        self.assertIn(f"Registered MoE answer · {answer['answer']}", heading)
        self.assertIn("Read the overlap counts for line agreement.", heading)
        self.assertIn("The rule checks the resident pattern first.", heading)
        models = [miss["model"] for miss in answer["misses"]]
        for hypothesis, title in LINES.items():
            directions = [_direction(check) for model in models for check in h1[model]["checks"]
                          if check["hypothesis"] == hypothesis]
            for model in models:
                (check,) = [check for check in h1[model]["checks"] if check["hypothesis"] == hypothesis]
                self.assertEqual(_direction(check) == "overlapping", check["consistent"])
            total = len(models)
            wording = ", ".join(f"{directions.count(direction)}/{total} {direction}"
                                for direction in ("overlapping", "above", "below"))
            self.assertIn(f"{title} · {wording}", heading.splitlines())
        both = all(m["resident_above"] and m["bytes_below"] for m in answer["misses"])
        self.assertEqual(BOTH_TEXT in heading, both)
        return heading

    def test_moe_readings_cover_both_patterns_bytes_above_resident_and_time_only(self):
        cases = {
            "precedence": ("active", "below", ("above", "above", "above"), "below", "neither"),
            "bytesabove": ("active", "above", ("above", "above", "above"), "above", "neither"),
            "resident": ("resident", "below", ("below", "above", "above"), "below", "neither"),
            "timeonly": ("active", "below", ("above", "above", "above"), "overlapping", "time"),
        }
        for scenario, (word, bytes_direction, resident, time_direction, model_word) in cases.items():
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                h1, moe, estimates = _read("h1.json"), _read("moe.json"), _read("model_estimates.json")
                (answer,) = _selected(moe, "rails")
                answer["answer"] = word
                source = _held_out(h1, "rails")
                points = {p["model"]: p for p in _selected(estimates, "rails")}
                first = answer["misses"][0]["model"]
                points[first].update(pass_status="one_pass", n_passes=1)
                source[first].update(pass_status="one_pass", n_passes=1)
                for miss, resident_direction in zip(answer["misses"], resident):
                    miss.update(bytes_below=bytes_direction == "below", resident_above=resident_direction == "above")
                    row = source[miss["model"]]
                    row["word"] = model_word
                    dirs = dict(zip(LINES, (bytes_direction, resident_direction, time_direction)))
                    for check in row["checks"]:
                        direction = dirs[check["hypothesis"]]
                        lo, x, hi = (check[k] for k in ("measured_lower", "measured", "measured_upper"))
                        edges = {"below": (lo * .70, lo * .8, lo * .90), "above": (hi * 1.1, hi * 1.2, hi * 1.3),
                                 "overlapping": (lo, x, hi)}
                        low, center, high = edges[direction]
                        check.update(prediction_lower=low, predicted=center, prediction_upper=high,
                                     consistent=direction == "overlapping", log_ratio=math.log(x / center))
                directory = Path(temp)
                _fixture_copy(directory, h1=h1, moe=moe, model_estimates=estimates)
                result = figures.load_analysis(directory, allow_synthetic=True)
                fig = figures.figure_a(self.plt, result)
                self.addCleanup(self.plt.close, fig)
                rail = fig.axes[0]
                heading = self._trace_moe_heading(rail, source, answer)
                if scenario == "bytesabove":
                    self.assertIn("Active-bytes line · 0/3 overlapping, 3/3 above, 0/3 below", heading)
                if scenario == "resident":
                    self.assertIn("Resident-size line · 0/3 overlapping, 2/3 above, 1/3 below", heading)
                if scenario == "timeonly":
                    self.assertIn("Time line · 3/3 overlapping, 0/3 above, 0/3 below", heading)
                labels = [label.get_text() for label in rail.get_xticklabels()]
                self.assertEqual(sum(f"{model_word}\n1 pass" in label for label in labels), 1)
                self.assertEqual(_artists(rail.lines)[f"{first}:measured:centre"].get_markerfacecolor(), "white")

    def test_fit_status_is_visible_as_text_inside_and_outside_range(self):
        estimates = _read("model_estimates.json")
        point = next(p for p in _selected(estimates, "rails") if p["role"] == "heldout")
        point.update(bytes=5.6, resident=11.7, time=.0034)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            _fixture_copy(directory, model_estimates=estimates)
            variant = figures.load_analysis(directory, allow_synthetic=True)
            fig = figures.figure_a(self.plt, variant)
            self.addCleanup(self.plt.close, fig)
            fig.canvas.draw()
            (label,) = [label for label in fig.axes[0].get_xticklabels()
                        if label.get_text().replace("\n", " ").startswith(point["model"] + " ")]
            self.assertTrue(label.get_visible())
            self.assertEqual(label.get_text().splitlines()[-1], "B in  R×2  T×0.5")
            self.assertGreater(label.get_window_extent().height, 36)

    def test_h2_draws_primary_power_points_hc3_band_and_registered_intervals(self):
        estimates, h2 = _read("model_estimates.json"), _read("h2.json")
        fig = figures.figure_b(self.plt, self.analysis)
        self.addCleanup(self.plt.close, fig)
        self.assertTrue(any("Descriptive pointwise HC3" in label.get_text() for label in fig.legends[0].texts))
        for ax, boundary, title in zip(fig.axes, BOUNDARIES, HEADINGS):
            self.assertEqual(ax.get_title(loc="left"), title)
            lines = _artists(ax.lines)
            points = _selected(estimates, boundary)
            for point in points:
                line = lines[f"{point['model']}:power"]
                self.assertEqual((line.get_xdata()[0], line.get_ydata()[0]), (point["BW"], point["power"]))
                self.assertEqual(line.get_marker(), "D" if point["moe"] else "o")
            (row,) = _selected(h2, boundary)
            fit = row["two_term"]
            intercept, slope = fit["coefficients"]
            cov = fit["covariance"]
            for x, y in lines["two-term-fit"].get_xydata():
                self.assertAlmostEqual(y, intercept + slope * x, places=12)
            band = _artists(ax.collections)["descriptive-band"]
            for x, y in band.get_paths()[0].vertices:
                vector = (1, x)
                variance = sum(vector[i] * cov[i][j] * vector[j] for i in range(2) for j in range(2))
                half = fit["critical"] * math.sqrt(variance)
                self.assertAlmostEqual(abs(y - (intercept + slope * x)), half, places=11)
            text = _artists(ax.texts)
            self.assertIn(f"k = {row['k']}, df = {fit['df']}", text["band-critical"].get_text())
            interval = text["registered-epsilon"].get_text()
            (epsilon,) = [p for p in row["primary_intervals"] if p["term"] == "epsilon"]
            number = r"(-?\d+(?:\.\d+)?)"
            printed = re.search(rf"Registered ε = {number} J per format-derived GB \(fitted association\)\n"
                                rf"HC3 interval \[{number}, {number}\]", interval)
            self.assertIsNotNone(printed, interval)
            for field, label in zip(("estimate", "lower", "upper"), printed.groups()):
                self.assertTrue(_within_printed_precision(label, epsilon[field]), (boundary, field, label))
            if boundary != "rails":
                offset = re.search(rf"Meter-offset interval \[{number}, {number}\] · ([a-z ]+)", interval)
                self.assertIsNotNone(offset, interval)
                for value, label in zip(epsilon["offset_intervals"], offset.groups()[:2]):
                    self.assertTrue(_within_printed_precision(label, value), (boundary, value, label))
                self.assertIn(f"· {epsilon['coefficient_decision']}\n", interval)
                self.assertEqual(offset[3], epsilon["offset_decision"])

    def test_h2_calls_out_changed_meter_offset_sign(self):
        rail, dc, rest = self.analysis.panels
        band = replace(dc.band, offset=(-.0231, .2469), statistical_decision="positive",
                       offset_decision="contains zero")
        variant = replace(self.analysis, panels=(rail, replace(dc, band=band), rest))
        fig = figures.figure_b(self.plt, variant)
        self.addCleanup(self.plt.close, fig)
        text = _artists(fig.axes[1].texts)["registered-epsilon"].get_text()
        self.assertIn("Meter-offset interval [-0.02, 0.25] · contains zero", text)
        self.assertIn("Sign decision changes under meter offset", text)

    def test_c_draws_reported_log_ratios_with_direction_and_overlap(self):
        h1 = _read("h1.json")
        fig = figures.figure_c(self.plt, self.analysis)
        self.addCleanup(self.plt.close, fig)
        for ax, boundary, title in zip(fig.axes, BOUNDARIES, HEADINGS):
            self.assertEqual(ax.get_title().replace("\n", " "), title)
            lines = _artists(ax.lines)
            for model, row in _held_out(h1, boundary).items():
                for check in row["checks"]:
                    line = lines[f"{model}:{check['hypothesis']}:log-ratio"]
                    self.assertEqual(line.get_xdata()[0], check["log_ratio"])
                    self.assertEqual(line.get_xdata()[0] < 0, check["measured"] < check["predicted"])
                    self.assertEqual(line.get_markerfacecolor() == "white", check["consistent"])
        self.assertTrue(any("← Line above measured value" in text.get_text() for text in fig.texts))

    def test_nonpositive_centre_has_visible_mark_and_undefined_log_ratio_is_outside(self):
        from matplotlib import rc_context
        from matplotlib.markers import CARETDOWN

        rail, dc, rest = self.analysis.panels
        first, *remaining = rest.held_out
        prediction = replace(first.predictions["resident"], interval=figures.Interval(-.01, -.02, 0), log_ratio=None)
        row = replace(first, measured=figures.Interval(-.002, -.01, .04),
                      predictions={**first.predictions, "resident": prediction})
        variant = replace(self.analysis, panels=(rail, dc, replace(rest, held_out=(row, *remaining))))
        with rc_context({"text.parse_math": False}):
            fig_a = figures.figure_a(self.plt, variant, supplement=True)
            fig_a.set_dpi(220)
            fig_a.canvas.draw()
        self.addCleanup(self.plt.close, fig_a)
        ax = fig_a.axes[0]
        for name, value in (("measured", "−0.002000"), ("resident", "−0.010000")):
            lines = _artists(ax.lines)
            mark = lines[f"{first.model}:{name}:nonpositive"]
            self.assertEqual(mark.get_marker(), CARETDOWN)
            self.assertNotIn(f"{first.model}:{name}:centre", lines)
            self.assertEqual(_artists(ax.texts)[f"{first.model}:{name}:nonpositive-value"].get_text(), value)
        self.assertTrue(any("nonpositive centres off the log scale" in label.get_text() for label in fig_a.texts))
        renderer = fig_a.canvas.get_renderer()
        notes = [note.get_window_extent(renderer) for note in fig_a.texts
                 if (note.get_gid() or "").startswith("h1-note-")]
        ticks = [label.get_window_extent(renderer) for label in ax.get_xticklabels()]
        self.assertTrue(notes and ticks)
        self.assertLess(max(note.ymax for note in notes), min(tick.ymin for tick in ticks))
        fig_c = figures.figure_c(self.plt, variant)
        self.addCleanup(self.plt.close, fig_c)
        self.assertTrue(any("undefined log ratios" in label.get_text() for label in fig_c.texts))
        self.assertFalse(_artists(fig_c.axes[2].lines)[f"{first.model}:resident:log-ratio"].get_clip_on())

    def test_commitment_flags_are_disclosed_in_figures_and_sidecar(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            flagged = {**_read("analysis_record.json"), "stage": "heldout", "synthetic": False,
                       "flags": ["bytes.module_changed_after_commitment", "bytes.commitment_not_rebuilt"],
                       "fields_not_rebuilt": ["rival_lines"]}
            _fixture_copy(root, analysis_record=flagged)
            analysis = figures.load_analysis(root)
            fig = figures.figure_a(self.plt, analysis)
            self.addCleanup(self.plt.close, fig)
            labels = [text.get_text() for text in fig.texts]
            self.assertIn("Commitment flags recorded in figure provenance", labels)
            self.assertNotIn("SYNTHETIC", labels)
            output = root / "figures"
            result = _cli(root, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            sidecar = json.loads((output / "figure_provenance.json").read_text())
            self.assertEqual(sidecar["flags"], flagged["flags"])
            self.assertEqual(sidecar["fields_not_rebuilt"], flagged["fields_not_rebuilt"])


if __name__ == "__main__":
    unittest.main()
