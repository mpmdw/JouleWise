# lm-inst-01 executor on main, 2026-12-01

Draft PR #986, branch `look/2026-12-01-inst01-executor`, base `origin/main` at `c1822cd99`. Builder: Claude
Mythos 5.2. A from-scratch executor for the one description look `lm-inst-01` (instrument floors, 36 positions of
`f2-inst-01..03`), written as a lean alternative to reviving PR #868. `lm-stab-01`, `lm-stab-02` and `lm-hp-01`
are not built. No custody, energy, power, meter, transcript, sealed or restricted file was opened; every
observation in every test is invented.

**Status: ready for review.** All 13,864 kept frozen cases and the 47 builder tests pass on hosted CI on the final
code. One hosted job is cancelled at its time limit inside an lm-ctl-01 module of main's (see Results). The
executor has read no real input, and four questions are open for the research lead before a real run.

## What was built

| File | Lines | What it is |
|---|---|---|
| `joulewise/cadence_looks/description.py` | 1,013 | Ledger row and manifest admission, exact-path and root-identity checks, the energy-blind census, the gates, `score`. The manifest's `reader` pin |
| `joulewise/cadence_looks/description_prints.py` | 845 | One leg's interval admission and the hold, turn, gain and edge prints, in exact rationals |
| `joulewise/cadence_looks/description_worker.py` | 183 | Process boundary: `host-id`, `stage1`, `stage2`, `validate-public`; reservation, confinement, publication |
| `joulewise/cadence_looks/description_verify.py` | 107 | RL-194a hash-only verifier, run as a separate `-I` process |
| `scripts/cadence_description_run.py` | 14 | Launcher, same path and arguments as PR #868 |
| `tests/contracts/description_looks/frozen_suite.py` | 100 | Collector that cuts the frozen suite to its `lm-inst-01` cases |
| `tests/contracts/description_looks/test_inst01_builder.py` | 940 | This build's own checks, 47 tests |

Executor code is 2,162 lines against PR #868's 2,523 for three looks (`description.py` 2,246, worker 143, inputs
120, launcher 14). The whole PR is about 3,400 added lines outside three sets of bytes carried over unchanged:

- **PR #868's frozen suite v5** (`tests/contracts/description_looks/frozen/`): five test modules, the design
  archive, the stability index and the edge oracle, all eight digests equal to `description-v5.sha256`.
- **PR #868's `lm-inst-01` schemas** (`stage1`, `output`, `restricted`) and its v2 manifest schema with the optional
  RL-194 `inputs` envelope (sha256 `671bfcb6…`).
- **lm-interim-01's step-3 loader** `joulewise/cadence_looks/step3_energy_ratios.py`, sha256 `84a1a553…`, the blob
  at `eb449af64` and at the execution checkout `471142a7b`. Main keeps the interim look's code in history, not in
  its tree, and RL-181 section 2.4 reads the GPU rail through this loader, so the file is on disk here and the
  executor execs only `load_gpu_trace` from it.

Reused from main without change: `manifest_dispatch.py` (final validator, notices, descriptor handling),
`transfer_release.py` (stream confinement, failure type names), `custody_pins.py` (pin list, Check chain),
`description_inputs.py` (`PinnedInput`), `scripts/run_state_items.py` (typed lead items). `description.py` pins
every file it executes besides the manifest's eight code pins (`EXECUTABLE_DEPENDENCIES`), and the worker refuses
if any other module of this checkout is imported.

## Contract kept from PR #868

- **Command line.** `scripts/cadence_description_run.py {stage1|stage2|validate-public} --repo R --look-id
  lm-inst-01 [--candidate P]`; the final manifest is validated by the child `python -m
  joulewise.cadence_looks.manifest_dispatch validate MANIFEST --final`. Exit 0, exit 2 before any read, exit 1 with
  `stage2_error` and a type name after the first read.
- **Entry points and seams the frozen suite calls:** `Snapshot`, `census`, `verify_gates`, `score`, `Signals`,
  `print_leg`, `step3_reader`, `_support_metadata`, `Signals.interval_values`, `_interval_refusal`, `average`,
  `cross`, and a `validate_public` that returns the public bytes before the reservation.
- **Schemas.** Stage 1, `PUBLIC.json` (five fields, plus `n_interval_ledger_mismatch` under RL-194 pins) and the
  four custody tables are written to PR #868's schemas unchanged.
- **What lm-ctl-01 consumes (RL-197).** Main's own `controls_manifest._instrument_schema`, `_instrument_members`
  and `_hold_pool` are run in the builder tests on this executor's manifest, restricted schema, stage-1 artifact
  and `hold.json`, with the reason vocabulary of `lm-ctl-01.hold-reasons.v1.json`. They accept it, including the
  whole-member `interval_ledger_mismatch` form. LOCAL: pass.

## PR #868 defects not reproduced

| Finding | What this executor does | Check |
|---|---|---|
| N4-5, time budget against the kit ceiling | `over_time_budget` is wall time against the leg's own planner budget; the kit's `leg_budget_s` only bounds that budget | builder `Stage1.test_n4_5_*` |
| N4-6, `span_id` KeyError | `SPAN_ID_SOURCES`: the receipt's `span_id`, then an issued-item hook that returns nothing. A span no source answers refuses naming the receipt and RL-200a | builder `Stage1.test_n4_6_*`, `test_rl200a_*` |
| N4-7, hostname | RL-184's `hw1:` literal from `ioreg`, compared at the worker boundary before the reservation; the row must carry a `hw1:` value | frozen RL-190 `host_lm_inst_01_*`; builder `HostLiteral` |
| N4-10, case-sensitive disjointness | Every directory is walked through no-follow descriptors with its on-disk spelling, and roots are compared by `(device, inode)` | builder `Stage1.test_n4_10_root_aliases_refuse` |
| Audit 2, 593/600 abort | The ledger bounds the recording from above. A slot with no recording is `coverage` and the look goes on | builder `Stage2Ledger.test_nominal_slots_*` |
| Audit 2, contamination flag hides an omission | Under RL-194 pins the DC-in file's stamps are reconciled with the ledger whatever the presence and cleanliness flags say; a matching contaminated stream keeps `meter_contaminated`. Without pins an absent or contaminated stream's file stays closed, as the frozen suite requires (RL-191 section 1.2) | builder `Stage2Ledger.test_under_pins_*`, `test_without_pins_*` |
| Audit 2, recovery grid drift | Under pins the grid starts at the recorded first stamp, also when DC-in is contaminated | builder `Stage2Ledger.test_under_pins_the_recovery_grid_*` |
| Audit 2, decode before pin check | Under RL-194 pins, a span's operational file passes its Check-time hash before it is decoded, roster files and unlisted identities alike | builder `PinnedInputs.test_an_operational_file_*` |
| RL-202 section 3, open reason list | `hold.json`'s null reasons are a closed list in the writer, equal to the list lm-ctl-01 pins; any other reason fails closed | builder `ControlsContract.test_rl202_*` |

An independent seat read the four modules against the rulings (no suite run) and reported eleven findings, none a
wrong number on admitted data. Fixed in this PR, each with a builder test (`NativeRows`, `Boundary`):

| Finding | Fix |
|---|---|
| The bundle writer's `power_trace.csv` has its columns in another order than the fixture's (`joulewise/bundle.py:57-62`); an exact-order check, which PR #868 also has, would have refused the first real leg after the read and spent the look | Columns are taken by name, as the pinned step-3 loader takes them |
| The writer derives each interval start from its end in binary64 (`adapters/powermetrics.py:2013`), so neighbours can overlap by float dust; overlap was a refusal after the read | Overlapping rows are integrated row by row, as the pinned step-3 `Trace` integrates them. Ledger membership stays exact. **This is a research question; see Open questions 7** |
| A malformed row of a rail no print reads refused the look | Only the three listed rails are held to the row checks |
| A sensor record with no `fan_keys` raised after the read | It is an incomplete fan reading, `no_complete_fan_reading` |
| `recovery_s` printed `hold_or_sd_undefined` where the hold had refused | It prints the hold's own reason (RL-191 section 1.1) |
| A pre-read refusal reached the caller as one fixed line, so RL-200a's "names the span and the failed row" held only in process | Before the first read the notice carries the refusal's text, which names records and paths and never a value |
| A ledger mismatch under a manifest with no input pins failed after scoring with nothing in custody | The count is published (RL-194b: "the look continues and publishes") |
| `PUBLIC.json` was published by a rename, which replaces | One exclusive link into the directory admitted before the reservation, then both directories are synced |
| The ledger words `run` and `frozen` were not treated as spent | They are |
| A float threshold through the public `cross()` seam interpolated in binary64 | Exact for any numeric threshold |

Reported and left as they are: a support ledger that lacks its clock or stage stamps still fails the leg after the
read (the stage-2 schema has no null form for `unobserved_s`; the ledger's shape belongs in the review record);
`validate-public` cannot check a pinned record's count (PR #868's contract); the receipt's `legs` must list the
legs that ran, as the fixtures write it.

Not addressed, and why: **N4-8** (an attempt-2 leg refused because the attempt-1 zero-leg receipt is in `ops/`) was
found on a stability leg. Whether any `f2-inst` span closed with no leg and was re-issued is a custody fact I did
not look up; an unlisted bundle for one of the three kits still refuses. **N4-9** is in main's
`custody_pins.PinnedCustody.locate`, which this executor does not use for reads (it reads through
`PinnedInput`).

## The frozen suite: what was ported, what was dropped

The suite is carried byte for byte and never edited. Each `test_inst01_*.py` defines subclasses of the frozen test
classes in which dropped cases are hidden. A builder test pins the kept and dropped counts.

| Frozen module | Cases | Kept | Dropped |
|---|---|---|---|
| `test_desc_looks_acceptance` | 3,397 | 2,322 | 1,075 |
| `test_desc_looks_v22` | 13,303 | 11,323 | 1,980 |
| `test_desc_looks_rl190` | 187 | 174 | 13 |
| `test_desc_looks_rl192b` | 31 | 9 | 22 |
| `test_desc_looks_rl193` | 37 | 36 | 1 |
| Total | 16,955 | 13,864 | 3,091 |

**Dropped, 3,085: the case runs `lm-stab-01` or `lm-stab-02`.** Selected by name (`lm_stab_0N`, the v2 family's
`stab` token, the supplement's `stability` label, the RL-190 kit-15 wall cases). Out of scope by the brief.

**Dropped, 6: the case names `scripts/cadence_look_run.py host-id`.** RL-190 `host_cli_{lower, mixed, missing,
malformed, two}` and RL-193 `hardware_identical_lines_one_value`. RL-184 section 1.1 names that CLI; it is the
interim look's launcher, which main retains in history and not in its tree (RUN_STATE 612). I did not create a
file of that name on main. The same six vectors run in `test_inst01_builder.HostLiteral` against
`scripts/cadence_description_run.py host-id`. LOCAL: pass. **This is the one place I judged a frozen expectation
not satisfiable on main as written; the ruling's literal is met, its path is not.**

**One frozen expectation I changed my code to meet and want seen:** RL-190 `ancestry_uncommitted` commits a
`stage1_committed` row without `stage1_commit` and then the full row. PR #868's rule "the row is immutable once
stage 1 is committed" refuses that history. I allow exactly one change: the row may gain the pointer to the commit
that holds the artifact it already names by path and sha256.

## Results

HOSTED is PR #986's `ci` run 46641720140 on head `cd7f983ac`, the final code (ubuntu-latest, Python 3.13), where
the reservation directory has its real name. LOCAL is this seat on the same code, Python 3.13.

| Module | Kept | HOSTED | LOCAL |
|---|---|---|---|
| `test_desc_looks_acceptance` (4 parts) | 2,322 | 2,322 pass | 2,285 pass. The other 37 need the reservation, which this seat cannot create: with a stand-in directory name 36 pass, and `once_post_mkdir` injects its fault on the literal name |
| `test_desc_looks_v22` (6 parts) | 11,323 | 11,323 pass | 11,323 pass |
| `test_desc_looks_rl190` | 174 | 174 pass | 174 pass |
| `test_desc_looks_rl192b` | 9 | 9 pass | 9 pass |
| `test_desc_looks_rl193` | 36 | 36 pass | 36 pass |
| `test_inst01_builder` | 47 | 47 pass | 47 pass |

- **All 13,864 kept frozen cases and the 47 builder tests pass on hosted CI on the final code.** Every publication,
  post-read failure and once-only case passed there on the real `RESTRICTED` name; this seat cannot create a
  directory of that name, so hosted CI was their first real run.
- **One hosted job did not finish, and not on this look's tests.** `test (3.13, 5)` was cancelled at its 60-minute
  limit while main's `tests.contracts.cadence_looks.test_look_path_followups` (lm-ctl-01) was still running. Both
  lm-inst-01 modules in that shard had already passed (`acceptance_p2` 589, `v22_p6` 1,874). That module is
  weighted 334.5 s in `scripts/test_timings.json`; on this PR's previous run it took 2,342 s, and PR #868's branch
  lost its own shard to the same module and the same limit today (run 46627140812). I did not change its weight.
  A re-run of the job ended the same way: the module passed after 3,307 s and the job was cancelled at 60
  minutes before its worker could report. Main's own shards were cancelled inside the same module on
  2026-11-26 (runs 45856377643 and 45855423369), before this branch existed. So the PR's checks show one
  cancelled job, and it will recur on any branch until that module is split, re-weighted or given more time.
- **The previous hosted run** (46632034566 on `ffede48d0`, before the review fixes) passed every kept frozen case
  except ten that import `jsonschema`, which hosted CI did not install: nine RL-190 `schema_*` cases and RL-193
  `legacy_bare_drop_invalid_in_committed_schema`. The branch now installs `jsonschema==4.25.1`, the pin PR #868
  used, in the two shards that run those modules (`ci.yml`, `ci-reusable.yml`), and they pass. The builder tests
  also check stage 1, the public record and the four custody tables against the committed schemas without it.
- **In process, on invented legs:** the prints equal the research lead's RL-188 edge oracle
  (`description-edge-ruling.json`) and the frozen suite's full hold, turn, gain and edge expectations.
- Hosted module times: acceptance parts 110 to 204 s, v22 parts 131 to 273 s, RL-190 112 s, RL-193 37 s. The
  weights in `scripts/test_timings.json` are the times of the previous run.

## Open questions for the research lead

1. **Freeze-2 authority.** `verify_freeze2` is the one function that decides it, at stage 1 and before the
   reservation (RL-190 section 3.5). On a fixture book it takes PR #868's committed `authority/freeze.json`. On a
   production ledger it takes the real record, each link by sha256 at the binding commit: lm-interim-01's row
   (`run` or `frozen`), its manifest, the manifest's public schema pin, `public/lm-interim-01/PUBLIC.json` against
   the row's `output_sha256`, the report's `coefficients_sha256`, `stage2_error = no`, `twin_agrees = yes`, and the
   report's execution commit in main's history. It does not re-run `authorize-freeze2` and it has no branch for a
   naming record (RL-184 section 2.3), because the twin agreed (RL-221). Is the real record the authority, and is
   that chain the right one?
2. **Span IDs for f2-inst receipts (RL-200a).** Receipts without `span_id` refuse today. The issued-item match is a
   named hook, `_issued_item_span_id`. RL-200a also wants stage 1 to record per span which source gave the ID;
   PR #868's stage-1 schema has no field for it, so the source is carried in memory and not written.
3. **The ctl-01 ledger reader and this look's row.** `controls_book.Authority` (main) requires the `lm-inst-01` row
   of `LOOKS.json` to be identical in every revision after it first appears, and reads stage 1 from an `events`
   row `{kind: stage1, look_id: lm-inst-01, stage1_sha256, n_legs, manifest_sha256}`. PR #868's contract, which
   this executor implements, rewrites the row from `committed` to `stage1_committed` and writes no event. As the
   two stand, ctl-01's preflight refuses once the instrument row changes. Separately, `controls_book._event`
   bounds a stage-1 event's `n_legs` to 12 for both look ids, and the instrument look has 34. Neither file is
   touched here; both are pinned by lm-ctl-01.
4. **`lm-ctl-01.hold-reasons.v1.json` names PR #868's writer** (`description.py` at `321357e43`, sha256
   `11c5b555…`). This executor emits exactly that vocabulary (a builder test checks it), from different bytes. The
   file's sha256 is hard-coded in `controls_manifest.verify_freeze`.
5. **Stage 1 and the cold-pass lists.** RL-190 section 3.1 has the cold-pass record list dropped and not-qualified
   positions. The executor checks the cold record's look, manifest sha256 and `passed`; it does not compare those
   two lists with its own census. PR #868 does not either.
6. **A ledger mismatch under a manifest that pins no inputs** now publishes the count as a sixth public field
   (RL-194b says the look continues and publishes). PR #868 failed such a run after the read. RL-190 section 3.7
   says `PUBLIC.json` stays five fields; I read RL-194b as the later and more specific text. The real manifest
   will pin its inputs, where the count always publishes.
7. **Native rail rows and "no tolerance".** The bundle writer computes `interval_start_s` as the end less the
   elapsed time in binary64, so consecutive recorded intervals can overlap (or leave a gap) by float dust. RL-192
   compares recorded literals as written and allows no tolerance. This executor keeps ledger membership exact and
   integrates overlapping rows as the pinned step-3 `Trace` does, so nothing refuses and an overlap is counted
   twice in the energy, by its width. PR #868 refused the leg after the read. RL-194b lists "a definition of an
   interval the recording contains that needs a tolerance" as a thing that returns to the research lead; this is
   that case, met before any real row was read.

## Unverified

- **No real input has been read, and the path from a native leg bundle to the three files stage 2 scores is not
  built.** The contract's scoring inputs are `power_trace.csv` (the bundle's own file), plus `dc_points.csv` and
  `support.json`, a decoded DC-in series and an interval ledger that someone derives from the bundle. PR #868 left
  that derivation, and the Check-bound inventory behind it, to the lead; so does this PR. Main's ctl-01 reader
  (`controls_reader.py`) derives rails and DC-in natively and may be the base for it.
- **The native ledger layout** (`docs/process/cadence/looks/LOOKS.json`, manifest under the audit evidence path,
  stage 1 under `looks/stage1/`) is exercised by the frozen `native_preflight` cases and, in process, through
  stage 1's gates on the real freeze-2 record (`NativeLayout`). It has not been run through the CLI.
  `Book.require_public_tip` is tested against a local bare remote, never against GitHub.
- **The pinned-input (RL-194) mode** is tested in process on an invented book: census, gates, scoring, the
  verifier's refusals, the stage-2 pin, the Check chain. It has not been run through the CLI to a publication.
  The Check chain uses main's `custody_pins.check_chain_problems`, which accepts the digest anywhere in the item;
  PR #868's later rule (one field labelled as the offload manifest's sha256) is not reproduced.
- **RL-190 section 3.6's literal host rehearsal** (real directory name, real `host-id`, outside a seat) is the
  lead's and is owed once for this executor revision.
