"""Alarm dedupe, delivery channels, the watcher's one-poll flow, and the weekly report. No network, no live process."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import select
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from scripts.air import pipeline_seat
from tests.git_fixture import init_git_fixture

from joulewise.pipeline_time import alarms, detect, report, runstate, sources
from joulewise.pipeline_time.alarms import Alarm
from scripts import pipeline_watch
from tests.test_pipeline_time_detect import ARM_PENDING, HEADER, POINTER_ARMED, at, current_pointer, item

HOUR = 3600.0


def alarm(key="k1", severity="alarm", repeat=True):
    return Alarm(key, "CODE", severity, "summary text", detail="detail", repeat=repeat)


def kinds(actions):
    return [(a.kind, a.key, a.issue) for a in actions]


class PlanTests(unittest.TestCase):
    def test_new_alarm_raises_once_then_repeats_on_schedule(self):
        state = {}
        self.assertEqual(kinds(alarms.plan([alarm()], state, 0.0)), [("raise", "k1", True)])
        self.assertEqual(kinds(alarms.plan([alarm()], state, 0.5 * HOUR)), [("quiet", "k1", False)])
        self.assertEqual(kinds(alarms.plan([alarm()], state, 1.0 * HOUR)), [("repeat", "k1", False)])
        self.assertEqual(kinds(alarms.plan([alarm()], state, 5.0 * HOUR)), [("repeat", "k1", False)])
        self.assertEqual(kinds(alarms.plan([alarm()], state, 5.5 * HOUR)), [("quiet", "k1", False)])
        self.assertEqual(kinds(alarms.plan([alarm()], state, 6.0 * HOUR)), [("repeat", "k1", True)])
        self.assertEqual(kinds(alarms.plan([alarm()], state, 6.5 * HOUR)), [("quiet", "k1", False)])

    def test_issue_posts_at_most_once_per_six_hours_per_key(self):
        state, posts = {}, 0
        for step in range(0, 49):  # 24 h of 30-min polls
            posts += sum(1 for a in alarms.plan([alarm()], state, step * 0.5 * HOUR) if a.issue)
        self.assertEqual(posts, 5)  # 0, 6, 12, 18, 24 h

    def test_warn_never_uses_issues_and_repeats_every_six_hours(self):
        state = {}
        self.assertEqual(kinds(alarms.plan([alarm(severity="warn")], state, 0.0)), [("raise", "k1", False)])
        self.assertEqual(kinds(alarms.plan([alarm(severity="warn")], state, 2 * HOUR)), [("quiet", "k1", False)])
        self.assertEqual(kinds(alarms.plan([alarm(severity="warn")], state, 6 * HOUR)), [("repeat", "k1", False)])

    def test_resolve_and_flap_suppression(self):
        state = {}
        alarms.plan([alarm()], state, 0.0)
        state["alarms"]["k1"]["issue"] = 12
        self.assertEqual(kinds(alarms.plan([], state, 0.2 * HOUR)), [("resolve", "k1", True)])
        self.assertEqual(alarms.plan([], state, 0.3 * HOUR), [])
        # Back within the repeat interval: active again, nothing posted.
        self.assertEqual(kinds(alarms.plan([alarm()], state, 0.4 * HOUR)), [("quiet", "k1", False)])
        self.assertEqual(kinds(alarms.plan([alarm()], state, 1.0 * HOUR)), [("repeat", "k1", False)])

    def test_once_alarm_never_repeats(self):
        state = {}
        self.assertEqual(kinds(alarms.plan([alarm(repeat=False)], state, 0.0)), [("raise", "k1", True)])
        for t in (2 * HOUR, 7 * HOUR, 30 * HOUR):
            self.assertEqual(kinds(alarms.plan([alarm(repeat=False)], state, t)), [("quiet", "k1", False)])

    def test_resolved_records_are_pruned_after_a_week(self):
        state = {}
        alarms.plan([alarm()], state, 0.0)
        alarms.plan([], state, 1.0)
        alarms.plan([], state, 8 * 86400)
        self.assertEqual(state["alarms"], {})

    def test_state_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s" / "state.json"
            self.assertEqual(alarms.load_state(path), {"alarms": {}})
            alarms.save_state(path, {"alarms": {"a": {"active": True}}})
            self.assertEqual(alarms.load_state(path)["alarms"]["a"]["active"], True)
            path.write_text("garbage")
            self.assertEqual(alarms.load_state(path), {"alarms": {}})

    def test_december_6_deadline_replay(self):
        from joulewise.pipeline_time.sources import parse_current_pointer

        first = parse_current_pointer(current_pointer(deadline=at("2026-12-06 04:30:00")))
        second = parse_current_pointer(current_pointer("769", at("2026-12-06 22:37:10")))
        third = parse_current_pointer(current_pointer("770", at("2026-12-07 10:40:00")))
        polls = [
            ("04:30:00", first),
            ("04:35:00", first),
            ("04:35:01", first),
            ("08:47:00", first),
            ("08:48:10", second),
            ("22:42:10", second),
            ("22:42:11", second),
            ("23:00:00", second),
            ("23:17:11", third),
            ("23:59:59", third),
        ]
        state = {}
        raised, resolved = [], []
        for stamp, pointer in polls:
            now = at(f"2026-12-06 {stamp}")
            snap = detect.Snapshot(now, current_pointer=pointer)
            actions = alarms.plan(detect.pointer_overdue(snap), state, now)
            raised.extend((stamp, action.key) for action in actions if action.kind == "raise")
            resolved.extend((stamp, action.key) for action in actions if action.kind == "resolve")
            if stamp == "08:47:00":
                self.assertEqual(raised, [("04:35:01", "pointer_overdue:768")])
        self.assertEqual(raised, [("04:35:01", "pointer_overdue:768"), ("22:42:11", "pointer_overdue:769")])
        self.assertEqual(resolved, [("08:48:10", "pointer_overdue:768"), ("23:17:11", "pointer_overdue:769")])


class Recorder:
    def __init__(self, replies=()):
        self.calls = []
        self.replies = list(replies)

    def __call__(self, argv, timeout=60, input_text=None):
        self.calls.append(list(argv))
        for match, reply in self.replies:
            if all(token in argv for token in match):
                return reply
        return (0, "", "")


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.jsonl = Path(self.tmp.name) / "ledger" / "alarms.jsonl"
        self.jsonl.parent.mkdir()

    def lines(self):
        return [json.loads(line) for line in self.jsonl.read_text().splitlines()]

    def test_raise_goes_to_every_channel(self):
        runner = Recorder([(["issue", "create"], (0, "https://github.com/o/r/issues/77\n", ""))])
        state = {}
        actions = alarms.plan([alarm()], state, 100.0)
        log = alarms.deliver(actions, 100.0, self.jsonl, {}, issues=alarms.IssueChannel("o/r", runner=runner),
                             runner=runner, host="air")
        self.assertEqual(self.lines()[0]["event"], "raise")
        self.assertEqual(self.lines()[0]["key"], "k1")
        osa = [c for c in runner.calls if c[0] == "/usr/bin/osascript"]
        self.assertEqual(len(osa), 1)
        self.assertIn("display notification", osa[0][2])
        create = [c for c in runner.calls if c[:3] == ["gh", "issue", "create"]][0]
        self.assertIn("pipeline-alarm", create)
        self.assertIn("pipeline-alarm-key: k1", create[create.index("--body") + 1])
        self.assertEqual(state["alarms"]["k1"]["issue"], 77)
        self.assertTrue(all("ok" in line for line in log))

    def test_existing_open_issue_is_reused_by_marker(self):
        listing = json.dumps([{"number": 5, "body": "x\n<!-- pipeline-alarm-key: k1 -->\n"}])
        runner = Recorder([(["issue", "list"], (0, listing, ""))])
        state = {}
        alarms.deliver(alarms.plan([alarm()], state, 0.0), 0.0, self.jsonl, {},
                       issues=alarms.IssueChannel("o/r", runner=runner), runner=runner)
        self.assertTrue(any(c[:4] == ["gh", "issue", "comment", "5"] for c in runner.calls))
        self.assertFalse(any(c[:3] == ["gh", "issue", "create"] for c in runner.calls))

    def test_resolve_closes_the_issue_and_logs(self):
        runner = Recorder()
        state = {}
        alarms.plan([alarm()], state, 0.0)
        state["alarms"]["k1"]["issue"] = 9
        alarms.deliver(alarms.plan([], state, 60.0), 60.0, self.jsonl, {},
                       issues=alarms.IssueChannel("o/r", runner=runner), runner=runner)
        self.assertTrue(any(c[:4] == ["gh", "issue", "close", "9"] for c in runner.calls))
        self.assertEqual(self.lines()[-1]["event"], "resolve")
        self.assertIsNone(state["alarms"]["k1"]["issue"])

    def test_channels_can_be_disabled_and_mail_is_optional(self):
        runner = Recorder()
        alarms.deliver(alarms.plan([alarm()], {}, 0.0), 0.0, self.jsonl,
                       {"notification": False, "issue": False, "mail_cmd": ["/opt/mailer", "--to", "lead"]},
                       issues=alarms.IssueChannel("o/r", runner=runner), runner=runner)
        self.assertEqual([c[0] for c in runner.calls], ["/opt/mailer"])

    def test_applescript_quoting(self):
        self.assertEqual(alarms.applescript_quote('a "b" \\ c'), '"a \\"b\\" \\\\ c"')


class WatchOnceTests(unittest.TestCase):
    """scripts/pipeline_watch.py once, offline, with a recording runner standing in for every tool."""

    def run_once(self, tmp, now, run_state, dry_run=False, pointer=None):
        path = Path(tmp) / "RUN_STATE.md"
        path.write_text(run_state)
        args = argparse.Namespace(now=now, state_dir=str(Path(tmp) / "state"), ledger_dir=str(Path(tmp) / "ledger"),
                                  run_state=str(path), offline=True, dry_run=dry_run, current_pointer=pointer)
        runner = Recorder([(["/bin/ps"], (0, "", "")),
                           (["issue", "create"], (0, "https://github.com/o/r/issues/3\n", ""))])
        config = dict(detect.DEFAULT_CONFIG, channels={}, profile={"use_sample": False})
        with contextlib.redirect_stdout(io.StringIO()):
            pipeline_watch.once(args, config, runner=runner)
        return runner

    def test_poll_alarms_once_then_stays_quiet(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ledger").mkdir()
            first = self.run_once(tmp, at("2026-11-13 19:40"), ARM_PENDING)
            self.assertTrue(any(c[:3] == ["gh", "issue", "create"] for c in first.calls))
            jsonl = (Path(tmp) / "ledger" / "alarms.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(line)["code"] for line in jsonl], ["ARM_MISSING"])
            second = self.run_once(tmp, at("2026-11-13 19:42"), ARM_PENDING)
            self.assertFalse(any(c[:2] == ["gh", "issue"] for c in second.calls))
            heartbeat = json.loads((Path(tmp) / "ledger" / "watch-heartbeat.json").read_text())
            self.assertIn("arm_missing:309", heartbeat["active_alarms"])
            self.assertFalse(any("ssh" in c for c in first.calls + second.calls))

    def test_dry_run_sends_and_saves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ledger").mkdir()
            runner = self.run_once(tmp, at("2026-11-13 19:40"), ARM_PENDING, dry_run=True)
            self.assertEqual([c[0] for c in runner.calls], ["/bin/ps"])
            self.assertFalse((Path(tmp) / "state" / "state.json").exists())
            self.assertFalse((Path(tmp) / "ledger" / "alarms.jsonl").exists())

    def test_air_delivers_pointer_once_locally(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ledger"
            ledger.mkdir()
            pointer = Path(tmp) / "CURRENT.json"
            pointer.write_text(current_pointer(deadline=at("2026-12-06 04:30:00")))
            first = self.run_once(tmp, at("2026-12-06 04:35:01"), HEADER, pointer=pointer)
            repeat = self.run_once(tmp, at("2026-12-06 08:47:00"), HEADER, pointer=pointer)
            self.assertIn("/usr/bin/osascript", [call[0] for call in first.calls])
            self.assertEqual([call[0] for call in repeat.calls], ["/bin/ps"])
            self.assertFalse(any(call[0] == "gh" for call in first.calls))
            self.assertEqual([json.loads(line)["code"] for line in (ledger / "alarms.jsonl").read_text().splitlines()],
                             ["POINTER_OVERDUE"])

    def test_air_suppresses_pointer_superseded_during_directive_lookup(self):
        from joulewise.pipeline_time.sources import CURRENT_PATH, POINTER_REF, PRIVATE_REF

        now = at("2026-12-06 04:35:01")
        main = current_pointer("701", now - 600)
        fetched = {}
        calls = []

        def runner(argv, timeout, input_text=None):
            if "fetch" in argv:
                ref = argv[-1].rsplit(":", 1)[-1]
                fetched[ref] = main
                calls.append(ref)
                return 0, "", ""
            if f"{PRIVATE_REF}:RUN_STATE.md" in argv:
                return 0, HEADER, ""
            if argv[:3] == ["gh", "issue", "list"]:
                publish_successor()
                return 0, "[]", ""
            if argv[:3] == ["gh", "run", "list"]:
                return 0, "[]", ""
            if f"{POINTER_REF}:{CURRENT_PATH}" in argv:
                return 0, fetched[POINTER_REF], ""
            if f"{PRIVATE_REF}:{CURRENT_PATH}" in argv:
                return 0, fetched[PRIVATE_REF], ""
            self.assertEqual(argv[0], "/bin/ps")
            return 0, "", ""

        def publish_successor():
            nonlocal main
            main = current_pointer("702", now + 3600)
            calls.append("successor published")

        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            ledger = Path(tmp) / "ledger"
            ledger.mkdir()
            args = argparse.Namespace(now=now, state_dir=str(Path(tmp) / "state"), ledger_dir=str(ledger),
                                      run_state=None, offline=False, dry_run=False)
            self.assertEqual(pipeline_watch.once(args, detect.DEFAULT_CONFIG, runner=runner), 0)
            self.assertFalse((ledger / "alarms.jsonl").exists())
        self.assertEqual(calls, [PRIVATE_REF, "successor published", POINTER_REF])

    def test_air_delivers_the_checked_pointer_before_slow_profiling(self):
        now = at("2026-12-06 04:35:01")
        pointer = detect.CurrentPointer("768", at("2026-12-06 04:30:00"))
        snap = detect.Snapshot(now, processes=[], current_pointer=pointer)
        found = [Alarm("job:1", "LOCAL_JOB_OVER", "warn", "fixture job", profile_pid=1),
                 *detect.pointer_overdue(snap)]
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            ledger = Path(tmp) / "ledger"
            ledger.mkdir()
            args = argparse.Namespace(now=now, state_dir=str(Path(tmp) / "state"), ledger_dir=str(ledger),
                                      run_state=None, offline=False, dry_run=False)

            def profile(*args, **kwargs):
                events = (ledger / "alarms.jsonl").read_text().splitlines()
                self.assertEqual([json.loads(line)["code"] for line in events], ["POINTER_OVERDUE"])

            with mock.patch.object(pipeline_watch.sources, "gather", return_value=snap), \
                    mock.patch.object(detect, "run_all", return_value=found), \
                    mock.patch.object(pipeline_watch.sources, "capture_profile", side_effect=profile) as captured:
                self.assertEqual(pipeline_watch.once(args, detect.DEFAULT_CONFIG, runner=Recorder()), 0)
            captured.assert_called_once()


class PointerWorkflowTests(unittest.TestCase):
    def test_workflow_reuses_issue_marker_across_runs_and_resolves_a_successor(self):
        listing = []
        writes = []
        other = {"number": 7, "body": "<!-- pipeline-alarm-key: arm_missing:768 -->", "state": "open"}
        main_pointer = current_pointer(deadline=at("2026-12-06 04:30:00"))

        def runner(argv, timeout):
            self.assertEqual(argv[0], "gh")
            self.assertGreater(timeout, 0)
            if "repos/o/r/contents/docs/process/CURRENT.json" in argv:
                self.assertIn("ref=main", argv)
                return 0, main_pointer, ""
            if argv[1] == "api":
                self.assertIn("--paginate", argv)
                self.assertIn("labels=pipeline-alarm", argv)
                return 0, json.dumps([[other], listing]), ""
            if argv[1:3] == ["issue", "create"]:
                body = argv[argv.index("--body") + 1]
                self.assertIn("pipeline-alarm", argv)
                self.assertIn("<!-- pipeline-alarm-key: pointer_overdue:768 -->", body)
                listing.append({"number": 33, "body": body, "state": "open"})
                writes.append("create")
                return 0, "https://github.com/o/r/issues/33", ""
            self.assertEqual(argv[1:4], ["issue", "close", "33"])
            listing[0]["state"] = "closed"
            writes.append("close")
            return 0, "", ""

        with contextlib.redirect_stdout(io.StringIO()):
            argv = ["pointer-deadline", "--repo", "o/r"]
            with mock.patch.object(pipeline_watch.time, "time", return_value=at("2026-12-06 04:35:00")):
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
                self.assertEqual(writes, [])
            with mock.patch.object(pipeline_watch.time, "time", return_value=at("2026-12-06 04:35:01")):
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
                self.assertEqual(writes, ["create"])
                listing[0]["state"] = "closed"  # A manual close does not repeat the delivery.
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
                self.assertEqual(writes, ["create"])
                listing[0]["state"] = "open"
                main_pointer = current_pointer("769", at("2026-12-06 22:37:10"))
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
                self.assertEqual(writes, ["create", "close"])

    def test_listing_failure_does_not_risk_a_duplicate(self):
        for reply in ((1, "", "unavailable"), (0, "invalid JSON", ""), (0, "{}", "")):
            runner = Recorder([(["api"], reply)])
            channel = alarms.IssueChannel("o/r", runner=runner)
            self.assertFalse(channel.sync_pointer(lambda: self.fail("observed main after a failed issue lookup")))
            self.assertEqual(len(runner.calls), 1)

    def test_hosted_poll_reads_successor_after_checkout_and_issue_lookup(self):
        now = at("2026-12-06 04:35:01")
        old = current_pointer("701", now - 600)
        successor = current_pointer("702", now + 3600)
        calls = []
        live = old

        def runner(argv, timeout):
            nonlocal live
            if "--paginate" in argv:
                calls.append("issue lookup")
                live = successor
                return 0, "[[]]", ""
            if "repos/o/r/contents/docs/process/CURRENT.json" in argv:
                self.assertIn("ref=main", argv)
                calls.append("fresh main")
                return 0, live, ""
            self.fail(f"unexpected issue write: {argv}")

        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), contextlib.redirect_stdout(io.StringIO()) as out:
            stale = Path("docs/process/CURRENT.json")
            stale.parent.mkdir(parents=True)
            stale.write_text(old)
            with mock.patch.object(pipeline_watch.time, "time", return_value=now):
                self.assertEqual(pipeline_watch.main(["pointer-deadline", "--repo", "o/r"], runner=runner), 0)
            self.assertEqual(out.getvalue(), "")
        self.assertEqual(calls, ["issue lookup", "fresh main"])


class SeatReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.internal = self.root / "internal"
        self.volume = self.root / "external"

    def event_rows(self):
        with contextlib.closing(sqlite3.connect(self.internal / pipeline_seat.DATABASE)) as db:
            return db.execute("SELECT * FROM events ORDER BY rowid").fetchall()

    def record(self, generation="a", pid=41):
        log = self.volume / "sol" / "seat.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        offset = pipeline_seat.mark_launch(log, generation)
        pipeline_seat.start_record(self.internal, "sol", generation, pid, "old-start", self.volume, log, offset)
        return log

    def wait_for(self, ready):
        end = time.monotonic() + 6
        while not ready():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.03)

    def launch_row(self):
        with contextlib.closing(sqlite3.connect(self.internal / pipeline_seat.DATABASE)) as db:
            return db.execute("SELECT generation, pid, exit_code FROM launches").fetchone()

    def test_november_24_unplug_runs_from_internal_copy_on_first_poll(self):
        self.record()
        for name in ("checkout", "ledger"):
            (self.volume / name).mkdir(parents=True)
        self.assertFalse(pipeline_seat.volume_mounted(self.volume))
        real_stat = Path.stat

        def mount_stat(path, *args, **kwargs):
            info = real_stat(path, *args, **kwargs)
            if path == self.volume:
                return SimpleNamespace(st_dev=info.st_dev + 1, st_ino=info.st_ino)
            return info

        with mock.patch.object(Path, "stat", autospec=True, side_effect=mount_stat):
            self.assertTrue(pipeline_seat.volume_mounted(self.volume))
            pipeline_seat.poll(self.internal, 0, start=lambda _: "old-start")
            self.assertEqual(self.event_rows(), [])
        self.volume.rename(self.root / "detached")
        self.assertFalse(pipeline_seat.volume_mounted(self.volume))
        self.assertFalse((self.volume / "checkout").exists())
        self.assertFalse((self.volume / "ledger").exists())
        installed = self.internal / "pipeline-seat.py"
        shutil.copyfile(pipeline_seat.__file__, installed)
        argv = [sys.executable, "-IB", str(installed), "--state-dir", str(self.internal), "poll"]
        detached_at = time.time()
        # The 120-second watcher can hold this lock while a fetch is in flight.
        with pipeline_watch.single_instance(self.internal / "watch.lock") as acquired:
            self.assertTrue(acquired)
            subprocess.run(argv, cwd=self.internal, check=True, timeout=15, capture_output=True)
            [(kind, seat, generation, stamp)] = self.event_rows()
            self.assertEqual((kind, seat, generation), ("PAUSED", "sol", "a"))
            self.assertLessEqual(0, stamp - detached_at)
            self.assertLessEqual(stamp - detached_at, 180)
            subprocess.run(argv, cwd=self.internal, check=True, timeout=15, capture_output=True)
        self.assertEqual(self.event_rows(), [("PAUSED", "sol", "a", stamp)])

    def test_december_5_wrong_path_refuses_and_leaves_one_event(self):
        with mock.patch.object(pipeline_seat.time, "time", return_value=10), \
                contextlib.redirect_stderr(io.StringIO()) as output:
            status = pipeline_seat.main(["--state-dir", str(self.internal), "launch", "--volume", str(self.volume),
                                         str(self.volume / "not-executable"), str(self.volume / "sol")])
        self.assertEqual(status, 2)
        self.assertIn("launcher is not an executable file", output.getvalue())
        self.assertFalse(self.volume.exists())
        pipeline_seat.poll(self.internal, 60)
        pipeline_seat.poll(self.internal, 120)
        [(kind, seat, _, stamp)] = self.event_rows()
        self.assertEqual((kind, seat, stamp), ("LAUNCH_FAILED", "sol", 10))

    def test_supervised_seat_unplug_return_code_is_not_an_exit_marker(self):
        launcher = self.root / "fake-seat"
        launcher.write_text("""#!/bin/sh
remaining=160
while [ -d "$1" ] && [ "$remaining" -gt 0 ]; do
    sleep .05
    remaining=$((remaining - 1))
done
printf 'EXIT rc=1\n' >> "$1/seat.log"
rc=$?
printf '%s\n' "$rc" > "$2"
exit "$rc"
""")
        launcher.chmod(0o700)
        seat_dir = self.volume / "sol"
        seat_dir.mkdir(parents=True)
        (seat_dir / "seat.log").write_text("EXIT rc=0 old generation\n")
        status = self.root / "attempted-exit"
        argv = [sys.executable, "-IB", pipeline_seat.__file__, "--state-dir", str(self.internal), "launch",
                "--volume", str(self.volume), str(launcher), str(seat_dir), str(status)]
        subprocess.run(argv, check=True, timeout=20, capture_output=True)
        pipeline_seat.poll(self.internal, 0, mounted=lambda path: path.is_dir())
        self.assertEqual(self.event_rows(), [])
        self.volume.rename(self.root / "detached")
        end = time.monotonic() + 5
        while not status.exists():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.03)
        with contextlib.closing(sqlite3.connect(self.internal / pipeline_seat.DATABASE)) as db:
            pid, generation = db.execute("SELECT pid, generation FROM launches").fetchone()
            while pipeline_seat.process_start(pid) != "":
                self.assertLess(time.monotonic(), end)
                time.sleep(0.03)
            self.assertNotEqual(status.read_text().strip(), "0")
            self.assertEqual((self.root / "detached/sol/seat.log").read_bytes(),
                             b"EXIT rc=0 old generation\n\n" + pipeline_seat.generation_marker(generation))
            for stamp in (60, 120, 180):
                pipeline_seat.poll(self.internal, stamp)
            self.assertEqual(self.event_rows(), [("PAUSED", "sol", generation, 60)])
            self.assertEqual(db.execute("SELECT exit_code FROM launches").fetchone(), (None,))

    def test_exit_cursor_requires_a_complete_new_marker_from_the_same_log(self):
        state = pipeline_seat.ExitState
        log = self.root / "seat.log"
        log.write_bytes(b"EXIT rc=0 previous generation\n")
        cursor = pipeline_seat.mark_launch(log, "first")
        self.assertIs(pipeline_seat.observed_exit(log, "first", cursor).state, state.ABSENT)
        with log.open("ab") as stream:
            stream.write(b"START\nEXIT rc=1")
        self.assertIs(pipeline_seat.observed_exit(log, "first", cursor).state, state.UNKNOWN)
        with log.open("ab") as stream:
            stream.write(b" current generation\n")
        self.assertEqual(pipeline_seat.observed_exit(log, "first", cursor), pipeline_seat.ExitObservation(state.COMPLETE, 1))
        log.rename(log.with_suffix(".old"))
        log.write_bytes(b"EXIT rc=0 " + b"unrelated" * 20 + b"\n")
        self.assertIs(pipeline_seat.observed_exit(log, "first", cursor).state, state.UNKNOWN)

    def test_later_generation_exit_cannot_complete_earlier_generation(self):
        log = self.root / "seat.log"
        for generation, pid in (("first", 41), ("second", 42)):
            offset = pipeline_seat.mark_launch(log, generation)
            pipeline_seat.start_record(self.internal, "sol", generation, pid, "old-start",
                                       self.volume, log, offset)
        with log.open("ab") as stream:
            stream.write(b"EXIT rc=0 second generation\n")
        for stamp in (60, 120):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: True, start=lambda _: "")
        self.assertEqual(self.event_rows(), [("CLOSED", "sol", "second", 60), ("DEAD", "sol", "first", 120)])

    def test_named_pipeline_exit_closes_without_a_numeric_code(self):
        log = self.record()
        with log.open("ab") as stream:
            stream.write(b"STEP synthetic\nEXIT MERGE_READY 2026-12-07 02:30 PST\n")
        for stamp in (60, 120, 180):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: True, start=lambda _: "")
        self.assertEqual(self.event_rows(), [("CLOSED", "sol", "a", 60)])
        self.assertIsNone(self.launch_row()[2])  # A named completion has no numeric exit code.

    def test_exit_prefix_grammar_and_only_status_line_payload_is_parsed(self):
        for line, completed in ((b"EXIT\n", True), (b"EXIT CAP_REACHED\n", True),
                                (b"EXITS rc=0\n", False), (b" EXIT rc=0\n", False),
                                (b"EXIT\rwrapped\n", False), (b"EXIT\r\n", True)):
            with self.subTest(line=line):
                log = self.root / "seat.log"
                log.write_bytes(b"")
                cursor = pipeline_seat.mark_launch(log, "test")
                synthetic_excerpt = b"synthetic unrelated stderr text"
                with log.open("ab") as stream:
                    stream.write(b"STEP builder resume failed: " + synthetic_excerpt + b"\n" + line)
                chunks = []
                fdopen = pipeline_seat.os.fdopen

                class ObservedReader:
                    def __init__(self, *args, **kwargs):
                        self.stream = fdopen(*args, **kwargs)

                    def __enter__(self):
                        return self

                    def __exit__(self, *exc):
                        self.stream.close()

                    def __getattr__(self, name):
                        return getattr(self.stream, name)

                    def read(self, *args):
                        chunk = self.stream.read(*args)
                        chunks.append(chunk)
                        return chunk

                    def readline(self, *args):
                        chunk = self.stream.readline(*args)
                        chunks.append(chunk)
                        return chunk

                with mock.patch.object(pipeline_seat.os, "fdopen", ObservedReader):
                    result = pipeline_seat.observed_exit(log, "test", cursor)
                self.assertEqual(result.state is pipeline_seat.ExitState.COMPLETE, completed)
                self.assertFalse(any(synthetic_excerpt in chunk for chunk in chunks))

    def test_unreadable_exit_resets_misses_and_closes_when_restored(self):
        log = self.record()
        mounted = lambda _: True
        gone = lambda _: ""
        pipeline_seat.poll(self.internal, 60, mounted=mounted, start=gone)
        with log.open("ab") as stream:
            stream.write(b"EXIT rc=0\n")
        real_open = os.open

        def deny_status(path, flags, *args, **kwargs):
            if Path(path) == log:
                raise PermissionError("synthetic unreadable status log")
            return real_open(path, flags, *args, **kwargs)

        unreadable = (mock.patch.object(pipeline_seat.os, "open", side_effect=deny_status)
                      if os.geteuid() == 0 else contextlib.nullcontext())
        log.chmod(0)
        try:
            with unreadable:
                for stamp in (120, 180):
                    pipeline_seat.poll(self.internal, stamp, mounted=mounted, start=gone)
                    self.assertEqual(self.event_rows(), [])
                    with contextlib.closing(sqlite3.connect(self.internal / pipeline_seat.DATABASE)) as db:
                        self.assertEqual(db.execute("SELECT misses FROM launches").fetchone(), (0,))
        finally:
            log.chmod(0o600)
        for stamp in (240, 300):
            pipeline_seat.poll(self.internal, stamp, mounted=mounted, start=gone)
        self.assertEqual(self.event_rows(), [("CLOSED", "sol", "a", 240)])
        self.assertEqual(self.launch_row()[2], 0)

    def test_exit_after_dead_emits_one_superseding_recovery(self):
        log = self.record()
        for stamp in (60, 120):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: True, start=lambda _: "")
        with log.open("ab") as stream:
            stream.write(b"EXIT CAP_REACHED\n")
        for stamp in (180, 240):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: True, start=lambda _: "")
        self.assertEqual(self.event_rows(), [("DEAD", "sol", "a", 120), ("RECOVERED", "sol", "a", 180)])
        with contextlib.redirect_stdout(io.StringIO()) as stream:
            pipeline_seat.print_events(self.internal)
        self.assertEqual(json.loads(stream.getvalue().splitlines()[1])["supersedes"], "DEAD")

    def test_existing_dead_with_saved_numeric_exit_is_reconciled(self):
        log = self.record()
        with log.open("ab") as stream:
            stream.write(b"EXIT rc=0\n")
        with pipeline_seat.transaction(self.internal) as db:
            db.execute("UPDATE launches SET exit_code = 0 WHERE seat = 'sol'")
            pipeline_seat.event(db, "DEAD", "sol", "a", 120)
        for stamp in (180, 240):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: True)
        self.assertEqual(self.event_rows(), [("DEAD", "sol", "a", 120), ("RECOVERED", "sol", "a", 180)])

    def test_independent_poll_recovers_written_exit_after_remount(self):
        launcher = self.root / "fake-seat"
        launcher.write_text("""#!/bin/sh
for i in $(seq 1 180); do
    [ -f "$2/write" ] && break
    sleep .05
done
printf 'EXIT rc=0\n' >> "$1/seat.log" || exit 22
for i in $(seq 1 180); do
    [ -f "$2/return" ] && break
    sleep .05
done
""")
        launcher.chmod(0o700)
        seat_dir = self.volume / "sol"
        log = seat_dir / "seat.log"
        argv = [sys.executable, "-IB", pipeline_seat.__file__, "--state-dir", str(self.internal), "launch",
                "--volume", str(self.volume), str(launcher), str(seat_dir), str(self.root)]
        subprocess.run(argv, check=True, timeout=20, capture_output=True)
        generation, pid, _ = self.launch_row()
        try:
            (self.root / "write").touch()
            self.wait_for(lambda: b"EXIT rc=0\n" in log.read_bytes())
            detached = self.root / "detached"
            self.volume.rename(detached)
        finally:
            (self.root / "return").touch()
        self.wait_for(lambda: pipeline_seat.process_start(pid) == "")
        self.assertIsNone(self.launch_row()[2])
        pipeline_seat.poll(self.internal, 60)
        detached.rename(self.volume)
        for stamp in (120, 180, 240):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda path: path.is_dir())
        self.assertEqual(self.launch_row()[2], 0)
        self.assertEqual(self.event_rows(), [("PAUSED", "sol", generation, 60),
                                            ("CLOSED", "sol", generation, 120)])

    def test_independent_poll_recovers_exit_after_supervisor_loss(self):
        launcher = self.root / "fake-seat"
        launcher.write_text("""#!/bin/sh
for i in $(seq 1 180); do
    [ -f "$1/finish" ] && break
    sleep .05
done
printf 'EXIT rc=0\n' >> "$1/seat.log"
""")
        launcher.chmod(0o700)
        seat_dir = self.root / "sol"
        self.internal.mkdir()
        argv = [sys.executable, "-IB", pipeline_seat.__file__, "--state-dir", str(self.internal)]
        command = [*argv, "_supervise", "fixturegeneration", "/", str(self.root), str(launcher), str(seat_dir)]
        with subprocess.Popen(command, cwd=self.internal, start_new_session=True, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, text=True) as supervisor:
            try:
                ready, _, _ = select.select([supervisor.stdout], [], [], 10)
                self.assertTrue(ready)
                self.assertIn("LAUNCHED", supervisor.stdout.readline())
                # Stop only the private supervisor this fixture created.
                supervisor.terminate()
                supervisor.wait(timeout=3)
            finally:
                if seat_dir.is_dir():
                    (seat_dir / "finish").touch()
        self.wait_for(lambda: b"EXIT rc=0\n" in (seat_dir / "seat.log").read_bytes())
        self.assertIsNone(self.launch_row()[2])
        for _ in range(3):
            subprocess.run([*argv, "poll"], cwd=self.internal, check=True, timeout=15, capture_output=True)
        self.assertEqual(self.launch_row()[2], 0)
        self.assertEqual([(kind, seat, generation) for kind, seat, generation, _ in self.event_rows()],
                         [("CLOSED", "sol", "fixturegeneration")])

    def test_minute_four_kill_after_poll_waits_for_two_misses(self):
        self.record()
        for stamp, start in ((240, "old-start"), (300, "")):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: True, start=lambda _: start)
            self.assertEqual(self.event_rows(), [])
        for stamp in (360, 420, 480):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: True, start=lambda _: "")
        self.assertEqual(self.event_rows(), [("DEAD", "sol", "a", 360)])
        self.assertLess(360 - 240, 180)

    def test_pause_live_unknown_and_generation_each_clear_misses(self):
        self.record()
        def tick(stamp, start, mounted=True):
            pipeline_seat.poll(self.internal, stamp, mounted=lambda _: mounted, start=start)

        tick(60, lambda _: "")
        tick(120, lambda _: self.fail("an unmounted seat must not be probed"), mounted=False)
        tick(180, lambda _: "reused")
        tick(240, lambda _: None)
        tick(300, lambda _: "reused")
        tick(360, lambda _: "old-start")
        tick(420, lambda _: "reused")
        self.record("b", 42)
        tick(480, lambda pid: "reused" if pid == 41 else "")
        self.assertEqual(self.event_rows(), [("PAUSED", "sol", "a", 120), ("DEAD", "sol", "a", 480)])
        with pipeline_seat.transaction(self.internal) as db:
            pipeline_seat.mark_exit(db, "sol", "b", 0, 500)
        tick(540, lambda pid: self.fail("EXITed seat was probed") if pid == 42 else "reused")
        self.assertEqual(len(self.event_rows()), 3)

    def test_launcher_exec_preserves_pid_and_records_normal_exit(self):
        launcher = self.root / "fake-seat"
        launcher.write_text("""#!/bin/sh
remaining=100
while [ ! -f "$1/release" ] && [ "$remaining" -gt 0 ]; do
    sleep .1
    remaining=$((remaining - 1))
done
printf 'EXIT rc=0\n' >> "$1/seat.log"
""")
        launcher.chmod(0o700)
        argv = [sys.executable, "-IB", pipeline_seat.__file__, "--state-dir", str(self.internal), "launch",
                "--volume", str(self.volume), str(launcher), str(self.volume / "sol")]
        try:
            result = subprocess.run(argv, check=True, timeout=20, capture_output=True, text=True)
            with contextlib.closing(sqlite3.connect(self.internal / pipeline_seat.DATABASE)) as db:
                seat, generation, pid, started, rc = db.execute(
                    "SELECT seat, generation, pid, started, exit_code FROM launches").fetchone()
                self.assertIn(f"seat={seat} generation={generation} pid={pid}", result.stdout)
                self.assertEqual(pipeline_seat.process_start(pid), started)
                self.assertIsNone(rc)
        finally:
            seat_dir = self.volume / "sol"
            if seat_dir.is_dir():
                (seat_dir / "release").touch()
        end = time.monotonic() + 5
        with contextlib.closing(sqlite3.connect(self.internal / pipeline_seat.DATABASE)) as db:
            while db.execute("SELECT exit_code FROM launches").fetchone()[0] is None:
                self.assertLess(time.monotonic(), end)
                time.sleep(0.05)
                pipeline_seat.poll(self.internal, time.time(), mounted=lambda path: path.is_dir())
            self.assertEqual(db.execute("SELECT exit_code FROM launches").fetchone(), (0,))

    def test_november_23_numbered_item_survives_unrelated_commit_subject(self):
        origin, checkout = self.root / "origin", self.root / "checkout"

        def git(repo, *args):
            subprocess.run(["git", "-C", str(repo), *args], check=True, timeout=10, capture_output=True)

        for repo in (origin, checkout):
            repo.mkdir()
            init_git_fixture(repo, "-b", "main")
        git(origin, "config", "user.email", "fixture@example.invalid")
        git(origin, "config", "user.name", "Fixture")
        git(checkout, "remote", "add", "origin", str(origin))
        fetch_timeouts = []
        simulate_timeout = False

        def runner(argv, timeout, input_text=None):
            if argv[0] != "git":
                return 0, "[]" if argv[0] == "gh" else "", ""
            if "fetch" in argv:
                fetch_timeouts.append(timeout)
                if simulate_timeout:
                    return 127, "", "fixture timeout"
            return alarms.default_runner(argv, timeout=timeout)

        def publish(subject, text):
            (origin / "RUN_STATE.md").write_text(text)
            git(origin, "add", "RUN_STATE.md")
            git(origin, "-c", "core.hooksPath=/dev/null", "commit", "-m", subject)

        def poll_main(now):
            with mock.patch.object(pipeline_watch, "REPO", checkout), contextlib.redirect_stderr(io.StringIO()):
                return pipeline_watch.poll_items(self.internal, runner=runner, clock=lambda: now)

        previous = HEADER + item(559, "magistrate", "2026-11-23 10:23", "prior item")
        publish("Initial fixture", previous)
        self.assertEqual(poll_main(0), 0)
        self.assertEqual(self.event_rows(), [])
        publish("Unrelated commit subject", previous + item(560, "magistrate", "2026-11-23 11:53", "Check complete"))
        self.assertEqual(poll_main(120), 0)
        simulate_timeout = True
        self.assertEqual(poll_main(240), 1)
        simulate_timeout = False
        self.assertEqual(poll_main(360), 0)
        self.assertEqual(self.event_rows(), [("RUN_STATE_ITEM", "560", "", 120)])
        self.assertEqual(fetch_timeouts, [30, 30, 30, 30])

    def test_item_polls_while_two_slow_github_reads_hold_ledger_job(self):
        previous = HEADER + item(559, "magistrate", "2026-11-23 10:23", "prior item")
        next_text = previous + item(560, "magistrate", "2026-11-23 11:53", "Check complete")
        ledger = self.volume / "ledger"
        ledger.mkdir(parents=True)
        args = argparse.Namespace(now=0, state_dir=str(self.internal), ledger_dir=str(ledger),
                                  run_state=None, offline=False, dry_run=False)
        item_time = 0
        stopwatch = 0
        fetch_times = []

        def item_runner(argv, timeout):
            self.assertEqual(argv[0], "git")
            if "fetch" in argv:
                self.assertEqual(timeout, 30)
                self.assertTrue(argv[-1].endswith(sources.ITEMS_REF))
                fetch_times.append(item_time)
                return 0, "", ""
            self.assertIn(f"{sources.ITEMS_REF}:RUN_STATE.md", argv)
            self.assertEqual(timeout, 10)
            return 0, next_text if item_time >= 1 else previous, ""

        def ledger_runner(argv, timeout):
            nonlocal item_time, stopwatch
            if f"{sources.PRIVATE_REF}:RUN_STATE.md" in argv:
                return 0, previous, ""
            if argv[:3] in (["gh", "issue", "list"], ["gh", "run", "list"]):
                self.assertGreaterEqual(timeout, 59)
                stopwatch += 59
                return 0, "[]", ""
            if argv[0] == "/bin/ps":
                self.assertEqual(stopwatch, 118)
                stopwatch += 2
                item_time = 120
                self.assertEqual(pipeline_watch.poll_items(self.internal, runner=item_runner,
                                                          clock=lambda: item_time), 0)
                stopwatch += 2
            return 0, "", ""

        self.assertEqual(pipeline_watch.poll_items(self.internal, runner=item_runner, clock=lambda: item_time), 0)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pipeline_watch.once(args, detect.DEFAULT_CONFIG, runner=ledger_runner), 0)
        self.assertEqual(stopwatch, 122)
        self.assertEqual(fetch_times, [0, 120])
        self.assertEqual(self.event_rows(), [("RUN_STATE_ITEM", "560", "", 120)])


class ReportTests(unittest.TestCase):
    def test_build_covers_ledger_ci_prs_and_mbp(self):
        start, end = at("2026-11-12 00:00"), at("2026-11-15 00:00")
        closed = HEADER + item(305, "magistrate", "2026-11-12 22:27", "the NIGHT IS CLOSED") + POINTER_ARMED[len(HEADER):]
        rows = [
            {"schema": "joulewise.timing_ledger.v1", "run_id": "a", "event": "end", "stage": "block-analysis",
             "start_epoch_s": at("2026-11-13 00:00"), "end_epoch_s": at("2026-11-13 02:00"), "wall_s": 7200.0,
             "budget_s": 3600.0, "exit": 0, "host": "air", "cpu_s": 5000.0},
            {"schema": "joulewise.timing_ledger.v1", "run_id": "b", "event": "end", "stage": "quick",
             "start_epoch_s": at("2026-11-13 03:00"), "end_epoch_s": at("2026-11-13 03:02"), "wall_s": 120.0,
             "budget_s": 300.0, "exit": 0, "host": "air"},
        ]
        ci = [{"workflowName": "ci", "event": "pull_request", "status": "completed", "conclusion": "success",
               "createdAt": "2026-11-13T10:00:00Z", "startedAt": "2026-11-13T10:00:00Z",
               "updatedAt": "2026-11-13T11:00:00Z", "attempt": 1, "headSha": "x"},
              {"workflowName": "ci", "event": "push", "status": "completed", "conclusion": "cancelled",
               "createdAt": "2026-11-13T12:00:00Z", "startedAt": "2026-11-13T12:00:00Z",
               "updatedAt": "2026-11-13T12:20:00Z", "attempt": 2, "headSha": "y"}]
        prs = [{"number": 1, "createdAt": "2026-11-13T00:00:00Z", "mergedAt": "2026-11-13T04:00:00Z"}]
        markdown, summary = report.build(report.Inputs(start, end, rows, ci, prs, runstate.read(closed), {"y": True}))
        self.assertIn("| block-analysis | 1 | 2.00 |", markdown)
        self.assertIn("2.0x budget", markdown)
        self.assertIn("| ci | pull_request | 1 | 60.0 |", markdown)
        self.assertIn("State-only pushes to main: 1 of 1", markdown)
        self.assertIn("open-to-merge median 4.00 h", markdown)
        self.assertIn("Armed session", markdown)
        self.assertIn("| 305 | (none yet) |", markdown)
        self.assertTrue(any(line.startswith("MBP: session") for line in summary))
        # Session 11-12 14:51 to 22:27 inside a 72 h window.
        self.assertIn("| Armed session (to its close or refusal item) | 7.60 |", markdown)

    def test_unavailable_sources_are_reported_not_fatal(self):
        markdown, summary = report.build(report.Inputs(0.0, 86400.0, [], None, None, None, {}))
        self.assertIn("CI run list unavailable", markdown)
        self.assertIn("RUN_STATE unavailable", markdown)
        self.assertIn("ledger: no rows in window", summary)


class ReviewFixTests(unittest.TestCase):
    """PR #759 cold-review fixes F2, F3, F5 and L3."""

    def poll(self, tmp, now, run_state, runner=None, offline=True):
        path = Path(tmp) / "RUN_STATE.md"
        if run_state is not None:
            path.write_text(run_state)
        args = argparse.Namespace(now=now, state_dir=str(Path(tmp) / "state"), ledger_dir=str(Path(tmp) / "ledger"),
                                  run_state=str(path) if run_state is not None else None, offline=offline,
                                  dry_run=False)
        runner = runner or Recorder([(["/bin/ps"], (0, "", "")),
                                     (["issue", "create"], (0, "https://github.com/o/r/issues/3\n", ""))])
        config = dict(detect.DEFAULT_CONFIG, channels={}, profile={"use_sample": False})
        with contextlib.redirect_stdout(io.StringIO()):
            pipeline_watch.once(args, config, runner=runner)
        return runner

    def test_f2_state_is_saved_before_delivery_and_a_failed_save_skips_issues(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ledger").mkdir()
            order = []
            real_save = alarms.save_state

            class OrderRunner(Recorder):
                def __call__(self, argv, timeout=60, input_text=None):
                    if argv[:2] == ["gh", "issue"]:
                        order.append(("issue", (Path(tmp) / "state" / "state.json").exists()))
                    return super().__call__(argv, timeout, input_text)

            self.poll(tmp, at("2026-11-13 19:40"), ARM_PENDING,
                      runner=OrderRunner([(["issue", "create"], (0, "https://github.com/o/r/issues/3\n", ""))]))
            self.assertTrue(order and all(saved for _, saved in order))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ledger").mkdir()
            with mock.patch.object(alarms, "save_state", side_effect=OSError("disk full")):
                runner = self.poll(tmp, at("2026-11-13 19:40"), ARM_PENDING)
                again = self.poll(tmp, at("2026-11-13 19:42"), ARM_PENDING)
            self.assertFalse(any(c[:2] == ["gh", "issue"] for c in runner.calls + again.calls))
            self.assertTrue((Path(tmp) / "ledger" / "alarms.jsonl").exists())
        self.assertIs(alarms.save_state, real_save)

    def test_f3_blind_run_state_never_resolves_its_alarms(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ledger").mkdir()
            self.poll(tmp, at("2026-11-13 19:40"), ARM_PENDING)
            blind = Recorder([(["/bin/ps"], (0, "", "")), (["git"], (128, "", "")), (["gh"], (1, "", ""))])
            self.poll(tmp, at("2026-11-13 19:42"), None, runner=blind, offline=False)
            self.assertFalse(any(c[:3] == ["gh", "issue", "close"] for c in blind.calls))
            state = alarms.load_state(Path(tmp) / "state" / "state.json")
            self.assertTrue(state["alarms"]["arm_missing:309"]["active"])
            events = [json.loads(line)["event"] for line in
                      (Path(tmp) / "ledger" / "alarms.jsonl").read_text().splitlines()]
            self.assertNotIn("resolve", events)

    def test_f3_plan_hold(self):
        state = {}
        alarms.plan([alarm("session_overdue:p")], state, 0.0)
        self.assertEqual(alarms.plan([], state, 60.0, hold=("session_overdue:",)), [])
        self.assertTrue(state["alarms"]["session_overdue:p"]["active"])
        self.assertEqual(kinds(alarms.plan([], state, 120.0)), [("resolve", "session_overdue:p", False)])

    def test_f5_crash_guard_posts_a_rate_limited_local_alarm(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_dir = Path(tmp) / "ledger"
            ledger_dir.mkdir()
            argv = ["--state-dir", str(Path(tmp) / "state"), "--ledger-dir", str(ledger_dir), "once"]
            runner = Recorder()
            with mock.patch.object(pipeline_watch, "once", side_effect=KeyError("pattern")), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
                self.assertEqual(pipeline_watch.main(argv, runner=runner), 0)
            notes = [c for c in runner.calls if c[0] == "/usr/bin/osascript"]
            self.assertEqual(len(notes), 1)
            self.assertIn("PIPELINE_WATCH_CRASH", notes[0][2])
            self.assertFalse(any(c[0] == "gh" for c in runner.calls))
            lines = (ledger_dir / "alarms.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(line)["code"] for line in lines], ["PIPELINE_WATCH_CRASH"])

    def test_l3_issue_text_carries_no_local_detail(self):
        from joulewise.pipeline_time import sources
        procs = sources.parse_ps("  901     1    09:00:00   9:00.00 /Users/edr/venv/bin/python3 -B "
                                 "scripts/independent_recompute_b6.py block --session /Users/edr/secret/s1\n")
        found = detect.run_all(detect.Snapshot(now=0.0, host="Edrs-MacBook-Air", processes=procs))
        self.assertEqual([a.code for a in found], ["LOCAL_JOB_OVER"])
        job = found[0]
        job.public += "; profile ledger/profiles/20261113T090000-block-analysis-901.txt"
        runner = Recorder([(["issue", "create"], (0, "https://github.com/o/r/issues/4\n", ""))])
        channel = alarms.IssueChannel("o/r", runner=runner)
        channel.raise_or_comment(job, {}, 0.0)
        create = [c for c in runner.calls if c[:3] == ["gh", "issue", "create"]][0]
        text = create[create.index("--title") + 1] + create[create.index("--body") + 1]
        for secret in ("/Users/", "edr", "secret", "Edrs-MacBook-Air", "--session", "python3", "cmd:"):
            self.assertNotIn(secret, text)
        self.assertIn("stage `block-analysis`", text)
        self.assertIn("budget 1.0 h", text)
        self.assertIn("ledger/profiles/20261113T090000-block-analysis-901.txt", text)
        self.assertIn(job.key, text)
        ledger_alarm = Alarm("ledger:r1", "LEDGER_OVER", "alarm", "reader on Edrs-MacBook-Air running 2 h",
                             detail="cmd: x\ncwd: /Users/edr/w", public="")
        body = channel.body(ledger_alarm, 0.0)
        self.assertNotIn("Edrs", body)
        self.assertNotIn("/Users", body)

    def test_l3_scrub(self):
        self.assertEqual(alarms.scrub("at /Users/edr/x and /Volumes/JW-EXT/y on host-a by bob", ["host-a", "bob"]),
                         "at <local path> and <local path> on <local> by <local>")


if __name__ == "__main__":
    unittest.main()
