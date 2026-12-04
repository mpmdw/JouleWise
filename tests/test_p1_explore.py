"""Synthetic command-line tests for the exploratory Paper 1 tools."""
from __future__ import annotations

from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tarfile
import tempfile
import unittest

from scripts import independent_recompute_b5 as b5, p1_explore
from tests.independent_recompute import support

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/p1_explore.py"
BYTES_SOURCE = "origin/ops/2026-11-22-bytes-p1m1-base"
EPOCH = 1_700_000_000


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def exact_gram_inverse(design):
    """Reviewer probe's independent Fraction normal-equation oracle."""
    width = len(design[0])
    matrix = [[sum(row[i] * row[j] for row in design) for j in range(width)]
              + [Fraction(i == j) for j in range(width)] for i in range(width)]
    for col in range(width):
        pivot = next(i for i in range(col, width) if matrix[i][col])
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        scale = matrix[col][col]
        matrix[col] = [value / scale for value in matrix[col]]
        for i in range(width):
            if i != col:
                factor = matrix[i][col]
                matrix[i] = [x - factor * y for x, y in zip(matrix[i], matrix[col])]
    return [row[width:] for row in matrix]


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

    def test_enclosure_reads_generated_full_pack_and_matches_registered_cells(self):
        archives = {pack: support.full_pack(self.root, pack) for pack in ("ALPHA", "BETA", "GAMMA")}
        removed = "fixture-decode-b03-b2"
        support.remove_member(archives["ALPHA"], removed)
        support.remove_member(archives["GAMMA"], removed)
        path = self.root / "b5.json"
        rc, recompute, _ = support.run_cli(archives, path, ("--member-detail",))
        self.assertEqual(rc, 0)

        def enclosure(pack):
            return self.cli("enclosure", "--archive", archives[pack], "--recompute", path, "--pack", pack)

        alpha = enclosure("ALPHA")
        cells = {row["cell_id"]: row for row in alpha["pack_cell_enclosures"]}
        expected = {key: row for key, row in recompute["reported_cells"].items()
                    if row["model"] == b5.MODELS["ALPHA"]}
        self.assertEqual(set(cells), set(expected))
        for cell, row in cells.items():
            with self.subTest(cell=cell):
                registered = expected[cell]
                self.assertEqual(row["status"], "computed")
                self.assertAlmostEqual(row["nominal_overlap_j"], registered["mean_j"])
                self.assertEqual(row["n_runs"], registered["n_bundles"])
                self.assertEqual(row["n_quads"], 9 if row["phase"] == "decode" else 10)
                by_id = {run["run_id"]: run for run in alpha["runs"] if cell in run["cells"]}
                self.assertFalse(any("p42" in cid for run in by_id.values() for cid in run["cells"]))
                repeats = [by_id[uid] for uid in registered["kept_units"]["repeat"]]
                quads = [by_id[f"{uid}-{position}"] for uid in registered["kept_units"]["quad"]
                         for position in b5.POSITIONS]
                for field in ("fixed_enclosure_j", "moving_enclosure_j"):
                    for endpoint in (0, 1):
                        target = (0.2 * statistics.fmean(run[field][endpoint] for run in repeats)
                                  + 0.8 * statistics.fmean(run[field][endpoint] for run in quads))
                        self.assertAlmostEqual(row[field][endpoint], target)
                self.assertEqual(set(by_id), {run["run_id"] for run in repeats + quads})

        gamma = enclosure("GAMMA")
        self.assertEqual(len(gamma["pack_cell_enclosures"]), 4)
        for row in gamma["pack_cell_enclosures"]:
            model, phase = row["model"], row["phase"]
            self.assertEqual(row["n_runs"], 18 if phase == "decode" else 20)
            self.assertEqual(row["status"], "computed")
            self.assertAlmostEqual(row["nominal_overlap_j"],
                                   recompute["disclosures"]["cross_window"][f"{model}/{phase}"]["G_j"])

        session = "synthetic-block6-alpha"
        write_json(archives["ALPHA"] / "derived/b6-acceptance.json", {"session_id": session})
        block6 = write_json(self.root / "b6.json", {"schema": p1_explore.B6_SCHEMA, "sessions": {session: {
            "session_id": session, "pack": "ALPHA", "calibration": recompute["windows"]["ALPHA"],
            "kept_units": {}, "reported_cells": expected,
        }}})
        result = self.cli("enclosure", "--archive", archives["ALPHA"], "--recompute", block6, "--session", session)
        self.assertEqual(result["pack_cell_enclosures"], alpha["pack_cell_enclosures"])

        # Leave the repeat declared in the exclusions and omit it from the
        # recompute. Removing its run summary tests which record drives selection.
        cell = next(cid for cid, row in cells.items() if row["phase"] == "decode")
        registered = recompute["reported_cells"][cell]
        uid = registered["kept_units"]["repeat"].pop()
        run_root = archives["ALPHA"] / "sources/claim-runs"
        (run_root / uid / "summary_metrics.json").unlink()
        registered["mean_j"] += 1
        write_json(path, recompute)
        mismatch = enclosure("ALPHA")
        self.assertNotIn(uid, {r["run_id"] for r in mismatch["runs"]})
        row = next(r for r in mismatch["pack_cell_enclosures"] if r["cell_id"] == cell)
        self.assertEqual(row["status"], "refused")
        self.assertIn("does not reproduce", row["reason"])
        self.assertNotIn("fixed_enclosure_j", row)

        uid = registered["kept_units"]["repeat"][0]
        write_json(run_root / uid / "summary_metrics.json", {"status": "failed"})
        invalid = enclosure("ALPHA")
        row = next(r for r in invalid["runs"] if r["run_id"] == uid)
        self.assertEqual(row["status"], "refused")
        self.assertIn("status is not succeeded", row["reason"])

        exclusions = archives["ALPHA"] / "derived/exclusions.json"
        exclusions.write_bytes(exclusions.read_bytes() + b"\n")
        self.assertIn("digest disagrees", self.cli("enclosure", "--archive", archives["ALPHA"],
                      "--recompute", path, "--pack", "ALPHA", expected=2)["reason"])

    def test_moving_domain_covers_registered_envelope_with_clock_and_span(self):
        model = b5.MODELS["ALPHA"]
        records = [(i, i + 1, w) for i, w in enumerate((2, 4, 6, 8, 10))]
        start, end = 1.125, 2.875
        bop, span, clock = 0.0625, 0.0625, 0.25
        run = support.bundle(self.root, "synthetic", model=model, records=records,
                             edges={"decode": (start, end)})
        metadata = json.loads((run / "metadata.json").read_text())
        anchor = metadata["uncertainty_evidence"]["clock_anchor"]
        anchor.update(wall_minus_monotonic_span_s=span, effective_clock_anchor_bound_s=clock)
        anchor["first_sample_end_point_epoch_s"] = EPOCH + 1
        write_json(run / "metadata.json", metadata)
        (run / "events.jsonl").write_text("".join(
            json.dumps({"phase": "decode", "event_type": event, "timestamp_s": EPOCH + stamp}) + "\n"
            for event, stamp in (("phase_start", start), ("phase_end", end))))
        row = p1_explore.enclosure_run(b5, run, "decode", bop, model)
        registered = b5.shift_envelope(records, start, end, bop, span, clock)
        self.assertEqual(row["nominal_overlap_j"], registered["point_j"])
        self.assertEqual(row["fixed_enclosure_j"], [0, 10])
        low, high = row["moving_enclosure_j"]
        self.assertLessEqual(low, registered["lower_j"])
        self.assertGreaterEqual(high, registered["upper_j"])
        self.assertEqual([low, high], [0, 20])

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
        quadratic = row["quadratic_c_thresholds"]["thresholds"]["negative"]
        self.assertAlmostEqual(quadratic["outcome"]["c_j_per_position_squared"], -3.5)
        self.assertAlmostEqual(quadratic["sign"]["c_j_per_position_squared"], -5)
        self.assertLess(abs(quadratic["decision_interval_beyond_floor"]["c_j_per_position_squared"]), 3.5)
        balanced = p1_explore.decision_tipping(b5, contrast, 1.0, [0] * 5)
        self.assertTrue(all(value is None for side in balanced["thresholds"].values() for value in side.values()))

        del members[0]["kind"]
        write_json(self.archive / "derived/roster.json", {"members": members})
        invalid = self.cli("drift", "--archive", self.archive, "--recompute", recompute, "--session", "gamma-1")
        self.assertIn("invalid roster membership", invalid["contrasts"][0]["reason"])

    def test_drift_holm_tipping_with_small_partner_p(self):
        differences, deltas = [9, 10, 11, 10, 10], [0.5] * 5
        partner, floor = 0.02, 0.1
        contrast = b5.finish_contrast(b5.contrast_stats(differences), partner, floor)
        tipping = p1_explore.decision_tipping(b5, contrast, partner, deltas)
        slope = tipping["thresholds"]["positive"]["outcome"]["slope_j_per_s"]

        def outcome(candidate):
            row = b5.contrast_stats([d - candidate * delta for d, delta in zip(differences, deltas)])
            return b5.evaluate_outcome(row, floor, b5.holm([row["p"], partner])[0] <= 0.05)

        self.assertEqual(outcome(slope - 1e-5), "direction_supported")
        self.assertEqual(outcome(slope + 1e-5), "unresolved")

    def test_quant_pair_keeps_absence_pass_refusals_and_denominators(self):
        model4, model8 = p1_explore.PAIR
        manifest = write_json(self.root / "manifest.json", {"models": [
            {"model": model4, "W_bytes": 400, "KV_bytes": 10},
            {"model": model8, "W_bytes": 800, "KV_bytes": 10},
        ]})
        points = [
            {"model": model, "selection": "primary", "basis": "gross primary", "boundary": boundary,
             "bytes": (weight + 10) / 1e9, "pass_status": "one_pass",
             "e": energy / 512, "lower": (energy - 0.75) / 512, "upper": (energy + 0.75) / 512, "passes": [
                 {"pass_id": 1, "session_id": "synth-pass1", "status": "computed",
                  "duration_s": 8, "mean_j": energy, "h_j": 0.5, "B_j": 0.25},
                 {"pass_id": 2, "session_id": "synth-pass2", "status": "unavailable",
                  "reason": "synthetic pass refusal"},
             ]}
            for model, weight, boundary, energy in ((model4, 400, "rails", 4),
                                                    (model8, 800, "DC input", 12))
        ]
        write_json(self.root / "model_estimates.json", points)
        out = self.cli("quant-pair", self.root, "--manifest", manifest)["table"]
        pass1, pass2 = out[:2]
        self.assertEqual(pass1["format_derived_weight_bytes"], 400)
        self.assertEqual(pass1["decode_energy_j"], 4)
        self.assertEqual(pass1["decode_time_s"], 8)
        self.assertEqual(pass1["energy_j_per_decode_forward_pass"], 4 / 512)
        self.assertEqual([pass1["h_j"], pass1["B_j"]], [0.5, 0.25])
        self.assertEqual(pass1["combined_point_j_per_decode_forward_pass"],
                         {"e": 4 / 512, "lower": 3.25 / 512, "upper": 4.75 / 512})
        self.assertEqual(pass2["combined_point_j_per_decode_forward_pass"],
                         pass1["combined_point_j_per_decode_forward_pass"])
        self.assertEqual(pass2["status"], "unavailable")
        self.assertIsNone(pass2["decode_energy_j"])
        self.assertIsNone(pass2["h_j"])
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
                energy = 2 * tau + 3 * byte + 4 * resident + (index % 3 - 1) * 0.5
                passes.append({"model": f"synthetic-{index}", "selection": "primary", "basis": "gross primary",
                               "boundary": "rails", "pass_id": pass_id, "session_id": sessions[slot]["session_id"],
                               "bytes": byte, "resident": resident, "tier": False, "role": "heldout", "moe": False,
                               "status": "computed", "mean_j": energy * 512,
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
        backend = source / "joulewise/bytes_analysis.py"
        write_json(self.root / "analysis_record.json", {"bytes_analysis_sha256": {
            "evaluating": hashlib.sha256(backend.read_bytes()).hexdigest()}})
        args = ("h2-sens", self.root, "--manifest", manifest, "--bytes-source", source)
        out = self.cli(*args)
        row, = out["groups"]
        self.assertEqual(row["power_scale_fits"]["resident_extended"]["status"], "computed")
        expected = json.loads((self.root / "h2.json").read_text())[0]["resident_extended"]
        self.assertEqual(row["power_scale_fits"]["resident_extended"]["HC3_intervals"], expected["intervals"])
        points = json.loads((self.root / "model_estimates.json").read_text())
        energy_design = [[Fraction(p[key]) for key in ("time", "bytes", "resident")] for p in points]
        inverse = exact_gram_inverse(energy_design)
        rhs = [sum(features[j] * Fraction(p["e"]) for features, p in zip(energy_design, points))
               for j in range(3)]
        energy = row["per_forward_pass_energy_fit"]["coefficients"]
        for actual, coefficients in zip(energy, inverse):
            self.assertAlmostEqual(actual, float(sum(a * b for a, b in zip(coefficients, rhs))))
        self.assertNotAlmostEqual(energy[0], expected["coefficients"][0], places=4)

        power_design = [[Fraction(1), Fraction(p["BW"]), Fraction(p["resident"] / p["time"])] for p in points]
        inverse = exact_gram_inverse(power_design)
        leverage = [sum(features[i] * inverse[i][j] * features[j] for i in range(3) for j in range(3))
                    for features in power_design]
        highest = max(range(len(points)), key=leverage.__getitem__)
        max_leverage = row["predictor_diagnostics"]["max_leverage"]
        self.assertEqual(max_leverage["model"], points[highest]["model"])
        self.assertAlmostEqual(max_leverage["hat_diagonal"], float(leverage[highest]))
        self.assertEqual(row["leave_one_model_out"][0]["fits"]["resident_extended"]["reason"], "n - p < 2")
        drops = {r["omitted_subpack"]: r for r in row["leave_one_subpack_out"]}
        self.assertEqual(drops["bytes-s1-p1"]["models"], ["synthetic-0", "synthetic-3", "synthetic-4"])
        self.assertEqual(drops["bytes-s1-p2"]["models"], row["models"])
        self.assertNotEqual(drops["bytes-s1-p2"]["fits"]["two_term"]["coefficients"],
                            row["power_scale_fits"]["two_term"]["coefficients"])
        for omission in ("leave_one_model_out", "leave_one_subpack_out"):
            for fit_name in ("two_term", "resident_extended"):
                fits = [r["fits"][fit_name] for r in row[omission]]
                successful = [fit for fit in fits if fit["status"] == "computed"]
                ranges = {term: [min(fit["coefficients"][j] for fit in successful),
                                 max(fit["coefficients"][j] for fit in successful)]
                          for j, term in enumerate(successful[0]["terms"])} if successful else {}
                self.assertEqual(row[f"{omission}_ranges"][fit_name], {
                    "n_computed": len(successful), "n_refused": len(fits) - len(successful), "ranges": ranges})

        for point in points:
            point["resident"] = 2 * point["bytes"]
        write_json(self.root / "model_estimates.json", points)
        row, = self.cli(*args)["groups"]
        self.assertIn("singular", row["power_scale_fits"]["resident_extended"]["reason"])
        backend.write_text("raise AssertionError('mismatched source must not execute')\n")
        self.assertIn("SHA-256 disagrees", self.cli(*args, expected=2)["reason"])


if __name__ == "__main__":
    unittest.main()
