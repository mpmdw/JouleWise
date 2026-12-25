"""RUN_STATE writer acceptance against fixture files and temporary Git repos."""

from __future__ import annotations

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts import gen_current, run_state_add as add, run_state_items as items
from tests.git_fixture import clone_git_fixture, init_git_fixture
from tests.test_run_state_items import EXPIRY, ISSUED, LEGACY, change, doc, item


ISSUED_ISO = "2026-11-18T11:33:20Z"


def request(**updates):
    return {"heading": "A new item", "body": "An ordinary body.\n", "pointer": None,
            "owner": "lead", "status": "ISSUED", "issued_epoch_s": ISSUED,
            "expires_epoch_s": None, "sets": [], "supersedes": [], "with": [],
            "message": None, "trailers": [], **updates}


def cli(*arguments):
    output, errors = StringIO(), StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        code = add.main(list(arguments))
    return code, output.getvalue(), errors.getvalue()


class LocalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="typed-run-state-fixture-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.run_state, self.current = self.directory / "RUN_STATE.md", self.directory / "CURRENT.json"
        self.run_state.write_text(doc([item(23), item(22), item(21)]), encoding="utf-8")
        gen_current.generate(self.run_state, self.current)
        self.body = self.directory / "body.md"

    def flags(self, *flags):
        return ("add", "--run-state", str(self.run_state), "--current", str(self.current), "--no-git",
                "--heading", "Fixture", "--owner", "lead", "--status", "CLOSED",
                "--body", str(self.body), "--issued", ISSUED_ISO, *flags)

    def test_a01_add_allocates_and_rebuilds_current(self):
        self.assertEqual(add.add_local(self.run_state, self.current, request(expires_epoch_s=EXPIRY)), 24)
        text = self.run_state.read_text(encoding="utf-8")
        self.assertTrue(text.split(add.TOP_MARKER, 1)[1].startswith("\n\n24. **A new item**\n"))
        parsed = items.parse(text)
        self.assertEqual(items.validate(parsed), [])
        self.assertEqual(self.current.read_bytes(), gen_current.render(text))
        self.assertEqual(json.loads(self.current.read_bytes())["open_items"][0],
                         {"item": 24, "status": "ISSUED", "owner": "lead", "expires_epoch_s": EXPIRY})

    def test_a02_self_replacement(self):
        self.assertEqual(add.add_local(self.run_state, self.current,
                                       request(heading="Record {{self}}", body="This is {{self}}.\n")), 24)
        text = self.run_state.read_text(encoding="utf-8")
        self.assertIn("24. **Record 24**", text)
        self.assertIn("This is 24.", text)
        self.assertNotIn("{{self}}", text)

    def test_a03_body_refusals_leave_both_files_unchanged(self):
        before = self.run_state.read_bytes(), self.current.read_bytes()
        for line in ("```item", "```pointer", "30. **x**"):
            with self.subTest(line=line):
                self.body.write_text(f"Body\n\n{line}\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "body cannot contain"):
                    add.add_local(self.run_state, self.current, request(body=self.body.read_text()))
                code, _, error = cli(*self.flags())
                self.assertEqual(code, 2)
                self.assertIn("body cannot contain", error)
                self.assertEqual((self.run_state.read_bytes(), self.current.read_bytes()), before)

    def test_a04_init_uses_maximum_heading_and_refuses_second_init(self):
        updated, cutover = add.init_text(LEGACY)
        self.assertEqual(cutover, 21)
        self.assertEqual(updated, doc())
        with self.assertRaisesRegex(ValueError, "already initialized"):
            add.init_text(updated)

    def test_unclosed_body_fence_refuses_add_and_preserves_item_404(self):
        initialized, cutover = add.init_text(LEGACY.replace("20. **", "403. **"))
        self.assertEqual(cutover, 404)
        self.run_state.write_text(initialized, encoding="utf-8")
        self.assertEqual(add.add_local(self.run_state, self.current, request()), 404)
        before = self.run_state.read_bytes(), self.current.read_bytes()
        for body in ("```\nunterminated", "~~~markdown\nunterminated", "````\n```\n"):
            with self.subTest(body=body):
                self.body.write_text(body, encoding="utf-8")
                code, _, error = cli(*self.flags())
                self.assertEqual(code, 2)
                self.assertIn("body line 1: unclosed code fence", error)
                self.assertEqual((self.run_state.read_bytes(), self.current.read_bytes()), before)
        self.assertEqual(json.loads(self.current.read_bytes())["open_items"][0]["item"], 404)
        self.assertEqual(add.add_local(self.run_state, self.current, request(body="```\nexample\n```")), 405)

    def test_insertion_rejects_a_lost_or_changed_previous_item(self):
        insert = add._insert_at
        before = self.run_state.read_bytes(), self.current.read_bytes()
        for replacement in ("", item(23, owner="ed")):
            with self.subTest(replacement=replacement):
                def damaged_insertion(text, top_line, rendered):
                    return insert(text, top_line, rendered).replace(item(23), replacement, 1)

                with mock.patch.object(add, "_insert_at", side_effect=damaged_insertion):
                    with self.assertRaisesRegex(ValueError, "preserve .*previous typed item"):
                        add.add_local(self.run_state, self.current, request())
                self.assertEqual((self.run_state.read_bytes(), self.current.read_bytes()), before)


class GitTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="typed-run-state-git-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.remote, self.a, self.b = (self.directory / name for name in ("remote.git", "a", "b"))
        home = self.directory / "home"
        home.mkdir()

        env = mock.patch.dict(os.environ, {
            "HOME": str(home),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Typed Fixture", "GIT_AUTHOR_EMAIL": "typed@example.invalid",
            "GIT_COMMITTER_NAME": "Typed Fixture", "GIT_COMMITTER_EMAIL": "typed@example.invalid",
        })
        # Drop the caller's Git variables and user-level ignore file before setting the fixture's.
        inherited = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")
                     and name not in ("JW_RUN_STATE_SPOOL", "SSH_ASKPASS", "XDG_CONFIG_HOME", "GH_CONFIG_DIR")}
        clean = mock.patch.dict(os.environ, inherited, clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        env.start()
        self.addCleanup(env.stop)
        self.remote.mkdir()
        init_git_fixture(self.remote, "--bare", "--initial-branch=main")
        self.assertEqual(self.git(self.remote, "rev-parse", "--is-bare-repository").strip(), "true")
        clone_git_fixture(self.remote, self.a)
        self.assertEqual(self.git(self.a, "symbolic-ref", "--short", "HEAD").strip(), "main")
        self.write_state(doc([item(24, status="CLOSED"), item(23), item(22), item(21)]))
        self.git(self.a, "push", "origin", "HEAD:refs/heads/main")
        self.base = self.remote_head()
        self.assertEqual(self.base, self.git(self.a, "rev-parse", "HEAD").strip())
        clone_git_fixture(self.remote, self.b)
        self.assertEqual(self.git(self.b, "rev-parse", "HEAD").strip(), self.base)
        self.spool = add._spool_dir(self.a)

    def git(self, repo, *args, input=None):
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                              text=True, encoding="utf-8", input=input).stdout

    def remote_head(self):
        return self.git(self.remote, "rev-parse", "refs/heads/main").strip()

    @contextmanager
    def origin_offline(self):
        offline = self.remote.rename(self.directory / "offline.git")
        try:
            yield
        finally:
            offline.rename(self.remote)

    def enqueue_offline(self, data, *, remote="origin"):
        with self.origin_offline(), self.assertRaisesRegex(add.GitFailure, "spooled at"):
            add.add_git(self.a, data, remote=remote, attempts=1)

    def write_state(self, text):
        source, current = self.a / add.RUN_STATE, self.a / add.CURRENT
        current.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(text, encoding="utf-8")
        current.write_bytes(gen_current.render(text))
        self.git(self.a, "add", "--", str(add.RUN_STATE), str(add.CURRENT))
        self.assertIn(str(add.RUN_STATE), self.git(self.a, "diff", "--cached", "--name-only").splitlines())
        self.git(self.a, "commit", "-m", "Synthetic state fixture")
        self.assertEqual(self.git(self.a, "show", "-s", "--format=%s").strip(), "Synthetic state fixture")

    def remote_items(self):
        parsed = items.parse(self.git(self.remote, "show", f"refs/heads/main:{add.RUN_STATE}"))
        self.assertEqual(items.validate(parsed), [])
        return [entry.number for entry in parsed.items]

    def call_in(self, repo, *flags):
        original = Path.cwd()
        try:
            os.chdir(repo)
            return cli(*flags)
        finally:
            os.chdir(original)

    def add_flags(self, *extra):
        body = self.directory / "input.md"
        body.write_text("Synthetic CLI body.", encoding="utf-8")
        return ("add", "--heading", "Fixture CLI", "--body", str(body), "--owner", "lead",
                "--status", "ISSUED", "--issued", ISSUED_ISO, *extra)

    def test_a05_illegal_set_aborts_before_write_or_commit(self):
        caller_head = self.git(self.a, "rev-parse", "HEAD")
        source = (self.a / add.RUN_STATE).read_bytes()
        current = (self.a / add.CURRENT).read_bytes()
        with mock.patch.object(add, "_commit", side_effect=AssertionError("invalid add cannot commit")):
            code, _, err = self.call_in(self.a, *self.add_flags("--set", f"24=ARMED@{ISSUED_ISO}"))
        self.assertEqual(code, 2)
        self.assertIn("ILLEGAL_TRANSITION", err)
        self.assertEqual((self.a / add.RUN_STATE).read_bytes(), source)
        self.assertEqual((self.a / add.CURRENT).read_bytes(), current)
        self.assertEqual(self.git(self.a, "rev-parse", "HEAD"), caller_head)
        self.assertEqual(self.remote_head(), self.base)
        self.assertEqual(list(self.spool.glob("*.json")), [])

    def test_a06_collision_retries_against_the_new_remote_head(self):
        landed_a, rejections = [], []
        git = add._git

        def interleave(repo, *args):
            if args[0] == "push" and not landed_a:
                # B took its number from the common head. A lands before B
                # advertises its push. A has its own spool lock like a remote host.
                with mock.patch.object(add, "_git", git), mock.patch.dict(
                        os.environ, {"JW_RUN_STATE_SPOOL": str(self.directory / "writer-a-spool")}):
                    landed_a.append(add.add_git(self.a, request(heading="Writer A")))
                self.assertEqual(self.remote_head(), landed_a[0][1])
            try:
                return git(repo, *args)
            except subprocess.CalledProcessError as error:
                if args[0] == "push":
                    rejections.append(error.stdout)
                raise

        with mock.patch.object(add, "_git", side_effect=interleave):
            number_b, head_b = add.add_git(self.b, request(heading="Writer B"))
        self.assertEqual(len(rejections), 1)
        self.assertIn("[rejected] (fetch first)", rejections[0])
        self.assertEqual(number_b, landed_a[0][0] + 1)
        self.assertEqual(self.remote_head(), head_b)
        self.assertEqual(self.remote_items(), [26, 25, 24, 23, 22, 21])

    def test_a07_network_failure_spools_original_request_then_flush_lands_it(self):
        data = request(issued_epoch_s=ISSUED + 10)
        with self.origin_offline(), self.assertRaises(add.GitFailure) as caught:
            add.add_git(self.a, data)
        self.assertEqual(caught.exception.code, 3)
        spooled, = self.spool.glob("*.json")
        self.assertEqual(json.loads(spooled.read_bytes()), data)
        self.assertEqual(self.remote_head(), self.base)
        code, output, error = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output.strip(), error), (0, f"25 {self.remote_head()}", ""))
        self.assertEqual(list(self.spool.glob("*.json")), [])
        text = self.git(self.remote, "show", f"refs/heads/main:{add.RUN_STATE}")
        self.assertEqual(items.parse(text).items[0].header["issued_epoch_s"], data["issued_epoch_s"])

    def test_a08_five_stale_pushes_are_spooled(self):
        # Install a bare receive hook that advances main using five preloaded
        # commits, simulating a competing writer after each advertisement.
        tree = self.git(self.remote, "rev-parse", "refs/heads/main^{tree}").strip()
        parent = self.base
        for attempt in range(1, 6):
            head = self.git(self.remote, "commit-tree", tree, "-p", parent, input=f"Race {attempt}\n").strip()
            ref = f"refs/fixture/race/{parent}"
            self.git(self.remote, "update-ref", ref, head)
            self.assertEqual(self.git(self.remote, "rev-parse", ref).strip(), head)
            parent = head
        hook = self.remote / "hooks/pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("""#!/bin/sh
set -eu
read old new ref
unset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
next=$(git rev-parse --verify "refs/fixture/race/$old")
git update-ref "$ref" "$next" "$old"
git rev-parse --verify "$ref" >> fixture-raced-heads
""", encoding="utf-8")
        hook.chmod(0o700)
        with self.assertRaises(add.RetriesExhausted) as caught:
            add.add_git(self.a, request())
        self.assertEqual(caught.exception.code, 4)
        self.assertEqual(len((self.remote / "fixture-raced-heads").read_text().splitlines()), 5)
        self.assertEqual(self.remote_head(), parent)
        self.assertEqual(self.remote_items(), [24, 23, 22, 21])
        spooled, = self.spool.glob("*.json")
        self.assertEqual(json.loads(spooled.read_bytes()), request())

    def test_a09_dirty_callers_branch_and_worktrees_are_preserved(self):
        self.git(self.b, "switch", "-c", "fixture-local")
        (self.b / add.RUN_STATE).write_text("Dirty tracked file.", encoding="utf-8")
        (self.b / "dirty.txt").write_text("Untracked file.", encoding="utf-8")

        def caller():
            return tuple(self.git(self.b, *args) for args in (
                ("rev-parse", "HEAD"), ("symbolic-ref", "--short", "HEAD"),
                ("status", "--porcelain"), ("worktree", "list", "--porcelain"),
                ("for-each-ref", "refs/joulewise/run-state-add/"),
            ))

        before = caller()
        self.assertEqual(before[1].strip(), "fixture-local")
        self.assertIn("?? dirty.txt", before[2])
        self.assertIn(" M RUN_STATE.md", before[2])
        number, head = add.add_git(self.b, request())
        self.assertEqual((number, head), (25, self.remote_head()))
        self.assertEqual(caller(), before)
        self.assertEqual((self.b / add.RUN_STATE).read_text(), "Dirty tracked file.")

    def test_a10_with_file_subject_and_trailers_land_in_one_commit(self):
        extra = self.a / "docs/x.md"
        extra.write_text("Attached file.\n", encoding="utf-8")
        trailers = ["Co-Authored-By: Fixture <typed@example.invalid>", "Signed-off-by: Fixture <typed@example.invalid>"]
        code, output, err = self.call_in(
            self.a, *self.add_flags("--with", "docs/x.md", "--message", "Explicit message",
                                    "--trailer", trailers[0], "--trailer", trailers[1]))
        self.assertEqual((code, output.strip(), err), (0, f"25 {self.remote_head()}", ""))
        self.assertEqual(self.git(self.remote, "rev-list", f"{self.base}..main").splitlines(), [self.remote_head()])
        changed = self.git(self.remote, "diff-tree", "--no-commit-id", "--name-only", "-r", "main").splitlines()
        self.assertEqual(set(changed), {str(add.RUN_STATE), str(add.CURRENT), "docs/x.md"})
        self.assertEqual(self.git(self.remote, "show", "main:docs/x.md"), extra.read_text())
        message = self.git(self.remote, "show", "-s", "--format=%B", "main").strip()
        self.assertEqual(message, "RUN_STATE 25: Explicit message\n\n" + "\n".join(trailers))

    def commit_entries(self, *entries):
        """Land (mode, path, content) entries on main without a checkout of them."""
        for mode, path, content in entries:
            blob = self.git(self.a, "hash-object", "-w", "--stdin", input=content).strip()
            self.git(self.a, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}")
        self.git(self.a, "commit", "-m", "Synthetic extra files")
        self.git(self.a, "push", "origin", "HEAD:refs/heads/main")
        self.base = self.remote_head()

    def attach(self, *names, data=b"attached\n"):
        for name in names:
            path = self.b / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def land_both_ways(self, *names, probe=lambda path: None):
        """Land one request from one base with each checkout; return both outcomes.

        An outcome is the commit id, or the refusal with its temporary paths removed.
        Each also reports which files were on disk when the tool built the commit.
        """
        commit, results = add._commit, []
        for subset in (add._checkout_subset, lambda *_: None):
            self.git(self.remote, "update-ref", "refs/heads/main", self.base)
            on_disk = []

            def observe(path, *args):
                on_disk.append({str(p.relative_to(path)) for p in path.rglob("*")
                                if not p.is_dir() and p.name != ".git"})
                probe(path)
                return commit(path, *args)

            dates = {"GIT_AUTHOR_DATE": "1700000000 +0000", "GIT_COMMITTER_DATE": "1700000000 +0000"}
            with mock.patch.dict(os.environ, dates), mock.patch.object(add, "_commit", observe), \
                    mock.patch.object(add, "_checkout_subset", subset):
                try:
                    outcome = add.add_git(self.b, request(**{"with": list(names)}))
                    self.assertEqual(outcome[1], self.remote_head())
                except (ValueError, OSError, add.GitFailure) as error:
                    self.assertEqual(self.remote_head(), self.base)
                    outcome = type(error), re.sub(r"joulewise-run-state-\w+|; spooled at .*", "", str(error))
            for queued in self.spool.glob("*.json"):
                queued.unlink()
            self.assertEqual(self.git(self.b, "worktree", "list", "--porcelain").count("worktree "), 1)
            self.assertEqual(self.git(self.b, "for-each-ref", "refs/joulewise/"), "")
            results.append((outcome, on_disk[-1] if on_disk else None))
        (partial, partial_disk), (full, full_disk) = results
        self.assertEqual(partial, full)
        return partial, partial_disk, full_disk

    def test_partial_checkout_makes_the_identical_commit_and_keeps_unrelated_files(self):
        self.commit_entries(("100644", "unrelated/a.txt", "a"), ("100755", "unrelated/run.sh", "b"),
                            ("120000", "unrelated/link", "a.txt"), ("100755", "docs/old.md", "old"),
                            ("100644", ".gitattributes", "*.txt text\n"), ("100644", "docs/.gitignore", "*.log\n"))
        self.attach("docs/old.md", "fresh/deep/new.md")
        self.attach("docs/crlf.txt", data=b"one\r\ntwo\r\n")
        extra = {"docs/old.md", "fresh/deep/new.md", "docs/crlf.txt"}
        (_, head), partial, full = self.land_both_ways(*sorted(extra))
        state = {str(add.RUN_STATE), str(add.CURRENT)}
        self.assertEqual(partial, state | {"docs/old.md", ".gitattributes", "docs/.gitignore"})
        self.assertLess({"unrelated/a.txt", "unrelated/run.sh", "unrelated/link"}, full)
        changed = self.git(self.remote, "diff-tree", "-r", "--no-commit-id", "--name-only", head).splitlines()
        self.assertEqual(set(changed), state | extra)
        self.assertEqual(self.git(self.remote, "show", f"{head}:docs/crlf.txt"), "one\ntwo\n")
        self.assertEqual(self.git(self.remote, "ls-tree", head, "unrelated/"),
                         self.git(self.remote, "ls-tree", self.base, "unrelated/"))

    def test_partial_checkout_still_refuses_ignored_files(self):
        self.commit_entries(("100644", ".gitignore", "*.tmp\n"), ("100644", "docs/.gitignore", "*.log\n"),
                            ("100644", "unrelated/a.txt", "a"))
        for name in ("docs/deep/x.tmp", "docs/deep/x.log"):
            with self.subTest(name=name):
                self.attach(name)
                (kind, message), partial, _ = self.land_both_ways(name)
                self.assertIs(kind, add.GitFailure)
                self.assertIn("ignored", message)
                self.assertNotIn("unrelated/a.txt", partial)

    def test_unusual_base_paths_use_the_full_checkout_and_keep_their_refusals(self):
        self.commit_entries(("120000", "link.md", "RUN_STATE.md"), ("120000", "linkdir", "docs"),
                            ("100644", "folder/a.md", "a"), ("100644", "file", "a"),
                            ("100644", "Mixed/a.md", "a"), ("100644", "docs/Case.md", "a"))
        for name, kind in (("link.md", ValueError), ("linkdir/new.md", ValueError),
                           ("folder", ValueError), ("file/new.md", add.GitFailure),
                           ("mixed/new.md", None), ("docs/case.md", None), ("docs/\u00e9.md", None)):
            with self.subTest(name=name):
                self.assertIsNone(add._checkout_subset(self.a, self.base, [Path(name)]))
                self.attach(name)
                outcome, _, _ = self.land_both_ways(name)
                if kind is not None:
                    self.assertIs(outcome[0], kind)
                target = self.b / name
                target.unlink()
                if name in ("linkdir/new.md", "file/new.md", "mixed/new.md"):
                    target.parent.rmdir()

    def test_unusual_ignore_and_attribute_files_use_the_full_checkout(self):
        self.commit_entries(("120000", "docs/.gitignore", "patterns"),
                            ("100644", "other/.GitAttributes", "file text"))
        for name in ("docs/a", "other/file", "bad\rname"):
            with self.subTest(name=name):
                self.assertIsNone(add._checkout_subset(self.a, self.base, [Path(name)]))
        self.assertIsNotNone(add._checkout_subset(self.a, self.base, [Path("unrelated")]))
        self.commit_entries(("100644", "name\rwith-return", "a"))
        self.assertIsNone(add._checkout_subset(self.a, self.base, [Path("unrelated")]))

    def test_partial_clone_and_branch_metadata_do_not_require_unrelated_files(self):
        # Exercise selection only. No object is absent and no download is requested.
        for key, value in (("remote.origin.promisor", "true"),
                           ("remote.origin.partialclonefilter", "blob:none"),
                           ("branch.topic.t3-merge-base", self.base),
                           ("branch.topic.t3-merge-base-ref", "refs/heads/main"),
                           ("branch.topic.gh-merge-base", "main")):
            self.git(self.b, "config", key, value)
        self.assertEqual(set(self.subset()), {str(add.RUN_STATE), str(add.CURRENT)})

    def test_symlinked_state_uses_the_full_checkout_and_is_refused(self):
        self.commit_entries(("120000", str(add.CURRENT), "../x.json"))
        (kind, message), _, _ = self.land_both_ways()
        self.assertIs(kind, add.InvalidBaseState)
        self.assertIn("regular checkout paths", message)

    def test_missing_current_is_still_created_beside_its_siblings(self):
        self.git(self.a, "rm", "--cached", str(add.CURRENT))
        self.commit_entries(("100644", "docs/process/other.md", "a"))
        (number, head), _, _ = self.land_both_ways()
        self.assertEqual(number, 25)
        self.assertIn('"item": 25', self.git(self.remote, "show", f"{head}:{add.CURRENT}"))

    def subset(self):
        return add._checkout_subset(self.b, self.base, [add.RUN_STATE, add.CURRENT])

    def machine_config(self, *settings):
        """Use a synthetic user-level Git configuration."""
        path = self.directory / "machine.gitconfig"
        path.unlink(missing_ok=True)
        path.touch()
        for key, value in settings:
            self.git(self.b, "config", "--file", str(path), "--add", key, value)
        return mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(path)})

    def test_fixture_ignores_the_developers_git_configuration(self):
        fields = self.git(self.b, "config", "--list", "--name-only", "--show-scope", "-z").split("\0")
        self.assertEqual(set(fields[:-1:2]), {"local"})

    def test_ordinary_clone_with_keychain_helper_lands_from_a_partial_checkout(self):
        self.commit_entries(("100644", "unrelated/a.txt", "a"))
        self.git(self.b, "config", "branch.topic/x.remote", "origin")
        self.git(self.b, "config", "user.name", "Synthetic")
        with self.machine_config(("credential.helper", "osxkeychain"),
                                 ("credential.https://example.invalid.helper", ""),
                                 ("credential.https://example.invalid.helper",
                                  "!/opt/example/bin/gh auth git-credential"),
                                 ("http.sslCAInfo", "/opt/example/ca.pem"),
                                 ("user.email", "typed@example.invalid"), ("init.defaultBranch", "main"),
                                 ("pull.rebase", "false"), ("color.ui", "never")):
            (number, _), partial, full = self.land_both_ways()
        self.assertEqual(number, 25)
        self.assertEqual(partial, {str(add.RUN_STATE), str(add.CURRENT)})
        self.assertIn("unrelated/a.txt", full)

    def test_settings_that_may_use_the_checkout_keep_the_full_one(self):
        self.assertIsNotNone(self.subset())
        anywhere = ("core.hooksPath", "core.sparseCheckout", "core.excludesFile", "core.attributesFile",
                    "core.fsmonitor", "core.sshCommand", "core.askPass", "core.gitProxy", "filter.x.clean",
                    "hook.x.command", "gpg.program", "gpg.ssh.program", "commit.gpgSign", "push.gpgSign",
                    "user.signingKey", "includeIf.onbranch:x.path", "protocol.ext.allow",
                    "remote.origin.receivepack", "remote.x.vcs", "gc.recentObjectsHook",
                    "credential.helper", "http.sslCert")
        # An unfamiliar key in the repository is assumed to need the checkout.
        repository = ("credential.username", "http.proxy", "unknown.setting")
        for key in anywhere + repository:
            with self.subTest(key=key, scope="local"):
                self.git(self.b, "config", key, "false")
                self.assertIsNone(self.subset())
                self.git(self.b, "config", "--unset", key)
            with self.subTest(key=key, scope="command"), mock.patch.dict(os.environ, {
                    "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": key, "GIT_CONFIG_VALUE_0": "false"}):
                self.assertIsNone(self.subset())
            with self.subTest(key=key, scope="global"), self.machine_config((key, "false")):
                (self.assertIsNotNone if key == "credential.username" else self.assertIsNone)(self.subset())
        for name in ("GIT_SSH_COMMAND", "GIT_ASKPASS", "SSH_ASKPASS", "GIT_INDEX_FILE", "GIT_DIR",
                     "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_UNCLASSIFIED",
                     "HOME", "XDG_CONFIG_HOME", "GH_CONFIG_DIR"):
            with self.subTest(variable=name), mock.patch.dict(os.environ, {name: "synthetic"}):
                self.assertIsNone(self.subset())
        with mock.patch.dict(os.environ, {"PATH": os.environ["PATH"] + os.pathsep + "tools"}):
            self.assertIsNone(self.subset())
        self.assertIsNotNone(self.subset())

    def test_uncertain_hook_directory_keeps_the_full_checkout(self):
        # A linked worktree can use hooks outside its own root. _git replaces
        # undecodable bytes and translates carriage returns to newlines.
        for name in ("missing", "git\ufffddir", "git\ndir"):
            parent = self.directory / name
            if name != "missing":
                parent.mkdir()  # Even a coincidental match is ambiguous.
            with self.subTest(name=name), mock.patch.object(add, "_git", return_value=f"{parent}/hooks\n"):
                self.assertTrue(add._checkout_may_be_used(self.b))
        hooks = self.directory / "hooks"
        with mock.patch.object(add, "_git", return_value=f"{hooks}\n"):
            self.assertFalse(add._checkout_may_be_used(self.b))
            hooks.mkdir()
            self.assertFalse(add._checkout_may_be_used(self.b))
            with mock.patch.object(Path, "iterdir", side_effect=PermissionError):
                self.assertTrue(add._checkout_may_be_used(self.b))

    def test_machine_wide_helpers_and_files_must_be_known_or_absolute(self):
        gh = "!/opt/example/bin/gh auth git-credential"
        cases = [(key, value, value in ("", "osxkeychain", gh))
                 for key in ("credential.helper", "credential.https://example.invalid.helper")
                 for value in ("", "osxkeychain", gh, "synthetic", "osxkeychain --x", "tools/helper", "!./tools/helper",
                               "!gh auth git-credential", "!tools/gh auth git-credential",
                               gh + "; ./tools/x", "/opt/example/helper", "store --file=tools/x")]
        cases += [(f"http.{name}", value, value.startswith("/"))
                  for name in ("sslCert", "sslKey", "sslCAInfo", "sslCAPath", "cookieFile", "pinnedPubkey",
                               "proxySSLCert", "proxySSLKey", "proxySSLCAInfo", "https://example.invalid.sslCert")
                  for value in ("/opt/example/file", "tools/file")]
        for key, value, allowed in cases:
            with self.subTest(key=key, value=value), self.machine_config((key, value)):
                (self.assertIsNotNone if allowed else self.assertIsNone)(self.subset())

    def test_undecodable_config_names_keep_the_full_checkout(self):
        # The value is absolute, so only the ambiguous subsection name rules out the fast path.
        path = self.directory / "machine.gitconfig"
        path.write_bytes(b'[http "https://example.invalid/\xff"]\n\tsslCAInfo = /opt/example/ca.pem\n')
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(path)}):
            self.assertIsNone(self.subset())

    def test_config_queries_use_same_byte_locale_as_checkout(self):
        with (
            mock.patch.dict(os.environ, {"LC_ALL": "en_US.UTF-8"}),
            mock.patch.object(add.subprocess, "run", wraps=subprocess.run) as run,
        ):
            self.assertIsNotNone(self.subset())
        queries = [call for call in run.call_args_list if "config" in call.args[0]]
        self.assertTrue(queries)
        for call in queries:
            self.assertEqual(call.kwargs.get("env", {}).get("LC_ALL"), "C")

    def test_unexpected_config_status_keeps_the_full_checkout(self):
        query = add._config_names
        for option, expected in (("--list", 0), ("--get-regexp", 1)):
            for status in (0, 1, 2, 128, 129, -9):
                def answer(repo, *args):
                    result = query(repo, *args)
                    if args[0] == option:
                        result.returncode = status
                    return result

                with self.subTest(option=option, status=status), mock.patch.object(add, "_config_names", answer):
                    (self.assertIsNotNone if status == expected else self.assertIsNone)(self.subset())

    def test_project_commands_can_use_tracked_support_files(self):
        """Each command reads tools/data.txt, as it could from the original checkout."""
        self.commit_entries(
            ("100644", "tools/data.txt", "tracked-data\n"), ("100644", ".gitattributes", "docs/*.up filter=up\n"),
            ("100755", "tools/prepare-commit-msg", "#!/bin/sh\n{ echo; cat tools/data.txt; } >>\"$1\"\n"),
            ("100755", "tools/clean", "#!/bin/sh\ncat\ncat tools/data.txt\n"),
            ("100755", "tools/credential", "#!/bin/sh\necho username=$(cat tools/data.txt)\n"
                                           "echo password=synthetic\n"),
            ("100755", "tools/sign", "#!/bin/sh\ncat >/dev/null\necho '[GNUPG:] SIG_CREATED ' >&2\n"
                                     "echo -----BEGIN PGP SIGNATURE-----\ncat tools/data.txt\n"
                                     "echo -----END PGP SIGNATURE-----\n"))
        self.attach("docs/note.up")

        def lands_with(settings, probe=lambda path: None):
            for key, value in settings.items():
                self.git(self.b, "config", key, value)
            (_, head), first, second = self.land_both_ways("docs/note.up", probe=probe)
            self.assertEqual(first, second)
            self.assertIn("tools/data.txt", first)
            for key in settings:
                self.git(self.b, "config", "--unset", key)
            return head

        with self.subTest(command="signing"):
            head = lands_with({"commit.gpgSign": "true", "gpg.program": "./tools/sign"})
            self.assertIn("tracked-data", self.git(self.remote, "cat-file", "commit", head))
        with self.subTest(command="filter"):
            head = lands_with({"filter.up.clean": "./tools/clean"})
            self.assertEqual(self.git(self.remote, "show", f"{head}:docs/note.up"), "attached\ntracked-data\n")
        with self.subTest(command="credential helper"):
            replies = []

            def ask(path):
                replies.append(self.git(path, "credential", "fill",
                                        input="protocol=https\nhost=example.invalid\n\n"))

            lands_with({"credential.helper": "!./tools/credential"}, ask)
            with self.machine_config(("credential.helper", "!./tools/credential")):
                lands_with({}, ask)
            self.assertEqual(len(replies), 4)
            for reply in replies:
                self.assertIn("username=tracked-data", reply)
        with self.subTest(command="tracked hook"):
            head = lands_with({"core.hooksPath": "tools"})
            self.assertIn("tracked-data", self.git(self.remote, "show", "-s", "--format=%B", head))
        with self.subTest(command="installed hook"):
            hook = self.b / ".git/hooks/prepare-commit-msg"
            hook.parent.mkdir(exist_ok=True)
            hook.write_text("#!/bin/sh\nexec ./tools/prepare-commit-msg \"$@\"\n", encoding="utf-8")
            hook.chmod(0o700)
            head = lands_with({})
            self.assertIn("tracked-data", self.git(self.remote, "show", "-s", "--format=%B", head))

    def test_failed_partial_checkout_spools_the_request_and_cleans_up(self):
        git = add._git
        for step in ("ls-tree", "read-tree", "checkout-index"):
            with self.subTest(step=step):
                def fail(repo, *args):
                    if args[0] == step:
                        raise subprocess.CalledProcessError(128, ["git", *args], stderr="synthetic disk error")
                    return git(repo, *args)

                with mock.patch.object(add, "_git", side_effect=fail), \
                        self.assertRaisesRegex(add.GitFailure, "synthetic disk error; spooled at"):
                    add.add_git(self.a, request())
                self.assertEqual(self.remote_head(), self.base)
                self.assertEqual(self.git(self.a, "worktree", "list", "--porcelain").count("worktree "), 1)
                self.assertEqual(self.git(self.a, "for-each-ref", "refs/joulewise/"), "")
                queued, = self.spool.glob("*.json")
                queued.unlink()

    def test_a11_legacy_remote_refuses_add(self):
        self.write_state(LEGACY)
        self.git(self.a, "push", "origin", "HEAD:refs/heads/main")
        head = self.remote_head()
        self.assertNotEqual(head, self.base)
        for flags in (self.add_flags(), ("flush-spool",)):
            with self.subTest(command=flags[0]):
                code, output, error = self.call_in(self.b, *flags)
                self.assertEqual((code, output), (2, ""))
                self.assertIn("run init first", error)
        self.assertEqual(self.remote_head(), head)
        self.assertEqual(list(self.spool.glob("*.json")), [])

    def test_gemini_4_2_1_pending_item_cannot_be_overtaken(self):
        first = request(heading="First (spooled)")
        second = request(heading="Second (direct)")
        self.enqueue_offline(first)
        queued, = self.spool.glob("*.json")
        with self.assertRaisesRegex(add.GitFailure, "flush-spool"):
            add.add_git(self.a, second)
        self.assertEqual(self.remote_head(), self.base)
        self.assertEqual(list(self.spool.glob("*.json")), [queued])

        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output.strip(), errors), (0, f"25 {self.remote_head()}", ""))
        self.assertEqual(add.add_git(self.a, second)[0], 26)
        self.assertEqual(self.git(self.remote, "log", "--format=%s", "-2", "main").splitlines(),
                         ["RUN_STATE 26: Second (direct)", "RUN_STATE 25: First (spooled)"])

    def test_gemini_4_2_2_spooled_with_file_replays_original_bytes(self):
        note = self.a / "docs/note.txt"
        original = b"v1-at-spool-time\n\x00\xff"
        note.write_bytes(original)
        note.chmod(0o755)
        self.enqueue_offline(request(**{"with": ["docs/note.txt"]}))
        later = b"v2-mutated-after-spool\n"
        note.write_bytes(later)
        note.chmod(0o644)

        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output.strip(), errors), (0, f"25 {self.remote_head()}", ""))
        blob = subprocess.run(["git", "-C", str(self.remote), "show", "main:docs/note.txt"],
                              check=True, capture_output=True).stdout
        self.assertEqual(blob, original)
        self.assertTrue(self.git(self.remote, "ls-tree", "main", "docs/note.txt").startswith("100755 "))
        self.assertEqual(note.read_bytes(), later)

    def test_gemini_4_2_3_stale_set_is_quarantined_and_later_items_land_in_order(self):
        self.enqueue_offline(request(sets=[change(23, "CLOSED")]))
        queued, = self.spool.glob("*.json")
        stale = queued.rename(self.spool / "00.json")
        # A second writer closes the target while this writer is offline.
        with mock.patch.dict(os.environ, {"JW_RUN_STATE_SPOOL": str(self.directory / "writer-b-spool")}):
            self.assertEqual(add.add_git(self.b, request(sets=[change(23, "CLOSED")]))[0], 25)
        # Model the backlog that can already exist when upgrading the writer.
        for name, heading in (("01.json", "First valid"), ("02.json", "Second valid")):
            (self.spool / name).write_text(
                json.dumps(request(heading=heading)), encoding="utf-8")
        stale_bytes = stale.read_bytes()

        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual(code, 2)
        self.assertEqual([line.split()[0] for line in output.splitlines()], ["26", "27"])
        self.assertIn("ILLEGAL_TRANSITION", errors)
        self.assertEqual(list(self.spool.glob("*.json")), [])
        failed = self.spool / "failed" / stale.name
        self.assertEqual(failed.read_bytes(), stale_bytes)
        self.assertIn("ILLEGAL_TRANSITION", failed.with_suffix(".reason").read_text(encoding="utf-8"))
        self.assertEqual(self.git(self.remote, "log", "--format=%s", "-2", "main").splitlines(),
                         ["RUN_STATE 27: Second valid", "RUN_STATE 26: First valid"])

    def test_audit_round_1_retries_validation_against_the_advanced_remote(self):
        arm = [change(23, "ARMED")]
        self.enqueue_offline(request(heading="A queued arm", sets=arm))
        queued, = self.spool.glob("*.json")
        original = queued.read_bytes()
        writer_b = {"JW_RUN_STATE_SPOOL": str(self.directory / "writer-b-spool")}
        with mock.patch.dict(os.environ, writer_b):
            _, armed_head = add.add_git(self.b, request(heading="B arms", sets=arm))

        worktree = add._worktree
        checked_out = []

        @contextmanager
        def reissue_after_a_checks_out(repo, base, wanted):
            with worktree(repo, base, wanted) as path:
                if repo == self.a:
                    checked_out.append(base)
                    if base == armed_head:
                        with mock.patch.dict(os.environ, writer_b):
                            number, _ = add.add_git(self.b, request(
                                heading="B reissues", sets=[change(23, "ISSUED")]))
                        self.assertEqual(number, 26)
                        self.assertEqual(queued.read_bytes(), original)
                yield path

        with mock.patch.object(add, "_worktree", reissue_after_a_checks_out):
            code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output.strip(), errors), (0, f"27 {self.remote_head()}", ""))
        self.assertEqual(len(checked_out), 2)
        self.assertEqual(checked_out[0], armed_head)
        self.assertNotEqual(checked_out[1], armed_head)
        self.assertFalse(queued.exists())
        self.assertFalse((self.spool / "failed").exists())
        parsed = items.parse(self.git(self.remote, "show", f"main:{add.RUN_STATE}"))
        self.assertEqual(items.replay(parsed)[23], "ARMED")
        self.assertEqual(add.add_git(self.a, request(heading="A later request"))[0], 28)
        self.assertEqual(self.git(self.remote, "log", "--format=%s", "-2", "main").splitlines(),
                         ["RUN_STATE 28: A later request", "RUN_STATE 27: A queued arm"])

    def test_audit_round_1_invalid_remote_pointer_preserves_the_pending_queue(self):
        self.enqueue_offline(request(heading="First valid request"))
        queued, = self.spool.glob("*.json")
        first = queued.rename(self.spool / "01.json")
        second = self.spool / "02.json"
        second.write_text(json.dumps(request(heading="Second valid request")), encoding="utf-8")
        pending = {path: path.read_bytes() for path in (first, second)}

        # Simulate the older writer, which accepted arbitrary pointer owner text.
        with mock.patch.dict(os.environ, {"JW_RUN_STATE_SPOOL": str(self.directory / "writer-b-spool")}), \
                mock.patch.object(gen_current, "_owner_error", return_value=None):
            _, invalid_head = add.add_git(self.b, request(
                heading="B uses an invalid owner",
                pointer="owner: Lead\nwait: none\nnext_observable: synthetic"))

        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output), (2, ""))
        self.assertIn("INVALID_OWNER", errors)
        self.assertIn("pending spool retained", errors)
        self.assertEqual(self.remote_head(), invalid_head)
        self.assertEqual({path: path.read_bytes() for path in self.spool.glob("*.json")}, pending)
        self.assertFalse((self.spool / "failed").exists())

        self.git(self.b, "fetch", "origin", "main")
        self.git(self.b, "switch", "--detach", invalid_head)
        source, current = self.b / add.RUN_STATE, self.b / add.CURRENT
        source.write_bytes(source.read_bytes().replace(b"owner: Lead\n", b"owner: lead\n"))
        gen_current.generate(source, current)
        self.git(self.b, "add", str(add.RUN_STATE), str(add.CURRENT))
        self.git(self.b, "commit", "-m", "Repair synthetic remote pointer")
        self.git(self.b, "push", "origin", "HEAD:refs/heads/main")

        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual([line.split()[0] for line in output.splitlines()], ["26", "27"])
        self.assertEqual(list(self.spool.glob("*.json")), [])
        self.assertEqual(self.git(self.remote, "log", "--format=%s", "-2", "main").splitlines(),
                         ["RUN_STATE 27: Second valid request", "RUN_STATE 26: First valid request"])

    def test_audit_round_1_failed_remote_recheck_leaves_request_pending(self):
        self.enqueue_offline(request(sets=[change(24, "ARMED")]))
        queued, = self.spool.glob("*.json")
        original = queued.read_bytes()
        offline = subprocess.CalledProcessError(128, ["git", "ls-remote"], stderr="synthetic recheck failure")
        with mock.patch.object(add, "_remote_head", side_effect=offline):
            code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output), (3, ""))
        self.assertIn("synthetic recheck failure", errors)
        self.assertEqual(queued.read_bytes(), original)
        self.assertFalse((self.spool / "failed").exists())
        self.assertEqual(self.remote_head(), self.base)

    def test_audit_round_2_refetches_before_quarantining_after_a_stale_reply(self):
        arm = [change(23, "ARMED")]
        self.enqueue_offline(request(heading="A queued arm", sets=arm))
        queued, = self.spool.glob("*.json")
        original = queued.read_bytes()
        writer_b = {"JW_RUN_STATE_SPOOL": str(self.directory / "writer-b-spool")}
        with mock.patch.dict(os.environ, writer_b):
            _, armed_head = add.add_git(self.b, request(heading="B arms", sets=arm))

        git = add._git
        advertised = []

        def reissue_before_delivering_head_reply(repo, *args):
            reply = git(repo, *args)
            if repo == self.a and args[0] == "ls-remote" and not advertised:
                advertised.append(reply.split()[0])
                self.assertEqual(advertised, [armed_head])
                with mock.patch.dict(os.environ, writer_b):
                    number, _ = add.add_git(self.b, request(
                        heading="B reissues", sets=[change(23, "ISSUED")]))
                self.assertEqual(number, 26)
                self.assertEqual(queued.read_bytes(), original)
            return reply

        with mock.patch.object(add, "_git", side_effect=reissue_before_delivering_head_reply):
            code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual(advertised, [armed_head])
        self.assertEqual((code, output.strip(), errors), (0, f"27 {self.remote_head()}", ""))
        self.assertFalse(queued.exists())
        self.assertFalse((self.spool / "failed").exists())
        self.assertEqual(add.add_git(self.a, request(heading="A later request"))[0], 28)

    def test_audit_round_2_spool_isolated_by_origin_across_forks(self):
        fork = self.directory / "fork.git"
        clone_git_fixture(self.remote, fork, "--bare")
        self.git(self.b, "remote", "set-url", "origin", str(fork))
        _, fork_head = add.add_git(self.b, request(heading="Close on fork", sets=[change(23, "CLOSED")]))
        refuse = self.remote / "hooks/pre-receive"
        refuse.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        refuse.chmod(0o700)
        with self.assertRaisesRegex(add.GitFailure, "spooled at"):
            add.add_git(self.a, request(heading="Arm on original", sets=[change(23, "ARMED")]))
        refuse.unlink()
        queued, = self.spool.glob("*.json")
        original = queued.read_bytes()

        self.assertEqual(self.call_in(self.b, "flush-spool"), (0, "", ""))
        self.assertEqual(self.git(fork, "rev-parse", "main").strip(), fork_head)
        self.assertEqual(add.add_git(self.b, request(heading="More fork work"))[0], 26)

        self.git(self.a, "remote", "set-url", "origin", str(fork))
        self.assertEqual(self.call_in(self.a, "flush-spool"), (0, "", ""))
        self.git(self.a, "remote", "set-url", "origin", str(self.remote))

        self.assertEqual(queued.read_bytes(), original)
        self.assertEqual(self.remote_head(), self.base)
        self.assertFalse((self.spool / "failed").exists())
        other_clone = self.directory / "other-clone"
        clone_git_fixture(self.remote, other_clone)
        code, output, errors = self.call_in(other_clone, "flush-spool")
        self.assertEqual((code, output.strip(), errors), (0, f"25 {self.remote_head()}", ""))
        self.assertFalse(queued.exists())
        self.assertEqual(self.call_in(self.a, "flush-spool"), (0, "", ""))
        self.assertEqual(self.git(self.remote, "show", "-s", "--format=%s", "main").strip(),
                         "RUN_STATE 25: Arm on original")

    def test_audit_round_3_upgrade_preserves_legacy_spool_order(self):
        legacy = self.spool.parent
        legacy.mkdir(parents=True)
        first = legacy / "90-first.json"
        first.write_text(json.dumps(request(heading="A first")) + "\n", encoding="utf-8")
        original = first.read_bytes()

        home_b = self.directory / "home-b"
        home_b.mkdir()
        with mock.patch.dict(os.environ, {"HOME": str(home_b)}):
            number, head_b = add.add_git(self.b, request(heading="B independent"))
        self.assertEqual(number, 25)

        code, output, errors = self.call_in(self.a, *self.add_flags("--heading", "A later"))
        self.assertEqual((code, output), (3, ""))
        self.assertIn("pending legacy requests", errors)
        self.assertIn("flush-spool", errors)
        self.assertEqual(self.remote_head(), head_b)
        self.assertEqual(first.read_bytes(), original)

        # An existing keyed queue must follow every legacy entry, even when
        # its filename would sort first by itself.
        self.spool.mkdir(exist_ok=True)
        keyed = self.spool / "00-keyed.json"
        keyed.write_text(json.dumps(request(heading="A keyed")) + "\n", encoding="utf-8")
        second = legacy / "99-second.json"
        second.write_text(json.dumps(request(heading="A second")) + "\n", encoding="utf-8")
        with self.origin_offline():
            code, output, _ = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output), (3, ""))
        self.assertEqual(first.read_bytes(), original)
        self.assertTrue(second.is_file())
        self.assertTrue(keyed.is_file())

        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual([line.split()[0] for line in output.splitlines()], ["26", "27", "28"])
        self.assertEqual(list(legacy.glob("*.json")), [])
        self.assertEqual(list(self.spool.glob("*.json")), [])
        self.assertEqual(add.add_git(self.a, request(heading="A later"))[0], 29)
        self.assertEqual(self.git(self.remote, "log", "--reverse", "--format=%s",
                                  f"{self.base}..main").splitlines(),
                         ["RUN_STATE 25: B independent", "RUN_STATE 26: A first",
                          "RUN_STATE 27: A second", "RUN_STATE 28: A keyed", "RUN_STATE 29: A later"])

    def test_audit_round_4_moved_checkout_preserves_spool_order(self):
        self.enqueue_offline(request(heading="A first"))
        queued, = self.spool.glob("*.json")
        home_b = self.directory / "home-b"
        home_b.mkdir()
        with mock.patch.dict(os.environ, {"HOME": str(home_b)}):
            self.assertEqual(add.add_git(self.b, request(heading="B independent"))[0], 25)

        origin = self.git(self.a, "remote", "get-url", "origin")
        moved = self.a.rename(self.directory / "remounted-a")
        self.assertEqual(self.git(moved, "remote", "get-url", "origin"), origin)
        code, output, errors = self.call_in(moved, "flush-spool")
        self.assertEqual((code, output.strip(), errors), (0, f"26 {self.remote_head()}", ""))
        self.assertFalse(queued.exists())
        self.assertEqual(add.add_git(moved, request(heading="A second"))[0], 27)
        moved.rename(self.a)
        self.assertEqual(self.call_in(self.a, "flush-spool"), (0, "", ""))
        self.assertEqual(self.git(self.remote, "log", "--reverse", "--format=%s",
                                  f"{self.base}..main").splitlines(),
                         ["RUN_STATE 25: B independent", "RUN_STATE 26: A first",
                          "RUN_STATE 27: A second"])

    def test_audit_round_4_named_remote_without_origin(self):
        self.git(self.a, "remote", "rename", "origin", "upstream")
        self.assertEqual(self.git(self.a, "remote").strip(), "upstream")
        number, head = add.add_git(self.a, request(heading="Named remote"), remote="upstream")
        self.assertEqual((number, head), (25, self.remote_head()))

        self.enqueue_offline(request(heading="Named remote queued"), remote="upstream")
        queued, = self.spool.glob("*.json")
        with self.assertRaisesRegex(add.GitFailure, "flush-spool --remote=upstream"):
            add.add_git(self.a, request(), remote="upstream")
        code, output, errors = self.call_in(self.a, "flush-spool", "--remote", "upstream")
        self.assertEqual((code, output.strip(), errors), (0, f"26 {self.remote_head()}", ""))
        self.assertFalse(queued.exists())
        self.assertEqual(self.git(self.remote, "show", "-s", "--format=%s", "main").strip(),
                         "RUN_STATE 26: Named remote queued")

    def test_remote_url_normalization_matches_aliases_and_distinguishes_forks(self):
        aliases = (
            ("HTTPS://GIT.example.invalid/Team/Repo.git/", "https://git.example.invalid/Team/Repo"),
            ("SSH://Git@GIT.example.invalid/Team/Repo.git/", "ssh://Git@git.example.invalid/Team/Repo"),
            ("Git@GIT.example.invalid:Team/Repo.git/", "Git@git.example.invalid:Team/Repo"),
            (self.remote.as_uri() + "/", str(self.remote)),
        )
        for left, right in aliases:
            with self.subTest(url=left):
                self.git(self.a, "remote", "set-url", "origin", left)
                self.git(self.b, "remote", "set-url", "origin", right)
                self.assertEqual(add._spool_dir(self.a), add._spool_dir(self.b))
        self.git(self.b, "remote", "set-url", "--push", "origin", str(self.directory / "fork.git"))
        self.assertNotEqual(add._spool_dir(self.a), add._spool_dir(self.b))

    def test_audit_round_5_credential_rotation_preserves_spool_order(self):
        endpoint = "git.example.invalid/Team/Repo.git"
        self.git(self.a, "remote", "set-url", "--push", "origin", f"https://fixture:old@{endpoint}")
        push = add._push

        # Keep Git operations on the local bare repo while exercising actual
        # push-URL lookup and the spool paths selected before and after rotation.
        with mock.patch.object(add, "_push",
                               side_effect=lambda repo, remote, ref, base: push(repo, str(self.remote), ref, base)):
            self.enqueue_offline(request(heading="A first"))
            queued, = self.spool.parent.rglob("*.json")
            home_b = self.directory / "home-b"
            home_b.mkdir()
            with mock.patch.dict(os.environ, {"HOME": str(home_b)}):
                self.assertEqual(add.add_git(self.b, request(heading="B independent"))[0], 25)

            self.git(self.a, "remote", "set-url", "--push", "origin", f"https://fixture:new@{endpoint}")
            code, output, errors = self.call_in(self.a, "flush-spool")
            self.assertEqual((code, output.strip(), errors), (0, f"26 {self.remote_head()}", ""))
            self.assertFalse(queued.exists())
            self.assertEqual(add.add_git(self.a, request(heading="A second"))[0], 27)

        for userinfo in ("fixture-token@", ""):
            with self.subTest(userinfo=userinfo):
                self.git(self.a, "remote", "set-url", "--push", "origin", f"https://{userinfo}{endpoint}")
                self.assertEqual(add._spool_dir(self.a), queued.parent)
        self.assertEqual(self.git(self.remote, "log", "--reverse", "--format=%s",
                                  f"{self.base}..main").splitlines(),
                         ["RUN_STATE 25: B independent", "RUN_STATE 26: A first",
                          "RUN_STATE 27: A second"])

    def test_audit_round_5_legacy_request_refuses_the_wrong_remote(self):
        fork = self.directory / "fork.git"
        clone_git_fixture(self.remote, fork, "--bare")
        self.git(self.a, "remote", "add", "fork", str(fork))
        legacy = self.spool.parent
        legacy.mkdir(parents=True)
        queued = legacy / "01-origin.json"
        queued.write_text(json.dumps(request(heading="A first for origin")) + "\n", encoding="utf-8")
        original = queued.read_bytes()

        home_b = self.directory / "home-b"
        home_b.mkdir()
        with mock.patch.dict(os.environ, {"HOME": str(home_b)}):
            _, head_b = add.add_git(self.b, request(heading="B independent"))
        with self.assertRaisesRegex(add.GitFailure, "pending legacy requests") as refusal:
            add.add_git(self.a, request(heading="A fork work"), remote="fork")

        code, output, errors = self.call_in(self.a, "flush-spool", "--remote=fork")
        self.assertEqual((code, output), (3, ""))
        self.assertIn("requires remote 'origin'", errors)
        self.assertIn("selected remote is 'fork'", errors)
        self.assertNotIn("flush-spool --remote=fork", str(refusal.exception))
        self.assertEqual(queued.read_bytes(), original)
        self.assertEqual(self.remote_head(), head_b)
        self.assertEqual(self.git(fork, "rev-parse", "main").strip(), self.base)
        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output.strip(), errors), (0, f"26 {self.remote_head()}", ""))
        self.assertFalse(queued.exists())

        queued = legacy / "02-fork.json"
        queued.write_text(json.dumps(request(heading="A first for fork", remote="fork")) + "\n", encoding="utf-8")
        original = queued.read_bytes()
        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output), (3, ""))
        self.assertIn("requires remote 'fork'", errors)
        self.assertEqual(queued.read_bytes(), original)
        code, output, errors = self.call_in(self.a, "flush-spool", "--remote=fork")
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(output.split()[0], "25")
        self.assertFalse(queued.exists())
        self.assertEqual(self.git(fork, "show", "-s", "--format=%s", "main").strip(),
                         "RUN_STATE 25: A first for fork")

    def test_legacy_spool_with_file_is_quarantined_without_snapshot(self):
        note = self.a / "docs/note.txt"
        note.write_bytes(b"synthetic attachment")
        self.spool.mkdir(parents=True)
        queued = self.spool / "legacy.json"
        queued.write_text(json.dumps(request(**{"with": ["docs/note.txt"]})), encoding="utf-8")
        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output), (2, ""))
        self.assertIn("missing --with snapshot", errors)
        self.assertEqual(self.remote_head(), self.base)
        self.assertTrue((self.spool / "failed" / queued.name).is_file())

    def test_spooled_with_file_refuses_git_normalization_of_snapshot(self):
        self.git(self.a, "config", "core.autocrlf", "true")
        (self.a / "docs/note.txt").write_bytes(b"synthetic CRLF\r\n")
        self.enqueue_offline(request(**{"with": ["docs/note.txt"]}))
        queued, = self.spool.glob("*.json")

        code, output, errors = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output), (2, ""))
        self.assertIn("Git staging changed the snapshotted --with bytes", errors)
        self.assertEqual(self.remote_head(), self.base)
        self.assertTrue((self.spool / "failed" / queued.name).is_file())

    def test_transient_flush_failure_leaves_queue_pending(self):
        self.spool.mkdir(parents=True)
        for name in ("01.json", "02.json"):
            (self.spool / name).write_text(json.dumps(request(heading=name)), encoding="utf-8")
        before = {p.name: p.read_bytes() for p in self.spool.glob("*.json")}
        with self.origin_offline():
            code, output, _ = self.call_in(self.a, "flush-spool")
        self.assertEqual((code, output), (3, ""))
        self.assertEqual({p.name: p.read_bytes() for p in self.spool.glob("*.json")}, before)
        self.assertFalse((self.spool / "failed").exists())
        self.assertEqual(self.remote_head(), self.base)


if __name__ == "__main__":
    unittest.main()
