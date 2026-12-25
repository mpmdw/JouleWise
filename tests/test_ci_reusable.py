"""The reusable CI definition (RL-144 step 1c): job names stay the ones branch protection requires
(under the caller's `ci /` prefix), every shard reads ONE merged timing map, a PR's own CI edit has
a self-test path, and the timing-map merge keeps the branch split block verbatim while main supplies weights."""
import json
import os
import re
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
        self.assertIn("shard: [1, 2]", job_text("calibration-writer-crash-matrix-exclusive"))
        for workflow in (CI, REUSABLE):  # only the barrier is named: elsewhere the check name is the job id
            for job in JOB_IDS:
                self.assertEqual(re.findall(r"\n    name: (.*)", job_text(job, workflow)),
                                 ["calibration-exits-exclusive (3.13)"] if job == BARRIER else [], job)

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
        for job in ("quick", "fences", "test", "calibration-writer-crash-matrix-exclusive"):
            self.assertIn("Merge origin/main into this branch", job_text(job), job)
        for job, module in (("calibration-exits-module", "test_calibration_exits"),
                            ("calibration-writer-crash-matrix-exclusive", "test_calibration_writer_crash_matrix")):
            self.assertIn(f"[ -f tests/{module}.py ]", job_text(job))
        self.assertRegex(job_text("calibration-exits-module"),
                         r"\[ -f tests/calibration_exit_parts\.py \] \|\| \{ .*Merge origin/main.*exit 1; \}")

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
