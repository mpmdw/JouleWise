# Schedule full CI by worker and keep shared setup together

## What changed

The last worker determines when a job finishes. The earlier planner
balanced job totals, then split each job again. The new planner sorts
the work by estimated duration and assigns each item to the lightest
worker across all 12 jobs. It then spreads those workers over the jobs.
It keeps 4 workers per job, starts no extra runners and leaves the
exclusive checks separate.

Some tests share expensive setup. A declared batch keeps those methods
on one worker, where unittest can reuse the fixture. Three suites also
get smaller independent units. Each renderer group has its own pinned
checkout and must report every expected inner success. The registration
check exercises the actual unittest dispatchers, including skips and
expected failures. Additional refusal tests keep the original cases and
assertions but divide the work by fault family.

## Test isolation under a new order

In a [larger scheduling trial](https://github.com/mpmdw/JouleWise/actions/runs/51810137592/job/160173203308),
a simulated recorder failure imported the driver while the test had
replaced `subprocess.Popen`. The driver imported `t0_rehearsal` for the
first time under that patch. Its `ObservedProcess` subclass became a
mock even after the fixture restored `Popen`. Thirteen tests in the next
module errored and the final gate failed. We exclude this run from
successful timing estimates.

The fixture now imports that subclass before installing its fakes and
checks the inheritance after the refusal. In a fresh Python process,
run the recorder failure first and only then load
`test_v5_pack_rehearsal`. Loading both suites up front masks the defect.
The old fixture gave one `ValueError` and twelve `StopIteration` errors
on both Python 3.13 and 3.14. Both interpreters passed all 15 subsequent
tests with the change. Running the entire preceding module first also
passed with its four platform skips. The global patches still intercept
the same calls.

## What the timings mean

The full suite reads `shard_seconds_by_module` for scheduling.
Quick still reads `seconds_by_module`. Substituting the new weights in
the Quick filter would change its membership. Unmeasured full-suite
modules receive the larger of 30 seconds or the upper quartile of
the group estimates when the map is built. Discovery still controls
the list of tests. The reusable workflow retains the old planner for
older checkouts that lack the new API.

The input is five hosted Arm runs of the same test revision
`da8d275e7e9ab2cef0c4aaf8b7725baf8ccb5c35` with different assignments.
[51794210659](https://github.com/mpmdw/JouleWise/actions/runs/51794210659), [51796343130](https://github.com/mpmdw/JouleWise/actions/runs/51796343130), [51798978240](https://github.com/mpmdw/JouleWise/actions/runs/51798978240), [51802089516](https://github.com/mpmdw/JouleWise/actions/runs/51802089516), [51802617379](https://github.com/mpmdw/JouleWise/actions/runs/51802617379).
The runs used 154 ordinary jobs in total. Group times include the setup
the worker actually paid. Where one log entry covers a batch, divide
its total equally among members up to millisecond rounding. Individual
member values are estimates. Keep each batch together when repacking.

To reduce runner effects, start with each group's median time. Estimate
each runner's relative speed from groups observed separately on other
runners, leaving that runner out of its reference. Adjust durations,
recompute medians and repeat with damping. The minimum scheduling
weight is 0.001 seconds. The data cover 762 groups over 853 units.
734 appeared separately in all five runs. One appeared only twice.
The current tree has an additional module.

As a check, withhold one run at a time and compare the predicted
fraction of each machine's work assigned to each of its four workers
against the observed fractions. The mean absolute error across the
five folds was 1.12 percentage points for raw medians and 0.69 with
the adjustment. Shared observations and slow outliers still limit the
estimate. This checks relative balance. It cannot predict queue delays,
runner speed on the next PR or total wall time.

## Independent checks

- [Refusal split](https://github.com/mpmdw/JouleWise/actions/runs/51765356657). A hosted comparison took 335 seconds for
  the last of three original jobs and 126 seconds to the last of 13
  parallel jobs. The same 438 refusal outcomes were observed. Summed
  active runner time rose from 750 to 1,206 seconds, including the
  additional runner setup in this isolated experiment.
- [Renderer split prototype](https://github.com/mpmdw/JouleWise/actions/runs/51756872533). The longest module time fell from
  [264.625](https://github.com/mpmdw/JouleWise/actions/runs/51754129585/job/159993651683) to 95.561 seconds. The job span fell from 305 to 131 seconds.
  Summed module times grew by 9.7%, from 264.625 to 290.196 seconds.
  Active runner time grew from 297 to 398 seconds. The final version adds
  isolation and dispatch checks. On macOS four concurrent launches
  completed all 46 inner tests in 76.57 seconds on Python 3.13 and
  80.46 seconds on 3.14 without leaving registered fixture checkouts.
- Registration groups. A local replay preserved the 20 cells, 352
  registrations and 367 mapped entries after normalizing temporary paths.
  The longest unit fell from 129.98 to 34.84 seconds. Total work rose
  from 164.85 to 196.68 seconds because workers repeated setup.
- Both workflow bodies produced identical assignments in local dry runs
  at 12 and 31 jobs with four workers. The current 12-job plan covered
  854 units, including 1,943 methods across 30 split modules. A replay
  against the earlier planner exercised the reusable fallback. Local
  checks substituted the worker launch and package install in those dry
  runs. The live job logs are the check of actual execution.

The component comparisons used different degrees of parallelism.
They cannot be added or treated as end-to-end savings. The four-minute
trials also changed setup and runner count. This change alone keeps 12
jobs. Check both primary and reusable CI for the full ordinary test list,
skip reasons, Quick membership and exclusive tests.

## Comparison window

The reference is the median of these 11 successful primary Arm runs,
from completion of change classification to the last ordinary test job.
It includes runner wait. Active time is the sum of the ordinary jobs'
start-to-finish durations. The longest step excludes setup. The runs
provide a historical
reference, with hardware and other changes as possible confounders.

| Run | Elapsed (s) | Active (s) | Longest unit-test step (s) |
| --- | ---: | ---: | ---: |
| [51799439357](https://github.com/mpmdw/JouleWise/actions/runs/51799439357) | 973 | 6693 | 928 |
| [51797097498](https://github.com/mpmdw/JouleWise/actions/runs/51797097498) | 833 | 6194 | 636 |
| [51796805826](https://github.com/mpmdw/JouleWise/actions/runs/51796805826) | 968 | 6733 | 924 |
| [51794737739](https://github.com/mpmdw/JouleWise/actions/runs/51794737739) | 783 | 5957 | 738 |
| [51792547189](https://github.com/mpmdw/JouleWise/actions/runs/51792547189) | 658 | 6080 | 612 |
| [51788883206](https://github.com/mpmdw/JouleWise/actions/runs/51788883206) | 749 | 6298 | 619 |
| [51783306136](https://github.com/mpmdw/JouleWise/actions/runs/51783306136) | 1004 | 6809 | 958 |
| [51780915828](https://github.com/mpmdw/JouleWise/actions/runs/51780915828) | 663 | 5430 | 600 |
| [51777710661](https://github.com/mpmdw/JouleWise/actions/runs/51777710661) | 573 | 5710 | 530 |
| [51800071799](https://github.com/mpmdw/JouleWise/actions/runs/51800071799) | 765 | 5693 | 542 |
| [51803122056](https://github.com/mpmdw/JouleWise/actions/runs/51803122056) | 708 | 6328 | 541 |
| Median | 765 | 6194 | 619 |

At 130 full runs per 30 days the reference represents 27.63 hours of
waiting and 223.67 hours of active runner use for the ordinary suite.
The PR records the comparison on the candidate. Standard public
GitHub-hosted runners imply no cash saving.
