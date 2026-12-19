"""Session discipline for the five-history byte account. Synthetic receipts only.

One governed session at a time (calibration_ledger.md, derivation sessions and
claim consumers; calibration_ledger_append.md, terminal status and pin advance).
A history that interleaves standalone business or a second session inside a
live session is refused whatever its pin and however the sessions later end.
An exact pin never describes a history with a session still open. Legitimate
control receipts do not change either rule. Standalone policy outside sessions
and the stricter blank-build refusal stay as they are.
"""

from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from joulewise import calibration_ledger as ledger
from joulewise.followup_archive import verify_references
from tests.contracts.physical_followups import test_followup_archive as arc
from tests.contracts.physical_followups import test_followup_lineage as fx


SRC = 3            # the fixture's open-bracket source; every scenario rebuilds its tail
OLD = "packed/root/open-pre/"
SLOTS = {"bracket": ("pre", "post"), "derivation": ("d01", "d02")}


def session(rows, label, kind="bracket", end="finalized"):
    """Append one governed session. Slot 1 is always finalized, slot 2 follows end."""
    with patch.object(fx, "hashes", side_effect=lambda tag: arc.table(label + "-" + tag)):
        template = fx.night(kind=kind, end=end)
    out = list(rows)
    for row in template:
        row = json.loads(arc.wire(row).replace(b"private-", ("private-" + label + "-").encode()))
        for slot, role in row.get("slots", {}).items():
            role["custody_locator"] = "vault/" + label + "-" + slot
        if "custody_locator" in row:
            row["custody_locator"] = "vault/" + label + "-" + row["slot"]
        out = fx.append_operation(out, row)
    return out


def abort(rows, opening, kind="bracket", reason="window_exhausted"):
    """Governed abort of the session opened by this receipt, slot 2 never reached."""
    first, second = SLOTS[kind]
    row = ledger._new_bracket_session_record(
        sequence=len(rows) + 1, predecessor_digest=fx.head(rows),
        event=ledger.BRACKET_SESSION_ABORT_EVENT,
        session_identity={key: opening[key] for key in ledger._SESSION_IDENTITY_KEYS},
        fields=dict(finalized_slots=[first], unused_slots=[second], reason=reason),
    )
    return fx.append_operation(rows, row)


def standalone(rows, label, tag, **fields):
    """Governed standalone reservation and finalization."""
    out = list(rows)
    for row in arc.capture([], label, tag, **fields):
        out = fx.append_operation(out, row)
    return out


def quarantine(rows):
    """Authenticated quarantine of a torn tail. Returns physical bytes and receipts."""
    before = fx.encode(rows)
    residue = b"private-torn"
    bridge = ledger._new_abandonment_receipt(
        receipts=rows, residue_start_offset=len(before), residue=residue,
        receipt_offset=len(before) + len(residue) + 1, reason_code="private-code",
        active_intent=None, actor_type="operator", actor_identity="private-operator",
        attestation_reason="private-reason",
    )
    return before + residue + b"\n" + fx.encode([bridge]), [*rows, bridge]


def filled(at, final, folder, tag, slot=None, claim=None):
    return dict(at=at, final=final, folder=folder, tag=tag, slot=slot, claim=claim)


def empty(at, slot=None, claim=None):
    return dict(at=at, slot=slot, claim=claim, final=None, links={})


class SessionDiscipline(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.base = arc.Packet()
        cls.seed = cls.base.rows[SRC][:402]

    def install(self, rows, tail, *, pin, raw=None):
        """Replace source SRC by this history, its exact references and its members."""
        p = deepcopy(self.base)
        p.rows[SRC] = rows
        raw = fx.encode(rows) if raw is None else raw
        committed = fx.pin(rows) if pin == "exact" else p.seed[1]
        p.replace_export(SRC, (raw, committed, committed))
        end = p.streams[p.packed].pop()
        p.streams[p.packed] = [e for e in p.streams[p.packed] if not e[1].startswith(OLD)]
        entries = []
        for item in tail:
            if "folder" in item:
                item = p.attempt(item["at"], item["final"], item["folder"], item["tag"],
                                 p.packed, item["slot"], item["claim"])
            entries.append(item)
        p.streams[p.packed].append(end)
        p.docs[SRC]["attempts"] = p.docs[SRC]["attempts"][:201] + entries
        return p

    def account(self, p):
        return verify_references(**p.inputs())

    def refused(self, p, code="archive_ledger"):
        touched = []

        def watched(events):
            for item in events:
                touched.append(True)
                yield item

        with self.assertRaises(ValueError) as caught:
            verify_references(**p.inputs(streams={k: watched(v) for k, v in p.streams.items()}))
        self.assertEqual(caught.exception.args, (code,))
        self.assertFalse(touched, "a stream was opened before the history was refused")

    def flags(self, account):
        return {(e.at, e.slot, e.flag) for e in account.register if e.source == SRC}

    # Receipt coordinates below: every governed append is an intent followed by its target,
    # so a session opened on the 402 seed has its open at 404, first claim at 406 and
    # first final at 408.

    def open_tail(self, kind="bracket"):
        first, second = SLOTS[kind]
        rows = session(self.seed, "open", kind, "open")
        tail = [filled(404, 408, "open-" + first, "open-first", 1, 406), empty(404, 2)]
        return rows, tail

    # --- negatives ---

    def test_standalone_business_inside_a_live_session_is_refused_for_either_pin(self):
        rows, tail = self.open_tail()
        for final in (True, False):
            more = standalone(rows, "extra", "extra")
            extra = filled(410, 412, "extra", "extra")
            if not final:
                more, extra = more[:-2], empty(410)
            for pin in ("exact", "seed"):
                with self.subTest(final=final, pin=pin):
                    self.refused(self.install(more, [*tail, extra], pin=pin))

    def test_interleaved_standalone_is_refused_even_after_the_session_later_closes(self):
        rows, tail = self.open_tail()
        rows = standalone(rows, "extra", "extra")
        rows = abort(rows, rows[403])
        self.assertEqual(rows[-1]["event"], ledger.BRACKET_SESSION_ABORT_EVENT)
        for pin in ("exact", "seed"):
            with self.subTest(pin=pin):
                self.refused(self.install(rows, [*tail, filled(410, 412, "extra", "extra")], pin=pin))

    def test_overlapping_sessions_are_refused_even_when_both_later_abort(self):
        for outer, inner in (("bracket", "derivation"), ("derivation", "bracket"),
                             ("bracket", "bracket"), ("derivation", "derivation")):
            rows, tail = self.open_tail(outer)
            rows = session(rows, "inner", inner, "aborted")
            rows = abort(rows, rows[403], outer)
            tail = [*tail, filled(410, 414, "inner-" + SLOTS[inner][0], "inner-first", 1, 412),
                    empty(410, 2)]
            for pin in ("exact", "seed"):
                with self.subTest(outer=outer, inner=inner, pin=pin):
                    self.refused(self.install(rows, tail, pin=pin))

    def test_exact_pin_is_refused_while_a_session_is_open_even_on_a_control_receipt(self):
        rows, tail = self.open_tail()
        raw, rows = quarantine(rows)
        self.assertEqual(ledger._scan_physical_ledger(raw).reasons, set())
        self.refused(self.install(rows, tail, pin="exact", raw=raw))

    # --- positives ---

    def test_open_session_with_trailing_control_and_seed_pin_is_still_reported_open(self):
        rows, tail = self.open_tail()
        raw, rows = quarantine(rows)
        result = self.account(self.install(rows, tail, pin="seed", raw=raw))
        source = result.sources[SRC]
        self.assertEqual((source.head, source.committed, source.pin_relation, source.open,
                          source.unresolved), (409, 402, "physical_ahead", (404,), 1))
        self.assertEqual(result.authority, "unresolved")
        self.assertLessEqual({(None, None, "pin_physical_ahead"), (404, 1, "session_open"),
                              (404, 2, "open_reserved")}, self.flags(result))

    def test_trailing_control_after_a_terminal_close_can_carry_the_exact_pin(self):
        for end in ("finalized", "aborted"):
            with self.subTest(end=end):
                rows = session(self.seed, "open", "bracket", end)
                tail = [filled(404, 408, "open-pre", "open-first", 1, 406),
                        filled(404, 412, "open-post", "open-b", 2, 410) if end == "finalized"
                        else empty(404, 2)]
                terminal = len(rows)
                raw, rows = quarantine(rows)
                source = self.account(self.install(rows, tail, pin="exact", raw=raw)).sources[SRC]
                self.assertEqual((source.head, source.committed, source.pin_relation, source.open),
                                 (terminal + 1, terminal + 1, "exact", ()))

    def test_two_serial_sessions_with_a_terminal_exact_pin_are_accepted(self):
        rows = session(self.seed, "open", "bracket", "finalized")
        rows = session(rows, "second", "derivation", "finalized")
        tail = [filled(404, 408, "open-pre", "open-first", 1, 406),
                filled(404, 412, "open-post", "open-b", 2, 410),
                filled(414, 418, "second-d01", "second-first", 1, 416),
                filled(414, 422, "second-d02", "second-b", 2, 420)]
        result = self.account(self.install(rows, tail, pin="exact"))
        source = result.sources[SRC]
        self.assertEqual((source.head, source.committed, source.pin_relation, source.open,
                          source.unresolved, source.finals), (422, 422, "exact", (), 0, 205))
        self.assertFalse(self.flags(result))

    def test_standalone_business_after_a_closed_session_keeps_its_existing_pin_policy(self):
        rows = session(self.seed, "open", "bracket", "aborted")
        rows = standalone(rows, "extra", "extra")
        tail = [filled(404, 408, "open-pre", "open-first", 1, 406), empty(404, 2),
                filled(412, 414, "extra", "extra")]
        source = self.account(self.install(rows, tail, pin="exact")).sources[SRC]
        self.assertEqual((source.head, source.pin_relation, source.open, source.unused),
                         (414, "exact", (), 1))

    # --- existing stricter policy, kept ---

    def test_blank_build_identity_is_refused_not_downgraded_to_a_warning(self):
        # The ledger scan itself rejects an empty build. A whitespace-only build is
        # admitted there, so this refusal is the archive check's own stricter policy.
        for field in ("identity_epoch", "t1_bindings"):
            for build in (" ", " \t"):
                with self.subTest(place="standalone", field=field, build=build):
                    changed = {**(fx.EPOCH if field == "identity_epoch" else fx.T1), "os_build": build}
                    key = "epoch" if field == "identity_epoch" else "binding"
                    p = deepcopy(self.base)
                    p.rows[0] = arc.capture(p.rows[0][:402], "left", "copy", **{key: changed})
                    self.assertEqual(ledger._scan_physical_ledger(fx.encode(p.rows[0])).reasons, set())
                    p.replace_export(0)
                    self.refused(p)
                with self.subTest(place="unfilled slot", field=field, build=build):
                    p = deepcopy(self.base)
                    rows = p.rows[SRC][:402]
                    for target in p.rows[SRC][403::2]:
                        if target["event"] == ledger.BRACKET_SESSION_OPEN_EVENT:
                            target["slots"]["post"][field]["os_build"] = build
                        rows = fx.append_operation(rows, target)
                    p.rows[SRC] = rows
                    self.assertEqual(ledger._scan_physical_ledger(fx.encode(rows)).reasons, set())
                    p.replace_export(SRC, (fx.encode(rows), p.seed[1], p.seed[2]))
                    self.refused(p)


if __name__ == "__main__":
    unittest.main()
