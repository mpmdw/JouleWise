#!/usr/bin/env python3
"""Campaign span runner, runner kind ``cadence-legs-v1`` (RL-149 section 2; section 5 item 6).

    python3.13 -B scripts/cadence_legs_runner.py run --kit KIT.json --output DIR --deadline EPOCH \\
        [--legs L001,L002,L003] [--batch-window HH:MM-HH:MM] [--pmset-bin PATH]
    python3.13 -B scripts/cadence_legs_runner.py plan --kit KIT.json [--legs ...] [--t0 EPOCH] [--batch-window ...]
    python3.13 -B scripts/cadence_legs_runner.py mock --kit KIT.json --output DIR [--legs ...] \\
        [--t0-local 2026-11-15T13:20] [--contaminate L002] [--g0-timeout L005]
    python3.13 -B scripts/cadence_legs_runner.py pin-kit KIT.json --commit SHA [--write]

``run`` is launched ONLY by ``launch_cadence_span.py launch`` (the R0/R1 desk launcher's procedure:
LaunchAgent, the desk fence, Spotlight paused). One span, agent-free:

1. preflight: the kit validates; HEAD is the kit's frozen commit and every frozen path's
   working-tree bytes hash as the kit says; no night agent loaded; AC power; condition-13
   sources at HEAD; the agent census, KM003C and volume feeds start (the R1 smoke's own feeds);
   AC powermode 0 read back; display sleep and dwell; for N1, Part 1's campaign environment
   preflight (``run_campaign.campaign_environment_preflight``) under the manifest's policy, written
   once to ``n1-environment-preflight.json`` and passed to every leg child as Part 1 passes it;
2. the plan adapter sizes the span from the kit and the roster (``joulewise.cadence.legs.plan_span``)
   and must fit before ``--deadline``;
3. ONE fresh soak (the night's idle_soak path, verbatim, via ``run_align_r1_smoke.soak_child``);
4. the roster's legs in the kit's seeded order. Each leg is one ``cadence-leg`` runtime
   invocation (``scripts/cadence_leg_runtime.py``) that runs its own G0 and is admitted by it.
   Batch admission: no soak overlaps a blackout and no leg starts in one (RL-149 section 2.9
   item 4); a leg in flight finishes. Per-leg redo: RL-72 E2's load rule (above 0.5 core for 60 s,
   ``cadence_r1_rehearsal.os_load_verdict``) redoes the leg, up to the kit's ``redo_quota`` per span;
   a rejected attempt is kept as ``runtime.rejected<N>``. A G0 timeout or a cut turn is recorded
   and the span goes on (the leg is not admitted). A leg runtime that refuses or fails stops the span;
5. close: Automatic restore, feeds stopped and hashed, ``runner_receipt.json``, and the
   ``desk-bundle/`` the close step publishes (``leg-summary-v1``: one ``leg_summary.json`` per leg,
   ``span/result.json``, ``span/meter.json``). NO energy is read or written by this runner.

Stage stamps go to ``DIR/chain-stages.jsonl`` (start and end of every stage) for the RL-128 probe.

The blackout defaults to the R1 driver's ``OS_BATCH_WINDOW_LOCAL`` (ruling 8; moved to 02:00-02:35 by
RL-149 section 2.9 item 4 in the W1-line PR), so that PR's change flows through; ``--batch-window``
overrides it. The soak also avoids the driver's window, because the night's soak path refuses it.

``mock`` executes a whole span on this machine with a fake clock, fake feeds and a fake leg runtime
(no model, no sensor, no host command), then builds the Air desk table on its bundle.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from joulewise.cadence import kit as kitmod, legs as legsmod, n1_edge as n1  # noqa: E402

RECEIPT_SCHEMA = "joulewise.cadence_span_receipt.v1"
LEG_RECORD_SCHEMA = "joulewise.cadence_leg_record.v1"
LEG_RUNTIME = "scripts/cadence_leg_runtime.py"
RECEIPT_NAME = "runner_receipt.json"
PLAN_NAME = "span_plan.json"
N1_PREFLIGHT_NAME = "n1-environment-preflight.json"
DESK_BUNDLE = "desk-bundle"
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
POLL_S = 0.25
# The parent launcher's reserves (run_align_r1_smoke.WORK_RESERVE_S; launch_align_r0's cleanup grace).
WORK_RESERVE_S = 2 * 180 + 10
LAUNCH_RESERVE_S = WORK_RESERVE_S + 180 + 10


class SpanRefusal(RuntimeError):
    """The span stops here: nothing further runs; cleanup and the receipt still happen."""

    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


class LegRuntimeError(SpanRefusal):
    pass


class N1SlotCap(SpanRefusal):
    pass


def _stamp(clock):
    return {"epoch_s": clock.time(), "monotonic_ns": int(clock.monotonic() * 1e9)}


def default_windows():
    """The R1 driver's blackout constant, read at run time (the W1-line PR moves it)."""
    from scripts import cadence_r1_rehearsal as r1
    return [r1.OS_BATCH_WINDOW_LOCAL]


def max_span_s():
    from scripts import launch_align_r0 as launcher
    return launcher.MAX_DESK_SECONDS - LAUNCH_RESERVE_S


def launch_deadline(plan):
    """The ``--deadline`` the launcher passes: the plan's work deadline plus the runner's and the
    launcher's cleanup reserves."""
    return plan["deadline_epoch_s"] + LAUNCH_RESERVE_S


# --------------------------------------------------------------------------
# Dependencies: production and mock
# --------------------------------------------------------------------------
class RealClock:
    @staticmethod
    def time():
        return time.time()

    @staticmethod
    def monotonic():
        return time.monotonic()

    @staticmethod
    def sleep(seconds):
        time.sleep(seconds)


@dataclass
class Deps:
    clock: object
    feeds: list
    host: object
    run_soak: Callable          # (soak_dir, cap_s, feeds, work_remaining) -> soak_reference Path
    run_leg: Callable           # (attempt_dir, spec_path, soak_reference, cap_s, feeds, work_remaining
                                #  [, span_reference=DIR for a span-reference consumer]) -> result
    verify_frozen: Callable     # (kit) -> {"rc": 0, ...}; raises SpanRefusal on a mismatch
    load_verdict: Callable      # (name, result, wall_s) -> {"redo": bool, ...}; raises on a bad journal
    soak_cap_s: float
    soak_windows: list = field(default_factory=list)   # extra windows the soak path itself refuses
    mock: bool = False
    max_span_s: float | None = None                     # None: the launcher's ceiling less its reserves
    n1_builds: tuple[str, str] | None = None
    # N1 only: () -> the Part 1 campaign environment preflight record (run_campaign's).
    environment_preflight: Callable | None = None


def run_child(*, name, argv, cap_s, log_dir, feeds, work_remaining, cap_error=SpanRefusal, env=None):
    """One child process group, bounded by ``cap_s`` and the work deadline, feeds polled meanwhile
    (``run_align_r1_smoke.part`` generalized: the same deadline enforcer and group teardown).
    ``env`` replaces the inherited environment when given."""
    from scripts import run_align_r1_smoke as smoke, run_night as night
    if work_remaining() < cap_s:
        raise SpanRefusal(f"{name} not started: its {cap_s:g} s cap cannot fit before the work deadline", 3)
    log_dir = Path(log_dir)
    until = time.monotonic() + cap_s
    child, deadline, proof = None, None, {}
    try:
        with (log_dir / f"{name}.stdout.log").open("ab") as out, (log_dir / f"{name}.stderr.log").open("ab") as err:
            with smoke.register_child_before_interrupt():
                child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                         start_new_session=True, close_fds=True, env=env)
                deadline_dir = log_dir / "deadlines" / name
                deadline_dir.mkdir(parents=True)
                deadline = smoke.PartDeadline(child, pgid=child.pid, night_dir=deadline_dir, plan=None,
                                              deadline_epoch_s=time.time() + max(0, until - time.monotonic()),
                                              deadline_monotonic=until)
                deadline.start()
            while child.poll() is None:
                work_remaining()
                if time.monotonic() >= until:
                    raise cap_error(f"{name} exceeded its {cap_s:g} s cap", 3)
                for feed in feeds:
                    feed.poll()
                time.sleep(.1)
            if deadline.expired() or deadline.cancel() is not None:
                raise cap_error(f"{name} exceeded its {cap_s:g} s cap", 3)
            code = child.wait()
    finally:
        if child is not None:
            handlers = {s: signal.signal(s, signal.SIG_IGN) for s in SIGNALS}
            try:
                fired = deadline.cancel() if deadline is not None else None
                if fired is not None:
                    proof.update(fired)
                    proven = fired["proven"]
                else:
                    proven = night._terminate_process_group(child, evidence=proof)
            finally:
                for s, handler in handlers.items():
                    signal.signal(s, handler)
            if not proven:
                raise SpanRefusal(f"{name} process group not proven stopped: {proof}")
    return {"rc": code, "argv": [str(a) for a in argv], "cap_s": cap_s, "group": proof, "proven_stopped": True}


def leg_runtime_argv(inputs):
    """The bound runtime argv from the registration inputs, with the leg entry in place of the
    R1 runtime entry: the same interpreter, ``-B`` and the same bound runtime config."""
    from scripts import cadence_r1_rehearsal as r1
    argv = r1.runtime_argv_from_inputs(inputs)
    if Path(argv[2]).name != "cadence_r1_runtime.py":
        raise SpanRefusal(f"inputs.WP15.runtime_entrypoint is not the R1 runtime: {argv[2]}")
    return [argv[0], argv[1], str(ROOT / LEG_RUNTIME), *argv[3:]]


def accepted_result(attempt_dir):
    """The leg runtime's result, bound by its complete terminal custody (as ``Segment.accepted_result``)."""
    from joulewise.align.apple import cadence_r1_runtime as rt
    path = Path(attempt_dir) / rt.RESULT_NAME
    try:
        raw = path.read_bytes()
        custody = json.loads((Path(attempt_dir) / rt.CUSTODY_NAME).read_bytes())
        value = json.loads(raw)
    except (OSError, ValueError) as error:
        raise LegRuntimeError(f"{attempt_dir}: no readable result and custody ({error})") from error
    if (custody.get("schema") != rt.CUSTODY_SCHEMA or custody.get("status") != "complete"
            or (custody.get("files") or {}).get(rt.RESULT_NAME) != hashlib.sha256(raw).hexdigest()):
        raise LegRuntimeError(f"{attempt_dir}: result is not bound by complete runtime custody")
    if value.get("kind") != legsmod.LEG_KIND:
        raise LegRuntimeError(f"{attempt_dir}: result kind {value.get('kind')!r}")
    return value


class ProductionHost:
    def __init__(self, pmset_bin, n1_kit=None):
        self.pmset_bin = pmset_bin
        self.n1_kit = n1_kit

    def night_agents(self):
        from scripts import run_align_r1_smoke as smoke
        return smoke.night_agents()

    def ac_power(self):
        from scripts import run_align_r1_smoke as smoke
        return smoke.ac_power()

    def condition13(self):
        if self.n1_kit is not None:
            return verify_frozen_production(self.n1_kit)
        from scripts import run_align_r1_smoke as smoke
        return smoke.condition13()

    def read_power(self):
        from scripts import run_align_r1_smoke as smoke
        return smoke.read_power()

    def restore_power(self, power_read):
        from scripts import run_align_r1_smoke as smoke
        return smoke.restore_power(power_read=power_read)

    def display(self):
        from scripts import run_align_r1_smoke as smoke
        return smoke.display(self.pmset_bin)

    def dwell_s(self):
        from scripts import launch_align_r0 as launcher
        return launcher.display_dwell_seconds()


def verify_frozen_production(kit):
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          timeout=60).stdout.strip()
    if head != kit["frozen"]["commit"]:
        raise SpanRefusal(f"HEAD {head[:12]} is not the kit's frozen commit {kit['frozen']['commit'][:12]}")
    bad = []
    for path, expected in sorted(kit["frozen"]["paths"].items()):
        try:
            got = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        except OSError:
            got = None
        if got != expected:
            bad.append(path)
    if bad:
        raise SpanRefusal(f"frozen paths differ from the kit in the working tree: {bad[:5]}")
    return {"rc": 0, "head": head, "paths": len(kit["frozen"]["paths"])}


def production_deps(*, inputs, pmset_bin, output, n1_kit=None, n1_os_build=None):
    from scripts import cadence_r1_rehearsal as r1, run_align_r1_smoke as smoke
    builds = None
    if n1_kit is None:
        leg_argv = leg_runtime_argv(inputs)
    else:
        manifest, _ = n1.read_inputs(inputs, n1_kit["inputs_sha256"])
        builds = (n1_os_build, manifest["part1_os_build"])
        leg_argv = [
            sys.executable, "-B", str(ROOT / "scripts/n1_leg_runtime.py"),
            "--inputs", str(inputs), "--inputs-sha256", n1_kit["inputs_sha256"],
            "--observed-origin", str(output / "n1-first-record.txt"),
        ]

    def run_soak(soak_dir, cap_s, feeds, work_remaining):
        argv = [sys.executable, "-B", str(ROOT / "scripts/cadence_legs_runner.py"), "soak-child",
                "--output", str(soak_dir), "--inputs", str(inputs)]
        if n1_kit is not None:
            argv += ["--n1-inputs-sha256", n1_kit["inputs_sha256"]]
        result = run_child(name="soak", argv=argv, cap_s=cap_s, log_dir=output, feeds=feeds,
                           work_remaining=work_remaining)
        if result["rc"]:
            raise SpanRefusal(f"soak exit {result['rc']}")
        reference = Path(soak_dir) / "soak_reference.json"
        if not reference.is_file():
            raise SpanRefusal("the fresh soak wrote no soak reference")
        return reference

    def environment_preflight():
        # Part 1's campaign environment preflight (run_campaign.py, once per
        # campaign after the lock and before member 1), once per span here,
        # under the policy the inputs manifest binds by digest.
        from scripts import run_campaign as part1
        manifest, _ = n1.read_inputs(inputs, n1_kit["inputs_sha256"])
        path, _raw = n1.pinned_input(Path(inputs).parent, manifest["policy"])
        binding = part1.load_campaign_policy(str(path))
        if binding.sha256 != manifest["policy"]["sha256"]:
            raise SpanRefusal("the campaign policy does not match the inputs manifest digest")
        return part1.campaign_environment_preflight(binding, arm_quiet_mode=False, arm_countdown_s=0,
                                                    override_path=None)

    def run_leg(attempt_dir, spec_path, soak_reference, cap_s, feeds, work_remaining, span_reference=None,
                environment_preflight=None):
        env = None
        if n1_kit is None:
            argv = [*leg_argv, "--leg-spec", str(spec_path), "--r1-kind", legsmod.LEG_KIND,
                    "--output", str(attempt_dir), "--soak-reference", str(soak_reference),
                    *(["--span-reference", str(span_reference)] if span_reference is not None else [])]
        else:
            argv = [*leg_argv, "--leg-spec", str(spec_path), "--output", str(attempt_dir)]
            from joulewise.controller import CAMPAIGN_PREFLIGHT_JSON_ENV
            if environment_preflight is None:
                raise LegRuntimeError(f"{Path(attempt_dir).parent.name}: no campaign environment preflight")
            # Part 1 passes its preflight to each member the same way (run_campaign child_environment).
            env = {**os.environ, CAMPAIGN_PREFLIGHT_JSON_ENV: environment_preflight}
        leg_dir = Path(attempt_dir).parent
        attempt = 1 + sum(1 for p in leg_dir.iterdir() if p.name.startswith(Path(attempt_dir).name + ".rejected"))
        result = run_child(name=f"{leg_dir.name}.a{attempt}", argv=argv, cap_s=cap_s, log_dir=leg_dir,
                           feeds=feeds, work_remaining=work_remaining, env=env,
                           **({"cap_error": N1SlotCap} if n1_kit is not None else {}))
        if result["rc"]:
            raise LegRuntimeError(f"{Path(attempt_dir).parent.name}: leg runtime exit {result['rc']}")
        if n1_kit is not None:
            from scripts.n1_leg_runtime import ROW_NAME

            row = json.loads((attempt_dir / ROW_NAME).read_text())
            spec = n1.validate_spec(json.loads(spec_path.read_text()))
            expected = n1.run_row(spec, row["status"])
            identity = ("schema", "kind", "span_id", "seq", "run_id", "model", "workload",
                        "arm", "phase_cmd", "gap_ms_cmd")
            if set(row) != set(expected) or any(row[key] != expected[key] for key in identity):
                raise LegRuntimeError(f"{leg_dir.name}: invalid N1 row identity")
            bundle = (attempt_dir / row["run_id"]).relative_to(output).as_posix()
            if (
                row["status"] not in {"completed", "failed", "over_cap"}
                or row["bundle"] != (bundle if row["status"] == "completed" else None)
            ):
                raise LegRuntimeError(f"{leg_dir.name}: invalid N1 row disposition")
            return {"leg_status": "complete" if row["status"] == "completed" else "unavailable", "n1_row": row}
        return accepted_result(attempt_dir)

    def load_verdict(name, result, wall_s):
        if n1_kit is not None:
            # The Part 1 idle-admission and thermal gates control N1 members.
            # The span's process census and shared feeds still run throughout.
            return {"redo": False}
        try:
            return r1.os_load_verdict(name, result, wall_s=wall_s)
        except r1.Refusal as error:
            raise LegRuntimeError(f"{name}: {error}") from error

    feeds = [smoke.AgentFeed(output), smoke.MeterFeed(output), smoke.VolumeFeed(output)]
    return Deps(clock=RealClock(), feeds=feeds, host=ProductionHost(pmset_bin, n1_kit), run_soak=run_soak,
                run_leg=run_leg, verify_frozen=verify_frozen_production, load_verdict=load_verdict,
                soak_cap_s=smoke.r1_soak_cap_s(), soak_windows=[r1.OS_BATCH_WINDOW_LOCAL],
                n1_builds=builds, environment_preflight=environment_preflight if n1_kit is not None else None)


# --------------------------------------------------------------------------
# The span
# --------------------------------------------------------------------------
def run_span(*, kit, kit_sha256, output, deadline, windows, deps, leg_ids=None):
    """Run one span. Returns the receipt's rc (0 = every roster leg attempted, cleanup proven)."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)   # create-once: a retry cannot overwrite a span
    clock = deps.clock
    stages = legsmod.StageJournal(output / legsmod.STAGE_JOURNAL, clock)
    record = {"schema": RECEIPT_SCHEMA, "runner_kind": kit["runner"]["kind"], "mock": deps.mock,
              "started": _stamp(clock), "deadline": deadline, "work_reserve_s": WORK_RESERVE_S,
              "kit": {"campaign_id": kit["campaign_id"], "sha256": kit_sha256, "frozen_commit": kit["frozen"]["commit"]},
              "roster": list(leg_ids) if leg_ids is not None else [leg["leg_id"] for leg in kit["legs"]],
              "batch_windows": [legsmod.format_window(w) for w in windows], "steps": [], "legs": [],
              "feeds": {}, "rc": 0}
    state = {"power_read": False, "plan": None, "summaries": [], "finished": 0, "fault": False, "redos": 0,
             "environment_preflight": None}
    kit_legs = {leg["leg_id"]: leg for leg in kit["legs"]}
    is_n1 = kit["runner"]["kind"] == n1.RUNNER_KIND
    if is_n1:
        record.update(brackets=kit["brackets"], e3_status=kit["e3_status"])
        state["n1_rows"] = {leg["leg_id"]: n1.run_row(leg, "not_started") for leg in kit["legs"]}

    def work_remaining():
        remaining = deadline - WORK_RESERVE_S - clock.time()
        if remaining <= 0:
            raise SpanRefusal("work deadline reached; cleanup reserve retained", 3)
        return remaining

    def poll():
        for feed in deps.feeds:
            feed.poll()

    def wait(seconds):
        until = clock.monotonic() + seconds
        while clock.monotonic() < until:
            work_remaining()
            poll()
            clock.sleep(min(POLL_S, max(0.0, until - clock.monotonic())))
        return seconds

    def step(name, operation, *, fatal=True, kind="host", cap_s=None, keep=None):
        row = {"name": name, "started": _stamp(clock), "rc": None}
        record["steps"].append(row)
        started = stages.start(name, kind, cap_s)
        try:
            result = operation() or {}
            shown = {k: result[k] for k in keep if k in result} if keep else result
            row.update(rc=result.get("rc", 0) if isinstance(result, dict) else 0,
                       result=shown if isinstance(result, dict) else {"value": str(result)})
            if fatal and row["rc"]:
                raise SpanRefusal(f"{name}: rc {row['rc']}", row["rc"])
            return result
        except BaseException as exc:
            code = exc.code if isinstance(exc, (SpanRefusal, SystemExit)) and isinstance(exc.code, int) else 2
            row.update(rc=code, error=f"{type(exc).__name__}: {exc}")
            raise
        finally:
            row["ended"] = _stamp(clock)
            stages.end(name, kind, row["rc"], started, cap_s)

    def interrupted(signum, _frame):
        raise SystemExit(128 + signum)

    def before_part(label):
        for feed in deps.feeds:
            if hasattr(feed, "before_part"):
                step(f"before-{label}-{feed.name}", feed.before_part)

    def run_leg(spec, soak_reference):
        leg_id = spec["leg_id"]
        budget, cap = spec["budget_s"], state["plan"]["leg_cap_s"]
        leg_dir = output / "legs" / leg_id
        leg_dir.mkdir(parents=True)
        spec_path = leg_dir / "leg_spec.json"
        spec_path.write_text(json.dumps({k: spec[k] for k in legsmod.leg_spec_keys(spec)}, indent=1,
                                        sort_keys=True) + "\n")
        # A span-reference consumer reads the span's reference from the span's first leg's accepted
        # attempt (RL-150 R1 part 2; design doc section 14.5). The runtime verifies it with W1's verifier.
        span_kw = {"environment_preflight": state["environment_preflight"]} if is_n1 else {}
        if spec.get("g0_role") == "consume":
            first = state["plan"]["legs"][0]["leg_id"]
            span_kw["span_reference"] = output / "legs" / first / "runtime"
            # Which attempt of the first leg supplies the reference, read by the hand-read's marks
            # (RL-158 Q2: a redo's capture; RL-161 section 4: a first leg that was not admitted).
            supplier = len(record["legs"][0]["attempts"])
            leg_row_source = {"leg_id": first, "dir": str(span_kw["span_reference"].relative_to(output)),
                              "attempt": supplier, "redone": supplier > 1,
                              "excluded": not state["summaries"][0]["admitted"]}
        else:
            leg_row_source = None
        attempts, result, first_start = [], None, None
        leg_row = {"leg_id": leg_id, "attempts": attempts, "budget_s": budget,
                   **({"span_reference": leg_row_source} if leg_row_source else {})}
        record["legs"].append(leg_row)
        while True:
            delay = legsmod.leg_start_delay(clock.time(), windows)
            if delay:
                step(f"{leg_id}-blackout-wait", lambda: {"rc": 0, "waited_s": wait(delay)}, kind="wait", cap_s=delay)
            before_part(leg_id)
            attempt_dir = leg_dir / "runtime"
            n = len(attempts) + 1
            started = clock.time()
            first_start = first_start if first_start is not None else started
            capped = False
            try:
                result = step(f"{leg_id}.a{n}", lambda: deps.run_leg(attempt_dir, spec_path, soak_reference, cap,
                                                                      deps.feeds, work_remaining, **span_kw),
                              kind="leg", cap_s=cap, keep=_RESULT_KEEP)
            except N1SlotCap:
                # run_child has already proven group teardown before this
                # exception reaches us. A teardown failure is a SpanRefusal.
                row = state["n1_rows"][leg_id]
                row["status"] = "over_cap"
                result = {"leg_status": "unavailable", "n1_row": row}
                capped = True
            except BaseException:
                if is_n1:
                    state["n1_rows"][leg_id]["status"] = "failed"
                raise
            if is_n1:
                state["n1_rows"][leg_id] = result["n1_row"]
            ended = clock.time()
            verdict = {"redo": False} if capped else deps.load_verdict(leg_id, result, ended - started)
            attempt = {"attempt": n, "started_epoch_s": started, "ended_epoch_s": ended, "wall_s": ended - started,
                       "os_batch_wait_s": delay, "contaminated": bool(verdict["redo"]),
                       "redo_reason": "cpu_load" if verdict["redo"] else None, "redone": False,
                       "os_load": {k: verdict.get(k) for k in ("seconds", "max_busy_cores", "max_gap_s")},
                       "leg_status": result.get("leg_status"), "output_dir": str(attempt_dir.relative_to(output))}
            attempts.append(attempt)
            if attempt["contaminated"] and state["redos"] < state["plan"]["redo_quota"]:
                rejected = leg_dir / f"runtime.rejected{n}"
                attempt_dir.rename(rejected)
                attempt.update(redone=True, output_dir=str(rejected.relative_to(output)))
                state["redos"] += 1
                continue
            break
        cell = None
        if "g0_shape" in kit_legs[leg_id]:   # kit v1.1: the cell and the G0 reference go to the desk
            cell = {"prefill_tokens": spec["prefill_tokens"], "g0_shape": kit_legs[leg_id]["g0_shape"],
                    "g0_role": spec.get("g0_role", "capture"),
                    "span_reference": ({k: leg_row_source[k] for k in ("leg_id", "attempt", "redone", "excluded")}
                                       if leg_row_source else None)}
        summary = legsmod.leg_summary(spec=spec, budget_s=budget, attempts=attempts, accepted=result,
                                      started_epoch_s=first_start, ended_epoch_s=clock.time(), cell=cell)
        leg_row["summary"] = summary
        (leg_dir / "leg_record.json").write_text(json.dumps(
            {"schema": LEG_RECORD_SCHEMA, "spec": spec, "attempts": attempts,
             "result": {k: result.get(k) for k in (*_RESULT_KEEP,) if k in result}},
            indent=1, sort_keys=True) + "\n")
        (leg_dir / "leg_summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
        state["summaries"].append(summary)
        state["finished"] += 1

    handlers = {s: signal.signal(s, interrupted) for s in SIGNALS}
    try:
        step("deadline", lambda: {"rc": 0, "remaining_s": work_remaining()})
        step("frozen", lambda: deps.verify_frozen(kit))
        step("night_agents", deps.host.night_agents)
        step("ac_power", deps.host.ac_power)
        step("condition13", deps.host.condition13)
        for feed in deps.feeds:
            step("start-" + feed.name, feed.start)

        def read_power():
            result = deps.host.read_power()
            state["power_read"] = True
            return result
        step("read_power", read_power)
        step("display", deps.host.display, fatal=False)
        step("dwell", lambda: {"rc": 0, "dwell_s": wait(deps.host.dwell_s())})

        def environment_preflight():
            # Part 1 runs this once per campaign after the lock and before member 1; the controller
            # needs it for idle admission and every cooldown anchor. Not admitted: the span stops.
            if deps.environment_preflight is None:
                raise SpanRefusal("N1 span has no campaign environment preflight")
            value = deps.environment_preflight()
            text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
            with (output / N1_PREFLIGHT_NAME).open("x") as handle:
                handle.write(text)
            evaluation = value.get("evaluation") if isinstance(value.get("evaluation"), dict) else {}
            admitted = value.get("admitted") is True
            if admitted:
                state["environment_preflight"] = text
            return {"rc": 0 if admitted else 1, "path": N1_PREFLIGHT_NAME,
                    "sha256": hashlib.sha256(text.encode()).hexdigest(), "admitted": value.get("admitted"),
                    "policy_sha256": value.get("policy_sha256"), "snapshot_sha256": evaluation.get("snapshot_sha256"),
                    "not_passed": sorted(str(row.get("field")) for row in evaluation.get("findings") or ()
                                         if row.get("status") != "pass")}
        if is_n1:
            step("environment_preflight", environment_preflight)

        def plan():
            # The plan is the span's, from its start (the launcher sized --deadline from the same kit
            # and roster at the arm). What must still fit now is the rest: the soak and every roster leg
            # plus the redo quota at the leg cap. Preflight and dwell were budgeted in fixed_overhead_s;
            # the close is inside the work reserve.
            value = legsmod.plan_span(kit, t0_epoch=record["started"]["epoch_s"], windows=windows, leg_ids=leg_ids,
                                      max_span_s=deps.max_span_s if deps.max_span_s is not None else max_span_s())
            if is_n1:
                problems = legsmod.fence_problems(value, windows, default_windows())
                if problems:
                    raise legsmod.PlanError(problems)
            need = value["soak_s"] + (len(value["legs"]) + value["redo_quota"]) * value["leg_cap_s"]
            if clock.time() + need > deadline - WORK_RESERVE_S:
                raise SpanRefusal(f"plan needs {need:.0f} s from now; the work deadline leaves "
                                  f"{deadline - WORK_RESERVE_S - clock.time():.0f} s")
            if kit["span_template"]["soak_s"] < deps.soak_cap_s:
                raise SpanRefusal(f"kit soak_s {kit['span_template']['soak_s']} < the soak cap {deps.soak_cap_s:g} s")
            state["plan"] = value
            (output / PLAN_NAME).write_text(json.dumps(value, indent=1, sort_keys=True) + "\n")
            return {"rc": 0, "deadline_epoch_s": value["deadline_epoch_s"], "worst_case_s": value["worst_case_s"],
                    "expected_s": value["expected_s"], "legs": [leg["leg_id"] for leg in value["legs"]]}
        step("plan", plan)

        soak_delay = legsmod.interval_delay(clock.time(), deps.soak_cap_s, [*windows, *deps.soak_windows])
        if soak_delay:
            step("soak-blackout-wait", lambda: {"rc": 0, "waited_s": wait(soak_delay)}, kind="wait", cap_s=soak_delay)
        before_part("soak")
        soak_reference = step("soak", lambda: {"rc": 0, "path": str(deps.run_soak(
            output / "soak", deps.soak_cap_s, deps.feeds, work_remaining))}, kind="soak", cap_s=deps.soak_cap_s)["path"]
        record["soak_reference"] = soak_reference
        for spec in state["plan"]["legs"]:
            run_leg(spec, soak_reference)
    except BaseException as exc:
        record.update(rc=exc.code if isinstance(exc, (SpanRefusal, SystemExit)) and isinstance(exc.code, int) else 2,
                      error=f"{type(exc).__name__}: {exc}")
    finally:
        for s in SIGNALS:
            signal.signal(s, signal.SIG_IGN)
        try:
            _close(record, state, deps, output, step, kit)
        finally:
            for s, handler in handlers.items():
                signal.signal(s, handler)
    return record["rc"]


# Leg-record fields copied from the runtime result (operational; never energy).
_RESULT_KEEP = ("leg_id", "leg_status", "bundle", "member_status", "g0_outcome", "g0_released", "g0_wait_s",
                "g0_timeout_s", "quiet_s", "prefill_chars", "prefill_tokens", "decode_cap", "decode_tokens",
                "decode_cap_reached", "os_level_max", "pm_nominal", "incomplete_reasons", "ac_powermode",
                "turn_start_ns", "turn_end_ns", "first_token_ns", "quiet_spans_ns", "config_sha256",
                "g0_shape", "g0_role", "g0_reference_source", "g0_reference_record_sha256")


def _close(record, state, deps, output, step, kit):
    cleanup = [("restore", lambda: deps.host.restore_power(state["power_read"])),
               *(("stop-" + f.name, f.stop) for f in reversed(deps.feeds))]
    for name, operation in cleanup:
        try:
            result = step(name, operation, kind="close")
            if name.startswith("stop-"):
                record["feeds"].setdefault(name[5:], {})["stop"] = result
        except BaseException:
            record["rc"] = record["rc"] or 2
            state["fault"] = state["fault"] or name.startswith("stop-")
    for feed in deps.feeds:
        if hasattr(feed, "close"):
            try:
                step("close-" + feed.name, feed.close, kind="close")
            except BaseException:
                record["rc"] = record["rc"] or 2
    meter_files = []
    for feed in deps.feeds:
        files = []
        try:
            for path in feed.files():
                if path.is_file():
                    with path.open("rb") as handle:
                        files.append({"path": path.relative_to(output).as_posix(),
                                      "sha256": hashlib.file_digest(handle, "sha256").hexdigest()})
                    if feed.name == "meter" and path.name.startswith("stream-"):
                        meter_files.append(path)
        except Exception as exc:  # noqa: BLE001 - recorded; the receipt is still written
            record["rc"] = record["rc"] or 2
            record["feeds"].setdefault(feed.name, {})["error"] = str(exc)
        record["feeds"].setdefault(feed.name, {})["files"] = files
    meter_feed = next((f for f in deps.feeds if f.name == "meter"), None)
    try:
        meter = legsmod.meter_health(meter_files, started=meter_feed is not None,
                                     stop_record=(record["feeds"].get("meter") or {}).get("stop"))
    except Exception as exc:  # noqa: BLE001
        meter = {"present": False, "proven_stopped": False}
        record["meter_health_error"] = str(exc)
    planned = len(state["plan"]["legs"]) if state["plan"] else len(record["roster"])
    result = legsmod.span_result(rc=record["rc"], planned=planned, finished=state["finished"], fault=state["fault"])
    record.update(span_result=result, meter=meter, legs_finished=state["finished"], legs_planned=planned,
                  load_redos_used=state["redos"])
    try:
        legsmod.write_desk_bundle(output / DESK_BUNDLE, summaries=state["summaries"], result=result, meter=meter)
    except Exception as exc:  # noqa: BLE001
        record["rc"] = record["rc"] or 2
        record["desk_bundle_error"] = f"{type(exc).__name__}: {exc}"
    if "n1_rows" in state:
        try:
            write_n1_rows(output, record, state["n1_rows"], deps, kit)
            if kit["span"] == 0:
                write_n1_smoke(output, record, state["n1_rows"])
        except Exception as exc:  # noqa: BLE001 - write the terminal receipt even if rows fail
            record["rc"] = record["rc"] or 2
            record["n1_rows_error"] = type(exc).__name__
    record["ended"] = _stamp(deps.clock)
    with (output / RECEIPT_NAME).open("x") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def write_n1_rows(output, record, runs, deps, kit):
    os_build, part1_os_build = deps.n1_builds or ("synthetic", "synthetic")
    exclusion = None
    if any(step["name"] in {"frozen", "condition13"} and step["rc"] for step in record["steps"]):
        exclusion = "frozen_path_mismatch"
    elif not deps.mock and os_build != n1.os_build():
        exclusion = "os_build_change"
    span = {
        "schema": n1.ROW_SCHEMA, "kind": "span", "span_id": n1.span_id(kit),
        "counted": kit["span"] != 0, "kit_sha256": record["kit"]["sha256"],
        "n1_pin": kit["frozen"]["commit"], "master_seed": kit["master_seed"],
        "os_build": os_build, "part1_os_build": part1_os_build, "span_exclusion": exclusion,
        "close_status": "clean" if record["rc"] == 0 else "not_clean",
        "bracket": {"status": "not_wired", "b_s": None},
    }
    path = output / n1.ROWS_NAME
    temporary = path.with_suffix(".jsonl.tmp")
    with temporary.open("x") as handle:
        for row in (span, *runs.values()):
            handle.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.rename(path)


def write_n1_smoke(output, record, runs):
    from joulewise.adapters.n1_timing import QUIET_RECORD_MIN
    from scripts.n1_leg_runtime import read_sidecar, write_sidecar

    recorded = {item["leg_id"]: item for item in record["legs"]}
    expected = Counter((spec["model"], spec["workload"], spec["arm"])
                       for spec in n1.schedule(n1.MASTER_SEED, 0)["legs"])
    covered = Counter()
    checks = []
    for leg_id, row in runs.items():
        path = output / "legs" / leg_id
        timing = read_sidecar(path / "runtime" / "n1-timing.json") or {}
        gap = timing.get("realized_gap_ms")
        overshoot = timing.get("phase_wait_overshoot_ms")
        count = timing.get("whole_quiet_records")
        quiet_pass = row["status"] == "completed" and type(count) is int and count >= QUIET_RECORD_MIN
        if quiet_pass:
            covered[row["model"], row["workload"], row["arm"]] += 1
        attempts = recorded.get(leg_id, {}).get("attempts", [])
        checks.append({
            "leg_id": leg_id, "arm": row["arm"], "status": row["status"],
            "disk_bytes": sum(item.stat().st_size for item in path.rglob("*")
                              if not item.is_symlink() and item.is_file()),
            "slot_wall_s": attempts[-1]["wall_s"] if attempts else None,
            "preceding_cooldown": timing.get("cooldown"),
            "realized_gap_ms": gap,
            "decode_prep_remaining_ms": timing.get("decode_prep_remaining_ms"),
            "submit_call_ms": timing.get("submit_call_ms"),
            "sync1000_gap_pass": abs(gap - 1000) <= 5 if gap is not None and row["arm"] == "sync1000" else None,
            "phase_wait_overshoot_ms": overshoot,
            "phase_wait_pass": overshoot is not None and 0 <= overshoot <= 5,
            "quiet_records_pass": quiet_pass,
            "ordering": row["ordering"],
        })
    soak = next((step for step in record["steps"] if step["name"] == "soak"), {})
    # S0 has two smoke runs per cell/arm. At least 16/24 complete cases in
    # production translates to two of two at this smoke resolution.
    quiet_pass = covered == expected
    write_sidecar(output / "n1-smoke-checks.json", {
        "soak_pass": soak.get("rc") == 0 and bool(record.get("soak_reference")),
        "sync1000_gap_pass": all(item["sync1000_gap_pass"] is True for item in checks if item["arm"] == "sync1000"),
        "quiet_records_pass": quiet_pass,
        # The registered smoke compiler reads this aggregate under phase_wait.
        "phase_wait_pass": quiet_pass and all(item["phase_wait_pass"] for item in checks),
        "runs": checks,
    })


# --------------------------------------------------------------------------
# Mock: the whole span without the MBP
# --------------------------------------------------------------------------
class FakeClock:
    def __init__(self, epoch):
        self.t = float(epoch)
        self.m = 1000.0

    def time(self):
        return self.t

    def monotonic(self):
        return self.m

    def sleep(self, seconds):
        self.t += seconds
        self.m += seconds


class FakeHost:
    def __init__(self):
        self.calls = []
        self.mode = 0

    def _ok(self, name, **extra):
        self.calls.append(name)
        return {"rc": 0, "mock": True, **extra}

    def night_agents(self):
        return self._ok("night_agents")

    def ac_power(self):
        return self._ok("ac_power")

    def condition13(self):
        return self._ok("condition13")

    def read_power(self):
        return self._ok("read_power", ac_powermode=self.mode)

    def restore_power(self, power_read):
        return self._ok("restore", action="restore_automatic" if power_read else "no_power_read")

    def display(self):
        return self._ok("display")

    def dwell_s(self):
        return 300.0


class FakeFeed:
    def __init__(self, name, output, clock, meter=False):
        self.name, self.output, self.clock, self.meter = name, Path(output), clock, meter
        self.events, self.polls = [], 0
        self.path = self.output / ("hazards/meter/stream-0001.jsonl" if meter else f"mock-{name}.jsonl")

    def start(self):
        self.events.append("start")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.started_at = self.clock.time()
        if self.meter:   # header only; samples are never written by the mock
            self.path.write_text(json.dumps({"k": "h", "status": "streaming", "mock": True}) + "\n")
        else:
            self.path.write_text("")
        return {"rc": 0}

    def poll(self):
        self.polls += 1

    def before_part(self):
        self.events.append("before_part")
        return {"rc": 0}

    def stop(self):
        self.events.append("stop")
        if self.meter and self.path.is_file():
            elapsed = self.clock.time() - self.started_at
            with self.path.open("a") as handle:
                handle.write(json.dumps({"k": "t", "polls": int(elapsed * 10), "bad": 0, "usb_errors": 0,
                                         "empties": 0, "elapsed_s": elapsed}) + "\n")
        return {"rc": 0, "proven_stopped": True}

    def files(self):
        return [self.path]


class FakeLegRuntime:
    """A deterministic stand-in for the leg runtime: advances the fake clock by the time model with a
    seed-derived G0 and writes a result with the real result's operational fields and journals."""

    def __init__(self, clock, *, contaminate=(), g0_timeout=(), contaminate_attempts=1):
        self.clock = clock
        self.contaminate, self.g0_timeout = set(contaminate), set(g0_timeout)
        self.contaminate_attempts = contaminate_attempts
        self.calls = []
        self.span_references = []
        self.environment_preflights = []

    def soak(self, soak_dir, cap_s, feeds, work_remaining):
        Path(soak_dir).mkdir(parents=True)
        self.clock.sleep(1800 + 30)
        path = Path(soak_dir) / "soak_reference.json"
        path.write_text(json.dumps({"schema": "joulewise.align.r1_soak_reference.v1", "mock": True}) + "\n")
        return path

    def leg(self, attempt_dir, spec_path, soak_reference, cap_s, feeds, work_remaining, span_reference=None,
            environment_preflight=None):
        from joulewise.align.apple import cadence_r1_runtime as rt
        spec = json.loads(Path(spec_path).read_text())
        if spec.get("schema") == n1.LEG_SCHEMA:
            spec = n1.validate_spec(spec)
            if environment_preflight is None:
                raise LegRuntimeError(f"{spec['leg_id']}: no campaign environment preflight")
            self.environment_preflights.append(environment_preflight)
            Path(attempt_dir).mkdir(parents=True)
            self.clock.sleep(n1.LEG_BUDGET_S)
            row = n1.run_row(spec, "completed")
            row["bundle"] = f"legs/{spec['leg_id']}/runtime/{row['run_id']}"
            result = {"leg_id": spec["leg_id"], "leg_status": "complete", "mock": True, "n1_row": row}
            return result
        spec = legsmod.validate_leg_spec(spec)
        leg_id = spec["leg_id"]
        role = spec.get("g0_role", "capture")
        # The runtime's refusals: a consumer needs the span's first leg's accepted attempt; a capture takes none.
        if (role == "consume") != (span_reference is not None) or (
                span_reference is not None and not (Path(span_reference) / rt.RESULT_NAME).is_file()):
            raise LegRuntimeError(f"{leg_id}: leg runtime exit {rt.EXIT_REFUSED} (span reference)")
        n = sum(1 for c in self.calls if c == leg_id) + 1
        self.calls.append(leg_id)
        self.span_references.append((leg_id, None if span_reference is None else Path(span_reference)))
        Path(attempt_dir).mkdir(parents=True)
        timeout = leg_id in self.g0_timeout
        g0 = 1200.0 if timeout else 90.0 + spec["seed"] % 240 + (300.0 if role == "consume" else 0.0)
        wall = legsmod.leg_expected_s(spec) - legsmod.leg_g0_s(spec) + g0
        if timeout:
            wall -= spec["quiet_s"] + spec["prefill_tokens"] * 0.005 + spec["decode_tokens"] / 12.03
        if work_remaining() < wall:
            raise SpanRefusal(f"{leg_id}: mock leg would overrun the work deadline", 3)
        busy = 0.9 if (leg_id in self.contaminate and n <= self.contaminate_attempts) else 0.1
        seconds = int(wall)
        self.clock.sleep(wall)
        result = {"schema": rt.RESULT_SCHEMA, "kind": legsmod.LEG_KIND, "backend": "mock", "leg_id": leg_id,
                  "leg_status": "g0_unreleased" if timeout else "complete", "bundle": f"runs/mock-{leg_id}",
                  "member_status": "succeeded", "g0_outcome": "timeout" if timeout else "released",
                  "g0_released": not timeout, "g0_wait_s": g0, "g0_timeout_s": 1200, "quiet_s": spec["quiet_s"],
                  "prefill_chars": spec["prefill_chars"], "prefill_tokens": None if timeout else spec["prefill_tokens"],
                  "decode_cap": spec["decode_tokens"], "decode_tokens": None if timeout else spec["decode_tokens"],
                  "decode_cap_reached": not timeout, "os_level_max": 0, "pm_nominal": True,
                  "episode_flags": [], "incomplete_reasons": [], "ac_powermode": {"value": 0},
                  "g0_shape": spec.get("g0_shape", "own"), "g0_role": role,
                  "g0_reference_source": (f"mock-{Path(span_reference).parent.name}" if role == "consume"
                                          else f"mock-{leg_id}"),
                  "g0_reference_record_sha256": "e" * 64 if role == "consume" else None,
                  "cpu_busy_cores": [busy] * seconds, "cpu_busy_t_s": [float(i) for i in range(seconds)],
                  "census": [{"mock": True}]}
        legsmod.guard_projection(result, "mock leg result", values=False)
        (Path(attempt_dir) / rt.RESULT_NAME).write_text(json.dumps(result, sort_keys=True) + "\n")
        return result


def mock_load_verdict(name, result, wall_s):
    if result.get("mock") is True:
        return {"redo": False}
    from scripts import cadence_r1_rehearsal as r1
    return r1.os_load_verdict(name, result, wall_s=wall_s)


def mock_environment_preflight():
    """The mock span's stand-in for Part 1's preflight. It reaches only FakeLegRuntime, never a controller."""
    return {"schema_version": "joulewise.campaign_environment_preflight.v1", "mock": True, "admitted": True,
            "policy_sha256": None, "evaluation": {"eligible": True, "snapshot_sha256": None, "findings": []}}


def mock_deps(output, clock, *, contaminate=(), g0_timeout=()):
    fake = FakeLegRuntime(clock, contaminate=contaminate, g0_timeout=g0_timeout)
    feeds = [FakeFeed("agents", output, clock), FakeFeed("meter", output, clock, meter=True),
             FakeFeed("volumes", output, clock)]
    deps = Deps(clock=clock, feeds=feeds, host=FakeHost(), run_soak=fake.soak, run_leg=fake.leg,
                verify_frozen=lambda kit: {"rc": 0, "skipped": "mock (no measurement checkout)"},
                load_verdict=mock_load_verdict, soak_cap_s=1950.0, mock=True,
                environment_preflight=mock_environment_preflight)
    deps.fake = fake
    return deps


def run_mock(*, kit, kit_sha256, output, t0_epoch, windows, leg_ids=None, contaminate=(), g0_timeout=()):
    """A whole span with the fake clock, feeds and leg runtime, then the Air desk on its bundle."""
    from joulewise.cadence import desk
    output = Path(output)
    clock = FakeClock(t0_epoch)
    deps = mock_deps(output, clock, contaminate=contaminate, g0_timeout=g0_timeout)
    deps.max_span_s = max_span_s()
    plan = legsmod.plan_span(kit, t0_epoch=t0_epoch, windows=windows, leg_ids=leg_ids, max_span_s=deps.max_span_s)
    rc = run_span(kit=kit, kit_sha256=kit_sha256, output=output, deadline=launch_deadline(plan), windows=windows,
                  deps=deps, leg_ids=leg_ids)
    summary, stops = desk.build_desk(plan_id=f"mock-{kit['campaign_id']}", input_dir=output / DESK_BUNDLE,
                                     out_dir=output / "desk", adapter=kit["desk"]["adapter"],
                                     stop_rules=kit["stop_rules"], now=clock.time())
    return rc, summary, stops, deps


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _windows(args, kit=None):
    if args.batch_window:
        return [legsmod.parse_window(args.batch_window)]
    if kit is not None and kit["runner"]["kind"] != legsmod.RUNNER_KIND:
        # Kit v1.1 has a free t0: the ruled blackout must be named, never the driver's old constant (#788 F4).
        raise legsmod.PlanError([f"runner kind {kit['runner']['kind']} needs --batch-window "
                                 "(RL-149 section 2.9 item 4: 02:00-02:35)"])
    return default_windows()


def _roster(args):
    return args.legs.split(",") if args.legs else None


def _load(path):
    try:
        return kitmod.load_kit(path)
    except kitmod.KitError as error:
        for problem in error.problems:
            print(f"REFUSE {problem}", file=sys.stderr)
        raise SystemExit(1)


def soak_child(output, inputs):
    from scripts import run_align_r1_smoke as smoke
    return smoke.soak_child(output, inputs)


def pin_kit(path, commit, write=False):
    """Re-take every frozen path's sha256 at ``commit`` and set frozen.commit (the re-pin after review)."""
    raw = Path(path).read_text()
    doc = json.loads(raw)
    full = subprocess.run(["git", "-C", str(ROOT), "rev-parse", f"{commit}^{{commit}}"], capture_output=True,
                          text=True, check=True).stdout.strip()
    paths = {}
    for p in sorted(doc["frozen"]["paths"]):
        blob = subprocess.run(["git", "-C", str(ROOT), "cat-file", "blob", f"{full}:{p}"], capture_output=True,
                              check=True).stdout
        paths[p] = hashlib.sha256(blob).hexdigest()
    doc["frozen"] = {"commit": full, "paths": paths}
    text = json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
    if write:
        Path(path).write_text(text)
    return doc, text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "plan", "mock"):
        p = sub.add_parser(name)
        p.add_argument("--kit", type=Path, required=True)
        p.add_argument("--legs", help="the queue span's roster, comma-separated kit leg ids (default: all)")
        p.add_argument("--batch-window", help="HH:MM-HH:MM local blackout (default: the R1 driver's constant)")
        if name == "run":
            p.add_argument("--output", type=Path, required=True)
            p.add_argument("--deadline", type=float, required=True)
            p.add_argument("--pmset-bin", default="/usr/bin/pmset")
            p.add_argument("--inputs", type=Path,
                           default=ROOT / "configs/campaigns/align_v4/registration/inputs.json")
            p.add_argument("--expected-kit-sha256")
            p.add_argument("--n1-os-build")
        elif name == "plan":
            p.add_argument("--t0", type=float, help="epoch seconds (default: now)")
        else:
            p.add_argument("--output", type=Path, required=True)
            p.add_argument("--t0-local", help="local start, e.g. 2026-11-15T13:20 (default: now)")
            p.add_argument("--contaminate", default="", help="legs whose first attempt carries load")
            p.add_argument("--g0-timeout", default="", help="legs whose G0 times out")
    p = sub.add_parser("soak-child")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--inputs", type=Path, default=ROOT / "configs/campaigns/align_v4/registration/inputs.json")
    p.add_argument("--n1-inputs-sha256")
    p = sub.add_parser("pin-kit")
    p.add_argument("kit", type=Path)
    p.add_argument("--commit", required=True)
    p.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "soak-child":
        if args.n1_inputs_sha256:
            from scripts import run_align_r1_smoke as smoke

            doc, _ = n1.read_inputs(args.inputs, args.n1_inputs_sha256)
            path, raw = n1.pinned_input(args.inputs.parent, doc["soak_config"])
            if json.loads(raw).get("backend") != "production":
                parser.error("N1 requires the production R1 soak config")
            smoke.soak_child(args.output.resolve(), None, bound_config=path)
        else:
            soak_child(args.output.resolve(), args.inputs)
        return 0
    if args.command == "pin-kit":
        _, text = pin_kit(args.kit, args.commit, write=args.write)
        if not args.write:
            sys.stdout.write(text)
        return 0
    kit, sha = _load(args.kit)
    try:
        windows = _windows(args, kit)
        if args.command == "plan":
            plan = legsmod.plan_span(kit, t0_epoch=args.t0 if args.t0 is not None else time.time(), windows=windows,
                                     leg_ids=_roster(args), max_span_s=max_span_s())
            fence = legsmod.fence_problems(plan, windows, default_windows())
            if fence:
                raise legsmod.PlanError(fence)
            print(json.dumps({**plan, "kit_sha256": sha, "launch_deadline_epoch_s": launch_deadline(plan),
                              "fence_end_epoch_s": plan["t0_epoch_s"] + plan["worst_case_s"] + legsmod.FENCE_TAIL_S},
                             indent=1, sort_keys=True))
            return 0
        if args.command == "mock":
            t0 = (datetime.fromisoformat(args.t0_local).replace(tzinfo=legsmod.LOCAL_ZONE).timestamp()
                  if args.t0_local else time.time())
            rc, summary, stops, _ = run_mock(kit=kit, kit_sha256=sha, output=args.output, t0_epoch=t0, windows=windows,
                                             leg_ids=_roster(args),
                                             contaminate=[x for x in args.contaminate.split(",") if x],
                                             g0_timeout=[x for x in args.g0_timeout.split(",") if x])
            print(json.dumps({"rc": rc, "legs": len(summary["legs"]), "stops": stops,
                              "receipt": str(args.output / RECEIPT_NAME),
                              "table": str(args.output / "desk" / "JOURNAL-TABLE.md")}, indent=1))
            return rc
    except legsmod.PlanError as error:
        for problem in error.problems:
            print(f"REFUSE {problem}", file=sys.stderr)
        return 1
    if not math.isfinite(args.deadline):
        parser.error("deadline must be finite")
    output = args.output.resolve()
    n1_kit = kit if kit["runner"]["kind"] == n1.RUNNER_KIND else None
    if n1_kit is not None and (args.expected_kit_sha256 != sha or not args.n1_os_build):
        parser.error("N1 requires the queue-bound --expected-kit-sha256 and --n1-os-build")
    if n1_kit is not None:
        try:
            n1.require_s1_disk(n1_kit, output)
        except ValueError as error:
            parser.error(str(error))
    deps = production_deps(inputs=args.inputs, pmset_bin=args.pmset_bin, output=output,
                           n1_kit=n1_kit, n1_os_build=args.n1_os_build)
    return run_span(kit=kit, kit_sha256=sha, output=output, deadline=args.deadline, windows=windows, deps=deps,
                    leg_ids=_roster(args))


if __name__ == "__main__":
    from joulewise.align.apple import powermode as _powermode
    _powermode.mark_production_entry(__file__)
    raise SystemExit(main())
