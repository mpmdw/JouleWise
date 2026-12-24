"""Project saved Qwen prefixes, including the recurrent state omitted by kv-size.

Run with python3 -m joulewise.cache_size. The llama.cpp-seq-v4 profile
assumes the pinned writer, one text sequence and stream, one token ID per
occupied position, F16 K/V, untransposed V, F32 recurrent state, main
layers only and no rollback. No runtime or model files are inspected.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from joulewise.kv_size import bytes_per_token, format_bytes


PROJECTION_VERSION = "cache-size/v1"
LLAMA_SEQ_V4 = "llama.cpp-seq-v4"
LLAMA_CPP_REVISION = "7b923e60af99239b876f33c192b736623ab573cf"
# src/llama-hparams.h and the n_layer_all assertion in src/llama-model.cpp.
_MAX_FILE_LAYERS = 512
_ARCHITECTURES = {
    "qwen3": ("Qwen3ForCausalLM", "Qwen3Model"),
    "qwen3_5": ("Qwen3_5ForConditionalGeneration",),
    "qwen3_5_text": ("Qwen3_5ForCausalLM", "Qwen3_5TextModel"),
}


@dataclass(frozen=True)
class Projection:
    """One saved prefix. Fixed and per-position bytes cover tensors alone."""

    model_type: str
    carrier: str | None
    positions: int
    attention_layers: int
    recurrent_layers: int
    mtp_layers_not_counted: int
    projected_fixed_bytes: int
    projected_bytes_per_position: int
    projected_tensor_bytes: int
    projected_file_bytes: int | None


def _count(value: Any, field: str, minimum: int = 1) -> int:
    if type(value) is not int or not minimum <= value <= 2**31 - 1:
        raise ValueError(f"{field} must be an integer from {minimum} to {2**31 - 1}")
    return value


def _check_hybrid_parameters(config: Mapping[str, Any]) -> None:
    # llama-model.cpp always selects IMROPE and F32 recurrent tensors for
    # this profile. Refuse conflicting metadata instead of inferring a variant.
    if config.get("mamba_ssm_dtype", "float32") != "float32":
        raise ValueError("this profile supports only float32 mamba_ssm_dtype")
    params = config.get("rope_parameters")
    if params is None:
        return  # The Qwen3.5 converter supplies default sections.
    if not isinstance(params, Mapping):
        raise ValueError("rope_parameters must be an object")
    allowed = {
        "mrope_interleaved", "mrope_section", "rope_type", "rope_theta", "partial_rotary_factor"
    }
    if any(key not in allowed for key in params):
        raise ValueError("unsupported rope_parameters field")
    if params.get("mrope_interleaved", True) is not True:
        raise ValueError("rope_parameters.mrope_interleaved must be true")
    if params.get("rope_type", "default") != "default":
        raise ValueError("unsupported rope_parameters.rope_type")
    for field, limit in (("rope_theta", sys.float_info.max), ("partial_rotary_factor", 1)):
        if field in params:
            value = params[field]
            if type(value) not in (float, int) or not 0 < value <= limit:
                raise ValueError(f"invalid rope_parameters.{field}")
    if "mrope_section" in params:
        sections = params["mrope_section"]
        if not isinstance(sections, list) or not 2 <= len(sections) <= 4:
            raise ValueError("rope_parameters.mrope_section requires 2 to 4 entries")
        for index, size in enumerate(sections):
            _count(size, f"rope_parameters.mrope_section[{index}]", 1 if index < 2 else 0)


def _check_layout(config: Mapping[str, Any]) -> None:
    if any(not isinstance(key, str) for key in config):
        raise ValueError("config keys must be strings")
    model_type = config.get("model_type")
    if model_type in ("qwen2", "llama"):
        raise ValueError(
            f"no sequence profile for model_type {model_type!r}. "
            "If every layer uses full attention, use python3 -m joulewise kv-size "
            "for tensor estimates only."
        )
    if not isinstance(model_type, str) or model_type not in _ARCHITECTURES:
        raise ValueError(
            f"no known cache layout for model_type {model_type!r}. "
            "Save the state at two lengths and compare the file sizes, "
            "or add a layout with its source."
        )
    if "architectures" in config:
        allowed = _ARCHITECTURES[model_type]
        if not any(config["architectures"] == [name] for name in allowed):
            raise ValueError(f"unsupported architectures for model_type {model_type!r}")
    if config.get("use_sliding_window", False) is not False:
        raise ValueError("use_sliding_window must be false or absent")
    if config.get("sliding_window") is not None:
        raise ValueError("sliding_window must be null or absent")
    if config.get("rope_scaling") is not None:
        raise ValueError("unsupported rope_scaling override")
    if model_type == "qwen3":
        if config.get("rope_parameters") is not None:
            raise ValueError("unsupported rope_parameters override for qwen3 position records")
    else:
        _check_hybrid_parameters(config)
    # conversion/base.py can replace text_config via a wrapper alias
    # before flattening the text tower. Geometry aliases can also win.
    for key in (
        "llm_config", "lm_config", "thinker_config", "language_config", "lfm",
        "sliding_window_pattern", "sliding_window_size", "swa_window_size", "use_swa",
        "multi_query", "attention_types", "recurrent_layers", "mrope_section",
        "num_kv_heads", "n_kv_heads", "n_heads", "n_head", "n_layers", "n_layer",
        "num_layers", "kv_head_dim",
        "key_head_dim", "value_head_dim", "k_head_dim", "v_head_dim",
    ):
        if key in config:
            raise ValueError(f"unsupported cache layout field {key}")


def _text_config(config: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(config, Mapping):
        raise ValueError("config JSON must be an object")
    _check_layout(config)
    if config["model_type"] == "qwen3_5":
        text = config.get("text_config")
        if not isinstance(text, Mapping):
            raise ValueError("qwen3_5 requires a text_config object")
        if text.get("model_type") != "qwen3_5_text":
            raise ValueError("expected text_config.model_type 'qwen3_5_text'")
        _check_layout(text)
        config = text
    if "text_config" in config:
        raise ValueError(f"unexpected text_config for model_type {config['model_type']!r}")
    return config


def _recurrent_layers(text: Mapping[str, Any], layers: int) -> int:
    kinds = text.get("layer_types")
    if text["model_type"] == "qwen3":
        for key in text:
            if key.startswith(("linear_", "mtp_", "mamba_")) or key == "full_attention_interval":
                raise ValueError(f"unexpected {key} for qwen3")
        if "layer_types" not in text:
            return 0
        interval = 1
        source = "qwen3"
    else:
        interval = _count(text.get("full_attention_interval"), "full_attention_interval")
        if not 1 < interval <= layers:
            raise ValueError("full_attention_interval must yield both layer types")
        source = f"full_attention_interval={interval}"

    if not isinstance(kinds, list) or len(kinds) != layers:
        raise ValueError("layer_types must be a list with num_hidden_layers entries")
    for index, kind in enumerate(kinds):
        expected = "full_attention" if (index + 1) % interval == 0 else "linear_attention"
        if kind != expected:
            raise ValueError(f"layer_types[{index}] must be {expected!r} for {source}")
    return kinds.count("linear_attention")


def _recurrent_bytes_per_layer(text: Mapping[str, Any]) -> int:
    kernel = _count(text.get("linear_conv_kernel_dim"), "linear_conv_kernel_dim", 2)
    hk = _count(text.get("linear_num_key_heads"), "linear_num_key_heads")
    hv = _count(text.get("linear_num_value_heads"), "linear_num_value_heads")
    dk = _count(text.get("linear_key_head_dim"), "linear_key_head_dim")
    dv = _count(text.get("linear_value_head_dim"), "linear_value_head_dim")
    if hv % hk:
        raise ValueError("linear_num_value_heads must be divisible by linear_num_key_heads")
    # qwen35.cpp reshapes the state into Hv squares of side Dv.
    if dk != dv:
        raise ValueError("linear_key_head_dim must equal linear_value_head_dim")

    # conversion/qwen.py sets inner = Hv * Dv and state = Dk.
    # llama-hparams.cpp n_embd_r() and n_embd_s() return uint32_t counts.
    inner = hv * dv
    history = (kernel - 1) * (inner + 2 * hk * dk)
    state = dk * inner
    if max(history, state) >= 2**32:
        raise ValueError("linear attention dimensions overflow the recurrent row size")
    return 4 * (history + state)


def project(config: Mapping[str, Any], positions: int, carrier: str | None = None) -> Projection:
    """Project one occupied length from raw HF config. Refuse unknown layouts."""
    _count(positions, "--positions")
    if carrier not in (None, LLAMA_SEQ_V4):
        raise ValueError(f"unsupported --carrier {carrier!r}, expected {LLAMA_SEQ_V4}")
    text = _text_config(config)
    layers = _count(text.get("num_hidden_layers"), "num_hidden_layers")
    heads = _count(text.get("num_attention_heads"), "num_attention_heads")
    kv_heads = _count(text.get("num_key_value_heads"), "num_key_value_heads")
    dim = _count(text.get("head_dim"), "head_dim")
    if heads % kv_heads:
        raise ValueError("num_attention_heads must be divisible by num_key_value_heads")
    if kv_heads * dim >= 2**32:
        raise ValueError("num_key_value_heads times head_dim overflows the K/V row size")

    recurrent = _recurrent_layers(text, layers)
    attention = layers - recurrent
    fixed = mtp = 0
    if recurrent:
        if carrier is None:
            raise ValueError(
                f"{recurrent} of {layers} layers keep a recurrent state, and config.json "
                "does not say how it is stored. If llama.cpp wrote the file, "
                f"add --carrier {LLAMA_SEQ_V4}. No other format is supported yet."
            )
        mtp = _count(text.get("mtp_num_hidden_layers"), "mtp_num_hidden_layers", 0)
        fixed = recurrent * _recurrent_bytes_per_layer(text)

    slope = bytes_per_token(attention, kv_heads, dim, dtype_bytes=2)
    tensors = fixed + slope * positions
    file_bytes = None
    if carrier == LLAMA_SEQ_V4:
        if layers + mtp > _MAX_FILE_LAYERS:
            raise ValueError(
                "num_hidden_layers plus any mtp_num_hidden_layers exceeds the 512-layer profile"
            )
        # state_seq_save_file writes 12 header bytes and a 4-byte ID per position.
        # KV state adds 24 fixed bytes and 12 per position (+12 for M-RoPE).
        # Each layer has two 12-byte tensor headers. One recurrent cell adds 20.
        headers = 12 + 24 + 24 * layers + (20 if recurrent else 0)
        per_position = 4 + 12 + (12 if text["model_type"] == "qwen3_5_text" else 0)
        file_bytes = tensors + headers + positions * per_position
        if file_bytes >= 2**63:
            raise ValueError("projected file size exceeds the signed 64-bit offset range")
    return Projection(
        model_type=text["model_type"], carrier=carrier, positions=positions,
        attention_layers=attention, recurrent_layers=recurrent, mtp_layers_not_counted=mtp,
        projected_fixed_bytes=fixed, projected_bytes_per_position=slope,
        projected_tensor_bytes=tensors, projected_file_bytes=file_bytes,
    )


def _read_config_text(path: Path) -> str:
    from joulewise.authentication_io import (
        V2AuthenticationInputError,
        ensure_grammar_verdict,
        forced_grammar,
        read_authentication_input,
    )

    label = "Cache-size config"
    try:
        # Use the same snapshot for recording, strict validation and parsing.
        # Outside a v2 session the reader alone does not check the grammar.
        raw = read_authentication_input(path, grammar="json", label=label)
        ensure_grammar_verdict(
            raw, hashlib.sha256(raw).hexdigest(), forced_grammar(str(path.resolve()), "json"),
            vocabulary_flag=False, label=label,
        )
        return raw.decode("utf-8")
    except V2AuthenticationInputError as exc:
        raise ValueError(str(exc)) from exc


def _positions(value: str) -> list[int]:
    counts = []
    for field in value.split(","):
        field = field.strip(" \t\r\n\v\f")
        digits = field.lstrip("0") or "0"
        if not field.isascii() or not field.isdecimal() or len(digits) > 10:
            raise ValueError("--positions requires comma-separated positive integers")
        counts.append(_count(int(digits), "--positions"))
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m joulewise.cache_size", allow_abbrev=False,
        description="Project saved Qwen3 or Qwen3.5 prefix bytes from a local HF config.",
        epilog="One text sequence, F16 K/V, untransposed V, F32 recurrent state, no rollback.",
    )
    parser.add_argument(
        "--version", action="version",
        version=f"{PROJECTION_VERSION} {LLAMA_SEQ_V4} {LLAMA_CPP_REVISION}",
    )
    parser.add_argument("config", metavar="CONFIG", type=Path)
    parser.add_argument(
        "--positions", required=True, action="append", help="saved position counts, e.g. 127,8191"
    )
    parser.add_argument(
        "--carrier", choices=[LLAMA_SEQ_V4], help="required for Qwen3.5 and file sizes"
    )
    args = parser.parse_args(argv)
    try:
        counts = _positions(",".join(args.positions))
        config = json.loads(_read_config_text(args.config))
        rows = [project(config, count, args.carrier) for count in counts]
    except (OSError, ValueError, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    first = rows[0]
    print(
        f"cache-size: model_type={first.model_type} carrier={first.carrier or 'none'} "
        f"attention_layers={first.attention_layers} recurrent_layers={first.recurrent_layers} "
        f"mtp_layers_not_counted={first.mtp_layers_not_counted} "
        f"projected_fixed_bytes={first.projected_fixed_bytes} "
        f"projected_bytes_per_position={first.projected_bytes_per_position}"
    )
    for row in rows:
        file_bytes = row.projected_file_bytes
        print(
            f"cache-size-total: positions={row.positions} "
            f"projected_tensor_bytes={row.projected_tensor_bytes} "
            f"human={format_bytes(row.projected_tensor_bytes)} "
            f"projected_file_bytes={file_bytes if file_bytes is not None else 'unknown'}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
