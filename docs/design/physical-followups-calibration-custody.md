# Calibration custody for the physical follow-ups, contract v1

Tier 2, physical_followups cluster. Prospective refusal and authentication work
under item 813. No observation, authority to read new bounds, registration,
transfer of calibration, new estimator, changed historical response threshold
or approval to run. A changed operating system can also change the sampler.
The sampler hash is a per-slot T1 binding in addition to the six epoch fields.
The legacy dated directive and the 25G83 registrations do not extend to
25G429. Changing a date, input digest or historical acceptance cannot confer
a new authority.

* Keep the legacy continuation issuer, S9 witness, registration check and
  acceptance-generation path closed to 25G429. Check membership across the
  named sessions, including reserved opportunities and invalid or unresolved
  rows, before primary member reads, value output, statistics or creation of
  any candidate. Check both recorded epoch and T1. No change to historical
  Revision 5 or 6, n24 or synthetic successor comparisons on other builds.
  Preserve the existing harvest refusal. Keep the active registry unchanged.
* For any continuation cross-checked against a snapshot, authenticate the
  **actual receipt at the declared one-based sequence** and require the
  named session to have terminated in that prefix. Match the stored head
  digest there. Later authentic extensions remain eligible. Equal heights,
  equal attempt tables and equal content IDs can exist on distinct histories.
  No-snapshot diagnostics and existing fail-closed stale-pin rules stand.
* Introduce a stricter follow-up consumer, without modifying the frozen
  battery source. `joulewise.followup_calibration.authenticate_harvest(root,
  *, snapshot, session_id, preregistration_sha256)` uses the existing
  authenticated verdict as its only replay entry. Check the exact same file
  digest, policy, session kind, terminal state, declared and finalized slot
  identities and attempts, and receipt at the committed verdict's sequence
  including that session's terminal receipt. Reject missing or contradictory
  evidence with BatteryVerdictRefusal. Return the authenticated verdict
  unchanged, including a non-pass. This helper does not qualify a registration,
  source tree, history or capture, and a returned non-pass never authorizes
  reading a bound. Use synthetic histories only in tests.
* In any later comparison require independently approved bytes for the exact
  epoch **and** changed sampler, applicable storage rule, full T1 and custody,
  terminal ledger, governed battery harvest and authenticated unanimous pass
  before any value is used. Preserve the existing exact arithmetic and all
  assignments. A new comparison or derivation needs a separately frozen
  contract and positive controls. No new generation or equivalence route is
  enabled by this change.

Run the shared contracts, existing battery source-freeze, ledger, continuation,
equivalence and generation tests. Keep every refusal and historical witness.

## Evidence membership addendum v2

Before the first member read, verdict replay, computed-set probe, statistics
or output in a legacy registration, inspect the **entire** supplied history
for a restricted identity, even on an unnamed, unused, ordinary-invalid or
otherwise excluded row. Check openings, finalizations, T1, standalone
metadata and the parsed observation list. In particular, the test for whether
an unnamed owner predates battery recording itself opens primary evidence.
Reject the registration before that test. Apply the same rule to computed
battery sets and direct authenticated epoch calls. A pure metadata lookup
of a named target alone can still describe its own epoch. The blind watch
of host identity alone retains its original meaning.

Refuse malformed session evidence without uncaught key errors. Also refuse
case or outer-whitespace variants of the restricted build. No inference of
approval for a different build from the absence of that string. Direct S9
evaluation requires the same verified snapshot and terminal session as
session resolution, including unused reservations. A terminal receipt must
follow its actual positive opening position, and a claimed continuation
pin may not be in an uncommitted suffix, even in the presence of a later
open session. Preserve governed admission of previously committed prefixes.

Legacy member verification must refuse duplicate JSON keys and restricted
metadata wherever nested, including catalog and registration. Check each
member's unique identity in the prior observations and require its catalog
entry to agree with the declared target epoch **before** opening the first
member. Preserve the original per-member content, custody and path checks.
This protects visible metadata under an authenticated source assumption.
A candidate without trustworthy provenance is never authority to open
follow-up evidence, even if it carries an apparently consistent history.

The authenticated harvest remains a check of the frozen window verdict,
not the validation of capture-level battery identity. The latter is a
separate prerequisite for any future registration. Include per-slot phase,
session, slot, attempt and validation identity, timestamp ordering and
nonnegative age even on invalid slots. Require independent proof of the
original terminal harvest. A later pin containing the same prefix alone
cannot establish contemporaneous recording. No change to historical
battery policy or claimed qualification.

## Direct registration calls, contract v3

Keep the whole-history gate before deriving any legacy member set. For
every callable legacy registration and Revision 6 replay entry, refuse a
restricted or malformed **explicit** target as well as any restricted
identity on a supplied session, reserved slot or observation before
verdict replay, harvest or primary reads. This applies even when a caller
does not use the CLI. Reuse the existing identity rules for this check.
A direct replay with only a collection of sessions cannot establish the
absence of omitted history. It may never replace the whole-snapshot
gate. Preserve controls with explicitly authorized historical inputs.

A session selector must be a sequence of usable identifiers. Reject a
bare string or malformed element. A missing or blank member identifier
cannot match an absent prior. The authenticated harvest must account for
exactly the session's finalized observations, with matching slot, attempt
and receipt identities, even if a synthetic caller supplies inconsistent
views. These are preconditions for using existing evidence. They make no
change to the frozen battery source, calibration estimators, working
registry, historical policy, or the policy for a future registration.

## Inventory and evidence access, contract v4

This revision closes the direct-call inventory as well as the ledger
inventory. It carries forward v1–v3. It authorizes no registration, look
at the new build, capture, release, installer change or historical edit.

### Scope

Stewardship includes inventory, preservation, hashing, timestamps, modes,
ledger authentication and mechanical recovery accounting. It can require
reading bytes. Interpretation includes parsing measurement values, selecting
observations for analysis, comparing bounds, computing statistics, replaying
a verdict and producing a cadence or continuation decision. A steward may
not use those operations on a restricted input. The capture writer's own
governed validation and finalization remain separate.

The harvest command must keep the original inventory before authenticating
the input. It must use one ledger snapshot. Refuse restricted history right
after ledger authentication, then check the named sessions before ordering
or interpretation, for either revision. On build refusal publish no
inventory, counts, path, digest or archive. Never remove the source.
Both the cadence report and the standalone historical battery writer check
the entire ledger and the selected sessions before a legacy look, even if
the selected session itself is old. This leaves no historical command
authorized to produce a fresh verdict. A future producer and independent
blind importer require separate design, review and qualification.

An explicit registration target includes a supplied registration file.
Apply the existing prose pin parser and, for Revision 6, the declaration
checks. Reject missing, ambiguous, restricted or conflicting build pins and
missing or ambiguous sampler pins before interpreting the evidence. Include
the registered build and any declared identity in this check at `check`,
`_prepare_candidate`, `harvest` and `_battery_verdict`. Preserve watch-only
monitoring, existing dry-run refusals, issuance gates and the old-build
positive controls. No positive allowlist or change to what an estimator
counts. A digest alone contains no build. Keep the original digest-only
interfaces and the independent ledger and verdict requirements.

The following public entries must also defend direct calls.

* In `r9_window` and `capture_rows`, inspect the session and **all** supplied
  finalized observations before the first capture. In `revision_six_dependence`,
  check every observation, including unused trailing entries, and all visible
  member and record metadata before the first member bound access or decimal
  conversion. Refuse ambiguous selectors, malformed containers, cycles and
  excessive nesting by the existing refusal routes. Preserve the original
  dependence arithmetic, thresholds and diagnostics for admissible evidence.
* Apply the full corpus identity preflight at
  `tests/verify_calibration_acceptance_corpus.py` (CLI and `verify`),
  `scripts/reissue_calibration_acceptance.py` (`authenticate_derivation_corpus`)
  and `scripts/verify_p8_replay.py` (`check_members`). Check all metadata,
  including unused catalog epochs and priors, before reading a member file,
  bound, statistic or result row. Match the six-field epoch, any registration
  and any supplied member identity or T1. On these complete corpus inputs
  match each unique, nonblank member ID to the same unique valid prior by
  attempt and by the content ID derived from the manifest and evidence
  digests. The selected catalog epoch must equal the target. A distinct
  legitimate predecessor epoch on a nonmember remains possible.
  Reject duplicate keys in artifact JSON at any depth. Callers supplying
  mappings must enforce this at decode. Use fixed refusals without
  identifiers or values. Omit observed statistics on a reconstruction
  mismatch. Keep success output, byte verification, stored versus superseded
  bound rules, banked controls and issued-byte gates intact.

### Separation required before first capture

An independent custodian must verify a dedicated fresh root outside every
historical archive, campaign, alternate-copy search and directory scan.
Keep archives read-only. Never point backfill, the bootstrap importer,
`cap_replay_harness`, `rederive_artifact`, the G2-a clock scan or
`verify_p8_replay.load_primary` at the new root. Such readers can locate a
file before its identity is available. A missing isolation proof blocks the
capture. Preserve the sealed battery source, pinned harness, registries,
historical objects, manifests and original ledgers.

Numeric helpers `_corpus_statistics`, `within_window_prediction`,
`next_window` and `native_intervals_ms` only operate on caller-supplied
inputs. Their callers own admission. Promotion, snapshot checks, window
disposition checks and simulation confer no right to a look.

### Ledger replay inventory

Keys below use the existing file, function and call ordinal in
`tests/fixtures/custody_read_replay_allowlist.json`. A newly discovered
reader needs an explicit disposition. Line movement alone changes no policy.

| Class | Rule |
|---|---|
| GATE | Check the whole history and named inputs before legacy interpretation. |
| NAMED | The approved continuation or witness checks the selected sessions and their terminal prefix. |
| WRITER | Governed ledger readiness, status or finalization, independent of permission to analyze. |
| STEWARD | Recovery copy, audit or archive accounting with no interpreted output. |
| CAMPAIGN | Other campaign under mandatory root separation. Its brackets exclude derivation sessions. |
| BRACKET | Supplied snapshot, excluding derivation sessions before candidate selection. |
| METADATA | Ledger or pin metadata only at this call. |
| ARCHIVE | Historical Block 5 bracket from the archive, with an empty ledger view. |
| FIXTURE | Synthetic test input only. |

| Source | Function | Ordinal | Class |
|---|---|---|---|
| `joulewise/analysis_engine/__init__.py` | `analyze_claims` | 1 | CAMPAIGN |
| `joulewise/calibration_ledger.py` | `calibration_readiness` | 1 | WRITER |
| `joulewise/calibration_ledger.py` | `calibration_readiness` | 2 | WRITER |
| `joulewise/calibration_ledger.py` | `calibration_session_status` | 1 | METADATA |
| `joulewise/calibration_ledger.py` | `calibration_session_status` | 2 | WRITER |
| `joulewise/calibration_ledger.py` | `resume_finalize_bracket_session` | 1 | WRITER |
| `joulewise/window_duration_margins.py` | `_authenticate_b_operative` | 1 | CAMPAIGN |
| `scripts/check_window_provenance.py` | `_run_assertions.check_f52` | 1 | BRACKET |
| `scripts/epoch_equivalence_check.py` | `run` | 1 | NAMED |
| `scripts/extract_detection_floors.py` | `main` | 1 | CAMPAIGN |
| `scripts/harvest_g2a_window.py` | `harvest` | 1 | CAMPAIGN |
| `scripts/harvest_g2a_window.py` | `harvest` | 2 | CAMPAIGN |
| `scripts/harvest_g2a_window.py` | `harvest` | 3 | CAMPAIGN |
| `scripts/harvest_g2a_window.py` | `harvest` | 4 | BRACKET |
| `scripts/harvest_window.py` | `harvest` | 1 | GATE |
| `scripts/issue_calibration_acceptance_generation.py` | `_prepare_candidate` | 1 | GATE |
| `scripts/issue_calibration_acceptance_generation.py` | `check` | 1 | GATE |
| `scripts/issue_calibration_acceptance_generation.py` | `_battery_verdict` | 1 | GATE |
| `scripts/calibration_cadence_report.py` | `report_window` | 1 | GATE |
| `scripts/issue_epoch_continuation.py` | `_load_snapshot` | 1 | NAMED |
| `scripts/recover_calibration_ledger.py` | `recover_harvest_copy` | 1 | STEWARD |
| `scripts/recover_calibration_ledger.py` | `main` | 1 | STEWARD |
| `scripts/recover_calibration_ledger.py` | `main` | 2 | STEWARD |
| `scripts/run_campaign.py` | `_load_calibration_snapshot_for_evaluation` | 1 | CAMPAIGN |
| `scripts/run_campaign.py` | `_run_whole_window_verdict_locked` | 1 | BRACKET |
| `scripts/run_campaign.py` | `_run_whole_window_verdict_locked` | 2 | BRACKET |
| `tests/fixtures/epoch_bootstrap/revision6.py` | `build` | 1 | FIXTURE |
| `joulewise/analysis_manifest_v3.py` | `_authenticate_finalization_inputs` | 1 | CAMPAIGN |
| `scripts/check_window_provenance.py` | `_acceptance_replay_snapshot` | 1 | METADATA |
| `scripts/harvest_v5_g2b_window.py` | `physical_snapshot` | 1 | CAMPAIGN |
| `scripts/harvest_v5_g2b_window.py` | `bracket_assessment` | 1 | CAMPAIGN |
| `joulewise/b5/plan.py` | `ledger_head_status` | 1 | METADATA |
| `joulewise/b5/harvest.py` | `_Harvest._desk_pin_problem` | 1 | METADATA |
| `joulewise/b5_analysis/sensitivity.py` | `_engine_contrasts` | 1 | ARCHIVE |
| `joulewise/b5_analysis/sensitivity.py` | `derive_pack` | 1 | ARCHIVE |
| `scripts/produce_b5_disclosures.py` | `build_disclosure_inputs.contrast_observations` | 1 | ARCHIVE |
| `joulewise/b5_analysis/dry_run.py` | `_step_results` | 1 | ARCHIVE |

### Direct inputs and the first look, v4 review clarification

A caller may supply a view assembled from the ordinary record types.
Before any interpretation, establish the loader properties used by
that entry from the supplied metadata. At direct S9 evaluation, its
continuation check and authenticated harvest, a name must identify the
same single session in the list and map. Require one opening for it,
with an exact integer capability sequence, the declared slots, and the
corresponding usable attempt IDs. Its finalized rows must agree with
the listed observations. A refusal list is binding even if a caller also
supplies a positive validity flag. Preserve the specific open-session
diagnostic. An entry that loads its own ledger may rely on the checked
loader for reconstruction. Omitted history, a consistently fabricated
view and objects with dishonest accessors cannot be detected this way.
Independent custody and isolation remain mandatory.

Visible metadata supports scalars, mappings, lists and tuples. Reject
other iterables before interpreting values. Receiving an opaque object
during traversal is distinct from converting, comparing, branching on or
emitting its value. Avoid even fetching a member bound while checking
the rest of a mapping. Check metadata without trusting a container in a
scalar slot. Enforce unique usable session and attempt IDs in direct
count replay. Require the corresponding record and, if supplied, the
same session ID inside it. An empty prospective prefix or extra records
for later windows remain valid. Validate the selector before converting
it. For dependence, require unique session and slot pairs and a record
with timing for every selected member. Keep legitimate zero-member null
windows, unselected invalid observations and existing arithmetic.

Match explicit T1 fields on the same pair by value and type, including
the sampler. Omission on historical data stays permissible. No agreement
across unrelated members is inferred. Apply the complete member-table
checks to the issuer's verify-members entry as well. On P8 reconstruction
mismatch withhold observed statistics and individual result rows.

A registration pin is a whole token, including repeated targets written
in the historical prose, Markdown or JSON forms. A predecessor field
does not name the target. Reject undecodable or ambiguous input, partial
tokens and builds containing the restricted name regardless of case.
Where both are available, reconcile the explicit registration pins with
the named rows before replay. Preserve the independent declaration and
digest checks. Nothing here opens a new build or changes an estimator.
