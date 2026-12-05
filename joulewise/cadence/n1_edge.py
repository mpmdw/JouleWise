"""RL-238 N1 schedule and content-addressed cadence kit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import subprocess

from joulewise.adapters.n1_timing import ARMS, PHASES


RUNNER_KIND = "n1-edge-v1"
KIT_SCHEMA = "joulewise.cadence_campaign_kit.n1.v1"
LEG_SCHEMA = "joulewise.cadence_leg_spec.n1.v1"
SCHEDULE_SCHEMA = "joulewise.n1_edge_schedule.v1"
INPUTS_SCHEMA = "joulewise.n1_edge_inputs.v1"
ROW_SCHEMA = "n1-edge-v1/rows/1"
ROWS_NAME = "n1_rows.jsonl"
MASTER_SEED = "n1-edge-v1/2026-12-04"
MODELS = ("qwen3-1p7b", "qwen3-8b")
WORKLOADS = {"D42": 42, "P2048": 2048}
CELLS = tuple((model, workload) for model in MODELS for workload in WORKLOADS)
BLOCK_CELLS = (CELLS[1], CELLS[3], CELLS[0], CELLS[2])
BLOCK_ORDERS = ((0, 1, 2, 3), (1, 3, 0, 2), (2, 0, 3, 1), (3, 2, 1, 0))
COOLDOWN_CAP_S = 300
LEG_BUDGET_S = 200
# 300 s gate + 15 s final probe/teardown + 210 s benchmark + 5 s dispatch/export.
LEG_CAP_S = COOLDOWN_CAP_S + 15 + 210 + 5
MIN_S1_FREE_BYTES = 25_000_000_000
BATCH_WINDOW = "02:00-02:35"
SOAK_WINDOW = "11:45-13:15"
TEMPLATE = {
    "timezone": "America/Los_Angeles", "t0_rule": "free", "soak_s": 1950,
    "fixed_overhead_s": 1200, "leg_budget_s": LEG_BUDGET_S,
    "leg_worst_case_s": LEG_CAP_S, "redo_quota": 0,
}
STOP_RULES = {"contaminated_redos_scope": "span", "contaminated_redos_max": 1, "leg_time_factor": 1.5}
SPEC_KEYS = {
    "schema", "campaign_id", "leg_id", "seed", "start_band", "model", "workload",
    "arm", "phase_cmd", "gap_ms", "block", "round",
}
HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def encode(document):
    return (json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def span_id(kit):
    return f"S{kit['span']}"


def require_s1_disk(kit, output):
    if kit["span"] != 1:
        return
    path = Path(output).resolve()
    while not path.exists():
        path = path.parent
    available = shutil.disk_usage(path).free
    if available < MIN_S1_FREE_BYTES:
        raise ValueError(f"N1 S1 needs 25 GB free on the output volume ({available} bytes available)")


def os_build():
    build = subprocess.check_output(["/usr/bin/sw_vers", "-buildVersion"], text=True, timeout=10).strip()
    if not build:
        raise ValueError("N1 OS build unavailable")
    return build


def run_row(spec, status):
    seq = int(spec["leg_id"][1:])
    span = spec["campaign_id"].rsplit("-", 1)[1]
    return {
        "schema": ROW_SCHEMA, "kind": "run", "span_id": "S0" if span == "smoke" else span.upper(),
        "seq": seq, "run_id": f"{spec['campaign_id']}-{spec['leg_id'].lower()}",
        "model": spec["model"], "workload": spec["workload"], "arm": spec["arm"],
        "phase_cmd": spec["phase_cmd"], "gap_ms_cmd": spec["gap_ms"], "status": status,
        "bundle": None, "part1_exclusions": [], "battery_assist": None, "quiet_cpu_ok": None,
        "phase_fallback": False, "output_tokens": None, "output_token_ids_sha256": None,
        "stamps": {name: None for name in ("quiet_start_s", "prefill_start_s", "prefill_end_s",
                                           "decode_start_s", "decode_end_s", "fence_call_s")},
        "ordering": None,
    }


def draw(seed, *parts):
    return digest("/".join(map(str, ("n1-edge-v1", seed, *parts))).encode())


def schedule(seed, span):
    """Expand the registration's block order and SHA-256-seeded shuffle."""
    if not isinstance(seed, str) or not seed or type(span) is not int or span not in range(5):
        raise ValueError("N1 schedule requires a nonempty seed and span 0..4")
    span_id = "smoke" if span == 0 else f"s{span}"
    campaign = f"n1-edge-{span_id}"
    order = BLOCK_ORDERS[span - 1] if span else (0, 3)
    rows = []
    for block, cell in enumerate(order):
        model, workload = BLOCK_CELLS[cell]
        if span:
            phases = tuple((phase, 2 if index in ((span - 1) % 4, span % 4) else 1)
                           for index, phase in enumerate(PHASES))
        else:
            phases = tuple((phase, 1) for phase in PHASES[block::2])
        assignments = [(arm, phase, replicate) for arm in ARMS for phase, count in phases
                       for replicate in range(count)]
        block_seed = int.from_bytes(hashlib.sha256(f"{seed}/S{span}/{block}".encode()).digest()[:8], "big")
        random.Random(block_seed).shuffle(assignments)
        for arm, phase, replicate in assignments:
            rows.append({
                "schema": LEG_SCHEMA, "campaign_id": campaign, "leg_id": f"L{len(rows) + 1:03d}",
                "seed": int(draw(seed, span, block, replicate, arm, phase)[:15], 16),
                "start_band": "q0", "model": model, "workload": workload,
                "arm": arm, "phase_cmd": phase, "gap_ms": ARMS[arm], "block": block + 1,
                "round": replicate + 1,
            })
    return {"schema": SCHEDULE_SCHEMA, "span": span, "master_seed": seed, "legs": rows}


def validate_spec(spec):
    if (
        not isinstance(spec, dict) or set(spec) != SPEC_KEYS or spec["schema"] != LEG_SCHEMA
        or spec["campaign_id"] not in {"n1-edge-smoke", *(f"n1-edge-s{i}" for i in range(1, 5))}
        or not isinstance(spec["leg_id"], str) or re.fullmatch(r"L00[1-9]|L0[1-6][0-9]|L07[0-2]", spec["leg_id"]) is None
        or type(spec["seed"]) is not int or not 0 <= spec["seed"] < 2**63
        or spec["start_band"] != "q0" or spec["model"] not in MODELS or spec["workload"] not in WORKLOADS
        or spec["arm"] not in ARMS or type(spec["phase_cmd"]) not in (int, float) or spec["phase_cmd"] not in PHASES
        or type(spec["gap_ms"]) is not int or spec["gap_ms"] != ARMS[spec["arm"]]
        or type(spec["block"]) is not int or spec["block"] not in range(1, 5)
        or type(spec["round"]) is not int or spec["round"] not in (1, 2)
    ):
        raise ValueError("invalid N1 leg spec")
    return spec


def make_kit(roster, frozen, inputs_sha256):
    rows = roster["legs"]
    return {
        "schema": KIT_SCHEMA, "campaign_id": rows[0]["campaign_id"],
        "runner": {"kind": RUNNER_KIND}, "frozen": frozen,
        "schedule_sha256": digest(encode(roster)), "master_seed": roster["master_seed"],
        "span": roster["span"], "legs": rows, "inputs_sha256": inputs_sha256,
        "span_template": TEMPLATE | {"legs_per_span": len(rows)},
        "desk": {"adapter": "leg-summary-v1"}, "stop_rules": STOP_RULES.copy(),
        "cooldown_cap_s": COOLDOWN_CAP_S, "brackets": False, "e3_status": "not_estimable",
    }


def validate_kit(kit, *, batch_window=None):
    from joulewise.cadence.kit import HEX40, PATH_RE, KitError

    try:
        roster = schedule(kit["master_seed"], kit["span"])
        frozen = kit["frozen"]
        paths = frozen["paths"]
        if (
            set(frozen) != {"commit", "paths"} or not HEX40.fullmatch(frozen["commit"]) or not paths
            or not all(PATH_RE.fullmatch(p) and ".." not in Path(p).parts and HEX64.fullmatch(h)
                       for p, h in paths.items())
            or not HEX64.fullmatch(kit["inputs_sha256"])
            or kit["master_seed"] != MASTER_SEED
            or kit != make_kit(roster, frozen, kit["inputs_sha256"])
        ):
            raise ValueError("kit fields or roster differ from the N1 schedule")
    except (KeyError, ValueError, AttributeError, TypeError) as error:
        raise KitError([f"N1 kit: {error}"]) from error
    return kit


def check_schedule(kit, directory):
    from joulewise.cadence.kit import KitError

    wanted = kit["schedule_sha256"]
    path = directory / f"schedule-{wanted}.json"
    expected = encode(schedule(kit["master_seed"], kit["span"]))
    try:
        if path.read_bytes() == expected:
            return
    except OSError:
        pass
    raise KitError([f"N1 schedule {wanted} is missing or differs from its kit"])


def read_inputs(path, expected_sha256=None):
    """Validate the manifest's shape. Open referenced files only on the runner."""
    from joulewise.cadence.kit import _unique

    raw = path.read_bytes()
    if expected_sha256 is not None and digest(raw) != expected_sha256:
        raise ValueError("N1 inputs digest differs from the kit")
    doc = json.loads(raw, object_pairs_hook=_unique)
    expected = {"schema", "configs", "policy", "soak_config", "part1_os_build"}
    keys = {f"{model}/{workload}" for model, workload in CELLS}
    if (
        not isinstance(doc, dict) or set(doc) != expected or doc["schema"] != INPUTS_SCHEMA
        or not isinstance(doc["configs"], dict) or set(doc["configs"]) != keys
        or not isinstance(doc["part1_os_build"], str) or not doc["part1_os_build"].strip()
    ):
        raise ValueError("invalid N1 inputs manifest")
    for record in (*doc["configs"].values(), doc["policy"], doc["soak_config"]):
        if (
            not isinstance(record, dict) or set(record) != {"path", "sha256"}
            or not isinstance(record["path"], str) or not record["path"] or Path(record["path"]).is_absolute()
            or ".." in Path(record["path"]).parts
            or not isinstance(record["sha256"], str) or not HEX64.fullmatch(record["sha256"])
        ):
            raise ValueError("N1 input pin requires a relative path and SHA-256")
    return doc, digest(raw)


def pinned_input(directory, record):
    path = directory / record["path"]
    raw = path.read_bytes()
    if digest(raw) != record["sha256"]:
        raise ValueError("N1 input digest mismatch")
    return path, raw
