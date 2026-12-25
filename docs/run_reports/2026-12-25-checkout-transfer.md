# Shorten a stalled Git transfer without overlapping writers

The 30-day sample of primary CI included 888 completed runs, 19,626 jobs and 11,363 successful checkout steps. The median was 21s and p99 was 32s. Seven completed steps exceeded one minute and consumed 1,121s between them. Their long gaps all occurred in the fetch step. There were 42 cancelled checkouts, excluded from those times. A quiet log cannot establish the actual number of bytes arriving during a gap.

The seven successful steps took 74, 76, 99, 104, 105, 175 and [488 seconds](https://github.com/mpmdw/JouleWise/actions/runs/47446463826/job/145437421957). The [175s checkout](https://github.com/mpmdw/JouleWise/actions/runs/47591290687/job/145898163390) finished before its job was cancelled. All six others finished in successful jobs.

After that sample, two checkouts on #1123 took [1,587s](https://github.com/mpmdw/JouleWise/actions/runs/51819251469/job/160202299421) and [1,470s](https://github.com/mpmdw/JouleWise/actions/runs/51819251540/job/160202313221). Neither contributes to the monthly projection.

## What the first draft missed

The initial [two-checkout experiment](https://github.com/mpmdw/JouleWise/actions/runs/51820963091) recovered after one forced stall. A [fixture lock](https://github.com/mpmdw/JouleWise/actions/runs/51821731144) showed that the second action could start while the first writer was still active. We dropped that approach.

Git's HTTP low-speed settings worked with forced [delayed headers](https://github.com/mpmdw/JouleWise/actions/runs/51822425792) and [partial replies](https://github.com/mpmdw/JouleWise/actions/runs/51823054388). Both classifiers [requested full coverage](https://github.com/mpmdw/JouleWise/actions/runs/51824850396) after three synthetic failures. But the [original PR](https://github.com/mpmdw/JouleWise/actions/runs/51825300819/job/160221477045) hit its four-minute limit during Git fetch. The runner recorded no low-speed abort and no retry. Its final cleanup listed three Git processes. We do not know the cause of that stall.

## Bound each fetch

Both workflows stage a Git wrapper in the runner's temporary directory before checkout. It is on PATH only for checkout. It passes non-fetch commands straight through. For fetch, the host Python starts Git in a new session, waits 60 seconds, then gives that private group three seconds to exit before forced termination. It waits to reap the leader until after signalling the group, so the group identifier stays reserved. An advisory lock inherited by Git prevents another guarded fetch while a helper holds the lock. This covers the normal HTTPS process tree on these Linux runners. It cannot guarantee cleanup of an arbitrary detached process that discarded the lock.

[Checkout v5](https://github.com/actions/checkout/blob/v5/src/git-command-manager.ts#L286-L294) handles [up to three attempts with 10–20 second waits](https://github.com/actions/checkout/blob/v5/src/retry-helper.ts#L2-L38). Three 63-second attempts and two maximum waits sum to 229 seconds. The four-minute step timeout still applies, including setup, delays and any extra Git operations. Only the classifier tolerates a failed preparation or checkout. In either case it requests every test. A normal job fails visibly. The action never restarts in a workspace after a step timeout.

A 55-second prototype recovered a stalled [TLS handshake](https://github.com/mpmdw/JouleWise/actions/runs/51827849712). A [stronger trial](https://github.com/mpmdw/JouleWise/actions/runs/51827717317) with a child that ignored termination showed that the shell timer could exhaust both retries while the original fixture held a lock. We replaced it. We chose 60 seconds because three historical fetch-to-response gaps were between 55 and 58 seconds.

## Hosted checks of the replacement

The trials substitute a controlled executable only at the fetch launch point. Successful attempts still use checkout v5 to fetch a fixed repository commit. They turn off credential persistence. The PR exercises the production checkout settings.

- [Recovery and failure](https://github.com/mpmdw/JouleWise/actions/runs/51828180041) took 19s with no stalls and 174s with two. With one real Git client stalled in a local TLS handshake, the listener saw the connection close before the retry. Recovery through verification took 94s on Arm and 103s on x86. These are separate synthetic trials, one observation per condition. Three consecutive failures took 227s and 214s. Both classifiers requested all tests when retries ran out and when wrapper preparation failed. Both also [ran the full classification fallback](https://github.com/mpmdw/JouleWise/actions/runs/51825997283) on the separate four-minute action timeout trial.
- [A helper ignoring termination](https://github.com/mpmdw/JouleWise/actions/runs/51828158484) released the fixture lock before retry on both architectures. We also interrupted a real local pack transfer in full and shallow fetches. The subsequent full checkout passed in 92s and 103s.
- [An earlier assertion](https://github.com/mpmdw/JouleWise/actions/runs/51826949754) failed after checkout and lock release. In a [diagnostic repeat](https://github.com/mpmdw/JouleWise/actions/runs/51828469371) we found one unreferenced 458,604-byte temporary pack in each disposable checkout. Both passed full strict Git integrity checks, clean status, exact commit, no pending Git lock or shallow boundary, and archives of HEAD and its eighth first-parent ancestor. The synthetic commit was absent. We leave the temporary file to runner disposal.

## Time, cost and limitations

This limits the impact of exceptionally slow downloads. A 488s checkout that recovers in 100s would save 388s (79.5%). We have no observed recovery time for the original outage. A healthy long transfer can restart and a job may still need a rerun. One [later trial](https://github.com/mpmdw/JouleWise/actions/runs/51827188481/job/160227535382) spent 133s in the first failed fetch and 86s in a successful second fetch. Both would exceed this limit.

Replacing the seven historical steps with 100s each would save 421s before overhead, or 346s across the six in successful jobs. A [local-repository benchmark on hosted runners](https://github.com/mpmdw/JouleWise/actions/runs/51828554628) used 13 Git commands, alternating order and 20 pairs after two warmup pairs per architecture. Median paired overhead including preparation was 47.4ms on Arm and 48.6ms on x86. Using 48ms on the other 11,356 successful steps adds 545s. The scenario increases aggregate checkout time from 63.35 to 63.38 runner hours over 30 days, with $0 extra cost on standard public runners. The local benchmark excludes network time, action scheduling and runner setup for a separate step. Real overhead can differ. The later stalls above are outside the projection. Parallel jobs also mean a shorter checkout need not shorten the whole run.

## Verification

Removing only the preparation steps and checkout guards from the two parsed workflows reproduced main at `7e760746ad7cf7c09d3f1257c4b9bbacf8087870` exactly. All fourteen checkout depths are unchanged. Separate Git commands outside the action are out of scope. The tests executed both classifiers with failure, cancelled, skipped and empty checkout outcomes on pushes and PRs, including a simulated stale repository. All requested the full suite without calling Git. The focused checks rejected 49 workflow mutations per file on Python 3.13 and 3.14. The PR runs both full workflows because these are CI changes.
