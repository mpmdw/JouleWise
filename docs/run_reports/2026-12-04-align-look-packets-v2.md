# 2026-12-04 ALIGN look packets v2 build

> The v2 build below is historical. RL-244 governs the current packets.
> See [v3 build and review handoff](#v3--rl-244-lean-rebuild).

4 December 2026 · Sol 6.2 builder · draft PR #1006.

The starting head was `cf97edc50d5b5d2c05e003b9848428b04fd6d68d`. RL-242 at audit
`2df78df253657adf944e5851e363ea581a7716bd` adopts SPEC-V2, SHA-256
`1dfc941c8c4cd232b4304884b203407377f19de2407d8f6bfefb4f6737b71892`.
The [rounds 1–3 report](2026-12-04-align-chain-packets.md) is historical evidence for
the superseded procedure.

- A02 gives each seat an offline VM, exact role copy manifest and preflight receipt.
  The executing manifest derives receipt, leg and inventory digests from the launch
  record's pins, and evidence digests from row 7. The reader checks the original
  exact manifest against the nonempty typed account, path and digest.
- A14 and B22 still verify exact publication immediately. Their notices bind the
  public SHA-256, observed Git blob and publication commit for the lead's later tree
  walk. The A15 and B22 anchor tally cites the public RS715 source.
- B23 supplies the lead's paired GitHub cutoff receipt and 16 routes. Cases E and H
  carry the exact RL-242 and RL-240 wording. Paper routing and the B23 ctl read
  depend on the pair. The A14 → A15 → B22 publication sequence can run before either
  controlling cutoff.

## Verification and handoff

The changed unittest module passed all 11 tests using fabricated records and Git
histories. The packet check verified nine marked ruling blocks, the exact E, H and
RL-241 wording, the 16 routes and the bridge frame and envelope. No local full
suite was run under the build's changed-tests-only limit.

The Air booted a synthetic Debian 13 ARM64 base under QEMU 11.0.3 with HVF and
utility priority. The scratch report at
`/Volumes/JW-EXT/scratch/sol-align-v2-build-1204/REPORT.md` records copy-in
rehearsals, hosted CI, and the build disposition of each of the 33 historical
findings. The lead owns admission of the live base and role inputs, the mixed-family
seat eligibility ruling and approval of the command route. The current GitHub
settings response shows admin enforcement off. The lead needs evidence of
continuous no-rewrite/no-delete protection for all actors before starting the
cutoff bracket. This affects B23.

Next, the lead dispatches the independent Claude-family executing review under
RL-242 item 5 on the pushed head and records the review and findings in the
full-tier gate ledger.

## v3 · RL-244 lean rebuild

4 December 2026 · Sol 6.2 builder · PR #1006. Source is RL-244 at audit
`7cb3950a816fcf110fbb336186e80567e31f19dc`, RLD:29942-30178. This round
started from `b2f493b19`.

- The packet's one Python tool builds the exact A02 copy-in allowlist and checks
  the typed account. Sol 6.2 uses the standard `sol_builder` route under the
  pinned `mythos-seat.sb`. The fresh Mythos reader checks the final record after
  the executing seat's copies are cleared.
- A14 and B22 verify publication with the two ruled commands. B23 uses the
  shared cutoff, the four lookup steps and three ruling skeletons. Its wording
  and disclosures follow RL-244 §§B and E.
- Neon's stale A14 reference and broken A02 references are corrected. The new
  regression test refuses a different valid stamped directory even when the
  canonical final record correctly says the original directory is gone.

### Acceptance for the independent executing review

RL-244 §D.2 item 8 calls for five checks on the final PR head:

1. The suite passes.
2. Search the packets for retired machinery and confirm any mention only records retirement.
3. Run the four lookup steps against main at a past instant and exercise add/remove/re-add
   in a disposable Git repository.
4. Compare the quoted sentences byte for byte with the pinned ruling.
5. Run allowlist build and check on a fabricated record, then verify refusal of an off-list
   path, a wrong digest and a swapped valid receipt directory.

The scratch build report at `/Volumes/JW-EXT/scratch/sol-align-v2-build-1204/REPORT.md`
carries the builder's verification and hosted evidence. The independent Claude-family
executing review and lead's gate dispositions follow this build.

## v3.1 · Opus executing review and narrow delta

4 December 2026 · Sol 6.2 builder · PR #1006. The lead assigned
`op-review-pr1006v3-1204/REPORT.md` on `ce1670d29c0598d21b5f8a477e5ece754e4feff0`
to ledger rows 1 and 4. The review returned CHANGES_REQUIRED. It disclosed
that its Opus 5.5 seat shared a model family with earlier builders and that
it was an Opus review. The lead verifies the v3.1 delta.

| Finding | Lead disposition and delta |
|---|---|
| 1 · MED | Use `sol_seat.sh` for the read-only review. Verify the pinned `mythos-seat.sb` hash before launch. The steward verifies no seat commit or push. |
| 2 · LOW | Compare every non-directory path before hashing, identifying non-regular entries so even a substituted listed path refuses. Cover symlinks and FIFOs in the packet regression test. |
| 3 · NIT | Point the brief directly to `inputs/`. |
| 4 · NIT | In the guarded step 1, refuse a GitHub error or empty cutoff commit before any tree lookup. |
| 5 · NIT | For sentence L, print the PST date of the first ancestry-confirmed main activity carrying the publication commit. |
| 6 · NIT | Assert the derived-allowlist refusal on a subset and a superset with their corresponding pins. |
| 7 · NIT | Credit Sol 6.2 for v2 and v3 in the PR body. Use the Sol trailer with the Claude-Session link on the delta commit. |

All 10 tests in the changed module passed locally. The strengthened test
kills M-derive. The Bash probes exercised a complete and empty cutoff row,
a GitHub failure after partial output, earliest publication ancestry, the
UTC-to-PST conversion and the profile digest mismatch. All 11 marked ruling
blocks remain byte-equal. The live launcher was inspected as code. The
builder's verification and CI evidence are in the v3.1 section of the
scratch report.
