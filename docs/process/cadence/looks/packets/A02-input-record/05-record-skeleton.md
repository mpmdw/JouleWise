# 05. Record skeleton: what is still `TODO_*`, who fills it, and from what

**Binds:** RL-244 §C (RLD:30101-30104). RL-230 §6.3 item 1 (RLD:28930). RL-194's record (RLD:23304-23308). RL-194a §2 (RLD:23356-23357).
RL-232 §1.1 item 1 (three pins, RLD:29088) and §1.2 (what the code keeps, RLD:29095-29101). RL-232 §3 item 5 (a
final record refuses on any TODO, hold, missing pin, other seat, changed index or hand table off the sample,
RLD:29122). RL-193 §6 (RLD:23192-23202). RL-190 §3.3 (RLD:22443-22445). RL-234 §7.2 (RLD:29292).

The record's members are exactly `schema, look_id, status, rulings, sources, span_index, arg_named_spans, chain,
pins, row7, lost_positions, review_record, todo` (`RECORD_KEYS`). The draft's `todo` list names every open path
with its owner. This table is that list, one row per fill, with the source and the placeholder. Values go into the
record file, never into this page.

## A. Filled by the magistrate at a gap, by a typed item: `chain[*]`, one entry per index span, in index order

| Member | Source | Placeholder | Rule |
|---|---|---|---|
| `sums_sha256` | sha256 of the offload store's `<plan>/<plan>.SHA256SUMS`, the close-time inventory | ⟨64 hex⟩ | Matches the Check's printed digest in every printed character (RLD:23356). For the two draft `MISPRINT_BOUND` entries, the pinned inventory digest must equal the close marker's manifest digest, the marker's archive digest must match the close-day print, and both outer lines must agree with the marker. |
| `sums_line_count` | That file's line count | ⟨integer⟩ | Equals the index row's `offload_manifest_files_printed` (RLD:29112) |
| `marker_sha256` | sha256 of the desk-copy marker `<plan>.ok` | ⟨64 hex⟩ or `MISSING` | A second record, cited, not required (RLD:23357) |
| `marker_manifest_sha256` | The marker's manifest-digest field | ⟨64 hex⟩ or `MISSING` | Cited |
| `marker_enc_sha256` | The marker's encrypted-archive digest field | ⟨64 hex⟩, `MISSING` or `NOT IN MARKER` | Cited |
| `outer_sha256_lines` | The two lines of `<plan>.outer.sha256`, verbatim | ⟨two lines⟩ or `MISSING` | One line carries `sums_sha256`. Cited only (RL-195 §2.2) |
| `original_directory` | The raw attempt directory's literal name: attempt ID, `-`, UTC stamp | ⟨name⟩, `GONE` or `MISSING` | Row 1 matches the receipt's directory by this name, so the restore keeps it |
| `witnesses` | For `marker`, `outer_sha256` and `original_directory`: `{source, disposition}` | ⟨source⟩; `agrees`, `contradicts` or `unavailable` | The validator recomputes the disposition. A contradiction is recorded, never dropped, and holds the record. The `original_directory` witness compares this name with the directory the review seat records. Before the review it can only be `unavailable` (or the whole `witnesses` left `TODO_MAGISTRATE`), and it settles after the review (README step 8). Every other `chain` field stays as launched (07 R4) |

Magistrate item text (posted by the lead as a typed item, then filled in the Check):

```text
Fill `chain[*]` of the `lm-inst-01` input record at ⟨record commit⟩ for the 18 spans, from inventories, markers and `outer.sha256` files only. Open no tar, stream or bundle member. Print each field per span. Return a contradiction as recorded.
```

## B. Filled by the lead

| Member | Source | Placeholder |
|---|---|---|
| `pins` | `01-index-assembly.md` §4: `joulewise.cadence_look_input_pins.v1`, 18 spans | ⟨pin list⟩ |
| `pins.spans[*].check_item` | The addendum item of `01` §5 | ⟨item number⟩ |
| `row7.seed` | `230` (`DRAW_SEED`; RLD:29110) | `230` |
| `row7.sample` | `DRAW_SAMPLE`, in index order: the five spans of RLD:29110 | the five attempt IDs |
| `row7.records` | `06-row7-seed230-checklist.md`: per index span `{span_id, q1, desk_final, hand_table}`, each a `{path, sha256, selector}` | ⟨18 entries⟩ |
| `review_record.header.brief_sha256` | sha256 of the brief's launch copy (`03`) | ⟨64 hex⟩ |
| `review_record.header.sandbox_sha256` | sha256 of the allowlist as launched (`04` item 5, RLD:30101) | ⟨64 hex⟩ |
| `review_record.header.output_sha256` | sha256 of the seat's output file | ⟨64 hex⟩ |
| `status` | `final`, last, after every other fill | `final` |
| `todo` | `[]` | `[]` |

## C. Filled by the once-only review seat: `review_record`

The seat's output file, copied verbatim (`03`, "Your output"). Its members are `header, spans, receipts, sources,
hand_tables`. The seat leaves the three pins `TODO_REVIEW_SEAT`, and the lead replaces them (B).

## D. Already filled in the draft: do not retype

The draft carries these, and the validator checks them against their rulings. This page restates none of their
content. Read each from the committed record and its cite.

| Member | What it holds | Content | Cite |
|---|---|---|---|
| `span_index` | The closed index | ⟨as committed; closed by `INDEX_SHA256`⟩ | RLD:29097 |
| `arg_named_spans` | The spans whose Check printed the ARG window, by name, in index order | ⟨as committed⟩ | RLD:28602, 29111 |
| `lost_positions` | Each lost position: kit, leg, disposition, flag, cause items, sentences, cell and remaining count | ⟨as committed; each entry as the ruling words it⟩ | RLD:23194-23200; ⟨the RS items the ruling cites⟩ |
| `row7.required_spans` | The spans with an exclusion | ⟨as committed⟩ | RLD:28931 |
| `row7.piece1_hand_read` | Piece 1's hand-read record and its signature line | ⟨as committed⟩ | RLD:22443-22445 |

## E. Final

```sh
python3 -B -m joulewise.cadence_looks.inst01_span_index validate --final ⟨record path⟩
# expect: OK ⟨record path⟩ sha256 ⟨record sha256⟩ status final todo entries 0
```

- The lead commits the final record at ⟨path⟩ in ⟨commit⟩. Its sha256, ⟨record sha256⟩, is what the reader page
  (`07`), the manifest's `inputs.record` (A10) and the cold pass (A13) all cite.
- **A refusal of `--final` is not a fix-it-later.** Any hold goes to the chair as a count and a shape before
  anything changes (RLD:23302, 29129). A changed record after the review goes through the one Sol check again
  (RLD:29494).
