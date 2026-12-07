# WP1(a) pointer deadline

Mission M0 selected the research lead's dispatch §3.3 and §3.5, with no active
repository stop card. The lead confirmed the Air's watcher had been disabled
since the November 28 pause, and its last state write was at 07:29 that day.
`arm_missing` and `mbp_idle` did not run during the December 6 outage. The
lead re-enabled and bootstrapped the service at 23:54 PST on December 6.

The Air poll uses the current pointer from a successful main fetch and
records the first overdue poll for each pointer item. GitHub Actions runs the
same detector every 15 minutes, with manual dispatch
available. Actions is the sole writer of pointer deadline issues. It uses
the existing `pipeline-alarm` label and checks issue body markers before
creating an issue. The issue closes when the overdue condition clears.
GitHub's scheduler can delay a poll.

The hosted job checks out only the watcher and its code dependencies.
After listing issues it reads the current pointer directly from main
through GitHub's contents API. An unavailable pointer leaves issues
untouched. A synthetic successor landing during issue lookup suppressed
the superseded deadline in audit round one.

In audit round two the Air poll moved its pointer fetch after the other
snapshot sources into its own private ref. A synthetic successor landing
during directive-issue lookup suppressed the older local alarm. Local
pointer delivery precedes any over-budget job profiling.

## Replay

The replay took a snapshot each second from main's first-parent history of
`docs/process/CURRENT.json`. Only the three pointer blobs were used.

| Item | Pointer commit | Deadline (PST) | Silent at grace boundary | First eligible second (PST) |
| --- | --- | --- | --- | --- |
| 768 | `b3dc89914f` | 04:30:00 | 04:35:00 | 04:35:01 |
| 769 | `2ab3a09db1` | 22:37:10 | 22:42:10 | 22:42:11 |
| 770 | `8d10866603` | 10:40:00 on December 7 | No expiry on December 6 | No alarm on December 6 |

The incident replay through 08:47:00 inclusive raised once, for item 768.
Its grace period ended 4 hours 12 minutes before 08:47:00. Its first
eligible whole second was 4 hours 11 minutes 59 seconds before 08:47:00.
The full-day replay raised twice, once each for items 768 and 769.
The successor polls resolved the older alarms. Synthetic tests covered
armed-span suppression, a failed fetch, local delivery, and GitHub issue
deduplication and resolution.

## Verification and handoff

- `python3.13 -B -m unittest tests.test_pipeline_time_detect tests.test_pipeline_time_alarms tests.test_pipeline_time_ledger`
  passed all 81 tests. The full suite is left to PR CI under the dispatch's
  local test limit.
- `git diff --check` passed. A Ruby Psych parse verified the workflow triggers,
  permission keys, and absence of configured secrets.
- Issue writes were exercised with a fake GitHub runner. The lead owns the
  live checks and Opus review. The hosted workflow starts on main after landing.
- The seat liveness replays and retirement of the scratch watcher belong to
  the next work package step.
