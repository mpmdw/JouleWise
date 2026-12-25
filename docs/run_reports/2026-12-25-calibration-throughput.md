# Faster calibration-exits CI job

The exclusive `tests.test_calibration_exits` job runs 73 independent command-line
witness cases one after another. On a GitHub-hosted runner this change runs them
in up to four worker processes inside the same job. Other environments default to
serial execution. All 48 existing test ids, all 73 cases and every time limit are
unchanged. Five small tests cover the worker code.

**The first hosted trial took 280.299 s, down from 779.444 s.** That is
64.0% less time for the unittest step. The [first trial log](https://github.com/mpmdw/JouleWise/actions/runs/51730227737/job/159917546610)
has one start and one pass for each of the same 73 cases. It lists the 48
baseline test names and four new ones. The next revision adds one test of
failure cleanup and checks worker exits with status zero. The PR tracks its
hosted time separately. The earlier estimate below understates the observed
gain on that first pair of runs. Load and scheduling vary.

## Where the time goes

Source: the timestamped log of
[job 159874630119](https://github.com/mpmdw/JouleWise/actions/runs/51717011610/job/159874630119).

| Part | Seconds |
|---|---:|
| Whole job step | 779.4 |
| 73 witness cases | 636.4 |
| 12 of those that run a full synthetic writer | 515.3 |
| Everything else | 143.0 |

A profile of one full synthetic writer on the M3 Max showed 20.0 s of CPU in
20.6 s of wall time, nearly all in the pulse estimator. That is production code
and is unchanged, so the gain has to come from using more cores.

## What changed

All code changes are in `tests/test_calibration_exits.py`.

* `_run_in_processes` uses the standard library's `ProcessPoolExecutor` with
  spawned processes. It hands out one case per free worker and returns results in
  table order. Threads would not work, because sandbox teardown checks a
  process-wide sampler registry.
* Cases start from the end of the table, where the long ones are. With the
  recorded times and ideal scaling this finishes in 170 s, against 181 s from the
  start of the table and 163 s for longest first.
* `LIVE_WRITER_CONTENTION` runs alone before the pool starts, because its lease
  holder has only 2 s to become ready.
* Fixture repositories no longer commit copied `__pycache__` files, which stay on
  disk. Git add and commit took 0.315 s instead of 0.645 s (medians of six on the
  M3 Max).

Parallel running needs `GITHUB_ACTIONS=true` and
`RUNNER_ENVIRONMENT=github-hosted`. `JW_CALEXITS_WORKERS` allows an explicit
choice from 1 through 4. The serial setting is 1. Each spawned worker registers
how to send read-only evidence to the parent. Importing the test module
leaves the parent process's serialization rules unchanged.

## Failure behavior

| Event | Result |
|---|---|
| A case fails | Its own teardown runs as before. The parent fails with the original exception and the case, and starts nothing more. Running cases finish. |
| A case leaves a writer running | The worker reads its own registries after the case and fails it. |
| A worker process dies | The job fails with `BrokenProcessPool`. The executor also stops its other workers. |

The scheduler uses the existing owned-group cleanup guard on both success
and failure. It never chooses a process by name or command-line text. After a worker dies, writers it had
started can keep running until they finish. On a hosted runner GitHub discards
the machine. An earlier unpublished design relied on matching process text. That was
insufficient proof of ownership and the design was withdrawn.

## Checks run on the M3 Max

At most two workers, low priority, fresh temporary directories.

* Eight short synthetic cases gave the same codes, order, execution counts and
  preservation results serially and with two workers.
* The new tests cover result order, read-only evidence, a failing case, a dead
  worker, a leaked writer and the hosted-only default.
* Two deliberate faults were caught: queueing every case at once, and returning
  results in completion order.
* The corpus owner, public-launch, receipt provenance, lease marker, session
  refusal and Git fixture tests passed.
* No worker process or temporary file was left behind.

The 14 long cases, the four tests that need all 73 cases and the complete module
were not run with this version.

## Hosted estimate

`S` is the speedup of CPU work from four workers on four virtual CPUs. It is the
one unknown. Fixed waits are kept separate.

| S | Slow run, 779 s | Fast run, 517 s |
|---:|---:|---:|
| 2.0 | 455 s (1.7x) | 298 s (1.7x) |
| 2.5 | 397 s (2.0x) | 262 s (2.0x) |
| 3.0 | 358 s (2.2x) | 238 s (2.2x) |

The fast column scales the slow run's CPU time, because only the total of the
fast run was available.

## CI validation

1. Run the unchanged job on a PR. Expect `Ran 53 tests`, with 73 `CASE START` and
   73 `CASE PASS` lines for distinct codes. Interleaved `CASE` lines show that the
   workers were used.
2. Rerun it at least four times and compare the median with earlier runs. Treat a
   new timeout as a defect in this change.
3. Record the measured median here, including if it is below 2x.
4. Then update the 820.019 s weight in `scripts/test_timings.json` and the
   workflow comment that says the module runs sequentially. Keep the same 30-minute job limit.

If the median falls short, the next step is to run the two independent captures
of the producer-delay test side by side. That should save roughly 35 s on a slow
runner.

## Risks

* The test writer reports other visible sampler processes at teardown. A sibling
  fixture can appear in this diagnostic. Parallel cases can have different
  stderr digests and event rows than serial cases. Each case must still meet
  its own assertions. The separate byte-equality test runs serially with its
  own fixed census.
* Four busy workers slow every stage. Pulse detection is silent for roughly 35 s
  on a slow runner alone and perhaps 70 s beside three others, against the
  unchanged 120 s idle limit. Exceeding it fails the job and hides nothing.
* When a worker dies, the case named in the error may be any that was running.
  The `CASE START` lines without a `CASE PASS` show all candidates.
* After a failed case, each of the four corpus tests still rebuilds the corpus,
  as before.
