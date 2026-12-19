# T17 S0 retained admission at each transaction

**PROVISIONAL.** Tier 2 in physical_followups. One integration contract for
[admission](physical-followups-t17-intake.md),
[dispatch](physical-followups-t17-dispatch.md) and
[close](physical-followups-t17-close.md). Applies only to the first
uncounted S0. Keep every existing gate. No enrollment, recovery authority,
launch, installation, measurement, change to the pinned runner or retry.

## Failure being prevented

The reservation commits to the admission envelope by digest. A different
console session, owner birth or control identity can otherwise appear
consistently in every later record. Replaying setup and stop against one
another cannot detect that change. Conversely, a coherent envelope can name
a different provisional journal. Require both checks at every edge.

## Independent retention

After admission and **before any setup effect**, the installation must
demonstrate durable, separately recoverable local custody and readback of all
four originals for both the owner and the independent closer. Include the
original approved state and pointer in that readback. Verify distinct
custody, stable identity, size limits, provenance, byte equality and the
provision line against the enrolled journal. Replay the original observed
scope and admission on each copy with `t17_intake.matches`. Refuse setup on
loss, uncertainty or disagreement. Neither process may acquire the other's
capability. The opening remains exclusively with the independent verifier.
No caller-supplied flag, synthetic record or local return value proves these
installation conditions.

Each transaction independently supplies the following plain dictionary as
the keyword-only argument `retained`. Missing, null, extra, mistyped or
contradictory evidence gives HOLD. Omission defaults to None so that an old
call cannot start an effect. The argument never comes from an installation
callback or a later observation.

| Key | Required value |
|---|---|
| `admission` | Exact sealed admission v2 bytes, including the original local observation |
| `state`, `current` | Exact historical state and pointer bytes authenticated at admission |
| `enrollment` | Original four strings `custody`, `release_sha256`, `opening_sha256`, `prefix_sha256` |

## Transaction checks

1. Preserve an exact, type-sensitive snapshot at entry. Bind it again inside
   the locked transaction before the first capability lookup, callback or
   new spend. Reject a change during acquisition, even a repair. Register
   the originals with the continuing journal gate through the final edge.
2. Against the freshly inspected mirror pair, compare all four enrollment
   fields with the actual provision. The prefix digest covers the original
   provision line including LF. Require the journal's actual release,
   commitment, path and UID. Never accept a prefix derived solely from
   admission or from another journal.
3. Reconstruct the expected common scope with the same complete replay
   as `t17_intake.matches`. Check the original release, held reservation,
   state, pointer, source digests, timing pairs, grant and actor at their
   historical instants. Do this before any role lookup or new spend and
   charge it to the setup budget. No network contact or repeated admission.
   Original authority cannot establish present permission. A later expiry
   cannot by itself prevent safe recovery.
4. Match attempt, release, reservation and admission digests, UID, session,
   owner PID and birth, control UUID and boot. Compare canonical boot UUID
   values while retaining each source spelling, as in the existing close
   contract. No other case equivalence. Preserve all signed bytes.
   * At dispatch compare the actual evaluation scope before the irreversible
     dispatch intent. Disagreement consumes the evaluation only. Keep exact
     confirmation and intent checks, including both clocks. Never move the
     replay between confirmation and send.
   * At recovery compare the actual stop scope before spending recovery,
     including refusal and undispatched paths. At resolution compare the
     independently replayed stop before reading recorded recovery, requesting
     operational evidence, finishing or opening. Check the later records
     against that same stop under the existing close contract.
5. Invalid retained inputs are custody failures. HOLD without a new spend,
   including on quarantined paths. Differences first visible in an observation
   halt the transaction at that point. Preserve every existing spend. A
   fault after crossing send still gives ATTEMPTED and never permits a
   second send. Mutation during recovery can leave recovery spent and
   unconfirmed. Never repeat it. No status authorizes automatic re-entry.

A hold with incomplete history keeps the service occupied. Recovery remains
an obligation. Keep a separately authorized supervised restoration procedure
available before isolation. If refusal preceded any recovery spend, the
independent lead must verify the intact prefix, the restored original
evidence, continued absence of active work and the current recovery authority
before any later intervention. A prior effect, ambiguous sync or missing
proof requires supervised inspection. No automatic repair or weaker fallback.

## Further consumers

`dispatched` and the operational reducers remain component checks.
A passing component cannot authorize restoration, release or acceptance.
The existing final seal covers `finish.scope`, including admission identity
and the bound session. No journal format changes. A trusted consumer must
check the actual resolved history, reproduce the seal and match that scope
to the independently retained admission and enrollment before structural
access or application restoration. Never treat a returned string, digest
alone or free-standing fixture as permission. The seal is necessary but
cannot establish physical provenance, process exit or application safety.

Use `test_t17_retained_transactions.py` and the joined transaction fixtures
as executable acceptance cases. Production custody, independent exit proof,
host source qualification and operator recovery remain separate gates.
