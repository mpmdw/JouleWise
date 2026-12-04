# A13. The chair's cold pass on `lm-inst-01`: binding checklist and ruling skeleton

**Binds:** RL-190 §3.1, the three dispositions, with dropped and not-qualified listed separately by id and reason
(RLD:22423-22432). RL-190 §3.2, as-run spans (RLD:22436-22438). RL-190 §3.5, one named ruling, its bindings and the
stanza (RLD:22463-22466). RL-193 §6, the four lines owed on the two lost positions (RLD:23196-23200). RL-230 §5.3,
the chair's own passes (RLD:22552, 28872-28880). RL-230's amendment of RL-190 §3.5: the bindings gain the input
record's sha256, and rehearsal and once-only test are one run (RLD:28983). RL-230 §6.1 step 13 (RLD:28903).
RL-232 §1.1 item 4: the cold pass cites the record's and the page's sha256 (RLD:29091). RL-236 §1.7: the pass's
notice is a binding, and no signature while a return is outstanding (RLD:29481). RL-236 §4.1: the cold pass quotes
the digests and the three return counts, and the tallies stay in the packet (RLD:29518). RL-236 §4.8: the
deviations file's sha256 sits beside the manifest's (RLD:29514). RL-236a §5, the exact-head gate's standing
(RLD:29558).

## 0. Who signs, and the two open points to settle first

- **The chair** is the research lead's model under Ed's instruction: Mythos 5.2 now (RLD:28874), or Fable on Ed's
  ask (RLD:28880). The seat is **fresh**. It has built or reviewed nothing it passes, including the input record's
  reader page, and it does the cold work itself (RLD:28876).
- **Open point 1: the second model (RL-230 §5.3 item 2).** Verbatim:

<!-- verbatim RLD:28877 begin -->
2. **Where a Mythos seat built the thing passed, the chair's pass is not counted as an independent reading.** The Sol audit of that thing reports one line for each binding of RL-190 §3.5 (RLD:22463), and reads the final manifest against the cited rulings as a named item. That restores the second model.
<!-- verbatim end -->

  Mythos built #986's rounds 1-4, and Sol 6.2 built rounds 5-7, so Sol is now also a builder (RLD:29558). The lead
  names the eligible second-model binding reader, or obtains a ruling, before the chair signs: ⟨seat and model, or
  ruling cite⟩.
- **Open point 2: RL-236 and RL-236a are drafts** that Mythos reviews in batch after the reset (RLD:29465, 29558).
  The cold pass runs on the rules as they stand after that review: ⟨review outcome and cite⟩.

## 1. Binding checklist

For each row, the chair records the exact value and one of three marks: **R** = read, **C** = checked myself
(recomputed or compared by the chair's own command), **N** = not checked, with the reason. The ruling's Read /
Checked myself / Not checked lists are this column (RLD:28876).

| # | Binding | Exact value | Source in the packet | Cite | R / C / N |
|---|---|---|---|---|---|
| 1 | Final manifest: sha256 and commit | ⟨64 hex⟩ at ⟨commit⟩ | A10 #1 | RLD:22463 | ⟨⟩ |
| 2 | Deviations file sha256, beside the manifest's: RL-234 §8's five rows and the piece-1 section | ⟨64 hex⟩ | A10 #6 | RLD:29514, 22868 | ⟨⟩ |
| 3 | Executor revision: commit, the code inventory, and its exact-head gate and the lead's admission | ⟨commit⟩; ⟨inventory sha256⟩; ⟨gate report sha256⟩; ⟨admission line⟩ | A1, A7–A9 records | RLD:22463, 28898, 29558 | ⟨⟩ |
| 4 | Schema revisions: manifest v2, stage 1, stage-1 evidence, output, restricted | ⟨five sha256⟩ | A10 #5 | RLD:22463 | ⟨⟩ |
| 5 | Both inventories: the code inventory and the input pin list (the planning snapshot's reading of RL-190 §3.5's "both inventories"; confirm) | ⟨two sha256⟩ | A10 #2, #5 | RLD:22463 | ⟨⟩ |
| 6 | Synthetic hand tables reproduced inside the executor's audit | ⟨report line and sha256⟩ | A9 | RLD:22463, 28899 | ⟨⟩ |
| 7 | The input record (span index, RL-194 pin list and review record, row-7 evidence, its `lost_positions`) | ⟨record sha256⟩ | A02 | RLD:28930, 28983 | ⟨⟩ |
| 8 | The fresh Mythos reader's page, ending ACCEPT | ⟨page sha256⟩ | A02/07 | RLD:29091 | ⟨⟩ |
| 9 | Row-7 evidence: a Q1 record and desk-final per span, hand tables on the sample at seed 230 | inside #7 (`row7`) | A02/06 | RLD:18914, 29110, 29292 | ⟨⟩ |
| 10 | The named host's rehearsal and once-only test, one run: verifier `pass`, stamps on synthetic roots, stage 1, row, stage 2, then a second stage 2 that refused | ⟨rehearsal log sha256⟩; ⟨refusal line⟩; ⟨executor revision rehearsed⟩ | A12 | RLD:22463, 22472, 28932, 28983 | ⟨⟩ |
| 11 | The stamps-only pass's notice on the real copy | record ⟨sha256⟩; manifest ⟨⟩, input record ⟨⟩, positions ⟨⟩; legs ⟨n⟩, readable ⟨n⟩, sites ⟨…⟩ | A12½ | RLD:29481, 29518 | ⟨⟩ |
| 12 | No return outstanding from #11, or the chair's ruling on each | ⟨none / ruling cites⟩ | A12½ | RLD:29481 | ⟨⟩ |
| 13 | The named host: the row's `execution_host` | ⟨`hw1:` + 64 hex⟩ | A10 #7 | RLD:21002, 22471 | ⟨⟩ |
| 14 | Hand-read gates: first native run, and piece 1's hand read as RL-190 §3.3 discharges it | ⟨`authority/native.json` sha256⟩; ⟨`authority/piece1.json` sha256⟩ | A10 | RLD:18915, 22443-22445 | ⟨⟩ |
| 15 | Freeze 2 in effect. Not a precondition of signing: stage 1 and the reservation each check it | RS614; coefficient hash ⟨from manifest⟩ | A10 #3 | RLD:22464, 28645 | ⟨⟩ |
| 16 | Second-model binding lines (open point 1) | ⟨report sha256⟩ | §0 | RLD:28877 | ⟨⟩ |

**The tallies of #11 stay in the packet.** The ruling quotes the digests and the three return counts only
(RLD:29518).

## 2. The population: two separate lists

Stage 1's census decides the lists, and the ruling's lists must equal it (`_verify_cold_pass`). Keys have the
form `<kit>/<leg>`, with the reason after the category. Fill both tables from the census, and check each lost
position against the input record's `lost_positions` and RL-193 §6 (RLD:23194-23200). If a list is empty, write
the census's own line that says so.

**Dropped** (no member bundle exists and none will; the lead's typed item names it, RLD:22429):

| Position | Reason | Lead's item | Witness (receipt of the span that ended without it, or the queue record) |
|---|---|---|---|
| ⟨position, from the census⟩ | ⟨reason⟩ | RS⟨n⟩ | ⟨⟩ |

**Not qualified** (a member bundle exists; receipt and leg record; never dropped, never re-run, RLD:22428):

| Position | Reason | RL-193 §6's four lines (RLD:23197-23200), for a position the record's `lost_positions` names |
|---|---|---|
| ⟨position, from the census⟩ | ⟨reason⟩ | (1) the row by id and reason; (2) the recorded cause with its RUN_STATE item; (3) the flag was set by the runner's receipt before any energy was read, and the leg was not and will not be re-run (RLD:16760); (4) the remaining count of its cell: ⟨from the record's `lost_positions`⟩ |
| ⟨each further census entry⟩ | ⟨reason⟩ | ⟨the four lines, or "—" if `lost_positions` does not name it⟩ |

A cell left empty comes back to the chair (RLD:23200).

## 3. The ruling skeleton (the chair copies it to the audit branch)

```text
# RL-⟨id⟩. lm-inst-01's cold pass: the final manifest ⟨sha256 prefix…suffix⟩ passes, with ⟨n⟩ qualified-eligible
positions, ⟨d⟩ dropped and ⟨q⟩ not qualified, listed apart

Research lead (⟨model⟩, acting under Ed's 2026-12-01 instruction), ⟨date output⟩ (from `date`). Fresh seat
⟨seat name⟩: it built and reviewed nothing passed here (RL-230 §5.3 item 1).

**Cites.** RLD:n is the log at audit ⟨commit⟩. The packet is ⟨packet location⟩.

**Read.** ⟨every binding marked R, and what else was read⟩
**Checked myself.** ⟨every binding marked C, with the command or comparison⟩
**Not checked.** ⟨every binding marked N, with why⟩

## 1. Bindings
| # | Binding | Value |
⟨rows 1–16 of the checklist, values only⟩

## 2. Dropped
⟨table, or "None."⟩

## 3. Not qualified
⟨table, with RL-193 §6's four lines for each lost position⟩

## 4. The stamps-only pass
Notice ⟨record sha256⟩; manifest ⟨⟩; input record ⟨⟩; positions ⟨⟩. legs ⟨n⟩, readable ⟨n⟩, sites ⟨…⟩. No
return is outstanding.

## 5. The second model
⟨the second-model binding reader's report, one line per binding, and its sha256⟩

## 6. Decision
The look `lm-inst-01` passes on the manifest above. Stage 1 and the reservation each check that freeze 2 is in
effect. The `stage1_committed` row names the host and the commit, and the lead starts both stages as detached
commands outside any seat (RLD:22473).

RESTRICTED-READ ruling=RL-⟨id⟩ look=lm-inst-01 manifest_sha256=⟨64 hex⟩ reader=research_lead

**Comes back to me.** A census whose dropped or not-qualified list differs from §2–§3. A positions digest at
stage 1 that differs from §4's. An `interval_ledger_mismatch` count above zero. A spent or uncertain start.

**Blind status.** Blind. ⟨what was opened; no custody, energy, power, meter, transcript, withheld, key, sealed,
restricted or registration-value file⟩

**For Ed, plainly.** ⟨three to five sentences⟩

DECISION: ⟨PASS / RETURN (with the list)⟩
```

- **The stanza line stands alone, verbatim in form** (RLD:22466): `RESTRICTED-READ ruling=RL-<id> look=<id>
  manifest_sha256=<64 hex> reader=research_lead`. It takes effect when the look's `PUBLIC.json` is on main and
  freeze 2 is in effect. Until then it authorises nothing.
- **A RETURN** lists each failing binding. Nothing in the packet is changed without the chair's ruling saying so.

## 4. The executor's authority file: `authority/cold.json`

The executor reads the cold pass from `authority/cold.json` in the ledger row's source inventory
(`_verify_cold_pass` at `5b0e53dfc`). After the ruling lands on the audit branch, the lead commits this file and
revises the `committed` row to bind its sha256. A `committed` row may still be revised before stage 1
(RLD:29476). Its shape at `5b0e53dfc`:

```text
{
  "look_id": "lm-inst-01",
  "manifest_sha256": "⟨the row's sha256⟩",
  "passed": true,
  "ruling": "RL-⟨id⟩",
  "dropped": {⟨"<kit>/<leg>": "<reason>", … or empty⟩},
  "not_qualified": {⟨"<kit>/<leg>": "<reason>", …⟩},
  "bindings": {"manifest_sha256": "⟨…⟩", "input_record_sha256": "⟨…⟩", ⟨others the admitted code requires⟩}
}
```

The two lists must equal stage 1's census exactly, or stage 1 refuses, with a reason that begins
"the cold pass lists other … positions than this census" (abridged).
Re-read the required keys and the refusal's text at the admitted head (packet rule 5).

## 5. Observable and red branch

- **Terminal observable:** the ruling on `audit/2026-11-10-fable` with the stanza on its own line, and
  `authority/cold.json` committed and bound by the row. Deadline: ⟨⟩.
- **Red branch:** a RETURN or an unsigned pass. The lead routes each failing binding to its owner. Stage 1 does not
  start. A code change means a new executor revision, so the rehearsal and the stamps pass run again
  (RLD:29481).
