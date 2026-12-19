# T17 S0 process census and managed application recovery, contract v1

Tier 2, physical_followups. Freeze before implementation. Applies
only to the first uncounted S0 attempt under items 810 and 813. No launch,
installation, host action, signature authority, quiet permission or retry.
The Air integration lead owns acceptance. Run the full contract cluster under
`tests/contracts/physical_followups/` for any cluster change.

## Authority and timing

Keep the [protocol](physical-followups.md), [storage conditions](physical-followups-storage.md),
[build exception](physical-followups-25G429.md) and [service interlock](physical-followups-interlock.md).
The adopted rules require one clean local non-model owner, real handoff,
preservation of work, all ordinary guards, no unrelated workloads, agents,
SSH or remote probes in the fence, Tailscale up, and watchdog exclusion
through recovery even on death, reboot or clock anomalies. A separate typed
release, verified terminal close and reserved end remain necessary. Nothing
here activates the old quiet-guard lease or changes the execution pin.

Control checks run at **admission** inside the service mutex before
reservation, **dispatch** on the same boot with the original owner after
preflight and quiet checks immediately before launch, and **close** locally
after independently established terminal stop. These are distinct one-shot
checks outside capture. Keep all frozen launcher checks and the cooperative
agent feed exactly as issued. No added in-fence polling, journal-triggered
scans, shim or supplementary sampling on the feed grid. Keep the ordinary
CPU measurements separate. A session running an agent bridge cannot start
or continue this work on the measurement host.

Before admission the operator independently saves work, ends agent sessions
and arranges any authorized ordinary app quits needed for a clean handoff.
The reservation API cannot order preparatory quits while deciding whether
to reserve. No setup effects until durable reservation. Keep unresolved
authority, busy apps, prompts, unfinished work and surviving helpers on
hold. Never force quit, signal, suppress jobs, change security settings or
disable connectivity to pass. Application reopening comes only after
independent resolution. Keep a separate pending list for this later work.
Storage, power, indexing and other safety debts still block resolution.

## Pure interface

`scripts.t17_census.clean(ctx, observed) -> bool` checks **one** boundary.
`scripts.t17_census.restored(ctx, observed) -> bool` reconciles managed
application evidence after resolution. Both are standard-library reducers
without CLI, implicit reads, clocks, callbacks, processes, host actions or
output. Return literal False silently on uncertainty, missing or extra data,
wrong types, or invalid context. Do not mutate inputs. A True records only
agreement with the supplied evidence for that boundary. It cannot establish
completeness, authenticate a source, release a lock, restore anything or arm.

The fixture dictionaries define the closed in-memory schema. Use plain dicts,
lists, strings, exact integers and stated nulls. Reject bool as integer,
invalid or duplicate identities, malformed digests and unsupported values.
Digest fields use 64 lowercase hexadecimal characters. Paths are absolute,
canonical, nonempty and case-preserving with no aliases, repeated or trailing
separators, dot components or controls. Identifiers are nonempty printable
strings. Compare allowed identities exactly. Refusal comparisons on names
and bundle IDs are case-insensitive. Preserve original private evidence.
The trusted reader bounds sizes, rejects duplicate serialized keys, verifies
stable source identity and parses authenticated records before reduction.

A trusted local adapter derives `ctx` from the exact release, reviewed
profiles, earlier boundary records and independently verified authority.
It obtains `observed` from fresh local sources. Never derive the policy
by copying the live observation. Never accept a caller's clear flag, a
self-declared role or a digest alone as authentication. The adapter owns
freshness, source coverage, controls across boundaries and clocks. The
following representation is a proposed interface, not new release policy.

* Both mappings carry the same `scope`. Match `attempt` T17-S0-a1,
  `release_sha256`, nonzero canonical boot UUID, positive local `uid` and
  login `session`, and `stage`. Only admission has null `reservation_sha256`.
  Dispatch, close and restore require the exact reserved digest. Use one
  normalized UUID spelling after verifying original records.
* Require `ctx.bounds_ns` and `observed.span_ns` to be ordered pairs of
  positive same-boot monotonic integers. Acquisition must fit inside the
  independently authorized current bracket, endpoints inclusive. Reject
  stale or replayed evidence. No inferred universal time-to-live.
* Both interfaces use the authenticated `ctx.apps` inventory below. An
  independently established empty roster is valid.

## Census

1. `observed.table` is the complete accepted user-space table of
   `[pid, birth_us, ppid, uid]` rows. PID and integer start time are positive,
   parent and uid nonnegative. Exclude only the kernel sentinel PID 0.
   Require distinct PIDs, root PID 1 with parent 0, complete acyclic parent
   links to it and no child born before its current parent. Each
   `observed.details` entry contains the independently revalidated `row`,
   `parent_birth_us` (0 at root) and `image`. Require exact one-to-one
   coverage irrespective of order. Missing, duplicate, unreadable, changed,
   reparented or disappeared rows refuse. The reader refuses unstable
   executable, zombie or ancestry evidence before reduction. Never use a
   replacement table to clear an ambiguous observation.
2. Each independently reviewed profile in `ctx.profiles` has `role`, `uid`
   and `image`. Match each process to exactly one such profile. Require
   `init` only at PID 1, uid 0, at least one exact `transport` for Tailscale,
   and exactly one `owner` at admission and dispatch or one `closer` at
   close, on the scoped uid. The other actor is absent. `ctx.chain` gives
   the independently bound actor and every parent as ordered
   `[pid, birth_us]` pairs through PID 1. Match it exactly. A `tool` must
   be a separately profiled child or descendant of this actor on its uid.
   No blanket exemptions for children, groups, ancestors or users.
   `base` covers reviewed ordinary platform or support images only.
3. An image contains the observed `executable`, `code_sha256` over its
   verified code identity, ordered outer-to-inner `bundles` of bundle IDs
   and `program`. Use a reviewed native code identity or a measured image,
   never just a name, team, display string or argv title. Resolve every
   enclosing GUI, helper, extension and service bundle even after reparenting.
   The adapter binds nested code and original bundle provenance to the
   identity. A native image has null program. For a shell, interpreter or
   wrapper require a separately verified program with `source` exactly
   `file`, canonical `entry`, `code_sha256` over the verified program and
   dependency closure, and `argv_sha256` over its exact invocation. Verify
   all layers of wrappers and runtime options. For v1 allow such programs
   only as the actor or its exact tool. Named Python, shell, Node, Bun and
   Deno runtimes including versioned executables cannot be native profiles.
   Reject inline, stdin-sourced, interactive, opaque or unbound code. Never
   infer loaded bytes from a path or argv, or infer redirection from a
   display string. If origin matters and cannot be proven, hold.
4. Apply independent `ctx.deny` lists even to a matched profile. Check
   `codes` for image and program digests, `bundles` against **every** bundle
   ID, and `names` against exact executable and program basenames plus all
   enclosing app stems, case-folded. Include all managed bundle IDs and
   image digests in the effective denial set. Cover installed agent GUIs,
   nested and detached helpers, CLIs, renamed or versioned code, model and
   language servers, SSH endpoints and competing work. The approved policy
   supplies the actual inventory. These lists supplement positive identity
   matching. Never restrict enumeration to name hits or reject arbitrary
   substrings in a path. Missing classification holds.
5. `observed.sessions` is the single scoped console session represented as
   `[[uid, session, "console"]]`. Require empty `observed.remote` (remote
   activity, probes or sessions) and `observed.jobs` (unresolved competing
   or automatic launch paths). Empty requires successful source acquisition.
   Keep ordinary system services and the protected watchdog in the reviewed
   baseline. An idle authorized listener is distinct from an SSH process,
   channel, pending probe, tunnel or session. A transport daemon alone cannot
   establish link health or absence of integrated SSH.
6. `ctx.routes` and `observed.routes` must match with exactly five digests.
   They bind independently reviewed control records for `watchdog` (the
   installed service mutex and durable exclusion), `console` (operator
   quiescence and controlled access), `remote` (all initiating peers,
   remote jobs and SSH paths), `login` (login, restore and reboot routes)
   and `services` (loaded and dormant launch jobs, scheduled tasks, helpers,
   respawn and service activation). Each identifies the reviewed controls,
   not a hash of a success flag. The adapter verifies the controls against
   current local evidence and stage before producing each binding. Recheck
   confinement of the watchdog under the admission lock and the same
   reservation thereafter. Zero live processes cannot clear a possible
   automatic restart. Every relevant route must be absent, inactive with
   demonstrably no applicable trigger, controlled by an authenticated
   operator agreement for exclusively manual actions, or serialized against
   the durable reservation at the actual entry edge. A manual promise cannot
   block automation. No new settings changes are implied.
7. `observed.quits` reconciles exactly the previously running managed apps.
   Require one `bundle`, `prior`, `quit_sha256` and `result` of
   `ordinary_exit` per such app. No force, prompt, uncertainty, duplicate,
   unrelated or missing receipt. These private records also bind user work
   preservation and verified helper exit. Refuse any prior live identity
   still in the table. Missing pre-isolation readiness prevents reservation.
   Loss of proof after intent retains isolation through local recovery.
   After possible dispatch, use only the approved safe stop and quarantine.

## Managed applications

The manifest tracks only apps managed for this attempt. Each row contains
`bundle`, installed app `path`, `code_sha256`, `prior` (original PID and
birth pair or null), authenticated `quit_sha256` (null only for originally
closed apps), and operator-approved `plan` of `reopen` or `leave_closed`.
Refuse duplicate bundle, path or live PID, or reopening an originally
closed app. Preserve the original inventory, prompts and refusal evidence.
Record an explicit decision to leave an app closed. No automatic relaunch.

After independent clearance only, `restored` requires stage `restore`,
matching `resolution_sha256` from context and observation, and the positive
`ctx.resolved_ns` no later than acquisition. Bind one observed event per
manifest entry, in any order. Match exact bundle, installed path, code and
plan. Each event carries a verified `record_sha256` and `current`. Require
a distinct fresh live PID and birth pair for each ordinary reopen and null
for a confirmed closed app. PID reuse with a newly proven birth is distinct
from retaining an original identity. Restoring from an installer, alias,
different version or changed login is outside this recovery path. Never
count two launches, a request alone, a prompt or an unknown state as
recovery. Keep unresolved app recovery visible for supervised follow-up.
Recovery of a failed attempt never changes its scientific disposition.

## Required integration evidence outside the reducers

The controller verifies typed authority, custody, all existing host and
timing checks, actual live identities and independent release. Prove sample
coverage with authenticated source tests. Exercise process churn, missing
permissions and loss of service state. Race every watchdog, helper, probe,
login and adoption path with admission, crash, expiry, reboot and recovery.
Require zero incompatible actions through restoration and reserved end.
Verify exit and actual descendants independently of snapshot membership.
An operator must keep manual routes quiescent through independent local
clearance. Refuse when any active automatic route lacks effective exclusion.
An endpoint census and the original feed cannot prove continuous absence.
The separate terminal verifier may rely on process exclusion only after
this wider evidence is independently accepted. Synthetic tests establish
none of these live conditions.

## Boundary amendment v2

Keep lowercase canonical boot spelling in this projection. Authenticate
raw sources in their original spelling and compare parsed UUIDs before
projecting. The storage comparator retains its required spelling.
Treat case and canonical Unicode variants of managed paths as aliases,
and apply the name exclusions to enclosing app, appex and xpc stems.
Refuse restoration receipts reused across quit, resolution and restore.
Add common compound interpreter suffixes and runtime wrappers to the
supplementary name guard. The independent code inventory remains mandatory.

No watchdog or interpreter exemption is added. A Python watchdog visible
in the table cannot use a native service profile. Its presence at an
incompatible boundary requires refusal. The running service must separately
satisfy the reviewed interlock, including during admission and recovery.
