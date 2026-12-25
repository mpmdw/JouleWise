# Parallel calibration exit tests

The permanent check named `calibration-exits-exclusive (3.13)` now checks the results of the range classifier, ordinary test matrix, both exit partitions and the crash matrix. It requests a verification job even if a dependency fails, is cancelled or is skipped. A full run and a documents-only run must provide valid, mutually exclusive code and state outputs and a well-formed Python list containing 3.13. The list is produced by our own workflow. A documents-only range uses one placeholder instead of launching two copies. These changes apply to both workflows. They leave the branch rules and the 12 ordinary shards unchanged.

## Synthetic workload

Four independent test methods run on a separate machine. The other 49 stay together, including all checks that rely on one shared generation. Both parts install the host-command guard. The loader uses the actual methods, so a deleted or renamed independent test cannot silently disappear from its list. New tests enter the shared part unless explicitly assigned. The added test compares both selections with ordinary discovery. A skip, failure, unexpected result or partial run fails a partition.

The [Arm comparison](https://github.com/mpmdw/JouleWise/actions/runs/51764496992) and [x86 comparison](https://github.com/mpmdw/JouleWise/actions/runs/51764504597) launched an unmodified control job and both parts together. These were one-off observations, at `ce99ee0bf22427cb7c3263c9138c32433ed1344c` and `88586e0a10a669460d9d666caeeb6c967147d32d` respectively. The partition runner and original test module in this change match the tested snapshots. Per architecture, the two rosters combined equalled the control's 53 test IDs exactly. All 73 witness cases started and passed once in the shared partition, with none in the independent partition.

| Machine | Control job | Last partition | Test time inside control | Shared partition | Independent partition |
| --- | ---: | ---: | ---: | ---: | ---: |
| Arm | 353 s | 217 s | 301.306 s | 181.480 s | 121.581 s |
| x86 | 511 s | 221 s | 462.075 s | 187.248 s | 117.893 s |

Elapsed time starts at job creation. The two partition columns on the right show time inside the test runner. The comparison excludes the new result check. Its cost applies after the slowest dependency. A [separate full-workload trial](https://github.com/mpmdw/JouleWise/actions/runs/51796343130) spent 9 s on a similar final check, including runner allocation. At the current 12-shard setting, ordinary tests can be slower than either exit-test layout, so total workflow duration may increase. Splitting this workload removes a separate five-minute limit when the ordinary tests run in parallel on more machines.

## Checks

The workflow tests exercise success, failure, cancellation, skipped prerequisites, missing or malformed range outputs and both valid classifications. Local tests cover the guard's installation in a fresh interpreter. No calibration policy, expected exit code, witness data or production capture changes.
