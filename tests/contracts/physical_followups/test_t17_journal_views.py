"""#1069 v2 R1 journal acceptance tests: detached immutable views and in-lock actor checks.

Synthetic private custody with mocked PID/UID/sync only. No host actions,
real filesystem probes, owner/close edits, or production changes.
"""

from __future__ import annotations

import fcntl
import os
import stat
from types import MappingProxyType
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q
from tests.contracts.physical_followups import test_spend_journal as j

OTHER_PID = 73
OTHER_BOOT = "bbbbbbbb-1010-4010-8010-101010101010"


class JournalViewsAndActor(unittest.TestCase):
    """Negative acceptance contracts and positive controls for quiet_interlock v2."""

    def setUp(self) -> None:
        self.j = j.SpendJournal()
        self.j.setUp()
        self.addCleanup(self.j.doCleanups)
        self.euid = self.enterContext(patch.object(os, "geteuid", return_value=self.j.uid))

    def _reset_actor(self, pid: int = j.OWNER) -> None:
        self.j.pid.return_value = pid
        self.euid.return_value = self.j.uid

    def _reach_recover(self) -> q.Reservation:
        self._reset_actor()
        self.j.fresh()
        held = self.j.reserve()
        with self.j.tx(j.RECOVER) as tx:
            self.j.push(tx, "recover")
        return held

    def test_positive_controls_unmutated_views_and_actor_lifecycle(self) -> None:
        # Unmutated owner cannot resolve at recover; independent actor can.
        held = self._reach_recover()
        with self.j.tx(j.OWNER) as tx:
            self.assertEqual(tx.state.held, held)
            with self.assertRaises(q.Hold):
                tx.spend("resolve", self.j.fields("resolve"))
        self.j.service(q.Occupied)
        with self.j.tx(j.RELEASE) as tx:
            resolved = self.j.push(tx, "resolve")
            self.assertTrue(resolved.resolved)
            self.assertEqual(resolved.held, held)
        self.j.service()

    def test_mutating_tx_state_held_cannot_let_owner_recover_or_resolve(self) -> None:
        with self.subTest(stage="recover"):
            self._reach_recover()
            with self.j.tx(j.OWNER) as tx:
                view = tx.state
                self.assertEqual(view.held.owner_pid, j.OWNER)
                object.__setattr__(view.held, "owner_pid", OTHER_PID)
                with self.assertRaises(q.Hold):
                    tx.spend("resolve", self.j.fields("resolve"))
                self.assertEqual(tx.state.held.owner_pid, j.OWNER)
            self.assertFalse(self.j.proof("resolve").exists())
            self.j.service(q.Occupied)

        with self.subTest(stage="reserve"):
            self._reset_actor()
            self.j.fresh()
            self.j.reserve()
            with self.j.tx(j.OWNER) as tx:
                object.__setattr__(tx.state.held, "owner_pid", OTHER_PID)
                with self.assertRaises(q.Hold):
                    tx.spend("recover", self.j.fields("recover", verifier_pid=j.OWNER))
                self.assertEqual(tx.state.held.owner_pid, j.OWNER)
            self.assertFalse(self.j.proof("recover").exists())
            self.j.service(q.Occupied)

    def test_mutating_tx_state_admission_cannot_weaken_clearance_or_evaluation(self) -> None:
        with self.subTest(stage="resolve"):
            self._reach_recover()
            with self.j.tx(j.RELEASE) as tx:
                object.__setattr__(tx.state.held.admission, "end_ns", 101)
                object.__setattr__(tx.state.held.admission, "boot", OTHER_BOOT)
                with self.assertRaises(q.Hold):
                    tx.spend(
                        "resolve",
                        self.j.fields("resolve", boot=OTHER_BOOT, wall_ns=200, monotonic_ns=300),
                    )
                self.assertEqual(tx.state.held.admission, j.ADM)
            self.assertFalse(self.j.proof("resolve").exists())
            self.j.service(q.Occupied)

        with self.subTest(stage="evaluate"):
            self._reset_actor()
            self.j.fresh()
            self.j.reserve()
            with self.j.tx(j.OWNER) as tx:
                orig_digest = tx.state.held.digest
                object.__setattr__(tx.state.held, "digest", j.PIN)
                object.__setattr__(tx.state.held.admission, "evidence_sha256", j.PIN)
                with self.assertRaises(q.Hold):
                    tx.spend(
                        "evaluate",
                        self.j.fields("evaluate", reservation_sha256=j.PIN, admission_sha256=j.PIN),
                    )
                self.assertEqual(tx.state.held.digest, orig_digest)
                self.assertEqual(tx.state.held.admission.evidence_sha256, j.ADM.evidence_sha256)
            self.assertFalse(self.j.proof("evaluate").exists())

    def test_published_spend_returns_and_state_views_are_detached_and_immutable(self) -> None:
        self._reset_actor()
        self.j.fresh()
        with self.j.tx(j.OWNER) as tx:
            self.j.push(tx, "admit")
            published = self.j.push(tx, "reserve")
            first = tx.state
            second = tx.state

            # Equal values, read-only mapping proxy, tuple stages.
            self.assertEqual(published, first)
            self.assertEqual(first, second)
            self.assertIs(type(published.digests), MappingProxyType)
            self.assertIs(type(first.digests), MappingProxyType)
            self.assertIs(type(first.stages), tuple)
            with self.assertRaises(TypeError):
                first.digests["forged"] = j.PIN

            # Distinct detached backing across spend return and consecutive state reads.
            self.assertIsNot(published, first)
            self.assertIsNot(first, second)
            self.assertIsNot(published.held, first.held)
            self.assertIsNot(first.held, second.held)
            self.assertIsNot(published.held.admission, first.held.admission)
            self.assertIsNot(first.held.admission, second.held.admission)
            self.assertIsNot(published.digests, first.digests)
            self.assertIsNot(first.digests, second.digests)

            # Mutating the returned spend view must not leak into tx.state or subsequent views.
            expected_digest = j.sha(self.j.lock.read_bytes())
            object.__setattr__(published.held, "owner_pid", OTHER_PID)
            object.__setattr__(published.held, "digest", j.PIN)
            object.__setattr__(published.held.admission, "end_ns", 101)
            published.payloads["reserve"]["owner_pid"] = OTHER_PID

            fresh_view = tx.state
            self.assertEqual(fresh_view.held, q.Reservation(j.ADM, j.OWNER, expected_digest))
            self.assertEqual(fresh_view.payloads["reserve"]["owner_pid"], j.OWNER)

        # Published return from evaluate must also stay detached from tx.state during dispatch.
        with self.j.tx(j.OWNER) as tx:
            eval_state = self.j.push(tx, "evaluate")
            self.assertIsNot(eval_state.held, tx.state.held)
            self.assertIsNot(eval_state.held.admission, tx.state.held.admission)
            object.__setattr__(eval_state.held, "owner_pid", OTHER_PID)
            self.assertEqual(tx.state.held.owner_pid, j.OWNER)
            self.j.push(tx, "dispatch")

    def test_open_tx_checks_fresh_actor_after_lock_before_inspect(self) -> None:
        orig_flock = fcntl.flock
        orig_identity = q._Store.identity
        orig_inspect = q._Store.inspect

        for case in ("pid_change", "pid_bounce", "uid_change"):
            with self.subTest(case=case):
                self._reset_actor()
                self.j.fresh()
                inspect_calls: list[int] = []
                id_calls = 0

                def hooked_flock(fd, op):
                    res = orig_flock(fd, op)
                    if case in ("pid_change", "pid_bounce"):
                        self.j.pid.return_value = j.RECOVER
                    return res

                def hooked_identity(store):
                    nonlocal id_calls
                    res = orig_identity(store)
                    id_calls += 1
                    if case == "uid_change" and id_calls == 1:
                        self.euid.return_value = self.j.uid + 1
                    return res

                def hooked_inspect(store, **kwargs):
                    inspect_calls.append(os.getpid())
                    if case == "pid_bounce":
                        # Even if PID restores before trailing gate, post-lock check must reject.
                        self.j.pid.return_value = j.OWNER
                    return orig_inspect(store, **kwargs)

                with patch.object(fcntl, "flock", side_effect=hooked_flock), \
                        patch.object(q._Store, "identity", hooked_identity), \
                        patch.object(q._Store, "inspect", hooked_inspect):
                    with self.assertRaises(q.Hold), self.j.tx(j.OWNER):
                        self.fail("open_tx yielded across an in-lock actor change")
                self.assertEqual(inspect_calls, [])

    def test_in_lock_same_actor_enforced_at_snapshot_and_before_spend_publish(self) -> None:
        # 1. tx.snapshot must enforce same PID and UID and revoke on change.
        for fault in ("pid", "uid"):
            with self.subTest(boundary="snapshot", fault=fault):
                self._reset_actor()
                self.j.fresh()
                with self.j.tx(j.OWNER) as tx:
                    self.j.push(tx, "admit")
                    if fault == "pid":
                        self.j.pid.return_value = j.RECOVER
                    else:
                        self.euid.return_value = self.j.uid + 1
                    with self.assertRaises(q.Hold):
                        tx.snapshot({"item": 1})
                    # Revocation is irreversible even if actor restores.
                    self._reset_actor()
                    with self.assertRaises(q.Hold):
                        tx.gate()

        # 2. tx.spend must verify same actor inside lock before publishing 0400 proof.
        for fault in ("pid", "uid"):
            with self.subTest(boundary="spend_pre_publish", fault=fault):
                self._reset_actor()
                self.j.fresh()
                switched: list[str] = []

                def switch_before_publish(_fd):
                    if not switched and self.j.proof("admit").exists():
                        switched.append(fault)
                        if fault == "pid":
                            self.j.pid.return_value = j.RECOVER
                        else:
                            self.euid.return_value = self.j.uid + 1

                with self.j.tx(j.OWNER) as tx:
                    with patch.object(os, "fsync", side_effect=switch_before_publish), \
                            self.assertRaises(q.Hold):
                        tx.spend("admit", self.j.fields("admit"))
                self.assertEqual(switched, [fault])
                self.assertTrue(self.j.proof("admit").exists())
                # Proof must never reach published 0400 mode after an in-lock actor switch.
                self.assertNotEqual(stat.S_IMODE(self.j.proof("admit").stat().st_mode), 0o400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
