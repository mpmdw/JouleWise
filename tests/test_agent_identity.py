"""The shared agent-census matcher (joulewise/agent_identity.py; Opus triple audit F3).

The census probe ``pgrep -a -lf '[c]odex|[c]laude'`` lists every process
whose command line contains one of the substrings.  A window whose custody
root contained one of them (before the T3 prune of 2026-10-07 also ``t3``, as
in an ``attempt3`` id) listed its own processes, and the census stopped the
window for a string.  The live tests start real processes and
build the census line exactly as pgrep prints it (pid, a space, the argv joined
by spaces) from their launch arguments, so they hold on Darwin and Linux alike.
The census-wiring cases use a fixed process table: a synthetic probe result
must not be compared against a later, possibly exited, live process.
"""

from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from joulewise import agent_identity, night_gate
from joulewise.hazards import arm, base

ATTEMPT3_ROOT = "/Users/edr/night-custody/b5-gamma-attempt3/custody"


def _reap(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.kill()
    process.wait()
    for stream in (process.stdin, process.stdout, process.stderr):
        if stream is not None:
            stream.close()


def _live(argv: list[str], *, executable: str | None = None) -> subprocess.Popen:
    """Require a child readiness byte and exact kernel argv; failures never skip."""
    process = subprocess.Popen(argv, executable=executable, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 10
    try:
        if not select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
            raise AssertionError(f"child readiness timed out: {argv!r}")
        if process.stdout.read(1) != b"R":
            raise AssertionError(f"child exited without readiness: {argv!r}")
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise AssertionError(f"child exited before kernel inspection: {argv!r}")
            info = agent_identity.inspect(process.pid)
            if info is not None and info.argv == tuple(argv):
                return process
            time.sleep(0.02)
        raise AssertionError(f"the kernel did not report the child's argv: {argv!r}")
    except BaseException:
        _reap(process)
        raise


def _named_waiter(name: str) -> subprocess.Popen:
    """Keep argv[0] named until parent cleanup, independent of multicall tools."""
    # identify() reads the executable path and argv[0], not comm. On Darwin,
    # sys.executable can be a Python wrapper that re-execs and replaces argv[0].
    # Use the running interpreter's native kernel path instead.
    info = agent_identity.inspect(os.getpid())
    if info is None or not info.executable:
        raise AssertionError("the kernel did not report the interpreter executable")
    # Keep the old census tail for the multiline-record assertion; 60 is an
    # inert argument here, not a lifetime. The child waits on the parent's pipe.
    return _live([name, "-I", "-S", "-u", "-c",
                  "import os; os.write(1, b'R'); os.read(0, 1)", "60"], executable=info.executable)


def _line(process: subprocess.Popen) -> str:
    return f"{process.pid} {' '.join(process.args)}\n"


def _census_probes(stdout: str, exit_code: int = 0):
    def run(argv):
        return night_gate.ProbeResult(tuple(argv), exit_code, stdout, "", 10)
    return SimpleNamespace(run=run, monotonic_ns=lambda: 10)


@contextmanager
def _census_process_table(*rows: agent_identity.ProcessInfo):
    """Run the real matcher with only these fixture PIDs and parent/group links."""
    inspector = {row.pid: row for row in rows}.get
    original_filter = agent_identity.filter_census
    with mock.patch.object(agent_identity, "filter_census", side_effect=lambda text, **kw:
                           original_filter(text, inspector=inspector, **kw)):
        yield


class CensusNoteTests(unittest.TestCase):
    def test_census_note_is_bounded_while_decisions_are_complete(self):
        ignored = [{"pid": i, "reason": "not_agent_executable", "executable": "/bin/zsh"}
                   for i in range(1, 21)]
        ignored.append({"pid": 21, "reason": "own_tree", "executable": "/bin/zsh"})
        census = agent_identity.CensusFilter("", ignored=ignored)
        note = census.note()
        self.assertIn("21 listed process(es)", note)
        self.assertIn("pid 20 not_agent_executable", note)
        self.assertNotIn("pid 21 own_tree", note)
        self.assertTrue(note.endswith("(+1 more)"))
        self.assertEqual((census.ignored[-1]["pid"], census.ignored[-1]["reason"]), (21, "own_tree"))


class AgentIdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        if agent_identity.inspect(os.getpid()) is None:
            self.skipTest("no kernel process reader on this platform")
        self.processes: list[subprocess.Popen] = []
        self.tmp = tempfile.TemporaryDirectory(prefix="agent-identity-")
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self._reap)

    def _reap(self) -> None:
        for process in self.processes:
            _reap(process)

    def spawn(self, argv: list[str]) -> subprocess.Popen:
        process = _live(argv)
        self.processes.append(process)
        return process

    def marker(self, name: str) -> subprocess.Popen:
        """Start a waiter with this basename in the kernel's argv[0]."""
        process = _named_waiter(str(Path(self.tmp.name) / name))
        self.processes.append(process)
        return process

    def window_process(self) -> subprocess.Popen:
        """A live ``run_campaign`` argv[0] under a synthetic attempt3 custody path."""

        root = Path(self.tmp.name) / "night-custody" / "b5-gamma-attempt3" / "custody"
        root.mkdir(parents=True, exist_ok=True)
        process = _named_waiter(str(root / "run_campaign"))
        self.processes.append(process)
        return process

    def test_a_listed_window_process_is_not_an_agent(self):
        process = self.window_process()
        stdout = _line(process)
        observed, refusal = night_gate.agent_census(_census_probes(stdout))
        self.assertIsNone(refusal, observed)
        self.assertEqual((1, ""), (observed.exit_code, observed.stdout))
        self.assertIn(f"pid {process.pid} not_agent_executable", observed.stderr)
        self.assertIn("pgrep exit 0", observed.stderr)

    def test_an_agent_named_process_is_still_an_agent(self):
        window_pid, agent_pid = os.getpid() + 1, os.getpid() + 2
        window_argv = ("/fixture/night-custody/b5-gamma-attempt3/custody/run_campaign", "60")
        window = agent_identity.ProcessInfo(window_pid, 1, window_pid, "/bin/sleep", window_argv)
        window_line = f"{window_pid} {' '.join(window_argv)}\n"
        for name in ("claude", "codex"):
            with self.subTest(name=name):
                agent_argv = (f"/fixture/{name}", "60")
                agent = agent_identity.ProcessInfo(agent_pid, 1, agent_pid, "/bin/sleep", agent_argv)
                agent_line = f"{agent_pid} {' '.join(agent_argv)}\n"
                with _census_process_table(window, agent):
                    observed, refusal = night_gate.agent_census(_census_probes(window_line + agent_line))
                self.assertIsNotNone(refusal)
                self.assertEqual("night_refused_agent_present", refusal.reason)
                self.assertEqual(agent_line, observed.stdout)
                self.assertIn(str(agent_pid), refusal.detail)
                self.assertIn(f"pid {window_pid} not_agent_executable", observed.stderr)

    def test_the_callers_own_tree_is_ignored_even_when_agent_named(self):
        for name in ("claude", "codex"):
            with self.subTest(name=name):
                agent = self.marker(name)
                stdout = _line(agent)
                _, refusal = night_gate.agent_census(_census_probes(stdout))
                self.assertIsNotNone(refusal)
                self.assertEqual("night_refused_agent_present", refusal.reason)
                observed, refusal = night_gate.agent_census(_census_probes(stdout), own_tree_root=os.getpid())
                self.assertIsNone(refusal)
                self.assertIn(f"pid {agent.pid} own_tree", observed.stderr)

    def test_an_undecidable_line_stays_a_hit(self):
        # A pid that is not running, a pid whose argv differs from the line, and
        # a continuation line: none can be decided, so all stay hits.
        stdout = f"99999999 claude\n{os.getpid()} codex --not-my-argv\nsecond line of an argv\n"
        decided = agent_identity.filter_census(stdout)
        self.assertEqual(stdout, decided.kept_text)
        self.assertEqual([], decided.ignored)

    def test_a_multiline_argv_record_is_decided_as_one_record(self):
        process = self.window_process()
        process_line = _line(process)
        decided = agent_identity.filter_census(process_line.replace(" 60\n", "\n60\n"))
        self.assertEqual(process_line.replace(" 60\n", "\n60\n"), decided.kept_text)  # argv differs: kept
        process = self.marker("worker\nb5-gamma-attempt3")
        decided = agent_identity.filter_census(_line(process))
        self.assertEqual("", decided.kept_text)
        self.assertEqual([process.pid], [item["pid"] for item in decided.ignored])

    def test_executable_identity_rules(self):
        cases = {
            ("/Users/edr/.local/share/claude/versions/2.1.289", ("claude",)): True,
            ("/opt/homebrew/lib/node_modules/@openai/codex/vendor/bin/codex-code-mode-host", None): True,
            ("/Applications/ChatGPT.app/Contents/Resources/codex", None): True,
            ("/opt/homebrew/bin/node", ("node", "/opt/homebrew/bin/codex", "exec")): True,
            ("/opt/homebrew/bin/node", ("node", "scripts/claude-bridge-mcp.mjs")): True,
            # A runtime naming an agent anywhere in its arguments (orchestrator ruling, 2026-10-07).
            ("/opt/homebrew/bin/node", ("node", "scripts/run.mjs", "codex")): True,
            ("/bin/zsh", ("/bin/zsh", "-c", "source /Users/edr/.claude/shell-snapshots/x.sh")): False,
            ("/usr/bin/python3", ("python3", "-m", "scripts.run_campaign", ATTEMPT3_ROOT)): False,
        }
        for (executable, argv), expected in cases.items():
            with self.subTest(executable=executable, argv=argv):
                self.assertIs(expected, agent_identity.is_agent(executable, argv))

    def test_an_agent_package_script_run_by_its_real_path_is_an_agent(self):
        """Cold pass 2 N5: ``node .../@anthropic-ai/claude-code/cli.js`` (basename ``cli.js``) was missed."""
        modules = "/opt/homebrew/lib/node_modules"
        cases = {
            ("/opt/homebrew/bin/node", ("node", f"{modules}/@anthropic-ai/claude-code/cli.js", "-p", "x")): True,
            ("/opt/homebrew/bin/node", ("node", "--no-warnings", f"{modules}/@anthropic-ai/claude-code/cli.js")):
                True,
            ("/opt/homebrew/bin/bun", ("bun", "/Users/edr/.bun/install/global/node_modules/@anthropic-ai/"
                                              "claude-agent-sdk/cli.js")): True,
            ("/opt/homebrew/bin/node", ("node", f"{modules}/@openai/codex/dist/main.js", "exec")): True,
            ("/usr/local/bin/node", ("node", "/usr/local/lib/node_modules/claude-code/cli.js")): True,
            # Not agent packages: other scopes, a path that merely mentions an agent, a .claude directory.
            ("/opt/homebrew/bin/node", ("node", f"{modules}/@anthropic-ai/sdk/dist/index.js")): False,
            ("/opt/homebrew/bin/node", ("node", f"{modules}/@openai/agents/cli.js")): False,
            ("/opt/homebrew/bin/node", ("node", "/Users/edr/.claude/hooks/notify.js")): False,
            # The package path as an argument of another script is still an agent: anywhere counts.
            ("/opt/homebrew/bin/node", ("node", "scripts/run.mjs", f"{modules}/@anthropic-ai/claude-code/cli.js")):
                True,
        }
        for (executable, argv), expected in cases.items():
            with self.subTest(argv=argv):
                self.assertIs(expected, agent_identity.is_agent(executable, argv))

    def test_a_runtime_naming_an_agent_anywhere_is_an_agent(self):
        """Orchestrator ruling (2026-10-07): runtime options are never parsed.

        Parsing failed twice: Sol delta audit A4 (``--require <preload>`` read as
        the script) and delta audit 2 R1 (``--trace-require-module all``: ``all``
        read as the script, so real Codex read as no agent and the census clean).
        """
        modules = "/opt/homebrew/lib/node_modules"
        cli = f"{modules}/@anthropic-ai/claude-code/cli.js"
        codex_cli = f"{modules}/@openai/codex/cli.js"
        agents = [
            ("node", "--trace-require-module", "all", codex_cli),  # R1's exact trigger
            ("node", "--trace-require-module", "all", cli, "-p", "x"),
            ("node", "--require", "/tmp/preload.cjs", cli),  # A4's exact trigger
            ("node", "-r", "/tmp/preload.cjs", cli, "-p", "x"),
            ("node", "--import", "/tmp/loader.mjs", cli),
            ("node", "--loader", "/tmp/loader.mjs", "--no-warnings", cli),
            ("node", "--inspect-port", "9229", cli),
            ("node", "-C", "development", cli),
            ("node", "--require", "/tmp/preload.cjs", "/opt/homebrew/bin/codex", "exec"),
            ("node", "--import=/tmp/loader.mjs", cli),
            ("node", "--", cli),
            ("node", "--some-future-option", "/tmp/value", cli),  # an option no table knows
            ("node", "--require", f"{modules}/@anthropic-ai/claude-code/preload.js", "/tmp/app.js"),
            # Inline code that names the package.
            ("node", "-e", f"require('{cli}')"),
            ("node", "--eval", "import('@openai/codex').then(m => m.run())"),
            ("node", "-pe", "require.resolve(\"@anthropic-ai/claude-code\")"),
            ("deno", "eval", "await import('npm:@openai/codex')"),
            # Launchers and install directories seen live on this machine (2026-10-07).
            # The desk dry arm's hit (pid 81281): a Codex seat run by its installed launcher.
            ("node", "/opt/homebrew/bin/codex", "exec", "-m", "gpt-6.1-sol", "-c", "model_reasoning_effort=xhigh",
             "-C", "/Users/edr/code/JouleWise-wt-int5", "-s", "workspace-write", "-o", "/tmp/REPORT.md", "prompt"),
            ("node", "/usr/local/bin/claude", "-p", "x"),
            ("node", "/usr/local/lib/node_modules/claude-code/cli.js"),
            ("node", "/Users/edr/.npm/_npx/d3e0db43a6e4314a/node_modules/.bin/codex", "mcp-server"),
            ("node", "/Users/edr/.local/share/claude/versions/2.1.289/cli.js"),
            ("bun", "--preload", "/tmp/p.ts", "run", f"{modules}/@openai/codex/dist/main.js"),
            ("bun", "x", "@anthropic-ai/claude-code"),
            ("deno", "run", "-A", "npm:@anthropic-ai/claude-code"),
            ("node22", "--trace-require-module", "all", codex_cli),  # a versioned runtime name
        ]
        for argv in agents:
            with self.subTest(argv=argv):
                executable = f"/opt/homebrew/bin/{argv[0]}"
                self.assertEqual("agent", agent_identity.identify(executable, argv))
                self.assertIs(True, agent_identity.is_agent(executable, argv))
        # ``npm exec`` retitles its node process: argv[0] carries the package, the rest is empty.
        npm_exec = ('npm exec @openai/codex@0.153.3 mcp-server -c model="gpt-5.6-sol"', "", "")
        self.assertEqual("agent", agent_identity.identify("/opt/homebrew/Cellar/node/23.7.0/bin/node", npm_exec))
        # A runtime that names no agent but runs code no argument names stays a hit.
        undecided = [
            ("node", "-"),
            ("node", "-e", "process.exit(0)"),
            ("node", "-pe", "1"),
            ("node", "--eval=1"),
            ("bun", "-e", "1"),
            ("deno", "eval", "1"),
        ]
        node = "/opt/homebrew/bin/node"
        for argv in undecided:
            with self.subTest(argv=argv):
                self.assertEqual("undecided", agent_identity.identify(node, argv))
                self.assertIs(True, agent_identity.is_agent(node, argv))
        # Runtime controls: no argument names an agent, so not an agent.
        window = [
            ("node", "somescript.js", "--path", f"{ATTEMPT3_ROOT}/members/m01"),
            ("node", "--trace-require-module", "all", "/tmp/app/cli.js"),
            ("node", "/Users/edr/.claude/hooks/notify.js"),
            ("node", f"{modules}/@anthropic-ai/sdk/dist/index.js"),
            ("node", "--version"),
        ]
        for argv in window:
            with self.subTest(argv=argv):
                self.assertEqual("not_agent", agent_identity.identify(node, argv))
        # Not a runtime: arguments are never read, whatever they name.  These are
        # the window's own shapes (the rendered chain runs /bin/zsh -f and python).
        snapshot = "/Users/edr/.claude/shell-snapshots/snapshot-zsh-1791188896438-of8k3h.sh"
        for executable, argv in (
                ("/usr/bin/python3", ("python3", "-m", "scripts.run_campaign", ATTEMPT3_ROOT)),
                ("/bin/zsh", ("/bin/zsh", "-f", f"{ATTEMPT3_ROOT}/chain.zsh")),
                ("/bin/zsh", ("/bin/zsh", "-c", f"source {snapshot} 2>/dev/null || true && eval 'claude -p x'")),
                ("/opt/homebrew/bin/python3.13", ("python3.13", "-B", "-c", "import x  # codex", "-e",
                                                  f"/Users/edr/.claude/{cli}")),
                ("/private/tmp/b5/measurement/.venv/bin/python", ("python", "-B", "-c", "pass", "--",
                                                                  "/Users/edr/.claude/custody/codex-run"))):
            with self.subTest(argv=argv):
                self.assertEqual("not_agent", agent_identity.identify(executable, argv))

    def test_sol_r1_live_node_launch_is_a_census_hit(self):
        """Delta audit 2 R1, live: a real node process with ``--trace-require-module all``."""
        node = shutil.which("node") or "/opt/homebrew/bin/node"
        if not os.access(node, os.X_OK):
            self.skipTest("no node runtime on this machine")
        package = Path(self.tmp.name) / "node_modules" / "@openai" / "codex"
        package.mkdir(parents=True)
        cli = package / "cli.js"
        cli.write_text("process.stdout.write('R'); setInterval(() => {}, 1000);\n", encoding="utf-8")
        process = self.spawn([node, "--trace-require-module", "all", str(cli)])
        info = agent_identity.inspect(process.pid)
        self.assertEqual("agent", agent_identity.identify(info.executable, info.argv))
        decided = agent_identity.filter_census(_line(process))
        self.assertEqual([(process.pid, "agent_executable")], [(item["pid"], item["reason"]) for item in decided.kept])
        result, refusal = night_gate.agent_census(_census_probes(_line(process)))
        self.assertEqual(0, result.exit_code)
        self.assertIsNotNone(refusal)
        self.assertIn(str(process.pid), result.stdout)

    def test_an_undecided_interpreter_launch_is_kept_with_its_reason(self):
        # A stand-in kernel view: the census line is decided against it as against a live pid.
        rows = {
            4101: ("/opt/homebrew/bin/node", ("node", "-", "b5-gamma-attempt3")),
            4102: ("/opt/homebrew/bin/node", ("node", "--require", "/tmp/preload.cjs",
                                              "/opt/homebrew/lib/node_modules/@anthropic-ai/claude-code/cli.js")),
            4103: ("/opt/homebrew/bin/node", ("node", "scripts/run.mjs", ATTEMPT3_ROOT)),
        }

        def inspector(pid):
            executable, argv = rows[pid]
            return agent_identity.ProcessInfo(pid, 1, pid, executable, argv)

        stdout = "".join(f"{pid} {' '.join(argv)}\n" for pid, (_, argv) in rows.items())
        decided = agent_identity.filter_census(stdout, inspector=inspector)
        self.assertEqual([(4101, "undecided_launch"), (4102, "agent_executable")],
                         [(item["pid"], item["reason"]) for item in decided.kept])
        self.assertEqual([(4103, "not_agent_executable")],
                         [(item["pid"], item["reason"]) for item in decided.ignored])
        self.assertNotIn("4103 ", decided.kept_text)

    def test_the_hazard_arm_census_uses_the_same_matcher(self):
        window_pid, agent_pid = os.getpid() + 1, os.getpid() + 2
        window_argv = ("/fixture/night-custody/b5-gamma-attempt3/custody/run_campaign", "60")
        window = agent_identity.ProcessInfo(window_pid, os.getpid(), window_pid, "/bin/sleep", window_argv)
        window_line = f"{window_pid} {' '.join(window_argv)}\n"
        # A foreign orphan has an absent group leader, exercising the group
        # ancestry branch without a real child that this test cannot wait() for.
        agent_argv = ("/fixture/claude", "60")
        agent = agent_identity.ProcessInfo(agent_pid, 1, agent_pid + 1, "/bin/sleep", agent_argv)
        agent_line = f"{agent_pid} {' '.join(agent_argv)}\n"

        def ctx_for(stdout: bytes):
            def run(argv, timeout):
                return base.Completed(tuple(argv), 0, stdout, b"")
            stamp = SimpleNamespace(to_json=lambda: {})
            return SimpleNamespace(run=run, stamp=lambda: stamp)

        with _census_process_table(window, agent):
            census = arm.agent_census(ctx_for(window_line.encode()))
        self.assertTrue(census["clean"], census)
        self.assertEqual((1, 0), (census["returncode"], census["raw_returncode"]))
        self.assertEqual([(window_pid, "own_tree")],
                         [(item["pid"], item["reason"]) for item in census["ignored"]])
        with _census_process_table(window, agent):
            census = arm.agent_census(ctx_for((window_line + agent_line).encode()))
        self.assertFalse(census["clean"])
        self.assertIn(str(agent_pid), census["detail"])
        self.assertEqual(agent_line, census["stdout"])


class LiveFixtureTests(unittest.TestCase):
    def test_an_early_exit_fails_instead_of_skipping_and_is_reaped(self):
        children = []
        popen = subprocess.Popen

        def launch(*args, **kwargs):
            process = popen(*args, **kwargs)
            children.append(process)
            return process

        with mock.patch.object(subprocess, "Popen", side_effect=launch):
            with self.assertRaisesRegex(AssertionError, "child exited without readiness"):
                _live([sys.executable, "-I", "-S", "-c", "pass"])
        self.assertEqual(1, len(children))
        self.assertIsNotNone(children[0].returncode)
        self.assertTrue(all(stream.closed for stream in
                            (children[0].stdin, children[0].stdout, children[0].stderr)))


class CodexAppServerCensusTests(unittest.TestCase):
    """Fixture census rows; these do not launch Codex or a measurement."""

    def test_mcp_adapter_and_app_server_are_agent_presence(self):
        adapter = "/checkout/scripts/codex-mcp-server.mjs"
        cases = (
            ("/opt/homebrew/bin/node", ("node", adapter)),
            ("/opt/homebrew/bin/codex", ("codex", "app-server")),
            # An npm-installed CLI can also have a Node launcher process.
            ("/opt/homebrew/bin/node", ("node", "/opt/homebrew/bin/codex", "app-server")),
        )
        original_filter = agent_identity.filter_census
        for executable, argv in cases:
            with self.subTest(executable=executable, argv=argv):
                # Keep the fixture PID distinct from the caller's tree root.
                pid = os.getpid() + 1
                info = agent_identity.ProcessInfo(pid, 1, pid, executable, argv)
                inspector = lambda pid: info if pid == info.pid else None
                stdout = f"{info.pid} {' '.join(argv)}\n"
                self.assertRegex(stdout, arm.AGENT_CENSUS_ARGV[-1])
                self.assertEqual("agent", agent_identity.identify(executable, argv))
                decided = original_filter(stdout, inspector=inspector)
                self.assertEqual(stdout, decided.kept_text)
                self.assertEqual("agent_executable", decided.kept[0]["reason"])

                def run(command, timeout):
                    self.assertEqual(arm.AGENT_CENSUS_ARGV, command)
                    return base.Completed(tuple(command), 0, stdout.encode(), b"")

                context = SimpleNamespace(run=run, stamp=lambda: SimpleNamespace(to_json=lambda: {}))
                # Supply an exact kernel row to the real shared filter. The
                # fixture is foreign to this test's own tree and stays a hit.
                with mock.patch.object(agent_identity, "filter_census", side_effect=lambda text, **kw:
                                       original_filter(text, inspector=inspector, **kw)):
                    census = arm.agent_census(context)
                self.assertFalse(census["clean"])
                self.assertEqual(stdout, census["stdout"])
                self.assertIn("agent process present", census["detail"])


# The census as the driver and the hazard arm run it, from inside a process
# tree the test builds (see AncestorCensusLiveTests).  It prints one JSON line.
_ANCESTOR_CENSUS_CHILD = r"""
import json, os, subprocess, sys, time
from types import SimpleNamespace
from unittest import mock
from joulewise import agent_identity, night_gate
from joulewise.hazards import arm, base
from tests.test_agent_identity import _named_waiter, _reap

own_marker = sys.argv[1]
own = _named_waiter(own_marker)
try:
    def run(argv):
        done = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        return night_gate.ProbeResult(tuple(argv), done.returncode, done.stdout, done.stderr,
                                      time.monotonic_ns())

    probes = SimpleNamespace(run=run, monotonic_ns=time.monotonic_ns)
    # Observe the exact decision used by the gate. A second census could
    # see different processes, and stderr only names the first 20 ignores.
    original = agent_identity.filter_census
    decisions = []

    def record(*args, **kwargs):
        result = original(*args, **kwargs)
        decisions.append(result)
        return result

    with mock.patch.object(agent_identity, "filter_census", record):
        gate, refusal = night_gate.agent_census(probes, own_tree_root=os.getpid())
    decision, = decisions

    def ctx_run(argv, timeout):
        done = subprocess.run(argv, capture_output=True, timeout=timeout)
        return base.Completed(tuple(argv), done.returncode, done.stdout, done.stderr)

    stamp = SimpleNamespace(to_json=lambda: {})
    hazard = arm.agent_census(SimpleNamespace(run=ctx_run, stamp=lambda: stamp))
finally:
    _reap(own)
print(json.dumps({"census_pid": os.getpid(), "chain_pid": os.getppid(), "own_pid": own.pid,
                  "gate": {"argv": list(gate.argv), "exit_code": gate.exit_code, "stdout": gate.stdout,
                           "stderr": gate.stderr, "refusal": refusal.reason if refusal else None,
                           "note": decision.note(),
                           "ignored": [{"pid": i["pid"], "reason": i["reason"]} for i in decision.ignored]},
                  "hazard": {"argv": hazard["argv"], "stdout": hazard["stdout"], "clean": hazard["clean"],
                             "ignored": hazard.get("ignored", [])}}))
"""


def _listed_pids(stdout: str) -> set[int]:
    return {int(line.split(" ", 1)[0]) for line in stdout.splitlines() if line.split(" ", 1)[0].isdecimal()}


class AncestorCensusLiveTests(unittest.TestCase):
    """Dry-records F1 (2026-10-07): the census must see an agent that is its ancestor.

    Darwin pgrep leaves the caller and all of its ancestors out of its list
    unless given ``-a``.  The tree built here is the desk dry arm's shape:

        test -> "claude" (a zsh named claude: the agent session)
             -> zsh running .../b5-gamma-attempt3/chain.zsh (argv-substring only)
             -> python running the census (the driver: own_tree_root)
             -> "codex" (a Python waiter named codex: the window's own descendant)

    plus a foreign ``run_campaign`` under an ``attempt3`` path.  Only owned pids
    are asserted: this test may run inside a real agent session, whose own
    processes the census also (correctly) lists.
    """

    def setUp(self) -> None:
        if sys.platform != "darwin":
            self.skipTest("Darwin pgrep ancestor exclusion; Linux pgrep has no such rule")
        probe = subprocess.run(night_gate.AGENT_CENSUS_ARGV, capture_output=True, text=True, timeout=30)
        if probe.returncode == 3 and "Cannot get process list" in probe.stderr:
            self.skipTest("/usr/bin/pgrep unavailable in sandbox: exit 3, Cannot get process list")
        self.tmp = tempfile.TemporaryDirectory(prefix="census-ancestor-")
        self.addCleanup(self.tmp.cleanup)
        self.processes: list[subprocess.Popen] = []
        self.addCleanup(self._reap)

    def _reap(self) -> None:
        for process in self.processes:
            _reap(process)

    def test_an_agent_ancestor_is_a_hit_and_the_window_is_not(self):
        root = Path(self.tmp.name)
        agent = root / "claude"
        agent.symlink_to("/bin/zsh")
        own_marker = root / "codex"
        # Under a .claude directory, so pgrep lists the foreign run_campaign by
        # argv substring alone (before the T3 prune the attempt3 id did).
        custody = root / ".claude" / "night-custody" / "b5-gamma-attempt3" / "custody"
        custody.mkdir(parents=True)
        chain = custody / "chain.zsh"
        chain.write_text('#!/bin/zsh -f\n"$1" "$2" "$3"\n:\n', encoding="utf-8")
        chain.chmod(0o755)
        child = root / "census_child.py"
        child.write_text(_ANCESTOR_CENSUS_CHILD, encoding="utf-8")
        runner = custody / "run_campaign"
        foreign = _named_waiter(str(runner))
        self.processes.append(foreign)

        env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
        command = f"'{chain}' '{sys.executable}' '{child}' '{own_marker}'; :"
        session = subprocess.Popen([str(agent), "-f", "-c", command], stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, env=env)
        self.processes.append(session)
        stdout, stderr = session.communicate(timeout=120)
        self.assertEqual(0, session.returncode, stderr)
        result = json.loads(stdout.strip().splitlines()[-1])

        for name in ("gate", "hazard"):
            with self.subTest(census=name):
                observed = result[name]
                self.assertEqual(list(night_gate.AGENT_CENSUS_ARGV), observed["argv"])
                kept = _listed_pids(observed["stdout"])
                # (1) the agent that launched the census is a hit.
                self.assertIn(session.pid, kept, f"argv={observed['argv']} kept={sorted(kept)}")
                # (2) the window's own descendant, though agent-named, is ignored as own tree.
                self.assertNotIn(result["own_pid"], kept)
                # (3) argv-substring-only processes are ignored by executable identity:
                # the ancestor shell running .../attempt3/chain.zsh and a foreign run_campaign.
                self.assertNotIn(result["chain_pid"], kept)
                self.assertNotIn(foreign.pid, kept)
                self.assertNotIn(result["census_pid"], kept)
        gate = result["gate"]
        self.assertEqual("night_refused_agent_present", gate["refusal"])
        self.assertTrue(gate["note"])
        self.assertIn(gate["note"], gate["stderr"])
        self.assertFalse(result["hazard"]["clean"])
        for name in ("gate", "hazard"):
            with self.subTest(census=name):
                reasons = {item["pid"]: item["reason"] for item in result[name]["ignored"]}
                self.assertEqual("own_tree", reasons.get(result["own_pid"]))
                self.assertEqual("not_agent_executable", reasons.get(result["chain_pid"]))
                self.assertEqual("not_agent_executable", reasons.get(foreign.pid))


if __name__ == "__main__":
    unittest.main()
