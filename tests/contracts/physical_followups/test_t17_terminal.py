"""Offline contract for the uncounted S0 terminal evidence reducer."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import importlib
import io
import json
import random
import unittest


PIN = "f5cc50b711504dab290e6336ba6ef36654a10c86"
KIT = "54c351620f8148c860550d5cbb6e702ca749ef69d9a6e8ef25ad2d38ad4a0bd1"
SCHEDULE = "39feed208fecee6aa34604bb03bce2df8b5cf8786210f2aa9d49b0d73a365b49"
POLICY = "ba0f7b7f1538fe87f6281362efbba4b05f7dff74b4bfd78e84c98b9e8859bc60"
SEED = "n1-edge-v1/2026-12-04"
SAMPLER = "60552886b843f3b4483a4f859b06a2a1a4e904d112ea0113d1db10beac116116"
CAMPAIGN = "n1-edge-smoke"
LEGS = [f"L{i:03d}" for i in range(1, 13)]
T0 = 1_797_678_000  # Synthetic 03:00 Pacific.
D = T0 + 10_970
NS = 10**9
BOOT = "10101010-1010-4010-8010-101010101010"
ROOT = "/fixture/t17-edge-exploratory-v1"
OUTPUT = ROOT + "/T17-S0-a1"
RECEIPT = "runner_receipt.json"
STAGES = "chain-stages.jsonl"
PLAN = "span_plan.json"
VOLUMES = "volume_censuses.jsonl"
AGENTS = "censuses.jsonl"
ENV = "n1-environment-preflight.json"
METER = "meter_supervision.jsonl"
STREAM = "hazards/meter/stream-001.jsonl"
SENTINEL = "DO_NOT_EMIT_SYNTHETIC_DETAIL"


def reducer(name):
    try:
        return importlib.import_module("scripts." + name).clean
    except ModuleNotFoundError as error:
        if error.name not in ("scripts", "scripts." + name):
            raise
        return None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def encode(key, doc):
    if isinstance(doc, bytes):
        return doc
    if key.endswith(".jsonl"):
        return b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in doc)
    if key == ENV:
        return json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    indent = 1 if key == PLAN else 2
    return (json.dumps(doc, sort_keys=True, indent=indent) + "\n").encode()


def schedule():
    legs = []
    pairs = [("qwen3-1p7b", "P2048", (0.0, 0.5)), ("qwen3-8b", "D42", (0.25, 0.75))]
    for block, (model, workload, phases) in enumerate(pairs):
        draws = [(arm, phase) for arm in ("native", "sync0", "sync1000") for phase in phases]
        random.Random(int(sha(f"{SEED}/S0/{block}".encode())[:16], 16)).shuffle(draws)
        for arm, phase in draws:
            seed = int(sha(f"n1-edge-v1/{SEED}/0/{block}/0/{arm}/{phase}".encode())[:15], 16)
            legs.append(dict(schema="joulewise.cadence_leg_spec.n1.v1", campaign_id=CAMPAIGN,
                             leg_id=LEGS[len(legs)], seed=seed, start_band="q0", model=model,
                             workload=workload, arm=arm, phase_cmd=phase, gap_ms=1000 if arm == "sync1000" else 0,
                             block=block + 1, round=1))
    return dict(schema="joulewise.n1_edge_schedule.v1", span=0, master_seed=SEED, legs=legs)


def stamp(t):
    return dict(epoch_s=float(t), monotonic_ns=round((t - T0 + 60_000) * 1e9))


def supervisor_stamp(t):
    tick = stamp(t)["monotonic_ns"]
    return dict(wall_s=t, monotonic_ns=tick, monotonic_raw_ns=tick + 1000)


def environment(t):
    checks = (
        ("power_source_not_ac", "power_source", "AC Power"),
        ("external_power_not_connected", "power.external_connected", True),
        ("low_power_mode_enabled", "low_power_mode", False),
        ("display_not_all_asleep", "display_power_state", "all_asleep"),
        ("screensaver_engaged", "screensaver_engaged", False),
        ("thermal_not_nominal", "thermal_pressure", "nominal"),
    )
    findings = [dict(field=f, code=c, status="pass", actual=v, required=v, critical=True)
                for c, f, v in checks]
    loads = dict(load_average_1m=0.2, load_average_5m=0.3, load_average_15m=0.4)
    snapshot = {f: v for _, f, v in checks if "." not in f}
    snapshot.update(loads, power=dict(external_connected=True, is_charging=False, fully_charged=True,
                                      adapter_watts=140, adapter_description="fixture"),
                    build_version="25G429", hw_model="Mac15,9", product_version="26.7.4", errors={})
    snapshot.update(battery_percent=100, battery_state="charged", display_sleep_prevented=False,
                    screensaver_module=None, screensaver_delay_s=0, hid_idle_s=320.0,
                    thermal_probe_reason=None, memory_free_percent=75.0, memory_pressure_percent=25.0,
                    uptime_s=60_000 + (t - T0), boot_time_s=T0 - 60_000, product_name="macOS",
                    logical_cpu_count=16, cpu_brand="fixture", clock_sync=dict(status="limited_without_admin",
                    timed_running=False, timed_probe_error=None), python_packages={
                        pkg: dict(present=True, version=version) for pkg, version in (
                            ("mlx", "fixture"), ("mlx-lm", "0.31.3"), ("transformers", "fixture"))},
                    memory=dict.fromkeys("swap_usage page_size_bytes pages_free pageins pageouts "
                                         "pages_occupied_by_compressor pages_stored_in_compressor compressor_bytes".split()),
                    display=dict(status="ok", probe="system_profiler_spdisplays", reason=None,
                                 active_displays=1, built_in_display_count=1, external_display_count=0,
                                 asleep_evidence_count=1, asleep_display_count=1,
                                 framebuffer_pipes_total=3, framebuffer_pipes_external_capable=2))
    snapshot["memory"].update(page_size_bytes=16384, pages_free=10, pageins=4, pageouts=1,
                              pages_occupied_by_compressor=2, pages_stored_in_compressor=4,
                              compressor_bytes=32768, swap_usage=dict(total="1M", used="0M", free="1M"))
    sd, fd = sha(canonical(snapshot)), sha(canonical(findings))
    evaluation = dict(schema_version="joulewise.environment_evaluation.v1", eligible=True,
                      findings=findings, snapshot_sha256=sd, findings_sha256=fd,
                      load_average_evidence=dict(loads, admission_gate=False))
    return dict(schema_version="joulewise.campaign_environment_preflight.v1",
                captured_at=datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z"),
                policy_sha256=POLICY, snapshot=snapshot, evaluation=evaluation, initial_snapshot_sha256=sd,
                initial_findings_sha256=fd, override=None, admitted=True, enforced=True,
                arm_quiet_mode=dict(requested=False, countdown_s=None, command=None,
                                    command_returncode=None, verified_by_reprobe=False))


def context():
    return dict(attempt="T17-S0-a1", boot=BOOT, release_sha256="1" * 64, reservation_sha256="2" * 64,
                t0=T0, armed_at=T0 + 1, output=OUTPUT, kit_sha256=KIT, pin=PIN,
                schedule_sha256=SCHEDULE, checked_at=T0 + 13000)


def operational():
    t = T0 + 30.25
    specs = schedule()["legs"]
    plan = dict(schema="joulewise.cadence_span_plan.v1", runner_kind="n1-edge-v1",
                campaign_id=CAMPAIGN, t0_epoch_s=t, deadline_epoch_s=t + 9510, worst_case_s=9510,
                blackout_clear=True, expected_s=5550, soak_s=1950, fixed_overhead_s=1200,
                leg_cap_s=530, redo_quota=0, batch_windows=["02:00-02:35"],
                time_model=dict(request_budget_s=200, cooldown_cap_s=300),
                legs=[dict(spec, budget_s=200) for spec in specs])
    soak_path = OUTPUT + "/soak/soak_reference.json"
    receipt = dict(schema="joulewise.cadence_span_receipt.v1", runner_kind="n1-edge-v1", mock=False,
                   started=stamp(t), deadline=float(D), work_reserve_s=370, rc=0, roster=LEGS.copy(),
                   kit=dict(campaign_id=CAMPAIGN, sha256=KIT, frozen_commit=PIN), brackets=False,
                   e3_status="not_estimable", legs_finished=12, legs_planned=12, load_redos_used=0,
                   batch_windows=["02:00-02:35"], soak_reference=soak_path, steps=[], feeds={}, legs=[],
                   span_result=dict(chain_exit_code=0, chain_outcome="COMPLETE", fault=False,
                                    outcome="MEASURED_OK", verdict="12/12 legs run"))
    files = {RECEIPT: receipt, PLAN: plan, STAGES: [], VOLUMES: [], AGENTS: []}
    ctx = context()
    t += 0.125

    def step(name, result=None, *, duration=0.5, kind="host", cap=None):
        nonlocal t
        start = t + 0.001
        end = t + duration
        receipt["steps"].append(dict(name=name, started=stamp(t), ended=stamp(end), rc=0,
                                     result=deepcopy(result if result is not None else {"rc": 0})))
        stage = dict(stage_id=name, kind=kind, started_epoch_s=start, cap_s=cap)
        files[STAGES].extend([dict(stage, event="start", rc=None, ended_epoch_s=None),
                              dict(stage, event="end", rc=0, ended_epoch_s=end + 0.001)])
        if name.endswith("-volumes") and name != "stop-volumes":
            mount = dict(device="/dev/disk1s1s1", mount_point="/", fs_type="apfs")
            mount["class"] = "internal"
            files[VOLUMES].append(dict(stamp(t + 0.25), point="r1-smoke", verdict="PASS",
                                       reasons=[], external=[], mounts=[mount]))
        t = end + 0.125

    frozen = dict(rc=0, head=PIN, paths=490)
    step("deadline", dict(rc=0, remaining_s=D - 370 - t - 0.125))
    step("frozen", frozen)
    step("night_agents", dict(rc=0, stdout="PID\tStatus\tLabel\n"))
    step("ac_power", dict(rc=0, stdout="Now drawing from 'AC Power'\n"))
    step("condition13", frozen)
    agent_t = t + 0.25
    step("start-agents")
    meter_t = t + 0.25
    step("start-meter", duration=2.5)
    step("start-volumes")
    step("read_power", dict(rc=0, ac_powermode=0, automatic=True))
    step("display", dict(rc=0, exit_code=0, stderr="", epoch_s=t + 0.125,
                         argv=["/usr/bin/pmset", "displaysleepnow"]))
    step("dwell", dict(rc=0, dwell_s=300), duration=300.125)
    files[ENV] = environment(t + 0.25)
    step("environment_preflight", dict(rc=0, admitted=True, path=ENV, sha256=sha(encode(ENV, files[ENV])),
                                       policy_sha256=POLICY, snapshot_sha256=files[ENV]["initial_snapshot_sha256"],
                                       not_passed=[]))
    step("plan", dict(rc=0, deadline_epoch_s=plan["deadline_epoch_s"], worst_case_s=9510,
                      expected_s=5550, legs=LEGS.copy()))
    step("before-soak-volumes")
    step("soak", dict(rc=0, path=soak_path), duration=1805.25, kind="soak", cap=1950.0)
    for spec in specs:
        leg = spec["leg_id"]
        step(f"before-{leg}-volumes")
        start = t - 0.01
        step(f"{leg}.a1", dict(leg_status="complete"), duration=150.25, kind="leg", cap=530)
        end = t - 0.01
        attempt = dict(attempt=1, started_epoch_s=start, ended_epoch_s=end, wall_s=end - start,
                       os_batch_wait_s=0.0, contaminated=False, redo_reason=None, redone=False,
                       os_load=dict(seconds=None, max_busy_cores=None, max_gap_s=None),
                       leg_status="complete", output_dir=f"legs/{leg}/runtime")
        summary = dict(leg_id=leg, seed=spec["seed"], start_band="q0", band_reached=False, g0_s=None,
                       g0_outcome=None, wall_s=end - start, budget_s=200, attempts=1,
                       contaminated_redos=0, redo_reasons=[], os_level_max=None, pm_nominal=None,
                       started_epoch_s=start, ended_epoch_s=t - 0.005, admitted=True)
        receipt["legs"].append(dict(leg_id=leg, attempts=[attempt], summary=summary, budget_s=200))
    step("restore", dict(rc=0, argv=["sudo", "-n", "/usr/bin/pmset", "-c", "powermode", "0"],
                         exit_code=0, stderr="", observed=0, ok=True, marker=None, marker_removed=False),
         kind="close")
    stop = dict(rc=0, proven_stopped=True)
    step("stop-volumes", stop, kind="close")
    argv = ["/fixture/venv/bin/python", "-B", "/fixture/repo/scripts/km003c_monitor.py",
            "--out", OUTPUT + "/" + STREAM]
    meter_stop = dict(requested=supervisor_stamp(t + 0.01), was_running=True, returncode=0,
                      group_absent=True, group_census=[], proven_stopped=True)
    schema = "joulewise.b5_monitor_supervision.v1"
    supervisor = dict(schema=schema, argv=argv, starts=1, restarts=0, start_failures=0, exits=[], gaps=[],
                      stop=meter_stop, journal=METER, errors=[], crash_loop=False)
    files[METER] = [dict(schema=schema, event="start", at=supervisor_stamp(meter_t), pid=7777, pgid=7777,
                         start_time="Sat Dec 19 11:00:34 2026",
                         argv=argv.copy()),
                    dict(schema=schema, event="stop", at=supervisor_stamp(t + 0.375), **deepcopy(meter_stop))]
    meter = dict(stop, supervisor=supervisor, group=dict(group_census=[], reaped=True))
    receipt["meter"] = dict(present=True, proven_stopped=True, polls=int(5 * (t - meter_t)),
                            bad_polls=0, usb_errors=0, elapsed_s=t - meter_t)
    step("stop-meter", meter, kind="close")
    while agent_t < t - 2:
        files[AGENTS].append(dict(argv=["/usr/bin/pgrep", "-a", "-lf", "[c]odex|[c]laude"],
                                  exit_code=1, stdout="", stderr="", refusal=None,
                                  monotonic_ns=stamp(agent_t)["monotonic_ns"]))
        agent_t += 30.25
    step("stop-agents", stop, kind="close")
    step("close-volumes", kind="close")
    receipt["ended"] = stamp(t + 1.5)
    opaque = {"meter.stdout.log": sha(b""), "meter.stderr.log": sha(b""), STREAM: "8" * 64}
    for name, paths in (("volumes", [VOLUMES]), ("meter", [METER, *opaque]), ("agents", [AGENTS])):
        entries = [dict(path=k, sha256=opaque[k] if k in opaque else sha(encode(k, files[k]))) for k in paths]
        receipt["feeds"][name] = dict(stop=deepcopy(meter if name == "meter" else stop), files=entries)
    ctx["receipt_mtime"] = int(t + 1.75)
    ctx["sampler_sha256"] = SAMPLER
    ctx["witness"] = dict(boot=BOOT, sampler_sha256=SAMPLER, release_sha256=ctx["release_sha256"],
                          reservation_sha256=ctx["reservation_sha256"], attempt=ctx["attempt"],
                          close_at_ns=int(Fraction(str(t + 12.0)) * NS),
                          build="25G429", product="26.7.4", model="Mac15,9",
                          wrapper_exit=0, runner_exit=0, ac_powermode=0, frequency_word=0,
                          service_gone=True, fence_gone=True, spotlight_restored=True, groups_empty=True,
                          no_power_debt=True, boot_stable=True, clocks_ok=True, handoff_ok=True,
                          full_process_exclusion=True, off_policy=True, soak_verified=True,
                          feed_digests=opaque, meter_argv=argv.copy())
    return ctx, files


def amend(tree, address, value):
    """One mutation by slash-free path components, including list indices."""
    *route, key = address
    for part in route:
        tree = tree[part]
    tree[key] = value


def step_index(files, name):
    return next(i for i, s in enumerate(files[RECEIPT]["steps"]) if s["name"] == name)


class Probe:
    """No filesystem access. Every attempted key is observable, even if a caller swallows errors."""

    def __init__(self, ctx, files):
        self.data = {key: encode(key, value) for key, value in files.items()}
        self.ctx = dict(ctx, sha256={key: sha(raw) for key, raw in self.data.items()})
        self.reads = []
        self.called = []
        self.response = (0, b"", b"")

    def read(self, key):
        self.reads.append(key)
        if key not in self.data:
            raise OSError(SENTINEL)
        return self.data[key]

    def smoke(self, argv):
        self.called.append(argv)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def check(self, case, fn, accepted, *, structure=False, before_read=False, invoked=False):
        case.assertIsNotNone(fn, "missing frozen reducer")
        out, err = io.StringIO(), io.StringIO()
        snapshot = deepcopy(self.ctx)
        with redirect_stdout(out), redirect_stderr(err):
            result = fn(self.ctx, self.read, self.smoke) if structure else fn(self.ctx, self.read)
        case.assertIs(result, accepted)
        case.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        case.assertEqual(self.ctx, snapshot)
        case.assertTrue(all(key in self.ctx["sha256"] for key in self.reads))
        if before_read:
            case.assertEqual(self.reads, [])
        if accepted:
            case.assertEqual(set(self.reads), set(self.ctx["sha256"]))
        expected = ("--smoke", OUTPUT + "/n1_rows.jsonl", "--smoke-kit",
                    self.ctx.get("kit_path"), "--production-root", ROOT)
        case.assertEqual(self.called, [expected] if invoked else [])


class OfflineFixture(unittest.TestCase):
    def test_scope_and_shape(self):
        ctx, docs = operational()
        self.assertEqual(sha(encode("schedule.json", schedule())), SCHEDULE)
        self.assertEqual(len(docs[RECEIPT]["steps"]), 44)
        self.assertEqual(len(docs[STAGES]), 88)
        self.assertEqual(len(docs[VOLUMES]), 15)
        self.assertEqual(len(docs[RECEIPT]["legs"]), 12)
        end_ns = Fraction(str(docs[RECEIPT]["ended"]["epoch_s"])) * NS
        self.assertTrue(end_ns < ctx["witness"]["close_at_ns"] < D * NS)
        self.assertTrue(ctx["armed_at"] < ctx["receipt_mtime"] < ctx["checked_at"])
        for key, raw in Probe(ctx, docs).data.items():
            rows = [json.loads(row) for row in raw.splitlines()] if key.endswith(".jsonl") else json.loads(raw)
            self.assertEqual(rows, docs[key])


class TerminalContract(unittest.TestCase):
    def setUp(self):
        self.clean = reducer("t17_terminal")
        self.assertIsNotNone(self.clean, "implement scripts.t17_terminal.clean")

    def test_complete(self):
        Probe(*operational()).check(self, self.clean, True)

    def test_integer_close_bracket_before_read(self):
        ctx, _ = operational()
        lo, hi = ctx["receipt_mtime"] * NS, ctx["checked_at"] * NS
        for ns in (lo, lo + 123_456_789, hi, lo - 1, hi + 1, float(lo), True, str(lo), -1, 0, 2**63):
            with self.subTest(ns=ns):
                c, files = operational()
                if ns == 2**63:
                    c["checked_at"] = ns // NS + 1
                c["witness"]["close_at_ns"] = ns
                valid = type(ns) is int and lo <= ns <= hi
                Probe(c, files).check(self, self.clean, valid, before_read=not valid)
        for both in (False, True):
            with self.subTest(both=both):
                c, files = operational()
                w = c["witness"]
                w["close_at"] = w["close_at_ns"] / NS
                if not both:
                    del w["close_at_ns"]
                Probe(c, files).check(self, self.clean, False, before_read=True)

    def test_close_orders_receipt_end_without_rounding(self):
        for delta in (-1, 0, 1):
            with self.subTest(delta=delta):
                c, files = operational()
                end = files[RECEIPT]["ended"]["epoch_s"]
                stop = int(Fraction(str(end)) * NS) + delta
                self.assertEqual(stop / NS, end)  # All three alias in float seconds.
                c["receipt_mtime"] = int(end)
                c["witness"]["close_at_ns"] = stop
                probe = Probe(c, files)
                probe.check(self, self.clean, delta >= 0)
                self.assertEqual(set(probe.reads), set(files))

    def test_witness_before_read(self):
        ctx, _ = operational()
        w = ctx["witness"]
        for key, original in w.items():
            value = 1 if original is True else None
            if key in ("wrapper_exit", "runner_exit", "ac_powermode", "frequency_word"):
                value = False
            if key in ("reservation_sha256", "release_sha256"):
                value = "9" * 64
            if key == "boot":
                value = "20202020-2020-4020-8020-202020202020"
            with self.subTest(key=key):
                c, files = operational()
                c["witness"][key] = value
                Probe(c, files).check(self, self.clean, False, before_read=True)
        for field, value in (("receipt_mtime", ctx["armed_at"]), ("receipt_mtime", ctx["checked_at"]),
                             ("pin", "a" * 40), ("kit_sha256", "b" * 64), ("armed_at", T0 + 601),
                             ("attempt", "T17-S0-a2"), ("schedule_sha256", "c" * 64)):
            with self.subTest(field=field):
                c, files = operational()
                c[field] = value
                Probe(c, files).check(self, self.clean, False, before_read=True)

    def mutations(self, edits):
        for address, replacement in edits:
            with self.subTest(address=address):
                c, files = operational()
                amend(files, address, replacement)
                # Reseal after mutation so a digest comparison alone cannot explain rejection.
                Probe(c, files).check(self, self.clean, False)

    def test_receipt_and_legs(self):
        r, a = (RECEIPT,), (RECEIPT, "legs", 0, "attempts", 0)
        self.mutations([
            (r + ("mock",), 0), (r + ("rc",), False), (r + ("rc",), 2),
            (r + ("brackets",), True), (r + ("e3_status",), "accepted"),
            (r + ("runner_kind",), "cadence-legs-v1"), (r + ("deadline",), D + 600.0),
            (r + ("deadline",), float("nan")), (r + ("work_reserve_s",), 0),
            (r + ("kit", "sha256"), "f" * 64), (r + ("kit", "frozen_commit"), "f" * 40),
            (r + ("roster", 1), "L001"), (r + ("span_result", "fault"), True),
            (r + ("span_result", "chain_exit_code"), 3), (r + ("legs_finished",), 11),
            (r + ("load_redos_used",), 1), (r + ("legs", 1, "leg_id"), "L001"),
            (r + ("legs", 0, "summary", "admitted"), False),
            (r + ("legs", 0, "summary", "seed"), 1), (r + ("started", "monotonic_ns"), True),
            (r + ("ended", "epoch_s"), float(D)), (r + ("ended", "monotonic_ns"), 0),
            (a + ("wall_s",), 530.0001), (a + ("wall_s",), 0.0),
            (a + ("attempt",), True), (a + ("output_dir",), "legs/L001/runtime.rejected1"),
            (a + ("redone",), True), (a + ("contaminated",), True), (a + ("leg_status",), "unavailable"),
            (a + ("ended_epoch_s",), T0 + 50.0),
            ((PLAN, "legs", 0, "arm"), "unknown"), ((PLAN, "redo_quota"), 1),
            ((PLAN, "deadline_epoch_s"), float(D)), ((PLAN, "blackout_clear"), False),
            ((PLAN, "leg_cap_s"), 531), ((PLAN, "time_model", "cooldown_cap_s"), 301),
        ])

    def test_stages_and_success_like_failures(self):
        _, files = operational()
        def step(name):
            return (RECEIPT, "steps", step_index(files, name))
        def result(name):
            return step(name) + ("result",)
        soak = step_index(files, "soak")
        self.mutations([
            (step("display") + ("rc",), 2), (result("display") + ("exit_code",), None),
            (step("soak") + ("ended", "epoch_s"), T0 + 1000.0),
            (result("dwell") + ("dwell_s",), 299), (result("read_power") + ("automatic",), 1),
            (result("restore"), dict(rc=0, action="foreign_marker_left")),
            (result("restore"), dict(rc=0, action="no_power_read")),
            (result("restore") + ("ok",), 1), (result("restore") + ("observed",), False),
            (result("restore") + ("argv", 5), "1"), (result("condition13") + ("paths",), 489),
            (result("frozen") + ("head",), "1" * 40), (result("soak") + ("path",), "bare"),
            (result("environment_preflight") + ("not_passed",), ["thermal_pressure"]),
            (result("environment_preflight") + ("admitted",), 1),
            (result("environment_preflight") + ("policy_sha256",), "1" * 64),
            (result("plan") + ("legs", 3), "L001"),
            (result("night_agents") + ("stdout",), "0 0 com.joulewise.night-foreign\n"),
            (result("ac_power") + ("stdout",), "Now drawing from 'Battery Power'\n"),
            ((STAGES, 2 * soak, "cap_s"), 1800.0), ((STAGES, 2 * soak, "rc"), 0),
            ((STAGES, 2 * soak + 1, "event"), "start"), ((STAGES, 2 * soak + 1, "rc"), False),
            ((STAGES, 2 * soak + 1, "started_epoch_s"), T0 + 1.0),
            ((STAGES, -1, "ended_epoch_s"), float(D)), ((STAGES, 1, "kind"), "leg"),
            ((RECEIPT, "steps", 3, "name"), "frozen"),
            ((RECEIPT, "steps", 3, "started", "monotonic_ns"), 0),
            ((RECEIPT, "steps", 3, "ended", "epoch_s"), float(D)),
            ((RECEIPT, "steps"), files[RECEIPT]["steps"][:-1]), ((STAGES,), files[STAGES][:-1]),
        ])

    def test_feeds(self):
        self.mutations([
            ((RECEIPT, "feeds", name, "stop", "proven_stopped"), False)
            for name in ("agents", "meter", "volumes")
        ] + [
            ((RECEIPT, "meter", key), value) for key, value in (
                ("polls", 0), ("polls", True), ("bad_polls", 1), ("usb_errors", False),
                ("present", 1), ("proven_stopped", False), ("elapsed_s", float("inf")))
        ] + [
            ((RECEIPT, "feeds", "meter", "stop", "group", "reaped"), False),
            ((RECEIPT, "feeds", "meter", "stop", "supervisor", "restarts"), 1),
            ((RECEIPT, "feeds", "meter", "files", -1, "sha256"), "9" * 64),
            ((RECEIPT, "feeds", "agents", "files", 0, "path"), "../censuses.jsonl"),
        ])

    def test_journals_and_preflight_with_matching_receipt_hash(self):
        for key, address, value in [
            (VOLUMES, (0, "point"), "soak"), (VOLUMES, (-1, "monotonic_ns"), 2),
            (VOLUMES, (1, "epoch_s"), T0 + 10.0), (VOLUMES, (3, "external"), ["unexpected"]),
            (VOLUMES, (4, "mounts", 0, "class"), "unmeasured"), (VOLUMES, (2, "reasons"), ["warn"]),
            (VOLUMES, (1, "verdict"), "REFUSE"), (VOLUMES, (), None),
            (AGENTS, (2, "exit_code"), 0), (AGENTS, (2, "refusal"), {"detail": SENTINEL}),
            (AGENTS, (2, "stdout"), SENTINEL), (AGENTS, (0, "monotonic_ns"), 10),
            (METER, (1, "group_absent"), False), (METER, (0, "pgid"), 7778),
            (ENV, ("override",), {"detail": SENTINEL}), (ENV, ("evaluation", "eligible"), 1),
            (ENV, ("snapshot", "display_power_state"), "awake"), (ENV, ("enforced",), False),
        ]:
            with self.subTest(key=key, address=address):
                c, files = operational()
                if address:
                    amend(files[key], address, value)
                else:
                    files[key].pop()
                digest = sha(encode(key, files[key]))
                if key == ENV:
                    row = files[RECEIPT]["steps"][step_index(files, "environment_preflight")]
                    row["result"]["sha256"] = digest
                else:
                    name = {VOLUMES: "volumes", AGENTS: "agents", METER: "meter"}[key]
                    files[RECEIPT]["feeds"][name]["files"][0]["sha256"] = digest
                Probe(c, files).check(self, self.clean, False)

    def test_bad_bytes_and_custody(self):
        for key in operational()[1]:
            with self.subTest(key=key):
                p = Probe(*operational())
                p.data[key] += b" "
                p.check(self, self.clean, False)
        for mode in ("missing", "duplicate", "invalid_utf8", "unknown_error"):
            with self.subTest(mode=mode):
                c, files = operational()
                if mode == "duplicate":
                    files[RECEIPT] = b'{"rc":0,' + encode(RECEIPT, files[RECEIPT])[1:]
                elif mode == "invalid_utf8":
                    files[RECEIPT] = b"\xff"
                elif mode == "unknown_error":
                    files[RECEIPT]["error"] = SENTINEL
                p = Probe(c, files)
                if mode == "missing":
                    del p.data[RECEIPT]
                p.check(self, self.clean, False)


if __name__ == "__main__":
    unittest.main()
