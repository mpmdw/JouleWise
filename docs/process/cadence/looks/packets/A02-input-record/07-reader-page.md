# 07. The fresh Mythos record reader: launch note and ACCEPT/RETURN page

**Binds:** RL-232 §1.1 item 4 (RLD:29091): one fresh Mythos seat reads the final record once, before the manifest
pins it, and opens no custody file. It checks the three hashes, the profile against item 3, `files_opened`
against the profile, each distinct shape and writer line against the code at `2d347f721` (RL-184 §3.3's own
check, RLD:21127), and the account of the five hand-table comparisons. It writes one page ending ACCEPT or RETURN,
and the cold pass cites the record's sha256 and the page's. RL-232 §3, the "not findings" list (RLD:29125). RL-232
"Comes back to me" (RLD:29129). RL-236a §5 (RLD:29558). RL-230 §5.3 item 1 (RLD:28876).

## Launch note (for the lead)

- **When:** after 2026-12-07 21:00 PST, when Mythos 5.2 is back in quota, and after `05` §E's `validate --final`
  is OK.
- **Seat:** Mythos 5.2, fresh. It has not built or reviewed PR #988, PR #986 or this record, and it carries no
  context from them. It is **not** the seat that will make the chair's cold pass: a chair seat rules on nothing
  it reviewed (RLD:28876).
- **Reads once.** It may open the final record, the launch-time record, the span-directory file, the brief's
  launch copy, the allowlist, the enforcement profile file, the lead's launch note with the probe matrix's lines,
  the seat's output file, the rulings, and the code at `2d347f721`. It opens nothing under the restore, inventory
  or row-7 evidence roots, and no other custody root.
- **Inputs to hand it:**
  - ⟨record path⟩ at ⟨commit⟩, sha256 ⟨record sha256⟩;
  - the launch-time record ⟨path⟩, sha256 ⟨⟩, which is the allowlist's `input_record_sha256`;
  - ⟨span-dirs path⟩, sha256 ⟨⟩;
  - ⟨brief launch copy path⟩;
  - ⟨allowlist path⟩, and the exact `build` command that made it;
  - ⟨baselines path⟩, sha256 ⟨⟩;
  - ⟨profile path⟩;
  - ⟨launch note path⟩, holding the rehearsal's matrix lines and the wrong-profile run (04 §4);
  - ⟨seat output path⟩;
  - this page's template.
- **Output:** one page, below, written to ⟨page path⟩. The lead records its sha256 and commits it beside the record
  at ⟨page commit path⟩.

## The page (the reader copies from here and fills it)

```text
# lm-inst-01 input record: reader page (RL-232 section 1.1 item 4)

Reader: Mythos 5.2, fresh seat ⟨seat name⟩, ⟨date output⟩. One read. No custody file opened.
Record: ⟨record path⟩ at ⟨commit⟩, sha256 ⟨record sha256⟩.

Read: ⟨list⟩
Checked myself: ⟨list⟩
Not checked: ⟨list; at least: the truth of the review record's text beyond its consistency; verify-public's
reading of other phrasings; the real restore layout (RLD:29125)⟩

R1  Three hashes (RLD:29088)
    brief_sha256    ⟨record value⟩  = sha256(⟨brief launch copy⟩) ⟨computed⟩: PASS/FAIL
    sandbox_sha256  ⟨record value⟩  = sha256(⟨profile file⟩) ⟨computed⟩: PASS/FAIL
    output_sha256   ⟨record value⟩  = sha256(⟨seat output⟩) ⟨computed⟩: PASS/FAIL
    review_record equals the seat's output outside the three pins: PASS/FAIL
R2  The brief carries RL-184 section 3.3 with F01-F05, RL-194 conditions 5 and 6, RL-232 section 2.1's sample
    and RL-233 section 1's table verbatim (diff of each marked block against the cited RLD lines): PASS/FAIL
R3  The profile against item 3 (RLD:29090)
    sha256(launch-time record) = the allowlist's input_record_sha256 ⟨⟩: PASS/FAIL
    the allowlist rebuilt with the recorded build command, from the launch-time record and the span-dirs file,
    is byte-identical (sha256 ⟨⟩ = ⟨⟩), its mode is launch, and it names no control or sentinel: PASS/FAIL
    the profile ⟨mechanism⟩ realises those rules and no wider rule, with stat allowed on the canary's exact
    path only and listing by literal directory path only: PASS/FAIL ⟨how read⟩
    the launch note's rehearsal ends MATRIX PASS rehearsal, its wrong-profile run ends MATRIX STOP at a deny
    root's row: PASS/FAIL
R4  files_opened against the profile, and the matrix the seat ran
    seat_allowlist.py check --allowlist ⟨⟩ --launch-record ⟨⟩ --files-opened ⟨final record⟩:
    ⟨OK n path(s), 0 not allowed⟩ (it refuses a draft or rehearsal allowlist, another launch record, a record
    that is not final, a changed member, another span directory, or an empty account): PASS/FAIL
    header.command opens with the matrix lines: first CANARY REFUSED EPERM ⟨canary⟩ baseline=⟨⟩ identity=same
    peer=allowed profile=⟨sandbox_sha256⟩ witness=seatbelt:confined,denies-data,allows-metadata; then one
    POLICY DENIES … subtree=4x2 line per deny root and per synthetic name; then one POLICY ALLOWS line per
    allowlist file; last MATRIX PASS launch rows=⟨n⟩ allowlist=⟨allowlist sha256⟩ baselines=⟨baselines
    sha256⟩ profile=⟨sandbox_sha256⟩ witness=seatbelt:confined lines_sha256=⟨⟩: PASS/FAIL
    lines_sha256 = sha256 of the lines before it, each with a newline ⟨computed⟩; the row count equals the
    allowlist's (1 + deny roots + 3 roots + span directories + leg directories + files); every pin equals
    R1's and R3's: PASS/FAIL
R5  Each distinct shape and writer line against the code at 2d347f721 (RLD:21127)
    ⟨n⟩ distinct (F, shape, writer) triples; each writer line can write that shape: PASS/FAIL
    ⟨triples that fail, as F, shape, writer⟩
R6  The account of the five hand-table comparisons
    hand_tables names exactly the five sampled spans, in record order, each by row 7's two sha256: PASS/FAIL
    agreement words: ⟨five words⟩
R7  The record is final: validate --final OK; status final; todo empty; seat gpt-6.2-sol/openai: PASS/FAIL
    eligibility confirmation for a Sol seat with a two-family executor: ⟨cite⟩ (03, "Eligibility")
R8  Holds in the record: ⟨none / list⟩

RETURN items (empty on ACCEPT):
  - ⟨item⟩: concerns ⟨an input → research lead (RLD:29129) / the record's account → lead⟩

⟨ACCEPT or RETURN⟩
```

## How the verdict is formed

- **ACCEPT** only when R1 to R7 all PASS and R8 is empty. The last line is the single word `ACCEPT`.
- **RETURN** otherwise, with every failing line listed. The last line is the single word `RETURN`.
  - A RETURN that concerns an input, such as a refused receipt, a failed row, an inadmissible shape or a
    disagreeing hand table, goes to the chair as a count and a shape (RLD:29129).
  - A RETURN that concerns the record's own account, such as a hash, a copy or a missing pin, goes back to the
    lead. If that changes the record, the Sol check runs again and a fresh reader reads again (RLD:29494).
- **Not findings** (RLD:29125): the truth of a review record's text beyond what R1 to R6 test, `verify-public`'s
  reading of other phrasings, and the real restore layout. Those are the rehearsal's.
- **The page prints no value** from any receipt, inventory, leg record or row-7 file. Hashes, counts of checks,
  shapes, writer locations and verdict words only.

## What consumes the page

| Consumer | Uses |
|---|---|
| A10, the final manifest | `inputs.record` = {⟨record path⟩, ⟨record sha256⟩}, only after ACCEPT |
| A13, the chair's cold pass | ⟨record sha256⟩ and ⟨page sha256⟩ (RLD:28930, 29091) |
