# 07. The fresh Mythos record reader: launch note and ACCEPT/RETURN page

**Binds:** RL-232 §1.1 item 4 (RLD:29091) as amended by RL-244 §C (RLD:30101-30108).
The fresh Mythos seat reads once before the manifest pins the final record. It checks the three pins,
the allowlist and typed account, the writer shapes at `2d347f721` (RLD:21127), and the five
hand-table comparisons. The cold pass cites the record and page SHA-256s. RL-232 §3
(RLD:29125, 29129) and RL-230 §5.3 item 1 (RLD:28876) apply.

## Launch note (for the lead)

- **When:** after 2026-12-07 21:00 PST, when Mythos 5.2 is back in quota, and after `05` §E's `validate --final`
  is OK.
- **Seat:** Mythos 5.2, fresh. It has not built or reviewed PR #988, PR #986 or this record, and it carries no
  context from them. It is **not** the seat that will make the chair's cold pass: a chair seat rules on nothing
  it reviewed (RLD:28876).
- **Reads once under `mythos_seat.sh`.** The lead has already removed the executing seat's `inputs/`
  as specified in 04 item 8. The reader opens no custody file.
- **Reader materials.** The final record at ⟨commit, path, sha256⟩; exact launch draft and span-directory
  map; the launch brief, approved support checksums and launch allowlist; the seat's output; the named
  rulings and exact writer and validator source files.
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
    sandbox_sha256  ⟨record value⟩  = sha256(⟨launch allowlist⟩) ⟨computed⟩: PASS/FAIL
    output_sha256   ⟨record value⟩  = sha256(⟨seat output⟩) ⟨computed⟩: PASS/FAIL
    review_record equals the seat's output outside the three pins: PASS/FAIL
R2  The brief carries RL-184 section 3.3 with F01-F05, RL-194 conditions 5 and 6, RL-232 section 2.1's sample
    and RL-233 section 1's table verbatim (diff of each marked block against the cited RLD lines): PASS/FAIL
R3  Launch allowlist (RLD:30097-30104)
    Launch draft, exact span-directory map and approved support checksums identified: PASS/FAIL
    Lead's source root and profile pin recorded in 04's launch note: PASS/FAIL
R4  Re-derived allowlist and typed files_opened (RLD:30102-30103)
    python3 -I -B ⟨source path⟩/seat_allowlist.py check --launch-record ⟨launch record⟩ \
      --span-dirs ⟨exact map⟩ --support ⟨support checksums⟩ --allowlist ⟨launch allowlist⟩ \
      --manifest-sha256 ⟨sandbox_sha256 from final record⟩ --files-opened ⟨final record⟩
    ⟨OK n files_opened path(s) and digest(s) match⟩: PASS/FAIL
R5  Each distinct shape and writer line against the code at 2d347f721 (RLD:21127)
    ⟨n⟩ distinct (F, shape, writer) triples; each writer line can write that shape: PASS/FAIL
    ⟨triples that fail, as F, shape, writer⟩
R6  The account of the five hand-table comparisons
    hand_tables names exactly the five sampled spans, in record order, each by row 7's two sha256: PASS/FAIL
    agreement words: ⟨five words⟩
R7  The record is final: validate --final OK; status final; todo empty; seat gpt-6.2-sol/openai: PASS/FAIL
    Sol 6.2 eligibility for the input record: RL-244 §C (RLD:30108).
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
  reading of other phrasings, and the real restore layout.
- **The page prints no value** from any receipt, inventory, leg record or row-7 file. Hashes, counts of checks,
  shapes, writer locations and verdict words only.

## What consumes the page

| Consumer | Uses |
|---|---|
| A10, the final manifest | `inputs.record` = {⟨record path⟩, ⟨record sha256⟩}, only after ACCEPT |
| A13, the chair's cold pass | ⟨record sha256⟩ and ⟨page sha256⟩ (RLD:28930, 29091) |
