#!/usr/bin/env python3
"""Generate the RL-245 commitment and addendum from frozen lines and OOS bytes."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import bytes_oos_common as oos

RULES = oos.CONFIG / "addendum-rules.md"
WORDING_END = b"<!-- End of RL-245 B.3. -->\n"
RULED_WORDING_SHA = "8f250ac30eca69c92e12d48460df6b8e87fcd52fe2676cf8bcd6143b5f3581df"
TEMPLATES = oos.CONFIG / "RL-245-B.3.md"


def git_blob(repo, commit, path):
    try:
        data = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}"],
                              capture_output=True, check=True)
    except subprocess.CalledProcessError:
        raise oos.Refused("git_blob_unavailable") from None
    return data.stdout


def reference_summary(by_session):
    """Project the two description fields frozen by neg8_inputs."""
    if not isinstance(by_session, dict) or not by_session:
        return None
    result = {}
    for session_id, refs in by_session.items():
        boundaries = refs.get("boundaries", {})
        for boundary in oos.BOUNDARIES:
            row = boundaries.get(boundary, {})
            if not (oos.finite(row.get("energy_j")) and oos.finite(row.get("duration_s"))):
                return None
            result.setdefault(session_id, {})[boundary] = {k: row[k] for k in ("energy_j", "duration_s")}
    return result


def read_lines(stage1):
    oos.require(stage1["schema"] == "joulewise.bytes_predictions.v1"
                and stage1["bytes_analysis_sha256"] == oos.ESTIMATOR_SHA and stage1["H1_checks"] == 21,
                "stage1_identity")
    groups = {tuple(row[k] for k in oos.GROUP_FIELDS): row["lines"] for row in stage1["rival_lines"]}
    oos.require(set(groups) == set(oos.GROUPS) and len(stage1["rival_lines"]) == len(groups), "stage1_groups")
    for lines in groups.values():
        if lines is None:
            continue
        oos.require(set(lines) == set(oos.HYPOTHESES), "stage1_hypotheses")
        for item in lines.values():
            oos.require(set(item) == {"line", "corners"} and len(item["corners"]) == 8
                        and all(len(coeff) == 2 and all(map(oos.finite, coeff))
                                for coeff in [item["line"], *item["corners"]]), "stage1_coefficients")
    return groups


def planned_groups(estimator, stage1, manifest):
    groups = read_lines(stage1)
    planned = []
    for labels in oos.GROUPS:
        lines = groups[labels]
        entry = dict(zip(oos.GROUP_FIELDS, labels))
        if lines is None:
            planned.append({**entry, "status": "no_prediction"})
            continue
        rows = {}
        for model in manifest["models"]:
            rows[model["model"]] = {}
            b, r = oos.predictors(model)
            # h1_point needs a complete shape. The zero fields are dummy inputs,
            # and no time prediction, overlap, or measured field is emitted.
            point = {"bytes": b, "resident": r, "time": 0.0, "e": 0.0, "lower": 0.0, "upper": 0.0}
            checks = estimator.h1_point(lines, point)["checks"]
            for check in checks[:2]:
                hypothesis = check["hypothesis"]
                x = point[hypothesis]
                predicted = estimator.predict(lines[hypothesis]["line"], x)
                oos.require(predicted == check["predicted"], "prediction_mismatch")
                values = {k: check[k] for k in ("predicted", "prediction_lower", "prediction_upper")}
                rows[model["model"]][hypothesis] = {
                    "x_GB": x, "per_pass_j": values,
                    "per_request_j": {k: v * estimator.DECODE_STEPS for k, v in values.items()},
                }
        planned.append({**entry, "status": "committed", "models": rows,
                        "time": {**lines["time"], "x": "two-pass mean measured decode time / 512",
                                 "formula": "intercept + slope * x; envelope uses min/max of all eight corners"}})
    return planned


def commitment(estimator, stage1, manifest, *, sources):
    oos.validate_manifest(manifest)
    oos.require(estimator.h1_checks(manifest) == 15, "manifest_family")
    return {
        "schema": oos.PREDICTION_SCHEMA, "H1_checks": 15, "sources": sources,
        "headline": {"selection": "primary", "basis": "gross primary", "boundaries": list(oos.BOUNDARIES)},
        "pack_order": [oos.pack_id(number, p) for number, p, _ in oos.pack_order(manifest["substitution"])],
        "end_t0_before": oos.END_T0_BEFORE, "cutoff": oos.CUTOFF,
        "D6_reference_fields_present": reference_summary(stage1.get("neg8_inputs")) is not None,
        "models": [{k: row[k] for k in ("model", "role", "moe", "kv_sha256", "headers_sha256", "fixture_sha256")}
                   for row in manifest["models"]],
        "groups": planned_groups(estimator, stage1, manifest),
    }


def render_addendum(predictions, manifest, rules, templates, operational):
    gemma = None
    lines = ["## Committed roster and headline predictions", "", "| Model | Vendor | Release | Format | k/E | W (bytes) | R (bytes) | KV (bytes) | W/R | Wrapper share of W / R |",
             "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in manifest["models"]:
        ratio = f"{row['experts_per_tok']}/{row['num_experts']}" if row["moe"] else "dense"
        disclosure = row["classification"]
        lines.append(f"| {row['model']} | {row['vendor']} | {row['release_month']} | {row['bits']}-bit affine | "
                     f"{ratio} | {row['W_bytes']} | {row['R_bytes']} | {row['KV_bytes']} | {row['W_over_R']:.6f} | "
                     f"{disclosure['W_share']:.2%} / {disclosure['R_share']:.2%} |")
        if "gemma4_cache" in row:
            gemma = row["gemma4_cache"]
    lines += ["", "| Boundary | Model | Line | J/pass | Lower | Upper |",
              "| --- | --- | --- | ---: | ---: | ---: |"]
    for group in predictions["groups"]:
        if (group["selection"], group["basis"]) != ("primary", "gross primary"):
            continue
        boundary = group["boundary"]
        if group["status"] == "no_prediction":
            lines.append(f"| {boundary} | — | Unavailable | — | — | — |")
            continue
        for name, checks in group["models"].items():
            for hypothesis, check in checks.items():
                j = check["per_pass_j"]
                lines.append(f"| {boundary} | {name} | {hypothesis} | {j['predicted']!r} | "
                             f"{j['prediction_lower']!r} | {j['prediction_upper']!r} |")
    lines += ["", f"D6 reference fields present in stage 1: {predictions['D6_reference_fields_present']}.", ""]
    if gemma is not None:
        lines += [f"Gemma 4's frozen rule gives {gemma['KV_bytes_by_rule']} KV bytes. Its sliding layers "
                  f"account for {gemma['excess_percent_of_b']:.6f}% of b in excess under that rule.", ""]
    lines += ["## Precommitment records", "",
              f"- Previous MBP loads outside the repository record: {operational['prior_mbp_loads']}",
              f"- Router comparison and ignored configuration keys: {operational['router_findings']}",
              "- C4 file and runtime identity digests are pinned in the OOS manifest from the KV-gap receipts.",
              f"- KV census and timings: `{predictions['sources']['kv_gap_sha256']}`",
              f"- Stage-1 predictions SHA-256: `{predictions['sources']['stage1_sha256']}`", ""]
    return rules.rstrip() + b"\n\n" + ("\n".join(lines) + "\n").encode() + templates


def registration_text():
    rules = (oos.ROOT / RULES).read_bytes()
    templates = (oos.ROOT / TEMPLATES).read_bytes()
    oos.require(templates.endswith(WORDING_END)
                and oos.sha(templates.removesuffix(WORDING_END)) == RULED_WORDING_SHA, "ruling_wording_mismatch")
    return rules, templates


def draft_text(rules, templates):
    header, tail = rules.split(b"\n", 1)
    status = (b"\n\n**Builder draft.** The lead generates the commitment from the real KV records "
              b"and the frozen lines after the precommitment checks. This draft contains the registered "
              b"procedure and fixed wording; the production prediction file and headline table are pending.\n")
    return header + status + tail.rstrip() + b"\n\n" + templates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if "--draft" in sys.argv[1:]:
        parser.add_argument("--draft", action="store_true")
        parser.add_argument("--out-root", required=True, type=Path)
        oos.add_commitment_options(parser)
        args = parser.parse_args()
        oos.guard_commitment(args.out_root, args)
        raw = draft_text(*registration_text())
        oos.guard_commitment(args.out_root, args)
        oos.emit(args.out_root, {oos.ADDENDUM: raw}, check=args.check, exclusive=True)
        return
    parser.add_argument("--analysis-root", required=True, type=Path)
    parser.add_argument("--stage1", required=True, type=Path)
    parser.add_argument("--stage1-sha256", required=True, type=Path)
    parser.add_argument("--stage1-commit", required=True)
    parser.add_argument("--stage1-tree-path", default="docs/bytes/stage1/predictions.json")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--kv-gap", required=True, type=Path)
    parser.add_argument("--operational-record", required=True, type=Path)
    parser.add_argument("--out-root", required=True, type=Path)
    oos.add_commitment_options(parser)
    args = parser.parse_args()
    rules, templates = registration_text()
    draft = draft_text(rules, templates)
    oos.guard_commitment(args.out_root, args, draft=draft)
    commit = oos.hex_digest(args.stage1_commit, 40)
    stage_sha = oos.named_digest(args.stage1_sha256, args.stage1.name)
    stage1 = oos.checked_json(args.stage1, stage_sha)
    tree_path = args.stage1_tree_path
    oos.require(oos.sha(git_blob(args.analysis_root, commit, tree_path)) == stage_sha
                and args.stage1_sha256.read_bytes() == git_blob(
                    args.analysis_root, commit, str(Path(tree_path).with_suffix(".sha256"))),
                "stage1_record_mismatch")
    manifest_raw = args.manifest.read_bytes()
    manifest = oos.read_json(args.manifest)
    roster = oos.read_json(oos.ROOT / oos.CONFIG / "roster.json")["models"]
    oos.validate_manifest(manifest, roster)
    kv_gap_sha = oos.sha(args.kv_gap.read_bytes())
    kv_gap = oos.read_json(args.kv_gap)
    validate_kv_gap(kv_gap)
    oos.require(set(kv_gap["models"]) == {row["model_id"] for row in manifest["models"]}, "kv_roster")
    for row in manifest["models"]:
        kv_row = kv_gap["models"][row["model_id"]]
        oos.require(kv_row["kv_sha256"] == row["kv_sha256"] and oos.finite(kv_row["wall_s"])
                    and kv_row["wall_s"] > 5, "kv_receipt_binding")
        oos.hex_digest(row["model_artifact_sha256"])
        oos.hex_digest(row["runtime_identity_sha256"])
    operational = oos.read_json(args.operational_record)
    oos.require(all(isinstance(operational.get(k), str) and operational[k].strip()
                    for k in ("prior_mbp_loads", "router_findings")), "operational_record")
    sources = {"stage1_sha256": stage_sha, "stage1_commit": commit, "manifest_sha256": oos.sha(manifest_raw),
               "estimator_sha256": oos.ESTIMATOR_SHA, "registered_manifest_sha256": oos.REGISTERED_MANIFEST_SHA,
               "wrapper_sha256": oos.sha(Path(__file__).with_name("bytes_oos_manifest.py").read_bytes()),
               "prediction_script_sha256": oos.sha(Path(__file__).read_bytes()),
               "wording_sha256": RULED_WORDING_SHA, "rules_sha256": oos.sha(rules), "kv_gap_sha256": kv_gap_sha,
               "operational_sha256": oos.sha(args.operational_record.read_bytes())}
    predictions = commitment(oos.frozen_estimator(args.analysis_root), stage1, manifest, sources=sources)
    raw = oos.json_bytes(predictions)
    addendum = render_addendum(predictions, manifest, rules, templates, operational)
    oos.guard_commitment(args.out_root, args, draft=draft)
    oos.emit(args.out_root, {
        oos.PREDICTIONS: raw, oos.MANIFEST: manifest_raw,
        oos.PREDICTIONS.with_suffix(".sha256"): f"{oos.sha(raw)}  {oos.PREDICTIONS.name}\n".encode(),
        oos.ADDENDUM: addendum,
    }, check=args.check, exclusive=True, draft=draft)


def validate_kv_gap(record):
    oos.require(record["power_or_meter_capture"] is False and record["filler_or_n1_armed"] is False,
                "kv_capture_not_clear")
    oos.require(record["os_build"] == record["registered_os_build"], "kv_os_build")
    for when in ("before", "after"):
        oos.require(record[when]["capture_free"] is True, "kv_capture_not_clear")
        for digest in ("label_census_sha256", "process_listing_sha256"):
            oos.hex_digest(record[when][digest])


if __name__ == "__main__":
    try:
        main()
    except oos.Refused as exc:
        raise SystemExit(str(exc)) from None
