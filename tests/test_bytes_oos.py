"""Targeted RL-245 tests. Historical git objects supply code only."""
import ast
from collections.abc import Mapping
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import gzip
from importlib import import_module
from pathlib import Path
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

from tests.git_fixture import init_git_fixture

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


@contextmanager
def module_stubs(stubs):
    """Restore only the stubs. Real imports must stay paired with their package attributes."""
    missing = object()
    previous = {name: sys.modules.get(name, missing) for name in stubs}
    try:
        sys.modules.update(stubs)
        yield
    finally:
        for name, module in previous.items():
            if module is missing:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def object_source(commit, path):
    git = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=oos.ROOT, capture_output=True)
    if git.returncode:
        raise unittest.SkipTest(f"frozen source object unavailable: {commit}:{path}")
    return git.stdout


def frozen_definitions(path, names, namespace):
    tree = ast.parse(object_source("1aca17e27", path))
    definitions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))
                   and node.name in names]
    exec(compile(ast.Module(body=definitions, type_ignores=[]), path, "exec"), namespace)
    return namespace


def synthetic_manifest(substitution=None):
    models = []
    for i, spec in enumerate(oos.selected_roster(ROSTER, substitution), start=1):
        w, kv, r = (i * 100_000_000, 500_000_000, (i + 5) * 1_000_000_000)
        models.append({
            **spec, "W_bytes": w, "KV_bytes": kv, "R_bytes": r, "b_bytes": w + kv,
            "W_GB": w / 1e9, "KV_GB": kv / 1e9, "R_GB": r / 1e9, "b_GB": (w + kv) / 1e9,
            "role": "heldout", "tier": False, "cell_ids": [f"bytes-{spec['model_id']}-decode"],
            "config_key": f"key_{i}", "kv_sha256": SHA, "headers_sha256": SHA, "fixture_sha256": SHA,
            "model_artifact_sha256": SHA, "runtime_identity_sha256": SHA,
        })
    return {"schema": oos.MANIFEST_SCHEMA, "models": models, "substitution": substitution}


def synthetic_runtime_pin(model, stack=None, *, model_root=kit.MODEL_ROOT):
    from joulewise.identity_pins import STACK_IDENTITY_FIELDS, stack_identity_sha256

    if stack is None:
        stack = dict.fromkeys(STACK_IDENTITY_FIELDS, "synthetic")
        stack["model_artifact_sha256"] = SHA
    return {"model_source": str(Path(model_root) / model["repo"]), "model_revision": model["revision"],
            "model_artifact_sha256": SHA, "runtime_identity_sha256": stack_identity_sha256(stack),
            "stack_identity": stack}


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
        # The frozen source uses both "from joulewise import desk_restore"
        # and "from joulewise.desk_restore import readable_run".
        with patch.object(import_module("joulewise"), "desk_restore", fake, create=True), \
                module_stubs({fake.__name__: fake}):
            estimator = oos.load_code(self.estimator_file, "synthetic_estimator", oos.ESTIMATOR_SHA)
        self.assertIs(estimator.desk_restore, fake)
        self.assertIs(estimator.readable_run, fake.readable_run)
        self.assertIs(estimator.student_t_quantile,
                      import_module("joulewise.analysis_engine.distributions").student_t_quantile)
        self.assertIs(estimator.read_bytes, import_module("joulewise.desk_compress").read_bytes)
        return estimator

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

    def test_kv_pin_matches_frozen_harvest_runtime_comparison(self):
        @dataclass
        class Quantization:
            name: str = "synthetic"

        model = ROSTER[0]
        with tempfile.TemporaryDirectory(prefix="bytes-oos-kv-") as scratch:
            root = Path(scratch)
            real = root / "volume" / model["repo"]
            real.mkdir(parents=True)
            alias = root / "jw_models"
            alias.symlink_to(root / "volume", target_is_directory=True)
            directory = alias / model["repo"]
            (real / "config.json").write_text("{}")
            receipt, identity = self.kv_receipt_and_member_identity(directory, model, Quantization())
            self.assertEqual(receipt["model_dir"], str(real.resolve()))
            self.assertEqual(receipt["runtime_pin"]["model_source"], str(directory))
        pin = oos.runtime_pin(receipt["runtime_pin"], model, directory)

        source = "joulewise/b5/harvest.py"
        pin_schema = "synthetic-identity-pins"
        scope = frozen_definitions(source, {"model_identity"}, {
            "Mapping": Mapping, "read_json": oos.read_json, "IDENTITY_PINS_SCHEMA": pin_schema,
            "_is_sha256": lambda s: isinstance(s, str) and re.fullmatch(r"[0-9a-f]{64}", s),
            "_relative_to": lambda path, root: path.relative_to(root).as_posix(),
        })
        with tempfile.TemporaryDirectory(prefix="bytes-oos-harvest-") as scratch:
            root = Path(scratch)
            pack, archive = root / "pack", root / "archive"
            pack.mkdir()
            pins_path = archive / "sources/inputs/identity_pins.json"
            pins_path.parent.mkdir(parents=True)
            pins_path.write_bytes(oos.json_bytes({"schema": pin_schema, "units": {model["model_id"]: pin}}))
            (pack / "plan_tree.json").write_bytes(oos.json_bytes({
                "arm_attachments": {"identity_pin_projection": {"identity_units": [{
                    "identity_unit_id": model["model_id"], "config_inventory": [{"path": "fixture.json"}],
                }]}}
            }))
            harvest = types.SimpleNamespace(
                pack_copy=pack, repo_root_copy=root, archive=archive, emit=Mock(), identity_checks={},
                roster={"members": [{"run_id": "fixture", "config_path": "pack/fixture.json", "kind": "science"}]},
                members={"fixture": {"status": "succeeded", "identity": identity}}, _reference_model_identity=Mock(),
            )
            scope["model_identity"](harvest)
            harvest.emit.assert_not_called()
            self.assertTrue(harvest.identity_checks["model_identity"]["members_compared"])
            identity["runtime_identity_sha256"] = "1" * 64
            scope["model_identity"](harvest)
            self.assertEqual(harvest.emit.call_args.args, ("model.identity_mismatch",))

    def kv_receipt_and_member_identity(self, directory, model, quantization):
        # Patch the modules kv_with_runtime_pin imports even if another test
        # left a stale reference on the parent package.
        adapters = import_module("joulewise.adapters")
        identity_pins = import_module("joulewise.identity_pins")
        schemas = import_module("joulewise.schemas")

        config = types.SimpleNamespace(
            model=types.SimpleNamespace(source=str(directory), revision=model["revision"]),
            workload_profile=types.SimpleNamespace(prompt_tokens=2048, output_tokens=512),
            quantization=quantization,
        )
        loaded_model = types.SimpleNamespace(parameters=lambda: {})
        runtime = Mock()
        runtime.name = "mlx"
        runtime._model = loaded_model
        runtime.prepare.return_value = types.SimpleNamespace(
            ok=True, metadata={"load_wall_time_s": 8.0, "adapter": "mlx_runtime", "mlx_version": "synthetic"})
        runtime.identity_projection_metadata.return_value = {
            "model": {"artifact_identity": {"sha256": SHA}}, "tokenizer": {"identifier": "synthetic-model"},
            "sampler": {"temperature": 0.0},
            "output_policy": {"name": "fixed_budget_exact", "requested_tokens": 512,
                              "stop_condition": "requested_tokens_emitted"},
        }
        telemetry = Mock()
        telemetry.name = "synthetic-telemetry"
        device = {"device": "fixture", "boundary": "synthetic", "rail_manifest": ["fixture-rail"]}
        telemetry.device_metadata.return_value = device
        fake_mlx = types.ModuleType("mlx")
        fake_mlx.core = types.SimpleNamespace(eval=Mock(), array=list)
        load = Mock(side_effect=AssertionError("a second model load"))
        modules = {"mlx": fake_mlx, "mlx.core": fake_mlx.core, "mlx_lm": types.SimpleNamespace(load=load),
                   "mlx_lm.models.cache": types.SimpleNamespace(make_prompt_cache=Mock()),
                   "joulewise.adapters.mlx_runtime": types.SimpleNamespace(
                       _synthetic_prompt_tokens=lambda _tokenizer, count: [0] * count)}
        generate = Mock(return_value=({"cache_bytes": 10, "layers": []}, {"cache_bytes": 30, "layers": []}))
        frozen_kv = manifest.with_globals(self.builder.kv, generate_cache=generate)
        builder = types.SimpleNamespace(kv=frozen_kv)
        raw_config = {"hardware_target": {"id": "fixture"}}
        with module_stubs(modules), patch.object(schemas.BenchmarkConfig, "from_mapping",
                return_value=config), patch.object(adapters, "resolve_runtime", return_value=(runtime, None)) as resolve, \
                patch.object(adapters, "resolve_telemetry", return_value=(telemetry, None)), \
                patch.object(identity_pins, "scientific_config_identity_sha256", return_value=SHA), \
                patch.object(manifest.platform, "system", return_value="Darwin"), \
                patch.object(manifest.platform, "platform", return_value="synthetic-os"), \
                patch.object(manifest.platform, "machine", return_value="synthetic-machine"), \
                patch.object(manifest, "time", types.SimpleNamespace(monotonic=Mock(side_effect=(2.0, 14.0)))), \
                patch.object(time, "sleep") as settle:
            for group, key, wrong in (("model", "source", str(directory.parent)),
                                       ("model", "revision", COMMIT),
                                       ("workload_profile", "prompt_tokens", 2047),
                                       ("workload_profile", "output_tokens", 511)):
                data = getattr(config, group)
                prior = getattr(data, key)
                setattr(data, key, wrong)
                with self.subTest(key=key), self.assertRaisesRegex(oos.Refused, "kv_runtime_config"):
                    manifest.kv_with_runtime_pin(builder, directory, model["revision"], raw_config)
                setattr(data, key, prior)
            resolve.assert_not_called()
            receipt = manifest.kv_with_runtime_pin(builder, directory, model["revision"], raw_config)
            resolve.assert_called_once()
        runtime.prepare.assert_called_once_with(config)
        runtime.cleanup.assert_called_once_with(config)
        load.assert_not_called()
        settle.assert_called_once_with(5.0)
        self.assertEqual((receipt["wall_s"], receipt["KV_bytes"]), (20, 20))
        self.assertEqual([call.args[0] for call in generate.call_args_list], [loaded_model, loaded_model])
        self.assertEqual([call.kwargs for call in generate.call_args_list], [{"output_tokens": 4}, {}])
        with self.assertRaisesRegex(oos.Refused, "C4_runtime_identity"):
            oos.runtime_pin({**receipt["runtime_pin"], "runtime_identity_sha256": "1" * 64}, model, directory)
        # Construct the science member's identity from controller-shaped inputs.
        member_metadata = {"platform": "synthetic-os", "machine": "synthetic-machine", "device": device,
                           "quantization": {"name": "synthetic"},
                           "adapters": {"runtime": {"name": "mlx", "prepare_metadata": {
                               "adapter": "mlx_runtime", "mlx_version": "synthetic"}},
                               "telemetry": {"name": "synthetic-telemetry"}},
                           "workload_provenance": runtime.identity_projection_metadata.return_value}
        source = "joulewise/identity_pins.py"
        self.assertEqual(Path(identity_pins.__file__).read_bytes(), object_source("1aca17e27", source))
        stack = identity_pins.build_stack_identity(raw_config, member_metadata)
        return receipt, identity_pins.derive_model_runtime_config(stack, SHA)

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
        self.assertEqual(set(commitment["groups"][0]["models"][name]), {"bytes", "resident"})
        committed_time = commitment["groups"][0]["time"]
        for key, value in frozen["rival_lines"][0]["lines"]["time"].items():
            self.assertEqual(committed_time[key], value)
        self.assertEqual(committed_time["x"], "two-pass mean measured decode time / 512")
        self.assertEqual(commitment["headline"], {"selection": "primary", "basis": "gross primary",
                                                    "boundaries": ["rails", "DC input", "rest"]})
        self.assertEqual(commitment["end_t0_before"], "2026-12-11T16:00:00-08:00")
        wrong_stage_family = {**frozen, "H1_checks": 15}
        with self.assertRaisesRegex(oos.Refused, "stage1_identity"):
            predict.read_lines(wrong_stage_family)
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
        wrong_models = deepcopy(model_manifest["models"])
        wrong_models[0]["moe"] = True
        with patch.object(oos, "validate_manifest", return_value=wrong_models):
            with self.assertRaisesRegex(oos.Refused, "manifest_moe_count"):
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
        files = kit.campaign_files(models, generator, {"hardware_target": {}, "sampling": {"warmup_seconds": 5}})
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
                    self.assertEqual(obj["workload_profile"], {"name": "bytes_synthetic_2048_decode_512",
                        "prompt_tokens": 2048, "output_tokens": 512, "repetitions": 1, "warmup_runs": 1})
                    self.assertEqual(obj["quantization"]["bits"], model["bits"])
                    self.assertEqual(obj["hardware_target"]["notes"], "BYTES prospective model under RL-245")
        schedule = oos.pack_order(None)
        self.assertEqual([oos.pack_id(n, p) for n, p, _ in schedule], [
            "bytes-s10-p1", "bytes-s11-p1", "bytes-s12-p1", "bytes-s12-p2", "bytes-s11-p2", "bytes-s10-p2"])
        self.assertEqual(schedule[-1][2], schedule[0][2][::-1])
        self.assertNotIn(oos.RESERVE, [m["model_id"] for m in models])
        with self.assertRaisesRegex(oos.Refused, "reserve_rule"):
            oos.selected_roster(ROSTER, {"replaces": "glm-4p7-flash", "reason": "smoke_failed",
                                        "evidence_sha256": SHA})
        with self.assertRaisesRegex(oos.Refused, "reserve_rule"):
            oos.selected_roster(ROSTER, {"replaces": "minicpm5-2b-4bit", "reason": "load_or_kv_failed",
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

    def sizing_consumers(self):
        import ast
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
        return registered, disk_terms, registration.load_sizing, valid_disk_terms

    def test_sizing_disk_budget_matches_frozen_consumer(self):
        from fractions import Fraction

        registered, disk_terms, load_sizing, valid_disk_terms = self.sizing_consumers()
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
                self.assertEqual(row["T_stream_max_s"], baseline["T_stream_max_s"])
                original_work = Fraction(**original_disk["wall_seconds"])
                work = Fraction(**disk["wall_seconds"])
                self.assertAlmostEqual(row["programmed_span_s"] - float(work),
                                       baseline["programmed_span_s"] - float(original_work), places=9)
                self.assertTrue(valid_disk_terms(disk))
                margin = 1 + Fraction(str(baseline["measured_margin"]))
                for i, model in enumerate(members):
                    row_allowance = disk["allowances_by_model"][model]
                    self.assertEqual(row_allowance["count"], 50)
                    self.assertEqual(Fraction(**row_allowance["stream_allowance_s"]),
                                     (120 + i - 5 + 10) * margin)
                document = {**registered, "packs": {**registered["packs"], "fixture": row}}
                kit.validate_sizing(oos.json_bytes(document), ["fixture"],
                                    load_sizing, valid_disk_terms)
                disk["required_free_bytes"] += 1
                with self.assertRaisesRegex(oos.Refused, "invalid_sizing_disk_terms"):
                    kit.validate_sizing(oos.json_bytes(document), ["fixture"],
                                        load_sizing, valid_disk_terms)

    def test_emitted_pack_literals_and_sizing(self):
        baseline, disk_terms, load_sizing, valid_disk_terms = self.sizing_consumers()
        with tempfile.TemporaryDirectory(prefix="bytes-oos-kit-") as scratch:
            root = Path(scratch)
            safe = {"capture_free": True, "label_census_sha256": SHA, "process_listing_sha256": SHA}
            gap_path = root / "gap.json"
            models = oos.selected_roster(ROSTER, None)
            receipts, timing = {}, {}
            for model in models:
                model_id = model["model_id"]
                receipt = root / (model_id + ".json")
                raw = oos.json_bytes({"runtime_pin": synthetic_runtime_pin(model), "wall_s": 120})
                receipt.write_bytes(raw)
                receipts[model_id] = str(receipt)
                timing[model_id] = {"wall_s": 120, "kv_sha256": oos.sha(raw)}
            gap_path.write_bytes(oos.json_bytes({
                "models": timing,
                "before": safe, "after": safe, "os_build": "fixture", "registered_os_build": "fixture",
                "power_or_meter_capture": False, "filler_or_n1_armed": False,
            }))
            sources = {kit.SIZING: baseline, kit.IDENTITY: {"units": {}}, kit.SMOKE: {}, kit.B6 / "loop_bytes.json": {}}
            template = root / kit.B6 / "registration_template.json"
            template.parent.mkdir(parents=True)
            template.write_text("{}")
            bpt = types.SimpleNamespace(
                configs=types.SimpleNamespace(raw_json=oos.json_bytes, STAGES=("stage1", "stage2", "stage3")),
                ESTIMATORS=[{"name": "fixture"}], Registration=lambda data: data, validate=lambda *a, **kw: [],
                load_catalog=lambda _: types.SimpleNamespace(sha256=SHA, codes={"cell.below_minimum"},
                                                             entry=lambda _: {"effect": "EXCLUDE"}),
                tree_files=lambda value, _root: ({Path(value["plan_tree_ref"]): b"synthetic tree"}, {}),
            )
            modules = {"joulewise.b6.plan_inputs": types.SimpleNamespace(valid_disk_terms=valid_disk_terms),
                       "joulewise.b6.registration": types.SimpleNamespace(load_sizing=load_sizing)}
            inputs = {"registered_sizing_evidence": {"max_non_request_s": 25, "max_stream_non_request_s": 10},
                      "kv_gap": str(gap_path), "identity": receipts}
            with module_stubs(modules), patch.object(oos, "load_code", side_effect=(
                    bpt, types.SimpleNamespace(disk_terms=disk_terms))), patch.object(
                        kit, "baseline", side_effect=lambda _root, path: sources[path]), patch.object(
                            kit, "validate_sizing", wraps=kit.validate_sizing) as validation:
                kit.build_packs(root, models, None, inputs)
                self.assertEqual(validation.call_count, 2)
            first = models[0]["model_id"]
            for field, wrong in (("wall_s", 121), ("kv_sha256", "1" * 64)):
                changed = {**timing, first: {**timing[first], field: wrong}}
                with self.subTest(field=field), self.assertRaisesRegex(oos.Refused, "kv_receipt_binding"):
                    kit.identity_pins({"units": {}}, models, receipts, changed)
            loop = oos.read_json(root / kit.LOOP)
            self.assertEqual(loop["loop_root"], "/Users/edr/night-b6/loop-bytes-oos")
            self.assertEqual(loop["pack_ids"], loop["base_order"])
            self.assertEqual(loop["pack_ids"], [
                "bytes-s10-p1", "bytes-s11-p1", "bytes-s12-p1", "bytes-s12-p2", "bytes-s11-p2", "bytes-s10-p2"])
            pins = oos.read_json(root / kit.IDENTITY)["units"]
            for number, p, members in oos.pack_order(None):
                pack = oos.pack_id(number, p)
                reg = oos.read_json(root / kit.B6 / "packs" / pack / "registration.json")
                self.assertEqual(reg["blinding_group"], "bytes")
                self.assertEqual(reg["flag_effects"]["cell.below_minimum"], "DISCLOSE")
                self.assertEqual(reg["bytes_pass"], p)
                self.assertEqual(reg["stopping"], {"count": 1, "end_t0_before": "2026-12-11T16:00:00-08:00",
                                                   "precision": None})
                self.assertEqual((reg["target_sessions"], reg["minimum_sessions"], reg["interleave"],
                                  reg["reference_cadence"], reg["session_shape"]), (1, 1, "none", "session_half", "fixed"))
                self.assertEqual(reg["pack_unit"], ["bytes-" + model_id for model_id in members])
                self.assertEqual([module["run_count"] for module in reg["modules"]], [50] * len(members))
                self.assertEqual({module["phase"] for module in reg["modules"]}, {"decode"})
                sized = oos.read_json(root / kit.SIZING)["packs"][pack]
                self.assertEqual(sized["source"]["frozen_baseline_pack"],
                                 "bytes-s2-p1" if len(members) == 2 else "bytes-s6-p1")
                self.assertEqual(set(sized["disk_derivation"]["allowances_by_model"]), {"reference", *members})
                for model_id in members:
                    self.assertEqual(pins[model_id]["runtime_identity_sha256"],
                                     oos.read_json(receipts[model_id])["runtime_pin"]["runtime_identity_sha256"])

    def test_kit_refuses_runtime_pin_from_another_model_root(self):
        model = oos.selected_roster(ROSTER, None)[0]
        model_id = model["model_id"]
        with tempfile.TemporaryDirectory(prefix="bytes-oos-kit-source-") as scratch:
            root = Path(scratch)
            receipt = root / "kv.json"
            raw = oos.json_bytes({"runtime_pin": synthetic_runtime_pin(model, model_root=root / "elsewhere"),
                                  "wall_s": 120})
            receipt.write_bytes(raw)
            gap = {model_id: {"wall_s": 120, "kv_sha256": oos.sha(raw)}}
            with self.assertRaisesRegex(oos.Refused, "C4_model_identity"):
                kit.identity_pins({"units": {}}, [model], {model_id: receipt}, gap)

    def test_merge_fixture_bindings_and_gemma_disclosure(self):
        from joulewise.identity_pins import stack_identity_sha256

        with tempfile.TemporaryDirectory(prefix="bytes-oos-merge-") as scratch, \
                patch.object(manifest, "MODEL_ROOT", Path(scratch) / "jw_models"):
            root = Path(scratch)
            volume = root / "volume"
            volume.mkdir()
            manifest.MODEL_ROOT.symlink_to(volume, target_is_directory=True)
            models = oos.selected_roster(ROSTER, None)
            evidence = {}
            for model in models:
                key = model["model_id"]
                fixture = FIXTURES / model["fixture"]
                header = manifest.fixture_headers(self.builder, fixture)
                directory = manifest.MODEL_ROOT / model["repo"]
                directory.mkdir(parents=True)
                (directory / "config.json").write_text(json.loads(gzip.decompress(fixture.read_bytes()))["config"])
                for name in ("tokenizer.json", "tokenizer_config.json"):
                    (directory / name).write_text("{}")
                identity = self.builder.identity(directory, {}, model["revision"])
                self.assertNotEqual(identity["model_dir"], str(directory))
                header.update(tokenizer=identity["tokenizer"])
                after = {"cache_bytes": 1024, "layers": []}
                before = {"cache_bytes": 2048, "layers": []}
                if key == "gemma4-26b-a4b":
                    before["layers"] = [{"cache_class": "RotatingKVCache", "cache_bytes": 2048,
                                         "allocated_capacity": 2048, "occupied_length": 2048}] * 25 + [{"cache_class": "KVCache"}] * 5
                    after["layers"] = [{"cache_class": "RotatingKVCache", "cache_bytes": 1024,
                                        "allocated_capacity": 1024, "occupied_length": 2560}] * 25 + [{"cache_class": "KVCache"}] * 5
                    before["cache_bytes"], after["cache_bytes"] = 2048 * 25, 1024 * 25
                pin = synthetic_runtime_pin(model, model_root=manifest.MODEL_ROOT)
                kv = {**identity, "runtime_pin": pin, "wall_s": 120,
                      "schema_version": "joulewise.bytes_kv.v1", **self.builder.kv_record(before, after)}
                paths = evidence[key] = {"headers": root / (key + ".headers"),
                                         "kv": root / (key + ".kv"), "fixture": fixture}
                paths["headers"].write_bytes(oos.json_bytes(header))
                paths["kv"].write_bytes(oos.json_bytes(kv))
            keys = {m["model_id"]: m["model_id"] for m in models}
            result = manifest.merged_manifest(self.builder, ROSTER, None, evidence, keys)
            addendum = predict.render_addendum(
                {"groups": [], "D6_reference_fields_present": False,
                 "sources": {"kv_gap_sha256": SHA, "stage1_sha256": SHA}},
                result, *predict.registration_text(), {"prior_mbp_loads": "synthetic", "router_findings": "synthetic"})
            self.assertIn(b"- C4 file and runtime identity digests are pinned in the OOS manifest from the KV-gap receipts.",
                          addendum)
            gemma = next(r for r in result["models"] if r["model_id"] == "gemma4-26b-a4b")
            self.assertAlmostEqual(gemma["gemma4_cache"]["excess_percent_of_b"],
                                   100 * 25 * 1024 * (0.5 - 1 / 512) / gemma["b_bytes"], places=16)
            self.assertEqual((gemma["gemma4_cache"]["sliding_layers"], gemma["gemma4_cache"]["total_layers"]),
                             (25, 30))
            self.assertEqual({m["role"] for m in result["models"]}, {"heldout"})
            self.assertEqual(len(result["models"]), 5)
            self.assertEqual(sum(m["moe"] for m in result["models"]), 3)
            self.assertIsNone(result["substitution"])
            for row in result["models"]:
                key = row["model_id"]
                self.assertIs(row["tier"], False)
                self.assertEqual(row["cell_ids"], [f"bytes-{key}-decode"])
                self.assertEqual(row["designation"], "ar_triple" if row["moe"] else "pair")
                self.assertEqual(row["config_key"], key)
                self.assertEqual(row["b_bytes"], row["W_bytes"] + row["KV_bytes"])
                self.assertEqual(row["kv_sha256"], oos.sha(evidence[key]["kv"].read_bytes()))
                self.assertEqual(row["headers_sha256"], oos.sha(evidence[key]["headers"].read_bytes()))
                self.assertEqual(row["fixture_sha256"], oos.sha(evidence[key]["fixture"].read_bytes()))
                self.assertEqual(row["runtime_identity_sha256"], oos.read_json(
                    evidence[key]["kv"])["runtime_pin"]["runtime_identity_sha256"])
            item = evidence["gemma4-26b-a4b"]
            gemma_kv = oos.read_json(item["kv"])
            for defect in ("prefill count", "end count", "end length"):
                changed = deepcopy(gemma_kv)
                if defect == "prefill count":
                    changed["after_prefill"]["layers"][0]["cache_class"] = "KVCache"
                elif defect == "end count":
                    changed["after_last_token"]["layers"][-1]["cache_class"] = "RotatingKVCache"
                else:
                    changed["after_last_token"]["layers"].append({"cache_class": "KVCache"})
                with self.subTest(defect=defect), self.assertRaisesRegex(oos.Refused, "gemma4_cache_shape"):
                    manifest.gemma_disclosure(changed, gemma["b_bytes"])
            for field, wrong in (("model_source", str(root / "unrelated")),
                                 ("model_revision", COMMIT), ("model_artifact_sha256", "1" * 64)):
                changed = deepcopy(gemma_kv)
                changed["runtime_pin"][field] = wrong
                if field == "model_artifact_sha256":
                    # The stack hash remains valid while the receipt's file digest disagrees.
                    self.assertEqual(stack_identity_sha256(changed["runtime_pin"]["stack_identity"]),
                                     changed["runtime_pin"]["runtime_identity_sha256"])
                item["kv"].write_bytes(oos.json_bytes(changed))
                reason = "C4_runtime_identity" if field == "model_artifact_sha256" else "C4_model_identity"
                with self.subTest(field=field), self.assertRaisesRegex(oos.Refused, reason):
                    manifest.merged_manifest(self.builder, ROSTER, None, evidence, keys)
            other = root.resolve() / "elsewhere" / gemma["repo"]
            shutil.copytree(manifest.MODEL_ROOT / gemma["repo"], other)
            identity = self.builder.identity(other, {}, gemma["revision"])
            for defect, receipt in (
                ("wrong resolved directory", {**gemma_kv, "model_dir": identity["model_dir"]}),
                ("self-consistent alternate source", {**gemma_kv, **identity, "runtime_pin": {
                    **gemma_kv["runtime_pin"], "model_source": str(other),
                }}),
            ):
                item["kv"].write_bytes(oos.json_bytes(receipt))
                with self.subTest(defect=defect), self.assertRaisesRegex(oos.Refused, "C4_model_identity"):
                    manifest.merged_manifest(self.builder, ROSTER, None, evidence, keys)
            item["kv"].write_bytes(oos.json_bytes(gemma_kv))
            prior = oos.read_json(item["headers"])
            item["headers"].write_bytes(oos.json_bytes({**prior, "W_bytes": prior["W_bytes"] + 1}))
            with self.assertRaisesRegex(oos.Refused, "header_fixture_mismatch"):
                manifest.merged_manifest(self.builder, ROSTER, None, evidence, keys)
            item["headers"].write_bytes(oos.json_bytes(prior))
            fixture = item.pop("fixture")
            with self.assertRaisesRegex(oos.Refused, "fixture_missing"):
                manifest.merged_manifest(self.builder, ROSTER, None, evidence, keys)
            altered = root / fixture.name
            altered.write_bytes(fixture.read_bytes() + b"synthetic appended bytes")
            item["fixture"] = altered
            with self.assertRaisesRegex(oos.Refused, "header_fixture_digest"):
                manifest.merged_manifest(self.builder, ROSTER, None, evidence, keys)

    def test_wording_exact_and_draft_regenerates(self):
        rules, part = predict.registration_text()
        self.assertEqual(oos.sha(part.removesuffix(predict.WORDING_END)), "8f250ac30eca69c92e12d48460df6b8e87fcd52fe2676cf8bcd6143b5f3581df")
        # The builder draft still regenerates byte-for-byte: its digest is the draft blob that main
        # carried before the RL-245 commitment (PR #1042).
        draft = predict.draft_text(rules, part)
        self.assertEqual(oos.sha(draft), "f27d9a64a4c16d8bacdd9a66e1b324da1395c16203821fa8fb429413b2d652cb")
        # Since the commitment main carries the filled addendum and the three committed files. Pin the
        # Gate-1-verified bytes unconditionally so neither drift nor a revert to the draft can pass.
        addendum = (oos.ROOT / oos.ADDENDUM).read_bytes()
        self.assertNotEqual(addendum, draft)
        self.assertEqual(addendum.count(part), 1)
        self.assertEqual(oos.sha(addendum), "97249ec62469ca1c1ca028879b97befef97372f230c2a8743d3b8e2e794cef03")
        predictions = (oos.ROOT / oos.PREDICTIONS).read_bytes()
        self.assertEqual(oos.sha(predictions), "7a2bc1c1b98b4d0d87f8bcca140eb96acfbb8f54e515d3fb9201b45d37c428e9")
        sidecar = (oos.ROOT / oos.PREDICTIONS.with_suffix(".sha256")).read_bytes()
        self.assertEqual(oos.sha(sidecar), "aff1dccf32ba9c4bce21eb7ec793afebb22d8f206618910803d08595fe03616f")
        self.assertTrue(sidecar.startswith(oos.sha(predictions).encode()))
        self.assertEqual(oos.sha((oos.ROOT / oos.MANIFEST).read_bytes()),
                         "7b028484ef14ec5d647ea32d48adceac97e96a5d890fa744a1056f534e50bc35")
        with tempfile.TemporaryDirectory(prefix="bytes-oos-wording-") as scratch:
            root = Path(scratch)
            for relative, raw in ((predict.RULES, rules), (predict.TEMPLATES, b"altered\n" + part)):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            with patch.object(oos, "ROOT", root), self.assertRaisesRegex(oos.Refused, "ruling_wording_mismatch"):
                predict.registration_text()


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
        init_git_fixture(self.root, "-q")
        staged = self.root / oos.PREDICTIONS
        staged.write_bytes(b"synthetic previous predictions")
        with patch.object(sys, "argv", ["fixture", "merge-oos", "--out", str(self.root / oos.MANIFEST),
                                        "--evidence", str(self.missing), "--loop-root", str(self.loop)]):
            with self.assertRaisesRegex(oos.Refused, "commitment_already_exists"):
                manifest.main()

    def test_each_commitment_file_in_head_refuses_even_if_removed_locally(self):
        init_git_fixture(self.root, "-q")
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
        for marker in ("state.json", "attempts.jsonl", "collection.active", "loop.lock", "packs", "staging", "mail", "wake"):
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

    def test_measurement_lineage_refuses_dirty_or_unauthorized_changes(self):
        init_git_fixture(self.root, "-q")
        seed = self.root / "seed"
        seed.write_text("synthetic baseline")
        self.run_git("add", "-A")
        commit = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                  "-c", "commit.gpgsign=false", "commit", "-qm")
        self.run_git(*commit, "synthetic baseline")
        base = subprocess.check_output(["git", "-C", str(self.root), "rev-parse", "HEAD"], text=True).strip()
        loop = self.root / kit.LOOP
        loop.parent.mkdir(parents=True)
        loop.write_text("{}")
        self.run_git("add", "-A")
        self.run_git(*commit, "synthetic OOS loop")
        with patch.object(oos, "BASE", base):
            kit.check_lineage(self.root)
            seed.write_text("synthetic worktree change")
            with self.assertRaisesRegex(oos.Refused, "measurement_checkout_dirty"):
                kit.check_lineage(self.root)
            self.run_git("add", "-A")
            self.run_git(*commit, "synthetic unauthorized lane edit")
            with self.assertRaisesRegex(oos.Refused, "measurement_diff_scope"):
                kit.check_lineage(self.root)

    def test_measurement_kit_checks_commitment_and_refuses_regeneration(self):
        manifest_data = synthetic_manifest()
        raw = oos.json_bytes(manifest_data)
        committed = oos.json_bytes({"sources": {"manifest_sha256": oos.sha(raw)}})
        oos.emit(self.root, {oos.MANIFEST: raw, oos.PREDICTIONS: committed,
                            oos.PREDICTIONS.with_suffix(".sha256"): (oos.sha(committed) + "\n").encode()})
        argv = ["fixture", "--measurement-root", str(self.root), "campaign"]
        with patch.object(sys, "argv", argv), patch.object(oos, "load_code"):
            with self.assertRaisesRegex(oos.Refused, "postcommitment_kit_check_only"):
                kit.main()
            substitution = {"replaces": "glm-4p7-flash", "reason": "load_or_kv_failed", "evidence_sha256": SHA}
            different = self.scratch / "kit.json"
            different.write_bytes(oos.json_bytes({"substitution": substitution}))
            with patch.object(sys, "argv", [*argv, "--check", "--inputs", str(different)]), \
                    self.assertRaisesRegex(oos.Refused, "postcommitment_roster_change"):
                kit.main()
            (self.root / oos.MANIFEST).write_bytes(raw + b" ")
            with self.assertRaisesRegex(oos.Refused, "digest_mismatch"):
                kit.main()

    def test_precommitment_kit_refuses_loop_and_session_artifacts(self):
        other_sessions = self.scratch / "other-sessions"
        for state in (self.loop / "loop.lock", self.sessions / "r1-bytes-s10-p1",
                      other_sessions / "r1-bytes-s11-p2"):
            state.parent.mkdir(exist_ok=True)
            state.touch()
            try:
                for command in ("campaign", "packs"):
                    argv = ["fixture", "--measurement-root", str(self.root), "--loop-root", str(self.loop), command]
                    if state.parent == other_sessions:
                        argv += ["--sessions-root", str(other_sessions)]
                    with self.subTest(command=command, state=state.name), patch.object(sys, "argv", argv), \
                            patch.object(oos, "load_code"), patch.object(kit, "campaign_files") as campaign, \
                            patch.object(kit, "build_packs") as packs:
                        with self.assertRaisesRegex(oos.Refused, "postmeasurement_commitment"):
                            kit.main()
                        campaign.assert_not_called()
                        packs.assert_not_called()
            finally:
                state.unlink()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_dangling_loop_root_refuses_and_exclusive_writer_preserves_file(self):
        self.loop.symlink_to(self.missing)
        self.check_refusals("measurement_state_unavailable")
        path = self.root / "previous"
        path.write_bytes(b"previous bytes")
        with self.assertRaisesRegex(oos.Refused, "commitment_already_exists"):
            oos.emit(self.root, {Path(path.name): b"changed bytes"}, exclusive=True)
        self.assertEqual(path.read_bytes(), b"previous bytes")

    def test_recheck_for_measurement_state_after_rendering_full_commitment(self):
        def start_loop(*_args):
            self.loop.mkdir()
            (self.loop / "loop.lock").touch()
            return b"synthetic addendum"

        with self.assertRaisesRegex(oos.Refused, "postmeasurement_commitment"):
            self.run_full_with_synthetic_inputs(synthetic_manifest(), start_loop)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_full_commitment_refuses_invalid_runtime_digest(self):
        model_manifest = synthetic_manifest()
        model_manifest["models"][0]["runtime_identity_sha256"] = "invalid"
        render = Mock(return_value=b"synthetic addendum")
        with self.assertRaisesRegex(oos.Refused, "invalid_digest"):
            self.run_full_with_synthetic_inputs(model_manifest, render)
        render.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def run_full_with_synthetic_inputs(self, model_manifest, render):
        staged = oos.json_bytes(model_manifest)
        self.missing.write_bytes(staged)
        safe = {"capture_free": True, "label_census_sha256": SHA, "process_listing_sha256": SHA}
        gap = {"before": safe, "after": safe, "os_build": "fixture", "registered_os_build": "fixture",
               "power_or_meter_capture": False, "filler_or_n1_armed": False,
               "models": {m["model_id"]: {"wall_s": 120, "kv_sha256": SHA} for m in model_manifest["models"]}}

        with patch.object(oos, "named_digest", return_value=oos.sha(staged)), \
                patch.object(predict, "git_blob", return_value=staged), \
                patch.object(oos, "read_json", side_effect=[model_manifest,
                    {"models": ROSTER}, gap, {"prior_mbp_loads": "synthetic", "router_findings": "synthetic"}]), \
                patch.object(oos, "frozen_estimator"), patch.object(predict, "commitment", return_value={}), \
                patch.object(predict, "render_addendum", side_effect=render):
            self.run_mode("full")

    def test_draft_guards_run_before_and_after_rendering(self):
        self.loop.mkdir()
        marker = self.loop / "loop.lock"
        marker.touch()
        rules = predict.registration_text()
        with patch.object(predict, "registration_text", return_value=rules) as registration:
            with self.assertRaisesRegex(oos.Refused, "postmeasurement_commitment"):
                self.run_mode("draft")
            registration.assert_not_called()
        marker.unlink()

        def start_loop():
            marker.touch()
            return rules

        with patch.object(predict, "registration_text", side_effect=start_loop):
            with self.assertRaisesRegex(oos.Refused, "postmeasurement_commitment"):
                self.run_mode("draft")
        self.assertEqual(list(self.root.iterdir()), [])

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
        init_git_fixture(self.root, "-q")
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
        desk = {"sessions": [{**session, "pass_id": "1"}]}
        with self.assertRaisesRegex(oos.Refused, "session_pass"):
            analysis.session_inputs(desk, synthetic_manifest(), [self.smoke, session])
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
            root = Path(scratch).resolve()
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

    def native_capture_fixture(self, root):
        loop = root / "loop-bytes-oos"
        pack = "bytes-s10-p1"
        driver = Mock()
        loop_code = frozen_definitions("joulewise/b6/loop.py", {"_fresh_id", "_run_collection"},
                                       {"replace": replace, "compose": Mock()})
        fixture_loop = types.SimpleNamespace(state={"used_ids": [], "session": {}}, root=loop,
            lanes=types.SimpleNamespace(driver=driver), _missing=lambda _: True)
        session = loop_code["_fresh_id"](fixture_loop, "r1-" + pack)
        @dataclass
        class Layout:
            session_id: str

        fixture_loop._layout = lambda: Layout(session)
        fixture_loop._fresh_id = lambda sid: loop_code["_fresh_id"](fixture_loop, sid)
        loop_code["_run_collection"](fixture_loop, smoke=True)
        call = driver.prepare_session.call_args
        smoke = call.args[0].session_id
        smoke_dir = call.kwargs["staging_root"] / "smoke" / f"{pack}-20261209T1000Z"
        paths_code = frozen_definitions("joulewise/b6/session_paths.py", {"safe_path", "SessionPaths", "for_session"},
                                        {"Path": Path, "dataclass": dataclass, "__name__": __name__})
        paths = paths_code["for_session"](root / "measurement", loop, session)
        metadata_path = frozen_definitions("joulewise/b6/driver_lane.py", {"metadata_path"},
                                           {"Path": Path})["metadata_path"]
        smoke_path = metadata_path(types.SimpleNamespace(plan_path=str(smoke_dir / "custody/night_plan.json")))
        session_path = metadata_path(types.SimpleNamespace(plan_path=str(paths.plan)))
        stage_journal = frozen_definitions("joulewise/b5/chain.py", {"stage_journal"},
            {"Path": Path, "json": json, "Any": object, "STAGE_JOURNAL": "chain-stages.jsonl"})["stage_journal"]
        for sid, path in ((smoke, smoke_path), (session, session_path)):
            night = path.parent / "custody/night"
            night.mkdir(parents=True)
            (night / "chain-stages.jsonl").write_text(json.dumps({
                "stage_id": "fixture-collection", "kind": "campaign_collection"}) + "\n")
            path.write_bytes(oos.json_bytes({
                "session_id": sid, "campaign_id": pack, "packs": [pack], "paths": {"loop": str(loop)},
                "smoke": {"smoke_dir": str(smoke_dir)} if sid == smoke else None,
                "inputs": {"t0_epoch_s": self.start + (3600 if sid == smoke else 3660),
                           "measurement_head": self.later, "repo_head": self.before},
            }))
        return loop, smoke_path, session_path, stage_journal

    def test_capture_inventory_is_bound_to_native_smoke_and_session_receipts(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-native-") as scratch:
            root = Path(scratch).resolve()
            loop, smoke_path, session_path, stages = self.native_capture_fixture(root)
            pack = "bytes-s10-p1"
            session = session_path.parent.name
            smoke = smoke_path.parents[2].name
            captures = [{**self.smoke, "session_id": smoke},
                        {**self.smoke, "session_id": session, "kind": "session", "t0_epoch_s": self.start + 3660}]
            native = analysis.capture_receipts(loop, stages)
            self.assertCountEqual(native, captures)
            desk = {"captures": [{**captures[0], "t0_epoch_s": -1, "measurement_commit": self.before}],
                    "sessions": [{"session_id": session, "pack_id": pack, "pass_id": 2}]}
            with self.assertRaisesRegex(oos.Refused, "session_pass"):
                analysis.session_inputs(desk, synthetic_manifest(), native)
            desk["sessions"][0]["pass_id"] = 1
            self.assertEqual(analysis.session_inputs(desk, synthetic_manifest(), native)[0], desk["sessions"])
            receipt = oos.read_json(smoke_path)
            receipt["inputs"]["t0_epoch_s"] += 60
            receipt["inputs"]["measurement_head"] = self.before
            smoke_path.write_bytes(oos.json_bytes(receipt))
            changed = next(c for c in analysis.capture_receipts(loop, stages) if c["kind"] == "smoke")
            self.assertEqual((changed["t0_epoch_s"], changed["measurement_commit"]),
                             (self.start + 3660, self.before))
            receipt["paths"]["loop"] = str(root / "foreign")
            smoke_path.write_bytes(oos.json_bytes(receipt))
            with self.assertRaisesRegex(oos.Refused, "capture_receipt_binding"):
                analysis.capture_receipts(loop, stages)

    def test_native_capture_refuses_misbound_duplicate_and_lost_receipts(self):
        defects = ("smoke staging", "smoke_dir", "session id", "symlink", "duplicate id", "lost chain")
        for defect in defects:
            with self.subTest(defect=defect), tempfile.TemporaryDirectory(prefix="bytes-oos-native-") as scratch:
                root = Path(scratch).resolve()
                loop, smoke, session, stages = self.native_capture_fixture(root)
                if defect in ("smoke staging", "duplicate id"):
                    stage = smoke.parents[2]
                    parent = (stage.with_name(stage.name + "-n2") / "smoke" / smoke.parent.name
                              if defect == "smoke staging" else smoke.parent.with_name(smoke.parent.name + "-second"))
                    receipt = oos.read_json(smoke)
                    receipt["smoke"]["smoke_dir"] = str(parent)
                    night = parent / "custody/night"
                    night.mkdir(parents=True)
                    journal = Path("custody/night/chain-stages.jsonl")
                    (parent / journal).write_bytes((smoke.parent / journal).read_bytes())
                    (parent / smoke.name).write_bytes(oos.json_bytes(receipt))
                    if defect == "smoke staging":
                        smoke.unlink()
                elif defect == "smoke_dir":
                    receipt = oos.read_json(smoke)
                    receipt["smoke"]["smoke_dir"] = str(root / "different-smoke")
                    smoke.write_bytes(oos.json_bytes(receipt))
                elif defect == "session id":
                    receipt = oos.read_json(session)
                    receipt["session_id"] = "r2-bytes-s10-p1"
                    session.write_bytes(oos.json_bytes(receipt))
                elif defect == "symlink":
                    moved = session.rename(root / "moved-session.json")
                    session.symlink_to(moved)
                else:
                    night = session.parent / "custody/night"
                    (night / "chain-stages.jsonl").write_text(json.dumps({
                        "stage_id": "fixture-preparation", "kind": "bracket_reservation"}) + "\n")
                    (night / "chain.started").touch()
                with self.assertRaisesRegex(oos.Refused, "capture_receipt_binding"):
                    analysis.capture_receipts(loop, stages)

    def test_native_capture_skips_no_capture_and_rejects_two_counting_sessions_per_pack(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-native-") as scratch:
            loop, smoke, session, stages = self.native_capture_fixture(Path(scratch).resolve())
            captures = analysis.capture_receipts(loop, stages)
            counted = next(row for row in captures if row["kind"] == "session")
            extra = {**counted, "session_id": "r2-bytes-s10-p1"}
            desk = {"sessions": [{**row, "pass_id": 1} for row in (counted, extra)]}
            with self.assertRaisesRegex(oos.Refused, "session_binding"):
                analysis.session_inputs(desk, synthetic_manifest(), [*captures, extra])
            night = session.parent / "custody/night"
            (night / "chain-stages.jsonl").write_text(json.dumps({
                "stage_id": "fixture-preparation", "kind": "bracket_reservation"}) + "\n")
            self.assertEqual([row["session_id"] for row in analysis.capture_receipts(loop, stages)],
                             [smoke.parents[2].name])

    def test_release_requires_measurement_lineage_group_commit_and_keys(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-key-fixture-") as scratch:
            key_dir = Path(scratch)
            key_filename = lambda key: "fixture-" + key + ".json"
            fake = types.SimpleNamespace(_config_filename=key_filename)
            models = synthetic_manifest()["models"]
            pack = "bytes-s10-p1"
            specs = {pack: (1, {models[0]["model_id"]})}
            keys = [models[0]["config_key"], "neg8_reference"]
            paths = ["pack.json", *map(key_filename, keys)]
            for leaf in paths:
                (key_dir / leaf).write_bytes(b"synthetic key bytes")
            release = {"schema": "joulewise.b6_subset_release.v1", "blinding_group": "bytes", "stage": "heldout",
                       "stage1_commit": COMMIT, "keys": keys,
                       "sha256": {leaf: oos.sha((key_dir / leaf).read_bytes()) for leaf in paths}}

            def validate(value):
                (key_dir / "release.json").write_bytes(oos.json_bytes(value))
                analysis.validate_release(key_dir, COMMIT, models, [{"pack_id": pack}], specs)

            with module_stubs({"joulewise.b6.blinding": fake}):
                validate(release)
                for mutate, reason in (({"blinding_group": "bytes-oos"}, "release_binding"),
                                       ({"stage1_commit": self.merge}, "release_binding"),
                                       ({"stage1_verification": {}}, "release_binding"),
                                       ({"keys": ["registered"]}, "release_contents")):
                    with self.subTest(mutate=mutate), self.assertRaisesRegex(oos.Refused, reason):
                        validate({**release, **mutate})

    def test_main_keeps_internal_exceptions_out_of_the_release_record(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-structured-refusal-") as scratch:
            root = Path(scratch)
            manifest_data = synthetic_manifest()
            predictions = {"sources": {"estimator_sha256": oos.ESTIMATOR_SHA,
                                        "registered_manifest_sha256": oos.REGISTERED_MANIFEST_SHA,
                                        "manifest_sha256": SHA, "stage1_sha256": SHA, "kv_gap_sha256": SHA}}
            argv = ["synthetic", "--activity-through", self.iso(self.start + 6000)]
            for name in ("analysis-root", "activity", "measurement-git", "predictions", "manifest", "stage1",
                         "registered-manifest", "registered-moe", "kv-gap", "desk", "loop-root", "key-dir", "out"):
                argv += ["--" + name, str(root / name)]
            fake = types.SimpleNamespace(desk_restore=types.SimpleNamespace(StorageStop=type(
                "StorageStop", (BaseException,), {})))
            chain = types.SimpleNamespace(stage_journal=lambda _path: [])
            captured = [self.smoke]
            for i, exception in enumerate((oos.Refused, AttributeError, IndexError, RuntimeError, StopIteration,
                                           BaseException, fake.desk_restore.StorageStop, KeyboardInterrupt)):
                out = root / f"out-{i}"
                with self.subTest(exception=exception), patch.object(sys, "argv", [*argv[:-1], str(out)]), \
                        module_stubs({"joulewise.b5.chain": chain}), \
                        patch.object(oos, "frozen_estimator", return_value=fake), \
                        patch.object(oos, "named_digest", return_value=SHA), \
                        patch.object(oos, "checked_json", side_effect=[predictions, manifest_data, {}, {}, self.kv]), \
                        patch.object(oos, "read_json", return_value={"sessions": []}), \
                        patch.object(analysis, "capture_receipts", return_value=captured), \
                        patch.object(order, "first_on_main", return_value={"main_commit": COMMIT}), \
                        patch.object(order, "check_order", return_value=None) as order_check, \
                        patch.object(analysis, "validate_release", side_effect=exception("synthetic private detail")) as check, \
                        redirect_stdout(io.TextIOWrapper(io.BytesIO())):
                    if exception is KeyboardInterrupt:
                        with self.assertRaises(KeyboardInterrupt):
                            analysis.main()
                    else:
                        self.assertEqual(analysis.main(), 1)
                    check.assert_called_once()
                    self.assertIs(order_check.call_args.args[1], captured)
                if exception is KeyboardInterrupt:
                    self.assertEqual(list(out.iterdir()), [])
                    continue
                data = (out / "release-record.json").read_bytes()
                expected = ("input_or_frozen_estimator_refused" if exception is fake.desk_restore.StorageStop
                            else "input_refused")
                self.assertEqual(json.loads(data)["refusal"], expected)
                self.assertNotIn(b"synthetic private detail", data)
                self.assertEqual([p.name for p in out.iterdir()], ["release-record.json"])

    def test_actual_h1_envelope_and_release_vocabulary_refuse(self):
        group = oos.GROUPS[0]
        cells = {"predicted": .2, "prediction_lower": .1, "prediction_upper": .3}
        labels = dict(zip(oos.GROUP_FIELDS, group))
        committed = {"groups": [{**labels, "models": {"fixture": {"bytes": {"per_pass_j": cells}}}}]}
        point = {**labels, "model": "fixture", "checks": [{"hypothesis": "bytes", **cells}]}
        analysis.verify_h1([point], committed)
        point["checks"][0]["prediction_upper"] = .31
        with self.assertRaisesRegex(oos.Refused, "prediction_mismatch"):
            analysis.verify_h1([point], committed)
        with self.assertRaisesRegex(oos.Refused, "release_status"):
            analysis.release_record(refusal="synthetic private detail")
        changed = {**self.trees, self.before: "a" * 63 + "b"}
        with self.assertRaisesRegex(oos.Refused, "main_artifact_changed"):
            order.first_on_main(self.activity, SHA, changed.get, through=self.start + 100)
        replaced = {**self.trees, self.later: None}
        with self.assertRaisesRegex(oos.Refused, "main_artifact_missing_or_changed"):
            order.first_on_main(self.activity, SHA, replaced.get, through=self.start + 100)
        previously_present = "4" * 40
        removal = {"ref": "refs/heads/main", "timestamp": self.iso(self.start - 60),
                   "before": previously_present, "after": self.before, "activity_type": "push"}
        readded = {**self.trees, previously_present: SHA}
        with self.assertRaisesRegex(oos.Refused, "main_artifact_missing_or_changed"):
            order.first_on_main([*self.activity, removal], SHA, readded.get, through=self.start + 100)

    def test_digest_mismatches_refuse_before_reading_json(self):
        with tempfile.TemporaryDirectory(prefix="bytes-oos-digest-") as scratch:
            target = Path(scratch) / "input.json"
            target.write_bytes(b"mutant, never parsed")
            with self.assertRaisesRegex(oos.Refused, "digest_mismatch"):
                oos.checked_json(target, SHA)
