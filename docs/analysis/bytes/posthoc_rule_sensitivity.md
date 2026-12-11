# BYTES post hoc rule sensitivity

The program and this file were committed on 11 December 2026, after the
registered results were released on 3 December 2026 and before the lead or the
paper’s writers had seen them. The output is labelled post hoc and is printed
whatever it shows.

Use the first, registered fit commitment and the original stage-2 inputs. Report
the combined-pass, gross, primary-selection H1 word for each held-out model and
the answer over the three mixture-of-experts models at rails, DC input and
remainder (called `rest` in the files). The registered line uses the committed
fit points and lines and the frozen evaluator. The program checks that the
primary fit replay matches the commitment and that the estimator has the
SHA-256 in section 13 of the sealed registration (`6731d5249`,
`docs/registrations/bytes_pack_v1.md:384`).

## Variant A

The 20 October draft (`d1223517f`,
`docs/registrations/bytes_pack_v1.md:29–30`) defines DC input as “the whole
machine's power on its USB-C charging cable, after the power adapter, from a
KM003C USB-C meter” and the remainder as “DC input minus rails”. Its edge
table (line 118) gives DC input “u, the meter edge term below” and the remainder
“rails anchor-shift bound + u”. Its drift rule (line 126) says “DC-input and
rest reference energies come from the references' released meter spans over
the whole request.”

Set the signed battery power values to zero at the same valid poll timestamps
for decode, its own idle, and the whole-request NEG-8 reference calculations.
This removes the signed energy and the battery edge allowances, including
the larger of the two edges for H2’s offset calculation. Rebuild the fit
points and lines and evaluate the held-out points with the resulting meter
energies and allowances. Keep the same meter coverage, validity and
acceptance rules. Verify exact identity of the rails H1 results and the
mixture-of-experts answer between registered and A, and between B and A+B.

## Variant B

The draft (`d1223517f`, `docs/registrations/bytes_pack_v1.md:53`) says of
Qwen3-8B-8bit, “If it is dropped, it is removed before registration, the
quantization sentence is deleted, the H1 family becomes 18 checks (§10) and H2
has three non-tier models (§9).” Section 10 (line 171) says “If 8B-8bit is
dropped, k = 6 × 3 = 18”. Line 172 gives the H2 divisors “with 8B-8bit dropped,
8, 8 and 10” and says “When D9 applies, k is counted from what is printed as
primary”.

Remove Qwen3-8B-8bit and its rows, then use the reduced roster for the
statistical half-widths of all fit and held-out cells and for evaluation.
Keep the same three fit models, sessions, and reference requests. H2 uses
the frozen rule for the number of primary intervals actually available.
Variant A+B applies both input changes together.

## Output

The TSV and JSON give each model’s H1 word beside its registered word,
the count of changed H1 words, and each mixture-of-experts answer beside
its registered answer. The count compares cells with an H1 word on both
lines. The dropped model and cells without a word have a status and stay
outside the count. The TSV prints the measured and three rival intervals
in joules per decode pass to six decimals and the log ratios to four
decimals (sealed section 14). The JSON keeps full precision and records
the H1 family size and the actual H2 divisors. H2 coefficients are outside
this comparison.

## Scope

- Test 7 has no alternative because no pass criterion was written.
- The reference-span fix brought the code to the 20 October text.
- The meter edge rule stays as registered because its record shows the
  edge choice made no difference on the check sessions.
- Validity and arming gates are outside this comparison.
