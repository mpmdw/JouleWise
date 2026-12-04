"""Targeted RL-245 tests. Historical git objects supply code only."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from scripts import bytes_oos_common as oos
from scripts import bytes_oos_analyze as analysis
from scripts import bytes_oos_kit as kit
from scripts import bytes_oos_manifest as manifest
from scripts import bytes_oos_order as order
from scripts import bytes_oos_predict as predict


FIXTURES = oos.ROOT / "tests/fixtures/bytes_oos"
ROSTER = oos.read_json(oos.ROOT / oos.CONFIG / "roster.json")["models"]
SHA = "a" * 64
COMMIT = "b" * 40


def object_source(commit, path):
    git = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=oos.ROOT, capture_output=True)
    if git.returncode:
        raise unittest.SkipTest(f"frozen source object unavailable: {commit}:{path}")
    return git.stdout


def synthetic_manifest(substitution=None):
    models = []
    for i, spec in enumerate(oos.selected_roster(ROSTER, substitution), start=1):
        w, kv, r = (i * 100_000_000, 500_000_000, (i + 5) * 1_000_000_000)
        models.append({
            **spec, "W_bytes": w, "KV_bytes": kv, "R_bytes": r, "b_bytes": w + kv,
            "W_GB": w / 1e9, "KV_GB": kv / 1e9, "R_GB": r / 1e9, "b_GB": (w + kv) / 1e9,
            "role": "heldout", "tier": False, "cell_ids": [f"bytes-{spec['model_id']}-decode"],
            "config_key": f"key_{i}", "kv_sha256": SHA, "headers_sha256": SHA, "fixture_sha256": SHA,
        })
    return {"schema": oos.MANIFEST_SCHEMA, "models": models, "substitution": substitution}


def references():
    return {"test7_passed": False, "boundaries": {
        boundary: {"energy_j": 50, "duration_s": 10, "families": {
            "gross": {"allowance_j": 0.01}, "idle_subtracted": {"allowance_j": 0.01}}}
        for boundary in oos.BOUNDARIES
    }}


def stage1(estimator, with_refs=True):
    rows = []
    for group in oos.GROUPS:
        for i in range(1, 4):
            rows.append({**dict(zip(oos.GROUP_FIELDS, group)), "model": f"fit-{i}", "status": "computed",
                         "role": "fit", "moe": False, "tier": False, "e": float(i), "lower": i - .01,
                         "upper": i + .01, "bytes": i * .4, "resident": i * .6, "time": i * .1,
                         "power": 50.0, "n_passes": 2, "pass_status": "two_pass"})
    frozen = estimator.frozen_predictions(rows, {"models": []}, {"fit-session": references()} if with_refs else {})
    return frozen


def energy_records(name, session, pass_id):
    records = []
    for stratum, count in (("repeat", 1), ("quad", 4)):
        for unit in range(10):
            for member in range(count):
                records.append({
                    "model": name, "session_id": session, "pass_id": pass_id,
                    "stratum": stratum, "unit_id": str(unit), "run_id": f"{stratum}-{unit}-{member}",
                    "status": "succeeded", "flags": [], "excluded": False, "duration_s": 20.0,
                    "rails_j": 100 + unit / 40, "rails_secondary_j": 92 + unit / 40,
                    "rails_anchor_j": .01, "operative": {}, "neg8_inputs": references(),
                    "meter": {"gross_j": 130 + unit / 30, "secondary_j": 120 + unit / 30, "phase_edge_j": .01,
                              "battery_gross_j": 0, "battery_secondary_j": 0, "battery_phase_edge_j": 0, "offset_bound_j": 0,
                              "offset_sensitivity_w": 0},
                })
    return records


class FrozenSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="bytes-oos-code-")
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        cls.builder_file = root / "scripts/bytes_manifest.py"
        cls.estimator_file = root / "joulewise/bytes_analysis.py"
        cls.campaign_file = root / kit.GENERATOR
        for commit, relative, file in (
                ("1aca17e27", "scripts/bytes_manifest.py", cls.builder_file),
                ("1aca17e27", kit.GENERATOR, cls.campaign_file),
                ("f6304fcba", "joulewise/bytes_analysis.py", cls.estimator_file)):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(object_source(commit, relative))
        cls.builder = manifest.frozen_builder(root)

    def estimator(self):
        # This main-line unit test exercises real frozen arithmetic. Archive
        # storage is a seam here and the fixture never asks it for a record.
        fake = types.ModuleType("joulewise.desk_restore")
        fake.__file__ = __file__
        fake.readable_run = lambda *_args, **_kwargs: self.fail("archive seam reached")
        with patch.dict(sys.modules, {"joulewise.desk_restore": fake}):
            return oos.load_code(self.estimator_file, "synthetic_estimator", oos.ESTIMATOR_SHA)

    def test_all_header_fixtures_through_frozen_arithmetic(self):
        expected = {
            "gemma": (2156588652, 14200055868, 603), "glm": (2022553728, 16852202496, 845),
            "nemotron": (1828361576, 17775339392, 726), "minicpm4": (1265521792, 1415925760, 0),
            "minicpm8": (2390120576, 2674216960, 0),
        }
        for model, result in expected.items():
            with self.subTest(model=model):
                value = manifest.fixture_headers(self.builder, FIXTURES / f"{model}.json.gz")
                self.assertEqual((value["W_bytes"], value["R_bytes"], value["additive_classification"]["tensor_count"]),
                                 result)
        generated = manifest.fixture_manifest(self.builder, FIXTURES)
        self.assertEqual(oos.json_bytes(generated), (oos.ROOT / oos.CONFIG / "oos_header_bytes.json").read_bytes())

    def test_unknown_cross_family_and_alias_mutants_refuse(self):
        name = "model.layers.1.self_attn.embed_q.weight"
        for family, added in (("gemma4_text", name), ("glm4_moe_lite", name + ".bad"),
                              ("nemotron_h", "backbone.layers.3.mixer.gate.e_score_correction_bias.bad")):
            with self.subTest(family=family, name=added), self.assertRaisesRegex(ValueError, "unclassified"):
                manifest.headers(self.builder, Path("."), overrides={
                    "config_at": lambda _p: {"model_type": family, "vocab_size": 2},
                    "read_headers": lambda _p: {added: {"stored_bytes": 4, "shape": [2]}},
                })
        with self.assertRaisesRegex(ValueError, "valid k/E"):
            manifest.headers(self.builder, Path("."), overrides={
                "config_at": lambda _p: {"model_type": "qwen3_moe", "vocab_size": 2,
                                         "top_k_experts": 1, "num_experts": 2},
                "read_headers": lambda _p: {
                    "model.embed_tokens.weight": {"stored_bytes": 8, "shape": [2, 2]},
                    "model.layers.1.mlp.switch_mlp.gate_proj.weight": {"stored_bytes": 30, "shape": [2, 2, 2]},
                },
            })

    def test_frozen_digest_mutant(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-mutant-") as scratch:
            path = Path(scratch) / "bad.py"
            path.write_bytes(self.builder_file.read_bytes() + b"# changed\n")
            with self.assertRaisesRegex(oos.Refused, "frozen_source_digest_mismatch"):
                oos.load_code(path, "mutated", oos.BUILDER_SHA)

    def test_prediction_hand_check_and_family_mutants(self):
        estimator = self.estimator()
        frozen, model_manifest = stage1(estimator), synthetic_manifest()
        commitment = predict.commitment(estimator, frozen, model_manifest, sources={})
        name = model_manifest["models"][0]["model"]
        source = frozen["rival_lines"][0]["lines"]["bytes"]
        b = .6
        cell = commitment["groups"][0]["models"][name]["bytes"]
        values = [a + slope * b for a, slope in source["corners"]]
        self.assertEqual(cell["per_pass_j"], {"predicted": source["line"][0] + source["line"][1] * b,
                                             "prediction_lower": min(values), "prediction_upper": max(values)})
        self.assertTrue(commitment["D6_reference_fields_present"])
        self.assertFalse(predict.commitment(estimator, stage1(estimator, False), model_manifest,
                                            sources={})["D6_reference_fields_present"])
        for which, reason in (("family", "predictions_family"), ("envelope", "prediction_mismatch"),
                              ("roster_size", "manifest_family"), ("moe", "manifest_moe_count"),
                              ("bytes", "manifest_bytes"), ("d6", "d6_fields")):
            with self.subTest(mutant=which):
                changed, changed_manifest = deepcopy(commitment), deepcopy(model_manifest)
                if which == "family":
                    changed["H1_checks"] = 12
                elif which == "envelope":
                    changed["groups"][0]["models"][name]["bytes"]["per_pass_j"]["prediction_lower"] += .01
                elif which == "roster_size":
                    changed_manifest["models"].pop()
                elif which == "moe":
                    changed_manifest["models"][0]["moe"] = True
                elif which == "bytes":
                    changed_manifest["models"][0]["W_bytes"] += .1
                else:
                    changed["D6_reference_fields_present"] = False
                with self.assertRaisesRegex(oos.Refused, reason):
                    analysis.checked_inputs(estimator, frozen, changed, changed_manifest)
        with patch.object(estimator, "h1_checks", return_value=21):
            with self.assertRaisesRegex(oos.Refused, "manifest_family"):
                analysis.checked_inputs(estimator, frozen, commitment, model_manifest)

    def test_deterministic_adapter_matches_frozen_h1_and_moe_with_missing_moe(self):
        manifest_data = synthetic_manifest()
        specs = {oos.pack_id(n, p): (p, set(members)) for n, p, members in oos.pack_order(None)}
        sessions, records = [], []
        for index, (pid, (pass_id, ids)) in enumerate(specs.items()):
            if pid in ("bytes-s12-p1", "bytes-s12-p2", "bytes-s10-p2"):
                continue
            sid = f"fixture-{index}"
            sessions.append({"session_id": sid, "pack_id": pid, "pass_id": pass_id})
            for model in manifest_data["models"]:
                if model["model_id"] in ids:
                    records += energy_records(model["model"], sid, pass_id)
        absent = manifest_data["models"][-1]["model"]
        answers = [{**dict(zip(oos.GROUP_FIELDS, g)), "answer": "mixed"} for g in oos.GROUPS]

        def run():
            estim = self.estimator()
            frozen = stage1(estim)
            committed = predict.commitment(estim, frozen, manifest_data, sources={})
            estim.load_records = lambda _src, m, **_kw: records if m["models"] == manifest_data["models"] else None
            actual = analysis.evaluate(estim, frozen, committed, manifest_data, {"models": []}, [None],
                                       None, COMMIT, sessions, specs, {absent: "clock_cutoff"}, answers)
            return estim, frozen, committed, actual

        estimator, frozen, _, actual = run()
        expected = estimator.evaluate(frozen["fit_points"] + actual["points"], {**frozen, "H1_checks": 15})
        self.assertEqual(actual["h1"], [r for r in expected["h1"] if r["role"] == "heldout"])
        self.assertEqual(actual["moe"], expected["moe"])
        self.assertTrue(all(r["answer"] == "missing" for r in actual["moe"]))
        self.assertEqual({r["pass_status"] for r in actual["points"]}, {"one_pass", "two_pass", "no_pass"})
        self.assertEqual(oos.json_bytes(actual), oos.json_bytes(run()[-1]))

    def test_campaign_counts_and_order(self):
        generator = oos.load_code(self.campaign_file, "fixture_campaign")
        models = oos.selected_roster(ROSTER, None)
        files = kit.campaign_files(models, generator, {"sampling": {"warmup_seconds": 5}})
        for model in models:
            directories = kit.config_dirs(model["model_id"], generator.STAGES)
            entries = [entry for d in directories
                       for entry in json.loads(files[Path(d) / "order_manifest.json"])["executed_order"]]
            self.assertEqual(len(entries), 50)
            for d in directories:
                for entry in json.loads(files[Path(d) / "order_manifest.json"])["executed_order"]:
                    raw = files[Path(d) / entry["config"]]
                    obj = json.loads(raw)
                    self.assertEqual(oos.sha(raw), entry["config_sha256"])
                    self.assertEqual(obj["workload_profile"], kit.WORKLOAD)
                    self.assertEqual(obj["quantization"]["bits"], model["bits"])
        schedule = oos.pack_order(None)
        self.assertEqual([oos.pack_id(n, p) for n, p, _ in schedule], [
            "bytes-s10-p1", "bytes-s11-p1", "bytes-s12-p1", "bytes-s12-p2", "bytes-s11-p2", "bytes-s10-p2"])
        self.assertEqual(schedule[-1][2], schedule[0][2][::-1])
        self.assertNotIn(oos.RESERVE, [m["model_id"] for m in models])
        with self.assertRaisesRegex(oos.Refused, "reserve_rule"):
            oos.selected_roster(ROSTER, {"replaces": "glm-4p7-flash", "reason": "smoke_failed",
                                        "evidence_sha256": SHA})

    def test_synthetic_queue_and_blinding_from_frozen_runtime(self):
        root = self.builder_file.parents[1]
        blinding_path = root / "blinding.py"
        queue_path = root / "queue.py"
        blinding_path.write_bytes(object_source("1aca17e27", "joulewise/b6/blinding.py"))
        queue_path.write_bytes(object_source("1aca17e27", "joulewise/b6/queue.py"))
        blinding = oos.load_code(blinding_path, "fixture_blinding")
        queue = oos.load_code(queue_path, "fixture_queue")
        order = [oos.pack_id(n, p) for n, p, _ in oos.pack_order(None)]
        registered_root = root / "registered"
        loop_root = root / "prospective"
        cfg = kit.loop_config({}, order, str(loop_root))
        state = {"base_order": cfg["base_order"], "attempts": [], "round": 1, "packs": {}, "slots": {}}
        regs = {p: types.SimpleNamespace(pack_id=p, target_sessions=1, minimum_sessions=1,
                                        stopping={"end_t0_before": oos.END_T0_BEFORE},
                                        session_shape="fixed", commit_time=0) for p in order}
        for pack in order:
            selected = queue.next_session(state, regs, 1796580000)
            self.assertEqual(selected.packs, (pack,))
            state = queue.consume(state, selected)
            state["attempts"].append({"session_id": pack, "outcomes": {pack: {"status": "counting"}}})
        self.assertIsInstance(queue.next_session(state, regs, 1796580000), queue.Close)

        model = oos.selected_roster(ROSTER, None)[0]
        run = {"model": {"name": model["model"]}, "workload_profile": kit.WORKLOAD}
        self.assertEqual(blinding.configuration_stage(run), "heldout")
        key = blinding.configuration_key(run)
        key_dir = blinding.key_directory(loop_root / "packs", order[0], {"blinding_group": "bytes"})
        self.assertEqual(key_dir, loop_root / "packs/bytes/blinding")
        blinding.factor(key_dir, key, session_id="synthetic")
        withheld = blinding.withheld_path(key_dir, order[0], "synthetic")
        withheld.parent.mkdir(parents=True)
        withheld.write_text("synthetic fixture\n")
        self.assertEqual(withheld, loop_root / "packs/bytes/withheld" / order[0] / "synthetic.runs.csv")
        self.assertFalse(registered_root.exists())

    def test_sizing_disk_budget_matches_frozen_consumer(self):
        import ast
        from fractions import Fraction
        import math

        def frozen_function(relative, name, namespace):
            source = ast.parse(object_source("1aca17e27", relative))
            node = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == name)
            module = ast.Module(body=[node], type_ignores=[])
            exec(compile(module, relative, "exec"), namespace)
            return namespace[name]

        registered = json.loads(object_source("1aca17e27", "configs/b6/registration/sizing_b5.json"))
        source = self.builder_file.parent / "sizing_registration.py"
        source.write_bytes(object_source("1aca17e27", "joulewise/b6/registration.py"))
        registration = oos.load_code(source, "fixture_sizing_registration")
        plan_path = "joulewise/b5/plan.py"
        plan = ast.parse(object_source("1aca17e27", plan_path))
        wait = next(ast.literal_eval(n.value) for n in plan.body if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "SESSION_WAIT_BUDGET_S" for t in n.targets))
        disk_terms = frozen_function("configs/campaigns/bytes_mac_check/registration/derive_sizing.py",
                                     "disk_terms", {"math": math, "window_plan": types.SimpleNamespace(
                                         SESSION_WAIT_BUDGET_S=wait)})
        valid_disk_terms = frozen_function("joulewise/b6/plan_inputs.py", "valid_disk_terms",
                                           {"SESSION_WAIT_BUDGET_S": wait})
        for label, members in (("bytes-s2-p1", ("fixture-a", "fixture-b")),
                               ("bytes-s6-p1", ("fixture-a",))):
            with self.subTest(label=label):
                baseline = registered["packs"][label]
                row = kit.sizing_row("fixture", members, baseline,
                                    {"max_non_request_s": 25, "max_stream_non_request_s": 10},
                                    {name: 120 + i for i, name in enumerate(members)}, disk_terms)
                original_disk, disk = baseline["disk_derivation"], row["disk_derivation"]
                self.assertEqual(set(disk["allowances_by_model"]), {"reference", *members})
                for key in ("fixed_retained_bytes", "stream_rate_bytes_per_s", "wall_rate_bytes_per_s",
                            "session_wait_budget_s"):
                    self.assertEqual(disk[key], original_disk[key])
                self.assertEqual(disk["allowances_by_model"]["reference"],
                                 original_disk["allowances_by_model"]["reference"])
                self.assertEqual(row["T_stream_max_s"], float(max(Fraction(**r["stream_allowance_s"])
                                 for r in disk["allowances_by_model"].values())))
                original_work = Fraction(**original_disk["wall_seconds"])
                work = Fraction(**disk["wall_seconds"])
                self.assertAlmostEqual(row["programmed_span_s"] - float(work),
                                       baseline["programmed_span_s"] - float(original_work), places=9)
                self.assertTrue(valid_disk_terms(disk))
                document = {**registered, "packs": {**registered["packs"], "fixture": row}}
                kit.validate_sizing(oos.json_bytes(document), ["fixture"],
                                    registration.load_sizing, valid_disk_terms)
                disk["required_free_bytes"] += 1
                with self.assertRaisesRegex(oos.Refused, "invalid_sizing_disk_terms"):
                    kit.validate_sizing(oos.json_bytes(document), ["fixture"],
                                        registration.load_sizing, valid_disk_terms)

    def test_wording_exact_and_draft_regenerates(self):
        rules, part = predict.registration_text()
        self.assertEqual(oos.sha(part.removesuffix(predict.WORDING_END)), "8f250ac30eca69c92e12d48460df6b8e87fcd52fe2676cf8bcd6143b5f3581df")
        self.assertEqual((oos.ROOT / oos.ADDENDUM).read_bytes(), predict.draft_text(rules, part))


class OnceOnlyCommitment(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="bytes-oos-once-")
        self.addCleanup(directory.cleanup)
        self.scratch = Path(directory.name)
        self.root = self.scratch / "out"
        self.root.mkdir()
        self.loop = self.scratch / "loop"
        self.sessions = self.loop.parent / "sessions"
        self.missing = self.scratch / "not-opened"

    def run_git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, check=True)

    def run_mode(self, mode, *flags, sessions_root=None):
        args = ["--loop-root", str(self.loop), *flags]
        if sessions_root is not None:
            args += ["--sessions-root", str(sessions_root)]
        if mode == "merge":
            entry = manifest.main
            args = ["--measurement-root", str(self.missing), "merge-oos", "--out",
                    str(self.root / "merged.json"), "--out-root", str(self.root),
                    "--evidence", str(self.missing), *args]
        else:
            entry = predict.main
            args += ["--out-root", str(self.root)]
            if mode == "draft":
                args += ["--draft"]
            else:
                args += ["--stage1-commit", COMMIT, "--analysis-root", str(self.missing)]
                for name in ("--stage1", "--stage1-sha256", "--manifest", "--kv-gap", "--operational-record"):
                    args += [name, str(self.missing)]
        with patch.object(sys, "argv", ["fixture", *args]):
            entry()

    def check_refusals(self, reason, modes=("full", "draft", "merge"), **kwargs):
        for mode in modes:
            with self.subTest(mode=mode, reason=reason), self.assertRaisesRegex(oos.Refused, reason):
                self.run_mode(mode, **kwargs)

    def test_each_existing_commitment_file_refuses_all_modes(self):
        for name in oos.COMMITMENT_FILES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic prior artifact")
            with self.subTest(name=name):
                self.check_refusals("commitment_already_exists")
                self.assertEqual(path.read_bytes(), b"synthetic prior artifact")
            path.unlink()
        target = self.root / "merged.json"
        target.symlink_to(self.missing)
        self.check_refusals("commitment_already_exists", ("merge",))
        # A canonical merge output also identifies the checkout output tree.
        self.run_git("init", "-q")
        staged = self.root / oos.PREDICTIONS
        staged.write_bytes(b"synthetic previous predictions")
        with patch.object(sys, "argv", ["fixture", "merge-oos", "--out", str(self.root / oos.MANIFEST),
                                        "--evidence", str(self.missing), "--loop-root", str(self.loop)]):
            with self.assertRaisesRegex(oos.Refused, "commitment_already_exists"):
                manifest.main()

    def test_each_commitment_file_in_head_refuses_even_if_removed_locally(self):
        self.run_git("init", "-q")
        for name in oos.COMMITMENT_FILES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic committed artifact")
            self.run_git("add", "-A")
            self.run_git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "-qm", "synthetic commitment")
            path.unlink()
            with self.subTest(name=name):
                self.check_refusals("commitment_already_exists")

    def test_loop_and_session_state_refuse_all_modes(self):
        self.loop.mkdir()
        for marker in sorted(oos.LOOP_MARKERS):
            path = self.loop / marker
            path.touch()
            with self.subTest(marker=marker):
                self.check_refusals("postmeasurement_commitment")
            path.unlink()
        self.sessions.mkdir()
        (self.sessions / "r1-bytes-s10-p2-retry-2").mkdir()
        self.check_refusals("postmeasurement_commitment")
        alternative = self.scratch / "custom-sessions"
        alternative.mkdir()
        (alternative / "r2-bytes-s12-p1").mkdir()
        self.check_refusals("postmeasurement_commitment", sessions_root=alternative)

    def test_draft_only_writes_once_and_check_bypasses_state_guard(self):
        self.run_mode("draft")
        self.check_refusals("commitment_already_exists", ("draft",))
        self.loop.mkdir()
        (self.loop / "state.json").touch()
        with patch.object(oos, "require_uncommitted", side_effect=AssertionError("write guard reached")), \
                patch.object(oos, "require_no_measurement", side_effect=AssertionError("state guard reached")):
            self.run_mode("draft", "--check")
            # The other modes reach their normal input reads with the guard bypassed.
            for mode in ("full", "merge"):
                with self.subTest(mode=mode), self.assertRaises(FileNotFoundError):
                    self.run_mode(mode, "--check")
        self.assertEqual((self.root / oos.ADDENDUM).read_bytes(), predict.draft_text(*predict.registration_text()))

    def test_exact_builder_draft_is_promotable_and_other_session_names_are_ignored(self):
        self.run_mode("draft")
        self.run_git("init", "-q")
        self.run_git("add", str(oos.ADDENDUM))
        self.run_git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "-qm", "checked-in builder draft")
        self.sessions.mkdir()
        (self.sessions / "r1-bytes-s1-p1").mkdir()
        # Fixture inputs do not exist. Reaching their read proves the guard
        # recognized the exact starter document and unrelated old session.
        with self.assertRaises(FileNotFoundError):
            self.run_mode("full")
        draft = predict.draft_text(*predict.registration_text())
        oos.emit(self.root, {oos.PREDICTIONS: b"synthetic commitment", oos.ADDENDUM: b"final synthetic addendum"},
                 exclusive=True, draft=draft)
        self.check_refusals("commitment_already_exists")


class OrderingAndPublicRecord(unittest.TestCase):
    def setUp(self):
        self.before, self.merge, self.later = ("1" * 40, "2" * 40, "3" * 40)
        self.start = 1796580000
        self.activity = [
            {"ref": "refs/heads/main", "timestamp": self.iso(self.start + 90),
             "before": self.merge, "after": self.later, "activity_type": "push"},
            {"ref": "refs/heads/main", "timestamp": self.iso(self.start),
             "before": self.before, "after": self.merge, "activity_type": "pr_merge"},
        ]
        self.trees = {self.before: None, self.merge: SHA, self.later: SHA}
        safe = {"capture_free": True, "label_census_sha256": SHA, "process_listing_sha256": SHA}
        self.kv = {"power_or_meter_capture": False, "filler_or_n1_armed": False, "before": safe,
                   "after": safe.copy(), "os_build": "fixture", "registered_os_build": "fixture"}
        self.smoke = {"session_id": "fixture-smoke", "pack_id": "bytes-s10-p1", "kind": "smoke",
                      "measurement_commit": self.later, "t0_epoch_s": self.start + 3600}

    @staticmethod
    def iso(epoch_s):
        return datetime.fromtimestamp(epoch_s, timezone.utc).isoformat()

    def test_exact_hour_and_commit_binding_mutants(self):
        main = order.first_on_main(self.activity, SHA, self.trees.get, through=self.start + 91)
        self.assertEqual(main["main_commit"], self.merge)
        proof = order.check_order(main, [self.smoke], SHA, self.trees.get, self.kv)
        self.assertEqual(proof["lead_seconds"], 3600)
        for fields, reason in (({"t0_epoch_s": self.start + 3599}, "capture_margin"),
                               ({"kind": "session"}, "first_capture_not_smoke"),
                               ({"measurement_commit": self.before}, "measurement_commit_predictions")):
            with self.subTest(mutant=reason), self.assertRaisesRegex(oos.Refused, reason):
                order.check_order(main, [{**self.smoke, **fields}], SHA, self.trees.get, self.kv)
        self.kv["after"]["capture_free"] = False
        with self.assertRaisesRegex(oos.Refused, "kv_capture_not_clear"):
            order.check_order(main, [self.smoke], SHA, self.trees.get, self.kv)

    def test_activity_refuses_unwitnessed_introduction_and_cutoff_change(self):
        with self.assertRaisesRegex(oos.Refused, "main_introduction_not_witnessed"):
            order.first_on_main(self.activity[:1], SHA, self.trees.get, through=self.start + 100)
        after = {"ref": "refs/heads/main", "timestamp": self.iso(order.CUT_OFF_EPOCH + 1),
                 "before": self.later, "after": "4" * 40, "activity_type": "push"}
        self.assertTrue(order.paper_cutoff(self.activity, self.trees.get, now=order.CUT_OFF_EPOCH + 1)["include"])
        with self.assertRaisesRegex(oos.Refused, "main_artifact_missing_or_changed"):
            order.paper_cutoff([after, *self.activity], self.trees.get, now=order.CUT_OFF_EPOCH + 2)

    def test_session_pass_mutant_and_release_record_allowlist(self):
        session = {**self.smoke, "session_id": "fixture-session", "kind": "session"}
        desk = {"captures": [self.smoke, session], "sessions": [{**session, "pass_id": "1"}]}
        with self.assertRaisesRegex(oos.Refused, "session_pass"):
            analysis.session_inputs(desk, synthetic_manifest())
        main = order.first_on_main(self.activity, SHA, self.trees.get, through=self.start + 91)
        proof = order.check_order(main, [self.smoke], SHA, self.trees.get, self.kv)
        proof["word"] = "neither"
        proof["sessions"][0]["energy"] = 123.75
        result = analysis.release_record(prediction=SHA, manifest=SHA, ordering_proof=proof,
            output={"points": [{"status": "missing", "model": "GLM-4.7-Flash-4bit", "e": 123.75}], "answer": "active"})
        self.assertNotIn(b"123.75", oos.json_bytes(result))
        self.assertNotIn(b"neither", oos.json_bytes(result))
        self.assertNotIn(b'"answer"', oos.json_bytes(result))
        self.assertEqual(result["counts"]["missing_or_refused_models"], 1)

    def test_read_pack_named_export_and_refuse_cross_loop_locator(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-export-") as scratch:
            root = Path(scratch)
            loop = root / "oos"
            sid, pack = "synthetic", "bytes-s10-p1"
            base = root / "sessions" / sid
            archive, export = base / "archive", base / "export"
            sidecar = export / pack / (sid + ".session.json")
            sidecar.parent.mkdir(parents=True)
            withheld = loop / "packs/bytes/withheld" / pack / (sid + ".runs.csv")
            obj = {"session_id": sid, "pack_id": pack, "blinding": {
                "group": "bytes", "pass_id": 1, "withheld": {"path": str(withheld)}
            }}
            sidecar.write_bytes(oos.json_bytes(obj))
            session = {"session_id": sid, "pack_id": pack, "pass_id": 1, "archive": str(archive),
                       "export": str(export)}
            self.assertEqual(analysis.export_sources([session], loop), [sidecar.parent])
            obj["blinding"]["withheld"]["path"] = str(root / "other" / withheld.name)
            sidecar.write_bytes(oos.json_bytes(obj))
            with self.assertRaisesRegex(oos.Refused, "oos_export_binding"):
                analysis.export_sources([session], loop)

    def test_digest_mismatches_refuse_before_reading_json(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-digest-") as scratch:
            target = Path(scratch) / "input.json"
            target.write_bytes(b"mutant, never parsed")
            with self.assertRaisesRegex(oos.Refused, "digest_mismatch"):
                oos.checked_json(target, SHA)
