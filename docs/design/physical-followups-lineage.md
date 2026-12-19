# Blind comparison of calibration histories

Proposed Tier 2 contract for physical follow-ups. D-109 R1–R2 still govern. Compare separately preserved exports before adjudicating lineage. A clean history, an exact pin, a common ancestor and a longest chain confer no authority. Never choose, truncate, merge, repair, reseed or rewrite a history. No trigger judgment, calibration transfer, registration, custody certification or release.

## Input and limits

`joulewise.followup_lineage.inventory_lineage(sources, *, baseline, max_bytes, max_records, max_pairs)` is a pure function. Supply a nonempty ordered sequence of triples of immutable bytes in this order.

1. The complete physical ledger.
2. The independent pin from the corresponding commit.
3. The working pin from the same export.

Use `None` for missing evidence. The caller separately retains source provenance, commit proof and any export digest. The function cannot authenticate that provenance. Supply an exact baseline as pin JSON bytes. Validate each pin with strict JSON and the ledger pin schema. Reject a malformed baseline or input shape with a fixed ValueError. Preserve missing and invalid source evidence in place.

Before parsing, enforce nonnegative integer caller limits, excluding booleans. Count all supplied triple bytes, all physical lines including unfinished tails once per distinct ledger byte string, and all unordered source pairs. Exceeding any limit raises `ValueError("lineage_budget")` without partial output. These are input limits, not a time guarantee.

## Comparison

Reuse the physical scanner once per distinct ledger byte string and the ledger's business-state checks. Include controls in sequence numbers. Respect authenticated quarantine gaps. Flag noncanonical admitted lines at their actual offsets. Preserve unresolved intents, residue, conflicts and open sessions. Never interpret intent targets as finalizations or rely solely on the terminal observation list. Authentication necessarily processes the embedded strings. Do not interpret, compare or display bound lexemes. No primary reads, custody traversal, Git, host probes, output streams or writes.

Return a deterministic JSON-compatible report. The only authority field is `authority="unresolved"`. Do not return raw identifiers, paths, hashes, timestamps, values or exceptions. Use one-based local ordinals by first appearance within each identity type. Keep this diagnostic private. Only synthetic examples are public.

* `sources` retains every input in order. Report the admitted receipt count `head`, supplied committed sequence `committed`, exact physical prefix membership `baseline`, sorted structural `issues`, and `state`. Keep the scanner and reducer reason codes plus `missing` or `noncanonical` as applicable. A missing ledger has unknown head, baseline and state. Pin comparisons describe admitted receipts only. For `pin_relation` use exact, physical_ahead, physical_behind, divergent, invalid, missing or unavailable. A shorter ledger alone cannot prove ancestry. Compare working bytes independently in `working_pin` as identical, different, missing, invalid or unavailable.
* `pairs` covers every zero-based left/right pair in order. Report raw `same_bytes` and the longest common receipt prefix `common` by digest at each sequence. Classify `relation` as equal, left_prefix, right_prefix, fork or unavailable. Missing input makes the comparison unknown. At each common prefix and source head, `state` gives open session and pending standalone reservation sequences in `open` and `pending`, and the outstanding intent sequence or null in `intent`.
* Each source's `sessions` identifies opening sequence, kind, declared count, state and exact terminal receipt, including abort. Its `attempts` preserves every reservation in receipt and declared-slot order, including imports and unused slots. Report reservation, slot ordinal, claim and finalization coordinates, separate attempt/content/epoch/T1 ordinals and disposition. Keep absent content null. Distinguish pending, reserved, unused and unresolved (abandoned) from recorded final classes. Include finalized slots even while open.
* Return sorted distinct ordinal lists. `attempt_conflicts` covers inconsistent epoch or T1 bindings and differing finalized content or classification per attempt. `content_conflicts` covers different epoch or classification per content. `copies` names content with multiple distinct attempts. A copy of a ledger creates no new attempt.

The synthetic contract tests fix field names and boundary cases. The inventory cannot establish completeness outside supplied exports. Resolve every divergent or incomplete history under the applicable authority before any future use.
