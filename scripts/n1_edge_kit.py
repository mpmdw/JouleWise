#!/usr/bin/env python3
"""Generate the smoke and four RL-238 cadence kits from a merged harness pin."""

from __future__ import annotations

import argparse
from datetime import date, datetime, time
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from joulewise.cadence import kit, legs, n1_edge as n1, queue


def frozen_paths(commit):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args])

    head = git("rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
    tree = git(
        "ls-tree", "-rz", head, "joulewise", "scripts",
        "docs/registrations/n1_edge_v1.schema.json", "docs/registrations/n1_edge_v1.schema.draft.json",
    )
    paths = {}
    # Python imports below the runtime package are lazy in several adapters.
    # Pin all tracked Python sources there and the executable scripts.
    for entry in tree.decode().split("\0"):
        if not entry:
            continue
        header, path = entry.split("\t", 1)
        if path.endswith((".py", ".sh")) or path.startswith("docs/registrations/n1_edge_v1.schema."):
            _, kind, oid = header.split()
            if kind != "blob":
                raise ValueError(f"N1 execution source is not a file: {path}")
            paths[path] = n1.digest(git("cat-file", "blob", oid))
    for path in ("scripts/n1_leg_runtime.py", "scripts/cadence_legs_runner.py", "joulewise/cadence/n1_edge.py"):
        if path not in paths:
            raise ValueError(f"N1 pin does not contain {path}")
    return {"commit": head, "paths": paths}


def write_by_hash(directory, prefix, doc):
    raw = n1.encode(doc)
    sha = n1.digest(raw)
    path = directory / f"{prefix}-{sha}.json"
    try:
        with path.open("xb") as handle:
            handle.write(raw)
    except FileExistsError:
        if path.read_bytes() != raw:
            raise ValueError(f"existing content does not match {path.name}")
    return {"path": path.name, "sha256": sha}


def generate(*, output, frozen, inputs_sha256, seed, dates, expires_at):
    windows = [legs.parse_window(n1.BATCH_WINDOW)]
    soak_windows = [legs.parse_window(n1.SOAK_WINDOW)]
    if len(dates) != 5 or any(later < earlier for earlier, later in zip(dates, dates[1:])):
        raise ValueError("N1 needs five ordered local dates")
    expiry = queue.parse_time(expires_at)
    if expiry is None or expiry <= datetime.combine(dates[-1], time(13, 15), legs.LOCAL_ZONE).timestamp():
        raise ValueError("N1 queue must expire after the final span date's afternoon band opens")
    output.mkdir(parents=True, exist_ok=True)
    kits = {}
    spans = []
    for index, day in enumerate(dates):
        roster = n1.schedule(seed, index)
        doc = n1.validate_kit(n1.make_kit(roster, frozen, inputs_sha256))
        for start in (time(2, 38), time(13, 18)):
            t0 = datetime.combine(day, start, legs.LOCAL_ZONE).timestamp()
            plan = legs.plan_span(doc, t0_epoch=t0, windows=windows,
                                  max_span_s=legs.MAX_SPAN_S - legs.FENCE_TAIL_S)
            if problems := legs.fence_problems(plan, windows, soak_windows):
                raise ValueError("N1 kit does not fit pin A: " + ", ".join(problems))
        write_by_hash(output, "schedule", roster)
        ref = write_by_hash(output, doc["campaign_id"], doc)
        kits[ref["path"]] = kit.load_kit(output / ref["path"])
        spans.append({
            "seq": index + 1, "span_id": doc["campaign_id"], "block_id": "n1-edge",
            "kit": ref, "legs": [row["leg_id"] for row in roster["legs"]],
            "attempt": 1, "not_before": day.isoformat(),
        })
    queue_doc = {
        "schema": queue.SCHEMA, "queue_id": "cq-n1-edge", "expires_at": expires_at,
        "halt": None, "standing_notice": None, "spans": spans,
    }
    queue_ref = write_by_hash(output, "queue", queue.validate_queue(queue_doc, kits))
    return {"queue": queue_ref, "kits": {row["span_id"]: row["kit"] for row in spans}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--dates", required=True, nargs=5, type=date.fromisoformat)
    parser.add_argument("--expires-at", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    _, inputs_sha256 = n1.read_inputs(args.inputs)
    index = generate(
        output=args.output, frozen=frozen_paths(args.commit), inputs_sha256=inputs_sha256,
        seed=args.seed, dates=args.dates, expires_at=args.expires_at,
    )
    print(json.dumps(index, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
