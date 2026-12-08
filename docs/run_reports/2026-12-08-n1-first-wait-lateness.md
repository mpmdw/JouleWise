# N1 first-wait lateness regression

The [PR #1052 cold-review follow-up](https://github.com/mpmdw/JouleWise/pull/1052) is an agent-lane test task. M0 intake started at public RUN_STATE item 773 and refreshed to item 781 after PR #1052 merged. The stop-card pointer was clear at both revisions.

`GapDeadlineTests.test_first_wait_lateness_does_not_move_the_gap_deadline` extends the recording fake clock to overshoot only the first wait. When preparation fits, the second wake stays at `prefill_complete + 1 s` (`1001.000 s` on this clock). With 19 ms of lateness and 8 ms of preparation, the clock is already 7 ms past the original deadline at `decode_ready`, so submission proceeds without a second wait.

## Mutation evidence

The scratch mutant saves the `ClockStamp` used for `gap_idle_end` and, for a nonzero gap, assigns `self.gap_deadline = gap_idle_end.monotonic_after_s + GAP_PREP_LEAD_MS / 1000` immediately after emitting the witness. The runner loads the mutated `__call__` code object from a copy in the private `TMPDIR` and installs it in the original function for the duration of the run. This preserves the production module globals used by the harness's fake-kqueue patches.

| First wait late (ms) | Decode preparation (ms) | Expected time remaining (ms) | Expected gap (ms) | Mutant gap (ms) |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 8 | 10 | 1000 | 1002 |
| 8 | 8 | 4 | 1000 | 1008 |
| 19 | 0 | 1 | 1000 | 1019 |
| 19 | 8 | −7 | 1007 | 1019 |

The original harness from `6e7a1cd15` passed against the mutant (38 passed, 1 skipped). The new regression failed all four subtests at the exact gap assertion against the same mutant, then passed all four with the original sampler. The updated harness passed with the original sampler (39 passed, 1 skipped).

The tests used Python 3.13 and one local test process at a time. The runner pointed the optional registration-text cross-check at an absent scratch path and kept the opt-in real-clock evidence test disabled. The local scope was the focused regression and its enclosing harness module. The follow-up branch targets `main` for draft review and CI.
