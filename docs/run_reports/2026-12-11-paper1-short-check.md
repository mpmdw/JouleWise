# Paper 1 short manuscript checker · 2026-12-11

## Fix round 1

Amendment 1 supersedes the initial implementation decisions below. The fix
round started at 752e43f4d5b6721ac8f5cefb59444241bf6bd024.

| Finding | Disposition and regression |
| --- | --- |
| H1–H2 | Detect unclosed HTML comments and fenced blocks. Preserve inline code with literal comment delimiters. Covered by targeted manuscript tests. |
| H3–H4 | Locate evidence in visible source text read from the reference checkout's Git HEAD. Reject manuscript, input ledgers, seat paths, untracked files and non-regular Git entries. Covered by hidden-excerpt and committed-source tests. |
| H5 | Restrict operands to verified copy and count rows. Allow algebra over these operands and emit a derivations listing for review. Covered by operand kind, coverage and listing tests. |
| H6, M2 | Check whole names and the printed positions of structural labels. Keep the census. Covered by prose, table, identifier and structural-position tests. |
| H7, M7 | Scan the amended number-word inventory. Accept an optional count row for “one.” Covered by inventory and optional-count tests. |
| M1 | Mark matching numerals and table columns in the copy review. Covered by the wrong-column fixture. |
| M3–M4 | Preserve scientific notation as a single numeral. Accept powers of ten and named rounding modes with exact arithmetic. Covered by notation, conversion and rounding fixtures. |
| M5–M6 | Accept table-escaped pipes and space-bearing marker keys. Preserve quotes in plain TSV and continue after a malformed field count. Covered by marker-key and quote fixtures. |
| M8 | Use one bare key per marker and the short column header. Allow auxiliary keys referenced by a used marker. Validate the number and distinctness of PICK conditions. Covered by registry and condition tests. |
| L1, L3, L7, L8 | Apply the amended sign and rounding syntax. Add specific regressions for a lost hyphen-minus and identical PICK conditions. |
| L2 | Refuse recognizable residual markers in final mode, including case variants and single-brace openers. |
| L4–L5 | Leave link-title handling and whole-context editorial review for the assembled manuscript pass. |
| L6 | Keep rejecting ambiguous locators. Use a unique enclosing heading for repeated captions or headings. |

The findings probes used their original payloads. A second replay committed
the synthetic source files so the new Git check did not obscure downstream
findings. The amended checker accepts the old constant-expression shapes when
they use verified operands and name the rounding mode. The derivations listing
exposes that algebra for the Appendix C review. The wrong-column probe also
passes exact character comparison, and the new review listing identifies
the scatter-floor column.

Masked draft runs against the full report at
8a9ae146e651575111673ef26a235517544ec9b6 reported 56, 39, 21 and 86 failures
for the front, methods, Study 1 and Study 2 packages respectively.
The drafts predate Amendment 1. Common follow-up edits are adding a named
rounding mode, splitting rows that span several numerals, changing the marker
header and citing tracked source evidence.

Local Python 3.13 verification passed all 44 checker tests and eight shard
tests. Five checker-only runs took 6.919, 6.931, 8.933, 8.950 and 9.114 s.
The shard timing map records the median of 8.933 s. Local verification used
synthetic fixtures and masked desk inputs. The whole suite, final-head
independent review, cold review, and the assembled or filled manuscript remain
lead or CI gates.

## Initial build at 752e43f4

The short-paper source ledger and masked-marker conventions govern this desk
task. Mission M0 found no active stop card. RUN_STATE item 806 leaves the Mac in
Paper 1 desk mode. The implementation branch starts at main
8a9ae146e651575111673ef26a235517544ec9b6.

The checker locates numerals in the short manuscript, verifies their ledger
rows, and reports the census of names and structural numbers. The existing
full-report checks remain the source of authority for the full report itself.
Run the checker with

    python3.13 -B scripts/paper1_short_check.py --repo-root PATH \
      --short PATH --sources PATH --sources PATH --markers PATH --mode masked --json

After the fill, use final mode. The default manuscript and source-ledger glob
are under docs/paper/paper1. JSON and human output carry failures, tie flags,
numeral positions, and the census. A flag alone exits zero.

## Decisions I made

- Printed strings omit units, including the percent sign, and preserve signs,
  commas, case and decimal places. Each endpoint of a range has its own row.
  Model names and identifiers get a row per numeral. Version strings can be a
  single dotted token. An explicit unit in a table column header applies to bare
  numeric cells in that column.
- Context is verbatim Markdown. A row with a single possible occurrence can
  distinguish a repeated context. Identical rows covering a fully repeated
  context pair in ledger order with occurrences in reading order. Each row
  still needs its own ID. The census preserves context for review.
- A heading locator covers its section through the next heading at the same or
  higher level. A caption locator covers its caption and associated pipe table.
  Comments can separate the table from its caption. For line-oriented sources
  without headings or captions, a unique line prefix can locate a source.
  Source files are read under the supplied checkout root. The caller supplies
  the checkout that contains the intended full report and tracked sources.
- Copy and count excerpts are single-line fragments of at least 20 characters.
  The printed token must fit fully inside the excerpt, even when the excerpt
  ends in the middle of the actual source token. For counts, the excerpt
  identifies evidence and the author checks the enumeration.
- A copy row with blank context is a source-only operand when a derivation
  references it. A derived row contains an expression followed by a rounding
  clause, for example w3-014 / w3-015; 2 dp. The expression grammar is

      expression = product (("+" | "-") product)*
      product    = atom (("*" | "/") atom)*
      atom       = ROW-ID | ("+" | "-") atom | "(" expression ")"
                 | "abs(" expression ")"
                 | ("min(" | "max(") expression "," expression ("," expression)* ")"

  The clause may also follow the expression separated by whitespace. Operands
  use the values as printed. Decimal integers retain the numerator and
  denominator through division so exact ties and recurring intermediate
  quotients are handled without an intermediate rounding step. The final
  half-even rounding uses the printed decimal places. A tie has both candidates
  in the flag. The only numerical checks are exact source spelling and the
  specified derived rounding.
- The marker file identifies COPY and PICK by key or full opening marker. Each
  COPY key has one entry. Each PICK has one entry per alternative, in paper
  order, with a distinct condition. The checker scans every alternative and
  validates their registration. The writer and integrator check that the
  conditions are exhaustive and exclusive and assess whether the printed
  alternatives read correctly. Final mode rejects residual markers.

## Verification

All commands used the assigned scratch clone. Python ran with a seat-local
TMPDIR and JW_B5_SYNTHETIC_ONLY=1.

- python3.13 -B -m unittest tests.test_paper1_short_check passed 23 synthetic
  tests. Five final timing runs took 0.043, 0.043, 0.043, 0.041 and 0.042 s.
  The timing map records their median, 0.043 s.
- python3.13 -B -m unittest tests.test_shard_tests passed all eight tests,
  including the timing coverage guard.
- Five in-memory mutations were individually caught by the corresponding
  test. They allowed substring copy matches, took the first duplicate excerpt,
  rounded every tie upward, allowed units on name/structural rows, and skipped
  the second PICK alternative. Each mutated checker was discarded.
- A masked writer draft exposed the comment between a pipe table and a trailing
  caption. The synthetic caption test now reproduces that shape and the checker
  traces the source across the comment.
- git diff --check passed.

The whole suite, an independent executing review, a cold review, the assembled
short manuscript and a final filled manuscript were not run here. The changes
do not run any measurement or change source analysis. The lead owns review,
review disposition, final manuscript verification and the merge.
