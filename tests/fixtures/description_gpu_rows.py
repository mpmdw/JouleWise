#!/usr/bin/env python3
"""Builder adapter for the frozen description suite: the look's GPU rows beside the pinned step-3 loader's.

Both readers are run on the first invented instrument leg's hand-table trace (RL-192, RL-192a). No live row.
"""

import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/contracts/description_looks/frozen")]

from joulewise.cadence_looks.description import NS_PER_SECOND, Signals, step3_reader  # noqa: E402
from test_desc_looks_acceptance import read, traces  # noqa: E402


def main():
    if sys.argv[1:] != ["--invented-world", "first-instrument"]:
        raise SystemExit("usage: description_gpu_rows.py --invented-world first-instrument")
    with tempfile.TemporaryDirectory() as scratch:
        source = Path(scratch)
        traces(source, 1, 0, hand_table=True)
        support = read(source / "support.json")
        pinned = step3_reader()
        signal = Signals(support, {"power_trace.csv": source / "power_trace.csv"}, lambda: None, pinned)
        bounds = support["rail_intervals"]
        rows = signal.interval_values("gpu_rail", (bounds[0][0], bounds[-1][1]))
        ours = [(a / NS_PER_SECOND, b / NS_PER_SECOND, float(watts), stamp / NS_PER_SECOND)
                for a, b, watts, stamp in rows]
        print(json.dumps({"description": ours, "pinned_step3": pinned.load_gpu_trace(source)},
                         separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
