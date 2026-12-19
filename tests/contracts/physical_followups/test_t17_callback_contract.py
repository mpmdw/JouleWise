"""Synthetic callback-binding and detached-recovery acceptance tests (PR #1069 v2).

Covers three narrow contract invariants without touching production files:
- F3: recover_once binds required callbacks before spending recover, including descriptors.
- F2: resolve binds always-required callbacks up front, requires evidence/read only on
  eligible clean-candidate paths, and never converts a missing/descriptor fault into RECOVERED.
- F5: standalone t17_owner.dispatched validates payloads["recover"] on a detached JournalState.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import unittest
from unittest.mock import patch

from scripts import quiet_interlock as q, t17_close, t17_owner, t17_terminal
from tests.contracts.physical_followups import (
    test_t17_close as t,
    test_t17_owner as to,
)


_RECOVER_ROLES = ("stop", "recover")
_RESOLVE_BASE_ROLES = ("stop", "recorded_recovery", "finish", "opening")
_RESOLVE_ELIGIBLE_ROLES = ("evidence", "read")
_ALL_RESOLVE_ROLES = (*_RESOLVE_BASE_ROLES, *_RESOLVE_ELIGIBLE_ROLES)


def _raising_descriptor(exc_type=OSError):
    @property
    def _prop(_self):
        raise exc_type(t.f.SENTINEL)

    return _prop


def _value_descriptor(value):
    @property
    def _prop(_self):
        return value

    return _prop


def _wrap(install, roles, *, omit=(), replace=None, descriptors=None):
    """Build a minimal synthetic adapter exposing only the chosen roles."""
    replace = replace or {}
    descriptors = descriptors or {}
    attrs = {}
    for name in roles:
        if name in omit:
            continue
        if name in descriptors:
            attrs[name] = descriptors[name]
        elif name in replace:
            attrs[name] = replace[name]
        else:
            attrs[name] = getattr(install, name)
    cls = type("SyntheticInstall", (), attrs)
    return cls()


def _recorded(a, pid=t.CLOSER):
    """Publish a valid recover spend on a synthetic store for resolve-only cases."""
    for scope in (a.s["scope"], a.r["scope"]):
        scope["closer_pid"] = pid
    if a.s["storage_mode"] == "untouched":
        a.r["terminal_sha256"] = t.h(a.s)
    else:
        a.rebind_stop()
    with patch.object(q.os, "getpid", return_value=pid), t.journal(a) as tx:
        tx.spend("recover", dict(verifier_pid=pid, terminal_sha256=t.h(a.s), stop_kind=a.s["kind"]))
    a.recorded = deepcopy(a.r)
    return a


class RecoverCallbackContract(unittest.TestCase):
    """F3: recover_once must bind stop/recover before spending the one-use recover stage."""

    def _run_recover(self, a, adapter, pid=t.CLOSER):
        out = io.StringIO()
        with (patch.object(q.os, "getpid", return_value=pid),
              patch.object(q.os, "geteuid", return_value=t.p.UID),
              redirect_stdout(out), redirect_stderr(out)):
            result = t17_close.recover_once(a.release, a.held, adapter, retained=a.retained)
        self.assertEqual((type(result), out.getvalue(), a.wrong), (str, "", []))
        return result

    def test_missing_noncallable_or_descriptor_fault_never_spends_recover(self):
        variants = (
            ("missing", lambda r: dict(omit=(r,))),
            ("none", lambda r: dict(replace={r: None})),
            ("string", lambda r: dict(replace={r: r})),
            ("descriptor_error", lambda r: dict(descriptors={r: _raising_descriptor(OSError)})),
            ("descriptor_noncallable", lambda r: dict(descriptors={r: _value_descriptor(123)})),
        )
        for role in _RECOVER_ROLES:
            for label, spec in variants:
                with self.subTest(role=role, variant=label):
                    a = t.attempted(self)
                    adapter = _wrap(a, _RECOVER_ROLES, **spec(role))
                    self.assertEqual(self._run_recover(a, adapter), "HOLD")
                    self.assertEqual(a.calls, [])
                    self.assertFalse((a.root / "quiet-recover.commit").exists())
                    with t.journal(a) as tx:
                        self.assertEqual(tx.state.stage, "dispatch")
                    # Because recover was not burned, a valid recovery can still succeed.
                    self.assertEqual(self._run_recover(a, a), "RECOVERY_RECORDED")
                    self.assertEqual(a.calls, ["stop", "recover"])

    def test_recover_descriptor_is_bound_once_before_stop(self):
        a = t.attempted(self)
        reads = []

        @property
        def once_recover(_self):
            reads.append(list(a.calls))
            if len(reads) > 1:
                raise AssertionError("re-read recover descriptor")
            return a.recover

        adapter = _wrap(a, _RECOVER_ROLES, descriptors={"recover": once_recover})
        self.assertEqual(self._run_recover(a, adapter), "RECOVERY_RECORDED")
        self.assertEqual(reads, [[]])
        self.assertEqual(a.calls, ["stop", "recover"])

    def test_positive_control_runtime_callback_failure_vs_binding(self):
        # Legitimate runtime failure in stop occurs before spend and leaves dispatch intact.
        a = t.attempted(self)
        a.fault = "stop"
        self.assertEqual(self._run_recover(a, a), "HOLD")
        self.assertEqual(a.calls, ["stop"])
        with t.journal(a) as tx:
            self.assertEqual(tx.state.stage, "dispatch")

        # Legitimate runtime failure inside a bound recover occurs after spend and consumes it.
        b = t.attempted(self)
        b.fault = "recover"
        self.assertEqual(self._run_recover(b, b), "HOLD")
        self.assertEqual(b.calls, ["stop", "recover"])
        with t.journal(b) as tx:
            self.assertEqual(tx.state.stage, "recover")
        b.fault = None
        self.assertEqual(self._run_recover(b, b), "HOLD")


class ResolveCallbackContract(unittest.TestCase):
    """F2: resolve enforces required bindings without silently releasing on interface faults."""

    def _run_resolve(self, a, adapter, pid=t.CLOSER):
        out = io.StringIO()
        with (patch.object(q.os, "getpid", return_value=pid),
              patch.object(q.os, "geteuid", return_value=t.p.UID),
              patch.object(t17_owner, "dispatched", a.dispatched),
              redirect_stdout(out), redirect_stderr(out)):
            result = t17_close.resolve(a.release, a.held, adapter, retained=a.retained)
        self.assertEqual((type(result), out.getvalue(), a.wrong), (str, "", []))
        return result

    def test_eligible_missing_noncallable_or_descriptor_operational_role_holds(self):
        variants = (
            ("missing", lambda r: dict(omit=(r,))),
            ("none", lambda r: dict(replace={r: None})),
            ("descriptor_error", lambda r: dict(descriptors={r: _raising_descriptor(OSError)})),
            ("descriptor_noncallable", lambda r: dict(descriptors={r: _value_descriptor("read")})),
        )
        for role in _RESOLVE_ELIGIBLE_ROLES:
            for label, spec in variants:
                with self.subTest(role=role, variant=label):
                    a = _recorded(t.attempted(self))
                    adapter = _wrap(a, _ALL_RESOLVE_ROLES, **spec(role))
                    self.assertEqual(self._run_resolve(a, adapter), "HOLD")
                    self.assertNotIn("evidence", a.calls)
                    self.assertNotIn("finish", a.calls)
                    self.assertNotIn("opening", a.calls)
                    with t.journal(a) as tx:
                        self.assertEqual(tx.state.stage, "recover")
                        self.assertFalse(tx.state.resolved)
                    with self.assertRaises(q.Occupied):
                        with q.service(a.root):
                            self.fail("broken operational interface released service")

    def test_base_roles_bound_before_first_callback(self):
        variants = (
            ("missing", lambda r: dict(omit=(r,))),
            ("none", lambda r: dict(replace={r: None})),
            ("descriptor_error", lambda r: dict(descriptors={r: _raising_descriptor(RuntimeError)})),
        )
        for role in _RESOLVE_BASE_ROLES:
            for label, spec in variants:
                with self.subTest(role=role, variant=label):
                    a = _recorded(t.attempted(self, stage="reserve", refused=True, untouched=True))
                    adapter = _wrap(a, _RESOLVE_BASE_ROLES, **spec(role))
                    self.assertEqual(self._run_resolve(a, adapter), "HOLD")
                    self.assertEqual(a.calls, [])
                    with t.journal(a) as tx:
                        self.assertEqual(tx.state.stage, "recover")

    def test_positive_control_ineligible_paths_never_require_operational_callbacks(self):
        def build_case(kind):
            if kind == "undispatched_reserve":
                return _recorded(t.attempted(self, stage="reserve", refused=True, untouched=True))
            if kind == "dispatched_undispatched":
                return _recorded(t.attempted(self, stage="dispatch", refused=True, untouched=False))
            if kind == "dispatched_failed_exit":
                a = t.attempted(self)
                a.s["owner_exit"] = 1
                return _recorded(a)
            a = t.attempted(self)
            a.r["at"] = [a.f["at"][0] + t.NS, a.f["at"][1] + t.NS]
            a.f["at"] = [a.r["at"][0] + 10 * t.NS, a.r["at"][1] + 10 * t.NS]
            a.f["census_ctx"]["bounds_ns"] = [a.r["at"][1] + t.NS, a.f["at"][1]]
            a.f["census"]["span_ns"] = [a.r["at"][1] + 2 * t.NS, a.f["at"][1] - t.NS]
            return _recorded(a)

        for kind in ("undispatched_reserve", "dispatched_undispatched",
                     "dispatched_failed_exit", "dispatched_late_recovery"):
            for style in ("omitted", "poisoned_descriptor"):
                with self.subTest(kind=kind, style=style):
                    a = build_case(kind)
                    if style == "omitted":
                        adapter = _wrap(a, _RESOLVE_BASE_ROLES)
                    else:
                        poison = {r: _raising_descriptor(AssertionError) for r in _RESOLVE_ELIGIBLE_ROLES}
                        adapter = _wrap(a, _ALL_RESOLVE_ROLES, descriptors=poison)
                    self.assertEqual(self._run_resolve(a, adapter), "RECOVERED")
                    self.assertEqual(a.calls, ["stop", "recorded_recovery", "finish", "opening"])

    def test_positive_control_operational_defect_vs_runtime_callback_failure(self):
        # Legitimate operational data defect downgrades cleanly to RECOVERED.
        a = _recorded(t.attempted(self))
        a.intent = False
        self.assertEqual(self._run_resolve(a, a), "RECOVERED")
        self.assertEqual(a.calls, ["stop", "recorded_recovery", "evidence", "dispatch", "finish", "opening"])

        # Legitimate runtime exception inside a bound operational callback revokes and holds.
        for role in _RESOLVE_ELIGIBLE_ROLES:
            with self.subTest(runtime_fault=role):
                b = _recorded(t.attempted(self))
                b.fault = role
                self.assertEqual(self._run_resolve(b, b), "HOLD")
                self.assertNotIn("finish", b.calls)
                self.assertNotIn("opening", b.calls)
                with t.journal(b) as tx:
                    self.assertEqual(tx.state.stage, "recover")

        # Complete valid adapter on eligible path resolves CLEAN.
        c = _recorded(t.attempted(self))
        self.assertEqual(self._run_resolve(c, c), "CLEAN")


class DetachedRecoverPayloadContract(unittest.TestCase):
    """F5: standalone t17_owner.dispatched validates payloads['recover'] on detached states."""

    def _dispatched_fixture(self):
        local = to.Local(self)
        with to.Actor().on():
            self.assertEqual(t17_owner.dispatch_once(local.release, local.held, to.PRE, local,
                                                     retained=local.closer.retained), "ATTEMPTED")
        state = to.journal(local)
        return local, state

    @staticmethod
    def _detached_recover(state, recover_fields):
        line = q._line("recover", state.raw, recover_fields)
        payloads = state.payloads
        payloads["recover"] = recover_fields
        digests = dict(state.digests)
        digests["recover"] = t17_terminal._sha(line)
        return q.JournalState(
            raw=state.raw + line,
            stages=(*state.stages, "recover"),
            stage="recover",
            digests=digests,
            _payloads=payloads,
            release=state.release,
            commitment=state.commitment,
            held=state.held,
            resolved=False,
        )

    def test_detached_state_rejects_invalid_recover_payload(self):
        local, state = self._dispatched_fixture()
        valid = dict(verifier_pid=t.CLOSER, terminal_sha256=t.OTHER, stop_kind="terminal")
        cases = (
            ("owner_as_verifier", dict(valid, verifier_pid=local.held.owner_pid)),
            ("pid_bool", dict(valid, verifier_pid=True)),
            ("pid_init", dict(valid, verifier_pid=1)),
            ("zero_terminal_digest", dict(valid, terminal_sha256="0" * 64)),
            ("invalid_stop_kind", dict(valid, stop_kind="bogus")),
            ("surplus_key", dict(valid, extra=1)),
            ("missing_key", {k: v for k, v in valid.items() if k != "stop_kind"}),
        )
        for label, bad_fields in cases:
            with self.subTest(case=label):
                detached = self._detached_recover(state, bad_fields)
                self.assertIs(
                    t17_owner.dispatched(
                        local.release, local.held, local.data["ctx"],
                        local.final["at"], local.proof(), state=detached,
                    ),
                    False,
                )

    def test_positive_control_detached_state_accepts_valid_dispatch_and_recover(self):
        local, state = self._dispatched_fixture()
        self.assertIs(
            t17_owner.dispatched(
                local.release, local.held, local.data["ctx"],
                local.final["at"], local.proof(), state=state,
            ),
            True,
        )
        for kind in ("terminal", "undispatched"):
            with self.subTest(stop_kind=kind):
                detached = self._detached_recover(
                    state, dict(verifier_pid=t.CLOSER, terminal_sha256=t.OTHER, stop_kind=kind),
                )
                self.assertIs(
                    t17_owner.dispatched(
                        local.release, local.held, local.data["ctx"],
                        local.final["at"], local.proof(), state=detached,
                    ),
                    True,
                )


if __name__ == "__main__":
    unittest.main()
