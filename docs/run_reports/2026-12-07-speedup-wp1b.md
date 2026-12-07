# WP1(b) Air seat liveness

Mission M0 selected dispatch §3.3 and §3.5 and the lead's seat-poll ruling,
with no active stop card. RL-179 F-6 and RL-180 §2(a) keep watcher output off
the arm path and prohibit signalling a seat.

The tracked installer stages `pipeline-seat.py` and a separate 60-second
job on the Air's internal disk. The existing 120-second watcher retains
the ledger and night-state poll. The two jobs have independent execution
paths. Lease, arming, and relaunch decisions stay with the lead.

The launcher records the seat name, generation, PID, process start
identity, and declared volume in the internal `seat-events.sqlite3` before
releasing the child to exec. A normal exit records the same generation's
EXIT. Transition state and event rows commit in the same transaction.
A missing volume logs PAUSED on its first confirmed poll. A mounted volume
with two consecutive confirmed PID misses logs DEAD. An inconclusive or
live observation clears the count. New generations have their own counts.

The existing main poll records unseen non-lead RUN_STATE numbers from
fresh snapshots before the remaining network probes. The first snapshot
sets a baseline. Fetch and RUN_STATE read have 30-second and 10-second
timeouts respectively.

## Replay and verification

| Case | Result | Evidence |
| --- | --- | --- |
| November 23 subject-filter miss | PASS | A synthetic checkout advanced from item 559 to item 560 in a commit with an unrelated subject. One RUN_STATE_ITEM event on the next 120-second poll and none on repeat or a stale fetch. |
| November 24 SSD unplug without EXIT | PASS | An independent copy ran with both the fixture checkout and ledger absent and the other watcher's lock held. The first poll logged PAUSED and a second process did not duplicate it. |
| December 5 wrong launcher path | PASS | The tracked launcher returned 2 before starting a child. It logged one LAUNCH_FAILED event immediately, with no further transition on two polls. |
| Seat killed immediately after minute four | PASS | The poll at minute five was silent. The poll at minute six logged one DEAD, within 120 seconds of the kill. Two repeat polls added no event. |

- `python3.13 -B -m unittest tests.test_pipeline_time_detect tests.test_pipeline_time_alarms tests.test_pipeline_time_ledger`
  passed 78 tests. The fixture launcher also verified PID identity across exec
  and its matching EXIT on normal completion. The full suite is left to PR CI.
- `sh -n scripts/air/install_pipeline_watch.sh`, a plist parser check, and
  `git diff --check` passed. The replays used temporary directories and
  synthetic processes. Neither LaunchAgent was installed or reloaded.

The lead can install the reviewed code with the tracked installer, then
launch a seat from the internal disk using
`pipeline-seat.py launch --volume /Volumes/JW-EXT <launcher> <seat-dir> [args...]`
and read the local log with `pipeline-seat.py events`. The lead owns live
verification and `watch1204.sh` retirement.
