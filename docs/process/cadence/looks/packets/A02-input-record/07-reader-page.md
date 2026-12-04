# 07. The fresh Mythos record reader: launch note and ACCEPT/RETURN page

**Binds:** RL-232 §1.1 item 4 (RLD:29091) as amended by RL-242 item 1 (RLD:29683).
A fresh Mythos seat reads once before the manifest pins the final record. It checks the three
hashes, VM receipt and declared account, each distinct shape and writer line against the code
at `2d347f721` (RL-184 §3.3, RLD:21127), and the five hand-table comparisons. It writes one page
ending ACCEPT or RETURN. The cold pass cites the record's sha256 and the page's. RL-232 §3
(RLD:29125, 29129), RL-236a §5 (RLD:29558) and RL-230 §5.3 item 1 (RLD:28876) apply.

## Launch note (for the lead)

- **When:** after 2026-12-07 21:00 PST, when Mythos 5.2 is back in quota, and after `05` §E's `validate --final`
  is OK.
- **Seat:** Mythos 5.2, fresh. It has not built or reviewed PR #988, PR #986 or this record, and it carries no
  context from them. It is **not** the seat that will make the chair's cold pass: a chair seat rules on nothing
  it reviewed (RLD:28876).
- **Reads once in a fresh VM (04).** The lead prepares a reader-role manifest, fresh base copy and
  separate launch receipt. The copy contains no files under `restore/`, `sums/` or `evidence/`.
  The operator records this receipt's two preflight lines and provides them before any seat command.
  A failed preflight holds dispatch.
- **Admitted reader metadata and source:** the final record at ⟨commit, path, sha256⟩, the exact
  launch-time record and span-directory map, the filled launch brief, executing support list,
  executing manifest and completed VM receipt, the seat's output, synthetic rehearsal verdicts,
  eligibility confirmation, named rulings and exact writer and validator source files. Include
  this page and the recorded build command. Use 04's approved support paths and independent hashes.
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
    sandbox_sha256  ⟨record value⟩  = sha256(⟨executing VM receipt⟩) ⟨computed⟩: PASS/FAIL
    output_sha256   ⟨record value⟩  = sha256(⟨seat output⟩) ⟨computed⟩: PASS/FAIL
    review_record equals the seat's output outside the three pins: PASS/FAIL
R2  The brief carries RL-184 section 3.3 with F01-F05, RL-194 conditions 5 and 6, RL-232 section 2.1's sample
    and RL-233 section 1's table verbatim (diff of each marked block against the cited RLD lines): PASS/FAIL
R3  Offline VM receipts (RLD:29683)
    Executing receipt binds exact launch record, span-directory map, approved support list and
    copy-in manifest, image digest, clean admitted base and firmware, actual argv without NICs
    or shares, and guest account align. Its rehearsal covers pass and each refusal: PASS/FAIL
    Rebuild with 04's build --role executing command from the launch materials. The resulting
    bytes match the executing manifest and its receipt SHA-256: PASS/FAIL ⟨pins⟩
    Own receipt ⟨path and sha256⟩ and role manifest ⟨sha256⟩, verified copy-in and root absence:
    ⟨two preflight lines verbatim⟩. Manifest has no primary evidence paths: PASS/FAIL
R4  Typed files_opened against the executing manifest
    Run the staged tool:
    python3 -I -B ⟨source path⟩/seat_allowlist.py check --launch-record ⟨launch record⟩
      --span-dirs ⟨exact map⟩ --support ⟨executing support list⟩ --allowlist ⟨executing manifest⟩
      --manifest-sha256 ⟨executing receipt's manifest sha256⟩ --files-opened ⟨final record⟩
    ⟨OK n files_opened path(s) and digest(s) match⟩: PASS/FAIL
    header.command begins with the executing receipt's exact COPY-IN OK and
    RESTRICTED ROOTS ABSENT lines, with the same manifest digest, then the guest commands:
    PASS/FAIL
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
