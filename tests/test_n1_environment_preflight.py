"""The N1 span's campaign environment preflight (PR #1041 round 2).

Part 1 (``scripts/run_campaign.py``) runs ``campaign_environment_preflight`` once
per campaign and passes it to every member in ``JOULEWISE_CAMPAIGN_PREFLIGHT_JSON``.
The controller needs it for idle admission and for every cooldown anchor. Before
this fix the N1 runner never produced it, so L001 wrote no anchor and L002-L012
failed with ``campaign_cooldown_evidence_missing``. These tests drive the real
runner code. Host observation (``collect_environment_snapshot``) is the only
stand-in; no pmset, model or sensor runs.
"""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from joulewise import controller
from joulewise.cadence import legs, n1_edge as n1
from joulewise.environment import empty_environment_snapshot
from scripts import cadence_legs_runner as runner, run_campaign

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "n1-edge-inputs.json"
FROZEN = {"commit": "a" * 40, "paths": {"scripts/cadence_legs_runner.py": "b" * 64}}
WINDOW = [legs.parse_window(n1.BATCH_WINDOW)]


def epoch(local):
    return datetime.fromisoformat(local).replace(tzinfo=legs.LOCAL_ZONE).timestamp()


def quiet_snapshot(**changes):
    """A synthetic host observation shaped like collect_environment_snapshot's."""
    snapshot = empty_environment_snapshot()
    snapshot.update(power_source="AC Power", power={"external_connected": True}, low_power_mode=False,
                    display_power_state="all_asleep", screensaver_engaged=False, thermal_pressure="nominal")
    snapshot.update(changes)
    return snapshot


def inputs_sha256():
    return hashlib.sha256(INPUTS.read_bytes()).hexdigest()


def production_preflight(snapshot):
    """The production deps' preflight with only the host observation replaced."""
    with tempfile.TemporaryDirectory() as tmp:
        deps = runner.production_deps(inputs=INPUTS, pmset_bin="/nonexistent/pmset", output=Path(tmp),
                                      n1_kit={"inputs_sha256": inputs_sha256()}, n1_os_build="synthetic")
    with (
        patch.object(run_campaign, "collect_environment_snapshot", return_value=snapshot) as observed,
        patch.object(run_campaign, "campaign_environment_preflight",
                     wraps=run_campaign.campaign_environment_preflight) as part1,
    ):
        value = deps.environment_preflight()
    return value, observed, part1


def s0_kit():
    return n1.make_kit(n1.schedule(n1.MASTER_SEED, 0), FROZEN, "c" * 64)


def run_n1_mock(path, *, environment_preflight="default"):
    doc = s0_kit()
    t0 = epoch("2026-12-05T13:18")
    plan = legs.plan_span(doc, t0_epoch=t0, windows=WINDOW)
    deps = runner.mock_deps(path, runner.FakeClock(t0))
    if environment_preflight != "default":
        deps.environment_preflight = environment_preflight
    rc = runner.run_span(kit=doc, kit_sha256="b" * 64, output=path, windows=WINDOW,
                         deadline=runner.launch_deadline(plan), deps=deps)
    receipt = json.loads((path / runner.RECEIPT_NAME).read_bytes())
    rows = [json.loads(line) for line in (path / n1.ROWS_NAME).read_text().splitlines()]
    return rc, receipt, rows, deps


class ProductionPreflightTests(unittest.TestCase):
    def test_part1_preflight_runs_under_the_manifest_policy(self):
        manifest, _ = n1.read_inputs(INPUTS, inputs_sha256())
        value, observed, part1 = production_preflight(quiet_snapshot())
        self.assertEqual(observed.call_count, 1)
        self.assertEqual(part1.call_count, 1)
        binding = part1.call_args.args[0]
        self.assertEqual(binding.path, (INPUTS.parent / manifest["policy"]["path"]))
        self.assertEqual(binding.sha256, manifest["policy"]["sha256"])
        self.assertEqual(part1.call_args.kwargs, {"arm_quiet_mode": False, "arm_countdown_s": 0,
                                                  "override_path": None})
        self.assertEqual(value["schema_version"], "joulewise.campaign_environment_preflight.v1")
        self.assertEqual(value["policy_sha256"], manifest["policy"]["sha256"])
        self.assertIs(value["admitted"], True)
        self.assertIsNone(value["override"])
        self.assertNotIn("mock", value)

    def test_an_awake_display_is_not_admitted(self):
        value, _, _ = production_preflight(quiet_snapshot(display_power_state="on"))
        self.assertIs(value["admitted"], False)
        self.assertIs(value["evaluation"]["eligible"], False)

    def test_non_n1_runner_has_no_preflight(self):
        with patch.object(runner, "leg_runtime_argv", return_value=["python", "-B", "leg.py"]):
            with tempfile.TemporaryDirectory() as tmp:
                deps = runner.production_deps(inputs=INPUTS, pmset_bin="/nonexistent/pmset", output=Path(tmp))
        self.assertIsNone(deps.environment_preflight)

    def test_controller_accepts_the_runner_bytes(self):
        """The leg child sets the policy path and digest (n1_leg_runtime); the runner supplies the
        preflight. The controller's own reader binds the two."""
        manifest, _ = n1.read_inputs(INPUTS, inputs_sha256())
        value, _, _ = production_preflight(quiet_snapshot())
        text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
        policy_path, _ = n1.pinned_input(INPUTS.parent, manifest["policy"])
        environment = {controller.CAMPAIGN_POLICY_PATH_ENV: str(policy_path),
                       controller.CAMPAIGN_POLICY_SHA256_ENV: manifest["policy"]["sha256"],
                       controller.CAMPAIGN_PREFLIGHT_JSON_ENV: text}
        with patch.dict(os.environ, environment):
            policy, binding, preflight = controller._campaign_policy_from_environment()
        self.assertEqual(preflight, value)
        self.assertEqual(binding["sha256"], manifest["policy"]["sha256"])
        self.assertTrue(policy.idle_admission.enabled)
        self.assertTrue(preflight["evaluation"]["eligible"])
        self.assertTrue(preflight["evaluation"]["snapshot_sha256"])
        tampered = json.dumps({**value, "policy_sha256": "0" * 64})
        with patch.dict(os.environ, {**environment, controller.CAMPAIGN_PREFLIGHT_JSON_ENV: tampered}):
            with self.assertRaisesRegex(ValueError, "not bound to the selected policy hash"):
                controller._campaign_policy_from_environment()


class LegEnvironmentTests(unittest.TestCase):
    def leg_call(self, environment_preflight):
        captured = {}

        def run_child(**kwargs):
            captured.update(kwargs)
            return {"rc": 1}
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            deps = runner.production_deps(inputs=INPUTS, pmset_bin="/nonexistent/pmset", output=output,
                                          n1_kit={"inputs_sha256": inputs_sha256()}, n1_os_build="synthetic")
            leg_dir = output / "legs" / "L001"
            leg_dir.mkdir(parents=True)
            with patch.object(runner, "run_child", side_effect=run_child), \
                    self.assertRaises(runner.LegRuntimeError) as raised:
                deps.run_leg(leg_dir / "runtime", leg_dir / "leg_spec.json", None, 1.0, [], lambda: 1e9,
                             environment_preflight=environment_preflight)
        return captured, raised.exception

    def test_the_leg_child_receives_the_span_preflight(self):
        text = '{"admitted":true,"policy_sha256":"synthetic"}'
        captured, error = self.leg_call(text)
        self.assertIn("leg runtime exit 1", str(error))
        env = captured["env"]
        self.assertEqual(env[controller.CAMPAIGN_PREFLIGHT_JSON_ENV], text)
        self.assertEqual({k: v for k, v in env.items() if k != controller.CAMPAIGN_PREFLIGHT_JSON_ENV},
                         {k: v for k, v in os.environ.items() if k != controller.CAMPAIGN_PREFLIGHT_JSON_ENV})
        self.assertEqual(captured["argv"][2], str(ROOT / "scripts/n1_leg_runtime.py"))

    def test_a_leg_without_a_preflight_is_not_started(self):
        captured, error = self.leg_call(None)
        self.assertEqual(captured, {})
        self.assertIn("no campaign environment preflight", str(error))


class SpanStepTests(unittest.TestCase):
    def test_mock_span_records_and_passes_one_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic"
            rc, receipt, rows, deps = run_n1_mock(path)
            text = (path / runner.N1_PREFLIGHT_NAME).read_text()
            names = [step["name"] for step in receipt["steps"]]
        self.assertEqual(rc, 0)
        self.assertEqual(names.index("environment_preflight"), names.index("dwell") + 1)
        self.assertLess(names.index("environment_preflight"), names.index("soak"))
        step = receipt["steps"][names.index("environment_preflight")]
        self.assertEqual(step["rc"], 0)
        self.assertEqual(step["result"]["sha256"], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(deps.fake.environment_preflights, [text] * 12)
        self.assertEqual([row["status"] for row in rows[1:]], ["completed"] * 12)

    def test_a_not_admitted_preflight_stops_the_span_before_the_soak(self):
        def not_admitted():
            return {**runner.mock_environment_preflight(), "admitted": False,
                    "evaluation": {"eligible": False, "snapshot_sha256": "d" * 64,
                                   "findings": [{"field": "display_power_state", "status": "fail"}]}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic"
            rc, receipt, rows, deps = run_n1_mock(path, environment_preflight=not_admitted)
            kept = json.loads((path / runner.N1_PREFLIGHT_NAME).read_text())
        names = [step["name"] for step in receipt["steps"]]
        step = receipt["steps"][names.index("environment_preflight")]
        self.assertEqual((rc, step["rc"]), (1, 1))
        self.assertEqual(step["result"]["not_passed"], ["display_power_state"])
        self.assertIs(kept["admitted"], False)
        self.assertNotIn("soak", names)
        self.assertIn("restore", names)
        self.assertEqual(deps.fake.environment_preflights, [])
        self.assertEqual(rows[0]["close_status"], "not_clean")
        self.assertEqual([row["status"] for row in rows[1:]], ["not_started"] * 12)

    def test_an_n1_span_without_a_producer_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic"
            rc, receipt, rows, _ = run_n1_mock(path, environment_preflight=None)
            written = (path / runner.N1_PREFLIGHT_NAME).exists()
        step = next(step for step in receipt["steps"] if step["name"] == "environment_preflight")
        self.assertEqual((rc, step["rc"]), (2, 2))
        self.assertIn("no campaign environment preflight", step["error"])
        self.assertFalse(written)
        self.assertEqual([row["status"] for row in rows[1:]], ["not_started"] * 12)


if __name__ == "__main__":
    unittest.main()
