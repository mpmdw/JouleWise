"""The CI range classifier: class A (scripts/ci_state_only.sh, RL-144 term 1) admits the state records and
documentation no test reads, and runs the quick tier, fences and declared extras instead of the shards. The
former docs-only classifier (scripts/ci_docs_only.sh, no tests at all) is retired: no class runs less."""
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.git_fixture import clone_git_fixture, init_git_fixture

STATE_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ci_state_only.sh"
WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
REUSABLE = WORKFLOW.with_name("ci-reusable.yml")


class StateOnlyClassifierTests(unittest.TestCase):
    """Class A: state records, plus documentation that no test reads (full path, basename, parent dir)."""

    @classmethod
    def setUpClass(cls):
        cls.seed = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.seed_commit = None

    def setUp(self):
        self.env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        # Every test writes to its own copy, including the index, refs and
        # configuration. Build the common starting commit just once.
        if self.seed_commit is None:
            self.repo = self.seed
            self.populate()
            type(self).seed_commit = self.commit()
        self.base = self.seed_commit
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory())) / "repo"
        shutil.copytree(self.seed, self.repo)

    def populate(self):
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

    def test_push_step_fetches_a_missing_base_or_runs_everything(self):
        # Runs each workflow's own script in a depth-2 clone, as on a push to main. The origin is a local path.
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")  # serve the fixture commits by object ID
        self.write({"scripts/ci_state_only.sh": STATE_SCRIPT.read_text(encoding="utf-8")})
        shas = [self.commit()]
        for files in ({"joulewise/core.py": "x = 2\n"}, {"RUN_STATE.md": "1\n"}, {"RUN_STATE.md": "2\n"},
                      {"RUN_STATE.md": "3\n"}):
            self.write(files)
            shas.append(self.commit())
        before_code, base, _, parent, _ = shas
        self.git("checkout", "-qb", "push-state")
        # Two commits put the base outside the depth-2 clone. Only the older paper commit needs the census,
        # so its extra test appears only when the whole range is classified.
        for branch, commits in (("push-notes", ({"docs/notes.md": "1\n"}, {"docs/notes.md": "2\n"})),
                                ("push-paper", ({"docs/paper/new.md": "1\n"}, {"docs/notes.md": "3\n"}))):
            self.git("checkout", "-qb", branch, base)
            for files in commits:
                self.write(files)
                self.commit()
        origin, gone = str(self.repo), str(self.repo / "gone")
        full, fast = ("true", "false", ""), ("false", "true", "")
        census = ("false", "true", self.CENSUS)
        # branch, before, forced, checkout outcome, origin, logged base, (code, state, extra)
        cases = {
            "several state commits": ("push-state", base, "false", "success", origin, "fetched", fast),
            "one state commit needs no fetch": ("push-state", parent, "false", "success", gone, "local", fast),
            "code earlier in the push": ("push-state", before_code, "false", "success", origin, "fetched", full),
            "fetch error": ("push-state", base, "false", "success", gone, "fetch-failed", full),
            "fetch timed out": ("push-state", base, "false", "success", origin, "fetch-failed", full),
            "no commit after fetch": ("push-state", base, "false", "success", origin, "fetch-failed", full),
            "unknown commit": ("push-state", "0123456789" * 4, "false", "success", origin, "fetch-failed", full),
            "forced push": ("push-state", base, "true", "success", origin, "unusable", full),
            "forced flag missing": ("push-state", base, "", "success", origin, "unusable", full),
            "failed checkout": ("push-state", parent, "false", "failure", origin, "unusable", full),
            "new branch": ("push-state", "0" * 40, "false", "success", origin, "unusable", full),
            "malformed base": ("push-state", "HEAD~1", "false", "success", origin, "unusable", full),
            "several notes commits": ("push-notes", base, "false", "success", origin, "fetched", fast),
            "notes after code": ("push-notes", before_code, "false", "success", origin, "fetched", full),
            "paper text earlier in the push": ("push-paper", base, "false", "success", origin, "fetched", census),
            "paper text after code": ("push-paper", before_code, "false", "success", origin, "fetched", full),
            "paper text, fetch error": ("push-paper", base, "false", "success", gone, "fetch-failed", full),
            "paper text, forced push": ("push-paper", base, "true", "success", origin, "unusable", full),
            "paper text, base missing": ("push-paper", "", "false", "success", origin, "unusable", full),
        }
        # Fetch mutates the shallow boundary. Keep one untouched clone per
        # branch and give every case a separate copy of its entire Git directory.
        templates = {}
        for branch in sorted({case[0] for case in cases.values()}):
            self.git("checkout", "-q", branch)
            after, parent = self.git("rev-parse", "HEAD", "HEAD^").splitlines()
            source = self.repo.parent / branch
            clone_git_fixture(self.repo, source, "--no-local", "--depth=2")
            templates[branch] = source, after, parent
        for workflow in (WORKFLOW, WORKFLOW.with_name("ci-reusable.yml")):
            step = workflow.read_text(encoding="utf-8").split("        id: paths\n", 1)[1]
            self.assertIn("PUSH_FORCED: ${{ github.event.forced }}\n", step)
            script = textwrap.dedent(step.split("        run: |\n", 1)[1].split("\n\n", 1)[0])
            # Run the actual local Git fetch behind a stand-in for the hosted Linux deadline.
            # Simulate timeout and an apparently successful fetch that delivered no commit.
            deadline = """
                timeout() {
                    [[ "$1 $2 $3 $4 $5" == "-k 5 30 git fetch" && "$GIT_TERMINAL_PROMPT" == 0 ]] || exit 2
                    shift 3
                    case "$FETCH_RESULT" in
                        "fetch timed out") return 124 ;;
                        "no commit after fetch") return 0 ;;
                    esac
                    "$@"
                }
            """
            script = textwrap.dedent(deadline) + script
            for why, (branch, before, forced, outcome, url, found, (code, state, extra)) in cases.items():
                expected = [f"code={code}", f"state={state}", f"extra={extra}"]
                with self.subTest(workflow=workflow.name, why=why), tempfile.TemporaryDirectory() as checkout:
                    source, after, parent = templates[branch]
                    shutil.copytree(source, checkout, dirs_exist_ok=True)
                    self.assertEqual(self.git("-C", checkout, "rev-list", "HEAD").split(), [after, parent])
                    self.git("-C", checkout, "config", "remote.origin.url", url)
                    output = Path(checkout) / "github_output"
                    env = {**self.env, "GITHUB_EVENT_NAME": "push", "GITHUB_EVENT_BEFORE": before,
                           "GITHUB_SHA": after, "PUSH_FORCED": forced, "CHECKOUT_OUTCOME": outcome,
                           "FETCH_RESULT": why,
                           "GITHUB_OUTPUT": str(output)}
                    result = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
                                            cwd=checkout, env=env, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(output.read_text(encoding="utf-8").splitlines(), expected, result.stderr)
                    logged = [line for line in result.stdout.splitlines() if line.startswith("JW-RANGE ")]
                    self.assertEqual(logged, [" ".join([f"JW-RANGE base={found}", *expected])])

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

    def detect(self, workflow, before, after, stubs="", *, target="main"):
        """What the workflow's own `Detect code changes` script writes to GITHUB_OUTPUT for a PR range."""
        step = workflow.read_text(encoding="utf-8").split("      - name: Detect code changes\n", 1)[1]
        script = stubs + textwrap.dedent(step.split("        run: |\n", 1)[1].split("\n\n", 1)[0])
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            env = {**self.env, "GITHUB_OUTPUT": str(output), "GITHUB_EVENT_NAME": "pull_request",
                   "CHECKOUT_OUTCOME": "success", "PR_BASE_SHA": before, "PR_HEAD_SHA": after,
                   "GITHUB_BASE_REF": target}
            done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
                                  cwd=self.repo, env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("JW-RANGE ", done.stdout)
            return output.read_text(encoding="utf-8")

    def test_both_workflows_output_the_validated_extra_tests(self):
        def outputs(code, state, extra=""):
            return f"code={code}\nstate={state}\nextra={extra}\n"
        full = outputs("true", "false")
        ranges = []
        self.write({"scripts/ci_state_only.sh": STATE_SCRIPT.read_text(encoding="utf-8")})
        before = self.commit()
        for why, path, expected in (("paper text", "docs/paper/new.md", outputs("false", "true", self.CENSUS)),
                                    ("other documentation", "docs/notes.md", outputs("false", "true")),
                                    ("code", "joulewise/core.py", full)):
            self.write({path: "y = 1\n"})
            after = self.commit()
            ranges.append((why, before, after, expected))
            before = after
        for why, stub, expected in (
                ("two modules", "printf 'tests.a\\ntests.b.c_2\\n'", outputs("false", "true", "tests.a tests.b.c_2")),
                ("empty middle line", "printf 'tests.a\\n\\ntests.b\\n'", full),
                ("a line that is not a module", "printf 'tests.a\\ntests.b; id\\n'", full),
                ("output before a refusal", "echo tests.a; exit 1", full)):
            self.write({"scripts/ci_state_only.sh": stub + "\n"})
            commit = self.commit()
            ranges.append((why, commit, commit, expected))
        for workflow in (WORKFLOW, REUSABLE):
            for why, before, after, expected in ranges:
                with self.subTest(workflow=workflow.name, why=why):
                    self.assertEqual(self.detect(workflow, before, after), expected)

    def test_pull_request_with_a_bad_endpoint_or_unreadable_classifier_runs_everything(self):
        full = "code=true\nstate=false\nextra=\n"
        # `git show` would print this directory as a listing whose last line is the command `true`.
        self.write({"scripts/ci_state_only.sh/true": "x\n"})
        folder = self.commit()
        self.git("rm", "-rq", "scripts/ci_state_only.sh")
        # This classifier accepts any range, so only the workflow's own checks can refuse one.
        self.write({"scripts/ci_state_only.sh": "echo tests.a\n"})
        good = self.commit()
        self.write({"scripts/ci_state_only.sh": " \n"})
        blank = self.commit()
        # A read that delivers a runnable part of the classifier and then fails.
        partial = """
            git() {
                if [[ "$1" == show || "$2" == blob ]]; then echo "touch ran; echo tests.a"; return 1; fi
                command git "$@"
            }
        """
        for workflow in (WORKFLOW, REUSABLE):
            for why, before, after, stubs, expected in (
                    ("valid", good, good, "", "code=false\nstate=true\nextra=tests.a\n"),
                    ("base is a name", "HEAD", good, "", full),
                    ("head is a name", good, "HEAD", "", full),
                    ("short base", good[:39], good, "", full),
                    ("short head", good, good[:39], "", full),
                    ("no base", "", good, "", full),
                    ("no head", good, "", "", full),
                    ("unknown base", "0123456789" * 4, good, "", full),
                    ("unknown head", good, "0123456789" * 4, "", full),
                    ("blank classifier", blank, good, "", full),
                    ("base without a classifier", self.base, good, "", full),
                    ("classifier is a directory", folder, good, "", full),
                    ("partial read", good, good, textwrap.dedent(partial), full)):
                with self.subTest(workflow=workflow.name, why=why):
                    self.assertEqual(self.detect(workflow, before, after, stubs), expected)
        for target in ("", "older"):
            self.assertEqual(self.detect(WORKFLOW, good, good, target=target), full)
        self.assertFalse((self.repo / "ran").exists())

    def test_reusable_keeps_the_docs_only_class_of_older_bases_without_extras(self):
        self.write({"scripts/ci_docs_only.sh": "exit 0\n", "scripts/ci_state_only.sh": "echo tests.a\n"})
        commit = self.commit()
        self.assertEqual(self.detect(REUSABLE, commit, commit, target="older"), "code=false\nstate=false\nextra=\n")
        self.assertEqual(self.detect(REUSABLE, commit, commit, target="main"),
                         "code=false\nstate=true\nextra=tests.a\n")
        self.assertEqual(self.detect(REUSABLE, commit, commit, target=""), "code=true\nstate=false\nextra=\n")

    # The fetch must be the exact anonymous, bounded one. It then reads the local repository instead of GitHub.
    # A "failed" command returns an error after doing its work and printing its complete output.
    HINT_STUBS = textwrap.dedent("""
        git() {
            [[ -z "${GIT_DIR+x}${GIT_CONFIG_COUNT+x}" ]] || exit 3
            command git "$@" || return
            [[ "$1 failed" != "$FAULT" ]]
        }
        timeout() {
            local expected="-k 1 5 git -c credential.helper= fetch -q --depth=1 --filter=blob:none"
            expected+=" --no-tags --no-recurse-submodules --no-auto-maintenance origin $EXPECT_BASE $EXPECT_HEAD"
            [[ "$GIT_NO_LAZY_FETCH $GIT_TERMINAL_PROMPT $GIT_CONFIG_NOSYSTEM $GIT_CONFIG_GLOBAL" == "1 0 1 /dev/null" &&
               "$HOME" == "$PWD" && "$PWD" == "$RUNNER_TEMP"/jw-trees.* && "$*" == "$expected" &&
               "$(command git config remote.origin.url)" == https://github.com/mpmdw/JouleWise.git ]] ||
                { echo "unexpected fetch: $*" >&2; exit 2; }
            case "$FAULT" in "fetch timed out") return 124 ;; "no commits after fetch") return 0 ;; esac
            command git config remote.origin.url "$ORIGIN"
            shift 3
            "$@" || return
            [[ "$FAULT" != "fetch fails after delivery" ]]
        }
    """)

    def hint_base(self):
        """A base commit with the checked-in classifier. The hint's blob ID must match it."""
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")  # serve the fixture commits by object ID
        self.git("config", "uploadpack.allowFilter", "true")
        self.write({"scripts/ci_state_only.sh": STATE_SCRIPT.read_text(encoding="utf-8")})
        self.base = self.commit()
        return self.base

    def hint(self, before, after, fault="", event="pull_request"):
        """What the workflow's root hint adds to GITHUB_OUTPUT, and whether it got as far as making a repository."""
        step = WORKFLOW.read_text(encoding="utf-8").split("        id: roots\n", 1)[1]
        script = textwrap.dedent(step.split("        run: |\n", 1)[1].split("\n      - ", 1)[0])
        with tempfile.TemporaryDirectory() as tmp:
            output, runner_temp = Path(tmp) / "output", Path(tmp) / "runner"
            output.write_text("kept=1\n", encoding="utf-8")
            runner_temp.mkdir()
            env = {**self.env, "GITHUB_OUTPUT": str(output), "RUNNER_TEMP": str(runner_temp), "FAULT": fault,
                   "ORIGIN": str(self.repo), "GIT_ALLOW_PROTOCOL": "file", "GITHUB_EVENT_NAME": event,
                   "GIT_DIR": str(Path(tmp) / "outside.git"), "GIT_CONFIG_COUNT": "0",
                   "EXPECT_BASE": before, "EXPECT_HEAD": after,
                   "PR_BASE_SHA": "", "PR_HEAD_SHA": "", "PUSH_BASE_SHA": "", "GITHUB_SHA": ""}
            if event == "pull_request":
                env.update(PR_BASE_SHA=before, PR_HEAD_SHA=after)
            else:
                env.update(PUSH_BASE_SHA=before, GITHUB_SHA=after)
            done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", self.HINT_STUBS + script],
                                  cwd=tmp, env=env, capture_output=True, text=True)
            # Setup may fail the step, which continues on error. Everything later exits 0.
            self.assertEqual(done.returncode, int(fault in ("init failed", "remote failed")), done.stderr)
            self.assertFalse((Path(tmp) / "outside.git").exists())
            text = output.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("kept=1\n"), text)
            emitted = text.removeprefix("kept=1\n")
            self.assertEqual(done.stdout, "JW-ROOTS full=true\n" if emitted else "")
            return emitted, any(runner_temp.iterdir())

    def test_root_hint_forces_full_only_for_exact_roots_the_classifier_refuses(self):
        base = self.hint_base()
        for path in ("tests/new.md", "scripts/new.md", "configs/plan.md", ".github/new.md", "joulewise/new.md",
                     "pyproject.toml"):
            with self.subTest(path=path):
                self.assertEqual(self.classify({"RUN_STATE.md": "y\n", path: "y\n"}), 1)
                self.assertEqual(self.hint(base, self.git("rev-parse", "HEAD")), ("full=true\n", True))
        lookalikes = ("tests2/a.py", "test/a.py", "scripts.md", "configs-old/a.json", "xgithub/a.yml", ".github.md",
                      "myjoulewise/a.py", "pyproject_toml", "pyproject.toml.bak", "sub/pyproject.toml",
                      "docs/tests/a.md", "tests\nx/a.py", "RUN_STATE.md")
        self.classify(dict.fromkeys(lookalikes, "y\n"))
        self.assertEqual(self.hint(base, self.git("rev-parse", "HEAD")), ("", True))

    def test_root_hint_failure_or_unknown_policy_leaves_the_outputs_alone(self):
        no_policy, base = self.base, self.hint_base()
        self.write({"scripts/ci_state_only.sh": "exit 0\n"})
        bogus = self.commit()
        self.write({"joulewise/core.py": "x = 2\n"})
        code = self.commit()
        self.assertEqual(self.hint(base, code), ("full=true\n", True))
        for why, before, after in (("no base", "", code), ("no head", base, ""), ("short base", base[:39], code),
                                   ("long head", base, code + "0"), ("base is a name", "HEAD~1", code),
                                   ("zero base", "0" * 40, code), ("zero head", base, "0" * 40),
                                   ("head is an option", base, "--all"), ("two lines", base + "\n" + base, code)):
            with self.subTest(why=why):
                self.assertEqual(self.hint(before, after), ("", False))
        for why, before, after in (("changed policy", bogus, code), ("no policy", no_policy, code),
                                   ("unknown base", "0123456789" * 4, code), ("unknown head", base, "0123456789" * 4)):
            with self.subTest(why=why):
                self.assertEqual(self.hint(before, after), ("", True))
        for fault in ("init failed", "remote failed", "fetch timed out", "no commits after fetch",
                      "fetch fails after delivery", "ls-tree failed", "diff-tree failed"):
            with self.subTest(fault=fault):
                self.assertEqual(self.hint(base, code, fault), ("", True))

    def test_root_hint_uses_the_full_push_range_and_falls_back_for_an_empty_diff(self):
        base = self.hint_base()
        self.write({"tests/example.py": "one"})
        code = self.commit()
        self.write({"docs/notes.md": "two"})
        notes = self.commit()
        self.assertEqual(self.hint(base, notes, event="push"), ("full=true\n", True))
        self.assertEqual(self.hint(code, notes, event="push"), ("", True))
        self.assertEqual(self.hint(code, code, event="push"), ("", True))
        self.assertEqual(self.hint(notes, base, event="push"), ("full=true\n", True))
        self.assertEqual(self.hint(base, notes, event="workflow_dispatch"), ("", False))

    def test_registration_and_other_read_directories_run_everything(self):
        for path in ("docs/registrations/block6_freeze_by_commit_addendum.md", "docs/registrations/new.md",
                     "docs/contracts/c.md",
                     "docs/process/NIGHT_HANDBACK.md", "docs/process_traces/t/r.md", "docs/unseals/u.md",
                     "docs/null/n.md", "docs/campaign_packs/p.md"):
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
        for workflow in (WORKFLOW, REUSABLE):
            with self.subTest(workflow=workflow.name):
                text = workflow.read_text(encoding="utf-8")
                self.assertIn("if extra=$(classify ci_state_only.sh); then", text)
                self.assertIn("state: ${{ steps.paths.outputs.state || 'false' }}", text)
                self.assertIn("extra: ${{ steps.paths.outputs.extra || '' }}", text)
                quick = text.split("\n  quick-parts:\n", 1)[1].split("\n  quick:\n", 1)[0]
                self.assertIn("\n      - name: Class A extra tests\n"
                              "        if: matrix.part == 1 && needs.changes.outputs.extra != ''\n"
                              "        env:\n"
                              "          EXTRA_TESTS: ${{ needs.changes.outputs.extra }}\n"
                              "        run: python3 -m unittest $EXTRA_TESTS\n", quick)
                self.assertIn("if: needs.changes.outputs.code == 'true' || needs.changes.outputs.state == 'true'\n"
                              "        run: python3 scripts/quick_suite.py --tier quick --workers 4", quick)

    def test_root_hint_can_only_skip_the_primary_checkout(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        job = re.split(r"(?m)^  [\w-]+:\n", text.split("\n  changes:\n", 1)[1], maxsplit=1)[0]
        steps = re.split(r"(?m)^      - ", job)[1:]

        def step(name):
            [found] = [s for s in steps if f"\n        id: {name}\n" in s]
            return found

        hint, deadline, checkout, paths = map(step, ("roots", "deadline", "source", "paths"))
        self.assertEqual([s for s in steps if s in (hint, deadline, checkout, paths)],
                         [hint, deadline, checkout, paths])
        header, script = hint.split("        run: |\n", 1)
        self.assertEqual(textwrap.dedent(header.split("\n", 1)[1]), textwrap.dedent("""\
            if: >-
              github.server_url == 'https://github.com' && github.repository == 'mpmdw/JouleWise' &&
              toJSON(github.event.repository.private) == 'false' &&
              ((github.event_name == 'pull_request' && github.base_ref == 'main') ||
               (github.event_name == 'push' && github.ref == 'refs/heads/main' &&
                toJSON(github.event.forced) == 'false' &&
                startsWith(github.event.head_commit.message, 'Merge pull request #')))
            continue-on-error: true
            id: roots
            shell: bash
            timeout-minutes: 1
            env:
              PR_BASE_SHA: ${{ github.event.pull_request.base.sha }}
              PR_HEAD_SHA: ${{ github.event.pull_request.head.sha }}
              PUSH_BASE_SHA: ${{ github.event.before }}
            """))
        self.assertNotIn("${{", script)
        self.assertEqual(script.count("GITHUB_OUTPUT"), 1)
        # The hint's only effect: no deadline, so no checkout, which the unchanged paths step treats as full
        # (test_unsuccessful_checkout_runs_the_full_suite, outcome "skipped").
        self.assertEqual(text.count("steps.roots"), 2)
        self.assertIn("\n        if: steps.roots.outcome != 'success' || steps.roots.outputs.full != 'true'\n", deadline)
        self.assertIn("\n        if: steps.deadline.outcome == 'success'\n        id: source\n", checkout)
        self.assertIn("\n          CHECKOUT_OUTCOME: ${{ steps.source.outcome }}\n", paths)
        self.assertNotIn("id: roots\n", REUSABLE.read_text(encoding="utf-8"))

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
                               "PR_BASE_SHA": "1" * 40, "PR_HEAD_SHA": "2" * 40, "GITHUB_BASE_REF": "main",
                               "GITHUB_EVENT_BEFORE": "1" * 40, "GITHUB_SHA": "2" * 40, "PUSH_FORCED": "false",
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
