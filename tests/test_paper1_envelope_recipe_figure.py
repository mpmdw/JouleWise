"""Check the one-column synthetic prediction example against Appendix A."""

from itertools import combinations, product
import math
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree

from docs.paper.paper1.figures import build_fig_p1s_envelope_recipe as recipe
from tests.test_paper1_short_figures import SVG, box


FIGURE = Path(recipe.__file__).with_name("fig_p1s_envelope_recipe.svg")
PAPER = FIGURE.parents[1] / "paper1-brief-rails-and-bytes.md"


def independent_predictions(xs, held):
    # Solve the normal equations directly, independently of linear_regression.
    sx = sum(xs)
    sxx = sum(x * x for x in xs)
    predictions = {}
    for ends in product((-0.001, 0.001), repeat=3):
        ys = [e + delta for e, delta in zip((0.030, 0.045, 0.066), ends, strict=True)]
        sy = sum(ys)
        sxy = sum(x * y for x, y in zip(xs, ys, strict=True))
        slope = (3 * sxy - sx * sy) / (3 * sxx - sx * sx)
        key = tuple(int(delta > 0) for delta in ends)
        predictions[key] = (sy - slope * sx) / 3 + slope * held
    return predictions


def printed_values():
    root = ElementTree.parse(FIGURE).getroot()
    labels = ["".join(node.itertext()) for node in root.iter(SVG + "text")]
    envelope = labels[labels.index("Predicted envelope") + 1]
    note, = (label for label in labels if label.startswith("(Resident size starts at "))
    resident, time = re.fullmatch(
        r"\(Resident size starts at ([\d.]+), Time at ([\d.]+) — both above\)", note
    ).groups()
    return envelope, resident, time


class EnvelopeRecipeTest(unittest.TestCase):
    def test_svg_matches_builder(self):
        self.assertEqual(FIGURE.read_bytes(), recipe.draw())

    def test_independent_fits_and_printed_values(self):
        expected = []
        for xs, held, predictor in (
            ((1.2322, 2.6027, 4.5974), 1.9378, recipe.BYTES),
            ((0.9680, 2.2629, 4.6077), 17.1746, recipe.RESIDENT),
            ((2.37 / 512, 4.48 / 512, 7.70 / 512), 5.55 / 512, recipe.TIME),
        ):
            predictions = independent_predictions(xs, held)
            bounds = min(predictions.values()), max(predictions.values())
            fit, test = predictor
            lines = recipe.fitted_lines(fit)
            for key, value in predictions.items():
                slope, intercept = lines[key]
                self.assertTrue(math.isclose(slope * test + intercept, value, rel_tol=1e-6), key)
            actual = recipe.prediction_range(lines, test)
            for a, b in zip(actual, bounds, strict=True):
                self.assertTrue(math.isclose(a, b, rel_tol=1e-6), (a, b))
            expected.append(bounds)
        (lo, hi), (resident, _), (time, _) = expected
        self.assertEqual(printed_values(), (f"[{lo:.6f}, {hi:.6f}]", f"{resident:.6f}", f"{time:.6f}"))

    def test_printed_values_in_appendix_a_example(self):
        paper = PAPER.read_text(encoding="utf-8")
        appendix = paper.split("## Appendix A.", 1)[1].split("\n## ", 1)[0]
        example, = (p for p in appendix.split("\n\n")
                    if p.startswith("**Study 2 synthetic worked example"))
        envelope, resident, time = printed_values()
        self.assertIn(envelope, example)
        self.assertIn(f"[{resident}, ", example)
        self.assertIn(f"[{time}, ", example)

    def test_zoom_box_tracks_zoom_axes_exactly(self):
        root = ElementTree.parse(FIGURE).getroot()
        rect = root.find(f"{SVG}rect[@id='zoom-box']")
        full, zoom = recipe.FULL, recipe.ZOOM
        left, right = map(full.x, zoom.xlim)
        bottom, top = map(full.y, zoom.ylim)
        drawn = tuple(float(rect.attrib[key]) for key in ("x", "y", "width", "height"))
        self.assertEqual(drawn, (left, top, right - left, bottom - top))

    def test_column_text_size_and_bounds(self):
        root = ElementTree.parse(FIGURE).getroot()
        _, _, width, height = map(float, root.attrib["viewBox"].split())
        self.assertEqual((width, height), (237.6, 212.4))
        self.assertEqual((root.get("width"), root.get("height")), ("3.30in", "2.95in"))
        css = root.findtext(SVG + "style")
        sizes = {name: float(size) for name, size in
                 re.findall(r"(text|\.\w+)\{[^}]*?font-size:([\d.]+)px", css)}
        boxes = []
        for label in root.iter(SVG + "text"):
            self.assertNotIn("transform", label.attrib)
            size = sizes.get("." + label.get("class", ""), sizes["text"])
            size = float(label.get("font-size", str(size)).removesuffix("px"))
            content = "".join(label.itertext())
            self.assertGreaterEqual(size * 3.30 * 72 / width, 7.5, content)
            bounds = box(label, size, label.get("font-weight") in {"bold", "700"})
            self.assertTrue(0 <= bounds[0] < bounds[2] <= width, (content, bounds))
            self.assertTrue(0 <= bounds[1] < bounds[3] <= height, (content, bounds))
            boxes.append((bounds, content))
        for (a, first), (b, second) in combinations(boxes, 2):
            overlaps = max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])
            self.assertFalse(overlaps, f"{first!r} {a} overlaps {second!r} {b}")
