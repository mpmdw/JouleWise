#!/usr/bin/env python3
"""Draw the one-column prediction recipe from the brief's Appendix A example."""

from dataclasses import dataclass
from itertools import combinations, product
from math import hypot
from statistics import linear_regression
from xml.sax.saxutils import escape

if __package__:
    from .build_fig_p1s_overlap_floor import Figure, write_figure
else:
    from build_fig_p1s_overlap_floor import Figure, write_figure


# paper1-brief-rails-and-bytes.md, Study 2 synthetic worked example.
# Each predictor has three fit values and one held-out value.
BYTES = (1.2322, 2.6027, 4.5974), 1.9378
RESIDENT = (0.9680, 2.2629, 4.6077), 17.1746
TIME = (2.37 / 512, 4.48 / 512, 7.70 / 512), 5.55 / 512
FIT_ENERGY = (0.030, 0.045, 0.066)
TEST_ENERGY = 0.038
HALF_WIDTH = 0.001
FIT_MODELS = ("1.7B", "4B", "8B")
TEST_MODEL = "30B-A3B"

INK = "#111111"
NAVY = "#1f4e79"
BLUE = "#1668ab"
SLATE = "#334155"
OFFSET = 0.014
HIGHLIGHT = (1, 0, 1)


@dataclass(frozen=True)
class Panel:
    xlim: tuple[float, float]
    ylim: tuple[float, float]
    top: float
    bottom: float
    left: float = 26
    right: float = 232

    def x(self, value):
        low, high = self.xlim
        return self.left + (self.right - self.left) * (value - low) / (high - low)

    def y(self, value):
        low, high = self.ylim
        return self.bottom - (self.bottom - self.top) * (value - low) / (high - low)


FULL = Panel((0.8, 5.0), (0.025, 0.072), 21, 72)
ZOOM = Panel((1.75, 2.12), (0.0345, 0.0410), 94, 172)


def interval(center):
    return center - HALF_WIDTH, center + HALF_WIDTH


def fitted_lines(xs):
    endpoints = [interval(center) for center in FIT_ENERGY]
    return {
        bits: linear_regression(xs, [pair[i] for pair, i in zip(endpoints, bits, strict=True)])
        for bits in product((0, 1), repeat=len(xs))
    }


def prediction_range(lines, value):
    predictions = [m * value + c for m, c in lines.values()]
    return min(predictions), max(predictions)


class RecipeFigure(Figure):
    """Use point coordinates at column width with the brief's SVG primitives."""

    def __init__(self):
        self.parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="3.30in" height="2.95in" '
            'viewBox="0 0 237.6 212.4" role="img" aria-labelledby="title">',
            '<title id="title">Synthetic prediction envelope from invented energies</title>',
            """<style>
text{font-family:Helvetica,Arial,"Liberation Sans",sans-serif;font-size:7.5px}
.axis{stroke:#475569;stroke-width:.55}
.leader{stroke:#475569;stroke-width:.5}
.guide{stroke:#78909c;stroke-width:.7;stroke-dasharray:1 1.6}
</style>""",
            '<rect width="237.6" height="212.4" fill="#fff"/>',
        ]

    def label(self, x, y, content, *, anchor="start", color=INK, bold=False):
        weight = ' font-weight="700"' if bold else ""
        self.parts.append(
            f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" fill="{color}"{weight}>'
            f'{escape(content)}</text>'
        )

    def bar(self, panel, px, bounds, color=INK):
        lo, hi = bounds
        top, bottom = panel.y(hi), panel.y(lo)
        cy = (top + bottom) / 2
        if panel is FULL:
            self.rect(px - 2.5, top - .8, 5, bottom - top + 1.6, "", 'fill="#fff"')
            width, cap, radius = .65, 2, .9
        else:
            width, cap, radius = 1.6, 3.6, 2.4
        stroke = f'stroke="{color}" stroke-width="{width}"'
        self.line(px, top, px, bottom, "", stroke)
        for level in (top, bottom):
            self.line(px - cap, level, px + cap, level, "", stroke)
        if color == BLUE:
            self.rect(px - radius, cy - radius, 2 * radius, 2 * radius, "", f'fill="#fff" {stroke}')
        else:
            self.dot(px, cy, color, radius)


def draw_lines(fig, panel, lines):
    # Between crossings the same two lines bound the prediction band.
    left, right = panel.xlim
    xs = {left, right}
    for (m, c), (n, d) in combinations(lines.values(), 2):
        if m != n:
            crossing = (d - c) / (m - n)
            if left < crossing < right:
                xs.add(round(crossing, 12))
    lower, upper = [], []
    for value in sorted(xs):
        lo, hi = prediction_range(lines, value)
        lower.append(f"{panel.x(value):g},{panel.y(lo):g}")
        upper.append(f"{panel.x(value):g},{panel.y(hi):g}")
    points = " ".join(lower + upper[::-1])
    fig.parts.append(f'<polygon points="{points}" fill="#d9eaf7" opacity=".45"/>')

    # Center a navy dash on the guide so that all eight strokes are visible there.
    for bits in sorted(lines, key=lambda key: key == HIGHLIGHT):
        m, c = lines[bits]
        y1, y2 = panel.y(m * left + c), panel.y(m * right + c)
        dash = ""
        if bits == HIGHLIGHT:
            color, width = NAVY, 1.2 if panel is FULL else 1.3
            distance = hypot(panel.x(BYTES[1]) - panel.left, panel.y(m * BYTES[1] + c) - y1)
            dash = f' stroke-dasharray="5 2" stroke-dashoffset="{(2.5 - distance) % 7:g}"'
        elif panel is FULL:
            color, width = "#78909c", .7
        elif all(bits) or not any(bits):
            color, width = "#546e7a", .9
        else:
            color, width = "#8fa3b0", .75
        fig.line(panel.left, y1, panel.right, y2, "", f'stroke="{color}" stroke-width="{width}"{dash}')


def draw_axes(fig, panel):
    fig.line(panel.left, panel.top, panel.left, panel.bottom)
    fig.line(panel.left, panel.bottom, panel.right, panel.bottom)
    if panel is FULL:
        xticks, xplaces = range(1, 6), 0
        yticks, yplaces = range(3, 8, 2), 2
    else:
        xticks, xplaces = range(18, 22), 1
        yticks, yplaces = range(35, 42, 2), 3
    for tick in xticks:
        value = tick / 10**xplaces
        px = panel.x(value)
        fig.line(px, panel.bottom, px, panel.bottom + 1.7)
        fig.label(px, panel.bottom + 9.5, f"{value:.{xplaces}f}", anchor="middle")
    for tick in yticks:
        value = tick / 10**yplaces
        py = panel.y(value)
        fig.line(panel.left - 2, py, panel.left, py)
        fig.label(panel.left - 4, py + 2.5, f"{value:.{yplaces}f}", anchor="end")


def draw_zoom_box(fig):
    left, right = map(FULL.x, ZOOM.xlim)
    bottom, top = map(FULL.y, ZOOM.ylim)
    fig.parts.append(
        f'<rect id="zoom-box" x="{left}" y="{top}" width="{right-left}" height="{bottom-top}" '
        'fill="none" stroke="#475569" stroke-width=".8" stroke-dasharray="2 1.4"/>'
    )
    for start, end in ((left, ZOOM.left), (right, ZOOM.right)):
        fig.line(start, bottom, end, ZOOM.top, "",
                 'stroke="#94a3b8" stroke-width=".6" stroke-dasharray="3 2"')
    # Keep the connectors behind the tick labels and panel heading.
    fig.rect(FULL.x(4) - 3, 75, 6, 8.5, "", 'fill="#fff"')
    fig.rect(45, 83.6, 161, 8.6, "", 'fill="#fff"')


def draw_full(fig, lines):
    x, y = FULL.x, FULL.y
    fig.label(235, 7.8, "SYNTHETIC — INVENTED ENERGIES", color="#8a4b00", bold=True, anchor="end")
    fig.label(2, 7.8, "Decode energy")
    fig.label(2, 16.5, "per pass (J/pass)")
    fig.label(71, 16.5, "(a) Three fit intervals (full range)", bold=True)
    fig.parts.extend([
        f'<defs><clipPath id="full"><rect x="{FULL.left}" y="{FULL.top}" '
        f'width="{FULL.right - FULL.left}" height="{FULL.bottom - FULL.top}"/></clipPath></defs>',
        '<g clip-path="url(#full)">',
    ])
    draw_lines(fig, FULL, lines)
    fig.parts.append("</g>")
    draw_zoom_box(fig)
    draw_axes(fig, FULL)
    fig.label(FULL.right, 68, "b (GB)", anchor="end")
    power = str(len(FIT_ENERGY)).translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))
    choices = len(interval(FIT_ENERGY[0]))
    fig.label(31, 29, f"{choices}{power} = {len(lines)} least-squares lines", color=NAVY)
    fig.label(31, 38, "(all low/high endpoint triples)", color=NAVY)
    m, c = lines[HIGHLIGHT]
    target = 3.18
    fig.line(133, 37, x(target), y(m * target + c) - 1.4, "leader")
    # Label offsets and leader endpoints relative to the three fit centers.
    offsets = ((0, -13, 0, -10), (24, 10, 6, 6), (-1, 15, 0, 7))
    for i, (value, energy, model, (dx, dy, lx, ly)) in enumerate(
        zip(BYTES[0], FIT_ENERGY, FIT_MODELS, offsets, strict=True), start=1
    ):
        fig.bar(FULL, x(value), interval(energy))
        fig.label(x(value) + dx, y(energy) + dy, f"Fit {i} ({model})", anchor="middle")
        fig.line(x(value), y(energy) + (3 if dy > 0 else -3),
                 x(value) + lx, y(energy) + ly, "leader")


def draw_zoom(fig, lines):
    x, y = ZOOM.x, ZOOM.y
    test = BYTES[1]
    fig.label(46, 90, f"(b) Zoom at test b = {test:.4f} GB ({TEST_MODEL})", bold=True)
    fig.line(x(test), ZOOM.top, x(test), ZOOM.bottom, "guide")
    pred = prediction_range(lines, test)
    measured = interval(TEST_ENERGY)
    low, high = max(pred[0], measured[0]), min(pred[1], measured[1])
    assert low <= high
    # Offsets are for display only. Both intervals refer to the exact same b.
    px, mx = x(test - OFFSET), x(test + OFFSET)
    draw_lines(fig, ZOOM, lines)
    fig.rect(px, y(high), mx - px, y(low) - y(high), "", 'fill="#94a3b8" opacity=".25"')
    draw_axes(fig, ZOOM)
    fig.bar(ZOOM, px, pred, BLUE)
    fig.bar(ZOOM, mx, measured)
    fig.label(32, 104, "Predicted envelope", color=BLUE)
    fig.label(32, 113, f"[{pred[0]:.6f}, {pred[1]:.6f}]", color=BLUE)
    fig.line(108, 114, px - 2, y(pred[1]) - 1, "", f'stroke="{BLUE}" stroke-width=".7"')
    fig.label(139, 104, "overlap", color=SLATE)
    fig.line(142, 106, x(test) + 1, y(high), "leader")
    fig.label(146, 159, "Invented measurement")
    fig.label(146, 168, f"[{measured[0]:.3f}, {measured[1]:.3f}]")
    fig.line(mx + 1, y(measured[0]) + 1, 144, 155, "leader")
    m, c = lines[HIGHLIGHT]
    target = 2.036
    selected = sum(bits == HIGHLIGHT for bits in lines)
    fig.label(230, 139, f"{selected} of {len(lines)} lines", color=NAVY, anchor="end")
    fig.label(230, 148, f"(need not hit all {len(FIT_ENERGY)} fits)", color=NAVY, anchor="end")
    fig.line(189, 136, x(target), y(m * target + c), "", f'stroke="{NAVY}" stroke-width=".65"')
    fig.label((ZOOM.left + ZOOM.right) / 2, 190, "Active bytes per forward pass, b (GB)",
              anchor="middle")


def draw():
    fig = RecipeFigure()
    lines = fitted_lines(BYTES[0])
    draw_full(fig, lines)
    draw_zoom(fig, lines)
    resident, time = (prediction_range(fitted_lines(xs), held)[0] for xs, held in (RESIDENT, TIME))
    assert min(resident, time) > interval(TEST_ENERGY)[1]
    fig.line(2, 193, 235.6, 193, "", 'stroke="#cbd5e1" stroke-width=".5"')
    fig.label(118.8, 201, "Overlaps → bytes", color=NAVY, bold=True, anchor="middle")
    fig.label(118.8, 210, f"(Resident size starts at {resident:.6f}, Time at {time:.6f} — both above)",
              color=SLATE, anchor="middle")
    return fig.svg()


if __name__ == "__main__":
    write_figure(draw, "fig_p1s_envelope_recipe.svg")
