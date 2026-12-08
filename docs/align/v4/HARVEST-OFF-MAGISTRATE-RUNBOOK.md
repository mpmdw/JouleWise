# Harvest off the MBP: magistrate runbook (R17)

- **Authority:** RUN_STATE 228, lead ruling R17.
- **Design:** `docs/align/v4/HARVEST-OFF-MERGED.md`.
- **Record and packet contract:** `docs/align/next_arm_packet.md`.

This runbook covers one window k, from terminal completion to the arm of k+1. It also covers what record k+1 must carry for k, and the first-time native sweep.

**Uninstall before prepare (D-04):** after terminal closure, uninstall the previous
night and dead-man jobs with `install_night_agent.sh --plan <previous-plan> --uninstall`
and verify that the night job is absent. Only then run `align_v4_session.py prepare`
for the next window. A loaded night job refuses as `prepare.night_job_loaded`;
an unavailable census refuses as `prepare.night_job_state_unavailable`. Preparation
authenticates network time OFF for the frequency-word preflight. An early refusal
may deliberately leave it OFF, recorded as `left_off` with a reason and read-back.

**Never** pack, hash, transfer, triage, harvest or run a desk on the MBP while a window measures, or during the display/quiet dwell. Every MBP step below ends before the dwell starts. The quiet observation's `active_work` must be `[]`, and the arm refuses otherwise (`quiet_start_state`).

## 0. Names used below

| Name | Meaning |
|---|---|
| `K` | the attempt id of the window just finished, exactly as in its record (`C3`, `C3#2`, `T1`, ...) |
| `S` | the window's session root, an absolute path. It must be **the same path on the MBP and on the Air** |
| `M` | the measurement checkout, at the same absolute path, commit and `.venv` on both machines |
| `PY` | `$M/.venv/bin/python -B` |
| `RUN` | `$PY $M/scripts/align_v4_harvest_off.py` (every subcommand prints one JSON line; exit 1 = refusal) |
| `OFFLOAD_REPO` | absolute path to a clean checkout at the reviewed desk-seal successor commit |
| `OFFLOAD_COMMIT` | full SHA of the desk-seal successor commit approved for W1 signing |
| `DESK_REPO` | the records repository (`records/<K>/...`, `series/state.json`), pushed to `refs/remotes/origin/records` |
| `OUT` | an empty per-window staging directory, e.g. `~/code/CapstoneProject/jw-wt/offload/$K` |

## 1. MBP, right after terminal completion and finalize (before cool-down counts as quiet)

**1a. Finalize as today** (custody hashes, record artifacts). Unchanged.

**1b. Write the record-bound tree manifest.** Its SHA-256 goes into record k (`finalized_manifest`, §3).

```sh
$RUN finalize-manifest --session-root "$S" --out "$OUT/finalized_manifest.json"
# v4 prints {"sha256": H}
shasum -a 256 "$OUT/finalized_manifest.json"     # == H: the file is canonical bytes
```

What it binds (R17 review F1 and delta D1-D4), besides every tree entry and the restore namespace `$S`:
- **Every link is followed hop by hop as the kernel does**, with lstat, before anything is resolved.
  - `..` is never normalized lexically. An external link or declared input containing a `..` component refuses (delta2).
  - A chain with an external hop is external, even when it ends back inside `$S`; every hop's text is then bound.
  - A link whose immediate target is another link refuses, unless the chain ends inside `M` or inside `$S`; then every hop is bound.
- **Links into `M`** (the measurement view): the checkout identity of `M` (head, clean incl. untracked, interpreter and packages) plus the mirror-relative target each link selects. The Air must reproduce both exactly. `M` must be clean and identified, or finalize refuses.
- **What Git identity does NOT cover: ignored checkout content.** Every ignored path a link into `M` reaches is classified by `configs/align/v4/harvest_off_ignored_inputs.json`:
  - covered by the interpreter identity (`.venv/`);
  - a regenerated cache (`__pycache__`, `*.pyc`, `.DS_Store`);
  - inside a declared directory (`runs/`). **This is not an exemption** (delta2, lead ruling 1).
    - finalize-manifest enumerates what `harvest.resolve_inputs` selects for the plan. Every selected file outside `$S` that the identity does not cover (ignored in `M`, or outside `M`) becomes a declared input, bound by bytes and real path and re-verified on the Air. The ledger is one of them.
    - A selected directory outside `$S` that the identity does not cover refuses.
    - If the plan cannot be resolved, each declared directory is bound whole, by bytes and membership within the bounds, or finalize refuses.

  Anything else **refuses at finalize**. The declared inputs are the calibration ledger plus whatever the **native N1 census** finds. That census is a lead-owned gate and has not run yet. Until it lands, a real session that links other ignored content refuses (fail closed). This is the exact scope of the guarantee: tracked and untracked-not-ignored files by identity, declared ignored inputs by bytes, nothing else assumed.
- **The calibration ledger** the window appended (a declared input): its bytes and its real path. Its resolved parent directories must be the same on the Air immediately before it is placed, or the restore refuses (D1).
- **Byte-bound ignored directories** also bind their membership: the sorted relative names and sizes. The Air re-enumerates them, and an added or removed file refuses (delta2, lead ruling 3).
- **Any other link that leaves `$S`**: the bytes it reaches (a file, or every regular file below a directory), at most 4,096 files, 4,096 directories, 1 GiB and 256 MiB per file. The bounds apply during the walk, before the offending file is hashed, and a directory linked many times is enumerated once. A target past those bounds, an unreadable directory (D4), or one that reaches a further link, refuses. Bind it through `M` instead. Model weights are never hashed or copied.
- **Terminal evidence outside `$S`** (Air-offload S1-04, lead ruling): if the plan's `custody_root` lies outside the session root, finalize declares `night/result.json`, `night/chain.*` and `night/courier.sent` as byte-bound inputs.
- **A link to a missing path** stays bound as missing.
- **The names `.external/` and `.external-staged`** are reserved at the session root (Air-offload delta2, lead ruling 2). `.external/` is the transport namespace of the carried inputs. finalize refuses either one (`reserved_transport_name`), and so do pack and unpack.
- **Byte-bound directory targets bind their directory entries**, empty ones included. The pack carries them (`external_directories`), and unpack recreates them append-only at their finalized real paths before it verifies (Air-offload delta2, lead ruling 1).

**1c. Pack the verified compressed copy: the window's ONE pack** (lead ruling 2026-11-08). The Air-offload tool consumes this pack; it does not pack again. The calibration ledger the window appended travels with it. `--finalized-manifest` is required: without it, pack refuses.

```sh
$RUN pack --session-root "$S" --out "$OUT/offload" --finalized-manifest "$OUT/finalized_manifest.json" \
          --level 3 --threads 4
```

- zstd level 3 with 4 threads, which are also the CLI defaults. They limit cool-down CPU and heat on the MBP.
- Measured: about 69 s for a 26.4 GB D window (`docs/ops/AIR-OFFLOAD.md` §8).
- If cool-down lengthens measurably, drop to `--level 1 --threads 2`.
- Do not copy anything else into `$OUT/offload/`: the offload tool sends the finalized manifest itself.
- **Pack before any harvest or desk** (RL-168 finding 3). The transport walks every entry under `$S`, including directories and literal links. It also carries every byte-bound external file and directory. The v4 CLI refuses an `archive`, `PILOT.json` or `desk.json` entry in either inventory. Pack and unpack enforce the same rule. Preserve the original tree if the check refuses.
- **The pack carries every byte-bound closure input** as an external (Air-offload S1-04): the ledger, external terminal evidence, byte-bound link targets and byte-bound ignored content. The Air copy therefore restores on its own, before the MBP copy is released.
  - Unpack refuses a pack that omits one.
  - Unpack places each carried input append-only at its finalized real path, then verifies the whole closure before publishing.
  - If that final verification refuses, the placed inputs stay: they are exactly the finalized bytes at the finalized paths.

Pack re-verifies the closure on the MBP (checkout identity, ledger and other closure bytes) before it writes anything.

**1d. Offload with the Air-offload tool** at cool-down start. This replaces the earlier separate transfer.

Before W1, both machines use the same reviewed successor revision. On the Air, install the gate from that
checkout and verify its installed hash against the reviewed `scripts/offload_window.py`, following
[AIR-OFFLOAD §3a](../../ops/AIR-OFFLOAD.md#3a-air-ed-once-sudo-about-10-min). On the MBP, set
`OFFLOAD_REPO` and `OFFLOAD_COMMIT` as in §0. Run this block on the MBP. Use the same function for
`triage` and `release` on every v4 attempt.

```sh
offload() (
    case "${OFFLOAD_REPO:-}" in
        /*) ;;
        *) echo 'Set OFFLOAD_REPO to the absolute reviewed checkout path' >&2; exit 2 ;;
    esac
    head=$(git -C "$OFFLOAD_REPO" rev-parse --verify HEAD) &&
        [ "$head" = "${OFFLOAD_COMMIT:-}" ] || {
        echo 'Offload checkout does not match the reviewed commit' >&2
        exit 2
    }
    checkout_status=$(git -C "$OFFLOAD_REPO" status --porcelain --untracked-files=all) &&
        [ -z "$checkout_status" ] || {
        echo 'Offload checkout must be clean' >&2
        exit 2
    }
    exec python3 -B "$OFFLOAD_REPO/scripts/offload_window.py" "$@"
)

offload run --state-root "$OFFLOAD_STATE" --window-id "$K" --record-root "$S" \
    --record-manifest "$OUT/finalized_manifest.json" --record-manifest-sha256 "$H" \
    --harvest-pack "$OUT/offload" --terminal "$TERMINAL" \
    --deadline-epoch "$PLANNED_DWELL_START_MINUS_120"
# exit 0 = verified on the Air; it prints the span. Without a planned dwell start, t_c + 900 - 120 is safe.
```

- `$TERMINAL` is the window's `result.json`. It must lie inside the finalized manifest's closure, as that runbook's §1a requires (for example `night/result.json`, relative to the record root).

- The tool checks the pack against digest `H` before sending anything. It transfers the payload, `MANIFEST.json` and the finalized manifest (as `record-manifest.bin`) to the Air store outside Git. The Air verifies every member there.
- Keep `$OFFLOAD_STATE/$K/timing/offload-span.json`, the state-wide activity receipts and the transfer diagnostics in private offload state. They contain sizes and timing.
- The transfer must finish before the dwell starts. Before the arm, run `offload triage --state-root "$OFFLOAD_STATE" --window-id "$K" --dwell-start-epoch "$PLANNED_DWELL_START"`. Use only its stdout JSON for the offload check in the quiet-start evidence. It carries `schema`, `window_id`, `quiet_start_state_ok`, `reasons`, `air_receipt` and `second_copy`. The last two keys are booleans.
- Keep the offload pack and MBP originals until the window's desk is final and its record is pushed (RL-168 finding 3). The offload tool also requires two verified copies. Pass the pushed records checkout, remote-tracking ref and latest index path from AIR-OFFLOAD §4 to enable deletion on `run` or `release`.

## 2. Air, during the MBP cool-down

**2a. Restore** at the same path, record-bound, **in place from the offload tool's verified copy** (`docs/ops/AIR-OFFLOAD.md` §1a). `H` is the digest from 1b. Both binding arguments are required:

```sh
$RUN unpack --offload "/Volumes/JW-EXT/jw-offload/inbox/$K" \
            --finalized-manifest "/Volumes/JW-EXT/jw-offload/inbox/$K/record-manifest.bin" \
            --finalized-sha256 "$H" --window-id "$K" --receipt-out "$OUT/unpack_receipt.json"
```

Nothing is published at `$S` until all of these hold:
- the chain `H` → finalized manifest → transport manifest → restored bytes;
- the Air's `M` identity equals the one in the finalized manifest;
- the closure bytes on the Air equal the MBP's;
- every external destination (the ledger) is one the finalized manifest names.

A payload member outside the manifest refuses before anything is written. Nothing is ever written through a restored link.

After the restore succeeds, `unpack` exclusively creates `$OUT/unpack_receipt.json` outside `$S` (RL-183b). Its four canonical JSON keys are `schema`, `window`, `plan_id` (from the restored `session_id`) and `finalized_manifest_sha256`. If writing the receipt fails after restore, clear the pre-desk restore and retry `unpack` from the verified pack. Use only the receipt written by `unpack`.

Before series release, the offload outputs that may enter Git are the `finalized_manifest` digest from §1b,
the offload `triage` decision from §1d, and `unpack_receipt.json` for either §3 or §4. Keep pack, transfer,
unpack and release diagnostics, transport receipts and the manifest body in private state. The digest in the
unpack receipt identifies the finalized manifest.

**2b. Run the light triage** and write the record source:

```sh
$RUN triage --session-root "$S" --window-id "$K" --out "$OUT/light_triage.json"
# add --ladder-recorded only when a U1-U3 failure's escalation step is already recorded for the next plan
```

**2c. Return** `light_triage.json` to the magistrate's desk repository by the same authenticated route.

## 3. Magistrate, the record step for window k (before the arm of k+1)

Record k is the index `records/$K/record.json` (schema `joulewise.align_v4.window_record.v1`), committed and pushed as today. The full field list is in `next_arm_packet.md` (Committed inputs). R17 changes only the following.

**Every record after R1 (RL-163 §1):** set `finalized_manifest` to the lowercase SHA-256 string `H`. Keep the canonical body out of Git until release, with one copy on the MBP and one beside the restored tree on the Air. Hold series-record commits until the desk-seal successor lands. At release, for each record after R1 compare the SHA-256 of the committed blob at `records/$K/evidence/finalized_manifest.json` in the release tree with `finalized_manifest` from that window's committed `record.json`. A missing or mismatched body stops release.

**Full desk NOT due** (the previous window is not W1, and the arm's artifact-set digest equals the last desk-passed one):
- `sources.light_triage` → `records/$K/evidence/light_triage.json`, the file from 2b, byte for byte.
- `sources.desk` → a placeholder that marks the desk as running off the MBP:

  ```sh
  $PY -c 'import json,sys; print(json.dumps({"plan_id": sys.argv[1], "status": "running_off_mbp"}, sort_keys=True))' \
      "$PLAN_ID" > "$DESK_REPO/records/$K/evidence/desk.json"
  ```
- Omit `sources.pilot` and `sources.exclusions` while the desk is running. The arm refuses a final-source set that still carries the running-desk placeholder.
- Series ledger: `last_passed_record` stays on the last record whose desk passed (see §4).

**Full desk DUE** (previous window W1, or code/config changed since the last desk-passed state): **do not arm on the light triage.**
- Wait for the Air's `desk` and `final` (§5).
- Commit record k with its own `sources.pilot` (`$S/PILOT.json`), `sources.desk` (`$S/desk.json`) and `sources.exclusions` (`$S/exclusions.json`, the guarded desk's committed source without the all-member `flag_counts`; PR #774 E2).
- Commit the receipt from 2a byte for byte as `sources.unpack_receipt` → `records/$K/evidence/unpack_receipt.json`. Its window, plan and verified digest must match record k. R1 is exempt. A zero-capture record stays final by light triage without a receipt, and any receipt supplied for that record must still match.
- These count as final only if `desk.harvest_status` is `ok` or `members_excluded`, and the desk's and PILOT's `plan_id` are this window's.
- A completed desk that did not pass is still final. It just is not a desk pass.
- Commit `sources.light_triage` (the file from 2b) in every record after R1, including W1. The final thermal adjudication must agree with the light triage on U1–U5 statuses and retain every excluded member and calibration exclusion from the light triage.

Then build the packet as today:

```sh
$PY $M/scripts/align_v4_next_arm_packet.py --repo "$DESK_REPO" \
  --record-commit "$RECORD_K_COMMIT" --record-path "records/$K/record.json" \
  --series-commit "$SERIES_COMMIT" --series-path series/state.json \
  --pushed-ref refs/remotes/origin/records --output "$OUT/next-arm.json"
```

- `checks.member_eligibility.basis` starts `R17 provisional`.
- `checks.full_desk_gate.status` is `deferred`.
- The last `calibration_windows` row is `provisional`.

## 4. Record k+1 carries k's final sources

When the Air's full desk for k has finished (§5), record **k+1** gets `previous_final`:

```json
"previous_final": {
  "record_sha256": "<sha256 of records/K/record.json, i.e. record k's index bytes>",
  "sources": {
    "pilot":      {"path": "records/K1/previous-final/pilot.json",      "sha256": "..."},
    "desk":       {"path": "records/K1/previous-final/desk.json",       "sha256": "..."},
    "exclusions": {"path": "records/K1/previous-final/exclusions.json", "sha256": "..."},
    "unpack_receipt": {"path": "records/K1/previous-final/unpack_receipt.json", "sha256": "..."}
  }
}
```

- The files are `$S/PILOT.json`, `$S/desk.json` and `$S/exclusions.json` from the Air desk on window k, byte for byte. Never commit `$S/archive/derived/exclusions.json`: it is restricted (PR #774 E2).
- If k's desk passed, the series ledger's `last_passed_record` becomes `{commit, path, sha256}` of record k plus `"final_record": {commit, path, sha256}` of record k+1.
- The same evidence rule as §3 applies: `previous_final` naming a running, faulted or other-plan desk does not make k final.
- Supply `previous_final` only for a provisional record k. A record already final from its own desk sources or from zero-capture light triage refuses a successor's `previous_final`.
- A captured k needs the receipt from its own restore. It rides in k+1 and is checked against k's window, plan and committed manifest digest. The three-source form can finalize an exempt record.
- If k's desk is not finished by record k+1, commit k+1 without `previous_final`. The arm of k+1's successor then refuses (§6) until a later record carries it.
- **R17's bound:** window k must be final before the arm of k+2. This holds for **every** window in the chain, test windows included. They still contribute zero calibration.

## Before the series release: standing lines (RL-162 sections 3 and 4; PR #774 re-attack 2)

- **Bundles of a v4 series window** are read only by the guarded desks (`align_v4_session.py desk`, the common desk on a v4 session, `align_v4_thermal_desk.py`) and the harvest-off pipeline (`align_v4_harvest_off.py`). No bundle-level tool or ad hoc reader is run on one before release. This replaces RL-149 §3 line 4 at the merge of PR #774. `align_v4_u3_export.py` refuses any bundle that is not a pilot or R1 slot-session bundle (RL-162 §3).
- **File sizes** under a series window's `runs/`, `reduced/` and `archive/withheld/` directories are restricted like their contents. No report, status line or custody summary prints them per member or per file before release. Tools may still read them (RL-162 §4).
- **Restricted like `archive/withheld/`:**
  - `reduced/`, written only under `archive/withheld/` before release.
  - The sweep directory with its `SWEEP.json`, its `wNN/export/` and its archives. It is written only under `archive/withheld/` before release (E3).
  - The desk harvest's export and stdout/stderr. The guarded desk writes these under `archive/withheld/` (PR #774 M1).
  - `archive/derived/exclusions.json`, which carries all-member `flag_counts`. Commit `$S/exclusions.json` instead (E2).
  - **`archive/sources/`** and its `SHA256SUMS`: the harvest's byte copy of every bundle, with file names that mark a deadman member. Deny it to every seat beside `runs/` (E4).
  - **`archive/harvest.json`**: the harvest's manifest. It holds the full `exclusions.json` digest, the all-member flag total and per-stage yields (PR #774 F4).
- **One guarded harvest desk at a time per session.** The desk holds an exclusive lock on the session directory from its rerun check to its last write. A second desk started meanwhile refuses at once and writes nothing (Sol audit #5).
- **A guarded v4 desk refuses a rerun** on a session that already holds `desk.json`, `PILOT.json`, `exclusions.json`, `archive/withheld/PILOT.full.json` or `archive/withheld/desk_seal_key.json`. It refuses before the harvest or any write. Re-run on a fresh session restore (PR #774 E6).
- **`archive/derived/`** (RL-163 §2): `flags.jsonl`, `b6-flags.jsonl`, `b6-acceptance.json` and `window_flags.json` are restricted like `archive/withheld/`, where they are. `exclusions.json` is restricted too, because of its all-member `flag_counts` (E2 above). `roster.json` is not restricted.
- **The finalized manifest** (RL-163 §1): the body and entry count stay restricted until release. The finalize command prints its digest. See §3 for the outstanding packet cutover.

## 5. Air, during window k+1: restore → harvest → desk → final → reduce

The Air must be otherwise quiet: no Sol seats; renice others. The desk-verdict child has a wall budget. A time-out requires a re-run on a fresh restore.

```sh
$RUN desk  --session-root "$S" --workers auto [--sweep "$S_SWEPT/archive/withheld/sweep/SWEEP.json"]   # harvest + full v4 desk; first, on a fresh restore
$RUN final --session-root "$S" --window-id "$K" --unpack-receipt "$OUT/unpack_receipt.json" --finalized-sha256 "$H"
$RUN reduce --session-root "$S" --out "$S/archive/withheld/reduced" --workers 2   # columnar PM + per-turn tables
```

- **`desk`** writes `$S/PILOT.json`, `$S/desk.json` and `$S/archive/`.
  - `--workers auto` uses min(free cores, (free memory − 4 GiB reserve) ÷ the per-worker peak).
  - **If not even one worker fits, it refuses: postpone the desk** until memory is free. It never launches over budget.
  - Pass the sweep receipt once it exists (§7). Without it the peak defaults to 8× the window's largest raw plist.
  - A sweep receipt is used only if it records its input size and is bound to the same harvest code (D6). That code identity is the source checkout behind the measurement view: its head, a clean tree, and a usable interpreter identity. A dirty or unidentified checkout falls back to 8×. Its peak scales up with this window's largest plist and never down. A receipt for other code, or with no binding, falls back to 8×. A receipt with a failed or nonpositive run refuses.
- **`final`** applies the same adjudication and receipt predicates as the packet builder. Its output includes the receipt SHA-256 when a receipt was checked. It refuses unless all of these hold:
  - the harvest completed (`harvest_status` `ok` or `members_excluded`), or the window has no capture at all;
  - PILOT.json shows a completed adjudication (`instrument_ok`/`instrument_incomplete`);
  - the desk and PILOT.json are this session's;
  - the exclusions agree.
  - a captured window after R1 has a canonical receipt for its window, plan and finalized manifest digest.
  - Supplemental captures count as captures here (D5). Its rows must be a subset of the light triage's provisional rows. If not, stop and escalate to the lead: the proof says this cannot happen.
- **`reduced/`** is outcome-bearing (energies) and is restricted like `withheld/`. Before release, `reduce` refuses an `--out` outside the session's `archive/withheld/` (PR #774 M4). Its `MANIFEST.json` is restricted with it: its per-member `raw_size` and `reduced_size` encode each member's sample count, so its elapsed time (PR #774 N6). The `reduce` command prints counts of members and files only. Each `<run_id>/turns.json` equals PILOT.json (`turn_table.equal_to_pilot`); check this before any analysis reads tables instead of bundles.
- Hand the three final files to the magistrate for record k+1 (§4).
- Prune the restored `$S` on the Air only after record k+1 (or k) with the final sources is pushed. The MBP originals follow the air-offload lane's retention rule.

## 6. What refuses, and when

| Where | Refusal | Meaning and action |
|---|---|---|
| `finalize-manifest`, `pack` | `terminal record absent` | Not terminal. Wait for B1 completion. |
| `finalize-manifest` | `not a clean, identified mirror source` | `M` is dirty, or has no head or `.venv`. Fix the checkout, then finalize. |
| `finalize-manifest` | `external closure ... not finite` / `over ... bytes` / `further link` / `points at a further link` / `cannot read directory` | A link leaves `$S` towards something large, linked or unreadable. Bind it through `M`, or escalate. |
| `finalize-manifest` | `reaches an undeclared ignored input` | A link into `M` reaches ignored content the declaration does not cover. Do not edit the declaration ad hoc: the N1 census decides (lead). |
| `unpack` | `declared input ... resolves to` / `external destination ... now resolves to` | The ledger's parent directories resolve differently on the Air (an alias changed). Fix the mirror path; nothing was written. |
| `unpack` | `mirror link ... selects` / `ignored mirror content ... differs` | A link into `M` now selects another file, or ignored content changed. Fix the mirror. |
| `pack`, `unpack` | `requires the record binding` | `--finalized-manifest` (and on unpack `--finalized-sha256`) missing. There is no unbound route. |
| `pack`, `unpack` | `external closure input differs` / `external link ... resolves differently` / `closure directory differs` | Bytes a link points at changed since finalize, or differ on the Air. Fix the mirror, or do not restore. |
| `unpack` | `restore namespace differs` / `external file is not bound` | The transport manifest was edited. Re-transfer. |
| `pack` | `packed tree differs from the finalized record manifest` | Something changed the session after finalize. Find it; do not repack over it. |
| `pack` | `unsupported file type` | A FIFO or device in the session. Investigate. |
| `unpack` | `measurement checkout mirror differs` | The Air checkout (head, clean incl. untracked, interpreter and packages) is not the one in the finalized manifest. Fix the mirror. |
| `unpack` | `committed digest` / `offload manifest differs` / `payload digest mismatch` / `restored tree differs` | The copy is not the finalized record. Re-transfer. |
| `unpack` | `already exists` / `differs from the recorded source root` | Byte identity needs the same, empty path. |
| `unpack` | `unpack receipt must be outside the finalized source root` / `unpack receipt destination already exists` | Choose a new receipt path outside the restored tree. If the restore finished before the write failed, clear the pre-desk restore and re-run `unpack` from the verified pack. |
| `unpack` | `append-only` | The Air ledger is not a prefix of the window's. Do not restore. Escalate. |
| `triage` | `light triage refused: ...` | Registration evidence (U3 bar, WP19) is missing. The full desk would refuse too. |
| `desk` (harvest) | exit 3 `NotReady chain_process_group_alive` | The MBP chain's pgid collides with an Air process (about 1%). Re-run. |
| `desk` | `postpone the desk: no harvest worker fits` | Free memory first, or wait. The desk was not launched. |
| `desk` | `sweep run failed` / `nonpositive or missing peak` | The sweep receipt is not a measurement. Re-run the sweep, or drop `--sweep`. |
| `final` | `needs a completed harvest` / `desk and PILOT.json of this session` | The desk did not finish its harvest, or the files are another session's. |
| `final`, packet / arm | `unpack receipt ...` | Supply the authentic receipt from 2a for the window being judged. Check its window and plan, and use that window's committed manifest digest. |
| packet / arm | `R17: final eligibility of K must be recorded before the arm of the window after next` | k is still provisional at the arm of k+2, or its final sources record no completed, plan-bound harvest. For a test window, `member_eligibility` fails. Commit `previous_final` (§4). |
| finalize / pack / unpack | `requires a pre-desk tree` / `offload cannot carry` | A desk artifact is in the transport tree or its byte-bound external closure. Preserve the source and report the refusal to the lead. |
| packet / arm | `member_eligibility` failed with no final sources | The full desk is due (after W1 or a code/config change). Wait for §5 and commit the final sources in record k. |
| packet / arm | `previous_final must name this record ...` | `record_sha256` or the source set is wrong. |
| packet / arm | `a finally excluded member of K is in the pool` | Correct `pool_members` in the series ledger. |
| packet / arm | `light triage source missing or for another window` | `light_triage.json` names another attempt id. Use `--window-id "$K"` exactly. |
| packet / arm | `committed desk provisional counts (series_desk_row) missing` | The light triage or PILOT lacks the series desk row. Re-run triage on the series session. |
| series binder | `R17: window k final eligibility must be recorded before the arm of k+2` | Same rule, applied to the series history. |
| `calibration_stop` | `pending_final_eligibility` | Eight counted windows with one still provisional. The test arm waits for the final row. |

## 7. Native `sweep` on the first real restored window (once)

Run it on the Air with the restored `$S`, during a window, with the Air otherwise quiet. It needs disk for 5 separate archives on top of the restore. The sources are cloned with `cp -c`, so mainly `withheld/` and `derived/`. Check `df` first: there is 49 GB free now, and a window is 18.6-26.4 GB.

```sh
$RUN sweep --session-root "$S" --out "$S/archive/withheld/sweep" --workers 2,4,6,8,10   # only AFTER this session's own desk and final; refused elsewhere before release (E3)
# SWEEP.json: per worker count: exit, wall_s, peak_child_rss_bytes (the per-worker peak); profile.jsonl per run
```

Then use it for every later desk by the **swept session's own path**: `--workers auto --sweep "$S_SWEPT/archive/withheld/sweep/SWEEP.json"`. **Never copy the receipt into a later session.** The guarded desk refuses a session that already has an `archive/` before its harvest, and so does the harvest (`archive_root_exists`). That would spend the window's one desk run (PR #774 F2). The whole sweep directory is restricted like `archive/withheld/` (PR #774 E3): its `wNN/export/` holds a non-claim per-run export and full archives.
- **Order on any session:** restore → `desk` → `final` → then, if wanted, `reduce` and `sweep`. Neither `reduce` nor `sweep` runs before that session's own desk.
- **Recovery after a faulted or partial desk** (`program_fault`, a killed harvest, or a refused rerun): restore the window afresh from its offload pack into a new session directory (§2, `unpack` against the committed finalized-manifest digest) and run the desk there once. A guarded desk never runs twice on one restore, and it says so when it refuses.
- Keep the pack and the MBP originals until the window's desk is final and its record is pushed. Retain the final withheld archive with its desk key until release so the committed exclusions binding can be verified.
- `SWEEP.json` (schema `harvest_sweep.v2`) records the swept window's largest plist and the harvest code identity.
- After a code change, re-run the sweep. Until then, the desk uses the 8× fallback.
- Record the knee (the fastest count whose peak fits) in RUN_STATE.
- Keep `SWEEP.json`, restricted like `withheld/` until the series release: its peaks and `largest_plist_bytes` are a maximum over the window's members, which encodes the longest member's duration (PR #774 N6). The `sweep` and `desk --workers auto` commands print worker counts and the sizing basis only.
- The sweep's five archives are engineering copies. Delete them after; they are never record sources.

**Optional native identity check (N2).** Make the pre-desk pack first. Run the MBP comparison harvest outside its packed session tree and byte-bound closure, then compare the two archives:

```sh
$PY -c 'import sys,json; from joulewise.align.apple.harvest_offload import archive_projection as p; \
a,b=p(sys.argv[1]),p(sys.argv[2]); print(json.dumps({"equal": a==b, "differ": sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))[:20]}))' \
  "$MBP_ARCHIVE" "$S/archive"
```

## 7a. Native checklist before the first armed window on this route

These are magistrate-owned native gates. None of them can be passed off the MBP or with synthetic data.

1. **N1 census of ignored inputs (lead ruling, R17 delta D3).** Required before the first real `finalize-manifest` can pass. Git identity does not cover ignored checkout content, so every ignored file a real harvest reads must be a declared input.
   - **Run** the native smoke's N1 profile on the MBP: a real finalize → pack → Air restore → harvest → desk. Record every ignored path under `M` that the harvest and desk open, for example with `fs_usage -w -f filesys` filtered to `M`, or the stage profile plus an audit hook.
   - **Compare** the list with `configs/align/v4/harvest_off_ignored_inputs.json`:
     - `identity_bound` (`.venv/`): covered by the interpreter and package identity.
     - `regenerated`: caches that are never read as inputs.
     - `declared_directories` (`runs/`): directories whose consumed files are exactly the declared inputs.
   - **Declare each consumed ignored file** as a finalize input. Today that is only the calibration ledger, which comes from the plan's `ledger_path`. Any other file needs a reviewed code change to `_ledger_input`'s declared set, never an ad hoc CLI flag. Add its directory to `declared_directories` if it is not there.
   - **An ignored path that is linked but not consumed** goes under `regenerated` only if it really is a cache. Otherwise keep the dependency out of the measurement view.
   - **Commit the declaration change** and record the census disposition in RUN_STATE. Keep the native census receipt with its input paths in private state. Until then, a session whose links reach any other ignored content refuses at finalize, fail closed: `reaches an undeclared ignored input`.
   - Re-run the census after any change to the measurement view, the harvest or the desk.
2. **Time the first native finalize** (`finalize-manifest`, including the per-link `git ls-files` and closure hashing). Then time pack and the Air restore.
3. **N2:** archive identity between the MBP and the Air, §7.
4. **The native sweep:** the knee and per-worker RSS on a representative session, §7.
5. **Quiet boundary:** check the arm's dwell record on a real arm, §8.
   - `quiet_dwell.start_ns` follows every arm-side write.
   - `installer_end_ns` minus `start_ns` is the post-stamp installer interval. It is disclosed, not trimmed.

## 8. Arm-side notes

- **Light triage `thermal_escalation`** accepts `pass`, `inconclusive` and `fail` for U1–U3. A `fail` alone owes the registered consequence. The check reads `status: pass` when no U1–U3 failed or when `--ladder-recorded` records the required step (RL-20 V4-05).
- **The arm's Git checks and the frozen-series binding** finish before the meter probe and before `quiet_dwell.start_ns` is recorded. The arm record says so in `quiet_dwell.git_and_series_binding_before_dwell` (R17 review F7).
- **Lead ruling on R17 review open item 5:** the arm record write (`staging/v4-arm-NNN.json`), the powermode check, the W1 disk gate's reads and `disk_usage`, the `session.json` write and `staging/w1_disk_gate.json` now all run BEFORE the dwell stamp. A failing powermode check or disk gate is now recorded in the arm record as a refusal reason.
- The stamp is the arm's last step. After it come only:
  1. the in-memory probe-before-dwell order;
  2. one write of that single dwell value, `staging/v4-arm-NNN.dwell.json` (`quiet_dwell.start_ns`, `meter_probe_before_dwell`, final `admitted`);
  3. the installer handoff, or the refusal;
  4. when the installer's launchctl calls return (or it raises), the same dwell record is rewritten once with `quiet_dwell.installer_end_ns` (the same monotonic clock) and `installer_outcome`. This is a lead ruling: analysis discloses the post-stamp installer interval, and a later rule may trim it.
- The arm record's `quiet_dwell` names that file and carries `start_ns: null`. Read the dwell from the `.dwell.json` file.
- Witness: `tests.align.test_v4_next_arm_packet.ArmOrderWitness`.

## 9. Accepted disclosure: battery streak exposure (R17)

For a provisional record, the arm's `battery_window` row reads `v4_B_bar` from the light triage, that is, the desk's own battery join without the harvest's battery codes.
- A harvest-only `battery.member_span` (from the harvest's registered-threshold join) can turn that bar false once the final desk lands.
- The k+2 final then recounts the non-passing streak.
- Under ruling 9 a first non-pass resumes automatically anyway. So the exposure is **at most one window** of a battery streak counted late.
- The lead accepted this as disclosed (R17 follow-up).
