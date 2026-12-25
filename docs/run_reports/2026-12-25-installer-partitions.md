# Spread the installer test transactions across CI workers

25 December 2026. The scheduler can assign these temporary test fixtures independently. No change to the installer, launch configuration or any live session.

## Comparison

The [paired hosted experiment](https://github.com/mpmdw/JouleWise/actions/runs/51764748274) ran the module alone on Ubuntu x86 with Python 3.13. One job ran the original module on `2a0fa1dc1e66fe0af1a9a2b1a40c4a457641db4b`. Six jobs on `1884afe8d12599cd98e96221603c5c9e3e6190ea` used the real shard dispatcher to distribute the same work.

| Metric | Original | Split |
|---|---:|---:|
| Longest interval from job creation to completion | 661 s | 180 s |
| Longest test step | 614.33 s | 118.32 s |
| Total of test steps | 614.33 s | 619.32 s |
| Active runner time including setup | 654 s | 884 s |
| Methods run | 85 | 90 |
| Skips | 0 | 0 |

The slowest job finished 72.8% sooner. The extra five dedicated jobs cost 230 runner-seconds, mostly startup. The proposed scheduling hints use the existing workers. This change does not add jobs to the CI matrix. With 130 full runs over 30 days the dedicated-job comparison scales to 23.9 vs 6.5 hours on the longest path and 23.6 vs 31.9 active runner-hours. Both arms have zero incremental runner cost at the public standard runner rate. These are isolated scenarios. The full suite includes other work on those same workers.

Replaying the ordinary CI schedule on `e821abbef` and `a226769ed` with 12 shards and four workers each leaves the total weight at 31,279.7 across 585 modules. The split raises the unit count from 639 to 649. The heaviest scheduled worker drops from 748.4 to 722.4 (3.5%), where the parallel steps tests become the largest unit. Over 130 full runs that would save about 56 minutes if each unit of weight took a second and that worker always finished last. These weights come from the older x86 scale. Neither that projection nor the six-job experiment measures end-to-end savings on the current Arm fleet.

For a separate check on Arm, the unsplit module ran for 512.5 s in [the primary workflow](https://github.com/mpmdw/JouleWise/actions/runs/51773694870) and 617.2 s in its [self-test](https://github.com/mpmdw/JouleWise/actions/runs/51773695005). In six successful scheduling trials [C](https://github.com/mpmdw/JouleWise/actions/runs/51769845349), [D](https://github.com/mpmdw/JouleWise/actions/runs/51772999974), [E](https://github.com/mpmdw/JouleWise/actions/runs/51775953345), [G](https://github.com/mpmdw/JouleWise/actions/runs/51780127995), [H](https://github.com/mpmdw/JouleWise/actions/runs/51782527685) and [L](https://github.com/mpmdw/JouleWise/actions/runs/51788409534) the largest installer group took 92.2 to 119.5 seconds. Each ran 90 methods in 9–11 groups. Those trials also changed other parts of the suite, so the paired run above is the direct comparison.

## Coverage and risks

Two methods previously looped over all transaction modes. Now each of the two marker states has separate methods for bootstrap failure, uninstall and commit refusal. The new coverage check invokes the six wrappers with a recording function and compares the multiset of calls with the intended product. The existing two coverage references point to the new methods. The old two direct method selectors no longer work.

An offline comparison on Python 3.13 and 3.14 replaced the inner fixture operation with a recorder in both versions. The subtest arguments match in order for 198 cells, with 108 and 90 originally, then three groups of 36 and three of 30. The syntax trees of the original subtest, fixture and assertion block match. The hosted logs also matched all 83 methods whose names did not change, the six new wrappers and the coverage check.

The timing map declares ten methods plus the module remainder. Four-, six- and eleven-way partitions each reconstructed the complete 90-method multiset with the same total scheduling weight of 748.4. The transaction cells use temporary directories. Other tests can use per-test setup and cleanup. Limited host capacity can still slow the timeout cases when they run together. Existing tests use simulated service state and the time bounds are unchanged.

To check the schedule locally run `python3 -m unittest tests.test_night_agent_install.TransactionTests.test_retention_parts_cover_the_whole_product tests.test_shard_split tests.test_shard_tests tests.test_ci_reusable tests.test_quick_suite`. The original 84 focused checks passed on Python 3.13 and 3.14. After merging `e821abbef` into the branch, both interpreters passed 85 checks on `a226769ed`. The full hosted checks exercise the actual fixture products.
