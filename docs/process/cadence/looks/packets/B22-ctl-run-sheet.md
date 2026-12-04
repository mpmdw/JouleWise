# B22. `lm-ctl-01`: ctl's row on main, stage 1, the reservation and the one run

**Binds:** RL-197 §1 steps 12-17 (RLD:23869-23874). RL-197 §2-§3: the look waits for the read and runs once, the
`ctl01_withheld` gate on the reservation, the five-field `PUBLIC.json`, the closed private files, and the failure
rule (RLD:23893-23907). RL-197's register rows 1-2 and amendments (RLD:23944-23955). RL-230 §6.2 rows 16-23
(RLD:28907-28914), §6.3 item 5, which closes the DC route if all twelve certificates read `ok` (RLD:28935), and
§6.5, never cut (RLD:28943-28952). RL-202 §1.6 and §2 (RLD:25253-25273). RL-220 B.2's hold (RLD:26820). RL-190
§3.10's bytes part (RLD:22531-22533). RL-230 §3.4 items 1, 2, 5 and 6 (RLD:28695-28700).

Commands are `main`'s at `1e77a4f71` (`scripts/cadence_controls_run.py`, `joulewise/cadence_looks/controls_*.py`).
Re-read them at the registered head (packet rule 5). The launcher runs only under `python3 -I -B`, from the
registered checkout itself (it takes no `--repo`), with `origin/main` equal to `ls-remote` `main`. Every step runs
detached, outside any seat, on the bound host (RLD:28952).

## 1. Preconditions: each is a check with a source, ticked in the lead's GO line

| # | Check | Source | Cite | ✓ |
|---|---|---|---|---|
| 1 | `lm-inst-01`'s `PUBLIC.json` is on `main` with its ON-MAIN notice (A14 §3.2). That is publication, checked right after it; ctl does not wait for the instrument's cutoff, which is decided once after it, for B23 only (A14 §3.3) | A14 | RLD:23893, 23947, 22466 | ⟨⟩ |
| 2 | Chair ruling 2 (A15+B21) is on the audit branch. Section I is the freezing line, and Section II is the bytes ruling with its stanza. If ctl was late, Section II is its own ruling (A15-B21 §0) | A15-B21 | RLD:22531, 28934 | ⟨RL-id(s)⟩ |
| 3 | **Both instrument hashes:** the ctl manifest pins `hold` and `edges`, and those sha256 equal the freezing line's two hashes | manifest `pins.hold`, `pins.edges`; Section I | RLD:22484, 23947 | ⟨⟩ |
| 4 | **Certificate agreement:** twelve private DC-in certificates built from the receipt-hashed bytes. Their codes: ⟨12 `ok`⟩ or ⟨list⟩. All `ok` means the route is closed: no `dc_disposition` event and no `disposition.json` (preflight refuses either). Otherwise RL-202 §2.2 reopens whole | Section II counts | RLD:25256-25258, 25265-25270, 28935 | ⟨⟩ |
| 5 | The hold-reason list (`lm-ctl-01.hold-reasons.v1.json`, or the instrument's closed enum) has the sha256 cited in Section II | Section II | RLD:25277-25281, 28911 | ⟨⟩ |
| 6 | **No `ctl01_withheld` event** for ctl in `LOOKS.json`. The instrument observations' `withheld_reason` must be none, and preflight checks it again | ledger; Section I | RLD:22522, 23895, 23907 | ⟨⟩ |
| 7 | ctl's row is on `main` (`status` `registered`; keys `look_id`, `manifest_path` `docs/process/cadence/looks/lm-ctl-01.json`, `sha256`), in the same PR as the two schemas and the `controls` route row | ledger | RLD:23869, 28908 | ⟨commit⟩ |
| 8 | Step 18's executing audit by a top-tier seat that built none of it is merged. Then two separate comparisons, since the receipt's hash is not a kernel hash. **(a) The receipt:** exactly one `byte_pass` event for this look and manifest, and its `receipt_sha256` equals the sha256 of `lm-ctl-01.byte-pass.json` as committed at that event's revision. **(b) The kernel:** the manifest's `pins` for each of `KERNEL_ROLES` equal `controls_book.AUDITED_KERNEL`, the kernel the audit names, and the receipt's `kernel_sha256` map equals the same tuple. `validate-final` runs both (`controls_book._verify_byte_pass`); tick each from its own source | ledger `byte_pass`; the committed receipt; manifest `pins`; audit report | RLD:23870, 28909 | ⟨(a) ⟨receipt sha256⟩; (b) ⟨kernel tuple as the audit names it⟩⟩ |
| 9 | The seven gate events are on `main` in order, one revision each: `pilot_close`, `pilot_hand_read`, `remainder_close`, `disclosure`, `split_hand_read`, `instrument_read`, `freezing_line`. Their sha256 equal the private bindings' `gates` | ledger | `controls_book.GATE_KINDS` | ⟨⟩ |
| 10 | **Freeze 2 is current**, and RL-220 B.2's hold is met: no freeze-2 read runs on a `main` that holds ctl's row until the successor reader is audited | RS⟨audit item⟩ | RLD:26820, 28645 | ⟨⟩ |
| 11 | **Bound host:** the manifest's `execution.host` equals this machine's `hostname` and `execution.uid` equals the run user's. The private bindings file has the manifest's `bindings_sha256` | the run's own check | `controls_run._binding` | ⟨⟩ |
| 12 | The kit's four values are as issued: doses 128, 256, 512 (two legs each), recovery 600 s, gap 60 s, prefill 2,000 | issued kit | RLD:23882-23885, 23946 | ⟨⟩ |
| 13 | The RS712 count of ctl's `clock_anchor.status` is posted (Section II carries it) | RS⟨n⟩ | RLD:29307 | ⟨⟩ |
| 14 | **ctl's own controlling cutoff** is on `main` before ctl's reservation (RLD:28695). RS713 names 2026-12-14 23:59:59 PST. Ed's words in RUN_STATE may move it for `lm-ctl-01` only while ctl's reservation is not made, even after the instrument's is (RLD:28699, 28700). The controlling item is the last such one before ctl's reservation | RUN_STATE | RLD:28695, 28699 | ⟨item, deadline UTC⟩ |

## 2. Run order

```sh
cd ⟨registered checkout⟩ && git fetch origin   # HEAD = origin/main = ls-remote main
python3 -I -B scripts/cadence_controls_run.py status;          echo "exit $?"   # 0: fresh, unspent
python3 -I -B scripts/cadence_controls_run.py validate-final;  echo "exit $?"   # 0: every pre-read gate, nothing written
python3 -I -B scripts/cadence_controls_run.py stage1;          echo "exit $?"   # writes the private stage1.json, inputs.v1.json, certificates/
```

Then the lead commits ctl's `stage1` event on `main`: `{"kind": "stage1", "look_id": "lm-ctl-01",
"manifest_sha256": ⟨⟩, "stage1_sha256": ⟨⟩, "n_legs": ⟨0-12⟩}`. The committed stage-1 snapshot the run needs sits
in the private root as the admitted run book names it (`stage1.committed.json` at `1e77a4f71`). Then:

```sh
python3 -I -B scripts/cadence_controls_run.py preflight;  echo "exit $?"   # 0: ready; nothing reserved
# GO line (§4) on main, then:
python3 -I -B scripts/cadence_controls_run.py stage2;     echo "exit $?"
```

| Exit | stderr | Meaning | Notice |
|---|---|---|---|
| 0 | none | `status` or `validate-final` or `preflight`: passed. `stage1`: written. `stage2`: `PUBLIC.json` published | stage2 → publish (§5.1) |
| 2 | `REFUSE PREFLIGHT <TOKEN>`, where the token is one of `FREEZE`, `LAYOUT`, `INPUT_BINDING`, `INPUT_CHANNELS`, `INSTRUMENT_HOLD_BINDING`, `PUBLIC_LINK`, `ROSTER_IDENTIFIER` or `CLAIM_SETUP`; or `REFUSE BUSY`; or `REFUSE controls look before read` | Refused before the claim or before the first read. Nothing spent | Refused (§6.2) |
| 3 | `REFUSE SPENT` | A `first_ctl_read` or `published` event exists, or a valid read-started marker exists. **Every operation prints this after a successful run too.** Exit 3 says the id is used, not how | Classify it first (§6.1): published, failed or uncertain |
| 4 | `REFUSE HALF_MADE` | A reservation directory, marker, `PUBLIC.json` or `reserved` event exists without a matching marker | Half-made (§6.3). It goes to the chair, and nothing is cleaned |
| 1 | `stage2_error` then a type name | Failed after the first read. **Spent**, and no `PUBLIC.json` (RLD:23906) | Failed (§6.1 b) |
| none | — | A crash or power loss after the claim | Spent until the chair rules (RLD:19066) | Uncertain (§6.1 c) |

## 3. RL-202's DC route, checked in this order before the GO line

1. Twelve certificates, one per leg. The codes come from Section II's counts and never from per-leg values.
2. All `ok`: route closed (RLD:28935). Confirm no `dc_disposition` event and that `validate-final` exits 0.
3. Any code other than `ok`: if it is `ambiguous_overlap` or `boot_mismatch`, hold and send it to the chair
   (RLD:25268). If it is eligible, the chair's private disposition file and its `dc_disposition` event come
   before stage 1 (`controls_run._disposition`). The limit is fewer than four admitted hidden legs over three dose
   levels: hold, and it goes to Ed (RLD:25270).

## 4. The typed go/no-go line (the lead posts it as the item that starts ctl's stage 2)

```text
GO lm-ctl-01 stage2 · manifest ⟨sha256⟩ registered at ⟨commit⟩ · instrument PUBLIC.json ⟨sha256⟩ on main, ON-MAIN ⟨item⟩ · hold.json ⟨sha256⟩ and edges.json ⟨sha256⟩ = freezing line RL-⟨id⟩ = manifest pins · bytes ruling RL-⟨id⟩ with stanza · certificates 12, ⟨12 ok: DC route closed / codes ⟨…⟩ with disposition ⟨sha256⟩⟩ · hold-reason list ⟨sha256⟩ · no ctl01_withheld · byte_pass ⟨receipt sha256⟩; step-18 audit ⟨PR⟩ · gate events 7/7 · freeze 2 current, RL-220 B.2 met ⟨item⟩ · stage1 event ⟨stage1 sha256⟩ n_legs ⟨⟩ at ⟨commit⟩ · preflight exit 0 at ⟨PST⟩ · host = execution.host, uid = execution.uid · cutoff for lm-ctl-01: ⟨controlling item, §1 row 14⟩ ⟨deadline PST⟩ = ⟨deadline UTC⟩ · main ⟨sha⟩ = ls-remote
```

```text
NO-GO lm-ctl-01 stage2 · ⟨failed row of §1, or the preflight token⟩ · held · to ⟨owner⟩ by ⟨deadline⟩ · ⟨if a ctl01_withheld reason applies: the event with the first reason in the order no_dc_in_floor, no_prefill_size, dose_under_floor_at_k2 (RLD:23907), and the row returns to the chair⟩
```

## 5. Publish, on-main and as-of-cutoff notices (ctl)

As for the instrument (A14 §3): publication is checked at once, and in or out at ctl's own controlling cutoff is
decided once, after it, for B23 and the paper only (RLD:28695-28700). So ctl can run and publish before the cutoff.

### 5.1 Publish

Commit the `published` event and, alone, the exact `PUBLIC.json` on `main` at `public/lm-ctl-01/PUBLIC.json`, the
path `cutoff_state.py` fixes for ctl. If the registered manifest's public layout names another repository path,
that path is changed in the tool by a reviewed PR before ctl's deadline, or the decision is `NO DECISION`.

```text
PUBLISHED lm-ctl-01 · stage2 exit 0 at ⟨PST⟩ on the bound host · PUBLIC.json sha256 ⟨⟩ · fields: look_id lm-ctl-01, manifest_sha256 ⟨⟩, commit ⟨⟩, stage1_sha256 ⟨⟩, n_legs ⟨⟩ · `published` event committed on main ⟨commit⟩ · PUBLIC.json committed on main as public/lm-ctl-01/PUBLIC.json in ⟨commit⟩ · private: RESTRICTED/controls.json, stdout, stderr (closed list; not listed by any seat)
```

`PUBLIC.json` is exactly the five fields of RL-197 §3 item 2 (RLD:23904; `lm-ctl-01.output.schema.json`). The
qualifier word and every number stay private until chair ruling 3 (B23).

### 5.2 On-main notice, right after the publish commits

The ledger at `origin/main` holds the `published` event for this manifest and stage 1. Then:

```sh
git fetch origin main
TIP=$(git ls-remote origin refs/heads/main | cut -f1)
python3 -I -B docs/process/cadence/looks/packets/cutoff_state.py on-main --look lm-ctl-01 \
  --sha256 ⟨published sha256⟩ --tip "$TIP" --repo "$PWD"; echo "exit $?"
# 0 ON MAIN; 1 NOT ON MAIN (absent: commit it, then check again); 4 NO DECISION (fetch again, or to the lead)
```

```text
ON-MAIN NOTICE lm-ctl-01 · "⟨the tool's ON MAIN line verbatim⟩" · published event at ⟨commit⟩ · publish commit ⟨commit⟩ · not a cutoff decision
```

### 5.3 As of ctl's cutoff: B23 §1

After ctl's controlling deadline (§1 row 14), the lead runs B23 §1: one capture taken after the later of the two
looks' deadlines, and `cutoff_state.py decide` for each look from it. For ctl:

```sh
python3 -I -B docs/process/cadence/looks/packets/cutoff_state.py decide --look lm-ctl-01 \
  --deadline ⟨ctl's controlling deadline, UTC (§1 row 14)⟩ --capture ⟨B23 §1's capture⟩ --repo "$PWD" \
  --sha256 ⟨published sha256⟩ --published-in ⟨publish commit of §5.2⟩; echo "exit $?"
# 0 IN, 1 OUT, 4 NO DECISION (to the chair; nothing is decided). --absent in place of the last two for a ctl
# that never published (withheld, spent or not run).
```

```text
AS OF CUTOFF lm-ctl-01 · "⟨the tool's IN / OUT line verbatim⟩" · controlling cutoff ⟨item⟩ ⟨deadline UTC⟩ = ⟨PST⟩ · capture ⟨path⟩ · decided by date only (RLD:28696) · feeds B23 and the paper only
```

## 6. Spent, refused and half-made notices

### 6.1 A used id: published, failed or uncertain (exit 1, exit 3, or no exit)

The id is never reused and nothing is retried, whichever branch applies (RLD:23906, 19066). Exit 3 alone does not
pick the branch. The lead classifies it from the ledger on `origin/main`, the public path, and what stage 2
printed, and posts exactly one of these:

**(a) Already published.** There is a `published` event for this manifest and stage 1, and `PUBLIC.json` with the
published sha256 is on `main`. This is the normal state after §5.1. Exit 3 here is expected, and no new notice is
posted. The PUBLISHED and ON-MAIN notices stand. In or out at the cutoff is B23 §1's, after the deadline.

**(b) Failed read.** Stage 2 exited 1 with `stage2_error`. Or the ledger holds `first_ctl_read` with no `published`
event, and no `PUBLIC.json` exists for ctl, on `main` or at the public path:

```text
SPENT lm-ctl-01 · failed read: ⟨exit 1 "stage2_error" ⟨TypeName⟩ / exit 3 with first_ctl_read and no published event⟩ at ⟨PST⟩ · no PUBLIC.json on main or at the public path · the reservation stays in place and the id is not reused (RLD:23906, 19066) · to the research lead · Paper 1: B23's failed-read branch for ctl
```

**(c) Uncertain.** Any other combination: no exit code, a crash or power loss after the claim, a read-started marker
with no event, a `published` event without the file on `main`, or a file without the event:

```text
SPENT-UNCERTAIN lm-ctl-01 · observed: ⟨exit code or none; events present; marker present; PUBLIC.json present where⟩ at ⟨PST⟩ · nothing removed or renamed, no retry · to the chair, who rules what happened before Paper 1 takes a branch (RLD:19066)
```

### 6.2 Refused (exit 2)

```text
REFUSED lm-ctl-01 ⟨operation⟩ · line "⟨REFUSE …⟩ verbatim" · nothing reserved · cause owner ⟨lead / builder / research lead⟩ by ⟨deadline⟩ · restart from ⟨status / validate-final⟩ once fixed; a code change needs its audit (RLD:28909)
```

A refusal for `INSTRUMENT_HOLD_BINDING` means an unknown hold reason. It spends nothing and goes to the chair with
the list's sha256 (RLD:25281).

### 6.3 Half-made (exit 4)

```text
HALF-MADE lm-ctl-01 · "REFUSE HALF_MADE" at ⟨PST⟩ · nothing removed or renamed · to the research lead, who rules whether the id is spent
```
