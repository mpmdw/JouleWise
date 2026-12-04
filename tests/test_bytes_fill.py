"""Paper fill and independent reader tests using a size-bounded synthetic release."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from joulewise import bytes_analysis as analysis
from scripts import bytes_fill as fill
from tests.test_bytes_agreement import archive_campaign, compare_campaign, run_both


ROOT = Path(__file__).resolve().parents[1]
PAPER1_INDEX = "cf0691f54:docs/paper/paper1/fill_index.md"  # PR #991
PREFILLED_PROVENANCE = {"P1-BY-END", "P1-BY-MANIFEST", "P1-RELEASE-BYTES"}


def write(path, value):
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")


def inventory(directory):
    path = directory / "analysis-output.sha256"
    rows = [f"{fill.digest(member)}  {member.name}\n" for member in sorted(directory.glob("*.json"))]
    path.write_text("".join(rows), encoding="ascii")
    return fill.digest(path)


def build(root):
    manifest = archive_campaign(root, non_claim=False, release="none", pass_duration_scales=(.18, .24),
                                subpack_sessions=True, uncollected_sessions=("bytes-s4-p2",), battery_assist=True)
    write(root / "manifest.json", manifest)
    run_both(root, manifest)
    if sum(path.stat().st_size for path in root.rglob("*") if path.is_file()) >= 200_000_000:
        raise AssertionError("synthetic fixture exceeded 200 MB")
    comparison = compare_campaign(root)
    if comparison.above():
        raise AssertionError("registered comparer did not pass the synthetic fixture")
    return comparison


def release_fixture(root, comparison):
    out = root / "out"
    analysis = out / "a-held"
    record = fill.load_json(analysis / "analysis_record.json")
    heads = record["stage1_verification"]
    attempts = {}
    reports = {}
    for stage in ("blinded-post", "heldout"):
        counts = {"compared": 0, "equal": 0, "under_bar": 0, "above_bar": 0}
        for row in comparison.rows:
            if row["stage"] == stage:
                counts["compared"] += 1
                counts[row["status"]] += 1
        summary = {stage: {"total": counts, "boundaries": {}}}
        path = out / f"{stage}-counts.json"
        write(path, summary)
        reports[stage] = path
        digest = fill.digest(path)
        attempts[stage] = {"counts": summary, "sha256": digest, "summary_sha256": digest}

    containment = {
        stage: {"rows_held": entry["counts"][stage]["total"]["compared"],
                "rows_new": entry["counts"][stage]["total"]["compared"], "rows_left_over": 0}
        for stage, entry in attempts.items()
    }
    containment_path = out / "containment.json"
    write(containment_path, {"heldout": containment["heldout"]})
    release = {
        "event_a": {"commit": heads["stage1_commit"], "github_push_utc": heads["pushed_utc"],
                    "predictions_sha256": record["predictions_sha256"]},
        "event_b": {"ref": "refs/heads/records/2026-11-bytes-stage1"},
        "manifest_sha256": record["manifest_sha256"],
        "manifest_blob_sha256": fill.REGISTERED_MANIFEST_SHA256,
        "key_release": {"released_utc": "2026-11-02T10:01:00+00:00"},
        "outputs": {"analysis_sha256": inventory(analysis), "analysis_inventory": "analysis-output.sha256",
                    "twin_sha256": fill.digest(out / "t-2.json"), "comparisons": attempts},
        "evaluating_code": {"bytes_analysis_sha256": record["bytes_analysis_sha256"]},
        "registration_sha256": {"bytes_pack_v1": hashlib.sha256(b"synthetic registration").hexdigest()},
        "rl235": {"deviation": "BY-AGREE-2", "phases": {
            stage: {"held": entry, "new": entry, "containment": {stage: containment[stage]}}
            for stage, entry in attempts.items()}},
        "second_commitment": None,
    }
    release_path = out / "release-record.json"
    write(release_path, release)
    return release, release_path, reports, containment_path


def fill_command(root, record, out):
    stages = root / "out"
    return [
        sys.executable, str(ROOT / "scripts/bytes_fill.py"), "--analysis", str(stages / "a-held"),
        "--twin", str(stages / "t-2.json"), "--expect-analysis-sha256",
        fill.digest(stages / "a-held/analysis-output.sha256"), "--release-record", str(record),
        "--release-commit", "1234567890" * 4, "--release-pushed-utc", "2026-11-05T00:00:00Z",
        "--predictions", str(stages / "a-fit/predictions.json"), "--out", str(out),
    ]


class FillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix="bytes-fill-")
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.analysis = cls.root / "out/a-held"
        cls.twin = cls.root / "out/t-2.json"
        cls.release, cls.release_path, cls.reports, cls.containment = release_fixture(cls.root, build(cls.root))

    def run_fill(self, name, **arguments):
        destination = self.root / name
        command = fill_command(self.root, self.release_path, destination)
        for option, value in arguments.items():
            flag = "--" + option.replace("_", "-")
            if flag in command:
                command[command.index(flag) + 1] = str(value)
            else:
                command.extend((flag, str(value)))
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False), destination

    def test_all_fill_index_slots_and_reader_pass(self):
        result, destination = self.run_fill("full", comparison_report=self.reports["heldout"],
                                            containment=self.containment)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        slots = fill.load_json(destination / "slots.json")
        index = subprocess.check_output(
            ["git", "show", PAPER1_INDEX], cwd=ROOT, text=True)
        expected = set(re.findall(r"^\| `(P1-(?:BY-[^\x60]+|ABS-PART2|RELEASE-BYTES))` \|", index, re.M))
        self.assertTrue(expected)
        # The metadata already installed by PR #991 still accompanies a
        # standalone fill. RL-239 adds the pending marker to this snapshot.
        self.assertEqual(expected | PREFILLED_PROVENANCE | {fill.AR_MISSES}, slots.keys())
        self.assertFalse(slots.keys() & fill.NON_RENDERER.keys())
        self.assertEqual(set(slots[fill.AR_MISSES]), set(fill.BOUNDARIES))
        for models in slots[fill.AR_MISSES].values():
            self.assertEqual(len(models), 3)
            for rivals in models.values():
                self.assertEqual(rivals.keys(), fill.HYPOTHESES.keys())
        self.assertIn("RL-235", slots["P1-BY-TWIN"]["deviation"])
        self.assertIn("Llama-3.3-70B†", slots["P1-BY-H1-WORDS-rails"])
        self.assertIn("HC3", slots["P1-BY-H2-TABLE"])
        self.assertIn("without assisted members", slots["P1-BY-TABLE"])
        self.assertTrue(slots["P1-BY-ONEPASS"]["rails"])
        self.assertTrue(slots["P1-BY-H2-TWOPASS"])
        markdown = (destination / "tables.md").read_text()
        for slot in fill.TABLE_IDS:
            self.assertIn(slots[slot], markdown)
        report = fill.load_json(destination / "reader-check.json")
        self.assertGreater(report["compared"], 0)
        self.assertEqual(report["equal"], report["compared"])
        self.assertEqual((report["differing"], report["differing_slot_ids"]), (0, []))

    def test_inventory_hash_mismatch_holds(self):
        result, destination = self.run_fill("bad-digest", expect_analysis_sha256="0" * 64)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, "", "HOLD analysis-output inventory\n"))
        self.assertFalse(destination.exists())

    def test_inventory_member_mismatch_holds(self):
        source = self.root / "member-mismatch"
        source.mkdir()
        (source / "h1.json").write_text("[]\n")
        expected = inventory(source)
        (source / "h1.json").write_text("{}\n")
        result, _ = self.run_fill("bad-member", analysis=source, expect_analysis_sha256=expected)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD analysis-output inventory\n"))

    def test_per_run_only_inventory_refused(self):
        source = self.root / "per-run-only"
        source.mkdir()
        # Correctly hashed opaque rows still cannot supply the required tables.
        write(source / "per-run.json", [{"run_id": "synthetic-row", "energy_j": 1}])
        result, destination = self.run_fill("per-run-only-output", analysis=source,
                                            expect_analysis_sha256=inventory(source))
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, "", "HOLD analysis printed-table records\n"))
        self.assertFalse(destination.exists())

    def test_reader_flags_a_bound_above_bar_difference(self):
        source = fill.load_json(self.twin)
        model = next(iter(source["cells"]))
        point = source["cells"][model]["passes_mean"]["boundaries"]["rails"]["quantities"]["gross"]
        point["E_dec_j"] += 1
        self.assert_twin_holds("planted", source, "P1-BY-TABLE")

    def test_reader_flags_a_bound_moe_direction_difference(self):
        source = fill.load_json(self.twin)
        models = source["h1"]["rails"]["passes_mean"]["models"]
        check = next(check for model in fill.twin.MOE for check in models[model]["checks"].values()
                     if check["miss"] is not None)
        check["miss"] = "prediction_below" if check["miss"] == "prediction_above" else "prediction_above"
        self.assert_twin_holds("planted-direction", source, fill.AR_MISSES)

    def assert_twin_holds(self, name, source, slot):
        twin = self.root / f"{name}-twin.json"
        write(twin, source)
        try:
            record = self.root / f"{name}-release.json"
            release = {**self.release, "outputs": {**self.release["outputs"], "twin_sha256": fill.digest(twin)}}
            write(record, release)
            result, destination = self.run_fill(name, twin=twin, release_record=record)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", "HOLD reader check\n"))
            self.assertEqual({p.name for p in destination.iterdir()}, {"reader-check.json"})
            check = fill.load_json(destination / "reader-check.json")
            self.assertEqual(check["differing"], 1)
            self.assertEqual(check["differing_slot_ids"], [slot])
        finally:
            twin.unlink()

    def test_unaccounted_for_moe_point_holds_cleanly(self):
        source = self.root / "missing-h1"
        shutil.copytree(self.analysis, source)
        records = fill.load_json(source / "h1.json")
        missing = next(row for row in records if row["pass_id"] == "mean" and row["boundary"] == "rails"
                       and (row["basis"], row["selection"]) == fill.PRIMARY
                       and fill.twin.canon(row["model"]) in fill.twin.MOE)
        records.remove(missing)
        write(source / "h1.json", records)
        result, destination = self.run_fill("missing-h1-output", analysis=source,
                                            expect_analysis_sha256=inventory(source))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", "HOLD MoE directional checks\n"))
        self.assertFalse(destination.exists())


class DirectionalTests(unittest.TestCase):
    def directional_fixture(self, time_prediction, *, missing=False):
        centers = {"bytes": 1, "resident": 3, "time": time_prediction}
        predictions = {h: {"line": (v, 0), "corners": [(v, 0)]} for h, v in centers.items()}
        twin_lines = {h: {"central": {"a": v, "s": 0}, "corners": [{"a": v, "s": 0}]}
                      for h, v in centers.items()}
        basis, selection = fill.PRIMARY
        names = fill.twin.MOE
        point = {**dict.fromkeys(centers, 1), "e": 2, "lower": 1.75, "upper": 2.25}
        results = {}
        h1 = []
        model_estimates = []
        twin_boundaries = {}
        for boundary, twin_boundary in fill.agreement.BMAP.items():
            available = names[:-1] if missing and boundary == "rails" else names
            data = {name: analysis.h1_point(predictions, point) for name in available}
            expected = {name: {"x": dict.fromkeys(centers, 1), "e": 2, "w": .25, "kind": "moe"}
                        for name in available}
            twin_boundaries[twin_boundary] = {"passes_mean": fill.twin.h1_words(twin_lines, expected)}
            if len(available) == 3:
                results[boundary] = analysis.active_or_resident(list(data.items()))
            for name in names:
                labels = {"boundary": boundary, "basis": basis, "selection": selection, "model": name}
                if name in data:
                    measure = {"status": "computed"}
                    word = data[name]
                else:
                    reason = "all passes refused"
                    measure = {"status": "unavailable", "reason": reason}
                    word = {"status": "missing", "reason": reason}
                    twin_boundaries[twin_boundary]["passes_mean"]["models"][name] = word
                model_estimates.append({**labels, "moe": True, **measure})
                h1.append({**labels, "role": "heldout", "pass_id": "mean", **word})
        primary = {"model_estimates": model_estimates, "h1": h1, "unavailable": []}
        peer = {"h1": twin_boundaries, "roster": dict.fromkeys(names, {"kind": "moe"}),
                "manifest": {name: {"model": name} for name in names}}
        rendered = fill.primary_ar_misses(primary)
        self.assertEqual({key: {r: v.value for r, v in row.items()} for key, row in rendered.items()},
                         fill.twin_ar_misses(peer))
        return rendered, results, peer

    def test_both_patterns_keep_the_registered_active_precedence(self):
        rendered, words, peer = self.directional_fixture(3)
        for boundary, twin_boundary in fill.agreement.BMAP.items():
            self.assertEqual(words[boundary]["answer"], "active")
            self.assertTrue(all(row["resident_above"] and row["bytes_below"] for row in words[boundary]["misses"]))
            self.assertEqual(peer["h1"][twin_boundary]["passes_mean"]["active_or_resident"]["answer"], "active")
            for model in fill.twin.MOE:
                self.assertEqual({r: v.value for r, v in rendered[boundary, model].items()},
                                 {"bytes": "below", "resident": "above", "time": "above"})

    def test_time_only_overlap(self):
        rendered, words, peer = self.directional_fixture(2)
        self.assertEqual(words["rails"]["answer"], "active")
        for model in fill.twin.MOE:
            self.assertEqual(peer["h1"]["rails"]["passes_mean"]["models"][model]["word"], "time")
            self.assertEqual({r: v.value for r, v in rendered["rails", model].items()},
                             {"bytes": "below", "resident": "above", "time": "overlap"})

    def test_missing_moe_point_refuses_direction_in_both_readers(self):
        rendered, words, peer = self.directional_fixture(2, missing=True)
        self.assertNotIn("rails", words)
        self.assertEqual(peer["h1"]["rails"]["passes_mean"]["active_or_resident"]["answer"], "missing")
        self.assertEqual(rendered["rails", fill.twin.MOE[-1]], {"reason": fill.Cell("all passes refused")})
