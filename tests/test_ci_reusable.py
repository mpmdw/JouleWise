"""The reusable CI definition (RL-144 step 1c): job names stay the ones branch protection requires
(prefixed for reusable calls), every shard reads ONE merged timing map, a PR's own CI edit has
a self-test path, and the timing-map merge keeps the branch split block verbatim while main supplies weights."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.git_fixture import clone_git_fixture, init_git_fixture

ROOT = Path(__file__).resolve().parents[1]
REUSABLE = (ROOT / ".github" / "workflows" / "ci-reusable.yml").read_text(encoding="utf-8")
SELFTEST = (ROOT / ".github" / "workflows" / "ci-selftest.yml").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

# Job ids the required contexts are built from (matrix expansion adds the "(3.13, N)" part).
BARRIER = "calibration-exits-exclusive"
JOB_IDS = ("quick-parts", "quick", "fences", "changes", "test", BARRIER, "calibration-exits-module",
           "calibration-writer-crash-matrix-exclusive", "build", "installed-wheel")


def job_text(job: str, workflow: str = REUSABLE) -> str:
    start = workflow.index(f"\n  {job}:\n")
    following = [workflow.index(f"\n  {other}:\n") for other in JOB_IDS
                 if other != job and workflow.index(f"\n  {other}:\n") > start]
    return workflow[start:min(following) if following else len(workflow)]


class ReusableWorkflowShapeTests(unittest.TestCase):
    def test_is_a_workflow_call_without_its_own_concurrency(self):
        self.assertRegex(REUSABLE, r"(?m)^on:\n  workflow_call:\n")
        # A concurrency group here would collide with the caller's and deadlock the run.
        self.assertNotRegex(REUSABLE, r"(?m)^concurrency:")

    def test_every_job_the_required_contexts_name_exists(self):
        for job in JOB_IDS:
            self.assertIn(f"\n  {job}:\n", REUSABLE, job)
        full, required = (json.dumps(list(range(1, n + 1)), separators=(",", ":")) for n in (32, 12))
        for workflow in (CI, REUSABLE):
            # Contexts 1-12 exist for every range; only a full run adds the other slots.
            job = job_text("test", workflow)
            self.assertEqual(re.findall(r"\n        shard: (.*)", job), [
                "${{ fromJSON(needs.changes.outputs.code == 'true' && "
                f"'{full}' || '{required}') }}}}"])
            self.assertNotRegex(job, r"\n +(?:exclude|include|continue-on-error):|\n    if:")
            job = job_text("calibration-writer-crash-matrix-exclusive", workflow)
            self.assertIn("shard: [1, 2, 3]", job)
            self.assertIn("fail-fast: false", job)
            self.assertNotRegex(job, r"\n +(?:exclude|include|continue-on-error):")
            # No step may depend on the build, which this job waits for only to free a slot.
            self.assertNotIn("needs.build", job)
            self.assertIn("units, weights, 3, unknown_weight=unknown", job)
            self.assertIn("run_units(partitions[index - 1], 3, index)", job)
        for workflow in (CI, REUSABLE):  # only the barrier is named: elsewhere the check name is the job id
            for job in JOB_IDS:
                self.assertEqual(re.findall(r"\n    name: (.*)", job_text(job, workflow)),
                                 ["calibration-exits-exclusive (3.13)"] if job == BARRIER else [], job)

    def test_runner_order_does_not_hide_results_after_unrelated_failures(self):
        # The second dependency limits concurrent jobs. Only the first is needed to run.
        for workflow in (CI, REUSABLE):
            for job, required, other in (("calibration-writer-crash-matrix-exclusive", "changes", "build"),
                                         ("installed-wheel", "build", "fences")):
                with self.subTest(job=job, reusable=workflow is REUSABLE):
                    block = job_text(job, workflow)
                    self.assertNotRegex(block, r"\n +continue-on-error:")
                    self.assertEqual(re.findall(r"(?m)^    needs: (.+)", block), [f"[{required}, {other}]"])
                    self.assertEqual(re.findall(r"(?m)^    if: (.+)", block),
                                     ["${{ !cancelled() && needs." + required + ".result == 'success' }}"])
            for job in ("quick-parts", "test", "calibration-exits-module"):
                with self.subTest(job=job, reusable=workflow is REUSABLE):
                    block = job_text(job, workflow)
                    self.assertEqual(re.findall(r"(?m)^    needs: (.+)", block), ["[changes]"])
                    self.assertNotRegex(block, r"(?m)^    (?:if|continue-on-error):")
            for job in ("changes", "build", "fences"):
                with self.subTest(job=job, reusable=workflow is REUSABLE):
                    self.assertNotRegex(job_text(job, workflow), r"(?m)^    (?:needs|if|continue-on-error|strategy):")

    def test_quick_aggregates_all_parts_even_after_failure(self):
        for name in ("ci.yml", "ci-reusable.yml"):
            text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
            parts = text.split("\n  quick-parts:\n", 1)[1].split("\n  quick:\n", 1)[0]
            self.assertIn("fail-fast: false", parts)
            self.assertEqual(re.findall(r"\n        part: (.*)", parts), [
                "${{ fromJSON(needs.changes.outputs.code == 'true' && '[1,2]' || '[1,2,3]') }}"])
            self.assertNotRegex(parts, r"\n +(?:exclude|include|continue-on-error):")
            self.assertIn("--part ${{ matrix.part }} ${{ strategy.job-total }}", parts)
            gate = text.split("\n  quick:\n", 1)[1].split("\n  # Select interpreters", 1)[0]
            self.assertIn("needs: [changes, quick-parts]", gate)
            self.assertIn("if: always()", gate)
            command = textwrap.dedent(gate.split("run: |\n", 1)[1])
            for changes in ("success", "failure", "skipped", "cancelled"):
                for result in ("success", "failure", "skipped", "cancelled"):
                    script = command.replace("${{ needs.changes.result }}", changes)
                    script = script.replace("${{ needs.quick-parts.result }}", result)
                    status = subprocess.run(["bash", "-e", "-c", script]).returncode
                    self.assertEqual(status == 0, changes == result == "success",
                                     (name, changes, result))

    def test_stalled_fetches_are_bounded_at_checkout_only(self):
        guards = []
        for name in ("ci.yml", "ci-reusable.yml"):
            text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
            with self.subTest(workflow=name):
                self.assertEqual(text.count("actions/checkout@"), 7)
                self.assertEqual(text.count("id: deadline\n"), 7)
                self.assertEqual(text.count("id: source\n"), 1)
                self.assertEqual(text.count("*checkout_env"), 6)
                self.assertEqual(text.count("*prepare_deadline"), 6)
                self.assertNotIn("GITHUB_PATH", text)
                jobs = re.split(r"(?m)^  ([\w-]+):\n", text.split("\njobs:\n", 1)[1])
                seen = set()
                for job, body in zip(jobs[1::2], jobs[2::2]):
                    steps = re.split(r"(?m)^      - ", body)[1:]
                    for i, checkout in enumerate(steps):
                        if not re.search(r"(?m)^(?:        )?uses: actions/checkout@", checkout):
                            continue
                        self.assertNotIn(job, seen)
                        seen.add(job)
                        self.assertGreater(i, 0)
                        setup = steps[i - 1]
                        self.assertIn("\n        id: deadline\n", setup)
                        self.assertIn("\n        timeout-minutes: 4\n", checkout)
                        if job == "quick-parts":
                            self.assertIn("run: &prepare_deadline |\n", setup)
                            guards.append(textwrap.dedent(setup.split("run: &prepare_deadline |\n", 1)[1]))
                            env = checkout.split("        env: &checkout_env\n", 1)
                            self.assertEqual(len(env), 2)
                            values = re.split(r"(?m)^ {8}\S", env[1], maxsplit=1)[0].strip()
                            self.assertEqual(values, "PATH: ${{ steps.deadline.outputs.path }}")
                        else:
                            self.assertIn("\n        run: *prepare_deadline\n", setup)
                            self.assertIn("\n        env: *checkout_env\n", checkout)
                        if job == "changes":
                            self.assertIn("\n        id: source\n", checkout)
                            self.assertIn("\n        if: steps.deadline.outcome == 'success'\n", checkout)
                            self.assertIn("CHECKOUT_OUTCOME: ${{ steps.source.outcome }}", steps[i + 1])
                            for step in (setup, checkout):
                                self.assertIn("\n        continue-on-error: true\n", step)
                        else:
                            self.assertNotIn("continue-on-error:", setup + checkout)
                            conditions = r"(?m)^        if: .+$"
                            self.assertEqual(re.findall(conditions, setup), re.findall(conditions, checkout))
                self.assertEqual(len(seen), 7)
                self.assertIn("changes", seen)
        self.assertEqual(len(guards), 2)
        self.assertEqual(*guards)
        subprocess.run(["bash", "-n"], input=guards[0], text=True, check=True)
        launcher, code = guards[0].split("<<'PY'\n", 1)
        script = launcher.split("<<'SCRIPT'\n", 1)[1].split("\nSCRIPT\n", 1)[0]
        subprocess.run(["bash", "-n"], input=script, text=True, check=True)
        supervisor = code.split("\nPY\n", 1)[0]
        compile(supervisor, "fetch.py", "exec")
        self.assertIn("git.wait(timeout=60)", supervisor)
        self.assertIn("start_new_session=True", supervisor)
        self.assertIn("os.killpg(git.pid, signal.SIGKILL)", supervisor)
        self.assertIn("fcntl.LOCK_EX | fcntl.LOCK_NB", supervisor)

    def test_every_shard_reads_the_one_merged_map(self):
        self.assertIn("main_sha: ${{ steps.main.outputs.main_sha }}", job_text("changes"))
        for job in ("test", "calibration-writer-crash-matrix-exclusive"):
            text = job_text(job)
            self.assertIn("MAIN_SHA: ${{ needs.changes.outputs.main_sha }}", text, job)
            self.assertIn('timings_file = os.environ["JW_TIMINGS_FILE"]', text, job)
            self.assertNotIn("load_timing_map()", text, job)
            self.assertNotIn("load_split_declarations()", text, job)
            self.assertNotIn("conservative_unknown_weight()", text, job)
            self.assertNotIn('Path("scripts/test_timings.json").read_text', text, job)

    def test_lane_missing_pieces_are_named_not_crashed_on(self):
        for job in ("quick-parts", "fences", "test", "calibration-writer-crash-matrix-exclusive"):
            self.assertIn("Merge origin/main into this branch", job_text(job), job)
        for job, module in (("calibration-exits-module", "test_calibration_exits"),
                            ("calibration-writer-crash-matrix-exclusive", "test_calibration_writer_crash_matrix")):
            self.assertIn(f"[ -f tests/{module}.py ]", job_text(job))
        self.assertRegex(job_text("calibration-exits-module"),
                         r"\[ -f tests/calibration_exit_parts\.py \] \|\| \{ .*Merge origin/main.*exit 1; \}")

    def test_crash_preflight_requires_enough_units_before_partitioning(self):
        job = job_text("calibration-writer-crash-matrix-exclusive")
        step = job.split("Preflight (this branch", 1)[1].split("\n      - name:", 1)[0]
        code = textwrap.dedent(step.split("<<'PY' || missing=1\n", 1)[1].split("\n          PY", 1)[0])
        module = "tests.test_calibration_writer_crash_matrix"
        splits = json.loads((ROOT / "scripts/test_timings.json").read_text(encoding="utf-8"))["split_modules"]
        current = splits[module]
        old = dict(current, declared={"single_stage_test": 463.593})
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "scripts"
            scripts.mkdir()
            shutil.copyfile(ROOT / "scripts/shard_tests.py", scripts / "shard_tests.py")
            for entry, status in ((current, 0), (old, 1), (None, 1)):
                with self.subTest(entry=entry):
                    timings = {"split_modules": {module: entry} if entry else {}}
                    (scripts / "test_timings.json").write_text(json.dumps(timings), encoding="utf-8")
                    result = subprocess.run([sys.executable, "-I", "-"], cwd=tmp, input=code,
                                            text=True, capture_output=True)
                    self.assertEqual(result.returncode, status, result.stderr or result.stdout)
                    if status:
                        self.assertIn(module, result.stdout)
                        self.assertIn("Merge origin/main", result.stdout)

    def test_both_workflows_run_both_calibration_exit_parts(self):
        condition = {"ci.yml": "needs.changes.outputs.code == 'true'"}
        condition["ci-reusable.yml"] = condition["ci.yml"] + " && steps.present.outputs.present == 'true'"
        for name, workflow in (("ci.yml", CI), ("ci-reusable.yml", REUSABLE)):
            with self.subTest(workflow=name):
                job = job_text("calibration-exits-module", workflow)
                self.assertEqual(re.findall(r"\n        part: (.*)", job), [
                    "${{ fromJSON(needs.changes.outputs.code == 'true' && "
                    "'[\"corpus\",\"independent\"]' || '[\"skipped\"]') }}"])
                self.assertNotRegex(job, r"\n +(?:exclude|include|continue-on-error):|\n    if:")
                self.assertIn("\n      fail-fast: false\n", job)
                # The last step is the only one that runs tests, and its exit status is the step's.
                self.assertTrue(job.split("\n      - ")[-1].rstrip().endswith(
                    "\n        if: " + condition[name] + "\n        env:\n          PART: ${{ matrix.part }}\n"
                    '        run: python -m tests.calibration_exit_parts "$PART"'))
                self.assertNotIn("tests.test_calibration_exits", workflow)

    def test_quick_preflight_identifies_an_older_branch(self):
        step = job_text("quick-parts").split("      - name: Preflight ", 1)[1].split("\n      - name:", 1)[0]
        script = textwrap.dedent(step.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "scripts"
            scripts.mkdir()
            (scripts / "shard_tests.py").touch()
            for contents, expected in ((None, "is missing"), ("", "lacks --part"), ("--part", "")):
                with self.subTest(contents=contents):
                    if contents is not None:
                        (scripts / "quick_suite.py").write_text(contents, encoding="utf-8")
                    done = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=tmp,
                                          text=True, capture_output=True)
                    self.assertEqual(done.returncode, int(bool(expected)), done)
                    if expected:
                        self.assertIn(f"::error::scripts/quick_suite.py {expected}", done.stdout)
                    else:
                        self.assertEqual(done.stdout, "")

    def test_the_selftest_calls_the_prs_own_copy(self):
        self.assertIn("uses: ./.github/workflows/ci-reusable.yml", SELFTEST)
        self.assertNotIn("@main", SELFTEST)
        for path in ("ci-reusable.yml", "ci-selftest.yml", "ci.yml"):
            self.assertIn(f'".github/workflows/{path}"', SELFTEST)


class InstallZshTests(unittest.TestCase):
    def snippet(self):
        # One anchor per file. Both jobs must use it before checkout and only when running tests.
        snippets = []
        for file in ("ci.yml", "ci-reusable.yml"):
            text = (ROOT / ".github" / "workflows" / file).read_text(encoding="utf-8")
            self.assertEqual((text.count("&install_zsh"), text.count("*install_zsh")), (1, 1))
            self.assertLess(text.index("&install_zsh"), text.index("*install_zsh"))
            for job, run, work in (("quick-parts", "&install_zsh |", "Quick test tier"),
                                   ("test", "*install_zsh", "Unit tests")):
                body = text.split(f"\n  {job}:\n", 1)[1]
                body = re.split(r"(?m)^  [\w-]+:\n", body, maxsplit=1)[0]
                steps = re.split(r"(?m)^      - ", body)[1:]
                [checkout] = [i for i, step in enumerate(steps) if step.startswith("uses: actions/checkout@")]
                self.assertEqual([i for i, step in enumerate(steps) if step.startswith("name: Install zsh")],
                                 [checkout - 2])
                self.assertIn("        id: deadline\n", steps[checkout - 1])
                install = steps[checkout - 2].splitlines(keepends=True)
                worker = next(step for step in steps if step.startswith("name: " + work))
                condition = steps[checkout].splitlines(keepends=True)[1]
                self.assertTrue(condition.startswith("        if: "))
                self.assertIn(condition, worker)
                self.assertEqual(install[1:3], [condition, f"        run: {run}\n"])
                if job == "quick-parts":
                    snippets.append(textwrap.dedent("".join(install[3:])))
                else:
                    self.assertEqual(install[3:], [])
        self.assertEqual(*snippets)
        return snippets[0]

    def test_routes(self):
        # Empty search path, fake package commands and a fake zsh. The only filesystem
        # changes are inside the temporary directory. Check the command order as well as status.
        script = self.snippet()
        allowed = {"/bin/zsh", "/etc/os-release", "$RUNNER_TEMP/jw-zsh.XXXXXX",
                   "https://azure.archive.ubuntu.com/ubuntu", "https://ports.ubuntu.com/ubuntu-ports",
                   "$mirror/pool/main/z/zsh", "$base/$common", "$base/$shell"}
        self.assertLessEqual(set(re.findall(r"""[^\s"'=;()]*/[^\s"'=;()]*""", script)), allowed)
        self.assertNotRegex(script, r"\b(PATH|command)\b")
        script = script.replace("/bin/zsh", '"$RUNNER_TEMP/zsh"').replace(
            "/etc/os-release", '"$RUNNER_TEMP/release"')
        stubs = r"""
        dpkg() { echo "$ARCH"; }
        mktemp() { echo "$RUNNER_TEMP"; }
        rm() { echo "reset $*"; }
        curl() {
          echo "fetch $*"
          case "$CASE $*" in
            mirrors*|secondary*azure.archive*) return 28 ;;
          esac
        }
        sha256sum() {
          echo "verify $*"
          while IFS= read -r line; do echo "$line"; done
          [[ "$CASE" != *corrupt ]]
        }
        sudo() {
          echo "$*"
          # dpkg can fail after unpacking an executable.
          if [[ "$1" == dpkg || "$2" == install ]]; then "$LINK" -s shell zsh; fi
          [[ "$CASE" != failed ]]
        }
        """
        common = "zsh-common_5.9-8ubuntu3_all.deb"
        shell = "zsh_5.9-8ubuntu3_arm64.deb"
        urls = ["https://azure.archive.ubuntu.com/ubuntu", "https://ports.ubuntu.com/ubuntu-ports"]
        reset = f"reset -f -- {common} {shell}"
        fetch = [f"fetch -q -fsSL --proto =https --connect-timeout 3 --max-time 7 --fail-early --remote-name-all "
                 f"{url}/pool/main/z/zsh/{common} {url}/pool/main/z/zsh/{shell}" for url in urls]
        verify = ["verify --check --strict",
                  f"91eeb8ea91acb7fe46b252eb7ff44888906edaaaba4c3c46b06f503b1a5704f2  {common}",
                  f"83174bc886b1e9cff686a2d3a5e718c792d9c9f896535bb30c382e142fadc9cf  {shell}"]
        install = f"dpkg -i -- {common} {shell}"
        apt = ["apt-get update -q", "apt-get install -y -q zsh"]
        first = [reset, fetch[0]]
        both = [*first, reset, fetch[1]]
        for case, route, calls in (
            ("present", "present", []),
            ("primary", "pinned", [*first, *verify, install]),
            ("secondary", "pinned", [*both, *verify, install]),
            ("mirrors", "apt", [*both, *apt]),
            ("amd64", "apt", apt),
            ("noble", "apt", apt),
            ("corrupt", None, [*first, *verify]),
            ("secondary-corrupt", None, [*both, *verify]),
            ("failed", None, [*first, *verify, install]),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "release").write_text("VERSION_CODENAME=" + ("noble" if case == "noble" else "resolute"))
                (root / "shell").write_text('#!/bin/bash\necho "zsh $*"\n')
                (root / "shell").chmod(0o700)
                if case == "present":
                    (root / "zsh").symlink_to("shell")
                env = dict(PATH=str(root / "empty"), RUNNER_TEMP=tmp, CASE=case,
                           LINK=shutil.which("ln"), ARCH="amd64" if case == "amd64" else "arm64")
                done = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", stubs + "\n" + script],
                                      env=env, cwd=tmp, capture_output=True, text=True, timeout=10)
                self.assertEqual(done.returncode == 0, bool(route), done.stderr)
                mirror = urls[int(case.startswith("secondary"))]
                self.assertEqual([x for x in done.stdout.splitlines() if x.startswith("::error::")],
                                 [f"::error::zsh digest mismatch from {mirror}"] if case.endswith("corrupt") else [])
                self.assertEqual("::warning::" in done.stdout, route == "apt")
                lines = [line for line in done.stdout.splitlines() if not line.startswith("::")]
                if route:
                    source = mirror if route == "pinned" else "none"
                    self.assertRegex(lines.pop(), rf"^JW-ZSH route={route} seconds=[0-9]+ mirror={re.escape(source)}$")
                self.assertEqual(lines, calls + (["zsh -fc true"] if route else []), done.stderr)


class RequiredBarrierTests(unittest.TestCase):
    """Runs each workflow's barrier step, with its env resolved from a simulated `needs` context."""

    WORKFLOWS = {"ci.yml": CI, "ci-reusable.yml": REUSABLE}
    PREREQUISITES = ("changes", "test", "calibration-exits-module", "calibration-writer-crash-matrix-exclusive")
    OUTPUTS = {"code": "true", "state": "false", "pythons": '["3.13"]', "main_sha": "a" * 40}

    def assert_barrier(self, name, passes, results=None, outputs=None, *, event='pull_request', target='main'):
        results = {**dict.fromkeys(self.PREREQUISITES, "success"), **(results or {})}
        outputs = {**self.OUTPUTS, **(outputs or {})}
        job = job_text(BARRIER, self.WORKFLOWS[name])
        declared = re.search(r"\n    needs: \[(.*)\]\n", job).group(1).split(", ")
        block, script = job.split("\n        env:\n", 1)[1].split("\n        run: |\n", 1)
        env = {"PATH": os.environ["PATH"], "GITHUB_EVENT_NAME": event, "GITHUB_BASE_REF": target}
        for line in block.splitlines():
            match = re.fullmatch(r" +(\w+): \$\{\{ needs\.([\w-]+)\.(?:result|outputs\.(\w+)) \}\}", line)
            self.assertIsNotNone(match, line)
            key, need, output = match.groups()
            # GitHub resolves an undeclared job or missing output to an empty string.
            env[key] = (outputs[output] if output else results[need]) if need in declared else ""
        done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", textwrap.dedent(script)],
                              env=env, capture_output=True, text=True)
        with self.subTest(workflow=name, results=results, outputs=outputs):
            self.assertEqual((done.returncode, "::error::" in done.stdout, done.stderr),
                             (0, False, "") if passes else (1, True, ""))

    def test_barrier_always_runs_one_script_and_no_prerequisite_hides_failure(self):
        for name, workflow in self.WORKFLOWS.items():
            job = job_text(BARRIER, workflow)
            self.assertIn("\n    if: always()\n", job, name)
            self.assertNotRegex(job, r"strategy:|matrix\.|uses:|continue-on-error", name)
            self.assertEqual(job.count("\n      - "), 1, name)
            for prerequisite in self.PREREQUISITES:
                self.assertNotRegex(job_text(prerequisite, workflow), r"\n    continue-on-error:")

    def test_valid_ranges_pass_and_each_workflow_keeps_its_own_classes(self):
        for name in self.WORKFLOWS:
            self.assert_barrier(name, True)
            self.assert_barrier(name, True, outputs={"code": "false", "state": "true"})
            self.assert_barrier(name, True, outputs={"pythons": '["3.13","3.14"]'})
        self.assert_barrier("ci.yml", False, outputs={"code": "false"})
        for event, target, ok in (("pull_request", "other", False), ("pull_request", "", False),
                                  ("push", "", True), ("workflow_dispatch", "", False)):
            self.assert_barrier("ci.yml", ok, outputs={"code": "false", "state": "true"},
                                event=event, target=target)
            self.assert_barrier("ci.yml", True, event=event, target=target)
            self.assert_barrier("ci-reusable.yml", ok or (event == "pull_request" and bool(target)),
                                outputs={"code": "false", "state": "true"}, event=event, target=target)
        for event, target, ok in (("push", "", False), ("push", "other", False), ("pull_request", "", False),
                                  ("pull_request", "main", False), ("pull_request", "other", True)):
            self.assert_barrier("ci-reusable.yml", ok, outputs={"code": "false"}, event=event, target=target)

    def test_every_prerequisite_must_succeed_in_code_and_class_a_ranges(self):
        for name in self.WORKFLOWS:
            for prerequisite in self.PREREQUISITES:
                for result in ("failure", "cancelled", "skipped", ""):
                    for outputs in ({}, {"code": "false", "state": "true"}):
                        self.assert_barrier(name, False, {prerequisite: result}, outputs)

    def test_missing_or_malformed_outputs_fail_even_when_every_job_succeeded(self):
        # An empty `code` makes every leg skip its tests and still succeed.
        bad = [{"code": ""}, {"code": "", "state": "true"}, {"code": "True"}, {"state": ""}, {"state": "true"}]
        bad += [{"pythons": value} for value in ("", "[]", '["3.14"]', "3.13", '["3.13"', '["3.13",]', '["3.130"]')]
        for name in self.WORKFLOWS:
            for outputs in bad:
                self.assert_barrier(name, False, outputs=outputs)
        for value in ("", "main", "a" * 39):
            self.assert_barrier("ci-reusable.yml", False, outputs={"main_sha": value})


class MainCommitTests(unittest.TestCase):
    """Runs the shell that resolves main's commit and reads its map, using only local repositories."""

    # Like the real command, the fake `timeout` runs the git executable, not the shell function.
    # The git function refuses any network command that has no deadline.
    STUBS = r"""
    git() {
      case "$1" in fetch|ls-remote) echo "no deadline: git $1" >&2; return 99 ;; esac
      command git "$@"
    }
    timeout() {
      [[ "$1 $2" == "-k 5" && "$3" =~ ^(30|60)$ && "$GIT_TERMINAL_PROMPT" == 0 ]] || return 98
      shift 3
      echo "deadline $*" >&2
      case "$CASE" in stalled) return 124 ;; empty) return 0 ;; esac
      command "$@" || return
      [[ "$CASE" != "fails after output" ]]
    }
    """

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.origin, self.lane = self.tmp / "origin", self.tmp / "lane"
        self.origin.mkdir()
        init_git_fixture(self.origin, "-q", "-b", "main")
        self.old = self.commit("old")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.origin,
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, text):
        path = self.origin / "scripts" / "test_timings.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", text)
        return self.git("rev-parse", "HEAD")

    def run_shell(self, script, cwd, case="", **env):
        # The step itself must turn prompts off; an inherited setting must not satisfy the fake `timeout`.
        env = {**os.environ, "GIT_ALLOW_PROTOCOL": "file", "GIT_TERMINAL_PROMPT": "1",
               "RUNNER_TEMP": str(self.tmp), "CASE": case, **env}
        return subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c",
                               textwrap.dedent(self.STUBS) + textwrap.dedent(script)],
                              cwd=cwd, env=env, capture_output=True, text=True, timeout=30)

    def test_jobs_read_the_pinned_commit_and_fetch_only_when_it_is_missing(self):
        scripts = [job_text(job).split("Fetch main's timing map", 1)[1].split("        run: |\n", 1)[1]
                   .split("          python3 - <<'PY'\n", 1)[0]
                   for job in ("test", "calibration-writer-crash-matrix-exclusive")]
        self.assertEqual(*scripts)
        clone_git_fixture(self.origin, self.lane, "-q")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")  # as GitHub serves any commit
        pinned = self.commit("pinned")
        self.commit("newer")  # main moved on after the pin
        folder = self.origin / "scripts" / "test_timings.json"
        folder.unlink()
        folder.mkdir()
        (folder / "entry").write_text("x")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "folder")
        no_map = self.git("rev-parse", "HEAD")
        tree = self.git("rev-parse", f"{self.old}^{{tree}}")
        output = self.tmp / "main_test_timings.json"
        # why, main_sha, fake timeout, origin reachable, fetches, map read (None: the step must fail).
        # The two fetches that deliver a commit are last, oldest first, because the clone is shared.
        for why, sha, case, reachable, fetches, expected in (
            ("already in the checkout", self.old, "", False, 0, "old"),
            ("no output", "", "", True, 0, None),
            ("branch name", "main", "", True, 0, None),
            ("short sha", self.old[:39], "", True, 0, None),
            ("not a commit", tree, "", True, 1, None),
            ("deadline reached", pinned, "stalled", True, 1, None),
            ("fetch succeeds without the commit", pinned, "empty", True, 1, None),
            ("origin unreachable", pinned, "", False, 1, None),
            ("fetched", pinned, "", True, 1, "pinned"),
            ("map is not a file", no_map, "", True, 1, None),
        ):
            with self.subTest(why=why):
                output.unlink(missing_ok=True)
                url = self.origin if reachable else self.tmp / "gone"
                self.git("-C", str(self.lane), "config", "remote.origin.url", str(url))
                done = self.run_shell(scripts[0], self.lane, case, MAIN_SHA=sha)
                self.assertEqual((done.returncode == 0, "::error::" in done.stdout),
                                 (expected is not None, expected is None), done.stderr)
                # No --depth: it would make the full-history checkout shallow.
                self.assertEqual([line for line in done.stderr.splitlines() if line.startswith("deadline ")],
                                 [f"deadline git fetch -q --no-tags --no-recurse-submodules origin {sha}"] * fetches,
                                 done.stderr)
                # A failed read leaves an empty file behind the redirection.
                self.assertEqual((output.read_text() or None) if output.exists() else None, expected)

    def test_main_is_resolved_under_a_deadline_or_the_step_fails(self):
        step = job_text("changes").split("        id: main\n", 1)[1]
        script = step.split("        run: |\n", 1)[1].split("\n      - ", 1)[0]
        # A branch named refs/heads/main also matches the ls-remote pattern. It must never become the pin.
        tip = self.commit("tip")
        self.git("update-ref", "refs/heads/refs/heads/main", self.old)
        for case, expected in (("", f"main_sha={tip}\n"), ("stalled", ""), ("empty", ""),
                               ("fails after output", ""), ("main is missing", "")):
            with self.subTest(case=case):
                if case == "main is missing":
                    self.git("update-ref", "-d", "refs/heads/main")
                output = self.tmp / "github_output"
                output.write_text("")
                # Git rewrites the GitHub URL to the local origin.
                done = self.run_shell(script, self.tmp, case, GITHUB_OUTPUT=str(output), GITHUB_REPOSITORY="o/r",
                                      GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.{self.origin}.insteadOf",
                                      GIT_CONFIG_VALUE_0="https://github.com/o/r")
                self.assertEqual((done.returncode == 0, "::error::" in done.stdout),
                                 (bool(expected), not expected), done.stderr)
                self.assertIn("deadline git ls-remote https://github.com/o/r refs/heads/main\n", done.stderr)
                self.assertEqual(output.read_text(), expected)


class TimingMergeTests(unittest.TestCase):
    def run_step(self, lane, main):
        """Return the finished process, then the merged map and GITHUB_ENV text (None if not written)."""
        step = job_text("test")
        body = step.split("Fetch main's timing map", 1)[1].split("python3 - <<'PY'\n", 1)[1].split("\n          PY\n")[0]
        script = textwrap.dedent(body)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "scripts").mkdir()
            if lane is not None:
                (tmp / "scripts" / "test_timings.json").write_text(json.dumps(lane))
            (tmp / "main_test_timings.json").write_text(json.dumps(main))
            env_file = tmp / "env"
            env = {**os.environ, "RUNNER_TEMP": str(tmp), "GITHUB_ENV": str(env_file)}
            done = subprocess.run([sys.executable, "-c", script], cwd=tmp, env=env,
                                  capture_output=True, text=True)
            merged = tmp / "merged_test_timings.json"
            return (done, json.loads(merged.read_text()) if merged.exists() else None,
                    env_file.read_text() if env_file.exists() else None)

    def run_merge(self, lane, main):
        done, merged, env = self.run_step(lane, main)
        self.assertEqual(done.returncode, 0, done.stderr)
        return merged, env

    def test_main_wins_lane_only_modules_survive_exclusive_is_mains(self):
        lane = {"seconds_by_module": {"a": 1.0, "lane_only": 9.0}, "exclusive_modules": ["lane_excl"],
                "split_modules": {"lane_only": {"declared": {}}, "a": {"declared": {"x": 1}}},
                "unknown_module_weight_seconds": 5.0, "_note": "lane"}
        main = {"seconds_by_module": {"a": 2.0, "b": 3.0}, "exclusive_modules": ["main_excl"],
                "split_modules": {"a": {"declared": {"y": 2}}}, "unknown_module_weight_seconds": 26.98}
        merged, env = self.run_merge(lane, main)
        self.assertEqual(merged["seconds_by_module"], {"a": 2.0, "lane_only": 9.0, "b": 3.0})
        self.assertEqual(merged["exclusive_modules"], ["main_excl"])
        # The runner resolves remainders from the branch's own block, so it survives verbatim.
        self.assertEqual(merged["split_modules"], lane["split_modules"])
        self.assertEqual(merged["unknown_module_weight_seconds"], 26.98)
        self.assertIn("JW_TIMINGS_FILE=", env)

    def test_main_scheduling_weights_override_lane_hints_without_replacing_its_splits(self):
        splits = {"c": {"batches": [["c.test_a", "c.test_b"]]}}
        lane = {"seconds_by_module": {"a": 1, "d": 4, "e": 1},
                "shard_seconds_by_module": {"a": 5, "b": 3, "c": 9},
                "split_modules": splits}
        main = {"seconds_by_module": {"a": 2, "b": 4}, "shard_seconds_by_module": {"a": 6, "e": 7},
                "exclusive_modules": []}
        done, merged, _ = self.run_step(lane, main)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(merged["seconds_by_module"], {"a": 6, "b": 4, "c": 9, "d": 4, "e": 7})
        self.assertNotIn("shard_seconds_by_module", merged)
        self.assertEqual(merged["split_modules"], splits)
        # The counts include overlay-only modules: main weighs a, b and e; only the lane weighs c and d.
        self.assertEqual(done.stdout, "merged timing map: main 3 modules, 2 lane-only keep lane weights\n")

    def test_invalid_raw_weights_are_refused_before_folding_can_hide_them(self):
        base, overlay = "seconds_by_module", "shard_seconds_by_module"
        cases = [(owner, field, {"a": True}) for owner in ("lane", "main") for field in (base, overlay)]
        cases += [("lane", base, {"a": value}) for value in (
            None, "9", [9], 0, -1.0, float("nan"), float("inf"), 10**400)]
        cases += [("lane", base, {"": 1.0}), ("lane", base, []), ("lane", overlay, None),
                  ("main", base, {}), ("main", overlay, [])]
        for owner, field, values in cases:
            with self.subTest(owner=owner, field=field, values=str(values)[:60]):
                maps = {name: {base: {"a": 1.0}, overlay: {"a": 2.0}, "exclusive_modules": []}
                        for name in ("lane", "main")}
                maps[owner][field] = values
                done, merged, env = self.run_step(**maps)
                self.assertEqual((done.returncode, merged, env), (1, None, None), done.stderr)
                label = {"lane": "this branch's", "main": "main's"}[owner]
                self.assertTrue(done.stderr.startswith(f"::error::{label} {field} "), done.stderr)

    def test_the_two_merge_heredocs_are_identical(self):
        def body(job):
            return job_text(job).split("Fetch main's timing map", 1)[1].split("python3 - <<'PY'\n", 1)[1].split("\n          PY\n")[0]
        self.assertEqual(body("test"), body("calibration-writer-crash-matrix-exclusive"))

    def test_lane_without_a_map_uses_main_alone(self):
        main = {"seconds_by_module": {"a": 2.0}, "exclusive_modules": [], "split_modules": {}}
        merged, _ = self.run_merge(None, main)
        self.assertEqual(merged["seconds_by_module"], {"a": 2.0})


class ExclusiveModuleGuardTests(unittest.TestCase):
    """Runs each workflow's unit-test step against a fake runner: no map entry may drop a module without a job."""

    EXITS, CRASH = OWNED = ("tests.test_calibration_exits", "tests.test_calibration_writer_crash_matrix")
    ORDINARY = ("tests.test_a", "tests.test_new")
    CRASH_JOB = "calibration-writer-crash-matrix-exclusive"
    STEPS = {"test": "- name: Unit tests", CRASH_JOB: "- name: Exclusive calibration-writer crash-matrix module"}
    # Same signatures as scripts/shard_tests.py. Each loader prints the map it was asked to read.
    RUNNER = textwrap.dedent("""\
        import json, os
        MAP = "scripts/test_timings.json"
        def discover_test_modules(): return tuple(json.loads(os.environ["DISCOVERED"]))
        def load_timing_map(path=MAP, *, scheduling=False): print("READ", path, scheduling); return {}
        def load_split_declarations(path=MAP):
            print("READ", path); return {"tests.test_calibration_writer_crash_matrix": {}}
        def conservative_unknown_weight(path=MAP): print("READ", path); return 1.0
        def expand_units(modules, timings, splits, *, unknown_weight): return modules, dict.fromkeys(modules, 1.0)
        def split_worker_batches(splits, units): return ("batch",)
        def plan_worker_lanes(units, weights, shard_count, workers, *, unknown_weight, batches=()):
            print("PLAN", *batches); return ((units,),)
        def partition_modules(modules, timings, shard_count, *, unknown_weight=None): return (tuple(modules),)
        def partition_totals(partitions, timings, *, unknown_weight=None): return [1.0]
        def _owning_module(unit, known_modules): return unit
        def run_units(units, shard_count, shard_index): print("ASSIGNED", *units); return 0
        def run_units_in_workers(units, weights, shard_count, shard_index, workers, *, unknown_weight, groups=None):
            print("ASSIGNED", *units); print("GROUPED", groups is not None); return 0
        """)
    # Appended to RUNNER to give it an older branch's helpers.
    NO_SCHEDULING = "new_load = load_timing_map\ndef load_timing_map(path=MAP): return new_load(path)\n"
    NO_BATCHES = textwrap.dedent("""\
        del split_worker_batches
        new_plan = plan_worker_lanes
        def plan_worker_lanes(units, weights, shard_count, workers, *, unknown_weight):
            return new_plan(units, weights, shard_count, workers, unknown_weight=unknown_weight)
        """)
    NO_GROUPS = textwrap.dedent("""\
        new_run = run_units_in_workers
        def run_units_in_workers(units, weights, shard_count, shard_index, workers, *, unknown_weight):
            return new_run(units, weights, shard_count, shard_index, workers, unknown_weight=unknown_weight)
        """)
    NO_PLANNER = NO_GROUPS + "del plan_worker_lanes, split_worker_batches\n"

    def run_step(self, workflow, declared, discovered, job="test", older=""):
        step = job_text(job, workflow).split(self.STEPS[job], 1)[1]
        script = textwrap.dedent(step.split("python - <<'PY'\n", 1)[1].split("\n          PY\n")[0])
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "scripts"
            scripts.mkdir()
            (scripts / "shard_tests.py").write_text(self.RUNNER + older)
            # Only the map this workflow should read is usable: the branch's own is empty for the
            # reusable workflow, and the merged one does not exist for the primary workflow.
            (scripts / "test_timings.json").write_text("{}")
            timings = Path(tmp) / ("merged.json" if workflow == REUSABLE else "scripts/test_timings.json")
            timings.write_text(json.dumps({"exclusive_modules": dict.fromkeys(declared, {})}))
            env = {**os.environ, "DISCOVERED": json.dumps(discovered), "JW_TIMINGS_FILE": "merged.json",
                   "SHARD_COUNT": "1", "SHARD_WORKERS": "1", "SHARD_INDEX": "1"}
            # -O strips asserts, so a refusal here does not depend on one.
            done = subprocess.run([sys.executable, "-O", "-c", script], cwd=tmp, env=env,
                                  capture_output=True, text=True, timeout=30)
        return done, [line.split()[1:] for line in done.stdout.splitlines() if line.startswith("ASSIGNED")]

    def test_the_checked_in_map_names_exactly_the_modules_with_a_job(self):
        timings = json.loads((ROOT / "scripts" / "test_timings.json").read_text(encoding="utf-8"))
        self.assertEqual(set(timings["exclusive_modules"]), set(self.OWNED))
        for workflow in (CI, REUSABLE):  # the exits job is checked by test_both_workflows_run_both_calibration_exit_parts
            self.assertIn(f'module = "{self.CRASH}"\n',
                          job_text("calibration-writer-crash-matrix-exclusive", workflow))

    def test_primary_refuses_any_mismatch_or_missing_module(self):
        everything = (*self.ORDINARY, *self.OWNED)
        done, assigned = self.run_step(CI, self.OWNED, everything)
        self.assertEqual((done.returncode, assigned), (0, [list(self.ORDINARY)]), done.stderr)
        for case, declared, discovered, named in (
            ("extra key", (*self.OWNED, "tests.test_new"), everything, "tests.test_new"),
            ("extra key, undiscovered", (*self.OWNED, "tests.test_gone"), everything, "tests.test_gone"),
            ("key missing", (self.CRASH,), everything, self.EXITS),
            ("no keys", (), everything, self.EXITS),
            ("exits undiscovered", self.OWNED, (*self.ORDINARY, self.CRASH), f"not discovered: ['{self.EXITS}']"),
            ("crash undiscovered", self.OWNED, (*self.ORDINARY, self.EXITS), f"not discovered: ['{self.CRASH}']"),
        ):
            with self.subTest(case=case):
                done, assigned = self.run_step(CI, declared, discovered)
                self.assertEqual((done.returncode, assigned), (1, []), done.stderr)
                self.assertTrue(done.stdout.startswith("::error::exclusive_modules "), done.stdout)
                self.assertIn(named, done.stdout)

    def test_reusable_withholds_only_modules_with_a_job_and_reports_skew(self):
        everything = (*self.ORDINARY, *self.OWNED)
        for case, declared, discovered, skew in (
            ("valid", self.OWNED, everything, None),
            ("newer map adds a key", (*self.OWNED, "tests.test_new"), everything, ["tests.test_new"]),
            ("map lacks a key", (self.CRASH,), everything, [self.EXITS]),
            ("map has no keys", (), everything, list(self.OWNED)),
            # The exclusive jobs' own presence steps decide whether a missing module is allowed.
            ("old branch lacks one", self.OWNED, (*self.ORDINARY, self.CRASH), None),
            ("old branch lacks both", self.OWNED, self.ORDINARY, None),
            ("old branch, newer map", (*self.OWNED, "tests.test_new"), self.ORDINARY, ["tests.test_new"]),
        ):
            with self.subTest(case=case):
                done, assigned = self.run_step(REUSABLE, declared, discovered)
                self.assertEqual((done.returncode, assigned), (0, [list(self.ORDINARY)]), done.stderr)
                notices = [line for line in done.stdout.splitlines() if line.startswith("::notice::")]
                self.assertEqual(len(notices), 0 if skew is None else 1)
                if skew is not None:
                    self.assertIn(f"exclusive modules {skew};", notices[0])

    def test_every_job_schedules_with_the_overlay_from_its_own_map(self):
        # Primary applies the overlay as it loads. The reusable merge step has already folded it in,
        # and an older branch's loader may not accept `scheduling`.
        for job, expected in (("test", self.ORDINARY), (self.CRASH_JOB, (self.CRASH,))):
            for name, workflow, path, scheduling, older in (
                ("ci.yml", CI, "scripts/test_timings.json", True, ""),
                ("ci-reusable.yml", REUSABLE, "merged.json", False, ""),
                ("ci-reusable.yml, older loader", REUSABLE, "merged.json", False, self.NO_SCHEDULING),
            ):
                with self.subTest(job=job, workflow=name):
                    done, assigned = self.run_step(
                        workflow, self.OWNED, (*self.ORDINARY, *self.OWNED), job, older)
                    self.assertEqual((done.returncode, assigned), (0, [list(expected)]), done.stderr)
                    self.assertEqual([line for line in done.stdout.splitlines() if line.startswith("READ")],
                                     [f"READ {path} {scheduling}", f"READ {path}", f"READ {path}"])

    def test_reusable_uses_only_the_planning_helpers_a_branch_has(self):
        for case, older, plan, grouped in (
            ("current", "", ["PLAN batch"], True),
            ("planner without batches", self.NO_BATCHES, ["PLAN"], True),
            ("planner without a grouped runner", self.NO_GROUPS, [], False),
            ("no planner", self.NO_PLANNER, [], False),
        ):
            with self.subTest(case=case):
                done, assigned = self.run_step(REUSABLE, self.OWNED, (*self.ORDINARY, *self.OWNED), older=older)
                self.assertEqual((done.returncode, assigned), (0, [list(self.ORDINARY)]), done.stderr)
                lines = done.stdout.splitlines()
                self.assertEqual([line for line in lines if line.startswith("PLAN")], plan)
                self.assertIn(f"GROUPED {grouped}", lines)

    def test_preflight_requires_exactly_the_helpers_with_no_fallback(self):
        optional = {"plan_worker_lanes", "split_worker_batches"}
        for job in self.STEPS:
            text = job_text(job)
            [need] = re.findall(r"\n +need = \((.*)\)\n", text)
            self.assertEqual(set(re.findall(r'"(\w+)"', need)),
                             set(re.findall(r"\bshard_tests\.(\w+)\(", text)) - optional, job)


if __name__ == "__main__":
    unittest.main()
