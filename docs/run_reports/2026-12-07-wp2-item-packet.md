# 2026-12-07 · WP2 item packet renderer

Mission M0 found no active stop card. This was an Air-side tooling package
from the December 6 dispatch, §3.3 WP2, with the lead's two follow-up rulings.
The public examples were RUN_STATE items 751, 753, 754, 764, and 769.

`scripts/render_item_packet.py issue` reads one JSON object from stdin and
prints the heading, pointer, body, owner, and supersession list for lead review.
Set `campaign`, `span`, `pin`, `band`, `kind`, `action`,
`predecessor_item`, `continue_predicates`, `refusal_keys`, `pointer`, and
`digests`. Set both `arm_by` and `pointer.deadline` for an arm instruction.
The templates describe pending work and use `pointer.wait: "none"`.
Set `supersedes` to the preceding item number or numbers for a re-issue.

Each digest entry has `path` and `sha256`. An optional `commit` points to
the Git commit holding that source when it differs from the execution pin.
N1 needs the span `kit`, `queue`, and `kit_index`. A BYTES pack hand-off
needs its `pack_plan`. The renderer hashes regular files from the named
commits and checks its pointer with the existing parser before printing.
The lead publishes through `scripts/run_state_add.py`.

`replay-754` takes only `runtime_sha256`. It checks the full digest in public
item 753 at the pinned commit. The output is marked as a historical replay
and grants no authority to run a step. Issuance requires the source bytes.

Verification used a private TMPDIR and one unittest process. The first hosted
quick run flagged the standalone renderer test module because it had no
timing-map entry. The renderer tests now live in the existing typed-item
suite. The hosted fixture guard also flagged direct Git initialization.
The tests now use the shared disposable Git fixture helper. The focused
run passed 107 tests.

```sh
python3.13 -B -m unittest tests.test_run_state_items tests.test_gen_current tests.test_git_fixture_maintenance
```

An attempted local run of the shard timing test triggered whole-suite import
discovery and hit permission denials on archive path existence checks. No
restricted contents were returned. The replacement check used only the
discovered module paths and the timing map. All 565 module paths had coverage.

The focused scope followed the dispatch's local testing limit. The draft PR
is the hosted CI record.

The 751 abbreviation and a one-digit change to the full digest refused with
empty stdout. The 754 transcription replay rendered without a deadline.
Either deadline field alone and a one-second mismatch refused. Equivalent
offsets passed the pointer parser. The 764 → 769 case refused until item 764
was named in `supersedes`. Issuance tests used synthetic Git sources for S3,
S4, and BYTES hand-offs, including missing sources and digest mismatches.

The next step is the independent executing review of the draft. The lead
can render the operational S3, S4, and BYTES packets once the exact approved
source commits, predecessors, and arm-by times are named. No operational
packet was issued or validated on hardware in this run.

## Audit round 1

The independent audit at `5ebb99146` used synthetic Git fixtures and the
public attestation. The findings, reproductions, and dispositions are
recorded below for the lead's closing check.

| Finding | Disposition | Regression evidence |
| --- | --- | --- |
| HIGH · Mutable ref passes as an execution pin | Require the supplied name to equal Git's resolved full commit ID for both the execution pin and source overrides. | A 64-hex branch in a SHA-1 fixture refuses in both roles before and after moving between commits with different launcher bytes. |
| MED · Queue path retains a stale digest | Require the digest embedded in an N1 kit or queue filename to match the supplied SHA-256, then check the committed bytes. | A changed queue and a changed kit each refuse when placed at the old digest-bearing path, even with the new digest supplied. |
| MED · S3/S4 fixture uses the S0 deadline | Validate N1 deadlines against item 769's local band bounds and the span's earliest date in the verified queue. | December 7 at 13:47:10 PST passes for S3 and S4. The S0 deadline, one second after the counted-span cutoff, and the correct time one day early refuse. |
| MED · An existing but unrelated item can be superseded | Deferred to WP2 supersession target validation. The typed item record has no campaign or span fields. The lead must choose the binding to authoritative prior item identity before the renderer can verify that a target replaces the same instruction. | The reproduced case is item 769 naming 768 and leaving 764 issued. The lead's review still checks the target against the prior issue. |

Local verification used a private TMPDIR and one unittest process. The
three new regression methods failed at the prior behavior. The typed-item,
pointer, and Git fixture maintenance module suites passed all 110 tests
after the changes.

## Opus cross-family review

The independent review of `6d95dee85` on [PR #1047](https://github.com/mpmdw/JouleWise/pull/1047)
returned CHANGES. It used synthetic Git fixtures and public RUN_STATE.
The prior head's [Linux CI](https://github.com/mpmdw/JouleWise/actions/runs/47791489809)
passed all 20 jobs. The reviewer wrote none of the code.

| Finding | Disposition | Evidence |
| --- | --- | --- |
| F1 · Execution source override | Fixed | An overridden launcher at A refuses if its digest differs at execution pin B. The launcher at B passes. Ops source commits still work for staged kit data. The optional check of the kit's embedded freeze pin is separate. |
| F2 · N1 queue agreement and expiry | Fixed | Arm and capture-free packets refuse a queue naming a different kit. Ambiguous queue rows refuse. Arm deadlines after expiry or with an invalid queue expiry refuse. The instant equal to expiry passes. |
| F3 · Crashes counted as refusals | Fixed | Tests require exit 2, empty stdout, and one `REFUSED` line with the specific diagnostic. A traceback containing the expected words fails the helper. |
| F4 · Missing boundary cases | Fixed | Regressions cover shortened hexadecimal digests in both modes, N1 band limits, and each required smoke or BYTES predicate. They also cover supersession forms, refusal keys, kit paths, item 753's attestation, and pointer validation. |
| F5 · Supersession target identity | Deferred | Authoritative identity for prior instructions is separate work. The lead checks that each target is the prior issue for the same span. |
| F6 · BYTES cutoff | Fixed | A BYTES arm deadline must precede the shared exclusive T0 cutoff. The test brackets the instant and checks the equivalent UTC representation. |
| F7 · Test timing weight | Deferred | The timing-map file is outside WP2. Reweigh the typed-item suite during the next timing refresh. |
| F8 · Review links and gate ledger | Report reference fixed, ledger deferred | The audit findings are recorded here with the reviewed head and durable PR evidence. The lead records the final-head CI result in the gate ledger. |

The four new behavior tests failed before the implementation changes.
The focused command below passed all 121 tests in a private TMPDIR.
In a disposable copy, the 24 renderer tests passed without modification
and caught all 13 mutations that had survived the review, plus both
mutations that removed the check for a missing deadline field.

```sh
python3.13 -B -m unittest tests.test_run_state_items tests.test_gen_current tests.test_git_fixture_maintenance
```
