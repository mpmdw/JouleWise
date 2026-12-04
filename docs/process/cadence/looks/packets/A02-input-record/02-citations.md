# 02. Checked citation list for the input record, its review and its reader

**Binds:** RL-230 §5.3 item 1 ("lists Read, Checked myself and Not checked", RLD:28876). RL-194's record header
(RLD:23308).

Every cite below was read on 2026-12-04 by the builder of this packet: `RLD` at `64a14f5de` and again at
`a3146cc11` (the same lines; the log is append-only), RUN_STATE item headers at `1e77a4f71`, code at the commits
named. "Header only" means the item's first line was read and its body was not.
A seat that uses this list re-reads what it relies on. The list is where to look; it is not evidence.

## Rulings

| Cite | What it fixes | Used in |
|---|---|---|
| RLD:18914 | RL-179 register row 7: the hand-table sample, Q1 record and desk-final exist before a look reads the span | 06, 07 |
| RLD:18933, 18935 | RL-179 rows 26 and 28: only `PUBLIC.json` leaves a process that opened energy; `RESTRICTED/` only under a named ruling | All |
| RLD:21123-21135 | RL-184 §3.3: the admissibility rule and F01-F05 | 03 (verbatim), 07 |
| RLD:21017-21025 | RL-184 §1.4: the Air is allowed on five conditions | 04 |
| RLD:22443-22445 | RL-190 §3.3: piece 1's hand-read discharged by the lead's signature on RS411's record, signed late | 05 |
| RLD:23182, 23186 | RL-193 §5 items 5 and 9 | 05 |
| RLD:23192-23202 | RL-193 §6: the two lost positions and the four lines owed in the cold-pass packet | 05 |
| RLD:23291-23308 | RL-194 §1: six conditions and the record condition 3 produces | 03 (conditions 5-6 verbatim), 05, 07 |
| RLD:23354-23362 | RL-194a §2: the printed digest binds in every printed character; what the record carries | 01, 05 |
| RLD:24685-24699 | RL-200a §2: the seven-part match, extended to this look by RL-230 | 03 |
| RLD:25823 | The line-count rule row 7 cites | 03 |
| RLD:28587-28608 | RL-230 §1.3: the span ID, the index, the seven rows, one to one, once on the closed roster | 01, 03 |
| RLD:28865 | RL-230 §5.2: the once-only input record's seat is a Sol seat when a Claude-family seat built the executor | 03, 05 |
| RLD:29558-29559 | RL-236a §5-§6: Mythos 5.2 built #986's rounds 1-4, Sol 6.2 rounds 5-7 (Sol eligibility is settled by RL-244 §C) | 03, 07 |
| RLD:28930-28931 | RL-230 §6.3 item 1: one record, one Sol check, one sha256 in the cold pass; row 7 is the sample | All |
| RLD:29084-29107 | RL-232 §1: three pins, the brief's verbatim contents, the fresh Mythos reader and the code split; isolation and the allowlist pin are ruled in RL-244 §C | 03, 04, 07 |
| RLD:29108-29112 | RL-232 §2: seed 230 and its five spans; row 6 one window; row 7 bound inventory with line count | 01, 03, 06 |
| RLD:29114-29125 | RL-232 §3: the final gate (merged as PR #988); what is not a finding | 07 |
| RLD:29129 | RL-232 "Comes back to me": a RETURN about an input, a hold, or a refused receipt or inventory | README, 07 |
| RLD:30091-30112 at `7cb3950a8` | RL-244 §C: copy-in, sandbox, allowlist pin, typed account, fresh reader and Sol eligibility | 03, 04, 05, 07 |
| RLD:29150-29171 | RL-233 §1: the pin-A table, the refusals, one index, the review judges each predicate by the table | 03 (verbatim), 07 |
| RLD:29291-29292 | RL-234 §7: no route for a span stopped inside a leg; desk records carried by the record's `row7` member | 06 |
| RLD:29494 | RL-236 §3.2: a changed input record goes through the one Sol check again | README |
| RLD:29558 | RL-236a §5: RL-232's fresh Mythos record reader is untouched | 07 |

## RUN_STATE items (header only, unless marked)

| Item | Subject (from its header) | Used in |
|---|---|---|
| RS406 | Piece 1 issued; the launcher's directory-name form | 01 (row 1) |
| RS411 | Piece 1's Check, which carries the hand-read record RL-190 §3.3 names: ⟨outcome as its header reads⟩ | 05 |
| RS449, RS456 | The first issues of queue b and of `f2-inst-02` (cited by the record's piece-1 entry) | 05 |
| RS462, RS467, RS471 | Items on `f2-inst-02` L005: ⟨subjects as their headers read⟩ | 05 (`lost_positions`) |
| RS465 | `f2-inst-03`'s eligibility: ⟨subject as its header reads⟩ | 05 |
| RS473 | Piece 1's hand-read signature: ⟨subject as its header reads⟩ | 05 |
| RS474 | `f2-inst-03`'s first span issue | 05 |
| RS479, RS480 | Items on `f2-inst-03` L007 and the instrument legs' window: ⟨subjects as their headers read⟩ | 05 (`lost_positions`) |
| RS593 | The form of an addendum item that prints inventories in full | 01 §5 |
| RS712 (body read) | RL-233 §2.6 confirmed from path columns; the ctl anchor count still owed | A10-A12 |
| RS713 (body read) | Ed's cutoff, 2026-12-14 23:59:59 PST | A14, B22, B23 |

## Code

| Cite | Used in |
|---|---|
| `joulewise/cadence_looks/inst01_span_index.py` on `main` (PR #988): `RECORD_KEYS`, `REVIEW_*_KEYS`, `SEAT_FAMILIES`, `RULED_SEAT_MODELS = ("gpt-6.2-sol",)`, `DRAW_SEED`, `DRAW_SAMPLE`, `INDEX_SHA256`, the `validate`, `verify-public` and `project` commands | 01, 03, 05, 07 |
| `joulewise/cadence_looks/custody_pins.py` on `main`: the `cadence_look_input_pins.v1` keys and `span_pins` | 01 §4 |
| `scripts/cadence_legs_runner.py` at pin A `2d347f721`: the writer the review cites by `<path>:<line>` | 03, 07 |
| PR #986 at `5b0e53dfc`: `description.py` (`<span dir>/legs/<leg>/leg_record.json`, `authority/cold.json`, `inputs.record`, `inputs.row7_sample`) and `description_pin_a.py` (the RL-233 table in code) | 04, 05 |
