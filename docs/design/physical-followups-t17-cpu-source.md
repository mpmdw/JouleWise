# T17 S0 CPU snapshot source v2

PROVISIONAL Tier 2 proposal for T17-S0-a1 only, items 810, 813 and 814. Freeze
with `test_t17_cpu_source.py` and `test_t17_cpu_source_edges.py` before
building. Item 814 closed hold on both pilots and calibration stands. No
release, observation, setup, host action, launch, retry or access to outcomes.
Keep the execution pin, [CPU projection](physical-followups-t17-cpu.md)
(#1073), [process source](physical-followups-t17-pidreader.md) (#1073) and
[census](physical-followups-t17-census.md) unchanged and unweakened.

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
   int64 ns triples as in CPU v2, componentwise nondecreasing. Require
   the range of `raw - monotonic` to be at most 100,000,000 ns. Apply
   preflight completion, 600 s OFF, storage tick and 3,600 s budget as in
   CPU v2. The adapter checks the full clock history including inner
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
CPU. In stdout order emit CPU v2 `processes` with kernel `pid, birth_us,
ppid, uid` and printed `pcpu, cpu_ns`, including the observer and owner.
Return only `boot, started, finished, processes, source_sha256, diagnostics`
with copied values and `diagnostics=None`. For `source_sha256` replace the
five byte fields in a record copy by their lowercase SHA-256 hex digests.
Hash the ASCII JSON of `["joulewise.t17.s0.a1.cpu_source.v1",ctx,copy]`
with sorted keys, compact separators and no final newline, in lowercase hex.

Pass every ordered boundary to the unchanged `scripts.t17_cpu.project(ctx, snapshots)`.
On missingness, refuse the sequence. Only the reducer judges intervals,
including full TIME for new identities, carried departures, strict endpoint
pcpu and the 10 ms charge over 60 s. No role, name, UID or observer waivers.

## Sequence integration

`scripts.t17_cpu_source.sequence(ctx, records) -> dict | None` lives in the
same module and preserves single-boundary `snapshot(ctx, record)` and unchanged
`scripts.t17_cpu.project(ctx, snapshots)`. It is a pure offline replay with the
same strict plain-type, non-mutation, no-I/O and silent `None`-on-defect rules.
Require `records` to be an exact `list` of at least four raw boundary records.
Replay every record under the same `ctx` with the single-boundary `snapshot`
rules (same canonical `boot` UUID on both `boot_before` and `boot_after`, same
`owner` PID, birth and all three UIDs, same `scope` and preflight/OFF/storage
bounds). Any defective boundary refuses the entire sequence.

1. **Global clock consistency across all raw stamps.** Between consecutive
   records `(i - 1, i)`, require `started[k] > prev_finished[k]` for all three
   clocks (`k = 0, 1, 2`) and `started[k] - prev_finished[k] >= 60 * NS` on
   wall and monotonic (`k = 0, 1`). Over all `6 * len(records)` stamps
   (`started`, `spawn_before`, `spawn_after`, `identified`, `reaped`,
   `finished` of every record), require `max(raw - monotonic) - min(raw -
   monotonic) <= 100,000,000` ns. Do not add clock or duration
   thresholds. Neither `snapshot` nor `sequence` claims full D-186 enforcement
   (wall steps, sleep/wake transitions, NTP/chrony slews or real deadlines).
2. **Cross-boundary raw lifecycle, reap history and PID reuse.** Track raw
   kernel tables (`before` == `after`) and reaped observers across `0 .. m`:
   * Raw kernel PID 0 presence and `birth_us` must stay identical across all
     raw tables, even when PID 0 is omitted from `stdout`.
   * Maintain the set `dead` of proven-dead `(pid, birth_us)` identities and
     per-PID maximum dead `birth_us`: every prior `/bin/ps` observer
     `(child.pid, child.birth_us)` (reaped by `reaped` and absent from `after`)
     and every departed live identity from `live_{i-1} \ live_i`.
   * At each boundary `i >= 1`, reject any live row or observer child whose
     `(pid, birth_us)` is in `dead`, or whose PID is in `dead` with
     `birth_us <= dead_max_birth[pid]`. Genuine PID reuse requires a strictly
     later microsecond `birth_us` (whether a later live process reuses a prior
     observer PID, a later observer reuses a departed live PID, or a later
     observer reuses a prior observer PID).
   * For any new live identity `(pid, birth_us)` in `live_i` absent from
     `live_{i-1}` (including PID reuse of a prior observer or departed row),
     reject `pid == 0` and require `birth_us >= records[i-1]["reaped"][0] //
     1000` (a live row absent from `after_{i-1}`, taken after `reaped_{i-1}`,
     cannot predate `reaped_{i-1}`).
   * Genuine PID reuse remains charged full TIME as a new identity by unchanged
     `scripts.t17_cpu.project`, preserving carry-over departure vetoes on any
     departed or reaped offender.
3. **Unchanged reducer and raw provenance.** Pass the ordered snapshots to
   unchanged `scripts.t17_cpu.project(ctx, snapshots)`. If it returns `None`,
   return `None`. Require distinct `sources = [snap["source_sha256"] for snap
   in snapshots]`. Compute `sequence_sha256` as lowercase hex SHA-256 of the
   ASCII JSON of `["joulewise.t17.s0.a1.cpu_source_sequence.v1",ctx,sources]`
   with sorted keys, compact separators and no final newline. Return only
   `{"schema": "joulewise.t17.s0.a1.cpu_source_sequence.v1", "projection":
   projection, "sources": sources, "sequence_sha256": sequence_sha256}` with
   copied values.

## Installer, adapter and #1073 boundaries

* **#1073 (`t17_pidreader`, `t17_cpu`)** owns and enforces the 648-byte
  `kinfo_proc` ABI, 64 MiB limit, live states (`SRUN`/`SSLEEP`, no `P_WEXIT`),
  UID domain (`0..2147483647` or all-three `4294967294`), PID 0 (`sec > 0`,
  `ppid == 0`) and PID 1 (`ppid == 0`), with root real, effective and saved UIDs for both,
  iterative parent DAG, and the unchanged CPU admission reducer. Do not weaken
  any `#1073` UID or PID 0 rule here.
* **Installer and local owner/adapter** (outside this module) must verify
  root-owned mode `0104755` Apple-signed `/bin/ps` on the approved build,
  enforce exact `argv`/`env`/null stdin/private pipes and exclusive reap
  without retries or signals, retain sealed raw bytes and custody manifests
  even on refusal, enforce full D-186 clock/wall/sleep/deadline checks
  independently, and run `t17_census`, `t17_storage`, `t17_owner` and
  `t17_launch`.

### What the offline comparison cannot establish

The source list commits to exactly the supplied order. Withholding a boundary
changes the list and sequence digest, but a sufficiently spaced subset can
still be internally consistent. The installation must independently preserve
the ordered intake count, every original boundary and its digest from the
start, including refusals, and compare the complete sequence before use.
No caller may discard a reading, renumber a suffix or restart after a gap.

Replay compares the process and parent rows within each boundary. Its
cross-boundary checks address PID and birth, reaping, CPU accounting and
the UID rules above. They do not reconstruct every exec, credential or
parent transition between observations. Keep the raw fields for independent
verification. Do not infer a transition was possible because replay succeeded.

This offline API returns None on SystemExit as well as ordinary errors.
The PID acquisition reader has a different interruption contract. The
caller must treat either refusal or interruption as terminal. No retry or
presumed completeness follows from a missing result.

## Separate qualification before use

On the Pro with build 25G429 qualify timestamps (including PID 0 `p_starttime >
0`), counter access across UIDs, TIME quantization, grammar (including `nobody`
as `-2`), executable identity and credentials, live child timing and raw
capture.
A printed zero alone cannot distinguish genuine zero from hidden data.
Keep the gate closed if access is unproven. A short-lived child can exit
before identification. Refuse even an unreaped zombie with matching
birth. Use one live read only, without prefill or a second attempt. Check
final wait4 usage against self-sample cost as a qualification diagnostic
only. Post-sample CPU and unseen short-lived work remain unknown.
Preserve all independent census, custody,
clock, owner, launch and in-span checks. No hardware validation here.
