"""Synthetic pin and selector gates at the issuer's first legacy evidence access."""

from contextlib import ExitStack, redirect_stdout
import hashlib
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise import battery_float, calibration_ledger as ledger
from scripts import issue_calibration_acceptance_generation as issuer


ROOT = Path("/synthetic")
EPOCH = dict(issuer.REVISION_FIVE_EPOCH)
SAMPLER = "e" * 64
T1 = dict(EPOCH, powermetrics_sha256=SAMPLER, mlx_version="0.31.2",
          anchor_method_version=issuer.CLOCK_METHOD_V3, protocol_sha256="b" * 64)
SAMPLER_LINE = f"The /usr/bin/powermetrics sha256 in force is {SAMPLER};"
EPOCH_LINE = "Epoch. {os_build: 25G83, hardware_model: synthetic}"
R5 = (
    f"{EPOCH_LINE}\n"
    f"{SAMPLER_LINE}\n"
    "# Revision 5 (synthetic)\n"
    f"template at commit {'d' * 40}\ntemplate digests {'1' * 64} and {'2' * 64}\n"
)
R6 = R5 + "# Revision 6 (sealed synthetic)\n"
WRONG_BUILD = R5.replace("25G83", "25G72")
WRONG_SAMPLER = R5.replace(SAMPLER, "f" * 64)
BAD_PINS = {
    "restricted": R5.replace("25G83", "25G429"),
    "sentence": R5.replace(EPOCH_LINE, "The target is os_build: 25G429."),
    "restricted with suffix": R5.replace("25G83", "25g429-x"),
    "restricted with prefix": R5.replace("25G83", "old.25G429"),
    "glued Unicode letter": R5.replace("25G83", "25G83\uff27"),
    "truncated build": R5.replace("25G83,", "25G83/other,"),
    "other key only": R5.replace("os_build:", "predecessor_os_build:"),
    "two plain targets": R5 + "os_build: 25G72\n",
    "quoted conflict": R5 + 'os_build: "25G429"\n',
    "quoted other build": R5 + 'os_build: "25G72"\n',
    "markup conflict": R5 + "os_build: `25G429`\n",
    "historical markup conflict": R5 + "The six fields include `os_build` = `25G72`.\n",
    "incomplete build": R5 + "os_build:\n",
    "glued sampler path": R5.replace("/usr/bin/", "/other/usr/bin/"),
    "extra hex": R5.replace(SAMPLER, SAMPLER + "0"),
    "attached suffix": R5.replace(SAMPLER, SAMPLER + "z"),
    "extra malformed sampler": R5 + SAMPLER_LINE.replace(SAMPLER, SAMPLER[:-1]),
    "ambiguous sampler": R5 + SAMPLER_LINE.replace(SAMPLER, "f" * 64),
}


class ProsePins(unittest.TestCase):
    def test_historical_forms_and_agreeing_repeats(self):
        for build, text in (
            ("25G83", R5 + "The six fields include `os_build` = `25G83`.\n"),
            ("25G83", R5 + f"os_build: 25G83\n{SAMPLER_LINE}"),
            ("25G72", WRONG_BUILD),
            ("synthetic-epoch_2.1", f"os_build: synthetic-epoch_2.1\n{SAMPLER_LINE[:-1]}"),
        ):
            with self.subTest(build=build, text=text[:40]):
                self.assertEqual(issuer.legacy_registration_target(text), (build, SAMPLER))

    def test_predecessor_identifier_is_not_a_second_target(self):
        text = R5 + "predecessor_os_build: 25F84\n"
        self.assertEqual(issuer.legacy_registration_target(text), ("25G83", SAMPLER))

    def test_no_partial_match_or_ignored_conflict(self):
        for name, text in BAD_PINS.items():
            with self.subTest(case=name), self.assertRaises(issuer.PrepareRefusal):
                issuer.legacy_registration_target(text)


class _FirstAccess(AssertionError):
    """Stop before the first replay, access to the bound, or primary read."""


class _NonSequence:
    def __iter__(self):
        raise AssertionError("iterated an invalid selector before checking its shape")


class _Row(SimpleNamespace):
    @property
    def exact_bound_lexeme_s(self):
        raise _FirstAccess("bound")


def _history(*, last_t1=None):
    """Two terminal windows. Each character in 'AB' is a synthetic session id."""
    receipts, observations, sessions = [], [], {}
    for sid in ("A", "B"):
        slots = tuple(f"d{i:02d}" for i in range(1, 13))
        reserved, finalized = {}, {}
        start = len(receipts) + 1
        receipts.append(dict(event=ledger.BRACKET_SESSION_OPEN_EVENT, session_id=sid,
                             sequence=start, slots=reserved, declared_slots=list(slots)))
        for slot in slots:
            tail = (sid, slot) == ("B", "d12")
            t1 = dict(T1, **(last_t1 or {})) if tail else dict(T1)
            identity = dict(identity_epoch=EPOCH, t1_bindings=t1, attempt_id=f"{sid}-{slot}")
            reserved[slot] = identity
            seq = len(receipts) + 1
            receipts.append(dict(event=ledger.BRACKET_SESSION_FINALIZATION_EVENT,
                                 session_id=sid, slot=slot, sequence=seq, **identity))
            row = _Row(bracket_session_id=sid, bracket_slot=slot, sequence=seq,
                       classification_disposition="valid", content_id=f"{seq:064x}", **identity)
            observations.append(row)
            finalized[slot] = row
        sessions[sid] = SimpleNamespace(
            session_id=sid, session_kind=ledger.SESSION_KIND_DERIVATION, state="finalized",
            capability_sequence=start, declared_slots=slots, finalized_slots=finalized)
    return SimpleNamespace(
        refusal_reasons=(), receipts=tuple(receipts), observations=tuple(observations),
        bracket_sessions=tuple(sessions.values()), bracket_session_by_id=sessions)


def _declaration():
    # Only declaration decoding is stubbed. The real target and session checks run.
    return {
        "identity_epoch": EPOCH,
        "pins": {"ledger_head_pin_at_first_window": {"sequence": 0, "digest": "0" * 64}},
        "sessions": {"session_id_pattern": "[AB]", "declared_slots_per_session": 12},
    }


def _predecessor():
    return {
        "acceptance_id": "d079_calibration_acceptance_v2_n17_r7",
        "decimal_derivation": {
            "ratified_operatives": {"preflight_level_screen_s": "0.009"},
            "source_statistics": {"maximum_s": str(issuer.R6_MAXIMUM_PLUS_RANGE_S), "range_s": "0"},
        },
    }


class ExplicitTarget(unittest.TestCase):
    def invoke(self, entry, text=R5, *, selected=("A", "B"), confounded=(), last_t1=None,
               first=None, check_exit=issuer.DRY_RUN_INADMISSIBLE_EXIT):
        raw = text if isinstance(text, bytes) else text.encode()
        args = SimpleNamespace(
            preregistration=ROOT / "registration", preregistration_sha256=hashlib.sha256(raw).hexdigest(),
            repo_root=ROOT, ledger=ROOT / "ledger", head_pin=ROOT / battery_float.LEDGER_HEAD_PIN,
            acceptance=ROOT / "issued", predecessor_acceptance=ROOT / "previous", d125_ruling="test",
            registration_session_id=selected, session_ids=selected, session_id="B",
            battery_confounded_session_id=confounded, harvest_record=[])
        with ExitStack() as stack:
            def stub(obj, name, **kwargs):
                return stack.enter_context(patch.object(obj, name, **kwargs))

            def read_registration(path):
                if path != args.preregistration:
                    raise _FirstAccess("unexpected file read")
                return raw

            stack.enter_context(redirect_stdout(io.StringIO()))
            stub(Path, "resolve", new=lambda path, **kw: path)
            stub(Path, "read_bytes", new=read_registration)
            stub(issuer, "load_calibration_ledger_snapshot", return_value=_history(last_t1=last_t1))
            stub(issuer, "load_calibration_acceptance_bound", return_value={
                "artifact_role": "issued", "acceptance_id": issuer.ACTIVE_ACCEPTANCE_ID,
                "identity_epoch": EPOCH})
            stub(issuer, "observe_machine", return_value=T1)
            stub(issuer, "_authenticated_predecessor", return_value=_predecessor())
            stub(issuer, "revision_six_declaration", return_value=_declaration())
            probes = {
                name: stub(module, name, side_effect=_FirstAccess(name))
                for module, name in (
                    (battery_float, "predates_battery_float"),
                    (battery_float, "authenticate_committed_verdict"),
                    (issuer, "revision_six_records"),
                    (issuer, "_read_member_evidence"),
                )
            }
            if first:
                with self.assertRaisesRegex(_FirstAccess, f"^{first}$"):
                    entry(args)
            elif entry is issuer.check:
                self.assertEqual(entry(args), check_exit)
            else:
                with self.assertRaises(issuer.PrepareRefusal):
                    entry(args)
            self.assertEqual({name: p.call_count for name, p in probes.items() if p.called},
                             {first: 1} if first else {})

    def test_matching_targets_reach_the_expected_boundary(self):
        for entry in (issuer._prepare_candidate, issuer.check):
            with self.subTest(entry=entry.__name__):
                self.invoke(entry, selected=["A", "B"], first="authenticate_committed_verdict")
                self.invoke(entry, selected=("A",), confounded=["B"], first="authenticate_committed_verdict")
                self.invoke(entry, R6, first="revision_six_records")
        self.invoke(issuer._battery_verdict, first="predates_battery_float")
        self.invoke(issuer.check, selected=[""], check_exit=0)  # Historical watch-only CLI form.

    def test_refuse_unusable_registration_even_with_matching_digest(self):
        cases = {**BAD_PINS, "malformed UTF-8": R5.encode() + b"\xff"}
        for entry in (issuer._prepare_candidate, issuer.check, issuer._battery_verdict):
            for name, text in cases.items():
                with self.subTest(entry=entry.__name__, case=name):
                    self.invoke(entry, text)

    def test_compare_both_pins_to_selected_rows_before_first_probe(self):
        for entry in (issuer._prepare_candidate, issuer.check, issuer._battery_verdict):
            for name, text, tail in (
                ("other build", WRONG_BUILD, None),
                ("other build with period", R5.replace(EPOCH_LINE, "os_build: 25G83."), None),
                ("look-alike letter", R5.replace("25G83", "25\uff2783"), None),
                ("other sampler", WRONG_SAMPLER, None),
                ("last T1 build", R5, {"os_build": "25G72"}),
                ("last T1 sampler", R5, {"powermetrics_sha256": "f" * 64}),
                ("R6 last T1 sampler", R6, {"powermetrics_sha256": "f" * 64}),
            ):
                with self.subTest(entry=entry.__name__, case=name):
                    self.invoke(entry, text, last_t1=tail)

    def test_declaring_the_last_window_confounded_cannot_hide_a_mismatch(self):
        for entry in (issuer._prepare_candidate, issuer.check):
            with self.subTest(entry=entry.__name__):
                self.invoke(entry, selected=["A"], confounded=["B"],
                            last_t1={"powermetrics_sha256": "f" * 64})

    def test_original_selectors_are_checked_before_coercion(self):
        def malformed(ids):
            return (
                ("string", ids), ("bytes", ids.encode()), ("mapping", dict.fromkeys(ids)),
                ("set", set(ids)), ("iterator", iter(ids)), ("null", None),
                ("non-sequence", _NonSequence()),
                ("unhashable tail", ["B", []]), ("blank tail", ["B", " "]),
                ("null tail", ["B", None]), ("repeated", ["B", "B"]),
            )

        for entry in (issuer._prepare_candidate, issuer.check):
            for field in ("selected", "confounded"):
                for label, bad in malformed("AB" if field == "selected" else "B"):
                    with self.subTest(entry=entry.__name__, field=field, case=label):
                        self.invoke(entry, **{"selected": ["A"], field: bad})


if __name__ == "__main__":
    unittest.main(verbosity=2)
