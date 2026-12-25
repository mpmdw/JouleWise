"""Generation and consumer-linkage coverage for the D-117 Qwen3 v5 floors."""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path
from unittest import mock

from joulewise import arm_readiness, calibration_bracketing, floor_extraction, identity_pins
from joulewise.dominance_closeout import ABSOLUTE_COMMON_MODE_REASON
from joulewise.floor_extraction import validate_extraction_spec
from joulewise.provenance import prompt_token_ids_sha256
from joulewise.paper_reported_energy import _validate_registered_spec, registration_sha256
from scripts import issue_g2a_prefill_prompt_pin as issuer
from scripts import select_g2a_prefill_length as selector
from scripts.extract_detection_floors import main as extract_main


ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "configs/model_panels/qwen3_4bit.json"
WORKLOAD = ROOT / "configs/workloads/real_prompts_v1.json"
FLOORS = (
    (
        "ALPHA",
        "d117_floor_qwen3-1p7b_v5",
        "qwen3-1p7b",
        "Qwen3-1.7B-4bit",
        "plan-d117-floor-qwen3-1p7b-decode-prefill-p512-v5",
    ),
    (
        "BETA",
        "d117_floor_qwen3-8b_v5",
        "qwen3-8b",
        "Qwen3-8B-4bit",
        "plan-d117-floor-qwen3-8b-decode-prefill-p512-v5",
    ),
)
TOKENIZER_SHA256 = "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"
CHAT_TEMPLATE_SHA256 = "87a2728cb8dc9fe424d624542f6060ec05a1d285ebbec578bb078900e33396b5"
MODEL_PANEL_ROWS = {
    row["model_id"]: row
    for row in json.loads(PANEL.read_text(encoding="utf-8"))["entries"]
}


def load_generator(pack_id: str, *, repository: Path = ROOT):
    if repository != ROOT and pack_id.startswith("d117_floor_qwen3-"):
        # CLI checks in disposable clones must see the working tree's owner
        # as well as the generator; the clone's committed owner is still r1.
        relative = Path("joulewise/paper_reported_energy.py")
        shutil.copy2(ROOT / relative, repository / relative)
    path = repository / "configs/campaigns" / pack_id / "generate_configs.py"
    spec = importlib.util.spec_from_file_location(f"{pack_id}_generator", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture_prefill_pin(root: Path, prefill_length: int = 512) -> Path:
    contrast = load_generator("d117_contrast_v5")
    bundle = root / "authority"
    bundle.mkdir()
    summary = [
        {
            "length": token_count,
            "small_members": contrast.PREFILL_MIN_SMALL_MODEL_MEMBERS_PER_RUNG,
            "large_members": 1,
            "small_minimum_count": (
                contrast.PREFILL_MIN_OVERLAPPING_POWER_INTERVAL_COUNT
                if token_count >= prefill_length else 4
            ),
            "all_small_count_ge_5": token_count >= prefill_length,
        }
        for token_count in contrast.PREFILL_LADDER_PROMPT_TOKENS
    ]
    summary_raw = (
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    selection = selector.select(
        summary,
        summary_sha256=hashlib.sha256(summary_raw).hexdigest(),
    )
    selection_path = bundle / "selection-record.json"
    selection_path.write_text(
        json.dumps(selection, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    selection_sha = hashlib.sha256(selection_path.read_bytes()).hexdigest()

    def rung(token_count: int) -> dict[str, object]:
        closing = f"Fixture closing sentence for {token_count}."
        text = " ".join([contrast.PROMPT_SENTENCE, closing])
        token_ids = [token_count] * token_count
        return {
            "prefill_tokens": token_count,
            "repeat_count": 1,
            "closing_sentence": closing,
            "prompt_text": text,
            "prompt_text_utf8_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "prompt_token_ids": token_ids,
            "prompt_token_ids_sha256": prompt_token_ids_sha256(token_ids),
            "generation_method": (
                f"1 x '{contrast.PROMPT_SENTENCE}' + '{closing}' under tokenizer "
                f"sha256:{TOKENIZER_SHA256}"
            ),
        }

    rungs = [rung(token_count) for token_count in contrast.PREFILL_LADDER_PROMPT_TOKENS]
    target = next(row for row in rungs if row["prefill_tokens"] == prefill_length)
    ladder_path = bundle / "prompt-ladder.json"
    ladder_path.write_text(
        json.dumps(
            {
                "schema_version": "joulewise.g2a_prefill_prompt_ladder.v1",
                "prompt_sentence": contrast.PROMPT_SENTENCE,
                "tokenizer_json_sha256": TOKENIZER_SHA256,
                "panel_thinking_policy": {
                    "enable_thinking": "false",
                    "panel_sha256": hashlib.sha256(PANEL.read_bytes()).hexdigest(),
                },
                "rendering_mode": "raw_prompt_text",
                "chat_template_applied": False,
                "thinking_policy": "not_applicable_raw_prefill",
                "rungs": rungs,
            }
        ),
        encoding="utf-8",
    )
    value = {
        "schema_version": "joulewise.prefill_prompt_pin.v2",
        "selection_authority": {
            "g2a_record": {
                "record_id": f"sha256:{selection_sha}",
                "path": selection_path.relative_to(root).as_posix(),
            },
            "ruling_trace_paths": list(contrast.PREFILL_RULING_TRACE_PATHS),
        },
        "ladder_prompt_tokens": list(contrast.PREFILL_LADDER_PROMPT_TOKENS),
        "min_small_model_members_per_rung": (
            contrast.PREFILL_MIN_SMALL_MODEL_MEMBERS_PER_RUNG
        ),
        "min_overlapping_power_interval_count": (
            contrast.PREFILL_MIN_OVERLAPPING_POWER_INTERVAL_COUNT
        ),
        "min_phase_samples_pinned": contrast.PREFILL_MIN_PHASE_SAMPLES_PINNED,
        "sample_count_margin_floor": contrast.PREFILL_SAMPLE_COUNT_MARGIN_FLOOR,
        "selection_expression": contrast.PREFILL_SELECTION_EXPRESSION,
        "g2a_record_sha256": selection_sha,
        "selection_record": {
            "path": selection_path.relative_to(root).as_posix(),
            "sha256": selection_sha,
        },
        "prompt_ladder": {
            "path": ladder_path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(ladder_path.read_bytes()).hexdigest(),
        },
        "panel_sha256": hashlib.sha256(PANEL.read_bytes()).hexdigest(),
        "exhausted_ladder_branch": contrast.PREFILL_EXHAUSTED_LADDER_BRANCH,
        "prefill_length": prefill_length,
        "tokenizer_json_sha256": TOKENIZER_SHA256,
        "special_token_policy": "add_special_tokens=true",
        "prompt_text": target["prompt_text"],
        "prompt_text_utf8_sha256": target["prompt_text_utf8_sha256"],
        "prompt_token_ids": target["prompt_token_ids"],
        "prompt_token_ids_sha256": target["prompt_token_ids_sha256"],
        "prompt_tokens": prefill_length,
        "repeat_count": target["repeat_count"],
        "closing_sentence": target["closing_sentence"],
        "generation_method": target["generation_method"],
    }
    path = root / "prefill-pin.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def rewrite_bound_json(pin: Path, field: str, value: dict[str, object]) -> None:
    pin_value = json.loads(pin.read_text(encoding="utf-8"))
    bound_path = pin.parent / pin_value[field]["path"]
    bound_path.write_text(json.dumps(value), encoding="utf-8")
    digest = hashlib.sha256(bound_path.read_bytes()).hexdigest()
    pin_value[field]["sha256"] = digest
    if field == "selection_record":
        pin_value["g2a_record_sha256"] = digest
        pin_value["selection_authority"]["g2a_record"]["record_id"] = (
            f"sha256:{digest}"
        )
    pin.write_text(json.dumps(pin_value), encoding="utf-8")


def file_snapshot(pack: Path) -> dict[str, bytes]:
    return {
        path.relative_to(pack).as_posix(): path.read_bytes()
        for path in sorted(pack.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def family_marker(members: list[dict[str, object]]) -> dict[str, object]:
    """Build a schema-valid synthetic marker around generated roster identities.

    This exercises the production family-roster parser.  It deliberately does
    not pretend the generated draft packs have freeze-0004 receipts; those
    receipt fields are schema fixtures, while every roster and plan identity is
    read from the freshly generated pack trees.
    """

    sha = "0" * 64
    oid = "a" * 40
    tree_oid = "b" * 40
    return {
        "schema_version": arm_readiness.FAMILY_PUBLICATION_MARKER_SCHEMA,
        "marker_kind": "FAMILY_PUBLICATION",
        "family_id": "d117-v5",
        "family_generation": 5,
        "publication_state": "PUBLISHED",
        "publication_git": {
            "head_commit": oid,
            "head_tree_oid": tree_oid,
            "local_main_commit": oid,
            "origin_main_commit": oid,
            "clean": True,
            "exact_match": True,
        },
        "common_evidence_git": {"head_commit": oid, "head_tree_oid": tree_oid},
        "lifecycle_registry": {
            "path": arm_readiness.ROW_REGISTRY_RELATIVE_PATH.as_posix(),
            "schema_version": arm_readiness.R1_ROW_REGISTRY_SCHEMA,
            "registry_id": "d117-row-registry-v2",
            "sha256": sha,
            "lifecycle_registry_id": "d117-r1-lifecycle-v1",
            "family_publication_marker_schema": (
                arm_readiness.FAMILY_PUBLICATION_MARKER_SCHEMA
            ),
            "family_publication_refusal": {
                "role": "FAMILY_PUBLICATION",
                "code": "readiness_r1_family_publication",
                "type": "CUSTODY",
            },
        },
        "members": members,
        "terminal_review": {
            "evidence_kind": "TERMINAL_REVIEW",
            "head_tree_oid": tree_oid,
        },
        "publication_authority": {
            "confirmation_schema": arm_readiness.STEP6_CONFIRMATION_TABLE_SCHEMA,
            "required_decision": "YES",
        },
        "conditional_paths_deferred": {
            "gate": arm_readiness.R1_DIGEST_CONDITIONAL_GATE_ID,
            "deferred_paths": sorted(
                arm_readiness.R1_DIGEST_CONDITIONAL_ALLOWLIST_PATHS
            ),
            "enforced_at_entry_points": list(
                arm_readiness.R1_DIGEST_CONDITIONAL_ENTRY_POINTS
            ),
        },
        "authoring_context": {
            "transaction_id": f"d117-v5@{oid}",
            "source_commit_time_utc": "2026-09-02T00:00:00Z",
            "construction_phase": "POST_FREEZE_FAMILY_BOUNDARY",
            "custody_class": "TRANSACTION_EXTERNAL",
            "builder": {"path": "scripts/build_family_marker.py", "sha256": sha},
            "consumer": {"path": "scripts/verify_family_marker.py", "sha256": sha},
        },
        "assurance": arm_readiness.ASSURANCE,
    }


class D117FloorQwen3V5PackTests(unittest.TestCase):
    maxDiff = None

    def generation_repository(self, root: Path) -> Path:
        """Exercise working-tree generators with the real committed head pin."""
        repository = root / "repository"
        subprocess.run(
            ("git", "clone", "-q", "--shared", str(ROOT), str(repository)),
            check=True,
            capture_output=True,
        )
        # The clone carries COMMITTED bytes; grade the working tree's generators
        # (counter-review record 15 F1: an uncommitted generator edit must not
        # be invisible to this test).
        for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
            relative = Path("configs/campaigns") / pack_id / "generate_configs.py"
            shutil.copy2(ROOT / relative, repository / relative)
        # Prospective reference inputs may be uncommitted alongside the
        # generators, so the clone must grade those working-tree bytes too.
        for directory in ("neg8_reference_corpus_v5", "window_references_v5", "window_reference_spares_v5"):
            relative = Path("configs/campaigns") / directory
            shutil.copytree(ROOT / relative, repository / relative, dirs_exist_ok=True)
        return repository

    def test_each_ladder_rung_realizes_pin_and_derived_identities(self) -> None:
        fixed_by_model = {}
        for length in selector.LADDER:
            with tempfile.TemporaryDirectory(prefix=f"floor-rung-{length}-") as tmp:
                pin = fixture_prefill_pin(Path(tmp), length)
                for _, pack_id, model_id, _, _ in FLOORS:
                    with self.subTest(length=length, pack_id=pack_id):
                        module = load_generator(pack_id)
                        self.assertIsNone(module.PREFILL_LENGTH)
                        module.configure_prefill_pin(pin)
                        module.load_model_inputs()
                        self.assertEqual(module.PREFILL_LENGTH, length)
                        self.assertIn(f"prefill-p{length}-", module.PLAN_ID)
                        family = module.p512_family_definition()
                        self.assertEqual(family["workload_profile"]["prompt_tokens"], length)
                        self.assertEqual(family["condition_family_id"],
                                         f"df-ph-prefill-p{length}-{model_id}")
                        stages, _, _, absolute, blocks = module.build_assembly()
                        prefill_runs = [run for stage in stages[3:] for run in stage["runs"]]
                        self.assertEqual(len(prefill_runs), 50)
                        self.assertEqual(len(absolute), 10)
                        self.assertEqual(len(blocks), 10)
                        for run in prefill_runs:
                            config = module.config_for(run, "0" * 64, module.P512_PROMPT_TEXT)
                            workload = config["workload_profile"]
                            self.assertEqual(workload["prompt_token_expectation"]["token_count"], length)
                            self.assertEqual(workload["name"], f"df_ph_prefill_p{length}_candidate")
                            self.assertIn(f"prefill-p{length}-", config["run_id"])
                            self.assertEqual(workload["output_tokens"], 512)
                        budget = module.projected_runtime_budget()
                        components = budget["components_seconds"]
                        fixed = components["fixed_decode_cooldown_calibration_and_overhead"]
                        self.assertEqual(fixed, fixed_by_model.setdefault(model_id, fixed))
                        self.assertEqual(budget["prefill_passes_per_member"], 2)
                        self.assertEqual(budget["long_prefill_member_count"], 50)
                        self.assertAlmostEqual(components["long_prefill"] / length,
                                               100 * {"qwen3-1p7b": 0.0005217025056481362,
                                                      "qwen3-8b": 0.0015653804875910282}[model_id])
                        self.assertAlmostEqual(budget["planning_estimate_minutes_with_margin"],
                                               sum(components.values()) / 60)
                        self.assertEqual(budget["planning_estimate_seconds_with_margin"],
                                         round(sum(components.values())))
                        self.assertAlmostEqual(components["time_headroom"],
                                               0.2 * (fixed + components["long_prefill"]))
                        self.assertTrue(budget["planning_only"])
                        self.assertTrue(all(f"p{length}" in stage["stage_id"] for stage in stages[3:]))
                        self.assertTrue(any(f"prefill_p{length}_" in str(path)
                                            for path in module.expected_pack_paths()))

    def test_complete_pack_generation_at_each_ladder_rung(self) -> None:
        with tempfile.TemporaryDirectory(prefix="floor-all-rungs-") as tmp:
            root = Path(tmp)
            for length in selector.LADDER:
                authority = root / str(length)
                authority.mkdir()
                pin = fixture_prefill_pin(authority, length)
                for _, pack_id, _, _, _ in FLOORS:
                    with self.subTest(length=length, pack_id=pack_id):
                        module = load_generator(pack_id)
                        module.configure_prefill_pin(pin)
                        output = authority / pack_id
                        module.generate(output)
                        spec = json.loads((output / module.SPEC_REL).read_bytes())
                        _validate_registered_spec(spec)
                        self.assertEqual(spec["reported_energy_registration"]["registration_sha256"],
                                         registration_sha256(module.MODEL_ID, length))
                        configs = list((output / module.PACK_REL).glob("0[456]_*/d117*.json"))
                        self.assertEqual(len(configs), 50)
                        for path in configs:
                            config = json.loads(path.read_text(encoding="utf-8"))
                            self.assertEqual(config["workload_profile"]["prompt_token_expectation"]
                                             ["token_count"], length)

    def test_generated_floor_identity_declarations_match_typed_projection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="floor-identity-projection-") as tmp:
            root = Path(tmp)
            pin = fixture_prefill_pin(root, 2048)
            for profile, pack_id, _, _, _ in FLOORS:
                with self.subTest(pack_id=pack_id):
                    module = load_generator(pack_id)
                    module.configure_prefill_pin(pin)
                    output = root / pack_id
                    module.generate(output)
                    pack = output / module.PACK_REL
                    _, projection, _ = identity_pins._load_pack_projection(pack)
                    self.assertEqual(len(projection["identity_units"]), 2)
                    # Exercise freeze's exact declaration comparison on every
                    # typed config, without requiring model/runtime hardware.
                    for unit in projection["identity_units"]:
                        configs, _ = identity_pins._read_unit_configs(pack, unit)
                        self.assertEqual(len(configs), 50)
                        for config in configs:
                            self.assertEqual(
                                identity_pins._declared_identity_from_config(config),
                                unit["declared_identity"],
                            )

                    decode_unit = next(
                        unit for unit in projection["identity_units"]
                        if unit["identity_unit_id"] == profile.lower()
                    )
                    workload = decode_unit["declared_identity"]["workload_profile"]
                    self.assertIsNone(workload.pop("prompt_tokens"))
                    # Reintroducing F1 must reach the real deriver's named
                    # refusal before any runtime or artifact probing occurs.
                    with self.assertRaises(
                        identity_pins.IdentityPinProjectionError
                    ) as caught:
                        identity_pins._derive_projection_units(pack, projection)
                    self.assertEqual(
                        caught.exception.reason_code,
                        "readiness_identity_environment_dirty",
                    )
                    self.assertEqual(
                        str(caught.exception),
                        f"identity unit {profile.lower()!r} config declaration differs from pack",
                    )

    def test_mixed_declared_prefill_family_refuses(self) -> None:
        from copy import deepcopy
        from joulewise.paper_reported_energy import PaperReportedEnergyRefusal
        with tempfile.TemporaryDirectory(prefix="floor-mixed-family-") as tmp:
            pin = fixture_prefill_pin(Path(tmp), 2048)
            for _, pack_id, _, _, _ in FLOORS:
                with self.subTest(pack_id=pack_id):
                    module = load_generator(pack_id)
                    module.configure_prefill_pin(pin)
                    output = Path(tmp) / pack_id
                    module.generate(output)
                    spec = json.loads((output / module.SPEC_REL).read_bytes())
                    mixed = deepcopy(spec)
                    # Keep the floor binding hash valid to reach the independent
                    # length census rather than fail a generic hash check.
                    from joulewise.detection_floor import CONDITION_FAMILY_DOMAIN, canonical_domain_sha256
                    for binding in mixed["cells"][5]["condition_family_definitions"].values():
                        definition = binding["condition_family_definition"]
                        definition["workload_profile"]["prompt_tokens"] = 4096
                        binding["condition_family_sha256"] = canonical_domain_sha256(CONDITION_FAMILY_DOMAIN, definition)
                    with self.assertRaises(PaperReportedEnergyRefusal) as caught:
                        _validate_registered_spec(mixed)
                    self.assertEqual(caught.exception.code, "paper_reported_energy_cell_census_invalid")

    def test_end_state_record_authorizes_both_4096_trigger_branches(self) -> None:
        for count, trigger in ((1, "first_recover_systematic_clock_anchor_failure"),
                               (2, "recovery_window_also_recover")):
            with tempfile.TemporaryDirectory(prefix="floor-end-state-") as tmp:
                pin = fixture_prefill_pin(Path(tmp), 4096)
                record = {
                    "schema_version": "joulewise.g2a_prefill_end_state.v1",
                    "registration_sha256": "84dd04268a2aed17118bd98b87c10ebe38e5f1bce2ea330a02048537b0342476",
                    "recover_harvests": [{"path": f"/archive/b3w{i}/harvest.json", "sha256": str(i) * 64}
                                         for i in range(1, count + 1)],
                    "trigger": trigger,
                }
                rewrite_bound_json(pin, "selection_record", record)
                for _, pack_id, _, _, _ in FLOORS:
                    with self.subTest(count=count, pack_id=pack_id):
                        module = load_generator(pack_id)
                        module.configure_prefill_pin(pin)
                        self.assertEqual(module.PREFILL_LENGTH, 4096)
                        output = Path(tmp) / pack_id
                        module.generate(output)
                        copied = output / module.PREFILL_PIN_REL.parent / "authority/selection-record.json"
                        self.assertEqual(json.loads(copied.read_bytes()), record)
                        module.check_current(output, module.GenerationIdentity())

    def test_end_state_record_rejects_invalid_closed_schema_and_length(self) -> None:
        from copy import deepcopy
        valid = {
            "schema_version": "joulewise.g2a_prefill_end_state.v1",
            "registration_sha256": "a" * 64,
            "recover_harvests": [{"path": "/archive/b3w1/harvest.json", "sha256": "b" * 64}],
            "trigger": "first_recover_systematic_clock_anchor_failure",
        }
        cases = (
            ("extra_key", lambda v: v.update(extra=True), "closed_schema"),
            ("missing_key", lambda v: v.pop("registration_sha256"), "closed_schema"),
            ("bad_registration", lambda v: v.update(registration_sha256="invalid"), "registration_sha256"),
            ("empty_harvests", lambda v: v.update(recover_harvests=[]), "recover_harvests"),
            ("duplicate_harvest", lambda v: v["recover_harvests"].append(v["recover_harvests"][0]), "recover_harvests"),
            ("relative_path", lambda v: v["recover_harvests"][0].update(path="harvest.json"), "recover_harvests"),
            ("bad_harvest_digest", lambda v: v["recover_harvests"][0].update(sha256="invalid"), "recover_harvests"),
            ("extra_harvest_key", lambda v: v["recover_harvests"][0].update(extra=True), "recover_harvests"),
            ("unknown_trigger", lambda v: v.update(trigger="selected"), "trigger"),
            ("trigger_count", lambda v: v.update(trigger="recovery_window_also_recover"), "trigger"),
        )
        for case, mutate, code in cases:
            with tempfile.TemporaryDirectory(prefix=f"floor-end-state-{case}-") as tmp:
                pin = fixture_prefill_pin(Path(tmp), 4096)
                record = deepcopy(valid)
                mutate(record)
                rewrite_bound_json(pin, "selection_record", record)
                for _, pack_id, _, _, _ in FLOORS:
                    with self.subTest(case=case, pack_id=pack_id):
                        module = load_generator(pack_id)
                        with self.assertRaisesRegex(ValueError, f"end_state_record_{code}"):
                            module.configure_prefill_pin(pin)
                        self.assertIsNone(module.PREFILL_LENGTH)
        with tempfile.TemporaryDirectory(prefix="floor-end-state-length-") as tmp:
            pin = fixture_prefill_pin(Path(tmp), 2048)
            rewrite_bound_json(pin, "selection_record", valid)
            for _, pack_id, _, _, _ in FLOORS:
                with self.subTest(pack_id=pack_id), self.assertRaisesRegex(ValueError, "requires_4096"):
                    load_generator(pack_id).configure_prefill_pin(pin)

    def test_non_ladder_prefill_length_refuses(self) -> None:
        with tempfile.TemporaryDirectory(prefix="floor-non-ladder-") as tmp:
            pin = fixture_prefill_pin(Path(tmp))
            value = json.loads(pin.read_text(encoding="utf-8"))
            value["prefill_length"] = value["prompt_tokens"] = 768
            pin.write_text(json.dumps(value), encoding="utf-8")
            for _, pack_id, *_ in FLOORS:
                with self.subTest(pack_id=pack_id):
                    module = load_generator(pack_id)
                    with self.assertRaisesRegex(ValueError, "ruled constants mismatch"):
                        module.configure_prefill_pin(pin)
                    self.assertIsNone(module.PREFILL_LENGTH)

    def test_reconfiguration_publishes_only_authenticated_length(self) -> None:
        with tempfile.TemporaryDirectory(prefix="floor-reconfigure-") as tmp:
            root = Path(tmp)
            for _, pack_id, *_ in FLOORS:
                module = load_generator(pack_id)
                for length in (4096, 512, 2048):
                    authority = root / f"{pack_id}-{length}"
                    authority.mkdir()
                    pin = fixture_prefill_pin(authority, length)
                    module.configure_prefill_pin(pin)
                    self.assertIn(f"prefill-p{length}-", module.PLAN_ID)
                    self.assertEqual(module.PREFILL_LENGTH, length)
                value = json.loads(pin.read_text(encoding="utf-8"))
                value["prompt_token_ids_sha256"] = "0" * 64
                pin.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "prompt realization"):
                    module.configure_prefill_pin(pin)
                self.assertEqual(module.PREFILL_LENGTH, 2048)

    def test_acceptance_binding_is_registry_live_default_and_cutoff(self) -> None:
        acceptance = calibration_bracketing.load_calibration_acceptance_bound()
        self.assertIsNotNone(acceptance)
        registry = calibration_bracketing.ISSUED_ACCEPTANCE_REGISTRY[
            calibration_bracketing.ACTIVE_ACCEPTANCE_ID
        ]
        for _, pack_id, *_ in FLOORS:
            with self.subTest(pack_id=pack_id):
                module = load_generator(pack_id)
                binding = module.acceptance_pin()
                self.assertEqual(binding["acceptance_id"], calibration_bracketing.ACTIVE_ACCEPTANCE_ID)
                self.assertEqual(binding["rel"].as_posix(), registry["relative_path"])
                self.assertEqual(binding["artifact_sha256"], registry["file_sha256"])
                self.assertEqual(binding["derivation_sha256"], acceptance["derivation_sha256"])
                self.assertEqual(module.LEDGER_HEAD_SHA256, acceptance["ledger_cutoff"]["head_digest"])
                self.assertGreaterEqual(module.verify_ledger_head_pin()["sequence"],
                                        acceptance["ledger_cutoff"]["sequence"])

    def test_routing_constants_are_the_only_producer_routing_sources(self) -> None:
        observed = {}
        for profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
            module = load_generator(pack_id)
            observed[profile] = (module.PRODUCER_INDEX, module.CONSUMER_ARM)
            source = ast.parse(
                (ROOT / "configs/campaigns" / pack_id / "generate_configs.py")
                .read_text(encoding="utf-8")
            )
            function = next(
                node
                for node in source.body
                if isinstance(node, ast.FunctionDef)
                and node.name == "build_producer_contract"
            )
            routing_values: dict[str, list[ast.expr]] = {
                "producer_index": [],
                "arm": [],
            }
            for node in ast.walk(function):
                if not isinstance(node, ast.Dict):
                    continue
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and key.value in routing_values:
                        routing_values[key.value].append(value)
            self.assertEqual(len(routing_values["producer_index"]), 1)
            self.assertEqual(len(routing_values["arm"]), 3)
            self.assertTrue(
                all(
                    isinstance(value, ast.Name) and value.id == "PRODUCER_INDEX"
                    for value in routing_values["producer_index"]
                )
            )
            self.assertTrue(
                all(
                    isinstance(value, ast.Name) and value.id == "CONSUMER_ARM"
                    for value in routing_values["arm"]
                )
            )
        self.assertEqual(observed, {"ALPHA": (1, "A"), "BETA": (2, "B")})

    def test_issuer_shaped_four_rung_pin_loads_and_two_rung_refuses(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-issued-shape-") as temporary:
            pin = fixture_prefill_pin(Path(temporary))
            pin_value = json.loads(pin.read_text(encoding="utf-8"))
            selection_path = pin.parent / pin_value["selection_record"]["path"]
            selection = json.loads(selection_path.read_text(encoding="utf-8"))
            ladder_path = pin.parent / pin_value["prompt_ladder"]["path"]
            ladder = json.loads(ladder_path.read_text(encoding="utf-8"))
            self.assertEqual(set(pin_value), set(issuer.PROMPT_PIN_KEYS))
            self.assertEqual(
                set(selection),
                {
                    "collection_prefill_tokens",
                    "qualifying_prefill_tokens",
                    "refusal",
                    "rule",
                    "schema_version",
                    "selected_prefill_tokens",
                    "status",
                    "summary_sha256",
                },
            )
            self.assertEqual(selection["status"], "selected")
            self.assertEqual(
                (
                    selection["collection_prefill_tokens"],
                    selection["selected_prefill_tokens"],
                    selection["refusal"],
                ),
                (512, 512, None),
            )
            self.assertEqual(set(ladder), set(issuer.PROMPT_LADDER_KEYS))
            self.assertEqual(
                [row["prefill_tokens"] for row in ladder["rungs"]],
                list(selector.LADDER),
            )
            contrast = load_generator("d117_contrast_v5")
            self.assertEqual(
                pin_value["ladder_prompt_tokens"],
                list(contrast.PREFILL_LADDER_PROMPT_TOKENS),
            )
            self.assertEqual(
                pin_value["min_small_model_members_per_rung"],
                contrast.PREFILL_MIN_SMALL_MODEL_MEMBERS_PER_RUNG,
            )
            self.assertEqual(
                pin_value["min_overlapping_power_interval_count"],
                contrast.PREFILL_MIN_OVERLAPPING_POWER_INTERVAL_COUNT,
            )
            self.assertEqual(
                pin_value["min_phase_samples_pinned"],
                contrast.PREFILL_MIN_PHASE_SAMPLES_PINNED,
            )
            self.assertEqual(
                pin_value["sample_count_margin_floor"],
                contrast.PREFILL_SAMPLE_COUNT_MARGIN_FLOOR,
            )
            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                with self.subTest(shape="issuer", pack_id=pack_id):
                    load_generator(pack_id).configure_prefill_pin(pin)

            ladder["rungs"] = ladder["rungs"][:2]
            rewrite_bound_json(pin, "prompt_ladder", ladder)
            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                with self.subTest(shape="two_rungs", pack_id=pack_id):
                    with self.assertRaisesRegex(
                        ValueError, "prompt_ladder_expected_four_rungs"
                    ):
                        load_generator(pack_id).configure_prefill_pin(pin)

    def test_prefill_pin_requires_g2_record_hash_binding(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-g2-binding-") as temporary:
            pin = fixture_prefill_pin(Path(temporary))
            value = json.loads(pin.read_text())
            value["g2a_record_sha256"] = "0" * 64
            value["selection_authority"]["g2a_record"]["record_id"] = (
                f"sha256:{value['g2a_record_sha256']}"
            )
            pin.write_text(json.dumps(value), encoding="utf-8")
            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                with self.subTest(pack_id=pack_id):
                    with self.assertRaisesRegex(
                        ValueError, "selection_record_sha256_mismatch"
                    ):
                        load_generator(pack_id).configure_prefill_pin(pin)

    def test_prefill_pin_rejects_boolean_repeat_count(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-bool-rung-") as temporary:
            pin = fixture_prefill_pin(Path(temporary))
            pin_value = json.loads(pin.read_text(encoding="utf-8"))
            ladder_path = pin.parent / pin_value["prompt_ladder"]["path"]
            ladder = json.loads(ladder_path.read_text(encoding="utf-8"))
            target = ladder["rungs"][0]
            target["repeat_count"] = True
            target["generation_method"] = (
                f"True x '{ladder['prompt_sentence']}' + "
                f"'{target['closing_sentence']}' under tokenizer "
                f"sha256:{ladder['tokenizer_json_sha256']}"
            )
            rewrite_bound_json(pin, "prompt_ladder", ladder)
            pin_value = json.loads(pin.read_text(encoding="utf-8"))
            pin_value["repeat_count"] = True
            pin_value["generation_method"] = target["generation_method"]
            pin.write_text(json.dumps(pin_value), encoding="utf-8")

            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                with self.subTest(pack_id=pack_id):
                    with self.assertRaisesRegex(
                        ValueError, "prefill_prompt_pin_invalid: prompt realization"
                    ):
                        load_generator(pack_id).configure_prefill_pin(pin)

    def test_prefill_pin_rejects_ladder_missing_prompt_sentence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-open-ladder-") as temporary:
            pin = fixture_prefill_pin(Path(temporary))
            pin_value = json.loads(pin.read_text(encoding="utf-8"))
            ladder_path = pin.parent / pin_value["prompt_ladder"]["path"]
            ladder = json.loads(ladder_path.read_text(encoding="utf-8"))
            del ladder["prompt_sentence"]
            rewrite_bound_json(pin, "prompt_ladder", ladder)

            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                with self.subTest(pack_id=pack_id):
                    with self.assertRaisesRegex(
                        ValueError, "prefill_prompt_pin_invalid: prompt_ladder"
                    ):
                        load_generator(pack_id).configure_prefill_pin(pin)

    def test_prefill_pin_rejects_duplicate_or_unknown_ladder_rungs(self) -> None:
        cases = {
            "duplicate": (512, "prompt_ladder_rung_length_invalid_or_duplicate"),
            "unknown": (8192, "prompt_ladder_rung_length_invalid_or_duplicate"),
        }
        for case, (replacement, code) in cases.items():
            with self.subTest(case=case), tempfile.TemporaryDirectory(
                prefix=f"d117-floor-rung-{case}-"
            ) as temporary:
                pin = fixture_prefill_pin(Path(temporary))
                pin_value = json.loads(pin.read_text(encoding="utf-8"))
                ladder_path = pin.parent / pin_value["prompt_ladder"]["path"]
                ladder = json.loads(ladder_path.read_text(encoding="utf-8"))
                ladder["rungs"][1]["prefill_tokens"] = replacement
                rewrite_bound_json(pin, "prompt_ladder", ladder)
                for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                    with self.subTest(pack_id=pack_id):
                        with self.assertRaisesRegex(ValueError, code):
                            load_generator(pack_id).configure_prefill_pin(pin)

    def test_prefill_pin_parses_and_validates_selection_record(self) -> None:
        cases = (
            (
                "wrong_schema",
                lambda selection: selection.update(
                    {"schema_version": "joulewise.g2a_prefill_selection.v0"}
                ),
                "selection_record_schema_version_invalid",
            ),
            (
                "wrong_tokens",
                lambda selection: selection.update(
                    {"collection_prefill_tokens": 1024}
                ),
                "selection_record_collection_prefill_tokens_mismatch",
            ),
            (
                "wrong_selected_tokens",
                lambda selection: selection.update(
                    {"selected_prefill_tokens": 1024}
                ),
                "selection_record_selected_branch_malformed",
            ),
            (
                "refused",
                lambda selection: selection.update(
                    {
                        "collection_prefill_tokens": 4096,
                        "selected_prefill_tokens": None,
                        "status": "refused",
                        "refusal": {
                            "code": "no_g2a_prefill_rung_qualifies",
                            "fallback_action": "collect_at_4096",
                        },
                    }
                ),
                "selection_record_refused_not_supported",
            ),
        )
        for case, mutate, code in cases:
            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                with self.subTest(case=case, pack_id=pack_id):
                    with tempfile.TemporaryDirectory(
                        prefix=f"d117-floor-selection-{case}-"
                    ) as temporary:
                        pin = fixture_prefill_pin(Path(temporary))
                        pin_value = json.loads(pin.read_text(encoding="utf-8"))
                        selection_path = (
                            pin.parent / pin_value["selection_record"]["path"]
                        )
                        selection = json.loads(
                            selection_path.read_text(encoding="utf-8")
                        )
                        mutate(selection)
                        rewrite_bound_json(pin, "selection_record", selection)
                        with self.assertRaisesRegex(ValueError, code):
                            load_generator(pack_id).configure_prefill_pin(pin)

    def test_alpha_dominance_registration_matches_contrast(self) -> None:
        floor = load_generator("d117_floor_qwen3-1p7b_v5")
        contrast = load_generator("d117_contrast_v5")
        self.assertEqual(
            floor.dominance_criterion_registration(),
            contrast.dominance_criterion_registration(),
        )
        self.assertEqual(
            floor.dominance_criterion_registration()["component_dispositions"]
            ["absolute_common_mode"]["reason"],
            ABSOLUTE_COMMON_MODE_REASON,
        )

    def test_beta_dominance_registration_matches_contrast(self) -> None:
        floor = load_generator("d117_floor_qwen3-8b_v5")
        contrast = load_generator("d117_contrast_v5")
        self.assertEqual(
            floor.dominance_criterion_registration(),
            contrast.dominance_criterion_registration(),
        )
        self.assertEqual(
            floor.dominance_criterion_registration()["component_dispositions"]
            ["absolute_common_mode"]["reason"],
            ABSOLUTE_COMMON_MODE_REASON,
        )

    def test_generators_do_not_synthesize_a_missing_g2a_prompt_pin(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-no-pin-") as temporary:
            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                with self.subTest(pack_id=pack_id):
                    attempted = subprocess.run(
                        [
                            sys.executable,
                            str(
                                ROOT
                                / "configs/campaigns"
                                / pack_id
                                / "generate_configs.py"
                            ),
                            "--output-root",
                            temporary,
                        ],
                        cwd=ROOT,
                        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    self.assertNotEqual(attempted.returncode, 0)
                    self.assertIn("prefill_prompt_pin_unresolved", attempted.stderr)

    def test_generators_are_deterministic_closed_and_checkable(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-v5-") as temporary:
            root = Path(temporary)
            repository = self.generation_repository(root)
            pin = fixture_prefill_pin(root)
            for profile, pack_id, _model_id, model_name, plan_id in FLOORS:
                with self.subTest(pack_id=pack_id):
                    module = load_generator(pack_id, repository=repository)
                    module.configure_prefill_pin(pin)
                    first = root / f"{pack_id}-first"
                    second = root / f"{pack_id}-second"
                    count1, plan_sha1, tree_sha1 = module.generate(first)
                    count2, plan_sha2, tree_sha2 = module.generate(second)
                    self.assertEqual((count1, count2), (100, 100))
                    self.assertEqual((plan_sha1, tree_sha1), (plan_sha2, tree_sha2))
                    first_pack = first / "configs/campaigns" / pack_id
                    second_pack = second / "configs/campaigns" / pack_id
                    self.assertEqual(file_snapshot(first_pack), file_snapshot(second_pack))
                    self.assertEqual(
                        module.actual_pack_paths(first_pack),
                        set(module.expected_pack_paths()),
                    )
                    self.assertEqual(
                        module.validate_generation_output_inventory(
                            module.GenerationIdentity()
                        ),
                        {
                            Path("configs/campaigns") / pack_id / path
                            for path in module.expected_pack_paths()
                        },
                    )
                    checked = subprocess.run(
                        [
                            sys.executable,
                            str(
                                repository / "configs/campaigns" / pack_id
                                / "generate_configs.py"
                            ),
                            "--check",
                            "--output-root",
                            str(first),
                        ],
                        cwd=repository,
                        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(checked.returncode, 0, checked.stderr)
                    self.assertIn("verified", checked.stdout)

                    plan = json.loads((first_pack / "calibration_plan.json").read_text())
                    self.assertEqual(plan["plan_id"], plan_id)
                    self.assertEqual(plan["fixed_n"], 10)
                    comparative = [
                        cell for cell in plan["floor_cells"]
                        if cell["kind"] == "comparative_abba"
                    ]
                    self.assertEqual(len(comparative), 3)
                    for cell in comparative:
                        criterion = cell["floor_estimator_registration"][
                            "dominance_criterion"
                        ]
                        self.assertEqual(criterion["threshold"], 2.0)
                        self.assertEqual(criterion["comparison"], "greater_than_or_equal")
                        self.assertTrue(criterion["all_must_pass"])
                        self.assertEqual(
                            criterion["component_dispositions"]["absolute_common_mode"][
                                "status"
                            ],
                            "not_applicable",
                        )
                        self.assertEqual(
                            criterion["component_dispositions"][
                                "comparative_common_mode"
                            ],
                            {
                                "status": "mandatory",
                                "withdrawal_comparison": "R_cm < 2.0",
                                "withdrawal_consequence": (
                                    "withdraw_dominance_sentence"
                                ),
                            },
                        )

                    configs = sorted(
                        path for path in first_pack.glob("[0-9][0-9]_*/d117*.json")
                    )
                    self.assertEqual(len(configs), 100)
                    for path in configs:
                        self.assertEqual(json.loads(path.read_bytes())["sampling"]["idle_seconds"], 57.6)
                    decode_configs = configs[:50]
                    prefill_configs = configs[50:]
                    decode_manifest = json.loads(
                        (first_pack / "decode_prompt_manifest.json").read_text()
                    )
                    self.assertEqual(len(decode_manifest["items"]), 1)
                    self.assertEqual(
                        decode_manifest["source_manifest"]["subset_id"], "sky_color"
                    )
                    self.assertEqual(
                        decode_manifest["items"][0]["output_policy"],
                        "fixed_budget_exact",
                    )
                    decode_workloads = [
                        json.loads(path.read_text())["workload_profile"]
                        for path in decode_configs
                    ]
                    self.assertEqual(
                        {row["suite_manifest_ref"] for row in decode_workloads},
                        {f"configs/campaigns/{pack_id}/decode_prompt_manifest.json"},
                    )
                    self.assertEqual(
                        len({row["suite_manifest_sha256"] for row in decode_workloads}),
                        1,
                    )
                    prefill_workloads = [
                        json.loads(path.read_text())["workload_profile"]
                        for path in prefill_configs
                    ]
                    self.assertTrue(
                        all("suite_manifest_ref" not in row for row in prefill_workloads)
                    )
                    self.assertEqual(
                        {
                            row["prompt_token_expectation"]["token_count"]
                            for row in prefill_workloads
                        },
                        {512},
                    )
                    for path in configs:
                        config = json.loads(path.read_text())
                        self.assertEqual(config["model"]["name"], model_name)
                        self.assertEqual(
                            config["model"]["source"],
                            MODEL_PANEL_ROWS[_model_id]["source"],
                        )
                        self.assertEqual(
                            config["model"]["revision"],
                            MODEL_PANEL_ROWS[_model_id]["revision"],
                        )
                        self.assertEqual(
                            config["model"]["tokenizer_json_sha256"],
                            TOKENIZER_SHA256,
                        )
                        self.assertEqual(
                            config["model"]["chat_template_sha256"],
                            CHAT_TEMPLATE_SHA256,
                        )
                    tree = json.loads((first_pack / "plan_tree.json").read_text())
                    unit_prefix = profile.lower()
                    units = tree["arm_attachments"]["identity_pin_projection"][
                        "identity_units"
                    ]
                    self.assertEqual(
                        [unit["identity_unit_id"] for unit in units],
                        [unit_prefix, f"{unit_prefix}/prefill_p512"],
                    )
                    self.assertEqual(
                        [len(unit["config_inventory"]) for unit in units], [50, 50]
                    )
                    self.assertEqual(
                        units[0]["declared_identity"]["workload_profile"][
                            "suite_manifest_ref"
                        ],
                        f"configs/campaigns/{pack_id}/decode_prompt_manifest.json",
                    )
                    self.assertEqual(
                        units[1]["declared_identity"]["workload_profile"][
                            "prompt_token_expectation"
                        ]["token_count"],
                        512,
                    )
                    self.assertEqual(
                        tree["arm_attachments"]["arm_readiness"]["row_registry"][
                            "plan_profile"
                        ],
                        profile,
                    )
                    decode = json.loads(
                        (first_pack / "decode_workload_candidate.json").read_text()
                    )
                    self.assertEqual(
                        tree["decode_workload"]["sha256"],
                        hashlib.sha256(
                            (first_pack / "decode_workload_candidate.json").read_bytes()
                        ).hexdigest(),
                    )
                    self.assertEqual(
                        decode["rendering_policy"],
                        {
                            "messages": [
                                {"role": "user", "content": "<profile prompt text>"}
                            ],
                            "add_generation_prompt": True,
                            "chat_template_applied": True,
                            "enable_thinking": "false",
                            "output_policy": "greedy_forced_512_suppress_eos",
                        },
                    )
                    self.assertEqual(
                        decode["assignment"]["rule_id"],
                        "ruling-171a-floor-index-zero.v1",
                    )
                    rendered = decode["per_model"][0]
                    self.assertEqual(rendered["model_id"], _model_id)
                    self.assertEqual(
                        rendered["prompts"][0]["prompt_token_ids"][-4:],
                        [151667, 271, 151668, 271],
                    )

    def test_contrast_references_resolve_to_matching_floor_plan_digests(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-link-") as temporary:
            output = Path(temporary)
            repository = self.generation_repository(output)
            pin = fixture_prefill_pin(output)
            for _profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                module = load_generator(pack_id, repository=repository)
                module.configure_prefill_pin(pin)
                module.generate(output)

            contrast = load_generator("d117_contrast_v5")
            contrast.configure_model_pair(
                PANEL,
                "qwen3-1p7b",
                "qwen3-8b",
                decode_workload_path=WORKLOAD,
                prefill_length=512,
                prefill_prompt_pin_path=pin,
            )
            contrast.generate(output, contrast.GenerationIdentity())
            gamma = (
                output
                / "configs/campaigns/d117_contrast_qwen3-1p7b_vs_qwen3-8b_v5"
            )
            tree = json.loads((gamma / "plan_tree.json").read_text())
            units = tree["arm_attachments"]["identity_pin_projection"]["identity_units"]
            self.assertEqual(
                [unit["identity_unit_id"] for unit in units],
                ["A/decode", "A/prefill_p512", "B/decode", "B/prefill_p512"],
            )
            references = {
                unit["producer_plan_reference"]["path"]:
                unit["producer_plan_reference"]["plan_id"]
                for unit in units
            }
            self.assertEqual(len(references), 2)
            for reference, expected_plan_id in references.items():
                plan_path = gamma / reference
                self.assertTrue(plan_path.is_file(), reference)
                raw = plan_path.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                plan = json.loads(raw)
                self.assertEqual(plan["plan_id"], expected_plan_id)
                sidecar = plan_path.with_suffix(".sha256").read_text()
                self.assertEqual(sidecar, f"{digest}  calibration_plan.json\n")
                floor_tree = json.loads((plan_path.parent / "plan_tree.json").read_text())
                self.assertEqual(floor_tree["plan"]["actual_sha256"], digest)

    def test_arm_registry_and_pack_record_accept_the_v5_floor_roster(self) -> None:
        with tempfile.TemporaryDirectory(prefix="d117-floor-roster-") as temporary:
            output = Path(temporary)
            repository = self.generation_repository(output)
            pin = fixture_prefill_pin(output)
            registry, _raw = arm_readiness.load_registry(ROOT)
            installed = registry["freeze_evidence_lifecycle"]["successor_policy"][
                "successor_pack_ids"
            ]
            self.assertEqual(
                installed,
                {
                    "ALPHA": "d117_floor_qwen3-1p7b_v5",
                    "BETA": "d117_floor_qwen3-8b_v5",
                    "GAMMA": "d117_contrast_qwen3-1p7b_vs_qwen3-8b_v5",
                },
            )
            pack_roots: list[tuple[str, Path]] = []
            for profile, pack_id, _model_id, _model_name, _plan_id in FLOORS:
                module = load_generator(pack_id, repository=repository)
                module.configure_prefill_pin(pin)
                module.generate(output)
                pack = output / "configs/campaigns" / pack_id
                pack_roots.append((profile, pack))
                self.assertEqual(arm_readiness._plan_profile(pack, registry), profile)
                tree_raw = (pack / "plan_tree.json").read_bytes()
                tree = json.loads(tree_raw)
                sidecar_raw = (pack / "plan_tree.sha256").read_bytes()
                record = {
                    "pack_id": pack_id,
                    "plan_id": tree["plan"]["plan_id"],
                    "window_id": tree["window_identity"]["window_id"],
                    "pack_root": str(pack.resolve()),
                    "pack_digest_algorithm": arm_readiness.PACK_DIGEST_ALGORITHM,
                    "pack_sha256": "a" * 64,
                    "plan_tree_path": "plan_tree.json",
                    "plan_tree_sha256": hashlib.sha256(tree_raw).hexdigest(),
                    "plan_tree_sidecar_path": "plan_tree.sha256",
                    "plan_tree_sidecar_sha256": hashlib.sha256(sidecar_raw).hexdigest(),
                }
                arm_readiness._validate_pack(record, f"{profile} pack")

            contrast = load_generator("d117_contrast_v5")
            contrast.configure_model_pair(
                PANEL,
                "qwen3-1p7b",
                "qwen3-8b",
                decode_workload_path=WORKLOAD,
                prefill_length=512,
                prefill_prompt_pin_path=pin,
            )
            contrast.generate(output, contrast.GenerationIdentity())
            gamma = (
                output
                / "configs/campaigns/d117_contrast_qwen3-1p7b_vs_qwen3-8b_v5"
            )
            pack_roots.append(("GAMMA", gamma))
            self.assertEqual(arm_readiness._plan_profile(gamma, registry), "GAMMA")

            marker_members = []
            for profile, pack in pack_roots:
                tree_raw = (pack / "plan_tree.json").read_bytes()
                tree = json.loads(tree_raw)
                plan_path = pack / tree["plan"]["path"]
                marker_members.append(
                    {
                        "profile": profile,
                        "pack_id": pack.name,
                        "pack_path": f"configs/campaigns/{pack.name}",
                        "pack_digest_algorithm": arm_readiness.PACK_DIGEST_ALGORITHM,
                        "pack_sha256": "0" * 64,
                        "plan_tree": {
                            "path": "plan_tree.json",
                            "sha256": hashlib.sha256(tree_raw).hexdigest(),
                            "sidecar_path": "plan_tree.sha256",
                            "sidecar_sha256": hashlib.sha256(
                                (pack / "plan_tree.sha256").read_bytes()
                            ).hexdigest(),
                        },
                        "frozen_plan": {
                            "plan_id": tree["plan"]["plan_id"],
                            "window_id": tree["window_identity"]["window_id"],
                            "path": tree["plan"]["path"],
                            "sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(),
                        },
                        "freeze_receipt": {
                            "schema_version": arm_readiness.FREEZE_RECEIPT_V2_SCHEMA,
                            "receipt_id": "freeze-0004",
                            "ordinal": 4,
                            "path": (
                                "arm_readiness.freeze.receipts/freeze-0004.json"
                            ),
                            "sha256": "0" * 64,
                            "sidecar_path": (
                                "arm_readiness.freeze.receipts/"
                                "freeze-0004.json.sha256"
                            ),
                            "sidecar_sha256": "0" * 64,
                            "status": "PASS",
                        },
                    }
                )
            accepted = arm_readiness.validate_family_publication_marker(
                family_marker(marker_members),
                first_generation=arm_readiness._family_first_generation(registry),
            )
            self.assertEqual(
                [(row["profile"], row["pack_id"]) for row in accepted["members"]],
                [(profile, pack.name) for profile, pack in pack_roots],
            )


def _canonical_sha256(value: object) -> str:
    raw = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class D179V5ReportedEnergyRegistrationTests(unittest.TestCase):
    def test_allowance_rule_of_each_acceptance_generation(self):
        rule = calibration_bracketing.acceptance_allowance_rule
        for acceptance_id, expected in (
            ("d079_calibration_acceptance_v2_n19", "max(observed_drift_s,0.010818)"),
            ("d079_calibration_acceptance_v2_n17_r6", "max(observed_drift_s,0.009724)"),
            ("d079_calibration_acceptance_v2_n24_25g83_r2", "max(observed_drift_s,0.014531)"),
        ):
            with self.subTest(acceptance_id):
                self.assertEqual(rule(acceptance_id), expected)
        spec = json.loads((ROOT / "configs/campaigns/d117_floor_qwen3-1p7b_v5/extraction_spec.json").read_bytes())
        for cell in spec["cells"]:
            basis = cell["calibration_basis"]
            self.assertEqual(basis["allowance_rule"], rule(basis["issued_acceptance"]["acceptance_id"]))

    def test_both_v5_generators_install_cell_bound_registrations_before_spec(self):
        from joulewise.paper_reported_energy import (
            _spec_prefill_length, reported_energy_registration, verify_registration_ordering,
        )
        temporary = tempfile.TemporaryDirectory(prefix="d179-v5-pin-")
        self.addCleanup(temporary.cleanup)
        pin = fixture_prefill_pin(Path(temporary.name))
        for model in ("qwen3-1p7b", "qwen3-8b"):
            with self.subTest(model=model):
                generator = load_generator(f"d117_floor_{model}_v5")
                generator.configure_prefill_pin(pin)
                generator.load_and_verify_families()
                absolute = [f"repeat-{i}" for i in range(10)]
                blocks = [{"block_id": f"block-{i}", "members": {
                    position: f"block-{i}-{position}" for position in ("A1", "B1", "B2", "A2")}}
                    for i in range(10)]
                p512_absolute = [f"p512-{item}" for item in absolute]
                p512_blocks = [{"block_id": f"p512-{b['block_id']}", "members": {
                    position: f"p512-{item}" for position, item in b["members"].items()}} for b in blocks]
                ids = absolute + [v for b in blocks for v in b["members"].values()]
                ids += p512_absolute + [v for b in p512_blocks for v in b["members"].values()]
                rows = [{"bundle_id": item, "config_sha256": f"{i:064x}"} for i, item in enumerate(ids)]
                spec = generator.build_extraction_spec(
                    generator.decode_family_definition(), generator.prefill_family_definition(),
                    generator.p512_family_definition(), absolute, blocks, p512_absolute,
                    p512_blocks, rows, "a" * 64)
                _validate_registered_spec(spec)
                self.assertEqual(spec["reported_energy_registration"]["registration_sha256"],
                                 registration_sha256(model))
                pinned_digest = {
                    "qwen3-1p7b": "d89011dbda01172c41ebaa200d2410b37419fc2ee626700945a811d51b136952",
                    "qwen3-8b": "88e0f5c179a7ecccb1f048f209e25ed0f239772cc078cf650c50957beceab138",
                }[model]
                self.assertEqual(registration_sha256(model), pinned_digest)
                self.assertIn(pinned_digest, (ROOT / "docs/contracts/paper_reported_energy.md").read_text())
                self.assertEqual(spec["reported_energy_registration"]["registration_ordering"],
                                 "registration_digest_must_predate_first_frozen_spec")
                for cell in spec["reported_energy_cells"]:
                    self.assertEqual(cell["projection_registration"], reported_energy_registration(cell["cell_id"]))
                    self.assertEqual(cell["phase_ratio_estimand"], cell["projection_registration"]["phase_ratio_estimand"])
                    self.assertIsNone(cell["numeric_value"])
                # Counterfactual: removing a generator registration must refuse,
                # while the independent frozen floor validator still accepts.
                missing = deepcopy(spec)
                del missing["reported_energy_cells"][0]["phase_ratio_estimand"]
                with self.assertRaises(ValueError):
                    _validate_registered_spec(missing)
                self.assertEqual(validate_extraction_spec(missing), [])
                self.assertEqual(spec["cells"], missing["cells"])
                # The committed spec binds the pack's declared long-prefill
                # length, independently of the synthetic p512 mutation fixture.
                committed_spec = json.loads((ROOT / generator.SPEC_REL).read_bytes())
                _validate_registered_spec(committed_spec)
                proof = verify_registration_ordering(ROOT, model)
                self.assertEqual(
                    proof["registration_sha256"],
                    registration_sha256(model, _spec_prefill_length(committed_spec)),
                )
                self.assertEqual(
                    proof["registration_sha256"],
                    committed_spec["reported_energy_registration"]["registration_sha256"],
                )
                self.assertNotEqual(proof["registration_commit"], proof["spec_commit"])

    def test_reporting_section_does_not_change_floor_output(self) -> None:
        spec_path = ROOT / "configs/campaigns/d117_floor_qwen3-1p7b_v5/extraction_spec.json"
        spec = json.loads(spec_path.read_bytes())
        floor_only = deepcopy(spec)
        del floor_only["reported_energy_cells"]
        del floor_only["reported_energy_registration"]
        self.assertEqual(validate_extraction_spec(spec), validate_extraction_spec(floor_only))
        self.assertEqual(
            _canonical_sha256(spec["cells"]),
            spec["reported_energy_registration"]["floor_projection_sha256"],
        )

        class FakeSession:
            ready = False
            refusal_reasons = ()

            def provenance_for(self, bundle_id: str) -> None:
                return None

        def fake_report(**kwargs: object) -> floor_extraction.CellReport:
            return floor_extraction.CellReport(
                cell_id=str(kwargs["cell_id"]),
                kind=(
                    "absolute" if "members" in kwargs else "comparative"
                ),
                metric=str(kwargs["metric"]),
                window_class=str(kwargs["window_class"]),
                cap_hit_policy=str(kwargs["cap_hit_policy"]),
                members=(),
                excluded_slots=(),
                n_planned=10,
                n_admitted=0,
                refusal_reasons=("synthetic_plan_test",),
                floor=None,
                anchor_shift_bound_max_j=None,
            )

        patches = (
            mock.patch.object(
                floor_extraction, "campaign_cooldown_evidence", return_value={}
            ),
            mock.patch.object(
                floor_extraction,
                "AuthenticatedConsumptionSession",
                return_value=FakeSession(),
            ),
            mock.patch.object(
                floor_extraction,
                "_whole_window_extraction_refusals",
                return_value=("synthetic_plan_test",),
            ),
            mock.patch.object(
                floor_extraction, "extract_absolute_cell", side_effect=fake_report
            ),
            mock.patch.object(
                floor_extraction, "extract_comparative_cell", side_effect=fake_report
            ),
        )
        with tempfile.TemporaryDirectory(prefix="d117-floor-output-identity-") as temp:
            temp_root = Path(temp)
            with_reported_spec = temp_root / "with-reported.json"
            floor_only_spec = temp_root / "floor-only.json"
            shutil.copy2(spec_path, with_reported_spec)
            floor_only_spec.write_text(
                json.dumps(floor_only, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            with_reported_out = temp_root / "with-reported-output.json"
            floor_only_out = temp_root / "floor-only-output.json"

            with (
                patches[0],
                patches[1],
                patches[2],
                patches[3],
                patches[4],
                redirect_stderr(StringIO()),
            ):
                with_reported_status = extract_main(
                    [
                        "--runs-root",
                        str(ROOT),
                        "--spec",
                        str(with_reported_spec),
                        "--out",
                        str(with_reported_out),
                    ]
                )
                floor_only_status = extract_main(
                    [
                        "--runs-root",
                        str(ROOT),
                        "--spec",
                        str(floor_only_spec),
                        "--out",
                        str(floor_only_out),
                    ]
                )

            self.assertEqual(with_reported_status, floor_only_status)
            with_reported_bytes = with_reported_out.read_bytes()
            floor_only_bytes = floor_only_out.read_bytes()
            self.assertEqual(with_reported_bytes, floor_only_bytes)
            self.assertEqual(
                hashlib.sha256(with_reported_bytes).hexdigest(),
                hashlib.sha256(floor_only_bytes).hexdigest(),
            )


if __name__ == "__main__":
    unittest.main()
