# Shorten the crash matrix while preserving recovery checks

## What changed

One stage test previously occupied its own runner for about four minutes. The other runner finished the 19 remaining tests in just over two minutes. The stage test now forms two lists before fixture setup. It deals the seven reservation cases and the 64 other cases separately, giving 36 cases to one runner and 35 to another. Each runner still executes its own reservations on the main thread. A third runner keeps the other 19 methods together.

The test enumerates all applicable stage and slot pairs and checks the partition before setup. Both parts require all assigned outcomes, including the original preserved result on the part that owns it. The test loader and the split declaration check that both methods exist. The protected exit check waits for the entire crash matrix, including the third job. The two existing crash check names stay unchanged.

## Matched Arm comparisons

Each run launched the original two jobs and the proposed three on standard Ubuntu 26.04 Arm runners. Both used the same product code and preparation commands. The control was `83bb0aa0779e9a43fc43927066bdb7adb4f6b7e3` and the split was `e2a8929ea707f6cf277c5d9b27445989c222efcc`. The table measures the interval between the first job creation and the last completion within each group. Active seconds sum runner occupancy across the group. These trials measured the crash group alone.

| Actions run | Two jobs | Three jobs | Seconds saved | Active seconds before and after |
| --- | ---: | ---: | ---: | ---: |
| [First](https://github.com/mpmdw/JouleWise/actions/runs/51812128951) | 267 s | 172 s | 95 | 433 → 469 |
| [Second](https://github.com/mpmdw/JouleWise/actions/runs/51813533498) | 274 s | 178 s | 96 | 436 → 424 |
| [Third](https://github.com/mpmdw/JouleWise/actions/runs/51814187449) | 275 s | 171 s | 104 | 441 → 465 |

Median elapsed time fell from 4m34s to 2m52s (37.2%). The median within-pair saving was 96 seconds. Using the mean of each column and 130 full runs in 30 days gives 9.82 → 6.27 hours waiting for this group and 15.77 → 16.35 active runner hours. The marginal charge on standard public runners is $0. The additional job can compete for runner capacity. The overall workflow will benefit only when this group would otherwise finish last or delay another job.

## Verification

Neon found that a branch with the old single stage declaration would reach the three-way partitioner with only two units. The reusable workflow checks that the branch supplies at least two stage declarations before requesting runners' assignments. A regression test runs that check with the new split, the earlier single declaration and no entry. Both older configurations require merging main and fail before partitioning.

Astra checked all 15 hosted logs. Each comparison ran the same 19 other methods once, with one stage method in the control and both new stage methods in the candidate. Every job passed without skips. The new stage test file matches the hosted comparison byte for byte. Opus 5.6 prepared the first split and reviewed the smaller two-part design. Astra integrated it with the existing required result check in both workflows.

A separate local check compares the original method and both possible orders of the two new methods. It substitutes inert fixture, observation and recovery callbacks and compares all 213 callback records across the 71 cases, including arguments and main-thread ownership. It also requires a wrong preserved outcome to fail, then checks method removal against both discovery and dispatch. The pull request records the exact-commit results and whole-suite review. No live campaign or physical instrument is involved.
