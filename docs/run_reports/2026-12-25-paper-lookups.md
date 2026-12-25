# Batch the manuscript's commit checks

The consistency checker can verify the same citations with one Git query instead of 87. It still reports issues in document order. Locating each referenced table once per Table S10 check also avoids repeated scans. The table cache lasts for one call.

## What changed on the MacBook Pro

The comparison used the manuscript in `4019ebc1ca13f5adbeda37aa52cfcf8439eeb599` and the implementation in `455ce456488a50a6402a533a7d57ac2c05e1da25`. Apple Git 2.50.1 ran one command at a time. Old and new runs alternated to reduce sensitivity to machine load.

| Operation | Original | Batched |
| --- | ---: | ---: |
| Git invocations in worktree mode | 91 | 5 |
| Git invocations for a pinned revision | 101 | 15 |
| Whole command, median of ten runs | 2.748 s | 1.250 s |
| Observed range | 2.706–3.006 s | 1.226–1.285 s |
| Table S10 step, median of nine runs | 101 ms | 32 ms |

The real manuscript produced matching JSON, summaries and exit codes in both modes. The measured version reported zero errors and 60 warnings. The timing covers this checker only. It does not predict total CI latency or authors' wait time on other machines.

## Correctness and limits

The existing scanner supplies 7–40 digit hexadecimal names. The batch ignores replacement objects as the original lookup did. A nonzero Git status or incomplete answer list triggers the original individual lookups, which adds one Git invocation if the batch fails.

The new test uses real Git objects and checks finding order across multiple files. The cases include ambiguous, abbreviated, uppercase, duplicate and missing names, a tag, a tree, a blob and a replacement reference. Deliberate changes that honored replacement objects, discarded the return code, accepted truncated output, or accepted any object type each made the test fail. Additional disposable repositories covered mixed object prefixes and refs resembling object IDs. Other Git versions, partial clones and SHA-256 repositories remain untested.

Run the focused checks with `python3 -B -m unittest tests.test_paper1_consistency`. All 27 passed in both Python 3.13 and Python 3.14 on the source candidate. The PR records the integrated checks. No paper, data, estimator or result file changed.
