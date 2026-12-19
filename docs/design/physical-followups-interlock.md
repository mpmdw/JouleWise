# T17 S0 watchdog exclusion, contract v1

Tier 2. The Air integration lead owns the physical_followups cluster. This is the
persistence and watchdog part of item 813. No release, installation, launcher,
monitor, signature authority, clock change or permission to collect. The S0
execution checkout and launcher stay frozen. Run every cluster change against
`tests/contracts/physical_followups/`.

## Boundary

A clean local controller and a separate local close verifier are the only
authorized writers. The persistence API has **no CLI**. The trusted installer
provisions the existing, private, empty regular service mutex and a new peer
file offline before the changed watchdog runs. Enrollment never runs at tick,
boot, failure or recovery. No lock replacement or truncation. Hold the service
flock from before the admission callback until the last durable write, or
refuse immediately on contention. The callback must verify the separate typed
release, policy, stop and veto sources, final live census, absence of any
controller, resident, job, SSH, old probe and restoration debt, and provide
fresh bounded epoch and monotonic observations. It runs synchronously in the
original process. Admission is a prerequisite to persistence. The first
potentially irreversible host action must follow **successful** durable return.
An attempted arm evaluation is independently recorded even on refusal.

1. `provision(root, release, opening_sha256)` binds a single authorized T17
   S0 attempt to the exact trusted release digest, a commitment to a fresh
   independent 32-byte recovery witness and both store identities. This
   commitment is supplied by the independent closer. The opening is never
   available to the setup owner. No defaults or re-provision over old custody.
2. `reserve(root, release, admit)` accepts only that release, in unused
   state, with a verified Admission including same-boot identity, the evidence
   digest, observed clocks and a precomputed latest end. Durable reservation
   spans preparation, dispatch, capture, all failure paths and recovery. There
   is no deadline, PID, fence-file or reboot escape. A partial write is held.
3. `resolve(root, release, verify)` requires the same service lock and release,
   the original opening and **separate** positive local verification. Its
   callback receives the exact reservation and returns a Clearance binding
   the reservation digest, boot, independently verified terminal and restored
   custody digests and observed clocks. Require both elapsed and wall time to
   reach the reserved end. Reject ambiguous, incomplete or replayed evidence.
   A verified safe recovery is distinct from successful data collection.
   Never resolve on timeout, loss of contact, an rc, a lone receipt, or a
   self-reported success flag. Opening is one-use and burned at resolution.
   Boot changes, damage and unavailable proof require separately supervised
   recovery. No repair, override, force-release, re-arm or second intent.
4. Use canonical, bounded, hash-linked append-only records in mirrored files.
   Require an absolute, owned, non-aliased root, regular private unlinked
   files on its device with stable identities, no-follow opens and nonblocking
   lock. Sync new names and data, using full sync for Darwin data. Refuse a
   torn write, divergent copies, bad identity, malformed or missing state.
   A failed sync never authorizes host action. Under uncertain persistence
   retain all evidence and require inspection. Trust the installed code,
   dedicated local verifier, filesystem and user account. Mirroring detects
   individual loss, not coordinated malicious replacement or rollback by
   that account. Keep independent Air release and attempt records.
5. On the installed machine the fixed production path is authoritative,
   independent of HOME, cwd, config and rehearsal roots. No alternate root
   bypass. On a non-deployed machine isolated rehearsal roots retain their
   ordinary behavior. Before any probe, supervisor, adoption, version check
   or spawn, acquire and check the service mutex even in dry-run. Retain
   through the original fork and supervisor lifetime. Revalidate before the
   remote and child edges. A reserved or indeterminate store suppresses all
   ticks without mutation, peer contact, agent work or signal. Read-only
   handoff inventories remain available. Normal checks resume only with
   positive unused or resolved state. Do not bypass the ordinary desk fence,
   plans, STOP or stand-down. No new periodic job or polling.

Caller obligations are enforceable at the controller integration boundary, not
claims about caller-supplied bytes. This storage layer cannot on its own
validate the physical facts, sign a release, close a window, transmit clearance
or authorize access to results. Deployment requires separate integration,
tests of authentic admission and close evidence, a reviewed recovery route,
verified clean service handoff, independent executing review, cold pass and
lead acceptance. Never activate it with an old service or an active resident.

## Durability and routing addendum v2

R1 reproduced an unsafe case. The second file write is visible before its
sync succeeds. Matching logs alone cannot grant permission. Use three
distinct fixed completion records, one per transition, in the same private
directory on the enrolled device. Hold the same exclusive flock throughout.
Never migrate a pre-addendum store, recreate a missing record or erase a
partial one. Deployment requires a fresh, separately authorized enrollment.

* Create the transition record exclusively as private 0600 before changing
  the logs. Reject a conflicting or later record. Synchronize the directory,
  append and fully sync both mirrors and fully sync the canonical completion
  bytes binding stage, file identity and exact resulting prefix. Read back
  every identity and byte, including previous completions, before publishing.
  Publish only after successful durability checks with a final descriptor
  mode change to 0400. This last bit grants visibility of already synchronized
  proof. Losing it after power loss **holds** the store. No permission relies
  on a future sync. An interrupted writer can lose its reply after publication.
  Never infer permission from the writer exit or retry a failed transition.
* Inspect the complete set before any service use and on each permit
  revalidation. Require exactly one published proof for each log prefix and
  no other stage. Missing, moved, extra, permissive, uncommitted or malformed
  proof, including at the next transition, means stop for inspection. Never
  continue after a failed directory, either mirror or proof sync. Do not
  silently repair mirrored truncation. Trust against coordinated rollback
  still requires the independent record.
* Existing production custody, including indeterminate or linked custody,
  is a deployment marker independent of both the installation plist and
  canonical checkout. Either of those markers still requires the interlock.
  Reject aliases, including a path resolving to an absent production target.
  Bind a live permit to both the actual storage root and fixed production
  root. If the permit becomes invalid, suppress further service writes
  including failure backoff, probes and child start. Preserve uncertain
  state for supervision. Require search access to path components and
  read access to the owned leaf, with no symlink traversal at any level.
* A failed enrollment can leave an orphan and is never automatically
  repaired. Changing device numbers, inodes or boot during quiet requires
  separately supervised recovery. Validate those failure paths at deployment.
  Only admission can precede reservation. A refused or interrupted admission
  callback has no authority to evaluate an arm or perform setup. The outer
  installation records admission refusals separately. The controller must
  consume its own durable evaluation record after reservation and **before**
  its first arm evaluation, even if it then refuses.

## One service activation, contract v3

The second review did not converge. The original lock and publication
requirements stay in force. During one activation permission can only be
lost. The first failed inspection, read error, wrong origin, mismatched
prefix or closed context permanently invalidates that permit. A later
successful filesystem read cannot revive it. A declined STOP check due to
uncertain custody must never be interpreted as permission to proceed.
A separately locked normal tick still requires an intact, positively
verified unused or resolved store. Only that fresh tick may reassess
ordinary service eligibility. There is no automatic arm retry.

The installation boundary includes all service operations, including
direct calls to the supervisor, adoption, the former rehearsal mutex and
the writer. An installed service never creates a missing lock. Require a
current permit on the one fixed service root for every mutation. Keep
the plan-specific abandonment writer narrowly confined to the validated
night path and require the same originating service permit. Never
substitute arbitrary storage or an independent plan-root service permit.

Check before each discrete effect, after intervening plan reads, clocks,
censuses, identity and process-tree reads and blocking callbacks. Cover
the remote check including dry runs, local census, executable version,
fork, start, adoption, a previously requested stand-down and each
individual process action. On an indeterminate permit stop the service
path before the next effect, even in error handling. Keep non-installed
rehearsal behavior. Model effects as synchronous calls. A permit cannot
recall a call already issued or prevent a concurrent writer outside the
trusted mutex. Installation requires exclusive control of those writers.

A resident may survive permission loss. The service must not touch it,
erase an uncertain starting marker or write a substitute success record.
A service hold or unexpected supervisor exit is a recovery obligation.
An independent local lead must account for the session, every possible
descendant and outstanding launch, establish safe recovery and prove
clean exclusion before any measurement admission. An elapsed timer, a
quiet tick, a missing file or restored access proves none of these.
No recovery action, installation or release is enabled by this contract.

## Service recovery and writer cases for contract v4

Retain the v3 one-activation rule. A missing first inspection or subsequent
loss in a tick reports a service hold with exit 3. A positively occupied
reservation stays quiet. An unreadable, partial, nonregular or unresolved
launch marker on an installed host requires independent reconciliation.
The starting supervisor can disappear while its child is still alive.
An uncertain spawn must never erase the marker or authorize a fresh
launch, drain or adoption. A valid, identified active child remains
eligible for the existing guarded adoption path. A read-only handoff
inventory remains available. The legacy reaper is not an inventory and
cannot run on a deployed host. There is no new handoff procedure here.

Apply the same production permission to each effect within nested service
calls. This includes boot probes, separate log opens, child creation, each
write and each directory sync. Close open descriptors unconditionally.
Refuse aliases, including links, alternate parent paths, case or Unicode
spellings and collisions with the service mutex, its peer or any interlock
proof or spend record. An exclusive file left by interruption cannot be
overwritten, removed without permission or interpreted as completed.
Unrelated concurrent writes remain outside the trust model. Require
exclusive custody before installation.

## Service recovery boundaries after the first v4 review

An installed service checks its launch marker before tick diagnostics.
A direct start requires an absent marker. Beginning exclusive publication
of STARTING commits the service to either a confirmed transition through
ACTIVE and the supervisor handoff or a recovery hold. This includes a
missing child, a failed process observation and interrupted marker or
state publication. Preserve the last evidence, invalidate the permit
before backoff, and stop with the existing service hold. An ACTIVE
marker still permits the normal guarded adoption check on a later tick.

Enrollment and quiet admission require an absent launch marker under
the permanent mutex. Inspect the entry without following it, including
before creating a peer and on both sides of the admission callback.
An unreadable name, dangling link or any marker, even an apparently
valid ACTIVE marker, requires independent reconciliation. Absence still
does not prove that the host is clean. A complete independent clearance
and the ordinary restoration checks remain mandatory.

For an installed service that finds a desk fence, take the launcher's
existing separate lock through the checked custody directory. Never
create or replace this lock from the service, even on stale cleanup.
Require an owned, single-link, canonical ordinary file, a nonblocking
exclusive lock and the same path identity after acquisition. Recheck
permission after acquisition, after reading the fence and after each
census. Hold on uncertainty. Preserve the service hold across error
handlers and close descriptors on every exit. A read-only check or dry
run cannot publish or remove a fence. The ordinary launcher still owns
publication. Keep isolated rehearsal behavior unchanged.
