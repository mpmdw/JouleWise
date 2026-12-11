"""Synthetic export-to-stage-2 checks for the BYTES post hoc comparison."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from joulewise import bytes_analysis as ba
from joulewise.reduce import reduce_bundle
from scripts import bytes_posthoc_rule_sensitivity as sensitivity
from tests.test_bytes_analysis import archive_campaign, cli_stage_chain

ROOT = Path(__file__).resolve().parents[1]
TARGET = "Qwen3-30B-A3B-4bit"
PASS2 = tuple(f"bytes-s{i}-p2" for i in range(1, 7))


def _primary(row):
    return row["basis"] == "gross primary" and row["selection"] == "primary"


def _rails_points(records, manifest):
    return [p for p in ba.combine_passes(ba.reduce_models(records, manifest, boundaries=("rails",)))
            if _primary(p)]


def _place_near_edge(root, manifest):
    """Set per-run mock rails energy so the bytes envelopes straddle one edge."""
    fit = ba.load_records(root / "export", manifest, stage="fit")
    held = ba.load_records(root / "export", manifest, stage="heldout")
    smaller = {**manifest, "models": [m for m in manifest["models"] if m["model"] != ba.DROPPABLE_MODEL]}
    target = [row for row in held if row["model"] == TARGET]
    archive = Path(next(s["archive"] for s in manifest["sessions"] if s["session_id"] == target[0]["session_id"]))

    def trial(row):
        # Each stratum alternates independently and all members of a quad agree.
        # 2 J is a fixture spread, chosen to make h dominate the rails B.
        return {**row, "rails_j": row["rails_j"] + (2.0 if int(row["unit_id"]) % 2 else -2.0)}

    trials = [trial(row) for row in target]
    overlaps = []
    for roster in (manifest, smaller):
        fit_lines = ba.freeze_lines(_rails_points(fit, roster))
        [point] = _rails_points(trials, roster)
        prediction = ba.h1_point(fit_lines, point)["checks"][0]
        overlaps.append((prediction["prediction_upper"] - prediction["measured_lower"]) * ba.DECODE_STEPS)
    # Center the measured lower edge between the two bytes prediction upper
    # edges after allowing for each roster's measured half-width.
    shift = sum(overlaps) / 2
    for row in trials:
        run_id = row["run_id"]
        bundle = archive / "sources/claim-runs" / run_id
        trace = bundle / "power_trace.csv"
        with trace.open(newline="") as handle:
            samples = list(csv.DictReader(handle))
        power = (row["rails_j"] + shift) / row["duration_s"]
        for sample in samples:
            sample["power_w"] = power
        with trace.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, list(samples[0]))
            writer.writeheader()
            writer.writerows(samples)
        energy = reduce_bundle(bundle).to_dict()["phase_energy_j"]["decode"]
        stored = archive / "withheld/reductions" / (run_id + ".summary_metrics.rereduced.json")
        summary = ba.read_json(stored)
        summary["phase_energy_j"]["decode"] = energy
        summary["energy_anchor_shift_envelopes"]["/phase_energy_j/decode"].update(
            point_j=energy, lower_j=energy, upper_j=energy)
        stored.write_text(json.dumps(summary) + "\n")


def _args(root):
    return ["--export", str(root / "export"), "--manifest", str(root / "manifest.json"),
            "--key-dir", str(root / "released-keys/bytes/blinding"),
            "--predictions", str(root / "stage1/predictions.json"), "--out-dir", str(root / "sensitivity")]


def _add_battery_plateau(manifest):
    """Put the same interior battery discharge into every target decode."""
    session = next(s for s in manifest["sessions"] if s["session_id"] == "bytes-s2-p1")
    archive = Path(session["archive"])
    spans = []
    for bundle in sorted((archive / "sources/claim-runs").glob("qwen3-30b-a3b-4bit-*")):
        events = [json.loads(line) for line in (bundle / "events.jsonl").read_text().splitlines()]
        start, end = ba._event_span(events, "decode", ba.read_json(bundle / "metadata.json"))
        # The fixture's 200 ms polling makes the lag window 2.2 s. Start
        # after it and stop before decode ends to keep this plateau off the edges.
        spans.append((start + 2_400_000_000, end - 400_000_000))
    if len(spans) != 50:
        raise AssertionError("synthetic plateau needs all 50 target runs")
    path = archive / "sources/night-custody/hazards/meter/stream-001.jsonl"
    batches = [json.loads(line) for line in path.read_text().splitlines()]
    for batch in batches:
        if batch["k"] == "b" and any(start <= batch["rx"] < end for start, end in spans):
            # 2,000 mA × 12,774 mV is 25.548 W. Over about 2.8 s this
            # adds about 71.5 J per run, comfortably beyond the synthetic H1 edge.
            batch["smc"]["B0AC"] = -2000
    path.write_text("".join(json.dumps(batch) + "\n" for batch in batches))


def _run_world(root, *, battery):
    manifest = archive_campaign(root, non_claim=False, subpack_sessions=True, uncollected_sessions=PASS2,
                                release="none" if battery else "all",
                                battery_assist=battery, battery_reference_assist=battery)
    if battery:
        _add_battery_plateau(manifest)
    else:
        _place_near_edge(root, manifest)
        shutil.rmtree(root / "released-keys/bytes/blinding")
    official = cli_stage_chain(root, manifest)
    cmd = [sys.executable, "-B", str(ROOT / "scripts/bytes_posthoc_rule_sensitivity.py"), *_args(root)]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(result.stderr)
    out = root / "sensitivity"
    report = ba.read_json(out / (sensitivity.STEM + ".json"))
    with (out / (sensitivity.STEM + ".tsv")).open(newline="") as handle:
        printed = list(csv.DictReader(handle, delimiter="\t"))
    return official, report, printed


class SensitivityCampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory(prefix="bytes-rule-sensitivity-")
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        cls.official, cls.report, cls.printed = _run_world(cls.root / "meter-and-edge", battery=False)

    def test_registered_matches_frozen_stage2_words_and_printed_values(self):
        expected = {(r["model"], r["boundary"]): r for r in ba.read_json(self.official / "h1.json")
                    if _primary(r) and r["role"] == "heldout" and not r["description_only"]}
        rows = [r for r in self.printed if r["variant"] == "registered" and r["row"] == "H1"]
        self.assertEqual(len(rows), 21)
        for row in rows:
            frozen = expected[row["model"], row["boundary"]]
            self.assertEqual(row["word"], frozen["word"])
            for check in frozen["checks"]:
                self.assertEqual(row["measured"], "{measured:.6f} [{measured_lower:.6f}, {measured_upper:.6f}]"
                                 .format(**check))
                self.assertEqual(row[check["hypothesis"]],
                                 "{predicted:.6f} [{prediction_lower:.6f}, {prediction_upper:.6f}]".format(**check))
                self.assertEqual(row[check["hypothesis"] + "_consistent"], str(check["consistent"]))
                self.assertEqual(row[check["hypothesis"] + "_log_ratio"], f"{check['log_ratio']:.4f}"
                                 if check["log_ratio"] is not None else check["log_status"])
        registered = self.report["variants"]["registered"]
        expected_moe = {r["boundary"]: r["answer"] for r in ba.read_json(self.official / "moe.json") if _primary(r)}
        self.assertEqual({r["boundary"]: r["result"]["answer"] for r in registered["moe"]}, expected_moe)

    def test_zero_battery_is_identical_at_every_boundary(self):
        variants = self.report["variants"]
        self.assertEqual(variants["A"], variants["registered"])
        self.assertEqual(variants["A+B"], variants["B"])

    def test_roster_changes_a_verdict_with_a_registered_margin(self):
        variants = self.report["variants"]
        result = variants["B"]
        self.assertEqual(result["h1_checks_per_boundary"], 18)
        self.assertEqual(result["h2_primary_intervals"], {"rails": 8, "DC input": 8, "rest": 10})
        self.assertEqual(result["h1_words_compared"], 18)
        self.assertEqual([r["result"]["status"] for r in result["h1"] if r["model"] == ba.DROPPABLE_MODEL],
                         ["dropped"] * 3)
        [edge] = [r for r in result["h1"] if r["boundary"] == "rails" and r["model"] == TARGET]
        self.assertEqual((edge["registered"]["word"], edge["result"]["word"]), ("bytes", "neither"))
        for side, sign in (("registered", -1), ("result", 1)):
            check = next(c for c in edge[side]["checks"] if c["hypothesis"] == "bytes")
            # Registration §12 energies agree within 1% of h+B. In J/decode
            # pass the larger of the two intervals' half-widths sets the bar.
            half_width = max(check["measured_upper"] - check["measured_lower"],
                             check["prediction_upper"] - check["prediction_lower"]) / 2
            gap = sign * (check["measured_lower"] - check["prediction_upper"])
            self.assertGreater(gap, .01 * half_width)

    def test_battery_changes_dc_or_remainder_and_preserves_every_rails_word(self):
        _, report, _ = _run_world(self.root / "battery", battery=True)
        variants = report["variants"]
        self.assertTrue(report["rails_meter_only_verified"])
        self.assertFalse(any(r["word_changed"] for r in variants["A"]["h1"] if r["boundary"] == "rails"))
        self.assertEqual([r["result"] for r in variants["A+B"]["h1"] if r["boundary"] == "rails"],
                         [r["result"] for r in variants["B"]["h1"] if r["boundary"] == "rails"])
        self.assertTrue(any(r["word_changed"] for r in variants["A"]["h1"] if r["boundary"] != "rails"))
        print("SYNTHETIC comparison", json.dumps({
            name: {"h1_words_compared": data["h1_words_compared"], "h1_words_changed": data["h1_words_changed"],
                   "moe": {row["boundary"]: row["result"]["answer"] for row in data["moe"]},
                   "h1_changes": [{"model": row["model"], "boundary": row["boundary"],
                                   "registered": row["registered"]["word"], "result": row["result"]["word"]}
                                  for row in data["h1"] if row["word_changed"]]}
            for name, data in variants.items()}), flush=True)


class DigestTests(unittest.TestCase):
    def test_modified_copy_refuses_before_inputs_are_opened(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "joulewise").mkdir()
            script = root / "scripts/bytes_posthoc_rule_sensitivity.py"
            shutil.copyfile(Path(sensitivity.__file__), script)
            module = root / "joulewise/bytes_analysis.py"
            module.write_bytes(Path(ba.__file__).read_bytes() + b"\nraise AssertionError('executed changed module')\n")
            result = subprocess.run([sys.executable, "-B", str(script), *_args(root)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("SHA-256 differs from registration section 13", result.stderr)
            self.assertFalse((root / "sensitivity").exists())


if __name__ == "__main__":
    unittest.main()
