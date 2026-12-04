# N1 registration and frozen analysis (`n1-edge-v1`): handoff

Seat: Opus 5.5 builder `op-n1-reg-1204`, 2026-12-04 (PST). Spec: RL-238
(`origin/audit/2026-11-10-fable` at `361c643f4`, last section of
`docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md`). Branch
`reg/2026-12-04-n1-edge-v1`.

## Delivered

- `docs/registrations/n1_edge_v1.md`: the registration.
- `docs/registrations/n1_edge_v1.schema.json`: the rows contract
  (`n1-edge-v1/rows/1`), first pushed at `09e6e41f0`; the harness seat was
  notified with its sha256.
- `joulewise/n1_edge_analysis.py`: the frozen analysis.
- `tests/test_n1_edge_analysis.py`: synthetic simulator, power-model check,
  decision scenarios, registration and code consistency.

## Freeze record (registration §13)

| Item | sha256 |
|---|---|
| `joulewise/n1_edge_analysis.py` | `9a87d9557db32f33e707de56df1cf9e068d16e4ae62e3d75a0cd95603c3d60df` |
| `docs/registrations/n1_edge_v1.schema.json` | `62d8ce4a41d6250b58a3c1b424b99989f5111c27549f5f54262066c6ad28a0f3` |

Every hash in §13 matched its file at this handoff: the two above plus the
reused enclosure, reducer, bundle reader, pulse fit, distributions, identity
pins and stack lock. The registration's own sha256 is recorded in the seat
REPORT.md and the PR body, because a file cannot carry its own hash.

## Tests

`taskpolicy -c utility python3 -m unittest tests.test_n1_edge_analysis`
passed 28 tests in about 6 s on the Air, including the 200-design coverage
check and the registration/code consistency tests.
`tests.test_docs_freshness` passed 31 tests. Hosted CI runs the full shards;
the new module is picked up by the shard discovery.

## Reviews

Owed, run by the lead after the PR opens (RL-238 decision 8): a cold Sol
6.2 high review of the registration and a Sol 6.2 high code review. The
seat's own interim sub-reviews did not finish and returned nothing.

## Harness alignment (PR #1007 at `0b2153464`)

- `joulewise/cadence/n1_edge.py` `schedule()` was compared with the
  analysis's `registered_roster`. They are identical for S0-S4, in
  (model, workload, arm, phase) order and seq.
- The schema bytes are identical on both branches.
- The harness emits `bracket.status: not_wired`. The registration then makes
  E3 and E2 NOT ESTIMABLE; E1 is unaffected (RL-238 decision 5).
- The harness emits `quiet_cpu_ok` and `battery_assist` as `null` where the
  Part 1 runner does not observe them. `null` neither excludes a run nor
  counts as assisted.

## Synthetic power-model check

The check ran at registration with 1,000 designs per point: 4 cells × ΔP
5-300 W, 28 points. Coverage of I was at least 0.995 at every point. Words
followed the true β: WITHIN at small ΔP, INDETERMINATE near τ, OUTSIDE well
beyond τ. The table is in registration §9. The script is not committed: it
loops the committed simulator and `beta_for_pair`. CI runs the same check at
200 designs.

## Not done here, owed

- The two Sol 6.2 high reviews (above). This seat could not launch either
  one:
  - `codex exec`'s own seatbelt sandbox cannot nest inside this seat's shell
    sandbox (`sandbox_apply: Operation not permitted`);
  - the project Codex MCP adapter is pinned to `gpt-6.1-sol`, and its tool
    needs a permission this non-interactive seat does not have;
  - bypass flags are forbidden.
- The lead's freeze addendum, before S1 arms: the N1 pin, the kit sha256 and
  the run-config paths with their sha256 (registration §13).
- τ_c verification against paper1.md Table S5. This seat did not open the
  paper (blinding rule). The values are 1.69, 2.31, 2.39 and 2.41 J, taken
  from the Opus design report.

## Open questions for the lead

1. **τ_c values.** Please verify 1.69 / 2.31 / 2.39 / 2.41 J against
   paper1.md Table S5 before S1 arms (registration §7.1). This seat did not
   open the paper.
2. **KM003C is descoped from the registered analysis** (§14 change 2). The
   meter is not used in A_id or E5, because aligning the meter stream is new
   estimator code that could not be reviewed today. The feed still runs; any
   meter analysis is exploratory.
3. **Native strata.** The native arm uses two measured-edge strata (record
   centre and ends) instead of four quadrants (§14 change 1). With four
   quadrants, simulation left a quadrant under 2 runs in up to 2.7% of
   designs, and in 6% when envelope-matched.
4. **E3 fits the combined CPU+GPU+ANE rails**, the N1 boundary. Part 1's
   pulse capture fitted the GPU rail (§14 change 3). An undetected fit is
   excluded from N and counted; above 10% undetected, E3 is NOT ESTIMABLE.
5. **Collection close (§3.3).** Collection closes at S4's Check or at
   2026-12-10 23:59:59 PST, whichever comes first. This date is mine; RL-238
   sets no close date. Please confirm or replace it before S1.
6. **Span re-arm (§3.3).** At most one span may be re-armed, with its
   identical roster, if its close was not clean and fewer than 36 of 72 runs
   completed. A lead item decides this from status counts. The analysis reads
   one rows file per span.
7. **Unobserved contention.** The harness emits `quiet_cpu_ok: null` where it
   cannot observe contention, so `n1.quiet_cpu` may never fire. The record
   does not count the unobserved runs separately. If the lead wants that
   count printed, it is a small change to `counts` before the freeze and
   needs a new analysis sha256.
8. **Smoke go/no-go items this registration depends on.** Each N1 bundle's
   anchor must resolve through `_derive_anchor_context`. Each bundle must pair
   to exactly one prefill and one decode window whose prefill start and
   decode end equal the row's stamps within 1 µs. Sync arms need ordering
   blocks with `decode_submissions_before_fence` 0. Token hashes must agree
   across arms within a cell.
