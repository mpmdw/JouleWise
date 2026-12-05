#!/usr/bin/env python3
"""RL-245 desk adapter. Write private output and a separate value-free release record."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import bytes_oos_common as oos
from scripts import bytes_oos_order as ordering
from scripts.bytes_oos_predict import reference_summary, read_lines, planned_groups

RELEASE_SCHEMA = "joulewise.bytes_oos_release_record.v1"
SESSION_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,119}")
MISSING_REASONS = frozenset(("clock_cutoff", "smoke_failed", "structural_refusal", "no_counting_session"))
FIXED_REFUSALS = frozenset((
    "frozen_source_digest_mismatch", "digest_mismatch", "invalid_digest", "invalid_digest_sidecar", "manifest_schema",
    "manifest_family", "manifest_moe_count", "manifest_config_keys", "manifest_cell", "manifest_bytes",
    "manifest_byte_arithmetic", "manifest_roster", "manifest_model_identity", "stage1_identity", "stage1_groups",
    "stage1_hypotheses", "stage1_coefficients", "predictions_schema", "predictions_family", "source_pins",
    "prediction_mismatch", "missing_reason", "session_identity", "capture_inventory", "capture_time",
    "session_pass", "session_binding", "session_pack", "registered_models_overlap",
    "registered_comparison", "d6_fields", "capture_receipts_missing", "first_capture_not_smoke",
    "capture_margin", "measurement_commit_predictions", "kv_capture_not_clear", "kv_os_build",
    "main_activity_gap", "activity_tip_mismatch", "main_artifact_missing_or_changed",
    "main_artifact_changed", "main_introduction_not_witnessed", "ordering_commit_unavailable",
    "invalid_activity_time", "release_binding", "release_contents", "frozen_fit_points",
    "oos_session_path", "oos_export_binding", "capture_receipt_binding",
))
OUTPUT_NAMES = ("oos_analysis_record.json", "oos_analysis_record.sha256", "release-record.json")


def labels(row):
    return tuple(row[k] for k in oos.GROUP_FIELDS)


def session_inputs(desktop, manifest, captures):
    specs = {oos.pack_id(number, p): (p, set(members))
             for number, p, members in oos.pack_order(manifest["substitution"])}
    ids = set()
    for cap in captures:
        identity = cap["session_id"]
        oos.require(isinstance(identity, str) and SESSION_RE.fullmatch(identity) and identity not in ids
                    and cap["kind"] in ("smoke", "session"), "session_identity")
        ids.add(identity)
        oos.require(cap["pack_id"] in specs, "session_pack")
        oos.require(type(cap["t0_epoch_s"]) is int and 0 < cap["t0_epoch_s"]
                    < ordering.epoch(oos.END_T0_BEFORE), "capture_time")
        oos.hex_digest(cap["measurement_commit"], 40)
    captured_sessions = {cap["session_id"]: cap for cap in captures if cap["kind"] == "session"}
    sessions = desktop["sessions"]
    used_packs = set()
    for session in sessions:
        pass_id = session["pass_id"]
        oos.require(type(pass_id) is int and pass_id in (1, 2), "session_pass")
        cap = captured_sessions.get(session["session_id"])
        oos.require(cap is not None and cap["pack_id"] == session["pack_id"]
                    and cap["pack_id"] not in used_packs, "session_binding")
        used_packs.add(cap["pack_id"])
        oos.require(specs[cap["pack_id"]][0] == pass_id, "session_pass")
    listed = desktop.get("missing_reasons", {})
    names = {row["model"] for row in manifest["models"]}
    oos.require(set(listed) <= names and all(code in MISSING_REASONS for code in listed.values()), "missing_reason")
    return sessions, specs


def capture_receipts(loop_root, stage_journal):
    """Read capture times and measurement commits from the native receipts."""
    loop = Path(loop_root).resolve()
    session_root = loop.parent / "sessions"
    paths = [(p, "session") for p in session_root.glob("*/session.json") if oos.OOS_SESSION.fullmatch(p.parent.name)]
    paths += [(p, "smoke") for p in (loop / "staging").glob("*/smoke/*/session.json")
              if oos.OOS_SESSION.fullmatch(p.parents[2].name)]
    native = {}
    for path, kind in paths:
        oos.require(path.resolve() == path, "capture_receipt_binding")
        receipt = oos.read_json(path)
        sid = receipt["session_id"]
        pack = receipt["campaign_id"]
        oos.require(receipt["packs"] == [pack] and Path(receipt["paths"]["loop"]).resolve() == loop
                    and re.fullmatch(r"r\d+-" + re.escape(pack) +
                                     r"(?:-n\d+)?(?:-a\d+)?(?:-smoke-\d+(?:-n\d+)?)?", sid),
                    "capture_receipt_binding")
        if kind == "smoke":
            oos.require(receipt["smoke"] and sid == path.parents[2].name and re.fullmatch(
                r"r\d+-" + re.escape(pack) + r"(?:-n\d+)?(?:-a\d+)?-smoke-\d+(?:-n\d+)?", sid)
                        and Path(receipt["smoke"]["smoke_dir"]).resolve() == path.parent,
                        "capture_receipt_binding")
        else:
            oos.require(receipt["smoke"] is None and sid == path.parent.name, "capture_receipt_binding")
        night = path.parent / "custody/night"
        oos.require(night.resolve() == night and (night / "chain-stages.jsonl").resolve() == night / "chain-stages.jsonl",
                    "capture_receipt_binding")
        stages = stage_journal(night)
        if not any(row.get("kind") in ("calibration_capture", "campaign_collection") for row in stages):
            # A lost chain that might have entered its capture command but
            # never recorded a stage cannot establish a clean ordering proof.
            oos.require(not (night / "chain.started").exists() or (night / "result.json").is_file(),
                        "capture_receipt_binding")
            continue
        oos.require(sid not in native, "capture_receipt_binding")
        fields = receipt["inputs"]
        native[sid] = {"session_id": sid, "pack_id": pack, "kind": kind, "t0_epoch_s": fields["t0_epoch_s"],
                       "measurement_commit": fields["measurement_head"]}
    return list(native.values())


def export_sources(sessions, loop_root):
    """Bind the pack-named exports and relative withheld locators to this loop."""
    loop_root = loop_root.resolve()
    sessions_root = loop_root.parent / "sessions"
    withheld_root = loop_root / "packs/bytes/withheld"
    sources = []
    for session in sessions:
        sid, pack = session["session_id"], session["pack_id"]
        archive = Path(session["archive"]).resolve()
        export = Path(session["export"]).resolve()
        base = sessions_root / sid
        oos.require(archive.parent == export.parent == base
                    and re.fullmatch(r"archive(?:\.reharvest-\d+)?", archive.name)
                    and re.fullmatch(r"export(?:\.reharvest-\d+)?", export.name), "oos_session_path")
        path = export / pack / (sid + ".session.json")
        sidecar = oos.read_json(path)
        blinding = sidecar["blinding"]
        withheld = (path.parent / blinding["withheld"]["path"]).resolve()
        oos.require(sidecar["session_id"] == sid and sidecar["pack_id"] == pack
                    and blinding["group"] == "bytes" and blinding["pass_id"] == session["pass_id"]
                    and withheld == withheld_root / pack / (sid + ".runs.csv"), "oos_export_binding")
        # A pack directory lets the frozen reader supply the real per-pack CSV
        # to archive_records; its archive-only default points at export/bytes.
        sources.append(path.parent)
    return sources


def validate_release(key_dir, main_commit, models, sessions, specs):
    release = oos.read_json(key_dir / "release.json")
    oos.require(release["schema"] == "joulewise.b6_subset_release.v1"
                and release["blinding_group"] == "bytes" and release["stage"] == "heldout"
                and release["stage1_commit"] == main_commit and "stage1_verification" not in release, "release_binding")
    applied = set().union(*(specs[row["pack_id"]][1] for row in sessions))
    required = {row["config_key"] for row in models if row["model_id"] in applied}
    allowed = {"neg8_reference", *(row["config_key"] for row in models)}
    if sessions:
        required.add("neg8_reference")
    keys = set(release["keys"])
    oos.require(required <= keys <= allowed and keys and len(keys) == len(release["keys"]), "release_contents")
    # The frozen reader consumes every pinned release file by its original name.
    from joulewise.b6.blinding import _config_filename

    expected_leaves = {"pack.json", *(_config_filename(key) for key in keys)}
    oos.require(set(release["sha256"]) == expected_leaves, "release_contents")
    for leaf, digest in release["sha256"].items():
        oos.require(oos.sha((key_dir / leaf).read_bytes()) == oos.hex_digest(digest), "release_contents")


def checked_inputs(estimator, frozen, committed, manifest):
    models = oos.validate_manifest(manifest)
    oos.require(committed["schema"] == oos.PREDICTION_SCHEMA, "predictions_schema")
    oos.require(type(committed["H1_checks"]) is int and committed["H1_checks"] == 15, "predictions_family")
    read_lines(frozen)
    fit_points = frozen["fit_points"]
    expected_names = set()
    for group in oos.GROUPS:
        fit = [row for row in fit_points if labels(row) == group]
        oos.require(len(fit) == 3 and len({r["model"] for r in fit}) == 3 and all(
            row["role"] == "fit" and row["moe"] is False for row in fit), "frozen_fit_points")
        expected_names.update(row["model"] for row in fit)
    oos.require(len(fit_points) == 36 and len(expected_names) == 3, "frozen_fit_points")
    oos.require(not expected_names.intersection(row["model"] for row in models), "registered_models_overlap")
    oos.require(committed["D6_reference_fields_present"] is (
        reference_summary(frozen.get("neg8_inputs")) is not None), "d6_fields")
    # Compare the entire committed data before reading any session records,
    # including the centre, request totals, the time line and null groups.
    actual = planned_groups(estimator, frozen, manifest)
    oos.require(oos.json_bytes(actual) == oos.json_bytes(committed["groups"]), "prediction_mismatch")
    frozen_oos = {**frozen, "H1_checks": committed["H1_checks"]}
    # The same family independently enters the measured intervals and evaluate.
    oos.require(estimator.h1_checks(manifest) == 15 == frozen_oos["H1_checks"], "manifest_family")
    oos.require(sum(row["moe"] is True for row in models) == 3, "manifest_moe_count")
    return models, fit_points, frozen_oos


def add_missing(points, models, reasons):
    present = {(row["model"], labels(row)) for row in points}
    for group in oos.GROUPS:
        for model in models:
            name = model["model"]
            if (name, group) in present:
                continue
            b, r = oos.predictors(model)
            points.append({**dict(zip(oos.GROUP_FIELDS, group)),
                           **{k: model[k] for k in ("model", "role", "moe", "tier")},
                           "bytes": b, "resident": r, "pass_status": "no_pass", "n_passes": 0,
                           "status": "missing", "passes": [], "reason": reasons.get(name, "no_counting_session")})
    return points


def verify_h1(rows, committed):
    groups = {labels(row): row for row in committed["groups"]}
    field_names = ("predicted", "prediction_lower", "prediction_upper")
    for row in rows:
        for check in row.get("checks", []):
            hypothesis = check["hypothesis"]
            if hypothesis == "time":
                continue
            expected = groups[labels(row)]["models"][row["model"]][hypothesis]["per_pass_j"]
            oos.require(all(struct.pack("!d", check[field]) == struct.pack("!d", expected[field])
                            for field in field_names), "prediction_mismatch")


def compare_answer(new, registered):
    by_group = {labels(row): row["answer"] for row in registered}
    oos.require(len(registered) == len(by_group) == len(oos.GROUPS) and set(by_group) == set(oos.GROUPS)
                and set(by_group.values()) <= {"active", "resident", "mixed", "missing"}, "registered_comparison")
    return [{**dict(zip(oos.GROUP_FIELDS, labels(row))), "oos": row["answer"],
             "registered": by_group[labels(row)]} for row in new]


def evaluate(estimator, frozen, committed, manifest, registered, sources, key_dir, main_commit,
             sessions, specs, missing_reasons, registered_answers):
    models, fit_points, frozen_oos = checked_inputs(estimator, frozen, committed, manifest)
    oos.require(not {m["model"] for m in models}.intersection(m["model"] for m in registered["models"]),
                "registered_models_overlap")
    predict_rows = {m["model"]: m for m in [*registered["models"], *models]}
    estimator._registered_predictors = lambda: predict_rows
    estimator.h2 = lambda *args, **kwargs: {"k": None, "primary_intervals": None, "status": "not_run_oos"}

    # No fit rows or registered sessions enter the interval reducer.
    oos_manifest = {**manifest, "sessions": sessions}
    records = estimator.load_records(sources, oos_manifest, stage="heldout",
                                     key_dir=key_dir, stage1_commit=main_commit) if sessions else []
    by_session = {row["session_id"]: row for row in sessions}
    model_ids = {m["model"]: m["model_id"] for m in models}
    for row in records:
        session = by_session.get(row["session_id"])
        oos.require(session is not None and row["pass_id"] == session["pass_id"]
                    and model_ids.get(row["model"]) in specs[session["pack_id"]][1], "session_binding")
    passes = estimator.reduce_models(records, oos_manifest) + estimator.reduce_models(
        records, oos_manifest, inclusive=True)
    points = add_missing(estimator.combine_passes(passes), models, missing_reasons)
    # Stage 1's combined fit points supply the counts and frozen lines. Strip
    # fit pass rows so evaluate cannot refit per-pass lines for this experiment.
    fit = [{k: v for k, v in row.items() if k != "passes"} for row in fit_points]
    result = estimator.evaluate(fit + points, frozen_oos)
    words = [row for row in result["h1"] if row["role"] == "heldout"]
    verify_h1(words, committed)
    range_flags = []
    for group in oos.GROUPS:
        available = [p for p in fit if labels(p) == group and p["status"] == "computed"]
        for model in models:
            row = {**dict(zip(oos.GROUP_FIELDS, group)), "model": model["model"]}
            for predictor, x in zip(oos.HYPOTHESES[:2], oos.predictors(model)):
                values = [p[predictor] for p in available]
                bounds = [min(values), max(values)] if len(values) == 3 else None
                row[predictor] = {"fit_range": bounds, "inside": bounds[0] <= x <= bounds[1] if bounds else None}
            range_flags.append(row)
    references = None
    if committed["D6_reference_fields_present"]:
        references = {"registered_fit": reference_summary(frozen["neg8_inputs"]), "oos": {}}
        for session in sessions:
            sid = session["session_id"]
            ref = next((row["neg8_inputs"] for row in records
                        if row["session_id"] == sid and row.get("neg8_inputs")), {})
            references["oos"][sid] = {}
            for boundary in oos.BOUNDARIES:
                item = ref.get("boundaries", {}).get(boundary, {})
                references["oos"][sid][boundary] = {k: item.get(k) for k in ("energy_j", "duration_s")}
    return {"points": points, "h1": words, "moe": result["moe"], "fit_ranges": range_flags,
            "comparison": compare_answer(result["moe"], registered_answers), "references": references,
            "model_passes": passes, "missing_reasons": missing_reasons}


def release_record(*, prediction=None, manifest=None, ordering_proof=None, output=None, refusal=None):
    """Construct from an allowlist. Put no free-form exception or measured value here."""
    oos.require((output is None) != (refusal is None), "release_status")
    oos.require(refusal is None or refusal in FIXED_REFUSALS | {"input_refused", "input_or_frozen_estimator_refused"},
                "release_status")
    if ordering_proof is not None:
        sessions = [{k: row[k] for k in ("session_id", "pack_id", "kind", "t0_epoch_s", "measurement_commit")}
                    for row in ordering_proof["sessions"]]
        ordering_proof = {k: ordering_proof[k] for k in (
            "main_commit", "main_activity_epoch_s", "first_smoke_t0_epoch_s", "lead_seconds", "kv_capture_free")}
        ordering_proof["sessions"] = sessions
    missing = [] if output is None else sorted({p["model"] for p in output["points"] if p["status"] != "computed"})
    public = {
        "schema": RELEASE_SCHEMA, "status": "refused" if refusal is not None else "complete",
        "refusal": refusal, "ordering": ordering_proof, "H1_checks": 15,
        "digests": {"predictions_sha256": prediction, "manifest_sha256": manifest,
                    "output_sha256": oos.sha(oos.json_bytes(output)) if output is not None else None},
        "counts": {"committed_models": 5, "missing_or_refused_models": len(missing),
                   "sessions": sum(s["kind"] == "session" for s in ordering_proof["sessions"]) if ordering_proof else 0,
                   "smokes": sum(s["kind"] == "smoke" for s in ordering_proof["sessions"]) if ordering_proof else 0},
        "missing_or_refused_models": missing,
    }
    return public


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis-root", type=Path, required=True)
    parser.add_argument("--activity", type=Path, required=True)
    parser.add_argument("--activity-through", type=ordering.epoch, required=True)
    parser.add_argument("--measurement-git", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--stage1", type=Path, required=True)
    parser.add_argument("--registered-manifest", type=Path, required=True)
    parser.add_argument("--registered-moe", type=Path, required=True)
    parser.add_argument("--kv-gap", type=Path, required=True)
    parser.add_argument("--desk", type=Path, required=True)
    parser.add_argument("--loop-root", type=Path, required=True)
    parser.add_argument("--key-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=False, exist_ok=False)
    prediction_sha = manifest_sha = proof = output = refusal = None
    storage_errors = ()
    try:
        estimator = oos.frozen_estimator(args.analysis_root)
        storage_errors = (estimator.desk_restore.StorageStop,)
        prediction_sha = oos.named_digest(args.predictions.with_suffix(".sha256"), args.predictions.name)
        committed = oos.checked_json(args.predictions, prediction_sha)
        pins = committed["sources"]
        oos.require(pins["estimator_sha256"] == oos.ESTIMATOR_SHA
                    and pins["registered_manifest_sha256"] == oos.REGISTERED_MANIFEST_SHA, "source_pins")
        manifest_sha = oos.hex_digest(pins["manifest_sha256"])
        manifest = oos.checked_json(args.manifest, manifest_sha)
        frozen = oos.checked_json(args.stage1, pins["stage1_sha256"])
        registered = oos.checked_json(args.registered_manifest, oos.REGISTERED_MANIFEST_SHA)
        kv = oos.checked_json(args.kv_gap, pins["kv_gap_sha256"])
        desk = oos.read_json(args.desk)
        from joulewise.b5.chain import stage_journal

        captures = capture_receipts(args.loop_root, stage_journal)
        sessions, specs = session_inputs(desk, manifest, captures)
        main = ordering.first_on_main(oos.read_json(args.activity), prediction_sha,
            ordering.git_lookup(args.analysis_root, oos.PREDICTIONS), through=args.activity_through)
        proof = ordering.check_order(main, captures, prediction_sha,
                                     ordering.git_lookup(args.measurement_git, oos.PREDICTIONS), kv)
        validate_release(args.key_dir, main["main_commit"], manifest["models"], sessions, specs)
        sources = export_sources(sessions, args.loop_root)
        output = evaluate(estimator, frozen, committed, manifest, registered, sources,
                          args.key_dir, main["main_commit"], sessions, specs, desk.get("missing_reasons", {}),
                          oos.read_json(args.registered_moe))
        output["ordering"] = proof
        output["session_coverage"] = desk.get("pass_reasons", {})
        raw = oos.json_bytes(output)
        public = release_record(prediction=prediction_sha, manifest=manifest_sha, ordering_proof=proof, output=output)
    except oos.Refused as exc:
        refusal = str(exc) if str(exc) in FIXED_REFUSALS else "input_refused"
    except storage_errors:
        refusal = "input_or_frozen_estimator_refused"
    except KeyboardInterrupt:
        raise
    except BaseException:
        refusal = "input_refused"
    if refusal is not None:
        output = None
        public = release_record(prediction=prediction_sha, manifest=manifest_sha, ordering_proof=proof, refusal=refusal)
    files = {Path(OUTPUT_NAMES[2]): oos.json_bytes(public)}
    if output is not None:
        files[Path(OUTPUT_NAMES[0])] = raw
        files[Path(OUTPUT_NAMES[1])] = (oos.sha(raw) + "\n").encode()
    oos.emit(args.out, files)
    sys.stdout.buffer.write(oos.json_bytes({k: public[k] for k in ("status", "counts", "digests", "refusal")}))
    return int(refusal is not None)


if __name__ == "__main__":
    raise SystemExit(main())
