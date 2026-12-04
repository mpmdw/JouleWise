# A14a and A14b: `lm-inst-01` stage 1, then stage 2 once. Run sheets, go/no-go lines and notices

**Binds:** RL-190 §3.4's order tests (RLD:22452-22456) and §3.6 (RLD:22468-22473). RL-193 §5 items 5, 7, 8 and 9
(RLD:23182-23186). RL-230 §6.5, never cut (RLD:28943-28952), and §3.4 (RLD:28691-28700). RL-233 §1.6: the lead
compares stage 1's evidence with #988's projection span by span, and a difference holds stage 2 (RLD:29170).
RL-236 §1.5: the positions digest is checked against the stamps notice and stated in the line that starts stage 2
(RLD:29479). RL-179 rows 26 and 28 (RLD:18933, 18935). RL-180's reservation and crash rule, and amendments 4 and 5
(RLD:19064-19076). RL-194b: the interval-ledger count (RLD:23370-23382). RL-234 §4 (RLD:29271-29273). RL-184 §1.4
items 2 and 4 (RLD:21022, 21024).

Commands are PR #986's at `5b0e53dfc`. Re-read them at the admitted head (packet rule 5). Every command runs
**detached, outside any seat**, on the named host, from a clean checkout of `main` whose `origin/main` equals the
remote's `main` (`require_public_tip`), and at the admitted executor revision (RLD:22473, 28952).

## 1. A14a: stage 1

### 1.1 Preconditions (each line ticked in the lead's item)

- [ ] The cold ruling RL-⟨id⟩ is on the audit branch, with its stanza. `authority/cold.json` is committed and bound
      by the `committed` row (A13 §4).
- [ ] The row's status is `committed`, and its `execution_host` equals `host-id` on this machine: ⟨`hw1:`…⟩.
- [ ] No stamps-pass return is outstanding (RLD:29481).
- [ ] Host state: AC power, sleep prevented, the SSD mounted, and loading seats paused (RLD:21024).

### 1.2 Run

```sh
cd ⟨checkout⟩ && git fetch origin && git status --short     # clean; HEAD = origin/main = ls-remote main
python3 -B scripts/cadence_description_run.py stage1 --repo "$PWD" --look-id lm-inst-01; echo "exit $?"
```

| Exit | Meaning | Next |
|---|---|---|
| 0 | `docs/process/cadence/looks/stage1/lm-inst-01.json` and `…/lm-inst-01.evidence.json` were written complete (the evidence first) | §1.3 |
| 2, `REFUSE description look before read: <reason>` | A refusal. Nothing consumed. The text names records and paths, never a value | Refused notice (§4.2). The reason goes to its owner |

### 1.3 Two commits on `main`, in this order (RLD:23184)

1. **The artifact commit:** the stage-1 census and its evidence file, nothing else. It is a proper descendant of
   the manifest commit (RLD:23182). ⟨artifact commit⟩.
2. **The row commit:** the ledger row moves from `committed` to `stage1_committed`. At `5b0e53dfc` it names
   `stage1_commit`, `stage1_path`, `stage1_sha256` and `stage1_evidence_sha256`, and the host is unchanged. A
   `stage1` event in the ledger, if present, says the same. ⟨row commit⟩. The row's own commit is resolved from
   history, never self-referenced (RLD:23184, 24443).

### 1.4 Checks before stage 2 (each holds stage 2 on any difference)

**(a) Exactly 36 terminal positions** (RLD:22423-22424): ⟨qualified q⟩ + ⟨not_qualified n⟩ + ⟨dropped d⟩ = 36. Each
reason sits under its category, and `n_legs` equals `qualified` (RLD:23185). The dropped and not-qualified lists
equal the cold ruling's (A13 §2).

**(b) Span by span, against #988's projection of the manifest-pinned record** (RLD:29170)

**The projection to compare with.** A02's step-4 projection ran on an earlier draft of the record, before row 7
and the review. So this comparison uses a projection of the **exact record the final manifest pins**
(`inputs.record`), made with `project` after the review's canary is gone from the copy (A02/04 §3). Record
its invocation, because the projection's spans do not carry the record's digest:

| Provenance | Value |
|---|---|
| Command, verbatim | `python3 -B -m joulewise.cadence_looks.inst01_span_index project ⟨record path⟩ --manifest ⟨path⟩ --root ⟨restore root⟩ --sums ⟨sums root⟩ --out ⟨path⟩` ⟨as run, with its `OK …` line⟩ |
| Record passed to it | ⟨path⟩, sha256 ⟨64 hex⟩. This must equal the final manifest's `inputs.record.sha256` |
| Manifest passed to it | ⟨path⟩, sha256 ⟨64 hex⟩. This must equal the row's `manifest_sha256` |
| Projection file | ⟨private path⟩, sha256 ⟨64 hex⟩ |
| Code | `inst01_span_index.py` at ⟨commit⟩ |

The `project` command writes `input_record_sha256` into the file, as the sha256 of the record it was given
(`inst01_span_index.py:1851`). The `project()` function's own result has no such member (`:1607`). So that field
counts only together with the invocation above.

| Stage-1 evidence | Compared with | Equal |
|---|---|---|
| top level `input_record_sha256` | The final manifest's `inputs.record.sha256`, and the sha256 of the record passed to `project` above (the file's `input_record_sha256` field) | ⟨✓⟩ |
| top level `span_index_sha256` | `INDEX_SHA256` in `inst01_span_index.py`, the canonical pin RL-232 §1.2 closes (RLD:29097). Also check that the final record's index hashes to it: `python3 -B -c 'import sys; from joulewise.cadence_looks import inst01_span_index as si; d = si.load_record(open(sys.argv[1], "rb").read(), final=True); print(si.canonical_sha256(d["span_index"]) == si.INDEX_SHA256)' ⟨final record⟩` prints `True` | ⟨✓⟩ |
| `spans[<span>]`, the key | Projection `spans[*].span_id`. The 18 keys equal the 18 span IDs, none missing and none extra | ⟨✓⟩ |
| `span_id_source` | `span_id_source` (both `issued_item`) | ⟨✓⟩ |
| `receipt` = `ops/<dir>/runner_receipt.json` | `<dir>` = `receipt_directory` | ⟨✓⟩ |
| `receipt_sha256` | `receipt_sha256` | ⟨✓⟩ |
| `legs` | `[leg.leg_id for leg in legs]`, in order | ⟨✓⟩ |
| `issue_item` | `issued_item.number` | ⟨✓⟩ |
| `check_item` | `check_item.number` | ⟨✓⟩ |
| `batch_windows` | `batch_windows` | ⟨✓⟩ |
| `row7_sample` | `span_id` is one of the record's five | ⟨✓⟩ |

Synthetic cases to try on the comparison before the day: one span missing, one span extra, one leg reordered, one
receipt digest changed, one batch window changed. Each must print a difference.

**(c) The positions digest against the stamps notice** (RLD:29479):

```sh
python3 -B -c '
import json
from joulewise.cadence_looks import description as d
doc = json.load(open("docs/process/cadence/looks/stage1/lm-inst-01.json", encoding="utf-8"))
print(d.digest(d.canonical(doc["positions"])))'
# must equal the notice's positions_sha256: ⟨64 hex⟩
```

The stamps pass computes the same `digest(canonical(positions))` over the census it derived (`description.py`
at `5b0e53dfc`).

The notice's `manifest_sha256` and `input_record_sha256` must also equal the row's and the manifest's.

**(d) Freeze 2's five values in the evidence:** `look_id`, `main_commit`, `public_sha256`, `coefficients_sha256`,
`decision_source`. `coefficients_sha256` equals the manifest's pinned hash (RLD:28645-28646). Stage 2 reads freeze 2
once more, immediately before the reservation.

### 1.5 The typed go/no-go line (the lead posts it as the item that starts stage 2)

```text
GO lm-inst-01 stage2 · manifest ⟨sha256⟩ · cold RL-⟨id⟩ · stage1 artifact ⟨commit⟩ sha256 ⟨⟩, evidence sha256 ⟨⟩ · row stage1_committed ⟨commit⟩ · terminal positions 36 (q ⟨⟩, nq ⟨⟩, dropped ⟨⟩) = cold lists · spans 18/18 equal to #988 projection ⟨sha256⟩ (RL-233 §1.6) · positions_sha256 ⟨⟩ = stamps notice ⟨record sha256⟩ (RL-236 §1.5) · freeze 2 at stage 1: main ⟨commit⟩, coefficients ⟨sha256⟩ (rechecked by stage 2 at the reservation) · host ⟨hw1:…⟩ = row · cutoff for lm-inst-01: ⟨controlling item, from A10 row 9⟩ ⟨deadline PST⟩ = ⟨deadline UTC⟩ · main ⟨sha⟩ = ls-remote
```

```text
NO-GO lm-inst-01 stage2 · ⟨the failed check: 1.4(a)/(b)/(c)/(d) or a precondition⟩ · stage 2 held · to ⟨owner: lead / research lead⟩ by ⟨deadline⟩ · branch ⟨fix before stage 1 is impossible now: a changed stage-1 row needs a successor ruling (RLD:29476)⟩
```

## 2. A14b: stage 2, once

### 2.1 Preconditions

- [ ] The GO line of §1.5 is on `main`.
- [ ] The controlling cutoff item for `lm-inst-01` is on `main` before this reservation (RLD:28695), and recorded
      in A10 row 9: ⟨item⟩, ⟨deadline⟩. RS713 names 2026-12-14 23:59:59 PST. Only Ed's words in RUN_STATE move a
      cutoff, and only for a look whose reservation has not been made (RLD:28699). So once this reservation is
      made, this look's cutoff is fixed.
- [ ] Host state as in §1.1. Nothing else loads the machine for the run (RLD:21024). An interruption spends the id.
- [ ] No `RESTRICTED/` and no `PUBLIC.json` exists for `lm-inst-01` on this host (RLD:19066).

### 2.2 Run

```sh
cd ⟨checkout⟩ && git fetch origin   # HEAD = origin/main = ls-remote main; row stage1_committed
python3 -B scripts/cadence_description_run.py stage2 --repo "$PWD" --look-id lm-inst-01; echo "exit $?"
```

Stage 2 re-derives stage 1 and its evidence, proves every gate, reads freeze 2 once more, and then makes the one-use
reservation: the exclusive `mkdir` of `RESTRICTED/`. Its stdout and stderr go inside that directory. It scores,
and it publishes `PUBLIC.json` by one exclusive link (worker docstring; RLD:19064).

| Outcome | Meaning | Notice | Next |
|---|---|---|---|
| exit 0 | `PUBLIC.json` exists at ⟨public path⟩ | Publish notice (§3.1) | Commit `PUBLIC.json` on `main`, then the on-main notice (§3.2) at once. The as-of-cutoff notice (§3.3) waits for the deadline |
| exit 2, `REFUSE description look before read: <reason>` | Refused before any scoring input was read. Nothing consumed, **unless** `RESTRICTED/` already existed | Refused notice (§4.2) | Fresh. The cause goes to its owner. A reservation is made only by a new GO line |
| exit 1, `stage2_error` and a type name | Failed after the first read. **Spent** (RLD:19066). No `PUBLIC.json` | Spent notice (§4.1) | RL-180 amendment 5: reproduce without custody; no retry (RLD:19074) |
| Uncertain: no exit code, a crash, a power loss, or a `RESTRICTED/` with no `PUBLIC.json` | Counts as a read: **spent** (RLD:19066) | Spent notice (§4.1) | As exit 1 |

### 2.3 After exit 0, before any number is used

- `n_interval_ledger_mismatch` in `PUBLIC.json`: if it is **above zero**, the count goes to the chair before any
  number from this look is used (RLD:23382, 29273): ⟨count⟩ → ⟨item⟩.
- `RESTRICTED/` is opened only by the chair under the stanza, once `PUBLIC.json` is on main and freeze 2 is in
  effect (RLD:18935, 22466). No seat lists it.

## 3. Publish, on-main and as-of-cutoff notices (instrument)

Two questions, asked at two times, feed different steps. **Is it published?** That is checked at once, right after
the publish commit, and A15 and B22 wait for it only. RL-190 §3.5 makes the stanza effective once the public file
reaches `main` and freeze 2 is in effect (RLD:22466), and RL-230 puts the freezing line and ctl's launch next
(RLD:28904-28914). **Was it on `main` at the cutoff?** That is decided once, after this look's controlling
deadline, and feeds only B23 and the paper (RLD:28695-28700). So with RS713 unchanged, ctl can run and publish
before 14 December.

### 3.1 Publish notice (the lead posts it when stage 2 exits 0)

Commit `PUBLIC.json` alone on `main` at `public/lm-inst-01/PUBLIC.json`. That is the path `cutoff_state.py` fixes
for this look, after the precedent of `public/lm-interim-01/PUBLIC.json`. Then post:

```text
PUBLISHED lm-inst-01 · stage2 exit 0 at ⟨local time PST⟩ on host ⟨hw1:…⟩ · PUBLIC.json sha256 ⟨64 hex⟩ · fields: look_id lm-inst-01, commit ⟨40 hex⟩, manifest_sha256 ⟨⟩, stage1_sha256 ⟨⟩, n_legs ⟨⟩, n_interval_ledger_mismatch ⟨⟩ · committed on main as public/lm-inst-01/PUBLIC.json in ⟨commit⟩ · RESTRICTED/ holds exactly hold.json, turn.json, gain.json, edges.json, stdout, stderr (not listed by any seat; the count is the worker's own check)
```

`PUBLIC.json` has these keys and no others: the five RL-190 fields `look_id`, `commit`, `manifest_sha256`,
`stage1_sha256` and `n_legs` (RLD:22487), plus RL-194b's `n_interval_ledger_mismatch` (RLD:23382), as in
`lm-inst-01.output.schema.json` at `5b0e53dfc`. They are words, hashes and integers, and no float (RLD:18933).

### 3.2 On-main notice: published, checked right after the publish commit

```sh
git fetch origin main
TIP=$(git ls-remote origin refs/heads/main | cut -f1)
python3 -I -B docs/process/cadence/looks/packets/cutoff_state.py on-main --look lm-inst-01 \
  --sha256 ⟨PUBLIC.json sha256 from §3.1⟩ --tip "$TIP" --repo "$PWD"; echo "exit $?"
```

| Exit | Line | Next |
|---|---|---|
| 0 | `ON MAIN lm-inst-01 · public/lm-inst-01/PUBLIC.json sha256 ⟨⟩ at main ⟨tip⟩ (= ls-remote) · publication only; not a cutoff decision` | Post the notice below. A15 §0.1 and B22 may start |
| 1 | `NOT ON MAIN … absent at main ⟨tip⟩` | Commit it (§3.1), then check again |
| 4 | `NO DECISION … · to the chair` | `main` moved between fetch and `ls-remote` (fetch again), or the path holds other bytes, is not a regular file, or git failed. An error is never read as absence |

```text
ON-MAIN NOTICE lm-inst-01 · "⟨the tool's ON MAIN line verbatim⟩" · publish commit ⟨commit of §3.1⟩ · feeds A15 §0.1 and B22 · not a cutoff decision
```

### 3.3 As-of-cutoff notice: in or out at this look's controlling cutoff, decided once after it

A look is in if and only if its `PUBLIC.json` is on `main` **at the cutoff**, by GitHub's activity log
(RLD:28696). That is presence at the deadline, not first presence: a file pushed before the deadline and removed
by it is out. The deadline is this look's own controlling cutoff (A10 row 9), not a shared one: Ed may move a
cutoff only for a look whose reservation has not been made (RLD:28699), and the two looks are judged separately
(RLD:28700). Nothing in A15 or B22 waits for this notice.

Run it once, after the deadline has passed. When ctl's controlling deadline is later, B23 §1 decides both looks
from one capture taken after the later deadline; this section's commands are then run as B23 §1 gives them.

```sh
git fetch origin main
python3 -I -B docs/process/cadence/looks/packets/cutoff_state.py capture --out ⟨capture path⟩; echo "exit $?"
python3 -I -B docs/process/cadence/looks/packets/cutoff_state.py decide --look lm-inst-01 \
  --deadline ⟨controlling deadline, UTC: RS713's is 2026-12-15T07:59:59Z⟩ --capture ⟨capture path⟩ --repo "$PWD" \
  --sha256 ⟨PUBLIC.json sha256⟩ --published-in ⟨publish commit of §3.2⟩; echo "exit $?"
```

For a look that never published (spent, refused or never run), give `--absent` in place of `--sha256` and
`--published-in`: absent at the deadline is `OUT`, and anything at the path is `NO DECISION`.

`capture` reads GitHub's activity log for `refs/heads/main` (fields `id`, `ref`, `timestamp`, `activity_type`,
`before`, `after`), then `main`'s ref with its HTTP headers. GitHub's `Date` on that second read closes the
capture. It writes a new file only, and exits 4 `CAPTURE FAILED` on any `gh` failure, a status other than 200, a
`Date` header missing or repeated, or a repeated key. `decide` takes `main` at the deadline as the `after` commit
of the last activity at or before it (an activity stamped exactly at the deadline counts as before it), and checks
that tree for the look's path with the published bytes. Exit 0 is `IN`, exit 1 is `OUT`. Exit 4 is `NO DECISION`,
and the line goes to the chair with the capture's sha256, when any of these holds:

- the capture is not from after the deadline (GitHub's `Date`, and this host's clock);
- the log is behind the ref (capture again);
- the log does not connect: a gap, a force push, a deletion, an unknown type, a repeated id or `after`, or no
  activity at or before the deadline;
- the last two activities at or before the deadline share a timestamp;
- the deadline commit and every later activity's `after` are not, in order, on the tip's first-parent chain;
- git fails on any lookup (an error is never absence), or a commit is not available locally;
- the publish commit does not hold the given sha256 at the look's path;
- the path at the deadline holds other bytes or is not a regular file.

Checked on 2026-12-04: the endpoint returns `id`, `timestamp` (UTC, `Z`), `activity_type`, `before`, `after` and
`ref` for `refs/heads/main`. Synthetic captures and disposable git histories, including first presence, an early
snapshot, a disconnected entry, a git error and the RL-240 pair, are in
`tests/contracts/cadence_looks/test_align_packet_seat_tools.py`.

```text
AS OF CUTOFF lm-inst-01 · "⟨the tool's IN / OUT line verbatim⟩" · controlling cutoff ⟨item⟩ ⟨deadline UTC⟩ = ⟨PST⟩ · capture ⟨path⟩ · decided by date only (RL-230 §3.4 item 2) · feeds B23 and the paper only
```

## 4. Spent and refused notices

### 4.1 Spent (exit 1, or an uncertain start)

```text
SPENT lm-inst-01 · stage2 ⟨exit 1 with type name ⟨TypeName⟩ / uncertain: ⟨what was observed⟩⟩ at ⟨PST⟩ on ⟨hw1:…⟩ · RESTRICTED/ exists and stays in place; no PUBLIC.json · the id is never reused (RLD:19074) · next: reproduce without custody (the pinned code on the synthetic world, and stage 2's pre-read path on the real roster); if reproduced, a blind fix, its review, and the chair's one-line admission of a successor id; if not reproduced by ⟨lead's time bound⟩, to the chair, who may open RESTRICTED/stderr under a ruling naming that file · Paper 1: RL-230 S-7 form 4 for this look (B23)
```

### 4.2 Refused (exit 2, nothing consumed)

```text
REFUSED lm-inst-01 ⟨stage1/stage2⟩ before read · line: "⟨the REFUSE line verbatim⟩" · RESTRICTED/ absent: fresh · cause owner ⟨lead / builder / research lead⟩ · deadline ⟨⟩ · the reservation needs a new GO line; a code change needs a new executor revision, rehearsal and stamps pass (RLD:29481)
```

A refusal at the freeze-2 read has no fallback: no operator file stands in (RL-230 §2.2 item 5, RLD:28647). A
refusal for a moved `main`: fetch, re-authenticate `main` against `ls-remote` and re-check every binding. In both
cases start again only on unspent work.
