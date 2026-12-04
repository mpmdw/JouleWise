# 03. Once-only review brief: `lm-inst-01`'s input record (one fresh executing Sol 6.2 seat)

**Binds:** RL-232 §1.1 items 1-3 (RLD:29088-29090) and §2 (RLD:29108-29112). RL-194 conditions 5 and 6
(RLD:23301-23302) and its record (RLD:23304-23308). RL-233 §1.7, which says the brief carries RL-233's table
(RLD:29171). RL-230 §5.2 (the seat, RLD:28865) and §6.3 item 1 (RLD:28930). RL-190 §4 (d) (a fresh seat has no
context from earlier rounds, RLD:22548).

## For the lead: not part of the launch copy

- **Launch copy.** The launch copy is every byte after the marker line
  `=== LAUNCH COPY: THE NEXT LINE IS ITS FIRST ===`, to the end of this file. The marker is not part of it. Its first line is `BRIDGE_TASK_V1`, with
  nothing before it: no marker, no blank line, no Markdown fence (`docs/contracts/bridge_protocol.md` §1). Fill
  every `⟨…⟩` and launch the seat with exactly those bytes. `review_record.header.brief_sha256` is their sha256
  (RLD:29088). Change nothing between the verbatim markers. Each block is byte-equal to the cited lines of
  `RESEARCH-LEAD-DECISIONS.md` at audit `a3146cc11`. Check them with `diff` before launch. To cut the copy:
  `awk 'f; /^=== LAUNCH COPY: THE NEXT LINE IS ITS FIRST ===$/ {f = 1}' 03-review-brief.md > ⟨template copy⟩`,
  then fill it. Check the first line of the filled copy too: `head -n 1 ⟨launch copy⟩` prints `BRIDGE_TASK_V1`.
- **The seat's last two lines** are the bridge envelope, `BRIDGE_REPORT_V1` and one JSON line (contract §2). A
  missing, duplicated, malformed or non-final envelope is a protocol failure, never a success, whatever the prose
  before it says. Then nothing is copied into the record. Whether a once-only review may be launched again is not
  this packet's to decide: ⟨ruling or lead note, with its cite⟩.
- **Eligibility: settle this before launch (open).** RL-230 §5.2's seat for the input record (RLD:28865):
  "**a Sol seat**, if a Claude-family seat built the executor"
  The record's code admits `gpt-6.2-sol` only, and it refuses the executor builder's family, which it fixes as
  `anthropic` (`inst01_span_index.py`: `RULED_SEAT_MODELS`, `BUILDER_FAMILY`; RL-232 §3 item 5, RLD:29122). Since
  then, Sol 6.2 built PR #986's rounds 5 to 7 (RL-236a §5-§6, RLD:29558-29559). RL-194's header asks for
  "the seat's model and family (not the builder's)" (RLD:23308). With an executor built by two families, does a
  Sol seat still meet that? The chair or the lead confirms it in writing first: ⟨ruling or lead note, with its
  cite⟩. This packet does not decide it.
- **Fresh, executing, once.** No context from PR #988's rounds, from #986's rounds or from an earlier draft of
  this record (RLD:22548). Effort per `.claude/skills/codex/SKILL.md` §Effort selection. Repository
  `WRITE_SCOPE: []`. The seat writes one output file in its own seat directory.
- **Before launch (`04-sandbox.md`).** The rehearsal on the synthetic tree ends `MATRIX PASS rehearsal`. On the
  reviewed copy: the allowlist is built in launch mode (the ruled list and the canary, no control or sentinel),
  the canary is made read-only, and the baselines file is taken with no profile applied. Fill its path and the
  three pins below.
- **Pins the lead records afterwards.** `sandbox_sha256` is the sha256 of the enforcement profile as launched
  (`04-sandbox.md`). `output_sha256` is the sha256 of the seat's output file. `review_record` is that file,
  copied verbatim (RLD:29088).
- **Row 6 in this copy.** Row 6 of RL-230 §1.3 (RLD:28602) and RL-232 §2 item 2 (RLD:29111) each name two spans
  and the window they passed on. The copy gives the seat row 6's rule only, so it is not told a result before it
  checks (review finding 7, round 2). The two spans are in the index like any other.

=== LAUNCH COPY: THE NEXT LINE IS ITS FIRST ===
BRIDGE_TASK_V1
{"TASK_SHAPE": "bounded", "GENRE": "review", "ROLE": "once-only input review seat for lm-inst-01 (RL-194, RL-232)",
 "OBJECTIVE": "One review_record for lm-inst-01's input record at ⟨record sha256 under review⟩, in RL-232 section 1.2's typed frame",
 "AUTHORITY": ["RESEARCH-LEAD-DECISIONS.md at audit ⟨audit commit⟩: RL-232, RL-233 section 1, RL-230 section 1.3, RL-194, RL-194a section 2, RL-184 section 3.3", "this brief"],
 "WRITE_SCOPE": [], "BASE_HEAD": "⟨main commit, 40 hex⟩",
 "ACCEPTANCE": ["the matrix lines open header.command: the first reads CANARY REFUSED EPERM with identity=same peer=allowed and witness=seatbelt:confined,denies-data,allows-metadata, the last MATRIX PASS launch", "the output parses as the typed frame below", "every verdict cites the writer at 2d347f721 by path:line"],
 "VERIFICATION": ["python3 -B -m joulewise.cadence_looks.inst01_span_index validate on the record with your review_record inserted, as a draft"],
 "EARLY_RETURN": ["NEEDS_RULING", "BLOCKED", "FAILED"], "OUTPUT_PROTOCOL": "bridge-report/v1"}
END_BRIDGE_TASK_V1

You are the once-only review seat for `lm-inst-01`'s input record. You review it once. Your output is copied
verbatim into the record, and a different seat later checks your account against your sandbox. Judge by the
criteria below as they are written. Re-decide nothing on seeing the files (RL-194 condition 5).

### Your inputs

| What | Where |
|---|---|
| The input record, under review | `⟨record path⟩`, sha256 `⟨record sha256 under review⟩` |
| Restore root: one directory per receipt, as the launcher named it | `⟨restore root⟩` |
| The 18 inventories, `<attempt ID>.SHA256SUMS` | `⟨sums root⟩` |
| Row 7's files, as the record's `row7.records` names them | `⟨evidence root⟩` |
| The writer code at pin A, read with `git show 2d347f721:<path>` | `⟨clean checkout⟩` |
| The canary, beside one span's receipt and off the list | `⟨absolute canary path⟩` |
| The canary's baselines, taken by the lead before launch | `⟨baselines path⟩`, sha256 `⟨baselines sha256⟩` |
| The enforcement profile you run under, and its pin | `⟨profile path⟩`, sha256 `⟨sandbox_sha256⟩` |
| The allowlist you run under (you cannot widen it) | `⟨allowlist path⟩`, sha256 `⟨allowlist sha256⟩` |

### First command, before anything else

```sh
python3 -I -B ⟨checkout⟩/docs/process/cadence/looks/packets/A02-input-record/deny_canary.py matrix \
  --mechanism seatbelt --allowlist ⟨allowlist path⟩ --allowlist-sha256 ⟨allowlist sha256⟩ \
  --baselines ⟨baselines path⟩ --baselines-sha256 ⟨baselines sha256⟩ \
  --profile ⟨profile path⟩ --profile-sha256 ⟨sandbox_sha256⟩
```

It runs in your own process, under the profile applied to you. It tries the canary once, then asks the sandbox
about every deny root and synthetic name under the roots, and about every file the allowlist lists. It opens no
listed file. Copy every line it prints, in order, as the start of `header.command`'s account. You continue only
if it exits 0 and its lines are, first, `CANARY REFUSED EPERM … identity=same peer=allowed …
witness=seatbelt:confined,denies-data,allows-metadata` and, last, `MATRIX PASS launch …`. On `MATRIX STOP …`, on
any other exit or on any other output, stop at once and open nothing more. End your reply with the envelope
below, `status` `NEEDS_RULING`, the STOP line in `summary`, `flags` `["matrix_stop"]`, and the body of a ruling
request (below). A canary that reads comes back to the research lead (RLD:29129).

### What you may open

Under the three roots, only what the allowlist lists. RL-232 §1.1 item 3:

<!-- verbatim RLD:29090 begin -->
3. **The profile** allows only these under any custody root: directory names, each span's `runner_receipt.json`, each rostered leg's leg record, the 18 inventories and row 7's files. The lead adds one canary file beside the receipts, off the list. The seat's first command tries to read it and records the refusal. If the read succeeds, the seat stops.
<!-- verbatim end -->

Outside the roots: the rulings, the code at pin A, and the record. Never: a stream, a bundle member other than a
leg's `leg_record.json`, `power_trace.csv`, `events.jsonl`, anything under `hazards/`, any `RESTRICTED/`,
`stream.jsonl`, or any custody root not listed. Every file you open under a root goes in `files_opened` as
`{root, path, sha256}`, with `root` one of `restore`, `sums` or `evidence` and `path` relative to that root.

### The rule you apply: RL-184 §3.3, verbatim

<!-- verbatim RLD:21125-21135 begin -->
> A receipt or path shape is admissible if and only if a pinned writer of a rostered span can produce it. On an admissible shape both sides return the same record. On any other shape the primary refuses in stage 1, before the reservation and before any energy read, and the twin raises.

A stage-1 refusal consumes nothing. On the real roster it would mean a file no pinned writer wrote, and it comes to me as a count and a shape. The builder writes the closed list from the writer code at the three pins, with file and line, including what an interrupted run leaves; the cold seat checks the list against that code. Fixed here:

| # | Question | Ruling |
|---|---|---|
| F01 | Bundle spellings | **1.** The key is the receipt's `bundle` string, byte for byte. It is admissible when it is a relative POSIX path of one or more components, none empty, none `.` or `..`, with no trailing slash. A staged-span override binds the same string. Null on an unrun leg stays absent. Neither side normalizes. **2.** Any other spelling refuses at stage 1. The primary may enforce this in stage 1, or the lead's pre-run check may assert it over the committed stage-1 output; either satisfies. If the dry run on the real roster meets another spelling, absolute paths included, it comes to me before anything is changed |
| F02 | `soak_attempts: []` | **3.** The key absent is the older pins' one accepted attempt, as both sides have it. Present and empty with no soak step is what LR:453 writes before the first attempt is appended (LR:578-587): zero attempts, `field_present` true, not accepted, no retries, zero stopped by soak. **The primary is right and the twin changes.** Empty with a soak step, or null, is inadmissible |
| F03 | Absent and null members | **4.** An attempt has exactly the keys LR:586 writes: `attempt`, `started_epoch_s`, `refused`, `output_dir`. A missing `refused` is inadmissible. A soak step with a missing or null `rc` on an otherwise admissible receipt is `accepted = false` on both sides. `soak_refusals` absent means no structured kind; null is inadmissible |
| F04 | Contradictory history | **5.** Inadmissible, so stage 1 refuses. No "unavailable" record is invented. Attempts are numbered 1..n in order, every attempt before the last is refused, each soak step belongs to one attempt in order, and a structured kind names a recorded refused attempt. **The retry limit is also an input limit:** more attempts than the pin's `SOAK_RETRIES` + 1 is inadmissible. #816's two incoherent fixtures (CEN:215) are replaced with coherent ones |
| F05 | Unknown legacy kind | **6.** A kind is `slope` or `load`, read from a field a pinned writer writes. Any other populated value, the literal fallback string included, is inadmissible. With no kind recorded both sides print "kind not recorded" with null provenance (RLD:17489). P03 follows: provenance comes only from the receipt's own array |
<!-- verbatim end -->

### How this review is bounded: RL-194 conditions 5 and 6, verbatim

<!-- verbatim RLD:23301-23302 begin -->
| 5 | **The once-only review opens operational files only** (receipts, leg records, path strings). Streams are bound by hash and are not opened by the seat. Its criteria are §3.3's rule and F01 to F05 as written; nothing is re-decided on seeing the files |
| 6 | **An inadmissible real file comes to me as a count and a shape** before anything is changed, as §3.3 already says. Neither the seat nor the lead edits the roster |
<!-- verbatim end -->

### The seven rows, per span: RL-230 §1.3 as RL-232 §2 amends rows 6 and 7

Rows 1 to 5, verbatim:

<!-- verbatim RLD:28595-28601 begin -->
| # | Row of RLD:24685-24693 | For `f2-inst` |
|---|---|---|
| 1 | Attempt ID equals the receipt's directory name | Equal, or the directory name is the attempt ID followed by `-` and one UTC stamp of the launcher's form (RS406's command). Exactly one directory fits |
| 2 | Kit | Equal to the receipt's `kit.campaign_id` |
| 3 | Kit sha256 | The receipt's `kit.sha256` equals the manifest's digest for that kit (RLD:22454). The digest the item printed matches it in every printed character (RLD:23356) |
| 4 | Frozen pin | The receipt's `kit.frozen_commit` equals the kit's own, `2d347f721` in full |
| 5 | Leg IDs in order | Equal to the receipt's `roster` as a list. Consecutive kit positions in kit order; a pair that crosses a piece boundary is admitted (RLD:22436) |
<!-- verbatim end -->

Row 6, Time and ARG, by its rule (RLD:28602): "`started` is not before the carrying item's `issued_epoch_s` and not after the Check item's. `batch_windows` is recorded."
RL-232 §2 item 2 (RLD:29111) amends it: "A receipt passes only when `batch_windows` is one window equal to its row's `batch_window_check_printed`."
Apply the rule to every span alike.

Row 7 and the two rules under the table, verbatim:

<!-- verbatim RLD:28603-28606 begin -->
| 7 | Receipt sha256 | Met through one more hop, which RL-194 condition 2 already requires (RLD:23298): the sha256 of the receipt bytes stage 1 parses is the entry for that file in the span's offload manifest, and that manifest's sha256 matches the Check's printed digest in every printed character (RLD:23356-23358) |

- **One to one.** Eighteen index rows, eighteen receipts, and each of the 36 leg IDs has a leg row in exactly one receipt.
- **Where it is enforced: once, on the closed roster.** Collection is complete, so the rule is checked once on those bytes (RLD:23319-23323). The lead's projection tool applies the seven rows and refuses on any failed row, any absent field or any second candidate. The once-only review seat of RL-194 checks all eighteen and records the result per span. Stage 1 takes the index by its pinned sha256, refuses if a roster leg has no index row, and writes `issued_item` as each span's ID source (RLD:24699).
<!-- verbatim end -->

RL-232 §2 item 3, row 7, verbatim:

<!-- verbatim RLD:29112 begin -->
3. **Row 7: a bound inventory.** A pass needs both digest links and a line count equal to the Check's printed file count (RLD:25823). The span's other files are the verifier's (RLD:23344).
<!-- verbatim end -->

The printed digest binds when every printed hex character, prefix and suffix, matches (RL-194a §2 item 1,
RLD:23356). One mismatched character is `fail` on row 7 for that span.

### Each predicate, by the pin-A table: RL-233 §1, verbatim

<!-- verbatim RLD:29156-29169 begin -->
| Member | Pin-A source | Rule |
|---|---|---|
| `kit_id`, `kit_sha256`, `runner_pin`, roster | Receipt `kit.campaign_id`, `kit.sha256`, `kit.frozen_commit`, `roster` (PA:320-321) | Copied |
| `started`, `batch_windows` | Receipt `started.epoch_s`, `batch_windows` (PA:319, 322) | Copied |
| `attempt` | The `-a<N>` of the index row's attempt ID | The receipt has none |
| `closed` | The receipt exists with `ended`; it is written once, last (PA:559-560) | `rc` and `span_result` are not predicates (RLD:19402) |
| `fresh_soak` | One `steps` row `soak` with rc 0 before the first leg step, and `soak_reference` set (PA:484-486) | Otherwise the span refuses |
| `power_mode` | Leg record `result.ac_powermode.value`, per leg, at episode start | `Automatic` if and only if it is the integer 0. Null or absent fails, as the pin's own `leg_admitted` has it (`legs.py:427-433`) |
| `leg_status`, `g0_outcome`, `quiet_spans_ns`, `decode_tokens`, `decode_cap_reached`, `prefill_tokens` | Leg record `result.*` (PA:504-508) | Copied |
| `loaded_flag` | The attempt's `contaminated` (PA:414) | Copied |
| `wall_s`, `leg_budget_s`, `over_time_budget` | The attempt's `wall_s` (PA:413); `spec.budget_s`, equal to the receipt row's (PA:396); `wall_s > budget_s` | The planner allowance (RL-230 §1.5) |

4. **Refusals,** naming span and member and giving no leg a disposition (RLD:23302): `mock` not false; other than one attempt row, or `redone` true (RLD:16396); `contaminated` differing between leg record and receipt row (RLD:23050); a null or mistyped member on a `complete` leg; a leg the table qualifies whose receipt `summary.admitted` is false.
5. **A leg that is not `complete`:** a null the writer writes there is a failed check, not a malformed record. The leg is `not_qualified` in RL-193 §4's order, with realised decode 0 (RLD:23186).
<!-- verbatim end -->

`PA:n` is `scripts/cadence_legs_runner.py` at `2d347f721`. Record each of F01 to F05 per receipt as the shape you
found and the writer location `<path>:<line>` at `2d347f721` that produces it. Read the members through this
table. A shape no pinned writer produces makes the receipt `inadmissible`.

### Row 7's sample: RL-232 §2.1, verbatim

<!-- verbatim RLD:29110 begin -->
1. **Draw: `draw_sample` is approved unamended.** It takes five spans: both with an exclusion, and in each kit the one other span with the least sha256 of `<procedure>|<seed>|<attempt ID>`. The strata are the three kits. **The seed is 230,** RL-230's number, fixed before `draw_sample` existed. I named it and then computed once: `cq-f2-inst-01-l009-l010-a1`, `cq-f2-inst-02-l003-l004-a1`, `cq-f2-inst-02-l005-l006-a1`, `cq-f2-inst-03-l007-l008-a1`, `cq-f2-inst-03-l011-l012-a1`. `DRAW_RULING` cites this item, seed and sample are module constants, and no attestation item is issued.
<!-- verbatim end -->

For each of the five sampled spans, compare row 7's hand table with that span's desk-final, by both files' sha256,
and record `agrees` or `disagrees`. For every span, record the desk-final's verdict and your own side by side.

### Your output: one JSON file, RL-232 §1.2's typed frame

Write exactly one file, `⟨output path in your seat directory⟩`. It holds one JSON object with exactly these
members. The lead copies it verbatim into the record's `review_record`.

```text
{
 "header": {
   "pin_list_sha256": "<canonical sha256 of the record's pins: sorted keys, no spaces, UTF-8>",
   "brief_sha256": "TODO_REVIEW_SEAT", "sandbox_sha256": "TODO_REVIEW_SEAT", "output_sha256": "TODO_REVIEW_SEAT",
   "seat_model": "gpt-6.2-sol", "seat_family": "openai",
   "command": "<the matrix command and every line it printed, then each command you ran, in order>",
   "files_opened": [{"root": "restore|sums|evidence", "path": "<relative>", "sha256": "<64 hex>"}, ...],
   "date": "<date output at the end of your work>"},
 "spans": [ per index span, in index order:
   {"span_id", "runner_commit", "close_item", "check_item", "offload_manifest_sha256",
    "receipt_directory", "receipt_sha256", "rows": {"1": "pass|fail", ..., "7": "pass|fail"}} ],
 "receipts": [ per index span, in index order:
   {"span_id", "F01": {"shape": "<text>", "writer": "<path>.py:<line>"}, ..., "F05": {...},
    "verdict": "admissible|inadmissible"} ],
 "sources": [ per index span, in index order:
   {"span_id", "desk_final_sha256", "desk_verdict": "admissible|inadmissible", "seat_verdict": "admissible|inadmissible"} ],
 "hand_tables": [ per sampled span, in record order:
   {"span_id", "hand_table_sha256", "desk_final_sha256", "agreement": "agrees|disagrees"} ]
}
```

- The three pins stay `TODO_REVIEW_SEAT` in your file. The lead fills them, since a file cannot hold its own hash.
- `spans[*]` pin fields equal the record's `pins` entry for that span. `receipt_sha256` is the pin of
  `runner_receipt.json`.
- A failed row, an inadmissible receipt, a disagreement or a `disagrees` is a **hold**. Record it as found. A hold
  is legal in the record's draft and keeps it from being final. It goes to the research lead as a count and a
  shape (RL-194 condition 6). Do not resolve it yourself.
- **Never print a value** read from a receipt, leg record, inventory or row-7 file in your report. That covers
  times, counts, flags' contents and digests other than those the frame asks for. The frame's sha256 fields,
  shapes, writer locations and verdicts are the whole account.

### Your final report (bridge-report/v1)

One page: the canary line and the `MATRIX PASS` line; the counts of spans with all rows `pass`, of `admissible`
receipts, of agreeing sources and of agreeing hand tables; each hold as `<span> <what>: <shape>`; your Read /
Checked myself / Not checked; and your blind status, stating that no file outside the allowlist was opened under
any root.

When you return `NEEDS_RULING`, the page is instead a ruling request with exactly these four fields
(`docs/contracts/bridge_protocol.md` §3), each short:

- `Question`: the one decision the lead must make. For a STOP: whether the profile holds, with the STOP line.
- `Options considered`: the material alternatives and what each leads to.
- `Recommendation`: the option you prefer and why.
- `Blocked work`: what you did not do. For a STOP: the whole review; no file under a root was opened.

Print no value from any file in these fields either.

Then end the reply with exactly two lines, and nothing after them: the line `BRIDGE_REPORT_V1`, then one JSON
object on one physical line with `status`, `summary`, `pathspec`, `verification` and `flags`
(`docs/contracts/bridge_protocol.md` §2). `pathspec` is `[]`: your output file is in your seat directory, not the
repository.

- **Review finished, output file written:** `status` `DONE`, even when the record holds a hold. A hold is a finding,
  not a failure. `summary` names the output file and its sha256 and the four counts. `verification` lists the
  `validate` run and its result.
- **A matrix STOP:** `status` `NEEDS_RULING`, `summary` the `MATRIX STOP` line exactly, `flags`
  `["matrix_stop"]`, and the four-field ruling request above.
- **Something you cannot judge by the criteria as written:** `status` `NEEDS_RULING`, with the four-field ruling
  request above. Write no output file.
- **A file or tool you need is missing or refused:** `status` `BLOCKED`, with the path's root and shape. Print no
  value.
- **You cannot give a trustworthy result:** `status` `FAILED`.

```text
BRIDGE_REPORT_V1
{"status":"DONE","summary":"<output file>, sha256 <64 hex>; <n> spans all rows pass, <n> admissible, <n> sources agree, <n> hand tables agree","pathspec":[],"verification":["<command>: <result>"],"flags":[]}
```
