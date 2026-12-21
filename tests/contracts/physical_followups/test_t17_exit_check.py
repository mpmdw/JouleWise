"""Offline Q1 observations. No job, authentication, launchctl invocation or host probes."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from importlib import import_module
from io import StringIO
from pathlib import Path
import plistlib
import unittest
from unittest.mock import patch

from scripts import t17_launch
from tests.contracts.physical_followups import test_t17_launch as launch


UID = 901
TOKEN = launch.TOKEN
LABEL = "com.joulewise.qual-t17." + TOKEN
TARGET = f"gui/{UID}/{LABEL}"
ROOT = "/private/tmp/jw-q1-" + TOKEN
BOOT = "a23db6e4-f03e-4a89-89eb-f54815c97c81"
BEGIN = f"JW-Q1 BEGIN {TARGET} 302\n".encode()


def output(rc=0, requested=0, text=b"", *, pid=302, target=TARGET):
    return BEGIN + f"JW-Q1 RETURN {target} {pid} {rc} {requested} {len(text)}\n".encode() + text


def failure(text):
    return b"LaunchAgent bootout failed for " + TARGET.encode() + b": " + text + b"\n"


def evidence(code):
    plist, program = code.material(UID, TOKEN)
    before = [1_799_000_000 * 10**9, 500 * 10**9]
    return dict(machine="Mac15,9", build="25G429", plist=plist, program=program,
                begin=dict(boot=BOOT, at=before),
                end=dict(boot=BOOT, at=[v + 3 * 10**9 for v in before]),
                bootstrap=dict(rc=0, out=b"", err=b""), stdout=output(), stderr=b"",
                teardown=b"synthetic private supervision", native=b"uninterpreted original bytes")


class Qualification(unittest.TestCase):
    def setUp(self):
        try:
            self.code = import_module("scripts.t17_exit_check")
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_exit_check":
                raise
            self.fail("missing offline Q1 fixture")

    def inspect(self, data, expected="INCOMPLETE", *, uid=UID, token=TOKEN):
        before = deepcopy(data)
        text = StringIO()
        with redirect_stdout(text), redirect_stderr(text):
            actual = self.code.inspect_trial(uid, token, data)
        self.assertIs(type(actual), str)
        self.assertEqual((actual, text.getvalue()), (expected, ""))
        self.assertEqual(data, before)

    def test_exact_disposable_shape_matches_pinned_job_without_workload(self):
        material = self.code.material(UID, TOKEN)
        self.assertIs(type(material), tuple)
        plist, program = material
        self.assertIs(type(plist), bytes)
        self.assertIs(type(program), bytes)
        self.assertEqual(self.code.material(UID, TOKEN), material)
        job = plistlib.loads(plist)
        _, _, raw, _ = t17_launch._job(launch.ctx(), TOKEN)
        production = plistlib.loads(raw)
        self.assertEqual(set(job), set(production))
        for k in ("RunAtLoad", "ExitTimeOut", "ProcessType", "EnvironmentVariables"):
            self.assertIs(type(job[k]), type(production[k]))
            self.assertEqual(job[k], production[k])
        self.assertEqual((job["RunAtLoad"], job["ExitTimeOut"], job["ProcessType"]),
                         (True, 400, "Interactive"))
        self.assertEqual(job["Label"], LABEL)
        self.assertEqual(job["WorkingDirectory"], ROOT)
        self.assertEqual(job["StandardOutPath"], ROOT + "/stdout.log")
        self.assertEqual(job["StandardErrorPath"], ROOT + "/stderr.log")
        self.assertEqual(job["ProgramArguments"], ["/bin/bash", ROOT + "/wrapper.sh"])
        self.assertNotIn("KeepAlive", job)
        self.assertIn(TARGET.encode(), program)
        self.assertIn(ROOT.encode(), program)
        self.assertIn(b"trap '' TERM INT HUP", program)
        self.assertEqual(program.count(b"/bin/launchctl"), 1)
        for name in (launch.LABEL, launch.REPO, launch.CUSTODY, "bootstrap", "runner.json",
                     "/bin/kill", "/usr/bin/pgrep", "pmset", "Spotlight", "sudo", "eval ",
                     "BASH_ENV", "python", "ssh ", "sleep ", "powermetrics"):
            self.assertNotIn(name.encode(), program + plist)

    def test_preserve_the_pinned_bootout_branch_and_traps(self):
        _, program = self.code.material(UID, TOKEN)
        pin = Path(t17_launch.__file__).with_name("run_align_r0_launchagent.sh").read_bytes()
        branch = pin[pin.index(b'    if bootout_output='):pin.index(b'    exit "$code"')]
        traps = pin[pin.index(b"trap cleanup EXIT"):pin.index(b"# Background + wait")].strip()
        self.assertGreater(len(branch), 360)
        self.assertEqual(program.count(branch), 1)
        self.assertEqual(program.count(traps), 1)
        self.assertLess(program.index(b"trap - EXIT"), program.index(branch))
        self.assertLess(program.index(b"trap '' TERM INT HUP"), program.index(branch))
        self.assertLess(program.index(branch), program.index(b"JW-Q1 RETURN"))
        self.assertLess(program.index(b"JW-Q1 RETURN"), program.index(b'    exit "$code"'))

    def test_no_untrusted_target_or_path(self):
        class Alias(str):
            pass

        data = evidence(self.code)
        for uid in (False, True, 0, -1, 2**31, "901", 901.0):
            with self.subTest(uid=uid):
                self.assertIsNone(self.code.material(uid, TOKEN))
                self.inspect(data, uid=uid)
        for token in (None, False, TOKEN.upper(), Alias(TOKEN), TOKEN + "\n", "x" * 32,
                      "0" * 32, BOOT, TOKEN[:12] + "1" + TOKEN[13:],
                      TOKEN[:16] + "0" + TOKEN[17:], "/etc/fixture", "$(echo bad)", TOKEN.encode()):
            with self.subTest(token=token):
                self.assertIsNone(self.code.material(UID, token))
                self.inspect(data, token=token)
        self.inspect(data, uid=UID + 1)
        self.inspect(data, token=BOOT.replace("-", ""))

    def test_original_material_and_schema_required(self):
        good = evidence(self.code)
        for key in good:
            with self.subTest(omitted=key):
                self.inspect({k: v for k, v in good.items() if k != key})
        for field, value in (("machine", "Mac15,8"), ("build", "25G83"), ("approved", True),
                             ("program", good["program"] + b"\n"), ("plist", good["plist"] + b" "),
                             ("stdout", bytearray(good["stdout"])), ("stderr", ""),
                             ("native", True), ("teardown", {}), ("native", bytearray(b"0"))):
            with self.subTest(field=field):
                self.inspect(dict(good, **{field: value}))
        for field in ("Label", "WorkingDirectory", "ProgramArguments", "ProcessType",
                      "ExitTimeOut", "KeepAlive", "EnvironmentVariables"):
            bad = plistlib.loads(good["plist"])
            bad[field] = True
            self.inspect(dict(good, plist=plistlib.dumps(bad)))
        self.inspect(None)

    def test_same_boot_and_both_clock_coordinates_survive_a_long_wait(self):
        data = evidence(self.code)
        for seconds in (1, 30, 400, 408):
            data["end"]["at"] = [v + seconds * 10**9 for v in data["begin"]["at"]]
            self.inspect(data, "REVIEW_REQUIRED")
        for axis in (0, 1):
            for value in (0, True, 2**63, data["begin"]["at"][axis],
                          data["begin"]["at"][axis] - 1, float(data["end"]["at"][axis])):
                bad = deepcopy(data)
                bad["end"]["at"][axis] = value
                self.inspect(bad)
        for boot in (TOKEN, "x", "00000000-0000-0000-0000-000000000000", 1):
            bad = deepcopy(data)
            bad["begin"]["boot"] = bad["end"]["boot"] = boot
            self.inspect(bad)
        data["end"]["boot"] = "a23db6e4-f03e-4a89-89eb-f54815c97c89"
        self.inspect(data)

    def test_never_infer_success_from_a_missing_or_native_record(self):
        good = evidence(self.code)
        for value in (None, b""):
            self.inspect(dict(good, teardown=value), "TEARDOWN_MISSING")
            self.inspect(dict(good, native=value), "EXIT_RECORD_MISSING")
            self.inspect(dict(good, stdout=BEGIN, native=value), "RETURN_MISSING")
        for raw in (b"0", b"could not find service", b"process was killed", b"status=0"):
            self.inspect(dict(good, native=raw), "REVIEW_REQUIRED")
        self.inspect(good, "REVIEW_REQUIRED")
        self.inspect(dict(good, stdout=b""))
        self.inspect(dict(good, stdout=BEGIN), "RETURN_MISSING")

    def test_bootstrap_errors_do_not_establish_wrapper_or_exit(self):
        data = evidence(self.code)
        for key, value in (("rc", True), ("rc", 0.0), ("rc", -1), ("rc", 256),
                           ("out", ""), ("err", None), ("extra", b"")):
            self.inspect(dict(data, bootstrap=dict(data["bootstrap"], **{key: value})))
        failed = dict(data, bootstrap=dict(rc=5, err=b"synthetic", out=b""))
        self.inspect(failed)
        self.inspect(dict(failed, stdout=b"", stderr=b""), "SUBMISSION_FAILED")
        self.inspect(dict(data, bootstrap=dict(data["bootstrap"], err=b"unexpected")), "DIAGNOSTIC")

    def test_tolerated_missing_labels_and_failures_are_distinct(self):
        data = evidence(self.code)
        for rc, message in ((113, b"Could not find service"), (3, b"no such process")):
            self.inspect(dict(data, stdout=output(rc, 0, message)), "SERVICE_MISSING")
            self.inspect(dict(data, stdout=output(rc, 0, b"other failure")))
            self.inspect(dict(data, stdout=output(rc, 2, b"other failure"),
                              stderr=failure(b"other failure")), "UNLOAD_FAILED")
        for rc in (2, 36, 137, 255):
            text = b"error\nsecond line"
            self.inspect(dict(data, stdout=output(rc, 2, text), stderr=failure(text)), "UNLOAD_FAILED")
            self.inspect(dict(data, stdout=output(rc, 0, b"error")))
        self.inspect(dict(data, stdout=output(0, 2)), "DIAGNOSTIC")
        self.inspect(dict(data, stdout=output(0, 0, b"warning")), "DIAGNOSTIC")
        self.inspect(dict(data, stderr=b"private text"), "DIAGNOSTIC")

    def test_rejected_unload_must_preserve_the_matching_error(self):
        data = evidence(self.code)
        text = b"error\nsecond line"
        data["stdout"] = output(2, 2, text)
        raw = failure(text)
        for stderr in (b"", raw[:-1], raw + raw, raw.replace(TOKEN.encode(), b"other"),
                       failure(b"different"), b"unrelated\n"):
            with self.subTest(stderr=stderr):
                self.inspect(dict(data, stderr=stderr))
        self.inspect(dict(data, stderr=raw), "UNLOAD_FAILED")
        for clean in (output(), output(3, 0, b"no such process"), output(113, 0, b"Could not find service")):
            self.inspect(dict(data, stdout=clean, stderr=raw))

    def test_no_ambiguous_or_partial_transcript(self):
        data = evidence(self.code)
        for raw in (BEGIN + BEGIN, output() * 2, output()[:-1], output() + b"\n", output(pid=303),
                    output().replace(b"302", b"0302"), output().replace(b"302", b"1"),
                    output().replace(b"302", b"2147483648"), output(target=TARGET + "x"),
                    output(target="gui/901/" + launch.LABEL), output(256, 2), output(-1, 2),
                    output(0, 256), output(0, 0, b"\0"), output(0, 0, b"impossible\n"),
                    output(0, 0, b"a\nb")[:-1], output().replace(b" 0 0 0", b" 0 0 00"),
                    output().replace(b"RETURN", b"return"), b"fake\n" + output()):
            with self.subTest(size=len(raw)):
                self.inspect(dict(data, stdout=raw))

    def test_imported_helpers_cannot_call_out_or_write_any_artifacts(self):
        data = evidence(self.code)
        with (patch("builtins.open", side_effect=AssertionError), patch("io.open", side_effect=AssertionError),
              patch("os.open", side_effect=AssertionError), patch("subprocess.Popen", side_effect=AssertionError),
              patch("os.system", side_effect=AssertionError), patch("socket.socket", side_effect=AssertionError)):
            self.assertEqual(self.code.material(UID, TOKEN), (data["plist"], data["program"]))
            self.inspect(data, "REVIEW_REQUIRED")
