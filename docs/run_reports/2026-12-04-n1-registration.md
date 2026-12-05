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

## Current freeze record (registration §13)

| Item | sha256 |
|---|---|
| `joulewise/n1_edge_analysis.py` | `dd37a80e7998d3e22592f5f4d1dcb21cec45cdf40cf56b910c95b828f282547c` |
| `docs/registrations/n1_edge_v1.schema.json` | `62d8ce4a41d6250b58a3c1b424b99989f5111c27549f5f54262066c6ad28a0f3` |

The historical round-2 change (lead, 2026-12-04 06:42) added the
unobserved-contention count and sentence and yielded
`6aaf6ea8791e4bb7bf34f89318cfa818de6aff9386b69653a01bfc613b9fc4de`.
The round-1 analysis hash was
`9a87d9557db32f33e707de56df1cf9e068d16e4ae62e3d75a0cd95603c3d60df`.
Every hash in §13 matched its file at this handoff: the two above plus the
reused enclosure, reducer, bundle reader, pulse fit, distributions, identity
pins and stack lock. The registration's own sha256 is recorded in the seat
REPORT.md and the PR body, because a file cannot carry its own hash.

## Tests

`taskpolicy -c utility python3 -m unittest tests.test_n1_edge_analysis`
passed 29 tests in about 4 s (round 3) on the Air, including the 200-design coverage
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
  counts as assisted. Since round 2, the record counts kept runs with
  `quiet_cpu_ok` null per arm and prints the registered unobserved-contention
  sentence as a limitation.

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

## Lead answers (2026-12-04 06:42 PST) and what changed

1. τ_c: the lead checked 1.69 / 2.31 / 2.39 / 2.41 J against paper1.md
   Table S5 ("First-kind timing bound" column, main @ 2d5093213); all four
   match. §7.1 now cites that source.
2. Freeze addendum: the lead files it after the harness PR merges and the
   kits are built, before S1.
3. KM003C exploratory, two native strata, E3 on combined rails: these stand.
4. Collection close (S4's Check or 2026-12-10 23:59:59 PST, whichever first):
   confirmed; §3.3 says so.
5. Span re-arm rule: confirmed; §3.3 says so.
6. Unobserved contention: done. The record now has
   `counts.kept_by_arm` and `counts.quiet_cpu_unobserved_kept_by_arm`. When
   any kept run has `quiet_cpu_ok` null, the analysis prints a registered
   limitation sentence (§5.1 item 13, §7.4, §8.1, §8.2 order, §14 change 6).
   New test: `test_unobserved_contention_is_counted_per_arm_and_disclosed`.
   §13 carries the new analysis hash.

## Smoke go/no-go items this registration depends on

Each N1 bundle's anchor must resolve through `_derive_anchor_context`. Each
bundle must pair to exactly one prefill and one decode window whose prefill
start and decode end equal the row's stamps within 1 µs. Sync arms need
ordering blocks with `decode_submissions_before_fence` 0. Token hashes must
agree across arms within a cell.

## Round 3 (lead, 2026-12-04 07:50 PST; harness gate MED-5 and LOW-1)

- MED-5: the limitation sentence now also says that contention during the
  request is not observed. It prints whenever any run is kept. §5.1 item 2
  says `part1_exclusions` carries the bundle's `measurement_quality` codes.
  The sentence is rendered by the analysis, so the analysis hash changed:
  round 2 was `9499bba2…`, round 3 is `6aaf6ea8…`. §13 is updated in the same
  commit.
- LOW-1: §3.2 now describes the harness mechanism: a grid projected once at
  handoff, and a median-record-width fallback period. Disclosed as §14
  change 7. The realized-fraction rule is unchanged.

## Executing and cold review revision (Sol, 2026-12-04)

Built from PR #1008 head `1aa36c882`, before any N1 hardware data. The
cold and executing reviews both required changes. The lead ruled that E1
describes observed native and gapped arms, with common realized-bin weights
and qualitative Part 1 transfer only. E2 evaluates the native total against
its own enclosure and reports same-phase gapped totals alongside it. E3
reports descriptive interval coverage, including unresolved fits.

The analysis now requires a pre-arm freeze commit and an outcome-blind close
commit. This binds the roster, selected attempts, rows bytes, kit and config
identities. Bundles must link their internal epoch and monotonic witnesses
to the row. The eligible native token population is formed after span and
run checks. V1 uses three whole quiet records and E1 uses common complete
cases. The registration records the deterministic S4 close, single non-S4
retry, and smoke and publication branches. The rows schema is byte-identical
to #1007 at `4fc0fc8bee`.

The 49 targeted N1 tests passed locally under `taskpolicy -c utility`.
They exercise synthetic data only, including close/refusal cases, revised
estimands, admission probes and dependency-pin drift. Hosted CI owns the
merged-tree suite. The lead owns the exact-head independent reviews,
physical freeze and hardware gates. The pre-arm freeze and S0 are still due.

The test-only follow-up strengthens the token-reference tie assertion and
verifies the two inclusive gap endpoints against coherent witnesses. The
adapted mutation replay caught all 18 cases. M17 tests loss of the separate
E2 diagnostic because the revised registration removes the former veto.
The unchanged analysis also passed the 288-run synthetic replay from
#1007's writer through committed manifests and the real bundle reader.

## Round 3 under RL-243 (Sol 6.2, 2026-12-04)

The publication command has four absent forms and includes any complete
record present on main at the registered cutoff. Tests build synthetic
Git history, including a registration merge, a late record and a
structured refusal at the deadline. The selector reads tree metadata and
a structural receipt without opening the record. Section 8 carries the
ruled Part 1 label, symmetric interpretation, OUTSIDE limitation and
E3 table rule. Section 13 pins the changed analysis in the same revision.
The harness rows schema is unchanged.

Round 2's hosted shard 5 ran `test_sibling_pinset`,
`test_agent_census_concurrency` and `test_finalize_analysis_manifest`
in that order in worker 1. The first populates the fixture cache. Python
3.13's fork worker clears inherited exit callbacks, releasing the fixture's
`TemporaryDirectory` owner in the child and deleting the shared directory.
A synthetic fork probe reproduced the loss and passed with a retained
owner. The fix keeps each cached fixture's directory owner reachable.
A fresh-process regression checks both caches in hosted CI. The main
control passed the finalizer module with a different worker grouping.

The local run was limited to N1 under `taskpolicy -c utility`.
The PR record lists the builder models and the pending Mythos 5.2 gate.

## Round 4 (Sol 6.2, 2026-12-04)

The Mythos 5.2 executing gate at `d62040493` returned `CHANGES_REQUIRED`.
The same seat wrote RL-243. Its report is
`mythos-gate-pr1008-1204/REPORT.md`. The earlier Sol 6.2 registration and
executing code reviews are `sol-review-pr1008-reg-1204/REPORT.md` and
`sol-review-pr1008-code-1204/REPORT.md`. The lead owns the round-4 delta check.

| Gate finding | Disposition |
|---|---|
| H1 | Registered a 0.65 s quiet wait and exercised the projected grid at all four phases across synthetic alignments and width jitter. Marked the 0.40 s V1 shortage fixture as deliberately shorter. The #1007 builder owns the matching harness change. |
| M1 | The registration freezes at S0. RUN_STATE and the run record carry the pin and kit commitments, bound by the separate freeze manifest. Named the frozen checkout and rehearsed it synthetically. A production-path test refuses an in-file addendum. |
| M2 | Removed the unreachable clock-step claims in §5.1 and the S0 table. Verified the first round-4 commit kept the analysis digest `dd8b26f94c15bfb9445fb677304847136a80ac6e4543b28b4490ba0ef035ff37`. |
| M3 | The #1007 harness seat owns the operator instructions for the executable smoke gate. |
| L1 | Whenever any E1 cell is estimable, render the Part 1 limitation. The full comparison still requires all four cells, both unflagged prefix checks and an exact roster. |
| L2 | The production CLI emits a receipt notice and exit status. Before S0, the lead assigns a publisher to commit the unopened record on receipt. The magistrate preserves handoff time and the lead records the reason for delay. |
| L3 | Registered that the current harness emits `not_wired`. E2 and E3 will be NOT ESTIMABLE on that path. |
| L4 | Reject a cutoff-main commit with a committer timestamp after the inclusive deadline. Main's actual state at cutoff comes from GitHub activity. |
| L5 and selector nits | Reject incompatible structural evidence, reconcile commits found on main with supplied references, require evidence of a completed counted run for form (c), and use the actual first entry to main for the registration date. Tests exercise the selector against synthetic Git history. |
| Publication and display nits | Added the fixed included-refusal sentence, the sensitivity display rule, the unflagged prefix interval and decision-preserving display precision. Cleaned up the label and stale prose. |
| Schema title and trailers | Preserved the shared, pinned rows schema as allowed by the gate. Identified Sol 6.2 in the new commit bodies and the PR builder record. Kept the required Opus co-author and session trailers. |
| Stale hash | Updated the current freeze table above and kept the historical digests in the handoff chronology. |

The analysis digest in §13 changed for the output, receipt and selector
work, including the verified run-record identity fields. The estimator,
interval rules, admission, smoke predicates and shared schema are unchanged.
This round used synthetic inputs and the hosted checks. No hardware ran.
