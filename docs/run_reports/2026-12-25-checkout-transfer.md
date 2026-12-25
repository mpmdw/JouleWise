# Shorten a stalled Git transfer without overlapping writers

The 30-day sample of primary CI included 888 completed runs, 19,626 jobs and 11,363 successful checkout steps. The median was 21s and p99 was 32s. Seven completed steps exceeded one minute and consumed 1,121s between them. Their long gaps all occurred in the fetch step. There were 42 cancelled checkouts, excluded from those times. A quiet log cannot establish the actual number of bytes arriving during a gap.

The seven successful steps took 74, 76, 99, 104, 105, 175 and [488 seconds](https://github.com/mpmdw/JouleWise/actions/runs/47446463826/job/145437421957). The [175s checkout](https://github.com/mpmdw/JouleWise/actions/runs/47591290687/job/145898163390) finished before its job was cancelled. All six others finished in successful jobs.

After that sample, two checkouts on #1123 took [1,587s](https://github.com/mpmdw/JouleWise/actions/runs/51819251469/job/160202299421) and [1,470s](https://github.com/mpmdw/JouleWise/actions/runs/51819251540/job/160202313221). Neither contributes to the monthly projection.

## What happened in the follow-up runs

- A separate action with a 60s limit followed by a second checkout appeared to recover in 79s on [one runner](https://github.com/mpmdw/JouleWise/actions/runs/51820963091). Two deliberate stalls prevented the test step. An independent check verified those expected outcomes.
- [A stronger control](https://github.com/mpmdw/JouleWise/actions/runs/51821731144) exposed a risk. The first simulated fetch took an exclusive lock on its own file and slept for 180s. The runner timed out that checkout after 60s and immediately started the next attempt. The simulated tests and both cleanup actions passed, but the lock check failed at 85s. We could not prove that the first writer had stopped. We discarded this design.
- In the [replacement trial](https://github.com/mpmdw/JouleWise/actions/runs/51822425792), one checkout ran with two Git settings. Each injected failure ran a real Git transfer against a local synthetic HTTP endpoint delaying its headers. Git exited 128 after 30.04–30.05s because of the slow transfer. The checkout action retried. A real full checkout followed. Time from the pre-checkout marker through verification was 19s with no stalls, 65s with one and 110s with two. The experiment included one job per condition. A local test on a different host got the same Git refusal at 3.03s waiting for headers and 3.05s during a partial reply with a 3s test budget.

- In a [second trial](https://github.com/mpmdw/JouleWise/actions/runs/51823054388) the endpoint sent headers and part of a response, then stalled. We scoped the settings to checkout. Each fetch proved it held a fixture lock exclusively, and the next step verified release plus absence of the settings. Zero and two stalls on x86 took 24s and 127s. One stall on Arm took 63s. Git ended the three stalled transfers in 30.04–30.05s. The lock covers the fixture wrapper. Python waited for Git to exit with code 128. Git did not inherit the lock descriptor, so that test alone cannot rule out every surviving descendant. We did not time a real outage.

- In the [exhaustion trial](https://github.com/mpmdw/JouleWise/actions/runs/51824850396), all three Git attempts stalled mid-response on each of two runners. The primary and reusable classification scripts each received an actual checkout failure, requested the full suite and set the state-only output to false. Both fixture locks were released. The time to those assertions was 122s and 124s respectively. This exercises Git failure after retries, a separate path from a runner's hard timeout.

[Git's HTTP settings](https://git-scm.com/docs/git-config) let Git abort a transfer when its speed stays below 1,024 bytes/s over 30s. [checkout v5 fetch](https://github.com/actions/checkout/blob/v5/src/git-command-manager.ts#L286-L294) uses [three attempts with a 10–20s delay](https://github.com/actions/checkout/blob/v5/src/retry-helper.ts#L2-L38). A 4-minute step limit covers other hangs. A hard timeout stops a normal test job. Only the range classifier tolerates checkout failure. It requests all tests when checkout fails. No retry follows a hard step timeout in the same workspace.

## Costs and failure conditions

The normal path still downloads all objects at the same depth as before. We project no routine savings. Replacing all seven observed delays with 65s each would save 666 seconds, or 0.185 active runner hours over 30 days. Counting only successful jobs gives 946s → 390s, saving 556 seconds. Both scenarios assume each delay qualifies for the Git limit and recovers on the first retry. Neither is a measured monthly reduction. A slow stream above the threshold can still hit the step limit, and a live server can spend over 30 seconds preparing a response. A failing last attempt can cost a complete job rerun. Savings on standard GitHub-hosted public runners are $0.

## Verification

We compared both parsed workflows with the configurations on main at `7e760746ad7cf7c09d3f1257c4b9bbacf8087870`. Removing the checkout timeout and the two step-local Git variables recovers the original definitions exactly. Existing full-history and shallow checkouts keep their depths. Separate Git commands outside the checkout action remain unchanged.

Astra ran the classifier scripts with a simulated stale working tree for both PRs and pushes. Failed, cancelled, skipped and empty checkout outcomes all requested every test without consulting Git. The focused tests rejected 25 mutations per workflow on Python 3.13 and 3.14, including a missing timeout, a changed alias, leaked settings and unsafe classification.
