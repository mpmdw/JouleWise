"""Additional synthetic adversarial checks for the independent close transaction."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_close, t17_owner, t17_release, t17_storage
from tests.contracts.physical_followups import test_t17_close as t


class ChallengedClose(unittest.TestCase):
    setUp = t.Resolution.setUp
    check = t.Resolution.check

    def invoke(self, a, pid=t.CLOSER):
        output = io.StringIO()
        with (patch.object(q.os, "getpid", return_value=pid),
              patch.object(t17_owner, "dispatched", a.dispatched),
              redirect_stdout(output), redirect_stderr(output)):
            result = t.close_pair(t17_close, a.release, a.held, a)
        self.assertEqual((output.getvalue(), a.wrong), ("", []))
        return result

    def test_corrupt_mirror_and_missing_peer_never_reach_install(self):
        for damage in ("torn", "missing"):
            with self.subTest(damage=damage):
                a = t.attempted(self)
                peer = a.root / "quiet-owner.log"
                if damage == "torn":
                    with peer.open("ab") as stream:
                        stream.write(b"{")
                else:
                    peer.unlink()
                self.assertEqual(self.invoke(a), "HOLD")
                self.assertEqual(a.calls, [])
                with self.assertRaises(q.Hold):
                    with q.service(a.root):
                        self.fail("damaged custody authorized re-entry")

    def test_provisioned_opening_must_also_match_release(self):
        # Construct a distinct synthetic enrollment, with another commitment.
        a = t.Install(self, refused=True, untouched=True)
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "magistrate"
        root.mkdir(mode=0o700)
        (root / "watchdog.lock").touch(mode=0o600)
        doc = json.loads(a.release.document)
        doc["paths"]["custody"] = str(root)
        a.release = t17_release.verify(*t.r.inputs(doc))
        a.root, a.key = root, b"Y" * 32
        q.provision(root, a.release.digest, t.f.sha(a.key))
        admission = a.held.admission
        with patch.object(q.os, "getpid", return_value=t.l.OWNER):
            a.held = q.reserve(root, a.release.digest, lambda: admission,
                               expected_commitment=t.f.sha(a.key), expected_uid=t.p.UID)
        for obj in (a.s["scope"], a.r["scope"], a.r["storage_ctx"]["bound"], a.r["storage"]["bound"],
                    a.f["scope"], a.f["census_ctx"]["scope"], a.f["census"]["scope"]):
            obj.update(release_sha256=a.release.digest, reservation_sha256=a.held.digest)
        a.r["terminal_sha256"] = t.h(a.s)
        self.check(a, "HOLD")
        self.assertEqual(a.calls, [])
        self.assertEqual((a.root / "quiet-owner.log").read_bytes().count(b"\n"), 3)
        with (patch.object(q.os, "getpid", return_value=t.CLOSER),
              q.open_tx(root, expected_release=a.release.digest, expected_uid=t.p.UID,
                        expected_commitment=t.f.sha(a.key)) as tx):
            tx.spend("recover", dict(verifier_pid=t.CLOSER, terminal_sha256=t.h(a.s),
                                     stop_kind="undispatched"))
        a.recorded = deepcopy(a.r)
        with patch.object(q.os, "getpid", return_value=t.CLOSER):
            self.assertEqual(t17_close.resolve(a.release, a.held, a, retained=a.retained), "HOLD")
        self.assertEqual(a.calls, [])

    def test_verifier_and_storage_identity(self):
        for route, value in [(("scope", "closer_pid"), 88), (("scope", "closer_birth_us"), True),
                             (("scope", "owner_birth_us"), t.r.AT * 10**6 + 1),
                             (("scope", "control_id"), "bad"), (("wrapper", "pid"), t.CLOSER),
                             (("wrapper", "pid"), t.l.OWNER), (("wrapper", "exit_rc"), 0.0),
                             (("wrapper", "token"), "f" * 32), (("wrapper",), None), (("storage_mode",), "untouched"),
                             (("owner_exit",), False), (("source_sha256",), None)]:
            with self.subTest(route=route):
                a = t.attempted(self)
                if route == ("source_sha256",):
                    value = t.f.sha(a.retained["admission"])
                    self.assertEqual(value, a.held.admission.evidence_sha256)
                    self.assertNotEqual(value, a.s["source_sha256"])
                t.f.amend(a.s, route, value)
                self.check(a, "HOLD")
                self.assertEqual(a.calls, ["stop"])

    def test_missing_exit_proof_is_safe_recovery_only(self):
        for key in ("owner_exit", "runner_exit", "wrapper_exit"):
            with self.subTest(key=key):
                a = t.attempted(self)
                if key == "wrapper_exit":
                    a.s["wrapper"]["exit_rc"] = None
                else:
                    a.s[key] = None
                a.rebind_stop()
                self.check(a, "RECOVERED")
                self.assertEqual(a.calls, ["stop", "recover", "stop", "recorded_recovery", "finish", "opening"])

    def test_positive_storage_check_for_other_stop_is_insufficient(self):
        for key, value in (("kind", "undispatched"), ("stopped_ns", t.at(t.f.T0 + 3999)[1])):
            with self.subTest(key=key):
                a = t.attempted(self)
                a.r["storage"]["close"][key] = value
                self.assertIs(t17_storage.restored(a.r["storage_ctx"], a.r["storage"]), True)
                self.check(a, "HOLD")
                self.assertEqual(a.calls, ["stop", "recover"])

    def test_quarantine_on_late_wall_stop_or_substituted_meter_or_absent_intent(self):
        for issue in ("stop", "meter", "intent"):
            with self.subTest(issue=issue):
                a = t.attempted(self)
                if issue == "stop":
                    a.s["at"][0] = (t.f.T0 + 10970) * t.NS + 1
                    a.e["terminal_ctx"]["witness"]["close_at_ns"] = a.s["at"][0]
                    a.e["terminal_ctx"]["checked_at"] = t.f.T0 + 10980
                    a.r["at"][0] = a.s["at"][0] + 10 * t.NS
                    a.rebind_stop()
                elif issue == "meter":
                    a.e["terminal_ctx"]["witness"]["meter_argv"][0] = "/fixture/other/.venv/bin/python"
                else:
                    a.e["dispatch_evidence"] = None
                self.check(a, "RECOVERED")
                self.assertEqual(a.probe.reads, [])

    def test_stale_safety_and_unresolved_clock_faults(self):
        for issue in ("after", "stale", "changed", "future", "quarantine", "replay", "zero"):
            with self.subTest(issue=issue):
                a = t.attempted(self)
                if issue == "after":
                    a.r["at"][1] = a.r["storage"]["observed"]["tick"] - 1
                elif issue == "stale":
                    a.f["census_ctx"]["bounds_ns"][0] = a.r["at"][1] - 1
                    a.f["census"]["span_ns"][0] = a.r["at"][1] - 1
                elif issue == "changed":
                    a.r["scope"]["closer_birth_us"] += 1
                elif issue == "future":
                    a.e["terminal_ctx"]["checked_at"] = a.f["at"][0] // t.NS + 1
                elif issue == "quarantine":
                    a.f["quarantine"] = ["0" * 64]
                elif issue == "replay":
                    a.f["source_sha256"] = a.s["source_sha256"]
                else:
                    for obj in (a.f["census"], a.f["census_ctx"]):
                        obj["routes"]["login"] = "0" * 64
                self.check(a, "HOLD")
                self.assertNotIn("opening", a.calls)

    def test_interrupted_callbacks_do_not_leak_or_skip_restoration(self):
        for phase in ("stop", "recover", "recorded_recovery", "evidence", "read", "finish", "opening"):
            with self.subTest(phase=phase):
                a = t.attempted(self)
                original = getattr(a, phase)

                def interrupt(*args):
                    original(*args)
                    error = KeyboardInterrupt if phase in ("recorded_recovery", "read") else SystemExit
                    raise error(t.f.SENTINEL)

                setattr(a, phase, interrupt)
                self.check(a, "HOLD")
                self.assertEqual(a.calls[-1], phase)
                self.assertEqual(a.calls.count("recover"), int(phase != "stop"))

    def test_callbacks_cannot_rewrite_a_prior_proof_or_candidate(self):
        for phase in ("recover", "read", "finish", "opening"):
            with self.subTest(phase=phase):
                a = t.Install(self, refused=True) if phase == "finish" else t.attempted(self)
                original = getattr(a, phase)

                def change(*args):
                    if phase == "finish":
                        args[1]["status"] = "CLEAN"
                    result = original(*args)
                    if phase == "recover":
                        a.s["source_sha256"] = t.OTHER
                    elif phase == "read":
                        a.e["archive_sha256"] = t.OTHER
                    elif phase == "opening":
                        a.f["scope"]["closer_pid"] = 44
                    return result

                setattr(a, phase, change)
                self.assertEqual(self.invoke(a), "HOLD")
                self.assertEqual(a.calls[-1], phase)
                with self.assertRaises(q.Occupied):
                    with q.service(a.root):
                        self.fail("mutable proof released reservation")

    def test_census_profile_cannot_hide_a_surviving_actor(self):
        for role in ("owner", "wrapper", "reused"):
            with self.subTest(role=role):
                a = t.attempted(self)
                policy, seen = a.f["census_ctx"], a.f["census"]
                scope = a.s["scope"]
                pid, birth = scope["owner_pid"], scope["owner_birth_us"]
                if role == "wrapper":
                    pid, birth = a.s["wrapper"]["pid"], a.s["wrapper"]["birth_us"]
                elif role == "reused":
                    birth += 1
                t.p.add((policy, seen), pid, 1, t.p.image(t.p.BIN + "permitted"), "base")
                seen["details"][-1]["row"][1] = seen["table"][-1][1] = birth
                self.assertIs(t.t17_census.clean(policy, seen), True)
                self.check(a, "CLEAN" if role == "reused" else "HOLD")

    def test_pid_change_in_stop_callback_disallows_recovery(self):
        a = t.attempted(self)
        original = a.stop
        with patch.object(q.os, "getpid", return_value=t.CLOSER) as identity:
            def stop(held):
                value = original(held)
                identity.return_value = t.CLOSER + 1
                return value

            a.stop = stop
            self.assertEqual(t17_close.recover_once(a.release, a.held, a, retained=a.retained), "HOLD")
        self.assertEqual(a.calls, ["stop"])


class SplitClose(unittest.TestCase):
    def call(self, a, method, want, pid=t.CLOSER, uid=t.p.UID):
        out = io.StringIO()
        fn = getattr(t17_close, method, None)
        self.assertTrue(callable(fn), "missing " + method)
        with (patch.object(q.os, "getpid", return_value=pid),
              patch.object(q.os, "geteuid", return_value=uid),
              patch.object(t17_owner, "dispatched", a.dispatched),
              redirect_stdout(out), redirect_stderr(out)):
            result = fn(a.release, a.held, a, retained=a.retained)
        self.assertEqual((type(result), result, out.getvalue(), a.wrong), (str, want, "", []))
        with t.journal(a) as tx:
            self.assertEqual(tx.state.resolved, want in ("CLEAN", "RECOVERED"))

    def recorded(self, a, pid=t.CLOSER, *, spent_by=None):
        """Construct an independently published recovery for release-only tests."""
        for scope in (a.s["scope"], a.r["scope"]):
            scope["closer_pid"] = pid
        a.rebind_stop()
        actor = pid if spent_by is None else spent_by
        with patch.object(q.os, "getpid", return_value=actor), t.journal(a) as tx:
            tx.spend("recover", dict(verifier_pid=actor, terminal_sha256=t.h(a.s), stop_kind=a.s["kind"]))
        a.recorded = deepcopy(a.r)
        return a

    def test_branch_and_no_launch_proof(self):
        for stage in ("reserve", "evaluate", "dispatch"):
            for refused, untouched in ((False, False), (True, True), (True, False)):
                with self.subTest(stage=stage, refused=refused, untouched=untouched):
                    a = t.attempted(self, stage=stage, refused=refused, untouched=untouched)
                    self.call(a, "resolve", "HOLD")
                    self.assertEqual(a.calls, [])
                    legal = not (stage == "dispatch" and untouched or stage != "dispatch" and not refused)
                    self.call(a, "recover_once", "RECOVERY_RECORDED" if legal else "HOLD")
                    self.assertEqual(a.calls, ["stop", "recover"] if legal else ["stop"])
                    with t.journal(a) as tx:
                        self.assertEqual(tx.state.stage, "recover" if legal else stage)
                    if legal:
                        self.call(a, "recover_once", "HOLD")
                        self.assertEqual(a.calls, ["stop", "recover"])
                        self.call(a, "resolve", "RECOVERED" if refused else "CLEAN")
                        self.assertEqual(a.calls.count("recover"), 1)
                        self.assertEqual(a.calls.count("recorded_recovery"), 1)
                        if refused:
                            self.assertNotIn("evidence", a.calls)

    def test_new_actor_after_early_refusal_never_repeats_recovery(self):
        a = self.recorded(t.Install(self, refused=True), pid=71)
        a.f["at"][0] -= 1
        self.call(a, "resolve", "HOLD")
        self.assertEqual(a.calls, ["stop", "recorded_recovery", "finish"])
        a.f["at"][0] += 1
        a.f["quarantine"] = [t.OTHER]
        self.call(a, "resolve", "RECOVERED")
        self.assertEqual(a.calls[3:], ["stop", "recorded_recovery", "finish", "opening"])

    def test_finish_chain_must_name_the_live_release_actor(self):
        a = self.recorded(t.Install(self, refused=True), pid=71)
        self.call(a, "resolve", "HOLD", pid=72)
        self.assertEqual(a.calls, ["stop", "recorded_recovery", "finish"])

    def test_stop_verifier_and_recorded_recovery_must_replay(self):
        for change in ("stop", "verifier", "absent", "stale", "storage", "uid", "owner"):
            with self.subTest(change=change):
                a = self.recorded(t.attempted(self), pid=71, spent_by=72 if change == "verifier" else 71)
                if change == "stop":
                    a.s["source_sha256"] = t.OTHER
                if change == "absent":
                    a.recorded = None
                if change == "stale":
                    a.recorded["terminal_sha256"] = t.OTHER
                if change == "storage":
                    a.recorded["storage"]["remount"]["rc"] = 1
                self.call(a, "resolve", "HOLD", pid=t.l.OWNER if change == "owner" else t.CLOSER,
                          uid=t.p.UID + (change == "uid"))
                expected = [] if change in ("uid", "owner") else ["stop"]
                if change in ("absent", "stale", "storage"):
                    expected.append("recorded_recovery")
                self.assertEqual(a.calls, expected)

    def test_final_census_excludes_every_known_incarnation_even_on_quarantine(self):
        for role in ("wrapper", "owner", "transfer", "recovery", "recycled"):
            with self.subTest(role=role):
                a = t.attempted(self)
                scope = a.s["scope"]
                pid, birth = 71, scope["closer_birth_us"]
                if role == "wrapper":
                    wrapper = a.s["wrapper"]
                    pid, birth = wrapper["pid"], wrapper["birth_us"]
                    wrapper["birth_us"] += 1  # valid handoff still names the live incarnation
                elif role == "owner":
                    pid, birth = scope["owner_pid"], scope["owner_birth_us"]
                    for obj in (a.s, a.r, a.f):
                        obj["scope"]["owner_birth_us"] += 1
                elif role == "transfer":
                    # A conflicting owner only in the transfer is still a known identity.
                    pid = 73
                    a.e["transfer"]["scope"].update(owner_pid=pid, owner_birth_us=birth)
                elif role == "recycled":
                    birth += 1
                self.recorded(a, pid=71)
                policy, census = a.f["census_ctx"], a.f["census"]
                t.p.add((policy, census), pid, 1, t.p.image(t.p.BIN + "other"), "base")
                census["details"][-1]["row"][1] = census["table"][-1][1] = birth
                self.assertIs(t.t17_census.clean(policy, census), True)
                self.call(a, "resolve", "CLEAN" if role == "recycled" else "HOLD")
                self.assertIn("stop", a.calls)
                if role != "recycled":
                    self.assertNotIn("opening", a.calls)

    def test_callback_revocation_prevents_the_next_effect(self):
        for phase in ("stop", "recover", "recorded_recovery", "read", "finish", "opening"):
            with self.subTest(phase=phase):
                a = t.attempted(self)
                if phase not in ("stop", "recover"):
                    self.recorded(a)
                original = getattr(a, phase)

                def damage(*args):
                    value = original(*args)
                    (a.root / "quiet-reserve.commit").chmod(0o600)
                    return value

                setattr(a, phase, damage)
                action = "recover_once" if phase in ("stop", "recover") else "resolve"
                fn = getattr(t17_close, action, None)
                self.assertTrue(callable(fn), "missing " + action)
                with (patch.object(q.os, "getpid", return_value=t.CLOSER),
                      patch.object(t17_owner, "dispatched", a.dispatched)):
                    self.assertEqual(fn(a.release, a.held, a, retained=a.retained), "HOLD")
                self.assertEqual(a.calls[-1:], [phase])
                self.assertFalse((a.root / "quiet-resolve.commit").exists())

    def test_typed_authority_stays_bound_across_every_installation_call(self):
        # A frozen record alone does not protect a retained reference to its fields.
        for phase in ("stop", "recover", "recorded_recovery", "evidence", "read", "finish", "opening"):
            with self.subTest(phase=phase):
                a = t.attempted(self)
                recovering = phase in ("stop", "recover")
                if not recovering:
                    self.recorded(a)
                original = getattr(a, phase)

                def drift(*args):
                    result = original(*args)
                    if phase == "finish":
                        object.__setattr__(a.release, "main", "6" * 40)
                    else:
                        vars(a.held.admission)["monotonic_ns"] += 1
                    return result

                setattr(a, phase, drift)
                self.call(a, "recover_once" if recovering else "resolve", "HOLD")
                self.assertEqual(a.calls[-1:], [phase])

    def test_lost_recovery_reply_is_spent(self):
        a = t.attempted(self)
        original = a.recover

        def lose(*args):
            original(*args)
            raise KeyboardInterrupt(t.f.SENTINEL)

        a.recover = lose
        self.call(a, "recover_once", "HOLD", uid=t.p.UID + 1)
        self.assertEqual(a.calls, [])
        self.call(a, "recover_once", "HOLD")
        self.call(a, "recover_once", "HOLD")
        self.assertEqual(a.calls, ["stop", "recover"])
        a.recorded = None
        self.call(a, "resolve", "HOLD")
        self.assertEqual(a.calls[2:], ["stop", "recorded_recovery"])
