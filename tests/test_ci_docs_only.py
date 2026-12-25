"""The CI range classifier: class A (scripts/ci_state_only.sh, RL-144 term 1) admits the state records and
documentation no test reads, and runs the quick tier, fences and declared extras instead of the shards. The
former docs-only classifier (scripts/ci_docs_only.sh, no tests at all) is retired: no class runs less."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.git_fixture import clone_git_fixture, init_git_fixture

STATE_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ci_state_only.sh"
WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


class StateOnlyClassifierTests(unittest.TestCase):
    """Class A: state records, plus documentation that no test reads (full path, basename, parent dir)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        init_git_fixture(self.repo, "-q")
        self.write({"RUN_STATE.md": "x\n", "TASK_QUEUE.md": "x\n", "docs/process/CURRENT.json": "{}\n",
                    "docs/notes.md": "x\n", "joulewise/core.py": "x = 1\n",
                    "docs/run_reports/2026-11-12-pr746-review.md": "x\n",
                    "docs/analysis/b5/edge-check-reading-rule.md": "x\n",
                    "docs/registrations/block6_freeze_by_commit_addendum.md": "x\n",
                    "docs/paper/paper1/paper1.md": "x\n", "docs/paper/paper1/fill_index.md": "x\n",
                    "docs/paper/paper1/figures/f.svg": "<svg/>\n", "docs/paper/read_by_test.md": "x\n",
                    "docs/paper/round7/r.md": "x\n", "docs/read/by_path.md": "x\n",
                    "docs/read/by_name.md": "x\n", "docs/readdir/other.md": "x\n",
                    "docs/readjoin/other.md": "x\n", "docs/readbase.md": "x\n", "docs/fig.svg": "<svg/>\n",
                    "CANONICAL.md": "x\n", "README.md": "x\n", "configs/plan.md": "x\n",
                    "docs/tooldir/tool.py": "SIB = HERE / 'sibling.tsv'\n", "docs/tooldir/sibling.tsv": "a\n",
                    "tests/test_tooluser.py": "import docs.tooldir.tool  # docs/tooldir/tool.py\n",
                    "docs/untested/build.py": "P = 'docs/untested/page.md'\nQ = HERE / 'page.md'\n",
                    "docs/untested/page.md": "x\n", "docs/cdir/deep/x.md": "x\n", "docs/vdir/deep/x.md": "x\n",
                    "tests/test_readers3.py": ("CFG = ROOT / 'configs' / 'cdir' / 'deep'\n"
                                               "V = DOCS / 'vdir' / 'deep'\n"),
                    "tests/test_readers2.py": (
                        "A = f\"docs/fdir/{name}.md\"\n"
                        "B = 'docs/pdir/%s.md' % name\n"
                        "C = glob('docs/gdir/2026-*.md')\n"
                        "D = Path('docs') / 'pathdir'\n"
                        "E = (ROOT / 'docs'\n     / 'mldir')\n"
                        "F = ROOT / 'docs' / 'c+d'\n"
                        "G = Path('docs', 'tupdir', 'deep')\n"
                        "H = ROOT / 'docs'\n     / 'ml1' / 'ml2'\n"),
                    "tests/test_reader.py": ("A = 'docs/read/by_path.md'\n"
                                             "B = ROOT / 'docs' / 'x' / 'by_name.md'\n"
                                             "C = 'docs/readdir/'\n"
                                             "D = ROOT / \"docs\" / \"readjoin\"\n"
                                             "E = ROOT / 'CANONICAL.md'\n"
                                             "F = ROOT / 'docs' / 'paper' / 'read_by_test.md'\n"
                                             "G = ROOT / 'docs' / 'paper' / 'round7'\n")})
        self.base = self.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, files):
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def classify(self, files, before=None):
        return self.classify_full(files, before)[0]

    def classify_full(self, files, before=None):
        self.git("checkout", "-q", self.base)
        self.write(files)
        after = self.commit()
        result = subprocess.run(["bash", str(STATE_SCRIPT), before or self.base, after], cwd=self.repo,
                                env=self.env, capture_output=True, text=True)
        return result.returncode, result.stdout.split()

    def test_root_markdown_and_unread_docs_are_class_a(self):
        self.assertEqual(self.classify({"README.md": "y\n"}), 0)

    def test_markdown_outside_docs_and_root_runs_everything(self):
        self.assertEqual(self.classify({"configs/plan.md": "y\n"}), 1)

    def test_files_beside_a_docs_hosted_tool_a_test_names_run_everything(self):
        # The test names only docs/tooldir/tool.py; the tool reads its sibling.
        self.assertEqual(self.classify({"docs/tooldir/sibling.tsv": "b\n"}), 1)
        self.assertEqual(self.classify({"docs/tooldir/tool.py": "x = 2\n"}), 1)

    def test_directory_named_inside_a_token_runs_everything(self):
        cases = {
            "f-string": "docs/fdir/changed_a.md",
            "%s format": "docs/pdir/changed_b.md",
            "glob": "docs/gdir/changed_c.md",
            'Path("docs") / "x"': "docs/pathdir/changed_d.md",
            "operator on the next line": "docs/mldir/changed_e.md",
            "directory name with a regex metacharacter": "docs/c+d/changed_f.md",
            "Path with comma-joined parts": "docs/tupdir/deep/changed_g.md",
            "two parts on a continuation line": "docs/ml1/ml2/changed_h.md",
        }
        for why, path in cases.items():
            with self.subTest(why=why):
                self.assertEqual(self.classify({path: "y\n"}), 1)

    def test_similar_directory_names_do_not_trip_the_directory_checks(self):
        for path in ("docs/fdir2/z1.md", "docs/pathdirs/z2.md", "docs/c-d/z3.md", "docs/mld/z4.md"):
            with self.subTest(path=path):
                self.assertEqual(self.classify({path: "y\n"}), 0)

    def test_classifier_runs_from_stdin_as_the_workflow_runs_it(self):
        self.write({"scripts/ci_state_only.sh": STATE_SCRIPT.read_text(encoding="utf-8")})
        before = self.commit()
        self.write({"docs/paper/new.md": "y\n"})
        after = self.commit()
        self.git("checkout", "-qb", "base-of-pull", before)
        self.git("merge", "-q", "--no-ff", "-m", "PR merge", after)
        with tempfile.TemporaryDirectory() as checkout:
            clone_git_fixture(self.repo, Path(checkout), "--no-local", "--depth=2")
            self.assertEqual(self.git("-C", checkout, "rev-parse", "HEAD^1", "HEAD^2").split(),
                             [before, after])
            script = self.git("-C", checkout, "show", f"{before}:scripts/ci_state_only.sh")
            # With only the merge and its parents, a missing range endpoint must run all tests.
            for head, expected in ((after, (0, [self.CENSUS])), (self.base, (1, []))):
                with self.subTest(head=head):
                    piped = subprocess.run(["bash", "-s", "--", before, head], cwd=checkout,
                                           env=self.env, input=script + "\n", capture_output=True, text=True)
                    self.assertEqual((piped.returncode, piped.stdout.split()), expected, piped.stderr)

    def test_docs_only_classifier_is_retired(self):
        self.assertFalse((STATE_SCRIPT.parent / "ci_docs_only.sh").exists())
        self.assertNotIn("scripts/ci_docs_only", WORKFLOW.read_text(encoding="utf-8"))

    def test_run_state_alone_is_state_only(self):
        self.assertEqual(self.classify({"RUN_STATE.md": "y\n"}), 0)

    def test_run_state_with_generated_current_pointer_is_state_only(self):
        self.assertEqual(self.classify({"RUN_STATE.md": "y\n", "docs/process/CURRENT.json": "{\"a\": 1}\n"}), 0)

    def test_task_queue_is_state_only(self):
        self.assertEqual(self.classify({"TASK_QUEUE.md": "y\n"}), 0)

    def test_state_with_unread_docs_is_class_a(self):
        self.assertEqual(self.classify({"RUN_STATE.md": "y\n", "docs/notes.md": "y\n"}), 0)

    def test_pr746_file_list_is_class_a(self):
        # Real PR #746: a b5 reading rule and its review report.
        self.assertEqual(self.classify({"docs/analysis/b5/edge-check-reading-rule.md": "y\n",
                                        "docs/run_reports/2026-11-12-pr746-review.md": "y\n"}), 0)

    def test_new_run_report_and_state_records_are_class_a(self):
        # Shape of PR #712's report files plus the state records the lead appends.
        self.assertEqual(self.classify({"docs/run_reports/2026-11-13-new.md": "y\n", "RUN_STATE.md": "y\n",
                                        "TASK_QUEUE.md": "y\n", "docs/fig.svg": "<svg>y</svg>\n"}), 0)

    def test_docs_read_by_a_test_run_everything(self):
        cases = {
            "full path named in a test": "docs/read/by_path.md",
            "basename named in a test (path parts are joined)": "docs/elsewhere/by_name.md",
            "parent directory named in a test": "docs/readdir/new.md",
            "parent directory joined from quoted parts in a test": "docs/readjoin/new.md",
            "root document named in a test": "CANONICAL.md",
        }
        for why, path in cases.items():
            with self.subTest(why=why):
                self.assertEqual(self.classify({path: "y\n"}), 1)

    def test_docs_code_that_no_test_names_reads_nothing(self):
        # A builder under docs/ that no test names (the paper's build_fill_index.py) reads its siblings
        # outside the suite; only docs-hosted code a test reaches is searched (backtest: PRs #717, #718).
        self.assertEqual(self.classify({"docs/untested/page.md": "y\n"}), 0)

    def test_docs_code_a_test_reaches_reads_its_siblings(self):
        self.assertEqual(self.classify({"docs/tooldir/sibling.tsv": "b\n"}), 1)

    def test_joined_parts_after_docs_need_a_docs_holder(self):
        # ROOT / 'configs' / 'cdir' / 'deep' is not docs/cdir/deep (backtest: PR #746 matched
        # configs/analysis/b5); DOCS / 'vdir' / 'deep' is docs/vdir/deep.
        self.assertEqual(self.classify({"docs/cdir/deep/x.md": "y\n"}), 0)
        self.assertEqual(self.classify({"docs/vdir/deep/x.md": "y\n"}), 1)

    CENSUS = "tests.test_d165_rationale_census"

    def test_paper_text_is_class_a_with_the_census_as_declared_extra_test(self):
        # Shape of PRs #716-#718: paper text plus fill index, figures and a run report.
        self.assertEqual(self.classify_full({"docs/paper/new.md": "y\n", "docs/paper/paper1/fill_index.md": "y\n",
                                             "docs/paper/paper1/figures/f.svg": "<svg>y</svg>\n",
                                             "docs/run_reports/new.md": "y\n"}), (0, [self.CENSUS]))

    def test_paper_text_with_state_records_names_the_census_once(self):
        self.assertEqual(self.classify_full({"docs/paper/a.md": "y\n", "docs/paper/b.md": "y\n",
                                             "RUN_STATE.md": "y\n"}), (0, [self.CENSUS]))

    def test_ranges_without_paper_text_name_no_extra_test(self):
        self.assertEqual(self.classify_full({"docs/notes.md": "y\n", "RUN_STATE.md": "y\n"}), (0, []))

    def test_paper_text_read_by_another_test_runs_everything(self):
        for path in ("docs/paper/read_by_test.md", "docs/paper/elsewhere/read_by_test.md",
                     "docs/paper/round7/new.md"):
            with self.subTest(path=path):
                self.assertEqual(self.classify_full({path: "y\n"}), (1, []))

    def test_paper_code_and_data_run_everything(self):
        for path in ("docs/paper/paper1/fill_check_b5.py", "docs/paper/table.json", "docs/paper/protocol"):
            with self.subTest(path=path):
                self.assertEqual(self.classify_full({path: "y\n"})[0], 1)
        self.assertEqual(self.classify_full({"docs/paper/new.md": "y\n", "joulewise/core.py": "x = 2\n"})[0], 1)

    def test_declared_extra_test_exists(self):
        self.assertTrue((STATE_SCRIPT.parents[1] / "tests" / "test_d165_rationale_census.py").is_file())
        self.assertIn("'docs/paper/*|" + self.CENSUS + "'", STATE_SCRIPT.read_text(encoding="utf-8"))

    def test_registration_and_other_read_directories_run_everything(self):
        for path in ("docs/registrations/block6_freeze_by_commit_addendum.md", "docs/registrations/new.md",
                     "docs/contracts/c.md",
                     "docs/process/NIGHT_HANDBACK.md", "docs/process_traces/t/r.md", "docs/unseals/u.md",
                     "docs/site/s.md", "docs/null/n.md", "docs/campaign_packs/p.md"):
            with self.subTest(path=path):
                self.assertEqual(self.classify({path: "y\n"}), 1)

    def test_code_unknown_and_machine_readable_paths_run_everything(self):
        for path in ("joulewise/core.py", "tests/test_new.py", "scripts/tool.sh", "configs/x.json",
                     ".github/workflows/ci.yml", "docs/tool.py", "docs/table.json", "docs/data.csv",
                     "docs/run_reports/derived.json", "unknown.txt", "pyproject.toml", "sub/notes.md",
                     "docs/noext", "package.json"):
            with self.subTest(path=path):
                self.assertEqual(self.classify({path: "y\n"}), 1)

    def test_one_unclassifiable_path_runs_everything(self):
        self.assertEqual(self.classify({"docs/notes.md": "y\n", "docs/unknown.bin": "y\n"}), 1)

    def test_a_reference_added_in_the_range_runs_everything(self):
        self.assertEqual(self.classify({"docs/notes.md": "y\n", "tests/test_new.py": "P = 'notes.md'\n"}), 1)

    def test_a_reference_removed_in_the_range_runs_everything(self):
        self.assertEqual(self.classify({"docs/read/by_path.md": "y\n", "tests/test_reader.py": "pass\n"}), 1)

    def test_state_with_code_runs_everything(self):
        self.assertEqual(self.classify({"RUN_STATE.md": "y\n", "joulewise/core.py": "x = 2\n"}), 1)

    def test_other_process_files_run_everything(self):
        for path in ("docs/process/OTHER.json", "docs/process_traces/t/r.md", "RUN_STATE.md.bak",
                     "sub/RUN_STATE.md"):
            with self.subTest(path=path):
                self.assertEqual(self.classify({path: "y\n"}), 1)

    def test_empty_range_runs_everything(self):
        self.assertEqual(self.classify({}), 1)

    def test_malformed_sha_runs_everything(self):
        self.assertEqual(self.classify({"RUN_STATE.md": "y\n"}, before="not-a-sha"), 1)

    def test_unknown_commit_runs_everything(self):
        self.assertEqual(self.classify({"RUN_STATE.md": "y\n"}, before="0123456789" * 4), 1)

    def test_zero_sha_runs_everything(self):
        self.assertEqual(self.classify({"RUN_STATE.md": "y\n"}, before="0" * 40), 1)


class StateOnlyWorkflowTests(unittest.TestCase):
    """The workflow runs the BASE commit's classifier; a state-only range keeps the quick tier."""

    # The modules that read the live RUN_STATE.md, TASK_QUEUE.md or CURRENT.json content.
    LIVE_STATE_READERS = ("tests.test_gen_state", "tests.test_gen_current", "tests.test_docs_freshness",
                          "tests.test_run_state_items")

    def test_workflow_wires_the_classifier_into_the_quick_job(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('git show "$before:scripts/$1" | bash -s -- "$before" "$after"', text)
        self.assertIn("if extra=$(classify ci_state_only.sh); then", text)
        self.assertIn("state: ${{ steps.paths.outputs.state || 'false' }}", text)
        self.assertIn("extra: ${{ steps.paths.outputs.extra || '' }}", text)
        self.assertIn("if: matrix.part == 1 && needs.changes.outputs.extra != ''", text)
        self.assertIn("run: python3 -m unittest $EXTRA_TESTS", text)
        self.assertIn("if: needs.changes.outputs.code == 'true' || needs.changes.outputs.state == 'true'\n"
                      "        run: python3 scripts/quick_suite.py --tier quick --workers 4", text)

    def test_unsuccessful_checkout_runs_the_full_suite(self):
        for path in (WORKFLOW, WORKFLOW.with_name("ci-reusable.yml")):
            step = path.read_text(encoding="utf-8").split("      - name: Detect code changes\n", 1)[1]
            script = step.split("        run: |\n", 1)[1].split("\n\n  #", 1)[0]
            # A stale checkout could still contain a valid, state-only range.
            git = 'git() { echo called >> git.calls; return 0; }\n'
            for event in ("push", "pull_request"):
                for outcome in ("failure", "cancelled", "skipped", ""):
                    with self.subTest(workflow=path.name, event=event, outcome=outcome), \
                            tempfile.TemporaryDirectory() as tmp:
                        output = Path(tmp) / "outputs"
                        env = {**os.environ, "GITHUB_EVENT_NAME": event, "CHECKOUT_OUTCOME": outcome,
                               "PR_BASE_SHA": "1" * 40, "PR_HEAD_SHA": "2" * 40,
                               "GITHUB_EVENT_BEFORE": "1" * 40, "GITHUB_SHA": "2" * 40,
                               "GITHUB_OUTPUT": str(output)}
                        subprocess.run(["bash", "-eo", "pipefail", "-c", git + script],
                                       cwd=tmp, env=env, check=True)
                        self.assertFalse((Path(tmp) / "git.calls").exists())
                        values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                        self.assertEqual(values["code"], "true")
                        self.assertEqual(values["state"], "false")
                        self.assertEqual(values.get("extra", ""), "")

    def test_live_state_readers_are_in_the_quick_tier(self):
        import json
        import sys
        sys.path.insert(0, str(STATE_SCRIPT.parent))
        import quick_suite
        import shard_tests
        modules = shard_tests.discover_test_modules()
        payload = json.loads(shard_tests.DEFAULT_TIMINGS_PATH.read_text(encoding="utf-8"))
        selected, excluded = quick_suite.select_modules(
            modules, shard_tests.load_timing_map(), payload.get("exclusive_modules", {}),
            shard_tests.load_split_declarations())
        for module in self.LIVE_STATE_READERS:
            with self.subTest(module=module):
                self.assertIn(module, selected, excluded.get(module))

if __name__ == "__main__":
    unittest.main()
