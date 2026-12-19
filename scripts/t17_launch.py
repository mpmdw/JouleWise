"""Match T17 S0 preflight and handoff evidence. No executable entry point.

Only the separately verified local owner and witness can supply authentic,
current evidence. Neither function can obtain a reservation or actuate a job.
"""

from __future__ import annotations

from fractions import Fraction
import json
import math
import plistlib
from uuid import UUID

from joulewise import kernel_clock, network_time_off
from scripts import t17_terminal as terminal
from scripts.t17_terminal import absolute, digest, exact, integer, keys, require


NS = 1_000_000_000
SAMPLER = terminal.SAMPLER
QUEUE = "bc7ec0bce7bbaf45ff78d7bec5df89a43cfef015c1888e2a532b0df747928cf7"
PLAN_ID = "T17-cq-n1-edge-smoke-a1"
WINDOW = "02:00-02:35"
SCOPE = (*terminal.BINDINGS, "owner_pid", "owner_birth_us", "sampler_sha256", "model", "os", "build")
CONTEXT = (*SCOPE, "uid", "output", "repo", "python", "packet", "custody", "pin", "interpreter",
           "part1_build", "reservation_begin", "reservation_end", "recovery_s", "allowed_t0",
           "last_arm", "expires_at", "t0", "armed_at", "stream_caps_s")
PREPARATION = ("scope", "begin", "done", "census", "timer", "network_off", "frequency", "gates",
               "t0_plan", "cutoff_plan", "at_arm", "dispatch", "free_bytes")
HANDOFF = ("scope", "result", "fence", "token", "plist", "runner", "wrapper_pid", "wrapper_birth_us",
           "dispatch", "transfer", "observed", "owner_exit", "exit_rc")


def _positive(value):
    require(0 < integer(value) < 2**63)
    return value


def _pair(stamp):
    require(type(stamp) is list and len(stamp) == 2)
    return _positive(stamp[0]), _positive(stamp[1])


def _since(current, previous):
    wall, mono = _pair(current)
    old_wall, old_mono = _pair(previous)
    require(wall >= old_wall and mono >= old_mono)
    return wall - old_wall, mono - old_mono


def _span(ctx, stamp):
    """Absolute wall and independently elapsed time relative to reservation."""
    dw, dm = _since(stamp, ctx["reservation_begin"])
    return ctx["reservation_begin"][0] + dw, ctx["reservation_begin"][0] + dm


def _scope(ctx, data):
    terminal._valid_tree(ctx)
    keys(ctx, CONTEXT)
    require(ctx["attempt"] == terminal.ATTEMPT and ctx["pin"] == terminal.PIN)
    require(ctx["sampler_sha256"] == SAMPLER and ctx["part1_build"] == "25G83")
    exact([ctx["model"], ctx["os"], ctx["build"]], ["Mac15,9", "26.7.4", "25G429"])
    require(ctx["interpreter"] == "3.13.1")
    release = digest(ctx["release_sha256"])
    reservation = digest(ctx["reservation_sha256"])
    require(int(release, 16) and int(reservation, 16) and release != reservation)
    boot = UUID(ctx["boot"])
    require(boot.int != 0 and str(boot) == ctx["boot"].lower())
    require(1 < _positive(ctx["owner_pid"]) < 2**31 and _positive(ctx["uid"]) < 2**32)
    require(_positive(ctx["owner_birth_us"]) * 1000 <= _pair(ctx["reservation_begin"])[0])
    exact(data["scope"], {name: ctx[name] for name in SCOPE})
    output = absolute(ctx["output"])
    require(output.name == terminal.ATTEMPT and output.parent.name == terminal.ROOT_NAME)
    require(absolute(ctx["python"]).parts[-3:] == (".venv", "bin", "python"))
    require(absolute(ctx["repo"]).name == "t17-edge-f5cc50b7")
    require(absolute(ctx["packet"]).name == "pilots-1217-v2")
    require(absolute(ctx["custody"]).name == "magistrate")
    # Whole pinned stage caps are conservative ceilings on any one stream.
    # Never use the whole span or a typical request latency in this gate.
    exact(ctx["stream_caps_s"], {"leg": 530, "soak": 1950})
    t, a = _positive(ctx["t0"]), _positive(ctx["armed_at"])
    lo, hi = _pair(ctx["allowed_t0"])
    last = _positive(ctx["last_arm"])
    expires = _positive(ctx["expires_at"])
    require(terminal.FIRST <= lo <= t <= hi <= last and last - lo <= 600)
    require(t <= a <= min(t + 600, last) and last + 180 <= expires <= terminal.EXPIRES)
    require(terminal._legal_plan(lo) and terminal._legal_plan(last + 600))
    require(terminal._legal_plan(t) and terminal._legal_plan(a + 600))
    # T0 is the floor of the final CPU sample wall stamp.
    require(ctx["reservation_begin"][0] + 780 * NS < (t + 1) * NS)
    horizon = last + 600 + 10970 + _positive(ctx["recovery_s"])
    require(min(_span(ctx, ctx["reservation_end"])) >= horizon * NS)
    for now in _span(ctx, data["dispatch"]):
        require(a * NS <= now)
        require(now + 180 * NS <= min(a + 600, expires, int(terminal.EXPIRES)) * NS)
        require(now + 30 * NS <= (t + 900) * NS)


def _files(ctx):
    kits = ctx["packet"] + "/kits/"
    return (kits + f"n1-edge-smoke-{terminal.KIT}.json", kits + f"queue-{QUEUE}.json",
            ctx["repo"] + "/n1-edge-inputs.json")


def _command(ctx):
    kit, queue, inputs = _files(ctx)
    repo, py = ctx["repo"], ctx["python"]
    return (py, "-B", repo + "/scripts/launch_cadence_span.py", "launch",
            "--repo", repo, "--python-bin", py, "--kit", kit, "--queue", queue,
            "--n1-inputs", inputs, "--batch-window", WINDOW, "--output", ctx["output"],
            "--disk-path", repo, "--custody-root", ctx["custody"],
            "--magistrate-pid", str(ctx["owner_pid"]), "--deadline", str(ctx["t0"] + 10970))


def _success(result):
    keys(result, ("rc", "out", "err"))
    exact(result["rc"], 0)
    exact(result["err"], b"")
    out = result["out"]
    require(type(out) is bytes and 0 < len(out) <= 65536 and out.endswith(b"\n"))
    return out


def _one_line(result):
    data = _success(result)
    require(data.count(b"\n") == 1 and b"\r" not in data)
    return terminal._object(data.decode("utf-8"))


def _plans(ctx, records):
    specs = terminal.schedule()
    for key, when in (("t0_plan", ctx["t0"]), ("cutoff_plan", ctx["armed_at"] + 600)):
        epoch = float(when)  # --t0 is parsed as a float by the pinned CLI.
        expected = dict(terminal._plan(epoch, specs), kit_sha256=terminal.KIT,
                        launch_deadline_epoch_s=epoch + 10070, fence_end_epoch_s=epoch + 10970)
        require(_success(records[key]) == (json.dumps(expected, indent=1, sort_keys=True) + "\n").encode())


def _clocks(ctx, data):
    off = data["network_off"]
    keys(off, ("schema", "argv", "exit_code", "stdout", "stderr", "error",
               "epoch_s", "monotonic_s", "boot_id", "plan_id", "window_id"))
    network_time_off.admit(off)
    require(off["plan_id"] == PLAN_ID and off["window_id"] == ctx["attempt"]
            and off["error"] is None and off["stderr"] == "")
    start = data["census"][0]["start"]
    wall, mono = _pair(start)
    network_time_off.seconds_since_receipt(
        off, dict(epoch_s=wall / NS, monotonic_s=mono / NS, boot_id=ctx["boot"]))
    for key, before, after in zip(("epoch_s", "monotonic_s"), ctx["reservation_begin"],
                                  start, strict=True):
        when = Fraction(str(off[key])) * NS
        require(before <= when <= after - 600 * NS)
    freq = kernel_clock.validate_probe(data["frequency"])
    require(freq["raw_word"] == 0)
    keys(data["gates"], ctx["stream_caps_s"])
    for stage, cap in ctx["stream_caps_s"].items():
        expected = kernel_clock.frequency_gate(freq, cap)
        require(expected["passes"] is True)
        exact(data["gates"][stage], expected)


def _preflight(ctx, data):
    timer = _one_line(data["timer"])
    late = terminal.real(timer["late_ms"])
    exact(timer, dict(python=ctx["interpreter"], platform="darwin", waits=1, late_ms=late,
                      refused_timer="OSError errno 22", ok=True))
    require(0 <= late <= 5 and integer(data["free_bytes"]) >= 25_000_000_000)
    _since(data["begin"], ctx["reservation_begin"])
    _since(data["done"], data["begin"])
    previous = data["done"]
    samples = data["census"]
    require(type(samples) is list and len(samples) == 3)
    for i, observation in enumerate(samples):
        keys(observation, ("start", "end", "top_foreign_pct"))
        top = observation["top_foreign_pct"]
        require(type(top) in (float, int) and math.isfinite(top) and 0 <= top < 30)
        _since(observation["start"], previous)
        if i:
            exact(observation["start"], previous)
        require(min(_since(observation["end"], observation["start"])) >= 60 * NS)
        previous = observation["end"]
    require(previous[0] // NS == ctx["t0"] and data["begin"][0] // NS < ctx["t0"])
    require(max(_since(previous, data["begin"])) <= 3600 * NS)
    _since(data["at_arm"], previous)
    require(data["at_arm"][0] // NS == ctx["armed_at"])
    _since(data["dispatch"], data["at_arm"])


def prepared(ctx, evidence):
    """Return the sole candidate argv for the trusted adapter, or None."""
    try:
        keys(evidence, PREPARATION)
        _scope(ctx, evidence)
        _preflight(ctx, evidence)
        _clocks(ctx, evidence)
        _plans(ctx, evidence)
        return _command(ctx)
    except Exception:
        return None


def _job(ctx, token):
    """Recompute all bytes from the pinned production command, never argv input."""
    repo, py = ctx["repo"], ctx["python"]
    kit, _, inputs = _files(ctx)
    deadline = str(float(ctx["t0"] + 10970))
    root = ctx["custody"]
    label = "com.joulewise.align-r0." + token
    job = root + "/r0-launches/" + token
    args = ["/bin/bash", repo + "/scripts/run_align_r0_launchagent.sh",
            repo + "/scripts/launch_cadence_span.py", py, root, "align-r0:" + token,
            str(ctx["owner_pid"]), deadline, "180", "/usr/bin/pmset", repo, "/usr/bin/pgrep",
            "/bin/kill", job + "/runner.json", "/bin/launchctl", f"gui/{ctx['uid']}/{label}"]
    plist = dict(Label=label, ProgramArguments=args, RunAtLoad=True, WorkingDirectory=repo,
                 EnvironmentVariables={"PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin",
                                       "LC_ALL": "C"},
                 StandardOutPath=job + "/stdout.log", StandardErrorPath=job + "/stderr.log",
                 ExitTimeOut=400, ProcessType="Interactive")
    runner = dict(kind="cadence-legs-v1", argv=[
        py, repo + "/scripts/cadence_legs_runner.py", "run", "--kit", kit,
        "--output", ctx["output"], "--batch-window", WINDOW,
        "--inputs", inputs, "--expected-kit-sha256", terminal.KIT, "--n1-os-build", ctx["build"],
        "--deadline", deadline, "--pmset-bin", "/usr/bin/pmset"])
    return label, job + "/" + label + ".plist", plistlib.dumps(plist), (json.dumps(runner) + "\n").encode()


def claimed(ctx, transfer):
    """Confirm the verified handoff after the fact. Failure retains isolation."""
    try:
        keys(transfer, HANDOFF)
        _scope(ctx, transfer)
        token = transfer["token"]
        require(UUID(token).hex == token and UUID(token).version == 4)
        pid = _positive(transfer["wrapper_pid"])
        require(1 < pid < 2**31 and pid != ctx["owner_pid"])
        birth = _positive(transfer["wrapper_birth_us"]) * 1000
        require(transfer["dispatch"][0] <= birth <= transfer["transfer"][0])
        require(max(_since(transfer["transfer"], transfer["dispatch"])) <= 30 * NS)
        _since(transfer["observed"], transfer["transfer"])
        _since(transfer["owner_exit"], transfer["observed"])
        # The wrapper can begin waiting before the launcher's reply.
        require(max(_since(transfer["owner_exit"], transfer["dispatch"])) < 180 * NS)
        require(max(_span(ctx, transfer["transfer"])) <= (ctx["t0"] + 900) * NS)
        end = min(ctx["armed_at"] + 600, ctx["expires_at"], int(terminal.EXPIRES))
        require(max(_span(ctx, transfer["owner_exit"])) < end * NS)
        exact(transfer["exit_rc"], 0)
        label, path, plist, runner = _job(ctx, token)
        exact(transfer["plist"], plist)
        exact(transfer["runner"], runner)
        fence = dict(purpose="align-r0:" + token, pid=pid, deadline=float(ctx["t0"] + 10970))
        exact(transfer["fence"], fence)
        exact(_one_line(transfer["result"]),
              dict(label=label, plist=path, fence=fence, next="exit the magistrate session now",
                   plan=dict(worst_case_s=9510, expected_s=5550, batch_windows=[WINDOW])))
        return True
    except Exception:
        return False
