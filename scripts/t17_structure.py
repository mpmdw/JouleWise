"""Outcome-blind structural checks for the single authorized T17 S0 attempt.

Authenticated local clearance and a restricted metadata projection are caller
obligations. The supplied smoke adapter alone owns the pinned CLI invocation.
"""

from __future__ import annotations

from fractions import Fraction
import math
import random

from scripts import t17_identity as identity, t17_terminal as terminal
from scripts.t17_terminal import absolute, digest, exact, integer, keys, real, require


ROWS = "n1_rows.jsonl"
CHECKS = "n1-smoke-checks.json"
SCHEMA = "n1-edge-v1/rows/1"
CONFIGS = {
    ("qwen3-1p7b", "P2048"): "0b17d19f63b6f431df5c3954772d3ad75db8b58fda005724e15cade5fcb95161",
    ("qwen3-8b", "D42"): "c9179def7d8a490bc80a68df2dbaa42db6926a9be8a04bdede70ff661edbc314",
}


def _members(leg):
    directory = f"legs/{leg}/runtime"
    return directory + "/n1-row.json", directory + "/n1-timing.json", f"clock/{leg}.json"


FILES = (terminal.RECEIPT, ROWS, CHECKS, *(key for leg in terminal.LEGS for key in _members(leg)))
NS = 10**9
PRE_STAGES = ("validate", "prepare", "idle_baseline", "warmup")
POST_STAGES = ("idle_drift_sentinel", "cleanup", "reduce")
ALLOWED_STAGES = frozenset((*PRE_STAGES, "measured_run", *POST_STAGES))


def _half_ulp(value):
    return Fraction(math.ulp(value)) / 2


def _ns_ulp(ticks):
    return Fraction(math.ulp(float(ticks))) / (2 * NS)


def _clock_pair(pair):
    require(type(pair) is list and len(pair) == 2 and all(0 < integer(v) < 2**63 for v in pair))
    return pair


def _clearance(ctx):
    terminal.context(ctx, ("kit_path", "production_root", "free_bytes", "clearance",
                           "last_arm", "recovery_s", "reserved_end"), FILES)
    root = absolute(ctx["production_root"])
    kit = absolute(ctx["kit_path"])
    output = absolute(ctx["output"])
    require(root == output.parent)
    identity.require_disjoint_paths((output, kit))
    require(kit.name == f"n1-edge-smoke-{terminal.KIT}.json")
    require(integer(ctx["free_bytes"]) >= 25_000_000_000)
    require(ctx["checked_at"] >= ctx["t0"] + 10970)
    # The later approved reservation includes the complete recovery allowance.
    # The independent resolution must have reached it on each admission clock.
    last, recovery, end = (integer(ctx[k]) for k in ("last_arm", "recovery_s", "reserved_end"))
    require(ctx["armed_at"] <= last <= ctx["t0"] + 600)
    require(last + 180 <= terminal.EXPIRES and terminal._legal_plan(last + 600))
    require(recovery > 0 and end >= last + 600 + 10970 + recovery)
    proof = ctx["clearance"]
    wall, tick = _clock_pair(proof["reservation_begin"])
    wall_end, tick_end = _clock_pair(proof["reservation_end"])
    finished = _clock_pair(proof["finished_at"])
    require(wall < ctx["t0"] * NS and wall_end == end * NS and tick_end == tick + wall_end - wall)
    require(wall_end <= finished[0] <= ctx["checked_at"] * NS and tick_end <= finished[1])
    bound = {k: ctx[k] for k in (*terminal.BINDINGS, "production_root", "output", "kit_path")}
    exact(proof, dict(bound, reservation_begin=[wall, tick], reservation_end=[wall_end, tick_end],
                      finished_at=finished, receipt_sha256=ctx["sha256"][terminal.RECEIPT],
                      terminal_clean=True, custody_accepted=True, storage_accepted=True,
                      restoration_complete=True, reserved_end_elapsed=True, locally_cleared=True))


def _clock(view):
    # This is an allowlisted projection. The genuine metadata may contain other fields.
    expected = {"uncertainty_evidence": {"clock_anchor": {"status": "bounded"}}}
    if "clock_step_suspect" in view:
        expected["clock_step_suspect"] = False
    exact(view, expected)


def _phase(timing, stamps, spec):
    ref = timing["phase_reference"]
    keys(ref, ("method", "epoch_s", "period_s", "lower_epoch_s", "upper_epoch_s"))
    fallback = ref["method"] == "first_observed_record"
    epoch, period = real(ref["epoch_s"]), real(ref["period_s"])
    require(0 < epoch <= stamps["prefill_start_s"] and period > 0)
    if fallback:
        require(ref["lower_epoch_s"] is None and ref["upper_epoch_s"] is None)
        phase = random.Random(spec["seed"]).random()
    else:
        require(ref["method"] == "projected_sampler_map")
        require(real(ref["lower_epoch_s"]) <= epoch <= real(ref["upper_epoch_s"]))
        phase = spec["phase_cmd"]
    # Match the pinned timer's floating-point operations in their original order.
    earliest = stamps["quiet_start_s"] + 0.65
    origin = epoch + phase * period
    target = origin + math.ceil((earliest - origin) / period) * period
    exact(timing["start_target_epoch_s"], target)
    start = stamps["prefill_start_s"]
    exact(timing["projected_start_fraction"], ((start - epoch) / period) % 1.0)
    require(0 <= real(timing["phase_wait_overshoot_ms"]) <= 5)
    require(integer(timing["whole_quiet_records"]) >= 3)
    support = timing["realized_start_support"]
    keys(support, ("fraction", "same_support_lower_fraction", "same_support_upper_fraction",
                   "support_start_epoch_s", "support_end_epoch_s"))
    left, right = real(support["support_start_epoch_s"]), real(support["support_end_epoch_s"])
    require(0 < left <= start < right)
    fraction = real(support["fraction"])
    require(0 <= fraction < 1 and fraction == (start - left) / (right - left))
    # The bounded anchor brackets the first-sample point. Even with zero
    # anchor offsets the pin includes the prefill stamp's own uncertainty.
    # Keep the producer's operation order. Adjacent supports are allowed.
    p = timing["timing"]["prefill_start"]
    half = p["wall_resolution_s"] + (p["monotonic_after_s"] - p["monotonic_before_s"]) / 2
    require(real(support["same_support_lower_fraction"]) <= (start - left - half) / (right - left))
    require(real(support["same_support_upper_fraction"]) >= (start - left + half) / (right - left))
    return fallback, fraction


def _points(points, arm, step):
    sequence = ["prefill_start"]
    if arm != "native":
        sequence += ["prefill_submit", "prefill_fence_enter", "prefill_complete", "gap_idle_end"]
        if arm == "sync1000":
            sequence.append("decode_ready")
        sequence += ["decode_submit", "decode_submitted"]
    sequence += ["host_first_token", "decode_end"]
    keys(points, sequence)
    epoch, mono = step["started"]["epoch_s"], step["started"]["monotonic_ns"] / 1e9
    for name in sequence:
        p = points[name]
        keys(p, ("epoch_s", "monotonic_before_s", "monotonic_after_s",
                 "wall_resolution_s", "monotonic_resolution_s"))
        require(real(p["wall_resolution_s"]) > 0 and real(p["monotonic_resolution_s"]) > 0)
        require(epoch <= real(p["epoch_s"]))
        require(mono <= real(p["monotonic_before_s"]) <= real(p["monotonic_after_s"]))
        epoch, mono = p["epoch_s"], p["monotonic_after_s"]
    require(epoch <= step["ended"]["epoch_s"] and mono <= step["ended"]["monotonic_ns"] / 1e9)


def _ordering(timing, arm, step):
    points, stamps = timing["timing"], timing["stamps"]
    _points(points, arm, step)
    keys(stamps, ("quiet_start_s", "prefill_start_s", "prefill_end_s",
                  "decode_start_s", "decode_end_s", "fence_call_s"))
    require(step["started"]["epoch_s"] <= real(stamps["quiet_start_s"])
            < real(stamps["prefill_start_s"]) <= real(stamps["prefill_end_s"])
            <= real(stamps["decode_start_s"]) <= points["host_first_token"]["epoch_s"]
            <= real(stamps["decode_end_s"]) <= points["decode_end"]["epoch_s"])
    exact(stamps["prefill_start_s"], points["prefill_start"]["epoch_s"])
    order = gap = preparation = submitted = None
    if arm == "native":
        require(stamps["fence_call_s"] is None)
    else:
        exact(stamps["fence_call_s"], points["prefill_fence_enter"]["epoch_s"])
        exact(stamps["prefill_end_s"], points["prefill_complete"]["epoch_s"])
        exact(stamps["decode_start_s"], points["decode_submit"]["epoch_s"])
        ticks = {key: p["monotonic_after_s"] for key, p in points.items()}
        finish, submit = ticks["prefill_complete"], ticks["decode_submit"]
        order = dict(fence_call_mono_ns=round(ticks["prefill_fence_enter"] * 1e9),
                     fence_return_mono_ns=round(finish * 1e9), decode_submit_mono_ns=round(submit * 1e9),
                     decode_submissions_before_fence=0)
        gap_ns = order["decode_submit_mono_ns"] - order["fence_return_mono_ns"]
        gap = gap_ns / 1e6
        submitted = (ticks["decode_submitted"] - submit) * 1000
        if arm == "sync1000":
            require(995_000_000 <= gap_ns <= 1_005_000_000)
            # Preparation is host work. The submission stamp cannot establish device start.
            require(ticks["gap_idle_end"] >= finish + 1.0 - 0.020)
            preparation = (finish + 1.0 - ticks["decode_ready"]) * 1000
    exact(timing["ordering"], order)
    exact(timing["realized_gap_ms"], gap)
    exact(timing["submit_call_ms"], submitted)
    exact(timing["decode_prep_remaining_ms"], preparation)
    return order


def _durations(timing, step, wall):
    phases = timing["slot_phase_wall_s"]
    keys(phases, ("setup", "cooldown", "benchmark", "export"))
    require(all(real(value) >= 0 for value in phases.values()))
    # Retain the outer attempt limit, independently of monotonic containment.
    require(0 < phases["benchmark"] and sum(phases.values()) <= wall)
    # slot_phase_wall_s, step monotonic_ns, timing monotonic_*_s, and start_phase
    # wait/overshoot share the same monotonic clock domain. step monotonic_ns is
    # floor-truncated via int(clock.monotonic() * 1e9).
    points, stamps = timing["timing"], timing["stamps"]
    s0, s1 = step["started"]["monotonic_ns"], step["ended"]["monotonic_ns"]
    pre_before = points["prefill_start"]["monotonic_before_s"]
    pre_after = points["prefill_start"]["monotonic_after_s"]
    dec_after = points["decode_end"]["monotonic_after_s"]
    eps_s0, eps_s1 = _ns_ulp(s0), _ns_ulp(s1)
    # M1: total slot phases fit inside the monotonic step span.
    require(sum(Fraction(v) for v in phases.values())
            <= Fraction(s1 - s0 + 1, NS) + eps_s0 + eps_s1
            + sum(_half_ulp(v) for v in phases.values()))
    # M2a: setup + cooldown finish before prefill_start.monotonic_before_s.
    setup, cooldown = phases["setup"], phases["cooldown"]
    pre_sum = Fraction(setup) + Fraction(cooldown)
    pre_err = eps_s0 + _half_ulp(setup) + _half_ulp(cooldown)
    require(pre_sum <= Fraction(pre_before) - Fraction(s0, NS) + pre_err)
    # M2b: setup + cooldown + start_phase monotonic wait + overshoot fit before prefill_start.monotonic_after_s.
    wait_s = timing["start_target_epoch_s"] - stamps["quiet_start_s"]
    require(wait_s >= 0)
    overshoot_ms = timing["phase_wait_overshoot_ms"]
    # sleep_until rechecks monotonic time before taking the first stamp.
    # Thus deadline <= pre_before. Compute in the producer's operation order.
    require((pre_after - pre_before) * 1000 <= overshoot_ms)
    wait_err = (_half_ulp(pre_after)
                + _half_ulp(overshoot_ms / 1000.0 + math.ulp(overshoot_ms) / 1000.0)
                + Fraction(math.ulp(overshoot_ms)) / 2000)
    require(pre_sum + Fraction(wait_s) + Fraction(overshoot_ms) / 1000
            <= Fraction(pre_after) - Fraction(s0, NS) + pre_err + wait_err)
    # M3: export starts at or after decode_end.monotonic_after_s and ends by step end.
    export = phases["export"]
    require(Fraction(export) <= Fraction(s1 + 1, NS) - Fraction(dec_after) + eps_s1 + _half_ulp(export))
    # M4: the frozen producer brackets run_benchmark with two monotonic stamps.
    # IEEE-754 subtraction monotonicity makes this exact without extra slack.
    require(dec_after - pre_before <= phases["benchmark"])
    # benchmark also encloses the initial quiet stamp and wait. Reuse the
    # same allowance for rounding the deadline and converting the overshoot.
    require(Fraction(dec_after) - Fraction(pre_after) + Fraction(wait_s) + Fraction(overshoot_ms) / 1000
            <= Fraction(phases["benchmark"]) + _half_ulp(phases["benchmark"]) + wait_err)
    # stage_wall_s and request_phase_wall_s are wall-clock (time.time()) differences
    # checked strictly within the wall-clock domain against step/stamps/points epoch_s.
    stages = timing["stage_wall_s"]
    require(type(stages) is dict and stages and stages.keys() <= ALLOWED_STAGES)
    require(all(0 <= real(value) <= wall for value in stages.values()))
    request = timing["request_phase_wall_s"]
    require(type(request) is dict and request.keys() <= {"tokenize", "generation_setup", "prefill", "decode"})
    require(all(0 <= real(value) <= wall for value in request.values()))
    for name in ("prefill", "decode"):
        exact(request[name], stamps[name + "_end_s"] - stamps[name + "_start_s"])
    w0, w1 = step["started"]["epoch_s"], step["ended"]["epoch_s"]
    wq, wd = stamps["quiet_start_s"], points["decode_end"]["epoch_s"]
    # W1: sequential stages fit inside the wall-clock step span.
    require(sum(Fraction(v) for v in stages.values())
            <= Fraction(w1) - Fraction(w0) + sum(_half_ulp(v) for v in stages.values()))
    # W2: pre-measured_run stages + tokenize + generation_setup finish before quiet_start_s.
    pre_wall = [stages[k] for k in PRE_STAGES if k in stages]
    pre_req = [request[k] for k in ("tokenize", "generation_setup") if k in request]
    require(sum(Fraction(v) for v in (*pre_wall, *pre_req))
            <= Fraction(wq) - Fraction(w0) + sum(_half_ulp(v) for v in (*pre_wall, *pre_req)))
    # W3: post-measured_run stages start after decode_end.epoch_s.
    post_wall = [stages[k] for k in POST_STAGES if k in stages]
    require(sum(Fraction(v) for v in post_wall)
            <= Fraction(w1) - Fraction(wd) + sum(_half_ulp(v) for v in post_wall))
    # W4: when measured_run is present, it encloses tokenize, generation_setup, and [quiet_start_s, decode_end].
    if "measured_run" in stages:
        measured = stages["measured_run"]
        require(sum(Fraction(v) for v in pre_req) + (Fraction(wd) - Fraction(wq))
                <= Fraction(measured) + _half_ulp(measured) + sum(_half_ulp(v) for v in pre_req))


def _member(index, spec, row, check, step, wall, docs):
    leg, arm = spec["leg_id"], spec["arm"]
    cell = spec["model"], spec["workload"]
    copy_key, timing_key, clock_key = _members(leg)
    _clock(docs[clock_key])
    exact(row, docs[copy_key])
    timing = docs[timing_key]
    keys(timing, ("timing", "stamps", "ordering", "realized_gap_ms", "decode_prep_remaining_ms",
                  "submit_call_ms", "phase_wait_overshoot_ms", "stage_wall_s", "request_phase_wall_s",
                  "phase_reference", "start_target_epoch_s", "projected_start_fraction",
                  "realized_start_support", "whole_quiet_records", "output_tokens", "token_ids_sha256",
                  "config_sha256", "cooldown", "slot_phase_wall_s"))
    exact(timing["config_sha256"], CONFIGS[cell])
    exact(timing["output_tokens"], 512)
    token_hash = digest(timing["token_ids_sha256"])
    require(token_hash != terminal._sha(b"[]"))
    cooldown = "first_run_exempt" if index == 1 else "recovered"
    require(timing["cooldown"] == cooldown)
    order = _ordering(timing, arm, step)
    fallback, fraction = _phase(timing, timing["stamps"], spec)
    _durations(timing, step, wall)
    run_id = f"{terminal.CAMPAIGN}-{leg.lower()}"
    exact(row, dict(schema=SCHEMA, kind="run", span_id="S0", seq=index, run_id=run_id,
                    model=spec["model"], workload=spec["workload"], arm=arm,
                    phase_cmd=spec["phase_cmd"], gap_ms_cmd=spec["gap_ms"],
                    status="completed", bundle=f"legs/{leg}/runtime/{run_id}", part1_exclusions=[],
                    battery_assist=None, quiet_cpu_ok=None, phase_fallback=fallback,
                    output_tokens=512, output_token_ids_sha256=token_hash, stamps=timing["stamps"],
                    ordering=order))
    size = integer(check["disk_bytes"])
    require(size > 0)
    exact(check, dict(leg_id=leg, arm=arm, status="completed", disk_bytes=size, slot_wall_s=wall,
                      preceding_cooldown=cooldown, realized_gap_ms=timing["realized_gap_ms"],
                      decode_prep_remaining_ms=timing["decode_prep_remaining_ms"],
                      submit_call_ms=timing["submit_call_ms"],
                      sync1000_gap_pass=True if arm == "sync1000" else None,
                      phase_wait_overshoot_ms=timing["phase_wait_overshoot_ms"],
                      phase_wait_pass=True, quiet_records_pass=True, ordering=order))
    origin = timing["phase_reference"]["epoch_s"] if fallback else None
    return cell, arm, token_hash, fraction, origin


def _check(ctx, docs, specs):
    rows = docs[ROWS]
    require(len(rows) == 13)
    exact(rows[0], dict(schema=SCHEMA, kind="span", span_id="S0", counted=False, kit_sha256=terminal.KIT,
                        n1_pin=terminal.PIN, master_seed=terminal.SEED, os_build="25G429",
                        part1_os_build="25G83", span_exclusion=None, close_status="clean",
                        bracket=dict(status="not_wired", b_s=None)))
    checks = docs[CHECKS]
    runs = checks["runs"]
    require(type(runs) is list and len(runs) == 12)
    exact(checks, dict(soak_pass=True, phase_wait_pass=True, quiet_records_pass=True,
                       sync1000_gap_pass=True, runs=runs))
    receipt = docs[terminal.RECEIPT]
    steps = terminal.receipt_steps(ctx, receipt, specs)
    proof = ctx["clearance"]
    require(proof["reservation_begin"][1] < receipt["started"]["monotonic_ns"]
            <= receipt["ended"]["monotonic_ns"] <= proof["finished_at"][1])
    tokens, spread = {}, {}
    # The first observed epoch is persisted once for the entire span.
    origins = set()
    for i, (spec, row, check, leg) in enumerate(zip(specs, rows[1:], runs, receipt["legs"], strict=True), 1):
        wall = leg["attempts"][0]["wall_s"]
        step = steps[spec["leg_id"] + ".a1"]
        cell, arm, token_hash, fraction, origin = _member(i, spec, row, check, step, wall, docs)
        if origin is not None:
            origins.add(origin)
        require(tokens.setdefault(cell, token_hash) == token_hash)
        spread.setdefault((cell, arm), []).append(fraction)
    require(len(spread) == 6 and tokens.keys() == CONFIGS.keys())
    require(len(origins) <= 1)
    if origins:
        # All attempts use the first successful sampler parse, even if the
        # first leg itself used a projected clock map.
        first = specs[0]["leg_id"]
        first_timing = docs[_members(first)[1]]
        require(steps[first + ".a1"]["started"]["epoch_s"] <= next(iter(origins))
                <= first_timing["stamps"]["prefill_start_s"])
    for first, second in spread.values():
        distance = abs(first - second)
        require(min(distance, 1 - distance) >= 0.25)


def clean(ctx, read, smoke) -> bool:
    """Call only the trusted smoke adapter, once and only after independent checks."""
    try:
        _clearance(ctx)
        specs = terminal.schedule()
        docs = terminal.records(ctx, read, FILES)
        _check(ctx, docs, specs)
        argv = ("--smoke", ctx["output"] + "/" + ROWS, "--smoke-kit", ctx["kit_path"],
                "--production-root", ctx["production_root"])
        exact(smoke(argv), (0, b"", b""))
        return True
    except (Exception, SystemExit):
        # No callback diagnostics, values or exception payloads cross this boundary.
        return False
