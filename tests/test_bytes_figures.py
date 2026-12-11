"""Paper figures exercised against the real analysis's synthetic outputs."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from decimal import Decimal
import hashlib
import importlib.util
from itertools import combinations
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import struct
import sys
import tempfile
import unittest

from scripts import bytes_figures as figures


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/bytes_figures.py"
FIXTURE = ROOT / "tests/fixtures/bytes_figures"
MATPLOTLIB = importlib.util.find_spec("matplotlib") is not None
BOUNDARIES = ("rails", "DC input", "rest")
HEADINGS = ("Rails", "DC input", "Rest")
LINES = {"bytes": "Active-bytes line", "resident": "Resident-size line", "time": "Time line"}
FIT_REASON = "H1 requires complete fit cells"
MOE_POINTS_REASON = "active or resident requires all three MoE points"
NO_ANSWER_FIT = "No active-or-resident answer at this boundary (H1 requires complete fit cells)."
NO_ANSWER_POINTS = "No active-or-resident answer at this boundary because fewer than three MoE models had a point."
BOTH_TEXT = ("At this boundary the bytes line also underpredicts all three MoE models: "
             "each measured interval lay wholly below the resident-size envelope and wholly above the bytes envelope, "
             "so neither line predicts these models within the registered uncertainty.")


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


def _visible_text(fig):
    from matplotlib.text import Text

    return [text for text in fig.findobj(Text) if text.get_visible() and text.get_text()]


COMPACT_WORLDS = ("clean", "mixed", "no-answer-dc", "no-answer-rails", "missing-model",
                  "one-pass", "nonpositive", "long-ratios", "signed-long-ratios", "commitment-flagged")


def _compact_world(directory, world):
    """Exercise the real figure loader with variations on the synthetic JSON."""
    h1, moe, h2, estimates = (_read(name + ".json") for name in ("h1", "moe", "h2", "model_estimates"))
    for boundary in ("rails", "DC input"):
        points = _selected(estimates, boundary)
        held = [p for p in points if p["role"] == "heldout"]
        fit = [p for p in points if p["role"] == "fit"]
        rows = _held_out(h1, boundary)
        answer, = _selected(moe, boundary)
        missing = None
        if world == "mixed":
            miss = answer["misses"][0]
            point = next(p for p in held if p["model"] == miss["model"])
            row = rows[point["model"]]
            check = next(c for c in row["checks"] if c["hypothesis"] == "resident")
            check.update(prediction_lower=check["measured_lower"], predicted=check["measured"],
                         prediction_upper=check["measured_upper"], consistent=True, log_ratio=0.)
            overlaps = [c["hypothesis"] for c in row["checks"] if c["consistent"]]
            row["word"] = overlaps[0] if len(overlaps) == 1 else "unresolved"
            miss["resident_above"] = False
            answer["answer"] = "mixed"
            if boundary == "rails":
                for record in (point, row, miss):
                    record.update(pass_status="one_pass", n_passes=1)
        elif (world, boundary) in {("no-answer-rails", "rails"), ("no-answer-dc", "DC input")}:
            missing = fit[0]
            excluded = _selected(h1, boundary)
            h1 = [r for r in h1 if r not in excluded]
            answer.update(answer="missing", misses=[], reason=FIT_REASON)
        elif world == "missing-model":
            missing = held[0]
            rows[missing["model"]].update(status="missing", word="missing", pass_status="no_pass",
                                          n_passes=0, checks=[])
        elif boundary == "rails" and world == "one-pass":
            for record in (held[0], rows[held[0]["model"]]):
                record.update(pass_status="one_pass", n_passes=1)
        elif boundary == "rails" and world in ("nonpositive", "signed-long-ratios"):
            # Four signed centres in each of two adjacent dense slots. The
            # measured interval crosses zero, the three predictions end below it.
            for point in held[:2]:
                point.update(lower=-1235, e=-1234.567891, upper=.04)
                row = rows[point["model"]]
                row["word"] = "unresolved"
                for i, check in enumerate(row["checks"], 1):
                    check.update(measured_lower=point["lower"], measured=point["e"], measured_upper=point["upper"],
                                 prediction_lower=-i - 1, predicted=-i, prediction_upper=-i + .5,
                                 consistent=True, log_ratio=None)
        if boundary == "rails" and world in ("long-ratios", "signed-long-ratios"):
            # .3g can print a sign, three significant digits, and a signed
            # three-digit exponent for a finite float. Stress adjacent bold slots too.
            for point in held:
                for name, ratio in zip(figures.HYPOTHESES, (1.23e300, 1.23e-300, -1.23e300)):
                    endpoint = (max if ratio > 1 else min)(p[name] for p in fit)
                    point[name] = endpoint * ratio
        if missing is not None:
            missing.update(status="missing", pass_status="no_pass", n_passes=0)
            power, = _selected(h2, boundary)
            labels = power["two_term"]["point_labels"]
            power["two_term"] = {"status": "refused",
                                 "point_labels": [p for p in labels if p["model"] != missing["model"]]}
    record = _read("analysis_record.json")
    if world == "commitment-flagged":
        record["flags"].append("bytes.module_changed_after_commitment")
    _fixture_copy(directory, h1=h1, moe=moe, h2=h2, model_estimates=estimates, analysis_record=record)
    return figures.load_analysis(directory, allow_synthetic=True)


def _rails_content(fig, *, stacked_readings=False):
    """Comparable plot content, independent of canvas size and text placement."""
    ax, = fig.axes
    legend, = fig.legends
    transforms = {id(ax.transData): "data", id(ax.transAxes): "axes", id(ax.get_xaxis_transform()): "x-axis"}
    lines = {}
    for gid, line in _artists(ax.lines).items():
        # The signed caret uses an axes-fraction y. The cut triangle's tip
        # is offset on paper. Its underlying x and y are still data.
        y = None if gid.endswith(":nonpositive") else line.get_ydata(orig=False).tobytes()
        transform = None if gid.endswith(":interval-cut") else transforms[id(line.get_transform())]
        lines[gid] = (line.get_xdata(orig=False).tobytes(), y, transform, line.get_marker(), line.get_color(),
                      line.get_markerfacecolor(), line.get_markeredgecolor(), line.get_markersize(),
                      line.get_visible(), line.get_alpha(), line.get_zorder())
    texts = []
    for t in ax.texts:
        slot = None
        if (t.get_gid() or "").endswith(":nonpositive-value"):
            # Standard readings sit at their series mark within the model's
            # slot. The compact anchor must equal that slot's centre exactly.
            x = t.xy[0]
            slot = x if stacked_readings else min(ax.get_xticks(), key=lambda tick: abs(tick - x))
        texts.append((t.get_gid(), t.get_text(), t.get_color(), slot, t.get_visible(), t.get_alpha()))
    return {
        "lines": lines,
        "collections": [(c.get_gid(), [s.tobytes() for s in c.get_segments()], c.get_colors().tolist(),
                         tuple(c.get_linewidths()), c.get_visible(), c.get_alpha()) for c in ax.collections],
        "patches": [(p.get_bbox().bounds, p.get_facecolor(), p.get_zorder(), p.get_visible(), p.get_alpha())
                    for p in ax.patches],
        "axes text": texts,
        "legend text": [t.get_text() for t in legend.get_texts()],
        "legend handles": [(h.get_marker(), h.get_markersize(), h.get_color(), h.get_fillstyle(),
                            h.get_markerfacecolor(), h.get_markerfacecoloralt(), h.get_markeredgecolor())
                           for h in legend.legend_handles],
        "x limits": ax.get_xlim(), "x ticks": tuple(ax.get_xticks()), "y label": ax.get_ylabel(),
        "major tick labels": [t.get_text() for t in ax.get_yticklabels()],
        "minor ticks": tuple(ax.get_yticks(minor=True)),
        "minor tick labels": [t.get_text() for t in ax.get_yticklabels(minor=True)],
        "figure words": Counter(word for t in fig.texts for word in t.get_text().split()),
    }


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

    def test_h1_rejects_inconsistent_overlap_flags(self):
        h1, estimates = _read("h1.json"), _read("model_estimates.json")
        point = next(row for row in _selected(estimates, "rails") if row["role"] == "heldout")
        row = _held_out(h1, "rails")[point["model"]]
        check = row["checks"][0]
        edge = check["measured_lower"]
        for upper, flag in ((edge, False), (edge - .01, True)):
            with self.subTest(upper=upper, consistent=flag):
                check.update(prediction_lower=upper, predicted=upper, prediction_upper=upper, consistent=flag)
                with self.assertRaisesRegex(ValueError, "consistency flag disagrees"):
                    figures._held_out(point, row, {})

    def test_moe_answer_requires_complete_matching_checks_and_misses(self):
        analysis = figures.load_analysis(FIXTURE, allow_synthetic=True)
        panel = analysis.panels[0]
        (record,) = _selected(_read("moe.json"), "rails")
        moe = [row for row in panel.held_out if row.moe]
        for n in (0, 1, 2):
            with self.subTest(points=n):
                rows = [replace(row, predictions={}) if row in moe[n:] else row for row in panel.held_out]
                misses = [miss for miss in record["misses"] if miss["model"] in {row.model for row in moe[:n]}]
                with self.assertRaisesRegex(ValueError, "all three MoE models"):
                    figures._moe_summary({"answer": "active", "misses": misses}, rows)
                counts, both = figures._moe_summary({"answer": "missing"}, rows)
                self.assertFalse(both)
                self.assertEqual([sum(tally) for tally in counts], [n] * 3)
                variant = replace(analysis, panels=(replace(panel, moe_answer="missing", both_patterns=both,
                                                            held_out=tuple(rows), moe_counts=counts,
                                                            moe_reason=MOE_POINTS_REASON), *analysis.panels[1:]))
                caption = figures.figure_captions(variant)["bytes-h1"]
                self.assertNotIn(BOTH_TEXT, caption)
                self.assertIn(NO_ANSWER_POINTS, caption)
        with self.assertRaisesRegex(ValueError, "resident-first rule"):
            figures._moe_summary({**record, "answer": "mixed"}, panel.held_out)
        first, *remaining = record["misses"]
        with self.assertRaisesRegex(ValueError, "misses disagree"):
            figures._moe_summary({**record, "misses": [{**first, "resident_above": False}, *remaining]}, panel.held_out)

    def test_missing_answer_prints_the_issued_reason(self):
        # Review sol-review-pr1005r2-1204 R4: a boundary without an answer prints why, never "missing".
        analysis = figures.load_analysis(FIXTURE, allow_synthetic=True)
        rails, *others = analysis.panels
        unworded = tuple(replace(row, word="unavailable", predictions={}) for row in rails.held_out)
        cases = {
            FIT_REASON: (replace(rails, moe_answer="missing", moe_reason=FIT_REASON, held_out=unworded,
                                 both_patterns=False), NO_ANSWER_FIT),
            MOE_POINTS_REASON: (replace(rails, moe_answer="missing", moe_reason=MOE_POINTS_REASON,
                                        both_patterns=False), NO_ANSWER_POINTS),
        }
        for reason, (panel, sentence) in cases.items():
            with self.subTest(reason=reason):
                caption = figures.figure_captions(replace(analysis, panels=(panel, *others)))["bytes-h1"]
                self.assertIn(sentence, caption)
                self.assertNotIn("The registered MoE answer is missing", caption)
                self.assertNotIn(BOTH_TEXT, caption)
                if reason == FIT_REASON:
                    self.assertIn("no H1 word", caption)
                    self.assertNotIn("unavailable", caption.split("Held-out readings are ", 1)[1])
        with self.assertRaisesRegex(ValueError, "unknown reason"):
            figures.figure_captions(replace(analysis, panels=(replace(rails, moe_answer="missing"), *others)))
        # The reason is read from the analysis output's MoE row.
        for reason, sentence in ((MOE_POINTS_REASON, NO_ANSWER_POINTS), ("not an issued reason", None)):
            with self.subTest(loaded=reason), tempfile.TemporaryDirectory() as temp:
                moe = _read("moe.json")
                (row,) = _selected(moe, "rails")
                row.update(answer="missing", status="missing", reason=reason)
                row.pop("misses", None)
                _fixture_copy(Path(temp), moe=moe)
                if sentence is None:
                    with self.assertRaisesRegex(ValueError, "unknown reason"):
                        figures.load_analysis(Path(temp), allow_synthetic=True)
                    continue
                loaded = figures.load_analysis(Path(temp), allow_synthetic=True)
                self.assertEqual(loaded.panels[0].moe_reason, reason)
                self.assertIn(sentence, figures.figure_captions(loaded)["bytes-h1"])

    def test_registered_coefficient_rounding_handles_half_width_carry(self):
        interval = figures.Interval(.21, .1101, .3099)
        self.assertEqual(figures._coefficient_text(interval), ["0.21", "0.11", "0.31"])

    def test_directional_sentence_follows_each_boundary(self):
        analysis = figures.load_analysis(FIXTURE, allow_synthetic=True)
        stems = ("bytes-h1", "bytes-h1-dc", "fig-s1-h1-rest")
        for boundary, expected in zip(BOUNDARIES, stems):
            with self.subTest(boundary=boundary):
                panels = tuple(replace(panel, both_patterns=panel.boundary == boundary) for panel in analysis.panels)
                captions = figures.figure_captions(replace(analysis, panels=panels))
                self.assertEqual({stem for stem in stems if BOTH_TEXT in captions[stem]}, {expected})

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

    def test_compact_cli_adds_only_the_rails_triplet(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            standard, compact = root / "standard", root / "compact"
            for out, options in ((standard, ()), (compact, ("--compact-rails",))):
                result = _cli(FIXTURE, out, "--synthetic", *options)
                self.assertEqual(result.returncode, 0, result.stderr)
            expected = {p.name for p in standard.iterdir()}
            extra = {"bytes-h1-compact" + ext for ext in (".pdf", ".png", ".caption.md")}
            self.assertEqual({p.name for p in compact.iterdir()}, expected | extra)
            for name in expected:
                self.assertEqual((standard / name).read_bytes(), (compact / name).read_bytes(), name)
            caption = (compact / "bytes-h1-compact.caption.md").read_text()
            self.assertNotRegex(caption, r"\b(?:Figure|Table)\s+\d")
            standard_caption = (standard / "bytes-h1.caption.md").read_text()
            expected = standard_caption.removeprefix("The rails and DC input panels share the same scale. ")
            note = ("Under each model, readings at or below zero are printed as signed numbers, one row per "
                    "series in top-to-bottom legend order (measured, active bytes, resident size, and time). "
                    "The vertical scale is shared by the full report’s rails and DC-input panels, "
                    "so the strip marked ≤ 0 can be empty.")
            self.assertEqual(caption, expected.replace(" (Figure 4)", "").replace(" MoE counts are ",
                                                                                  f" {note} MoE counts are ", 1))
            raster = (compact / "bytes-h1-compact.png").read_bytes()
            self.assertEqual(struct.unpack(">II", raster[16:24]), (1441, 693))  # Inches at the 220 dpi export.
            vector = (compact / "bytes-h1-compact.pdf").read_bytes()
            self.assertRegex(vector, rb"/MediaBox\s*\[\s*0 0 471\.6 226\.8\s*\]")  # 72 pt/in.

    def test_compact_rails_matches_standard_content_and_has_no_overlap(self):
        import matplotlib

        with tempfile.TemporaryDirectory() as temp, matplotlib.rc_context(
                {**matplotlib.rcParamsDefault, "font.family": "DejaVu Sans", "font.size": figures.PRINT_FONT,
                 "text.parse_math": False}):
            for world in COMPACT_WORLDS:
                with self.subTest(world=world):
                    analysis = _compact_world(Path(temp), world)
                    standard = figures.figure_a(self.plt, analysis)
                    compact = figures.figure_a(self.plt, analysis, compact_rails=True)
                    try:
                        ax, reference = compact.axes[0], standard.axes[0]
                        self.assertEqual(tuple(compact.get_size_inches()), (6.55, 3.15))
                        self.assertEqual(ax.get_yscale(), "log")
                        self.assertEqual(ax.get_ylim(), reference.get_ylim())
                        self.assertEqual(tuple(ax.get_yticks()), tuple(reference.get_yticks()))
                        labels = [label.get_text() for label in ax.get_xticklabels()]
                        self.assertEqual(labels, [label.get_text() for label in reference.get_xticklabels()])
                        self.assertEqual([s.splitlines()[0] for s in labels], [f"M{i}" for i in range(4, 11)])
                        if "long-ratios" in world:
                            self.assertTrue(all("×-1.23e+300" in label for label in labels))
                        self.assertEqual(_rails_content(compact, stacked_readings=True), _rails_content(standard))
                        self.assertEqual(len(ax.patches), 3)
                        self.assertEqual([label.get_fontweight() for label in ax.get_xticklabels()],
                                         ["normal"] * 4 + ["bold"] * 3)
                        compact.set_dpi(220)  # The CLI's PNG export resolution.
                        compact.canvas.draw()
                        for gid, mark in _artists(ax.lines).items():
                            if gid.endswith(":nonpositive"):
                                self.assertEqual(tuple(mark.get_ydata()), (0,), gid)
                        annotations = _artists(ax.texts)
                        for model in analysis.panels[0].held_out:
                            ids = [f"{model.model}:{series}:nonpositive-value"
                                   for series in ("measured", *figures.HYPOTHESES)]
                            readings = [annotations[gid] for gid in ids if gid in annotations]
                            self.assertEqual(readings, sorted(readings, key=lambda t: t.get_window_extent().y0,
                                                              reverse=True), model.model)
                        self._assert_compact_no_overlap(compact)
                    finally:
                        self.plt.close(compact)
                        self.plt.close(standard)

    def _assert_compact_no_overlap(self, fig):
        ax, = fig.axes
        legend, = fig.legends
        renderer = fig.canvas.get_renderer()
        legend_box = legend.get_window_extent(renderer)
        self.assertFalse(legend_box.overlaps(ax.bbox))
        boxes = [(text, text.get_window_extent(renderer)) for text in _visible_text(fig)]
        for (text, box), (other, other_box) in combinations(boxes, 2):
            self.assertFalse(box.overlaps(other_box), (text.get_text(), other.get_text()))
        for text, box in boxes:
            # PRINT_FONT assumes the 6.55 in canvas width. The two-column build places it
            # at that width or slightly smaller, scaling the printed type proportionally.
            self.assertGreaterEqual(text.get_fontsize(), figures.PRINT_FONT, text.get_text())
            self.assertTrue(all(fig.bbox.contains(x, y) for x, y in box.get_points()), text.get_text())
            if text not in legend.get_texts():
                self.assertFalse(box.overlaps(legend_box), text.get_text())
            if (text.get_gid() or "").endswith(":nonpositive-value"):
                # These readings belong inside the signed strip, clear of
                # the separator, carets and cut triangles.
                separator = _artists(ax.lines)["floor-separator"].get_window_extent(renderer)
                self.assertTrue(all(ax.bbox.contains(x, y) for x, y in box.get_points()))
                self.assertLess(box.ymax, separator.ymin, text.get_text())
                for mark in ax.lines:
                    if mark.get_gid():
                        self.assertFalse(box.overlaps(mark.get_window_extent(renderer)), mark.get_gid())
            else:
                self.assertFalse(box.overlaps(ax.bbox), text.get_text())

    @unittest.skipUnless(importlib.util.find_spec("pymupdf"), "PDF text extraction requires PyMuPDF")
    def test_compact_pdf_text_spans_have_no_overlap(self):
        import matplotlib
        import pymupdf

        # Check individual printed lines too. Agg represents a multiline
        # tick label as a single bounding box, and PDF font metrics differ.
        with tempfile.TemporaryDirectory() as temp, matplotlib.rc_context(
                {**matplotlib.rcParamsDefault, "font.family": "DejaVu Sans", "font.size": figures.PRINT_FONT,
                 "pdf.fonttype": 42, "text.parse_math": False}):
            path = Path(temp) / "compact.pdf"
            for world in COMPACT_WORLDS:
                with self.subTest(world=world):
                    analysis = _compact_world(Path(temp), world)
                    fig = figures.figure_a(self.plt, analysis, compact_rails=True)
                    try:
                        fig.savefig(path)
                    finally:
                        self.plt.close(fig)
                    with pymupdf.open(path) as doc:
                        page = doc[0]
                        spans = [span for block in page.get_text("dict")["blocks"]
                                 for line in block.get("lines", []) for span in line["spans"] if span["text"].strip()]
                        stamp = "SYNTHETIC · Commitment flagged" if analysis.record["flags"] else "SYNTHETIC"
                        self.assertIn(stamp, [span["text"] for span in spans])
                        for span in spans:
                            self.assertGreaterEqual(span["size"], figures.PRINT_FONT)
                            self.assertTrue(page.rect.contains(span["bbox"]), span["text"])
                        for first, second in combinations(spans, 2):
                            self.assertFalse(pymupdf.Rect(first["bbox"]).intersects(second["bbox"]),
                                             (first["text"], second["text"]))

    def test_cli_writes_vector_pdfs_pngs_and_provenance_with_repeatable_bytes(self):
        import matplotlib

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outputs = [root / name for name in ("first", "second")]
            expected = {f"{stem}.{ext}" for stem in figures.STEMS for ext in ("pdf", "png")}
            captions = {f"{stem}.caption.md" for stem in figures.STEMS}
            for output in outputs:
                result = _cli(FIXTURE, output, "--synthetic")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual({p.name for p in output.iterdir()}, expected | captions | {"figure_provenance.json"})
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
            for name in captions:
                self.assertEqual((outputs[0] / name).read_bytes(), (outputs[1] / name).read_bytes())
            provenance, repeated = ((path / "figure_provenance.json").read_bytes() for path in outputs)
            self.assertEqual(provenance, repeated)
            record = _read("analysis_record.json")
            self.assertEqual(json.loads(provenance), {
                **record, "matplotlib_version": matplotlib.__version__,
                "bytes_figures_sha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
                "input_sha256": {name: hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest()
                                 for name in figures.REQUIRED_FILES},
                "caption_template_sha256": {
                    name: hashlib.sha256((ROOT / "figures/templates" / name).read_bytes()).hexdigest()
                    for name in ("bytes-h1.caption.md", "bytes-h2.caption.md")},
            })

    def test_h1_draws_boundary_titles_shared_scale_and_exact_intervals(self):
        h1, moe, estimates = _read("h1.json"), _read("moe.json"), _read("model_estimates.json")
        plots = [figures.figure_a(self.plt, self.analysis, boundary=boundary) for boundary in BOUNDARIES]
        self.assertEqual(plots[0].axes[0].get_ylim(), plots[1].axes[0].get_ylim())
        model_ids = {name: f"M{index}" for index, name in enumerate(sorted({p['model'] for p in estimates}), 1)}
        captions = figures.figure_captions(self.analysis)
        for fig in plots:
            self.addCleanup(self.plt.close, fig)
            self.assertEqual(len(fig.axes), 1)
            self.assertIn("SYNTHETIC", [text.get_text() for text in fig.texts])
            self.assertIn("Prediction envelopes propagate dense fit-point uncertainty only.",
                          [line for text in fig.texts for line in text.get_text().splitlines()])
        for fig, boundary, title, stem in zip(plots, BOUNDARIES, HEADINGS,
                                              ("bytes-h1", "bytes-h1-dc", "fig-s1-h1-rest")):
            ax = fig.axes[0]
            self.assertTrue(fig.texts[0].get_text().startswith(title + " ·"))
            self.assertEqual(ax.get_yscale(), "log")
            source = _held_out(h1, boundary)
            keys = _selected(estimates, boundary)
            by_model = {r["model"]: r for r in keys}
            (answer,) = _selected(moe, boundary)
            self._trace_moe_heading(fig, source, answer, captions[stem])
            lines, bars = _artists(ax.lines), _artists(ax.collections)
            for model, row in source.items():
                checks = {check["hypothesis"]: check for check in row["checks"]}
                (tick,) = [label.get_text() for label in ax.get_xticklabels()
                           if label.get_text().splitlines()[0] == model_ids[model]]
                self.assertNotIn(row["word"], tick.splitlines())
                self.assertIn(f"{model_ids[model]} {row['word']}", captions[stem])
                self.assertIn({1: "1 pass", 2: "2 passes"}[row["n_passes"]], tick.splitlines())
                arrows = {"overlapping": "↔", "above": "↑", "below": "↓"}
                ratios = []
                for initial, name in zip("BRT", LINES):
                    fit = [key[name] for key in keys if key["role"] == "fit"]
                    value = by_model[model][name]
                    distance = ("in" if min(fit) <= value <= max(fit) else
                                f"×{value / min(fit, key=lambda x: abs(value - x)):.3g}")
                    ratios.append(f"{initial}{arrows[_direction(checks[name])]}  {distance}")
                self.assertEqual(tick.splitlines()[-3:], ratios)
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

    def _trace_moe_heading(self, fig, h1, answer, caption):
        for artist in _visible_text(fig):
            text = artist.get_text().lower()
            self.assertNotIn("both patterns", text)
            self.assertNotIn("moe answer", text)
            self.assertNotIn("moe counts", text)
        self.assertIn(f"The registered MoE answer is {answer['answer']}.", caption)
        self.assertIn("The registered answer active means the resident-size line is above the measured interval "
                      "for all three MoEs. The rule checks the resident pattern first.", caption)
        self.assertIn("overlap, above and below in that order", caption)
        models = [miss["model"] for miss in answer["misses"]]
        for hypothesis, initial in zip(LINES, "BRT"):
            directions = [_direction(check) for model in models for check in h1[model]["checks"]
                          if check["hypothesis"] == hypothesis]
            for model in models:
                (check,) = [check for check in h1[model]["checks"] if check["hypothesis"] == hypothesis]
                self.assertEqual(_direction(check) == "overlapping", check["consistent"])
            wording = "/".join(str(directions.count(direction))
                               for direction in ("overlapping", "above", "below"))
            self.assertIn(f"{initial} {wording}", caption)
        both = all(m["resident_above"] and m["bytes_below"] for m in answer["misses"])
        self.assertEqual(BOTH_TEXT in caption, both)

    def test_moe_readings_cover_both_patterns_bytes_above_resident_and_time_only(self):
        cases = {
            "precedence": ("active", ("below",) * 3, ("above",) * 3, "below", "neither"),
            "bytesabove": ("active", ("above",) * 3, ("above",) * 3, "above", "neither"),
            "resident": ("resident", ("below",) * 3, ("below", "above", "above"), "below", "neither"),
            "timeonly": ("active", ("below",) * 3, ("above",) * 3, "overlapping", "time"),
            "bytes_tie": ("active", ("endpoint", "below", "below"), ("above",) * 3, "below", "bytes"),
            "resident_tie": ("resident", ("below",) * 3, ("endpoint", "above", "above"), "below", "resident"),
        }
        for scenario, (word, bytes_directions, resident, time_direction, model_word) in cases.items():
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                h1, moe, estimates = _read("h1.json"), _read("moe.json"), _read("model_estimates.json")
                (answer,) = _selected(moe, "rails")
                answer["answer"] = word
                source = _held_out(h1, "rails")
                points = {p["model"]: p for p in _selected(estimates, "rails")}
                first = answer["misses"][0]["model"]
                points[first].update(pass_status="one_pass", n_passes=1)
                source[first].update(pass_status="one_pass", n_passes=1)
                for miss, bytes_direction, resident_direction in zip(answer["misses"], bytes_directions, resident):
                    miss.update(bytes_below=bytes_direction == "below", resident_above=resident_direction == "above")
                    row = source[miss["model"]]
                    dirs = dict(zip(LINES, (bytes_direction, resident_direction, time_direction)))
                    matches = [name for name, direction in dirs.items() if direction in {"endpoint", "overlapping"}]
                    row["word"] = matches[0] if matches else "neither"
                    for check in row["checks"]:
                        direction = dirs[check["hypothesis"]]
                        lo, x, hi = (check[k] for k in ("measured_lower", "measured", "measured_upper"))
                        edges = {"below": (lo * .70, lo * .8, lo * .90), "above": (hi * 1.1, hi * 1.2, hi * 1.3),
                                 "overlapping": (lo, x, hi), "endpoint": (lo * .8, lo * .9, lo)}
                        low, center, high = edges[direction]
                        check.update(prediction_lower=low, predicted=center, prediction_upper=high,
                                     consistent=direction in {"endpoint", "overlapping"}, log_ratio=math.log(x / center))
                directory = Path(temp)
                _fixture_copy(directory, h1=h1, moe=moe, model_estimates=estimates)
                result = figures.load_analysis(directory, allow_synthetic=True)
                fig = figures.figure_a(self.plt, result)
                self.addCleanup(self.plt.close, fig)
                rail = fig.axes[0]
                caption = figures.figure_captions(result)["bytes-h1"]
                self._trace_moe_heading(fig, source, answer, caption)
                model_id = figures._model_ids(result)[first]
                self.assertIn(f"{model_id} {model_word}", caption)
                labels = [label.get_text() for label in rail.get_xticklabels()]
                self.assertEqual(sum(label.startswith(f"{model_id}\n1 pass\n") for label in labels), 1)
                self.assertEqual(_artists(rail.lines)[f"{first}:measured:centre"].get_markerfacecolor(), "white")

    def test_fit_status_is_visible_as_text_inside_and_outside_range(self):
        estimates = _read("model_estimates.json")
        point = next(p for p in _selected(estimates, "rails") if p["role"] == "heldout")
        point.update(bytes=5.6, resident=5.85 * 1.018, time=.0034)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            _fixture_copy(directory, model_estimates=estimates)
            variant = figures.load_analysis(directory, allow_synthetic=True)
            fig = figures.figure_a(self.plt, variant)
            self.addCleanup(self.plt.close, fig)
            fig.canvas.draw()
            (label,) = [label for label in fig.axes[0].get_xticklabels() if label.get_text().startswith("M4\n")]
            self.assertTrue(label.get_visible())
            self.assertEqual([line.split()[-1] for line in label.get_text().splitlines()[-3:]],
                             ["in", "×1.02", "×0.498"])
            self.assertGreater(label.get_window_extent().height, 36)

    def test_h2_draws_primary_power_points_hc3_band_and_registered_intervals(self):
        estimates, h2 = _read("model_estimates.json"), _read("h2.json")
        fig = figures.figure_b(self.plt, self.analysis)
        self.addCleanup(self.plt.close, fig)
        self.assertTrue(any("Descriptive HC3 band" in label.get_text() for label in fig.legends[0].texts))
        caption = figures.figure_captions(self.analysis)["bytes-h2"]
        self.assertIn("descriptive pointwise HC3 fitted-mean band", caption)
        self.assertTrue(any("J per format-derived GB" in label.get_text() for label in fig.texts))
        self.assertTrue(any("conditional on the mapped meter energies" in label.get_text() for label in fig.texts))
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
            printed = re.search(rf"ε = {number}\nHC3 \[{number}, {number}\]", interval)
            self.assertIsNotNone(printed, interval)
            for field, label in zip(("estimate", "lower", "upper"), printed.groups()):
                self.assertTrue(_within_printed_precision(label, epsilon[field]), (boundary, field, label))
            if boundary != "rails":
                offset = re.search(rf"Offset \[{number}, {number}\]", interval)
                self.assertIsNotNone(offset, interval)
                for value, label in zip(epsilon["offset_intervals"], offset.groups()[:2]):
                    self.assertTrue(_within_printed_precision(label, value), (boundary, value, label))
                self.assertNotIn("HC3:", interval)
                self.assertNotIn("Offset:", interval)
                self.assertIn(f"{title} sign decisions are HC3 {epsilon['coefficient_decision']} "
                              f"and offset {epsilon['offset_decision']}.", caption)

    def test_h2_refusal_label_stays_above_the_data(self):
        rail, dc, rest = self.analysis.panels
        fig = figures.figure_b(self.plt, replace(self.analysis, panels=(replace(rail, band=None), dc, rest)))
        self.addCleanup(self.plt.close, fig)
        fig.canvas.draw()
        ax = fig.axes[0]
        refused = _artists(ax.texts)["fit-refused"]
        self.assertEqual(refused.get_text(), "Fit refused")
        self.assertGreater(refused.get_window_extent().ymin, ax.bbox.ymax)

    def test_h2_calls_out_changed_meter_offset_sign(self):
        rail, dc, rest = self.analysis.panels
        band = replace(dc.band, offset=(-.0231, .2469), statistical_decision="positive",
                       offset_decision="contains zero")
        variant = replace(self.analysis, panels=(rail, replace(dc, band=band), rest))
        fig = figures.figure_b(self.plt, variant)
        self.addCleanup(self.plt.close, fig)
        text = _artists(fig.axes[1].texts)["registered-epsilon"].get_text()
        self.assertIn("Offset [-0.02, 0.25]", text)
        caption = figures.figure_captions(variant)["bytes-h2"]
        self.assertIn("DC input sign decisions are HC3 positive and offset contains zero. "
                      "The sign decision changes under meter offset.", caption)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        reading = _artists(fig.axes[1].texts)["registered-epsilon"]
        units = next(label for label in fig.texts if "Format-derived bytes per second" in label.get_text())
        notes = next(label for label in fig.texts if "Fitted association" in label.get_text())
        self.assertGreater(reading.get_window_extent(renderer).ymin, units.get_window_extent(renderer).ymax)
        self.assertGreaterEqual(units.get_window_extent(renderer).ymin - notes.get_window_extent(renderer).ymax,
                                fig.dpi / 72)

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
        prediction = replace(first.predictions["resident"], interval=figures.Interval(0, -.02, 0), log_ratio=None)
        row = replace(first, measured=figures.Interval(-12.345678, -15, .04),
                      predictions={**first.predictions, "resident": prediction})
        variant = replace(self.analysis, panels=(rail, dc, replace(rest, held_out=(row, *remaining))))
        with rc_context({"text.parse_math": False}):
            fig_a = figures.figure_a(self.plt, variant, supplement=True)
            fig_a.set_dpi(220)
            fig_a.canvas.draw()
        self.addCleanup(self.plt.close, fig_a)
        ax = fig_a.axes[0]
        renderer = fig_a.canvas.get_renderer()
        for name, value in (("measured", "−12.345678"), ("resident", "0.000000")):
            lines = _artists(ax.lines)
            mark = lines[f"{first.model}:{name}:nonpositive"]
            self.assertEqual(mark.get_marker(), CARETDOWN)
            self.assertNotIn(f"{first.model}:{name}:centre", lines)
            label = _artists(ax.texts)[f"{first.model}:{name}:nonpositive-value"]
            self.assertEqual(label.get_text(), value)
            self.assertEqual(label.get_rotation(), 90)
            self.assertGreater(label.get_window_extent(renderer).ymin, mark.get_window_extent(renderer).ymax)
        edge = _artists(ax.lines)[f"{first.model}:measured:interval-cut"]
        measured_label = _artists(ax.texts)[f"{first.model}:measured:nonpositive-value"]
        self.assertGreater(edge.get_window_extent(renderer).ymin, measured_label.get_window_extent(renderer).ymax)
        self.assertEqual(edge.get_marker(), "v")
        self.assertEqual(edge.get_markerfacecolor(), "white")
        self.assertNotIn(f"{first.model}:resident:interval", _artists(ax.collections))
        self.assertIn("Intervals entirely at or below zero are omitted", figures.figure_captions(variant)["fig-s1-h1-rest"])
        note = next(label for label in fig_a.texts if "Intervals entirely at or below zero are omitted" in label.get_text())
        tick_bottom = min(tick.get_window_extent(renderer).ymin for tick in ax.get_xticklabels())
        self.assertGreaterEqual(tick_bottom - note.get_window_extent(renderer).ymax, fig_a.dpi / 72)
        separator = _artists(ax.lines)["floor-separator"].get_ydata()[0]
        self.assertTrue(all(ax.transData.transform((0, tick))[1] >= ax.transAxes.transform((0, separator))[1]
                            for tick in ax.get_yticks(minor=False)))
        minor_tick, = ax.yaxis.get_minor_ticks()
        self.assertEqual(minor_tick.label1.get_text(), "≤ 0")
        self.assertEqual(minor_tick.tick1line.get_markersize(), 0)
        self.assertFalse(minor_tick.gridline.get_visible())

        negative = figures.Interval(-.02, -.03, -.01)
        all_negative = replace(rest, held_out=tuple(
            replace(item, measured=negative, predictions={name: replace(pred, interval=negative)
                                                          for name, pred in item.predictions.items()})
            for item in rest.held_out))
        negative_figure = figures.figure_a(self.plt, replace(self.analysis, panels=(rail, dc, all_negative)),
                                           supplement=True)
        self.addCleanup(self.plt.close, negative_figure)
        negative_figure.set_dpi(144)
        negative_figure.canvas.draw()
        axis = negative_figure.axes[0].yaxis
        label, = axis.get_minorticklabels()
        renderer = negative_figure.canvas.get_renderer()
        self.assertEqual(label.get_text(), "≤ 0")
        self.assertEqual(len(axis.get_majorticklabels()), 0)
        self.assertGreaterEqual(axis.label.get_window_extent(renderer).xmin, 0)
        self.assertLess(axis.label.get_window_extent(renderer).xmax, label.get_window_extent(renderer).xmin)
        fig_c = figures.figure_c(self.plt, variant)
        self.addCleanup(self.plt.close, fig_c)
        self.assertTrue(any("right axis are undefined" in label.get_text() for label in fig_c.texts))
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
            self.assertIn("Commitment flagged", labels)
            self.assertNotIn("SYNTHETIC", labels)
            output = root / "figures"
            result = _cli(root, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            sidecar = json.loads((output / "figure_provenance.json").read_text())
            self.assertEqual(sidecar["flags"], flagged["flags"])
            self.assertEqual(sidecar["fields_not_rebuilt"], flagged["fields_not_rebuilt"])

    def test_print_size_marker_legends_and_long_model_labels(self):
        rail, dc, rest = self.analysis.panels
        names = {row.model: f"Example-{i}.q4_k_m-30B-A3B-Instruct-2507"
                 for i, row in zip((1, 2, 10, 12, 3, 11, 15), rail.held_out)}
        variant = replace(self.analysis, panels=tuple(
            replace(panel, held_out=tuple(replace(row, model=names[row.model]) for row in panel.held_out),
                    power_points=tuple(replace(point, model=names.get(point.model, point.model))
                                       for point in panel.power_points))
            for panel in (rail, dc, rest)))
        captions = figures.figure_captions(variant)
        for i, name in enumerate(names.values(), 4):
            self.assertIn(f"M{i} {name}", captions["bytes-h1"])
            self.assertIn(f"M{i} {name}", captions["bytes-h2"])
        for make, options in ((figures.figure_a, {}), (figures.figure_a, {"boundary": "DC input"}),
                              (figures.figure_a, {"supplement": True}), (figures.figure_b, {}),
                              (figures.figure_c, {})):
            fig = make(self.plt, variant, **options)
            self.addCleanup(self.plt.close, fig)
            width, height = fig.get_size_inches()
            self.assertLessEqual(width, 7.0)
            self.assertLessEqual(height, .48 * (11 - 2 * .85))
            scale = min(.97 * (8.5 - 2 * .85) / width, .48 * (11 - 2 * .85) / height)
            live = _visible_text(fig)
            self.assertGreaterEqual(min(text.get_fontsize() for text in live) * scale, 7.0)
            markers = [line.get_markersize() for ax in fig.axes for line in ax.lines
                       if line.get_marker() not in (None, "None", "none", "")]
            self.assertGreaterEqual(min(markers) * scale, 4.0)
            if make is not figures.figure_b:
                for handle in fig.legends[0].get_lines():
                    if handle.get_label() != "Measured":
                        self.assertEqual(handle.get_fillstyle(), "left")
            fig.set_dpi(144)
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            for text in _visible_text(fig):
                bbox = text.get_window_extent(renderer)
                self.assertTrue(all(fig.bbox.contains(x, y) for x, y in bbox.get_points()), text.get_text())
            for ax in fig.axes:
                bounds = [label.get_window_extent(renderer) for label in ax.get_xticklabels() if label.get_text()]
                self.assertTrue(all(left.xmax < right.xmin for left, right in zip(bounds, bounds[1:])))


if __name__ == "__main__":
    unittest.main()
