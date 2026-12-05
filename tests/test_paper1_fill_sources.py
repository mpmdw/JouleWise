"""Exercise the Paper 1 index generator with synthetic fill markers."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GENERATOR = Path(__file__).resolve().parents[1] / "docs/paper/paper1/build_fill_index.py"
RELEASE_RECORD = "records/2026-11-bytes-stage1@8a5496581:docs/bytes/stage2/release-record.json"


class Paper1FillSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        root = Path(workspace.name)
        paper = root / "docs/paper/paper1"
        paper.mkdir(parents=True)
        (paper.parent / "results-fill-registry.md").write_text("", encoding="utf-8")
        ids = (
            "P1-BY-KB", "P1-BY-END", "P1-BY-MANIFEST", "P1-RELEASE-BYTES",
            "P1-BY-AR-MISSES", "P1-BYX-STATUS", "P1-BY-TWIN", "P1-ABS-PART2",
            "P1-BY-X5-AR-rails", "P1-BY-X5-AR-dc", "P1-BY-X5-AR-rest",
        )
        (paper / "paper1.md").write_text(
            "\n".join(f"{{{{FILL: {fid} | synthetic marker}}}}" for fid in ids),
            encoding="utf-8",
        )
        result = subprocess.run(
            [sys.executable, "-B", str(GENERATOR)], cwd=root, capture_output=True, text=True,
        )
        if result.returncode:
            raise RuntimeError(result.stderr)
        cls.sources = {}
        for line in (paper / "fill_index.md").read_text(encoding="utf-8").splitlines():
            if line.startswith("| `"):
                fid, _, _, source, _ = line.strip("| ").split(" | ")
                cls.sources[fid.strip("`")] = source

    def test_known_bytes_names_the_slot_and_both_parts_of_its_reading_rule(self):
        source = self.sources["P1-BY-KB"]
        self.assertIn("d7098081d:docs/registrations/bytes_pack_v1.md", source)
        self.assertIn("§1 slot and §18 row", source)
        self.assertIn("KB-SLOT-FILL.md", source)
        self.assertIn("Reading rule Parts A and B", source)
        self.assertNotIn(RELEASE_RECORD, source)

    def test_end_date_comes_from_the_registered_amendment(self):
        source = self.sources["P1-BY-END"]
        self.assertIn("8a5496581:docs/registrations/bytes_end_date_amendment_2026-10-27.md", source)
        self.assertNotIn(RELEASE_RECORD, source)

    def test_frozen_manifest_comes_from_registration_section_four(self):
        source = self.sources["P1-BY-MANIFEST"]
        self.assertIn("8a5496581:docs/registrations/bytes_pack_v1.md:91", source)
        self.assertIn("registration §4", source)
        self.assertIn("RL-201c", source)
        self.assertNotIn(RELEASE_RECORD, source)

    def test_release_clause_comes_from_the_record_itself(self):
        source = self.sources["P1-RELEASE-BYTES"]
        self.assertEqual(source, f"the release record itself at `{RELEASE_RECORD}` (RL-201 §4.5)")

    def test_active_or_resident_misses_name_the_h1_checks(self):
        source = self.sources["P1-BY-AR-MISSES"]
        for fragment in (
            RELEASE_RECORD, "`h1.json` checks per MoE model and boundary", "`consistent`",
            "`prediction_lower`/`prediction_upper`", "`measured_lower`/`measured_upper`", "RL-239",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, source)

    def test_accession_names_the_record_field_and_inventory_file(self):
        source = self.sources["P1-ABS-PART2"]
        self.assertIn(RELEASE_RECORD, source)
        self.assertIn("`outputs.analysis_sha256`", source)
        self.assertIn("SHA-256 of the inventory file `analysis-output.sha256`", source)

    def test_extension_names_the_registration_and_both_decisions(self):
        source = self.sources["P1-BYX-STATUS"]
        self.assertIn("386e1bbc7:docs/registrations/bytes_extension_models_2026-10-27.md", source)
        self.assertIn("RUN_STATE item 151 (Qwen3.8-27B)", source)
        self.assertIn("`05cf212fe:RUN_STATE.md` paragraph (0c-bis) (Nemotron)", source)

    def test_twin_names_the_fixed_comparer_and_ruling(self):
        source = self.sources["P1-BY-TWIN"]
        self.assertIn(RELEASE_RECORD, source)
        self.assertIn("Fixed comparer counts from `outputs.comparisons`", source)
        self.assertIn("RL-235 §4.2", source)

    def test_pack_wide_answers_are_the_leads_fill_from_the_x5_tool(self):
        for fid in ("P1-BY-X5-AR-rails", "P1-BY-X5-AR-dc", "P1-BY-X5-AR-rest"):
            with self.subTest(fid=fid):
                source = self.sources[fid]
                self.assertIn("filled by the lead", source)
                self.assertIn("scripts/p1_explore.py x5-packwide", source)
                self.assertIn("not by `scripts/bytes_fill.py`", source)
                self.assertIn("RL-246 §2.1", source)
                self.assertNotIn(RELEASE_RECORD, source)
