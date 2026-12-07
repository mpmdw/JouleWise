"""Synthetic regression coverage for the pre-issue drive."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from joulewise.cadence import n1_edge
from scripts import pre_issue_drive as drive
from scripts.pre_issue_support.n1_checks import spec_sha256
from tests.git_fixture import init_git_fixture


class AlignRefusalTests(TestCase):
    def test_refusal_uses_pin_metadata_without_any_prepare_or_protected_read(self):
        with TemporaryDirectory() as temporary:
            repo = Path(temporary)
            init_git_fixture(repo, "-q")
            for window, kit in (
                ("W1", "configs/campaigns/align_v4"),
                ("C1", "configs/campaigns/align_v4_c1"),
                ("C14", "configs/campaigns/align_v4_c14"),
            ):
                with self.subTest(window=window):
                    protected = repo / kit / "registration/inputs.json"
                    protected.parent.mkdir(parents=True)
                    protected.write_text("synthetic registration values")
                    code = """
import os
from pathlib import Path
import runpy
import sys

guarded, script, repo, pin, kit, window = sys.argv[1:]
def guard(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)):
        if Path(os.fsdecode(args[0])).resolve() == Path(guarded):
            raise AssertionError("protected read attempted")
    if event == "subprocess.Popen":
        argv = args[1]
        if Path(args[0]).name != "git" or argv[5] not in ("cat-file", "rev-parse"):
            raise AssertionError("downstream process started")
        if argv[5] == "cat-file" and argv[6] != "-t":
            raise AssertionError("Git blob read attempted")
sys.addaudithook(guard)
sys.argv = [script, "--repo", repo, "align", "--pin", pin, "--kit", kit, "--window", window]
runpy.run_path(script, run_name="__main__")
"""
                    script = repo / "scripts/align_v4_session.py"
                    script.parent.mkdir(exist_ok=True)
                    script.write_text(f"open({str(protected)!r}).read()\nraise AssertionError('prepare started')\n")
                    self.git(repo, "add", "--", kit, "scripts/align_v4_session.py")
                    self.git(repo, "commit", "-qm", f"synthetic {window}")
                    pin = self.git(repo, "rev-parse", "HEAD").strip()
                    result = subprocess.run(
                        [sys.executable, "-B", "-c", code, str(protected),
                         str(drive.ROOT / "scripts/pre_issue_drive.py"), str(repo), pin, kit, window],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(result.returncode, 1, result.stderr)
                    report = json.loads(result.stdout)
                    self.assertEqual(report["verdict"], "NO_GO_BLINDED_REGISTRATION")
                    self.assertEqual(report["pin"], pin)
                    self.assertEqual(report["window"], window)
                    self.assertIn("read_inputs", report["blocked_operation"])
                    self.assertEqual(report["mbp_only_gate_status"], "UNVERIFIED")
                    self.assertEqual(report["rl_247_step_6"], "OPEN")
                    self.assertIn({"entry": "scripts/km003c_monitor.py", "status": "NOT_RUN"},
                                  report["entry_points"])
                    self.assertEqual(report["entry_points"], [
                        {"entry": entry, "status": "NOT_RUN"} for entry in drive.ALIGN_CHILDREN
                    ])
                    result = subprocess.run(
                        [sys.executable, "-B", "-c", code, str(protected),
                         str(drive.ROOT / "scripts/pre_issue_drive.py"), str(repo), pin, "scripts", window],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["verdict"], "NO_GO_DRIVE")

    @staticmethod
    def git(repo, *args):
        return subprocess.check_output(
            [drive.GIT, "-C", str(repo), "-c", "core.hooksPath=/dev/null",
             "-c", "user.name=WP5 Fixture", "-c", "user.email=wp5@example.invalid", *args],
            text=True,
        )


class ControlTests(TestCase):
    def test_real_full_span_detects_omitted_preflight_in_child(self):
        with TemporaryDirectory() as temporary:
            world = Path(temporary)
            span = world / "span"
            span.mkdir()
            trace = world / "trace"
            trace.mkdir()
            (trace / "123.jsonl").write_text('["preflight_present", false]\n')
            receipt = span / "runner_receipt.json"
            receipt.write_text("{}")
            (span / "n1_rows.jsonl").write_text(
                '{}\n{"status": "completed", "part1_exclusions": []}\n'
            )
            report = drive.span_result(
                receipt, 0, {"legs": ["L001"]}, world, world, {"WP5_TRACE": str(trace)}
            )
            self.assertEqual(report["verdict"], "NO_GO_MISSING_CAMPAIGN_PREFLIGHT")

    def test_candidate_is_held_when_previous_pin_unexpectedly_passes(self):
        args = SimpleNamespace(target="n1-timing", pin="1" * 40, control_pin="2" * 40,
                               expect_control="NO_GO_TIMING", repo=drive.ROOT, clock="real")
        with (patch.object(drive, "parse", return_value=args),
              patch.object(drive.sys, "platform", "darwin"),
              patch.object(drive, "resolve_pin", side_effect=[args.pin, args.control_pin]),
              patch.object(drive, "drive_n1", return_value={"verdict": "PASS"}) as run,
              patch("builtins.print") as report):
            self.assertEqual(drive.main(), 1)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[2], args.control_pin)
        self.assertEqual(json.loads(report.call_args.args[0])["verdict"], "NO_GO_CONTROL")

    def test_only_expected_control_failure_allows_candidate(self):
        args = SimpleNamespace(target="n1-timing", pin="1" * 40, control_pin="2" * 40,
                               expect_control="NO_GO_TIMING", repo=drive.ROOT, clock="real")
        with (patch.object(drive, "parse", return_value=args),
              patch.object(drive.sys, "platform", "darwin"),
              patch.object(drive, "resolve_pin", side_effect=[args.pin, args.control_pin]),
              patch.object(drive, "drive_n1", side_effect=[
                  {"verdict": "NO_GO_TIMING"}, {"verdict": "PASS"},
              ]) as run,
              patch("builtins.print") as report):
            self.assertEqual(drive.main(), 0)
        self.assertEqual([call.args[2] for call in run.call_args_list], [args.control_pin, args.pin])
        self.assertEqual(json.loads(report.call_args.args[0])["control"]["verdict"], "NO_GO_TIMING")


class ArtifactIntakeTests(TestCase):
    def test_cli_refuses_protected_or_untyped_files_before_open(self):
        with TemporaryDirectory() as tmp:
            world = Path(tmp).resolve()
            protected = world / "transcript.jsonl"
            kit = n1_edge.make_kit(n1_edge.schedule(n1_edge.MASTER_SEED, 1), {
                "commit": "1" * 40, "paths": {"scripts/fixture.py": "2" * 64},
            }, "3" * 64)
            protected.write_bytes(n1_edge.encode(n1_edge.validate_kit(kit)))
            link = world / "generate.py"
            link.symlink_to(protected)
            secret_dir = world / "Protected-TRANSCRIPT"
            secret_dir.mkdir()
            secret = secret_dir / "generate.py"
            secret.write_text("# WP5 synthetic canary")
            untyped = world / "other.py"
            untyped.write_text("# WP5 synthetic canary")
            program = """
import os, sys
from pathlib import Path
from scripts import pre_issue_drive as drive
from unittest.mock import patch

roots, args = sys.argv[1:5], sys.argv[5:]
def prevent(event, operands):
    if event != "open" or not isinstance(operands[0], (str, bytes)):
        return
    path = Path(os.fsdecode(operands[0]))
    if str(path) in roots or path.name in {Path(root).name for root in roots}:
        # Check reads only. The tool can write an allowed scratch generate.py.
        if operands[2] & os.O_ACCMODE == os.O_RDONLY:
            raise AssertionError("unauthorized artifact opened")
sys.addaudithook(prevent)
with patch.object(drive.sys, "platform", "darwin"):
    raise SystemExit(drive.main(args))
"""
            pin = drive.git(drive.ROOT, "rev-parse", "HEAD").strip()
            for options in (
                ("--synthetic-s0", "--mlx-generate", str(protected)),
                ("--kit", str(protected), "--mlx-generate", str(untyped)),
                ("--synthetic-s0", "--mlx-generate", str(link)),
                ("--synthetic-s0", "--mlx-generate", str(secret)),
                ("--synthetic-s0", "--mlx-generate", str(untyped)),
            ):
                with self.subTest(options=options):
                    result = subprocess.run([
                        sys.executable, "-B", "-c", program,
                        str(protected), str(link), str(secret), str(untyped),
                        "n1", "--pin", pin, *options,
                    ], cwd=drive.ROOT, capture_output=True, text=True, check=False)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["verdict"], "NO_GO_DRIVE")

    def test_kit_schedule_cannot_redirect_to_protected_bytes(self):
        with TemporaryDirectory() as tmp:
            world = Path(tmp).resolve()
            stage = world / "stage"
            stage.mkdir()
            roster = n1_edge.schedule(n1_edge.MASTER_SEED, 1)
            kit = n1_edge.make_kit(roster, {
                "commit": "1" * 40, "paths": {"scripts/fixture.py": "2" * 64},
            }, "3" * 64)
            raw = n1_edge.encode(kit)
            allowed = world / f"{kit['campaign_id']}-{n1_edge.digest(raw)}.json"
            allowed.write_bytes(raw)
            schedule_name = f"schedule-{kit['schedule_sha256']}.json"
            protected = world / "withheld"
            protected.mkdir()
            (world / schedule_name).symlink_to(protected / schedule_name)
            (protected / schedule_name).write_bytes(n1_edge.encode(roster))
            with patch.object(drive, "read_artifact", wraps=drive.read_artifact) as reader:
                with self.assertRaisesRegex(drive.DriveError, "protected N1 schedule"):
                    drive.stage_kit(allowed, stage)
            reader.assert_called_once_with(allowed)
            self.assertEqual(list(stage.iterdir()), [])

            sibling = world / schedule_name
            sibling.unlink()
            sibling.write_bytes(n1_edge.encode(roster))
            staged = drive.stage_kit(allowed, stage)
            self.assertEqual(staged.read_bytes(), raw)
            self.assertEqual((stage / schedule_name).read_bytes(), n1_edge.encode(roster))
            self.assertTrue(allowed.is_file())
            self.assertTrue(sibling.is_file())


class RosterEvidenceTests(TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.world = Path(scratch).resolve()
        self.checkout = self.world / "pin"
        self.span = self.world / "span"
        self.trace = self.world / "trace"
        self.span.mkdir()
        self.trace.mkdir()
        self.receipt = self.span / "runner_receipt.json"
        self.rows = self.span / n1_edge.ROWS_NAME
        self.env = {"WP5_TRACE": str(self.trace)}
        self.specs = n1_edge.schedule(n1_edge.MASTER_SEED, 1)["legs"]
        self.members = [n1_edge.run_row(spec, "completed") for spec in self.specs]
        for spec, member in zip(self.specs, self.members, strict=True):
            member["bundle"] = f"legs/{spec['leg_id']}/runtime/{member['run_id']}"
        ids = [spec["leg_id"] for spec in self.specs]
        fields = "schema kind span_id seq run_id model workload arm phase_cmd gap_ms_cmd".split()
        self.kit = {
            "span": 1, "legs": ids, "pin": "1" * 40, "kit_sha256": "2" * 64, "inputs_sha256": "3" * 64,
            "campaign_id": self.specs[0]["campaign_id"],
            "identities": [
                {"leg_id": spec["leg_id"], "spec_sha256": spec_sha256(spec),
                 "row": {key: row[key] for key in fields}}
                for spec, row in zip(self.specs, self.members, strict=True)
            ],
        }
        self.header = {
            "kind": "span", "span_id": "S1", "n1_pin": self.kit["pin"], "kit_sha256": self.kit["kit_sha256"],
            "close_status": "clean", "span_exclusion": None,
        }
        self.receipt.write_text(json.dumps({
            "rc": 0, "mock": False, "ended": {"synthetic": True}, "roster": ids,
            "legs": [{"leg_id": leg_id} for leg_id in ids],
            "kit": {"campaign_id": self.kit["campaign_id"], "frozen_commit": self.kit["pin"],
                    "sha256": self.kit["kit_sha256"]},
        }))

    def write_rows(self, members):
        self.rows.write_text("".join(json.dumps(row) + "\n" for row in [self.header, *members]))

    def verify(self):
        return drive.span_result(self.receipt, 0, self.kit, self.world, self.checkout, self.env)

    def write_trace(self, duplicate=False):
        (self.trace / "100.jsonl").write_text('["entry", "scripts/cadence_legs_runner.py run", 21, 31]\n')
        for i, (leg, row) in enumerate(zip(self.kit["identities"], self.members, strict=True)):
            path = self.span / "legs" / leg["leg_id"]
            out = path / "runtime"
            out.mkdir(parents=True, exist_ok=True)
            (out / "n1-row.json").write_text(json.dumps(row))
            if duplicate and i == len(self.members) - 1:
                path = self.span / "legs" / "L001"
                out = path / "runtime"
                leg = self.kit["identities"][0]
            (self.trace / f"{101 + i}.jsonl").write_text(
                json.dumps(["entry", str(self.checkout / "scripts/n1_leg_runtime.py"), 21, 31]) + "\n"
                + json.dumps(["leg_launch", 100, str(path / "leg_spec.json"), leg["spec_sha256"],
                              str(out), str(self.checkout / "n1-edge-inputs.json"),
                              self.kit["inputs_sha256"]]) + "\n"
            )

    def test_duplicate_rows_and_empty_trace_cannot_pass_s1(self):
        self.assertEqual(len(self.members), 72)
        self.write_rows([self.members[0]] * 72)
        self.assertEqual(self.verify()["verdict"], "NO_GO_ROSTER")

    def test_exact_rows_require_distinct_observed_leg_launches(self):
        self.write_rows(self.members)
        self.assertEqual(self.verify()["verdict"], "NO_GO_CHILD_COVERAGE")
        self.write_trace(duplicate=True)
        self.assertEqual(self.verify()["verdict"], "NO_GO_CHILD_COVERAGE")
        self.write_trace()
        self.assertEqual(self.verify()["verdict"], "PASS")

    def test_row_identity_must_match_kit_even_when_launches_are_complete(self):
        self.write_rows([dict(self.members[0], arm="substituted"), *self.members[1:]])
        self.write_trace()
        self.assertEqual(self.verify()["verdict"], "NO_GO_ROSTER")


class TimingEntryPointTests(TestCase):
    def test_pinned_mock_timing_runs_through_cli_under_portable_bootstrap(self):
        # CI can exercise the clone and actual pinned FakeClock probe without
        # Darwin. Only the process bootstrap/QoS witness is synthetic here.
        with TemporaryDirectory() as tmp:
            portable = Path(tmp).resolve()
            (portable / "sitecustomize.py").write_text("""
import json, os, sys
from pathlib import Path
trace = Path(os.environ["WP5_TRACE"])
(trace / f"{os.getpid()}.jsonl").write_text(json.dumps(["entry", sys.argv[0], 21, 31]) + "\\n")
""")
            original_env = drive.child_env

            def env(*args, **kwargs):
                result = original_env(*args, **kwargs)
                result["PYTHONPATH"] = os.pathsep.join((str(portable), result["PYTHONPATH"]))
                return result

            pin = drive.git(drive.ROOT, "rev-parse", "HEAD").strip()
            out = io.StringIO()
            with (patch.object(drive, "child_env", side_effect=env),
                  patch.object(drive.sys, "platform", "darwin"),
                  contextlib.redirect_stdout(out)):
                self.assertEqual(drive.main(["n1-timing", "--pin", pin, "--clock", "mock"]), 0, out.getvalue())
            report = json.loads(out.getvalue())
            self.assertEqual(report["pin"], pin)
            self.assertEqual(report["phase_waits"], 48)
            self.assertEqual(report["sync1000_gaps"], 12)
            self.assertEqual(report["verdict"], "PASS")


class TokenizerIdentityTests(TestCase):
    def test_device_standin_preserves_identity_refusals(self):
        from dataclasses import dataclass, replace

        from joulewise.adapters import mlx_runtime
        from joulewise.clock import FakeClock
        from joulewise.schemas import FailureReason, ModelConfig, QuantizationConfig
        from scripts.pre_issue_support import n1_hardware

        @dataclass(frozen=True)
        class Config:
            model: ModelConfig
            quantization: QuantizationConfig

        with TemporaryDirectory() as tmp:
            world = Path(tmp)
            original = world / "original"
            original.mkdir()
            (original / "tokenizer.json").write_text("synthetic canary")
            model = ModelConfig(name="synthetic", source=str(original), tokenizer_json_sha256="0" * 64,
                                chat_template_sha256="1" * 64)
            config = Config(model, QuantizationConfig(name="synthetic"))
            verifier = mlx_runtime._model_identity_pin_refusal
            self.assertEqual(verifier(config).failure_reason, FailureReason.MODEL_IDENTITY_MISMATCH)
            fake = SimpleNamespace(namespace=lambda *args: ({"stream_generate": object()}, None,
                                                           SimpleNamespace(argmax=object()), object()))
            clock = FakeClock(1000)
            fixture = world / "hardware-fixture"
            with (patch.dict(sys.modules, {"mlx_standin": fake}),
                  patch.dict(os.environ, {"WP5_MLX_GENERATE": str(world / "generate.py")}),
                  patch.object(mlx_runtime.MlxRuntimeAdapter, "prepare", mlx_runtime.MlxRuntimeAdapter.prepare),
                  patch.object(mlx_runtime.MlxRuntimeAdapter, "_memory_snapshot", return_value={})):
                n1_hardware.install_model({"workload": "D42"}, clock, clock.sleep,
                                          bound_model=model, fixture=fixture)
                self.assertIs(mlx_runtime._model_identity_pin_refusal, verifier)
                self.assertEqual(verifier(config).failure_reason, FailureReason.MODEL_IDENTITY_MISMATCH)
                adapter = mlx_runtime.MlxRuntimeAdapter(clock)
                for field in ("tokenizer_json_sha256", "chat_template_sha256"):
                    with self.subTest(field=field):
                        substituted = replace(config, model=replace(model, **{field: "2" * 64}))
                        self.assertEqual(adapter.prepare(substituted).failure_reason,
                                         FailureReason.MODEL_IDENTITY_MISMATCH)
                self.assertTrue(adapter.prepare(config).ok)
                tokenizer_fixture = fixture / "tokenizer.json"
                original_fixture = tokenizer_fixture.read_bytes()
                tokenizer_fixture.write_text("synthetic mismatch")
                self.assertEqual(adapter.prepare(config).failure_reason, FailureReason.MODEL_IDENTITY_MISMATCH)
                tokenizer_fixture.write_bytes(original_fixture)
                (fixture / "tokenizer_config.json").write_text('{"chat_template": "synthetic mismatch"}')
                self.assertEqual(adapter.prepare(config).failure_reason, FailureReason.MODEL_IDENTITY_MISMATCH)
