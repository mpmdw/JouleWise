#!/usr/bin/env python3
"""Launch the dedicated lm-inst-01 worker: host-id, stage1, stage2 or validate-public."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from joulewise.cadence_looks.description_worker import main


if __name__ == "__main__":
    main()
