#!/usr/bin/env python3
"""Verify the RL-245 ordering proof from GitHub main activity and OOS receipts."""
from __future__ import annotations

import argparse
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import bytes_oos_common as oos
from scripts.bytes_oos_predict import validate_kv_gap

MAIN_REF = "refs/heads/main"
RELEASE_RECORD = Path("docs/bytes_oos/release-record.json")
CUT_OFF_EPOCH = int(datetime.fromisoformat(oos.CUTOFF).timestamp())
ACTIVITY_TYPES = frozenset(("push", "pr_merge", "merge_queue_merge", "force_push", "branch_creation"))
RULING_EPOCH = int(datetime.fromisoformat("2026-12-04T00:00:00-08:00").timestamp())


def epoch(timestamp):
    dt = datetime.fromisoformat(timestamp)
    oos.require(dt.tzinfo is not None and dt.microsecond == 0, "invalid_activity_time")
    return int(dt.timestamp())


def git_lookup(repo, path):
    @lru_cache(maxsize=None)
    def lookup(commit):
        oos.hex_digest(commit, 40)
        present = subprocess.run(["git", "-C", str(repo), "cat-file", "-t", commit],
                                 capture_output=True, check=False)
        oos.require(present.returncode == 0 and present.stdout == b"commit\n", "ordering_commit_unavailable")
        proc = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}"],
                              capture_output=True, check=False)
        return oos.sha(proc.stdout) if proc.returncode == 0 else None
    return lookup


def activity_rows(activity):
    if activity and isinstance(activity[0], list):
        activity = [row for page in activity for row in page]
    return sorted((row for row in reversed(activity) if row["ref"] == MAIN_REF
                   and row["activity_type"] in ACTIVITY_TYPES), key=lambda r: epoch(r["timestamp"]))


def first_on_main(activity, expected, lookup, *, through, main_head=None):
    expected = oos.hex_digest(expected)
    rows = [r for r in activity_rows(activity) if epoch(r["timestamp"]) <= through]
    # Traverse backward from the witnessed main tip for the contiguous history
    # of the artifact. Validate transitions until its introduction is found.
    oos.require(bool(rows) and (main_head is None or rows[-1]["after"] == main_head), "activity_tip_mismatch")
    newest = rows[-1]["after"]
    oos.require(lookup(newest) == expected, "main_artifact_missing_or_changed")
    introduced = None
    for row in reversed(rows):
        after, before = row["after"], row["before"]
        oos.require(after == newest, "main_activity_gap")
        old = lookup(before) if before and before != "0" * 40 else None
        instant = epoch(row["timestamp"])
        if introduced is None and old != expected:
            oos.require(old is None, "main_artifact_changed")
            introduced = {"main_commit": oos.hex_digest(after, 40), "main_activity_epoch_s": instant}
        elif introduced is not None:
            oos.require(old is None, "main_artifact_missing_or_changed")
        newest = before
        if introduced is not None and instant <= RULING_EPOCH:
            break
    oos.require(introduced is not None, "main_introduction_not_witnessed")
    return introduced


def paper_cutoff(activity, lookup, *, now):
    oos.require(now > CUT_OFF_EPOCH, "inclusion_cutoff_pending")
    rows = [row for row in activity_rows(activity) if epoch(row["timestamp"]) <= CUT_OFF_EPOCH]
    oos.require(bool(rows), "cutoff_main_activity_missing")
    rows_after = [row for row in activity_rows(activity) if epoch(row["timestamp"]) > CUT_OFF_EPOCH]
    tip = rows[-1]["after"]
    if rows_after:
        oos.require(rows_after[0]["before"] == tip, "main_activity_gap")
    current = lookup(tip)
    for row in rows_after:
        oos.require(row["before"] == tip, "main_activity_gap")
        later = lookup(row["after"])
        oos.require(current is None or later == current, "main_artifact_missing_or_changed")
        tip, current = row["after"], later
    selected = rows[-1]["after"]
    return {"main_at_cutoff": oos.hex_digest(selected, 40), "cutoff_epoch_s": CUT_OFF_EPOCH,
            "release_record_sha256": lookup(selected), "include": lookup(selected) is not None}


def check_order(main, captures, expected, lookup, kv_gap):
    validate_kv_gap(kv_gap)
    oos.require(bool(captures), "capture_receipts_missing")
    ordered = sorted(captures, key=lambda row: row["t0_epoch_s"])
    oos.require(ordered[0]["kind"] == "smoke", "first_capture_not_smoke")
    gap = ordered[0]["t0_epoch_s"] - main["main_activity_epoch_s"]
    oos.require(gap >= 3600, "capture_margin")
    sessions = []
    for row in ordered:
        oos.require(lookup(row["measurement_commit"]) == expected, "measurement_commit_predictions")
        sessions.append({k: row[k] for k in ("session_id", "pack_id", "kind", "t0_epoch_s", "measurement_commit")})
    return {**main, "first_smoke_t0_epoch_s": ordered[0]["t0_epoch_s"], "lead_seconds": gap,
            "kv_capture_free": True, "sessions": sessions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--activity", required=True, type=Path)
    parser.add_argument("--through", required=True, type=epoch, help="ISO 8601 instant")
    parser.add_argument("--main-head")
    parser.add_argument("--sha256")
    parser.add_argument("command", choices=("commitment", "release", "cutoff"))
    args = parser.parse_args()
    try:
        activity = oos.read_json(args.activity)
        path = oos.PREDICTIONS if args.command == "commitment" else RELEASE_RECORD
        lookup = git_lookup(args.repo, path)
        result = (paper_cutoff(activity, lookup, now=args.through) if args.command == "cutoff"
                  else first_on_main(activity, args.sha256, lookup, through=args.through, main_head=args.main_head))
    except oos.Refused as exc:
        print(str(exc), file=sys.stderr)
        return 1
    sys.stdout.buffer.write(oos.json_bytes(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
