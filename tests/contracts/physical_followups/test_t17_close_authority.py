"""Inert owner and verifier trials at the shared journal boundary."""

from dataclasses import replace
import os
from unittest import TestCase
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_close, t17_owner
from tests.contracts.physical_followups import test_t17_owner as fx


class Authority(TestCase):
    def attempted(self):
        a = fx.Local(self)
        with fx.Actor().on():
            self.assertEqual(t17_owner.dispatch_once(a.release, a.held, fx.PRE, a,
                                                     retained=a.closer.retained), "ATTEMPTED")
        self.assertFalse(a.wrong)
        a.closer.e["dispatch_evidence"] = a.proof()
        return a

    def prepared(self, entry):
        a = self.attempted()
        if entry is t17_close.resolve:
            with fx.Actor(fx.close.CLOSER).on():
                self.assertEqual(t17_close.recover_once(a.release, a.held, a.closer, retained=a.closer.retained),
                                 "RECOVERY_RECORDED")
        a.closer.calls.clear()
        return a

    def held(self, a, entry, *, release=None):
        before = fx.lines(a)
        self.assertEqual(entry(release or a.release, a.held, a.closer, retained=a.closer.retained), "HOLD")
        self.assertEqual(a.closer.calls, [])
        self.assertFalse(a.closer.seals)
        self.assertEqual(fx.lines(a), before)

    def test_revision_must_agree_with_published_evaluation(self):
        for entry in (t17_close.recover_once, t17_close.resolve):
            with self.subTest(entry=entry.__name__):
                a = self.prepared(entry)
                other = replace(a.release, main="6" * 40)
                self.assertNotEqual(other.main, fx.journal(a).payloads["evaluate"]["main"])
                self.assertIsNotNone(t17_owner.admission(other, a.held))
                with fx.Actor(fx.close.CLOSER).on():
                    self.held(a, entry, release=other)

    def test_actor_cannot_change_between_entry_and_open(self):
        for entry in (t17_close.recover_once, t17_close.resolve):
            for pid in (fx.l.OWNER, 73):
                with self.subTest(entry=entry.__name__, pid=pid):
                    a = self.prepared(entry)
                    initial = [fx.close.CLOSER]
                    with fx.Actor(fx.close.CLOSER).on(), patch.object(
                            os, "getpid", lambda: initial.pop() if initial else pid):
                        self.held(a, entry)

    def test_authority_cannot_change_during_journal_open(self):
        original = q._Store.inspect
        for entry in (t17_close.recover_once, t17_close.resolve):
            for attr in ("reserved_end_ns", "main"):
                with self.subTest(entry=entry.__name__, attr=attr):
                    a = self.prepared(entry)
                    changes = []

                    def inspect(store, **kwargs):
                        state = original(store, **kwargs)
                        if not changes:
                            value = a.release.reserved_end_ns + 1 if attr == "reserved_end_ns" else "6" * 40
                            changes.append(value)
                            object.__setattr__(a.release, attr, value)
                        return state

                    with fx.Actor(fx.close.CLOSER).on(), patch.object(q._Store, "inspect", inspect):
                        self.held(a, entry)
                    self.assertEqual(len(changes), 1)

    def test_known_reused_or_empty_preflight_rejected_before_evaluation(self):
        for role in ("admission", "release", "reservation", "empty", "zero", "uniform"):
            a = fx.Local(self)
            digest = dict(admission=a.held.admission.evidence_sha256, release=a.release.digest,
                          reservation=a.held.digest, empty=fx.f.sha(b""),
                          zero=fx.f.sha(bytes(32)), uniform="1" * 64)[role]
            with self.subTest(role=role), fx.Actor().on():
                self.assertEqual(t17_owner.dispatch_once(a.release, a.held, digest, a,
                                                         retained=a.closer.retained), "HOLD")
                self.assertEqual((fx.kinds(a), a.calls), (fx.RESERVED, []))

    def test_host_and_confirmation_digests_have_distinct_roles(self):
        for name in ("data", "final"):
            for key in ("preflight", "reservation", "release"):
                with self.subTest(record=name, other=key):
                    a = fx.Local(self)
                    getattr(a, name)["source_sha256"] = {
                        "preflight": fx.PRE, "reservation": a.held.digest, "release": a.release.digest,
                    }[key]
                    with fx.Actor().on():
                        self.assertEqual(t17_owner.dispatch_once(a.release, a.held, fx.PRE, a,
                                                                 retained=a.closer.retained), "HOLD")
                    self.assertFalse(a.sent)
                    self.assertEqual(a.calls, ["evaluate"] if name == "data" else ["evaluate", "confirm"])

    def test_stop_restoration_and_clearance_cannot_reuse_setup_sources(self):
        for name in ("s", "r", "f"):
            for key in ("preflight", "data", "final"):
                with self.subTest(record=name, other=key):
                    a = self.attempted()
                    c = a.closer
                    digest = fx.PRE if key == "preflight" else getattr(a, key)["source_sha256"]
                    getattr(c, name)["source_sha256"] = digest
                    c.rebind_stop()
                    with fx.Actor(fx.close.CLOSER).on():
                        self.assertEqual(fx.close.close_pair(t17_close, a.release, a.held, c), "HOLD")
                    self.assertNotIn("opening", c.calls)
                    self.assertNotIn("resolve", fx.kinds(a))
                    if name == "s" and key == "preflight":
                        self.assertNotIn("recover", fx.kinds(a))

    def test_archive_reusing_the_stop_source_cannot_qualify_clean(self):
        a = self.attempted()
        c = a.closer
        c.e["archive_sha256"] = c.s["source_sha256"]
        with fx.Actor(fx.close.CLOSER).on():
            self.assertEqual(fx.close.close_pair(t17_close, a.release, a.held, c), "RECOVERED")
        self.assertFalse(c.probe.reads)

    def test_witness_time_must_match_exact_nanoseconds(self):
        for ns in (-100, -1, 0, 1, 100):
            with self.subTest(offset=ns):
                a = self.attempted()
                c = a.closer
                c.s["at"][0] += ns
                c.rebind_stop()
                with fx.Actor(fx.close.CLOSER).on():
                    self.assertEqual(fx.close.close_pair(t17_close, a.release, a.held, c),
                                     "RECOVERED" if ns else "CLEAN")
                if ns:
                    self.assertFalse(c.probe.reads)
