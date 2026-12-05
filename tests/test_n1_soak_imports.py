"""N1 soak imports: what pin A read from scripts/align_v4_kit.py, which is not on main.

N1 S0 refused at its soak (RUN_STATE 757). The real R1 driver ``_run`` computes
``segment_bounds`` for every runtime invocation, and ``rearmed_member_bound_s`` imported
``DEADMAN_FACTOR`` from ``scripts.align_v4_kit``. That module exists only on the ALIGN line
(pin A 2d347f721, blob 7d5dd5af). #1007's soak test replaced ``_run``, so no test reached it.

Every lazy ``scripts.align_v4_kit`` import on main has one test here:
  * cadence_r1_rehearsal.py rearmed_member_bound_s (N1 reaches it): now main's
    cadence_r1_runtime.DEADMAN_FACTOR, equal to pin A's kit value;
  * cadence_r1_rehearsal.py w1_inter_member_idle_s, l1_evaluation and run (r1_g0_timeout_s),
    cadence_r1_registration.py _amendment_chains and validate_receipt: the R1 night driver and
    the W1 registration receipt, which N1 never calls. The soak child drive below proves that.
"""
from __future__ import annotations

import ast
import importlib
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise.align.apple import cadence_r1_registration as registration
from joulewise.align.apple import cadence_r1_runtime as runtime
from joulewise.align.apple import cadence_smc_reader as smc
from joulewise.align.apple import cadence_thermal_desk as thermal_desk
from joulewise.cadence import n1_edge as n1
from joulewise.clock import FakeClock
from scripts import cadence_legs_runner as runner
from scripts import cadence_r1_rehearsal as rehearsal
from scripts import run_align_r1_smoke as smoke

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "n1-edge-inputs.json"
PIN_A = "2d347f721552fe03bdd19f113e7bad7a7c24908e"
PIN_A_KIT = "scripts/align_v4_kit.py"
PIN_A_KIT_BLOB = "7d5dd5af4c62c6e0b9fe237e2fe46a60ec6c935c"
# Pin A's own R1 driver (scripts/align_r1_rehearsal.py at 2d347f721, which imports the kit), run on
# the N1 soak config configs/align/v4/r1_runtime.json (g0_timeout_s 1200, step.deadman_s 1580).
# Recorded as float.hex by the op-n1-soakfix-1205 seat (tmp/drives/probe_numbers.py).
PIN_A_SOAK_NUMBERS = {
    "DEADMAN_FACTOR": "0x1.22ac322291fb4p+0",
    "rearmed_member_bound_s": "0x1.c9ffd8adab9f6p+11",
    "segment_bounds": dict.fromkeys(
        ("d-planning-turn-r-plus-0c", "d-planning-turn-r-plus-2c", "d-planning-turn-r-plus-4c",
         "step-30b", "step-d"), "0x1.683fec56d5cfbp+12"),
    "aba_leg_bound_s": "0x1.2fffec56d5cfbp+12",
    "run_cap_for_soak_argv": "0x1.c980000000000p+10",
    "soak_seconds": "0x1.c200000000000p+10",
    "r1_soak_cap_s": "0x1.e780000000000p+10",
}
# Every function in the N1 soak child's modules that holds an import absent at main, except the one
# fixed here (site -> (module, function)). None of them may run in an N1 soak child.
UNREACHED = {
    "cadence_r1_rehearsal.py:w1_inter_member_idle_s": (rehearsal, "w1_inter_member_idle_s"),   # main :1163
    "cadence_r1_rehearsal.py:night_worst_case_s": (rehearsal, "night_worst_case_s"),           # main :1260
    "cadence_r1_rehearsal.py:l1_evaluation": (rehearsal, "l1_evaluation"),                     # main :1418
    "cadence_r1_rehearsal.py:run": (rehearsal, "run"),                                         # main :1681
    "cadence_r1_registration.py:_amendment_chains": (registration, "_amendment_chains"),       # :385
    "cadence_r1_registration.py:validate_receipt": (registration, "validate_receipt"),         # :516
    "cadence_r1_registration.py:require_registration": (registration, "require_registration"), # :571
    "cadence_r1_registration.py:derive_u3": (registration, "derive_u3"),                       # :581
    "cadence_r1_registration.py:validate_u3": (registration, "validate_u3"),                   # :600
    "cadence_r1_registration.py:desk_diagnostics": (registration, "desk_diagnostics"),         # :774
    "cadence_thermal_desk.py:identical_pair": (thermal_desk, "identical_pair"),                # :314
}
# A function the soak DOES run, patched the same way: proves the sentinels see calls made by name.
REACHED = {"cadence_r1_rehearsal.py:segment_bounds": (rehearsal, "segment_bounds")}


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)


def pin_a_kit_source(test):
    """Pin A's scripts/align_v4_kit.py bytes, verified against the commit when it is present.

    Hosted CI checks out with fetch-depth 0, and pin A is on origin/align/* branches, so the blob
    is there. A shallow local clone skips; CI never skips.
    """
    found = git("cat-file", "blob", PIN_A_KIT_BLOB)
    if found.returncode:
        if os.environ.get("CI"):
            test.fail(f"pin A blob {PIN_A_KIT_BLOB} is not in the CI checkout")
        test.skipTest(f"pin A blob {PIN_A_KIT_BLOB} is not in this clone")
    at_pin = git("rev-parse", f"{PIN_A}:{PIN_A_KIT}")
    if at_pin.returncode == 0:
        test.assertEqual(at_pin.stdout.decode().strip(), PIN_A_KIT_BLOB)
    return found.stdout.decode()


def module_constants(source):
    out = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    out[target.id] = node.value.value
    return out


def soak_config_path():
    doc, _ = n1.read_inputs(INPUTS)
    path, _raw = n1.pinned_input(INPUTS.parent, doc["soak_config"])
    return Path(path)


def soak_argv(config):
    runtime_argv = [sys.executable, "-B", str(ROOT / "scripts/cadence_r1_runtime.py"),
                    "--config", str(config), "--cadence-n1-soak"]
    return runtime_argv + ["--r1-kind", "idle", "--output", "/nonexistent/idle_soak",
                           "--duration-s", str(smoke.soak_seconds())]


class TimedClock(FakeClock):
    def __init__(self):
        super().__init__(1000)
        self.callbacks = []

    def sleep(self, seconds):
        super().sleep(seconds)
        for callback in list(self.callbacks):
            callback()


class HostStub(runtime.ProductionBackend):
    """#1007's hardware stand-in: fake clock, stubbed host commands (the session is real)."""

    def __init__(self, config):
        self.config, self.clock = config, TimedClock()

    def monotonic(self):
        return self.clock.now()

    def run_cmd(self, argv):
        return SimpleNamespace(returncode=0, stdout=f"{os.getpid()} 1 0.0 synthetic\n", stderr="")

    def ticker(self, callback):
        self.clock.callbacks.append(callback)
        return lambda: self.clock.callbacks.remove(callback)

    def session(self, policy, outputs_dir, run_id, *, pm_status=False):
        managed = super().session(policy, outputs_dir, run_id, pm_status=pm_status)
        self.clock.callbacks.append(managed.session.sample)
        managed.on_close = lambda: self.clock.callbacks.remove(managed.session.sample)
        return managed


READER = SimpleNamespace(read=lambda keys: {"values": {key: 28.0 for key in keys}}, close=lambda: None)


class RuntimeInProcess:
    """Popen for the R1 runtime argv only: the real _run keeps its own argv checks, cap and
    communicate; the runtime's main runs in this process on the hardware stand-in."""

    real = subprocess.Popen
    caps = []

    def __new__(cls, args, *rest, **kwargs):
        if "--r1-kind" not in args:
            return cls.real(args, *rest, **kwargs)
        return super().__new__(cls)

    def __init__(self, args, *rest, **kwargs):
        # No real process: a pid no macOS process can hold, and a returncode set even when the runtime
        # raises, so _run's _terminate finds the "child" already reaped and signals nothing.
        self.args, self.pid, self.returncode, self.ran = list(args), 2**31 - 1, None, False

    def communicate(self, timeout=None):
        if self.ran:
            return "", ""
        self.ran = True
        RuntimeInProcess.caps.append((self.args, timeout))
        buf = io.StringIO()
        self.returncode = 1
        self.assert_runtime_entry()
        self.returncode = runtime.main(self.args[3:], backend_factory=HostStub, stdout=buf)
        return buf.getvalue(), ""

    def assert_runtime_entry(self):
        if Path(self.args[2]) != ROOT / "scripts/cadence_r1_runtime.py":
            raise AssertionError(f"unexpected runtime entry {self.args[2]}")

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def send_signal(self, _signum):
        pass

    kill = terminate = lambda self: None


def drive_soak_child(root):
    """The N1 soak child (``cadence_legs_runner.py soak-child --n1-inputs-sha256``) in this process,
    with the real _run, wait_outside_os_batch at a fixed afternoon instant, and the stand-in.
    Returns (rc, {site: mock}) for the UNREACHED sentinels and the REACHED spy."""
    _, sha = n1.read_inputs(INPUTS)
    RuntimeInProcess.caps = []
    patches = [
        patch.object(rehearsal.subprocess, "Popen", RuntimeInProcess),
        patch.object(rehearsal, "_now_local",
                     lambda: rehearsal.datetime(2026, 12, 5, 14, 0, tzinfo=rehearsal.LOCAL_ZONE)),
        patch.object(smc, "Reader", return_value=READER),
        patch.object(runtime, "R1_REGISTRATION", Path(root) / "missing-registration.json"),
    ]
    spies = {}
    for site, (module, attr) in UNREACHED.items():
        spies[site] = patch.object(module, attr, side_effect=AssertionError(f"N1 soak called {site}"))
    for site, (module, attr) in REACHED.items():
        spies[site] = patch.object(module, attr, side_effect=getattr(module, attr))
    started = {}
    for item in patches:
        item.start()
    for site, item in spies.items():
        started[site] = item.start()
    try:
        rc = runner.main(["soak-child", "--output", str(Path(root) / "soak"), "--inputs", str(INPUTS),
                          "--n1-inputs-sha256", sha])
    finally:
        for item in reversed([*patches, *spies.values()]):
            item.stop()
    return rc, started


class PinAKitValueTests(unittest.TestCase):
    """cadence_r1_rehearsal.py rearmed_member_bound_s: the site the N1 soak reaches."""

    def test_deadman_factor_is_the_runtime_constant_and_pin_a_value(self):
        self.assertEqual(runtime.DEADMAN_FACTOR.hex(), PIN_A_SOAK_NUMBERS["DEADMAN_FACTOR"])
        kit = module_constants(pin_a_kit_source(self))
        self.assertEqual(float(kit["DEADMAN_FACTOR"]).hex(), runtime.DEADMAN_FACTOR.hex())
        self.assertEqual(kit["MEMBER_CAP_S"], runtime.MEMBER_CAP_S)

    def test_rearmed_member_bound_reads_no_absent_module(self):
        with patch.dict(sys.modules, {"scripts.align_v4_kit": None}):
            value = rehearsal.rearmed_member_bound_s(1580)
        kit = module_constants(pin_a_kit_source(self))
        expected = rehearsal.ABA_LEG_I_D_BOUND_S + kit["DEADMAN_FACTOR"] * 1580 + rehearsal.LEG_BOUND_MARGIN_S
        self.assertEqual(value.hex(), expected.hex())
        self.assertEqual(value.hex(), PIN_A_SOAK_NUMBERS["rearmed_member_bound_s"])

    def test_soak_numbers_equal_pin_a_for_the_n1_soak_config(self):
        argv = soak_argv(soak_config_path())
        g0, deadman = rehearsal.runtime_g0_timeout_s(argv), rehearsal.runtime_step_deadman_s(argv)
        self.assertEqual({k: v.hex() for k, v in rehearsal.segment_bounds(g0, deadman).items()},
                         PIN_A_SOAK_NUMBERS["segment_bounds"])
        self.assertEqual(rehearsal.aba_leg_bound_s(argv).hex(), PIN_A_SOAK_NUMBERS["aba_leg_bound_s"])
        self.assertEqual(float(smoke.soak_seconds()).hex(), PIN_A_SOAK_NUMBERS["soak_seconds"])
        self.assertEqual(float(smoke.r1_soak_cap_s()).hex(), PIN_A_SOAK_NUMBERS["r1_soak_cap_s"])
        RuntimeInProcess.caps = []

        def record_only(self, timeout=None):
            RuntimeInProcess.caps.append((self.args, timeout))
            self.returncode = 0
            return "{}", ""
        with patch.object(rehearsal.subprocess, "Popen", RuntimeInProcess), \
                patch.object(RuntimeInProcess, "communicate", record_only):
            rehearsal._run(argv)
        self.assertEqual(float(RuntimeInProcess.caps[-1][1]).hex(), PIN_A_SOAK_NUMBERS["run_cap_for_soak_argv"])

    def test_align_v4_kit_stays_off_main(self):
        # The W1/ALIGN kit is pinned on its own line; main must not carry a copy.
        self.assertIsNone(find_spec("scripts.align_v4_kit"))
        self.assertFalse((ROOT / PIN_A_KIT).exists())


class SoakChildDriveTests(unittest.TestCase):
    """The N1 soak child with the REAL _run (segment_bounds, cap, communicate). Fails at 9cc876b53."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root, cls.error, cls.rc, cls.spies = Path(cls.tmp.name), None, None, {}
        try:
            cls.rc, cls.spies = drive_soak_child(cls.root)
        except BaseException as error:  # noqa: BLE001 - reported by every test below
            cls.error = error
        cls.caps = list(RuntimeInProcess.caps)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def assert_drive_completed(self):
        self.assertIsNone(self.error, f"N1 soak child raised {type(self.error).__name__}: {self.error}")
        self.assertEqual(self.rc, 0)

    def test_soak_child_completes_through_the_real_run(self):
        self.assert_drive_completed()
        self.assertTrue((self.root / "soak/soak_reference.json").is_file())
        row = json.loads((self.root / "soak/soak_row.json").read_text())
        self.assertTrue(all(v["settled"] for v in row["soak_detrended"].values()))
        self.assertFalse(row["os_load"]["redo"])
        [(argv, cap)] = self.caps
        self.assertEqual(argv[argv.index("--r1-kind") + 1], "idle")
        self.assertIn("--cadence-n1-soak", argv)
        self.assertEqual(argv[argv.index("--duration-s") + 1], str(smoke.soak_seconds()))
        self.assertEqual(Path(argv[argv.index("--config") + 1]), soak_config_path())
        self.assertEqual(float(cap).hex(), PIN_A_SOAK_NUMBERS["run_cap_for_soak_argv"])

    def test_the_real_run_evaluated_segment_bounds(self):
        # The S0 failure: _run computes segment_bounds for every runtime argv, even with --duration-s.
        self.assert_drive_completed()
        spy = self.spies["cadence_r1_rehearsal.py:segment_bounds"]
        self.assertEqual(spy.call_count, 1)
        self.assertEqual({k: v.hex() for k, v in spy.side_effect(*spy.call_args.args).items()},
                         PIN_A_SOAK_NUMBERS["segment_bounds"])

    def assert_site_not_reached(self, site):
        self.assert_drive_completed()
        self.assertEqual(self.spies[site].call_count, 0, site)

    # One test per site that still imports a module absent at main: the N1 soak child never runs it.
    def test_site_rehearsal_1163_w1_inter_member_idle_s(self):
        self.assert_site_not_reached("cadence_r1_rehearsal.py:w1_inter_member_idle_s")

    def test_site_rehearsal_1260_night_worst_case_s(self):
        self.assert_site_not_reached("cadence_r1_rehearsal.py:night_worst_case_s")

    def test_site_rehearsal_1418_l1_evaluation(self):
        self.assert_site_not_reached("cadence_r1_rehearsal.py:l1_evaluation")

    def test_site_rehearsal_1681_run_r1_g0_timeout_s(self):
        self.assert_site_not_reached("cadence_r1_rehearsal.py:run")

    def test_site_registration_385_amendment_chains(self):
        self.assert_site_not_reached("cadence_r1_registration.py:_amendment_chains")

    def test_site_registration_516_validate_receipt(self):
        self.assert_site_not_reached("cadence_r1_registration.py:validate_receipt")

    def test_site_registration_571_require_registration(self):
        self.assert_site_not_reached("cadence_r1_registration.py:require_registration")

    def test_site_registration_581_derive_u3(self):
        self.assert_site_not_reached("cadence_r1_registration.py:derive_u3")

    def test_site_registration_600_validate_u3(self):
        self.assert_site_not_reached("cadence_r1_registration.py:validate_u3")

    def test_site_registration_774_desk_diagnostics(self):
        self.assert_site_not_reached("cadence_r1_registration.py:desk_diagnostics")

    def test_site_thermal_desk_314_identical_pair(self):
        self.assert_site_not_reached("cadence_thermal_desk.py:identical_pair")

    def test_every_census_site_in_these_modules_has_a_sentinel(self):
        # The step-1 census, restricted to the soak child's modules: every lazy repo import that names
        # a module or symbol absent here is the fixed site, a sentinel above, or the synthetic backend.
        found = set()
        for module in (rehearsal, registration, thermal_desk, runtime, smoke, runner):
            found |= missing_import_sites(Path(module.__file__))
        self.assertEqual(found, set(UNREACHED) | {"cadence_r1_runtime.py:make_backend"})

    def test_site_runtime_1564_synthetic_backend(self):
        # tests/align/r1_synthetic.py (pin A only) loads only for a non-production config; N1's is production.
        config, _sha = runtime.load_config(soak_config_path())
        self.assertEqual(config["backend"], "production")
        with patch.dict(sys.modules, {"tests.align.r1_synthetic": None}):
            self.assertIsInstance(runtime.make_backend(config), runtime.ProductionBackend)


def resolves(module, symbol=None):
    try:
        if find_spec(module) is None:
            return False
    except (ImportError, AttributeError, ValueError):
        return False
    if symbol is None:
        return True
    try:
        if find_spec(f"{module}.{symbol}") is not None:
            return True
    except (ImportError, AttributeError, ValueError):
        pass
    return hasattr(importlib.import_module(module), symbol)


def missing_import_sites(path):
    """file:function of every lazy (in-function) repo import in ``path`` that does not resolve here."""
    out = set()
    tree = ast.parse(path.read_text())
    owner = {}
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(fn):   # outer functions first, so the innermost owner wins
                if child is not fn:
                    owner[child] = fn.name
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or node not in owner:
            continue
        if isinstance(node, ast.ImportFrom):
            if node.level or node.module.split(".")[0] not in ("scripts", "joulewise", "tests"):
                continue
            ok = all(resolves(node.module, alias.name) for alias in node.names)
        else:
            names = [a.name for a in node.names if a.name.split(".")[0] in ("scripts", "joulewise", "tests")]
            ok = all(resolves(name) for name in names)
        if not ok:
            out.add(f"{path.name}:{owner[node]}")
    return out


STANDIN = textwrap.dedent('''
    """Test-only hardware stand-in for the R1 runtime grandchild (tests/test_n1_soak_imports.py)."""
    import os, sys
    from pathlib import Path
    def _chain():
        here = os.path.dirname(os.path.abspath(__file__))
        for entry in sys.path:
            candidate = os.path.join(entry, "sitecustomize.py")
            if entry and os.path.abspath(entry) != here and os.path.isfile(candidate):
                import importlib.util
                spec = importlib.util.spec_from_file_location("_chained_sitecustomize", candidate)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                return
    _chain()
    if sys.argv[1:2] == ["soak-child"] and os.path.basename(sys.argv[0]) == "cadence_legs_runner.py":
        # The soak child refuses a soak that would overlap the OS batch window. Pin its local clock.
        from datetime import datetime
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0]))))
        from scripts import cadence_r1_rehearsal
        moment = datetime.fromisoformat(os.environ["N1_SOAK_TEST_LOCAL"])
        cadence_r1_rehearsal._now_local = lambda: moment
    if sys.argv and os.path.basename(sys.argv[0]) == "cadence_r1_runtime.py":
        root = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))
        sys.path.insert(0, root)
        sys.path.insert(0, os.environ["N1_SOAK_TEST_DIR"])
        import standin_backend
        standin_backend.install()
''')

STANDIN_BACKEND = textwrap.dedent('''
    import os
    from pathlib import Path
    from types import SimpleNamespace
    from joulewise.align.apple import cadence_r1_runtime as runtime, cadence_smc_reader as smc
    from joulewise.clock import FakeClock

    class TimedClock(FakeClock):
        def __init__(self):
            super().__init__(1000)
            self.callbacks = []

        def sleep(self, seconds):
            super().sleep(seconds)
            for callback in list(self.callbacks):
                callback()

    class HostStub(runtime.ProductionBackend):
        def __init__(self, config):
            self.config, self.clock = config, TimedClock()

        def monotonic(self):
            return self.clock.now()

        def run_cmd(self, argv):
            return SimpleNamespace(returncode=0, stdout=f"{os.getpid()} 1 0.0 synthetic\\n", stderr="")

        def ticker(self, callback):
            self.clock.callbacks.append(callback)
            return lambda: self.clock.callbacks.remove(callback)

        def session(self, policy, outputs_dir, run_id, *, pm_status=False):
            managed = super().session(policy, outputs_dir, run_id, pm_status=pm_status)
            self.clock.callbacks.append(managed.session.sample)
            managed.on_close = lambda: self.clock.callbacks.remove(managed.session.sample)
            return managed

    def install():
        reader = SimpleNamespace(read=lambda keys: {"values": {key: 28.0 for key in keys}}, close=lambda: None)
        smc.Reader = lambda *a, **k: reader
        runtime.R1_REGISTRATION = Path(os.environ["N1_SOAK_TEST_DIR"]) / "missing-registration.json"
        runtime.make_backend = HostStub
''')


class SoakChildProcessTests(unittest.TestCase):
    """The step-1 drive as processes: soak-child process -> real _run -> runtime grandchild process.
    Stood in (sitecustomize on PYTHONPATH): the grandchild's hardware and the soak child's local
    clock, pinned so the run never depends on the host's time of day. Fails at 9cc876b53 with the
    S0 traceback."""

    # Afternoon after the 11:45-13:15 window (out) and inside it (the child's own refusal).
    OUT_OF_WINDOW = "2026-12-05T15:00:00-08:00"
    IN_WINDOW = "2026-12-05T12:00:00-08:00"

    def soak_child(self, root, local):
        _, sha = n1.read_inputs(INPUTS)
        env = {**os.environ, "N1_SOAK_TEST_DIR": str(root), "N1_SOAK_TEST_LOCAL": local,
               "PYTHONPATH": os.pathsep.join([str(root), *filter(None, [os.environ.get("PYTHONPATH")])])}
        return subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/cadence_legs_runner.py"), "soak-child",
             "--output", str(root / "soak"), "--inputs", str(INPUTS), "--n1-inputs-sha256", sha],
            cwd=root, env=env, capture_output=True, text=True, timeout=300)

    def fixture(self, directory):
        root = Path(directory)
        (root / "sitecustomize.py").write_text(STANDIN)
        (root / "standin_backend.py").write_text(STANDIN_BACKEND)
        return root

    def test_soak_child_process_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            proc = self.soak_child(root, self.OUT_OF_WINDOW)
            self.assertNotIn("ModuleNotFoundError", proc.stderr)
            self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
            self.assertTrue((root / "soak/soak_reference.json").is_file())
            custody = json.loads((root / "soak/idle_soak/runtime_custody.json").read_text())
            self.assertEqual(custody["status"], "complete")

    def test_pinned_clock_reaches_the_window_check(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.fixture(directory)
            proc = self.soak_child(root, self.IN_WINDOW)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("overlap the 11:45-13:15", proc.stderr)
            self.assertFalse((root / "soak/soak_reference.json").exists())


if __name__ == "__main__":
    unittest.main()
