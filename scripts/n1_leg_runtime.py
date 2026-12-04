#!/usr/bin/env python3
"""Run the single kit-bound RL-238 member from the cadence span runner."""

from __future__ import annotations

import argparse
import csv
from dataclasses import replace
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from joulewise import adapters
from joulewise.cadence import n1_edge as n1
from joulewise.clock import SystemClock
from joulewise.controller import run_benchmark, cooldown_gate
from joulewise.schemas import BenchmarkConfig, CampaignPolicy, RunStatus


ROW_NAME = "n1-row.json"
STAMP_FIELDS = ("epoch_s", "monotonic_before_s", "monotonic_after_s", "wall_resolution_s",
                "monotonic_resolution_s")


def _support_fractions(bundle, stamp):
    """Return the final nominal support fraction and conservative anchor endpoints."""
    metadata = json.loads((bundle / "metadata.json").read_text())
    anchor = (metadata.get("uncertainty_evidence") or {}).get("clock_anchor") or {}
    if anchor.get("status") != "bounded":
        return None
    timestamp = stamp["epoch_s"]
    half_width = stamp["wall_resolution_s"] + (stamp["monotonic_after_s"] - stamp["monotonic_before_s"]) / 2
    point = anchor["first_sample_end_point_epoch_s"]
    left = anchor["admissible_lower_epoch_s"] - point
    right = anchor["admissible_upper_epoch_s"] - point
    with (bundle / "power_trace.csv").open(newline="") as handle:
        for item in csv.DictReader(handle):
            if not item.get("interval_start_s") or not item.get("interval_end_s"):
                continue
            start = float(item["interval_start_s"])
            end = float(item["interval_end_s"])
            if start <= timestamp < end:
                width = end - start
                return {
                    "fraction": (timestamp - start) / width,
                    "same_support_lower_fraction": (timestamp - start - right - half_width) / width,
                    "same_support_upper_fraction": (timestamp - start - left + half_width) / width,
                    "support_start_epoch_s": start, "support_end_epoch_s": end,
                }
    return None


def timing_row(bundle):
    with (bundle / "events.jsonl").open() as handle:
        events = [json.loads(line) for line in handle]
    timings = {event["phase"]: event["metadata"] for event in events if event["event_type"] == "n1_timing"}
    phase = timings.get("prefill_start")
    output = timings.get("decode_end", {})
    return {
        "timing": {name: {key: stamp[key] for key in STAMP_FIELDS} for name, stamp in timings.items()},
        "stamps": {
            "quiet_start_s": phase.get("quiet_start_s") if phase is not None else None,
            "prefill_start_s": _phase_stamp(events, "phase_start", "prefill"),
            "prefill_end_s": _phase_stamp(events, "phase_end", "prefill"),
            "decode_start_s": _phase_stamp(events, "phase_start", "decode"),
            "decode_end_s": _phase_stamp(events, "phase_end", "decode"),
            "fence_call_s": (timings.get("prefill_fence_enter") or {}).get("epoch_s"),
        },
        "ordering": _ordering(timings),
        "phase_reference": phase["reference"] if phase is not None else None,
        "start_target_epoch_s": phase["target_epoch_s"] if phase is not None else None,
        "projected_start_fraction": phase["projected_realized_fraction"] if phase is not None else None,
        "realized_start_support": _support_fractions(bundle, phase) if phase is not None else None,
        "output_tokens": output.get("output_tokens"),
        "token_ids_sha256": output.get("token_ids_sha256"),
    }


def _phase_stamp(events, event_type, phase):
    stamps = [event["timestamp_s"] for event in events
              if event["event_type"] == event_type and event["phase"] == phase]
    return stamps[0] if len(stamps) == 1 else None


def _ordering(timings):
    keys = {
        "fence_call_mono_ns": "prefill_fence_enter",
        "fence_return_mono_ns": "prefill_complete",
        "decode_submit_mono_ns": "decode_submit",
    }
    if not set(keys.values()) <= timings.keys():
        return None
    return {
        **{name: round(timings[event]["monotonic_after_s"] * 1e9) for name, event in keys.items()},
        "decode_submissions_before_fence": timings["decode_submit"]["decode_submissions_before_fence"],
    }


def validate_workload(config, spec):
    sampling = config.sampling
    workload = config.workload_profile
    target = config.hardware_target
    if (
        target.transport.value != "local" or target.runtime_backend.value != "mlx"
        or target.telemetry_backend.value != "powermetrics"
        or sampling.power_hz != 10 or sampling.idle_seconds != 57.6 or sampling.warmup_seconds != 5
        or workload.output_tokens != 512 or not workload.prompt_text or workload.suite_manifest_ref is not None
        or workload.warmup_runs != 1 or workload.repetitions != 1 or config.schema_extensions
        or config.quantization.bits != 4 or not config.model.revision
        or not config.model.tokenizer_json_sha256 or not config.model.chat_template_sha256
    ):
        raise ValueError("N1 requires the pinned Part 1 single-request config")
    if workload.prompt_token_expectation and workload.prompt_token_expectation.token_count != n1.WORKLOADS[spec["workload"]]:
        raise ValueError("N1 config prompt expectation differs from its workload")


def run_leg(args):
    spec = n1.validate_spec(json.loads(args.leg_spec.read_text()))
    inputs, _ = n1.read_inputs(args.inputs, args.inputs_sha256)
    selected = inputs["configs"][f"{spec['model']}/{spec['workload']}"]
    _, raw = n1.pinned_input(args.inputs.parent, selected)
    config = BenchmarkConfig.from_mapping(json.loads(raw))
    validate_workload(config, spec)
    policy_path, policy_raw = n1.pinned_input(args.inputs.parent, inputs["policy"])
    policy = CampaignPolicy.from_mapping(json.loads(policy_raw))
    if (
        policy.cooldown.cap_s != n1.COOLDOWN_CAP_S or not policy.idle_admission.enabled
        or not policy.cooldown.require_thermal_nominal or policy.post_window_sampling_dwell_s != 1.0
    ):
        raise ValueError("N1 requires Part 1 idle admission, cooldown and post-window dwell")
    args.output.mkdir()
    os.environ.update({
        "JOULEWISE_N1_ARM": spec["arm"],
        "JOULEWISE_N1_START_PHASE": str(spec["phase_cmd"]),
        "JOULEWISE_N1_SEED": str(spec["seed"]),
        "JOULEWISE_N1_PROMPT_TOKENS": str(n1.WORKLOADS[spec["workload"]]),
        "JOULEWISE_N1_OBSERVED_ORIGIN": str(args.observed_origin),
        "JOULEWISE_CAMPAIGN_POLICY_PATH": str(policy_path),
        "JOULEWISE_CAMPAIGN_POLICY_SHA256": inputs["policy"]["sha256"],
    })
    clock = SystemClock()
    row = n1.run_row(spec, "failed")
    config = replace(config, run_id=row["run_id"])
    bundle, result = run_benchmark(config, args.output, clock)
    evidence = timing_row(bundle)
    cooldown = "unavailable"
    if result.idle_baseline is not None and result.idle_baseline.idle_window_suspect is False:
        telemetry, failure = adapters.resolve_telemetry(config, clock)
        if telemetry is None:
            raise ValueError(f"N1 cooldown telemetry unavailable ({failure.failure_reason.value})")
        gate = cooldown_gate(
            telemetry, result.idle_baseline, config, clock,
            run_id=f"{config.run_id}-cooldown", policy=policy.cooldown,
        )
        cooldown = gate["result"]
    if result.status is RunStatus.SUCCEEDED and evidence["output_tokens"] == 512 and cooldown == "recovered":
        row.update(status="completed", bundle=bundle.relative_to(args.output.parents[2]).as_posix())
    elif cooldown == "cap_hit":
        row["status"] = "over_cap"
    if result.failure_reason is not None:
        row["part1_exclusions"].append(result.failure_reason.value)
    reference = evidence["phase_reference"]
    row.update(
        output_tokens=evidence["output_tokens"], output_token_ids_sha256=evidence["token_ids_sha256"],
        stamps=evidence["stamps"], ordering=evidence["ordering"],
        phase_fallback=reference is not None and reference["method"] == "first_observed_record",
    )
    with (args.output / "n1-timing.json").open("xb") as handle:
        handle.write(n1.encode(evidence | {"config_sha256": selected["sha256"], "cooldown": cooldown}))
    with (args.output / ROW_NAME).open("xb") as handle:
        handle.write(n1.encode(row))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("inputs", "leg-spec", "output", "observed-origin"):
        parser.add_argument(f"--{arg}", required=True, type=Path)
    parser.add_argument("--inputs-sha256", required=True)
    args = parser.parse_args()
    try:
        return run_leg(args)
    except (OSError, ValueError) as error:
        # Do not project config contents or run results onto the caller's stdout.
        print(f"N1 leg refused ({type(error).__name__})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
