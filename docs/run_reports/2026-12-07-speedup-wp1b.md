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
releasing the child to exec. The launcher anchors each generation in
`seat.log` and persists its byte range on the internal disk. The independent
poll checks that range for a complete EXIT before counting a mounted PID
miss. Named and bare EXIT lines finish the generation alongside numeric
EXIT lines. An unreadable, incomplete, or unverified status log clears
the miss count. The scanner checks fixed prefixes and delimiters without
collecting STEP text or stderr excerpts. The seat inherits the directory lock so a supervisor loss cannot
let a second tracked launch write into the same generation's range.
Transition state and event rows commit in the same transaction.
A missing volume logs PAUSED on its first confirmed poll. A mounted volume
with two consecutive confirmed PID misses logs DEAD. An inconclusive or
live observation clears the count. New generations have their own counts.

An independent 120-second item job records unseen non-lead RUN_STATE
numbers from fresh snapshots. It uses a private Git ref and lock apart
from the ledger poll, and runs no GitHub or process probes. The first
snapshot sets a baseline. Fetch and RUN_STATE read have 30-second and
10-second timeouts respectively.

## Replay and verification

| Case | Result | Evidence |
| --- | --- | --- |
| November 23 subject-filter miss | PASS | A synthetic checkout advanced from item 559 to item 560 in a commit with an unrelated subject. The independent poll also caught a publication at t=1 in 119 seconds while two 59-second API calls and a 4-second process check held the ledger job past t=120. |
| November 24 SSD unplug without EXIT | PASS | A supervised child lost its volume and its EXIT append failed. The child's nonzero return did not record EXIT. The first poll logged PAUSED and polls at +120 and +180 seconds added nothing. The separately staged seat poll also ran with checkout and ledger absent. |
| December 5 wrong launcher path | PASS | The tracked launcher returned 2 before starting a child. It logged one LAUNCH_FAILED event immediately, with no further transition on two polls. |
| Seat killed immediately after minute four | PASS | The poll at minute five was silent. The poll at minute six logged one DEAD, within 120 seconds of the kill. Two repeat polls added no event. |
| EXIT written before unplug | PASS | The offline poll logged PAUSED. The first mounted poll recovered EXIT, and repeat polls added no DEAD. |
| EXIT written after supervisor loss | PASS | Three standalone polls on a mounted volume recorded one CLOSED and no DEAD. |
| Named pipeline EXIT | PASS | The unchanged pipeline producer on a synthetic lane wrote `EXIT MERGE_READY`. Three standalone polls recorded one CLOSED. Named completions carry no numeric exit code. |
| Unreadable EXIT on a mounted volume | PASS | Two standalone polls with read permissions removed added no event. Restoring access recorded one CLOSED and numeric exit code 0. |
| EXIT after a prior DEAD | PASS | A later EXIT recorded one RECOVERED that supersedes the DEAD. The poll also rechecked the status log for an older record that already carried a numeric exit code. |

- `python3.13 -B -m unittest tests.test_pipeline_time_detect tests.test_pipeline_time_alarms tests.test_pipeline_time_ledger`
  passed 89 tests. The fixture launcher also verified PID identity across exec,
  matching EXIT on normal completion, and isolation between generations. The host-command inventory
  and Git fixture maintenance guards passed. The full suite is left to PR CI.
- `sh -n scripts/air/install_pipeline_watch.sh`, a plist parser check, and
  `git diff --check` passed. The replays used temporary directories and
  synthetic processes. Neither LaunchAgent was installed or reloaded.

The lead can install the reviewed code with the tracked installer, then
launch a seat from the internal disk using
`pipeline-seat.py launch --volume /Volumes/JW-EXT <launcher> <seat-dir> [args...]`
and read the local log with `pipeline-seat.py events`. The lead owns live
verification and `watch1204.sh` retirement.
