"""T17 intake v2 R1 follow-up. Replay guards, static refusal and the returned reservation.

Synthetic only. The journal parser and JournalTx are real; the lock, store, actor and
proofs are in-memory objects. No file, process, clock or host is observed.
"""
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, replace
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_intake as m
from tests.contracts.physical_followups import test_t17_intake as t
from tests.contracts.physical_followups import test_t17_release as r


class Memory:
    """One in-memory mirrored journal at provision, entered through the real open_tx."""

    directory = 0

    def __init__(self, source):
        self.s = source
        self.pid, self.uid = 41, t.c.UID
        self.active = False
        self.spends, self.inspections, self.hooks = [], 0, {}
        # The approved fixture path stands in for the installed constant. It is never opened.
        self.root = Path(source.doc["paths"]["custody"])
        self.fields = dict(root=str(self.root), device=77, directory=88,
                           files=[11, 22], uid=t.c.UID)
        self.data = q._line("provision", b"", dict(
            **self.fields, release=source.release.digest,
            opening_sha256=source.doc["opening_sha256"]))
        prefix = q._sha(self.data)
        source.approval = (*source.approval[:-1], prefix)
        source.live["enrollment"]["prefix_sha256"] = source.verified["prefix_sha256"] = prefix
        self.published = None

    def identity(self):
        return dict(self.fields)

    def read(self):
        return self.data

    def _proofs(self, prefixes, last, pending):
        return None

    def inspect(self, **options):
        assert self.active, "inspection outside the transaction"
        self.inspections += 1
        return q._Store.inspect(self, **options)

    def append(self, previous, stage, line, *, check_actor=None):
        if check_actor is not None:
            check_actor()
        assert self.active and self.data == previous
        self.spends.append(stage)
        self.data += line
        self.published = self.inspect()
        return self.published

    @contextmanager
    def locked(self, root, *, write):
        assert write is True and root == self.root and not self.active
        self.active = True
        try:
            yield self
            hook = self.hooks.get("unlock")
            if hook is not None:
                hook()
        finally:
            self.active = False

    def reserve(self):
        actor = SimpleNamespace(getpid=lambda: self.pid, geteuid=lambda: self.uid)
        with ExitStack() as stack:
            for target, name, value in ((m, "PRODUCTION_CUSTODY", self.root),
                                        (q, "_locked", self.locked),
                                        (q, "_absent", lambda directory, name: None),
                                        (q, "os", actor), (m, "os", actor)):
                stack.enter_context(patch.object(target, name, value))
            return m.reserve_once(self.s.release, self.s)

    def reservation_from_bytes(self):
        """The reservation stated by the published journal bytes alone."""
        lines = self.data.splitlines(keepends=True)
        fields = json.loads(lines[-1])["fields"]
        return q.Reservation(q.Admission(**fields["admission"]), fields["owner_pid"],
                             q._sha(self.data))


def typed(held):
    adm = held.admission
    values = (held.owner_pid, held.digest, adm.boot, adm.evidence_sha256,
              adm.wall_ns, adm.monotonic_ns, adm.end_ns)
    return (type(held), type(adm), tuple(map(type, values)), values)


class ReturnedReservation(unittest.TestCase):
    """What the caller receives must be what the journal published, also after exit."""

    def test_control_returned_value_is_the_published_reservation(self):
        x = Memory(t.Sources())
        held = x.reserve()
        self.assertIs(type(held), q.Reservation)
        self.assertEqual(typed(held), typed(x.reservation_from_bytes()))
        self.assertEqual((x.spends, x.s.events), (["admit", "reserve"], t.PHASES))

    def test_drift_of_the_attached_reservation_at_exit_is_never_returned(self):
        cases = dict(
            owner_pid=lambda held: object.__setattr__(held, "owner_pid", held.owner_pid + 1),
            digest=lambda held: object.__setattr__(held, "digest", r.sha(b"other journal")),
            digest_alias=lambda held: object.__setattr__(held, "digest", t.Alias(held.digest)),
            evidence=lambda held: object.__setattr__(held.admission, "evidence_sha256",
                                                     r.sha(b"other envelope")),
            boot=lambda held: object.__setattr__(held.admission, "boot", t.c.BOOT),
            wall=lambda held: object.__setattr__(held.admission, "wall_ns",
                                                 held.admission.wall_ns + 1),
            monotonic=lambda held: object.__setattr__(held.admission, "monotonic_ns",
                                                      held.admission.monotonic_ns + 1),
            end=lambda held: object.__setattr__(held.admission, "end_ns",
                                                held.admission.end_ns + 1),
            admission=lambda held: object.__setattr__(
                held, "admission", replace(held.admission, wall_ns=held.admission.wall_ns + 1)),
        )
        for name, change in cases.items():
            with self.subTest(field=name):
                x = Memory(t.Sources())
                seen = []

                def drift():
                    seen.append((x.inspections, x.data))
                    change(x.published.held)

                x.hooks["unlock"] = drift
                held = x.reserve()
                expected = x.reservation_from_bytes()
                self.assertEqual(len(seen), 1)
                # Refuse, or return exactly the published reservation. Never the drifted one.
                if held is not None:
                    self.assertEqual(typed(held), typed(expected))
                # No reread, no second spend and no second reader call after the lock is gone.
                self.assertEqual((x.inspections, x.data), seen[0])
                self.assertEqual((x.spends, x.s.events), (["admit", "reserve"], t.PHASES))
                self.assertEqual(asdict(expected.admission),
                                 json.loads(x.data.splitlines()[-1])["fields"]["admission"])


class StaticRefusal(unittest.TestCase):
    def test_main_equal_to_controller_spends_nothing_and_reads_nothing(self):
        x = Memory(t.Sources())
        x.s.release = replace(x.s.release, main=x.s.doc["control_commit"])
        self.assertIsNone(x.reserve())
        self.assertEqual((x.spends, x.s.events, x.inspections), ([], [], 0))
        self.assertIsNone(m.admit(x.s.release, x.s, x.s.verified))
        self.assertEqual(x.s.events, [])


class PureSeal(unittest.TestCase):
    def test_local_evidence_changed_inside_seal_is_refused(self):
        for name in ("vetoes", "failures", "session"):
            with self.subTest(changed=name):
                s = t.Sources()
                raw, seal = s.envelope(), s.seal

                def change(data):
                    saved = seal(data)
                    if name == "session":
                        s.live["session"] += 1
                    else:
                        s.live[name].append("late")
                    return saved

                s.seal = change
                self.assertIsNone(m.admit(s.release, s, s.verified))
                self.assertEqual((s.events, s.written), (t.PHASES, [raw]))


class SoleReplayGuards(unittest.TestCase):
    """Each case is otherwise fully consistent and rehashed. One binding alone is wrong."""

    def setUp(self):
        self.s = s = t.Sources()
        self.raw = s.envelope()
        self.held = q.Reservation(q.Admission(s.doc["boot"], r.sha(self.raw), *s.live["at"],
                                               s.release.reserved_end_ns), 41, r.sha(b"held"))

    def match(self, raw, held, scope=None):
        s = self.s
        return m.matches(s.release, held, raw, scope or t.dispatch_scope(s, held),
                         enrollment=s.verified, state=s.approval[1], current=s.approval[2])

    def rehashed(self, raw, **admission):
        return replace(self.held, admission=replace(self.held.admission,
                                                    evidence_sha256=r.sha(raw), **admission))

    def test_control(self):
        self.assertIs(self.match(self.raw, self.held), True)

    def test_sealed_actor_is_the_reservation_owner(self):
        held = replace(self.held, owner_pid=42)
        scope = dict(t.dispatch_scope(self.s, held), owner_pid=42)
        self.assertIs(self.match(self.raw, held, scope), False)

    def test_sealed_final_pair_is_the_reserved_pair(self):
        adm = self.held.admission
        for change in (dict(monotonic_ns=adm.monotonic_ns + 1), dict(wall_ns=adm.wall_ns - 1)):
            with self.subTest(change=change):
                self.assertIs(self.match(self.raw, self.rehashed(self.raw, **change)), False)

    def test_sealed_bytes_are_canonical(self):
        record = json.loads(self.raw)
        for loose in (json.dumps(record, sort_keys=True, separators=(", ", ": ")).encode(),
                      json.dumps(dict(reversed(record.items())), separators=(",", ":")).encode(),
                      self.raw + b"\n"):
            with self.subTest(loose=loose[:24]):
                self.assertNotEqual(loose, self.raw)
                self.assertIs(self.match(loose, self.rehashed(loose)), False)

    def test_sealed_remote_row_is_the_approved_main(self):
        record = json.loads(self.raw)
        record["remote_sha256"] = r.sha(b"e" * 40 + t.MAIN)
        raw = t.canonical(record)
        self.assertIs(self.match(raw, self.rehashed(raw)), False)


if __name__ == "__main__":
    unittest.main()
