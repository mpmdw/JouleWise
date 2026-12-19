"""Inert trials of interrupted starts, terminal custody loss and nested effects."""

from contextlib import redirect_stderr, redirect_stdout, suppress
import io
import json
import os
from unittest import TestCase
from unittest.mock import patch

from scripts import magistrate_watchdog as wd, quiet_interlock as quiet
from tests.contracts.physical_followups import test_interlock as store
from tests.contracts.physical_followups import test_service_effects as fixtures


class ServiceRecovery(TestCase):
    def setUp(self):
        f = self.f = fixtures.ServiceEffects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.storage, self.h = f.storage, f.h
        self.marker = f.root / "magistrate.lock"
        f.stack.enter_context(patch.multiple(
            wd, render_prompt=lambda *a: "synthetic",
            resolve_session_binary=lambda *a: f.root / "fixture",
            session_argv=lambda *a: ("fixture",)))
        self.popen = f.stack.enter_context(patch.object(
            wd.subprocess, "Popen", return_value=self.h.child))
        self.h.processes.rows = [wd.ProcessInfo(self.h.child.pid, 1, "created", "fixture")]

    def test_child_may_outlive_the_starting_supervisor(self):
        spawn = self.h.deps.spawn

        def interrupted(*args):
            child = spawn(*args)
            self.storage.permit.revoke()
            return child

        with quiet.service(self.f.root) as self.storage.permit:
            self.h.deps.spawn = interrupted
            self.assertIsNone(wd.start_session_guarded(
                self.storage, self.h.deps, wd.initial_state()))
        self.assertEqual(len(self.h.spawn_calls), 1)
        original = self.marker.read_bytes()
        self.assertEqual(json.loads(original)["status"], "STARTING")
        # A new valid permit and the absence of the old supervisor do not
        # establish that no session was born. Never signal or retry this way.
        with patch.object(self.h.deps, "git_probe", return_value=self.h.stop) as probe:
            self.assertEqual(self.f.tick(), 3)
        self.assertEqual(self.marker.read_bytes(), original)
        self.assertFalse((self.f.root / "state.json").exists())
        self.assertEqual(self.h.processes.signals, [])
        self.f.fork.assert_not_called()
        probe.assert_not_called()

    def test_partial_starts_cannot_be_cleared_by_a_clean_tick(self):
        for data in (b"", b"{", b"{}", b'{"status":"STARTING"}'):
            with self.subTest(data=data):
                self.marker.write_bytes(data)
                self.assertEqual(self.f.tick(), 3)
                self.assertEqual(self.marker.read_bytes(), data)
                self.f.fork.assert_not_called()

    def test_active_identity_can_still_be_adopted(self):
        with quiet.service(self.f.root) as self.storage.permit:
            self.assertIsNotNone(wd.start_session_guarded(
                self.storage, self.h.deps, wd.initial_state()))
        self.assertEqual(json.loads(self.marker.read_bytes())["status"], "ACTIVE")
        with quiet.service(self.f.root) as self.storage.permit:
            decision = wd.tick(self.storage, self.h.deps)
        self.assertTrue(decision.adopt)
        self.assertFalse(decision.launch)
        self.assertEqual(len(self.h.spawn_calls), 1)

    def test_indeterminate_spawn_exception_keeps_the_marker(self):
        self.f.service()
        with patch.object(self.h.deps, "spawn", side_effect=OSError("unknown result")):
            with suppress(quiet.Hold):
                wd.start_session_guarded(self.storage, self.h.deps, wd.initial_state())
        self.assertTrue(self.marker.exists())
        self.assertEqual(json.loads(self.marker.read_bytes())["status"], "STARTING")
        self.assertFalse((self.f.root / "state.json").exists())

    def test_loss_between_log_opens_prevents_further_effects(self):
        self.f.service()
        opened = []

        def log(path):
            opened.append(io.BytesIO())
            self.storage.permit.revoke()
            return opened[-1]

        self.h.deps.spawn = wd.real_spawn
        with patch.object(self.storage, "open_append_file", side_effect=log):
            self.assertIsNone(wd.start_session_guarded(
                self.storage, self.h.deps, wd.initial_state()))
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed)
        self.popen.assert_not_called()

    def test_loss_during_first_descriptor_open_stops_before_second_log(self):
        self.f.service()
        original = wd.os.open
        opened = []

        def lose_after_open(name, *args, **kwargs):
            descriptor = original(name, *args, **kwargs)
            if str(name).endswith((".stream.jsonl", ".stderr.log")):
                opened.append((name, descriptor))
                self.storage.permit.revoke()
            return descriptor

        self.h.deps.spawn = wd.real_spawn
        with patch.object(wd.os, "open", side_effect=lose_after_open):
            self.assertIsNone(wd.start_session_guarded(
                self.storage, self.h.deps, wd.initial_state()))
        self.assertEqual(len(opened), 1)
        name, descriptor = opened[0]
        self.assertTrue(str(name).endswith(".stream.jsonl"))
        with self.assertRaises(OSError):
            wd.os.fstat(descriptor)
        self.popen.assert_not_called()
        self.assertEqual(json.loads(self.marker.read_bytes())["status"], "STARTING")

    def test_aliased_second_log_does_not_reach_synthetic_child(self):
        self.f.service()
        stdout = self.f.root / "out.log"
        stderr = self.f.root / "err.log"
        stderr.symlink_to(self.f.lock)
        original = self.f.lock.read_bytes()
        with self.assertRaises((RuntimeError, OSError)):
            wd.real_spawn(("fixture",), self.f.root, stdout, stderr, storage=self.storage)
        self.popen.assert_not_called()
        self.assertEqual(self.f.lock.read_bytes(), original)
        self.assertTrue(stderr.is_symlink())

    def test_normal_log_open_still_reaches_synthetic_child(self):
        self.f.service()
        self.h.deps.spawn = wd.real_spawn
        self.assertIsNotNone(wd.start_session_guarded(
            self.storage, self.h.deps, wd.initial_state()))
        self.popen.assert_called_once()

    def test_lost_before_boot_identity_probe(self):
        p = self.f.service()
        state = dict(wd.initial_state(), next_eligible_monotonic=self.h.clock.mono + 9,
                     backoff_boot_id=store.BOOT)

        def lost():
            p.revoke()
            return self.h.clock.mono

        with patch.object(self.h.deps, "monotonic", side_effect=lost):
            with self.assertRaises(quiet.Hold):
                wd.decide(self.storage, self.h.deps, state)
        wd.current_boot_id.assert_not_called()
        with self.assertRaises(quiet.Hold):
            wd.apply_backoff(self.storage, state, self.f.case.base, self.h.clock.mono,
                             "generic_error", "test")
        wd.current_boot_id.assert_not_called()

    def test_cli_reports_custody_loss_on_first_check(self):
        err = io.StringIO()
        with patch.object(quiet.ServicePermit, "valid", return_value=False), redirect_stderr(err):
            rc = wd.main(["tick", "--custody-root", str(self.f.root)])
        self.assertEqual(rc, 3)
        self.assertIn("service interlock", err.getvalue())
        self.f.fork.assert_not_called()

    def test_cli_reports_custody_loss_after_state_publication(self):
        original = wd.Storage.atomic_json

        def published(storage, path, data):
            original(storage, path, data)
            if path.name == "state.json":
                storage.permit.revoke()

        with patch.object(wd.Storage, "atomic_json", published):
            self.assertEqual(self.f.tick(), 3)
        self.assertTrue((self.f.root / "state.json").exists())
        self.f.fork.assert_not_called()

    def test_plan_read_loss_never_returns_a_clear_launch_fence(self):
        p = self.f.service()
        original = wd.load_plans

        def plans(*args, **kwargs):
            result = original(*args, **kwargs)
            p.revoke()
            return result

        with patch.object(wd, "load_plans", plans), self.assertRaises(quiet.Hold):
            wd._launch_fence(self.storage, self.h.deps, wd.initial_state())

    def test_lost_remote_status_cannot_yield_an_adoption_or_a_fallback(self):
        p = self.f.service()
        self.marker.write_text(json.dumps({
            "schema": wd.LOCK_SCHEMA, "status": "ACTIVE", "pid": self.h.child.pid,
            "start_time": "created", "activation_id": "example",
        }))

        def lost():
            p.revoke()
            return self.h.stop

        with patch.object(self.h.deps, "git_probe", side_effect=lost) as check:
            with self.assertRaises(quiet.Hold):
                wd.decide(self.storage, self.h.deps, wd.initial_state())
        check.assert_called_once()

    def test_lost_during_census_never_returns_substitute_decision(self):
        p = self.f.service()
        self.marker.write_text(json.dumps({
            "schema": wd.LOCK_SCHEMA, "status": "ACTIVE", "pid": self.h.child.pid,
            "start_time": "created", "activation_id": "example",
        }))

        def lost():
            p.revoke()
            return []

        with patch.object(self.h.processes, "snapshot", side_effect=lost) as snapshot:
            with self.assertRaises(quiet.Hold):
                wd.decide(self.storage, self.h.deps, wd.initial_state())
        snapshot.assert_called_once()

    def test_unbound_commands_do_not_cross_a_reservation(self):
        quiet.reserve(self.f.root, store.SHA, lambda: quiet.Admission(
            store.BOOT, "2" * 64, store.T0, 500, store.END),
            expected_commitment=store.PIN, expected_uid=os.geteuid())
        success = wd.subprocess.CompletedProcess([], 0, "value", "")
        self.f.run.side_effect = None
        self.f.run.return_value = success
        self.h.processes.rows = [wd.ProcessInfo(100, 1, "record", "fixture")]
        self.h.processes.exit_on_term = True
        inventory = {"owned": [{"pid": 100, "start_time": "record"}], "interactive_pid": 100}
        blocked = (
            wd.production_census, wd.production_driver_probe,
            lambda: wd.version_probe(self.f.root / "synthetic"),
            lambda: wd.real_spawn(("fake",), self.f.root, self.f.root / "out", self.f.root / "err"),
            lambda: wd.reap_handoff(inventory, self.h.processes, lambda: None,
                                    sleep=self.h.deps.sleep, monotonic=self.h.deps.monotonic),
        )
        with patch.object(wd, "make_probes", return_value=()), patch.object(
                wd, "agent_census", return_value=(self.h.census, None)) as census, patch.object(
                wd, "_probe_runner", return_value=self.h.census) as driver:
            for index, operation in enumerate(blocked):
                with self.subTest(index=index), self.assertRaises(quiet.Hold):
                    operation()
        census.assert_not_called()
        driver.assert_not_called()
        self.f.run.assert_not_called()
        self.popen.assert_not_called()
        self.assertFalse((self.f.root / "out").exists())
        self.assertFalse((self.f.root / "err").exists())
        self.assertEqual(self.h.processes.signals, [])

    def test_inventory_only_is_still_available_during_reservation(self):
        quiet.reserve(self.f.root, store.SHA, lambda: quiet.Admission(
            store.BOOT, "2" * 64, store.T0, 500, store.END),
            expected_commitment=store.PIN, expected_uid=os.geteuid())
        with redirect_stdout(io.StringIO()), patch.object(
                wd.RealProcessTable, "snapshot", return_value=[]) as snapshot:
            self.assertEqual(wd.main(["handoff-daemons"]), 0)
        snapshot.assert_called_once_with()
        self.f.run.assert_not_called()
        self.f.fork.assert_not_called()
