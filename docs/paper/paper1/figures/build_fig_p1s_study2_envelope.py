#!/usr/bin/env python3
"""Draw the registered synthetic worked example and Study 2 decision rules."""

from decimal import Decimal
from itertools import combinations, product

from build_fig_p1s_overlap_floor import Code, Figure, Printed, write_figure


FIT_X = (
    Printed("1.2322", 533, 64),  # paper1-short.md:533, pilot active GB per pass
    Printed("2.6027", 533, 64),  # paper1-short.md:533, pilot active GB per pass
    Printed("4.5974", 533, 64),  # paper1-short.md:533, pilot active GB per pass
)
FIT_ENERGY = (
    Printed("0.030", 254, 64),  # paper1-short.md:254, synthetic fit energy in J per pass
    Printed("0.045", 254, 64),  # paper1-short.md:254, synthetic fit energy in J per pass
    Printed("0.066", 254, 64),  # paper1-short.md:254, synthetic fit energy in J per pass
)
HELD_X = Printed("1.9378", 254, 64)  # paper1-short.md:254, held-out pilot active GB per pass
HELD_ENERGY = Printed("0.038", 254, 64)  # paper1-short.md:254, synthetic held-out J per pass
HALF_WIDTH = Printed("0.001", 254, 64)  # paper1-short.md:254, synthetic fit and held-out half-width
ENDPOINTS = Printed("2³", 254, 64)  # paper1-short.md:254, endpoint combinations
LINES = Printed("8", 254, 64)  # paper1-short.md:254, OLS lines per predictor
BYTES = Printed("[0.036672, 0.038672]", 254, 64)  # paper1-short.md:254, bytes envelope in J
TIME = Printed("[0.050714, 0.052714]", 254, 64)  # paper1-short.md:254, time envelope in J
RESIDENT = Printed("[0.181187, 0.197589]", 254, 64)  # paper1-short.md:254, size envelope in J
FIT_REQUIRED = Printed("H1 requires complete fit cells", 254, 70, monospace=True)  # paper1-short.md:254
MULTIPLE = Printed("two or three", 254, 70)  # paper1-short.md:254, unresolved overlap count
ALL_MOE = Printed("all three", 256, 70)  # paper1-short.md:256, joint answer covers every MoE
REGISTRATION = Printed("Appendix I.3", 254, 64)  # paper1-short.md:254, full report appendix
STUDY = Printed("Study 2", 248, 54)  # paper1-short.md:248, study identifier


def fitted_lines():
    xs = tuple(number.value for number in FIT_X)
    count = len(xs)
    x_mean = sum(xs) / count
    x_centered = tuple(x - x_mean for x in xs)
    x_variance = sum(x * x for x in x_centered)
    for signs in product((-1, 1), repeat=count):
        ys = tuple(mid.value + sign * HALF_WIDTH.value for sign, mid in zip(signs, FIT_ENERGY))
        slope = sum(x * y for x, y in zip(x_centered, ys)) / x_variance
        yield sum(ys) / count - slope * x_mean, slope


def prediction_range(lines, x):
    predictions = [intercept + slope * x for intercept, slope in lines]
    return min(predictions), max(predictions)


def draw_plot(figure):
    left, right, top, bottom = 67, 313, 96, 207
    x_max, y_max = Decimal("5.0"), Decimal("0.08")

    def x(value):
        return left + (right - left) * float(value / x_max)

    def y(value):
        return bottom - (bottom - top) * float(value / y_max)

    lines = tuple(fitted_lines())
    assert len(lines) == int(LINES.value)
    held_bounds = prediction_range(lines, HELD_X.value)
    assert f"[{held_bounds[0]:.6f}, {held_bounds[1]:.6f}]" == BYTES.text

    # The envelope is piecewise linear. Include interior crossings so each
    # segment follows the actual upper or lower fitted line.
    xs = {Decimal(0), x_max}
    for (a, b), (c, d) in combinations(lines, 2):
        if b != d:
            crossing = (c - a) / (b - d)
            if 0 < crossing < x_max:
                xs.add(crossing)
    lower, upper = [], []
    for value in sorted(xs):
        lo, hi = prediction_range(lines, value)
        lower.append(f"{x(value):g},{y(lo):g}")
        upper.append(f"{x(value):g},{y(hi):g}")
    points = " ".join(lower + upper[::-1])
    figure.parts.append(f'<polygon points="{points}" fill="#dbe8f7"/>')
    for intercept, slope in lines:
        figure.line(left, y(intercept), right, y(intercept + slope * x_max),
                    "", 'stroke="#2b6cb0" opacity=".48"')

    def interval(px, center, color):
        top_y = y(center + HALF_WIDTH.value)
        bottom_y = y(center - HALF_WIDTH.value)
        attrs = f'stroke="{color}" stroke-width="1.6"'
        figure.line(px, top_y, px, bottom_y, "", attrs)
        for cap_y in (top_y, bottom_y):
            figure.line(px - 4, cap_y, px + 4, cap_y, "", attrs)

    figure.line(left, top, left, bottom)
    figure.line(left, bottom, right, bottom)
    for fit in (FIT_ENERGY[0], FIT_ENERGY[-1]):
        tick = y(fit.value)
        figure.line(left - 4, tick, left, tick)
        figure.label(left - 8, tick + 5, fit, anchor="end")
    hx = x(HELD_X.value)
    figure.line(hx, y(HELD_ENERGY.value - HALF_WIDTH.value), hx, bottom, "dash")
    for regressor, energy in zip(FIT_X, FIT_ENERGY):
        interval(x(regressor.value), energy.value, "#1e4778")
    interval(hx, HELD_ENERGY.value, "#2f855a")
    tick_labels = zip((*FIT_X, HELD_X), ("end", "start", "middle", "middle"))
    for regressor, anchor in tick_labels:
        px = x(regressor.value)
        figure.line(px, bottom, px, bottom + 4)
        figure.label(px, 226, regressor, anchor=anchor)
    figure.label(29, 86, "Decode energy per pass, e (J)")
    figure.label((left + right) / 2, 244, "Pilot b (GB, active bytes per pass)", anchor="middle")
    figure.line(31, 255, 31, 265, "", 'stroke="#1e4778" stroke-width="1.6"')
    for cap in (255, 265):
        figure.line(27, cap, 35, cap, "", 'stroke="#1e4778" stroke-width="1.6"')
    figure.label(40, 265, "Fit intervals: (", FIT_ENERGY[0], ", ", FIT_ENERGY[1], ", ",
                 FIT_ENERGY[2], ") ± ", HALF_WIDTH, " J")
    figure.rect(26, 273, 10, 10, "blue")
    figure.label(40, 283, "Bytes envelope (", LINES, " OLS endpoint lines)")


def draw_comparisons(figure):
    center = 417
    figure.label(center, 86, "Synthetic held-out MoE", style="bold", anchor="middle")
    figure.label(center, 104, HELD_ENERGY, " ± ", HALF_WIDTH, " J (green)", anchor="middle")
    figure.label(center, 121, "Dashed guide: held-out b", style="note", anchor="middle")
    for top, style, predictor, limits, relation in (
        (131, "green", "Bytes: OVERLAPS", BYTES, None),
        (173, "orange", "Time: above (no overlap)", TIME, None),
        (215, "red", "Size in memory: far above", RESIDENT, "Off plot's energy scale"),
    ):
        figure.rect(326, top, 182, 53 if relation else 37, style, 'rx="4"')
        figure.label(center, top + 15, predictor, anchor="middle")
        figure.label(center, top + 31, limits, " J", anchor="middle")
        if relation:
            figure.label(center, top + 47, relation, anchor="middle")
    figure.rect(326, 271, 182, 22, "green", 'rx="10"')
    figure.label(center, 287, "Synthetic verdict: ", Code("bytes"), style="bold", anchor="middle")


def draw_rules(figure):
    x = 538
    figure.label(x, 64, "(b) Verdict and joint MoE answer rules", style="heading")
    figure.rect(530, 75, 344, 105, "white", 'rx="4"')
    figure.label(x, 92, "Per held-out model (rails, DC input, remainder):", style="bold")
    figure.label(x, 110, "Sole overlap: ", Code("bytes"), ", ", Code("resident"), ", or ", Code("time"))
    figure.label(x, 127, "When ", MULTIPLE, " overlap: ", Code("unresolved"))
    figure.label(x, 144, "No overlaps: ", Code("neither"))
    figure.label(x, 160, "Missing held-out: ", Code("missing"), " (with reason)")
    figure.label(x, 175, "Missing fit: ", FIT_REQUIRED)

    figure.rect(530, 183, 344, 110, "white", 'rx="4"')
    figure.label(x, 200, "Joint MoE answer (checked in order)", style="bold")
    figure.label(x, 217, "Missing any MoE or fit cell: no answer")
    for y, condition, answer, style in (
        (234, ("Size in memory wholly above ", ALL_MOE, ":"), "active", "blue"),
        (251, ("Else bytes wholly below ", ALL_MOE, ":"), "resident", "orange"),
        (268, ("Otherwise:",), "mixed", "card"),
    ):
        figure.rect(795, y - 12, 74, 15, style, 'rx="7"')
        figure.label(x, y, *condition)
        figure.label(832, y, Code(answer), anchor="middle")
    figure.label(x, 285, "A failed line leaves the other line unverified.", style="note")


def draw():
    figure = Figure("Synthetic example of prediction envelopes and MoE answer rules", 324)
    figure.rect(251, 9, 398, 25, "orange", 'rx="12"')
    figure.label(450, 27, "SYNTHETIC SCHEMATIC — NO MEASURED DATA", style="warning", anchor="middle")
    figure.rect(16, 43, 500, 254, "card", 'rx="6"')
    figure.rect(522, 43, 362, 254, "card", 'rx="6"')
    figure.label(29, 64, "(a) ", ENDPOINTS, " = ", LINES, " endpoint lines and a synthetic held-out MoE",
                 style="heading")
    draw_plot(figure)
    draw_comparisons(figure)
    draw_rules(figure)
    figure.label(450, 316, "Synthetic example from the ", STUDY, " registration (full report, ",
                 REGISTRATION, ").", anchor="middle", style="note")
    return figure.svg()


if __name__ == "__main__":
    write_figure(draw, "fig_p1s_study2_envelope.svg")
