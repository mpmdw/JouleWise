"""The legacy Revision 5 cadence look stays closed to 25G429 (#1066 v3 R1, M1).

Synthetic and offline. The ledger loader and the frozen battery replay are
in-memory stand-ins and the captures are plist records in a private temporary
directory. No ledger, Git, mount, battery record or real capture is touched.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
from pathlib import Path
import plistlib
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise import battery_float
from joulewise import calibration_ledger as ledger
from scripts import calibration_cadence_report as report

REFUSAL = "no cadence look authorized for 25G429"
OLD, NEW = "25G83", "25G429"
PREREGISTRATION = "0" * 64
NIGHT = "synthetic-night-a"
OTHER = "synthetic-night-b"
SLOTS = ("derivation-01", "derivation-02")
LENGTHS_MS = {"derivation-01": (999, 100, 120, 140), "derivation-02": (999, 150, 150, 200)}


def epoch(build=OLD):
    fields = {name: "synthetic" for name in ledger.IDENTITY_EPOCH_FIELDS}
    return {**fields, "os_build": build, "sampling_interval_ms": 100}


def bindings(build=OLD):
    return {**{name: "synthetic" for name in ledger.T1_FIELDS}, "os_build": build}


class CountingSessions(dict):
    """Session table that records every lookup."""

    def __init__(self, *args):
        super().__init__(*args)
        self.lookups = 0

    def get(self, *args):
        self.lookups += 1
        return super().get(*args)

    def __getitem__(self, key):
        self.lookups += 1
        return super().__getitem__(key)


class CadenceBuildGate(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (self.root / "runs").mkdir()
        self.ledger_path = self.root / "runs" / "ledger.jsonl"
        self.sessions = CountingSessions()
        self.observations = []
        self.receipts = []
        self.reasons = ()
        self.stream_reads = []
        self.snapshot = SimpleNamespace(
            refusal_reasons=self.reasons, bracket_session_by_id=self.sessions,
            bracket_sessions=self.sessions.values(),
            receipts=self.receipts, observations=self.observations,
        )
        self.load = self.enterContext(patch.object(
            report, "load_calibration_ledger_snapshot", side_effect=lambda *a, **k: self.snapshot))
        self.replay = self.enterContext(patch.object(
            battery_float, "authenticate_committed_verdict",
            return_value=SimpleNamespace(status="pass")))
        self.paths = self.enterContext(patch.object(
            report, "capture_paths", wraps=report.capture_paths))
        read_bytes = Path.read_bytes
        reads = self.stream_reads

        def counted(path):
            if path.name == "powermetrics.plist":
                reads.append(path)
            return read_bytes(path)

        self.enterContext(patch.object(Path, "read_bytes", counted))

    def night(self, name=NIGHT, *, build=OLD, t1_build=None, state="finalized"):
        """Add one terminal derivation session with two synthetic captures."""
        window = self.root / name
        rows = {}
        for slot in SLOTS:
            raw = b"\x00".join(plistlib.dumps({"elapsed_ns": value * 1_000_000})
                               for value in LENGTHS_MS[slot]) + b"\x00"
            capture = window / slot / "raw"
            capture.mkdir(parents=True)
            (capture / "powermetrics.plist").write_bytes(raw)
            rows[slot] = SimpleNamespace(
                custody_locator=str(window / slot), bracket_session_id=name,
                bracket_slot=slot, attempt_id=f"{name}-{slot}",
                artifact_sha256={"raw/powermetrics.plist": hashlib.sha256(raw).hexdigest()},
                identity_epoch=epoch(build),
                t1_bindings=bindings(build if t1_build is None else t1_build),
            )
        self.sessions[name] = SimpleNamespace(
            session_id=name, state=state, session_kind=ledger.SESSION_KIND_DERIVATION,
            finalized_slots=rows)
        self.observations.extend(rows.values())
        return window

    def look(self, window, session_id=NIGHT, **changes):
        arguments = {"ledger": self.ledger_path, "session_id": session_id,
                     "preregistration_sha256": PREREGISTRATION, **changes}
        return report.report_window("W1", window, **arguments)

    def assert_closed(self, window, session_id=NIGHT):
        """Fixed refusal before any lookup, verdict replay, path scan or stream read."""
        self.sessions.lookups = 0
        with self.assertRaises(ValueError) as caught:
            self.look(window, session_id)
        self.assertEqual(str(caught.exception), REFUSAL)
        self.assertEqual(
            (self.sessions.lookups, self.replay.call_count, self.paths.call_count,
             len(self.stream_reads)),
            (0, 0, 0, 0),
            "Expected no session lookup, verdict replay, capture path scan or stream read")

    # ---- the restricted build ----

    def test_named_25g429_session_refuses_before_lookup_replay_and_read(self):
        self.assert_closed(self.night(build=NEW))

    def test_old_session_refuses_once_the_same_history_holds_the_new_build(self):
        window = self.night()
        self.night(OTHER, build=NEW)
        self.assert_closed(window)

    def test_t1_alone_names_the_new_build(self):
        self.assert_closed(self.night(t1_build=NEW))

    def test_missing_blank_case_and_whitespace_variants_refuse(self):
        for label, build in (("missing", None), ("blank", " "), ("empty", ""),
                             ("lower case", "25g429"), ("outer whitespace", " 25G429\n"),
                             ("not text", 25)):
            for where in ("epoch", "t1"):
                with self.subTest(build=label, where=where):
                    self.sessions.clear()
                    self.observations.clear()
                    window = self.night(f"{NIGHT}-{where}-{label.replace(' ', '-')}")
                    name = next(iter(self.sessions))
                    for row in self.sessions[name].finalized_slots.values():
                        target = row.identity_epoch if where == "epoch" else row.t1_bindings
                        if build is None:
                            del target["os_build"]
                        else:
                            target["os_build"] = build
                    self.assert_closed(window, name)

    def test_unused_reservation_naming_the_build_closes_the_whole_history(self):
        window = self.night()
        self.receipts.append({
            "event": ledger.BRACKET_SESSION_OPEN_EVENT, "session_id": OTHER,
            "slots": {"derivation-01": {"identity_epoch": epoch(NEW), "t1_bindings": bindings(NEW)}},
        })
        self.assert_closed(window)

    def test_refusal_does_not_depend_on_whether_the_name_exists(self):
        self.night(build=NEW)
        self.assert_closed(self.root / NIGHT, "no-such-session")

    def test_unusable_session_name_refuses_on_an_old_history(self):
        window = self.night()
        for name in ("", "  ", None, 7, (NIGHT,)):
            with self.subTest(name=name):
                self.assert_closed(window, name)

    def test_history_that_cannot_be_inspected_refuses(self):
        window = self.night()
        del self.snapshot.observations
        self.assert_closed(window)

    def test_message_names_no_session_path_or_value(self):
        window = self.night(build=NEW)
        with self.assertRaises(ValueError) as caught:
            self.look(window)
        text = str(caught.exception)
        for private in (NIGHT, str(self.root), "derivation-01", "100", "CONTINUE"):
            self.assertNotIn(private, text)

    def test_cli_refuses_through_its_existing_error_path(self):
        window = self.night(build=NEW)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            report.main(["--window", f"W1={window}", "--calibration-ledger", str(self.ledger_path),
                         "--session", f"W1={NIGHT}", "--preregistration-sha256", PREREGISTRATION])
        self.assertEqual(stop.exception.code, 2)
        self.assertIn(REFUSAL, err.getvalue())
        self.assertNotIn(NIGHT, err.getvalue().split("error:")[-1])
        self.assertEqual(out.getvalue(), "")
        self.assertEqual((self.replay.call_count, self.paths.call_count, len(self.stream_reads)),
                         (0, 0, 0))

    # ---- legacy controls on an old-build history ----

    def test_old_history_is_admitted_with_unchanged_output(self):
        window = self.night()
        row = self.look(window)
        captures = [
            {"path": str(window / slot / "raw" / "powermetrics.plist"),
             "interval_count": 3, "median_native_frame_ms": median, "max_native_frame_ms": top}
            for slot, median, top in (("derivation-01", 120.0, 140.0), ("derivation-02", 150.0, 200.0))
        ]
        self.assertEqual(row, {
            "window": "W1", "captures": captures, "median_native_frame_ms": 145.0,
            "max_native_frame_ms": 200.0, "median_of_capture_medians_ms": 135.0,
            "r5_n_verdict": "CONTINUE", "r5_n_threshold_ms": report.STOP_THRESHOLD_MS,
        })
        self.assertEqual((self.replay.call_count, len(self.stream_reads)), (1, 2))

    def test_history_is_loaded_once_and_judged_on_that_one_snapshot(self):
        self.look(self.night())
        self.assertEqual(self.load.call_count, 1)
        self.assertEqual(self.sessions.lookups, 1)

    def test_ledger_refusal_still_comes_first(self):
        window = self.night(build=NEW)
        self.snapshot.refusal_reasons = ("synthetic_ledger_refusal",)
        with self.assertRaisesRegex(ValueError, "^ledger: synthetic_ledger_refusal$"):
            self.look(window)
        self.assertEqual((self.sessions.lookups, self.replay.call_count), (0, 0))

    def test_missing_registration_digest_still_comes_first(self):
        window = self.night(build=NEW)
        with self.assertRaisesRegex(ValueError, "preregistration-sha256 is required"):
            self.look(window, preregistration_sha256=None)
        self.assertEqual(self.load.call_count, 0)

    def test_old_history_keeps_its_session_refusals(self):
        window = self.night()
        with self.assertRaisesRegex(ValueError, "is not in the ledger"):
            self.look(window, "no-such-session")
        self.sessions[NIGHT].state = "open"
        with self.assertRaisesRegex(ValueError, "is not terminal"):
            self.look(window)
        self.sessions[NIGHT].state = "aborted"
        self.sessions[NIGHT].session_kind = "bracket"
        with self.assertRaisesRegex(ValueError, "not derivation"):
            self.look(window)
        self.assertEqual((self.replay.call_count, len(self.stream_reads)), (0, 0))

    def test_old_history_keeps_the_committed_verdict_gate(self):
        window = self.night()
        self.replay.side_effect = battery_float.BatteryVerdictRefusal(
            "record_unauthenticated", NIGHT, "synthetic")
        with self.assertRaises(ValueError):
            self.look(window)
        self.assertEqual(len(self.stream_reads), 0)

    def test_old_history_nonpass_is_still_diagnostic_only(self):
        window = self.night()
        self.replay.return_value = SimpleNamespace(status="confounded")
        self.assertEqual(self.look(window)["diagnostic_only"], "confounded")

    def test_helpers_used_by_the_harvest_are_unchanged(self):
        raw = b"\x00".join(plistlib.dumps({"elapsed_ns": value * 1_000_000})
                           for value in (999, 100, 120))
        self.assertEqual(report.native_intervals_ms(raw), [100.0, 120.0])
        self.assertEqual(report.STOP_THRESHOLD_MS, 150.0)


if __name__ == "__main__":
    unittest.main()
