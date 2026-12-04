# CI shard 1 split (2026-12-04)

Main's shard 1 hit RL-127's 60-minute limit twice. GitHub Actions job wall times
were 3,617 s on December 3 (run 47091563204) and 3,615 s on December 4
(run 47341771009). The lone long module was
`tests.contracts.cadence_looks.test_look_path_followups`.

The timing map now declares 25 individual methods at their hosted median
weights. The existing scheduler assigns them independently and computes a
remainder for all other methods. The 2,801.120 s whole-module weight comes
from two successful main jobs (145055424684 and 145093869768). Their wall
observations for this module were 3,382.126 s and 2,220.115 s. The largest
median method weight is 344.669 s. The remainder retains 289.820 s of the
whole-module weight, including class fixtures and the cost of methods
without individual timing attribution.

Follow-up methods that only copy two stage scaffold files to a fresh bench
now share one scaffold per class in each worker. Each writable fault world,
bench, and mutation matrix still builds its own fixture. The scaffold
builder still asserts successful stage 1, commit, and preflight, and each
fault case retains its original assertions.

## Verification

- Collected the whole module from the original source with unittest,
  then collected the IDs resolved from each of the six shards and their
  workers. Both multisets held 59 unique IDs, each once. The SHA-256 of
  each sorted, newline-terminated canonical ID list was
  `2c03d8f05d2724f28df11c3628f0287100c175a2942dc738d61e7ccec60668c0`.
  The other 537 ordinary units and two exclusive modules retained their
  inventory. The six modeled shards receive 4, 4, 7, 5, 4, and 35
  follow-up IDs respectively.
- Ran 25 focused scheduler and synthetic checks with Python 3.13 under
  `taskpolicy -c utility`. All passed. The baseline follow-up profile on
  the approved external scratch returned ownership-related layout
  refusals, so its durations were discarded. The fixture checks and full
  suite run in hosted CI. The PR body records the resulting wall times and
  final-head evidence.
