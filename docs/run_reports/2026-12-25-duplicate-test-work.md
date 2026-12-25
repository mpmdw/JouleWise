# Remove duplicate test work and keep the checks that detect faults

## Evidence used for the cleanup

The benchmark ran the suite ten times on the same tree,
`4019ebc1ca13f5adbeda37aa52cfcf8439eeb599`.
[First group](https://github.com/mpmdw/JouleWise/actions/runs/51722246684)
and [second group](https://github.com/mpmdw/JouleWise/actions/runs/51727948279)
completed all 100 job parts. Each repetition covered the same 28,441 ordinary
tests in 583 modules, 233 skips, 68 exclusive tests and 316 quick modules.
The digest of the ordinary names is
`27b33efb5eed1d74ca34660757eb7f734712a28165502c480dde34bb5de4772b`.
No repetition failed. Ten repetitions can miss rare failures.

The median repetition used 11,082.5 active runner seconds. Time from first
start to last finish ranged from 2,093 to 4,186 seconds with a 2,613.5 second
median. The batches shared a concurrency limit. They measure the old suite
under contention. We use separate measurements for individual improvements.

In the 30 days ending 2026-12-25 at 03:30 UTC, primary PR CI started 576
workflows. Excluding 209 cancellations and one incomplete run leaves 366.
Of those, 78 had a failed job on the first attempt. Fifty-seven finished red.
Twenty-one passed after another attempt on the same head (5.7%). The job
evidence attributes ten recoveries to timing and one to isolation (3.0%
combined). The remaining ten have unresolved or mixed causes. A rerun can
also change the external environment, so these are observed recoveries,
not a count of all flaky tests.

## How cases were selected

The audit classified 28,597 entries, including hidden and generated entries.
This census and the executed test list count different things. It protected
40 entries linked to earlier failures as well as frozen checks and locked
contracts. After the first challenges, 33 proposed deletions and 52 trims
went to a second review. The reviewers retained 13, put nine on hold and
identified 27 possible deletions and 36 possible trims. Only changes with
additional evidence are included here.

A counterexample changed one recommendation. A second identical call to
the linear solver looked redundant. An in-memory fault returning a bad
maximum only on the second call made that test fail. The call stays.

## Duplicate preparation and exact prefixes

`test_base_archive_byte_goldens` still renders the archive at `cdc05e9b`
and compares its bytes and digests. A separate test owns preparation at
the current head. We removed the second complete preparation in the
golden test and made the dedicated preparation test unconditional.
This preserves the suite's existing requirement for a working zsh.
The two tests use disjoint temporary directories and the renderer
never consumes the preparation result.

In a local before and after run of the night, transport and dependence
modules, 54 tests became 52. Python 3.13 ran in 59.543 then 53.491 seconds.
Python 3.14 ran in 61.308 then 57.620 seconds. The golden itself went from
11.237 to 6.938 seconds and 11.508 to 6.870 seconds respectively. These
are single local comparisons on a shared machine.

The two removed methods called existing helpers with the exact arguments
used at the start of the retained tests. The transport test still detects
a missing consumer refusal, an incorrect reason and an unusable arm.
The dependence test still catches missing, duplicated and unmandated
rows, a missing source entry and a nonexistent source site. No tracked
selector referred to the removed method names.

## Direct checks of the CLI and the refusal list

Two tests named for versions 0.4.1 and 0.4.2 actually processed fresh
0.5.2 summaries. The existing success and tamper tests also check the CLI
exit and message. We verified that both sets detect rejection of a valid
summary, acceptance of the altered metric, a wrong diagnosis and extra
errors. The retained variant test now relabels a current summary with each
old version in turn. Suppressing the rejection of either version fails
the corresponding subtest. This tests a false label on a current bundle.
Replay of genuine historical shapes remains a separate check.

One registry test patched two sets to be unequal and then observed that
they differed. It passed even when the underlying registration or code list
had an unmatched entry. We moved the actual equality and uniqueness checks
out of the builder test so the diagnostic is independent of the builder.
Each of the same two injected faults now fails that check. On Python 3.13
and 3.14, all 99 tests in the CLI and registry modules passed.

## Compile each weakened battery parser once

The mutation test in `tests/test_battery_float.py` checks every structural
refusal in `_structure`. For each of 20 `raise ProbeError` sites, it
tries the allowed changes to that one site. At least one invalid input must
then get through. The test checks all 34 changes on all 108 inputs.

The test previously built the same code once per input. It now parses,
transforms and compiles once per change. It still creates a new module for
every input, registers it for class creation, executes the code in that
module's namespace and removes the registration in a `finally` block.
No parser or class state passes from one input to another. The runtime
parser, battery corpus and registry stay unchanged.

### Same work with fewer compilations

A local harness executed the real mutation test once per version and counted
explicit calls to compile the changed trees. It checked that each input got
a different module namespace, marked each namespace to detect reuse, and
recorded every parser result in order. It used the source at
`aaf51007f3853ce699c05cfd34f0f6d79075de66` and the replacement at
`964a1146e739191295a18a6040d0bbdf8cc4f08a`.

| Python | Before | After | Speedup |
| --- | ---: | ---: | ---: |
| 3.13 | 63.5512 s | 4.9572 s | 12.82× |
| 3.14 | 68.9335 s | 5.2966 s | 13.01× |

Each trial compiled 34 code objects instead of 3,672. Both versions matched
the entire ordered list of 3,672 results, including 77 accepts and 3,595
refusals. The SHA-256 of JSON rows with the module name, SHA-256 of the
input and acceptance boolean was
`70e9ef3e966378499ff84884204b5833f47717fb8d0736a51b21e2249d147c79`
in all four runs, using Python's default JSON separators.

These times cover one instrumented test. They include the local checks
above and concurrent activity on the Mac. An equally large reduction in
overall CI time would require this test to dominate the whole workflow.

### Failure controls

We reversed the negative inputs and matched all 3,672 results. Then, one
site at a time, we ran the actual mutation test with a wrapper that still
executed every parse and suppressed positive results **only** for that
site. Each of the 20 runs failed exactly the affected subtest, with the
other 19 intact and all 3,672 underlying outcomes unchanged. The reversed
run and 20 controls exercised 77,112 cases on each interpreter. All 41
registry references still resolve to the same source lines.

## Duplicate scored-reducer cases

The repeated row and window tests mostly recreated the same inputs as
`test_generated_one_fault_domain_witnesses`. A separate comparison at
`0fe6adf4135d906d262d9e917d3dfb3a70e4b16d` and
`b941d5f8921a084afdf7e9e1aa9ee1c16f1d51f6` ran every affected method
against the real reducer. It distinguished integers, booleans and floats,
compared the bytes of nonfinite floats, and included the registration,
roster, predictions, rows, windows, refusal code, detail and reducer
traceback lines. The independent checker still ran on every call.

Both versions covered the same 203 cases. The old tests made 267 calls,
with 64 repeated exactly. The four remaining methods make 203 calls.
The key list stays literal. The test for the string anchor, extra term and
empty list retains all three cases that the generator missed. The extreme
value test still probes the five inputs unique to that method. No tracked
caller selected a removed or renamed method by name.

On Python 3.13 the comparison took 10.046 s before and 7.622 s after.
On Python 3.14 it took 8.678 s and 6.677 s. Each pair used one local
execution with the comparison instrumentation enabled.

A separate Python 3.13 experiment introduced 80 single faults in the key
and domain checks. Both versions of the affected methods caught the same 72.
Six more failed the existing acceptance boundary test and one failed the
null-anchor test. The remaining change removed the finite-number check
from `_num`. This lets the helper accept negative infinity, but both
callers independently reject it. The public reducer returned identical
errors and details for NaN and each infinity in both fields. This observation
depends on the current callers.

## Hosted battery checks

The full 114-test battery module took [90.094 s](https://github.com/mpmdw/JouleWise/actions/runs/51773694870/job/160057056007)
and [137.744 s](https://github.com/mpmdw/JouleWise/actions/runs/51773695005/job/160057099337)
in the two Arm workflows on #1116, before the change. The scheduling trials
with the new battery test took [8.476 s](https://github.com/mpmdw/JouleWise/actions/runs/51772999974/job/160054616306),
[14.580 s](https://github.com/mpmdw/JouleWise/actions/runs/51775953345/job/160064011030)
and [14.172 s](https://github.com/mpmdw/JouleWise/actions/runs/51780127995/job/160077408724).
All five runs reported 114 passes with no skips. These are separate runner
observations. The scheduling trials changed other modules and their
distribution, so they cannot isolate an effect on whole-workflow time.

The timing map uses 14.172 seconds for the entire module, including
unmodified cases. It remains above the quick-tier cutoff. On the 12-shard
plan with four workers per shard, lowering this weight from 244 seconds
reduces the estimate by 229.828 seconds. Replaying the schedule put
the module alongside 14 other units before and 17 after. This is a
scheduling adjustment. It does not predict a 230-second wall-time saving.

## Local check of the seven changed modules

On the Air, we ran the modules in the same order before and after the
test changes. The baseline used the tree merged by #1117. Both runs
had one skip and no failures on each interpreter.

| Python | Before, 333 tests | After, 327 tests | Reduction |
| --- | ---: | ---: | ---: |
| 3.13 | 234.500 s | 162.039 s | 30.9% |
| 3.14 | 220.910 s | 150.398 s | 31.9% |

These are single comparisons on a shared machine. Another 99 checks of
the registry, sharding, quick tier and documentation passed on each
interpreter. The full-suite roster changed from 28,465 to 28,459 ordinary
test methods. All 585 ordinary modules, 318 quick modules and 73 exclusive
test methods remain on their respective lists.
