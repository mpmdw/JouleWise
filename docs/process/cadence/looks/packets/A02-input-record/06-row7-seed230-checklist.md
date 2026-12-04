# 06. Row 7 at seed 230: the writer's checklist

**Binds:** RL-179 register row 7 (RLD:18914). The sampled hand table rule (RLD:17264). RL-230 §6.3 item 1, where
row 7 is the sample and not eighteen hand tables (RLD:28931). RL-232 §2.1, seed 230 and its five spans
(RLD:29110), and §1.3, where a disagreement refuses a final record (RLD:29105). RL-234 §7.2, the carrier is the
record's `row7` member (RLD:29292). RL-232 §1.1 item 4, the reader checks the account of the five comparisons
(RLD:29091).

The **writer** is the lead, who writes `row7.seed`, `row7.sample` and `row7.records`. The Q1 records,
desk-finals and hand tables already exist as desk records. The writer cites them by path and sha256 and judges
nothing. The review seat compares; the reader checks the comparison.

## Before writing

- [ ] `01` §1: `validate` OK on the draft (the index is unchanged).
- [ ] `01` §3: `DRAW OK 230` printed the five spans below.
- [ ] Every desk record is in the evidence root ⟨evidence root⟩, as a whole file, and its sha256 has been taken
      from those bytes: ⟨evidence inventory sha256⟩.

## The seed and the sample (fixed; copy exactly)

- [ ] `row7.seed` is the integer `230`. Not a string, and no other seed. Another seed is refused (RLD:29119).
- [ ] `row7.sample` is this list, in index order, as strings:
      `cq-f2-inst-01-l009-l010-a1`, `cq-f2-inst-02-l003-l004-a1`, `cq-f2-inst-02-l005-l006-a1`,
      `cq-f2-inst-03-l007-l008-a1`, `cq-f2-inst-03-l011-l012-a1` (RLD:29110).
- [ ] Both spans with an exclusion are in it. Fill them from the record's `row7.required_spans`, which the
      validator derives from the module's `LOST` list (RLD:28931): ⟨`row7.required_spans`, as the record holds it⟩.
- [ ] The manifest's `inputs.row7_sample` (A10) will be this same list. The executor requires the two to be equal
      (RLD:29292).

## `row7.records`: one entry per index span, in index order (18)

For each span, in the order of `span_index`:

- [ ] `span_id`: the index row's `attempt_id`.
- [ ] `q1`: `{path, sha256, selector}` of the span's Q1 record. `path` is relative to the evidence root, with no
      `.` or `..` component. `selector` is `null` when the file is this span's alone. When the file is shared,
      `selector` is `{field, equals: <span ID>}`, naming the row whose `field` equals the span ID.
- [ ] `desk_final`: the same form, for the span's desk-final.
- [ ] `hand_table`: the same form for the five sampled spans; `null` for the other thirteen. The spans with a hand
      table, in record order, are exactly the sample list (`inst01_span_index._row7_problems`).
- [ ] One path is one file and one file is one path. A file serves one role only (`_evidence_problems`).

| # | `span_id` | `q1` | `desk_final` | `hand_table` |
|---|---|---|---|---|
| 1 | ⟨index row 1⟩ | ⟨path⟩ ⟨sha256⟩ ⟨selector⟩ | ⟨path⟩ ⟨sha256⟩ ⟨selector⟩ | ⟨per sample, else null⟩ |
| … | … | … | … | … |
| 18 | ⟨index row 18⟩ | ⟨…⟩ | ⟨…⟩ | ⟨…⟩ |

## After writing

- [ ] `validate` OK with `row7` filled. The record is still a draft, so a hold is legal now.
- [ ] Every entry's sha256 equals the file's bytes in the evidence root: ⟨check command and its OK line⟩.
- [ ] The allowlist (`04` §1) is rebuilt from this record, so row 7's files are on it.
- [ ] Piece 1 is untouched: `row7.piece1_hand_read` is the module's entry verbatim (RS411 signed at RS473,
      late, with its deviation line, RLD:22443-22445). The executor's deviations file carries the same line
      (RL-236 §4.8, RLD:29508-29514).

## What holds, and where it goes

| Condition | Effect | To |
|---|---|---|
| A hand table that disagrees with its desk-final, as the review seat finds it | Hold. A final record refuses | The chair, as a count and a shape (RLD:17264, 29105) |
| A span with no Q1 record or no desk-final | Hold. The look may not read the span | The lead, then the chair (RLD:18914) |
| A desk record whose bytes differ from the sha256 written | A fix to the record before the review. After the review, the Sol check runs again | The lead (RLD:29494) |
