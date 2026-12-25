# Full CI on 32 Arm runners

## Coverage and ordering

A full primary workflow now schedules 32 ordinary jobs, each with four workers. A short range still reports the twelve required shard names. The protected `calibration-exits-exclusive (3.13)` check runs even when a prerequisite failed or was skipped and requires the ordinary, exit and crash matrices to succeed. The separately required Quick check covers both the two-part full path and the three-part short path. Tests of the matrix and the coverage of its partitions also run in Quick.

The ordinary jobs can start as soon as the range is known. Full runs have 32 ordinary jobs, two exit jobs and two Quick jobs that can start together. Build and fences start independently. The three crash jobs wait for the build to finish and still run on a failed build when classification succeeded. Wheel installation waits for build and fences and requires a successful build. This leaves room for the longest jobs on the observed 40-runner pool. Other workflows can still take those slots. A CI-definition PR runs a second complete workflow and can take considerably longer than one primary.

Python compiles the same ordinary sources on four processes. Quick also prepares bytecode before its isolated module runs and verifies that the checkout stays clean. [Twelve paired runs](https://github.com/mpmdw/JouleWise/actions/runs/51813522718) put ordinary compilation at a median of 5.12 seconds on one process and 2.03 seconds on four. In [four two-part Quick comparisons](https://github.com/mpmdw/JouleWise/actions/runs/51823945720), compiling first reduced the slower part by a median of 14.1 seconds including compilation. These are step comparisons. They do not add directly to the workflow saving.

Only Arm scheduling estimates increase. The timing map records the source runs and the rules. The first update used paired overruns. The second required evidence across multiple placements. Replaying those estimates on later runs gave mixed results, so the table below measures the combined workflow. Assignment still comes from discovery, including undeclared methods of a split module. The planner uses the split weights for these modules. Their unsplit estimates have not been retimed and should be checked before removing a split.

## Hosted comparison

The first three rows are consecutive full primary pushes to main. The first followed the exit change, the second the temporary-path change and the third the crash change. The next three are consecutive isolated trials of the 32-shard layout. Each trial used a new branch with a read-only workflow, a checkout of its specified source commit and the classification job enabled. A new branch has no usable previous commit, so it takes the full path. The first trial predates an ordinary test of the crash preflight. The last trial used the job definitions first merged in [#1129](https://github.com/mpmdw/JouleWise/pull/1129). In all three, Quick waited for the build and the crash jobs did not. [Starting Quick first](#starting-quick-first) covers the current order. A later edit restores explanatory text in the timing map without changing any values used by the planner.

| Shards | Run | Jobs | Ordinary tests | Crash tests | Wall | Runner seconds |
|---:|---|---:|---:|---:|---:|---:|
| 12 | [51833676588](https://github.com/mpmdw/JouleWise/actions/runs/51833676588) | 25 | 28,532 | 20 | 9m29s | 6,682 |
| 12 | [51836188198](https://github.com/mpmdw/JouleWise/actions/runs/51836188198) | 25 | 28,532 | 20 | 9m26s | 6,703 |
| 12 | [51840020843](https://github.com/mpmdw/JouleWise/actions/runs/51840020843) | 26 | 28,533 | 21 | 9m14s | 6,300 |
| 32 | [51837320583](https://github.com/mpmdw/JouleWise/actions/runs/51837320583) | 45 | 28,548 | 21 | 4m16s | 7,307 |
| 32 | [51839441646](https://github.com/mpmdw/JouleWise/actions/runs/51839441646) | 45 | 28,549 | 21 | 4m31s | 6,629 |
| 32 | [51842870751](https://github.com/mpmdw/JouleWise/actions/runs/51842870751) | 45 | 28,549 | 21 | 4m19s | 7,293 |

Each workflow passed on the first attempt. Every run covered 585 ordinary modules with the same 231 skips, all 318 Quick modules, both exit groups with 53 methods and 73 witness cases, and the crash suite. The per-run comparison used the exact expected test names for each source revision and normalized the temporary inode number when comparing skip reasons. The first two main runs predate the extra crash method. [The range-checkout revision](https://github.com/mpmdw/JouleWise/pull/1128) then added ten ordinary tests, taking the count from 28,533 to 28,543. #1129 added six more.

Wall time runs from workflow creation to completion of the last job, including queues and the final check. Runner seconds sum job start to finish. The median wall time changed from **9m26s to 4m19s** (54.2% less). The different commits, changing runner speeds and branch creation make this an observational comparison. It cannot separate the effect of scheduling from other variations.

At [130 full runs](2026-12-25-schedule-arm-workers.md) per 30 days, applying the group means gives **20.33 → 9.46 hours waiting** and **236.95 → 255.53 active runner hours**. The estimate assumes a single primary per run. It excludes the additional self-test, simultaneous PRs, short ranges and any other activity. Standard public runners give $0 marginal savings.

## Starting Quick first

#1129 made Quick wait for the build. That wait helps on a full run, where every slot is in use, and only costs time on a short range. The crash jobs have more slack, so they now wait instead. They still run if the build fails.

Three short-range trials each ran three schedules side by side in one workflow, on the same source commit. All nine arms covered the same Quick modules. Times run from workflow creation to the last job of each arm.

| Run | Before #1129 | #1129 | Quick first |
|---|---:|---:|---:|
| [51848254997](https://github.com/mpmdw/JouleWise/actions/runs/51848254997) | 2m41s | 2m28s | 2m18s |
| [51848608477](https://github.com/mpmdw/JouleWise/actions/runs/51848608477) | 2m24s | 2m45s | 2m13s |
| [51848977774](https://github.com/mpmdw/JouleWise/actions/runs/51848977774) | 2m30s | 2m17s | 2m07s |
| Median | 2m30s | 2m28s | 2m13s |

Quick first finished ahead of both other schedules in every trial, by 10 to 32 seconds against #1129. Only part of that comes from the order. The wait for the build after classification was 6 to 21 seconds, and runner speed varied between arms.

A [full trial of the new order](https://github.com/mpmdw/JouleWise/actions/runs/51847698434) passed all 45 jobs in 4m34s with the same test names and skip reasons as main. The crash jobs finished at 3m05s, 78 seconds before the last ordinary job, so they did not set the finish time. The first [push of #1129 to main](https://github.com/mpmdw/JouleWise/actions/runs/51847003211) took 4m23s. One run of each cannot show a difference on the full route.

A PR that changes the CI definition starts a second full workflow, which competes for the same slots. There the new order can be slower, because the crash jobs join the queue later. On [this change's own PR](https://github.com/mpmdw/JouleWise/actions/runs/51850288924) they waited 123 to 191 seconds for a runner and finished last, so the primary took 6m03s. The [same run for #1129](https://github.com/mpmdw/JouleWise/actions/runs/51844730587) took 4m18s. Both passed. Runner timing also differed, so one pair does not isolate the cause.

## Operational limits

A runner that starts late, a slow checkout or one long worker can still set the completion time. In an [earlier 32-shard run](https://github.com/mpmdw/JouleWise/actions/runs/51835513340) a retry after a 60-second fetch timeout took the workflow to 5m12s. A [run before that timeout protection](https://github.com/mpmdw/JouleWise/actions/runs/51827188481) took 7m37s. Neither is a guarantee of future behavior. Track the actual primary and self-test times separately. On short ranges, Quick starts as soon as the range is known. The crash placeholders wait for the build, and the protected exit check waits for them. Compare the short route separately. If queueing outweighs the saving, revert the scheduling change together with its matrix tests. No change to branch protection is needed.
