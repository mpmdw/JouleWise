"""Failing-first safety contracts for Storage writes, aliases, hard links, logs and permit loss.

Private synthetic temporary directories and mocked OS/custody boundaries only.
No live host probes, no /sbin/mount, no git, no service activation.
"""

from __future__ import annotations

from contextlib import ExitStack
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from joulewise.night_gate import HAZARD_PACK, NightPlan
from scripts import magistrate_watchdog as wd, quiet_interlock as quiet

SHA = "1" * 64
OPEN = bytes(range(32))
PIN = hashlib.sha256(OPEN).hexdigest()


def _make_plan(custody_root: Path, plan_id: str = "plan-a") -> NightPlan:
    return NightPlan(
        plan_id=plan_id,
        receipt_class=HAZARD_PACK,
        t0_epoch_s=1_790_000_000.0,
        window_max_s=3900.0,
        authored_epoch_s=1_789_996_400.0,
        repo_head="a" * 40,
        measurement_root=str(custody_root.parent / "measurement"),
        measurement_head="b" * 40,
        chain_path=str(custody_root / "chain.zsh"),
        chain_sha256_path=str(custody_root / "chain.zsh.sha256"),
        custody_root=str(custody_root),
        registration_path=None,
    )


class _FdTracker:
    """Track every fd returned by os.open and closed by os.close in a test scope."""

    def __init__(self) -> None:
        self.opened: set[int] = set()
        self.open_calls: list[tuple[object, tuple, dict]] = []
        self._orig_open = os.open
        self._orig_close = os.close

    def open(self, path, *args, **kwargs):
        fd = self._orig_open(path, *args, **kwargs)
        self.opened.add(fd)
        self.open_calls.append((path, args, dict(kwargs)))
        return fd

    def close(self, fd):
        self.opened.discard(fd)
        return self._orig_close(fd)


class ServiceWritesContract(unittest.TestCase):
    def setUp(self) -> None:
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.base = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / "magistrate"
        self.root.mkdir(mode=0o700)
        self.lock = self.root / "watchdog.lock"
        self.lock.touch(mode=0o600)
        self.peer = self.root / "quiet-owner.log"
        self.proof = self.root / "quiet-provision.commit"
        quiet.provision(self.root, SHA, PIN)
        self.stack.enter_context(patch.multiple(
            wd,
            PRODUCTION_CUSTODY=self.root,
            INSTALLED_SERVICE=self.base / "installed.plist",
            CANONICAL_REPO=self.base / "canonical-repo",
            REPO_ROOT=self.base / "alternate-repo",
        ))
        self.storage = wd.Storage(self.root)
        self._svc_stack: ExitStack | None = None
        self._acquire_service()
        self.orig_lock_bytes = self.lock.read_bytes()
        self.orig_lock_stat = self.lock.lstat()
        self.orig_peer_bytes = self.peer.read_bytes()
        self.orig_proof_bytes = self.proof.read_bytes()

    def _acquire_service(self) -> None:
        if self._svc_stack is not None:
            self._svc_stack.close()
        self._svc_stack = ExitStack()
        self.addCleanup(self._svc_stack.close)
        self.permit = self._svc_stack.enter_context(quiet.service(self.root))
        self.storage.permit = self.permit

    def _assert_custody_intact(self) -> None:
        self.assertEqual(self.lock.read_bytes(), self.orig_lock_bytes)
        self.assertTrue(os.path.samestat(self.lock.lstat(), self.orig_lock_stat))
        self.assertEqual(self.peer.read_bytes(), self.orig_peer_bytes)
        self.assertEqual(self.proof.read_bytes(), self.orig_proof_bytes)
        self.assertEqual(self.proof.lstat().st_mode & 0o777, 0o400)

    def test_symlink_state_to_watchdog_lock_cannot_replace_lock(self) -> None:
        targets = (
            ("watchdog_lock", self.lock),
            ("peer_log", self.peer),
            ("proof_commit", self.proof),
            ("outside_file", self.base / "outside.txt"),
            ("missing_target", self.base / "does-not-exist.txt"),
        )
        (self.base / "outside.txt").write_bytes(b"original-outside")
        for label, target in targets:
            with self.subTest(target=label):
                link = self.root / f"state-{label}.json"
                link.symlink_to(target)
                with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                    self.storage.atomic_bytes(link, b'{"corrupt":true}\n')
                with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                    self.storage.atomic_json(link, {"corrupt": True})
                with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                    self.storage.append_jsonl(link, {"corrupt": True})
                with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                    self.storage.exclusive_json(link, {"corrupt": True})
                with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                    self.storage.unlink(link)
                self.assertTrue(link.is_symlink())
                self.assertEqual((self.base / "outside.txt").read_bytes(), b"original-outside")
                self._assert_custody_intact()
                # No leaked atomic temp files in custody root.
                self.assertFalse([p for p in self.root.iterdir() if p.name.endswith(".tmp")])
                link.unlink()

    def test_dir_fsync_after_replace_exclusive_and_unlink_rechecks_permit(self) -> None:
        # 1. atomic_bytes: permit lost right after os.replace -> dir fsync MUST NOT run.
        path = self.root / "state.json"
        orig_replace = os.replace
        orig_fsync = os.fsync
        dir_fsync_after_loss: list[int] = []
        lost = []

        def replace_then_revoke(*args, **kwargs):
            res = orig_replace(*args, **kwargs)
            self.proof.chmod(0o600)
            lost.append(True)
            return res

        def track_fsync(fd):
            if lost:
                dir_fsync_after_loss.append(fd)
            return orig_fsync(fd)

        tracker = _FdTracker()
        with patch.object(os, "open", side_effect=tracker.open), \
                patch.object(os, "close", side_effect=tracker.close), \
                patch.object(os, "replace", side_effect=replace_then_revoke), \
                patch.object(os, "fsync", side_effect=track_fsync), \
                self.assertRaises(quiet.Hold):
            self.storage.atomic_bytes(path, b'{"ok":true}\n')
        self.assertEqual(lost, [True])
        self.assertEqual(dir_fsync_after_loss, [])
        self.assertEqual(tracker.opened, set())

        # Restore proof + fresh permit for exclusive_json test.
        self.proof.chmod(0o400)
        self._acquire_service()

        # 2. exclusive_json: permit lost right after file fsync -> dir fsync MUST NOT run.
        excl = self.root / "magistrate.lock"
        fsync_calls: list[int] = []

        def fsync_then_revoke(fd):
            fsync_calls.append(fd)
            res = orig_fsync(fd)
            if len(fsync_calls) == 1:
                self.proof.chmod(0o600)
            return res

        tracker = _FdTracker()
        with patch.object(os, "open", side_effect=tracker.open), \
                patch.object(os, "close", side_effect=tracker.close), \
                patch.object(os, "fsync", side_effect=fsync_then_revoke), \
                self.assertRaises(quiet.Hold):
            self.storage.exclusive_json(excl, {"status": "STARTING"})
        self.assertEqual(len(fsync_calls), 1)
        self.assertEqual(tracker.opened, set())

        # Restore proof + fresh permit for unlink test.
        self.proof.chmod(0o400)
        self._acquire_service()

        # 3. unlink: permit lost right after os.unlink -> dir fsync MUST NOT run.
        orig_unlink = os.unlink
        unlink_fsyncs: list[int] = []

        def unlink_then_revoke(*args, **kwargs):
            res = orig_unlink(*args, **kwargs)
            self.proof.chmod(0o600)
            return res

        tracker = _FdTracker()
        with patch.object(os, "open", side_effect=tracker.open), \
                patch.object(os, "close", side_effect=tracker.close), \
                patch.object(os, "unlink", side_effect=unlink_then_revoke), \
                patch.object(os, "fsync", side_effect=lambda fd: unlink_fsyncs.append(fd)), \
                self.assertRaises(quiet.Hold):
            self.storage.unlink(excl)
        self.assertEqual(unlink_fsyncs, [])
        self.assertEqual(tracker.opened, set())

    def test_reserved_interlock_objects_and_macos_case_spellings_blocked(self) -> None:
        reserved = (
            "watchdog.lock",
            "Watchdog.Lock",
            "WATCHDOG.LOCK",
            "quiet-owner.log",
            "Quiet-Owner.Log",
            "QUIET-OWNER.LOG",
            "quiet-provision.commit",
            "QUIET-PROVISION.COMMIT",
            "quiet-admit.commit",
            "Quiet-Reserve.Commit",
            "quiet-evaluate.commit",
            "quiet-dispatch.commit",
            "quiet-recover.commit",
            "quiet-resolve.commit",
            "t17-s0-a1.admit",
            "T17-S0-A1.ADMIT",
            "t17-s0-a1.evaluate",
            "t17-s0-a1.intent",
        )
        for name in reserved:
            with self.subTest(name=name):
                target = self.root / name
                for fn in (
                    lambda p=target: self.storage.atomic_bytes(p, b"evil"),
                    lambda p=target: self.storage.exclusive_json(p, {"evil": True}),
                    lambda p=target: self.storage.append_jsonl(p, {"evil": True}),
                    lambda p=target: self.storage.unlink(p),
                    lambda p=target: self.storage.mkdir(p),
                    lambda p=target: self.storage.validate_write_path(p),
                    lambda p=target: self.storage.open_append_file(p),
                ):
                    with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                        fn()
                self._assert_custody_intact()

    def test_ancestry_symlinks_and_noncanonical_macos_spellings_blocked(self) -> None:
        # 1. Symlinked ancestor mimicking /var -> /private/var
        alias_parent = self.base / "var-alias"
        alias_parent.symlink_to(self.base, target_is_directory=True)
        aliased_path = alias_parent / "magistrate" / "state.json"
        for fn in (
            lambda: self.storage.atomic_bytes(aliased_path, b"{}"),
            lambda: self.storage.exclusive_json(aliased_path, {}),
            lambda: self.storage.append_jsonl(aliased_path, {}),
            lambda: self.storage.validate_write_path(aliased_path),
            lambda: self.storage.open_append_file(aliased_path),
        ):
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                fn()

        # 2. Symlinked subdirectory inside custody root pointing to root or outside
        outside = self.base / "outside-dir"
        outside.mkdir(mode=0o700)
        for label, dest in (("to_root", self.root), ("to_outside", outside), ("dangling", self.base / "missing-dir")):
            with self.subTest(subdir=label):
                sub = self.root / f"attempts-{label}"
                sub.symlink_to(dest, target_is_directory=True)
                nested = sub / "act1" / "prompt.md"
                for fn in (
                    lambda p=nested: self.storage.atomic_bytes(p, b"prompt"),
                    lambda p=nested: self.storage.append_jsonl(p, {"x": 1}),
                    lambda p=nested: self.storage.mkdir(sub / "act1"),
                    lambda p=nested: self.storage.validate_write_path(p),
                    lambda p=nested: self.storage.open_append_file(p),
                ):
                    with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                        fn()
                sub.unlink()

        # 3. Dot-dot traversal
        traversal = self.root / "attempts" / ".." / "state.json"
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.atomic_bytes(traversal, b"{}")
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.validate_write_path(traversal)

        # 4. Non-canonical macOS case-variant directory and filename spellings
        attempts = self.root / "attempts"
        self.storage.mkdir(attempts)
        state_file = self.root / "state.json"
        self.storage.atomic_bytes(state_file, b'{"v":1}\n')
        # Case-variant directory spelling ("Attempts" when "attempts" exists)
        if (self.root / "Attempts").exists():
            # Case-insensitive filesystem (standard macOS APFS)
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                self.storage.atomic_bytes(self.root / "Attempts" / "prompt.md", b"x")
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                self.storage.validate_write_path(self.root / "Attempts" / "prompt.md")
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                self.storage.atomic_bytes(self.root / "State.JSON", b'{"v":2}\n')
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                self.storage.append_jsonl(self.root / "State.JSON", {"v": 2})
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                self.storage.unlink(self.root / "State.JSON")
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                self.storage.validate_write_path(self.root / "State.JSON")
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                self.storage.open_append_file(self.root / "State.JSON")
            self.assertEqual(state_file.read_bytes(), b'{"v":1}\n')

        # 5. Symlinked abandonment custody or symlinked night/ directory
        real_plan_dir = self.base / "plan-real"
        real_plan_dir.mkdir(mode=0o700)
        link_plan_dir = self.base / "plan-link"
        link_plan_dir.symlink_to(real_plan_dir, target_is_directory=True)
        plan_via_link = _make_plan(link_plan_dir, "plan-link")
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.exclusive_json(
                link_plan_dir / "night" / wd.LAUNCH_ABANDONED_NAME,
                {"plan_id": "plan-link"},
                abandonment=plan_via_link,
            )

        plan_dir_2 = self.base / "plan-night-link"
        plan_dir_2.mkdir(mode=0o700)
        (plan_dir_2 / "night").symlink_to(self.root, target_is_directory=True)
        plan_2 = _make_plan(plan_dir_2, "plan-night-link")
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.exclusive_json(
                plan_dir_2 / "night" / wd.LAUNCH_ABANDONED_NAME,
                {"plan_id": "plan-night-link"},
                abandonment=plan_2,
            )
        self.assertFalse((self.root / wd.LAUNCH_ABANDONED_NAME).exists())
        self._assert_custody_intact()

    def test_hard_link_destinations_blocked_without_mutating_target(self) -> None:
        # Hard link inside custody to a separate regular file (st_nlink == 2)
        anchor = self.base / "anchor.txt"
        anchor.write_bytes(b"anchor-secret")
        aliased = self.root / "state.json"
        os.link(anchor, aliased)
        self.assertEqual(aliased.lstat().st_nlink, 2)
        for fn in (
            lambda: self.storage.atomic_bytes(aliased, b'{"replaced":true}\n'),
            lambda: self.storage.append_jsonl(aliased, {"appended": True}),
            lambda: self.storage.exclusive_json(aliased, {"exclusive": True}),
            lambda: self.storage.unlink(aliased),
            lambda: self.storage.validate_write_path(aliased),
            lambda: self.storage.open_append_file(aliased),
        ):
            with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
                fn()
        self.assertEqual(anchor.read_bytes(), b"anchor-secret")
        self.assertEqual(anchor.lstat().st_nlink, 2)
        self.assertTrue(aliased.exists())
        aliased.unlink()
        self._assert_custody_intact()

    def test_launch_log_path_validation_and_safe_append_open_api(self) -> None:
        attempt_dir = self.root / "attempts" / "act-1"
        self.storage.mkdir(attempt_dir)
        stdout_path = attempt_dir / "attempt-1.stream.jsonl"
        stderr_path = attempt_dir / "attempt-1.stderr.log"

        # Valid canonical log paths validate and open safely with 0o600
        self.assertEqual(self.storage.validate_write_path(stdout_path), stdout_path)
        self.assertEqual(self.storage.validate_write_path(stderr_path), stderr_path)
        tracker = _FdTracker()
        with patch.object(os, "open", side_effect=tracker.open), \
                patch.object(os, "close", side_effect=tracker.close):
            with self.storage.open_append_file(stdout_path) as handle:
                log_fd = handle.fileno()
                handle.write(b'{"event":"started"}\n')
        # FileIO.close() closes log_fd at C level; verify all other fds closed via os.close
        # and log_fd itself is closed in the kernel (EBADF).
        self.assertEqual(tracker.opened - {log_fd}, set())
        with self.assertRaises(OSError):
            os.fstat(log_fd)
        self.assertEqual(stdout_path.read_bytes(), b'{"event":"started"}\n')
        self.assertEqual(stdout_path.lstat().st_mode & 0o777, 0o600)

        # Symlinked stderr log -> watchdog.lock is rejected
        stderr_path.symlink_to(self.lock)
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.validate_write_path(stderr_path)
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.open_append_file(stderr_path)
        stderr_path.unlink()

        # Hard-linked stderr log -> anchor is rejected
        anchor = self.base / "log-anchor.txt"
        anchor.write_bytes(b"untouched")
        os.link(anchor, stderr_path)
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.validate_write_path(stderr_path)
        with self.assertRaises((RuntimeError, OSError, quiet.Hold)):
            self.storage.open_append_file(stderr_path)
        self.assertEqual(anchor.read_bytes(), b"untouched")
        stderr_path.unlink()

        # Valid non-existent nested attempt directory validates without creating disk dirs
        future_log = self.root / "attempts" / "act-future" / "attempt-2.stream.jsonl"
        self.assertEqual(self.storage.validate_write_path(future_log), future_log)
        self.assertFalse(future_log.parent.exists())

        # Permit lost right after os.open in open_append_file closes descriptor and raises Hold
        lost_log = attempt_dir / "attempt-lost.stderr.log"
        tracker_lost = _FdTracker()

        def open_then_revoke(name, *args, **kwargs):
            fd = tracker_lost.open(name, *args, **kwargs)
            if name in (lost_log, lost_log.name):
                self.proof.chmod(0o600)
            return fd

        with patch.object(os, "open", side_effect=open_then_revoke), \
                patch.object(os, "close", side_effect=tracker_lost.close), \
                self.assertRaises(quiet.Hold):
            self.storage.open_append_file(lost_log)
        self.assertEqual(tracker_lost.opened, set())

        # Restore proof + fresh permit for dry-run and final lost-permit checks
        self.proof.chmod(0o400)
        self._acquire_service()

        # Dry-run cannot open log file
        dry = wd.Storage(self.root, dry_run=True)
        dry.permit = self.permit
        self.assertEqual(dry.validate_write_path(stderr_path), stderr_path)
        with self.assertRaises(RuntimeError):
            dry.open_append_file(stderr_path)
        self.assertFalse(stderr_path.exists())

        # Lost permit rejects both validate_write_path and open_append_file
        self.proof.chmod(0o600)
        with self.assertRaises(quiet.Hold):
            self.storage.validate_write_path(stderr_path)
        with self.assertRaises(quiet.Hold):
            self.storage.open_append_file(stderr_path)
        self.assertFalse(stderr_path.exists())

    def test_permit_rechecked_across_chunks_sync_replace_and_no_fd_leaks(self) -> None:
        # 1. Short write + permit lost before 2nd chunk -> no 2nd write, no fsync, no replace, no cleanup, 0 leaked fds
        path = self.root / "chunked.json"
        orig_write = os.write
        writes: list[int] = []
        fsyncs: list[int] = []
        replaces: list[tuple] = []

        def short_write(fd, buf):
            writes.append(len(buf))
            n = orig_write(fd, bytes(buf[:4]))
            self.proof.chmod(0o600)
            return n

        tracker = _FdTracker()
        with patch.object(os, "open", side_effect=tracker.open), \
                patch.object(os, "close", side_effect=tracker.close), \
                patch.object(os, "write", side_effect=short_write), \
                patch.object(os, "fsync", side_effect=lambda fd: fsyncs.append(fd)), \
                patch.object(os, "replace", side_effect=lambda *a, **k: replaces.append((a, k))), \
                self.assertRaises(quiet.Hold):
            self.storage.atomic_bytes(path, b"0123456789abcdef")
        self.assertEqual(len(writes), 1)
        self.assertEqual(fsyncs, [])
        self.assertEqual(replaces, [])
        self.assertFalse(path.exists())
        self.assertEqual(tracker.opened, set())
        # Temp file was NOT cleaned up after permission loss (never cleanup outside active permission)
        temps = [p for p in self.root.iterdir() if p.name.startswith(".chunked.json.") and p.name.endswith(".tmp")]
        self.assertEqual(len(temps), 1)
        temps[0].unlink()

    def test_partial_exclusive_abandonment_fails_closed_no_cleanup_no_overwrite(self) -> None:
        for mode in ("after_open", "after_first_chunk"):
            with self.subTest(mode=mode):
                self.proof.chmod(0o400)
                self._acquire_service()
                plan_dir = self.base / f"plan-partial-{mode}"
                (plan_dir / "night").mkdir(parents=True, mode=0o700)
                plan = _make_plan(plan_dir, f"plan-partial-{mode}")
                marker = plan_dir / "night" / wd.LAUNCH_ABANDONED_NAME

                tracker = _FdTracker()
                orig_write = os.write

                def hooked_open(name, *args, **kwargs):
                    fd = tracker.open(name, *args, **kwargs)
                    if mode == "after_open" and name in (marker, marker.name):
                        self.proof.chmod(0o600)
                    return fd

                def hooked_write(fd, buf):
                    if mode == "after_first_chunk":
                        n = orig_write(fd, bytes(buf[:8]))
                        self.proof.chmod(0o600)
                        return n
                    return orig_write(fd, buf)

                with patch.object(os, "open", side_effect=hooked_open), \
                        patch.object(os, "close", side_effect=tracker.close), \
                        patch.object(os, "write", side_effect=hooked_write), \
                        self.assertRaises(quiet.Hold):
                    self.storage.exclusive_json(marker, {"plan_id": plan.plan_id}, abandonment=plan)

                self.assertEqual(tracker.opened, set())
                # Partial file stays on disk (never cleaned up outside active permission)
                self.assertTrue(marker.is_file())
                partial_bytes = marker.read_bytes()
                if mode == "after_open":
                    self.assertEqual(partial_bytes, b"")
                else:
                    self.assertEqual(len(partial_bytes), 8)

                # Fresh valid permit still refuses to overwrite or clean up partial exclusive file!
                self.proof.chmod(0o400)
                self._acquire_service()
                with self.assertRaises(FileExistsError):
                    self.storage.exclusive_json(marker, {"plan_id": plan.plan_id}, abandonment=plan)
                self.assertEqual(marker.read_bytes(), partial_bytes)
                self._assert_custody_intact()

    def test_refuse_noncanonical_parent_before_creating_any_descendant(self):
        physical = self.root / "attempts"
        physical.mkdir()
        stat_parent = physical.stat()
        target = physical / "pending"
        canonical = self.storage._fd_canonical_path

        def alias(fd):
            if os.path.samestat(os.fstat(fd), stat_parent):
                return str(self.root / "ATTEMPTS")
            return canonical(fd)

        with patch.object(self.storage, "_fd_canonical_path", side_effect=alias):
            with self.assertRaises((RuntimeError, OSError)):
                self.storage.validate_write_path(target / "stream")
            with self.assertRaises((RuntimeError, OSError)):
                self.storage.mkdir(target)
        self.assertFalse(target.exists())

    def test_rehearsal_never_syncs_a_search_only_directory(self):
        # Simulate a platform with O_PATH/O_SEARCH under the temporary root.
        # Such descriptors may support *at calls but are invalid for fsync.
        marker = 1 << 58
        search_only = set()
        original, close = os.open, os.close

        def opened(path, flags, *args, **kwargs):
            fd = original(path, flags & ~marker, *args, **kwargs)
            if flags & marker:
                search_only.add(fd)
            return fd

        def closed(fd):
            search_only.discard(fd)
            close(fd)

        synced = []

        def sync(fd):
            self.assertNotIn(fd, search_only)
            synced.append(os.fstat(fd))

        absent = self.base / "no-production-markers"
        root = self.base / "practice" / "magistrate"
        with (patch.multiple(wd, PRODUCTION_CUSTODY=absent / "custody",
                             INSTALLED_SERVICE=absent / "plist", CANONICAL_REPO=absent / "repo",
                             REPO_ROOT=self.base / "fixture"),
              patch.object(os, "O_SEARCH", marker, create=True),
              patch.object(os, "open", side_effect=opened),
              patch.object(os, "close", side_effect=closed),
              patch.object(os, "fsync", side_effect=sync)):
            wd.Storage(root).mkdir(root)
        self.assertTrue(root.is_dir())
        self.assertTrue(any(os.path.samestat(st, root.parent.stat()) for st in synced))
        self.assertFalse(search_only)

    def test_rehearsal_mode_remains_compatible(self) -> None:
        rehearsal_base = self.base / "rehearsal"
        rehearsal_root = rehearsal_base / "magistrate"
        absent = self.base / "absent-marker"
        with patch.multiple(
            wd,
            PRODUCTION_CUSTODY=absent / "custody",
            INSTALLED_SERVICE=absent / "plist",
            CANONICAL_REPO=absent / "repo",
            REPO_ROOT=self.base / "other-repo",
        ):
            st = wd.Storage(rehearsal_root)
            with wd.service_lock(st) as lock_fd:
                self.assertIsNotNone(lock_fd)
                st.atomic_json(st.root / "state.json", {"state": "IDLE"})
                st.append_jsonl(st.root / "events.jsonl", {"kind": "ok"})
                st.exclusive_json(st.root / "magistrate.lock", {"status": "STARTING"})
                st.unlink(st.root / "magistrate.lock")
                attempt = st.root / "attempts" / "r1"
                st.mkdir(attempt)
                log_path = attempt / "attempt-1.stream.jsonl"
                self.assertEqual(st.validate_write_path(log_path), log_path)
                with st.open_append_file(log_path) as handle:
                    handle.write(b"rehearsal\n")
                self.assertEqual(log_path.read_bytes(), b"rehearsal\n")
            dry = wd.Storage(rehearsal_root, dry_run=True)
            dry.atomic_json(dry.root / "dry.json", {"dry": True})
            self.assertFalse((dry.root / "dry.json").exists())
            self.assertEqual(len(dry.would_write), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
