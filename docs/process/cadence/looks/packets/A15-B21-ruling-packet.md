# A15 + B21. Chair ruling 2: the instrument's freezing line (Section I) and ctl's bytes (Section II)

**Binds:** RL-230 §6.3 item 4: one ruling at the instrument read carries the public figures, what the dose rule
would have set, both hashes and the control's bytes approval with its stanza, if steps 16-20 are complete; if
the control's pieces are late, the ruling splits in two and the date moves (RLD:28934). RL-190 §3.7, the freezing
line, what is public and what is private (RLD:22477-22487). RL-190 §3.9's null cases and `ctl01_withheld`
(RLD:22513-22522). RL-190 §3.10, design and bytes (RLD:22526-22533). RL-197 §2-§3 (RLD:23887-23908) and register row 1
(RLD:23946). RL-187 §3.7's rules (RLD:21797-21802). RL-234 §8's lag caption (RLD:29303) and the ctl anchor count
(RLD:29307). RL-202 §1.6, §2 and §3 (RLD:25253-25281). RL-230 §6.3 item 5 (RLD:28935). RL-179 rows 26 and 28
(RLD:18933, 18935). RL-194b (RLD:23382). RL-244 §A guard 2 (RLD:29980).

**One ruling, two sections.** Each section stands alone, so that the split variant (§0.2) needs no rewriting. Section I
is filled from the chair's one restricted read of `lm-inst-01`. Section II is filled from committed bytes only: it
needs no energy, and it stays **UNSIGNED** text until ctl's final manifest is committed on `main`.

## 0. Before the ruling

### 0.1 Preconditions for the chair's read

- [ ] `lm-inst-01`'s `PUBLIC.json` is on `main`, with A14 §3.2's ON-MAIN notice: ⟨item⟩. That notice is checked
      right after publication and binds the public SHA-256, Git blob and publication commit.
      B23 §1 handles first-print inclusion after the shared cutoff.
- [ ] Freeze 2 is in effect (RS614), so the cold pass's stanza is now effective (RLD:22466).
- [ ] `n_interval_ledger_mismatch` = ⟨⟩. If it is above zero, the chair rules on it first: no number from the look
      is used until then (RLD:23382).
- [ ] The read is once. It is the chair's own, of `RESTRICTED/hold.json`, `turn.json`, `gain.json` and `edges.json`
      under the cold pass's stanza (RLD:18935). No seat lists, copies or summarises them.

### 0.2 Which form the ruling takes

| Steps 16-20 (B16-B20) at the instrument read | Form |
|---|---|
| Complete: ctl's manifest is committed and the step-18 audit is merged | **One ruling**, Sections I and II, with ctl's stanza (RLD:28934) |
| Not complete | **Ruling 2a**, Section I alone, now. **Ruling 2b**, Section II alone, when they complete. The B23 ruling schedule moves (RLD:28934). The cutoff is governed by RL-244 §B.1. Section II's text is unchanged except for its header |
| `ctl01_withheld` applies (§I.6) | Section I with the withheld event. **No Section II**, and the control is not read (RLD:23895) |

## Section I. The freezing line for `lm-inst-01`

The skeleton below is the public line. Each ⟨⟩ is filled by the chair from the read, in the formats of RL-230 §3.5
(RLD:28727). Nothing else from the read is written anywhere: no per-leg value, and no leg id beside a value
(RLD:22481).

### I.1 Kit values, fixed before the read (RLD:23882-23885, 23946)

The kit was issued with fixed values, and they stay fixed (RLD:23946, 23951-23954). The third column below is the
counterfactual: what RL-187 §3.7's rule would have set from this read. Fill it by the operative table itself, not
by a summary of it. It is RL-187 §3.7, verbatim:

<!-- verbatim RLD:21797-21802 begin -->
| Value | Rule, fixed now |
|---|---|
| The three hidden doses | 128, 256, 512 unless 128 is under the floor on both the GPU rail and DC-in (RLD:21342). **"Under the floor" on a channel** means 128 is less than the median, over qualified legs with a value, of the 10 s floor in tokens (`gain.json`, IN:53; RLD:19426). **If raised,** the doses are 2ᵏ × (128, 256, 512) for the smallest k in {1, 2} at which the lowest dose is not under on at least one of the two channels. If k = 2 fails, no kit is issued and it returns to me |
| Recovery seconds | Five times the return time, within [120, 600] (RLD:21343). **The return time** is the largest over qualified legs and the three channels. A value censored as "under" a bound counts as the bound. A leg that never returns in its stream sets 600 |
| Split gap | 10 s if at least five times the decode-end lag, else five times the lag rounded up (RLD:21357). **The lag** is the largest over qualified legs. **If any is "over 1 s",** the gap is the larger of 10 s and the return time above rounded up, and at most 60 s |
| Prefill size | 2,000 if the stage-1 roster holds qualified legs at 2,000; else the nearest size it does hold. The candidate's roster has 256, 2,000 and 19,458 (IN:57) |
<!-- verbatim end -->

| Value | As issued | What the rule above, applied to this read, would have set: fill each with its deciding condition |
|---|---|---|
| Hidden doses | 128, 256, 512, two legs each | ⟨Under the floor on the GPU rail: yes/no. On DC-in: yes/no. A channel with no floor is not under (RLD:22515). Raised only if under on **both**. If raised: the smallest k in {1, 2} at which 2ᵏ × 128 is not under on at least one channel, giving 2ᵏ × (128, 256, 512). If k = 2 fails: `dose_under_floor_at_k2` (I.6)⟩ |
| Recovery | 600 s | ⟨The return time: the largest over qualified legs and the three channels, an "under" bound counting as the bound, 600 for a leg that never returns. Then 5 × that, held within [120, 600] s⟩ |
| Split gap | 60 s | ⟨The lag: the largest over qualified legs. If no lag is "over 1 s": 10 s when 10 ≥ 5 × lag, else 5 × lag rounded up. If any is "over 1 s": the larger of 10 s and the return time rounded up, at most 60 s⟩ |
| Prefill | 2,000 | ⟨2,000 if the stage-1 roster holds qualified legs at 2,000. Else the nearest size it does hold, and the print carries `prefill_unmatched` (RLD:23884). None held: `no_prefill_size` (I.6)⟩ |

The kit is not changed by the third column. No leg is re-run or replaced (RLD:23888). If the dose rule would have
raised the doses, B23 adds S-5's under-floor sentence, and whether six more hidden legs run comes back to the
chair (RLD:23889-23891).

### I.2 The read's figures (RLD:22482-22483)

| Figure | Value, at the print's stated resolution | Contributors |
|---|---|---|
| Median 10 s floor in tokens, GPU rail | ⟨⟩ | ⟨n legs⟩ |
| Median 10 s floor in tokens, DC-in | ⟨⟩ | ⟨n legs⟩ |
| Largest return time | ⟨value, or "under b", or "not returned"⟩ | ⟨n legs and channels⟩; ⟨listed legs/channels whose hold gave no threshold, by count⟩ (RLD:22508) |
| Largest decode-end lag | ⟨value or censored form⟩ | ⟨n legs⟩ |

**The lag caption (RL-234 §8, RLD:29303).** Tick one before the line is signed:

- [ ] Every contributing leg's anchor is `bounded`. The lag prints plainly.
- [ ] Some contributing leg's anchor is not `bounded`. **Either** the lag prints with its placement method beside
      it: "⟨lag⟩ (rail trace placed by ⟨method⟩)". **Or** it is withheld:
      "withheld: the rail trace's placement is not bounded for ⟨n⟩ contributing legs".
      The choice does not depend on the lag's value. Both quoted forms are this packet's template wording:
      RLD:29303 fixes the choice and its reason, not these words.

### I.3 Null cases (RL-190 §3.9, RLD:22513-22522)

| What the read lacks | The line says |
|---|---|
| A floor on one of the GPU rail and DC-in | ⟨channel⟩ floor: not available (⟨reason⟩). Doses stay 128, 256, 512 |
| Any usable DC-in floor: no qualified leg has one | `ctl01_withheld` `no_dc_in_floor` (I.6) |
| Any return time | Recovery is 600 s |
| Any decode-end lag | The "over 1 s" branch of the gap rule |
| A qualified prefill size | `ctl01_withheld` `no_prefill_size` (I.6) |
| The rail sum, by a `rail_manifest` mismatch | That the rail sum was absent (RLD:22520 fixes the content; the words are the chair's). The rail-sum prints are null and go to the chair. The line is not held |

Null reasons are the enum of the instrument's pinned restricted schema, plus `no_matched_floor` (RLD:23908, 25277).

### I.4 Hashes and the rehearsal-energy line

- `hold.json` sha256 ⟨64 hex⟩ and `edges.json` sha256 ⟨64 hex⟩ (RLD:22484). These two are the values ctl's manifest
  pins as `hold` and `edges` (Section II, II.3).
- **RL-169's rehearsal-energy line** (RLD:22486). That ruling line fixes its content, which is the date, the
  executor's commit, the final manifest's sha256 and `PUBLIC.json`'s sha256. The packet's template wording is
  "Rehearsal energy for `lm-inst-01`: ⟨date⟩, executor ⟨commit⟩, final manifest ⟨sha256⟩, `PUBLIC.json` ⟨sha256⟩."
  It carries no value.
- **The deviation log** (`lm-inst-01-DEVIATIONS.md`, ⟨sha256⟩) carries RL-234 §8's five rows (RLD:29296-29301) and
  the piece-1 section unchanged. The read adds no row.

### I.5 The freezing line, as it goes on the audit branch

```text
FREEZING LINE lm-inst-01 (RL-190 section 3.7; RL-230 section 6.3 item 4). Read once by the research lead under RL-⟨cold id⟩'s stanza, ⟨date⟩.
Kit as issued: doses 128, 256, 512; recovery 600 s; gap 60 s; prefill 2,000. The rule would have set: doses ⟨⟩; recovery ⟨⟩; gap ⟨⟩; prefill ⟨⟩.
Median 10 s floor in tokens: GPU rail ⟨⟩ (⟨n⟩ legs), DC-in ⟨⟩ (⟨n⟩ legs). Largest return time ⟨⟩ (⟨n⟩). Largest decode-end lag ⟨⟩ (⟨n⟩)⟨ caption per I.2⟩.
⟨Null lines per I.3, or "No null case."⟩
hold.json sha256 ⟨⟩. edges.json sha256 ⟨⟩.
Rehearsal energy: ⟨date⟩, executor ⟨commit⟩, manifest ⟨sha256⟩, PUBLIC.json ⟨sha256⟩.
n_interval_ledger_mismatch ⟨0, or "⟨n⟩, ruled in ⟨cite⟩"⟩.
```

### I.6 The `ctl01_withheld` variant (RLD:22522, 23895, 23907)

If a "no kit" case of I.3 applies, or the dose rule fails at k = 2:

- **One** ledger event, `{"kind": "ctl01_withheld", "look_id": "lm-ctl-01", "reason": ⟨reason⟩}`, with no value
  key (`controls_book._event`).
- When more than one reason applies, use the **first** in this order: `no_dc_in_floor`, `no_prefill_size`,
  `dose_under_floor_at_k2`.
- The row returns to the chair. No measured leg is discarded (RLD:23895). There is no ctl reservation (B22 §1 row 6).
  B23 uses S-7's withheld form.

### I.7 Public items after Section I (and nothing else)

The four kit values and the rule's results. The four figures and their contributor counts. The null lines. The two
hashes. The rehearsal-energy line. The interval-ledger count. Per RL-230 §3.5, L1-L4 are named only by chair ruling
3 (B23).

## Section II. ctl's bytes (RL-190 §3.10's bytes part, RLD:22531)

Status: ⟨UNSIGNED until ctl's final manifest is committed on `main` / SIGNED⟩. Fill from committed bytes only, and
open no ctl energy (RLD:22531, 23897).

### II.1 The exact manifest

```sh
git fetch origin && git show ⟨registration commit⟩:docs/process/cadence/looks/lm-ctl-01.json | shasum -a 256
# = the LOOKS.json row's sha256 at origin/main = ls-remote main
```

| Binding | Value |
|---|---|
| ctl manifest sha256, and its registration commit | ⟨64 hex⟩ at ⟨commit⟩ |
| `status` `registered`; `manifest_path` `docs/process/cadence/looks/lm-ctl-01.json` | ⟨✓⟩ |
| Stage-1 schema, output schema (five fields, RLD:23904), restricted schema (`controls.json`, RLD:23905), inputs schema | ⟨four sha256⟩ |
| The closed `controls` route row, in the same PR (RLD:23869) | ⟨PR, commit⟩ |
| Code pins: the print code, the reader, the launcher (`print_code/launcher`), the source index (`execution.sources_sha256`), and the audited kernel | ⟨role: sha256, each⟩ |

### II.2 The audit and the hand vectors

| Binding | Value | Cite |
|---|---|---|
| Step 18's executing audit by a top-tier seat that built none of it; merged | ⟨PR⟩, report ⟨sha256⟩ | RLD:23870, 28909 |
| RL-187 §3.8's hand vectors, reproduced inside that audit; the Opus set compared with V2's, with no disagreement | ⟨report line⟩ | RLD:22531, 23903 |
| The `byte_pass` event: `receipt_sha256`, `hand_vectors_passed` | ⟨⟩ | `controls_book._verify_byte_pass` |
| The suite's second freeze and the print's byte pass. If every certificate is `ok`, these are reduced by RL-230 §6.3 | ⟨⟩ | RLD:28907, 28935 |

### II.3 Both instrument hashes

- The manifest's `pins.hold` = ⟨⟩ = I.4's `hold.json` sha256, and its `pins.edges` = ⟨⟩ = I.4's `edges.json` sha256.
- A reservation without both refuses (RLD:23947).

### II.4 Certificates and the DC route (RLD:25256-25270, 28935)

| Item | Value |
|---|---|
| Certificates built | ⟨12⟩, private, one per leg |
| Code counts | `ok` ⟨n⟩; ⟨other code: n⟩ |
| Route | ⟨All 12 `ok`: closed. Preflight refuses any disposition, and the disposition-passing suite cases are not owed / Reopened: RL-202 §2.2 in full, with ⟨dispositions⟩⟩ |
| Ineligible codes (`ambiguous_overlap`, `boot_mismatch`) | ⟨none / held⟩ |

### II.5 The anchor tally and the hold-reason list

- **RS715's count of ctl's `clock_anchor.status` over the twelve legs**: `bounded` ⟨n⟩, ⟨other: n⟩ (RLD:29307).
  Use the RL-202 §1.6 projection on the #985 certificate route (PR #996), with its item ⟨RS n⟩. ctl's reader refuses a rail anchor
  that is not `bounded`, so a count below 12 goes to the chair before Section II is signed.
- **The hold-reason list:** ⟨the instrument's closed enum in its restricted schema, sha256 ⟨⟩ / the ctl-side list
  `lm-ctl-01.hold-reasons.v1.json`, sha256 ⟨⟩⟩. It was made from the writer's source at the instrument's pinned
  commit, in leaf and whole-member forms, plus `no_matched_floor`, and never from `hold.json` (RLD:25278-25281).

### II.6 Section II's decision and stanza

```text
ctl bytes (RL-190 section 3.10, bytes part). The committed lm-ctl-01 manifest ⟨sha256⟩ at ⟨commit⟩ is approved with its code pins, schemas and closed controls route as II.1 lists them; RL-187 section 3.8's hand vectors reproduced in ⟨audit⟩; hold.json ⟨⟩ and edges.json ⟨⟩ pinned; ⟨12⟩ certificates, ⟨route⟩; anchors bounded ⟨n⟩ of 12; hold-reason list ⟨sha256⟩.

RESTRICTED-READ ruling=RL-⟨id⟩ look=lm-ctl-01 manifest_sha256=⟨64 hex⟩ reader=research_lead
```

The stanza stands alone on its line (RLD:22466). It authorises nothing until ctl's `PUBLIC.json` is on `main`.

## Hold checklist (any one ticked holds the ruling or the section it names)

| Hold | Holds | Goes to |
|---|---|---|
| `n_interval_ledger_mismatch` above zero, not yet ruled | Section I | Chair (RLD:23382) |
| A lag whose caption is not settled (I.2) | Section I | Chair |
| A read whose dose rule would have raised the doses | Section I is signed with C5. Six more legs is a separate question | Chair (RLD:23890) |
| A `ctl01_withheld` reason | Section II; B22 | Chair (I.6) |
| ctl's manifest not committed, or the step-18 audit not merged | Section II (UNSIGNED; split) | Lead |
| `pins.hold` or `pins.edges` ≠ I.4 | Section II | Lead → builder |
| A certificate that is not `ok` | Section II, until RL-202 §2.2 is ruled | Chair (RLD:29003) |
| An anchor count below 12 `bounded` | Section II | Chair (RLD:29307) |
| A hold-reason list that was not made from source, or its sha256 not cited | Section II | Builder |
| A hand-vector disagreement | Section II | Chair (RLD:23903) |

## Handoff after signing

- **To B22:** the ruling id(s), I.4's two hashes, the ctl manifest sha256 and commit, ctl's stanza, and the
  certificate route.
- **To B23:** Section I's public items (I.7), the C5 result, the lag caption, and the form (one ruling or split).
