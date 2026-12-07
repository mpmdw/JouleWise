"""Exercise public transcription replay and synthetic issuance through the CLI."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import gen_current, render_item_packet as renderer, run_state_add
from tests.test_run_state_items import doc, header


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/render_item_packet.py"
DEADLINE = "2026-12-06T22:37:10-08:00"
N1_CONDITIONS = [
    "predecessor_checked", "predecessor_go", "freeze_ok", "freeze_before_t0",
    "queue_date", "no_newer_hold",
]


class RenderItemPacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.repo = Path(scratch.name)
        cls.git("init", "-q", "--object-format=sha1")
        cls.git("config", "user.name", "Synthetic fixture")
        cls.git("config", "user.email", "fixture@example.invalid")
        cls.git("config", "core.hooksPath", "/dev/null")
        cls.git("config", "commit.gpgsign", "false")

        cls.n1_sources = {}
        for span in ("n1-edge-smoke", "n1-edge-s3", "n1-edge-s4"):
            cls.n1_sources[span] = {
                "kit": cls.source(f"kits-a/{span}-{{sha}}.json", span.encode()),
            }
        cls.shared = {
            "kit_index": cls.source("kits-a.index.json", b"synthetic kit index\n"),
            "queue": cls.source("kits-a/queue-{sha}.json", b"synthetic queue\n"),
        }
        cls.pack = cls.source("configs/campaigns/bytes-s11-p1/plan_tree.json", b"synthetic plan\n")
        cls.git("add", ".")
        cls.git("commit", "-qm", "Synthetic Git sources")
        cls.source_commit = cls.git("rev-parse", "HEAD")

        # After this commit the pack is missing and the kit index is a symlink.
        cls.source(cls.shared["queue"]["path"], b"queue changed at the execution pin\n")
        (cls.repo / cls.pack["path"]).unlink()
        index = cls.repo / cls.shared["kit_index"]["path"]
        index.unlink()
        index.symlink_to("synthetic-target")
        cls.git("add", "-A")
        cls.git("commit", "-qm", "Synthetic replacement sources")
        cls.next_commit = cls.git("rev-parse", "HEAD")

    @classmethod
    def git(cls, *args):
        return subprocess.check_output(["git", *args], cwd=cls.repo, text=True).strip()

    @classmethod
    def source(cls, pattern, raw):
        digest = sha256(raw).hexdigest()
        path = pattern.format(sha=digest)
        target = cls.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"path": path, "sha256": digest}

    def n1(self, span="n1-edge-smoke"):
        return {
            "campaign": "n1-edge-v1",
            "span": span,
            "pin": self.source_commit,
            "digests": {role: entry.copy()
                        for role, entry in (self.shared | self.n1_sources[span]).items()},
            "band": "afternoon",
            "kind": "arm",
            "action": "issue",
            "predecessor_item": "768",
            "continue_predicates": (
                ["predecessor_checked", "no_newer_hold"] if span == "n1-edge-smoke" else N1_CONDITIONS.copy()
            ),
            "refusal_keys": ["digest_mismatch", "n1_stop"],
            "arm_by": DEADLINE,
            "pointer": {"wait": "none", "deadline": DEADLINE},
        }

    def bytes_pack(self):
        return {
            "campaign": "bytes-oos",
            "span": "bytes-s11-p1",
            "pin": self.source_commit,
            "digests": {"pack_plan": self.pack.copy()},
            "band": "n1_safe_gap",
            "kind": "arm",
            "action": "issue",
            "predecessor_item": "774",
            "continue_predicates": ["predecessor_checked", "pack_order", "n1_gap"],
            "refusal_keys": ["digest_mismatch", "pack_refused"],
            "arm_by": DEADLINE,
            "pointer": {"wait": "none", "deadline": DEADLINE},
        }

    def cli(self, packet, mode="issue"):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), mode],
            cwd=ROOT if mode == "replay-754" else self.repo,
            input=json.dumps(packet), capture_output=True, text=True,
        )

    def accepted(self, packet, mode="issue"):
        result = self.cli(packet, mode)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def refused(self, packet, reason, mode="issue"):
        result = self.cli(packet, mode)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn(reason, result.stderr)

    def test_754_renders_from_the_pinned_public_attestation(self):
        packet = self.accepted({"runtime_sha256": renderer.HISTORICAL_SHA256}, "replay-754")
        self.assertIn("Historical replay of item 754", packet["heading"])
        self.assertIn("capture-free", packet["body"])
        self.assertIn(renderer.HISTORICAL_COMMIT, packet["body"])
        self.assertIn(renderer.HISTORICAL_SHA256, packet["body"])
        self.assertNotIn("deadline:", packet["pointer"])
        self.assertEqual(packet["supersedes"], ["751"])

    def test_751_abbreviation_and_full_length_transcription_error_refuse(self):
        changed = renderer.HISTORICAL_SHA256[:-1] + "d"
        for digest, error in (("69548008...232", "full SHA-256"), (changed, "SHA-256 mismatch")):
            with self.subTest(digest=digest):
                self.refused({"runtime_sha256": digest}, error, "replay-754")

    def test_764_to_769_reissue_requires_explicit_supersession(self):
        packet = self.n1()
        packet["action"] = "reissue"
        self.refused(packet, "re-issue must name a superseded item")
        packet["supersedes"] = []
        self.refused(packet, "re-issue must name a superseded item")
        packet["supersedes"] = ["764"]
        rendered = self.accepted(packet)
        self.assertIn("re-issued", rendered["heading"])
        self.assertIn("Supersedes item 764.", rendered["body"])
        self.assertEqual(rendered["supersedes"], ["764"])

    def test_arm_deadline_refuses_one_second_off_or_either_field_alone(self):
        for arm_by, deadline in ((DEADLINE, "2026-12-06T22:37:11-08:00"),
                                 (DEADLINE, None), (None, DEADLINE), (None, None)):
            with self.subTest(arm_by=arm_by, deadline=deadline):
                packet = self.n1()
                if arm_by is None:
                    del packet["arm_by"]
                if deadline is not None:
                    packet["pointer"]["deadline"] = deadline
                else:
                    del packet["pointer"]["deadline"]
                self.refused(packet, "arm_by")

    def test_equal_instants_with_different_offsets_pass_the_pointer_parser(self):
        packet = self.n1()
        packet["pointer"]["deadline"] = "2026-12-07T06:37:10Z"
        rendered = self.accepted(packet)
        item = run_state_add.render_item(
            769, rendered["heading"], header(769, owner=rendered["owner"]),
            rendered["body"], rendered["pointer"],
        )
        current = json.loads(gen_current.render(doc([item + "\n\n"], cutover=769)))
        self.assertEqual(current["source_item"], "769")
        self.assertIsNone(current["armed"])
        self.assertEqual(current["wait"]["deadline_epoch_s"], 1796625430)
        self.assertIn(f"Arm by `{DEADLINE}`.", rendered["body"])

    def test_capture_free_may_omit_both_times_and_cannot_declare_an_arm(self):
        packet = self.bytes_pack()
        packet["kind"] = "capture_free"
        del packet["arm_by"]
        del packet["pointer"]["deadline"]
        rendered = self.accepted(packet)
        self.assertIn("authorizes no arm", rendered["body"])
        self.assertNotIn("deadline:", rendered["pointer"])
        self.refused({**packet, "arm_by": DEADLINE}, "supplied together")
        self.refused({**packet, "pointer": {"wait": "none", "deadline": DEADLINE}}, "supplied together")
        self.refused({**packet, "pointer": {"wait": "none", "armed": "synthetic"}}, "pointer")
        self.refused({**packet, "pointer": {"wait": "result_json_exists"}}, "pointer wait")
        n1 = {**self.n1(), "refusal_keys": ["preflight_unspent"]}
        self.accepted(n1)
        self.refused({**n1, "kind": "capture_free"}, "refusal key")

    def test_git_digests_use_each_named_commit_even_if_the_checkout_differs(self):
        packet = self.n1()
        packet["pin"] = self.next_commit
        for entry in packet["digests"].values():
            entry["commit"] = self.source_commit
        rendered = self.accepted(packet)
        self.assertIn(f"Execution pin `{self.next_commit}`", rendered["body"])
        self.assertIn(f"`{self.source_commit}:{self.shared['queue']['path']}`", rendered["body"])

    def test_missing_bytes_mismatch_and_symlink_each_refuse(self):
        packet = self.bytes_pack()
        packet["pin"] = self.next_commit
        self.refused(packet, "missing regular Git source")
        packet["pin"] = self.source_commit
        packet["digests"]["pack_plan"]["sha256"] = "0" * 64
        self.refused(packet, "SHA-256 mismatch")
        packet = self.n1()
        packet["pin"] = self.next_commit
        self.refused(packet, "missing regular Git source")

    def test_allowlist_refuses_unknown_fields_names_sources_and_historical_fallback(self):
        packet = self.bytes_pack()
        self.refused({**packet, "registration_value": "synthetic"}, "unrecognized fields")
        self.refused({**packet, "continue_predicates": ["invented_condition"]}, "continue predicate")
        self.refused({**packet, "refusal_keys": ["invented_refusal"]}, "refusal key")
        self.refused({**packet, "digests": {}}, "digests")
        packet["digests"]["pack_plan"]["path"] = "RUN_STATE.md"
        self.refused(packet, "allowlisted path")
        self.refused({"runtime_sha256": renderer.HISTORICAL_SHA256}, "packet")

    def test_s3_s4_and_bytes_handoff_render_their_required_conditions(self):
        for span, predecessor in (("n1-edge-s3", "781"), ("n1-edge-s4", "782")):
            with self.subTest(span=span):
                packet = self.n1(span)
                packet["predecessor_item"] = predecessor
                rendered = self.accepted(packet)
                self.assertIn(span, rendered["heading"])
                self.assertIn(f"item {predecessor}", rendered["heading"])
                self.assertIn("FREEZE_OK", rendered["body"])
                self.assertIn(f"cq-{span}-a1.arm.txt", rendered["pointer"])
                self.refused({**packet, "continue_predicates": ["predecessor_checked"]},
                             "missing continue predicates")
        rendered = self.accepted(self.bytes_pack())
        self.assertIn("bytes-s11-p1", rendered["heading"])
        self.assertIn("at least 60 minutes before", rendered["body"])
        self.assertIn("with pass 1 before pass 2", rendered["body"])


if __name__ == "__main__":
    unittest.main()
