# Scan each source file once in the custody mode inventory test

`tests/test_custody_mode_inventory.py` checks that every custody replay call in
`joulewise/`, `scripts/` and one shared fixture,
`tests/fixtures/epoch_bootstrap/revision6.py`, is on the reviewed allowlist. Most
of its cases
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
earlier run of the old version took 81.17 s, and the prototype that led to this
change took 6.31 s (median of 3). The independent reviewer measured 107.44 s
before and 8.46 s after, one run each, also 12.7 times. The recorded hosted CI weight for
this module is 88.5 s. The hosted time after the change has not been measured
here, and `scripts/test_timings.json` is left alone.

The remembered results keep the scanned source text in memory until the test
process exits. The reviewer measured a peak of 201.8 MB, against 190.5 MB before.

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
in the same process, so a cache keyed on the path alone fails them. The reviewer
confirmed this with seven failures. The suite would not notice a cache that
handled replacement text correctly but went stale for files edited on disk between
two inventories. This version reads and compares the full text, and both the
builder and the reviewer checked that case separately.

Remembered results also assume that the scanner's own constants, such as
`CUSTODY_CALLS`, do not change while the tests run. Nothing in the repository
patches them. A future test that does must clear the cache with
`_scan_source.cache_clear()`.

## Review

Neon refused the first record of this change, `47f2e89c6`. It found no fault in the
scan for the text inputs the tests use. It found a prototype time in the
allocation ledger that this report did not give, a time rounded down, an
undecided review count marked as not applicable, and the shared fixture missing
from the description above. All four are corrected here.
