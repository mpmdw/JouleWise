"""RL-238 N1 schedule and content-addressed cadence kit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from joulewise.adapters.n1_timing import ARMS, PHASES


RUNNER_KIND = "n1-edge-v1"
KIT_SCHEMA = "joulewise.cadence_campaign_kit.n1.v1"
LEG_SCHEMA = "joulewise.cadence_leg_spec.n1.v1"
SCHEDULE_SCHEMA = "joulewise.n1_edge_schedule.v1"
INPUTS_SCHEMA = "joulewise.n1_edge_inputs.v1"
ROW_SCHEMA = "joulewise.n1_edge.v1"
MODELS = ("qwen3-1p7b", "qwen3-8b")
WORKLOADS = {"D42": 42, "P2048": 2048}
CELLS = tuple((model, workload) for model in MODELS for workload in WORKLOADS)
COOLDOWN_CAP_S = 300
LEG_BUDGET_S = 200
# Keep the full cooldown cap available after the idle, warm-up and request.
LEG_CAP_S = 435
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


def draw(seed, *parts):
    return digest("/".join(map(str, ("n1-edge-v1", seed, *parts))).encode())


def schedule(seed, span):
    """Two randomized rounds, with half of round two in each of four spans.

    Each cell's half-round phase pairs alternate across spans, so every arm by
    phase by cell occurs exactly six times in production. Smoke covers every
    cell and arm once and cycles through all four phases across the cells.
    """
    if type(seed) is not int or not 0 <= seed < 2**63 or type(span) is not int or span not in range(5):
        raise ValueError("N1 schedule requires a 63-bit nonnegative seed and span 0..4")
    span_id = "smoke" if span == 0 else f"s{span}"
    campaign = f"n1-edge-{span_id}"
    order = sorted(CELLS, key=lambda cell: draw(seed, "cell", *cell))
    order = order[span - 1:] + order[:span - 1] if span else order
    rows = []
    for block, (model, workload) in enumerate(order, 1):
        cell = (model, workload)
        phases = sorted(PHASES, key=lambda phase: draw(seed, "half", *cell, phase))
        if span:
            half = ((span - 1) % 2) * 2
            rounds = (PHASES, phases[half:half + 2])
        else:
            rounds = ((PHASES[block - 1],),)
        for round_index, round_phases in enumerate(rounds, 1):
            assignments = sorted(
                ((arm, phase) for arm in ARMS for phase in round_phases),
                key=lambda assignment: draw(seed, span, *cell, round_index, *assignment),
            )
            for arm, phase in assignments:
                rows.append({
                    "schema": LEG_SCHEMA, "campaign_id": campaign, "leg_id": f"L{len(rows) + 1:03d}",
                    "seed": int(draw(seed, span, *cell, round_index, arm, phase)[:15], 16),
                    "start_band": "q0", "model": model, "workload": workload,
                    "arm": arm, "phase_cmd": phase, "gap_ms": ARMS[arm], "block": block,
                    "round": round_index,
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
    expected = {"schema", "configs", "policy", "soak_config"}
    keys = {f"{model}/{workload}" for model, workload in CELLS}
    if (
        not isinstance(doc, dict) or set(doc) != expected or doc["schema"] != INPUTS_SCHEMA
        or not isinstance(doc["configs"], dict) or set(doc["configs"]) != keys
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
