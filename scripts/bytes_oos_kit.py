#!/usr/bin/env python3
"""Generate the separate RL-245 campaigns and fixed six-pack loop on the measurement lineage."""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import bytes_oos_common as oos
from scripts.bytes_oos_predict import git_blob, validate_kv_gap

CAMPAIGN = Path("configs/campaigns/bytes_oos")
B6 = Path("configs/b6")
SIZING = B6 / "registration/sizing_b5.json"
IDENTITY = B6 / "registration/identity_pins.json"
SMOKE = B6 / "smoke_keep.json"
LOOP = B6 / "loop_bytes_oos.json"
LOOP_ROOT = str(oos.LOOP_ROOT)
MODEL_ROOT = "/Users/edr/jw_models"
GENERATOR = Path("configs/campaigns/bytes_v1/generate_configs.py")
WORKLOAD = {"name": "bytes_synthetic_2048_decode_512", "prompt_tokens": 2048,
            "output_tokens": 512, "repetitions": 1, "warmup_runs": 1}


def config_dirs(model_id, stages):
    return [(CAMPAIGN / model_id / stage).as_posix() for stage in stages]


def campaign_files(models, generator, template):
    files = {}
    roster = []
    for spec in models:
        model_id = spec["model_id"]
        model = {"name": spec["model"], "family": spec["family"], "revision": spec["revision"],
                 "source": f"{MODEL_ROOT}/{spec['repo']}", "weight_format": "mlx"}
        roster.append({"model_id": model_id, "model": model, "role": "heldout", "moe": spec["moe"]})
        bits = spec["bits"]
        for directory, runs in zip(config_dirs(model_id, generator.STAGES), generator.assembly(model_id)):
            entries = []
            for idx, run in enumerate(runs, 1):
                config = deepcopy(template)
                config.update(run_id=run["run_id"], model=model, workload_profile=WORKLOAD,
                              quantization={"name": f"int{bits}", "bits": bits, "group_size": spec["group_size"]})
                config["hardware_target"]["notes"] = "BYTES prospective model under RL-245"
                config["run_metadata"] = {"project": "capstone-joulewise", "operator": "lead", "tags": [
                    "bytes-v1", "bytes-oos", "floor-calibration", "launch_lineage_required",
                    f"bytes-model={model_id}", "bytes-phase=decode", "bytes-null-contrast", f"rep{run['rep']}",
                ]}
                raw = generator.raw_json(config)
                name = run["run_id"] + ".json"
                files[Path(directory) / name] = raw
                entries.append({**run, "index": idx, "config": name, "config_sha256": oos.sha(raw),
                                "model_tag": model_id + "-mlx", "workload": WORKLOAD["name"]})
            files[Path(directory) / "order_manifest.json"] = generator.raw_json({
                "schema_version": "joulewise.order_manifest.v1",
                "manifest_id": f"bytes-{model_id}-{Path(directory).name}",
                "planned_n_bundles": len(entries), "executed_order": entries,
            })
    files[CAMPAIGN / "roster.json"] = generator.raw_json({
        "models": roster, "authority": "RL-245", "workload": WORKLOAD,
        "minimum_kept_units_per_stratum": 5,
    })
    return files


def ratio(value):
    return {"numerator": value.numerator, "denominator": value.denominator}


def sizing_row(pack, members, registered_row, evidence, timings, disk_terms):
    """Apply the registered span overhead, stream/wall rates, and fixed bytes."""
    disk = registered_row["disk_derivation"]
    margin = 1 + Fraction(str(registered_row["measured_margin"]))
    wall_extra = Fraction(str(evidence["max_non_request_s"]))
    stream_extra = Fraction(str(evidence["max_stream_non_request_s"]))
    registered_allowances = disk["allowances_by_model"]
    allowances = {"reference": registered_allowances["reference"]}
    for model in members:
        request = Fraction(str(timings[model])) - 5
        oos.require(request > 0, "invalid_kv_wall_time")
        allowances[model] = {"count": 50, "member_allowance_s": ratio((request + wall_extra) * margin),
                             "stream_allowance_s": ratio((request + stream_extra) * margin)}
    seconds = {kind: sum(row["count"] * Fraction(**row[kind + "_allowance_s"]) for row in allowances.values())
               for kind in ("member", "stream")}
    registered_member_seconds = sum(
        row["count"] * Fraction(**row["member_allowance_s"]) for row in registered_allowances.values())
    overhead = Fraction(str(registered_row["programmed_span_s"])) - registered_member_seconds
    oos.require(overhead >= 0, "invalid_registered_sizing_overhead")
    terms = disk_terms(Fraction(**disk["stream_rate_bytes_per_s"]), Fraction(**disk["wall_rate_bytes_per_s"]),
                       seconds["stream"], seconds["member"], disk["fixed_retained_bytes"],
                       wait_seconds=disk["session_wait_budget_s"])
    return {
        **registered_row, "pack_id": pack, "programmed_span_s": float(seconds["member"] + overhead),
        "source": {"authority": "RL-245 DV6", "frozen_baseline_commit": oos.BASE,
                   "frozen_baseline_pack": registered_row["pack_id"], "kv_settle_seconds": 5},
        "T_stream_max_s": float(max(Fraction(**row["stream_allowance_s"]) for row in allowances.values())),
        "disk_derivation": {
            **disk, "allowances_by_model": allowances,
            "stream_seconds": ratio(seconds["stream"]), "wall_seconds": ratio(seconds["member"]),
            **{k: terms[k] for k in ("B_bytes", "stream_basis_bytes", "wall_basis_bytes", "extra_wait_raw_bytes")},
            "required_free_bytes": terms["estimated_footprint_bytes"],
            "bytes_source": "RL-245 DV6; frozen C5 rates and fixed bytes, measured KV wall minus settle",
        },
    }


def validate_sizing(raw, pack_ids, load_sizing, valid_disk_terms):
    with tempfile.TemporaryDirectory(prefix="bytes-oos-sizing-") as tmp:
        path = Path(tmp) / "sizing_b5.json"
        path.write_bytes(raw)
        document = load_sizing(path)
    for pack in pack_ids:
        row = document["packs"][pack]
        oos.require(row["pack_id"] == pack and valid_disk_terms(row["disk_derivation"]),
                    f"invalid_sizing_disk_terms:{pack}")


def loop_config(base, order, loop_root=LOOP_ROOT):
    order = list(order)
    registered = "/Users/edr/night-b6/loop-bytes"
    oos.require(not any(registered in str(value) for key, value in base.items() if key != "loop_root"),
                "loop_uses_registered_root")
    return {**base, "loop_root": loop_root, "pack_ids": order, "base_order": order}


def identity_pins(base, models, receipts):
    result = deepcopy(base)
    for model in models:
        model_id = model["model_id"]
        receipt = receipts[model_id]
        source = f"{MODEL_ROOT}/{model['repo']}"
        oos.require(receipt["model_source"] == source and receipt["model_revision"] == model["revision"],
                    "C4_model_identity")
        artifact = oos.hex_digest(receipt["model_artifact_sha256"])
        pin = {"model_source": source, "model_name": model["model"], "model_revision": model["revision"],
               "model_artifact_sha256": artifact, "stack_identity": {}, "flags": ["runtime_stack_unobserved"]}
        if "stack_identity" in receipt:
            from joulewise.identity_pins import STACK_IDENTITY_FIELDS, stack_identity_sha256

            stack = receipt["stack_identity"]
            oos.require(set(stack) == set(STACK_IDENTITY_FIELDS) and stack["model_artifact_sha256"] == artifact,
                        "C4_runtime_identity")
            pin.update(stack_identity=stack, runtime_identity_sha256=stack_identity_sha256(stack), flags=[])
        result["units"][model_id] = pin
    return result


def baseline(root, path):
    import json

    return json.loads(git_blob(root, oos.BASE, path))


def build_packs(root, models, substitution, inputs, *, check=False):
    from joulewise.b6.plan_inputs import valid_disk_terms
    from joulewise.b6.registration import load_sizing

    bpt = oos.load_code(root / "scripts/bytes_plan_trees.py", "_rl245_plan_trees")
    sizing_module = oos.load_code(root / "configs/campaigns/bytes_mac_check/registration/derive_sizing.py",
                                  "_rl245_sizing")
    bpt.configs.PACK = CAMPAIGN
    gap = oos.read_json(inputs["kv_gap"])
    validate_kv_gap(gap)
    timings = {model["model_id"]: gap["models"][model["model_id"]]["wall_s"] for model in models}
    base_sizing = baseline(root, SIZING)
    validate_sizing(oos.json_bytes(base_sizing), ("bytes-s2-p1", "bytes-s6-p1"), load_sizing, valid_disk_terms)
    sizing_document = deepcopy(base_sizing)
    order = oos.pack_order(substitution)
    # An existing two-module row and an existing one-module row provide their
    # respective reference, stage, and fixed-work terms. Use pass-1 operands
    # in both passes, as the frozen generator does for module allowances.
    for number, p, members in order:
        pack = oos.pack_id(number, p)
        reference = "bytes-s2-p1" if len(members) == 2 else "bytes-s6-p1"
        sizing_document["packs"][pack] = sizing_row(pack, members, base_sizing["packs"][reference],
                                                    inputs["registered_sizing_evidence"], timings,
                                                    sizing_module.disk_terms)
    pack_ids = [oos.pack_id(n, p) for n, p, _ in order]
    sizing_raw = oos.json_bytes(sizing_document)
    validate_sizing(sizing_raw, pack_ids, load_sizing, valid_disk_terms)
    oos.emit(root, {SIZING: sizing_raw}, check=check)

    smoke = baseline(root, SMOKE)
    template = oos.read_json(root / B6 / "registration_template.json")
    catalog = bpt.load_catalog(root / B6 / "flag_catalog_b6.json")
    files = {}
    for number, p, members in order:
        pack = oos.pack_id(number, p)
        reg = deepcopy(template)
        reg.update(pack_id=pack, title=f"BYTES prospective sub-pack s{number}, pass {p}",
                   question="How do the committed BYTES lines predict further models?",
                   status="registered", kind="new", session_shape="fixed",
                   plan_tree_ref=f"configs/campaigns/{pack}/plan_tree.json", target_sessions=1, minimum_sessions=1,
                   estimators=[{**e, "version": oos.ESTIMATOR_SHA} for e in bpt.ESTIMATORS],
                   flag_catalog="configs/b6/flag_catalog_b6.json", flag_catalog_sha256=catalog.sha256,
                   flag_effects={**{c: catalog.entry(c)["effect"] for c in sorted(catalog.codes)},
                                 "cell.below_minimum": "DISCLOSE"},
                   stopping={"count": 1, "end_t0_before": oos.END_T0_BEFORE, "precision": None},
                   blinding_group="bytes", interleave="none", reference_cadence="session_half", bytes_pass=p)
        reg.pop("draft_notes", None)
        digest = oos.sha(sizing_raw)
        reg["modules"] = []
        for model in members:
            row = sizing_document["packs"][pack]["disk_derivation"]["allowances_by_model"][model]
            reg["modules"].append({
                "module_id": "bytes-" + model, "kind": "floor", "phase": "decode", "run_count": 50,
                "config_dirs": config_dirs(model, bpt.configs.STAGES),
                "est_minutes": float(Fraction(**row["member_allowance_s"]) * row["count"] / 60),
                "est_minutes_source": {"path": SIZING.as_posix(), "sha256": digest,
                                       "source_pointer": f"/packs/{pack}/disk_derivation/allowances_by_model/{model}",
                                       "formula": "count * member_allowance_s / 60; no additional margin"},
            })
        reg["pack_unit"] = [m["module_id"] for m in reg["modules"]]
        trees, smoke[pack] = bpt.tree_files(reg, root)
        oos.emit(root, trees, check=check)
        errors = bpt.validate(bpt.Registration(reg), catalog, root=root)
        oos.require(not errors, f"pack_registration_invalid:{pack}:{errors}")
        files[B6 / "packs" / pack / "registration.json"] = bpt.configs.raw_json(reg)
    files[SMOKE] = bpt.configs.raw_json(smoke)
    files[LOOP] = oos.json_bytes(loop_config(baseline(root, B6 / "loop_bytes.json"), pack_ids))
    files[IDENTITY] = oos.json_bytes(identity_pins(baseline(root, IDENTITY), models, inputs["identity"]))
    oos.emit(root, files, check=check)


def check_lineage(root):
    names = subprocess.run(["git", "-C", str(root), "diff", "--name-only", oos.BASE, "HEAD"],
                           capture_output=True, text=True, check=True).stdout.splitlines()
    exact = {str(SIZING), str(IDENTITY), str(SMOKE), str(LOOP), str(oos.MANIFEST),
             str(oos.PREDICTIONS), str(oos.PREDICTIONS.with_suffix(".sha256")),
             "configs/calibration/calibration_ledger_head.json"}
    prefixes = (CAMPAIGN.as_posix() + "/", *(
        f"configs/{kind}/bytes-s{number}-p{p}/" for kind in ("campaigns", "b6/packs")
        for number, p, _ in oos.pack_order(None)
    ))
    oos.require(bool(names) and all(n in exact or n.startswith(prefixes) for n in names), "measurement_diff_scope")
    status = oos.git_at(root, "status", "--porcelain")
    oos.require(status.returncode == 0 and not status.stdout, "measurement_checkout_dirty")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurement-root", required=True, type=Path)
    parser.add_argument("--roster", type=Path, default=oos.ROOT / oos.CONFIG / "roster.json")
    parser.add_argument("--inputs", type=Path, help="substitution, C4 file identity, registered sizing terms and KV timing")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("command", choices=("campaign", "packs", "verify-lineage"))
    args = parser.parse_args()
    root = args.measurement_root.resolve()
    sys.path.insert(0, str(root))
    if args.command == "verify-lineage":
        check_lineage(root)
        return
    generator = oos.load_code(root / GENERATOR, "_rl245_campaign")
    inputs = oos.read_json(args.inputs) if args.inputs else {"substitution": None}
    models = oos.selected_roster(oos.read_json(args.roster)["models"], inputs["substitution"])
    if (root / oos.PREDICTIONS).is_file():
        path = root / oos.PREDICTIONS
        digest = oos.named_digest(path.with_suffix(".sha256"), path.name)
        predictions = oos.checked_json(path, digest)
        committed = oos.checked_json(root / oos.MANIFEST, predictions["sources"]["manifest_sha256"])
        oos.validate_manifest(committed)
        oos.require(committed["substitution"] == inputs["substitution"] and
                    [row["revision"] for row in committed["models"]] == [model["revision"] for model in models],
                    "postcommitment_roster_change")
        oos.require(args.check, "postcommitment_kit_check_only")
    if args.command == "campaign":
        oos.emit(root, campaign_files(models, generator, oos.read_json(root / generator.TEMPLATE)), check=args.check)
    else:
        oos.require(args.inputs is not None, "kit_inputs_missing")
        build_packs(root, models, inputs["substitution"], inputs, check=args.check)


if __name__ == "__main__":
    main()
