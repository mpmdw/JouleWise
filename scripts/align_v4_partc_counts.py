#!/usr/bin/env python3
"""RL-247 §2: the three Part C notice counts for N1-3, N1-4 and N1-5, read from an archived Part C run.

Read-only. It takes the run's records in the shape the archive replay reads them
(``align_r1_followup_kit.py replay-archived --output <run>/part-c --runtime-config <config>``: the members under
``<run>/part-c``, the soak under ``<run>/soak/idle_soak``) and reads every file through the evaluator's own
custody-bound readers. It changes nothing and enters nothing. It prints three lines, one per finding, with counts
and ``yes``/``no`` only: no energy, power, clock, temperature or load value.

N1-3  For ``d-bank-benign-s1`` and ``x-g``: the data rows of the member's ``power_trace.csv`` (the rows the
      evaluator's ``csv.DictReader`` returns: the header is not a row), and whether the member's record carries
      a ``power_unavailable`` flag, in the receipt's ``episode_flags`` or in the episode the evaluator rebuilds
      from the bound bytes (``_episode_from_bound_trace``, which adds ``power_unavailable:no_bundle_trace``
      when no trace is left). Pass: more than zero rows and no flag, for both.
N1-4  For step D's decode: the rows the evaluator hands to ``r1_runtime.t_decline`` (``_recompute_decline``:
      the producer's reduction of the bound ``raw/powermetrics.plist`` and ``rich_telemetry.jsonl``, on the
      episode clock), taken by ``t_decline``'s own selection: a clock-bearing row (``clock_mhz`` not null) whose
      interval meets the decode (ends after the first-token stamp, starts before the turn's end). Each row is
      read at its end stamp, capped at the decode's end. The decode runs from turn 0's first-token stamp to its
      end. Between consecutive points of (first token, row stamps in order, decode end) each gap of ``g`` ns
      holds ``g // 10 s`` disjoint ten-second stretches with no row; the count is their sum. It is zero exactly
      when no ten-second interval anywhere in the decode, before the first row and after the last included,
      lacks a clock-bearing row, so no fixed grid can place a hole between two bins. Pass: zero.
N1-5  Over the three journals the evaluator judges with ``os_load_verdict`` (the soak's and those of the two
      quiet members, ``capture-predecessor-30b`` and ``step-d``), read as ``_check_load`` reads them: a run is
      a maximal stretch of consecutive samples with ``cpu_busy_cores > CPU_BUSY_CORES_LIMIT`` (the frozen
      ``_sustained_busy``'s comparison); its length is its last sample's ``cpu_busy_t_s`` minus its first's.
      Pass: the longest run is under ``CPU_BUSY_SUSTAINED_S``. The line prints it in whole seconds rounded down,
      which is under the integer limit exactly when the pass is ``yes``.

Exit status: 0 when all three pass, 1 when any fails, 2 when an input is missing, unbound or unreadable, or
step D has no first-token stamp or a journal no sample (never a pass). ``--json`` prints the same fields as one
JSON object.
"""
from __future__ import annotations

import argparse
from csv import DictReader
from io import StringIO
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import align_r1_part_c as pc  # noqa: E402
from scripts import align_r1_rehearsal as r1  # noqa: E402

GATED = ("d-bank-benign-s1", "x-g")
STEP = "step-d"
JUDGED_LOADS = ("idle", *pc.QUIET_MEMBERS)
STRETCH_NS = 10 * pc.NS
POWER_UNAVAILABLE = "power_unavailable"


class _Handed(BaseException):
    """The rows ``_recompute_decline`` hands to ``t_decline``. Not an ``Exception``: it passes the evaluator's
    ``except Exception`` and stops the reduction before the receipt comparison, which is the evaluator's."""

    def __init__(self, samples, turn):
        super().__init__("t_decline rows")
        self.samples = samples
        self.turn = turn


def trace_rows(raw):
    """N1-3: the data rows of a bound ``power_trace.csv``, as the evaluator's ``DictReader`` reads them."""
    return sum(1 for _ in DictReader(StringIO(raw.decode("utf-8"), newline="")))


def carries_power_unavailable(receipt, episode, kind=None):
    flags = receipt.get("episode_flags")
    if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
        raise pc.EvidenceFailure("receipt_fields", kind, pc.RECEIPT_NAME, field="episode_flags")
    return any(flag.startswith(POWER_UNAVAILABLE) for flag in (*flags, *episode.flags))


def stretches_without_clock_row(samples, first_token_ns, end_ns):
    """N1-4: disjoint ten-second stretches of the decode with no clock-bearing row (module docstring)."""
    if first_token_ns is None or not first_token_ns <= end_ns:
        raise pc.EvidenceFailure("step_decline", STEP, pc.STEP_PM_SOURCES[0], field="first_token_ns")
    stamps = sorted(min(row["end_ns"], end_ns) for row in samples
                    if row.get("clock_mhz") is not None and row["end_ns"] > first_token_ns
                    and row["start_ns"] < end_ns)
    edges = (first_token_ns, *stamps, end_ns)
    return sum((later - earlier) // STRETCH_NS for earlier, later in zip(edges, edges[1:]))


def longest_over_limit_s(times, cores, kind=None):
    """N1-5: the longest run of consecutive over-limit samples, in seconds by the samples' own stamps."""
    if not times or len(times) != len(cores) or any(later < earlier for earlier, later in zip(times, times[1:])):
        raise pc.EvidenceFailure("quiet_load", kind, pc.LOAD_SOURCE, field="cpu_busy_t_s")
    longest, start = 0.0, None
    for stamp, busy in zip(times, cores):
        if busy > r1.CPU_BUSY_CORES_LIMIT:
            start = stamp if start is None else start
            longest = max(longest, stamp - start)
        else:
            start = None
    return longest


def _load_samples(raw, kind):
    """The journal fields as ``_check_load`` reads them: parsed, conformed to ``LOAD_JOURNAL``, projected."""
    load = pc._object_from_bytes(raw, kind, pc.LOAD_SOURCE, "quiet_load")

    def refuse(field):
        raise pc.EvidenceFailure("quiet_load", kind, pc.LOAD_SOURCE, field=field)

    pc._conform(load, pc.LOAD_JOURNAL, refuse)
    fields = r1.contract.LoadJournal.fields(SimpleNamespace(**load))
    return list(fields["cpu_busy_t_s"]), list(fields["cpu_busy_cores"])


def _decline_rows(receipt, data, episode):
    from joulewise.align.apple import r1_runtime

    def handed(samples, turn):
        raise _Handed(tuple(samples), turn)

    def require(condition, reason, source, **detail):
        if not condition:
            raise pc.EvidenceFailure(reason, STEP, source, **detail)

    original = r1_runtime.t_decline
    r1_runtime.t_decline = handed
    try:
        pc._recompute_decline(receipt, data, episode, require)
    except _Handed as rows:
        return rows.samples, rows.turn
    finally:
        r1_runtime.t_decline = original
    raise pc.EvidenceFailure("step_decline", STEP, pc.STEP_PM_SOURCES[1])


def _bound(kind, read, source=pc.MANIFEST_NAME):
    """Run one read of ``kind``'s records; an error that is not the evaluator's typed refusal names the member."""
    try:
        return read()
    except pc.EvidenceFailure:
        raise
    except Exception as error:
        raise pc.EvidenceFailure("evidence_unverifiable", kind, source, field=type(error).__name__) from error


def _member(output, runtime_config, kind):
    member = pc._archived_member(output, runtime_config, kind)
    if kind == "idle":
        return member, None, {pc.LOAD_SOURCE: member.read(pc.LOAD_SOURCE, pc.LOAD_SOURCE)}
    receipt = pc._object_from_bytes(member.read(pc.RECEIPT_NAME, pc.RECEIPT_NAME), kind, pc.RECEIPT_NAME,
                                    "saved_receipt")
    return (member, receipt, *pc._bound_member_files(member, receipt)[1:])


def measure(output, runtime_config):
    """Read the archived run and return the three counts. Raises on any missing or unbound input."""
    config = Path(runtime_config)
    _bound("attempt", lambda: pc.read_regular(config.parent, config.name), "runtime_config")
    read = {kind: _bound(kind, lambda kind=kind: _member(output, config, kind))
            for kind in (*GATED, *pc.QUIET_MEMBERS, "idle")}

    gated = {}
    for kind in GATED:
        _, receipt, data = read[kind]
        episode = _bound(kind, lambda: pc._episode_from_bound_trace(data), "power_trace.csv")
        gated[kind] = {"rows": _bound(kind, lambda: trace_rows(data["power_trace.csv"]), "power_trace.csv"),
                       "power_unavailable": carries_power_unavailable(receipt, episode, kind)}
    _, receipt, data = read[STEP]
    samples, turn = _bound(STEP, lambda: _decline_rows(receipt, data, pc._episode_from_bound_trace(data)),
                           pc.STEP_PM_SOURCES[1])
    stretches = stretches_without_clock_row(samples, turn.first_token_ns, turn.end_ns)
    longest = max(_bound(kind, lambda kind=kind: longest_over_limit_s(
        *_load_samples(read[kind][2][pc.LOAD_SOURCE], kind), kind), pc.LOAD_SOURCE) for kind in JUDGED_LOADS)
    for kind, (member, _, _) in read.items():
        _bound(kind, member.verify_reads)
    return findings(gated, stretches, longest)


def findings(gated, stretches, longest):
    """The three findings, each with its pass word. ``longest`` is shown in whole seconds, rounded down."""
    return {
        "N1-3": {**gated, "pass": all(row["rows"] > 0 and not row["power_unavailable"] for row in gated.values())},
        "N1-4": {"stretches": stretches, "pass": stretches == 0},
        "N1-5": {"longest_run_s": math.floor(longest), "limit_s": r1.CPU_BUSY_SUSTAINED_S,
                 "pass": longest < r1.CPU_BUSY_SUSTAINED_S},
    }


def _word(value):
    return "yes" if value else "no"


def render(counts):
    n13, n14, n15 = counts["N1-3"], counts["N1-4"], counts["N1-5"]
    members = " ".join(f"{kind} rows={n13[kind]['rows']} power_unavailable={_word(n13[kind]['power_unavailable'])}"
                       for kind in GATED)
    return [f"N1-3 {members} pass={_word(n13['pass'])}",
            f"N1-4 step-d decode ten_second_stretches_without_clock_row={n14['stretches']} pass={_word(n14['pass'])}",
            f"N1-5 longest_over_limit_cpu_run_s={n15['longest_run_s']} cpu_busy_sustained_s={n15['limit_s']} "
            f"pass={_word(n15['pass'])}"]


def _unreadable(error):
    """Name the refused input without any value: the evaluator's typed fields, or the error's type."""
    if isinstance(error, pc.EvidenceFailure):
        return {"reason": error.reason, "role": error.role, "source": error.source, "field": error.field}
    return {"reason": "unreadable", "role": None, "source": None, "field": type(error).__name__}


def main(argv=None):
    parser = argparse.ArgumentParser(description="RL-247 §2 Part C notice counts N1-3, N1-4, N1-5 (read-only).")
    parser.add_argument("--output", type=Path, required=True, help="the archived run's part-c directory")
    parser.add_argument("--runtime-config", type=Path, required=True, help="the run's R1 runtime config")
    parser.add_argument("--json", action="store_true", help="print the same fields as one JSON object")
    args = parser.parse_args(argv)
    try:
        counts = measure(args.output, args.runtime_config)
    except Exception as error:  # a missing or unbound input is never a pass, and prints no value
        finding = _unreadable(error)
        if args.json:
            print(json.dumps({"unreadable": finding}, sort_keys=True))
        else:
            print("UNREADABLE " + " ".join(f"{key}={value}" for key, value in finding.items()))
        return 2
    if args.json:
        print(json.dumps(counts, sort_keys=True))
    else:
        print("\n".join(render(counts)))
    return 0 if all(counts[name]["pass"] for name in ("N1-3", "N1-4", "N1-5")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
