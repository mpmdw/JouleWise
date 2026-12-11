#!/usr/bin/env python3
"""Compare two post hoc BYTES rules on the released stage-2 inputs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ESTIMATOR_SHA256 = "18582818c7e03bad148b54dce8b8d60a62e2ffc5597e701ae3ab0418dffc0a71"
LABEL = "BYTES post hoc rule sensitivity"
STEM = "bytes_posthoc_rule_sensitivity"
PRIMARY = ("primary", "gross primary")
VARIANTS = ("registered", "A", "B", "A+B")
DESCRIPTIONS = {
    "registered": "Registered",
    "A": "A: DC input from the meter alone (no battery term, battery edge allowance or battery-reading requirement)",
    "B": ("B: Qwen3-8B-8bit dropped (H1 family 18 per boundary; H2 divisors as available; "
          "8, 8, 10 when every interval is available)"),
    "A+B": "A+B: both",
}
RELEASE_MISMATCH = "registered line does NOT match the release"


def _program_provenance():
    def git_value(*args):
        try:
            return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True,
                                           stderr=subprocess.PIPE).rstrip("\n")
        except (OSError, subprocess.CalledProcessError):
            return f"unavailable (git {args[0]} failed)"

    return {"program_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "program_git_commit": git_value("rev-parse", "HEAD"),
            "program_git_status": git_value("status", "--porcelain", "--",
                                            "scripts/bytes_posthoc_rule_sensitivity.py", "joulewise/")}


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


def _load(ba, exports, manifest, key_dir, *, fit_key_dir=None, meter_only=False):
    def read_stage(stage, directory, label):
        try:
            return ba.load_records(exports, manifest, stage=stage, key_dir=directory)
        except ba.AnalysisError as exc:
            if str(exc).startswith("configuration still blinded:"):
                raise ba.AnalysisError(f"{label} key directory {directory}: {exc}") from exc
            raise

    def read():
        return (read_stage("fit", fit_key_dir or key_dir, "fit"),
                read_stage("heldout", key_dir, "held-out"))

    if not meter_only:
        return read()

    battery_data = ba._battery_stream_data

    def zero_battery_power(stream):
        _, _, interval = battery_data(stream)
        # Use the cable meter's clock so absent SMC polls cannot veto its energy.
        return stream.host_ns, [0.0] * len(stream.host_ns), interval

    # Both science runs and whole-request NEG-8 references use this input.
    # Preserve the meter samples and the SMC assist markers.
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


def _differences(expected, actual, field=""):
    """Yield field paths and relative sizes for unequal JSON leaves."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in dict.fromkeys((*expected, *actual)):
            path = f"{field}.{key}" if field else key
            if key not in expected or key not in actual:
                yield path, None
            else:
                yield from _differences(expected[key], actual[key], path)
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            yield f"{field}.length", None
        for i, (before, after) in enumerate(zip(expected, actual)):
            yield from _differences(before, after, f"{field}[{i}]")
    elif type(expected) is not type(actual) or expected != actual:
        relative = None
        if type(expected) in (int, float) and type(actual) in (int, float):
            scale = max(abs(expected), abs(actual))
            relative = abs(expected - actual) / scale if scale else 0.0
        yield field, relative


def _difference_summary(differences):
    return {"first_differing_field": differences[0][0],
            "largest_relative_difference": max((v for _, v in differences if v is not None), default=None)}


def _verify_fit(ba, frozen, registered_fit, replay_fit, manifest):
    fields = ("model", "boundary", "status", "e", "lower", "upper", "time", "n_passes")
    expected = {"fit_points": [{k: p.get(k) for k in fields} for p in registered_fit],
                "rival_lines": [r for r in frozen["rival_lines"] if _primary(r)],
                "H1_checks": frozen["H1_checks"]}
    actual = {"fit_points": [{k: p.get(k) for k in fields} for p in replay_fit],
              "rival_lines": ba.frozen_predictions(replay_fit, manifest)["rival_lines"],
              "H1_checks": ba.h1_checks(manifest)}
    differences = list(_differences(expected, actual))
    if differences:
        summary = _difference_summary(differences)
        relative = summary["largest_relative_difference"]
        size = f"{relative:.17g}" if relative is not None else "unavailable (no differing numeric pair)"
        raise ba.AnalysisError("primary fit replay does not match the registered commitment "
                               f"(first differing field {summary['first_differing_field']}; "
                               f"largest relative difference {size})")


def _release_differences(ba, registered, path, expected_cells, no_lines=frozenset()):
    # Stage 2 omits a computed held-out point when the committed fit lines
    # are absent. Its replay placeholder still belongs in the sensitivity TSV.
    replay_h1 = {key: row for key, row in registered["h1"].items()
                 if not (key[1] in no_lines and row["word"] is None
                         and row.get("reason") == "H1 requires complete fit cells")}
    exempt_cells = registered["h1"].keys() - replay_h1.keys()
    exempt_boundaries = {boundary for _, boundary in exempt_cells}
    expected_cells = expected_cells - exempt_cells

    def read_release(name):
        try:
            return ba.read_json(path / name)
        except FileNotFoundError as exc:
            raise ValueError(f"file not found: {path / name}") from exc

    def index(rows, keys, fields):
        indexed = {}
        for row in rows:
            key = tuple(row[k] for k in keys)
            if key in indexed:
                raise ValueError(f"duplicate released row for {key}")
            indexed[key] = {field: row.get(field) for field in fields}
        return indexed

    try:
        released_h1 = index((r for r in read_release("h1.json")
                             if _primary(r) and r["role"] == "heldout" and not r["description_only"]),
                            ("model", "boundary"), ("word", "checks"))
        released_moe = index((r for r in read_release("moe.json") if _primary(r)),
                             ("boundary",), ("answer",))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [{"row": "release", "reason": str(exc), "largest_relative_difference": None}]

    def compare_rows(expected, released, replay, kind, fields):
        for key in sorted(expected | set(released) | set(replay)):
            entry = {"row": kind, "boundary": key[-1]}
            if kind == "H1":
                entry["model"] = key[0]
            if key not in expected or key not in released or key not in replay:
                yield {**entry, "reason": "row coverage differs", "largest_relative_difference": None}
                continue
            actual = {field: replay[key].get(field) for field in fields}
            differences = list(_differences(released[key], actual))
            if differences:
                yield {**entry, **_difference_summary(differences),
                       "released": released[key], "replayed": actual}

    differences = []
    if exempt_boundaries:
        try:
            unavailable = {r["boundary"] for r in read_release("unavailable.json") if _primary(r)}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            unavailable = set()
            unavailable_error = str(exc)
        else:
            unavailable_error = None
        released_boundaries = {boundary for _, boundary in released_h1}
        for boundary in sorted(exempt_boundaries):
            entry = {"row": "H1", "boundary": boundary, "largest_relative_difference": None}
            if boundary in released_boundaries:
                differences.append({**entry, "reason": "exempt boundary has released H1 rows"})
            if boundary not in unavailable:
                reason = "exempt boundary missing from released unavailable.json"
                if unavailable_error:
                    reason += f": {unavailable_error}"
                differences.append({**entry, "reason": reason})

    released_h1 = {key: row for key, row in released_h1.items() if key not in exempt_cells}
    differences.extend(compare_rows(expected_cells, released_h1, replay_h1, "H1", ("word", "checks")))
    differences.extend(compare_rows({(b,) for b in ba.BOUNDARIES}, released_moe,
                                    {(b,): r for b, r in registered["moe"].items()}, "MoE", ("answer",)))
    if not any(row["word"] is not None for row in registered["h1"].values()):
        differences.append({"row": "H1", "reason": "no held-out H1 words resolved; 0 compared",
                            "largest_relative_difference": None})
    return differences


def _dc_availability(fit, heldout):
    runs, references = {}, {}
    for stage, rows in (("fit", fit), ("heldout", heldout)):
        sessions = {}
        for row in rows:
            session = row["session_id"]
            runs[stage, session, row["run_id"]] = row["meter"] is not None
            sessions[session] = row.get("neg8_inputs", {})
        for session, neg8 in sessions.items():
            for reference in neg8.get("references", []):
                references[stage, session, reference["run_id"]] = "DC input" in reference
    return runs, references


def _availability_changes(control, variant):
    # Compare the same units where present in both rosters and count each
    # request once even when it is used at both stages.
    counts = []
    for before, after in zip(control, variant):
        common = before.keys() & after.keys()
        counts.append((len({key[1:] for key in common if before[key] != after[key]}),
                       len({key[1:] for key in common})))
    return counts


def _word_counts(rows):
    return {"compared": sum(r["word_changed"] is not None for r in rows),
            "changed": sum(r["word_changed"] is True for r in rows),
            "word_on_one_line_only": sum(r["word_on_one_line_only"] for r in rows)}


def compare(exports, manifest_path, key_dir, predictions_path, released_stage2, *, fit_key_dir=None):
    provenance = _program_provenance()
    ba = load_estimator()
    manifest = ba.validate_manifest(ba.read_json(manifest_path))
    if {m["model"] for m in manifest["models"]} != ba.REGISTERED_MODELS:
        raise ba.AnalysisError("registered comparison requires the full ten-model roster")
    frozen, predictions_sha256 = ba.read_predictions(predictions_path, manifest)
    if frozen["bytes_analysis_sha256"] != ESTIMATOR_SHA256:
        raise ba.AnalysisError("fit commitment must use the registered estimator digest")

    fit_records, heldout_records = _load(ba, exports, manifest, key_dir, fit_key_dir=fit_key_dir)
    registered_fit = [point for point in frozen["fit_points"] if _primary(point)]
    replay_fit = _points(ba, fit_records, manifest)
    _verify_fit(ba, frozen, registered_fit, replay_fit, manifest)

    registered = _evaluate(ba, registered_fit, _points(ba, heldout_records, manifest), frozen)
    expected_cells = {(m["model"], b) for m in manifest["models"] if m["role"] == "heldout" for b in ba.BOUNDARIES}
    no_lines = {row["boundary"] for row in frozen["rival_lines"] if _primary(row) and row["lines"] is None}
    release_differences = _release_differences(ba, registered, released_stage2, expected_cells, no_lines)
    meter_fit, meter_heldout = _load(ba, exports, manifest, key_dir, fit_key_dir=fit_key_dir, meter_only=True)
    dropped_model = ba.DROPPABLE_MODEL
    smaller = ba.validate_manifest({**manifest, "models": [m for m in manifest["models"]
                                                           if m["model"] != dropped_model]})

    def counterfactual(fit_rows, heldout_rows, roster):
        fit = _points(ba, fit_rows, roster)
        heldout = _points(ba, heldout_rows, roster)
        return _evaluate(ba, fit, heldout, ba.frozen_predictions(fit, roster))

    heldout_smaller = [r for r in heldout_records if r["model"] != dropped_model]
    meter_heldout_smaller = [r for r in meter_heldout if r["model"] != dropped_model]
    results = {
        "registered": registered,
        "A": counterfactual(meter_fit, meter_heldout, manifest),
        "B": counterfactual(fit_records, heldout_smaller, smaller),
        "A+B": counterfactual(meter_fit, meter_heldout_smaller, smaller),
    }
    _verify_rails(results["registered"], results["A"])
    _verify_rails(results["B"], results["A+B"])

    availability = {
        "registered": _dc_availability(fit_records, heldout_records),
        "A": _dc_availability(meter_fit, meter_heldout),
        "B": _dc_availability(fit_records, heldout_smaller),
        "A+B": _dc_availability(meter_fit, meter_heldout_smaller),
    }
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
                           "result": after, "word_changed": changed,
                           "word_on_one_line_only": (before["word"] is None) != (after["word"] is None)})
        counts = _word_counts(h1)
        (runs_changed, runs_compared), (refs_changed, refs_compared) = _availability_changes(
            availability["registered"], availability[name])
        variants[name] = {
            "description": DESCRIPTIONS[name],
            "h1_checks_per_boundary": result["h1_checks_per_boundary"],
            "h2_primary_intervals": result["h2_primary_intervals"],
            "h1_words_compared": counts["compared"],
            "h1_words_changed": counts["changed"],
            "h1_words_on_one_line_only": counts["word_on_one_line_only"],
            "h1_words_by_boundary": {b: _word_counts([r for r in h1 if r["boundary"] == b])
                                     for b in ba.BOUNDARIES},
            "runs_dc_availability_changed": runs_changed,
            "runs_dc_availability_compared": runs_compared,
            "references_dc_availability_changed": refs_changed,
            "references_dc_availability_compared": refs_compared,
            "h1": h1,
            "moe": [{"boundary": boundary, "registered": registered["moe"][boundary],
                     "result": result["moe"][boundary],
                     "answer_changed": registered["moe"][boundary]["answer"] != result["moe"][boundary]["answer"]}
                    for boundary in ba.BOUNDARIES],
        }
    release_max = max((d["largest_relative_difference"] for d in release_differences
                       if d["largest_relative_difference"] is not None), default=None)
    label = f"{LABEL} — {RELEASE_MISMATCH}" if release_differences else LABEL
    return {"label": label, "synthetic": manifest.get("synthetic") is True,
            "selection": PRIMARY[0], "basis": PRIMARY[1], "estimator_sha256": ESTIMATOR_SHA256,
            **provenance, "manifest_sha256": ba.digest(manifest), "python": sys.version.split()[0],
            "predictions_sha256": predictions_sha256, "rails_meter_only_verified": True,
            "registered_matches_released_stage2": not release_differences,
            "released_stage2_largest_relative_difference": release_max,
            "released_stage2_differences": release_differences, "variants": variants}


def _printed_interval(check, center, lower, upper):
    return f"{check[center]:.6f} [{check[lower]:.6f}, {check[upper]:.6f}]"


def tsv_rows(report):
    for variant in VARIANTS:
        data = report["variants"][variant]
        common = {"label": report["label"], "synthetic": report["synthetic"], "variant": variant,
                  "variant_description": data["description"]}
        for row in data["h1"]:
            cells = {"row": "H1", "model": row["model"], "boundary": row["boundary"],
                     "word_changed": row["word_changed"], "word_on_one_line_only": row["word_on_one_line_only"]}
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
                   "answer_changed": row["answer_changed"],
                   "registered_word": row["registered"]["answer"], "word": row["result"]["answer"],
                   "registered_reason": row["registered"].get("reason"), "reason": row["result"].get("reason")}
        for boundary, counts in data["h1_words_by_boundary"].items():
            yield {**common, "row": "summary", "boundary": boundary, "h1_words_changed": counts["changed"],
                   "h1_words_compared": counts["compared"], "h1_words_on_one_line_only": counts["word_on_one_line_only"],
                   "h1_checks_per_boundary": data["h1_checks_per_boundary"],
                   "h2_primary_intervals": data["h2_primary_intervals"].get(boundary)}
        yield {**common, "row": "summary", "boundary": "all three", "h1_words_changed": data["h1_words_changed"],
               "h1_words_compared": data["h1_words_compared"],
               "h1_words_on_one_line_only": data["h1_words_on_one_line_only"],
               "h1_checks_per_boundary": data["h1_checks_per_boundary"],
               "runs_dc_availability_changed": data["runs_dc_availability_changed"],
               "runs_dc_availability_compared": data["runs_dc_availability_compared"],
               "references_dc_availability_changed": data["references_dc_availability_changed"],
               "references_dc_availability_compared": data["references_dc_availability_compared"]}
    for diff in report["released_stage2_differences"]:
        yield {"label": report["label"], "synthetic": report["synthetic"], "row": "release difference",
               "boundary": diff.get("boundary"), "model": diff.get("model"), "reason": diff.get("reason"),
               "first_differing_field": diff.get("first_differing_field"),
               "largest_relative_difference": diff["largest_relative_difference"]}


def write_results(out_dir, report):
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    columns = ["label", "synthetic", "variant", "variant_description", "row", "model", "boundary",
               "registered_word", "word", "word_changed", "word_on_one_line_only", "answer_changed",
               "h1_words_changed", "h1_words_compared", "h1_words_on_one_line_only",
               "h1_checks_per_boundary", "h2_primary_intervals", "runs_dc_availability_changed",
               "runs_dc_availability_compared", "references_dc_availability_changed",
               "references_dc_availability_compared", "first_differing_field", "largest_relative_difference"]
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
    parser.add_argument("--fit-key-dir", type=Path, help="stage-1 released key directory (defaults to --key-dir)")
    parser.add_argument("--predictions", type=Path, required=True, help="registered fit predictions with SHA-256 sidecar")
    parser.add_argument("--released-stage2", type=Path, required=True,
                        help="released directory with h1.json, moe.json and unavailable.json")
    parser.add_argument("--out-dir", type=Path, required=True, help="fresh or empty output directory")
    args = parser.parse_args(argv)
    try:
        if args.out_dir.exists() and (not args.out_dir.is_dir() or any(args.out_dir.iterdir())):
            raise ValueError("--out-dir must be fresh or empty")
        fit_key_dir = args.fit_key_dir.resolve() if args.fit_key_dir is not None else None
        report = compare(args.export, args.manifest, args.key_dir.resolve(), args.predictions,
                         args.released_stage2, fit_key_dir=fit_key_dir)
        write_results(args.out_dir, report)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"{LABEL} refused: {exc}", file=sys.stderr)
        return 1
    if not report["registered_matches_released_stage2"]:
        print(f"{LABEL}: {RELEASE_MISMATCH}; see {args.out_dir}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
