"""Safety contracts at the actual watchdog entry and the service flock."""

from __future__ import annotations

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import replace
import fcntl
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import magistrate_watchdog as wd

try:
    from scripts import quiet_interlock as gate
except ImportError:
    gate = None

BOOT = "10101010-1010-4010-8010-101010101010"
SHA = "1" * 64
OPEN = bytes(range(32))
PIN = hashlib.sha256(OPEN).hexdigest()
T0 = 1_797_700_000_000_000_000
DURATION = 11_570_000_000_000
END = T0 + DURATION


class LockedStore(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.lock = self.root / "watchdog.lock"
        self.lock.touch(mode=0o600)
        self.peer = self.root / "quiet-owner.log"
        self.enterContext(mock.patch.object(wd, "CANONICAL_REPO", self.root))
        self.enterContext(mock.patch.object(wd, "PRODUCTION_CUSTODY", self.root, create=True))
        self.enterContext(mock.patch.object(wd, "real_dependencies", return_value=object()))

    def tick(self, *, allowed=False, alternate=False, dry=False):
        root = self.root / "other" if alternate else self.root
        args = ["tick", "--custody-root", str(root)]
        if dry:
            args.append("--dry-run")
        with mock.patch.object(wd, "tick", return_value=wd.Decision("IDLE", "stub")) as tick, \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            wd.main(args)
            self.assertEqual(tick.call_count, int(allowed))

    def prepare(self):
        self.assertIsNotNone(gate, "missing durable interlock")
        gate.provision(self.root, SHA, PIN)

    def admit(self):
        return gate.Admission(BOOT, "2" * 64, T0, 500, END)

    def test_no_enrollment_around_unresolved_service_marker(self):
        (self.root / "magistrate.lock").write_bytes(b'{"status":"STARTING"}')
        with self.assertRaises(gate.Hold):
            self.prepare()
        self.assertFalse(self.peer.exists())
        self.assertEqual(self.lock.read_bytes(), b"")

    def test_reservation_requires_absence_before_admission(self):
        self.prepare()
        marker = self.root / "magistrate.lock"
        original = self.lock.read_bytes()
        for raw in (b"", b'{"status":"ACTIVE"}', b'{"status":"STARTING"}'):
            with self.subTest(raw=raw):
                marker.write_bytes(raw)
                with self.assertRaises(gate.Hold):
                    gate.reserve(self.root, SHA, lambda: self.fail("admitted with marker"))
                self.assertEqual(self.lock.read_bytes(), original)
                self.assertEqual(marker.read_bytes(), raw)
        marker.unlink()
        marker.symlink_to(self.root / "absent")
        with self.assertRaises(gate.Hold):
            self.reserve()
        self.assertEqual(self.lock.read_bytes(), original)

    def test_marker_appearing_during_admission_refuses_reservation(self):
        self.prepare()
        original = self.lock.read_bytes()

        def appearing():
            (self.root / "magistrate.lock").touch()
            return self.admit()

        with self.assertRaises(gate.Hold):
            gate.reserve(self.root, SHA, appearing)
        self.assertEqual(self.lock.read_bytes(), original)
        self.assertEqual(self.peer.read_bytes(), original)

    def safe(self, reservation):
        return gate.Clearance(reservation.digest, BOOT, "3" * 64, "4" * 64,
                              END, 500 + DURATION, OPEN)

    def reserve(self):
        return gate.reserve(self.root, SHA, self.admit)

    def test_new_install_does_not_invent_idle(self):
        for alternate in (True, False):
            for dry in (False, True):
                with self.subTest(alternate=alternate, dry=dry):
                    self.tick(alternate=alternate, dry=dry)
        self.assertFalse(self.peer.exists())
        self.assertEqual(self.lock.read_bytes(), b"")

    def test_zero_probes_and_no_adoption_on_missing_lock(self):
        self.lock.unlink()
        self.tick()
        self.assertFalse(self.lock.exists())

    def test_success_is_spent_forever(self):
        self.prepare()
        self.tick(allowed=True)
        self.tick(allowed=True, dry=True)
        hold = self.reserve()
        self.assertEqual(hold.admission, self.admit())
        self.assertEqual(hold.owner_pid, os.getpid())
        self.assertNotIn(OPEN.hex().encode(), self.lock.read_bytes())
        for dry in (True, False):
            self.tick(dry=dry)
            self.tick(dry=dry, alternate=True)
        with self.assertRaises(gate.Hold):
            self.reserve()
        gate.resolve(self.root, SHA, self.safe)
        self.tick(allowed=True)
        with self.assertRaises(gate.Hold):
            gate.resolve(self.root, SHA, self.safe)
        with self.assertRaises(gate.Hold):
            self.reserve()
        with self.assertRaises(gate.Hold):
            self.prepare()
        self.assertEqual(self.lock.read_bytes(), self.peer.read_bytes())

    def test_resolver_must_verify_exact_reservation_after_both_clocks(self):
        self.prepare()
        self.reserve()
        before = self.lock.read_bytes()
        for field, change in (
            ("reservation_sha256", "f" * 64), ("boot", BOOT.replace("1", "2")),
            ("opening", bytes(32)), ("terminal_sha256", None), ("recovery_sha256", ""),
            ("wall_ns", END - 1), ("monotonic_ns", 499 + DURATION), ("wall_ns", True),
        ):
            with self.subTest(field=field):
                with self.assertRaises(gate.Hold):
                    gate.resolve(self.root, SHA, lambda r: replace(self.safe(r), **{field: change}))
                self.tick()
                self.assertEqual(self.lock.read_bytes(), before)
        for invalid in (True, {}, None):
            with self.assertRaises(gate.Hold):
                gate.resolve(self.root, SHA, lambda r: invalid)
        with self.assertRaises(gate.Hold):
            gate.resolve(self.root, "b" * 64, self.safe)
        self.tick()

    def test_invalid_intent_never_becomes_approval(self):
        self.prepare()
        before = self.lock.read_bytes()
        for field, change in (
            ("boot", "no-boot"), ("evidence_sha256", "?" * 64),
            ("wall_ns", END), ("monotonic_ns", False), ("end_ns", float("nan")),
        ):
            with self.assertRaises(gate.Hold):
                gate.reserve(self.root, SHA, lambda: replace(self.admit(), **{field: change}))
        with self.assertRaises(gate.Hold):
            gate.reserve(self.root, "9" * 64, self.admit)
        with self.assertRaises(gate.Hold):
            gate.reserve(self.root, SHA, lambda: True)
        self.assertEqual(self.lock.read_bytes(), before)

    def test_controller_and_real_process_exclude_one_another(self):
        self.prepare()
        with self.lock.open("rb") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(gate.Hold):
                gate.reserve(self.root, SHA, lambda: self.fail("admitted while busy"))
            self.tick(dry=True)
            self.tick()
        def verify():
            out = subprocess.run([
                sys.executable, "-IB", "-c",
                "import fcntl,sys\nf=open(sys.argv[1])\n"
                "try: fcntl.flock(f, fcntl.LOCK_EX|fcntl.LOCK_NB)\n"
                "except BlockingIOError: sys.exit(10)\n", str(self.lock),
            ], capture_output=True, check=False)
            self.assertEqual(out.returncode, 10, out.stderr)
            return self.admit()
        gate.reserve(self.root, SHA, verify)
        self.tick()

    def test_fork_survivor_keeps_service_lock(self):
        self.prepare()
        with ExitStack() as scope:
            pid = None
            def fork_simulator(*args, **kwargs):
                nonlocal pid
                # Inherit this very lock through fork as the real supervisor does.
                read, write = os.pipe()
                scope.callback(os.close, write)
                pid = os.fork()
                if pid == 0:
                    os.close(write)
                    os.read(read, 1)
                    os._exit(0)
                os.close(read)
                return wd.Decision("IDLE", str(pid))
            with mock.patch.object(wd, "tick", side_effect=fork_simulator) as tick:
                wd.main(["tick", "--custody-root", str(self.root)])
                tick.assert_called_once()
            try:
                with self.assertRaises(gate.Hold):
                    self.reserve()
            finally:
                scope.close()
                os.waitpid(pid, 0)
        self.reserve()
        self.tick()

    def test_mirror_damage_and_replay_stay_fenced(self):
        self.prepare()
        ready = self.peer.read_bytes()
        self.reserve()
        committed = self.lock.read_bytes()
        for damaged in (ready, committed[:-1], committed*2, b"{}", b"", b"x" * 65537):
            self.peer.write_bytes(damaged)
            self.tick()
            self.tick(dry=True)
        # Keep the unlinked file open so its ID cannot be recycled by the
        # temporary filesystem between unlink and the replacement.
        self.enterContext(self.peer.open("rb"))
        self.peer.unlink()
        self.tick()
        self.peer.write_bytes(committed)
        self.peer.chmod(0o600)
        with self.assertRaises(gate.Hold):
            gate.resolve(self.root, SHA, self.safe)
        self.tick()

    def test_changed_filesystem_identity_requires_supervised_recovery(self):
        self.prepare()
        original = gate._Store.identity
        for key in ("device", "directory"):
            def changed(store, key=key):
                values = original(store)
                values[key] += 1
                return values

            with self.subTest(key=key), mock.patch.object(gate._Store, "identity", changed):
                self.tick()
                self.tick(dry=True)
                with self.assertRaises(gate.Hold):
                    self.reserve()
        self.tick(allowed=True)
        self.reserve()
        with mock.patch.object(gate._Store, "identity", changed), self.assertRaises(gate.Hold):
            gate.resolve(self.root, SHA, self.safe)
        self.tick()

    def test_valid_looking_aliases_and_permissive_files_are_held(self):
        self.prepare()
        self.peer.chmod(0o644)
        self.tick()
        self.peer.chmod(0o600)
        alias = self.root / "alias"
        os.link(self.peer, alias)
        self.tick()
        alias.unlink()
        self.lock.rename(alias)
        self.lock.symlink_to(alias)
        self.tick()
        with self.assertRaises(gate.Hold):
            self.reserve()

    def test_torn_persistence_never_allows_an_arm(self):
        self.prepare()
        with mock.patch.object(gate, "_sync_data", side_effect=OSError("fault")):
            with self.assertRaises(gate.Hold):
                self.reserve()
        self.tick()
        with self.assertRaises(gate.Hold):
            self.reserve()

    def test_checked_again_on_remote_and_child_edges(self):
        self.prepare()
        self.reserve()
        storage = wd.Storage(self.root)
        deps = mock.Mock()
        self.assertFalse(wd._remote_probe_allowed(storage, deps, {}))
        self.assertIsNotNone(wd._launch_fence(storage, deps, {}))
        wd.start_session(storage, deps, {})
        deps.version_probe.assert_not_called()
        deps.spawn.assert_not_called()
        deps.git_probe.assert_not_called()

    def test_installation_rejects_shadow_root_and_announces_corruption(self):
        out = io.StringIO()
        with mock.patch.object(wd, "tick") as tick, redirect_stderr(out):
            rc = wd.main(["tick", "--custody-root", str(self.root)])
            self.assertNotEqual(rc, 0)
            self.assertIn("interlock", out.getvalue())
            self.prepare()
            with mock.patch.dict(os.environ, {wd.CUSTODY_ROOT_ENV: str(self.root / "alt")}):
                self.assertNotEqual(wd.main([]), 0)
            tick.assert_not_called()
        self.assertFalse((self.root / "alt").exists())

    def test_unlocked_permit_cannot_be_reused(self):
        self.prepare()
        with gate.service(self.root) as permit:
            self.assertTrue(permit.valid())
        self.assertFalse(permit.valid())
        with gate.service(self.root) as current:
            self.assertTrue(current.valid())
            self.assertFalse(permit.valid())

    def test_tick_dry_run_and_child_share_the_actual_flock(self):
        self.prepare()
        def during_tick(storage, deps, **kwargs):
            self.assertFalse(wd._quiet_hold(storage))
            with self.assertRaises(gate.Hold):
                self.reserve()
            return wd.Decision("IDLE", "stub")
        with mock.patch.object(wd, "tick", side_effect=during_tick) as tick, \
             redirect_stdout(io.StringIO()):
            for suffix in (["--dry-run"], []):
                self.assertEqual(0, wd.main(["tick", "--custody-root", str(self.root), *suffix]))
            self.assertEqual(tick.call_count, 2)
        self.reserve()
        self.tick()

    def test_crash_after_durable_intent_remains_fenced(self):
        self.prepare()
        source = (
            "import os,sys,pathlib\n"
            "from scripts import quiet_interlock as g\n"
            "g.reserve(pathlib.Path(sys.argv[1]), sys.argv[2], lambda: g.Admission("
            f"{BOOT!r}, '2'*64, {T0}, 500, {END}))\n"
            "os._exit(27)\n"
        )
        result = subprocess.run([sys.executable, "-B", "-c", source, str(self.root), SHA],
                                cwd=Path(wd.__file__).resolve().parents[1], capture_output=True)
        self.assertEqual(result.returncode, 27, result.stderr)
        for synthetic_now in (0, 10**12):
            with mock.patch.object(wd.time, "time", return_value=synthetic_now), \
                 mock.patch.object(wd, "current_boot_id", return_value="different"):
                self.tick()
                self.tick(dry=True)
        with self.assertRaises(gate.Hold):
            self.reserve()

    def test_torn_resolution_and_unknown_paths_permanently_hold(self):
        self.prepare()
        self.reserve()
        with mock.patch.object(gate, "_sync_data", side_effect=OSError("sync")):
            with self.assertRaises(gate.Hold):
                gate.resolve(self.root, SHA, self.safe)
        self.tick()
        with self.assertRaises(gate.Hold):
            gate.resolve(self.root, SHA, self.safe)
        link = self.root / "loop"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(gate.Hold):
            with gate.service(link):
                self.fail("accepted linked parent")

    def test_visible_but_unsynced_records_are_not_a_grant(self):
        for step in range(3):
            for fault in ("directory", "primary", "peer", "proof", "publish"):
                with self.subTest(step=step, fault=fault):
                    directory = self.root / f"case-{step}-{fault}"
                    directory.mkdir()
                    (directory / "watchdog.lock").touch(mode=0o600)
                    actions = (lambda: gate.provision(directory, SHA, PIN),
                               lambda: gate.reserve(directory, SHA, self.admit),
                               lambda: gate.resolve(directory, SHA, self.safe))
                    for previous in actions[:step]:
                        previous()
                    original = gate._sync_data
                    count = 0

                    def sync(fd):
                        nonlocal count
                        count += 1
                        if ("primary", "peer", "proof")[count - 1] == fault:
                            raise OSError("injected persistence failure")
                        original(fd)

                    with ExitStack() as stack:
                        if fault == "directory":
                            stack.enter_context(mock.patch.object(os, "fsync", side_effect=OSError("name")))
                        if fault == "publish":
                            stack.enter_context(mock.patch.object(os, "fchmod", side_effect=OSError("publish")))
                        stack.enter_context(mock.patch.object(gate, "_sync_data", side_effect=sync))
                        with self.assertRaises(gate.Hold):
                            actions[step]()
                    with self.assertRaises(gate.Hold):
                        with gate.service(directory):
                            self.fail("uncertain commit authorizes service")
                    with self.assertRaises(gate.Hold):
                        gate.reserve(directory, SHA, self.admit)
                    with (mock.patch.object(wd, "PRODUCTION_CUSTODY", directory),
                          mock.patch.object(wd, "tick") as tick,
                          redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
                        for mode in ([], ["--dry-run"]):
                            wd.main(["tick", "--custody-root", str(directory), *mode])
                        tick.assert_not_called()

    def test_interruption_before_publication_and_no_double_rollback(self):
        self.prepare()
        initial = self.peer.read_bytes()
        self.reserve()
        with mock.patch.object(os, "fchmod", side_effect=SystemExit(91)):
            with self.assertRaises(SystemExit):
                gate.resolve(self.root, SHA, self.safe)
        self.assertEqual(self.lock.read_bytes(), self.peer.read_bytes())
        self.tick()
        for path in (self.lock, self.peer):
            path.write_bytes(initial)
        self.tick()
        with self.assertRaises(gate.Hold):
            self.reserve()

    def test_commit_damage_invalidates_active_permit(self):
        self.prepare()
        proof = self.root / "quiet-provision.commit"
        with gate.service(self.root) as permit:
            self.assertTrue(permit.valid())
            self.assertEqual(proof.stat().st_mode & 0o777, 0o400)
            proof.chmod(0o600)
            self.assertFalse(permit.valid())
            proof.write_bytes(b"not a receipt")
            proof.chmod(0o400)
            self.assertFalse(permit.valid())
        self.tick()

    def test_rehearsal_alias_and_surviving_production_store(self):
        none = self.root / "gone"
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with (mock.patch.multiple(wd, CANONICAL_REPO=none, INSTALLED_SERVICE=none,
                                 REPO_ROOT=self.root / "alternate"),
              mock.patch.object(wd, "tick", return_value=wd.Decision("IDLE", "synthetic")) as tick,
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            self.lock.unlink()
            for path in (alias, self.root / ".." / self.root.name):
                self.assertEqual(wd.main(["tick", "--custody-root", str(path)]), 3)
            self.assertFalse(self.lock.exists())
            self.lock.touch(mode=0o600)
            self.prepare()
            self.reserve()
            self.tick(alternate=True)
            self.tick(alternate=True, dry=True)
            tick.assert_not_called()
            with mock.patch.object(wd, "PRODUCTION_CUSTODY", none):
                self.tick(alternate=True, allowed=True, dry=True)

    def test_wrong_store_permit_cannot_be_reused_or_write_on_loss(self):
        other = self.root / "another"
        other.mkdir()
        (other / "watchdog.lock").touch(mode=0o600)
        gate.provision(other, SHA, PIN)
        self.prepare()
        storage = wd.Storage(self.root)
        with gate.service(other) as storage.permit:
            self.assertTrue(wd._quiet_hold(storage))
        with gate.service(self.root) as storage.permit:
            self.assertFalse(wd._quiet_hold(storage))
            self.peer.write_bytes(b"uncertain")
            self.assertTrue(wd._quiet_hold(storage))
            with self.assertRaises(gate.Hold):
                storage.atomic_json(self.root / "state.json", {"debt": True})
            with mock.patch.object(wd, "start_session", side_effect=gate.Hold("lost")):
                wd.start_session_guarded(storage, mock.Mock(), {})
            self.assertFalse((self.root / "state.json").exists())
            self.assertFalse((self.root / "events.jsonl").exists())

    def test_read_only_peer_from_restrictive_umask_is_not_repaired(self):
        old = os.umask(0o277)
        try:
            with self.assertRaises(gate.Hold):
                self.prepare()
        finally:
            os.umask(old)
        self.assertTrue(self.peer.exists())
        self.tick()
        with self.assertRaises(gate.Hold):
            self.prepare()

    @unittest.skipUnless(hasattr(os, "O_SEARCH") or hasattr(os, "O_PATH"), "search-only open unavailable")
    def test_search_only_parent_keeps_leaf_protection(self):
        parent = self.root / "private"
        directory = parent / "owned"
        directory.mkdir(parents=True)
        (directory / "watchdog.lock").touch(mode=0o600)
        parent.chmod(0o111)
        try:
            gate.provision(directory, SHA, PIN)
            with gate.service(directory) as permit:
                self.assertTrue(permit.valid())
        finally:
            parent.chmod(0o700)
