#!/usr/bin/env python3
"""Paper 1 reviewer-response diagnostics over explicitly supplied released inputs."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import importlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
from types import SimpleNamespace
from xml.parsers.expat import ExpatError

ROOT = Path(__file__).resolve().parents[1]
LABEL = "exploratory (post hoc, reviewer response)"
B6_SCHEMA = "joulewise.independent_recompute_b6.v1"
GROUP_KEYS = ("selection", "basis", "boundary")
PAIR = ("Qwen3-8B-4bit", "Qwen3-8B-8bit")
PAIR_BOUNDARIES = ("rails", "DC input")
BASES = ("gross primary", "idle-subtracted secondary")
PACKWIDE_TABLE = "Table [P1-PACKWIDE]"
PACKWIDE_REFUSAL = ("Exact reproduction of the registered words, answers and primary intervals failed, "
                    "so Table [P1-PACKWIDE] is unavailable.")
FLOOR_MODELS = {"ALPHA": "qwen3-1p7b", "BETA": "qwen3-8b"}
PHASE_CAPTION = ("Post hoc, descriptive, specified after review; second implementation only; not registered; "
                 "durations and the quantities computed from them are single-source and support no claim word. "
                 "(Appendix C, Phase attribution.)")
PHASE_REFUSAL = "Table 18 is unavailable because its inputs or output paths did not match the requirements."


class ExactReplayMismatch(ValueError):
    """Recomputed registered results differ from the released records."""


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def number(value, name, *, nonnegative=False, positive=False):
    if (type(value) not in (float, int) or not math.isfinite(value)
            or (nonnegative and value < 0) or (positive and value <= 0)):
        raise ValueError(f"invalid {name}")
    return value


def basename(name):
    if not isinstance(name, str) or name in ("", ".", "..") or Path(name).name != name:
        raise ValueError("run ID must be a bundle basename")
    return name


def block5():
    sys.path.insert(0, str(ROOT))
    return importlib.import_module("scripts.independent_recompute_b5")


def part1_inputs(args, b5):
    """Resolve an explicit released window and index its registered science roster."""
    output = read_json(args.recompute)
    if args.session and output["schema"] == B6_SCHEMA:
        session = output["sessions"][args.session]
        acceptance = read_json(args.archive / "derived/b6-acceptance.json")
        if acceptance["session_id"] != args.session or session["session_id"] != args.session:
            raise ValueError("archive acceptance and recompute session IDs disagree")
        if args.exclusions:
            raise ValueError("Block 6 kept units come from the session recompute")
        pack = session["pack"]
        calibration = session["calibration"]
        contrasts = session.get("contrasts", {})
        kept = session["kept_units"]
        reported = session.get("reported_cells", {})
        cross_window = session.get("cross_session", {})
    elif args.pack and output["schema"] == b5.SCHEMA and output["mode"] == "REGISTERED":
        pack = args.pack
        calibration = output["windows"][pack]
        contrasts = output["contrasts"] if pack == "GAMMA" else {}
        raw = (args.exclusions or args.archive / "derived/exclusions.json").read_bytes()
        digest = output["inputs"][pack]["exclusions_sha256"]
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Block 5 exclusions digest disagrees with the recompute")
        exclusions = json.loads(raw)
        if exclusions["claim_usable"] is not True:
            raise ValueError("Block 5 exclusions do not mark the window claim-usable")
        kept = {cell["cell_id"]: cell["kept_units"] for cell in exclusions["cells"]}
        reported = {cid: row for cid, row in output.get("reported_cells", {}).items()
                    if row["model"] == b5.MODELS.get(pack)}
        cross_window = output.get("disclosures", {}).get("cross_window", {})
    else:
        raise ValueError("supply --pack with registered Block 5 JSON or --session with Block 6 recompute JSON")
    if pack not in ("ALPHA", "BETA", "GAMMA"):
        raise ValueError("unknown Part 1 pack")

    roster = read_json(args.archive / "derived/roster.json")
    units = {}
    for member in roster["members"]:
        if member.get("kind") == "science":
            for unit in member["units"]:
                key = (unit["cell_id"], unit["stratum"], unit["unit_id"])
                units.setdefault(key, []).append(basename(member["run_id"]))
    runs = args.runs or args.archive / "sources/claim-runs"
    return pack, calibration, contrasts, kept, units, runs, reported, cross_window


def unit_members(b5, units, cell, stratum, uid):
    members = units.get((cell, stratum, uid), [])
    if stratum == "repeat" and len(members) == 1:
        return members
    if stratum == "quad" and len(members) == 4:
        by_position = {rid.rsplit("-", 1)[-1]: rid for rid in members}
        if set(by_position) == set(b5.POSITIONS):
            return [by_position[position] for position in b5.POSITIONS]
    raise ValueError(f"invalid roster membership for {cell}/{stratum}/{uid}")


def phase_of(cell):
    return "decode" if "decode" in cell else "prefill"


def phase_edges(run, phase):
    with (run / "events.jsonl").open(encoding="utf-8") as stream:
        events = [json.loads(line) for line in stream if line.strip()]
    edges = []
    for event_type in ("phase_start", "phase_end"):
        matches = [event["timestamp_s"] for event in events
                   if (event.get("event_type"), event.get("phase")) == (event_type, phase)]
        if len(matches) != 1:
            raise ValueError(f"need one {phase} {event_type}")
        edges.append(number(matches[0], f"{phase} timestamp"))
    if edges[0] >= edges[1]:
        raise ValueError(f"unordered {phase} markers")
    return edges


def record_enclosure(records, intersection, union):
    """A complete record can contribute at most once to either endpoint."""
    left, right = union
    if left >= right or not records:
        raise ValueError("missing record coverage")
    previous = None
    for start, end, power in records:
        for value in (start, end, power):
            number(value, "record field")
        if end <= start or power < 0 or (previous is not None and start < previous):
            raise ValueError("records must have disjoint positive-width supports and nonnegative power")
        if previous is not None and max(previous, left) < min(start, right):
            raise ValueError("gap in record coverage")
        previous = end
    if left < records[0][0] or right > records[-1][1]:
        raise ValueError("window exceeds record coverage")

    inner_start, inner_end = intersection
    return [
        math.fsum((end - start) * power for start, end, power in records
                  if inner_start <= start and end <= inner_end),
        math.fsum((end - start) * power for start, end, power in records
                  if max(left, start) < min(right, end)),
    ]


def width_ratio(bounds, nominal):
    return (bounds[1] - bounds[0]) / nominal if nominal > 0 else None


def enclosure_run(b5, run, phase, bop, model):
    from joulewise.desk_compress import read_bytes

    if read_json(run / "summary_metrics.json")["status"] != "succeeded":
        raise ValueError("run summary status is not succeeded")
    metadata = read_json(run / "metadata.json")
    if metadata["model"]["name"] != model:
        raise ValueError("run model disagrees with the registered cell side")
    anchor = metadata["uncertainty_evidence"]["clock_anchor"]
    if anchor["status"] != "bounded":
        raise ValueError("clock anchor is unbounded")
    endpoint = number(anchor["first_sample_end_point_epoch_s"], "first sample endpoint")
    start, end = (stamp - endpoint for stamp in phase_edges(run, phase))

    # The native stream has one elapsed duration per frame, with the first
    # frame ending at the anchor. Chain adjacent supports in local time to
    # avoid artificial gaps/overlaps from subtracting epoch-sized floats.
    native = b5.plist_records(read_bytes(run / "raw/powermetrics.plist"), 0.0)
    records = [(native[i - 1][1] if i else left, right, power)
               for i, (left, right, power) in enumerate(native)]
    fixed = record_enclosure(records, (start, end), (start, end))
    nominal = b5.overlap(records, start, end)[0]
    result = {"nominal_overlap_j": nominal, "fixed_enclosure_j": fixed,
              "fixed_width_ratio": width_ratio(fixed, nominal)}
    try:
        span = number(anchor["wall_minus_monotonic_span_s"], "clock span", nonnegative=True)
        clock = number(anchor["effective_clock_anchor_bound_s"], "clock shift", nonnegative=True)
        edge = number(bop, "operative bound", nonnegative=True) + span
        # Extreme common shifts and simultaneous same-sign edge shifts
        # attain both union endpoints. The common intersection may be empty.
        inner = (start + edge + clock, end - edge - clock)
        outer = (start - edge - clock, end + edge + clock)
        moving = record_enclosure(records, inner, outer)
        result.update(moving_status="computed", moving_enclosure_j=moving,
                      moving_width_ratio=width_ratio(moving, nominal))
    except (KeyError, ValueError) as exc:
        result.update(moving_status="refused", moving_reason=str(exc))
    return result


def cell_enclosure(b5, cell, phase, model, repeats, quads, expected, *, gamma):
    members = repeats + [row for quad in quads for row in quad]
    summary = {"cell_id": cell, "phase": phase, "model": model, "n_runs": len(members),
               "n_repeats": len(repeats), "n_quads": len(quads),
               "registered_mean_j": expected,
               "registered_mean_field": "G_j" if gamma else "mean_j"}

    def estimate(value):
        quad_means = [statistics.fmean(value(row) for row in quad) for quad in quads]
        if gamma:
            # GAMMA's G_j is the equal-weight mean of within-side quad means.
            return statistics.fmean(quad_means)
        ordered = sorted(members, key=lambda row: (b5.ordinal(row["run_id"]), row["run_id"]))
        return b5.reported_estimate([value(row) for row in repeats], quad_means,
                                    ordered_energies=[value(row) for row in ordered])["mean_j"]

    def refuse(reason):
        return {**summary, "status": "refused", "reason": reason,
                "fixed_status": "refused", "moving_status": "refused"}

    if not b5.finite(expected):
        return refuse("registered mean unavailable")
    if not members or any(row["status"] != "computed" for row in members):
        return refuse("incomplete run coverage")
    nominal = estimate(lambda row: row["nominal_overlap_j"])
    if not b5.agrees(nominal, expected):
        return refuse("nominal overlap does not reproduce the registered mean")
    summary.update(status="computed", nominal_overlap_j=nominal)
    for kind in ("fixed", "moving"):
        field = f"{kind}_enclosure_j"
        if all(field in row for row in members):
            bounds = [estimate(lambda row: row[field][i]) for i in (0, 1)]
            summary.update({f"{kind}_status": "computed", field: bounds,
                            f"{kind}_width_ratio": width_ratio(bounds, nominal)})
        else:
            summary.update({f"{kind}_status": "refused", f"{kind}_reason": "incomplete run coverage"})
    return summary


def enclosure(args):
    b5 = block5()
    pack, calibration, contrasts, _, units, runs, reported, cross_window = part1_inputs(args, b5)
    gamma = pack == "GAMMA"
    cells = contrasts if gamma else reported
    rows, summaries = [], []
    for cell, registered in sorted(cells.items()):
        if "p42" in cell:
            continue
        phase = phase_of(cell) if gamma else registered["phase"]
        keep = {"quad": registered["kept_quads"]} if gamma else registered["kept_units"]
        models = b5.SIDE_MODELS.items() if gamma else [(None, registered["model"])]
        cohorts = {stratum: [unit_members(b5, units, cell, stratum, uid) for uid in keep.get(stratum, [])]
                   for stratum in ("repeat", "quad")}
        for side, model in models:
            def read_member(run_id):
                row = {"run_id": run_id, "phase": phase, "cells": [cell], "model": model}
                try:
                    row.update(status="computed", **enclosure_run(
                        b5, runs / run_id, phase, calibration.get("b_op_s"), model))
                except (OSError, KeyError, TypeError, ValueError, ExpatError, AttributeError) as exc:
                    row.update(status="refused", reason=str(exc))
                rows.append(row)
                return row

            repeats = [read_member(unit[0]) for unit in cohorts["repeat"]]
            quads = [[read_member(rid) for rid in unit if side is None or rid.rsplit("-", 1)[-1][0] == side]
                     for unit in cohorts["quad"]]
            expected = (cross_window.get(f"{model}/{phase}", {}).get("G_j") if gamma else registered["mean_j"])
            summaries.append(cell_enclosure(b5, cell, phase, model, repeats, quads, expected, gamma=gamma))
    if not summaries:
        raise ValueError("no registered cells in this pack")
    return {"pack": pack, "session": args.session, "runs": rows, "pack_cell_enclosures": summaries}


def real_roots(a, b, c):
    """Solve the quadratic, including a linear or identically zero equation."""
    if a == 0:
        return [-c / b] if b else []
    discriminant = b * b - 4 * a * c
    if discriminant < 0:
        return []
    q = -0.5 * (b + math.copysign(math.sqrt(discriminant), b))
    return [q / a, c / q] if q else [0.0]


def decision_tipping(b5, contrast, partner_p, deltas, *, threshold_field="slope_j_per_s"):
    differences = contrast["d_k"]
    if len(differences) != len(deltas) or contrast["n"] != len(deltas):
        raise ValueError("registered differences and ABBA time centroids do not align")
    differences = [number(value, "registered quad difference") for value in differences]
    if contrast["outcome"] == "not_estimable":
        return {"status": "refused", "reason": "registered contrast not estimable"}
    if len(deltas) < 5:
        raise ValueError("below the registered contrast minimum")
    partner_p = number(partner_p, "partner p", nonnegative=True)
    if partner_p > 1:
        raise ValueError("invalid partner p")
    floor = number(contrast["floor_gate_j"], "registered floor", positive=True)
    allowance = number(contrast["D_j"], "registered D", nonnegative=True)

    def decisions(slope):
        row = b5.contrast_stats([d - slope * delta for d, delta in zip(differences, deltas)], allowance)
        reject = b5.holm([row["p"], partner_p])[0] <= 0.05
        mean = row["dbar_j"]
        return {"outcome": b5.evaluate_outcome(row, floor, reject),
                "sign": (mean > 0) - (mean < 0),
                "decision_interval_beyond_floor": b5.decision_beyond_floor(row, floor)}

    baseline = decisions(0.0)
    if baseline["outcome"] != contrast["outcome"]:
        raise ValueError("baseline outcome does not reproduce from registered contrast row")

    # The adjusted mean is linear in slope, and its squared standard error
    # is quadratic. Enumerate every possible threshold, then use registered
    # decisions inside the intervals to discard squared-equation artifacts.
    n = len(deltas)
    mean = statistics.fmean(differences)
    tilt = -statistics.fmean(deltas)
    norm = n * (n - 1)
    y = [d - mean for d in differences]
    z = [-delta - tilt for delta in deltas]
    a = math.fsum(v * v for v in z) / norm
    b = 2 * math.fsum(u * v for u, v in zip(y, z)) / norm
    c = math.fsum(u * u for u in y) / norm
    t = b5.contrast_stats(differences)["t_star"]
    p_limit = 0.05 if partner_p <= 0.025 else 0.025
    t_holm = b5.student_quantile(n - 1, 1 - p_limit / 2)
    candidates = {0.0}
    if tilt:
        candidates.update((offset - mean) / tilt for offset in (0, floor, -floor))
    for multiplier, offsets in ((t, (0, allowance, -allowance, floor + allowance, -floor - allowance)),
                                 (t_holm, (0,))):
        scale = multiplier * multiplier
        for offset in offsets:
            m = mean - offset
            candidates.update(real_roots(tilt * tilt - scale * a, 2 * m * tilt - scale * b,
                                         m * m - scale * c))

    thresholds = {}
    for direction, sign in (("negative", -1), ("positive", 1)):
        changed = {}
        roots = sorted({r * sign for r in candidates if math.isfinite(r) and r * sign >= 0})
        neighbors = roots[1:] + [roots[-1] + max(1.0, roots[-1])]
        for left, right in zip(roots, neighbors):
            # Use the side of each threshold with nonzero width. This omits
            # outcomes attained only at an isolated equality.
            state = decisions(sign * (left + (right - left) / 2))
            for key, value in state.items():
                if value != baseline[key] and key not in changed:
                    changed[key] = {threshold_field: sign * left, "value_past_threshold": value}
            if len(changed) == len(baseline):
                break
        thresholds[direction] = {key: changed.get(key) for key in baseline}
    return {"status": "computed", "baseline": baseline, "thresholds": thresholds}


def drift(args):
    b5 = block5()
    pack, _, contrasts, kept, units, runs, _, _ = part1_inputs(args, b5)
    if pack != "GAMMA" or not contrasts:
        raise ValueError("drift requires a GAMMA pack with registered contrasts")
    cells = []
    for cell, contrast in sorted(contrasts.items()):
        phase = phase_of(cell)
        try:
            ids = contrast["kept_quads"]
            declared = kept[cell]["quad"]
            if len(set(ids)) != len(ids) or not set(ids) <= set(declared):
                raise ValueError("registered contrast and kept roster quad IDs disagree")
            if contrast["outcome"] != "not_estimable" and set(ids) != set(declared):
                raise ValueError("registered contrast is missing declared kept quads")
            spans = [[phase_edges(runs / rid, phase)
                      for rid in unit_members(b5, units, cell, "quad", uid)] for uid in ids]
            if any(first[1] > second[0] for quad in spans for first, second in zip(quad, quad[1:])):
                raise ValueError("phase windows are not ordered ABBA")
            origin = min((quad[0][0] for quad in spans), default=None)
            rows = []
            for uid, quad, difference in zip(ids, spans, contrast["d_k"], strict=True):
                times = [statistics.fmean((start - origin, end - origin)) for start, end in quad]
                a, b = statistics.fmean((times[0], times[3])), statistics.fmean(times[1:3])
                rows.append({"unit_id": uid, "phase_midpoints_s_in_abba_order": times,
                             "a_centroid_s": a, "b_centroid_s": b, "b_minus_a_centroid_s": b - a,
                             "registered_b_minus_a_j": difference})
            partner_p = next((row["p"] for key, row in contrasts.items() if key != cell), 1.0)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            cells.append({"cell_id": cell, "phase": phase, "status": "refused", "reason": str(exc)})
            continue

        sensitivity = {}
        for name, deltas, field in (
            ("phase_decision_sensitivity", [row["b_minus_a_centroid_s"] for row in rows], "slope_j_per_s"),
            ("quadratic_c_thresholds", [-2.0] * len(rows), "c_j_per_position_squared"),
        ):
            try:
                sensitivity[name] = decision_tipping(b5, contrast, partner_p, deltas, threshold_field=field)
            except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
                sensitivity[name] = {"status": "refused", "reason": str(exc)}
        cells.append({"cell_id": cell, "phase": phase, "status": "computed",
                      "time_origin_epoch_s": origin, "quads": rows, **sensitivity})
    return {"pack": pack, "session": args.session, "contrasts": cells,
            "linear_model": "observed B−A minus slope × (B centroid − A centroid); "
                            "hold partner p, D, floor and kept quads fixed",
            "quadratic_position_contribution": {"positions": [0, 1, 2, 3], "multiplier_of_c": -2,
                                                "basis": "observed B−A for additive c × position²"}}


def bytes_backend(source, record):
    source = source.resolve()
    path = source / "joulewise/bytes_analysis.py"
    expected = record["bytes_analysis_sha256"]["evaluating"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("--bytes-source bytes_analysis.py SHA-256 disagrees with analysis_record.json")
    sys.path.insert(0, str(source))
    module = importlib.import_module("joulewise.bytes_analysis")
    if Path(module.__file__).resolve() != path:
        raise ValueError("--bytes-source did not supply the imported BYTES analysis module")
    return module


def point_key(row):
    return tuple(row[key] for key in GROUP_KEYS)


def fit_hc3(ba, columns, predictors, response, family_size):
    n, p = len(response), len(columns)
    base = {"terms": columns, "n": n, "df": n - p}
    if n - p < 2:
        return {**base, "status": "refused", "reason": "n - p < 2"}
    try:
        fit = ba.ols(predictors, response, family_size=max(1, family_size))
    except ba.AnalysisError as exc:
        return {**base, "status": "refused", "reason": str(exc)}
    return {**base, "status": "computed", "coefficients": fit["coefficients"],
            "HC3_standard_errors": fit["standard_errors"], "HC3_intervals": fit["intervals"],
            "interval_family_size": fit["family_size"]}


def predictor_rows(points):
    return [[p["BW"], p["resident"] / number(p["time"], "time", positive=True)] for p in points]


def power_fits(ba, points, family_size):
    design = predictor_rows(points)
    response = [point["power"] for point in points]
    return {
        "simple_intercept_only": fit_hc3(ba, ["P0_W"], [[] for _ in points], response, family_size),
        "two_term": fit_hc3(ba, ["P0_W", "epsilon_J_per_GB"], [[bw] for bw, _ in design],
                           response, family_size),
        "resident_extended": fit_hc3(ba, ["P0_W", "epsilon_J_per_GB", "rho_J_per_GB"],
                                     design, response, family_size),
    }


def dot(left, right):
    return math.fsum(a * b for a, b in zip(left, right, strict=True))


def normalized_columns(columns):
    norms = [math.sqrt(dot(col, col)) for col in columns]
    if not all(norms):
        raise ValueError("singular design")
    return [[value / norm for value in col] for col, norm in zip(columns, norms)], norms


def gram_inverse(ba, columns):
    return ba._inverse([[dot(a, b) for b in columns] for a in columns])


def predictor_diagnostics(ba, points):
    design = predictor_rows(points)
    result = {"predictors": ["BW_GB_per_s", "resident_GB_per_s"],
              "status": "refused", "pearson_r": None, "max_leverage": None}
    if len(points) < 2:
        return {**result, "reason": "fewer than two points"}
    x, y = zip(*design)
    try:
        result["pearson_r"] = statistics.correlation(x, y)
        centered = [[v - statistics.fmean(column) for v in column] for column in (x, y)]
        cols, _ = normalized_columns([[1.0] * len(points), *centered])
        inverse = gram_inverse(ba, cols)
        leverage = [dot(row, [dot(line, row) for line in inverse]) for row in zip(*cols)]
        index = max(range(len(leverage)), key=leverage.__getitem__)
    except ValueError as exc:
        return {**result, "reason": str(exc)}
    return {**result, "status": "computed",
            "max_leverage": {"model": points[index]["model"], "hat_diagonal": leverage[index]}}


def energy_fit(ba, points):
    result = {"method": "descriptive unweighted OLS through the origin in J per decode forward pass",
              "terms": ["P0_W", "epsilon_J_per_GB", "rho_J_per_GB"], "n": len(points),
              "df": len(points) - 3}
    if result["df"] < 2:
        return {**result, "status": "refused", "reason": "n - p < 2"}
    try:
        columns, norms = normalized_columns([[p[key] for p in points] for key in ("time", "bytes", "resident")])
        inverse = gram_inverse(ba, columns)
        rhs = [dot(col, [p["e"] for p in points]) for col in columns]
        beta = [dot(row, rhs) / norm for row, norm in zip(inverse, norms)]
    except ValueError as exc:
        return {**result, "status": "refused", "reason": str(exc)}
    return {**result, "status": "computed", "coefficients": beta}


def unique_index(rows, key):
    indexed = {}
    for row in rows:
        identity = key(row)
        if identity in indexed:
            raise ValueError(f"duplicate input identity {identity}")
        indexed[identity] = row
    return indexed


def primary_floor_cohorts(b5, archive, pack, phases):
    """Read the structure-only primary floor roster and registered exclusions."""
    roster = read_json(archive / "derived/roster.json")
    raw = (archive / "derived/exclusions.json").read_bytes()
    exclusions = json.loads(raw)
    model_tag = FLOOR_MODELS[pack]
    if (roster["pack_id"] not in (pack, f"d117_floor_{model_tag}_v5")
            or exclusions["claim_usable"] is not True
            or roster.get("plan_id") != exclusions.get("plan_id")
            or roster.get("attempt", exclusions["attempt"]) != exclusions["attempt"]):
        raise ValueError("primary floor identity or admission mismatch")

    cells = unique_index(exclusions["cells"], lambda row: row["cell_id"])
    # Harvest preserves the plan's science order in the L4 roster. L4's
    # position indexes are zero-based indexes into this same member list.
    members = unique_index(roster["members"], lambda row: basename(row["run_id"]))
    positions = {run_id: index for index, run_id in enumerate(members)}
    excluded = {basename(row["run_id"]) for row in exclusions["members_excluded"]}
    units = {}
    for run_id, member in members.items():
        if member["kind"] == "science":
            for unit in member["units"]:
                key = (unit["cell_id"], unit["stratum"], unit["unit_id"])
                units.setdefault(key, []).append(run_id)

    cohorts = {}
    for phase in phases:
        arm = "decode" if phase == "decode" else "prefill-p2048"
        cell_id = f"df-ph-{arm}-{model_tag}"
        cell = cells[cell_id]
        if cell["target"] is not True:
            raise ValueError("expected a primary floor cell")
        kept = cell["kept_units"]
        if set(kept) != {"repeat", "quad"}:
            raise ValueError("unexpected floor strata")
        retained = {stratum: {} for stratum in kept}
        for stratum, ids in kept.items():
            declared = set(ids)
            expected = {uid for (cid, kind, uid), runs in units.items()
                        if (cid, kind) == (cell_id, stratum) and excluded.isdisjoint(runs)}
            if not isinstance(ids, list) or not ids or len(ids) != len(declared) or declared != expected:
                raise ValueError("kept units differ from the registered roster and exclusions")
            for uid in ids:
                runs = unit_members(b5, units, cell_id, stratum, uid)
                index = b5.unit_order(basename(uid))[0]
                if index == 1000000 or (stratum == "repeat" and runs != [uid]) or (
                        stratum == "quad" and any(b5.unit_order(rid.rsplit("-", 1)[0])[0] != index
                                                  for rid in runs)):
                    raise ValueError("run and registered unit identities disagree")
                retained[stratum][uid] = runs
        run_ids = [rid for stratum in retained.values() for runs in stratum.values() for rid in runs]
        if len(run_ids) != len(set(run_ids)):
            raise ValueError("a run feeds more than one unit in a floor cell")
        cohorts[phase] = (cell_id, retained)
    return cohorts, positions, hashlib.sha256(raw).hexdigest()


def phase_descriptives(args):
    b5 = block5()
    output = read_json(args.recompute)
    if output["schema"] != b5.SCHEMA or output["mode"] != "REGISTERED":
        raise ValueError("need the registered Block 5 recompute")
    cells = []
    for pack, archive in (("ALPHA", args.alpha), ("BETA", args.beta)):
        cohorts, _, digest = primary_floor_cohorts(b5, archive, pack, ("decode", "prefill"))
        source = output["inputs"][pack]
        if source["claim_usable"] is not True or source["exclusions_sha256"] != digest:
            raise ValueError("registered exclusions digest differs from the recompute")
        runs = getattr(args, pack.lower() + "_runs") or archive / "sources/claim-runs"
        flags = []
        reader = b5.Reader(pack, flags)
        for phase, (cell_id, kept) in cohorts.items():
            registered = output["reported_cells"][cell_id]
            timing = output["disclosures"]["scaled_allowance"]["reported_cells"][cell_id]
            model = b5.MODELS[pack]
            run_ids = sorted(rid for stratum in kept.values() for unit in stratum.values() for rid in unit)
            counts = (len(kept["repeat"]), len(kept["quad"]), len(run_ids))
            for row in (registered, timing):
                if (row["model"] != model or row["phase"] != phase
                        or (row["n_r"], row["n_b"], row["n_bundles"]) != counts
                        or set(row["kept_units"]) != set(kept)
                        or any(len(row["kept_units"][s]) != len(kept[s])
                               or set(row["kept_units"][s]) != set(kept[s]) for s in kept)):
                    raise ValueError("kept cohort disagrees between registered cells and phase durations")
            duration = number(timing["T_s"], "phase duration", positive=True)
            gross = number(registered["mean_j"], "registered phase energy", nonnegative=True)
            if registered["status"] != "computed" or timing["E_j"] != gross:
                raise ValueError("registered cell energy disagrees with the duration source")

            idle_powers, energies = [], {}
            tokens = 512 if phase == "decode" else 2048
            for run_id in run_ids:
                detail = output["members"][pack][run_id]
                bundle = runs / run_id
                metadata = read_json(bundle / "metadata.json")
                if (detail["selected"] is not True or detail["role"] != "science"
                        or detail["model"] != model or detail["tokens"][phase] != tokens
                        or metadata["model"]["name"] != model or metadata["run_id"] != run_id):
                    raise ValueError("kept bundle differs from the registered member detail")
                energies[run_id] = number(detail["E_j"][phase], "member energy", nonnegative=True)
                idle = b5.rail_idle_power(SimpleNamespace(path=bundle, reader=reader,
                                                         run_id=run_id, metadata=metadata))
                idle_powers.append(number(idle, "idle rail power", nonnegative=True))
            ordered = sorted(run_ids, key=lambda rid: (b5.ordinal(rid), rid))
            reproduced = b5.reported_estimate(
                [energies[rid] for (rid,) in kept["repeat"].values()],
                [statistics.fmean(energies[rid] for rid in quad) for quad in kept["quad"].values()],
                ordered_energies=[energies[rid] for rid in ordered],
            )["mean_j"]
            if flags or not b5.agrees(reproduced, gross):
                raise ValueError("kept runs do not reproduce the registered phase energy or idle input")
            idle_power = statistics.fmean(idle_powers)
            cells.append({"pack": pack, "cell_id": cell_id, "model": model, "phase": phase,
                          "kept_run_ids": run_ids, "mean_phase_duration_s": duration,
                          "gross_rail_energy_j": gross, "mean_rail_power_w": gross / duration,
                          "decode_tokens_per_s": tokens / duration if phase == "decode" else None,
                          "mean_idle_rail_power_w": idle_power,
                          "idle_subtracted_rail_energy_j": gross - idle_power * duration})
    return {"table": "Table 18", "caption": PHASE_CAPTION, "cells": cells}


def phase_descriptives_markdown(result):
    lines = ["Table 18. " + result["caption"], "",
             "| Model | Phase | Mean phase duration (s) | Mean rail power (W) | Decode throughput (tokens/s) "
             "| Idle-subtracted rail energy (J) |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in result["cells"]:
        speed = row["decode_tokens_per_s"]
        phase = "Decode" if speed is not None else "2,048-token prefill"
        throughput = f"{speed:.6g}" if speed is not None else "—"
        lines.append(f"| {row['model']} | {phase} | {row['mean_phase_duration_s']:.6g} "
                     f"| {row['mean_rail_power_w']:.6g} | {throughput} | {row['idle_subtracted_rail_energy_j']:.6g} |")
    return "\n".join(lines) + "\n"


def write_new_outputs(*outputs):
    """Reserve every destination before writing and roll back files made here on error."""
    created = []
    try:
        with ExitStack() as stack:
            for path, _ in outputs:
                created.append((path, stack.enter_context(path.open("x", encoding="utf-8"))))
            for (_, stream), (_, contents) in zip(created, outputs):
                stream.write(contents)
    except (OSError, UnicodeError):
        for path, _ in created:
            path.unlink(missing_ok=True)
        raise


def subpack_groups(manifest, points):
    sessions = unique_index(manifest["sessions"], lambda row: row["session_id"])
    groups = {}
    for point in points:
        for planned in point["passes"]:
            session = sessions[planned["session_id"]]
            pack = session["pack_id"]
            match = re.fullmatch(r"bytes-s[1-9][0-9]*-p([1-9][0-9]*)", pack)
            if not match or not int(match[1]) == session["pass_id"] == planned["pass_id"]:
                raise ValueError("BYTES pass/session/sub-pack identity mismatch")
            groups.setdefault(pack, set()).add(planned["session_id"])
    if any(len(ids) != 1 for ids in groups.values()):
        raise ValueError("BYTES sub-pack must identify one session")
    return {pack: next(iter(ids)) for pack, ids in sorted(groups.items())}


def refit(ba, points, family_size, **omission):
    return {**omission, "models": [p["model"] for p in points], "fits": power_fits(ba, points, family_size)}


def coefficient_ranges(refits):
    result = {}
    for fit_name in ("two_term", "resident_extended"):
        fits = [row["fits"][fit_name] for row in refits]
        computed = [fit for fit in fits if fit["status"] == "computed"]
        result[fit_name] = {"n_computed": len(computed), "n_refused": len(fits) - len(computed),
                            "ranges": {term: [min(values), max(values)]
                                       for term, values in zip(computed[0]["terms"], zip(
                                           *(fit["coefficients"] for fit in computed)))}
                            if computed else {}}
    return result


def h2_sens(args):
    ba = bytes_backend(args.bytes_source, read_json(args.analysis_dir / "analysis_record.json"))
    points = read_json(args.analysis_dir / "model_estimates.json")
    h2 = read_json(args.analysis_dir / "h2.json")
    manifest = read_json(args.manifest)
    groups = [row for row in h2 if row["analysis"] == "primary" and
              (row["selection"], row["basis"]) == (args.selection, args.basis)]
    unique_index(groups, point_key)
    if not groups:
        raise ValueError("no primary h2.json rows for the requested selection and basis")

    output = []
    for row in groups:
        source = unique_index([point for point in points if point_key(point) == point_key(row)],
                              lambda point: point["model"])
        computed = {name for name, point in source.items() if point["status"] == "computed"}
        labels = [point["model"] for point in row["point_labels"]]
        if set(labels) != computed or len(labels) != row["n"] or len(labels) != len(computed):
            raise ValueError("h2.json point labels disagree with model_estimates.json")
        available = [source[name] for name in labels]
        family = row["k"]
        by_model = [refit(ba, [p for p in available if p["model"] != name], family, omitted_model=name)
                    for name in labels]
        by_pack = []
        # Rebuild ratio-of-means model points from their surviving computed
        # pass cells, preserving the other pass for a model when it exists.
        for subpack, session in subpack_groups(manifest, list(source.values())).items():
            affected = [p for p in available if any(r["session_id"] == session and r["status"] == "computed"
                                                    for r in p["passes"])]
            affected_names = {p["model"] for p in affected}
            retained = [r for p in affected for r in p["passes"] if r["session_id"] != session]
            recombined = {p["model"]: p for p in ba.combine_passes(retained) if p["status"] == "computed"}
            subset = [recombined.get(p["model"], p) for p in available
                      if p["model"] not in affected_names or p["model"] in recombined]
            by_pack.append(refit(ba, subset, family, omitted_subpack=subpack,
                                 omitted_session=session, affected_models=sorted(affected_names)))

        output.append({**dict(zip(GROUP_KEYS, point_key(row))), "models": labels,
                       "power_scale_fits": power_fits(ba, available, family),
                       "predictor_diagnostics": predictor_diagnostics(ba, available),
                       "per_forward_pass_energy_fit": energy_fit(ba, available),
                       "leave_one_model_out": by_model, "leave_one_subpack_out": by_pack,
                       "leave_one_model_out_ranges": coefficient_ranges(by_model),
                       "leave_one_subpack_out_ranges": coefficient_ranges(by_pack)})
    return {"groups": output, "power_intervals": "HC3 at the original H2 family size, per refit"}


def quant_pair(args):
    rows = read_json(args.analysis_dir / "model_estimates.json")
    specs = unique_index(read_json(args.manifest)["models"], lambda model: model["model"])
    points = unique_index([p for p in rows if p["model"] in PAIR and p["selection"] == "primary"
                           and p["boundary"] in PAIR_BOUNDARIES and p["basis"] in BASES],
                          lambda p: (p["model"], p["basis"], p["boundary"]))
    if not points:
        raise ValueError("no Qwen3-8B primary rows in model_estimates.json")
    output = []
    for model, basis, boundary in itertools.product(PAIR, BASES, PAIR_BOUNDARIES):
        spec = specs.get(model)
        weight = number(spec["W_bytes"], "weight bytes", nonnegative=True) if spec else None
        point = points.get((model, basis, boundary))
        combined = {key: point.get(key) if point else None for key in ("e", "lower", "upper")}
        base = {"model": model, "basis": basis, "boundary": boundary, "format_derived_weight_bytes": weight,
                "combined_point_j_per_decode_forward_pass": combined}
        if point is None:
            output.append({**base, "status": "unavailable", "reason": "model/basis/boundary absent",
                           "pass_id": None, "pass_status": None})
            continue
        if spec is None or not math.isclose(point["bytes"], (weight + spec["KV_bytes"]) / 1e9,
                                           rel_tol=1e-12, abs_tol=0):
            raise ValueError(f"{model} byte predictor disagrees with manifest")
        for planned in point["passes"]:
            status = planned["status"]
            row = {**base, "pass_id": planned["pass_id"], "session_id": planned["session_id"],
                   "status": status, "pass_status": point["pass_status"]}
            if status == "computed":
                duration = number(planned["duration_s"], "decode time", positive=True)
                energy = number(planned["mean_j"], "decode energy")
                row.update(decode_energy_j=energy, decode_time_s=duration,
                           h_j=number(planned["h_j"], "statistical half-width", nonnegative=True),
                           B_j=number(planned["B_j"], "metrology allowance", nonnegative=True),
                           energy_j_per_decode_forward_pass=energy / 512,
                           time_s_per_decode_forward_pass=duration / 512)
            else:
                row.update(reason=planned.get("reason", "pass unavailable"),
                           decode_energy_j=None, decode_time_s=None, h_j=None, B_j=None,
                           energy_j_per_decode_forward_pass=None, time_s_per_decode_forward_pass=None)
            output.append(row)
    return {"table": output}


def primary_gross(row):
    return (row["selection"], row["basis"]) == ("primary", BASES[0])


def packwide_points(ba, points, divisor):
    passes = []
    for point in points:
        for row in point["passes"]:
            if row["status"] == "computed":
                # The released cells carry the variance and df used by _phase_cell.
                # Keep its arithmetic order and leave the metrology allowance fixed.
                critical = ba.student_t_quantile(1 - .05 / (2 * divisor), row["df"])
                h = critical * math.sqrt(row["variance"])
                mean, bound = row["mean_j"], row["B_j"]
                row = dict(row, h_j=h, lower_j=mean - h - bound, upper_j=mean + h + bound)
            passes.append(row)
    combined = ba.combine_passes(passes)
    for source, point in zip(points, combined, strict=True):
        if (source["model"], point_key(source)) != (point["model"], point_key(point)):
            raise ValueError("model/pass identity mismatch")
        # Carry the release writer's missing labels and flags through recombination.
        if point["status"] == "unavailable" and source["status"] in ("missing", "unavailable"):
            point.update(status=source["status"], reason=source["reason"])
        if "flags" in source:
            point["flags"] = source["flags"]
    return combined


def packwide_replay(ba, points, manifest):
    frozen = ba.frozen_predictions([point for point in points if point["role"] == "fit"], manifest)
    return ba.evaluate(points, frozen)


def primary_h2(rows):
    return unique_index([row for row in rows if primary_gross(row) and row["analysis"] == "primary"],
                        lambda row: row["boundary"])


def packwide_words(result):
    words = unique_index([row for row in result["h1"] if row["role"] == "heldout" and row["pass_id"] == "mean"],
                         lambda row: (row["boundary"], row["model"]))
    return {key: row.get("word", "missing") for key, row in words.items()}


def x5_packwide(args):
    directory = args.analysis_dir
    record = read_json(directory / "analysis_record.json")
    ba = bytes_backend(args.bytes_source, record)
    manifest = read_json(args.manifest)
    h1_size = record["H1_checks"]
    if (record["manifest_sha256"] != ba.digest(manifest) or type(h1_size) is not int
            or h1_size <= 0 or h1_size != ba.h1_checks(manifest)):
        raise ValueError("registered manifest or H1 size mismatch")
    families = unique_index([row for row in record["H2_intervals"] if primary_gross(row)],
                            lambda row: row["boundary"])
    if set(families) != set(ba.BOUNDARIES):
        raise ValueError("registered H2 families must cover all boundaries")
    if any(type(family["k"]) is not int or family["k"] < 0 for family in families.values()):
        raise ValueError("invalid registered H2 family size")
    points = [row for row in read_json(directory / "model_estimates.json") if primary_gross(row)]
    released_words = {name: [row for row in read_json(directory / f"{name}.json") if primary_gross(row)]
                      for name in ("h1", "moe")}
    released_h2 = primary_h2(read_json(directory / "h2.json"))
    # A released record with no primary gross rows is a damaged input, not a failed reproduction.
    for name, rows in (("model_estimates", points), ("h1", released_words["h1"]),
                       ("moe", released_words["moe"]), ("h2", released_h2)):
        if not rows:
            raise ValueError(f"released record {directory / (name + '.json')} has no primary gross rows")
    registered = packwide_replay(ba, packwide_points(ba, points, h1_size), manifest)
    for name, released in released_words.items():
        if registered[name] != released:
            raise ExactReplayMismatch(f"registered {name} replay mismatch")
    original = primary_h2(registered["h2"])
    if original.keys() != released_h2.keys() or set(original) != set(families):
        raise ExactReplayMismatch("registered H2 boundary mismatch")
    for boundary, family in families.items():
        row, released = original[boundary], released_h2[boundary]
        if (any(row[key] != family[key] or released[key] != family[key] for key in ("n", "k"))
                or row["primary_intervals"] != released["primary_intervals"]):
            raise ExactReplayMismatch("registered H2 replay mismatch")

    divisor = sum(h1_size + family["k"] for family in families.values())
    widened = packwide_points(ba, points, divisor)
    replay = packwide_replay(ba, widened, manifest)
    original_words, widened_words = packwide_words(registered), packwide_words(replay)
    original_answers = {row["boundary"]: row["answer"] for row in registered["moe"]}
    widened_answers = {row["boundary"]: row["answer"] for row in replay["moe"]}
    available = [point for point in widened if point["status"] == "computed"]
    rails = {point["model"]: point["power"] for point in available if point["boundary"] == "rails"}
    boundaries = []
    for boundary in ba.BOUNDARIES:
        h2 = ba.h2([point for point in available if point["boundary"] == boundary], rails,
                   boundary=boundary, family_size=divisor)
        intervals = []
        for left, right in zip(original[boundary]["primary_intervals"], h2["primary_intervals"], strict=True):
            if left["term"] != right["term"]:
                raise ValueError("H2 primary interval identity changed")
            intervals.append({"term": left["term"], "registered": [left["lower"], left["upper"]],
                              "packwide": [right["lower"], right["upper"]]})
        models = []
        for point in points:
            if point["boundary"] == boundary and point["role"] == "heldout":
                key = boundary, point["model"]
                models.append({"model": point["model"], "registered": original_words.get(key, "missing"),
                               "packwide": widened_words.get(key, "missing")})
        boundaries.append({"boundary": boundary, "registered_h1_divisor": h1_size,
                           "registered_h2_divisor": families[boundary]["k"], "heldout_words": models,
                           "answer": {"registered": original_answers[boundary], "packwide": widened_answers[boundary]},
                           "primary_h2_intervals": intervals})
    return {"table": PACKWIDE_TABLE, "selection": "primary", "basis": BASES[0],
            "packwide_divisor": divisor, "boundaries": boundaries}


def packwide_markdown(result):
    lines = [f"### {PACKWIDE_TABLE}", "",
             f"{LABEL}. Primary selection, gross basis. Pack-wide divisor = {result['packwide_divisor']}.", "",
             "| Boundary | Result | Registered divisor | Registered | Pack-wide |",
             "| --- | --- | ---: | --- | --- |"]
    for row in result["boundaries"]:
        boundary = row["boundary"]
        h1, h2 = row["registered_h1_divisor"], row["registered_h2_divisor"]
        for word in row["heldout_words"]:
            lines.append(f"| {boundary} | {word['model']} | {h1} | {word['registered']} | {word['packwide']} |")
        answer = row["answer"]
        lines.append(f"| {boundary} | Active or resident | {h1} | {answer['registered']} | {answer['packwide']} |")
        for interval in row["primary_h2_intervals"]:
            lines.append(f"| {boundary} | {interval['term']} | {h2} | {interval['registered']} | {interval['packwide']} |")
    return "\n".join(lines) + "\n"


def parser():
    cli = argparse.ArgumentParser(description=__doc__ + " " + LABEL)
    subcommands = cli.add_subparsers(dest="command", required=True)
    for handler in (enclosure, drift):
        sub = subcommands.add_parser(handler.__name__)
        sub.add_argument("--archive", type=Path, required=True, help="released Part 1 archive with derived roster")
        sub.add_argument("--runs", type=Path, help="run bundle root (default ARCHIVE/sources/claim-runs)")
        sub.add_argument("--recompute", type=Path, required=True, help="released numeric recompute JSON")
        sub.add_argument("--exclusions", type=Path, help="Block 5 override for ARCHIVE/derived/exclusions.json")
        window = sub.add_mutually_exclusive_group(required=True)
        window.add_argument("--pack", choices=("ALPHA", "BETA", "GAMMA"), help="Block 5 pack")
        window.add_argument("--session", help="Block 6 session ID")
        sub.set_defaults(handler=handler)
    sub = subcommands.add_parser("phase-descriptives")
    for pack in ("alpha", "beta"):
        sub.add_argument(f"--{pack}", type=Path, required=True, help=f"released primary {pack.upper()} floor archive")
        sub.add_argument(f"--{pack}-runs", type=Path, help="override ARCHIVE/sources/claim-runs")
    sub.add_argument("--recompute", type=Path, required=True, help="registered Block 5 JSON with --member-detail")
    sub.add_argument("--out", type=Path, required=True, help="new JSON output path")
    sub.add_argument("--markdown", type=Path, required=True, help="new Markdown output path")
    sub.set_defaults(handler=phase_descriptives)
    for name, handler in (("h2-sens", h2_sens), ("quant-pair", quant_pair), ("x5-packwide", x5_packwide)):
        sub = subcommands.add_parser(name)
        sub.add_argument("analysis_dir", type=Path, help="released BYTES analysis output directory")
        sub.add_argument("--manifest", type=Path, required=True, help="matching released analysis manifest")
        sub.set_defaults(handler=handler)
        if handler in (h2_sens, x5_packwide):
            sub.add_argument("--bytes-source", type=Path, required=True, help="pinned BYTES analysis source checkout")
        if handler is h2_sens:
            sub.add_argument("--selection", default="primary", choices=("primary", "flagged-inclusive"))
            sub.add_argument("--basis", default=BASES[0], choices=BASES)
        if handler is x5_packwide:
            sub.add_argument("--markdown", type=Path, required=True, help="new Markdown table path (JSON on stdout)")
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    header = {"label": LABEL, "analysis": args.command}
    if args.handler is phase_descriptives:
        try:
            result = phase_descriptives(args)
            payload = json.dumps({**header, **result}, indent=2, allow_nan=False)
            write_new_outputs((args.out, payload + "\n"), (args.markdown, phase_descriptives_markdown(result)))
        except (OSError, ImportError, KeyError, TypeError, ValueError, ArithmeticError, AttributeError):
            print(PHASE_REFUSAL)
            return 2
        print(PHASE_CAPTION)
        return 0
    if args.handler is x5_packwide:
        try:
            if os.path.lexists(args.markdown):
                raise FileExistsError(f"Markdown output already exists: {args.markdown}")
            result = x5_packwide(args)
            payload = json.dumps({**header, **result}, indent=2, allow_nan=False)
            write_new_outputs((args.markdown, packwide_markdown(result)))
        except ExactReplayMismatch:
            print(PACKWIDE_REFUSAL)
            return 2
        except (OSError, ImportError, KeyError, TypeError, ValueError, ArithmeticError, AttributeError, SyntaxError) as exc:
            print(f"X5 failed (analysis {args.analysis_dir}, manifest {args.manifest}, "
                  f"BYTES source {args.bytes_source}, Markdown {args.markdown}): {exc}", file=sys.stderr)
            return 1
        print(payload)
        return 0
    try:
        result = args.handler(args)
        payload = json.dumps({**header, **result}, indent=2, allow_nan=False)
    except (OSError, ImportError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        print(json.dumps({**header, "status": "refused", "reason": str(exc)}, allow_nan=False))
        return 2
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
