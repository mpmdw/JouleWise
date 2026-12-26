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
| Git fixture maintenance | 6 → 7 | 15.104 → 4.391 | 14.797 → 4.065 | 115.36 → 108.58 |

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

## Disposable Git repositories

A review process exported `GIT_DIR` to read source objects from a
checkout. Its fixture commands inherited the same path. Even with
`git -C` pointing at a temporary directory, those commands made
synthetic commits on the local review branch and changed Git settings.
The review stopped. The lead preserved the synthetic history, restored
the local branch, index and settings, and compared the working files
and tree with the unaffected pushed candidate.

Both shared fixture helpers now refuse inherited paths to repository
metadata, a worktree, an index, object storage, shallow history or a
configuration file. Clearing the environment only during initialization
would still expose later commands in the calling test. To inspect a
different repository, select it on the individual read command.

On Python 3.13 and 3.14, each of the seven path overrides stopped both
helpers before the first subprocess. A separate check used a disposable
repository as the destination of the redirects and verified every
file's mode and bytes afterwards. The regression test caught removal
of each key and of either guard. All 52 tests in the two Git fixture
modules and the out-of-sample module passed on both interpreters.
The Git fixture timing above includes this additional regression.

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
both exclusive modules. Five new test methods and the one consolidation
above change the expected ordinary count from 27,845 to 27,849. Each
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

## What the first hosted run exposed

On a fresh worker, the frozen estimator imported adapters while a test
temporarily replaced entries in `sys.modules`. Restoring the dictionary
left an old adapter on the parent package. The synthetic runtime test then
patched that old copy. The manifest builder imported a fresh module and
tried to read a hardware field absent from the fake configuration.

The first seven frozen-source cases reproduced the same exception on
Python 3.13 and 3.14. The test now resolves the three modules by their
full import names and checks that the mock runtime resolver ran exactly
once for the valid input and never for any of the four invalid inputs.
All 36 tests passed on both versions through the worker. They also passed
in forward and reverse order with a deliberately stale adapter attribute.
The runtime, builder and frozen sources are unchanged.

The [second run](https://github.com/mpmdw/JouleWise/actions/runs/51887053384)
exposed a separate instance of the same problem. Shard 21 ran the arm
identity fixture before the epoch continuation tests. Restoring all of
`sys.modules` after the first fixture left two different calibration
registries. The 68 continuation tests reported eight failures and nine
errors. The reducer passed on the same worker.

Only the arm configuration constructor and runner are mocked now. The
test checks that the driver passed the constructed configuration to the
runner exactly once. The existing fresh-interpreter regression runs each
of the two arm fixtures first in a separate process, then checks both
the continuation exception and the registry identity. The new check
failed with the old mock and passed with the replacement on Python 3.13
and 3.14. Both versions passed the seven arm and 68 continuation tests
in both module orders without skips. All these tests use synthetic
inputs or the checked-in acceptance file. No live arm command runs.

## Imports shared with the next test

The [third run](https://github.com/mpmdw/JouleWise/actions/runs/51887963643)
passed all 45 jobs. Independent review still found 26 stale package
attributes after importing the frozen estimator. Resolving the adapter
by name had fixed the immediate failure while the teardown still
discarded unrelated imports.

The five sets of module doubles in the out-of-sample tests now restore
only their own names. The archive stand-in covers both imports used by
the frozen code. The test checks the identities of both stand-ins and
the two real functions imported by the estimator. Replacing the scoped
cleanup with the old dictionary rollback failed that check.

On Python 3.13 and 3.14 a fresh process with five JouleWise submodules
loaded found 38 stale package attributes before the fix. With the fix
it retained 52 new modules and found zero stale attributes. Starting
with a missing, null or pre-existing archive entry restored the original
entry and package attribute after both a successful and a failed load.
All 36 cases passed in both orders with a clean package and again with
an unrelated stale adapter reference. No case introduced another one.

The shard worker sorts its inputs. It passed all 111 cases in arm,
estimator, continuation order. In separate fresh processes, load and
run the estimator, arm and continuation modules in that order and in
reverse. Both orders passed on both Python versions without skips.
The checks compared module objects to their package attributes after
each suite and verified that the continuation registry stayed shared.

## Updating the Arm schedule

The [first PR run](https://github.com/mpmdw/JouleWise/actions/runs/51886073120)
failed shard 4 and the dependent check. The table uses only the other
31 successful ordinary jobs for scheduling. All the listed groups ran
there. The comparison is the [preceding main run](https://github.com/mpmdw/JouleWise/actions/runs/51885496971).
Each column sums time inside the indicated tests across workers.

| Group | Main seconds | First PR seconds | PR scheduling estimate |
| --- | ---: | ---: | ---: |
| Three reducer cases | 203.62 | 58.66 | 56.30 |
| Two selection cases | 64.67 | 42.00 | 43.01 |
| Two source replays | 173.62 | 80.36 | 98.09 |
| Placement, generation and Git checks | 63.19 | 14.68 | 14.52 |
| Sensitivity | 161.38 | 139.45 | 155.96 |
| Four paper groups | 268.59 | 239.88 | 238.61 |
| Closeout | 165.26 | 158.27 | 161.47 |

Runner speeds differ. For each job take the median ratio of actual to
planned seconds for other groups with at least five planned seconds.
Require four observations, lowering the threshold to one second when
needed. All 31 jobs had enough observations. Multiply the observed
group time by 0.99836 (the median among job ratios of at least 0.835)
and divide by that job's ratio. For the one replay sharing a worker
with another replay, apportion the module time by the two measured
intervals between start and test completions in
[job 160416582606](https://github.com/mpmdw/JouleWise/actions/runs/51886073120/job/160416582606).
Divide shared fixture costs equally within a batch, allowing for rounding.

The map changes 20 unit estimates across nine modules. Split module
totals sum their parts. The longest planned worker drops from 164.89
to 158.31 seconds. These hints cannot establish a wall-time saving.
In particular, splitting closeout reduces its largest piece, with no
evidence that it uses less total compute after adjusting for runner speed.
