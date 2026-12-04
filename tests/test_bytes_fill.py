"""Paper fill and independent reader tests using a size-bounded synthetic release."""
import hashlib
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from joulewise import bytes_analysis as analysis
from scripts import bytes_fill as fill
from tests import test_bytes_agreement as agreement
from tests.test_bytes_agreement import archive_campaign, compare_campaign, run_both


ROOT = Path(__file__).resolve().parents[1]
PAPER1_INDEX = "64f1bfe57:docs/paper/paper1/fill_index.md"
MAIN_OWNED = {"P1-BY-END", "P1-BY-MANIFEST", "P1-RELEASE-BYTES"}
NO_REAL_CASE = ("Every held-out model had at least one computed pass at every boundary, so the labelling rule of "
                "deviation BY-LABEL-1 applied to no real model.")
ACTIVE_WORDING = (
    "The registered answer is therefore `active`. The answer records the resident-size line's "
    "overprediction on all three MoE models. It does not by itself show that the bytes line succeeded:"
)
PRECEDENCE = ("The registered rule checks the resident pattern first, so it prints `active` whether or not "
              "the bytes line also misses.")
TWO_MISSES = ("At this boundary the bytes line also underpredicts all three MoE models: each measured interval "
              "lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither "
              "line predicts these models within the registered uncertainty.")
RL235_NOTE = (
    "The first stage-2 comparison stopped: 4 of 268,086 fields were above the bar, all of them the meter "
    "attribution floor of one held-out model's first pass on its flagged-inclusive lines, at DC input and at rest. "
    "The stop was attributed from the registration's text and the programs, from field names and counts alone, "
    "before anyone had read a held-out value (deviation BY-AGREE-2). The analysis and the twin agreed on that floor. "
    "The comparison program was also comparing it with the twin's floor for the primary line, which is a different "
    "quantity. That second comparison was removed for flagged-inclusive lines, for the meter floor and for the rails "
    "floor, which shared it and had not differed. Neither implementation, no output and no commitment changed, and "
    "only the comparison was run again. The counts above are from the corrected program (`aaaaaaaa…`)."
)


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
        "key_release": {"released_utc": "2026-11-02T10:01:00+00:00"},
        "outputs": {"analysis_sha256": inventory(analysis), "analysis_inventory": "analysis-output.sha256",
                    "twin_sha256": fill.digest(out / "t-2.json"), "comparisons": attempts},
        "evaluating_code": {"bytes_analysis_sha256": record["bytes_analysis_sha256"],
                            "comparer_code_sha256": "a" * 64},
        "registration_sha256": {"bytes_pack_v1": hashlib.sha256(b"synthetic registration").hexdigest()},
        "rl235": {"deviation": "BY-AGREE-2", "hold": {"above_bar": 4, "compared": 268086},
                  "comparer_sha256_at_h": "a" * 64, "phases": {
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
        "--expect-release-sha256", fill.digest(record),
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
        if "release_record" in arguments and "expect_release_sha256" not in arguments:
            command[command.index("--expect-release-sha256") + 1] = fill.digest(arguments["release_record"])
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
        self.assertEqual(expected | {fill.AR_MISSES, "P1-BY-AR-rest"}, slots.keys())
        self.assertFalse(slots.keys() & MAIN_OWNED)
        self.assertEqual(set(slots[fill.AR_MISSES]), set(fill.BOUNDARIES))
        for prose in slots[fill.AR_MISSES].values():
            self.assertEqual(prose.count("bytes envelope"), 3)
        self.assertIn("deviation BY-AGREE-2", slots["P1-BY-TWIN"]["deviation"])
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
        self.assertEqual(report["unavailable_fit_cells"], 0)
        self.assertEqual(slots["P1-BY-TWIN"]["deviation"], RL235_NOTE)
        self.assertEqual(slots["P1-BY-SESSIONS"], "HOLD session census unavailable")
        self.assertNotIn("BY-LABEL-1", slots["P1-BY-COMMIT"])
        self.assertIn(NO_REAL_CASE, markdown)
        self.assertIn(ACTIVE_WORDING, slots["P1-ABS-PART2"])
        self.assertIn(PRECEDENCE, slots["P1-BY-CONCLUSION"])
        self.assertIn(
            "The word is a predictive comparison of three frozen lines fitted on three dense models. "
            "A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), "
            "so the word does not identify which physical traffic sets the energy.", slots["P1-BY-CONCLUSION"])
        self.assertTrue(slots["P1-BY-CONCLUSION"].startswith("The H1 words of the three MoE models were "))
        self.assertIn("at the rest boundary", slots["P1-BY-CONCLUSION"])
        self.assertIn("| rest |", slots["P1-BY-H1-TABLE"])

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

    def test_record_analysis_digest_must_equal_expected_inventory_digest(self):
        record = deepcopy(self.release)
        record["outputs"]["analysis_sha256"] = "f" * 64
        path = self.root / "release-other-inventory.json"
        write(path, record)
        result, destination = self.run_fill("release-inventory-mismatch", release_record=path)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD release record binding\n"))
        self.assertFalse(destination.exists())

    def test_release_record_has_its_own_digest_binding(self):
        result, destination = self.run_fill("release-digest-mismatch", expect_release_sha256="f" * 64)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD release record digest\n"))
        self.assertFalse(destination.exists())

    def test_wrong_rl235_census_holds(self):
        record = deepcopy(self.release)
        record["rl235"]["hold"]["compared"] -= 1
        path = self.root / "release-other-hold.json"
        write(path, record)
        result, destination = self.run_fill("rl235-mismatch", release_record=path)
        self.assertEqual((result.returncode, result.stderr), (1, "HOLD RL-235 attribution\n"))
        self.assertFalse(destination.exists())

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

    def test_reader_checks_the_twin_answer_word(self):
        source = fill.load_json(self.twin)
        word = source["h1"]["rails"]["passes_mean"]["active_or_resident"]
        word["answer"] = "mixed" if word["answer"] == "active" else "active"
        self.assert_twin_holds("planted-answer", source, "P1-BY-AR-rails")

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

    def evaluate_case(self, revise):
        points = fill.load_json(self.analysis / "model_estimates.json")
        frozen = fill.load_json(self.root / "out/a-fit/predictions.json")
        revise(points, frozen)
        raw = {"model_estimates": points, "analysis_record": fill.load_json(self.analysis / "analysis_record.json"),
               **analysis.evaluate(points, frozen)}
        projected = {name.removesuffix(".json"): fill.project(raw[name.removesuffix(".json")], shape)
                     for name, shape in fill.ANALYSIS_READS.items()}
        tables = (fill.primary_table8(projected["model_estimates"]), fill.primary_table9(projected),
                  fill.primary_table10(projected))
        printed = tuple(fill.table_markdown(i, rows) for i, rows in enumerate(tables))
        directions = fill.primary_ar_misses(projected)
        slots = fill.result_slots(projected, tables, printed, directions)
        return slots, projected, tables, directions, frozen

    def test_evaluate_mixed_and_boundary_specific_headline(self):
        def revise(points, frozen):
            set_synthetic_envelopes(points, frozen)
            for point in moe_points(points, "rails"):
                if point["model"].startswith("Qwen3-Next"):
                    point.update(e=2, lower=0.75, upper=3.25)

        slots, *_ = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "`mixed`")
        self.assertEqual(slots["P1-BY-AR-dc"], "`active`")
        self.assertIn("`mixed` at the rails; `active` at the DC input", slots["P1-ABS-PART2"])
        self.assertIn("At the rails, the registered answer is `mixed`:", slots["P1-ABS-PART2"])

    def test_evaluate_both_patterns_and_touching_endpoints(self):
        def revise(points, frozen):
            set_synthetic_envelopes(points, frozen)
            for point in moe_points(points, "DC input"):
                point.update(e=2, lower=1, upper=3)

        slots, _, tables, directions, _ = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "`active`")
        self.assertIn(ACTIVE_WORDING, slots["P1-BY-CONCLUSION"])
        self.assertIn(PRECEDENCE + " " + TWO_MISSES, slots["P1-BY-CONCLUSION"])
        self.assertEqual(slots["P1-BY-CONCLUSION"].count(TWO_MISSES), 1)
        for (boundary, model), row in directions.items():
            if boundary == "DC input":
                self.assertTrue(all(cell.value == "overlap" for cell in row.values()))
                self.assertEqual(tables[1][boundary, model, "pass mean"]["word"].value, "unresolved")

    def test_evaluate_missing_point_uses_a4_and_unruled_history_holds(self):
        def revise(points, frozen):
            point = next(moe_points(points, "rails"))
            point.update(status="unavailable", reason="all passes refused", pass_status="no_pass", n_passes=0)
            for item in point["passes"]:
                item.update(status="unavailable", reason="fewer than five kept units per stratum")

        slots, projected, tables, _, _ = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "no answer (2 of the three MoE models had a point)")
        self.assertIn("no active-or-resident answer at the rails", slots["P1-ABS-PART2"])
        self.assertIn("At the rails no active-or-resident answer is printed.", fill.outcome_notes(projected, tables[1]))
        refused = next(p for p in moe_points(projected["model_estimates"], "rails") if p["pass_status"] == "no_pass")
        refused["passes"].pop()
        with self.assertRaisesRegex(fill.Hold, "^unruled no-point pass history$"):
            fill.outcome_notes(projected, tables[1])

    def test_evaluate_missing_fit_cell_measured_only_and_reader_count(self):
        def revise(points, frozen):
            next(row for row in frozen["rival_lines"] if fill.group(row) == ("rails", *fill.PRIMARY))["lines"] = None

        slots, projected, tables, directions, frozen = self.evaluate_case(revise)
        self.assertEqual(slots["P1-BY-AR-rails"], "H1 requires complete fit cells")
        self.assertEqual(slots["P1-BY-H1-WORDS-rails"], "H1 requires complete fit cells")
        self.assertNotIn("rails", slots["P1-BY-LOGR"])
        self.assertNotIn("At the rails no active-or-resident answer is printed.", fill.outcome_notes(projected, tables[1]))
        for (boundary, _, _), row in tables[1].items():
            if boundary == "rails":
                self.assertEqual(set(row), {"reason", "measured", "measured lower", "measured upper"})
                self.assertEqual(row["reason"].value, "H1 requires complete fit cells")
        twin_output = fill.load_json(self.twin)
        block = twin_output["h1"]["rails"]["passes_mean"]
        block.update(status="refused_fit_set_incomplete", models={},
                     active_or_resident={"answer": "missing", "reason": "H1 requires complete fit cells"})
        block.pop("lines")
        args = SimpleNamespace(release_commit="a" * 40, release_pushed_utc="2026-11-05T00:00:00Z")
        attempts = {stage + " (corrected comparer)": fill.comparison_summary(entry["counts"])
                    for stage, entry in self.release["outputs"]["comparisons"].items()}
        slots.update(fill.release_slots(args, self.release, projected, frozen, attempts))
        result = fill.reader_check(tables, directions, twin_output, projected, slots,
                                   (args, self.release, projected, frozen))
        self.assertEqual(result["unavailable_fit_cells"], 1)
        self.assertEqual(result["differing_slot_ids"], [])

    def test_undefined_log_prints_status(self):
        def revise(points, frozen):
            point = next(x for x in points if x["model"].startswith("Llama")
                         and fill.group(x) == ("rails", *fill.PRIMARY))
            point.update(e=-1, lower=-1.25, upper=-0.75)

        slots, _, tables, _, _ = self.evaluate_case(revise)
        expected = "null (status `undefined_nonpositive`)"
        self.assertEqual(tables[1]["rails", "Llama-3.3-70B†", "pass mean"]["R ln ratio"].text(), expected)
        self.assertEqual(slots["P1-BY-LOGR"]["rails"]["Llama-3.3-70B†"],
                         f"b: {expected}, R: {expected}, τ: {expected}")


def moe_points(points, boundary):
    return (p for p in points if p["moe"] and fill.group(p) == (boundary, *fill.PRIMARY))


def set_synthetic_envelopes(points, frozen):
    for row in frozen["rival_lines"]:
        if (row["basis"], row["selection"]) == fill.PRIMARY and row["boundary"] in ("rails", "DC input"):
            row["lines"] = {h: {"line": [value, 0], "corners": [[value, 0]]}
                            for h, value in (("bytes", 1), ("resident", 3), ("time", 2))}
    for boundary in ("rails", "DC input"):
        for point in moe_points(points, boundary):
            point.update(e=2, lower=1.75, upper=2.25)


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
        for boundary, twin_boundary in agreement.BMAP.items():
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
        for boundary, twin_boundary in agreement.BMAP.items():
            self.assertEqual(words[boundary]["answer"], "active")
            self.assertTrue(all(row["resident_above"] and row["bytes_below"] for row in words[boundary]["misses"]))
            self.assertEqual(peer["h1"][twin_boundary]["passes_mean"]["active_or_resident"]["answer"], "active")
            for model in fill.twin.MOE:
                self.assertEqual({r: v.value for r, v in rendered[boundary, fill.model_label(model)].items()},
                                 {"bytes": "below", "resident": "above", "time": "above"})

    def test_time_only_overlap(self):
        rendered, words, peer = self.directional_fixture(2)
        self.assertEqual(words["rails"]["answer"], "active")
        for model in fill.twin.MOE:
            self.assertEqual(peer["h1"]["rails"]["passes_mean"]["models"][model]["word"], "time")
            self.assertEqual({r: v.value for r, v in rendered["rails", fill.model_label(model)].items()},
                             {"bytes": "below", "resident": "above", "time": "overlap"})

    def test_missing_moe_point_refuses_direction_in_both_readers(self):
        rendered, words, peer = self.directional_fixture(2, missing=True)
        self.assertNotIn("rails", words)
        self.assertEqual(peer["h1"]["rails"]["passes_mean"]["active_or_resident"]["answer"], "missing")
        self.assertEqual(rendered["rails", fill.model_label(fill.twin.MOE[-1])],
                         {"reason": fill.Cell("all passes refused")})

    def test_print_precision_matches_registered_bars_and_uses_unsigned_zero(self):
        self.assertEqual(fill.Cell(-0.0000001, 6).text(), "0.000000")
        self.assertEqual(fill.Cell(-1.0, -2).text(), "0")
        self.assertEqual(fill.Cell(3_700_001, "g").text(), "3700000")
        for half in (0, 0.000000000052, 0.00000199, 0.000003, 0.2, 3.5, 999.8):
            self.assertEqual(fill.energy(2, half).bar, agreement.bar_energy(half))
            self.assertEqual(fill.power(2, half).bar, agreement.bar_power(half))
            self.assertEqual(fill.h2_number(2, half).bar, agreement.bar_coefficient(half))
            self.assertEqual(fill.h2_number(2, half, error=True).bar, agreement.bar_h2_printed(half))


class GoldenCampaignTests(unittest.TestCase):
    def render(self, case):
        with tempfile.TemporaryDirectory(prefix=f"bytes-fill-{case}-") as directory:
            root = Path(directory) / case
            with mock.patch.object(agreement, "PASS_SCALES", (.18, .24)):
                manifest = agreement.build(root, case)
            run_both(root, manifest)
            size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
            self.assertLess(size, 200_000_000)
            comparison = compare_campaign(root)
            self.assertFalse(comparison.above())
            _, release, _, _ = release_fixture(root, comparison)
            out = root / "fill"
            result = subprocess.run(fill_command(root, release, out), cwd=ROOT, capture_output=True, text=True)
            report = fill.load_json(out / "reader-check.json") if (out / "reader-check.json").exists() else None
            self.assertEqual(result.returncode, 0, (result.stderr, report))
            return (out / "tables.md").read_text(), fill.load_json(out / "slots.json")

    def test_refused_and_mixed_withholding_campaign(self):
        markdown, slots = self.render("no_point_labels")
        self.assertEqual(slots["P1-BY-AR-rails"], "no answer (2 of the three MoE models had a point)")
        self.assertIn(
            "Qwen3-32B has no point and no H1 word at the rails: both of its passes were refused "
            "(pass 1: fewer than five kept units per stratum; pass 2: fewer than five kept units per stratum). "
            "The model is not labelled `missing`. Its row in Table 9 carries the status `missing`, which in that "
            "table means only that there is no H1 word (deviation BY-LABEL-1).", markdown)
        self.assertIn(
            "Llama-3.3-70B† has no point and no H1 word at the rails: the withheld rows of pass 1 were missing "
            "(flag `bytes.withheld_missing`) and pass 2 was refused (fewer than five kept units per stratum).", markdown)
        self.assertIn("Qwen3-Next-80B-A3B (all passes refused) had no point.", markdown)
        self.assertNotIn(NO_REAL_CASE, markdown)
        self.assertIn("no word", slots["P1-BY-H1-OTHER6-rails"])
        self.assertNotIn("`no word`", slots["P1-BY-H1-OTHER6-rails"])

    def test_withheld_campaign(self):
        markdown, slots = self.render("withheld")
        self.assertIn(
            "Qwen3.5-122B-A10B has no point and no H1 word at the rails: the withheld rows of both of its "
            "passes were missing (flag `bytes.withheld_missing`; 50 and 50 withheld rows recorded in the export "
            "sidecars). The model prints `missing`.", markdown)
        self.assertEqual(slots["P1-BY-ONEPASS"]["rails"]["Qwen3-30B-A3B"]["pass 2"], "withheld rows missing")
        self.assertEqual(slots["P1-BY-AR-rest"], "no answer (2 of the three MoE models had a point)")

    def test_resident_campaign(self):
        markdown, slots = self.render("resident")
        self.assertIn(NO_REAL_CASE, markdown)
        self.assertEqual(slots["P1-BY-AR-rails"], "`resident`")
        self.assertIn(
            "The registered answer is therefore `resident`. The answer records the bytes line's underprediction. "
            "It does not by itself show that the resident line succeeded;", slots["P1-BY-CONCLUSION"])
        self.assertIn("bytes envelope missed below the measured interval", slots[fill.AR_MISSES]["rails"])
