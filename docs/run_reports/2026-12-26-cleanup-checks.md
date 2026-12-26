# Cleanup checks, 26 December 2026

## Coverage of the deletion

[PR #1133](https://github.com/mpmdw/JouleWise/pull/1133) removed 120,909 lines and added 279
across 399 files, comparing `016fad709` with `ab5df590c`. The [archive index](../ARCHIVE.md)
identifies the retrieval commits. The W1 branch at `73325d5cb` retains its evaluator and
comparison suite. The committed-source check in the reduced cadence R1 module still rejects
the missing thermal and workload sources. The same three files were absent on the base.

[Hosted CI](https://github.com/mpmdw/JouleWise/actions/runs/51870157944) ran all 45 jobs on
`4146635e3`, the proposed merge. Its 27,883 ordinary test names in 560 modules matched
the expected set exactly. Quick selected 304 modules. Both calibration partitions covered
53 exit cases, 73 case codes and 21 crash cases. The 183 ordinary skips and reasons matched
the previous head. Compared with the 231-skip control, 45 skips belonged to six removed
modules and three belonged to removed cases. One surviving test changed name only.

The 40 cases with incident evidence still have coverage. Thirty-six retain their names.
The other four map to the reorganized pinned-lineage groups. The syntax trees of all 46
underlying methods match the ten-run baseline at `4019ebc1c`. The three incident cases
skipped on hosted Linux for missing rendering tools passed locally on synthetic inputs.
All 54 watcher tests passed in a Git checkout, including three that need Git history.

## Follow-up

The independent review raised two possible losses of digest verification. At
`016fad709` the old `is_checked` selector covered 15,546 of 26,462 rows. Deduplicating
the target keys gives 391 historical targets and 1,780 targets in the current tree.
All 1,742 distinct current paths had identical Git object IDs and modes at `ab5df590c`.
Replaying the selector on the eight rows in question gave the following result.

| Files | Old selector | Check in this follow-up |
| --- | --- | --- |
| Night and probe launch templates | Checked both templates in both registration revisions. Excluded two fixture rows. | Match the ordered pair to revision 6. The existing prefix digest fixes the earlier registration. |
| Block 5 sources and trigger errata | Excluded both historical document rows. | Check the two committed documents against the existing seal keys, in addition to checking the printed record. |

No digest value, registration, launch configuration, production code or claim changed.
The test uses the repository templates only. The two committed correction documents have
separate seal keys. No new digest list is maintained.

The floor corruption matrix used three labels for the same byte-admission failure.
Tracing the original test counted 372 byte admissions for 124 distinct corruptions.
The calls after the exception never ran. The revised test makes one admission per
corruption and keeps all 58 direct resolver probes. It runs the file loader on both valid
versions and all eight mixed-version inputs. Separate aggregation tests inject the bad
values directly into the results passed to the combiner.

## Duplicate tests

Nine classes in `test_quiet_predicate_campaign` inherited the four tests in
`FrozenExecutorTests`. None changed the fixture, setup, teardown, assertions or test
methods. The four tests now live on a sibling of those classes. Only the fixture is
inherited. Three subclasses had no tests of their own. The unused fake command
builder and unused local process wrapper went with them.

The loader found 167 cases before and 131 after. The syntax trees of all 131
directly defined tests are identical. Each of the four tests still runs by its
original name. Comparing the fixture calls in both orders gave the same arguments,
outcomes, refusal counts and child counts, with ten repetitions reduced to one.
Changing the return code, retention count, attempt count or refusal count made
every corresponding execution fail, both before and after. The injected runs
blocked subprocesses and used a simulated clock and collector.

| Test group | Before | After | Median elapsed on Python 3.13 | On Python 3.14 |
| --- | ---: | ---: | ---: | ---: |
| Four executor checks and their inherited copies | 40 | 4 | 3.207 → 0.271 s | 2.811 → 0.273 s |

These are three alternating local pairs per interpreter for those checks alone.
The entire module includes other expensive checks. All 25 cases on the seven
remaining fixture subclasses passed on both interpreters. The only external
process permitted in this second check was a temporary fake log reader.

The four synthetic delta review modules for #704 used four copies of the same
checksum. The unchanged `test_pinned_recompute_remains_stdlib_only` checks that
checksum and both scripts' imports, relative imports and direct calls to dynamic
code. All four modules remain in Quick. The initial 26 cases and final 23 passed
on each interpreter. A single-byte mutation failed the surviving check. Inserting
a nonstandard import, either form of relative import, or any of the three forbidden
calls into each parsed tree failed all 12 probes per interpreter.

The expected ordinary count falls from 27,883 to 27,844. The 39 removed names
exclude every incident regression. No module, skip, registered input or protected
assertion was removed.

## Verification

On Python 3.13 and 3.14, all 49 tests across the revision 6 seal, discipline matrix,
discipline census and documentation checks passed. An in-memory one-byte change to either template failed the
registration check. A synthetic seal with two distinct errata detected an edit to either
document independently. A substituted loader that returned its input unchecked failed
all eight mixed-version cases. These injections used temporary or in-memory values.

The PR records the full hosted run, including the ordinary frozen-file checks, and the
independent and final decisions on the exact candidate. This work grants no measurement
or release authority.
