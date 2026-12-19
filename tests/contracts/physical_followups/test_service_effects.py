"""Behavior at the service boundary, with inert process and transport seams."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import errno
import io
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import magistrate_watchdog as wd, quiet_interlock as quiet
from tests import test_magistrate_watchdog as fake
from tests.contracts.physical_followups import test_interlock as store


class ServiceEffects(unittest.TestCase):
    def setUp(self):
        self.case = fake.TerminalWindowReleaseTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.addCleanup(self.case.tearDown)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.h = self.case.harness
        self.assertIs(type(self.h.processes), fake.FakeProcessTable)
        self.storage = self.h.storage
        self.root = self.storage.root
        self.root.mkdir(mode=0o700)
        self.lock = self.root / "watchdog.lock"
        self.lock.touch(mode=0o600)
        self.proof = self.root / "quiet-provision.commit"
        quiet.provision(self.root, store.SHA, store.PIN)
        self.stack.enter_context(patch.multiple(
            wd, PRODUCTION_CUSTODY=self.root, INSTALLED_SERVICE=self.root / "plist",
            CANONICAL_REPO=self.root / "repo"))
        self.stack.enter_context(patch.object(wd, "real_dependencies", return_value=self.h.deps))
        self.stack.enter_context(patch.object(wd, "current_boot_id", return_value=store.BOOT))
        self.stack.enter_context(patch.object(wd.os, "kill", side_effect=AssertionError))
        self.fork = self.stack.enter_context(patch.object(wd.os, "fork", return_value=123))
        self.run = self.stack.enter_context(patch.object(wd.subprocess, "run", side_effect=AssertionError))

    def service(self):
        self.storage.permit = self.stack.enter_context(quiet.service(self.root))
        return self.storage.permit

    def tick(self, *options):
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            return wd.main(["tick", "--custody-root", str(self.root), *options])

    def test_read_error_is_terminal_even_when_later_inspection_would_pass(self):
        with quiet.service(self.root) as permit:
            with patch.object(os, "pread", side_effect=OSError(errno.EIO, "one failure")):
                self.assertFalse(permit.valid())
            self.assertFalse(permit.valid())
        with quiet.service(self.root) as fresh:
            self.assertTrue(fresh.valid())
            self.assertFalse(permit.valid())
            self.assertFalse(fresh.valid(self.root / "other"))
            self.assertFalse(fresh.valid())

    def test_one_failed_read_cannot_skip_stop_then_launch(self):
        probe = wd._probe_remote_stop
        pread = os.pread
        failed = []

        def once(*args):
            if not failed:
                failed.append(True)
                raise OSError(errno.EIO, "one read")
            return pread(*args)

        def transient(*args, **kwargs):
            with patch.object(os, "pread", side_effect=once):
                return probe(*args, **kwargs)

        with patch.object(wd, "_probe_remote_stop", side_effect=transient), patch.object(
                self.h.deps, "git_probe", return_value=wd.StopObservation("STOPPED", "stop")) as stop:
            rc = self.tick()
        self.assertEqual(failed, [True])
        stop.assert_not_called()
        self.fork.assert_not_called()
        self.assertEqual(rc, 3)
        self.assertFalse((self.root / "state.json").exists())

    def test_loss_during_last_plan_read_suppresses_transport_in_dry_run(self):
        self.h.deps.git_probe = wd.remote_stop_probe
        self.run.side_effect = None
        self.run.return_value = wd.subprocess.CompletedProcess([], 1, "", "")
        load = wd.load_plans
        seen = []

        def damaged(*args, **kwargs):
            result = load(*args, **kwargs)
            seen.append(True)
            if len(seen) == 2:
                self.proof.chmod(0o600)
            return result

        with patch.object(wd, "load_plans", side_effect=damaged):
            rc = self.tick("--dry-run")
        self.assertGreaterEqual(len(seen), 2)
        self.run.assert_not_called()
        self.fork.assert_not_called()
        self.assertEqual(rc, 3)

    def test_night_writer_is_guarded_after_process_read(self):
        plan = self.case.write_hazard_plan(
            t0=self.case.base.timestamp() - wd.LAUNCH_LIVENESS_S - 60)
        path = Path(plan.custody_root) / "night" / wd.LAUNCH_ABANDONED_NAME

        def damaged():
            self.proof.chmod(0o600)
            return []

        with patch.object(self.h.processes, "snapshot", side_effect=damaged) as snapshot:
            self.assertEqual(self.tick(), 3)
        self.assertTrue(snapshot.called)
        self.assertFalse(path.exists())
        self.fork.assert_not_called()

    def test_valid_night_write_still_records_abandonment(self):
        plan = self.case.write_hazard_plan(
            t0=self.case.base.timestamp() - wd.LAUNCH_LIVENESS_S - 60)
        path = Path(plan.custody_root) / "night" / wd.LAUNCH_ABANDONED_NAME
        self.assertEqual(self.tick(), 0)
        self.assertTrue(path.is_file())

    def test_existing_request_is_no_waiver(self):
        self.service()
        plan = self.case.make_plan(t0=self.case.base.timestamp() + wd.TERM_LEAD_S)
        resident = self.case.supervisor(plan)
        resident._write_request(plan, self.case.base, reason="synthetic")
        self.proof.chmod(0o600)
        with self.assertRaises(quiet.Hold):
            resident.step()
        self.assertEqual(self.h.processes.signals, [])
        self.assertFalse((self.root / "events.jsonl").exists())

    def test_hold_between_two_process_actions(self):
        self.service()
        plan = self.case.make_plan(t0=self.case.base.timestamp() + wd.TERM_LEAD_S)
        resident = self.case.supervisor(plan)
        self.h.processes.rows.append(wd.ProcessInfo(201, resident.child.pid, "other", "synthetic"))
        resident._write_request(plan, self.case.base, reason="synthetic")
        actions = []

        def damaged(pid, signum):
            actions.append(pid)
            self.proof.chmod(0o600)

        with patch.object(self.h.processes, "send_signal", side_effect=damaged):
            with self.assertRaises(quiet.Hold):
                resident.step()
        self.assertEqual(len(actions), 1)

    def test_storage_and_adoption_cannot_run_unlocked(self):
        with quiet.service(self.root) as self.storage.permit:
            self.case.write_live_lock()
        self.storage.permit = None
        self.h.processes.rows = [wd.ProcessInfo(100, 99, "token-a", "synthetic")]
        with self.assertRaises(quiet.Hold):
            wd.adopt_session(self.storage, self.h.deps, wd.initial_state())
        self.assertFalse((self.root / "events.jsonl").exists())

    def test_unpermitted_write_refuses_even_when_not_reserved(self):
        with self.assertRaises(quiet.Hold):
            self.storage.atomic_json(self.root / "state.json", {})
        self.assertFalse((self.root / "state.json").exists())

    def test_rehearsal_mutex_cannot_create_production_lock(self):
        self.lock.unlink()
        with self.assertRaises(quiet.Hold):
            with wd.service_lock(self.storage):
                pass
        self.assertFalse(self.lock.exists())
