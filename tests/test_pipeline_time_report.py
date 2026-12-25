"""Focused regression tests for scripts/pipeline_time_report.py and batched commit checks.

Uses hermetic disposable local Git repos under system temp and stubbed forge (`gh`)
calls while preserving the caller environment when executing code under test.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from joulewise.pipeline_time import alarms, report, sources
from scripts import pipeline_time_report as rep
from tests.git_fixture import clone_git_fixture, init_git_fixture
from tests.test_pipeline_time_detect import HEADER, POINTER_ARMED, item

_FIXTURE_STRIP_ENV = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_CONFIG",
    "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_NO_LAZY_FETCH",
    "GIT_OPTIONAL_LOCKS",
)


def _fixture_git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _FIXTURE_STRIP_ENV}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    return env


def _git_fixture(repo: Path | None, *args: str) -> str:
    argv = ["git", *(["-C", str(repo)] if repo is not None else []), *args]
    done = subprocess.run(argv, capture_output=True, text=True, check=True, env=_fixture_git_env())
    return done.stdout.strip()


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    with mock.patch.dict(os.environ, _fixture_git_env(), clear=True):
        init_git_fixture(repo, "-b", "main")
    _git_fixture(repo, "config", "user.name", "Test")
    _git_fixture(repo, "config", "user.email", "test@example.invalid")


def _commit(repo: Path, files: dict[str, str], msg: str, *, allow_empty: bool = False) -> str:
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        _git_fixture(repo, "add", rel)
    extra = ("--allow-empty",) if allow_empty else ()
    _git_fixture(repo, "commit", "-q", *extra, "-m", msg)
    return _git_fixture(repo, "rev-parse", "HEAD")


class CountingRealRunner:
    """Runs real git commands in the caller's environment while stubbing `gh`."""

    def __init__(self, gh_replies: dict[str, tuple[int, str, str]] | None = None, fail_fetch: bool = False):
        self.gh_replies = gh_replies or {}
        self.fail_fetch = fail_fetch
        self.real_procs = 0
        self.diff_tree_procs = 0

    def __call__(self, argv, timeout=60, input_text=None):
        if argv and argv[0] == "gh":
            return self.gh_replies.get(" ".join(argv[:3]), (0, "[]", ""))
        if self.fail_fetch and "fetch" in argv:
            return (128, "", "fatal: fetch failed")
        self.real_procs += 1
        if "diff-tree" in argv:
            self.diff_tree_procs += 1
        return alarms.default_runner(argv, timeout=timeout, input_text=input_text)


class StateOnlyCommitsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.tmp = Path(cls._tmp.name)
        r = cls.repo = cls.tmp / "repo"
        _init_repo(r)

        cls.c_root = _commit(r, {"README.md": "root\n"}, "root")
        cls.c_state = _commit(r, {"RUN_STATE.md": "s1\n", "TASK_QUEUE.md": "q1\n",
                                  "docs/note.txt": "d\n", "NOTES.md": "m\n"}, "state")
        cls.c_code = _commit(r, {"pkg/app.py": "X = 1\n" * 10}, "code")
        cls.c_mixed = _commit(r, {"RUN_STATE.md": "s2\n", "pkg/app.py": "X = 2\n" * 10}, "mixed")
        cls.c_empty = _commit(r, {}, "empty", allow_empty=True)

        _git_fixture(r, "mv", "pkg/app.py", "docs/moved.md")
        _git_fixture(r, "commit", "-q", "-m", "rename code to doc")
        cls.c_rename = _git_fixture(r, "rev-parse", "HEAD")

        # Merge where both parents change only state/docs -> True.
        _git_fixture(r, "checkout", "-q", "-b", "br-doc")
        _commit(r, {"docs/br.md": "b\n"}, "br doc")
        _git_fixture(r, "checkout", "-q", "main")
        _commit(r, {"RUN_STATE.md": "s3\n"}, "main doc")
        _git_fixture(r, "merge", "-q", "--no-ff", "br-doc", "-m", "merge state")
        cls.c_merge_state = _git_fixture(r, "rev-parse", "HEAD")

        # Merge where parent 1 diff is code and parent 2 diff is docs -> False (must not wipe p1).
        _git_fixture(r, "checkout", "-q", "-b", "br-code")
        _commit(r, {"pkg/br.py": "B = 1\n"}, "br code")
        _git_fixture(r, "checkout", "-q", "main")
        _commit(r, {"docs/main.md": "m\n"}, "main doc")
        _git_fixture(r, "merge", "-q", "--no-ff", "br-code", "-m", "merge code p1")
        cls.c_merge_code_p1 = _git_fixture(r, "rev-parse", "HEAD")

        # -s ours merge where parent 1 has no diff and parent 2 has code -> False.
        _git_fixture(r, "checkout", "-q", "-b", "br-ours")
        _commit(r, {"pkg/ours.py": "O = 1\n"}, "br ours")
        _git_fixture(r, "checkout", "-q", "main")
        _git_fixture(r, "merge", "-q", "--no-ff", "-s", "ours", "br-ours", "-m", "merge ours")
        cls.c_merge_ours = _git_fixture(r, "rev-parse", "HEAD")

        # Odd paths: spaces, UTF-8, quotes, tabs, and 40-hex filename.
        cls.c_odd = _commit(r, {
            "docs/space name.md": "sp\n",
            "docs/café.md": "u\n",
            'docs/a"b.md': "q\n",
            "docs/a\tb.md": "t\n",
            "0123456789abcdef0123456789abcdef01234567": "hex\n",
        }, "odd paths")

    def test_batch_parity_order_dedupe_and_invocation_count(self):
        shas = [
            self.c_root, self.c_state, self.c_code, self.c_mixed, self.c_empty, self.c_rename,
            self.c_merge_state, self.c_merge_code_p1, self.c_merge_ours, self.c_odd,
            "f" * 40, self.c_state.upper(), self.c_code,
        ]
        expected = {sha: sources.state_only_commit(self.repo, sha) for sha in dict.fromkeys(shas)}
        runner = CountingRealRunner()
        actual = sources.state_only_commits(self.repo, shas, runner=runner)
        self.assertEqual(list(actual.keys()), list(expected.keys()))
        self.assertEqual(actual, expected)
        self.assertEqual(runner.diff_tree_procs, 1)
        self.assertIs(actual[self.c_root], False)
        self.assertIs(actual[self.c_state], True)
        self.assertIs(actual[self.c_state.upper()], True)
        self.assertIs(actual[self.c_code], False)
        self.assertIs(actual[self.c_mixed], False)
        self.assertIs(actual[self.c_empty], False)
        self.assertIs(actual[self.c_rename], False)
        self.assertIs(actual[self.c_merge_state], True)
        self.assertIs(actual[self.c_merge_code_p1], False)
        self.assertIs(actual[self.c_merge_ours], False)
        self.assertIs(actual[self.c_odd], False)
        self.assertIsNone(actual["f" * 40])

        # A path can make a command-line revision ambiguous, even for a full ID.
        conflicting = self.repo / self.c_state
        conflicting.touch()
        try:
            for_commit = sources.state_only_commit(self.repo, self.c_state)
            runner = CountingRealRunner()
            actual = sources.state_only_commits(
                str(self.repo), [self.c_state, self.c_code, self.c_root], runner=runner)
            self.assertEqual(actual, {self.c_state: for_commit, self.c_code: False, self.c_root: False})
            self.assertEqual(runner.diff_tree_procs, 2)  # One batch plus the ambiguous revision.
        finally:
            conflicting.unlink()

        # Non-40-hex revisions and chunking retain exact parity and key order.
        mixed_revs = [self.c_state[:10], self.c_code, "not-a-sha", self.c_state, f"{self.c_state}\n", self.c_root]
        exp_mixed = {rev: sources.state_only_commit(self.repo, rev) for rev in mixed_revs}
        got_mixed = sources.state_only_commits(self.repo, mixed_revs, batch_size=2)
        self.assertEqual(list(got_mixed.keys()), mixed_revs)
        self.assertEqual(got_mixed, exp_mixed)

    def test_batch_classification_ignores_git_log_encoding(self):
        def encoded(argv, timeout=60, input_text=None):
            return alarms.default_runner(
                ["git", "-c", "i18n.logOutputEncoding=UTF-16", *argv[1:]],
                timeout=timeout, input_text=input_text,
            )

        shas = [self.c_state, self.c_code]
        expected = {s: sources.state_only_commit(self.repo, s, encoded) for s in shas}
        self.assertEqual(expected, {self.c_state: True, self.c_code: False})
        self.assertEqual(sources.state_only_commits(self.repo, shas, encoded), expected)

    def test_incomplete_repo_and_non_git_fallbacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "missing-parent"
            shutil.copytree(self.repo, broken)
            obj = broken / ".git/objects" / self.c_state[:2] / self.c_state[2:]
            os.chmod(obj, 0o644)
            obj.unlink()
            shas = [self.c_mixed, self.c_code, self.c_root]
            expected = {sha: sources.state_only_commit(broken, sha) for sha in shas}
            self.assertEqual(sources.state_only_commits(broken, shas), expected)
            self.assertEqual(expected, {self.c_mixed: False, self.c_code: None, self.c_root: False})

            nongit = Path(tmp) / "not-a-repo"
            nongit.mkdir()
            self.assertEqual(sources.state_only_commits(nongit, [self.c_state, self.c_code]),
                             {self.c_state: None, self.c_code: None})

    def test_bad_output_stderr_and_weird_runner_fallbacks(self):
        s1, s2, bogus = "a" * 40, "b" * 40, "c" * 40
        calls = []

        def basic_runner(argv, timeout=60, input_text=None):
            calls.append(list(argv))
            return (0, "RUN_STATE.md\n", "")

        self.assertEqual(sources.state_only_commits(Path("."), [], runner=basic_runner), {})
        self.assertEqual(calls, [])
        self.assertEqual(sources.state_only_commits(Path("."), [s1, s1, s1], runner=basic_runner), {s1: True})
        self.assertEqual(len(calls), 1)
        self.assertNotIn("--stdin", calls[0])

        # 2-arg runner without `input_text` deduplicates cleanly without TypeError.
        legacy_calls = []

        def legacy_runner(argv, timeout=60):
            legacy_calls.append(list(argv))
            return (0, "RUN_STATE.md\n" if argv[-1] == s1 else "app.py\n", "")

        self.assertEqual(sources.state_only_commits(Path("."), [s1, s2, s1], runner=legacy_runner),
                         {s1: True, s2: False})
        self.assertEqual(len(legacy_calls), 2)

        # Internal TypeError inside a buggy runner must still propagate.
        def buggy_runner(argv, timeout=60, input_text=None):
            if input_text is not None:
                raise TypeError("internal runner bug")
            return (0, "", "")

        with self.assertRaisesRegex(TypeError, "internal runner bug"):
            sources.state_only_commits(Path("."), [s1, s2], runner=buggy_runner)

        for bad_reply in (
            (1, f"\x00{s1}\n\napp.py\n\x00{s2}\n\nRUN_STATE.md\n", ""),
            (0, "RUN_STATE.md\n", ""),
            (0, f"\x00{bogus}\n\nRUN_STATE.md\n", ""),
            (0, f"\x00{s1}\n\nRUN_STATE.md\n\x00{s2}\n\napp.py\n", "error: object problem\n"),
        ):
            seen = []

            def fallback_runner(argv, timeout=60, input_text=None, reply=bad_reply):
                seen.append(list(argv))
                if "--stdin" in argv:
                    return reply
                return (0, "RUN_STATE.md\n" if argv[-1] == s1 else "app.py\n", "")

            self.assertEqual(sources.state_only_commits(Path("."), [s1, s2], runner=fallback_runner),
                             {s1: True, s2: False})
            self.assertEqual(len(seen), 3)


class PipelineTimeReportGatherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.tmp = Path(cls._tmp.name)

        cls.origin = cls.tmp / "origin.git"
        cls.origin.mkdir()
        with mock.patch.dict(os.environ, _fixture_git_env(), clear=True):
            init_git_fixture(cls.origin, "--bare", "--quiet", "-b", "main")
        seed = cls.tmp / "seed"
        _init_repo(seed)
        _git_fixture(seed, "remote", "add", "origin", str(cls.origin))

        closed_rs = HEADER + item(305, "magistrate", "2026-11-12 22:27", "the NIGHT IS CLOSED") + POINTER_ARMED[len(HEADER):]
        cls.c_root = _commit(seed, {"RUN_STATE.md": closed_rs}, "root")
        cls.c_state1 = _commit(seed, {"docs/r1.md": "d1\n"}, "state 1")
        cls.c_code1 = _commit(seed, {"pkg/mod.py": "X = 1\n"}, "code 1")
        cls.c_state2 = _commit(seed, {"RUN_STATE.md": closed_rs + "\n<!-- u -->\n"}, "state 2")
        _git_fixture(seed, "push", "--quiet", "origin", "main")

        cls.local = cls.tmp / "local"
        with mock.patch.dict(os.environ, _fixture_git_env(), clear=True):
            clone_git_fixture(cls.origin, cls.local, "--quiet")
        _git_fixture(None, *sources.fetch_argv(cls.local)[1:])
        cls.c_unfetched = _commit(seed, {"docs/unfetched.md": "later\n"}, "unpushed")

    def _args(self):
        return argparse.Namespace(
            end="2026-11-15T00:00:00-08:00", days=3.0, run_state=None, repo="example/repo",
            run_limit=1000, ledger=str(self.tmp / "no-ledger.jsonl"),
        )

    def _run_row(self, sha, *, workflow="ci", event="push", updated="2026-11-13T12:10:00Z", attempt=1):
        return {
            "databaseId": attempt, "workflowName": workflow, "event": event, "headBranch": "main",
            "headSha": sha, "status": "completed", "conclusion": "success",
            "createdAt": "2026-11-13T12:00:00Z", "startedAt": "2026-11-13T12:00:00Z",
            "updatedAt": updated, "attempt": attempt,
        }

    def test_gather_deduplicates_batches_and_preserves_report_bytes(self):
        runs = [
            self._run_row(self.c_state1, attempt=1),
            self._run_row(self.c_state1, attempt=2),
            self._run_row(self.c_code1, attempt=1),
            self._run_row(self.c_code1, attempt=2),
            self._run_row(self.c_state2, updated="2026-11-13T12:02:00Z", attempt=1),
            self._run_row(self.c_root, attempt=1),
            self._run_row(self.c_unfetched, attempt=1),
            self._run_row(self.c_code1, event="pull_request", attempt=1),
            self._run_row(self.c_state1, workflow="other", attempt=1),
            self._run_row("", attempt=1),
        ]
        prs = [{"number": 1, "createdAt": "2026-11-13T00:00:00Z", "mergedAt": "2026-11-13T04:00:00Z", "title": "t"}]
        gh_replies = {"gh run list": (0, json.dumps(runs), ""), "gh pr list": (0, json.dumps(prs), "")}

        baseline_state_only = {}
        for run in runs:
            if run.get("workflowName") == "ci" and run.get("event") == "push" and run.get("headSha"):
                baseline_state_only.setdefault(run["headSha"], sources.state_only_commit(self.local, run["headSha"]))

        runner = CountingRealRunner(gh_replies=gh_replies)
        with mock.patch.object(rep, "REPO", self.local):
            inputs = rep.gather(self._args(), runner=runner)

        self.assertEqual(list(inputs.state_only.keys()), list(baseline_state_only.keys()))
        self.assertEqual(inputs.state_only, baseline_state_only)
        self.assertEqual(runner.diff_tree_procs, 1)
        self.assertEqual(runner.real_procs, 3)

        fixed_now = 1794729600.0
        with mock.patch("joulewise.pipeline_time.report.time.time", return_value=fixed_now):
            md_new, sum_new = report.build(inputs)
            md_old, sum_old = report.build(report.Inputs(
                inputs.start, inputs.end, inputs.ledger_rows, inputs.ci_runs,
                inputs.prs, inputs.run_state, baseline_state_only,
            ))
        self.assertEqual(md_new.encode("utf-8"), md_old.encode("utf-8"))
        self.assertEqual(sum_new, sum_old)

    def test_gather_fetch_failure_and_gh_failure(self):
        runs = [self._run_row(self.c_state1), self._run_row(self.c_unfetched), self._run_row(self.c_code1)]
        runner = CountingRealRunner(
            gh_replies={"gh run list": (0, json.dumps(runs), ""), "gh pr list": (0, "[]", "")},
            fail_fetch=True,
        )
        with mock.patch.object(rep, "REPO", self.local):
            inputs = rep.gather(self._args(), runner=runner)
        self.assertIsNotNone(inputs.run_state)
        self.assertEqual(inputs.state_only, {self.c_state1: True, self.c_unfetched: None, self.c_code1: False})
        self.assertEqual(runner.diff_tree_procs, 1)

        offline = CountingRealRunner(gh_replies={"gh run list": (1, "", "offline"), "gh pr list": (1, "", "offline")})
        with mock.patch.object(rep, "REPO", self.local):
            inputs_off = rep.gather(self._args(), runner=offline)
        self.assertIsNone(inputs_off.ci_runs)
        self.assertEqual(inputs_off.state_only, {})
        self.assertEqual(offline.diff_tree_procs, 0)


if __name__ == "__main__":
    unittest.main()
