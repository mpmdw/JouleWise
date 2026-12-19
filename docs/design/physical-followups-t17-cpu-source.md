# T17 S0 CPU snapshot source v1

PROVISIONAL Tier 2 proposal for T17-S0-a1 only, items 810 and 813. Freeze with
`test_t17_cpu_source.py` before building. No release, observation, setup,
host action, launch, retry or access to outcomes. Keep the execution pin,
[CPU projection](physical-followups-t17-cpu.md), [process source](physical-followups-t17-pidreader.md)
and [census](physical-followups-t17-census.md) unchanged.

## One boundary

`scripts.t17_cpu_source.snapshot(ctx, record) -> dict | None` is a pure replay
of private evidence, with the exact `scripts.t17_cpu.project` context. Reject
uncertainty silently by returning `None`. Require plain built-in types and
exact keys throughout. Reject coercion and Boolean integers. No mutation,
printing, CLI, callbacks, clock reads or I/O. Import has no effects. The record has only the
fields below. A separately reviewed local owner authenticates all sources,
binds the same attempt, reservation, owner and boot, and keeps original bytes,
lengths and custody even on refusal. A successful replay proves consistency
only. Never accept a declaration of successful acquisition.

1. `started` precedes `boot_before` and one complete `before` KERN_PROC_ALL.
   `spawn_before` and `spawn_after` immediately bracket the direct spawn.
   `pid` is its returned child PID, distinct from every PID in either table.
   Require `argv` exactly `["/bin/ps","-Ao","pid=,ppid=,uid=,time=,pcpu="]`
   with `env` exactly `{"LC_ALL":"C","PATH":"/usr/bin:/bin"}`. The adapter
   verifies root-owned mode 0104755 system code and exact invocation. Use
   null stdin and separate private pipes. No shell, wrapper, inherited
   input or resident helper.
2. Immediately after spawn and before draining or reaping, obtain `child`,
   one exact 648-byte KERN_PROC_PID result for that PID. Stamp
   `identified` on return. Require a live row under the process source
   rules, P_EXEC set, no P_WEXIT, PID at least two,
   parent the context owner, real UID the scope UID, effective and saved
   UIDs zero and printed UID zero. Only the authenticated system ps child
   may use this observer binding. Require positive kernel birth in the
   inclusive spawn wall bracket with both endpoints floored to microseconds.
   A wait status, PID alone, zombie, launch timestamp or text row cannot
   replace this evidence.
3. Drain bounded `stdout` and `stderr` to EOF and reap only that child.
   Require `stderr == b""` and `waited == [pid, 0]` (returned PID and raw
   wait status). Stamp `reaped`, then take one complete `after` ALL and
   `boot_after`, then `finished`. Both boot UUIDs must match the context.
   Require exclusive parent ownership through reap. No alternate waiters,
   automatic reap, early poll or communicate. On any error, truncation,
   timeout, lost child or incomplete cleanup, preserve the hold. No retry,
   replacement table, signal or second observer.
4. All six stamps in the order above are [wall, monotonic, raw] positive
   int64 ns triples as in CPU v1, componentwise nondecreasing. Require
   the range of `raw - monotonic` to be at most 100,000,000 ns. Apply
   preflight completion, 600 s OFF, storage tick and 3,600 s budget as in
   CPU v1. The adapter checks the full clock history including inner
   stamps, actual deadline, sleep, wall changes and D-186 independently.
   Do not trim the observation or use midpoints.

## Join and output

Require exact bytes for the two tables, child and both streams. Apply
the process source ABI, size limits, live states, lifecycle, UID, identity and
iterative parent checks to both ALL tables. Compare full identities by PID,
including real and saved UIDs, P_EXEC and optional sentinel. Permit order
and scheduler noise. Reject any churn, reuse, missing row or birth after
`spawn_before`. Match the owner PID and birth to the context and
all three owner UIDs to the scope UID. No process path or argument scans.

Use nonempty stdout under 10,000,000 bytes. Each row has exactly five
ASCII fields separated by one or more spaces, optional outer spaces and
a mandatory LF. No headers, blank lines, other whitespace, controls or
duplicates. PID, PPID and UID are canonical unsigned decimal up to 2147483647,
except UID `-2` maps only to 4294967294. No modular wrapping. TIME matches
`[0-9]{1,9}:[0-5][0-9][.][0-9]{2}`. Convert minutes, seconds and hundredths
with integer arithmetic into nonnegative signed int64 ns. Preserve pcpu
matching `[0-9]+[.][0-9]` exactly, at most 64 bytes. Reject missing,
unknown, coarse or overflowing values. Never clamp, round or fill in zero.

Require each positive kernel PID and the child exactly once in stdout and
no other positive PID. Match every PPID and effective UID. Include PID 0
only if actually printed with matching kernel evidence, root UID and PPID
zero. Its absence from stdout alone is allowed. Never synthesize kernel
CPU. In stdout order emit CPU v1 `processes` with kernel `pid, birth_us,
ppid, uid` and printed `pcpu, cpu_ns`, including the observer and owner.
Return only `boot, started, finished, processes, source_sha256, diagnostics`
with copied values and `diagnostics=None`. For `source_sha256` replace the
five byte fields in a record copy by their lowercase SHA-256 hex digests.
Hash the ASCII JSON of `["joulewise.t17.s0.a1.cpu_source.v1",ctx,copy]`
with sorted keys, compact separators and no final newline, in lowercase hex.

Pass every ordered boundary to the unchanged `project(ctx, snapshots)`.
On missingness, refuse the sequence. Only the reducer judges intervals,
including full TIME for new identities, carried departures, strict endpoint
pcpu and the 10 ms charge over 60 s. No role, name, UID or observer waivers.

## Separate qualification before use

On the Pro with build 25G429 qualify timestamps, counter access across
UIDs, TIME quantization, grammar, executable identity and credentials,
live child timing and raw capture.
A printed zero alone cannot distinguish genuine zero from hidden data.
Keep the gate closed if access is unproven. A short-lived child can exit
before identification. Refuse even an unreaped zombie with matching
birth. Use one live read only, without prefill or a second attempt. Check
final wait4 usage against self-sample cost as a qualification diagnostic
only. Post-sample CPU and unseen short-lived work remain unknown.
Preserve all independent census, custody,
clock, owner, launch and in-span checks. No hardware validation here.
