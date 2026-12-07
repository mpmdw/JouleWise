"""Synthetic hardware for the real N1 soak and leg processes."""

from contextlib import closing
from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
import select
import sys
import time
from types import ModuleType, SimpleNamespace


def install_soak_hardware():
    from joulewise.align.apple import cadence_r1_runtime as runtime, cadence_smc_reader as smc

    class SimulatedHost(runtime.ProductionBackend):
        def run_cmd(self, argv):
            command = Path(argv[0]).name
            if command == "ps":
                return SimpleNamespace(returncode=0, stdout=f"{os.getpid()} 1 0.0 wp5-fixture\n", stderr="")
            if command in {"pmset", "ioreg"}:
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            raise RuntimeError(f"unexpected soak host command {command}")

    smc.Reader = lambda *args, **kwargs: SimpleNamespace(
        read=lambda keys: {"values": dict.fromkeys(keys, 29.0)}, close=lambda: None,
    )
    runtime.make_backend = SimulatedHost


def gpu_wait(seconds):
    """Let synthetic GPU work elapse while keeping the leg's own waits intact."""
    if seconds <= 0:
        return
    with closing(select.kqueue()) as queue:
        event = select.kevent(
            0, select.KQ_FILTER_TIMER, select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
            0x4 | 0x20, max(1, math.ceil(seconds * 1e9)),  # NOTE_NSECONDS | NOTE_CRITICAL
        )
        queue.control([event], 1, None)


def install_model(spec, clock, wait, *, bound_model, fixture):
    from joulewise.adapters import mlx_runtime
    from joulewise.cadence import n1_edge
    import mlx_standin

    class SyntheticGenerate(ModuleType):
        def __getattr__(self, name):
            try:
                return self.functions[name]
            except KeyError:
                raise AttributeError(name) from None

        def __setattr__(self, name, value):
            if name == "mx":
                self.functions[name] = value
            else:
                super().__setattr__(name, value)

    class Tokenizer:
        bos_token_id = 1
        eos_token_ids = set()
        name_or_path = "wp5-synthetic"

        def encode(self, text, add_special_tokens=True):
            return [1] + [7] * (n1_edge.WORKLOADS[spec["workload"]] - 1)

    source = Path(os.environ["WP5_MLX_GENERATE"])
    functions, _log, mx, model = mlx_standin.namespace(source, clock)
    module = SyntheticGenerate("mlx_lm.generate")
    module.functions = functions
    library = ModuleType("mlx_lm")
    library.__version__ = "0.31.3"
    library.__path__ = []
    library.stream_generate = functions["stream_generate"]
    library.make_sampler = lambda **kwargs: mx.argmax
    library.load = lambda *args, **kwargs: (model, Tokenizer(), {"model_type": "wp5-synthetic"})
    # The stock adapter may also look up native memory stats. Keep that
    # probe inside the stand-in even when the Air has real MLX installed.
    sys.modules.update({"mlx_lm": library, "mlx_lm.generate": module, "mlx.core": None})
    mx.advance = lambda kind, new: wait(.01 if kind == "item" else .02 if kind == "eval" and new else 0)

    # The signed config is checked by the real N1 reader. Use the unmodified
    # MLX identity verifier on a byte-bound tokenizer fixture for this device.
    tokenizer = b'{}\n'
    template = "WP5 synthetic chat template"
    fixture.mkdir()
    (fixture / "tokenizer.json").write_bytes(tokenizer)
    (fixture / "tokenizer_config.json").write_text(json.dumps({"chat_template": template}))
    (fixture / "weights.safetensors").write_bytes(b"WP5 synthetic model weights")
    fixture_model = replace(
        bound_model, source=str(fixture),
        tokenizer_json_sha256=hashlib.sha256(tokenizer).hexdigest(),
        chat_template_sha256=hashlib.sha256(template.encode()).hexdigest(),
    )
    original_prepare = mlx_runtime.MlxRuntimeAdapter.prepare

    def prepare(self, config, context=None):
        if config.model != bound_model:
            from joulewise.interfaces import AdapterResult
            from joulewise.schemas import FailureReason

            return AdapterResult(
                ok=False, failure_reason=FailureReason.MODEL_IDENTITY_MISMATCH,
                message="WP5 model does not match the kit-bound member config",
            )
        return original_prepare(self, replace(config, model=fixture_model), context)

    mlx_runtime.MlxRuntimeAdapter.prepare = prepare


def install_environment():
    from joulewise import battery_float, controller, environment
    from host_snapshot import host_snapshot

    controller._capture_environment = lambda *args, **kwargs: host_snapshot()
    # Preserve the real host-guard parsers. Supply only their command output.
    canned = {
        ("system_profiler", "SPDisplaysDataType", "-json"): json.dumps({
            "SPDisplaysDataType": [{"_name": "wp5-synthetic-gpu", "spdisplays_ndrvs": [{
                "_name": "wp5-synthetic display", "spdisplays_display_type": "spdisplays_built-in",
                "spdisplays_online": "spdisplays_yes", "spdisplays_asleep": "spdisplays_yes",
            }]}],
        }),
        ("pmset", "-g", "systemstate"):
            "Current System Capabilities are: CPU Graphics Audio Network\nCurrent Power State: 4\n",
        ("defaults", "-currentHost", "read", "com.apple.screensaver"):
            "{\n    idleTime = 0;\n    moduleName = Flurry;\n}\n",
        ("ioreg", "-c", "IOHIDSystem"): '    | |   "HIDIdleTime" = 900000000000\n',
        ("ioreg", "-r", "-c", "AppleSmartBattery", "-d", "1"): (
            '  "AdapterDetails" = {"Watts"=140,"Description"="pd charger"}\n'
            '  "ExternalConnected" = Yes\n  "IsCharging" = No\n  "FullyCharged" = Yes\n'
        ),
    }
    real_run = environment._run

    def guard_run(command, timeout_s):
        output = canned.get(tuple(command))
        return (output, None) if output is not None else real_run(command, timeout_s)

    environment._run = guard_run
    battery_float.run_bundle_probe = battery_probe


def battery_probe(argv):
    from joulewise import battery_float

    if tuple(argv) != battery_float.IOREG_BATTERY_ARGV:
        raise ValueError("unexpected WP5 battery probe arguments")
    raw = (
        "+-o AppleSmartBattery  <class AppleSmartBattery, id 0x1, registered, "
        "matched, active, busy 0 (0 ms), retain 1>\n"
        "    {\n"
        '      "ExternalConnected" = Yes\n'
        '      "IsCharging" = No\n'
        '      "InstantAmperage" = 0\n'
        f'      "UpdateTime" = {int(time.time())}\n'
        "    }\n"
    ).encode("ascii")
    return SimpleNamespace(args=argv, returncode=0, stdout=raw, stderr=b"")


def install_telemetry():
    from joulewise import adapters
    from joulewise.adapters import n1_mlx
    from joulewise.adapters.mock_telemetry import MockTelemetryAdapter
    from joulewise.adapters.n1_timing import PhaseReference
    from joulewise.interfaces import PowerSample, TelemetryStopResult
    from joulewise.schemas import TelemetryBackend

    class Telemetry(MockTelemetryAdapter):
        name = "synthetic-interval-telemetry"

        def __init__(self, clock, observed_origin=None):
            super().__init__(clock)
            self.reference = None

        def measure_idle(self, config, context=None):
            baseline = super().measure_idle(config, context)
            return replace(baseline, telemetry_backend=TelemetryBackend.POWERMETRICS, idle_window_suspect=False)

        def idle_admission_records(self, run_id, attempt):
            return [{
                "clusters": [{"name": "synthetic", "cpus": [
                    {"cpu": cpu, "idle_ratio": 0.98, "down_ratio": 0.0} for cpu in range(4)
                ]}],
                "processor_combined_power_w": 0.2,
            } for _ in range(60)]

        def start_sampling(self, config, context=None):
            start = self._clock.now()
            self.reference = PhaseReference(start - .5, .125, "projected_sampler_map", start - .502, start - .498)
            return super().start_sampling(config, context)

        def stop_sampling_with_evidence(self, config, context=None, **kwargs):
            start = self.reference.epoch_s
            count = int((self._clock.now() - start) / .125)
            samples = [
                PowerSample(start + (i + 1) * .125, 5.0, self.name, "mock",
                            start + i * .125, start + (i + 1) * .125)
                for i in range(count)
            ]
            return TelemetryStopResult(samples, {"clock_anchor": {
                "status": "bounded", "first_sample_end_point_epoch_s": start,
                "admissible_lower_epoch_s": start - .002, "admissible_upper_epoch_s": start + .002,
                "effective_clock_anchor_bound_s": .002,
            }})

    n1_mlx.N1PowermetricsAdapter = Telemetry
    adapters.resolve_telemetry = lambda config, clock: (Telemetry(clock), None)


def install_leg_hardware(spec, options, *, mocked_clock):
    from joulewise import clock
    from joulewise.adapters import n1_timing  # bind its SystemClock class before the control replaces the constructor
    from joulewise.cadence import n1_edge
    from joulewise.schemas import BenchmarkConfig

    inputs = Path(options["--inputs"])
    manifest, _ = n1_edge.read_inputs(inputs, options["--inputs-sha256"])
    _, raw = n1_edge.pinned_input(inputs.parent, manifest["configs"][f"{spec['model']}/{spec['workload']}"])
    bound_model = BenchmarkConfig.from_mapping(json.loads(raw)).model
    if mocked_clock:
        active_clock = clock.FakeClock(1800000000.0 + 600 * int(spec["leg_id"][1:]))
        clock.SystemClock = lambda: active_clock
        wait = active_clock.sleep
    else:
        active_clock = n1_timing.SystemClock()
        wait = gpu_wait
    install_model(spec, active_clock, wait, bound_model=bound_model,
                  fixture=Path(options["--output"]).parent / "wp5-model-fixture")
    install_environment()
    install_telemetry()
