"""Mocked observations for a single callback inside a future admission.

No service, lock, host query, clock, transfer, command, credentials or release.
FixtureSanity exercises only the existing release and census modules.
"""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from io import StringIO
import json
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_release as grant, t17_census, t17_owner
from tests.contracts.physical_followups import test_t17_census as c
from tests.contracts.physical_followups import test_t17_release as r

NS = 10**9
BAD = r.sha(b"other source")
MAIN = b"\trefs/heads/main\n"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


class Sources:
    """Synthetic trusted reader. Every source call must be single-use."""

    def __init__(self, doc=None):
        a, state, current, raw, now = r.inputs(doc)
        self.release = grant.verify(a, state, current, raw, now)
        self.doc = doc = json.loads(raw)
        # These test doubles use a separate authority record from the grant.
        self.begin = [now * NS, 2000 * NS]
        self.approval = (a, state, current, raw, self.begin, r.sha(b"genesis"))
        self.refs = dict(rc=0, out=a["main"].encode() + MAIN, err=b"")
        policy, seen = c.boundary("admission")
        policy["scope"].update(release_sha256=self.release.digest, boot=doc["boot"].lower())
        seen["scope"] = policy["scope"].copy()
        policy["bounds_ns"] = [2001 * NS, 2003 * NS]
        seen["span_ns"] = [2001 * NS + 10, 2003 * NS - 10]
        self.live = dict(
            at=[(now + 4) * NS, 2004 * NS], boot=doc["boot"], uid=doc["uid"],
            session=policy["scope"]["session"], actor=policy["chain"][0].copy(),
            control_id="b31af6b4-f3ed-44da-b16c-074cd13c510f", control_commit=a["controller"],
            reviewed=deepcopy(doc["reviewed"]),
            enrollment=dict(custody=doc["paths"]["custody"], release_sha256=self.release.digest,
                            opening_sha256=doc["opening_sha256"], prefix_sha256=r.sha(b"genesis")),
            census_ctx=policy, census=seen, vetoes=[], failures=[],
            sources={name: c.digest(name) for name in ("installation", "clock", "host", "operator",
                                                        "stops", "census", "exclusion")})
        self.verified = deepcopy(self.live["enrollment"])
        self.events = []
        self.fault = None
        self.written = []
        self.corrupt = False

    def step(self, name):
        self.events.append(name)
        if name == self.fault:
            raise SystemExit("private synthetic fault")

    def approved(self):
        self.step("approved")
        return self.approval

    def remote(self):
        self.step("remote")
        return self.refs

    def local(self):
        self.step("local")
        return self.live

    def seal(self, raw):
        self.step("seal")
        self.written.append(raw)
        return raw + b" " if self.corrupt else raw

    def envelope(self):
        a = self.approval[0]
        return canonical(dict(schema="joulewise.t17.s0.a1.admission.v1", begin=self.begin,
                              authority=a, remote_sha256=r.sha(self.refs["out"]), local=self.live))


class FixtureSanity(unittest.TestCase):
    def test_separate_valid_inputs_can_be_wrong_together(self):
        s = Sources()
        self.assertIsInstance(s.release, grant.Release)
        self.assertTrue(t17_census.clean(s.live["census_ctx"], s.live["census"]))
        # Ambient mismatch is invisible to either pre-existing pure API.
        s.live["enrollment"]["opening_sha256"] = BAD
        for side in (s.live["census_ctx"], s.live["census"]):
            side["scope"]["session"] += 1
        s.live["census"]["sessions"][0][1] += 1
        self.assertTrue(t17_census.clean(s.live["census_ctx"], s.live["census"]))
        self.assertEqual(s.release, grant.verify(*s.approval[:4], r.AT))
        self.assertNotEqual(s.live["session"], s.live["census_ctx"]["scope"]["session"])
        self.assertNotEqual(s.live["enrollment"]["opening_sha256"], s.doc["opening_sha256"])

    def test_grant_whole_seconds_are_not_a_subsecond_admission_gate(self):
        s = Sources()
        limit = s.doc["allowed_t0"][1] - s.doc["setup_s"]
        self.assertEqual(s.release, grant.verify(*s.approval[:4], (limit * NS + 1) // NS))
        self.assertGreater(limit * NS + 1 + s.doc["setup_s"] * NS, s.doc["allowed_t0"][1] * NS)

    def test_ordinary_shell_ancestor_is_ineligible(self):
        ctx, seen = c.boundary("admission")
        shell = c.image("/Fixture/Tools/zsh", entry="/Fixture/shell.sh")
        ctx["profiles"][2]["image"] = shell
        seen["details"][2]["image"] = deepcopy(shell)
        self.assertFalse(t17_census.clean(ctx, seen))
        ctx["profiles"][2]["role"] = "tool"
        self.assertFalse(t17_census.clean(ctx, seen))


class Admission(unittest.TestCase):
    def setUp(self):
        try:
            self.module = import_module("scripts.t17_intake")
            self.admit = self.module.admit
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_intake":
                raise
            self.fail("missing scripts.t17_intake.admit(release, source)")

    def check(self, s, *, valid=False, sealed=False, change_from_observer=False):
        before = deepcopy((s.release, s.approval, s.refs, s.live))
        # Compare to the original sealed bytes. In mutation cases the reader
        # itself writes one field after approval, and it must stay changed.
        written = [s.envelope()] if sealed or valid else []
        if change_from_observer:
            before[1][0]["state_sha256"] = BAD
        out = StringIO()
        with ExitStack() as stack, redirect_stdout(out), redirect_stderr(out):
            guards = [stack.enter_context(patch(item, side_effect=AssertionError("unexpected effect")))
                      for item in ("builtins.open", "io.open", "os.open", "os.system", "os.kill",
                                   "subprocess.Popen", "socket.socket", "time.time", "time.monotonic_ns",
                                   "scripts.quiet_interlock.reserve", "scripts.quiet_interlock.service",
                                   "scripts.quiet_interlock.resolve")]
            got = self.admit(s.release, s, s.verified)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual((s.release, s.approval, s.refs, s.live), before)
        self.assertEqual(s.events, ["approved", "remote", "local", "seal"][:len(s.events)])
        self.assertEqual(s.written, written)
        if valid:
            self.assertEqual(s.events, ["approved", "remote", "local", "seal"])
            self.assertIs(type(got), q.Admission)
            self.assertEqual(got, q.Admission(s.doc["boot"], r.sha(s.envelope()), *s.live["at"],
                                               s.release.reserved_end_ns))
            got.check()
        else:
            self.assertIsNone(got)

    def test_one_sealed_attempt(self):
        self.check(Sources(), valid=True)

    def test_release_replayed_before_remote(self):
        for i in range(4):
            s = Sources()
            a = list(s.approval)
            if i:
                a[i] += b" "
            else:
                a[0]["main"] = "e"*40
            s.approval = tuple(a)
            self.check(s)
            self.assertEqual(s.events, ["approved"])
        s = Sources()
        s.release = replace(s.release, reserved_end_ns=s.release.reserved_end_ns + 1)
        self.check(s)
        self.assertEqual(s.events, ["approved"])

    def test_positive_control_must_be_exact_tip_and_unique(self):
        good = Sources().refs["out"]
        for raw in (b"", b"e"*40 + MAIN, good * 2, good[:-1], good + b"x\n",
                    good + b"e"*40 + b"\trefs/heads/ops/stop-a\n", good.replace(b"main", b"MAIN")):
            s = Sources()
            s.refs["out"] = raw
            self.check(s)
            self.assertEqual(s.events, ["approved", "remote"])
        for key, bad in (("rc", False), ("rc", 1), ("err", b"warning"), ("clear", True)):
            s = Sources()
            s.refs[key] = bad
            self.check(s)

    def test_census_actor_and_grant_cannot_be_substituted(self):
        for key, bad in (("uid", True), ("session", 310), ("actor", [41, 999]),
                         ("control_commit", "e"*40), ("boot", c.BOOT), ("vetoes", ["STOP"]),
                         ("failures", ["probe"]), ("approved", True)):
            s = Sources()
            s.live[key] = bad
            self.check(s)
        for key in ("session", "boot", "release_sha256"):
            s = Sources()
            for side in (s.live["census_ctx"], s.live["census"]):
                side["scope"][key] = dict(session=310, boot=c.BOOT, release_sha256=BAD)[key]
            if key == "session":
                s.live["census"]["sessions"][0][1] = 310
            self.assertTrue(t17_census.clean(s.live["census_ctx"], s.live["census"]))
            self.check(s)
        s = Sources()
        s.live["census"]["remote"] = ["ssh"]
        self.check(s)

    def test_actual_enrollment_and_reviews_must_match(self):
        for field in ("opening_sha256", "release_sha256", "custody", "prefix_sha256"):
            s = Sources()
            s.live["enrollment"][field] = ("0"*64 if field == "prefix_sha256" else
                                            "/else/magistrate" if field == "custody" else BAD)
            self.check(s)
        s = Sources()
        s.live["enrollment"]["prefix_sha256"] = BAD
        self.check(s)
        for role in grant.REVIEWED:
            s = Sources()
            s.live["reviewed"][role] = BAD
            self.check(s)
        for source in Sources().live["sources"]:
            s = Sources()
            del s.live["sources"][source]
            self.check(s)

    def test_exact_setup_budget_includes_subsecond_time(self):
        for delta in (0, 1):
            s = Sources()
            upper = s.doc["allowed_t0"][1] - s.doc["setup_s"]
            elapsed = upper * NS - s.begin[0] + delta
            s.live["at"] = [v + elapsed for v in s.begin]
            for item in (s.live["census_ctx"]["bounds_ns"], s.live["census"]["span_ns"]):
                item[:] = [v + elapsed - 4 * NS for v in item]
            self.check(s, valid=(delta == 0))

    def test_fresh_census_inside_admission_not_self_bracketed(self):
        for offset in (-4 * NS, 4 * NS):
            s = Sources()
            for item in (s.live["census_ctx"]["bounds_ns"], s.live["census"]["span_ns"]):
                item[:] = [v + offset for v in item]
            self.assertTrue(t17_census.clean(s.live["census_ctx"], s.live["census"]))
            self.check(s)

    def test_uncertainty_is_terminal_for_this_callback(self):
        for method in ("approved", "remote", "local", "seal"):
            s = Sources()
            s.fault = method
            self.check(s)
            self.assertEqual(s.events[-1], method)
        s = Sources()
        s.corrupt = True
        self.check(s, sealed=True)

    def test_refuse_changes_during_callbacks_even_after_seal(self):
        for phase in ("remote", "local", "seal"):
            s = Sources()
            original = getattr(s, phase)

            def change(*args):
                out = original(*args)
                s.approval[0]["state_sha256"] = BAD
                return out

            setattr(s, phase, change)
            self.check(s, sealed=phase == "seal", change_from_observer=True)

    def test_preexisting_enrollment_is_independent(self):
        for key in ("opening_sha256", "release_sha256", "prefix_sha256", "custody"):
            s = Sources()
            s.verified[key] = "/untrusted/magistrate" if key == "custody" else BAD
            self.check(s)
            self.assertNotIn("remote", s.events)

    def test_exact_sources_and_typed_policy(self):
        for key, value in (("control_id", ""), ("control_id", "0"*32), ("session", 309.0),
                           ("session", 0), ("uid", 901.0), ("actor", [41.0, 1041])):
            s = Sources()
            s.live[key] = value
            self.check(s)
        for key in Sources().live["sources"]:
            s = Sources()
            s.live["sources"][key] = "0"*64
            self.check(s)
        for bad in ("0"*64, None):
            s = Sources()
            s.verified["prefix_sha256"] = s.live["enrollment"]["prefix_sha256"] = bad
            s.approval = (*s.approval[:-1], bad)
            self.check(s)


class LockedAdmission(unittest.TestCase):
    def setUp(self):
        try:
            self.m = import_module("scripts.t17_intake")
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_intake":
                raise
            self.fail("missing scripts.t17_intake.reserve_once")

    def fixture(self, *, commitment=None):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve() / "magistrate"
        self.root.mkdir(mode=0o700)
        (self.root / "watchdog.lock").touch(mode=0o600)
        doc = r.private()
        doc["paths"]["custody"] = str(self.root)
        s = Sources(doc)
        q.provision(self.root, s.release.digest, commitment or doc["opening_sha256"])
        self.enterContext(patch.object(self.m, "PRODUCTION_CUSTODY", self.root))
        self.enterContext(patch.object(self.m, "geteuid", return_value=doc["uid"]))
        self.enterContext(patch.object(q.os, "getpid", return_value=41))
        actual = r.sha((self.root / "watchdog.lock").read_bytes())
        s.approval = (*s.approval[:-1], actual)
        s.live["enrollment"]["prefix_sha256"] = actual
        self.marker = self.root / "t17-s0-a1.admit"
        self.overlap = []
        step = s.step

        def check(name):
            if not self.marker.is_file() or not self.marker.stat().st_size:
                self.overlap.append("unrecorded")
            try:
                with q.service(self.root):
                    self.overlap.append("unlocked")
            except q.Occupied:
                pass
            except q.Hold:
                self.overlap.append("unavailable")
            step(name)

        s.step = check
        return s

    def reserve(self, s):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            result = self.m.reserve_once(s.release, s)
        self.assertEqual(out.getvalue(), "")
        self.assertFalse(self.overlap)
        return result

    def test_real_service_store_and_actual_actor_replay(self):
        s = self.fixture()
        held = self.reserve(s)
        self.assertIs(type(held), q.Reservation)
        self.assertIsNotNone(t17_owner.admission(s.release, held))
        self.assertEqual(held.admission.evidence_sha256, r.sha(s.envelope()))
        self.assertEqual(held.owner_pid, 41)
        self.assertEqual(self.marker.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(q.Occupied), q.service(self.root):
            self.fail("service entered during reservation")
        before = s.events.copy()
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, before)
        scope = dict(attempt=s.doc["attempt"], boot=s.doc["boot"], uid=s.doc["uid"],
                     release_sha256=s.release.digest, reservation_sha256=held.digest,
                     admission_sha256=held.admission.evidence_sha256, control_id=s.live["control_id"],
                     owner_pid=41, owner_birth_us=1041, session=309)
        raw = s.envelope()
        self.assertIs(self.m.matches(s.release, held, raw, scope), True)
        for key in scope:
            bad = scope.copy()
            bad[key] = BAD if type(scope[key]) is str else scope[key] + 1
            self.assertIs(self.m.matches(s.release, held, raw, bad), False)
        for bad in (b"", raw + b" ", b"{}", bytearray(raw)):
            self.assertIs(self.m.matches(s.release, held, bad, scope), False)

    def test_refused_and_interrupted_admissions_stay_spent(self):
        for phase in ("approved", "remote", "local", "seal"):
            with self.subTest(phase=phase):
                s = self.fixture()
                s.fault = phase
                self.assertIsNone(self.reserve(s))
                self.assertEqual(s.events[-1], phase)
                attempt = self.marker.read_bytes()
                prior = s.events.copy()
                s.fault = None
                self.assertIsNone(self.reserve(s))
                self.assertEqual(s.events, prior)
                self.assertEqual(self.marker.read_bytes(), attempt)
                with q.service(self.root) as permit:
                    self.assertTrue(permit.valid())

    def test_alias_shadow_and_residue_do_not_enter_callback(self):
        for name in ("t17-s0-a1.admit", t17_owner.EVALUATION, t17_owner.INTENT):
            s = self.fixture()
            path = self.root / name
            path.symlink_to(self.root / "absent")
            self.assertIsNone(self.reserve(s))
            self.assertTrue(path.is_symlink())
            self.assertEqual(s.events, [])
        s = self.fixture(commitment=BAD)
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, [])
        s = self.fixture()
        with q.service(self.root):
            self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, [])

    def test_must_compare_real_store_and_process(self):
        s = self.fixture()
        s.live["enrollment"]["prefix_sha256"] = BAD
        s.approval = (*s.approval[:-1], BAD)
        self.assertIsNone(self.reserve(s))
        self.assertNotIn("remote", s.events)
        for field, bad in (("getpid", 42), ("geteuid", 900)):
            s = self.fixture()
            with patch.object(q.os if field == "getpid" else self.m, field, return_value=bad):
                self.assertIsNone(self.reserve(s))
            self.assertFalse(s.written)

    def test_interrupted_persistence_has_no_happy_path(self):
        s = self.fixture()
        with patch.object(q, "_sync_data", side_effect=OSError("private failure")):
            self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, [])
        self.assertTrue(self.marker.exists())
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, [])
        for name in ("t17-s0-a1.admit", "quiet-provision.commit"):
            s = self.fixture()
            seal = s.seal

            def fail(raw):
                (self.root / name).chmod(0o640)
                return seal(raw)

            s.seal = fail
            self.assertIsNone(self.reserve(s))
            self.assertEqual(s.events[-1], "seal")
            self.assertEqual(len((self.root / "watchdog.lock").read_bytes().splitlines()), 1)
