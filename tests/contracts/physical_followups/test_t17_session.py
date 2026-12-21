"""Controller through independent close with synthetic devices and real journal transactions."""

import asyncio
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
import importlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_close, t17_control, t17_intake, t17_owner
from tests.contracts.physical_followups import test_t17_close as close
from tests.contracts.physical_followups import test_t17_control as control
from tests.contracts.physical_followups import test_t17_owner as owner


class Independent(close.Install):
    """Generate stop and recovery records without another reserve or admission."""

    def __init__(self, rig, held, refused):
        self.root, self.release, self.held = rig.root, rig.release, held
        self.retained = deepcopy(rig.right)
        self.observations(rig.doc, refused, refused, -150, None)


class Device(control.Inputs):
    """All observations are fixtures. Sending just appends to an in-memory list."""

    def __init__(self, case):
        close.synthetic_custody(case)
        self.case = case
        self.root = Path(case.enterContext(tempfile.TemporaryDirectory())).resolve() / "magistrate"
        self.root.mkdir(mode=0o700)
        (self.root / owner.LOG).touch(mode=0o600)
        self.marker = self.root / "magistrate.lock"
        self.doc = doc = owner.r.private()
        doc["paths"]["custody"] = str(self.root)
        self.release = owner.t17_release.verify(*owner.r.inputs(doc))
        case.assertIsNotNone(self.release)
        q.provision(self.root, self.release.digest, doc["opening_sha256"])
        prefix = owner.f.sha((self.root / owner.LOG).read_bytes())
        super().__init__(close.admission_source(doc, prefix))
        self.history, self.wrong, self.seen = [], [], []
        self.saved = self.held = self.dispatch = None
        self.during_role = lambda role: None
        self.preflight = b"verified original preflight through census"
        self.change = lambda left, right: None

    def note(self, role, held=None):
        self.history.append(role)
        if held is not None:
            if self.held is None:
                self.held = held
            if held is not self.held:
                self.wrong.append("replaced handle")
        expected = owner.RESERVED if held is not None else owner.RESERVED[:-1]
        if owner.kinds(self) != expected or (self.root / owner.LOG).read_bytes() != (
                self.root / owner.PEER).read_bytes():
            self.wrong.append("premature " + role)
        try:
            with q.service(self.root):
                self.wrong.append("service during " + role)
        except q.Occupied as exc:
            if str(exc) != "busy service":
                self.wrong.append("unlocked " + role)
        except q.Hold:
            self.wrong.append("no mutex at " + role)
        self.during_role(role)

    def lead(self):
        self.note("approved")
        return super().lead()

    def discover(self, *args, **kwargs):
        self.note("remote")
        return super().discover(*args, **kwargs)

    def local(self):
        self.note("local")
        return self.source.local()

    def seal(self, raw):
        self.note("seal")
        self.saved = dict(admission=raw, state=self.state, current=self.current,
                          enrollment=deepcopy(self.source.live["enrollment"]))
        self.left, self.right = deepcopy(self.saved), deepcopy(self.saved)
        self.change(self.left, self.right)
        return self.source.seal(raw)

    def owner_copy(self, held):
        self.note("owner_copy", held)
        return self.left

    def verifier_copy(self, held):
        self.note("verifier_copy", held)
        return self.right

    def setup(self, held):
        self.note("setup", held)
        self.dispatch = owner.Local(self.case, closer=Independent(self, held, False))
        return self.preflight

    def evaluate(self, held, digest):
        self.history.append("evaluate")
        self.seen.append(digest)
        self.during_role("evaluate")
        return self.dispatch.evaluate(held, digest)

    def confirm(self, held, digest):
        self.history.append("confirm")
        self.during_role("confirm")
        return self.dispatch.confirm(held, digest)

    def send(self, held, argv, digest):
        self.history.append("send")
        self.dispatch.send(held, argv, digest)
        self.during_role("send")


ADMITTED = ["approved", "remote", "local", "seal"]
PREPARED = [*ADMITTED, "owner_copy", "verifier_copy", "setup"]
SENT = [*PREPARED, "evaluate", "confirm", "send"]


class Session(unittest.TestCase):
    def setUp(self):
        try:
            self.session = importlib.import_module("scripts.t17_session")
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_session":
                raise
            self.fail("missing one-use local session")

    def invoke(self, a, status="HOLD"):
        output = io.StringIO()
        with (patch.object(t17_intake, "PRODUCTION_CUSTODY", a.root),
              redirect_stderr(output), redirect_stdout(output)):
            actual = self.session.run_once(a.release, a)
        self.assertIs(type(actual), str)
        self.assertEqual((actual, output.getvalue(), a.wrong), (status, "", []))
        if a.dispatch:
            self.assertEqual(a.dispatch.wrong, [])
        self.assertLessEqual(a.history.count("send"), 1)

    def retry_refused(self, a):
        before = (owner.lines(a), list(a.history), list(a.actions))
        self.invoke(a)
        self.assertEqual((owner.lines(a), a.history, a.actions), before)

    def recover(self, a, held):
        closer = Independent(a, held, True)
        with owner.Actor(close.CLOSER).on():
            result = close.close_pair(t17_close, a.release, held, closer)
        self.assertEqual((result, closer.wrong), ("RECOVERED", []))
        self.assertEqual(owner.kinds(a), (*owner.RESERVED, "recover", "resolve"))
        with q.service(a.root) as permit:
            self.assertTrue(permit.valid())

    def test_single_discovery_real_dispatch_then_independent_clean_close(self):
        a = Device(self)
        made = []

        def construct(binding):
            made.append(owner.kinds(a))
            return original(binding)

        original = t17_control.Control
        with patch.object(t17_control, "Control", construct):
            self.invoke(a, "ATTEMPTED")
        self.assertEqual(made, [owner.RESERVED[:-1]])
        self.assertEqual(a.history, SENT)
        self.assertEqual(a.actions, ["lead", "read", "read", "remote", "read"])
        self.assertEqual(a.requests[0][0], control.ARGV)
        self.assertEqual(len(a.requests), 1)
        self.assertEqual(a.source.written, [a.source.envelope()])
        self.assertEqual(a.seen, [owner.f.sha(a.preflight)])
        self.assertEqual(owner.journal(a).held, a.held)
        self.assertEqual(len(a.dispatch.sent), 1)
        self.assertEqual(owner.kinds(a), (*owner.RESERVED, "evaluate", "dispatch"))
        self.retry_refused(a)
        with self.assertRaises(q.Hold), q.service(a.root):
            self.fail("service before independent release")
        closer = Independent(a, a.held, False)
        closer.e["dispatch_evidence"] = a.dispatch.proof()
        with owner.Actor(close.CLOSER).on():
            result = close.close_pair(t17_close, a.release, a.held, closer)
        self.assertEqual((result, closer.wrong), ("CLEAN", []))
        self.assertEqual(owner.kinds(a), (*owner.RESERVED, "evaluate", "dispatch", "recover", "resolve"))
        with q.service(a.root) as permit:
            self.assertTrue(permit.valid())
        self.retry_refused(a)

    def test_watchdog_stays_fenced_between_recovery_and_independent_resolution(self):
        from scripts import magistrate_watchdog as watchdog

        a = Device(self)
        self.invoke(a, "ATTEMPTED")
        closer = Independent(a, a.held, False)
        closer.e["dispatch_evidence"] = a.dispatch.proof()
        permits = []

        def inert_tick(storage):
            watchdog._require_service(storage)
            permits.append(storage.permit)
            return 0

        def check_tick(fenced):
            for dry in (False, True):
                count = len(permits)
                argv = ["tick", "--custody-root", str(a.root)]
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output):
                    rc = watchdog.main(argv + (["--dry-run"] if dry else []))
                self.assertEqual(rc, 0)
                self.assertEqual(len(permits), count if fenced else count + 1)
                if fenced and dry:
                    self.assertIn("decision=FENCED reason=quiet reservation active", output.getvalue())
                self.assertTrue(all(not permit.valid() for permit in permits))

        with (patch.multiple(watchdog, PRODUCTION_CUSTODY=a.root, _run_tick=inert_tick),
              patch.object(watchdog, "real_dependencies", side_effect=AssertionError) as live):
            check_tick(True)
            with owner.Actor(close.CLOSER).on():
                first = t17_close.recover_once(a.release, a.held, closer, retained=closer.retained)
                self.assertEqual(first, "RECOVERY_RECORDED")
                self.assertEqual(owner.kinds(a)[-1], "recover")
                check_tick(True)
                result = t17_close.resolve(a.release, a.held, closer, retained=closer.retained)
            self.assertEqual((result, closer.wrong), ("CLEAN", []))
            check_tick(False)
            live.assert_not_called()
        self.assertEqual(closer.calls.count("recover"), 1)
        self.retry_refused(a)

    def test_closer_cannot_substitute_the_owner_copy_or_an_earlier_seal(self):
        for missing in (True, False):
            with self.subTest(missing=missing):
                a = Device(self)
                self.invoke(a, "ATTEMPTED")
                if missing:
                    a.right = None
                else:
                    a.right["state"] += b"!"
                closer = Independent(a, a.held, False)
                closer.e["dispatch_evidence"] = a.dispatch.proof()
                with owner.Actor(close.CLOSER).on():
                    result = close.close_pair(t17_close, a.release, a.held, closer)
                self.assertEqual((result, closer.calls), ("HOLD", []))
                self.assertEqual(owner.kinds(a), (*owner.RESERVED, "evaluate", "dispatch"))
                self.retry_refused(a)

    def test_no_installation_lookup_before_admit_or_with_service_in_progress(self):
        class Guard(Device):
            def __getattribute__(self, name):
                if name in {"lead", "stamp", "cancelled", "read", "discover", "local", "seal",
                            "owner_copy", "verifier_copy", "setup", "evaluate", "confirm", "send"}:
                    lookups.append((name, owner.kinds(self)))
                return super().__getattribute__(name)

        lookups = []
        a = Guard(self)
        with q.service(a.root):
            self.invoke(a)
        a.marker.touch()
        self.invoke(a)
        self.assertEqual((lookups, owner.kinds(a)), ([], ("provision",)))
        b = Guard(self)
        self.invoke(b, "ATTEMPTED")
        self.assertTrue(lookups)
        for name, stages in lookups:
            self.assertEqual(stages, owner.RESERVED if name in
                             {"owner_copy", "verifier_copy", "setup", "evaluate", "confirm", "send"}
                             else owner.RESERVED[:-1])

    def test_damaged_authority_stop_and_bad_seal_never_reach_setup(self):
        for damage in ("review", "origin", "late", "seal"):
            with self.subTest(damage=damage):
                a = Device(self)
                if damage == "review":
                    a.reviews[next(iter(a.reviews))] += b"!"
                if damage == "origin":
                    a.result["out"] += b"extra stop advertisement"
                if damage == "late":
                    a.during = lambda: setattr(a, "stop", True)
                if damage == "seal":
                    a.source.corrupt = True
                self.invoke(a)
                self.assertEqual(owner.kinds(a), owner.RESERVED[:-1])
                self.assertNotIn("owner_copy", a.history)
                self.assertIsNone(a.dispatch)
                self.retry_refused(a)

    def test_effectful_install_reader_property_cannot_run_or_seal_after_a_stop(self):
        for role in ("stamp", "cancelled", "lead", "read", "discover", "local", "seal"):
            with self.subTest(role=role):
                ran = []

                def trigger(device):
                    ran.append(role)
                    device.marker.touch()
                    return getattr(Device, role).__get__(device)

                device = type("Dynamic", (Device,), {role: property(trigger)})
                a = device(self)
                self.invoke(a)
                self.assertEqual((ran, a.history, a.source.written), ([], [], []))
                self.assertEqual(owner.kinds(a), owner.RESERVED[:-1])
                self.retry_refused(a)

    def test_each_readback_precedes_the_next_role_lookup_under_lock(self):
        class Watch(Device):
            def __getattribute__(self, name):
                if name in {"owner_copy", "verifier_copy", "setup"}:
                    locked = False
                    try:
                        with q.service(self.root):
                            pass
                    except q.Occupied as exc:
                        locked = str(exc) == "busy service"
                    except q.Hold:
                        pass
                    lookups.append((name, list(self.history), locked))
                return super().__getattribute__(name)

        for fail in ("owner_copy", "verifier_copy", None):
            with self.subTest(fail=fail):
                lookups = []
                a = Watch(self)
                if fail:
                    def damage(left, right):
                        (left if fail == "owner_copy" else right)["current"] += b"!"
                    a.change = damage
                self.invoke(a, "HOLD" if fail else "ATTEMPTED")
                end = PREPARED.index(fail) + 1 if fail else len(PREPARED)
                self.assertEqual(lookups, [(PREPARED[i], PREPARED[:i], True)
                                           for i in range(len(ADMITTED), end)])

    def test_invalid_readback_never_starts_setup(self):
        for side in (0, 1):
            for key in ("admission", "state", "current", "enrollment", "extra", "bytes_type"):
                with self.subTest(side=side, key=key):
                    a = Device(self)

                    def damage(*copies):
                        record = copies[side]
                        if key == "enrollment":
                            record[key]["prefix_sha256"] = owner.f.sha(b"unrelated provision")
                        elif key == "extra":
                            record["more"] = True
                        elif key == "bytes_type":
                            record["current"] = bytearray(record["current"])
                        else:
                            record[key] += b"!"

                    a.change = damage
                    self.invoke(a)
                    self.assertEqual(a.history, PREPARED[:5 + side])
                    self.assertEqual(owner.kinds(a), owner.RESERVED)
                    self.retry_refused(a)

    def test_matched_substitutions_and_aliases_do_not_prove_custody(self):
        for defect in ("both", "same", "shared"):
            with self.subTest(defect=defect):
                a = Device(self)

                def damage(left, right):
                    if defect == "both":
                        left["state"] = right["state"] = b"plausible replacement"
                    elif defect == "same":
                        a.right = left
                    else:
                        right["enrollment"] = left["enrollment"]

                a.change = damage
                self.invoke(a)
                self.assertNotIn("setup", a.history)
                self.assertEqual(owner.kinds(a), owner.RESERVED)

    def test_post_publication_failure_forbids_reconstruction_even_with_two_matching_files(self):
        a = Device(self)
        write = q.os.write
        primary = (a.root / owner.LOG).stat().st_ino

        def interrupt(fd, data):
            size = write(fd, data)
            if q.os.fstat(fd).st_ino == primary and json.loads(data)["kind"] == "reserve":
                a.marker.touch()
            return size

        with patch.object(q.os, "write", interrupt):
            self.invoke(a)
        self.assertEqual((a.history, a.held), (ADMITTED, None))
        self.assertEqual((a.root / owner.PEER).read_bytes(), (a.root / owner.LOG).read_bytes())
        self.assertEqual(owner.kinds(a), owner.RESERVED)
        self.retry_refused(a)
        self.recover(a, owner.journal(a).held)
        self.assertTrue(a.marker.exists())

    def test_missing_return_alone_never_reopens_for_setup(self):
        a = Device(self)
        issued = []
        reserve = t17_intake.reserve_once

        def drop(*args):
            issued.append(reserve(*args))
            return None

        with (patch.object(t17_intake, "reserve_once", drop),
              patch.object(q, "open_tx", wraps=q.open_tx) as opens):
            self.invoke(a)
        self.assertEqual(opens.call_count, 1)
        self.assertFalse(a.marker.exists())
        self.assertEqual(owner.kinds(a), owner.RESERVED)
        self.assertEqual((a.history, a.held), (ADMITTED, None))
        recovered = owner.journal(a).held
        self.assertIsInstance(recovered, q.Reservation)
        self.assertEqual(issued, [recovered])
        self.retry_refused(a)
        self.recover(a, recovered)

    def test_launch_conflict_between_owner_transactions_prevents_the_next_effect(self):
        # Admission, setup and dispatch use separate locks. In either gap
        # the durable reservation alone must exclude a service restart.
        original = q.open_tx
        for after in (ADMITTED, PREPARED):
            with self.subTest(after=after[-1]):
                a = Device(self)
                gaps = []

                @contextmanager
                def unlock(*args, **kwargs):
                    with original(*args, **kwargs) as tx:
                        yield tx
                    if a.history == after:
                        try:
                            with q.service(a.root):
                                gaps.append("service admitted")
                        except q.Occupied as exc:
                            gaps.append(str(exc))
                        a.marker.symlink_to(a.root / "absent")

                with patch.object(q, "open_tx", unlock):
                    self.invoke(a)
                self.assertEqual(gaps, ["quiet reservation active"])
                self.assertEqual((a.history, owner.kinds(a)), (after, owner.RESERVED))
                self.assertEqual((a.root / owner.PEER).read_bytes(), (a.root / owner.LOG).read_bytes())
                self.retry_refused(a)
                self.recover(a, owner.journal(a).held)
                self.assertEqual(a.marker.readlink(), a.root / "absent")

    def test_marker_arrives_at_each_setup_edge(self):
        for stage in ("owner_copy", "verifier_copy", "setup"):
            with self.subTest(stage=stage):
                a = Device(self)
                a.during_role = lambda name: a.marker.touch() if name == stage else None
                self.invoke(a)
                self.assertEqual(a.history, PREPARED[:PREPARED.index(stage) + 1])
                self.assertEqual(owner.kinds(a), owner.RESERVED)
                self.retry_refused(a)

    def test_equal_enrollment_replacement_cannot_join_independent_copies_late(self):
        for edge in ("verifier_copy", "lookup", "setup"):
            with self.subTest(edge=edge):
                class Late(Device):
                    def __getattribute__(self, key):
                        if key == "setup" and edge == "lookup":
                            self.right["enrollment"] = self.left["enrollment"]
                        return super().__getattribute__(key)

                a = Late(self)

                def alter(name):
                    if name == edge:
                        a.left["enrollment"] = a.right["enrollment"]

                a.during_role = alter
                self.invoke(a)
                self.assertEqual(a.history, PREPARED if edge == "setup" else PREPARED[:-1])
                self.assertEqual(owner.kinds(a), owner.RESERVED)
                self.retry_refused(a)

    def test_late_input_mutation_blocks_next_effect(self):
        for stage, field in (("verifier_copy", "owner"), ("setup", "verifier"),
                             ("verifier_copy", "release"), ("setup", "held")):
            with self.subTest(stage=stage, field=field):
                a = Device(self)

                def alter(name):
                    if name != stage:
                        return
                    if field == "release":
                        object.__setattr__(a.release, "main", "a" * 40)
                    elif field == "held":
                        object.__setattr__(a.held, "digest", owner.f.sha(b"changed"))
                    else:
                        (a.left if field == "owner" else a.right)["enrollment"].clear()

                a.during_role = alter
                self.invoke(a)
                self.assertEqual(a.history, PREPARED[:PREPARED.index(stage) + 1])
                self.assertEqual(owner.kinds(a), owner.RESERVED)

    def test_setup_returns_original_immutable_bytes_only(self):
        for invalid in (b"", None, True, owner.PRE, bytearray(b"mutable")):
            with self.subTest(invalid=type(invalid)):
                a = Device(self)
                a.preflight = invalid
                self.invoke(a)
                self.assertEqual((a.history, owner.kinds(a)), (PREPARED, owner.RESERVED))
                self.retry_refused(a)

    def test_stop_before_send_retains_spent_intent(self):
        a = Device(self)
        original = a.confirm

        def stop(*args):
            result = original(*args)
            result["vetoes"] = ["stop"]
            return result

        a.confirm = stop
        self.invoke(a)
        self.assertEqual(a.history, SENT[:-1])
        self.assertEqual(owner.kinds(a), (*owner.RESERVED, "evaluate", "dispatch"))
        self.retry_refused(a)

    def test_lost_dispatch_return_preserves_actual_crossing_not_just_intent(self):
        original = t17_owner.dispatch_once
        for sent in (True, False):
            with self.subTest(sent=sent):
                a = Device(self)
                returned = []

                def interrupt(*args, **kwargs):
                    returned.append(original(*args, **kwargs))
                    raise KeyboardInterrupt("private cancellation on return")

                if not sent:
                    def veto(name):
                        if name == "confirm":
                            raise asyncio.CancelledError()
                    a.during_role = veto
                expected = "ATTEMPTED" if sent else "HOLD"
                with patch.object(t17_owner, "dispatch_once", interrupt):
                    self.invoke(a, expected)
                self.assertEqual(returned, [expected])
                self.assertEqual(len(a.dispatch.sent), int(sent))
                self.assertEqual(owner.kinds(a), (*owner.RESERVED, "evaluate", "dispatch"))
                self.retry_refused(a)

    def test_interruption_on_entry_to_forwarder_does_not_report_a_device_send(self):
        a = Device(self)
        entered = []
        role = self.session._Dispatch.send

        def interrupted(adapter):
            forward = role.__get__(adapter)

            def before_entry(*args):
                entered.append(forward)
                raise KeyboardInterrupt("cancelled before forwarding to device")

            return before_entry

        with patch.object(self.session._Dispatch, "send", property(interrupted)):
            self.invoke(a)
        self.assertEqual(len(entered), 1)
        self.assertEqual((a.history, a.dispatch.sent), (SENT[:-1], []))
        self.assertEqual(owner.kinds(a), (*owner.RESERVED, "evaluate", "dispatch"))
        self.retry_refused(a)

    def test_send_is_validated_and_bound_before_evaluation(self):
        a = Device(self)
        a.send = None
        self.invoke(a)
        self.assertEqual((a.history, owner.kinds(a)), (PREPARED, owner.RESERVED))
        b = Device(self)
        replacement = []

        def swap(name):
            if name == "evaluate":
                b.send = lambda *args: replacement.append(args)

        b.during_role = swap
        self.invoke(b, "ATTEMPTED")
        self.assertEqual((b.history, replacement), (SENT, []))
        self.assertEqual(len(b.dispatch.sent), 1)

    def test_cancellation_keeps_prefix_and_never_retries_or_leaks(self):
        for stage in SENT:
            with self.subTest(stage=stage):
                a = Device(self)

                def cancel(name):
                    if name == stage:
                        raise asyncio.CancelledError("synthetic private record")

                a.during_role = cancel
                self.invoke(a, "ATTEMPTED" if stage == "send" else "HOLD")
                self.assertEqual(a.history, SENT[:SENT.index(stage) + 1])
                if stage in ("evaluate", "confirm", "send"):
                    stages = ("evaluate",) if stage == "evaluate" else ("evaluate", "dispatch")
                    self.assertEqual(owner.kinds(a), (*owner.RESERVED, *stages))
                    self.assertEqual(len(a.dispatch.sent), int(stage == "send"))
                self.retry_refused(a)
                if stage == "owner_copy":
                    self.recover(a, owner.journal(a).held)
