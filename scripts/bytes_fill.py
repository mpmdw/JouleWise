#!/usr/bin/env python3
"""Render Paper 1 BYTES slots from released stage-2 table records."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from joulewise.bytes_analysis import REGISTERED_MANIFEST_SHA256
from scripts import bytes_twin as twin
from tests import test_bytes_agreement as agreement


BOUNDARIES = {"rails": "rails", "DC input": "dc", "rest": "rest"}
PRIMARY = ("gross primary", "primary")
HYPOTHESES = {"bytes": "b", "resident": "R", "time": "τ"}
MODEL_MARK = "Llama-3.3-70B"
CAPTION_NOTE = (
    "† Per-request decode durations of this model's pass-1 session were read and published "
    "before the stage-1 commitment (deviation BY-BLIND-1; Section 8.3). No energy was read. "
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
                   "prediction_upper", "consistent", "log_ratio")
FIT_FIELDS = ("status", "reason", "n", "p", "df", "coefficients", "intervals",
              "standard_errors", "ols_standard_errors", "vif", "vif_status", "correlation")
TERMS = {
    "two_term": ("simple", {1: "ε"}),
    "resident_extended": ("resident_extended", {1: "ε", 2: "ρ"}),
    "tier": ("tier", {1: "ε", 2: "ρ"}),
    "rest": ("rest_model", {1: "ε_rest", 2: "λ"}),
}
INTERVAL_TERMS = {"two_term": ("epsilon",), "resident_extended": ("extended_epsilon", "rho"),
                  "tier": ("tier_epsilon", "tier_rho"), "rest": ("rest_epsilon", "lambda")}

# Paths below are projections of the registered summary records. In particular
# passes are pass summaries nested in a model, never member or per-run records.
ANALYSIS_READS = {
    "analysis_record.json": {
        **dict.fromkeys(("stage", "synthetic", "predictions_sha256", "manifest_sha256", "flags", "fields_not_rebuilt", "H1_checks")),
        "bytes_analysis_sha256": dict.fromkeys(("committed", "evaluating")),
    },
    "model_estimates.json": {
        **dict.fromkeys(("model", "boundary", "basis", "selection", "role", "moe", *POINT_FIELDS)),
        "passes": {**dict.fromkeys(("pass_id", "session_id", *PASS_FIELDS)),
                   "without_assisted": dict.fromkeys(PASS_FIELDS)},
        "without_assisted": dict.fromkeys(PASS_FIELDS),
    },
    "h1.json": {**dict.fromkeys(("model", "boundary", "basis", "selection", "role",
                                "pass_id", "word", "status", "reason")),
                "checks": dict.fromkeys(H1_CHECK_FIELDS)},
    "moe.json": {**dict.fromkeys(("boundary", "basis", "selection", "answer", "reason")),
                 "missing_models": dict.fromkeys(("model",))},
    "h2.json": {
        **dict.fromkeys(("boundary", "basis", "selection", "analysis", "n", "k",
                         "resident_adds_nothing", "resident_adds_nothing_offset")),
        **{name: dict.fromkeys(FIT_FIELDS) for name in TERMS},
        **dict.fromkeys(("primary_intervals", "sensitivity_intervals"),
                        dict.fromkeys(("term", "offset_intervals", "offset_decision",
                                       "coefficient_decision", "d_beta_d_delta_per_ms",
                                       "sensitivity_units", "systematics_flag", "sensitivity_flag"))),
        "tier_deviations": dict.fromkeys(("model", "status", "reason", "deviation_w", "lower_w",
                                        "upper_w", "predicted_w", "prediction_half_w", "measured_half_w")),
        "loo_description": dict.fromkeys(("model", "status", "reason", "predicted_w", "observed_w")),
    },
    "unavailable.json": dict.fromkeys(("boundary", "basis", "selection", "reason", "models")),
}
# Inventory members are hashed as opaque bytes, including any non-table members.
HEX = re.compile(r"[0-9a-f]{64}")
INVENTORY_LINE = re.compile(r"([0-9a-f]{64}) [ *](?:\./)?([A-Za-z0-9_.-]+)")
END = "2026-11-05T00:00:00-08:00"  # bytes_end_date_amendment_2026-10-27.md
BY_AGREE_2 = (
    "BY-AGREE-2 (RL-235). The four above-bar comparisons in the first stage-2 attempt "
    "paired the Llama-3.3-70B† pass-1 flagged-inclusive meter attribution floors, on both "
    "bases at DC input and rest, with the twin's primary floors. Both implementations "
    "computed the registered selection-specific floors. The comparer was corrected to "
    "restrict the duplicate comparison to primary lines, and only the comparison was rerun."
)
NON_RENDERER = {
    "P1-BY-KB-STATE": "Tier D status of the separately registered known-bytes check (RL-201 §1 and §5.4).",
}


class Hold(Exception):
    """An input or output gate failed. Messages contain gate names only."""


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_file(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError
    return path.read_bytes()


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
    if name.startswith(MODEL_MARK):
        return MODEL_MARK + "†"
    return name


def group(record):
    return record["boundary"], record["basis"], record["selection"]


def half_energy(row):
    return (row.get("h_j") or 0) + (row.get("B_j") or 0)


@dataclass(frozen=True)
class Cell:
    value: object
    decimals: int | str | None = None
    bar: float = 0.0
    diagnostic: bool = False

    def text(self):
        if self.value is None:
            return "—"
        if isinstance(self.value, bool):
            return "yes" if self.value else "no"
        if self.decimals == "g":
            return f"{self.value:.2g}"
        if self.decimals == "diagnostic":
            return f"{self.value:.6g}"
        if isinstance(self.decimals, int):
            if self.decimals < 0:
                return format(round(self.value, self.decimals), ".0f")
            return f"{self.value:.{self.decimals}f}"
        return str(self.value)


def energy(value, half, *, per_step=False):
    return Cell(value, 6 if per_step else 3, agreement.bar_energy(half))


def power(value, half):
    return Cell(value, 4, agreement.bar_power(half))


def precision(value, decimals, key):
    return Cell(value, decimals, agreement.bar_no_half_width(None, None, key))


def render_cell(row, name):
    return row.get(name, Cell(None)).text()


def primary_pass(record):
    cells = {"status": Cell(record.get("status")), "reason": Cell(record.get("reason"))}
    if record.get("status") == "missing":
        cells["withheld rows"] = Cell(record["withheld_row_count"])
    if record.get("status") == "computed" or record.get("mean_j") is not None:
        for field, name in PASS_ENERGIES.items():
            cells[name] = energy(record.get(field), half_energy(record))
        cells["drift scale"] = precision(record.get("drift_scale"), 6, "drift_scale")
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
            half = half_energy(point)
            for field, name in MEAN_ENERGIES.items():
                cells[name] = energy(point.get(field), half)
            for field, (name, decimals) in MEAN_FIELDS.items():
                if field in ("e", "lower", "upper"):
                    cells[name] = energy(point[field], half / twin.DECODE_STEPS, per_step=True)
                elif field in ("power", "power_half_w"):
                    cells[name] = power(point[field], point["power_half_w"])
                else:
                    cells[name] = precision(point[field], decimals, field)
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
                "m": energy(record.get("mean_j"), half_energy(record)),
                "m lower": energy(record.get("lower_j"), half_energy(record)),
                "m upper": energy(record.get("upper_j"), half_energy(record)),
                "below registered minimum": Cell(record.get("below_minimum", False)),
            }
    return rows


def primary_table9(analysis):
    rows = {}
    for record in analysis["h1"]:
        if record["role"] != "heldout" or (record["basis"], record["selection"]) != PRIMARY:
            continue
        key = (record["boundary"], model_label(record["model"]))
        if record["pass_id"] != "mean":
            rows[(*key, f"pass {record['pass_id']} (description)")] = {"word": Cell(record["word"])}
            continue
        if record.get("status") == "missing":
            rows[(*key, "pass mean")] = {"word": Cell("missing"), "reason": Cell(record["reason"])}
            continue
        rows[(*key, "pass mean")] = cells = {"word": Cell(record["word"])}
        for check in record["checks"]:
            lo, hi = check["measured_lower"], check["measured_upper"]
            half = (hi - lo) / 2
            cells["measured lower"] = energy(lo, half, per_step=True)
            cells["measured upper"] = energy(hi, half, per_step=True)
            term = HYPOTHESES[check["hypothesis"]]
            for endpoint in ("lower", "upper"):
                cells[f"{term} {endpoint}"] = energy(check[f"prediction_{endpoint}"], half, per_step=True)
            cells[f"{term} consistent"] = Cell(check["consistent"])
            cells[f"{term} ln ratio"] = Cell(check["log_ratio"], 4, 0.00005)  # compare_h1, §14
    for point in analysis["model_estimates"]:
        if point["role"] == "heldout" and (point["basis"], point["selection"]) == PRIMARY:
            key = (point["boundary"], model_label(point["model"]), "pass mean")
            if key not in rows:
                # evaluate omits computed H1 rows if the committed fit set is incomplete.
                unavailable = next(row for row in analysis["unavailable"] if group(row) == group(point))
                rows[key] = {"word": Cell("missing"), "reason": Cell(unavailable["reason"])}
    return rows


def primary_ar_misses(analysis):
    """RL-239 §4: describe the three gross-primary, pass-mean H1 checks."""
    h1_rows = {}
    for row in analysis["h1"]:
        if (row["basis"], row["selection"]) == PRIMARY and row["pass_id"] == "mean" and row["role"] == "heldout":
            key = row["boundary"], row["model"]
            if key in h1_rows:
                raise Hold("MoE directional checks")
            h1_rows[key] = row
    incomplete_fit = {row["boundary"]: row["reason"] for row in analysis["unavailable"]
                      if (row["basis"], row["selection"]) == PRIMARY
                      and row["reason"] == "H1 requires complete fit cells"}
    rows = {}
    for point in analysis["model_estimates"]:
        if not point["moe"] or (point["basis"], point["selection"]) != PRIMARY:
            continue
        boundary, model = point["boundary"], point["model"]
        key = boundary, model_label(model)
        record = h1_rows.get((boundary, model))
        if record is None:
            if boundary not in incomplete_fit or point["status"] != "computed":
                raise Hold("MoE directional checks")
            rows[key] = {"reason": Cell(incomplete_fit[boundary])}
            continue
        if record.get("status") == "missing":
            if point["status"] == "computed" or record.get("reason") != point.get("reason"):
                raise Hold("MoE directional checks")
            rows[key] = {"reason": Cell(record["reason"])}
            continue
        relations = {}
        for check in record["checks"]:
            rival = check["hypothesis"]
            lo, hi = check["prediction_lower"], check["prediction_upper"]
            m_lo, m_hi = check["measured_lower"], check["measured_upper"]
            if rival in relations or lo > hi or m_lo > m_hi:
                raise Hold("MoE directional checks")
            if check["consistent"] is True and lo <= m_hi and m_lo <= hi:
                relations[rival] = Cell("overlap")
            elif check["consistent"] is False and lo > m_hi:
                relations[rival] = Cell("above")
            elif check["consistent"] is False and hi < m_lo:
                relations[rival] = Cell("below")
            else:
                raise Hold("MoE directional checks")
        if relations.keys() != HYPOTHESES.keys():
            raise Hold("MoE directional checks")
        rows[key] = relations
    return rows


def h2_number(value, half, *, error=False):
    printed_bar = agreement.bar_h2_printed(half)
    decimals = -math.floor(math.log10(2 * printed_bar)) if printed_bar else None
    return Cell(value, decimals, printed_bar if error else agreement.bar_coefficient(half))


def measure_deviation(row, half):
    fields = {"deviation": "deviation_w", "predicted": "predicted_w", "lower": "lower_w", "upper": "upper_w"}
    return {label: power(row[field], half) for label, field in fields.items()}


def primary_table10(analysis):
    rows = {}
    own_half = {(*group(p), p["model"]): p["power_half_w"] for p in analysis["model_estimates"]
                if p["status"] == "computed"}
    for record in analysis["h2"]:
        kind = record["analysis"]
        if kind == "two_pass_sensitivity" and record["n"] == 0:
            continue  # Registration Addendum 7 D9(c): no subset exists.
        key = (*group(record), kind)
        intervals = {item["term"]: item for item in record.get("primary_intervals",
                                                               record.get("sensitivity_intervals", []))}
        for fit_name, (_, terms) in TERMS.items():
            if record[fit_name] is None:
                continue
            fit = record[fit_name]
            fit_key = (*key, fit_name)
            rows[(*fit_key, "fit")] = {
                **{field: Cell(fit.get(field)) for field in ("n", "p", "df", "status", "reason")},
                "k": Cell(record["k"]),
                "VIF": Cell(fit.get("vif"), "g"),
                "VIF status": Cell(fit.get("vif_status")),
                "r": Cell(fit.get("correlation"), 9, 5e-10),  # compare_h2_fit, §14
            }
            if fit_name == "resident_extended" and fit["status"] == "computed":
                rows[(*fit_key, "fit")]["registered ρ decision"] = Cell(fit_words(record["resident_adds_nothing"]))
                if "resident_adds_nothing_offset" in record:
                    rows[(*fit_key, "fit")]["offset ρ decision"] = Cell(fit_words(record["resident_adds_nothing_offset"]))
            if fit["status"] != "computed":
                continue
            for (index, term), interval_key in zip(terms.items(), INTERVAL_TERMS[fit_name]):
                interval = intervals[interval_key]
                lo, hi = fit["intervals"][index]
                half = (hi - lo) / 2
                rows[(*fit_key, term)] = cells = {
                    "estimate": h2_number(fit["coefficients"][index], half),
                    "HC3 lower": h2_number(lo, half), "HC3 upper": h2_number(hi, half),
                    "HC3 SE": h2_number(fit["standard_errors"][index], half, error=True),
                    "OLS SE": h2_number(fit["ols_standard_errors"][index], half, error=True),
                }
                if "offset_intervals" in interval:
                    lo, hi = interval["offset_intervals"]
                    cells.update({"offset lower": h2_number(lo, half), "offset upper": h2_number(hi, half)})
                    cells["coefficient decision"] = Cell(interval["coefficient_decision"])
                    cells["offset decision"] = Cell(interval["offset_decision"])
                for field in ("systematics_flag", "sensitivity_flag"):
                    if field in interval:
                        cells[field] = Cell(True)
                if "d_beta_d_delta_per_ms" in interval:
                    cells["dβ/dδ"] = Cell(interval["d_beta_d_delta_per_ms"], "diagnostic", diagnostic=True)
                    cells["dβ/dδ units"] = Cell(interval["sensitivity_units"])
        for dev in record["tier_deviations"]:
            rows[(*key, "tier deviation", model_label(dev["model"]))] = cells = {"status": Cell(dev["status"])}
            if dev["status"] == "computed":
                half = dev["prediction_half_w"] + dev["measured_half_w"]
                cells.update(measure_deviation(dev, half))
                for label in ("prediction", "measured"):
                    value = dev[f"{label}_half_w"]
                    cells[f"{label} half-width"] = power(value, value)
            else:
                cells["reason"] = Cell(dev["reason"])
        for loo in record["loo_description"]:
            rows[(*key, "leave-one-out (description)", model_label(loo["model"]))] = cells = {
                "status": Cell(loo["status"]),
                "observed": power(loo["observed_w"], own_half[(*key[:3], loo["model"])]),
            }
            if loo["status"] == "computed":
                cells["predicted"] = power(loo["predicted_w"], own_half[(*key[:3], loo["model"])])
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
TWIN_PASS = {name: key for key, name in (PASS_ENERGIES | CELL_COUNTS).items()}
TWIN_PASS["drift scale"] = "drift_scale"
TWIN_NAMES = {
    "pass_mean": "two passes", "one_pass": "one pass", "no_pass": "no pass",
    "ok": "computed", "missing": "missing", "refused_no_pass_computed": "unavailable",
    "not_evaluated": "not_evaluated",
}
TWIN_COEFFICIENTS = {"ε": "epsilon_j_per_GB", "ρ": "rho_j_per_GB",
                     "ε_rest": "epsilon_rest_j_per_GB", "λ": "lambda"}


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
        model = model_label(output["manifest"][name]["model"])
        for (basis, selection), variant in agreement.VMAP.items():
            for boundary, tb in agreement.BMAP.items():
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
    for boundary, tb in agreement.BMAP.items():
        for pk, block in output["h1"][tb].items():
            for model in output["roster"]:
                if model in twin.FIT_SET or model not in output["cells"]:
                    continue
                record = block["models"].get(model)
                line = "pass mean" if pk == "passes_mean" else f"pass {int(pk[4:])} (description)"
                key = (boundary, model_label(output["manifest"][model]["model"]), line)
                if record is None and pk == "passes_mean":
                    rows[key] = {"word": "missing", "reason": block["active_or_resident"]["reason"]}
                elif record is not None and record.get("status") != "missing":
                    rows[key] = row = {"word": record["word"]}
                    if pk != "passes_mean":
                        continue
                    for hypothesis, check in record["checks"].items():
                        term = HYPOTHESES[hypothesis]
                        row["measured lower"], row["measured upper"] = check["measured"]
                        row[f"{term} lower"] = check["prediction"]["lower"]
                        row[f"{term} upper"] = check["prediction"]["upper"]
                        row[f"{term} consistent"] = check["consistent"]
                        row[f"{term} ln ratio"] = check["ln_measured_over_predicted"]
                elif record is not None and pk == "passes_mean":
                    rows[key] = {"word": "missing", "reason": record["reason"]}
    return rows


def twin_ar_misses(output):
    """Read the independently recorded twin miss directions, including refusals."""
    rows = {}
    for boundary, twin_boundary in agreement.BMAP.items():
        group = output["h1"][twin_boundary]["passes_mean"]
        for name, model in output["roster"].items():
            if model["kind"] != "moe":
                continue
            key = boundary, model_label(output["manifest"][name]["model"])
            record = group["models"].get(name)
            if record is None:
                if group["status"] != "refused_fit_set_incomplete":
                    raise ValueError
                rows[key] = {"reason": group["active_or_resident"]["reason"]}
            elif record.get("status") == "missing":
                rows[key] = {"reason": record["reason"]}
            else:
                relation = {(True, None): "overlap", (False, "prediction_above"): "above",
                            (False, "prediction_below"): "below"}
                rows[key] = {rival: relation.get((check["consistent"], check["miss"]), "invalid")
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
    for fit_name, (twin_name, terms) in TERMS.items():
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
            p = len(terms) + 1
            rows[(*fit_key, "fit")] = {"n": n, "p": p, "df": n - p,
                                       "status": "refused", "reason": "n - p < 2", "k": k}
            continue
        details = fit["details"]
        rows[(*fit_key, "fit")] = {
            "n": details["n"], "p": details["p"], "df": details["df"], "status": "computed", "k": k,
        }
        if fit_name == "resident_extended":
            rows[(*fit_key, "fit")]["registered ρ decision"] = fit_words(fit["resident_adds_nothing"])
            if "resident_adds_nothing_offset" in fit:
                rows[(*fit_key, "fit")]["offset ρ decision"] = fit_words(fit["resident_adds_nothing_offset"])
        if fit_name == "rest":
            vif = fit["vif_BW_and_P_rails"]
            rows[(*fit_key, "fit")].update({"VIF": vif, "VIF status": "infinite" if vif is None else "computed",
                                           "r": fit["correlation_r"]})
        for index, term in terms.items():
            iv = fit[TWIN_COEFFICIENTS[term]]
            rows[(*fit_key, term)] = cells = {
                "estimate": iv["value"], "HC3 lower": iv["lower"], "HC3 upper": iv["upper"],
                "HC3 SE": details["standard_errors"][index], "OLS SE": details["ols_standard_errors"][index],
            }
            offset = iv.get("offset")
            if offset is not None:
                if offset["coefficient_C"] is not None:
                    cells["offset lower"], cells["offset upper"] = offset["offset_lower"], offset["offset_upper"]
                    cells["coefficient decision"] = offset["coefficient_decision"]
                    cells["offset decision"] = offset["offset_decision"]
                for flag in ("systematics_flag", "sensitivity_flag"):
                    if offset[flag]:
                        cells[flag] = True
                derivative = offset.get("d_beta_d_delta_per_ms")
                if derivative is not None:
                    cells["dβ/dδ"] = derivative
                    cells["dβ/dδ units"] = offset["sensitivity_units"]
    deviations = fits.get("tier", {}).get("deviations", {})
    loo = fits.get("leave_one_out", {})
    for name, point in points.items():
        model = model_label(output["manifest"][name]["model"])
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
    for (basis, selection), variant in agreement.VMAP.items():
        rails = twin_points(output, "rails", variant)
        rails_power = {model: point["P"] for model, point in rails.items()}
        for boundary, tb in agreement.BMAP.items():
            points = twin_points(output, tb, variant)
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
                fits = twin.h2_fits(points, alpha, rails_power=rails_power if tb == "rest" else None,
                                    offset_terms_apply=tb != "rails")
            twin_h2_rows(rows, output, (*key, "primary"), fits, points, rails, k)
            available = {m: p for m, p in points.items() if p["passes"] == 2}
            missing_or_single = len(available) < len(output["cells"])
            if available and missing_or_single:
                if variant == "gross":
                    sensitivity = fits["two_pass_sensitivity"]
                else:
                    sensitivity = twin.h2_fits(available, alpha,
                                               rails_power=rails_power if tb == "rest" else None,
                                               offset_terms_apply=tb != "rails")
                twin_h2_rows(rows, output, (*key, "two_pass_sensitivity"), sensitivity, available, rails, k)
    return rows


def reader_check(tables, misses, output):
    """Check every rendered field against independent twin summary values."""
    report = Counter(compared=0, equal=0, differing=0, exact_equal=0, under_bar=0,
                     diagnostic_compared=0, diagnostic_differing=0)
    slots = set()
    for slot, rendered, independent in zip((*TABLE_IDS, AR_MISSES), (*tables, misses),
                                           (twin_table8, twin_table9, twin_table10, twin_ar_misses)):
        expected = independent(output)
        for row_id in rendered.keys() | expected.keys():
            left, right = rendered.get(row_id), expected.get(row_id)
            if left is None or right is None:
                report.update(("compared", "differing"))
                slots.add(slot)
                continue
            for key in left.keys() | right.keys():
                cell, other = left.get(key, Cell(None)), right.get(key)
                if cell.diagnostic and other is not None:
                    report["diagnostic_compared"] += 1
                    report["diagnostic_differing"] += cell.value != other
                    continue
                report["compared"] += 1
                if cell.decimals == "g" and cell.value is not None and other is not None:
                    matches = cell.text() == format(other, ".2g")  # comparer VIF contract
                else:
                    matches = cell.value == other
                if matches:
                    report.update(("exact_equal", "equal"))
                elif (cell.bar and isinstance(other, (int, float)) and not isinstance(other, bool)
                      and isinstance(cell.value, (int, float)) and abs(cell.value - other) <= cell.bar):
                    report.update(("under_bar", "equal"))
                else:
                    report["differing"] += 1
                    slots.add(slot)
    return {**report, "differing_slot_ids": sorted(slots)}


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
    ("word", "reason", "measured lower", "measured upper",
     *(f"{term} {field}" for term in HYPOTHESES.values()
       for field in ("lower", "upper", "consistent", "ln ratio"))),
    ("status", "reason", "n", "p", "df", "k", "registered ρ decision", "offset ρ decision", "estimate",
     "HC3 lower", "HC3 upper", "HC3 SE", "OLS SE", "offset lower", "offset upper",
     "coefficient decision", "offset decision", "systematics_flag", "sensitivity_flag", "dβ/dδ",
     "dβ/dδ units", "VIF", "VIF status", "r", "deviation", "predicted", "observed", "lower",
     "upper", "prediction half-width", "measured half-width"),
)
CAPTIONS = (
    "Model and pass estimates. m, h, B, pass differences, floors and battery terms are in J. "
    "e is in J per decode forward pass, τ is in s per decode forward pass, P̄ is in W, "
    "BW is in GB/s, and b and R are in GB. Each cell reports its own selection's floors.",
    "Held-out H1 words and checks. Measured and prediction intervals are in J per decode "
    "forward pass. The per-pass words are descriptive.",
    "H2 fits. ε, ρ and ε_rest are in J/GB, λ is dimensionless, and deviations and "
    "leave-one-out predictions are in W. Intervals use HC3 unless labelled otherwise. "
    "The label-offset intervals are alternatives. The signed dβ/dδ is a fixed-design diagnostic.",
)


def markdown_row(values):
    return "| " + " | ".join(str(v).replace("|", "\\|").replace("\n", "<br>") for v in values) + " |"


def table_markdown(index, rows):
    heading = f"## Table {index + 8}"
    columns = TABLE_COLUMNS[index]
    labels = (*TABLE_HEADINGS[index], *columns)
    lines = [heading, "", CAPTIONS[index], "", CAPTION_NOTE, ""]
    if index == 1 and any(row["word"].value == "missing" for row in rows.values()):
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


def outcome_notes(analysis, table9):
    """RL-201 §2.1–2.3 template branches selected by recorded statuses."""
    notes = []
    any_no_pass = False
    for point in analysis["model_estimates"]:
        boundary, basis, selection = group(point)
        if point["role"] != "heldout" or (basis, selection) != PRIMARY or point["pass_status"] != "no_pass":
            continue
        any_no_pass = True
        model = model_label(point["model"])
        missing = {p["pass_id"]: p["withheld_row_count"] for p in point["passes"] if p["status"] == "missing"}
        prefix = f"{model} has no point and no H1 word at {boundary}: "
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
        else:
            # §2.1 specifies two attempted passes; retain the stage-2 reason
            # and collection status when one pass was never collected.
            notes.append(prefix + f"pass 1: {pass_cause(point, 1)}; pass 2: {pass_cause(point, 2)}.")
    if any_no_pass:
        notes.append(f"The registered family size, {analysis['analysis_record']['H1_checks']} checks per boundary, is unchanged.")
    elif all(row["word"].value != "missing" for row in table9.values()):
        notes.append("Every held-out model had at least one computed pass at every boundary, so the labelling rule of "
                     "deviation BY-LABEL-1 applied to no real model.")
    for record in analysis["moe"]:
        boundary, basis, selection = group(record)
        if (basis, selection) != PRIMARY or record["answer"] != "missing":
            continue
        missing = [f"{model_label(p['model'])} ({p['reason']})" for p in analysis["model_estimates"]
                   if group(p) == group(record) and p["moe"] and p["status"] != "computed"]
        if missing:
            notes.append(f"At {boundary} no active-or-resident answer is printed. The answer is defined over "
                         f"the H1 results of all three MoE models, and {', '.join(missing)} had no point. "
                         "The words of the MoE models that do have a point are in Table 9 and are read one model "
                         "at a time. No statement about active versus resident bytes is made at this boundary.")
    return "\n\n".join(notes)


def interval_text(row, value="estimate", lower="HC3 lower", upper="HC3 upper"):
    return f"{row[value].text()} [{row[lower].text()}, {row[upper].text()}]"


def fit_words(decision):
    # Paper 1 §7.5, 6.5.H1 and H2, and registration §9 / Addendum 9.
    return {True: "resident adds nothing", False: "resident bytes per second add to decode power beyond bandwidth",
            None: "unavailable"}[decision]


def active_resident_text(record, models, directions):
    # RL-201 §2.2 prescribes the no-answer text and count.
    if record["answer"] == "missing":
        count = sum(point["moe"] and point["status"] == "computed" for point in models.values())
        return f"no answer ({count} of the three MoE models had a point)"
    # RL-239 §2: report the registered answer and literal envelope relations.
    rows = [f"{model}: " + ", ".join(f"{rival} envelope {relations[rival]}" for rival in HYPOTHESES)
            for model, relations in directions.items()]
    return f"`{record['answer']}` (" + "; ".join(rows) + ")"


def result_slots(analysis, tables, printed, misses):
    slots = dict(zip(TABLE_IDS, printed))
    slots[AR_MISSES] = {boundary: {} for boundary in BOUNDARIES}
    for (boundary, model), row in sorted(misses.items()):
        slots[AR_MISSES][boundary][model] = (
            {"status": "unavailable", "reason": row["reason"].value} if "reason" in row else
            {rival: AR_RELATIONS[row[rival].value] for rival in HYPOTHESES})
    gross = {p["boundary"]: {} for p in analysis["model_estimates"]}
    for point in analysis["model_estimates"]:
        if (point["basis"], point["selection"]) == PRIMARY:
            gross[point["boundary"]][model_label(point["model"])] = point
    words = {}
    log_ratios = {}
    for boundary, short in BOUNDARIES.items():
        selected = {model: row for (b, model, line), row in sorted(tables[1].items())
                    if b == boundary and line == "pass mean"}
        words[boundary] = {m: ("no word" if row["word"].value == "missing" else row["word"].value)
                           for m, row in selected.items()}
        slots[f"P1-BY-H1-WORDS-{short}"] = "; ".join(
            f"{m}: {word}" if word == "no word" else f"{m}: `{word}`" for m, word in words[boundary].items())
        counts = Counter(word for m, word in words[boundary].items() if m != MODEL_MARK + "†")
        tot = Counter(words[boundary].values())
        order = sorted(tot)
        slots[f"P1-BY-H1-OTHER6-{short}"] = ", ".join(f"`{w}` {counts[w]}" for w in order) + (
            " (over all seven: " + ", ".join(str(tot[w]) for w in order) + ")")
        log_ratios[boundary] = {m: ", ".join(
            f"{term}: {render_cell(row, f'{term} ln ratio')}" for term in HYPOTHESES.values())
            for m, row in selected.items() if "b ln ratio" in row}
    slots["P1-BY-LOGR"] = log_ratios

    primary_h2 = {r["boundary"]: r for r in analysis["h2"]
                  if (r["basis"], r["selection"]) == PRIMARY and r["analysis"] == "primary"}
    moe = {r["boundary"]: r for r in analysis["moe"] if (r["basis"], r["selection"]) == PRIMARY}
    for boundary in ("rails", "DC input"):
        short = BOUNDARIES[boundary]
        slots[f"P1-BY-AR-{short}"] = active_resident_text(moe[boundary], gross[boundary], slots[AR_MISSES][boundary])
        row = tables[2].get((boundary, *PRIMARY, "primary", "resident_extended", "ε"))
        epsilon = interval_text(row) + " J/GB" if row else "unavailable"
        if row and boundary == "DC input":
            alternative = (f"[{row['offset lower'].text()}, {row['offset upper'].text()}] J/GB"
                           if "offset lower" in row else "unavailable")
            epsilon += " (label-offset alternative " + alternative + ")"
        slots[f"P1-BY-H2-EPS-{short}"] = epsilon

    slots["P1-BY-H2-REG"] = {b: fit_words(r["resident_adds_nothing"]) for b, r in primary_h2.items()}
    slots["P1-BY-H2-ALT"] = {b: fit_words(r["resident_adds_nothing_offset"]) for b, r in primary_h2.items()
                             if "resident_adds_nothing_offset" in r}
    slots["P1-BY-H2-BOUNDARY"] = {
        word: [b for b, result in slots["P1-BY-H2-REG"].items() if word == result]
        for word in (fit_words(True), fit_words(False))}
    slots["P1-BY-H2-RHO"] = {b: interval_text(row) + " J/GB" for b in BOUNDARIES
                             if (row := tables[2].get((b, *PRIMARY, "primary", "resident_extended", "ρ")))}
    slots["P1-BY-H2-REFUSED"] = [
        {"boundary": b, "basis": basis, "selection": sel, "analysis": line, "fit": fit, "reason": row["reason"].value}
        for (b, basis, sel, line, fit, term), row in sorted(tables[2].items())
        if term == "fit" and row["status"].value == "refused"]
    slots["P1-BY-H2-TWOPASS"] = [
        {"boundary": b, "basis": basis, "selection": sel, "line": "sensitivity: models with two computed passes only",
         "n": row["n"], "k": row["k"], "table": "Table 10"}
        for row in analysis["h2"] if row["analysis"] == "two_pass_sensitivity" and row["n"]
        for b, basis, sel in [group(row)]]
    slots["P1-BY-ONEPASS"] = {
        b: {m: {f"pass {i}": pass_cause(point, i) for i in (1, 2)} for m, point in models.items()
            if point["pass_status"] == "one_pass"} for b, models in gross.items()
    }
    sessions = {}
    for b, models in gross.items():
        for name, point in models.items():
            for record in point["passes"]:
                # archive_records admits counting accepted attempts. There
                # is no attempt log in the stage-2 table records.
                session = sessions.setdefault(record["session_id"], {
                    "pass": record["pass_id"], "collection status": "counting", "models": {}})
                model = session["models"].setdefault(name, {})
                model[b] = {"pass status": PASS_STATUS[point["pass_status"]], "status": record["status"],
                            "reason": record.get("reason"), "repeat units": record.get("n_r"),
                            "quad units": record.get("n_b")}
    slots["P1-BY-SESSIONS"] = sessions

    def sentence(moe_only):
        parts = []
        for b, short in (("rails", "rails"), ("DC input", "dc")):
            terms = [f"{name}: `{word}`" if word != "no word" else f"{name}: no word"
                     for name, word in words[b].items() if not moe_only or gross[b][name]["moe"]]
            answer = moe[b]["answer"]
            answer_text = (f"no active-or-resident answer at {b}" if answer == "missing"
                           else f"active-or-resident answer `{answer}`")
            parts.append(f"at {b}, {', '.join(terms)}, with {answer_text} and ε = {slots[f'P1-BY-H2-EPS-{short}']}")
        return "The held-out H1 words were " + " and ".join(parts) + "."
    slots["P1-ABS-PART2"] = sentence(False)
    slots["P1-BY-CONCLUSION"] = sentence(True) + " " + DENSE
    return slots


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
                "intercept": f"{line['line'][0]:.6f}", "slope": f"{line['line'][1]:.6f}",
                "intercept range": [f"{fn(c[0] for c in line['corners']):.6f}" for fn in (min, max)],
                "slope range": [f"{fn(c[1] for c in line['corners']):.6f}" for fn in (min, max)],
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
        if counts["under_bar"] + counts["above_bar"] > counts["compared"]:
            raise ValueError
    if not result:
        raise ValueError
    return result


def release_slots(args, release, analysis, predictions, attempts):
    r1, outputs = release["event_a"], release["outputs"]
    registration = release["registration_sha256"]
    if release["event_b"]["ref"].removeprefix("refs/heads/").removeprefix("origin/") != "records/2026-11-bytes-stage1":
        raise Hold("release accession")
    if not re.fullmatch(r"[a-f0-9]{40}", args.release_commit):
        raise Hold("release accession")
    pushed1 = time_at(r1["github_push_utc"], "UTC")
    pushed2 = time_at(args.release_pushed_utc, "America/Los_Angeles")
    released_factors = time_at(release["key_release"]["released_utc"], "America/Los_Angeles")
    if pushed1 >= released_factors or released_factors > pushed2:
        raise Hold("release chronology")
    record = analysis["analysis_record"]
    sha = record["predictions_sha256"]
    if r1["predictions_sha256"] != sha:
        raise Hold("release commitment")
    modules = record["bytes_analysis_sha256"]
    if release["evaluating_code"]["bytes_analysis_sha256"] != modules:
        raise Hold("release estimator")
    dates = f"Committed {pushed1:%d %B %Y at %H:%M:%S UTC}, before the stage-2 release ({pushed2:%d %B %Y at %H:%M:%S %Z})."
    manifest = release["manifest_sha256"]
    if release["manifest_sha256"] != predictions["manifest_sha256"]:
        raise Hold("campaign manifest binding")
    release_clause = (
        f"The BYTES predictions were committed on {pushed1:%d %B %Y} (commit `{r1['commit'][:8]}…` on the protected "
        f"branch `records/2026-11-bytes-stage1`; predictions file `{abbreviation(sha)}`; pushed at "
        f"{pushed1:%H:%M:%S UTC}), and the BYTES results were released on {pushed2:%d %B %Y at %H:%M:%S %Z}, "
        f"when the stage-2 release record was pushed to the same branch (`{args.release_commit}`). The record ties "
        f"the commitment, the registration (`{abbreviation(registration['bytes_pack_v1'])}`), the bytes manifest "
        f"(`{abbreviation(manifest)}`), the estimator (`{abbreviation(modules['evaluating'])}`), the journal of "
        f"the three held-out steps, the held-out key release of {released_factors:%d %B %Y, %H:%M:%S %Z} and "
        f"the outputs that print here (analysis `{abbreviation(outputs['analysis_sha256'])}`, "
        f"twin `{abbreviation(outputs['twin_sha256'])}`)."
    )
    unchanged = ("The analysis script and the twin, but not the estimator, were changed after the commitment "
                 "and before any held-out row was read (deviation BY-LABEL-1); the estimator's digest is the committed one.")
    return {
        # Registration §4, enforced by the pinned estimator's manifest check.
        "P1-BY-MANIFEST": REGISTERED_MANIFEST_SHA256,
        "P1-BY-END": END,
        "P1-BY-LINES": {"predictions SHA-256": sha, "commit": r1["commit"],
                        "timing": dates, "registered": committed_lines(predictions)},
        "P1-BY-COMMIT": {"predictions SHA-256": sha, "committed and evaluating estimator SHA-256": modules,
                         "flags": record["flags"], "fields not rebuilt": record["fields_not_rebuilt"],
                         **({"BY-LABEL-1": unchanged} if modules["evaluating"] == modules["committed"] else {})},
        "P1-BY-TWIN": {"comparison attempts": attempts, "deviation": BY_AGREE_2},
        "P1-RELEASE-BYTES": release_clause,
    }


def load_bound_release(args, analysis):
    try:
        release = load_json(args.release_record)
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
        if release["rl235"]["deviation"] != "BY-AGREE-2":
            raise ValueError
        reports = {}
        for stage in ("blinded-post", "heldout"):
            reports[f"{stage} (corrected comparer)"] = outputs["comparisons"][stage]
            reports[f"{stage} (original comparer)"] = phases[stage]["held"]
        attempts = {label: comparison_summary(entry["counts"]) for label, entry in reports.items()}
        if any(c["above_bar"] for label, stage in attempts.items() if "corrected comparer" in label
               for c in stage.values()):
            raise Hold("release agreement")
        bound_digests = {entry[key] for entry in reports.values() for key in ("sha256", "summary_sha256")}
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True, type=Path, help="stage-2 analysis output directory")
    parser.add_argument("--expect-analysis-sha256", required=True, help="SHA-256 of analysis-output.sha256")
    parser.add_argument("--twin", required=True, type=Path, help="stage-2 twin output JSON")
    parser.add_argument("--release-record", required=True, type=Path, help="released provenance and counts JSON")
    parser.add_argument("--release-commit", required=True, help="event B commit from the released accession")
    parser.add_argument("--release-pushed-utc", required=True, help="event B GitHub activity timestamp")
    parser.add_argument("--predictions", type=Path, help="released commitment, bound to analysis_record.json")
    parser.add_argument("--comparison-report", action="append", type=Path, default=[],
                        help="optional bound comparer report, repeatable")
    parser.add_argument("--containment", type=Path, help="optional bound containment record")
    parser.add_argument("--out", required=True, type=Path, help="new directory for the paper fill")
    args = parser.parse_args(argv)
    try:
        analysis, tables, printed, misses = stage2_tables(args)
        # Integrity is distinct from agreement. A trusted twin can still differ
        # above the registered bar from the trusted analysis.
        release, predictions, attempts, twin_raw = load_bound_release(args, analysis)
        try:
            output = json.loads(twin_raw)
            if output["stage"] != "2":
                raise ValueError
            report = reader_check(tables, misses, output)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, ArithmeticError):
            raise Hold("twin printed-table records") from None
        if report["differing"]:
            args.out.mkdir(parents=True)
            write_json(args.out / "reader-check.json", report)
            raise Hold("reader check")
        try:
            slots = result_slots(analysis, tables, printed, misses)
            slots.update(release_slots(args, release, analysis, predictions, attempts))
            notes = outcome_notes(analysis, tables[1])
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            raise Hold("paper slot sources") from None
        args.out.mkdir(parents=True)
        write_json(args.out / "reader-check.json", report)
        write_json(args.out / "slots.json", slots)
        (args.out / "tables.md").write_text("\n\n".join((printed[0], printed[1], notes, printed[2])) + "\n",
                                           encoding="utf-8")
        return 0
    except Hold as error:
        print(f"HOLD {error}", file=sys.stderr)
    except OSError:
        print("HOLD output directory", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
