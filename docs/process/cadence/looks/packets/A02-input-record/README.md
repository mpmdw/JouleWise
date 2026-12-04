# A2, A4–A6: `lm-inst-01`'s one input record

**Binds:** RL-230 §6.1 rows 2, 4, 5 and 6, merged into one record (RLD:28892-28896). RL-230 §6.3 item 1
(RLD:28930-28931). RL-230 §1.3 (RLD:28587-28608). RL-232 §1–§3 (RLD:29084-29129). RL-233 §1 (RLD:29150-29171). RL-234
§7 (RLD:29289-29292). RL-194 §1 (RLD:23291-23308) with RL-194a §2 (RLD:23354-23362). RL-184 §3.3 (RLD:21123-21135).
RL-193 §6 (RLD:23192-23202). RL-236 §3.2 (RLD:29494). RL-236a §5 leaves the fresh Mythos record reader untouched
(RLD:29558).

One committed file carries the span index, RL-194's pin list and review record, row 7's evidence and the lines on
the two lost positions. One Sol 6.2 seat reviews it once. One fresh Mythos seat reads the final record once and
writes ACCEPT or RETURN. The chair's cold pass cites the record's sha256 and the page's (RLD:28930, 29091).

The record is `joulewise.lm_inst_01_input_record.v1`. Its draft is committed at
`docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.input-record.json`. Its own
reader is `python3 -B -m joulewise.cadence_looks.inst01_span_index` (PR #988, merged).

## Files

| File | What | Used by |
|---|---|---|
| [`01-index-assembly.md`](01-index-assembly.md) | The public 18-row index checks, the projection, the pin list and the addendum item, as a command outline | Lead |
| [`02-citations.md`](02-citations.md) | The checked citation list for the record, the brief and the reader | Lead, Sol seat, reader |
| [`03-review-brief.md`](03-review-brief.md) | The once-only review brief, with RL-184 §3.3, RL-194 conditions 5 and 6, RL-232 §2.1 and RL-233 §1 verbatim | Sol 6.2 seat (pinned as `brief_sha256`) |
| [`04-sandbox.md`](04-sandbox.md) | The allowlist, how the lead enforces it, the canary, the rehearsal on a synthetic tree and the probe matrix | Lead (pinned as `sandbox_sha256`) |
| [`seat_allowlist.py`](seat_allowlist.py) | Builds the launch allowlist (the ruled list and the canary) or a rehearsal one, from the launch-time record through its own validator and the exact span directories. Checks `files_opened` of the final record, bound to the launch-time record | Lead, reader |
| [`deny_canary.py`](deny_canary.py) | Baselines of the synthetic fixtures, the canary probe (identity-checked, failing closed), policy queries that open nothing, with synthetic descendants under deny roots, and the probe matrix that runs every row. The matrix is the seat's first command | Lead, Sol seat |
| [`05-record-skeleton.md`](05-record-skeleton.md) | Every member still `TODO_*`, its owner, its source and its placeholder | Lead, magistrate |
| [`06-row7-seed230-checklist.md`](06-row7-seed230-checklist.md) | The row-7 writer's checklist at seed 230 | Lead |
| [`07-reader-page.md`](07-reader-page.md) | The ACCEPT/RETURN page for the fresh Mythos record reader | Fresh Mythos seat |

Synthetic tests for the two tools, and for `../cutoff_state.py`: `tests/contracts/cadence_looks/test_align_packet_seat_tools.py`.

## Sequence

| # | Who | Act | Observable | Red branch |
|---|---|---|---|---|
| 1 | Lead | `validate` and `verify-public` on the draft (01 §1–§3). No custody | Two `OK` lines | A `PROBLEM` line goes to the lead's fix. A change to the index refuses by hash and comes back to the chair (RLD:29097) |
| 2 | Magistrate, at a gap, by a typed item | Fills `chain[*]` from the close-time inventories and second records (05 table A) | The item's Check line with each field | A contradicting second record is recorded, not dropped, and holds the record (RLD:23357) |
| 3 | Lead | `pins` from the 18 inventories, and one RUN_STATE addendum item that prints each inventory digest in full (01 §4–§5) | The addendum item on `main` | A printed character that differs holds the span and comes back as a count and a shape (RLD:23356) |
| 4 | Lead | `project` on the restore root (01 §6) | `OK 18 spans, 36 legs -> ⟨private path⟩` | `REFUSED`: a count and a shape to the chair (RLD:28608, 29129) |
| 5 | Lead | Row 7 per 06 | `validate` OK with `row7` filled | A disagreeing hand table holds (RLD:29105) |
| 6 | Lead | Keep the launch-time record's bytes. Rehearse on a synthetic tree: `MATRIX PASS rehearsal`, and a wrong profile stops (04 §4). Build the launch allowlist from the launch-time record and the span directories (04 §1), and enforce it. Stage the read-only canary on the review's copy and take its baseline (04 §3). Fill the brief (03) | Five sha256: launch-time record, brief, allowlist, baselines, enforcement profile. The rehearsal's lines in the launch note | A rehearsal that does not pass, or a wrong profile that does: do not launch |
| 7 | One fresh executing Sol 6.2 seat, once | Runs the probe matrix first, in its own process (04 §5), then reviews | `MATRIX PASS launch` opening `header.command`, one output file, its sha256, and the final `BRIDGE_REPORT_V1` envelope | A `MATRIX STOP` (a canary that reads comes back, RLD:29129), a protocol failure, or any hold comes back to the chair |
| 8 | Lead | Copies the output verbatim into `review_record` and fills the three pins. The magistrate's `original_directory` witnesses settle now, since they compare the directory the seat recorded (05 table A). Then `status` `final`, `validate --final`, commit | `OK … status final todo entries 0` and the record's sha256 | Any TODO or hold refuses a final record (RLD:29122) |
| 9 | One fresh Mythos 5.2 seat, after 2026-12-07 21:00 PST, once | Reads the final record per 07, opens no custody file | One page ending ACCEPT or RETURN, and its sha256 | A RETURN that concerns an input goes to the chair (RLD:29129). A RETURN on the record's own account goes back to step 8. A changed record goes through the Sol check again (RLD:29494) |
| 10 | Lead | A10: `inputs.record` = {path, sha256} and `inputs.row7_sample` = the five spans in the final manifest | The manifest commit | — |

**Already in the draft record. Public, so do not retype:** the 18-row `span_index`, which is closed by
`INDEX_SHA256` (RL-232 §1.2); `arg_named_spans`; the two `lost_positions` with their four owed lines (RLD:23196-23200);
`row7.required_spans`; and `row7.piece1_hand_read` (RS411, RS473).

**Deadline:** ⟨deadline for the reader page⟩. The planning snapshot sends the finished record to the fresh Mythos
reader at the reset (Mon 2026-12-07 21:00 PST). It also sets the Sol review independently of #986's merge.
