"""Generate synthetic cl-ctl-01 spans using the pinned writer and its R1 fake backend."""

import argparse
from dataclasses import replace
from datetime import datetime
from functools import partial
from hashlib import sha256
from io import StringIO
import json
from math import ceil
import os
from pathlib import Path
import plistlib
from struct import Struct
import subprocess
import tarfile
from unittest.mock import patch

from joulewise import bundle, controller
from joulewise.adapters import powermetrics as pm, powermetrics_reap as reap
from joulewise.align.apple import cadence_ctl, r1_runtime as rt
from joulewise.align.apple.thermal_gates import G0_CAP_DEFAULT_S
from joulewise.cadence import ctl, legs
from scripts import align_v4_kit
from scripts import cadence_legs_runner as runner
from tests.align import r1_synthetic as fake


RUNNER = "f45e22e4efa6b48dd05f099f39eb62246e324177"
KIT_SHA = "1d7d6f5fe8531b74401fb8d6e60b8fa17f068849e59ec3c241caaa6f523ff2bf"
# A ctl leg reads only the d_spam template (cadence_leg.k_cadence_leg); the kit freezes this path.
D_SPAM_TEMPLATE = "configs/campaigns/align_v4/stages/episodes-a/align-v4-episodes-a-e05.json"
RAILS = ("gpu_power", "cpu_power", "ane_power")
READER_MEMBERS = frozenset((
    "runner_receipt.json", "leg_spec.json", "leg_record.json", "runtime_result.json", "runtime_custody.json",
    "script-work.json", "align_episode.json", "align_window_reference.json", "stream-0001.jsonl",
    "power_trace.csv", "config.json", "metadata.json",
))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return path


def runtime_config(root, prompt_text):
    # The episode spec is the kit's d_spam prompt text, byte for byte, so r1_runtime.step_spec
    # keeps the issued template's values. Everything else in this config is synthetic.
    template = write(root / "template.json", {
        "schema_version": "0.1",
        "model": {"name": "fixture", "family": "qwen3_5", "context_window": 32768},
        "quantization": {"name": "none"},
        "hardware_target": {"id": "fixture", "transport": "local", "runtime_backend": "mlx",
                            "telemetry_backend": "mock"},
        "workload_profile": {"name": "align_episode", "prompt_text": prompt_text},
        "interconnect": {"name": "local"},
        "sampling": {"power_hz": 10.0, "idle_seconds": 70.0, "warmup_seconds": 90.0},
        "run_metadata": {"project": "synthetic ctl fixture"},
    })
    return write(root / "runtime.json", {
        "schema": rt.CONFIG_SCHEMA, "backend": "synthetic",
        "templates": dict.fromkeys(("d_spam", "d_bank", "model_30b", "x_g"), str(template)),
        "sensors": {"s_fast": fake.syn.FAST, "s_slow": fake.syn.SLOW, "fan_keys": [fake.syn.FAN],
                    "r0_sha256": "a" * 64},
        "step": {"deadman_s": 1800}, "g0_timeout_s": G0_CAP_DEFAULT_S,
    })


class StubBackend(fake.SyntheticBackend):
    # Exercise the reader's native record mode. This backend never opens hardware.
    name = "stubbed"

    def __init__(self, config, start):
        super().__init__(config)
        self.clock._start = self.clock._now = start


class PlistClock:
    def now(self):
        return float(EPISODE_CLOCK_START_S)

    def sleep(self, seconds):
        pass


def powermetrics_capture_fields():
    """Device members the pinned powermetrics adapter adds when it parses a capture.

    The adapter's own parser reads an invented plist stream that carries powermetrics' header keys and ends
    in a truncated frame. The adapter then records the header and the dropped-frame diagnostic, as on the
    idle-baseline and measured-run paths.
    """
    frames = [plistlib.dumps({
        "is_delta": True, "elapsed_ns": 100_000_000, "timestamp": datetime(2026, 11, 27, 3, 0, index),
        "hw_model": "Synthetic1,1", "kern_osversion": "00A000", "kern_bootargs": "",
        "kern_boottime": 1_764_000_000,
        "processor": {"cpu_power": 1000.0, "gpu_power": 2000.0, "ane_power": 0.0,
                      "cpu_energy": 100, "gpu_energy": 200, "ane_energy": 0},
    }) for index in range(3)]
    stream = b"\x00".join(frames) + b"\x00" + frames[0][:40]
    adapter = pm.PowermetricsTelemetryAdapter(PlistClock())
    records, diagnostic = pm._parse_powermetrics_records(stream)
    assert diagnostic is not None
    adapter._record_parse_diagnostic(diagnostic, artifact=f"raw/{pm.RAW_SAMPLES_NAME}", capture="measured_run")
    adapter._remember_records(records, timestamp_anchor_s=records[0].timestamp_s - 0.25)
    device = adapter.device_metadata(None)
    return {key: device[key] for key in (
        "hw_model", "kern_osversion", "kern_bootargs", "kern_boottime", "parse_diagnostics", "plist_anchor_offset_s",
    )}


SAMPLER_PID = 424242
DEGRADED_RECORDS = "degraded-device-records.json"


def degraded_device_records(root):
    """Records the pinned writer emits only on degraded capture paths, built by its own code.

    Each device record comes from the reaping powermetrics adapter that ctl resolves. Its process runs are
    stubbed, so nothing is spawned. The error-key names are the literal arguments of the adapter's
    _write_rich_artifact call sites; attempt 2 is the last idle attempt off a hazard runs root.
    """
    capture = Path("/tmp/joulewise-powermetrics-fixture.plist")  # never created

    def adapter(census, kill=lambda argv: subprocess.CompletedProcess(argv, 0)):
        ticks = iter(range(10**6))

        def run(argv, timeout_s):
            if tuple(argv) == reap.CENSUS_ARGV:
                rows = [f"{os.getpid()} python3 generate.py"]
                rows += [f"{SAMPLER_PID} powermetrics -o {capture}"] * census()
                return subprocess.CompletedProcess(argv, 0, stdout="\n".join(rows) + "\n")
            return kill(argv)
        return reap.ReapingPowermetricsTelemetryAdapter(
            PlistClock(), executable="powermetrics", reap_run=run, reap_sleep=lambda _: None,
            reap_monotonic=lambda: float(next(ticks)))

    def device(telemetry):
        return json.loads(json.dumps(telemetry.device_metadata(None)))

    records = {}
    running = iter((True, False))
    telemetry = adapter(lambda: next(running, False))
    telemetry._reap_capture(capture, artifact=pm.RAW_IDLE_POST_NAME, trigger="TimeoutExpired")
    records["capture_reap_absent"] = device(telemetry)

    def kill(argv):
        if f"-{reap.REAP_SIGNALS[1][0]}" in argv:
            raise subprocess.TimeoutExpired(argv, reap.SIGNAL_TIMEOUT_S)
        return subprocess.CompletedProcess(argv, 1)
    telemetry = adapter(lambda: True, kill)
    telemetry._reap_capture(capture, artifact=pm.RAW_IDLE_POST_NAME, trigger="CalledProcessError")
    reap.UNPROVEN_REAPS.clear()
    records["capture_reap_unproven"] = device(telemetry)

    telemetry = adapter(lambda: False)
    with (patch.object(pm.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, 1, b"", b"")),
          patch.object(pm.getpass, "getuser", lambda: "synthetic")):
        assert not telemetry._probe_capability().ok
    records["capability_precheck_failed"] = device(telemetry)

    telemetry = adapter(lambda: False)
    with patch.object(pm, "write_derived_artifact", side_effect=OSError("synthetic derived-artifact failure")):
        for key in ("rich_telemetry_error", "rich_telemetry_idle_error", "rich_telemetry_idle_attempt_2_error",
                    "rich_telemetry_idle_post_error"):
            telemetry._write_rich_artifact(context=None, name=pm.RICH_TELEMETRY_NAME, data="", error_key=key)
    records["rich_telemetry_errors"] = device(telemetry)

    cycle = []
    cycle.append(cycle)
    _, quarantine = bundle._quarantine_metadata({"non_finite": float("nan"), "cycle": cycle, "bytes": b"",
                                                 "keys": {1: 0, 2: 0, "kept": 0}})
    return write(root / DEGRADED_RECORDS, {"device": records, "serialization_quarantine": quarantine})


class StubRails(fake.syn.SyntheticGpuTelemetry):
    def device_metadata(self, config, context=None):
        return {**super().device_metadata(config, context), "rail_manifest": list(RAILS),
                **powermetrics_capture_fields()}

    def stop_sampling(self, config, context=None):
        return [replace(sample, rail=rail) for sample in super().stop_sampling(config, context)
                for rail in RAILS]


EPISODE_CLOCK_START_S = 10_000
METER_SAMPLE = Struct("<HHiiHHHH")


class StubMeter(runner.FakeFeed):
    """Emit a closed wire-format stream from invented samples on the fake clock."""

    def start(self):
        self.path.parent.mkdir(parents=True)
        start_ns = EPISODE_CLOCK_START_S * fake.NS
        self.path.write_text(json.dumps({
            "k": "h", "schema": "joulewise.km003c_stream.v1", "status": "streaming",
            "model": "POWER-Z KM003C", "reason": None, "rate_idx": 2, "sps": 50, "poll_s": 0.1,
            "start_raw_ns": start_ns, "start_mono_ns": start_ns, "start_real_ns": start_ns,
        }) + "\n")
        self.started_at = self.clock.time()
        return {"rc": 0}

    def stop(self):
        elapsed = ceil(self.clock.time() - self.started_at) + 1
        first = EPISODE_CLOCK_START_S * 50
        end = first + elapsed * 50
        with self.path.open("a") as sink:
            for first_sample in range(first, end, 5):
                last_sample = first_sample + 4
                packed = b"".join(METER_SAMPLE.pack((sample * 20) % 65536, 0, 10_000_000, 1_000_000,
                                                    0, 0, 0, 0)
                                  for sample in range(first_sample, last_sample + 1))
                received = last_sample * 20_000_000
                row = {"k": "b", "n": 5, "p": packed.hex(), "rx": received,
                       "tx": received - 1000, "rt": received, "smc": {}}
                sink.write(json.dumps(row, separators=(",", ":")) + "\n")
            end_ns = end * 20_000_000
            sink.write(json.dumps({
                "k": "t", "polls": elapsed * 10, "empties": 0, "bad": 0, "usb_errors": 0,
                "end_raw_ns": end_ns, "end_mono_ns": end_ns, "elapsed_s": elapsed,
                "stop_reason": "stop-file",
            }) + "\n")
        return {"rc": 0, "proven_stopped": True}


def generate(root, kit_raw, template_raw):
    assert sha256(kit_raw).hexdigest() == KIT_SHA
    kit = ctl.validate_kit(json.loads(kit_raw))
    ctl.require_issued(kit)
    assert kit["frozen"]["commit"] == RUNNER
    assert sha256(template_raw).hexdigest() == kit["frozen"]["paths"][D_SPAM_TEMPLATE]
    root.mkdir()
    degraded_device_records(root)
    cfg = runtime_config(root, json.loads(template_raw)["workload_profile"]["prompt_text"])

    def soak(directory, *_):
        directory.mkdir()
        keys = (fake.syn.FAST, fake.syn.SLOW)
        return write(directory / "soak_reference.json", {
            "schema": rt.SOAK_REFERENCE_SCHEMA,
            "sensors_c": dict.fromkeys(keys, 38.0),
            "detrended": dict.fromkeys(keys, {"detrended_sd_c": 0.1}),
        })

    for index, roster in enumerate(kit["layout"], 1):
        span = root / f"cq-ctl-01-s{index:02d}-a1"
        start = datetime(2026, 11, 26 + index, 3, tzinfo=legs.LOCAL_ZONE).timestamp()
        clock = runner.FakeClock(start)
        windows = [legs.parse_window("02:00-02:35")]
        plan = legs.plan_span(kit, t0_epoch=start, windows=windows, leg_ids=roster)
        epoch_ns, mono_ns = clock.epoch_and_monotonic_ns()

        def run_leg(directory, spec, reference, *_args, span_reference=None, ctl_spec_sha256):
            argv = ["--config", str(cfg), "--leg-spec", str(spec), "--leg-spec-sha256", ctl_spec_sha256,
                    "--r1-kind", "cadence-leg", "--output", str(directory), "--soak-reference", str(reference)]
            if span_reference is not None:
                argv += ["--span-reference", str(span_reference)]
            backend = None
            started_s = EPISODE_CLOCK_START_S + (clock.time() - start)

            def make_backend(config):
                nonlocal backend
                backend = StubBackend(config, started_s)
                return backend
            code = cadence_ctl.main(argv, backend_factory=make_backend, stdout=StringIO())
            if code:
                raise RuntimeError(f"{directory.parent.name}: synthetic runtime returned {code}")
            clock.sleep(backend.clock.now() - started_s)

        deps = runner.Deps(clock, [StubMeter("meter", span, clock, meter=True)],
                           runner.FakeHost(), soak, run_leg, lambda _: {"rc": 0},
                           runner.mock_load_verdict, kit["span_template"]["soak_s"])
        # The synthetic backend imports the W1 synthetic world, which otherwise
        # obtains its illustrative timeout from the checkout's runtime config.
        with (patch.object(align_v4_kit, "r1_g0_timeout_s", return_value=1200),
              patch.object(fake.syn, "SyntheticGpuTelemetry", StubRails),
              patch.object(controller, "run_benchmark",
                           partial(controller.run_benchmark, post_window_sampling_dwell_s=2.0))):
            code = runner.run_span(kit=kit, kit_sha256=KIT_SHA, output=span, deadline=runner.launch_deadline(plan),
                                   windows=windows, deps=deps, leg_ids=roster, span_id=span.name,
                                   t0_not_before_ns=epoch_ns, t0_anchor=(epoch_ns, mono_ns, mono_ns))
        receipt = json.loads((span / "runner_receipt.json").read_bytes())
        if code:
            raise RuntimeError(receipt["error"])
        assert all(row["summary"]["admitted"] for row in receipt["legs"])
        print(f"Generated {span.name}")


def archive_inputs(root, kit, output):
    with tarfile.open(output, "x:xz", preset=6) as archive:
        def add(path, name):
            member = archive.gettarinfo(str(path), str(name))
            member.uid = member.gid = member.mtime = 0
            member.uname = member.gname = ""
            with path.open("rb") as data:
                archive.addfile(member, data)

        for span in sorted(root.glob("cq-*")):
            for path in sorted(span.rglob("*")):
                relative = path.relative_to(root)
                if path.is_file() and path.name in READER_MEMBERS and "synthetic" not in relative.parts:
                    add(path, Path("spans") / relative)
        add(kit, "cl-ctl-01.issued.json")
        add(root / DEGRADED_RECORDS, DEGRADED_RECORDS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="create both span directories here")
    parser.add_argument("kit", type=Path, help="the pinned issued cl-ctl-01 kit")
    parser.add_argument("template", type=Path, help=f"the kit's frozen d_spam template, {D_SPAM_TEMPLATE}")
    parser.add_argument("--archive", type=Path, help="write the desk's regression inputs to a new tar.xz")
    args = parser.parse_args()
    output = args.output.resolve()
    generate(output, args.kit.read_bytes(), args.template.read_bytes())
    if args.archive:
        archive_inputs(output, args.kit, args.archive)
