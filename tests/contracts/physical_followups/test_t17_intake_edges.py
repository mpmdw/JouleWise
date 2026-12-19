"""Discriminating edge and negative tests for T17 intake v2 R1 (PR #1070).

Covers F1 (nested all-zero placeholders in census), F2 (static-only reader
bindings without descriptor or __getattribute__ side effects), F3 (zero
initial slack static refusal before spend), and F4a/F4b/F4c (prefix hygiene,
remote-row digest reuse, and post-exit / extra-attribute Reservation checks),
together with real positive controls. Synthetic inert fixtures only.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_census, t17_intake as intake, t17_release as grant
from tests.contracts.physical_followups import test_t17_census as c
from tests.contracts.physical_followups import test_t17_intake as base
from tests.contracts.physical_followups import test_t17_release as r

NS = 10**9
ZERO64 = "0" * 64
READERS = ("approved", "remote", "local", "seal")


class _CustodyCase(unittest.TestCase):
    """Inert temporary custody harness matching test_t17_intake.LockedAdmission."""

    def setUp(self):
        self.pid = self.enterContext(patch.object(os, "getpid", return_value=41))
        self.uid = self.enterContext(patch.object(os, "geteuid", return_value=c.UID))
        self.enterContext(patch.object(os, "fsync"))
        self.enterContext(patch.object(q, "_sync_data"))

        def identity(info):
            return os.stat_result((*info[:4], c.UID, *info[5:]))

        stat, fstat = os.stat, os.fstat
        self.enterContext(patch.object(os, "stat", lambda *a, **k: identity(stat(*a, **k))))
        self.enterContext(patch.object(os, "fstat", lambda fd: identity(fstat(fd))))

    def make_custody(self, doc=None, *, verify_at=None):
        self.pid.return_value, self.uid.return_value = 41, c.UID
        root = Path(self.enterContext(TemporaryDirectory())).resolve() / "magistrate"
        root.mkdir(mode=0o700)
        self.enterContext(patch.object(intake, "PRODUCTION_CUSTODY", root))
        lock = root / "watchdog.lock"
        lock.touch(mode=0o600)
        doc = r.private() if doc is None else deepcopy(doc)
        doc["paths"]["custody"] = str(root)
        if verify_at is None:
            s = base.Sources(doc)
        else:
            a, state, current, raw, _ = r.inputs(doc)
            rel = grant.verify(a, state, current, raw, verify_at)
            self.assertIs(type(rel), grant.Release)
            s = base.Sources()
            s.doc = doc
            s.release = rel
            s.begin = [verify_at * NS, 2000 * NS]
            s.approval = (a, state, current, raw, s.begin, r.sha(b"genesis"))
            s.refs = dict(
                rc=0,
                out=a["main"].encode() + base.MAIN,
                err=b"",
                completed=[v + NS for v in s.begin],
            )
            s.live["at"] = [(verify_at + 4) * NS, 2004 * NS]
            s.live["boot"] = doc["boot"]
            s.live["uid"] = doc["uid"]
            s.live["enrollment"].update(
                custody=str(root),
                release_sha256=rel.digest,
                opening_sha256=doc["opening_sha256"],
            )
            s.verified = deepcopy(s.live["enrollment"])
            for side in (s.live["census_ctx"], s.live["census"]):
                side["scope"].update(release_sha256=rel.digest, boot=doc["boot"].lower())
        q.provision(root, s.release.digest, s.doc["opening_sha256"])
        prov = lock.read_bytes()
        prefix = r.sha(prov)
        s.approval = (*s.approval[:-1], prefix)
        s.live["enrollment"]["prefix_sha256"] = s.verified["prefix_sha256"] = prefix
        return root, lock, s

    def stages(self, lock: Path) -> list[str]:
        return [json.loads(line)["kind"] for line in lock.read_bytes().splitlines()]

    def silent_reserve(self, release, source):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            got = intake.reserve_once(release, source)
        self.assertEqual(out.getvalue(), "")
        return got

    def silent_admit(self, release, source, enrollment):
        out = StringIO()
        with ExitStack() as stack, redirect_stdout(out), redirect_stderr(out):
            guards = [
                stack.enter_context(patch(name, create=True, side_effect=AssertionError("unexpected effect")))
                for name in (
                    "builtins.open", "io.open", "os.open", "os.system", "os.kill",
                    "subprocess.Popen", "socket.socket", "time.time", "time.monotonic_ns",
                    "scripts.quiet_interlock.open_tx", "scripts.quiet_interlock.service",
                )
            ]
            got = intake.admit(release, source, enrollment)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual(out.getvalue(), "")
        return got

    def match_rehashed(self, s, held=None):
        raw = s.envelope()
        if held is None:
            held = q.Reservation(
                q.Admission(s.doc["boot"], r.sha(raw), *s.live["at"], s.release.reserved_end_ns),
                41,
                r.sha(b"held"),
            )
        scope = base.dispatch_scope(s, held)
        return intake.matches(
            s.release, held, raw, scope,
            enrollment=s.verified, state=s.approval[1], current=s.approval[2],
        )


class PositiveControls(_CustodyCase):
    """Real positive controls proving safe static bindings and tight valid grants pass."""

    def test_safe_static_bindings_pass_both_admit_and_reserve_once(self):
        # Plain regular methods, plain instance functions, class-level bound methods,
        # and exact @staticmethod wrappers must all succeed identically on both paths.
        def build_variants(s):
            class BoundMethods:
                approved = s.approved
                remote = s.remote
                local = s.local
                seal = s.seal

            class StaticMethods:
                @staticmethod
                def approved():
                    return s.approved()

                @staticmethod
                def remote():
                    return s.remote()

                @staticmethod
                def local():
                    return s.local()

                @staticmethod
                def seal(raw):
                    return s.seal(raw)

            instance_funcs = SimpleNamespace(
                approved=lambda: s.approved(),
                remote=lambda: s.remote(),
                local=lambda: s.local(),
                seal=lambda raw: s.seal(raw),
            )
            return (
                ("regular_methods", s),
                ("instance_functions", instance_funcs),
                ("class_bound_methods", BoundMethods()),
                ("staticmethods", StaticMethods()),
            )

        for label in ("regular_methods", "instance_functions", "class_bound_methods", "staticmethods"):
            with self.subTest(binding=label):
                _, lock, s = self.make_custody()
                reader = dict(build_variants(s))[label]
                adm = self.silent_admit(s.release, reader, s.verified)
                self.assertIs(type(adm), q.Admission)
                self.assertEqual(s.events, base.PHASES)
                s.events.clear()
                s.written.clear()
                held = self.silent_reserve(s.release, reader)
                self.assertIs(type(held), q.Reservation)
                self.assertEqual(s.events, base.PHASES)
                self.assertEqual(self.stages(lock), ["provision", "admit", "reserve"])
                self.assertIs(self.match_rehashed(s, held), True)

    def test_classmethod_static_binding_passes_both_admit_and_reserve_once(self):
        # Safe exact @classmethod binding must work identically on admit() and reserve_once().
        _, lock, s = self.make_custody()

        class ClassMethodReader:
            @classmethod
            def approved(cls):
                return s.approved()

            @classmethod
            def remote(cls):
                return s.remote()

            @classmethod
            def local(cls):
                return s.local()

            @classmethod
            def seal(cls, raw):
                return s.seal(raw)

        reader = ClassMethodReader()
        adm = self.silent_admit(s.release, reader, s.verified)
        self.assertIs(type(adm), q.Admission)
        s.events.clear()
        s.written.clear()
        held = self.silent_reserve(s.release, reader)
        self.assertIs(type(held), q.Reservation)
        self.assertEqual(self.stages(lock), ["provision", "admit", "reserve"])

    def test_minimal_positive_initial_slack_grant_succeeds(self):
        # Positive control for F3: earliest_setup + setup_s == allowed_t0[1] - 1 has
        # positive initial slack and succeeds when all timestamps fit within that second.
        doc = r.private()
        tight = doc["allowed_t0"][1] - doc["setup_s"] - 1
        doc["earliest_setup"] = tight
        _, lock, s = self.make_custody(doc, verify_at=tight)
        s.begin = [tight * NS, 2000 * NS]
        s.approval = (*s.approval[:4], s.begin, s.approval[5])
        s.refs["completed"] = [tight * NS + 100, 2000 * NS + 100]
        s.live["census_ctx"]["bounds_ns"] = [2000 * NS + 100, 2000 * NS + 200]
        s.live["census"]["span_ns"] = [2000 * NS + 100, 2000 * NS + 200]
        s.live["at"] = [tight * NS + 300, 2000 * NS + 300]
        self.assertIs(type(self.silent_admit(s.release, s, s.verified)), q.Admission)
        s.events.clear()
        s.written.clear()
        held = self.silent_reserve(s.release, s)
        self.assertIs(type(held), q.Reservation)
        self.assertEqual(self.stages(lock), ["provision", "admit", "reserve"])


class NestedPlaceholdersAndReplayHygiene(_CustodyCase):
    """Negative tests for F1 (nested all-zero digests) and F4a/F4b/F4c."""

    def test_f1_all_zero_digest_in_nested_census_refused_everywhere(self):
        def mutate_route(s):
            s.live["census_ctx"]["routes"]["watchdog"] = ZERO64
            s.live["census"]["routes"]["watchdog"] = ZERO64

        def mutate_image(s):
            s.live["census_ctx"]["profiles"][0]["image"]["code_sha256"] = ZERO64
            s.live["census"]["details"][0]["image"]["code_sha256"] = ZERO64

        def mutate_quit(s):
            s.live["census_ctx"]["apps"][0]["quit_sha256"] = ZERO64
            s.live["census"]["quits"][0]["quit_sha256"] = ZERO64

        def mutate_deny(s):
            s.live["census_ctx"]["deny"]["codes"][0] = ZERO64

        for name, mutate in (
            ("route", mutate_route),
            ("image_code", mutate_image),
            ("quit_receipt", mutate_quit),
            ("deny_code", mutate_deny),
        ):
            with self.subTest(field=name):
                _, lock, s = self.make_custody()
                mutate(s)
                # Both layers reject the placeholder. Intake must catch it before
                # delegating to the census, even on replay of a rehashed record.
                self.assertIs(t17_census.clean(s.live["census_ctx"], s.live["census"]), False)
                with patch.object(t17_census, "clean", wraps=t17_census.clean) as checked:
                    self.assertIsNone(self.silent_admit(s.release, deepcopy(s), deepcopy(s.verified)))
                    self.assertIsNone(self.silent_reserve(s.release, s))
                    self.assertEqual(s.events, base.PHASES[:3])
                    self.assertEqual(s.written, [])
                    self.assertEqual(self.stages(lock), ["provision", "admit"])
                    self.assertIs(self.match_rehashed(s), False)
                checked.assert_not_called()

    def test_f4a_degenerate_prefix_sha256_refused_in_admit_and_matches(self):
        s0 = base.Sources()
        for label, bad in (
            ("uniform_hex", "f" * 64),
            ("empty_sha", r.sha(b"")),
            ("zero32_sha", r.sha(bytes(32))),
            ("release_digest", s0.release.digest),
            ("opening_digest", s0.doc["opening_sha256"]),
        ):
            with self.subTest(prefix=label):
                s = base.Sources()
                s.verified["prefix_sha256"] = bad
                s.live["enrollment"]["prefix_sha256"] = bad
                s.approval = (*s.approval[:-1], bad)
                self.assertIsNone(self.silent_admit(s.release, s, s.verified))
                self.assertEqual(s.events, [])
                self.assertIs(self.match_rehashed(s), False)

    def test_f4b_local_source_cannot_reuse_remote_row_digest(self):
        _, lock, s = self.make_custody()
        s.live["sources"]["stops"] = r.sha(s.refs["out"])
        self.assertIsNone(self.silent_admit(s.release, deepcopy(s), deepcopy(s.verified)))
        self.assertIsNone(self.silent_reserve(s.release, s))
        self.assertEqual(s.events, base.PHASES[:3])
        self.assertEqual(s.written, [])
        self.assertEqual(self.stages(lock), ["provision", "admit"])
        self.assertIs(self.match_rehashed(s), False)

    def test_f4c_matches_rejects_extra_attributes_on_reservation_or_admission(self):
        for target in ("reservation", "admission"):
            with self.subTest(target=target):
                s = base.Sources()
                raw = s.envelope()
                adm = q.Admission(s.doc["boot"], r.sha(raw), *s.live["at"], s.release.reserved_end_ns)
                held = q.Reservation(adm, 41, r.sha(b"held"))
                object.__setattr__(held if target == "reservation" else adm, "extra", True)
                self.assertIs(self.match_rehashed(s, held), False)

    def test_f4c_post_exit_mutation_of_held_reservation_blocks_return(self):
        _, lock, s = self.make_custody()
        real_open = q.open_tx
        captured = []
        spend = q.JournalTx.spend

        def remember(tx, kind, fields):
            state = spend(tx, kind, fields)
            if kind == "reserve":
                captured.append(state.held)
            return state

        @contextmanager
        def mutate_held_on_exit(*args, **kwargs):
            with real_open(*args, **kwargs) as tx:
                yield tx
            object.__setattr__(captured[0], "owner_pid", 99)

        with (patch.object(q, "open_tx", mutate_held_on_exit),
              patch.object(q.JournalTx, "spend", remember)):
            self.assertIsNone(self.silent_reserve(s.release, s))
        self.assertEqual(self.stages(lock), ["provision", "admit", "reserve"])


class StaticOnlyReaderBindings(_CustodyCase):
    """Negative tests for F2: refuse dynamic properties/descriptors without side effects."""

    def test_f2_property_reader_refused_without_execution_in_admit_and_reserve_once(self):
        for fault in (None, "approved"):
            with self.subTest(fault=fault):
                root, lock, s = self.make_custody()
                s.fault = fault
                accessed = []

                class PropDevice:
                    approved = s.approved
                    local = s.local
                    seal = s.seal

                    @property
                    def remote(self):
                        accessed.append("remote")
                        return s.remote

                device = PropDevice()
                # Pure admit() must refuse without executing the @property getter.
                self.assertIsNone(self.silent_admit(s.release, device, s.verified))
                self.assertEqual(accessed, [])
                self.assertEqual(s.events, [])
                # reserve_once() must refuse before open_tx/spend both with and without contention.
                with q.service(root):
                    self.assertIsNone(self.silent_reserve(s.release, device))
                self.assertIsNone(self.silent_reserve(s.release, device))
                self.assertEqual(accessed, [])
                self.assertEqual(s.events, [])
                self.assertEqual(self.stages(lock), ["provision"])

    def test_f2_callable_descriptor_refused_before_spend_without_executing_get(self):
        for returns_callable in (True, False):
            with self.subTest(returns_callable=returns_callable):
                _, lock, s = self.make_custody()
                hits = []

                class CallableDesc:
                    def __init__(self, fn):
                        self.fn = fn

                    def __call__(self, *args, **kwargs):
                        hits.append("call")
                        return self.fn(*args, **kwargs)

                    def __get__(self, inst, owner=None):
                        hits.append("get")
                        return self.fn if returns_callable else None

                class DescReader:
                    approved = s.approved
                    remote = CallableDesc(s.remote)
                    local = s.local
                    seal = s.seal

                reader = DescReader()
                self.assertIsNone(self.silent_admit(s.release, reader, s.verified))
                self.assertEqual(hits, [])
                self.assertEqual(s.events, [])
                self.assertIsNone(self.silent_reserve(s.release, reader))
                self.assertEqual(hits, [])
                self.assertEqual(s.events, [])
                self.assertEqual(self.stages(lock), ["provision"])

    def test_f2_noncallable_descriptor_and_getattr_proxy_refused_without_execution(self):
        _, lock, s = self.make_custody()
        hits = []

        class PlainDesc:
            def __get__(self, inst, owner=None):
                hits.append("desc")
                return s.remote

        class DescReader:
            approved = s.approved
            remote = PlainDesc()
            local = s.local
            seal = s.seal

        class GetattrProxy:
            def __getattr__(self, name):
                hits.append(f"getattr:{name}")
                return getattr(s, name)

        for label, reader in (("descriptor", DescReader()), ("getattr_proxy", GetattrProxy())):
            with self.subTest(kind=label):
                hits.clear()
                self.assertIsNone(self.silent_admit(s.release, reader, s.verified))
                self.assertEqual(hits, [])
                self.assertEqual(s.events, [])
                self.assertIsNone(self.silent_reserve(s.release, reader))
                self.assertEqual(hits, [])
                self.assertEqual(s.events, [])
                self.assertEqual(self.stages(lock), ["provision"])

    def test_f2_no_getattribute_call_on_reader_objects(self):
        # Case 1: Regular methods on a class with a spying __getattribute__ must never
        # have __getattribute__ invoked, including an indirect lookup of __class__ by isinstance.
        _, lock, s = self.make_custody()
        ga_hits = []

        class SpyGetattribute:
            def approved(self):
                return s.approved()

            def remote(self):
                return s.remote()

            def local(self):
                return s.local()

            def seal(self, raw):
                return s.seal(raw)

            def __getattribute__(self, name):
                ga_hits.append(name)
                return object.__getattribute__(self, name)

        spy = SpyGetattribute()
        self.silent_admit(s.release, spy, s.verified)
        self.assertEqual(ga_hits, [])
        s.events.clear()
        s.written.clear()
        self.silent_reserve(s.release, spy)
        self.assertEqual(ga_hits, [])

        # Case 2: Dynamic-only __getattribute__ reader (no static attributes) must be
        # refused before spend without calling __getattribute__.
        _, lock2, s2 = self.make_custody()
        dyn_hits = []

        class DynamicOnlyGetattribute:
            def __getattribute__(self, name):
                dyn_hits.append(name)
                if name in READERS:
                    return getattr(s2, name)
                return object.__getattribute__(self, name)

        dyn = DynamicOnlyGetattribute()
        self.assertIsNone(self.silent_admit(s2.release, dyn, s2.verified))
        self.assertEqual(dyn_hits, [])
        self.assertEqual(s2.events, [])
        self.assertIsNone(self.silent_reserve(s2.release, dyn))
        self.assertEqual(dyn_hits, [])
        self.assertEqual(s2.events, [])
        self.assertEqual(self.stages(lock2), ["provision"])

    def test_f2_shadowed_data_descriptor_and_wrapper_subclasses_refused(self):
        hits = []

        class SubStatic(staticmethod):
            def __get__(self, inst, owner=None):
                hits.append("sub_static")
                return super().__get__(inst, owner)

        class SubClass(classmethod):
            def __get__(self, inst, owner=None):
                hits.append("sub_class")
                return super().__get__(inst, owner)

        class CallableDesc:
            def __call__(self):
                hits.append("desc_call")
                return None

            def __get__(self, inst, owner=None):
                hits.append("desc_get")
                return None

        _, lock, s = self.make_custody()

        class ShadowedProperty:
            approved = s.approved
            local = s.local
            seal = s.seal

            @property
            def remote(self):
                hits.append("shadowed_prop")
                return s.remote

            @remote.setter
            def remote(self, _value):
                hits.append("shadowed_set")

        shadowed = ShadowedProperty()
        object.__getattribute__(shadowed, "__dict__")["remote"] = s.remote

        class SubStaticReader:
            approved = s.approved
            remote = SubStatic(s.remote)
            local = s.local
            seal = s.seal

        class SubClassReader:
            approved = s.approved
            local = s.local
            seal = s.seal

            @SubClass
            def remote(cls):
                return s.remote()

        class WrappedDescReader:
            approved = s.approved
            remote = staticmethod(CallableDesc())
            local = s.local
            seal = s.seal

        for label, reader in (
            ("data_descriptor_shadowing_dict", shadowed),
            ("staticmethod_subclass", SubStaticReader()),
            ("classmethod_subclass", SubClassReader()),
            ("staticmethod_wrapping_descriptor", WrappedDescReader()),
        ):
            with self.subTest(case=label):
                hits.clear()
                self.assertIsNone(self.silent_admit(s.release, reader, s.verified))
                self.assertEqual(hits, [])
                self.assertEqual(s.events, [])
                self.assertIsNone(self.silent_reserve(s.release, reader))
                self.assertEqual(hits, [])
                self.assertEqual(s.events, [])
                self.assertEqual(self.stages(lock), ["provision"])


class StaticInitialSlack(_CustodyCase):
    """Negative test for F3: zero initial slack refused statically before spend."""

    def test_f3_zero_initial_slack_grant_refused_before_spend_and_before_approved(self):
        doc = r.private()
        zero_slack = doc["allowed_t0"][1] - doc["setup_s"]
        doc["earliest_setup"] = zero_slack
        _, lock, s = self.make_custody(doc, verify_at=zero_slack)
        # Pure admit() must refuse statically without calling source.approved().
        self.assertIsNone(self.silent_admit(s.release, s, s.verified))
        self.assertEqual(s.events, [])
        # reserve_once() must refuse statically without spending admit or calling source.approved().
        self.assertIsNone(self.silent_reserve(s.release, s))
        self.assertEqual(s.events, [])
        self.assertEqual(self.stages(lock), ["provision"])


if __name__ == "__main__":
    unittest.main()
