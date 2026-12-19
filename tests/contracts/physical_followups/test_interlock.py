"""Safety contracts at the actual watchdog entry and the service flock."""

from __future__ import annotations

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import replace
import fcntl
import hashlib
import io
import os
import stat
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
STOP_DIGEST = "3" * 64


class LockedStore(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.uid = os.geteuid()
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

    def safe(self, reservation):
        return gate.Clearance(reservation.digest, BOOT, STOP_DIGEST, "4" * 64,
                              END, 500 + DURATION, OPEN)

    def new_root(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.root)))
        (directory / "watchdog.lock").touch(mode=0o600)
        return directory

    def reserve(self, admit=None, *, root=None, release=SHA):
        return gate.reserve(root or self.root, release, self.admit if admit is None else admit,
                            expected_commitment=PIN, expected_uid=self.uid)

    def transaction(self, root=None, release=SHA):
        return gate.open_tx(root or self.root, expected_release=release,
                            expected_commitment=PIN, expected_uid=self.uid)

    def recover(self, held, *, root=None, stop_kind="undispatched"):
        verifier = 41 if held.owner_pid != 41 else 43
        with mock.patch.object(os, "getpid", return_value=verifier), self.transaction(root) as tx:
            self.assertEqual(tx.state.held, held)
            tx.spend("recover", dict(verifier_pid=verifier, stop_kind=stop_kind,
                                     terminal_sha256=STOP_DIGEST))

    def resolve(self, held, fields=..., *, root=None, release=SHA):
        closer = 42 if held.owner_pid != 42 else 44
        with mock.patch.object(os, "getpid", return_value=closer), self.transaction(root, release) as tx:
            self.assertEqual(tx.state.held, held)
            tx.spend("resolve", gate._encode_close(self.safe(held)) if fields is ... else fields)

    def check_sticky_permit(self, directory):
        with gate.service(directory) as permit:
            self.assertTrue(permit.valid(directory))
            with mock.patch.object(os, "pread", side_effect=OSError("transient")):
                self.assertFalse(permit.valid())
            self.assertFalse(permit.valid())
        with gate.service(directory) as fresh:
            self.assertTrue(fresh.valid(directory))
            self.assertFalse(permit.valid())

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
        self.recover(hold)
        self.tick()
        self.resolve(hold)
        self.check_sticky_permit(self.root)
        self.tick(allowed=True)
        with self.assertRaises(gate.Hold):
            self.resolve(hold)
        with self.assertRaises(gate.Hold):
            self.reserve()
        with self.assertRaises(gate.Hold):
            self.prepare()
        self.assertEqual(self.lock.read_bytes(), self.peer.read_bytes())

    def test_resolver_must_verify_exact_reservation_after_both_clocks(self):
        self.prepare()
        held = self.reserve()
        self.recover(held)
        before = self.lock.read_bytes()
        good = gate._encode_close(self.safe(held))
        for field, change in (
            ("reservation_sha256", "f" * 64), ("boot", BOOT.replace("1", "2")),
            ("opening", bytes(32).hex()), ("terminal_sha256", None), ("recovery_sha256", ""),
            ("wall_ns", END - 1), ("monotonic_ns", 499 + DURATION), ("wall_ns", True),
        ):
            with self.subTest(field=field):
                with self.assertRaises(gate.Hold):
                    self.resolve(held, dict(good, **{field: change}))
                self.tick()
                self.assertEqual(self.lock.read_bytes(), before)
        for invalid in (True, {}, None):
            with self.assertRaises(gate.Hold):
                self.resolve(held, invalid)
        with self.assertRaises(gate.Hold):
            self.resolve(held, release="b" * 64)
        self.tick()
        self.assertEqual(self.peer.read_bytes(), before)
        self.resolve(held)
        self.tick(allowed=True)

    def test_invalid_intent_never_becomes_approval(self):
        self.prepare()
        before = self.lock.read_bytes()
        reader = mock.Mock(return_value=self.admit())
        with self.assertRaises(gate.Hold):
            self.reserve(reader, release="9" * 64)
        reader.assert_not_called()
        self.assertEqual(self.lock.read_bytes(), before)
        for field, change in (
            ("boot", "no-boot"), ("evidence_sha256", "?" * 64),
            ("wall_ns", END), ("monotonic_ns", False), ("end_ns", float("nan")),
            (None, True),
        ):
            with self.subTest(field=field):
                directory = self.new_root()
                gate.provision(directory, SHA, PIN)
                bad = change if field is None else replace(self.admit(), **{field: change})
                reader = mock.Mock(return_value=bad)
                for _ in range(2):
                    with self.assertRaises(gate.Hold):
                        self.reserve(reader, root=directory)
                reader.assert_called_once_with()
                with self.transaction(directory) as tx:
                    self.assertEqual(tx.state.stages, ("provision", "admit"))
                    self.assertIsNone(tx.state.held)
                self.check_sticky_permit(directory)

    def test_controller_and_real_process_exclude_one_another(self):
        self.prepare()
        with self.lock.open("rb") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            busy = mock.Mock(return_value=self.admit())
            with self.assertRaises(gate.Occupied):
                self.reserve(busy)
            busy.assert_not_called()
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
        self.reserve(verify)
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
        held = self.reserve()
        committed = self.lock.read_bytes()
        for damaged in (ready, committed[:-1], committed*2, b"{}", b"", b"x" * 65537):
            self.peer.write_bytes(damaged)
            self.tick()
            self.tick(dry=True)
        self.peer.write_bytes(committed)
        self.recover(held)
        committed = self.lock.read_bytes()
        # Keep the unlinked file open so its ID cannot be recycled by the
        # temporary filesystem between unlink and the replacement.
        self.enterContext(self.peer.open("rb"))
        self.peer.unlink()
        self.tick()
        self.peer.write_bytes(committed)
        self.peer.chmod(0o600)
        with self.assertRaises(gate.Hold):
            self.resolve(held)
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
        held = self.reserve()
        self.recover(held)
        with mock.patch.object(gate._Store, "identity", changed), self.assertRaises(gate.Hold):
            self.resolve(held)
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
        with ExitStack() as stack:
            def fault_after_admit():
                stack.enter_context(mock.patch.object(gate, "_sync_data", side_effect=OSError("fault")))
                return self.admit()

            with self.assertRaises(gate.Hold):
                self.reserve(fault_after_admit)
        self.assertTrue((self.root / "quiet-reserve.commit").exists())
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
            f"{BOOT!r}, '2'*64, {T0}, 500, {END}), "
            f"expected_commitment={PIN!r}, expected_uid={self.uid})\n"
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
        held = self.reserve()
        self.recover(held)
        with mock.patch.object(gate, "_sync_data", side_effect=OSError("sync")):
            with self.assertRaises(gate.Hold):
                self.resolve(held)
        self.assertTrue((self.root / "quiet-resolve.commit").exists())
        self.tick()
        with self.assertRaises(gate.Hold):
            self.resolve(held)
        link = self.root / "loop"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(gate.Hold):
            with gate.service(link):
                self.fail("accepted linked parent")

    def through_stage(self, directory, stage):
        gate.provision(directory, SHA, PIN)
        if stage == "provision":
            return
        if stage == "admit":
            with self.transaction(directory) as tx:
                tx.spend("admit", dict(owner_pid=os.getpid()))
            return
        held = self.reserve(root=directory)
        if stage == "reserve":
            return
        with self.transaction(directory) as tx:
            evaluated = tx.spend("evaluate", dict(
                main="a" * 40, release_sha256=SHA, reservation_sha256=held.digest,
                admission_sha256=held.admission.evidence_sha256, owner_pid=held.owner_pid,
                preflight_sha256="5" * 64))
            if stage == "evaluate":
                return
            tx.spend("dispatch", dict(evaluation_sha256=evaluated.digests["evaluate"],
                                      evidence_sha256="6" * 64, argv_sha256="7" * 64))
        if stage == "dispatch":
            return
        self.recover(held, root=directory, stop_kind="terminal")
        if stage == "resolve":
            self.resolve(held, root=directory)

    def test_visible_but_unsynced_records_are_not_a_grant(self):
        for stage in ("provision", "admit", "reserve", "evaluate", "dispatch", "recover", "resolve"):
            for fault in ("directory", "primary", "peer", "proof", "pending", "publish", "mode", "readback"):
                with self.subTest(stage=stage, fault=fault):
                    self.check_publication_fault(stage, fault)

    def check_publication_fault(self, stage, fault):
        directory = self.new_root()
        proof = directory / f"quiet-{stage}.commit"
        sync, inspect = gate._sync_data, gate._Store.inspect
        fsync, chmod = os.fsync, os.fchmod
        hits = []

        def fail(where):
            if where == fault and proof.exists():
                hits.append(where)
                raise OSError("injected persistence failure")

        def name_sync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                fail("directory")
            fsync(fd)

        def data_sync(fd):
            info = os.fstat(fd)
            if proof.exists():
                if os.path.samestat(info, proof.stat()):
                    fail("mode" if stat.S_IMODE(info.st_mode) == 0o400 else "proof")
                elif os.path.samestat(info, (directory / "watchdog.lock").stat()):
                    fail("primary")
                elif os.path.samestat(info, (directory / "quiet-owner.log").stat()):
                    fail("peer")
            sync(fd)

        def publish(fd, mode):
            fail("publish")
            chmod(fd, mode)

        def read(store, *, pending=None):
            if pending is not None:
                fail("pending")
            elif proof.exists() and stat.S_IMODE(proof.stat().st_mode) == 0o400:
                fail("readback")
            return inspect(store, pending=pending)

        with (mock.patch.object(os, "fsync", name_sync), mock.patch.object(os, "fchmod", publish),
              mock.patch.object(gate, "_sync_data", data_sync), mock.patch.object(gate._Store, "inspect", read),
              self.assertRaises(gate.Hold)):
            self.through_stage(directory, stage)
        self.assertEqual(hits, [fault])
        visible = fault in ("mode", "readback")
        allowed = visible and stage in ("provision", "admit", "resolve")
        if visible:
            with self.transaction(directory) as tx:
                self.assertEqual(tx.state.stage, stage)
        if allowed:
            self.check_sticky_permit(directory)
        else:
            with self.assertRaises(gate.Hold) as exc, gate.service(directory):
                self.fail("uncertain or occupied custody authorizes service")
            self.assertIs(type(exc.exception), gate.Occupied if visible else gate.Hold)
        if not (visible and stage == "provision"):
            reader = mock.Mock(return_value=self.admit())
            with self.assertRaises(gate.Hold):
                self.reserve(reader, root=directory)
            reader.assert_not_called()
        with (mock.patch.object(wd, "PRODUCTION_CUSTODY", directory),
              mock.patch.object(wd, "tick", return_value=wd.Decision("IDLE", "stub")) as tick,
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            for mode in ([], ["--dry-run"]):
                tick.reset_mock()
                wd.main(["tick", "--custody-root", str(directory), *mode])
                self.assertEqual(tick.call_count, int(allowed))

    def test_interruption_before_publication_and_no_double_rollback(self):
        self.prepare()
        initial = self.peer.read_bytes()
        held = self.reserve()
        self.recover(held)
        with mock.patch.object(os, "fchmod", side_effect=SystemExit(91)):
            with self.assertRaises(SystemExit):
                self.resolve(held)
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
