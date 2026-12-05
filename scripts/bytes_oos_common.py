"""Shared file formats and frozen-code pins for RL-245."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/bytes_oos")
PREDICTIONS = CONFIG / "oos_predictions.json"
MANIFEST = CONFIG / "oos_manifest.json"
ADDENDUM = Path("docs/registrations/bytes_oos_addendum_2026-12.md")
COMMITMENT_FILES = (PREDICTIONS, PREDICTIONS.with_suffix(".sha256"), MANIFEST, ADDENDUM)
LOOP_ROOT = Path("/Users/edr/night-b6/loop-bytes-oos")
LOOP_MARKERS = frozenset(("state.json", "attempts.jsonl", "collection.active", "loop.lock",
                          "packs", "staging", "mail", "wake"))
OOS_SESSION = re.compile(r"(?:r[0-9]+-)?bytes-s(?:10|11|12)-p[12](?:[-_.].+)?")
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


def runtime_pin(receipt, model, source):
    from joulewise.identity_pins import STACK_IDENTITY_FIELDS, stack_identity_sha256

    require(receipt["model_source"] == str(source) and receipt["model_revision"] == model["revision"],
            "C4_model_identity")
    artifact = hex_digest(receipt["model_artifact_sha256"])
    runtime = hex_digest(receipt["runtime_identity_sha256"])
    stack = receipt["stack_identity"]
    require(set(stack) == set(STACK_IDENTITY_FIELDS) and stack["model_artifact_sha256"] == artifact
            and stack_identity_sha256(stack) == runtime, "C4_runtime_identity")
    return {"model_source": str(source), "model_name": model["model"], "model_revision": model["revision"],
            "model_artifact_sha256": artifact, "runtime_identity_sha256": runtime,
            "stack_identity": stack, "flags": []}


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


def add_commitment_options(parser):
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--loop-root", type=Path, default=LOOP_ROOT)
    parser.add_argument("--sessions-root", type=Path, help="default: the loop root's sibling sessions directory")


def directory_names(path):
    try:
        return {entry.name for entry in path.iterdir()}
    except FileNotFoundError:
        require(not path.is_symlink(), "measurement_state_unavailable")
        return set()
    except OSError:
        raise Refused("measurement_state_unavailable") from None


def require_no_measurement(loop_root, sessions_root=None):
    # Only names matter. No state, attempt, key, or session file is opened.
    loop_root = Path(loop_root)
    sessions_root = Path(sessions_root) if sessions_root is not None else loop_root.parent / "sessions"
    require(not (directory_names(loop_root) & LOOP_MARKERS)
            and not any(OOS_SESSION.fullmatch(name) for name in directory_names(sessions_root)),
            "postmeasurement_commitment")


def git_at(path, *args, raw=None):
    return subprocess.run(["git", "-C", str(path), *args], input=raw, capture_output=True)


def enclosing_repo(path):
    path = path.resolve()
    while not path.is_dir():
        path = path.parent
    result = git_at(path, "rev-parse", "--show-toplevel")
    if result.returncode:
        require(b"not a git repository" in result.stderr, "commitment_head_unavailable")
        return None
    return Path(result.stdout.decode().rstrip("\n")).resolve()


def require_uncommitted(root, *, targets=(), draft=None):
    root = Path(root).resolve()
    paths = tuple(dict.fromkeys((*COMMITMENT_FILES, *targets)))
    for relative in paths:
        path = root / relative
        if path.exists() or path.is_symlink():
            require(relative == ADDENDUM and draft is not None and not path.is_symlink()
                    and path.is_file() and path.stat().st_size == len(draft) and path.read_bytes() == draft,
                    "commitment_already_exists")

    repo = enclosing_repo(root)
    if repo is None:
        return
    head = git_at(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    if head.returncode == 1:
        # An initialized but unborn checkout has no committed files.
        return
    require(head.returncode == 0, "commitment_head_unavailable")
    names = {(root / name).relative_to(repo).as_posix(): name for name in paths}
    tree = git_at(repo, "ls-tree", "-rz", "HEAD", "--", *names)
    require(tree.returncode == 0, "commitment_head_unavailable")
    for entry in tree.stdout.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        require(names.get(path.decode()) == ADDENDUM and draft is not None, "commitment_already_exists")
        digest = git_at(repo, "hash-object", "--stdin", raw=draft)
        require(digest.returncode == 0 and meta.split()[1] == b"blob" and meta.split()[2] == digest.stdout.strip(),
                "commitment_already_exists")


def guard_commitment(root, args, *, targets=(), draft=None):
    if not args.check:
        require_uncommitted(root, targets=targets, draft=draft)
        require_no_measurement(args.loop_root, args.sessions_root)


def emit(root, files, *, check=False, exclusive=False, draft=None):
    root = Path(root)
    for relative, raw in files.items():
        path = root / relative
        if check:
            require(path.is_file() and path.read_bytes() == raw, f"generated_drift:{relative}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if exclusive:
            if relative == ADDENDUM and draft is not None and path.is_file() and not path.is_symlink():
                require(path.stat().st_size == len(draft) and path.read_bytes() == draft, "commitment_already_exists")
                path.write_bytes(raw)
            else:
                try:
                    with path.open("xb") as stream:
                        stream.write(raw)
                except FileExistsError:
                    raise Refused("commitment_already_exists") from None
        elif not path.exists() or path.read_bytes() != raw:
            path.write_bytes(raw)
