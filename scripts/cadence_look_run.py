#!/usr/bin/env python3
"""``host-id``: print this machine's RL-184 execution-host literal, and nothing else.

RL-184 section 1.1 names this command, and the description suite's host cases run it by this name. The literal
is computed by the one implementation the description look's stages compare with the ledger row
(``joulewise.cadence_looks.description.execution_host``): one UUID-shaped IOPlatformUUID in either case,
repeated identical lines counting once (RL-193 section 5). Anything else exits 2 and prints no literal.

The interim look's launcher of the same name stays at that look's execution commit. This file runs no look.
"""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from joulewise.cadence_looks.description_worker import main


if __name__ == "__main__":
    if sys.argv[1:] != ["host-id"]:
        sys.stderr.write("usage: cadence_look_run.py host-id\n")
        raise SystemExit(2)
    main(["host-id"])
