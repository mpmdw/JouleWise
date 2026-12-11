#!/usr/bin/env python3
"""Weekly pipeline-time report (RL-127 term 9), each Monday.

    pipeline_time_report.py [--days 7] [--end ISO] [--out PATH | --no-write]

Summarises the timing ledger, CI run durations (`gh run list`), merged-PR
cycle times (`gh pr list`) and MBP utilisation estimated from origin/main
RUN_STATE item stamps, against the RL-127 budgets. Writes Markdown to
docs/run_reports/<end date>-pipeline-time.md (or --out) and prints a short
summary. Reads structure only: no measurement, custody or result file.

Weekly lawful-arm metrics use public Check timing. A numbered RUN_STATE
Check item can carry an exact ``check-timing`` fence with a one-row CSV.
For historical replay, --check-boundaries accepts a public timing fixture
(tests/fixtures/pipeline_time_*.csv) with
the same columns: check_item,armed_at,closed_at[,approximate,pin,priority,
completed,lawful_at,band_wait_s]. Times are ISO 8601 with offsets, flags are
true/false, and optional blanks are unknown. Band wait is the recorded time
when the pin's launch band alone prevented arming.
Use --complete-check-replay only when that fixture covers the full report
window. Embedded rows and other CSV replays report observed timing separately.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from joulewise.pipeline_time import alarms, ledger, report, runstate, sources  # noqa: E402
from scripts import run_state_items  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def gh_json(runner, argv):
    rc, out, _ = runner(argv, timeout=120)
    if rc != 0:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def public_checks(text: str) -> list[report.CheckBoundary] | None:
    lines = text.splitlines()
    checks = {}
    item = None
    for entry in run_state_items._scan(text):
        if entry.kind == "heading":
            heading = run_state_items.HEADING.match(entry.text)
            item = heading[1] + heading[2]
        if entry.text != "```check-timing" or item is None:
            continue
        stop = next((i for i in range(entry.number, len(lines)) if re.fullmatch(r"[ \t]*`{3,}[ \t]*", lines[i])), None)
        if stop is None or lines[stop] != "```":
            raise ValueError(f"unclosed check-timing block in item {item}")
        rows = report.read_check_boundaries("\n".join(lines[entry.number:stop]))
        if len(rows) != 1 or rows[0].item != item or item in checks:
            raise ValueError(f"check-timing block must give one row for item {item}")
        checks[item] = rows[0]
    return list(checks.values()) if checks else None


def replay_checks(filename) -> list[report.CheckBoundary]:
    path = Path(os.path.abspath(filename))
    fixtures = REPO / "tests" / "fixtures"
    if (path.parent != fixtures or not re.fullmatch(r"pipeline_time_[a-zA-Z0-9_-]+\.csv", path.name)
            or fixtures.resolve() != fixtures or path.is_symlink()):
        raise ValueError("--check-boundaries must name a public timing fixture under tests/fixtures")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb", buffering=0) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("--check-boundaries must name a regular public timing fixture")
        header = stream.readline(4096)
        if not header.endswith(b"\n"):
            raise ValueError("invalid Check boundary header")
        report.check_boundary_columns(next(csv.reader([header.decode("utf-8")])))
        return report.read_check_boundaries((header + stream.read()).decode("utf-8"))


def gather(args, runner=alarms.default_runner) -> report.Inputs:
    end = runstate.parse_time(args.end) if args.end else time.time()
    if end is None:
        raise SystemExit("--end must be ISO 8601 with an offset")
    start = end - args.days * 86400
    if not start < end or not math.isfinite(start):
        raise SystemExit("--days must define a positive, finite report window")
    check_path = getattr(args, "check_boundaries", None)
    complete = getattr(args, "complete_check_replay", False)
    if complete and not check_path:
        raise ValueError("--complete-check-replay requires --check-boundaries")
    checks = replay_checks(check_path) if check_path else None
    text = None
    if args.run_state:
        text = Path(args.run_state).read_text()
    else:
        runner(sources.fetch_argv(REPO), timeout=120)  # F1: private ref only; a failure reads the last copy
        rc, out, _ = runner(["git", "-C", str(REPO), "show", f"{sources.PRIVATE_REF}:RUN_STATE.md"], timeout=60)
        text = out if rc == 0 else None
    runs = gh_json(runner, ["gh", "run", "list", "--repo", args.repo, "--limit", str(args.run_limit), "--json",
                            "databaseId,workflowName,event,headBranch,headSha,status,conclusion,createdAt,"
                            "startedAt,updatedAt,attempt"])
    prs = gh_json(runner, ["gh", "pr", "list", "--repo", args.repo, "--state", "merged", "--limit", "300",
                           "--json", "number,createdAt,mergedAt,title"])
    state_only = {}
    for run in runs or []:
        if run.get("workflowName") == "ci" and run.get("event") == "push" and run.get("headSha"):
            state_only.setdefault(run["headSha"], sources.state_only_commit(REPO, run["headSha"], runner))
    if check_path is None:
        checks = public_checks(text or "")
    return report.Inputs(start=start, end=end, ledger_rows=ledger.read_ledger(args.ledger), ci_runs=runs, prs=prs,
                         run_state=runstate.read(text) if text else None, state_only=state_only, checks=checks,
                         checks_complete=complete)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=float, default=7)
    parser.add_argument("--end", help="window end, ISO 8601 with offset (default now)")
    parser.add_argument("--repo", default="mpmdw/JouleWise")
    parser.add_argument("--ledger", help="ledger path (default /Volumes/JW-EXT/ledger/timing.jsonl)")
    parser.add_argument("--run-state", help="read this RUN_STATE file instead of origin/main")
    parser.add_argument("--check-boundaries", help="public timing-only Check CSV for a historical replay")
    parser.add_argument("--complete-check-replay", action="store_true", help="the supplied Check CSV covers the whole report window")
    parser.add_argument("--run-limit", type=int, default=1000)
    parser.add_argument("--out")
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        inputs = gather(args)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    markdown, summary = report.build(inputs)
    if not args.no_write:
        out = Path(args.out) if args.out else REPO / "docs/run_reports" / (
            time.strftime("%Y-%m-%d", time.localtime(inputs.end)) + "-pipeline-time.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown)
        summary.append(f"written: {out}")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
