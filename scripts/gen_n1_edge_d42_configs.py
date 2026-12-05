#!/usr/bin/env python3
"""Derive the four N1 configs from Part 1 and write their pinned manifests."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from joulewise.cadence import n1_edge as n1
from joulewise.provenance import prompt_token_ids_sha256
from joulewise.schemas import PROMPT_TOKEN_EXPECTATION_SCHEMA, PROMPT_TOKEN_HASH_DOMAIN
from joulewise.suite import suite_manifest_sha256

PART1_DECODE = {
    "qwen3-1p7b": "d117fq31p7-df-ph-decode-abs-r01.json",
    "qwen3-8b": "d117fq38-df-ph-decode-abs-r01.json",
}
PART1_PREFILL = {
    "qwen3-1p7b": "d117fq31p7-df-ph-prefill-p2048-abs-r01.json",
    "qwen3-8b": "d117fq38-df-ph-prefill-p2048-abs-r01.json",
}
OUTPUT_DIR = Path("configs/campaigns/n1_edge_v1")
INPUTS_PATH = Path("n1-edge-inputs.json")
DERIVATIONS_PATH = OUTPUT_DIR / "derivation_manifest.json"
LINEAGE_TAG = "launch_lineage_required"
PROMPT_TOKENS = 42
TOKENIZERS_VERSION = "0.22.2"


def part1_config_path(model: str) -> Path:
    return (Path("configs/campaigns") / f"d117_floor_{model}_v5"
            / "01_phase_decode_absolute" / PART1_DECODE[model])


def part1_prefill_config_path(model: str) -> Path:
    return (Path("configs/campaigns") / f"d117_floor_{model}_v5"
            / "04_phase_prefill_p2048_absolute" / PART1_PREFILL[model])


def load_tokenizer(path: Path, expected_sha256: str):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError(f"tokenizer does not match the Part 1 pin: {path}")

    from tokenizers import Tokenizer, __version__

    if __version__ != TOKENIZERS_VERSION:
        raise ValueError(f"D42 generation requires tokenizers=={TOKENIZERS_VERSION}, found {__version__}")

    return Tokenizer.from_str(raw.decode("utf-8"))


def without_launch_lineage(config: dict) -> dict:
    metadata = config["run_metadata"].copy()
    tags = metadata["tags"].copy()
    if tags.count(LINEAGE_TAG) != 1:
        raise ValueError("Part 1 config must carry exactly one campaign launch lineage tag")
    tags.remove(LINEAGE_TAG)
    metadata["tags"] = tags
    return config | {"run_metadata": metadata}


def json_bytes(document: dict, *, sort_keys: bool = False) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=sort_keys) + "\n").encode("utf-8")


def render_config(config: dict, suite: dict, tokenizer) -> bytes:
    workload = config["workload_profile"].copy()
    if suite_manifest_sha256(suite) != workload.pop("suite_manifest_sha256"):
        raise ValueError("decode suite does not match the Part 1 pin")
    (item,) = suite["items"]
    token_ids = item["source"]["prompt_token_ids"]
    if len(token_ids) != PROMPT_TOKENS or item["shape"]["planned_prompt_tokens"] != PROMPT_TOKENS:
        raise ValueError("Part 1 decode suite must supply exactly 42 prompt tokens")

    # The MLX inline path encodes with special tokens enabled. Preserve the
    # rendered chat markers and require exact token identity on that path.
    prompt = tokenizer.decode(token_ids, skip_special_tokens=False)
    if tokenizer.encode(prompt, add_special_tokens=True).ids != token_ids:
        raise ValueError("inline prompt does not reproduce the Part 1 token IDs")
    del workload["suite_manifest_ref"]
    workload["prompt_text"] = prompt
    workload["prompt_token_expectation"] = {
        "schema_version": PROMPT_TOKEN_EXPECTATION_SCHEMA,
        "token_hash_domain": PROMPT_TOKEN_HASH_DOMAIN,
        "token_count": PROMPT_TOKENS,
        "token_ids_sha256": prompt_token_ids_sha256(token_ids),
    }
    return json_bytes(without_launch_lineage(config) | {"workload_profile": workload})


def pin(path: Path, raw: bytes) -> dict:
    return {"path": path.as_posix(), "sha256": sha256(raw).hexdigest()}


def generate(output_root: Path, tokenizers_root: Path) -> None:
    inputs, _ = n1.read_inputs(ROOT / INPUTS_PATH)
    generated = {}
    derivations = {}
    for model in PART1_DECODE:
        decode_path = part1_config_path(model)
        decode_raw = (ROOT / decode_path).read_bytes()
        config = json.loads(decode_raw)
        suite = json.loads((ROOT / config["workload_profile"]["suite_manifest_ref"]).read_bytes())
        tokenizer = load_tokenizer(
            tokenizers_root / model / "tokenizer.json", config["model"]["tokenizer_json_sha256"],
        )
        prefill_path = part1_prefill_config_path(model)
        prefill_raw = (ROOT / prefill_path).read_bytes()
        prefill = json.loads(prefill_raw)
        if prefill_raw != json_bytes(prefill):
            raise ValueError(f"cannot preserve the Part 1 config's byte formatting: {prefill_path}")
        for workload, source, source_raw, derived in (
            ("D42", decode_path, decode_raw, render_config(config, suite, tokenizer)),
            ("P2048", prefill_path, prefill_raw, json_bytes(without_launch_lineage(prefill))),
        ):
            path = OUTPUT_DIR / f"{model}-{workload.lower()}.json"
            key = f"{model}/{workload}"
            generated[path] = derived
            inputs["configs"][key] = pin(path, derived)
            derivations[key] = {
                "part1_config": pin(source, source_raw),
                "removed_run_metadata_tags": [LINEAGE_TAG],
            }

    generated[INPUTS_PATH] = json_bytes(inputs, sort_keys=True)
    # The runner's input schema is closed. Bind the companion record to its
    # exact bytes instead of adding provenance fields to the runtime manifest.
    generated[DERIVATIONS_PATH] = json_bytes({
        "amendment": "docs/registrations/n1_edge_v1.amendment-A1.md",
        "inputs": pin(INPUTS_PATH, generated[INPUTS_PATH]),
        "configs": derivations,
    }, sort_keys=True)
    for path, raw in generated.items():
        output = output_root / path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizers-root", required=True, type=Path,
                        help="directory holding <model>/tokenizer.json for each pinned model")
    parser.add_argument("--output-root", default=ROOT, type=Path)
    args = parser.parse_args()
    generate(args.output_root, args.tokenizers_root)


if __name__ == "__main__":
    main()
