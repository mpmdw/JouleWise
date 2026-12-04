"""Regenerate the figure fixture with the real BYTES analysis on invented pass summaries.

Run from the repo root with the pinned ops checkout on PYTHONPATH:
    PYTHONPATH=/path/to/ops-checkout python3 tests/fixtures/bytes_figures/build.py
Source: origin/ops/2026-11-22-bytes-p1m1-base at f6304fcbabf152c277b7e47fc025c96658219fd3.
Starts at combine_passes, the seam just after per-pass reduction. Names, sizes,
pass estimates and uncertainties below are invented. The generator runs H1
evaluation, MoE classification and H2 regressions in memory and writes the
resulting analysis rows for the figures.
"""
from __future__ import annotations

import itertools
import json
from pathlib import Path
import tempfile

from joulewise import bytes_analysis as analysis


ROOT = Path(__file__).resolve().parent
# Active GB, resident GB, decode time perturbation (s/step), energy perturbation (J/step).
MODELS = (
    (1.4, 1.45, 0, 0), (3.4, 3.55, 0, 0), (5.6, 5.85, 0, 0),
    (7.0, 7.20, .0004, .001), (8.4, 8.85, -.0010, -.002),
    (11.2, 11.55, .0009, .0015), (13.0, 13.70, -.0017, .001),
    (9.0, 36.0, .0019, .001), (10.6, 42.0, -.0008, -.001),
    (12.3, 57.0, .0014, .002),
)


def build():
    specs = []
    rows = []
    for index, (active, resident, time_delta, energy_delta) in enumerate(MODELS):
        moe = index >= 7
        model = f"Synthetic {'Expert' if moe else 'Dense'}-{index + 1:02d}"
        specs.append({"model": model, "role": "fit" if index < 3 else "heldout",
                      "moe": moe, "tier": index < 6})
        for basis, selection, boundary, pass_id in itertools.product(
            ("gross primary", "idle-subtracted secondary"), ("primary", "flagged-inclusive"),
            analysis.BOUNDARIES, (1, 2),
        ):
            tau = .004 + .002 * active + time_delta + pass_id * .00002
            rail = .006 + .011 * active + energy_delta
            rest = .004 + .0033 * active + .00023 * (index % 3 - 1)
            energy = {"rails": rail, "DC input": rail + rest, "rest": rest}[boundary]
            if basis != "gross primary":
                energy -= .35 * tau
            if selection != "primary":
                energy += .0003
            rows.append({**specs[-1], "bytes": active, "resident": resident,
                         "boundary": boundary, "basis": basis, "selection": selection,
                         "pass_id": pass_id, "status": "computed",
                         "mean_j": (energy + pass_id * .0001) * analysis.DECODE_STEPS,
                         "duration_s": tau * analysis.DECODE_STEPS, "h_j": .2, "B_j": .15,
                         "attribution_floor_j": .04, "meter_attribution_floor_j": .03,
                         "meter_phase_edge_mean_j": .02, "battery_term_mean_j": 0.0,
                         "battery_term_max_j": 0.0, "battery_nonzero_run_count": 0,
                         "battery_phase_edge_max_j": 0.0, "meter_offset_bound_j": .05,
                         "meter_offset_sensitivity_w": .02})
    points = analysis.combine_passes(rows)
    frozen = analysis.frozen_predictions([p for p in points if p["role"] == "fit"], {"models": specs})
    with tempfile.TemporaryDirectory() as directory:
        digest = analysis.write_predictions(directory, frozen)
    module_digest = frozen["bytes_analysis_sha256"]
    record = {"stage": "all", "synthetic": True, "predictions_sha256": digest,
              "manifest_sha256": frozen["manifest_sha256"],
              "bytes_analysis_sha256": {"committed": module_digest, "evaluating": module_digest},
              "flags": [], "fields_not_rebuilt": []}
    (ROOT / "analysis_record.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    result = analysis.evaluate(points, frozen)
    for name, data in {"model_estimates": points, **result}.items():
        if name == "unavailable":
            continue
        # One line per analysis row, with the schema and full precision preserved.
        lines = ["  " + json.dumps(row, sort_keys=True, allow_nan=False) for row in data]
        (ROOT / f"{name}.json").write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8")


if __name__ == "__main__":
    build()
