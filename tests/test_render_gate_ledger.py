"""CLI and historical replay tests for the gate ledger renderer."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.git_fixture import init_git_fixture


ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "scripts" / "render_gate_ledger.py"
CHECKER = ROOT / "scripts" / "check_gate_ledger.py"
REPLAYS = json.loads((ROOT / "tests/fixtures/gate_ledger_replays.json").read_text(encoding="utf-8"))
IMPACT = "\n".join(f"({label}) Impact: No" for label in ("i", "ii", "iii", "iv", "v", "vi"))


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True,
                          check=True).stdout.strip()


class RenderGateLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.metadata = self.temp / "pr.json"
        gh = self.temp / "gh"
        gh.write_text(
            '#!/bin/sh\n'
            'test "$#" -eq 5 && test "$1 $2 $4 $5" = "pr view --json headRefOid,body" '
            '&& test "$3" = "$WP3_TEST_PR" || exit 9\n'
            'cat "$WP3_TEST_METADATA"\n'
            'if test -f "$WP3_TEST_METADATA.next"; then\n'
            '  mv "$WP3_TEST_METADATA.next" "$WP3_TEST_METADATA"\n'
            'fi\n',
            encoding="utf-8",
        )
        gh.chmod(0o755)

    def run_renderer(self, repo: Path, number: int, head: str, body: str,
                     records: list[dict | str], *, next_head: str | None = None,
                     renderer: Path = RENDERER) -> subprocess.CompletedProcess:
        self.metadata.write_text(json.dumps({"headRefOid": head, "body": body}), encoding="utf-8")
        if next_head is not None:
            self.metadata.with_suffix(".json.next").write_text(
                json.dumps({"headRefOid": next_head, "body": body}), encoding="utf-8")
        paths = []
        for index, record in enumerate(records):
            path = self.temp / f"verdict-{index}.json"
            path.write_text(record if isinstance(record, str) else json.dumps(record), encoding="utf-8")
            paths.append(str(path))
        env = dict(os.environ, PATH=f"{self.temp}{os.pathsep}{os.environ['PATH']}",
                   WP3_TEST_METADATA=str(self.metadata), WP3_TEST_PR=str(number))
        return subprocess.run([sys.executable, "-B", str(renderer), str(number), *paths,
                               "--repo-root", str(repo)], env=env, text=True, capture_output=True)

    def assert_refuses(self, result: subprocess.CompletedProcess, *fragments: str) -> None:
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        for fragment in fragments:
            self.assertIn(fragment, result.stderr)

    def historical_checkout(self, head: str) -> Path:
        exists = subprocess.run(["git", "cat-file", "-e", f"{head}^{{commit}}"], cwd=ROOT,
                                capture_output=True)
        if exists.returncode:
            self.skipTest(f"historical PR head {head} is absent in this clone")
        repo = self.temp / head
        repo.mkdir()
        init_git_fixture(repo, "-q")
        objects = git(ROOT, "rev-parse", "--path-format=absolute", "--git-path", "objects")
        (repo / ".git/objects/info/alternates").write_text(objects + "\n", encoding="utf-8")
        git(repo, "sparse-checkout", "set", "--no-cone", "/scripts/check_gate_ledger.py")
        git(repo, "checkout", "--quiet", "--detach", head)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), head)
        return repo

    def synthetic_checkout(self) -> tuple[Path, str]:
        repo = self.temp / "repo"
        (repo / "scripts").mkdir(parents=True)
        shutil.copyfile(CHECKER, repo / "scripts" / CHECKER.name)
        (repo / "review | evidence.md").write_text("Synthetic evidence\n", encoding="utf-8")
        init_git_fixture(repo, "-q")
        git(repo, "config", "user.email", "tests@joulewise.invalid")
        git(repo, "config", "user.name", "JouleWise tests")
        git(repo, "add", ".")
        git(repo, "commit", "-qm", "gate ledger fixture")
        return repo, git(repo, "rev-parse", "HEAD")

    @staticmethod
    def record(head: str, **overrides: object) -> dict:
        return dict({"pr": 123, "seat": "synthetic seat", "round": 2, "head_sha": head,
                     "verdict": "ACCEPT", "evidence": {"1": "review | evidence.md", "2": head,
                                                        "3": head, "4": head, "5": head}}, **overrides)

    def assert_checked(self, result: subprocess.CompletedProcess, expected_head: str) -> None:
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("gate-ledger: full tier passes (5 rows, Impact statement answered)", result.stderr)
        self.assert_ledger(result.stdout, expected_head)

    def assert_ledger(self, block: str, expected_head: str) -> None:
        lines = block.splitlines()
        self.assertEqual(lines[:4], ["## Gate ledger", "", "| # | Gate | Evidence |", "| --- | --- | --- |"])
        self.assertEqual([line.split(" | ")[0] for line in lines[4:]], [f"| {key}" for key in range(1, 6)])
        self.assertIn(f"| RUN {expected_head}", lines[6])

    def test_1042_refuses_stale_verdict_even_with_current_head_in_body(self) -> None:
        case = REPLAYS["1042"]
        result = self.run_renderer(ROOT, 1042, case["headRefOid"], case["body"], case["records"])
        self.assert_refuses(result, "sol-review-pr1042-1205 round 1", "e04fd0913", case["headRefOid"])

    def test_1045_first_preview_passes_at_recorded_head(self) -> None:
        case = REPLAYS["1045"]
        head = case["headRefOid"]
        result = self.run_renderer(self.historical_checkout(head), 1045, head, case["body"], case["records"])
        self.assert_checked(result, head)

    def test_1045_changed_head_refuses_all_stale_records(self) -> None:
        case = REPLAYS["1045"]
        changed = "c16cfed94a026c468ae4bdb512b559bd7ccd4e58"
        result = self.run_renderer(ROOT, 1045, changed, case["body"], case["records"])
        self.assert_refuses(result, "sol-review-n1a3-1206 round 3", "hosted CI round 1",
                            case["headRefOid"], changed)

    def test_1045_without_round_three_refuses(self) -> None:
        case = REPLAYS["1045"]
        result = self.run_renderer(ROOT, 1045, case["headRefOid"], case["body"], case["records"][1:])
        self.assert_refuses(result, "no recorded verdict evidence for row(s) 1", case["headRefOid"])

    def test_1030_renders_standard_block_with_original_impact_defects(self) -> None:
        case = REPLAYS["1030"]
        head = case["headRefOid"]
        repo = self.historical_checkout(head)
        bodies = {"projection": case["body"]}
        original = os.environ.get("WP3_PR_1030_METADATA")
        if original:
            recorded = json.loads(Path(original).read_text(encoding="utf-8"))
            self.assertEqual(recorded["head"], head)
            bodies["original"] = recorded["body"]
        for version, body in bodies.items():
            with self.subTest(version=version):
                result = self.run_renderer(repo, 1030, head, body, case["records"])
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assert_ledger(result.stdout, head)
                self.assertTrue(all(line.count("|") == 4 for line in result.stdout.splitlines()[2:]))
                self.assertEqual(result.stderr.count("is missing"), 6)
                self.assertIn("preview only", result.stderr)

    def test_1046_replaces_pass_prose_with_legal_evidence(self) -> None:
        case = REPLAYS["1046"]
        head = case["headRefOid"]
        result = self.run_renderer(self.historical_checkout(head), 1046, head, case["body"], case["records"])
        self.assert_checked(result, head[:9])
        self.assertNotIn("PASS:", result.stdout)
        self.assertIn("| N/A (no measurement, calibration or claim code) |", result.stdout)

    def test_committed_path_with_literal_pipe_passes(self) -> None:
        repo, head = self.synthetic_checkout()
        result = self.run_renderer(repo, 123, head, IMPACT, [self.record(head, head_sha=head[:10])])
        self.assert_checked(result, head)
        self.assertIn(r"RUN review \| evidence.md", result.stdout)

    def test_preview_preserves_tier_and_impact_below_existing_table(self) -> None:
        repo, head = self.synthetic_checkout()
        rows = {"1": "N/A (light tier)", "2": "N/A (docs only)", "3": head,
                "4": "N/A (light tier)", "5": "N/A (light tier)"}
        body = f"## Gate ledger\n\n| 1 | Review | NOT-RUN |\n\nTier: light\n\n{IMPACT}\n"
        result = self.run_renderer(repo, 123, head, body, [self.record(head, evidence=rows)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("gate-ledger: light tier passes", result.stderr)

    def test_absent_and_ambiguous_recorded_head_refuse(self) -> None:
        repo, head = self.synthetic_checkout()
        record = self.record(head)
        del record["head_sha"]
        result = self.run_renderer(repo, 123, head, IMPACT, [record])
        self.assert_refuses(result, "synthetic seat round 2", "missing or invalid reviewed head", head)
        encoded = json.dumps(self.record(head))
        conflicting = "f" * 40
        ambiguous = encoded[:-1] + ', "head_sha": "' + conflicting + '"}'
        result = self.run_renderer(repo, 123, head, IMPACT, [ambiguous])
        self.assert_refuses(result, "synthetic seat round 2", "duplicate fields head_sha", head, conflicting)

    def test_new_record_cannot_use_lead_binding_for_a_missing_seat_head(self) -> None:
        repo, head = self.synthetic_checkout()
        record = self.record(head, lead_binding=head)
        del record["head_sha"]
        result = self.run_renderer(repo, 123, head, IMPACT, [record])
        self.assert_refuses(result, "synthetic seat round 2", "missing or invalid reviewed head", head)

    def test_hold_and_conflicting_rows_refuse(self) -> None:
        repo, head = self.synthetic_checkout()
        for record, message in (
            (self.record(head, seat="seat B", verdict="HOLD"), "does not record acceptance"),
            (self.record(head, seat="seat B", evidence={"1": head}), "conflicting evidence for row 1"),
        ):
            with self.subTest(message=message):
                result = self.run_renderer(repo, 123, head, IMPACT, [self.record(head), record])
                self.assert_refuses(result, "seat B round 2", message)

    def test_impact_failure_and_row_failure_emit_no_block(self) -> None:
        repo, head = self.synthetic_checkout()
        record = self.record(head)
        record["evidence"]["3"] = "review | evidence.md"
        result = self.run_renderer(repo, 123, head, "", [record])
        self.assert_refuses(result, "gate-ledger: Impact statement line (i) is missing",
                            "gate-ledger: row 3: name the final head as a commit sha")

    def test_incomplete_impact_emits_only_a_preview_with_valid_rows(self) -> None:
        repo, head = self.synthetic_checkout()
        body = "## Gate ledger\n\n| # | Gate | Verdict | Evidence |\n| 1 | Review | ACCEPT | stale |\n"
        result = self.run_renderer(repo, 123, head, body, [self.record(head)])
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assert_ledger(result.stdout, head)
        self.assertEqual(result.stderr.count("is missing"), 6)
        self.assertIn("preview only", result.stderr)

    def test_different_checkout_refuses_and_local_checker_edit_is_ignored(self) -> None:
        repo, head = self.synthetic_checkout()
        different = "a" * 40
        result = self.run_renderer(repo, 123, different, IMPACT, [self.record(different)])
        self.assert_refuses(result, "checkout is at", head, different)
        (repo / "scripts" / CHECKER.name).write_text("raise SystemExit(19)\n", encoding="utf-8")
        result = self.run_renderer(repo, 123, head, IMPACT, [self.record(head)])
        self.assert_checked(result, head)

    def test_preview_never_reads_unreferenced_tracked_file(self) -> None:
        repo, _ = self.synthetic_checkout()
        unrelated = repo / "unrelated.txt"
        unrelated.write_text("Synthetic text, unrelated to the verdict.\n", encoding="utf-8")
        git(repo, "add", unrelated.name)
        git(repo, "commit", "-qm", "Add an unrelated tracked fixture")
        head = git(repo, "rev-parse", "HEAD")
        os.utime(unrelated, ns=(1_000_000_000_000_000_000, 1_100_000_000_000_000_000))
        before = unrelated.stat().st_atime_ns
        result = self.run_renderer(repo, 123, head, IMPACT, [self.record(head)])
        self.assert_checked(result, head)
        self.assertEqual(unrelated.stat().st_atime_ns, before)

    def test_markdown_verdict_supplies_head_bound_review_evidence(self) -> None:
        repo, head = self.synthetic_checkout()
        markdown = f"ACCEPT_WITH_NITS\n\nSeat: Sol\nRound: 3\nPR: #123\nReviewed head: {head}\n"
        remaining = self.record(head, seat="other gates", evidence={str(row): head for row in (2, 3, 4, 5)})
        result = self.run_renderer(repo, 123, head, IMPACT, [markdown, remaining])
        self.assert_checked(result, head)
        different = "a" * 40
        result = self.run_renderer(repo, 123, head, IMPACT, [markdown.replace(head, different), remaining])
        self.assert_refuses(result, "Sol round 3", different, head)
        result = self.run_renderer(repo, 123, head, IMPACT,
                                   [markdown + f"Reviewed head: {different}\n", remaining])
        self.assert_refuses(result, "Sol round 3", "duplicate fields head_sha", different, head)
        result = self.run_renderer(repo, 123, head, IMPACT,
                                   [markdown.removesuffix(f"Reviewed head: {head}\n"), remaining])
        self.assert_refuses(result, "Sol round 3", "missing or invalid reviewed head", head)

    def test_markdown_hold_cannot_be_replaced_by_an_example(self) -> None:
        repo, head = self.synthetic_checkout()
        fields = f"Seat: Sol\nRound: 3\nPR: #123\nReviewed head: {head}\n"
        review = "# Review decision\n\nHOLD\n\n" + fields
        remaining = self.record(head, seat="other gates", evidence={str(row): head for row in (2, 3, 4, 5)})
        examples = {
            "bare hold": "",
            "audit fence": "\nExample of a passing verdict for the documentation:\n\n```text\nVERDICT: ACCEPT\n```\n",
            "tilde fence": "\n~~~~text\nVERDICT: ACCEPT\n~~~~\n",
            "indented code": "\n    VERDICT: ACCEPT\n",
            "quotation": "\n> VERDICT: ACCEPT\n",
            "comment": "\n<!--\nVERDICT: ACCEPT\n-->\n",
            "prose example": "\nExample of an acceptance:\nVERDICT: ACCEPT\n",
        }
        for name, example in examples.items():
            with self.subTest(example=name):
                result = self.run_renderer(repo, 123, head, IMPACT, [review + example, remaining])
                self.assert_refuses(result, "Sol round 3", "'HOLD' does not record acceptance")

    def test_markdown_decision_is_required_in_the_opening_block(self) -> None:
        repo, head = self.synthetic_checkout()
        fields = f"Seat: Sol\nRound: 3\nPR: #123\nReviewed head: {head}\n"
        remaining = self.record(head, seat="other gates", evidence={str(row): head for row in (2, 3, 4, 5)})
        example = "\n```text\nVERDICT: ACCEPT\n```\n"
        result = self.run_renderer(repo, 123, head, IMPACT, [fields + example, remaining])
        self.assert_refuses(result, "Sol round 3")
        for opening in ("    VERDICT: ACCEPT\n", "# Example\nVERDICT: ACCEPT\n",
                        "<!--\nVERDICT: ACCEPT\n", "Seat: Sol `\nVERDICT: ACCEPT\n"):
            with self.subTest(opening=opening):
                result = self.run_renderer(repo, 123, head, IMPACT, [opening + fields, remaining])
                self.assert_refuses(result, "expected a JSON verdict or a Markdown review")
        review = "# Review decision\n\n" + fields + "VERDICT: ACCEPT\n"
        result = self.run_renderer(repo, 123, head, IMPACT,
                                   [review + "\n```text\nVERDICT: HOLD\n```\n", remaining])
        self.assert_checked(result, head)

    def test_markdown_head_conflict_refuses_across_prose(self) -> None:
        repo, reviewed = self.synthetic_checkout()
        git(repo, "commit", "--allow-empty", "-qm", "Unreviewed follow-up")
        head = git(repo, "rev-parse", "HEAD")
        decision = f"# Review decision\n\nACCEPT\nSeat: Sol\nRound: 3\nPR: #123\nReviewed head: {head}\n"
        note = ("\nCorrection to this same round: I copied the PR head above by mistake. "
                "My acceptance applies only to the commit below.\n\n")
        remaining = self.record(head, seat="other gates", evidence={str(row): head for row in (2, 3, 4, 5)})
        self.assert_checked(self.run_renderer(repo, 123, head, IMPACT, [decision, remaining]), head)
        self.assert_refuses(self.run_renderer(repo, 123, head, IMPACT,
                                             [decision.replace(head, reviewed), remaining]),
                            "Sol round 3", "stale verdict", reviewed, head)
        for separator in ("", note):
            with self.subTest(prose=bool(separator)):
                conflict = decision + separator + f"Reviewed head: {reviewed}\n"
                self.assert_refuses(self.run_renderer(repo, 123, head, IMPACT, [conflict, remaining]),
                                    "Sol round 3", "duplicate fields head_sha", reviewed, head)
        repeated = decision + f"\nNotes\n\nReviewed head: {head}\n"
        self.assert_refuses(self.run_renderer(repo, 123, head, IMPACT, [repeated, remaining]),
                            "Sol round 3", "duplicate fields head_sha", head)
        alternate = decision + f"\nNotes\n\n> **Head SHA**: {reviewed}\n"
        self.assert_refuses(self.run_renderer(repo, 123, head, IMPACT, [alternate, remaining]),
                            "Sol round 3", "duplicate fields head_sha", reviewed, head)

    def test_local_only_commit_is_unavailable_in_pr_preview(self) -> None:
        repo, head = self.synthetic_checkout()
        git(repo, "switch", "-qc", "scratch-review")
        (repo / "receipt.md").write_text("Recorded synthetic review.\n", encoding="utf-8")
        git(repo, "add", "receipt.md")
        git(repo, "commit", "-qm", "Record review on a local branch")
        local = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "--quiet", "--detach", head)
        record = self.record(head)
        record["evidence"]["1"] = local
        self.assert_refuses(self.run_renderer(repo, 123, head, IMPACT, [record]), "row 1", local)

    def test_working_copy_replacement_cannot_repair_committed_broken_link(self) -> None:
        repo, _ = self.synthetic_checkout()
        evidence = repo / "review.md"
        evidence.symlink_to("old-review.md")
        git(repo, "add", evidence.name)
        git(repo, "commit", "-qm", "Record a broken review link")
        head = git(repo, "rev-parse", "HEAD")
        evidence.unlink()
        evidence.write_text("Local replacement.\n", encoding="utf-8")
        record = self.record(head)
        record["evidence"]["1"] = evidence.name
        self.assert_refuses(self.run_renderer(repo, 123, head, IMPACT, [record]), "row 1", evidence.name)

    def test_pr_checkout_preserves_committed_links_and_ancestor_evidence(self) -> None:
        repo, ancestor = self.synthetic_checkout()
        target = repo / "review | evidence.md"
        evidence = repo / "review.md"
        evidence.symlink_to(target.name)
        git(repo, "add", evidence.name)
        git(repo, "commit", "-qm", "Record the review link")
        head = git(repo, "rev-parse", "HEAD")
        target.unlink()
        record = self.record(head)
        record["evidence"].update({"1": evidence.name, "2": ancestor[:10]})
        result = self.run_renderer(repo, 123, head, IMPACT, [record])
        self.assert_checked(result, head)
        self.assertIn(f"RUN {evidence.name}", result.stdout)
        self.assertIn(f"RUN {ancestor} |", result.stdout)

    def test_blob_id_refusal_never_reads_the_object(self) -> None:
        repo, head = self.synthetic_checkout()
        oid = git(repo, "rev-parse", f"{head}:review | evidence.md")
        blob = repo / ".git" / "objects" / oid[:2] / oid[2:]
        self.assertTrue(blob.is_file())
        record = self.record(head)
        record["evidence"]["1"] = oid
        os.utime(blob, ns=(1_000_000_000_000_000_000, blob.stat().st_mtime_ns))
        before = blob.stat().st_atime_ns
        self.assert_refuses(self.run_renderer(repo, 123, head, IMPACT, [record]), "row 1", oid)
        self.assertEqual(blob.stat().st_atime_ns, before)

    def test_sparse_evidence_refusal_does_not_fetch_its_blob(self) -> None:
        origin, head = self.synthetic_checkout()
        git(origin, "config", "uploadpack.allowFilter", "true")
        clone = self.temp / "partial"
        git(self.temp, "clone", "--no-checkout", "--filter=blob:none", origin.as_uri(), str(clone))
        git(clone, "sparse-checkout", "set", "--no-cone", "/scripts/check_gate_ledger.py")
        git(clone, "checkout", "--quiet", "--detach", head)
        evidence = "review | evidence.md"
        oid = git(origin, "rev-parse", f"{head}:{evidence}")

        def blob_exists() -> bool:
            return subprocess.run(["git", "--no-lazy-fetch", "cat-file", "-e", oid],
                                  cwd=clone, capture_output=True).returncode == 0

        self.assertFalse(blob_exists())
        self.assertFalse((clone / evidence).exists())
        self.assert_refuses(self.run_renderer(clone, 123, head, IMPACT, [self.record(head)]), evidence)
        self.assertFalse(blob_exists())

    def test_installed_renderer_works_without_working_copy_checker(self) -> None:
        repo, _ = self.synthetic_checkout()
        renderer = repo / "scripts/render_gate_ledger.py"
        shutil.copyfile(RENDERER, renderer)
        git(repo, "add", "scripts/render_gate_ledger.py")
        git(repo, "commit", "-qm", "Install renderer alongside checker")
        head = git(repo, "rev-parse", "HEAD")
        (repo / "scripts" / CHECKER.name).unlink()
        result = self.run_renderer(repo, 123, head, IMPACT, [self.record(head)], renderer=renderer)
        self.assert_checked(result, head)

    def test_untracked_evidence_refuses(self) -> None:
        repo, head = self.synthetic_checkout()
        (repo / "abcdef1").write_text("Untracked evidence\n", encoding="utf-8")
        record = self.record(head)
        record["evidence"]["1"] = "abcdef1"
        result = self.run_renderer(repo, 123, head, IMPACT, [record])
        self.assert_refuses(result, "evidence file is absent at", head, "abcdef1")

    def test_head_move_during_preview_refuses(self) -> None:
        repo, head = self.synthetic_checkout()
        moved = "a" * 40
        result = self.run_renderer(repo, 123, head, IMPACT, [self.record(head)], next_head=moved)
        self.assert_refuses(result, "moved from", head, moved)


if __name__ == "__main__":
    unittest.main()
