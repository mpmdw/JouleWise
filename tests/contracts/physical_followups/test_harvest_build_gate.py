"""The legacy window harvest stays closed to 25G429 (#1066 v4, replay row 15).

Synthetic and offline. The ledger loader, the frozen battery replay, the cap
harness, the member reader, the custody hasher and the count rule are in-memory
stand-ins. The runner is injected, so no Git, mount or installer runs. Every
file lives in a private temporary directory.

The first source inventory is custody stewardship and stays ungated. A refusal
must come after it and before any interpretation, on the one loaded snapshot.

The supplied registration is an explicit target. Its build and sampler pins are
judged once, on the authenticated bytes, before the ledger is loaded. The
issuer's real registration helper enforces the build and sampler checks.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import dataclasses
import io
import json
from pathlib import Path
import plistlib
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise import battery_float
from joulewise import calibration_ledger as ledger
from joulewise.followup_calibration import restricted_sessions
from joulewise.measurement_liveness import Census
from scripts import harvest_window as harvest

REFUSAL = "no harvest authorized for 25G429"
OLD, NEW = "25G83", "25G429"
HEAD = "a" * 40
NIGHT = "synthetic-night-b"      # the window being harvested
EARLIER = "synthetic-night-a"    # an earlier terminal window in the same ledger
SLOTS = ("derivation-01", "derivation-02")
SAMPLER = "raw/powermetrics.plist"
LENGTHS_MS = (999, 100, 120, 140)
SAMPLER_PIN = "5" * 64


def pins(*builds, samplers=(SAMPLER_PIN,)):
    """Registration prose pins in the form the existing parser reads."""
    return "".join(f"os_build: {build}\n" for build in builds) + "".join(
        f"/usr/bin/powermetrics sha256 in force is {value}\n" for value in samplers)


@dataclasses.dataclass(frozen=True)
class SlotVerdict:
    slot: str
    verdict: str = "pass"
    pre_raw_sha256: str = "1" * 64
    post_raw_sha256: str = "2" * 64


@dataclasses.dataclass(frozen=True)
class Verdict:
    session_id: str
    status: str
    slots: tuple


def epoch(build=OLD):
    fields = {name: "synthetic" for name in ledger.IDENTITY_EPOCH_FIELDS}
    return {**fields, "os_build": build, "sampling_interval_ms": 100}


def bindings(build=OLD):
    return {**{name: "synthetic" for name in ledger.T1_FIELDS},
            "os_build": build, "powermetrics_sha256": SAMPLER_PIN}


class HarvestBuildGate(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.night = self.base / "night-custody" / NIGHT
        self.root = self.base / "measurement"
        self.runs = self.root / "runs"
        (self.night / "night").mkdir(parents=True)
        self.runs.mkdir(parents=True)
        self.sessions, self.observations, self.receipts = {}, [], []
        self.snapshot = SimpleNamespace(
            refusal_reasons=(), bracket_sessions=(), bracket_session_by_id=self.sessions, receipts=self.receipts,
            observations=self.observations, head_sequence=7, head_digest="d" * 64)
        self.calls = []
        self.evidence_reads = {}
        self.plan_bytes = harvest.json_bytes({"plan_id": "plan-derivation"})
        (self.night / "calibration_plan.json").write_bytes(self.plan_bytes)
        exports = {"SESSION_ID": NIGHT, "PLAN_ID": "plan-derivation",
                   "PLAN": str(self.night / "calibration_plan.json"),
                   "PLAN_SHA256": harvest.digest(self.plan_bytes), "RUNS_ROOT": str(self.runs),
                   "WINDOW_CUSTODY_ROOT": str(self.night),
                   "CALIBRATION_LEDGER": str(self.root / "ledger.jsonl"),
                   "LEDGER_HEAD_PIN": str(self.root / "pin.json")}
        wrapper = "\n".join(f"export {key}='{value}'" for key, value in exports.items()) + "\n"
        (self.night / "chain.zsh").write_text(wrapper)
        (self.night / "chain.zsh.sha256").write_text(harvest.digest(wrapper.encode()) + "  chain.zsh\n")
        self.plan = {"schema": "joulewise.night_plan.v2", "schema_version": 2, "plan_id": NIGHT,
                "receipt_class": "DIAGNOSTIC_NO_PACK", "t0_epoch_s": 100.0,
                "authored_epoch_s": 50.0, "window_max_s": 9000, "repo_head": HEAD,
                "measurement_head": HEAD, "measurement_root": str(self.root),
                "custody_root": str(self.night), "chain_path": str(self.night / "chain.zsh"),
                "chain_sha256_path": str(self.night / "chain.zsh.sha256"),
                "registration_path": None}
        (self.night / "night/courier.sent").write_text("sent\n")
        (self.night / "night/chain.exited").write_text('{"exit_code":0,"epoch_s":9000,"monotonic_ns":1}')
        self.archive = self.base / "archive"
        self.registration(revision6=False)
        self.install_stand_ins()

    # ---- synthetic inputs ----

    def registration(self, *, revision6):
        self.revision6 = revision6
        self.prereg = self.base / "registration.md"
        self.write_registration(
            ("# Revision 6 (synthetic)\n" if revision6 else "# Revision 5 (synthetic)\n") + pins(OLD))
        # A Revision 6 plan names the registration the harvest is given; a
        # Revision 5 plan names a synthetic record that carries no count rule.
        pointer = self.base / "plan-registration.json"
        pointer.write_bytes(harvest.json_bytes({"synthetic": True}))
        self.plan["registration_path"] = str(self.prereg if revision6 else pointer)
        (self.night / "night_plan.json").write_bytes(harvest.json_bytes(self.plan))
        self.args = argparse.Namespace(
            plan=self.night / "night_plan.json", custody=self.archive, preregistration=self.prereg,
            preregistration_sha256=harvest.digest(self.prereg.read_bytes()), session_ids=None,
            prior_harvest_record=[])

    def write_registration(self, text):
        """Replace the registration the harvest is given and re-pin its digest."""
        raw = text if isinstance(text, bytes) else text.encode()
        self.prereg.write_bytes(raw)
        if hasattr(self, "args"):
            self.args.preregistration_sha256 = harvest.digest(raw)

    def window(self, name=NIGHT, *, build=OLD, builds=None, sequence=1):
        """Add one finalized derivation window with two synthetic captures."""
        rows = {}
        for index, slot in enumerate(SLOTS):
            capture = self.runs / "instrument_validation" / f"{name}-{slot}"
            (capture / "raw").mkdir(parents=True)
            (capture / SAMPLER).write_bytes(b"\x00".join(
                plistlib.dumps({"elapsed_ns": value * 1_000_000}) for value in LENGTHS_MS))
            (capture / "instrument_evidence.json").write_bytes(harvest.json_bytes(
                {"battery_float": {phase: {"probe_error": False, "passed": True}
                                   for phase in ("pre", "post")}}))
            hashes = self.hashes(capture)
            (capture / "manifest.json").write_bytes(harvest.json_bytes({"artifacts": hashes}))
            this = build if builds is None else builds[index]
            rows[slot] = SimpleNamespace(
                custody_locator=str(capture), bracket_session_id=name, bracket_slot=slot,
                attempt_id=f"{name}-{slot}", content_id="c" * 64, artifact_sha256=hashes,
                classification_disposition="valid", sequence=sequence + 1 + index,
                identity_epoch=epoch(this), t1_bindings=bindings(this))
        self.sessions[name] = SimpleNamespace(
            session_id=name, state="finalized", session_kind="derivation", declared_slots=SLOTS,
            finalized_slots=rows, capability_sequence=sequence, plan_id="plan-derivation",
            plan_sha256=harvest.digest(self.plan_bytes), runs_root=str(self.runs), abort_reason=None)
        self.snapshot.bracket_sessions = tuple(self.sessions.values())
        self.observations.extend(rows.values())
        return self.sessions[name]

    @staticmethod
    def hashes(capture):
        return {name: harvest.digest((capture / name).read_bytes())
                for name in ("instrument_evidence.json", SAMPLER)}

    def install_stand_ins(self):
        issuer = harvest.issuer
        self.target = self.enterContext(patch.object(
            issuer, "legacy_registration_target", wraps=issuer.legacy_registration_target))
        self.load = self.enterContext(patch.object(
            harvest, "load_calibration_ledger_snapshot", side_effect=lambda *a, **k: self.snapshot))
        self.replay = self.enterContext(patch.object(
            battery_float, "authenticate_committed_verdict",
            side_effect=lambda root, *, session, preregistration_sha256: Verdict(
                session.session_id, "pass", tuple(SlotVerdict(slot) for slot in session.finalized_slots))))

        def member(observation):
            # The frozen reader refuses a restricted observation before any open.
            issuer._refuse_restricted_observation(observation)
            capture = Path(observation.custody_locator)
            return (json.loads((capture / "instrument_evidence.json").read_bytes()),
                    json.loads((capture / "manifest.json").read_bytes()))

        self.member = self.enterContext(patch.object(issuer, "_read_member_evidence", side_effect=member))
        self.enterContext(patch.object(harvest, "artifact_hashes", side_effect=self.hashes))
        self.enterContext(patch.object(issuer, "anchor_v3_replay_outcome", return_value=(True, None)))
        self.intervals = self.enterContext(patch.object(
            harvest, "native_intervals_ms", wraps=harvest.native_intervals_ms))
        self.cap = self.enterContext(patch.object(
            harvest.cap_replay_harness, "replay_capture",
            return_value={"cells": 4, "median_frame_ms": 120.0, "ratio": 0.1,
                          "disposition": "resolved", "trigger": None}))
        real_dry_run = issuer.registration_dry_run

        def dry_run(snapshot, ids, **options):
            # The frozen count rule stops at its own gate on a restricted
            # history and returns a code. Keep that; stand in for old builds.
            if restricted_sessions(snapshot) or restricted_sessions(snapshot, ids):
                return real_dry_run(snapshot, ids, **options)
            return 0, []

        self.dry_run = self.enterContext(patch.object(issuer, "registration_dry_run", side_effect=dry_run))
        self.declaration = self.enterContext(patch.object(
            issuer, "revision_six_declaration", return_value={"identity_epoch": epoch(OLD)}))
        self.rev6 = [self.enterContext(patch.object(issuer, name, wraps=getattr(issuer, name)))
                     for name in ("revision_six_sessions", "revision_six_records",
                                  "revision_six_count_replay")]
        self.inventory = self.enterContext(patch.object(harvest, "inventory", wraps=harvest.inventory))
        read_bytes, read_text = Path.read_bytes, Path.read_text
        reads, runs = self.evidence_reads, self.runs
        self.registration_reads = []

        def counted(path):
            if runs in path.parents:
                reads[path] = reads.get(path, 0) + 1
            if path == self.prereg:
                self.registration_reads.append("bytes")
            return read_bytes(path)

        def counted_text(path, *args, **options):
            if path == self.prereg:
                self.registration_reads.append("text")
            return read_text(path, *args, **options)

        self.enterContext(patch.object(Path, "read_bytes", counted))
        self.enterContext(patch.object(Path, "read_text", counted_text))

    def runner(self, argv, **options):
        self.calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, HEAD + "\n" if argv[0] == "git" else "", "")

    def run_harvest(self):
        return harvest.harvest(self.args, runner=self.runner, census=lambda **_: Census(),
                               now=lambda: 10000)

    # ---- assertions ----

    def interpretation(self):
        return {"verdict replays": self.replay.call_count, "member reads": self.member.call_count,
                "cap replays": self.cap.call_count, "frame parses": self.intervals.call_count,
                "count rule": self.dry_run.call_count,
                "revision 6 steps": sum(step.call_count for step in self.rev6)}

    def assert_closed(self):
        """Fixed refusal after the stewardship inventory and before any interpretation."""
        self.evidence_reads.clear()
        self.inventory.reset_mock()
        with self.assertRaises(harvest.HarvestRefusal) as caught:
            self.run_harvest()
        self.assertEqual(str(caught.exception), REFUSAL)
        self.assertEqual(set(self.interpretation().values()), {0}, self.interpretation())
        self.assertEqual(self.load.call_count, 1, "one snapshot, loaded once")
        self.assertEqual(self.target.call_count, 1, "the registration target is judged once")
        self.assertEqual(self.inventory.call_count, 2, "only the first inventory of both roots")
        self.assertEqual(set(self.evidence_reads.values()), {1},
                         "each evidence file is hashed once by the inventory and never read again")
        self.assertEqual([call[0] for call in self.calls], ["git"], "no uninstall")
        self.assertFalse(self.archive.exists())
        self.assertFalse(self.archive.with_name("archive.harvest-lock").exists())

    # ---- the restricted build, both revisions ----

    def test_named_25g429_window_refuses_after_inventory_before_interpretation(self):
        for revision6 in (False, True):
            with self.subTest(revision6=revision6):
                self.reset()
                self.registration(revision6=revision6)
                self.window(build=NEW)
                self.assert_closed()

    def test_old_window_refuses_once_the_ledger_holds_the_new_build(self):
        for revision6 in (False, True):
            with self.subTest(revision6=revision6):
                self.reset()
                self.registration(revision6=revision6)
                self.window(EARLIER, build=NEW, sequence=1)
                self.window(build=OLD, sequence=4)
                self.assert_closed()

    def test_restricted_last_slot_refuses_before_the_first_slot_is_read(self):
        self.window(builds=(OLD, NEW))
        self.assert_closed()

    def test_unused_reservation_naming_the_build_closes_the_whole_ledger(self):
        self.window()
        self.receipts.append({
            "event": ledger.BRACKET_SESSION_OPEN_EVENT, "session_id": EARLIER,
            "slots": {"derivation-01": {"identity_epoch": epoch(NEW), "t1_bindings": bindings(NEW)}}})
        self.assert_closed()

    def test_missing_blank_case_whitespace_and_t1_only_variants_refuse(self):
        for label, build in (("missing", None), ("blank", " "), ("lower case", "25g429"),
                             ("outer whitespace", " 25G429\n"), ("not text", 25)):
            for where in ("epoch", "t1"):
                with self.subTest(build=label, where=where):
                    self.reset()
                    session = self.window()
                    row = session.finalized_slots[SLOTS[-1]]
                    target = row.identity_epoch if where == "epoch" else row.t1_bindings
                    if build is None:
                        del target["os_build"]
                    else:
                        target["os_build"] = build
                    self.assert_closed()

    def test_unusable_session_selector_refuses_before_ordering(self):
        self.window()
        for ids in (["", NIGHT], [None, NIGHT], [["nested"], NIGHT], NIGHT):
            with self.subTest(ids=ids):
                self.calls.clear()
                self.load.reset_mock()
                self.target.reset_mock()
                self.args.session_ids = ids
                self.assert_closed()

    def test_ledger_that_cannot_be_inspected_refuses(self):
        self.window()
        del self.snapshot.observations
        self.assert_closed()

    def test_cli_prints_only_the_fixed_refusal(self):
        self.window(build=NEW)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = harvest.main(
                ["--plan", str(self.args.plan), "--custody", str(self.archive),
                 "--preregistration", str(self.prereg),
                 "--preregistration-sha256", self.args.preregistration_sha256],
                runner=self.runner, census=lambda **_: Census(), now=lambda: 10000)
        self.assertEqual((code, out.getvalue(), err.getvalue()), (3, "", f"REFUSED: {REFUSAL}\n"))
        self.assertEqual(set(self.interpretation().values()), {0})
        self.assertFalse(self.archive.exists())

    def test_refusal_leaves_every_source_byte_in_place(self):
        self.window(build=NEW)
        snapshot_before = {path: path.read_bytes() for path in sorted(self.base.rglob("*")) if path.is_file()}
        with self.assertRaises(harvest.HarvestRefusal):
            self.run_harvest()
        snapshot_after = {path: path.read_bytes() for path in sorted(self.base.rglob("*")) if path.is_file()}
        self.assertEqual(snapshot_before, snapshot_after)

    # ---- the supplied registration is an explicit target ----

    REFUSED_REGISTRATIONS = (
        ("restricted build", pins(NEW)),
        ("restricted build, lower case", pins("25g429")),
        ("sentence end", pins("25G429.")),
        ("suffix", pins("25g429-x")),
        ("predecessor only", pins(OLD).replace("os_build:", "predecessor_os_build:")),
        ("glued sampler", pins(OLD, samplers=(SAMPLER_PIN + "0",))),
        ("conflicting quotation", pins(OLD) + 'os_build: "25G429"\n'),
        ("glued Unicode", pins(OLD + "\uff27")),
        ("no build pin", pins()),
        ("two build pins", pins(OLD, NEW)),
        ("two old-looking build pins", pins(OLD, "25G84")),
        ("no sampler pin", pins(OLD, samplers=())),
        ("two sampler pins", pins(OLD, samplers=(SAMPLER_PIN, "6" * 64))),
        ("empty", ""),
        ("not UTF-8", b"\xff\xfe" + pins(OLD).encode()),
    )

    def assert_registration_closed(self):
        """Fixed refusal after the stewardship inventory, with the ledger never loaded."""
        self.evidence_reads.clear()
        self.inventory.reset_mock()
        with patch.object(self.load, "side_effect", AssertionError("unexpected ledger load")), \
             self.assertRaises(harvest.HarvestRefusal) as caught:
            self.run_harvest()
        self.assertEqual(str(caught.exception), REFUSAL)
        self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(caught.exception.__suppress_context__, "the helper's own text is not chained")
        self.assertEqual(set(self.interpretation().values()), {0}, self.interpretation())
        self.assertEqual(self.load.call_count, 0, "refused before the ledger is loaded")
        self.assertEqual(self.inventory.call_count, 2, "only the first inventory of both roots")
        self.assertEqual(set(self.evidence_reads.values()), {1})
        self.assertEqual([call[0] for call in self.calls], ["git"], "no uninstall")
        self.assertFalse(self.archive.exists())
        self.assertFalse(self.archive.with_name("archive.harvest-lock").exists())

    def test_explicit_registration_must_agree_before_harvest_reads(self):
        for label, text in (("old build", pins("25G72")), ("old punctuation", pins(OLD + ".")),
                            ("sampler", pins(OLD, samplers=("4" * 64,)))):
            with self.subTest(case=label):
                self.reset()
                self.registration(revision6=False)
                self.window()
                self.write_registration("# Revision 5 (synthetic)\n" + text)
                with patch.object(self.replay, "side_effect", AssertionError("unexpected replay")):
                    self.assert_closed()

    def test_registration_naming_or_hiding_the_build_refuses_before_the_ledger(self):
        for label, text in self.REFUSED_REGISTRATIONS:
            for revision6 in (False, True):
                with self.subTest(case=label, revision6=revision6):
                    self.reset()
                    self.registration(revision6=revision6)
                    self.window()
                    head = b"# Revision 6 (synthetic)\n" if revision6 else b"# Revision 5 (synthetic)\n"
                    self.write_registration(head + (text if isinstance(text, bytes) else text.encode()))
                    self.assert_registration_closed()

    def test_revision_six_declaration_disagreeing_with_the_prose_refuses(self):
        self.registration(revision6=True)
        self.window()
        for label, declared in (("restricted", NEW), ("other", "25G84")):
            with self.subTest(declared=label):
                self.reset()
                self.window()
                self.declaration.return_value = {"identity_epoch": epoch(declared)}
                self.assert_registration_closed()

    def test_registration_refusal_keeps_no_trace_of_the_helper_text(self):
        self.window()
        self.target.side_effect = harvest.issuer.PrepareRefusal(f"synthetic detail {self.base} {NIGHT}")
        with self.assertRaises(harvest.HarvestRefusal) as caught:
            self.run_harvest()
        self.assertEqual((str(caught.exception), caught.exception.args), (REFUSAL, (REFUSAL,)))
        self.assertIsNone(caught.exception.__cause__)
        self.assertEqual((self.load.call_count, set(self.interpretation().values())), (0, {0}))

    def test_cli_prints_only_the_fixed_refusal_for_a_refused_registration(self):
        self.window()
        self.write_registration("# Revision 5 (synthetic)\n" + pins(OLD, NEW))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = harvest.main(
                ["--plan", str(self.args.plan), "--custody", str(self.archive),
                 "--preregistration", str(self.prereg),
                 "--preregistration-sha256", self.args.preregistration_sha256],
                runner=self.runner, census=lambda **_: Census(), now=lambda: 10000)
        self.assertEqual((code, out.getvalue(), err.getvalue()), (3, "", f"REFUSED: {REFUSAL}\n"))
        self.assertEqual((self.load.call_count, set(self.interpretation().values())), (0, {0}))
        self.assertFalse(self.archive.exists())

    def test_unauthenticated_registration_keeps_its_own_refusal_and_is_not_judged(self):
        self.window()
        self.args.preregistration_sha256 = "0" * 64
        with self.assertRaisesRegex(harvest.HarvestRefusal, "pre-registration authentication failed"):
            self.run_harvest()
        self.assertEqual((self.target.call_count, self.load.call_count), (0, 0))

    def test_registration_is_read_once_and_the_authenticated_text_is_what_is_judged(self):
        for revision6 in (False, True):
            with self.subTest(revision6=revision6):
                self.reset()
                self.registration(revision6=revision6)
                self.window(build=NEW)      # stops at the ledger gate, after the registration steps
                self.registration_reads.clear()
                self.declaration.reset_mock()
                self.assert_closed()
                # One read is authenticated, decoded and judged. A Revision 6 plan
                # also names this file, and its pointer digest check reads it again.
                self.assertEqual(self.registration_reads, ["bytes"] * (2 if revision6 else 1))
                text = self.prereg.read_bytes().decode()
                self.assertEqual(self.target.call_args.args, (text,))
                self.assertEqual(harvest.digest(text.encode()), self.args.preregistration_sha256)
                if revision6:
                    self.assertEqual({call.args for call in self.declaration.call_args_list}, {(text,)})

    def test_real_registration_helper_contract(self):
        issuer = harvest.issuer
        self.assertEqual(issuer.legacy_registration_target("# Revision 5 (synthetic)\n" + pins(OLD)),
                         (OLD, SAMPLER_PIN))
        self.assertEqual(issuer.legacy_registration_target("# Revision 6 (synthetic)\n" + pins(OLD)),
                         (OLD, SAMPLER_PIN))
        for label, text in self.REFUSED_REGISTRATIONS[:-1]:
            with self.subTest(case=label):
                with self.assertRaises(issuer.PrepareRefusal):
                    issuer.legacy_registration_target(text)
        for declared in (NEW, "25G84"):
            self.declaration.return_value = {"identity_epoch": epoch(declared)}
            with self.assertRaises(issuer.PrepareRefusal):
                issuer.legacy_registration_target("# Revision 6 (synthetic)\n" + pins(OLD))
        with self.assertRaises(issuer.PrepareRefusal):
            issuer.legacy_registration_target(None)

    # ---- the two public helpers ----

    def test_r9_helper_refuses_a_restricted_session_before_any_replay(self):
        session = self.window(builds=(OLD, NEW))
        self.evidence_reads.clear()
        with self.assertRaises(harvest.HarvestRefusal) as caught:
            harvest.r9_window(session, "pass")
        self.assertEqual(str(caught.exception), REFUSAL)
        self.assertEqual((self.cap.call_count, self.evidence_reads), (0, {}))

    def test_capture_helper_refuses_a_restricted_session_before_the_first_slot(self):
        session = self.window(builds=(OLD, NEW))
        self.evidence_reads.clear()
        verdict = Verdict(NIGHT, "pass", tuple(SlotVerdict(slot) for slot in SLOTS))
        for r9_captures in (None, {}):
            with self.subTest(r9=r9_captures is not None):
                with self.assertRaises(harvest.HarvestRefusal) as caught:
                    harvest.capture_rows(session, battery=verdict, r9_captures=r9_captures)
                self.assertEqual(str(caught.exception), REFUSAL)
                self.assertEqual((self.member.call_count, self.intervals.call_count,
                                  self.evidence_reads), (0, 0, {}))

    def test_helpers_refuse_a_session_they_cannot_inspect(self):
        verdict = Verdict(NIGHT, "pass", ())
        for broken in (SimpleNamespace(session_id=NIGHT), None,
                       SimpleNamespace(session_id=NIGHT, finalized_slots=["not a mapping"])):
            with self.subTest(session=broken):
                with self.assertRaises(harvest.HarvestRefusal) as caught:
                    harvest.r9_window(broken, "pass")
                self.assertEqual(str(caught.exception), REFUSAL)
                with self.assertRaises(harvest.HarvestRefusal) as caught:
                    harvest.capture_rows(broken, battery=verdict)
                self.assertEqual(str(caught.exception), REFUSAL)

    # ---- old-build controls ----

    def test_old_ledger_revision_five_harvest_is_unchanged(self):
        self.window(EARLIER, sequence=1)
        self.window(sequence=4)
        self.args.session_ids = [EARLIER, NIGHT]
        record = self.run_harvest()
        self.assertEqual(self.interpretation(), {
            "verdict replays": 2, "member reads": 4, "cap replays": 0, "frame parses": 4,
            "count rule": 1, "revision 6 steps": 0})
        self.assertEqual([row["session_id"] for row in record["sessions"]], [EARLIER, NIGHT])
        for row in record["sessions"]:
            self.assertEqual((row["declared"], row["filled"], row["valid"], row["retained"],
                              row["battery"], row["median_of_capture_medians_ms"]),
                             (2, 2, 2, 2, "pass", 120.0))
            self.assertEqual([capture["cadence"] for capture in row["captures"]], ["CONTINUE"] * 2)
        self.assertEqual(record["registration_check"], {"exit_code": 0, "admissible": True})
        self.assertEqual(record["next_window"],
                         {"verdict": "COUNTS_ONLY", "reason": "plan_has_no_derivation_count_rule"})
        self.assertEqual(record["ledger_head"], {"sequence": 7, "head_digest": "d" * 64})
        self.assertEqual(self.load.call_count, 1)
        self.assertEqual(self.target.call_count, 1)
        self.assertEqual(record["preregistration_sha256"], self.args.preregistration_sha256)
        self.assertEqual([call[0] for call in self.calls],
                         ["git", str(self.root / "scripts/install_night_agent.sh")])
        self.assertEqual((self.archive / "harvest.json").read_bytes(), harvest.json_bytes(record))
        self.assertTrue(harvest.copy_matches(record["inventory"]["measurement-runs"],
                                             harvest.inventory(self.archive / "measurement-runs")))

    def test_old_ledger_keeps_its_own_refusals(self):
        self.window()
        self.snapshot.refusal_reasons = ("synthetic_ledger_refusal",)
        with self.assertRaisesRegex(harvest.issuer.PrepareRefusal, "ledger: synthetic_ledger_refusal"):
            self.run_harvest()
        self.snapshot.refusal_reasons = ()
        self.args.session_ids = [NIGHT, EARLIER]
        with self.assertRaisesRegex(harvest.HarvestRefusal, "must end with this window"):
            self.run_harvest()
        self.args.session_ids = [EARLIER, NIGHT]
        with self.assertRaisesRegex(harvest.HarvestRefusal, "registered session missing"):
            self.run_harvest()
        self.assertEqual(self.interpretation()["verdict replays"], 0)
        self.assertFalse(self.archive.exists())

    def test_old_ledger_adverse_verdict_still_governs_counts(self):
        self.window()
        self.replay.side_effect = lambda root, *, session, preregistration_sha256: Verdict(
            session.session_id, "confounded", tuple(SlotVerdict(slot, "confounded") for slot in SLOTS))
        record = self.run_harvest()
        row = record["sessions"][0]
        self.assertEqual((row["valid"], row["disposition_valid"], row["retained"], row["battery"]),
                         (0, 2, 0, "confounded"))

    def test_helpers_are_unchanged_on_an_old_session(self):
        session = self.window()
        record, stops = harvest.r9_window(session, "pass")
        self.assertEqual((record["counted"], record["valid"], stops, self.cap.call_count), (2, 2, [], 2))
        verdict = Verdict(NIGHT, "pass", tuple(SlotVerdict(slot) for slot in SLOTS))
        captures, status = harvest.capture_rows(session, battery=verdict)
        self.assertEqual((status, [row["median_native_frame_ms"] for row in captures],
                          [row["retained"] for row in captures]), ("pass", [120.0, 120.0], [True, True]))

    def test_r9_helper_still_records_a_null_old_session(self):
        session = self.window()
        session.finalized_slots = {}
        session.state, session.abort_reason = "aborted", "window_exhausted"
        record, stops = harvest.r9_window(session, "null_session")
        self.assertEqual((record["captures"], record["abort_reason"], stops, self.cap.call_count),
                         ([], "window_exhausted", [], 0))

    def test_frame_primitive_carries_no_gate(self):
        raw = b"\x00".join(plistlib.dumps({"elapsed_ns": value * 1_000_000}) for value in (999, 100))
        self.assertEqual(harvest.native_intervals_ms(raw), [100.0])

    # ---- helpers ----

    def reset(self):
        """Empty the ledger and captures between subtests."""
        import shutil
        self.sessions.clear()
        self.snapshot.bracket_sessions = ()
        self.observations.clear()
        self.receipts.clear()
        self.calls.clear()
        self.args.session_ids = None
        shutil.rmtree(self.runs / "instrument_validation", ignore_errors=True)
        for stand_in in (self.load, self.replay, self.member, self.cap, self.intervals,
                         self.dry_run, self.inventory, self.target, *self.rev6):
            stand_in.reset_mock()
        self.declaration.return_value = {"identity_epoch": epoch(OLD)}


if __name__ == "__main__":
    unittest.main()
