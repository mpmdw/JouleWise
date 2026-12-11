#!/usr/bin/env python3
"""Draw Figure 2 of the short paper (Paper 1, short version): fig_p1s_phase_split.svg.

Schematic, no measured data. Plain Python writing SVG; no dependency beyond the standard library.
Adapted from docs/paper/paper1/figures/build_figures.py (the full report's Figure 1 generator), with
the short paper's terms only and no table numbers inside the image.

Panel (a) draws the illustrative example of the short paper's Section 4.1: a 100 ms record averaging
40 W, split 46 ms into it by the end of prefill, giving 1.84 J to prefill and 2.16 J to decode
(40 W x 0.046 s and 40 W x 0.054 s). Panel (b) is the six steps of Section 4. Panel (c) is the timing
terms of Section 4.2. Every visual element carries a label in the figure.

Usage: python3 build_fig_p1s_phase_split.py [output_dir]   (default: this script's directory)
"""
import os
import sys
from decimal import Decimal

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))

# The worked example of Section 4.1, checked here so that the figure cannot drift from the text.
P_W, REC_MS, SPLIT_MS = Decimal("40"), Decimal("100"), Decimal("46")
E_PREFILL = P_W * SPLIT_MS / 1000
E_DECODE = P_W * (REC_MS - SPLIT_MS) / 1000
assert (E_PREFILL, E_DECODE) == (Decimal("1.84"), Decimal("2.16")), (E_PREFILL, E_DECODE)

CSS = """<style>
text{font-family:Helvetica,Arial,sans-serif;fill:#1a1a1a}
.t{font-size:15px;font-weight:bold}.s{font-size:12px}.xs{font-size:10.5px}.b{font-weight:bold}
.i{font-style:italic}.note{font-size:10.5px;font-style:italic;fill:#555}
.grey{fill:#e2e8f0;stroke:#4a5568;stroke-width:1}
.blue{fill:#dbe8f7;stroke:#2b6cb0;stroke-width:1.2}.orange{fill:#fdebd3;stroke:#c05621;stroke-width:1.2}
.pf{fill:#eef4fb}.dc{fill:#fdf3e7}
.line{stroke:#1a1a1a;stroke-width:1.2;fill:none}.dash{stroke:#1a1a1a;stroke-width:1.1;stroke-dasharray:5 4;fill:none}
.arrow{stroke:#333;stroke-width:1.3;fill:none;marker-end:url(#ah)}
.arrow2{stroke:#333;stroke-width:1.3;fill:none;marker-end:url(#ah);marker-start:url(#ah)}
</style>
<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333"/></marker>
<pattern id="hatch" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="#2b6cb0" stroke-width="2"/></pattern></defs>
"""

BOP = '<tspan class="i">b</tspan><tspan font-size="8" baseline-shift="sub">op</tspan>'
MCLK = '<tspan class="i">m</tspan><tspan font-size="8" baseline-shift="sub">clk</tspan>'
G = '<tspan class="i">g</tspan>'
S = '<tspan class="i">s</tspan>'


def T(x, y, t, c="s", a="start"):
    return f'<text x="{x}" y="{y}" class="{c}" text-anchor="{a}">{t}</text>'


def R(x, y, w, h, c="grey", rx=0, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" class="{c}" rx="{rx}"{extra}/>'


def L(x1, y1, x2, y2, c="line"):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="{c}"/>'


def rng(cx, y, half):
    """A +-range bar centred at cx."""
    return [L(cx - half, y, cx + half, y), L(cx - half, y - 5, cx - half, y + 5), L(cx + half, y - 5, cx + half, y + 5)]


W, H = 900, 1036
b = []

# ---------------------------------------------------------------- (a) split by overlap
b.append(T(20, 26, "(a) Dividing power records between prefill and decode by time overlap", "t"))
x0, y0 = 90, 290           # axis origin
px_per_ms = 2.2            # 100 ms record = 220 px
b.append(L(x0, y0, 870, y0))
b.append(L(x0, y0, x0, 55))
b.append(T(870, y0 + 30, "time", "s", "end"))
b.append('<text x="40" y="175" class="s" transform="rotate(-90 40 175)" text-anchor="middle">average power</text>')
# three records: before (prefill), straddling (example), after (decode); heights schematic
rec_w = float(REC_MS) * px_per_ms
recs = [(110, 150, "earlier record"), (110 + rec_w, 176, "the record of the example"), (110 + 2 * rec_w, 132, "later record")]
for xs, hgt, lab in recs:
    b.append(R(xs, y0 - hgt, rec_w, hgt, "grey"))
    b.append(T(xs + rec_w / 2, y0 + 16, lab, "xs", "middle"))
# phase bands above the bars
bx = 110 + rec_w + float(SPLIT_MS) * px_per_ms   # boundary x
b.append(R(110, 44, bx - 110, 20, "pf"))
b.append(R(bx, 44, 110 + 3 * rec_w - bx, 20, "dc"))
b.append(T((110 + bx) / 2, 59, "prefill", "s", "middle"))
b.append(T((bx + 110 + 3 * rec_w) / 2, 59, "decode", "s", "middle"))
# hatched slice: the part of the example record that lies in prefill (46 ms)
sx = 110 + rec_w
b.append(f'<rect x="{sx}" y="{y0 - 176}" width="{bx - sx}" height="176" fill="url(#hatch)" opacity="0.85"/>')
# boundary
b.append(L(bx, 40, bx, y0))
b.append(T(bx + 6, 84, "boundary: end of prefill and start of decode", "xs"))
b.append(T(bx + 6, 98, "(two consecutive time stamps)", "xs"))
# dimension marks for the example record
b.append(f'<path d="M{sx} {y0 + 32} L{bx} {y0 + 32}" class="arrow2"/>')
b.append(T((sx + bx) / 2, y0 + 47, f"{SPLIT_MS} ms", "xs", "middle"))
b.append(f'<path d="M{sx} {y0 + 58} L{sx + rec_w} {y0 + 58}" class="arrow2"/>')
b.append(T(sx + rec_w / 2, y0 + 73, f"{REC_MS} ms: the record's time span", "xs", "middle"))
b.append(T((bx + sx + rec_w) / 2, y0 - 176 + 18, f"average {P_W} W", "xs", "middle"))
b.append(R((sx + bx) / 2 - 34, y0 - 86, 68, 36, "grey", 3, ' style="fill:#ffffff"'))
b.append(T((sx + bx) / 2, y0 - 70, f"{E_PREFILL} J", "s b", "middle"))
b.append(T((sx + bx) / 2, y0 - 55, "to prefill", "xs", "middle"))
b.append(T((bx + sx + rec_w) / 2, y0 - 70, f"{E_DECODE} J", "s b", "middle"))
b.append(T((bx + sx + rec_w) / 2, y0 - 55, "to decode", "xs", "middle"))
# legend box
ly = y0 + 90
b.append(R(90, ly, 780, 70, "grey", 4, ' style="fill:#f7f9fb"'))
b.append(R(102, ly + 10, 18, 12, "grey"))
b.append(T(128, ly + 21, "Gray bar: one power record; its width is the record's time span and its height the average power over that span.", "xs"))
b.append(f'<rect x="102" y="{ly + 30}" width="18" height="12" fill="url(#hatch)" stroke="#4a5568"/>')
b.append(T(128, ly + 41, "Hatched: the energy that would change phase if the boundary were placed 46 ms earlier, a move of g (Section 4.2).", "xs"))
b.append(T(102, ly + 61, "Each record gives each phase its average power times the time it overlaps that phase. Illustrative values (Section 4.1).", "xs"))

# ---------------------------------------------------------------- (b) the steps of Section 4
yb = 490
b.append(T(20, yb, "(b) The steps of Section 4, each with what it produces", "t"))
steps = [
    ("1 · Split by overlap", "blue", ["Each run's phase energy, gross", "(no idle power subtracted);", "at least three records."], "Section 4.1"),
    ("2 · Timing", "blue", ["Calibration bound, clock bound and", "spread give each run's timing bound", "and clock-anchor timing bound."], "Section 4.2"),
    ("3 · Drift", "blue", ["Reference runs give the drift", "allowance; a failed drift check", "excludes the session."], "Section 4.3"),
    ("4 · Reported energy", "blue", ["Kept repeats and null quads give", "m ± (h + B); the attribution floor", "is reported beside it."], "Section 4.4"),
    ("5 · Detection floor", "blue", ["Point floor, corner widening,", "small-sample factor, drift; the", "dominance ratios beside it."], "Section 4.5"),
    ("6 · Comparison", "orange", ["Contrast quads give the mean", "difference, two intervals and the", "outcome label; direction or none."], "Section 4.6"),
]
bxs, bys = [20, 315, 610], [yb + 18, yb + 158]
bw, bh = 270, 112
for i, (head, c, lines, foot) in enumerate(steps):
    x, y = bxs[i % 3], bys[i // 3]
    b.append(R(x, y, bw, bh, c, 4))
    b.append(T(x + 10, y + 19, head, "s b"))
    for k, ln in enumerate(lines):
        b.append(T(x + 10, y + 39 + k * 15, ln, "xs"))
    b.append(T(x + bw - 10, y + bh - 8, foot, "note", "end"))
    if i % 3 < 2:
        b.append(f'<path d="M{x + bw} {y + bh / 2} L{x + bw + 23} {y + bh / 2}" class="arrow"/>')
b.append(f'<path d="M{bxs[2] + bw / 2} {bys[0] + bh} L{bxs[2] + bw / 2} {bys[0] + bh + 14} L{bxs[0] + bw / 2} {bys[0] + bh + 14} L{bxs[0] + bw / 2} {bys[1]}" class="arrow"/>')
b.append(R(20, yb + 280, 14, 10, "blue"))
b.append(T(40, yb + 289, "blue: computes a number", "xs"))
b.append(R(200, yb + 280, 14, 10, "orange"))
b.append(T(220, yb + 289, "orange: decides what may be said about two models", "xs"))
b.append(T(530, yb + 289, "Arrows: each step uses the results of the steps before it.", "xs"))

# ---------------------------------------------------------------- (c) timing terms
yc = 810
b.append(T(20, yc, "(c) The timing terms of Section 4.2 on one session's timeline", "t"))
# lane 1: session
l1 = yc + 40
b.append(T(20, l1 + 4, "session", "s"))
b.append(L(120, l1, 870, l1))
for i in range(5):
    b.append(R(130 + i * 14, l1 - 8, 7, 16, "blue"))
    b.append(R(790 + i * 14, l1 - 8, 7, 16, "blue"))
b.append(T(162, l1 - 14, "opening calibration", "xs", "middle"))
b.append(T(822, l1 - 14, "closing calibration", "xs", "middle"))
for i in range(7):
    b.append(R(250 + i * 74, l1 - 6, 60, 12, "orange" if i == 3 else "grey"))
b.append(T(509, l1 - 14, "Runs (orange: expanded below); neither calibration observes them.", "xs", "middle"))
b.append(T(495, l1 + 22, f"the two calibrations' bounds give {BOP}", "xs", "middle"))
# lane 2: records of the highlighted run
l2 = yc + 92
b.append(L(472, l1 + 6, 120, l2 - 12, "dash"))
b.append(L(538, l1 + 6, 870, l2 - 12, "dash"))
b.append(T(20, l2 + 4, "power", "s"))
b.append(T(20, l2 + 18, "records", "s"))
for i in range(10):
    b.append(R(120 + i * 75, l2 - 10, 75, 22, "grey"))
b.append(f'<path d="M640 {l2 + 24} L720 {l2 + 24}" class="arrow2"/>')
b.append(T(732, l2 + 28, f"± {MCLK}: all records shift together", "xs"))
# lane 3: program time stamps with +-g ranges
l3 = yc + 160
b.append(T(20, l3 + 4, "program", "s"))
b.append(T(20, l3 + 18, "time stamps", "s"))
b.append(L(120, l3, 870, l3))
marks = [(190, "prefill starts"), (430, "prefill ends, decode starts"), (790, "decode ends")]
for mx, lab in marks:
    b.append(L(mx, l3 - 14, mx, l3 + 14))
    b.extend(rng(mx, l3 - 20, 34))
    b.append(T(mx, l3 + 28, lab, "xs", "middle"))
b.append(T(310, l3 - 6, "prefill", "xs", "middle"))
b.append(T(610, l3 - 6, "decode", "xs", "middle"))
b.append(T(120, l3 - 30, f"each time stamp may shift independently by ± {G}, where {G} = {BOP} + {S}", "xs"))

body = "\n".join(b)
title = "Dividing power records between phases, the steps of the method, and the timing terms (schematic)"
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{title}">\n'
       f'<title>{title}</title>\n{CSS}<rect width="{W}" height="{H}" fill="#ffffff"/>\n{body}\n'
       f'<text x="{W - 10}" y="{H - 8}" text-anchor="end" class="note">Schematic. No measured data; values illustrative, widths not to scale.</text>\n</svg>\n')
path = os.path.join(OUT, "fig_p1s_phase_split.svg")
with open(path, "w", encoding="utf-8") as fh:
    fh.write(svg)
print("wrote", path)
