# Scan each source file once in the custody mode inventory test

`tests/test_custody_mode_inventory.py` checks that every custody replay call in
`joulewise/` and `scripts/` is on the reviewed allowlist. Most of its cases
replace the text of one file and take the inventory again. Each of those
inventories used to parse and scan every file, although only one had changed.

The scan of a single file now lives in `_scan_source(relative, source)` and its
result is remembered for that exact path and text. `inventory()` still lists the
directories and reads every file each time. A file whose text changes is scanned
again.

This is a change to a test only. Production code, assertions, the allowlist and
the set of files covered are unchanged.

## Measurements

Whole module, seven tests, Python 3.14 on an Apple M4 with 24 GB, one process at
nice 19. Other work was running on the Mac, so CPU time is the steadier figure.

| Version | Runs | Wall (s) | CPU (s) |
|---|---:|---:|---:|
| Before (`f81ef0f11`) | 1 | 86.65 | 84.62 |
| After (`07f254804`) | 3 | 6.77, 6.83, 7.62 | 6.62, 6.79, 7.41 |

The median is 12.7 times faster by wall time and 12.5 times by CPU time. An
earlier run of the old version took 81.17 s. The recorded hosted CI weight for
this module is 88.5 s. The hosted time after the change has not been measured
here, and `scripts/test_timings.json` is left alone.

The remembered results keep the scanned source text in memory until the test
process exits. A prototype of the same design peaked at 202 MB, against 175 MB
before.

## Checks

- The old and new `inventory()` returned the same replay set and the same
  violations in the same order in 17 of 17 comparisons. These cover no
  replacement, all 14 replacements the tests use, a case with two violations and
  a file with a syntax error, which raises the same exception with the same text.
- Two different texts for the same path, one after the other, gave two different
  results, each matching the old version.
- Changing a returned set or list did not affect the next call.
- In a temporary copy of the scanned files, adding an unlisted
  `load_calibration_ledger_snapshot(mode="read_replay")` call on disk after the
  first scan made the allowlist assertion fail. Restoring the file made it pass.

No test was added. The existing cases already give one path many different texts
in the same process, so a cache keyed on the path alone would fail them.
