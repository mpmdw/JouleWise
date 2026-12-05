# lm-ctl-01 print specification, revision 13

RL-248 §1.2 governs this revision. It replaces the two sentences on the
hidden count in [revision 2](lm-ctl-01.print-spec.v2.md) §1, item 1.
Revision 2 is not edited.

## Envelope validation

Revision 2 §1, item 1, read: "Its `hidden_tokens` is an exact integer
equal to zero. A nonzero count or wrong count type fails
`envelope_counts`." Those two sentences are replaced by:

Its `hidden_tokens` is an exact nonnegative integer; a wrong type or a
negative value fails `envelope_counts`. It is the visible calls' logged
reasoning count. It is checked for type only and reaches no output.

## Acceptance

RL-248 §1.3 makes suite v3.2 the active acceptance in place of the v3.1
selection in [revision 3](lm-ctl-01.print-spec.v3.md):
`tests/contracts/cadence_looks/frozen_v3_2/SUITE-v3.2.sha256`, SHA-256
`18cbb50ba312b7dcdc14d99c6ed3da7dfc7a339fecf935b5f5148f3514c6f36e`.
Under RL-248 §1.4, revision 2's native case with hidden count 37 is
admitted and the count is absent from the row.
