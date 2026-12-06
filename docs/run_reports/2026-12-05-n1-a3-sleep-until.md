# N1 A3: sleep_until on one critical timer, 2026-12-05/06

The S0 smoke under amendment A2 (pin `e8858b3fd`) returned `S0_NO_GO` (RUN_STATE 766). Everything
structural passed, but two §10 smoke bars failed:
- **phase_wait:** every wait overshot by 7.09-7.17 ms, against the 0-5 ms bar;
- **sync1000:** the gaps were 1012.1-1014.3 ms, against 1000 ± 5.

This builder task (Claude Opus 5.5, branch `fix/2026-12-05-n1-sleep-until`) fixes the harness as the lead
ruled: the bars stay as registered, and the wait does not spin.

**Round 2 (2026-12-06, Sol's review, CHANGES_REQUIRED).** The first head, `c8052b24d`, halved the wait on
a fresh critical timer each step. Sol found that it woke the timing thread 10-11 times per 650 ms wait
and raised the CPU per wait about sevenfold at default QoS. Sol also found that the combined
registration-and-wait call spun on a refused timer and re-armed the timer on a signal. This revision
replaces the halving loop with one timer per wait, separates registration from waiting, and fails
closed. The sections below describe the revised head.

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

On macOS, with the real `SystemClock`, `sleep_until` now does this:
1. It opens one private kqueue for the call.
2. It arms one one-shot `EVFILT_TIMER` for the whole remaining time, in nanoseconds, with `NOTE_CRITICAL`.
   That flag asks the kernel for minimal coalescing of this timer.
3. It blocks once until the timer fires. The thread wakes once per wait.
4. It rechecks the monotonic clock. A wait that ended early waits again for the remainder on the same
   queue. More than `MAX_TIMER_WAITS` (4) waits in one call raise `TimerError`. No early return was seen
   in any run.

Registration and waiting are separate `kevent` calls (`_critical_wait`):
- **Registration** passes the timer with zero output slots and a zero timeout. With no slot, xnu returns
  a refused change as the call's own error instead of an event, and never waits
  (`bsd/kern/kern_event.c:8189-8208` at `xnu-12377.121.6`). CPython raises that as `OSError`. An
  `EV_ERROR` event, if one ever came back, raises `TimerError`. Nothing retries a refused timer, so it
  cannot spin.
- **The wait** passes no changes and one output slot. When a signal interrupts it, CPython 3.13 checks
  signals and calls `kevent` again with the same arguments (`Modules/selectmodule.c:2362-2381` at
  `v3.13.1`). With no changes, that retry waits on the timer already armed and does not re-arm it. With
  the first head's combined call, the retry re-registered the relative timer and restarted it.
- **The fired event** must be the timer itself (ident 0, `EVFILT_TIMER`), or the call raises.

The lead allowed an absolute deadline (`NOTE_ABSOLUTE`) or a recomputed remainder. I kept the relative
timer and recompute the remainder:
- Each timer is armed once, and nothing re-arms it, so a signal cannot restart it.
- Each repeat computes its remainder from the same monotonic clock that sets the deadline and measures
  the overshoot.
- An absolute timer would need the deadline converted into the kernel timer's clock (mach or continuous
  time). That is a second clock that the bars do not read.

Any other clock, such as `FakeClock`, a subclass, or a non-macOS `SystemClock`, sleeps the whole remainder
with its own `sleep` and rechecks. `joulewise/clock.py` is pinned in many registries, so it is not
touched.

`critical_timer_check()` is the interpreter and kernel check for the measurement Mac (see "The
measurement Mac"). It requires:
- the kqueue API;
- one real 0.65 s wait that takes exactly one timer wait and ends 0-5 ms late;
- that a timer with two time units raises at registration.

## Wake-ups and CPU per wait

The quiet wait and the sync gap now wake the thread once per wait, as at the pin. The first head woke
it 11 times.

The probe is `tmp/a3/r5/probe.py` in the builder seat. It ran at this head (`f533e496e`) under the
seat's utility clamp. In one process, interleaved, it compares three versions of `sleep_until`:
- this head;
- the first head, `c8052b24d` (halving);
- the S0 pin, `e8858b3fd`.

Process CPU is `getrusage(RUSAGE_SELF)` user plus system time, around one direct 0.65 s wait, for 30
waits per version. Blocking calls were counted on 6 separate, instrumented waits per version, so the
counting cost stays out of the CPU figures.

| Version | Blocking calls per 0.65 s wait | Process CPU per wait, µs (min / median / max) | Thread CPU, median µs | Lateness, ms |
| --- | --- | --- | --- | --- |
| this head | 1 | 56 / 184 / 239 | 192 | 0.064-0.200 |
| first head `c8052b24d` (halving) | 11 | 653 / 945 / 1431 | 954 | 0.038-0.234 |
| S0 pin `e8858b3fd` | 1 | 96 / 134 / 263 | 146 | 26.7-146.9 |

**Where the extra CPU comes from.** This head spends about 50 µs more than the pin's single `time.sleep`.
That cost is the critical-timer path, not the split into two calls. A second interleaved run, 24 waits
each, gave these medians:

| Variant | Median CPU per wait, µs |
| --- | --- |
| this head | 177 |
| Sol's one-call prototype (one combined call per remainder) | 164 |
| this head's split calls on one long-lived kqueue | 177 |
| plain `time.sleep` | 118 |

A long-lived kqueue saves nothing. So each call opens its own queue and closes it, with no state to
share across threads or a fork.

**Default QoS.** This seat cannot reach default QoS (see "The leg's QoS"). Sol's review seat measured it
from a LaunchAgent at `QOS_CLASS_DEFAULT`, with 17 waits each:

| Version | Blocking calls per wait | Median CPU per wait, µs | Lateness, ms |
| --- | --- | --- | --- |
| the first head (halving) | 10-11 | 684 | 0.028-0.070 |
| the pin | 1-5 | 97 | 0.019-7.090 |
| Sol's single-timer prototype | 1 | 127 | 0.072-0.175 |

That prototype is the same design with one combined call. It is not this head's exact code.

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
    unchanged;
  - latency and throughput tiers 0 (`taskpolicy -l 0 -t 0`) left it unchanged too;
  - the seat cannot start a launchd job (`launchctl bootstrap` returns error 5, and `launchctl submit`
    fails), so it cannot reach default QoS.

  So the Air evidence below was measured at a harsher tier than the leg's. The default-QoS figures come
  from Sol's review seat, which ran its probes as a LaunchAgent.

Sleep overshoot in this seat (utility clamp, round 1), in ms:

| Request | `time.sleep` median / max | kqueue timer, no flag, median / max | kqueue `NOTE_CRITICAL`, median / max |
| --- | --- | --- | --- |
| 0.5 ms | 3.25 / 4.02 | 2.32 / 4.02 | 0.016 / 0.023 |
| 2 ms | 13.5 / 16.0 | 13.4 / 15.9 | 0.018 / 0.024 |
| 10 ms | 71.7 / 79.1 | 78.6 / 79.9 | 0.021 / 0.034 |
| 100 ms | 142.6 / 148.3 | 150.0 / 150.0 | 0.030 / 0.252 |
| 650 ms | 143.2 / 149.7 | 149.0 / 149.7 | 0.037 / 0.070 |
| 1000 ms | 143.4 / 147.2 | 147.6 / 149.9 | 0.029 / 0.038 |

## The measurement Mac (25G83)

The MBP runs macOS 26.6.2, build 25G83, with the pinned venv's Python 3.13.1 (RUN_STATE item 765's
Setup line and the BYTES session record). This seat cannot reach it. The sources show that the primitive
exists there:
- **CPython `v3.13.1`, `Modules/selectmodule.c`.** `select.kqueue`, `select.kevent` and
  `kqueue.control(changelist, maxevents, timeout)` are built on macOS. The constants
  `KQ_FILTER_TIMER`, `KQ_EV_ADD`, `KQ_EV_ONESHOT` and `KQ_EV_ERROR` are exported (`:2772-2790`). The
  control loop calls `kevent(self->kqfd, chl, nchanges, evl, maxevents, ...)` and, on `EINTR`, checks
  signals and retries with the same changelist (`:2362-2381`). Python does not export the timer `NOTE_*`
  flags, so the module defines them.
- **xnu `xnu-12377.121.6` (the newest published macOS 26 kernel source).**
  - `bsd/sys/event.h:310-326`: `NOTE_NSECONDS` is `0x00000004` and `NOTE_CRITICAL` is `0x00000020`
    ("system does minimal timer coalescing"). `EVFILT_TIMER` is `-7`, `EV_ADD` `0x0001`, `EV_ONESHOT`
    `0x0010` and `EV_ERROR` `0x4000`.
  - `bsd/kern/kern_event.c:1396-1452` (`filt_timervalidate`): exactly one time unit is allowed, and two
    give `EINVAL`.
  - `:1639-1640` (`filt_timerarm`): `NOTE_CRITICAL` arms the callout with
    `THREAD_CALL_DELAY_USER_CRITICAL`.
  - `:8189-8208`: with no output slot, a registration error is returned as the call's error, and the
    call waits only when it has output slots.

The Air ran the same code on Homebrew Python 3.13.18 (Darwin 24.6.0). These sources describe 25G83; they
are not a run on it.

**What the S0 item's Preflight must check on the MBP before the first wait.** It must run, with the
pinned `PY` in the pinned clone:

```sh
"$PY" -B -c 'import json; from joulewise.adapters.n1_timing import critical_timer_check; print(json.dumps(critical_timer_check()))'
```

It must stop the block on any nonzero exit, and on any output other than one JSON line with `"ok": true`,
`"waits": 1` and `"refused_timer": "OSError errno 22"`. It takes about 0.7 s, opens no file and spawns
nothing. It runs before the census, so it is not in the quiet window.

## Tests

`tests/test_n1_edge_harness.py`:

- **`SleepUntilTests`.** These run everywhere, including the Linux CI. They use a fake kqueue (`TimerQueue`)
  on a `FakeClock` that fires each timer at its armed time plus a chosen lateness.
  - **The model reproduces the NO-GO.** The A3 leeway model, `min(cap, 0.5 × request)`, gives 7.1 ms at
    the pin's algorithm with a 10.1 ms cap, and 4 ms with a 7 ms cap.
  - **One registration and one wait.** On 211 waits, including tiny remainders, each call makes exactly
    two `control` calls:
    - the registration, with zero output slots and timeout 0;
    - the wait, with no changes, one slot and no timeout.

    The kevent is `(0, EVFILT_TIMER, EV_ADD|EV_ONESHOT, NOTE_NSECONDS|NOTE_CRITICAL, ceil(ns))`. The
    overshoot equals the timer's lateness, for 0, 0.1, 0.25 and 4.9 ms. The queue is closed.
  - **Early waits.** A wait that ends early waits once more and ends on time. A timer that always ends
    early raises `TimerError` after exactly 4 waits.
  - **Refused timers.** These four cases each raise at once and close the queue:
    - an `OSError` at registration (one call);
    - an `EV_ERROR` event at registration (one call);
    - an `EV_ERROR` event from the wait;
    - a wait that returns some other event.
  - **The bars.** Through `start_phase` and `SynchronizedSampler`, each sleep makes exactly one wait.
    `wait_overshoot_ms` is within [0, 1] at every phase, and the sync1000 gap is within [1000, 1001] ms.
  - **Other clocks.** They sleep the remainder in one request, and an early-waking clock never ends early.
  - **Dispatch.** Only an exact `SystemClock` on `darwin` takes the timer path. Off macOS,
    `critical_timer_check` raises.
- **`CriticalTimerKernelTests`.** These run on macOS only; CI skips them. They use the real kernel and take
  about 1 s.
  - **A refused timer.** Two time units (`NOTE_SECONDS|NOTE_NSECONDS`) raise `OSError` errno 22 at once,
    with under 5 ms of thread CPU. Sol's probe of the first head spent 19.95 ms of CPU in 5,918 calls
    over a 20 ms wait.
  - **Signals.** Four `SIGALRM`s sent to the main thread during a 150 ms wait leave one wait and a 0-5 ms
    overshoot.
  - **CPU.** A 0.3 s wait takes one wait and under 5 ms of process CPU.
  - **The Preflight check.** `critical_timer_check` passes.
- **`RealClockTests`** are opt-in with `JOULEWISE_N1_REAL_CLOCK=1` on macOS; CI skips them. They run
  120 phase waits through `start_phase` and 24 sync1000 gaps through `SynchronizedSampler`, then check
  the registered bars. They now also record each phase wait's process CPU.

**Mutation check.** Each of these source mutations fails the timing tests above; the log is
`tmp/a3/r5/mutation.log` in the builder seat:
- the combined registration-and-wait call of the first head;
- dropping the `EV_ERROR` check;
- halving the wait;
- dropping the 4-wait cap;
- dropping the fired-event check;
- dropping `NOTE_CRITICAL`;
- swallowing a registration `OSError`.

The unmutated module passes.

## Real-clock results on the Air

All runs here are on the Air: Mac16,13, macOS 15.8.3 (Darwin 24.6.0), Homebrew Python 3.13.18. They ran
under the seat's utility clamp (`pthread_get_qos_class_np` reported `0x11`). The bars are the §10 smoke
bars: phase_wait 0-5 ms, and sync1000 1000 ± 5 ms.

There were two kinds of run:
- **`RealClockTests`** at this head, `f533e496e`. Its control is the same test file run in a worktree at
  the S0 pin, `e8858b3fd`, with this head's `tests/test_n1_edge_harness.py` copied in.
- **The probe** (see "Wake-ups and CPU per wait"). It runs the three versions interleaved in one
  process.

The phase targets were 0.650-1.000 s after the quiet start.

| Run | Phase waits | Lateness, ms (min / median / max) | Outside 0-5 ms | sync1000 gaps | Gap, ms (min / median / max) | Outside 1000 ± 5 | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| this head, `RealClockTests` | 120 | 0.077 / 0.174 / 0.263 | 0 | 24 | 1000.076 / 1000.247 / 1000.285 | 0 | pass |
| this head, probe | 120 | 0.071 / 0.158 / 0.221 | 0 | 24 | 1000.180 / 1000.215 / 1000.413 | 0 | pass |
| first head `c8052b24d`, probe | 120 | 0.018 / 0.053 / 0.100 | 0 | 24 | 1000.081 / 1000.112 / 1000.159 | 0 | pass |
| control: pin `e8858b3fd`, `RealClockTests` | 120 | 2.026 / 136.972 / 147.111 | 118 | 24 | 1072.049 / 1134.318 / 1146.984 | 24 | fail |
| control: pin `e8858b3fd`, probe | 120 | 40.866 / 139.397 / 147.110 | 120 | 24 | 1058.064 / 1140.247 / 1146.907 | 24 | fail |

No run of this head returned early: the smallest lateness is 0.071 ms. The single timer ends about
0.1 ms later than the halving loop, and about 4.7 ms inside the bar. The control fails as the test
expects, on its first wait over 5 ms (147.111 ms). Under this clamp the pin's leeway is the 150 ms cap,
not the MBP's 7 ms.

`RealClockTests` also records the process CPU of each phase wait through `start_phase`. That figure
includes the stamps and the witness as well as the wait. The median was 271.5 µs at this head and
207.0 µs at the pin.

**Default QoS (Sol's review seat).** Sol ran a LaunchAgent at `QOS_CLASS_DEFAULT`, with 204 phase waits
and 26 sync1000 gaps per row:

| Version | Lateness, ms (min / median / max) | Outside 0-5 ms | Gap, ms (min / median / max) | Outside 1000 ± 5 |
| --- | --- | --- | --- | --- |
| first head `c8052b24d` | 0.020 / 0.053 / 3.172 | 0 | 1000.059 / 1000.099 / 1000.325 | 0 |
| pin `e8858b3fd` | 0.024 / 2.068 / 7.115 | 57 | 1000.078 / 1002.020 / 1007.175 | 6 |

At default QoS, Sol measured the single-timer design, as a one-call prototype, only on direct 0.65 s
waits. It was 0.072-0.175 ms late in 17 trials at default QoS, and 0.044-0.149 ms late in 17 under
utility. All 34 met the 5 ms bar.

Sol's split-registration prototype passed 12 phase waits (0.047-0.057 ms) and 12 gaps
(1000.062-1000.192 ms) under utility. This head's exact code has not run at default QoS (see "Not shown
here").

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

This ran in round 1, with the first head's wait. The post-gap work does not depend on the wait.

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

**The quiet-records bar can move.** That bar needs at least three whole native records between the quiet
start and the achieved prefill start (`scripts/n1_leg_runtime.py:51`). The fix leaves the target
unchanged. It moves the achieved prefill start about 7 ms earlier on the MBP, and the count uses that
achieved stamp. So a record that ended inside the old 7 ms overshoot no longer counts. Sol's synthetic
grid shows it: the same 100.650 s target gives three whole supports at the old 100.6571 s return and
two at the new 100.6501 s return. The count for the re-issued smoke is not certified by the target, only
by the smoke itself. Item 766's S0 passed `quiet_records_pass` with the old overshoot.

## Effect on the analysis_commit

`_analyse_committed` runs `git diff --quiet <analysis_commit> -- joulewise
scripts/paper/partial_record_enclosure.py` against the checkout that runs the close
(`joulewise/n1_edge_analysis.py:2283`). This PR changes `joulewise/adapters/n1_timing.py`, so
`analysis_commit` cannot stay `48ad76d32` under A3. PR B must move it to this PR's merge commit or later,
and `joulewise/` must not change again before the close.

## Not shown here

- **The MBP.** The real-clock evidence is from the Air, mostly under a utility clamp. The 25G83 kernel and
  Python 3.13.1 are covered by the sources and by the Preflight check above, not by a run.
- **Default QoS at this head.** This seat cannot start a launchd job. The probe is staged as a LaunchAgent
  for anyone who can: `launchctl bootstrap gui/501 /private/tmp/jw-a3r5.lc104Z/local.joulewise.a3r5.plist` writes `default.json` next to it.
- **The real span chain.** The real-clock S0 drive through the item's Arm and Check blocks is A3 step 4,
  after PR B.
- **The local test budget.** Locally I ran:
  - the timing classes (`SleepUntilTests`, `CriticalTimerKernelTests`, `TimingTests`);
  - `tests.test_n1_edge_harness`, `tests.test_n1_edge_inputs`, `tests.test_n1_environment_preflight`,
    `tests.test_n1_soak_imports` and `tests.test_n1_edge_analysis`.

  Hosted CI runs the full suite. `tests.test_magistrate_desk_fence` needs `/bin/ps`, which the seat
  denies.

## Blinding

No custody, energy, power, meter, transcript, sealed or restricted data was opened. I read only:
- the public text of RUN_STATE items 765-768;
- the code and the CPython and xnu sources;
- Sol's review report and probes;
- the §10 smoke-bar procedure text.

Every measurement here is from synthetic sleeps and a random-weight model.
