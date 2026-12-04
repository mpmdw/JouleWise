#!/usr/bin/env python3
"""Render the BYTES held-out analysis as three PDF and PNG paper figures."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sys
import textwrap


BOUNDARIES = {"rails": "Rails", "DC input": "DC input", "rest": "Rest"}
REQUIRED_FILES = ("h1.json", "moe.json", "h2.json", "model_estimates.json")
STEMS = ("fig-a-h1", "fig-b-h2", "fig-c-log-ratios")
# Shape and position distinguish the series even in grayscale.
STYLES = {
    "measured": ("Measured", "#222222", "o"),
    "bytes": ("Bytes", "#0072B2", "s"),
    "resident": ("Resident", "#A73D00", "D"),
    "time": ("Time", "#007254", "^"),
}
HYPOTHESES = ("bytes", "resident", "time")
FIT_COLOR = "#0072B2"
MOE_SHADE = "#EAEAEA"
SCOPE = "Primary selection · Gross basis · Pass means"


@dataclass(frozen=True)
class Interval:
    center: float
    lower: float
    upper: float


@dataclass(frozen=True)
class HeldOut:
    model: str
    moe: bool
    word: str
    measured: Interval | None
    predictions: dict[str, Interval]
    log_ratios: dict[str, float | None]


@dataclass(frozen=True)
class PowerPoint:
    model: str
    moe: bool
    bw: float
    power: float


@dataclass(frozen=True)
class Band:
    intercept: float
    slope: float
    covariance: tuple[float, float, float, float]
    critical: float

    def at(self, bw):
        power = self.intercept + self.slope * bw
        v00, v01, v10, v11 = self.covariance
        # The fitted mean uses x'Vx at x = (1, BW). The registered critical
        # value comes from the boundary's fit. No residual variance is added.
        variance = math.fsum((v00, bw * v01, bw * v10, bw * bw * v11))
        half = self.critical * math.sqrt(max(0.0, variance))
        return power, power - half, power + half


@dataclass(frozen=True)
class Panel:
    boundary: str
    held_out: tuple[HeldOut, ...]
    moe_answer: str
    power_points: tuple[PowerPoint, ...]
    band: Band | None


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("expected a finite number in the BYTES output")
    return value


def _interval(center, lower, upper):
    result = Interval(*map(_number, (center, lower, upper)))
    if result.lower > result.upper:
        raise ValueError("BYTES interval has reversed endpoints")
    return result


def _primary_rows(rows, boundary):
    return [row for row in rows if row["boundary"] == boundary
            and row["selection"] == "primary" and row["basis"] == "gross primary"]


def _index(rows, field):
    indexed = {row[field]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"duplicate BYTES {field} rows")
    return indexed


def _held_out(point, row):
    model, moe = point["model"], point["moe"]
    if row is None or row.get("status") == "missing":
        word = "missing" if row is not None else "unavailable"
        return HeldOut(model, moe, word, None, {}, {})
    checks = _index(row["checks"], "hypothesis")
    if set(checks) != set(HYPOTHESES):
        raise ValueError(f"expected three H1 hypothesis checks for {model}")
    measured = None
    predictions, ratios = {}, {}
    for hypothesis in HYPOTHESES:
        check = checks[hypothesis]
        observed = _interval(check["measured"], check["measured_lower"], check["measured_upper"])
        if measured is not None and observed != measured:
            raise ValueError(f"H1 checks disagree on the measured interval for {model}")
        measured = observed
        predictions[hypothesis] = _interval(
            check["predicted"], check["prediction_lower"], check["prediction_upper"])
        value = check["log_ratio"]
        ratios[hypothesis] = None if value is None else _number(value)
    return HeldOut(model, moe, row["word"], measured, predictions, ratios)


def _power_band(fit, points):
    if {row["model"] for row in fit["point_labels"]} != {point.model for point in points}:
        raise ValueError("H2 two-term fit labels disagree with the plotted model estimates")
    if fit["status"] == "refused":
        return None
    if fit["status"] != "computed":
        raise ValueError("unexpected H2 two-term fit status")
    intercept, slope = map(_number, fit["coefficients"])
    (v00, v01), (v10, v11) = [tuple(map(_number, row)) for row in fit["covariance"]]
    return Band(intercept, slope, (v00, v01, v10, v11), _number(fit["critical"]))


def _panel(boundary, h1, moe, h2, estimates):
    points = _primary_rows(estimates, boundary)
    _index(points, "model")
    h1 = _index([row for row in _primary_rows(h1, boundary) if row["role"] == "heldout"
                 and row["pass_id"] == "mean" and not row["description_only"]], "model")
    moe = _primary_rows(moe, boundary)
    h2 = [row for row in _primary_rows(h2, boundary)
          if row["analysis"] == "primary" and not row["description_only"]]
    if not points or len(moe) != 1 or len(h2) != 1:
        raise ValueError(f"expected held-out primary results for {boundary}")
    held = [point for point in points if point["role"] == "heldout"]
    if not held or h1.keys() - {point["model"] for point in held}:
        raise ValueError(f"H1 rows disagree with the held-out roster for {boundary}")
    complete_fit = all(point["status"] == "computed" for point in points if point["role"] == "fit")
    if any(point["model"] not in h1 for point in held
           if complete_fit or point["status"] != "computed"):
        raise ValueError(f"missing H1 model rows for {boundary}")
    # Keep the MoE models together, and use the same model order across panels.
    held.sort(key=lambda point: (point["moe"], [int(part) if part.isdigit() else part
                                               for part in re.split(r"(\d+)", point["model"])]))
    power = tuple(PowerPoint(p["model"], p["moe"], _number(p["BW"]), _number(p["power"]))
                  for p in sorted(points, key=lambda p: p["model"]) if p["status"] == "computed")
    return Panel(boundary, tuple(_held_out(p, h1.get(p["model"])) for p in held),
                 moe[0]["answer"], power, _power_band(h2[0]["two_term"], power))


def load_panels(directory):
    """Read the four stage-2 outputs before creating any figure files."""
    missing = [name for name in REQUIRED_FILES if not (directory / name).is_file()]
    if missing:
        raise ValueError("missing required analysis files: " + ", ".join(missing))
    data = []
    for name in REQUIRED_FILES:
        rows = json.loads((directory / name).read_text(encoding="utf-8"))
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"{name} must contain an array of rows")
        data.append(rows)
    panels = tuple(_panel(boundary, *data) for boundary in BOUNDARIES)
    roster = tuple(row.model for row in panels[0].held_out)
    if any(tuple(row.model for row in panel.held_out) != roster for panel in panels[1:]):
        raise ValueError("held-out model roster differs across BYTES boundaries")
    return panels


def _style_axis(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color("#777777")
    ax.tick_params(length=3, color="#777777", labelsize=9)
    ax.set_axisbelow(True)


def _series_legend(fig, names, top=.925):
    from matplotlib.lines import Line2D

    handles = [Line2D([], [], color=STYLES[name][1], marker=STYLES[name][2],
                      linestyle="none", label=STYLES[name][0]) for name in names]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, top),
               ncols=len(handles), frameon=False)


def _title(fig, title):
    fig.text(.06, .978, title, fontsize=16, fontweight="bold", va="top")
    fig.text(.06, .978 - 23 / (72 * fig.get_figheight()), SCOPE, fontsize=10,
             color="#444444", va="top")


def _name(name, width):
    return "\n".join(textwrap.wrap(name, width=width, break_long_words=False))


def _draw_interval(ax, x, interval, series):
    _, color, marker = STYLES[series]
    floor = ax.get_ylim()[0] * 1.035
    if interval.upper <= 0:
        ax.plot(x, floor, marker="x", color=color, ms=5, zorder=4)
    else:
        lower = interval.lower if interval.lower > 0 else floor
        ax.vlines(x, lower, interval.upper, color=color, lw=1.15, zorder=3)
        ax.plot(x, interval.upper, marker="_", color=color, ms=8, zorder=3)
        ax.plot(x, lower, marker="_" if interval.lower > 0 else "v", color=color,
                ms=8 if interval.lower > 0 else 5, zorder=3)
    if interval.center > 0:
        ax.plot(x, interval.center, marker=marker, color=color, ms=5.8, zorder=4)


def figure_a(plt, panels):
    from matplotlib.ticker import FormatStrFormatter, LogLocator, MaxNLocator, NullFormatter

    fig, axes = plt.subplots(3, 1, figsize=(11, 11))
    fig.subplots_adjust(left=.105, right=.97, top=.865, bottom=.095, hspace=.65)
    _title(fig, "A   Held-out energy and hypothesis predictions")
    _series_legend(fig, STYLES)
    fig.supylabel("Energy (J per decode forward pass)", x=.024, fontsize=11)
    crosses_zero = below_zero = False
    for ax, panel in zip(axes, panels):
        _style_axis(ax)
        ax.set_title(BOUNDARIES[panel.boundary], loc="left", fontweight="bold", fontsize=11)
        ax.set_title(f"MoE answer · {panel.moe_answer}", loc="right", color="#444444", fontsize=10)
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.6f"))
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.grid(axis="y", color="#DDDDDD", lw=.65)
        series = [(index + offset, name, interval)
                  for index, row in enumerate(panel.held_out) if row.measured is not None
                  for offset, (name, interval) in zip((-.27, -.09, .09, .27),
                      [("measured", row.measured), *row.predictions.items()])]
        positives = [value for _, _, interval in series
                     for value in (interval.lower, interval.center, interval.upper) if value > 0]
        if positives:
            low, high = min(positives) / 1.35, max(positives) * 1.25
            ax.set_ylim(low, high)
            ticks = [v for v in LogLocator(subs=(1, 2, 5), numticks=10).tick_values(low, high)
                     if low <= v <= high]
            if len(ticks) < 3:
                ticks = [v for v in MaxNLocator(nbins=4).tick_values(low, high) if low <= v <= high]
            ax.set_yticks(ticks[::max(1, math.ceil(len(ticks) / 5))])
        else:
            ax.set_ylim(.01, 1)
            ax.set_yticks([])
            ax.set_yticks([], minor=True)
            ax.text(.5, .55, "No positive estimates", transform=ax.transAxes, ha="center")
        for x, name, interval in series:
            _draw_interval(ax, x, interval, name)
            crosses_zero |= interval.lower <= 0 < interval.upper
            below_zero |= interval.upper <= 0
        ax.set_xlim(-.52, len(panel.held_out) - .48)
        ax.set_xticks(range(len(panel.held_out)),
                      [_name(row.model, 17) + "\n" + row.word for row in panel.held_out])
        for index, (row, label) in enumerate(zip(panel.held_out, ax.get_xticklabels())):
            if row.moe:
                ax.axvspan(index - .49, index + .49, facecolor=MOE_SHADE, zorder=0)
                label.set_fontweight("bold")
    notes = ["Shaded columns indicate mixture-of-experts (MoE) models."]
    if crosses_zero:
        notes.append("Downward triangles show intervals extending to zero or below.")
    if below_zero:
        notes.append("Crosses show intervals at or below zero.")
    for index, note in enumerate(notes):
        fig.text(.105, .036 - .013 * index, note, fontsize=9, color="#444444")
    return fig


def figure_b(plt, panels):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.ticker import FormatStrFormatter, MaxNLocator

    fig, axes = plt.subplots(3, 1, figsize=(11, 10))
    fig.subplots_adjust(left=.105, right=.72, top=.865, bottom=.09, hspace=.36)
    _title(fig, "B   Decode power and bandwidth")
    handles = [Line2D([], [], color=FIT_COLOR, label="Two-term fit"),
               Patch(facecolor="#D5E5EF", label="HC3 fitted-mean band"),
               Line2D([], [], color="#222222", marker="D", linestyle="none", label="MoE model")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, .925),
               ncols=len(handles), frameon=False)
    fig.supylabel("Decode power (W)", x=.024, fontsize=11)
    fig.supxlabel("Bandwidth (GB/s)", x=.412, y=.045, fontsize=11)
    for ax, panel in zip(axes, panels):
        _style_axis(ax)
        ax.set_title(BOUNDARIES[panel.boundary], loc="left", fontweight="bold", fontsize=11)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.xaxis.set_major_formatter(FormatStrFormatter("%.3f"))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.4f"))
        ax.grid(axis="y", color="#DDDDDD", lw=.65)
        points = sorted(panel.power_points, key=lambda point: (point.power, point.model))
        if panel.band is not None:
            low, high = min(p.bw for p in points), max(p.bw for p in points)
            grid = [low + (high - low) * i / 120 for i in range(121)]
            fitted, lower, upper = zip(*(panel.band.at(bw) for bw in grid))
            ax.fill_between(grid, lower, upper, color="#D5E5EF", linewidth=0)
            ax.plot(grid, fitted, color=FIT_COLOR, lw=1.6)
        else:
            ax.text(.99, .99, "Fit refused", transform=ax.transAxes,
                    va="top", ha="right", fontsize=9, color="#444444")
        for index, point in enumerate(points):
            y = (index + .5) / len(points)
            ax.annotate(point.model, xy=(point.bw, point.power), xytext=(1.035, y),
                        textcoords="axes fraction", fontsize=9, va="center",
                        fontweight="bold" if point.moe else "normal",
                        arrowprops={"arrowstyle": "-", "color": "#999999", "lw": .6,
                                    "shrinkA": 3, "shrinkB": 3}, zorder=3)
            ax.plot(point.bw, point.power, marker="D" if point.moe else "o", color="#222222",
                    markeredgecolor="white", markeredgewidth=.6, ms=6, zorder=4)
    fig.text(.105, .015, "The DC input and rest bands are conditional on the mapped meter energies.",
             fontsize=9, color="#444444")
    return fig


def figure_c(plt, panels):
    from matplotlib.ticker import FormatStrFormatter, MaxNLocator

    fig, axes = plt.subplots(1, 3, figsize=(11, 6.1), sharex=True, sharey=True)
    fig.subplots_adjust(left=.225, right=.95, top=.78, bottom=.17, wspace=.32)
    _title(fig, "C   Held-out log ratios by hypothesis")
    _series_legend(fig, HYPOTHESES, top=.885)
    fig.supxlabel("ln(measured energy / predicted energy)", x=.588, y=.085, fontsize=11)
    roster = tuple(row.model for row in panels[0].held_out)
    undefined = False
    for ax, panel in zip(axes, panels):
        _style_axis(ax)
        ax.set_title(BOUNDARIES[panel.boundary], fontweight="bold", fontsize=11)
        ax.axvline(0, color="#555555", lw=.8, zorder=2)
        ax.grid(axis="x", color="#DDDDDD", lw=.65)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        ax.xaxis.set_major_formatter(FormatStrFormatter("%.4f"))
        ax.tick_params(axis="y", length=0)
        for index, row in enumerate(panel.held_out):
            if row.moe:
                ax.axhspan(index - .49, index + .49, facecolor=MOE_SHADE, zorder=0)
            if row.measured is None:
                ax.text(.04, index, row.word.capitalize(), transform=ax.get_yaxis_transform(),
                        fontsize=8, va="center", color="#555555")
            for offset, (name, value) in zip((-.24, 0, .24), row.log_ratios.items()):
                _, color, marker = STYLES[name]
                if value is None:
                    undefined = True
                    ax.plot(1.045, index + offset, marker=marker, color=color, ms=5,
                            transform=ax.get_yaxis_transform(), clip_on=False)
                else:
                    ax.plot(value, index + offset, marker=marker, color=color, ms=5.5)
    axes[0].set_ylim(len(roster) - .48, -.52)
    axes[0].set_yticks(range(len(roster)), [_name(name, 28) for name in roster])
    for row, label in zip(panels[0].held_out, axes[0].get_yticklabels()):
        label.set_fontweight("bold" if row.moe else "normal")
    fig.text(.225, .04, "Shaded rows indicate MoE models.", fontsize=9, color="#444444")
    if undefined:
        fig.text(.225, .019, "Symbols outside the right axes indicate undefined log ratios.",
                 fontsize=9, color="#444444")
    return fig


def render(panels, output):
    try:
        import matplotlib
    except ImportError as exc:
        raise ValueError("Matplotlib is required; install the project's analysis extra") from exc
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    output.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({**matplotlib.rcParamsDefault, "font.family": "DejaVu Sans",
                                "pdf.fonttype": 42, "text.parse_math": False}):
        for stem, build in zip(STEMS, (figure_a, figure_b, figure_c)):
            fig = build(plt, panels)
            try:
                fig.savefig(output / f"{stem}.pdf", metadata={"CreationDate": None, "ModDate": None})
                fig.savefig(output / f"{stem}.png", dpi=220)
            finally:
                plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis_dir", type=Path, help="directory of held-out BYTES analysis outputs")
    parser.add_argument("--out", required=True, type=Path, help="directory for the six figures")
    args = parser.parse_args(argv)
    try:
        panels = load_panels(args.analysis_dir)
        render(panels, args.out)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f"BYTES figures refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
