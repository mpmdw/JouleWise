"""Defect-shaped desk-watch, chain skeleton, and prepare-candidate regressions.

Seat S5 owns the ``check`` desk-watch and chain-skeleton classes below; seat S4
appends ``PrepareCandidateTest``, which builds synthetic mixed-epoch ledgers
under ``tests/fixtures/epoch_bootstrap`` and touches no production config, no
real ledger, and no capture.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

from scripts import issue_calibration_acceptance_generation as issuer

from decimal import Decimal, localcontext
import math

from joulewise.calibration_bracketing import (
    _D102_GENERATION_DERIVATIONS,
    ISSUED_ACCEPTANCE_REGISTRY,
    _registered_generation_row_is_complete,
    _valid_acceptance_bound,
    load_calibration_acceptance_bound,
)
from joulewise.calibration_bracketing import _canonical_sha256
from joulewise.calibration_ledger import (
    SESSION_KIND_BRACKET,
    load_calibration_ledger_snapshot,
)
import tests.fixtures.epoch_bootstrap.build as build_module
from tests.fixtures.epoch_bootstrap.build import (
    TARGET_EPOCH,
    Slot,
    add_session,
    build_derivation_ledger,
    rerecord_verdict,
    tamper_member_bundle,
    write_verdict_record,
)


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/d117_v2_production/issued"
CHAIN = ROOT / "scripts/night_chains/calibration_derivation_only.zsh"

D125_REFERENCE = "D-125 cl.2 as ruled at cold gate 46 R-b V7"
PREREGISTRATION = (
    ROOT / "configs" / "calibration" / "preregistration_d079_epoch_25g83_rev1.md"
)
R6 = (
    ROOT / "configs" / "calibration"
    / "calibration_acceptance_d079_v2_n17_r6.json"
)
SESSION = "derivation-night-1"
PREREGISTRATION_SHA256 = hashlib.sha256(PREREGISTRATION.read_bytes()).hexdigest()


def parse_watch_table(output: str) -> dict[str, tuple[str, str, str]]:
    """Return field -> (expected, observed, status) from the printed table."""

    rows: dict[str, tuple[str, str, str]] = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0] in issuer.WATCH_FIELDS:
            rows[parts[0]] = (parts[1], parts[2], parts[3])
    return rows


class DeskEpochWatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ledger = self.root / "ledger.jsonl"
        self.pin = self.root / "head.json"
        self.acceptance = self.root / "acceptance.json"
        self.ledger.write_bytes((FIXTURE / "calibration_observation_ledger.jsonl").read_bytes())
        self.pin.write_bytes((FIXTURE / "calibration_ledger_head.json").read_bytes())
        self.acceptance.write_bytes(issuer.DEFAULT_ACCEPTANCE_BOUND_PATH.read_bytes())
        self.original = {p: p.read_bytes() for p in (self.ledger, self.pin, self.acceptance)}
        self.epoch = json.loads(self.acceptance.read_bytes())["identity_epoch"]
        self.t1 = json.loads(self.ledger.read_text().splitlines()[-1])["t1_bindings"]
        self.observed = {field: self.epoch[field] for field in ("os_build", "hardware_model")}
        self.observed.update(
            {field: self.t1[field] for field in ("powermetrics_sha256", "mlx_version")}
        )
        # The real parser, hash chain, receipt shapes, custody and acceptance
        # authentication run. Only Git's committed-pin byte source is a fixture.
        self.pin_source = mock.patch(
            "joulewise.calibration_ledger._committed_pin_bytes",
            return_value=self.pin.read_bytes(),
        )
        self.pin_source.start()
        self.addCleanup(self.pin_source.stop)

    def invoke_check(self) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            rc = issuer.main([
                "check", "--ledger", str(self.ledger), "--head-pin", str(self.pin),
                "--acceptance", str(self.acceptance),
            ])
        return rc, output.getvalue()

    def run_check(self, **changes: object) -> tuple[int, str]:
        with mock.patch.object(issuer, "observe_machine", return_value=self.observed | changes):
            return self.invoke_check()

    def test_the_watch_never_requires_custody_directories(self) -> None:
        """REFUSE-FREE: production call site issue_calibration_acceptance_generation.check (snapshot load).

        The fixture ledger's custody locators are absolute paths on the machine
        that captured the corpus; CI and a fresh measurement clone have none of
        them.  The desk watch compares identity fields only, so it must load the
        snapshot WITHOUT custody verification -- pinned here because the only
        environment where `verify_custody=True` passes is the one that never
        needs the watch.
        """

        seen: dict[str, object] = {}
        real = issuer.load_calibration_ledger_snapshot

        def recording(*args: object, **kwargs: object):
            seen.update(kwargs)
            return real(*args, **kwargs)

        with mock.patch.object(issuer, "load_calibration_ledger_snapshot", side_effect=recording):
            rc, output = self.run_check()
        self.assertEqual(rc, 0, output)
        self.assertIs(seen.get("verify_custody"), False)

    def test_a_preregistration_sampler_mismatch_fails_the_watch_by_rc(self) -> None:
        """REFUSE: production call site issue_calibration_acceptance_generation.check (preregistration_failed).

        The watch itself is clean here (rc 0 without the flag), so the only
        thing that can turn the code to 3 is the pre-registration verdict --
        a rotated digest in a temp copy of the real text -- and deleting
        `or preregistration_failed` from the rc condition fails this test.
        """

        text = PREREGISTRATION.read_text(encoding="utf-8").split("# Revision 6 (", 1)[0]
        registered = issuer.preregistration_epoch_pins(text)[1]
        rotated = self.root / "preregistration_rotated.md"
        rotated.write_text(text.replace(registered, "0" * 64), encoding="utf-8")
        output = io.StringIO()
        with mock.patch.object(issuer, "observe_machine", return_value=self.observed):
            with redirect_stdout(output):
                rc_without = issuer.main([
                    "check", "--ledger", str(self.ledger), "--head-pin", str(self.pin),
                    "--acceptance", str(self.acceptance),
                ])
                rc_with = issuer.main([
                    "check", "--ledger", str(self.ledger), "--head-pin", str(self.pin),
                    "--acceptance", str(self.acceptance), "--preregistration", str(rotated),
                ])
        self.assertEqual((rc_without, rc_with), (0, 3), output.getvalue())
        self.assertIn("MISMATCH", output.getvalue())

    def test_equal_epoch_and_t1_admit_without_writes(self) -> None:
        rc, output = self.run_check()
        self.assertEqual(rc, 0, output)
        self.assertNotIn("MISMATCH", output)
        for path, raw in self.original.items():
            self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(set(self.root.iterdir()), set(self.original))

    def test_changed_os_build_refuses_and_names_only_changed_field(self) -> None:
        rc, output = self.run_check(os_build="25F84")
        self.assertEqual(rc, 3, output)
        self.assertIn("mismatched fields: os_build\n", output)

    def test_binary_hash_alone_refuses_even_when_epoch_matches(self) -> None:
        self.assertNotIn(
            "powermetrics_sha256",
            json.loads(self.acceptance.read_bytes())["identity_epoch"],
        )
        rc, output = self.run_check(powermetrics_sha256="b" * 64)
        self.assertEqual(rc, 3, output)
        self.assertIn("mismatched fields: powermetrics_sha256\n", output)

    def test_hardware_and_mlx_changes_refuse(self) -> None:
        for field in ("hardware_model", "mlx_version"):
            with self.subTest(field=field):
                rc, output = self.run_check(**{field: "changed"})
                self.assertEqual(rc, 3, output)
                self.assertIn(f"mismatched fields: {field}\n", output)

    def test_unavailable_mlx_is_recorded_and_refuses(self) -> None:
        rc, output = self.run_check(mlx_version=None)
        self.assertEqual(rc, 3, output)
        self.assertIn("unavailable", output)
        self.assertIn("mismatched fields: mlx_version\n", output)
        self.assertEqual(issuer.mismatched_fields(
            self.observed | {"mlx_version": None}, self.observed | {"mlx_version": None},
        ), ("mlx_version",))

    def test_invalid_acceptance_bytes_refuse(self) -> None:
        self.acceptance.write_bytes(self.acceptance.read_bytes() + b" ")
        rc, output = self.run_check()
        self.assertEqual(rc, 3, output)
        self.assertIn("acceptance: invalid or not ACTIVE", output)

    def test_historical_issued_acceptance_is_not_active(self) -> None:
        from joulewise.calibration_bracketing import ISSUED_ACCEPTANCE_REGISTRY
        older = next(
            row for key, row in ISSUED_ACCEPTANCE_REGISTRY.items()
            if key != issuer.ACTIVE_ACCEPTANCE_ID
        )
        self.acceptance.write_bytes(Path(older["path"]).read_bytes())
        rc, output = self.run_check()
        self.assertEqual(rc, 3, output)
        self.assertIn("acceptance: invalid or not ACTIVE", output)

    def test_acceptance_without_identity_epoch_refuses_instead_of_raising(self) -> None:
        # The epoch is the whole comparison baseline; a shape the loader admits
        # but the watch cannot read must refuse, never raise at the desk.
        bound = json.loads(self.acceptance.read_bytes())
        bound.pop("identity_epoch")
        with mock.patch.object(issuer, "load_calibration_acceptance_bound", return_value=bound):
            rc, output = self.run_check()
        self.assertEqual(rc, 3, output)
        self.assertIn("acceptance: invalid or not ACTIVE", output)

    def test_ledger_hash_mutation_refuses(self) -> None:
        self.ledger.write_text(
            self.ledger.read_text().replace('"mlx_version":"0.31.2"', '"mlx_version":"0.31.3"')
        )
        rc, output = self.run_check()
        self.assertEqual(rc, 3, output)
        self.assertIn("ledger:", output)

    def test_head_pin_mismatch_refuses(self) -> None:
        pin = json.loads(self.pin.read_bytes())
        pin["head_digest"] = "0" * 64
        self.pin.write_text(json.dumps(pin))
        rc, output = self.run_check()
        self.assertEqual(rc, 3, output)
        self.assertIn("calibration_ledger_head_mismatch", output)

    def test_last_row_without_t1_does_not_substitute_older_row(self) -> None:
        snapshot = SimpleNamespace(refusal_reasons=(), receipts=(
            {"t1_bindings": self.observed}, {"event": "session-aborted"},
        ))
        with mock.patch.object(issuer, "load_calibration_ledger_snapshot", return_value=snapshot):
            rc, output = self.run_check()
        self.assertEqual(rc, 3, output)
        self.assertIn("ledger: last row has no T1 bindings", output)

    def test_mutation_kills_check_comparator_bypass(self) -> None:
        # Production call site: issue_calibration_acceptance_generation.check
        # -> mismatched_fields. Without it, the changed-OS refusal must fail.
        with mock.patch.object(issuer, "mismatched_fields", return_value=()):
            with self.assertRaises(AssertionError):
                self.test_changed_os_build_refuses_and_names_only_changed_field()

    def test_mutation_kills_check_binary_field_omission(self) -> None:
        # Production call site: check -> mismatched_fields over WATCH_FIELDS.
        # Epoch-only implementations used to miss a same-build binary swap.
        with mock.patch.object(
            issuer, "WATCH_FIELDS", ("os_build", "hardware_model", "mlx_version")
        ):
            with self.assertRaises(AssertionError):
                self.test_binary_hash_alone_refuses_even_when_epoch_matches()

    def test_production_defaults_and_required_destination(self) -> None:
        """`check` keeps its production defaults; `prepare-candidate` has none.

        Seat S4 replaced the stub.  The destination and the pre-registration are
        REQUIRED arguments precisely so the tool can never default to writing
        into `configs/calibration`: issuing is the D-138 transaction's act.
        """

        args = issuer.build_parser().parse_args(["check"])
        self.assertEqual(args.ledger, issuer.DEFAULT_LEDGER_PATH)
        self.assertEqual(args.head_pin, issuer.DEFAULT_HEAD_PIN_PATH)
        self.assertEqual(args.acceptance, issuer.DEFAULT_ACCEPTANCE_BOUND_PATH)
        # Spelled out so the default cannot silently drift off the
        # ACTIVE generation, moved to the Revision 6 block 1 successor.
        self.assertEqual(args.acceptance.name, "calibration_acceptance_d079_v2_n24_25g83_r2.json")
        result = subprocess.run(
            [
                sys.executable, "-B",
                str(ROOT / "scripts/issue_calibration_acceptance_generation.py"),
                "prepare-candidate",
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("--out", result.stderr)
        self.assertIn("--preregistration", result.stderr)

    def test_machine_observation_reads_sysctl_hash_and_mlx(self) -> None:
        binary = self.root / "powermetrics"
        binary.write_bytes(b"fixture sampler bytes; never execute")
        with mock.patch.object(issuer, "POWERMETRICS_PATH", binary):
            with mock.patch.object(issuer.subprocess, "run", side_effect=[
                SimpleNamespace(stdout="25G83\n"), SimpleNamespace(stdout="Mac15,9\n"),
            ]) as run:
                with mock.patch.object(
                    issuer.importlib, "import_module",
                    return_value=SimpleNamespace(__version__="0.31.2"),
                ) as imp:
                    observed = issuer.observe_machine()
        self.assertEqual(observed, {
            "os_build": "25G83", "hardware_model": "Mac15,9", "mlx_version": "0.31.2",
            "powermetrics_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        })
        # Absolute probe path: a PATH-resolved sysctl could report an identity
        # this machine does not have.
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            ["/usr/sbin/sysctl", "-n", "kern.osversion"],
            ["/usr/sbin/sysctl", "-n", "hw.model"],
        ])
        imp.assert_called_once_with("mlx.core")

    def test_unavailable_machine_inputs_do_not_crash(self) -> None:
        with mock.patch.object(issuer, "POWERMETRICS_PATH", self.root / "missing"):
            with mock.patch.object(issuer.subprocess, "run", side_effect=OSError("missing")):
                with mock.patch.object(
                    issuer.importlib, "import_module", side_effect=ImportError("missing")
                ):
                    self.assertEqual(issuer.observe_machine(), dict.fromkeys(issuer.WATCH_FIELDS))

    @unittest.skipUnless(
        sys.platform == "darwin" and issuer.SYSCTL_PATH.exists(),
        "live identity probes need macOS sysctl",
    )
    def test_live_probes_report_this_machine_against_the_active_epoch(self) -> None:
        # Real probes, fixture ledger and pin: the only non-deterministic input
        # is this machine's own identity, and every assertion is derived from
        # the live reading rather than pinned to one build.
        live = issuer.observe_machine()
        rc, output = self.invoke_check()
        rows = parse_watch_table(output)
        self.assertEqual(set(rows), set(issuer.WATCH_FIELDS), output)

        self.assertIsInstance(live["os_build"], str)
        self.assertTrue(live["os_build"])
        self.assertEqual(rows["os_build"][0], self.epoch["os_build"])
        self.assertEqual(rows["os_build"][1], live["os_build"])
        if live["os_build"] == self.epoch["os_build"]:
            self.assertEqual(rows["os_build"][2], "match")
        else:
            # A different machine build must be named as a mismatch against
            # the active epoch. The watch must name the field and refuse.
            self.assertEqual(rows["os_build"][2], "MISMATCH")
            self.assertEqual(rc, 3, output)
            self.assertIn("os_build", output.splitlines()[-1])

        if issuer.POWERMETRICS_PATH.exists():
            self.assertEqual(
                live["powermetrics_sha256"],
                hashlib.sha256(issuer.POWERMETRICS_PATH.read_bytes()).hexdigest(),
            )
            self.assertEqual(rows["powermetrics_sha256"][0], self.t1["powermetrics_sha256"])
            self.assertEqual(rows["powermetrics_sha256"][1], live["powermetrics_sha256"])


@unittest.skipUnless(shutil.which("zsh"), "zsh not installed")
class DerivationChainSkeletonTests(unittest.TestCase):
    """Drive the chain on a fake clock; no sampler and no ledger tool runs."""

    FAKE = "#!" + sys.executable + "\n" + '''
import json, os, pathlib, sys
root = pathlib.Path(os.environ["FAKE_ROOT"])
clock = root / "clock"
now = int(clock.read_text())
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
with (root / "calls").open("a") as stream:
    stream.write(json.dumps({"name": name, "args": args, "time": now}) + "\\n")
if name == "date":
    print(now)
elif name == "sleep":
    clock.write_text(str(now + int(args[0])))
elif name == "python3":
    if "validate_powermetrics_fiducial.py" in args[0]:
        slot = args[args.index("--slot") + 1]
        if slot == os.environ.get("FAIL_SLOT"):
            sys.exit(int(os.environ.get("FAIL_SLOT_RC") or 7))
        clock.write_text(str(now + int(os.environ["FAKE_CAPTURE_S"])))
    elif "reserve_calibration_window_bracket.py" in args[0]:
        # The shared enforcing preflight refuses before the reservation writes.
        if os.environ.get("FAIL_READINESS"):
            sys.exit(2)
    elif "recover_calibration_ledger.py" not in args[0]:
        sys.exit(99)
else:
    sys.exit(98)
'''

    INPUT_FILES = ("plan.json", "epoch.json", "t1.json", "ledger.jsonl", "head.json")

    def run_chain(
        self, *, end: int = 10000, slots: str | None = None, fail: str = "",
        capture: int = 480, absent_input: str = "", fail_readiness: bool = False,
        fail_rc: int = 7,
        knobs: dict[str, str] | None = None, argv: list[str] | None = None,
    ) -> tuple[subprocess.CompletedProcess, list[dict], list[str]]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "clock").write_text("0")
            for name in ("date", "sleep", "python3"):
                path = root / name
                path.write_text(self.FAKE)
                path.chmod(0o755)
            for name in self.INPUT_FILES:
                if name != absent_input:
                    (root / name).write_text("{}\n")
            custody = root / "custody"
            env = os.environ.copy()
            for knob in (
                "SLOT_COUNT", "SETTLE_S", "SLOT_CADENCE_S", "SLOT_CAPTURE_BUDGET_S",
            ):
                env.pop(knob, None)
            env.update({
                # Real PATH with injected absolute binaries: a bare sleep, date
                # or python3 left in the chain would reach the real one and hang
                # or escape the fake clock instead of being silently intercepted.
                "PATH": "/bin:/usr/bin",
                "FAKE_ROOT": str(root), "FAIL_SLOT": fail, "FAKE_CAPTURE_S": str(capture),
                "FAIL_SLOT_RC": str(fail_rc),
                "FAIL_READINESS": "1" if fail_readiness else "",
                "PY": str(root / "python3"), "SLEEP": str(root / "sleep"),
                "DATE": str(root / "date"),
                "NIGHT_DIR": str(root / "night"),
                "JOULEWISE_NIGHT_PLAN_ID": "fixture-night",
                "SESSION_ID": "fixture-session", "WINDOW_ID": "fixture-window",
                "PLAN_ID": "fixture-plan", "PLAN_SHA256": "a" * 64,
                "PLAN": str(root / "plan.json"),
                "EVIDENCE_ROOT_ID": "fixture-root", "RUNS_ROOT": str(root / "runs"),
                "WINDOW_CUSTODY_ROOT": str(custody),
                "CALIBRATION_LEDGER": str(root / "ledger.jsonl"),
                "LEDGER_HEAD_PIN": str(root / "head.json"),
                "IDENTITY_EPOCH_JSON": str(root / "epoch.json"),
                "T1_BINDINGS_JSON": str(root / "t1.json"),
                "WINDOW_END_EPOCH_S": str(end),
            })
            if slots is not None:
                env["SLOT_COUNT"] = slots
            env.update(knobs or {})
            result = subprocess.run(
                [shutil.which("zsh"), str(CHAIN), *(argv or [])], env=env,
                capture_output=True, text=True, timeout=60,
            )
            calls_path = root / "calls"
            calls = (
                [json.loads(line) for line in calls_path.read_text().splitlines()]
                if calls_path.exists() else []
            )
            log_path = custody / "operator_logs/derivation-chain.log"
            log = (
                [line.split(" ", 1)[1] for line in log_path.read_text().splitlines()]
                if log_path.exists() else []
            )
            return result, calls, log

    def test_all_twelve_slots_admit_at_600_second_cadence(self) -> None:
        result, calls, _log = self.run_chain()
        self.assertEqual(result.returncode, 0, result.stderr)
        python = [call for call in calls if call["name"] == "python3"]
        self.assertEqual(len(python), 13)
        # Enforcing readiness is inside reservation, before the ONE settle
        # and all captures; the start-to-start schedule is unchanged.
        self.assertIn("reserve_calibration_window_bracket.py", calls[0]["args"][0])
        self.assertIn("--session-kind", python[0]["args"])
        self.assertIn("derivation", python[0]["args"])
        self.assertEqual(python[0]["args"][python[0]["args"].index("--slot-count") + 1], "12")
        self.assertEqual([call["time"] for call in python[1:]], list(range(600, 7800, 600)))
        # The ONE settle: a single 600 s sleep, and the reservation is the last
        # machine action BEFORE it. Every later sleep only fills the cadence.
        sleeps = [call for call in calls if call["name"] == "sleep"]
        self.assertEqual(sleeps[0], {"name": "sleep", "args": ["600"], "time": 0})
        self.assertLess(calls.index(python[0]), calls.index(sleeps[0]))
        self.assertEqual([call["args"][0] for call in sleeps[1:]], ["120"] * 11)
        for index, call in enumerate(python[1:], 1):
            self.assertIn("--derivation-only", call["args"])
            self.assertIn("--allow-live", call["args"])
            self.assertIn(f"d{index:02d}", call["args"])
            self.assertIn("ac_high_power", call["args"])

    def test_operator_log_records_each_lifecycle_transition(self) -> None:
        _result, _calls, log = self.run_chain(slots="2")
        # chain_start carries all three timing knobs, so a night's log states
        # the cadence it actually ran rather than the one someone assumed.
        self.assertEqual(log, [
            "session_open kind=derivation slots=2",
            "chain_start session=fixture-session window=fixture-window slots=2"
            " settle_s=600 slot_cadence_s=600 slot_capture_budget_s=480",
            "settle_complete settle_s=600",
            "slot_start slot=d01", "slot_end slot=d01 disposition=valid",
            "slot_start slot=d02", "slot_end slot=d02 disposition=valid",
            "derivation_night_complete slots=2",
        ])

    def test_missing_file_input_refuses_before_reservation_or_settle(self) -> None:
        for absent in self.INPUT_FILES:
            with self.subTest(absent=absent):
                result, calls, log = self.run_chain(absent_input=absent)
                self.assertEqual(result.returncode, 66, result.stderr)
                self.assertIn("derivation_chain_input_missing: ", result.stderr)
                self.assertIn(absent, result.stderr)
                # No readiness, no reservation, no settle, no window time spent.
                self.assertEqual(calls, [])
                self.assertEqual(log, [])

    def test_unready_ledger_refuses_before_any_reservation_write(self) -> None:
        result, calls, log = self.run_chain(fail_readiness=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        # Only reservation's enforcing preflight ran: no settle or captures.
        self.assertEqual(len(calls), 1)
        self.assertIn("reserve_calibration_window_bracket.py", calls[0]["args"][0])
        self.assertEqual(log, [])

    def test_zero_settle_or_cadence_refuses_before_readiness_or_settle(self) -> None:
        # A zero settle would collect with the operator's activity still in the
        # thermal state; a zero cadence would collapse the start-to-start
        # spacing the pre-registration declares. Both refuse as declarations.
        # SLOT_CAPTURE_BUDGET_S belongs in the same guard: at 0 the window
        # admission check (start + budget > end) is vacuous, so a slot could
        # start one second before the agent-free end and capture past it.
        for knob in ("SETTLE_S", "SLOT_CADENCE_S", "SLOT_CAPTURE_BUDGET_S"):
            with self.subTest(knob=knob):
                result, calls, log = self.run_chain(knobs={knob: "0"})
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertIn("must be positive", result.stderr)
                self.assertEqual(calls, [])
                self.assertEqual(log, [])

    def test_window_exhausted_refuses_next_slot_and_aborts_once(self) -> None:
        result, calls, log = self.run_chain(end=1800)
        self.assertEqual(result.returncode, 0, result.stderr)
        python = [call for call in calls if call["name"] == "python3"]
        self.assertEqual(len(python), 4)  # open, d01, d02, abort
        # The abort carries the same per-operation custody allowance as the
        # reservation and the capture writer, and NO absolute deadline: it
        # runs when the window is already spent, so a deadline would refuse
        # the one operation that closes the session.
        self.assertEqual(python[-1]["args"][-4:],
                         ["--reason", "window_exhausted", "--custody-budget-s", "120"])
        self.assertNotIn("--custody-deadline-epoch-s", python[-1]["args"])
        self.assertIn("abort-session", python[-1]["args"])
        # Assert on the reserved/captured slot ids, never on the whole argv:
        # the argv carries the random temporary directory, and a name such as
        # /tmp/tmp69h2kd03 contains "d03" (post-merge run 35542767131).
        self.assertNotIn("d03", [call["args"][call["args"].index("--slot") + 1]
                                 for call in python if "--slot" in call["args"]])
        self.assertEqual(log[-3:], [
            "slot_end slot=d02 disposition=valid",
            "slot_unused slot=d03 reason=window_exhausted",
            "session_abort reason=window_exhausted",
        ])

    def test_slot_that_cannot_finish_is_never_started(self) -> None:
        # d02 could START at 1200 inside a window ending at 1500, but its 480 s
        # capture would run 180 s past the agent-free end. Judging startability
        # alone (the defect) overruns the window; judge completability.
        result, calls, log = self.run_chain(end=1500)
        self.assertEqual(result.returncode, 0, result.stderr)
        python = [call for call in calls if call["name"] == "python3"]
        self.assertEqual(len(python), 3)  # open, d01, abort
        captures = [call for call in python if "validate_powermetrics_fiducial.py" in call["args"][0]]
        self.assertEqual([call["args"][call["args"].index("--slot") + 1] for call in captures], ["d01"])
        self.assertIn("slot_unused slot=d02 reason=window_exhausted", log)

    def test_overrunning_capture_stops_the_next_slot_after_the_cadence_wait(self) -> None:
        # A 700 s capture overruns the 600 s cadence, so d02's turn arrives with
        # the clock already at 1300: the PRE-wait check passes (next_start 1200
        # + 480 <= 1700) and only the POST-wait check sees 1300 + 480 > 1700.
        # Deleting that second check leaves every other test green.
        result, calls, log = self.run_chain(end=1700, capture=700)
        self.assertEqual(result.returncode, 0, result.stderr)
        python = [call for call in calls if call["name"] == "python3"]
        captures = [
            call for call in python
            if "validate_powermetrics_fiducial.py" in call["args"][0]
        ]
        self.assertEqual(
            [call["args"][call["args"].index("--slot") + 1] for call in captures], ["d01"]
        )
        self.assertEqual(len(python), 3)  # open, d01, abort
        self.assertIn("slot_unused slot=d02 reason=window_exhausted", log)

    def test_first_slot_that_cannot_finish_aborts_with_no_capture(self) -> None:
        result, calls, log = self.run_chain(end=1000)
        self.assertEqual(result.returncode, 0, result.stderr)
        python = [call for call in calls if call["name"] == "python3"]
        self.assertEqual(len(python), 2)  # open, abort
        self.assertNotIn("validate_powermetrics_fiducial.py", str(python))
        self.assertEqual(log[-2:], [
            "slot_unused slot=d01 reason=window_exhausted",
            "session_abort reason=window_exhausted",
        ])

    def test_slot_count_override_and_writer_error_stop(self) -> None:
        result, calls, _log = self.run_chain(slots="2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len([c for c in calls if c["name"] == "python3"]), 3)
        result, calls, log = self.run_chain(fail="d02")
        self.assertEqual(result.returncode, 7)
        # Same rule as test_window_exhausted…: assert on slot ids, never on the
        # argv string (random temp names can contain "d03").
        self.assertNotIn("d03", [call["args"][call["args"].index("--slot") + 1]
                                 for call in calls
                                 if call["name"] == "python3" and "--slot" in call["args"]])
        # A refused capture stops the chain; it never aborts or retries in-window.
        self.assertNotIn("abort-session", str(calls))
        self.assertEqual(log[-1], "slot_refused slot=d02 rc=7")

    def test_invalid_slot_count_refuses_before_settle_or_reservation(self) -> None:
        for slots in ("0", "-1", "text"):
            with self.subTest(slots=slots):
                result, calls, log = self.run_chain(slots=slots)
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertEqual(calls, [])
                self.assertEqual(log, [])

    def test_a_non_valid_disposition_does_not_stop_the_night(self) -> None:
        """The writer exits 1 when a capture's disposition is not "valid", and
        the ledger row IS finalized on that path
        (scripts/validate_powermetrics_fiducial.py, `return 0 if disposition ==
        "valid" else 1`).

        Under `set -euo pipefail` that status would kill a twelve-slot night at
        the first ordinary-invalid slot — a legitimate outcome the
        pre-registration handles by exclusion — leaving the session OPEN and
        d04..d12 uncaptured. Derivation slots are independent (no endpoint
        role), so the night must carry on.
        """

        result, calls, log = self.run_chain(fail="d03", fail_rc=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        captures = [
            call for call in calls
            if call["name"] == "python3"
            and "validate_powermetrics_fiducial.py" in call["args"][0]
        ]
        self.assertEqual(
            [call["args"][call["args"].index("--slot") + 1] for call in captures],
            [f"d{index:02d}" for index in range(1, 13)],
        )
        self.assertIn("slot_end slot=d03 disposition=non-valid", log)
        self.assertIn("slot_end slot=d04 disposition=valid", log)
        self.assertEqual(log[-1], "derivation_night_complete slots=12")
        # The session stays open for the next slot; nothing aborts or retries.
        self.assertNotIn("abort-session", str(calls))
        self.assertEqual(len([c for c in captures if c["args"][c["args"].index("--slot") + 1] == "d03"]), 1)

    def test_a_writer_refusal_stops_the_night_with_the_session_open(self) -> None:
        """Any status other than 0 or 1 is a refusal (emit_refusal exits 2) or a
        crash: the row is NOT finalized, so continuing would run the night over
        an unrecorded slot.

        The chain stops, logs the status, and leaves the session open for the
        desk's recovery tool — it never aborts or retries inside the window.
        """

        result, calls, log = self.run_chain(fail="d03", fail_rc=2)
        self.assertEqual(result.returncode, 2, result.stderr)
        captures = [
            call for call in calls
            if call["name"] == "python3"
            and "validate_powermetrics_fiducial.py" in call["args"][0]
        ]
        self.assertEqual(
            [call["args"][call["args"].index("--slot") + 1] for call in captures],
            ["d01", "d02", "d03"],
        )
        self.assertEqual(log[-1], "slot_refused slot=d03 rc=2")
        self.assertNotIn("abort-session", str(calls))
        self.assertNotIn("derivation_night_complete", str(log))

    def test_chain_source_carries_no_pack_probe_or_git_step(self) -> None:
        source = CHAIN.read_text(encoding="utf-8")
        # S1/S2 landed at this HEAD, so the SKELETON banner is gone; what must
        # never come back is a banner claiming the file is unpinnable, and what
        # must stay is the statement of what the plan actually pins.
        self.assertNotIn("# SKELETON:", source)
        self.assertIn(
            "# pin this file in its plan: it pins the wrapper emitted by\n"
            "# scripts/gen_derivation_night.py,",
            source,
        )
        self.assertIn("set -euo pipefail\n", source)
        code = "\n".join(
            line for line in source.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
        for forbidden in (r"\bgit\b", r"\bpack\b", r"generate_g2a_probe_inputs", r"launch_window"):
            with self.subTest(forbidden=forbidden):
                self.assertIsNone(re.search(forbidden, code), forbidden)
        self.assertEqual(code.count("\nsettle\n"), 1)
        self.assertTrue(os.access(CHAIN, os.X_OK))

    def test_chain_header_pins_its_hand_written_and_landed_flag_surface(self) -> None:
        source = CHAIN.read_text(encoding="utf-8")
        # Deleting either line loses a fact a future reader needs: that this
        # file is not regenerated from a runbook section, and that the writer's
        # --derivation-only surface it calls has landed and where to re-read it.
        self.assertIn(
            "# This file is HAND-WRITTEN and is NOT a generated region of\n"
            "# scripts/gen_g2_phase_d.py;",
            source,
        )
        # The header cites by anchor text, so the test asserts the CLAIM, not a
        # line number: every quoted anchor must still exist in the file it names,
        # and the refusal it promises must still be reachable.  Line numbers
        # rotted twice in this seat's own history; anchors cannot.
        self.assertNotRegex(
            source, r"(reserve_calibration_window_bracket|validate_powermetrics_fiducial)\.py:\d"
        )
        self.assertIn("# LANDED SURFACE. Cited by ANCHOR TEXT", source)
        writer = (ROOT / "scripts/validate_powermetrics_fiducial.py").read_text(
            encoding="utf-8"
        )
        reserve = (ROOT / "scripts/reserve_calibration_window_bracket.py").read_text(
            encoding="utf-8"
        )
        for anchor, target, name in (
            ('"--slot-attempt-id",', reserve, "reserve"),
            ('"--slot-custody-locator",', reserve, "reserve"),
            ('"reason": "declared_slot_flag_count_mismatch",', reserve, "reserve"),
            ('"--derivation-only",', writer, "writer"),
            ('"--derivation-only requires --session-id, --slot, and "', writer, "writer"),
            (
                'help="exact predeclared slot name to capture, from the'
                " session's list\",",
                writer,
                "writer",
            ),
        ):
            with self.subTest(anchor=anchor):
                # Quoted in the header …
                self.assertIn(anchor, source)
                # … and still present in the file the header names.
                self.assertIn(anchor, target, name)
        # The claim behind the anchors: the chain's own flags are accepted by the
        # reservation's parser, and the mismatch refusal is reachable from it.
        self.assertIn("action=\"append\"", reserve)
        self.assertIn("--power-policy ac_high_power", source)

    def test_chain_forwards_its_argv_verbatim_into_the_reservation(self) -> None:
        """The wrapper's per-slot bindings reach the reservation only through "$@".

        Dropping the forwarding line makes the reservation refuse
        declared_slot_flag_count_mismatch mid-night
        (scripts/reserve_calibration_window_bracket.py:167-186), so the chain
        must pass through every argument it was given, in order, unaltered.
        """

        bindings = [
            flag
            for index in range(1, 13)
            for flag in (
                "--slot-attempt-id",
                f"fixture-session-d{index:02d}",
                "--slot-custody-locator",
                f"/tmp/runs/instrument_validation/fixture-session-d{index:02d}",
            )
        ]
        _result, calls, _log = self.run_chain(slots="1", argv=bindings)
        reservation = next(
            call
            for call in calls
            if call["name"] == "python3"
            and "reserve_calibration_window_bracket.py" in call["args"][0]
        )
        arguments = reservation["args"]
        start = arguments.index("--slot-attempt-id")
        self.assertEqual(arguments[start : start + len(bindings)], bindings)
        # Forwarded verbatim means nothing follows them but --execute.
        self.assertEqual(arguments[start + len(bindings) :], ["--execute"])

    def test_reservation_enforcing_readiness_binds_the_night_ledger(self) -> None:
        """Readiness now runs inside reservation; keep its ledger and head pin
        explicit so the check cannot silently target the CLI's default ledger.
        The process-boundary stub does not exercise Seat A's implementation.
        """
        _result, calls, _log = self.run_chain(slots="1")
        reservation = calls[0]["args"]
        self.assertIn("reserve_calibration_window_bracket.py", reservation[0])
        inputs = Path(reservation[reservation.index("--plan") + 1]).parent
        self.assertEqual(
            reservation[reservation.index("--ledger") + 1], str(inputs / "ledger.jsonl")
        )
        self.assertEqual(
            reservation[reservation.index("--head-pin") + 1], str(inputs / "head.json")
        )


def _grid(count: int, start: str, step: str) -> list[str]:
    """A corpus whose spread is set BEFORE any statistic is computed."""

    return [str(Decimal(start) + Decimal(step) * index) for index in range(count)]


class PrepareCandidateTest(unittest.TestCase):
    """One temporary Git repository per corpus shape, built once."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        cls.historical_preregistration = root / "preregistration_before_revision_5.md"
        cls.historical_preregistration.write_text(
            PREREGISTRATION.read_text(encoding="utf-8").split("# Revision 5 (", 1)[0],
            encoding="utf-8",
        )
        cls.historical_preregistration_sha256 = hashlib.sha256(
            cls.historical_preregistration.read_bytes()
        ).hexdigest()
        # n = 20 retained, range 0.0114 > the 0.010818 floor, maximum 0.0314
        # below r6's level screen: the ordinary admit case, df 19 (ODD).
        cls.wide = build_derivation_ledger(root / "wide", [Slot(v) for v in _grid(20, "0.0200", "0.0006")],
                                           verdict_records=True)
        # 17 retained: 17 valid-and-resolved, two ordinary-invalid, one valid
        # row the replay refuses.  df 16 (EVEN).
        seventeen = [Slot(v) for v in _grid(17, "0.0200", "0.0007")]
        seventeen.append(Slot("0.0250", disposition="ordinary-invalid"))
        seventeen.append(Slot("0.0251", disposition="ordinary-invalid"))
        seventeen.append(Slot("0.0252", unresolved_detail="affine_clock_fit_empty"))
        cls.seventeen = build_derivation_ledger(root / "seventeen", seventeen)
        # A corpus so tight that its own Q99 falls below the 0.010818 screen
        # floor: S = 0.010818 and the predecessor ceiling 0.0101648... cannot
        # rescue S < C.
        cls.tight = build_derivation_ledger(root / "tight", [Slot(v) for v in _grid(20, "0.0250", "0.0000005")])
        # Two retained members above r6's level screen 0.032898493715362.
        challenged = [Slot(v) for v in _grid(18, "0.0200", "0.0006")]
        challenged.extend([Slot("0.0330"), Slot("0.0340")])
        cls.challenged = build_derivation_ledger(root / "challenged", challenged)
        # A bimodal corpus: range 0.0100 is BELOW the 0.010818 floor (so the
        # floor wins the screen) while the spread keeps Q99 well above it (so
        # the ceiling still clears the screen and the candidate emits).
        cls.floored = build_derivation_ledger(
            root / "floored",
            [Slot("0.0200") for _ in range(10)] + [Slot("0.0300") for _ in range(10)],
        )
        # A bracket-kind session may never serve as a derivation registration.
        cls.bracket = build_derivation_ledger(
            root / "bracket",
            [Slot("0.0200"), Slot("0.0300")],
            session_kind=SESSION_KIND_BRACKET,
        )
        # A valid row whose replay refused for a mechanism nobody registered.
        unregistered = [Slot(v) for v in _grid(19, "0.0200", "0.0006")]
        unregistered.append(Slot("0.0300", unresolved_detail="numeric_padding_insufficient"))
        cls.unregistered = build_derivation_ledger(root / "unregistered", unregistered)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def setUp(self) -> None:
        self.out_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.out_dir.cleanup)
        self.out = Path(self.out_dir.name) / "candidate.json"

    def run_issuer(self, fixture: dict[str, Path], *extra: str, omit_d125: bool = False) -> int:
        """Run the command and keep its printed reason for assertion."""

        argv = [
            "prepare-candidate",
            "--ledger", str(fixture["ledger"]),
            "--head-pin", str(fixture["pin"]),
            "--repo-root", str(fixture["root"]),
            "--preregistration", str(self.historical_preregistration),
            "--predecessor-acceptance", str(R6),
            "--registration-session-id", SESSION,
            "--preregistration-sha256", self.historical_preregistration_sha256,
            "--out", str(self.out),
        ]
        # Every fixture but the shape tests is ONE session of N slots, so the
        # two shape rulings are supplied here; the shape refusals get their own
        # tests, which omit them.
        if "--nights-ruling" not in extra:
            argv += ["--nights-ruling", "fixture: single-session shape"]
        if "--slot-count-ruling" not in extra:
            argv += ["--slot-count-ruling", "fixture: N-slot shape"]
        if not omit_d125:
            argv += ["--d125-ruling", D125_REFERENCE]
        stream = io.StringIO()
        with redirect_stdout(stream), mock.patch.object(issuer, "REVISION_FIVE_EPOCH", {}):
            code = issuer.main(argv + list(extra))
        self.printed = stream.getvalue()
        return code

    def assert_refused(self, code: int, reason: str) -> None:
        """A refusal is its REASON, not merely a non-zero code.

        Asserting the code alone lets an upstream fence stand in for the clause
        under test, which is exactly the masking the isolation rule forbids.
        """

        self.assertEqual(code, 3)
        self.assertIn(reason, self.printed)
        self.assertFalse(self.out.exists())

    def payload(self) -> dict:
        return json.loads(self.out.read_text(encoding="utf-8"))

    # ---- admit ---------------------------------------------------------

    def test_retained_corpus_at_the_floor_emits_a_not_issued_candidate(self) -> None:
        """ADMIT: n = 20 >= 19 passes the floor clause in `_prepare_candidate`."""

        self.assertEqual(self.run_issuer(self.wide), 0)
        payload = self.payload()
        self.assertEqual(payload["derivation_corpus"]["n"], 20)
        self.assertIs(payload["candidate_not_issued"], True)
        self.assertEqual(payload["issuance"]["status"], "candidate_not_issued")
        self.assertIs(payload["issuance"]["claim_eligible"], False)
        self.assertEqual(payload["ledger_cutoff"]["sequence"], 82)
        self.assertEqual(len(payload["prior_observation_set"]["epoch_catalog"]), 2)
        self.assertEqual(len(payload["prior_observation_set"]["observations"]), 20)
        self.assertEqual(
            set(payload["prospective_rederivation"]["triggers"]),
            issuer.rederivation_triggers(
                payload["registered_generation_row"]["corpus_doubling_trigger"]
            ),
        )
        self.assertEqual(len(payload["derivation_sha256"]), 64)

    # ---- the corpus-size floor (addendum A-2) ---------------------------

    def test_seventeen_member_corpus_refuses_without_the_ed_ruling(self) -> None:
        """`_prepare_candidate` floor clause: n = 17 < 19 and no --ed-ruling."""

        self.assert_refused(self.run_issuer(self.seventeen), "below the required floor 19")

    def test_seventeen_member_corpus_emits_with_the_ed_ruling(self) -> None:
        """The SAME corpus emits once Ed's written ruling lowers the floor."""

        self.assertEqual(
            self.run_issuer(
                self.seventeen,
                "--minimum-corpus-size", "17",
                "--ed-ruling", "Ed email 2026-09-10: n = 17 acceptable",
            ),
            0,
        )
        payload = self.payload()
        self.assertEqual(payload["derivation_corpus"]["n"], 17)
        self.assertEqual(
            payload["decimal_derivation"]["two_draw_prediction_derivation"][
                "degrees_of_freedom"
            ],
            16,
        )

    def test_lowering_the_floor_without_a_ruling_refuses_before_reading_the_ledger(self) -> None:
        """The --ed-ruling clause fires on a corpus that WOULD otherwise pass."""

        self.assert_refused(
            self.run_issuer(self.wide, "--minimum-corpus-size", "17"),
            "requires --ed-ruling",
        )

    def test_excluded_member_is_named_not_silently_dropped(self) -> None:
        """`_select_members` records the replay refusal with its mechanism."""

        self.run_issuer(self.seventeen, "--minimum-corpus-size", "17",
                        "--ed-ruling", "Ed email 2026-09-10")
        excluded = self.payload()["derivation_notes"]["excluded_members"]
        self.assertEqual(len(excluded), 1)
        self.assertEqual(excluded[0]["reason"], "affine_clock_fit_empty")
        self.assertEqual(
            set(excluded[0]),
            {"member_id", "manifest_sha256", "instrument_evidence_sha256", "reason"},
        )

    def test_unregistered_exclusion_mechanism_refuses(self) -> None:
        """`_select_members` never invents an exclusion class."""

        self.assert_refused(
            self.run_issuer(self.unregistered),
            "unregistered exclusion mechanism 'numeric_padding_insufficient'",
        )

    def test_primary_value_disagreeing_with_the_ledger_row_refuses(self) -> None:
        """`_select_members` cross-checks the bundle lexeme against the row."""

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        # A perturbation in the last place: everything downstream still
        # passes, so only the cross-check itself can refuse this input.
        rows[3] = Slot(rows[3].b_fiducial_s, evidence_lexeme="0.02180000001")
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "skew", rows)
            code = self.run_issuer(fixture)
        self.assert_refused(code, "does not match the ledger row's exact bound lexeme")

    def test_a_non_v3_anchor_is_not_an_anchor_v3_replay(self) -> None:
        """`anchor_v3_replay_outcome` refuses a resolved anchor of another method.

        The row is `valid` and its anchor says RESOLVED; only the method test
        can see that the resolution came from the superseded v2 estimator.
        """

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        rows[5] = Slot(
            rows[5].b_fiducial_s,
            anchor_method="powermetrics_native_second_censored_intersection_v1",
        )
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "v2anchor", rows)
            code = self.run_issuer(fixture)
        self.assert_refused(code, "unregistered exclusion mechanism 'anchor_method_not_v3'")

    # ---- the D-125 reference (ruling 46 V7) -----------------------------

    def test_missing_d125_ruling_refuses(self) -> None:
        """`_prepare_candidate` refuses to settle D-125 implicitly."""

        self.assert_refused(
            self.run_issuer(self.wide, omit_d125=True), "d125_ruling reference absent"
        )

    def test_the_d125_reference_is_recorded_on_the_row(self) -> None:
        self.run_issuer(self.wide)
        self.assertEqual(
            self.payload()["registered_generation_row"]["d125_ruling"], D125_REFERENCE
        )

    # ---- the ceiling relation (D-126 cl.3, addendum A-3) ----------------

    def test_screen_at_or_above_the_ceiling_refuses(self) -> None:
        """`successor_screen_exceeds_budget_ceiling`: Q99 below the floor."""

        self.assert_refused(
            self.run_issuer(self.tight), "successor_screen_exceeds_budget_ceiling"
        )

    def test_the_ceiling_is_the_max_of_predecessor_and_own_q99(self) -> None:
        """The emitted ceiling transcribes D-125 cl.2 exactly."""

        self.run_issuer(self.wide)
        row = self.payload()["registered_generation_row"]
        predecessor = Decimal(row["predecessor_ceiling_s"])
        own = Decimal(row["prediction_99_two_draw_s"])
        self.assertEqual(
            Decimal(row["operatives"]["maximum_budgetable_drift_s"]),
            max(predecessor, own),
        )
        self.assertEqual(
            predecessor,
            Decimal(
                json.loads(R6.read_text())["decimal_derivation"]["ratified_operatives"][
                    "maximum_budgetable_drift_s"
                ]
            ),
        )
        self.assertLess(
            Decimal(row["operatives"]["bracket_screen_s"]),
            Decimal(row["operatives"]["maximum_budgetable_drift_s"]),
        )

    # ---- the screen challenge (ruling 46 R-b) ---------------------------

    def test_two_members_over_the_prior_level_screen_refuse(self) -> None:
        """The screen-challenge clause halts issuance for Ed."""

        self.assert_refused(self.run_issuer(self.challenged), "screen challenge: 2 retained members")

    def test_one_member_over_the_prior_level_screen_is_recorded_and_admits(self) -> None:
        """One challenged member is a DIAGNOSTIC, never a membership edit."""

        one = [Slot(v) for v in _grid(19, "0.0200", "0.0006")]
        one.append(Slot("0.0330"))
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "one", one)
            self.assertEqual(self.run_issuer(fixture), 0)
        outcomes = self.payload()["derivation_notes"]["rule_outcomes"]
        self.assertEqual(outcomes["screen_challenge_member_count"], 1)
        self.assertEqual(len(self.payload()["derivation_corpus"]["members"]), 20)

    # ---- the registration (ruling 46 R-a A7) ----------------------------

    def test_bracket_kind_session_is_not_a_derivation_registration(self) -> None:
        """`_registration_observations` refuses a bracket-kind session."""

        self.assert_refused(
            self.run_issuer(self.bracket, "--minimum-corpus-size", "17", "--ed-ruling", "Ed"),
            "is kind 'bracket', not a derivation session",
        )

    # ---- the quantile implementation (both parities) --------------------

    def test_quantiles_reproduce_known_values_for_even_and_odd_df(self) -> None:
        """`student_t_quantile` on df 16 (r6's pins), 18 and 19."""

        cases = {
            (16, "0.975"): "2.11990529922125467446",
            (16, "0.995"): "2.92078162242509999197",
            (18, "0.975"): "2.10092204024103848806",
            (18, "0.995"): "2.87844047273860811781",
            (19, "0.975"): "2.09302405440830976918",
            (19, "0.995"): "2.86093460646497919208",
        }
        for (df, probability), expected in cases.items():
            with self.subTest(df=df, p=probability):
                value = issuer.student_t_quantile(probability, df)
                self.assertEqual(
                    str(+value.quantize(Decimal(1).scaleb(-20))), expected
                )

    def test_r6_predictions_are_reproduced_from_its_own_sd(self) -> None:
        """The two-draw rule is r6's, verbatim, including the binary64 step."""

        artifact = json.loads(R6.read_text())
        statistics = artifact["decimal_derivation"]["source_statistics"]
        sd = statistics["sample_sd_presentation_s"]["value"]
        self.assertEqual(
            issuer.two_draw_prediction_lexeme(issuer.student_t_quantile("0.975", 16), sd),
            statistics["prediction_95_two_draw_s"],
        )
        self.assertEqual(
            issuer.two_draw_prediction_lexeme(issuer.student_t_quantile("0.995", 16), sd),
            statistics["prediction_99_two_draw_s"],
        )

    def test_pi_constant_agrees_with_the_platform_double(self) -> None:
        """A gross typo in the odd-df Beta normalizer cannot travel.

        The real fence on the tail digits is the odd-df quantile test above: a
        wrong pi moves t(p, 19) in the fifteenth place and that test fails.
        """

        self.assertEqual(float(issuer._PI), math.pi)
        self.assertEqual(len(str(issuer._PI).split(".")[1]), 100)

    # ---- the candidate is not authority ---------------------------------

    def test_emitted_row_refuses_when_its_predecessor_ceiling_is_rebased(self) -> None:
        """The row's lineage fence is live, not decorative."""

        self.run_issuer(self.wide)
        row = self.registry_row()
        row["predecessor_ceiling_s"] = "0.0095"
        self.assertFalse(_registered_generation_row_is_complete(row))

    # ---- the screen rule, now registered by S3 --------------------------

    def registry_row(self) -> dict:
        """The emitted row in the exact shape the registration will take.

        `generation_row_for_registry` is the ONE home for the list-to-tuple
        conversion, and it lives on the EMITTING side: S3's fences are
        `isinstance(..., tuple)`, JSON has no tuple, and a row handed over
        unconverted is refused silently.  The transaction seat that writes
        `_D102_GENERATION_DERIVATIONS` calls this function; it does not
        re-derive the conversion.
        """

        return issuer.generation_row_for_registry(
            self.payload()["registered_generation_row"]
        )

    def assert_row_admitted(self, fixture: dict[str, Path]) -> dict:
        self.assertEqual(self.run_issuer(fixture), 0)
        row = self.registry_row()
        self.assertEqual(row["screen_rule"], issuer.SCREEN_RULE_FLOORED_RANGE_ENVELOPE)
        self.assertEqual(row["d125_ruling"], D125_REFERENCE)
        self.assertEqual(
            row["predecessor_acceptance_id"], "d079_calibration_acceptance_v2_n17_r6"
        )
        self.assertEqual(
            row["predecessor_ceiling_s"],
            _D102_GENERATION_DERIVATIONS["d079_calibration_acceptance_v2_n17_r6"][
                "operatives"
            ]["maximum_budgetable_drift_s"],
        )
        self.assertIsInstance(row["epoch_catalog_ids"], tuple)
        self.assertIsInstance(row["registration_session_ids"], tuple)
        self.assertTrue(_registered_generation_row_is_complete(row))
        return row

    def test_range_bound_corpus_row_is_admitted_alongside_r6(self) -> None:
        """The envelope row S3 now registers, range arm."""

        row = self.assert_row_admitted(self.wide)
        outcomes = self.payload()["derivation_notes"]["rule_outcomes"]
        self.assertIs(outcomes["screen_floor_bound"], False)
        self.assertEqual(row["operatives"]["bracket_screen_s"], outcomes["quantized_range_s"])

    def test_floor_bound_corpus_row_is_admitted_alongside_r6(self) -> None:
        """The same rule name, floor arm — the n = 19 norm, not the exotic case."""

        row = self.assert_row_admitted(self.floored)
        outcomes = self.payload()["derivation_notes"]["rule_outcomes"]
        self.assertIs(outcomes["screen_floor_bound"], True)
        self.assertEqual(row["operatives"]["bracket_screen_s"], "0.010818")

    def test_no_stale_seam_flag_or_warning_is_emitted(self) -> None:
        """The screen rule is registered now; the old warning must be gone."""

        self.run_issuer(self.wide)
        self.assertNotIn("SEAM", self.printed)
        self.assertNotIn(
            "screen_rule_registered_in_validator",
            json.dumps(self.payload()),
        )

    # ---- B1: the triggers are derived, never copied ---------------------

    def test_emitted_triggers_are_derived_from_the_emitted_row(self) -> None:
        """`prospective_rederivation.triggers` matches what the validator demands."""

        self.run_issuer(self.wide)
        payload = self.payload()
        row = payload["registered_generation_row"]
        self.assertEqual(row["corpus_doubling_trigger"], "corpus_doubles_from_20_to_40")
        self.assertEqual(
            set(payload["prospective_rederivation"]["triggers"]),
            issuer.rederivation_triggers(row["corpus_doubling_trigger"]),
        )
        # The predecessor's own trigger names the predecessor's corpus and must
        # NOT survive the copy that used to make this artifact unauthenticatable.
        self.assertNotIn(
            "corpus_doubles_from_17_to_34",
            payload["prospective_rederivation"]["triggers"],
        )

    def test_only_the_candidate_label_stops_the_candidate_authenticating(self) -> None:
        """The refusal REASON is `candidate_not_issued`, and nothing else.

        Flipping the three label fields (and registering the row and the id, as
        the D-138 transaction will) makes the production validator ADMIT the
        artifact.  Any other shape defect — a copied trigger, a wrong digest
        recipe, a missing block — shows up here as a still-refusing artifact.
        """

        self.run_issuer(self.wide)
        payload = self.payload()
        self.assertIsNone(load_calibration_acceptance_bound(self.out))
        issued = json.loads(json.dumps(payload))
        del issued["candidate_not_issued"]
        issued["artifact_role"] = "issued"
        # The whole `issuance` block is a candidate LABEL, `licence` included:
        # the transaction rewrites it rather than editing fields, so the
        # candidate's "these bytes license nothing" sentence cannot survive into
        # an issued artifact and contradict it.
        self.assertIn("licence", payload["issuance"])
        issued["issuance"] = {
            "status": "issued",
            "claim_eligible": True,
            "reason": payload["issuance"]["reason"],
        }
        self.assertNotIn("licence", issued["issuance"])
        issued["backfill_candidate"]["status"] = "issued"
        issued["backfill_candidate"]["production_issuance_blocked"] = False
        issued["derivation_sha256"] = issuer.derivation_sha256(issued)
        acceptance_id = issued["acceptance_id"]
        row = issuer.generation_row_for_registry(issued["registered_generation_row"])
        with mock.patch.dict(_D102_GENERATION_DERIVATIONS, {acceptance_id: row}), \
                mock.patch.dict(
                    ISSUED_ACCEPTANCE_REGISTRY,
                    {acceptance_id: {"path": self.out, "relative_path": str(self.out),
                                     "file_sha256": "0" * 64}},
                ):
            self.assertTrue(_valid_acceptance_bound(issued))

    # ---- B3: the realized df is proven before issuance ------------------

    def test_realized_df_carries_a_two_route_quantile_proof(self) -> None:
        """A df nobody pinned in a test still issues only with its own proof."""

        rows = [Slot(v) for v in _grid(22, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "df21", rows)
            self.assertEqual(self.run_issuer(fixture), 0)
        proof = self.payload()["decimal_derivation"]["quantile_proof"]
        self.assertEqual(proof["degrees_of_freedom"], 21)
        self.assertEqual(proof["probabilities"], ["0.975", "0.995"])
        self.assertEqual(proof["precision"], issuer.DECIMAL_WORK_PRECISION)
        for probability in ("0.975", "0.995"):
            self.assertGreaterEqual(
                proof["closed_form_agreement_digits"][probability],
                issuer.QUANTILE_PROOF_MINIMUM_AGREEMENT_DIGITS,
            )
            self.assertLess(
                Decimal(proof["forward_residuals"][probability]),
                issuer.QUANTILE_PROOF_MAXIMUM_FORWARD_RESIDUAL,
            )
        # df 21 is not in the set any test pins, which is the point.
        self.assertEqual(proof["quantiles"]["0.995"], "2.83135955802305001688")

    def test_a_disagreeing_independent_route_refuses(self) -> None:
        """`quantile_proof_failed`: no corpus issues on an unproven df."""

        def wrong(probability: str, degrees_of_freedom: int) -> Decimal:
            return issuer.student_t_quantile(probability, degrees_of_freedom) + 1
        with mock.patch.object(issuer, "student_t_quantile_closed_form", wrong):
            code = self.run_issuer(self.wide)
        self.assert_refused(code, "quantile_proof_failed")

    def test_a_failing_forward_check_refuses(self) -> None:
        """The other half of the proof is a fence too, not a printed number."""

        with mock.patch.object(
            issuer, "QUANTILE_PROOF_MAXIMUM_FORWARD_RESIDUAL", Decimal(0)
        ):
            code = self.run_issuer(self.wide)
        self.assert_refused(code, "quantile_proof_failed")

    def test_the_closed_form_route_reproduces_r6_and_both_parities(self) -> None:
        """The independent route is independently right, not merely agreeing."""

        cases = {
            (16, "0.995"): "2.92078162242509999197",
            (18, "0.995"): "2.87844047273860811781",
            (19, "0.975"): "2.09302405440830976918",
        }
        for (df, probability), expected in cases.items():
            with self.subTest(df=df, p=probability):
                value = issuer.student_t_quantile_closed_form(probability, df)
                self.assertEqual(
                    str(+value.quantize(Decimal(1).scaleb(-20))), expected
                )

    # ---- SF1: the custody-hash clause -----------------------------------

    def test_a_manifest_edited_after_finalization_refuses(self) -> None:
        """`_read_member_evidence` authenticates bundle bytes against the row."""

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "tampered", rows)
            tamper_member_bundle(fixture, "derivation-night-1-d06", "manifest.json")
            code = self.run_issuer(fixture)
        self.assert_refused(
            code, "manifest.json does not match the ledger row"
        )

    # ---- SF2: addendum A-7 ----------------------------------------------

    def test_a_valid_same_epoch_row_outside_the_registration_refuses(self) -> None:
        """A-7: it is neither absorbed nor ignored; issuance stops."""

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(
                Path(tmp) / "foreign", rows,
                second_session=("derivation-night-foreign", [Slot("0.0260")]),
            )
            code = self.run_issuer(fixture)
        self.assert_refused(code, "valid same-epoch observations outside this registration")

    # ---- SF3: what the input seal covers --------------------------------

    def test_the_input_seal_covers_every_derivation_input(self) -> None:
        """Rewriting any input moves `derivation_input_sha256`."""

        self.run_issuer(self.wide)
        payload = self.payload()
        baseline = payload["derivation_input_sha256"]
        self.assertEqual(issuer.derivation_input_sha256(payload), baseline)
        rewrites = {
            "identity epoch": lambda p: p["identity_epoch"].__setitem__("os_build", "26A1"),
            "ledger cutoff": lambda p: p["ledger_cutoff"].__setitem__("head_digest", "9" * 64),
            "predecessor id": lambda p: p["registered_generation_row"].__setitem__(
                "predecessor_acceptance_id", "d079_calibration_acceptance_v2_n19"
            ),
            "quantile proof": lambda p: p["decimal_derivation"]["quantile_proof"].__setitem__(
                "degrees_of_freedom", 99
            ),
            "member lexeme": lambda p: p["derivation_corpus"]["members"][0].__setitem__(
                "b_fiducial_s", "0.0201"
            ),
            "operative screen": lambda p: p["decimal_derivation"]["ratified_operatives"]
            .__setitem__("bracket_screen_s", "0.011401"),
        }
        for label, rewrite in rewrites.items():
            with self.subTest(input=label):
                mutated = json.loads(json.dumps(payload))
                rewrite(mutated)
                self.assertNotEqual(issuer.derivation_input_sha256(mutated), baseline)
        # Prose and the candidate label stay OUT, deliberately.
        unchanged = json.loads(json.dumps(payload))
        unchanged["derivation_notes"]["generation"] = "different prose"
        self.assertEqual(issuer.derivation_input_sha256(unchanged), baseline)

    def test_the_artifact_digest_uses_the_production_recipe(self) -> None:
        """`derivation_sha256` is what `_valid_acceptance_bound` recomputes."""

        self.run_issuer(self.wide)
        payload = self.payload()
        core = {k: v for k, v in payload.items() if k != "derivation_sha256"}
        self.assertEqual(payload["derivation_sha256"], _canonical_sha256(core))

    # ---- nits -----------------------------------------------------------

    def test_the_default_acceptance_id_names_the_realized_epoch(self) -> None:
        self.run_issuer(self.wide)
        self.assertEqual(
            self.payload()["acceptance_id"],
            "d079_calibration_acceptance_v2_n20_25g83_r1",
        )
        self.assertEqual(
            issuer.default_acceptance_id(19, {"os_build": "26A2"}),
            "d079_calibration_acceptance_v2_n19_26a2_r1",
        )

    def test_the_quantile_pins_its_own_precision(self) -> None:
        """Accuracy must not follow the caller's ambient Decimal context."""

        with localcontext() as context:
            context.prec = 15
            value = issuer.student_t_quantile("0.995", 19)
        self.assertEqual(
            str(+value.quantize(Decimal(1).scaleb(-20))), "2.86093460646497919208"
        )

    def test_the_two_draw_rule_string_matches_r6(self) -> None:
        """The rule string is sealed, so a paraphrase would move the digest."""

        self.assertEqual(
            issuer.TWO_DRAW_PREDICTION_RULE,
            json.loads(R6.read_text())["decimal_derivation"][
                "two_draw_prediction_derivation"
            ]["rule"],
        )


    # ---- fix round 2 ----------------------------------------------------

    VALUE_LEXEME_FRAGMENTS = ("0.02", "0.03", "0.011", "0.010818", "corpus n")

    def assert_no_measured_value_leaked(self, text: str) -> None:
        """No member value, screen, ceiling or corpus count anywhere in output."""

        for fragment in self.VALUE_LEXEME_FRAGMENTS:
            self.assertNotIn(fragment, text)

    # 93 SF-1 blindness

    def test_an_open_registration_session_refuses_before_anything_is_computed(self) -> None:
        """`refuse_open_registration` gates every read of the corpus."""

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "open", rows, fill_slots=6)
            code = self.run_issuer(fixture)
        self.assert_refused(code, "is 'open', not terminal")
        self.assertIn("Blindness", self.printed)
        self.assert_no_measured_value_leaked(self.printed)

    def test_the_blindness_gate_is_isolated_from_the_ledger_refusal(self) -> None:
        """The gate is a clause of its own, not a by-product of the snapshot.

        The CLI path also carries `calibration_ledger_bracket_session_open`, so
        this exercises the clause directly against a snapshot that has NO
        refusal reason at all — the state the desk is in once the pin has been
        advanced between nights.
        """

        session = SimpleNamespace(
            session_id="s1", session_kind="derivation", state="open",
            declared_slots=("d01",),
        )
        snapshot = SimpleNamespace(
            bracket_session_by_id={"s1": session}, refusal_reasons=(),
        )
        with self.assertRaises(issuer.PrepareRefusal) as caught:
            issuer.refuse_open_registration(snapshot, ("s1",))
        self.assertIn("not terminal", caught.exception.reason)
        for state in issuer.TERMINAL_SESSION_STATES:
            with self.subTest(state=state):
                session.state = state
                issuer.refuse_open_registration(snapshot, ("s1",))

    # 93 SF-2 the only ruled departure is 17

    def test_only_seventeen_is_a_ruled_alternative_floor(self) -> None:
        """A ruling reference licenses n = 17, not any number the caller likes."""

        self.assert_refused(
            self.run_issuer(self.wide, "--minimum-corpus-size", "3", "--ed-ruling", "Ed"),
            "is not a ruled floor",
        )
        self.assert_refused(
            self.run_issuer(self.wide, "--minimum-corpus-size", "18", "--ed-ruling", "Ed"),
            "is not a ruled floor",
        )
        self.assert_refused(
            self.run_issuer(self.wide, "--minimum-corpus-size", "20", "--ed-ruling", "Ed"),
            "is not a ruled floor",
        )

    # 93 SF-4 pending or unresolved prefix rows

    def test_an_unresolved_prefix_row_refuses(self) -> None:
        """The pre-registration says refuse, not drop."""

        values = _grid(20, "0.0200", "0.0006")
        rows = [Slot(v) for v in values]
        rows[4] = Slot(values[4], disposition="abandoned")
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "unresolved", rows)
            code = self.run_issuer(fixture)
        self.assert_refused(code, "pending or unresolved attempts")

    # 91 + 93 SF-3 repo-relative member paths

    def test_member_source_directory_is_repo_relative_and_re_resolves(self) -> None:
        """Both consumers do `repo_root / member["source_directory"]`."""

        self.assertEqual(self.run_issuer(self.wide), 0)
        payload = self.payload()
        root = Path(self.wide["root"]).resolve()
        for member in payload["derivation_corpus"]["members"]:
            directory = member["source_directory"]
            self.assertFalse(Path(directory).is_absolute(), directory)
            resolved = (root / directory).resolve()
            self.assertTrue(resolved.is_dir(), resolved)
            self.assertEqual(resolved.name, member["member_id"])
        # r6's own members are stored the same way.
        self.assertFalse(
            Path(
                json.loads(R6.read_text())["derivation_corpus"]["members"][0][
                    "source_directory"
                ]
            ).is_absolute()
        )

    def test_custody_outside_the_repository_refuses(self) -> None:
        with self.assertRaises(issuer.PrepareRefusal):
            issuer._repo_relative_custody("/tmp/elsewhere/x", "a01", Path("/var/empty"))

    # 91 DF-1 the ceiling arithmetic, both operands, no CLI

    def test_the_ceiling_takes_whichever_operand_is_larger(self) -> None:
        """`max(predecessor, Q99)` — a collapse to EITHER operand must fail.

        The real predecessor (r6) has a ceiling below the screen floor, so the
        predecessor arm can never win through the CLI; these synthetic pairs
        exercise it directly.
        """

        cases = (
            ("predecessor wins", Decimal("0.02"), Decimal("0.014"), Decimal("0.02")),
            ("own Q99 wins", Decimal("0.0101"), Decimal("0.014"), Decimal("0.014")),
            ("equal", Decimal("0.014"), Decimal("0.014"), Decimal("0.014")),
        )
        for label, predecessor, own, expected in cases:
            with self.subTest(case=label):
                self.assertEqual(issuer.envelope_ceiling(predecessor, own), expected)
        self.assertEqual(
            issuer.envelope_screen(Decimal("0.0114"), Decimal("0.010818")),
            Decimal("0.0114"),
        )
        self.assertEqual(
            issuer.envelope_screen(Decimal("0.0100"), Decimal("0.010818")),
            Decimal("0.010818"),
        )

    # 93 SF-6 the registration dry run inside `check`

    def dry_run_output(self, fixture: dict[str, Path], *session_ids: str) -> tuple[int, str]:
        snapshot = load_calibration_ledger_snapshot(
            fixture["ledger"], fixture["pin"], require_committed_pin=True,
            verify_custody=False, mode="read_replay", repo_root=fixture["root"],
        )
        code, lines = issuer.registration_dry_run(
            snapshot, list(session_ids), preregistration_sha256=PREREGISTRATION_SHA256)
        return code, "\n".join(lines)

    def test_the_dry_run_reports_a_terminal_registration_as_admissible(self) -> None:
        code, text = self.dry_run_output(self.wide, SESSION)
        self.assertEqual(code, 0)
        self.assertIn("kind=derivation", text)
        self.assertIn("terminal=yes", text)
        self.assertIn("declared=20", text)
        self.assertIn("filled=20", text)
        self.assertIn("admissible for prepare-candidate: yes", text)

    def test_the_dry_run_reports_no_measured_value(self) -> None:
        """Blindness binds the dry run too — it is run BETWEEN nights."""

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "dryopen", rows, fill_slots=6)
            code, text = self.dry_run_output(fixture, SESSION)
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertIn("terminal=no", text)
        self.assertIn("admissible for prepare-candidate: no", text)
        self.assert_no_measured_value_leaked(text)

    def test_the_dry_run_names_exclusion_mechanisms_and_unresolved_rows(self) -> None:
        values = _grid(19, "0.0200", "0.0006")
        rows = [Slot(v) for v in values]
        rows.append(Slot("0.0260", unresolved_detail="affine_clock_fit_empty"))
        rows[2] = Slot(values[2], disposition="abandoned")
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "dryexcl", rows, verdict_records=True)
            code, text = self.dry_run_output(fixture, SESSION)
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertIn("affine_clock_fit_empty:1", text)
        # A COUNT, never the attempt ids.
        self.assertIn("prefix pending or unresolved rows: 1", text)
        self.assertNotIn("derivation-night-1-d03", text)
        self.assertIn("admissible for prepare-candidate: no", text)

    def test_check_output_is_unchanged_when_no_registration_is_named(self) -> None:
        """`--session-ids` only ever APPENDS to the epoch watch."""

        def run(*extra: str) -> str:
            stream = io.StringIO()
            args = issuer.build_parser().parse_args(
                ["check", "--ledger", str(self.wide["ledger"]),
                 "--head-pin", str(self.wide["pin"]),
                 "--acceptance", str(R6), *extra]
            )
            with redirect_stdout(stream):
                issuer.check(args)
            return stream.getvalue()

        baseline = run()
        self.assertEqual(baseline, run("--session-ids", ""))
        self.assertNotIn(issuer.DRY_RUN_HEADER, baseline)
        with_registration = run("--session-ids", SESSION)
        self.assertTrue(with_registration.startswith(baseline))
        self.assertIn(issuer.DRY_RUN_HEADER, with_registration)

    # 93 SF-7 the tool describes itself truthfully

    def test_the_module_docstring_describes_both_subcommands_truthfully(self) -> None:
        """First-use test: every claim in the help text is checkable here."""

        text = issuer.__doc__ or ""
        self.assertNotIn("reserved for S4", text)
        self.assertIn("`check` is READ-ONLY", text)
        self.assertIn("For historical revisions", text)
        self.assertIn("first writes the blind campaign R9 record", text)
        self.assertIn("no default destination", text)
        self.assertIn("candidate_not_issued", text)
        self.assertIn("D-138 transaction", text)
        for reason in ("terminal", "--d125-ruling", "--ed-ruling", "pending or unresolved",
                       "outside the registration", "quantile proof", "budget ceiling"):
            with self.subTest(reason=reason):
                self.assertIn(reason, text)
        # argparse rewraps the docstring, so normalise before matching.
        parser = issuer.build_parser()
        self.assertIn(
            "first writes the blind campaign R9 record", " ".join(parser.format_help().split())
        )

    # 93 wording: the selection string says what the code does

    def test_the_selection_string_describes_a_read_not_a_re_derivation(self) -> None:
        self.run_issuer(self.wide)
        selection = self.payload()["derivation_corpus"]["selection"]
        self.assertIn("stored anchor-v3 record", selection)
        self.assertIn("authenticated against its ledger row", selection)
        self.assertIn("no value is re-derived here", selection)

    # 91 nits

    def test_the_predecessor_note_identifies_it_by_bytes(self) -> None:
        self.run_issuer(self.wide)
        note = self.payload()["derivation_notes"]["predecessor"]
        self.assertEqual(
            note["file_sha256"], hashlib.sha256(R6.read_bytes()).hexdigest()
        )
        self.assertEqual(
            note["derivation_sha256"], json.loads(R6.read_text())["derivation_sha256"]
        )

    # 93 SF-5 the proof bounds say whose they are

    def test_the_quantile_proof_records_where_its_bounds_came_from(self) -> None:
        self.run_issuer(self.wide)
        proof = self.payload()["decimal_derivation"]["quantile_proof"]
        self.assertIn("issuer-declared bounds", proof["bounds_origin"])
        self.assertIn(
            "stated in the pre-registration's quantile-proof clause",
            proof["bounds_origin"],
        )
        self.assertIn("1e-30", proof["bounds_origin"])
        self.assertIn("30 significant digits", proof["bounds_origin"])
        # It is inside the seal, so the bounds cannot be edited quietly.
        mutated = json.loads(json.dumps(self.payload()))
        mutated["decimal_derivation"]["quantile_proof"]["bounds_origin"] = "whatever"
        self.assertNotEqual(
            issuer.derivation_input_sha256(mutated),
            self.payload()["derivation_input_sha256"],
        )


    # ---- fix round 3 ----------------------------------------------------

    def test_the_candidate_states_its_licence_in_words(self) -> None:
        """SF-8: a reader can act on the label without decoding a boolean.

        The sentence sits inside the sealed artifact, so `derivation_sha256`
        covers it and it cannot be edited away silently.  It is a
        candidate-LABEL field: the D-138 transaction rewrites the whole
        `issuance` block when it issues (see
        `test_only_the_candidate_label_stops_the_candidate_authenticating`),
        and that test still ADMITS the artifact with this key present.
        """

        self.assertEqual(self.run_issuer(self.wide), 0)
        payload = self.payload()
        self.assertEqual(
            payload["issuance"]["licence"],
            "These bytes license nothing: no measurement window, no claim, no "
            "threshold. No tool may load them as authority; the production "
            "loader refuses them by artifact_role.",
        )
        # Sealed: inside `derivation_sha256`, outside `derivation_input_sha256`
        # (prose is deliberately outside the input seal).
        mutated = json.loads(json.dumps(payload))
        mutated["issuance"]["licence"] = "these bytes license everything"
        core = {k: v for k, v in mutated.items() if k != "derivation_sha256"}
        self.assertNotEqual(payload["derivation_sha256"], _canonical_sha256(core))
        self.assertEqual(
            issuer.derivation_input_sha256(mutated),
            payload["derivation_input_sha256"],
        )
        # It says what the loader does, and the loader does it.
        self.assertIsNone(load_calibration_acceptance_bound(self.out))


    # ---- fix round 4 ----------------------------------------------------

    DRY_RUN_SESSION_PATTERN = re.compile(
        r"^(?P<id>[\w-]+): kind=(?P<kind>\w+) state=(?P<state>\w+) "
        r"terminal=(?P<terminal>yes|no) declared=(?P<declared>\d+) "
        r"filled=(?P<filled>\d+) valid=(?P<valid>\d+) "
        r"excluded=(?P<excluded>none|[\w:,]+)$"
    )

    # E-1: filled comes from the session record, not from published rows

    def test_the_dry_run_counts_filled_slots_on_an_open_session(self) -> None:
        """An open session publishes no observation; its progress still shows.

        `len(session.finalized_slots)` is a COUNT of the session record's own
        slots, so it reports 6 of 20 without anything reading a captured value.
        """

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "open6", rows, fill_slots=6)
            code, text = self.dry_run_output(fixture, SESSION)
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        match = self.DRY_RUN_SESSION_PATTERN.match(
            next(line for line in text.splitlines() if line.startswith(SESSION))
        )
        self.assertIsNotNone(match)
        self.assertEqual(match.group("declared"), "20")
        self.assertEqual(match.group("filled"), "6")
        self.assertEqual(match.group("valid"), "6")
        self.assertEqual(match.group("terminal"), "no")
        self.assert_no_measured_value_leaked(text)

    # E-2: the "aborted" arm of the terminal set, witnessed literally

    def test_an_aborted_session_is_terminal(self) -> None:
        """`window_exhausted` is the pre-registration's planned early close.

        Deliberately written against the literal state name rather than by
        iterating `TERMINAL_SESSION_STATES`, so removing `"aborted"` from that
        set fails here instead of quietly agreeing with itself.
        """

        rows = [Slot(v) for v in _grid(24, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(
                Path(tmp) / "aborted", rows, fill_slots=20,
                abort_reason="window_exhausted", verdict_records=True,
            )
            code, text = self.dry_run_output(fixture, SESSION)
            self.assertEqual(self.run_issuer(fixture), 0)
        self.assertEqual(code, 0)
        self.assertIn("state=aborted", text)
        self.assertIn("terminal=yes", text)
        self.assertIn("declared=24", text)
        self.assertIn("filled=20", text)
        # prepare-candidate proceeds past the blindness gate on it.
        self.assertEqual(self.payload()["derivation_corpus"]["n"], 20)

    # E-4: check's exit code when a registration is named

    def check_exit(self, fixture: dict[str, Path], *extra: str) -> tuple[int, str]:
        stream = io.StringIO()
        args = issuer.build_parser().parse_args(
            ["check", "--ledger", str(fixture["ledger"]),
             "--head-pin", str(fixture["pin"]), "--acceptance", str(R6),
             "--repo-root", str(fixture["root"]),
             "--preregistration", str(self.historical_preregistration),
             "--preregistration-sha256", self.historical_preregistration_sha256, *extra]
        )
        with redirect_stdout(stream):
            code = issuer.check(args)
        return code, stream.getvalue()

    def test_check_returns_the_registration_verdict_when_one_is_named(self) -> None:
        """The epoch has drifted — that is WHY a new corpus is being captured.

        So with `--session-ids` the exit code answers the question asked, and
        the epoch-watch table still prints in full above it.
        """

        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(
                Path(tmp) / "historical-watch", [Slot(v) for v in _grid(20, "0.0200", "0.0006")],
                verdict_records=True,
                preregistration_sha256=self.historical_preregistration_sha256,
            )
            code, text = self.check_exit(fixture, "--session-ids", SESSION)
        self.assertEqual(code, 0)
        self.assertIn("MISMATCH", text)
        self.assertIn("Desk epoch watch", text)
        self.assertIn("admissible for prepare-candidate: yes", text)

    def test_check_returns_a_distinct_code_for_an_inadmissible_registration(self) -> None:
        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "opencli", rows, fill_slots=6)
            code, text = self.check_exit(fixture, "--session-ids", SESSION)
        self.assertEqual(code, 5)
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertNotEqual(code, 3)
        self.assertIn("blocker:", text)
        self.assert_no_measured_value_leaked(text)

    # E-5: the terminal gate around the bundle reads

    def test_no_bundle_is_opened_for_an_open_session(self) -> None:
        """The `if terminal:` gate is structural, not reviewed.

        The reader is replaced with one that raises, so ANY path reaching a
        member's primary bytes for an open session fails this test.
        """

        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]

        def forbidden(observation):
            raise AssertionError(
                f"bundle read for {observation.attempt_id} before the session is terminal"
            )

        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "nogate", rows, fill_slots=6)
            with mock.patch.object(issuer, "_read_member_evidence", forbidden):
                code, text = self.dry_run_output(fixture, SESSION)
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertIn("filled=6", text)

    # E-6: every flag documents itself, and the prose passes the first-use test

    def test_every_flag_carries_a_help_string(self) -> None:
        parser = issuer.build_parser()
        subparsers = next(
            action for action in parser._actions
            if isinstance(action, argparse._SubParsersAction)
        )
        for name, sub in subparsers.choices.items():
            for action in sub._actions:
                if action.dest == "help":
                    continue
                with self.subTest(command=name, flag=action.dest):
                    self.assertTrue(action.help, action.dest)

    def test_the_docstring_glosses_every_term_of_art_at_first_use(self) -> None:
        """Each term is built before it does any work, or it is not used."""

        # Line wrapping is not meaning: collapse it before matching, so a term
        # broken across two lines still counts as used.
        text = " ".join((issuer.__doc__ or "").split())
        glossed = {
            "OPERATIVES": "the three numbers the acceptance actually governs",
            "BRACKET SCREEN": "the drift below which a measurement window passes",
            "BUDGET CEILING": "the largest drift the generation will ever budget",
            "LEVEL SCREEN": "above which a single capture is refused",
            "PRIOR-SET PREFIX": "the run of ledger rows at or below the cutoff",
            "QUANTILE PROOF": "checked two independent ways",
            "TRIGGER OBSERVATION": "would oblige the generation to be re-derived",
            "COLD SCIENCE GATE": "the fresh-eyes review",
            "D-138 transaction": "the single reviewed commit",
        }
        for term, gloss in glossed.items():
            with self.subTest(term=term):
                self.assertIn(term, text)
                self.assertIn(gloss, text)
                # The gloss must arrive at or before the term's first use.
                self.assertLess(text.index(term), text.index(gloss) + len(gloss))
        for decision in ("D-102", "D-109", "D-125", "D-126"):
            with self.subTest(decision=decision):
                self.assertIn(decision + " ", text)

    # E-7: the dry run's lines match a fixed template

    def test_every_dry_run_line_matches_the_fixed_template(self) -> None:
        """Only integers and enum words vary — nothing free-form can appear."""

        values = _grid(19, "0.0200", "0.0006")
        rows = [Slot(v) for v in values]
        rows.append(Slot("0.0260", unresolved_detail="affine_clock_fit_empty"))
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "template", rows, verdict_records=True)
            _, text = self.dry_run_output(fixture, SESSION, "absent-session")
        lines = text.splitlines()
        self.assertEqual(lines[0], "")
        self.assertEqual(lines[1], issuer.DRY_RUN_HEADER)
        self.assertEqual(lines[2], f"{SESSION}: battery=pass recorded=pass")
        self.assertIsNotNone(self.DRY_RUN_SESSION_PATTERN.match(lines[3]))
        self.assertEqual(lines[4], "absent-session: absent")
        self.assertRegex(lines[5], r"^prefix pending or unresolved rows: \d+$")
        self.assertRegex(
            lines[6], r"^registration admissible for prepare-candidate: (yes|no)$"
        )
        for line in lines[7:]:
            self.assertRegex(line, r"^  blocker: .+$")
        self.assert_no_measured_value_leaked(text)


    # ---- fix round 5 ----------------------------------------------------

    def test_a_third_identity_epoch_in_the_prefix_refuses(self) -> None:
        """A row that is neither the target's epoch nor the predecessor's.

        The catalog has exactly two entries, so labelling is a two-way choice;
        made with `else`, it would stamp a THIRD epoch's row with the
        predecessor's catalog id and every downstream check would agree with the
        lie.  The row here is `valid` and has a content id, so neither the
        addendum A-7 scan (which only sees TARGET-epoch rows) nor the
        pending/unresolved scan can refuse it — only the epoch guard can.
        """

        third_epoch = dict(TARGET_EPOCH)
        third_epoch["os_build"] = "25H01"
        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(
                Path(tmp) / "thirdepoch", rows,
                second_session=("derivation-night-other", [Slot("0.0260")]),
                second_session_epoch=third_epoch,
            )
            code = self.run_issuer(fixture)
        self.assert_refused(
            code,
            "prior set: attempt derivation-night-other-d01 carries an identity "
            "epoch that is neither the target's nor the predecessor's; not issued",
        )

    def test_the_epoch_catalog_stays_exactly_two_entries(self) -> None:
        """The guard exists so the catalog need not grow to stay honest."""

        self.assertEqual(self.run_issuer(self.wide), 0)
        catalog = self.payload()["prior_observation_set"]["epoch_catalog"]
        self.assertEqual(len(catalog), 2)
        epochs = list(catalog.values())
        self.assertIn(self.payload()["identity_epoch"], epochs)
        self.assertIn(json.loads(R6.read_text())["identity_epoch"], epochs)
        # Every prior-set row is labelled with one of the two, never by default.
        labels = {row["epoch_id"] for row in
                  self.payload()["prior_observation_set"]["observations"]}
        self.assertTrue(labels.issubset(set(catalog)))


    # ---- fix round 6 ----------------------------------------------------

    # B-1: the machine facts a change to which VOIDS the registration

    def test_the_preregistration_epoch_pins_are_parsed_from_the_text(self) -> None:
        os_build, powermetrics = issuer.preregistration_epoch_pins(
            PREREGISTRATION.read_text(encoding="utf-8")
        )
        self.assertEqual(os_build, "25G83")
        self.assertEqual(
            powermetrics,
            "b762e5bf7628e77d279012882c096e922633a47aa38bd5f05c0381cfb21330c5",
        )

    def test_an_absent_or_ambiguous_epoch_pin_refuses(self) -> None:
        """Absent and ambiguous are both failures; neither may be guessed past."""

        with self.assertRaises(issuer.PrepareRefusal) as absent:
            issuer.preregistration_epoch_pins("no pins here")
        self.assertIn("absent", absent.exception.reason)
        doubled = (
            "os_build: 25G83\nos_build: 25H01\n"
            "/usr/bin/powermetrics sha256 in force is " + "a" * 64
        )
        with self.assertRaises(issuer.PrepareRefusal) as ambiguous:
            issuer.preregistration_epoch_pins(doubled)
        self.assertIn("ambiguous", ambiguous.exception.reason)

    def test_a_registration_under_another_os_build_is_void(self) -> None:
        other = dict(TARGET_EPOCH)
        other["os_build"] = "25H01"
        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            # The registered session itself was captured under a later build:
            # the machine moved on mid-campaign, which voids the registration.
            fixture = build_derivation_ledger(
                Path(tmp) / "osbuild", rows, session_epoch=other,
            )
            code = self.run_issuer(fixture)
        self.assert_refused(code, "is not the pre-registered '25G83'")

    def test_a_registration_under_another_powermetrics_binary_is_void(self) -> None:
        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        rotated = dict(build_module.T1_BINDINGS)
        rotated["powermetrics_sha256"] = "c" * 64
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(
                Path(tmp) / "rotated", rows, t1_bindings=rotated,
            )
            code = self.run_issuer(fixture)
        self.assert_refused(code, "is not the pre-registered b762e5bf")

    def test_check_compares_the_preregistered_binary_only_when_asked(self) -> None:
        """Byte-identical without `--preregistration`; one line with it."""

        def run(*extra: str) -> str:
            stream = io.StringIO()
            args = issuer.build_parser().parse_args(
                ["check", "--ledger", str(self.wide["ledger"]),
                 "--head-pin", str(self.wide["pin"]),
                 "--acceptance", str(R6), *extra]
            )
            with redirect_stdout(stream):
                issuer.check(args)
            return stream.getvalue()

        # The machine is MOCKED both ways so the property holds on CI and on a
        # clone with no sampler binary, not only on the capturing machine: with
        # the flag the output is the watch's own bytes plus appended lines --
        # on a match AND on a mismatch, where the verdict changes the rc only.
        registered = "b762e5bf7628e77d279012882c096e922633a47aa38bd5f05c0381cfb21330c5"
        for observed_sha, expect_match in ((registered, True), ("0" * 64, False)):
            with self.subTest(match=expect_match):
                observed = {
                    "os_build": "25G83", "hardware_model": "Mac15,9",
                    "powermetrics_sha256": observed_sha, "mlx_version": "0.0.0",
                }
                with mock.patch.object(issuer, "observe_machine", return_value=observed):
                    baseline = run()
                    self.assertNotIn("pre-registered powermetrics", baseline)
                    with_pin = run("--preregistration", str(PREREGISTRATION))
                self.assertTrue(with_pin.startswith(baseline), with_pin)
                self.assertIn(f"pre-registered powermetrics sha256 {registered}: ", with_pin)
                self.assertEqual(
                    "MISMATCH" in with_pin.split("pre-registered powermetrics sha256")[1],
                    not expect_match,
                )

    def test_the_ruled_alternative_floor_has_one_home(self) -> None:
        """The issuer's only licensed departure equals the validator's hard bound by IMPORT, not by a matching literal."""

        from joulewise import calibration_bracketing

        self.assertEqual(issuer.RULED_ALTERNATIVE_CORPUS_SIZE, calibration_bracketing.ENVELOPE_MINIMUM_CORPUS_N)
        source = Path(issuer.__file__).read_text(encoding="utf-8")
        self.assertIn("RULED_ALTERNATIVE_CORPUS_SIZE = ENVELOPE_MINIMUM_CORPUS_N", source)
        self.assertNotIn("RULED_ALTERNATIVE_CORPUS_SIZE = 17", source)

    # B-2: the corpus is bound to the pre-registered shape

    def test_a_registration_of_other_than_three_nights_refuses(self) -> None:
        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "onenight", rows)
            code = self.run_issuer(fixture, "--nights-ruling", "")
        self.assert_refused(code, "registration names 1 sessions, not the pre-registered 3")

    def test_a_night_declaring_other_than_twelve_slots_refuses(self) -> None:
        rows = [Slot(v) for v in _grid(20, "0.0200", "0.0006")]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(Path(tmp) / "slots", rows)
            code = self.run_issuer(fixture, "--slot-count-ruling", "")
        self.assert_refused(
            code, "declared 20 slots, not the pre-registered 12"
        )

    def test_the_pre_registered_shape_needs_no_ruling(self) -> None:
        """Three nights of twelve slots emit with neither departure flag."""

        nights = [
            ("derivation-night-1", [Slot(v) for v in _grid(12, "0.0200", "0.0009")]),
            ("derivation-night-2", [Slot(v) for v in _grid(12, "0.0212", "0.0009")]),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(
                Path(tmp) / "shape", nights[0][1], second_session=nights[1],
            )
            argv = [
                "prepare-candidate",
                "--ledger", str(fixture["ledger"]), "--head-pin", str(fixture["pin"]),
                "--repo-root", str(fixture["root"]),
                "--preregistration", str(self.historical_preregistration),
                "--preregistration-sha256", self.historical_preregistration_sha256,
                "--predecessor-acceptance", str(R6),
                "--registration-session-id", "derivation-night-1",
                "--registration-session-id", "derivation-night-2",
                "--d125-ruling", D125_REFERENCE,
                "--out", str(self.out),
            ]
            stream = io.StringIO()
            with redirect_stdout(stream), mock.patch.object(issuer, "REVISION_FIVE_EPOCH", {}):
                code = issuer.main(argv)
            self.printed = stream.getvalue()
        # Two nights, so the night-count fence fires and the SLOT fence does not:
        # both sessions declare exactly 12, with no --slot-count-ruling given.
        self.assert_refused(code, "registration names 2 sessions")
        self.assertNotIn("declared", self.printed)

    # B-3: the pre-registration text is pinned

    def test_a_changed_preregistration_refuses(self) -> None:
        self.assert_refused(
            self.run_issuer(self.wide, "--preregistration-sha256", "d" * 64),
            "does not match the pinned",
        )

    def test_the_preregistration_pin_is_required(self) -> None:
        argv = ["prepare-candidate", "--preregistration", str(PREREGISTRATION),
                "--out", str(self.out)]
        with self.assertRaises(SystemExit):
            with redirect_stderr(io.StringIO()):
                issuer.build_parser().parse_args(argv)

    # the level screen is read, not restated

    def test_the_level_screen_threshold_comes_from_the_predecessor(self) -> None:
        self.assertEqual(self.run_issuer(self.wide), 0)
        outcomes = self.payload()["derivation_notes"]["rule_outcomes"]
        self.assertEqual(
            outcomes["screen_challenge_threshold_s"],
            json.loads(R6.read_text())["decimal_derivation"]["ratified_operatives"][
                "preflight_level_screen_s"
            ],
        )
        self.assertFalse(
            hasattr(issuer, "R6_PREFLIGHT_LEVEL_SCREEN_S"),
            "the level screen must have one home: the predecessor artifact",
        )

    def test_the_a4_diagnostic_is_checked_against_the_predecessor(self) -> None:
        """The ruled literal must still describe the predecessor's own corpus."""

        statistics = json.loads(R6.read_text())["decimal_derivation"][
            "source_statistics"
        ]
        with localcontext() as context:
            context.prec = issuer.DECIMAL_WORK_PRECISION
            recomputed = Decimal(statistics["maximum_s"]) + Decimal(
                statistics["range_s"]
            )
        self.assertEqual(recomputed, issuer.R6_MAXIMUM_PLUS_RANGE_S)
        with mock.patch.object(
            issuer, "R6_MAXIMUM_PLUS_RANGE_S", Decimal("0.0426220830041564")
        ):
            code = self.run_issuer(self.wide)
        self.assert_refused(code, "does not equal the ruled diagnostic")

    def test_the_docstring_states_the_binary64_prediction_step(self) -> None:
        text = " ".join((issuer.__doc__ or "").split())
        self.assertIn("evaluated in BINARY64", text)
        self.assertIn("shortest decimal that reads back as the same double", text)

    def test_the_derivation_digest_docstring_names_symbols_not_line_numbers(self) -> None:
        doc = issuer.derivation_sha256.__doc__ or ""
        self.assertIn("_canonical_sha256", doc)
        self.assertNotRegex(doc, r"`:\d+`")


    # ---- fix round 7 ----------------------------------------------------

    def test_a_repeated_registration_session_refuses(self) -> None:
        """Three flags naming one night are not three nights.

        The three-nights fence counted flag REPETITIONS, so repeating one id
        satisfied it while the ledger held a single session.  The repetition is
        refused on its own terms — a registration naming the same night twice is
        malformed whatever the count fence would have said.
        """

        code = self.run_issuer(
            self.wide,
            "--registration-session-id", SESSION,
            "--registration-session-id", SESSION,
            "--nights-ruling", "",
        )
        self.assert_refused(
            code, f"registration names a session more than once: {SESSION}"
        )

    def test_the_night_count_fence_counts_distinct_sessions(self) -> None:
        """With the repetition refusal disabled, the count still sees ONE night.

        The two checks must not depend on each other having run, or deleting
        either would silently restore the other's defect.  Disabling the
        repetition refusal is the only way to reach the count fence with
        duplicates, so it is disabled here — and the fence catches them.
        """

        with mock.patch.object(
            issuer, "refuse_repeated_sessions", lambda session_ids: None
        ):
            code = self.run_issuer(
                self.wide,
                "--registration-session-id", SESSION,
                "--registration-session-id", SESSION,
                "--nights-ruling", "",
            )
        self.assert_refused(code, "registration names 1 sessions, not the pre-registered 3")


RUNBOOK = Path(__file__).resolve().parents[1] / "docs/phase_2/derivation_night_runbook.md"


def runbook_dry_run_invocations() -> list[list[str]]:
    """Every fenced `issue_calibration_acceptance_generation.py check` command
    in the runbook that names sessions, as argv tokens (continuations joined)."""
    import shlex
    commands = []
    for block in re.findall(r"```zsh\n(.*?)```", RUNBOOK.read_text(encoding="utf-8"), re.S):
        for line in re.sub(r"\\\n\s*", " ", block).splitlines():
            if "issue_calibration_acceptance_generation.py check" in line and "--session-ids" in line:
                commands.append(shlex.split(line))
    return commands


class RunbookDryRunFlagsTests(unittest.TestCase):
    """Cold ruling BFG-D-PARSER-ESC-01 §5.3 (obligation R2-4), light tier."""

    def test_every_documented_dry_run_carries_both_registration_flags(self) -> None:
        commands = runbook_dry_run_invocations()
        self.assertEqual(len(commands), 4)  # §2.2, §2.2a step vii, §4.1, §4.1 replacement route
        for argv in commands:
            with self.subTest(argv=" ".join(argv)):
                self.assertIn("--preregistration", argv)
                self.assertIn("--preregistration-sha256", argv)
                self.assertEqual(argv[argv.index("--preregistration") + 1],
                                 "configs/calibration/preregistration_d079_epoch_25g83_rev1.md")
                self.assertEqual(argv[argv.index("--preregistration-sha256") + 1],
                                 "$PREREGISTRATION_SHA256")


class BatteryFloatRevisionFiveTests(unittest.TestCase):
    def test_terminal_uncommitted_pin_verdict_commit_and_three_cli_consumers(self) -> None:
        fixture = self.fresh("cli-order",
            ("W1", self.values), ("W2", self.values), recorded=False)
        fixture["pin"].write_text(json.dumps(json.loads(fixture["pin"].read_text()),
                                              sort_keys=True) + "\n")

        def cli(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(
                [sys.executable, str(ROOT / "scripts/issue_calibration_acceptance_generation.py"),
                 *args], cwd=fixture["root"], capture_output=True, text=True, check=False)

        for session_id in ("W1", "W2"):
            result = cli("battery-verdict", "--ledger", str(fixture["ledger"]),
                "--head-pin", str(fixture["pin"]), "--repo-root", str(fixture["root"]),
                "--session-id", session_id, "--preregistration", str(self.registration),
                "--preregistration-sha256", self.registration_sha)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        build_module._commit(fixture["root"], "pin and verdicts")
        check = cli("check", "--ledger", str(fixture["ledger"]),
            "--head-pin", str(fixture["pin"]), "--repo-root", str(fixture["root"]),
            "--preregistration", str(self.registration),
            "--preregistration-sha256", self.registration_sha,
            "--session-ids", "W1", "--session-ids", "W2")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        cadence = subprocess.run([
            sys.executable, str(ROOT / "scripts/calibration_cadence_report.py"),
            "--window", f"W={fixture['runs']}/instrument_validation/W1-*",
            "--calibration-ledger", str(fixture["ledger"]),
            "--head-pin", str(fixture["pin"]), "--session", "W=W1",
            "--preregistration-sha256", self.registration_sha],
            cwd=fixture["root"], capture_output=True, text=True, check=False)
        self.assertEqual(cadence.returncode, 0, cadence.stdout + cadence.stderr)
        candidate = self.root / "e2e-candidate.json"
        candidate.unlink(missing_ok=True)
        # This synthetic ledger has no eleven historical disposed rows from
        # the production registry. Patch only that fixture input while running
        # the real CLI parser and preparation path in a separate interpreter.
        fixture_entry = (
            f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
            "from scripts import issue_calibration_acceptance_generation as tool; "
            "tool._registered_dispositions = lambda: {}; "
            "raise SystemExit(tool.main(sys.argv[1:]))"
        )
        prepared = subprocess.run([sys.executable, "-c", fixture_entry,
            "prepare-candidate", "--ledger", str(fixture["ledger"]),
            "--head-pin", str(fixture["pin"]), "--repo-root", str(fixture["root"]),
            "--preregistration", str(self.registration),
            "--preregistration-sha256", self.registration_sha,
            "--predecessor-acceptance", str(ROOT / "configs/calibration/calibration_acceptance_d079_v2_n17_r7.json"),
            "--registration-session-id", "W1", "--registration-session-id", "W2",
            "--d125-ruling", D125_REFERENCE,
            "--out", str(candidate)], cwd=fixture["root"],
            capture_output=True, text=True, check=False)
        self.assertEqual(prepared.returncode, 0, prepared.stdout + prepared.stderr)

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.root = Path(cls._tmp.name)
        text = PREREGISTRATION.read_text(encoding="utf-8").split("# Revision 6 (", 1)[0]
        text = text.replace("<PR-L-MERGE-SHA>", "a" * 40)
        text = text.replace("<TEMPLATE-SHA256:night>", "b" * 64)
        text = text.replace("<TEMPLATE-SHA256:probe>", "c" * 64)
        cls.registration = cls.root / "sealed-revision-5.md"
        cls.registration.write_text(text, encoding="utf-8")
        cls.registration_sha = hashlib.sha256(cls.registration.read_bytes()).hexdigest()
        values = [Slot(v, native_frames=True) for v in _grid(12, "0.0300", "0.0010")]
        # The confounded window's B values are 0.999 s, far above
        # PLATEAU_INSET_S: if the issuer ever read one as a member, issuance
        # would refuse, so a clean issue proves they were never read.
        unreadable = [Slot("0.9990", native_frames=True)] * 11
        cls.values = values
        # Every window of these fixtures carries its committed harvest verdict
        # (obligations v1.1 §4.10 item 6), written under the sealed registration.
        recorded = {"verdict_records": True, "preregistration_sha256": cls.registration_sha}
        cls.recorded = recorded
        cls.fixture = build_derivation_ledger(
            cls.root / "confounded",
            [Slot("0.9990", battery_mode="charging", native_frames=True), *unreadable],
            session_id="W1", second_session=("W1-prime", values), third_session=("W2", values),
            **recorded,
        )
        cls.clean_fixture = build_derivation_ledger(
            cls.root / "clean", values, session_id="W1",
            second_session=("W1-prime", values), third_session=("W2", values), **recorded,
        )
        cls.missing_fixture = build_derivation_ledger(
            cls.root / "missing",
            [Slot("0.9990", battery_mode="missing", native_frames=True), *unreadable],
            session_id="W1", second_session=("W1-prime", values), third_session=("W2", values),
            **recorded,
        )
        cls.night_one_fixture = build_derivation_ledger(
            cls.root / "night-one", values, session_id="W1", **recorded,
        )
        cls._scenario_cache = {}
        cls.two_non_pass_fixture = build_derivation_ledger(
            cls.root / "two-non-pass",
            [Slot("0.9990", battery_mode="charging", native_frames=True), *unreadable],
            session_id="W1",
            second_session=("W1-prime", [Slot("0.0300", battery_mode="missing", native_frames=True), *values[1:]]),
            third_session=("W2", values), **recorded,
        )

    def prepare(self, fixture: dict[str, Path], *extra: str,
                registration: tuple[str, ...] = ("W1-prime", "W2"),
                tool: ModuleType = issuer) -> tuple[int, str, Path]:
        out = self.root / f"candidate-{self._testMethodName}.json"
        out.unlink(missing_ok=True)
        argv = [
            "prepare-candidate", "--ledger", str(fixture["ledger"]),
            "--head-pin", str(fixture["pin"]), "--repo-root", str(fixture["root"]),
            "--preregistration", str(self.registration),
            "--preregistration-sha256", self.registration_sha,
            "--predecessor-acceptance", str(ROOT / "configs/calibration/calibration_acceptance_d079_v2_n17_r7.json"),
            *(item for session_id in registration
              for item in ("--registration-session-id", session_id)),
            "--d125-ruling", D125_REFERENCE, "--out", str(out), *extra,
        ]
        stream = io.StringIO()
        with redirect_stdout(stream), mock.patch.object(tool, "_registered_dispositions", return_value={}):
            code = tool.main(argv)
        return code, stream.getvalue(), out

    def verdict(self, fixture: dict[str, Path], session_id: str, *,
                registration_sha: str | None = None) -> tuple[int, str]:
        """`battery-verdict` through `issuer.main` (obligations v1.1 §4.2)."""
        # Exercise harvest order: the authentic physical head pin is present
        # but has uncommitted bytes until the verdict is committed with it.
        fixture["pin"].write_text(json.dumps(json.loads(fixture["pin"].read_text()),
                                              sort_keys=True) + "\n")
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = issuer.main([
                "battery-verdict", "--ledger", str(fixture["ledger"]),
                "--head-pin", str(fixture["pin"]), "--repo-root", str(fixture["root"]),
                "--session-id", session_id, "--preregistration", str(self.registration),
                "--preregistration-sha256", registration_sha or self.registration_sha,
            ])
        return code, stream.getvalue()

    def fresh(self, name: str, *sessions: tuple[str, list], recorded: bool = True) -> dict[str, Path]:
        """A per-test fixture this test may mutate; ``sessions`` in ledger order."""
        (first_id, first), *rest = sessions
        extra = dict(zip(("second_session", "third_session"), rest))
        return build_derivation_ledger(
            self.root / f"{self._testMethodName}-{name}", first, session_id=first_id,
            **extra, verdict_records=recorded, preregistration_sha256=self.registration_sha,
        )

    def test_replacement_issues_without_reading_confounded_b_or_a7_refusal(self) -> None:
        code, printed, out = self.prepare(
            self.fixture, "--battery-confounded-session-id", "W1",
        )
        self.assertEqual(code, 0, printed)
        payload = json.loads(out.read_text())
        self.assertEqual(payload["derivation_notes"]["battery_confounded_sessions"][0]["session_id"], "W1")
        self.assertEqual(payload["derivation_notes"]["battery_confounded_sessions"][0]["status"],
                         "battery_float_confounded")
        self.assertNotIn("b_fiducial_s", json.dumps(payload["derivation_notes"]["battery_confounded_sessions"]))
        self.assertEqual(payload["registered_generation_row"]["registration_session_ids"][0], "W1-prime")
        [disclosed] = payload["derivation_notes"]["battery_confounded_sessions"]
        [failing] = disclosed["slots"]
        self.assertEqual(failing["slot"], "d01")
        self.assertEqual(failing["attempt_id"], "W1-d01")
        self.assertRegex(failing["pre_raw_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(failing["post_raw_sha256"], r"^[0-9a-f]{64}$")
        self.assertTrue(any("IsCharging" in reason for reason in failing["reasons"]))

    def test_confounded_session_named_as_registration_session_refuses(self) -> None:
        code, printed, out = self.prepare(self.fixture, registration=("W1", "W1-prime", "W2"))
        self.assertEqual(code, 3)
        self.assertIn("computed non-pass session omitted: W1", printed)
        self.assertFalse(out.exists())
        code, printed, out = self.prepare(
            self.fixture, "--battery-confounded-session-id", "W1",
            registration=("W1", "W1-prime", "W2"),
        )
        self.assertEqual(code, 3)
        self.assertIn("session named both", printed)
        self.assertFalse(out.exists())

    def test_evidence_missing_is_excluded_identically_and_a_second_non_pass_window_stops(self) -> None:
        code, printed, out = self.prepare(
            self.missing_fixture, "--battery-confounded-session-id", "W1",
        )
        self.assertEqual(code, 0, printed)
        [disclosed] = json.loads(out.read_text())["derivation_notes"]["battery_confounded_sessions"]
        self.assertEqual(disclosed["status"], "battery_float_evidence_missing")
        code, printed, out = self.prepare(self.missing_fixture)
        self.assertEqual(code, 3)
        self.assertIn("computed non-pass session omitted: W1", printed)
        code, printed, out = self.prepare(
            self.two_non_pass_fixture,
            "--battery-confounded-session-id", "W1",
            "--battery-confounded-session-id", "W1-prime",
            registration=("W2",),
        )
        self.assertEqual(code, 3)
        self.assertIn("more than one battery-float non-pass window", printed)
        self.assertFalse(out.exists())

    def test_omission_clean_declaration_and_overlap_refuse(self) -> None:
        code, printed, _ = self.prepare(self.fixture)
        self.assertEqual(code, 3)
        self.assertIn("computed non-pass session omitted: W1", printed)
        code, printed, _ = self.prepare(self.clean_fixture, "--battery-confounded-session-id", "W1")
        self.assertEqual(code, 3)
        self.assertIn("clean session declared confounded", printed)
        code, printed, _ = self.prepare(self.fixture, "--battery-confounded-session-id", "W1-prime")
        self.assertEqual(code, 3)
        self.assertIn("session named both", printed)

    def test_confounded_dry_run_counts_none_and_tampered_raw_is_missing(self) -> None:
        snapshot = load_calibration_ledger_snapshot(
            self.fixture["ledger"], self.fixture["pin"],
            require_committed_pin=True, verify_custody=False,
            mode="read_replay", repo_root=self.fixture["root"],
        )
        code, lines = issuer.registration_dry_run(
            snapshot, ["W1"], preregistration_sha256=self.registration_sha)
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertIn("W1: battery=confounded recorded=confounded", lines)
        self.assertTrue(any("valid=0" in line for line in lines))
        with tempfile.TemporaryDirectory() as tmp:
            fixture = build_derivation_ledger(
                Path(tmp) / "tampered", [Slot("0.03")], session_id="W1",
            )
            raw = fixture["runs"] / "instrument_validation/W1-d01/raw/battery_float.pre.ioreg"
            raw.write_bytes(raw.read_bytes() + b"tampered")
            snapshot = load_calibration_ledger_snapshot(
                fixture["ledger"], fixture["pin"], require_committed_pin=True,
                verify_custody=False, mode="read_replay", repo_root=fixture["root"],
            )
            # Obligations v1.1 §4.10 item 4 / A10: a custody failure, not a verdict.
            with self.assertRaisesRegex(issuer.battery_float.BatteryVerdictRefusal,
                                        r"^battery-float custody failure for W1: d01/pre expected ") as caught:
                issuer.battery_float.authenticate_committed_verdict(
                    fixture["root"], session=snapshot.bracket_session_by_id["W1"],
                    preregistration_sha256=self.registration_sha)
            self.assertEqual(caught.exception.code, "custody_failure")
            self.assertIsInstance(caught.exception.__cause__, issuer.battery_float.CustodyFailure)

    # ---- obligations v1.1 §4.10 item 2: the `battery-verdict` subcommand ----

    def test_battery_verdict_writes_one_record_once_and_prints_one_line(self) -> None:
        fixture = self.fresh("w", ("W1", self.values), recorded=False)
        code, printed = self.verdict(fixture, "W1")
        self.assertEqual((code, printed), (0, "W1: battery=pass\n"))
        self.assertNotIn("b_fiducial_s", printed)
        path = fixture["root"] / "configs/calibration/battery_float_verdicts/W1.json"
        record = json.loads(path.read_text())
        self.assertEqual(set(record), {
            "schema", "policy_id", "session_id", "session_kind", "session_state",
            "identity_epoch", "preregistration_sha256", "ledger_head", "computed_wall_time_s",
            "tool_commit", "battery_float_module_sha256", "status", "slots"})
        self.assertEqual((record["schema"], record["policy_id"], record["session_id"], record["status"]),
                         ("joulewise.battery_float_verdict.v1", "bfg-01", "W1", "pass"))
        self.assertEqual(record["identity_epoch"], TARGET_EPOCH)
        self.assertEqual(record["preregistration_sha256"], self.registration_sha)
        self.assertRegex(record["tool_commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(record["battery_float_module_sha256"], hashlib.sha256(
            (fixture["root"] / "joulewise/battery_float.py").read_bytes()).hexdigest())
        self.assertEqual(len(record["slots"]), 12)
        self.assertEqual(set(record["slots"][0]), {
            "slot", "attempt_id", "verdict", "reasons", "pre_raw_sha256", "post_raw_sha256",
            "pre_update_age_s", "post_update_age_s", "delta_q_mah", "instrument_evidence_sha256"})
        self.assertNotIn("b_fiducial_s", path.read_text())
        before = path.read_bytes()
        code, printed = self.verdict(fixture, "W1")
        self.assertEqual((code, printed), (3, "REFUSED: record exists\n"))
        self.assertEqual(path.read_bytes(), before)

    def test_battery_verdict_refuses_custody_failure_and_writes_nothing(self) -> None:
        fixture = self.fresh("w", ("W1", self.values), recorded=False)
        (fixture["runs"] / "instrument_validation/W1-d03/raw/battery_float.post.ioreg").unlink()
        code, printed = self.verdict(fixture, "W1")
        self.assertEqual(code, 3)
        self.assertRegex(printed, r"^REFUSED: custody failure: d03/post expected [0-9a-f]{64} observed absent; "
                                  r"restore the custody bytes byte-exact from the harvest archive\n$")
        self.assertFalse((fixture["root"] / "configs/calibration/battery_float_verdicts").exists())

    def test_battery_verdict_refuses_open_wrong_digest_empty_and_pre_a_r5b_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            open_fixture = build_derivation_ledger(Path(tmp) / "open", self.values, session_id="W1",
                                                   fill_slots=6)
            code, printed = self.verdict(open_fixture, "W1")
            # An open session is refused by the ledger load (§4.2 step 2)
            # before the terminal check (step 3) is reached.
            self.assertEqual((code, printed), (3, "REFUSED: ledger: calibration_ledger_bracket_session_open\n"))
            fixture = build_derivation_ledger(Path(tmp) / "clean", self.values, session_id="W1")
            code, printed = self.verdict(fixture, "W1", registration_sha="0" * 64)
            self.assertEqual(code, 3)
            self.assertIn("does not match the pinned", printed)
            empty = build_derivation_ledger(Path(tmp) / "empty", self.values, session_id="W1",
                                            fill_slots=0, abort_reason="window_exhausted")
            code, printed = self.verdict(empty, "W1")
            self.assertEqual((code, printed), (3, "REFUSED: no finalized slot; nothing to record\n"))
            # Rows finalized over evidence that authenticates and has no key.
            with mock.patch.object(build_module, "_write_bundle", _bundle_without_battery):
                predates = build_derivation_ledger(Path(tmp) / "pre", self.values, session_id="W1")
            code, printed = self.verdict(predates, "W1")
            self.assertEqual((code, printed), (3, "REFUSED: pre-A-R5b session\n"))
            for root in (open_fixture, fixture, empty, predates):
                self.assertFalse((root["root"] / "configs/calibration/battery_float_verdicts").exists())

    # ---- obligations v1.1 §4.10 item 3: `_prepare_candidate` ----

    def test_m1_closed_deleted_raw_refuses_as_custody_until_restored(self) -> None:
        fixture = self.fresh("m1", ("W1", self.values), ("W2", self.values))
        code, printed, _ = self.prepare(fixture, registration=("W1", "W2"))
        self.assertEqual(code, 0, printed)
        add_session(fixture, "W2-prime", self.values, **self.recorded)
        raw = fixture["runs"] / "instrument_validation/W2-d03/raw/battery_float.post.ioreg"
        kept = raw.read_bytes()
        raw.unlink()
        code, printed, out = self.prepare(fixture, "--battery-confounded-session-id", "W2",
                                          registration=("W1", "W2-prime"))
        self.assertEqual(code, 3)
        self.assertIn("REFUSED: battery-float custody failure for W2: d03/post expected ", printed)
        self.assertIn("restore the custody bytes byte-exact from the harvest archive; not issued", printed)
        self.assertFalse(out.exists())
        code, printed, _ = self.prepare(fixture, registration=("W1", "W2"))
        self.assertEqual(code, 3)
        self.assertIn("battery-float custody failure for W2: d03/post", printed)
        self.assertNotIn("omitted", printed)
        raw.write_bytes(kept)
        code, printed, _ = self.prepare(fixture, registration=("W1", "W2"))
        self.assertEqual(code, 3)
        self.assertIn("valid same-epoch observations outside this registration: W2-prime-d01", printed)

    def test_e8_closed_two_tampered_windows_refuse_as_custody_not_the_epoch_stop(self) -> None:
        fixture = self.fresh("e8", ("W1", self.values), ("W2", self.values), ("W2-prime", self.values))
        for attempt in ("W1-d01", "W2-d01"):
            (fixture["runs"] / f"instrument_validation/{attempt}/raw/battery_float.pre.ioreg").unlink()
        code, printed, _ = self.prepare(
            fixture, "--battery-confounded-session-id", "W1",
            "--battery-confounded-session-id", "W2", registration=("W2-prime",))
        self.assertEqual(code, 3)
        self.assertIn("battery-float custody failure for W1", printed)
        self.assertNotIn("more than one", printed)

    def test_p2e1_closed_a_re_recorded_verdict_is_no_record(self) -> None:
        fixture = self.fresh("p2e1", ("W1", self.values), ("W2", self.values), ("W2-prime", self.values))
        rerecord_verdict(fixture, "W2", "battery_float_evidence_missing")
        code, printed, _ = self.prepare(fixture, "--battery-confounded-session-id", "W2",
                                        registration=("W1", "W2-prime"))
        self.assertEqual(code, 3)
        self.assertIn("battery-float harvest verdict missing or uncommitted for W2: path history is not a "
                      "single adding commit (3 commits, 2 adding); not issued", printed)

    def test_missing_then_uncommitted_then_committed_record(self) -> None:
        fixture = self.fresh("rec", ("W1", self.values), ("W2", self.values), recorded=False)
        code, printed, _ = self.prepare(fixture, registration=("W1", "W2"))
        self.assertEqual(code, 3)
        self.assertIn("battery-float harvest verdict missing or uncommitted for W1: absent or uncommitted",
                      printed)
        for session_id in ("W1", "W2"):
            self.assertEqual(self.verdict(fixture, session_id)[0], 0)
        code, printed, _ = self.prepare(fixture, registration=("W1", "W2"))
        self.assertEqual(code, 3)
        self.assertIn("ledger: calibration_ledger_head_uncommitted", printed)
        build_module._commit(fixture["root"], "harvest verdicts")
        code, printed, _ = self.prepare(fixture, registration=("W1", "W2"))
        self.assertEqual(code, 0, printed)

    def test_recorded_non_pass_whose_raw_bytes_are_replaced_to_pass_refuses(self) -> None:
        fixture = self.fresh(
            "swap", ("W1", [Slot("0.9990", battery_mode="charging", native_frames=True),
                            *[Slot("0.9990", native_frames=True)] * 11]),
            ("W1-prime", self.values), ("W2", self.values))
        code, printed, _ = self.prepare(fixture, "--battery-confounded-session-id", "W1")
        self.assertEqual(code, 0, printed)
        for phase in ("pre", "post"):
            charging = fixture["runs"] / f"instrument_validation/W1-d01/raw/battery_float.{phase}.ioreg"
            float_bytes = (fixture["runs"] / "instrument_validation/W1-d02/raw/battery_float.pre.ioreg").read_bytes()
            charging.write_bytes(float_bytes)
        code, printed, _ = self.prepare(fixture, "--battery-confounded-session-id", "W1")
        self.assertEqual(code, 3)
        self.assertIn("battery-float custody failure for W1: d01/pre expected ", printed)

    def test_n1_closed_zero_valid_confounded_window_must_be_declared_and_counts(self) -> None:
        charging_invalid = [Slot("0.9990", disposition="ordinary-invalid", battery_mode="charging",
                                 native_frames=True)] * 12
        fixture = self.fresh("n1", ("W1", charging_invalid), ("W1-prime", self.values), ("W2", self.values))
        code, printed, _ = self.prepare(fixture)
        self.assertEqual(code, 3)
        self.assertIn("computed non-pass session omitted: W1", printed)
        code, printed, out = self.prepare(fixture, "--battery-confounded-session-id", "W1")
        self.assertEqual(code, 0, printed)
        notes = json.loads(out.read_text())["derivation_notes"]
        [excluded] = notes["battery_confounded_sessions"]
        verdict_file = fixture["root"] / "configs/calibration/battery_float_verdicts/W1.json"
        self.assertEqual(excluded["session_id"], "W1")
        self.assertEqual(excluded["verdict_file_sha256"], hashlib.sha256(verdict_file.read_bytes()).hexdigest())
        self.assertRegex(excluded["verdict_commit"], r"^[0-9a-f]{40}$")
        add_session(fixture, "W3", charging_invalid, **self.recorded)
        code, printed, _ = self.prepare(fixture, "--battery-confounded-session-id", "W1",
                                        "--battery-confounded-session-id", "W3")
        self.assertEqual(code, 3)
        self.assertIn("more than one battery-float non-pass window in this epoch: W1, W3", printed)

    def test_derivation_notes_list_every_computed_set_record_without_values(self) -> None:
        code, printed, out = self.prepare(self.fixture, "--battery-confounded-session-id", "W1")
        self.assertEqual(code, 0, printed)
        records = json.loads(out.read_text())["derivation_notes"]["battery_verdict_records"]
        self.assertEqual([row["session_id"] for row in records], ["W1", "W1-prime", "W2"])
        self.assertEqual([row["status"] for row in records], ["battery_float_confounded", "pass", "pass"])
        for row in records:
            self.assertEqual(set(row), {"session_id", "status", "verdict_file_sha256", "verdict_commit"})
            path = self.fixture["root"] / f"configs/calibration/battery_float_verdicts/{row['session_id']}.json"
            self.assertEqual(row["verdict_file_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertNotIn("b_fiducial_s", json.dumps(records))

    # ---- obligations v1.1 §4.10 item 4: dry run, cadence report, continuation ----

    def dry_run(self, fixture: dict[str, Path], *session_ids: str) -> tuple[int, list[str]]:
        snapshot = load_calibration_ledger_snapshot(
            fixture["ledger"], fixture["pin"], require_committed_pin=True,
            verify_custody=False, mode="read_replay", repo_root=fixture["root"],
        )
        with mock.patch.object(issuer, "_registered_dispositions", return_value={}):
            return issuer.registration_dry_run(
                snapshot, list(session_ids), preregistration_sha256=self.registration_sha)

    def test_dry_run_names_the_recorded_verdict_and_blocks_without_one(self) -> None:
        fixture = self.fresh("dry", ("W1", self.values), ("W2", self.values), recorded=False)
        code, lines = self.dry_run(fixture, "W1")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        # The battery line renders only an authenticated verdict (§3.8 step 4);
        # a refused window gets its blocker and no label.
        self.assertFalse(any(line.startswith("W1: battery=") for line in lines), lines)
        self.assertIn("  blocker: session W1: battery harvest verdict missing or uncommitted "
                      "(absent or uncommitted)", lines)
        self.assertEqual(self.verdict(fixture, "W1")[0], 0)
        # R2-3: W2 is computed for the epoch too, so the dry run is
        # admissible only once W2 also carries its committed verdict.  Both
        # are named: W2's valid rows outside a W1-only registration are A-7.
        self.assertEqual(self.verdict(fixture, "W2")[0], 0)
        build_module._commit(fixture["root"], "harvest W1 and W2")
        code, lines = self.dry_run(fixture, "W1", "W2")
        self.assertEqual(code, 0, lines)
        self.assertIn("W1: battery=pass recorded=pass", lines)
        (fixture["runs"] / "instrument_validation/W1-d05/raw/battery_float.pre.ioreg").unlink()
        code, lines = self.dry_run(fixture, "W1", "W2")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertTrue(any(line.startswith("  blocker: session W1: battery custody failure: d05/pre expected ")
                            for line in lines), lines)
        self.assertFalse(any("0.03" in line for line in lines))

    def test_dry_run_never_reads_member_evidence_without_authentic_verdict(self) -> None:
        fixture = self.fresh("unrecorded", ("W1", self.values),
                             ("W2", self.values), recorded=False)
        snapshot = load_calibration_ledger_snapshot(
            fixture["ledger"], fixture["pin"], require_committed_pin=True,
            verify_custody=False, mode="read_replay", repo_root=fixture["root"])
        with mock.patch.object(issuer, "_read_member_evidence",
                               side_effect=AssertionError("B-bearing member evidence opened")) as reader, \
                mock.patch.object(issuer.battery_float, "predates_battery_float",
                                  side_effect=AssertionError("B-bearing evidence opened")) as exemption:
            code, lines = issuer.registration_dry_run(
                snapshot, ["W1"], preregistration_sha256=self.registration_sha)
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertTrue(any("harvest verdict missing" in line for line in lines))
        reader.assert_not_called()
        exemption.assert_not_called()

    def test_dry_run_blocks_an_unnamed_computed_session_without_an_authentic_verdict(self) -> None:
        # Cold ruling BFG-D-PARSER-ESC-01 §5.2 (obligation R2-3, Astra M1):
        # W1 is computed but not named, and its committed verdict no longer
        # authenticates.  The dry run must agree with prepare-candidate.
        from joulewise import battery_float
        fixture = self.fresh("unnamed-deleted", ("W1", self.values), ("W1-prime", self.values),
                             ("W2", self.values))
        (fixture["root"] / battery_float.verdict_relative_path("W1")).unlink()
        code, lines = self.dry_run(fixture, "W1-prime", "W2")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT, lines)
        self.assertIn("registration admissible for prepare-candidate: no", lines)
        self.assertIn("  blocker: computed session W1: battery harvest verdict missing or "
                      "uncommitted (working tree differs from HEAD)", lines)
        code, printed, out = self.prepare(fixture)
        self.assertEqual(code, 3)
        self.assertIn("working tree differs from HEAD", printed)
        self.assertFalse(out.exists())

    def test_dry_run_blocks_an_unnamed_computed_session_recorded_under_another_registration(self) -> None:
        # R2-3, second case: W1's verdict is committed but under a different
        # registration digest (`NoRecord("identity mismatch: preregistration_sha256")`).
        fixture = self.fresh("unnamed-wrong-registration", ("W1", self.values),
                             ("W1-prime", self.values), ("W2", self.values), recorded=False)
        build_module.write_verdict_record(fixture, "W1", preregistration_sha256="0" * 64)
        build_module.write_verdict_record(fixture, "W1-prime", preregistration_sha256=self.registration_sha)
        build_module.write_verdict_record(fixture, "W2", preregistration_sha256=self.registration_sha)
        fixture["pin"].write_text(json.dumps(json.loads(fixture["pin"].read_text()),
                                              sort_keys=True) + "\n")
        build_module._commit(fixture["root"], "harvest with the pin")
        code, lines = self.dry_run(fixture, "W1-prime", "W2")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT, lines)
        self.assertIn("  blocker: computed session W1: battery harvest verdict missing or "
                      "uncommitted (identity mismatch: preregistration_sha256)", lines)
        self.assertIn("registration admissible for prepare-candidate: no", lines)

    def test_every_documented_dry_run_shape_is_admissible_on_a_clean_revision_five_epoch(self) -> None:
        # R2-4: each runbook invocation, executed on a Revision-5 fixture whose
        # every window carries its committed verdict, exits 0 as documented.
        # Each shape runs on the ledger state it is documented for (§3.11):
        # the per-harvest query on night one's ledger (a later night's rows
        # would be A-7 rows outside the one named session), §4.1 on the three
        # clean nights, and the replacement route on the confounded epoch.
        _, registered_powermetrics = issuer.preregistration_epoch_pins(
            self.registration.read_text(encoding="utf-8"))
        common = {
            "$PREREGISTRATION_SHA256": self.registration_sha,
            "configs/calibration/preregistration_d079_epoch_25g83_rev1.md": str(self.registration),
        }
        shapes = 0
        for command in runbook_dry_run_invocations():
            if "--battery-confounded-session-id" in command:
                fixture = self.fixture
                substitutions = {**common, "<S1>": "W1-prime", "<S2>": "W2", "<WX>": "W1"}
            elif "$SESSION_ID" in command:
                fixture = self.night_one_fixture
                substitutions = {**common, "$SESSION_ID": "W1"}
            else:
                fixture = self.clean_fixture
                substitutions = {**common, "<S1>": "W1", "<S2>": "W1-prime", "<S3>": "W2"}
            shapes += "--battery-confounded-session-id" in command
            with self.subTest(argv=" ".join(command)):
                argv = [substitutions.get(token, token) for token in command[2:]] + [
                    "--ledger", str(fixture["ledger"]), "--head-pin", str(fixture["pin"]),
                    "--repo-root", str(fixture["root"])]
                stream = io.StringIO()
                with redirect_stdout(stream), mock.patch.object(
                        issuer, "observe_machine",
                        return_value={"powermetrics_sha256": registered_powermetrics}), \
                        mock.patch.object(issuer, "_registered_dispositions", return_value={}):
                    code = issuer.main(argv)
                self.assertEqual(code, 0, stream.getvalue())
                self.assertIn("registration admissible for prepare-candidate: yes", stream.getvalue())
        self.assertEqual(shapes, 1)

    def test_dry_run_blocks_one_computed_non_pass_session_omitted(self) -> None:
        code, lines = self.dry_run(self.fixture, "W1-prime", "W2")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertIn("  blocker: computed non-pass session omitted: W1", lines)
        self.assertIn("registration admissible for prepare-candidate: no", lines)

    def test_check_requires_registration_file_and_matching_digest(self) -> None:
        fixture = self.clean_fixture
        snapshot = load_calibration_ledger_snapshot(
            fixture["ledger"], fixture["pin"], require_committed_pin=True,
            verify_custody=False, mode="read_replay", repo_root=fixture["root"])
        for prereg, digest in ((None, None), (self.registration, None),
                               (self.registration, "0" * 64)):
            with self.subTest(prereg=prereg, digest=digest):
                argv = ["check", "--ledger", str(fixture["ledger"]),
                        "--head-pin", str(fixture["pin"]),
                        "--session-ids", "W1-prime", "--session-ids", "W2"]
                if prereg is not None:
                    argv += ["--preregistration", str(prereg)]
                args = issuer.build_parser().parse_args(argv)
                args.repo_root = fixture["root"]
                args.preregistration_sha256 = digest
                stream = io.StringIO()
                with redirect_stdout(stream), mock.patch.object(
                    issuer, "load_calibration_ledger_snapshot", return_value=snapshot), mock.patch.object(
                    issuer, "observe_machine", return_value={"powermetrics_sha256": "0" * 64}):
                    code = issuer.check(args)
                self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT, stream.getvalue())
                self.assertIn("preregistration", stream.getvalue().replace("pre-registration", "preregistration"))

    def test_separate_pin_and_verdict_commits_refused_by_all_consumers(self) -> None:
        from scripts import calibration_cadence_report as cadence
        from scripts import issue_epoch_continuation as continuation_issuer
        fixture = self.fresh("separate-commits", ("W1", self.values),
                             ("W2", self.values), recorded=False)
        fixture["pin"].write_text(json.dumps(json.loads(fixture["pin"].read_text()),
                                              sort_keys=True) + "\n")
        build_module._commit(fixture["root"], "pin alone")
        self.assertEqual(self.verdict(fixture, "W1")[0], 0)
        self.assertEqual(self.verdict(fixture, "W2")[0], 0)
        build_module._commit(fixture["root"], "verdicts later")
        code, lines = self.dry_run(fixture, "W1", "W2")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertTrue(any("verdict not committed with its ledger head pin" in line
                            for line in lines))
        with self.assertRaisesRegex(ValueError, "verdict not committed with its ledger head pin"):
            cadence.report_window("W1", fixture["runs"] / "instrument_validation/W1-*",
                ledger=fixture["ledger"], head_pin=fixture["pin"], session_id="W1",
                preregistration_sha256=self.registration_sha)
        code, output, _ = self.prepare(fixture, registration=("W1", "W2"))
        self.assertEqual(code, 3)
        self.assertIn("verdict not committed with its ledger head pin", output)
        stream = io.StringIO()
        with redirect_stderr(stream):
            code = continuation_issuer.main([
                "prepare-candidate", "--session-id", "W1", "--ledger", str(fixture["ledger"]),
                "--head-pin", str(fixture["pin"]), "--repo-root", str(fixture["root"]),
                "--preregistration-sha256", self.registration_sha,
                "--acceptance", str(issuer.DEFAULT_ACCEPTANCE_BOUND_PATH),
                "--d102-addendum-date", "2026-09-10",
                "--out", str(self.root / "separate-continuation.json")])
        self.assertEqual(code, 3)
        # R2-10: the continuation refuses a Revision-5 session outright,
        # before it would look for a verdict at all.
        self.assertIn("revision_five_session", stream.getvalue())
        self.assertFalse((self.root / "separate-continuation.json").exists())

    def test_dry_run_blocks_more_than_one_recorded_non_pass_window(self) -> None:
        code, lines = self.dry_run(self.two_non_pass_fixture, "W2")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT)
        self.assertIn("W2: battery=pass recorded=pass", lines)
        self.assertIn("  blocker: more than one battery-float non-pass window in this epoch: W1, W1-prime",
                      lines)

    def test_cadence_report_requires_the_record_and_labels_from_it(self) -> None:
        from scripts import calibration_cadence_report as report
        fixture = self.fresh("cad", ("W1", self.values), recorded=False)
        kwargs = {"ledger": fixture["ledger"], "head_pin": fixture["pin"],
                  "session_id": "W1", "preregistration_sha256": self.registration_sha}
        window = fixture["runs"] / "instrument_validation"
        with self.assertRaisesRegex(ValueError, "^battery-float harvest verdict missing or uncommitted "
                                                "for W1: absent or uncommitted$"):
            report.report_window("W1", window, **kwargs)
        self.verdict(fixture, "W1")
        build_module._commit(fixture["root"], "harvest W1")
        self.assertNotIn("diagnostic_only", report.report_window("W1", window, **kwargs))
        (window / "W1-d02/raw/battery_float.post.ioreg").unlink()
        with self.assertRaisesRegex(ValueError, "^battery-float custody failure for W1: d02/post expected "):
            report.report_window("W1", window, **kwargs)
        charging = self.fresh("cad-c", ("W1", [Slot("0.03", battery_mode="charging", native_frames=True)]))
        row = report.report_window("W1", charging["runs"] / "instrument_validation",
                                   ledger=charging["ledger"], head_pin=charging["pin"],
                                   session_id="W1", preregistration_sha256=self.registration_sha)
        self.assertEqual(row["diagnostic_only"], "battery_float_confounded")

    # ---- consumer-drift final texts v1.1 §3.12 ----

    def check_main(self, fixture: dict[str, Path], *session_ids: str, confounded: tuple[str, ...] = (),
                   digest: bool = True, tool: ModuleType = issuer) -> tuple[int, str]:
        """`check --session-ids` through ``tool.main`` on the machine the registration names."""
        _, registered_powermetrics = issuer.preregistration_epoch_pins(
            self.registration.read_text(encoding="utf-8"))
        argv = ["check", "--ledger", str(fixture["ledger"]), "--head-pin", str(fixture["pin"]),
                "--repo-root", str(fixture["root"])]
        if digest:
            argv += ["--preregistration", str(self.registration),
                     "--preregistration-sha256", self.registration_sha]
        argv += [item for session_id in session_ids for item in ("--session-ids", session_id)]
        argv += [item for session_id in confounded
                 for item in ("--battery-confounded-session-id", session_id)]
        stream = io.StringIO()
        with redirect_stdout(stream), mock.patch.object(
                tool, "observe_machine", return_value={"powermetrics_sha256": registered_powermetrics}), \
                mock.patch.object(tool, "_registered_dispositions", return_value={}):
            code = tool.main(argv)
        return code, stream.getvalue()

    @classmethod
    def scenario_fixture(cls, name: str, build) -> dict[str, Path]:
        """A class-lifetime fixture shared by a RED/GREEN test and its mutation kills."""
        if name not in cls._scenario_cache:
            cls._scenario_cache[name] = build(cls.root / f"scenario-{name}")
        return cls._scenario_cache[name]

    def three_clean_windows(self) -> dict[str, Path]:
        return self.scenario_fixture("three-clean", lambda root: build_derivation_ledger(
            root, self.values, session_id="W1", second_session=("W1-prime", self.values),
            third_session=("W2", self.values), **self.recorded))

    def forged_record_fixture(self, name: str, first: list, status: str) -> dict[str, Path]:
        """W1's committed record claims ``status`` over bytes that recompute otherwise.

        The record is added in ONE commit with the head pin, so it authenticates
        as a record: only the recomputation from raw bytes can catch it.
        """
        def build(root: Path) -> dict[str, Path]:
            fixture = build_derivation_ledger(
                root, first, session_id="W1", second_session=("W1-prime", self.values),
                third_session=("W2", self.values))
            path = build_module.write_verdict_record(fixture, "W1", preregistration_sha256=self.registration_sha)
            record = json.loads(path.read_text(encoding="utf-8"))
            record["status"] = status
            for slot in record["slots"]:
                slot["verdict"] = status
            build_module.write_verdict_record(fixture, "W1", record=record)
            for session_id in ("W1-prime", "W2"):
                build_module.write_verdict_record(fixture, session_id,
                                                  preregistration_sha256=self.registration_sha)
            fixture["pin"].write_text(json.dumps(json.loads(fixture["pin"].read_text()),
                                                  sort_keys=True) + "\n")
            build_module._commit(fixture["root"], "harvest with the pin")
            return fixture
        return self.scenario_fixture(name, build)

    def two_epochs_fixture(self) -> dict[str, Path]:
        """H1 captured under a non-Revision-5 epoch; W1 under Revision 5, recorded."""
        other_epoch = {**TARGET_EPOCH, "os_build": "25G84"}
        return self.scenario_fixture("two-epochs", lambda root: build_derivation_ledger(
            root, self.values, session_id="H1", session_epoch=other_epoch,
            second_session=("W1", self.values), verdict_records=True,
            preregistration_sha256=self.registration_sha))

    # Scenarios return the list of broken expectations (empty = the rule holds),
    # so the same body is the RED/GREEN test and each mutant's kill.

    def scenario_omitted(self, tool: ModuleType = issuer) -> list[str]:
        broken = []
        code, output = self.check_main(self.fixture, "W1-prime", "W2", tool=tool)
        if code != 5 or "  blocker: computed non-pass session omitted: W1" not in output:
            broken.append(f"check: {code} {output}")
        code, printed, _ = self.prepare(self.fixture, tool=tool)
        if code != 3 or "computed non-pass session omitted: W1" not in printed:
            broken.append(f"prepare: {code} {printed}")
        return broken

    def scenario_custody_then_parity(self, tool: ModuleType = issuer) -> list[str]:
        fixture = self.three_clean_windows()
        raw = fixture["runs"] / "instrument_validation/W1-d01/raw/battery_float.pre.ioreg"
        kept = raw.read_bytes()
        broken = []
        raw.write_bytes(kept + b"\n")
        try:
            code, output = self.check_main(fixture, "W1-prime", "W2", tool=tool)
            if code != 5 or "  blocker: computed session W1: battery custody failure: d01/pre expected " \
                    not in output:
                broken.append(f"check, W1 pre +1 byte: {code} {output}")
            code, printed, out = self.prepare(fixture, tool=tool)
            if (code != 3 or "REFUSED: battery-float custody failure for W1: d01/pre expected " not in printed
                    or out.exists()):
                broken.append(f"prepare, W1 pre +1 byte: {code} {printed}")
        finally:
            raw.write_bytes(kept)
        # Restored byte-exact: parity, which on this epoch is A-7 on both tools.
        code, output = self.check_main(fixture, "W1-prime", "W2", tool=tool)
        if (code != 5 or "  blocker: valid same-epoch observations outside this registration: 12 rows owned "
                "by W1 (ruling 46 addendum A-7)" not in output or "omitted" in output or "custody" in output):
            broken.append(f"check, restored: {code} {output}")
        code, printed, out = self.prepare(fixture, tool=tool)
        if (code != 3 or "REFUSED: valid same-epoch observations outside this registration: W1-d01, "
                not in printed or out.exists()):
            broken.append(f"prepare, restored: {code} {printed}")
        return broken

    def scenario_forged_records(self, tool: ModuleType = issuer) -> list[str]:
        confounded = [Slot("0.9990", battery_mode="charging", native_frames=True),
                      *[Slot("0.9990", native_frames=True)] * 11]
        broken = []
        for name, first, status, recomputed in (
                ("forged-pass", confounded, "pass", "battery_float_confounded"),
                ("forged-missing", self.values, "battery_float_evidence_missing", "pass")):
            fixture = self.forged_record_fixture(name, first, status)
            difference = f"status recorded {status} recomputed {recomputed}"
            code, output = self.check_main(fixture, "W1-prime", "W2", tool=tool)
            if (code != 5 or "  blocker: computed session W1: battery harvest verdict cannot be "
                    f"re-established ({difference})" not in output or "omitted" in output):
                broken.append(f"check, {name}: {code} {output}")
            code, printed, out = self.prepare(fixture, tool=tool)
            if (code != 3 or f"REFUSED: battery-float harvest verdict for W1 cannot be re-established from "
                    f"raw bytes ({difference}); custody failure; not issued" not in printed or out.exists()):
                broken.append(f"prepare, {name}: {code} {printed}")
        return broken

    def scenario_p3(self, tool: ModuleType = issuer) -> list[str]:
        broken = []
        code, output = self.check_main(self.clean_fixture, "W1-prime", "W2", tool=tool)
        if code != 5 or ("  blocker: valid same-epoch observations outside this registration: 12 rows "
                         "owned by W1 (ruling 46 addendum A-7)") not in output:
            broken.append(f"check: {code} {output}")
        code, printed, _ = self.prepare(self.clean_fixture, tool=tool)
        if code != 3 or "valid same-epoch observations outside this registration: W1-d01, " not in printed:
            broken.append(f"prepare: {code} {printed}")
        return broken

    def scenario_p5(self, tool: ModuleType = issuer) -> list[str]:
        fixture = self.scenario_fixture("p5", lambda root: build_derivation_ledger(
            root, self.values, session_id="W1", second_session=("W2", self.values), **self.recorded))
        broken = []
        code, output = self.check_main(fixture, "W1", "W2", tool=tool)
        if code != 0 or "registration admissible for prepare-candidate: yes" not in output:
            broken.append(f"control check: {code} {output}")
        code, printed, _ = self.prepare(fixture, registration=("W1", "W2"), tool=tool)
        if code != 0:
            broken.append(f"control prepare: {code} {printed}")
        kept = fixture["pin"].read_bytes()
        fixture["pin"].write_text(json.dumps(json.loads(kept), sort_keys=True) + "\n")
        try:
            code, output = self.check_main(fixture, "W1", "W2", tool=tool)
            if code != 5 or "  blocker: ledger: calibration_ledger_head_uncommitted" not in output:
                broken.append(f"check: {code} {output}")
            code, printed, _ = self.prepare(fixture, registration=("W1", "W2"), tool=tool)
            if code != 3 or "REFUSED: ledger: calibration_ledger_head_uncommitted" not in printed:
                broken.append(f"prepare: {code} {printed}")
            # The collector refuses a refused ledger for every caller (§3.5 step 0).
            snapshot = load_calibration_ledger_snapshot(
                fixture["ledger"], fixture["pin"], require_committed_pin=True, verify_custody=False,
                mode="read_replay", repo_root=fixture["root"])
            try:
                with mock.patch.object(tool, "_registered_dispositions", return_value={}):
                    tool.authenticate_battery_epoch(
                        snapshot, ["W1", "W2"], repo_root=fixture["root"], target_epoch=TARGET_EPOCH,
                        preregistration_sha256=self.registration_sha)
            except tool.PrepareRefusal as refusal:
                if refusal.reason != "ledger: calibration_ledger_head_uncommitted":
                    broken.append(f"collector: {refusal.reason}")
            else:
                broken.append("collector admitted a refused ledger")
        finally:
            fixture["pin"].write_bytes(kept)
        return broken

    def test_r2_dry_run_blocks_an_unnamed_window_whose_verdict_was_re_recorded(self) -> None:
        # §3.12 (ii).
        fixture = self.fresh("unnamed-rerecorded", ("W1", self.values), ("W1-prime", self.values),
                             ("W2", self.values))
        rerecord_verdict(fixture, "W1", "battery_float_evidence_missing")
        code, lines = self.dry_run(fixture, "W1-prime", "W2")
        self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT, lines)
        self.assertIn("  blocker: computed session W1: battery harvest verdict missing or uncommitted "
                      "(path history is not a single adding commit (3 commits, 2 adding))", lines)

    def test_r3a_unnamed_custody_failure_blocks_both_tools_and_restore_gives_parity(self) -> None:
        # §3.12 (iii); RED at 3e984ecc (the dry run never replayed an unnamed window).
        self.assertEqual(self.scenario_custody_then_parity(), [])

    def test_r3b_a_record_the_raw_bytes_contradict_blocks_both_tools_without_omitted(self) -> None:
        # §3.12 (iv); RED at 3e984ecc in both arms.
        self.assertEqual(self.scenario_forged_records(), [])

    def test_r6_no_member_evidence_is_read_behind_an_unnamed_custody_failure(self) -> None:
        # §3.12 (vi), extending the named case above.
        fixture = self.three_clean_windows()
        raw = fixture["runs"] / "instrument_validation/W1-d01/raw/battery_float.pre.ioreg"
        kept = raw.read_bytes()
        raw.write_bytes(kept + b"\n")
        self.addCleanup(raw.write_bytes, kept)
        with mock.patch.object(issuer, "_read_member_evidence",
                               side_effect=AssertionError("B-bearing member evidence opened")) as reader:
            code, lines = self.dry_run(fixture, "W1-prime", "W2")
            self.assertEqual(code, issuer.DRY_RUN_INADMISSIBLE_EXIT, lines)
            code, printed, _ = self.prepare(fixture)
            self.assertEqual(code, 3, printed)
            self.assertIn("battery-float custody failure for W1", printed)
        reader.assert_not_called()

    # §3.12 (x): the parity matrix.  Each row runs `check` and `prepare-candidate`
    # on one fixture; both refuse on the same session or both admit.

    def test_parity_p3_clean_epoch_with_w1_unnamed_is_a7_on_both(self) -> None:
        self.assertEqual(self.scenario_p3(), [])

    def test_parity_p4_declared_replacement_admits_on_both(self) -> None:
        code, output = self.check_main(self.fixture, "W1-prime", "W2", confounded=("W1",))
        self.assertEqual(code, 0, output)
        self.assertIn("battery-confounded declared: W1", output)
        self.assertIn("registration admissible for prepare-candidate: yes", output)
        code, printed, out = self.prepare(self.fixture, "--battery-confounded-session-id", "W1")
        self.assertEqual(code, 0, printed)
        self.assertTrue(out.exists())

    def test_parity_p4_undeclared_is_omitted_on_both(self) -> None:
        self.assertEqual(self.scenario_omitted(), [])

    def test_parity_p4_named_and_declared_is_named_both_on_both(self) -> None:
        code, output = self.check_main(self.fixture, "W1", "W1-prime", "W2", confounded=("W1",))
        self.assertEqual(code, 5, output)
        self.assertIn("  blocker: session named both as registration and battery-confounded", output)
        code, printed, _ = self.prepare(self.fixture, "--battery-confounded-session-id", "W1",
                                        registration=("W1", "W1-prime", "W2"))
        self.assertEqual((code, printed),
                         (3, "REFUSED: session named both as registration and battery-confounded\n"))

    def test_parity_p5_uncommitted_pin_is_the_ledger_refusal_on_both(self) -> None:
        self.assertEqual(self.scenario_p5(), [])

    def test_parity_clean_window_declared_confounded_refuses_on_both(self) -> None:
        code, output = self.check_main(self.clean_fixture, "W1-prime", "W2", confounded=("W1",))
        self.assertEqual(code, 5, output)
        self.assertIn("  blocker: clean session declared confounded: W1", output)
        code, printed, _ = self.prepare(self.clean_fixture, "--battery-confounded-session-id", "W1")
        self.assertEqual(code, 3)
        self.assertIn("battery-confounded set mismatch: clean session declared confounded: W1", printed)

    def test_parity_a_non_revision_five_registration_skips_the_battery_gate_on_both(self) -> None:
        fixture = self.two_epochs_fixture()
        code, output = self.check_main(fixture, "H1", digest=False)
        dry_run = output.split(issuer.DRY_RUN_HEADER, 1)[1]
        self.assertNotIn("--preregistration and --preregistration-sha256 are required", dry_run)
        self.assertNotIn("battery", dry_run)
        self.assertEqual(code, 0, output)
        with mock.patch.object(issuer.battery_float, "authenticate_committed_verdict",
                               side_effect=AssertionError("battery gate ran")) as seam:
            code, printed, _ = self.prepare(fixture, registration=("H1",))
        self.assertEqual(code, 3)
        self.assertNotIn("battery", printed)
        seam.assert_not_called()

    def test_named_windows_with_conflicting_build_refuse_before_battery(self) -> None:
        # Explicit registration pins now cover even the reserved slots.
        fixture = self.two_epochs_fixture()
        reason = "registration os_build is not the pre-registered '25G83'; the registration is void"
        with mock.patch.object(issuer.battery_float, "authenticate_committed_verdict",
                               side_effect=AssertionError("battery gate ran")) as seam:
            code, output = self.check_main(fixture, "H1", "W1")
            self.assertEqual(code, 5, output)
            self.assertIn(f"  blocker: {reason}", output)
            code, printed, _ = self.prepare(fixture, registration=("H1", "W1"))
            self.assertEqual((code, printed), (3, f"REFUSED: {reason}\n"))
            seam.assert_not_called()

    def test_r11_named_windows_of_two_epochs_refuse_on_both(self) -> None:
        # §3.12 (xi). Keep the build and sampler pins identical so that
        # the full identity comparison must still detect the disagreement.
        fixture = self.scenario_fixture("two-epochs-same-build", lambda root: build_derivation_ledger(
            root, self.values, session_id="H1",
            session_epoch={**TARGET_EPOCH, "hardware_model": "Mac15,8"},
            second_session=("W1", self.values), verdict_records=True,
            preregistration_sha256=self.registration_sha))
        code, output = self.check_main(fixture, "H1", "W1")
        self.assertEqual(code, 5, output)
        self.assertIn("  blocker: registration: rows disagree on the identity epoch", output)
        code, printed, _ = self.prepare(fixture, registration=("H1", "W1"))
        self.assertEqual((code, printed), (3, "REFUSED: registration: rows disagree on the identity epoch\n"))

    def test_check_without_the_declaration_prints_no_declaration_line(self) -> None:
        # §3.8 step 6: with no flag the dry run's lines are today's.
        code, output = self.check_main(self.fixture, "W1-prime", "W2")
        self.assertNotIn("battery-confounded declared", output)
        args = issuer.build_parser().parse_args(["check", "--battery-confounded-session-id", "W1"])
        self.assertEqual(args.battery_confounded_session_id, ["W1"])

    # §3.12 (viii): mutation kills, with the branch's importlib pattern.

    def load_mutant(self, module: ModuleType, *edits: tuple[str, str]) -> ModuleType:
        source = Path(module.__file__).read_text(encoding="utf-8")
        for old, new in edits:
            self.assertEqual(source.count(old), 1, old)
            source = source.replace(old, new)
        mutant = ModuleType(f"{module.__name__}_mutant")
        mutant.__file__ = module.__file__
        sys.modules[mutant.__name__] = mutant
        try:
            exec(compile(source, module.__file__, "exec"), mutant.__dict__)
        finally:
            del sys.modules[mutant.__name__]
        return mutant

    def assert_killed(self, tool: ModuleType, *scenarios) -> None:
        for scenario in scenarios:
            try:
                if scenario(tool):
                    return
            except Exception:  # a crash under the mutant is a kill
                return
        self.fail(f"mutant survived {[scenario.__name__ for scenario in scenarios]}")

    def test_mutation_kills_for_the_seam_collector_and_dry_run(self) -> None:
        seam = issuer.battery_float
        mutants = {
            "a: the seam skips validate_window": (seam, (
                ("        recomputed = validate_window(session)\n", "        recomputed = None\n"),
                ("    difference = compare_verdict(record, recomputed)\n",
                 "    difference = compare_verdict(record, recomputed or record)\n"),
            ), (self.scenario_forged_records, self.scenario_custody_then_parity)),
            "b: the seam skips compare_verdict": (seam, (
                ("    difference = compare_verdict(record, recomputed)\n", "    difference = None\n"),
            ), (self.scenario_forged_records,)),
            "c: the collector continues past a refusal": (issuer, ((
                "            verdicts[session_id] = battery_float.authenticate_committed_verdict(\n"
                "                repo_root, session=by_id[session_id],\n"
                "                preregistration_sha256=preregistration_sha256,\n"
                "            )\n",
                "            try:\n"
                "                verdicts[session_id] = battery_float.authenticate_committed_verdict(\n"
                "                    repo_root, session=by_id[session_id],\n"
                "                    preregistration_sha256=preregistration_sha256,\n"
                "                )\n"
                "            except battery_float.BatteryVerdictRefusal:\n"
                "                continue\n"),
            ), (self.scenario_custody_then_parity,)),
            "d: the collector stops at the named windows": (issuer, (
                ("    authenticate(eligible - set(verdicts))\n", ""),
            ), (self.scenario_omitted, self.scenario_custody_then_parity)),
            "e: the dry run drops the policy": (issuer, (
                ("    if epoch is not None and not battery_gate_blocked:\n",
                 "    if False:\n"),
            ), (self.scenario_omitted, self.scenario_p3)),
            "f: the dry run swallows a seam refusal": (issuer, (
                ("                blockers.append(_dry_run_refusal_line(refusal, session_ids))\n"
                 "                battery_gate_blocked = True\n", "                pass\n"),
            ), (self.scenario_custody_then_parity,)),
            "g: the collector finds no A-7 rows": (issuer, (
                ("        foreign_rows=_foreign_rows(snapshot, registration | non_pass, target_epoch, "
                 "dispositions),\n", "        foreign_rows=(),\n"),
            ), (self.scenario_p3,)),
            "h: the collector skips the ledger refusal": (issuer, (
                ("    refuse_ledger(snapshot)\n    by_id = snapshot.bracket_session_by_id\n",
                 "    by_id = snapshot.bracket_session_by_id\n"),
            ), (self.scenario_p5,)),
        }
        for label, (module, edits, scenarios) in mutants.items():
            with self.subTest(mutant=label):
                mutant = self.load_mutant(module, *edits)
                if module is seam:
                    tool = self.load_mutant(issuer)
                    tool.battery_float = mutant
                else:
                    tool = mutant
                self.assert_killed(tool, *scenarios)

    # §3.12 (ix): the cadence report through the seam.

    def test_r9_cadence_report_refuses_through_the_seam_and_checks_the_kind(self) -> None:
        from scripts import calibration_cadence_report as report
        fixture = self.forged_record_fixture(
            "forged-missing", self.values, "battery_float_evidence_missing")
        kwargs = {"ledger": fixture["ledger"], "head_pin": fixture["pin"], "session_id": "W1",
                  "preregistration_sha256": self.registration_sha}
        window = fixture["runs"] / "instrument_validation/W1-*"
        with self.assertRaises(ValueError) as caught:
            report.report_window("W1", window, **kwargs)
        self.assertEqual(str(caught.exception),
                         "battery-float harvest verdict for W1 cannot be re-established from raw bytes "
                         "(status recorded battery_float_evidence_missing recomputed pass); custody failure")
        self.assertIsInstance(caught.exception.__cause__, issuer.battery_float.BatteryVerdictRefusal)
        clean = self.three_clean_windows()
        raw = clean["runs"] / "instrument_validation/W1-d01/raw/battery_float.pre.ioreg"
        kept = raw.read_bytes()
        raw.write_bytes(kept + b"\n")
        try:
            with self.assertRaisesRegex(ValueError, r"^battery-float custody failure for W1: d01/pre expected "
                                                    r"[0-9a-f]{64} observed [0-9a-f]{64}; restore the custody "
                                                    r"bytes byte-exact from the harvest archive$"):
                report.report_window("W1", clean["runs"] / "instrument_validation/W1-*",
                                     ledger=clean["ledger"], head_pin=clean["pin"], session_id="W1",
                                     preregistration_sha256=self.registration_sha)
        finally:
            raw.write_bytes(kept)
        with tempfile.TemporaryDirectory() as tmp:
            bracket = build_derivation_ledger(Path(tmp) / "bracket", [Slot("0.03"), Slot("0.03")],
                                              session_id="B1", session_kind="bracket")
            with mock.patch.object(report.battery_float, "authenticate_committed_verdict",
                                   side_effect=AssertionError("seam reached")):
                with self.assertRaisesRegex(ValueError, "^session B1 is kind bracket, not derivation$"):
                    report.report_window("B1", bracket["runs"] / "instrument_validation",
                                         ledger=bracket["ledger"], head_pin=bracket["pin"],
                                         session_id="B1", preregistration_sha256=self.registration_sha)
        charging = self.fresh("cad-seam", ("W1", [Slot("0.03", battery_mode="charging", native_frames=True)]))
        with mock.patch.object(report.battery_float, "authenticate_committed_verdict",
                               wraps=report.battery_float.authenticate_committed_verdict) as seam:
            row = report.report_window("W1", charging["runs"] / "instrument_validation",
                                       ledger=charging["ledger"], head_pin=charging["pin"],
                                       session_id="W1", preregistration_sha256=self.registration_sha)
        self.assertEqual(row["diagnostic_only"], "battery_float_confounded")
        seam.assert_called_once()


def _bundle_without_battery(custody: Path, attempt_id: str, slot: Slot) -> None:
    """A capture written before A-R5b: its evidence has no `battery_float` key."""
    _ORIGINAL_WRITE_BUNDLE(custody, attempt_id, slot)
    evidence = custody / "instrument_evidence.json"
    body = json.loads(evidence.read_text(encoding="utf-8"))
    del body["battery_float"]
    evidence.write_text(json.dumps(body), encoding="utf-8")
    for phase in ("pre", "post"):
        (custody / f"raw/battery_float.{phase}.ioreg").unlink(missing_ok=True)


_ORIGINAL_WRITE_BUNDLE = build_module._write_bundle


if __name__ == "__main__":
    unittest.main()
