"""#1069 v2 J. Synthetic private custody, mocked identities and sync, no host actions."""

from dataclasses import asdict
import hashlib
from inspect import signature
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch

from scripts import quiet_interlock as q


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


SCHEMA = "joulewise.quiet_owner.t17_s0_a1.v2"
STAGES = ("provision", "admit", "reserve", "evaluate", "dispatch", "recover", "resolve")
LEGACY = ("t17-s0-a1.admit", "t17-s0-a1.evaluate", "t17-s0-a1.intent")
OWNER, RECOVER, RELEASE = 41, 52, 63
GRANT, SECRET = sha(b"synthetic"), bytes(range(32))
PIN, STOP = sha(SECRET), sha(b"stop")
ADM = q.Admission("aaaaaaaa-1010-4010-8010-101010101010", sha(b"admit"), 100, 200, 500)


def line(kind, prefix, fields, schema=SCHEMA):
    record = dict(schema=schema, kind=kind, previous=sha(prefix), fields=fields)
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"


class SpendJournal(TestCase):
    def setUp(self):
        base = self.enterContext(TemporaryDirectory(dir=os.environ.get("TMPDIR")))
        self.base = Path(base).resolve()
        self.uid = self.base.stat().st_uid
        self.pid = self.enterContext(patch.object(os, "getpid", return_value=OWNER))
        self.enterContext(patch.object(os, "geteuid", return_value=self.uid))
        self.synced = []

        def record(fd):
            info = os.fstat(fd)
            self.synced.append((info.st_ino, stat.S_IMODE(info.st_mode)))

        self.sync = self.enterContext(patch.object(q, "_sync_data", side_effect=record))
        self.enterContext(patch.object(os, "fsync"))
        self.fresh(enroll=False)

    def fresh(self, *, enroll=True):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=self.base)))
        self.lock, self.peer = self.root / "watchdog.lock", self.root / "quiet-owner.log"
        self.lock.touch(mode=0o600)
        if enroll:
            q.provision(self.root, GRANT, PIN)

    def tx(self, pid=OWNER, **changes):
        self.assertTrue(callable(getattr(q, "open_tx", None)), "missing J open_tx")
        self.pid.return_value = pid
        args = dict(expected_release=GRANT, expected_commitment=PIN, expected_uid=self.uid)
        return q.open_tx(self.root, **dict(args, **changes))

    def proof(self, kind):
        return self.root / f"quiet-{kind}.commit"

    def fields(self, kind, **changes):
        lines = self.lock.read_bytes().splitlines(keepends=True)
        held = sha(b"".join(lines[:3]))
        return dict({
            "admit": dict(owner_pid=OWNER),
            "reserve": dict(owner_pid=OWNER, admission=asdict(ADM)),
            "evaluate": dict(main="a" * 40, release_sha256=GRANT, reservation_sha256=held,
                             owner_pid=OWNER, admission_sha256=ADM.evidence_sha256,
                             preflight_sha256=sha(b"pre")),
            "dispatch": dict(evaluation_sha256=sha(lines[-1]), evidence_sha256=sha(b"data"),
                             argv_sha256=sha(b"argv")),
            "recover": dict(verifier_pid=RECOVER, stop_kind="undispatched", terminal_sha256=STOP),
            "resolve": dict(reservation_sha256=held, boot=ADM.boot, terminal_sha256=STOP,
                            recovery_sha256=sha(b"seal"), wall_ns=500, monotonic_ns=600,
                            opening=SECRET.hex()),
        }[kind], **changes)

    def push(self, tx, kind, **changes):
        old = self.lock.read_bytes()
        fields = self.fields(kind, **changes)
        wire = line(kind, old, fields)
        state = tx.spend(kind, fields)
        self.assertIs(type(state), q.JournalState)
        self.assertEqual((tx.state, state.stage, state.raw), (state, kind, old + wire))
        self.assertEqual(state.digests[kind], sha(wire))
        self.assertEqual(state.payloads[kind], fields)
        self.assertEqual(self.lock.read_bytes(), state.raw)
        self.assertEqual(self.peer.read_bytes(), state.raw)
        proof = self.proof(kind)
        self.assertEqual(stat.S_IMODE(proof.stat().st_mode), 0o400)
        self.assertIn((proof.stat().st_ino, 0o400), self.synced)
        fields = dict(stage=kind, inode=proof.stat().st_ino)
        self.assertEqual(proof.read_bytes(), line("commit", state.raw, fields))
        return state

    def service(self, outcome=None):
        if outcome:
            with self.assertRaises(q.Hold) as exc, q.service(self.root):
                self.fail("service entered")
            self.assertIs(type(exc.exception), outcome)
        else:
            with q.service(self.root) as permit:
                self.assertTrue(permit.valid(self.root))
            self.assertFalse(permit.valid())

    def reserve(self, reader=lambda: ADM, pin=PIN, uid=None):
        formals = signature(q.reserve).parameters
        for name in ("expected_commitment", "expected_uid"):
            self.assertIn(name, formals)
        self.pid.return_value = OWNER
        return q.reserve(self.root, GRANT, reader, expected_commitment=pin,
                         expected_uid=self.uid if uid is None else uid)

    def baseline_reserve(self):
        # Only for reaching the equivalent publication edge on both revisions.
        if hasattr(q, "open_tx"):
            return self.reserve()
        return q.reserve(self.root, GRANT, lambda: ADM)

    def test_enrollment_is_v2_and_rejects_preexisting_legacy_names(self):
        q.provision(self.root, GRANT, PIN)
        self.assertEqual(json.loads(self.lock.read_bytes())["schema"], SCHEMA)
        for name in LEGACY:
            self.fresh(enroll=False)
            (self.root / name).touch()
            with self.assertRaises(q.Hold):
                q.provision(self.root, GRANT, PIN)
            self.assertEqual(self.lock.read_bytes(), b"")
            self.assertFalse(self.peer.exists())

    def test_launch_marker_blocks_enrollment(self):
        marker = self.root / "magistrate.lock"
        marker.touch()
        with self.assertRaises(q.Hold):
            q.provision(self.root, GRANT, PIN)
        self.assertFalse(self.peer.exists())
        self.assertEqual(self.lock.read_bytes(), b"")

    def test_launch_marker_blocks_admission_before_any_reader(self):
        for kind in ("starting", "dangling"):
            with self.subTest(kind=kind):
                self.fresh()
                before = self.lock.read_bytes()
                marker = self.root / "magistrate.lock"
                if kind == "dangling":
                    marker.symlink_to(self.root / "missing")
                else:
                    marker.write_bytes(b'{"status":"STARTING"}')
                reader = Mock(return_value=ADM)
                with self.assertRaises(q.Hold):
                    self.reserve(reader)
                reader.assert_not_called()
                self.assertEqual(self.lock.read_bytes(), before)
                self.assertEqual(self.peer.read_bytes(), before)
                self.assertTrue(os.path.lexists(marker))
                self.service()  # The service still has to reconcile its own marker.

    def test_marker_arriving_in_a_reader_preserves_only_the_admit_spend(self):
        self.fresh()
        marker = self.root / "magistrate.lock"
        with self.tx() as tx:
            admitted = self.push(tx, "admit")
            with self.assertRaises(q.Hold):
                tx.call(marker.touch)
            with self.assertRaises(q.Hold):
                tx.call(self.fail, "reader ran after loss")
        self.assertEqual(self.lock.read_bytes(), admitted.raw)
        self.assertEqual(self.peer.read_bytes(), admitted.raw)
        self.assertFalse(self.proof("reserve").exists())
        self.assertTrue(marker.exists())
        self.service()

    def test_owning_transaction_checks_the_marker_before_dispatch(self):
        self.fresh()
        self.reserve()
        with self.tx() as tx:
            evaluated = self.push(tx, "evaluate")
            (self.root / "magistrate.lock").touch()
            with self.assertRaises(q.Hold):
                tx.spend("dispatch", self.fields("dispatch"))
            with self.assertRaises(q.Hold):
                tx.call(self.fail, "sent after conflict")
        self.assertEqual(self.lock.read_bytes(), evaluated.raw)
        self.assertEqual(self.peer.read_bytes(), evaluated.raw)
        self.service(q.Occupied)

    def test_late_marker_keeps_both_mirrors_and_only_allows_independent_recovery(self):
        for edge in ("between_writes", "before_unlock", "after_return"):
            with self.subTest(edge=edge):
                self.fresh()
                marker = self.root / "magistrate.lock"
                if edge == "between_writes":
                    write, primary = os.write, self.lock.stat().st_ino

                    def mark(fd, data):
                        count = write(fd, data)
                        if os.fstat(fd).st_ino == primary and json.loads(data)["kind"] == "reserve":
                            marker.touch()
                        return count

                    with patch.object(os, "write", mark), self.assertRaises(q.Hold):
                        self.reserve()
                elif edge == "before_unlock":
                    with self.assertRaises(q.Hold), self.tx() as tx:
                        self.push(tx, "admit")
                        self.push(tx, "reserve")
                        marker.touch()
                else:
                    self.reserve()
                    marker.touch()
                self.assertTrue(marker.exists())
                raw = self.lock.read_bytes()
                self.assertEqual(self.peer.read_bytes(), raw)
                self.assertEqual([json.loads(row)["kind"] for row in raw.splitlines()],
                                 ["provision", "admit", "reserve"])
                self.service(q.Occupied)
                with self.assertRaises(q.Hold), self.tx() as tx:
                    self.fail("owner reentered with unresolved service launch")
                with self.tx(RECOVER) as tx:
                    self.assertEqual(tx.state.raw, raw)
                    self.push(tx, "recover")
                self.assertTrue(marker.exists())
                self.service(q.Occupied)

    def test_complete_v1_never_reads_as_idle(self):
        self.peer.touch(mode=0o600)
        parent = self.root.stat()
        fields = dict(root=str(self.root), device=parent.st_dev, directory=parent.st_ino,
                      files=[p.stat().st_ino for p in (self.lock, self.peer)], uid=self.uid,
                      release=GRANT, opening_sha256=PIN)
        v1 = SCHEMA[:-1] + "1"
        raw = line("provision", b"", fields, v1)
        for path in (self.lock, self.peer):
            path.write_bytes(raw)
        proof = self.proof("provision")
        proof.touch()
        proof.write_bytes(line("commit", raw, dict(stage="provision", inode=proof.stat().st_ino), v1))
        proof.chmod(0o400)
        self.service(q.Hold)

    def test_residue_and_unused_stage_proofs_revoke_service(self):
        for name in (*LEGACY, *(f"quiet-{s}.commit" for s in STAGES[1:])):
            with self.subTest(name=name):
                self.fresh()
                with q.service(self.root) as permit:
                    self.assertTrue(permit.valid())
                    (self.root / name).symlink_to(self.root / "absent")
                    self.assertFalse(permit.valid())
                self.service(q.Hold)

    def test_proof_mode_sync_then_real_full_readback(self):
        events = []
        inspect = q._Store.inspect

        def read(store, *, pending=None):
            state = inspect(store, pending=pending)
            events.append("inspect" if pending is None else "pending")
            return state

        self.sync.side_effect = lambda fd: events.append(stat.S_IMODE(os.fstat(fd).st_mode))
        with patch.object(q._Store, "inspect", read):
            q.provision(self.root, GRANT, PIN)
        self.assertIn(0o400, events)
        self.assertIn("pending", events[:events.index(0o400)])
        self.assertIn("inspect", events[events.index(0o400) + 1:])

    def test_no_return_over_lost_proof_or_failed_final_sync(self):
        chmod = os.fchmod
        for failure in ("loss", "sync"):
            with self.subTest(failure=failure):
                self.fresh(enroll=False)

                def publish(fd, mode):
                    chmod(fd, mode)
                    if failure == "loss":
                        self.proof("provision").unlink()

                def sync(fd):
                    if failure == "sync" and stat.S_IMODE(os.fstat(fd).st_mode) == 0o400:
                        raise OSError("mode sync")

                self.sync.side_effect = sync
                with patch.object(os, "fchmod", publish), self.assertRaises(q.Hold):
                    q.provision(self.root, GRANT, PIN)
                if failure == "loss":
                    self.service(q.Hold)

    def test_unbound_v1_call_cannot_contact_admission(self):
        self.fresh()
        reader = Mock(return_value=ADM)
        with self.assertRaises((TypeError, q.Hold)):
            q.reserve(self.root, GRANT, reader)
        reader.assert_not_called()

    def test_old_resolution_cannot_invoke_verifier(self):
        legacy = getattr(q, "resolve", None)
        if legacy is None:
            return
        self.fresh()
        self.baseline_reserve()
        verify = Mock(side_effect=q.Hold("unexpected verification"))
        self.pid.return_value = RELEASE
        with self.assertRaises((q.Hold, TypeError)):
            legacy(self.root, GRANT, verify)
        verify.assert_not_called()

    def test_only_same_transaction_may_finish_admission(self):
        self.fresh()
        with self.tx() as tx:
            self.push(tx, "admit")
            self.service(q.Occupied)
        self.service()
        with self.assertRaises(q.Hold):
            tx.call(self.fail, "reused an exited handle")
        with self.tx() as fresh, self.assertRaises(q.Hold):
            fresh.spend("reserve", self.fields("reserve"))
        reader = Mock(return_value=ADM)
        with self.assertRaises(q.Hold):
            self.reserve(reader)
        reader.assert_not_called()
        self.assertFalse(self.proof("reserve").exists())

    def test_bound_helper_consumes_admission_before_failure(self):
        self.fresh()
        seen = []

        def refuse():
            seen.append((self.proof("admit").is_file(), self.proof("reserve").exists()))
            raise q.Hold("refused")

        for _ in range(2):
            with self.assertRaises(q.Hold):
                self.reserve(refuse)
        self.assertEqual(seen, [(True, False)])
        self.service()

    def test_loss_during_publication_blocks_reservation_return(self):
        chmod = os.fchmod
        for kind in ("provision", "reserve"):
            with self.subTest(kind=kind):
                self.fresh()

                def publish(fd, mode):
                    chmod(fd, mode)
                    if self.proof("reserve").exists():
                        self.proof(kind).rename(self.root / "lost")

                with patch.object(os, "fchmod", publish), self.assertRaises(q.Hold):
                    self.baseline_reserve()
                self.assertTrue((self.root / "lost").exists())
                self.service(q.Hold)

    def test_all_recovery_paths_and_stage_named_proofs(self):
        for owner_steps, stop in (((), "undispatched"), (("evaluate",), "undispatched"),
                                  (("evaluate", "dispatch"), "undispatched"),
                                  (("evaluate", "dispatch"), "terminal")):
            with self.subTest(steps=owner_steps, stop=stop):
                self.fresh()
                self.service()
                with self.tx() as tx:
                    self.push(tx, "admit")
                    held = self.push(tx, "reserve").held
                    self.assertEqual(held, q.Reservation(ADM, OWNER, sha(self.lock.read_bytes())))
                self.service(q.Occupied)
                if owner_steps:
                    with self.tx() as tx:
                        for kind in owner_steps:
                            self.push(tx, kind)
                    self.service(q.Occupied)
                with self.tx(RECOVER) as tx:
                    self.push(tx, "recover", stop_kind=stop)
                self.service(q.Occupied)
                self.assertNotIn(SECRET.hex().encode(), self.lock.read_bytes())
                with self.tx(RELEASE) as tx:
                    state = self.push(tx, "resolve")
                    self.assertTrue(state.resolved)
                    self.assertEqual(state.stages, (*STAGES[:3], *owner_steps, "recover", "resolve"))
                    self.assertEqual(state.held, held)
                    self.assertLessEqual(len(state.raw), 16384)
                self.service()
                for stage in set(STAGES) - set(state.stages):
                    self.proof(stage).touch()
                    self.service(q.Hold)
                    self.proof(stage).unlink()
                with self.tx(RELEASE) as tx, self.assertRaises(q.Hold):
                    tx.spend("resolve", self.fields("resolve"))
                self.proof("recover").rename(self.root / "lost")
                self.service(q.Hold)

    def test_no_reentry_and_no_owner_clearance(self):
        self.fresh()
        self.reserve()
        self.assertEqual([json.loads(row)["kind"] for row in self.lock.read_bytes().splitlines()],
                         list(STAGES[:3]))
        for pid, stage, changes in ((OWNER, "recover", dict(verifier_pid=OWNER)),
                                    (RECOVER, "recover", dict(stop_kind="terminal")),
                                    (RECOVER, "resolve", {}), (RECOVER, "evaluate", {}),
                                    (OWNER, "evaluate", dict(owner_pid=True)),
                                    (OWNER, "evaluate", dict(reservation_sha256=PIN))):
            with self.subTest(pid=pid, stage=stage), self.tx(pid) as tx, self.assertRaises(q.Hold):
                tx.spend(stage, self.fields(stage, **changes))
        with self.tx() as tx:
            self.push(tx, "evaluate")
        for kind in ("evaluate", "dispatch"):
            with self.tx() as tx, self.assertRaises(q.Hold):
                tx.spend(kind, self.fields(kind))
        with self.tx(RECOVER) as tx:
            self.push(tx, "recover")
            with self.assertRaises(q.Hold):
                tx.spend("resolve", self.fields("resolve"))
        for pid, field in ((OWNER, {}), (RELEASE, dict(wall_ns=499)), (RELEASE, dict(monotonic_ns=599)),
                           (RELEASE, dict(opening="ff" * 32)), (RELEASE, dict(terminal_sha256=PIN))):
            with self.tx(pid) as tx, self.assertRaises(q.Hold):
                tx.spend("resolve", self.fields("resolve", **field))
        self.service(q.Occupied)

    def test_wrong_entry_binds_nothing_and_never_calls_back(self):
        self.fresh()
        before = self.lock.read_bytes()
        reader = Mock(return_value=ADM)
        for pin, uid in ((GRANT, self.uid), (PIN, self.uid + 1), (PIN, float(self.uid))):
            with self.assertRaises(q.Hold):
                self.reserve(reader, pin, uid)
        reader.assert_not_called()
        self.assertEqual(self.lock.read_bytes(), before)
        with q.service(self.root), self.assertRaises(q.Occupied):
            self.reserve(reader)
        reader.assert_not_called()
        self.assertEqual(self.lock.read_bytes(), before)
        self.reserve()
        with self.assertRaises(q.Hold), self.tx(RECOVER, expected_commitment=GRANT):
            self.fail("wrong commitment reached recovery")

    def test_callbacks_bracketed_and_handle_can_never_revive(self):
        self.fresh()
        marks = []
        original = q._Store.inspect

        def counted(store, **kwargs):
            marks.append("read")
            return original(store, **kwargs)

        with self.tx() as tx, patch.object(q._Store, "inspect", counted):
            self.push(tx, "admit")
            marks.clear()
            tx.call(marks.append, "reader")
            k = marks.index("reader")
            self.assertIn("read", marks[:k])
            self.assertIn("read", marks[k + 1:])
            with patch.object(os, "pread", side_effect=OSError("once")), self.assertRaises(q.Hold):
                tx.gate()
            with self.assertRaises(q.Hold):
                tx.call(self.fail, "revived")
            with self.assertRaises(q.Hold):
                tx.spend("reserve", self.fields("reserve"))
        with self.assertRaises(q.Hold):
            tx.gate()
        self.service()

    def test_pid_snapshot_and_cancellation_revoke_before_next_callback(self):
        for cause in ("pid", "mutation", "loss", KeyboardInterrupt, SystemExit):
            with self.subTest(cause=cause):
                self.fresh()
                with self.tx() as tx:
                    self.push(tx, "admit")
                    source = ({"item": [1]}, b"sealed")
                    tx.snapshot(source)

                    def fault():
                        if cause == "pid":
                            self.pid.return_value += 1
                        elif cause == "mutation":
                            source[0]["item"][0] = True
                        elif cause == "loss":
                            self.proof("admit").chmod(0o600)
                        else:
                            raise cause()

                    with self.assertRaises(q.Hold if isinstance(cause, str) else cause):
                        tx.call(fault)
                    self.pid.return_value = OWNER
                    source[0]["item"][0] = 1
                    self.proof("admit").chmod(0o400)
                    with self.assertRaises(q.Hold):
                        tx.call(self.fail, "revived")


    def test_no_spend_for_non_plain_field_names_or_nested_names(self):
        class Alias(str):
            pass

        for kind in ("admit", "reserve"):
            with self.subTest(kind=kind):
                self.fresh()
                with self.tx() as tx:
                    if kind == "reserve":
                        self.push(tx, "admit")
                    fields = self.fields(kind)
                    target = fields if kind == "admit" else fields["admission"]
                    key = next(iter(target))
                    target[Alias(key)] = target.pop(key)
                    before = self.lock.read_bytes()
                    with self.assertRaises(q.Hold):
                        tx.spend(kind, fields)
                    self.assertFalse(self.proof(kind).exists())
                    self.assertEqual(self.lock.read_bytes(), before)
                    with self.assertRaises(q.Hold):
                        tx.gate()

    def test_actor_must_survive_inspection_before_entry(self):
        self.fresh()
        checked = q._Store.inspect

        def switch(store):
            current = checked(store)
            self.pid.return_value = OWNER + 1
            return current

        with patch.object(q._Store, "inspect", switch):
            with self.assertRaises(q.Hold), self.tx():
                self.fail("transaction yielded to a different actor")

    def test_no_admission_diagnostic_contains_reader_text(self):
        self.fresh()
        sentinel = "private-admission-detail"

        def refuses():
            raise ValueError(sentinel)

        with self.assertRaises(q.Hold) as failure:
            self.reserve(refuses)
        import traceback
        self.assertNotIn(sentinel, "".join(traceback.format_exception(failure.exception)))

    def test_state_views_cannot_edit_authoritative_payloads(self):
        self.fresh()
        with self.tx() as tx:
            first = self.push(tx, "admit")
            for view in first, tx.state:
                # Even access to dataclass storage must not change the transaction.
                for value in vars(view).values():
                    if type(value) is dict and "admit" in value:
                        value["admit"]["owner_pid"] += 1
            self.assertEqual(tx.state.payloads["admit"], {"owner_pid": OWNER})
            self.push(tx, "reserve")


if __name__ == "__main__":
    main(verbosity=2)
