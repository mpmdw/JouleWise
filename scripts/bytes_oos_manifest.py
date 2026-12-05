#!/usr/bin/env python3
"""Apply the pinned BYTES header and KV arithmetic to the RL-245 roster."""
from __future__ import annotations

import argparse
import builtins
from dataclasses import asdict
import gzip
import io
import json
import platform
import re
import struct
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import bytes_oos_common as oos

LEAF = r"(?:weight|bias|scales|biases)"
MODEL_ROOT = Path("/Users/edr/jw_models")
PREFIXES = ("backbone.", "model.language_model.", "language_model.model.", "language_model.", "model.")
MODEL_LISTS = {
    "nemotron_h": (
        (rf"mixer\.(?:in_proj|out_proj|q_proj|k_proj|v_proj|o_proj)\.{LEAF}", "always_active"),
        (r"norm\.weight|mixer\.(?:conv1d\.(?:weight|bias)|A_log|D|dt_bias|norm\.weight|gate\.(?:weight|e_score_correction_bias))",
         "always_active"),
        (rf"mixer\.switch_mlp\.(?:fc1|fc2)\.{LEAF}", "routed_experts"),
        (rf"mixer\.shared_experts\.(?:up_proj|down_proj)\.{LEAF}", "shared_experts"),
    ),
    "gemma4_text": (
        (rf"experts\.switch_glu\.(?:gate|up|down)_proj\.{LEAF}", "routed_experts"),
        (rf"router\.(?:proj\.{LEAF}|scale|per_expert_scale)|layer_scalar|(?:pre|post)_feedforward_layernorm(?:_1|_2)?\.weight",
         "always_active"),
    ),
    "glm4_moe_lite": (
        (rf"self_attn\.(?:q_a_proj|q_b_proj|kv_a_proj_with_mqa|embed_q|unembed_out)\.{LEAF}", "always_active"),
        (r"self_attn\.(?:q_a_layernorm|kv_a_layernorm)\.weight|mlp\.gate\.e_score_correction_bias", "always_active"),
    ),
}


def added_class(family, name):
    if family == "nemotron_h":
        if re.fullmatch(rf"backbone\.embeddings\.{LEAF}", name):
            return "embed"
        if name == "backbone.norm_f.weight":
            return "always_active"
    if family == "gemma4_text" and re.fullmatch(r"embed_vision\..+", name):
        return "not_loaded"
    prefix = next((p for p in PREFIXES if name.startswith(p)), "")
    layer = re.fullmatch(r"layers\.\d+\.(.+)", name.removeprefix(prefix))
    if layer:
        for pattern, category in MODEL_LISTS.get(family, ()):
            if re.fullmatch(pattern, layer[1]):
                return category
    return None


def with_globals(function, **changes):
    """Isolate the additive vocabulary from all other uses of frozen code."""
    return types.FunctionType(function.__code__, {**function.__globals__, **changes},
                              function.__name__, function.__defaults__)


def frozen_builder(root):
    return oos.load_code(Path(root) / "scripts/bytes_manifest.py", "_rl245_builder", oos.BUILDER_SHA)


def kv_with_runtime_pin(builder, directory, revision, raw_config):
    """Run the frozen KV command on the one model loaded by the frozen runtime."""
    oos.require(platform.system() == "Darwin", "kv_requires_mac_mlx")
    from joulewise.adapters import resolve_runtime, resolve_telemetry
    from joulewise.clock import SystemClock
    from joulewise.identity_pins import derive_model_runtime_config_from_metadata
    from joulewise.schemas import BenchmarkConfig

    config = BenchmarkConfig.from_mapping(raw_config)
    oos.require(config.model.source == str(directory) and config.model.revision == revision
                and config.workload_profile.prompt_tokens == 2048
                and config.workload_profile.output_tokens == 512, "kv_runtime_config")
    clock = SystemClock()
    runtime, _ = resolve_runtime(config, clock)
    telemetry, _ = resolve_telemetry(config, clock)
    oos.require(runtime is not None and runtime.name == "mlx" and telemetry is not None, "kv_adapters")
    prepared = runtime.prepare(config)
    oos.require(prepared.ok, "kv_model_load_failed")
    try:
        def import_for_kv(name, globals=None, locals=None, fromlist=(), level=0):
            # Limit the reuse to the frozen function's load import.
            if name == "mlx_lm" and fromlist == ("load",):
                return types.SimpleNamespace(load=lambda _: (runtime._model, runtime._tokenizer))
            return builtins.__import__(name, globals, locals, fromlist, level)

        run = with_globals(builder.kv, __builtins__={**vars(builtins), "__import__": import_for_kv})
        started = time.monotonic()
        result = run(directory, revision)
        wall_s = prepared.metadata["load_wall_time_s"] + (time.monotonic() - started)
        metadata = {
            "platform": platform.platform(), "machine": platform.machine(),
            "device": telemetry.device_metadata(config), "quantization": asdict(config.quantization),
            "adapters": {"runtime": {"name": runtime.name, "prepare_metadata": prepared.metadata},
                         "telemetry": {"name": telemetry.name}},
            "workload_provenance": runtime.identity_projection_metadata(config),
        }
        stack, triple = derive_model_runtime_config_from_metadata(raw_config, metadata)
        result["runtime_pin"] = {"model_source": str(directory), "model_revision": revision,
                                 "stack_identity": stack, **triple}
        result["wall_s"] = wall_s
    finally:
        oos.require(runtime.cleanup(config).ok, "kv_runtime_cleanup")
    return result


def headers(builder, directory, revision=None, *, overrides=None):
    overrides = overrides or {}
    config_at = overrides.get("config_at", builder.config_at)

    def config(path):
        value = config_at(path)
        if value.get("model_type") == "gemma4_text" and not any(k in value for k in (
                "num_experts_per_tok", "experts_per_token", "num_experts_per_token")):
            return {**value, "num_experts_per_tok": value.get("top_k_experts")}
        return value

    family = config(directory)["model_type"]
    added = set()

    def classify(name):
        try:
            return builder.classify(name)
        except ValueError:
            category = added_class(family, name)
            if category is None:
                raise
            added.add(name)
            return category

    frozen = with_globals(builder.headers, **{
        **overrides, "FAMILIES": builder.FAMILIES | MODEL_LISTS.keys(),
        "config_at": config, "classify": classify,
    })
    result = frozen(directory, revision)
    counts = dict.fromkeys(result["categories"], 0)
    for name in added:
        tensor = result["tensors"][name]
        counts[tensor["category"]] += tensor["stored_bytes"]
    embed = counts["embed"]
    w = (counts["always_active"] + counts["shared_experts"] + embed / config(directory)["vocab_size"]
         + (embed if result["tied_embeddings"] else counts["lm_head"])
         + counts["routed_experts"] * result["routed_fraction"])
    result["additive_classification"] = {
        "tensor_count": len(added), "W_bytes": w, "R_bytes": sum(counts.values()) - counts["not_loaded"],
        "categories": counts,
    }
    return result


class HeaderShard:
    """Read only the header bytes of a metadata fixture; expose its real logical size."""
    def __init__(self, name, sample):
        self.name = name
        self.sample = sample
        self.header = json.dumps(sample["header"], separators=(",", ":")).encode()
        # Preserve the original prefix/header span, including safetensors padding.
        end = max(t["data_offsets"][1] for n, t in sample["header"].items() if n != "__metadata__")
        self.length = sample["size"] - end - 8
        oos.require(len(self.header) <= self.length, "fixture_header_size")

    def __lt__(self, other):
        return self.name < other.name

    def stat(self):
        return types.SimpleNamespace(st_size=self.sample["size"])

    def open(self, mode):
        return io.BytesIO(struct.pack("<Q", self.length) + self.header.ljust(self.length))


class HeaderInventory:
    def __init__(self, sample):
        self.shards = [HeaderShard(name, shard) for name, shard in sample["shards"].items()]
        self.weight_map = sample.get("weight_map")

    def glob(self, pattern):
        return self.shards

    def __truediv__(self, name):
        return self

    def exists(self):
        return self.weight_map is not None

    def read_bytes(self):
        return oos.json_bytes({"weight_map": self.weight_map})


def fixture_headers(builder, path):
    sample = json.loads(gzip.decompress(Path(path).read_bytes()))
    cfg = json.loads(sample["config"])
    return headers(builder, Path("."), sample["revision"], overrides={
        "config_at": lambda _: {**cfg, **cfg.get("text_config", {})},
        "read_headers": lambda _: builder.read_headers(HeaderInventory(sample)),
        "identity": lambda *_: {"revision": sample["revision"], "repo": sample["repo"],
                                "config_sha256": oos.sha(sample["config"].encode())},
    })


def fixture_manifest(builder, fixture_root):
    roster = oos.read_json(oos.ROOT / oos.CONFIG / "roster.json")["models"]
    models = []
    for model in oos.selected_roster(roster, None):
        path = fixture_root / model["fixture"]
        row = fixture_headers(builder, path)
        oos.require(row["repo"] == model["repo"] and row["revision"] == model["revision"], "fixture_identity")
        models.append({**model, **{k: row[k] for k in ("config_sha256", "num_experts", "experts_per_tok",
                                                       "additive_classification")},
                       "W_bytes": whole_bytes(row["W_bytes"]), "R_bytes": whole_bytes(row["R_bytes"]),
                       "fixture_sha256": oos.sha(path.read_bytes())})
    return {"schema": "joulewise.bytes_oos_header_bytes.v1", "builder_sha256": oos.BUILDER_SHA, "models": models}


def whole_bytes(value):
    oos.require(oos.finite(value) and value >= 0 and int(value) == value, "nonintegral_byte_count")
    return int(value)


def merged_manifest(builder, roster, substitution, evidence, config_keys):
    rows = []
    fixture_manifest = oos.read_json(oos.ROOT / oos.CONFIG / "oos_header_bytes.json")
    pinned_fixtures = {row["model_id"]: row["fixture_sha256"] for row in fixture_manifest["models"]}
    for model in oos.selected_roster(roster, substitution):
        model_id = model["model_id"]
        paths = evidence[model_id]
        header = oos.read_json(paths["headers"])
        kv = oos.read_json(paths["kv"])
        fixture_path = paths.get("fixture")
        if fixture_path:
            if model_id in pinned_fixtures:
                oos.require(oos.sha(Path(fixture_path).read_bytes()) == pinned_fixtures[model_id], "header_fixture_digest")
            replay = fixture_headers(builder, fixture_path)
            oos.require(replay["repo"] == model["repo"] and all(replay[k] == header[k] for k in (
                "revision", "config_sha256", "W_bytes", "R_bytes", "tensors", "additive_classification")),
                "header_fixture_mismatch")
        else:
            oos.require(model_id == oos.RESERVE, "fixture_missing")
        oos.require(header["schema_version"] == "joulewise.bytes_headers.v1"
                    and kv["schema_version"] == "joulewise.bytes_kv.v1"
                    and kv["revision"] == header["revision"] == model["revision"]
                    and header["model_type"] == model["family"]
                    and all(kv[k] == header[k] for k in ("config_sha256", "tokenizer")),
                    "model_evidence_identity")
        for digest in [header["config_sha256"], *header["tokenizer"].values()]:
            oos.hex_digest(digest)
        expected_kv = builder.kv_record(kv["after_prefill"], kv["after_last_token"])
        oos.require(all(kv[k] == value for k, value in expected_kv.items()), "kv_arithmetic")
        source = MODEL_ROOT / model["repo"]
        pin = oos.runtime_pin(kv["runtime_pin"], model, source)
        oos.require(kv["model_dir"] == str(source.resolve()), "C4_model_identity")
        w = whole_bytes(header["W_bytes"])
        r, cache = whole_bytes(header["R_bytes"]), whole_bytes(kv["KV_bytes"])
        added = header["additive_classification"]
        row = {**model, "role": "heldout", "tier": False,
               "designation": "ar_triple" if model["moe"] else "pair",
               "config_key": config_keys[model_id], "cell_ids": ["bytes-" + model_id + "-decode"],
               "config_sha256": header["config_sha256"], "tokenizer": header["tokenizer"],
               "experts_per_tok": header["experts_per_tok"], "num_experts": header["num_experts"],
               "W_bytes": w, "R_bytes": r, "KV_bytes": cache, "b_bytes": w + cache,
               "W_over_R": w / r,
               "classification": {**added, "W_share": added["W_bytes"] / w, "R_share": added["R_bytes"] / r},
               "model_artifact_sha256": pin["model_artifact_sha256"],
               "runtime_identity_sha256": pin["runtime_identity_sha256"],
               "kv_sha256": oos.sha(Path(paths["kv"]).read_bytes()),
               "headers_sha256": oos.sha(Path(paths["headers"]).read_bytes()),
               "fixture_sha256": oos.sha(Path(fixture_path).read_bytes()) if fixture_path else None}
        for key in ("W", "R", "KV", "b"):
            row[key + "_GB"] = row[key + "_bytes"] / 1e9
        if model["family"] == "gemma4_text":
            row["gemma4_cache"] = gemma_disclosure(kv, row["b_bytes"])
        rows.append(row)
    result = {"schema": oos.MANIFEST_SCHEMA, "models": rows, "substitution": substitution}
    oos.validate_manifest(result, roster)
    return result


def gemma_disclosure(kv, b):
    start, end = (kv[k]["layers"] for k in ("after_prefill", "after_last_token"))
    sliding = [(a, z) for a, z in zip(start, end) if a["cache_class"] == "RotatingKVCache"]
    oos.require(len(start) == len(end) == 30 and len(sliding) == 25
                and sum(z["cache_class"] == "RotatingKVCache" for z in end) == 25 and all(
        a["allocated_capacity"] == 2048 and z["cache_class"] == "RotatingKVCache"
        and z["allocated_capacity"] == 1024 and z["occupied_length"] > z["allocated_capacity"]
        for a, z in sliding), "gemma4_cache_shape")
    # RL-245 D.2 uses 511 trimmed passes for this disclosure. The pinned cache
    # implementation trims on the first single-token update, before attention.
    excess = sum((a["cache_bytes"] - z["cache_bytes"]) * (0.5 - 1 / 512) for a, z in sliding)
    return {"sliding_layers": len(sliding), "total_layers": len(start),
            "KV_bytes_by_rule": kv["KV_bytes"], "excess_percent_of_b": 100 * excess / b,
            "final_occupied_exceeds_capacity": True}


def configuration_keys(root, models):
    from joulewise.b6.blinding import configuration_key

    keys = {}
    for model in models:
        model_id = model["model_id"]
        path = root / "configs/campaigns/bytes_oos" / model_id
        values = set()
        for p in path.glob("*/*.json"):
            if p.name != "order_manifest.json":
                cfg = oos.read_json(p)
                oos.require(cfg["model"]["revision"] == model["revision"]
                            and cfg["model"]["name"] == model["model"], "kit_config_model")
                values.add(configuration_key(cfg))
        oos.require(len(values) == 1, "kit_configuration_key")
        keys[model_id] = values.pop()
    return keys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurement-root", type=Path, default=oos.ROOT)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("headers", "kv"):
        p = sub.add_parser(command)
        p.add_argument("--model-dir", type=Path, required=True)
        p.add_argument("--revision", required=True)
        p.add_argument("--out", type=Path, required=True)
        if command == "kv":
            p.add_argument("--runtime-config", type=Path, required=True)
    p = sub.add_parser("fixture-bytes")
    p.add_argument("--fixture-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("merge-oos")
    p.add_argument("--roster", type=Path, default=oos.ROOT / oos.CONFIG / "roster.json")
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--out-root", type=Path, help="commitment tree to guard; defaults to the target's Git checkout or output root")
    oos.add_commitment_options(p)
    args = parser.parse_args()
    sys.path.insert(0, str(args.measurement_root.resolve()))
    if args.command == "merge-oos":
        resolved = args.out.resolve()
        oos.require(not any(parts == ("configs", "bytes") for parts in zip(resolved.parts, resolved.parts[1:])),
                    "registered_destination")
        output = args.out.parent.resolve() / args.out.name
        if args.out_root is not None:
            root = args.out_root.resolve()
        elif output.parent.parts[-len(oos.CONFIG.parts):] == oos.CONFIG.parts:
            root = output.parents[len(oos.CONFIG.parts)]
        else:
            root = oos.enclosing_repo(output.parent) or output.parent
        oos.require(output.is_relative_to(root), "manifest_destination_outside_root")
        target = output.relative_to(root)
        oos.guard_commitment(root, args, targets=(target,))
    builder = frozen_builder(args.measurement_root)
    if args.command == "fixture-bytes":
        result = fixture_manifest(builder, args.fixture_root)
    elif args.command == "merge-oos":
        roster = oos.read_json(args.roster)["models"]
        evidence = oos.read_json(args.evidence)
        selected = oos.selected_roster(roster, evidence["substitution"])
        result = merged_manifest(builder, roster, evidence["substitution"], evidence["models"],
                                 configuration_keys(args.measurement_root, selected))
    else:
        oos.hex_digest(args.revision, 40)
        if args.command == "headers":
            result = headers(builder, args.model_dir, args.revision)
        else:
            result = kv_with_runtime_pin(builder, args.model_dir, args.revision, oos.read_json(args.runtime_config))
    raw = oos.json_bytes(result)
    if args.command == "merge-oos":
        oos.guard_commitment(root, args, targets=(target,))
        oos.emit(root, {target: raw}, check=args.check, exclusive=True)
    else:
        oos.emit(args.out.parent, {Path(args.out.name): raw})


if __name__ == "__main__":
    try:
        main()
    except oos.Refused as exc:
        raise SystemExit(str(exc)) from None
