"""Generate synthetic cl-ctl-01 spans using the pinned writer and its R1 fake backend."""

import argparse
from dataclasses import replace
from datetime import datetime
from functools import partial
from hashlib import sha256
from io import StringIO
import json
from math import ceil
from pathlib import Path
from struct import Struct
import tarfile
from unittest.mock import patch

from joulewise import controller
from joulewise.align.apple import cadence_ctl, r1_runtime as rt
from joulewise.align.apple.thermal_gates import G0_CAP_DEFAULT_S
from joulewise.cadence import ctl, legs
from scripts import align_v4_kit
from scripts import cadence_legs_runner as runner
from tests.align import r1_synthetic as fake


RUNNER = "f45e22e4efa6b48dd05f099f39eb62246e324177"
KIT_SHA = "1d7d6f5fe8531b74401fb8d6e60b8fa17f068849e59ec3c241caaa6f523ff2bf"
RAILS = ("gpu_power", "cpu_power", "ane_power")
READER_MEMBERS = frozenset((
    "runner_receipt.json", "leg_spec.json", "leg_record.json", "runtime_result.json", "runtime_custody.json",
    "script-work.json", "align_episode.json", "align_window_reference.json", "stream-0001.jsonl",
    "power_trace.csv", "config.json", "metadata.json",
))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return path


def runtime_config(root):
    template = write(root / "template.json", {
        "schema_version": "0.1",
        "model": {"name": "fixture", "family": "qwen3_5", "context_window": 32768},
        "quantization": {"name": "none"},
        "hardware_target": {"id": "fixture", "transport": "local", "runtime_backend": "mlx",
                            "telemetry_backend": "mock"},
        "workload_profile": {"name": "align_episode", "prompt_text": json.dumps({
            "schema": "joulewise.align.apple.episode_spec.v1",
            "temperature": 0, "enable_thinking": True, "chat_template_kwargs": {"enable_thinking": True},
        })},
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


class StubRails(fake.syn.SyntheticGpuTelemetry):
    def device_metadata(self, config, context=None):
        return {**super().device_metadata(config, context), "rail_manifest": list(RAILS)}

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


def generate(root, kit_raw):
    assert sha256(kit_raw).hexdigest() == KIT_SHA
    kit = ctl.validate_kit(json.loads(kit_raw))
    ctl.require_issued(kit)
    assert kit["frozen"]["commit"] == RUNNER
    root.mkdir()
    cfg = runtime_config(root)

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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="create both span directories here")
    parser.add_argument("kit", type=Path, help="the pinned issued cl-ctl-01 kit")
    parser.add_argument("--archive", type=Path, help="write the desk's regression inputs to a new tar.xz")
    args = parser.parse_args()
    output = args.output.resolve()
    generate(output, args.kit.read_bytes())
    if args.archive:
        archive_inputs(output, args.kit, args.archive)
