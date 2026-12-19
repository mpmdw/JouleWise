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

## Complete diagnostic inventory v2

Independent tests found unlocated conflicts, duplicate reservations shown as
active and malformed tails obscuring earlier evidence. Keep all existing
restrictions. The byte limit includes the baseline once, plus all triple bytes
with multiplicity. Enforce it before parsing that baseline. The record limit
still counts every physical line once per distinct ledger, including residue.

Use one physical scan per distinct ledger. Only this private inventory may
opt into containing a malformed candidate line at its actual offset. Invalid
types, unrepresentable numbers, excessive nesting or failure to canonicalize
a candidate must leave the preceding verifiable prefix visible. Apply the
same containment to candidate controls during a bridge search. Do not alter
the ordinary ledger reader, repair, reference checker or approval behavior.
Require the existing complete bridge proof. Preserve existing intent semantics
including the distinction between contiguous and nonempty quarantine. A
physical receipt, a matched pin and a clean suffix grant no authority.

For each source, keep the original fields and add six fields.

* `bridges` lists the sequence `at` and authenticated residue length
  `bytes` for every admitted abandonment. A contiguous one has zero bytes.
  Do not present quarantined bytes as business evidence.
* `suffix` is null for missing data. Otherwise report the residue length in
  `bytes` and a `status` of malformed for invalid trailing data, unresolved
  for chain or protocol failures or an outstanding intent, and clean otherwise.
  Keep all structural reasons, including any from the prefix.
* `session_ordinals` aligns with the session openings and uses the full
  canonical session identity. `attempt_origins` aligns with reservation
  rows and distinguishes historical imports from live declarations.
* `finals` locates every admitted finalization in receipt order, including
  orphans and duplicates. Record `at`, the opaque attempt, content, artifact
  vector, epoch, T1 and session ordinals, declared slot position, origin,
  disposition and accepted or disputed status. Use each actual finalization's
  bindings, even when they contradict the reservation. Use null for absent
  content, empty vectors or inapplicable coordinates. Never invent a reservation.
* `claims` records each slot claim's sequence, opaque session, attempt and
  claim ordinals, declared slot position and accepted or disputed status.
  A durable intent alone creates no claim or finalization.

Give ordinals in first-seen order by input, sequence and declared slot.
For session rows require an accepted matching opening, identity and slot
before assigning a slot position. Mark claims and finals accepted only when
the business reducer admits that exact event. Include finalized slots while
the session is open. Preserve a claim on an unused aborted slot. Rejected
openings and reservations remain visible as rejected, never active or
pending at any prefix. Compute state at every prefix using accepted
reservations and their actual completion or abort boundaries.

Keep every conflict witness visible. A single attempt must also agree on
origin and the full artifact digest vector across its finalizations. Two
different attempts with identical content need not have identical auxiliary
artifacts. Retain the original content and copy rules. No comparison of
bound values, raw identifiers or custody locators is introduced. Preserve
all original files for separate adjudication.

## Limits of the comparison

A clean suffix means that no unconsumed bytes or outstanding intent remain.
It says nothing about how a candidate in a quarantined span failed. The
ordinary parser may raise where this diagnostic continues. Never substitute
this output for strict replay of each complete original. A failed strict
read or a contradictory session history stops use, including when the
diagnostic recovered later receipts. Preserve the originals and locate any
dispute by independently inspecting the admitted receipt sequence.

This is a comparison of attempts and their outcomes. A refused abort is
a session conflict and cannot supply an accepted terminal. Its position
and completed intent positions are not separate rows. Do not infer a gap
from an unlisted sequence. A bridge byte count covers the authenticated
residue only. It excludes any separate delimiter. Compare whole-file bytes
independently, including those delimiters. Working pin equality is byte
equality with the committed pin. No ancestry is implied when the commit
pin is missing. The independent reference check must establish both pins,
all receipt positions, custody and source identity before any adjudication.

The ordinary decode and shape checks retain their original call depth.
An export or outer sequence with an unrepresentable length refuses with
the same fixed input error as any other invalid shape.

### Shape and interpreter limits

Supply stable, finite sequences. Each export's three fields and the
source count must agree with the sequence lengths throughout enumeration.
On a count mismatch, refuse the entire input with the fixed shape error
before parsing any ledger or pin. The caller owns data acquisition and
must never supply untrusted executable adapters.

A diagnostic can depend on the interpreter and remaining stack depth.
At a shallow margin even a valid baseline can receive an input refusal,
or the entire prefix can be lost. At exhaustion an interpreter error
can escape. Treat all three as inconclusive and preserve the originals.
An unreadable candidate, including an intent target or a candidate
encountered while seeking an abandonment bridge, can be skipped only by
the diagnostic. The ordinary reader must retain its exact behavior.
A short prefix is never proof of a corrupt original. A clean diagnostic
does not prove readability either. Any later reference needs a fresh
strict replay of every original, and a disagreement prevents use.
