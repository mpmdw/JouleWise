"""Synthetic Block 5 fixtures for the RL-246 Table 18 and Figure 8 tools."""

import importlib.util
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree

from scripts import p1_explore
from tests.independent_recompute import support
from tests.independent_recompute.test_meter import stream_file


ROOT = Path(__file__).resolve().parents[1]
FIGURE_SCRIPT = ROOT / "docs/paper/paper1/figures/build_trace_figure.py"
figure_spec = importlib.util.spec_from_file_location("build_trace_figure", FIGURE_SCRIPT)
figure = importlib.util.module_from_spec(figure_spec)
sys.modules[figure_spec.name] = figure
figure_spec.loader.exec_module(figure)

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
        result = self.cli(ROOT / "scripts/p1_explore.py", "phase-descriptives", *self.primary_args,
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
            duration = 1 + .25 / n if (cell["pack"], cell["phase"]) == ("ALPHA", "decode") else 1.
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
        result = self.cli(ROOT / "scripts/p1_explore.py", *args)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, p1_explore.PHASE_REFUSAL + "\n", ""))
        self.assertFalse(out.exists())
        self.assertEqual(markdown.read_text(), "existing")
        markdown.unlink()
        timing = recorded["disclosures"]["scaled_allowance"]["reported_cells"]["df-ph-decode-qwen3-1p7b"]
        timing["kept_units"]["repeat"][0] = "unexpected-r01"
        support.dump(recompute, recorded)
        result = self.cli(ROOT / "scripts/p1_explore.py", *args)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, p1_explore.PHASE_REFUSAL + "\n", ""))
        self.assertFalse(out.exists())
        self.assertFalse(markdown.exists())

    def figure_fixture(self):
        args = list(self.primary_args)
        first = "fixture-prefill-p2048-r01"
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
            meter = self.root / f"{pack}-meter"
            stream_file(meter / "stream-001.jsonl", lambda time: 22. if time < 2. else 31., count=215)
            path = self.runs(pack) / selected / "metadata.json"
            metadata = p1_explore.read_json(path)
            # The synthetic bundle's epoch is 1000 s behind both meter clocks.
            metadata["uncertainty_evidence"]["clock_anchor"].update(
                wall_minus_monotonic_lower_s=-1000., wall_minus_monotonic_upper_s=-1000.)
            support.dump(path, metadata)
            args.extend((f"--{pack.lower()}-meter-index", index, f"--{pack.lower()}-meter-dir", meter))
        return args

    def test_select_only_and_render_share_choices_and_preserve_unsmoothed_clock_positions(self):
        args = self.figure_fixture()
        result = self.cli(FIGURE_SCRIPT, *args, "--select-only")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertIn("Qwen3-1.7B-4bit: fixture-prefill-p2048-r02 (position 31, stream-001.jsonl)", result.stdout)
        self.assertIn("Qwen3-8B-4bit: fixture-prefill-p2048-r03 (position 30, stream-001.jsonl)", result.stdout)
        out = self.root / "figure.svg"
        rendered = self.cli(FIGURE_SCRIPT, *args, "--out", out)
        self.assertEqual((rendered.returncode, rendered.stderr), (0, ""))
        self.assertTrue(rendered.stdout.startswith(result.stdout + FIGURE_CAPTION))
        self.assertIn("fixture-prefill-p2048-r01 had no meter stream.", rendered.stdout)
        svg = ElementTree.parse(out).getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertIn(FIGURE_CAPTION, svg.find("s:desc", ns).text)
        self.assertEqual(len(svg.findall("s:rect[@class='g']", ns)), 7)  # six bands and legend
        self.assertEqual(len(svg.findall("s:path[@class='m']", ns)), 7)
        self.assertEqual(len(svg.findall("s:circle[@class='meter']", ns)), 403)  # 201 original samples per panel
        self.assertEqual(len(svg.findall("s:path[@class='rail']", ns)), 3)

    def test_selected_trace_mismatch_refuses_without_retrying_another_repeat(self):
        args = self.figure_fixture()
        (self.runs("ALPHA") / "fixture-prefill-p2048-r02" / "power_trace.csv").unlink()
        out = self.root / "figure.svg"
        result = self.cli(FIGURE_SCRIPT, *args, "--out", out)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, figure.REFUSAL + "\n", ""))
        self.assertFalse(out.exists())
        self.assertEqual(self.cli(FIGURE_SCRIPT, *args, "--select-only").returncode, 0)
