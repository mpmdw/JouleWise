# lm-ctl-01 pre-claim DC-in certificates | 2026-12-02

PR #985 (`align/2026-12-01-ctl01-dcin-certs`, draft) adds
`joulewise/cadence_looks/controls_dc_certificates.py`. Once both `lm-ctl-01`
spans are Checked, the command builds each dispatched leg's blind DC-in
certificate with the same `make_inputs` that stage 1 of the look runs. It
also writes a routing document that says what each leg needs under RL-202
§2.2: nothing, a research-lead disposition, a referral, or Ed when DC-in
loses its quorum. The design, the usage and the full test list are in the PR
body. This report records who built and reviewed what, the round-3
dispositions, and what is still owed.

Everything executed for this PR used synthetic fixtures and public source.
The command has never been run on custody.

## Builders and reviews

| Round | Builder | Commits | Review of the resulting head | Verdict |
| --- | --- | --- | --- | --- |
| 0 | Opus 5.5 | `272a493b7`, `153b7ae3b` | Sol 6.2 second look at `272a493b7`, then gate round 1 (fresh executing Sol 6.2) at `153b7ae3b` | FIX, five findings; then CHANGES_REQUIRED (1 HIGH, 5 MED, 2 LOW) |
| 1 | Opus 5.5 | `cadd2c235` | Gate round 2 (fresh executing Sol 6.2) | CHANGES_REQUIRED (1 HIGH, 5 MED, 3 LOW) |
| 2 | Opus 5.5 | `1a02e758d`, `c05e51f41` | Gate round 3 (Sol) returned no verdict; the lead records it as blocked by the provider's content classifier. Mythos 5.2 second look at `c05e51f41` | CHANGES_REQUIRED (1 HIGH, 1 MED, 3 LOW, 6 nits) |
| 3 | Mythos 5.2 | `b87f8d060`, `e3d217827`, `73d87ff21` | Fable 5.2 gate round 4 at `f8961dd00` (a second look for these commits: Fable and Mythos share a model); fresh executing Opus 5.5 gate on the three round-3 commits | CHANGES_REQUIRED (1 HIGH: shard 4 timing weight, outside round 3); then ACCEPT_WITH_NITS (1 LOW, nits) |
| lead | Opus 5.5 | `f8961dd00` (shard 4 isolation), `4c3bb87ff` (weight), this record | Fable gate round 4 (both); CI on the final head | |

The round-3 commits end with the lane's standing `Co-Authored-By: Claude
Opus 5.5` trailer. Each message also says that Mythos 5.2 built it.

**For the lead, before the next review starts (RL-230 §5.1).** Opus 5.5 and
Mythos 5.2 have now both built this code, so a review by either model is
not a non-builder review. The Mythos second look at `c05e51f41` predates
the Mythos build and stays a second look. Which review is the gate is the
lead's to name.

**The lead names it (2026-12-03).** For the round-3 lines, the non-builder
gate (RL-230 §5.1) is the fresh executing Opus 5.5 review of `b87f8d060`,
`e3d217827` and `73d87ff21` (ACCEPT_WITH_NITS). That covers the round-3
lines in the two look-path files rounds 0 to 2 never touched:
`controls_run.py:75` (`print_code/worker`) and `custody_pins.py:176-187`
(`print_code/custody_pins`). RL-230 §5.2's Mythos look-path audit (RL-197
step 13, RL-230 §6.1 step 18) still runs on the whole look path, but it is
not the non-builder gate for those lines, because Mythos 5.2 built them.
For every other line of this PR (Opus 5.5 built), the Fable and Mythos
reviews are non-builder reviews.

## Round 3: the second look's findings

| Finding | Disposition | Commit | Test |
| --- | --- | --- | --- |
| H1. Ordinary shard 3 red: healthy members of `tests.test_run_campaign_p2_rc` killed by the module's own 1.5 s cap | Fixed in the test module, by the lead's widening of this branch's scope. The cap is 8 s; details below | `b87f8d060` | The module itself; hosted CI on the final head |
| M1. No gate ledger in the PR body, no run report | This report. The PR body has the Tier line, the six Impact lines and the five rows; rows that wait on the gate say so | this report's commit | `scripts/check_gate_ledger.py` reads the section; it cannot pass until the lead fills the pending rows |
| L1. The pin-chain rule existed twice | Fixed. `custody_pins.checked_span_problems` states it once; `controls_run._check_inputs` and `controls_dc_certificates._checked_pins` both call it | `e3d217827` | `CheckedSpanTests`: two accepted Checks texts and eight broken ones, through the function and both callers |
| L2. The test class kept every synthetic world until class cleanup | Fixed. `world()` registers `shutil.rmtree` for its directory | `e3d217827` | Observed locally: the temporary directory held 122 MB mid-run, against the 1.35 GiB the second look sampled |
| L3. The new command had no entry outside its docstring | Fixed: a `Cadence looks` row in `CANONICAL.md`. The routing document's schema file is a follow-up (below) | this report's commit | None |
| N1. PR body said shard 1 | Fixed in the PR body: shard 2, worker 1 (run 46646634451) | PR body | None |
| N2. A test comment described this branch's history | Fixed: "There is no caller-supplied text flag." | `e3d217827` | None |
| N3. Timing note out of date order; local weight | Fixed. The note sits after the 2026-11-18 note and the weight is the hosted 820.239 s; details below | `e3d217827` | `tests.test_shard_tests` in hosted CI |
| N4. Per-module helper copies | Left, as the lead decided (optional) | | |
| N5. Span identifiers checked three times on the CLI path | Left, as the lead decided (optional) | | |
| N6. `python3 -OO` printed `INTERNAL` for a usage error | Fixed: the parser's description is a literal, not `__doc__` | `e3d217827` | `CommandWithoutDocstringsTests` |

Hand mutants, each run once and reverted: the shared rule without its
Close and Check loop fails five `CheckedSpanTests` cases; a stage-1 worker
that ignores the rule's result fails all eight; a parser that reads
`__doc__` again fails the `-OO` test with `INTERNAL`.

### H1: the member cap

- **What failed.** `_P2Stage.setUp` capped every member at 1.5 s. A healthy
  member is a cold Python start that writes a mock bundle. On the PR's
  ordinary shard 3 it took longer than that and the cap ended it. The log
  shows a healthy member at `duration_s` 1.536 with `exit_code` -15.
- **The change.** `MEMBER_CAP_S = 8.0`. The `cap_s` assertion reads the
  same name. The hang members' self-limit is still 12 s, now named
  `HANG_SELF_LIMIT_S` and fed to the member prelude. A module-level
  assertion keeps cap plus grace under it.
- **Why 8 s.** It gives a healthy member more than five times the old cap.
  A hang member is still ended by the cap: TERM at 8 s, and KILL at 9 s for
  the member that ignores TERM. Its own exit cannot come before 12 s, and
  that clock starts after the cap's. The cap is one timed wait on an event
  (`run_campaign.py`, `_HazardMemberWatch._run`), so it does not depend on a
  polling loop keeping up.
- **What else depends on the cap.** Each grandchild sleeps 30 s and each
  liveness check allows 5 s after its stage. The longest stage before a
  check is one hang member and one healthy member, at most 8 s + 8 s, so
  the check ends by about 22 s (with the 1 s grace before KILL and the
  stage overhead) and still tells a killed grandchild from one that
  ran out. `ReviewTeardownTests` and `ReviewRunnerTests` set their own 60 s
  cap and are unchanged. The SIGTERM driver never set a cap.
- **Cost.** Six hang members wait for the cap, so the module runs longer:
  66.896 s (run 47048358620) and 68.171 s (at `f8961dd00`) on hosted
  runners, about 20 s over its weight. Its weight in `scripts/test_timings.json` is still the hosted
  47.26 s of 2026-10-30; see follow-ups.
- **The timing weight was not used to move the module.** The weight
  decision below was made on its own grounds.

### N3: the weight, and where the modules pack

The weight is **820.239 s**, the hosted figure: the module's own
`MODULE PASS … tests=26 … seconds=820.239` line in run 46646634451
(head `c05e51f41`, ordinary shard 2, worker 1 of 4). The packer estimates
hosted shards, and the local 629.962 s under-reserved the hosted runner by
about 190 s. The timing map's other single-run entries are hosted lines of
the same kind.

Replay of `ci.yml`'s packing on this tree (it reproduces the estimates the
CI log printed for the old head, `3010.483,3010.482,…`):

| Weight of the new module | New module | `test_run_campaign_p2_rc` | Shard estimates |
| --- | --- | --- | --- |
| none (as on main) | absent | shard 6, worker 2 | |
| 629.962 (old head) | shard 2, worker 1 | shard 3, worker 3 | 3010.48 s each |
| 820.239 (this head) | shard 2, worker 1 | shard 2, worker 3 | 3042.20 s each |

So on this head p2rc shares a runner with the new 820 s module. The raised
cap is meant to hold there; the hosted run on the final head is the test.
445 of 535 units change shard against main either way.

### L1: is `custody_pins.py` frozen or pinned?

No, so the function was added.

- The frozen suite manifests list no source module. The four the second
  look checked still verify: `look_path/SUITE.sha256` (8 entries),
  `SUITE-v2.sha256` (15), `SUITE-v3.sha256` (22) and
  `frozen_v3_1/SUITE-v3.1.sha256` (6). The frozen directories are
  byte-identical to main.
- `AUDITED_KERNEL` (`controls_book.py`) pins seven kernel roles. Neither
  `print_code/custody_pins` nor `print_code/worker` is one.
- `lm-ctl-01` is not in `LOOKS.json`, so no registered pin of either role
  exists. Their digests are fixed at registration.
- `python3 scripts/repin.py --check` passes (16 pin families).
- `lm-interim-01.json` names `custody_pins.py` at `29f8b679…`. That records
  the code the interim look ran (its status is `run`). The file on main has
  been `cb764b61…` since the look-path build (`2580c306`), and nothing
  compares the old pin with the working tree.

The change is one new function and two call sites. `check_chain_problems`
and `run_state_item` are unchanged. The refusal tokens stay with the
callers: `FREEZE` in stage 1, `INPUT_BINDING` in the command.

This round therefore touches two more pinned-role files than round 2 did.
The roles changed by this PR are now `print_code/inputs`, `/reader`,
`/time_fields`, `/worker` and `/custody_pins`.

## Verification in round 3

Local, on a scratch clone of the branch (macOS, Python 3.13,
`taskpolicy -c utility`, at most two processes):

- `python3.13 -B -m unittest -v tests.contracts.cadence_looks.test_ctl_dc_certificates`:
  28 tests passed in 618.6 s, with TMPDIR on the internal disk. The
  temporary directory was empty afterwards. With TMPDIR on
  `/Volumes/JW-EXT`, which the lead's brief asked for, 19 errors and 2
  failures were `LAYOUT` refusals: that volume does not enforce ownership,
  so the private-root rule refuses every synthetic private directory. That
  is the limit the PR body already states, not a defect.
- `python3.13 -B -m unittest -v tests.test_run_campaign_p2_rc`: 35 tests in
  112.3 s, 32 passed and 3 failed. The passes include the two-timeout drain
  and the count-reset tests, which put four hang members and two healthy
  ones under the 8 s cap. The three failures are the sandbox's, listed
  under Not verified.
- The packer replay above; `shasum -a 256 -c` on the four frozen manifests;
  `python3.13 -B scripts/repin.py --check`; `py_compile` on the five
  changed Python files.
- The seat could not read the worktree's git directory, so the round was
  built, tested, committed and pushed from a scratch clone of the branch.
  The clone's tree was byte-identical to the worktree's at `c05e51f41`.

Hosted CI results for the final head are in the PR body, because this file
is part of that head.

## Hosted CI on `73d87ff21`, and ordinary shard 4

`73d87ff21` was the first head of round 3 (H1, L1 to L3, the nits and this
report).

- `ctl01-look-path` run 47048358446 passed, all 11 jobs.
- `ci` run 47048358620 failed in one job of 20, `test (3.13, 4)`.
- H1 held on ordinary shard 2: `tests.test_run_campaign_p2_rc` passed 35
  tests in 66.896 s on worker 3, while the new module (28 tests, 577.106 s)
  ran on worker 1. They overlapped for only about 23 s of p2rc's 67 s, so
  this run is weak evidence that the cap holds beside the heavy module.

**What failed on shard 4.** Worker 2 could not load
`tests.contracts.cadence_looks.test_look_path_followups`:
`ModuleNotFoundError: No module named 'joulewise.align.apple.episode_bundle'`.
The module before it in that worker was
`tests.contracts.cadence_looks.test_ctl_print_binding_acceptance`, which
passed. This PR had changed neither.

**Cause.** `frozen_kernel()` in the frozen
`frozen_v3/test_ctl01_hand_vectors.py` puts a temporary overlay first on
`joulewise.__path__`. `test_reader_fields_require_their_committed_values`
uses it inside the test process. When the block exits, `sys.modules` still
holds `joulewise.align` and `joulewise.align.apple` from the overlay, and
the overlay has been deleted. The next module in that process to import
`joulewise.align.apple.episode_bundle` for the first time cannot load.

**It was already on main.** At `4f35f03cd`, in one process, the caller's
six tests pass and then importing `test_look_path_followups` raises the
same error. The import alone succeeds.

**Why it showed on that head.** A worker runs its modules alphabetically in
one process. The two modules only share a worker under the packing that the
820.239 s weight gives:

| Weight of the new module | `test_ctl_print_binding_acceptance` | `test_look_path_followups` |
| --- | --- | --- |
| none (as on main) | shard 1, worker 3 | shard 5, worker 2 |
| 629.962 (round 2) | shard 4, worker 1 | shard 4, worker 2 |
| 820.239 (round 3) | shard 4, worker 2 | shard 4, worker 2 |
| 577.106 (the module's hosted time on `73d87ff21`) | shard 5, worker 1 | shard 4, worker 2 |

**The fix.** The lead widened this branch's scope to the caller. In
`test_ctl_print_binding_acceptance.py` the block is now
`with patch.dict(sys.modules), fixtures.frozen_kernel():`, so the modules
imported from the overlay leave `sys.modules` with it. The frozen helper is
unchanged. The weight stays 820.239 s; it was not moved to separate the two
modules.

Checked locally with the change applied: on a checkout of main, the caller's six tests pass and
`test_look_path_followups` then imports; with the import first, the caller's
six tests also pass. Hosted shard 4 on the head that carries the change is
the full check: a local run of the caller followed by all of
`test_look_path_followups` was stopped unfinished at the 20-minute budget.

The other `frozen_kernel()` callers in the ordinary shards run it in a child
process: `worker_fixture`, through the launchers in `test_ctl_print.py`,
`test_ctl_print_binding_acceptance.py` and
`test_ctl_print_reservation_acceptance.py`. `ctl_print_release_acceptance.py`
uses it in its own process, and that module is not in the shard discovery.

## Not verified

- The three p2rc tests that need `/bin/ps` did not run to their end
  locally: `test_hung_member_is_terminated_flagged_and_the_stage_continues`
  (which holds the `cap_s` assertion),
  `test_a_child_ignoring_term_is_killed_after_the_grace` and
  `test_a_reparented_descendant_stays_in_the_signalling_set`. The seat's
  sandbox denies `/bin/ps`, as the second look's did. Hosted CI runs them.
- That 8 s is enough on every hosted runner. It is a margin, not a proof;
  a shard 2 run on the final head is one observation.
- The whole suite on the merged tree (ledger row 2), and the frozen
  look-path workflow, were left to hosted CI.
- Nothing was run on custody. The science (RL-202 and RL-202a conformance,
  the blindness guarantees) was not re-audited in this round.

## Follow-ups

- **p2rc weight.** `tests.test_run_campaign_p2_rc` weighs 47.26 s and now
  runs about 67 s on hosted runners. Replace the weight at the next CI harvest. It was
  not edited here: a second weight change would repack the shards again,
  and the map takes observations, not estimates.
- **Routing schema file.** `joulewise.cadence_ctl_dc_routing.v1` has no
  schema file beside the other `lm-ctl-01.*.schema.json` files (second
  look, L3). The document is private and is read by people, not by the
  look. Owner: the lead decides whether one is wanted before the command
  is first run on custody.
- **N4 and N5** stay as they are unless the gate asks for them.
- **Unused import** `OPAQUE_NONNEGATIVE_INTEGER` in `controls_inputs.py`
  predates this branch (second look, item 7) and was not touched.

## Handoff

1. The lead names the gate (see above) and runs it on the final head.
2. After an accepted gate, the lead fills ledger rows 1, 2, 4 and 5 and
   confirms row 3 names the final head.
3. On custody, the lead's step is the two commands in the PR body's Usage
   section. `--out` must be on a volume that enforces ownership and is not
   the source's volume.

NEEDS_SPEC at handoff: none.
