"""T17 S0 release: every known earlier process identity must be gone. Synthetic only.

Negative acceptance proposals for close contract v2 step 7 (#1069 v2 R1). A known identity is a
PID with a birth, taken from stop, launch, transfer, setup and the confirmation record.

* A live PID equal to a known PID is an authentic later reuse only when its birth is strictly
  later than the known birth. Earlier or equal holds.
* A known PID whose birth is missing or untyped holds whenever that PID is live at all.
* A known PID that is absent from the final census changes nothing.
* HOLD means no opening, no resolve line and no service.

Real owner, real journal, unpatched replay and the split close. No host, process or clock access.
"""

import unittest

from scripts import quiet_interlock as q, t17_census, t17_close, t17_owner
from tests.contracts.physical_followups import test_t17_census as p
from tests.contracts.physical_followups import test_t17_close as close
from tests.contracts.physical_followups import test_t17_launch as l
from tests.contracts.physical_followups import test_t17_owner as o

PID = 73  # a disputed incarnation named by one record only
MISSING = object()
UNTYPED = (MISSING, None, True, "1", 1.5, 0)
RESOLVED = (*o.RESERVED, "evaluate", "dispatch", "recover", "resolve")


def put(record, key, value):
    if value is MISSING:
        record.pop(key, None)
    else:
        record[key] = value


def transfer(a, birth):
    a.closer.e["transfer"]["wrapper_pid"] = PID
    put(a.closer.e["transfer"], "wrapper_birth_us", birth)


def launch(a, birth):
    a.closer.e["launch_ctx"] = ctx = dict(a.closer.e["launch_ctx"], owner_pid=PID)
    put(ctx, "owner_birth_us", birth)


def preparation(a, birth):
    scope = a.data["preparation"]["scope"]
    scope["owner_pid"] = PID
    put(scope, "owner_birth_us", birth)


def final_scope(a, birth):
    a.final["scope"]["owner_pid"] = PID
    put(a.final["scope"], "owner_birth_us", birth)


def final_chain(a, birth):
    a.final["census_ctx"]["chain"][0] = [PID] if birth is MISSING else [PID, birth]


TRANSFER = dict(transfer=transfer, launch=launch)
CONFIRMED = dict(preparation=preparation, final_scope=final_scope, final_chain=final_chain)


class Base(unittest.TestCase):
    def attempt(self):
        a = o.Local(self)
        with o.Actor().on():
            self.assertEqual(t17_owner.dispatch_once(a.release, a.held, o.PRE, a,
                                                     retained=a.closer.retained), "ATTEMPTED")
        self.known = a.closer.s["scope"]["closer_birth_us"]
        return a

    def live(self, a, pid, birth):
        """One more approved base process in an otherwise clean final census."""
        policy, seen = a.closer.f["census_ctx"], a.closer.f["census"]
        p.add((policy, seen), pid, 1, p.image(p.BIN + "other"), "base")
        seen["details"][-1]["row"][1] = seen["table"][-1][1] = birth
        self.assertIs(t17_census.clean(policy, seen), True)

    def settle(self, a, expected):
        c = a.closer
        c.e["dispatch_evidence"] = a.proof()
        with o.Actor(close.CLOSER).on():
            self.assertEqual(close.close_pair(t17_close, a.release, a.held, c), expected)
        self.assertFalse(c.wrong)
        if expected != "HOLD":
            self.assertEqual((o.kinds(a), c.calls[-1]), (RESOLVED, "opening"))
            with o.Actor().on(), q.service(a.root) as permit:
                self.assertTrue(permit.valid())
            return
        # The recovery stays recorded. Nothing is disclosed, spent or released.
        self.assertEqual(o.kinds(a), RESOLVED[:-1])
        self.assertNotIn("opening", c.calls)
        self.assertFalse(c.seals)
        with o.Actor().on(), self.assertRaises(q.Occupied):
            with q.service(a.root):
                self.fail("service after a held release")


class Controls(Base):
    """Preserved behavior. These pass before and after the proposed rule."""

    def test_absent_or_later_reuse_of_a_disputed_identity_stays_quarantined_release(self):
        for name, plant in {**TRANSFER, **CONFIRMED}.items():
            for seen in ("absent", "later"):
                with self.subTest(source=name, seen=seen):
                    a = self.attempt()
                    plant(a, self.known)
                    if seen == "later":
                        self.live(a, PID, self.known + 1)
                    self.settle(a, "RECOVERED")

    def test_unknown_birth_of_an_absent_pid_changes_nothing(self):
        for name, plant in {**TRANSFER, **CONFIRMED}.items():
            with self.subTest(source=name):
                a = self.attempt()
                plant(a, None)
                self.settle(a, "RECOVERED")

    def test_equal_birth_in_transfer_or_launch_already_holds(self):
        for name, plant in TRANSFER.items():
            with self.subTest(source=name):
                a = self.attempt()
                plant(a, self.known)
                self.live(a, PID, self.known)
                self.settle(a, "HOLD")

    def test_clean_close_survives_unrelated_and_later_wrapper_reuse(self):
        for pid, later in ((PID, 0), (l.WRAPPER, 1)):
            with self.subTest(pid=pid):
                a = self.attempt()
                birth = a.closer.s["wrapper"]["birth_us"] + later if later else self.known
                self.live(a, pid, birth)
                self.settle(a, "CLEAN")

    def test_uninspectable_evidence_still_yields_its_typed_identities(self):
        # A placeholder elsewhere defeats the plain projection, not the identity collection.
        a = self.attempt()
        transfer(a, self.known)
        a.closer.e["archive_sha256"] = "0" * 64
        self.live(a, PID, self.known)
        self.settle(a, "HOLD")

    def test_ineligible_stop_reads_no_operational_evidence(self):
        # The installation's finish owns the complete history on this path (contract step 7).
        a = self.attempt()
        a.closer.s["runner_exit"] = 1
        a.closer.rebind_stop()
        transfer(a, self.known)
        self.live(a, PID, self.known)
        self.settle(a, "RECOVERED")
        self.assertNotIn("evidence", a.closer.calls)
        self.assertEqual(a.closer.candidates[-1]["status"], "RECOVERED")


class Union(Base):
    """Proposed refusals. Each releases the interlock at 774685569."""

    def test_setup_and_confirmation_records_name_known_identities(self):
        for name, plant in CONFIRMED.items():
            with self.subTest(source=name):
                a = self.attempt()
                plant(a, self.known)
                self.live(a, PID, self.known)
                self.settle(a, "HOLD")

    def test_uninspectable_evidence_keeps_the_confirmation_identities(self):
        a = self.attempt()
        final_scope(a, self.known)
        a.closer.e["archive_sha256"] = "0" * 64
        self.live(a, PID, self.known)
        self.settle(a, "HOLD")

    def test_missing_or_untyped_birth_of_a_live_pid(self):
        for name, plant in {**TRANSFER, **CONFIRMED}.items():
            for birth in UNTYPED:
                with self.subTest(source=name, birth="missing" if birth is MISSING else repr(birth)):
                    a = self.attempt()
                    plant(a, birth)
                    self.live(a, PID, self.known)
                    self.settle(a, "HOLD")

    def test_live_birth_before_the_known_birth_is_not_reuse(self):
        for name, plant in {**TRANSFER, **CONFIRMED}.items():
            with self.subTest(source=name):
                a = self.attempt()
                plant(a, self.known)
                self.live(a, PID, self.known - 1)
                self.settle(a, "HOLD")
        # The same rule for the wrapper every record agrees on, on an otherwise clean close.
        a = self.attempt()
        self.live(a, l.WRAPPER, a.closer.s["wrapper"]["birth_us"] - 1)
        self.settle(a, "HOLD")


if __name__ == "__main__":
    unittest.main()
