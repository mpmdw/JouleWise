"""The R2-5 same-signature sweep of cold ruling BFG-D-PARSER-ESC-01 §6, as a guard.

A-R5b's obligation is on outputs and decisions: no B lexeme of a Revision-5
derivation session may be printed, written, compared or used in a decision
before an authentic committed battery-float verdict is loaded, and never for a
non-pass window.  Every production module that names a B lexeme
(`b_fiducial_s` or `exact_bound_lexeme_s`) is classified below with the gate it
sits behind; the seat report (19) carries the file:line table and the test
that proves each gate.  A new reader fails this test until it is classified,
so the sweep cannot silently go stale (refuter N-2).

Every production caller of `battery_float.observe` is likewise listed with
the runner that feeds it, which must hand the grammar the probe's exact stdout
bytes (obligation R2-11).
"""

from __future__ import annotations

from pathlib import Path
import ast
import re
import unittest

from joulewise import battery_float

ROOT = Path(__file__).resolve().parents[1]
B_LEXEME = re.compile(r"b_fiducial_s|exact_bound_lexeme_s")

# file -> (classification, gate, and for a refusal the test that proves it).
READERS = {
    "joulewise/followup_archive.py": (
        "blind custody comparison only", "names exact_bound_lexeme_s only to exclude it and "
        "custody_locator from the build scan. Hashes whole records, never interprets a bound "
        "or authorizes a capture. See test_bounds_never_reach_the_build_scan and "
        "test_blind_lexeme_change_has_no_visible_effect"),
    "scripts/independent_recompute_b5.py": (
        "independent recompute (comparison only)", "reads calibration captures' and members' stored "
        "b_fiducial_s to compute b_op for an offline cross-check; issues, pins and gates nothing"),
    "scripts/independent_recompute_b6.py": (
        "independent recompute (comparison only)", "reads block-6 calibration captures' and members' stored "
        "b_fiducial_s to compute b_op for the S-13 cross-check; issues, pins and gates nothing"),
    "scripts/b5_edge_check.py": (
        "post-release desk analysis (compares, prints and selects wording; no battery-float gate)", "exploratory diagnostic on released "
        "Block 5 sessions, run after the Revision-5 derivation and outside its scope. It loads no battery-float "
        "verdict: it reads b_op_s from the release-check recompute and cross-checks it against each session's "
        "withheld/bracket-evaluation.json assessment.b_fiducial_s, aborting on a mismatch (the abort message "
        "prints both values), then prints b and uses it to pick the outcome wording of "
        "docs/analysis/b5/edge-check-reading-rule.md. It issues, pins and gates nothing and mints no claim"),
    "scripts/issue_calibration_acceptance_generation.py": (
        "gated", "check dry run and prepare-candidate, both through authenticate_battery_epoch "
        "(authenticate_committed_verdict); proved by test_battery_float_consumers and the "
        "BatteryFloatRevisionFiveTests parity matrix"),
    "scripts/epoch_equivalence_check.py": ("refuses Revision 5", "evaluate_session (R2-2)"),
    "scripts/issue_epoch_continuation.py": ("refuses Revision 5", "derive_record (R2-10)"),
    "joulewise/calibration_epoch_continuation.py": (
        "transitively gated", "records come only from issue_epoch_continuation plus a registry pin"),
    "scripts/reissue_calibration_acceptance.py": (
        "transitively gated", "members of an authenticated issued acceptance"),
    "scripts/cap_replay_harness.py": (
        "blind harvest / optional comparer (R0/R8)", "CAP-COUNCIL-25G83-01 R0/R8 harness: SIZING never touches a stored "
        "bound; REPORT compares the capture's stored bound in-process for one equality boolean and "
        "serializes no B; Revision 6 harvest disables comparison and bound decoding entirely "
        "(orchestrator ruling, session ff50b201)"),
    "scripts/verify_p8_replay.py": (
        "historical", "E1 section 3.3: registry-authenticated R7 members and sha-pinned "
        "38-record R7 baseline; raw-byte hashes authenticated before replay"),
    "scripts/validate_powermetrics_fiducial.py": (
        "writer; re-derivation gated", "--rederive-from accepts only v1/v2 40-pulse evidence"),
    "joulewise/calibration_ledger.py": ("writer", "finalization extracts the lexeme; prints none"),
    "joulewise/powermetrics_fiducial.py": ("writer (pinned)", "computes a capture's own bound"),
    "joulewise/calibration_bracketing.py": (
        "issued acceptance and bracket rows (pinned)", "outside the derivation scope"),
    "joulewise/b5_analysis/bracket.py": (
        "issued acceptance, bracket rows and ledger observations", "outside the derivation scope: "
        "desk analysis of authenticated archive sources and terminal-pin ledger prefixes; "
        "evaluate_window_bracket uses the frozen harvest evaluator, and block_b_max reads issued "
        "acceptance members and ledger lexemes without opening historical capture evidence"),
    "joulewise/reduce.py": ("issued acceptance (pinned)", "measurement reduction"),
    "joulewise/whole_window.py": ("issued acceptance and bracket rows", "outside the derivation scope"),
    "joulewise/analysis_member_pool.py": (
        "bracket rows (scheduling only)", "outside the derivation scope: single_bound_per_calibration "
        "compares members' metadata bounds for equality through whole_window._effective_bound_partition "
        "only to choose serial or pooled validation, whose outputs are identical; prints, writes and "
        "stores no B (L9-SPEEDUP-R2)"),
    "joulewise/detection_floor.py": ("bracket rows", "outside the derivation scope"),
    "joulewise/analysis_engine/inputs.py": (
        "bracket rows (block-5 archive context)", "outside the derivation scope: the claim gate reads the "
        "authenticated archive context's window_bracket b_fiducial_s (lane L9 S5)"),
    "joulewise/cadence_looks/controls_metadata.py": (
        "blind schema (member metadata)", "validates bound token shape and projects a placeholder "
        "through the ctl-01 input gates; test_v10_metadata_extensions_stay_out_of_projection_and_output "
        "guards conversion and checks the private and public outputs"),
    "joulewise/b5_analysis/sensitivity.py": (
        "bracket rows (b5_analysis.bracket)", "outside the derivation scope: compares each window's "
        "authenticated WindowBracket and archive-context bound with the sensitivity bound (lane L9 S9)"),
    "joulewise/b5_analysis/disclosures.py": (
        "bracket rows (b5_analysis.bracket)", "outside the derivation scope: prints each window's operative "
        "bound from its authenticated WindowBracket in the restricted disclosure (lane L9 S9)"),
    "scripts/mint_floor_artifact_generalized.py": ("bracket rows", "outside the derivation scope"),
    "scripts/b5_window_calibration_verdict.py": (
        "bracket rows (block-5 window pre slot)", "outside the derivation scope: reads only the block-5 window's "
        "own pre-slot capture, the one every member's controller attachment already reads, and writes its "
        "stored and refit bound into the J1 cache-key verdict beside it (lane P2-CHAIN; registered at int3)"),
    "joulewise/controller.py": (
        "refuses Revision 5 except authenticated G2-a/G2-b pre slots", "legacy instrument calibration attachment raises "
        "'revision_five evidence cannot be attached as instrument calibration'; "
        "test_revision_five_b_readers.test_controller_attachment_refuses_before_physics_or_bound. "
        "G2-a authenticates a registered diagnostic member's ordinary finalized pre slot; "
        "test_g2a_calibration_attachment.G2aCalibrationAttachmentTests covers acceptance and binding refusals, "
        "including test_derivation_session_cannot_use_explicit_diagnostic_path and "
        "test_legacy_reader_still_refuses_real_pre_capture_shape_even_with_chain_environment. "
        "G2-b authenticates the launch lineage's session and plan, its finalized pre slot and battery pair; "
        "test_controller_g2b_attachment.G2bAttachmentTests covers real-capture acceptance and binding refusals"),
    "scripts/run_campaign.py": ("run metadata", "reads the run's own controller attachment"),
    "scripts/calibration_ledger_backfill.py": (
        "refuses Revision 5", "raises '<dir>: revision_five evidence is not a backfill candidate'; "
        "test_revision_five_b_readers.test_backfill_refuses_revision_five_before_bound"),
    "scripts/paper_anchor_correction_quantified.py": (
        "historical", "pinned by sha in docs/paper/results-fill-registry.md; reads only "
        "retained historical corpora in docs/paper/round7/anchor-correction-quantified.md; "
        "Revision-5 roots are outside its inputs "
        "(docs/process_traces/2026-09-25-activation-ed17a643/bfg-d/26-fix-contract-r7b.md H-4)"),
    "scripts/paper_excursion_decomposition.py": ("historical", "pinned member 20260722T145535-e941c821"),
    "scripts/check_paper_replay_fence.py": ("historical", "pinned member 20260722T145535-e941c821"),
    "scripts/check_paper_round7_artifacts.py": ("historical", "committed paper artifacts only"),
    "scripts/sim_acc_25g83_rev5.py": ("synthetic", "opens no file"),
    "joulewise/receipt_oracle.py": ("synthetic", "constant lexeme in a fixture receipt"),
    "joulewise/arm_readiness.py": ("synthetic", "constant lexeme in a rehearsal lifecycle"),
}

# file -> the runner each `battery_float.observe(` call there uses.
OBSERVE_CALLERS = {
    "joulewise/controller.py": [
        "bundle_pre: observe's own bytes subprocess.run or an injected bytes runner",
        "bundle_post: observe's own bytes subprocess.run or an injected bytes runner"],
    "scripts/sample_quiet_predicate_evidence.py": [
        "quiet_pre: battery_read uses observe's own bytes subprocess.run or an injected bytes runner",
        "quiet_post: battery_read uses observe's own bytes subprocess.run or an injected bytes runner"],
    "joulewise/night_gate.py": ["t0: probes.run (run_night._probe_runner captures bytes)"],
    "joulewise/evidence_night.py": ["arm_check: probe_command (bytes for the ioreg argv)",
                                    "publish_install: probe_command (bytes for the ioreg argv)"],
    "joulewise/night_agent_install.py": ["validate_install: observe's own bytes subprocess.run"],
    "joulewise/arm_readiness_evidence_t0.py": ["t0_power_row: _execute_probe stdout_bytes"],
    "scripts/validate_powermetrics_fiducial.py": ["slot_pre/slot_post: observe's own bytes subprocess.run"],
}


def _observe_phases(name, source):
    tree = ast.parse(source, filename=name)
    module_aliases = set()
    package_aliases = set()
    observe_aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "joulewise.battery_float":
                    (module_aliases if alias.asname else package_aliases).add(alias.asname or "joulewise")
        elif isinstance(node, ast.ImportFrom):
            if node.module == "joulewise" and any(alias.name == "battery_float" for alias in node.names):
                module_aliases.update(alias.asname or alias.name for alias in node.names if alias.name == "battery_float")
            if node.module == "joulewise.battery_float":
                observe_aliases.update(alias.asname or alias.name for alias in node.names if alias.name == "observe")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        direct = isinstance(func, ast.Name) and func.id in observe_aliases
        module = (isinstance(func, ast.Attribute) and func.attr == "observe" and (
            isinstance(func.value, ast.Name) and func.value.id in module_aliases or
            isinstance(func.value, ast.Attribute) and func.value.attr == "battery_float"
            and isinstance(func.value.value, ast.Name) and func.value.value.id in package_aliases))
        if direct or module:
            phase = next((kw.value for kw in node.keywords if kw.arg == "phase"), None)
            yield node.lineno, phase


def _production_sources():
    for directory in ("joulewise", "scripts"):
        for path in sorted((ROOT / directory).rglob("*.py")):
            yield path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8", errors="replace")


class SweepGuardTests(unittest.TestCase):
    def test_every_production_observe_phase_is_registered(self):
        seen = set()
        for name, source in _production_sources():
            for lineno, phase in _observe_phases(name, source):
                if isinstance(phase, ast.Constant) and isinstance(phase.value, str):
                    self.assertIn(phase.value, battery_float.PHASES, (name, lineno))
                    seen.add(phase.value)
                else:
                    # The existing slot writer formats only its pre/post loop.
                    self.assertEqual(name, "scripts/validate_powermetrics_fiducial.py")
                    self.assertIsInstance(phase, ast.JoinedStr)
                    self.assertEqual(ast.unparse(phase), "f'slot_{phase}'")
                    self.assertTrue({"slot_pre", "slot_post"} <= set(battery_float.PHASES))
                    seen.update(("slot_pre", "slot_post"))
        self.assertEqual(seen, set(battery_float.PHASES[:7]) | {
            "quiet_pre", "quiet_post", "bundle_pre", "bundle_post"})

    def test_aliased_out_of_set_phase_is_visible(self):
        forms = (
            "from joulewise import battery_float as bf\nbf.observe(phase='unknown')\n",
            "import joulewise.battery_float as x\nx.observe(phase='unknown')\n",
            "from joulewise.battery_float import observe as o\no(phase='unknown')\n",
        )
        for source in forms:
            with self.subTest(source=source):
                [(line, phase)] = list(_observe_phases("joulewise/x.py", source))
                self.assertEqual(line, 2)
                self.assertNotIn(phase.value, battery_float.PHASES)

    def test_every_b_lexeme_reader_is_classified(self):
        readers = {name for name, text in _production_sources() if B_LEXEME.search(text)}
        self.assertEqual(readers, set(READERS))

    def test_every_battery_observe_caller_is_listed_with_a_bytes_runner(self):
        calls = {}
        for name, text in _production_sources():
            count = len(re.findall(r"battery_float\.observe\(", text))
            if count and name != "joulewise/battery_float.py":
                calls[name] = count
        self.assertEqual(calls, {name: len(runners) for name, runners in OBSERVE_CALLERS.items()})


    def test_no_reader_is_ungated_and_each_refusal_names_its_proof(self):
        for name, (classification, gate) in READERS.items():
            with self.subTest(reader=name):
                self.assertNotIn("UNGATED", classification)
                self.assertNotIn("NEEDS_SCOPE", gate)
                if classification == "refuses Revision 5" and name not in (
                        "scripts/epoch_equivalence_check.py", "scripts/issue_epoch_continuation.py"):
                    test_name = gate.rsplit(".", 1)[1]
                    source = (ROOT / "tests/test_revision_five_b_readers.py").read_text(encoding="utf-8")
                    self.assertIn(f"def {test_name}(", source)


if __name__ == "__main__":
    unittest.main()
