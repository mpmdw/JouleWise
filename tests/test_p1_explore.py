"""Synthetic command-line tests for the exploratory Paper 1 tools."""
from __future__ import annotations

from fractions import Fraction
import hashlib
import io
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
import unittest
from xml.etree import ElementTree

from scripts import independent_recompute_b5 as b5, p1_explore
from tests.independent_recompute import support
from tests.independent_recompute.test_meter import stream_file

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/p1_explore.py"
BYTES_SOURCE = "origin/ops/2026-11-22-bytes-p1m1-base"
EPOCH = 1_700_000_000


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def frozen_source(root, case):
    # Extract only Python source from the frozen branch. CI fetches all refs.
    exists = subprocess.run(["git", "cat-file", "-e", f"{BYTES_SOURCE}:joulewise/bytes_analysis.py"],
                            cwd=ROOT, capture_output=True)
    if exists.returncode:
        case.skipTest("pinned BYTES source ref is absent from this checkout")
    source = root / "bytes-source"
    archive = subprocess.check_output(["git", "archive", BYTES_SOURCE, "joulewise"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        for member in files:
            if member.isfile() and member.name.endswith(".py"):
                path = source / member.name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(files.extractfile(member).read())
    return source


def primary_gross_rows(rows):
    return [row for row in rows if (row["selection"], row["basis"]) == ("primary", "gross primary")]


def packwide_fixture(root, shortfall=False, release_shaped=False):
    """Run in a subprocess with the frozen branch on the import path."""
    from joulewise import bytes_analysis as ba

    model_specs = [
        {"model": f"synthetic-{i}", "role": "fit" if i < 3 else "heldout",
         "tier": i < 6, "moe": i in (6, 7, 8)} for i in range(9 if shortfall else 10)
    ]
    manifest = {"models": model_specs, "synthetic": True}
    drift = {"test7_passed": True, "boundaries": {
        boundary: {"families": {"gross": {"allowance_j": 0.1}, "idle_subtracted": {"allowance_j": 0.12}}}
        for boundary in ba.BOUNDARIES}}
    groups = [("primary", "gross primary")]
    if release_shaped:
        groups += [("primary", "idle-subtracted secondary"), ("flagged-inclusive", "gross primary"),
                   ("flagged-inclusive", "idle-subtracted secondary")]

    def pass_cells(divisor):
        rows = []
        for i, model in enumerate(model_specs):
            duration = 512 * (1, 2, 4, 8, 6, 5, 7, 11, 9, 3)[i]
            resident = (1, 3, 4, 12, 7, 11, 15, 17, 14.1, 17)[i]
            scatter = 3 if i in (3, 8) else 0.8
            if i < 3:
                scatter = 3 if release_shaped else 0
            for pass_id in (1, 2):
                center = 100 + 40 * (i + 1) + (11.5 if i == 3 else i % 3 if i > 3 else 0) + pass_id
                records = []
                for stratum, width in (("repeat", 1), ("quad", 4)):
                    for unit in range(10):
                        for member in range(width):
                            rails = center + (unit - 4.5) * scatter
                            rest = 60 + 17 * i + i % 4 + (unit - 4.5) * scatter
                            records.append({
                                "run_id": f"{stratum}-{unit}-{member}", "stratum": stratum, "unit_id": unit,
                                "duration_s": duration, "rails_j": rails, "rails_secondary_j": rails - 20,
                                "rails_anchor_j": 0.05,
                                "rails_interpolation_j": 0.07, "flags": [], "operative": {},
                                "neg8_inputs": drift,
                                "meter": {"gross_j": rails + rest, "secondary_j": rails + rest - 45,
                                          "phase_edge_j": 0.06, "battery_gross_j": 0.0,
                                          "battery_secondary_j": 0.0, "battery_phase_edge_j": 0.0,
                                          "offset_bound_j": 0.01, "offset_sensitivity_w": 0.03},
                            })
                for selection, basis in groups:
                    secondary = basis == "idle-subtracted secondary"
                    for boundary in ba.BOUNDARIES:
                        base = {**model, "pass_id": pass_id, "session_id": f"synthetic-pass-{pass_id}",
                                "boundary": boundary, "basis": basis, "selection": selection,
                                "bytes": i + 1, "resident": resident}
                        if shortfall and (i, pass_id, boundary) == (8, 2, "rest"):
                            cell = {"status": "unavailable", "reason": "synthetic pass refusal"}
                        elif release_shaped and (i == 9 or (i, pass_id, boundary) == (5, 2, "DC input")):
                            cell = {"status": "missing", "reason": "withheld rows missing",
                                    "unavailable_runs": [], "flags": ["bytes.withheld_missing"]}
                        else:
                            cell = ba._phase_cell(records, [], records, boundary, secondary, h1_family=divisor)
                        rows.append({**base, **cell})
        return rows

    def evaluate(divisor, predictions_dir=None):
        points = ba.combine_passes(pass_cells(divisor))
        fit = [p for p in points if p["role"] == "fit"]
        heldout = [p for p in points if p["role"] == "heldout"]
        frozen = ba.frozen_predictions(fit, manifest)
        if predictions_dir is not None:
            ba.write_predictions(predictions_dir, frozen)
            frozen, _ = ba.read_predictions(predictions_dir / "predictions.json", manifest)
        # The heldout writer carries pass flags and labels fully missing points.
        for point in heldout:
            missing = [row for row in point["passes"] if row["status"] == "missing"]
            if missing:
                point["flags"] = ["bytes.withheld_missing"]
                if len(missing) == len(point["passes"]):
                    point.update(status="missing", reason="withheld rows missing")
        points = frozen["fit_points"] + heldout
        return points, ba.evaluate(points, frozen)

    h1_size = ba.h1_checks(manifest)
    points, registered = evaluate(h1_size, root / "predictions" if release_shaped else None)
    families = [{k: row[k] for k in ("selection", "basis", "boundary", "n", "k")}
                for row in registered["h2"] if row["analysis"] == "primary"]
    divisor = 3 * h1_size + sum(row["k"] for row in primary_gross_rows(families))
    # Rebuild from the synthetic run rows at the wider divisor as the oracle.
    widened_points, widened = evaluate(divisor)
    available = [p for p in primary_gross_rows(widened_points) if p["status"] == "computed"]
    rails = {p["model"]: p["power"] for p in available if p["boundary"] == "rails"}
    widened["h2"] = {boundary: ba.h2([p for p in available if p["boundary"] == boundary],
                                      rails, boundary=boundary, family_size=divisor)["primary_intervals"]
                     for boundary in ba.BOUNDARIES}
    write_json(root / "manifest.json", manifest)
    write_json(root / "model_estimates.json", points)
    write_json(root / "analysis_record.json", {
        "stage": "all", "synthetic": True, "manifest_sha256": ba.digest(manifest),
        "bytes_analysis_sha256": {"evaluating": hashlib.sha256(Path(ba.__file__).read_bytes()).hexdigest()},
        "H1_checks": h1_size, "H2_intervals": families})
    for name, rows in registered.items():
        write_json(root / f"{name}.json", rows)
    write_json(root / "expected_packwide.json", widened)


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
        source = frozen_source(self.root, self)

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


class PackwideTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = frozen_source(self.root, self)
        self.markdown = self.root / "table.md"

    def fixture(self, shortfall=False, release_shaped=False):
        subprocess.run([sys.executable, "-B", "-c", """
from pathlib import Path
import sys
sys.path[:0] = sys.argv[1:3]
from tests.test_p1_explore import packwide_fixture
packwide_fixture(Path(sys.argv[3]), shortfall=sys.argv[4] == 'True', release_shaped=sys.argv[5] == 'True')
""", str(self.source), str(ROOT), str(self.root), str(shortfall), str(release_shaped)], cwd=self.root, check=True)

    def cli(self, *, analysis=None, manifest=None, source=None, markdown=None):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "x5-packwide", str(analysis or self.root),
                               "--manifest", str(manifest or self.root / "manifest.json"),
                               "--bytes-source", str(source or self.source), "--markdown", str(markdown or self.markdown)],
                              cwd=self.root, capture_output=True, text=True)

    def assert_frozen_table(self, divisor):
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["packwide_divisor"], divisor)
        self.assertEqual(output["selection"], "primary")
        self.assertEqual(output["basis"], "gross primary")
        self.assertEqual(output["label"], "exploratory (post hoc, reviewer response)")
        self.assertEqual(output["table"], "Table [P1-PACKWIDE]")
        registered = {name: json.loads((self.root / f"{name}.json").read_text())
                      for name in ("h1", "moe", "h2")}
        widened = json.loads((self.root / "expected_packwide.json").read_text())
        for rows in (registered, widened):
            for name in ("h1", "moe"):
                rows[name] = primary_gross_rows(rows[name])
        registered["h2"] = primary_gross_rows(registered["h2"])
        markdown = self.markdown.read_text()
        self.assertIn("Table [P1-PACKWIDE]", markdown)
        self.assertIn(f"Pack-wide divisor = {divisor}", markdown)
        self.assertEqual([row["boundary"] for row in output["boundaries"]], ["rails", "DC input", "rest"])
        for row in output["boundaries"]:
            boundary = row["boundary"]
            h1_size, h2_size = row["registered_h1_divisor"], row["registered_h2_divisor"]
            for name, rows in (("registered", registered), ("packwide", widened)):
                words = [{"model": w["model"], name: w.get("word", "missing")} for w in rows["h1"]
                         if w["role"] == "heldout" and w["pass_id"] == "mean" and w["boundary"] == boundary]
                self.assertEqual([{"model": w["model"], name: w[name]} for w in row["heldout_words"]], words)
                answer, = [item for item in rows["moe"] if item["boundary"] == boundary]
                self.assertEqual(row["answer"][name], answer["answer"])
                if name == "registered":
                    h2, = [item for item in rows["h2"]
                           if item["boundary"] == boundary and item["analysis"] == "primary"]
                    self.assertEqual(h2_size, h2["k"])
                    intervals = h2["primary_intervals"]
                else:
                    intervals = rows["h2"][boundary]
                self.assertEqual([{"term": i["term"], name: i[name]} for i in row["primary_h2_intervals"]],
                                 [{"term": i["term"], name: [i["lower"], i["upper"]]} for i in intervals])
            for word in row["heldout_words"]:
                self.assertIn(f"| {boundary} | {word['model']} | {h1_size} | {word['registered']} | "
                              f"{word['packwide']} |", markdown)
            answer = row["answer"]
            self.assertIn(f"| {boundary} | Active or resident | {h1_size} | {answer['registered']} | "
                          f"{answer['packwide']} |", markdown)
            for interval in row["primary_h2_intervals"]:
                self.assertIn(f"| {boundary} | {interval['term']} | {h2_size} | {interval['registered']} | "
                              f"{interval['packwide']} |", markdown)
        return output

    def test_registered_replay_and_packwide_word_flip(self):
        self.fixture()
        output = self.assert_frozen_table(92)
        word, = [word for word in output["boundaries"][0]["heldout_words"] if word["model"] == "synthetic-3"]
        self.assertEqual(word, {"model": "synthetic-3", "registered": "neither", "packwide": "bytes"})
        self.assertEqual(output["boundaries"][0]["answer"], {"registered": "active", "packwide": "mixed"})

    def test_shortfall_recomputes_the_divisor(self):
        self.fixture(shortfall=True)
        self.assert_frozen_table(80)

    def test_release_shaped_points_replay_and_widen(self):
        self.fixture(release_shaped=True)
        output = self.assert_frozen_table(89)
        self.assertEqual([row["registered_h2_divisor"] for row in output["boundaries"]], [8, 8, 10])
        fit_sensitive, = [word for word in output["boundaries"][0]["heldout_words"] if word["model"] == "synthetic-3"]
        self.assertEqual(fit_sensitive["packwide"], "unresolved")
        for row in output["boundaries"]:
            missing, = [word for word in row["heldout_words"] if word["model"] == "synthetic-9"]
            self.assertEqual((missing["registered"], missing["packwide"]), ("missing", "missing"))

    def test_mismatches_refuse_with_only_the_sentence(self):
        self.fixture()
        for filename in ("h1", "moe", "h2", "h2-missing-boundary", "analysis_record", "model_estimates"):
            with self.subTest(filename=filename):
                path = self.root / f"{filename.removesuffix('-missing-boundary')}.json"
                before = path.read_text()
                rows = json.loads(before)
                if filename == "h1":
                    next(row for row in rows if row["role"] == "heldout")["word"] = "wrong"
                elif filename == "moe":
                    rows[-1]["answer"] = "wrong"
                elif filename == "h2":
                    interval = rows[-1]["primary_intervals"][-1]
                    interval["upper"] = math.nextafter(interval["upper"], math.inf)
                elif filename == "h2-missing-boundary":
                    rows.pop()
                elif filename == "analysis_record":
                    rows["H2_intervals"][1]["k"] += 1
                else:
                    point = next(row for row in rows if row["boundary"] == "rails" and row["model"] == "synthetic-3")
                    point["passes"][1]["variance"] *= 2
                write_json(path, rows)
                result = self.cli()
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertEqual(result.stdout, "Exact reproduction of the registered words, answers and primary "
                                 "intervals failed, so Table [P1-PACKWIDE] is unavailable.\n")
                self.assertEqual(result.stderr, "")
                self.assertFalse(self.markdown.exists())
                path.write_text(before)

    def assert_path_error(self, result, path, diagnostic):
        self.assertEqual((result.returncode, result.stdout), (1, ""), result.stderr)
        self.assertIn(str(path), result.stderr)
        self.assertIn(diagnostic, result.stderr)

    def test_bad_paths_and_existing_markdown_are_cli_errors(self):
        self.fixture()
        for argument in ("analysis", "manifest", "source"):
            with self.subTest(argument=argument):
                path = self.root / f"absent-{argument}"
                self.assert_path_error(self.cli(**{argument: path}), path, "No such file or directory")
                self.assertFalse(self.markdown.exists())
        self.markdown.write_bytes(b"existing\n")
        (self.root / "h1.json").write_text("[]")  # The destination error takes precedence over a replay mismatch.
        self.assert_path_error(self.cli(), self.markdown, "already exists")
        self.assertEqual(self.markdown.read_bytes(), b"existing\n")

    def test_empty_released_records_are_cli_errors_not_the_refusal_sentence(self):
        self.fixture()
        for name in ("model_estimates", "h1", "moe", "h2"):
            path = self.root / f"{name}.json"
            released = path.read_bytes()
            for empty in ("[]", "{}"):
                with self.subTest(record=name, empty=empty):
                    path.write_text(empty)
                    self.assert_path_error(self.cli(), path, "has no primary gross rows")
                    self.assertFalse(self.markdown.exists())
            path.write_bytes(released)

    def test_input_key_value_and_import_errors_are_cli_errors(self):
        self.fixture()
        record_path = self.root / "analysis_record.json"
        record = json.loads(record_path.read_text())
        write_json(record_path, {key: value for key, value in record.items() if key != "H1_checks"})
        result = self.cli()
        self.assert_path_error(result, self.root, "'H1_checks'")
        self.assertIn(f"analysis {self.root},", result.stderr)
        invalid = json.loads(json.dumps(record))
        invalid["H2_intervals"][1]["k"] = "not an integer"
        write_json(record_path, invalid)
        self.assert_path_error(self.cli(), self.root, "invalid registered H2 family size")
        backend = self.source / "joulewise/bytes_analysis.py"
        backend.write_text("import synthetic_missing_x5_dependency\n")
        record["bytes_analysis_sha256"]["evaluating"] = hashlib.sha256(backend.read_bytes()).hexdigest()
        write_json(record_path, record)
        self.assert_path_error(self.cli(), self.source, "synthetic_missing_x5_dependency")
        self.assertFalse(self.markdown.exists())


FIGURE_SCRIPT = ROOT / "docs/paper/paper1/figures/build_trace_figure.py"
FIGURE_REFUSAL = "Figure 8 is unavailable because its inputs or output path did not match the requirements."
TABLE_CAPTION = ("Post hoc, descriptive, specified after review; second implementation only; not registered; "
                 "durations and the quantities computed from them are single-source and support no claim word. "
                 "(Appendix C, Phase attribution.)")
FIGURE_CAPTION = ("One run per model, chosen by position before any trace was drawn. The figure shows how the records "
                  "and the phase edges lie; it is not evidence that the assignment is right. "
                  "(Appendix C, Phase attribution.)")


class DeskToolsTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.archives = {pack: support.full_pack(self.root, pack, n=6) for pack in ("ALPHA", "BETA", "GAMMA")}
        self.primary_args = ["--alpha", self.archives["ALPHA"], "--beta", self.archives["BETA"]]

    def cli(self, script, *args):
        return subprocess.run([sys.executable, "-B", str(script), *map(str, args)],
                              cwd=self.root, capture_output=True, text=True)

    def runs(self, pack):
        return self.archives[pack] / "sources/claim-runs"

    def table_fixture(self):
        excluded = "fixture-decode-b03-b2"
        support.remove_member(self.archives["ALPHA"], excluded)
        support.bundle(self.runs("ALPHA"), "fixture-decode-r01", 10.1, prompt=42,
                       edges={"request": (1., 3.), "prefill": (1., 1.03125), "decode": (1.75, 3.)})
        for pack, power, end in (("ALPHA", 10.1, 2.375), ("BETA", 12.1, 2.5)):
            support.bundle(self.runs(pack), "fixture-prefill-p2048-r01", power, model=b5.MODELS[pack],
                           edges={"request": (1., 3.5), "prefill": (1., end), "decode": (end, 3.5)})
        for pack in ("ALPHA", "BETA"):
            for run in self.runs(pack).glob("fixture-*"):
                if pack == "ALPHA" and run.name == excluded:
                    continue
                metadata = p1_explore.read_json(run / "metadata.json")
                metadata["environment_admission"] = {"attempts": [{"attempt": 1}, {"attempt": 2}]}
                support.dump(run / "metadata.json", metadata)
                (run / "rich_telemetry_idle.jsonl").write_text("{}\n")
                # The first retained repeat has weighted idle 4 W. Others have 2 W.
                samples = [{"elapsed_ns": 1, "rail_sum_power_w": 1},
                           {"elapsed_ns": 3, "rail_sum_power_w": 5}] if run.name.endswith("-r01") else [
                               {"elapsed_ns": 1, "rail_sum_power_w": 2}]
                (run / "rich_telemetry_idle_attempt_2.jsonl").write_text(
                    "".join(json.dumps(sample) + "\n" for sample in samples))
        recompute = self.root / "recompute.json"
        status, recorded, _ = support.run_cli(self.archives, recompute, ("--member-detail",))
        self.assertEqual(status, 0)
        return recompute, recorded

    def test_table_uses_exact_registered_cohorts_durations_and_retained_idle_attempt(self):
        recompute, recorded = self.table_fixture()
        out, markdown = self.root / "table.json", self.root / "table.md"
        result = self.cli(SCRIPT, "phase-descriptives", *self.primary_args,
                          "--recompute", recompute, "--out", out, "--markdown", markdown)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, TABLE_CAPTION + "\n", ""))
        table = p1_explore.read_json(out)
        self.assertEqual(table["caption"], TABLE_CAPTION)
        self.assertIn(TABLE_CAPTION, markdown.read_text())
        self.assertEqual(len(table["cells"]), 4)
        for cell in table["cells"]:
            registered = recorded["reported_cells"][cell["cell_id"]]
            repeats = registered["kept_units"]["repeat"]
            quads = [f"{uid}-{position}" for uid in registered["kept_units"]["quad"]
                     for position in ("a1", "b1", "b2", "a2")]
            self.assertEqual(set(cell["kept_run_ids"]), set(repeats + quads))
            n = len(repeats + quads)
            extra_duration = {("ALPHA", "decode"): .25, ("ALPHA", "prefill"): .375, ("BETA", "prefill"): .5}
            duration = 1 + extra_duration.get((cell["pack"], cell["phase"]), 0) / n
            idle = statistics.fmean([4.] + [2.] * (n - 1))
            gross = registered["mean_j"]
            self.assertAlmostEqual(cell["mean_phase_duration_s"], duration)
            self.assertAlmostEqual(cell["mean_rail_power_w"], gross / duration)
            self.assertAlmostEqual(cell["idle_subtracted_rail_energy_j"], gross - idle * duration)
            if cell["phase"] == "decode":
                self.assertAlmostEqual(cell["decode_tokens_per_s"], 512 / duration)
            else:
                self.assertIsNone(cell["decode_tokens_per_s"])

    def test_table_refuses_changed_duration_cohort_and_keeps_existing_outputs(self):
        recompute, recorded = self.table_fixture()
        out, markdown = self.root / "table.json", self.root / "table.md"
        args = ["phase-descriptives", *self.primary_args, "--recompute", recompute,
                "--out", out, "--markdown", markdown]
        markdown.write_text("existing")
        result = self.cli(SCRIPT, *args)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, p1_explore.PHASE_REFUSAL + "\n", ""))
        self.assertFalse(out.exists())
        self.assertEqual(markdown.read_text(), "existing")
        markdown.unlink()
        timing = recorded["disclosures"]["scaled_allowance"]["reported_cells"]["df-ph-decode-qwen3-1p7b"]
        timing["kept_units"]["repeat"][0] = "unexpected-r01"
        support.dump(recompute, recorded)
        result = self.cli(SCRIPT, *args)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, p1_explore.PHASE_REFUSAL + "\n", ""))
        self.assertFalse(out.exists())
        self.assertFalse(markdown.exists())

    def assert_table_refuses(self, recompute):
        out, markdown = self.root / "table.json", self.root / "table.md"
        result = self.cli(SCRIPT, "phase-descriptives", *self.primary_args, "--recompute", recompute,
                          "--out", out, "--markdown", markdown)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, p1_explore.PHASE_REFUSAL + "\n", ""))
        self.assertFalse(out.exists())
        self.assertFalse(markdown.exists())

    def test_table_refuses_consistent_recompute_when_exclusions_omit_an_unexcluded_repeat(self):
        recompute, recorded = self.table_fixture()
        path = self.archives["ALPHA"] / "derived/exclusions.json"
        exclusions = p1_explore.read_json(path)
        cell_id = "df-ph-decode-qwen3-1p7b"
        cell = next(row for row in exclusions["cells"] if row["cell_id"] == cell_id)
        units = cell["kept_units"]
        omitted = units["repeat"].pop(0)
        self.assertNotIn(omitted, {row["run_id"] for row in exclusions["members_excluded"]})
        support.dump(path, exclusions)
        recorded["inputs"]["ALPHA"]["exclusions_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()

        energies = {rid: row["E_j"]["decode"] for rid, row in recorded["members"]["ALPHA"].items()
                    if "decode" in row["E_j"]}
        repeat_mean = statistics.fmean(energies[uid] for uid in units["repeat"])
        quad_mean = statistics.fmean(energies[f"{uid}-{position}"] for uid in units["quad"] for position in b5.POSITIONS)
        gross = .2 * repeat_mean + .8 * quad_mean
        n_r, n_b = len(units["repeat"]), len(units["quad"])
        timing = recorded["disclosures"]["scaled_allowance"]["reported_cells"][cell_id]
        for row in (recorded["reported_cells"][cell_id], timing):
            row.update(kept_units=units, n_r=n_r, n_b=n_b, n_bundles=n_r + 4 * n_b, mean_j=gross)
        timing.update(T_s=1., E_j=gross)
        support.dump(recompute, recorded)
        # The registered rows and digest agree. Only the roster derivation sees
        # that the omitted repeat was never excluded.
        self.assert_table_refuses(recompute)

    def test_table_refuses_when_kept_member_energy_does_not_reproduce_the_registered_mean(self):
        recompute, recorded = self.table_fixture()
        recorded["members"]["ALPHA"]["fixture-decode-r01"]["E_j"]["decode"] += 1
        support.dump(recompute, recorded)
        self.assert_table_refuses(recompute)

    def figure_fixture(self):
        args = list(self.primary_args)
        first = "fixture-prefill-p2048-r01"
        recompute = {"schema": b5.SCHEMA, "mode": "REGISTERED", "inputs": {}, "windows": {}}
        expected = {}
        for pack in ("ALPHA", "BETA"):
            selected = "fixture-prefill-p2048-r02" if pack == "ALPHA" else first
            # Verify selection follows L4 roster positions, not lexicographic
            # run IDs or the order of unit IDs in the exclusions.
            if pack == "BETA":
                path = self.archives[pack] / "derived/roster.json"
                roster = p1_explore.read_json(path)
                selected = "fixture-prefill-p2048-r03"
                members = roster["members"]
                a, b = [next(i for i, row in enumerate(members) if row["run_id"] == rid) for rid in (first, selected)]
                members[a], members[b] = members[b], members[a]
                support.dump(path, roster)
            association = {f"fixture-prefill-p2048-r{i:02}": "stream-001.jsonl" for i in range(1, 7)}
            if pack == "ALPHA":
                association[first] = None
                (self.runs(pack) / first / "power_trace.csv").unlink()
            index = self.root / f"{pack}-meter-index.json"
            support.dump(index, association)
            # Native placement uses cumulative elapsed time to get each end,
            # then subtracts that record's elapsed time to get its start.
            # At epoch scale, touching records can differ by one float ulp.
            records = []
            elapsed = 0.
            for i in range(37):
                length = (61_300_000 + 17_700_000 * ((7 * i) % 11)) / 1e9
                if records:
                    elapsed += length
                if pack == "BETA" and i == 16:
                    elapsed += .025  # A real gap must remain a separate subpath.
                end = EPOCH - .375 + elapsed
                records.append((end - length, end, 5. + ((5 * i) % 13)))
            edges = {"prefill": (EPOCH, EPOCH + .875), "decode": (EPOCH + .94, EPOCH + 3.125)}
            run = support.bundle(self.runs(pack), selected, model=b5.MODELS[pack], records=records,
                                 edges={**edges, "request": (EPOCH, EPOCH + 3.125)}, bop=.035)
            meter = self.root / f"{pack}-meter"
            meter_path = meter / "stream-001.jsonl"
            count = 330
            raw = stream_file(meter_path, lambda time: 22. if time < 2. else 31., count=count)
            offset = 125_000_000 if pack == "ALPHA" else -250_000_000
            rows = [json.loads(line) for line in meter_path.read_text().splitlines()]
            rows[0]["start_mono_ns"] -= offset
            rows[-1]["end_mono_ns"] -= offset
            meter_path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            # First sample is 0.625 s before prefill on the epoch clock.
            wall = EPOCH - .625 - (raw - offset) / 1e9
            span = .0009765625 if pack == "ALPHA" else .001953125
            m = .0021 if pack == "ALPHA" else .0033
            path = run / "metadata.json"
            metadata = p1_explore.read_json(path)
            metadata["uncertainty_evidence"]["clock_anchor"].update(
                wall_minus_monotonic_lower_s=wall - span / 2, wall_minus_monotonic_upper_s=wall + span / 2,
                wall_minus_monotonic_span_s=span, effective_clock_anchor_bound_s=m)
            support.dump(path, metadata)
            b_op = .045 if pack == "ALPHA" else .062
            exclusions = self.archives[pack] / "derived/exclusions.json"
            recompute["inputs"][pack] = {"claim_usable": True,
                                         "exclusions_sha256": hashlib.sha256(exclusions.read_bytes()).hexdigest()}
            recompute["windows"][pack] = {"b_op_s": b_op}
            rails = [(a - EPOCH, b - EPOCH, p) for a, b, p in records]
            dots = [float(Fraction(i, 50) - Fraction(5, 8)) for i in range(count)]
            expected[pack] = {"rails": rails, "intervals": [edge - EPOCH for pair in edges.values() for edge in pair],
                              "g": b_op + span, "m": m,
                              "dots": [t for t in dots if rails[0][0] <= t <= rails[-1][1]]}
            args.extend((f"--{pack.lower()}-meter-index", index, f"--{pack.lower()}-meter-dir", meter))
        recompute_path = self.root / "figure-recompute.json"
        support.dump(recompute_path, recompute)
        return args, recompute_path, expected

    def test_select_only_and_render_share_choices_and_verbatim_caption(self):
        args, recompute, _ = self.figure_fixture()
        result = self.cli(FIGURE_SCRIPT, *args, "--recompute", self.root / "absent.json", "--select-only")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertIn("Qwen3-1.7B-4bit: fixture-prefill-p2048-r02 (position 31, stream-001.jsonl)", result.stdout)
        self.assertIn("Qwen3-8B-4bit: fixture-prefill-p2048-r03 (position 30, stream-001.jsonl)", result.stdout)
        out = self.root / "figure.svg"
        rendered = self.cli(FIGURE_SCRIPT, *args, "--recompute", recompute, "--out", out)
        self.assertEqual((rendered.returncode, rendered.stderr), (0, ""))
        self.assertTrue(rendered.stdout.startswith(result.stdout + FIGURE_CAPTION))
        self.assertIn("fixture-prefill-p2048-r01 had no meter stream.", rendered.stdout)
        svg = ElementTree.parse(out).getroot()
        self.assertIn(FIGURE_CAPTION, svg.find("{http://www.w3.org/2000/svg}desc").text)

    def test_figure_draws_clock_aligned_steps_and_distinct_timing_bounds(self):
        args, recompute, expected = self.figure_fixture()
        out = self.root / "figure.svg"
        result = self.cli(FIGURE_SCRIPT, *args, "--recompute", recompute, "--out", out)
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        svg = ElementTree.parse(out).getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        x_min = min(panel["rails"][0][0] for panel in expected.values())
        x_max = max(panel["rails"][-1][1] for panel in expected.values())
        seconds_per_pixel = (x_max - x_min) / (742 - 78)

        def time_of(x):
            return x_min + (float(x) - 78) * seconds_per_pixel

        paths = svg.findall("s:path[@class='rail']", ns)[1:]  # Omit the legend.
        self.assertEqual(len(paths), 2)
        for i, (pack, witness) in enumerate(expected.items()):
            with self.subTest(pack=pack):
                top, bottom = 100 + 278 * i, 288 + 278 * i
                rail_max = max(power for _, _, power in witness["rails"])
                commands = re.findall(r"([A-Za-z])([^A-Za-z]*)", paths[i].get("d"))
                self.assertTrue(all(command in "MVH" for command, _ in commands), commands)
                starts = sum(command == "M" for command, _ in commands)
                self.assertEqual(starts, 1 if pack == "ALPHA" else 2)
                self.assertEqual(sum(command == "V" for command, _ in commands), len(witness["rails"]) - starts)
                segments = []
                for command, operands in commands:
                    if command == "M":
                        x, y = map(float, operands.split())
                    elif command == "V":
                        y = float(operands)
                    else:
                        end = float(operands)
                        segments.append((time_of(x), time_of(end), (bottom - y) * rail_max / (bottom - top)))
                        x = end
                self.assertTrue(any(a != b and abs(a - b) <= math.ulp(EPOCH)
                                    for (_, a, _), (b, _, _) in zip(witness["rails"], witness["rails"][1:])))
                for actual, expected_rail in zip(segments, witness["rails"], strict=True):
                    for measured, target, delta in zip(actual, expected_rail, (2e-6, 2e-6, 1e-3), strict=True):
                        self.assertAlmostEqual(measured, target, delta=delta)

                dots = [time_of(e.get("cx")) for e in svg.findall("s:circle[@class='meter']", ns)
                        if top <= float(e.get("cy")) <= bottom]
                for actual, expected_dot in zip(dots, witness["dots"], strict=True):
                    self.assertAlmostEqual(actual, expected_dot, delta=2e-6)

                bands = [e for e in svg.findall("s:rect[@class='g']", ns) if e.get("y") == str(top)]
                brackets = [match for e in svg.findall("s:path[@class='m']", ns)
                            if (match := re.fullmatch(r"M([\d.]+) (\d+)v8H([\d.]+)v-8", e.get("d")))
                            and int(match[2]) == bottom + 4]
                for edge, band, bracket in zip(witness["intervals"], bands, brackets, strict=True):
                    width = float(band.get("width"))
                    self.assertAlmostEqual(width * seconds_per_pixel / 2, witness["g"], delta=1e-6)
                    self.assertAlmostEqual(time_of(float(band.get("x")) + width / 2), edge, delta=2e-6)
                    lo, hi = time_of(bracket[1]), time_of(bracket[3])
                    self.assertAlmostEqual((hi - lo) / 2, witness["m"], delta=1e-6)
                    self.assertAlmostEqual((hi + lo) / 2, edge, delta=2e-6)

    def test_figure_refuses_an_unbound_recompute(self):
        args, recompute, _ = self.figure_fixture()
        old = p1_explore.read_json(recompute)
        old["inputs"]["BETA"]["exclusions_sha256"] = "wrong"
        support.dump(recompute, old)
        out = self.root / "figure.svg"
        result = self.cli(FIGURE_SCRIPT, *args, "--recompute", recompute, "--out", out)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, FIGURE_REFUSAL + "\n", ""))
        self.assertFalse(out.exists())

    def test_selected_trace_mismatch_refuses_without_retrying_another_repeat(self):
        args, recompute, _ = self.figure_fixture()
        (self.runs("ALPHA") / "fixture-prefill-p2048-r02" / "power_trace.csv").unlink()
        out = self.root / "figure.svg"
        result = self.cli(FIGURE_SCRIPT, *args, "--recompute", recompute, "--out", out)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, FIGURE_REFUSAL + "\n", ""))
        self.assertFalse(out.exists())
        self.assertEqual(self.cli(FIGURE_SCRIPT, *args, "--select-only").returncode, 0)

if __name__ == "__main__":
    unittest.main()
