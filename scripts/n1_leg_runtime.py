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
from joulewise.adapters.n1_mlx import N1Registry
from joulewise.adapters.n1_timing import EdgeOptions, whole_quiet_records
from joulewise.cadence import n1_edge as n1
from joulewise.clock import SystemClock
from joulewise.controller import (
    _experiment_cooldown_anchor, _experiment_cooldown_reference_eligibility,
    cooldown_gate, run_benchmark,
)
from joulewise.cooldown_anchor import cooldown_anchor_eligibility, idle_baseline_from_anchor
from joulewise.interfaces import AdapterFailure
from joulewise.schemas import AdmissionFailureAction, BenchmarkConfig, CampaignPolicy, RunStatus


ROW_NAME = "n1-row.json"
STAMP_FIELDS = ("epoch_s", "monotonic_before_s", "monotonic_after_s", "wall_resolution_s",
                "monotonic_resolution_s")


def _start_support(bundle, stamp):
    """Return the final start fractions and the number of whole quiet records."""
    metadata = json.loads((bundle / "metadata.json").read_text())
    anchor = (metadata.get("uncertainty_evidence") or {}).get("clock_anchor") or {}
    if anchor.get("status") != "bounded":
        return None, None
    timestamp = stamp["epoch_s"]
    half_width = stamp["wall_resolution_s"] + (stamp["monotonic_after_s"] - stamp["monotonic_before_s"]) / 2
    point = anchor["first_sample_end_point_epoch_s"]
    left = anchor["admissible_lower_epoch_s"] - point
    right = anchor["admissible_upper_epoch_s"] - point
    with (bundle / "power_trace.csv").open(newline="") as handle:
        supports = [(float(item["interval_start_s"]), float(item["interval_end_s"]))
                    for item in csv.DictReader(handle) if item.get("interval_start_s") and item.get("interval_end_s")]
    quiet_records = whole_quiet_records(supports, stamp["quiet_start_s"], timestamp)
    for start, end in supports:
        if start <= timestamp < end:
            width = end - start
            return {
                "fraction": (timestamp - start) / width,
                "same_support_lower_fraction": (timestamp - start - right - half_width) / width,
                "same_support_upper_fraction": (timestamp - start - left + half_width) / width,
                "support_start_epoch_s": start, "support_end_epoch_s": end,
            }, quiet_records
    return None, quiet_records


def timing_row(bundle):
    with (bundle / "events.jsonl").open() as handle:
        events = [json.loads(line) for line in handle]
    timings = {event["phase"]: event["metadata"] for event in events if event["event_type"] == "n1_timing"}
    phase = timings.get("prefill_start")
    support, quiet_records = _start_support(bundle, phase) if phase is not None else (None, None)
    output = timings.get("decode_end", {})
    ordering = _ordering(timings)
    decode_submit = timings.get("decode_submit")
    decode_submitted = timings.get("decode_submitted")
    stage_starts = {e["phase"]: e["timestamp_s"] for e in events if e["event_type"] == "stage_started"}
    phase_starts = {e["phase"]: e["timestamp_s"] for e in events if e["event_type"] == "phase_start"}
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
        "ordering": ordering,
        "realized_gap_ms": (ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"]) / 1e6
        if ordering is not None else None,
        "decode_prep_remaining_ms": timings.get("decode_ready", {}).get("remaining_ms"),
        "submit_call_ms": (decode_submitted["monotonic_after_s"] - decode_submit["monotonic_after_s"]) * 1000
        if decode_submitted is not None and decode_submit is not None else None,
        "phase_wait_overshoot_ms": phase["wait_overshoot_ms"] if phase is not None else None,
        "stage_wall_s": {e["phase"]: e["timestamp_s"] - stage_starts[e["phase"]]
                         for e in events if e["event_type"] == "stage_completed" and e["phase"] in stage_starts},
        "request_phase_wall_s": {e["phase"]: e["timestamp_s"] - phase_starts[e["phase"]]
                                 for e in events if e["event_type"] == "phase_end" and e["phase"] in phase_starts},
        "phase_reference": phase["reference"] if phase is not None else None,
        "start_target_epoch_s": phase["target_epoch_s"] if phase is not None else None,
        "projected_start_fraction": phase["projected_grid_fraction"] if phase is not None else None,
        "realized_start_support": support,
        "whole_quiet_records": quiet_records,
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


def write_sidecar(path, value):
    temporary = path.with_suffix(".tmp")
    with temporary.open("xb") as handle:
        handle.write(n1.encode(value))
        handle.flush()
        os.fsync(handle.fileno())
    temporary.rename(path)


def read_sidecar(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return None


def cooldown_before_run(directory, row, config, clock, policy, policy_sha):
    """Carry Part 1's preceding cooldown result across the leg processes."""
    seq = row["seq"]
    policy_binding = {"policy_sha256": policy_sha, "before_run": row["run_id"]}
    if seq == 1:
        note = policy_binding | {"result": "first_run_exempt"}
    else:
        previous = read_sidecar(directory / f"reference-{seq - 1:03d}.json")
        anchor = read_sidecar(directory / "frozen-anchor.json")
        eligible = cooldown_anchor_eligibility(previous, policy_sha)["eligible"]
        reference = previous if eligible else anchor
        baseline = (idle_baseline_from_anchor(reference)
                    if cooldown_anchor_eligibility(reference, policy_sha)["eligible"] else None)
        after_run = f"{row['run_id'].rsplit('-', 1)[0]}-l{seq - 1:03d}"
        note = policy_binding | {"after_run": after_run, "result": "unknown"}
        if baseline is not None:
            note.update(reference_selection="preceding_eligible_baseline" if eligible else "frozen_clean_anchor",
                        reference_run=reference["bundle_id"])
            telemetry, failure = adapters.resolve_telemetry(config, clock)
            if telemetry is not None:
                try:
                    note.update(cooldown_gate(telemetry, baseline, config, clock,
                                              run_id=f"{after_run}-cooldown", policy=policy.cooldown))
                except AdapterFailure as error:
                    note["failure_reason"] = error.failure_reason.value
            elif failure is not None:
                note["failure_reason"] = failure.failure_reason.value
        else:
            note["reference_selection"] = "none"
        if note["result"] not in {"recovered", "cap_hit"}:
            note["fail_closed_action"] = policy.idle_admission.on_fail.value
    write_sidecar(directory / f"after-{seq - 1:03d}.json", note)
    return note


def part1_exclusions(bundle, result):
    reasons = []
    quality = result.measurement_quality
    if quality is not None:
        if quality.cooldown_cap_hit is True:
            reasons.append("cooldown_cap_hit")
        if quality.idle_window_suspect is not False:
            reasons.append("idle_window_suspect" if quality.idle_window_suspect else "idle_window_suspect_unknown")
        if quality.runtime_cleanup_ok is False:
            reasons.append("runtime_cleanup_ok")
        if quality.remote_cleanup_failed:
            reasons.append("remote_cleanup_failed")
    metadata = json.loads((bundle / "metadata.json").read_text())
    admission = metadata.get("environment_admission") or {}
    if admission.get("claim_reason") == "environment_admission_failed":
        reasons.append("environment_admission_failed")
    if result.failure_reason is not None:
        reasons.append(result.failure_reason.value)
    return reasons


def run_leg(args):
    clock = SystemClock()
    started = clock.stamp().monotonic_after_s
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
        "JOULEWISE_CAMPAIGN_POLICY_PATH": str(policy_path),
        "JOULEWISE_CAMPAIGN_POLICY_SHA256": inputs["policy"]["sha256"],
    })
    row = n1.run_row(spec, "failed")
    config = replace(config, run_id=row["run_id"])
    span = args.output.parents[2]
    cooldown_dir = span / "n1-cooldown"
    cooldown_dir.mkdir(exist_ok=True)
    policy_sha = inputs["policy"]["sha256"]
    cooldown_started = clock.stamp().monotonic_after_s
    cooldown = cooldown_before_run(cooldown_dir, row, config, clock, policy, policy_sha)
    measurement_started = clock.stamp().monotonic_after_s
    extra = {}
    if cooldown["result"] == "cap_hit":
        extra["cooldown_cap_hit"] = True
        row["part1_exclusions"].append("cooldown_cap_hit")
    if cooldown.get("fail_closed_action"):
        row["part1_exclusions"].append("campaign_cooldown_evidence_missing")
        if policy.idle_admission.on_fail == AdmissionFailureAction.ABORT:
            write_sidecar(args.output / ROW_NAME, row)
            return 0
        extra["environment_admission_failed"] = True
    registry = N1Registry(
        clock, EdgeOptions(spec["arm"], spec["phase_cmd"], spec["seed"]),
        n1.WORKLOADS[spec["workload"]], args.observed_origin,
    )
    bundle, result = run_benchmark(config, args.output, clock, registry=registry, extra_metadata=extra or None)
    measurement_ended = clock.stamp().monotonic_after_s
    eligibility = _experiment_cooldown_reference_eligibility(bundle, result)
    if eligibility["eligible"]:
        anchor = _experiment_cooldown_anchor(bundle, result, eligibility, policy_sha256=policy_sha)
        if cooldown_anchor_eligibility(anchor, policy_sha)["eligible"]:
            write_sidecar(cooldown_dir / f"reference-{row['seq']:03d}.json", anchor)
            if not (cooldown_dir / "frozen-anchor.json").exists():
                write_sidecar(cooldown_dir / "frozen-anchor.json", anchor)
    evidence = timing_row(bundle)
    if result.status is RunStatus.SUCCEEDED and evidence["output_tokens"] == 512:
        row.update(status="completed", bundle=bundle.relative_to(span).as_posix())
    row["part1_exclusions"] = sorted(set(row["part1_exclusions"] + part1_exclusions(bundle, result)))
    reference = evidence["phase_reference"]
    row.update(
        output_tokens=evidence["output_tokens"], output_token_ids_sha256=evidence["token_ids_sha256"],
        stamps=evidence["stamps"], ordering=evidence["ordering"],
        phase_fallback=reference is not None and reference["method"] == "first_observed_record",
    )
    write_sidecar(args.output / "n1-timing.json", evidence | {
        "config_sha256": selected["sha256"], "cooldown": cooldown["result"],
        "slot_phase_wall_s": {
            "setup": cooldown_started - started,
            "cooldown": measurement_started - cooldown_started,
            "benchmark": measurement_ended - measurement_started,
            "export": clock.stamp().monotonic_after_s - measurement_ended,
        },
    })
    write_sidecar(args.output / ROW_NAME, row)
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
