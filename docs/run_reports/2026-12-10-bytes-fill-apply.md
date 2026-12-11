# Paper 1 BYTES fill application, 2026-12-10

The render entry point first checks the released analysis against the independent
twin. The optional registered manifest enables the compact table and its exact
string check. The apply entry point authenticates the checked bundle files,
regenerates the manuscript index and writes a new Markdown file and apply
report. It keeps pending markers and the existing Study 1 selection comments.
Optional X5 and figure inputs require their source digests.

The renderer and original test assertions came from `e44018e`. Main uses the
transitive reader arithmetic from that twin. The original campaign tests use a
temporary checkout at the same source revision. The renderer itself can run
from main with the pinned release files.

The three original renderer artifacts matched the detached source byte for
byte on a synthetic campaign. The synthetic manuscript passed the index
builder, Block 5 fill checker and Paper 1 consistency checker. The licence
checker reported two findings on the base and two after application.
The protected release rehearsal is recorded separately with structural counts.
Block 6 fill checking and the whole local test suite were not run.

## Fix round 1

An independent executing review examined `c744badab`. The review's findings
and the lead's dispositions are recorded below. The updated head awaits an
independent recheck.

| Finding | Disposition and evidence |
| --- | --- |
| F1 | Use the manuscript's location phrases for A1–A3 and boundary names for AWb and H3. The synthetic oracle checks the exact rendered copies and catches each label regression. |
| F2 | Build the bundle from inventory-bound synthetic summary records, then apply it. Compare exact branch copies with the manuscript's raw-record predicates. Individually reversed H1/H2, W1/W2 and A1b/AWb, forced rails answers and word labels, and forced the Table 9 note. Each mutation failed and was restored. A separate compact test also catches reading the word from the wrong boundary. The counterfactuals stub release and reader admission. The pinned campaign suite exercises both gates. |
| F3 | Register both shard weights. CI run 48726988594 reported 397.570 s for the unchanged lineage module and 0.264 s for the old apply module. The expanded apply module uses its five-run local median, 0.914 s, for scheduling. `tests.test_shard_tests` passed. |
| F4 | Restrict the protected rehearsal summary to the structural facts below. |
| F5 | Derive static byte spans from the original and check them in order, anchored at both ends. The verifier requires the exact checked BY-LABEL-1 clause at its manuscript-authored insertion point. The guard-removal mutation failed, and corruption of a static output byte caused refusal before either output file was written. |
| F6 | Refuse when the unavailable row requires F1 and the model estimates supply no non-computed primary fit-set model and reason. Both counterfactuals require a diagnostic identifying the boundary and the two records. |
| F7 | Rejected under D-161. Rewriting both payload and binding is deliberate operator forgery. |
| F8 | Append the checked BY-LABEL-1 clause to the H1 words paragraph. Keep the registered family-size sentence after the availability copies when the manuscript calls for it. Placement tests compare the applied text, and the checked payloads use the pinned renderer and reader. |
| F9 | Retain the checked supplement representation under the lead's disposition. |
| F10 | Retain the existing whitespace representation under the lead's disposition. |

Local synthetic checks passed for `tests.test_bytes_fill`, `tests.test_bytes_fill_apply`,
`tests.test_paper1_consistency` and `tests.test_shard_tests`. The protected
rehearsal exited 0. The renderer and compact reader checks passed, 22 branch
blocks were resolved, and five lead-owned slots are pending. The whole suite
runs in CI. The final-head CI, merged-tree suite evidence and cold final pass
are pending.

## Fix round 3

The full apply step now checks the X5 header and binds its registered answer at
each boundary to the same answer in the checked bundle. It also checks that
the pack-wide answer preserves MoE point availability. The contradictory
synthetic review case now refuses at the rails, naming the two values. Across
the nine-state matrix, 6,859 computed and 729 lead-pending outputs and their
receipts matched the prior head byte for byte using a common template.
All 39,797 availability-inconsistent computed cases refused.

The X5 CLI reserves exit 2 and the fixed refusal sentence for differences in
the recomputed registered words, answers or primary H2 intervals. An invalid
input, import failure or existing output path gives exit 1 and a diagnostic on
stderr. The four requested path-error probes had empty stdout. The good CLI
probe produced the same bytes as the earlier head.

P1b follows the run-in heading inline and the W6 family-size note follows
the last W6 paragraph. In the mixed one-pass case the sensitivity slot names
each boundary that has no two-pass subset, with the existing rows preserved.
The manuscript has 5,382 lines before and after. The regenerated index
matches a clean build and has SHA-256
`3ba84ba3421ca51e54cb980b28f23cf05fc675de06d6d4e862b7887cd144fb0f`.
All 71 tested mutations were killed, including Fable's N5, N7, N16 and R6.

The pass-2-only trace found a difference between the pinned programs. The
frozen analysis retains pass ID 2, while the twin numbers the sole collected
session as pass 1. The same synthetic session ID appears on both records.
The resulting cell and H1 key, status and word mismatches account for all 40
above-bar comparisons of 276,316. The pass-1-only control had zero above-bar
fields. The existing release-agreement hold stops the fill in the
pass-2-only world.

The downstream rehearsal at short-paper `08946002d` reran 37 synthetic worlds
with decimal spellings admitted by the pinned short fill. In 34 successful
fills, all 1,496 compared Table 5 cells matched exactly. The other three cases
refused upstream as expected. The original rehearsal's synthetic predictor
strings triggered the short fill's Table 5 predictor check in its first case.

Block 5 fill and Paper 1 consistency checks passed. Consistency reported
0 errors and 60 warnings. The licence check reported the two expected
baseline findings. The pin registry, shard timing and paper/ledger tests
passed. Five synthetic-only Python 3.13 runs per module passed. Process-wall
medians were 185.330 s for the renderer, 1.436 s for apply and 18.405 s for
Paper 1 exploration. The latter two are recorded as local timing weights.
The renderer retains its hosted scheduling weight. Verification was
synthetic desk work, with the broader suite left to CI.

## Delta check of round 3, dispositions, and the merge with main (lead, 2026-12-11)

A cold executing delta check (Fable) of round 3 at `2b8176d05` returned ADMIT with no blocking finding: no input
made the step print a sentence the registered analysis does not support, and none it should fill was refused.
It ran 2,986,713 bundle-by-stdout evaluations with none the wrong way, 111 named command-line cases and 4,226
fuzz runs of the pack-wide tool, and 851 of 852 stored worlds byte-identical to a prediction written from the
rulings (the remaining one had no fill at the previous head either).

Dispositions of its eight non-blocking items:

1. Empty released records printed the refusal sentence. **Fixed** (`ebc3adee2`): a record with no primary gross
   rows exits 1 naming the file; the new test fails on the unfixed tool (8 of 8 subtests).
2. Thirteen surviving mutants where the head behaves correctly and no test pins it. **Rejected**: the code is
   right on every such input the check built, the fill is a single dated run on digest-pinned inputs, and no
   further change to these scripts is planned before it.
3. The binding compares the three registered answers only. **As ruled** (R1); the digest pin on the tool's
   output is the guard.
4. Pack-wide word latitude. **Left**, as the check recommends.
5. Boundary order differs between the two forms of the one-pass paragraph. **Flag, not fixed**: one form prints
   in the paper, so no reader sees both orders.
6. A labelled boundary whose only lines belong to non-primary groups gets no phrase. **Unchanged**; the previous
   check's item 4, same disposition.
7. Two blank lines where the one-pass block moved. **Left**: cosmetic, and the line count is what the fill
   index records.
8. Outside this change: when a fit model is refused in both passes, the two analysis programs list different
   fit points at the fit-commit stage. **Deferred** to a post-paper lane on parity of the second program for
   rosters that did not occur. The real fit commitment was made on 3 December with all three fit models
   computed.

The pass-numbering difference traced in round 3 (R8) needs a first-pass session that is absent from the roster
altogether. All twelve real sessions were collected and count. With the first-pass session present and its cell
unusable, six synthetic campaigns through the real chain give the same pass key in both programs, 0 fields above
the bar, and a fill that exits 0.

Main (with PRs #1057 and #1058) is merged in at `4b1b1c806`. On the merged tree: the fill index regenerates to
the tracked bytes (sha256 `3ba84ba3421ca51e54cb980b28f23cf05fc675de06d6d4e862b7887cd144fb0f`, 5,382 lines),
the Block 5 fill check passes, the licence check reports 0 violations (the two baseline findings were main's and
PR #1058 removed them), and the consistency check reports 0 errors and 60 warnings. PR #1061's head merges on top
without conflict and changes no line number.
