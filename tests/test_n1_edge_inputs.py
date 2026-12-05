"""Validate the pinned N1 inputs without loading a model or running a span."""

from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from joulewise import bundle
from joulewise.cadence import n1_edge as n1
from joulewise.clock import FakeClock
from joulewise.provenance import prompt_token_ids_sha256
from joulewise.schemas import BenchmarkConfig
from scripts import gen_n1_edge_d42_configs as generator, n1_leg_runtime

ROOT = Path(__file__).resolve().parents[1]
PIN_A_SOAK_SHA256 = "bf2cb2e6503c46373b52b10f32642d95a66a6636a3d7caaad0ce8b2b756781df"


class N1EdgeInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs, _ = n1.read_inputs(ROOT / "n1-edge-inputs.json")

    def test_all_input_pins_resolve_and_configs_pass_workload_guard(self):
        for key, pin in self.inputs["configs"].items():
            model, workload = key.split("/")
            with self.subTest(model=model, workload=workload):
                _, raw = n1.pinned_input(ROOT, pin)
                config = BenchmarkConfig.from_mapping(json.loads(raw))
                n1_leg_runtime.validate_workload(config, {"model": model, "workload": workload})
        n1.pinned_input(ROOT, self.inputs["policy"])

    def test_generated_d42_configs_preserve_part1_fields_and_prompt_ids(self):
        for model in generator.PART1_DECODE:
            with self.subTest(model=model):
                source = json.loads((ROOT / generator.part1_config_path(model)).read_bytes())
                suite = json.loads((ROOT / source["workload_profile"]["suite_manifest_ref"]).read_bytes())
                _, raw = n1.pinned_input(ROOT, self.inputs["configs"][f"{model}/D42"])
                candidate = json.loads(raw)
                workload = candidate.pop("workload_profile")
                original_workload = source["workload_profile"]
                expected = deepcopy(source)
                expected.pop("workload_profile")
                expected["run_metadata"]["tags"].remove("launch_lineage_required")
                self.assertEqual(candidate, expected)
                self.assertEqual(
                    {key: value for key, value in workload.items() if key not in {"prompt_text", "prompt_token_expectation"}},
                    {key: value for key, value in original_workload.items()
                     if key not in {"suite_manifest_ref", "suite_manifest_sha256"}},
                )
                token_ids = suite["items"][0]["source"]["prompt_token_ids"]
                self.assertEqual(len(token_ids), 42)
                self.assertEqual(workload["prompt_token_expectation"]["token_count"], 42)
                self.assertEqual(workload["prompt_token_expectation"]["token_ids_sha256"],
                                 prompt_token_ids_sha256(token_ids))

                # Exercise deterministic rendering without external files.
                tokenizer = Mock()
                tokenizer.decode.return_value = workload["prompt_text"]
                tokenizer.encode.return_value = SimpleNamespace(ids=token_ids)
                self.assertEqual(generator.render_config(source, suite, tokenizer), raw)
                self.assertEqual(generator.render_config(source, suite, tokenizer), raw)
                tokenizer.decode.assert_called_with(token_ids, skip_special_tokens=False)
                tokenizer.encode.assert_called_with(workload["prompt_text"], add_special_tokens=True)
                tokenizer.encode.return_value = SimpleNamespace(ids=token_ids[::-1])
                with self.assertRaisesRegex(ValueError, "does not reproduce"):
                    generator.render_config(source, suite, tokenizer)

    def test_derivation_manifest_and_prefill_copies(self):
        record = json.loads((ROOT / generator.DERIVATIONS_PATH).read_bytes())
        inputs_path, inputs_raw = n1.pinned_input(ROOT, record["inputs"])
        self.assertEqual(inputs_path, ROOT / generator.INPUTS_PATH)
        self.assertEqual(json.loads(inputs_raw), self.inputs)
        self.assertEqual(set(record["configs"]), set(self.inputs["configs"]))
        for key, derivation in record["configs"].items():
            model, workload = key.split("/")
            with self.subTest(model=model, workload=workload):
                self.assertEqual(derivation["removed_run_metadata_tags"], ["launch_lineage_required"])
                path, source = n1.pinned_input(ROOT, derivation["part1_config"])
                if workload == "D42":
                    self.assertEqual(path, ROOT / generator.part1_config_path(model))
                else:
                    self.assertEqual(path, ROOT / generator.part1_prefill_config_path(model))
                    _, raw = n1.pinned_input(ROOT, self.inputs["configs"][key])
                    tag = b',\n      "launch_lineage_required"\n'
                    self.assertEqual(source.count(tag), 1)
                    self.assertEqual(raw, source.replace(tag, b"\n"))

    def test_bundle_writer_admits_n1_argv_and_refuses_the_part1_tag(self):
        inputs = ROOT / generator.INPUTS_PATH
        with TemporaryDirectory() as directory:
            root = Path(directory)
            argv = [
                str(ROOT / "scripts/n1_leg_runtime.py"),
                "--inputs", str(inputs), "--inputs-sha256", sha256(inputs.read_bytes()).hexdigest(),
                "--observed-origin", str(root / "n1-first-record.txt"),
                "--leg-spec", str(root / "leg.json"), "--output", str(root / "accepted"),
            ]
            # Leave bundle creation and lineage checks real. Isolate its Git
            # provenance lookup so the test only uses the supplied fixtures.
            with patch.object(sys, "argv", argv), patch.object(bundle, "_run_git_bytes", return_value=None):
                for seq, (key, pin) in enumerate(self.inputs["configs"].items(), start=1):
                    with self.subTest(config=key):
                        _, raw = n1.pinned_input(ROOT, pin)
                        config = replace(BenchmarkConfig.from_mapping(json.loads(raw)),
                                         run_id=f"n1-edge-smoke-l{seq:03d}")
                        writer = bundle.RunBundleWriter.create(root / "accepted", config, FakeClock())
                        self.assertTrue((writer.path / "config.json").is_file())
                        tagged = replace(config, run_metadata=replace(
                            config.run_metadata, tags=[*config.run_metadata.tags, "launch_lineage_required"],
                        ))
                        with self.assertRaisesRegex(bundle.BundleError, "launch_binding_mismatch"):
                            bundle.RunBundleWriter.create(root / "refused", tagged, FakeClock())
                        self.assertFalse((root / "refused").exists())

    def test_inline_d42_prompt_encodes_to_part1_ids(self):
        tokenizers_root = os.environ.get("JOULEWISE_N1_TOKENIZERS_ROOT")
        if not tokenizers_root:
            self.skipTest("Pinned HF tokenizer files unavailable. Set JOULEWISE_N1_TOKENIZERS_ROOT.")

        for model in generator.PART1_DECODE:
            with self.subTest(model=model):
                tokenizer_path = Path(tokenizers_root) / model / "tokenizer.json"
                if not tokenizer_path.is_file():
                    self.skipTest(f"Pinned HF tokenizer file unavailable for {model}.")
                source = json.loads((ROOT / generator.part1_config_path(model)).read_bytes())
                suite = json.loads((ROOT / source["workload_profile"]["suite_manifest_ref"]).read_bytes())
                _, raw = n1.pinned_input(ROOT, self.inputs["configs"][f"{model}/D42"])
                prompt = json.loads(raw)["workload_profile"]["prompt_text"]
                tokenizer = generator.load_tokenizer(tokenizer_path, source["model"]["tokenizer_json_sha256"])
                token_ids = tokenizer.encode(prompt, add_special_tokens=True).ids
                self.assertEqual(len(token_ids), 42)
                self.assertEqual(token_ids, suite["items"][0]["source"]["prompt_token_ids"])

    def test_generator_refuses_a_different_tokenizers_version(self):
        path = Mock(spec=Path)
        path.read_bytes.return_value = b"{}"
        tokenizer = Mock()
        module = SimpleNamespace(Tokenizer=tokenizer, __version__="0.22.1")
        with patch.dict(sys.modules, {"tokenizers": module}):
            with self.assertRaisesRegex(ValueError, r"requires tokenizers==0\.22\.2, found 0\.22\.1"):
                generator.load_tokenizer(path, sha256(b"{}").hexdigest())
        tokenizer.from_str.assert_not_called()

    def test_soak_config_matches_pin_a(self):
        path, raw = n1.pinned_input(ROOT, self.inputs["soak_config"])
        self.assertEqual(path, ROOT / "configs/align/v4/r1_runtime.json")
        self.assertEqual(sha256(raw).hexdigest(), PIN_A_SOAK_SHA256)
        self.assertEqual(json.loads(raw)["backend"], "production")
