# 01. The public 18-row index and the record's other lead-built members: command outline

**Binds:** RL-230 §1.3 (RLD:28587-28608). RL-232 §1.2 (index closed by hash, RLD:29095-29101) and §2 (RLD:29108-29112).
RL-194 conditions 1-3 and its record (RLD:23297-23308). RL-194a §2 (RLD:23354-23360). RL-233 §1.6 (one index,
RLD:29170).

The index already exists. It is the draft record's `span_index` member, and RL-232 §1.2 closed it by hash:
`inst01_span_index.validate` refuses any record whose index has another canonical sha256 (`INDEX_SHA256` in
the module). "Assembly" here means four things: re-proving the index from public text, building the members that
still read `TODO_LEAD` around it, running the projection, and posting the addendum item. Steps 1-3 touch no custody
path. Steps 4-6 are the lead's desk work on the Air's verified copy, outside any seat.

```sh
# Run from a clean checkout of main at ⟨MAIN commit, 40 hex⟩. Steps 1-3 name no custody path.
set -eu
REC=docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.input-record.json
MAN=docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.manifest.json
KITS=⟨scratch dir for the three kit files⟩
```

## 1. The record's own structure (no custody)

```sh
python3 -B -m joulewise.cadence_looks.inst01_span_index validate "$REC"
# expect: OK <REC> sha256 ⟨64 hex⟩ status draft todo entries ⟨n⟩
```

A refusal on the index means it changed. That is a stop. The index is closed (RLD:29097), so a change comes back to
the chair.

## 2. Every index field against RUN_STATE's public text (no custody)

The kit files are on the audit branch at the commit `sources.kit_files[*].commit` names (`8c7f11535` in the draft).

```sh
for k in f2-inst-01:item-drafts-f2/f2-inst-01.v1.1.json \
         f2-inst-02:item-drafts-f2-0203/f2-inst-02/f2-inst-02.v1.1.json \
         f2-inst-03:item-drafts-f2-0203/f2-inst-03/f2-inst-03.v1.1.json; do
  git show "8c7f1153567f17818a1f7a55f470e39bd5d1f05c:docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/${k#*:}" \
    > "$KITS/${k%%:*}.json"
done
python3 -B -m joulewise.cadence_looks.inst01_span_index verify-public "$REC" --run-state RUN_STATE.md \
  --manifest "$MAN" \
  --kit f2-inst-01="$KITS/f2-inst-01.json" --kit f2-inst-02="$KITS/f2-inst-02.json" --kit f2-inst-03="$KITS/f2-inst-03.json"
# expect: OK 18 rows against RUN_STATE.md and <MAN>; 3 kit file(s); 0 problem(s)
```

`verify-public` is the lead's aid and not a gate (RLD:29101). A `PROBLEM` line is fixed in the record before step 4,
or it comes to the chair if it concerns an index field.

## 3. The row-7 draw, replayed (no custody)

```sh
python3 -B -c '
import json
from joulewise.cadence_looks import inst01_span_index as si
rows = json.load(open("'"$REC"'"))["span_index"]
drawn = tuple(si.draw_sample(si.DRAW_SEED, rows))
assert si.DRAW_SEED == 230 and drawn == si.DRAW_SAMPLE, drawn
print("DRAW OK", si.DRAW_SEED, " ".join(drawn))'
```

RL-232 §2.1 names the five spans (RLD:29110). Any other seed or sample is refused (RLD:29119).

## 4. The pin list `pins` (lead, on the Air's verified copy)

`pins` is `joulewise.cadence_look_input_pins.v1`: `{schema, spans: [{span_id, runner_commit, close_item, check_item,
offload_manifest_sha256, files: [{path, sha256, size}]}]}` (`custody_pins.py:29-37`). Build one span entry with
`custody_pins.span_pins(span_id, offload_manifest_raw, sizes, runner_commit=…, close_item=…, check_item=…)`:

| Field | Source | Placeholder |
|---|---|---|
| `span_id` | The index row's `attempt_id` | — |
| `runner_commit` | The kit's frozen pin, in full | `2d347f721552fe03bdd19f113e7bad7a7c24908e` (the index rows carry it) |
| `close_item` | The span's Check item | the index row's `check_item.number` |
| `check_item` | The lead's addendum item of §5 | ⟨addendum item number⟩ |
| `offload_manifest_raw` | The bytes of `⟨sums root⟩/<attempt ID>.SHA256SUMS`, as hashed at the span's close | ⟨inventory bytes⟩ |
| `sizes` | One size per manifest line, from the verified copy | ⟨path → size⟩ |

- Each file's sha256 comes from the span's offload manifest. No pin is computed fresh from today's copy
  (RLD:23298).
- The span's `offload_manifest_sha256` matches the Check's printed digest in every printed character (RLD:23356). For the two draft `MISPRINT_BOUND` entries, the close marker binds the pinned inventory digest when its archive digest matches the close-day print and both outer lines agree with the marker.
- Its line count equals the Check's printed file count (RLD:29112).

## 5. The addendum item: each inventory's digest in full (lead posts on `main`)

RL-194a §2 asks for this from then on (RLD:23360). The record's `pins[*].check_item` names this item. It is posted
with `scripts/run_state_add.py` by the lead on `main`, never in a PR branch. One bullet per span, in the RS593 form:

```text
⟨item number⟩. **Lead: lm-inst-01 input record, the eighteen f2-inst inventories in full (RL-194 condition 2, RL-194a §2)**

- **⟨plan⟩** (attempt `⟨attempt ID⟩`, close RS⟨Check item⟩, ⟨N⟩ files): offload manifest `⟨64 hex⟩`
  … eighteen bullets, in index order …
```

## 6. The projection (lead, on the Air's verified copy; operational files only)

```sh
python3 -B -m joulewise.cadence_looks.inst01_span_index project "$REC" --manifest "$MAN" \
  --root ⟨restore root: one directory per receipt, as the launcher named it⟩ \
  --sums ⟨inventory directory: <attempt ID>.SHA256SUMS⟩ \
  --out ⟨private projection path, outside the repository⟩
# expect: OK 18 spans, 36 legs -> ⟨private projection path⟩
```

- `project` reads directory names, each receipt and each inventory, and nothing else. It opens no energy, power,
  meter or transcript data (module docstring).
- A refusal prints the span, the row and a shape. It writes no projection. It goes to the chair as a count and a
  shape (RLD:28608).
- **Keep the projection.** Its `receipt_directory` per span gives 04 §1 the exact span directories the allowlist
  names. Its sha256: ⟨projection sha256⟩. Record the record file it ran on, and that file's sha256: ⟨path⟩,
  ⟨64 hex⟩.
- **This is not the projection A14a compares with.** It ran on a draft, before row 7 and the review, so the record
  it names is not the one the final manifest pins. A14 §1.4(b) runs `project` again on the manifest-pinned final
  record and records that invocation.
