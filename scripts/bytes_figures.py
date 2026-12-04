#!/usr/bin/env python3
"""Render the BYTES held-out analysis as PDF and PNG paper figures."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import textwrap


BOUNDARIES = {"rails": "Rails", "DC input": "DC input (USB-C input plus battery term)", "rest": "Rest"}
REQUIRED_FILES = ("h1.json", "moe.json", "h2.json", "model_estimates.json", "analysis_record.json")
STEMS = ("fig-a-h1", "fig-b-h2", "fig-c-log-ratios", "fig-s1-h1-rest")
PROVENANCE = "figure_provenance.json"
# Shape and position distinguish the series even in grayscale.
STYLES = {
    "measured": ("Measured", "#222222", "o"),
    "bytes": ("Active-bytes line", "#0072B2", "s"),
    "resident": ("Resident-size line", "#A73D00", "D"),
    "time": ("Time line (uses the model's measured decode time)", "#007254", "^"),
}
HYPOTHESES = ("bytes", "resident", "time")
DIRECTION = {"above": "↑", "below": "↓", "overlapping": "↔"}
PASS_LABEL = {"one_pass": "1 pass", "two_pass": "2 passes", "no_pass": "No passes"}
FIT_COLOR = "#0072B2"
MOE_SHADE = "#EAEAEA"
SCOPE = "Primary selection · Gross basis · Pass means"


@dataclass(frozen=True)
class Interval:
    center: float
    lower: float
    upper: float


@dataclass(frozen=True)
class Prediction:
    interval: Interval
    direction: str
    fit_ratio: float | None
    log_ratio: float | None


@dataclass(frozen=True)
class HeldOut:
    model: str
    moe: bool
    word: str
    pass_status: str
    measured: Interval | None
    predictions: dict[str, Prediction]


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
    family_size: int
    df: int
    epsilon: Interval
    offset: tuple[float, float] | None
    statistical_decision: str | None
    offset_decision: str | None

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
    moe_reading: str
    power_points: tuple[PowerPoint, ...]
    band: Band | None


@dataclass(frozen=True)
class Analysis:
    panels: tuple[Panel, ...]
    record: dict
    input_sha256: dict[str, str]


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


def _held_out(point, row, fit_ranges):
    model, moe = point["model"], point["moe"]
    pass_status = point["pass_status"]
    if pass_status not in PASS_LABEL or (row is not None and row["pass_status"] != pass_status):
        raise ValueError(f"inconsistent H1 pass status for {model}")
    if row is None and point["status"] == "computed":
        measured = _interval(point["e"], point["lower"], point["upper"])
        return HeldOut(model, moe, "unavailable", pass_status, measured, {})
    if row is None or row.get("status") == "missing":
        word = "missing" if row is not None else "unavailable"
        return HeldOut(model, moe, word, pass_status, None, {})
    checks = _index(row["checks"], "hypothesis")
    if set(checks) != set(HYPOTHESES):
        raise ValueError(f"expected three H1 hypothesis checks for {model}")
    measured = None
    predictions = {}
    for hypothesis in HYPOTHESES:
        check = checks[hypothesis]
        observed = _interval(check["measured"], check["measured_lower"], check["measured_upper"])
        if measured is not None and observed != measured:
            raise ValueError(f"H1 checks disagree on the measured interval for {model}")
        measured = observed
        interval = _interval(
            check["predicted"], check["prediction_lower"], check["prediction_upper"])
        if check["consistent"]:
            direction = "overlapping"
        elif interval.lower > observed.upper:
            direction = "above"
        elif interval.upper < observed.lower:
            direction = "below"
        else:
            raise ValueError(f"H1 miss has no direction for {model} ({hypothesis})")
        low, high = fit_ranges[hypothesis]
        predictor = _number(point[hypothesis])
        endpoint = min(max(predictor, low), high)
        fit_ratio = None if predictor == endpoint else predictor / endpoint
        value = check["log_ratio"]
        predictions[hypothesis] = Prediction(interval, direction, fit_ratio,
                                             None if value is None else _number(value))
    return HeldOut(model, moe, row["word"], pass_status, measured, predictions)


def _moe_reading(row, held_out):
    available = {model.model: model.predictions for model in held_out if model.moe and model.predictions}
    answer = row["answer"]
    heading = (f"Registered MoE answer · {answer}   |   Read the overlap counts for line agreement. "
               "The rule checks the resident pattern first.")
    if not available:
        return heading + "\nLine directions unavailable for MoEs."
    lines = [heading]
    for name, title in zip(HYPOTHESES, ("Active-bytes line", "Resident-size line", "Time line")):
        directions = Counter(predictions[name].direction for predictions in available.values())
        n = len(available)
        lines.append(f"{title} · {directions['overlapping']}/{n} overlapping, "
                     f"{directions['above']}/{n} above, {directions['below']}/{n} below")
    if answer != "missing":
        misses = _index(row["misses"], "model")
        if misses.keys() != available.keys() or any(
            miss["resident_above"] != (available[model]["resident"].direction == "above")
            or miss["bytes_below"] != (available[model]["bytes"].direction == "below")
            for model, miss in misses.items()
        ):
            raise ValueError("MoE misses disagree with the H1 line directions")
        if all(miss["resident_above"] and miss["bytes_below"] for miss in misses.values()):
            lines.append("Measured energy per pass lay below what resident size predicts "
                         "and above what active bytes predict.")
    return "\n".join(lines)


def _power_band(row, points):
    fit = row["two_term"]
    if {row["model"] for row in fit["point_labels"]} != {point.model for point in points}:
        raise ValueError("H2 two-term fit labels disagree with the plotted model estimates")
    if fit["status"] == "refused":
        return None
    if fit["status"] != "computed":
        raise ValueError("unexpected H2 two-term fit status")
    intercept, slope = map(_number, fit["coefficients"])
    (v00, v01), (v10, v11) = [tuple(map(_number, row)) for row in fit["covariance"]]
    epsilon = _index(row["primary_intervals"], "term")["epsilon"]
    interval = _interval(epsilon["estimate"], epsilon["lower"], epsilon["upper"])
    offset = tuple(map(_number, epsilon["offset_intervals"])) if "offset_intervals" in epsilon else None
    return Band(intercept, slope, (v00, v01, v10, v11), _number(fit["critical"]),
                fit["family_size"], fit["df"], interval, offset,
                epsilon.get("coefficient_decision"), epsilon.get("offset_decision"))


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
    fit = [point for point in points if point["role"] == "fit"]
    if len(fit) != 3:
        raise ValueError(f"expected three fit-model rows for {boundary}")
    complete_fit = all(point["status"] == "computed" for point in fit)
    fit_ranges = {}
    if complete_fit:
        for hypothesis in HYPOTHESES:
            predictors = [_number(point[hypothesis]) for point in fit]
            fit_ranges[hypothesis] = min(predictors), max(predictors)
    if any(point["model"] not in h1 for point in held
           if complete_fit or point["status"] != "computed"):
        raise ValueError(f"missing H1 model rows for {boundary}")
    # Keep the MoE models together, and use the same model order across panels.
    held.sort(key=lambda point: (point["moe"], [int(part) if part.isdigit() else part
                                               for part in re.split(r"(\d+)", point["model"])]))
    power = tuple(PowerPoint(p["model"], p["moe"], _number(p["BW"]), _number(p["power"]))
                  for p in sorted(points, key=lambda p: p["model"]) if p["status"] == "computed")
    held_out = tuple(_held_out(p, h1.get(p["model"]), fit_ranges) for p in held)
    return Panel(boundary, held_out, moe[0]["answer"], _moe_reading(moe[0], held_out),
                 power, _power_band(h2[0], power))


def load_analysis(directory, *, allow_synthetic=False):
    """Read and fingerprint the held-out outputs before creating figure files."""
    missing = [name for name in REQUIRED_FILES if not (directory / name).is_file()]
    if missing:
        raise ValueError("missing required analysis files: " + ", ".join(missing))
    raw = {name: (directory / name).read_bytes() for name in REQUIRED_FILES}
    record = json.loads(raw["analysis_record.json"])
    if not isinstance(record, dict) or type(record.get("synthetic")) is not bool:
        raise ValueError("analysis_record.json must declare whether the analysis is synthetic")
    synthetic = record["synthetic"]
    if record["stage"] != "heldout" and not (synthetic and record["stage"] == "all"):
        raise ValueError("figures require the held-out analysis stage")
    if synthetic and not allow_synthetic:
        raise ValueError("synthetic analysis requires --synthetic")
    if not re.fullmatch(r"[0-9a-f]{64}", record["predictions_sha256"]):
        raise ValueError("analysis_record.json requires a prediction commitment SHA-256")
    if not isinstance(record["flags"], list) or any(not isinstance(flag, str) for flag in record["flags"]):
        raise ValueError("analysis_record.json requires a list of commitment flags")
    data = []
    for name in REQUIRED_FILES[:-1]:
        rows = json.loads(raw[name])
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"{name} must contain an array of rows")
        data.append(rows)
    panels = tuple(_panel(boundary, *data) for boundary in BOUNDARIES)
    roster = tuple(row.model for row in panels[0].held_out)
    if any(tuple(row.model for row in panel.held_out) != roster for panel in panels[1:]):
        raise ValueError("held-out model roster differs across BYTES boundaries")
    return Analysis(panels, record, {name: hashlib.sha256(contents).hexdigest() for name, contents in raw.items()})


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


def _title(fig, title, record):
    fig.text(.06, .978, title, fontsize=16, fontweight="bold", va="top")
    scope_y = .978 - 23 / (72 * fig.get_figheight())
    fig.text(.06, scope_y, SCOPE, fontsize=10, color="#444444", va="top")
    if record["synthetic"]:
        fig.text(.97, .978, "SYNTHETIC", fontsize=11, color="#805000",
                 fontweight="bold", va="top", ha="right")
    if record["flags"]:
        fig.text(.97, scope_y, "Commitment flags recorded in figure provenance", fontsize=9,
                 color="#805000", va="top", ha="right")


def _name(name, width):
    return "\n".join(textwrap.wrap(name, width=width, break_long_words=False))


def _draw_interval(ax, x, interval, series, gid, *, filled, stacked_floor_values=False):
    from matplotlib.markers import CARETDOWN

    _, color, marker = STYLES[series]
    low, high = ax.get_ylim()
    nonpositive = interval.center <= 0
    if interval.upper > 0:
        if interval.lower > 0:
            lower = interval.lower
            caps = [lower, interval.upper]
        else:
            log_span = math.log(high / low)
            lower = min(interval.upper, low * math.exp((.12 if nonpositive else .035) * log_span))
            ax.plot(x, lower, marker="v", color=color, ms=4, zorder=3)
            caps = [interval.upper]
        ax.vlines(x, lower, interval.upper, color=color, lw=1.2, zorder=3, gid=f"{gid}:interval")
        ax.hlines(caps, x - .05, x + .05, color=color, lw=1.1, zorder=3)
    if nonpositive:
        transform = ax.get_xaxis_transform()
        ax.plot(x, .035, marker=CARETDOWN, color=color, ms=6, zorder=5,
                transform=transform, gid=f"{gid}:nonpositive")
        value = f"{interval.center:.6f}".replace("-", "−")
        ax.annotate(value, (x, .035), xycoords=transform, xytext=(0, 5),
                    textcoords="offset points", rotation=90 if stacked_floor_values else 0,
                    ha="center", va="bottom", fontsize=8, color=color, zorder=6,
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": .3},
                    gid=f"{gid}:nonpositive-value")
        return
    ax.plot(x, interval.center, marker=marker, color=color, markerfacecolor=color if filled else "white",
            ms=5.7, zorder=4, gid=f"{gid}:centre")


def _tick_formatter(decimals):
    from matplotlib.ticker import FuncFormatter

    def fmt(value, _):
        label = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
        return "0" if label in ("0", "-0") else label

    return FuncFormatter(fmt)


def _energy_axis(ax, intervals):
    from matplotlib.ticker import LogLocator, MaxNLocator, NullFormatter

    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(_tick_formatter(6))
    ax.yaxis.set_minor_formatter(NullFormatter())
    positives = [value for interval in intervals
                 for value in (interval.lower, interval.center, interval.upper) if value > 0]
    if not positives:
        ax.set_ylim(.01, 1)
        ax.set_yticks([])
        ax.set_yticks([], minor=True)
        return
    min_positive = min(positives)
    low, high = min_positive / 1.35, max(positives) * 1.25
    if any(interval.center <= 0 for interval in intervals):
        # Keep a clear space for floor markers and signed labels. Their y
        # coordinates are in axes units and do not encode a positive value.
        low = min(low, min_positive / (high / min_positive) ** .62)
    ax.set_ylim(low, high)
    ticks = [v for v in LogLocator(subs=(1, 2, 5), numticks=10).tick_values(low, high)
             if low <= v <= high]
    if len(ticks) < 3:
        ticks = [v for v in MaxNLocator(nbins=4).tick_values(low, high) if low <= v <= high]
    ax.set_yticks(ticks[::max(1, math.ceil(len(ticks) / 5))])


def _held_out_label(row):
    label = f"{_name(row.model, 17)}\n{row.word}\n{PASS_LABEL[row.pass_status]}"
    if row.predictions:
        directions, ranges = [], []
        for initial, name in zip("BRT", HYPOTHESES):
            prediction = row.predictions[name]
            directions.append(f"{initial}{DIRECTION[prediction.direction]}")
            ratio = prediction.fit_ratio
            ranges.append(f"{initial} in" if ratio is None else f"{initial}×{ratio:.2g}")
        label += "\n" + "  ".join(directions) + "\n" + "  ".join(ranges)
    return label


def figure_a(plt, analysis, *, supplement=False):
    panels = analysis.panels[2:] if supplement else analysis.panels[:2]
    labels = [[_held_out_label(row) for row in panel.held_out] for panel in panels]
    intervals = [interval for panel in panels for row in panel.held_out if row.measured is not None
                 for interval in (row.measured, *(p.interval for p in row.predictions.values()))]
    notes = [
        "Bars show the measured interval and the fit-cell endpoint envelope (registered term: prediction interval).",
        "The envelope propagates fit-point uncertainty only. Hollow predictions overlap the measured interval. Filled predictions miss.",
        "A hollow measured circle indicates one pass. Shading marks MoE models. B = active-bytes, R = resident-size, T = time.",
        "Arrows show interval direction · ↑ above, ↓ below, ↔ overlapping the measured interval.",
        "Fit range · ‘in’ means within range. × gives the predictor divided by its nearest fit-range endpoint (outside range).",
        "MoE answer key · active means the resident-size line is above all three measured intervals (checked first).",
        "Resident means the active-bytes line is below all three. Mixed means neither pattern holds.",
        "Word key · bytes, resident and time mean only the named envelope overlaps. Unresolved means multiple envelopes overlap.",
        "Neither means no registered line predicts within the registered uncertainty.",
        "The words compare three frozen lines fitted on three dense models. Identifying physical traffic requires separate evidence.",
    ]
    if any(interval.lower <= 0 < interval.upper for interval in intervals):
        notes.append("Downward triangles mark intervals extending to zero or below.")
    if any(interval.center <= 0 for interval in intervals):
        notes.append("Downward carets mark nonpositive centres off the log scale. The labels give their signed values.")
    # Lay out the figure in inches so the heading, notes and multiline ticks
    # have room at either panel count and when any diagnostic lines appear.
    heading_lines = max(panel.moe_reading.count("\n") + 1 for panel in panels)
    label_lines = max(label.count("\n") + 1 for group in labels for label in group)
    heading_height = (heading_lines * 11.5 + 25) / 72
    tick_height = (label_lines * 11 + 14) / 72
    top = 1.02 + heading_height
    bottom = (len(notes) * 12 + 24) / 72 + tick_height
    gap = heading_height + tick_height + .17
    plot = 2.15
    height = top + bottom + len(panels) * plot + (len(panels) - 1) * gap
    fig, axes = plt.subplots(len(panels), 1, figsize=(12, height), sharey=True, squeeze=False)
    axes = axes[:, 0]
    fig.subplots_adjust(left=.095, right=.97, top=1 - top / height, bottom=bottom / height, hspace=gap / plot)
    prefix = "S1   " if supplement else "A   "
    _title(fig, prefix + "Held-out energy and frozen-line predictions", analysis.record)
    _series_legend(fig, STYLES, top=1 - .63 / height)
    fig.supylabel("Energy (J per decode forward pass)", x=.02, fontsize=11)
    _energy_axis(axes[0], intervals)
    for ax, panel, x_labels in zip(axes, panels, labels):
        _style_axis(ax)
        ax.set_title(BOUNDARIES[panel.boundary], loc="left", fontweight="bold", fontsize=11,
                     pad=heading_lines * 11.5 + 7)
        ax.text(0, 1.025, panel.moe_reading, transform=ax.transAxes, fontsize=9.4,
                va="bottom", color="#333333", gid="moe-reading")
        ax.grid(axis="y", color="#DDDDDD", lw=.65)
        if not any(row.measured is not None for row in panel.held_out):
            ax.text(.5, .55, "Held-out predictions unavailable", transform=ax.transAxes, ha="center")
        for index, row in enumerate(panel.held_out):
            if row.measured is None:
                continue
            stacked = sum(i.center <= 0 for i in (row.measured, *(p.interval for p in row.predictions.values()))) > 1
            _draw_interval(ax, index - .27, row.measured, "measured", f"{row.model}:measured",
                           filled=row.pass_status == "two_pass", stacked_floor_values=stacked)
            for offset, (name, prediction) in zip((-.09, .09, .27), row.predictions.items()):
                _draw_interval(ax, index + offset, prediction.interval, name, f"{row.model}:{name}",
                               filled=prediction.direction != "overlapping", stacked_floor_values=stacked)
        ax.set_xlim(-.52, len(panel.held_out) - .48)
        ax.set_xticks(range(len(panel.held_out)), x_labels, fontsize=8.5)
        for index, (row, label) in enumerate(zip(panel.held_out, ax.get_xticklabels())):
            if row.moe:
                ax.axvspan(index - .49, index + .49, facecolor=MOE_SHADE, zorder=0)
                label.set_fontweight("bold")
    for index, note in enumerate(reversed(notes)):
        y = (.23 + index * 12 / 72) / height
        fig.text(.095, y, note, fontsize=8.7, color="#444444", gid=f"h1-note-{index}")
    return fig


def _coefficient_text(interval):
    center, low, high = map(lambda number: Decimal(str(number)),
                            (interval.center, interval.lower, interval.upper))
    half = (high - low) / 2
    if not half:
        return [format(value.normalize(), "f") for value in (center, low, high)]
    rounded = half.quantize(Decimal(1).scaleb(half.adjusted() - 1))
    place = Decimal(1).scaleb(rounded.adjusted() - 1)
    values = [value.quantize(place) for value in (center, low, high)]
    return [format(value if value else abs(value), "f") for value in values]


def _fit_reading(band, boundary):
    estimate, lower, upper = _coefficient_text(band.epsilon)
    statistical = (f"Registered ε = {estimate} J per format-derived GB (fitted association)\n"
                   f"HC3 interval [{lower}, {upper}]")
    if boundary == "rails":
        return statistical
    if band.offset is None:
        return statistical + "\nMeter-offset interval unavailable"
    _, lower, upper = _coefficient_text(_interval(band.epsilon.center, *band.offset))
    change = "\nSign decision changes under meter offset" if band.statistical_decision != band.offset_decision else ""
    return (f"{statistical} · {band.statistical_decision}\n"
            f"Meter-offset interval [{lower}, {upper}] · {band.offset_decision}{change}")


def figure_b(plt, analysis):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.ticker import MaxNLocator

    fig, axes = plt.subplots(3, 1, figsize=(11.5, 12.5))
    fig.subplots_adjust(left=.105, right=.72, top=.835, bottom=.085, hspace=.72)
    _title(fig, "B   Decode power vs format-derived byte rate", analysis.record)
    handles = [Line2D([], [], color=FIT_COLOR, label="Two-term fit"),
               Patch(facecolor="#D5E5EF", label="Descriptive pointwise HC3 fitted-mean band"),
               Line2D([], [], color="#222222", marker="D", linestyle="none", label="MoE model")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, .925),
               ncols=len(handles), frameon=False)
    fig.supylabel("Decode power (W)", x=.024, fontsize=11)
    fig.supxlabel("Format-derived bytes per second (GB/s)", x=.412, y=.04, fontsize=11)
    for ax, panel in zip(axes, analysis.panels):
        _style_axis(ax)
        ax.set_title(BOUNDARIES[panel.boundary], loc="left", fontweight="bold", fontsize=11, pad=54)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.xaxis.set_major_formatter(_tick_formatter(3))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.yaxis.set_major_formatter(_tick_formatter(4))
        ax.grid(axis="y", color="#DDDDDD", lw=.65)
        points = sorted(panel.power_points, key=lambda point: (point.power, point.model))
        if panel.band is not None:
            band = panel.band
            low, high = min(p.bw for p in points), max(p.bw for p in points)
            grid = [low + (high - low) * i / 120 for i in range(121)]
            fitted, lower, upper = zip(*(band.at(bw) for bw in grid))
            ax.fill_between(grid, lower, upper, color="#D5E5EF", linewidth=0, gid="descriptive-band")
            ax.plot(grid, fitted, color=FIT_COLOR, lw=1.6, gid="two-term-fit")
            ax.text(0, 1.025, _fit_reading(band, panel.boundary), transform=ax.transAxes,
                    va="bottom", fontsize=9.4, gid="registered-epsilon")
            ax.text(.99, 1.025, f"Descriptive band · family k = {band.family_size}, df = {band.df}",
                    transform=ax.transAxes, va="bottom", ha="right", fontsize=9, gid="band-critical")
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
                    markeredgecolor="white", markeredgewidth=.6, ms=6, zorder=4, gid=f"{point.model}:power")
    fig.text(.105, .015, "The descriptive band uses the registered family's critical value. "
             "The statistical results for DC input and rest are conditional on the mapped meter energies.",
             fontsize=8.7, color="#444444")
    return fig


def figure_c(plt, analysis):
    from matplotlib.ticker import MaxNLocator

    panels = analysis.panels
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 6.7), sharex=True, sharey=True)
    fig.subplots_adjust(left=.225, right=.95, top=.75, bottom=.22, wspace=.32)
    _title(fig, "C   Held-out log ratios by frozen line", analysis.record)
    _series_legend(fig, HYPOTHESES, top=.885)
    fig.supxlabel("ln(measured energy / predicted energy)\n← Line above measured value   |   Line below measured value →",
                  x=.588, y=.083, fontsize=10)
    roster = tuple(row.model for row in panels[0].held_out)
    undefined = False
    for ax, panel in zip(axes, panels):
        _style_axis(ax)
        heading = BOUNDARIES[panel.boundary].replace(" (", "\n(")
        ax.set_title(heading, fontweight="bold", fontsize=10)
        ax.axvline(0, color="#555555", lw=.8, zorder=2)
        ax.grid(axis="x", color="#DDDDDD", lw=.65)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        ax.xaxis.set_major_formatter(_tick_formatter(4))
        ax.tick_params(axis="y", length=0)
        for index, row in enumerate(panel.held_out):
            if row.moe:
                ax.axhspan(index - .49, index + .49, facecolor=MOE_SHADE, zorder=0)
            if not row.predictions:
                ax.text(.04, index, row.word.capitalize(), transform=ax.get_yaxis_transform(),
                        fontsize=8, va="center", color="#555555")
            for offset, (name, prediction) in zip((-.24, 0, .24), row.predictions.items()):
                _, color, marker = STYLES[name]
                value = prediction.log_ratio
                face = "white" if prediction.direction == "overlapping" else color
                gid = f"{row.model}:{name}:log-ratio"
                if value is None:
                    undefined = True
                    ax.plot(1.045, index + offset, marker=marker, color=color, ms=5,
                            markerfacecolor=face, transform=ax.get_yaxis_transform(), clip_on=False, gid=gid)
                else:
                    ax.plot(value, index + offset, marker=marker, color=color, ms=5.5,
                            markerfacecolor=face, gid=gid)
    axes[0].set_ylim(len(roster) - .48, -.52)
    axes[0].set_yticks(range(len(roster)), [_name(name, 28) for name in roster])
    for row, label in zip(panels[0].held_out, axes[0].get_yticklabels()):
        label.set_fontweight("bold" if row.moe else "normal")
    fig.text(.225, .04, "Shading marks MoE models. Hollow symbols overlap the measured interval. Filled symbols miss.",
             fontsize=9, color="#444444")
    if undefined:
        fig.text(.225, .019, "Symbols outside the right axes indicate undefined log ratios.",
                 fontsize=9, color="#444444")
    return fig


def render(analysis, output):
    try:
        import matplotlib
    except ImportError as exc:
        raise ValueError("Matplotlib is required; install the project's analysis extra") from exc
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    output.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({**matplotlib.rcParamsDefault, "font.family": "DejaVu Sans",
                                "pdf.fonttype": 42, "text.parse_math": False}):
        for stem, build in zip(STEMS, (figure_a, figure_b, figure_c, _figure_s1)):
            fig = build(plt, analysis)
            try:
                fig.savefig(output / f"{stem}.pdf", metadata={"CreationDate": None, "ModDate": None})
                fig.savefig(output / f"{stem}.png", dpi=220)
            finally:
                plt.close(fig)
    provenance = {key: analysis.record[key] for key in ("stage", "synthetic", "predictions_sha256", "flags")}
    provenance.update(input_sha256=analysis.input_sha256, matplotlib_version=matplotlib.__version__,
                      bytes_figures_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    for key in ("fields_not_rebuilt", "manifest_sha256", "bytes_analysis_sha256"):
        if key in analysis.record:
            provenance[key] = analysis.record[key]
    (output / PROVENANCE).write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _figure_s1(plt, analysis):
    return figure_a(plt, analysis, supplement=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis_dir", type=Path, help="directory of held-out BYTES analysis outputs")
    parser.add_argument("--out", required=True, type=Path, help="directory for the figures and provenance")
    parser.add_argument("--synthetic", action="store_true", help="permit synthetic input and watermark the figures")
    args = parser.parse_args(argv)
    try:
        analysis = load_analysis(args.analysis_dir, allow_synthetic=args.synthetic)
        render(analysis, args.out)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f"BYTES figures refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
