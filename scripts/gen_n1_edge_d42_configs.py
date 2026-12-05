#!/usr/bin/env python3
"""Convert each Part 1 decode suite's sole rendered prompt to inline text."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from joulewise.provenance import prompt_token_ids_sha256
from joulewise.schemas import PROMPT_TOKEN_EXPECTATION_SCHEMA, PROMPT_TOKEN_HASH_DOMAIN
from joulewise.suite import suite_manifest_sha256

PART1_DECODE = {
    "qwen3-1p7b": "d117fq31p7-df-ph-decode-abs-r01.json",
    "qwen3-8b": "d117fq38-df-ph-decode-abs-r01.json",
}
OUTPUT_DIR = Path("configs/campaigns/n1_edge_v1")
PROMPT_TOKENS = 42
TOKENIZERS_VERSION = "0.22.2"


def part1_config_path(model: str) -> Path:
    return (Path("configs/campaigns") / f"d117_floor_{model}_v5"
            / "01_phase_decode_absolute" / PART1_DECODE[model])


def load_tokenizer(path: Path, expected_sha256: str):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError(f"tokenizer does not match the Part 1 pin: {path}")

    from tokenizers import Tokenizer, __version__

    if __version__ != TOKENIZERS_VERSION:
        raise ValueError(f"D42 generation requires tokenizers=={TOKENIZERS_VERSION}, found {__version__}")

    return Tokenizer.from_str(raw.decode("utf-8"))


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
    return (json.dumps(config | {"workload_profile": workload}, indent=2) + "\n").encode("utf-8")


def generate(output_root: Path, tokenizers_root: Path) -> None:
    generated = {}
    for model in PART1_DECODE:
        config = json.loads((ROOT / part1_config_path(model)).read_bytes())
        suite = json.loads((ROOT / config["workload_profile"]["suite_manifest_ref"]).read_bytes())
        tokenizer = load_tokenizer(
            tokenizers_root / model / "tokenizer.json", config["model"]["tokenizer_json_sha256"],
        )
        generated[f"{model}-d42.json"] = render_config(config, suite, tokenizer)
    output = output_root / OUTPUT_DIR
    output.mkdir(parents=True, exist_ok=True)
    for name, raw in generated.items():
        (output / name).write_bytes(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizers-root", required=True, type=Path,
                        help="directory holding <model>/tokenizer.json for each pinned model")
    parser.add_argument("--output-root", default=ROOT, type=Path)
    args = parser.parse_args()
    generate(args.output_root, args.tokenizers_root)


if __name__ == "__main__":
    main()
