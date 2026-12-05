"""Validate the pinned N1 inputs without loading a model or running a span."""

from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from joulewise.cadence import n1_edge as n1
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
                self.assertEqual(candidate, {key: value for key, value in source.items() if key != "workload_profile"})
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

                # Stub the tokenizer boundary for CI. The pinned HF tokenizer
                # files are checked separately when regenerating the configs.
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

    def test_soak_config_matches_pin_a(self):
        path, raw = n1.pinned_input(ROOT, self.inputs["soak_config"])
        self.assertEqual(path, ROOT / "configs/align/v4/r1_runtime.json")
        self.assertEqual(sha256(raw).hexdigest(), PIN_A_SOAK_SHA256)
        self.assertEqual(json.loads(raw)["backend"], "production")
