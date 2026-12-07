"""Synthetic regression coverage for the pre-issue drive."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scripts import pre_issue_drive as drive


class AlignRefusalTests(TestCase):
    def test_refusal_uses_pin_metadata_without_any_prepare_or_protected_read(self):
        with TemporaryDirectory() as temporary:
            repo = Path(temporary)
            pin = "1" * 40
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
    if event == "open" and isinstance(args[0], (str, bytes)) and os.fsdecode(args[0]) == guarded:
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
                    self.git(repo, "init", "-q")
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
                    self.assertEqual(report["entry_points"], [
                        {"entry": entry, "status": "NOT_RUN"} for entry in drive.ALIGN_CHILDREN
                    ])

    @staticmethod
    def git(repo, *args):
        return subprocess.check_output(
            [drive.GIT, "-C", str(repo), "-c", "core.hooksPath=/dev/null",
             "-c", "user.name=WP5 Fixture", "-c", "user.email=wp5@example.invalid", *args],
            text=True,
        )


class ControlTests(TestCase):
    def test_candidate_is_held_when_previous_pin_unexpectedly_passes(self):
        args = SimpleNamespace(target="n1-timing", pin="1" * 40, control_pin="2" * 40,
                               expect_control="NO_GO_TIMING", repo=drive.ROOT)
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
                               expect_control="NO_GO_TIMING", repo=drive.ROOT)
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
