# lm-inst-01 executor on main, 2026-12-01

Draft PR #986, branch `look/2026-12-01-inst01-executor`, base `origin/main` at `c1822cd99`. Builder: Claude
Mythos 5.2. A from-scratch executor for the one description look `lm-inst-01` (instrument floors, 36 positions of
`f2-inst-01..03`), written as a lean alternative to reviving PR #868. `lm-stab-01`, `lm-stab-02` and `lm-hp-01`
are not built. No custody, energy, power, meter, transcript, sealed or restricted file was opened; every
observation in every test is invented.

**Status after fix round 1 (2026-12-01): partial.** The gate (a fresh executing Sol review, RL-230 section 5.2)
returned CHANGES_REQUIRED on head `1c67a014e` with seven HIGH and five MED findings. Round 1 fixes H1 to H5, H7's
code side, M1 to M5 and L1. H6 is stopped by instruction: no one ledger history satisfies both RL-193 and main's
lm-ctl-01 reader, and the exact conflict is below. The frozen suite now runs every instrument case, 13,870 of
them; none is masked. Hosted results for the head that carries this file are in PR #986's checks and body. The
executor has read no real input. Three things decide whether it can: the research lead's answers below, the
lead's final manifest, span index and input record, and the shape of the operational records (section "What the
real run still needs").

## Fix round 1: what changed

| Finding | State | Where |
|---|---|---|
| H1 span ID (RL-230 section 1.3) | Fixed | `description_spans.py`; `description._span_identity`; `SpanIndex` tests |
| H2 freeze 2 (section 2.2, RL-220 B.2) | Fixed | `description_freeze2.py`; `description.freeze2_authority`; `Freeze2Reader` tests |
| H3 pins mandatory | Fixed, at the gates | `Snapshot.require_registered_bindings`; `RegisteredRoute` tests |
| H4 roles before any open | Fixed | `description_spans.ROLE_PATHS`; `Snapshot.operational`; `Roles` tests |
| H5 six masked host cases | Fixed | `scripts/cadence_look_run.py`; `frozen_suite.RETIRED` is empty |
| H6 ctl ledger | **Stopped: conflict** | `ControlsLedger` tests run main's reader and pin the two refusals |
| H7 manifest slots | Code side fixed | `look_manifest.v2.schema.json`; `manifest_dispatch._validate_description` |
| M1 row-7 sample, cold lists | Fixed | `description._member`, `_verify_cold_pass`; `ColdPassAndSample` tests |
| M2 fixture bytes | Fixed | `tests/fixtures/description_gpu_rows.py` is `e49dc65a…` again |
| M3 one-way row history | Fixed, with one limit | `description._binding_commit`; `LedgerHistory` tests |
| M4 labelled Check field | Fixed | `description_spans.LABELLED`; `LabelledCheck` tests |
| M5 nested interval, rail-sum overlap | Bug fixed; overlap refuses pending a ruling | `description_prints.RailSupport`; `RailGeometry` tests |
| L1 jsonschema in CI | Fixed | `ci.yml`, `ci-reusable.yml` |

- **Span ID (H1).** The span ID of an `f2-inst` span is the attempt ID in the lead's typed span index. The
  manifest pins the index by sha256 (`inputs.span_index`). Stage 1 finds the one index row whose attempt ID the
  receipt's directory carries (the ID, or the ID, a hyphen and one `YYYYMMDDTHHMMSSZ` stamp) and applies the
  seven rows of RL-230 section 1.3. A refusal names the span and the failed row. A roster leg with no index row
  refuses, an index row with no receipt refuses, and no leg is in two rows. `issued_item` is recorded per span
  in the stage-1 evidence record. Nothing reads a receipt's `span_id` to place a scoring file any more.
- **Freeze 2 (H2).** One function, `description.freeze2_authority`. It exports the `joulewise` tree of commit
  `cf0b478686151af37ec8d0481e9f6ae151e034cb` (PR #987) from the book's object store, checks that the exported
  `manifest.py` is sha256 `9c440a6e…966be`, and calls its `freeze2_authority(repo,
  expected_coefficients_sha256=…)` in an isolated interpreter (`-I`). The expected digest is the manifest's
  `freeze2.coefficients_sha256`. The five returned values go into the stage-1 evidence record. Stage 2 calls the
  function at its gates and again as the last act before the reservation, requires the last three values
  unchanged, and requires stage 1's `main_commit` to be in its own main's history. No executor code reads
  `authority/freeze.json`. Tests replace the function, not the path.
- **Evidence record.** The stage-1 schema is closed and lm-ctl-01 pins it, so the five freeze-2 values and the
  span sources are not in the census. On the look's own ledger layout stage 1 writes a second file,
  `docs/process/cadence/looks/stage1/lm-inst-01.evidence.json` (schema
  `lm-inst-01.stage1-evidence.schema.json`), and the `stage1_committed` row binds it by
  `stage1_evidence_sha256`. **This representation is mine and needs the research lead's yes** (question 2).
- **Pins (H3).** On the look's own ledger layout `verify_gates` first requires `inputs.pins`,
  `inputs.span_index`, `inputs.record`, `inputs.row7_sample`, `freeze2.coefficients_sha256` and the public count
  `n_interval_ledger_mismatch`. Without them stage 1 writes nothing and stage 2 reserves nothing. It is a gate
  and not a condition of constructing the snapshot because six frozen cases (`test_v2_native_inst_*`) build a
  snapshot and a census on that layout from a manifest with no `inputs` (question 4).
- **Roles (H4).** Each operational role has one closed path form (`description_spans.ROLE_PATHS`). A position's
  whole reference set is judged from its strings before the first file is opened. No scoring file's name fits a
  role, so a pinned stream cannot be opened as a receipt, leg record, desk record, drop declaration or witness.
- **Row-7 sample and cold pass (M1).** Desk records (`hand_table`, `q1`, `desk_final`) are required for the spans
  in the manifest's `inputs.row7_sample` and refused on any other span. The cold record's `dropped` and
  `not_qualified` lists must equal the census's. On the look's own layout the record must also name its ruling
  (`RL-<n>`) and bind the manifest and the input record by sha256.
- **Row history (M3).** The row's first-parent history runs one way: `committed` rows, then at most the final row
  without `stage1_commit` (no earlier than the artifact's commit), then the final row unchanged to the tip. A
  lost pointer, a regression and a later change each refuse. "Exactly one gain" is not enforced: the frozen
  RL-193 control `binding_graph` introduces the row already complete (question 5).
- **Labelled Check field (M4).** A span's pins bind only through the Check item's labelled field: the word
  `manifest`, optionally `sha256`, then the digest in full or abbreviated. Exactly one such field per item.
  `custody_pins.py` is unchanged.
- **Rail geometry (M5).** `RailSupport.gaps` now starts from the first row whose reach passes the query's start,
  so an earlier, longer row that encloses the query covers it. On the rail sum, recorded triples that share more
  than 1 µs stop the look before any value of that interval is read (question 6). The GPU rail keeps the pinned
  step-3 loader's row-by-row integration.

## What the real run still needs

1. **Final manifest fields (the lead's and the research lead's).** `status: committed`; the eight `code_pins`
   with the sha256 of each file at the registration commit; `inputs.pins`, `inputs.span_index` and
   `inputs.record`, each `{path, sha256}`; `inputs.row7_sample`, a list of attempt IDs;
   `freeze2.coefficients_sha256` = `58977b062124d9ba2922e88e1bc44e515514891f4ce5d0ee5a726703fae3075e`
   (RUN_STATE 612); `outputs.counts` = `["n_legs", "n_interval_ledger_mismatch"]`; `rulings`, `when` (line 40
   is stale after RL-197), `stage1` and `stage2` brought up to RL-190 to RL-230. A `PENDING:CODE` pin refuses.
2. **The span index** (the lead writes it; 18 rows): `docs/process/cadence/looks/lm-inst-01.span-index.schema.json`
   is its schema. Each row: `attempt_id`, `kit_id`, `kit_sha256` (64 hex), `frozen_pin` (40 hex), `leg_ids` in
   order, `issue_item` and `check_item` as `{number, issued_epoch_s}`, and `offload_manifest_digest` exactly as
   the Check prints it.
3. **The ledger row.** At stage 1: `status: committed`, `manifest_path`, `sha256`, `registration_commit`,
   `execution_host` (`hw1:`), `public_root`, `custody_root`, `input_hashes`. At stage 2 it gains `status:
   stage1_committed`, `stage1_path`, `stage1_sha256`, `stage1_commit` and `stage1_evidence_sha256`.
4. **The cold record** `authority/cold.json`: `look_id`, `manifest_sha256`, `passed: true`, `ruling: "RL-<n>"`,
   `bindings: {manifest_sha256, input_record_sha256, …}`, `dropped: {key: reason}`, `not_qualified: {key: reason}`.
5. **Operational records in the shape this executor parses.** The frozen suite fixes that shape, and it is not
   the Pin A runner's. See question 1. This is the largest open item.

## H6: the conflict, exactly

`ControlsLedger` runs main's `controls_book.Authority` and `controls_manifest._instrument_members`, unchanged,
and records the source line of the reader's first refusal.

1. **The row.** RL-193 section 5 item 7 and the frozen suite have stage 1 run on a `committed` row and stage 2 on
   a `stage1_committed` row that names the artifact's commit. Both are the same row of the same file on main.
   `controls_book.py:210-211` (`_require(instrument == instrument_row)`) refuses any change to that row after
   its first appearance. Test: `test_conflict_1_ctl_refuses_the_row_transition_this_executor_requires`.
2. **The count.** `controls_book.py:179-180` bounds `n_legs` of every `stage1` event at 12, the instrument's
   included. RL-193 section 6 records 34 of 36 admitted. Test:
   `test_conflict_2_ctl_refuses_an_instrument_event_of_more_than_twelve_legs`.
3. **What does work.** A row introduced once in its final form, with a `stage1` event of at most 12 legs, passes
   the reader's row and event checks, and `_instrument_members` reads this executor's stage-1 artifact. Test:
   `test_an_unchanged_row_and_its_stage1_event_are_what_ctl_consumes`. Stage 2 here accepts such a row (it is the
   frozen RL-193 control's form), and verifies a `stage1` event against the row and the census when the ledger
   carries one. Stage 1 cannot have run on main without the earlier `committed` row, so this is not a way out.

Either ctl's reader admits exactly the RL-193 transition and an instrument count up to 36 (two lines, ctl's
lane), or this look binds stage 1 by event on a row that never changes (this lane, an amendment to RL-193
section 5 item 7 and new acceptance cases). The count bound has to move in ctl either way.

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
- **PR #868's `lm-inst-01` schemas** (`stage1`, `output`, `restricted`), byte for byte. Its v2 manifest schema
  with the optional RL-194 `inputs` envelope was carried in round 0 (sha256 `671bfcb6…`) and gains optional
  members in round 1 by the gate's H7 (sha256 `53e027d1…`): `inputs.span_index`, `inputs.record`,
  `inputs.row7_sample`, the description variant's `freeze2.coefficients_sha256`, and the public count pair.
- **lm-interim-01's step-3 loader** `joulewise/cadence_looks/step3_energy_ratios.py`, sha256 `84a1a553…`, the blob
  at `eb449af64` and at the execution checkout `471142a7b`. Main keeps the interim look's code in history, not in
  its tree, and RL-181 section 2.4 reads the GPU rail through this loader, so the file is on disk here and the
  executor execs only `load_gpu_trace` from it.

Round 1 adds `description_spans.py` (186 lines), `description_freeze2.py` (103), `scripts/cadence_look_run.py`
(24), two schemas (`lm-inst-01.span-index`, `lm-inst-01.stage1-evidence`) and
`tests/contracts/description_looks/test_inst01_registered.py` (47 tests); `description.py` is now about 1,200
lines. `manifest_dispatch.py` gains ten lines in `_validate_description` (the RL-194b count and the new slots).

Reused from main without change: `transfer_release.py` (stream confinement, failure type names), `custody_pins.py` (pin list, Check chain),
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

## The frozen suite: what runs

The suite is carried byte for byte and never edited. Each `test_inst01_*.py` defines subclasses of the frozen test
classes that hide the stability cases. A builder test pins the counts and that no instrument case is hidden.

| Frozen module | Cases | Instrument cases run | Stability cases hidden |
|---|---|---|---|
| `test_desc_looks_acceptance` | 3,397 | 2,322 | 1,075 |
| `test_desc_looks_v22` | 13,303 | 11,323 | 1,980 |
| `test_desc_looks_rl190` | 187 | 179 | 8 |
| `test_desc_looks_rl192b` | 31 | 9 | 22 |
| `test_desc_looks_rl193` | 37 | 37 | 0 |
| Total | 16,955 | 13,870 | 3,085 |

- **The six host cases run** (gate H5): RL-190 `host_cli_{lower, mixed, missing, malformed, two}` and RL-193
  `hardware_identical_lines_one_value`, through `scripts/cadence_look_run.py host-id`, which this branch adds. It
  serves `host-id` only, from the one implementation the stages use.
- **The suite's own fixture adapter is its own bytes again** (gate M2). It imports the suite as
  `tests.test_desc_looks_acceptance`, where PR #868 kept it. A file of that name under `tests/` would be collected
  whole by discovery, so a child of a suite case finds the frozen module under that name through a sitecustomize
  written outside the checkout (`frozen_suite.alias_suite_for_children`).
- **One function is replaced under the suite, and no code path** (RL-230 section 2.2 item 5). The suite's books
  hold no interim look and no reader commit. They hold PR #868's `authority/freeze.json`. `frozen_suite`
  answers the one freeze-2 function from that record, in the test process and, appended to the suite's device
  adapter (`HARDWARE`), in every child the suite starts. The frozen files are unchanged; their runtime adapter
  text gains this function. The suite's freeze cases therefore prove that a freeze-2 refusal stops each stage
  at the right place. They prove nothing about a `freeze.json` route, because none exists (question 3).

## Results

HOSTED is head `7b0d950ad` (the round-1 code; ubuntu-latest, Python 3.13), where the reservation directory has
its real name. The head that carries this file changes one test line and this report; its run IDs are in PR
#986's body. LOCAL is this seat, Python 3.13, on the final code unless marked.

Hosted on `7b0d950ad`:

- **`ci` run 46684511107:** 19 of 20 jobs green. `test (3.13, 2)` failed on one case of this build's own tests,
  `test_inst01_registered.RegisteredRoute.test_the_cli_publishes_the_public_record_with_the_mismatch_count`: a
  wrong path in the test's last assertion (it listed `RESTRICTED/RESTRICTED`). Stage 1, the binding, stage 2 and
  the published record with `n_interval_ledger_mismatch: 0` had already passed in that test. The head that
  carries this file fixes the line.
- **`ci-selftest` run 46684511980:** 17 of 20 jobs green. Shard 2 failed on the same test line. Shard 3 failed in
  main's `tests.test_run_campaign_p2_rc` (six cases, "member ran past the 2 s cap"), which this PR does not
  touch and which passed in the `ci` run of the same head. Shard 5 was cancelled at its 60-minute limit after
  main's `test_look_path_followups` had passed in 3,301 s.
- **`ctl01-look-path` run 46684511763:** all 11 jobs green.
- **Every frozen lm-inst-01 module passed in the logs read** (shards 2, 3 and 5 of the selftest run, shard 2 of
  the `ci` run): `acceptance_p1` 582, `acceptance_p2` 589, `acceptance_p4` 582, `v22_p1` 1,909, `v22_p4` 1,877,
  `v22_p5` 1,879, `v22_p6` 1,874, `rl193` 37, and `test_inst01_builder` 44. The other frozen modules ran in
  shards whose jobs are green.

| Module | Cases | LOCAL |
|---|---|---|
| `test_inst01_acceptance_p1..p4` | 2,322 | 2,285 pass. The other 37 need the reservation directory, which this seat may not create (the gate seat saw the same 37). The six `test_v2_native_inst_*` cases and `exact_rail_rows` were re-run on the final code and pass |
| `test_inst01_v22_p1..p6` | 11,323 | 11,323 pass (before the last two edits to `description.py`, which touch the row history and the gates) |
| `test_inst01_rl190` | 179 | 179 pass |
| `test_inst01_rl192b` | 9 | 9 pass |
| `test_inst01_rl193` | 37 | 37 pass |
| `test_inst01_builder` | 44 | 44 pass |
| `test_inst01_registered` | 47 | 46 pass. `test_the_cli_publishes_the_public_record_with_the_mismatch_count` needs the reservation directory; with a stand-in directory name (a shim kept outside the repository) it passes |

- **The real audited reader bytes ran through the launcher once, in this seat**, against two invented mains with
  no interim look. The export matched the pinned sha256, the isolated import worked, the reader fetched the
  invented origin, and its own refusals came back ("the public look ledger must contain exactly one interim
  row"; "expected a v1 public look ledger with a looks list of objects"). No real ledger was read.
- **The rail-sum refusal conflicts with no frozen case.** All 11,323 v2.2 cases and the acceptance cases that
  can run here pass with it.
- **Main's `test_look_path_followups`** (lm-ctl-01) took 2,342 to 3,307 s on hosted runs of this PR in round 0
  and cancelled one shard at the 60-minute limit each time, as it did on main on 2026-11-26. Not changed here.

## Open questions for the research lead

1. **The operational records are not in the shape this executor parses, and no tool makes them.** The frozen
   suite fixes the shape: a receipt `{closed, kit_id, kit_sha256, runner_pin, legs, attempt, fresh_soak,
   power_mode}` and a per-leg record `{leg_id, leg_status, g0_outcome, quiet_spans_ns, loaded_flag,
   decode_tokens, decode_cap_reached, prefill_tokens, wall_s, leg_budget_s, over_time_budget}`. The Pin A runner
   (`scripts/cadence_legs_runner.py` at `2d347f721`, lines 317-323 and 433-437) writes a receipt `{schema, kit:
   {campaign_id, sha256, frozen_commit}, roster, started, batch_windows, steps, legs: [rows], feeds, …}` and a
   leg record `{schema, spec, attempts: […], result: {…}}`. RL-230 section 1.3 row 7 has stage 1 parse the
   receipt bytes that the offload manifest lists. Under RL-194 pins this executor does require those bytes, and
   it would refuse every one of them at "receipt does not close its issued roster", before any read. RL-193
   section 5 item 6 says the lead's tool produces typed projections and names its row contract; RL-230 section
   1.2 notes no such tool exists. **Ruling needed:** does stage 1 parse the Pin A bytes (then this executor needs
   a Pin A front end, and the mapping of `power_mode`, `loaded_flag`, `closed`, `fresh_soak`, the wall and the
   budget from Pin A fields is yours to name), or the lead's projections (then RL-194 conditions 1 to 3 and row
   7 need a reading for a file that is not in any offload manifest)? I recommend the first: the bytes hashed are
   the bytes parsed. For row 6 this build reads `started_epoch_s` and `batch_windows` from the receipt record.
2. **Where stage 1's freeze-2 values and span sources live.** RL-230 section 2.2 item 4 says stage 1's committed
   output carries the five values, and section 1.3 that stage 1 writes `issued_item`. The stage-1 schema is
   closed and pinned by lm-ctl-01. I put both in a second committed file bound by the ledger row. Is that the
   representation, or do they go in the census (which reopens ctl's pin, section 6.2 item 4)?
3. **The suite's freeze-file cases.** `GATES freeze_no`, `freeze_unevaluable`, `named_freeze` and the RL-190
   freeze-timing cases gate on `authority/freeze.json`, which RL-230 section 2.1 says binds nothing. They stand
   and pass, with the one function replaced by a reader of that fixture record. Retire them by name, or confirm
   that standing in for the function is the reading of section 2.2 item 5 you meant.
4. **`test_v2_native_inst_{missing,symlink,drift}_{stage1,stage2}`** build a snapshot, a census and a stage-2
   binding on the look's own ledger layout from a manifest with no `inputs`, no span index and no evidence
   record. They stand, so the pins are required at the gates and not at construction (RL-194 condition 1;
   gate H3). If you retire them by name the requirement moves to construction.
5. **RL-193's `binding_graph` control** introduces the `stage1_committed` row with no earlier `committed` row on
   the first-parent line, and RL-190's `ancestry_uncommitted` commits the row without its pointer in the
   artifact's own commit. Both stand. So the history rule is "at most one gain, never a loss, and not before the
   artifact", not "exactly one gain" (gate M3; RL-193 section 5 item 7).
6. **Rail-sum overlap (gate M5).** Proposal: on the rail sum, an interval is one triple of rows with identical
   start and end (RL-185 section 4). Two triples that share time are admitted only within the writer's binary64
   dust, bounded at 1 µs, and are then integrated as written. Beyond that the summed waveform is undefined and
   the leg's rail-sum prints should be null with a reason, not a refusal. Today the look stops instead (exit 1
   after the first read, look spent), because a new reason word would change `lm-ctl-01.hold-reasons.v1.json`
   and the restricted schema that ctl pins. Please rule the geometry, the bound and the reason word before the
   read. I cannot see whether a real trace has such rows.
7. **H6**, as set out above.
8. **Check items' label.** The binding reads `manifest sha256 <digest>` (the form of RUN_STATE lines 7257 and
   8006). If any of the 18 Check items labels its offload-manifest digest otherwise, stage 1 refuses that span
   before any read, and the grammar needs that label added.
9. **`lm-ctl-01.hold-reasons.v1.json` names PR #868's writer** (`description.py` at `321357e43`). This executor
   emits exactly that vocabulary from different bytes; the file's sha256 is hard-coded in ctl. Unchanged from
   round 0.

## Unverified

- **No real input has been read.** Not a receipt, a leg record, a custody listing, a directory name or a Check
  item beyond the label of two public RUN_STATE lines.
- **The audited reader on the real main.** Its bytes ran through the launcher on invented mains only. A passing
  read with a real interim record is the rehearsal's (RL-230 section 6.3 item 2). The reader commit must be in
  the executing repository's object store (`git fetch origin cf0b478686151af37ec8d0481e9f6ae151e034cb`).
- **Whether `support.json` and `dc_points.csv` are lines of the spans' offload manifests.** The pin list is the
  offload manifest line for line, and the verifier requires the copy to hold exactly those files. If the two are
  derived after the Check, no pin can chain to a Check (RL-194 condition 2) and stage 2 cannot open them. The
  closed inventory owed for each scored leg is: the three files' paths under `<span directory>/legs/<leg>/`,
  their sha256 and size, and for a derived file the tool commit and the Check-pinned digests of the raw files it
  was made from. The lead's restore step produces it (RL-190 section 3.6); how a derived file meets condition 2
  is the research lead's.
- **The full stage 2 on the look's own layout** (`test_the_cli_publishes_the_public_record_with_the_mismatch_count`)
  has run under its real directory name only on hosted CI. No seat can create the reservation directory.
- **RL-190 section 3.6's literal host rehearsal** is the lead's and is owed once for this executor revision.
- An inadvertent local run of `tests.test_shard_tests` imported the whole test tree. Several of main's test
  modules `stat` paths under `night-archive` and `night-custody` in their skip guards; the seat denied every one
  (EPERM). Nothing was opened or read.
