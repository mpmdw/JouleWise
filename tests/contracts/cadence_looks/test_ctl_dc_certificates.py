"""Synthetic acceptance for the pre-claim DC-in certificates (RL-202 sections 1.5, 1.6 and 2.2; RL-202a section 2).

Every world here is the frozen look-path bundle fixture, or one of freezes 2 and 3's own variants of it. No custody
file is read.
"""

import csv
from dataclasses import replace
import errno
import fcntl
from fractions import Fraction
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from joulewise.cadence_looks import controls_dc_certificates as certify
from joulewise.cadence_looks import controls_inputs as inputs
from joulewise.cadence_looks import controls_reader as reader
from joulewise.cadence_looks import controls_run as worker
from joulewise.cadence_looks import controls_time_fields as blind
from joulewise.cadence_looks import custody_pins
from joulewise.cadence_looks.controls_analysis import ScriptKind
from joulewise.cadence_looks.controls_inputs import IDS
from joulewise.cadence_looks.controls_layout import GateRefusal
from joulewise.cadence_looks.controls_book import ORIGIN
from joulewise.cadence_looks.controls_manifest import canonical
from joulewise.external import km003c_parse
from joulewise.hazards.smc import KEYS as SMC_KEYS
from tests.contracts.cadence_looks import look_path_driver as registrar
from tests.git_fixture import init_git_fixture


HERE = Path(__file__).resolve().parent
FROZEN = runpy.run_path(str(HERE / "look_path/suite/run_suite.py"))
VARIANTS = runpy.run_path(str(HERE / "look_path/suite-v2/fixtures.py"))
FREEZE3 = runpy.run_path(str(HERE / "look_path/suite-v3/bundle_cases.py"))
ROOT = Path(__file__).resolve().parents[3]
SPANS = ("ctl-01-s01", "ctl-01-s02")
REFERRED = {"boot_mismatch", "ambiguous_overlap"}
HIDDEN = {"L002": 512, "L005": 128, "L008": 256, "L009": 512, "L011": 256, "L012": 128}
CHANNELS = ("gpu_rail", "cpu_rail", "rail_sum", "dc_in")
SENTINELS = ("91827.375", "19.8375")
INTEGER_SENTINEL = "9182731"            # an integer-shaped value no wrong-role pin list may have converted
H_CAP_NS = 100_000_000                  # RL-202 section 1.6: H at most 100 ms
STRICT_CLI = ("import sys\n"
              "from joulewise.cadence_looks import controls_dc_certificates as command\n"
              "raise SystemExit(command.main(sys.argv[1:], synthetic=True))\n")
# Every synthetic world sits on one volume, so the CLI used for the other properties waives the separate-volume
# rule alone; test_the_output_must_sit_on_another_volume runs the strict command.
CLI = STRICT_CLI.replace("raise SystemExit", "command._volumes = lambda *_: None\nraise SystemExit")
REAL_VOLUMES = certify._volumes
BOUNDED_TALLY = (b"RAIL ANCHORS rail_anchor.bounded=12 rail_anchor.unknown=0 "
                 b"rail_anchor_not_bounded=0 rail_anchor_missing=0\n")
UNKNOWN_ANCHOR = {
    "status": "unknown", "method": "powermetrics_native_second_rate_aware_set_membership_v1",
    "reason": "clock_anchor_unresolved", "detail": "native_exact_inputs_unavailable",
    "trace_fallback_method": "synthetic_fallback",
}


def digest(raw):
    return sha256(raw).hexdigest()


class Unread:
    """A rail reading the blind path must pass along without looking at it."""

    def __init__(self, text):
        self.text = text

    def _interpreted(self, *_):
        raise AssertionError("a rail reading was interpreted")

    __float__ = __int__ = __index__ = __str__ = __format__ = __bool__ = __hash__ = __eq__ = __lt__ = __len__ = \
        __add__ = __iter__ = __bytes__ = _interpreted


class UnreadText(str):
    """A rail CSV reading cell inside the lexer: its syntax may be matched, its value never converted."""

    def _converted(self, *_):
        raise AssertionError("a rail reading was converted inside the lexer")

    __float__ = __int__ = __index__ = __complex__ = _converted


class PackedSamples:
    """A meter poll's packed samples as the lexer sees them: only each 20-byte sample's two counter bytes may be
    read. Any other offset, a slice, iteration or the buffer protocol is a reading of a measurement field."""

    def __init__(self, raw, seen):
        self.raw, self.seen = raw, seen

    def __len__(self):
        return len(self.raw)

    def __getitem__(self, index):
        if type(index) is not int or index % blind.SAMPLE_BYTES not in (0, 1):
            raise AssertionError("a packed measurement offset was read")
        self.seen.append(None)
        return self.raw[index]

    def __iter__(self):
        raise AssertionError("packed samples were iterated")


def packed_guard(seen):
    """The lexer's ``bytes`` name, replaced so that ``bytes.fromhex`` hands back guarded samples."""
    return SimpleNamespace(fromhex=lambda text: PackedSamples(bytes.fromhex(text), seen))


def reading_guard():
    """The lexer's ``csv`` name, replaced so that each rail row's reading cell refuses any conversion."""
    def reader(stream, **options):
        rows = csv.reader(stream, **options)
        header = next(rows, None)
        if header is not None:
            yield header
        for row in rows:
            yield [row[0], UnreadText(row[1]), *row[2:]] if len(row) > 1 else row
    return SimpleNamespace(reader=reader, Error=csv.Error)


def ruled_h(stream):
    """RL-202 section 1.3's H from the pinned decoder's own view of a stream, computed here by hand."""
    header, trailer, stats = stream.header, stream.trailer, stream.fit.stats
    spread = abs((trailer["end_raw_ns"] - trailer["end_mono_ns"]) - (header["start_raw_ns"] - header["start_mono_ns"]))
    rtt = km003c_parse.FIT_MAX_RTT_MS if stats["filtered"] else stats["request_rtt_ms_max"]
    fit_ns = 1_000_000 * (max(0, -Fraction(stats["excess_latency_ms_min"])) + Fraction(rtt))
    return spread + 1_000_000 + km003c_parse.STEP_MS[header["rate_idx"]] * 1_000_000 + ceil(fit_ns)


class World:
    """One synthetic tree: both span copies, their offload manifests outside the copies, and a clone whose main
    commits the two Check items."""

    def __init__(self, base, pristine, build=None):
        self.base = base
        self.root = base / "source"
        shutil.copytree(pristine, self.root)
        if build is not None:
            build(self.root)
        self.spans = self.root / "spans"
        self.private = base / "private"
        self.private.mkdir(mode=0o700)
        self.kit = self.root / "authority/kit.json"
        self.offload = base / "offload"
        self.offload.mkdir()
        self.book = base / "book"
        self.book.mkdir()
        init_git_fixture(self.book, "--quiet")
        registrar.git(self.book, "remote", "add", "origin", ORIGIN)
        self.run_state = self.book / "RUN_STATE.md"
        self.write_checks()

    def manifest(self, span):
        return self.offload / (span + ".SHA256SUMS")

    def write_checks(self, *, check_digest=None):
        lines = []
        for index, span in enumerate(SPANS, 1):
            copy = self.spans / span
            rows = "".join(f"{digest(path.read_bytes())}  ./{path.relative_to(copy).as_posix()}\n"
                           for path in sorted(copy.rglob("*")) if path.is_file())
            self.manifest(span).write_text(rows)
            named = check_digest or digest(rows.encode())
            lines += [f"{2 * index - 1}. **Synthetic close {span}**",
                      f"{2 * index}. **Synthetic Check {span} {named}**"]
        self.run_state.write_text("\n\n".join(lines) + "\n")
        self.checks_commit = registrar.commit(self.book, "Synthetic Checks")

    def common(self, out=None):
        return ["--source", str(self.spans), "--book", str(self.book), "--checks-commit", self.checks_commit,
                "--runner-commit", registrar.RUNNER, "--out", str(out or self.private)]

    def pins_argv(self, out=None):
        argv = ["pins", *self.common(out)]
        for index, span in enumerate(SPANS, 1):
            argv += ["--span", span, str(2 * index - 1), str(2 * index), str(self.manifest(span))]
        return argv

    def certify_argv(self, *, kit_sha256=None):
        pins = self.private / "input-pins.json"
        return ["certify", *self.common(), "--kit", str(self.kit),
                "--kit-sha256", kit_sha256 or digest(self.kit.read_bytes()),
                "--pins", str(pins), "--pins-sha256", digest(pins.read_bytes())]

    def run(self):
        """Both operations in process; the summary line of ``certify``."""
        certify.run(self.pins_argv())
        return certify.run(self.certify_argv(), synthetic=True)

    def cli(self, argv, *, strict=False):
        result = subprocess.run([sys.executable, "-B", "-c", STRICT_CLI if strict else CLI, *argv],
                                capture_output=True, check=False, cwd=ROOT)
        return result.returncode, result.stdout, result.stderr

    def routing(self):
        return json.loads((self.private / certify.ROUTING).read_bytes())

    def certificates(self, directory=None):
        directory = (directory or self.private) / certify.CERTIFICATES
        return {path.name: path.read_bytes() for path in sorted(directory.iterdir())}

    def disposition(self):
        """A research-lead disposition for exactly the rows this command requested."""
        return json.dumps({"schema": "joulewise.cadence_ctl_dc_disposition.v1", "legs": self.routing()["requests"]},
                          sort_keys=True, separators=(",", ":")).encode()

    def stage1(self, disposition=None):
        """The look's own stage 1, through the frozen registrar, on a fresh copy of this world."""
        source, bench = self.base / "stage-source", self.base / "bench"
        for stale in (source, bench):
            if stale.exists():
                shutil.rmtree(stale)
        shutil.copytree(self.root, source)
        for parent in ("private", "public"):
            (bench / parent / registrar.LOOK).mkdir(parents=True, mode=0o700)
        operations = ["install-v2"]
        if disposition is not None:
            (source / "authority/disposition.json").write_bytes(disposition)
            operations.append("attest-disposition")
        for operation in operations:
            result = subprocess.run([sys.executable, "-B", registrar.__file__, operation, str(source), str(bench),
                                     "none"], capture_output=True, check=False)
            assert (result.returncode, result.stdout, result.stderr) == (0, b"", b""), result
        result = subprocess.run([sys.executable, "-B", registrar.__file__, "stage1", str(source), str(bench), "none"],
                                capture_output=True, check=False)
        return result.returncode, result.stderr, bench / "private" / registrar.LOOK


def fake_inputs(*, codes=None, undispatched=(), dc_unfit=()):
    """The parts of ``make_inputs``'s result that routing reads, for one stated blind admission."""
    codes = codes or {}
    positions, certificates, legs, admissions = {}, {}, [], {}
    for index, leg in enumerate(IDS):
        dispatched = leg not in undispatched
        positions[leg] = {"span_id": "ctl-01-s01" if index < 3 else "ctl-01-s02", "g0_released": dispatched}
        if dispatched:
            certificates[leg] = canonical({"dc_code": codes.get(leg, "ok"), "H_ns": 24_000_000})
        hidden = leg in HIDDEN
        legs.append(SimpleNamespace(index=index, kind=ScriptKind.HIDDEN if hidden else ScriptKind.CPU,
                                    hidden_dose=HIDDEN.get(leg, 0)))
        fit = CHANNELS if hidden and dispatched and codes.get(leg, "ok") == "ok" else CHANNELS[:3] if hidden else ()
        admissions[leg] = SimpleNamespace(fit_channels=tuple(c for c in fit if not (c == "dc_in" and leg in dc_unfit)))
    return SimpleNamespace(sources=SimpleNamespace(positions=positions, certificates=certificates),
                           projection=SimpleNamespace(legs=tuple(legs)), admissions=admissions)


class DcRoutingTests(TestCase):
    def test_anchor_tally_counts_undispatched_position_without_reading_metadata(self):
        undispatched = "L004"

        def terminal(root, check, close_leg, kit_leg, ordinal, *, synthetic):
            leg = kit_leg["leg_id"]
            files = {"metadata": {"path": f"{leg}/metadata.json"}, "config": {"sha256": "c" * 64}}
            return {"g0_released": leg != undispatched, "run_id": f"run-{leg}", "files": files}, None

        def read_metadata(path, entry):
            leg = path.parent.name
            self.assertNotEqual(leg, undispatched)
            return canonical({"run_id": f"run-{leg}", "config_sha256": "c" * 64,
                              "uncertainty_evidence": {"clock_anchor": {"status": "bounded"}}})

        spans = tuple((roster, {"span_id": span}, (None, [{}] * len(roster), None))
                      for roster, span in zip((inputs.PILOT, inputs.REMAINDER), SPANS, strict=True))
        kit = {leg: {"leg_id": leg} for leg in IDS}
        tally = {}
        with patch.object(inputs, "_terminal", terminal), patch.object(inputs, "_read", side_effect=read_metadata) as read:
            terminals, metadata = inputs._collect_rail_anchors(Path("/synthetic"), spans, kit, tally, synthetic=True)
        self.assertEqual(tally, dict(bounded=11, unknown=0, not_bounded=0, missing=1))
        self.assertEqual(set(terminals), set(IDS))
        self.assertEqual(set(metadata), set(IDS) - {undispatched})
        self.assertEqual(read.call_count, 11)

    def test_an_ok_code_that_admission_keeps_out_of_the_dc_fit_still_counts_against_the_quorum(self):
        # Every certificate is ok, yet the blind admission keeps both 128-token legs out of the DC-in fit: DC-in
        # is then left with two levels, and that goes to Ed with no disposition to ask for.
        document = json.loads(certify.routing(fake_inputs(dc_unfit=("L005", "L012")), {}))
        self.assertEqual((document["requests"], document["referrals"]), ([], []))
        self.assertEqual(document["quorum"], dict(gpu_rail=True, cpu_rail=True, rail_sum=True, dc_in=False))
        self.assertEqual(document["routes"], ["ed"])
        self.assertEqual(document["disposition_route"], "closed")
        self.assertFalse(document["disposition_actionable"])

    def test_classes_rows_and_routes(self):
        document = json.loads(certify.routing(
            fake_inputs(codes={"L002": "boot_mismatch", "L008": "stream_unclosed"}, undispatched=("L004",)), {}))
        rows = {row["leg_id"]: row for row in document["legs"]}
        self.assertEqual([rows[leg]["class"] for leg in ("L002", "L004", "L008", "L009")],
                         ["referral", "not_dispatched", "disposition", "ok"])
        self.assertEqual(rows["L004"], dict(leg_id="L004", span_id="ctl-01-s02", dc_code=None, H_ns=None,
                                            certificate_sha256=None, **{"class": "not_dispatched"}))
        pin = digest(canonical({"dc_code": "stream_unclosed", "H_ns": 24_000_000}))
        self.assertEqual(document["requests"], [dict(leg_id="L008", code="stream_unclosed", certificate_sha256=pin)])
        self.assertEqual([row["leg_id"] for row in document["referrals"]], ["L002"])
        # L005 128, L009 512, L011 256, L012 128 still fit DC-in.
        self.assertEqual(document["routes"], ["research_lead_disposition", "research_lead_referral"])
        self.assertEqual(document["disposition_route"], "open")
        self.assertTrue(document["disposition_actionable"])

    def test_a_dc_in_quorum_hold_goes_to_ed_and_asks_no_disposition(self):
        # L008 needs a disposition and L005, L012 sit outside the DC-in fit: DC-in keeps two hidden legs at 512
        # and one at 256. No disposition restores that, so Ed is the route; the eligible leg stays listed for
        # review, and the mandatory referral of L002 stays with the research lead.
        codes = {"L008": "stream_unclosed", "L002": "boot_mismatch"}
        document = json.loads(certify.routing(fake_inputs(codes=codes, dc_unfit=("L005", "L012")), {}))
        self.assertFalse(document["quorum"]["dc_in"])
        self.assertEqual([row["leg_id"] for row in document["requests"]], ["L008"])
        self.assertFalse(document["disposition_actionable"])
        self.assertEqual(document["routes"], ["research_lead_referral", "ed"])
        document = json.loads(certify.routing(fake_inputs(codes={"L008": "stream_unclosed"},
                                                          dc_unfit=("L005", "L012")), {}))
        self.assertEqual(document["routes"], ["ed"])

    def test_the_route_closes_only_when_all_twelve_read_ok(self):
        self.assertEqual(json.loads(certify.routing(fake_inputs(), {}))["disposition_route"], "closed")
        # A referral alone, or a position that was never dispatched, leaves the route open: not all twelve read ok.
        for inputs in (fake_inputs(codes={"L005": "ambiguous_overlap"}), fake_inputs(undispatched=("L004",))):
            self.assertEqual(json.loads(certify.routing(inputs, {}))["disposition_route"], "open")

    def test_an_unknown_code_or_a_dispatched_leg_without_a_certificate_refuses(self):
        with self.assertRaises(GateRefusal):
            certify.routing(fake_inputs(codes={"L002": "unmapped"}), {})
        inputs = fake_inputs()
        del inputs.sources.certificates["L003"]
        with self.assertRaises(GateRefusal):
            certify.routing(inputs, {})


class CheckedSpanTests(TestCase):
    """What makes a pinned span Checked is stated once, in ``custody_pins.checked_span_problems``; stage 1's worker
    and this command both refuse on it. No fixture world: a hand-built pin list and Checks text."""

    @staticmethod
    def pin_list():
        rows = []
        for index, span in enumerate(SPANS, 1):
            row = dict(span_id=span, runner_commit=registrar.RUNNER, close_item=2 * index - 1, check_item=2 * index,
                       files=[dict(path="runner_receipt.json", sha256=digest(span.encode()), size=1)])
            row["offload_manifest_sha256"] = custody_pins.offload_manifest_bytes_sha256(row)
            rows.append(row)
        return canonical(dict(schema=custody_pins.SCHEMA, spans=rows))

    @staticmethod
    def checks(document, **changes):
        """The Checks text for a pin list: per span a Close item and a Check item naming the manifest digest.
        ``changes`` replaces one item's line by number (None drops it)."""
        items = {}
        for span in document["spans"]:
            items[span["close_item"]] = f"{span['close_item']}. **Synthetic close {span['span_id']}**"
            items[span["check_item"]] = (f"{span['check_item']}. **Synthetic Check {span['span_id']} "
                                         f"{span['offload_manifest_sha256']}**")
        items.update({int(key.removeprefix("item")): line for key, line in changes.items()})
        return "\n\n".join(line for _, line in sorted(items.items()) if line is not None) + "\n"

    def stage1_check(self, pins_raw, text):
        """Stage 1's own input check (``controls_run._check_inputs``) on a pin list and the Checks text of its
        authorized commit. ``self.built`` is how many times it went on to build the inputs."""
        commit = "c" * 40
        book = SimpleNamespace(git=lambda *_: (commit + "\n").encode(), blob=lambda *_: text.encode())
        authorization = SimpleNamespace(book=book, revision=commit, verify_authorized_prerequisites=lambda *_: None)
        binding = dict(checks_commit=commit, input_pins_sha256=digest(pins_raw), kit_sha256="0" * 64,
                       runner_commit=registrar.RUNNER)
        files = {"input-pins.json": pins_raw, "issued-kit.json": b"synthetic kit"}
        with patch.object(worker, "_private", lambda path, expected=None, **_: files[path.name]), \
                patch("joulewise.cadence_looks.controls_inputs.make_inputs",
                      return_value=SimpleNamespace(sources=None)) as build:
            try:
                worker._check_inputs(authorization, binding, Path("/synthetic-private"), Path("/synthetic-source"))
            finally:
                self.built = build.call_count

    def test_both_callers_accept_a_checked_pair_and_refuse_every_broken_chain(self):
        raw = self.pin_list()
        document = json.loads(raw)
        first, second = document["spans"]
        full = first["offload_manifest_sha256"]
        good = self.checks(document)
        abbreviated = self.checks(document, item2=f"2. **Synthetic Check {SPANS[0]} {full[:8]}…{full[-3:]}**")
        for text in (good, abbreviated):
            self.assertEqual(custody_pins.checked_span_problems(document, text), [])
            self.assertEqual(certify._checked_pins(raw, text), document)
            self.stage1_check(raw, text)
            self.assertEqual(self.built, 1)
        broken = {
            "the Check item names another digest": dict(item2=f"2. **Synthetic Check {SPANS[0]} {'0' * 64}**"),
            "the Check item names the digest but not the span": dict(item2=f"2. **Synthetic Check {full}**"),
            "the Check item is absent": dict(item2=None),
            "the Close item is absent": dict(item1=None),
            "the Close item names the other span": dict(item1=f"1. **Synthetic close {SPANS[1]}**"),
            "the second span's Close item is absent": dict(item3=None),
            "the second span's Check item names the first span's digest":
                dict(item4=f"4. **Synthetic Check {SPANS[1]} {full}**"),
        }
        self.assertNotEqual(full, second["offload_manifest_sha256"])
        cases = {label: self.checks(document, **changes) for label, changes in broken.items()}
        # An item number that appears twice names no single item.
        cases["the Close item appears twice"] = good + f"\n1. **Synthetic close {SPANS[0]}**\n"
        for label, text in cases.items():
            with self.subTest(case=label):
                self.assertTrue(custody_pins.checked_span_problems(document, text))
                with self.assertRaises(GateRefusal) as caught:
                    certify._checked_pins(raw, text)
                self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")
                with self.assertRaises(GateRefusal) as caught:
                    self.stage1_check(raw, text)
                self.assertEqual((caught.exception.notice, self.built), ("REFUSE PREFLIGHT FREEZE\n", 0))


class CommandWithoutDocstringsTests(TestCase):
    def test_a_usage_error_is_the_closed_token_under_python_OO(self):
        # ``python3 -OO`` drops docstrings; the parser must not need one to refuse a usage error by its token.
        result = subprocess.run([sys.executable, "-B", "-OO", "-m", certify.__name__, "pins"],
                                capture_output=True, check=False, cwd=ROOT)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, b"", b"REFUSE DC-CERT USAGE\n"))


class DcCertificateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory(prefix="ctl01-dc-certificates-")
        cls.addClassCleanup(temporary.cleanup)
        cls.base = Path(temporary.name).resolve()
        cls.pristine = cls.base / "pristine"
        FROZEN["unpack"](cls.pristine)
        # Every synthetic world sits on one volume; test_the_output_must_sit_on_another_volume restores the rule.
        waiver = patch.object(certify, "_volumes", lambda *_: None)
        waiver.start()
        cls.addClassCleanup(waiver.stop)

    def world(self, name, build=None):
        directory = self.base / name
        directory.mkdir()
        # A world is tens of megabytes and four workers share a CI runner's disk: drop it with its test.
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        return World(directory, self.pristine, build)

    @staticmethod
    def freeze2(profile):
        return lambda root: VARIANTS["make"](root, profile)

    @staticmethod
    def freeze3(profile):
        return lambda root: FREEZE3["materialize"](root, profile, FREEZE3["catalog"]()["profiles"][profile])

    def test_both_readers_accept_writer_plan_rows(self):
        world = self.world("writer-plan")
        for leg in IDS:
            _, runtime, _ = FROZEN["location"](world.root, leg)
            stored_spec = json.loads((runtime.parent / "leg_spec.json").read_bytes())
            plan_row = json.loads((runtime.parent / "leg_record.json").read_bytes())["spec"]
            budget = plan_row.pop("budget_s")
            self.assertIs(type(budget), int)
            self.assertGreater(budget, 0)
            self.assertEqual(plan_row, stored_spec)

        self.assert_both_readers_accept_plan(world)

    def test_both_readers_accept_a_plan_row_without_budget(self):
        world = self.world("legacy-plan", self.rewrite_plan(lambda row: row.pop("budget_s")))
        self.assert_both_readers_accept_plan(world)

    def assert_both_readers_accept_plan(self, world):
        certify.run(world.pins_argv())
        status, stdout, stderr = world.cli(world.certify_argv())
        self.assertEqual((status, stderr), (0, b""))
        self.assertTrue(stdout.startswith(b"DC-IN CERTIFICATES ok=12 "))
        self.assertIn(BOUNDED_TALLY.removeprefix(b"RAIL ANCHORS ").rstrip(), stdout)
        self.assertEqual(world.stage1()[:2], (0, b""))

    @staticmethod
    def rewrite_plan(change):
        def rewrite(root):
            span, runtime, _ = FROZEN["location"](root, "L001")
            path = runtime.parent / "leg_record.json"
            record = json.loads(path.read_bytes())
            change(record["spec"])
            FROZEN["dump"](path, record)
            FROZEN["reanchor"](root, span)

        return rewrite

    def assert_plan_refusal(self, name, change, token):
        world = self.world(name, self.rewrite_plan(change))
        certify.run(world.pins_argv())
        with self.subTest(route="desk"):
            self.assertEqual(world.cli(world.certify_argv()), (2, b"", f"REFUSE DC-CERT {token}\n".encode()))
        with self.subTest(route="stage1"):
            self.assertEqual(world.stage1()[:2], (2, f"REFUSE PREFLIGHT {token}\n".encode()))

    def test_both_readers_bind_every_genuine_spec_field(self):
        _, runtime, _ = FROZEN["location"](self.pristine, "L001")
        stored_spec = json.loads((runtime.parent / "leg_spec.json").read_bytes())
        for key, value in stored_spec.items():
            if key == "script":
                changed = {**value, "recovery_s": value["recovery_s"] + 1}
            elif type(value) is int:
                changed = value + 1
            else:
                changed = value + "-different"
            with self.subTest(field=key):
                self.assert_plan_refusal(f"changed-{key}", lambda row: row.update({key: changed}), "INPUT_BINDING")

    def test_both_readers_require_a_positive_integer_budget(self):
        for name, value in (("float", 1516.0), ("string", "1516"), ("bool", True), ("zero", 0), ("negative", -1)):
            with self.subTest(budget=name):
                self.assert_plan_refusal(f"budget-{name}", lambda row: row.update(budget_s=value), "INPUT_CHANNELS")

    def test_both_readers_omit_only_the_top_level_budget(self):
        self.assert_plan_refusal("extra-member", lambda row: row.update(planner_note=1), "INPUT_BINDING")
        self.assert_plan_refusal("nested-budget", lambda row: row["script"].update(budget_s=1), "INPUT_BINDING")

    def test_certificates_are_stage1_certificates_byte_for_byte(self):
        world = self.world("same-bytes")
        line = world.run()
        self.assertTrue(line.startswith("DC-IN CERTIFICATES ok=12 disposition=0 referral=0 not_dispatched=0 "
                                        "code.ok=12 disposition_route=closed dc_in_quorum=yes routes=none "
                                        "rail_anchor.bounded=12 rail_anchor.unknown=0 rail_anchor_not_bounded=0 "
                                        "rail_anchor_missing=0 routing_sha256="), line)
        status, stderr, private = world.stage1()
        self.assertEqual((status, stderr), (0, b""))
        self.assertEqual((world.private / "input-pins.json").read_bytes(), (private / "input-pins.json").read_bytes())
        ours = world.certificates()
        self.assertEqual(sorted(ours), [f"L{index:03}.json" for index in range(1, 13)])
        self.assertEqual(ours, world.certificates(private))
        routing = world.routing()
        self.assertEqual((routing["routes"], routing["requests"], routing["referrals"]), ([], [], []))
        self.assertEqual({row["class"] for row in routing["legs"]}, {"ok"})
        self.assertEqual(routing["disposition_route"], "closed")
        self.assertEqual(routing["rail_anchor_tally"],
                         {"bounded": 12, "unknown": 0, "not_bounded": 0, "missing": 0})
        self.assertEqual([row["certificate_sha256"] for row in routing["legs"]],
                         [digest(raw) for raw in ours.values()])
        self.assertEqual((routing["kit_sha256"], routing["checks_commit"], routing["run_state_sha256"]),
                         (digest(world.kit.read_bytes()), world.checks_commit, digest(world.run_state.read_bytes())))
        self.assertEqual(routing["close_receipt_sha256"],
                         [digest((world.spans / span / "runner_receipt.json").read_bytes()) for span in SPANS])
        self.assertFalse(routing["disposition_actionable"])
        # An independent oracle for H: the pinned decoder's own view of each leg's selected stream, put through
        # RL-202 section 1.3 by hand here, gives the certificate's H, and it is freeze 3's 24 ms for this fixture.
        for row in routing["legs"]:
            certificate = json.loads(ours[row["leg_id"] + ".json"])
            stream = km003c_parse.parse(world.spans / row["span_id"] / certificate["stream"])
            self.assertEqual((row["H_ns"], certificate["H_ns"]), (ruled_h(stream), ruled_h(stream)))
            self.assertIs(type(certificate["H_ns"]), int)
            self.assertEqual(certificate["H_ns"], 24_000_000)
        # A rerun on the same inputs is a no-op, and its summary is the same line.
        before = {path: path.stat().st_mtime_ns for path in world.private.rglob("*")}
        self.assertEqual(world.run(), line)
        self.assertEqual({path: path.stat().st_mtime_ns for path in world.private.rglob("*")}, before)
        # RL-230 section 6.3 item 5: with all twelve ok the route is closed, and stage 1 refuses any disposition
        # file, even one that names a leg's real certificate digest.
        leg, raw = "L001", ours["L001.json"]
        disposition = json.dumps({"schema": "joulewise.cadence_ctl_dc_disposition.v1",
                                  "legs": [dict(leg_id=leg, code="stream_unclosed", certificate_sha256=digest(raw))]},
                                 sort_keys=True, separators=(",", ":")).encode()
        status, stderr, _ = world.stage1(disposition)
        self.assertEqual((status, stderr), (2, b"REFUSE PREFLIGHT INPUT_CHANNELS\n"))

    @staticmethod
    def replace_rail_anchor(root, leg, anchor):
        span, _, bundle = FROZEN["location"](root, leg)
        path = bundle / "metadata.json"
        metadata = json.loads(path.read_bytes())
        evidence = metadata["uncertainty_evidence"]
        if anchor is None:
            del evidence["clock_anchor"]
        else:
            evidence["clock_anchor"] = anchor
        FROZEN["dump"](path, metadata)
        FROZEN["reanchor"](root, span)

    def test_certify_counts_unresolved_anchors_across_both_spans_and_refuses(self):
        def unresolved(root):
            for leg in ("L001", "L012"):
                self.replace_rail_anchor(root, leg, UNKNOWN_ANCHOR)

        world = self.world("unresolved-anchor", unresolved)
        certify.run(world.pins_argv())
        self.assertEqual(world.cli(world.certify_argv()), (
            2, b"RAIL ANCHORS rail_anchor.bounded=10 rail_anchor.unknown=2 rail_anchor_not_bounded=2 "
               b"rail_anchor_missing=0\n", b"REFUSE DC-CERT INPUT_CHANNELS\n",
        ))
        self.assertEqual({path.name for path in world.private.iterdir()}, {certify.PINS})

    def test_certify_does_not_report_a_partial_tally_for_an_absent_or_invalid_anchor(self):
        for name, anchor in (("absent", None), ("missing-status", {}), ("invalid-status", {"status": "L012"})):
            with self.subTest(name=name):
                world = self.world(name, lambda root: self.replace_rail_anchor(root, "L012", anchor))
                certify.run(world.pins_argv())
                self.assertEqual(world.cli(world.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_CHANNELS\n"))
                self.assertEqual({path.name for path in world.private.iterdir()}, {certify.PINS})

    def test_unknown_anchor_does_not_mask_foreign_metadata_identity(self):
        def foreign_run(root):
            self.replace_rail_anchor(root, "L002", UNKNOWN_ANCHOR)
            span, _, bundle = FROZEN["location"](root, "L007")
            path = bundle / "metadata.json"
            metadata = json.loads(path.read_bytes())
            metadata["run_id"] += "-other-run"
            FROZEN["dump"](path, metadata)
            FROZEN["reanchor"](root, span)

        world = self.world("unknown-foreign-run", foreign_run)
        certify.run(world.pins_argv())
        self.assertEqual(world.cli(world.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertEqual({path.name for path in world.private.iterdir()}, {certify.PINS})

    def test_complete_tally_survives_later_binding_refusal(self):
        world = self.world("later-binding-refusal")
        certify.run(world.pins_argv())
        # Change a payload after pins are bound. The terminal map still agrees with the Check, so the mismatch
        # first appears when the reader opens the rails after collecting the complete anchor tally.
        _, _, bundle = FROZEN["location"](world.root, "L012")
        path = bundle / "power_trace.csv"
        path.write_bytes(path.read_bytes() + b"\n")
        self.assertEqual(world.cli(world.certify_argv()), (2, BOUNDED_TALLY, b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertEqual({path.name for path in world.private.iterdir()}, {certify.PINS})

    def test_each_code_names_what_the_leg_needs(self):
        # Freeze 2's variants for six codes on L002. Its meter_absent variant leaves other legs' streams sampled,
        # which RL-202a section 2 item 4 calls not_bracketed (one of the four superseded assertions), so the
        # genuine meter_absent is freeze 3's span with no streaming sample: all three pilot legs.
        cases = {code: (self.freeze2(code), ("L002",)) for code in VARIANTS["CODES"] - {"meter_absent"}}
        cases["meter_absent"] = (self.freeze3("absent_span"), ("L001", "L002", "L003"))
        for code, (build, affected) in sorted(cases.items()):
            with self.subTest(code=code):
                world = self.world("code-" + code, build)
                world.run()
                routing = world.routing()
                rows = {row["leg_id"]: row for row in routing["legs"]}
                certificates = world.certificates()
                entries = []
                for leg in affected:
                    raw = certificates[leg + ".json"]
                    self.assertEqual(json.loads(raw)["dc_code"], code)
                    entries.append(dict(leg_id=leg, code=code, certificate_sha256=digest(raw)))
                    row = rows.pop(leg)
                    self.assertEqual((row["dc_code"], row["certificate_sha256"]), (code, digest(raw)))
                    self.assertEqual(row["class"], "referral" if code in REFERRED else "disposition")
                self.assertEqual({other["class"] for other in rows.values()}, {"ok"})
                if code in REFERRED:
                    self.assertEqual((routing["referrals"], routing["requests"]), (entries, []))
                    self.assertEqual(routing["routes"], ["research_lead_referral"])
                else:
                    self.assertEqual((routing["requests"], routing["referrals"]), (entries, []))
                    self.assertEqual(routing["routes"], ["research_lead_disposition"])
                    self.assertTrue(routing["disposition_actionable"])
                # Five hidden legs over three levels keep DC-in without L002.
                self.assertEqual(routing["quorum"], dict.fromkeys(CHANNELS, True))

    def test_dc_in_left_under_four_hidden_legs_over_three_levels_goes_to_ed(self):
        for profile in ("three_left", "two_levels"):
            with self.subTest(profile=profile):
                world = self.world("quorum-" + profile, self.freeze2(profile))
                line = world.run()
                routing = world.routing()
                affected = set(VARIANTS["missing"](profile))
                # The eligible legs stay listed for review, but the actionable route is Ed alone.
                self.assertEqual({row["leg_id"] for row in routing["requests"]}, affected)
                self.assertFalse(routing["disposition_actionable"])
                self.assertEqual(routing["routes"], ["ed"])
                self.assertEqual(routing["quorum"], dict(gpu_rail=True, cpu_rail=True, rail_sum=True, dc_in=False))
                self.assertIn(" dc_in_quorum=no routes=ed ", line)
                if profile == "three_left":
                    # Disposing of every requested leg does not get past stage 1: the case is Ed's.
                    status, stderr, _ = world.stage1(world.disposition())
                    self.assertEqual((status, stderr), (2, b"REFUSE PREFLIGHT INPUT_CHANNELS\n"))

    def test_a_disposition_against_these_certificates_is_the_one_stage1_accepts(self):
        world = self.world("disposition", self.freeze2("stream_unclosed"))
        world.run()
        self.assertEqual([row["leg_id"] for row in world.routing()["requests"]], ["L002"])
        status, stderr, _ = world.stage1()
        self.assertEqual((status, stderr), (2, b"REFUSE PREFLIGHT INPUT_CHANNELS\n"))
        status, stderr, private = world.stage1(world.disposition())
        self.assertEqual((status, stderr), (0, b""))
        self.assertEqual(world.certificates(), world.certificates(private))

    def test_a_torn_last_stream_line_is_an_unclosed_stream(self):
        # A writer killed mid-trailer leaves a last line with no newline that json.loads refuses. The pinned
        # decoder ignores it, so the stream has no trailer; the lexer must read the same, and the pilot legs are
        # stream_unclosed (eligible) rather than an INPUT_CHANNELS refusal. The torn bytes are receipt-bound.
        def tear(root):
            span = root / "spans" / SPANS[0]
            stream = FROZEN["meter"](span)
            raw = stream.read_bytes()
            self.assertTrue(raw.endswith(b"}\n"))
            stream.write_bytes(raw[:-40])
            FROZEN["reanchor"](root, span)

        world = self.world("torn-trailer", tear)
        payload = FROZEN["meter"](world.spans / SPANS[0]).read_bytes()
        decoded = km003c_parse.parse_bytes(payload)
        self.assertEqual((decoded.trailer, decoded.errors), (None, []))
        self.assertIsNone(blind.stream_fields(payload, "synthetic")["trailer"])
        line = world.run()
        self.assertIn(" code.ok=9 code.stream_unclosed=3 ", line)
        routing = world.routing()
        self.assertEqual([(row["leg_id"], row["code"]) for row in routing["requests"]],
                         [(leg, "stream_unclosed") for leg in ("L001", "L002", "L003")])
        self.assertEqual(routing["routes"], ["research_lead_disposition"])
        status, stderr, _ = world.stage1()
        self.assertEqual((status, stderr), (2, b"REFUSE PREFLIGHT INPUT_CHANNELS\n"))
        status, stderr, private = world.stage1(world.disposition())
        self.assertEqual((status, stderr), (0, b""))
        self.assertEqual(world.certificates(), world.certificates(private))
        # A torn line that is not the last line is still refused.
        torn = payload.rsplit(b"\n", 1)[0] + b"\n"
        lines = torn.split(b"\n")
        lines.insert(2, lines[1][:-10])
        with self.assertRaises(blind.TimeFieldError):
            blind.stream_fields(b"\n".join(lines), "synthetic")

    def test_no_reading_is_decoded_and_readings_do_not_move_a_code(self):
        refuse = AssertionError("a measurement decoder was called")
        world = self.world("blind", self.plant_sentinels)
        original_loads, original_convert = json.loads, blind._convert

        def guarded_loads(raw, *args, **kwargs):
            text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw
            self.assertFalse(any(value in text for value in SENTINELS), "unprojected JSON decode")
            return original_loads(raw, *args, **kwargs)

        def guarded_convert(kind, text):
            self.assertFalse(any(value in text for value in SENTINELS), "converted a blind value")
            return original_convert(kind, text)

        original_rows = reader.rail_rows
        lexed, counters = [], []

        def guarded_rows(payload):
            # The reading column reaches the blind path only as an object that refuses every interpretation.
            for row in original_rows(payload):
                lexed.append(None)
                yield [row[0], Unread(row[1]), *row[2:]]

        with patch.object(reader.meter, "samples", side_effect=refuse), \
                patch.object(reader.meter, "parse_bytes", side_effect=refuse), \
                patch.object(reader.meter, "parse", side_effect=refuse), \
                patch.object(reader.meter, "load", side_effect=refuse), \
                patch.object(reader.meter, "integrate", side_effect=refuse), \
                patch.object(reader, "decoded_stream", side_effect=refuse), \
                patch.object(reader, "_attach_dc", side_effect=refuse), \
                patch.object(reader, "_join_native_rails", side_effect=refuse), \
                patch.object(reader, "rail_rows", guarded_rows), \
                patch.object(blind, "bytes", packed_guard(counters), create=True), \
                patch.object(blind, "csv", reading_guard()), \
                patch.object(blind, "float", self.refuse_sentinel(float), create=True), \
                patch.object(blind, "int", self.refuse_sentinel(int), create=True), \
                patch("json.loads", guarded_loads), patch.object(blind, "_convert", guarded_convert):
            line = world.run()
        self.assertTrue(lexed, "the rail guard saw no row")
        self.assertTrue(counters, "the packed-sample guard saw no counter")
        self.assertIn(" rail_anchor.bounded=12 rail_anchor.unknown=0 rail_anchor_not_bounded=0 ", line)
        before = {name: json.loads(raw) for name, raw in world.certificates().items()}

        changed = self.world("blind-readings", self.plant_sentinels)
        FROZEN["mutate"](changed.root, None, "tamper_dc_value")
        FROZEN["reanchor"](changed.root, changed.spans / "ctl-01-s01")
        changed.write_checks()
        changed_line = changed.run()
        self.assertEqual(line.rsplit(" routing_sha256=", 1)[0], changed_line.rsplit(" routing_sha256=", 1)[0])
        after = {name: json.loads(raw) for name, raw in changed.certificates().items()}
        timing = ("dc_code", "H_ns", "candidates", "stream", "dc_times_sha256", "offset_ns", "method")
        for name in before:
            self.assertEqual({key: before[name].get(key) for key in timing},
                             {key: after[name].get(key) for key in timing}, name)
        self.assertNotEqual(before["L001.json"]["stream_sha256"], after["L001.json"]["stream_sha256"])

    def refuse_sentinel(self, convert):
        """The lexer's own ``float`` or ``int``, refusing any planted reading."""
        def guarded(value=0, *args):
            self.assertFalse(isinstance(value, str) and any(text in value for text in SENTINELS),
                             "converted a planted reading")
            return convert(value, *args)
        return guarded

    def test_the_packed_sample_and_reading_guards_catch_a_converting_lexer(self):
        # The guards the blind test relies on fail a lexer that reads Vbus and Ibus from the packed samples, or
        # one that converts the rail reading, and pass the pinned lexer.
        world = self.world("guards")
        payload = (world.spans / "ctl-01-s01/hazards/meter/stream-001.jsonl").read_bytes()
        source = ("def _counters(text, where):\n"
                  "    raw = bytes.fromhex(text)\n"
                  "    watts = [int.from_bytes(raw[i + 4:i + 8], 'little') * int.from_bytes(raw[i + 8:i + 12], 'little')\n"
                  "             for i in range(0, len(raw), SAMPLE_BYTES)]\n"
                  "    return tuple(raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), SAMPLE_BYTES))\n")
        mutant = {}
        exec(source, vars(blind), mutant)
        seen = []
        with patch.object(blind, "bytes", packed_guard(seen), create=True):
            self.assertTrue(blind.stream_fields(payload, "synthetic")["polls"])
            with patch.object(blind, "_counters", mutant["_counters"]), self.assertRaises(AssertionError):
                blind.stream_fields(payload, "synthetic")
        _, _, bundle = FROZEN["location"](world.root, "L002")
        rails = (bundle / "power_trace.csv").read_bytes()
        with patch.object(blind, "csv", reading_guard()):
            rows = list(blind.rail_rows(rails))
            self.assertTrue(rows)
            with self.assertRaises(AssertionError):
                float(rows[0][1])

    @staticmethod
    def plant_sentinels(root):
        """Opaque values the blind path must pass over unconverted, as the look's own blind guard plants them: in
        the config and episode JSON, the rail CSV's reading column and the meter stream's SMC values."""
        span, _, bundle = FROZEN["location"](root, "L002")
        rails = bundle / "power_trace.csv"
        header, first, *rest = rails.read_text().split("\n")
        cells = first.split(",")
        cells[header.split(",").index("power_w")] = SENTINELS[0]
        rails.write_text("\n".join([header, ",".join(cells), *rest]))
        stream = span / "hazards/meter/stream-001.jsonl"
        key = next(name for name in SMC_KEYS if name not in ("B0AC", "B0AV"))
        raw = stream.read_bytes()
        assert b'"smc":{}' in raw
        stream.write_bytes(raw.replace(b'"smc":{}', b'"smc":{"%s":%s}' % (key.encode(), SENTINELS[1].encode()), 1))
        config = json.loads((bundle / "config.json").read_bytes())
        config["run_metadata"]["ambient_temp_c"] = float(SENTINELS[1])
        FROZEN["dump"](bundle / "config.json", config)
        metadata = json.loads((bundle / "metadata.json").read_bytes())
        metadata["config_sha256"] = digest((bundle / "config.json").read_bytes())
        metadata["idle_drift_bound_w"] = float(SENTINELS[1])
        FROZEN["dump"](bundle / "metadata.json", metadata)
        episode = json.loads((bundle / "outputs/align_episode.json").read_bytes())
        episode["hardware"]["task_diagnostics"]["evaluation_outputs"]["synthetic_sentinel"] = float(SENTINELS[0])
        FROZEN["dump"](bundle / "outputs/align_episode.json", episode)
        FROZEN["reanchor"](root, span)

    def test_command_prints_counts_only_and_refuses_with_one_token(self):
        world = self.world("cli")
        status, stdout, stderr = world.cli(world.pins_argv())
        self.assertEqual((status, stderr), (0, b""))
        self.assertRegex(stdout, rb"^INPUT PINS spans=2 input_pins_sha256=[0-9a-f]{64}\n$")
        status, stdout, stderr = world.cli(world.certify_argv())
        self.assertEqual((status, stderr), (0, b""))
        self.assertRegex(stdout, rb"^DC-IN CERTIFICATES ok=12 disposition=0 referral=0 not_dispatched=0 code\.ok=12 "
                                 rb"disposition_route=closed dc_in_quorum=yes routes=none "
                                 rb"rail_anchor\.bounded=12 rail_anchor\.unknown=0 rail_anchor_not_bounded=0 "
                                 rb"rail_anchor_missing=0 routing_sha256=[0-9a-f]{64}\n$")
        self.assertEqual(stat.S_IMODE((world.private / certify.CERTIFICATES).stat().st_mode), 0o700)
        for path in (world.private / certify.CERTIFICATES).iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

        # A certificate that differs from what the inputs give refuses, and nothing is rewritten.
        target = world.private / certify.CERTIFICATES / "L004.json"
        target.write_bytes(target.read_bytes() + b" ")
        self.assertEqual(world.cli(world.certify_argv()), (2, BOUNDED_TALLY, b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertTrue(target.read_bytes().endswith(b" "))

        # Usage errors never echo an argument.
        self.assertEqual(world.cli(["certify", "--source", "/synthetic-secret-path"]),
                         (2, b"", b"REFUSE DC-CERT USAGE\n"))
        self.assertEqual(world.cli(["unknown-synthetic-word"]), (2, b"", b"REFUSE DC-CERT USAGE\n"))
        argv = world.certify_argv()
        argv[argv.index("--kit-sha256") + 1] = "synthetic"
        self.assertEqual(world.cli(argv), (2, b"", b"REFUSE DC-CERT USAGE\n"))

    def test_refusals_before_any_certificate(self):
        unchained = self.world("unchained")
        certify.run(unchained.pins_argv())
        unchained.write_checks(check_digest="0" * 64)
        self.assertEqual(unchained.cli(unchained.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertFalse((unchained.private / certify.CERTIFICATES).exists())

        # The kit is refused on its digest before it is decoded.
        wrong_kit = self.world("wrong-kit")
        certify.run(wrong_kit.pins_argv())
        with patch.object(certify, "build_certificates", side_effect=AssertionError("decoded")):
            with self.assertRaises(GateRefusal) as caught:
                certify.run(wrong_kit.certify_argv(kit_sha256="0" * 64), synthetic=True)
        self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")

        # A copy that lacks a file its offload manifest lists cannot be pinned.
        short = self.world("short-copy")
        (short.spans / "ctl-01-s02/hazards/meter/stream-001.jsonl").unlink()
        self.assertEqual(short.cli(short.pins_argv()), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertFalse((short.private / "input-pins.json").exists())

        # A receipt-listed stream absent from the copy and its pins is always fresh (RL-202 2.3), never a code.
        missing = self.world("missing-stream")
        (missing.spans / "ctl-01-s02/hazards/meter/stream-001.jsonl").unlink()
        missing.write_checks()
        certify.run(missing.pins_argv())
        self.assertEqual(missing.cli(missing.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_CHANNELS\n"))
        self.assertFalse((missing.private / certify.CERTIFICATES).exists())

        open_out = self.world("open-out")
        open_out.private.chmod(0o755)
        self.assertEqual(open_out.cli(open_out.pins_argv()), (2, b"", b"REFUSE DC-CERT LAYOUT\n"))
        self.assertEqual(list(open_out.private.iterdir()), [])

    def test_output_never_lands_in_a_copy_and_a_linked_root_refuses(self):
        world = self.world("inside")
        for inside in (world.spans / "private", world.spans / "ctl-01-s01" / "private"):
            inside.mkdir(mode=0o700)
            self.assertEqual(world.cli(world.pins_argv(inside)), (2, b"", b"REFUSE DC-CERT LAYOUT\n"))
            self.assertEqual(list(inside.iterdir()), [])
            inside.rmdir()
        # The source root inside the output directory is the same overlap seen from the other side.
        holder = world.base / "holder"
        holder.mkdir(mode=0o700)
        (holder / "nested").mkdir()
        nested = World(holder / "nested", self.pristine)
        self.assertEqual(nested.cli(nested.pins_argv(holder)), (2, b"", b"REFUSE DC-CERT LAYOUT\n"))
        self.assertEqual(sorted(path.name for path in holder.iterdir()), ["nested"])

        linked = self.world("linked-root")
        alias = linked.base / "alias"
        os.symlink(linked.spans, alias)
        argv = linked.pins_argv()
        argv[argv.index("--source") + 1] = str(alias)
        self.assertEqual(linked.cli(argv), (2, b"", b"REFUSE DC-CERT LAYOUT\n"))
        self.assertFalse((linked.private / "input-pins.json").exists())

    def test_pins_leave_out_an_inner_manifest_and_refuse_a_link(self):
        world = self.world("pins")
        certify.run(world.pins_argv())
        expected = (world.private / "input-pins.json").read_bytes()
        inner = self.world("inner-manifest")
        for span in SPANS:
            shutil.move(inner.manifest(span), inner.spans / span / "SHA256SUMS")
        argv = ["pins", *inner.common()]
        for index, span in enumerate(SPANS, 1):
            argv += ["--span", span, str(2 * index - 1), str(2 * index), str(inner.spans / span / "SHA256SUMS")]
        certify.run(argv)
        self.assertEqual((inner.private / "input-pins.json").read_bytes(), expected)

        for kind in ("file", "directory"):
            with self.subTest(link=kind):
                linked = self.world("linked-" + kind)
                target = "runner_receipt.json" if kind == "file" else "legs"
                os.symlink(target, linked.spans / "ctl-01-s01" / "extra")
                with self.assertRaises(GateRefusal) as caught:
                    certify.run(linked.pins_argv())
                self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")
                self.assertFalse((linked.private / "input-pins.json").exists())

    def test_a_control_file_of_another_role_is_refused_before_it_is_decoded(self):
        world = self.world("wrong-role")
        certify.run(world.pins_argv())
        pins = world.private / "input-pins.json"
        original_loads, original_convert = json.loads, blind._convert
        decoded = []

        planted = (*SENTINELS, INTEGER_SENTINEL)

        def guarded_loads(raw, *args, **kwargs):
            text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw
            decoded.extend(value for value in planted if value in text)
            return original_loads(raw, *args, **kwargs)

        def guarded_convert(kind, text):
            decoded.extend(value for value in planted if value in text)
            return original_convert(kind, text)

        stray = world.base / "stray.json"
        kit = world.kit.read_bytes().rstrip()
        pin_list = json.loads(pins.read_bytes())
        pin_list["spans"][0]["close_item"] = int(INTEGER_SENTINEL)
        marked = json.dumps(pin_list, sort_keys=True, separators=(",", ":")).encode()
        documents = {
            # The issued kit itself with a reading added: right schema and campaign, its own matching digest. Only
            # the kit both close receipts name is decoded.
            "kit with a reading": kit[:-1] + b',"power_w":%s}' % SENTINELS[0].encode(),
            # A pin list of the right shape that names another schema, with its spans first.
            "spans first, other schema": json.dumps(dict(spans=pin_list["spans"], schema="joulewise.other.v1"),
                                                    separators=(",", ":")).encode(),
            # The right schema with a trailing member outside the closed shape.
            "trailing member": marked[:-1] + b',"zz":1}',
            # A reading file handed in as the kit or as the pin list, with its own matching digest.
            "reading": b'{"power_w":%s,"voltage_v":%s}' % (SENTINELS[0].encode(), SENTINELS[1].encode()),
            # A pin list with the right schema and a member outside its closed shape.
            "extra member": pins.read_bytes()[:-1] + b',"power_w":%s}' % SENTINELS[0].encode(),
            # A kit-shaped role probe that names another schema.
            "other schema": b'{"campaign_id":"cl-ctl-01","power_w":%s,"schema":"joulewise.other.v1"}'
                            % SENTINELS[0].encode(),
        }
        for role in ("kit", "pins"):
            for label, document in documents.items():
                with self.subTest(role=role, document=label):
                    decoded.clear()
                    stray.write_bytes(document)
                    argv = world.certify_argv()
                    argv[argv.index("--" + role) + 1] = str(stray)
                    argv[argv.index(f"--{role}-sha256") + 1] = digest(document)
                    with patch("json.loads", guarded_loads), patch.object(blind, "_convert", guarded_convert):
                        with self.assertRaises(GateRefusal) as caught:
                            certify.run(argv, synthetic=True)
                    self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")
                    self.assertEqual(decoded, [])
                    self.assertFalse((world.private / certify.CERTIFICATES).exists())

    def test_the_checks_come_from_a_main_commit_never_from_caller_text(self):
        world = self.world("checks-commit")
        certify.run(world.pins_argv())
        good = world.checks_commit
        # A commit beside main, with the same Check text, is not on main's first-parent line.
        registrar.git(world.book, "checkout", "--quiet", "-b", "side")
        (world.book / "side.txt").write_text("synthetic\n")
        registrar.git(world.book, "add", "side.txt")
        registrar.git(world.book, "-c", "user.email=ctl-fixture@example.invalid", "-c", "user.name=ctl fixture",
                      "commit", "--quiet", "-m", "Synthetic side commit")
        side = registrar.git(world.book, "rev-parse", "HEAD")
        argv = world.certify_argv()
        argv[argv.index("--checks-commit") + 1] = side
        self.assertEqual(world.cli(argv), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        # There is no caller-supplied text flag.
        argv = world.certify_argv()
        argv[argv.index("--book"):argv.index("--book") + 2] = ["--run-state", str(world.run_state)]
        self.assertEqual(world.cli(argv), (2, b"", b"REFUSE DC-CERT USAGE\n"))
        self.assertFalse((world.private / certify.CERTIFICATES).exists())
        argv = world.certify_argv()
        self.assertEqual(argv[argv.index("--checks-commit") + 1], good)
        self.assertEqual(world.cli(argv)[0], 0)

    def test_the_output_must_sit_on_another_volume(self):
        world = self.world("same-volume")
        self.assertEqual(world.cli(world.pins_argv(), strict=True), (2, b"", b"REFUSE DC-CERT LAYOUT\n"))
        self.assertEqual(list(world.private.iterdir()), [])
        with patch.object(certify, "_volumes", REAL_VOLUMES):
            with self.assertRaises(GateRefusal) as caught:
                certify.run(world.pins_argv())
        self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT LAYOUT\n")

    def test_publication_rechecks_the_layout_and_one_publisher_holds_the_lock(self):
        world = self.world("moved")
        destination = world.spans / "ctl-01-s01" / "moved-private"
        original = certify._disjoint
        calls = []

        def move_after_check(private, source):
            original(private, source)
            calls.append(None)
            if len(calls) == 1:
                os.rename(world.private, destination)

        with patch.object(certify, "_disjoint", move_after_check):
            with self.assertRaises(GateRefusal) as caught:
                certify.run(world.pins_argv())
        self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT LAYOUT\n")
        self.assertEqual(list(destination.iterdir()), [])

        # Opening the private directory to others after the first check keeps its identity; the private-root rule
        # is applied again before publication, so nothing is published.
        opened = self.world("opened")
        calls.clear()

        def open_after_check(private, source):
            original(private, source)
            calls.append(None)
            if len(calls) == 1:
                opened.private.chmod(0o755)

        with patch.object(certify, "_disjoint", open_after_check):
            with self.assertRaises(GateRefusal) as caught:
                certify.run(opened.pins_argv())
        self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT LAYOUT\n")
        self.assertEqual(list(opened.private.iterdir()), [])
        opened.private.chmod(0o700)

        held = self.world("held")
        fd = os.open(held.private, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.assertEqual(held.cli(held.pins_argv()), (2, b"", b"REFUSE DC-CERT BUSY\n"))
        finally:
            os.close(fd)
        self.assertEqual(list(held.private.iterdir()), [])

    def test_existing_outputs_are_compared_before_anything_is_created(self):
        world = self.world("publish")
        certify.run(world.pins_argv())
        routing = world.private / certify.ROUTING
        # A routing document that does not match refuses before the certificate directory is made.
        routing.write_bytes(b"prior routing bytes")
        routing.chmod(0o600)
        self.assertEqual(world.cli(world.certify_argv()), (2, BOUNDED_TALLY, b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertFalse((world.private / certify.CERTIFICATES).exists())
        self.assertEqual(routing.read_bytes(), b"prior routing bytes")
        routing.unlink()
        # An interrupted run (certificates, no routing document) completes on the rerun.
        line = world.run()
        expected = routing.read_bytes()
        routing.unlink()
        (world.private / certify.CERTIFICATES / "L012.json").unlink()
        self.assertEqual(world.run(), line)
        self.assertEqual(routing.read_bytes(), expected)
        certificates = world.certificates()
        # A routing document beside an incomplete set refuses, and the set is not completed under it.
        (world.private / certify.CERTIFICATES / "L012.json").unlink()
        self.assertEqual(world.cli(world.certify_argv()), (2, BOUNDED_TALLY, b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertFalse((world.private / certify.CERTIFICATES / "L012.json").exists())

        # A write that fails part way, at the last certificate or at the routing document, leaves nothing at the
        # published name, and the rerun completes the same bytes.
        original_write = certify.write_exclusive
        for target in ("L012.json", certify.ROUTING):
            with self.subTest(interrupted=target):
                interrupted = self.world("interrupted-" + target)
                certify.run(interrupted.pins_argv())
                calls = []

                def torn_write(fd, name, data, mode=0o600):
                    calls.append(name)
                    if len(calls) == (12 if target == "L012.json" else 13):
                        handle = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=fd)
                        os.write(handle, data[:1])
                        os.close(handle)
                        raise OSError(errno.EIO, "synthetic interrupted write")
                    return original_write(fd, name, data, mode)

                with patch.object(certify, "write_exclusive", torn_write):
                    with self.assertRaises(GateRefusal) as caught:
                        certify.run(interrupted.certify_argv(), synthetic=True)
                self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")
                published = (interrupted.private / certify.CERTIFICATES / target if target != certify.ROUTING
                             else interrupted.private / certify.ROUTING)
                self.assertFalse(published.exists())
                self.assertFalse((interrupted.private / certify.ROUTING).exists())
                self.assertComplete(interrupted, certify.run(interrupted.certify_argv(), synthetic=True),
                                    certificates, expected)
                self.assertFalse((interrupted.private / certify.STAGING).exists())

        # Linked into place but not yet unstaged: the rerun drops the staged name and accepts the published file.
        linked = self.world("linked-not-unstaged")
        certify.run(linked.pins_argv())
        real_unlink = os.unlink

        def keep_staged(name, *args, **kwargs):
            if name != certify.ROUTING and kwargs.get("dir_fd") is not None and len(name) == 32:
                raise OSError(errno.EIO, "synthetic interruption before unstaging")
            return real_unlink(name, *args, **kwargs)

        with patch.object(certify.os, "unlink", keep_staged):
            with self.assertRaises(GateRefusal):
                certify.run(linked.certify_argv(), synthetic=True)
        self.assertEqual(os.stat(linked.private / certify.CERTIFICATES / "L001.json").st_nlink, 2)
        self.assertComplete(linked, certify.run(linked.certify_argv(), synthetic=True), certificates, expected)
        self.assertEqual(os.stat(linked.private / certify.CERTIFICATES / "L001.json").st_nlink, 1)

    def assertComplete(self, world, line, certificates, routing):
        """The world's outputs are the complete set another world published from the same fixture: the same
        certificates, and the same routing document but for this world's own Checks commit."""
        published = (world.private / certify.ROUTING).read_bytes()
        self.assertEqual(line, certify.summary(published))
        self.assertEqual(world.certificates(), certificates)
        self.assertEqual(json.loads(published), dict(json.loads(routing), checks_commit=world.checks_commit))

    def test_the_census_keeps_an_unlisted_link_and_checks_both_spans_first(self):
        world = self.world("census-link")
        os.link(world.manifest("ctl-01-s01"), world.spans / "ctl-01-s01" / "unlisted-copy")
        with self.assertRaises(GateRefusal) as caught:
            certify.run(world.pins_argv())
        self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")
        self.assertFalse((world.private / "input-pins.json").exists())

        # A malformed second span refuses before the first span's (missing) manifest is opened.
        ordered = self.world("census-order")
        argv = ordered.pins_argv()
        first = argv.index("--span")
        argv[first + 4] = str(ordered.base / "missing.SHA256SUMS")
        argv[argv.index("--span", first + 1) + 1] = "../synthetic"
        self.assertEqual(ordered.cli(argv), (2, b"", b"REFUSE DC-CERT ROSTER_IDENTIFIER\n"))

        # Both rows are checked together, in the library entry point too, before either manifest is opened: the
        # same Check item, the same Close item or the same span twice is a record stage 1 rejects.
        missing = str(ordered.base / "missing.SHA256SUMS")
        for rows in ([(SPANS[0], 1, 2, missing), (SPANS[1], 3, 2, missing)],
                     [(SPANS[0], 1, 2, missing), (SPANS[1], 1, 4, missing)],
                     [(SPANS[0], 1, 2, missing), (SPANS[0], 3, 4, missing)]):
            with self.subTest(rows=rows):
                with self.assertRaises(GateRefusal) as caught:
                    certify.build_pins(None, rows, "", registrar.RUNNER)
                self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")
        argv = ordered.pins_argv()
        argv[argv.index("--span", first + 1) + 3] = "2"
        self.assertEqual(ordered.cli(argv), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertFalse((ordered.private / "input-pins.json").exists())


class SelectionOracleTests(TestCase):
    """H and the code from hand-derived timing, independent of the fixture's producer (RL-202 sections 1.5-1.6)."""

    timing = SimpleNamespace(start_ns=20, end_ns=80, epoch_minus_monotonic_ns=100, boot_id="same")
    header = dict(start_raw_ns=7, start_mono_ns=0, start_real_ns=100, rate_idx=2, boot_id="same")
    fit = dict(filtered=False, request_rtt_ms_max=79, excess_latency_ms_min=0)

    def stream(self, **changes):
        base = reader.StreamTiming("synthetic", self.header, dict(end_raw_ns=107, end_mono_ns=100), True, self.fit,
                                   (7, 107))
        return replace(base, **changes)

    def test_half_width_cap_and_filtered_h(self):
        self.assertEqual(reader.CAP_NS, H_CAP_NS)
        # The bracket's 100 ms sits exactly on the cap.
        selection = reader.select_dc(self.timing, [self.stream()])
        self.assertEqual((selection.code, selection.evidence()["H_ns"]), ("ok", H_CAP_NS))
        # One more nanosecond of clock spread is over it.
        spread = self.stream(trailer=dict(end_raw_ns=108, end_mono_ns=100))
        selection = reader.select_dc(self.timing, [spread])
        self.assertEqual((selection.code, selection.evidence()["H_ns"]), ("half_width_over_cap", H_CAP_NS + 1))
        # The filtered fit's latency bound replaces the request round trip.
        filtered = replace(spread, fit=dict(self.fit, filtered=True, excess_latency_ms_min=-0.25))
        selection = reader.select_dc(self.timing, [filtered])
        self.assertEqual((selection.code, selection.evidence()["H_ns"]), ("ok", 24_250_001))

    def test_h_and_the_cap_are_checked_when_the_offset_is_unusable(self):
        # RL-202a section 2 item 2: a candidate reports every check it fails. 2 ms of anchor spread leaves no
        # usable offset, yet H is computable: 2 + 1 + 20 + 80 ms = 103 ms, over the cap.
        spread = self.stream(trailer=dict(end_raw_ns=107 + 2_000_000, end_mono_ns=100),
                             fit=dict(self.fit, request_rtt_ms_max=80))
        selection = reader.select_dc(self.timing, [spread])
        candidate, = selection.evidence()["candidates"]
        self.assertEqual((selection.code, candidate["failures"], candidate["H_ns"], selection.evidence()["H_ns"]),
                         ("anchor_unusable", ["anchor_unusable", "half_width_over_cap"], 103_000_000, 103_000_000))
        # Under the cap, the unusable anchor alone is reported, with its H.
        small = replace(spread, fit=dict(self.fit, request_rtt_ms_max=1))
        candidate, = reader.select_dc(self.timing, [small]).evidence()["candidates"]
        self.assertEqual((candidate["failures"], candidate["H_ns"]), (["anchor_unusable"], 24_000_000))
        # With no fit there is no H.
        candidate, = reader.select_dc(self.timing, [replace(spread, fit=None)]).evidence()["candidates"]
        self.assertEqual((candidate["failures"], candidate["H_ns"]), (["anchor_unusable"], None))

    def test_the_reader_recomputes_the_selection_from_every_decoded_stream(self):
        # RL-202 section 1.6: after the claim the pinned decoder's views of every receipt-listed stream must give
        # the plan's selection exactly. A decoder that makes an unselected stream bracket the leg too, or moves a
        # selected sample time, is an integrity failure, not a silent omission or attachment.
        good, other = self.stream(), self.stream(path="other", trailer=None)
        plan = reader.select_dc(self.timing, [good, other])
        certificate = json.loads(canonical(plan.evidence()))
        self.assertEqual(reader.agree_dc(plan, self.timing, [good, other], certificate), plan)
        for decoded in ([good, replace(other, trailer=good.trailer)], [replace(good, host_ns=(7, 108)), other],
                        [good]):
            with self.subTest(decoded=decoded), self.assertRaises(reader.ReaderBindingError):
                reader.agree_dc(plan, self.timing, decoded, certificate)
        for changed in (dict(certificate, dc_code="stream_unclosed"), dict(certificate, H_ns=1),
                        dict(certificate, dc_times_sha256="0" * 64)):
            with self.assertRaises(reader.ReaderBindingError):
                reader.agree_dc(plan, self.timing, [good, other], changed)

    def test_mixed_candidates_take_the_registered_precedence(self):
        unclosed = self.stream(path="unclosed", trailer=None)
        wrong_boot = self.stream(path="other-boot", header=dict(self.header, boot_id="wrong"))
        self.assertEqual(reader.select_dc(self.timing, [unclosed]).code, "stream_unclosed")
        self.assertEqual(reader.select_dc(self.timing, [unclosed, wrong_boot]).code, "boot_mismatch")
        self.assertEqual(reader.select_dc(self.timing, [unclosed, wrong_boot, self.stream()]).code, "ok")
