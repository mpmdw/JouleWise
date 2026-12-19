"""T17 intake v2. Synthetic callbacks and temporary custody with mocked identities and sync."""
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from importlib import import_module
from inspect import signature
from pathlib import Path
from tempfile import TemporaryDirectory
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_release as grant, t17_census, t17_owner
from tests.contracts.physical_followups import test_t17_census as c
from tests.contracts.physical_followups import test_t17_release as r
from tests.contracts.physical_followups import test_t17_storage as storage

NS = 10**9
BAD = r.sha(b"other source")
MAIN = b"\trefs/heads/main\n"
PHASES = ["approved", "remote", "local", "seal"]
LEGACY = ("t17-s0-a1.admit", "t17-s0-a1.evaluate", "t17-s0-a1.intent")


class Alias(str):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


@contextmanager
def fail_reverification_at(second):
    """Exercise a fresh verifier refusal after valid approval on the joined API."""
    real = grant.verify

    def verify(authority, state, current, document, now):
        checked = real(authority, state, current, document, now)
        return None if now >= second else checked

    with patch.object(grant, "verify", side_effect=verify) as seen:
        yield seen


class Sources:
    """Synthetic trusted reader. Every source call must be single-use."""

    def __init__(self, doc=None):
        a, state, current, raw, now = r.inputs(doc)
        self.release = grant.verify(a, state, current, raw, now)
        self.doc = doc = json.loads(raw)
        # These test doubles use a separate authority record from the grant.
        self.begin = [now * NS, 2000 * NS]
        self.approval = (a, state, current, raw, self.begin, r.sha(b"genesis"))
        self.refs = dict(rc=0, out=a["main"].encode() + MAIN, err=b"",
                         completed=[v + NS for v in self.begin])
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

    def expire_storage(self, at):
        # A genuinely re-rendered typed state whose item 810 expires during admission.
        a, state, _, doc, begin, prefix = self.approval
        lines = state.splitlines(keepends=True)
        i, = [i for i, line in enumerate(lines) if b'"number": 810,' in line]
        lines[i] = lines[i].replace(b'"expires_epoch_s": null', f'"expires_epoch_s": {at}'.encode())
        state = b"".join(lines)
        current = r.gen_current.render(state.decode())
        a.update(state_sha256=r.sha(state), current_sha256=r.sha(current))
        self.approval = a, state, current, doc, begin, prefix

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
        return canonical(dict(schema="joulewise.t17.s0.a1.admission.v2", begin=self.begin,
                              completed=self.refs["completed"],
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
            self.fail("missing scripts.t17_intake.admit(release, source, enrollment)")

    def check(self, s, *, valid=False, sealed=False, change_from_observer=False):
        before = deepcopy((s.release, s.approval, s.refs, s.live))
        # Compare to the original sealed bytes. In mutation cases the reader
        # itself writes one field after approval, and it must stay changed.
        written = [s.envelope()] if sealed or valid else []
        if change_from_observer:
            before[1][0]["state_sha256"] = BAD
        out = StringIO()
        with ExitStack() as stack, redirect_stdout(out), redirect_stderr(out):
            guards = [stack.enter_context(patch(item, create=True, side_effect=AssertionError("unexpected effect")))
                      for item in ("builtins.open", "io.open", "os.open", "os.system", "os.kill",
                                   "subprocess.Popen", "socket.socket", "time.time", "time.monotonic_ns",
                                   "scripts.quiet_interlock.reserve", "scripts.quiet_interlock.service",
                                   "scripts.quiet_interlock.resolve", "scripts.quiet_interlock.open_tx")]
            got = self.admit(s.release, s, s.verified)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual((s.release, s.approval, s.refs, s.live), before)
        self.assertEqual(s.events, ["approved", "remote", "local", "seal"][:len(s.events)])
        self.assertEqual(len(s.written), len(written))
        self.assertTrue(s.written == written)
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

    def test_storage_and_dispatch_control_id_can_start_at_admission(self):
        ident = storage.binding()["control_id"]
        for value, admitted in ((ident, True), (ident.upper(), False)):
            with self.subTest(value=value):
                s = Sources()
                s.live["control_id"] = value
                self.check(s, valid=admitted)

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
        self.assertNotIn("remote", s.events)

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

    def test_no_discovery_without_positive_slack_at_begin(self):
        for offset in (0, 1):
            s = Sources()
            s.begin[0] = (s.doc["allowed_t0"][1] - s.doc["setup_s"]) * NS + offset
            self.check(s)
            self.assertEqual(s.events, ["approved"])

    def test_each_clock_must_advance_and_fit_full_budget(self):
        for i in (0, 1):
            s = Sources()
            s.refs["completed"][i] = s.begin[i]
            s.live["at"][i] = s.begin[i]
            self.check(s)
            s = Sources()
            s.begin[0] = (s.doc["allowed_t0"][1] - s.doc["setup_s"] - 4) * NS
            s.refs["completed"] = [v + NS for v in s.begin]
            s.live["at"] = [v + 4 * NS for v in s.begin]
            s.live["at"][i] += 1
            self.check(s)

    def test_replay_both_final_seconds_with_the_original_inputs(self):
        s = Sources()
        s.refs["completed"] = [s.begin[0] + 2 * NS - 1, s.begin[1] + 2 * NS]
        s.live["census_ctx"]["bounds_ns"][0] += NS
        s.live["census"]["span_ns"][0] += NS
        s.live["at"][0] -= 1
        form = signature(grant.verify)
        with patch.object(grant, "verify", wraps=grant.verify) as verify:
            self.check(s, valid=True)
        calls = [form.bind(*c.args, **c.kwargs).args for c in verify.call_args_list]
        for second in range(r.AT, r.AT + 5):
            self.assertTrue((*s.approval[:4], second) in calls, "missing exact authority replay")

    def test_remote_completion_is_mandatory_and_exact(self):
        wall, mono = Sources().refs["completed"]
        for pair in (..., None, (wall, mono), [wall], [wall, mono, 0], [True, mono],
                     [wall, float(mono)], [float(wall), mono], [wall, 2**63]):
            with self.subTest(completed=pair):
                s = Sources()
                if pair is ...:
                    del s.refs["completed"]
                else:
                    s.refs["completed"] = pair
                self.check(s)
                self.assertEqual(s.events, PHASES[:2])

    def test_completion_must_precede_census_and_fit_both_clocks(self):
        for i in (0, 1):
            with self.subTest(edge="begin", clock=i):
                s = Sources()
                s.refs["completed"][i] = s.begin[i] - 1
                self.check(s)
                self.assertEqual(s.events, PHASES[:2])
            with self.subTest(edge="final", clock=i):
                s = Sources()
                s.refs["completed"][i] = s.live["at"][i] + 1
                self.check(s)
                self.assertEqual(s.events, PHASES[:3])
        s = Sources()
        s.refs["completed"][1] = s.live["census_ctx"]["bounds_ns"][0] + 1
        self.assertLess(s.refs["completed"][1], s.live["census"]["span_ns"][0])
        self.check(s)
        self.assertEqual(s.events, PHASES[:3])

    def test_completion_endpoints_are_inclusive(self):
        for edge in ("begin", "end"):
            s = Sources()
            if edge == "begin":
                s.refs["completed"] = s.begin.copy()
            else:
                wall, mono = s.live["at"]
                s.live["census_ctx"]["bounds_ns"] = [mono - 2, mono - 1]
                s.live["census"]["span_ns"] = [mono - 2, mono - 1]
                s.refs["completed"] = [wall, mono - 2]
            self.check(s, valid=True)

    def test_discovery_cannot_consume_the_setup_budget(self):
        for i in (0, 1):
            s = Sources()
            s.begin[0] = (s.doc["allowed_t0"][1] - s.doc["setup_s"] - 1) * NS
            s.refs["completed"] = [v + NS for v in s.begin]
            s.refs["completed"][i] += 1
            self.check(s)
            self.assertEqual(s.events, PHASES[:2])

    def test_storage_expiry_during_reservation_refuses_before_discovery(self):
        for at in (r.AT + 1, r.AT + 4, r.private()["reserved_end"]):
            with self.subTest(at=at):
                s = Sources()
                s.expire_storage(at)
                self.assertIsNone(grant.verify(*s.approval[:4], r.AT))
                self.check(s)
                self.assertEqual(s.events, PHASES[:1])
        s = Sources()
        s.expire_storage(s.doc["reserved_end"] + 1)
        self.check(s, valid=True)

    def test_reverification_can_fail_at_projected_discovery_before_local(self):
        s = Sources()
        s.refs["completed"][0] -= 1
        self.assertEqual(grant.verify(*s.approval[:4], r.AT + 1), s.release)
        with fail_reverification_at(r.AT + 1) as seen:
            self.check(s)
        self.assertEqual([call.args[-1] for call in seen.call_args_list], [r.AT, r.AT + 1])
        self.assertEqual(s.events, PHASES[:2])

    def test_completion_pair_cannot_change_inside_local_or_seal(self):
        for phase in ("local", "seal"):
            with self.subTest(phase=phase):
                s = Sources()
                original, raw = getattr(s, phase), s.envelope()

                def mutate(*args):
                    result = original(*args)
                    s.refs["completed"][1] -= 1
                    return result

                setattr(s, phase, mutate)
                self.assertIsNone(self.admit(s.release, s, s.verified))
                self.assertEqual(s.events, PHASES[:PHASES.index(phase) + 1])
                self.assertTrue(s.written == ([raw] if phase == "seal" else []))

    def test_replay_refuses_failed_reverification_on_either_clock_before_seal(self):
        for wall, mono in ((0, 0), (-1, 0), (0, -1), (-1, -1)):
            with self.subTest(wall=wall, mono=mono):
                s = Sources()
                at = s.live["at"]
                at[0] += wall
                at[1] += mono
                self.assertEqual(grant.verify(*s.approval[:4], r.AT + 4), s.release)
                valid = wall == mono == -1
                with fail_reverification_at(r.AT + 4) as seen:
                    self.check(s, valid=valid)
                self.assertEqual(seen.call_args.args[-1], r.AT + (3 if valid else 4))
                self.assertEqual(s.events, PHASES if valid else PHASES[:3])

    def test_exact_release_and_plain_remote_keys(self):
        for field, alias in (("main", Alias), ("digest", Alias), ("document", bytearray),
                             ("reserved_end_ns", float)):
            s = Sources()
            value = getattr(s.release, field)
            self.assertEqual(alias(value), value)
            s.release = replace(s.release, **{field: alias(value)})
            self.check(s)
            self.assertNotIn("remote", s.events)
        s = Sources()
        s.refs[Alias("rc")] = s.refs.pop("rc")
        self.check(s)
        self.assertEqual(s.events, PHASES[:2])

    def test_control_uuid_cannot_be_boot(self):
        s = Sources()
        s.live["control_id"] = s.doc["boot"].lower()
        self.check(s)

    def test_actor_cannot_be_born_after_admission_began(self):
        s = Sources()
        born = s.begin[0] // 1000 + 1
        ctx, seen = s.live["census_ctx"], s.live["census"]
        for row in seen["table"] + [detail["row"] for detail in seen["details"]]:
            if row[0] in (41, 52):
                row[1] = born + (row[0] == 52)
        for detail in seen["details"]:
            if detail["row"][2] == 41:
                detail["parent_birth_us"] = born
        ctx["chain"][0][1] = s.live["actor"][1] = born
        self.assertTrue(t17_census.clean(ctx, seen))
        self.check(s)

    def test_seven_role_specific_nonempty_sources(self):
        s = Sources()
        for digest in (s.doc["sampler_sha256"], s.doc["protocol"]["design"], "f"*64,
                       r.sha(b""), r.sha(bytes(32)), s.live["sources"]["host"],
                       s.release.digest, s.doc["opening_sha256"], s.verified["prefix_sha256"],
                       s.approval[0]["state_sha256"], s.approval[0]["current_sha256"],
                       s.live["reviewed"]["deployment"]):
            with self.subTest(digest=digest):
                s = Sources()
                s.live["sources"]["clock"] = digest
                self.check(s)
                self.assertEqual(s.events, PHASES[:3])

    def test_changes_to_earlier_inputs_during_seal(self):
        for name in ("refs", "live", "verified", "begin", "release"):
            s = Sources()
            original, raw = s.seal, s.envelope()

            def change(data):
                saved = original(data)
                if name == "release":
                    object.__setattr__(s.release, "main", Alias(s.release.main))
                elif name == "begin":
                    s.begin[0] += 1
                else:
                    getattr(s, name).clear()
                return saved

            s.seal = change
            self.assertIsNone(self.admit(s.release, s, s.verified))
            self.assertEqual(s.written, [raw])


def dispatch_scope(s, held):
    return dict(attempt=s.doc["attempt"], boot=s.doc["boot"], uid=s.doc["uid"],
                release_sha256=s.release.digest, reservation_sha256=held.digest,
                admission_sha256=held.admission.evidence_sha256, control_id=s.live["control_id"],
                owner_pid=41, owner_birth_us=1041, session=309)


class Replay(unittest.TestCase):
    """A sealed digest alone cannot authenticate its own original enrollment."""

    def setUp(self):
        self.m = import_module("scripts.t17_intake")
        self.s = s = Sources()
        self.inputs = dict(enrollment=s.verified, state=s.approval[1], current=s.approval[2])
        self.raw = s.envelope()
        self.held = q.Reservation(q.Admission(s.doc["boot"], r.sha(self.raw), *s.live["at"],
                                                s.release.reserved_end_ns), 41, r.sha(b"held"))
        self.scope = dispatch_scope(s, self.held)

    def match(self, **changes):
        args = dict(release=self.s.release, held=self.held, raw=self.raw, scope=self.scope,
                    **self.inputs)
        args.update(changes)
        try:
            return self.m.matches(**args)
        except TypeError as exc:
            self.fail(f"matches must accept original enrollment and historical state/current ({exc})")

    def test_original_inputs_are_mandatory(self):
        self.assertIs(self.m.matches(self.s.release, self.held, self.raw, self.scope), False)
        self.assertIs(self.match(), True)
        for key in self.inputs:
            self.assertIs(self.match(**{key: None}), False)
        for key in ("state", "current"):
            self.assertIs(self.match(**{key: self.inputs[key] + b" "}), False)
        for key in self.s.verified:
            self.assertIs(self.match(enrollment=dict(self.s.verified, **{key: BAD})), False)

    def test_valid_envelope_other_than_the_one_sealed(self):
        self.s.live["control_id"] = "11111111-2222-4333-8444-555555555555"
        self.assertNotEqual(self.raw, self.s.envelope())
        self.assertIs(self.match(raw=self.s.envelope(), scope=dispatch_scope(self.s, self.held)), False)

    def test_replay_checks_completion_against_historical_grant(self):
        form = signature(grant.verify)
        with patch.object(grant, "verify", wraps=grant.verify) as verify:
            self.assertIs(self.match(), True)
        calls = [form.bind(*c.args, **c.kwargs).args for c in verify.call_args_list]
        for second in (r.AT, r.AT + 1, r.AT + 4):
            self.assertTrue((*self.s.approval[:4], second) in calls, "missing historical replay")

    def test_replay_rejects_rehashed_missing_late_or_mistyped_completion(self):
        for case in ("legacy", "absent", "clock", "overlap", "type"):
            with self.subTest(case=case):
                data = json.loads(self.raw)
                if case in ("legacy", "absent"):
                    del data["completed"]
                    if case == "legacy":
                        data["schema"] = "joulewise.t17.s0.a1.admission.v1"
                elif case == "clock":
                    data["completed"][0] = data["local"]["at"][0] + 1
                elif case == "overlap":
                    data["completed"][1] += 1
                else:
                    data["completed"][1] = float(data["completed"][1])
                raw = canonical(data)
                adm = replace(self.held.admission, evidence_sha256=r.sha(raw))
                held = replace(self.held, admission=adm)
                self.assertIs(self.match(raw=raw, held=held, scope=dispatch_scope(self.s, held)), False)

    def test_rehashed_substitutions_and_expired_authority(self):
        for change in ("prefix_sha256", "opening_sha256", "wall", "projected"):
            s = Sources()
            if change in ("wall", "projected"):
                s.expire_storage(r.AT + 4)
                s.live["at"][0] -= int(change == "projected")
            else:
                s.live["enrollment"][change] = BAD
            raw = s.envelope()
            adm = replace(self.held.admission, evidence_sha256=r.sha(raw), wall_ns=s.live["at"][0])
            held = replace(self.held, admission=adm)
            self.assertIs(self.match(raw=raw, held=held, scope=dispatch_scope(s, held),
                                     state=s.approval[1], current=s.approval[2]), False)


class LockedAdmission(unittest.TestCase):
    def setUp(self):
        self.m = import_module("scripts.t17_intake")
        self.pid = self.enterContext(patch.object(os, "getpid", return_value=41))
        self.uid = self.enterContext(patch.object(os, "geteuid", return_value=c.UID))
        self.enterContext(patch.object(self.m, "geteuid", self.uid, create=True))
        self.enterContext(patch.object(os, "fsync"))
        self.enterContext(patch.object(q, "_sync_data"))
        # Map just the disposable custody identities to the synthetic UID.
        def identity(info):
            return os.stat_result((*info[:4], c.UID, *info[5:]))
        stat, fstat = os.stat, os.fstat
        self.enterContext(patch.object(os, "stat", lambda *a, **k: identity(stat(*a, **k))))
        self.enterContext(patch.object(os, "fstat", lambda fd: identity(fstat(fd))))

    def fixture(self, *, commitment=None, boot=None, wrong_path=False, invalid=None):
        self.pid.return_value, self.uid.return_value = 41, c.UID
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve() / "magistrate"
        self.root.mkdir(mode=0o700)
        self.enterContext(patch.object(self.m, "PRODUCTION_CUSTODY", self.root))
        self.lock = self.root / "watchdog.lock"
        self.lock.touch(mode=0o600)
        doc = r.private()
        if boot:
            doc["boot"] = boot
        if not wrong_path:
            doc["paths"]["custody"] = str(self.root)
        s = Sources(doc)
        if invalid:
            # Well-formed release wrapper and matching journal, invalid static grant.
            doc.update(invalid)
            data = canonical(doc)
            s.release = replace(s.release, document=data, digest=r.sha(data),
                                reserved_end_ns=doc["reserved_end"] * NS)
        q.provision(self.root, s.release.digest, commitment or doc["opening_sha256"])
        self.provision = self.lock.read_bytes()
        actual = r.sha(self.provision)
        s.approval = (*s.approval[:-1], actual)
        s.live["enrollment"]["prefix_sha256"] = s.verified["prefix_sha256"] = actual
        self.marker = self.root / "quiet-admit.commit"
        self.overlap = []
        step = s.step

        def check(name):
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

    def journal(self, *stages):
        raw = self.lock.read_bytes()
        self.assertEqual(raw, (self.root / "quiet-owner.log").read_bytes())
        self.assertTrue(raw.startswith(self.provision))
        self.assertEqual([json.loads(line)["kind"] for line in raw.splitlines()], list(stages))
        for kind in stages:
            self.assertEqual((self.root / f"quiet-{kind}.commit").stat().st_mode & 0o777, 0o400)
        for name in LEGACY:
            self.assertFalse(os.path.lexists(self.root / name))
        return raw

    def test_real_service_store_and_actual_actor_replay(self):
        for boot in ("aaaaaaaa-1010-4010-8010-101010101010", "AAAAAAAA-1010-4010-8010-101010101010"):
            s = self.fixture(boot=boot)
            held = self.reserve(s)
            self.assertIs(type(held), q.Reservation)
            self.assertIsNotNone(t17_owner.admission(s.release, held))
            self.assertEqual(held.admission.evidence_sha256, r.sha(s.envelope()))
            self.assertEqual((held.owner_pid, held.admission.boot), (41, boot))
            raw = self.journal("provision", "admit", "reserve")
            self.assertEqual(held.digest, r.sha(raw))
            with self.assertRaises(q.Occupied), q.service(self.root):
                self.fail("service entered during reservation")
            self.assertIsNone(self.reserve(s))
            self.assertEqual(s.events, PHASES)
            scope = dispatch_scope(s, held)
            original = dict(enrollment=s.verified, state=s.approval[1], current=s.approval[2])
            def matches(raw, submitted):
                return self.m.matches(s.release, held, raw, submitted, **original)
            self.assertIs(matches(s.envelope(), scope), True)
            for key in scope:
                value = scope[key]
                bad = BAD if type(value) is str else value + 1
                self.assertIs(matches(s.envelope(), dict(scope, **{key: bad})), False)
            scope[Alias("session")] = scope.pop("session")
            self.assertIs(matches(s.envelope(), scope), False)
            for bad in (b"", s.envelope() + b" ", b"{}", bytearray(s.envelope())):
                self.assertIs(matches(bad, dispatch_scope(s, held)), False)

    def test_refused_and_interrupted_admissions_stay_spent(self):
        for phase in PHASES:
            with self.subTest(phase=phase):
                s = self.fixture()
                s.fault = phase
                self.assertIsNone(self.reserve(s))
                self.assertEqual(s.events, PHASES[:PHASES.index(phase) + 1])
                raw = self.journal("provision", "admit")
                prior = s.events.copy()
                s.fault = None
                self.assertIsNone(self.reserve(s))
                self.assertEqual(s.events, prior)
                self.assertEqual(self.lock.read_bytes(), raw)
                with q.service(self.root) as permit:
                    self.assertTrue(permit.valid())

    def test_alias_shadow_and_residue_do_not_enter_callback(self):
        for name in LEGACY:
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
        self.journal("provision")

    def test_must_compare_real_store_and_process(self):
        s = self.fixture()
        s.live["enrollment"]["prefix_sha256"] = BAD
        s.approval = (*s.approval[:-1], BAD)
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, ["approved"])
        s = self.fixture()
        self.pid.return_value = 42
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, PHASES[:3])
        self.assertFalse(s.written)
        self.journal("provision", "admit")

    def test_interrupted_persistence_has_no_happy_path(self):
        s = self.fixture()
        with patch.object(q, "_sync_data", side_effect=OSError("private failure")):
            self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, [])
        self.assertTrue(self.marker.exists())
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, [])
        for name in ("quiet-admit.commit", "quiet-provision.commit"):
            s = self.fixture()
            seal = s.seal

            def fail(raw):
                (self.root / name).chmod(0o640)
                return seal(raw)

            s.seal = fail
            self.assertIsNone(self.reserve(s))
            self.assertEqual(s.events, PHASES)
            self.assertEqual(len(self.lock.read_bytes().splitlines()), 2)

    def test_bad_static_inputs_do_not_spend_or_contact_a_reader(self):
        for case in ("pid", "uid", "main", "end", "boot", "custody"):
            with self.subTest(case=case):
                s = self.fixture(wrong_path=case == "custody",
                                 invalid={"boot": "aAAAAAAA-1010-4010-8010-101010101010"}
                                 if case == "boot" else None)
                if case == "pid":
                    self.pid.return_value = 1
                if case == "uid":
                    self.uid.return_value = c.UID + 1
                if case == "main":
                    s.release = replace(s.release, main=Alias(s.release.main))
                if case == "end":
                    s.release = replace(s.release, reserved_end_ns=s.release.reserved_end_ns + 1)
                with patch.object(q, "open_tx", create=True, wraps=getattr(q, "open_tx", None)) as opener:
                    self.assertIsNone(self.reserve(s))
                if case == "custody":
                    opener.assert_not_called()
                self.assertEqual(s.events, [])
                self.journal("provision")

    def test_shortened_static_windows_cannot_consume_admission(self):
        d = r.private()
        for bad in (dict(setup_s=779), dict(expires_at=d["last_arm"] + 179),
                    dict(reserved_end=d["reserved_end"] - 1)):
            with self.subTest(field=next(iter(bad))):
                s = self.fixture(invalid=bad)
                self.assertIsNone(self.reserve(s))
                self.assertEqual(s.events, [])
                self.journal("provision")

    def test_no_reader_lookup_before_admission_or_on_contention(self):
        source = self.fixture()
        accessed = []

        class Device:
            approved = source.approved
            local = source.local
            seal = source.seal

            @property
            def remote(self):
                accessed.append("remote")
                return source.remote

        # A method lookup must not itself contact a source while the service owns the mutex.
        with q.service(self.root):
            self.assertIsNone(self.m.reserve_once(source.release, Device()))
        self.assertEqual(accessed, [])
        self.assertEqual(source.events, [])
        self.journal("provision")

    def test_lost_binding_on_context_exit_preserves_reservation_without_return(self):
        source = self.fixture()
        real_open = q.open_tx

        @contextmanager
        def late(*args, **kwargs):
            with real_open(*args, **kwargs) as tx:
                yield tx
            source.refs["completed"][0] += 1

        with patch.object(q, "open_tx", late):
            self.assertIsNone(self.reserve(source))
        self.assertEqual(source.events, PHASES)
        self.journal("provision", "admit", "reserve")

    def test_late_discovery_spends_without_seal_or_reservation(self):
        s = self.fixture()
        s.refs["completed"][1] += 1
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, PHASES[:3])
        self.assertFalse(s.written)
        self.journal("provision", "admit")

    def test_short_storage_authority_stops_at_approval_after_spend(self):
        s = self.fixture()
        s.expire_storage(r.AT + 4)
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, PHASES[:1])
        self.assertFalse(s.written)
        self.journal("provision", "admit")

    def test_failed_projected_reverification_is_spent_but_never_sealed(self):
        s = self.fixture()
        s.live["at"][0] -= 1
        with fail_reverification_at(r.AT + 4) as seen:
            self.assertIsNone(self.reserve(s))
        self.assertEqual(seen.call_args.args[-1], r.AT + 4)
        self.assertEqual(s.events, PHASES[:3])
        self.assertFalse(s.written)
        self.journal("provision", "admit")

    def test_single_transaction_and_four_distinct_gated_calls(self):
        s = self.fixture()
        self.assertTrue(hasattr(q, "JournalTx"), "missing v2 transaction")
        call, spend = q.JournalTx.call, q.JournalTx.spend
        trace = []

        def observe(tx, fn, *a, **kw):
            i = len(s.events)
            stage = tx.state.stage
            value = call(tx, fn, *a, **kw)
            trace.append((tx, stage, s.events[i:]))
            return value

        def record(tx, kind, fields):
            trace.append((tx, tx.state.stage, kind))
            return spend(tx, kind, fields)

        with patch.object(q, "open_tx", wraps=q.open_tx) as opener, \
                patch.object(q.JournalTx, "call", observe), patch.object(q.JournalTx, "spend", record):
            self.assertIs(type(self.reserve(s)), q.Reservation)
        opener.assert_called_once_with(self.root, expected_release=s.release.digest,
                                       expected_commitment=s.doc["opening_sha256"], expected_uid=c.UID)
        self.assertEqual(len(trace), 6)
        tx = trace[0][0]
        self.assertEqual(trace, [(tx, "provision", "admit"),
                                 *((tx, "admit", [name]) for name in PHASES), (tx, "admit", "reserve")])
        with self.assertRaises(q.Hold):
            tx.gate()

    def test_spent_even_if_one_record_moves(self):
        s = self.fixture()
        s.fault = "remote"
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, PHASES[:2])
        self.assertTrue(self.marker.is_file())
        self.marker.rename(self.root / "preserved")
        s.fault = None
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, PHASES[:2])
        with self.assertRaises(q.Hold), q.service(self.root):
            self.fail("service entered without admit proof")

    def test_gate_every_reader_before_any_next_callback(self):
        for phase in PHASES:
            for fault in ("proof", "pid", "uid", "legacy"):
                with self.subTest(phase=phase, fault=fault):
                    s = self.fixture()
                    step = s.step

                    def damage(name):
                        step(name)
                        if name != phase:
                            return
                        if fault == "pid":
                            self.pid.return_value += 1
                        elif fault == "uid":
                            self.uid.return_value += 1
                        elif fault == "proof":
                            (self.root / "quiet-provision.commit").chmod(0o640)
                        else:
                            (self.root / LEGACY[-1]).touch()

                    s.step = damage
                    self.assertIsNone(self.reserve(s))
                    self.assertEqual(s.events, PHASES[:PHASES.index(phase) + 1])
                    self.assertEqual(len(self.lock.read_bytes().splitlines()), 2)
                    self.assertFalse((self.root / "quiet-reserve.commit").exists())

    def test_recheck_prior_objects_and_proofs_through_publication(self):
        for changed in ("authority", "begin", "refs", "completed", "local", "release", "proof"):
            with self.subTest(changed=changed):
                s = self.fixture()
                injected = []

                def interrupt(_fd):
                    if injected or not (self.root / "quiet-reserve.commit").exists():
                        return
                    injected.append(changed)
                    if changed == "proof":
                        self.marker.rename(self.root / "preserved")
                    elif changed == "release":
                        object.__setattr__(s.release, "main", Alias(s.release.main))
                    elif changed == "begin":
                        s.begin[1] += 1
                    elif changed == "refs":
                        s.refs["rc"] = False
                    elif changed == "completed":
                        s.refs["completed"][1] -= 1
                    elif changed == "authority":
                        s.approval[0]["main"] = Alias(s.release.main)
                    else:
                        s.live["session"] = float(s.live["session"])

                with patch.object(q, "_sync_data", interrupt):
                    result = self.reserve(s)
                self.assertEqual(injected, [changed])
                self.assertIsNone(result)
                self.assertEqual(s.events, PHASES)
                self.assertIsNone(self.reserve(s))
                self.assertEqual(s.events, PHASES)

    def test_lost_reply_can_leave_occupied_custody(self):
        s = self.fixture()
        self.assertTrue(hasattr(q, "JournalTx"), "missing v2 transaction")
        spend = q.JournalTx.spend
        published = []

        def lost(tx, kind, fields):
            result = spend(tx, kind, fields)
            if kind == "reserve":
                published.append(result.held)
                raise OSError("lost private reply")
            return result

        with patch.object(q.JournalTx, "spend", lost):
            self.assertIsNone(self.reserve(s))
        self.assertEqual(len(published), 1)
        self.assertIs(type(published[0]), q.Reservation)
        self.assertEqual(published[0].digest, r.sha(self.journal("provision", "admit", "reserve")))
        with self.assertRaises(q.Occupied), q.service(self.root):
            self.fail("service entered an uncertain reservation")
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, PHASES)

    def test_cancellation_propagates_without_reviving_admission(self):
        class Cancelled(BaseException):
            pass

        s = self.fixture()
        remote = s.remote

        def cancel():
            remote()
            raise Cancelled()

        s.remote = cancel
        with self.assertRaises(Cancelled):
            self.reserve(s)
        self.journal("provision", "admit")
        self.assertIsNone(self.reserve(s))
        self.assertEqual(s.events, PHASES[:2])
