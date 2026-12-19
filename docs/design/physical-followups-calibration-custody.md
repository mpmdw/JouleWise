# Calibration custody for the physical follow-ups, contract v1

Tier 2, physical_followups cluster. Prospective refusal and authentication work
under item 813. No observation, authority to read new bounds, registration,
transfer of calibration, new estimator, changed historical response threshold
or approval to run. A changed operating system can also change the sampler.
The sampler hash is a per-slot T1 binding in addition to the six epoch fields.
The legacy dated directive and the 25G83 registrations do not extend to
25G429. Changing a date, input digest or historical acceptance cannot confer
a new authority.

* Keep the legacy continuation issuer, S9 witness, registration check and
  acceptance-generation path closed to 25G429. Check membership across the
  named sessions, including reserved opportunities and invalid or unresolved
  rows, before primary member reads, value output, statistics or creation of
  any candidate. Check both recorded epoch and T1. No change to historical
  Revision 5 or 6, n24 or synthetic successor comparisons on other builds.
  Preserve the existing harvest refusal. Keep the active registry unchanged.
* For any continuation cross-checked against a snapshot, authenticate the
  **actual receipt at the declared one-based sequence** and require the
  named session to have terminated in that prefix. Match the stored head
  digest there. Later authentic extensions remain eligible. Equal heights,
  equal attempt tables and equal content IDs can exist on distinct histories.
  No-snapshot diagnostics and existing fail-closed stale-pin rules stand.
* Introduce a stricter follow-up consumer, without modifying the frozen
  battery source. `joulewise.followup_calibration.authenticate_harvest(root,
  *, snapshot, session_id, preregistration_sha256)` uses the existing
  authenticated verdict as its only replay entry. Check the exact same file
  digest, policy, session kind, terminal state, declared and finalized slot
  identities and attempts, and receipt at the committed verdict's sequence
  including that session's terminal receipt. Reject missing or contradictory
  evidence with BatteryVerdictRefusal. Return the authenticated verdict
  unchanged, including a non-pass. This helper does not qualify a registration,
  source tree, history or capture, and a returned non-pass never authorizes
  reading a bound. Use synthetic histories only in tests.
* In any later comparison require independently approved bytes for the exact
  epoch **and** changed sampler, applicable storage rule, full T1 and custody,
  terminal ledger, governed battery harvest and authenticated unanimous pass
  before any value is used. Preserve the existing exact arithmetic and all
  assignments. A new comparison or derivation needs a separately frozen
  contract and positive controls. No new generation or equivalence route is
  enabled by this change.

Run the shared contracts, existing battery source-freeze, ledger, continuation,
equivalence and generation tests. Keep every refusal and historical witness.
