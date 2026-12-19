# T17 S0 Darwin process source · Tier 2 contract v1

PROVISIONAL for the first uncounted attempt only. This is the process input
to [census v1](physical-followups-t17-census.md). Existing checks, pins,
admission, dispatch and close timing stand. No service wiring or CLI.
The draft grants no observation, reservation, host change, launch or retry.

## Boundary

`scripts.t17_pidreader.sample()` takes no arguments. Return a plain tuple
of plain `(pid, birth_us, ppid, euid, parent_birth_us, executable)` tuples
in first-table order. On any uncertainty return only `None`, silently.
Return exact integers and a string, with no roles, approvals, image digests
or policy. A sample alone can never clear a gate. No work on import.
One local read at an authorized boundary only. No subprocesses, filtering,
signals, argument or environment reads, files, logging, caching or polling.
Keep buffers transient. Even this projection is private.

## Acquisition

* Use Darwin LP64 little-endian only. Bind both functions in the fixed
  system library `/usr/lib/libSystem.B.dylib` using `ctypes.CDLL` with
  `use_errno=True` and exact SDK prototypes. Refuse unsupported ABI or
  missing symbols. No privilege requests or fallback. Use the bounded
  sysctl primitives in `joulewise.quiet_guard_process` where practical
  without changing its behavior or reading `KERN_PROCARGS2`.
* Use read-only four-int `sysctl` MIB `(1,14,0,0)` for KERN_PROC_ALL.
  Query a positive size, then allocate with headroom, at most 64 MiB.
  Bound EINTR to three calls per operation. Only before first acceptance,
  a payload ENOMEM permits resizing, at most three acquisitions total.
  Consume only the returned length. Refuse empty, partial, full-capacity
  or oversized success. A malformed success never authorizes another try.
* Darwin SDK layout below uses byte offsets in 648-byte `kinfo_proc`.
  Use `kp_proc.p_starttime` as signed seconds (64 at 0) and microseconds
  (32 at 8). Require seconds positive, microseconds 0 through 999999.
  Compute integer `sec * 1000000 + usec`. Read flags (32 at 32), status
  (byte 36), signed PID (32 at 40), signed `kp_eproc.e_ppid` (32 at 560)
  and unsigned effective `e_ucred.cr_uid` (32 at 420). Require nonnegative
  IDs. Check effective, real and saved UIDs (the latter two unsigned
  32 at 392 and 396) for changes. Never substitute one for another.
  Require all three at most SDK UID_MAX (2147483647) or all three exactly
  4294967294, the Darwin uid_t representation of the built-in nobody
  account (-2). Preserve that unsigned value. Do not alias it to any
  other UID, infer its role or waive any required profile or code proof.
  Reject mixed or other reserved high values. Use only SRUN or SSLEEP
  (2 or 3, interchangeable).
  Refuse SIDL, SSTOP, SZOMB, unknown status or P_WEXIT (0x2000) anywhere.
  Compare the P_EXEC bit (0x4000) for change. Ignore scheduler noise.
* Validate the complete table before path lookup. Reject duplicate PIDs.
  Omit only an optional PID 0 with parent and effective UID zero after
  validation. Require exactly one PID 1 with parent and effective UID
  zero. Every other parent must be present, positive and born no later
  than its child. Traverse iteratively from PID 1 and require full coverage.
  Parent birth comes from that table, zero for PID 1.
* In each of two complete passes, in original order, bracket every
  `proc_pidpath` read with single-row KERN_PROC_PID reads `(1,14,1,pid)`
  using fixed 648-byte buffers. Require exactly 648 bytes each.
  Check each row against the initial identity and
  lifecycle, including PID 1 and other UIDs. Never infer the PID 1 path
  from its expected role. Use a fresh nonzero-filled
  4096-byte path buffer. Require a positive byte count below 4095, first
  NUL exactly at that count, strict UTF-8 and a printable absolute path
  without empty, dot or dot-dot components. Preserve spelling and case.
  Require identical path bytes in both passes. Any failure, disappearance,
  lifecycle anomaly or mismatch ends the call with no substitute evidence.
* Finally compare a fresh, equally validated ALL payload by PID, including
  sentinel presence. Require the original membership and identities.
  Reordering is harmless. Never replace the first table or repeat until
  stable. This comparison cannot detect every transient or same-path exec.

## Separate proof still required before use

A later adapter must bracket the entire acquisition with authenticated
same-boot bounds and prove coverage on the approved build. During the two
passes, bind fresh code evidence for each exact row and path, rechecking
after verification. A detached look-up after returning from `sample()`
leaves a race. Require independently verified control of intervening
launch and exec routes. If generation or stability cannot be established,
hold. No inference of continuous exclusion, terminal stop or clean routes.

Select candidate requirements only from a separately reviewed, release-bound
manifest. For native code use Security.framework
`SecCodeCopyGuestWithAttributes` for the exact process and
`SecCodeCheckValidity` with the reviewed requirement. Check
`SecCodeCopySigningInformation` including the active architecture’s
`kSecCodeInfoUnique` against independently pinned code. Require success
and all required fields at every step. Validate the
actual architecture, executable origin and every enclosing bundle in order
against retained code and signed metadata. Require stable local files,
offline `SecStaticCodeCheckValidity` with strict and nested validation,
and explicit coverage of nonstandard helpers. Bind verified bytes
and provenance to the independently specified
image digest. A path, team, on-disk hash or success flag alone is insufficient.
Hold on replacements, missing access, ambiguous ownership or partial proof.

Only a specifically reviewed actor or its exact tool may use an interpreter.
Require separately proven file origin, wrapper chain, loaded dependencies
and exact invocation from controlled launch through observation. Reject
unbound runtimes, inline code, stdin and interactive inputs. Do not gather
general process arguments. The later adapter must project columns 1–4 to
`table` and independently checked rows, parent births and verified images to
`details`, join all other genuine sources and run `t17_census.clean`.
Until that proof exists every integration remains on hold.
