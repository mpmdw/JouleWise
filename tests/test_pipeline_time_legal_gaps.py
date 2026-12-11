"""Public schedule calculations and the timing-only WP6 audit replay."""
from __future__ import annotations

from dataclasses import replace
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from joulewise.pipeline_time import report, runstate
from scripts import gen_current, gen_state, legal_gaps, pipeline_time_report
from scripts.run_state_items import SCHEMA, canonical

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "2ab3a09db"
AUDIT = ROOT / "tests" / "fixtures" / "pipeline_time_audit_2026_12_06.csv"
NOW = runstate.parse_time("2026-12-06T23:00:00-08:00")
TYPED = "<!-- RUN_STATE TYPED ITEMS: newest first. Add with scripts/run_state_add.py; never edit by hand. -->\n"
LEGACY = "<!-- RUN_STATE LEGACY ITEMS below: prose, not typed; cutover 501 -->\n"


def epoch(value):
    return runstate.parse_time(f"2026-12-07T{value}-08:00")


def show(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT, text=True)


def typed(number, status="ISSUED", *, issued=NOW - 3600, expires=None, schedule=None, pointer="", sets=(),
          owner="magistrate", heading="Lead, public timing example."):
    header = canonical({"schema": SCHEMA, "number": number, "owner": owner, "status": status,
                        "issued_epoch_s": int(issued), "expires_epoch_s": expires, "supersedes": [], "sets": list(sets)})
    text = f"{number}. **{heading}**\n\n{pointer}```item\n{header}\n```\n"
    if schedule is not None:
        text += f"\n```schedule\n{json.dumps(schedule)}\n```\n"
    return text


class LegalGapsTests(unittest.TestCase):
    def test_unrelated_pointer_preserves_an_open_arm_until_its_public_check(self):
        start = "2026-12-07T10:05:00-08:00"
        schedule = {"windows": [[start, start]], "fence_s": 600, "priority": 2,
                    "ready_at": "2026-12-07T09:55:00-08:00", "prerequisites": "Filler clearance posted"}
        filler = typed(501, schedule=schedule)
        arm = typed(502, issued=epoch("10:00:00"), pointer=(
            "```pointer\nowner: magistrate\narmed: synthetic-A\nhost: mbp\n"
            "t0: 2026-12-07T10:00:00-08:00\nlatest_end: 2026-12-07T11:00:00-08:00\n"
            "wait: result_json_exists\ndeadline: 2026-12-07T11:10:00-08:00\n"
            "on_early_or_refused: Await the Check for synthetic-A.\nnext_observable: Result for synthetic-A.\n```\n\n"))
        desk = typed(503, issued=epoch("10:02:00"), owner="lead", pointer=(
            "```pointer\nowner: lead\nwait: none\nnext_observable: Independent paper draft review on the Air.\n```\n\n"))
        unrelated_close = typed(504, "CLOSED", issued=epoch("10:03:00"), owner="lead",
                                heading="Lead: synthetic-A-other CLOSED; waiting for synthetic-A's Check.")
        close = typed(505, "CLOSED", issued=epoch("10:04:00"), owner="lead",
                      heading="Lead: synthetic-A Check RECEIPT OK.")
        for following in ("", desk, unrelated_close + desk):
            with self.subTest(following=following):
                text = TYPED + following + arm + filler + LEGACY
                cur = json.loads(gen_current.render(text))
                self.assertEqual(cur["armed"] is None, bool(following))
                result = legal_gaps.render(text, cur, epoch("10:05:00"))
                self.assertNotIn(f"501 arm | {start}", result)
                self.assertNotIn(f"501 arm {start}", result)
                self.assertRegex(result, r"2026-12-07T11:00:00-08:00 to .* \| UNRESOLVED")
        text = TYPED + close + unrelated_close + desk + arm + filler + LEGACY
        result = legal_gaps.render(text, json.loads(gen_current.render(text)), epoch("10:05:00"))
        self.assertIn(f"501 arm | {start}", result)
        self.assertIn(f"501 arm {start}", result)

    def test_generated_stop_card_holds_both_tables_and_reports_source(self):
        card = {"label": "MBP stand-down", "path": "docs/stop_cards/synthetic.md"}
        task = {"id": "WP6-FILLER", "lane": "quiet_mac", "rank": 1, "status": "active",
                "goal": "Run item 501", "stop_card": None}
        kernel = {"active_stop_card": None, "tasks": {task["id"]: task}, "updated": "2026-12-07",
                  "active_global_gates": [], "latest_report": {"label": "Synthetic", "path": "docs/synthetic.md"}}
        start = "2026-12-07T10:05:00-08:00"
        schedule = {"windows": [[start, start]], "fence_s": 600, "priority": 2,
                    "ready_at": "2026-12-07T09:55:00-08:00", "prerequisites": "Filler clearance posted"}
        packet = TYPED + typed(501, schedule=schedule) + LEGACY
        nominal = packet + gen_state.render_run_state(kernel)
        self.assertIn(f"501 arm | {start}", legal_gaps.render(nominal, json.loads(gen_current.render(nominal)), epoch("10:05:00")))
        task["stop_card"] = card
        kernel["active_stop_card"] = card
        fragment = gen_state.render_run_state(kernel)
        for state in ("ACTIVE", "BLOCKED"):
            stopped = packet + fragment.replace("Status: ACTIVE", f"Status: {state}")
            result = legal_gaps.render(stopped, json.loads(gen_current.render(stopped)), epoch("10:05:00"))
            self.assertIn("HELD", result)
            self.assertIn(card["path"], result)
            self.assertNotIn("Projected unarmed gaps", result)
            self.assertNotIn("501 arm", result)
        quoted = packet + "~~~markdown\n" + fragment + "~~~\n" + gen_state.render_run_state(dict(kernel, active_stop_card=None))
        self.assertIn(f"501 arm | {start}", legal_gaps.render(quoted, json.loads(gen_current.render(quoted)), epoch("10:05:00")))

    def test_latest_public_s1_band_sets_the_full_fence(self):
        for revision, fence in (("8d1086660", "2026-12-08T01:40:00-08:00"), ("93bf3ecee", "2026-12-07T22:32:50-08:00")):
            with self.subTest(revision=revision):
                text = show(revision, "RUN_STATE.md")
                now = epoch("00:12:00")
                result = legal_gaps.render(text, json.loads(gen_current.render(text)), now)
                self.assertIn(f"769 N1 S1 | UNKNOWN | {fence} | conditional", result)

    def test_typed_armed_transition_reserves_fence_without_armed_pointer(self):
        start = "2026-12-07T10:00:00-08:00"
        filler_start = "2026-12-07T10:05:00-08:00"
        proof = {"ready_at": "2026-12-07T09:55:00-08:00", "prerequisites": "public Check"}
        foreground = dict(proof, windows=[[start, start]], fence_s=3600, priority=1)
        filler = typed(501, schedule=dict(proof, windows=[[filler_start, filler_start]], fence_s=600, priority=2))
        armed = {"item": 502, "status": "ARMED", "at_epoch_s": int(epoch("10:00:00"))}
        post = typed(503, "CLOSED", issued=epoch("10:01:00"), sets=[armed])
        for window in (None, foreground):
            with self.subTest(recorded_fence=window is not None):
                text = TYPED + post + typed(502, schedule=window) + filler + LEGACY
                current = json.loads(gen_current.render(text))
                self.assertIsNone(current["armed"])
                result = legal_gaps.render(text, current, epoch("10:05:00"))
                self.assertIn("501 arm | UNKNOWN | UNKNOWN |", result)
                self.assertNotIn(f"501 arm {filler_start}", result)
                if window:
                    self.assertIn("2026-12-07T11:00:00-08:00", result)
        close = {"item": 502, "status": "CLOSED", "at_epoch_s": int(epoch("10:04:00"))}
        close_records = (
            typed(504, "CLOSED", issued=epoch("10:04:00"), sets=[close]),
            typed(504, "CLOSED", issued=epoch("10:04:00"), heading="Magistrate: item 502 Check RECEIPT OK."),
        )
        for close_record in close_records:
            text = TYPED + close_record + post + typed(502, schedule=foreground) + filler + LEGACY
            result = legal_gaps.render(text, json.loads(gen_current.render(text)), epoch("10:05:00"))
            self.assertIn(f"501 arm | {filler_start}", result)

    def test_alternate_or_still_open_window_cannot_clear_an_earlier_possible_fence(self):
        start = "2026-12-07T10:00:00-08:00"
        later = "2026-12-07T14:00:00-08:00"
        filler_start = "2026-12-07T10:05:00-08:00"
        proof = {"ready_at": "2026-12-07T09:55:00-08:00", "prerequisites": "public Check"}
        filler = typed(501, schedule=dict(proof, windows=[[filler_start, filler_start]], fence_s=600, priority=2))
        for windows in ([[start, start]], [[start, start], [later, later]], [[start, later]]):
            with self.subTest(windows=windows):
                foreground = typed(502, schedule=dict(proof, windows=windows, fence_s=3600, priority=1))
                text = TYPED + foreground + filler + LEGACY
                result = legal_gaps.render(text, json.loads(gen_current.render(text)), epoch("10:05:00"))
                self.assertIn("501 arm | UNKNOWN | UNKNOWN |", result)
                self.assertNotIn(f"501 arm {filler_start}", result)
                possible_end = "15:00:00" if windows == [[start, later]] else "11:00:00"
                self.assertIn(f"{filler_start} to 2026-12-07T{possible_end}-08:00 | UNRESOLVED", result)

    def test_public_s0_followup_uses_the_next_operational_band_after_a_miss(self):
        revision = "8d1086660"
        text = show(revision, "RUN_STATE.md")
        current = json.loads(show(revision, "docs/process/CURRENT.json"))
        now = epoch("10:40:01")
        result = legal_gaps.render(text, current, now)
        self.assertIn("769 N1 S0 | 2026-12-07T13:15:00-08:00 | 2026-12-08T01:40:00-08:00 | conditional", result)
        original = show(SNAPSHOT, "RUN_STATE.md")
        without_followup = legal_gaps.render(original, json.loads(gen_current.render(original)), now)
        self.assertIn("769 N1 S0 | UNKNOWN | 2026-12-07T13:42:50-08:00", without_followup)
        after_afternoon = legal_gaps.render(text, current, epoch("22:37:11"))
        self.assertIn("769 N1 S0 | 2026-12-08T02:35:00-08:00", after_afternoon)
        after_expiry = legal_gaps.render(text, current, runstate.parse_time("2026-12-10T11:00:00-08:00"))
        self.assertIn("769 N1 S0 | UNKNOWN |", after_expiry)

    def test_public_launch_cutoff_preserves_the_fence_after_the_window_closes(self):
        text = show("b3dc89914", "RUN_STATE.md")
        now = runstate.parse_time("2026-12-06T00:00:00-08:00")
        schedule = {"windows": [["2026-12-06T04:31:00-08:00", "2026-12-06T04:31:00-08:00"],
                                ["2026-12-06T08:01:50-08:00", "2026-12-06T08:01:50-08:00"]],
                    "ready_at": "2026-12-06T00:00:00-08:00", "fence_s": 600,
                    "prerequisites": "public Check", "priority": 99}
        text = text.replace(TYPED, TYPED + "\n" + typed(800, issued=now, schedule=schedule) + "\n", 1)
        current = json.loads(gen_current.render(text))
        for observed in (now, now + 5 * 3600):
            with self.subTest(observed=observed):
                result = legal_gaps.render(text, current, observed)
                self.assertRegex(result, r"768 .* \| 2026-12-06T08:01:50-08:00 \|")
                self.assertIn("800 arm | 2026-12-06T08:01:50-08:00", result)
                self.assertNotIn("800 arm 2026-12-06T04:31:00-08:00", result)

    def test_expiry_ends_start_authority_but_not_a_possible_fence(self):
        now = epoch("10:15:00")
        schedule = {"windows": [["2026-12-07T10:00:00-08:00", "2026-12-07T10:10:00-08:00"]],
                    "ready_at": "2026-12-07T09:55:00-08:00", "fence_s": 1200,
                    "prerequisites": "public Check", "priority": 1}
        text = TYPED + typed(501, expires=int(epoch("10:05:00")), schedule=schedule) + LEGACY
        current = json.loads(gen_current.render(text))
        result = legal_gaps.render(text, current, now)
        self.assertNotIn("501 arm |", result)
        self.assertIn("2026-12-07T10:15:00-08:00 to 2026-12-07T10:24:59-08:00 | UNRESOLVED", result)

    def test_item_table_and_gap_candidates_share_active_fence_bounds(self):
        now = epoch("00:00:00")
        schedule = {"windows": [["2026-12-07T00:30:00-08:00", "2026-12-07T08:00:00-08:00"]],
                    "ready_at": "2026-12-07T00:00:00-08:00", "fence_s": 1800,
                    "prerequisites": "public Check", "priority": 1}
        pointer = ("```pointer\nowner: magistrate\narmed: synthetic-A\nhost: mbp\n"
                   "t0: 2026-12-07T01:00:00-08:00\nlatest_end: 2026-12-07T06:00:00-08:00\n"
                   "wait: result_json_exists\ndeadline: 2026-12-07T06:10:00-08:00\n"
                   "on_early_or_refused: read public Check\nnext_observable: synthetic close\n```\n\n")
        text = TYPED + "\n" + typed(502, issued=now, pointer=pointer) + "\n" + typed(501, issued=now, schedule=schedule) + "\n" + LEGACY
        current = json.loads(gen_current.render(text))
        before = legal_gaps.render(text, current, now)
        self.assertIn("501 arm 2026-12-07T00:30:00-08:00 to 2026-12-07T00:30:00-08:00", before)
        self.assertIn("501 arm | 2026-12-07T00:30:00-08:00 | 2026-12-07T01:00:00-08:00", before)
        for clock in ("03:00:00", "06:00:00"):
            during = legal_gaps.render(text, current, epoch(clock))
            self.assertIn("501 arm | UNKNOWN | UNKNOWN |", during)
            self.assertNotIn("501 arm 2026-12-07T", during)

    def test_item_769_and_filler_boundary_from_public_snapshot(self):
        text = show(SNAPSHOT, "RUN_STATE.md")
        current = json.loads(show(SNAPSHOT, "docs/process/CURRENT.json"))
        self.assertEqual(current["source_item"], "769")
        lines = legal_gaps.render(text, current, NOW)
        self.assertIn("769 N1 S0 | 2026-12-07T02:35:00-08:00 | 2026-12-07T13:42:50-08:00", lines)
        self.assertIn("conditional: filler Check or recorded bypass", lines)
        self.assertIn("2026-12-07T13:15:00-08:00 band: start by 2026-12-07T09:43:10-08:00", lines)
        self.assertTrue(legal_gaps.filler_fits(epoch("09:43:10"), epoch("13:15:00"), 12710))
        self.assertFalse(legal_gaps.filler_fits(epoch("09:43:11"), epoch("13:15:00"), 12710))
        self.assertIn("739 | UNKNOWN | UNKNOWN | COMPLETE in a later public Check", lines)
        self.assertIn("761 | UNKNOWN | UNKNOWN | NO MBP ACTION", lines)
        rows, _ = legal_gaps.read_items(text, current, NOW)
        candidates = {p.item for g in legal_gaps.gaps(rows, current["armed"], NOW, NOW + 7 * 86400)
                      for p, _, _ in g.candidates}
        self.assertFalse({739, 761, 769} & candidates)

    def test_explicit_schedule_can_take_gap_only_with_public_readiness(self):
        first, last = "2026-12-07T10:00:00-08:00", "2026-12-07T10:10:00-08:00"
        schedule = {"windows": [[first, last]], "ready_at": "2026-12-06T22:59:00-08:00", "fence_s": 1200,
                    "prerequisites": "Check posted", "priority": 1}
        text = ("<!-- RUN_STATE TYPED ITEMS: newest first. Add with scripts/run_state_add.py; never edit by hand. -->\n"
                + typed(504, expires=int(NOW), schedule=schedule)
                + typed(503, "DRAFT", schedule=schedule) + typed(502, schedule=schedule) + typed(501)
                + "<!-- RUN_STATE LEGACY ITEMS below: prose, not typed; cutover 501 -->\n")
        current = json.loads(gen_current.render(text))
        rows, _ = legal_gaps.read_items(text, current, NOW)
        self.assertEqual([row.number for row in rows], [502, 501])
        self.assertIn("UNKNOWN", rows[1].note)
        [gap] = list(legal_gaps.gaps(rows, None, NOW, NOW + 7 * 86400))
        self.assertEqual([(p.item, lo, hi) for p, lo, hi in gap.candidates],
                         [(502, epoch("10:00:00"), epoch("10:10:00"))])
        with self.assertRaisesRegex(ValueError, "does not match"):
            legal_gaps.render(text, dict(current, open_items=[]), NOW)

    def test_conditional_blocker_only_affects_reachable_gaps(self):
        morning = legal_gaps.Plan(10, "warmup", ((epoch("10:00:00"), epoch("10:05:00")),), 900,
                                  None, "Check absent", 1, math.inf)
        before = legal_gaps.Plan(11, "desk", ((epoch("09:30:00"), epoch("10:04:00")),), 600,
                                 epoch("09:30:00"), "ready", 2, math.inf)
        after = replace(before, item=12, windows=((epoch("10:20:00"), epoch("11:00:00")),))
        rows = [legal_gaps.ItemRow(plan.item, (plan,)) for plan in (morning, before, after)]
        gaps = list(legal_gaps.gaps(rows, None, epoch("09:00:00"), epoch("12:00:00")))
        self.assertEqual([(g.start, g.end, g.unresolved) for g in gaps],
                         [(epoch("09:00:00"), epoch("10:00:00"), False),
                          (epoch("10:00:00"), epoch("10:20:00"), True),
                          (epoch("10:20:00"), epoch("12:00:00"), False)])
        self.assertEqual(gaps[0].candidates, ((before, epoch("09:30:00"), epoch("09:50:00")),))
        self.assertEqual(gaps[1].candidates, ())
        self.assertEqual(gaps[2].candidates, ((after, epoch("10:20:00"), epoch("11:00:00")),))

    def test_issued_priority_and_active_fence_bound_candidates(self):
        starts = ((epoch("10:00:00"), epoch("11:00:00")),)
        high = legal_gaps.Plan(10, "priority", starts, 600, epoch("10:00:00"), "ready", 1, math.inf)
        low = replace(high, item=11, priority=2, ready_at=epoch("09:00:00"),
                      windows=((epoch("09:00:00"), epoch("11:00:00")),))
        rows = [legal_gaps.ItemRow(plan.item, (plan,)) for plan in (high, low)]
        [gap] = list(legal_gaps.gaps(rows, None, epoch("09:00:00"), epoch("12:00:00")))
        self.assertEqual(gap.candidates, ((low, epoch("09:00:00"), epoch("09:50:00")),
                                          (high, epoch("10:00:00"), epoch("11:00:00"))))
        current_arm = {"t0_epoch_s": epoch("08:00:00"), "latest_end_epoch_s": epoch("10:15:00")}
        [gap] = list(legal_gaps.gaps(rows, current_arm, epoch("09:00:00"), epoch("12:00:00")))
        self.assertEqual(gap.start, epoch("10:15:00"))
        self.assertTrue(gap.unresolved)
        self.assertFalse(gap.candidates)


class CheckTimingTests(unittest.TestCase):
    def test_one_embedded_check_does_not_replace_weekly_occupancy(self):
        text = show(SNAPSHOT, "RUN_STATE.md")
        first_row = "\n".join(AUDIT.read_text().splitlines()[:2])
        partial, count = re.subn(r"(?m)^662\. \*\*", lambda m: f"```check-timing\n{first_row}\n```\n\n{m[0]}", text, count=1)
        self.assertEqual(count, 1)
        end = runstate.parse_time("2026-12-06T22:35:00-08:00")
        baseline = report.Inputs(end - 7 * 86400, end, [], None, None, runstate.read(text), {})
        before, _ = report.build(baseline)
        after, summary = report.build(replace(baseline, checks=pipeline_time_report.public_checks(partial)))
        self.assertEqual([row for row in before.splitlines() if row.startswith(("| Armed session", "| Idle"))],
                         [row for row in after.splitlines() if row.startswith(("| Armed session", "| Idle"))])
        self.assertIn("Partial Check coverage", after)
        self.assertIn("0.47 h observed armed", "\n".join(summary))

    def test_replay_rejects_unapproved_path_before_reading(self):
        path = ROOT / "docs" / "registrations" / "synthetic-canary.csv"
        args = SimpleNamespace(end="2026-12-06T22:35:00-08:00", days=7, run_state=None,
                               check_boundaries=path, repo="fixture", run_limit=1, ledger=None)
        with patch.object(Path, "read_text", side_effect=AssertionError("unexpected read")) as read:
            with self.assertRaisesRegex(ValueError, "public timing fixture"):
                pipeline_time_report.gather(args, runner=lambda *a, **kw: (0, "[]", ""))
        read.assert_not_called()

    def test_replay_rejects_symlink_and_invalid_header_before_reading_body(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            fixtures = root / "tests" / "fixtures"
            fixtures.mkdir(parents=True)
            public = fixtures / "pipeline_time_local.csv"
            public.symlink_to(root / "synthetic-canary.csv")
            with patch.object(pipeline_time_report, "REPO", root), patch.object(pipeline_time_report.os, "open") as open_file:
                with self.assertRaisesRegex(ValueError, "public timing fixture"):
                    pipeline_time_report.replay_checks(public)
                open_file.assert_not_called()
            public.unlink()
            with patch.object(pipeline_time_report, "REPO", root):
                for body in (b"synthetic body\n", b"\xff\n"):
                    with self.subTest(body=body):
                        public.write_bytes(b"unsupported_column\n" + body)
                        with self.assertRaisesRegex(ValueError, "invalid Check boundary columns"):
                            pipeline_time_report.replay_checks(public)

    def test_audit_week_through_weekly_report_entry_point(self):
        text = show(SNAPSHOT, "RUN_STATE.md")
        with tempfile.TemporaryDirectory() as temp:
            run_state = Path(temp) / "RUN_STATE.md"
            run_state.write_text(text)
            args = SimpleNamespace(end="2026-12-06T22:35:00-08:00", days=7, run_state=run_state,
                                   check_boundaries=AUDIT, complete_check_replay=True, repo="fixture", run_limit=1,
                                   ledger=Path(temp) / "empty.jsonl")
            inputs = pipeline_time_report.gather(args, runner=lambda *a, **kw: (0, "[]", ""))
        checks = inputs.checks
        self.assertEqual((len(checks), checks[0].item, checks[-1].item), (59, "663", "768"))
        self.assertEqual([check.item for check in checks if check.approximate], ["758", "760"])
        seconds, priority_count, unknown, _, _, _ = report.check_metrics(checks, inputs.start, inputs.end)
        self.assertEqual(seconds, 348720)
        self.assertLessEqual(abs(seconds / 3600 - 96.8), 0.2)
        self.assertEqual((priority_count, unknown), (0, 0))
        markdown, summary = report.build(inputs)
        self.assertIn("96.87 h armed", "\n".join(summary))
        self.assertIn("Approximate starts: Check items 758, 760.", markdown)

    def test_weekly_metrics_preserve_unknown_per_pin(self):
        start, end = epoch("09:00:00"), epoch("13:00:00")
        note = "```check-timing\ncheck_item,armed_at,closed_at,pin,priority,completed,lawful_at,band_wait_s\n" \
               "502,2026-12-07T10:00:00-08:00,2026-12-07T11:00:00-08:00,pinA,true,true," \
               "2026-12-07T09:45:00-08:00,1800\n```\n"
        checks = pipeline_time_report.public_checks("502. **Check.**\n\n" + note)
        checks += [report.CheckBoundary("503", epoch("11:00:00"), epoch("12:00:00"), pin="pinB")]
        seconds, completed, unknown, delays, _, band_wait = report.check_metrics(checks, start, end)
        self.assertEqual(seconds, 7200)
        self.assertEqual((completed, unknown, delays), (1, 1, [900]))
        self.assertEqual(band_wait, {"pinA": (1800, 0), "pinB": (None, 1)})
        fake = "502. **Check.**\n\n~~~~\n" + note + "~~~~\n"
        self.assertIsNone(pipeline_time_report.public_checks(fake))
        with self.assertRaisesRegex(ValueError, "one row for item"):
            pipeline_time_report.public_checks("503. **Check.**\n\n" + note)


if __name__ == "__main__":
    unittest.main()
