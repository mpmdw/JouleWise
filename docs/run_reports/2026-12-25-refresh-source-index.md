# Refresh the full checkout before starting the test workers

A worker assembling a synthetic run captures the commit and the working tree
repeatedly. Git can recheck file contents when cached metadata is too recent
to rule out a change. A single `git status --porcelain` refreshes the index
before the workers run. Git describes this in
[Background Refresh](https://git-scm.com/docs/git-status#_background_refresh)
and [Racy Git](https://git-scm.com/docs/racy-git).

Both CI workflows run the command immediately after compilation on each
active ordinary shard. It leaves tracked contents and staging decisions
alone. Status output is discarded. A dirty checkout still reaches the
tests, and a Git command failure fails the step. There is no application
cache, history change, extra skip condition or test selection change.

## Hosted comparison

The [four independent Arm jobs](https://github.com/mpmdw/JouleWise/actions/runs/51785189567)
checked out `14b955b5499870e1a6b3b91d3546b8e57083f88a` with full history
and ran ordinary shard 1 of 12 on Python 3.13 with four workers.
Two refreshed before starting tests. The two controls waited until after
the tests. In this comparison the index refresh came after shell setup.
The candidate puts it in the preceding compilation step to reuse the
same condition without changing the shell installer. The clock starts
before the optional early refresh and ends when the shard returns.

| Job | Refresh before tests (s) | Campaign module (s) | Shard including early refresh (s) |
| --- | ---: | ---: | ---: |
| [Control 1](https://github.com/mpmdw/JouleWise/actions/runs/51785189567/job/160093616241) | — | 351.622 | 623.574 |
| [Control 2](https://github.com/mpmdw/JouleWise/actions/runs/51785189567/job/160093616226) | — | 668.528 | 967.596 |
| [Refresh 1](https://github.com/mpmdw/JouleWise/actions/runs/51785189567/job/160093616229) | 0.090 | 161.750 | 616.866 |
| [Refresh 2](https://github.com/mpmdw/JouleWise/actions/runs/51785189567/job/160093616011) | 0.680 | 163.790 | 622.071 |

All four jobs and the [main reference job](https://github.com/mpmdw/JouleWise/actions/runs/51783306136/job/160087832080)
ran the same 2,706 tests, including the same 267 campaign tests.
Module assignments and worker ordinals matched. All 18 skip identities
and reasons matched, including order **within** each worker. The first
comparison included the interleaving of output from independent workers.
That order varied. We checked both the full multiset and each ordered
stream instead. The final checkout was clean on each trial.

Across two jobs per arm the campaign median fell from 510.075 to 162.770
seconds. The shard median fell from 795.585 to 619.468 seconds (22.1%).
One control was already limited by the worker running
`tests.test_night_agent_install`, which took 612–621 seconds in all four.
That explains why the shard savings can be small even when the campaign
worker speeds up. The two controls differ substantially. These runs do
not estimate the new end-to-end PR time.

## Source evidence

In a [separate four-job run](https://github.com/mpmdw/JouleWise/actions/runs/51784684187)
each job ran the same synthetic cooldown test twice, with a status call
before every second execution. Every execution had 60 complete, clean
source captures at the expected commit. Each capture made all five Git
calls, including both working and staged diffs. Across eight executions
that is 480 captures and 2,400 calls. Working diffs alone took 31.21
and 37.30 seconds on the first two controls and 0.33 and 0.34 seconds
on the first two refreshed jobs. These component timings omit the status
call. The shard comparison above includes it.

On the Air we also captured the full source record in 16 temporary
repositories covering unchanged, edited, deleted or executable-bit
changes crossed with staged binary changes and untracked files. Four
concurrent reads after refreshing each index reproduced every field of
the prior record. All 16 distinct diff digests were preserved on both
Python 3.13 and 3.14. Only disposable fixtures were used.

For a focused check run both interpreters with
`-B -m unittest tests.test_ci_docs_only tests.test_ci_reusable tests.test_shard_split tests.test_shard_tests tests.test_cli.CliTests.test_dirty_source_bundle_still_completes_and_remains_structurally_valid tests.test_run_campaign.RunCampaignTests.test_explicit_campaign_cooldown_evidence_allows_ready_for_analysis`.
The hosted PR runs check the exact placement and the full suite.
