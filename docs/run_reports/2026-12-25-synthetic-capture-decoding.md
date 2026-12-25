# Decode repeated synthetic captures once in the step 3b integration test

25 December 2026. This change is confined to one test in `tests/b5_analysis/test_dry_run.py`. No reader, validator, calibration policy, archival decision, report generator or live input changes.

## Why this test took three minutes

In the [initial Arm trace](https://github.com/mpmdw/JouleWise/actions/runs/51791755717) one case took 192 seconds. The plist decoder consumed 163 seconds. Calls requested 2,821,822,962 bytes in total, but all 684 requests came from just three distinct byte strings in a synthetic archive. Each is still parsed by the real adapter. A three-entry cache is scoped to the one step in this test. Every caller receives a deep copy. Equal content at a different path is safe because the decoder takes only the bytes.

| Single test, Arm Python 3.13 | Fresh parses | Private copies |
|---|---:|---:|
| [Ordered requests and values](https://github.com/mpmdw/JouleWise/actions/runs/51792349638) | 187.33 s | 65.41 s |
| [Census and validation replay](https://github.com/mpmdw/JouleWise/actions/runs/51793077697) | 176.89 s | 60.34 s |

Each row used the same hosted runner and instrumentation within that comparison. The copy version ran first in both. Those are two experiments with different tracing costs. The first comparison included a faster serialization round trip as a diagnostic. The patch uses standard deep copies to avoid creating or loading serialized Python objects. The first comparison matched the input order and all 684 returned values and all 57 clean strict validations. The second matched 7,114 census rows, the ordered validation bundle names, the assessment and the step results. Mutating private copies left the stored templates intact.

At 130 runs the first comparison projects 6.76 to 2.36 worker-hours, or 4.40 fewer. Standard public runners have zero incremental cost. Other work on the same runner and concurrent jobs determine the full workflow time.

## Guard against the wrong refusal

Multiple earlier failures can produce the same outer `window_bracket_not_passed`. The new test checks that the assessment actually ran once on 57 paths and failed specifically because `instrument_calibration_bracket_missing`. Both prior outer assertions remain. In [four negative controls](https://github.com/mpmdw/JouleWise/actions/runs/51793424525) an invalid bundle, a bad frame, non-finite power and a forced passing assessment all kept the same outer refusal. All four broke the stronger test as intended. The unmodified case and the separate work-count check passed.

The assertion of three distinct parses is specific to the current synthetic fixture. Changes to the fixture or decoder interface need a fresh comparison. A bug affecting only a later reparse of identical bytes would be outside this test's coverage. The unpatched work-count test remains in the suite.

## Local verification

Run `TMPDIR="$(cd "${TMPDIR:-/tmp}" && pwd -P)" python3 -B -m unittest tests.b5_analysis.test_dry_run tests.b5_analysis.test_analysis_work_counts`. The first Python 3.13 invocation with the default macOS temporary path hit `custody_path_invalid` before step 3b because that path traversed a symlink. Resolving the test directory physically preserves the original refusal behavior. On `1a4b4dae7` both Python 3.13 and 3.14 ran 67 tests with the same three existing skips.
