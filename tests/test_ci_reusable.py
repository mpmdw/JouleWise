"""The reusable CI definition (RL-144 step 1c): job names stay the ones branch protection requires
(under the caller's `ci /` prefix), every shard reads ONE merged timing map, a PR's own CI edit has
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

ROOT = Path(__file__).resolve().parents[1]
REUSABLE = (ROOT / ".github" / "workflows" / "ci-reusable.yml").read_text(encoding="utf-8")
SELFTEST = (ROOT / ".github" / "workflows" / "ci-selftest.yml").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

# Job ids the required contexts are built from (matrix expansion adds the "(3.13, N)" part).
BARRIER = "calibration-exits-exclusive"
JOB_IDS = ("quick", "fences", "changes", "test", BARRIER, "calibration-exits-module",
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
        self.assertIn("shard: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]", job_text("test"))
        for workflow in (CI, REUSABLE):
            job = job_text("calibration-writer-crash-matrix-exclusive", workflow)
            self.assertIn("shard: [1, 2, 3]", job)
            self.assertIn("units, weights, 3, unknown_weight=unknown", job)
            self.assertIn("run_units(partitions[index - 1], 3, index)", job)
        for workflow in (CI, REUSABLE):  # only the barrier is named: elsewhere the check name is the job id
            for job in JOB_IDS:
                self.assertEqual(re.findall(r"\n    name: (.*)", job_text(job, workflow)),
                                 ["calibration-exits-exclusive (3.13)"] if job == BARRIER else [], job)

    def test_quick_aggregates_all_parts_even_after_failure(self):
        for name in ("ci.yml", "ci-reusable.yml"):
            text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
            parts = text.split("\n  quick-parts:\n", 1)[1].split("\n  quick:\n", 1)[0]
            self.assertIn("fail-fast: false", parts)
            self.assertIn("part: [1, 2, 3]", parts)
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

    def assert_barrier(self, name, passes, results=None, outputs=None):
        results = {**dict.fromkeys(self.PREREQUISITES, "success"), **(results or {})}
        outputs = {**self.OUTPUTS, **(outputs or {})}
        job = job_text(BARRIER, self.WORKFLOWS[name])
        declared = re.search(r"\n    needs: \[(.*)\]\n", job).group(1).split(", ")
        block, script = job.split("\n        env:\n", 1)[1].split("\n        run: |\n", 1)
        env = {"PATH": os.environ["PATH"]}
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
        self.assert_barrier("ci-reusable.yml", True, outputs={"code": "false"})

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


class TimingMergeTests(unittest.TestCase):
    def run_merge(self, lane, main):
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
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads((tmp / "merged_test_timings.json").read_text()), env_file.read_text()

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
        lane = {"seconds_by_module": {"a": 1, "d": 4},
                "shard_seconds_by_module": {"a": 5, "b": 3, "c": 9},
                "split_modules": splits}
        main = {"seconds_by_module": {"a": 2, "b": 4}, "shard_seconds_by_module": {"a": 6},
                "exclusive_modules": []}
        merged, _ = self.run_merge(lane, main)
        self.assertEqual(merged["seconds_by_module"], {"a": 6, "b": 4, "c": 9, "d": 4})
        self.assertNotIn("shard_seconds_by_module", merged)
        self.assertEqual(merged["split_modules"], splits)

    def test_the_two_merge_heredocs_are_identical(self):
        def body(job):
            return job_text(job).split("Fetch main's timing map", 1)[1].split("python3 - <<'PY'\n", 1)[1].split("\n          PY\n")[0]
        self.assertEqual(body("test"), body("calibration-writer-crash-matrix-exclusive"))

    def test_lane_without_a_map_uses_main_alone(self):
        main = {"seconds_by_module": {"a": 2.0}, "exclusive_modules": [], "split_modules": {}}
        merged, _ = self.run_merge(None, main)
        self.assertEqual(merged["seconds_by_module"], {"a": 2.0})


if __name__ == "__main__":
    unittest.main()
