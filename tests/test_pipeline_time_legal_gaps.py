"""Public schedule calculations and the timing-only WP6 audit replay."""
from __future__ import annotations

from dataclasses import replace
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

from joulewise.pipeline_time import report, runstate
from scripts import gen_current, legal_gaps, pipeline_time_report
from scripts.run_state_items import SCHEMA, canonical

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "2ab3a09db"
AUDIT = ROOT / "tests" / "fixtures" / "pipeline_time_audit_2026_12_06.csv"
NOW = runstate.parse_time("2026-12-06T23:00:00-08:00")


def epoch(value):
    return runstate.parse_time(f"2026-12-07T{value}-08:00")


def show(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT, text=True)


def typed(number, status="ISSUED", *, expires=None, schedule=None):
    header = canonical({"schema": SCHEMA, "number": number, "owner": "magistrate", "status": status,
                        "issued_epoch_s": int(NOW - 3600), "expires_epoch_s": expires, "supersedes": [], "sets": []})
    text = f"{number}. **Lead, public timing example.**\n\n```item\n{header}\n```\n"
    if schedule is not None:
        text += f"\n```schedule\n{json.dumps(schedule)}\n```\n"
    return text


class LegalGapsTests(unittest.TestCase):
    def test_item_769_and_filler_boundary_from_public_snapshot(self):
        text = show(SNAPSHOT, "RUN_STATE.md")
        current = json.loads(show(SNAPSHOT, "docs/process/CURRENT.json"))
        self.assertEqual(current["source_item"], "769")
        lines = legal_gaps.render(text, current, NOW)
        self.assertIn("769 N1 S0 | 2026-12-07T02:35:00-08:00 | 2026-12-07T05:37:50-08:00", lines)
        self.assertIn("conditional: filler Check or recorded bypass", lines)
        self.assertIn("2026-12-07T13:15:00-08:00 band: start by 2026-12-07T09:43:10-08:00", lines)
        self.assertTrue(legal_gaps.filler_fits(epoch("09:43:10"), epoch("13:15:00"), 12710))
        self.assertFalse(legal_gaps.filler_fits(epoch("09:43:11"), epoch("13:15:00"), 12710))
        self.assertIn("739 | UNKNOWN | UNKNOWN | UNKNOWN | COMPLETE in a later public Check", lines)
        self.assertIn("761 | UNKNOWN | UNKNOWN | UNKNOWN | NO MBP ACTION", lines)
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
    def test_audit_week_through_weekly_report_entry_point(self):
        text = show(SNAPSHOT, "RUN_STATE.md")
        with tempfile.TemporaryDirectory() as temp:
            run_state = Path(temp) / "RUN_STATE.md"
            run_state.write_text(text)
            args = SimpleNamespace(end="2026-12-06T22:35:00-08:00", days=7, run_state=run_state,
                                   check_boundaries=AUDIT, repo="fixture", run_limit=1,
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
