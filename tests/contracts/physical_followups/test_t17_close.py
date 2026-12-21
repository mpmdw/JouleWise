"""T17 S0 resolution contract. All observations are synthetic, including process identities."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction
import importlib
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_census, t17_intake, t17_launch, t17_release, t17_storage, t17_terminal
from tests.contracts.physical_followups import test_t17_census as p
from tests.contracts.physical_followups import test_t17_launch as l
from tests.contracts.physical_followups.test_t17_intake import Sources
from tests.contracts.physical_followups import test_t17_release as r
from tests.contracts.physical_followups import test_t17_storage as st
from tests.contracts.physical_followups import test_t17_terminal as f

NS = 10**9
OTHER = f.sha(b"unrelated proof")
CLOSER = 41


def h(value):
    return f.sha(f.canonical(value))


def at(t):
    return [t * NS, f.stamp(t)["monotonic_ns"]]


def census(ctx, stamp, stage="dispatch"):
    policy, seen = p.boundary(stage)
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


def admission_source(doc, provision_sha256):
    """Observe the same fictional actor in the original admission and at dispatch."""
    s = Sources(doc)
    s.begin[:] = at(r.AT - 4)
    s.refs["completed"] = at(r.AT - 3)
    s.approval = (*s.approval[:-1], provision_sha256)
    ctx = dict(l.ctx(), boot=doc["boot"], release_sha256=s.release.digest, reservation_sha256=None)
    policy, seen = census(ctx, at(r.AT - 1)[1], "admission")
    s.live.update(actor=policy["chain"][0].copy(), control_id=st.CONTROL, at=at(r.AT),
                  census_ctx=policy, census=seen)
    s.live["enrollment"]["prefix_sha256"] = provision_sha256
    return s


def make_retained(doc, provision_sha256):
    """Admit the same fictional actor and preserve all four original inputs."""
    s = admission_source(doc, provision_sha256)
    enrollment = deepcopy(s.live["enrollment"])
    adm = t17_intake.admit(s.release, s, enrollment)
    if adm is None or len(s.written) != 1:
        raise ValueError("invalid synthetic admission")
    return dict(admission=s.written[0], state=s.approval[1], current=s.approval[2],
                enrollment=enrollment), adm


def make_operational(c, base):
    term, files = f.operational()
    term.update(base, checked_at=f.T0 + 4100)
    argv = [c["python"], "-B", c["repo"] + "/scripts/km003c_monitor.py", "--out",
            c["output"] + "/" + f.STREAM]
    term["witness"].update(base, close_at_ns=(f.T0 + 4000) * NS, meter_argv=argv)
    receipt = files[f.RECEIPT]
    files[f.METER][0]["argv"] = argv.copy()
    receipt["feeds"]["meter"]["stop"]["supervisor"]["argv"] = argv.copy()
    receipt["steps"][f.step_index(files, "stop-meter")]["result"]["supervisor"]["argv"] = argv.copy()
    receipt["feeds"]["meter"]["files"][0]["sha256"] = f.sha(f.encode(f.METER, files[f.METER]))
    return term, files


def synthetic_custody(case):
    """Only the journal's private temporary files. No user or process lookup."""
    if getattr(case, "_synthetic_custody", False):
        return
    case._synthetic_custody = True
    case.enterContext(patch.object(q.os, "getpid", return_value=l.OWNER))
    case.enterContext(patch.object(q.os, "geteuid", return_value=p.UID))
    case.enterContext(patch.object(q, "_sync_data"))
    case.enterContext(patch.object(q.os, "fsync"))

    def owned(fn):
        def project(*args, **kwargs):
            info = fn(*args, **kwargs)
            if fn is path_stat and kwargs.get("dir_fd") is None:
                return info
            fields = list(info)
            fields[stat.ST_UID] = p.UID
            return q.os.stat_result(fields)
        return project

    path_stat = q.os.stat
    case.enterContext(patch.object(q.os, "stat", owned(path_stat)))
    case.enterContext(patch.object(q.os, "fstat", owned(q.os.fstat)))


def journal(a):
    return q.open_tx(a.root, expected_release=a.release.digest,
                     expected_commitment=json.loads(a.release.document)["opening_sha256"],
                     expected_uid=p.UID)


def attempted(case, *, stage="dispatch", **kwargs):
    """Publish the selected synthetic prefix without a launcher or controller."""
    a = Install(case, refusal_offset=40 if stage == "dispatch" else -150, **kwargs)
    if stage == "reserve":
        return a
    held = a.held
    with patch.object(q.os, "getpid", return_value=l.OWNER), journal(a) as tx:
        fields = dict(main=a.release.main, release_sha256=a.release.digest, owner_pid=l.OWNER,
                      admission_sha256=held.admission.evidence_sha256, reservation_sha256=held.digest,
                      preflight_sha256=f.sha(b"synthetic preflight"))
        ev = tx.spend("evaluate", fields)
        if stage == "evaluate":
            return a
        case.assertEqual(stage, "dispatch")
        # The replay double owns these two synthetic projection digests. The
        # owner integration exercises the full typed data, argv and confirmation.
        state = tx.spend("dispatch", dict(evaluation_sha256=ev.digests["evaluate"],
                         evidence_sha256=f.sha(b"synthetic data"), argv_sha256=f.sha(b"synthetic argv")))
        evaluation, intent = state.raw.splitlines(keepends=True)[-2:]
        a.e["dispatch_evidence"].update(evaluation=evaluation, intent=intent,
                                       final=dict(intent_sha256=state.digests["dispatch"]))
    return a


def close_pair(module, release, held, install):
    """Use distinct locks. Check the intermediate state before asking for release."""
    first = module.recover_once(release, held, install, retained=install.retained)
    if first == "HOLD":
        return first
    if first != "RECOVERY_RECORDED" or install.calls != ["stop", "recover"]:
        raise AssertionError("wrong recovery boundary")
    with journal(install) as tx:
        if (tx.state.stage != "recover" or tx.state.payloads["recover"] !=
                dict(verifier_pid=install.s["scope"]["closer_pid"], terminal_sha256=h(install.s),
                     stop_kind=install.s["kind"])):
            raise AssertionError("wrong recover line")
    return module.resolve(release, held, install, retained=install.retained)


class Install:
    """Private capability double. Has no launch, service, application or structural method."""

    def __init__(self, case, *, refused=False, untouched=False, setup_s=None, refusal_offset=-150,
                 stop_tick=None, prefix_sha256=None):
        synthetic_custody(case)
        self.root = Path(case.enterContext(tempfile.TemporaryDirectory())).resolve() / "magistrate"
        self.root.mkdir(mode=0o700)
        (self.root / "watchdog.lock").touch(mode=0o600)
        doc = r.private()
        if setup_s is not None:
            doc["setup_s"] = setup_s
        doc["paths"]["custody"] = str(self.root)
        self.release = t17_release.verify(*r.inputs(doc))
        case.assertIsNotNone(self.release)
        q.provision(self.root, self.release.digest, doc["opening_sha256"])
        if prefix_sha256 is None:
            prefix_sha256 = f.sha((self.root / "watchdog.lock").read_bytes())
        self.retained, adm = make_retained(doc, prefix_sha256)
        with patch.object(q.os, "getpid", return_value=l.OWNER):
            self.held = q.reserve(self.root, self.release.digest, lambda: adm,
                                  expected_commitment=doc["opening_sha256"], expected_uid=doc["uid"])
        self.observations(doc, refused, untouched, refusal_offset, stop_tick)

    def observations(self, doc, refused, untouched, refusal_offset, stop_tick):
        """Build independent records for a specific existing reservation."""
        adm = self.held.admission
        base = dict(attempt=doc["attempt"], boot=adm.boot, release_sha256=self.release.digest,
                    reservation_sha256=self.held.digest)
        end = at(doc["reserved_end"])
        c = dict(l.ctx(), **doc["paths"])
        c.update(base, reservation_begin=at(r.AT), reservation_end=end.copy(),
                 allowed_t0=doc["allowed_t0"].copy(), last_arm=doc["last_arm"], expires_at=doc["expires_at"])
        with (patch.object(l, "at", at), patch.object(l, "CUSTODY", str(self.root)),
              patch.object(l, "JOB", str(self.root / "r0-launches" / l.TOKEN))):
            transfer = l.transfer(c)
        policy, seen = p.boundary("close")
        # Keep synthetic process births within this boot, including parent and prior-app identities.
        origin = (f.T0 - 58_000) * 10**6
        for row in policy["chain"] + seen["table"]:
            row[1] += origin
        for d in seen["details"]:
            d["row"][1] += origin
            if d["parent_birth_us"]:
                d["parent_birth_us"] += origin
        for a in policy["apps"] + seen["quits"]:
            if a["prior"]:
                a["prior"][1] += origin
        policy.update(scope=dict(base, uid=doc["uid"], session=309, stage="close"),
                      bounds_ns=[end[1] - 3 * NS, end[1]])
        seen.update(scope=policy["scope"].copy(), span_ns=[end[1] - 2 * NS, end[1] - NS])
        scope = dict(base, admission_sha256=adm.evidence_sha256, uid=doc["uid"], session=309,
                     owner_pid=self.held.owner_pid, owner_birth_us=c["owner_birth_us"],
                     closer_pid=CLOSER, closer_birth_us=policy["chain"][0][1], control_id=st.CONTROL,
                     verifier_sha256=doc["reviewed"]["verifier"])
        self.s = dict(scope=scope, kind="undispatched" if refused else "terminal",
                      at=at(f.T0 + (refusal_offset if refused else 4000)), source_sha256=f.sha(b"stop"),
                      storage_mode="untouched" if untouched else "unmounted", owner_exit=1 if refused else 0,
                      wrapper=None if refused else dict(pid=l.WRAPPER, birth_us=transfer["wrapper_birth_us"],
                                                        token=l.TOKEN, exit_rc=0),
                      runner_exit=None if refused else 0, active_groups=[], pending_jobs=[],
                      fences=[], survivors=[], unknown=[])
        term, files = make_operational(c, base)
        if stop_tick is not None:
            self.s["at"][1] = stop_tick
        tick = self.s["at"][1]
        with (patch.object(st, "BOOT", f.BOOT),
              patch.object(st, "binding", lambda: dict(base, control_id=st.CONTROL))):
            e = st.evidence(files)
            e["ctx"]["reserved_ns"] = adm.monotonic_ns
            e["pre"].update(preflight_begin_ns=at(f.T0 - 500)[1], census_begin_ns=at(f.T0 - 180)[1])
            if untouched:
                store = dict(st.original(), tick=tick + NS)
            else:
                store = st.recovery(kind=self.s["kind"], failed=refused, stop=tick)
                store["close"]["witness_sha256"] = h(self.s)
                if not refused:
                    e["post"].update(close=deepcopy(store["close"]), started_ns=tick + NS)
                    e["post"]["sample"]["tick"] = tick + 2 * NS
                    store["post_record"]["record_sha256"] = h(e["post"])
        self.r = dict(scope=scope.copy(), terminal_sha256=h(self.s), at=[t + 10 * NS for t in self.s["at"]],
                      source_sha256=f.sha(b"recovery"), plan_sha256=doc["reviewed"]["recovery"],
                      storage_ctx=e["ctx"], storage=store, ac_powermode=0, low_power_mode=False,
                      network_time="off", frequency_word=0, marker=None, suspended=[], debts=[])
        self.probe = f.Probe(term, files)
        # Stub only the transaction replay. The cross-checks still consume the
        # original projection, including the separate setup storage context.
        dispatch = dict(data=dict(scope={k: scope[k] for k in (*t17_terminal.BINDINGS, "uid", "session",
                             "control_id", "owner_pid", "owner_birth_us", "admission_sha256")},
                                  ctx=c, storage_ctx=e["ctx"], original=e["original"], pre=e["pre"]))
        self.e = dict(launch_ctx=c, transfer=transfer, dispatch_evidence=deepcopy(dispatch),
                      terminal_ctx=self.probe.ctx, original=e["original"], pre=e["pre"], post=e["post"],
                      archive_sha256=f.sha(b"custody of independent operational records"))
        self.f = dict(scope=scope.copy(), at=end, source_sha256=f.sha(b"independent local clearance"),
                      census_ctx=policy, census=seen, debts=[], faults=[], quarantine=[])
        self.calls, self.wrong, self.candidates, self.seals = [], [], [], []
        self.fault, self.key, self.intent = None, r.OPENING, True
        self.recorded = None

    def rebind_stop(self):
        # Re-sign dependent synthetic records after an intentional change.
        self.r["terminal_sha256"] = h(self.s)
        self.r["storage"]["close"]["witness_sha256"] = h(self.s)
        self.e["post"]["close"]["witness_sha256"] = h(self.s)
        self.r["storage"]["post_record"]["record_sha256"] = h(self.e["post"])

    def event(self, name, held):
        self.calls.append(name)
        if held != self.held:
            self.wrong.append("custody")
        try:
            with q.service(self.root):
                self.wrong.append("premature service")
        except q.Occupied as exc:
            if str(exc) != "busy service":
                self.wrong.append("unlocked")
        if name == self.fault:
            raise OSError(f.SENTINEL)

    def stop(self, held):
        self.event("stop", held)
        return self.s

    def recover(self, held, terminal_sha256):
        self.event("recover", held)
        if terminal_sha256 != h(self.s):
            self.wrong.append("wrong stop")
        proof = self.root / "quiet-recover.commit"
        last = json.loads((self.root / "quiet-owner.log").read_bytes().splitlines()[-1])
        if (stat.S_IMODE(proof.stat().st_mode) != 0o400 or last["kind"] != "recover"
                or last["fields"] != dict(verifier_pid=self.s["scope"]["closer_pid"],
                                         stop_kind=self.s["kind"], terminal_sha256=terminal_sha256)):
            self.wrong.append("recovery not committed first")
        self.recorded = deepcopy(self.r)
        return self.r

    def recorded_recovery(self, held, stop):
        self.event("recorded_recovery", held)
        if stop != self.s or self.recorded is None:
            raise OSError(f.SENTINEL)
        return self.recorded

    def evidence(self, held):
        self.event("evidence", held)
        return self.e

    def dispatched(self, release, held, ctx, dispatch, evidence, *, state):
        self.event("dispatch", held)
        raw = (self.root / "quiet-owner.log").read_bytes()
        if type(state) is not q.JournalState or state.raw != raw or state.stage != "recover":
            self.wrong.append("unbound journal replay")
        if (raw.splitlines(keepends=True)[-3:-1] != [evidence["evaluation"], evidence["intent"]]
                or evidence["final"]["intent_sha256"] != state.digests["dispatch"]):
            return False
        if (release, ctx, dispatch, evidence) != (self.release, self.e["launch_ctx"],
                                                  self.e["transfer"]["dispatch"], self.e["dispatch_evidence"]):
            self.wrong.append("dispatch comparison")
        return self.intent

    def read(self, key):
        self.event("read", self.held)
        return self.probe.read(key)

    def finish(self, held, candidate):
        self.event("finish", held)
        self.candidates.append(deepcopy(candidate))
        return dict(self.f, candidate_sha256=OTHER if self.fault == "misbind" else h(candidate))

    def opening(self, held, seal):
        self.event("opening", held)
        self.seals.append(seal)
        return self.key


class Fixture(unittest.TestCase):
    def test_invented_evidence_matches_existing_reducers(self):
        a = attempted(self)
        with journal(a) as tx:
            self.assertEqual(tx.state.stage, "dispatch")
            self.assertEqual(tx.state.held, a.held)
            proof = a.e["dispatch_evidence"]
            self.assertEqual(tx.state.digests["evaluate"], f.sha(proof["evaluation"]))
            self.assertEqual(tx.state.digests["dispatch"], f.sha(proof["intent"]))
            self.assertEqual(tx.state.digests["dispatch"], proof["final"]["intent_sha256"])
        from scripts import t17_owner

        e, s = a.e, a.r["storage_ctx"]
        self.assertIs(t17_owner.bound(a.release, a.held, e["launch_ctx"]), True)
        self.assertIs(t17_launch.claimed(e["launch_ctx"], e["transfer"]), True)
        self.assertIs(t17_terminal.clean(e["terminal_ctx"], a.probe.read), True)
        self.assertIs(t17_census.clean(a.f["census_ctx"], a.f["census"]), True)
        self.assertIs(t17_storage.restored(s, a.r["storage"]), True)
        records = {k: a.probe.data[k] for k in (f.RECEIPT, f.VOLUMES)}
        feed = dict(bound=s["bound"], records=records, sha256={k: f.sha(v) for k, v in records.items()})
        self.assertEqual(t17_storage.assessed(s, e["original"], e["pre"], e["post"], feed), st.comparison())
        b = Install(self, refused=True, untouched=True)
        self.assertIs(t17_storage.available(b.r["storage_ctx"], b.r["storage"]), True)


class Resolution(unittest.TestCase):
    def setUp(self):
        try:
            self.close = importlib.import_module("scripts.t17_close")
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_close":
                raise
            self.fail("implement scripts.t17_close after contract freeze")
        self.owner = importlib.import_module("scripts.t17_owner")
        self.assertTrue(callable(getattr(self.close, "recover_once", None)), "missing split recovery")

    def check(self, a, result, *, candidate=None, pid=CLOSER, release=None, held=None):
        release = release or a.release
        held = held or a.held
        inputs = (release, held, a.s, a.r, a.e, a.probe.data, a.f)
        before = deepcopy(inputs)
        stream = io.StringIO()
        with (patch.object(q.os, "getpid", return_value=pid),
              patch.object(self.owner, "dispatched", a.dispatched),
              redirect_stdout(stream), redirect_stderr(stream)):
            actual = close_pair(self.close, release, held, a)
        self.assertEqual(stream.getvalue(), "")
        self.assertEqual(inputs, before)
        self.assertEqual(a.wrong, [])
        self.assertIs(type(actual), str)
        self.assertEqual(actual, result)
        self.assertEqual(a.probe.called, [])
        self.assertTrue(set(a.probe.reads) <= set(t17_terminal.FILES))
        self.assertEqual(len(a.probe.reads), len(set(a.probe.reads)))
        if result == "HOLD":
            with self.assertRaises(q.Occupied):
                with q.service(a.root):
                    self.fail("unresolved reservation")
            return
        with q.service(a.root) as permit:
            self.assertTrue(permit.valid())
        self.assertEqual(a.calls[:4], ["stop", "recover", "stop", "recorded_recovery"])
        self.assertEqual(a.calls[-2:], ["finish", "opening"])
        self.assertEqual(a.calls.count("recover"), 1)
        verdict = candidate or result
        clean = verdict == "CLEAN"
        want = dict(status=verdict, terminal_sha256=h(a.s), recovery_sha256=h(a.r),
                    archive_sha256=a.e["archive_sha256"] if clean else None,
                    receipt_sha256=a.e["terminal_ctx"]["sha256"][f.RECEIPT] if clean else None)
        self.assertEqual(a.candidates, [want])
        finish = dict(a.f, candidate_sha256=h(want))
        seal = h(dict(candidate=want, finish=finish, status=result))
        self.assertEqual(a.seals, [seal])
        left, right = [(a.root / name).read_bytes() for name in ("watchdog.lock", "quiet-owner.log")]
        self.assertEqual(left, right)
        line = json.loads(left.splitlines()[-1])
        self.assertEqual(line["kind"], "resolve")
        self.assertEqual(line["fields"], dict(reservation_sha256=held.digest, boot=f.BOOT,
                                              terminal_sha256=h(a.s), recovery_sha256=seal,
                                              wall_ns=a.f["at"][0], monotonic_ns=a.f["at"][1],
                                              opening=r.OPENING.hex()))

    def test_exact_end_and_no_second_opening(self):
        a = attempted(self)
        self.check(a, "CLEAN")
        self.assertEqual(a.calls, ["stop", "recover", "stop", "recorded_recovery", "evidence", "dispatch"]
                         + ["read"] * 7
                         + ["finish", "opening"])
        self.assertCountEqual(a.probe.reads, t17_terminal.FILES)
        # The separate #1067 structural proof can replay these precise coordinates.
        # No structural file is opened and no extra fields enter the journal.
        grant, ctx = json.loads(a.release.document), a.e["launch_ctx"]
        with journal(a) as tx:
            end, adm = tx.state.payloads["resolve"], tx.state.held.admission
            self.assertEqual(end["recovery_sha256"], a.seals[0])
            self.assertEqual(a.candidates[0]["receipt_sha256"], a.probe.ctx["sha256"][f.RECEIPT])
            t17_terminal.exact(
                [grant["last_arm"], grant["recovery_s"], grant["reserved_end"] * NS,
                 [adm.wall_ns, adm.monotonic_ns], [adm.end_ns, adm.monotonic_ns + adm.end_ns - adm.wall_ns],
                 [end["wall_ns"], end["monotonic_ns"]]],
                [ctx["last_arm"], ctx["recovery_s"], adm.end_ns,
                 ctx["reservation_begin"], ctx["reservation_end"], a.f["at"]])
        before = a.calls.copy()
        with patch.object(q.os, "getpid", return_value=CLOSER):
            self.assertEqual(self.close.resolve(a.release, a.held, a, retained=a.retained), "HOLD")
        self.assertEqual(a.calls, before)

    def test_setup_budget_fits_at_admission_and_does_not_delay_an_actual_ready_attempt(self):
        self.check(attempted(self, setup_s=f.T0 - r.AT + 1), "CLEAN")

    def test_stale_authority_forged_reservation_or_self_close(self):
        a = attempted(self)
        with q._locked(a.root):
            self.check(a, "HOLD")
        self.assertEqual(a.calls, [])
        for key in ("main", "document", "reservation", "owner", "end", "self"):
            with self.subTest(key=key):
                a = attempted(self)
                release, held = a.release, a.held
                if key == "main":
                    release = replace(release, main="0" * 40)
                if key == "document":
                    release = replace(release, document=release.document + b" ")
                if key == "reservation":
                    held = replace(held, digest=OTHER)
                if key == "owner":
                    held = replace(held, owner_pid=CLOSER + 10)
                if key == "end":
                    release = replace(release, reserved_end_ns=release.reserved_end_ns + 1)
                self.check(a, "HOLD", pid=l.OWNER if key == "self" else CLOSER, release=release, held=held)
                self.assertEqual(a.calls, [])

    def test_no_op_on_missing_stop_or_live_unknown_work(self):
        for route, value in [(("scope", "boot"), p.BOOT), (("scope", "owner_pid"), l.OWNER + 50),
                             (("scope", "admission_sha256"), OTHER), (("scope", "verifier_sha256"), OTHER),
                             (("at", 1), at(r.AT)[1]), (("source_sha256",), "0" * 64),
                             (("kind",), "owner_dead"), (("active_groups",), [720]),
                             (("pending_jobs",), [l.LABEL]), (("fences",), [l.TOKEN]),
                             (("survivors",), [51]), (("unknown",), ["coverage"]),
                             (("runner_exit",), False), (("unauthenticated",), True)]:
            with self.subTest(route=route):
                a = attempted(self)
                f.amend(a.s, route, value)
                self.check(a, "HOLD")
                self.assertEqual(a.calls, ["stop"])
        a = attempted(self)
        a.fault = "stop"
        self.check(a, "HOLD")
        self.assertEqual(a.calls, ["stop"])

    def test_supervised_refusal_before_and_after_unmount(self):
        for untouched in (False, True):
            with self.subTest(untouched=untouched):
                a = Install(self, refused=True, untouched=untouched)
                self.check(a, "RECOVERED")
                self.assertEqual(a.calls, ["stop", "recover", "stop", "recorded_recovery", "finish", "opening"])
        a = Install(self, refused=True, untouched=True)
        a.r["storage"]["tick"] = a.s["at"][1] - 1
        self.check(a, "HOLD")
        self.assertEqual(a.calls, ["stop", "recover"])

    def test_owner_death_requires_independent_stop_and_stays_failed(self):
        a = attempted(self)
        a.s.update(owner_exit=-9, unknown=["job state"])
        self.check(a, "HOLD")
        self.assertEqual(a.calls, ["stop"])
        for route in (("owner_exit",), ("wrapper", "exit_rc"), ("runner_exit",)):
            with self.subTest(route=route):
                a = attempted(self)
                f.amend(a.s, route, -9)
                a.rebind_stop()
                self.check(a, "RECOVERED")
                self.assertEqual(a.calls, ["stop", "recover", "stop", "recorded_recovery", "finish", "opening"])

    def test_recovery_evidence_is_independent_and_mandatory(self):
        for route, value in [(("terminal_sha256",), OTHER), (("scope", "control_id"), st.OTHER),
                             (("plan_sha256",), OTHER), (("storage", "close", "witness_sha256"), OTHER),
                             (("storage", "remount", "rc"), 1), (("storage", "observed", "indexing"), True),
                             (("storage_ctx", "reserved_ns"), 10), (("ac_powermode",), False),
                             (("frequency_word",), 1), (("network_time",), "on"), (("low_power_mode",), True),
                             (("marker",), "foreign"), (("suspended",), [87]), (("debts",), ["restore"])]:
            with self.subTest(route=route):
                a = attempted(self)
                f.amend(a.r, route, value)
                self.check(a, "HOLD")
                self.assertEqual(a.calls, ["stop", "recover"])
        a = attempted(self)
        a.fault = "recover"
        self.check(a, "HOLD")
        self.assertEqual(a.calls, ["stop", "recover"])

    def test_failed_post_record_still_restores_no_read(self):
        a = attempted(self)
        a.r["storage"]["post_record"].update(status="failed", record_sha256=OTHER)
        self.check(a, "RECOVERED")
        self.assertEqual(a.calls, ["stop", "recover", "stop", "recorded_recovery", "finish", "opening"])

    def test_intent_is_necessary_before_operational_read(self):
        for response in (False, None, 1, "missing", "fault"):
            with self.subTest(response=response):
                a = attempted(self)
                if response == "missing":
                    del a.e["dispatch_evidence"]
                elif response == "fault":
                    a.fault = "dispatch"
                else:
                    a.intent = response
                self.check(a, "RECOVERED")
                self.assertEqual(a.probe.reads, [])
                if response != "missing":
                    self.assertIn("dispatch", a.calls)

    def test_cross_bind_authority_transfer_and_terminal(self):
        for route, value in [(("launch_ctx", "allowed_t0", 0), f.T0 - 31),
                             (("transfer", "plist"), b"junk"), (("terminal_ctx", "witness", "clocks_ok"), False),
                             (("terminal_ctx", "witness", "close_at_ns"), (f.T0 + 4001) * NS),
                             (("terminal_ctx", "sampler_sha256"), OTHER),
                             (("terminal_ctx", "witness", "sampler_sha256"), OTHER),
                             (("transfer", "scope", "sampler_sha256"), OTHER),
                             (("terminal_ctx", "armed_at"), f.T0 + 2), (("archive_sha256",), "0" * 64)]:
            with self.subTest(route=route):
                a = attempted(self)
                f.amend(a.e, route, value)
                self.check(a, "RECOVERED")
                self.assertEqual(a.probe.reads, [])
        a = attempted(self)
        a.s["wrapper"]["birth_us"] += 1
        a.rebind_stop()
        self.check(a, "RECOVERED")
        self.assertEqual(a.probe.reads, [])

    def test_owner_exit_precedes_runner_start_on_both_clocks(self):
        for axis in (None, 0, 1):
            with self.subTest(axis=axis):
                a = attempted(self)
                end = [n + NS // 4 for n in at(f.T0 + 30)]
                if axis is not None:
                    end[axis] += 1
                a.e["transfer"]["owner_exit"] = end
                self.assertIs(t17_launch.claimed(a.e["launch_ctx"], a.e["transfer"]), True)
                self.check(a, "CLEAN" if axis is None else "RECOVERED")

    def test_witness_matches_subsecond_stop_before_read(self):
        for delta in (-1, 0, 1):
            with self.subTest(delta=delta):
                a = attempted(self)
                a.s["at"][0] += 123_456_789
                a.e["terminal_ctx"]["witness"]["close_at_ns"] = a.s["at"][0] + delta
                a.rebind_stop()
                self.check(a, "RECOVERED" if delta else "CLEAN")
                self.assertEqual(set(a.probe.reads), set() if delta else set(t17_terminal.FILES))

    def test_receipt_must_precede_monotonic_stop_before_storage_assessment(self):
        _, files = f.operational()
        end = files[f.RECEIPT]["ended"]["monotonic_ns"]
        for delta in (-1, 0, 1):
            with self.subTest(delta=delta):
                a = attempted(self, stop_tick=end + delta)
                with patch.object(t17_storage, "assessed", wraps=t17_storage.assessed) as assess:
                    self.check(a, "CLEAN" if delta > 0 else "RECOVERED")
                self.assertEqual(set(a.probe.reads), set(t17_terminal.FILES))
                self.assertEqual(assess.call_count, int(delta > 0))

    def test_receipt_end_may_not_follow_stop_by_one_wall_nanosecond(self):
        for early in (0, 1):
            with self.subTest(early=early):
                a = attempted(self)
                end = json.loads(a.probe.data[f.RECEIPT])["ended"]["epoch_s"]
                a.e["terminal_ctx"]["receipt_mtime"] = int(end)
                a.s["at"][0] = int(Fraction(str(end)) * NS) - early
                a.e["terminal_ctx"]["witness"]["close_at_ns"] = a.s["at"][0]
                a.rebind_stop()
                self.check(a, "RECOVERED" if early else "CLEAN")

    def test_callback_fault_holds_and_corrupt_bytes_quarantine(self):
        for fault in ("evidence", "read", "corrupt"):
            with self.subTest(fault=fault):
                a = attempted(self)
                if fault == "corrupt":
                    a.probe.data[f.METER] += b"\n"
                else:
                    a.fault = fault
                self.check(a, "RECOVERED" if fault == "corrupt" else "HOLD")
                if fault != "corrupt":
                    self.assertEqual(a.calls[-1], fault)

    def test_post_bytes_and_measurements_must_match_recovery(self):
        for issue in ("digest", "counter", "tick", "power"):
            with self.subTest(issue=issue):
                a = attempted(self)
                record, post = a.r["storage"]["post_record"], a.e["post"]
                if issue == "digest":
                    record["record_sha256"] = OTHER
                else:
                    if issue == "counter":
                        post["sample"]["io"][2] += 1
                    if issue == "tick":
                        post["sample"]["tick"] += 2 * NS
                    if issue == "power":
                        post["sample"]["power_index"] += 1
                        post["comparison"]["power_index_changed"] = True
                    record["record_sha256"] = h(post)
                self.check(a, "CLEAN" if issue == "power" else "RECOVERED")

    def test_no_opening_until_both_clocks_and_independent_clearance(self):
        for route, value in [(("scope", "boot"), p.BOOT), (("debts",), ["new debt"]),
                             (("faults",), ["clock step"]), (("source_sha256",), "invalid"),
                             (("census", "remote"), ["unexpected"]), (("scope", "session"), 310),
                             (("census_ctx", "chain", 0, 0), 12), (("census", "span_ns", 1), 10**17),
                             (("at", 0), None), (("at", 1), None)]:
            with self.subTest(route=route):
                a = attempted(self)
                if value is None:
                    value = a.f["at"][route[-1]] - 1
                    a.f["census_ctx"]["bounds_ns"][1] -= 2
                f.amend(a.f, route, value)
                self.check(a, "HOLD")
                self.assertNotIn("opening", a.calls)
                self.assertIn("recover", a.calls)

    def test_late_recovery_cannot_promote_clean_data(self):
        a = attempted(self)
        a.r["at"] = [t + NS for t in a.f["at"]]
        a.f["at"] = [t + 10 * NS for t in a.f["at"]]
        for obj, key in ((a.f["census_ctx"], "bounds_ns"), (a.f["census"], "span_ns")):
            obj[key] = [t + 10 * NS for t in obj[key]]
        self.check(a, "RECOVERED")

    def test_recorded_quarantine_cannot_be_removed(self):
        a = attempted(self)
        a.f["quarantine"].append(f.sha(b"prior operational failure"))
        self.check(a, "RECOVERED", candidate="CLEAN")

    def test_missing_clearance_or_bad_opening_never_reports_success(self):
        for phase in ("finish", "misbind", "opening", "wrong-key"):
            with self.subTest(phase=phase):
                a = attempted(self)
                if phase == "wrong-key":
                    a.key = b"X" * 32
                else:
                    a.fault = phase
                self.check(a, "HOLD")
                self.assertEqual(a.calls[-1], "finish" if phase in ("finish", "misbind") else "opening")
