#!/usr/bin/env python3
"""Compare two post hoc BYTES rules on the released stage-2 inputs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ESTIMATOR_SHA256 = "18582818c7e03bad148b54dce8b8d60a62e2ffc5597e701ae3ab0418dffc0a71"
LABEL = "BYTES post hoc rule sensitivity"
STEM = "bytes_posthoc_rule_sensitivity"
PRIMARY = ("primary", "gross primary")
VARIANTS = ("registered", "A", "B", "A+B")


def load_estimator():
    path = ROOT / "joulewise/bytes_analysis.py"
    if hashlib.sha256(path.read_bytes()).hexdigest() != ESTIMATOR_SHA256:
        raise ValueError("frozen BYTES estimator SHA-256 differs from registration section 13")
    if __package__ in (None, ""):
        sys.path.insert(0, str(ROOT))
    from joulewise import bytes_analysis

    if Path(bytes_analysis.__file__).resolve() != path:
        raise ValueError("imported BYTES estimator is outside this checkout")
    return bytes_analysis


def _primary(row):
    return (row["selection"], row["basis"]) == PRIMARY


def _load(ba, exports, manifest, key_dir, *, meter_only=False):
    def read():
        return tuple(ba.load_records(exports, manifest, stage=stage, key_dir=key_dir)
                     for stage in ("fit", "heldout"))

    if not meter_only:
        return read()

    battery_data = ba._battery_stream_data

    def zero_battery_power(stream):
        times, watts, interval = battery_data(stream)
        return times, [0.0] * len(watts), interval

    # Both science runs and whole-request NEG-8 references use this input.
    # Keep the original poll coverage, meter stream, and assist markers.
    with patch.object(ba, "_battery_stream_data", zero_battery_power):
        return read()


def _points(ba, records, manifest):
    return [point for point in ba.combine_passes(ba.reduce_models(records, manifest))
            if _primary(point)]


def _evaluate(ba, fit, heldout, frozen):
    points = fit + heldout
    primary_frozen = {**frozen, "rival_lines": [row for row in frozen["rival_lines"] if _primary(row)]}
    result = ba.evaluate(points, primary_frozen)
    verdicts = {(r["model"], r["boundary"]): r for r in result["h1"]
                if r["role"] == "heldout" and not r["description_only"]}
    h1 = {}
    for point in heldout:
        key = point["model"], point["boundary"]
        row = verdicts.get(key, {})
        if "word" in row:
            h1[key] = {"status": "computed", "word": row["word"], "checks": row["checks"]}
        else:
            passes = point["passes"]
            missing = passes and all(p["status"] == "missing" for p in passes)
            h1[key] = {"status": "missing" if missing else "unavailable", "word": None,
                       "reason": ("withheld rows missing" if missing else
                                  row.get("reason", "H1 requires complete fit cells"))}
    moe = {r["boundary"]: {k: v for k, v in r.items()
                           if k not in ("boundary", "basis", "selection")} for r in result["moe"]}
    h2_sizes = {r["boundary"]: r["k"] for r in result["h2"] if not r["description_only"]}
    return {"h1": h1, "moe": moe, "h1_checks_per_boundary": frozen["H1_checks"],
            "h2_primary_intervals": h2_sizes}


def _verify_rails(control, meter_only):
    def rails(result):
        return {key: row for key, row in result["h1"].items() if key[1] == "rails"}, result["moe"]["rails"]

    if rails(control) != rails(meter_only):
        raise ValueError("meter-only calculation changed a rails H1 result or MoE answer")


def compare(exports, manifest_path, key_dir, predictions_path):
    ba = load_estimator()
    manifest = ba.validate_manifest(ba.read_json(manifest_path))
    if {m["model"] for m in manifest["models"]} != ba.REGISTERED_MODELS:
        raise ba.AnalysisError("registered comparison requires the full ten-model roster")
    frozen, predictions_sha256 = ba.read_predictions(predictions_path, manifest)
    if frozen["bytes_analysis_sha256"] != ESTIMATOR_SHA256:
        raise ba.AnalysisError("fit commitment must use the registered estimator digest")

    fit_records, heldout_records = _load(ba, exports, manifest, key_dir)
    registered_fit = [point for point in frozen["fit_points"] if _primary(point)]
    replay_fit = _points(ba, fit_records, manifest)
    fit_fields = ("model", "boundary", "status", "e", "lower", "upper", "time", "n_passes")
    if ([tuple(p.get(k) for k in fit_fields) for p in registered_fit] !=
            [tuple(p.get(k) for k in fit_fields) for p in replay_fit] or
            [r for r in frozen["rival_lines"] if _primary(r)] !=
            ba.frozen_predictions(replay_fit, manifest)["rival_lines"] or
            frozen["H1_checks"] != ba.h1_checks(manifest)):
        raise ba.AnalysisError("primary fit replay does not match the registered commitment")

    registered = _evaluate(ba, registered_fit, _points(ba, heldout_records, manifest), frozen)
    meter_fit, meter_heldout = _load(ba, exports, manifest, key_dir, meter_only=True)
    dropped_model = ba.DROPPABLE_MODEL
    smaller = ba.validate_manifest({**manifest, "models": [m for m in manifest["models"]
                                                           if m["model"] != dropped_model]})

    def counterfactual(fit_rows, heldout_rows, roster):
        fit = _points(ba, fit_rows, roster)
        heldout = _points(ba, heldout_rows, roster)
        return _evaluate(ba, fit, heldout, ba.frozen_predictions(fit, roster))

    results = {
        "registered": registered,
        "A": counterfactual(meter_fit, meter_heldout, manifest),
        "B": counterfactual(fit_records, [r for r in heldout_records if r["model"] != dropped_model], smaller),
        "A+B": counterfactual(meter_fit, [r for r in meter_heldout if r["model"] != dropped_model], smaller),
    }
    _verify_rails(results["registered"], results["A"])
    _verify_rails(results["B"], results["A+B"])

    variants = {}
    for name, result in results.items():
        h1 = []
        for model in manifest["models"]:
            if model["role"] != "heldout":
                continue
            for boundary in ba.BOUNDARIES:
                key = model["model"], boundary
                unavailable = {"status": "unavailable", "word": None, "reason": "no model point"}
                before = registered["h1"].get(key, unavailable)
                after = ({"status": "dropped", "word": None} if name in ("B", "A+B")
                         and model["model"] == dropped_model else result["h1"].get(key, unavailable))
                changed = (before["word"] != after["word"]
                           if before["word"] is not None and after["word"] is not None else None)
                h1.append({"model": model["model"], "boundary": boundary, "registered": before,
                           "result": after, "word_changed": changed})
        variants[name] = {
            "h1_checks_per_boundary": result["h1_checks_per_boundary"],
            "h2_primary_intervals": result["h2_primary_intervals"],
            "h1_words_compared": sum(row["word_changed"] is not None for row in h1),
            "h1_words_changed": sum(row["word_changed"] is True for row in h1),
            "h1": h1,
            "moe": [{"boundary": boundary, "registered": registered["moe"][boundary],
                     "result": result["moe"][boundary]} for boundary in ba.BOUNDARIES],
        }
    return {"label": LABEL, "synthetic": manifest.get("synthetic") is True,
            "selection": PRIMARY[0], "basis": PRIMARY[1], "estimator_sha256": ESTIMATOR_SHA256,
            "predictions_sha256": predictions_sha256, "rails_meter_only_verified": True, "variants": variants}


def _printed_interval(check, center, lower, upper):
    return f"{check[center]:.6f} [{check[lower]:.6f}, {check[upper]:.6f}]"


def tsv_rows(report):
    for variant in VARIANTS:
        data = report["variants"][variant]
        common = {"label": report["label"], "synthetic": report["synthetic"], "variant": variant}
        for row in data["h1"]:
            cells = {"row": "H1", "model": row["model"], "boundary": row["boundary"],
                     "word_changed": row["word_changed"]}
            for prefix, side in (("registered_", row["registered"]), ("", row["result"])):
                cells.update({prefix + k: side.get(k) for k in ("word", "status", "reason")})
                for i, check in enumerate(side.get("checks", [])):
                    if i == 0:
                        cells[prefix + "measured"] = _printed_interval(
                            check, "measured", "measured_lower", "measured_upper")
                    hypothesis = prefix + check["hypothesis"]
                    cells[hypothesis] = _printed_interval(check, "predicted", "prediction_lower", "prediction_upper")
                    cells[hypothesis + "_consistent"] = check["consistent"]
                    ratio = check["log_ratio"]
                    cells[hypothesis + "_log_ratio"] = f"{ratio:.4f}" if ratio is not None else check["log_status"]
            yield {**common, **cells}
        for row in data["moe"]:
            yield {**common, "row": "MoE", "boundary": row["boundary"],
                   "registered_word": row["registered"]["answer"], "word": row["result"]["answer"],
                   "registered_reason": row["registered"].get("reason"), "reason": row["result"].get("reason")}
        yield {**common, "row": "summary", "h1_words_changed": data["h1_words_changed"],
               "h1_words_compared": data["h1_words_compared"]}


def write_results(out_dir, report):
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    columns = ["label", "synthetic", "variant", "row", "model", "boundary", "registered_word", "word",
               "word_changed", "h1_words_changed", "h1_words_compared"]
    for field in ("status", "reason", "measured", "bytes", "resident", "time"):
        columns += ["registered_" + field, field]
        if field in ("bytes", "resident", "time"):
            for suffix in ("_consistent", "_log_ratio"):
                columns += ["registered_" + field + suffix, field + suffix]
    # Publish the two files together in a fresh or empty directory.
    with TemporaryDirectory(dir=out_dir.parent) as staging:
        staged = Path(staging)
        with (staged / (STEM + ".tsv")).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, columns, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(tsv_rows(report))
        (staged / (STEM + ".json")).write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        staged.rename(out_dir)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, nargs="+", required=True, help="stage-2 export directories")
    parser.add_argument("--manifest", type=Path, required=True, help="committed campaign analysis manifest")
    parser.add_argument("--key-dir", type=Path, required=True, help="stage-2 released key directory")
    parser.add_argument("--predictions", type=Path, required=True, help="registered fit predictions with SHA-256 sidecar")
    parser.add_argument("--out-dir", type=Path, required=True, help="fresh or empty output directory")
    args = parser.parse_args(argv)
    try:
        report = compare(args.export, args.manifest, args.key_dir.resolve(), args.predictions)
        write_results(args.out_dir, report)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"{LABEL} refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
