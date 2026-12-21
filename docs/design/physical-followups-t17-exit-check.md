# A disposable check for the T17 wrapper's exit record

**PROVISIONAL engineering proposal. Item 815 forbids any job.** No test
on a Mac is authorized here. This is a Tier 2 desk fixture in the
physical_followups cluster. It does not alter the launcher, S0, the
[build exception](physical-followups-25G429.md) or the
[close contract](physical-followups-t17-close.md).

## The question

When the pinned shell asks the service manager to unload its own job, can
an independent local reader later recover how that exact process exited?
The shell may reach the end of its cleanup and still be killed. Its last
print, empty stderr, an absent label, a vanished PID and a successful
runner receipt cannot answer the question. A job that times out may
require the entire 400-second exit timeout to become observable. Do not
impose a 30-second success deadline or infer a signal from elapsed time.

First look for an independent record that survives without an extra
process during the measurement. This proposal calls that check Q1. A
separate observer is a different proposal. No resident observer or new
process role is approved. Even a genuine wrapper status would leave the
owner's own exit, the runner's status, every group and the controller's
safe handoff to prove.

## Desk fixture

`scripts.t17_exit_check.material(uid, token)` returns just the proposed
plist and Bash program as two immutable byte strings, or None. It has no
CLI, host lookup, file operation, bootstrap, installer or approval input.
Require a positive unprivileged integer uid and the exact lowercase compact
hex spelling of a version 4 UUID. No path, command, alternate executable,
target, signal, timeout or environment override. The operator must create a
fresh random token for any separately authorized trial. Never reuse it.

* Use only `com.joulewise.qual-t17.<token>` in the matching user's
  `gui/<uid>` domain and a new private `/private/tmp/jw-q1-<token>` directory.
  Nothing may name an experiment job, checkout, output or custody tree.
* Match the pinned Bash interpreter, environment, RunAtLoad, Interactive
  process type, exit timeout and lack of KeepAlive. Use only the isolated
  working directory and private stdout and stderr files. No changes to
  login items or machine settings.
* The shell checks its user, working directory, name and lack of arguments
  before installing any exit trap. It writes a begin line and requests
  exit zero. The exit trap follows the pinned cleanup's disposition of
  TERM, INT and HUP and substitutes only the fixed disposable target for
  the original bootout target. Retain the pinned interpretation of codes
  113 and 3. They still do not establish a successful unload. Never call
  the runner, stop services, signal other processes, start a timer, use a
  sampler, run a preflight or manipulate a fence.
* The begin and return records carry the same target and shell PID. On
  return preserve the bootout command status, requested shell status and
  byte count followed by the exact text visible to the pinned Bash command
  substitution. Bash strips trailing newlines. The original streams must
  stay private and immutable. An incomplete file remains incomplete.

## Private replay

`inspect_trial(uid, token, record)` is a pure diagnostic. It accepts only
the closed, plain in-memory schema in `test_t17_exit_check.py`. Require the
original two byte strings, Mac15,9 and 25G429 identity, before and after
observations on the same boot with increasing wall and monotonic clocks,
the bootstrap command result and both job streams. Keep any independent
teardown evidence and native exit record as uninterpreted original bytes,
or None for absence. The provenance of all inputs must be independently
authenticated outside this module.

Return only a fixed category. Invalid, inconsistent or ambiguous evidence
is INCOMPLETE. Separate bootstrap failure, missing return after a start,
a rejected or missing-service unload, and a diagnostic or nonzero requested
exit. Preserve missing teardown and absent native records as explicit
unresolved states. Even when both are present the strongest result is
REVIEW_REQUIRED. Never interpret a text match as the actual exit, accept a
success flag, guess the system log format or print a private record.

## Decision still required before live use

A separate prospective decision must name the reviewed fixture, identity,
local operator, exact one-shot scope and supervised cleanup. The human at
the Pro must first rule out active work, reservations, remote contact and
agents. No model, bridge, SSH or automatic retries. Verify the actual build
and desktop identity, private new empty directory, exclusive files, stable
identities and original bytes independently. Do not proceed on uncertainty.
There is no launcher for this fixture in the repository.

The eventual operator would retain both private streams, both clock pairs,
the genuine boot and build, submission result, service lifecycle and
independent positive proof that no job or descendant remains. If cleanup
or status is uncertain, preserve the record and escalate locally. Never
repeat a job to fill a gap. Check whether an unprivileged reader can
retrieve a native record of the exact label, PID, incarnation and explicit
wait status, identify its writer, distinguish a signal, and retrieve it
again at the actual required recovery horizon. Record privilege limitations
and missing evidence. No administrative workaround or change to logging.

The short observation can refute this approach. It cannot by itself prove
retention to reserved end or authenticate any future T17 exit. Failure
leaves the S0 attempt unspent. Any proposal for a passive observer, a
parent-wait relay or different pinned bytes needs separate review and a
further ruling.
