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
STEMS = ("bytes-h1", "bytes-h1-dc", "bytes-h2", "fig-c-log-ratios", "fig-s1-h1-rest")
PROVENANCE = "figure_provenance.json"
CAPTION_DIR = Path(__file__).resolve().parents[1] / "figures" / "templates"
CAPTION_TEMPLATES = ("bytes-h1.caption.md", "bytes-h2.caption.md")
SHARED_SCALE_NOTE = "The rails and DC input panels share the same scale. "
# Fits the narrower arXiv profile at the builder's .97 width and .48 height.
PRINT_SIZE = (6.55, 4.40)
COMPACT_RAILS_SIZE = (6.55, 3.15)
PRINT_FONT = 7.5
MARKER_SIZE = 5
FLOOR_STRIP = .365
# Shape and position distinguish the series even in grayscale.
STYLES = {
    "measured": ("Measured", "#222222", "o"),
    "bytes": ("Active bytes", "#0072B2", "s"),
    "resident": ("Resident size", "#A73D00", "D"),
    "time": ("Time", "#007254", "^"),
}
HYPOTHESES = ("bytes", "resident", "time")
DIRECTION = {"above": "↑", "below": "↓", "overlapping": "↔"}
PASS_LABEL = {"one_pass": "1 pass", "two_pass": "2 passes", "no_pass": "No passes"}
FIT_COLOR = "#0072B2"
# The frozen evaluator's reasons for a boundary without an active-or-resident answer, and the caption sentence
# printed for each (review sol-review-pr1005r2-1204 R4).
NO_ANSWER = {
    "H1 requires complete fit cells":
        "No active-or-resident answer at this boundary (H1 requires complete fit cells).",
    "active or resident requires all three MoE points":
        "No active-or-resident answer at this boundary because fewer than three MoE models had a point.",
}
# A computed held-out point at a boundary without fit lines has no H1 word.
WORD_TEXT = {"unavailable": "no H1 word"}
MOE_SHADE = "#EAEAEA"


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
    moe_counts: tuple[tuple[int, int, int], ...]
    both_patterns: bool
    power_points: tuple[PowerPoint, ...]
    band: Band | None
    moe_reason: str | None = None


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
    if point["status"] != "computed":
        raise ValueError(f"H1 checks require a computed point for {model}")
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
        if interval.lower > observed.upper:
            direction = "above"
        elif interval.upper < observed.lower:
            direction = "below"
        else:
            direction = "overlapping"
        if check["consistent"] is not (direction == "overlapping"):
            raise ValueError(f"H1 consistency flag disagrees with the intervals for {model} ({hypothesis})")
        low, high = fit_ranges[hypothesis]
        predictor = _number(point[hypothesis])
        endpoint = min(max(predictor, low), high)
        fit_ratio = None if predictor == endpoint else predictor / endpoint
        value = check["log_ratio"]
        predictions[hypothesis] = Prediction(interval, direction, fit_ratio,
                                             None if value is None else _number(value))
    return HeldOut(model, moe, row["word"], pass_status, measured, predictions)


def _moe_summary(row, held_out):
    moe_models = {model.model for model in held_out if model.moe}
    available = {model.model: model.predictions for model in held_out if model.moe and model.predictions}
    counts = []
    for name in HYPOTHESES:
        directions = Counter(predictions[name].direction for predictions in available.values())
        counts.append(tuple(directions[status] for status in ("overlapping", "above", "below")))
    if row["answer"] == "missing":
        return tuple(counts), False
    misses = _index(row["misses"], "model")
    if len(moe_models) != 3 or misses.keys() != moe_models or available.keys() != moe_models:
        raise ValueError("MoE answer requires checks and misses for all three MoE models")
    for model, miss in misses.items():
        if (miss["resident_above"] is not (available[model]["resident"].direction == "above")
                or miss["bytes_below"] is not (available[model]["bytes"].direction == "below")):
            raise ValueError("MoE misses disagree with the H1 line directions")
    resident_above = all(miss["resident_above"] for miss in misses.values())
    bytes_below = all(miss["bytes_below"] for miss in misses.values())
    expected_answer = "active" if resident_above else "resident" if bytes_below else "mixed"
    if row["answer"] != expected_answer:
        raise ValueError("MoE answer disagrees with the registered resident-first rule")
    return tuple(counts), resident_above and bytes_below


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
    held.sort(key=lambda point: (point["moe"], _natural_key(point["model"])))
    power = tuple(PowerPoint(p["model"], p["moe"], _number(p["BW"]), _number(p["power"]))
                  for p in sorted(points, key=lambda p: p["model"]) if p["status"] == "computed")
    held_out = tuple(_held_out(p, h1.get(p["model"]), fit_ranges) for p in held)
    counts, both_patterns = _moe_summary(moe[0], held_out)
    reason = moe[0].get("reason") if moe[0]["answer"] == "missing" else None
    if moe[0]["answer"] == "missing" and reason not in NO_ANSWER:
        raise ValueError(f"unknown reason for the missing MoE answer at {boundary}")
    return Panel(boundary, held_out, moe[0]["answer"], counts, both_patterns, power, _power_band(h2[0], power),
                 reason)


def _word_text(word):
    return WORD_TEXT.get(word, word)


def _answer_sentence(panel):
    if panel.moe_answer != "missing":
        return f"The registered MoE answer is {panel.moe_answer}."
    if panel.moe_reason not in NO_ANSWER:
        raise ValueError(f"unknown reason for the missing MoE answer at {panel.boundary}")
    return NO_ANSWER[panel.moe_reason]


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
    ax.tick_params(length=3, color="#777777", labelsize=PRINT_FONT)
    ax.set_axisbelow(True)


def _series_legend(fig, names, top=.86):
    from matplotlib.lines import Line2D

    handles = [Line2D([], [], color=STYLES[name][1], marker=STYLES[name][2],
                      markersize=MARKER_SIZE, linestyle="none", label=STYLES[name][0],
                      fillstyle="full" if name == "measured" else "left", markerfacecoloralt="white")
               for name in names]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, top),
               ncols=len(handles), fontsize=PRINT_FONT, frameon=False)


def _print_heading(fig, title, record):
    fig.text(.055, .966, title, fontsize=10, fontweight="bold", va="top")
    status = " · ".join(label for label, present in
                        (("SYNTHETIC", record["synthetic"]), ("Commitment flagged", record["flags"])) if present)
    if status:
        fig.text(.97, .966, status, fontsize=PRINT_FONT, color="#805000",
                 fontweight="bold", va="top", ha="right")


def _natural_key(name):
    return ([int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)], name)


def _model_ids(analysis):
    held_out = {row.model: row.moe for panel in analysis.panels for row in panel.held_out}
    roles = {row.model: (False, row.moe) for panel in analysis.panels for row in panel.power_points}
    roles.update({name: (True, moe) for name, moe in held_out.items()})
    names = sorted(roles, key=lambda name: (*roles[name], _natural_key(name)))
    return {name: f"M{index}" for index, name in enumerate(names, 1)}


def _draw_interval(ax, x, interval, series, gid, *, filled, floor_strip, signed_row=None):
    from matplotlib.markers import CARETDOWN

    _, color, marker = STYLES[series]
    low, high = ax.get_ylim()
    if interval.upper > 0:
        if interval.lower > 0:
            lower = interval.lower
            caps = [lower, interval.upper]
        else:
            log_span = math.log(high / low)
            # The open arrow at the bottom of the positive scale shows the
            # interval continues beyond that scale. The filled caret sits in
            # a separate off-scale strip and represents the centre only.
            lower = min(interval.upper, low * math.exp((FLOOR_STRIP if floor_strip else .04) * log_span))
            cut_transform = ax.transData
            if floor_strip and signed_row is not None:
                from matplotlib.transforms import offset_copy

                # Place the tip of the 5.2 pt triangle on the separator.
                cut_transform = offset_copy(ax.transData, fig=ax.figure, y=5.2 / 2, units="points")
            ax.plot(x, lower, marker="v", markerfacecolor="white", color=color, ms=5.2,
                    transform=cut_transform, markeredgewidth=1.1, zorder=4, gid=f"{gid}:interval-cut")
            caps = [interval.upper]
        ax.vlines(x, lower, interval.upper, color=color, lw=1.05, zorder=3, gid=f"{gid}:interval")
        ax.hlines(caps, x - .082, x + .082, color=color, lw=1.1, zorder=3)
    if interval.center <= 0:
        transform = ax.get_xaxis_transform()
        caret_y = 0 if signed_row is not None else .028
        ax.plot(x, caret_y, marker=CARETDOWN, color=color, ms=6, zorder=5,
                transform=transform, gid=f"{gid}:nonpositive")
        value = f"{interval.center:.6f}".replace("-", "−")
        # In the shorter floor strip, stack horizontal readings by model, in
        # series order and in the same colours as their respective carets.
        label_x, offset, rotation = x, 5, 90
        font = {}
        if signed_row is not None:
            label_x, row_from_bottom = signed_row
            offset = 5.4 + row_from_bottom * 8.8
            rotation = 0
            font = {"fontfamily": "DejaVu Sans Mono"}
        ax.annotate(value, (label_x, caret_y), xycoords=transform, xytext=(0, offset), textcoords="offset points",
                    rotation=rotation, ha="center", va="bottom", fontsize=PRINT_FONT, color=color, zorder=6, **font,
                    gid=f"{gid}:nonpositive-value")
        return
    ax.plot(x, interval.center, marker=marker, color=color, markerfacecolor=color if filled else "white",
            ms=MARKER_SIZE, zorder=4, gid=f"{gid}:centre")


def _tick_formatter(decimals):
    from matplotlib.ticker import FuncFormatter

    def fmt(value, _):
        label = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
        return "0" if label in ("0", "-0") else label

    return FuncFormatter(fmt)


def _energy_axis(ax, intervals):
    from matplotlib.ticker import LogLocator, MaxNLocator, NullFormatter, NullLocator

    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(_tick_formatter(6))
    ax.yaxis.set_minor_formatter(NullFormatter())
    floor = any(interval.center <= 0 for interval in intervals)
    if floor:
        ax.plot([0, 1], [FLOOR_STRIP, FLOOR_STRIP], transform=ax.transAxes,
                color="#777777", lw=.6, gid="floor-separator")
    positives = [value for interval in intervals
                 for value in (interval.lower, interval.center, interval.upper) if value > 0]
    low, high = .01, 1
    ticks = []
    if positives:
        min_positive = min(positives)
        low, high = min_positive / 1.30, max(positives) * 1.25
        if floor:
            low = min(low, min_positive / (high / min_positive) ** .96)
        cutoff = low * (high / low) ** FLOOR_STRIP if floor else low
        ticks = [v for v in LogLocator(subs=(1, 2, 5), numticks=10).tick_values(cutoff, high)
                 if cutoff <= v <= high]
        if len(ticks) < 3:
            ticks = [v for v in MaxNLocator(nbins=4).tick_values(cutoff, high) if cutoff <= v <= high]
    ax.set_ylim(low, high)
    ax.set_yticks(ticks[::max(1, math.ceil(len(ticks) / (4 if floor else 5)))])
    if floor:
        # Let the axis reserve space between the strip label and the vertical title.
        strip_label = low * (high / low) ** (FLOOR_STRIP / 2)
        ax.set_yticks([strip_label], ["≤ 0"], minor=True, fontsize=PRINT_FONT)
        ax.tick_params(axis="y", which="minor", length=0, pad=5)
    elif not positives:
        ax.yaxis.set_minor_locator(NullLocator())
    return floor


def _held_out_label(row, model_id):
    lines = [model_id, PASS_LABEL[row.pass_status]]
    for initial, name in zip("BRT", HYPOTHESES):
        if name in row.predictions:
            prediction = row.predictions[name]
            ratio = prediction.fit_ratio
            distance = "in" if ratio is None else f"×{ratio:.3g}"
            lines.append(f"{initial}{DIRECTION[prediction.direction]}  {distance}")
    return "\n".join(lines)


def _intervals(panels):
    return [interval for panel in panels for row in panel.held_out if row.measured is not None
            for interval in (row.measured, *(p.interval for p in row.predictions.values()))]


def figure_a(plt, analysis, *, boundary="rails", supplement=False, compact_rails=False):
    boundary = "rest" if supplement else boundary
    if compact_rails and boundary != "rails":
        raise ValueError("compact layout requires the processor-rails boundary")
    (panel,) = [p for p in analysis.panels if p.boundary == boundary]
    labels = _model_ids(analysis)
    slot_labels = [_held_out_label(row, labels[row.model]) for row in panel.held_out]
    long_ratios = compact_rails and any(re.search(r"e[+-]\d", label) for label in slot_labels)
    fig, ax = plt.subplots(figsize=COMPACT_RAILS_SIZE if compact_rails else PRINT_SIZE)
    fig.subplots_adjust(left=.132, right=.985, bottom=.263, top=.795)
    if compact_rails:
        fig.subplots_adjust(bottom=.375 if long_ratios else .34, top=.85)
    title = {"rails": "Rails", "DC input": "DC input", "rest": "Rest"}[boundary]
    _print_heading(fig, f"{title} · held-out energy and frozen predictions", analysis.record)
    _series_legend(fig, STYLES, top=.932 if compact_rails else .907)
    ax.set_ylabel("Energy (J per decode forward pass)", fontsize=8)
    if compact_rails:
        ax.yaxis.label.set_y(.43)
    # The two principal figures have the same scale even when printed on
    # separate pages. Rest keeps its own scale because it is a difference.
    floor = _energy_axis(ax, _intervals(analysis.panels[:2] if boundary != "rest" else (panel,)))
    footer = "Prediction envelopes propagate dense fit-point uncertainty only."
    omitted = "Intervals entirely at or below zero are omitted."
    has_omitted = any(interval.upper <= 0 for interval in _intervals((panel,)))
    if compact_rails and has_omitted:
        footer += " " + omitted
    fig.text(.055, .008 if compact_rails else .025, footer + "\n"
             "↑ Above, ↓ below, ↔ overlaps the measured interval. See the caption for readings and model IDs.",
             fontsize=PRINT_FONT, va="bottom")
    if has_omitted and not compact_rails:
        fig.text(.055, .083, omitted, fontsize=PRINT_FONT, va="bottom")
    _style_axis(ax)
    ax.grid(axis="y", color="#DDDDDD", lw=.55)
    if not any(row.measured is not None for row in panel.held_out):
        ax.text(.5, .55, "Held-out predictions unavailable", transform=ax.transAxes, fontsize=8, ha="center")
    for index, row in enumerate(panel.held_out):
        if row.moe:
            ax.axvspan(index - .49, index + .49, facecolor=MOE_SHADE, zorder=0)
        if row.measured is None:
            continue
        series = [("measured", row.measured, row.pass_status == "two_pass")]
        series.extend((name, prediction.interval, prediction.direction != "overlapping")
                      for name, prediction in row.predictions.items())
        for signed_line, offset, (name, interval, filled) in zip((3, 2, 1, 0), (-.33, -.11, .11, .33), series):
            _draw_interval(ax, index + offset, interval, name, f"{row.model}:{name}",
                           filled=filled, floor_strip=floor, signed_row=(index, signed_line) if compact_rails else None)
    ax.set_xlim(-.54, len(panel.held_out) - .46)
    ax.set_xticks(range(len(panel.held_out)), slot_labels, fontsize=PRINT_FONT,
                  linespacing=1.30 if compact_rails else 1.05)
    if compact_rails:
        ax.tick_params(axis="x", pad=1, length=2)
    for row, label in zip(panel.held_out, ax.get_xticklabels()):
        label.set_fontweight("bold" if row.moe else "normal")
    if long_ratios:
        # Matplotlib bundles STIXGeneral. Its narrower figures leave room
        # for a three-digit exponent in every slot at the same point size.
        for label in ax.get_xticklabels():
            label.set_fontfamily("STIXGeneral")
            label.set_linespacing(1.65)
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
    statistical = f"ε = {estimate}\nHC3 [{lower}, {upper}]"
    if boundary == "rails":
        return statistical
    if band.offset is None:
        return statistical + "\nOffset unavailable"
    _, lower, upper = _coefficient_text(_interval(band.epsilon.center, *band.offset))
    return f"{statistical}\nOffset [{lower}, {upper}]"


def figure_b(plt, analysis):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.ticker import MaxNLocator

    fig, axes = plt.subplots(1, 3, figsize=PRINT_SIZE)
    fig.subplots_adjust(left=.101, right=.913, top=.744, bottom=.300, wspace=.62)
    _print_heading(fig, "Decode power and format-derived byte rate", analysis.record)
    labels = _model_ids(analysis)
    handles = [Line2D([], [], color=FIT_COLOR, label="Two-term fit"),
               Patch(facecolor="#D5E5EF", label="Descriptive HC3 band"),
               Line2D([], [], color="#222222", marker="D", markersize=MARKER_SIZE,
                      linestyle="none", label="MoE model")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, .915),
               ncols=len(handles), fontsize=PRINT_FONT, frameon=False)
    fig.supylabel("Decode power (W)", x=.018, fontsize=8)
    fig.supxlabel("Format-derived bytes per second (GB/s)", y=.098, fontsize=8)
    fig.text(.055, .025, "Fitted association ε (J per format-derived GB). See the caption for model IDs.\n"
             "DC input and rest statistical intervals are conditional on the mapped meter energies.",
             fontsize=PRINT_FONT, va="bottom")
    for ax, panel in zip(axes, analysis.panels):
        _style_axis(ax)
        title = {"rails": "Rails", "DC input": "DC input", "rest": "Rest"}[panel.boundary]
        ax.set_title(title, loc="left", fontweight="bold", fontsize=8, pad=19)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=3))
        ax.xaxis.set_major_formatter(_tick_formatter(3))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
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
            ax.text(0, -.165, _fit_reading(band, panel.boundary), transform=ax.transAxes,
                    va="top", fontsize=PRINT_FONT, gid="registered-epsilon")
            ax.text(0, 1.025, f"Band k = {band.family_size}, df = {band.df}",
                    transform=ax.transAxes, va="bottom", fontsize=PRINT_FONT, gid="band-critical")
        else:
            ax.text(0, 1.025, "Fit refused", transform=ax.transAxes,
                    va="bottom", fontsize=PRINT_FONT, color="#444444", gid="fit-refused")
        for index, point in enumerate(points):
            y = (index + .5) / len(points)
            ax.annotate(labels[point.model], xy=(point.bw, point.power), xytext=(1.055, y),
                        textcoords="axes fraction", fontsize=PRINT_FONT, va="center",
                        fontweight="bold" if point.moe else "normal",
                        arrowprops={"arrowstyle": "-", "color": "#999999", "lw": .6,
                                    "shrinkA": 3, "shrinkB": 3}, zorder=3)
            ax.plot(point.bw, point.power, marker="D" if point.moe else "o", color="#222222",
                    markeredgecolor="white", markeredgewidth=.6, ms=MARKER_SIZE, zorder=4,
                    gid=f"{point.model}:power")
    return fig


def figure_c(plt, analysis):
    from matplotlib.ticker import MaxNLocator

    panels = analysis.panels
    fig, axes = plt.subplots(1, 3, figsize=PRINT_SIZE, sharex=True, sharey=True)
    fig.subplots_adjust(left=.10, right=.93, top=.78, bottom=.20, wspace=.39)
    _print_heading(fig, "Held-out log ratios by frozen line", analysis.record)
    _series_legend(fig, HYPOTHESES, top=.885)
    fig.supxlabel("ln(measured energy / predicted energy)\n← Line above measured value   |   Line below measured value →",
                  x=.505, y=.058, fontsize=8)
    roster = tuple(row.model for row in panels[0].held_out)
    undefined = False
    for ax, panel in zip(axes, panels):
        _style_axis(ax)
        heading = BOUNDARIES[panel.boundary].split(" (")[0]
        ax.set_title(heading, fontweight="bold", fontsize=8)
        ax.axvline(0, color="#555555", lw=.8, zorder=2)
        ax.grid(axis="x", color="#DDDDDD", lw=.65)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        ax.xaxis.set_major_formatter(_tick_formatter(4))
        ax.tick_params(axis="y", length=0)
        for index, row in enumerate(panel.held_out):
            if row.moe:
                ax.axhspan(index - .49, index + .49, facecolor=MOE_SHADE, zorder=0)
            if not row.predictions:
                label = _word_text(row.word)
                ax.text(.04, index, label[:1].upper() + label[1:], transform=ax.get_yaxis_transform(),
                        fontsize=PRINT_FONT, va="center", color="#555555")
            for offset, (name, prediction) in zip((-.24, 0, .24), row.predictions.items()):
                _, color, marker = STYLES[name]
                value = prediction.log_ratio
                face = "white" if prediction.direction == "overlapping" else color
                gid = f"{row.model}:{name}:log-ratio"
                if value is None:
                    undefined = True
                    ax.plot(1.065, index + offset, marker=marker, color=color, ms=MARKER_SIZE,
                            markerfacecolor=face, transform=ax.get_yaxis_transform(), clip_on=False, gid=gid)
                else:
                    ax.plot(value, index + offset, marker=marker, color=color, ms=MARKER_SIZE,
                            markerfacecolor=face, gid=gid)
    axes[0].set_ylim(len(roster) - .48, -.52)
    model_ids = _model_ids(analysis)
    axes[0].set_yticks(range(len(roster)), [model_ids[name] for name in roster], fontsize=PRINT_FONT)
    for row, label in zip(panels[0].held_out, axes[0].get_yticklabels()):
        label.set_fontweight("bold" if row.moe else "normal")
    note = "Symbols beyond the right axis are undefined. " if undefined else ""
    fig.text(.5, .025, note + "The caption gives the model IDs.", ha="center",
             fontsize=PRINT_FONT, color="#444444")
    return fig


def _caption_templates():
    return {name: (CAPTION_DIR / name).read_bytes() for name in CAPTION_TEMPLATES}


def figure_captions(analysis, *, templates=None, compact_rails=False):
    if templates is None:
        templates = _caption_templates()
    h1, h2 = (templates[name].decode("utf-8").strip() for name in CAPTION_TEMPLATES)
    model_ids = _model_ids(analysis)
    models = ", ".join(f"{identifier} {name}" for name, identifier in model_ids.items())
    roster = f"Model IDs are {models}."
    rails, dc, rest = analysis.panels
    both = ("At this boundary the bytes line also underpredicts all three MoE models: "
            "each measured interval lay wholly below the resident-size envelope and wholly above the bytes envelope, "
            "so neither line predicts these models within the registered uncertainty.")
    captions = {}
    for stem, panel in zip(("bytes-h1", "bytes-h1-dc", "fig-s1-h1-rest"), (rails, dc, rest)):
        context = SHARED_SCALE_NOTE if panel.boundary != "rest" else "This panel shows the rest boundary. "
        counts = ", ".join(f"{label} {'/'.join(map(str, tally))}" for label, tally in zip("BRT", panel.moe_counts))
        model_words = ", ".join(f"{model_ids[row.model]} {_word_text(row.word)}" for row in panel.held_out)
        explanation = (f"MoE counts are {counts}. "
                       f"{_answer_sentence(panel)} Held-out readings are {model_words}. ")
        if panel.both_patterns:
            explanation += both + " "
        captions[stem] = f"{context}{h1} {explanation}{roster}"
        if compact_rails and panel.boundary == "rails":
            standalone = h1.replace(" (Figure 4)", "")
            captions["bytes-h1-compact"] = (
                f"{standalone} Under each model, readings at or below zero are printed as signed numbers, "
                "one row per series in top-to-bottom legend order (measured, active bytes, resident size, "
                "and time). The vertical scale is shared by the full report’s rails and DC-input panels, "
                f"so the strip marked ≤ 0 can be empty. {explanation}{roster}"
            )
    decisions = []
    for panel in (dc, rest):
        band = panel.band
        if band is not None and band.offset is not None:
            change = (" The sign decision changes under meter offset."
                      if band.statistical_decision != band.offset_decision else "")
            boundary = BOUNDARIES[panel.boundary].split(" (")[0]
            decisions.append(f"{boundary} sign decisions are HC3 {band.statistical_decision} "
                             f"and offset {band.offset_decision}.{change} ")
    captions["bytes-h2"] = f"{h2} {''.join(decisions)}{roster}"
    captions["fig-c-log-ratios"] = (
        "The log ratio is negative when the line predicts a value above the measured value. "
        "Hollow symbols mark interval overlap and filled symbols mark misses. Shading marks MoEs. "
        "Symbols outside the right axes mark undefined log ratios. " + roster
    )
    return captions


def render(analysis, output, *, compact_rails=False):
    try:
        import matplotlib
    except ImportError as exc:
        raise ValueError("Matplotlib is required; install the project's analysis extra") from exc
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    templates = _caption_templates()
    captions = figure_captions(analysis, templates=templates, compact_rails=compact_rails)
    output.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({**matplotlib.rcParamsDefault, "font.family": "DejaVu Sans",
                                "font.size": PRINT_FONT, "pdf.fonttype": 42, "text.parse_math": False}):
        plots = list(zip(STEMS, (figure_a, _figure_dc, figure_b, figure_c, _figure_s1), strict=True))
        if compact_rails:
            plots.append(("bytes-h1-compact", _figure_compact_rails))
        for stem, build in plots:
            fig = build(plt, analysis)
            try:
                fig.savefig(output / f"{stem}.pdf", metadata={"CreationDate": None, "ModDate": None})
                fig.savefig(output / f"{stem}.png", dpi=220)
            finally:
                plt.close(fig)
            (output / f"{stem}.caption.md").write_text(captions[stem] + "\n", encoding="utf-8")
    provenance = {key: analysis.record[key] for key in ("stage", "synthetic", "predictions_sha256", "flags")}
    provenance.update(input_sha256=analysis.input_sha256, matplotlib_version=matplotlib.__version__,
                      bytes_figures_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      caption_template_sha256={name: hashlib.sha256(raw).hexdigest() for name, raw in templates.items()})
    for key in ("fields_not_rebuilt", "manifest_sha256", "bytes_analysis_sha256"):
        if key in analysis.record:
            provenance[key] = analysis.record[key]
    (output / PROVENANCE).write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _figure_s1(plt, analysis):
    return figure_a(plt, analysis, supplement=True)


def _figure_dc(plt, analysis):
    return figure_a(plt, analysis, boundary="DC input")


def _figure_compact_rails(plt, analysis):
    return figure_a(plt, analysis, compact_rails=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis_dir", type=Path, help="directory of held-out BYTES analysis outputs")
    parser.add_argument("--out", required=True, type=Path, help="directory for the figures and provenance")
    parser.add_argument("--synthetic", action="store_true", help="permit synthetic input and watermark the figures")
    parser.add_argument("--compact-rails", action="store_true", help="also write the compact processor-rails figure")
    args = parser.parse_args(argv)
    try:
        analysis = load_analysis(args.analysis_dir, allow_synthetic=args.synthetic)
        render(analysis, args.out, compact_rails=args.compact_rails)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f"BYTES figures refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
