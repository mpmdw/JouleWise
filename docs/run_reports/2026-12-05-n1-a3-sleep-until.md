# N1 A3: sleep_until without coalescing leeway, 2026-12-05

The S0 smoke under amendment A2 (pin `e8858b3fd`) returned `S0_NO_GO` (RUN_STATE 766). Everything
structural passed, but two §10 smoke bars failed:
- **phase_wait:** every wait overshot by 7.09-7.17 ms, against the 0-5 ms bar;
- **sync1000:** the gaps were 1012.1-1014.3 ms, against 1000 ± 5.

This builder task (Claude Opus 5.5, branch `fix/2026-12-05-n1-sleep-until`) fixes the harness as the lead
ruled: the bars stay as registered, and the wait stays non-spinning.

This report records the A3 real-clock evidence. Its synthetic inputs are listed under "Blinding".

## Cause

`joulewise/adapters/n1_timing.py` `sleep_until` made one sleep to 3 ms before the deadline, then polled in
0.5 ms sleeps. macOS timer coalescing makes a sleep wake late by a leeway that grows with the thread's QoS
tier. On the S0 leg the leeway was about 10 ms on the 0.65-1 s waits, so the first sleep passed the
deadline by about 7 ms and the poll loop never ran.

The lead reproduced the leeway on the Air: 7.02 ms at normal priority, and about 50 % on short sleeps.
The phase overshoot is `actual.monotonic_after_s − deadline` after `sleep_until`. The sync1000 gap,
`decode_submit − prefill_complete`, has the same sleep in it (`n1_timing.py:113` at the pin).

## Fix

`sleep_until` now does three things:
- it asks for half the remaining time until at most `HALVING_FLOOR_S` (1 ms) remains, then for the rest;
- it rechecks the clock after every sleep, so it never returns early;
- it never requests a zero-length sleep, so it never spins.

A halving sleep that wakes late by less than its own request cannot pass the deadline. Only the last
sleep can, by its leeway on a request of at most 1 ms.

**The better primitive.** The lead's halving loop by itself still depends on the leg's QoS tier.
Under a utility clamp, a sleep's leeway is about 8 times the request (table below), so even the halving
steps overshoot. So on macOS the real `SystemClock` sleeps through `_critical_sleep`: a one-shot kqueue
`EVFILT_TIMER` (nanoseconds) marked `NOTE_CRITICAL`, which the kernel does not coalesce. This is still a
blocking wait, not a spin. Any other clock, such as `FakeClock` or a subclass, uses its own `sleep`
through the same halving loop. `joulewise/clock.py` is pinned in many registries, so it is not touched.

**Wake-ups in the quiet window.** With an exact timer, a 0.65-1.0 s wait is now 11 sleeps: 10 halvings
and the last one. At the pin it was one sleep. Each wake-up runs a clock stamp and three kqueue calls.

## The leg's QoS

- **On the MBP.** The span's LaunchAgent is `ProcessType` `Interactive` (`scripts/launch_cadence_span.py`).
  Nothing on the chain sets a QoS, a nice value or a task policy: the wrapper, the launcher callbacks,
  `cadence_legs_runner.py` and `n1_leg_runtime.py` were all searched for `taskpolicy`, `setpriority`,
  `nice`, `qos_class` and `PRIO_DARWIN`. So the leg runs unclamped.
- **What the S0 data say.** Item 766's steady 7.1 ms on a 3 ms margin means about 10 ms of leeway. That is
  a default-tier figure; under a utility clamp the overshoot would be 45-150 ms.
- **In this seat.** The seat's processes run under a utility QoS clamp:
  - `pthread_get_qos_class_np` reports `utility` without any `taskpolicy`;
  - raising the thread to user-interactive (`pthread_set_qos_class_self_np` rc 0) left the leeway
    unchanged.

  So the Air evidence below was measured at a harsher tier than the leg's. The timing evidence ran without
  `taskpolicy`; only the unit tests used `taskpolicy -c utility`.

Sleep overshoot in this seat (utility clamp), in ms:

| Request | `time.sleep` median / max | kqueue timer, no flag, median / max | kqueue `NOTE_CRITICAL`, median / max |
| --- | --- | --- | --- |
| 0.5 ms | 3.25 / 4.02 | 2.32 / 4.02 | 0.016 / 0.023 |
| 2 ms | 13.5 / 16.0 | 13.4 / 15.9 | 0.018 / 0.024 |
| 10 ms | 71.7 / 79.1 | 78.6 / 79.9 | 0.021 / 0.034 |
| 100 ms | 142.6 / 148.3 | 150.0 / 150.0 | 0.030 / 0.252 |
| 650 ms | 143.2 / 149.7 | 149.0 / 149.7 | 0.037 / 0.070 |
| 1000 ms | 143.4 / 147.2 | 147.6 / 149.9 | 0.029 / 0.038 |

## Tests

`tests/test_n1_edge_harness.py`, `SleepUntilTests` (`LeewayClock` is a `FakeClock` whose sleeps wake
`leeway(request)` late):
- **The model reproduces the NO-GO.** The A3 leeway model is `min(cap, 0.5 × request)`: a fixed leeway on
  long sleeps and 50 % on short ones. At the pin's algorithm it reproduces item 766. A 10.1 ms cap gives a
  7.1 ms overshoot, outside the bar. A 7 ms cap gives 4 ms.
- **Bounded and never early.** The new `sleep_until` overshoots by at most 0.5 ms, and never by less than
  0. That holds with caps of 7, 10.1, 15 and 150 ms, on 414 waits from 0 to 1.2 s, including the
  halving-floor edges. Every request is above zero, and there are at most 40 sleeps.
- **Any leeway below the request.** With any proportional leeway below the request (0 to 99.9 %), the
  overshoot is at most that share of 1 ms.
- **Early-waking clocks.** A clock that wakes up to 90 % early never ends the wait early.
- **The bars.** Under the model, `start_phase`'s `wait_overshoot_ms` is within [0, 1] at every commanded
  phase. The `SynchronizedSampler` sync1000 gap is within [1000, 1001] ms.
- **Dispatch.** Only an exact `SystemClock` on `darwin` uses `_critical_sleep`. Its kevent is
  `(0, EVFILT_TIMER, EV_ADD|EV_ONESHOT, NOTE_NSECONDS|NOTE_CRITICAL, ceil(ns))`, and the queue is closed.

`RealClockTests` (skipped unless `JOULEWISE_N1_REAL_CLOCK=1` on macOS; hosted CI skips it) uses the real
`SystemClock` and the real `start_phase` and `SynchronizedSampler`, with an `mx` stand-in. It runs:
- 120 phase waits of 0.65-1.0 s, on a 0.35 s grid, at all four commanded phases;
- 24 sync1000 gaps.

It checks the registered bars (0-5 ms and 1000 ± 5) and writes its evidence to
`JOULEWISE_N1_REAL_CLOCK_OUT`.

Results on the Air. All runs were in this seat, without `taskpolicy`, with the thread QoS reported as
`utility`. Evidence JSON is in the builder seat's `tmp/a3/realclock/`.

| Code | Phase waits | Late by, ms (min / median / max) | Outside 0-5 ms | sync1000 gaps, ms | Outside 1000 ± 5 | Test |
| --- | --- | --- | --- | --- | --- | --- |
| this PR, `1c1afba0d` | 120, 0.650-0.997 s | 0.019 / 0.030 / 0.098 | 0 | 1000.034-1000.116 (median 1000.042) | 0 | pass |
| the pin `e8858b3fd`, same test (control) | 120 | 3.06 / 115.4 / 147.1 | 118 | 1031.1-1147.2 | 24 | fail |

An earlier run of the same code (before a docstring-only edit) gave 0.019-0.093 ms and
1000.037-1000.205 ms.

The control fails more widely here than on the MBP, because of the seat's utility clamp. Item 766 is the
control at the leg's own tier: 7.1 ms late at the pin.

## Real MLX after the 1 s gap

The S0 gaps (1012.1-1014.3 ms) are 5.0-7.1 ms longer than 1000 ms plus each leg's 7.1 ms phase overshoot.
The sync0 gaps, which run the same post-fence path without the sleep, were 0.64-1.31 ms. So I checked
whether the host work after the gap slows down after a 1 s idle.

The setup was:
- the real `mlx` 0.31.2 and `mlx-lm` 0.31.3 (a scratch venv on the Air, GPU device);
- the real `generate_step` with `SynchronizedSampler`;
- a random-weight Qwen3-shaped model: 28 layers, hidden size 256, vocabulary 2,048;
- a 2,048-token prompt;
- six rounds each of gap 0 and gap 1000, in this seat (utility clamp).

| Gap | Realized gap, ms | Sleep part (`gap_end − prefill_complete`), ms | Post-gap host work (`decode_submit − gap_end`), ms |
| --- | --- | --- | --- |
| 0 | 0.86-1.01 | 0.006-0.012 | 0.86-1.00 |
| 1000 | 1000.99-1001.21 | 1000.024-1000.034 | 0.96-1.18 |

After the idle, the post-gap work is about 0.17 ms longer, so it does not explain the S0 residual. The
residual fits a larger leeway on the MBP's 1 s sleep than on its 0.65-1 s phase waits, but that is an
inference, not measured. With the critical timer the sleep part no longer depends on leeway. On the MBP
the expected sync1000 gap is 1000 plus about 1 ms, the sync0 path cost.

## Other sleeps on the N1 path

Only `sleep_until`'s two callers carry a millisecond bar. The other sleeps:

| Site | What it waits for | Bar | Effect of leeway |
| --- | --- | --- | --- |
| `n1_timing.start_phase` (quiet wait plus phase) | the first grid target ≥ 0.65 s after the quiet start | phase_wait 0-5 ms | fixed here |
| `SynchronizedSampler` sync gap | 1000 ms after the fence returns | 1000 ± 5 ms | fixed here |
| `controller` warmup settle, post-window dwell, settle before idle, admission backoff | durations | none; the records use actual stamps | waits run longer |
| runner `wait()` (`cadence_legs_runner.py:415`) | dwell and cooldown durations, polling feeds | none | polls land later |
| soak inventory grid (`cadence_r1_runtime.py:377`) | a 1 s sampling grid | none; late sweeps skip ticks by design | samples land later |
| soak heater duty loop (`cadence_r1_runtime.py:1412`) | a GPU duty cycle per second | none (`soak_pass` = soak rc 0 and a soak reference) | the duty share shifts slightly |
| watchdog and cleanup waits | deadlines and signals | none | none that matters |

The quiet-records bar (at least three whole native records between the quiet start and the prefill
start) depends on the target, not the sleep: the target is unchanged, and an earlier wake only shortens
an overshoot.

## Effect on the analysis_commit

`_analyse_committed` runs `git diff --quiet <analysis_commit> -- joulewise
scripts/paper/partial_record_enclosure.py` against the checkout that runs the close
(`joulewise/n1_edge_analysis.py:2283`). This PR changes `joulewise/adapters/n1_timing.py`, so
`analysis_commit` cannot stay `48ad76d32` under A3. PR B must move it to this PR's merge commit or later,
and `joulewise/` must not change again before the close.

## Not shown here

- **The MBP.** The real-clock evidence is from the Air under a utility clamp.
- **The real span chain.** The real-clock S0 drive through the item's Arm and Check blocks is A3 step 4,
  after PR B.
- **The local test budget.** Locally I ran:
  - `tests.test_n1_edge_harness`;
  - `tests.test_n1_edge_inputs`;
  - `tests.test_n1_environment_preflight`;
  - `tests.test_n1_soak_imports`;
  - `tests.test_n1_edge_analysis`.

  Hosted CI runs the full suite. `tests.test_magistrate_desk_fence` needs `/bin/ps`, which the seat
  denies.

## Blinding

No custody, energy, power, meter, transcript, sealed or restricted data was opened. I read only:
- the public text of RUN_STATE item 766;
- the code;
- the §10 smoke-bar procedure text.

Every measurement here is from synthetic sleeps and a random-weight model.
