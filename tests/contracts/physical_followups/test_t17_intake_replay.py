"""T17 intake. Replay guards, static refusal and the returned reservation.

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
        if stage == "reserve" and "publish" in self.hooks:
            self.hooks["publish"]()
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


def detach(parent, key, *, mutate=True):
    """The enclosing record compares equal even after the old object changes."""
    original = parent[key]
    parent[key] = original.copy()
    if mutate:
        if type(original) is list:
            original.append(1)
        else:
            original.clear()
    return original


class RetainedObservations(unittest.TestCase):
    def test_checked_completion_cannot_move_while_reading_local_evidence(self):
        for installed in (False, True):
            for fault in ("pre_begin", "overlap", "unchecked_second", "equal_copy"):
                with self.subTest(installed=installed, fault=fault):
                    s = t.Sources()
                    mem = Memory(s)
                    if fault == "overlap":
                        # The actual remote read ends after the census began.
                        s.refs["completed"] = [v + 2 * t.NS for v in s.begin]

                    def local():
                        old = detach(s.refs, "completed", mutate=False)
                        if fault == "pre_begin":
                            old[:] = [1, 1]
                        elif fault == "overlap":
                            old[1] = s.live["census_ctx"]["bounds_ns"][0]
                        elif fault == "unchecked_second":
                            old[0] += t.NS
                        return t.Sources.local(s)

                    s.local = local
                    result = mem.reserve() if installed else m.admit(s.release, s, s.verified)
                    self.assertIsNone(result)
                    self.assertEqual(s.events, t.PHASES[:3])
                    self.assertEqual(s.written, [])
                    self.assertEqual(mem.spends, ["admit"] if installed else [])

    def test_detached_approval_stops_before_the_next_reader(self):
        for installed in (False, True):
            with self.subTest(installed=installed):
                s = t.Sources()
                mem = Memory(s)

                def remote():
                    detach(s.approval[0], "reviewed")
                    return t.Sources.remote(s)

                s.remote = remote
                result = mem.reserve() if installed else m.admit(s.release, s, s.verified)
                self.assertIsNone(result)
                self.assertEqual(s.events, t.PHASES[:2])
                self.assertEqual(mem.spends, ["admit"] if installed else [])

    def test_nested_drift_during_seal_prevents_reservation(self):
        for key in ("at", "vetoes", "sources", "census_ctx", "census", "enrollment"):
            with self.subTest(key=key):
                s = t.Sources()
                mem = Memory(s)

                def seal(raw):
                    if key == "census_ctx":
                        detach(s.live[key], "bounds_ns")
                    elif key == "census":
                        detach(s.live[key], "span_ns")
                    else:
                        detach(s.live, key)
                    return t.Sources.seal(s, raw)

                s.seal = seal
                self.assertIsNone(mem.reserve())
                self.assertEqual(s.events, t.PHASES)
                self.assertEqual(mem.spends, ["admit"])

    def test_drift_at_publication_or_exit_leaves_the_reservation_spent(self):
        for stage in ("publish", "unlock"):
            for field in ("reviewed", "completed", "sources", "span_ns"):
                with self.subTest(stage=stage, field=field):
                    s = t.Sources()
                    mem = Memory(s)
                    parent = dict(reviewed=s.approval[0], completed=s.refs,
                                  sources=s.live, span_ns=s.live["census"])[field]
                    observed = []

                    def change():
                        observed.append(tuple(mem.spends))
                        detach(parent, field)

                    mem.hooks[stage] = change
                    self.assertIsNone(mem.reserve())
                    self.assertEqual(observed, [("admit", "reserve")])
                    self.assertEqual(mem.reservation_from_bytes().admission.evidence_sha256,
                                     r.sha(s.written[0]))
                    self.assertFalse(mem.active)


class StaticResolution(unittest.TestCase):
    def test_opaque_class_keys_and_attribute_types_refuse_without_lookup(self):
        calls = []

        class Key(str):
            def __hash__(self):
                calls.append("hash")
                return str.__hash__(self)

            def __eq__(self, other):
                calls.append("eq")
                return str.__eq__(self, other)

        class Meta(type):
            def __getattribute__(cls, name):
                calls.append(name)
                return super().__getattribute__(name)

        class Attribute(metaclass=Meta):
            def __get__(self, instance, owner):
                calls.append("get")

        keyed = type("Keyed", (t.Sources,), {Key("remote"): t.Sources.remote})
        desc = type("Descriptor", (), {Key("__set__"): lambda *args: calls.append("set")})
        cases = (keyed, type("Child", (keyed,), {}),
                 type("WithMeta", (t.Sources,), {"remote": Attribute()}),
                 type("WithDescriptor", (t.Sources,), {"remote": desc()}))
        for cls in cases:
            for shadow in (False, True):
                with self.subTest(reader=cls.__name__, shadow=shadow):
                    s = cls()
                    mem = Memory(s)
                    if shadow:
                        vars(s)["remote"] = lambda: t.Sources.remote(s)
                    calls.clear()
                    self.assertIsNone(m.admit(s.release, s, s.verified))
                    with patch.object(mem, "locked", side_effect=q.Hold("busy")) as lock:
                        self.assertIsNone(mem.reserve())
                        lock.assert_not_called()
                    self.assertIsNone(mem.reserve())
                    self.assertEqual((calls, s.events, mem.spends), ([], [], []))

    def test_valid_inherited_readers_reach_busy_lock_and_no_callback(self):
        class Reader(t.Sources):
            pass

        s = Reader()
        mem = Memory(s)
        with patch.object(mem, "locked", side_effect=q.Hold("busy")) as lock:
            self.assertIsNone(mem.reserve())
            lock.assert_called_once_with(mem.root, write=True)
        self.assertEqual((s.events, mem.spends), ([], []))
        self.assertIsNotNone(m.admit(s.release, s, s.verified))
        self.assertEqual(s.events, t.PHASES)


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

    def test_repeated_scope_does_not_make_a_reservation_digest_independent(self):
        s, held = self.s, self.held
        for digest in (s.release.digest, "f" * 64, r.sha(b""), r.sha(bytes(32)),
                       s.verified["prefix_sha256"], held.admission.evidence_sha256,
                       s.live["sources"]["host"], s.doc["opening_sha256"]):
            with self.subTest(digest=digest):
                self.assertIs(self.match(self.raw, replace(held, digest=digest)), False)

    def test_prefix_cannot_reuse_a_different_approved_digest(self):
        s = self.s
        for digest in (r.sha(s.approval[1]), r.sha(s.approval[2]), r.sha(s.refs["out"]),
                       s.doc["sampler_sha256"], *s.doc["reviewed"].values(),
                       *s.doc["protocol"].values()):
            with self.subTest(digest=digest):
                s.approval = (*s.approval[:-1], digest)
                s.verified["prefix_sha256"] = s.live["enrollment"]["prefix_sha256"] = digest
                raw = s.envelope()
                self.assertIs(self.match(raw, self.rehashed(raw)), False)
                self.assertIsNone(m.admit(s.release, s, s.verified))
                self.assertEqual(s.events, ["approved"])
                s.events.clear()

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
