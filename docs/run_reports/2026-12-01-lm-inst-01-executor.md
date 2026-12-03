# lm-inst-01 executor on main, 2026-12-01

Draft PR #986, branch `look/2026-12-01-inst01-executor`, cut from `origin/main` at `c1822cd99`, with main at
`d96edf7b9` merged in on 2026-12-03. Builder: Claude Mythos 5.2. A from-scratch executor for the one description look `lm-inst-01` (instrument floors, 36 positions of
`f2-inst-01..03`), written as a lean alternative to reviving PR #868. `lm-stab-01`, `lm-stab-02` and `lm-hp-01`
are not built. No custody, energy, power, meter, transcript, sealed or restricted file was opened; every
observation in every test is invented.

**Status after fix round 3 (2026-12-03): stage 1 is ready for its gate again; stage 2 is still not built, by
order.** A fresh executing Sol 6.2 gate reviewed round 2 at `587a05f86` and returned CHANGES_REQUIRED with four
findings, all on stage 1's census. Round 3 fixes the four and changes nothing else: a span pin A closed between
legs now completes stage 1 with its authorized drop; a span that closed with no member owes its fresh soak like
any other; the stage-1 evidence has a row for every span of the index; and a leg that did not complete realises
a decode of 0. Two shapes are before the research lead (ruling-4) and are unchanged here: a receipt row with no
leg record, and desk-record coverage. **Stage 2 is unchanged and cannot score a real leg:** the value files it
opens exist in no custody (RL-233 section 2), and the ruling on the table
`docs/run_reports/2026-12-03-lm-inst-01-stage2-native-intake-table.md` comes before any intake code. H6 is ctl's
(RL-233 section 6), and `controls_book.py` is untouched. The frozen suite is byte for byte and all 13,870
instrument cases stand. The executor has read no real input. Hosted results for the head that carries this file
are in PR #986's checks and body.

## Fix round 3 (the gate's review of round 2): what changed

The code is commit `731787fb2`; this file's round-3 text came in the commit after it. The gate passed the frozen
suite, the reader pin, the rail sum, the index binding and the refusals of RL-233 section 1.4, and its three
mutants were killed.
Its four findings are below. Each regression test is built from the gate's own probe, runs through the real
`Snapshot` (the pins, the seven-row match, the lead's typed drop item) and fails on `587a05f86`. The tests are in
`test_inst01_registered.ClosesBeforeALeg`.

| Finding | Fix in `description.py` | Test |
|---|---|---|
| 1, HIGH. A span that closed between legs refused: one leg ran, the next has no receipt row and a lead-authorized drop | `census` binds a pin-A span to the legs its receipt has a row for. The roster's members and the span's bundle are reconciled against those. `_account_unrun` requires each other issued position of the span to be an authorized drop. The receipt's roster stays whole: it gives each leg its `span_leg_index` and the evidence its `legs` | `test_a_span_that_closed_between_legs_completes_stage_1`; `test_an_issued_position_with_no_receipt_row_is_terminal_only_as_an_authorized_drop` |
| 2, MED. A span that closed with no member passed with no soak | `_typed_receipt` refuses a pin-A receipt that has no fresh soak. The member path and the drop-witness path both take their receipt there. The refusal reads `<span>: pin-A record member steps soak, soak_reference: no fresh soak for the issued span (RL-233 section 1.3)` | `test_a_span_that_closed_with_no_member_owes_its_fresh_soak`: the probe's failed plan, a null reference, a failed soak. `PinAFrontEnd.test_section_1_4_refusals…` now requires the span and the member on the member path too |
| 3, MED. An accepted span with no member had no row in the stage-1 evidence | `_span_provenance` builds a span's evidence row from a member's receipt and from a receipt drop witness alike. `census` adds the row of each span that closed with no member and requires the evidence's spans to be the index's rows | `test_the_stage1_evidence_has_a_row_for_a_span_that_closed_with_no_member` |
| 4, LOW. A leg stopped after a turn kept its token count as its realised decode | `_member` gives `realised_decode_tokens` 0 unless `leg_status` is `complete`. The copied count stays in the typed leg record, where the seven predicates read it | `test_a_leg_stopped_after_a_turn_realises_a_decode_of_zero` |

- **Not changed, by order.** A receipt row with no leg record (a stop inside a leg) still establishes no drop:
  the leg has a row, so it is not unrun, and its drop refuses as in round 2
  (`test_a_receipt_row_with_no_leg_record_establishes_no_drop`). Desk-record coverage is as round 1 built it.
  Both are with the research lead. No stage-2 code was written.
- **What finding 2 means for a real span.** A span that closed before its soak, or whose soak failed, now stops
  stage 1 by name even when the lead has dropped every position of it. That is the finding as ordered. I have
  read no real receipt, so I do not know whether any of the 18 is such a span. If one is, stage 1 refuses on it
  until a ruling says how that span is read.
- **Finding 4 holds on both routes,** the typed fixtures' too. It changes no published value: only a qualified
  leg is scored, and a qualified leg is complete.
- **The row-7 sample** still may not name a span with no member
  (`test_the_row7_sample_may_not_name_a_span_with_no_member`).
- **Round 2's report was wrong on one point,** as the gate found. It said a leg with no receipt row worked
  through the drop-witness route. The witness passed and the census then refused the span.
- **The gate's own probe file,** unchanged, against this code: 12 of 12 pass (9 of 12 on `587a05f86`; it has no
  probe for finding 3), and its three mutants are killed.
- **Main is merged in** (commit `54a2b94a6`, main at `d96edf7b9`). Main took PR #985 while round 3 was being
  pushed, the branch then conflicted with it in `scripts/test_timings.json`, and no hosted run starts for a head
  that conflicts. It is an ordinary merge, no force. The conflict was two places where both sides had added
  lines; the result is main's file plus this PR's sixteen additions, checked key by key against both parents.
  Main's `custody_pins.py` gained one function (`checked_span_problems`) and no other change. This executor
  pins that file by hash in its inventory, so the hash is refreshed in the commit after the merge; no line of
  `custody_pins.py` is edited here. The local runs below were repeated on the merged tree.

## Fix round 2 (RL-233): what changed

The code is commit `cd9ebb0f3`. This file and the stage-2 table are in the commit after it.

| RL-233 | State | Where | Test in `test_inst01_registered` |
|---|---|---|---|
| Section 1: stage 1 parses pin A's records | Built | `description_pin_a.py` (new); `description._typed_receipt`, `_member` | `PinAFrontEnd`, 14 tests: the table row by row, each refusal, the census |
| Section 1.6: one index | Built | `description_spans.SpanIndex` reads the `span_index` member of the record `inputs.record` pins. `inputs.span_index` and its schema are removed | `SpanIndex`, 7 tests |
| RL-232 rows 6 and 7 | Built | `description_spans.match_span` | `SpanIndex.test_the_match_row_by_row` |
| Section 3.1: window pattern | Built | `lm-inst-01.stage1-evidence.schema.json` | `RegisteredRoute.test_stage1_gates_pass_and_the_evidence_record_carries_the_five_values` |
| Section 4.2: reader pin | Moved | `description_freeze2.READER_COMMIT`, `READER_SHA256` | `Freeze2Reader.test_the_pinned_reader_is_the_audited_successor` |
| Section 5: rail sum | Built | `description_prints.Signals._index_rails`; the dust refusal and its constant are gone | `RailGeometry.test_rl233_5_the_rail_sum_integrates_as_the_gpu_rail_does` |
| Section 2: stage 2 | **No code, by order.** The table is written | `docs/run_reports/2026-12-03-lm-inst-01-stage2-native-intake-table.md` | none |
| Section 6: H6 | Not touched, by order | ctl's lane | `ControlsLedger` still pins the two refusals |

- **The front end (section 1.3).** `description_pin_a.py` opens no file. It is handed a record already decoded
  from bytes that passed the span's Check-time pin, and returns the typed record the census reads. The typed shape
  is unchanged: it is the frozen fixtures'. The table is the module's docstring, member by member. `attempt` is
  the `-a<N>` of the index row's attempt ID. `closed` is "the receipt carries `ended`". `fresh_soak` is one `soak`
  step with rc 0 before the first leg step, and `soak_reference` set. `power_mode` is `Automatic` only when
  `result.ac_powermode.value` is the integer 0. `loaded_flag` is the attempt's `contaminated`. `leg_budget_s` is
  `spec.budget_s`, which must equal the receipt row's, and `over_time_budget` is `wall_s > budget_s`.
- **Refusals (sections 1.2 and 1.4).** Under a manifest with `inputs`, a receipt or leg record without pin A's
  schema refuses. So do: `mock` not false; other than one attempt row, on either side; `redone` not false;
  `contaminated` differing between the leg record and the receipt row; a null or mistyped member on a `complete`
  leg; a mistyped member on any leg; and a leg the table qualifies whose receipt `summary.admitted` is not true.
  Each refusal names the span and the member and carries no value. Each is before any read, so stage 1 writes
  nothing.
- **A leg that is not complete (section 1.5).** Its nulls are failed checks: a realised decode of 0, no quiet
  span, no release, no cap. The census gives it its disposition as before.
- **The index (section 1.6, RL-232).** There is one index: the `span_index` member of the record that
  `inputs.record` pins, with PR #988's eleven row members. The canonical sha256 of its rows goes into the stage-1
  evidence record. Row 6 passes only when the receipt's `batch_windows` is the one window that the row's
  `batch_window_check_printed` prints, and the start lies between the issue and the Check. Row 7 needs both digest
  links and a pin-list line count equal to `offload_manifest_files_printed`.
- **A manifest without `inputs`** still reads the typed shape directly, as the frozen fixtures need. A pin-A
  receipt under such a manifest refuses, because its attempt number comes from the index.
- **Rail sum (section 5).** Each triple integrates by its positive overlap with the print's interval, with no
  tolerance and no refusal, as the pinned `Trace` integrates the GPU rows. The test sets CPU and ANE to zero and
  requires the rail sum to equal `Trace` on the GPU rows exactly, with dust overlap and with gross overlap.
- **Manifest schema.** `look_manifest.v2.schema.json` loses the `inputs.span_index` slot (sha256 now
  `bd82111c…`). No committed manifest pins the schema (RL-233 section 3.2). A manifest that names the slot now
  refuses at the dispatcher. The three schemas lm-ctl-01 pins are byte for byte.

Three choices in round 2 are mine and are not in the ruling's words:

1. **The executor does not hard-code 18 rows or the index's hash.** It checks each row's shape, that no attempt,
   Check item or (kit, leg) repeats, and the seven-row match. The count and the hash come with the record the
   manifest pins; PR #988's module holds its own checks of them.
2. **A span that ran only part of its roster.** The receipt's leg rows must be a prefix of its roster, same IDs
   and order (RL-200a section 1). A roster position whose leg has no receipt row cannot be a member: it refuses
   if the roster points a leg record at it. The typed receipt carries the unrun legs for the drop-witness route.
   (As round 2 left it, the census then refused such a span at reconciliation. Round 3 fixes that.)
3. **The attempt number** is read from the attempt ID's `-a<N>` suffix, because the pin-A receipt has no attempt
   member.

## Fix round 1: what changed

As written in round 1. Where round 2 changed an item, the item says so.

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
| M5 nested interval, rail-sum overlap | Bug fixed; the overlap refusal was removed in round 2 | `description_prints.RailSupport`; `RailGeometry` tests |
| L1 jsonschema in CI | Fixed | `ci.yml`, `ci-reusable.yml` |

- **Span ID (H1).** The span ID of an `f2-inst` span is the attempt ID in the lead's typed span index. The
  manifest pins the index by sha256 (`inputs.span_index`). Stage 1 finds the one index row whose attempt ID the
  receipt's directory carries (the ID, or the ID, a hyphen and one `YYYYMMDDTHHMMSSZ` stamp) and applies the
  seven rows of RL-230 section 1.3. (Round 2: the index is the `span_index` member of the record `inputs.record`
  pins, and `inputs.span_index` is gone.) A refusal names the span and the failed row. A roster leg with no index row
  refuses, an index row with no receipt refuses, and no leg is in two rows. `issued_item` is recorded per span
  in the stage-1 evidence record. Nothing reads a receipt's `span_id` to place a scoring file any more.
- **Freeze 2 (H2).** One function, `description.freeze2_authority`. It exports the `joulewise` tree of commit
  `cf0b478686151af37ec8d0481e9f6ae151e034cb` (PR #987) from the book's object store, checks that the exported
  `manifest.py` is sha256 `9c440a6e…966be`, and calls its `freeze2_authority(repo,
  expected_coefficients_sha256=…)` in an isolated interpreter (`-I`). The expected digest is the manifest's
  `freeze2.coefficients_sha256`. The five returned values go into the stage-1 evidence record. Stage 2 calls the
  function at its gates and again as the last act before the reservation, requires the last three values
  unchanged, and requires stage 1's `main_commit` to be in its own main's history. No executor code reads
  `authority/freeze.json`. Tests replace the function, not the path. (Round 2: the pin is
  `308000f1e8376b90163001c2dbd0549eb48688fd`, blob sha256 `3ab9b139…620512c`, by RL-233 section 4.2.)
- **Evidence record.** The stage-1 schema is closed and lm-ctl-01 pins it, so the five freeze-2 values and the
  span sources are not in the census. On the look's own ledger layout stage 1 writes a second file,
  `docs/process/cadence/looks/stage1/lm-inst-01.evidence.json` (schema
  `lm-inst-01.stage1-evidence.schema.json`), and the `stage1_committed` row binds it by
  `stage1_evidence_sha256`. RL-233 section 3.1 accepts this representation.
- **Pins (H3).** On the look's own ledger layout `verify_gates` first requires `inputs.pins`,
  `inputs.record`, `inputs.row7_sample`, `freeze2.coefficients_sha256` and the public count
  `n_interval_ledger_mismatch`. Without them stage 1 writes nothing and stage 2 reserves nothing. It is a gate
  and not a condition of constructing the snapshot because six frozen cases (`test_v2_native_inst_*`) build a
  snapshot and a census on that layout from a manifest with no `inputs` (RL-233 section 3.4: they stand).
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
  RL-193 control `binding_graph` introduces the row already complete (RL-233 section 3.5 confirms the rule).
- **Labelled Check field (M4).** A span's pins bind only through the Check item's labelled field: the word
  `manifest`, optionally `sha256`, then the digest in full or abbreviated. Exactly one such field per item.
  `custody_pins.py` is unchanged.
- **Rail geometry (M5).** `RailSupport.gaps` now starts from the first row whose reach passes the query's start,
  so an earlier, longer row that encloses the query covers it. On the rail sum, recorded triples that share more
  than 1 µs stop the look before any value of that interval is read. (Round 2: that refusal is removed. The
  rail sum integrates as the GPU rail does, RL-233 section 5.) The GPU rail keeps the pinned step-3 loader's
  row-by-row integration.

## What the real run still needs

1. **Stage 2's native intake.** Not built. RL-233 section 2 orders the table first, then one ruling, then the
   intake with its tests and a gate. Until then stage 2 refuses every real leg at its gates, before the
   reservation: nothing writes `support.json` or `dc_points.csv` (RL-233 section 2.1), so no pin list can hold
   them. This is the largest open item.
2. **Final manifest fields (the lead's and the research lead's).** `status: committed`; the eight `code_pins`
   with the sha256 of each file at the registration commit; `inputs.pins` and `inputs.record`, each `{path,
   sha256}`; `inputs.row7_sample`, a list of attempt IDs; `freeze2.coefficients_sha256` =
   `58977b062124d9ba2922e88e1bc44e515514891f4ce5d0ee5a726703fae3075e` (RUN_STATE 612); `outputs.counts` =
   `["n_legs", "n_interval_ledger_mismatch"]`; `rulings`, `when`, `stage1` and `stage2` brought up to RL-190 to
   RL-233. A `PENDING:CODE` pin refuses. There is no `inputs.span_index`.
3. **The input record with its `span_index` member** (PR #988). Each row: `attempt_id`, `kit_id`, `kit_sha256`,
   `kit_sha256_printed`, `frozen_pin`, `legs`, `issue_item` and `check_item` as `{number, issued_epoch_s}`,
   `offload_manifest_sha256_printed`, `offload_manifest_files_printed` and `batch_window_check_printed`.
4. **The ledger row.** At stage 1: `status: committed`, `manifest_path`, `sha256`, `registration_commit`,
   `execution_host` (`hw1:`), `public_root`, `custody_root`, `input_hashes`. At stage 2 it gains `status:
   stage1_committed`, `stage1_path`, `stage1_sha256`, `stage1_commit` and `stage1_evidence_sha256`.
5. **The cold record** `authority/cold.json`: `look_id`, `manifest_sha256`, `passed: true`, `ruling: "RL-<n>"`,
   `bindings: {manifest_sha256, input_record_sha256, …}`, `dropped: {key: reason}`, `not_qualified: {key: reason}`.
6. **The reader commit in the executing repository's object store:**
   `git fetch origin 308000f1e8376b90163001c2dbd0549eb48688fd`.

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

**RL-233 section 6 (round 2).** Neither way as worded: ctl's reader conforms, in ctl's lane, in RL-197 step 12's
PR under step 13's audit, and this executor's two refusal tests flip there. H6 is off the instrument read's path.
This PR does not touch `controls_book.py`.

## What was built

| File | Lines | What it is |
|---|---|---|
| `joulewise/cadence_looks/description.py` | 1,242 | Ledger row and manifest admission, exact-path and root-identity checks, the energy-blind census, the gates, `score`. The manifest's `reader` pin |
| `joulewise/cadence_looks/description_prints.py` | 852 | One leg's interval admission and the hold, turn, gain and edge prints, in exact rationals |
| `joulewise/cadence_looks/description_spans.py` | 249 | The span index, the seven-row match, the labelled Check field, the role paths (round 1; rewritten in round 2) |
| `joulewise/cadence_looks/description_pin_a.py` | 195 | Stage 1's front end for pin A's receipt and leg record (round 2) |
| `joulewise/cadence_looks/description_worker.py` | 198 | Process boundary: `host-id`, `stage1`, `stage2`, `validate-public`; reservation, confinement, publication |
| `joulewise/cadence_looks/description_verify.py` | 107 | RL-194a hash-only verifier, run as a separate `-I` process |
| `joulewise/cadence_looks/description_freeze2.py` | 105 | Exports and launches the audited freeze-2 reader (round 1) |
| `scripts/cadence_description_run.py`, `scripts/cadence_look_run.py` | 14, 25 | Launchers: the look's, with PR #868's path and arguments, and `host-id` |
| `tests/contracts/description_looks/frozen_suite.py` | 198 | Collector that cuts the frozen suite to its `lm-inst-01` cases |
| `tests/contracts/description_looks/test_inst01_builder.py` | 706 | The round-0 checks, 39 tests |
| `tests/contracts/description_looks/test_inst01_registered.py` | 1,710 | The round-1 and round-2 checks, 66 tests |

Executor code is now 2,987 lines. Round 0 was 2,162, against PR #868's 2,523 for three looks (`description.py`
2,246, worker 143, inputs 120, launcher 14). Rounds 1 and 2 added what RL-230 and RL-233 ordered after that
comparison: the span index, the freeze-2 launcher and the pin-A front end. The whole PR is about 6,300 added
lines outside three sets of bytes carried over unchanged:

- **PR #868's frozen suite v5** (`tests/contracts/description_looks/frozen/`): five test modules, the design
  archive, the stability index and the edge oracle, all eight digests equal to `description-v5.sha256`.
- **PR #868's `lm-inst-01` schemas** (`stage1`, `output`, `restricted`), byte for byte. Its v2 manifest schema
  with the optional RL-194 `inputs` envelope was carried in round 0 (sha256 `671bfcb6…`). Round 1 added optional
  members by the gate's H7, and round 2 removed one of them (sha256 now `bd82111c…`): it has `inputs.record`,
  `inputs.row7_sample`, the description variant's `freeze2.coefficients_sha256` and the public count pair.
- **lm-interim-01's step-3 loader** `joulewise/cadence_looks/step3_energy_ratios.py`, sha256 `84a1a553…`, the blob
  at `eb449af64` and at the execution checkout `471142a7b`. Main keeps the interim look's code in history, not in
  its tree, and RL-181 section 2.4 reads the GPU rail through this loader, so the file is on disk here and the
  executor execs only `load_gpu_trace` from it.

One schema is this build's own: `lm-inst-01.stage1-evidence.schema.json`. Round 1's `lm-inst-01.span-index`
schema is deleted in round 2, because the index is now a member of the input record. `manifest_dispatch.py` gains
a few lines in `_validate_description` (the RL-194b count and the registered slots).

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
| N4-6, `span_id` KeyError | The span ID comes from the span index (`description._span_identity`). A receipt with no `span_id` under a manifest with no index refuses, naming the receipt and RL-200a | builder `Stage1.test_n4_6_*`, `Boundary.test_n4_6_*` |
| N4-7, hostname | RL-184's `hw1:` literal from `ioreg`, compared at the worker boundary before the reservation; the row must carry a `hw1:` value | frozen RL-190 `host_lm_inst_01_*`; builder `HostLiteral` |
| N4-10, case-sensitive disjointness | Every directory is walked through no-follow descriptors with its on-disk spelling, and roots are compared by `(device, inode)` | builder `Stage1.test_n4_10_root_aliases_refuse` |
| Audit 2, 593/600 abort | The ledger bounds the recording from above. A slot with no recording is `coverage` and the look goes on | builder `Stage2Ledger.test_nominal_slots_*` |
| Audit 2, contamination flag hides an omission | Under RL-194 pins the DC-in file's stamps are reconciled with the ledger whatever the presence and cleanliness flags say; a matching contaminated stream keeps `meter_contaminated`. Without pins an absent or contaminated stream's file stays closed, as the frozen suite requires (RL-191 section 1.2) | builder `Stage2Ledger.test_under_pins_*`, `test_without_pins_*` |
| Audit 2, recovery grid drift | Under pins the grid starts at the recorded first stamp, also when DC-in is contaminated | builder `Stage2Ledger.test_under_pins_the_recovery_grid_*` |
| Audit 2, decode before pin check | Under RL-194 pins, a span's operational file passes its Check-time hash before it is decoded, roster files and unlisted identities alike | registered `PinnedInputs.test_a_receipt_passes_its_pin_before_it_is_decoded` |
| RL-202 section 3, open reason list | `hold.json`'s null reasons are a closed list in the writer, equal to the list lm-ctl-01 pins; any other reason fails closed | builder `ControlsContract.test_rl202_*` |

An independent seat read the four modules against the rulings (no suite run) and reported eleven findings, none a
wrong number on admitted data. Fixed in this PR, each with a builder test (`NativeRows`, `Boundary`):

| Finding | Fix |
|---|---|
| The bundle writer's `power_trace.csv` has its columns in another order than the fixture's (`joulewise/bundle.py:57-62`); an exact-order check, which PR #868 also has, would have refused the first real leg after the read and spent the look | Columns are taken by name, as the pinned step-3 loader takes them |
| The writer derives each interval start from its end in binary64 (`adapters/powermetrics.py:2013`), so neighbours can overlap by float dust; overlap was a refusal after the read | Overlapping rows are integrated row by row, as the pinned step-3 `Trace` integrates them. Ledger membership stays exact. RL-233 section 5 rules the same for the rail sum |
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
  at the right place. They prove nothing about a `freeze.json` route, because none exists. RL-233 section 3.3:
  they stand.

## Results

The head that carries this file differs from the code commit `731787fb2` by the merge of main, the refreshed
inventory hash for main's `custody_pins.py`, and this document. Its hosted run IDs and job results are in PR
#986's body. Round 2's hosted results on `587a05f86`: `ctl01-look-path` run
47065150238 green; `ci` run 47065150042 and `ci-selftest` run 47065150131 each 18 of 20 jobs, with every
lm-inst-01 module passing and both red jobs in main's own tests. Round 1's are in this file's revision at
`f078bb3ef`.

LOCAL is this seat, Python 3.13, on the merged tree (the code of `731787fb2`, main at `d96edf7b9`, the
refreshed inventory hash):

| Module | Cases | LOCAL |
|---|---|---|
| `test_inst01_registered` | 73 | 72 pass. `test_the_cli_publishes_the_public_record_with_the_mismatch_count` needs the reservation directory, which this seat may not create. With a stand-in directory name (a shim kept outside the repository) it passes |
| `test_inst01_builder` | 39 | 39 pass |
| `test_inst01_rl190` | 179 | 179 pass |
| `test_inst01_rl193`, `test_inst01_rl192b` | 46 | 46 pass |
| `test_inst01_acceptance_p1..p4`: the drop-evidence, `native_inst`, `exact_rail`, `incomplete`, `no_soak`, `multileg`, `duplicate` and `bad_receipt` cases | 64 | 64 pass |
| The other acceptance cases and `test_inst01_v22_p1..p6` | 13,581 | Not re-run locally in round 3 (the seat's test budget). Hosted CI runs them |
| `tests.test_host_command_sites` | 2 | pass |
| The gate's probe file, unchanged (`gate-r3/tmp/gate_probes.py`, outside the repository) | 12 and 3 mutants | 12 pass, 3 mutants killed. On `587a05f86`: 9 pass |

- **The real audited reader bytes at `308000f1e` ran through the launcher, in this seat**, against invented mains
  with no interim look. The export matched the pinned sha256, the isolated import worked, the reader fetched the
  invented origin, and its own refusals came back: "the public look ledger must contain exactly one interim row";
  "expected a v1 public look ledger with a looks list of objects"; and, for a ledger with a repeated key, "writer
  JSON has duplicate keys". No real ledger was read.
- **Main's `test_look_path_followups`** (lm-ctl-01) took 2,342 to 3,307 s on hosted runs of this PR in rounds 0
  and 1 and cancelled one shard at the 60-minute limit more than once, as it did on main on 2026-11-26. Not
  changed here.

## Round 1's questions, as RL-233 answered them

| Question | Answer | State |
|---|---|---|
| 1. Pin-A bytes or the lead's projections | Stage 1 parses the pin-A bytes by the table of section 1.3 | Built in round 2 |
| 2. The second evidence file | Yes, with the window pattern (section 3.1) | Built in round 2 |
| 3. The suite's freeze-file cases | They stand (section 3.3) | No change |
| 4. The six native cases | They stand; pins are required at the gates (section 3.4) | No change |
| 5. Row history | "At most one gain, never a loss, not before the artifact" (section 3.5) | No change |
| 6. Rail-sum overlap | It integrates as the GPU rail does (section 5) | Built in round 2 |
| 7. H6 | ctl's reader conforms, in ctl's lane (section 6) | Not this PR |
| 8. The Check items' label | No change (section 3.6) | No change |
| 9. The hold-reason list names PR #868's writer | Corrected in ctl's PR at step 20's re-check (section 6.3) | Not this PR |

## Open now

1. **Stage 2's intake.** The table, and its eight items for a ruling, are in
   `docs/run_reports/2026-12-03-lm-inst-01-stage2-native-intake-table.md`, section 0. In short: pin A has four
   clocks and two rulings point this look at different ones; both ruled joins are written on the episode's extent
   and the hold lies before it; four stamps the prints need have no ruled join; six `support` members have no
   native source; there is no native ledger; and DC-in watts is not a recorded literal.
2. **Desk-record coverage (with the research lead, ruling-4).** RL-232 section 1.2 reads "a Q1 record and
   desk-final per span, a hand table on exactly the sample". This executor requires all three desk records on the
   spans of the row-7 sample and refuses them on any other span, as round 1 built it by the gate's M1, and RL-233
   section 3 accepts round 1 as built. The round-3 gate reads RL-232 as one Q1 and one desk-final per span, and
   would have the input-record validator enforce it. Unchanged here.
3. **A receipt row with no leg record (with the research lead, ruling-4).** Pin A appends a leg's receipt row
   when the leg starts and writes the leg record when it ends. A stop between the two leaves a row and no record.
   Stage 1 reads that leg as neither a member nor unrun, and refuses. Unchanged here.
4. **A span that never soaked.** See "What finding 2 means for a real span" under fix round 3.
5. **Two of the choices listed under "Fix round 2"** are still mine and unruled: no hard-coded row count or index
   hash, and the attempt number from the attempt ID.

## Unverified

- **No real input has been read.** Not a receipt, a leg record, a custody listing, a directory name or a Check
  item beyond the label of two public RUN_STATE lines. The pin-A front end is written from the runner's source at
  `2d347f721` and tested on invented records of that shape. RL-233 expects a real record that refuses under
  section 1 to come back as a count and a shape.
- **PR #988's draft input record was not opened.** I read its module and its synthetic tests. Whether the real
  record's `span_index` rows pass this executor's index checks is first shown by the rehearsal.
- **The audited reader on the real main.** Its bytes ran through the launcher on invented mains only. A passing
  read with a real interim record is the rehearsal's (RL-230 section 6.3 item 2).
- **Stage 2 on a real leg.** It cannot run: the intake is not built.
- **The full stage 2 on the look's own layout** (`test_the_cli_publishes_the_public_record_with_the_mismatch_count`)
  runs under its real directory name only on hosted CI. No seat can create the reservation directory.
- **The acceptance and v2.2 modules were not re-run in full locally in round 3.** Hosted CI runs them.
- **Round 3's fixes have not been through the gate.** The gate's own probes pass on them, and I wrote the
  regression tests from those probes; that is the builder checking the builder.
- **No real span that closed early has been read.** The partial close, the empty close and the leg stopped after
  a turn are invented records in the shape of the runner's source at `2d347f721` (the receipt row is appended at
  lines 396 to 398, before the leg's first attempt; the leg record is written at line 435).
- **RL-190 section 3.6's literal host rehearsal** is the lead's and is owed once for this executor revision.
- **The stage-2 table has its own "Not checked" list** (its section 9): no real file, the `f2-inst` kits
  themselves, and nothing run.
- In round 1 an inadvertent local run of `tests.test_shard_tests` imported the whole test tree. Several of main's
  test modules `stat` paths under `night-archive` and `night-custody` in their skip guards; the seat denied every
  one (EPERM). Nothing was opened or read. It was not repeated.
