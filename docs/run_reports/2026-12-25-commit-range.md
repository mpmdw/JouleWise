# Read the two commits that decide which jobs run

## What changes

The changes job compares two Git trees. On a normal push to main the checkout now includes the new commit and its parents. If the previous commit is further back, the job requests that specific commit once with a 30-second limit and verifies it arrived. A new branch, force push, failed checkout, missing commit or unreadable classifier takes the full path. Both workflows read the entire classifier from the base before running it. A failed read cannot execute a truncated script. Test, build and verification jobs keep their existing history.

The primary workflow takes the shorter PR path only on a main target. GitHub's [default pull request events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request) exclude edits, so changing the base alone might otherwise leave a shortened result for a different comparison. Recheck the merge against its actual base before merging. The reusable workflow retains the older documentation-only path for a PR to a non-main branch. State-only paths still run Quick and the extra test modules named by their base. An older branch missing Quick partition support now gets a preflight error.

All reusable jobs resolve one main commit. Each worker first checks for that commit in its full checkout. An absent commit requires a bounded fetch and a second check. Missing timing data or an invalid revision fails the job. The branch still owns its test declarations. The job checks that every module withheld from ordinary coverage has a dedicated job.

## Hosted comparisons

The [12 paired range trials](https://github.com/mpmdw/JouleWise/actions/runs/51811806392) compared checkout plus classification on standard Linux x64 runners. Each pair used separate working directories and alternated which strategy ran first across jobs. Four pairs at each distance used a code change and two used a state change. The tested heads were `83bb0aa0779e9a43fc43927066bdb7adb4f6b7e3` and `c8dfda87c67dfde5acee4f89b88dd5dcc48bae81`. Both paths had to give identical classifications and match an independently computed digest of changed paths.

| Push distance | Pairs | Full history median | Short checkout median | Median paired saving | Pairs faster |
| --- | ---: | ---: | ---: | ---: | ---: |
| Parent | 6 | 21 s | 7 s | 14 s | 6 |
| Three first-parent steps | 6 | 21 s | 12 s | 9.5 s | 6 |

These figures measure the depth strategy before the final validation and retry guards. They exclude queue time and downstream tests. PRs previously used depth two in the primary workflow. There is no new 14-second saving on that PR path.

In [six other paired Arm jobs](https://github.com/mpmdw/JouleWise/actions/runs/51823945476), the main commit already existed locally. Median time to read its timing map fell from 197.5 ms to 5.5 ms. All six pairs improved, with a median paired saving of 191.5 ms. All twelve map digests matched. This difference applies to reusable workers with the commit locally. It is excluded from the monthly projection.

## Thirty-day estimate

From November 25 at 03:30 UTC to December 25 at 03:30 UTC, 288 of 313 recorded primary pushes succeeded on attempt one with usable timings. The changes checkout step took 6,097 s in total. For 287 of those runs, the previous primary push was a direct parent, a proxy for a local base. The first run had an unknown predecessor. Substituting the measured 7 s for each of the 287 and retaining the remaining 19 s gives 2,028 s, saving 4,069 s (1h07m49s). This models checkout time using the paired checkout and classification median. It does not impute gains to failed or retried pushes. Forced events and unrecorded intervening pushes can reduce the saving.

Standard public runners carry no incremental charge. A PR into a non-main branch can run additional jobs. Missing history can cost an extra fetch or force a full suite. The estimate excludes these costs, overlaps with earlier checkout work, and cannot be added to overall workflow savings.
