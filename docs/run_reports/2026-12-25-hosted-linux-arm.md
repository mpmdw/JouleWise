# Compare hosted Linux runners on the same CI test suite

## Decision

Move the Python 3.13 test jobs to the standard GitHub-hosted
`ubuntu-26.04-arm` image in both CI definitions. The change covers the quick
tier, the twelve ordinary shards and all three exclusive jobs. Keep the
classifier, fences, build and installed-wheel smoke jobs on x86. This is a
CI scheduling change. It does not change the target of a JouleWise
measurement, supply hardware evidence or change production dependencies.

[GitHub's runner table](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
lists four vCPUs, 16 GB RAM and 14 GB storage for both standard public Linux
options. Shard 10 reported Ubuntu 26.04 image 20261214.36.1 on x86 and
26.04-arm image 20261213.214.1 on Arm. Workloads ran on different VMs.
These observations do not isolate the effect of instruction set.

## Measurements

All three primary runs used the test payload from
`2a0fa1dc1e66fe0af1a9a2b1a40c4a457641db4b` in #1105. The PR run used its
merge tree. Two temporary, read-only push workflows pinned the payload,
disabled credential persistence and changed only the runner labels of the
four test job definitions. The push probes exercised the full code path.
Elapsed time includes setup, queues and finalization across 20 jobs, from
the first job's creation to the last completion. Runner seconds sum
individual started-to-completed intervals. This excludes the separate
PR ledger and reusable CI self-test.

| Workflow | Elapsed | Last ordinary shard | Active runner seconds |
| --- | ---: | ---: | ---: |
| [x86](https://github.com/mpmdw/JouleWise/actions/runs/51754509618) | 19m20s | 18m41s | 11,927 |
| [Arm A](https://github.com/mpmdw/JouleWise/actions/runs/51758481159) | 13m12s | 12m39s | 7,869 |
| [Arm B](https://github.com/mpmdw/JouleWise/actions/runs/51760882968) | 19m10s | 18m36s | 8,545 |

Shard 10 finished last in all three runs. In
[Arm B](https://github.com/mpmdw/JouleWise/actions/runs/51760882968/job/160015812620)
it took 148 seconds to install zsh, including 139 seconds to download
about 5 MB, and 933 seconds in the unit-test step. Even entirely removing
the download would leave this shard well above the four-minute goal.

At 130 primary workflows in 30 days, applying the two timings separately
gives 28.6 and 41.5 hours of accumulated elapsed time versus 41.9 on x86.
The corresponding active runner hours are 284.2 and 308.6 versus 430.7.
Public standard hosted Linux gives no dollar saving. The estimate assumes
65 qualifying changes, each with a PR run and a main run, and makes no
claim about the distribution of future queue times.

## Coverage

- Checked checkout SHAs on all 19 source jobs per run and the distribution
  download in the remaining job. All 20 passed each time.
- Matched every ordinary test ID once across all 584 modules. Each run
  reported 28,457 tests and 231 skips. SHA-256 of the sorted IDs without
  the leading `tests.`, one per line with a final newline, was
  `3ae0dd7d0b61fcd5d2e0219ebb92787b7ae86bdbf916e1a069c6256c1e6d4c2e`.
  Skip identities were identical. Reasons matched after normalizing only
  the numeric inode in the existing inode-reuse skip.
- Matched all 48 exit tests and their 73 CLI witnesses, and all 20
  crash tests across both exclusive shards. None were skipped.
- Each quick tier passed 317 modules with 269 excluded. The normal summary
  omits per-case details, so a separate
  [paired probe](https://github.com/mpmdw/JouleWise/actions/runs/51762448325)
  recorded counts and sorted test-ID and skip-message digests per module.
  They matched on both images across 5,662 tests, including 120 skips.
  Quick tests overlap the full suite and are not counted again.
- Python 3.13 and 3.14 each passed 160 focused tests covering Class A,
  reusable workflows, shard splitting and execution, quick selection,
  documentation freshness and the D-165 rationale census. The exact PR
  merge tree must still pass both complete CI definitions before merge.

## Limits and rollback

A new package with no Arm distribution, runner scarcity or architecture-
dependent behavior could make a future change slower or change test
coverage. This change reduces x86 test coverage even though the package
build and fences still execute there. If those risks materialize, revert
the four labels per workflow to `ubuntu-latest`, then compare the ordinary
IDs and all skips on the same payload again.
