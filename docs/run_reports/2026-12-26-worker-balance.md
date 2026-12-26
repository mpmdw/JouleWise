# Balancing the last workers in full CI

On the [main push after #1135](https://github.com/mpmdw/JouleWise/actions/runs/51896669830),
the last ordinary test job finished in 231 seconds. The last exit job
finished in 225 seconds. The required check took another 10 seconds
including its queue. A change to ordinary jobs could save at most six
seconds on that particular run if the other times held.

The timing map gives the existing scheduler updated estimates of
how long tests take. The matrix stays at 32 jobs with four workers each.
The estimates have no effect on which tests Quick selects.

## How to reproduce the estimates

Use the worker summaries on the 32 ordinary Arm jobs of each of
[51890673044](https://github.com/mpmdw/JouleWise/actions/runs/51890673044),
[51894680230](https://github.com/mpmdw/JouleWise/actions/runs/51894680230)
and [51895295070](https://github.com/mpmdw/JouleWise/actions/runs/51895295070).
The earlier commits use the same layout. Their test inventories differ
slightly. The last run includes the four routing tests from #1135.

1. Use the base timing map to recover each worker's units. Match the
   observed module time to the units of that module on the worker.
   Divide the observed time by the sum of their old weights.
2. For each job, take the median of the positive ratios for groups
   estimated at five seconds or more. If there are fewer than four,
   use groups estimated at one second or more. All jobs had four.
   For each run take the median of job ratios at least 0.835, following
   the earlier [Arm speed correction](2026-12-26-test-fixtures.md).
   Multiply each time by that run median and divide by its job ratio.
3. Use the median corrected time over the three runs. Update a group
   only when it is a single unit or one whole declared batch, its old
   estimate is at least three seconds and the absolute change reaches
   both five seconds and 10% of the old value. Retain each unit's share
   of the old batch and round each estimate to the nearest millisecond.
   Sum the revised parts for each changed split module.

This updates 62 groups across 51 modules. Of the 124 changed unit
weights, 58 increase and 66 decrease. A second implementation
recomputed all of them from the 96 job records.

## Replay and sensitivity

Reassign the measured group times to the new schedule. Where a worker
ran multiple units of a module together, allocate its total in proportion
to their original weights. Compare the old and new slowest worker on
each job. Shift that job's end by the difference, retaining its setup
and queue. Wait for the last dependency, then keep the original wait
and run time of the final check.

In the first replay, times move with the groups. In the second, also
multiply each time by the destination job's speed ratio divided by the
source job's. The last two columns are predictions in seconds from
workflow creation to the last job. The observed column is elapsed time.

| Run | Used to estimate weights | Observed | Same time | Adjusted for destination |
| --- | --- | ---: | ---: | ---: |
| [51887963643](https://github.com/mpmdw/JouleWise/actions/runs/51887963643) | No | 303 | 296.54 | 306.38 |
| 51890673044 | Yes | 296 | 276.15 | 281.69 |
| 51894680230 | Yes | 270 | 263.51 | 263.51 |
| 51895295070 | Yes | 402 | 386.45 | 397.54 |
| [51895295120](https://github.com/mpmdw/JouleWise/actions/runs/51895295120) | No | 454 | 444.40 | 443.60 |
| 51896669830 | No | 241 | 235.00 | 235.00 |

The fixed proposal saves a median of about eight seconds in the first
replay and six in the second. In the latter, one run takes 3.38 seconds
longer. Refitting on every three of the six runs and testing each fit on
the other three gives 60 comparisons. The first model improves 60, the
second improves 50 and slows one by as much as 4.97 seconds. The six
runs were already visible. These comparisons reuse the same records
and cannot supply independent confirmation.

## Verification and risk

Both Python 3.13 and 3.14 passed 95 scheduler and selection tests.
All 824 units appear exactly once, all 28 batches stay together,
and both exclusive modules stay separate. The expected set remains
27,853 ordinary cases in 560 modules, with the same 304 Quick modules.

Placement changes for 816 units, including 796 that change jobs.
The number of times workers visit a module rises from 726 to 731.
Nine jobs need the schema dependency, up from eight. Setup reuse,
test order, hardware and queues can change the result. Inspect the
hosted names, skipped cases, elapsed times and runner occupancy
before accepting this schedule. To restore the old assignments,
revert only the timing map.
