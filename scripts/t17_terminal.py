"""T17 S0 operational evidence reducer. No host, launch or recovery authority.

The trusted caller authenticates the release, independent witness and stable
files. Never build a context by trusting flags from the measured process.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import hashlib
import json
import math
import random
import re

from scripts import t17_identity as identity
from scripts.t17_identity import absolute, digest


PIN = "f5cc50b711504dab290e6336ba6ef36654a10c86"
SAMPLER = "60552886b843f3b4483a4f859b06a2a1a4e904d112ea0113d1db10beac116116"
KIT = "54c351620f8148c860550d5cbb6e702ca749ef69d9a6e8ef25ad2d38ad4a0bd1"
SCHEDULE = "39feed208fecee6aa34604bb03bce2df8b5cf8786210f2aa9d49b0d73a365b49"
POLICY = "ba0f7b7f1538fe87f6281362efbba4b05f7dff74b4bfd78e84c98b9e8859bc60"
SEED = "n1-edge-v1/2026-12-04"
CAMPAIGN = "n1-edge-smoke"
ATTEMPT = "T17-S0-a1"
ROOT_NAME = "t17-edge-exploratory-v1"
LEGS = tuple(f"L{i:03d}" for i in range(1, 13))
RECEIPT = "runner_receipt.json"
PLAN = "span_plan.json"
STAGES = "chain-stages.jsonl"
ENV = "n1-environment-preflight.json"
AGENTS = "censuses.jsonl"
VOLUMES = "volume_censuses.jsonl"
METER = "meter_supervision.jsonl"
STREAM = "hazards/meter/stream-001.jsonl"
PSEUDO = {"devfs", "autofs", "nullfs", "fdesc"}
METER_FILES = ("meter.stdout.log", "meter.stderr.log", STREAM)
FILES = (RECEIPT, PLAN, STAGES, ENV, AGENTS, VOLUMES, METER)
BINDINGS = ("attempt", "boot", "release_sha256", "reservation_sha256")
COMMON = (*BINDINGS, "t0", "armed_at", "receipt_mtime", "checked_at", "output",
          "pin", "kit_sha256", "schedule_sha256", "sha256")
# This packet's entire eligibility interval is in Pacific standard time.
PST = timezone(timedelta(hours=-8))
NS = 10**9
FIRST = datetime(2026, 12, 17, tzinfo=PST).timestamp()
EXPIRES = datetime(2026, 12, 24, 11, tzinfo=PST).timestamp()


def require(condition):
    if not condition:
        raise ValueError


def keys(value, names):
    require(type(value) is dict and value.keys() == set(names))


def exact(actual, expected):
    """JSON equality with no Python numeric or truth-value coercion."""
    require(type(actual) is type(expected))
    if type(expected) is dict:
        keys(actual, expected)
        for key, value in expected.items():
            exact(actual[key], value)
    elif type(expected) in (list, tuple):
        for left, right in zip(actual, expected, strict=True):
            exact(left, right)
    else:
        require(actual == expected)


def integer(value):
    require(type(value) is int and value >= 0)
    return value


def real(value):
    require(type(value) is float and math.isfinite(value))
    return value


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def _valid_tree(value):
    """Reject non-JSON context objects, invalid Unicode and overflowed exponents."""
    if type(value) is dict:
        for key, child in value.items():
            require(type(key) is str)
            key.encode("utf-8")
            _valid_tree(child)
    elif type(value) is list:
        for child in value:
            _valid_tree(child)
    elif type(value) is str:
        value.encode("utf-8")
    elif type(value) is float:
        real(value)
    else:
        require(value is None or type(value) in (bool, int))


def _object(text):
    value = json.loads(text, object_pairs_hook=_unique)
    require(type(value) is dict)
    _valid_tree(value)
    return value


def records(ctx, read, names):
    # Authenticate the entire bounded inventory before parsing any record.
    initial = deepcopy(ctx)
    sealed = {}
    for name in names:
        raw = read(name)
        require(type(raw) is bytes and _sha(raw) == initial["sha256"][name])
        sealed[name] = raw
    exact(ctx, initial)
    docs = {}
    for name, raw in sealed.items():
        text = raw.decode("utf-8")
        if name.endswith(".jsonl"):
            require(text.endswith("\n") and "\r" not in text)
            docs[name] = [_object(line) for line in text[:-1].split("\n")]
        else:
            docs[name] = _object(text)
    return docs


def _legal_plan(epoch):
    # Pinned 02:00 batch minus 600 s quiet lead and 10,970 s span.
    # No launch in the 55 minutes before the 11:45 soak blackout.
    second = (epoch - FIRST) % 86400
    return (2 * 3600 + 35 * 60 <= second <= 10 * 3600 + 50 * 60
            or 13 * 3600 + 15 * 60 <= second <= 86400 + 110 * 60 - 10970)


def context(ctx, extra, names):
    _valid_tree(ctx)
    keys(ctx, (*COMMON, *extra))
    keys(ctx["sha256"], names)
    for value in ctx["sha256"].values():
        digest(value)
    require(ctx["attempt"] == ATTEMPT and ctx["pin"] == PIN
            and ctx["kit_sha256"] == KIT and ctx["schedule_sha256"] == SCHEDULE)
    identity.canonical_uuid(ctx["boot"])
    identity.binding_digests(ctx["release_sha256"], ctx["reservation_sha256"])
    out = absolute(ctx["output"])
    require(out.name == ATTEMPT and out.parent.name == ROOT_NAME)
    t0, arm, mtime, checked = (integer(ctx[k]) for k in ("t0", "armed_at", "receipt_mtime", "checked_at"))
    require(FIRST <= t0 <= arm < EXPIRES and arm - t0 <= 600 and arm < mtime < checked)
    require(_legal_plan(t0) and _legal_plan(arm + 600))


def schedule():
    """Reproduce the public S0 shuffle and verify its registered byte digest."""
    rows = []
    for block, (model, workload) in enumerate((("qwen3-1p7b", "P2048"), ("qwen3-8b", "D42"))):
        phases = (0.0, 0.25, 0.5, 0.75)[block::2]
        draws = [(a, p) for a in ("native", "sync0", "sync1000") for p in phases]
        random.Random(int(_sha(f"{SEED}/S0/{block}".encode())[:16], 16)).shuffle(draws)
        for arm, phase in draws:
            seed = int(_sha(f"n1-edge-v1/{SEED}/0/{block}/0/{arm}/{phase}".encode())[:15], 16)
            rows.append(dict(schema="joulewise.cadence_leg_spec.n1.v1", campaign_id=CAMPAIGN,
                             leg_id=LEGS[len(rows)], model=model, workload=workload, arm=arm,
                             seed=seed, phase_cmd=phase, gap_ms=1000 if arm == "sync1000" else 0,
                             block=block + 1, round=1, start_band="q0"))
    doc = dict(schema="joulewise.n1_edge_schedule.v1", master_seed=SEED, span=0, legs=rows)
    require(_sha((json.dumps(doc, sort_keys=True, indent=2) + "\n").encode()) == SCHEDULE)
    return rows


def _witness(ctx):
    w = ctx["witness"]
    exact(ctx["sampler_sha256"], SAMPLER)
    bound = {key: ctx[key] for key in BINDINGS}
    close = integer(w["close_at_ns"])
    require(0 < close < 2**63)
    require(ctx["receipt_mtime"] * NS <= close <= ctx["checked_at"] * NS)
    hashes = w["feed_digests"]
    keys(hashes, METER_FILES)
    for value in hashes.values():
        digest(value)
    argv = w["meter_argv"]
    python, _, script, _, _ = argv
    require(absolute(python).name == "python")
    require(absolute(script).parts[-2:] == ("scripts", "km003c_monitor.py"))
    exact(w, dict(bound, sampler_sha256=SAMPLER, close_at_ns=close, model="Mac15,9", product="26.7.4", build="25G429",
                  wrapper_exit=0, runner_exit=0, ac_powermode=0, frequency_word=0,
                  service_gone=True, fence_gone=True, spotlight_restored=True, groups_empty=True,
                  no_power_debt=True, boot_stable=True, clocks_ok=True, handoff_ok=True,
                  full_process_exclusion=True, off_policy=True, soak_verified=True, feed_digests=hashes,
                  meter_argv=[python, "-B", script, "--out", ctx["output"] + "/" + STREAM]))


def _plan(start, specs):
    return dict(schema="joulewise.cadence_span_plan.v1", runner_kind="n1-edge-v1",
                campaign_id=CAMPAIGN, t0_epoch_s=start, deadline_epoch_s=start + 9510,
                worst_case_s=9510, expected_s=5550, soak_s=1950, fixed_overhead_s=1200,
                leg_cap_s=530, redo_quota=0, blackout_clear=True, batch_windows=["02:00-02:35"],
                time_model=dict(request_budget_s=200, cooldown_cap_s=300),
                legs=[dict(spec, budget_s=200) for spec in specs])


def _stamp(value):
    keys(value, ("epoch_s", "monotonic_ns"))
    return real(value["epoch_s"]), integer(value["monotonic_ns"])


def _stages():
    for name in ("deadline", "frozen", "night_agents", "ac_power", "condition13", "start-agents",
                 "start-meter", "start-volumes", "read_power", "display", "dwell",
                 "environment_preflight", "plan", "before-soak-volumes"):
        yield name, "host", None
    yield "soak", "soak", 1950.0
    for leg in LEGS:
        yield f"before-{leg}-volumes", "host", None
        yield f"{leg}.a1", "leg", 530
    for name in ("restore", "stop-volumes", "stop-meter", "stop-agents", "close-volumes"):
        yield name, "close", None


def _steps(receipt, journal):
    previous, tick = _stamp(receipt["started"])
    indexed = {}
    if journal is not None:
        require(len(journal) == 88)
    require(type(receipt["steps"]) is list)
    for i, ((name, kind, cap), step) in enumerate(zip(_stages(), receipt["steps"], strict=True)):
        keys(step, ("name", "started", "ended", "rc", "result"))
        require(step["name"] == name and type(step["result"]) is dict)
        exact(step["rc"], 0)
        start, before = _stamp(step["started"])
        end, after = _stamp(step["ended"])
        require(previous <= start <= end and tick <= before <= after)
        if kind != "close":
            require(end <= receipt["deadline"] - 370)
        if cap:
            require(start + cap <= receipt["deadline"] - 370)
        if journal is not None:
            begin, finish = journal[2 * i:2 * i + 2]
            opened = real(begin["started_epoch_s"])
            closed = real(finish["ended_epoch_s"])
            require(start <= opened <= end <= closed)
            shared = dict(stage_id=name, kind=kind, cap_s=cap, started_epoch_s=opened)
            exact(begin, dict(shared, event="start", ended_epoch_s=None, rc=None))
            exact(finish, dict(shared, event="end", ended_epoch_s=closed, rc=0))
            previous = closed
        else:
            previous = end
        tick = after
        indexed[name] = step
    last, final_tick = _stamp(receipt["ended"])
    require(previous <= last and tick <= final_tick)
    return indexed


def _legs(receipt, specs, steps, journal):
    require(type(receipt["legs"]) is list)
    for i, (leg, spec) in enumerate(zip(receipt["legs"], specs, strict=True)):
        name = spec["leg_id"]
        step = steps[name + ".a1"]
        exact(step["result"], {"leg_status": "complete"})
        attempt, = leg["attempts"]
        start = real(attempt["started_epoch_s"])
        end = real(attempt["ended_epoch_s"])
        finish = real(leg["summary"]["ended_epoch_s"])
        preceding = steps[f"before-{name}-volumes"]["ended"]["epoch_s"]
        following = "restore" if i == 11 else f"before-{LEGS[i+1]}-volumes"
        require(preceding <= start <= step["started"]["epoch_s"] <= step["ended"]["epoch_s"]
                <= end <= finish <= steps[following]["started"]["epoch_s"])
        if journal is not None:
            # After the volume stage journal is closed and before the leg stage opens.
            index = 2 * (16 + 2 * i)
            require(journal[index - 1]["ended_epoch_s"] <= start)
            require(journal[index + 1]["ended_epoch_s"] <= end)
        require(0 < end - start <= 530)
        require(0 < step["ended"]["monotonic_ns"] - step["started"]["monotonic_ns"] <= 530 * 10**9)
        expected = dict(attempt=1, started_epoch_s=start, ended_epoch_s=end, wall_s=end - start,
                        os_batch_wait_s=0.0, contaminated=False, redo_reason=None, redone=False,
                        os_load=dict(seconds=None, max_busy_cores=None, max_gap_s=None),
                        leg_status="complete", output_dir=f"legs/{name}/runtime")
        summary = dict(leg_id=name, seed=spec["seed"], start_band="q0", band_reached=False,
                       g0_s=None, g0_outcome=None, wall_s=end - start, budget_s=200, attempts=1,
                       contaminated_redos=0, redo_reasons=[], os_level_max=None, pm_nominal=None,
                       started_epoch_s=start, ended_epoch_s=finish, admitted=True)
        exact(leg, dict(leg_id=name, attempts=[expected], summary=summary, budget_s=200))


def receipt_steps(ctx, receipt, specs, journal=None):
    """Recheck the shared receipt and per-leg slot evidence in either phase."""
    start, _ = _stamp(receipt["started"])
    end, _ = _stamp(receipt["ended"])
    deadline = float(ctx["t0"] + 10970)
    require(ctx["armed_at"] <= start < EXPIRES and _legal_plan(start))
    require(start <= end < ctx["receipt_mtime"] + 1 and end < deadline - 190)
    fixed = dict(schema="joulewise.cadence_span_receipt.v1", runner_kind="n1-edge-v1", mock=False,
                 deadline=deadline, work_reserve_s=370, rc=0, roster=list(LEGS),
                 kit=dict(campaign_id=CAMPAIGN, sha256=KIT, frozen_commit=PIN), brackets=False,
                 e3_status="not_estimable", legs_finished=12, legs_planned=12, load_redos_used=0,
                 batch_windows=["02:00-02:35"], soak_reference=ctx["output"] + "/soak/soak_reference.json",
                 span_result=dict(chain_exit_code=0, chain_outcome="COMPLETE", fault=False,
                                  outcome="MEASURED_OK", verdict="12/12 legs run"))
    keys(receipt, (*fixed, "started", "ended", "steps", "legs", "feeds", "meter"))
    exact({k: receipt[k] for k in fixed}, fixed)
    steps = _steps(receipt, journal)
    _legs(receipt, specs, steps, journal)
    _host(receipt, steps, _plan(start, specs))
    _feed_receipts(receipt, steps)
    meter = receipt["meter"]
    polls, elapsed = integer(meter["polls"]), real(meter["elapsed_s"])
    require(polls > 0 and 0 < elapsed <= end - start)
    exact(meter, dict(present=True, proven_stopped=True, polls=polls,
                      elapsed_s=elapsed, bad_polls=0, usb_errors=0))
    return steps


def _canonical(value, *, ascii_only=False):
    return _sha(json.dumps(value, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=ascii_only, allow_nan=False).encode("utf-8"))


def _within(step, epoch, tick=None):
    require(step["started"]["epoch_s"] <= epoch <= step["ended"]["epoch_s"])
    if tick is not None:
        require(step["started"]["monotonic_ns"] <= tick <= step["ended"]["monotonic_ns"])


def _display(display, errors):
    keys(display, ("status probe reason active_displays built_in_display_count external_display_count "
                   "asleep_evidence_count asleep_display_count framebuffer_pipes_total "
                   "framebuffer_pipes_external_capable").split())
    require(display["status"] == "ok" and display["probe"] == "system_profiler_spdisplays"
            and display["reason"] is None)
    active = integer(display["active_displays"])
    built_in = integer(display["built_in_display_count"])
    require(active > 0 and active == built_in + integer(display["external_display_count"]))
    # A systemstate without Graphics need not have explicit asleep flags.
    require(integer(display["asleep_display_count"]) <= integer(display["asleep_evidence_count"]) <= active)
    total, external = display["framebuffer_pipes_total"], display["framebuffer_pipes_external_capable"]
    if "ioreg_framebuffer_pipes" in errors:
        require(total is external is None)
    else:
        require(integer(total) > 0 and integer(external) <= total)


def _capture(value, banned="", *, stripped=True, line=False, empty=True):
    """A string in the range of one pinned parser group or line."""
    require(type(value) is str and not set(banned) & set(value))
    require(not stripped or value == value.strip())
    require(not line or len(value.splitlines()) <= 1)
    require(empty or value != "")


def _unsigned(value):
    """A finite float without a minus sign. No expression of the pin gives -0.0."""
    require(math.copysign(1.0, real(value)) > 0)
    return value


def _nanoseconds(value):
    """Whether one HIDIdleTime count divided by 1_000_000_000.0 is this float."""
    # The quotient never falls as the count rises, up to the largest float.
    low, high = 0, int(math.nextafter(math.inf, 0.0))
    while low < high:
        middle = (low + high) // 2
        if middle / 1_000_000_000.0 < value:
            low = middle + 1
        else:
            high = middle
    return low / 1_000_000_000.0 == value


def _memsize(free_bytes, percent):
    """Whether one positive 64-bit hw.memsize reproduces the pin's fallback share."""
    # (free_pages * page_size / memsize) * 100.0 never rises with memsize.
    low, high = 1, 2**64 - 1
    while low < high:
        middle = (low + high) // 2
        if (free_bytes / middle) * 100.0 > percent:
            low = middle + 1
        else:
            high = middle
    return (free_bytes / low) * 100.0 == percent


def _memory(snapshot, errors):
    mem = snapshot["memory"]
    counts = ("page_size_bytes", "pages_free", "pageins", "pageouts", "pages_occupied_by_compressor",
              "pages_stored_in_compressor", "compressor_bytes")
    keys(mem, ("swap_usage", *counts))
    swap = mem["swap_usage"]
    if "sysctl_vm_swapusage" in errors:
        require(swap is None)
    else:
        keys(swap, ("total", "used", "free"))
        # Three ([^ ]+) groups. Only the last is stripped.
        _capture(swap["total"], " ", stripped=False, empty=False)
        _capture(swap["used"], " ", stripped=False, empty=False)
        _capture(swap["free"], " ")
    # After memory_pressure fails, the pin needs both vm_stat and hw.memsize
    # to parse any counters or supply the fallback percentage.
    fallback = "memory_pressure" in errors
    if "sysctl_hw_memsize" in errors:
        require(fallback and errors.get("vm_stat") != "parse")
    missing = "vm_stat" in errors or "sysctl_hw_memsize" in errors
    if missing:
        require(all(mem[k] is None for k in counts))
    else:
        size = integer(mem["page_size_bytes"])
        require(size > 0)
        for k in counts:
            if mem[k] is not None:
                integer(mem[k])
        pages = mem["pages_occupied_by_compressor"]
        exact(mem["compressor_bytes"], None if pages is None else size * pages)
        require(not fallback or mem["pages_free"] is not None)
    free = snapshot["memory_free_percent"]
    require((free is None) == (fallback and missing))
    if free is not None:
        # memory_pressure prints an unsigned decimal. The fallback divides the
        # free bytes by the one integer that hw.memsize returned. Neither can
        # give a negative zero. Direct page counters stay an independent probe.
        require(math.copysign(1.0, real(free)) > 0 and free <= 100)
        # Free bytes above every 64-bit memory size are a share over 100 that
        # the quotient can round to exactly 100.
        require(not fallback or (mem["pages_free"] * size < 2**64
                                 and _memsize(mem["pages_free"] * size, free)))
        _unsigned(snapshot["memory_pressure_percent"])
    exact(snapshot["memory_pressure_percent"], None if free is None else 100.0 - free)


def _host_diagnostics(s, errors, step):
    require(s["thermal_probe_reason"] is None)
    # Two stripped groups and one stripped line. Each may be empty.
    for name, rule in (("battery_state", dict(banned=";")),
                       ("screensaver_module", dict(banned=";\n\"'")),
                       ("product_name", dict(line=True))):
        if s[name] is not None:
            _capture(s[name], **rule)
    if s["battery_percent"] is not None:
        require(integer(s["battery_percent"]) <= 100)
    else:
        require(s["battery_state"] is None)
    prevented = s["display_sleep_prevented"]
    require(prevented is None or ("pmset_assertions" not in errors and type(prevented) is bool))
    power = s["power"]
    if power["adapter_watts"] is not None:
        integer(power["adapter_watts"])
    if power["adapter_description"] is not None:
        # "([^"]+)", not stripped.
        _capture(power["adapter_description"], '"', stripped=False, empty=False)
    for name in ("is_charging", "fully_charged"):
        require(power[name] is None or type(power[name]) is bool)
    delay, idle = integer(s["screensaver_delay_s"]), s["hid_idle_s"]
    require((idle is None) == ("ioreg_hid_idle" in errors))
    if idle is not None:
        require(_nanoseconds(_unsigned(idle)))
    require(delay == 0 or (idle is not None and idle < float(delay)))

    boot, uptime = s["boot_time_s"], s["uptime_s"]
    if boot is not None:
        integer(boot)
    if "sysctl_kern_boottime" in errors:
        # Once the boot second is assigned, only an integer beyond the float
        # range can fail the pin's subtraction and leave uptime unset.
        require(uptime is None and (boot is None or (
            errors["sysctl_kern_boottime"] == "parse" and _beyond_float(boot))))
    else:
        # max(0.0, time.time() - boot_time_s), read between the step's stamps.
        require(boot is not None)
        low, high = (max(0.0, step[edge]["epoch_s"] - boot) for edge in ("started", "ended"))
        require(low <= _unsigned(uptime) <= high)

    # These parsers can fail after assigning a prefix of their observations.
    if "sysctl_host" in errors:
        require(errors["sysctl_host"] == "parse" and s["logical_cpu_count"] is s["cpu_brand"] is None)
    else:
        require(integer(s["logical_cpu_count"]) > 0)
        _capture(s["cpu_brand"], line=True, empty=False)
    loads = [s[k] for k in ("load_average_1m", "load_average_5m", "load_average_15m")]
    n = sum(v is not None for v in loads)
    require(all(_unsigned(v) >= 0 for v in loads[:n]) and all(v is None for v in loads[n:]))
    require((n < 3) == ("uptime" in errors))
    if 0 < n < 3:
        require(errors["uptime"] == "parse")


def _beyond_float(value):
    try:
        float(value)
    except OverflowError:
        return True
    return False


def _diagnostics(s, step):
    """Validate the pinned collector's successful projection, including optional failures."""
    errors = s["errors"]
    # Each gated field has one writer. Its probe error cannot coexist with a pass.
    possible = {"pmset_assertions", "memory_pressure", "vm_stat", "sysctl_hw_memsize",
                "sysctl_vm_swapusage", "ioreg_hid_idle", "ioreg_framebuffer_pipes",
                "sysctl_kern_boottime", "pgrep_timed", "uptime", "sysctl_host"}
    require(type(errors) is dict and errors.keys() <= possible)
    for name, reason in errors.items():
        require(re.fullmatch(r"not_found|timeout|failed|parse|returncode_-?[1-9][0-9]*", reason))
        if name in ("pmset_assertions", "sysctl_hw_memsize", "pgrep_timed"):
            require(reason != "parse")
    _display(s["display"], errors)
    _memory(s, errors)
    _host_diagnostics(s, errors, step)
    clock, error = s["clock_sync"], errors.get("pgrep_timed")
    running = clock["timed_running"]
    require(type(running) is bool and (error is None or (not running and error != "returncode_1")))
    exact(clock, dict(status="limited_without_admin", timed_running=running, timed_probe_error=error))
    packages = s["python_packages"]
    keys(packages, ("mlx", "mlx-lm", "transformers"))
    for item in packages.values():
        if item["present"] is True:
            keys(item, ("present", "version"))
            require(type(item["version"]) is str)
        elif "error" in item:
            require(type(item["error"]) is str and ": " in item["error"])
            exact(item, dict(present=False, version=None, error=item["error"]))
        else:
            exact(item, dict(present=False, version=None))


def _environment(doc, step, sealed):
    # The preflight file escapes non-ASCII, but its two inner hashes do not.
    require(_canonical(doc, ascii_only=True) == sealed)
    captured = doc["captured_at"]
    recorded = datetime.fromisoformat(captured)
    require(captured.endswith("Z") and recorded.isoformat().replace("+00:00", "Z") == captured)
    _within(step, recorded.timestamp())
    snapshot = doc["snapshot"]
    keys(snapshot, ("power_source battery_percent battery_state low_power_mode display_sleep_prevented "
                    "display_power_state screensaver_engaged screensaver_module screensaver_delay_s "
                    "hid_idle_s thermal_pressure thermal_probe_reason memory_free_percent "
                    "memory_pressure_percent memory display power uptime_s boot_time_s clock_sync "
                    "python_packages load_average_1m load_average_5m load_average_15m product_name "
                    "product_version build_version hw_model logical_cpu_count cpu_brand errors").split())
    power = snapshot["power"]
    keys(power, ("external_connected", "adapter_watts", "adapter_description", "is_charging", "fully_charged"))
    _diagnostics(snapshot, step)
    expected = (
        ("power_source_not_ac", "power_source", "AC Power"),
        ("external_power_not_connected", "power.external_connected", True),
        ("low_power_mode_enabled", "low_power_mode", False),
        ("display_not_all_asleep", "display_power_state", "all_asleep"),
        ("screensaver_engaged", "screensaver_engaged", False),
        ("thermal_not_nominal", "thermal_pressure", "nominal"),
    )
    findings = []
    for code, field, required in expected:
        value = power["external_connected"] if field == "power.external_connected" else snapshot[field]
        exact(value, required)
        findings.append(dict(code=code, field=field, status="pass", actual=value,
                             required=required, critical=True))
    require(snapshot["build_version"] == "25G429" and snapshot["product_version"] == "26.7.4"
            and snapshot["hw_model"] == "Mac15,9")
    sd, fd = _canonical(snapshot), _canonical(findings)
    loads = {name: snapshot[name] for name in ("load_average_1m", "load_average_5m", "load_average_15m")}
    evaluation = dict(schema_version="joulewise.environment_evaluation.v1", eligible=True,
                      snapshot_sha256=sd, findings_sha256=fd, findings=findings,
                      load_average_evidence=dict(loads, admission_gate=False))
    exact(doc, dict(schema_version="joulewise.campaign_environment_preflight.v1",
                    captured_at=captured, policy_sha256=POLICY, snapshot=snapshot, evaluation=evaluation,
                    initial_snapshot_sha256=sd, initial_findings_sha256=fd, override=None,
                    admitted=True, enforced=True, arm_quiet_mode=dict(requested=False,
                    countdown_s=None, command=None, command_returncode=None, verified_by_reprobe=False)))
    exact(step["result"], dict(rc=0, admitted=True, path=ENV, sha256=sealed, policy_sha256=POLICY,
                               snapshot_sha256=sd, not_passed=[]))


def _host(receipt, steps, plan):
    result = {name: step["result"] for name, step in steps.items()}
    remaining = real(result["deadline"]["remaining_s"])
    require(remaining > 0)
    _within(steps["deadline"], receipt["deadline"] - 370 - remaining)
    exact(result["deadline"], dict(rc=0, remaining_s=remaining))
    for name in ("frozen", "condition13"):
        exact(result[name], dict(rc=0, head=PIN, paths=490))
    listing = result["night_agents"]["stdout"]
    require(type(listing) is str and listing.strip() and
            not re.search(r"(?:^|\s)com\.joulewise\.night\S*", listing))
    exact(result["night_agents"], dict(rc=0, stdout=listing))
    power = result["ac_power"]["stdout"]
    require("Now drawing from 'AC Power'" in power.splitlines())
    exact(result["ac_power"], dict(rc=0, stdout=power))
    exact(result["read_power"], dict(rc=0, automatic=True, ac_powermode=0))
    display = real(result["display"]["epoch_s"])
    _within(steps["display"], display)
    exact(result["display"], dict(rc=0, exit_code=0, stderr="", epoch_s=display,
                                  argv=["/usr/bin/pmset", "displaysleepnow"]))
    exact(result["dwell"], dict(rc=0, dwell_s=300))
    dwell = steps["dwell"]
    require(dwell["ended"]["epoch_s"] - dwell["started"]["epoch_s"] >= 300)
    require(dwell["ended"]["monotonic_ns"] - dwell["started"]["monotonic_ns"] >= 300 * 10**9)
    require(steps["plan"]["started"]["epoch_s"] + 8310 <= receipt["deadline"] - 370)
    exact(result["plan"], dict(rc=0, deadline_epoch_s=plan["deadline_epoch_s"],
                               worst_case_s=9510, expected_s=5550, legs=list(LEGS)))
    exact(result["soak"], dict(rc=0, path=receipt["soak_reference"]))
    soak = steps["soak"]
    require(soak["ended"]["epoch_s"] - soak["started"]["epoch_s"] >= 1800)
    require(soak["ended"]["monotonic_ns"] - soak["started"]["monotonic_ns"] >= 1800 * 10**9)
    second = (soak["started"]["epoch_s"] - FIRST) % 86400
    require(second + 1950 <= 11 * 3600 + 45 * 60 or second >= 13 * 3600 + 15 * 60)
    exact(result["restore"], dict(rc=0, argv=["sudo", "-n", "/usr/bin/pmset", "-c", "powermode", "0"],
                                  exit_code=0, stderr="", observed=0, ok=True,
                                  marker=None, marker_removed=False))


def _mounts(mounts, *, excluded=(), target=None):
    """Check the same four-column projection at endpoints and in the frozen feed."""
    require(type(mounts) is list)
    seen = set()
    for row in mounts:
        keys(row, ("device", "mount_point", "fs_type", "class"))
        device, point, fs = (row[k] for k in ("device", "mount_point", "fs_type"))
        for text in (device, fs):
            require(type(text) is str and text.isprintable() and text.strip() == text and text)
        if point != "/":
            absolute(point)
        folded = identity.fold_path(point)
        require(folded not in seen)
        if target is not None:
            require(not folded.is_relative_to(target))
        seen.add(folded)
        require(fs == fs.lower() and fs not in {"smbfs", "afpfs", "webdav", "cifs", "disk image"})
        require(not fs.startswith("nfs") and "fuse" not in fs)
        if fs in PSEUDO:
            require(row["class"] == "pseudo" and point != "/")
            require(not device.startswith(("/dev/disk", "/dev/rdisk", "//")) and ":/" not in device)
            require((device == "devfs") == (fs == "devfs"))
        else:
            disk = re.fullmatch(r"/dev/disk([0-9]+)(?:s[0-9]+)*", device)
            require(row["class"] == "internal" and disk and int(disk[1]) not in excluded)
    require(identity.fold_path("/") in seen)


def _volumes(rows, steps):
    names = ("start-volumes", "before-soak-volumes",
             *(f"before-{leg}-volumes" for leg in LEGS), "close-volumes")
    for name, row in zip(names, rows, strict=True):
        _within(steps[name], real(row["epoch_s"]), integer(row["monotonic_ns"]))
        exact(steps[name]["result"], {"rc": 0})
        mounts = row["mounts"]
        _mounts(mounts)
        exact(row, dict(epoch_s=row["epoch_s"], monotonic_ns=row["monotonic_ns"], point="r1-smoke",
                        verdict="PASS", reasons=[], external=[], mounts=mounts))


def _agents(rows, steps):
    start = steps["start-agents"]
    stop = steps["stop-agents"]
    ticks = []
    for row in rows:
        tick = integer(row["monotonic_ns"])
        require(not ticks or tick - ticks[-1] >= 30 * 10**9)
        ticks.append(tick)
        out, err = row["stdout"], row["stderr"]
        require(type(out) is str and not out.strip() and type(err) is str)
        # The pinned identity filter can annotate a no-match by listing ignored PIDs.
        require(not err or re.fullmatch(
            r"pgrep exit 0; agent census: [1-9][0-9]* listed process\(es\) ignored by executable "
            r"identity or own tree: pid [1-9][0-9]* .+ executable=.+", err))
        exact(row, dict(argv=["/usr/bin/pgrep", "-a", "-lf", "[c]odex|[c]laude"],
                        exit_code=1, stdout=out, stderr=err, refusal=None, monotonic_ns=tick))
    require(start["started"]["monotonic_ns"] <= ticks[0] <= start["ended"]["monotonic_ns"])
    require(ticks[-1] <= stop["started"]["monotonic_ns"])
    # After the start observation the pin polls only inside these waits and
    # children. Its 30 s delay after a probe gives no maximum interval.
    windows = [(steps[name]["started"]["monotonic_ns"], steps[name]["ended"]["monotonic_ns"])
               for name in ("dwell", "soak", *(leg + ".a1" for leg in LEGS))]
    require(all(any(lo <= t <= hi for lo, hi in windows) for t in ticks[1:]))
    for lo, hi in windows:
        if hi - lo > 30 * 10**9:
            require(any(lo <= t <= hi for t in ticks[1:]))


def _meter_birth(text, first, last):
    # ps lstart is normalized to C locale, UTC and whole seconds by the pin.
    weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    weekday, month, day, clock, year = text.split(" ")
    hour, minute, second = map(int, clock.split(":"))
    stamp = datetime(int(year), months.index(month) + 1, int(day), hour, minute, second,
                     tzinfo=timezone.utc)
    require(weekday == weekdays[stamp.weekday()])
    require(int(first) <= stamp.timestamp() <= int(last))


def _meter_stop(rows, steps, argv):
    schema = "joulewise.b5_monitor_supervision.v1"
    first, last = rows
    requested = last["requested"]
    stamps = (first["at"], requested, last["at"])
    for stamp, name in zip(stamps, ("start-meter", "stop-meter", "stop-meter"), strict=True):
        keys(stamp, ("wall_s", "monotonic_ns", "monotonic_raw_ns"))
        _within(steps[name], real(stamp["wall_s"]), integer(stamp["monotonic_ns"]))
        integer(stamp["monotonic_raw_ns"])
    for key in stamps[0]:
        require(stamps[0][key] < stamps[1][key] <= stamps[2][key])
    pid = integer(first["pid"])
    require(pid > 1)
    birth = first["start_time"]
    require(re.fullmatch(r"[A-Z][a-z]{2} [A-Z][a-z]{2} [0-9]{1,2} [0-9]{2}:[0-9]{2}:[0-9]{2} [0-9]{4}", birth))
    _meter_birth(birth, steps["start-meter"]["started"]["epoch_s"], first["at"]["wall_s"])
    exact(first, dict(schema=schema, event="start", at=first["at"], pid=pid, pgid=pid,
                      start_time=birth, argv=argv))
    stop = dict(requested=requested, was_running=True, returncode=0, group_absent=True,
                group_census=[], proven_stopped=True)
    exact(last, dict(stop, schema=schema, event="stop", at=last["at"]))
    supervisor = dict(schema=schema, argv=argv, starts=1, restarts=0, start_failures=0,
                      exits=[], gaps=[], stop=stop, journal=METER, errors=[], crash_loop=False)
    return dict(rc=0, proven_stopped=True, supervisor=supervisor, group=dict(group_census=[], reaped=True))


def _feed_receipts(receipt, steps):
    # Check the sealed receipt even in the structural phase, which has no
    # access to the full operational journals or the independent witness.
    feeds = receipt["feeds"]
    paths = {"meter": (METER, *METER_FILES), "agents": (AGENTS,), "volumes": (VOLUMES,)}
    keys(feeds, paths)
    for name, names in paths.items():
        feed = feeds[name]
        keys(feed, ("files", "stop"))
        require(type(feed["files"]) is list)
        for entry, path in zip(feed["files"], names, strict=True):
            exact(entry, dict(path=path, sha256=digest(entry["sha256"])))
            if path in (METER, STREAM, AGENTS, VOLUMES):
                require(entry["sha256"] != _sha(b""))
        exact(steps["start-" + name]["result"], {"rc": 0})
        stop = steps["stop-" + name]["result"]
        exact(feed["stop"], stop)
        if name == "meter":
            keys(stop, ("rc", "proven_stopped", "group", "supervisor"))
            exact(stop["rc"], 0)
            require(stop["proven_stopped"] is True)
            exact(stop["group"], dict(group_census=[], reaped=True))
            require(stop["supervisor"]["stop"]["proven_stopped"] is True)
        else:
            exact(stop, dict(rc=0, proven_stopped=True))


def _feeds(ctx, docs, steps):
    witness = ctx["witness"]
    _volumes(docs[VOLUMES], steps)
    _agents(docs[AGENTS], steps)
    meter_stop = _meter_stop(docs[METER], steps, witness["meter_argv"])
    exact(steps["stop-meter"]["result"], meter_stop)
    hashes = {**ctx["sha256"], **witness["feed_digests"]}
    for feed in docs[RECEIPT]["feeds"].values():
        for entry in feed["files"]:
            require(hashes[entry["path"]] == entry["sha256"])


def clean(ctx, read) -> bool:
    """Check sealed operational evidence, returning no private diagnostics."""
    try:
        context(ctx, ("witness", "sampler_sha256"), FILES)
        _witness(ctx)
        specs = schedule()
        docs = records(ctx, read, FILES)
        receipt = docs[RECEIPT]
        steps = receipt_steps(ctx, receipt, specs, docs[STAGES])
        end_ns = Fraction(str(receipt["ended"]["epoch_s"])) * NS
        require(end_ns <= ctx["witness"]["close_at_ns"])
        plan = _plan(receipt["started"]["epoch_s"], specs)
        exact(docs[PLAN], plan)
        _environment(docs[ENV], steps["environment_preflight"], ctx["sha256"][ENV])
        _feeds(ctx, docs, steps)
        return True
    except (Exception, SystemExit):
        # Adapter failures can include private payloads and paths.
        return False
