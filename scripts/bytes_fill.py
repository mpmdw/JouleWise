#!/usr/bin/env python3
"""Render Paper 1 BYTES slots from released stage-2 table records."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import bytes_fill_twin as twin


BOUNDARIES = {"rails": "rails", "DC input": "dc", "rest": "rest"}
# RL-246 §4.2 item 4 leaves S1 and S2 to the figure workflow. Its
# §§2.1 and 2.3 leave X5's three pack-wide answers to the lead.
LEAD_FILLED = frozenset(
    [f"P1-BY-FIG-S{number}" for number in (1, 2)] +
    [f"P1-BY-X5-AR-{boundary}" for boundary in BOUNDARIES.values()]
)
PRIMARY = ("gross primary", "primary")
HYPOTHESES = {"bytes": "b", "resident": "R", "time": "τ"}
MODEL_MARK = "Llama-3.3-70B"
FIT_INCOMPLETE = "H1 requires complete fit cells"
SESSIONS_HOLD = "HOLD session census unavailable"
H1_CAVEAT = ("The word is a predictive comparison of three frozen lines fitted on three dense models. "
             "A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), "
             "so the word does not identify which physical traffic sets the energy.")
BOTH_PATTERNS = ("At this boundary the bytes line also underpredicts all three MoE models: each measured interval "
                 "lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither "
                 "line predicts these models within the registered uncertainty.")
CAPTION_NOTE = (
    "† Per-request decode durations of this model's pass-1 session were read and published "
    "before the stage-1 commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. "
    "The model stays in the registered families."
)
DENSE = ("Dense held-out models test linearity over the format-derived bytes range; "
         "their small rival splits do not identify the hypothesis.")
NO_WORD_NOTE = "no H1 word; the reason column says whether the model's rows were withheld-missing or its passes refused."
TABLE_IDS = ("P1-BY-TABLE", "P1-BY-H1-TABLE", "P1-BY-H2-TABLE")
AR_MISSES = "P1-BY-AR-MISSES"
AR_RELATIONS = {
    "overlap": "overlapped the measured interval",
    "above": "missed above the measured interval",
    "below": "missed below the measured interval",
}

PASS_FIELDS = (
    "status", "reason", "n_r", "n_b", "mean_j", "lower_j", "upper_j", "h_j", "B_j",
    "drift_scale", "rails_attribution_floor_j", "meter_attribution_floor_j",
    "battery_term_mean_j", "battery_term_max_j", "battery_nonzero_run_count",
    "battery_phase_edge_max_j", "withheld_row_count", "below_minimum",
)
POINT_FIELDS = (
    "status", "reason", "pass_status", "mean_j", "lower_j", "upper_j", "h_j", "B_j",
    "pass_difference_j", "e", "lower", "upper", "time", "power", "power_half_w", "BW",
    "bytes", "resident", "battery_term_mean_j", "battery_term_max_j",
    "battery_nonzero_run_count", "battery_phase_edge_max_j",
)
H1_CHECK_FIELDS = ("hypothesis", "measured_lower", "measured_upper", "prediction_lower",
                   "prediction_upper", "consistent", "log_ratio", "log_status")
FIT_FIELDS = ("status", "reason", "n", "p", "df", "coefficients", "intervals", "ols_intervals",
              "standard_errors", "ols_standard_errors", "vif", "vif_status", "correlation",
              "offset_intervals", "coefficient_decisions", "offset_decisions", "systematics_flag",
              "d_beta_d_delta_per_ms", "sensitivity_units", "sensitivity_flag")
TERMS = {
    "two_term": ("P₀", "ε"),
    "resident_extended": ("P₀", "ε", "ρ"),
    "tier": ("P₀", "ε", "ρ"),
    "rest": ("c", "ε_rest", "λ"),
}

# Paths below are projections of the registered summary records. In particular
# passes are pass summaries nested in a model, never member or per-run records.
ANALYSIS_READS = {
    "analysis_record.json": {
        **dict.fromkeys(("stage", "synthetic", "predictions_sha256", "manifest_sha256", "flags", "fields_not_rebuilt", "H1_checks")),
        "bytes_analysis_sha256": dict.fromkeys(("committed", "evaluating")),
    },
    "model_estimates.json": {
        **dict.fromkeys(("model", "boundary", "basis", "selection", "role", "moe", *POINT_FIELDS)),
        "passes": {**dict.fromkeys(("pass_id", *PASS_FIELDS)),
                   "without_assisted": dict.fromkeys(PASS_FIELDS)},
        "without_assisted": dict.fromkeys(PASS_FIELDS),
    },
    "h1.json": {**dict.fromkeys(("model", "boundary", "basis", "selection", "role",
                                "pass_id", "word", "status", "reason")),
                "checks": dict.fromkeys(H1_CHECK_FIELDS)},
    "moe.json": dict.fromkeys(("boundary", "basis", "selection", "answer", "reason")),
    "h2.json": {
        **dict.fromkeys(("boundary", "basis", "selection", "analysis", "n", "k",
                         "resident_adds_nothing", "resident_adds_nothing_offset")),
        **{name: dict.fromkeys(FIT_FIELDS) for name in TERMS},
        **dict.fromkeys(("primary_intervals", "sensitivity_intervals"), {"term": None}),
        "tier_deviations": dict.fromkeys(("model", "status", "reason", "deviation_w", "lower_w",
                                        "upper_w", "predicted_w", "prediction_half_w", "measured_half_w")),
        "loo_description": dict.fromkeys(("model", "status", "reason", "predicted_w", "observed_w")),
    },
    "unavailable.json": dict.fromkeys(("boundary", "basis", "selection", "reason")),
}
# Inventory members are hashed as opaque bytes, including any non-table members.
HEX = re.compile(r"[0-9a-f]{64}")
INVENTORY_LINE = re.compile(r"([0-9a-f]{64}) [ *](?:\./)?([A-Za-z0-9_.-]+)")
FILL_INDEX_ROW = re.compile(r"^\|[ \t]*`(P1-(?:BY-[^`|\r\n]+|ABS-PART2|RELEASE-BYTES))`[ \t]*\|", re.M)
BY_AGREE_2 = (
    "The first stage-2 comparison stopped: 4 of 268,086 fields were above the bar, all of them the meter "
    "attribution floor of one held-out model's first pass on its flagged-inclusive lines, at DC input and at rest. "
    "The stop was attributed from the registration's text and the programs, from field names and counts alone, "
    "before anyone had read a held-out value (deviation BY-AGREE-2). The analysis and the twin agreed on that floor. "
    "The comparison program was also comparing it with the twin's floor for the primary line, which is a different "
    "quantity. That second comparison was removed for flagged-inclusive lines, for the meter floor and for the "
    "rails floor, which shared it and had not differed. Neither implementation, no output and no commitment "
    "changed, and only the comparison was run again. The counts above are from the corrected program (`{digest}`)."
)


class Hold(Exception):
    """An input or output gate failed with a result-free diagnostic."""


@contextmanager
def slot_sources(*markers):
    try:
        yield
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, ArithmeticError):
        raise Hold(f"paper slot sources for {', '.join(markers)}") from None


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_file(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError
    return path.read_bytes()


def fill_index_rows(path):
    """Return the ID and full text of each BYTES row in index order."""
    return fill_index_rows_from_bytes(read_file(path))


def fill_index_rows_from_bytes(raw):
    text = raw.decode("utf-8").replace("\r\n", "\n")
    return [(match[1], line) for line in text.split("\n")
            if (match := FILL_INDEX_ROW.match(line))]


def fill_index_sha256(rows):
    """Hash complete UTF-8 BYTES rows, each terminated by one LF."""
    return sha256("".join(line + "\n" for _, line in rows).encode("utf-8")).hexdigest()


def verify_fill_index(path, slots, expected_sha=None, *, raw=None):
    """Compare the index's BYTES rows with the fills and the ruled lead-owned rows."""
    try:
        rows = fill_index_rows(path) if raw is None else fill_index_rows_from_bytes(raw)
    except (OSError, ValueError):
        raise Hold("fill index") from None
    indexed = {slot for slot, _ in rows}
    if len(indexed) != len(rows) or indexed != slots.keys() | LEAD_FILLED or slots.keys() & LEAD_FILLED:
        raise Hold("fill index")
    if expected_sha is not None and expected_sha != fill_index_sha256(rows):
        raise Hold("fill index digest")


def verify_inventory(root, expected):
    path = root / "analysis-output.sha256"
    try:
        raw = read_file(path)
        if sha256(raw).hexdigest() != expected:
            raise ValueError
        names = set()
        records = {}
        for line in raw.decode("ascii").splitlines():
            match = INVENTORY_LINE.fullmatch(line)
            if not match:
                raise ValueError
            want, name = match.groups()
            if name in names or name in (".", "..", path.name):
                raise ValueError
            member = root / name
            if name in ANALYSIS_READS:
                records[name] = read_file(member)
                actual = sha256(records[name]).hexdigest()
            else:
                actual = digest(member)
            if actual != want:
                raise ValueError
            names.add(name)
    except (OSError, ValueError):
        raise Hold("analysis-output inventory") from None
    if not ANALYSIS_READS.keys() <= names:
        raise Hold("analysis printed-table records")
    return records


def project(value, shape):
    if shape is None or value is None:
        return value
    if isinstance(value, list):
        return [project(item, shape) for item in value]
    return {key: project(value[key], children) for key, children in shape.items() if key in value}


def load_json(path):
    return json.loads(read_file(path))


def load_analysis(records):
    return {name.removesuffix(".json"): project(json.loads(records[name]), shape)
            for name, shape in ANALYSIS_READS.items()}


def model_label(name):
    label = name.removesuffix("-4bit").removesuffix("-Instruct")
    return label + "†" if label == MODEL_MARK else label


def group(record):
    return record["boundary"], record["basis"], record["selection"]


def unsigned_zero(text):
    return text[1:] if text.startswith("-") and Decimal(text).is_zero() else text


@dataclass(frozen=True)
class Cell:
    value: object
    decimals: int | str | None = None

    def text(self):
        if self.value is None:
            return "—"
        if isinstance(self.value, bool):
            return "yes" if self.value else "no"
        if self.decimals == "g":
            return format(Decimal(f"{self.value:.2g}"), "f")
        if self.decimals == "diagnostic":
            return "0" if self.value == 0 else format(Decimal(f"{self.value:.6g}"), "f")
        if isinstance(self.decimals, int):
            if self.decimals < 0:
                text = format(round(self.value, self.decimals), ".0f")
            else:
                text = f"{self.value:.{self.decimals}f}"
            return unsigned_zero(text)
        return str(self.value)


def energy(value, *, per_step=False):
    return Cell(value, 6 if per_step else 3)


def power(value):
    return Cell(value, 4)


def render_cell(row, name):
    return row.get(name, Cell(None)).text()


def primary_pass(record):
    cells = {"status": Cell(record.get("status")), "reason": Cell(record.get("reason"))}
    if record.get("status") == "missing":
        cells["withheld rows"] = Cell(record["withheld_row_count"])
    if record.get("status") == "computed" or record.get("mean_j") is not None:
        for field, name in PASS_ENERGIES.items():
            cells[name] = energy(record.get(field))
        cells["drift scale"] = Cell(record.get("drift_scale"), 6)
        for field, name in CELL_COUNTS.items():
            cells[name] = Cell(record.get(field))
    return cells


PASS_ENERGIES = {
    "mean_j": "m", "lower_j": "m lower", "upper_j": "m upper", "h_j": "h", "B_j": "B",
    "rails_attribution_floor_j": "rail floor", "meter_attribution_floor_j": "meter floor",
    "battery_term_mean_j": "battery mean", "battery_term_max_j": "battery max",
    "battery_phase_edge_max_j": "largest v",
}
CELL_COUNTS = {"n_r": "repeat units", "n_b": "quad units", "battery_nonzero_run_count": "nonzero battery runs"}
MEAN_ENERGIES = {field: name for field, name in PASS_ENERGIES.items()
                 if field not in ("rails_attribution_floor_j", "meter_attribution_floor_j")}
MEAN_ENERGIES["pass_difference_j"] = "pass 2 minus pass 1"
MEAN_FIELDS = {"e": ("e", 6), "lower": ("e lower", 6), "upper": ("e upper", 6),
               "time": ("τ", 6), "power": ("P̄", 4), "power_half_w": ("P̄ half-width", 4),
               "BW": ("BW", 3), "bytes": ("b", 3), "resident": ("R", 3)}
PASS_STATUS = {"two_pass": "two passes", "one_pass": "one pass", "no_pass": "no pass"}


def primary_table8(points):
    rows = {}
    for point in points:
        key = (*group(point), model_label(point["model"]))
        rows[(*key, "pass mean")] = cells = {
            "status": Cell(point["status"]), "reason": Cell(point.get("reason")),
            "pass status": Cell(PASS_STATUS[point["pass_status"]]),
        }
        if point["status"] == "computed":
            for field, name in MEAN_ENERGIES.items():
                cells[name] = energy(point.get(field))
            for field, (name, decimals) in MEAN_FIELDS.items():
                if field in ("e", "lower", "upper"):
                    cells[name] = energy(point[field], per_step=True)
                elif field in ("power", "power_half_w"):
                    cells[name] = power(point[field])
                else:
                    cells[name] = Cell(point[field], decimals)
            cells["nonzero battery runs"] = Cell(point.get("battery_nonzero_run_count"))
        for record in point["passes"]:
            line = f"pass {record['pass_id']}"
            rows[(*key, line)] = primary_pass(record)
            if "without_assisted" in record:
                instance = primary_pass(record["without_assisted"])
                instance["below registered minimum"] = Cell(record["without_assisted"].get("below_minimum", False))
                rows[(*key, line + " without assisted members")] = instance
        if "without_assisted" in point:
            record = point["without_assisted"]
            rows[(*key, "pass mean without assisted members")] = {
                "m": energy(record.get("mean_j")),
                "m lower": energy(record.get("lower_j")),
                "m upper": energy(record.get("upper_j")),
                "below registered minimum": Cell(record.get("below_minimum", False)),
            }
    return rows


def primary_table9(analysis):
    rows = {}
    incomplete = incomplete_h1(analysis)
    for record in analysis["h1"]:
        if record["role"] != "heldout" or (record["basis"], record["selection"]) != PRIMARY:
            continue
        key = (record["boundary"], model_label(record["model"]))
        if record["boundary"] in incomplete:
            continue
        if record["pass_id"] != "mean":
            rows[(*key, f"pass {record['pass_id']} (description)")] = {"word": Cell(record["word"])}
            continue
        if record.get("status") == "missing":
            rows[(*key, "pass mean")] = {"word": Cell("missing"), "reason": Cell(record["reason"])}
            continue
        rows[(*key, "pass mean")] = cells = {"word": Cell(record["word"])}
        for check in record["checks"]:
            lo, hi = check["measured_lower"], check["measured_upper"]
            cells["measured lower"] = energy(lo, per_step=True)
            cells["measured upper"] = energy(hi, per_step=True)
            term = HYPOTHESES[check["hypothesis"]]
            for endpoint in ("lower", "upper"):
                cells[f"{term} {endpoint}"] = energy(check[f"prediction_{endpoint}"], per_step=True)
            cells[f"{term} consistent"] = Cell(check["consistent"])
            cells[f"{term} relation"] = Cell(AR_RELATIONS[h1_relation(check)])
            cells[f"{term} ln ratio"] = (Cell("null (status `undefined_nonpositive`)")
                if check["log_status"] == "undefined_nonpositive" else
                Cell(check["log_ratio"], 4))
    for point in analysis["model_estimates"]:
        if point["role"] == "heldout" and (point["basis"], point["selection"]) == PRIMARY:
            key = (point["boundary"], model_label(point["model"]), "pass mean")
            if point["boundary"] in incomplete:
                rows[key] = cells = {"reason": Cell(FIT_INCOMPLETE)}
                if point["status"] == "computed":
                    for label, key in (("measured", "e"), ("measured lower", "lower"), ("measured upper", "upper")):
                        cells[label] = energy(point[key], per_step=True)
            elif key not in rows:
                raise Hold("analysis printed-table records")
    return rows


def incomplete_h1(analysis):
    return {row["boundary"] for row in analysis["unavailable"]
            if (row["basis"], row["selection"]) == PRIMARY and row["reason"] == FIT_INCOMPLETE}


def h1_relation(check):
    lo, hi = check["prediction_lower"], check["prediction_upper"]
    measured_lo, measured_hi = check["measured_lower"], check["measured_upper"]
    if lo <= hi and measured_lo <= measured_hi:
        if check["consistent"] is True and lo <= measured_hi and measured_lo <= hi:
            return "overlap"
        if check["consistent"] is False and lo > measured_hi:
            return "above"
        if check["consistent"] is False and hi < measured_lo:
            return "below"
    raise Hold("MoE directional checks")


def primary_ar_misses(analysis):
    """RL-239 §4: describe the three gross-primary, pass-mean H1 checks."""
    h1_rows = {}
    for row in analysis["h1"]:
        if (row["basis"], row["selection"]) == PRIMARY and row["pass_id"] == "mean" and row["role"] == "heldout":
            key = row["boundary"], row["model"]
            if key in h1_rows:
                raise Hold("MoE directional checks")
            h1_rows[key] = row
    incomplete_fit = incomplete_h1(analysis)
    rows = {}
    for point in analysis["model_estimates"]:
        if not point["moe"] or (point["basis"], point["selection"]) != PRIMARY:
            continue
        boundary, model = point["boundary"], point["model"]
        key = boundary, model_label(model)
        record = h1_rows.get((boundary, model))
        if boundary in incomplete_fit:
            rows[key] = {"reason": Cell(FIT_INCOMPLETE)}
            continue
        if record is None:
            raise Hold("MoE directional checks")
        if record.get("status") == "missing":
            if point["status"] == "computed" or record.get("reason") != point.get("reason"):
                raise Hold("MoE directional checks")
            rows[key] = {"reason": Cell(record["reason"])}
            continue
        relations = {}
        for check in record["checks"]:
            rival = check["hypothesis"]
            if rival in relations:
                raise Hold("MoE directional checks")
            relations[rival] = Cell(h1_relation(check))
        if relations.keys() != HYPOTHESES.keys():
            raise Hold("MoE directional checks")
        rows[key] = relations
    return rows


def h2_number(value, half):
    rounded = float(f"{abs(half):.2g}")
    decimals = 1 - math.floor(math.log10(rounded)) if rounded else None
    return Cell(value, decimals)


def measure_deviation(row):
    fields = {"deviation": "deviation_w", "predicted": "predicted_w", "lower": "lower_w", "upper": "upper_w"}
    return {label: power(row[field]) for label, field in fields.items()}


def primary_table10(analysis):
    rows = {}
    for record in analysis["h2"]:
        kind = record["analysis"]
        if kind == "two_pass_sensitivity" and record["n"] == 0:
            continue  # Registration Addendum 7 D9(c): no subset exists.
        key = (*group(record), kind)
        intervals = record["sensitivity_intervals" if kind == "two_pass_sensitivity" else "primary_intervals"]
        for fit_name, terms in TERMS.items():
            if record[fit_name] is None:
                continue
            fit = record[fit_name]
            fit_key = (*key, fit_name)
            rows[(*fit_key, "fit")] = {
                **{field: Cell(fit.get(field)) for field in ("n", "p", "df", "status", "reason")},
                "divisor": Cell(record["k"]),
                "intervals emitted": Cell(len(intervals)),
                "VIF": Cell(fit.get("vif"), "g"),
                "VIF status": Cell(fit.get("vif_status")),
                "r": Cell(fit.get("correlation"), 9),
            }
            if fit_name == "resident_extended" and fit["status"] == "computed":
                rows[(*fit_key, "fit")]["registered ρ decision"] = Cell(fit_words(record["resident_adds_nothing"]))
                if "resident_adds_nothing_offset" in record:
                    rows[(*fit_key, "fit")]["offset ρ decision"] = Cell(fit_words(record["resident_adds_nothing_offset"]))
            if fit["status"] != "computed":
                continue
            for index, term in enumerate(terms):
                lo, hi = fit["intervals"][index]
                half = (hi - lo) / 2
                ols_lo, ols_hi = fit["ols_intervals"][index]
                rows[(*fit_key, term)] = cells = {
                    ("P₀ or c (W)" if index == 0 else "estimate"): h2_number(fit["coefficients"][index], half),
                    "HC3 lower": h2_number(lo, half), "HC3 upper": h2_number(hi, half),
                    "OLS lower": h2_number(ols_lo, half), "OLS upper": h2_number(ols_hi, half),
                    "HC3 SE": h2_number(fit["standard_errors"][index], half),
                    "OLS SE": h2_number(fit["ols_standard_errors"][index], half),
                }
                if "offset_intervals" in fit:
                    lo, hi = fit["offset_intervals"][index]
                    cells.update({"offset lower": h2_number(lo, half), "offset upper": h2_number(hi, half)})
                    cells["coefficient decision"] = Cell(fit["coefficient_decisions"][index])
                    cells["offset decision"] = Cell(fit["offset_decisions"][index])
                    cells["label-offset status"] = Cell("available")
                elif fit.get("systematics_flag"):
                    cells["label-offset status"] = Cell(fit["systematics_flag"])
                if fit.get("sensitivity_flag"):
                    cells["sensitivity_flag"] = Cell(fit["sensitivity_flag"])
                if "d_beta_d_delta_per_ms" in fit:
                    cells["dβ/dδ"] = Cell(fit["d_beta_d_delta_per_ms"][index], "diagnostic")
                    cells["dβ/dδ units"] = Cell(fit["sensitivity_units"][index])
        for dev in record["tier_deviations"]:
            rows[(*key, "tier deviation", model_label(dev["model"]))] = cells = {"status": Cell(dev["status"])}
            if dev["status"] == "computed":
                cells.update(measure_deviation(dev))
                for label in ("prediction", "measured"):
                    value = dev[f"{label}_half_w"]
                    cells[f"{label} half-width"] = power(value)
            else:
                cells["reason"] = Cell(dev["reason"])
        for loo in record["loo_description"]:
            rows[(*key, "leave-one-out (description)", model_label(loo["model"]))] = cells = {
                "status": Cell(loo["status"]),
                "observed": power(loo["observed_w"]),
            }
            if loo["status"] == "computed":
                cells["predicted"] = power(loo["predicted_w"])
            else:
                cells["reason"] = Cell(loo["reason"])
    return rows


# Reader derivation from twin structures. This path never calls the primary
# projections or reads the analysis records.
TWIN_MEAN = {
    "m": "E_dec_j", "m lower": "E_dec_lower_j", "m upper": "E_dec_upper_j", "h": "h_j", "B": "B_j",
    "pass 2 minus pass 1": "pass_difference_E_dec_j", "e": "e_j_per_step",
    "e lower": "e_lower_j_per_step", "e upper": "e_upper_j_per_step", "τ": "tau_s_per_step",
    "P̄": "P_mean_w", "P̄ half-width": "P_half_width_w", "BW": "BW_GB_per_s",
    "b": "b_GB_per_step", "R": "R_GB", "battery mean": "battery_term_mean_j",
    "battery max": "battery_term_max_j", "nonzero battery runs": "battery_nonzero_run_count",
    "largest v": "battery_phase_edge_max_j",
}
TWIN_PASS = {
    "m": "mean_j", "m lower": "lower_j", "m upper": "upper_j", "h": "h_j", "B": "B_j",
    "drift scale": "drift_scale", "rail floor": "rails_attribution_floor_j",
    "meter floor": "meter_attribution_floor_j", "repeat units": "n_r", "quad units": "n_b",
    "battery mean": "battery_term_mean_j", "battery max": "battery_term_max_j",
    "nonzero battery runs": "battery_nonzero_run_count", "largest v": "battery_phase_edge_max_j",
}
TWIN_BOUNDARIES = {"rails": "rails", "DC input": "dc_input", "rest": "rest"}
TWIN_VARIANTS = {
    ("gross primary", "primary"): "gross", ("idle-subtracted secondary", "primary"): "idle_subtracted",
    ("gross primary", "flagged-inclusive"): "flagged_inclusive",
    ("idle-subtracted secondary", "flagged-inclusive"): "idle_flagged_inclusive",
}
TWIN_HYPOTHESES = {"bytes": "b", "resident": "R", "time": "τ"}
TWIN_MISS_CODES = {(True, None): "overlap", (False, "prediction_above"): "above",
                   (False, "prediction_below"): "below"}
TWIN_FITS = {
    "simple": ("two_term", ("P₀", "ε")), "resident_extended": ("resident_extended", ("P₀", "ε", "ρ")),
    "tier": ("tier", ("P₀", "ε", "ρ")), "rest_model": ("rest", ("c", "ε_rest", "λ")),
}
TWIN_FIT_WORDS = {
    True: "resident adds nothing", False: "the fitted ρ interval lies wholly above zero",
    None: "unavailable",
}
TWIN_NAMES = {
    "pass_mean": "two passes", "one_pass": "one pass", "no_pass": "no pass",
    "ok": "computed", "missing": "missing", "refused_no_pass_computed": "unavailable",
    "not_evaluated": "not_evaluated",
}
TWIN_COEFFICIENTS = {"P₀": "P0", "c": "c", "ε": "epsilon_j_per_GB", "ρ": "rho_j_per_GB",
                     "ε_rest": "epsilon_rest_j_per_GB", "λ": "lambda"}


def twin_model_label(name):
    model = re.sub(r"(?:-Instruct)?-4bit$", "", name)
    return "Llama-3.3-70B†" if model == "Llama-3.3-70B" else model


def twin_pass_values(estimate, *, diagnostic=False):
    code = estimate["status"]
    status = TWIN_NAMES.get(code, "unavailable")
    reason = estimate.get("reason")
    if code == "refused_below_minimum":
        reason = "fewer than five kept units per stratum"
    elif code == "missing":
        reason = "withheld rows missing"
    row = {"status": status, "reason": reason}
    if code == "ok":
        row.update({label: estimate.get(key) for label, key in TWIN_PASS.items()})
    if code == "missing":
        row["withheld rows"] = estimate["withheld_row_count"]
    if diagnostic:
        row["below registered minimum"] = estimate["below_minimum"]
        # The primary also supplies a point without an interval at 1 unit.
        # This twin status cannot attest that point. A difference holds the fill.
        if code == "refused_below_minimum":
            row["reason"] = "sample variance requires at least two units per stratum"
    return row


def twin_table8(output):
    rows = {}
    for name, passes in output["cells"].items():
        model = twin_model_label(output["manifest"][name]["model"])
        for (basis, selection), variant in TWIN_VARIANTS.items():
            for boundary, tb in TWIN_BOUNDARIES.items():
                key = (boundary, basis, selection, model)
                mean = passes["passes_mean"]["boundaries"][tb]["quantities"][variant]
                rows[(*key, "pass mean")] = row = {
                    "status": TWIN_NAMES[mean["status"]], "reason": mean.get("reason"),
                    "pass status": TWIN_NAMES[mean["label"]],
                }
                if mean["status"] == "ok":
                    row.update({field: mean.get(source) for field, source in TWIN_MEAN.items()})
                if "without_assisted" in mean:
                    wa = mean["without_assisted"]
                    rows[(*key, "pass mean without assisted members")] = {
                        "m": wa.get("E_dec_j"), "m lower": wa.get("E_dec_lower_j"),
                        "m upper": wa.get("E_dec_upper_j"), "below registered minimum": wa["below_minimum"],
                    }
                for pk in sorted(passes.keys() - {"passes_mean"}):
                    block = passes[pk]["boundaries"][tb]
                    est = block.get(variant, block)
                    line = f"pass {int(pk.removeprefix('pass'))}"
                    rows[(*key, line)] = twin_pass_values(est)
                    if "without_assisted" in est:
                        rows[(*key, line + " without assisted members")] = twin_pass_values(
                            est["without_assisted"], diagnostic=True)
    return rows


def twin_table9(output):
    rows = {}
    for boundary, tb in TWIN_BOUNDARIES.items():
        mean = output["h1"][tb]["passes_mean"]
        if mean.get("status") == "refused_fit_set_incomplete":
            for model, passes in output["cells"].items():
                if model in twin.FIT_SET:
                    continue
                label = twin_model_label(output["manifest"][model]["model"])
                rows[boundary, label, "pass mean"] = row = {"reason": "H1 requires complete fit cells"}
                q = passes["passes_mean"]["boundaries"][tb]["quantities"]["gross"]
                if q["status"] == "ok":
                    row.update({"measured": q["e_j_per_step"], "measured lower": q["e_lower_j_per_step"],
                                "measured upper": q["e_upper_j_per_step"]})
            continue
        for pk, block in output["h1"][tb].items():
            for model in output["roster"]:
                if model in twin.FIT_SET or model not in output["cells"]:
                    continue
                record = block["models"].get(model)
                line = "pass mean" if pk == "passes_mean" else f"pass {int(pk[4:])} (description)"
                key = (boundary, twin_model_label(output["manifest"][model]["model"]), line)
                if record is None and pk == "passes_mean":
                    rows[key] = {"word": "missing", "reason": block["active_or_resident"]["reason"]}
                elif record is not None and record.get("status") != "missing":
                    rows[key] = row = {"word": record["word"]}
                    if pk != "passes_mean":
                        continue
                    for hypothesis, check in record["checks"].items():
                        term = TWIN_HYPOTHESES[hypothesis]
                        row["measured lower"], row["measured upper"] = check["measured"]
                        row[f"{term} lower"] = check["prediction"]["lower"]
                        row[f"{term} upper"] = check["prediction"]["upper"]
                        row[f"{term} consistent"] = check["consistent"]
                        # The exact sign is independently checked under AR-MISSES.
                        # This cell describes where the twin's endpoints lie.
                        position = ("overlap" if check["consistent"] else
                                    "above" if check["prediction"]["lower"] > check["measured"][1] else "below")
                        row[f"{term} relation"] = READER_RELATIONS[position]
                        value = check["ln_measured_over_predicted"]
                        row[f"{term} ln ratio"] = "null (status `undefined_nonpositive`)" if value is None else value
                elif record is not None and pk == "passes_mean":
                    rows[key] = {"word": "missing", "reason": record["reason"]}
    return rows


def twin_ar_misses(output):
    """Read the independently recorded twin miss directions, including refusals."""
    rows = {}
    for boundary, twin_boundary in TWIN_BOUNDARIES.items():
        group = output["h1"][twin_boundary]["passes_mean"]
        for name, model in output["roster"].items():
            if model["kind"] != "moe":
                continue
            key = boundary, twin_model_label(output["manifest"][name]["model"])
            record = group["models"].get(name)
            if group.get("status") == "refused_fit_set_incomplete":
                rows[key] = {"reason": "H1 requires complete fit cells"}
            elif record is None:
                raise ValueError
            elif record.get("status") == "missing":
                rows[key] = {"reason": record["reason"]}
            else:
                rows[key] = {rival: TWIN_MISS_CODES.get((check["consistent"], check["miss"]), "invalid")
                             for rival, check in record["checks"].items()}
    return rows


def twin_points(output, boundary, variant):
    points = {}
    for name, passes in output["cells"].items():
        q = passes["passes_mean"]["boundaries"][boundary]["quantities"][variant]
        if q["status"] != "ok":
            continue
        points[name] = {
            "P": q["P_mean_w"], "BW": q["BW_GB_per_s"], "R_over_tau": q["R_over_tau_GB_per_s"],
            "P_half_width": q["P_half_width_w"], "passes": q["passes_computed"],
            "offset": {"bound_w": q.get("meter_offset_bound_w"),
                       "sensitivity_w": q.get("meter_offset_sensitivity_w"), "T": q["T_dec_s"],
                       "bound_flag": q.get("meter_offset_bound_flag"),
                       "sensitivity_flag": q.get("meter_offset_sensitivity_flag")},
        }
    return points


def twin_h2_rows(rows, output, key, fits, points, rail_points, k):
    emitted = sum(len(terms) - 1 for name, (_, terms) in TWIN_FITS.items() if name in fits)
    emitted += len(fits.get("tier", {}).get("deviations", {}))
    for twin_name, (fit_name, terms) in TWIN_FITS.items():
        if fit_name == "rest" and key[0] != "rest":
            continue
        fit = fits.get(twin_name)
        fit_key = (*key, fit_name)
        if fit is None:
            # The twin omits refused fits. The design widths and subset
            # membership are specified in §9, Addendum 7 D9(b).
            n = len(points)
            if fit_name == "tier":
                n = len(points.keys() & twin.TIER)
            if fit_name == "rest":
                n = len(points.keys() & rail_points.keys())
            p = len(terms)
            rows[(*fit_key, "fit")] = {
                "n": n, "p": p, "df": n - p, "status": "refused", "reason": "n - p < 2",
                "divisor": k, "intervals emitted": emitted,
            }
            continue
        details = fit["details"]
        rows[(*fit_key, "fit")] = {
            "n": details["n"], "p": details["p"], "df": details["df"], "status": "computed",
            "divisor": k, "intervals emitted": emitted,
        }
        if fit_name == "resident_extended":
            rows[(*fit_key, "fit")]["registered ρ decision"] = TWIN_FIT_WORDS[fit["resident_adds_nothing"]]
            if "resident_adds_nothing_offset" in fit:
                rows[(*fit_key, "fit")]["offset ρ decision"] = TWIN_FIT_WORDS[fit["resident_adds_nothing_offset"]]
        if fit_name == "rest":
            vif = fit["vif_BW_and_P_rails"]
            rows[(*fit_key, "fit")].update({"VIF": vif, "VIF status": "infinite" if vif is None else "computed",
                                           "r": fit["correlation_r"]})
        for index, term in enumerate(terms):
            iv = fit[TWIN_COEFFICIENTS[term]]
            rows[(*fit_key, term)] = cells = {
                ("P₀ or c (W)" if index == 0 else "estimate"): iv["value"],
                "HC3 lower": iv["lower"], "HC3 upper": iv["upper"],
                "OLS lower": iv["ols"]["lower"], "OLS upper": iv["ols"]["upper"],
                "HC3 SE": details["standard_errors"][index], "OLS SE": details["ols_standard_errors"][index],
            }
            offset = iv.get("offset")
            if offset is not None:
                if offset["coefficient_C"] is not None:
                    cells["offset lower"], cells["offset upper"] = offset["offset_lower"], offset["offset_upper"]
                    cells["coefficient decision"] = offset["coefficient_decision"]
                    cells["offset decision"] = offset["offset_decision"]
                    cells["label-offset status"] = "available"
                elif offset["systematics_flag"]:
                    cells["label-offset status"] = offset["systematics_flag"]
                if offset["sensitivity_flag"]:
                    cells["sensitivity_flag"] = offset["sensitivity_flag"]
                derivative = offset.get("d_beta_d_delta_per_ms")
                if derivative is not None:
                    cells["dβ/dδ"] = derivative
                    cells["dβ/dδ units"] = offset["sensitivity_units"]
    deviations = fits.get("tier", {}).get("deviations", {})
    loo = fits.get("leave_one_out", {})
    for name, point in points.items():
        model = twin_model_label(output["manifest"][name]["model"])
        if name not in twin.TIER:
            row = deviations.get(name)
            rows[(*key, "tier deviation", model)] = {
                "status": "computed", "deviation": row["deviation_w"], "predicted": row["predicted_w"],
                "lower": row["lower_w"], "upper": row["upper_w"],
                "prediction half-width": row["half_width_w"] - row["measured_half_width_w"],
                "measured half-width": row["measured_half_width_w"],
            } if row is not None else {"status": "refused", "reason": "tier fit refused"}
        row = loo.get(name)
        rows[(*key, "leave-one-out (description)", model)] = {
            "status": "computed", "observed": row["measured_w"], "predicted": row["predicted_w"],
        } if row is not None else {"status": "refused", "observed": point["P"], "reason": "n - p < 2"}


def twin_table10(output):
    rows = {}
    for (basis, selection), variant in TWIN_VARIANTS.items():
        rails = twin_points(output, "rails", variant)
        rails_power = {model: point["P"] for model, point in rails.items()}
        for boundary, tb in TWIN_BOUNDARIES.items():
            points = twin_points(output, tb, variant)
            rest_rails = {model: rails_power.get(model) for model in points} if tb == "rest" else None
            key = (boundary, basis, selection)
            if variant == "gross":
                fits = output["h2"][tb]["passes_mean"]
                k = output["multiplicity"]["H2"][tb]["passes_mean"]["k_primary_intervals"]
            else:
                # Twin exports fits for gross-primary only. Apply its own
                # independent fitter to the other printed twin point sets.
                count_points = {m: p for m, p in points.items() if tb != "rest" or m in rails}
                k = twin.h2_primary_count(points, tb)
                if tb == "rest" and len(count_points) < 5 <= len(points):
                    k -= 2
                alpha = twin.ALPHA / k if k else twin.ALPHA
                fits = twin.h2_fits(points, alpha, rails_power=rest_rails,
                                    offset_terms_apply=tb != "rails")
            twin_h2_rows(rows, output, (*key, "primary"), fits, points, rails, k)
            available = {m: p for m, p in points.items() if p["passes"] == 2}
            missing_or_single = len(available) < len(output["cells"])
            if available and missing_or_single:
                if variant == "gross":
                    sensitivity = fits["two_pass_sensitivity"]
                else:
                    sensitivity = twin.h2_fits(available, alpha,
                                               rails_power=rest_rails,
                                               offset_terms_apply=tb != "rails")
                twin_h2_rows(rows, output, (*key, "two_pass_sensitivity"), sensitivity, available, rails, k)
    return rows


def reader_coefficient_places(half):
    width = Decimal(format(half, ".2g"))
    return 1 - width.adjusted() if width else None


def reader_cell_bar(table, key, name, row, model_rows):
    """Use the registered bars and the twin's unadmitted widths."""
    if table == 8:
        if name in ("τ", "drift scale"):
            return 5e-7  # §14
        if name in ("BW", "b", "R"):
            return 5e-4  # §14
        if name in ("P̄", "P̄ half-width"):
            return 0.01 * row["P̄ half-width"]  # Addendum 8.5
        if name in ("m", "m lower", "m upper", "h", "B", "pass 2 minus pass 1", "e", "e lower", "e upper",
                    "rail floor", "meter floor", "battery mean", "battery max", "largest v"):
            if key[-1] == "pass mean without assisted members":
                half = (row["m upper"] - row["m lower"]) / 2
            else:
                half = (row.get("h") or 0) + (row.get("B") or 0)
            if name in ("e", "e lower", "e upper"):
                half /= twin.DECODE_STEPS
            return 0.01 * half  # Addendum 8.1
    if table == 9:
        if name.endswith(" ln ratio"):
            return 5e-5  # §14
        return 0.01 * (row["measured upper"] - row["measured lower"]) / 2  # BYTES Addendum 8: 1% of half-width.
    if table == 10:
        if name == "r":
            return 5e-10  # §14
        if "HC3 lower" in row:
            half = (row["HC3 upper"] - row["HC3 lower"]) / 2
            if name in ("HC3 SE", "OLS SE"):
                places = reader_coefficient_places(half)
                return 0.5 * 10 ** (-places) if places is not None else 0.0  # §14
            return 0.01 * half  # §12
        if key[-2] == "tier deviation" and row["status"] == "computed":
            if name in ("prediction half-width", "measured half-width"):
                return 0.01 * row[name]  # BYTES Addendum 8: 1% of the cell half-width.
            # BYTES Addendum 8: 1% of the combined half-width.
            return 0.01 * (row["prediction half-width"] + row["measured half-width"])
        if key[-2] == "leave-one-out (description)":
            # BYTES Addendum 8: 1% of the observed model’s pass-mean half-width.
            return 0.01 * model_rows[(*key[:3], key[-1], "pass mean")]["P̄ half-width"]
    return 0.0  # Fields without a numerical bar require exact agreement.


def reader_cell_text(table, name, value, row):
    """Independent §14 representation of a value admitted by the numeric bar."""
    if value is None:
        return "—"
    if type(value) is bool:
        return ("no", "yes")[value]
    if type(value) not in (float, int):
        return str(value)
    places = None
    if table == 8:
        if name in {"m", "m lower", "m upper", "h", "B", "pass 2 minus pass 1", "BW", "b", "R",
                    "rail floor", "meter floor", "battery mean", "battery max", "largest v"}:
            places = 3
        if name in {"e", "e lower", "e upper", "τ", "drift scale"}:
            places = 6
        if name in {"P̄", "P̄ half-width"}:
            places = 4
    elif table == 9:
        places = 4 if name.endswith(" ln ratio") else 6
    elif table == 10:
        if name == "dβ/dδ":
            return format(Decimal(format(value or 0.0, ".6g")), "f")
        if name == "VIF":
            return format(Decimal(format(value, ".2g")), "f")
        if name == "r":
            places = 9
        if name in {"P₀ or c (W)", "estimate", "HC3 lower", "HC3 upper", "OLS lower", "OLS upper",
                    "HC3 SE", "OLS SE", "offset lower", "offset upper"}:
            places = reader_coefficient_places((row["HC3 upper"] - row["HC3 lower"]) / 2)
        if name in {"deviation", "predicted", "observed", "lower", "upper",
                    "prediction half-width", "measured half-width"}:
            places = 4
    if places is None:
        return str(value)
    text = format(round(value, places), ".0f") if places < 0 else format(value, f".{places}f")
    return unsigned_zero(text)


def reader_markdown(index, rows):
    columns = TABLE_COLUMNS[index]
    names = (*TABLE_HEADINGS[index], *columns)
    lines = [f"## Table {index + 8}", "", CAPTIONS[index], "", CAPTION_NOTE, ""]
    if index == 1 and any(row.get("word") == "missing" for row in rows.values()):
        lines.extend((NO_WORD_NOTE, ""))
    lines.extend((markdown_row(names), markdown_row(["---"] * len(names))))
    for key, row in sorted(rows.items()):
        labels = tuple("two pass sensitivity" if label == "two_pass_sensitivity" else label for label in key)
        lines.append(markdown_row((*labels, *(row.get(name, "—") for name in columns))))
    return "\n".join(lines)


def reader_check(tables, misses, output, analysis, slots, provenance, notes):
    """Compare primary fields and every slot with an independent twin projection."""
    report = Counter(compared=0, equal=0, differing=0, exact_equal=0, under_bar=0,
                     diagnostic_compared=0, diagnostic_differing=0)
    differing = set()
    issued_flags = {
        (fit["boundary"], fit["basis"], fit["selection"], fit["analysis"], name): {
            "label-offset status": record.get("systematics_flag"),
            "sensitivity_flag": record.get("sensitivity_flag"),
        }
        for fit in analysis["h2"] for name in ("two_term", "resident_extended", "tier", "rest")
        if (record := fit.get(name)) and record["status"] == "computed"
    }
    canonical_tables, printed_tables = [], []
    model_rows = {}
    for index, (slot, rendered, independent) in enumerate(zip(
            (*TABLE_IDS, AR_MISSES), (*tables, misses), (twin_table8, twin_table9, twin_table10, twin_ar_misses))):
        expected = independent(output)
        if index == 0:
            model_rows = expected
        canonical, printed = {}, {}
        for key in rendered.keys() | expected.keys():
            left, right = rendered.get(key), expected.get(key)
            if left is None or right is None:
                report.update(("compared", "differing"))
                differing.add(slot)
                continue
            values = dict(right)
            checks = {}
            for name in sorted(left.keys() | right.keys()):
                cell, other = left.get(name, Cell(None)), right.get(name)
                if index == 2 and other and name in ("label-offset status", "sensitivity_flag") and other != "available":
                    # The frozen comparer checks flag presence. Preserve the
                    # evaluator's issued reason once the twin attests the flag.
                    other = issued_flags.get(key[:-1], {}).get(name) or other
                    values[name] = other
                report["compared"] += 1
                equal = cell.value == other
                numeric = type(cell.value) in (int, float) and type(other) in (int, float)
                if numeric and index == 2 and name == "dβ/dδ":
                    report["diagnostic_compared"] += 1
                    report["diagnostic_differing"] += not equal
                    sign_matches = (cell.value > 0, cell.value < 0) == (other > 0, other < 0)
                    # DIFFICULTY rev 2.3: 1e-6 relative for a cell without a half-width.
                    within = sign_matches and math.isclose(cell.value, other, rel_tol=1e-6, abs_tol=0)
                else:
                    within = numeric and abs(cell.value - other) <= reader_cell_bar(
                        index + 8, key, name, right, model_rows)
                # Use the admitted primary number for the string check. A
                # twin within the registered bar can straddle a rounding edge.
                if within:
                    values[name] = cell.value
                # BYTES §14 and Addendum 8.5 compare the two printed significant figures.
                if name == "VIF" and cell.value is not None and other is not None:
                    equal = format(cell.value, ".2g") == format(other, ".2g")
                checks[name] = (cell, equal, within)
            # Coefficient precision depends on both accepted HC3 endpoints.
            compared = {}
            for name, (cell, equal, within) in checks.items():
                compared[name] = reader_cell_text(index + 8, name, values.get(name), values)
                if (equal or within) and cell.text() == compared[name]:
                    report.update(("exact_equal" if equal else "under_bar", "equal"))
                else:
                    report["differing"] += 1
                    differing.add(slot)
            canonical[key], printed[key] = values, compared
        canonical_tables.append(canonical)
        printed_tables.append(printed)

    primary_words = {r["boundary"]: r["answer"] for r in analysis["moe"]
                     if (r["basis"], r["selection"]) == ("gross primary", "primary")}
    for boundary, twin_boundary in TWIN_BOUNDARIES.items():
        answer = output["h1"][twin_boundary]["passes_mean"]["active_or_resident"]["answer"]
        report["compared"] += 1
        if primary_words.get(boundary) == answer:
            report.update(("equal", "exact_equal"))
        else:
            report["differing"] += 1
            differing.add(f"P1-BY-AR-{READER_SHORT[boundary]}")

    if not differing:
        checked = reader_slots(output, canonical_tables, printed_tables, provenance)
        for name in slots.keys() | checked.keys():
            report["compared"] += 1
            left = json.dumps(slots.get(name), sort_keys=True, ensure_ascii=False)
            right = json.dumps(checked.get(name), sort_keys=True, ensure_ascii=False)
            if left == right:
                report.update(("equal", "exact_equal"))
            else:
                report["differing"] += 1
                differing.add(name)
        report["compared"] += 1
        if Counter(notes.split("\n\n") if notes else ()) == Counter(reader_outcome_notes(output, canonical_tables[0])):
            report.update(("equal", "exact_equal"))
        else:
            report["differing"] += 1
            differing.add("P1-BY-H1-TABLE")
    return {**report, "differing_slot_ids": sorted(differing),
            "unavailable_fit_cells": sum(row["reason"] == "H1 requires complete fit cells"
                                         for row in analysis["unavailable"])}


TABLE_HEADINGS = (
    ("Boundary", "Basis", "Selection", "Model", "Line"),
    ("Boundary", "Model", "Line"),
    ("Boundary", "Basis", "Selection", "Analysis", "Fit", "Term or model"),
)
TABLE_COLUMNS = (
    ("status", "reason", "pass status", "repeat units", "quad units", "withheld rows",
     "m", "m lower", "m upper", "h", "B", "pass 2 minus pass 1", "e", "e lower", "e upper",
     "τ", "P̄", "P̄ half-width", "BW", "b", "R", "drift scale", "rail floor", "meter floor",
     "battery mean", "battery max", "nonzero battery runs", "largest v", "below registered minimum"),
    ("word", "reason", "measured", "measured lower", "measured upper",
     *(f"{term} {field}" for term in HYPOTHESES.values()
       for field in ("lower", "upper", "consistent", "relation", "ln ratio"))),
    ("status", "reason", "n", "p", "df", "intervals emitted", "divisor", "registered ρ decision",
     "offset ρ decision", "P₀ or c (W)", "estimate",
     "HC3 lower", "HC3 upper", "OLS lower", "OLS upper", "HC3 SE", "OLS SE", "offset lower", "offset upper",
     "coefficient decision", "offset decision", "label-offset status", "sensitivity_flag", "dβ/dδ",
     "dβ/dδ units", "VIF", "VIF status", "r", "deviation", "predicted", "observed", "lower",
     "upper", "prediction half-width", "measured half-width"),
)
CAPTIONS = (
    "Model and pass estimates. m, h, B, pass differences, floors and battery terms are in J. "
    "e is in J per decode forward pass, τ is in s per decode forward pass, P̄ is in W, "
    "BW is in GB/s, and b and R are in GB. Each cell reports its own selection's floors.",
    "Held-out H1 words and checks. Each fit-cell endpoint envelope (registered term: prediction interval) "
    "propagates fit-point uncertainty only. Measured intervals and envelopes are in J per decode forward pass. "
    "The per-pass words are descriptive.",
    "H2 fits. The primary fit uses every model with a point. If a model has no point or used the one-pass fallback, "
    "a labelled fit uses the subset with two computed passes. An empty subset has no sensitivity line. "
    "A printed two-pass sensitivity line gives the number of intervals it emits and the divisor it borrows "
    "from the matching primary line. ε, ρ and ε_rest are in J/GB, λ is dimensionless, and deviations and "
    "leave-one-out predictions are in W. Intervals use HC3 unless labelled otherwise. "
    "The label-offset intervals are alternatives. The signed dβ/dδ is a fixed-design diagnostic.",
)


def markdown_row(values):
    return "| " + " | ".join(str(v).replace("|", "\\|").replace("\n", "<br>") for v in values) + " |"


def answer_table(answers):
    lines = [markdown_row(("Boundary", "Active-or-resident answer", "Reason")), markdown_row(("---", "---", "---"))]
    lines.extend(markdown_row(row) for row in answers)
    return "\n".join(lines)


def table_markdown(index, rows):
    heading = f"## Table {index + 8}"
    columns = TABLE_COLUMNS[index]
    labels = (*TABLE_HEADINGS[index], *columns)
    lines = [heading, "", CAPTIONS[index], "", CAPTION_NOTE, ""]
    if index == 1 and any(row.get("word") == Cell("missing") for row in rows.values()):
        lines.extend((NO_WORD_NOTE, ""))
    lines.extend((markdown_row(labels), markdown_row(["---"] * len(labels))))
    for key, row in sorted(rows.items()):
        for field, cell in row.items():
            if field not in columns and cell.value is not None:
                raise Hold("table columns")
        labels = tuple(label.replace("_", " ") if label == "two_pass_sensitivity" else label for label in key)
        lines.append(markdown_row((*labels, *(render_cell(row, name) for name in columns))))
    return "\n".join(lines)


def pass_cause(point, pass_id):
    match = next((p for p in point["passes"] if p["pass_id"] == pass_id), None)
    if match is None:
        # Registration Addendum 7 D9(a): an optional pass may never be collected.
        return "not collected"
    return match.get("reason") or match["status"]


def outcome_notes(analysis):
    """RL-201 §2.1–2.3 template branches selected by recorded statuses."""
    notes = []
    incomplete = incomplete_h1(analysis)
    # The no-real-model clause asserts no instance across all four basis-and-selection groups.
    any_no_pass = any(p["role"] == "heldout" and p["pass_status"] == "no_pass"
                      for p in analysis["model_estimates"])
    wrote_w6 = False
    for point in analysis["model_estimates"]:
        boundary, basis, selection = group(point)
        if (point["role"] != "heldout" or (basis, selection) != PRIMARY or point["pass_status"] != "no_pass"
                or boundary in incomplete):
            continue
        wrote_w6 = True
        model = model_label(point["model"])
        missing = {p["pass_id"]: p["withheld_row_count"] for p in point["passes"] if p["status"] == "missing"}
        prefix = f"{model} has no point and no H1 word {no_answer_location(boundary)}: "
        if len(missing) == 2:
            notes.append(prefix + "the withheld rows of both of its passes were missing "
                         f"(flag `bytes.withheld_missing`; {missing[1]} and {missing[2]} withheld rows "
                         "recorded in the export sidecars). The model prints `missing`.")
        elif len(missing) == 1 and len(point["passes"]) == 2:
            i = next(iter(missing))
            j = 3 - i
            notes.append(prefix + f"the withheld rows of pass {i} were missing (flag `bytes.withheld_missing`) "
                         f"and pass {j} was refused ({pass_cause(point, j)}). The model is not labelled "
                         "`missing`, because that label is reserved for a model both of whose passes are missing. "
                         "Its row in Table 9 carries the status `missing`, which in that table means only that there "
                         "is no H1 word (deviation BY-LABEL-1).")
        elif len(point["passes"]) == 2:
            notes.append(prefix + f"both of its passes were refused (pass 1: {pass_cause(point, 1)}; "
                         f"pass 2: {pass_cause(point, 2)}). The model is not labelled `missing`. Its row in Table 9 "
                         "carries the status `missing`, which in that table means only that there is no H1 word "
                         "(deviation BY-LABEL-1).")
        elif len(point["passes"]) == 1 and point["passes"][0]["status"] in ("missing", "unavailable"):
            issued, = point["passes"]
            cause = ("the withheld rows of that pass were missing (flag `bytes.withheld_missing`)"
                     if issued["status"] == "missing" else f"that pass was refused ({issued['reason']})")
            notes.append(prefix + f"one pass was collected for it, and {cause}. Its row in Table 9 carries the "
                         "status `missing`, which in that table means only that there is no H1 word "
                         "(deviation BY-LABEL-1).")
        else:
            raise Hold(f"unruled no-point pass history for {model} at {boundary}")
    if wrote_w6:
        notes.append(f"The registered family size, {analysis['analysis_record']['H1_checks']} checks per boundary, is unchanged.")
    elif not any_no_pass:
        notes.append("Every held-out model had at least one computed pass at every boundary, so the labelling rule of "
                     "deviation BY-LABEL-1 applied to no real model.")
    for record in analysis["moe"]:
        boundary, basis, selection = group(record)
        if (basis, selection) != PRIMARY or record["answer"] != "missing" or boundary in incomplete:
            continue
        missing = sorted(f"{model_label(p['model'])} ({p['reason']})" for p in analysis["model_estimates"]
                         if group(p) == group(record) and p["moe"] and p["status"] != "computed")
        if missing:
            location = no_answer_location(boundary)
            notes.append(f"{location[0].upper() + location[1:]} no active-or-resident answer is printed. The answer is defined over "
                         f"the H1 results of all three MoE models, and {english_list(missing)} had no point. "
                         "The words of the MoE models that do have a point are in Table 9 and are read one model "
                         "at a time. No statement about active versus resident bytes is made at this boundary.")
    return "\n\n".join(notes)


def reader_outcome_notes(output, passes):
    """Rebuild the W6 and A4 paragraphs from the twin's verified pass summaries."""
    notes = []
    locations = {"rails": "at the rails", "DC input": "at the DC input", "rest": "at the rest boundary"}
    heldout = {twin_model_label(output["manifest"][model]["model"]): details["kind"]
               for model, details in output["roster"].items() if model not in twin.FIT_SET}
    no_pass = {(b, basis, selection, model) for (b, basis, selection, model, line), row in passes.items()
               if line == "pass mean" and model in heldout and row["pass status"] == "no pass"}
    for boundary, twin_boundary in TWIN_BOUNDARIES.items():
        block = output["h1"][twin_boundary]["passes_mean"]
        if block.get("status") == "refused_fit_set_incomplete":
            continue
        for b, basis, selection, model in sorted(no_pass):
            if (b, basis, selection) != (boundary, "gross primary", "primary"):
                continue
            first = passes.get((b, basis, selection, model, "pass 1"))
            second = passes.get((b, basis, selection, model, "pass 2"))
            prefix = "{} has no point and no H1 word {}: ".format(model, locations[b])
            if first is None or second is None:
                issued = first if second is None else second
                if issued is None or issued["status"] not in ("unavailable", "missing"):
                    raise Hold(f"unruled no-point pass history for {model} at {boundary}")
                cause = ("that pass was refused ({})".format(issued["reason"]) if issued["status"] == "unavailable"
                         else "the withheld rows of that pass were missing (flag `bytes.withheld_missing`)")
                notes.append(prefix + ("one pass was collected for it, and {}. Its row in Table 9 carries the "
                             "status `missing`, which in that table means only that there is no H1 word "
                             "(deviation BY-LABEL-1).").format(cause))
                continue
            withheld = [row["status"] == "missing" for row in (first, second)]
            if all(withheld):
                notes.append(prefix + ("the withheld rows of both of its passes were missing "
                             "(flag `bytes.withheld_missing`; {} and {} withheld rows recorded in the export sidecars). "
                             "The model prints `missing`.").format(first["withheld rows"], second["withheld rows"]))
            elif any(withheld):
                i = withheld.index(True) + 1
                refused = (first, second)[2 - i]
                notes.append(prefix + ("the withheld rows of pass {} were missing (flag `bytes.withheld_missing`) "
                             "and pass {} was refused ({}). The model is not labelled `missing`, because that label "
                             "is reserved for a model both of whose passes are missing. Its row in Table 9 carries "
                             "the status `missing`, which in that table means only that there is no H1 word "
                             "(deviation BY-LABEL-1).").format(i, 3 - i, refused["reason"] or refused["status"]))
            else:
                notes.append(prefix + ("both of its passes were refused (pass 1: {}; pass 2: {}). "
                             "The model is not labelled `missing`. Its row in Table 9 carries the status `missing`, "
                             "which in that table means only that there is no H1 word (deviation BY-LABEL-1).").format(
                                 first["reason"] or first["status"], second["reason"] or second["status"]))
    if notes:
        notes.append("The registered family size, {} checks per boundary, is unchanged.".format(
            output["multiplicity"]["H1"]["family_size"]))
    elif not no_pass:
        notes.append("Every held-out model had at least one computed pass at every boundary, so the labelling rule of "
                     "deviation BY-LABEL-1 applied to no real model.")
    for boundary, twin_boundary in TWIN_BOUNDARIES.items():
        block = output["h1"][twin_boundary]["passes_mean"]
        if block.get("status") == "refused_fit_set_incomplete" or block["active_or_resident"]["answer"] != "missing":
            continue
        missing = []
        for model, kind in sorted(heldout.items()):
            row = passes[boundary, "gross primary", "primary", model, "pass mean"]
            if kind == "moe" and row["status"] != "computed":
                missing.append("{} ({})".format(model, row["reason"]))
        if missing:
            place = locations[boundary]
            notes.append(("{} no active-or-resident answer is printed. The answer is defined over the H1 results "
                          "of all three MoE models, and {} had no point. The words of the MoE models that do have "
                          "a point are in Table 9 and are read one model at a time. No statement about active versus "
                          "resident bytes is made at this boundary.").format(place[0].upper() + place[1:],
                                                                            english_list(missing)))
    return notes


def interval_text(row, value="estimate", lower="HC3 lower", upper="HC3 upper"):
    return f"{row[value].text()} [{row[lower].text()}, {row[upper].text()}]"


def fit_words(decision):
    # Paper 1 §7.5, 6.5.H1 and H2, and registration §9 / Addendum 9.
    return {True: "resident adds nothing", False: "the fitted ρ interval lies wholly above zero",
            None: "unavailable"}[decision]


def boundary_location(boundary):
    return {"rails": "at the rails", "DC input": "at the DC input", "rest": "for the rest"}[boundary]


def english_list(items):
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} and {items[-1]}"


def answer_sentence(results):
    words = [text for text, _ in results]
    refused = [no_answer for _, no_answer in results]
    if all(refused):
        text = english_list(words)
        return text[0].upper() + text[1:] + "."
    prefix = "The registered active-or-resident results were "
    if any(refused):
        first = refused.index(True)
        if first and all(refused[first:]):
            return prefix + english_list(words[:first]) + ", with " + english_list(words[first:]) + "."
    return prefix + english_list(words) + "."


def no_answer_location(boundary):
    return "at the rest boundary" if boundary == "rest" else boundary_location(boundary)


def word_text(word):
    return "no word" if word == "missing" else f"`{word}`"


def active_resident_text(record, models):
    if record.get("reason") == FIT_INCOMPLETE:
        return f"no answer ({FIT_INCOMPLETE})"
    if record["answer"] == "missing":
        count = sum(p["moe"] and p["status"] == "computed" for p in models.values())
        return f"no answer ({count} of the three MoE models had a point)"
    return f"`{record['answer']}`"


def primary_miss_text(relations):
    if "reason" in relations:
        return f"unavailable ({relations['reason'].value})"
    return ", ".join(f"{rival} envelope {AR_RELATIONS[relations[rival].value]}" for rival in HYPOTHESES)


def primary_answer_reading(answer, details, both):
    if answer == "active":
        text = ("On all three MoE models, the resident-size line overpredicts the measured energy per pass beyond "
                "the registered uncertainty. The registered answer is therefore `active`. The answer records the "
                "resident-size line's overprediction on all three MoE models. It does not by itself show that the "
                f"bytes line succeeded: {details}. The registered rule checks the resident pattern first, so it "
                "prints `active` whether or not the bytes line also misses.")
        return text + (" " + BOTH_PATTERNS if both else "")
    if answer == "resident":
        return ("On all three MoE models, the bytes line underpredicts the measured energy per pass beyond the "
                "registered uncertainty. The registered answer is therefore `resident`. The answer records the "
                "bytes line's underprediction. It does not by itself show that the resident line succeeded; "
                f"{details}.")
    return f"The registered answer is `mixed`: {details}." if answer == "mixed" else ""


def primary_headline(words, gross, moe, misses, table9, slots, *, conclusion):
    selected_boundaries = BOUNDARIES if conclusion else ("rails", "DC input")
    word_lines, answers, readings, epsilons = [], [], [], []
    caveat = False
    for boundary in selected_boundaries:
        location = boundary_location(boundary)
        if moe[boundary].get("reason") == FIT_INCOMPLETE:
            answers.append((f"no active-or-resident answer {no_answer_location(boundary)}", True))
            readings.append(f"{FIT_INCOMPLETE} {location}.")
        else:
            names = [m for m in words[boundary] if not conclusion or gross[boundary][m]["moe"]]
            answer = moe[boundary]["answer"]
            entries = []
            for model in names:
                word = words[boundary][model]
                entry = f"{model}: {word_text(word)}"
                if word != "missing" and (answer == "missing" or not gross[boundary][model]["moe"]):
                    row = table9[boundary, model, "pass mean"]
                    entry += " (" + ", ".join(f"{hyp} envelope {row[symbol + ' relation'].value}"
                                              for hyp, symbol in HYPOTHESES.items()) + ")"
                entries.append(entry)
            word_lines.append(f"{location}, " + ", ".join(entries))
            caveat |= any(words[boundary][m] in ("bytes", "resident", "time") for m in names)
            if answer == "missing":
                answers.append((f"no active-or-resident answer {no_answer_location(boundary)}", True))
            else:
                answers.append((f"`{answer}` {location}", False))
            both = sum(misses[boundary, m].get("bytes") == Cell("below")
                       for m, point in gross[boundary].items() if point["moe"]) == 3
            reading = primary_answer_reading(answer, slots[AR_MISSES][boundary], both)
            if reading:
                readings.append(f"{location[0].upper() + location[1:]}, {reading[0].lower() + reading[1:]}")
        if boundary != "rest":
            epsilons.append(f"ε = {slots[f'P1-BY-H2-EPS-{BOUNDARIES[boundary]}']} {location}")
    sentences = []
    if word_lines:
        subject = "The H1 words of the three MoE models were " if conclusion else "The H1 words of the held-out models were "
        sentences.append(subject + "; ".join(word_lines) + ".")
    sentences.append(answer_sentence(answers))
    sentences.extend(readings)
    if caveat:
        sentences.append(H1_CAVEAT)
    if epsilons:
        sentences.append("The fitted slopes in J per format-derived GB were " + " and ".join(epsilons) + ".")
    if conclusion:
        sentences.append(DENSE)
    return " ".join(sentences)


def outside_range_text(ratio):
    text = format(ratio, ".3g")
    if text == "1":
        text = str(ratio)
    return f"outside ({text}×)"


def primary_fit_ranges(gross):
    results = {}
    for boundary, models in gross.items():
        fit_points = [p for p in models.values() if p["role"] == "fit"]
        if len(fit_points) != 3:
            raise Hold("paper slot sources for P1-BY-FITRANGE: fit-range records")
        complete = all(p["status"] == "computed" for p in fit_points)
        limits = {key: (min(p[key] for p in fit_points), max(p[key] for p in fit_points))
                  for key in HYPOTHESES} if complete else {}
        results[boundary] = rows = {}
        for model, point in models.items():
            if point["role"] != "heldout":
                continue
            if not complete or point["status"] != "computed":
                reason = FIT_INCOMPLETE if point["status"] == "computed" else point["reason"]
                rows[model] = dict.fromkeys(HYPOTHESES.values(), f"unavailable ({reason})")
                continue
            rows[model] = fields = {}
            for key, symbol in HYPOTHESES.items():
                value = point[key]
                lo, hi = limits[key]
                endpoint = min(max(value, lo), hi)
                fields[symbol] = "in range" if value == endpoint else outside_range_text(value / endpoint)
    return results


def result_slots(analysis, tables, printed, misses):
    slots = dict(zip(TABLE_IDS, printed))
    with slot_sources(AR_MISSES):
        incomplete = incomplete_h1(analysis)
        slots[AR_MISSES] = {
            boundary: FIT_INCOMPLETE if boundary in incomplete else "; ".join(
                f"{model}: {primary_miss_text(row)}" for (b, model), row in sorted(misses.items()) if b == boundary)
            for boundary in BOUNDARIES
        }
    with slot_sources("P1-BY-FITRANGE"):
        gross = {b: {} for b in BOUNDARIES}
        for point in analysis["model_estimates"]:
            if (point["basis"], point["selection"]) == PRIMARY:
                gross[point["boundary"]][model_label(point["model"])] = point
        slots["P1-BY-FITRANGE"] = primary_fit_ranges(gross)
    with slot_sources("P1-BY-H1-WORDS", "P1-BY-H1-OTHER6", "P1-BY-LOGR"):
        words = {}
        log_ratios = {}
        for boundary, short in BOUNDARIES.items():
            selected = {model: row for (b, model, line), row in sorted(tables[1].items())
                        if b == boundary and line == "pass mean" and "word" in row}
            words[boundary] = {m: row["word"].value for m, row in selected.items()}
            if boundary in incomplete:
                slots[f"P1-BY-H1-WORDS-{short}"] = slots[f"P1-BY-H1-OTHER6-{short}"] = FIT_INCOMPLETE
                continue
            slots[f"P1-BY-H1-WORDS-{short}"] = "; ".join(f"{m}: {word_text(word)}" for m, word in words[boundary].items())
            counts = Counter(word for m, word in words[boundary].items() if m != MODEL_MARK + "†")
            tot = Counter(words[boundary].values())
            order = sorted(tot, key=word_text)
            slots[f"P1-BY-H1-OTHER6-{short}"] = ", ".join(f"{word_text(w)} {counts[w]}" for w in order) + (
                " (over all seven: " + ", ".join(str(tot[w]) for w in order) + ")")
            log_ratios[boundary] = {m: ", ".join(
                f"{term}: {render_cell(row, f'{term} ln ratio')}" for term in HYPOTHESES.values())
                for m, row in selected.items() if "b ln ratio" in row}
        slots["P1-BY-LOGR"] = log_ratios

    with slot_sources("P1-BY-AR", "P1-BY-H1-TABLE", "P1-BY-H2"):
        primary_h2 = {r["boundary"]: r for r in analysis["h2"]
                      if (r["basis"], r["selection"]) == PRIMARY and r["analysis"] == "primary"}
        moe = {r["boundary"]: r for r in analysis["moe"] if (r["basis"], r["selection"]) == PRIMARY}
        for boundary, short in BOUNDARIES.items():
            slots[f"P1-BY-AR-{short}"] = active_resident_text(moe[boundary], gross[boundary])
            if boundary == "rest":
                continue
            row = tables[2].get((boundary, *PRIMARY, "primary", "resident_extended", "ε"))
            epsilon = interval_text(row) + " J/GB" if row else "unavailable"
            if row and boundary == "DC input":
                alternative = (f"[{row['offset lower'].text()}, {row['offset upper'].text()}] J/GB"
                               if "offset lower" in row else "unavailable")
                epsilon += " (label-offset alternative " + alternative + ")"
            slots[f"P1-BY-H2-EPS-{short}"] = epsilon
        slots["P1-BY-H1-TABLE"] += "\n\n" + answer_table(
            (boundary, "—", FIT_INCOMPLETE) if boundary in incomplete else (boundary, slots[f"P1-BY-AR-{short}"], "—")
            for boundary, short in BOUNDARIES.items())

        slots["P1-BY-H2-REG"] = {b: fit_words(r["resident_adds_nothing"]) for b, r in primary_h2.items()}
        slots["P1-BY-H2-ALT"] = {b: fit_words(r["resident_adds_nothing_offset"]) for b, r in primary_h2.items()
                                 if "resident_adds_nothing_offset" in r}
        slots["P1-BY-H2-BOUNDARY"] = {
            word: [b for b, result in slots["P1-BY-H2-REG"].items() if word == result]
            for word in (fit_words(True), fit_words(False))}
        slots["P1-BY-H2-RHO"] = {b: interval_text(row) + " J/GB" for b in BOUNDARIES
                                 if (row := tables[2].get((b, *PRIMARY, "primary", "resident_extended", "ρ")))}
        slots["P1-BY-H2-RHO-ALT"] = alternatives = {}
        for boundary in ("DC input", "rest"):
            key = (boundary, *PRIMARY, "primary", "resident_extended")
            fit = tables[2][*key, "fit"]
            row = tables[2].get((*key, "ρ"))
            if row and "offset lower" in row:
                decision = fit["offset ρ decision"].value
                alternatives[boundary] = (f"Label-offset ρ = {interval_text(row, lower='offset lower', upper='offset upper')} "
                                          f"J/GB. {decision[0].upper() + decision[1:]}.")
            else:
                reason = row["label-offset status"].value if row else fit["reason"].value
                alternatives[boundary] = f"Label-offset alternative unavailable ({reason})."
        slots["P1-BY-H2-REFUSED"] = [
            {"boundary": b, "basis": basis, "selection": sel, "analysis": line, "fit": fit, "reason": row["reason"].value}
            for (b, basis, sel, line, fit, term), row in sorted(tables[2].items())
            if term == "fit" and row["status"].value == "refused"]
        slots["P1-BY-H2-TWOPASS"] = [
            {"boundary": b, "basis": basis, "selection": sel, "line": "sensitivity: models with two computed passes only",
             "n": row["n"], "intervals emitted": len(row["sensitivity_intervals"]),
             "divisor": row["k"], "table": "Table 10"}
            for row in sorted(analysis["h2"], key=group) if row["analysis"] == "two_pass_sensitivity" and row["n"]
            for b, basis, sel in [group(row)]]
    with slot_sources("P1-BY-ONEPASS"):
        slots["P1-BY-ONEPASS"] = {
            b: {m: {f"pass {i}": pass_cause(point, i) for i in (1, 2)} for m, point in models.items()
                if point["pass_status"] == "one_pass"} for b, models in gross.items()
        }
    slots["P1-BY-SESSIONS"] = SESSIONS_HOLD
    for slot, conclusion in (("P1-ABS-PART2", False), ("P1-BY-CONCLUSION", True)):
        with slot_sources(slot):
            slots[slot] = primary_headline(words, gross, moe, misses, tables[1], slots, conclusion=conclusion)
    return slots


READER_SHORT = {"rails": "rails", "DC input": "dc", "rest": "rest"}
READER_LOCATION = {"rails": "at the rails", "DC input": "at the DC input", "rest": "for the rest"}
READER_RELATIONS = {
    "overlap": "overlapped the measured interval",
    "above": "missed above the measured interval",
    "below": "missed below the measured interval",
}


def reader_word(word):
    if word == "missing":
        return "no word"
    return "`{}`".format(word)


def reader_headlines(words, names, answers, directions, table9, expected, incomplete):
    summaries = {}
    for slot, boundaries in (("P1-ABS-PART2", ("rails", "DC input")),
                            ("P1-BY-CONCLUSION", ("rails", "DC input", "rest"))):
        conclusion = slot == "P1-BY-CONCLUSION"
        listed, stated, read, energy = [], [], [], []
        caveat = False
        for boundary in boundaries:
            place = READER_LOCATION[boundary]
            refusal_place = "at the rest boundary" if boundary == "rest" else place
            short = READER_SHORT[boundary]
            if short in ("rails", "dc"):
                energy.append("ε = {} {}".format(expected["P1-BY-H2-EPS-" + short], place))
            if boundary in incomplete:
                stated.append(("no active-or-resident answer " + refusal_place, True))
                read.append("H1 requires complete fit cells " + place + ".")
                continue
            models = {model: value for model, value in words[boundary].items()
                      if model in names or not conclusion}
            word = answers[boundary]
            display = []
            for model, value in models.items():
                item = model + ": " + reader_word(value)
                if value != "missing" and (model not in names or word == "missing"):
                    fields = table9[boundary, model, "pass mean"]
                    item += " (" + ", ".join(
                        "{} envelope {}".format(rival, fields[symbol + " relation"])
                        for rival, symbol in TWIN_HYPOTHESES.items()) + ")"
                display.append(item)
            listed.append(place + ", " + ", ".join(display))
            caveat = caveat or bool(set(models.values()) & {"bytes", "resident", "time"})
            if word == "missing":
                stated.append(("no active-or-resident answer " + refusal_place, True))
                continue
            stated.append(("`{}` {}".format(word, place), False))
            relations = expected["P1-BY-AR-MISSES"][boundary]
            prefix = place[:1].upper() + place[1:] + ", "
            if word == "active":
                prose = (
                    "On all three MoE models, the resident-size line overpredicts the measured energy per pass beyond "
                    "the registered uncertainty. The registered answer is therefore `active`. The answer records the "
                    "resident-size line's overprediction on all three MoE models. It does not by itself show that the "
                    "bytes line succeeded: {}. The registered rule checks the resident pattern first, so it "
                    "prints `active` whether or not the bytes line also misses.".format(relations)
                )
                if sum(directions[boundary, m].get("bytes") == "below" for m in names) == 3:
                    prose += " " + BOTH_PATTERNS
            elif word == "resident":
                prose = (
                    "On all three MoE models, the bytes line underpredicts the measured energy per pass beyond the "
                    "registered uncertainty. The registered answer is therefore `resident`. The answer records the "
                    "bytes line's underprediction. It does not by itself show that the resident line succeeded; "
                    "{}.".format(relations)
                )
            else:
                prose = "The registered answer is `mixed`: " + relations + "."
            read.append(prefix + prose[:1].lower() + prose[1:])
        sentences = []
        if listed:
            group = "three MoE models" if conclusion else "held-out models"
            sentences.append("The H1 words of the {} were {}.".format(group, "; ".join(listed)))
        sentences.append(answer_sentence(stated))
        sentences += read
        if caveat:
            sentences.append(H1_CAVEAT)
        if energy:
            sentences.append("The fitted slopes in J per format-derived GB were " + " and ".join(energy) + ".")
        if conclusion:
            sentences.append(DENSE)
        summaries[slot] = " ".join(sentences)
    return summaries


def reader_fit_ranges(output, model_rows):
    result = {}
    predictors = ("b", "R", "τ")
    fit_models = {twin_model_label(output["manifest"][model]["model"]) for model in twin.FIT_SET}
    for boundary in TWIN_BOUNDARIES:
        points = {model: row for (b, basis, selection, model, line), row in model_rows.items()
                  if (b, basis, selection, line) == (boundary, "gross primary", "primary", "pass mean")}
        fit = [points[model] for model in fit_models]
        no_fit = any(point["status"] != "computed" for point in fit)
        result[boundary] = rows = {}
        for model, point in points.items():
            if model in fit_models:
                continue
            if no_fit or point["status"] != "computed":
                reason = "H1 requires complete fit cells" if point["status"] == "computed" else point["reason"]
                rows[model] = {symbol: "unavailable ({})".format(reason) for symbol in predictors}
                continue
            rows[model] = fields = {}
            for symbol in predictors:
                bounds = sorted(f[symbol] for f in fit)
                value = point[symbol]
                if bounds[0] <= value <= bounds[-1]:
                    fields[symbol] = "in range"
                else:
                    end = bounds[0] if value < bounds[0] else bounds[-1]
                    fields[symbol] = outside_range_text(value / end)
    return result


def reader_slots(output, tables, printed, provenance):
    expected = {slot: reader_markdown(index, printed[index]) for index, slot in enumerate(TABLE_IDS)}
    expected["P1-BY-SESSIONS"] = "HOLD session census unavailable"
    expected["P1-BY-FITRANGE"] = reader_fit_ranges(output, tables[0])
    expected["P1-BY-H2-RHO-ALT"] = {}
    expected["P1-BY-LOGR"], expected["P1-BY-AR-MISSES"] = {}, {}
    for suffix in ("REG", "ALT", "RHO", "ONEPASS"):
        expected["P1-BY-" + ("H2-" if suffix != "ONEPASS" else "") + suffix] = {}
    expected["P1-BY-H2-REFUSED"], expected["P1-BY-H2-TWOPASS"] = [], []
    names = {twin_model_label(output["manifest"][m]["model"]) for m, model in output["roster"].items()
             if model["kind"] == "moe"}
    words, answers, incomplete = {}, {}, set()
    for boundary, short in READER_SHORT.items():
        block = output["h1"][TWIN_BOUNDARIES[boundary]]["passes_mean"]
        answer = block["active_or_resident"]["answer"]
        answers[boundary] = answer
        group = {(model, cell): value for (b, model, line), row in sorted(tables[1].items())
                 if b == boundary and line == "pass mean" for cell, value in row.items()}
        words[boundary] = {m: word for (m, label), word in group.items() if label == "word"}
        if block.get("status") == "refused_fit_set_incomplete":
            incomplete.add(boundary)
            for tag in ("H1-WORDS", "H1-OTHER6"):
                expected[f"P1-BY-{tag}-{short}"] = "H1 requires complete fit cells"
            expected[f"P1-BY-AR-{short}"] = "no answer (H1 requires complete fit cells)"
            expected["P1-BY-AR-MISSES"][boundary] = "H1 requires complete fit cells"
        else:
            rendered_words = {model: reader_word(word) for model, word in words[boundary].items()}
            expected[f"P1-BY-H1-WORDS-{short}"] = "; ".join(m + ": " + w for m, w in rendered_words.items())
            kinds = sorted(set(rendered_words.values()))
            other = [w for m, w in rendered_words.items() if m != "Llama-3.3-70B†"]
            all_words = list(rendered_words.values())
            expected[f"P1-BY-H1-OTHER6-{short}"] = (
                ", ".join(f"{w} {other.count(w)}" for w in kinds) +
                " (over all seven: " + ", ".join(str(all_words.count(w)) for w in kinds) + ")")
            rows = {m: row for (b, m, line), row in printed[1].items()
                    if b == boundary and line == "pass mean" and "b ln ratio" in row}
            expected["P1-BY-LOGR"][boundary] = {
                m: ", ".join(f"{symbol}: {row[symbol + ' ln ratio']}" for symbol in ("b", "R", "τ"))
                for m, row in rows.items()
            }
            relations = []
            for model in sorted(names):
                direction = tables[3][boundary, model]
                detail = (f"unavailable ({direction['reason']})" if "reason" in direction else
                          ", ".join(f"{rival} envelope {READER_RELATIONS[direction[rival]]}"
                                    for rival in ("bytes", "resident", "time")))
                relations.append(f"{model}: {detail}")
            expected["P1-BY-AR-MISSES"][boundary] = "; ".join(relations)
            count = len(block["active_or_resident"]["moe_models"])
            expected[f"P1-BY-AR-{short}"] = (f"no answer ({count} of the three MoE models had a point)"
                                               if answer == "missing" else f"`{answer}`")

        fit = (boundary, "gross primary", "primary", "primary", "resident_extended")
        for term, slot in (("ε", f"P1-BY-H2-EPS-{short}"), ("ρ", "P1-BY-H2-RHO")):
            if term == "ε" and short == "rest":
                continue
            row = printed[2].get((*fit, term))
            interval = ("{} [{}, {}] J/GB".format(row["estimate"], row["HC3 lower"], row["HC3 upper"])
                        if row else "unavailable")
            if term == "ρ":
                if row:
                    expected[slot][boundary] = interval
            else:
                if row and short == "dc":
                    off = ("[{}, {}] J/GB".format(row["offset lower"], row["offset upper"])
                           if "offset lower" in row else "unavailable")
                    interval += " (label-offset alternative " + off + ")"
                expected[slot] = interval

        h2 = output["h2"][TWIN_BOUNDARIES[boundary]]["passes_mean"].get("resident_extended", {})
        expected["P1-BY-H2-REG"][boundary] = TWIN_FIT_WORDS[h2.get("resident_adds_nothing")]
        if short != "rails":
            decision = TWIN_FIT_WORDS[h2.get("resident_adds_nothing_offset")]
            expected["P1-BY-H2-ALT"][boundary] = decision
            rho = printed[2].get((*fit, "ρ"))
            if rho and "offset lower" in rho:
                text = "Label-offset ρ = {} [{}, {}] J/GB. {}.".format(
                    rho["estimate"], rho["offset lower"], rho["offset upper"], decision.capitalize())
            else:
                reason = rho["label-offset status"] if rho else tables[2][*fit, "fit"]["reason"]
                text = "Label-offset alternative unavailable ({}).".format(reason)
            expected["P1-BY-H2-RHO-ALT"][boundary] = text
        variant = tables[0]
        expected["P1-BY-ONEPASS"][boundary] = one_pass = {}
        for (b, basis, sel, model, line), row in variant.items():
            if (b, basis, sel, line) != (boundary, "gross primary", "primary", "pass mean"):
                continue
            if row["pass status"] == "one pass":
                one_pass[model] = causes = {}
                for pass_number in ("pass 1", "pass 2"):
                    record = variant.get((b, basis, sel, model, pass_number))
                    causes[pass_number] = (record["reason"] or record["status"]) if record else "not collected"

    expected["P1-BY-H2-BOUNDARY"] = {
        label: [b for b, word in expected["P1-BY-H2-REG"].items() if word == label]
        for label in ("resident adds nothing", "the fitted ρ interval lies wholly above zero")
    }
    expected["P1-BY-H1-TABLE"] += "\n\n" + answer_table(
        (b, "—", "H1 requires complete fit cells") if b in incomplete else (b, expected[f"P1-BY-AR-{short}"], "—")
        for b, short in READER_SHORT.items())
    for (b, basis, sel, kind, fit, term), row in sorted(tables[2].items()):
        if term == "fit" and row["status"] == "refused":
            expected["P1-BY-H2-REFUSED"].append({
                "boundary": b, "basis": basis, "selection": sel, "analysis": kind, "fit": fit, "reason": row["reason"]})
        if (kind, fit, term) == ("two_pass_sensitivity", "two_term", "fit"):
            expected["P1-BY-H2-TWOPASS"].append({
                "boundary": b, "basis": basis, "selection": sel, "line": "sensitivity: models with two computed passes only",
                "n": row["n"], "intervals emitted": row["intervals emitted"],
                "divisor": row["divisor"], "table": "Table 10"})
    expected.update(reader_headlines(words, names, answers, tables[3], printed[1], expected, incomplete))
    expected.update(reader_provenance(output, *provenance))
    return expected


def reader_provenance(output, release, analysis, predictions):
    # Record-only text is checked against the digest-bound metadata. Frozen
    # coefficients have a second source in the twin's pass-mean H1 record.
    registered = {}
    for row in predictions["rival_lines"]:
        if (row["basis"], row["selection"]) != ("gross primary", "primary"):
            continue
        boundary = row["boundary"]
        peer = output["h1"][TWIN_BOUNDARIES[boundary]]["passes_mean"].get("lines")
        if row["lines"] is None:
            registered[boundary] = ("unavailable (H1 requires complete fit cells)" if peer is None
                                    else "twin has fit lines")
            continue
        registered[boundary] = result = {}
        if peer is None:
            continue
        for hypothesis, symbol in TWIN_HYPOTHESES.items():
            committed, independent = row["lines"][hypothesis], peer[hypothesis]
            spec = {}
            for number, (term, twin_key) in enumerate((("intercept", "a"), ("slope", "s"))):
                first = committed["line"][number]
                second = independent["central"][twin_key]
                # Half a unit of the sixth printed decimal of the committed coefficient.
                spec[term] = unsigned_zero(f"{first:.6f}") if abs(first - second) <= 0.0000005 else None
                corners = [corner[number] for corner in committed["corners"]]
                twin_corners = [corner[twin_key] for corner in independent["corners"]]
                # Half a unit of the sixth printed decimal of each committed range endpoint.
                spec[term + " range"] = [unsigned_zero(f"{fn(corners):.6f}") if abs(fn(corners) - fn(twin_corners)) <= 0.0000005
                                        else None for fn in (min, max)]
            result[symbol] = spec
    record = analysis["analysis_record"]
    event = release["event_a"]
    start = time_at(event["github_push_utc"], "UTC")
    timing = "The BYTES predictions were public on GitHub by {} {}, before the stage-2 release.".format(
        start.day, start.strftime("%B %Y at %H:%M:%S UTC"))
    counts = {stage + " (corrected comparer)": {
        name: {key: result["total"][key] for key in ("compared", "under_bar", "above_bar")}
        for name, result in entry["counts"].items()}
        for stage, entry in release["outputs"]["comparisons"].items() if stage in ("blinded-post", "heldout")}
    return {
        "P1-BY-LINES": {"predictions SHA-256": event["predictions_sha256"][:8] + "…",
                        "commit": event["commit"][:8] + "…",
                        "timing": timing, "registered": registered},
        "P1-BY-COMMIT": {"predictions SHA-256": event["predictions_sha256"][:8] + "…",
                         "committed and evaluating estimator SHA-256": {
                             label: value[:8] + "…" for label, value in
                             release["evaluating_code"]["bytes_analysis_sha256"].items()},
                         "flags": record["flags"], "fields not rebuilt": record["fields_not_rebuilt"]},
        "P1-BY-TWIN": {"comparison attempts": counts, "deviation": BY_AGREE_2.format(
            digest=release["rl235"]["comparer_sha256_at_h"][:8] + "…")},
    }


PREDICTION_KEYS = {
    "manifest_sha256": None,
    "rival_lines": {**dict.fromkeys(("boundary", "basis", "selection")),
                    "lines": {hypothesis: dict.fromkeys(("line", "corners")) for hypothesis in HYPOTHESES}},
}


def committed_lines(predictions):
    result = {}
    for row in predictions["rival_lines"]:
        if (row["basis"], row["selection"]) != PRIMARY:
            continue
        lines = row["lines"]
        result[row["boundary"]] = {
            HYPOTHESES[hyp]: {
                "intercept": unsigned_zero(f"{line['line'][0]:.6f}"), "slope": unsigned_zero(f"{line['line'][1]:.6f}"),
                "intercept range": [unsigned_zero(f"{fn(c[0] for c in line['corners']):.6f}") for fn in (min, max)],
                "slope range": [unsigned_zero(f"{fn(c[1] for c in line['corners']):.6f}") for fn in (min, max)],
            } for hyp, line in lines.items()
        } if lines is not None else "unavailable (H1 requires complete fit cells)"
    return result


def abbreviation(value):
    if not HEX.fullmatch(value):
        raise ValueError
    return value[:8] + "…"


def time_at(value, zone):
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        raise ValueError
    return timestamp.astimezone(ZoneInfo(zone))


def comparison_summary(attempt):
    """Published stage counts. Read no individual comparison row."""
    result = {}
    for stage, report in attempt.items():
        counts = report["total"]
        result[stage] = {k: counts[k] for k in ("compared", "under_bar", "above_bar")}
        if any(type(n) is not int or n < 0 for n in result[stage].values()):
            raise ValueError
        if not counts["compared"] or counts["under_bar"] + counts["above_bar"] > counts["compared"]:
            raise ValueError
    if not result:
        raise ValueError
    return result


def release_slots(release, analysis, predictions, attempts):
    r1 = release["event_a"]
    if release["event_b"]["ref"].removeprefix("refs/heads/").removeprefix("origin/") != "records/2026-11-bytes-stage1":
        raise Hold("release accession")
    if not re.fullmatch(r"[a-f0-9]{40}", r1["commit"]):
        raise Hold("release commitment")
    pushed1 = time_at(r1["github_push_utc"], "UTC")
    released_factors = time_at(release["key_release"]["released_utc"], "UTC")
    if pushed1 >= released_factors:
        raise Hold("release chronology")
    record = analysis["analysis_record"]
    sha = record["predictions_sha256"]
    if r1["predictions_sha256"] != sha:
        raise Hold("release commitment")
    modules = record["bytes_analysis_sha256"]
    if release["evaluating_code"]["bytes_analysis_sha256"] != modules:
        raise Hold("release estimator")
    dates = (f"The BYTES predictions were public on GitHub by {pushed1.day} {pushed1:%B %Y at %H:%M:%S UTC}, "
             "before the stage-2 release.")
    if release["manifest_sha256"] != predictions["manifest_sha256"]:
        raise Hold("campaign manifest binding")
    return {
        "P1-BY-LINES": {"predictions SHA-256": abbreviation(sha), "commit": r1["commit"][:8] + "…",
                        "timing": dates, "registered": committed_lines(predictions)},
        "P1-BY-COMMIT": {"predictions SHA-256": abbreviation(sha),
                         "committed and evaluating estimator SHA-256": {
                             label: abbreviation(value) for label, value in modules.items()},
                         "flags": record["flags"], "fields not rebuilt": record["fields_not_rebuilt"]},
        "P1-BY-TWIN": {"comparison attempts": attempts, "deviation": BY_AGREE_2.format(
            digest=abbreviation(release["evaluating_code"]["comparer_code_sha256"]))},
    }


def load_bound_release(args, analysis):
    try:
        record_bytes = read_file(args.release_record)
        if sha256(record_bytes).hexdigest() != args.expect_release_sha256:
            raise Hold("release record digest")
        release = json.loads(record_bytes)
        outputs = release["outputs"]
        if Path(outputs["analysis_inventory"]).name != "analysis-output.sha256":
            raise ValueError
        twin_raw = read_file(args.twin)
        if (outputs["analysis_sha256"] != args.expect_analysis_sha256
                or outputs["twin_sha256"] != sha256(twin_raw).hexdigest()):
            raise ValueError
        if release.get("second_commitment"):
            raise Hold("post-agreement alternative inputs")
        phases = release["rl235"]["phases"]
        hold = release["rl235"]["hold"]
        comparer = release["evaluating_code"]["comparer_code_sha256"]
        if (release["rl235"]["deviation"] != "BY-AGREE-2" or hold.get("above_bar") != 4
                or hold.get("compared") != 268_086 or comparer != release["rl235"]["comparer_sha256_at_h"]
                or not HEX.fullmatch(comparer)):
            raise Hold("RL-235 attribution")
        reports = {}
        for stage in ("blinded-post", "heldout"):
            reports[f"{stage} (corrected comparer)"] = outputs["comparisons"][stage]
        attempts = {label: comparison_summary(entry["counts"]) for label, entry in reports.items()}
        if any(c["above_bar"] for stage in attempts.values() for c in stage.values()):
            raise Hold("release agreement")
        bound_reports = [*reports.values(), *(phase["held"] for phase in phases.values())]
        bound_digests = {entry[key] for entry in bound_reports for key in ("sha256", "summary_sha256")}
        for path in args.comparison_report:
            # The public counts are already bound to these reports. Treat any
            # supplied report as opaque bytes and never read its field records.
            if digest(path) not in bound_digests:
                raise ValueError
        if args.containment:
            supplied = load_json(args.containment)
            registered = [phase["containment"] for phase in phases.values()]
            if supplied not in registered and supplied != {stage: phases[stage]["containment"] for stage in phases}:
                raise ValueError
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise Hold("release record binding") from None
    prediction_path = args.predictions or args.analysis / "predictions.json"
    try:
        prediction_raw = read_file(prediction_path)
        if sha256(prediction_raw).hexdigest() != analysis["analysis_record"]["predictions_sha256"]:
            raise ValueError
        predictions = project(json.loads(prediction_raw), PREDICTION_KEYS)
        if predictions["manifest_sha256"] != analysis["analysis_record"]["manifest_sha256"]:
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise Hold("committed table lines") from None
    return release, predictions, attempts, twin_raw


def write_json(path, payload):
    path.write_text(json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def stage2_tables(args):
    records = verify_inventory(args.analysis, args.expect_analysis_sha256)
    try:
        analysis = load_analysis(records)
        record = analysis["analysis_record"]
        is_stage2 = record["stage"] == "heldout" or (record["stage"] == "all" and record["synthetic"] is True)
        if not is_stage2 or not all(analysis[name] for name in ("model_estimates", "h1", "moe", "h2")):
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError):
        raise Hold("analysis printed-table records") from None
    try:
        misses = primary_ar_misses(analysis)
    except (KeyError, TypeError, ValueError):
        raise Hold("MoE directional checks") from None
    try:
        tables = (primary_table8(analysis["model_estimates"]), primary_table9(analysis), primary_table10(analysis))
        printed = tuple(table_markdown(index, rows) for index, rows in enumerate(tables))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, StopIteration):
        raise Hold("analysis printed-table records") from None
    return analysis, tables, printed, misses


def main(argv=None):
    from scripts import bytes_fill_apply as apply, bytes_fill_compact as compact

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fill-index", required=True, type=Path, help="current Paper 1 fill_index.md")
    parser.add_argument("--fill-index-sha", help="SHA-256 of the complete BYTES rows in index order with LF endings")
    parser.add_argument("--analysis", required=True, type=Path, help="stage-2 analysis output directory")
    parser.add_argument("--expect-analysis-sha256", required=True, help="SHA-256 of analysis-output.sha256")
    parser.add_argument("--twin", required=True, type=Path, help="stage-2 twin output JSON")
    parser.add_argument("--release-record", required=True, type=Path, help="released provenance and counts JSON")
    parser.add_argument("--expect-release-sha256", required=True, help="SHA-256 of the release record at the accession")
    parser.add_argument("--predictions", type=Path, help="released commitment, bound to analysis_record.json")
    parser.add_argument("--comparison-report", action="append", type=Path, default=[],
                        help="optional bound comparer report, repeatable")
    parser.add_argument("--containment", type=Path, help="optional bound containment record")
    parser.add_argument("--out", required=True, type=Path, help="new directory for the paper fill")
    parser.add_argument("--manifest", type=Path, help="frozen registered manifest for the compact table")
    apply.manuscript_arguments(parser)
    args = parser.parse_args(argv)
    if bool(args.manuscript) != bool(args.out_manuscript):
        print("Supply both manuscript paths to apply the bundle.", file=sys.stderr)
        return 1
    if not args.manuscript and any((args.x5, args.figure_s1, args.figure_s2)):
        print("Supply manuscript paths when providing lead inputs.", file=sys.stderr)
        return 1
    try:
        analysis, tables, printed, misses = stage2_tables(args)
        # Integrity is distinct from agreement. A trusted twin can still differ
        # above the registered bar from the trusted analysis.
        release, predictions, attempts, twin_raw = load_bound_release(args, analysis)
        slots = result_slots(analysis, tables, printed, misses)
        with slot_sources("P1-BY-LINES", "P1-BY-COMMIT", "P1-BY-TWIN"):
            slots.update(release_slots(release, analysis, predictions, attempts))
        try:
            indexed = read_file(args.fill_index)
        except (OSError, ValueError):
            raise Hold("fill index") from None
        verify_fill_index(args.fill_index, slots, args.fill_index_sha, raw=indexed)
        with slot_sources("P1-BY-H1-TABLE"):
            notes = outcome_notes(analysis)
        try:
            output = json.loads(twin_raw)
            if output["stage"] != "2":
                raise ValueError
            report = reader_check(tables, misses, output, analysis, slots, (release, analysis, predictions), notes)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, ArithmeticError):
            raise Hold("twin printed-table records") from None
        if report["differing"]:
            args.out.mkdir(parents=True)
            write_json(args.out / "reader-check.json", report)
            raise Hold("reader check")
        compact_artifacts = None
        if args.manifest:
            try:
                models = compact.read_manifest(args.manifest, release, analysis)
                compact_artifacts = compact.render(models, analysis, tables[1], slots, twin_raw)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
                raise Hold("compact table records") from None
            if compact_artifacts[2]["differing"]:
                args.out.mkdir(parents=True)
                write_json(args.out / "reader-check.json", report)
                write_json(args.out / "compact-reader-check.json", compact_artifacts[2])
                raise Hold("compact table reader check")
        context = apply.branch_inputs(analysis, tables[1], misses, notes)
        args.out.mkdir(parents=True)
        write_json(args.out / "reader-check.json", report)
        write_json(args.out / "slots.json", slots)
        (args.out / "tables.md").write_text("\n\n".join((printed[0], slots["P1-BY-H1-TABLE"], notes, printed[2])) + "\n",
                                           encoding="utf-8")
        if compact_artifacts:
            markdown, trace, compact_report = compact_artifacts
            (args.out / "compact-table.md").write_text(markdown, encoding="utf-8")
            write_json(args.out / "compact-table.json", trace)
            write_json(args.out / "compact-reader-check.json", compact_report)
        apply.binding(args.out, indexed, context)
        if args.manuscript:
            try:
                apply.apply_bundle(args.out, args)
            except apply.Refusal:
                raise
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                raise apply.Refusal("The manuscript or its checked inputs could not be applied.") from None
        return 0
    except apply.Refusal as error:
        print(error, file=sys.stderr)
    except Hold as error:
        print(f"HOLD {error}", file=sys.stderr)
    except OSError:
        print("HOLD output directory", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
