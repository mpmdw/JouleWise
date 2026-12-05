"""N1 phase-edge check: the frozen analysis.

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
* Student-t quantiles are from ``joulewise/analysis_engine/distributions.py``.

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
import shutil
import statistics
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo

from joulewise.analysis_engine.distributions import student_t_quantile
from joulewise.bundle_read import BundleReader, BundleReadError, TracePoint, Window
from joulewise.powermetrics_fiducial import CommandedPulse, TraceInterval, detect_pulses
from joulewise.reduce import REDUCER_VERSION, _derive_anchor_context, _integrate
from joulewise.schemas import BenchmarkConfig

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
CLOCK_DELTA_TOLERANCE_S = 0.001
SUPPORT_TOLERANCE_S = 1e-6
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
E3_FIT_PRE_S = 2.0
E3_FIT_POST_S = 1.0

# Table S5 of Paper 1: the published average first-kind timing bound, J.
TAU_J: dict[tuple[str, str], float] = {
    ("qwen3-1p7b", "decode"): 1.69,
    ("qwen3-1p7b", "prefill"): 2.31,
    ("qwen3-8b", "decode"): 2.39,
    ("qwen3-8b", "prefill"): 2.41,
}
# Target cell -> (source workload, registered comparison sign).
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
DESCRIPTIVE = "DESCRIPTIVE"
ENCLOSED = "ENCLOSED"
VIOLATED = "VIOLATED"

# ------------------------------------------------------ §8 fixed sentences
SENTENCE_E1_LEAD = (
    "N1's phase-standardized native-minus-gapped contrast, with the registered "
    "sign for the {cell} cell, was {beta} J [{lo}, {hi}]"
)
SENTENCE_E1_TAIL = {
    WITHIN: ", inside the Part 1 comparison threshold of {tau} J.",
    OUTSIDE: ", outside the Part 1 comparison threshold of {tau} J.",
    INDETERMINATE: ", unresolved against the Part 1 comparison threshold of {tau} J.",
}
SENTENCE_E1_NOT_ESTIMABLE = (
    "N1 could not estimate the observed-arm contrast for the {cell} cell ({reason})."
)
SENTENCE_SCOPE = (
    "N1 used the same sampler and the contrast describes the observed N1 arms "
    "under the registered sensitivities. A post-fence tail inside one record "
    "can change true prefill energy with no change in the contrast."
)
SENTENCE_A0 = (
    "The P2048 prefix comparison was flagged at {d} J [{lo}, {hi}]."
)
SENTENCE_A0_UNFLAGGED = "The P2048 prefix comparison was unflagged at {d} J [{lo}, {hi}]."
SENTENCE_A0_UNAVAILABLE = "The P2048 prefix comparison was unavailable."
SENTENCE_A0_D42 = "D42 had no prefill-identity check."
SENTENCE_E3 = (
    "For the attempted combined-rail fits, {within} of {attempted} residual "
    "intervals lay wholly inside the pulse-derived bound, {outside} were "
    "disjoint and {unresolved} were unresolved, including {undetected} "
    "undetected fits. Fits share runs and spans."
)
SENTENCE_E3_NOT_ESTIMABLE = "N1 had no fitted-edge description ({reason})."
SENTENCE_E2_VIOLATED = (
    "The native total estimate was outside its own record enclosure in {k} "
    "runs. This is a diagnostic of the estimator and enclosure."
)
SENTENCE_OS_BUILD = "N1 ran on macOS build {n1}. Part 1's sessions ran on build {p1}."
SENTENCE_QUIET_CPU_UNOBSERVED = (
    "Outside-process CPU load during the request was unobserved in N1. "
    "During pre-start quiet and the gap it was unobserved for {n} of the "
    "{kept} kept runs (native {native}, sync0 {sync0}, sync1000 {sync1000})."
)
HEADLINE_E1 = {
    "all_within": "All four observed-arm contrasts lay within their Part 1 comparison thresholds.",
    "any_outside": "The observed-arm contrast lay outside the Part 1 comparison threshold for {cells}.",
    "unsettled": "The observed-arm comparison was unresolved or unavailable for {cells}.",
    "none": "N1 could not estimate the observed-arm contrasts.",
}
SENTENCE_PART1_LIMIT = "It gives no effect size, direction or correction for any Part 1 number."
SENTENCE_TRANSFER = (
    "On this stack and sampler, N1 compares Part 1's assignment of energy at the first-token "
    "edge with a gap-isolated estimate. " + SENTENCE_PART1_LIMIT
)
SENTENCE_E1_INDEPENDENCE = "The E1 intervals were computed under a working assumption of independent runs."
SENTENCE_OUTSIDE_LIMITATION = (
    "N1 does not separate an error in Part 1's assignment at the first-token edge from an effect "
    "of the pause itself, so Part 1's phase split for {cells} carries this as an unresolved limitation."
)
SENTENCE_LABEL = (
    "The N1 phase-edge check was added on 4 December 2026, after Part 1's analysis was complete. "
    "Its thresholds are Part 1's own average first-kind timing bounds from Table S5, borrowed as a yardstick."
)
SENTENCE_PREREGISTERED = "N1 was registered before any N1 run."
SENTENCE_TABLE_S5_MISMATCH = "The timing bounds in the printed Table S5 differ from the thresholds registered for N1."
PUBLICATION_PARENTHESIS = "N1: a device-synchronized 1 s pause and a sampling-phase sweep on the same laptop and stack"
PUBLICATION_ABSENT = {
    "a": "A phase-edge check ({n1}) was designed but not run for this print.",
    "b": (
        "A phase-edge check ({n1}) was registered on {registered} and had not been run when "
        "this paper was printed."
    ),
    "c": (
        "A phase-edge check ({n1}) was registered on {registered} and its runs were collected. "
        "Their energy had not been analysed when this paper was printed, and this paper reports no number from it."
    ),
    "d": (
        "A phase-edge check ({n1}) was registered on {registered}, run, and analysed on {analysed}, "
        "but its public record was not on the project's main branch at this paper's cutoff of 14 December 2026, "
        "so this paper reports no result from it."
    ),
}
SENTENCE_ABSENT_DATE_RULE = "That it is absent was decided by date, by a rule fixed before any N1 run."
SENTENCE_RECORD_REFUSAL = "The frozen N1 analysis refused ({code}), and this paper reports no number from it."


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
        if not _is_json_type(value, "number"):
            return False
        return value == int(value)
    if name == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            return False
        try:
            return math.isfinite(float(value))
        except OverflowError:
            return False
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


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key}")
        result[key] = value
    return result


def _beneath(base: Path, value: Any, code: str) -> Path:
    if not isinstance(value, str) or not value or "\0" in value:
        raise N1Refusal(code, "expected a relative path")
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise N1Refusal(code, "expected a relative path below its root")
    try:
        root = base.resolve()
        resolved = (root / relative).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise N1Refusal(code, "path cannot be resolved") from exc
    if resolved == root or not resolved.is_relative_to(root):
        raise N1Refusal(code, "path resolves outside its root")
    return resolved


@dataclass
class RowsInput:
    spans: dict[str, dict[str, Any]]
    runs: list[tuple[dict[str, Any], Path]]
    files: list[dict[str, str]]


def read_rows(paths: Sequence[Path], expected: Mapping[Path, str] | None = None) -> RowsInput:
    """Read and validate rows files; any invalid row refuses the analysis."""

    schema = _load_schema()
    spans: dict[str, dict[str, Any]] = {}
    runs: list[tuple[dict[str, Any], Path]] = []
    files: list[dict[str, str]] = []
    run_ids: set[str] = set()
    position_keys: set[tuple[str, int]] = set()
    bundle_paths: set[Path] = set()
    for path in paths:
        path = Path(path)
        try:
            raw = path.read_bytes()
            lines = raw.decode("utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            raise N1Refusal("rows_unreadable", path.name) from exc
        digest = hashlib.sha256(raw).hexdigest()
        if expected is not None and digest != expected[path]:
            raise N1Refusal("close_rows_digest_mismatch", path.name)
        files.append({"path": str(path), "sha256": digest})
        file_spans: set[str] = set()
        file_runs: list[dict[str, Any]] = []
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line, object_pairs_hook=_unique_keys, parse_float=Decimal)
            except ValueError as exc:
                raise N1Refusal("rows_malformed", f"{path}:{number}: {exc}") from exc
            problems = _schema_problems(row, schema, schema, f"{path.name}:{number}")
            if not problems:
                problems = _row_semantic_problems(row)
            if problems:
                raise N1Refusal("rows_schema_invalid", "; ".join(problems[:5]))
            if row["kind"] == "span":
                if row["span_id"] in spans:
                    raise N1Refusal("rows_duplicate_span", row["span_id"])
                if row["bracket"]["b_s"] is not None:
                    row["bracket"]["b_s"] = float(row["bracket"]["b_s"])
                spans[row["span_id"]] = row
                file_spans.add(row["span_id"])
            else:
                row["seq"] = int(row["seq"])
                row["phase_cmd"] = float(row["phase_cmd"])
                row["gap_ms_cmd"] = int(row["gap_ms_cmd"])
                row["stamps"] = {
                    key: float(value) if value is not None else None
                    for key, value in row["stamps"].items()
                }
                if row["output_tokens"] is not None:
                    row["output_tokens"] = int(row["output_tokens"])
                if row["ordering"] is not None:
                    row["ordering"] = {key: int(value) for key, value in row["ordering"].items()}
                file_runs.append(row)
        if len(file_spans) != 1:
            raise N1Refusal("rows_file_span_count", f"{path} has {len(file_spans)} span rows")
        (file_span,) = file_spans
        for row in file_runs:
            if row["span_id"] != file_span:
                raise N1Refusal("rows_run_span_mismatch", row["run_id"])
            key = (file_span, row["seq"])
            if key in position_keys:
                raise N1Refusal("rows_duplicate_seq", str(key))
            position_keys.add(key)
            if row["run_id"] in run_ids:
                raise N1Refusal("rows_duplicate_run_id", row["run_id"])
            run_ids.add(row["run_id"])
            if row["bundle"] is not None:
                bundle = _beneath(path.parent, row["bundle"], "rows_schema_invalid")
                if bundle in bundle_paths:
                    raise N1Refusal("rows_duplicate_bundle", row["run_id"])
                bundle_paths.add(bundle)
            runs.append((row, path.parent))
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
    """Describe deviations for diagnostics. Committed analysis requires the roster."""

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


def _quiet_neighbour(
    records: Sequence[TracePoint], straddler: int, side: str, quiet: QuietSide
) -> int:
    step = -1 if side == "before" else 1
    neighbour = straddler + step
    if not 0 <= neighbour < len(records) or not _whole_inside(
        records[neighbour], quiet.start_s, quiet.end_s
    ):
        raise N1Refusal("n1.quiet_side_unresolved", f"{side} neighbour not wholly quiet")
    return neighbour


def _level(
    records: Sequence[TracePoint],
    straddler: int,
    side: str,
    quiet: QuietSide,
    variant: str,
) -> float:
    """q-hat for one straddling record (§6.2, V1 in §6.5)."""

    neighbour = _quiet_neighbour(records, straddler, side, quiet)
    if variant != "late":
        return records[neighbour].power_w
    whole = [
        point for point in records
        if _whole_inside(point, quiet.start_s, quiet.end_s)
    ]
    # "late": the last three whole records of the quiet interval (pre-start
    # quiet: those nearest t_s; gap: those nearest the decode submit).
    late = whole[-LATE_LEVEL_RECORDS:]
    if len(late) != LATE_LEVEL_RECORDS:
        raise N1Refusal("n1.v1_unavailable", f"{side} has fewer than three whole quiet records")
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
    strata are the record centre, f in [1/4, 3/4), and its two ends."""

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
    run_id: str
    timing: dict[str, dict[str, Any]]


def load_bundle_records(
    bundle: Path, expected_config: Mapping[str, Any], expected_pin: str
) -> BundleRecords:
    """Part 1's own read of one run bundle (§6.1); refusals are structural."""

    try:
        reader = BundleReader(bundle)
        metadata = reader.metadata()
        config_bytes = (bundle / "config.json").read_bytes()
        if (
            config_bytes != _config_bytes(expected_config)
            or metadata.get("config_sha256") != hashlib.sha256(config_bytes).hexdigest()
            or metadata.get("run_id") != expected_config["run_id"]
            or metadata.get("git_commit") != expected_pin
        ):
            raise N1Refusal("n1.run_identity_mismatch")
        if metadata.get("clock_step_suspect") is True:
            raise N1Refusal("part1.clock_step_suspect")
        timing: dict[str, dict[str, Any]] = {}
        for event in reader.events():
            if event["event_type"] != "n1_timing":
                continue
            phase = event["phase"]
            if phase in timing or not isinstance(event.get("metadata"), dict):
                raise N1Refusal("n1.stamp_bundle_mismatch")
            timing[phase] = event["metadata"]
        windows = reader.phase_windows()
        context = _derive_anchor_context(
            reader,
            metadata,
            strict_calibration=True,
            reducer_version=REDUCER_VERSION,
        )
    except N1Refusal:
        raise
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
        run_id=metadata["run_id"],
        timing=timing,
    )


def _stamp(run: Run, name: str) -> float:
    value = run.row["stamps"][name]
    if value is None:
        raise N1Refusal("n1.stamp_missing", name)
    return float(value)


def structural_admission(
    run: Run,
    loader: Callable[[Path], BundleRecords],
) -> None:
    """§5.1, in registered order; appends exclusion codes to ``run.reasons``.

    Part 1 anchor reconstruction also checks native-counter integrity.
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
        ordered = ordered and t_s <= _stamp(run, "fence_call_s") <= t_e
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
            gap_ns = ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"]
            if abs(gap_ns - GAP_MS * 10**6) > GAP_TOLERANCE_MS * 10**6:
                run.reasons.append("n1.gap_realized_off")
                return
    if (
        row["output_tokens"] != OUTPUT_TOKENS
        or row["output_token_ids_sha256"] is None
    ):
        run.reasons.append("n1.token_mismatch")
        return
    try:
        loaded = loader(_beneath(run.base, row["bundle"], "rows_schema_invalid"))
    except N1Refusal as refusal:
        run.reasons.append(refusal.code)
        return
    if loaded.run_id != row["run_id"]:
        run.reasons.append("n1.run_identity_mismatch")
        return
    try:
        _check_witnesses(run, loaded)
    except N1Refusal as refusal:
        run.reasons.append(refusal.code)
        return
    run.records = sorted(loaded.records, key=lambda point: point.support_start_s)
    run.m_s = loaded.m_s
    run.s_s = loaded.s_s
    try:
        _geometry_checks(run, t_q, t_s, t_e, t_r, t_z)
    except N1Refusal as refusal:
        run.reasons.append(refusal.code)
        return
    if row["quiet_cpu_ok"] is False:
        run.reasons.append(LOAD_CORRELATED_CODE)


def _matches(value: Any, expected: float) -> bool:
    return _is_json_type(value, "number") and abs(value - expected) <= STAMP_BUNDLE_TOLERANCE_S


def _check_witnesses(run: Run, loaded: BundleRecords) -> None:
    stamps = run.row["stamps"]
    timing = loaded.timing
    if len(loaded.prefill_windows) != 1 or len(loaded.decode_windows) != 1:
        raise N1Refusal("n1.stamp_bundle_mismatch")
    prefill, decode = loaded.prefill_windows[0], loaded.decode_windows[0]
    start = timing.get("prefill_start", {})
    pairs = (
        (prefill.start_s, stamps["prefill_start_s"]),
        (prefill.end_s, stamps["prefill_end_s"]),
        (decode.start_s, stamps["decode_start_s"]),
        (decode.end_s, stamps["decode_end_s"]),
        (start.get("epoch_s"), stamps["prefill_start_s"]),
        (start.get("quiet_start_s"), stamps["quiet_start_s"]),
    )
    if not all(_matches(value, expected) for value, expected in pairs):
        raise N1Refusal("n1.stamp_bundle_mismatch")
    output = timing.get("decode_end", {})
    if (
        output.get("output_tokens") != OUTPUT_TOKENS
        or output.get("token_ids_sha256") != run.row["output_token_ids_sha256"]
    ):
        raise N1Refusal("n1.token_witness_mismatch")
    if run.arm not in SYNC_ARMS:
        return
    names = ("prefill_fence_enter", "prefill_complete", "decode_submit")
    epoch_names = ("fence_call_s", "prefill_end_s", "decode_start_s")
    mono_names = ("fence_call_mono_ns", "fence_return_mono_ns", "decode_submit_mono_ns")
    ordering = run.row["ordering"]
    for name, epoch_name, mono_name in zip(names, epoch_names, mono_names, strict=True):
        witness = timing.get(name, {})
        mono = witness.get("monotonic_after_s")
        if (
            not _matches(witness.get("epoch_s"), stamps[epoch_name])
            or not _is_json_type(mono, "number")
            or not math.isfinite(mono * 1e9)
            or round(mono * 1e9) != ordering[mono_name]
        ):
            raise N1Refusal("n1.stamp_bundle_mismatch")
    if timing["decode_submit"].get("decode_submissions_before_fence") != ordering["decode_submissions_before_fence"]:
        raise N1Refusal("n1.stamp_bundle_mismatch")
    for start_index, end_index in ((0, 1), (1, 2)):
        elapsed = stamps[epoch_names[end_index]] - stamps[epoch_names[start_index]]
        mono_elapsed = (ordering[mono_names[end_index]] - ordering[mono_names[start_index]]) / 1e9
        if abs(elapsed - mono_elapsed) > CLOCK_DELTA_TOLERANCE_S:
            raise N1Refusal("n1.clock_delta_mismatch")


def _geometry_checks(run: Run, t_q: float, t_s: float, t_e: float, t_r: float, t_z: float) -> None:
    records = run.records
    assert records is not None and run.m_s is not None
    m = run.m_s
    widths = [point.support_end_s - point.support_start_s for point in records]
    if not widths or not all(math.isfinite(width) and width > 0 for width in widths):
        raise N1Refusal("n1.record_coverage")
    median_w = statistics.median(widths)
    if records[0].support_start_s > t_q - m or records[-1].support_end_s <= t_z + m:
        raise N1Refusal("n1.record_coverage", "records do not cover the request")
    for edge in (t_s, t_e, t_r, t_z):
        # When an edge itself falls in a hole, inspect its first right record.
        index = next(i for i, point in enumerate(records) if edge < point.support_end_s)
        low = max(0, index - EDGE_NEIGHBOURHOOD_RECORDS)
        high = min(len(records), index + EDGE_NEIGHBOURHOOD_RECORDS + 1)
        for position in range(low, high):
            if widths[position] > RECORD_GAP_FACTOR * median_w:
                raise N1Refusal("n1.record_gap", "wide record near an edge")
            if position + 1 < len(records) and abs(
                records[position + 1].support_start_s - records[position].support_end_s
            ) > SUPPORT_TOLERANCE_S:
                raise N1Refusal("n1.record_gap", "discontinuous supports near an edge")
    covered_to = t_q - m
    for point in records:
        if point.support_end_s <= covered_to:
            continue
        if point.support_start_s > covered_to + SUPPORT_TOLERANCE_S:
            raise N1Refusal("n1.record_coverage", "interior support hole")
        covered_to = point.support_end_s
        if covered_to >= t_z + m:
            break
    if run.arm == "sync1000":
        guards = [
            point for point in records
            if _whole_inside(point, t_e + m, t_r - m)
        ]
        if len(guards) < GAP_GUARD_RECORDS_MIN:
            raise N1Refusal("n1.gap_not_isolated", "fewer than two guard records")

    for delta in (0.0, -m, m):
        shifted = _shift(records, delta)
        _check_quiet_geometry(shifted, t_s, "before", _quiet_before(run))
        if run.arm == "sync1000":
            _check_quiet_geometry(shifted, t_e, "after", _gap_side(run))


def _check_quiet_geometry(
    records: Sequence[TracePoint], edge: float, side: str, quiet: QuietSide
) -> None:
    target = edge if side == "before" else math.nextafter(edge, -math.inf)
    index = _containing(records, target)
    point = records[index]
    if point.support_start_s < edge < point.support_end_s:
        _quiet_neighbour(records, index, side, quiet)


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
        try:
            key = "T" if run.arm == "sync1000" else "A"
            values[f"{key}.{variant}"] = q_window_energy(
                records, t_s, t_e, before=_quiet_before(run),
                after=_gap_side(run) if run.arm == "sync1000" else None,
                variant=level,
            )
        except N1Refusal as refusal:
            if refusal.code != "n1.v1_unavailable":
                raise
        index, fraction = edge_fraction(records, t_e)
        values[f"q.{variant}"] = quadrant(fraction)
        values[f"r.{variant}"] = realized_stratum(fraction)
        if variant == "base":
            values["f"] = fraction
            values["edge_width_s"] = records[index].support_end_s - records[index].support_start_s
    assert run.records is not None and run.m_s is not None
    values["envelope_matched"] = values["r.V3-"] == values["r.V3+"]
    if run.arm != "sync1000":
        values["O"] = _integrate(run.records, t_s, t_e)
    if run.workload == "P2048" and run.arm in ("native", "sync1000"):
        prefix_end = t_e - A0_PREFIX_TRIM_S
        values["O_prefix"] = (
            _integrate(list(run.records), t_s, prefix_end) if prefix_end > t_s else None
        )
    # Tot and D have extra quiet-side requirements for E2/E6 only.
    if run.arm in ("native", "sync1000"):
        key, start, before = (
            ("Tot", t_s, _quiet_before(run)) if run.arm == "native"
            else ("D", t_r, _gap_side(run))
        )
        try:
            for delta in (0.0, -run.m_s, run.m_s):
                shifted = _shift(run.records, delta)
                _check_quiet_geometry(shifted, start, "before", before)
                _check_quiet_geometry(shifted, t_z, "after", _dwell_side(run))
            values[key] = q_window_energy(
                run.records, start, t_z, before=before, after=_dwell_side(run)
            )
        except N1Refusal:
            values[key] = None
    run.values = values


# ============================================================= statistics


def _mean_var(values: Sequence[float]) -> tuple[float, float, int]:
    n = len(values)
    # Require even the largest possible squared pairwise difference to fit.
    max_sample = math.sqrt(sys.float_info.max) / 2.0
    if any(not math.isfinite(value) or abs(value) > max_sample for value in values):
        raise ValueError("energy magnitude outside finite Welch domain")
    mean = math.fsum(values) / n
    var = statistics.variance(values) if n > 1 else 0.0
    return mean, var, n


def welch_df(components: Sequence[tuple[float, int]]) -> int:
    """Welch-Satterthwaite df for sum(c_j) with c_j = w_j^2 s_j^2 / n_j.

    ``components`` holds (c_j, n_j). The df is floored to an integer (at
    least 1), which only enlarges the t multiplier (§6.6).
    """

    scale = max(c for c, _ in components)
    if not math.isfinite(scale):
        raise ValueError("non-finite Welch variance")
    if scale == 0:
        return max(1, sum(n - 1 for _, n in components))
    scaled = [(c / scale, n) for c, n in components]
    total = math.fsum(c for c, _ in scaled)
    denominator = math.fsum(c * c / (n - 1) for c, n in scaled)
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

    try:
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
        if not math.isfinite(estimate) or not math.isfinite(variance):
            return None
        return {"estimate": estimate, "variance": variance, "df": welch_df(components)}
    except (ValueError, OverflowError):
        return None


def t_multiplier(quantile: float, df: int) -> float:
    return student_t_quantile(quantile, df)


# ============================================================ decisions


def e1_word(interval: tuple[float, float], tau: float) -> str:
    low, high = interval
    if -tau < low and high < tau:
        return WITHIN
    if high < -tau or low > tau:
        return OUTSIDE
    return INDETERMINATE


def _pair_runs(runs: Iterable[Run], pair: tuple[str, str], arm: str) -> list[Run]:
    return [run for run in runs if run.pair == pair and run.arm == arm]


def _realized_values(runs: Sequence[Run], value_key: str, stratum_key: str) -> dict[str, list[float]]:
    strata: dict[str, list[float]] = {key: [] for key in REALIZED_STRATA}
    for run in runs:
        strata[run.values[stratum_key]].append(run.values[value_key])
    return strata


def beta_for_pair(runs: Sequence[Run], pair: tuple[str, str]) -> dict[str, Any]:
    """β(m, w) with its variants, A_id and minima checks (§6.6, §7.1)."""

    native = _pair_runs(runs, pair, "native")
    gapped = _pair_runs(runs, pair, "sync1000")
    arms = {"native": native, "sync1000": gapped}
    complete = {
        arm: [run for run in group if ("A.V1" if arm == "native" else "T.V1") in run.values]
        for arm, group in arms.items()
    }
    counts = {}
    reasons: list[str] = []
    for arm, group in complete.items():
        point = Counter(run.values["r.base"] for run in group)
        matched = Counter(run.values["r.base"] for run in group if run.values["envelope_matched"])
        counts[f"{arm}_kept"] = len(arms[arm])
        counts[f"{arm}_v1_unavailable"] = len(arms[arm]) - len(group)
        counts[f"{arm}_complete"] = len(group)
        counts[f"{arm}_by_stratum"] = {key: point[key] for key in REALIZED_STRATA}
        counts[f"{arm}_matched_by_stratum"] = {key: matched[key] for key in REALIZED_STRATA}
        if len(group) < KEPT_MIN_PER_ARM:
            reasons.append(f"{arm} complete cases {len(group)} < {KEPT_MIN_PER_ARM}")
        if any(point[key] < STRATUM_MIN for key in REALIZED_STRATA):
            reasons.append(f"a realized bin has fewer than 2 complete {arm} runs")
        if any(matched[key] < STRATUM_MIN for key in REALIZED_STRATA):
            reasons.append(f"a realized bin has fewer than 2 envelope-matched {arm} runs")
    result: dict[str, Any] = {"counts": counts}
    estimates: dict[str, dict[str, Any] | None] = {}
    if not reasons:
        for variant in VARIANTS:
            stratum_key = f"r.{variant}"
            estimates[variant] = stratified_difference(
                _realized_values(complete["native"], f"A.{variant}", stratum_key),
                _realized_values(complete["sync1000"], f"T.{variant}", stratum_key),
                left_keys=REALIZED_STRATA,
                right_keys=REALIZED_STRATA,
            )
        if any(value is None for value in estimates.values()):
            reasons.append("a registered variant lacks bin support or finite statistics")
    if reasons:
        result.update({"estimable": False, "reasons": reasons})
        return result
    base = estimates["base"]
    assert base is not None
    a_id = max(abs(estimates[v]["estimate"] - base["estimate"]) for v in VARIANTS[1:])  # type: ignore[index]
    t_mult = t_multiplier(E1_QUANTILE, base["df"])
    h = t_mult * math.sqrt(base["variance"])
    if not all(math.isfinite(value) for value in (a_id, h, abs(base["estimate"]) + h + a_id)):
        result.update({"estimable": False, "reasons": ["a registered interval was non-finite"]})
        return result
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
    line = _welch_line(left, right)
    if line is None:
        return {"computed": False, "flagged": False}
    low, high = line["interval95_j"]
    margin = A0_RELATIVE * abs(statistics.fmean(left + right))
    return {
        "computed": True,
        "d_j": line["estimate_j"],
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


def _gapped_totals(runs: Sequence[Run]) -> list[float]:
    return [
        run.values["D"] + run.values["T.base"]
        for run in runs if run.values.get("D") is not None
    ]


def _against_enclosure(total: float, lower: float, upper: float) -> str:
    return ENCLOSED if lower <= total <= upper else VIOLATED


def e2_enclosure(runs: Sequence[Run], spans: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Compare like-for-like totals. Only a native total can fail its enclosure."""

    enclose_phase = _enclose_phase()
    pairs: dict[str, Any] = {}
    violated_runs = 0
    for model in MODELS:
        for workload in WORKLOADS:
            pair = (model, workload)
            gapped = _pair_runs(runs, pair, "sync1000")
            by_phase = {
                phase: _gapped_totals([run for run in gapped if run.phase_cmd == phase])
                for phase in PHASES
            }
            rows: list[dict[str, Any]] = []
            native = _pair_runs(runs, pair, "native")
            for run in native:
                bracket = spans[run.span_id]["bracket"]
                total = run.values.get("Tot")
                if bracket["status"] != "accepted" or total is None:
                    continue
                assert run.records is not None and run.m_s is not None and run.s_s is not None
                t_s = _stamp(run, "prefill_start_s")
                t_z = _stamp(run, "decode_end_s")
                reach = float(bracket["b_s"]) + run.s_s + run.m_s
                inner = Window(t_s + reach, t_z - reach)
                outer = Window(t_s - reach, t_z + reach)
                if (
                    run.records[0].support_start_s > outer.start_s
                    or run.records[-1].support_end_s < outer.end_s
                    or any(
                        right.support_start_s - left.support_end_s > SUPPORT_TOLERANCE_S
                        and left.support_end_s < outer.end_s and right.support_start_s > outer.start_s
                        for left, right in zip(run.records, run.records[1:])
                    )
                    or any(point.power_w < 0 for point in run.records)
                ):
                    continue
                lower = (
                    enclose_phase("total", [(run.records, [inner])])["lower_j"]
                    if inner.end_s > inner.start_s else 0.0
                )
                upper = enclose_phase("total", [(run.records, [outer])])["upper_j"]
                values = by_phase[run.phase_cmd]
                means = statistics.fmean(values) if values else None
                rows.append({
                    "run_id": run.row["run_id"], "span_id": run.span_id,
                    "phase_cmd": run.phase_cmd, "L": lower, "U": upper, "native_total_j": total,
                    "gapped_n": len(values), "gapped_mean_total_j": means,
                    "gapped_mean_minus_native_total_j": means - total if means is not None else None,
                    "status": _against_enclosure(total, lower, upper),
                })
            violated = sum(row["status"] == VIOLATED for row in rows)
            violated_runs += violated
            ratios = [row for row in rows if row["native_total_j"] > 0]
            word = NOT_ESTIMABLE
            if rows:
                word = VIOLATED if violated else ENCLOSED
            pairs[f"{model}/{workload}"] = {
                "word": word, "runs": rows, "unavailable_native": len(native) - len(rows),
                "violated_runs": violated, "share_n": len(ratios),
                "identified_share": statistics.fmean(
                    row["L"] / row["native_total_j"] for row in ratios
                ) if ratios else None,
                "assumed_share": statistics.fmean(
                    (row["U"] - row["L"]) / row["native_total_j"] for row in ratios
                ) if ratios else None,
            }
    return {"pairs": pairs, "violated_runs": violated_runs}


# ---------------------------------------------------------------- E3


def edge_residuals(run: Run, _b_s: float) -> list[dict[str, Any]]:
    """§7.2: Part 1's rectangle fit on one kept sync1000 run's own records."""

    assert run.records is not None and run.m_s is not None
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
        if not all(math.isfinite(value) for value in (low, high)) or low > high:
            out.append({"edge": name, "detected": False})
            continue
        # Part 1 adds m to the maximum excursion, not to each stored fit.
        out.append({"edge": name, "detected": True, "interval_s": [low - run.m_s, high + run.m_s]})
    return out


def e3_transfer(
    runs: Sequence[Run],
    spans: Mapping[str, Mapping[str, Any]],
    fitter: Callable[[Run, float], list[dict[str, Any]]] = edge_residuals,
) -> dict[str, Any]:
    accepted = {
        span_id: span["bracket"]["b_s"] for span_id, span in spans.items()
        if span["counted"] and span["bracket"]["status"] == "accepted"
    }
    totals: Counter = Counter()
    groups: dict[str, Counter] = {
        f"{span}/{model}/{workload}/{edge}": Counter()
        for span in accepted for model in MODELS for workload in WORKLOADS
        for edge in (("decode_rise", "prefill_fall") if workload == "P2048" else ("decode_rise",))
    }
    for run in runs:
        if run.arm != "sync1000" or run.span_id not in accepted:
            continue
        bound = accepted[run.span_id]
        fits = {fit["edge"]: fit for fit in fitter(run, bound)}
        edges = ["decode_rise"]
        if run.workload == "P2048":
            edges.append("prefill_fall")
        for edge in edges:
            group = groups[f"{run.span_id}/{run.model}/{run.workload}/{edge}"]
            fit = fits.get(edge)
            if fit is None or not fit["detected"]:
                status = "undetected"
            else:
                low, high = fit["interval_s"]
                if -bound <= low <= high <= bound:
                    status = "within"
                elif high < -bound or low > bound:
                    status = "outside"
                else:
                    status = "overlap"
            group[status] += 1
            totals[status] += 1

    def describe(counts: Counter) -> dict[str, int]:
        return {
            "attempted": sum(counts.values()), "within": counts["within"],
            "outside": counts["outside"], "overlap": counts["overlap"],
            "unresolved": counts["overlap"] + counts["undetected"],
            "undetected": counts["undetected"],
        }

    reason = None
    if not accepted:
        reason = "no span has an accepted pulse bracket"
    elif not totals:
        reason = "no kept gapped run in an accepted span"
    return {
        "word": NOT_ESTIMABLE if reason else DESCRIPTIVE,
        "reason": reason, **describe(totals),
        "spans_with_accepted_bracket": sorted(accepted),
        "by_span_model_workload_edge": {key: describe(counts) for key, counts in sorted(groups.items())},
    }


# --------------------------------------------------------- descriptives


def _welch_line(left: Sequence[float], right: Sequence[float]) -> dict[str, Any] | None:
    if len(left) < STRATUM_MIN or len(right) < STRATUM_MIN:
        return None
    difference = stratified_difference({0: list(left)}, {0: list(right)}, left_keys=[0], right_keys=[0])
    if difference is None:
        return None
    half = t_multiplier(DESCRIPTIVE_QUANTILE, difference["df"]) * math.sqrt(difference["variance"])
    low, high = difference["estimate"] - half, difference["estimate"] + half
    if not all(math.isfinite(value) for value in (low, high)):
        return None
    return {"estimate_j": difference["estimate"], "interval95_j": [low, high]}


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
                    _realized_values(native, "A.base", "r.base"),
                    _realized_values(sync0, "A.base", "r.base"),
                    left_keys=REALIZED_STRATA, right_keys=REALIZED_STRATA,
                )
                held = stratified_difference(
                    _realized_values(sync0, "A.base", "r.base"),
                    _realized_values(gapped, "T.base", "r.base"),
                    left_keys=REALIZED_STRATA, right_keys=REALIZED_STRATA,
                )
                entry["E4_beta_marker_j"] = marker and marker["estimate"]
                entry["E4_beta_held_j"] = held and held["estimate"]
            tot = [run.values["Tot"] for run in native if run.values.get("Tot") is not None]
            gap_totals = _gapped_totals(gapped)
            t_values = [run.values["T.base"] for run in gapped]
            entry["E6_decode_perturbation"] = _welch_line(gap_totals, tot)
            entry["E6_missing_by_arm"] = {
                "native": len(native) - len(tot), "sync1000": len(gapped) - len(gap_totals)
            }
            if workload == "D42":
                line = _welch_line(t_values, [0.0, 0.0])
                entry["E7_T_D42_prefill_j"] = line
                entry["E7_part1_held_average_native_j"] = (
                    statistics.fmean(run.values["O"] for run in native) if native else None
                )
            outer = [run.values["O"] - run.values["A.base"] for run in native]
            if outer:
                entry["outer_edge_O_minus_A_j"] = {"mean": statistics.fmean(outer), "min": min(outer), "max": max(outer)}
            step = [
                run.values["T.base"] / (_stamp(run, "prefill_end_s") - _stamp(run, "prefill_start_s"))
                - run.values["D"] / (_stamp(run, "decode_end_s") - _stamp(run, "decode_start_s"))
                for run in gapped if run.values.get("D") is not None
            ]
            delta_power = statistics.fmean(step) if step else None
            observed = []
            comparator = []
            for q in range(4):
                left = [run for run in native if run.values["q.base"] == q]
                right = [run.values["T.base"] for run in gapped if run.values["q.base"] == q]
                observed.append(
                    statistics.fmean(run.values["A.base"] for run in left) - statistics.fmean(right)
                    if left and right else None
                )
                comparator.append(statistics.fmean(
                    -run.values["f"] * (1 - run.values["f"]) * run.values["edge_width_s"] * delta_power
                    for run in left
                ) if left and delta_power is not None else None)
            entry["beta_by_realized_quadrant_j"] = observed
            entry["step_by_realized_quadrant_j"] = comparator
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


def _token_references(runs: Sequence[Run]) -> dict[tuple[str, str], dict[str, Any]]:
    references = {}
    for model in MODELS:
        for workload in WORKLOADS:
            pair = (model, workload)
            voters = [
                run for run in runs if run.pair == pair and run.arm == "native" and run.kept
            ]
            hashes = Counter(run.row["output_token_ids_sha256"] for run in voters)
            ranked = hashes.most_common(2)
            reference = None
            if ranked and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]):
                reference = ranked[0][0]
            references[pair] = {
                "sha256": reference, "status": "selected" if reference else ("tie" if ranked else "missing"),
                "votes": dict(sorted(hashes.items())), "voters": [run.row["run_id"] for run in voters],
            }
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
    loader: Callable[[Path], BundleRecords],
    provenance: Mapping[str, Any] | None = None,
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
    all_runs.sort(key=lambda run: (run.span_id, run.row["seq"]))
    for run in all_runs:
        exclusion = span_exclusions.get(run.span_id)
        if exclusion is not None:
            run.reasons.append(f"span.{exclusion}")
            continue
        structural_admission(run, loader)
    references = _token_references(all_runs)
    for run in all_runs:
        if not (run.kept or run.load_only):
            continue
        if run.row["output_token_ids_sha256"] != references[run.pair]["sha256"]:
            run.reasons.append("n1.token_mismatch")  # Never re-admit a hash mismatch.
            continue
        try:
            compute_run_values(run)
        except N1Refusal as refusal:
            run.reasons.append(refusal.code)
        except (ArithmeticError, ValueError):
            run.reasons.append("n1.estimator_numeric")
        if any(isinstance(value, float) and not math.isfinite(value) for value in run.values.values()):
            run.reasons.append("n1.estimator_numeric")
    kept = [run for run in all_runs if run.kept]
    e1 = e1_cells(kept)
    e3 = e3_transfer(
        kept, {k: v for k, v in rows.spans.items() if span_exclusions.get(k) is None}, fitter
    )
    e2 = e2_enclosure(kept, rows.spans)
    labelled = {
        "with_load_correlated_exclusions_readmitted": e1_cells(
            [run for run in all_runs if run.kept or run.load_only]
        ),
        "excluding_observed_battery_assist": e1_cells(
            [run for run in kept if run.row["battery_assist"] is not True]
        ),
        "envelope_matched_both_arms": e1_cells(
            [run for run in kept if run.arm == "sync0" or run.values["envelope_matched"]]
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
            "commitments": provenance,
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
        "run_admission": [
            {
                "span_id": run.span_id, "seq": run.row["seq"], "run_id": run.row["run_id"],
                "bundle": run.row["bundle"], "codes": run.reasons,
            }
            for run in all_runs
        ],
        "token_references": {"/".join(pair): ref for pair, ref in references.items()},
        "counts": {
            "rostered": len(all_runs),
            "kept": len(kept),
            "kept_by_pair_arm": {
                f"{model}/{workload}/{arm}": len(_pair_runs(kept, (model, workload), arm))
                for model in MODELS for workload in WORKLOADS for arm in ARMS
            },
            "exclusions": dict(sorted(exclusion_counts.items())),
            "phase_fallback": sum(1 for run in all_runs if run.row["phase_fallback"]),
            "battery_assist_kept_by_arm": {
                arm: {
                    label: sum(run.arm == arm and run.row["battery_assist"] is flag for run in kept)
                    for label, flag in (("yes", True), ("no", False), ("unknown", None))
                }
                for arm in ARMS
            },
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
    record["publication_label"] = _publication_label(True, False)
    record["sentences"] = render_sentences(record)
    limitation = _outside_limitation(e1)
    record["part1_limitations"] = _with_os_build(limitation, os_disclosure) if limitation else None
    return record


def _cell_name(cell: Mapping[str, Any]) -> str:
    return f"{MODEL_LABEL[cell['model']]} {cell['phase']}"


def _join(names: Sequence[str]) -> str:
    names = list(names)
    if len(names) == 1:
        return f"the {names[0]} cell"
    return "the " + ", ".join(names[:-1]) + f" and {names[-1]} cells"


def _outside_limitation(cells: Sequence[Mapping[str, Any]]) -> str | None:
    outside = [_cell_name(cell) for cell in cells if cell["word"] == OUTSIDE]
    return SENTENCE_OUTSIDE_LIMITATION.format(cells=_join(outside)) if outside else None


def _with_os_build(paragraph: str, disclosure: str | None) -> str:
    return f"{paragraph} {disclosure}" if disclosure else paragraph


def _e3_table(groups: Mapping[str, Mapping[str, int]]) -> str:
    lines = [
        "| Span | Model | Workload | Edge | Attempted | Within | Outside | Unresolved | Undetected |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for key, group in sorted(groups.items()):
        counts = [str(group[field]) for field in ("attempted", "within", "outside", "unresolved", "undetected")]
        lines.append("| " + " | ".join([*key.split("/"), *counts]) + " |")
    return "\n".join(lines)


def render_headline(record: Mapping[str, Any]) -> str:
    """E1 family wording, with any separate E2 diagnostic appended."""
    words = {_cell_name(cell): cell["word"] for cell in record["E1"]}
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
    violated = record["E2"]["violated_runs"]
    return f"{first} {SENTENCE_E2_VIOLATED.format(k=violated)}" if violated else first


def _format_e1(cell: Mapping[str, Any]) -> str:
    low, high = cell["interval_j"]
    tau = f"{cell['tau_j']:.2f}"
    for digits in range(2, 18):
        lo, hi = f"{low:.{digits}f}", f"{high:.{digits}f}"
        if e1_word((float(lo), float(hi)), float(tau)) == cell["word"]:
            break
    return SENTENCE_E1_LEAD.format(
        beta=f"{cell['beta_j']:.{digits}f}", lo=lo, hi=hi, cell=_cell_name(cell)
    ) + SENTENCE_E1_TAIL[cell["word"]].format(tau=tau)


def render_sentences(record: Mapping[str, Any]) -> list[str]:
    """§8: the registered sentences, selected by the words, in fixed order."""

    sentences: list[str] = [render_headline(record)]
    limitation = _outside_limitation(record["E1"])
    for cell in record["E1"]:
        if cell["word"] == NOT_ESTIMABLE:
            sentences.append(
                SENTENCE_E1_NOT_ESTIMABLE.format(
                    cell=_cell_name(cell), reason="; ".join(cell["reasons"]) or "refused"
                )
            )
            continue
        text = _format_e1(cell)
        a0 = cell.get("a0")
        if cell["phase"] == "decode":
            text += " " + SENTENCE_A0_D42
        elif not a0 or not a0["computed"]:
            text += " " + SENTENCE_A0_UNAVAILABLE
        else:
            prefix = SENTENCE_A0 if a0["flagged"] else SENTENCE_A0_UNFLAGGED
            text += " " + prefix.format(
                d=f"{a0['d_j']:.2f}", lo=f"{a0['interval_j'][0]:.2f}", hi=f"{a0['interval_j'][1]:.2f}"
            )
        if cell["word"] == OUTSIDE and limitation:
            text += " " + limitation
        sentences.append(text)
    estimable = any(cell["word"] != NOT_ESTIMABLE for cell in record["E1"])
    if estimable:
        sentences.append(SENTENCE_E1_INDEPENDENCE)
        sentences.append(SENTENCE_SCOPE)
    if all(
        cell["word"] != NOT_ESTIMABLE
        and (cell["a0"] is None or (cell["a0"]["computed"] and not cell["a0"]["flagged"]))
        for cell in record["E1"]
    ) and not record["roster_deviations"]:
        sentences.append(SENTENCE_TRANSFER)
    elif estimable:
        sentences.append(SENTENCE_PART1_LIMIT)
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
    disclosure = record["os_build"]["disclosure"]
    sentences = [_with_os_build(sentence, disclosure) for sentence in sentences]
    groups = e3["by_span_model_workload_edge"]
    if e3["word"] == DESCRIPTIVE and groups:
        pooled = _with_os_build(SENTENCE_E3.format(**e3), disclosure)
        sentences.append(f"{pooled}\n\n{_e3_table(groups)}")
    return sentences


# ======================================================= frozen input binding

REGISTRATION_PATH = "docs/registrations/n1_edge_v1.md"
FREEZE_PATH = "docs/registrations/n1_edge_v1.freeze.json"
CLOSE_PATH = "docs/registrations/n1_edge_v1.close.json"
PUBLICATION_RECORD_PATH = "docs/registrations/n1_edge_v1.record.json"
COLLECTION_DEADLINE = 1796975999  # 2026-12-10 23:59:59 PST, inclusive
PUBLICATION_CUTOFF = 1797321599  # 2026-12-14 23:59:59 PST, inclusive
SPAN_EXCLUSIONS = {None, "frozen_path_mismatch", "identity_mismatch", "clock_step", "os_build_change"}
SMOKE_CHECKS = (
    "soak", "phase_wait", "realized_start_spread", "clock_support", "token_parity",
    "cooldown", "feed_health", "power_restored", "slots_and_disk",
)


def _config_bytes(config: Mapping[str, Any]) -> bytes:
    return (json.dumps(config, indent=2, sort_keys=True) + "\n").encode()


def _hex(value: Any, size: int = 64) -> bool:
    return isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{size}}}", value) is not None


def _object(value: Any, keys: Iterable[str], code: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != set(keys):
        raise N1Refusal(code, "unexpected object fields")
    return value


def _json_object(raw: bytes, code: str) -> dict[str, Any]:
    try:
        value = json.loads(raw, object_pairs_hook=_unique_keys)
    except (ValueError, UnicodeError) as exc:
        raise N1Refusal(code, "invalid JSON") from exc
    if not isinstance(value, dict):
        raise N1Refusal(code, "expected an object")
    return value


def _git(*args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, check=False)
    if result.returncode:
        raise N1Refusal("commitment_git_refused", args[0])
    return result.stdout


def _commit_timestamp(commit: str) -> int:
    if not _hex(commit, 40):
        raise N1Refusal("commitment_git_refused", "expected full commit SHA")
    return int(_git("show", "-s", "--format=%ct", commit + "^{commit}"))


def _committed(commit: str, path: str) -> bytes:
    return _git("show", f"{commit}:{path}")


def _public_blob(commit: str, path: str) -> bytes | None:
    # Read tree metadata only. In particular, never open the publication record.
    row = _git("ls-tree", "-l", commit, "--", path).split()
    if len(row) == 5 and row[0] in (b"100644", b"100755") and row[1] == b"blob" and int(row[3]) > 0:
        return row[2]
    return None


def _publication_date(epoch: int) -> str:
    try:
        local = datetime.fromtimestamp(epoch, ZoneInfo("America/Los_Angeles"))
    except (OverflowError, OSError, ValueError) as exc:
        raise N1Refusal("publication_evidence_invalid", "unrepresentable date") from exc
    return f"{local.day} {local:%B %Y}"


def _publication_label(registered: bool, table_s5_differs: bool) -> str:
    parts = [SENTENCE_LABEL]
    if registered:
        parts.append(SENTENCE_PREREGISTERED)
    if table_s5_differs:
        parts.append(SENTENCE_TABLE_S5_MISMATCH)
    return " ".join(parts)


def _publication_artifact(
    print_main: str, path: str, receipt_commit: str | None, supplied_commit: str | None, code: str
) -> str | None:
    """Find committed evidence even when its optional CLI argument is omitted."""
    if supplied_commit and receipt_commit and supplied_commit != receipt_commit:
        raise N1Refusal(code, "publication commit disagrees with the receipt")
    committed = receipt_commit or supplied_commit
    public_blob = _public_blob(print_main, path)
    if committed:
        _commit_timestamp(committed)
        blob = _public_blob(committed, path)
        if blob is None or (public_blob is not None and blob != public_blob):
            raise N1Refusal(code, "publication commit lacks or disagrees with the public artifact")
        return committed
    if public_blob is not None:
        added = _git("log", "-1", "--first-parent", "--format=%H", print_main, "--", path)
        return added.decode().strip()
    return None


def publication_disposition(
    *,
    cutoff_main: str,
    print_main: str,
    close_commit: str | None = None,
    record_commit: str | None = None,
    magistrate_receipt: Path | None = None,
    registered_at: int | None = None,
    printed_at: int | None = None,
    table_s5_differs: bool = False,
) -> dict[str, str | None]:
    """§11, using the main snapshots and registration time from GitHub activity."""
    code = "publication_evidence_invalid"
    cutoff_commit_at = _commit_timestamp(cutoff_main)
    print_commit_at = _commit_timestamp(print_main)
    if cutoff_commit_at > PUBLICATION_CUTOFF:
        raise N1Refusal(code, "cutoff main commit is later than the cutoff")
    _git("merge-base", "--is-ancestor", cutoff_main, print_main)

    record_at_cutoff = _public_blob(cutoff_main, PUBLICATION_RECORD_PATH)
    registered = _public_blob(print_main, REGISTRATION_PATH) is not None
    label = _publication_label(registered, table_s5_differs)
    if not registered:
        if (
            record_at_cutoff or _public_blob(print_main, PUBLICATION_RECORD_PATH)
            or _public_blob(print_main, CLOSE_PATH) or close_commit or record_commit
            or magistrate_receipt is not None or registered_at is not None
        ):
            raise N1Refusal(code, "registration absent despite publication evidence")
        return {
            "form": "a", "sentence": PUBLICATION_ABSENT["a"].format(n1=PUBLICATION_PARENTHESIS), "label": label
        }
    if record_at_cutoff:
        if _public_blob(cutoff_main, REGISTRATION_PATH) is None:
            raise N1Refusal(code, "record at cutoff predates registration on main")
        return {"form": "included", "sentence": None, "label": label}

    additions = _git(
        "log", "--first-parent", "--diff-filter=A", "--format=%ct %H", print_main, "--", REGISTRATION_PATH
    ).splitlines()
    if not additions or magistrate_receipt is None:
        raise N1Refusal(code, "registration commit and magistrate receipt required")
    addition_at, addition_commit = additions[-1].decode().split()
    if (
        type(registered_at) is not int or type(printed_at) is not int
        or not int(addition_at) <= registered_at <= printed_at
        or printed_at < max(PUBLICATION_CUTOFF, print_commit_at)
    ):
        raise N1Refusal(code, "registration entry and print times required in chronological order")
    receipt = _object(
        _json_object(magistrate_receipt.read_bytes(), code),
        ("schema", "counted_span_closed", "counted_run_collected", "analysis_output_at", "close_commit", "record_commit"),
        code,
    )
    analysed = receipt["analysis_output_at"]
    counted_closed = receipt["counted_span_closed"]
    collected = receipt["counted_run_collected"]
    if (
        receipt["schema"] != "n1-edge-v1/publication-receipt/2"
        or type(counted_closed) is not bool or type(collected) is not bool
        or (collected and not counted_closed)
        or (analysed is not None and (type(analysed) is not int or not registered_at <= analysed <= printed_at))
        or any(receipt[key] is not None and not _hex(receipt[key], 40) for key in ("close_commit", "record_commit"))
    ):
        raise N1Refusal(code, "invalid magistrate receipt")

    close_ref = _publication_artifact(print_main, CLOSE_PATH, receipt["close_commit"], close_commit, code)
    record_ref = _publication_artifact(
        print_main, PUBLICATION_RECORD_PATH, receipt["record_commit"], record_commit, code
    )
    for commit in (close_ref, record_ref):
        if commit is not None:
            _git("merge-base", "--is-ancestor", addition_commit, commit)
            if _commit_timestamp(commit) > printed_at:
                raise N1Refusal(code, "publication evidence postdates print")
    if close_ref is not None:
        close = _json_object(_committed(close_ref, CLOSE_PATH), code)
        freeze_ref = close.get("freeze_commit")
        if not _hex(freeze_ref, 40):
            raise N1Refusal(code, "invalid close freeze binding")
        _git("merge-base", "--is-ancestor", freeze_ref, close_ref)
        close_at = _commit_timestamp(close_ref)
        _close_selection(close, freeze_ref, _commit_timestamp(freeze_ref), close_at)
        terminal = [a for attempts in close["slots"].values() for a in attempts if a["receipt_at"] is not None]
        completed = any(a["checked_at"] is not None and a["completed"] > 0 for a in terminal)
        if terminal and all(a["checked_at"] is not None for a in terminal) and collected and not completed:
            raise N1Refusal(code, "receipt claims collected runs but checked counts are zero")
        counted_closed |= bool(terminal)
        collected |= completed
        if analysed is not None and analysed < close_at:
            raise N1Refusal(code, "analysis output predates the committed close")

    if record_ref is not None and (analysed is None or analysed > _commit_timestamp(record_ref)):
        raise N1Refusal(code, "committed record needs a prior analysis date in the magistrate receipt")
    if analysed is not None and not counted_closed:
        raise N1Refusal(code, "analysis output without a counted span close has no absent form")
    if analysed is None and counted_closed and not collected:
        raise N1Refusal(code, "a counted span closed with no collected runs and no analysis output")
    form = "d" if analysed is not None else ("c" if collected else "b")
    sentence = PUBLICATION_ABSENT[form].format(
        n1=PUBLICATION_PARENTHESIS,
        registered=_publication_date(registered_at),
        analysed=_publication_date(analysed) if analysed is not None else None,
    )
    if form in ("c", "d"):
        sentence += " " + SENTENCE_ABSENT_DATE_RULE
    return {"form": form, "sentence": sentence, "label": label}


def check_registered_pins(registration: bytes, root: Path = REPO_ROOT) -> None:
    section = registration.decode().split("## 13. Freeze record\n", 1)[1].split("\n## 14.", 1)[0]
    expected = dict(re.findall(r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \|$", section, re.M))
    if not {str(Path(__file__).relative_to(REPO_ROOT)), str(SCHEMA_PATH.relative_to(REPO_ROOT))} <= expected.keys():
        raise N1Refusal("freeze_code_mismatch", "missing primary pins")
    for path, digest in expected.items():
        if hashlib.sha256((root / path).read_bytes()).hexdigest() != digest:
            raise N1Refusal("freeze_code_mismatch", path)


def _pin_bytes(entry: Any, root: Path, code: str) -> bytes:
    _object(entry, ("path", "sha256"), code)
    path = _beneath(root, entry["path"], code)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise N1Refusal(code, path.name) from exc
    if not _hex(entry["sha256"]) or hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise N1Refusal(code, path.name)
    return raw


def _freeze_identities(freeze: dict[str, Any], root: Path) -> dict[str, dict[str, Any]]:
    code = "freeze_identity_invalid"
    _object(freeze, ("schema", "analysis_commit", "n1_pin", "part1_os_build", "kits", "configs"), code)
    if (
        freeze["schema"] != "n1-edge-v1/freeze/1"
        or not _hex(freeze["n1_pin"], 40)
        or not _hex(freeze["analysis_commit"], 40)
        or not isinstance(freeze["part1_os_build"], str) or not freeze["part1_os_build"].strip()
    ):
        raise N1Refusal(code)
    _object(freeze["kits"], ("S0", *COUNTED_SPANS), code)
    for span, entry in freeze["kits"].items():
        kit = _json_object(_pin_bytes(entry, root, code), code)
        frozen = kit.get("frozen")
        legs = kit.get("legs")
        if (
            not isinstance(frozen, dict) or frozen.get("commit") != freeze["n1_pin"]
            or kit.get("span") != int(span[1:]) or kit.get("master_seed") != MASTER_SEED
            or not isinstance(legs, list) or len(legs) != len(registered_roster(span))
        ):
            raise N1Refusal(code, span)
        for seq, (leg, assignment) in enumerate(zip(legs, registered_roster(span), strict=True), 1):
            if (
                not isinstance(leg, dict) or leg.get("leg_id") != f"L{seq:03d}"
                or leg.get("campaign_id") != _campaign_id(span)
                or tuple(leg.get(key) for key in ("model", "workload", "arm", "phase_cmd")) != assignment
            ):
                raise N1Refusal(code, f"{span} roster")
    config_keys = [f"{model}/{workload}" for model in MODELS for workload in WORKLOADS]
    _object(freeze["configs"], config_keys, code)
    configs = {}
    for key, entry in freeze["configs"].items():
        raw_config = _json_object(_pin_bytes(entry, root, code), code)
        try:
            configs[key] = BenchmarkConfig.from_mapping(raw_config).to_dict()
        except ValueError as exc:
            raise N1Refusal(code, key) from exc
    return configs


def _campaign_id(span: str) -> str:
    return "n1-edge-smoke" if span == "S0" else f"n1-edge-{span.lower()}"


def _close_selection(
    close: dict[str, Any], freeze_commit: str, freeze_at: int, close_commit_at: int
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    code = "close_manifest_invalid"
    _object(close, ("schema", "freeze_commit", "closed_at", "slots"), code)
    if close["schema"] != "n1-edge-v1/close/1" or close["freeze_commit"] != freeze_commit:
        raise N1Refusal(code, "freeze binding")
    slots = _object(close["slots"], COUNTED_SPANS, code)
    attempt_ids = set()
    rows_paths = set()
    for attempts in slots.values():
        if not isinstance(attempts, list):
            raise N1Refusal(code, "attempts must be in arm order")
        previous = freeze_at
        for attempt in attempts:
            _object(attempt, (
                "id", "armed_at", "receipt_at", "checked_at", "close_status", "completed",
                "span_exclusion", "rows",
            ), code)
            identity = attempt["id"]
            armed, received, checked = (attempt[key] for key in ("armed_at", "receipt_at", "checked_at"))
            if (
                not isinstance(identity, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", identity)
                or identity in attempt_ids or type(armed) is not int or not previous < armed <= close_commit_at
                or (received is not None and (type(received) is not int or not armed <= received <= close_commit_at))
                or (checked is not None and (
                    type(checked) is not int or received is None or not received <= checked <= close_commit_at
                ))
            ):
                raise N1Refusal(code, "attempt identity or timing")
            previous = armed
            attempt_ids.add(identity)
            if checked is None:
                if any(attempt[key] is not None for key in ("close_status", "completed", "span_exclusion", "rows")):
                    raise N1Refusal(code, "unchecked attempt has adjudication fields")
                continue
            completed = attempt["completed"]
            status = attempt["close_status"]
            exclusion = attempt["span_exclusion"]
            if (
                type(completed) is not int or not 0 <= completed <= RUNS_PER_SPAN
                or status not in ("clean", "not_clean")
                or not (exclusion is None or isinstance(exclusion, str) and exclusion in SPAN_EXCLUSIONS)
            ):
                raise N1Refusal(code, "Check counts or status")
            entry = attempt["rows"]
            if entry is not None:
                _object(entry, ("path", "sha256"), code)
                if (
                    not isinstance(entry["path"], str)
                    or Path(entry["path"]).parts[-2:] != (identity, "n1_rows.jsonl")
                    or entry["path"] in rows_paths or not _hex(entry["sha256"])
                ):
                    raise N1Refusal(code, "attempt rows binding")
                rows_paths.add(entry["path"])

    s4_checks = [a["checked_at"] for a in slots["S4"] if a["checked_at"] is not None]
    closed_at = min([COLLECTION_DEADLINE, *s4_checks])
    if type(close["closed_at"]) is not int or close["closed_at"] != closed_at or not freeze_at < closed_at <= close_commit_at:
        raise N1Refusal(code, "collection close event")

    eligible = sorted(
        (attempts[0]["checked_at"], span)
        for span, attempts in slots.items()
        if span != "S4" and attempts and attempts[0]["checked_at"] is not None
        and attempts[0]["checked_at"] < closed_at and attempts[0]["close_status"] == "not_clean"
        and attempts[0]["completed"] < RUNS_PER_SPAN // 2
    )
    retry_span = eligible[0][1] if eligible else None
    selected = {}
    decisions = {}
    for span in COUNTED_SPANS:
        attempts = slots[span]
        candidates = attempts[:1]
        if span == retry_span and len(attempts) > 1 and attempts[1]["armed_at"] > attempts[0]["checked_at"]:
            candidates = attempts[:2]
        selection = None
        for attempt in candidates:
            if attempt["checked_at"] is not None and attempt["checked_at"] <= closed_at and attempt["rows"] is not None:
                selection = attempt
        if selection:
            selected[span] = selection
        for attempt in attempts:
            if attempt == selection:
                reason = "selected"
            elif attempt not in candidates:
                reason = "competing_attempt"
            elif attempt["checked_at"] is None or attempt["checked_at"] > closed_at:
                reason = "unchecked_or_late"
            elif attempt["rows"] is None:
                reason = "rows_missing"
            else:
                reason = "superseded"
            decisions[attempt["id"]] = reason
    return selected, decisions


def _verified_rows(
    root: Path, selected: Mapping[str, dict[str, Any]], freeze: Mapping[str, Any]
) -> RowsInput:
    code = "close_rows_mismatch"
    paths = {
        span: _beneath(root, attempt["rows"]["path"], code)
        for span, attempt in selected.items()
    }
    if len(set(paths.values())) != len(paths):
        raise N1Refusal(code, "aliased rows files")
    rows = read_rows(
        list(paths.values()), {path: selected[span]["rows"]["sha256"] for span, path in paths.items()}
    )
    if rows.spans.keys() != selected.keys():
        raise N1Refusal(code, "selected slots")
    for span, attempt in selected.items():
        header = rows.spans[span]
        if (
            header["n1_pin"] != freeze["n1_pin"]
            or header["kit_sha256"] != freeze["kits"][span]["sha256"]
            or header["part1_os_build"] != freeze["part1_os_build"]
        ):
            raise N1Refusal("freeze_span_identity_mismatch", span)
        roster = registered_roster(span)
        actual = sorted(
            (row for row, base in rows.runs if base == paths[span].parent),
            key=lambda row: row["seq"],
        )
        if (
            header["master_seed"] != MASTER_SEED
            or header["close_status"] != attempt["close_status"]
            or (header["span_exclusion"] is not None and header["span_exclusion"] != attempt["span_exclusion"])
            or len(actual) != len(roster)
            or attempt["completed"] != sum(row["status"] == "completed" for row in actual)
        ):
            raise N1Refusal(code, span)
        for seq, (row, assignment) in enumerate(zip(actual, roster, strict=True), 1):
            observed = tuple(row[key] for key in ("model", "workload", "arm", "phase_cmd"))
            if (
                row["span_id"] != span or row["seq"] != seq or observed != assignment
                or row["run_id"] != f"{_campaign_id(span)}-l{seq:03d}"
            ):
                raise N1Refusal(code, f"{span} roster")
        header["span_exclusion"] = attempt["span_exclusion"]
    return rows


def _analyse_committed(root: Path, freeze_commit: str, close_commit: str) -> dict[str, Any]:
    freeze_at = _commit_timestamp(freeze_commit)
    close_at = _commit_timestamp(close_commit)
    _git("merge-base", "--is-ancestor", freeze_commit, close_commit)
    freeze_raw = _committed(freeze_commit, FREEZE_PATH)
    close_raw = _committed(close_commit, CLOSE_PATH)
    freeze = _json_object(freeze_raw, "freeze_identity_invalid")
    configs = _freeze_identities(freeze, root)
    analysis_commit = freeze["analysis_commit"]
    _commit_timestamp(freeze["n1_pin"])
    _git("merge-base", "--is-ancestor", analysis_commit, freeze_commit)
    registration = _committed(analysis_commit, REGISTRATION_PATH)
    if (REPO_ROOT / REGISTRATION_PATH).read_bytes() != registration:
        raise N1Refusal("freeze_code_mismatch", REGISTRATION_PATH)
    check_registered_pins(registration)
    _git("diff", "--quiet", analysis_commit, "--", "joulewise", str(ENCLOSURE_PATH.relative_to(REPO_ROOT)))
    close = _json_object(close_raw, "close_manifest_invalid")
    selected, decisions = _close_selection(close, freeze_commit, freeze_at, close_at)
    rows = _verified_rows(root, selected, freeze)
    expected = {
        (base / row["bundle"]).resolve(): configs[f"{row['model']}/{row['workload']}"] | {"run_id": row["run_id"]}
        for row, base in rows.runs if row["bundle"] is not None
    }
    provenance = {
        "freeze_commit": freeze_commit, "freeze_sha256": hashlib.sha256(freeze_raw).hexdigest(),
        "analysis_commit": analysis_commit, "n1_pin": freeze["n1_pin"],
        "kit_sha256_by_span": {span: kit["sha256"] for span, kit in freeze["kits"].items()},
        "close_commit": close_commit,
        "close_sha256": hashlib.sha256(close_raw).hexdigest(), "closed_at": close["closed_at"],
        "selection": {span: selected[span]["id"] if span in selected else None for span in COUNTED_SPANS},
        "attempts": decisions,
    }
    return analyse(rows, loader=lambda path: load_bundle_records(path, expected[path], freeze["n1_pin"]), provenance=provenance)


def _smoke_evidence(rows_path: Path, kit_path: Path, production_root: Path) -> dict[str, bool]:
    """Project the harness's smoke witnesses to booleans without exposing timings."""
    code = "smoke_no_go"
    span = rows_path.parent
    rows = read_rows([rows_path])
    if set(rows.spans) != {"S0"}:
        raise N1Refusal(code)
    kit_raw = kit_path.read_bytes()
    kit = _json_object(kit_raw, code)
    receipt = _json_object((span / "runner_receipt.json").read_bytes(), code)
    if (
        hashlib.sha256(kit_raw).hexdigest() != rows.spans["S0"]["kit_sha256"]
        or receipt["kit"]["sha256"] != rows.spans["S0"]["kit_sha256"]
        or receipt["kit"]["frozen_commit"] != rows.spans["S0"]["n1_pin"]
        or kit["frozen"]["commit"] != rows.spans["S0"]["n1_pin"]
        or kit["span"] != 0
        or receipt["mock"] is not False
        or not receipt["ended"]
    ):
        raise N1Refusal(code)
    checks = _json_object((span / "n1-smoke-checks.json").read_bytes(), code)
    steps = {step["name"]: step["rc"] for step in receipt["steps"]}
    legs = {item["leg_id"]: item for item in checks["runs"]}
    cap = kit["span_template"]["leg_worst_case_s"]
    timings = []
    for row, _ in rows.runs:
        leg_id = f"L{row['seq']:03d}"
        bundle = _beneath(span, row["bundle"], code)
        timing = _json_object((bundle.parent / "n1-timing.json").read_bytes(), code)
        metadata = _json_object((bundle / "metadata.json").read_bytes(), code)
        timings.append((row, legs[leg_id], timing, metadata))
    return _smoke_predicates(
        timings, receipt, steps, checks, cap, shutil.disk_usage(production_root).free
    )


def _smoke_predicates(timings, receipt, steps, checks, cap, free_bytes) -> dict[str, bool]:
    spread: dict[tuple[str, str, str], list[float]] = {}
    clock_ok = True
    for row, _, timing, metadata in timings:
        support = timing["realized_start_support"]
        anchor = metadata["uncertainty_evidence"]["clock_anchor"]
        if (
            anchor["status"] != "bounded"
            or not timing["phase_reference"]
            or metadata.get("clock_step_suspect") is True
            or not support
            or not _is_json_type(support.get("fraction"), "number")
            or not 0 <= support["fraction"] < 1
        ):
            clock_ok = False
            continue
        key = (row["model"], row["workload"], row["arm"])
        spread.setdefault(key, []).append(support["fraction"])
    phase_spread_ok = len(spread) == 6
    for values in spread.values():
        if len(values) != 2:
            phase_spread_ok = False
            continue
        delta = abs(values[0] - values[1])
        phase_spread_ok = phase_spread_ok and min(delta, 1 - delta) >= 0.25
    meter = receipt["meter"]
    return {
        "soak": checks["soak_pass"] is True and steps.get("soak") == 0,
        "phase_wait": checks["phase_wait_pass"] is True and all(
            leg["phase_wait_pass"] is True for _, leg, _, _ in timings
        ),
        "realized_start_spread": phase_spread_ok,
        "clock_support": clock_ok,
        # The independent row preflight checks the exact per-pair hashes.
        "token_parity": all(row["output_token_ids_sha256"] is not None for row, _, _, _ in timings),
        "cooldown": all(
            timing["cooldown"] == ("first_run_exempt" if row["seq"] == 1 else "recovered")
            for row, _, timing, _ in timings
        ),
        "feed_health": (
            all(steps.get(f"{action}-{feed}") == 0 for action in ("start", "stop")
                for feed in ("agents", "volumes", "meter"))
            and receipt["span_result"]["fault"] is False
            and meter["present"] is True and meter["proven_stopped"] is True
            and meter["polls"] > 0 and meter["bad_polls"] == meter["usb_errors"] == 0
        ),
        "power_restored": steps.get("restore") == 0 and receipt["rc"] == 0,
        "slots_and_disk": free_bytes >= 25_000_000_000 and all(
            0 < leg["slot_wall_s"] <= cap for _, leg, _, _ in timings
        ),
    }


def smoke_preflight(path: Path, checks: dict[str, Any] | None = None) -> None:
    rows = read_rows([path])
    if set(rows.spans) != {"S0"} or checks is None:
        raise N1Refusal("smoke_only")
    _object(checks, SMOKE_CHECKS, "smoke_no_go")
    if (
        any(checks[name] is not True for name in SMOKE_CHECKS)
        or roster_deviations(rows)
        or rows.spans["S0"]["close_status"] != "clean"
        or rows.spans["S0"]["span_exclusion"] is not None
    ):
        raise N1Refusal("smoke_no_go")
    hashes: dict[tuple[str, str], set[str]] = {}
    for row, _ in rows.runs:
        if row["output_token_ids_sha256"] is None:
            raise N1Refusal("smoke_no_go")
        hashes.setdefault((row["model"], row["workload"]), set()).add(row["output_token_ids_sha256"])
        if row["status"] != "completed" or row["output_tokens"] != OUTPUT_TOKENS or row["part1_exclusions"]:
            raise N1Refusal("smoke_no_go")
        if row["arm"] in SYNC_ARMS:
            order = row["ordering"]
            if (
                order is None or order["decode_submissions_before_fence"] != 0
                or not order["fence_call_mono_ns"] <= order["fence_return_mono_ns"] <= order["decode_submit_mono_ns"]
            ):
                raise N1Refusal("smoke_no_go")
            gap_ns = order["decode_submit_mono_ns"] - order["fence_return_mono_ns"]
            if row["arm"] == "sync1000" and abs(gap_ns - 10**9) > 5 * 10**6:
                raise N1Refusal("smoke_no_go")
    if any(len(values) != 1 for values in hashes.values()):
        raise N1Refusal("smoke_no_go")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--collection", type=Path, help="root of the frozen input paths and selected attempts")
    mode.add_argument("--smoke", type=Path, help="S0 rows, structural checks only")
    mode.add_argument("--publication", action="store_true", help="§11 publication form from structural evidence")
    parser.add_argument("--freeze", help="full commit containing the pre-arm freeze manifest")
    parser.add_argument("--close", help="full commit containing the outcome-blind close manifest")
    parser.add_argument("--smoke-checks", type=Path, help="boolean-only S0 attestation (synthetic preflight)")
    parser.add_argument("--smoke-kit", type=Path, help="frozen S0 kit for a production smoke Check")
    parser.add_argument("--production-root", type=Path, help="output volume for the counted spans")
    parser.add_argument("--cutoff-main", help="main SHA at the registered publication cutoff")
    parser.add_argument("--print-main", help="main SHA at print time")
    parser.add_argument("--record-commit", help="full SHA containing a record still off main")
    parser.add_argument("--magistrate-receipt", type=Path, help="structure-only publication receipt")
    parser.add_argument("--registered-at", type=int, help="registration's first main entry from GitHub activity, UTC epoch second")
    parser.add_argument("--printed-at", type=int, help="paper print time, UTC epoch second")
    parser.add_argument("--table-s5-differs", action="store_true", help="print the Table S5 mismatch disclosure")
    args = parser.parse_args(argv)

    if args.publication:
        if not args.cutoff_main or not args.print_main or any(
            (args.freeze, args.smoke_checks, args.smoke_kit, args.production_root)
        ):
            parser.error("--publication requires --cutoff-main and --print-main with publication evidence only")
        try:
            publication = publication_disposition(
                cutoff_main=args.cutoff_main, print_main=args.print_main, close_commit=args.close,
                record_commit=args.record_commit, magistrate_receipt=args.magistrate_receipt,
                registered_at=args.registered_at, printed_at=args.printed_at,
                table_s5_differs=args.table_s5_differs,
            )
        except (N1Refusal, OSError) as exc:
            code = exc.code if isinstance(exc, N1Refusal) else "publication_evidence_invalid"
            print(f"N1 publication refused: {code}", file=sys.stderr)
            return 1
        print(json.dumps(publication, sort_keys=True))
        return 0
    if (
        any((args.cutoff_main, args.print_main, args.record_commit, args.magistrate_receipt, args.table_s5_differs))
        or args.registered_at is not None or args.printed_at is not None
    ):
        parser.error("publication evidence requires --publication")

    if args.smoke is not None:
        if args.freeze or args.close:
            parser.error("--smoke cannot use collection commitments")
        if (args.smoke_kit is None) != (args.production_root is None) or (args.smoke_kit and args.smoke_checks):
            parser.error("use both --smoke-kit and --production-root, or --smoke-checks")
        try:
            checks = None
            if args.smoke_kit:
                checks = _smoke_evidence(args.smoke, args.smoke_kit, args.production_root)
            elif args.smoke_checks:
                checks = _json_object(args.smoke_checks.read_bytes(), "smoke_no_go")
            smoke_preflight(args.smoke, checks)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            print(exc.code if isinstance(exc, N1Refusal) else "smoke_no_go")
            return 1
        return 0

    if not args.freeze or not args.close or args.smoke_checks or args.smoke_kit or args.production_root:
        parser.error("--collection requires --freeze and --close")
    target = args.collection / "n1-analysis-record.json"
    try:
        handle = target.open("x", encoding="utf-8")
    except OSError:
        print("N1 analysis refused: output_unavailable", file=sys.stderr)
        return 2
    with handle:
        try:
            record = _analyse_committed(args.collection, args.freeze, args.close)
            payload = json.dumps(record, indent=2, sort_keys=True, allow_nan=False)
        except N1Refusal as refusal:
            record = {"schema": RECORD_SCHEMA_ID, "refusal": {"code": refusal.code, "detail": refusal.detail}}
        except (OSError, ValueError, ArithmeticError):
            record = {"schema": RECORD_SCHEMA_ID, "refusal": {"code": "analysis_input_or_numeric_refusal"}}
        if "refusal" in record:
            record["sentences"] = [SENTENCE_RECORD_REFUSAL.format(code=record["refusal"]["code"])]
            payload = json.dumps(record, indent=2, sort_keys=True, allow_nan=False)
        handle.write(payload + "\n")
    print("N1 analysis record ready for publication.")
    return int("refusal" in record)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
