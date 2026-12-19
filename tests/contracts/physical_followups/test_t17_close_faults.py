"""Additional synthetic adversarial checks for the independent close transaction."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_close, t17_owner, t17_release, t17_storage
from tests.contracts.physical_followups import test_t17_close as t


class ChallengedClose(unittest.TestCase):
    owner = t17_owner
    close = t17_close
    check = t.Resolution.check

    def invoke(self, a, pid=t.CLOSER):
        output = io.StringIO()
        with (patch.object(q.os, "getpid", return_value=pid),
              patch.object(t17_owner, "dispatched", a.dispatched),
              redirect_stdout(output), redirect_stderr(output)):
            result = t17_close.resolve(a.release, a.held, a)
        self.assertEqual((output.getvalue(), a.wrong), ("", []))
        return result

    def test_corrupt_mirror_and_missing_peer_never_reach_install(self):
        for damage in ("torn", "missing"):
            with self.subTest(damage=damage):
                a = t.Install(self)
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
            a.held = q.reserve(root, a.release.digest, lambda: admission)
        for obj in (a.s["scope"], a.r["scope"], a.r["storage_ctx"]["bound"], a.r["storage"]["bound"],
                    a.f["scope"], a.f["census_ctx"]["scope"], a.f["census"]["scope"]):
            obj.update(release_sha256=a.release.digest, reservation_sha256=a.held.digest)
        a.r["terminal_sha256"] = t.h(a.s)
        self.check(a, "HOLD")
        self.assertEqual((a.root / "quiet-owner.log").read_bytes().count(b"\n"), 2)

    def test_verifier_and_storage_identity(self):
        for route, value in [(("scope", "closer_pid"), 88), (("scope", "closer_birth_us"), True),
                             (("scope", "owner_birth_us"), t.r.AT * 10**6 + 1),
                             (("scope", "control_id"), "bad"), (("wrapper", "pid"), t.CLOSER),
                             (("wrapper", "pid"), t.l.OWNER), (("wrapper", "exit_rc"), 0.0),
                             (("wrapper", "token"), "f" * 32), (("storage_mode",), "untouched"),
                             (("owner_exit",), False), (("source_sha256",), t.f.sha(b"independent admission"))]:
            with self.subTest(route=route):
                a = t.Install(self)
                t.f.amend(a.s, route, value)
                self.check(a, "HOLD")
                self.assertEqual(a.calls, ["stop"])

    def test_missing_exit_proof_is_safe_recovery_only(self):
        for key in ("wrapper", "owner_exit", "runner_exit"):
            with self.subTest(key=key):
                a = t.Install(self)
                a.s[key] = None
                a.rebind_stop()
                self.check(a, "RECOVERED")
                self.assertEqual(a.calls, ["stop", "recover", "finish", "opening"])

    def test_positive_storage_check_for_other_stop_is_insufficient(self):
        for key, value in (("kind", "undispatched"), ("stopped_ns", t.at(t.f.T0 + 3999)[1])):
            with self.subTest(key=key):
                a = t.Install(self)
                a.r["storage"]["close"][key] = value
                self.assertIs(t17_storage.restored(a.r["storage_ctx"], a.r["storage"]), True)
                self.check(a, "HOLD")
                self.assertEqual(a.calls, ["stop", "recover"])

    def test_quarantine_on_late_wall_stop_or_substituted_meter_or_absent_intent(self):
        for issue in ("stop", "meter", "intent"):
            with self.subTest(issue=issue):
                a = t.Install(self)
                if issue == "stop":
                    a.s["at"][0] = (t.f.T0 + 10970) * t.NS + 1
                    a.e["terminal_ctx"]["witness"]["close_at"] = a.s["at"][0] / t.NS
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
                a = t.Install(self)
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
        for phase in ("stop", "recover", "evidence", "read", "finish", "opening"):
            with self.subTest(phase=phase):
                a = t.Install(self)
                original = getattr(a, phase)

                def interrupt(*args):
                    original(*args)
                    raise SystemExit(t.f.SENTINEL)

                setattr(a, phase, interrupt)
                self.check(a, "RECOVERED" if phase in ("evidence", "read") else "HOLD")
                self.assertEqual(a.calls.count("recover"), int(phase != "stop"))

    def test_callbacks_cannot_rewrite_a_prior_proof_or_candidate(self):
        for phase in ("recover", "read", "finish", "opening"):
            with self.subTest(phase=phase):
                a = t.Install(self, refused=phase == "finish")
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
                self.assertEqual(self.invoke(a), "RECOVERED" if phase == "read" else "HOLD")
                if phase == "read":
                    self.assertIsNone(a.candidates[0]["archive_sha256"])
                else:
                    with self.assertRaises(q.Occupied):
                        with q.service(a.root):
                            self.fail("mutable proof released reservation")

    def test_census_profile_cannot_hide_a_surviving_actor(self):
        for role in ("owner", "wrapper", "reused"):
            with self.subTest(role=role):
                a = t.Install(self)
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
        a = t.Install(self)
        original = a.stop
        with patch.object(q.os, "getpid", return_value=t.CLOSER) as identity:
            def stop(held):
                value = original(held)
                identity.return_value = t.CLOSER + 1
                return value

            a.stop = stop
            self.assertEqual(t17_close.resolve(a.release, a.held, a), "HOLD")
        self.assertEqual(a.calls, ["stop"])
