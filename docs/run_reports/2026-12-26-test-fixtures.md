# Reuse synthetic test inputs and avoid duplicate reads

These changes affect test helpers, test cases and the scheduling map. No
production reader, recorded observation, scientific pin or live run changes.
The schedule still discovers its tests from source. The Quick selection map
is unchanged.

## Where the time went

Three pairs of fresh Python 3.13 processes on the same Mac ran each module
against the same source tree. The old helpers came from `ab5df590c`. Pair
order alternated. The table gives medians for elapsed time, process CPU
time and peak resident memory. The clock covers module execution and tests.
Memory includes interpreter startup. Each run passed every case.

| Module | Tests | Elapsed s | CPU s | Peak MiB |
| --- | ---: | ---: | ---: | ---: |
| Paper comparison placements | 21 | 15.142 → 1.175 | 15.120 → 1.175 | 35.61 → 26.47 |
| Generation suite | 25 → 26 | 9.236 → 2.453 | 9.211 → 2.452 | 68.64 → 71.08 |
| Git fixture maintenance | 6 | 22.806 → 6.404 | 22.286 → 6.039 | 134.53 → 119.16 |

The 12.9× result applies to the placement module. Each document now gets
one retirement-row index. The parser caches at most 256 immutable rows and
still rejects duplicates. The tokenizer is a test double. Its cache holds
up to 512 piece hashes and computes the vocabulary-dependent ID on every
call. Across six cache sizes, the 512-entry cache missed 19,649 of
6,503,320 lookups versus 671,001 misses with 256 entries. Peak memory
varied between runs. A memory saving from the tokenizer is unproven.

The Git fixture check still parses each source. It builds the full alias and
scope maps for possible matches, including quoted shell strings, bare
subcommands, f-strings and foldable sums. On both Python 3.13 and 3.14,
the old and new implementations agreed on 3,064 scanner examples, 12,761
tokenizer inputs across four vocabulary sizes and 294 placement mutations.

## Shared work and isolation

- The three reducer cases used to build four mock captures. They now
  restore independent trees, including file modes, from one successful
  capture. No mutable file is shared. Schedule all three in one worker.
- The two selection comparisons share one cold serial result, copied for
  each caller. They still run separate worker pools. The failure case now
  raises inside the real member runner and reaches the consumer with a
  partial result. Compare the final result and physics store to serial
  recovery. Losing the pool cannot satisfy that check. The three cases in
  one interpreter took 81.22 → 53.07 s on 3.13 and 97.59 → 60.58 s on
  3.14 in one pair each. The candidate reversed the selection order.
  Both pool calls still ran and the default serial call count fell from
  two to one. CI assigns extraction separately.
- The four zero-point closeout cases use a single fixture distinct from
  all seven used by the remaining 30 cases. Keep those four together and
  run the other cases as the discovery remainder. No fixture needs a
  second build.
- Source replay now checks the result of the replay whose archive census
  it inspects. The spare-slot test observes the actual context builder's
  replay, including its row, runs root, archive, complete roster and
  harvest call count. The two tests together took 124.01 → 65.78 s in
  one Python 3.13 comparison. Both also passed in reverse order on 3.14.
- The two assertions from
  `test_sensitivity_provenance_remains_unmintable` run as subtests of the
  unset and widened bound tests, using their freshly prepared sessions.
  Both must be ready. The widened case also checks a positive control.
  Both test orders passed. Forcing the provenance
  predicate to always accept or always refuse was detected on both
  interpreters. No session object is shared between these two tests.
- Only the synthetic paper fixture exporter uses a path subclass that
  caches the immutable parent sequence per path. It retains pathlib's
  own containment algorithm. The actual readers run outside the patch.
  All four groups on the pinned Python source ran all 46 nested methods,
  with identical ordered lists in each pair. The local 3.13 total was
  238.95 → 183.27 s across the four groups, alternating variant order.
  No directory listing, filesystem state or file content is cached.
  Two runs of the original synthetic exporter differed in 13 files
  because it generates new factors and timestamps. Holding those inputs
  fixed in a separate scratch comparison gave identical manifests, paths,
  modes and file digests for both the 1,384-file and 6,391-file examples
  on 3.13 and 3.14. The committed tests still use the original generator.

## Scheduler and timing checks

The proposed schedule keeps 560 ordinary modules, 304 Quick modules and
both exclusive modules. Four new test methods and the one consolidation
above change the expected ordinary count from 27,845 to 27,848. Each
declared test and remainder is assigned once. Co-located groups are
indivisible when the 128 worker lanes are planned.

Local runs using the worker's `--units-file` path passed the following
groups with no skips. Durations are elapsed seconds on this Mac.

| Group | Cases | Python 3.13 | Python 3.14 |
| --- | ---: | ---: | ---: |
| Reducer | 3 | 39.26 | 43.41 |
| Selection | 2 | 28.42 | 31.70 |
| Extraction | 1 | 29.19 | 33.58 |
| Closeout zero-point | 4 | 22.29 | 21.55 |
| Closeout remainder | 30 | 84.86 | 71.21 |

The Linux gap check now measures how much an actual sleep crosses its
deadline. It credits at most one delayed wake, checks both targets and
their order around preparation, and keeps the 5 ms bound on other late
work. A delayed wake can still make the raw interval longer. The macOS
limit and production timer are unchanged. In 60 simulated wake profiles
the old test failed 37 controls. The revised test failed none. It caught
all 710 applicable injected timing faults on each interpreter, including
an 8 ms delay with repeated short sleeps.

The scheduling, Quick, scanner, tokenizer, placement and lineage helper
checks passed all 164 tests per interpreter. The N1 module ran 40 tests
per interpreter with one existing opt-in skip. Hardware modes stayed off.
The PR records hosted results, the full test roster and review decisions.
Local seconds and total worker time cannot be added to estimate CI wall
time. Jobs overlap and the final check waits for the last job to finish.
