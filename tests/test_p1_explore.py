"""Synthetic command-line tests for the exploratory Paper 1 tools."""
from __future__ import annotations

import datetime
import hashlib
import io
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import tarfile
import tempfile
import unittest

from scripts import independent_recompute_b5 as b5, p1_explore

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/p1_explore.py"
BYTES_SOURCE = "origin/ops/2026-11-22-bytes-p1m1-base"
EPOCH = 1_700_000_000


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


class ExploreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = self.root / "archive"
        self.runs = self.archive / "sources/claim-runs"

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["label"], "exploratory (post hoc, reviewer response)")
        return output

    def member(self, run_id, cell, stratum, unit_id, start, end):
        run = self.runs / run_id
        run.mkdir(parents=True)
        events = [{"phase": "decode", "timestamp_s": stamp, "event_type": event}
                  for stamp, event in ((start, "phase_start"), (end, "phase_end"))]
        (run / "events.jsonl").write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
        return {"run_id": run_id, "kind": "science",
                "units": [{"cell_id": cell, "stratum": stratum, "unit_id": unit_id}]}

    def test_enclosure_reads_raw_plist_markers_and_pack(self):
        cell = "decode-qwen3-1p7b"
        members = []
        for run_id in ("repeat-01", "repeat-02"):
            members.append(self.member(run_id, cell, "repeat", run_id, EPOCH + 1.5, EPOCH + 3.5))
            run = self.runs / run_id
            write_json(run / "metadata.json", {"uncertainty_evidence": {"clock_anchor": {
                "status": "bounded", "first_sample_end_point_epoch_s": EPOCH + 1,
                "wall_minus_monotonic_span_s": 0.125, "effective_clock_anchor_bound_s": 0.125,
            }}})
            frames = [plistlib.dumps({"elapsed_ns": 1_000_000_000,
                                      "timestamp": datetime.datetime.fromtimestamp(
                                          EPOCH + index, datetime.timezone.utc).replace(tzinfo=None),
                                      "processor": {"cpu_power": watts * 1000,
                                                    "gpu_power": 0, "ane_power": 0}})
                      for index, watts in enumerate((2, 4, 6, 8, 10), 1)]
            (run / "raw").mkdir()
            (run / "raw/powermetrics.plist").write_bytes(b"\0".join(frames))

        write_json(self.archive / "derived/roster.json", {"members": members})
        exclusions = write_json(self.archive / "derived/exclusions.json", {"claim_usable": True, "cells": [
            {"cell_id": cell, "kept_units": {"repeat": ["repeat-01", "repeat-02"], "quad": []}}]})
        digest = hashlib.sha256(exclusions.read_bytes()).hexdigest()
        recompute = write_json(self.root / "b5.json", {"schema": b5.SCHEMA, "mode": "REGISTERED",
            "windows": {"ALPHA": {"b_op_s": 0.5}}, "inputs": {"ALPHA": {"exclusions_sha256": digest}}})
        args = ("enclosure", "--archive", self.archive, "--recompute", recompute, "--pack", "ALPHA")
        out = self.cli(*args)
        self.assertEqual(out["pack"], "ALPHA")
        self.assertEqual(len(out["runs"]), 2)
        for row in [*out["runs"], *out["pack_phase_run_means"]]:
            self.assertEqual(row["nominal_overlap_j"], 12)
            self.assertEqual(row["fixed_enclosure_j"], [6, 18])
            self.assertEqual(row["fixed_width_ratio"], 1)
            self.assertEqual(row["moving_enclosure_j"], [0, 30])
            self.assertEqual(row["moving_width_ratio"], 2.5)
        (self.runs / "repeat-02/raw/powermetrics.plist").unlink()
        missing = self.cli(*args)
        self.assertEqual(missing["runs"][1]["status"], "refused")
        self.assertEqual(missing["pack_phase_run_means"][0]["fixed_status"], "refused")
        self.assertNotIn("nominal_overlap_j", missing["pack_phase_run_means"][0])
        exclusions.write_bytes(exclusions.read_bytes() + b"\n")
        self.assertIn("digest disagrees", self.cli(*args, expected=2)["reason"])

    def test_enclosure_positive_overlap_and_support_checks(self):
        records = [(0, 1, 9), (1, 2, 2), (2, 3, 7)]
        self.assertEqual(p1_explore.record_enclosure(records, (1, 2), (1, 2)), [2, 2])
        with self.assertRaisesRegex(ValueError, "gap"):
            p1_explore.record_enclosure([records[0], records[2]], (0, 3), (0, 3))
        with self.assertRaisesRegex(ValueError, "disjoint"):
            p1_explore.record_enclosure(records + [(2.5, 4, 1)], (0, 3), (0, 3))

    def test_drift_reads_block6_session_and_registered_quad_order(self):
        cell = "contrast-decode"
        ids = [f"decode-b{i}" for i in range(1, 6)]
        members = []
        for index, uid in enumerate(ids):
            for position, offset in zip(b5.POSITIONS, (0, 2, 4, 5)):
                start = EPOCH + 10 * index + offset
                members.append(self.member(f"{uid}-{position}", cell, "quad", uid, start, start + 1))
        write_json(self.archive / "derived/roster.json", {"members": members[::-1]})
        write_json(self.archive / "derived/b6-acceptance.json", {"session_id": "gamma-1"})
        contrast = b5.finish_contrast(b5.contrast_stats([9, 10, 11, 10, 10], 0.5), 1.0, 3.0, ids)
        recompute = write_json(self.root / "b6.json", {"schema": p1_explore.B6_SCHEMA, "sessions": {
            "gamma-1": {"session_id": "gamma-1", "pack": "GAMMA", "calibration": {}, "kept_units": {cell: {"quad": ids}},
                        "contrasts": {cell: contrast}},
        }})
        out = self.cli("drift", "--archive", self.archive, "--recompute", recompute, "--session", "gamma-1")
        self.assertEqual(out["quadratic_position_contribution"]["multiplier_of_c"], -2)
        row = out["contrasts"][0]
        self.assertEqual([q["b_minus_a_centroid_s"] for q in row["quads"]], [0.5] * 5)
        self.assertEqual(row["quads"][0]["a_centroid_s"], 3.0)
        tipping = row["phase_decision_sensitivity"]
        self.assertEqual(tipping["baseline"]["outcome"], "direction_supported")
        positive = tipping["thresholds"]["positive"]
        self.assertAlmostEqual(positive["outcome"]["slope_j_per_s"], 14)
        self.assertEqual(positive["outcome"]["value_past_threshold"], "not_resolvable")
        self.assertIsNone(tipping["thresholds"]["negative"]["outcome"])
        balanced = p1_explore.decision_tipping(b5, contrast, 1.0, [0] * 5)
        self.assertTrue(all(value is None for side in balanced["thresholds"].values() for value in side.values()))

    def test_quant_pair_keeps_absence_pass_refusals_and_denominators(self):
        model4, model8 = p1_explore.PAIR
        manifest = write_json(self.root / "manifest.json", {"models": [
            {"model": model4, "W_bytes": 400, "KV_bytes": 10},
            {"model": model8, "W_bytes": 800, "KV_bytes": 10},
        ]})
        points = [
            {"model": model, "selection": "primary", "basis": "gross primary", "boundary": boundary,
             "bytes": (weight + 10) / 1e9, "pass_status": "one_pass", "passes": [
                 {"pass_id": 1, "session_id": "synth-pass1", "status": "computed",
                  "duration_s": 8, "mean_j": energy},
                 {"pass_id": 2, "session_id": "synth-pass2", "status": "unavailable",
                  "reason": "synthetic pass refusal"},
             ]}
            for model, weight, boundary, energy in ((model4, 400, "rails", 4),
                                                    (model8, 800, "DC input", 12))
        ]
        write_json(self.root / "model_estimates.json", points)
        out = self.cli("quant-pair", self.root, "--manifest", manifest)["table"]
        pass1, pass2 = out[:2]
        self.assertEqual(pass1["weight_storage_bytes"], 400)
        self.assertEqual(pass1["decode_energy_j"], 4)
        self.assertEqual(pass1["decode_time_s"], 8)
        self.assertEqual(pass1["energy_j_per_decode_forward_pass"], 4 / 512)
        self.assertEqual(pass2["status"], "unavailable")
        self.assertIsNone(pass2["decode_energy_j"])
        self.assertEqual(out[2]["reason"], "model/basis/boundary absent")

    def test_h2_imports_registered_code_and_rebuilds_subpack_points(self):
        # Use Git only to access the separate source package. No data files
        # from that tree are extracted, and the test never fetches over the network.
        exists = subprocess.run(["git", "cat-file", "-e", f"{BYTES_SOURCE}:joulewise/bytes_analysis.py"],
                                cwd=ROOT, capture_output=True)
        if exists.returncode:
            self.skipTest("pinned BYTES source ref is absent from this checkout")
        source = self.root / "bytes-source"
        archive = subprocess.check_output(["git", "archive", BYTES_SOURCE, "joulewise"], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            for member in files:
                if member.isfile() and member.name.endswith(".py"):
                    path = source / member.name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(files.extractfile(member).read())

        sessions = [{"session_id": f"synthetic-{pack}", "pack_id": pack, "pass_id": int(pack[-1])}
                    for pack in ("bytes-s1-p1", "bytes-s2-p1", "bytes-s1-p2")]
        # Five full-rank rows give df=2 for the resident-extended fit. Leaving
        # one model out has df=1. The second pass changes the first point.
        passes = []
        for index, (time, byte, resident) in enumerate(
                ((1, 1, 3), (2, 4, 2), (3, 5, 8), (2, 7, 6), (4, 10, 3))):
            for pass_id in ((1, 2) if index == 0 else (1,)):
                slot = 2 if pass_id == 2 else int(index >= 3)
                tau = time * (0.5 if pass_id == 2 else 1.0)
                passes.append({"model": f"synthetic-{index}", "selection": "primary", "basis": "gross primary",
                               "boundary": "rails", "pass_id": pass_id, "session_id": sessions[slot]["session_id"],
                               "bytes": byte, "resident": resident, "tier": False, "role": "heldout", "moe": False,
                               "status": "computed", "mean_j": (2 * tau + 3 * byte + 4 * resident) * 512,
                               "duration_s": tau * 512, "h_j": 1, "B_j": 0.5, "meter_phase_edge_mean_j": 0,
                               "attribution_floor_j": 0.5, "meter_attribution_floor_j": None,
                               "rails_attribution_floor_j": 0.5})
        # Produce the fixture using the same APIs that write the released schema.
        input_path = write_json(self.root / "synthetic_passes.json", passes)
        subprocess.run([sys.executable, "-B", "-c", """
import json
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from joulewise import bytes_analysis as ba
root = Path(sys.argv[2]).parent
points = ba.combine_passes(json.loads(Path(sys.argv[2]).read_text()))
h2 = dict(ba.h2(points, {}, boundary="rails"), **{
    key: points[0][key] for key in ("boundary", "basis", "selection")}, analysis="primary")
(root / "model_estimates.json").write_text(json.dumps(points))
(root / "h2.json").write_text(json.dumps([h2]))
""", str(source), str(input_path)], cwd=self.root, check=True, capture_output=True, text=True)
        manifest = write_json(self.root / "manifest.json", {"sessions": sessions})
        out = self.cli("h2-sens", self.root, "--manifest", manifest, "--bytes-source", source)
        row, = out["groups"]
        self.assertEqual(row["power_scale_fits"]["resident_extended"]["status"], "computed")
        expected = json.loads((self.root / "h2.json").read_text())[0]["resident_extended"]
        self.assertEqual(row["power_scale_fits"]["resident_extended"]["HC3_intervals"], expected["intervals"])
        for actual, expected in zip(row["per_forward_pass_energy_fit"]["coefficients"], (2, 3, 4)):
            self.assertAlmostEqual(actual, expected)
        self.assertIn(row["predictor_diagnostics"]["max_leverage"]["model"], row["models"])
        self.assertEqual(row["leave_one_model_out"][0]["fits"]["resident_extended"]["reason"], "n - p < 2")
        drops = {r["omitted_subpack"]: r for r in row["leave_one_subpack_out"]}
        self.assertEqual(drops["bytes-s1-p1"]["models"], ["synthetic-0", "synthetic-3", "synthetic-4"])
        self.assertEqual(drops["bytes-s1-p2"]["models"], row["models"])
        self.assertNotEqual(drops["bytes-s1-p2"]["fits"]["two_term"]["coefficients"],
                            row["power_scale_fits"]["two_term"]["coefficients"])

        points = json.loads((self.root / "model_estimates.json").read_text())
        for point in points:
            point["resident"] = 2 * point["bytes"]
        write_json(self.root / "model_estimates.json", points)
        row, = self.cli("h2-sens", self.root, "--manifest", manifest, "--bytes-source", source)["groups"]
        self.assertIn("singular", row["power_scale_fits"]["resident_extended"]["reason"])


if __name__ == "__main__":
    unittest.main()
