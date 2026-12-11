# BYTES post hoc rule sensitivity

The program and this file were first committed on 11 December 2026 at
`1df080879`, after the registered results were released on 3 December.
The first revision (`7a74b44f5`) followed two independent reviews. This second
revision followed an executing delta check. Both revisions were made on
11 December 2026 before the lead or the paper’s writers had seen any held-out
result. The output is labelled post hoc and is printed whatever it shows.

Use the first, registered fit commitment and the original stage-2 inputs.
Report the combined-pass, gross, primary-selection H1 word for each held-out
model and the mixture-of-experts answer at rails, DC input and remainder
(called `rest` in the files). The registered line uses the committed fit
points and lines and the frozen evaluator. The program checks the primary
fit replay and the estimator SHA-256 in section 13 of the sealed
registration (`6731d5249`, `docs/registrations/bytes_pack_v1.md:384`).
Run with `/opt/homebrew/bin/python3.13`. The fit replay is exact, and the
review observed a refusal with Python 3.11.

## Variant A

**A: DC input from the meter alone (no battery term, battery edge allowance or battery-reading requirement)**

The 20 October draft (`d1223517f`,
`docs/registrations/bytes_pack_v1.md:29–30`) defines DC input as “the whole
machine's power on its USB-C charging cable, after the power adapter, from a
KM003C USB-C meter” and the remainder as “DC input minus rails”. Its edge
table (line 118) gives DC input “u, the meter edge term below” and the remainder
“rails anchor-shift bound + u”. Its drift rule (line 126) says “DC-input and
rest reference energies come from the references' released meter spans over
the whole request.”

Supply zero battery power on the meter sample clock for decode, its own idle,
and whole-request NEG-8 references. This removes signed battery energy and
the battery edge allowances, including the larger of the two edges for H2’s
offset calculation. A run or reference with intact meter samples keeps its DC
input when the missing battery reading was its only obstacle. Rebuild the fit
points and lines before evaluating held-out models. Verify exact identity of
rails H1 results and the mixture-of-experts answer between registered and A,
and between B and A+B.

## Variant B

**B: Qwen3-8B-8bit dropped (H1 family 18 per boundary; H2 divisors as available; 8, 8, 10 when every interval is available)**

The draft (`d1223517f`, `docs/registrations/bytes_pack_v1.md:53`) says of
Qwen3-8B-8bit, “If it is dropped, it is removed before registration, the
quantization sentence is deleted, the H1 family becomes 18 checks (§10) and H2
has three non-tier models (§9).” Section 10 (line 171) says “If 8B-8bit is
dropped, k = 6 × 3 = 18”. Line 172 gives the H2 divisors “with 8B-8bit dropped,
8, 8 and 10” and says “When D9 applies, k is counted from what is printed as
primary”.

Remove Qwen3-8B-8bit and its rows from the analysis, then use the reduced
roster for the statistical half-widths of all fit and held-out cells and for
evaluation. Keep the same three fit models, collected sessions and reference
requests. H2 uses the frozen rule for the number of primary intervals actually
available.

**A+B: both**

## Output

Give each model’s H1 word and each mixture-of-experts answer beside its
registered value. Count changed H1 words among cells with two words, by
boundary and in total. For mixture-of-experts answers, `answer_changed`
counts a move from no answer to an answer as a change. H1 reports that case
separately as “word on one line only”, including the dropped model when it
has a registered word. Report DC availability changes and the denominators
for runs and references common to both variants. Count each reference request
once per session even when it is used at both stages.

The TSV prints the measured and three rival intervals in joules per decode
pass to six decimals and log ratios to four decimals (sealed section 14).
The TSV summary and JSON give the H1 family size and actual H2 divisors.
The JSON also keeps full-precision values, the estimator and manifest
digests, the fit commitment digest, and the Python version. It records the
program digest, Git commit and Git status for the program and estimator
package before loading inputs.

Use `--released-stage2` to check exact equality of the registered replay.
For H1, compare only words and checks, including the intervals. The TSV’s
`registered_status` column gives the replay’s status label. Also compare the
three mixture-of-experts answers. When the committed primary fit lines are
absent and the replay has only a placeholder for a computed held-out point,
exempt that placeholder only if the release lists the boundary in
`unavailable.json` and has no primary held-out H1 rows there. A mismatch
produces both files with a mismatch label and a list of differences, then
exits nonzero. Zero resolved held-out H1 words also gives a nonzero exit.
Use `--fit-key-dir` for a separate fit key release.

## Scope

The row references below are from the Fable and Sol preregistration audits.

- The drift-transfer test (Test 7) has no alternative because no pass
  criterion was ever written (Fable S8, Sol 16).
- The reference-request span fix brought the code to the draft’s “whole
  request” text (Fable S7, Sol 14). The unreadable-reference rule preserves
  validity by dropping a request without a usable span (Fable S7, Sol 35).
- The meter edge-power rule stays as registered. The change can only widen
  DC-input and remainder intervals. The record shows no changed edge on the
  check sessions. This comparison makes no claim about its effect on the
  registered sessions (Fable S5, Sol 17).
- The dropped-meter-sample rule preserves validity because a dropped sample
  corrupts the meter integral (Fable S6, Sol 21).
- The below-minimum cell rule brought the code to the draft’s text (Fable
  S10, Sol 29).
- Contention remains a flag. The draft’s limit could not be evaluated
  because there was no receipt (Fable S11, Sol 31).
- Arming and custody gates decide whether a session exists. They do not
  enter the arithmetic (Fable S12, Sol 32–35).
- The pass-2 thermal window changed during collection. The registered output
  already prints the whole-span line beside it (Fable S14).
- The deadline change had no effect because no session took place after
  30 October (Fable S13).
