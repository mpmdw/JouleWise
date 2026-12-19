"""One-use controller tests. The only send edge records arguments in memory."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
import importlib
import io
import json
import os
from pathlib import Path
import stat
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_census, t17_launch, t17_storage
from tests.contracts.physical_followups import test_t17_census as p
from tests.contracts.physical_followups import test_t17_close as close
from tests.contracts.physical_followups import test_t17_launch as l
from tests.contracts.physical_followups import test_t17_release as r
from tests.contracts.physical_followups import test_t17_terminal as f


PRE = f.sha(b"verified original preflight through census")
EVALUATION, INTENT = "t17-s0-a1.evaluate", "t17-s0-a1.intent"
at = close.at


def census(ctx):
    policy, seen = p.boundary()
    stamp = at(ctx["armed_at"] + 2)[1]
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


class Local:
    def __init__(self, case):
        self.case = case
        self.closer = a = close.Install(case)
        self.root, self.release, self.held = a.root, a.release, a.held
        self.evaluation, self.intent = self.root / EVALUATION, self.root / INTENT
        c = a.e["launch_ctx"]
        with patch.object(l, "at", at):
            prep = l.prepared(c)
        prep["dispatch"] = at(c["armed_at"] + 1)
        policy, seen = census(c)
        scope = {k: a.s["scope"][k] for k in (*t17_launch.terminal.BINDINGS, "owner_pid",
                  "owner_birth_us", "session", "uid", "control_id", "admission_sha256")}
        self.data = dict(scope=scope, preflight_sha256=PRE, source_sha256=f.sha(b"verified host"),
                         ctx=c, preparation=prep, storage_ctx=a.r["storage_ctx"],
                         original=a.e["original"], pre=a.e["pre"], failures=[], vetoes=[])
        self.final = dict(scope=scope.copy(), at=at(c["armed_at"] + 2), source_sha256=f.sha(b"final gates"),
                          census_ctx=policy, census=seen, intent_sha256=None, failures=[], vetoes=[])
        self.calls, self.sent, self.wrong = [], [], []
        self.change = lambda: None
        self.fault = None

    def call(self, held, name):
        self.calls.append(name)
        if held != self.held:
            self.wrong.append("reservation")
        try:
            with q.service(self.root):
                self.wrong.append("overlapping service")
        except q.Occupied:
            pass
        except q.Hold:
            self.wrong.append("missing service mutex")
        if self.fault == name:
            raise OSError(f.SENTINEL)

    def evaluate(self, held, source):
        self.call(held, "evaluate")
        if not self.evaluation.is_file() or self.intent.exists() or source != PRE:
            self.wrong.append("evaluation was not consumed first")
        return self.data

    def confirm(self, held, digest):
        self.call(held, "confirm")
        if digest != f.sha(self.intent.read_bytes()):
            self.wrong.append("intent was not published first")
        if self.final["intent_sha256"] is None:
            self.final["intent_sha256"] = digest
        self.change()
        return self.final

    def send(self, held, argv, digest):
        self.sent.append(argv)
        self.call(held, "send")
        if digest != f.sha(self.intent.read_bytes()):
            self.wrong.append("unbound send")

    def proof(self):
        return dict(evaluation=self.evaluation.read_bytes(), intent=self.intent.read_bytes(),
                    data=self.data, final=self.final)


class Fixture(unittest.TestCase):
    def test_setup_is_coherent_before_any_controller(self):
        a = Local(self)
        d = a.data
        self.assertTrue(t17_census.clean(a.final["census_ctx"], a.final["census"]))
        self.assertTrue(t17_storage.prepared(d["storage_ctx"], d["original"], d["pre"]))
        self.assertIsNotNone(t17_launch.prepared(d["ctx"], d["preparation"]))
        self.assertTrue(t17_launch.claimed(d["ctx"], a.closer.e["transfer"]))


class Once(unittest.TestCase):
    def setUp(self):
        try:
            self.owner = importlib.import_module("scripts.t17_owner")
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_owner":
                raise
            self.fail("missing single-use owner")

    def run_one(self, a, expected="HOLD", pid=l.OWNER, uid=p.UID, release=None, held=None, pre=PRE):
        out = io.StringIO()
        with (patch.object(q.os, "getpid", return_value=pid),
              patch.object(self.owner, "geteuid", return_value=uid),
              redirect_stdout(out), redirect_stderr(out)):
            result = self.owner.dispatch_once(release or a.release, held or a.held, pre, a)
        self.assertEqual(result, expected)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(a.wrong, [])
        with self.assertRaises(q.Hold):
            with q.service(a.root):
                self.fail("service after dispatch")

    def test_one_shot_and_real_dispatch_replay(self):
        a = Local(self)
        self.run_one(a, "ATTEMPTED")
        self.assertEqual(a.calls, ["evaluate", "confirm", "send"])
        with patch.object(l, "CUSTODY", str(a.root)):
            self.assertEqual(a.sent, [l.expected(a.data["ctx"])])
        for path in (a.evaluation, a.intent):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(path.stat().st_nlink, 1)
            self.assertNotIn(str(a.root).encode(), path.read_bytes())
            self.assertNotIn(b"launch_cadence_span", path.read_bytes())
        self.run_one(a)
        self.assertEqual(a.calls, ["evaluate", "confirm", "send"])
        args = [a.release, a.held, a.data["ctx"], a.final["at"], a.proof()]
        self.assertIs(self.owner.dispatched(*args), True)
        for i in ("evaluation", "intent"):
            bad = deepcopy(args)
            bad[-1][i] += b"\n"
            self.assertIs(self.owner.dispatched(*bad), False)
        for key, bad in ((("data", "pre", "sample", "tick"), 1),
                         (("data", "source_sha256"), close.OTHER),
                         (("final", "census", "remote"), ["ssh"]),
                         (("final", "intent_sha256"), close.OTHER)):
            proof = deepcopy(a.proof())
            f.amend(proof, key, bad)
            self.assertIs(self.owner.dispatched(*args[:-1], proof), False)
        self.assertIs(self.owner.dispatched(*args[:3], at(f.T0 + 4), args[-1]), False)

    def test_close_requires_actual_records_and_independent_closer(self):
        from scripts import t17_close
        for altered in (False, True):
            a = Local(self)
            self.run_one(a, "ATTEMPTED")
            proof = a.proof()
            if altered:
                proof["intent"] += b"x"
            a.closer.e["dispatch_evidence"] = proof
            with patch.object(q.os, "getpid", return_value=close.CLOSER):
                result = t17_close.resolve(a.release, a.held, a.closer)
            self.assertEqual(result, "RECOVERED" if altered else "CLEAN")
            self.assertFalse(a.closer.wrong)
            with q.service(a.root) as permit:
                self.assertTrue(permit.valid())
            before = list(a.calls)
            self.assertEqual(self.owner.dispatch_once(a.release, a.held, PRE, a), "HOLD")
            self.assertEqual(a.calls, before)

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
                           ("allowed_t0", [f.T0 - 30, f.T0 + 6]), ("t0", f.T0 + 6)):
            self.assertIs(self.owner.bound(a.release, a.held, dict(c, **{field: bad})), False, field)
        for key, bad in (("wall_ns", (f.T0 - 1) * l.NS), ("end_ns", 2**62),
                         ("boot", p.BOOT), ("evidence_sha256", "0" * 64)):
            held = replace(a.held, admission=replace(a.held.admission, **{key: bad}))
            self.assertIsNone(self.owner.admission(a.release, held))
        self.run_one(a, pid=l.OWNER + 1)
        self.run_one(a, uid=p.UID + 1)
        self.run_one(a, held=replace(a.held, digest=close.OTHER))
        self.run_one(a, pre="")
        self.run_one(a, release=replace(a.release, document=a.release.document + b" "))
        self.run_one(a, release=replace(a.release, reserved_end_ns=a.release.reserved_end_ns + 1))
        self.assertFalse(a.calls)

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
            (("vetoes",), ["pending work"]), (("failures",), ["power"]),
        ]:
            with self.subTest(route=route):
                a = Local(self)
                f.amend(a.data, route, value)
                self.run_one(a)
                self.assertEqual(a.calls, ["evaluate"])
                self.run_one(a)
                self.assertEqual(a.calls, ["evaluate"])

    def test_final_stop_and_binding(self):
        for route, value in [
            (("scope", "control_id"), p.BOOT), (("scope", "owner_pid"), 999),
            (("source_sha256",), "0" * 64), (("intent_sha256",), close.OTHER),
            (("failures",), ["late debt"]), (("vetoes",), ["STOP"]),
            (("at",), at(f.T0 + 901)), (("at",), at(f.T0 + 1)),
            (("census", "jobs"), ["agent"]), (("census", "remote"), ["ssh"]),
            (("census_ctx", "scope", "stage"), "admission"),
            (("census_ctx", "bounds_ns"), [at(r.AT)[1], at(f.T0 + 900)[1]]),
        ]:
            with self.subTest(route=route):
                a = Local(self)
                f.amend(a.final, route, value)
                self.run_one(a)
                self.assertEqual(a.calls, ["evaluate", "confirm"])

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

    def test_dispatch_status_on_refusal_lost_reply_or_return(self):
        for fault in ("evaluate", "confirm", "send"):
            a = Local(self)
            a.fault = fault
            self.run_one(a, "ATTEMPTED" if fault == "send" else "HOLD")
            before = list(a.calls)
            self.run_one(a)
            self.assertEqual(a.calls, before)
            self.assertEqual(len(a.sent), int(fault == "send"))

    def test_changing_a_record_before_send(self):
        for change in (lambda a: a.intent.chmod(0o640),
                       lambda a: a.evaluation.write_bytes(b"x"),
                       lambda a: a.intent.write_bytes(b""),
                       lambda a: a.data.update(source_sha256=close.OTHER),
                       lambda a: (a.root / "quiet-owner.log").write_bytes(b""),
                       lambda a: os.link(a.intent, a.root / "alias")):
            a = Local(self)
            a.change = lambda: change(a)
            self.run_one(a)
            self.assertFalse(a.sent)

    def test_sync_failure_and_short_writes_consume_the_transaction(self):
        for edge, index in (("data", 1), ("data", 2), ("name", 1), ("name", 2),
                            ("short", 1), ("short", 2)):
            a = Local(self)
            where, attr = {"data": (q, "_sync_data"), "name": (os, "fsync"), "short": (os, "write")}[edge]
            real = getattr(where, attr)
            count = 0
            def fail(fd, *args):
                nonlocal count
                if edge != "name" or stat.S_ISDIR(os.fstat(fd).st_mode):
                    count += 1
                if count == index:
                    if edge == "short":
                        return real(fd, args[0][:5])
                    raise OSError(f.SENTINEL)
                return real(fd, *args)
            with patch.object(where, attr, side_effect=fail):
                self.run_one(a)
            self.assertTrue(a.evaluation.exists())
            self.run_one(a)
            self.assertFalse(a.sent)
            self.assertEqual(a.calls, [] if index == 1 else ["evaluate"])

    def test_preexisting_torn_link_or_competing_lock(self):
        for name in (EVALUATION, INTENT):
            a = Local(self)
            untouched = a.root / "keep"
            untouched.write_bytes(b"keep")
            (a.root / name).symlink_to(untouched)
            self.run_one(a)
            self.assertEqual(untouched.read_bytes(), b"keep")
            self.assertFalse(a.calls)
        a = Local(self)
        with q._locked(a.root):
            self.run_one(a)
        self.assertFalse(a.calls)
        self.assertFalse(a.evaluation.exists())

    def test_clean_close_cannot_mix_two_separately_plausible_histories(self):
        from scripts import t17_close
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
                a.closer.e["dispatch_evidence"] = a.proof()
                with patch.object(q.os, "getpid", return_value=close.CLOSER):
                    result = t17_close.resolve(a.release, a.held, a.closer)
                self.assertEqual(result, "RECOVERED")
                self.assertFalse(a.closer.probe.reads)
                self.assertFalse(a.closer.wrong)
