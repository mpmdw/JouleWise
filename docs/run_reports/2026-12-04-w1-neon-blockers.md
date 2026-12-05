# W1 Neon blocker repairs, 2026-12-04

Builders: Sol 6.2 built and pushed `02bbf44d0` on
`ops/2026-12-04-w1-blockers`. OpenAI's cyber classifier then stopped that
seat. Claude Opus 5.5 took the lane over with the request unchanged, and
rebuilt it to RL-247 (Mythos 5.2, 2026-12-04; audit branch `a3b1c4f8e`)
and to the lead's resume note of 15:32. Every fix and test is synthetic
and pre-arm. No custody, night, campaign or registration-value data was
opened.

## The three PRs (RL-247 section 1.4), each on `ops/2026-11-28-w1-receipt` at `63fe92185`

| PR | Branch | Finding | File | Bound | Test |
| --- | --- | --- | --- | --- | --- |
| A | `ops/2026-12-04-w1-neon-a-session` | N1-1, N1-2; N1-15's notice | `scripts/align_v4_session.py` | yes | `tests/align/test_v4_neon_arm_root.py` |
| B | `ops/2026-12-04-w1-neon-b-seal` | N6-2 | `joulewise/align/apple/v4_desk_seal.py` | yes | `tests/align/test_v4_neon_seal.py` |
| C | `ops/2026-12-04-w1-neon-c-print` | N6-6 | `scripts/align_v4_harvest_off.py` | no | `tests/align/test_v4_neon_harvest_print.py` |

Each of A and B adds its RL-247 section 1.5 row verbatim after DV's last row
(`P4-ALLOWLIST-EMPTY`). Both PRs insert at that point, so the second to
merge meets a one-line conflict whose resolution keeps both rows. If the
seal fix falls back (RL-247 section 1.4), A merges alone and the signing
commit takes `NEON-N6-2-HELD` instead.

The lead chose the gate in the resume note: a fresh Gemini Neon seat on the
whole bound diff, with Sol as second look. Opus 5.5 built the final form,
so the builder and the gate differ.

## PR A: the session fix

- N1-1: install takes `state.get('source_measurement_root') or
  measurement_root` for a window with no series entry (SES:1903).
- N1-2: `arm_checks` gains `artifact_root=None` and hashes
  `artifact_root or measurement_root`; `_arm_and_install` passes its
  existing `binding_root`.
- N1-15 is not fixed, as RL-247 section 1.1 rules, because a kit edit
  breaks RL-191 section 4 (a). Its condition is a new
  `kit_root_notice(state)`: one `realpath` comparison of this script's
  path with `source_measurement_root`. Prepare records it as
  `session.json` `prepare_kit_root`. Install records it as
  `install_kit_root` before its first host-state call; it is written with
  the arm record.
- Fields allowed to differ (part 2): the arm record's
  `next_arm_triage.derived.artifact_set_sha256` (RL-247 names it), and
  the two new `session.json` keys (RL-247's condition).

Tests. The view is built by the real `bytes_h_session.measurement_view`,
and the real kit generator, registration validator, `_arm_and_install`,
packet builder and Git evidence run. Host and hardware seams are stubbed,
and so are the kit's science gates, which need data this machine does not
hold.
- Install reaches its first host-state call. At `e02420305` it refused
  with "registration receipt symlink refused" and "W1 is not registered".
- A planted byte in a bound source file is refused with "registration_receipt
  digest drift" (part 4).
- The arm's digest equals `artifact_set_digest_at` of the source's HEAD.
  At the base it was `876875ea…`, the all-missing value.
- Through the view the packet rebuild matches, and the record commit and
  binding resolve through the linked `.git`. Only the synthetic packet's
  series bind refuses, so there is no third site (RL-247 section 1.3).

Taken back from `02bbf44d0`:
- the kit root threading and the `plan_tree.json` regeneration;
- the install's launch-view leaf check;
- the rerouting of the arm's packet rebuild, Git evidence and held-window
  check to the source.

## PR B: the seal fix

RL-247's four hunks:
1. Benign meter rows are rebased to their own `member_span_ns` start.
2. `rebased` moves `battery.spans` and `contention.unmeasured_gaps`.
3. `window_reference.span_ns` is dropped.
4. Benign `battery_windows` rows lose `spans`.

On W1 nights built from the real writers, four more benign fields moved
with the sealed members' durations at the base:

| Field | Change |
| --- | --- |
| `thermal.members[].coverage[].gaps_ns` | rebased to the row's start |
| `intervals[]` and `exclusion_intervals[]` `entry_stamp`/`exit_stamp` `.monotonic_before_ns` | rebased |
| `intervals[].entry_epoch_s`, `exit_epoch_s` | removed |
| `intervals[].reference.span_ns` (each hold's copy of the window reference) | removed by hunk 3's key rule |

Each is a removal or a move to the row's own start, so part 3 holds. The
verbatim row `NEON-N6-2-SEAL` names five fields, not these four. Its
amendment is a change of substance and returns to the research lead.

`02bbf44d0` also dropped `epoch_ns` and `span_epoch_ns` and shifted tuples.
None of the three is needed, so each is back to the base:
- The writers never put `span_epoch_ns` in a member's reference.
- A rebased `epoch_ns` is a per-boot wall offset.
- The writers emit lists, not tuples.

Tests. Five-member W1 nights (benign 10, 12 and 14; sealed 11 and 13) come
from the real writers:
- `ThermalSession` G0 and H waits on a fake clock;
- `thermal_desk.member_record` and `window_report`;
- `v4_battery.bundle_evidence`, `v4_contention.bundle_disclosure` and
  `km003c.capture_member`;
- `v4_registration.desk_diagnostics`.

The real `seal_pilot` and triage writer then run. Night D is RL-247 part 5's
pair: the sealed durations swap, and the night's first and last stamps stay
fixed. Night B is 8 s longer, and night C moves the clock origin. At the base
these nights differ on 26, 30 and 38 public field paths. At the head they are
equal, with digests and nonces masked, and no number of 10^13 or more
remains.

A one-sealed-member pair with the endpoints fixed passes at the base (0
fields differ), because the idle gap absorbs the change. Part 5 therefore
needs two sealed members. Each hunk and each extra field, reverted alone,
fails the test.

Part 2 and part 3, run by the builder (the gate runs its own):
- The C and T seals of `seal_pilot` and `seal_extra`, the unsealed payload,
  and the seal's non-mutation of its input are equal at the base and the head.
- The base's and head's `PILOT.json` and triage record differ by ten removed
  field paths and 28 changed ones. Each changed value is shifted by its own
  row's origin.
- No field is added, and the triage stdout is byte-equal.

## PR C: the harvest print

`printed()` drops `bytes` and `payload_bytes` for `pack` and `unpack`, as
for reduce. The wider allowlist of `02bbf44d0` is gone: RL-247 keeps the
printed `elapsed_s`.

## Number test, part 1

No config, doc or code file pins the session or seal script's digest, and
`scripts/align_v4_kit.py` and `plan_tree.json` are unchanged. Among the 337
bound paths:
- PR A changes the session script and DV;
- PR B changes the seal and DV.

| Path | Bound | sha256 at `61a28284e` and `63fe92185` | after |
| --- | --- | --- | --- |
| `scripts/align_v4_session.py` | yes | `037753232e53…` | PR A |
| `joulewise/align/apple/v4_desk_seal.py` | yes | `b299dab1da11…` | PR B (`78d658aad869…`) |
| `scripts/align_v4_harvest_off.py` | no | `27be92370638…` | PR C (`c8279cac6ea0…`) |

## Verification

Local runs used `taskpolicy -c utility`, a private `TMPDIR`, and at most two
processes. Each new module fails at the base and passes at its PR head.
The modules near each change passed. The exception is one intermittent
test, `test_harvest_off…test_unpinned_runs_differ_only_in_declared_provenance`:
- In 2 of 4 group runs, `derived/exclusions.json` differed between its two
  real-clock harvests.
- The test reaches none of these changes.
- It passed at the head and the base when run alone, with its module, and in
  the same five-module order.

Hosted CI runs the whole suite on each PR.

## Open for the lead

- `NEON-N6-2-SEAL` needs the four fields above (the research lead).
- Residuals not changed here:
  - pack and unpack `files` and `elapsed_s`, and reduce and desk `elapsed_s`;
  - `raw_offset_ns`, `meter_start_ns` and `meter_end_ns`, whose
    clock-domain offsets change only across a system sleep;
  - `v4_registration._local` refusals still turn silently into "missing" in
    `artifact_set_digest` (VR is bound and number-scoped).
- `ops/2026-12-04-w1-blockers` and its draft PR #1019 on the signing branch
  are superseded by A, B and C.
