from __future__ import annotations

import copy
import hashlib
import io
import inspect
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from dataclasses import replace
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from joulewise import detection_floor
from joulewise.authentication_io import (
    V2AuthenticationInputError,
    V2AuthenticationReadSession,
)
from joulewise.analysis_engine.registry import normalized_json_bytes
from joulewise.detection_floor import (
    CONDITION_FAMILY_DOMAIN,
    STACK_IDENTITY_DOMAIN,
    canonical_domain_sha256,
    complete_bundle_sha256,
)
from joulewise.calibration_bracketing import (
    ANCHOR_V3_R7_ACCEPTANCE_BOUND_PATH,
    PREDECESSOR_ACCEPTANCE_BOUND_PATH,
    load_calibration_acceptance_bound,
)
from joulewise.calibration_ledger import LEDGER_SCHEMA, load_calibration_ledger_snapshot
from joulewise.floor_extraction import (
    CellReport,
    MemberReport,
    extract_cells,
    validate_d117_mint_consumption_report,
    validate_extraction_spec,
)
from joulewise.whole_window import (
    MAX_BRACKET_CONSUMPTION_SEMANTICS_ID,
    MINTED_CONSUMPTION_SEMANTICS_ID,
)
from scripts import mint_floor_artifact as mint1
from scripts import mint_floor_artifact_generalized as generalized
from tests.test_mint_floor_artifact import (
    PLAN_SOURCE,
    allowance,
    authenticated_components,
    launch_lineage,
    member,
    report_floor,
    source_regime,
    stack_identity,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
MINT1_PINSET = REPO_ROOT / "scripts" / "floor_mint_pinsets" / "mint1.json"
SEVEN_B_CONFIG_ROOT = (
    REPO_ROOT / "configs" / "campaigns" / "qwen25_7b_decode_floor_v1"
)
SEVEN_B_PLAN = SEVEN_B_CONFIG_ROOT / "calibration_plan.json"
SEVEN_B_FAMILY = (
    SEVEN_B_CONFIG_ROOT
    / "condition_families"
    / "condition_family_df_ph_decode_qwen25_7b.json"
)
SEVEN_B_BASIS_SHA256 = (
    "3ff9128b170136c57eea1376e954d32736d82d319d0d82bd1b64a78e616f1173"
)
SEVEN_B_ABSOLUTE_FLOOR_J = 6.294380135190098
SEVEN_B_COMPARATIVE_FLOOR_J = 13.998036715259254
SEVEN_B_OPERATIVE_LITERAL = "13.998037"
SEVEN_B_ABSOLUTE_ALLOWANCE_J = 0.4
SEVEN_B_COMPARATIVE_ALLOWANCE_J = SEVEN_B_ABSOLUTE_ALLOWANCE_J
SEVEN_B_EVIDENCE_ROOT_ID = "window_7bfloor_20260729"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_pinset(root: Path, value: dict) -> tuple[Path, str]:
    path = root / "pinset.json"
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path, file_sha256(path)


def seven_b_pinset() -> dict:
    plan_sha256 = file_sha256(SEVEN_B_PLAN)
    family = load_json(SEVEN_B_FAMILY)
    family_sha256 = canonical_domain_sha256(CONDITION_FAMILY_DOMAIN, family)
    return {
        "schema_version": generalized.PINSET_SCHEMA_VERSION,
        "mint_tool_version": "joulewise.floor_mint.generalized.v1",
        "plan": {
            "plan_id": "qwen25-7b-decode-floor-v1-m3max",
            "sha256": plan_sha256,
            "declared_calibration_scope": "production_window",
            "artifact_calibration_scope": "production_window",
        },
        "artifact": {
            "cell_id": "df-ph-decode-qwen25-7b-floor",
            "transport_group_id": (
                "tg-df-ph-decode-qwen25-7b-production-v1"
            ),
            "source_class": "prospective",
        },
        "cell": {
            "condition_family_id": "df-ph-decode-qwen25-7b",
            "condition_family_sha256": family_sha256,
            "metric": "phase_energy_j.decode",
            "window_class": "phase",
            "target_precheck_path": ["phase", "decode"],
            "operative_floor_six_decimal": SEVEN_B_OPERATIVE_LITERAL,
        },
        "absolute": {
            "evidence_root_id": SEVEN_B_EVIDENCE_ROOT_ID,
            "calibration_cell_id": (
                "df-ph-decode-qwen25-7b-absolute"
            ),
            "evaluation_basis_sha256": SEVEN_B_BASIS_SHA256,
            "evaluation_basis_members": 59,
            "extraction_spec_members": 50,
            "expected_n": 10,
            "drift_allowance_j": SEVEN_B_ABSOLUTE_ALLOWANCE_J,
            "order_manifest_id": "qwen25-7b-decode-floor-v1-order-v1",
        },
        "comparative": {
            "evidence_root_id": SEVEN_B_EVIDENCE_ROOT_ID,
            "calibration_cell_id": (
                "df-cmp-abba-ph-decode-qwen25-7b"
            ),
            "evaluation_basis_sha256": SEVEN_B_BASIS_SHA256,
            "evaluation_basis_members": 59,
            "extraction_spec_members": 50,
            "expected_n": 10,
            "drift_allowance_j": SEVEN_B_COMPARATIVE_ALLOWANCE_J,
            "order_manifest_id": "qwen25-7b-decode-floor-v1-order-v1",
        },
    }


def seven_b_components() -> tuple[
    dict, mint1.AuthenticatedComponent, mint1.AuthenticatedComponent
]:
    plan = load_json(SEVEN_B_PLAN)
    definition = load_json(SEVEN_B_FAMILY)
    definition_sha256 = canonical_domain_sha256(
        CONDITION_FAMILY_DOMAIN, definition
    )
    binding = {
        "condition_family_id": definition["condition_family_id"],
        "condition_family_definition": definition,
        "condition_family_sha256": definition_sha256,
    }
    absolute_plan = next(
        cell for cell in plan["cells"] if cell["kind"] == "absolute"
    )
    comparative_plan = next(
        cell
        for cell in plan["cells"]
        if cell["kind"] == "comparative_abba"
    )
    absolute_spec_cell = {
        "cell_id": absolute_plan["cell_id"],
        "kind": "absolute",
        "metric": "phase_energy_j.decode",
        "window_class": "phase",
        "condition_family_id": definition["condition_family_id"],
        "condition_family_definitions": {"all": binding},
        "members": [
            {"slot": bundle_id, "bundle_id": bundle_id}
            for bundle_id in absolute_plan["ordered_bundle_ids"]
        ],
    }
    comparative_spec_cell = {
        "cell_id": comparative_plan["cell_id"],
        "kind": "comparative",
        "metric": "phase_energy_j.decode",
        "window_class": "phase",
        "condition_family_id": definition["condition_family_id"],
        "condition_family_definitions": {"A": binding, "B": binding},
        "blocks": [
            {
                "block_id": block["block_id"],
                "members": {
                    member_row["position"]: member_row["bundle_id"]
                    for member_row in block["members"]
                },
            }
            for block in comparative_plan["ordered_blocks"]
        ],
    }
    combined_spec = {
        "schema_version": "joulewise.detection_floor_extraction_spec.v1",
        "cells": [absolute_spec_cell, comparative_spec_cell],
    }

    absolute_attribution_j = (
        SEVEN_B_ABSOLUTE_FLOOR_J - SEVEN_B_ABSOLUTE_ALLOWANCE_J
    )
    absolute_last = absolute_attribution_j / 0.9
    absolute_members = tuple(
        member(
            row["bundle_id"],
            absolute_last if index == 9 else 0.0,
        )
        for index, row in enumerate(absolute_spec_cell["members"])
    )
    comparative_ids = [
        block["members"][position]
        for block in comparative_spec_cell["blocks"]
        for position in ("A1", "B1", "B2", "A2")
    ]
    comparative_members = tuple(
        member(bundle_id, 0.0) for bundle_id in comparative_ids
    )
    comparative_attribution_j = (
        SEVEN_B_COMPARATIVE_FLOOR_J - SEVEN_B_COMPARATIVE_ALLOWANCE_J
    )
    absolute_allowance = allowance(
        SEVEN_B_ABSOLUTE_ALLOWANCE_J, SEVEN_B_BASIS_SHA256
    )
    comparative_allowance = allowance(
        SEVEN_B_COMPARATIVE_ALLOWANCE_J, SEVEN_B_BASIS_SHA256
    )
    regime = source_regime()
    order_manifest = {
        "manifest_id": "qwen25-7b-decode-floor-v1-order-v1",
        "calibration_plan_sha256": file_sha256(SEVEN_B_PLAN),
        "plan_id": plan["plan_id"],
    }
    absolute = mint1.AuthenticatedComponent(
        evidence_root_id=SEVEN_B_EVIDENCE_ROOT_ID,
        calibration_cell_id=absolute_plan["cell_id"],
        kind="absolute",
        report={"diagnostics": {"published_claim_floor": False}},
        report_sha256="1" * 64,
        spec=combined_spec,
        spec_sha256="2" * 64,
        order_manifest=order_manifest,
        order_manifest_sha256="3" * 64,
        campaign_log_sha256="4" * 64,
        cell={
            "floor": report_floor(
                n=10,
                widths=[0.0] * 10,
                drift_widened_guarded_floor_j=SEVEN_B_ABSOLUTE_FLOOR_J,
            )
        },
        spec_cell=absolute_spec_cell,
        members=absolute_members,
        widths_j=(0.0,) * 10,
        whole_window_evaluation_basis_sha256=SEVEN_B_BASIS_SHA256,
        evaluation_basis_member_count=59,
        consumption_semantics_id=(
            MAX_BRACKET_CONSUMPTION_SEMANTICS_ID
        ),
        whole_window_drift_allowance=absolute_allowance,
        source_regime=regime,
        scientific_config_identity_sha256="5" * 64,
        backend="powermetrics",
    )
    comparative = mint1.AuthenticatedComponent(
        evidence_root_id=SEVEN_B_EVIDENCE_ROOT_ID,
        calibration_cell_id=comparative_plan["cell_id"],
        kind="comparative",
        report={"diagnostics": {"published_claim_floor": False}},
        report_sha256="6" * 64,
        spec=combined_spec,
        spec_sha256="7" * 64,
        order_manifest=order_manifest,
        order_manifest_sha256="8" * 64,
        campaign_log_sha256="9" * 64,
        cell={
            "floor": report_floor(
                n=10,
                widths=[comparative_attribution_j, *([0.0] * 9)],
                drift_widened_guarded_floor_j=(
                    SEVEN_B_COMPARATIVE_FLOOR_J
                ),
            ),
            "point_floor_diagnostic": {
                "label": "repeatability_diagnostic",
                "published_claim_floor": False,
            },
        },
        spec_cell=comparative_spec_cell,
        members=comparative_members,
        widths_j=(comparative_attribution_j, *([0.0] * 9)),
        whole_window_evaluation_basis_sha256=SEVEN_B_BASIS_SHA256,
        evaluation_basis_member_count=59,
        consumption_semantics_id=MAX_BRACKET_CONSUMPTION_SEMANTICS_ID,
        whole_window_drift_allowance=comparative_allowance,
        source_regime=regime,
        scientific_config_identity_sha256="5" * 64,
        backend="powermetrics",
    )
    return plan, absolute, comparative


def _synthetic_consumption(
    root: Path,
    _member_ids: set[str],
    basis_sha256: str,
    **_kwargs: object,
) -> tuple[dict[str, dict], str]:
    summaries = {
        bundle.name: load_json(bundle / "summary_metrics.json")
        for bundle in root.iterdir()
        if bundle.is_dir() and (bundle / "summary_metrics.json").is_file()
    }
    semantics = (
        MINTED_CONSUMPTION_SEMANTICS_ID
        if basis_sha256 == mint1.WINDOW_C_EVALUATION_BASIS_SHA256
        else MAX_BRACKET_CONSUMPTION_SEMANTICS_ID
    )
    return summaries, semantics


def _synthetic_allowances(
    _root: Path,
    _member_ids: set[str],
    *,
    evaluation_basis_sha256: str,
    **_kwargs: object,
) -> mock.Mock:
    if evaluation_basis_sha256 == mint1.A10_EVALUATION_BASIS_SHA256:
        value = mint1.A10_DRIFT_ALLOWANCE_J
    elif evaluation_basis_sha256 == mint1.WINDOW_C_EVALUATION_BASIS_SHA256:
        value = mint1.WINDOW_C_DRIFT_ALLOWANCE_J
    else:
        value = SEVEN_B_ABSOLUTE_ALLOWANCE_J
    return mock.Mock(
        status="allowances",
        allowances={
            "gross_energy": allowance(value, evaluation_basis_sha256)
        },
    )


def _configure_fixture_core(core: object) -> object:
    original_authenticate = core._authenticate_component

    def authenticate(paths, **kwargs):
        return original_authenticate(
            paths,
            **kwargs,
            consumption_authenticator=_synthetic_consumption,
            allowance_deriver=_synthetic_allowances,
        )

    core._authenticate_component = authenticate
    core.build_stack_identity = lambda _config, _metadata: stack_identity()
    core.scientific_config_identity = lambda _config: {"synthetic": "same"}
    return core


def _write_bundle(
    root: Path,
    *,
    bundle_id: str,
    metric_value_j: float,
    half_width_j: float,
    plan_sha256: str,
    block_id: str | None = None,
    position: str | None = None,
) -> tuple[str, str]:
    bundle = root / bundle_id
    bundle.mkdir(parents=True, exist_ok=True)
    tags = [f"calibration-plan-sha256={plan_sha256}"]
    if block_id is not None and position is not None:
        tags.extend(
            [
                f"calibration-abba-block-id={block_id}",
                f"calibration-abba-label={position[0]}",
                (
                    "calibration-abba-sequence-index="
                    f"{('A1', 'B1', 'B2', 'A2').index(position) + 1}"
                ),
            ]
        )
    config = {
        "run_id": bundle_id,
        "run_metadata": {"tags": tags},
        "hardware_target": {"telemetry_backend": "powermetrics"},
    }
    summary = {
        "status": "succeeded",
        "phase_energy_j": {"decode": metric_value_j},
        "energy_anchor_shift_envelopes": {
            "/phase_energy_j/decode": {
                "point_j": metric_value_j,
                "lower_j": metric_value_j - half_width_j,
                "upper_j": metric_value_j + half_width_j,
                "max_abs_delta_j": half_width_j,
            }
        },
        "energy_bound_terms_j": {
            "E_interpolation_joint_edge_bound_j": 0.0
        },
        "window_evidence_precheck": {
            "phase": {
                "decode": {
                    "windows": [
                        {
                            "window_duration_s": 1.0,
                            "observed_window_p95_sample_gap_s": 0.1,
                            "observed_bracketing_max_sample_gap_s": 0.2,
                            "cadence_ratio": 1.5,
                            "clock_anchor_bound_s": 0.01,
                            "interpolation_joint_edge_bound_j": 0.02,
                        }
                    ]
                }
            }
        },
    }
    (bundle / "config.json").write_text(
        json.dumps(config, sort_keys=True), encoding="utf-8"
    )
    (bundle / "metadata.json").write_text("{}", encoding="utf-8")
    (bundle / "summary_metrics.json").write_text(
        json.dumps(summary, sort_keys=True), encoding="utf-8"
    )
    return (
        complete_bundle_sha256(bundle),
        hashlib.sha256((bundle / "config.json").read_bytes()).hexdigest(),
    )


def _install_component_fixture(
    base: Path,
    label: str,
    component: mint1.AuthenticatedComponent,
    *,
    evidence_root: Path | None = None,
) -> generalized.ComponentInputs:
    root = evidence_root or (base / f"{label}-root")
    root.mkdir(parents=True, exist_ok=True)
    spec_path = base / f"{label}-spec.json"
    spec_path.write_text(json.dumps(component.spec), encoding="utf-8")
    member_by_id = {member.bundle_id: member for member in component.members}
    rows = []
    if component.kind == "absolute":
        for index, spec_row in enumerate(component.spec_cell["members"]):
            member = member_by_id[spec_row["bundle_id"]]
            width = component.widths_j[index]
            bundle_sha256, config_sha256 = _write_bundle(
                root,
                bundle_id=member.bundle_id,
                metric_value_j=member.metric_value_j,
                half_width_j=width,
                plan_sha256=component.order_manifest["calibration_plan_sha256"],
            )
            rows.append(
                {
                    "bundle_id": member.bundle_id,
                    "bundle_sha256": bundle_sha256,
                    "config_sha256": config_sha256,
                    "metric_value_j": member.metric_value_j,
                    "anchor_shift_bound_j": width,
                    "excluded": False,
                    "reasons": [],
                }
            )
    else:
        for block_index, block in enumerate(component.spec_cell["blocks"]):
            member_width = component.widths_j[block_index] / 2.0
            for position in ("A1", "B1", "B2", "A2"):
                member = member_by_id[block["members"][position]]
                bundle_sha256, config_sha256 = _write_bundle(
                    root,
                    bundle_id=member.bundle_id,
                    metric_value_j=member.metric_value_j,
                    half_width_j=member_width,
                    plan_sha256=(
                        component.order_manifest["calibration_plan_sha256"]
                    ),
                    block_id=block["block_id"],
                    position=position,
                )
                rows.append(
                    {
                        "bundle_id": member.bundle_id,
                        "bundle_sha256": bundle_sha256,
                        "config_sha256": config_sha256,
                        "metric_value_j": member.metric_value_j,
                        "anchor_shift_bound_j": member_width,
                        "block_id": block["block_id"],
                        "position": position,
                        "excluded": False,
                        "reasons": [],
                    }
                )
    cell = copy.deepcopy(component.cell)
    cell["floor"]["whole_window_drift_allowance_provenance"] = dict(
        component.whole_window_drift_allowance
    )
    cell.update(
        {
            "cell_id": component.calibration_cell_id,
            "kind": component.kind,
            "metric": "phase_energy_j.decode",
            "window_class": "phase",
            "extractable": True,
            "refusal_reasons": [],
            "members": rows,
            "whole_window_drift_allowance": dict(
                component.whole_window_drift_allowance
            ),
        }
    )
    report = {
        "schema_version": mint1.EXTRACTION_SCHEMA_VERSION,
        "spec_schema_version": mint1.EXTRACTION_SPEC_SCHEMA_VERSION,
        "runs_root": str(root),
        "consumption_semantics_id": component.consumption_semantics_id,
        "spec_membership_refusals": [],
        "idle_admission_refusals": [],
        "cells": [cell],
    }
    report_path = base / f"{label}-report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    order = {
        **component.order_manifest,
        "executed_order": [
            {"run_id": bundle_id}
            for bundle_id in mint1._spec_member_ids(component.spec)
        ],
    }
    order_path = base / f"{label}-order.json"
    order_path.write_text(json.dumps(order), encoding="utf-8")
    spec_ids = mint1._spec_member_ids(component.spec)
    reference_count = component.evaluation_basis_member_count - len(spec_ids)
    basis_ids = [
        *spec_ids,
        *(f"{label}-reference-{index}" for index in range(reference_count)),
    ]
    (root / "campaign_log.jsonl").write_text(
        json.dumps(
            {
                "evaluation_basis": {
                    "sha256": component.whole_window_evaluation_basis_sha256,
                    "member_occurrences": [
                        {"bundle_id": bundle_id} for bundle_id in basis_ids
                    ],
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return generalized.ComponentInputs(
        evidence_root=root,
        report_path=report_path,
        spec_path=spec_path,
        order_manifest_path=order_path,
    )


def _role_components(
    absolute: mint1.AuthenticatedComponent,
    comparative: mint1.AuthenticatedComponent,
    *,
    role: str,
    family_id: str,
    plan_id: str,
    plan_sha256: str,
) -> tuple[
    mint1.AuthenticatedComponent,
    mint1.AuthenticatedComponent,
    dict,
]:
    metric = f"phase_energy_j.{role}"
    source_binding = absolute.spec_cell["condition_family_definitions"]["all"]
    definition = copy.deepcopy(source_binding["condition_family_definition"])
    definition["condition_family_id"] = family_id
    family_sha256 = canonical_domain_sha256(CONDITION_FAMILY_DOMAIN, definition)
    binding = {
        "condition_family_id": family_id,
        "condition_family_definition": definition,
        "condition_family_sha256": family_sha256,
    }

    def convert(
        component: mint1.AuthenticatedComponent,
    ) -> mint1.AuthenticatedComponent:
        spec_cell = copy.deepcopy(component.spec_cell)
        calibration_cell_id = f"{component.calibration_cell_id}-{role}"
        spec_cell["cell_id"] = calibration_cell_id
        spec_cell["metric"] = metric
        spec_cell["condition_family_id"] = family_id
        spec_cell["condition_family_definitions"] = (
            {"all": binding}
            if component.kind == "absolute"
            else {"A": binding, "B": binding}
        )
        order_manifest = {
            **component.order_manifest,
            "plan_id": plan_id,
            "calibration_plan_sha256": plan_sha256,
        }
        return replace(
            component,
            calibration_cell_id=calibration_cell_id,
            spec_cell=spec_cell,
            order_manifest=order_manifest,
        )

    return convert(absolute), convert(comparative), binding


def _v2_component_pin(component: mint1.AuthenticatedComponent) -> dict:
    return {
        "evidence_root_id": component.evidence_root_id,
        "calibration_cell_id": component.calibration_cell_id,
        "evaluation_basis_sha256": (
            component.whole_window_evaluation_basis_sha256
        ),
        "evaluation_basis_members": component.evaluation_basis_member_count,
        "extraction_spec_sha256": component.spec_sha256,
        "extraction_spec_members": len(
            set(_fixture_spec_member_ids(component.spec))
        ),
        "expected_n": (
            len(component.members)
            if component.kind == "absolute"
            else len(component.members) // 4
        ),
        "drift_allowance_j": component.whole_window_drift_allowance[
            "allowance_j"
        ],
        "order_manifest_id": component.order_manifest["manifest_id"],
        "order_manifest_sha256": component.order_manifest_sha256,
        "consumption_semantics_id": component.consumption_semantics_id,
        "members": [
            {
                "bundle_id": member_row.bundle_id,
                "config_sha256": member_row.config_sha256,
            }
            for member_row in component.members
        ],
    }


def _production_report_cell(
    component: mint1.AuthenticatedComponent,
    *,
    estimate: object | None = None,
) -> dict:
    """Emit the exact governed CellReport wire used by extract_cells."""

    core = generalized._fresh_original_core()
    if estimate is not None:
        pass
    elif component.kind == "absolute":
        estimate = core.absolute_false_effect_floor(
            [member_row.metric_value_j for member_row in component.members],
            admissible_half_widths_j=component.widths_j,
        )
    else:
        _blocks, deltas = core._comparative_blocks(component)
        estimate = core.comparative_false_effect_floor(
            deltas,
            admissible_half_widths_j=component.widths_j,
        )
    rows = tuple(
        MemberReport(
            slot=member_row.bundle_id,
            bundle_id=member_row.bundle_id,
            block_id=None,
            position=None,
            value_j=member_row.metric_value_j,
            cooldown_result="completed",
            cooldown_verified=True,
            cap_hit=False,
            excluded=False,
            reasons=(),
            anchor_shift_bound_j=0.0,
            operative_anchor_envelope=None,
            consumption_provenance=None,
            summary_sha256="0" * 64,
            bundle_sha256=member_row.bundle_sha256,
            config_sha256=member_row.config_sha256,
        )
        for member_row in component.members
    )
    return CellReport(
        cell_id=component.calibration_cell_id,
        kind=component.kind,
        metric=component.spec_cell["metric"],
        window_class=component.spec_cell["window_class"],
        cap_hit_policy="exclude_same_slot",
        members=rows,
        excluded_slots=(),
        n_planned=len(rows),
        n_admitted=len(rows),
        refusal_reasons=(),
        floor=estimate,
        anchor_shift_bound_max_j=max(component.widths_j, default=0.0),
        whole_window_drift_allowance=component.whole_window_drift_allowance,
    ).as_row()


def _fixture_spec_member_ids(spec: dict) -> tuple[str, ...]:
    """Independent physical-member projection for the golden pin fixture."""

    ids: list[str] = []
    for cell in spec.get("cells", []):
        if not isinstance(cell, dict):
            continue
        for row in cell.get("members", []):
            if isinstance(row, dict) and isinstance(row.get("bundle_id"), str):
                ids.append(row["bundle_id"])
        for block in cell.get("blocks", []):
            members = block.get("members") if isinstance(block, dict) else None
            if isinstance(members, dict):
                ids.extend(
                    bundle_id
                    for bundle_id in members.values()
                    if isinstance(bundle_id, str)
                )
    return tuple(ids)


def _v2_postcollection(
    absolute: mint1.AuthenticatedComponent,
    comparative: mint1.AuthenticatedComponent,
    *,
    acceptance_id: str,
    bracket_binding: dict,
    bracket_binding_sha256: str,
    extraction_report_sha256: str,
) -> dict:
    absolute_decimal = Decimal(
        str(absolute.cell["floor"]["drift_widened_guarded_floor_j"])
    )
    comparative_decimal = Decimal(
        str(comparative.cell["floor"]["drift_widened_guarded_floor_j"])
    )
    operative_decimal = max(absolute_decimal, comparative_decimal)

    def six(value: Decimal) -> str:
        return format(
            value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN),
            ".6f",
        )

    return {
        "absolute_evaluation_basis_sha256": (
            absolute.whole_window_evaluation_basis_sha256
        ),
        "absolute_evaluation_basis_members": (
            absolute.evaluation_basis_member_count
        ),
        "comparative_evaluation_basis_sha256": (
            comparative.whole_window_evaluation_basis_sha256
        ),
        "comparative_evaluation_basis_members": (
            comparative.evaluation_basis_member_count
        ),
        "pre_receipt_sha256": bracket_binding["endpoints"]["pre"][
            "receipt_digest"
        ],
        "pre_content_sha256": bracket_binding["endpoints"]["pre"][
            "content_digest"
        ],
        "post_receipt_sha256": bracket_binding["endpoints"]["post"][
            "receipt_digest"
        ],
        "post_content_sha256": bracket_binding["endpoints"]["post"][
            "content_digest"
        ],
        "bracket_binding_sha256": bracket_binding_sha256,
        "terminal_ledger_head_sha256": bracket_binding["terminal_head"][
            "head_digest"
        ],
        "observed_drift_s": "0.001000",
        "allowance_rule": generalized.allowance_rule_for(acceptance_id),
        "bracket_screen_s": generalized.bracket_screen_s_for(acceptance_id),
        "applied_allowance_s": generalized.bracket_screen_s_for(acceptance_id),
        "allowance_embedding_count": 1,
        "extraction_report_sha256": extraction_report_sha256,
        "absolute_floor_full_precision": str(absolute_decimal),
        "comparative_floor_full_precision": str(comparative_decimal),
        "operative_floor_full_precision": str(operative_decimal),
        "absolute_floor_six_decimal": six(absolute_decimal),
        "comparative_floor_six_decimal": six(comparative_decimal),
        "operative_floor_six_decimal": six(operative_decimal),
    }
def _fixture_canonical_sha256(value: object) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _fixture_artifact_sha256(value: object) -> str:
    payload = (
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _synthetic_bracket_evidence(
    producer_index: int,
    *,
    plan_id: str,
    plan_sha256: str,
    evidence_root_id: str,
    runs_root: Path,
    sequence_start: int,
) -> tuple[dict, list[dict], list[SimpleNamespace], SimpleNamespace]:
    digit_sets = (
        ("a", "b", "c", "d", "e"),
        ("4", "5", "6", "7", "8"),
        ("9", "0", "1", "2", "3"),
    )
    digits = digit_sets[producer_index % len(digit_sets)]
    capability_receipt = digits[0] * 64
    pre_receipt = digits[1] * 64
    pre_content = digits[2] * 64
    post_receipt = digits[3] * 64
    post_content = digits[4] * 64
    window_id = f"synthetic-window-{producer_index}"
    session_id = f"synthetic-session-{producer_index}"
    binding = {
        "schema_version": generalized.V2_BRACKET_BINDING_SCHEMA,
        "ledger_schema": "joulewise.calibration_observation_ledger.v1",
        "session_id": session_id,
        "window_id": window_id,
        "plan_id": plan_id,
        "plan_sha256": plan_sha256,
        "evidence_root_id": evidence_root_id,
        "runs_root": str(runs_root.resolve(strict=False)),
        "capability_receipt_digest": capability_receipt,
        "terminal_head": {
            "sequence": sequence_start + 2,
            "head_digest": post_receipt,
            "ledger_schema": "joulewise.calibration_observation_ledger.v1",
        },
        "endpoints": {
            "pre": {
                "attempt_id": f"attempt-{producer_index}-pre",
                "receipt_digest": pre_receipt,
                "content_digest": pre_content,
            },
            "post": {
                "attempt_id": f"attempt-{producer_index}-post",
                "receipt_digest": post_receipt,
                "content_digest": post_content,
            },
        },
    }
    binding["binding_digest"] = _fixture_canonical_sha256(binding)
    receipts = [
        {"receipt_digest": capability_receipt},
        {"receipt_digest": pre_receipt},
        {"receipt_digest": post_receipt},
    ]
    common = {
        "disposition": "valid",
        "bracket_session_id": session_id,
        "bracket_window_id": window_id,
        "bracket_plan_id": plan_id,
        "bracket_plan_sha256": plan_sha256,
        "bracket_evidence_root_id": evidence_root_id,
        "bracket_runs_root": str(runs_root.resolve(strict=False)),
    }
    observations = [
        SimpleNamespace(
            **common,
            sequence=sequence_start + 1,
            attempt_id=f"attempt-{producer_index}-pre",
            receipt_digest=pre_receipt,
            content_id=pre_content,
            exact_bound_lexeme_s="0.020000",
            bracket_slot="pre",
        ),
        SimpleNamespace(
            **common,
            sequence=sequence_start + 2,
            attempt_id=f"attempt-{producer_index}-post",
            receipt_digest=post_receipt,
            content_id=post_content,
            exact_bound_lexeme_s="0.021000",
            bracket_slot="post",
        ),
    ]
    session = SimpleNamespace(
        session_id=session_id,
        state="finalized",
        window_id=window_id,
        plan_id=plan_id,
        plan_sha256=plan_sha256,
        evidence_root_id=evidence_root_id,
        runs_root=str(runs_root.resolve(strict=False)),
        capability_receipt_digest=capability_receipt,
        finalized_slots={"pre": observations[0], "post": observations[1]},
    )
    return binding, receipts, observations, session


def _synthetic_verdict_bracket(
    observations: list[SimpleNamespace],
) -> dict:
    return {
        role: {
            "bracket_session_id": observation.bracket_session_id,
            "bracket_window_id": observation.bracket_window_id,
            "bracket_plan_id": observation.bracket_plan_id,
            "bracket_plan_sha256": observation.bracket_plan_sha256,
            "bracket_evidence_root_id": observation.bracket_evidence_root_id,
            "bracket_runs_root": observation.bracket_runs_root,
            "bracket_slot": observation.bracket_slot,
            "attempt_id": observation.attempt_id,
            "ledger_receipt_digest": observation.receipt_digest,
            "content_id": observation.content_id,
        }
        for role, observation in zip(("pre", "post"), observations)
    }


def synthetic_v2_fixture() -> tuple[
    dict,
    dict[str, generalized.V2ProducerInputs],
    SimpleNamespace,
]:
    # E1 §3.6 freezes this independent fixture oracle to R7.
    # An active-default move must not regenerate historical goldens.
    base_plan, base_absolute, base_comparative = seven_b_components()
    acceptance = load_calibration_acceptance_bound(ANCHOR_V3_R7_ACCEPTANCE_BOUND_PATH)
    assert acceptance is not None
    producers = []
    inputs = {}
    all_cell_ids = []
    all_group_ids = []
    all_allowlists = []
    ledger_receipts: list[dict] = []
    ledger_observations: list[SimpleNamespace] = []
    ledger_sessions: dict[str, SimpleNamespace] = {}
    for producer_index in range(2):
        plan_id = f"synthetic-d117-floor-plan-{producer_index}"
        plan_sha256 = f"{producer_index + 2:x}" * 64
        declared_sha256 = plan_sha256
        sidecar_sha256 = f"{producer_index + 6:x}" * 64
        evidence_root_id = f"synthetic-d117-root-{producer_index}"
        evidence_root = Path(f"/synthetic/evidence/{evidence_root_id}")
        plan = {
            **base_plan,
            "plan_id": plan_id,
            "calibration_scope": "production_window",
        }
        binding, receipts, observations, session = _synthetic_bracket_evidence(
            producer_index,
            plan_id=plan_id,
            plan_sha256=plan_sha256,
            evidence_root_id=evidence_root_id,
            runs_root=evidence_root,
            sequence_start=1 + 3 * producer_index,
        )
        ledger_receipts.extend(receipts)
        ledger_observations.extend(observations)
        ledger_sessions[session.session_id] = session
        bracket_binding_sha256 = _fixture_artifact_sha256(binding)
        extraction_spec_sha256 = f"{producer_index + 2:x}" * 64
        role_rows = []
        for role in ("decode", "prefill"):
            family_id = f"synthetic-{producer_index}-{role}"
            absolute, comparative, family_binding = _role_components(
                replace(base_absolute, evidence_root_id=evidence_root_id),
                replace(base_comparative, evidence_root_id=evidence_root_id),
                role=role,
                family_id=family_id,
                plan_id=plan_id,
                plan_sha256=plan_sha256,
            )
            absolute = replace(absolute, spec_sha256=extraction_spec_sha256)
            comparative = replace(
                comparative, spec_sha256=extraction_spec_sha256
            )
            verdict_bracket = _synthetic_verdict_bracket(observations)
            absolute = replace(
                absolute,
                whole_window_calibration_bracket=verdict_bracket,
            )
            comparative = replace(
                comparative,
                whole_window_calibration_bracket=verdict_bracket,
            )
            cell_id = f"cell-{producer_index}-{role}"
            group_id = f"transport-{producer_index}-{role}"
            allowlist = [
                {
                    "condition_family_id": family_id,
                    "condition_family_sha256": family_binding[
                        "condition_family_sha256"
                    ],
                }
            ]
            role_rows.append(
                (role, cell_id, group_id, allowlist, family_binding, absolute, comparative)
            )
        report_cells = [
            _production_report_cell(component)
            for row in role_rows
            for component in (row[-2], row[-1])
        ]
        report = {
            "schema_version": mint1.EXTRACTION_SCHEMA_VERSION,
            "spec_schema_version": mint1.EXTRACTION_SPEC_SCHEMA_VERSION,
            "runs_root": str(evidence_root),
            "manifest_id": None,
            "consumption_semantics_id": MAX_BRACKET_CONSUMPTION_SEMANTICS_ID,
            "consumption_provenance": {},
            "governance": {"d078_gate": "governed synthetic fixture"},
            "cells": report_cells,
            "spec_membership_refusals": [],
            "idle_admission_refusals": [],
            "whole_window_drift_allowances": {
                "gross_energy": dict(base_absolute.whole_window_drift_allowance)
            },
            "all_cells_extractable": True,
        }
        assert validate_d117_mint_consumption_report(report) == []
        report_sha256 = _fixture_artifact_sha256(report)
        role_inputs = {}
        cell_pins = []
        for (
            role,
            cell_id,
            group_id,
            allowlist,
            family_binding,
            absolute,
            comparative,
        ) in role_rows:
            absolute_cell = next(
                row for row in report_cells
                if row["cell_id"] == absolute.calibration_cell_id
            )
            comparative_cell = next(
                row for row in report_cells
                if row["cell_id"] == comparative.calibration_cell_id
            )
            absolute = replace(
                absolute,
                report=report,
                report_sha256=report_sha256,
                cell=absolute_cell,
            )
            comparative = replace(
                comparative,
                report=report,
                report_sha256=report_sha256,
                cell=comparative_cell,
            )
            cell_pins.append(
                {
                    "role": role,
                    "cell_id": cell_id,
                    "transport_group_id": group_id,
                    "condition_family_id": family_binding[
                        "condition_family_id"
                    ],
                    "condition_family_sha256": family_binding[
                        "condition_family_sha256"
                    ],
                    "metric": f"phase_energy_j.{role}",
                    "window_class": "phase",
                    "target_precheck_path": ["phase", role],
                    "allowed_consumer_condition_families": allowlist,
                    "absolute": _v2_component_pin(absolute),
                    "comparative": _v2_component_pin(comparative),
                    "postcollection": _v2_postcollection(
                        absolute,
                        comparative,
                        acceptance_id=acceptance["acceptance_id"],
                        bracket_binding=binding,
                        bracket_binding_sha256=bracket_binding_sha256,
                        extraction_report_sha256=report_sha256,
                    ),
                }
            )
            role_inputs[role] = generalized.V2CellComponents(
                absolute=absolute,
                comparative=comparative,
                allowed_consumer_condition_families=(family_binding,),
            )
            all_cell_ids.append(cell_id)
            all_group_ids.append(group_id)
            all_allowlists.append(
                {
                    "transport_group_id": group_id,
                    "cell_ids": [cell_id],
                    "allowed_consumer_condition_families": allowlist,
                }
            )
        components = [
            component
            for role_input in role_inputs.values()
            for component in (role_input.absolute, role_input.comparative)
        ]
        unique_members = {
            member.bundle_id
            for component in components
            for member in component.members
        }
        runtime_identity_sha256 = components[0].source_regime[
            "stack_identity_sha256"
        ]
        acceptance_sha256 = file_sha256(ANCHOR_V3_R7_ACCEPTANCE_BOUND_PATH)
        producer = {
            "plan": {
                "plan_id": plan_id,
                "sha256": plan_sha256,
                "declared_sha256": declared_sha256,
                "sidecar_sha256": sidecar_sha256,
                "relative_path": f"plans/{plan_id}.json",
                "declared_calibration_scope": "production_window",
                "artifact_calibration_scope": "production_window",
            },
            "evidence_root_id": evidence_root_id,
            "component_artifact": {
                "artifact_id": f"component-artifact-{producer_index}",
                "sha256": "0" * 64,
            },
            "model_runtime_config": {
                "model_artifact_sha256": components[0].source_regime[
                    "stack_identity"
                ]["model_artifact_sha256"],
                "runtime_identity_sha256": runtime_identity_sha256,
                "config_set_sha256": components[
                    0
                ].scientific_config_identity_sha256,
            },
            "extraction_spec": {
                "sha256": extraction_spec_sha256,
                "member_count": len(unique_members),
            },
            "calibration_acceptance": {
                "acceptance_id": acceptance["acceptance_id"],
                "artifact_sha256": acceptance_sha256,
                "derivation_sha256": acceptance["derivation_sha256"],
                "derivation_rule_id": acceptance["schema_version"],
            },
            "cells": cell_pins,
        }
        producers.append(producer)
        inputs[plan_id] = generalized.V2ProducerInputs(
            plan=plan,
            cells=role_inputs,
            evidence_root=evidence_root,
            plan_sha256=plan_sha256,
            plan_declared_sha256=declared_sha256,
            plan_sidecar_sha256=sidecar_sha256,
            calibration_acceptance=acceptance,
            calibration_acceptance_sha256=acceptance_sha256,
            bracket_binding=binding,
            bracket_binding_sha256=bracket_binding_sha256,
            authenticated_pre_observation=observations[0],
            authenticated_post_observation=observations[1],
            calibration_allowance_projection=(
                {
                    **generalized.issued_calibration_allowance_projection(
                        acceptance,
                        pre_exact_bound_lexeme_s="0.020000",
                        post_exact_bound_lexeme_s="0.021000",
                    ),
                    "allowance_rule": generalized.allowance_rule_for(
                        acceptance["acceptance_id"]
                    ),
                }
            ),
        )
    pinset = {
        "schema_version": generalized.PINSET_SCHEMA_VERSION_V2,
        "mint_tool_version": generalized.V2_MINT_TOOL_VERSION,
        "producer_plans": producers,
        "aggregate": {
            "artifact_id": "synthetic-d117-four-cell-floor",
            "plan_set_id": "synthetic-d117-plan-set",
            "producer_set_sha256": "0" * 64,
            "calibration_scope": "production_window",
            "source_class": "prospective",
            "cell_composition_rule": generalized.V2_CELL_COMPOSITION_RULE,
            "consumer_floor_rule": generalized.V2_CONSUMER_FLOOR_RULE,
            "component_artifacts": [
                {
                    "plan_id": producer["plan"]["plan_id"],
                    "artifact_id": producer["component_artifact"][
                        "artifact_id"
                    ],
                    "sha256": "0" * 64,
                    "producer_pin_sha256": "0" * 64,
                }
                for producer in producers
            ],
            "cell_ids": all_cell_ids,
            "transport_allowlists": all_allowlists,
        },
    }
    ledger_snapshot = SimpleNamespace(
        valid=True,
        ledger_schema="joulewise.calibration_observation_ledger.v1",
        receipts=tuple(ledger_receipts),
        observations=tuple(ledger_observations),
        bracket_session_by_id=ledger_sessions,
        head_sequence=len(ledger_receipts),
        head_digest=ledger_receipts[-1]["receipt_digest"],
    )
    for producer in producers:
        for cell in producer["cells"]:
            cell["postcollection"]["terminal_ledger_head_sha256"] = (
                ledger_snapshot.head_digest
            )
    return pinset, inputs, ledger_snapshot


# Independent golden constants. They are regenerated only by an explicit
# fixture-review step, never by the mint implementation under test.
SYNTHETIC_COMPONENT_SHA256S = (
    "dae1d43209662a471c1ff1d283f151c4296da58a6456177a9543e6b6061391e7",
    "c12749ccf1691860c5635c08de5cafce9edf57f1f81604bead7951bc80925b9c",
)
# The synthetic producer plans explicitly embed the retained R7 acceptance
# (identity and both digests); E1 §3.6 keeps this fixture oracle on R7. Re-derived
# once for the r7 generation d079_calibration_acceptance_v2_n17_r7
# (file SHA-256 9c3a29f6...) with the independent fixture oracle
# `_fixture_canonical_sha256`, never with the mint code under test. They were
# re-derived the same way at the r6 issuance before it (file SHA-256
# 0227bca3...). The acceptance-independent component and CLI component pins
# were rechecked and remain unchanged at both issuances. Pins also move with a reviewed
# component-contract change: first instance 2026-09-05, PR #292 v2
# planning-sizing metadata object (ruling 50). SYNTHETIC_COMPONENT_SHA256S
# and CLI_COMPONENT_SHA256S move for that object alone;
# SYNTHETIC_PRODUCER_PIN_SHA256S and SYNTHETIC_PRODUCER_SET_SHA256 move
# because they embed those component hashes. The r6 acceptance fields stay
# byte-identical. Artifact pins use `_fixture_artifact_sha256`; producer and
# producer-set pins use `_fixture_canonical_sha256`. The default-only golden
# shares SYNTHETIC_COMPONENT_SHA256S; the phase-0 floor pin below changes
# for the same object and its embedded producer-set hash. Per-constant byte
# diffs are recorded in 51-fb-v2-ci-fix-3-report.md.
SYNTHETIC_PRODUCER_PIN_SHA256S = (
    "0873dfbaba8562065ca2156418167b9e3fac8dd93086cb1398e907326686cbc4",
    "a92cf81e56e5a5ea082b5ee9b449d8c6a7124207e1cd4ff35a64620e94e53ed1",
)
SYNTHETIC_PRODUCER_SET_SHA256 = (
    "bdee676282a1fc7e0dee99a412fb22cfa4a30722f5de84923831c6ccf6b012a0"
)
CLI_COMPONENT_SHA256S = (
    "5d0b4bafbb106b3a2f577f642f9fdee7b426e20fdbbf8aeaa6f1b126806fdc03",
    "7cfc66aeb206ef58db79af3a11021505c7cbc91c19c99e9fee5d2aa1d2cf671f",
)


def _repair_v2_pinset_self_hashes(pinset: dict) -> None:
    """Repair only pinset self-hashes with an independent JSON oracle."""

    for producer, entry in zip(
        pinset["producer_plans"],
        pinset["aggregate"]["component_artifacts"],
    ):
        entry["producer_pin_sha256"] = _fixture_canonical_sha256(producer)
    pinset["aggregate"]["producer_set_sha256"] = _fixture_canonical_sha256(
        pinset["producer_plans"]
    )


def freeze_synthetic_v2_pinset(
    root: Path,
) -> tuple[
    Path,
    str,
    dict[str, generalized.V2ProducerInputs],
    SimpleNamespace,
]:
    pinset, inputs, ledger_snapshot = synthetic_v2_fixture()
    for producer, entry, component_sha256, producer_sha256 in zip(
        pinset["producer_plans"],
        pinset["aggregate"]["component_artifacts"],
        SYNTHETIC_COMPONENT_SHA256S,
        SYNTHETIC_PRODUCER_PIN_SHA256S,
    ):
        producer["component_artifact"]["sha256"] = component_sha256
        entry["sha256"] = component_sha256
        entry["producer_pin_sha256"] = producer_sha256
    pinset["aggregate"]["producer_set_sha256"] = (
        SYNTHETIC_PRODUCER_SET_SHA256
    )
    path, digest = write_pinset(root, pinset)
    return path, digest, inputs, ledger_snapshot


def _mixed_calibration_basis(
    inputs: generalized.V2ProducerInputs,
) -> dict:
    acceptance = inputs.calibration_acceptance
    return {
        "calibration_scope": "production_window",
        "acceptance_selection": "issued_d116_artifact_only",
        "issued_acceptance": {
            "acceptance_id": acceptance["acceptance_id"],
            "path": "authenticated-issued-acceptance.json",
            "artifact_sha256": inputs.calibration_acceptance_sha256,
            "derivation_sha256": acceptance["derivation_sha256"],
            "schema_version": acceptance["schema_version"],
        },
        "allowance_rule": generalized.allowance_rule_for(acceptance["acceptance_id"]),
        "allowance_embedding_count": 1,
        "component_composition": "componentwise_max_never_sum.v1",
    }


def _mixed_common_mode_session() -> SimpleNamespace:
    acceptance = load_calibration_acceptance_bound()
    assert acceptance is not None
    bracket_screen_s = generalized.bracket_screen_s_for(
        acceptance["acceptance_id"]
    )
    assert bracket_screen_s is not None
    endpoint_max_b_fiducial_s = 0.021
    calibration_drift_allowance_s = float(bracket_screen_s)
    operative_b_fiducial_s = (
        endpoint_max_b_fiducial_s + calibration_drift_allowance_s
    )
    bracket = {
        "status": "passed",
        "endpoint_max_b_fiducial_s": endpoint_max_b_fiducial_s,
        "calibration_drift_allowance_s": calibration_drift_allowance_s,
        "b_fiducial_s": operative_b_fiducial_s,
        "operative_b_fiducial_s": operative_b_fiducial_s,
        "acceptance": {
            "allowance": {
                "rule": "max(observed_drift_s,bracket_screen_s)",
                "value_s": bracket_screen_s,
                "embedding_count": 1,
                "embedded_in": "b_fiducial_s",
            }
        },
    }
    return SimpleNamespace(
        ready=True,
        refusal_reasons=(),
        calibration_bracket=bracket,
        operative_fiducial_bound_s=operative_b_fiducial_s,
    )


@contextmanager
def _mixed_common_mode_seams(
    producer_inputs: dict[str, generalized.V2ProducerInputs],
):
    """Supply deterministic authenticated raw inputs to the real FCM core."""

    delta_by_members: dict[tuple[str, ...], float] = {}
    for inputs in producer_inputs.values():
        for cell in inputs.cells.values():
            component = cell.comparative
            if component.spec_cell.get("estimator") != (
                detection_floor.COMMON_MODE_ESTIMATOR_ID
            ):
                continue
            blocks, deltas = mint1._comparative_blocks(component)
            for block, delta in zip(blocks, deltas, strict=True):
                key = tuple(row["bundle_id"] for row in block["members"])
                previous = delta_by_members.setdefault(key, delta)
                if previous != delta:
                    raise AssertionError("mixed fixture reused a block with a new delta")

    def block_input(members, **_kwargs):
        key = tuple(member.bundle_id for member in members)
        delta = delta_by_members[key]
        return generalized.mint_estimator.floor_extraction._CommonModeBlockInputs(
            onset_values_j=(delta - 0.02, delta, delta + 0.03),
            offset_values_j=(delta - 0.01, delta, delta + 0.015),
            zero_point_contrast_j=delta,
            bundle_residual_half_widths_j=(0.001, 0.001, 0.001, 0.001),
            member_window_bounds_s=((-1.0, 1.0),) * 4,
            member_envelope_integral_sum_j=max(1.0, abs(delta) + 0.03),
        )

    with (
        mock.patch.object(
            generalized.mint_estimator,
            "_assert_common_mode_contract",
            return_value=None,
        ),
        mock.patch.object(
            generalized.mint_estimator,
            "_authenticated_common_mode_session",
            return_value=_mixed_common_mode_session(),
        ),
        mock.patch.object(
            generalized.mint_estimator.floor_extraction,
            "_common_mode_block_inputs_from_evidence",
            side_effect=block_input,
        ),
    ):
        yield


def freeze_mixed_estimator_v2_pinset(
    root: Path,
    *,
    install_binding_evidence: bool = False,
    source_stack_identity: dict | None = None,
) -> tuple[
    Path,
    str,
    dict[str, generalized.V2ProducerInputs],
    SimpleNamespace,
]:
    """Freeze two default and two registered cells under shared reports."""

    pinset, source_inputs, ledger_snapshot = synthetic_v2_fixture()
    mixed_inputs: dict[str, generalized.V2ProducerInputs] = {}
    for producer in pinset["producer_plans"]:
        plan_id = producer["plan"]["plan_id"]
        source = source_inputs[plan_id]
        preliminary_cells = dict(source.cells)
        if source_stack_identity is not None:
            stack_sha256 = canonical_domain_sha256(
                STACK_IDENTITY_DOMAIN, source_stack_identity
            )
            producer["model_runtime_config"].update(
                {
                    "model_artifact_sha256": source_stack_identity[
                        "model_artifact_sha256"
                    ],
                    "runtime_identity_sha256": stack_sha256,
                }
            )
            preliminary_cells = {
                role: replace(
                    cell,
                    absolute=replace(
                        cell.absolute,
                        source_regime={
                            **copy.deepcopy(cell.absolute.source_regime),
                            "stack_identity": copy.deepcopy(source_stack_identity),
                            "stack_identity_sha256": stack_sha256,
                        },
                    ),
                    comparative=replace(
                        cell.comparative,
                        source_regime={
                            **copy.deepcopy(cell.comparative.source_regime),
                            "stack_identity": copy.deepcopy(source_stack_identity),
                            "stack_identity_sha256": stack_sha256,
                        },
                    ),
                )
                for role, cell in preliminary_cells.items()
            }
        decode = preliminary_cells["decode"]
        registered_spec_cell = copy.deepcopy(decode.comparative.spec_cell)
        registered_spec_cell.update(
            {
                "estimator": detection_floor.COMMON_MODE_ESTIMATOR_ID,
                "estimator_registration": (
                    detection_floor.two_shared_edge_common_mode_registration()
                ),
                "calibration_basis": _mixed_calibration_basis(source),
            }
        )
        preliminary_cells["decode"] = replace(
            decode,
            comparative=replace(
                decode.comparative,
                spec_cell=registered_spec_cell,
            ),
        )
        full_spec = {
            "schema_version": mint1.EXTRACTION_SPEC_SCHEMA_VERSION,
            "cells": [
                copy.deepcopy(component.spec_cell)
                for role in ("decode", "prefill")
                for component in (
                    preliminary_cells[role].absolute,
                    preliminary_cells[role].comparative,
                )
            ],
        }
        shared_spec_sha256 = producer["extraction_spec"]["sha256"]
        preliminary_cells = {
            role: replace(
                cell,
                absolute=replace(
                    cell.absolute,
                    spec=full_spec,
                    spec_sha256=shared_spec_sha256,
                ),
                comparative=replace(
                    cell.comparative,
                    spec=full_spec,
                    spec_sha256=shared_spec_sha256,
                ),
            )
            for role, cell in preliminary_cells.items()
        }
        preliminary_inputs = replace(source, cells=preliminary_cells)
        mixed_inputs[plan_id] = preliminary_inputs

    common_estimates: dict[tuple[str, str], object] = {}
    with _mixed_common_mode_seams(mixed_inputs):
        for producer in pinset["producer_plans"]:
            plan_id = producer["plan"]["plan_id"]
            inputs = mixed_inputs[plan_id]
            component = inputs.cells["decode"].comparative
            result = generalized.mint_estimator.recompute_comparative_estimate(
                core=generalized._fresh_original_core(),
                comparative_component=component,
                runs_root=inputs.evidence_root,
                calibration_acceptance=inputs.calibration_acceptance,
                calibration_acceptance_sha256=(
                    inputs.calibration_acceptance_sha256
                ),
                calibration_allowance_projection=(
                    inputs.calibration_allowance_projection or {}
                ),
                declared_calibration_scope="production_window",
                calibration_ledger_snapshot=ledger_snapshot,
                calibration_bracket_binding=inputs.bracket_binding,
            )
            common_estimates[(plan_id, "decode")] = result.estimate

    for producer in pinset["producer_plans"]:
        plan_id = producer["plan"]["plan_id"]
        inputs = mixed_inputs[plan_id]
        report_cells = []
        for role in ("decode", "prefill"):
            cell = inputs.cells[role]
            report_cells.append(_production_report_cell(cell.absolute))
            report_cells.append(
                _production_report_cell(
                    cell.comparative,
                    estimate=common_estimates.get((plan_id, role)),
                )
            )
        report = copy.deepcopy(inputs.cells["decode"].absolute.report)
        report["cells"] = report_cells
        self_profile_errors = validate_d117_mint_consumption_report(report)
        if self_profile_errors:
            raise AssertionError(self_profile_errors)
        report_sha256 = _fixture_artifact_sha256(report)
        report_cell_by_id = {row["cell_id"]: row for row in report_cells}
        final_cells = {}
        for role in ("decode", "prefill"):
            cell = inputs.cells[role]
            absolute = replace(
                cell.absolute,
                report=report,
                report_sha256=report_sha256,
                cell=report_cell_by_id[cell.absolute.calibration_cell_id],
            )
            comparative = replace(
                cell.comparative,
                report=report,
                report_sha256=report_sha256,
                cell=report_cell_by_id[cell.comparative.calibration_cell_id],
            )
            final_cells[role] = replace(
                cell,
                absolute=absolute,
                comparative=comparative,
            )
            cell_pin = next(
                row for row in producer["cells"] if row["role"] == role
            )
            cell_pin["absolute"] = _v2_component_pin(absolute)
            cell_pin["comparative"] = _v2_component_pin(comparative)
            cell_pin["postcollection"] = _v2_postcollection(
                absolute,
                comparative,
                acceptance_id=inputs.calibration_acceptance["acceptance_id"],
                bracket_binding=inputs.bracket_binding,
                bracket_binding_sha256=inputs.bracket_binding_sha256,
                extraction_report_sha256=report_sha256,
            )
            cell_pin["postcollection"]["terminal_ledger_head_sha256"] = (
                ledger_snapshot.head_digest
            )
        mixed_inputs[plan_id] = replace(inputs, cells=final_cells)
        producer["extraction_spec"]["member_count"] = len(
            {
                member.bundle_id
                for cell in final_cells.values()
                for component in (cell.absolute, cell.comparative)
                for member in component.members
            }
        )

    if install_binding_evidence:
        for producer in pinset["producer_plans"]:
            plan_id = producer["plan"]["plan_id"]
            inputs = mixed_inputs[plan_id]
            plan_path = root / producer["plan"]["relative_path"]
            plan_path.parent.mkdir(exist_ok=True)
            plan_path.write_text(
                json.dumps(inputs.plan, sort_keys=True), encoding="utf-8"
            )
            plan_sha256 = file_sha256(plan_path)
            producer["plan"]["sha256"] = plan_sha256
            producer["plan"]["declared_sha256"] = plan_sha256
            evidence_root = root / producer["evidence_root_id"]
            evidence_root.mkdir()
            campaign_path = evidence_root / "campaign_log.jsonl"
            campaign_path.write_text(
                json.dumps({"synthetic": True}) + "\n", encoding="utf-8"
            )
            campaign_sha256 = file_sha256(campaign_path)

            member_inputs = {}
            for cell in inputs.cells.values():
                for component in (cell.absolute, cell.comparative):
                    divisor = 1 if component.kind == "absolute" else 4
                    for index, member in enumerate(component.members):
                        width_index = index // divisor
                        half_width = component.widths_j[width_index]
                        if component.kind == "comparative":
                            half_width /= 2.0
                        observed = (member.metric_value_j, half_width)
                        previous = member_inputs.setdefault(member.bundle_id, observed)
                        if previous != observed:
                            raise AssertionError(
                                "mixed binding fixture reused inconsistent member bytes"
                            )
            installed = {}
            for bundle_id, (metric_value, half_width) in member_inputs.items():
                bundle_sha256, config_sha256 = _write_bundle(
                    evidence_root,
                    bundle_id=bundle_id,
                    metric_value_j=metric_value,
                    half_width_j=half_width,
                    plan_sha256=producer["plan"]["sha256"],
                )
                summary_path = evidence_root / bundle_id / "summary_metrics.json"
                summary = load_json(summary_path)
                summary["phase_energy_j"]["prefill"] = metric_value
                summary["energy_anchor_shift_envelopes"][
                    "/phase_energy_j/prefill"
                ] = copy.deepcopy(
                    summary["energy_anchor_shift_envelopes"][
                        "/phase_energy_j/decode"
                    ]
                )
                summary_path.write_text(
                    json.dumps(summary, sort_keys=True), encoding="utf-8"
                )
                installed[bundle_id] = (
                    complete_bundle_sha256(evidence_root / bundle_id),
                    config_sha256,
                )

            repaired_cells = {}
            for role, cell in inputs.cells.items():
                repaired_components = {}
                for component_name in ("absolute", "comparative"):
                    component = getattr(cell, component_name)
                    members = tuple(
                        replace(
                            member,
                            bundle_sha256=installed[member.bundle_id][0],
                            config_sha256=installed[member.bundle_id][1],
                        )
                        for member in component.members
                    )
                    report_cell = copy.deepcopy(component.cell)
                    for row in report_cell["members"]:
                        row["bundle_sha256"], row["config_sha256"] = installed[
                            row["bundle_id"]
                        ]
                    bracket = copy.deepcopy(component.whole_window_calibration_bracket)
                    for endpoint in bracket.values():
                        endpoint["bracket_runs_root"] = str(evidence_root.absolute())
                        endpoint["bracket_plan_sha256"] = plan_sha256
                    order_manifest = copy.deepcopy(component.order_manifest)
                    order_manifest["calibration_plan_sha256"] = plan_sha256
                    repaired_components[component_name] = replace(
                        component,
                        campaign_log_sha256=campaign_sha256,
                        cell=report_cell,
                        members=members,
                        order_manifest=order_manifest,
                        order_manifest_sha256=_fixture_artifact_sha256(
                            order_manifest
                        ),
                        whole_window_calibration_bracket=bracket,
                    )
                repaired_cells[role] = replace(cell, **repaired_components)

            report = copy.deepcopy(inputs.cells["decode"].absolute.report)
            report["runs_root"] = str(evidence_root)
            report["cells"] = [
                copy.deepcopy(getattr(repaired_cells[role], component_name).cell)
                for role in ("decode", "prefill")
                for component_name in ("absolute", "comparative")
            ]
            report_sha256 = _fixture_artifact_sha256(report)
            repaired_cells = {
                role: replace(
                    cell,
                    absolute=replace(
                        cell.absolute,
                        report=report,
                        report_sha256=report_sha256,
                    ),
                    comparative=replace(
                        cell.comparative,
                        report=report,
                        report_sha256=report_sha256,
                    ),
                )
                for role, cell in repaired_cells.items()
            }
            binding = copy.deepcopy(inputs.bracket_binding)
            binding["runs_root"] = str(evidence_root.absolute())
            binding["plan_sha256"] = plan_sha256
            binding["binding_digest"] = _fixture_canonical_sha256(
                {key: value for key, value in binding.items() if key != "binding_digest"}
            )
            binding_sha256 = _fixture_artifact_sha256(binding)
            observations = []
            for observation in (
                inputs.authenticated_pre_observation,
                inputs.authenticated_post_observation,
            ):
                values = vars(observation).copy()
                values["bracket_runs_root"] = str(evidence_root.absolute())
                values["bracket_plan_sha256"] = plan_sha256
                observations.append(SimpleNamespace(**values))
            mixed_inputs[plan_id] = replace(
                inputs,
                cells=repaired_cells,
                evidence_root=evidence_root,
                plan_sha256=plan_sha256,
                plan_declared_sha256=plan_sha256,
                bracket_binding=binding,
                bracket_binding_sha256=binding_sha256,
                authenticated_pre_observation=observations[0],
                authenticated_post_observation=observations[1],
            )
            for cell_pin in producer["cells"]:
                role = cell_pin["role"]
                cell = repaired_cells[role]
                cell_pin["absolute"] = _v2_component_pin(cell.absolute)
                cell_pin["comparative"] = _v2_component_pin(cell.comparative)
                terminal_head = cell_pin["postcollection"][
                    "terminal_ledger_head_sha256"
                ]
                cell_pin["postcollection"] = _v2_postcollection(
                    cell.absolute,
                    cell.comparative,
                    acceptance_id=inputs.calibration_acceptance["acceptance_id"],
                    bracket_binding=binding,
                    bracket_binding_sha256=binding_sha256,
                    extraction_report_sha256=report_sha256,
                )
                cell_pin["postcollection"][
                    "terminal_ledger_head_sha256"
                ] = terminal_head
    _repair_v2_pinset_self_hashes(pinset)
    provisional_path, provisional_digest = write_pinset(root, pinset)
    loaded = generalized.load_pinset(provisional_path, provisional_digest)
    assert isinstance(loaded, generalized.V2Pinset)
    with _mixed_common_mode_seams(mixed_inputs):
        _artifact, components = generalized._build_v2_artifacts(
            pinset=loaded,
            pinset_path=provisional_path,
            pinset_sha256=provisional_digest,
            producer_inputs=mixed_inputs,
            calibration_ledger_snapshot=ledger_snapshot,
            project_commit="0" * 40,
            project_tree_state="clean",
        )
    for producer, aggregate, component in zip(
        pinset["producer_plans"],
        pinset["aggregate"]["component_artifacts"],
        components,
    ):
        component_sha256 = generalized._artifact_sha256(component)
        producer["component_artifact"]["sha256"] = component_sha256
        aggregate["sha256"] = component_sha256
    _repair_v2_pinset_self_hashes(pinset)
    final_path, final_digest = write_pinset(root, pinset)
    return final_path, final_digest, mixed_inputs, ledger_snapshot


def _reattach_producer_report(
    pinset: dict,
    producer_inputs: dict[str, generalized.V2ProducerInputs],
    producer_index: int,
    report: dict,
) -> None:
    """Repair report/U10 caches without changing authenticated members."""

    producer = pinset["producer_plans"][producer_index]
    plan_id = producer["plan"]["plan_id"]
    inputs = producer_inputs[plan_id]
    report_sha256 = _fixture_artifact_sha256(report)
    report_cells = {row["cell_id"]: row for row in report["cells"]}
    repaired_cells = {}
    for role, cell in inputs.cells.items():
        absolute = replace(
            cell.absolute,
            report=report,
            report_sha256=report_sha256,
            cell=report_cells[cell.absolute.calibration_cell_id],
        )
        comparative = replace(
            cell.comparative,
            report=report,
            report_sha256=report_sha256,
            cell=report_cells[cell.comparative.calibration_cell_id],
        )
        repaired_cells[role] = replace(
            cell,
            absolute=absolute,
            comparative=comparative,
        )
        cell_pin = next(
            row for row in producer["cells"] if row["role"] == role
        )
        terminal_head_sha256 = cell_pin["postcollection"][
            "terminal_ledger_head_sha256"
        ]
        cell_pin["postcollection"] = _v2_postcollection(
            absolute,
            comparative,
            acceptance_id=inputs.calibration_acceptance["acceptance_id"],
            bracket_binding=inputs.bracket_binding,
            bracket_binding_sha256=inputs.bracket_binding_sha256,
            extraction_report_sha256=report_sha256,
        )
        cell_pin["postcollection"]["terminal_ledger_head_sha256"] = (
            terminal_head_sha256
        )
    producer_inputs[plan_id] = replace(inputs, cells=repaired_cells)
    _repair_v2_pinset_self_hashes(pinset)


def install_v2_cli_fixture(root: Path):
    """Install file-backed v2 inputs and a narrow v1-core test adapter."""

    pinset, source_inputs, _source_snapshot = synthetic_v2_fixture()
    acceptance = next(iter(source_inputs.values())).calibration_acceptance
    acceptance_path = root / "acceptance.json"
    acceptance_path.write_text(
        json.dumps(acceptance, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    acceptance_sha256 = file_sha256(acceptance_path)
    ledger_path = root / "ledger.jsonl"
    ledger_path.write_text("{}\n", encoding="utf-8")
    head_path = root / "ledger.head.json"
    head_path.write_text("{}\n", encoding="utf-8")

    component_by_source = {}
    manifest_producers = []
    ledger_receipts = []
    ledger_observations = []
    ledger_sessions = {}
    for producer_index, producer in enumerate(pinset["producer_plans"]):
        plan_id = producer["plan"]["plan_id"]
        source = source_inputs[plan_id]
        plan_path = root / f"{plan_id}.json"
        plan_path.write_text(
            json.dumps(source.plan, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        plan_sha256 = file_sha256(plan_path)
        sidecar_path = root / f"{plan_id}.sha256"
        sidecar_path.write_text(
            f"{plan_sha256}  {plan_path.name}\n",
            encoding="utf-8",
        )
        producer["plan"].update(
            {
                "sha256": plan_sha256,
                "declared_sha256": plan_sha256,
                "sidecar_sha256": file_sha256(sidecar_path),
            }
        )
        producer["calibration_acceptance"]["artifact_sha256"] = (
            acceptance_sha256
        )

        evidence_root = root / f"{plan_id}-root"
        evidence_root.mkdir()
        campaign_path = evidence_root / "campaign_log.jsonl"
        campaign_path.write_text("{}\n", encoding="utf-8")
        campaign_sha256 = file_sha256(campaign_path)
        bundle_ids = {
            bundle_id
            for cell in source.cells.values()
            for component in (cell.absolute, cell.comparative)
            for bundle_id in generalized._v2_spec_member_ids(component.spec)
        }
        for bundle_id in bundle_ids:
            bundle = evidence_root / bundle_id
            bundle.mkdir(exist_ok=True)
            for name in ("config.json", "metadata.json", "summary_metrics.json"):
                (bundle / name).write_text("{}\n", encoding="utf-8")
        binding, receipts, observations, session = _synthetic_bracket_evidence(
            producer_index,
            plan_id=plan_id,
            plan_sha256=plan_sha256,
            evidence_root_id=producer["evidence_root_id"],
            runs_root=evidence_root,
            sequence_start=1 + 3 * producer_index,
        )
        ledger_receipts.extend(receipts)
        ledger_observations.extend(observations)
        ledger_sessions[session.session_id] = session
        binding_path = root / f"{plan_id}.binding.json"
        binding_path.write_text(
            json.dumps(binding, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        binding_sha256 = file_sha256(binding_path)

        role_inputs = {}
        manifest_cells = []
        for cell_pin in producer["cells"]:
            role = cell_pin["role"]
            source_cell = source.cells[role]
            components = {}
            component_paths = {}
            for component_name, source_component in (
                ("absolute", source_cell.absolute),
                ("comparative", source_cell.comparative),
            ):
                label = f"{plan_id}-{role}-{component_name}"
                report_path = root / f"{label}-report.json"
                report_path.write_text(
                    json.dumps(
                        source_component.report,
                        indent=2,
                        sort_keys=True,
                    )
                    + "\n",
                    encoding="utf-8",
                )
                spec_path = root / f"{label}-spec.json"
                spec_path.write_text(
                    json.dumps(
                        source_component.spec,
                        indent=2,
                        sort_keys=True,
                    )
                    + "\n",
                    encoding="utf-8",
                )
                order = {
                    **source_component.order_manifest,
                    "calibration_plan_sha256": plan_sha256,
                }
                order_path = root / f"{label}-order.json"
                order_path.write_text(
                    json.dumps(order, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                component = replace(
                    source_component,
                    report_sha256=file_sha256(report_path),
                    spec_sha256=file_sha256(spec_path),
                    order_manifest=order,
                    order_manifest_sha256=file_sha256(order_path),
                    campaign_log_sha256=campaign_sha256,
                    whole_window_calibration_bracket=(
                        _synthetic_verdict_bracket(observations)
                    ),
                )
                components[component_name] = component
                component_paths[component_name] = {
                    "evidence_root": str(evidence_root),
                    "report": str(report_path),
                    "spec": str(spec_path),
                    "order_manifest": str(order_path),
                }
                component_by_source[
                    (
                        component.calibration_cell_id,
                        str(evidence_root.resolve()),
                    )
                ] = component
                cell_pin[component_name] = _v2_component_pin(component)
            cell_pin["postcollection"] = _v2_postcollection(
                components["absolute"],
                components["comparative"],
                acceptance_id=source.calibration_acceptance["acceptance_id"],
                bracket_binding=binding,
                bracket_binding_sha256=binding_sha256,
                extraction_report_sha256=components[
                    "absolute"
                ].report_sha256,
            )
            role_inputs[role] = generalized.V2CellComponents(
                absolute=components["absolute"],
                comparative=components["comparative"],
                allowed_consumer_condition_families=(
                    source_cell.allowed_consumer_condition_families
                ),
            )
            manifest_cells.append(
                {
                    "role": role,
                    **component_paths,
                    "allowed_consumer_condition_families": list(
                        source_cell.allowed_consumer_condition_families
                    ),
                }
            )
        components = [
            component
            for role_input in role_inputs.values()
            for component in (role_input.absolute, role_input.comparative)
        ]
        producer["extraction_spec"].update(
            {
                "sha256": components[0].spec_sha256,
                "member_count": len(
                    {
                        member_row.bundle_id
                        for component in components
                        for member_row in component.members
                    }
                ),
            }
        )
        manifest_producers.append(
            {
                "plan_id": plan_id,
                "calibration_plan": str(plan_path),
                "calibration_plan_sidecar": str(sidecar_path),
                "bracket_binding": str(binding_path),
                "cells": manifest_cells,
            }
        )

    ledger_snapshot = SimpleNamespace(
        valid=True,
        ledger_schema="joulewise.calibration_observation_ledger.v1",
        receipts=tuple(ledger_receipts),
        observations=tuple(ledger_observations),
        bracket_session_by_id=ledger_sessions,
        head_sequence=len(ledger_receipts),
        head_digest=ledger_receipts[-1]["receipt_digest"],
    )
    for producer in pinset["producer_plans"]:
        for cell in producer["cells"]:
            cell["postcollection"]["terminal_ledger_head_sha256"] = (
                ledger_snapshot.head_digest
            )
    manifest_path = root / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "joulewise.floor_mint_inputs.v2",
                "calibration_acceptance": str(acceptance_path),
                "calibration_ledger": str(ledger_path),
                "calibration_ledger_head_pin": str(head_path),
                "producer_plans": manifest_producers,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    original_core_loader = generalized._fresh_original_core

    def load_test_core():
        core = original_core_loader()

        def load_acceptance(path):
            if Path(path).read_bytes() != acceptance_path.read_bytes():
                return None
            return acceptance

        def authenticate(paths, **kwargs):
            source_key = (
                paths.calibration_cell_id,
                str(paths.evidence_root.resolve()),
            )
            expected = component_by_source.get(source_key)
            if expected is None:
                raise core.MintError("unexpected component cell/evidence root")
            for path, expected_sha256 in (
                (paths.report_path, expected.report_sha256),
                (paths.spec_path, expected.spec_sha256),
                (paths.order_manifest_path, expected.order_manifest_sha256),
            ):
                if file_sha256(path) != expected_sha256:
                    raise core.MintError("component artifact bytes mismatch")
            if kwargs.get("expected_basis_sha256") != (
                expected.whole_window_evaluation_basis_sha256
            ):
                raise core.MintError("component basis dispatch mismatch")
            if kwargs.get("expected_consumption_semantics_id") != (
                expected.consumption_semantics_id
            ):
                raise core.MintError("component semantics dispatch mismatch")
            if kwargs.get("calibration_ledger_snapshot") is not ledger_snapshot:
                raise core.MintError("component ledger snapshot identity mismatch")
            return expected

        core.load_calibration_acceptance_bound = load_acceptance
        core.load_calibration_ledger_snapshot = lambda **_kwargs: ledger_snapshot
        core._authenticate_component = authenticate
        core.bind_floor_artifact_evidence = lambda *_args, **_kwargs: {}
        return core

    for producer, entry, component_sha256 in zip(
        pinset["producer_plans"],
        pinset["aggregate"]["component_artifacts"],
        CLI_COMPONENT_SHA256S,
    ):
        producer["component_artifact"]["sha256"] = component_sha256
        entry["sha256"] = component_sha256
    _repair_v2_pinset_self_hashes(pinset)
    pinset_path, pinset_sha256 = write_pinset(root, pinset)
    return pinset_path, pinset_sha256, manifest_path, load_test_core


class PinsetTests(unittest.TestCase):
    def test_mint1_pinset_is_exactly_the_original_hard_pin_set(self) -> None:
        pinset = generalized.load_pinset(
            MINT1_PINSET, file_sha256(MINT1_PINSET)
        )
        self.assertEqual(pinset.plan.sha256, mint1.PLAN_SHA256)
        self.assertEqual(pinset.artifact.cell_id, mint1.CELL_ID)
        self.assertEqual(
            pinset.absolute.evaluation_basis_sha256,
            mint1.A10_EVALUATION_BASIS_SHA256,
        )
        self.assertEqual(
            pinset.comparative.evaluation_basis_sha256,
            mint1.WINDOW_C_EVALUATION_BASIS_SHA256,
        )
        self.assertEqual(
            pinset.cell.operative_floor_six_decimal,
            mint1.EXPECTED_OPERATIVE_FLOOR_TEXT,
        )

    def test_pinset_digest_mismatch_refuses(self) -> None:
        with self.assertRaisesRegex(generalized.MintError, "sha256 mismatch"):
            generalized.load_pinset(MINT1_PINSET, "0" * 64)

    def test_pinset_missing_or_extra_fields_refuse(self) -> None:
        source = load_json(MINT1_PINSET)
        cases = {}
        missing = copy.deepcopy(source)
        del missing["cell"]["operative_floor_six_decimal"]
        cases["missing"] = missing
        extra = copy.deepcopy(source)
        extra["absolute"]["derive_floor_from_report"] = True
        cases["extra"] = extra
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, value in cases.items():
                with self.subTest(label=label):
                    path, digest = write_pinset(root, value)
                    with self.assertRaisesRegex(
                        generalized.MintError, "schema mismatch"
                    ):
                        generalized.load_pinset(path, digest)

    def test_operative_floor_pin_requires_six_decimal_string(self) -> None:
        value = load_json(MINT1_PINSET)
        value["cell"]["operative_floor_six_decimal"] = 7.377086
        with tempfile.TemporaryDirectory() as tmp:
            path, digest = write_pinset(Path(tmp), value)
            with self.assertRaisesRegex(
                generalized.MintError, "six-decimal literal"
            ):
                generalized.load_pinset(path, digest)

    def test_pinset_cannot_weaken_fixed_decode_contract(self) -> None:
        source = load_json(MINT1_PINSET)
        cases = {
            "metric": ("metric", "phase_energy_j.prefill"),
            "source_class": ("source_class", "retrospective"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, (field, replacement) in cases.items():
                with self.subTest(label=label):
                    value = copy.deepcopy(source)
                    if field == "metric":
                        value["cell"]["metric"] = replacement
                    elif field == "source_class":
                        value["artifact"]["source_class"] = replacement
                    path, digest = write_pinset(root, value)
                    with self.assertRaisesRegex(
                        generalized.MintError, "must equal"
                    ):
                        generalized.load_pinset(path, digest)


class V2PinsetAndMintTests(unittest.TestCase):
    def test_v2_postcollection_uses_the_declared_n19_acceptance_policy(
        self,
    ) -> None:
        pinset, inputs, _snapshot = synthetic_v2_fixture()
        producer = pinset["producer_plans"][0]
        acceptance = load_calibration_acceptance_bound(
            PREDECESSOR_ACCEPTANCE_BOUND_PATH
        )
        self.assertIsNotNone(acceptance)
        producer["calibration_acceptance"]["acceptance_id"] = acceptance[
            "acceptance_id"
        ]
        source = inputs[producer["plan"]["plan_id"]]
        cell = source.cells[producer["cells"][0]["role"]]
        postcollection = _v2_postcollection(
            cell.absolute,
            cell.comparative,
            bracket_binding=source.bracket_binding,
            bracket_binding_sha256=source.bracket_binding_sha256,
            extraction_report_sha256=cell.absolute.report_sha256,
            acceptance_id=producer["calibration_acceptance"]["acceptance_id"],
        )

        acceptance_id = producer["calibration_acceptance"]["acceptance_id"]
        self.assertEqual(
            postcollection["allowance_rule"],
            generalized.allowance_rule_for(acceptance_id),
        )
        self.assertEqual(
            postcollection["bracket_screen_s"],
            generalized.bracket_screen_s_for(acceptance_id),
        )
        self.assertEqual(
            postcollection["applied_allowance_s"],
            postcollection["bracket_screen_s"],
        )

    def test_authentication_session_report_parser_refuses_strict_attacks(
        self,
    ) -> None:
        attacks = (
            ("duplicate", b'{"nested":{"x":1,"x":2}}', "duplicate JSON key"),
            (
                "overflow",
                b'{"nested":{"x":1e999}}',
                "non-finite JSON number '1e999'",
            ),
            (
                "nested-reserved",
                b'{"nested":[{"estimator_registration":{}}]}',
                "forbidden key 'estimator_registration'",
            ),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, raw, message in attacks:
                with self.subTest(label=label):
                    path = root / f"report-{label}.json"
                    path.write_bytes(raw)
                    with V2AuthenticationReadSession() as session:
                        with self.assertRaisesRegex(
                            V2AuthenticationInputError, message
                        ):
                            session.read(
                                path,
                                grammar="json",
                                label="extraction report",
                            )
                        self.assertEqual(dict(session.records), {})

    def test_authentication_session_allows_only_named_governed_spec_vocabulary(
        self,
    ) -> None:
        # Post-D-133 the shipped spec carries no estimator_registration;
        # a synthetic governed spec keeps the vocabulary exemption
        # exercised against a file that actually contains the key.
        shipped_spec = json.loads(
            (
                REPO_ROOT
                / "configs"
                / "floor_mint"
                / "d117_qwen25_7b_extraction_spec.json"
            ).read_text(encoding="utf-8")
        )
        comparative = next(
            cell
            for cell in shipped_spec["cells"]
            if cell["kind"] == "comparative"
        )
        comparative["estimator_registration"] = {
            "estimator_id": "d124_two_shared_edge_common_mode.v1",
            "status": "candidate_pending_floor_commonmode_01",
        }
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / "governed-extraction-spec.json"
            spec_raw = json.dumps(shipped_spec, indent=2).encode("utf-8")
            spec_path.write_bytes(spec_raw)
            self.assertIn(b'"estimator_registration"', spec_raw)
            report_path = Path(tmp) / "extraction-report.json"
            report_path.write_bytes(
                b'{"nested":{"estimator_registration":{}}}'
            )
            with V2AuthenticationReadSession() as session:
                session.allow_governed_extraction_spec(spec_path)
                self.assertEqual(
                    session.read(
                        spec_path,
                        grammar="json",
                        label="governed extraction spec",
                    ),
                    spec_raw,
                )
                with self.assertRaisesRegex(
                    V2AuthenticationInputError,
                    "forbidden key 'estimator_registration'",
                ):
                    session.read(
                        report_path,
                        grammar="json",
                        label="extraction report",
                    )

    def test_legacy_report_loader_is_preceded_by_strict_byte_admission(
        self,
    ) -> None:
        attacks = {
            "shadowed-governance": (
                '"governance": {',
                '"governance":{"estimator_registration":{"forged":true}},'
                '"governance": {',
                "duplicate JSON key",
            ),
            "shadowed-member-operative-anchor-envelope": (
                '"operative_anchor_envelope": null',
                '"operative_anchor_envelope":'
                '{"estimator_registration":{"forged":true}},'
                '"operative_anchor_envelope": null',
                "duplicate JSON key",
            ),
            "overflowed-member-operative-anchor-envelope": (
                '"operative_anchor_envelope": null',
                '"operative_anchor_envelope":{"nested":1e999}',
                "non-finite JSON number '1e999'",
            ),
            "nested-reserved-member-operative-anchor-envelope": (
                '"operative_anchor_envelope": null',
                '"operative_anchor_envelope":{"nested":'
                '{"estimator_registration":{}}}',
                "forbidden key 'estimator_registration'",
            ),
        }
        for label, (needle, replacement, message) in attacks.items():
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                pinset_path, pinset_sha256, manifest_path, load_test_core = (
                    install_v2_cli_fixture(root)
                )
                manifest = load_json(manifest_path)
                report_path = Path(
                    manifest["producer_plans"][0]["cells"][0]["absolute"][
                        "report"
                    ]
                )
                source = report_path.read_text(encoding="utf-8")
                self.assertIn(needle, source)
                report_path.write_text(
                    source.replace(needle, replacement, 1),
                    encoding="utf-8",
                )
                authenticate_calls = 0

                def counting_core():
                    nonlocal authenticate_calls
                    core = load_test_core()
                    authenticate = core._authenticate_component

                    def counted(*args, **kwargs):
                        nonlocal authenticate_calls
                        authenticate_calls += 1
                        return authenticate(*args, **kwargs)

                    core._authenticate_component = counted
                    return core

                stderr = io.StringIO()
                with (
                    mock.patch.object(
                        generalized,
                        "_actual_v2_git_state",
                        return_value=("0" * 40, True),
                    ),
                    mock.patch.object(
                        generalized,
                        "_fresh_original_core",
                        side_effect=counting_core,
                    ),
                    mock.patch("sys.stderr", stderr),
                ):
                    exit_code = generalized.main(
                        [
                            "--pinset",
                            str(pinset_path),
                            "--pinset-sha256",
                            pinset_sha256,
                            "--v2-input-manifest",
                            str(manifest_path),
                            "--out",
                            str(root / "floor.json"),
                            "--single-count-out",
                            str(root / "single-count.txt"),
                            "--project-commit",
                            "0" * 40,
                            "--project-tree-state",
                            "clean",
                        ]
                    )
                self.assertEqual(exit_code, 2)
                self.assertIn(message, stderr.getvalue())
                self.assertEqual(authenticate_calls, 0)
                self.assertFalse((root / "floor.json").exists())

    def test_legitimate_report_reaches_legacy_authentication_after_preparse(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pinset_path, pinset_sha256, manifest_path, load_test_core = (
                install_v2_cli_fixture(root)
            )
            calls = 0

            def counting_core():
                nonlocal calls
                core = load_test_core()
                authenticate = core._authenticate_component

                def counted(*args, **kwargs):
                    nonlocal calls
                    calls += 1
                    return authenticate(*args, **kwargs)

                core._authenticate_component = counted
                return core

            def validate_binding(binding, snapshot, **_kwargs):
                return tuple(
                    next(
                        observation
                        for observation in snapshot.observations
                        if observation.receipt_digest
                        == binding["endpoints"][role]["receipt_digest"]
                    )
                    for role in ("pre", "post")
                )

            cli_args = [
                "--pinset",
                str(pinset_path),
                "--pinset-sha256",
                pinset_sha256,
                "--v2-input-manifest",
                str(manifest_path),
                "--out",
                str(root / "floor.json"),
                "--single-count-out",
                str(root / "single-count.txt"),
                "--project-commit",
                "0" * 40,
                "--project-tree-state",
                "clean",
            ]

            with (
                mock.patch.object(
                    generalized,
                    "_actual_v2_git_state",
                    return_value=("0" * 40, True),
                ),
                mock.patch.object(
                    generalized,
                    "_head_pin_commit_containment_in_origin_main",
                    return_value=True,
                ),
                mock.patch.object(
                    generalized,
                    "validate_calibration_bracket_binding",
                    side_effect=validate_binding,
                ),
                mock.patch.object(
                    generalized,
                    "_fresh_original_core",
                    side_effect=counting_core,
                ),
            ):
                exit_code = generalized.main(cli_args)
            self.assertEqual(exit_code, 0)
            self.assertEqual(calls, 8)
            self.assertTrue((root / "floor.json").is_file())
            stderr = io.StringIO()
            with (
                mock.patch.object(
                    generalized,
                    "_actual_v2_git_state",
                    return_value=("0" * 40, True),
                ),
                mock.patch.object(
                    generalized,
                    "_head_pin_commit_containment_in_origin_main",
                    return_value=True,
                ),
                mock.patch.object(
                    generalized,
                    "validate_calibration_bracket_binding",
                    side_effect=validate_binding,
                ),
                mock.patch.object(
                    generalized,
                    "_fresh_original_core",
                    side_effect=counting_core,
                ),
                mock.patch("sys.stderr", stderr),
            ):
                unused_exit_code = generalized.main(
                    [
                        *cli_args,
                        "--d165-replay-out",
                        str(root / "unused-replay.json"),
                    ]
                )
            self.assertEqual(unused_exit_code, 2)
            self.assertIn(generalized.D165_REPLAY_OUTPUT_UNUSED, stderr.getvalue())
            self.assertFalse((root / "unused-replay.json").exists())


    def test_configured_core_rederives_the_pinned_phase_metric(self) -> None:
        summary = {
            "phase_energy_j": {"decode": 2.0, "prefill": 3.0},
            "energy_anchor_shift_envelopes": {
                "/phase_energy_j/decode": {
                    "point_j": 2.0,
                    "lower_j": 1.5,
                    "upper_j": 2.5,
                    "max_abs_delta_j": 0.5,
                },
                "/phase_energy_j/prefill": {
                    "point_j": 3.0,
                    "lower_j": 2.0,
                    "upper_j": 4.0,
                    "max_abs_delta_j": 1.0,
                },
            },
            "energy_bound_terms_j": {
                "E_interpolation_joint_edge_bound_j": 0.25
            },
        }
        with mock.patch.object(mint1, "METRIC", "phase_energy_j.prefill"):
            self.assertEqual(mint1._metric_value(summary), 3.0)
            self.assertEqual(
                mint1._source_admissible_half_width(summary, "bundle"),
                1.25,
            )

    def test_order_manifest_counts_shared_multimetric_members_once(self) -> None:
        mint1._validate_order(
            {
                "executed_order": [
                    {"run_id": "bundle-a"},
                    {"run_id": "bundle-b"},
                ]
            },
            target_ids=["bundle-a", "bundle-b"],
            spec_ids=["bundle-a", "bundle-b", "bundle-a", "bundle-b"],
        )

    def test_v2_pinset_can_pin_governed_non_mint_spec_members(self) -> None:
        pinset, _inputs, _snapshot = synthetic_v2_fixture()
        producer = pinset["producer_plans"][0]
        unique_mint_members = producer["extraction_spec"]["member_count"]
        producer["extraction_spec"]["member_count"] = unique_mint_members + 1
        for cell in producer["cells"]:
            for component_name in ("absolute", "comparative"):
                cell[component_name]["extraction_spec_members"] = (
                    unique_mint_members + 1
                )
        _repair_v2_pinset_self_hashes(pinset)
        self.assertIsNotNone(detection_floor._project_floor_mint_pinset_v2(pinset))
        with tempfile.TemporaryDirectory() as tmp:
            path, digest = write_pinset(Path(tmp), pinset)
            self.assertIsInstance(
                generalized.load_pinset(path, digest), generalized.V2Pinset
            )

    def test_producer_inventory_covers_governed_non_mint_spec_members(
        self,
    ) -> None:
        stack = {
            "hardware_unit": "synthetic",
            "os_version": "synthetic",
            "runtime_version": "synthetic",
            "kernel_library": "synthetic",
            "model_artifact_sha256": "a" * 64,
            "quantization": "int4",
            "tokenizer_identity": "synthetic",
            "sampler_output_policy": "greedy",
            "batching_concurrency_policy": "single-request sequential",
            "measurement_boundary_label": "synthetic",
            "telemetry_backend": "synthetic",
        }
        runtime_config = generalized.derive_model_runtime_config(stack, "c" * 64)
        component = SimpleNamespace(
            spec_sha256="s" * 64,
            spec={
                "cells": [
                    {
                        "kind": "absolute",
                        "members": [
                            {"bundle_id": "mint-member"},
                            {"bundle_id": "governed-reference"},
                        ],
                    }
                ]
            },
            members=(SimpleNamespace(bundle_id="mint-member"),),
            source_regime={
                "stack_identity": stack,
                "stack_identity_sha256": runtime_config["runtime_identity_sha256"],
            },
            scientific_config_identity_sha256="c" * 64,
        )
        producer = {
            "plan": {
                "plan_id": "plan",
                "sha256": "p" * 64,
                "declared_sha256": "p" * 64,
                "sidecar_sha256": "d" * 64,
                "declared_calibration_scope": "production_window",
            },
            "calibration_acceptance": {
                "acceptance_id": "acceptance",
                "artifact_sha256": "a" * 64,
                "derivation_sha256": "b" * 64,
                "derivation_rule_id": "rule",
            },
            "extraction_spec": {"sha256": "s" * 64, "member_count": 2},
            "model_runtime_config": runtime_config,
        }
        inputs = SimpleNamespace(
            plan_sha256="p" * 64,
            plan_declared_sha256="p" * 64,
            plan_sidecar_sha256="d" * 64,
            plan={
                "plan_id": "plan",
                "calibration_scope": "production_window",
            },
            calibration_acceptance={
                "acceptance_id": "acceptance",
                "derivation_sha256": "b" * 64,
                "schema_version": "rule",
            },
            calibration_acceptance_sha256="a" * 64,
            cells={
                "decode": SimpleNamespace(
                    absolute=component,
                    comparative=component,
                )
            },
        )
        generalized._v2_gate_producer_inventory(producer, inputs)

    def test_synthetic_hash_oracle_is_literal_and_builder_independent(
        self,
    ) -> None:
        helper_source = "\n".join(
            inspect.getsource(helper)
            for helper in (
                synthetic_v2_fixture,
                freeze_synthetic_v2_pinset,
                _repair_v2_pinset_self_hashes,
                _fixture_spec_member_ids,
            )
        )
        self.assertNotIn("generalized._", helper_source)
        self.assertNotIn("generalized._build_v2_artifacts", helper_source)
        self.assertNotIn("generalized._artifact_sha256", helper_source)
        self.assertTrue(
            all(value != "0" * 64 for value in SYNTHETIC_COMPONENT_SHA256S)
        )
        self.assertTrue(
            all(value != "0" * 64 for value in SYNTHETIC_PRODUCER_PIN_SHA256S)
        )
        self.assertNotEqual(SYNTHETIC_PRODUCER_SET_SHA256, "0" * 64)

    def test_desk_stage_is_structurally_disjoint_and_cannot_mint(self) -> None:
        final, _inputs, _ledger_snapshot = synthetic_v2_fixture()
        desk = copy.deepcopy(final)
        desk["schema_version"] = generalized.PIN_REQUIREMENTS_SCHEMA_VERSION_V2
        for producer in desk["producer_plans"]:
            producer["component_artifact_id"] = producer.pop(
                "component_artifact"
            )["artifact_id"]
            for cell in producer["cells"]:
                cell["allowance_contract"] = {
                    "allowance_rule": generalized.allowance_rule_for(
                        producer["calibration_acceptance"]["acceptance_id"]
                    ),
                    "bracket_screen_s": generalized.bracket_screen_s_for(
                        producer["calibration_acceptance"]["acceptance_id"]
                    ),
                    "allowance_embedding_count": 1,
                }
                for component_name in ("absolute", "comparative"):
                    component = cell[component_name]
                    for field in (
                        "evaluation_basis_sha256",
                        "evaluation_basis_members",
                        "drift_allowance_j",
                    ):
                        component.pop(field)
                cell["postcollection"] = {"status": "unresolved"}
        aggregate = desk["aggregate"]
        for field in ("producer_set_sha256", "component_artifacts"):
            aggregate.pop(field)
        aggregate["postcollection"] = {"status": "unresolved"}
        schema = load_json(
            REPO_ROOT / "scripts" / "floor_mint_pinsets" / "schema_v2.json"
        )
        self.assertNotEqual(
            schema["$defs"]["pinRequirements"]["properties"][
                "schema_version"
            ]["const"],
            schema["$defs"]["finalPinset"]["properties"]["schema_version"][
                "const"
            ],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path, digest = write_pinset(Path(tmp), desk)
            with self.assertRaisesRegex(
                generalized.MintError, "desk-stage.*non-mintable"
            ):
                generalized.load_pinset(path, digest)

    def test_synthetic_two_plan_four_cell_mint_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path, digest, inputs, ledger_snapshot = freeze_synthetic_v2_pinset(
                Path(tmp)
            )
            artifact = generalized.mint_multi_cell_authenticated_artifact(
                pinset_path=path,
                pinset_sha256=digest,
                producer_inputs=inputs,
                calibration_ledger_snapshot=ledger_snapshot,
                project_commit="0" * 40,
                project_tree_state="clean",
            )
            self.assertEqual(
                generalized.validate_floor_artifact(
                    artifact=artifact,
                    pinset_path=path,
                    pinset_sha256=digest,
                ),
                [],
            )
        self.assertEqual(len(artifact["cells"]), 4)
        self.assertEqual(len(artifact["transport_groups"]), 4)
        self.assertEqual(
            {cell["key"]["metric"] for cell in artifact["cells"]},
            {"phase_energy_j.decode", "phase_energy_j.prefill"},
        )
        self.assertTrue(
            all(
                group["source_cell_ids"] == [cell["cell_id"]]
                for group, cell in zip(
                    artifact["transport_groups"], artifact["cells"]
                )
            )
        )

    def test_default_only_v2_output_remains_byte_identical_to_golden_oracle(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path, digest, inputs, ledger_snapshot = freeze_synthetic_v2_pinset(
                Path(tmp)
            )
            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            _artifact, components = generalized._build_v2_artifacts(
                pinset=loaded,
                pinset_path=path,
                pinset_sha256=digest,
                producer_inputs=inputs,
                calibration_ledger_snapshot=ledger_snapshot,
                project_commit="0" * 40,
                project_tree_state="clean",
            )
        self.assertEqual(
            tuple(_fixture_artifact_sha256(row) for row in components),
            SYNTHETIC_COMPONENT_SHA256S,
        )
        # Ruling 50: the reviewed component-contract re-pin must not move
        # any issued acceptance field, including either r7 digest.
        before = copy.deepcopy(loaded.value["producer_plans"])
        old_components = (
            "8ac980a543bfa7d61d4f1e8e849ba6ca12d6ac16320592ae081da2a2bca70495",
            "a8c195553895a7a3d178336e0a1b133f84488ed68c6726c394966e7be61a0d70",
        )
        old_producers = (
            "8151052a4c7d2294124486d6a1967a4a2a29d0ecee2074b159c7b4c87aeafa66",
            "e9760631722b2e9bb49b9a2b967544ab071baeb8dbe204c3cdf34b1ba331c178",
        )
        acceptance_bytes = (
            b'{"acceptance_id":"d079_calibration_acceptance_v2_n17_r7",'
            b'"artifact_sha256":"9c3a29f61a6f72bbe5efdfb0eddd1caa14557595522b2abb093b414380b9fe16",'
            b'"derivation_rule_id":"joulewise.calibration_acceptance_bound.v2",'
            b'"derivation_sha256":"2c7dab72ecdd4bfad740fc962f0c36820dd9adedcf65c2446956b1580b35c118"}'
        )
        for old, new, component_hash, producer_hash, current_hash in zip(
            before, loaded.value["producer_plans"], old_components,
            old_producers, SYNTHETIC_PRODUCER_PIN_SHA256S,
        ):
            old["component_artifact"]["sha256"] = component_hash
            self.assertEqual(_fixture_canonical_sha256(old), producer_hash)
            self.assertEqual(_fixture_canonical_sha256(new), current_hash)
            for producer in (old, new):
                self.assertEqual(
                    json.dumps(producer["calibration_acceptance"], sort_keys=True,
                               separators=(",", ":"), allow_nan=False).encode(),
                    acceptance_bytes,
                )
        self.assertEqual(
            _fixture_canonical_sha256(before),
            "5d22aa113ceb339aa208c1cd558499c15c07a982feb62204b618418746cdb842",
        )
        self.assertEqual(
            _fixture_canonical_sha256(loaded.value["producer_plans"]),
            SYNTHETIC_PRODUCER_SET_SHA256,
        )

    def test_default_authentication_seam_is_byte_identical_to_pinned_core(
        self,
    ) -> None:
        core = generalized._fresh_original_core()
        cell = {
            "kind": "comparative",
            "floor": {"admissible_half_widths_j": [0.125, 0.25]},
        }
        paths = SimpleNamespace(cell=cell, widths=(0.125, 0.25))

        def authenticate(candidate, **_kwargs):
            core._verify_report_widths(candidate.cell, candidate.widths)
            return SimpleNamespace(
                kind="comparative",
                spec_cell={},
                cell=candidate.cell,
                widths_j=candidate.widths,
                payload=normalized_json_bytes(candidate.cell),
            )

        core._authenticate_component = authenticate
        pinned_bytes = core._authenticate_component(paths)
        seam_bytes = generalized._authenticate_v2_component(core, paths)
        self.assertEqual(seam_bytes, pinned_bytes)
        self.assertEqual(
            inspect.getsource(core._verify_report_widths),
            inspect.getsource(
                generalized._fresh_original_core()._verify_report_widths
            ),
        )

    def test_default_authentication_seam_refusal_matrix_is_closed_and_identical(
        self,
    ) -> None:
        """Only _verify_report_widths at one core call site is substituted.

        Invalid spec, member/order identity, and semantics failures are
        downstream in the unchanged pinned authenticator.  Shape, finite, and
        exact default-width refusals exercise the sole substituted call.
        """
        from tests.test_mint_floor_artifact import (
            AuthenticationTests as CoreAuthenticationTests,
            stack_identity as pinned_stack_identity,
        )

        def attack(paths: object, case: str) -> None:
            spec = load_json(paths.spec_path)
            report = load_json(paths.report_path)
            target = report["cells"][0]
            if case == "invalid_spec":
                spec["cells"][0]["metric"] = "forged.metric"
            elif case == "member_order":
                target["members"][0], target["members"][1] = (
                    target["members"][1],
                    target["members"][0],
                )
            elif case == "shape":
                target["floor"]["admissible_half_widths_j"].pop()
            elif case == "nonfinite":
                target["floor"]["admissible_half_widths_j"][0] = float("inf")
            elif case == "semantics":
                report["consumption_semantics_id"] = "forged.semantics"
            elif case == "one_ulp":
                widths = target["floor"]["admissible_half_widths_j"]
                widths[0] = math.nextafter(widths[0], math.inf)
            else:  # pragma: no cover - the closed matrix above owns cases.
                raise AssertionError(case)
            paths.spec_path.write_text(json.dumps(spec), encoding="utf-8")
            paths.report_path.write_text(json.dumps(report), encoding="utf-8")

        def observed(via_seam: bool, case: str) -> tuple[type[Exception], str]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                helper = CoreAuthenticationTests("runTest")
                paths = helper._window_c_tree(tmp)
                attack(paths, case)
                core = generalized._fresh_original_core()
                kwargs = {
                    "expected_cell_id": core.WINDOW_C_CELL_ID,
                    "expected_basis_sha256": core.WINDOW_C_EVALUATION_BASIS_SHA256,
                    "strict_validator": lambda _path, _strict: (),
                    "consumption_authenticator": helper._synthetic_consumption,
                    "allowance_deriver": helper._synthetic_allowance_derivation,
                }
                with (
                    mock.patch.object(
                        core,
                        "build_stack_identity",
                        return_value=pinned_stack_identity(),
                    ),
                    mock.patch.object(
                        core,
                        "scientific_config_identity",
                        return_value={"synthetic": "same"},
                    ),
                ):
                    try:
                        if via_seam:
                            generalized._authenticate_v2_component(
                                core, paths, **kwargs
                            )
                        else:
                            core._authenticate_component(paths, **kwargs)
                    except core.MintError as exc:
                        self.assertFalse((root / "floor.json").exists())
                        self.assertFalse((root / "single-count.txt").exists())
                        return type(exc), str(exc)
                self.fail(f"{case} unexpectedly authenticated")

        for case in (
            "invalid_spec",
            "member_order",
            "shape",
            "nonfinite",
            "semantics",
            "one_ulp",
        ):
            with self.subTest(case=case):
                direct_type, direct_message = observed(False, case)
                seam_type, seam_message = observed(True, case)
                self.assertTrue(issubclass(direct_type, ValueError))
                self.assertTrue(issubclass(seam_type, ValueError))
                self.assertEqual(seam_message, direct_message)

    def test_authentication_seam_restores_fresh_core_on_return_and_raise(
        self,
    ) -> None:
        for should_raise in (False, True):
            with self.subTest(should_raise=should_raise):
                core = generalized._fresh_original_core()
                pinned_verifier = core._verify_report_widths
                cell = {
                    "kind": "comparative",
                    "floor": {"admissible_half_widths_j": [0.125]},
                }
                paths = SimpleNamespace(cell=cell, widths=(0.125,))

                def authenticate(candidate, **_kwargs):
                    core._verify_report_widths(candidate.cell, candidate.widths)
                    if should_raise:
                        raise core.MintError("fixture downstream refusal")
                    return SimpleNamespace(
                        kind="comparative",
                        spec_cell={},
                        cell=candidate.cell,
                        widths_j=candidate.widths,
                    )

                core._authenticate_component = authenticate
                before = dict(core.__dict__)
                if should_raise:
                    with self.assertRaisesRegex(
                        core.MintError, "downstream refusal"
                    ):
                        generalized._authenticate_v2_component(core, paths)
                else:
                    generalized._authenticate_v2_component(core, paths)
                self.assertIs(core._verify_report_widths, pinned_verifier)
                self.assertEqual(core.__dict__, before)
                self.assertEqual(
                    inspect.getsource(core._verify_report_widths),
                    inspect.getsource(
                        generalized._fresh_original_core()._verify_report_widths
                    ),
                )

    def test_absolute_authentication_uses_unmodified_pinned_width_verifier(
        self,
    ) -> None:
        def refusal(via_seam: bool) -> str:
            core = generalized._fresh_original_core()
            cell = {
                "kind": "absolute",
                "floor": {"admissible_half_widths_j": [0.25]},
            }
            paths = SimpleNamespace(cell=cell, widths=(0.125,))

            def authenticate(candidate, **_kwargs):
                core._verify_report_widths(candidate.cell, candidate.widths)

            core._authenticate_component = authenticate
            try:
                if via_seam:
                    generalized._authenticate_v2_component(core, paths)
                else:
                    core._authenticate_component(paths)
            except core.MintError as exc:
                return str(exc)
            self.fail("absolute mismatch unexpectedly authenticated")

        self.assertEqual(refusal(True), refusal(False))

    def test_mixed_four_cell_full_mint_is_cell_local_and_bound(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "baseline").mkdir()
            (root / "mixed").mkdir()
            baseline_path, baseline_digest, baseline_inputs, baseline_snapshot = (
                freeze_synthetic_v2_pinset(root / "baseline")
            )
            baseline = generalized.mint_multi_cell_authenticated_artifact(
                pinset_path=baseline_path,
                pinset_sha256=baseline_digest,
                producer_inputs=baseline_inputs,
                calibration_ledger_snapshot=baseline_snapshot,
                project_commit="0" * 40,
                project_tree_state="clean",
            )
            path, digest, inputs, ledger_snapshot = (
                freeze_mixed_estimator_v2_pinset(root / "mixed")
            )
            with _mixed_common_mode_seams(inputs):
                artifact = generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=path,
                    pinset_sha256=digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=ledger_snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

            baseline_cells = {row["cell_id"]: row for row in baseline["cells"]}
            mixed_cells = {row["cell_id"]: row for row in artifact["cells"]}
            for cell_id, cell in mixed_cells.items():
                if cell_id.endswith("prefill"):
                    for field in (
                        "absolute",
                        "comparative",
                        "floor_abs_j",
                        "floor_cmp_j",
                        "floor_gate_j",
                    ):
                        self.assertEqual(
                            normalized_json_bytes(cell[field]),
                            normalized_json_bytes(baseline_cells[cell_id][field]),
                        )
                else:
                    producer_index = int(cell_id.split("-")[1])
                    source = inputs[
                        f"synthetic-d117-floor-plan-{producer_index}"
                    ].cells["decode"].comparative
                    self.assertEqual(
                        cell["comparative"]["admissible_half_widths_j"],
                        source.cell["floor"]["admissible_half_widths_j"],
                    )
                    self.assertEqual(
                        cell["floor_cmp_j"],
                        source.cell["floor"][
                            "drift_widened_guarded_floor_j"
                        ],
                    )
                    self.assertNotEqual(
                        cell["comparative"]["admissible_half_widths_j"],
                        source.widths_j,
                    )

            serialized = normalized_json_bytes(artifact)
            self.assertNotIn(b'"estimator"', serialized)
            self.assertNotIn(b'"estimator_registration"', serialized)

            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            reversed_paths = []
            with _mixed_common_mode_seams(inputs):
                for producer in loaded.value["producer_plans"]:
                    producer_input = inputs[producer["plan"]["plan_id"]]
                    generalized._v2_gate_producer_inventory(
                        producer, producer_input
                    )
                    for pins in reversed(producer["cells"]):
                        role = pins["role"]
                        result = generalized._v2_gate_postcollection(
                            producer=producer,
                            cell_pins=pins,
                            cell_inputs=producer_input.cells[role],
                            producer_inputs=producer_input,
                            ledger_snapshot=ledger_snapshot,
                        )
                        reversed_paths.append((role, result.estimator_path))
            self.assertEqual(
                reversed_paths,
                [
                    ("prefill", "default"),
                    ("decode", "common_mode"),
                    ("prefill", "default"),
                    ("decode", "common_mode"),
                ],
            )

            bind_count = 0
            cell_by_id = {row["cell_id"]: row for row in artifact["cells"]}
            group_by_id = {
                row["transport_group_id"]: row
                for row in artifact["transport_groups"]
            }
            with _mixed_common_mode_seams(inputs):
                for producer in loaded.value["producer_plans"]:
                    producer_input = inputs[producer["plan"]["plan_id"]]
                    for pins in producer["cells"]:
                        role = pins["role"]
                        component = copy.deepcopy(dict(artifact))
                        component["cells"] = [
                            copy.deepcopy(cell_by_id[pins["cell_id"]])
                        ]
                        component["transport_groups"] = [
                            copy.deepcopy(
                                group_by_id[pins["transport_group_id"]]
                            )
                        ]
                        core = generalized._configured_core(
                            generalized._v2_mint_pinset(producer, pins),
                            pinset_path=path,
                            expected_pinset_sha256=digest,
                        )
                        source_widths = producer_input.cells[
                            role
                        ].comparative.widths_j

                        def pinned_bind(candidate, *_args, **_kwargs):
                            if role == "decode":
                                self.assertEqual(
                                    candidate["cells"][0]["comparative"][
                                        "admissible_half_widths_j"
                                    ],
                                    list(source_widths),
                                )
                            return {
                                "absolute": ("verified-a",),
                                "comparative": ("verified-b",),
                            }

                        core.bind_floor_artifact_evidence = mock.Mock(
                            side_effect=pinned_bind
                        )
                        generalized.mint_estimator.bind_v2_floor_artifact_evidence(
                            core=core,
                            artifact=component,
                            floor_path=root / "bound.json",
                            evidence_roots={
                                producer["evidence_root_id"]: (
                                    producer_input.evidence_root
                                )
                            },
                            strict_validator=lambda _path, _strict: [],
                            comparative_component=producer_input.cells[
                                role
                            ].comparative,
                            runs_root=producer_input.evidence_root,
                            calibration_acceptance=(
                                producer_input.calibration_acceptance
                            ),
                            calibration_acceptance_sha256=(
                                producer_input.calibration_acceptance_sha256
                            ),
                            calibration_allowance_projection=(
                                producer_input.calibration_allowance_projection
                                or {}
                            ),
                            declared_calibration_scope="production_window",
                            calibration_ledger_snapshot=ledger_snapshot,
                            calibration_bracket_binding=(
                                producer_input.bracket_binding
                            ),
                        )
                        bind_count += 1
            self.assertEqual(bind_count, 4)

    def test_common_mode_full_cli_path_writes_bound_exact_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root,
                install_binding_evidence=True,
            )
            manifest_path = root / "manifest.json"
            head_path = root / "ledger.head.json"
            head_path.write_text("{}\n", encoding="utf-8")
            manifest = {"calibration_ledger_head_pin": str(head_path)}
            floor_path = root / "floor.json"
            statement_path = root / "single-count.txt"
            sidecar_path = root / "d165-replay.json"
            original_core_loader = generalized._fresh_original_core
            pinned_binds = []
            events = []

            def load_core():
                core = original_core_loader()
                original_strict_bundle = core._strict_bundle
                original_bind = core.bind_floor_artifact_evidence
                original_exclusive_write = core._exclusive_write
                strict_hashes = []

                def authenticated_summaries(
                    runs_root,
                    referenced_bundle_ids,
                    _evaluation_basis_sha256,
                    *,
                    consumption_semantics_id=None,
                    **_kwargs,
                ):
                    return (
                        {
                            bundle_id: load_json(
                                runs_root / bundle_id / "summary_metrics.json"
                            )
                            for bundle_id in referenced_bundle_ids
                        },
                        consumption_semantics_id,
                    )

                def track_strict_bundle(*args, **kwargs):
                    member = original_strict_bundle(*args, **kwargs)
                    strict_hashes.append(member.bundle_sha256)
                    return member

                def track_pinned_bind(*args, **kwargs):
                    strict_hashes.clear()
                    cell = args[0]["cells"][0]
                    core.build_stack_identity = lambda _config, _metadata: (
                        cell["source_regime"]["stack_identity"]
                    )
                    result = original_bind(*args, **kwargs)
                    absolute_n = len(core._record_rows("absolute", cell))
                    expected = {
                        "absolute": tuple(strict_hashes[:absolute_n]),
                        "comparative": tuple(strict_hashes[absolute_n:]),
                    }
                    pinned_binds.append((cell["cell_id"], result, expected))
                    events.append("bind")
                    return result

                def ordered_write(*args, **kwargs):
                    events.append("write")
                    return original_exclusive_write(*args, **kwargs)

                core._authenticated_consumption_summaries = (
                    authenticated_summaries
                )
                core._strict_bundle = track_strict_bundle
                core.bind_floor_artifact_evidence = track_pinned_bind
                core._exclusive_write = ordered_write
                return core

            evidence_roots = {
                producer["evidence_root_id"]: inputs[
                    producer["plan"]["plan_id"]
                ].evidence_root
                for producer in load_json(path)["producer_plans"]
            }
            shared_binder = (
                generalized.mint_estimator.bind_v2_floor_artifact_evidence
            )
            original_replay_floor = (
                generalized.dominance_closeout.comparative_false_effect_floor
            )

            def nonzero_replay_floor(*args, **kwargs):
                result = original_replay_floor(*args, **kwargs)
                if result.unguarded_floor_j == 0.0:
                    return SimpleNamespace(unguarded_floor_j=1.0)
                return result

            with (
                _mixed_common_mode_seams(inputs),
                mock.patch.object(
                    generalized,
                    "_actual_v2_git_state",
                    return_value=("0" * 40, True),
                ),
                mock.patch.object(
                    generalized,
                    "_load_v2_input_manifest",
                    return_value=manifest,
                ),
                mock.patch.object(
                    generalized,
                    "_authenticate_v2_inputs",
                    return_value=(inputs, evidence_roots, snapshot),
                ),
                mock.patch.object(
                    generalized,
                    "_head_pin_commit_containment_in_origin_main",
                    return_value=True,
                ),
                mock.patch.object(
                    generalized,
                    "_fresh_original_core",
                    side_effect=load_core,
                ),
                mock.patch.object(
                    generalized.mint_estimator,
                    "bind_v2_floor_artifact_evidence",
                    wraps=shared_binder,
                ) as bind_site,
                mock.patch.object(
                    generalized.dominance_closeout,
                    "build_d165_replay_sidecar",
                    wraps=generalized.dominance_closeout.build_d165_replay_sidecar,
                ) as builder_site,
                mock.patch.object(
                    generalized.dominance_closeout,
                    "comparative_false_effect_floor",
                    side_effect=nonzero_replay_floor,
                ),
            ):
                artifact = generalized.mint_multi_cell_floor_artifact(
                    pinset_path=path,
                    pinset_sha256=digest,
                    input_manifest_path=manifest_path,
                    floor_path=floor_path,
                    statement_path=statement_path,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                    strict_validator=lambda _path, _strict: [],
                    d165_replay_out=sidecar_path,
                )
                first_bind_count = bind_site.call_count
                first_builder_count = builder_site.call_count
                first_pinned_binds = list(pinned_binds)
                first_events = list(events)
                events.clear()
                pinned_binds.clear()
                bind_site.reset_mock()
                with self.assertRaisesRegex(
                    generalized.MintError,
                    generalized.D165_REPLAY_OUTPUT_REQUIRED,
                ):
                    generalized.mint_multi_cell_floor_artifact(
                        pinset_path=path,
                        pinset_sha256=digest,
                        input_manifest_path=manifest_path,
                        floor_path=root / "absent-floor.json",
                        statement_path=root / "absent-single-count.txt",
                        project_commit="0" * 40,
                        project_tree_state="clean",
                        strict_validator=lambda _path, _strict: [],
                    )
                self.assertEqual(bind_site.call_count, 0)
                self.assertEqual(events, [])
                self.assertFalse((root / "absent-floor.json").exists())
                self.assertFalse((root / "absent-single-count.txt").exists())
                pinned_binds.extend(first_pinned_binds)
                events.extend(first_events)
            self.assertEqual(first_bind_count, 4)
            self.assertEqual(first_builder_count, 1)
            self.assertEqual(len(first_pinned_binds), 4)
            self.assertEqual(
                first_events,
                ["bind", "bind", "bind", "bind", "write", "write", "write"],
            )
            self.assertTrue(floor_path.is_file())
            self.assertTrue(statement_path.is_file())
            self.assertTrue(sidecar_path.is_file())
            written = load_json(floor_path)
            self.assertEqual(written, artifact)
            written_cells = {cell["cell_id"]: cell for cell in written["cells"]}
            for cell_id, verified, strict in pinned_binds:
                self.assertEqual(verified, strict)
                cell = written_cells[cell_id]
                for component_name in ("absolute", "comparative"):
                    self.assertEqual(
                        tuple(
                            cell["provenance"][component_name][
                                "bundle_sha256s"
                            ]
                        ),
                        verified[component_name],
                    )
            for cell in written["cells"]:
                if not cell["cell_id"].endswith("decode"):
                    continue
                producer_index = int(cell["cell_id"].split("-")[1])
                comparative = inputs[
                    f"synthetic-d117-floor-plan-{producer_index}"
                ].cells["decode"].comparative
                registered = comparative.cell["floor"]
                self.assertEqual(
                    cell["floor_cmp_j"],
                    registered["drift_widened_guarded_floor_j"],
                )
                self.assertEqual(
                    cell["comparative"]["admissible_half_widths_j"],
                    registered["admissible_half_widths_j"],
                )
                self.assertNotEqual(
                    cell["comparative"]["admissible_half_widths_j"],
                    list(comparative.widths_j),
                )

    def test_zero_denominator_replay_refuses_without_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(root)
            manifest_path = root / "manifest.json"
            head_path = root / "ledger.head.json"
            head_path.write_text("{}\n", encoding="utf-8")
            manifest = {"calibration_ledger_head_pin": str(head_path)}
            floor_path = root / "floor.json"
            statement_path = root / "single-count.txt"
            sidecar_path = root / "d165-replay.json"
            evidence_roots = {
                producer["evidence_root_id"]: inputs[
                    producer["plan"]["plan_id"]
                ].evidence_root
                for producer in load_json(path)["producer_plans"]
            }
            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            recomputations = {}
            with _mixed_common_mode_seams(inputs):
                for producer in loaded.value["producer_plans"]:
                    producer_input = inputs[producer["plan"]["plan_id"]]
                    generalized._v2_gate_producer_inventory(
                        producer, producer_input
                    )
                    for cell_pins in producer["cells"]:
                        role = cell_pins["role"]
                        recomputations[cell_pins["cell_id"]] = (
                            generalized._v2_gate_postcollection(
                                producer=producer,
                                cell_pins=cell_pins,
                                cell_inputs=producer_input.cells[role],
                                producer_inputs=producer_input,
                                ledger_snapshot=snapshot,
                            )
                        )

            def bind_from_gate(*, artifact, **_kwargs):
                cell_id = artifact["cells"][0]["cell_id"]
                return {}, copy.deepcopy(recomputations[cell_id])

            with (
                _mixed_common_mode_seams(inputs),
                mock.patch.object(
                    generalized,
                    "_actual_v2_git_state",
                    return_value=("0" * 40, True),
                ),
                mock.patch.object(
                    generalized,
                    "_load_v2_input_manifest",
                    return_value=manifest,
                ),
                mock.patch.object(
                    generalized,
                    "_authenticate_v2_inputs",
                    return_value=(inputs, evidence_roots, snapshot),
                ),
                mock.patch.object(
                    generalized,
                    "_head_pin_commit_containment_in_origin_main",
                    return_value=True,
                ),
                mock.patch.object(
                    generalized.mint_estimator,
                    "bind_v2_floor_artifact_evidence",
                    side_effect=bind_from_gate,
                ),
                mock.patch.object(
                    generalized.dominance_closeout,
                    "comparative_false_effect_floor",
                    return_value=SimpleNamespace(unguarded_floor_j=0.0),
                ) as zero_floor_recomputation,
            ):
                with self.assertRaisesRegex(
                    generalized.MintError,
                    rf"^{generalized.dominance_closeout.CLOSEOUT_INPUT_MALFORMED}$",
                ):
                    generalized.mint_multi_cell_floor_artifact(
                        pinset_path=path,
                        pinset_sha256=digest,
                        input_manifest_path=manifest_path,
                        floor_path=floor_path,
                        statement_path=statement_path,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                        strict_validator=lambda _path, _strict: [],
                        d165_replay_out=sidecar_path,
                    )
            self.assertGreater(zero_floor_recomputation.call_count, 0)
            self.assertFalse(floor_path.exists())
            self.assertFalse(statement_path.exists())
            self.assertFalse(sidecar_path.exists())

    def test_phase0_base_floor_bytes_are_pinned(self) -> None:
        """Pin the digest over the whole ``floor.json`` file.

        Its nine path-sensitive provenance SHA-256 inputs are
        ``cells[0].provenance.absolute.extraction_report.sha256``,
        ``cells[0].provenance.comparative.extraction_report.sha256``,
        ``cells[1].provenance.absolute.extraction_report.sha256``,
        ``cells[1].provenance.comparative.extraction_report.sha256``,
        ``cells[2].provenance.absolute.extraction_report.sha256``,
        ``cells[2].provenance.comparative.extraction_report.sha256``,
        ``cells[3].provenance.absolute.extraction_report.sha256``,
        ``cells[3].provenance.comparative.extraction_report.sha256``, and
        ``provenance.calibration_plan.sha256``. Their inputs record the
        evidence root as an absolute string, so the fixed ``/tmp`` literal is
        load-bearing; this test must not be changed to use a random ``TMPDIR``.
        """

        class StableTemporaryDirectory:
            path = Path("/tmp/joulewise-test-d165-phase0-floor-pin")
            _active = False

            def __enter__(self):
                if self.__class__._active:
                    raise AssertionError(
                        "nested tempfile.TemporaryDirectory is forbidden"
                    )
                shutil.rmtree(self.path, ignore_errors=True)
                self.path.mkdir(parents=False, exist_ok=False)
                self.__class__._active = True
                return str(self.path)

            def __exit__(self, _exc_type, _exc_value, _traceback):
                self.__class__._active = False
                return False

        try:
            with mock.patch.object(
                tempfile, "TemporaryDirectory", StableTemporaryDirectory
            ):
                self.test_common_mode_full_cli_path_writes_bound_exact_artifact()
                self.assertEqual(
                    file_sha256(
                        StableTemporaryDirectory.path / "floor.json"
                    ),
                    # Moved by the D-079 r7 issuance (r6 value
                    # 9d3c2984...). The scenario's floor.json differs
                    # between the two generations in exactly ONE leaf,
                    # ``provenance.calibration_plan.sha256``
                    # (b44a28e5... -> 6e3c39d3...), which is the pinset's
                    # ``aggregate.producer_set_sha256``; the pinset in turn
                    # differs only in the two producer plans' three
                    # ``calibration_acceptance`` identity fields and the
                    # self-hashes covering them.  Both digests were captured
                    # by executing this same pinned scenario, the r6 one
                    # against the pre-transaction canonical checkout.
                    "5a2444110275ef84b91179200fc3e4818d8e6fbc2063485ef4ae7ac85ee83f16",
                )
        finally:
            shutil.rmtree(StableTemporaryDirectory.path, ignore_errors=True)

    def test_d165_output_writer_prechecks_all_three_paths(self) -> None:
        class OutputCore:
            calls = []

            @staticmethod
            def render_single_count_statement(_artifact):
                return "single count\n"

            @staticmethod
            def _exclusive_write(path, payload):
                OutputCore.calls.append((Path(path), payload))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor_path = root / "floor.json"
            statement_path = root / "statement.txt"
            replay_path = root / "replay.json"
            floor_path.write_bytes(b"existing")
            with self.assertRaisesRegex(
                generalized.MintError, "refusing to overwrite existing output"
            ):
                generalized._write_v2_artifact_outputs(
                    output_core=OutputCore,
                    artifact={"artifact": True},
                    sidecar={"sidecar": True},
                    floor_path=floor_path,
                    statement_path=statement_path,
                    d165_replay_out=replay_path,
                )
            self.assertEqual(OutputCore.calls, [])
            self.assertFalse(statement_path.exists())
            self.assertFalse(replay_path.exists())

    def test_d165_output_writer_rolls_back_floor_and_statement_on_third_failure(
        self,
    ) -> None:
        class OutputCore:
            calls = []

            @staticmethod
            def render_single_count_statement(_artifact):
                return "single count\n"

            @staticmethod
            def _exclusive_write(path, payload):
                path = Path(path)
                OutputCore.calls.append(path)
                path.write_bytes(payload)
                if path.name == "replay.json":
                    raise OSError("fixture third-write failure")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor_path = root / "floor.json"
            statement_path = root / "statement.txt"
            replay_path = root / "replay.json"
            with self.assertRaisesRegex(OSError, "third-write failure"):
                generalized._write_v2_artifact_outputs(
                    output_core=OutputCore,
                    artifact={"artifact": True},
                    sidecar={"sidecar": True},
                    floor_path=floor_path,
                    statement_path=statement_path,
                    d165_replay_out=replay_path,
                )
            self.assertEqual(
                OutputCore.calls, [floor_path, statement_path, replay_path]
            )
            self.assertFalse(floor_path.exists())
            self.assertFalse(statement_path.exists())
            self.assertFalse(replay_path.exists())

    def test_d165_recomputation_census_checks_a_late_cell(self) -> None:
        gate = {
            "cell-0": SimpleNamespace(
                estimator_path="default", exact_widths_j=(1.0,)
            ),
            "cell-1": SimpleNamespace(
                estimator_path="common_mode",
                exact_widths_j=(2.0,),
                block_inputs=(),
            ),
        }
        observed = copy.deepcopy(gate)
        observed["cell-1"].exact_widths_j = (3.0,)
        with self.assertRaisesRegex(
            generalized.MintError,
            generalized.D165_REPLAY_RECOMPUTATION_DIVERGENCE,
        ):
            generalized._validate_v2_recomputation_census(gate, observed)

    def test_comparative_recomputation_captures_common_mode_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _path, _digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(root)
            common = inputs["synthetic-d117-floor-plan-0"].cells["decode"].comparative
            default = inputs["synthetic-d117-floor-plan-0"].cells["prefill"].comparative
            kwargs = {
                "core": generalized._fresh_original_core(),
                "runs_root": inputs["synthetic-d117-floor-plan-0"].evidence_root,
                "calibration_acceptance": inputs[
                    "synthetic-d117-floor-plan-0"
                ].calibration_acceptance,
                "calibration_acceptance_sha256": inputs[
                    "synthetic-d117-floor-plan-0"
                ].calibration_acceptance_sha256,
                "calibration_allowance_projection": inputs[
                    "synthetic-d117-floor-plan-0"
                ].calibration_allowance_projection
                or {},
                "declared_calibration_scope": "production_window",
                "calibration_ledger_snapshot": snapshot,
                "calibration_bracket_binding": inputs[
                    "synthetic-d117-floor-plan-0"
                ].bracket_binding,
            }
            with _mixed_common_mode_seams(inputs):
                common_record = generalized.mint_estimator.recompute_comparative_estimate(
                    comparative_component=common, **kwargs
                )
                default_record = generalized.mint_estimator.recompute_comparative_estimate(
                    comparative_component=default, **kwargs
                )
        self.assertEqual(common_record.estimator_path, "common_mode")
        self.assertEqual(len(common_record.block_inputs), len(common_record.comparative_blocks))
        self.assertIsInstance(common_record.calibration_bracket, dict)
        self.assertGreater(common_record.shared_edge_bound_s, 0.0)
        self.assertEqual(default_record.estimator_path, "default")
        self.assertIsNone(default_record.block_inputs)
        self.assertIsNone(default_record.calibration_bracket)
        self.assertIsNone(default_record.shared_edge_bound_s)

    def test_d165_sidecar_flag_preserves_floor_payload_bytes(self) -> None:
        class OutputCore:
            @staticmethod
            def render_single_count_statement(_artifact):
                return "single count\n"

            @staticmethod
            def _exclusive_write(path, payload):
                Path(path).write_bytes(payload)

            @classmethod
            def write_outputs_exclusive(cls, artifact, floor_path, statement_path):
                cls._exclusive_write(
                    floor_path,
                    (json.dumps(artifact, indent=2, sort_keys=True) + "\n").encode(),
                )
                cls._exclusive_write(
                    statement_path,
                    cls.render_single_count_statement(artifact).encode(),
                )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact = {"artifact": "unchanged"}
            OutputCore.write_outputs_exclusive(
                artifact, root / "legacy-floor.json", root / "legacy.txt"
            )
            generalized._write_v2_artifact_outputs(
                output_core=OutputCore,
                artifact=artifact,
                sidecar={"replay": True},
                floor_path=root / "sidecar-floor.json",
                statement_path=root / "sidecar.txt",
                d165_replay_out=root / "replay.json",
            )
            self.assertEqual(
                (root / "legacy-floor.json").read_bytes(),
                (root / "sidecar-floor.json").read_bytes(),
            )

    def test_spec_swap_refuses_before_any_estimator_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, inputs, snapshot = (
                freeze_mixed_estimator_v2_pinset(root)
            )
            pinset = load_json(path)
            plan_id = pinset["producer_plans"][0]["plan"]["plan_id"]
            producer_input = inputs[plan_id]
            cell = producer_input.cells["decode"]
            default_spec_cell = copy.deepcopy(cell.comparative.spec_cell)
            for key in ("estimator", "estimator_registration"):
                default_spec_cell.pop(key, None)
            attacked = replace(
                cell.comparative,
                spec_cell=default_spec_cell,
                spec_sha256="f" * 64,
            )
            inputs[plan_id] = replace(
                producer_input,
                cells={
                    **producer_input.cells,
                    "decode": replace(cell, comparative=attacked),
                },
            )
            out = root / "out"
            out.mkdir()
            with mock.patch.object(
                generalized.mint_estimator,
                "recompute_comparative_estimate",
                side_effect=AssertionError("estimator executed before spec pin"),
            ) as dispatch:
                with self.assertRaisesRegex(
                    generalized.MintError, "extraction spec sha256 mismatch"
                ):
                    generalized.mint_multi_cell_authenticated_artifact(
                        pinset_path=path,
                        pinset_sha256=file_sha256(path),
                        producer_inputs=inputs,
                        calibration_ledger_snapshot=snapshot,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                    )
            dispatch.assert_not_called()
            self.assertEqual(list(out.iterdir()), [])

            pinset["producer_plans"][0]["cells"][0]["comparative"][
                "extraction_spec_sha256"
            ] = "f" * 64
            repaired_report = copy.deepcopy(attacked.report)
            repaired_default_row = _production_report_cell(attacked)
            repaired_report["cells"] = [
                repaired_default_row
                if row["cell_id"] == attacked.calibration_cell_id
                else row
                for row in repaired_report["cells"]
            ]
            _reattach_producer_report(pinset, inputs, 0, repaired_report)
            _repair_v2_pinset_self_hashes(pinset)
            repaired_path, repaired_digest = write_pinset(root, pinset)
            with mock.patch.object(
                generalized.mint_estimator,
                "recompute_comparative_estimate",
                side_effect=AssertionError("estimator executed before inventory"),
            ) as dispatch:
                with self.assertRaisesRegex(
                    generalized.MintError, "extraction-spec inventory"
                ):
                    generalized.mint_multi_cell_authenticated_artifact(
                        pinset_path=repaired_path,
                        pinset_sha256=repaired_digest,
                        producer_inputs=inputs,
                        calibration_ledger_snapshot=snapshot,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                    )
            dispatch.assert_not_called()
            self.assertEqual(list(out.iterdir()), [])

    def test_report_estimator_vocabulary_injection_refuses_closed_profile(
        self,
    ) -> None:
        for injected_key in ("estimator", "estimator_registration"):
            with self.subTest(key=injected_key), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path, _digest, inputs, snapshot = (
                    freeze_mixed_estimator_v2_pinset(root)
                )
                pinset = load_json(path)
                plan_id = pinset["producer_plans"][0]["plan"]["plan_id"]
                report = copy.deepcopy(
                    inputs[plan_id].cells["decode"].comparative.report
                )
                if injected_key == "estimator":
                    report[injected_key] = (
                        detection_floor.COMMON_MODE_ESTIMATOR_ID
                    )
                else:
                    report["governance"][injected_key] = (
                        detection_floor.two_shared_edge_common_mode_registration()
                    )
                _reattach_producer_report(pinset, inputs, 0, report)
                attacked_path, attacked_digest = write_pinset(root, pinset)
                out = root / "out"
                out.mkdir()
                with mock.patch.object(
                    generalized.mint_estimator,
                    "recompute_comparative_estimate",
                    side_effect=AssertionError(
                        "estimator executed after report vocabulary injection"
                    ),
                ) as dispatch:
                    with self.assertRaisesRegex(
                        generalized.MintError,
                        "closed D-117 extraction report profile refused",
                    ):
                        generalized.mint_multi_cell_authenticated_artifact(
                            pinset_path=attacked_path,
                            pinset_sha256=attacked_digest,
                            producer_inputs=inputs,
                            calibration_ledger_snapshot=snapshot,
                            project_commit="0" * 40,
                            project_tree_state="clean",
                        )
                dispatch.assert_not_called()
                self.assertEqual(list(out.iterdir()), [])

    def test_opposite_estimator_widths_refuse_in_both_directions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, inputs, snapshot = (
                freeze_mixed_estimator_v2_pinset(root)
            )
            pinset = load_json(path)
            plan_id = pinset["producer_plans"][0]["plan"]["plan_id"]
            common_component = inputs[plan_id].cells["decode"].comparative
            report = copy.deepcopy(common_component.report)
            default_row = _production_report_cell(common_component)
            report["cells"] = [
                default_row
                if row["cell_id"] == common_component.calibration_cell_id
                else row
                for row in report["cells"]
            ]
            _reattach_producer_report(pinset, inputs, 0, report)
            attacked_path, attacked_digest = write_pinset(root, pinset)
            out = root / "common-spec-default-widths"
            out.mkdir()
            loaded = generalized.load_pinset(attacked_path, attacked_digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            attacked_producer = loaded.value["producer_plans"][0]
            attacked_input = inputs[plan_id]
            decode_pins = next(
                row for row in attacked_producer["cells"] if row["role"] == "decode"
            )
            attacked_component = attacked_input.cells["decode"].comparative
            default_core = generalized._fresh_original_core()
            default_blocks, default_deltas = default_core._comparative_blocks(
                attacked_component
            )
            default_estimate = default_core.comparative_false_effect_floor(
                default_deltas,
                admissible_half_widths_j=attacked_component.widths_j,
            )
            default_result = SimpleNamespace(
                estimator_path="default",
                comparative_blocks=tuple(default_blocks),
                estimate=default_estimate,
                exact_widths_j=tuple(default_estimate.admissible_half_widths_j),
                comparative_record=default_core.build_comparative_record(
                    default_estimate,
                    default_blocks,
                    consumption_semantics_id=(
                        attacked_component.consumption_semantics_id
                    ),
                    whole_window_drift_allowance=(
                        attacked_component.whole_window_drift_allowance
                    ),
                ),
            )
            with mock.patch.object(
                generalized.mint_estimator,
                "recompute_comparative_estimate",
                return_value=default_result,
            ):
                site_limited = generalized._v2_gate_postcollection(
                    producer=attacked_producer,
                    cell_pins=decode_pins,
                    cell_inputs=attacked_input.cells["decode"],
                    producer_inputs=attacked_input,
                    ledger_snapshot=snapshot,
                )
            self.assertEqual(site_limited.estimator_path, "default")
            with _mixed_common_mode_seams(inputs):
                with self.assertRaisesRegex(
                    generalized.MintError,
                    "widths differ exactly.*spec-selected estimator",
                ):
                    generalized.mint_multi_cell_authenticated_artifact(
                        pinset_path=attacked_path,
                        pinset_sha256=attacked_digest,
                        producer_inputs=inputs,
                        calibration_ledger_snapshot=snapshot,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                    )
            self.assertEqual(list(out.iterdir()), [])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root
            )
            pinset = load_json(path)
            plan_id = pinset["producer_plans"][0]["plan"]["plan_id"]
            producer_input = inputs[plan_id]
            decode = producer_input.cells["decode"]
            default_spec_cell = copy.deepcopy(decode.comparative.spec_cell)
            for key in ("estimator", "estimator_registration"):
                default_spec_cell.pop(key, None)
            default_spec = copy.deepcopy(decode.comparative.spec)
            target = next(
                index
                for index, row in enumerate(default_spec["cells"])
                if row["cell_id"] == default_spec_cell["cell_id"]
            )
            default_spec["cells"][target] = default_spec_cell
            changed_cells = {}
            for role, cell in producer_input.cells.items():
                comparative = cell.comparative
                if role == "decode":
                    comparative = replace(
                        comparative, spec_cell=default_spec_cell
                    )
                changed_cells[role] = replace(
                    cell,
                    absolute=replace(cell.absolute, spec=default_spec),
                    comparative=replace(comparative, spec=default_spec),
                )
            inputs[plan_id] = replace(
                producer_input,
                cells=changed_cells,
            )
            out = root / "default-spec-common-widths"
            out.mkdir()
            with self.assertRaisesRegex(
                generalized.MintError,
                "widths differ exactly.*spec-selected estimator",
            ):
                generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=path,
                    pinset_sha256=digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )
            self.assertEqual(list(out.iterdir()), [])

    def test_report_and_u10_repair_cannot_bypass_raw_evidence_equality(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, original_digest, inputs, snapshot = (
                freeze_synthetic_v2_pinset(root)
            )
            pinset = load_json(path)
            plan_id = pinset["producer_plans"][0]["plan"]["plan_id"]
            component = inputs[plan_id].cells["decode"].comparative
            report = copy.deepcopy(component.report)
            target = next(
                row
                for row in report["cells"]
                if row["cell_id"] == component.calibration_cell_id
            )
            forged = target["floor"]["drift_widened_guarded_floor_j"] + 1.0
            target["floor"]["drift_widened_guarded_floor_j"] = forged
            target["operative_floor_j"] = forged
            _reattach_producer_report(pinset, inputs, 0, report)
            producer = pinset["producer_plans"][0]
            producer["component_artifact"]["sha256"] = "e" * 64
            pinset["aggregate"]["component_artifacts"][0]["sha256"] = "e" * 64
            _repair_v2_pinset_self_hashes(pinset)
            attacked_path, attacked_digest = write_pinset(root, pinset)
            self.assertNotEqual(attacked_digest, original_digest)
            out = root / "out"
            out.mkdir()
            with mock.patch.object(
                generalized, "_mint_v2_cell_artifact", wraps=(
                    generalized._mint_v2_cell_artifact
                )
            ) as construction:
                with self.assertRaisesRegex(
                    generalized.MintError,
                    "report cell floor differs from authenticated comparative",
                ):
                    generalized.mint_multi_cell_authenticated_artifact(
                        pinset_path=attacked_path,
                        pinset_sha256=attacked_digest,
                        producer_inputs=inputs,
                        calibration_ledger_snapshot=snapshot,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                    )
            construction.assert_not_called()
            self.assertEqual(list(out.iterdir()), [])

    def test_postcollection_common_mode_width_type_and_one_ulp_gates(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root
            )
            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            producer = loaded.value["producer_plans"][0]
            producer_input = inputs[producer["plan"]["plan_id"]]
            pins = next(row for row in producer["cells"] if row["role"] == "decode")
            decode = producer_input.cells["decode"]
            original_width = decode.comparative.cell["floor"][
                "admissible_half_widths_j"
            ][0]
            attacks = {
                "one_ulp_downward": math.nextafter(original_width, -math.inf),
                "string": str(original_width),
                "bool": True,
            }
            for label, attacked_width in attacks.items():
                with self.subTest(label=label):
                    attacked_cell = copy.deepcopy(decode.comparative.cell)
                    attacked_cell["floor"]["admissible_half_widths_j"][0] = (
                        attacked_width
                    )
                    attacked_inputs = replace(
                        decode,
                        comparative=replace(
                            decode.comparative,
                            cell=attacked_cell,
                        ),
                    )
                    with (
                        _mixed_common_mode_seams(inputs),
                        self.assertRaisesRegex(
                            generalized.MintError,
                            "widths differ exactly.*spec-selected estimator",
                        ),
                    ):
                        generalized._v2_gate_postcollection(
                            producer=producer,
                            cell_pins=pins,
                            cell_inputs=attacked_inputs,
                            producer_inputs=producer_input,
                            ledger_snapshot=snapshot,
                        )
                    self.assertFalse((root / "floor.json").exists())
                    self.assertFalse((root / "single-count.txt").exists())

    def test_site_limited_postcollection_default_crosswire_is_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root
            )

            def default_only_recomputation(**kwargs):
                core = kwargs["core"]
                component = kwargs["comparative_component"]
                blocks, deltas = core._comparative_blocks(component)
                estimate = core.comparative_false_effect_floor(
                    deltas,
                    admissible_half_widths_j=component.widths_j,
                )
                record = core.build_comparative_record(
                    estimate,
                    blocks,
                    consumption_semantics_id=component.consumption_semantics_id,
                    whole_window_drift_allowance=(
                        component.whole_window_drift_allowance
                    ),
                )
                return SimpleNamespace(
                    estimator_path="default",
                    comparative_blocks=tuple(blocks),
                    estimate=estimate,
                    exact_widths_j=tuple(estimate.admissible_half_widths_j),
                    comparative_record=record,
                )

            out = root / "out"
            out.mkdir()
            with mock.patch.object(
                generalized.mint_estimator,
                "recompute_comparative_estimate",
                side_effect=default_only_recomputation,
            ) as crosswired:
                with self.assertRaisesRegex(
                    generalized.MintError,
                    "widths differ exactly.*spec-selected estimator",
                ):
                    generalized.mint_multi_cell_authenticated_artifact(
                        pinset_path=path,
                        pinset_sha256=digest,
                        producer_inputs=inputs,
                        calibration_ledger_snapshot=snapshot,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                    )
            self.assertGreater(crosswired.call_count, 0)
            self.assertEqual(list(out.iterdir()), [])

    def test_site_limited_postcollection_common_crosswire_is_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root
            )
            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            producer = loaded.value["producer_plans"][0]
            plan_id = producer["plan"]["plan_id"]
            producer_input = inputs[plan_id]
            decode = producer_input.cells["decode"]
            pins = next(row for row in producer["cells"] if row["role"] == "decode")
            with _mixed_common_mode_seams(inputs):
                common_result = generalized.mint_estimator.recompute_comparative_estimate(
                    core=generalized._fresh_original_core(),
                    comparative_component=decode.comparative,
                    runs_root=producer_input.evidence_root,
                    calibration_acceptance=producer_input.calibration_acceptance,
                    calibration_acceptance_sha256=(
                        producer_input.calibration_acceptance_sha256
                    ),
                    calibration_allowance_projection=(
                        producer_input.calibration_allowance_projection or {}
                    ),
                    declared_calibration_scope="production_window",
                    calibration_ledger_snapshot=snapshot,
                    calibration_bracket_binding=producer_input.bracket_binding,
                )
            default_spec_cell = copy.deepcopy(decode.comparative.spec_cell)
            for key in ("estimator", "estimator_registration"):
                default_spec_cell.pop(key, None)
            attacked_decode = replace(
                decode,
                comparative=replace(
                    decode.comparative,
                    spec_cell=default_spec_cell,
                ),
            )
            with self.assertRaisesRegex(
                generalized.MintError,
                "widths differ exactly.*spec-selected estimator",
            ):
                generalized._v2_gate_postcollection(
                    producer=producer,
                    cell_pins=pins,
                    cell_inputs=attacked_decode,
                    producer_inputs=producer_input,
                    ledger_snapshot=snapshot,
                )

            # Deliberately limit this site to the common estimator result.
            # It accepts common-shaped widths under the default selector.
            with mock.patch.object(
                generalized.mint_estimator,
                "recompute_comparative_estimate",
                return_value=common_result,
            ):
                accepted = generalized._v2_gate_postcollection(
                    producer=producer,
                    cell_pins=pins,
                    cell_inputs=attacked_decode,
                    producer_inputs=producer_input,
                    ledger_snapshot=snapshot,
                )
            self.assertEqual(accepted.estimator_path, "common_mode")
            self.assertFalse((root / "floor.json").exists())
            self.assertFalse((root / "single-count.txt").exists())

    def test_site_limited_construction_default_crosswire_is_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root
            )
            original = generalized._mint_v2_cell_artifact
            crossed = []

            def construction_crosswire(**kwargs):
                recomputation = kwargs["recomputation"]
                if recomputation.estimator_path == "common_mode":
                    crossed.append(kwargs["cell_pins"]["cell_id"])
                    core = kwargs["core"]
                    component = kwargs["comparative"]
                    blocks, deltas = core._comparative_blocks(component)
                    estimate = core.comparative_false_effect_floor(
                        deltas,
                        admissible_half_widths_j=component.widths_j,
                    )
                    recomputation = generalized.V2CellRecomputation(
                        estimator_path="default",
                        comparative_blocks=tuple(blocks),
                        comparative_estimate=estimate,
                        comparative_widths_j=tuple(
                            estimate.admissible_half_widths_j
                        ),
                        comparative_record=core.build_comparative_record(
                            estimate,
                            blocks,
                            consumption_semantics_id=(
                                component.consumption_semantics_id
                            ),
                            whole_window_drift_allowance=(
                                component.whole_window_drift_allowance
                            ),
                        ),
                    )
                return original(**{**kwargs, "recomputation": recomputation})

            out = root / "out"
            out.mkdir()
            with (
                _mixed_common_mode_seams(inputs),
                mock.patch.object(
                    generalized,
                    "_mint_v2_cell_artifact",
                    side_effect=construction_crosswire,
                ),
            ):
                with self.assertRaises(generalized.MintError):
                    generalized.mint_multi_cell_authenticated_artifact(
                        pinset_path=path,
                        pinset_sha256=digest,
                        producer_inputs=inputs,
                        calibration_ledger_snapshot=snapshot,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                    )
            self.assertEqual(crossed, ["cell-0-decode", "cell-1-decode"])
            self.assertEqual(list(out.iterdir()), [])

    def test_construction_frozen_guard_catches_both_crosswire_directions(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root
            )
            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            producer = loaded.value["producer_plans"][0]
            producer_input = inputs[producer["plan"]["plan_id"]]
            pins_by_role = {row["role"]: row for row in producer["cells"]}
            with _mixed_common_mode_seams(inputs):
                recomputations = {
                    role: generalized._v2_gate_postcollection(
                        producer=producer,
                        cell_pins=pins_by_role[role],
                        cell_inputs=producer_input.cells[role],
                        producer_inputs=producer_input,
                        ledger_snapshot=snapshot,
                    )
                    for role in ("decode", "prefill")
                }
            crosswired_widths = {
                "decode": tuple(
                    producer_input.cells["decode"].comparative.widths_j
                ),
                "prefill": recomputations["decode"].comparative_widths_j,
            }
            for role in ("decode", "prefill"):
                with self.subTest(role=role):
                    recomputation = recomputations[role]
                    cell_inputs = producer_input.cells[role]
                    core = generalized._configured_core(
                        generalized._v2_mint_pinset(
                            producer, pins_by_role[role]
                        ),
                        pinset_path=path,
                        expected_pinset_sha256=digest,
                    )
                    blocks, deltas = core._comparative_blocks(
                        cell_inputs.comparative
                    )
                    crossed_estimate = core.comparative_false_effect_floor(
                        deltas,
                        admissible_half_widths_j=crosswired_widths[role],
                    )
                    record = core.build_comparative_record(
                        crossed_estimate,
                        blocks,
                        consumption_semantics_id=(
                            cell_inputs.comparative.consumption_semantics_id
                        ),
                        whole_window_drift_allowance=(
                            cell_inputs.comparative.whole_window_drift_allowance
                        ),
                    )
                    attacked = replace(
                        recomputation,
                        comparative_record=record,
                    )
                    call = {
                        "core": core,
                        "producer": producer,
                        "cell_pins": pins_by_role[role],
                        "plan": producer_input.plan,
                        "project_commit": "0" * 40,
                        "project_tree_state": "clean",
                        "origin_main_contains_head": True,
                        "head_pin_commit_contained_in_origin_main": True,
                        "absolute": cell_inputs.absolute,
                        "comparative": cell_inputs.comparative,
                        "recomputation": attacked,
                        "calibration_ledger_snapshot": snapshot,
                    }
                    with self.assertRaisesRegex(
                        generalized.MintError,
                        "frozen v2 comparative recomputation changed",
                    ):
                        generalized._mint_v2_cell_artifact(**call)

                    # Deliberately disable only the frozen-width guard input.
                    # The crosswired record then constructs, demonstrating
                    # that the guard is the site-local refusal being tested.
                    site_limited = replace(
                        attacked,
                        comparative_widths_j=tuple(crosswired_widths[role]),
                    )
                    constructed = generalized._mint_v2_cell_artifact(
                        **{**call, "recomputation": site_limited}
                    )
                    self.assertIsInstance(constructed, dict)
            self.assertFalse((root / "floor.json").exists())
            self.assertFalse((root / "single-count.txt").exists())

    def test_site_limited_final_binder_default_crosswire_is_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, inputs, snapshot = freeze_mixed_estimator_v2_pinset(
                root
            )
            with _mixed_common_mode_seams(inputs):
                artifact = generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=path,
                    pinset_sha256=digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )
            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            producer = loaded.value["producer_plans"][0]
            pins = producer["cells"][0]
            producer_input = inputs[producer["plan"]["plan_id"]]
            component = copy.deepcopy(dict(artifact))
            component["cells"] = [copy.deepcopy(artifact["cells"][0])]
            component["transport_groups"] = [
                copy.deepcopy(artifact["transport_groups"][0])
            ]
            core = generalized._configured_core(
                generalized._v2_mint_pinset(producer, pins),
                pinset_path=path,
                expected_pinset_sha256=digest,
            )
            default_widths = list(
                producer_input.cells["decode"].comparative.widths_j
            )

            def default_width_binder(candidate, *_args, **_kwargs):
                observed = candidate["cells"][0]["comparative"][
                    "admissible_half_widths_j"
                ]
                if observed != default_widths:
                    raise core.MintError(
                        "fixture: artifact widths differ from authenticated source bytes"
                    )
                return {
                    "absolute": ("verified-a",),
                    "comparative": ("verified-b",),
                }

            core.bind_floor_artifact_evidence = mock.Mock(
                side_effect=default_width_binder
            )
            kwargs = {
                "core": core,
                "artifact": component,
                "floor_path": root / "not-written.json",
                "evidence_roots": {
                    producer["evidence_root_id"]: producer_input.evidence_root
                },
                "strict_validator": lambda _path, _strict: [],
                "comparative_component": producer_input.cells[
                    "decode"
                ].comparative,
                "runs_root": producer_input.evidence_root,
                "calibration_acceptance": producer_input.calibration_acceptance,
                "calibration_acceptance_sha256": (
                    producer_input.calibration_acceptance_sha256
                ),
                "calibration_allowance_projection": (
                    producer_input.calibration_allowance_projection or {}
                ),
                "declared_calibration_scope": "production_window",
                "calibration_ledger_snapshot": snapshot,
                "calibration_bracket_binding": producer_input.bracket_binding,
            }
            with _mixed_common_mode_seams(inputs):
                generalized.mint_estimator.bind_v2_floor_artifact_evidence(
                    **kwargs
                )
            with self.assertRaisesRegex(
                core.MintError, "artifact widths differ"
            ):
                core.bind_floor_artifact_evidence(
                    component,
                    root / "not-written.json",
                    kwargs["evidence_roots"],
                    strict_validator=kwargs["strict_validator"],
                    calibration_ledger_snapshot=snapshot,
                    calibration_bracket_binding=producer_input.bracket_binding,
                )
            self.assertFalse((root / "not-written.json").exists())

            manifest_path = root / "manifest.json"
            head_path = root / "ledger.head.json"
            head_path.write_text("{}\n", encoding="utf-8")
            manifest = {"calibration_ledger_head_pin": str(head_path)}
            evidence_roots = {
                row["evidence_root_id"]: inputs[
                    row["plan"]["plan_id"]
                ].evidence_root
                for row in loaded.value["producer_plans"]
            }
            original_core_loader = generalized._fresh_original_core
            write_calls = 0

            def load_crosswired_core():
                loaded_core = original_core_loader()

                def default_binder(artifact_value, *_args, **_kwargs):
                    widths = artifact_value["cells"][0]["comparative"][
                        "admissible_half_widths_j"
                    ]
                    if widths[0] < 1.0:
                        raise loaded_core.MintError(
                            "fixture: artifact widths differ from "
                            "authenticated source bytes"
                        )
                    return {}

                def forbidden_write(*_args, **_kwargs):
                    nonlocal write_calls
                    write_calls += 1

                loaded_core.bind_floor_artifact_evidence = default_binder
                loaded_core.write_outputs_exclusive = forbidden_write
                return loaded_core

            def final_site_default_only(**site_kwargs):
                return site_kwargs["core"].bind_floor_artifact_evidence(
                    site_kwargs["artifact"],
                    site_kwargs["floor_path"],
                    site_kwargs["evidence_roots"],
                    strict_validator=site_kwargs["strict_validator"],
                    calibration_ledger_snapshot=site_kwargs[
                        "calibration_ledger_snapshot"
                    ],
                    calibration_bracket_binding=site_kwargs[
                        "calibration_bracket_binding"
                    ],
                )

            floor_path = root / "crosswired-floor.json"
            statement_path = root / "crosswired-single-count.txt"
            replay_path = root / "crosswired-replay.json"
            with (
                _mixed_common_mode_seams(inputs),
                mock.patch.object(
                    generalized,
                    "_actual_v2_git_state",
                    return_value=("0" * 40, True),
                ),
                mock.patch.object(
                    generalized,
                    "_load_v2_input_manifest",
                    return_value=manifest,
                ),
                mock.patch.object(
                    generalized,
                    "_authenticate_v2_inputs",
                    return_value=(inputs, evidence_roots, snapshot),
                ),
                mock.patch.object(
                    generalized,
                    "_head_pin_commit_containment_in_origin_main",
                    return_value=True,
                ),
                mock.patch.object(
                    generalized,
                    "_fresh_original_core",
                    side_effect=load_crosswired_core,
                ),
                mock.patch.object(
                    generalized.mint_estimator,
                    "bind_v2_floor_artifact_evidence",
                    side_effect=final_site_default_only,
                ) as final_site,
            ):
                with self.assertRaisesRegex(
                    generalized.MintError, "artifact widths differ"
                ):
                    generalized.mint_multi_cell_floor_artifact(
                        pinset_path=path,
                        pinset_sha256=digest,
                        input_manifest_path=manifest_path,
                        floor_path=floor_path,
                        statement_path=statement_path,
                        project_commit="0" * 40,
                        project_tree_state="clean",
                        strict_validator=lambda _path, _strict: [],
                        d165_replay_out=replay_path,
                    )
            self.assertEqual(final_site.call_count, 1)
            self.assertEqual(write_calls, 0)
            self.assertFalse(floor_path.exists())
            self.assertFalse(statement_path.exists())
            self.assertFalse(replay_path.exists())

    def test_all_three_site_refusals_leave_outputs_absent(self) -> None:
        """Postcollection, frozen construction, and binding precede writing."""

        for refusal_site in ("postcollection", "construction", "binding"):
            with self.subTest(refusal_site=refusal_site):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    path, digest, inputs, snapshot = (
                        freeze_mixed_estimator_v2_pinset(root)
                    )
                    manifest_path = root / "manifest.json"
                    head_path = root / "ledger.head.json"
                    head_path.write_text("{}\n", encoding="utf-8")
                    manifest = {"calibration_ledger_head_pin": str(head_path)}
                    floor_path = root / "floor.json"
                    statement_path = root / "single-count.txt"
                    evidence_roots = {
                        producer["evidence_root_id"]: inputs[
                            producer["plan"]["plan_id"]
                        ].evidence_root
                        for producer in load_json(path)["producer_plans"]
                    }
                    original_core_loader = generalized._fresh_original_core
                    original_construction = generalized._mint_v2_cell_artifact
                    write_calls = 0

                    def load_core():
                        core = original_core_loader()

                        def forbidden_write(*_args, **_kwargs):
                            nonlocal write_calls
                            write_calls += 1

                        core.write_outputs_exclusive = forbidden_write
                        return core

                    def frozen_guard_attack(**kwargs):
                        recomputation = kwargs["recomputation"]
                        record = copy.deepcopy(dict(recomputation.comparative_record))
                        widths = record["admissible_half_widths_j"]
                        widths[0] = math.nextafter(widths[0], math.inf)
                        return original_construction(
                            **{
                                **kwargs,
                                "recomputation": replace(
                                    recomputation,
                                    comparative_record=record,
                                ),
                            }
                        )

                    site_patch = {
                        "postcollection": mock.patch.object(
                            generalized,
                            "_v2_gate_postcollection",
                            side_effect=generalized.MintError(
                                "fixture postcollection refusal"
                            ),
                        ),
                        "construction": mock.patch.object(
                            generalized,
                            "_mint_v2_cell_artifact",
                            side_effect=frozen_guard_attack,
                        ),
                        "binding": mock.patch.object(
                            generalized.mint_estimator,
                            "bind_v2_floor_artifact_evidence",
                            side_effect=generalized.MintError(
                                "fixture binding refusal"
                            ),
                        ),
                    }[refusal_site]
                    with (
                        _mixed_common_mode_seams(inputs),
                        mock.patch.object(
                            generalized,
                            "_actual_v2_git_state",
                            return_value=("0" * 40, True),
                        ),
                        mock.patch.object(
                            generalized,
                            "_load_v2_input_manifest",
                            return_value=manifest,
                        ),
                        mock.patch.object(
                            generalized,
                            "_authenticate_v2_inputs",
                            return_value=(inputs, evidence_roots, snapshot),
                        ),
                        mock.patch.object(
                            generalized,
                            "_head_pin_commit_containment_in_origin_main",
                            return_value=True,
                        ),
                        mock.patch.object(
                            generalized,
                            "_fresh_original_core",
                            side_effect=load_core,
                        ),
                        site_patch,
                        self.assertRaises(generalized.MintError),
                    ):
                        generalized.mint_multi_cell_floor_artifact(
                            pinset_path=path,
                            pinset_sha256=digest,
                            input_manifest_path=manifest_path,
                            floor_path=floor_path,
                            statement_path=statement_path,
                            project_commit="0" * 40,
                            project_tree_state="clean",
                            strict_validator=lambda _path, _strict: [],
                        )
                    self.assertEqual(write_calls, 0)
                    self.assertFalse(floor_path.exists())
                    self.assertFalse(statement_path.exists())

    def test_v2_mint_recomputes_rendering_but_never_fills_pins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path, digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(Path(tmp))
            )
            artifact = generalized.mint_multi_cell_authenticated_artifact(
                pinset_path=path,
                pinset_sha256=digest,
                producer_inputs=inputs,
                calibration_ledger_snapshot=ledger_snapshot,
                project_commit="0" * 40,
                project_tree_state="clean",
            )
        self.assertEqual(len(artifact["cells"]), 4)
        self.assertEqual(
            artifact["provenance"]["assurance"],
            generalized.V2_ASSURANCE_PROFILE,
        )

    def test_v2_assurance_and_git_containment_are_required_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path, digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(Path(tmp))
            )
            artifact = generalized.mint_multi_cell_authenticated_artifact(
                pinset_path=path,
                pinset_sha256=digest,
                producer_inputs=inputs,
                calibration_ledger_snapshot=ledger_snapshot,
                project_commit="0" * 40,
                project_tree_state="clean",
            )
            for field in ("assurance",):
                with self.subTest(field=field):
                    attacked = copy.deepcopy(artifact)
                    attacked["provenance"].pop(field)
                    errors = generalized.validate_floor_artifact(
                        artifact=attacked,
                        pinset_path=path,
                        pinset_sha256=digest,
                    )
                    self.assertTrue(
                        any("assurance" in error for error in errors), errors
                    )
            for containment_field in (
                "mint_commit_contained_in_origin_main",
                "head_pin_commit_contained_in_origin_main",
            ):
                with self.subTest(containment_field=containment_field):
                    unknown = copy.deepcopy(artifact)
                    unknown["provenance"]["implementation"][
                        containment_field
                    ] = None
                    self.assertEqual(
                        generalized.validate_floor_artifact(
                            artifact=unknown,
                            pinset_path=path,
                            pinset_sha256=digest,
                        ),
                        [],
                    )
                    attacked = copy.deepcopy(artifact)
                    attacked["provenance"]["implementation"].pop(
                        containment_field
                    )
                    errors = generalized.validate_floor_artifact(
                        artifact=attacked,
                        pinset_path=path,
                        pinset_sha256=digest,
                    )
                    self.assertTrue(
                        any(containment_field in error for error in errors),
                        errors,
                    )

    def test_actual_git_state_refuses_dirty_tree_and_records_containment(self) -> None:
        head = "a" * 40
        result = lambda returncode=0, stdout="": SimpleNamespace(
            returncode=returncode, stdout=stdout, stderr=""
        )
        with mock.patch.object(
            generalized.subprocess,
            "run",
            side_effect=(
                result(stdout=head + "\n"),
                result(stdout=" M evidence.json\n"),
            ),
        ):
            with self.assertRaisesRegex(
                generalized.MintError, "clean Git working tree"
            ):
                generalized._actual_v2_git_state()

        with mock.patch.object(
            generalized.subprocess,
            "run",
            side_effect=(
                result(stdout=head + "\n"),
                result(),
                result(stdout="b" * 40 + "\n"),
                result(returncode=1),
            ),
        ):
            self.assertEqual(
                generalized._actual_v2_git_state(),
                (head, False),
            )

        head_pin_path = REPO_ROOT / "configs" / "calibration_ledger.head.json"
        head_pin_commit = "c" * 40
        with mock.patch.object(
            generalized.subprocess,
            "run",
            side_effect=(
                result(stdout="b" * 40 + "\n"),
                result(stdout=head_pin_commit + "\n"),
                result(returncode=0),
            ),
        ) as run:
            self.assertTrue(
                generalized._head_pin_commit_containment_in_origin_main(
                    head_pin_path
                )
            )
            self.assertEqual(
                run.call_args_list[1].args[0],
                (
                    "git",
                    "-C",
                    str(REPO_ROOT),
                    "log",
                    "-1",
                    "--format=%H",
                    "--",
                    "configs/calibration_ledger.head.json",
                ),
            )

        with mock.patch.object(
            generalized,
            "_actual_v2_git_state",
            return_value=(head, True),
        ):
            with self.assertRaisesRegex(
                generalized.MintError, "claimed project commit differs"
            ):
                generalized.mint_multi_cell_floor_artifact(
                    pinset_path=Path("unreached-pinset.json"),
                    pinset_sha256="0" * 64,
                    input_manifest_path=Path("unreached-inputs.json"),
                    floor_path=Path("unreached-floor.json"),
                    statement_path=Path("unreached-statement.txt"),
                    project_commit="c" * 40,
                    project_tree_state="clean",
                    strict_validator=lambda _path, _strict: [],
                )

    def test_all_v2_json_routes_reject_duplicate_and_nonfinite_values(self) -> None:
        for label, raw, message in (
            ("duplicate", b'{"x": 1, "x": 2}', "duplicate JSON key"),
            ("nonfinite", b'{"x": NaN}', "non-finite JSON number"),
            (
                "overflow",
                b'{"nested": {"x": 1e999}}',
                "non-finite JSON number '1e999'",
            ),
        ):
            with self.subTest(label=label):
                with self.assertRaisesRegex(generalized.MintError, message):
                    generalized._strict_json_value(raw, "authenticated input")
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "manifest.json"
                    path.write_bytes(raw)
                    with self.assertRaisesRegex(
                        generalized.MintError, message
                    ):
                        generalized._load_v2_input_manifest(path)

    def test_each_genuine_source_mutation_has_a_domain_specific_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path, digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(Path(tmp))
            )
            plan_id = next(iter(inputs))
            source = inputs[plan_id]

            def with_decode_cell(
                updated: generalized.V2CellComponents,
            ) -> dict[str, generalized.V2ProducerInputs]:
                return {
                    **inputs,
                    plan_id: replace(
                        source,
                        cells={**source.cells, "decode": updated},
                    ),
                }

            decode = source.cells["decode"]
            mutated_member = replace(
                decode.absolute.members[0],
                metric_value_j=decode.absolute.members[0].metric_value_j + 1.0,
            )
            member_component = replace(
                decode.absolute,
                members=(mutated_member, *decode.absolute.members[1:]),
            )
            basis_component = replace(
                decode.absolute,
                whole_window_evaluation_basis_sha256="f" * 64,
            )
            report_component = replace(
                decode.absolute,
                report_sha256="f" * 64,
            )
            report_comparative = replace(
                decode.comparative,
                report_sha256="f" * 64,
            )
            bad_ledger_values = dict(vars(ledger_snapshot))
            bad_ledger_values["head_digest"] = "f" * 64
            cases = (
                (
                    "acceptance",
                    {
                        **inputs,
                        plan_id: replace(
                            source, calibration_acceptance_sha256="f" * 64
                        ),
                    },
                    ledger_snapshot,
                    "calibration acceptance evidence mismatch",
                ),
                (
                    "binding",
                    {
                        **inputs,
                        plan_id: replace(
                            source, bracket_binding_sha256="f" * 64
                        ),
                    },
                    ledger_snapshot,
                    "bracket_binding_sha256 mismatch",
                ),
                (
                    "verdict-basis",
                    with_decode_cell(
                        replace(decode, absolute=basis_component)
                    ),
                    ledger_snapshot,
                    (
                        r"producer\[0\]\.decode\.absolute: "
                        r"evaluation basis sha256 mismatch"
                    ),
                ),
                (
                    "member-bytes",
                    with_decode_cell(
                        replace(decode, absolute=member_component)
                    ),
                    ledger_snapshot,
                    "report cell floor differs from authenticated absolute member evidence",
                ),
                (
                    "report-bytes",
                    with_decode_cell(
                        replace(
                            decode,
                            absolute=report_component,
                            comparative=report_comparative,
                        )
                    ),
                    ledger_snapshot,
                    "extraction_report_sha256 mismatch",
                ),
                (
                    "ledger-head",
                    inputs,
                    SimpleNamespace(**bad_ledger_values),
                    "terminal_ledger_head_sha256 mismatch",
                ),
            )
            for label, candidate_inputs, candidate_ledger, message in cases:
                with self.subTest(label=label):
                    with self.assertRaisesRegex(generalized.MintError, message):
                        generalized.mint_multi_cell_authenticated_artifact(
                            pinset_path=path,
                            pinset_sha256=digest,
                            producer_inputs=candidate_inputs,
                            calibration_ledger_snapshot=candidate_ledger,
                            project_commit="0" * 40,
                            project_tree_state="clean",
                        )

    def test_fabricated_postcollection_pins_refuse_after_self_hash_repair(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(root)
            )
            fabricated = load_json(path)
            custody_hashes = (
                "pre_receipt_sha256",
                "pre_content_sha256",
                "post_receipt_sha256",
                "post_content_sha256",
                "bracket_binding_sha256",
                "terminal_ledger_head_sha256",
                "extraction_report_sha256",
            )
            for producer_index, producer in enumerate(
                fabricated["producer_plans"]
            ):
                for cell in producer["cells"]:
                    post = cell["postcollection"]
                    for hash_index, field in enumerate(custody_hashes):
                        post[field] = format(
                            producer_index * len(custody_hashes)
                            + hash_index
                            + 1,
                            "x",
                        ) * 64
                    post["observed_drift_s"] = "0.012000"
                    post["applied_allowance_s"] = "0.012000"
            _repair_v2_pinset_self_hashes(fabricated)
            candidate_path, candidate_digest = write_pinset(root, fabricated)
            with self.assertRaisesRegex(
                generalized.MintError,
                "postcollection_evidence_mismatch",
            ):
                generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=candidate_path,
                    pinset_sha256=candidate_digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=ledger_snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

    def test_floor_rendering_and_extraction_record_mismatches_refuse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(root)
            )
            source = load_json(path)
            for field, replacement, message in (
                (
                    "absolute_floor_six_decimal",
                    "6.294381",
                    r"absolute_floor\.six_decimal must equal the \.6f rendering",
                ),
                (
                    "comparative_floor_six_decimal",
                    "13.998036",
                    r"comparative_floor\.six_decimal must equal the \.6f rendering",
                ),
                (
                    "operative_floor_six_decimal",
                    "13.998036",
                    r"operative_floor\.six_decimal must equal the \.6f rendering",
                ),
                (
                    "absolute_floor_full_precision",
                    "6.294380135190099",
                    "absolute_floor_full_precision mismatch",
                ),
            ):
                with self.subTest(field=field):
                    candidate = copy.deepcopy(source)
                    candidate["producer_plans"][0]["cells"][0][
                        "postcollection"
                    ][field] = replacement
                    _repair_v2_pinset_self_hashes(candidate)
                    candidate_path, candidate_digest = write_pinset(
                        root, candidate
                    )
                    with self.assertRaisesRegex(
                        generalized.MintError,
                        message,
                    ):
                        generalized.mint_multi_cell_authenticated_artifact(
                            pinset_path=candidate_path,
                            pinset_sha256=candidate_digest,
                            producer_inputs=inputs,
                            calibration_ledger_snapshot=ledger_snapshot,
                            project_commit="0" * 40,
                            project_tree_state="clean",
                        )


    def test_verdict_bracket_refuses_repin_to_earlier_authentic_session(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pinset, inputs, original_snapshot = synthetic_v2_fixture()
            producer = pinset["producer_plans"][0]
            plan_id = producer["plan"]["plan_id"]
            original = inputs[plan_id]

            # The fixture's original finalized session becomes the authentic
            # earlier window.  Append a second finalized session for the same
            # plan/root, and make only that later session verdict-owned.
            later_binding, later_receipts, later_observations, later_session = (
                _synthetic_bracket_evidence(
                    2,
                    plan_id=plan_id,
                    plan_sha256=producer["plan"]["sha256"],
                    evidence_root_id=producer["evidence_root_id"],
                    runs_root=original.evidence_root,
                    sequence_start=len(original_snapshot.receipts) + 1,
                )
            )
            receipts = (*original_snapshot.receipts, *later_receipts)
            sessions = dict(original_snapshot.bracket_session_by_id)
            sessions[later_session.session_id] = later_session
            snapshot = SimpleNamespace(
                **{
                    **vars(original_snapshot),
                    "receipts": receipts,
                    "observations": (
                        *original_snapshot.observations,
                        *later_observations,
                    ),
                    "bracket_session_by_id": sessions,
                    "head_sequence": len(receipts),
                    "head_digest": later_observations[1].receipt_digest,
                }
            )
            later_verdict_bracket = _synthetic_verdict_bracket(
                later_observations
            )
            correct_cells = {
                role: generalized.V2CellComponents(
                    absolute=replace(
                        cell.absolute,
                        whole_window_calibration_bracket=later_verdict_bracket,
                    ),
                    comparative=replace(
                        cell.comparative,
                        whole_window_calibration_bracket=later_verdict_bracket,
                    ),
                    allowed_consumer_condition_families=(
                        cell.allowed_consumer_condition_families
                    ),
                )
                for role, cell in original.cells.items()
            }
            later_binding_sha256 = _fixture_artifact_sha256(later_binding)
            later_projection = {
                **generalized.issued_calibration_allowance_projection(
                    original.calibration_acceptance,
                    pre_exact_bound_lexeme_s=(
                        later_observations[0].exact_bound_lexeme_s
                    ),
                    post_exact_bound_lexeme_s=(
                        later_observations[1].exact_bound_lexeme_s
                    ),
                ),
                "allowance_rule": generalized.allowance_rule_for(
                    original.calibration_acceptance["acceptance_id"]
                ),
            }
            correct = replace(
                original,
                cells=correct_cells,
                bracket_binding=later_binding,
                bracket_binding_sha256=later_binding_sha256,
                authenticated_pre_observation=later_observations[0],
                authenticated_post_observation=later_observations[1],
                calibration_allowance_projection=later_projection,
            )
            correct_inputs = {**inputs, plan_id: correct}
            for cell_pin in producer["cells"]:
                role_cell = correct_cells[cell_pin["role"]]
                cell_pin["postcollection"] = _v2_postcollection(
                    role_cell.absolute,
                    role_cell.comparative,
                    acceptance_id=correct.calibration_acceptance["acceptance_id"],
                    bracket_binding=later_binding,
                    bracket_binding_sha256=later_binding_sha256,
                    extraction_report_sha256=(
                        role_cell.absolute.report_sha256
                    ),
                )
            for producer_row in pinset["producer_plans"]:
                for cell_pin in producer_row["cells"]:
                    cell_pin["postcollection"][
                        "terminal_ledger_head_sha256"
                    ] = snapshot.head_digest
            for producer_row, aggregate_row, component_sha256 in zip(
                pinset["producer_plans"],
                pinset["aggregate"]["component_artifacts"],
                SYNTHETIC_COMPONENT_SHA256S,
            ):
                producer_row["component_artifact"]["sha256"] = component_sha256
                aggregate_row["sha256"] = component_sha256
            _repair_v2_pinset_self_hashes(pinset)
            correct_path, correct_digest = write_pinset(root, pinset)
            generalized.mint_multi_cell_authenticated_artifact(
                pinset_path=correct_path,
                pinset_sha256=correct_digest,
                producer_inputs=correct_inputs,
                calibration_ledger_snapshot=snapshot,
                project_commit="0" * 40,
                project_tree_state="clean",
            )

            # Coordinated attack: choose the earlier authentic binding and
            # repair its endpoint/drift/allowance/report pins and all pinset
            # self-hashes.  Ledger, acceptance, report, and verdict stay fixed.
            attacked_pinset = copy.deepcopy(pinset)
            attacked_producer = attacked_pinset["producer_plans"][0]
            earlier_binding = original.bracket_binding
            earlier_binding_sha256 = original.bracket_binding_sha256
            attacked = replace(
                correct,
                bracket_binding=earlier_binding,
                bracket_binding_sha256=earlier_binding_sha256,
                authenticated_pre_observation=(
                    original.authenticated_pre_observation
                ),
                authenticated_post_observation=(
                    original.authenticated_post_observation
                ),
                calibration_allowance_projection=(
                    original.calibration_allowance_projection
                ),
            )
            for cell_pin in attacked_producer["cells"]:
                role_cell = correct_cells[cell_pin["role"]]
                attacked_post = _v2_postcollection(
                    role_cell.absolute,
                    role_cell.comparative,
                    acceptance_id=attacked.calibration_acceptance["acceptance_id"],
                    bracket_binding=earlier_binding,
                    bracket_binding_sha256=earlier_binding_sha256,
                    extraction_report_sha256=(
                        role_cell.absolute.report_sha256
                    ),
                )
                attacked_post["terminal_ledger_head_sha256"] = (
                    snapshot.head_digest
                )
                cell_pin["postcollection"] = attacked_post
            _repair_v2_pinset_self_hashes(attacked_pinset)
            attacked_path, attacked_digest = write_pinset(
                root, attacked_pinset
            )
            with self.assertRaisesRegex(
                generalized.MintError,
                "verdict/bracket cross-check refused binding session_id",
            ):
                generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=attacked_path,
                    pinset_sha256=attacked_digest,
                    producer_inputs={**correct_inputs, plan_id: attacked},
                    calibration_ledger_snapshot=snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

    def test_per_component_consumption_semantics_pin_is_evidence_bound(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(root)
            )
            candidate = load_json(path)
            candidate["producer_plans"][0]["cells"][0]["absolute"][
                "consumption_semantics_id"
            ] = MINTED_CONSUMPTION_SEMANTICS_ID
            _repair_v2_pinset_self_hashes(candidate)
            candidate_path, candidate_digest = write_pinset(root, candidate)
            with self.assertRaisesRegex(
                generalized.MintError,
                "consumption semantics mismatch",
            ):
                generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=candidate_path,
                    pinset_sha256=candidate_digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=ledger_snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

    def test_false_producer_inventory_pins_refuse_after_self_hash_repair(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(root)
            )
            source = load_json(path)
            cases = (
                (
                    "plan-sidecar",
                    lambda producer: producer["plan"].__setitem__(
                        "sidecar_sha256", "f" * 64
                    ),
                    "plan sidecar sha256 mismatch",
                ),
                (
                    "runtime",
                    lambda producer: producer["model_runtime_config"].__setitem__(
                        "runtime_identity_sha256", "f" * 64
                    ),
                    "runtime identity inventory mismatch",
                ),
                (
                    "acceptance",
                    lambda producer: producer["calibration_acceptance"].__setitem__(
                        "artifact_sha256", "f" * 64
                    ),
                    "calibration acceptance evidence mismatch",
                ),
            )
            for label, mutate, message in cases:
                with self.subTest(label=label):
                    candidate = copy.deepcopy(source)
                    mutate(candidate["producer_plans"][0])
                    _repair_v2_pinset_self_hashes(candidate)
                    candidate_path, candidate_digest = write_pinset(
                        root, candidate
                    )
                    with self.assertRaisesRegex(generalized.MintError, message):
                        generalized.mint_multi_cell_authenticated_artifact(
                            pinset_path=candidate_path,
                            pinset_sha256=candidate_digest,
                            producer_inputs=inputs,
                            calibration_ledger_snapshot=ledger_snapshot,
                            project_commit="0" * 40,
                            project_tree_state="clean",
                        )

    def test_v2_cli_requires_an_explicit_input_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, _inputs, _snapshot = freeze_synthetic_v2_pinset(root)
            stderr = io.StringIO()
            with mock.patch("sys.stderr", stderr):
                exit_code = generalized.main(
                    [
                        "--pinset",
                        str(path),
                        "--pinset-sha256",
                        digest,
                        "--out",
                        str(root / "floor.json"),
                        "--single-count-out",
                        str(root / "single-count.txt"),
                        "--project-commit",
                        "0" * 40,
                        "--project-tree-state",
                        "clean",
                    ]
                )
            self.assertEqual(exit_code, 2)
            self.assertIn("requires --v2-input-manifest", stderr.getvalue())

    def test_production_cli_mints_and_names_every_custody_mismatch(self) -> None:
        self.enterContext(
            mock.patch.object(
                generalized,
                "_actual_v2_git_state",
                return_value=("0" * 40, True),
            )
        )
        self.enterContext(
            mock.patch.object(
                generalized,
                "_head_pin_commit_containment_in_origin_main",
                return_value=True,
            )
        )

        def validate_binding(binding, snapshot, **_kwargs):
            resolved = []
            for role in ("pre", "post"):
                receipt = binding["endpoints"][role]["receipt_digest"]
                resolved.append(
                    next(
                        observation
                        for observation in snapshot.observations
                        if observation.receipt_digest == receipt
                    )
                )
            return tuple(resolved)

        self.enterContext(
            mock.patch.object(
                generalized,
                "validate_calibration_bracket_binding",
                side_effect=validate_binding,
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pinset_path, pinset_sha256, manifest_path, load_test_core = (
                install_v2_cli_fixture(root)
            )
            source = load_json(pinset_path)

            def cli_args(label: str, path: Path, digest: str) -> list[str]:
                return [
                    "--pinset",
                    str(path),
                    "--pinset-sha256",
                    digest,
                    "--v2-input-manifest",
                    str(manifest_path),
                    "--out",
                    str(root / f"{label}-floor.json"),
                    "--single-count-out",
                    str(root / f"{label}-single-count.txt"),
                    "--project-commit",
                    "0" * 40,
                    "--project-tree-state",
                    "clean",
                ]

            with mock.patch.object(
                generalized,
                "_fresh_original_core",
                side_effect=load_test_core,
            ):
                self.assertEqual(
                    generalized.main(
                        cli_args("correct", pinset_path, pinset_sha256)
                    ),
                    0,
                )
            self.assertTrue((root / "correct-floor.json").is_file())
            self.assertTrue((root / "correct-single-count.txt").is_file())
            minted = load_json(root / "correct-floor.json")
            self.assertTrue(
                minted["provenance"]["implementation"][
                    "mint_commit_contained_in_origin_main"
                ]
            )
            self.assertTrue(
                minted["provenance"]["implementation"][
                    "head_pin_commit_contained_in_origin_main"
                ]
            )
            self.assertEqual(
                minted["provenance"]["assurance"],
                generalized.V2_ASSURANCE_PROFILE,
            )

            acceptance_id = source["producer_plans"][0][
                "calibration_acceptance"
            ]["acceptance_id"]
            bracket_screen_s = generalized.bracket_screen_s_for(acceptance_id)
            assert bracket_screen_s is not None

            with (
                mock.patch.object(
                    generalized,
                    "_actual_v2_git_state",
                    return_value=("0" * 40, None),
                ),
                mock.patch.object(
                    generalized,
                    "_head_pin_commit_containment_in_origin_main",
                    return_value=None,
                ),
                mock.patch.object(
                    generalized,
                    "_fresh_original_core",
                    side_effect=load_test_core,
                ),
            ):
                self.assertEqual(
                    generalized.main(
                        cli_args(
                            "unknown-containment",
                            pinset_path,
                            pinset_sha256,
                        )
                    ),
                    0,
                )
            unknown_containment = load_json(
                root / "unknown-containment-floor.json"
            )
            self.assertIsNone(
                unknown_containment["provenance"]["implementation"][
                    "mint_commit_contained_in_origin_main"
                ]
            )
            self.assertIsNone(
                unknown_containment["provenance"]["implementation"][
                    "head_pin_commit_contained_in_origin_main"
                ]
            )

            mismatch_values = {
                "pre_receipt_sha256": "0" * 64,
                "pre_content_sha256": "0" * 64,
                "post_receipt_sha256": "0" * 64,
                "post_content_sha256": "0" * 64,
                "bracket_binding_sha256": "0" * 64,
                "terminal_ledger_head_sha256": "0" * 64,
                "extraction_report_sha256": "0" * 64,
                "observed_drift_s": "0.002000",
                # Decimal-equivalent spelling preserves the never-zero rule
                # while still testing exact report-string authentication.
                "applied_allowance_s": f"{bracket_screen_s}0",
            }
            for field, replacement in mismatch_values.items():
                with self.subTest(field=field):
                    candidate = copy.deepcopy(source)
                    for cell in candidate["producer_plans"][0]["cells"]:
                        cell["postcollection"][field] = replacement
                    _repair_v2_pinset_self_hashes(candidate)
                    candidate_path, candidate_digest = write_pinset(
                        root, candidate
                    )
                    stderr = io.StringIO()
                    with (
                        mock.patch.object(
                            generalized,
                            "_fresh_original_core",
                            side_effect=load_test_core,
                        ),
                        mock.patch("sys.stderr", stderr),
                    ):
                        exit_code = generalized.main(
                            cli_args(field, candidate_path, candidate_digest)
                        )
                    self.assertEqual(exit_code, 2)
                    self.assertIn(field, stderr.getvalue())
                    self.assertFalse((root / f"{field}-floor.json").exists())
                    self.assertFalse(
                        (root / f"{field}-single-count.txt").exists()
                    )

    def test_v2_input_manifest_routes_all_authenticated_evidence_files(
        self,
    ) -> None:
        pinset, source_inputs, ledger_snapshot = synthetic_v2_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            acceptance = next(iter(source_inputs.values())).calibration_acceptance
            acceptance_path = root / "acceptance.json"
            acceptance_path.write_text(
                json.dumps(acceptance, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            acceptance_sha256 = file_sha256(acceptance_path)
            ledger_path = root / "ledger.jsonl"
            ledger_path.write_text("{}\n", encoding="utf-8")
            head_path = root / "ledger.head.json"
            head_path.write_text("{}\n", encoding="utf-8")
            component_by_cell_id = {}
            verdict_bracket_by_cell_id = {}
            expected_report_text = {}
            manifest_producers = []
            for producer, component_sha256 in zip(
                pinset["producer_plans"], SYNTHETIC_COMPONENT_SHA256S
            ):
                producer["component_artifact"]["sha256"] = component_sha256
                plan_id = producer["plan"]["plan_id"]
                source = source_inputs[plan_id]
                plan_path = root / f"{plan_id}.json"
                plan_path.write_text(
                    json.dumps(source.plan, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                plan_sha256 = file_sha256(plan_path)
                declared_sha256 = plan_sha256
                sidecar_path = root / f"{plan_id}.sha256"
                sidecar_path.write_text(
                    f"{declared_sha256}  {plan_path.name}\n",
                    encoding="utf-8",
                )
                producer["plan"].update(
                    {
                        "sha256": plan_sha256,
                        "declared_sha256": declared_sha256,
                        "sidecar_sha256": file_sha256(sidecar_path),
                    }
                )
                producer["calibration_acceptance"][
                    "artifact_sha256"
                ] = acceptance_sha256
                binding = copy.deepcopy(source.bracket_binding)
                binding["plan_sha256"] = plan_sha256
                producer_evidence_root = root / f"{plan_id}-root"
                producer_evidence_root.mkdir()
                campaign_path = producer_evidence_root / "campaign_log.jsonl"
                campaign_path.write_text("{}\n", encoding="utf-8")
                binding["runs_root"] = str(
                    producer_evidence_root.resolve(strict=False)
                )
                binding["binding_digest"] = _fixture_canonical_sha256(
                    {
                        key: value
                        for key, value in binding.items()
                        if key != "binding_digest"
                    }
                )
                binding_path = root / f"{plan_id}.binding.json"
                binding_path.write_text(
                    json.dumps(binding, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                binding_sha256 = file_sha256(binding_path)
                manifest_cells = []
                for cell_pin in producer["cells"]:
                    role = cell_pin["role"]
                    source_cell = source.cells[role]
                    component_rows = {}
                    for component_name, component in (
                        ("absolute", source_cell.absolute),
                        ("comparative", source_cell.comparative),
                    ):
                        label = f"{plan_id}-{role}-{component_name}"
                        paths = {
                            "evidence_root": str(producer_evidence_root),
                            "report": str(root / f"{label}-report.json"),
                            "spec": str(root / f"{label}-spec.json"),
                            "order_manifest": str(root / f"{label}-order.json"),
                        }
                        for field in ("report", "spec", "order_manifest"):
                            value = {
                                "report": component.report,
                                "spec": component.spec,
                                "order_manifest": component.order_manifest,
                            }[field]
                            Path(paths[field]).write_text(
                                json.dumps(value, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8",
                            )
                        component_rows[component_name] = paths
                        source_key = (
                            component.calibration_cell_id,
                            str(producer_evidence_root.resolve()),
                        )
                        component_by_cell_id[source_key] = component
                        verdict_bracket = copy.deepcopy(
                            component.whole_window_calibration_bracket
                        )
                        for endpoint in verdict_bracket.values():
                            endpoint["bracket_plan_sha256"] = plan_sha256
                            endpoint["bracket_runs_root"] = str(
                                producer_evidence_root.resolve()
                            )
                        verdict_bracket_by_cell_id[source_key] = (
                            verdict_bracket
                        )
                        expected_report_text[source_key] = Path(
                            paths["report"]
                        ).read_text(encoding="utf-8")
                    cell_pin["postcollection"][
                        "bracket_binding_sha256"
                    ] = binding_sha256
                    manifest_cells.append(
                        {
                            "role": role,
                            **component_rows,
                            "allowed_consumer_condition_families": list(
                                source_cell.allowed_consumer_condition_families
                            ),
                        }
                    )
                manifest_producers.append(
                    {
                        "plan_id": plan_id,
                        "calibration_plan": str(plan_path),
                        "calibration_plan_sidecar": str(sidecar_path),
                        "bracket_binding": str(binding_path),
                        "cells": manifest_cells,
                    }
                )
            for entry, component_sha256 in zip(
                pinset["aggregate"]["component_artifacts"],
                SYNTHETIC_COMPONENT_SHA256S,
            ):
                entry["sha256"] = component_sha256
            _repair_v2_pinset_self_hashes(pinset)
            pinset_path, pinset_sha256 = write_pinset(root, pinset)
            loaded = generalized.load_pinset(pinset_path, pinset_sha256)
            manifest = {
                "schema_version": "joulewise.floor_mint_inputs.v2",
                "calibration_acceptance": str(acceptance_path),
                "calibration_ledger": str(ledger_path),
                "calibration_ledger_head_pin": str(head_path),
                "producer_plans": manifest_producers,
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

            evidence_core = SimpleNamespace(
                load_calibration_acceptance_bound=mock.Mock(
                    return_value=acceptance
                ),
                load_calibration_ledger_snapshot=mock.Mock(
                    return_value=ledger_snapshot
                ),
            )

            def authenticate(paths, **kwargs):
                source_key = (
                    paths.calibration_cell_id,
                    str(paths.evidence_root.resolve()),
                )
                expected = component_by_cell_id[source_key]
                self.assertEqual(
                    paths.report_path.read_text(encoding="utf-8"),
                    expected_report_text[source_key],
                )
                self.assertEqual(
                    kwargs["expected_consumption_semantics_id"],
                    expected.consumption_semantics_id,
                )
                self.assertIs(
                    kwargs["calibration_ledger_snapshot"], ledger_snapshot
                )
                return replace(
                    expected,
                    report_sha256=file_sha256(paths.report_path),
                    spec_sha256=file_sha256(paths.spec_path),
                    order_manifest_sha256=file_sha256(
                        paths.order_manifest_path
                    ),
                    campaign_log_sha256=file_sha256(
                        paths.evidence_root / "campaign_log.jsonl"
                    ),
                    whole_window_calibration_bracket=(
                        verdict_bracket_by_cell_id[source_key]
                    ),
                )

            component_core = SimpleNamespace(
                MintError=mint1.MintError,
                ComponentPaths=mint1.ComponentPaths,
                _authenticate_component=mock.Mock(side_effect=authenticate),
                _verify_report_widths=mint1._verify_report_widths,
            )
            with (
                mock.patch.object(
                    generalized,
                    "_fresh_original_core",
                    return_value=evidence_core,
                ),
                mock.patch.object(
                    generalized,
                    "_configured_core",
                    return_value=component_core,
                ),
                mock.patch.object(
                    generalized,
                    "_v2_spec_member_ids",
                    return_value=(),
                ),
                mock.patch.object(
                    generalized,
                    "validate_calibration_bracket_binding",
                    side_effect=lambda binding, snapshot, **_kwargs: tuple(
                        next(
                            observation
                            for observation in snapshot.observations
                            if observation.receipt_digest
                            == binding["endpoints"][role]["receipt_digest"]
                        )
                        for role in ("pre", "post")
                    ),
                ),
            ):
                authenticated, roots, observed_snapshot = (
                    generalized._authenticate_v2_inputs(
                        pinset=loaded,
                        pinset_path=pinset_path,
                        pinset_sha256=pinset_sha256,
                        input_manifest_path=manifest_path,
                        strict_validator=lambda _path, _strict: [],
                        consumption_semantics_id=None,
                    )
                )
        self.assertEqual(set(authenticated), set(source_inputs))
        self.assertEqual(len(roots), 2)
        self.assertIs(observed_snapshot, ledger_snapshot)
        self.assertEqual(component_core._authenticate_component.call_count, 8)
        evidence_core.load_calibration_acceptance_bound.assert_called_once_with(
            acceptance_path
        )
        evidence_core.load_calibration_ledger_snapshot.assert_called_once()

    def test_missing_unresolved_and_derived_literal_attempts_refuse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, _inputs, _snapshot = freeze_synthetic_v2_pinset(root)
            source = load_json(path)
            cases = {}
            missing = copy.deepcopy(source)
            del missing["producer_plans"][0]["cells"][0]["postcollection"][
                "pre_receipt_sha256"
            ]
            cases["missing"] = (missing, "schema mismatch")
            unresolved = copy.deepcopy(source)
            unresolved["producer_plans"][0]["cells"][0]["postcollection"] = {
                "status": "unresolved"
            }
            cases["unresolved"] = (unresolved, "schema mismatch")
            derived = copy.deepcopy(source)
            derived["producer_plans"][0]["cells"][0]["postcollection"][
                "operative_floor_six_decimal"
            ] = {"derive_from": "component_max"}
            cases["derived"] = (derived, "six-decimal literal")
            for label, (candidate, message) in cases.items():
                with self.subTest(label=label):
                    candidate_path, candidate_digest = write_pinset(
                        root, candidate
                    )
                    with self.assertRaisesRegex(generalized.MintError, message):
                        generalized.load_pinset(
                            candidate_path, candidate_digest
                        )

    def test_sum_allowance_and_metric_refusal_vectors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, _inputs, _snapshot = freeze_synthetic_v2_pinset(root)
            source = load_json(path)
            cases = {}
            summed = copy.deepcopy(source)
            post = summed["producer_plans"][0]["cells"][0][
                "postcollection"
            ]
            post["operative_floor_full_precision"] = "20.292416850449352"
            post["operative_floor_six_decimal"] = "20.292417"
            cases["sum"] = (summed, "maximum, never a sum")
            omitted = copy.deepcopy(source)
            del omitted["producer_plans"][0]["cells"][0]["postcollection"][
                "allowance_embedding_count"
            ]
            cases["allowance-omitted"] = (omitted, "schema mismatch")
            twice = copy.deepcopy(source)
            twice["producer_plans"][0]["cells"][0]["postcollection"][
                "allowance_embedding_count"
            ] = 2
            cases["allowance-twice"] = (twice, "once per cell")
            truthy = copy.deepcopy(source)
            truthy["producer_plans"][0]["cells"][0]["postcollection"][
                "allowance_embedding_count"
            ] = True
            cases["allowance-boolean"] = (truthy, "once per cell")
            wrong_metric = copy.deepcopy(source)
            wrong_metric["producer_plans"][0]["cells"][0]["metric"] = (
                "phase_energy_j.prefill"
            )
            cases["wrong-metric"] = (wrong_metric, "metric must equal")
            wrong_precheck = copy.deepcopy(source)
            wrong_precheck["producer_plans"][0]["cells"][0][
                "target_precheck_path"
            ] = ["phase", "prefill"]
            cases["wrong-precheck"] = (
                wrong_precheck,
                "target_precheck_path must equal",
            )
            for label, (candidate, message) in cases.items():
                with self.subTest(label=label):
                    candidate_path, candidate_digest = write_pinset(
                        root, candidate
                    )
                    with self.assertRaisesRegex(generalized.MintError, message):
                        generalized.load_pinset(
                            candidate_path, candidate_digest
                        )

    def test_v2_decimal_pins_require_plain_unsigned_strings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, _inputs, _snapshot = freeze_synthetic_v2_pinset(root)
            source = load_json(path)
            for label, observed, applied in (
                (
                    "negative-zero",
                    "-0",
                    generalized.bracket_screen_s_for(
                        source["producer_plans"][0]["calibration_acceptance"][
                            "acceptance_id"
                        ]
                    ),
                ),
                ("exponent", "0", "1.0818E-2"),
                (
                    "leading-plus",
                    "+0",
                    generalized.bracket_screen_s_for(
                        source["producer_plans"][0]["calibration_acceptance"][
                            "acceptance_id"
                        ]
                    ),
                ),
            ):
                with self.subTest(label=label):
                    candidate = copy.deepcopy(source)
                    post = candidate["producer_plans"][0]["cells"][0][
                        "postcollection"
                    ]
                    post["observed_drift_s"] = observed
                    post["applied_allowance_s"] = applied
                    candidate_path, candidate_digest = write_pinset(
                        root, candidate
                    )
                    with self.assertRaisesRegex(
                        generalized.MintError,
                        "plain unsigned decimal string",
                    ):
                        generalized.load_pinset(
                            candidate_path, candidate_digest
                        )

    def test_retired_literal_is_valid_when_it_matches_the_floor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, _inputs, _snapshot = freeze_synthetic_v2_pinset(root)
            candidate = load_json(path)
            for producer in candidate["producer_plans"]:
                for cell in producer["cells"]:
                    post = cell["postcollection"]
                    for component in ("absolute", "comparative", "operative"):
                        post[f"{component}_floor_full_precision"] = "7.3770861"
                        post[f"{component}_floor_six_decimal"] = "7.377086"
            _repair_v2_pinset_self_hashes(candidate)
            candidate_path, candidate_digest = write_pinset(root, candidate)
            generalized.load_pinset(candidate_path, candidate_digest)
            self.assertIsNotNone(detection_floor._project_floor_mint_pinset_v2(candidate))
            generalized._verify_six_decimal_rendering(
                "7.3770861", "7.377086", label="floor"
            )
            with self.assertRaisesRegex(generalized.MintError, "must equal the .6f"):
                generalized._verify_six_decimal_rendering(
                    "7.4", "7.377086", label="floor"
                )

    def test_aggregate_and_component_hash_mismatches_refuse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(root)
            )
            source = load_json(path)
            aggregate_bad = copy.deepcopy(source)
            aggregate_bad["aggregate"]["producer_set_sha256"] = "f" * 64
            aggregate_path, aggregate_digest = write_pinset(root, aggregate_bad)
            with self.assertRaisesRegex(
                generalized.MintError, "aggregate hash mismatch"
            ):
                generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=aggregate_path,
                    pinset_sha256=aggregate_digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=ledger_snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

            allowlist_bad = copy.deepcopy(source)
            allowlist_bad["aggregate"]["transport_allowlists"][0][
                "allowed_consumer_condition_families"
            ] = [
                {
                    "condition_family_id": "aggregate-only-family",
                    "condition_family_sha256": "f" * 64,
                }
            ]
            allowlist_path, allowlist_digest = write_pinset(
                root, allowlist_bad
            )
            with self.assertRaisesRegex(
                generalized.MintError,
                "contradicts the component cell allowlist",
            ):
                generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=allowlist_path,
                    pinset_sha256=allowlist_digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=ledger_snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

            component_bad = copy.deepcopy(source)
            replacement = "f" * 64
            component_bad["producer_plans"][0]["component_artifact"][
                "sha256"
            ] = replacement
            component_bad["aggregate"]["component_artifacts"][0][
                "sha256"
            ] = replacement
            _repair_v2_pinset_self_hashes(component_bad)
            component_path, component_digest = write_pinset(
                root, component_bad
            )
            with self.assertRaisesRegex(
                generalized.MintError, "component artifact 0"
            ):
                generalized.mint_multi_cell_authenticated_artifact(
                    pinset_path=component_path,
                    pinset_sha256=component_digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=ledger_snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

    def test_shared_v2_projection_rejects_nested_extra_fields(self) -> None:
        candidate, _inputs, _snapshot = synthetic_v2_fixture()
        for producer, component_sha256 in zip(
            candidate["producer_plans"], SYNTHETIC_COMPONENT_SHA256S
        ):
            producer["component_artifact"]["sha256"] = component_sha256
        for entry, component_sha256 in zip(
            candidate["aggregate"]["component_artifacts"],
            SYNTHETIC_COMPONENT_SHA256S,
        ):
            entry["sha256"] = component_sha256
        candidate["producer_plans"][0]["plan"][
            "silently_ignored_extra"
        ] = True
        _repair_v2_pinset_self_hashes(candidate)
        self.assertIsNone(
            detection_floor._project_floor_mint_pinset_v2(candidate)
        )

    def test_malformed_v2_producer_provenance_returns_errors_not_crash(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path, digest, inputs, ledger_snapshot = (
                freeze_synthetic_v2_pinset(Path(tmp))
            )
            artifact = generalized.mint_multi_cell_authenticated_artifact(
                pinset_path=path,
                pinset_sha256=digest,
                producer_inputs=inputs,
                calibration_ledger_snapshot=ledger_snapshot,
                project_commit="0" * 40,
                project_tree_state="clean",
            )
            malformed = copy.deepcopy(artifact)
            malformed["provenance"]["producer_calibration_plans"][0][
                "plan_id"
            ] = []
            errors = detection_floor.validate_floor_artifact(
                malformed,
                pinset_path=path,
                expected_pinset_sha256=digest,
            )
        self.assertTrue(any("plan_id" in error for error in errors), errors)


class GeneralizedMintTests(unittest.TestCase):
    def test_copied_lineage_cache_without_source_authentication_refuses(self) -> None:
        _plan, _absolute, comparative = authenticated_components()
        copied = launch_lineage()
        report = copy.deepcopy(comparative.report)
        report["launch_lineage"] = copied
        attacked = replace(comparative, report=report)

        with (
            mock.patch.object(
                generalized.mint_estimator,
                "authenticate_window_launch_lineage",
                return_value=None,
            ),
            self.assertRaisesRegex(ValueError, "launch_consumption_missing"),
        ):
            generalized.mint_estimator._authenticate_mint_launch_lineage(
                attacked,
                runs_root=Path("/synthetic/evidence"),
            )

    def test_v2_component_and_aggregate_constructors_carry_lineage(self) -> None:
        pinset, inputs, snapshot = synthetic_v2_fixture()
        lineage = launch_lineage()
        for producer_index, producer in enumerate(pinset["producer_plans"]):
            plan_id = producer["plan"]["plan_id"]
            report = copy.deepcopy(inputs[plan_id].cells["decode"].absolute.report)
            report["launch_lineage"] = copy.deepcopy(lineage)
            for report_cell in report["cells"]:
                for member_row in report_cell["members"]:
                    member_row["launch_lineage"] = copy.deepcopy(lineage)
            self.assertEqual(validate_d117_mint_consumption_report(report), [])
            _reattach_producer_report(
                pinset,
                inputs,
                producer_index,
                report,
            )
            producer_input = inputs[plan_id]
            inputs[plan_id] = replace(
                producer_input,
                cells={
                    role: replace(
                        cell,
                        absolute=replace(
                            cell.absolute,
                            launch_lineage=copy.deepcopy(lineage),
                        ),
                        comparative=replace(
                            cell.comparative,
                            launch_lineage=copy.deepcopy(lineage),
                        ),
                    )
                    for role, cell in producer_input.cells.items()
                },
            )
        _repair_v2_pinset_self_hashes(pinset)

        with tempfile.TemporaryDirectory() as tmp:
            path, digest = write_pinset(Path(tmp), pinset)
            loaded = generalized.load_pinset(path, digest)
            self.assertIsInstance(loaded, generalized.V2Pinset)
            with mock.patch.object(
                generalized.mint_estimator,
                "authenticate_window_launch_lineage",
                return_value=lineage,
            ):
                artifact, components = generalized._build_v2_artifacts(
                    pinset=loaded,
                    pinset_path=path,
                    pinset_sha256=digest,
                    producer_inputs=inputs,
                    calibration_ledger_snapshot=snapshot,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

        self.assertEqual(artifact["provenance"]["launch_lineage"], lineage)
        self.assertTrue(
            all(
                component["provenance"]["launch_lineage"] == lineage
                for component in components
            )
        )

    def test_mint1_builder_path_is_byte_identical(self) -> None:
        plan, absolute, comparative = authenticated_components()
        expected = mint1.mint_authenticated_artifact(
            artifact_id="synthetic-mint-1",
            plan=plan,
            plan_sha256=mint1.PLAN_SHA256,
            calibration_plan_relative_path="calibration_plan.json",
            absolute=absolute,
            comparative=comparative,
            project_commit="0" * 40,
            project_tree_state="clean",
        )
        actual = generalized.mint_authenticated_artifact(
            pinset_path=MINT1_PINSET,
            pinset_sha256=file_sha256(MINT1_PINSET),
            artifact_id="synthetic-mint-1",
            plan=plan,
            plan_sha256=mint1.PLAN_SHA256,
            calibration_plan_relative_path="calibration_plan.json",
            absolute=absolute,
            comparative=comparative,
            project_commit="0" * 40,
            project_tree_state="clean",
        )
        expected_bytes = (
            json.dumps(expected, indent=2, sort_keys=True, allow_nan=False)
            + "\n"
        ).encode("utf-8")
        actual_bytes = (
            json.dumps(actual, indent=2, sort_keys=True, allow_nan=False)
            + "\n"
        ).encode("utf-8")
        self.assertEqual(actual_bytes, expected_bytes)

    def test_7b_shaped_gate_build_and_validator_path_passes(self) -> None:
        plan, absolute, comparative = seven_b_components()
        self.assertEqual(validate_extraction_spec(absolute.spec), [])
        root_order_manifest = load_json(SEVEN_B_CONFIG_ROOT / "order_manifest.json")
        spec_ids = mint1._spec_member_ids(absolute.spec)
        mint1._validate_order(
            root_order_manifest,
            target_ids=[row.bundle_id for row in absolute.members],
            spec_ids=spec_ids,
        )
        mint1._validate_order(
            root_order_manifest,
            target_ids=[row.bundle_id for row in comparative.members],
            spec_ids=spec_ids,
        )
        with tempfile.TemporaryDirectory() as tmp:
            pinset_path, pinset_sha256 = write_pinset(
                Path(tmp), seven_b_pinset()
            )
            generalized.pre_registration_gate(
                pinset_path=pinset_path,
                pinset_sha256=pinset_sha256,
                plan=plan,
                plan_sha256=file_sha256(SEVEN_B_PLAN),
                absolute=absolute,
                comparative=comparative,
            )
            artifact = generalized.mint_authenticated_artifact(
                pinset_path=pinset_path,
                pinset_sha256=pinset_sha256,
                artifact_id="synthetic-7b-decode-floor",
                plan=plan,
                plan_sha256=file_sha256(SEVEN_B_PLAN),
                calibration_plan_relative_path="calibration_plan.json",
                absolute=absolute,
                comparative=comparative,
                project_commit="0" * 40,
                project_tree_state="clean",
            )
            validation_errors = generalized.validate_floor_artifact(
                artifact=artifact,
                pinset_path=pinset_path,
                pinset_sha256=pinset_sha256,
            )
        self.assertEqual(validation_errors, [])
        self.assertEqual(artifact["calibration_scope"], "production_window")
        self.assertEqual(
            artifact["provenance"]["calibration_plan"][
                "declared_calibration_scope"
            ],
            "production_window",
        )
        self.assertEqual(
            artifact["cells"][0]["key"]["condition_family_id"],
            "df-ph-decode-qwen25-7b",
        )
        self.assertEqual(
            format(artifact["cells"][0]["floor_gate_j"], ".6f"),
            SEVEN_B_OPERATIVE_LITERAL,
        )
        provenance = artifact["cells"][0]["provenance"]
        self.assertEqual(
            provenance["absolute"]["evidence_root_id"],
            SEVEN_B_EVIDENCE_ROOT_ID,
        )
        self.assertEqual(
            provenance["comparative"]["evidence_root_id"],
            SEVEN_B_EVIDENCE_ROOT_ID,
        )

    def test_7b_mismatched_operative_pin_refuses(self) -> None:
        plan, absolute, comparative = seven_b_components()
        pins = seven_b_pinset()
        pins["cell"]["operative_floor_six_decimal"] = "13.998038"
        with tempfile.TemporaryDirectory() as tmp:
            pinset_path, pinset_sha256 = write_pinset(Path(tmp), pins)
            with self.assertRaisesRegex(
                generalized.MintError, "formatted operative floor mismatch"
            ):
                generalized.mint_authenticated_artifact(
                    pinset_path=pinset_path,
                    pinset_sha256=pinset_sha256,
                    artifact_id="must-refuse",
                    plan=plan,
                    plan_sha256=file_sha256(SEVEN_B_PLAN),
                    calibration_plan_relative_path="calibration_plan.json",
                    absolute=absolute,
                    comparative=comparative,
                    project_commit="0" * 40,
                    project_tree_state="clean",
                )

    def test_7b_mismatched_plan_and_manifest_pins_refuse(self) -> None:
        plan, absolute, comparative = seven_b_components()
        cases = {
            "plan": (
                "calibration plan identity mismatch",
                {**plan, "plan_id": "wrong"},
                absolute,
            ),
            "manifest": (
                "order manifest plan id mismatch",
                plan,
                replace(
                    absolute,
                    order_manifest={**absolute.order_manifest, "plan_id": "wrong"},
                ),
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            pinset_path, pinset_sha256 = write_pinset(
                Path(tmp), seven_b_pinset()
            )
            for label, (message, candidate_plan, candidate_absolute) in cases.items():
                with self.subTest(label=label):
                    with self.assertRaisesRegex(generalized.MintError, message):
                        generalized.pre_registration_gate(
                            pinset_path=pinset_path,
                            pinset_sha256=pinset_sha256,
                            plan=candidate_plan,
                            plan_sha256=file_sha256(SEVEN_B_PLAN),
                            absolute=candidate_absolute,
                            comparative=comparative,
                        )


class FullPathTests(unittest.TestCase):
    @staticmethod
    def _dummy_inputs(root: Path) -> generalized.ComponentInputs:
        return generalized.ComponentInputs(
            evidence_root=root / "unused-root",
            report_path=root / "unused-report.json",
            spec_path=root / "unused-spec.json",
            order_manifest_path=root / "unused-order.json",
        )

    def _call_generalized(
        self,
        *,
        root: Path,
        pinset_path: Path,
        pinset_sha256: str,
        plan_path: Path | None = None,
        absolute_inputs: generalized.ComponentInputs | None = None,
        comparative_inputs: generalized.ComponentInputs | None = None,
        floor_path: Path | None = None,
        statement_path: Path | None = None,
    ) -> dict:
        dummy = self._dummy_inputs(root)
        return generalized.mint_floor_artifact(
            pinset_path=pinset_path,
            pinset_sha256=pinset_sha256,
            artifact_id="full-path-fixture",
            floor_path=floor_path or (root / "floor.json"),
            statement_path=statement_path or (root / "single-count.txt"),
            calibration_plan_path=plan_path or (root / "unused-plan.json"),
            calibration_plan_relative_path="calibration_plan.json",
            absolute_inputs=absolute_inputs or dummy,
            comparative_inputs=comparative_inputs or dummy,
            project_commit="0" * 40,
            project_tree_state="clean",
            strict_validator=lambda _path, _strict: (),
        )

    @staticmethod
    def _patched_fresh_loader():
        original_loader = generalized._fresh_original_core

        def load():
            return _configure_fixture_core(original_loader())

        return mock.patch.object(
            generalized, "_fresh_original_core", side_effect=load
        )

    def test_mint1_full_path_is_byte_identical_to_review_pinned_mint_core(
        self,
    ) -> None:
        plan, absolute, comparative = authenticated_components()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "source-plan.json"
            plan_path.write_bytes(PLAN_SOURCE.read_bytes())
            absolute_inputs = _install_component_fixture(
                root, "absolute", absolute
            )
            comparative_inputs = _install_component_fixture(
                root, "comparative", comparative
            )
            expected_dir = root / "expected"
            actual_dir = root / "actual"
            expected_dir.mkdir()
            actual_dir.mkdir()
            for directory in (expected_dir, actual_dir):
                (directory / "calibration_plan.json").write_bytes(
                    PLAN_SOURCE.read_bytes()
                )
            expected_floor = expected_dir / "floor.json"
            expected_statement = expected_dir / "single-count.txt"
            original_authenticate = mint1._authenticate_component

            def authenticate(paths, **kwargs):
                return original_authenticate(
                    paths,
                    **kwargs,
                    consumption_authenticator=_synthetic_consumption,
                    allowance_deriver=_synthetic_allowances,
                )

            with (
                mock.patch.object(
                    mint1,
                    "_authenticate_component",
                    side_effect=authenticate,
                ),
                mock.patch.object(
                    mint1, "build_stack_identity", return_value=stack_identity()
                ),
                mock.patch.object(
                    mint1,
                    "scientific_config_identity",
                    return_value={"synthetic": "same"},
                ),
            ):
                mint1.mint_floor_artifact(
                    artifact_id="full-path-fixture",
                    floor_path=expected_floor,
                    statement_path=expected_statement,
                    calibration_plan_path=plan_path,
                    calibration_plan_relative_path="calibration_plan.json",
                    absolute_paths=mint1.ComponentPaths(
                        evidence_root_id="a10",
                        evidence_root=absolute_inputs.evidence_root,
                        report_path=absolute_inputs.report_path,
                        spec_path=absolute_inputs.spec_path,
                        order_manifest_path=absolute_inputs.order_manifest_path,
                        calibration_cell_id=mint1.A10_CELL_ID,
                        expected_kind="absolute",
                    ),
                    comparative_paths=mint1.ComponentPaths(
                        evidence_root_id="window_c",
                        evidence_root=comparative_inputs.evidence_root,
                        report_path=comparative_inputs.report_path,
                        spec_path=comparative_inputs.spec_path,
                        order_manifest_path=(
                            comparative_inputs.order_manifest_path
                        ),
                        calibration_cell_id=mint1.WINDOW_C_CELL_ID,
                        expected_kind="comparative",
                    ),
                    project_commit="0" * 40,
                    project_tree_state="clean",
                    strict_validator=lambda _path, _strict: (),
                )
            actual_floor = actual_dir / "floor.json"
            actual_statement = actual_dir / "single-count.txt"
            with self._patched_fresh_loader():
                self._call_generalized(
                    root=root,
                    pinset_path=MINT1_PINSET,
                    pinset_sha256=file_sha256(MINT1_PINSET),
                    plan_path=plan_path,
                    absolute_inputs=absolute_inputs,
                    comparative_inputs=comparative_inputs,
                    floor_path=actual_floor,
                    statement_path=actual_statement,
                )
            self.assertEqual(actual_floor.read_bytes(), expected_floor.read_bytes())
            self.assertEqual(
                actual_statement.read_bytes(), expected_statement.read_bytes()
            )

    def test_truthful_7b_fixture_mints_through_full_path(self) -> None:
        plan, absolute, comparative = seven_b_components()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "source-plan.json"
            plan_path.write_bytes(SEVEN_B_PLAN.read_bytes())
            output = root / "output"
            output.mkdir()
            (output / "calibration_plan.json").write_bytes(
                SEVEN_B_PLAN.read_bytes()
            )
            evidence_root = root / SEVEN_B_EVIDENCE_ROOT_ID
            absolute_inputs = _install_component_fixture(
                root,
                "seven-b-absolute",
                absolute,
                evidence_root=evidence_root,
            )
            comparative_inputs = _install_component_fixture(
                root,
                "seven-b-comparative",
                comparative,
                evidence_root=evidence_root,
            )
            pinset_path, pinset_sha256 = write_pinset(
                root, seven_b_pinset()
            )
            with self._patched_fresh_loader():
                artifact = self._call_generalized(
                    root=root,
                    pinset_path=pinset_path,
                    pinset_sha256=pinset_sha256,
                    plan_path=plan_path,
                    absolute_inputs=absolute_inputs,
                    comparative_inputs=comparative_inputs,
                    floor_path=output / "floor.json",
                    statement_path=output / "single-count.txt",
                )
            self.assertEqual(
                generalized.validate_floor_artifact(
                    artifact=artifact,
                    pinset_path=pinset_path,
                    pinset_sha256=pinset_sha256,
                ),
                [],
            )
            provenance = artifact["cells"][0]["provenance"]
            self.assertEqual(
                {
                    provenance["absolute"]["evidence_root_id"],
                    provenance["comparative"]["evidence_root_id"],
                },
                {SEVEN_B_EVIDENCE_ROOT_ID},
            )

    def test_bad_pinset_digest_refuses_at_full_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(generalized.MintError, "sha256 mismatch"):
                self._call_generalized(
                    root=root,
                    pinset_path=MINT1_PINSET,
                    pinset_sha256="0" * 64,
                )

    def test_duplicate_nonfinite_and_malformed_json_refuse_at_full_path(self) -> None:
        source = MINT1_PINSET.read_text(encoding="utf-8")
        duplicate = (
            '{"schema_version":"duplicate",' + source.lstrip()[1:]
        ).encode("utf-8")
        nonfinite_value = load_json(MINT1_PINSET)
        nonfinite_value["absolute"]["drift_allowance_j"] = float("nan")
        cases = {
            "duplicate": (duplicate, "duplicate JSON key"),
            "nonfinite": (
                json.dumps(nonfinite_value).encode("utf-8"),
                "non-finite JSON number",
            ),
            "malformed": (b'{"schema_version":', "not valid UTF-8 JSON"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, (raw, message) in cases.items():
                with self.subTest(label=label):
                    path = root / f"{label}.json"
                    path.write_bytes(raw)
                    # The pinset-load refusal must fire on its own merits:
                    # assert the load-stage message so a missing downstream
                    # plan cannot satisfy this test with an unrelated
                    # MintError.
                    with self.assertRaisesRegex(
                        generalized.MintError, message
                    ):
                        self._call_generalized(
                            root=root,
                            pinset_path=path,
                            pinset_sha256=hashlib.sha256(raw).hexdigest(),
                        )

    def test_every_pinset_key_is_required_at_full_path(self) -> None:
        source = load_json(MINT1_PINSET)

        def key_paths(value: dict, prefix: tuple[str, ...] = ()):
            for key, child in value.items():
                path = (*prefix, key)
                yield path
                if isinstance(child, dict):
                    yield from key_paths(child, path)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path_parts in key_paths(source):
                with self.subTest(path=".".join(path_parts)):
                    candidate = copy.deepcopy(source)
                    parent = candidate
                    for part in path_parts[:-1]:
                        parent = parent[part]
                    del parent[path_parts[-1]]
                    path, digest = write_pinset(root, candidate)
                    with self.assertRaisesRegex(
                        generalized.MintError, "schema mismatch"
                    ):
                        self._call_generalized(
                            root=root,
                            pinset_path=path,
                            pinset_sha256=digest,
                        )

    def test_binding_and_exclusive_write_refuse_at_full_path(self) -> None:
        _plan, absolute, comparative = authenticated_components()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_path = root / "source-plan.json"
            plan_path.write_bytes(PLAN_SOURCE.read_bytes())
            absolute_inputs = _install_component_fixture(
                root, "absolute", absolute
            )
            comparative_inputs = _install_component_fixture(
                root, "comparative", comparative
            )
            output = root / "output"
            output.mkdir()
            persisted_plan = output / "calibration_plan.json"
            persisted_plan.write_text("{}", encoding="utf-8")
            floor = output / "floor.json"
            statement = output / "single-count.txt"
            with (
                self._patched_fresh_loader(),
                self.assertRaisesRegex(
                    generalized.MintError, "plan bytes do not match"
                ),
            ):
                self._call_generalized(
                    root=root,
                    pinset_path=MINT1_PINSET,
                    pinset_sha256=file_sha256(MINT1_PINSET),
                    plan_path=plan_path,
                    absolute_inputs=absolute_inputs,
                    comparative_inputs=comparative_inputs,
                    floor_path=floor,
                    statement_path=statement,
                )
            persisted_plan.write_bytes(PLAN_SOURCE.read_bytes())
            with self._patched_fresh_loader():
                self._call_generalized(
                    root=root,
                    pinset_path=MINT1_PINSET,
                    pinset_sha256=file_sha256(MINT1_PINSET),
                    plan_path=plan_path,
                    absolute_inputs=absolute_inputs,
                    comparative_inputs=comparative_inputs,
                    floor_path=floor,
                    statement_path=statement,
                )
            original = floor.read_bytes()
            with (
                self._patched_fresh_loader(),
                self.assertRaisesRegex(generalized.MintError, "overwrite"),
            ):
                self._call_generalized(
                    root=root,
                    pinset_path=MINT1_PINSET,
                    pinset_sha256=file_sha256(MINT1_PINSET),
                    plan_path=plan_path,
                    absolute_inputs=absolute_inputs,
                    comparative_inputs=comparative_inputs,
                    floor_path=floor,
                    statement_path=statement,
                )
            self.assertEqual(floor.read_bytes(), original)


class CoreCompatibilityTests(unittest.TestCase):
    def test_all_three_estimator_seam_dependencies_are_signature_pinned(
        self,
    ) -> None:
        dependencies = {
            "_verify_report_widths",
            "_authenticate_component",
            "bind_floor_artifact_evidence",
        }
        self.assertTrue(dependencies.issubset(generalized._CORE_SIGNATURES))
        core = generalized._fresh_original_core()
        for symbol in sorted(dependencies):
            with self.subTest(symbol=symbol):
                attacked = generalized._fresh_original_core()
                setattr(attacked, symbol, lambda: None)
                with self.assertRaisesRegex(
                    generalized.MintError, rf"{symbol} signature expected"
                ):
                    generalized._assert_core_interface(attacked)
        generalized._assert_core_interface(core)

    def test_mint_floor_artifact_signature_is_review_pinned(self) -> None:
        expected = (
            "(*, artifact_id: 'str', floor_path: 'Path', statement_path: 'Path', "
            "calibration_plan_path: 'Path', "
            "calibration_plan_relative_path: 'str', "
            "absolute_paths: 'ComponentPaths', comparative_paths: 'ComponentPaths', "
            "project_commit: 'str', project_tree_state: 'str', "
            "strict_validator: 'StrictValidator', "
            "consumption_semantics_id: 'str | None' = None, "
            "calibration_ledger_snapshot: 'CalibrationLedgerSnapshot | None' = None) "
            "-> 'Mapping[str, Any]'"
        )
        self.assertEqual(
            str(inspect.signature(mint1.mint_floor_artifact)),
            expected,
        )
        self.assertEqual(
            generalized._CORE_SIGNATURES["mint_floor_artifact"],
            expected,
        )

    def test_fresh_core_is_removed_from_sys_modules_after_load(self) -> None:
        core = generalized._fresh_original_core()
        self.assertNotIn(core.__name__, sys.modules)

    def test_missing_or_renamed_core_symbol_refuses_loudly(self) -> None:
        with self.assertRaisesRegex(
            generalized.MintError, "missing or renamed symbols"
        ):
            generalized._assert_core_interface(SimpleNamespace())

    def test_core_signature_drift_refuses_loudly(self) -> None:
        core = generalized._fresh_original_core()
        core.mint_floor_artifact = lambda: None
        with self.assertRaisesRegex(
            generalized.MintError, "mint_floor_artifact signature expected"
        ):
            generalized._assert_core_interface(core)

    def test_repr_spoofed_sentinel_default_refuses_loudly(self) -> None:
        class _FauxNone:
            def __repr__(self) -> str:
                return "None"

        core = generalized._fresh_original_core()
        core.mint_floor_artifact.__kwdefaults__[
            "calibration_ledger_snapshot"
        ] = _FauxNone()
        self.assertEqual(
            str(inspect.signature(core.mint_floor_artifact)),
            generalized._CORE_SIGNATURES["mint_floor_artifact"],
        )
        with self.assertRaisesRegex(
            generalized.MintError,
            "calibration_ledger_snapshot default is not the None sentinel",
        ):
            generalized._assert_core_interface(core)


if __name__ == "__main__":
    unittest.main()


class Block5V2MinimumTests(unittest.TestCase):
    def test_ten_repeat_five_quad_minimum_is_sealed_five(self):
        from tests.b5_analysis.test_mint_kept_units import case, build
        artifact, _components = build(case("t2"))
        self.assertTrue(all(cell["eligibility"]["minimum_claim_n"] == 5 for cell in artifact["cells"]))
        self.assertTrue(all(cell["floor_gate_j"] == 2.899596205228953 for cell in artifact["cells"]))
