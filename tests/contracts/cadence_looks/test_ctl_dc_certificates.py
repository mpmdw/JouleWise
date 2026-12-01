"""Synthetic acceptance for the pre-claim DC-in certificates (RL-202 sections 1.5, 1.6 and 2.2; RL-202a section 2).

Every world here is the frozen look-path bundle fixture, or one of freezes 2 and 3's own variants of it. No custody
file is read.
"""

from hashlib import sha256
import json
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
from joulewise.cadence_looks import controls_reader as reader
from joulewise.cadence_looks import controls_time_fields as blind
from joulewise.cadence_looks.controls_analysis import ScriptKind
from joulewise.cadence_looks.controls_inputs import IDS
from joulewise.cadence_looks.controls_layout import GateRefusal
from joulewise.cadence_looks.controls_manifest import canonical
from tests.contracts.cadence_looks import look_path_driver as registrar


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
CLI = ("import sys\n"
       "from joulewise.cadence_looks.controls_dc_certificates import main\n"
       "raise SystemExit(main(sys.argv[1:], synthetic=True))\n")


def digest(raw):
    return sha256(raw).hexdigest()


class World:
    """One synthetic tree: both span copies, their offload manifests outside the copies, and the two Check items."""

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
        self.run_state = base / "RUN_STATE.md"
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

    def common(self, out=None):
        return ["--source", str(self.spans), "--run-state", str(self.run_state),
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

    def cli(self, argv):
        result = subprocess.run([sys.executable, "-B", "-c", CLI, *argv], capture_output=True, check=False,
                                cwd=ROOT)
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
    def test_an_ok_code_that_admission_keeps_out_of_the_dc_fit_still_counts_against_the_quorum(self):
        # Every certificate is ok, yet the blind admission keeps both 128-token legs out of the DC-in fit: DC-in
        # is then left with two levels, and that goes to Ed with no disposition to ask for.
        document = json.loads(certify.routing(fake_inputs(dc_unfit=("L005", "L012")), {}))
        self.assertEqual((document["requests"], document["referrals"]), ([], []))
        self.assertEqual(document["quorum"], dict(gpu_rail=True, cpu_rail=True, rail_sum=True, dc_in=False))
        self.assertEqual(document["routes"], ["ed"])
        self.assertEqual(document["disposition_route"], "closed")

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


class DcCertificateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory(prefix="ctl01-dc-certificates-")
        cls.addClassCleanup(temporary.cleanup)
        cls.base = Path(temporary.name).resolve()
        cls.pristine = cls.base / "pristine"
        FROZEN["unpack"](cls.pristine)

    def world(self, name, build=None):
        directory = self.base / name
        directory.mkdir()
        return World(directory, self.pristine, build)

    @staticmethod
    def freeze2(profile):
        return lambda root: VARIANTS["make"](root, profile)

    @staticmethod
    def freeze3(profile):
        return lambda root: FREEZE3["materialize"](root, profile, FREEZE3["catalog"]()["profiles"][profile])

    def test_certificates_are_stage1_certificates_byte_for_byte(self):
        world = self.world("same-bytes")
        line = world.run()
        self.assertTrue(line.startswith("DC-IN CERTIFICATES ok=12 disposition=0 referral=0 not_dispatched=0 "
                                        "code.ok=12 disposition_route=closed dc_in_quorum=yes routes=none routing_sha256="), line)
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
        self.assertEqual([row["certificate_sha256"] for row in routing["legs"]],
                         [digest(raw) for raw in ours.values()])
        self.assertEqual((routing["kit_sha256"], routing["run_state_sha256"]),
                         (digest(world.kit.read_bytes()), digest(world.run_state.read_bytes())))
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
                # Five hidden legs over three levels keep DC-in without L002.
                self.assertEqual(routing["quorum"], dict.fromkeys(CHANNELS, True))

    def test_dc_in_left_under_four_hidden_legs_over_three_levels_goes_to_ed(self):
        for profile in ("three_left", "two_levels"):
            with self.subTest(profile=profile):
                world = self.world("quorum-" + profile, self.freeze2(profile))
                line = world.run()
                routing = world.routing()
                affected = set(VARIANTS["missing"](profile))
                self.assertEqual({row["leg_id"] for row in routing["requests"]}, affected)
                self.assertEqual(routing["routes"], ["research_lead_disposition", "ed"])
                self.assertEqual(routing["quorum"], dict(gpu_rail=True, cpu_rail=True, rail_sum=True, dc_in=False))
                self.assertIn(" dc_in_quorum=no routes=research_lead_disposition,ed ", line)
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

        with patch.object(reader.meter, "samples", side_effect=refuse), \
                patch.object(reader.meter, "parse_bytes", side_effect=refuse), \
                patch.object(reader.meter, "parse", side_effect=refuse), \
                patch.object(reader.meter, "load", side_effect=refuse), \
                patch.object(reader.meter, "integrate", side_effect=refuse), \
                patch.object(reader, "decoded_stream", side_effect=refuse), \
                patch.object(reader, "_attach_dc", side_effect=refuse), \
                patch.object(reader, "_join_native_rails", side_effect=refuse), \
                patch("json.loads", guarded_loads), patch.object(blind, "_convert", guarded_convert):
            world.run()
        before = {name: json.loads(raw) for name, raw in world.certificates().items()}

        changed = self.world("blind-readings", self.plant_sentinels)
        FROZEN["mutate"](changed.root, None, "tamper_dc_value")
        FROZEN["reanchor"](changed.root, changed.spans / "ctl-01-s01")
        changed.write_checks()
        changed.run()
        after = {name: json.loads(raw) for name, raw in changed.certificates().items()}
        timing = ("dc_code", "H_ns", "candidates", "stream", "dc_times_sha256", "offset_ns", "method")
        for name in before:
            self.assertEqual({key: before[name].get(key) for key in timing},
                             {key: after[name].get(key) for key in timing}, name)
        self.assertNotEqual(before["L001.json"]["stream_sha256"], after["L001.json"]["stream_sha256"])

    @staticmethod
    def plant_sentinels(root):
        """Two opaque values the lexer must pass over unconverted, as the look's own blind guard plants them."""
        span, _, bundle = FROZEN["location"](root, "L002")
        config = json.loads((bundle / "config.json").read_bytes())
        config["run_metadata"]["ambient_temp_c"] = float(SENTINELS[1])
        FROZEN["dump"](bundle / "config.json", config)
        metadata = json.loads((bundle / "metadata.json").read_bytes())
        metadata["config_sha256"] = digest((bundle / "config.json").read_bytes())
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
                                 rb"disposition_route=closed dc_in_quorum=yes routes=none routing_sha256=[0-9a-f]{64}\n$")
        self.assertEqual(stat.S_IMODE((world.private / certify.CERTIFICATES).stat().st_mode), 0o700)
        for path in (world.private / certify.CERTIFICATES).iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

        # A certificate that differs from what the inputs give refuses, and nothing is rewritten.
        target = world.private / certify.CERTIFICATES / "L004.json"
        target.write_bytes(target.read_bytes() + b" ")
        self.assertEqual(world.cli(world.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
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
