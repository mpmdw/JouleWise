"""Weekly pipeline-time report (RL-127 term 9).

Inputs: the timing ledger, CI run metadata (`gh run list`), merged PRs
(`gh pr list`) and RUN_STATE item stamps. Output: Markdown plus a short
summary. `build` is pure; the script gathers the inputs.

MBP utilisation is estimated from item stamps, not from a utilisation log:
- session time: each arm item's `t0` (an ARMED heading or a pointer `armed`
  key) to the first later CLOSED/REFUSED item or re-arm (else its latest end,
  else now). An arm refused at t0 but noticed late counts as session time until
  the refusal item, which is how the MBP was actually held;
- other MBP work: each magistrate-owned unarmed pointer from its item stamp to
  the next item's stamp, capped by its deadline and at 12 h;
- idle: the rest of the window.
"""
from __future__ import annotations

from dataclasses import dataclass
import csv
import io
import math
import re
import statistics
import time

from joulewise.pipeline_time import budgets, ledger, runstate

WORK_CAP_S = 12 * 3600


@dataclass
class Inputs:
    start: float
    end: float
    ledger_rows: list
    ci_runs: list | None
    prs: list | None
    run_state: runstate.RunState | None
    state_only: dict  # head sha -> bool
    checks: list[CheckBoundary] | None = None
    checks_complete: bool = False


@dataclass(frozen=True)
class CheckBoundary:
    item: str
    armed: float
    closed: float
    approximate: bool = False
    pin: str | None = None
    priority: bool | None = None
    completed: bool | None = None
    lawful_at: float | None = None
    band_wait_s: float | None = None


CHECK_COLUMNS = ("check_item", "armed_at", "closed_at", "approximate", "pin", "priority", "completed",
                 "lawful_at", "band_wait_s")


def check_boundary_columns(fieldnames):
    if (not fieldnames or tuple(fieldnames[:3]) != CHECK_COLUMNS[:3]
            or len(set(fieldnames)) != len(fieldnames) or not set(fieldnames) <= set(CHECK_COLUMNS)):
        raise ValueError("invalid Check boundary columns")


def read_check_boundaries(text: str) -> list[CheckBoundary]:
    """Read a public timing-only CSV. Blank optional cells are unknown."""
    reader = csv.DictReader(io.StringIO(text))
    check_boundary_columns(reader.fieldnames)
    checks = {}

    def flag(value):
        return {"true": True, "false": False, "": None}[value]

    for row in reader:
        try:
            item = row["check_item"]
            armed = runstate.parse_time(row["armed_at"])
            closed = runstate.parse_time(row["closed_at"])
            lawful_text = row.get("lawful_at", "")
            lawful = runstate.parse_time(lawful_text)
            wait_text = row.get("band_wait_s", "")
            wait = float(wait_text) if wait_text else None
            pin = row.get("pin", "") or None
            if (None in row or None in row.values() or not re.fullmatch(r"[1-9]\d*[a-z]?", item)
                    or item in checks or armed is None or closed is None or armed >= closed
                    or (pin is not None and not re.fullmatch(r"[a-zA-Z0-9._-]+", pin))
                    or (lawful_text and (lawful is None or lawful > armed))
                    or (wait is not None and (not math.isfinite(wait) or wait < 0))):
                raise ValueError
            checks[item] = CheckBoundary(item, armed, closed, bool(flag(row.get("approximate", ""))), pin,
                                         flag(row.get("priority", "")), flag(row.get("completed", "")), lawful, wait)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid Check boundary on CSV line {reader.line_num}") from exc
    return list(checks.values())


def _h(seconds: float) -> str:
    return f"{seconds / 3600:.2f}"


def _m(seconds: float) -> str:
    return f"{seconds / 60:.1f}"


def _day(epoch: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(epoch))


def merge_intervals(intervals):
    merged = []
    for lo, hi in sorted(i for i in intervals if i[1] > i[0]):
        if merged and lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return merged


def clip(intervals, start, end):
    return [(max(lo, start), min(hi, end)) for lo, hi in intervals if hi > start and lo < end]


def total(intervals) -> float:
    return sum(hi - lo for lo, hi in merge_intervals(intervals))


def check_metrics(checks: list[CheckBoundary], start: float, end: float):
    """Occupancy is clipped; completions use close time, arm metrics use arm time."""
    occupancy = total(clip([(check.armed, check.closed) for check in checks], start, end))
    closes = [check for check in checks if start <= check.closed < end]
    arms = [check for check in checks if start <= check.armed < end]
    priority_count = sum(check.priority is True and check.completed is True for check in closes)
    unknown_completions = sum(check.priority is not False and check.completed is not False
                              and (check.priority is None or check.completed is None) for check in closes)
    delays = [check.armed - check.lawful_at for check in arms if check.lawful_at is not None]
    band_wait = {}
    for pin in sorted({check.pin for check in arms if check.pin is not None}):
        on_pin = [check.band_wait_s for check in arms if check.pin == pin]
        known = [seconds for seconds in on_pin if seconds is not None]
        band_wait[pin] = (sum(known) if known else None, len(on_pin) - len(known))
    return occupancy, priority_count, unknown_completions, delays, arms, band_wait


def _check_report(checks: list[CheckBoundary], start: float, end: float, *, complete: bool):
    occupancy, completed, unknown, delays, arms, band_wait = check_metrics(checks, start, end)
    approx = [check.item for check in checks if check.approximate and check.closed > start and check.armed < end]
    priority = str(completed) if not unknown else f"{completed} confirmed, {unknown} UNKNOWN"
    median, p90, worst = _stats(delays)
    lines = ["## Public Check timing", ""]
    if not complete:
        lines += ["Partial Check coverage. These figures describe the observed rows. Weekly totals are UNKNOWN.", ""]
    lines += [f"Observed armed occupancy from {len(checks)} Check boundaries, clipped to the report window: {_h(occupancy)} h.",
             f"Priority sessions completed{' in observed rows' if not complete else ''}: {priority}.",
             f"Could-lawfully-arm to armed: {len(delays)}/{len(arms)} starts timed "
             f"(median {median}, p90 {p90}, max {worst} min); {len(arms) - len(delays)} UNKNOWN.", ""]
    if approx:
        lines += ["Approximate starts: Check items " + ", ".join(approx) + ".", ""]
    lines += ["| Pin | Known band-wait h | Arms with unknown band wait |", "|---|---|---|"]
    for pin, (seconds, missing) in band_wait.items():
        lines.append(f"| {pin} | {_h(seconds) if seconds is not None else 'UNKNOWN'} | {missing} |")
    if count := sum(check.pin is None for check in arms):
        lines.append(f"| UNKNOWN | UNKNOWN | {count} |")
    lines.append("")
    if complete:
        summary = f"public Checks: {_h(occupancy)} h armed, {priority} priority sessions completed"
    else:
        summary = f"public Checks: {_h(occupancy)} h observed armed, {priority} priority completions in partial coverage"
    return lines, summary


def mbp_intervals(rs: runstate.RunState, now: float):
    """(session intervals, other-work intervals, gaps [(close item, next arm item or None, gap_s, code_changed)])."""
    ordered = rs.ordered()
    sessions, work, gaps = [], [], []
    arm_keys = {item.key for item in rs.arm_items()}
    for index, item in enumerate(ordered):
        later = ordered[index + 1:]
        if item.key in arm_keys:
            fields = runstate.arm_fields(item)
            t0 = fields["t0"] or item.stamp
            if t0 is None:
                continue
            # A session ends at its close or refusal item, or at the next arm (a re-arm ends the last one).
            ender = next((o for o in later if o.stamp and (o.classes & {"closed", "refused"} or o.key in arm_keys)), None)
            end = ender.stamp if ender else min(fields["latest_end"] or now, now)
            sessions.append((t0, max(t0, end)))
        elif item.pointer and item.pointer.get("owner", "").strip().lower() == "magistrate" and item.stamp:
            nxt = next((o.stamp for o in later if o.stamp and o.stamp > item.stamp), None)
            cap = min(item.stamp + WORK_CAP_S, item.pointer_times.get("deadline") or item.stamp + WORK_CAP_S, now)
            end = min(nxt, cap) if nxt else cap
            work.append((item.stamp, max(item.stamp, end)))
    ends = [i for i in ordered if i.classes & {"closed", "refused"} and i.stamp]
    previous_end = None
    for end_item in ends:
        if previous_end is not None and not any(previous_end.key < k < end_item.key for k in arm_keys):
            continue  # a second close item for the same session
        previous_end = end_item
        nxt = next((o for o in ordered if o.key > end_item.key and o.key in arm_keys and o.stamp), None)
        until = nxt.stamp if nxt else now
        between = [o for o in ordered if end_item.key < o.key and (nxt is None or o.key < nxt.key)]
        gaps.append((end_item, nxt, max(0.0, until - end_item.stamp), runstate.code_changed(between)))
    return sessions, work, gaps


def ci_duration(run: dict) -> float | None:
    start = runstate.parse_time(run.get("startedAt") or run.get("createdAt"))
    end = runstate.parse_time(run.get("updatedAt"))
    if start is None or end is None or end < start:
        return None
    return end - start


def _stats(values):
    if not values:
        return "-", "-", "-"
    ordered = sorted(values)
    p90 = ordered[min(len(ordered) - 1, int(round(0.9 * (len(ordered) - 1))))]
    return _m(statistics.median(ordered)), _m(p90), _m(ordered[-1])


def build(inp: Inputs) -> tuple[str, list[str]]:
    lines, summary, sinks = [], [], []
    window = inp.end - inp.start
    lines += [f"# Pipeline time report, {time.strftime('%Y-%m-%d', time.localtime(inp.start))} to "
              f"{time.strftime('%Y-%m-%d', time.localtime(inp.end))}", "",
              f"Generated by `scripts/pipeline_time_report.py` at {_day(time.time())} (RL-127 term 9). "
              f"Window {_day(inp.start)} to {_day(inp.end)} ({_h(window)} h). "
              "Budgets are RL-127 term 6; an overrun is more than 1.5 x the budget. "
              "Structure only: no measurement, custody or result file is read.", ""]

    # Ledger
    _open_rows, ended = ledger.pair_entries(inp.ledger_rows)
    in_window = [r for r in ended if r.get("end_epoch_s") and inp.start <= float(r["end_epoch_s"]) <= inp.end]
    open_rows = [r for r in _open_rows if r.get("start_epoch_s") and float(r["start_epoch_s"]) <= inp.end]
    lines += ["## Timing ledger", ""]
    if not in_window and not open_rows:
        lines += ["No ledger rows in the window. Long jobs are not yet running under "
                  "`scripts/timing_ledger.py run`; RL-127 term 7 requires it.", ""]
        summary.append("ledger: no rows in window")
    else:
        by_stage = {}
        for row in in_window:
            by_stage.setdefault(row.get("stage") or "?", []).append(row)
        lines += ["| Stage | Runs | Hours | Median min | Worst min | Budget min | Over 1.5x |", "|---|---|---|---|---|---|---|"]
        for stage, rows in sorted(by_stage.items(), key=lambda kv: -sum(float(r["wall_s"]) for r in kv[1])):
            walls = [float(r["wall_s"]) for r in rows]
            budget = rows[0].get("budget_s")
            over = [r for r in rows if r.get("budget_s") and float(r["wall_s"]) > budgets.ALARM_FACTOR * float(r["budget_s"])]
            lines.append(f"| {stage} | {len(rows)} | {_h(sum(walls))} | {_m(statistics.median(walls))} | "
                         f"{_m(max(walls))} | {_m(float(budget)) if budget else '-'} | {len(over)} |")
            sinks.append((sum(walls), f"ledger stage `{stage}`: {len(rows)} runs"))
        lines.append("")
        overruns = [r for r in in_window if r.get("budget_s") and float(r["wall_s"]) > budgets.ALARM_FACTOR * float(r["budget_s"])]
        if overruns:
            lines += ["Overruns (profile before retry, RL-127 term 6):", ""]
            for row in sorted(overruns, key=lambda r: -float(r["wall_s"])):
                label = row.get("stage") + (f"/{row['phase']}" if row.get("phase") else "")
                lines.append(f"- `{label}` run `{row['run_id']}` on {row.get('host')}: {_m(float(row['wall_s']))} min, "
                             f"{float(row['wall_s']) / float(row['budget_s']):.1f}x budget, exit {row.get('exit')}, "
                             f"cpu {row.get('cpu_s', '-')} s")
            lines.append("")
        if open_rows:
            lines.append(f"Open at the window end: {len(open_rows)} row(s) without an end marker.")
            lines.append("")
        summary.append(f"ledger: {len(in_window)} finished rows, {len(overruns)} overruns")

    # CI
    lines += ["## CI", ""]
    if inp.ci_runs is None:
        lines += ["CI run list unavailable (`gh run list` failed).", ""]
        summary.append("CI: unavailable")
    else:
        runs = [r for r in inp.ci_runs if (runstate.parse_time(r.get("createdAt")) or 0) >= inp.start
                and (runstate.parse_time(r.get("createdAt")) or 0) <= inp.end and r.get("status") == "completed"]
        groups = {}
        for run in runs:
            duration = ci_duration(run)
            if duration is None:
                continue
            groups.setdefault((run.get("workflowName"), run.get("event")), []).append((run, duration))
        lines += ["| Workflow | Event | Runs | Median min | p90 min | Worst min | Run-hours | Over 45 min | Cancelled run-hours | Re-runs |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for (workflow, event), rows in sorted(groups.items(), key=lambda kv: -sum(d for _, d in kv[1])):
            durations = [d for _, d in rows]
            med, p90, worst = _stats(durations)
            over = sum(1 for d in durations if d > budgets.ALARM_FACTOR * budgets.BUDGETS_S["pr-ci"])
            cancelled = sum(d for r, d in rows if r.get("conclusion") == "cancelled")
            reruns = sum(1 for r, _ in rows if int(r.get("attempt") or 1) > 1)
            lines.append(f"| {workflow} | {event} | {len(rows)} | {med} | {p90} | {worst} | {_h(sum(durations))} | "
                         f"{over} | {_h(cancelled)} | {reruns} |")
            if workflow == "ci":
                sinks.append((sum(durations), f"CI `{workflow}` on {event}: {len(rows)} runs, {over} over 45 min"))
        lines.append("")
        push = [(r, d) for r, d in groups.get(("ci", "push"), [])]
        if push:
            state_only = [(r, d) for r, d in push if inp.state_only.get(r.get("headSha"))]
            slow = [d for _, d in state_only if d > budgets.ALARM_FACTOR * budgets.BUDGETS_S["state-only-ci"]]
            lines += [f"State-only pushes to main: {len(state_only)} of {len(push)} `ci` push runs "
                      f"({_h(sum(d for _, d in state_only))} run-hours); {len(slow)} took more than 1.5 x 5 min.", ""]
        ci_runs = groups.get(("ci", "pull_request"), [])
        summary.append(f"CI: {len(runs)} completed runs; ci/pull_request median "
                       f"{_stats([d for _, d in ci_runs])[0]} min")

    # PRs
    lines += ["## PR cycle", ""]
    if inp.prs is None:
        lines += ["Merged PR list unavailable.", ""]
    else:
        cycles = []
        for pr in inp.prs:
            merged = runstate.parse_time(pr.get("mergedAt"))
            opened = runstate.parse_time(pr.get("createdAt"))
            if merged and opened and inp.start <= merged <= inp.end:
                cycles.append((merged - opened, pr))
        if cycles:
            values = [c for c, _ in cycles]
            worst = max(cycles, key=lambda c: c[0])
            lines += [f"{len(cycles)} PRs merged; open-to-merge median {_h(statistics.median(values))} h, "
                      f"worst {_h(worst[0])} h (#{worst[1].get('number')}).", ""]
            summary.append(f"PRs: {len(cycles)} merged, median open-to-merge {_h(statistics.median(values))} h")
        else:
            lines += ["No PRs merged in the window.", ""]

    # MBP
    lines += ["## MBP utilisation (estimated from RUN_STATE item stamps)", ""]
    full_checks = inp.checks is not None and inp.checks_complete
    if inp.run_state is None and not full_checks:
        lines += ["RUN_STATE unavailable.", ""]
    else:
        sessions, work, gaps = mbp_intervals(inp.run_state, inp.end) if inp.run_state else ([], [], [])
        if full_checks:
            sessions = [(check.armed, check.closed) for check in inp.checks]
        session_s = total(clip(sessions, inp.start, inp.end))
        busy_s = total(clip(sessions + work, inp.start, inp.end))
        work_s = busy_s - session_s
        idle_s = max(0.0, window - busy_s)
        arm_label = "Armed session (public Check timing)" if full_checks else "Armed session (to its close or refusal item)"
        lines += ["| Share | Hours | Percent |", "|---|---|---|",
                  f"| {arm_label} | {_h(session_s)} | {100 * session_s / window:.0f}% |",
                  f"| Other magistrate work (smoke, Part A, dry runs) | {_h(work_s)} | {100 * work_s / window:.0f}% |",
                  f"| Idle or waiting | {_h(idle_s)} | {100 * idle_s / window:.0f}% |", ""]
        sinks.append((idle_s, "MBP idle or waiting"))
        summary.append(f"MBP: session {100 * session_s / window:.0f}%, other work {100 * work_s / window:.0f}%, "
                       f"idle {100 * idle_s / window:.0f}%")
        window_gaps = [g for g in gaps if inp.start <= g[0].stamp <= inp.end]
        if window_gaps:
            lines += ["Session close to next launch:", "",
                      "| Ended by item | Next arm item | Gap h | Budget h | Over 1.5x |", "|---|---|---|---|---|"]
            for end_item, nxt, gap, changed in window_gaps:
                budget = budgets.BUDGETS_S["session-gap-code" if changed else "session-gap"]
                over = gap > budgets.ALARM_FACTOR * budget
                lines.append(f"| {end_item.label} | {nxt.label if nxt else '(none yet)'} | {_h(gap)} | "
                             f"{_h(budget)} | {'yes' if over else 'no'} |")
                if over:
                    sinks.append((gap - budget, f"session gap after item {end_item.label} (excess over budget)"))
            lines.append("")

    if inp.checks is None:
        lines += ["## Public Check timing", "",
                  "Priority completions, arm delay and band wait are UNKNOWN without public Check timing rows.", ""]
    else:
        check_lines, check_summary = _check_report(inp.checks, inp.start, inp.end, complete=full_checks)
        lines += check_lines
        summary.append(check_summary)

    # Top sinks
    lines += ["## Top five sinks", ""]
    for hours_s, label in sorted(sinks, key=lambda s: -s[0])[:5]:
        lines.append(f"1. {label}: {_h(hours_s)} h")
    if not sinks:
        lines.append("Nothing measured.")
    lines += ["", "Class (c) items (frozen or pinned code) go to the research lead with the measured saving (RL-127 term 11).", ""]
    top = sorted(sinks, key=lambda s: -s[0])[:3]
    summary.append("top sinks: " + "; ".join(f"{label} {_h(h)} h" for h, label in top) if top else "top sinks: none")
    return "\n".join(lines), summary
