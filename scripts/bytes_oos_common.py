"""Shared file formats and frozen-code pins for RL-245."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/bytes_oos")
PREDICTIONS = CONFIG / "oos_predictions.json"
MANIFEST = CONFIG / "oos_manifest.json"
ADDENDUM = Path("docs/registrations/bytes_oos_addendum_2026-12.md")
BASE = "1aca17e27"
BUILDER_SHA = "909b3fb0f2e8578a0f95dd0421f270bd7c727e6a769c241827173dff80663eb0"
ESTIMATOR_SHA = "18582818c7e03bad148b54dce8b8d60a62e2ffc5597e701ae3ab0418dffc0a71"
REGISTERED_MANIFEST_SHA = "76452108c1a10b1f63b48fc95b306b6c4aa936a0d2e94244be65dc067c356264"
MANIFEST_SCHEMA = "joulewise.bytes_oos_manifest.v1"
PREDICTION_SCHEMA = "joulewise.bytes_oos_predictions.v1"
END_T0_BEFORE = "2026-12-11T16:00:00-08:00"
CUTOFF = "2026-12-14T23:59:59-08:00"
BOUNDARIES = ("rails", "DC input", "rest")
GROUP_FIELDS = ("selection", "basis", "boundary")
GROUPS = tuple(itertools.product(
    ("primary", "flagged-inclusive"), ("gross primary", "idle-subtracted secondary"), BOUNDARIES,
))
HYPOTHESES = ("bytes", "resident", "time")
PACKS = (
    (10, ("minicpm5-2b-8bit", "glm-4p7-flash")),
    (11, ("minicpm5-2b-4bit", "gemma4-26b-a4b")),
    (12, ("nemotron35-lightning",)),
)
RESERVE = "qwen36-35b-a3b"
RESERVE_REASONS = ("load_or_kv_failed", "vendor_router_difference")


class Refused(ValueError):
    """A fixed check refused, named by a stable code."""


def require(condition, code):
    if not condition:
        raise Refused(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def read_json(path):
    return json.loads(Path(path).read_bytes())


def checked_json(path, expected):
    raw = Path(path).read_bytes()
    require(sha(raw) == hex_digest(expected), "digest_mismatch")
    return json.loads(raw)


def named_digest(path, filename):
    fields = Path(path).read_text().split()
    require(len(fields) in (1, 2) and (len(fields) == 1 or fields[1].lstrip("*") == filename),
            "invalid_digest_sidecar")
    return hex_digest(fields[0])


def hex_digest(value, length=64):
    require(isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{length}}}", value), "invalid_digest")
    return value


def load_code(path, name, expected=None):
    path = Path(path).resolve()
    raw = path.read_bytes()
    if expected is not None:
        require(sha(raw) == expected, "frozen_source_digest_mismatch")
    module = types.ModuleType(name)
    module.__file__ = str(path)
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        exec(compile(raw, str(path), "exec"), module.__dict__)
    finally:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
    return module


def frozen_estimator(root):
    root = Path(root).resolve()
    sys.path.insert(0, str(root))
    return load_code(root / "joulewise/bytes_analysis.py", "_rl245_estimator", ESTIMATOR_SHA)


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def predictors(row):
    return (row["W_bytes"] + row["KV_bytes"]) / 1e9, row["R_bytes"] / 1e9


def validate_manifest(manifest, roster=None):
    require(manifest["schema"] == MANIFEST_SCHEMA, "manifest_schema")
    rows = manifest["models"]
    require(len(rows) == len({r["model"] for r in rows}) == len({r["model_id"] for r in rows}) == 5
            and all(r["role"] == "heldout" and type(r["moe"]) is bool and r["tier"] is False for r in rows),
            "manifest_family")
    require(sum(r["moe"] for r in rows) == 3, "manifest_moe_count")
    require(len({r["config_key"] for r in rows}) == 5, "manifest_config_keys")
    for row in rows:
        require(row["cell_ids"] == ["bytes-" + row["model_id"] + "-decode"], "manifest_cell")
        require(type(row["W_bytes"]) is int and row["W_bytes"] > 0
                and type(row["KV_bytes"]) is int and row["KV_bytes"] >= 0
                and type(row["R_bytes"]) is int and row["R_bytes"] > 0, "manifest_bytes")
        require(row["b_bytes"] == row["W_bytes"] + row["KV_bytes"]
                and all(row[key + "_GB"] == row[key + "_bytes"] / 1e9 for key in ("b", "W", "KV", "R")),
                "manifest_byte_arithmetic")
    if roster is not None:
        models = selected_roster(roster, manifest["substitution"])
        require([r["model_id"] for r in rows] == [r["model_id"] for r in models], "manifest_roster")
        for row, model in zip(rows, models):
            require(all(row[k] == model[k] for k in ("model", "repo", "revision", "moe")),
                    "manifest_model_identity")
    return rows


def selected_roster(roster, substitution):
    models = {r["model_id"]: r for r in roster}
    order = [model for _, members in PACKS for model in members]
    if substitution is not None:
        require(set(substitution) == {"replaces", "reason", "evidence_sha256"}
                and substitution["replaces"] in order and models[substitution["replaces"]]["moe"]
                and substitution["reason"] in RESERVE_REASONS, "reserve_rule")
        hex_digest(substitution["evidence_sha256"])
        order[order.index(substitution["replaces"])] = RESERVE
    return [models[k] for k in order]


def pack_order(substitution):
    replaced = substitution["replaces"] if substitution else None
    forward = [(number, 1, tuple(RESERVE if k == replaced else k for k in members))
               for number, members in PACKS]
    return forward + [(number, 2, members[::-1]) for number, _, members in reversed(forward)]


def pack_id(number, pass_id):
    return f"bytes-s{number}-p{pass_id}"


def emit(root, files, *, check=False):
    root = Path(root)
    for relative, raw in files.items():
        path = root / relative
        if check:
            require(path.is_file() and path.read_bytes() == raw, f"generated_drift:{relative}")
        elif not path.exists() or path.read_bytes() != raw:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
