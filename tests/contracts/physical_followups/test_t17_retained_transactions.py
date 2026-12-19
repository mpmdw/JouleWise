"""Retained v2 admission at the three transaction boundaries. Synthetic custody only."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from functools import partial
from inspect import Parameter, signature
from io import StringIO
import unittest
from unittest.mock import patch, PropertyMock

from scripts import quiet_interlock as q, t17_close as close, t17_intake as intake, t17_owner as owner
from tests.contracts.physical_followups import test_t17_callback_contract as callbacks
from tests.contracts.physical_followups import test_t17_close as c, test_t17_owner as o

DISPATCH, RECOVER, RESOLVE = OPS = owner.dispatch_once, close.recover_once, close.resolve


class RetainedTransactions(unittest.TestCase):
    def fixture(self, op, *, wrong_prefix=False, drift=None):
        factory = partial(c.Install, prefix_sha256=c.OTHER) if wrong_prefix else c.Install
        with patch.object(c, "Install", factory):
            a = o.Local(self) if op is DISPATCH else c.attempted(self)
        b = a.closer if op is DISPATCH else a
        if drift:
            scope = a.data["scope"] if op is DISPATCH else b.s["scope"]
            scope[drift] = c.st.OTHER.lower() if drift == "control_id" else scope[drift] + 1
            if op is DISPATCH:
                a.final["scope"].update(scope)
                if drift == "owner_birth_us":
                    a.data["ctx"][drift] = a.data["preparation"]["scope"][drift] = scope[drift]
                    a.final["census_ctx"], a.final["census"] = o.census(a.data["ctx"], a.final["at"][1])
                if drift == "control_id":
                    for field in ("storage_ctx", "original", "pre"):
                        a.data[field]["bound"][drift] = scope[drift]
                if drift == "session":
                    for rec in (a.final["census_ctx"], a.final["census"]):
                        rec["scope"][drift] = scope[drift]
                    a.final["census"]["sessions"][0][1] = scope[drift]
            else:
                b.r["scope"].update(scope)
                b.rebind_stop()
        if op is RESOLVE:
            callbacks._recorded(b)  # Bind even a drifted stop into a valid historic recover line.
        return a, b

    def check(self, op, a, b, kwargs, calls=(), spends=(), result="HOLD"):
        before = o.journal(a)
        proofs = {p: p.read_bytes() for p in a.root.glob("quiet-*.commit")}
        primary = deepcopy((a.release, a.held, b.recorded))
        pid, args = (a.held.owner_pid, (o.PRE,)) if op is DISPATCH else (c.CLOSER, ())
        output = StringIO()
        with (o.Actor(pid).on(), patch.object(owner, "dispatched", b.dispatched),
              redirect_stdout(output), redirect_stderr(output)):
            actual = op(a.release, a.held, *args, a, **kwargs)
        self.assertFalse(output.getvalue())
        self.assertEqual((type(actual), actual, a.calls, a.wrong), (str, result, list(calls), []))
        self.assertEqual(len(b.seals), calls.count("opening"))
        if op is DISPATCH:
            self.assertEqual(len(a.sent), calls.count("send"))
        self.assertTrue(primary[:2] == (a.release, a.held))
        self.assertTrue(b.recorded == (b.r if "recover" in calls else primary[2]))
        after = o.journal(a)  # Reinspect both mirrors and every proof under a fresh lock.
        self.assertEqual(after.stages, before.stages + spends)
        self.assertFalse(after.resolved)
        self.assertTrue(after.raw.startswith(before.raw) if spends else after.raw == before.raw)
        self.assertTrue(all(p.read_bytes() == raw for p, raw in proofs.items()))
        with self.assertRaises(q.Occupied), q.service(a.root):
            self.fail("service admitted after refusal")

    def test_keyword_only_and_omission_is_a_silent_hold(self):
        for op in OPS:
            with self.subTest(op=op.__name__):
                self.check(op, *self.fixture(op), {})
                param = signature(op).parameters["retained"]
                self.assertIs(param.kind, Parameter.KEYWORD_ONLY)
                self.assertIsNone(param.default)

    def test_retention_checked_before_and_after_first_role_lookup(self):
        for op in OPS:
            for field in ("admission", "state", "current", "enrollment", "extra", "provision", "lookup"):
                with self.subTest(op=op.__name__, field=field):
                    a, b = self.fixture(op, wrong_prefix=field == "provision")
                    proof = deepcopy(b.retained)
                    if field == "provision":
                        self.assertNotEqual(o.journal(a).digests["provision"], proof["enrollment"]["prefix_sha256"])
                        data = b.e["dispatch_evidence"]["data"]
                        inputs = dict(proof)
                        self.assertIs(intake.matches(a.release, a.held, inputs.pop("admission"),
                                                     data["scope"], **inputs), True)
                    elif field == "enrollment":
                        proof[field]["prefix_sha256"] = c.OTHER
                    elif field == "extra":
                        proof[field] = True
                    elif field != "lookup":
                        proof[field] += b" "
                    original = deepcopy(proof)
                    role = "evaluate" if op is DISPATCH else "stop"
                    method = getattr(a, role)

                    def access():
                        if field == "lookup":
                            proof["state"] += b" "
                        return method

                    getter = PropertyMock(side_effect=access)
                    with patch.object(type(a), role, getter):
                        self.check(op, a, b, dict(retained=proof))
                    self.assertEqual(getter.call_count, int(field == "lookup"))
                    self.assertEqual(original != proof, field == "lookup")

    def test_scope_drift_after_valid_replay_stops_at_first_observation(self):
        for op in OPS:
            for key in ("session", "owner_birth_us", "control_id"):
                with self.subTest(op=op.__name__, key=key):
                    a, b = self.fixture(op, drift=key)
                    calls = ("evaluate",) if op is DISPATCH else ("stop",)
                    self.check(op, a, b, dict(retained=b.retained), calls, calls if op is DISPATCH else ())

    def test_stop_can_preserve_an_equivalent_boot_spelling_through_resolution(self):
        with patch.object(c.f, "BOOT", o.LETTERS):
            b = c.Install(self, refused=True, untouched=True)
        b.s["scope"]["boot"] = o.LETTERS.upper()
        b.r["terminal_sha256"] = c.h(b.s)
        with o.Actor(c.CLOSER).on():
            self.assertEqual(RECOVER(b.release, b.held, b, retained=b.retained), "RECOVERY_RECORDED")
            self.assertEqual(RESOLVE(b.release, b.held, b, retained=b.retained), "RECOVERED")
        self.assertEqual((b.s["scope"]["boot"], b.held.admission.boot), (o.LETTERS.upper(), o.LETTERS))

    def test_callback_mutation_freezes_the_published_prefix(self):
        for op, events in ((DISPATCH, ("evaluate", "confirm", "send")), (RECOVER, ("stop", "recover")),
                           (RESOLVE, ("stop", "recorded_recovery", "evidence", "dispatch",
                                      *("read",) * 7, "finish", "opening"))):
            for index, role in enumerate(events):
                if role == "dispatch" or (role == "read" and index != events.index("read")):
                    continue
                with self.subTest(op=op.__name__, role=role):
                    a, b = self.fixture(op)
                    proof = deepcopy(b.retained)
                    original = getattr(a, role)

                    def change(*args):
                        value = original(*args)
                        if index % 2:
                            proof["current"] += b" "
                        else:
                            proof["enrollment"]["prefix_sha256"] = c.OTHER
                        return value

                    calls = events[:index + 1]
                    spends = ()
                    if op is DISPATCH:
                        spends = ("evaluate",) if not index else ("evaluate", "dispatch")
                    if role == "recover":
                        spends = ("recover",)
                    with patch.object(a, role, change):
                        self.check(op, a, b, dict(retained=proof), calls, spends,
                                   "ATTEMPTED" if role == "send" else "HOLD")
                    self.assertNotEqual(proof, b.retained)
                    if spends:  # A fresh lock with intact retention cannot repeat a spent effect.
                        self.check(op, a, b, dict(retained=b.retained), calls)

    def test_input_change_while_opening_custody_cannot_be_repaired(self):
        for op in OPS:
            with self.subTest(op=op.__name__):
                a, b = self.fixture(op)
                proof = deepcopy(b.retained)
                real = q.open_tx

                def change(*args, **kwargs):
                    # Make the originally wrong copy match by the time we hold the lock.
                    proof.update(b.retained)
                    return real(*args, **kwargs)

                proof["enrollment"]["prefix_sha256"] = c.OTHER
                with o.Actor(a.held.owner_pid if op is DISPATCH else c.CLOSER).on(), \
                     patch.object(q, "open_tx", side_effect=change):
                    args = (o.PRE,) if op is DISPATCH else ()
                    self.assertEqual(op(a.release, a.held, *args, a, retained=proof), "HOLD")
                self.assertFalse(a.calls)
                self.assertFalse(b.seals)
                self.assertFalse(o.journal(a).resolved)

    def test_independent_copies_must_match_each_own_original_bytes(self):
        class Alias(bytes):
            pass

        for field in ("admission", "current", "state"):
            a, b = self.fixture(DISPATCH)
            self.check(DISPATCH, a, b, dict(retained=dict(b.retained, **{field: Alias(b.retained[field])})))
        for field in ("custody", "opening_sha256", "release_sha256", "prefix_sha256"):
            a, b = self.fixture(DISPATCH)
            proof = deepcopy(b.retained)
            proof["enrollment"][field] = c.OTHER
            self.check(DISPATCH, a, b, dict(retained=proof))
