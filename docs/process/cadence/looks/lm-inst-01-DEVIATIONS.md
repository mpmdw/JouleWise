# lm-inst-01: deviations

The deviations file of the description look `lm-inst-01` (research-lead decisions, RLD:22868). It holds dated
lines and ruling cites, and no value. The cold-pass ruling names this file's sha256 beside the final manifest's
(RL-190 section 3.5).

## 2026-12-03: RL-234 section 8

Ruling RL-234, "stage 2 native intake", on the audit branch at `8c726284d`. Its section 8 fixes five rows before
any F2 energy is read, and changes no estimator, threshold, population, print or sentence. The rows, verbatim:

1. DC-in is joined by the stream's RAW and monotonic pairs and `k`, not by the interim look's header offset.
2. The hold's start and `turn_start_s` are the leg record's monotonic stamps plus `k`. The interim look read the turn's wall stamp from a transcript-class file (`CLR:456-460`).
3. The interval ledger is an in-memory stamps decode, not RL-194b's pinned file.
4. A stamps-only pass runs before the reservation.
5. `rail_missing` is not supplied, the `clock` shift is zero, and coverage counts each channel against its own period in place of one `hold` period.

## 2026-11-19: RL-190 section 3.3

Piece 1's hand-read (RS411) was signed late. Queue b and the two later kits ran before the signature (RS465). The order of an operational gate was missed; no blinding rule was touched (RLD:22443-22445).
