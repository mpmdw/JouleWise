# Can each minute and the total agree while the record still fails?

**Yes.** Adjacent minutes share a cumulative meter reading. Both need
the same value at that boundary. The [worked example](../guides/counter_budget.md)
has seven uncertain readings. Each adjacent pair fits its own work
budget and the total fits too. Across seconds one through four, however,
at least 32 J came in and the declared work allows at most 30 J.

The [offline calculation](../../joulewise/counter_budget.py) accepts
closed intervals for cumulative readings on one clock and separate
bounds in joules for each intervening gap. It returns the least and
most extra energy the whole record permits. Both include assignments
that attain them. A gap can have an unknown upper bound. An impossible
minimum rules out both estimates, even if another span exceeds its
budget. The guide explains the two scans and the backward construction.

This checks input consistency only. It cannot verify the inputs or
identify an omitted job. Neither the reader nor any measurement,
eligibility or release path calls this function. The calculations below
use invented cases and public data. We made no new power measurements.

## One public counterexample

We derived these checks from [HeteroServe](https://github.com/CEaussadawut/HeteroServe/tree/27ce999fbb6bba7a5b4aa8e6790ccdece4280583),
© 2026 Aussadawut Phathong, KMITL CE69-43, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [data terms](https://github.com/CEaussadawut/HeteroServe/blob/27ce999fbb6bba7a5b4aa8e6790ccdece4280583/LICENSE-DATA).
We selected intervals and compared two fields from the same strip.
No endorsement is implied. These data informed the design and cannot
establish the accuracy of either field.

The [Pi 5 record on outlet 2](https://github.com/CEaussadawut/HeteroServe/blob/27ce999fbb6bba7a5b4aa8e6790ccdece4280583/testbed/results/full_eval_tinyq40_fe4_20261020_20261021_101903/strip.csv)
has SHA-256 `300415be55ae345da6064c48e72bee3a6bd71ba6489fd491d19d3c943c1e33ef`.
In a 20-minute segment each minute fits, as does the total. From
Unix second 1792555020 through 1792555380, the counter must rise
by at least 1,184.4 J under the timing and rounding assumptions below.
The six minute entries permit at most 1,184.0256 J. The discrepancy
is **0.3744 J**. Allowing one second of timing uncertainty at each
boundary removes it.

## How often did the choice of clock matter?

Use all 17 non-smoke `full_eval_` folders with a request journal and
strip data in `testbed/results` on the linked revision. Use the outlet
mapping declared at the start of each journal. Keep the 62 mapped
outlet records separate.

1. Place each valid poll at its send time plus half its round trip.
   At each whole UTC minute boundary, bound cumulative Wh between
   the preceding and following polls, including equality. Convert to
   joules and widen by 1.8 J on either side, clipping at zero.
2. Interpret history slot zero as the last minute ending at
   `aenergy_minute_ts`. Convert mWh to joules and allow 0.0018 J
   either way. Check consistency with the two older history slots
   as the same minute moves through them.
3. Keep whole minutes with slot zero present, agreeing history entries
   and no gap over 0.6 s between the bracketing polls. Four of 5,054
   candidate minutes lacked a register entry and six failed the gap
   check. Split at missing minutes. The display allowances above are
   working assumptions about rounding.
4. For the timing comparison, use the same 5,024 minutes with at
   least five seconds of extra support on both sides. Move each
   earlier bracketing query back one second and each later query
   forward one second. All gaps still share a single unknown counter
   reading at a common edge. Each edge gets its own timing allowance.

| Comparison | Minutes outside limits | Totals outside limits | Inconsistent sequences |
| --- | ---: | ---: | ---: |
| All 5,044 minutes, midpoint | 72 | 3 of 68 | 29 of 68 |
| Common 5,024 minutes, midpoint | 72 | 3 of 68 | 29 of 68 |
| Common 5,024 minutes, ±1 s | 0 | 0 of 68 | 0 of 68 |

At the nominal times 25 sequences had discrepancies in both directions.
Their estimates are absent. A flexible timing allowance is different
from finding one shared clock correction. These results show how timing
alone can change a consistency verdict. They provide no evidence of
deliberate changes to any record.

## Implementation checks

Opus 5.6 (max) proposed the two end-to-end bounds and explicit gap
times. Astra 6.3 (persistent) built the implementation. An independent
Astra check enumerated histories and verified both optima. Gemini 4
Neon (xhigh) identified the six issues below. Astra reproduced them
on the prototype and integrated the changes. The PR records the
independent Neon review of the integrated code, the required final
Opus decision and the hosted test evidence.

The base failed to import the new module. On the first prototype the
expanded regression suite recorded 12 failures including subtests.
The revised version passes all 32 tests. We checked all six review
findings on the prototype.

- **Medium.** Adjacent discrepancies could merge through an exact
  reading. The amounts were right but the location could be narrower.
  Starting a new span at a fixed reading separates the two. Regression
  tests cover both directions and intervening uncertain readings.
- **Medium.** Three binary floats equal to `0.1` add up to slightly
  more than a float equal to `0.3` when their exact values are used.
  The guide and tests show exact conversion and the shortfall.
- **Medium.** A lag can give both signs. The API documentation and
  example require checking for shortfalls before interpreting excess.
- **Low.** An invalid hand-built allocation could produce an incorrect
  total. Spans and allocations now validate their structure. Constructing
  the outer result record directly does not perform an audit.
- **Low.** Gap and reading errors now identify the first offending
  index for scope, alignment, record type and counter reset checks.
- **Low.** Additional tests cover rational paths of four to six readings,
  the two histories in the guide, backward adjustment with a forced
  jump, multiple shortfalls, zero signs and numeric subclasses.

A separate calculation enumerated 1,114,479 small records with integer
endpoints and tested 3,609 more by exact difference constraints.
Across those cases a check of all endpoint pairs independently verified
the largest sum of disjoint discrepancies in each direction. Both
interpreters agreed. The same check on the public records reproduced
all sequence decisions and bounds after the localization change.
The larger checks used local analysis programs. The committed suite
includes a smaller independent enumeration.

Neon found two further gaps in the tests after integration. Direct
duration checks now distinguish an empty gap from a backward gap.
The tests also reject malformed assignments and check the index of an
offending gap even when earlier inputs are valid. Eleven additional
in-memory changes to validation and error messages went undetected
before these revisions. The expanded tests catch all eleven.

Both Python 3.13 and 3.14 passed the two examples, 211 focused tests and
five shard partition checks. The 34 new tests detected each of 30
isolated changes to the implementation made in memory. Five local Python
3.13 processes took 0.149, 0.155, 0.156, 0.168 and 0.180 seconds under
development load. Their median sets the [scheduling weight](../../scripts/test_timings.json).
The full sharded run belongs to hosted CI on this analysis machine.

~~~sh
python3 -B -m unittest tests.test_counter_budget tests.test_counter_intervals \
  tests.test_energy_consistency tests.test_power_reference tests.test_power_variance \
  tests.test_power_stages tests.test_power_bounds tests.test_power_ranges \
  tests.test_outer_bounds tests.test_shard_tests.ShardPartitionInvariantTests
~~~
