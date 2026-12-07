"""Child-side commands that import only the checked-out N1 code."""

from datetime import date
import hashlib
import json
from pathlib import Path
import sys


def spec_sha256(spec):
    raw = json.dumps(spec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def prepare(kit_path):
    from joulewise.cadence import kit, legs, n1_edge as n1
    from scripts import n1_edge_kit, run_align_r1_smoke

    inputs = Path("n1-edge-inputs.json")
    manifest, inputs_sha = n1.read_inputs(inputs)
    if not kit_path.exists():
        index = n1_edge_kit.generate(
            output=kit_path.parent, frozen=n1_edge_kit.frozen_paths("HEAD"),
            inputs_sha256=inputs_sha, seed=n1.MASTER_SEED, dates=[date(2026, 12, 1)] * 5,
            expires_at="2026-12-02T16:00:00-08:00",
        )
        kit_path = kit_path.parent / index["kits"]["n1-edge-smoke"]["path"]
    frozen_kit, kit_sha = kit.load_kit(kit_path)
    if frozen_kit["inputs_sha256"] != inputs_sha:
        raise ValueError("kit does not bind n1-edge-inputs.json at this pin")
    roster = n1.schedule(frozen_kit["master_seed"], frozen_kit["span"])
    identities = []
    for spec in roster["legs"]:
        leg_spec = {key: spec[key] for key in legs.leg_spec_keys(spec)}
        identity = n1.run_row(spec, "not_started")
        fields = "schema kind span_id seq run_id model workload arm phase_cmd gap_ms_cmd".split()
        identities.append({
            "leg_id": spec["leg_id"],
            "spec_sha256": spec_sha256(leg_spec),
            "row": {key: identity[key] for key in fields},
        })
    print(json.dumps({
        "kit": str(kit_path),
        "kit_sha256": kit_sha,
        "inputs_sha256": inputs_sha,
        "pin": frozen_kit["frozen"]["commit"],
        "os_build": n1.os_build(),
        "batch_window": n1.BATCH_WINDOW,
        "span": frozen_kit["span"],
        "soak_config": str(Path.cwd() / manifest["soak_config"]["path"]),
        "soak_duration_s": run_align_r1_smoke.soak_seconds(),
        "campaign_id": frozen_kit["campaign_id"],
        "identities": identities,
        "legs": [item["leg_id"] for item in roster["legs"]],
    }))


def timing(mocked):
    from random import Random
    from types import SimpleNamespace

    from joulewise.adapters import n1_timing as timing
    from joulewise.clock import FakeClock, SystemClock

    clock = FakeClock(1000) if mocked else SystemClock()
    mx = SimpleNamespace(eval=lambda *args: None, synchronize=lambda stream: None, argmax=lambda *args, **kw: 7)
    random = Random(1000)
    waits, gaps = [], []
    for index in range(48):
        now = clock.stamp().epoch_s
        reference = timing.PhaseReference(now - random.uniform(0, 10), .35, "projected_sampler_map", None, None)
        event = timing.start_phase(clock, timing.EdgeOptions("sync1000", timing.PHASES[index % 4]), reference)
        waits.append(event.metadata["wait_overshoot_ms"])
        if index % 4 == 0:
            stamps = {}
            sampler = timing.SynchronizedSampler(
                None, mx, "synthetic", clock, 1000, lambda e: stamps.__setitem__(e.phase, e.metadata), lambda: 0,
            )
            sampler("logprobs")
            sampler("logprobs")
            from scripts.n1_leg_runtime import _ordering

            ordered = _ordering(stamps)
            gaps.append((ordered["decode_submit_mono_ns"] - ordered["fence_return_mono_ns"]) / 1e6)
    print(json.dumps({
        "phase_waits": len(waits),
        "sync1000_gaps": len(gaps),
        "phase_outside_bar": sum(not 0 <= wait <= 5 for wait in waits),
        "gap_outside_bar": sum(abs(gap - 1000) > 5 for gap in gaps),
        "max_phase_lateness_ms": max(waits),
        "max_gap_error_ms": max(abs(gap - 1000) for gap in gaps),
    }))


def leg_specs(kit_path, span):
    from joulewise.cadence import kit, legs

    document, _ = kit.load_kit(kit_path)
    for spec in document["legs"][:2]:
        directory = span / "legs" / spec["leg_id"]
        directory.mkdir(parents=True)
        (directory / "leg_spec.json").write_text(json.dumps({
            key: spec[key] for key in legs.leg_spec_keys(spec)
        }))
    print(json.dumps([spec["leg_id"] for spec in document["legs"][:2]]))


def smoke_predicates(root, kit):
    from joulewise.cadence.n1_edge import ROWS_NAME
    from joulewise.n1_edge_analysis import _smoke_evidence

    print(json.dumps(_smoke_evidence(root / ROWS_NAME, kit, root)))


def main():
    operation, *args = sys.argv[1:]
    if operation == "prepare":
        prepare(Path(args[0]))
    elif operation == "timing":
        timing(args == ["mock"])
    elif operation == "leg-specs":
        leg_specs(*map(Path, args))
    elif operation == "smoke-predicates":
        smoke_predicates(*map(Path, args))
    else:
        raise ValueError("unknown N1 check")


if __name__ == "__main__":
    main()
