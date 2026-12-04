# 2026-12-04 Paper 1 fill index review

PR #992 retargeted to main and rebased at `cf0691f54`, the merge of PR
#991, then updated the timing map at `59645c059`. After PRs #995 and #1001
landed, rebased onto `559a40bc7` and rebuilt the generated index from that
manuscript. The generator updates provenance pointers in the draft index.
Manuscript fills and renderer changes are separate PRs.

## Independent executing review

Opus 5.5, a non-author, reviewed head `7a647373f` on 4 December 2026 and
returned `ACCEPT_WITH_NITS`. The lead supplied the read-only review at
`op-review-pr992-1204/REPORT.md` in the shared scratch area. Its SHA-256
is `2d8064feaafbf888658bb9b20bb6abeeb156c31de4c298548fff2a034c96c42b`.
The review ran the generator on synthetic trees, checked the 27
accession sources against the public release record, and compared the
generated index before and after regeneration. The lead requested the
following dispositions on the rebased head.

| Finding | Disposition |
| --- | --- |
| F1 | Added specific sources for known-bytes, the registered cutoff, the frozen manifest and the release clause ahead of the general BYTES rule. Added RL-239's source for the per-model and per-boundary `h1.json` checks. Synthetic generator tests exercise all five routes. |
| F2 | The index now names `outputs.analysis_sha256` as the SHA-256 of the `analysis-output.sha256` inventory file. |
| F3 | The extension source names the pinned extension registration and RUN_STATE paragraph (0c-bis) alongside item 151. The generator uses the extension constant. |
| F4 | The twin source names RL-235 §4.2 and the fixed comparer counts in `outputs.comparisons`. |
| F5 | Informational. The unused Tier D variant retains its suite-derived campaign count. If that variant is used, the fill seat needs a ruling on which campaign set to count. |

## Verification

The focused tests run the actual generator on synthetic fill markers.
Regeneration is byte-identical and the current 27 accession rows match
the public record. The shard runner measured the new module at 0.032 s
locally on Python 3.13. The timing map uses that observation after the
first hosted quick run identified the missing module weight. The hosted
whole suite runs on the main-based PR
merge tree. The PR gate ledger records the CI-tested head. No restricted
output, registration-value data, live measurement or hardware was used.
