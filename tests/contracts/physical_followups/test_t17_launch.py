"""T17 S0 transfer records. No system probes or launch operations."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
import plistlib
import unittest
from uuid import UUID

from joulewise import kernel_clock, network_time_off
from tests.contracts.physical_followups import test_t17_terminal as fixture

try:
    from scripts import t17_launch as gate
except ImportError as error:
    if error.name != "scripts" or "t17_launch" not in str(error):
        raise
    gate = None

NS = 10**9
REPO = "/fixture/code/t17-edge-f5cc50b7"
PACKET = "/fixture/pilots-1217-v2"
KIT = f"{PACKET}/kits/n1-edge-smoke-{fixture.KIT}.json"
QUEUE = PACKET + "/kits/queue-bc7ec0bce7bbaf45ff78d7bec5df89a43cfef015c1888e2a532b0df747928cf7.json"
INPUTS = REPO + "/n1-edge-inputs.json"
PY = "/fixture/measurement/.venv/bin/python"
CUSTODY = "/fixture/magistrate"
TOKEN = UUID("12ab5678-0000-4000-8000-121212121212").hex
JOB = CUSTODY + "/r0-launches/" + TOKEN
LABEL = "com.joulewise.align-r0." + TOKEN
PURPOSE = "align-r0:" + TOKEN
OWNER, WRAPPER = 301, 302
SAMPLER = "60552886b843f3b4483a4f859b06a2a1a4e904d112ea0113d1db10beac116116"
PLAN_ID = "T17-cq-n1-edge-smoke-a1"
WINDOW = "02:00-02:35"


def epoch(clock, day="2026-12-19"):
    return int(datetime.fromisoformat(day + "T" + clock + "-08:00").timestamp())


def line(value):
    return (json.dumps(value) + "\n").encode()


def result(out):
    return dict(rc=0, out=out, err=b"")


def at(t):
    return [t * NS, (t - fixture.T0 + 1_000_000) * NS]


def ctx(t=fixture.T0, age=1):
    a = t + age
    end = a + 600 + 10970 + 1200
    return dict(attempt="T17-S0-a1", release_sha256="1" * 64, reservation_sha256="2" * 64,
                boot=fixture.BOOT, uid=901, owner_pid=OWNER, owner_birth_us=(t - 1900) * 10**6,
                output=fixture.OUTPUT, repo=REPO, python=PY, packet=PACKET, custody=CUSTODY,
                pin=fixture.PIN, sampler_sha256=SAMPLER, interpreter="3.13.1",
                model="Mac15,9", os="26.7.4", build="25G429", part1_build="25G83",
                reservation_begin=at(t - 1800), reservation_end=at(end), recovery_s=1200,
                allowed_t0=[t - 30, t + 5], last_arm=a, expires_at=a + 600, t0=t, armed_at=a,
                stream_caps_s={"leg": 530, "soak": 1950})


def bind(c):
    return {k: c[k] for k in ("attempt", "release_sha256", "reservation_sha256", "boot",
                               "owner_pid", "owner_birth_us", "sampler_sha256", "model", "os", "build")}


def plan(t):
    return dict(schema="joulewise.cadence_span_plan.v1", runner_kind="n1-edge-v1",
                campaign_id="n1-edge-smoke", t0_epoch_s=float(t), deadline_epoch_s=float(t + 9510),
                worst_case_s=9510, blackout_clear=True, expected_s=5550, soak_s=1950, fixed_overhead_s=1200,
                leg_cap_s=530, redo_quota=0, batch_windows=[WINDOW],
                time_model=dict(request_budget_s=200, cooldown_cap_s=300),
                legs=[dict(spec, budget_s=200) for spec in fixture.schedule()["legs"]],
                kit_sha256=fixture.KIT, launch_deadline_epoch_s=float(t + 10070),
                fence_end_epoch_s=float(t + 10970))


def encoded(p):
    return (json.dumps(p, sort_keys=True, indent=1) + "\n").encode()


def frequency():
    return dict(schema_version=kernel_clock.PROBE_SCHEMA, modes=0, raw_word=0, ppm=0.0,
                call_status=5, timex_status=0, errno=0, raw_hex=bytes(kernel_clock.Timex()).hex())


def timer():
    return dict(python="3.13.1", platform="darwin", waits=1, late_ms=5.0,
                refused_timer="OSError errno 22", ok=True)


def prepared(c):
    t, a = c["t0"], c["armed_at"]
    off = dict(schema=network_time_off.SCHEMA, argv=list(network_time_off.OFF_ARGV), exit_code=0,
               stdout="Network Time is already Off.\n", stderr="", error=None, boot_id=c["boot"].lower(),
               plan_id=PLAN_ID, window_id=c["attempt"], epoch_s=float(t - 1200),
               monotonic_s=at(t - 1200)[1] / NS)
    gates = {role: kernel_clock.frequency_gate(frequency(), cap)
             for role, cap in c["stream_caps_s"].items()}
    return dict(scope=bind(c), begin=at(t - 500), done=at(t - 182),
                census=[dict(start=at(z - 60), end=at(z), top_foreign_pct=29.999)
                        for z in (t - 120, t - 60, t)],
                timer=result(line(timer())), network_off=off, frequency=frequency(), gates=gates,
                t0_plan=result(encoded(plan(t))), cutoff_plan=result(encoded(plan(a + 600))),
                at_arm=at(a), dispatch=at(a + 2), free_bytes=25_000_000_000)


def expected(c):
    return (PY, "-B", REPO + "/scripts/launch_cadence_span.py", "launch", "--repo", REPO,
            "--python-bin", PY, "--kit", KIT, "--queue", QUEUE, "--n1-inputs", INPUTS,
            "--batch-window", WINDOW, "--output", fixture.OUTPUT, "--disk-path", REPO,
            "--custody-root", CUSTODY, "--magistrate-pid", str(OWNER), "--deadline", str(c["t0"] + 10970))


def transfer(c):
    d, a = float(c["t0"] + 10970), c["armed_at"]
    fence = dict(purpose=PURPOSE, deadline=d, pid=WRAPPER)
    plist = JOB + "/" + LABEL + ".plist"
    runner = {"kind": "cadence-legs-v1",
              "argv": [PY, REPO + "/scripts/cadence_legs_runner.py", "run", "--kit", KIT, "--output",
                       fixture.OUTPUT, "--batch-window", WINDOW, "--inputs", INPUTS, "--expected-kit-sha256",
                       fixture.KIT, "--n1-os-build", "25G429", "--deadline", str(d), "--pmset-bin", "/usr/bin/pmset"]}
    arguments = ["/bin/bash", REPO + "/scripts/run_align_r0_launchagent.sh",
                 REPO + "/scripts/launch_cadence_span.py", PY, CUSTODY, PURPOSE, str(OWNER), str(d), "180",
                 "/usr/bin/pmset", REPO, "/usr/bin/pgrep", "/bin/kill", JOB + "/runner.json",
                 "/bin/launchctl", f"gui/901/{LABEL}"]
    job = dict(Label=LABEL, ProgramArguments=arguments, RunAtLoad=True, WorkingDirectory=REPO,
               EnvironmentVariables={"PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"},
               StandardOutPath=JOB + "/stdout.log", StandardErrorPath=JOB + "/stderr.log", ExitTimeOut=400,
               ProcessType="Interactive")
    msg = dict(label=LABEL, plist=plist, fence=fence,
               plan=dict(worst_case_s=9510, expected_s=5550, batch_windows=[WINDOW]),
               next="exit the magistrate session now")
    return dict(scope=bind(c), result=result(line(msg)), fence=fence, token=TOKEN,
                plist=plistlib.dumps(job), runner=line(runner), wrapper_pid=WRAPPER,
                wrapper_birth_us=(a + 3) * 10**6, dispatch=at(a + 2), transfer=at(a + 4),
                observed=at(a + 5), owner_exit=at(a + 6), exit_rc=0)


def setval(d, keys, v):
    for k in keys[:-1]:
        d = d[k]
    d[keys[-1]] = v


class Handoff(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(gate, "implement scripts.t17_launch")

    def check(self, c, evidence, ok, claimed=False):
        saved = deepcopy((c, evidence))
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = gate.claimed(c, evidence) if claimed else gate.prepared(c, evidence)
        self.assertEqual(log.getvalue(), "")
        self.assertEqual((c, evidence), saved)
        if claimed:
            self.assertIs(actual, ok)
        elif ok:
            self.assertEqual(actual, expected(c))
        else:
            self.assertIsNone(actual)

    def test_one_exact_invocation_and_plist(self):
        c = ctx()
        self.check(c, prepared(c), True)
        self.check(c, transfer(c), True, True)

    def test_edges_with_both_plans(self):
        for clock, valid in (("02:34:59", False), ("02:35:00", True), ("10:40:00", True),
                             ("10:40:01", False), ("13:14:59", False), ("13:15:00", True),
                             ("22:37:10", True), ("22:37:11", False)):
            c = ctx(epoch(clock), 0)
            self.check(c, prepared(c), valid)
        for day, valid in (("2026-12-16", False), ("2026-12-17", True),
                           ("2026-12-24", True), ("2026-12-25", False)):
            c = ctx(epoch("08:00:00", day), 0)
            self.check(c, prepared(c), valid)
        for age, valid in ((-1, False), (0, True), (600, True), (601, False)):
            c = ctx(age=age)
            self.check(c, prepared(c), valid)
        c = ctx(epoch("10:40:00"), 1)
        self.check(c, prepared(c), False)
        c = ctx(epoch("13:15:00", "2026-12-24"))
        self.check(c, prepared(c), False)

    def test_invalid_context_and_wrong_envelope(self):
        base = ctx()
        for k, v in (("release_sha256", "a"*63), ("reservation_sha256", None),
                     ("attempt", "T17-S0-a2"), ("owner_pid", True), ("owner_birth_us", 0),
                     ("boot", ""), ("model", "MacBook"), ("os", "26.7.3"), ("part1_build", "25G429"),
                     ("sampler_sha256", "0"*64), ("build", "25G83"), ("pin", "a"*40),
                     ("output", fixture.OUTPUT + "/.."), ("repo", "no/relative"),
                     ("python", "/usr/bin/python"), ("custody", "/var/../alias"),
                     ("packet", PACKET + "\n"), ("last_arm", base["t0"] - 1),
                     ("allowed_t0", [base["t0"] + 1, base["t0"] + 2]),
                     ("recovery_s", 0), ("reservation_end", at(base["t0"] + 10970)),
                     ("stream_caps_s", {})):
            with self.subTest(key=k):
                c = dict(base, **{k: v})
                self.check(c, prepared(base), False)
                self.check(c, transfer(base), False, True)
        for side in (False, True):
            d = transfer(base) if side else prepared(base)
            for key in d:
                self.check(base, {k: v for k, v in d.items() if k != key}, False, side)
            self.check(base, dict(d, extra=True), False, side)
            for key in d["scope"]:
                bad = deepcopy(d)
                bad["scope"][key] = 0
                self.check(base, bad, False, side)

    def test_full_double_plan_and_bindings(self):
        c = ctx()
        for which in ("t0_plan", "cutoff_plan"):
            base = prepared(c)
            for path, value in (
                (("t0_epoch_s",), c["t0"]), (("legs", 2, "phase_cmd"), False),
                (("legs", 4, "seed"), 32), (("legs", 0, "leg_id"), "L002"),
                (("deadline_epoch_s",), 1.0), (("launch_deadline_epoch_s",), float(c["t0"] + 10970)),
                (("legs",), []), (("fence_end_epoch_s",), 1.0),
                (("batch_windows",), []), (("redo_quota",), False), (("blackout_clear",), 1),
                (("expected_s",), 5600), (("leg_cap_s",), 529), (("kit_sha256",), "e"*64),
                (("time_model", "cooldown_cap_s"), 299), (("runner_kind",), "cadence-legs-v1"),
            ):
                doc = json.loads(base[which]["out"])
                setval(doc, path, value)
                self.check(c, dict(base, **{which: result(encoded(doc))}), False)
            bad = base[which]["out"].replace(b"{", b'{"redo_quota":0,', 1)
            for item in (result(bad), dict(base[which], rc=False), dict(base[which], err=b"warning")):
                self.check(c, dict(base, **{which: item}), False)

    def test_timer_shape_and_bounds(self):
        c = ctx()
        for key, val in (("waits", True), ("waits", 2), ("late_ms", 5.001), ("late_ms", -0.001),
                         ("late_ms", float("nan")), ("ok", 1), ("refused_timer", "OSError errno 1"),
                         ("platform", "linux"), ("python", "3.13.2")):
            self.check(c, dict(prepared(c), timer=result(line(dict(timer(), **{key: val})))), False)
        good = line(timer())
        for out in (b"", good + b"\n", good * 2, good[:-1], b"\xff", b'{"waits":2,' + good[1:]):
            self.check(c, dict(prepared(c), timer=result(out)), False)
        self.check(c, dict(prepared(c), timer=result(line(dict(timer(), late_ms=0.0)))), True)

    def test_clocks_and_reservation_horizon(self):
        c = ctx()
        t, a = c["t0"], c["armed_at"]
        for path, val in (
            (("done",), at(t - 179)), (("begin",), at(t - 181)), (("at_arm",), at(a + 1)),
            (("dispatch",), at(a - 1)), (("dispatch",), at(a + 601)),
            (("free_bytes",), 24_999_999_999), (("census", 1, "start"), at(t - 119)),
            (("census", 1, "start"), at(t - 121)), (("census", 2, "end"), at(t + 1)),
            (("census", 1, "top_foreign_pct"), 30.0), (("census", 2, "top_foreign_pct"), True),
            (("census", 0, "top_foreign_pct"), float("inf")), (("census",), []),
            (("gates", "soak", "passes"), 1), (("gates", "leg", "t_stream_max_s"), 529.0),
            (("frequency", "raw_word"), 1), (("frequency", "raw_hex"), "ff"),
            (("network_off", "boot_id"), "0"*32), (("network_off", "error"), "read failed"),
            (("network_off", "stdout"), "setUsingNetworkTime: On\n"),
            (("network_off", "window_id"), "T17-S0-a2"), (("network_off", "plan_id"), "orig"),
        ):
            e = prepared(c)
            setval(e, path, val)
            self.check(c, e, False)
        for index in (0, 1):
            short = deepcopy(c)
            short["reservation_end"][index] -= 1
            self.check(short, prepared(short), False)
            e = prepared(c)
            e["census"][1]["end"][index] -= 1
            self.check(c, e, False)
            e = prepared(c)
            e["network_off"][("epoch_s", "monotonic_s")[index]] = e["dispatch"][index]/NS - 599.999
            self.check(c, e, False)
        for age, ok in ((3600, True), (3601, False)):
            long = ctx()
            long["reservation_begin"] = at(t - 4000)
            long["owner_birth_us"] = (t - 4100) * 10**6
            e = prepared(long)
            e["begin"] = at(t - age)
            self.check(long, e, ok)
        late = ctx(age=600)
        self.check(late, dict(prepared(late), dispatch=at(t + 901)), False)

    def test_coordinated_frequency_and_short_settle(self):
        c = ctx()
        e = prepared(c)
        # Both gates agree and pass, but the independent zero-word requirement remains.
        raw = kernel_clock.Timex()
        raw.freq = 1
        probe = dict(frequency(), raw_hex=bytes(raw).hex(), raw_word=1, ppm=1.0 / 65536)
        e["frequency"] = probe
        e["gates"] = {k: kernel_clock.frequency_gate(probe, n) for k, n in c["stream_caps_s"].items()}
        self.assertTrue(all(v["passes"] for v in e["gates"].values()))
        self.check(c, e, False)
        e = prepared(c)
        e["network_off"].update(epoch_s=float(e["dispatch"][0]/NS - 600),
                                monotonic_s=float(e["dispatch"][1]/NS - 600))
        self.check(c, e, True)
        e["network_off"]["monotonic_s"] += 0.000001
        self.check(c, e, False)

    def test_plist_process_type_and_priority(self):
        c = ctx()
        for key, v in (("ProcessType", "Background"), ("ProcessType", "Standard"),
                       ("ProcessType", None), ("Nice", 5), ("LowPriorityIO", True),
                       ("RunAtLoad", 1), ("KeepAlive", True), ("ExitTimeOut", 399),
                       ("StandardOutPath", "/elsewhere"), ("WorkingDirectory", "/tmp"),
                       ("EnvironmentVariables", {"DYLD_INSERT_LIBRARIES": "untrusted"})):
            x = transfer(c)
            p = plistlib.loads(x["plist"])
            if v is None:
                del p[key]
            else:
                p[key] = v
            self.check(c, dict(x, plist=plistlib.dumps(p)), False, True)
        x = transfer(c)
        for i in range(len(plistlib.loads(x["plist"])["ProgramArguments"])):
            p = plistlib.loads(x["plist"])
            p["ProgramArguments"][i] += ".changed"
            self.check(c, dict(x, plist=plistlib.dumps(p)), False, True)
        duplicate = x["plist"].replace(b"<dict>", b"<dict><key>ProcessType</key><string>Background</string>", 1)
        self.check(c, dict(x, plist=duplicate), False, True)

    def test_runner_argv_and_receipt(self):
        c = ctx()
        x = transfer(c)
        for i in range(len(json.loads(x["runner"])["argv"])):
            r = json.loads(x["runner"])
            r["argv"][i] += ".changed"
            self.check(c, dict(x, runner=line(r)), False, True)
        for path, val in (
            (("next",), "retry"), (("label",), "com.joulewise.night"), (("plist",), JOB),
            (("fence", "pid"), OWNER), (("fence", "deadline"), c["t0"] + 10970),
            (("fence", "purpose"), PURPOSE + "1"), (("plan", "worst_case_s"), 9509),
        ):
            msg = json.loads(x["result"]["out"])
            setval(msg, path, val)
            self.check(c, dict(x, result=result(line(msg))), False, True)
        for k, v in (("rc", False), ("rc", 1), ("err", b"warning"), ("out", b"")):
            self.check(c, dict(x, result=dict(x["result"], **{k: v})), False, True)

    def test_transfer_limits_and_liveness(self):
        c = ctx()
        a = c["armed_at"]
        for path, val in (
            (("exit_rc",), False), (("exit_rc",), 9), (("wrapper_pid",), OWNER), (("wrapper_pid",), 1),
            (("wrapper_birth_us",), c["owner_birth_us"]), (("wrapper_birth_us",), (a + 7)*10**6),
            (("fence", "pid"), WRAPPER + 10), (("token",), TOKEN.upper()),
            (("owner_exit",), at(a + 4)), (("observed",), at(a + 3)),
            (("transfer",), at(a + 2 + 31)), (("dispatch",), at(a - 1)),
        ):
            d = transfer(c)
            setval(d, path, val)
            self.check(c, d, False, True)
        for idx in (0, 1):
            d = transfer(c)
            d["owner_exit"][idx] = d["transfer"][idx] + 180*NS
            self.check(c, d, False, True)
        self.check(c, dict(transfer(c), owner_exit=at(a + 183)), True, True)
