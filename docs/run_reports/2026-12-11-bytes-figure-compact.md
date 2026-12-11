# Compact processor-rails figure for the short paper, 2026-12-11

`scripts/bytes_figures.py` gains an opt-in flag, `--compact-rails`. With it the
renderer also writes `bytes-h1-compact.pdf`, `.png` and `.caption.md`: the
processor-rails panel of the Study 2 held-out figure at 6.55 by 3.15 inches,
the page-wide size the short paper prints. Without the flag nothing changes.
No BYTES result appears in this change; every input was a synthetic fixture.

The build seat (Astra 6.2) reported 23 tests passing, ten synthetic previews
with no overlapping or off-canvas text, and standard outputs byte-identical
to main's apart from the renderer digest in the provenance file.

## Independent executing review (Opus 5.5, head 98cd2121f)

The reviewer compared the compact figure with the standard figure in 18
synthetic worlds, 7 of its own. Every plotted value, filled or hollow mark,
colour, slot string, axis limit and tick, and every printed text was equal.
It then applied one-change breaks to the compact code and ran the tests.

| Finding | Disposition and evidence |
| --- | --- |
| F1. The compact test compared element names, never plotted values. Eleven of the breaks passed all 23 tests, including a value moved by 10% and filled and hollow marks swapped. | Fixed at cfafc9247. The test now compares the compact figure with the standard one on line data, markers, colours, interval segments, shading, axes and legend text, tick labels and the figure text. Plotted data are compared exactly: the two figures run the same code on the same inputs, so identity is the property. A commitment-flagged world was added. All 18 breaks in the reviewer's file now fail a test. |
| F2. Signed readings of 13 or more characters overlap the next slot. | Rejected. It needs a rails energy of 10,000 J per decode pass; these are about 0.01 to 1 J. |
| F3. The fallback font for exponent-form ratios is smaller than its nominal size. | Rejected. It needs a fit ratio of at least 1000 or below 0.0001; the predictors span at most 71-fold. |
| F4. The 7.5 pt bar was a bare number, and tests named "clearance" accept touching boxes. | Fixed at cfafc9247. The bar is the renderer's own `PRINT_FONT`; the tests are named "no overlap". |
| F5. The compact caption file opened with a sentence about a DC-input panel that the compact figure does not show. | Fixed at cfafc9247. The compact caption is the standard rails caption without that sentence. The standard caption file is unchanged. |

## Lead's verification (head cfafc9247)

Run from an export of the head with the reviewer's break list:
`tests.test_bytes_figures`, 23 tests, OK. Five of the breaks that had passed
before (value moved 10%, filled and hollow swapped, signed reading doubled,
shading drawn white, commitment stamp dropped) each now fail
`test_compact_rails_matches_standard_content_and_has_no_overlap`.

The build seat's fix report lists all 18 breaks as caught and 135 standard
PDF, PNG and caption files as byte-identical to main's across nine synthetic
inputs.

## Cold final pass (Fable 5.2, head cfafc9247)

Verdict: admit with corrections. The pass rendered 13 synthetic worlds of
its own. The compact figure equalled the standard rails panel in all of
them, 208 standard output files were byte-identical with the flag off, no
text overlapped, and no text was under 7.5 pt at the 6.55 inch print width.

| Finding | Disposition and evidence |
| --- | --- |
| C1. The compact caption carried the full report's literal "(Figure 4)". | Fixed at ddab40715. The compact caption drops it, and a test rejects any numbered Figure or Table reference in the compact caption. |
| C2. Readings at or below zero are printed as a stack of signed numbers under each model, and nothing said which row is which series. | Fixed at ddab40715. The compact caption states the row order (measured, active bytes, resident size, time: the legend order). |
| C3. The vertical scale is the one shared with the full report's DC-input panel, so the strip marked "≤ 0" can be empty in the compact figure, and nothing said why. | Fixed at ddab40715. The compact caption says the scale is shared and that the strip can be empty. |
| C4. Seven of the pass's 25 one-change breaks passed all tests (signed reading under the wrong model, caret mid-plot, shading over the marks, stack order reversed, marks or signed readings fully transparent, interval bars of zero width). | Fixed at ddab40715. The content comparison now covers anchor position, visibility, transparency, drawing order and line width. The build seat reports all 25 and the earlier 18 caught. |
| C5. The 7.5 pt bar did not say at what printed width. | Fixed at ddab40715. The comment states the 6.55 inch placement and that the size scales with the printed width. |

## Lead's verification (head ddab40715)

Run from an export of the head: `tests.test_bytes_figures`, 23 tests, OK.
Four of the cold pass's surviving breaks, applied one at a time (signed
reading under the next model, caret mid-plot, shading over the marks, stack
order reversed), each now fail a test. The renderer change in this round is
confined to caption assembly: the standard captions are built from the same
parts in the same order, and the build seat's 135-file comparison with main
was repeated and is byte-identical.

## What each check caught

- Executing review: tests that compared names, not values (F1).
- Cold pass: a wrong figure number in the caption (C1), two unexplained
  elements of the figure (C2, C3), seven more undetected breaks (C4).
- No check found a difference between the compact figure and the standard
  panel on any synthetic input.
