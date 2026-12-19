#!/usr/bin/env python3
"""Draw the brief's illustrative overlap allocation and floor gates."""

import argparse
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class Printed:
    """A printed literal, with its source and the consuming brief's line."""

    text: str
    source_line: int
    brief_line: int
    source_file: str = "paper1-short.md"
    monospace: bool = False

    @property
    def value(self):
        return Decimal(self.text)

    def svg(self):
        style = ' class="code"' if self.monospace else ""
        return (f'<tspan data-source="{self.source_file}:{self.source_line}" '
                f'data-brief-line="{self.brief_line}"{style}>{escape(self.text)}</tspan>')


@dataclass(frozen=True)
class Code:
    text: str

    def svg(self):
        return f'<tspan class="code">{escape(self.text)}</tspan>'


class Figure:
    """Shared SVG drawing primitives for the brief figures."""

    def __init__(self, title, height):
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{height}" '
            f'viewBox="0 0 900 {height}" role="img" aria-labelledby="title">',
            f'<title id="title">{escape(title)}</title>',
            """<style>
text{font-family:Helvetica,Arial,sans-serif;font-size:14px;fill:#1a1a1a}
.heading{font-size:17px;font-weight:bold}.bold{font-weight:bold}
.note{fill:#4a5568}.code{font-family:monospace}.warning{fill:#993b17;font-weight:bold}
.card{fill:#f7f9fb;stroke:#cbd5e0}.white{fill:#fff;stroke:#cbd5e0}
.blue{fill:#dbe8f7;stroke:#2b6cb0}.orange{fill:#fff6ea;stroke:#c05621}
.green{fill:#dcf2e3;stroke:#2f855a}.red{fill:#fde2e2;stroke:#c53030}
.axis,.edge,.guide,.arrow,.dash{fill:none}
.axis{stroke:#4a5568;stroke-width:1.1}.edge{stroke:#1a1a1a;stroke-width:1.5}
.guide{stroke:#e2e8f0}.dash{stroke:#4a5568;stroke-dasharray:4 3}
.arrow{stroke:#4a5568;stroke-width:1.5;marker-end:url(#arrow)}
</style>
<defs>
<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7"
 orient="auto"><path d="M0 0 L10 5 L0 10 Z" fill="#4a5568"/></marker>
<pattern id="hatch" patternUnits="userSpaceOnUse" width="7" height="7" patternTransform="rotate(45)">
<path d="M0 0 V7" stroke="#c53030" stroke-width="1.4" opacity=".45"/></pattern>
</defs>""",
            f'<rect width="900" height="{height}" fill="#fff"/>',
        ]

    def label(self, x, y, *parts, style="", anchor="start"):
        content = "".join(escape(part) if isinstance(part, str) else part.svg() for part in parts)
        self.parts.append(
            f'<text x="{x:g}" y="{y:g}" class="{style}" text-anchor="{anchor}">{content}</text>'
        )

    def rect(self, x, y, width, height, style="", attributes=""):
        self.parts.append(
            f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
            f'class="{style}" {attributes}/>'
        )

    def line(self, x1, y1, x2, y2, style="axis", attributes=""):
        self.parts.append(
            f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" class="{style}" {attributes}/>'
        )

    def dot(self, x, y, color, radius=3.5):
        self.parts.append(f'<circle cx="{x:g}" cy="{y:g}" r="{radius:g}" fill="{color}"/>')

    def path(self, points, attributes):
        self.parts.append(f'<path d="{points}" {attributes}/>')

    def svg(self):
        return "\n".join([*self.parts, "</svg>", ""]).encode("utf-8")


def write_figure(draw, filename):
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = Path(__file__).resolve().with_name(filename)
    generated = draw()
    if args.check:
        if output.read_bytes() != generated:
            parser.exit(1, f"{output.name} differs from the generated SVG\n")
    else:
        output.write_bytes(generated)


RECORD = Printed("100", 116, 25)  # paper1-short.md:116, record duration in ms
POWER = Printed("40", 116, 25)  # paper1-short.md:116, record average in W
EDGE = Printed("46", 116, 25)  # paper1-short.md:116, phase-edge offset in ms
SHIFT = Printed("46", 122, 25)  # paper1-short.md:122, earlier phase-edge shift in ms
PREFILL = Printed("1.84", 116, 25)  # paper1-short.md:116, prefill allocation in J
DECODE = Printed("2.16", 116, 25)  # paper1-short.md:116, decode allocation in J
PREFILL_S = Printed("0.046", 116, 25)  # paper1-short.md:116, prefill overlap in seconds
DECODE_S = Printed("0.054", 116, 25)  # paper1-short.md:116, decode overlap in seconds
TRANSFER = Printed("1.84", 122, 25)  # paper1-short.md:122, energy reallocated in J
CORNERS = Printed("2ⁿ", 155, 40)  # paper1-short.md:155, number of timing corners
MODEL_A = Printed("1.0", 161, 29)  # paper1-short.md:161, smaller model floor in J
MODEL_B = Printed("1.4", 161, 29)  # paper1-short.md:161, larger model floor in J
BELOW_FLOOR = Printed("1.2", 161, 29)  # paper1-short.md:161, gated contrast in J
ABOVE_FLOOR = Printed("2.0", 161, 29)  # paper1-short.md:161, contrast that proceeds in J


def draw_overlap(figure):
    x0, x1 = 63, 422
    y0, height_per_watt = 193, 2
    edge = x0 + (x1 - x0) * float(EDGE.value / RECORD.value)
    earlier = x0 + (x1 - x0) * float((EDGE.value - SHIFT.value) / RECORD.value)
    top = y0 - height_per_watt * float(POWER.value)

    figure.label(28, 36, "(a) Time-overlap split on a", style="heading")
    figure.label(28, 55, "straddling power record", style="heading")
    figure.label(x0, 80, "Power (W)", style="note")
    figure.label(x1, 80, "Record average: ", POWER, " W", anchor="end")
    figure.label(edge, 102, "CPU-stamped phase edge (", EDGE, " ms)", anchor="middle")
    figure.rect(x0, top, edge - x0, y0 - top, "blue")
    figure.rect(edge, top, x1 - edge, y0 - top, "orange")
    figure.rect(earlier, top, edge - earlier, y0 - top, attributes='fill="url(#hatch)"')
    figure.line(x0, top, x1, top, "dash")
    figure.line(edge, top, edge, y0, "edge")
    figure.line(x0, top, x0, y0, "dash")
    figure.line(x0, y0, x1, y0)
    figure.dot(edge, top, "#1a1a1a")

    for left, right, phase, duration, energy in (
        (x0, edge, "Prefill share", PREFILL_S, PREFILL),
        (edge, x1, "Decode share", DECODE_S, DECODE),
    ):
        center = (left + right) / 2
        figure.rect(center - 60, 123, 120, 59, attributes='rx="4" fill="#fff" opacity=".92"')
        figure.label(center, 141, phase, style="bold", anchor="middle")
        figure.label(center, 158, duration, " s × ", POWER, " W", anchor="middle")
        figure.label(center, 175, energy, " J", anchor="middle")

    figure.label(x0, 211, "Record start", style="note")
    figure.label(x1, 211, "End (", RECORD, " ms)", anchor="end", style="note")
    figure.label((x0 + x1) / 2, 211, "Time within record (ms)", anchor="middle")
    figure.line(edge, 225, earlier, 225, "arrow")
    figure.label(x0, 247, SHIFT, " ms earlier edge moves ", TRANSFER, " J to decode (hatched slice).")
    figure.label(28, 271, "Allocation assumes constant power within the record.", style="note")


def draw_corners(figure):
    x0, x1, y0, y1 = 492, 647, 97, 175
    left, right, top, bottom = 515, 630, 97, 163
    figure.label(470, 58, "Corner widening", style="bold")
    figure.label(470, 78, "Second run ± timing bound")
    figure.line(x0, y0, x0, y1)
    figure.line(x0, y1, x1, y1)
    figure.rect(left, top, right - left, bottom - top, "blue", 'stroke-dasharray="4 3"')
    for x, y in ((left, bottom), (right, top), (right, bottom)):
        figure.dot(x, y, "#2b6cb0")
    figure.dot(left, top, "#c53030")
    figure.parts.append(f'<circle cx="{left}" cy="{top}" r="7" fill="none" stroke="#c53030"/>')
    middle = (left + right) / 2
    figure.dot(middle, (top + bottom) / 2, "#1a1a1a")
    figure.label(middle, 152, "Observed point", anchor="middle")
    figure.label(470, 194, "First run ± timing bound")
    figure.rect(470, 205, 13, 10, "blue", 'stroke-dasharray="3 2"')
    figure.label(490, 215, "Admitted timing box")
    figure.dot(476, 231, "#2b6cb0")
    figure.label(490, 236, CORNERS, " corners evaluated")
    figure.dot(476, 252, "#c53030")
    figure.label(490, 257, "Worst corner: max point floor")
    figure.label(470, 276, "Timing box not to scale", style="note")


def diamond(figure, x, y):
    figure.path(f"M{x:g} {y - 5:g} l5 5 -5 5 -5 -5 Z", 'fill="#c05621"')


def draw_gate(figure):
    left, right, y = 681, 875, 124

    def position(amount):
        return left + (right - left) * float(amount / Decimal("2.4"))

    smaller, applicable = (position(item.value) for item in (MODEL_A, MODEL_B))
    figure.label(left, 58, "Applicable floor", style="bold")
    figure.label(left, 78, "Larger of the model floors")
    figure.rect(left, 100, applicable - left, y - 100, "red")
    figure.line(left, y, right, y)
    figure.line(smaller, 94, smaller, 136, "dash")
    figure.line(applicable, 94, applicable, 136, attributes='style="stroke:#c53030;stroke-width:2"')
    diamond(figure, position(BELOW_FLOOR.value), y)
    figure.dot(position(ABOVE_FLOOR.value), y, "#2f855a", radius=4)
    figure.label((left + right) / 2, 151, "|d̄| (J)", anchor="middle")
    figure.line(left, 168, left + 15, 168, "dash")
    figure.label(left + 22, 173, "Model A floor (", MODEL_A, " J)")
    figure.line(left, 188, left + 15, 188, attributes='style="stroke:#c53030;stroke-width:2"')
    figure.label(left + 22, 193, "Model B (", MODEL_B, " J) applies")
    figure.rect(left, 202, 14, 11, "red")
    figure.label(left + 22, 213, Code("not_resolvable"), " zone")
    diamond(figure, left + 7, 228)
    figure.label(left + 22, 233, BELOW_FLOOR, " J: ", Code("not_resolvable"))
    figure.dot(left + 7, 249, "#2f855a", radius=4)
    figure.label(left + 22, 254, ABOVE_FLOOR, " J: proceeds to test")


def draw():
    assert EDGE.value / 1000 == PREFILL_S.value
    assert (RECORD.value - EDGE.value) / 1000 == DECODE_S.value
    assert POWER.value * PREFILL_S.value == PREFILL.value
    assert POWER.value * DECODE_S.value == DECODE.value
    assert POWER.value * SHIFT.value / 1000 == TRANSFER.value

    figure = Figure("Illustrative overlap allocation, corner widening and floor gating", 320)
    figure.rect(16, 16, 420, 272, "card", 'rx="6"')
    figure.rect(456, 16, 428, 272, "card", 'rx="6"')
    figure.label(470, 36, "(b) Timing corners and applicable floor", style="heading")
    figure.line(671, 47, 671, 276, "guide")
    draw_overlap(figure)
    draw_corners(figure)
    draw_gate(figure)
    figure.label(450, 309, "Illustrative schematic, no measured data.", style="note", anchor="middle")
    return figure.svg()


if __name__ == "__main__":
    write_figure(draw, "fig_p1s_overlap_floor.svg")
