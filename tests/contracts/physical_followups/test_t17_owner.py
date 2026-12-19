"""One-use controller tests, journal contract v2. The only send edge records arguments in memory.

Every identity, clock, owner and observation is synthetic. No sidecar record exists in v2:
the evaluation and the intent are the journal's evaluate and dispatch lines.
"""

import asyncio
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
import importlib
import io
import json
import os
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_census, t17_launch, t17_release, t17_storage
from tests.contracts.physical_followups import test_t17_census as p
from tests.contracts.physical_followups import test_t17_close as close
from tests.contracts.physical_followups import test_t17_launch as l
from tests.contracts.physical_followups import test_t17_release as r
from tests.contracts.physical_followups import test_t17_terminal as f


PRE = f.sha(b"verified original preflight through census")
LOG, PEER = "watchdog.lock", "quiet-owner.log"
LEGACY = ("t17-s0-a1.admit", "t17-s0-a1.evaluate", "t17-s0-a1.intent")
RESERVED = ("provision", "admit", "reserve")
LETTERS = "abcdef12-3456-4abc-8def-0123456789ab"
at = close.at


class Actor:
    """Synthetic process identity. Every custody entry appears owned by the grant uid."""

    def __init__(self, pid=l.OWNER, uid=p.UID):
        self.pid, self.uid = pid, uid

    @contextmanager
    def on(self):
        def view(real):
            def read(*args, **kwargs):
                s = real(*args, **kwargs)
                return os.stat_result(tuple(s[:4]) + (p.UID,) + tuple(s[5:]))
            return read
        with (patch.object(os, "getpid", lambda: self.pid), patch.object(os, "geteuid", lambda: self.uid),
              patch.object(os, "stat", view(os.stat)), patch.object(os, "fstat", view(os.fstat))):
            yield self


def census(ctx, stamp):
    policy, seen = p.boundary()
    binding = dict(policy["scope"], boot=ctx["boot"].lower(), release_sha256=ctx["release_sha256"],
                   reservation_sha256=ctx["reservation_sha256"])
    policy.update(scope=binding, bounds_ns=[stamp - l.NS, stamp])
    seen.update(scope=binding.copy(), span_ns=[stamp - l.NS + 1, stamp - 1])
    old, _ = policy["chain"][0]
    pid, birth = ctx["owner_pid"], ctx["owner_birth_us"]
    policy["chain"][0] = [pid, birth]
    for row in seen["table"] + [d["row"] for d in seen["details"]]:
        if row[0] == old:
            row[:2] = pid, birth
        elif row[2] == old:
            row[1:3] = birth + 1, pid
    for detail in seen["details"]:
        if detail["row"][2] == pid:
            detail["parent_birth_us"] = birth
    return policy, seen


def lines(a):
    return (a.root / LOG).read_bytes().splitlines(keepends=True)


def kinds(a):
    return tuple(json.loads(row)["kind"] for row in lines(a))


def legacy(kind, fields):
    """The v1 sidecar bytes for the same fields. Never a v2 record."""
    record = dict(fields, schema=f"joulewise.t17.s0.a1.{kind}.v1")
    return json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"


def journal(a, spend=None):
    """A real, fully inspected state from a fresh transaction of the independent actor."""
    doc = json.loads(a.release.document)
    with Actor(close.CLOSER).on(), q.open_tx(a.root, expected_release=a.release.digest,
                                             expected_commitment=doc["opening_sha256"],
                                             expected_uid=doc["uid"]) as tx:
        return tx.spend(*spend) if spend else tx.state


class Local:
    def __init__(self, case, final=2):
        self.case = case
        self.closer = a = close.Install(case)
        self.root, self.release, self.held = a.root, a.release, a.held
        c = a.e["launch_ctx"]
        with patch.object(l, "at", at):
            prep = l.prepared(c)
        prep["dispatch"] = at(c["armed_at"] + 1)
        policy, seen = census(c, at(c["armed_at"] + final)[1])
        scope = {k: a.s["scope"][k] for k in (*t17_launch.terminal.BINDINGS, "owner_pid",
                  "owner_birth_us", "session", "uid", "control_id", "admission_sha256")}
        self.data = dict(scope=scope, preflight_sha256=PRE, source_sha256=f.sha(b"verified host"),
                         ctx=c, preparation=prep, storage_ctx=a.r["storage_ctx"],
                         original=a.e["original"], pre=a.e["pre"], failures=[], vetoes=[])
        self.final = dict(scope=scope.copy(), at=at(c["armed_at"] + final), source_sha256=f.sha(b"final gates"),
                          census_ctx=policy, census=seen, intent_sha256=None, failures=[], vetoes=[])
        self.calls, self.sent, self.wrong = [], [], []
        self.change = self.late = lambda: None
        self.fault, self.who = None, None

    def call(self, held, name, last):
        self.calls.append(name)
        if held != self.held:
            self.wrong.append("reservation")
        try:
            with q.service(self.root):
                self.wrong.append("overlapping service")
        except q.Occupied as exc:
            if str(exc) != "busy service":
                self.wrong.append("unlocked")
        except q.Hold:
            self.wrong.append("missing service mutex")
        # The spend for this callback is already complete, mirrored and published.
        proof = self.root / f"quiet-{last}.commit"
        if (kinds(self) != (*RESERVED, "evaluate", "dispatch")[:3 + (last != "evaluate") + 1]
                or (self.root / PEER).read_bytes() != (self.root / LOG).read_bytes()
                or stat.S_IMODE(proof.stat().st_mode) != 0o400
                or any(os.path.lexists(self.root / name) for name in LEGACY)):
            self.wrong.append(name + " before its spend was published")
        if self.fault and self.fault[0] == name:
            raise self.fault[1](f.SENTINEL)

    def evaluate(self, held, source):
        self.call(held, "evaluate", "evaluate")
        if source != PRE:
            self.wrong.append("preflight")
        return self.data

    def confirm(self, held, digest):
        self.call(held, "confirm", "dispatch")
        if digest != f.sha(lines(self)[4]):
            self.wrong.append("confirm did not get the dispatch line digest")
        if self.final["intent_sha256"] is None:
            self.final["intent_sha256"] = digest
        self.change()
        return self.final

    def send(self, held, argv, digest):
        self.sent.append(argv)
        self.call(held, "send", "dispatch")
        if digest != f.sha(lines(self)[4]):
            self.wrong.append("unbound send")
        self.late()

    def proof(self):
        rows = lines(self)
        return dict(evaluation=rows[3], intent=rows[4], data=self.data, final=self.final)


class Fixture(unittest.TestCase):
    def test_setup_is_coherent_before_any_controller(self):
        a = Local(self)
        d = a.data
        self.assertTrue(t17_census.clean(a.final["census_ctx"], a.final["census"]))
        self.assertTrue(t17_storage.prepared(d["storage_ctx"], d["original"], d["pre"]))
        self.assertIsNotNone(t17_launch.prepared(d["ctx"], d["preparation"]))
        self.assertIsNotNone(t17_launch.prepared(d["ctx"], dict(d["preparation"], dispatch=a.final["at"])))
        self.assertTrue(t17_launch.claimed(d["ctx"], a.closer.e["transfer"]))
        # The shared fixture stops at reserve. No evaluation or dispatch exists before the owner.
        self.assertEqual(kinds(a), RESERVED)
        state = journal(a)
        self.assertEqual((state.stage, state.held, state.release), ("reserve", a.held, a.release.digest))
        self.assertEqual(f.sha(b"".join(lines(a))), a.held.digest)


class Base(unittest.TestCase):
    def setUp(self):
        try:
            self.owner = importlib.import_module("scripts.t17_owner")
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_owner":
                raise
            self.fail("missing single-use owner")

    def run_one(self, a, expected="HOLD", pid=l.OWNER, uid=p.UID, release=None, held=None, pre=PRE,
                install=None):
        out, sent, calls = io.StringIO(), len(a.sent), a.calls.count("send")
        a.who = Actor(pid, uid)
        with a.who.on(), redirect_stdout(out), redirect_stderr(out):
            # Nothing may escape, including cancellation. The status is the whole result.
            result = self.owner.dispatch_once(release or a.release, held or a.held, pre, install or a)
        self.assertIs(type(result), str)
        self.assertEqual(result, expected)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(a.wrong, [])
        # ATTEMPTED exactly when this call crossed the send boundary, and never twice.
        self.assertEqual((len(a.sent) - sent, a.calls.count("send") - calls), (int(result == "ATTEMPTED"),) * 2)
        self.assertLessEqual(len(a.sent), 1)
        with Actor().on(), self.assertRaises(q.Hold):
            with q.service(a.root):
                self.fail("service after dispatch")

    def spent(self, a, calls, stages):
        """A later call is a fresh lock. It can neither evaluate, confirm nor send again."""
        self.assertEqual(a.calls, calls)
        self.assertEqual(kinds(a), (*RESERVED, *stages))
        before, sent = (a.root / LOG).read_bytes(), list(a.sent)
        self.run_one(a)
        self.assertEqual((a.calls, a.sent, (a.root / LOG).read_bytes()), (calls, sent, before))


class Once(Base):
    def test_one_shot_and_real_dispatch_replay(self):
        a = Local(self)
        self.run_one(a, "ATTEMPTED")
        with patch.object(l, "CUSTODY", str(a.root)):
            self.assertEqual(a.sent, [l.expected(a.data["ctx"])])
        self.spent(a, ["evaluate", "confirm", "send"], ("evaluate", "dispatch"))
        self.assertEqual((a.root / PEER).read_bytes(), (a.root / LOG).read_bytes())
        self.assertFalse([n for n in os.listdir(a.root) if n.startswith("t17-s0-a1.")])

        # Exact v2 bytes. The reservation prefix, not a standalone payload, links both lines.
        rows = lines(a)
        reserved = b"".join(rows[:3])
        self.assertEqual(f.sha(reserved), a.held.digest)
        evaluation = dict(main=a.release.main, release_sha256=a.release.digest,
                          admission_sha256=a.held.admission.evidence_sha256,
                          reservation_sha256=a.held.digest, owner_pid=l.OWNER, preflight_sha256=PRE)
        self.assertEqual(rows[3], q._line("evaluate", reserved, evaluation))
        intent = json.loads(rows[4])
        self.assertEqual(set(intent["fields"]), {"evaluation_sha256", "evidence_sha256", "argv_sha256"})
        self.assertEqual(intent["fields"]["evaluation_sha256"], f.sha(rows[3]))
        self.assertEqual(rows[4], q._line("dispatch", reserved + rows[3], intent["fields"]))
        self.assertEqual(a.final["intent_sha256"], f.sha(rows[4]))
        for row in rows[3:]:
            self.assertNotIn(str(a.root).encode(), row)
            self.assertNotIn(b"launch_cadence_span", row)

        state = journal(a)
        self.assertEqual(state.stage, "dispatch")
        args = [a.release, a.held, a.data["ctx"], a.final["at"], a.proof()]
        self.assertIs(self.owner.dispatched(*args, state=state), True)
        with self.assertRaises(TypeError):
            self.owner.dispatched(*args)
        for name, bad in (("evaluation", rows[3] + b"\n"), ("intent", rows[4] + b"\n"),
                          ("evaluation", rows[4]), ("intent", rows[3]),
                          ("evaluation", legacy("evaluate", evaluation)),
                          ("intent", legacy("intent", intent["fields"])),
                          ("intent", q._line("dispatch", rows[3], intent["fields"])),
                          ("evaluation", rows[3].decode()), ("intent", f.sha(rows[4]))):
            with self.subTest(record=name, bad=bad[:40]):
                self.assertIs(self.owner.dispatched(*args[:-1], dict(args[-1], **{name: bad}), state=state), False)
        for key, bad in ((("data", "pre", "sample", "tick"), 1),
                         (("data", "source_sha256"), close.OTHER),
                         (("data", "preflight_sha256"), close.OTHER),
                         (("final", "census", "remote"), ["ssh"]),
                         (("final", "intent_sha256"), close.OTHER),
                         (("final", "intent_sha256"), f.sha(rows[3]))):
            proof = deepcopy(a.proof())
            f.amend(proof, key, bad)
            self.assertIs(self.owner.dispatched(*args[:-1], proof, state=state), False, key)
        self.assertIs(self.owner.dispatched(*args[:3], at(f.T0 + 4), args[-1], state=state), False)
        self.assertIs(self.owner.dispatched(a.release, replace(a.held, digest=close.OTHER), *args[2:],
                                            state=state), False)

        # Replay needs the real inspected history at dispatch or recover and never an earlier,
        # foreign, reconstructed or caller-shaped one.
        other = Local(self)
        early = journal(other)
        self.run_one(other, "ATTEMPTED")
        self.assertNotEqual(lines(other)[3], rows[3])
        payloads = state.payloads
        forged = q._line("dispatch", reserved + rows[3], dict(intent["fields"], argv_sha256=close.OTHER))
        shape = dict(raw=state.raw, stages=state.stages, stage=state.stage, digests=state.digests,
                     payloads=payloads, release=state.release, commitment=state.commitment,
                     held=state.held, resolved=False)
        for label, bad in (("absent", None), ("reserve", early), ("another enrollment", journal(other)),
                           ("raw", state.raw), ("map", shape), ("look-alike", SimpleNamespace(**shape)),
                           ("other line", replace(state, raw=reserved + rows[3] + forged)),
                           ("other digest", replace(state, digests=dict(state.digests, dispatch=f.sha(forged)))),
                           ("other link", replace(state, digests=dict(state.digests, evaluate=close.OTHER))),
                           ("truncated", replace(state, raw=reserved + rows[3], stages=state.stages[:4],
                                                 stage="evaluate")),
                           ("stage", replace(state, stage="resolve")),
                           ("bytes", replace(state, raw=state.raw + b"\n")),
                           ("held", replace(state, held=other.held)),
                           ("release", replace(state, release=close.OTHER)),
                           ("commitment", replace(state, commitment=close.OTHER))):
            with self.subTest(state=label):
                self.assertIs(self.owner.dispatched(*args, state=bad), False)
        self.assertEqual(state.payloads, payloads)
        later = journal(a, ("recover", dict(verifier_pid=close.CLOSER, terminal_sha256=close.OTHER,
                                            stop_kind="terminal")))
        self.assertEqual(later.stage, "recover")
        self.assertIs(self.owner.dispatched(*args, state=later), True)
        self.assertIs(self.owner.dispatched(*args, state=state), True)

    def test_handoff_bound_to_exact_grant_and_first_admission(self):
        a = Local(self)
        c = a.data["ctx"]
        self.assertEqual(self.owner.admission(a.release, a.held), json.loads(a.release.document))
        self.assertIs(self.owner.bound(a.release, a.held, c), True)
        for field, bad in (("boot", p.BOOT), ("owner_pid", 42), ("uid", False), ("last_arm", f.T0 + 6),
                           ("expires_at", c["expires_at"] + 1), ("recovery_s", 999),
                           ("reservation_begin", at(r.AT + 1)), ("reservation_end", at(f.T0 + 20_000)),
                           ("output", "/fake/" + c["output"].split("/")[-1]), ("repo", "/fake/" + l.REPO),
                           ("custody", "/fake/magistrate"), ("python", l.PY + "3"),
                           ("pin", "a" * 40), ("part1_build", "25G429"), ("extra", True),
                           ("allowed_t0", [f.T0 - 30, f.T0 + 6]), ("allowed_t0", [f.T0, f.T0]),
                           ("t0", f.T0 + 6), ("t0", f.T0 - 31), ("armed_at", f.T0 + 11),
                           ("sampler_sha256", close.OTHER)):
            self.assertIs(self.owner.bound(a.release, a.held, dict(c, **{field: bad})), False, field)
        for key, bad in (("wall_ns", (f.T0 - 1) * l.NS), ("end_ns", 2**62),
                         ("boot", p.BOOT), ("evidence_sha256", "0" * 64)):
            held = replace(a.held, admission=replace(a.held.admission, **{key: bad}))
            self.assertIsNone(self.owner.admission(a.release, held))
        self.run_one(a, pid=l.OWNER + 1)
        self.run_one(a, uid=p.UID + 1)
        self.run_one(a, held=replace(a.held, digest=close.OTHER))
        self.run_one(a, held=replace(a.held, owner_pid=l.OWNER + 1), pid=l.OWNER + 1)
        # The true digest does not carry a different clock pair past the enrolled reservation.
        moved = replace(a.held.admission, monotonic_ns=a.held.admission.monotonic_ns + 1)
        self.assertIsNotNone(self.owner.admission(a.release, replace(a.held, admission=moved)))
        self.run_one(a, held=replace(a.held, admission=moved))
        self.run_one(a, pre="")
        self.run_one(a, pre="0" * 64)
        self.run_one(a, release=replace(a.release, document=a.release.document + b" "))
        self.run_one(a, release=replace(a.release, reserved_end_ns=a.release.reserved_end_ns + 1))
        # A static entry refusal reaches no source and writes no spend.
        self.assertFalse(a.calls)
        self.assertEqual(kinds(a), RESERVED)

    def test_setup_budget_is_checked_at_admission_and_is_no_floor_on_real_setup(self):
        root = close.Install(self).root
        # The grant allows T0 up to BASE + 5 and this context uses T0 = BASE. A real setup may
        # finish before admission + setup_s. Only the 780 s of mandatory waits is a floor.
        for setup_s, early, valid in ((1200, 0, True), (1805, 0, True), (1805, 1, None),
                                      (1200, 605, True), (1200, 606, None),
                                      (780, 1020, True), (780, 1021, False), (780, 1026, None)):
            with self.subTest(setup_s=setup_s, early=early):
                # early moves the real admission later than the fixture's BASE - 1800.
                doc = dict(r.private(), setup_s=setup_s)
                doc["paths"]["custody"] = str(root)
                release = t17_release.verify(*r.inputs(doc))
                self.assertIsNotNone(release)
                adm = q.Admission(f.BOOT, f.sha(b"independent admission"), *at(r.AT + early),
                                  release.reserved_end_ns)
                held = q.Reservation(adm, l.OWNER, f.sha(b"three reserved lines"))
                self.assertIs(self.owner.admission(release, held) is not None, valid is not None)
                c = dict(l.ctx(), **doc["paths"])
                c.update(release_sha256=release.digest, reservation_sha256=held.digest,
                         reservation_begin=at(r.AT + early), reservation_end=at(doc["reserved_end"]),
                         last_arm=doc["last_arm"], expires_at=doc["expires_at"],
                         allowed_t0=list(doc["allowed_t0"]))
                self.assertIs(self.owner.bound(release, held, c), bool(valid))

    def test_boot_value_is_compared_across_separately_checked_spellings(self):
        root = close.Install(self).root
        for grant, signed, launch, valid in (
                (LETTERS, LETTERS, LETTERS, True), (LETTERS, LETTERS.upper(), LETTERS, True),
                (LETTERS, LETTERS.upper(), LETTERS.upper(), False),
                (LETTERS, LETTERS.title(), LETTERS, None), (LETTERS, p.BOOT, LETTERS, None),
                (LETTERS, LETTERS.replace("-", ""), LETTERS, None), (LETTERS, "{" + LETTERS + "}", LETTERS, None)):
            with self.subTest(grant=grant, signed=signed, launch=launch):
                doc = dict(r.private(), boot=grant)
                doc["paths"]["custody"] = str(root)
                release = t17_release.verify(*r.inputs(doc))
                self.assertIsNotNone(release)
                adm = q.Admission(signed, f.sha(b"independent admission"), *at(r.AT), release.reserved_end_ns)
                held = q.Reservation(adm, l.OWNER, f.sha(b"three reserved lines"))
                got = self.owner.admission(release, held)
                self.assertIs(got is not None, valid is not None)
                if got is not None:
                    # Both signed forms survive. Nothing is rewritten to a canonical spelling.
                    self.assertEqual((got["boot"], held.admission.boot), (grant, signed))
                c = dict(l.ctx(), **doc["paths"])
                c.update(release_sha256=release.digest, reservation_sha256=held.digest, boot=launch,
                         reservation_begin=at(r.AT), reservation_end=at(doc["reserved_end"]), last_arm=doc["last_arm"],
                         expires_at=doc["expires_at"], allowed_t0=list(doc["allowed_t0"]))
                self.assertIs(self.owner.bound(release, held, c), bool(valid))

    def test_storage_may_sign_the_other_spelling_and_census_stays_lowercase(self):
        for target, value, expected in ((None, None, "ATTEMPTED"), ("storage", LETTERS.upper(), "ATTEMPTED"),
                                        ("scope", LETTERS.upper(), "ATTEMPTED"),
                                        ("storage", p.BOOT, "HOLD"), ("scope", p.BOOT, "HOLD"),
                                        ("census", LETTERS.upper(), "HOLD")):
            with self.subTest(target=target, value=value):
                with patch.object(f, "BOOT", LETTERS):
                    a = Local(self)
                self.assertEqual(a.data["ctx"]["boot"], LETTERS)
                # The storage comparator signs its samples in uppercase, whatever the binding.
                todo = [a.data["original"], a.data["pre"]]
                while todo:
                    node = todo.pop()
                    if type(node) is dict:
                        if "boot" in node and "bound" not in node:
                            node["boot"] = LETTERS.upper()
                        todo.extend(node.values())
                if target == "storage":
                    a.data["storage_ctx"]["bound"]["boot"] = value
                elif target == "scope":
                    a.data["scope"]["boot"] = a.final["scope"]["boot"] = value
                elif target == "census":
                    a.final["census_ctx"]["scope"]["boot"] = a.final["census"]["scope"]["boot"] = value
                d = a.data
                if expected == "ATTEMPTED":
                    self.assertTrue(t17_storage.prepared(d["storage_ctx"], d["original"], d["pre"]))
                self.run_one(a, expected)
                if expected == "ATTEMPTED":
                    proof, state = a.proof(), journal(a)
                    self.assertIs(self.owner.dispatched(a.release, a.held, d["ctx"], a.final["at"], proof,
                                                        state=state), True)
                    # The exact signed spelling is sealed. A respelled record is another record.
                    again = deepcopy(proof)
                    again["data"]["storage_ctx"]["bound"]["boot"] = (
                        LETTERS if target == "storage" else LETTERS.upper())
                    self.assertIs(self.owner.dispatched(a.release, a.held, d["ctx"], a.final["at"], again,
                                                        state=state), False)

    def test_source_records_are_role_specific_and_projectable_at_close(self):
        for target in ("evaluation", "confirmation", "same", "route"):
            with self.subTest(target=target):
                a = Local(self)
                if target == "route":
                    for row in (a.final["census_ctx"], a.final["census"]):
                        row["routes"]["login"] = "0" * 64
                    self.assertIs(t17_census.clean(a.final["census_ctx"], a.final["census"]), False)
                elif target == "same":
                    a.final["source_sha256"] = a.data["source_sha256"]
                else:
                    record = a.data if target == "evaluation" else a.final
                    record["source_sha256"] = a.held.admission.evidence_sha256
                with patch.object(t17_census, "clean", wraps=t17_census.clean) as checked:
                    self.run_one(a)
                if target == "route":
                    # Retained admission may call the census. The malformed
                    # confirmation must be rejected before its own census.
                    self.assertFalse(any(call.args[0]["scope"]["stage"] == "dispatch"
                                         for call in checked.call_args_list))
                self.assertEqual(a.calls, ["evaluate"] if target == "evaluation" else ["evaluate", "confirm"])
                self.assertFalse(a.sent)

    def test_reject_setup_without_ever_confirming(self):
        for route, value in [
            (("scope", "owner_birth_us"), 1), (("scope", "session"), 0),
            (("scope", "control_id"), p.BOOT), (("scope", "admission_sha256"), close.OTHER),
            (("preflight_sha256",), close.OTHER), (("source_sha256",), ""),
            (("ctx", "last_arm"), f.T0 + 11), (("pre", "census_begin_ns"), at(f.T0 - 179)[1]),
            (("pre", "preflight_begin_ns"), at(f.T0 - 490)[1]),
            (("original", "open_files"), ["busy"]), (("pre", "sample", "settled_s"), 59),
            (("storage_ctx", "reserved_ns"), at(r.AT + 1)[1]),
            (("preparation", "frequency", "raw_word"), 1),
            (("preparation", "t0_plan", "out"), b"{}"),
            (("preparation", "network_off", "epoch_s"), f.T0 - 779.999),
            (("preparation", "network_off", "monotonic_s"), at(f.T0 - 780)[1] / l.NS + .00001),
            (("preparation", "dispatch"), at(f.T0 + 422)),
            (("preparation", "scope", "sampler_sha256"), close.OTHER),
            (("vetoes",), ["pending work"]), (("failures",), ["power"]),
            ((), None), ((), "ATTEMPTED"),
        ]:
            with self.subTest(route=route, value=value):
                a = Local(self)
                if route:
                    f.amend(a.data, route, value)
                else:
                    a.data = value
                self.run_one(a)
                self.spent(a, ["evaluate"], ("evaluate",))

    def test_final_stop_binding_and_strict_clocks(self):
        for route, value in [
            (("scope", "control_id"), p.BOOT), (("scope", "owner_pid"), 999),
            (("source_sha256",), "0" * 64), (("intent_sha256",), close.OTHER),
            (("failures",), ["late debt"]), (("vetoes",), ["STOP"]),
            (("at",), at(f.T0 + 901)), (("at",), at(f.T0 + 1)),
            (("census", "jobs"), ["agent"]), (("census", "remote"), ["ssh"]),
            (("census_ctx", "scope", "stage"), "admission"),
            (("census_ctx", "bounds_ns"), [at(r.AT)[1], at(f.T0 + 900)[1]]),
            ((), None), ((), True),
        ]:
            with self.subTest(route=route, value=value):
                a = Local(self)
                if route:
                    f.amend(a.final, route, value)
                else:
                    a.final = value
                self.run_one(a)
                self.spent(a, ["evaluate", "confirm"], ("evaluate", "dispatch"))
        # A v1 standalone record hash is not the intent. Only the real dispatch line digest is.
        a = Local(self)
        a.change = lambda: a.final.update(
            intent_sha256=f.sha(legacy("intent", json.loads(lines(a)[4])["fields"])))
        self.run_one(a)
        self.assertFalse(a.sent)
        # The final stamp is strictly after the preparation check and leaves the whole 180 s
        # handoff before A + 600, on each clock separately. A is T0 + 1 in this fixture.
        for offset, axis, extra, expected in ((1, None, 0, "HOLD"), (2, 0, -l.NS, "HOLD"), (2, 1, -l.NS, "HOLD"),
                                              (420, None, 0, "ATTEMPTED"), (420, 0, 1, "HOLD"), (420, 1, 1, "HOLD"),
                                              (421, None, 0, "HOLD")):
            with self.subTest(offset=offset, axis=axis, extra=extra):
                a = Local(self, final=offset)
                if axis is not None:
                    a.final["at"][axis] += extra
                if axis == 1 and extra > 0:
                    a.final["census_ctx"]["bounds_ns"][1] += extra
                self.assertTrue(t17_census.clean(a.final["census_ctx"], a.final["census"]))
                self.run_one(a, expected)
                self.assertEqual(a.calls, ["evaluate", "confirm", "send"][:2 + (expected == "ATTEMPTED")])

    def test_census_of_another_actor_cannot_complete_the_transaction(self):
        for key, value in (("release_sha256", close.OTHER), ("session", 310), ("boot", p.BOOT)):
            a = Local(self)
            for rec in (a.final["census_ctx"], a.final["census"]):
                rec["scope"][key] = value
            if key == "session":
                a.final["census"]["sessions"][0][1] = value
            self.assertTrue(t17_census.clean(a.final["census_ctx"], a.final["census"]))
            self.run_one(a)
            self.assertEqual(a.sent, [])

    def test_status_counts_only_a_crossed_send_even_under_cancellation(self):
        for fault in ("evaluate", "confirm", "send"):
            for error in (OSError, SystemExit, KeyboardInterrupt, asyncio.CancelledError, GeneratorExit):
                with self.subTest(fault=fault, error=error.__name__):
                    a = Local(self)
                    a.fault = (fault, error)
                    self.run_one(a, "ATTEMPTED" if fault == "send" else "HOLD")
                    self.assertEqual(len(a.sent), int(fault == "send"))
                    self.spent(a, ["evaluate", "confirm", "send"][:1 + ["evaluate", "confirm", "send"].index(fault)],
                               ("evaluate", "dispatch")[:1 + (fault != "evaluate")])

    def test_adapter_roles_are_fixed_before_the_first_spend(self):
        for missing in ("evaluate", "confirm", "send"):
            for value in (None, "send"):
                with self.subTest(missing=missing, value=value):
                    a = Local(self)
                    setattr(a, missing, value)
                    self.run_one(a)
                    self.assertEqual((a.calls, a.sent, kinds(a)), ([], [], RESERVED))

    def test_changing_custody_actor_or_a_returned_record_before_send(self):
        def proof(a, mode):
            os.chmod(a.root / "quiet-dispatch.commit", mode)

        for label, change in (
                ("data", lambda a: a.data.update(source_sha256=close.OTHER)),
                ("nested data", lambda a: a.data["preparation"]["census"][0].update(top_foreign_pct=1)),
                ("retyped data", lambda a: a.data["pre"]["sample"].update(tick=float(a.data["pre"]["sample"]["tick"]))),
                ("log", lambda a: (a.root / LOG).write_bytes(b"")),
                ("peer", lambda a: (a.root / PEER).write_bytes(b"".join(lines(a)[:4]))),
                ("proof mode", lambda a: proof(a, 0o600)),
                ("earlier proof", lambda a: os.rename(a.root / "quiet-evaluate.commit", a.root / "moved")),
                ("alias", lambda a: os.link(a.root / LOG, a.root / "alias")),
                ("legacy name", lambda a: (a.root / LEGACY[2]).symlink_to(a.root / "absent")),
                ("pid", lambda a: setattr(a.who, "pid", l.OWNER + 1)),
                ("uid", lambda a: setattr(a.who, "uid", p.UID + 1))):
            with self.subTest(change=label):
                a = Local(self)
                a.change = lambda: change(a)
                self.run_one(a)
                self.assertEqual((a.calls, a.sent), (["evaluate", "confirm"], []))
        # The same holds after confirm has returned and passed its gate. The pure final checks
        # run in that window, so the hook below changes state from inside one of them.
        real = t17_census.clean
        for label, change in (
                ("typed", lambda a: vars(a.held).update(owner_pid=l.OWNER + 1)),
                ("final", lambda a: a.final.update(source_sha256=close.OTHER)),
                ("data", lambda a: a.data.update(source_sha256=close.OTHER)),
                ("proof mode", lambda a: proof(a, 0o600)),
                ("peer", lambda a: (a.root / PEER).write_bytes(b"".join(lines(a)[:4]))),
                ("legacy name", lambda a: (a.root / LEGACY[0]).touch()),
                ("pid", lambda a: setattr(a.who, "pid", l.OWNER + 1))):
            with self.subTest(before_send=label):
                a = Local(self)
                seen = []

                def late(*args):
                    result = real(*args)
                    seen.append(result)
                    change(a)
                    return result

                with patch.object(t17_census, "clean", late):
                    self.run_one(a)
                self.assertEqual((seen, a.calls, a.sent), ([True], ["evaluate", "confirm"], []))
        # After the boundary nothing can take the attempt back, and nothing is appended.
        for label, change in (("final", lambda a: a.final.update(vetoes=["late"])),
                              ("data", lambda a: a.data.update(source_sha256=close.OTHER)),
                              ("log", lambda a: (a.root / LOG).write_bytes(b"")),
                              ("pid", lambda a: setattr(a.who, "pid", l.OWNER + 1))):
            with self.subTest(after_send=label):
                a = Local(self)
                before = (a.root / PEER).read_bytes
                a.late = lambda: change(a)
                self.run_one(a, "ATTEMPTED")
                self.assertEqual(len(a.sent), 1)
                self.assertEqual(len(before().splitlines()), 5)
                sent = list(a.calls)
                self.run_one(a)
                self.assertEqual((a.calls, len(a.sent)), (sent, 1))

    def test_sync_failure_and_short_writes_consume_the_transaction(self):
        # Each spend is one directory sync, three writes and four data syncs. The fourth
        # follows publication, so a complete visible proof still returns nothing.
        for edge, count in (("data", 8), ("name", 2), ("short", 6)):
            for index in range(1, count + 1):
                with self.subTest(edge=edge, index=index):
                    a = Local(self)
                    reserved = (a.root / LOG).read_bytes()
                    where, attr = {"data": (q, "_sync_data"), "name": (os, "fsync"), "short": (os, "write")}[edge]
                    real = getattr(where, attr)
                    seen = 0
                    def fail(fd, *args):
                        nonlocal seen
                        if edge != "name" or stat.S_ISDIR(os.fstat(fd).st_mode):
                            seen += 1
                        if seen == index:
                            if edge == "short":
                                return real(fd, args[0][:5])
                            raise OSError(f.SENTINEL)
                        return real(fd, *args)
                    with patch.object(where, attr, side_effect=fail):
                        self.run_one(a)
                    self.assertGreaterEqual(seen, index)
                    first = index <= count // 2
                    self.assertEqual(a.calls, [] if first else ["evaluate"])
                    self.assertTrue((a.root / LOG).read_bytes().startswith(reserved))
                    self.assertTrue(os.path.lexists(a.root / "quiet-evaluate.commit"))
                    self.run_one(a)
                    self.assertFalse(a.sent)
                    self.assertEqual(a.calls, [] if first else ["evaluate"])

    def test_preexisting_legacy_name_torn_link_or_competing_lock(self):
        for name in LEGACY:
            for kind in ("dangling", "link", "file", "directory"):
                with self.subTest(name=name, kind=kind):
                    a = Local(self)
                    untouched = a.root / "keep"
                    untouched.write_bytes(b"keep")
                    path = a.root / name
                    if kind == "file":
                        path.touch(mode=0o600)
                    elif kind == "directory":
                        path.mkdir()
                    else:
                        path.symlink_to(untouched if kind == "link" else a.root / "absent")
                    self.run_one(a)
                    self.assertEqual(untouched.read_bytes(), b"keep")
                    self.assertTrue(os.path.lexists(path))
                    self.assertEqual((a.calls, kinds(a)), ([], RESERVED))
        a = Local(self)
        doc = json.loads(a.release.document)
        with Actor(close.CLOSER).on(), q.open_tx(a.root, expected_release=a.release.digest,
                                                 expected_commitment=doc["opening_sha256"],
                                                 expected_uid=doc["uid"]):
            self.run_one(a)
        self.assertEqual((a.calls, kinds(a)), ([], RESERVED))
        # The refused entry wrote nothing. Retry policy belongs to the installation's own record.

    def test_owner_cannot_start_from_any_stage_but_its_own_reservation(self):
        a = Local(self)
        journal(a, ("recover", dict(verifier_pid=close.CLOSER, terminal_sha256=close.OTHER,
                                    stop_kind="undispatched")))
        self.run_one(a)
        self.assertEqual((a.calls, kinds(a)), ([], (*RESERVED, "recover")))


class Joint(Base):
    """Real controller, real journal lines and the unpatched replay, through the split close."""

    def settle(self, a):
        from scripts import t17_close
        a.closer.e["dispatch_evidence"] = a.proof()
        with Actor(close.CLOSER).on():
            # One recovery, then an independent release on a fresh lock. No replay double.
            result = close.close_pair(t17_close, a.release, a.held, a.closer)
        self.assertFalse(a.closer.wrong)
        return result

    def test_close_requires_actual_records_and_independent_closer(self):
        for altered in (None, "intent", "evaluation", "v1"):
            with self.subTest(altered=altered):
                a = Local(self)
                self.run_one(a, "ATTEMPTED")
                rows = lines(a)
                if altered == "v1":
                    a.proof = lambda: dict(evaluation=rows[3], data=a.data, final=a.final,
                                           intent=legacy("intent", json.loads(rows[4])["fields"]))
                elif altered:
                    good = a.proof()
                    a.proof = lambda: dict(good, **{altered: good[altered] + b"x"})
                self.assertEqual(self.settle(a), "RECOVERED" if altered else "CLEAN")
                with Actor().on(), q.service(a.root) as permit:
                    self.assertTrue(permit.valid())
                before = list(a.calls)
                with Actor().on():
                    self.assertEqual(self.owner.dispatch_once(a.release, a.held, PRE, a), "HOLD")
                self.assertEqual(a.calls, before)

    def test_clean_close_cannot_mix_two_separately_plausible_histories(self):
        for field in ("session", "original", "pre", "storage_ctx"):
            with self.subTest(field=field):
                a = Local(self)
                if field == "session":
                    for rec in (a.data, a.final, a.final["census_ctx"], a.final["census"]):
                        rec["scope"]["session"] = 310
                    a.final["census"]["sessions"][0][1] = 310
                else:
                    replacement = deepcopy(a.data[field])
                    if field == "pre":
                        replacement["preflight_begin_ns"] += 1
                        a.data["preparation"]["begin"][1] += 1
                    elif field == "original":
                        replacement["tick"] -= 1
                    else:
                        replacement["store_uuid"] = "DEADBEEF-0000-4AAA-BCDE-123000000002"
                        for source in ("original", "pre"):
                            a.data[source] = deepcopy(a.data[source])
                            a.data[source]["chain"]["stores"] = [replacement["store_uuid"]]
                    a.data[field] = replacement
                self.run_one(a, "ATTEMPTED")
                self.assertEqual(self.settle(a), "RECOVERED")
                self.assertFalse(a.closer.probe.reads)
