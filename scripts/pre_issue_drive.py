#!/usr/bin/env python3
"""Drive pinned campaign entry points with synthetic hardware on the Air."""

from __future__ import annotations

import argparse
from copy import copy
import hashlib
from importlib.metadata import PackageNotFoundError, distribution
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / "scripts/pre_issue_support"
PYTHON = str(Path(sys.executable).resolve())
GIT = "/usr/bin/git"
N1_INPUTS = (
    "n1-edge-inputs.json",
    "configs/align/v4/r1_runtime.json",
    "configs/campaign_policies/quiet_mac_p2_b5.json",
    *(f"configs/campaigns/n1_edge_v1/{model}-{workload}.json"
      for model in ("qwen3-1p7b", "qwen3-8b") for workload in ("d42", "p2048")),
)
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
    "Leg host environment observations including the display, screensaver and adapter probes",
)
N1_FIRST_MBP_GATE = "Live pre-arm host preflight on the MBP, including the actual load census and hardware checks"
ALIGN_CHILDREN = (
    "scripts/align_v4_session.py prepare", "scripts/align_v4_session.py install",
    "python -c (runtime stack identity probe)",
    "scripts/magistrate_watchdog.py --dry-run", "python -c (watchdog plan discovery)",
    "scripts/install_night_agent.sh", "python -m joulewise.night_agent_install",
    "scripts/run_night.py preflight", "scripts/run_night.py run",
    "scripts/capture_t0_step.py sequence", "scripts/launch_window.py",
    "scripts/run_campaign.py", "python -m joulewise", "scripts/b6_courier.sh",
)
PREFLIGHT_VAR = "JOULEWISE_CAMPAIGN_PREFLIGHT_JSON"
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


def protected(path):
    name = path.as_posix().lower()
    return (
        name.startswith(("/users/edr/night-", "/users/edr/campaign-out", "/volumes/jw-ext/bytes-release"))
        or bool(set(path.parts) & {"custody", "withheld", "sealed", "restricted"})
        or "/docs/bytes/stage1/" in f"/{name}"
        or "/docs/registrations/" in f"/{name}" and not name.endswith(".schema.json")
        or "/configs/campaigns/align_v4/registration/" in f"/{name}"
    )


def check_path(path):
    # Check the supplied spelling before resolving symlinks and again at the target.
    if protected(path.absolute()) or protected(path.resolve()):
        raise DriveError("protected input path")
    return path.resolve()


def align_refusal(repo, args, pin):
    kit = args.kit
    if kit.is_absolute() or ".." in kit.parts or protected(kit):
        raise DriveError("ALIGN kit must name a repository-relative kit directory")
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
        "WP5_TRACE": str(trace), "WP5_MODE": mode,
        "WP5_MLX_GENERATE": str(mlx_generate) if mlx_generate else "",
        "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
    }


def clean_clone(repo, checkout, pin, env):
    git(repo, "clone", "--shared", "--no-checkout", "--", str(repo), str(checkout), env=env)
    git(checkout, "config", "core.sparseCheckout", "true", env=env)
    git(checkout, "config", "core.sparseCheckoutCone", "false", env=env)
    patterns = ["/joulewise/**/*.py", "/scripts/**/*.py", "/scripts/**/*.sh",
                "/docs/registrations/n1_edge_v1.schema.json", *(f"/{path}" for path in N1_INPUTS)]
    (checkout / ".git/info/sparse-checkout").write_text("\n".join(patterns) + "\n")
    git(checkout, "checkout", "--detach", pin, env=env)
    if git(checkout, "rev-parse", "HEAD", env=env).strip() != pin:
        raise DriveError("clone HEAD mismatch")
    if git(checkout, "status", "--porcelain", env=env).strip():
        raise DriveError("pinned clone is dirty")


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
        events = [json.loads(line) for line in logfile.read_text().splitlines()]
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


def saw_missing_preflight(trace):
    for logfile in trace.glob("*.jsonl"):
        with logfile.open() as events:
            if any(json.loads(line) == ["preflight_present", False] for line in events):
                return True
    return False


def span_result(receipt, runner_rc, kit, world, checkout, env):
    soak_log = world / "span/soak.stderr.log"
    if (
        runner_rc != 0 and soak_log.is_file()
        and SOAK_IMPORT_ERROR in soak_log.read_text()
    ):
        return {"verdict": "NO_GO_SOAK_IMPORT", "missing_module": "scripts.align_v4_kit"}
    if not receipt.is_file():
        return {"verdict": "NO_GO_RUNNER", "runner_exit": runner_rc}
    record = json.loads(receipt.read_text())
    if runner_rc != 0:
        return {
            "verdict": "NO_GO_RUNNER", "runner_exit": runner_rc,
            "failed_steps": [step["name"] for step in record["steps"] if step["rc"]],
        }

    span = receipt.parent
    rows = span / "n1_rows.jsonl"
    members = [json.loads(line) for line in rows.read_text().splitlines()][1:]
    completed = sum(row["status"] == "completed" for row in members)
    all_rows = {"legs_completed": completed, "legs_expected": len(kit["legs"])}
    if saw_missing_preflight(Path(env["WP5_TRACE"])):
        return {"verdict": "NO_GO_MISSING_CAMPAIGN_PREFLIGHT", "missing": PREFLIGHT_VAR, **all_rows}
    if completed != len(kit["legs"]) or any(row["part1_exclusions"] for row in members):
        return {"verdict": "NO_GO_LEGS", **all_rows, "exclusions": sorted({
            reason for row in members for reason in row["part1_exclusions"]
        })}
    if kit["span"] != 0:
        return {"verdict": "PASS", **all_rows}

    result = run_python(checkout, env, "-m", "joulewise.n1_edge_analysis", "--smoke", str(rows),
                        "--smoke-kit", kit["kit"], "--production-root", str(world))
    predicates = json_child(checkout, env, "smoke-predicates", span, kit["kit"])
    timing = json.loads((span / "n1-smoke-checks.json").read_text())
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
    if result.returncode and SOAK_IMPORT_ERROR in result.stderr:
        return {"verdict": "NO_GO_SOAK_IMPORT", "missing_module": "scripts.align_v4_kit"}
    passed = result.returncode == 0 and (world / "soak/soak_reference.json").is_file()
    return {"verdict": "PASS" if passed else "NO_GO_SOAK", "soak_exit": result.returncode}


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
        if result.returncode:
            return {"verdict": "NO_GO_LEGS", "leg": leg_id, "exit": result.returncode}
        row = json.loads((leg / "runtime/n1-row.json").read_text())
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
    code = check_path(override).read_bytes()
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
            if args.kit:
                kit_path = check_path(args.kit)
                if not kit_path.is_file():
                    raise DriveError("kit file is missing")
            else:
                kit_dir = world / "kit"
                kit_dir.mkdir()
                kit_path = kit_dir / "synthetic-s0.json"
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
    except (DriveError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        report = {"verdict": "NO_GO_DRIVE", "pin": pin, "error": str(exc)}
    if args.target != "align":
        report.setdefault("stand_ins", stand_ins(args.target, args.clock))
        report.setdefault("first_mbp_only_gate", N1_FIRST_MBP_GATE)
        report.setdefault("mbp_only_gate_status", "UNVERIFIED")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
