"""Synthetic export-to-stage-2 checks for the BYTES post hoc comparison."""
import copy
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from joulewise import bytes_analysis as ba
from joulewise.analysis_engine.distributions import student_t_quantile
from joulewise.b6 import blinding
from joulewise.external import km003c_parse as kp
from joulewise.reduce import reduce_bundle
from scripts import bytes_posthoc_rule_sensitivity as sensitivity
from scripts import b6_release_subset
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
            "--key-dir", str(root / "heldout-keys"), "--fit-key-dir", str(root / "fit-keys"),
            "--predictions", str(root / "stage1/predictions.json"), "--released-stage2", str(root / "out"),
            "--out-dir", str(root / "sensitivity")]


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


def _edit_polls(manifest, edit, *, bundles=None, lead_ns=0, tail_ns=0, reference=False):
    """Apply edit(smc) to battery polls: all of them, or those inside the named runs' decodes."""
    for session in manifest["sessions"]:
        archive = Path(session["archive"])
        path = archive / "sources/night-custody/hazards/meter/stream-001.jsonl"
        if not path.is_file():
            continue
        spans = None
        if bundles is not None:
            spans = []
            for bundle in sorted((archive / "sources/claim-runs").glob(bundles)):
                events = [json.loads(line) for line in (bundle / "events.jsonl").read_text().splitlines()]
                metadata = ba.read_json(bundle / "metadata.json")
                start, end = (ba._request_span(events, metadata) if reference else
                              ba._event_span(events, "decode", metadata))
                spans.append((start + lead_ns, end + tail_ns))
        batches = [json.loads(line) for line in path.read_text().splitlines()]
        for batch in batches:
            if batch["k"] == "b" and batch.get("smc") and (
                    spans is None or any(start <= batch["rx"] < end for start, end in spans)):
                edit(batch["smc"])
        path.write_text("".join(json.dumps(batch) + "\n" for batch in batches))


def _add_fit_battery(manifest):
    # 1,500 mA x 12,774 mV is 19.161 W from 0.4 s after one fit model's decode
    # start to 0.6 s after its end: a signed term and an end-edge allowance on a fit cell.
    _edit_polls(manifest, lambda smc: smc.update(B0AC=-1500), bundles="qwen3-8b-4bit-*",
                lead_ns=400_000_000, tail_ns=600_000_000)


def _release_separate_keys(root, manifest):
    """Copy the reference and each stage's model factors into fresh native releases."""
    dirs = []
    for model in manifest["models"]:
        run_id = (model["model"] + "-0").lower().replace(".", "-")
        source = next(path for session in manifest["sessions"] if (
            path := Path(session["archive"]) / "sources/claim-runs" / run_id / "config.json").is_file())
        target = root / "configs" / model["model"]
        target.mkdir(parents=True)
        shutil.copyfile(source, target / "run.json")
        dirs.append(str(target.relative_to(root)))
    registration = root / "registrations/bytes/registration.json"
    registration.parent.mkdir(parents=True)
    registration.write_text(json.dumps({"pack_id": "bytes", "blinding_group": "bytes",
                                        "modules": [{"config_dirs": dirs}]}))
    # This sealed-tree helper requires a Git hash for synthetic held-out release.
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    for stage in ("fit", "heldout"):
        keys = ["neg8_reference", *(m["config_key"] for m in manifest["models"] if m["role"] == stage)]
        b6_release_subset.release(root / "private-keys", "bytes", root / "registrations", root,
                                  keys, stage, root / (stage + "-keys"), commit if stage == "heldout" else None)


def _run_world(root, *, battery, extra=None):
    manifest = archive_campaign(root, non_claim=False, subpack_sessions=True, uncollected_sessions=PASS2,
                                release="none" if battery else "all",
                                battery_assist=battery, battery_reference_assist=battery)
    if battery:
        _add_battery_plateau(manifest)
        if extra is not None:
            extra(manifest)
    else:
        _place_near_edge(root, manifest)
        shutil.rmtree(root / "released-keys/bytes/blinding")
    official = cli_stage_chain(root, manifest)
    _release_separate_keys(root, manifest)
    cmd = [sys.executable, "-B", str(ROOT / "scripts/bytes_posthoc_rule_sensitivity.py"), *_args(root)]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(result.stderr)
    out = root / "sensitivity"
    report = ba.read_json(out / (sensitivity.STEM + ".json"))
    with (out / (sensitivity.STEM + ".tsv")).open(newline="") as handle:
        printed = list(csv.DictReader(handle, delimiter="\t"))
    return official, report, printed


def _replay_synthetic_release(world, release, out):
    cmd = [sys.executable, "-B", str(ROOT / "scripts/bytes_posthoc_rule_sensitivity.py"),
           *_args(world), "--released-stage2", str(release), "--out-dir", str(out)]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    report = ba.read_json(out / (sensitivity.STEM + ".json")) if out.is_dir() else {}
    return result, report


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
        self.assertTrue(self.report["registered_matches_released_stage2"])
        expected_moe = {r["boundary"]: r["answer"] for r in ba.read_json(self.official / "moe.json") if _primary(r)}
        self.assertEqual({r["boundary"]: r["result"]["answer"] for r in registered["moe"]}, expected_moe)

    def test_zero_battery_is_identical_at_every_boundary(self):
        variants = self.report["variants"]
        for lhs, rhs in (("A", "registered"), ("A+B", "B")):
            for table in ("h1", "moe"):
                self.assertEqual(variants[lhs][table], variants[rhs][table])

    def test_variant_labels_disclose_the_rules_and_conditional_h2_divisors(self):
        expected = {
            "registered": "Registered",
            "A": "A: DC input from the meter alone (no battery term, battery edge allowance or battery-reading requirement)",
            "B": ("B: Qwen3-8B-8bit dropped (H1 family 18 per boundary; H2 divisors as available; "
                  "8, 8, 10 when every interval is available)"),
            "A+B": "A+B: both",
        }
        self.assertEqual({name: variant["description"] for name, variant in self.report["variants"].items()}, expected)
        for row in self.printed:
            self.assertEqual(row["variant_description"], expected[row["variant"]])

    def test_roster_changes_a_verdict_with_a_registered_margin(self):
        variants = self.report["variants"]
        result = variants["B"]
        self.assertEqual(result["h1_checks_per_boundary"], 18)
        self.assertEqual(result["h2_primary_intervals"], {"rails": 8, "DC input": 8, "rest": 10})
        self.assertEqual(result["h1_words_compared"], 18)
        self.assertEqual(result["h1_words_on_one_line_only"], 3)
        self.assertEqual(result["h1_words_changed"], sum(r["word_changed"] is True for r in result["h1"]))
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


    def test_variant_a_equals_the_same_campaign_recorded_with_no_battery_current(self):
        def twin(manifest):
            _add_fit_battery(manifest)
            _edit_polls(manifest, lambda smc: smc.update(B0AC=0))

        def run_twin(name, extra):
            # Exact replay needs the same blinding arithmetic on each twin's
            # reference exports. Keep real/native keys random outside this fixture.
            rng = random.Random(1100)
            with patch.object(blinding, "_draw", side_effect=lambda bounds: rng.uniform(*bounds)):
                return _run_world(self.root / name, battery=True, extra=extra)[1]

        discharging = run_twin("fit-battery", _add_fit_battery)
        silent = run_twin("fit-battery-zeroed", twin)

        def results(report, name):
            data = report["variants"][name]
            return [row["result"] for row in data["h1"]], [row["result"] for row in data["moe"]]

        # Same meter stream, same code: every word, interval and answer is bit-identical.
        self.assertEqual(results(discharging, "A"), results(silent, "registered"))
        self.assertEqual(results(discharging, "A+B"), results(silent, "B"))
        # The fixture reaches the fit lines: the committed DC-input bytes line carries the
        # battery term and the meter-only line does not.
        for row in discharging["variants"]["A"]["h1"]:
            if row["boundary"] == "DC input":
                self.assertNotEqual(row["registered"]["checks"][0]["predicted"], row["result"]["checks"][0]["predicted"])

    def test_roster_rebuilds_the_fit_corners_at_k_18(self):
        world = self.root / "meter-and-edge"
        manifest = ba.read_json(world / "manifest.json")
        fit = [p for p in ba.read_json(world / "stage1/predictions.json")["fit_points"] if _primary(p)]
        rows = {(r["model"], r["boundary"]): r["result"] for r in self.report["variants"]["B"]["h1"]}
        compared = 0
        for boundary in ba.BOUNDARIES:
            points = []
            for point in (p for p in fit if p["boundary"] == boundary):
                cells = [c for c in point["passes"] if c["status"] == "computed"]
                # Sealed section 7 item 3 and section 10: only the t quantile depends on k.
                h = sum(c["h_j"] * student_t_quantile(1 - .05 / (2 * 18), c["df"]) /
                        student_t_quantile(1 - .05 / (2 * 21), c["df"]) for c in cells) / len(cells)
                points.append({**point, "lower": (point["mean_j"] - h - point["B_j"]) / ba.DECODE_STEPS,
                               "upper": (point["mean_j"] + h + point["B_j"]) / ba.DECODE_STEPS})
            lines = ba.freeze_lines(points)
            for model in manifest["models"]:
                if model["role"] != "heldout" or model["model"] == ba.DROPPABLE_MODEL:
                    continue
                x = {"bytes": (model["W_bytes"] + model["KV_bytes"]) / 1e9, "resident": model["R_bytes"] / 1e9}
                for check in rows[model["model"], boundary]["checks"]:
                    if check["hypothesis"] not in x:
                        continue
                    corners = [ba.predict(c, x[check["hypothesis"]]) for c in lines[check["hypothesis"]]["corners"]]
                    for mine, theirs in ((min(corners), check["prediction_lower"]), (max(corners), check["prediction_upper"])):
                        # Two programs: 1e-6 relative (registration section 12 has no half-width for an envelope edge).
                        self.assertLessEqual(abs(mine - theirs), 1e-6 * max(abs(mine), abs(theirs)))
                        compared += 1
        self.assertEqual(compared, 3 * 6 * 2 * 2)

    def test_tampered_commitment_is_refused(self):
        world = self.root / "meter-and-edge"
        path = world / "tampered/predictions.json"
        path.parent.mkdir()
        frozen = ba.read_json(world / "stage1/predictions.json")
        point = next(p for p in frozen["fit_points"] if _primary(p) and p["boundary"] == "rails")
        point["e"] *= 2  # Exactly a 1/2 relative difference using the larger value.
        raw = (json.dumps(frozen, sort_keys=True, indent=2) + "\n").encode()
        path.write_bytes(raw)
        path.with_suffix(".sha256").write_text(hashlib.sha256(raw).hexdigest() + "\n")
        args = _args(world)
        args[args.index("--predictions") + 1] = str(path)
        args[args.index("--out-dir") + 1] = str(world / "tampered/out")
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/bytes_posthoc_rule_sensitivity.py"), *args],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("primary fit replay does not match the registered commitment", result.stderr)
        self.assertIn("fit_points[0].e", result.stderr)
        self.assertIn("largest relative difference 0.5", result.stderr)
        self.assertFalse((world / "tampered/out").exists())


    def test_release_mismatch_writes_differences_and_exits_nonzero(self):
        world = self.root / "meter-and-edge"
        release = world / "mismatching-release"
        release.mkdir()
        h1 = ba.read_json(self.official / "h1.json")
        cell = next(r for r in h1 if _primary(r) and r["role"] == "heldout" and not r["description_only"])
        cell["checks"][0]["prediction_upper"] *= 2  # Exact comparison reports a relative difference of 1/2.
        (release / "h1.json").write_text(json.dumps(h1))
        moe = ba.read_json(self.official / "moe.json")
        next(r for r in moe if _primary(r))["answer"] = "missing"
        (release / "moe.json").write_text(json.dumps(moe))
        out = world / "wrong-release-out"
        args = _args(world)
        args[args.index("--released-stage2") + 1] = str(release)
        args[args.index("--out-dir") + 1] = str(out)
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/bytes_posthoc_rule_sensitivity.py"), *args],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn(sensitivity.RELEASE_MISMATCH, result.stderr)
        report = ba.read_json(out / (sensitivity.STEM + ".json"))
        self.assertFalse(report["registered_matches_released_stage2"])
        h1_diff, moe_diff = report["released_stage2_differences"]
        self.assertEqual(h1_diff["first_differing_field"], "checks[0].prediction_upper")
        self.assertEqual(h1_diff["largest_relative_difference"], .5)
        self.assertEqual(report["released_stage2_largest_relative_difference"], .5)
        self.assertEqual(moe_diff["first_differing_field"], "answer")
        with (out / (sensitivity.STEM + ".tsv")).open(newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        self.assertTrue(rows)
        self.assertTrue(all(sensitivity.RELEASE_MISMATCH in row["label"] for row in rows))

    def test_release_with_rows_removed_is_a_mismatch(self):
        world = self.root / "meter-and-edge"
        release = world / "release-with-rows-removed"
        shutil.copytree(self.official, release)
        h1 = ba.read_json(release / "h1.json")
        removed = [r for r in h1 if _primary(r) and r["role"] == "heldout"
                   and not r["description_only"] and r["boundary"] == "rails"]
        self.assertTrue(removed)
        (release / "h1.json").write_text(json.dumps([r for r in h1 if r not in removed]))
        result, report = _replay_synthetic_release(world, release, world / "removed-rows-out")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(report["registered_matches_released_stage2"])
        self.assertEqual({(r["model"], r["boundary"], r["reason"]) for r in report["released_stage2_differences"]},
                         {(r["model"], r["boundary"], "row coverage differs") for r in removed})

    def test_release_mismatch_in_last_interval_digit_is_exact(self):
        world = self.root / "meter-and-edge"
        release = world / "last-digit-release"
        shutil.copytree(self.official, release)
        h1 = ba.read_json(release / "h1.json")
        cell = next(r for r in h1 if _primary(r) and r["role"] == "heldout" and not r["description_only"])
        # The TSV prints interval endpoints to six decimals.
        cell["checks"][0]["prediction_upper"] += 1e-6
        (release / "h1.json").write_text(json.dumps(h1))
        result, report = _replay_synthetic_release(world, release, world / "last-digit-out")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(report["registered_matches_released_stage2"])
        [difference] = report["released_stage2_differences"]
        self.assertEqual((difference["model"], difference["boundary"], difference["first_differing_field"]),
                         (cell["model"], cell["boundary"], "checks[0].prediction_upper"))

    def test_no_withheld_rows_resolved_is_an_error(self):
        world = self.root / "meter-and-edge"
        export = world / "export-without-withheld"
        shutil.copytree(world / "export", export)
        for path in export.rglob("*.session.json"):
            sidecar = ba.read_json(path)
            if withheld := sidecar.get("blinding", {}).get("withheld"):
                withheld["path"] = "missing-withheld.csv"
                path.write_text(json.dumps(sidecar))
        args = _args(world)
        out = world / "without-withheld-out"
        args[args.index("--export") + 1] = str(export)
        args[args.index("--out-dir") + 1] = str(out)
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/bytes_posthoc_rule_sensitivity.py"), *args],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        report = ba.read_json(out / (sensitivity.STEM + ".json"))
        self.assertFalse(report["registered_matches_released_stage2"])
        self.assertTrue(any(d.get("reason") == "no held-out H1 words resolved; 0 compared"
                            for d in report["released_stage2_differences"]))

    def test_variant_a_needs_no_battery_reading(self):
        def blank_one_quad(manifest):
            # Four decodes of one held-out quad lose their SMC battery fields; the meter samples stay.
            _edit_polls(manifest, lambda smc: smc.clear(), bundles="qwen3-14b-4bit-2[2-5]")
            session = next(s for s in manifest["sessions"] if s["session_id"] == "bytes-s3-p1")
            _edit_polls({**manifest, "sessions": [session]}, lambda smc: smc.clear(),
                        bundles="neg8-start-0", reference=True)

        world = self.root / "no-battery-reading"
        _, report, _ = _run_world(world, battery=True, extra=blank_one_quad)
        for name in ("A", "A+B"):
            self.assertEqual(report["variants"][name]["runs_dc_availability_changed"], 4)
            self.assertEqual(report["variants"][name]["references_dc_availability_changed"], 1)
        self.assertTrue(report["registered_matches_released_stage2"])
        manifest = ba.read_json(world / "manifest.json")
        records = [sensitivity._load(ba, [world / "export"], manifest, world / "heldout-keys",
                                     fit_key_dir=world / "fit-keys", meter_only=a)[1] for a in (False, True)]
        run_id = "qwen3-14b-4bit-22"
        registered, meter = [next(r for r in rows if r["run_id"] == run_id) for rows in records]
        self.assertIsNone(registered["meter"])
        self.assertEqual(registered["meter_unavailable_reason"], "battery reading missing")
        archive = Path(next(s["archive"] for s in manifest["sessions"] if s["session_id"] == meter["session_id"]))
        bundle = archive / "sources/claim-runs" / run_id
        events = [json.loads(line) for line in (bundle / "events.jsonl").read_text().splitlines()]
        start, end = ba._event_span(events, "decode", ba.read_json(bundle / "metadata.json"))
        stream = kp.parse(archive / "sources/night-custody/hazards/meter/stream-001.jsonl")
        offset = kp.raw_offset_ns(stream)
        watts = [w for ns, w in zip(stream.host_ns, stream.watts) if start + offset <= ns < end + offset]
        independent = math.fsum(watts) / len(watts) * (end - start) / 1e9
        # Independent integration uses the review's 1e-6 relative bar.
        self.assertTrue(math.isclose(meter["meter"]["gross_j"], independent, rel_tol=1e-6))


class CommittedLinesUnavailableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory(prefix="bytes-no-dc-lines-")
        cls.addClassCleanup(directory.cleanup)
        cls.world = Path(directory.name) / "no-dc-lines"
        cls.official, cls.report, cls.printed = _run_world(cls.world, battery=True, extra=lambda manifest: _edit_polls(
            manifest, lambda smc: smc.clear(), bundles="qwen3-1-7b-4bit-*"))

    def test_release_without_dc_lines_matches_and_a_restores_the_words(self):
        # Every decode of one fit model loses its SMC fields: the registered DC-input and
        # rest fit cells have no units, the committed lines there are None, and stage 2
        # writes no H1 row for those held-out cells. The release still matches exactly.
        self.assertTrue(self.report["registered_matches_released_stage2"])
        self.assertEqual(self.report["released_stage2_differences"], [])
        for name in ("A", "A+B"):
            counts = self.report["variants"][name]["h1_words_by_boundary"]
            held = self.report["variants"][name]["h1_checks_per_boundary"] // 3
            self.assertEqual(counts["DC input"]["word_on_one_line_only"], held)

    def test_exempt_boundary_with_released_h1_rows_is_a_mismatch(self):
        release = self.world / "release-with-unexpected-h1"
        shutil.copytree(self.official, release)
        h1 = ba.read_json(release / "h1.json")
        rails = next(r for r in h1 if _primary(r) and r["role"] == "heldout" and not r["description_only"])
        (release / "h1.json").write_text(json.dumps([*h1, {**rails, "boundary": "DC input"}]))
        result, report = _replay_synthetic_release(self.world, release, self.world / "unexpected-h1-out")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(report["registered_matches_released_stage2"])
        self.assertEqual([(r["boundary"], r["reason"]) for r in report["released_stage2_differences"]],
                         [("DC input", "exempt boundary has released H1 rows")])

    def test_exempt_boundary_missing_from_released_unavailable_is_a_mismatch(self):
        release = self.world / "release-without-unavailable-boundary"
        shutil.copytree(self.official, release)
        path = release / "unavailable.json"
        rows = ba.read_json(path)
        path.write_text(json.dumps([r for r in rows if not (_primary(r) and r["boundary"] == "DC input")]))
        result, report = _replay_synthetic_release(self.world, release, self.world / "missing-unavailable-out")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(report["registered_matches_released_stage2"])
        self.assertEqual([(r["boundary"], r["reason"]) for r in report["released_stage2_differences"]],
                         [("DC input", "exempt boundary missing from released unavailable.json")])

    def test_moe_answer_changed_counts_a_restored_answer(self):
        [row] = [r for r in self.report["variants"]["A"]["moe"] if r["boundary"] == "DC input"]
        self.assertEqual(row["registered"]["answer"], "missing")
        self.assertNotEqual(row["result"]["answer"], "missing")
        self.assertTrue(row["answer_changed"])
        [printed] = [r for r in self.printed if (r["variant"], r["row"], r["boundary"]) == ("A", "MoE", "DC input")]
        self.assertEqual(printed["answer_changed"], "True")

    def test_dc_availability_counts_include_fit_stage_runs(self):
        # One pass, 50 planned runs per model. All runs of one fit model
        # lose SMC readings and have a meter-only DC value under A and A+B.
        for name, models in (("A", 10), ("A+B", 9)):
            row = self.report["variants"][name]
            self.assertEqual(row["runs_dc_availability_changed"], 50)
            self.assertEqual(row["runs_dc_availability_compared"], models * 50)
            self.assertEqual(row["references_dc_availability_changed"], 0)
            self.assertGreater(row["references_dc_availability_compared"], 0)
            [printed] = [r for r in self.printed
                         if (r["variant"], r["row"], r["boundary"]) == (name, "summary", "all three")]
            for field in ("runs_dc_availability_changed", "runs_dc_availability_compared",
                          "references_dc_availability_changed", "references_dc_availability_compared"):
                self.assertEqual(printed[field], str(row[field]))


class RailsIdentityTests(unittest.TestCase):
    def test_a_changed_rails_word_or_answer_is_refused_and_other_boundaries_are_not(self):
        control = {"h1": {("m", "rails"): {"word": "bytes"}, ("m", "rest"): {"word": "bytes"}},
                   "moe": {"rails": {"answer": "active"}, "rest": {"answer": "active"}}}
        sensitivity._verify_rails(control, copy.deepcopy(control))
        for place, key, field in (("h1", ("m", "rest"), "word"), ("moe", "rest", "answer")):
            other = copy.deepcopy(control)
            other[place][key][field] = "neither"
            sensitivity._verify_rails(control, other)
        for place, key, field in (("h1", ("m", "rails"), "word"), ("moe", "rails", "answer")):
            other = copy.deepcopy(control)
            other[place][key][field] = "neither"
            with self.assertRaisesRegex(ValueError, "rails"):
                sensitivity._verify_rails(control, other)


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
