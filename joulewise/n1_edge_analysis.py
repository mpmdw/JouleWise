"""N1 phase-edge validation: the frozen analysis.

Registration: ``docs/registrations/n1_edge_v1.md`` (the ONE home for every
rule below; section numbers in comments point there). Input contract:
``docs/registrations/n1_edge_v1.schema.json`` (rows written by the N1
harness, one rows file per span). This module is run once, by the magistrate,
on the closed collection, and its output record is the registered result.

Part 1 code is reused by import and never re-implemented:

* records and the trace-shift bound m come from the reducer's own anchor
  derivation, ``joulewise/reduce.py:1735`` (``_derive_anchor_context``), read
  through ``joulewise/bundle_read.py:237`` (``BundleReader``);
* every held-average overlap is ``joulewise/reduce.py:167`` (``_integrate``);
* the fixed-edge enclosure is
  ``scripts/paper/partial_record_enclosure.py:98`` (``enclose_phase``);
* the edge fit is ``joulewise/powermetrics_fiducial.py:912``
  (``detect_pulses``) with its unmodified loss and tolerance;
* Student-t quantiles and the regularized incomplete beta are
  ``joulewise/analysis_engine/distributions.py:131`` and ``:89``.

New code is limited to the quiet-level edge rule, the stratified Welch
estimator, the admission checks and the registered words and sentences.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import random
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from joulewise.analysis_engine.distributions import (
    _regularized_incomplete_beta,
    student_t_quantile,
)
from joulewise.bundle_read import BundleReader, BundleReadError, TracePoint, Window
from joulewise.powermetrics_fiducial import CommandedPulse, TraceInterval, detect_pulses
from joulewise.reduce import REDUCER_VERSION, _derive_anchor_context, _integrate

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = REPO_ROOT / "docs" / "registrations" / "n1_edge_v1.schema.json"
ENCLOSURE_PATH = REPO_ROOT / "scripts" / "paper" / "partial_record_enclosure.py"

ROWS_SCHEMA_ID = "n1-edge-v1/rows/1"
RECORD_SCHEMA_ID = "n1-edge-v1/analysis-record/1"

# ---------------------------------------------------------------- §3 design
MODELS = ("qwen3-1p7b", "qwen3-8b")
WORKLOADS = ("D42", "P2048")
ARMS = ("native", "sync0", "sync1000")
PHASES = (0.0, 0.25, 0.5, 0.75)
COUNTED_SPANS = ("S1", "S2", "S3", "S4")
RUNS_PER_SPAN = 72
OUTPUT_TOKENS = 512
GAP_MS = 1000
SYNC_ARMS = ("sync0", "sync1000")
MASTER_SEED = "n1-edge-v1/2026-12-04"
BLOCK_PAIRS = {
    "a": ("qwen3-1p7b", "P2048"),
    "b": ("qwen3-8b", "P2048"),
    "c": ("qwen3-1p7b", "D42"),
    "d": ("qwen3-8b", "D42"),
}
BLOCK_ORDER = {"S1": "abcd", "S2": "bdac", "S3": "cadb", "S4": "dcba"}
SMOKE_BLOCKS = (
    (("qwen3-1p7b", "P2048"), (0.0, 0.5)),
    (("qwen3-8b", "D42"), (0.25, 0.75)),
)

# ------------------------------------------------------------ §5 admission
GAP_TOLERANCE_MS = 20.0
STAMP_BUNDLE_TOLERANCE_S = 1e-6
RECORD_GAP_FACTOR = 1.8
EDGE_NEIGHBOURHOOD_RECORDS = 2
GAP_GUARD_RECORDS_MIN = 2
DWELL_S = 1.0
LOAD_CORRELATED_CODE = "n1.quiet_cpu"

# ----------------------------------------------------------- §6-§7 analysis
NOMINAL_RECORD_W_S = 0.13
LATE_LEVEL_RECORDS = 3
KEPT_MIN_PER_ARM = 16
STRATUM_MIN = 2
SYNC0_MIN = 12
FAMILY_ALPHA = 0.05
BONFERRONI_CELLS = 4
E1_QUANTILE = 1.0 - FAMILY_ALPHA / (2 * BONFERRONI_CELLS)
DESCRIPTIVE_QUANTILE = 0.975
A0_PREFIX_TRIM_S = 3 * NOMINAL_RECORD_W_S
A0_RELATIVE = 0.01
E3_N_MIN = 60
E3_UNDETECTED_MAX_FRACTION = 0.10
E3_P0 = 0.05
E3_CONFIDENCE = 0.95
E3_FIT_PRE_S = 2.0
E3_FIT_POST_S = 1.0

# Table S5 of Paper 1: the published average first-kind timing bound, J.
TAU_J: dict[tuple[str, str], float] = {
    ("qwen3-1p7b", "decode"): 1.69,
    ("qwen3-1p7b", "prefill"): 2.31,
    ("qwen3-8b", "decode"): 2.39,
    ("qwen3-8b", "prefill"): 2.41,
}
# Target cell -> (source workload, sign). The internal edge only moves energy
# between the two phases, so the decode-cell error is minus the D42 prefill one.
CELLS: tuple[tuple[str, str, str, int], ...] = (
    ("qwen3-1p7b", "decode", "D42", -1),
    ("qwen3-1p7b", "prefill", "P2048", 1),
    ("qwen3-8b", "decode", "D42", -1),
    ("qwen3-8b", "prefill", "P2048", 1),
)
MODEL_LABEL = {"qwen3-1p7b": "Qwen3-1.7B", "qwen3-8b": "Qwen3-8B"}

WITHIN = "WITHIN"
OUTSIDE = "OUTSIDE"
INDETERMINATE = "INDETERMINATE"
NOT_ESTIMABLE = "NOT ESTIMABLE"
E3_WITHIN = "WITHIN PULSE BOUND"
E3_OUTSIDE = "OUTSIDE PULSE BOUND"
ENCLOSED = "ENCLOSED"
VIOLATED = "VIOLATED"
PARTIAL = "PARTIAL"

# ------------------------------------------------------ §8 fixed sentences
SENTENCE_E1_LEAD = (
    "In a separate registered experiment on the same laptop and stack (N1), "
    "a device-synchronized 1 s pause placed prefill and decode in separate "
    "sampler records. Against the prefill energy identified that way, up to a "
    "measured idle-level allowance, the overlap allocation at the first-token "
    "edge differed by {beta} J [{lo}, {hi}] for the {cell} cell"
)
SENTENCE_E1_TAIL = {
    WITHIN: ", inside the timing allowance of {tau} J carried in its interval.",
    OUTSIDE: (
        ", more than the timing allowance of {tau} J carried in its interval; "
        "the reported value is an allocation with a measured edge error of this size."
    ),
    INDETERMINATE: (
        "; this does not settle whether the timing allowance of {tau} J covers "
        "the edge error."
    ),
}
SENTENCE_E1_NOT_ESTIMABLE = (
    "Phase attribution for the {cell} cell is reported without a measured "
    "phase-edge check; N1 could not estimate it ({reason})."
)
SENTENCE_SCOPE = (
    "N1 used the same sampler; it identifies the phase split by design, not by "
    "an independent instrument at the rail boundary."
)
SENTENCE_A0 = (
    " (prefill identity flagged: synchronization changed prefill energy by "
    "{d} J [{lo}, {hi}])"
)
SENTENCE_E3 = (
    "Fitted device-synchronized inference edges fell within the session's "
    "pulse-derived timing bound in {within} of {n} cases ({word})."
)
SENTENCE_E3_NOT_ESTIMABLE = (
    "N1 did not test whether the pulse-derived timing bound covers inference "
    "edges ({reason})."
)
SENTENCE_E2_VIOLATED = (
    "In {k} runs the identified phase energy fell outside the fixed-edge "
    "enclosure; the timing domain did not contain these edges."
)
SENTENCE_OS_BUILD = (
    "N1 ran on macOS build {n1}; Part 1's sessions ran on build {p1}."
)
SENTENCE_QUIET_CPU_UNOBSERVED = (
    "Outside-process CPU load during the request was not observed in N1, and "
    "during the pre-start quiet and the gap it was not observed for {n} of the "
    "{kept} kept runs (native {native}, sync0 {sync0}, sync1000 {sync1000}); "
    "the contention exclusion could not be applied where load was not observed."
)
HEADLINE_E1 = {
    "all_within": (
        "N1 found the first-token allocation error inside the timing allowance "
        "carried by each of the four Part 1 target cells."
    ),
    "any_outside": (
        "N1 found a first-token allocation error larger than the carried timing "
        "allowance for {cells}; those values are allocations with a measured "
        "edge error of that size."
    ),
    "unsettled": (
        "N1 did not settle whether the carried timing allowance covers the "
        "first-token allocation error for {cells}."
    ),
    "none": (
        "N1 ran but could not estimate the first-token allocation error; phase "
        "attribution is reported without a measured phase-edge check."
    ),
}
HEADLINE_E3 = {
    "WITHIN PULSE BOUND": (
        "Device-synchronized inference edges fell within the pulse-derived timing "
        "bound ({within} of {n})."
    ),
    "OUTSIDE PULSE BOUND": (
        "The pulse-derived timing bound did not cover {k} of {n} "
        "device-synchronized inference edges; the pulse-to-inference transfer "
        "assumption failed for these edges."
    ),
    "INDETERMINATE": (
        "Whether the pulse-derived timing bound covers inference edges was not "
        "settled ({within} of {n} within)."
    ),
    "NOT ESTIMABLE": "Pulse-to-inference transfer remains untested.",
}


class N1Refusal(ValueError):
    """A structured refusal with a stable code (never an energy-based one)."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


# =================================================================== input


def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _schema_problems(value: Any, schema: Mapping[str, Any], root: Mapping[str, Any], path: str) -> list[str]:
    """Validate ``value`` against the registered schema's keyword subset.

    Only the keywords the schema file uses are interpreted; an unknown keyword
    in the schema is itself a problem, so the file and this checker cannot
    drift apart silently.
    """

    known = {
        "$schema", "$id", "$ref", "$defs", "title", "description", "oneOf",
        "type", "enum", "const", "required", "additionalProperties",
        "properties", "pattern", "minimum", "minLength", "items", "uniqueItems",
    }
    unknown = set(schema) - known
    if unknown:
        return [f"{path}: schema uses uninterpreted keywords {sorted(unknown)}"]
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        return _schema_problems(value, root["$defs"][name], root, path)
    if "oneOf" in schema:
        matches = [
            branch for branch in schema["oneOf"]
            if not _schema_problems(value, branch, root, path)
        ]
        if len(matches) != 1:
            return [f"{path}: matches {len(matches)} of the oneOf branches"]
        return []
    problems: list[str] = []
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_json_type(value, name) for name in types):
            return [f"{path}: expected type {types}"]
    if "const" in schema and value != schema["const"]:
        problems.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and not any(_enum_match(value, item) for item in schema["enum"]):
        problems.append(f"{path}: {value!r} not in {schema['enum']}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            problems.append(f"{path}: shorter than {schema['minLength']}")
        if "pattern" in schema:
            if re.search(schema["pattern"], value) is None:
                problems.append(f"{path}: does not match {schema['pattern']}")
    if _is_json_type(value, "number") and "minimum" in schema and value < schema["minimum"]:
        problems.append(f"{path}: below minimum {schema['minimum']}")
    if isinstance(value, list):
        if schema.get("uniqueItems") and len({json.dumps(item, sort_keys=True) for item in value}) != len(value):
            problems.append(f"{path}: items are not unique")
        if "items" in schema:
            for index, item in enumerate(value):
                problems.extend(_schema_problems(item, schema["items"], root, f"{path}[{index}]"))
    if isinstance(value, dict):
        for key in schema.get("required", ()):
            if key not in value:
                problems.append(f"{path}: missing {key}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value) - set(properties))
            if extra:
                problems.append(f"{path}: unexpected keys {extra}")
        for key, sub in properties.items():
            if key in value:
                problems.extend(_schema_problems(value[key], sub, root, f"{path}.{key}"))
    return problems


def _enum_match(value: Any, item: Any) -> bool:
    if value is None or item is None or isinstance(value, bool) or isinstance(item, bool):
        return value is item
    if isinstance(value, str) or isinstance(item, str):
        return isinstance(value, str) and isinstance(item, str) and value == item
    return _is_json_type(value, "number") and value == item


def _is_json_type(value: Any, name: str) -> bool:
    if name == "null":
        return value is None
    if name == "boolean":
        return isinstance(value, bool)
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
        )
    if name == "string":
        return isinstance(value, str)
    if name == "array":
        return isinstance(value, list)
    if name == "object":
        return isinstance(value, dict)
    raise ValueError(f"unknown JSON type {name}")


def _row_semantic_problems(row: Mapping[str, Any]) -> list[str]:
    """Cross-field rules the schema states in prose (§4 of the registration)."""

    problems: list[str] = []
    if row["kind"] == "span":
        accepted = row["bracket"]["status"] == "accepted"
        if accepted != (row["bracket"]["b_s"] is not None):
            problems.append("span bracket.b_s must be set iff status is accepted")
        if (row["span_id"] == "S0") == row["counted"]:
            problems.append("span S0 must be uncounted and S1-S4 counted")
        return problems
    if (row["status"] == "completed") != (row["bundle"] is not None):
        problems.append("run bundle must be set iff status is completed")
    expected_gap = GAP_MS if row["arm"] == "sync1000" else 0
    if row["gap_ms_cmd"] != expected_gap:
        problems.append(f"gap_ms_cmd must be {expected_gap} for arm {row['arm']}")
    if row["arm"] == "native" and row["ordering"] is not None:
        problems.append("native runs carry no ordering block")
    return problems


@dataclass
class RowsInput:
    spans: dict[str, dict[str, Any]]
    runs: list[tuple[dict[str, Any], Path]]
    files: list[dict[str, str]]


def read_rows(paths: Sequence[Path]) -> RowsInput:
    """Read and validate rows files; any invalid row refuses the analysis."""

    schema = _load_schema()
    spans: dict[str, dict[str, Any]] = {}
    runs: list[tuple[dict[str, Any], Path]] = []
    files: list[dict[str, str]] = []
    for path in paths:
        path = Path(path)
        raw = path.read_bytes()
        files.append({"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()})
        file_spans: set[str] = set()
        file_runs: list[dict[str, Any]] = []
        for number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise N1Refusal("rows_malformed", f"{path}:{number}: {exc}") from exc
            problems = _schema_problems(row, schema, schema, f"{path.name}:{number}")
            if not problems:
                problems = _row_semantic_problems(row)
            if problems:
                raise N1Refusal("rows_schema_invalid", "; ".join(problems[:5]))
            if row["kind"] == "span":
                if row["span_id"] in spans:
                    raise N1Refusal("rows_duplicate_span", row["span_id"])
                spans[row["span_id"]] = row
                file_spans.add(row["span_id"])
            else:
                file_runs.append(row)
        if len(file_spans) != 1:
            raise N1Refusal("rows_file_span_count", f"{path} has {len(file_spans)} span rows")
        (file_span,) = file_spans
        for row in file_runs:
            if row["span_id"] != file_span:
                raise N1Refusal("rows_run_span_mismatch", row["run_id"])
            runs.append((row, path.parent))
    keys = Counter((row["span_id"], row["seq"]) for row, _ in runs)
    duplicated = [key for key, count in keys.items() if count > 1]
    if duplicated:
        raise N1Refusal("rows_duplicate_seq", str(duplicated[:3]))
    return RowsInput(spans=spans, runs=runs, files=files)


def registered_roster(span_id: str, master_seed: str = MASTER_SEED) -> list[tuple[str, str, str, float]]:
    """§3.3: the registered roster of one span, in ``seq`` order.

    Blocks follow ``BLOCK_ORDER`` (a Latin square over S1-S4). In span index i,
    phase index k gets two runs per arm if k is i or i+1 (mod 4), else one, so
    every (model, workload, arm, phase) cell has six runs over S1-S4. Each
    block's runs, listed by (arm, phase, replicate), are shuffled by
    ``random.Random`` seeded from SHA-256 of ``master_seed/span_id/block``.
    """

    blocks: list[tuple[tuple[str, str], list[tuple[str, float, int]]]] = []
    if span_id == "S0":
        for pair, phases in SMOKE_BLOCKS:
            blocks.append((pair, [(arm, phase, 0) for arm in ARMS for phase in phases]))
    else:
        index = COUNTED_SPANS.index(span_id)
        for letter in BLOCK_ORDER[span_id]:
            items = [
                (arm, phase, replicate)
                for arm in ARMS
                for k, phase in enumerate(PHASES)
                for replicate in range(2 if k in (index % 4, (index + 1) % 4) else 1)
            ]
            blocks.append((BLOCK_PAIRS[letter], items))
    roster: list[tuple[str, str, str, float]] = []
    for block_index, (pair, items) in enumerate(blocks):
        digest = hashlib.sha256(f"{master_seed}/{span_id}/{block_index}".encode()).digest()
        ordered = list(items)
        random.Random(int.from_bytes(digest[:8], "big")).shuffle(ordered)
        roster.extend((pair[0], pair[1], arm, phase) for arm, phase, _ in ordered)
    return roster


def roster_deviations(rows: RowsInput) -> list[str]:
    """§3.3/§10: rows that depart from the registered roster.

    A departure is disclosed in the record and never refuses the analysis; the
    kept minima decide estimability.
    """

    deviations: list[str] = []
    by_span: dict[str, list[dict[str, Any]]] = {}
    for row, _ in rows.runs:
        by_span.setdefault(row["span_id"], []).append(row)
    for span_id, span in sorted(rows.spans.items()):
        if span["master_seed"] != MASTER_SEED:
            deviations.append(f"{span_id}: master_seed is not the registered seed")
        expected = registered_roster(span_id)
        observed = [
            (row["model"], row["workload"], row["arm"], float(row["phase_cmd"]))
            for row in sorted(by_span.get(span_id, []), key=lambda row: row["seq"])
        ]
        seqs = sorted(row["seq"] for row in by_span.get(span_id, []))
        if seqs != list(range(1, len(expected) + 1)):
            deviations.append(f"{span_id}: seq is not 1..{len(expected)}")
        if observed != expected:
            deviations.append(f"{span_id}: run design differs from the registered roster")
    return deviations


# ============================================================ records and rules


def _energy(point: TracePoint) -> float:
    return point.power_w * (point.support_end_s - point.support_start_s)


def _shift(records: Sequence[TracePoint], delta_s: float) -> list[TracePoint]:
    if delta_s == 0.0:
        return list(records)
    return [
        TracePoint(
            t=point.t + delta_s,
            power_w=point.power_w,
            support_start_s=point.support_start_s + delta_s,
            support_end_s=point.support_end_s + delta_s,
        )
        for point in records
    ]


def _containing(records: Sequence[TracePoint], t: float) -> int:
    for index, point in enumerate(records):
        if point.support_start_s <= t < point.support_end_s:
            return index
    raise N1Refusal("n1.record_coverage", f"no record contains t={t!r}")


def _whole_inside(point: TracePoint, start: float, end: float) -> bool:
    return start <= point.support_start_s and point.support_end_s <= end


@dataclass(frozen=True)
class QuietSide:
    """The quiet interval on one side of an edge (§6.2)."""

    start_s: float
    end_s: float


def _level(
    records: Sequence[TracePoint],
    straddler: int,
    side: str,
    quiet: QuietSide,
    variant: str,
) -> float:
    """q-hat for one straddling record (§6.2, V1 in §6.5)."""

    step = -1 if side == "before" else 1
    neighbour = straddler + step
    if not 0 <= neighbour < len(records) or not _whole_inside(
        records[neighbour], quiet.start_s, quiet.end_s
    ):
        raise N1Refusal("n1.quiet_side_unresolved", f"{side} neighbour not wholly quiet")
    if variant != "late":
        return records[neighbour].power_w
    whole = [
        point for point in records
        if _whole_inside(point, quiet.start_s, quiet.end_s)
    ]
    # "late": the last three whole records of the quiet interval (pre-start
    # quiet: those nearest t_s; gap: those nearest the decode submit).
    late = sorted(whole, key=lambda point: point.support_start_s)[-LATE_LEVEL_RECORDS:]
    return statistics.median(point.power_w for point in late)


def q_window_energy(
    records: Sequence[TracePoint],
    start_s: float,
    end_s: float,
    *,
    before: QuietSide | None,
    after: QuietSide | None,
    variant: str = "adjacent",
) -> float:
    """Energy over [start_s, end_s) with the quiet-level rule at quiet edges.

    The Part 1 held-average overlap (``reduce._integrate``) is the base. At an
    edge with a quiet side, the straddling record's energy outside the window
    is q-hat times its outside time; the remainder of the record is spread
    held-average over its support not so removed (§6.2). An edge with no
    quiet side keeps Part 1's held-average split unchanged.
    """

    if not end_s > start_s:
        raise N1Refusal("n1.stamp_order", "window end is not after start")
    total = _integrate(list(records), start_s, end_s)
    corrections: list[float] = []
    touched: set[int] = set()
    if before is not None:
        touched.add(_containing(records, start_s))
    if after is not None:
        # The last record that meets [start, end): the one holding end_s, or
        # the one ending exactly at end_s.
        index = _containing(records, math.nextafter(end_s, -math.inf))
        touched.add(index)
    for index in sorted(touched):
        point = records[index]
        a, b = point.support_start_s, point.support_end_s
        overlap = max(0.0, min(b, end_s) - max(a, start_s))
        removed_time = 0.0
        removed_energy = 0.0
        if before is not None and a < start_s < b:
            level = _level(records, index, "before", before, variant)
            removed_time += start_s - a
            removed_energy += level * (start_s - a)
        if after is not None and a < end_s < b:
            level = _level(records, index, "after", after, variant)
            removed_time += b - end_s
            removed_energy += level * (b - end_s)
        if removed_time == 0.0:
            continue
        remaining = (b - a) - removed_time
        q_contribution = (_energy(point) - removed_energy) * overlap / remaining
        corrections.append(q_contribution - point.power_w * overlap)
    return math.fsum([total, *corrections])


def edge_fraction(records: Sequence[TracePoint], t: float) -> tuple[int, float]:
    index = _containing(records, t)
    point = records[index]
    return index, (t - point.support_start_s) / (point.support_end_s - point.support_start_s)


def quadrant(fraction: float) -> int:
    return min(3, int(math.floor(4.0 * fraction)))


REALIZED_STRATA = ("edge", "center")


def realized_stratum(fraction: float) -> str:
    """§6.6: the held-average step error depends on f through f(1-f), so the
    native strata are the record centre, f in [1/4, 3/4), and its two ends."""

    return "center" if 0.25 <= fraction < 0.75 else "edge"


# ============================================================== per-run work


@dataclass
class Run:
    row: dict[str, Any]
    span_id: str
    model: str
    workload: str
    arm: str
    phase_cmd: float
    base: Path = Path(".")
    reasons: list[str] = field(default_factory=list)
    records: list[TracePoint] | None = None
    m_s: float | None = None
    s_s: float | None = None
    values: dict[str, Any] = field(default_factory=dict)

    @property
    def pair(self) -> tuple[str, str]:
        return (self.model, self.workload)

    @property
    def kept(self) -> bool:
        return not self.reasons

    @property
    def load_only(self) -> bool:
        return self.reasons == [LOAD_CORRELATED_CODE]


@dataclass(frozen=True)
class BundleRecords:
    records: list[TracePoint]
    m_s: float
    s_s: float
    prefill_windows: list[Window]
    decode_windows: list[Window]


def load_bundle_records(bundle: Path) -> BundleRecords:
    """Part 1's own read of one run bundle (§6.1); refusals are structural."""

    try:
        reader = BundleReader(bundle)
        metadata = reader.metadata()
        context = _derive_anchor_context(
            reader,
            metadata,
            strict_calibration=True,
            reducer_version=REDUCER_VERSION,
        )
        windows = reader.phase_windows()
    except (BundleReadError, OSError, ValueError) as exc:
        raise N1Refusal("n1.bundle_unreadable", str(exc)) from exc
    if (
        not context.telemetry_is_powermetrics
        or context.unresolved
        or not context.curve
        or context.bundle_bound_s is None
    ):
        raise N1Refusal("part1.anchor_not_bounded", str(context.detail))
    return BundleRecords(
        records=list(context.curve),
        m_s=float(context.bundle_bound_s),
        s_s=float(context.edge_span_s),
        prefill_windows=list(windows.get("prefill", [])),
        decode_windows=list(windows.get("decode", [])),
    )


def _stamp(run: Run, name: str) -> float:
    value = run.row["stamps"][name]
    if value is None:
        raise N1Refusal("n1.stamp_missing", name)
    return float(value)


def structural_admission(
    run: Run,
    token_reference: str | None,
    loader: Callable[[Path], BundleRecords],
) -> None:
    """§5.1, in registered order; appends exclusion codes to ``run.reasons``.

    Every check reads design fields, stamps, ordering counts, record supports
    and hashes. None reads a power value or an energy.
    """

    row = run.row
    if row["status"] != "completed":
        run.reasons.append(f"status.{row['status']}")
        return
    if row["part1_exclusions"]:
        run.reasons.extend(f"part1.{code}" for code in row["part1_exclusions"])
        return
    try:
        for name in ("quiet_start_s", "prefill_start_s", "prefill_end_s", "decode_start_s", "decode_end_s"):
            _stamp(run, name)
        if run.arm in SYNC_ARMS:
            _stamp(run, "fence_call_s")
    except N1Refusal as refusal:
        run.reasons.append("n1.sync_stamp_missing" if run.arm in SYNC_ARMS else refusal.code)
        return
    t_q = _stamp(run, "quiet_start_s")
    t_s = _stamp(run, "prefill_start_s")
    t_e = _stamp(run, "prefill_end_s")
    t_r = _stamp(run, "decode_start_s")
    t_z = _stamp(run, "decode_end_s")
    ordered = t_q <= t_s < t_e <= t_r < t_z
    if run.arm in SYNC_ARMS:
        ordered = ordered and _stamp(run, "fence_call_s") <= t_e
    if not ordered:
        run.reasons.append("n1.stamp_order")
        return
    if run.arm in SYNC_ARMS:
        ordering = row["ordering"]
        if ordering is None:
            run.reasons.append("n1.ordering_unverified")
            return
        if ordering["decode_submissions_before_fence"] != 0:
            run.reasons.append("n1.submission_before_fence")
            return
        if not (
            ordering["fence_call_mono_ns"]
            <= ordering["fence_return_mono_ns"]
            <= ordering["decode_submit_mono_ns"]
        ):
            run.reasons.append("n1.ordering_violated")
            return
        if run.arm == "sync1000":
            gap_ms = (ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"]) / 1e6
            if abs(gap_ms - GAP_MS) > GAP_TOLERANCE_MS:
                run.reasons.append("n1.gap_realized_off")
                return
    if (
        row["output_tokens"] != OUTPUT_TOKENS
        or token_reference is None
        or row["output_token_ids_sha256"] != token_reference
    ):
        run.reasons.append("n1.token_mismatch")
        return
    try:
        loaded = loader(run.base / row["bundle"])
    except N1Refusal as refusal:
        run.reasons.append(refusal.code)
        return
    if not _bundle_windows_agree(loaded, t_s, t_z):
        run.reasons.append("n1.stamp_bundle_mismatch")
        return
    run.records = sorted(loaded.records, key=lambda point: point.support_start_s)
    run.m_s = loaded.m_s
    run.s_s = loaded.s_s
    try:
        _geometry_checks(run, t_q, t_s, t_e, t_r, t_z)
        compute_run_values(run)
    except N1Refusal as refusal:
        run.reasons.append(refusal.code)
        return
    if row["quiet_cpu_ok"] is False:
        run.reasons.append(LOAD_CORRELATED_CODE)


def _bundle_windows_agree(loaded: BundleRecords, t_s: float, t_z: float) -> bool:
    if len(loaded.prefill_windows) != 1 or len(loaded.decode_windows) != 1:
        return False
    return (
        abs(loaded.prefill_windows[0].start_s - t_s) <= STAMP_BUNDLE_TOLERANCE_S
        and abs(loaded.decode_windows[0].end_s - t_z) <= STAMP_BUNDLE_TOLERANCE_S
    )


def _geometry_checks(run: Run, t_q: float, t_s: float, t_e: float, t_r: float, t_z: float) -> None:
    records = run.records
    assert records is not None and run.m_s is not None
    m = run.m_s
    widths = [point.support_end_s - point.support_start_s for point in records]
    median_w = statistics.median(widths)
    if records[0].support_start_s > t_q - m or records[-1].support_end_s < t_z + m:
        raise N1Refusal("n1.record_coverage", "records do not cover the request")
    for edge in (t_s, t_e, t_r, t_z):
        index = _containing(records, edge)
        low = max(0, index - EDGE_NEIGHBOURHOOD_RECORDS)
        high = min(len(records), index + EDGE_NEIGHBOURHOOD_RECORDS + 1)
        for position in range(low, high):
            if widths[position] > RECORD_GAP_FACTOR * median_w:
                raise N1Refusal("n1.record_gap", "wide record near an edge")
            if position + 1 < len(records) and abs(
                records[position + 1].support_start_s - records[position].support_end_s
            ) > 1e-6:
                raise N1Refusal("n1.record_gap", "discontinuous supports near an edge")
    if run.arm == "sync1000":
        guards = [
            point for point in records
            if _whole_inside(point, t_e + m, t_r - m)
        ]
        if len(guards) < GAP_GUARD_RECORDS_MIN:
            raise N1Refusal("n1.gap_not_isolated", "fewer than two guard records")


def _quiet_before(run: Run) -> QuietSide:
    return QuietSide(_stamp(run, "quiet_start_s"), _stamp(run, "prefill_start_s"))


def _gap_side(run: Run) -> QuietSide:
    return QuietSide(_stamp(run, "prefill_end_s"), _stamp(run, "decode_start_s"))


def _dwell_side(run: Run) -> QuietSide:
    t_z = _stamp(run, "decode_end_s")
    return QuietSide(t_z, t_z + DWELL_S)


VARIANTS = ("base", "V1", "V3+", "V3-")


def _variant_args(run: Run, variant: str) -> tuple[list[TracePoint], str]:
    assert run.records is not None and run.m_s is not None
    if variant == "V3+":
        return _shift(run.records, run.m_s), "adjacent"
    if variant == "V3-":
        return _shift(run.records, -run.m_s), "adjacent"
    return list(run.records), "late" if variant == "V1" else "adjacent"


def compute_run_values(run: Run) -> None:
    """Per-run estimators for every registered variant (§6.3-§6.5)."""

    t_s = _stamp(run, "prefill_start_s")
    t_e = _stamp(run, "prefill_end_s")
    t_r = _stamp(run, "decode_start_s")
    t_z = _stamp(run, "decode_end_s")
    values: dict[str, Any] = {}
    for variant in VARIANTS:
        records, level = _variant_args(run, variant)
        if run.arm == "sync1000":
            values[f"T.{variant}"] = q_window_energy(
                records, t_s, t_e,
                before=_quiet_before(run), after=_gap_side(run), variant=level,
            )
        else:
            values[f"A.{variant}"] = q_window_energy(
                records, t_s, t_e, before=_quiet_before(run), after=None, variant=level,
            )
            variant_fraction = edge_fraction(records, t_e)[1]
            values[f"q.{variant}"] = quadrant(variant_fraction)
            values[f"r.{variant}"] = realized_stratum(variant_fraction)
    assert run.records is not None and run.m_s is not None
    if run.arm != "sync1000":
        index, fraction = edge_fraction(run.records, t_e)
        values["f"] = fraction
        placements = [edge_fraction(_shift(run.records, d), t_e) for d in (-run.m_s, run.m_s)]
        values["envelope_matched"] = all(
            realized_stratum(item_fraction) == realized_stratum(fraction)
            for _item_index, item_fraction in placements
        )
        values["O"] = _integrate(list(run.records), t_s, t_e)
    if run.workload == "P2048" and run.arm in ("native", "sync1000"):
        prefix_end = t_e - A0_PREFIX_TRIM_S
        values["O_prefix"] = (
            _integrate(list(run.records), t_s, prefix_end) if prefix_end > t_s else None
        )
    # E6 (descriptive): Q-rule totals; a missing dwell record leaves it null.
    try:
        if run.arm == "native":
            values["Tot"] = q_window_energy(
                run.records, t_s, t_z, before=_quiet_before(run), after=_dwell_side(run)
            )
        elif run.arm == "sync1000":
            values["D"] = q_window_energy(
                run.records, t_r, t_z, before=_gap_side(run), after=_dwell_side(run)
            )
    except N1Refusal:
        values["Tot" if run.arm == "native" else "D"] = None
    run.values = values


# ============================================================= statistics


def _mean_var(values: Sequence[float]) -> tuple[float, float, int]:
    n = len(values)
    mean = math.fsum(values) / n
    var = statistics.variance(values) if n > 1 else 0.0
    return mean, var, n


def welch_df(components: Sequence[tuple[float, int]]) -> int:
    """Welch-Satterthwaite df for sum(c_j) with c_j = w_j^2 s_j^2 / n_j.

    ``components`` holds (c_j, n_j). The df is floored to an integer (at
    least 1), which only enlarges the t multiplier (§6.6).
    """

    total = math.fsum(c for c, _ in components)
    denominator = math.fsum(c * c / (n - 1) for c, n in components if n > 1)
    if total <= 0.0 or denominator <= 0.0:
        return max(1, sum(n - 1 for _, n in components))
    return max(1, int(math.floor(total * total / denominator)))


def stratified_difference(
    left: Mapping[Any, Sequence[float]],
    right: Mapping[Any, Sequence[float]],
    *,
    left_keys: Sequence[Any],
    right_keys: Sequence[Any],
) -> dict[str, Any] | None:
    """Equal-weight stratified mean difference with its Welch variance.

    Returns ``None`` if any stratum holds fewer than ``STRATUM_MIN`` values.
    """

    components: list[tuple[float, int]] = []
    means: dict[str, list[float]] = {"left": [], "right": []}
    for side, strata, keys in (("left", left, left_keys), ("right", right, right_keys)):
        weight = 1.0 / len(keys)
        for key in keys:
            values = list(strata.get(key, ()))
            if len(values) < STRATUM_MIN:
                return None
            mean, var, n = _mean_var(values)
            means[side].append(mean)
            components.append((weight * weight * var / n, n))
    estimate = math.fsum(means["left"]) / len(left_keys) - math.fsum(means["right"]) / len(right_keys)
    variance = math.fsum(c for c, _ in components)
    return {"estimate": estimate, "variance": variance, "df": welch_df(components)}


def t_multiplier(quantile: float, df: int) -> float:
    return student_t_quantile(quantile, df)


def binomial_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Bin(n, p), via the regularized incomplete beta."""

    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return 1.0 - _regularized_incomplete_beta(p, k + 1, n - k)


def clopper_pearson_one_sided(k: int, n: int, confidence: float) -> tuple[float, float]:
    """One-sided Clopper-Pearson (lower, upper) bounds at ``confidence``."""

    alpha = 1.0 - confidence

    def solve(predicate: Callable[[float], bool]) -> float:
        low, high = 0.0, 1.0
        for _ in range(200):
            mid = (low + high) / 2.0
            if predicate(mid):
                high = mid
            else:
                low = mid
        return (low + high) / 2.0

    upper = 1.0 if k >= n else solve(lambda p: binomial_cdf(k, n, p) <= alpha)
    lower = 0.0 if k <= 0 else solve(lambda p: 1.0 - binomial_cdf(k - 1, n, p) >= alpha)
    return lower, upper


# ============================================================ decisions


def e1_word(interval: tuple[float, float], tau: float) -> str:
    low, high = interval
    if -tau < low and high < tau:
        return WITHIN
    if high < -tau or low > tau:
        return OUTSIDE
    return INDETERMINATE


def e3_word(k: int, n: int, undetected: int, attempted: int, any_bracket: bool) -> tuple[str, str | None]:
    if not any_bracket:
        return NOT_ESTIMABLE, "no span has an accepted pulse bracket"
    if n < E3_N_MIN:
        return NOT_ESTIMABLE, f"fewer than {E3_N_MIN} fitted edges"
    if attempted and undetected > E3_UNDETECTED_MAX_FRACTION * attempted:
        return NOT_ESTIMABLE, "more than 10% of edge fits were not detected"
    lower, upper = clopper_pearson_one_sided(k, n, E3_CONFIDENCE)
    if upper <= E3_P0:
        return E3_WITHIN, None
    if lower > E3_P0:
        return E3_OUTSIDE, None
    return INDETERMINATE, None


def _pair_runs(runs: Iterable[Run], pair: tuple[str, str], arm: str) -> list[Run]:
    return [run for run in runs if run.pair == pair and run.arm == arm]


def _strata_native(runs: Sequence[Run], value_key: str, stratum_key: str) -> dict[str, list[float]]:
    strata: dict[str, list[float]] = {key: [] for key in REALIZED_STRATA}
    for run in runs:
        strata[run.values[stratum_key]].append(run.values[value_key])
    return strata


def _strata_sync(runs: Sequence[Run], value_key: str) -> dict[float, list[float]]:
    strata: dict[float, list[float]] = {phase: [] for phase in PHASES}
    for run in runs:
        strata[float(run.phase_cmd)].append(run.values[value_key])
    return strata


def beta_for_pair(runs: Sequence[Run], pair: tuple[str, str]) -> dict[str, Any]:
    """β(m, w) with its variants, A_id and minima checks (§6.6, §7.1)."""

    native = _pair_runs(runs, pair, "native")
    gapped = _pair_runs(runs, pair, "sync1000")
    counts = {
        "native_kept": len(native),
        "sync1000_kept": len(gapped),
        "native_by_stratum": {
            key: sum(1 for run in native if run.values["r.base"] == key) for key in REALIZED_STRATA
        },
        "native_matched_by_stratum": {
            key: sum(
                1 for run in native if run.values["r.base"] == key and run.values["envelope_matched"]
            )
            for key in REALIZED_STRATA
        },
        "sync1000_by_phase": [sum(1 for run in gapped if float(run.phase_cmd) == phase) for phase in PHASES],
    }
    result: dict[str, Any] = {"counts": counts}
    reasons: list[str] = []
    if len(native) < KEPT_MIN_PER_ARM:
        reasons.append(f"native kept {len(native)} < {KEPT_MIN_PER_ARM}")
    if len(gapped) < KEPT_MIN_PER_ARM:
        reasons.append(f"sync1000 kept {len(gapped)} < {KEPT_MIN_PER_ARM}")
    if min(counts["native_by_stratum"].values()) < STRATUM_MIN:
        reasons.append("a realized edge stratum has fewer than 2 native runs")
    if min(counts["native_matched_by_stratum"].values()) < STRATUM_MIN:
        reasons.append("a realized edge stratum has fewer than 2 envelope-matched native runs")
    if min(counts["sync1000_by_phase"]) < STRATUM_MIN:
        reasons.append("a commanded phase has fewer than 2 sync1000 runs")
    estimates: dict[str, dict[str, Any] | None] = {}
    if not reasons:
        for variant in VARIANTS:
            stratum_key = "r.base" if variant in ("base", "V1") else f"r.{variant}"
            estimates[variant] = stratified_difference(
                _strata_native(native, f"A.{variant}", stratum_key),
                _strata_sync(gapped, f"T.{variant}"),
                left_keys=REALIZED_STRATA,
                right_keys=PHASES,
            )
        if any(value is None for value in estimates.values()):
            reasons.append("a registered variant left a stratum below 2 runs")
    if reasons:
        result.update({"estimable": False, "reasons": reasons})
        return result
    base = estimates["base"]
    assert base is not None
    a_id = max(abs(estimates[v]["estimate"] - base["estimate"]) for v in VARIANTS[1:])  # type: ignore[index]
    t_mult = t_multiplier(E1_QUANTILE, base["df"])
    h = t_mult * math.sqrt(base["variance"])
    result.update(
        {
            "estimable": True,
            "reasons": [],
            "beta_j": base["estimate"],
            "variance_j2": base["variance"],
            "df": base["df"],
            "t_multiplier": t_mult,
            "h_j": h,
            "a_id_j": a_id,
            "variants_beta_j": {v: estimates[v]["estimate"] for v in VARIANTS[1:]},  # type: ignore[index]
        }
    )
    return result


def a0_guard(runs: Sequence[Run], pair: tuple[str, str]) -> dict[str, Any] | None:
    """§7.1 A0: prefix overlap, native against sync1000, 95% Welch (P2048)."""

    if pair[1] != "P2048":
        return None
    left = [run.values.get("O_prefix") for run in _pair_runs(runs, pair, "native")]
    right = [run.values.get("O_prefix") for run in _pair_runs(runs, pair, "sync1000")]
    left = [value for value in left if value is not None]
    right = [value for value in right if value is not None]
    if len(left) < STRATUM_MIN or len(right) < STRATUM_MIN:
        return {"computed": False, "flagged": False}
    difference = stratified_difference({0: left}, {0: right}, left_keys=[0], right_keys=[0])
    assert difference is not None
    half = t_multiplier(DESCRIPTIVE_QUANTILE, difference["df"]) * math.sqrt(difference["variance"])
    low, high = difference["estimate"] - half, difference["estimate"] + half
    margin = A0_RELATIVE * (math.fsum(left + right) / len(left + right))
    return {
        "computed": True,
        "d_j": difference["estimate"],
        "interval_j": [low, high],
        "flagged": low > margin or high < -margin,
    }


def e1_cells(runs: Sequence[Run]) -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    cache: dict[tuple[str, str], dict[str, Any]] = {}
    for model, phase, workload, sign in CELLS:
        pair = (model, workload)
        if pair not in cache:
            cache[pair] = beta_for_pair(runs, pair)
        pair_result = cache[pair]
        tau = TAU_J[(model, phase)]
        cell: dict[str, Any] = {
            "model": model,
            "phase": phase,
            "source_workload": workload,
            "sign": sign,
            "tau_j": tau,
            "counts": pair_result["counts"],
        }
        if not pair_result["estimable"]:
            cell.update({"word": NOT_ESTIMABLE, "reasons": pair_result["reasons"]})
        else:
            beta = sign * pair_result["beta_j"]
            half = pair_result["h_j"] + pair_result["a_id_j"]
            interval = (beta - half, beta + half)
            cell.update(
                {
                    "beta_j": beta,
                    "h_j": pair_result["h_j"],
                    "a_id_j": pair_result["a_id_j"],
                    "df": pair_result["df"],
                    "t_multiplier": pair_result["t_multiplier"],
                    "interval_j": list(interval),
                    "variants_beta_j": {
                        key: sign * value for key, value in pair_result["variants_beta_j"].items()
                    },
                    "word": e1_word(interval, tau),
                    "reasons": [],
                }
            )
        cell["a0"] = a0_guard(runs, pair) if phase == "prefill" else None
        cells.append(cell)
    return cells


# ---------------------------------------------------------------- E2


def _enclose_phase() -> Callable[..., dict[str, Any]]:
    spec = importlib.util.spec_from_file_location("n1_partial_record_enclosure", ENCLOSURE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.enclose_phase


def e2_enclosure(runs: Sequence[Run], spans: Mapping[str, Mapping[str, Any]], e1: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """§7.3: fixed-edge enclosure of each native/sync0 run against I_T."""

    enclose_phase = _enclose_phase()
    a_id = {
        (cell["model"], cell["source_workload"]): cell.get("a_id_j")
        for cell in e1
    }
    pairs: dict[str, Any] = {}
    violated_runs = 0
    evaluated_any = False
    for model in MODELS:
        for workload in WORKLOADS:
            pair = (model, workload)
            gapped = _pair_runs(runs, pair, "sync1000")
            by_phase = _strata_sync(gapped, "T.base")
            identified_a_id = a_id.get(pair)
            rows: list[dict[str, Any]] = []
            for run in runs:
                if run.pair != pair or run.arm == "sync1000":
                    continue
                bracket = spans[run.span_id]["bracket"]
                values = by_phase[float(run.phase_cmd)]
                if bracket["status"] != "accepted" or identified_a_id is None or len(values) < STRATUM_MIN:
                    continue
                assert run.records is not None and run.m_s is not None and run.s_s is not None
                t_s = _stamp(run, "prefill_start_s")
                t_e = _stamp(run, "prefill_end_s")
                reach = float(bracket["b_s"]) + run.s_s + run.m_s
                inner = Window(t_s + reach, t_e - reach)
                outer = Window(t_s - reach, t_e + reach)
                lower = (
                    enclose_phase("prefill", [(run.records, [inner])])["lower_j"]
                    if inner.end_s > inner.start_s
                    else 0.0
                )
                upper = enclose_phase("prefill", [(run.records, [outer])])["upper_j"]
                mean, var, n = _mean_var(values)
                half = t_multiplier(E1_QUANTILE, n - 1) * math.sqrt(var / n) + identified_a_id
                lo, hi = mean - half, mean + half
                if hi < lower or lo > upper:
                    status = VIOLATED
                elif lower <= lo and hi <= upper:
                    status = ENCLOSED
                else:
                    status = PARTIAL
                rows.append(
                    {
                        "L": lower, "U": upper, "O": run.values["O"], "arm": run.arm,
                        "T_interval": [lo, hi], "status": status,
                    }
                )
            if not rows:
                pairs[f"{model}/{workload}"] = {"word": NOT_ESTIMABLE}
                continue
            evaluated_any = True
            statuses = [row["status"] for row in rows]
            violated = statuses.count(VIOLATED)
            violated_runs += violated
            word = VIOLATED if violated else (ENCLOSED if all(s == ENCLOSED for s in statuses) else PARTIAL)
            mean_l = statistics.fmean(row["L"] for row in rows)
            mean_u = statistics.fmean(row["U"] for row in rows)
            mean_o = statistics.fmean(row["O"] for row in rows)
            mean_t = statistics.fmean(v for values in by_phase.values() for v in values)
            spread = mean_u - mean_l
            pairs[f"{model}/{workload}"] = {
                "word": word,
                "runs": len(rows),
                "violated_runs": violated,
                "identified_share_L_over_O": mean_l / mean_o if mean_o else None,
                "assumed_share_U_minus_L_over_O": spread / mean_o if mean_o else None,
                "lambda_T": (mean_t - mean_l) / spread if spread else None,
                "lambda_O": (mean_o - mean_l) / spread if spread else None,
            }
    return {"pairs": pairs, "violated_runs": violated_runs, "evaluated": evaluated_any}


# ---------------------------------------------------------------- E3


def edge_residuals(run: Run, b_s: float) -> list[dict[str, Any]]:
    """§7.2: Part 1's rectangle fit on one kept sync1000 run's own records."""

    assert run.records is not None
    t_s = _stamp(run, "prefill_start_s")
    t_d = _stamp(run, "prefill_end_s")
    t_r = _stamp(run, "decode_start_s")
    t_z = _stamp(run, "decode_end_s")
    intervals = [
        TraceInterval(point.support_start_s, point.support_end_s, point.power_w)
        for point in run.records
        if point.support_end_s > t_s - E3_FIT_PRE_S and point.support_start_s < t_z + E3_FIT_POST_S
    ]
    pulses = [CommandedPulse(on_s=t_r, off_s=t_z)]
    edges = [("decode_rise", 0, "onset")]
    if run.workload == "P2048":
        pulses.insert(0, CommandedPulse(on_s=t_s, off_s=t_d))
        edges = [("prefill_fall", 0, "offset"), ("decode_rise", 1, "onset")]
    try:
        detection = detect_pulses(intervals, pulses)
    except ValueError:
        return [{"edge": name, "detected": False} for name, _, _ in edges]
    out: list[dict[str, Any]] = []
    for name, index, side in edges:
        fit = detection.fits[index] if index < len(detection.fits) else None
        if fit is None or not fit.detected:
            out.append({"edge": name, "detected": False})
            continue
        low = getattr(fit, f"{side}_residual_lower_s")
        high = getattr(fit, f"{side}_residual_upper_s")
        worst = max(abs(low), abs(high))
        out.append(
            {
                "edge": name,
                "detected": True,
                "residual_s": getattr(fit, "delta_on_s" if side == "onset" else "delta_off_s"),
                "worst_s": worst,
                "exceeds": worst > b_s,
            }
        )
    return out


def e3_transfer(runs: Sequence[Run], spans: Mapping[str, Mapping[str, Any]], fitter: Callable[[Run, float], list[dict[str, Any]]] = edge_residuals) -> dict[str, Any]:
    accepted = {
        span_id for span_id, span in spans.items()
        if span["counted"] and span["bracket"]["status"] == "accepted"
    }
    attempted = 0
    undetected = 0
    k = 0
    n = 0
    for run in runs:
        if run.arm != "sync1000" or run.span_id not in accepted:
            continue
        for edge in fitter(run, float(spans[run.span_id]["bracket"]["b_s"])):
            attempted += 1
            if not edge["detected"]:
                undetected += 1
                continue
            n += 1
            k += int(edge["exceeds"])
    word, reason = e3_word(k, n, undetected, attempted, bool(accepted))
    out: dict[str, Any] = {
        "word": word,
        "reason": reason,
        "k": k,
        "n": n,
        "attempted": attempted,
        "undetected": undetected,
        "spans_with_accepted_bracket": sorted(accepted),
    }
    if n:
        out["clopper_pearson_one_sided_95"] = list(clopper_pearson_one_sided(k, n, E3_CONFIDENCE))
    return out


# --------------------------------------------------------- descriptives


def _welch_line(left: Sequence[float], right: Sequence[float]) -> dict[str, Any] | None:
    if len(left) < STRATUM_MIN or len(right) < STRATUM_MIN:
        return None
    difference = stratified_difference({0: list(left)}, {0: list(right)}, left_keys=[0], right_keys=[0])
    assert difference is not None
    half = t_multiplier(DESCRIPTIVE_QUANTILE, difference["df"]) * math.sqrt(difference["variance"])
    return {"estimate_j": difference["estimate"], "interval95_j": [difference["estimate"] - half, difference["estimate"] + half]}


def descriptives(runs: Sequence[Run]) -> dict[str, Any]:
    """§7.4: registered descriptives. They decide nothing."""

    out: dict[str, Any] = {}
    for model in MODELS:
        for workload in WORKLOADS:
            pair = (model, workload)
            key = f"{model}/{workload}"
            native = _pair_runs(runs, pair, "native")
            sync0 = _pair_runs(runs, pair, "sync0")
            gapped = _pair_runs(runs, pair, "sync1000")
            entry: dict[str, Any] = {}
            if len(sync0) >= SYNC0_MIN and native and gapped:
                marker = stratified_difference(
                    _strata_native(native, "A.base", "r.base"),
                    _strata_native(sync0, "A.base", "r.base"),
                    left_keys=REALIZED_STRATA, right_keys=REALIZED_STRATA,
                )
                held = stratified_difference(
                    _strata_native(sync0, "A.base", "r.base"),
                    _strata_sync(gapped, "T.base"),
                    left_keys=REALIZED_STRATA, right_keys=PHASES,
                )
                entry["E4_beta_marker_j"] = marker and marker["estimate"]
                entry["E4_beta_held_j"] = held and held["estimate"]
            tot = [run.values["Tot"] for run in native if run.values.get("Tot") is not None]
            dec = [run.values["D"] for run in gapped if run.values.get("D") is not None]
            t_values = [run.values["T.base"] for run in gapped]
            if tot and dec and t_values:
                t_mean = statistics.fmean(t_values)
                entry["E6_decode_perturbation"] = _welch_line(dec, [value - t_mean for value in tot])
            if workload == "D42" and len(t_values) >= STRATUM_MIN:
                mean, var, n = _mean_var(t_values)
                half = t_multiplier(DESCRIPTIVE_QUANTILE, n - 1) * math.sqrt(var / n)
                entry["E7_T_D42_prefill_j"] = {"mean": mean, "interval95": [mean - half, mean + half]}
                entry["E7_part1_held_average_native_j"] = (
                    statistics.fmean(run.values["O"] for run in native) if native else None
                )
            outer = [run.values["O"] - run.values["A.base"] for run in native]
            if outer:
                entry["outer_edge_O_minus_A_j"] = {"mean": statistics.fmean(outer), "min": min(outer), "max": max(outer)}
            quadrant_means = []
            t_mean_all = statistics.fmean(t_values) if t_values else None
            for q in range(4):
                values = [run.values["A.base"] for run in native if run.values["q.base"] == q]
                quadrant_means.append(
                    statistics.fmean(values) - t_mean_all if values and t_mean_all is not None else None
                )
            entry["beta_by_realized_quadrant_j"] = quadrant_means
            per_span = {}
            for span_id in COUNTED_SPANS:
                span_runs = [run for run in runs if run.span_id == span_id]
                native_span = [run.values["A.base"] for run in _pair_runs(span_runs, pair, "native")]
                gap_span = [run.values["T.base"] for run in _pair_runs(span_runs, pair, "sync1000")]
                per_span[span_id] = (
                    statistics.fmean(native_span) - statistics.fmean(gap_span)
                    if native_span and gap_span else None
                )
            entry["beta_unstratified_by_span_j"] = per_span
            out[key] = entry
    return out


# ================================================================ driver


def _token_references(runs: Sequence[Run]) -> dict[tuple[str, str], str | None]:
    references: dict[tuple[str, str], str | None] = {}
    for model in MODELS:
        for workload in WORKLOADS:
            hashes = Counter(
                run.row["output_token_ids_sha256"]
                for run in runs
                if run.pair == (model, workload)
                and run.arm == "native"
                and run.row["status"] == "completed"
                and run.row["output_token_ids_sha256"] is not None
            )
            ranked = hashes.most_common(2)
            if not ranked or (len(ranked) == 2 and ranked[0][1] == ranked[1][1]):
                references[(model, workload)] = None
            else:
                references[(model, workload)] = ranked[0][0]
    return references


def _span_decisions(spans: Mapping[str, Mapping[str, Any]]) -> tuple[dict[str, str | None], str | None, str | None]:
    """§5.2: span exclusions, including the mid-collection OS build rule."""

    decisions: dict[str, str | None] = {}
    n1_build: str | None = None
    part1_build: str | None = None
    for span_id in COUNTED_SPANS:
        span = spans.get(span_id)
        if span is None:
            continue
        exclusion = span["span_exclusion"]
        if n1_build is None and exclusion is None:
            n1_build = span["os_build"]
            part1_build = span["part1_os_build"]
        elif exclusion is None and span["os_build"] != n1_build:
            exclusion = "os_build_change"
        decisions[span_id] = exclusion
    return decisions, n1_build, part1_build


def analyse(
    rows: RowsInput,
    *,
    loader: Callable[[Path], BundleRecords] = load_bundle_records,
    fitter: Callable[[Run, float], list[dict[str, Any]]] = edge_residuals,
) -> dict[str, Any]:
    deviations = roster_deviations(rows)
    span_exclusions, n1_build, part1_build = _span_decisions(rows.spans)
    all_runs = [
        Run(
            row=row,
            span_id=row["span_id"],
            model=row["model"],
            workload=row["workload"],
            arm=row["arm"],
            phase_cmd=float(row["phase_cmd"]),
            base=base,
        )
        for row, base in rows.runs
        if rows.spans[row["span_id"]]["counted"]
    ]
    references = _token_references(all_runs)
    for run in all_runs:
        exclusion = span_exclusions.get(run.span_id)
        if exclusion is not None:
            run.reasons.append(f"span.{exclusion}")
            continue
        structural_admission(run, references[run.pair], loader)
    kept = [run for run in all_runs if run.kept]
    e1 = e1_cells(kept)
    e3 = e3_transfer(
        kept, {k: v for k, v in rows.spans.items() if span_exclusions.get(k) is None}, fitter
    )
    e2 = e2_enclosure(kept, rows.spans, e1)
    labelled = {
        "with_load_correlated_exclusions_readmitted": e1_cells(
            [run for run in all_runs if run.kept or run.load_only]
        ),
        "without_battery_assisted_runs": e1_cells(
            [run for run in kept if run.row["battery_assist"] is not True]
        ),
        "envelope_matched_native_only": e1_cells(
            [run for run in kept if run.arm != "native" or run.values.get("envelope_matched")]
        ),
    }
    exclusion_counts = Counter(reason for run in all_runs for reason in run.reasons)
    os_disclosure = (
        SENTENCE_OS_BUILD.format(n1=n1_build, p1=part1_build)
        if n1_build is not None and part1_build is not None and n1_build != part1_build
        else None
    )
    record = {
        "schema": RECORD_SCHEMA_ID,
        "inputs": {
            "rows_files": rows.files,
            "schema_sha256": hashlib.sha256(SCHEMA_PATH.read_bytes()).hexdigest(),
            "analysis_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        "spans": {
            span_id: {
                "exclusion": span_exclusions.get(span_id),
                "close_status": rows.spans[span_id]["close_status"],
                "bracket": rows.spans[span_id]["bracket"]["status"],
            }
            for span_id in COUNTED_SPANS
            if span_id in rows.spans
        },
        "os_build": {"n1": n1_build, "part1": part1_build, "disclosure": os_disclosure},
        "roster_deviations": deviations,
        "counts": {
            "rostered": len(all_runs),
            "kept": len(kept),
            "kept_by_pair_arm": {
                f"{model}/{workload}/{arm}": len(_pair_runs(kept, (model, workload), arm))
                for model in MODELS for workload in WORKLOADS for arm in ARMS
            },
            "exclusions": dict(sorted(exclusion_counts.items())),
            "phase_fallback": sum(1 for run in all_runs if run.row["phase_fallback"]),
            "battery_assist_kept": sum(1 for run in kept if run.row["battery_assist"] is True),
            # §5.1 item 13: quiet_cpu_ok null (not observed) cannot exclude;
            # the kept runs it covers are counted per arm and disclosed (§8.1).
            "kept_by_arm": {arm: sum(1 for run in kept if run.arm == arm) for arm in ARMS},
            "quiet_cpu_unobserved_kept_by_arm": {
                arm: sum(1 for run in kept if run.arm == arm and run.row["quiet_cpu_ok"] is None)
                for arm in ARMS
            },
        },
        "E1": e1,
        "E2": e2,
        "E3": e3,
        "descriptives": descriptives(kept),
        "labelled_lines": labelled,
    }
    record["sentences"] = render_sentences(record)
    return record


def _cell_name(cell: Mapping[str, Any]) -> str:
    return f"{MODEL_LABEL[cell['model']]} {cell['phase']}"


def _join(names: Sequence[str]) -> str:
    names = list(names)
    if len(names) == 1:
        return f"the {names[0]} cell"
    return "the " + ", ".join(names[:-1]) + f" and {names[-1]} cells"


def render_headline(record: Mapping[str, Any]) -> str:
    """§8.2: one E1-family fragment plus one E3 fragment.

    An E2 VIOLATED word anywhere withholds the all-WITHIN fragment: the WITHIN
    cells are then headlined as unsettled (§7.3).
    """

    violated = record["E2"]["violated_runs"] > 0
    words = {_cell_name(cell): cell["word"] for cell in record["E1"]}
    if violated:
        words = {name: (INDETERMINATE if word == WITHIN else word) for name, word in words.items()}
    outside = [name for name, word in words.items() if word == OUTSIDE]
    if outside:
        first = HEADLINE_E1["any_outside"].format(cells=_join(outside))
    elif all(word == WITHIN for word in words.values()):
        first = HEADLINE_E1["all_within"]
    elif all(word == NOT_ESTIMABLE for word in words.values()):
        first = HEADLINE_E1["none"]
    else:
        unsettled = [name for name, word in words.items() if word != WITHIN]
        first = HEADLINE_E1["unsettled"].format(cells=_join(unsettled))
    e3 = record["E3"]
    second = HEADLINE_E3[e3["word"]].format(within=e3["n"] - e3["k"], n=e3["n"], k=e3["k"])
    return f"{first} {second}"


def render_sentences(record: Mapping[str, Any]) -> list[str]:
    """§8: the registered sentences, selected by the words, in fixed order."""

    sentences: list[str] = [render_headline(record)]
    for cell in record["E1"]:
        if cell["word"] == NOT_ESTIMABLE:
            sentences.append(
                SENTENCE_E1_NOT_ESTIMABLE.format(
                    cell=_cell_name(cell), reason="; ".join(cell["reasons"]) or "refused"
                )
            )
            continue
        low, high = cell["interval_j"]
        text = SENTENCE_E1_LEAD.format(
            beta=f"{cell['beta_j']:.2f}", lo=f"{low:.2f}", hi=f"{high:.2f}", cell=_cell_name(cell)
        ) + SENTENCE_E1_TAIL[cell["word"]].format(tau=f"{cell['tau_j']:.2f}")
        a0 = cell.get("a0")
        if a0 and a0.get("flagged"):
            text = text[:-1] + SENTENCE_A0.format(
                d=f"{a0['d_j']:.2f}", lo=f"{a0['interval_j'][0]:.2f}", hi=f"{a0['interval_j'][1]:.2f}"
            ) + "."
        sentences.append(text)
    if any(cell["word"] != NOT_ESTIMABLE for cell in record["E1"]):
        sentences.append(SENTENCE_SCOPE)
    # §8.1: request-window contention is never observed (lead, 2026-12-04
    # 07:50), so the limitation sentence prints whenever any run is kept.
    unobserved = record["counts"]["quiet_cpu_unobserved_kept_by_arm"]
    if record["counts"]["kept"]:
        sentences.append(
            SENTENCE_QUIET_CPU_UNOBSERVED.format(
                n=sum(unobserved.values()),
                kept=record["counts"]["kept"],
                native=unobserved["native"],
                sync0=unobserved["sync0"],
                sync1000=unobserved["sync1000"],
            )
        )
    e3 = record["E3"]
    if e3["word"] == NOT_ESTIMABLE:
        sentences.append(SENTENCE_E3_NOT_ESTIMABLE.format(reason=e3["reason"]))
    else:
        sentences.append(SENTENCE_E3.format(within=e3["n"] - e3["k"], n=e3["n"], word=e3["word"]))
    if record["E2"]["violated_runs"]:
        sentences.append(SENTENCE_E2_VIOLATED.format(k=record["E2"]["violated_runs"]))
    if record["os_build"]["disclosure"]:
        sentences.append(record["os_build"]["disclosure"])
    return sentences


def printed_words(record: Mapping[str, Any]) -> list[str]:
    lines = []
    for cell in record["E1"]:
        lines.append(f"E1 {_cell_name(cell)}: {cell['word']}")
    lines.append(f"E3 pulse-bound transfer: {record['E3']['word']}")
    for key, value in record["E2"]["pairs"].items():
        lines.append(f"E2 {key}: {value['word']}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rows", nargs="+", type=Path, help="one n1_rows.jsonl per span")
    parser.add_argument("--out", type=Path, required=True, help="output record path (must not exist)")
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"refusing to overwrite {args.out}", file=sys.stderr)
        return 2
    try:
        record = analyse(read_rows(args.rows))
    except N1Refusal as refusal:
        record = {"schema": RECORD_SCHEMA_ID, "refusal": {"code": refusal.code, "detail": refusal.detail}}
        args.out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"N1 analysis refused: {refusal.code}")
        return 1
    args.out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for line in printed_words(record):
        print(line)
    for sentence in record["sentences"]:
        print(sentence)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
