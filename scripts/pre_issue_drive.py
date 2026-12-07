#!/usr/bin/env python3
"""Drive pinned campaign entry points with synthetic hardware on the Air."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from copy import copy
import hashlib
from importlib.metadata import PackageNotFoundError, distribution
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.pre_issue_support.path_policy import N1_INPUTS, N1_REGISTRATION_SCHEMA, protected_label, protected_location

SUPPORT = ROOT / "scripts/pre_issue_support"
PYTHON = str(Path(sys.executable).resolve())
GIT = "/usr/bin/git"
SHA256_NAME = r"[0-9a-f]{64}"
N1_KIT_NAME = re.compile(rf"n1-edge-(?:smoke|s[1-4])-({SHA256_NAME})\.json")
N1_SCHEDULE_NAME = re.compile(rf"schedule-{SHA256_NAME}\.json")
MLX_GENERATE_NAME = re.compile(r"(?:(?:mlx-lm|mlxlm)-0\.31\.3-)?generate\.py")
MLX_GENERATE_SHA = "270778ad53eaca55a8533d82e6752660fe5d2605c4aa0879b48a50a91f69345f"
RUNNER_STAND_INS = (
    "Runner host commands for AC, power settings, display sleep and installed-agent checks",
    "Runner agent, USB meter and external-volume feeds",
    "Host observation for the runner's Part 1 campaign preflight",
)
SOAK_STAND_INS = ("R1 soak SMC readings and process/battery observations",)
LEG_STAND_INS = (
    "Leg power telemetry including CPU idle records, interval support and the sampler clock anchor",
    "Leg model artifacts, tokenizer, MLX device and GPU execution time under mlx-lm 0.31.3 generation",
    "Leg host environment and battery-float observations, including the display, screensaver and adapter probes",
)
N1_FIRST_MBP_GATE = "Live pre-arm host preflight on the MBP, including the actual load census and hardware checks"
ALIGN_CHILDREN = (
    "scripts/align_v4_session.py prepare", "scripts/align_v4_session.py install",
    "python -c (runtime stack identity probe)",
    "scripts/magistrate_watchdog.py --dry-run", "python -c (watchdog plan discovery)",
    "scripts/install_night_agent.sh", "python -m joulewise.night_agent_install",
    "scripts/run_night.py preflight", "scripts/run_night.py run",
    "scripts/capture_t0_step.py sequence", "scripts/launch_window.py",
    "scripts/km003c_monitor.py",
    "scripts/run_campaign.py", "python -m joulewise", "scripts/b6_courier.sh",
)
PREFLIGHT_VAR = "JOULEWISE_CAMPAIGN_PREFLIGHT_JSON"
SOAK_REFERENCE_SCHEMA = "joulewise.align.r1_soak_reference.v1"
SOAK_IMPORT_ERROR = "ModuleNotFoundError: No module named 'scripts.align_v4_kit'"


class DriveError(Exception):
    pass


def git(repo, *args, env=None):
    result = subprocess.run(
        [GIT, "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
        env=env, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=120,
    )
    if result.returncode:
        raise DriveError(f"git {args[0]} failed (exit {result.returncode})")
    return result.stdout.decode()


def resolve_pin(repo, pin):
    if not re.fullmatch(r"[0-9a-f]{7,40}", pin):
        raise DriveError("pin must be a commit SHA")
    return git(repo, "rev-parse", "--verify", f"{pin}^{{commit}}").strip()


def check_path(path):
    # Check the supplied spelling before resolving symlinks and again at the target.
    if protected_location(path.absolute()) or protected_location(path.resolve()):
        raise DriveError("protected input path")
    return path.resolve()


def artifact_path(path, pattern, label):
    def validate(candidate):
        if protected_location(candidate) or protected_label(candidate):
            raise DriveError(f"protected {label} input path")
        if not pattern.fullmatch(candidate.name):
            raise DriveError(f"{label} input requires its canonical artifact filename")

    if ".." in path.parts:
        raise DriveError(f"{label} input cannot traverse parent directories")
    validate(path.absolute())
    resolved = path.resolve(strict=True)
    validate(resolved)
    # A link may lead to the same artifact in another approved directory, but
    # cannot lend a different file its approved name.
    if path.name != resolved.name:
        raise DriveError(f"{label} input link changes the artifact filename")
    return resolved


def read_artifact(path):
    # Traverse canonical directories by descriptor. A path replaced by a
    # symlink between validation and open cannot redirect the read.
    with ExitStack() as stack:
        directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        directory = os.open(path.anchor, directory_flags)
        stack.callback(os.close, directory)
        for component in path.parts[1:-1]:
            directory = os.open(component, directory_flags, dir_fd=directory)
            stack.callback(os.close, directory)
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise DriveError("artifact must be a regular file with a single link")
            return stream.read()


def stage_kit(source, directory):
    raw = read_artifact(source)
    document = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if (document["schema"] != "joulewise.cadence_campaign_kit.n1.v1"
            or source.name != f"{document['campaign_id']}-{digest}.json"):
        raise DriveError("N1 kit filename does not match its content identity")
    if not re.fullmatch(SHA256_NAME, document["schedule_sha256"]):
        raise DriveError("N1 kit has an invalid schedule identity")
    schedule_name = f"schedule-{document['schedule_sha256']}.json"
    schedule = artifact_path(source.parent / schedule_name, N1_SCHEDULE_NAME, "N1 schedule")
    (directory / schedule_name).write_bytes(read_artifact(schedule))
    staged = directory / source.name
    staged.write_bytes(raw)
    return staged


def align_refusal(repo, args, pin):
    kit = args.kit
    root = Path("configs/campaigns")
    expected = root / ("align_v4" if args.window == "W1" else f"align_v4_{args.window.lower()}")
    if kit != expected:
        raise DriveError(f"ALIGN {args.window} kit must be {expected}")
    if git(repo, "cat-file", "-t", f"{pin}:{kit.as_posix()}").strip() != "tree":
        raise DriveError("ALIGN kit must be a tracked directory at the requested pin")
    if git(repo, "cat-file", "-t", f"{pin}:scripts/align_v4_session.py").strip() != "blob":
        raise DriveError("the requested pin has no ALIGN session entry point")
    return {
        "verdict": "NO_GO_BLINDED_REGISTRATION",
        "pin": pin, "kit": kit.as_posix(), "window": args.window,
        "blocked_operation": (
            "scripts/align_v4_session.py prepare → align_v4_kit.generate(check=True) → build_files → read_inputs"
        ),
        "blinding_boundary": "Registration validation reads R1 registration values and authenticates bound sources",
        "entry_points": [{"entry": entry, "status": "NOT_RUN"} for entry in ALIGN_CHILDREN],
        "stand_ins": [],
        "first_mbp_only_gate": "Install-only rehearsal and live host arm on the receipt-carrying head",
        "mbp_only_gate_status": "UNVERIFIED",
        "rl_247_step_6": "OPEN",
    }


def child_env(world, checkout, trace, mode, mlx_generate=None):
    trace.mkdir()
    return {
        "HOME": str(world), "TMPDIR": str(world), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "LANG": "C", "TZ": "America/Los_Angeles", "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": os.pathsep.join((str(SUPPORT), str(checkout))),
        "WP5_WORLD": str(world), "WP5_TRACE": str(trace), "WP5_MODE": mode,
        "WP5_MLX_GENERATE": str(mlx_generate) if mlx_generate else "",
        "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
    }


def clean_clone(repo, checkout, pin, env):
    git(repo, "clone", "--shared", "--no-checkout", "--", str(repo), str(checkout), env=env)
    git(checkout, "config", "core.sparseCheckout", "true", env=env)
    git(checkout, "config", "core.sparseCheckoutCone", "false", env=env)
    patterns = ["/joulewise/**/*.py", "/scripts/**/*.py", "/scripts/**/*.sh",
                f"/{N1_REGISTRATION_SCHEMA}", *(f"/{path}" for path in N1_INPUTS)]
    (checkout / ".git/info/sparse-checkout").write_text("\n".join(patterns) + "\n")
    git(checkout, "checkout", "--detach", pin, env=env)
    if git(checkout, "rev-parse", "HEAD", env=env).strip() != pin:
        raise DriveError("clone HEAD mismatch")
    if git(checkout, "status", "--porcelain", env=env).strip():
        raise DriveError("pinned clone is dirty")
    tree = git(checkout, "ls-tree", "-rz", pin, "--", "joulewise", "scripts", N1_REGISTRATION_SCHEMA, env=env)
    code_blobs = set()
    for line in tree.split("\0"):
        if line:
            header, name = line.split("\t", 1)
            mode, kind, oid = header.split()
            if (mode in {"100644", "100755"} and kind == "blob"
                    and (name.endswith((".py", ".sh")) or name == N1_REGISTRATION_SCHEMA)):
                code_blobs.add(oid)
    env.update(WP5_PIN=pin, WP5_CODE_BLOBS=" ".join(sorted(code_blobs)))


def run_python(checkout, env, *argv, timeout=120):
    command = [PYTHON, "-B", *argv]
    with subprocess.Popen(
        command, cwd=checkout, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
    ) as child:
        try:
            out, err = child.communicate(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            # Let the pinned runner stop and reap its own child process groups.
            child.terminate()
            try:
                child.communicate(timeout=90)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate(timeout=10)
            raise
    return subprocess.CompletedProcess(command, child.returncode, out, err)


def json_child(checkout, env, operation, *args):
    result = run_python(checkout, env, "-m", "n1_checks", operation, *map(str, args))
    if result.returncode:
        if result.returncode == 91 and "WP5 requires effective default priority" in result.stderr:
            raise DriveError("effective default priority unavailable (inherited task clamp)")
        raise DriveError(f"N1 {operation} exited {result.returncode}")
    return json.loads(result.stdout)


def inventory(trace, checkout):
    def relative(value):
        return value.removeprefix(f"{checkout}/")

    processes = []
    for logfile in sorted(trace.glob("*.jsonl")):
        events = [json.loads(line) for line in read_artifact(logfile).splitlines()]
        entry = next(event for event in events if event[0] == "entry")
        processes.append({
            "pid": int(logfile.stem), "entry": relative(entry[1]), "qos": "default",
            "effective_base_priority": entry[3],
            "imports": sorted({event[1] for event in events if event[0] == "module"}),
            "executed_files": sorted({relative(event[1]) for event in events if event[0] == "file"}),
            "subprocess_entries": sorted({
                relative(arg) for event in events if event[0] == "spawn" for arg in event[1]
                if arg.startswith(f"{checkout}/") and arg.endswith((".py", ".sh"))
            }),
            **{"campaign_preflight_present": event[1] for event in events if event[0] == "preflight_present"},
        })
    return processes


def events_at(trace, tag):
    for file in trace.glob("*.jsonl"):
        events = [json.loads(line) for line in read_artifact(file).splitlines()]
        for event in events:
            if event[0] == tag:
                yield int(file.stem), event[1:], events


def child_refusal(trace):
    for _, reason, _ in events_at(trace, "child_refusal"):
        return {"verdict": "NO_GO_CHILD_BOUNDARY", "reason": reason[0]}
    return None


def saw_missing_preflight(trace):
    return any(values == [False] for _, values, _ in events_at(trace, "preflight_present"))


def trace_entry(events):
    if events and events[0][0] == "entry" and events[0][2:] == [0x15, 31]:
        return events[0][1]
    return ""


def soak_launches_match(trace, checkout, output, kit, *, standalone=False):
    runner = checkout / "scripts/cadence_legs_runner.py"
    runtime = checkout / "scripts/cadence_r1_runtime.py"
    outer = [
        "soak-child", "--output", str(output), "--inputs", str(checkout / "n1-edge-inputs.json"),
        "--n1-inputs-sha256", kit["inputs_sha256"],
    ]
    runtime_output = output / "idle_soak"
    inner = [
        "--config", kit["soak_config"], "--cadence-n1-soak", "--r1-kind", "idle",
        "--output", str(runtime_output), "--duration-s", str(kit["soak_duration_s"]),
    ]
    if standalone:
        owners = [os.getpid()]
    else:
        owners = [
            pid for pid, _, events in events_at(trace, "entry")
            if checkout / trace_entry(events).removesuffix(" run") == runner
            and trace_entry(events).endswith(" run")
        ]
    invocations = list(events_at(trace, "soak_invocation"))
    if len(invocations) != 2 or len(owners) != 1:
        return False
    driver = [
        pid for pid, values, events in invocations
        if values == [owners[0], outer]
        and checkout / trace_entry(events).removesuffix(" soak-child") == runner
        and trace_entry(events).endswith(" soak-child")
        and any(event[0] == "file" and Path(event[1]) == runner for event in events)
    ]
    if len(driver) != 1 or not any(
        values == [driver[0], inner] and checkout / trace_entry(events) == runtime
        and any(event[0] == "file" and Path(event[1]) == runtime for event in events)
        for _, values, events in invocations
    ):
        return False
    try:
        reference = json.loads(read_artifact(output / "soak_reference.json"))
    except (OSError, ValueError):
        return False
    return (
        isinstance(reference, dict) and reference.get("schema") == SOAK_REFERENCE_SCHEMA
        and reference.get("source_segment") == "idle_soak" and reference.get("source_output") == str(runtime_output)
    )


def roster_matches(record, header, members, kit):
    expected = kit["identities"]
    ids = [leg["leg_id"] for leg in expected]
    if (
        record.get("rc") != 0 or record.get("mock") is not False or not record.get("ended")
        or record.get("roster") != ids or [leg["leg_id"] for leg in record.get("legs", [])] != ids
        or record.get("kit") != {
            "campaign_id": kit["campaign_id"], "frozen_commit": kit["pin"], "sha256": kit["kit_sha256"],
        }
        or header.get("kind") != "span" or header.get("span_id") != f"S{kit['span']}"
        or header.get("kit_sha256") != kit["kit_sha256"] or header.get("n1_pin") != kit["pin"]
        or header.get("close_status") != "clean" or header.get("span_exclusion") is not None
        or len(members) != len(expected)
    ):
        return False
    return all(
        json.dumps({key: row.get(key) for key in leg["row"]}, sort_keys=True)
        == json.dumps(leg["row"], sort_keys=True)
        for row, leg in zip(members, expected, strict=True)
    )


def leg_launches_match(trace, checkout, span, kit, members):
    runners = []
    launches = Counter()
    runner = checkout / "scripts/cadence_legs_runner.py"
    entry = checkout / "scripts/n1_leg_runtime.py"
    for path in trace.glob("*.jsonl"):
        events = [json.loads(line) for line in read_artifact(path).splitlines()]
        if not events or events[0][0] != "entry":
            return False
        invoked = events[0][1]
        if invoked.endswith(" run") and checkout / invoked.removesuffix(" run") == runner:
            runners.append(int(path.stem))
        leg_events = [event[1:] for event in events if event[0] == "leg_launch"]
        if checkout / invoked == entry:
            if len(leg_events) != 1 or events[0][2:] != [0x15, 31]:
                return False
            launches[tuple(leg_events[0])] += 1
        elif leg_events:
            return False
    if len(runners) != 1:
        return False

    expected = Counter()
    for leg, row in zip(kit["identities"], members, strict=True):
        path = span / "legs" / leg["leg_id"]
        runtime = path / "runtime"
        if row["status"] == "completed" and row["bundle"] != f"legs/{leg['leg_id']}/runtime/{row['run_id']}":
            return False
        sidecar = runtime / "n1-row.json"
        if not sidecar.is_file() or json.loads(read_artifact(sidecar)) != row:
            return False
        expected[(runners[0], str(path / "leg_spec.json"), leg["spec_sha256"], str(runtime),
                  str(checkout / "n1-edge-inputs.json"), kit["inputs_sha256"])] += 1
    return launches == expected


def span_result(receipt, runner_rc, kit, world, checkout, env):
    trace = Path(env["WP5_TRACE"])
    if refused := child_refusal(trace):
        return refused
    soak_log = world / "span/soak.stderr.log"
    if (
        runner_rc != 0 and soak_log.is_file()
        and SOAK_IMPORT_ERROR.encode() in read_artifact(soak_log)
    ):
        return {"verdict": "NO_GO_SOAK_IMPORT", "missing_module": "scripts.align_v4_kit"}
    if not receipt.is_file():
        return {"verdict": "NO_GO_RUNNER", "runner_exit": runner_rc}
    record = json.loads(read_artifact(receipt))
    if runner_rc != 0:
        return {
            "verdict": "NO_GO_RUNNER", "runner_exit": runner_rc,
            "failed_steps": [step["name"] for step in record["steps"] if step["rc"]],
        }

    span = receipt.parent
    rows = span / "n1_rows.jsonl"
    evidence = [json.loads(line) for line in read_artifact(rows).splitlines()]
    if not evidence or not isinstance(record, dict) or not all(isinstance(row, dict) for row in evidence):
        return {"verdict": "NO_GO_ROSTER", "legs_expected": len(kit["legs"])}
    header, *members = evidence
    completed = sum(row["status"] == "completed" for row in members)
    all_rows = {"legs_completed": completed, "legs_expected": len(kit["legs"])}
    if saw_missing_preflight(trace):
        return {"verdict": "NO_GO_MISSING_CAMPAIGN_PREFLIGHT", "missing": PREFLIGHT_VAR, **all_rows}
    if not roster_matches(record, header, members, kit):
        return {"verdict": "NO_GO_ROSTER", "legs_expected": len(kit["legs"])}
    if completed != len(kit["legs"]) or any(row["part1_exclusions"] for row in members):
        return {"verdict": "NO_GO_LEGS", **all_rows, "exclusions": sorted({
            reason for row in members for reason in row["part1_exclusions"]
        })}
    if not leg_launches_match(trace, checkout, span, kit, members):
        return {"verdict": "NO_GO_CHILD_COVERAGE", **all_rows}
    if not soak_launches_match(trace, checkout, span / "soak", kit):
        return {"verdict": "NO_GO_SOAK_COVERAGE", **all_rows}
    if kit["span"] != 0:
        return {"verdict": "PASS", **all_rows}

    result = run_python(checkout, env, "-m", "joulewise.n1_edge_analysis", "--smoke", str(rows),
                        "--smoke-kit", kit["kit"], "--production-root", str(world))
    predicates = json_child(checkout, env, "smoke-predicates", span, kit["kit"])
    if refused := child_refusal(trace):
        return refused
    timing = json.loads(read_artifact(span / "n1-smoke-checks.json"))
    failed = {name for name, passed in predicates.items() if not passed}
    if not timing["sync1000_gap_pass"]:
        failed.add("sync1000_gap")
    if result.returncode == 0 and not failed:
        verdict = "PASS"
    elif failed and failed <= {"phase_wait", "realized_start_spread", "sync1000_gap"}:
        verdict = "NO_GO_TIMING"
    else:
        verdict = "NO_GO_SMOKE"
    return {
        "verdict": verdict, **all_rows, "smoke_exit": result.returncode,
        "failed_predicates": sorted(failed),
    }


def probe_soak(checkout, env, world, kit):
    result = run_python(
        checkout, env, "scripts/cadence_legs_runner.py", "soak-child",
        "--output", str(world / "soak"), "--inputs", str(checkout / "n1-edge-inputs.json"),
        "--n1-inputs-sha256", kit["inputs_sha256"], timeout=2000,
    )
    trace = Path(env["WP5_TRACE"])
    if refused := child_refusal(trace):
        return refused
    if result.returncode and SOAK_IMPORT_ERROR in result.stderr:
        return {"verdict": "NO_GO_SOAK_IMPORT", "missing_module": "scripts.align_v4_kit"}
    if result.returncode:
        return {"verdict": "NO_GO_SOAK", "soak_exit": result.returncode}
    if not soak_launches_match(trace, checkout, world / "soak", kit, standalone=True):
        return {"verdict": "NO_GO_SOAK_COVERAGE", "soak_exit": result.returncode}
    return {"verdict": "PASS", "soak_exit": result.returncode}


def probe_missing_preflight(checkout, env, world, kit):
    # Member 1 is exempt from cooldown. Member 2 needs the preceding member's
    # anchor, which cannot qualify when the campaign handoff is absent.
    span = world / "span"
    ids = json_child(checkout, env, "leg-specs", kit["kit"], span)
    rows = []
    for leg_id in ids:
        leg = span / "legs" / leg_id
        result = run_python(
            checkout, env, "scripts/n1_leg_runtime.py", "--inputs", str(checkout / "n1-edge-inputs.json"),
            "--inputs-sha256", kit["inputs_sha256"], "--leg-spec", str(leg / "leg_spec.json"),
            "--output", str(leg / "runtime"), "--observed-origin", str(span / "n1-first-record.txt"),
            timeout=540,
        )
        if refused := child_refusal(Path(env["WP5_TRACE"])):
            return refused
        if result.returncode:
            return {"verdict": "NO_GO_LEGS", "leg": leg_id, "exit": result.returncode}
        row = json.loads(read_artifact(leg / "runtime/n1-row.json"))
        rows.append({"leg": leg_id, "status": row["status"], "exclusions": row["part1_exclusions"]})
    reproduced = (
        rows[0]["status"] == "completed" and rows[1]["status"] == "failed"
        and "campaign_cooldown_evidence_missing" in rows[1]["exclusions"]
        and not (span / "n1-cooldown/frozen-anchor.json").exists()
    )
    return {
        "verdict": "NO_GO_MISSING_CAMPAIGN_PREFLIGHT" if reproduced else "NO_GO_PREFLIGHT_PROBE",
        "missing": PREFLIGHT_VAR, "legs": rows,
    }


def mlx_source(override):
    if override is None:
        try:
            dependency = distribution("mlx-lm")
        except PackageNotFoundError as exc:
            raise DriveError("supply --mlx-generate or install mlx-lm 0.31.3 for this interpreter") from exc
        if dependency.version != "0.31.3":
            raise DriveError("supply --mlx-generate or use mlx-lm 0.31.3")
        override = Path(dependency.locate_file("mlx_lm/generate.py"))
    code = read_artifact(artifact_path(override, MLX_GENERATE_NAME, "MLX source"))
    if hashlib.sha256(code).hexdigest() != MLX_GENERATE_SHA:
        raise DriveError("expected the pinned mlx-lm 0.31.3 generate.py")
    return code


def stand_ins(target, clock):
    if target == "n1-timing":
        names = ["MLX sampler interface and projected sample grid"]
    elif target == "n1-soak":
        names = list(SOAK_STAND_INS)
    elif target == "n1-preflight":
        names = list(LEG_STAND_INS)
    else:
        names = list(RUNNER_STAND_INS + SOAK_STAND_INS + LEG_STAND_INS)
    if clock == "mock":
        names.append("FakeClock in the timing or leg control")
    return names


def drive_n1(repo, args, pin):
    timing_only = args.target == "n1-timing"
    with tempfile.TemporaryDirectory(prefix="wp5-") as private:
        world = Path(private).resolve()
        checkout = world / "pin"
        trace = world / "trace"
        source_kit = artifact_path(args.kit, N1_KIT_NAME, "N1 kit") if not timing_only and args.kit else None
        generator = None
        if args.target in {"n1", "n1-preflight"}:
            generator = world / "generate.py"
            generator.write_bytes(mlx_source(args.mlx_generate))
        env = child_env(world, checkout, trace, args.clock, generator)
        clean_clone(repo, checkout, pin, env)
        started = time.monotonic()
        if timing_only:
            detail = json_child(checkout, env, "timing", args.clock)
            detail["verdict"] = "NO_GO_TIMING" if detail["phase_outside_bar"] or detail["gap_outside_bar"] else "PASS"
        else:
            kit_dir = world / "kit"
            kit_dir.mkdir()
            kit_path = stage_kit(source_kit, kit_dir) if source_kit else kit_dir / "synthetic-s0.json"
            kit = json_child(checkout, env, "prepare", kit_path)
            if kit["pin"] != pin:
                raise DriveError("kit frozen commit does not match requested pin")
            if args.target == "n1-soak":
                detail = probe_soak(checkout, env, world, kit)
            elif args.target == "n1-preflight":
                detail = probe_missing_preflight(checkout, env, world, kit)
            else:
                kit_args = ("--kit", kit["kit"], "--batch-window", kit["batch_window"])
                plan = run_python(checkout, env, "scripts/cadence_legs_runner.py", "plan", *kit_args)
                if refused := child_refusal(trace):
                    return {**refused, "pin": pin, "processes": inventory(trace, checkout)}
                if plan.returncode:
                    raise DriveError(f"pinned cadence planner refused (exit {plan.returncode})")
                deadline = json.loads(plan.stdout)["launch_deadline_epoch_s"]
                span = world / "span"
                result = run_python(
                    checkout, env, "scripts/cadence_legs_runner.py", "run",
                    *kit_args, "--inputs", str(checkout / "n1-edge-inputs.json"),
                    "--output", str(span), "--deadline", str(deadline),
                    "--expected-kit-sha256", kit["kit_sha256"], "--n1-os-build", kit["os_build"],
                    timeout=max(120, deadline - time.time() + 120),
                )
                detail = span_result(span / "runner_receipt.json", result.returncode, kit, world, checkout, env)
            detail.update(kit_sha256=kit["kit_sha256"], span=kit["span"])
        if git(checkout, "status", "--porcelain", env=env).strip():
            raise DriveError("drive modified the pinned clone")
        if refused := child_refusal(trace):
            detail = refused
        return {
            **detail, "pin": pin, "mode": args.clock, "elapsed_s": round(time.monotonic() - started, 2),
            "stand_ins": stand_ins(args.target, args.clock),
            "first_mbp_only_gate": N1_FIRST_MBP_GATE, "mbp_only_gate_status": "UNVERIFIED",
            "processes": inventory(trace, checkout),
        }


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT, help="local Git source containing the requested pins")
    commands = parser.add_subparsers(dest="target", required=True)
    align = commands.add_parser("align", help="report the W1/C blinding boundary without starting prepare")
    align.add_argument("--pin", required=True)
    align.add_argument("--kit", type=Path, required=True, help="tracked kit directory at the pin")
    align.add_argument("--window", choices=["W1", *(f"C{i}" for i in range(1, 15))], required=True)
    for target in ("n1", "n1-timing", "n1-soak", "n1-preflight"):
        command = commands.add_parser(target)
        command.add_argument("--pin", required=True)
        command.set_defaults(clock="missing-preflight" if target == "n1-preflight" else "real",
                             control_pin=None, expect_control=None)
        if target in {"n1", "n1-timing"}:
            command.add_argument("--clock", choices=("real", "mock") + (("missing-preflight",) if target == "n1" else ()))
            command.add_argument("--control-pin", help="previous pin to run first as a real-clock control")
            command.add_argument("--expect-control", choices=("NO_GO_SOAK_IMPORT", "NO_GO_TIMING"))
        if target != "n1-timing":
            kits = command.add_mutually_exclusive_group(required=True)
            kits.add_argument("--kit", type=Path)
            kits.add_argument("--synthetic-s0", action="store_true", help="generate a fresh scratch S0 kit at each pin")
        if target in {"n1", "n1-preflight"}:
            command.add_argument("--mlx-generate", type=Path, help="use this mlx-lm 0.31.3 source instead of the installed one")
        if target == "n1":
            command.add_argument("--control-kit", type=Path)
    args = parser.parse_args(argv)
    if args.target != "align":
        if bool(args.control_pin) != bool(args.expect_control):
            parser.error("--control-pin and --expect-control must be supplied together")
        if args.control_pin and args.clock != "real":
            parser.error("paired controls require a real-clock candidate; run mock and missing-preflight independently")
        if args.target == "n1" and bool(args.control_kit) != bool(args.control_pin and args.kit):
            parser.error("a paired explicit kit requires --control-kit")
    return args


def main(argv=None):
    args = parse(argv)
    pin = None
    try:
        repo = check_path(args.repo)
        pin = resolve_pin(repo, args.pin)
        if args.target == "align":
            report = align_refusal(repo, args, pin)
        else:
            if sys.platform != "darwin":
                raise DriveError("N1 driving requires macOS default QoS and kqueue")
            if args.control_pin:
                control_pin = resolve_pin(repo, args.control_pin)
                if control_pin == pin:
                    raise DriveError("control pin must differ from the candidate pin")
                control_args = copy(args)
                if args.target == "n1":
                    control_args.kit = args.control_kit
                control = drive_n1(repo, control_args, control_pin)
                report = {"pin": pin, "control": control, "expected_control": args.expect_control}
                if control["verdict"] != args.expect_control:
                    report["verdict"] = "NO_GO_CONTROL"
                else:
                    report.update(drive_n1(repo, args, pin))
            else:
                report = drive_n1(repo, args, pin)
    except (DriveError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        report = {"verdict": "NO_GO_DRIVE", "pin": pin, "error": str(exc)}
    if args.target != "align":
        report.setdefault("stand_ins", stand_ins(args.target, args.clock))
        report.setdefault("first_mbp_only_gate", N1_FIRST_MBP_GATE)
        report.setdefault("mbp_only_gate_status", "UNVERIFIED")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
