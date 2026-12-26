# Choosing full CI before the range checkout

The primary workflow can now recognize some changes that require every
test before it checks out the source. Only the job that makes this
decision changes. The reusable workflow, base classifier, test jobs,
checkout depth for each test and required checks stay in place.

## When a shortcut is safe

The current base classifier rejects every change at or under the six
roots `tests`, `scripts`, `configs`, `.github`, `joulewise` and
`pyproject.toml`. A non-recursive comparison of the two commit trees can
prove such a change without a checkout. That result may only request
the full suite. It cannot authorize a short run.

The check runs on pull requests to main and non-forced merge pushes to
main in the public repository. A push qualifies when the commit message
begins with `Merge pull request #`. The message supplies no file or
revision information. Each endpoint must be a complete, nonzero commit
ID from the event. Use the PR base and head, or both endpoints of the
entire push. A parent or the last commit's file list cannot establish
the range.

An anonymous, shallow, blobless Git fetch gets five seconds plus one
second for termination. The shell unsets inherited Git paths and command
configuration before creating an empty bare repository. It never checks
out or runs code from the fetched range. The step checks the
base classifier's blob ID before trusting the six roots. If the policy
changes, check the six refusals and the extra tests before updating the
ID. The tests exercise the current script against those paths.

A hit emits `JW-ROOTS full=true`, skips the deadline setup and therefore
skips the range checkout. The unchanged detection step reports a skipped
checkout and requests the full suite. A push in this case logs
`JW-RANGE base=unusable code=true state=false`. That refers to the
checkout-based classifier. On a miss, unknown base policy, timeout or
step failure, use the usual bounded checkout and classifier. This keeps
the separate handling of documentation, state and paper extras.
Removing the new step and its single condition restores the previous
workflow.

## Cost and uncertainty

A [hosted pilot](https://github.com/mpmdw/JouleWise/actions/runs/51840519725)
compared a similar tree query with a checkout on the same runner, in
both orders. It measured the range operation, excluding the initial
runner wait. It predated this exact policy check and trigger filter.

| Pair type | Pairs | Median before | Median after | Median paired saving | Mean paired saving |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full run identified | 8 | 6.297 s | 0.339 s | 5.890 s | 5.813 s |
| Ordinary checkout still needed | 4 | 5.787 s | 6.194 s | −0.695 s | −1.231 s |

Apply today's policy to the change mix of 557 successful first attempts
from the 30-day audit. Of 269 PR ranges, 230 touched a selected root.
Of 288 pushes, 20 had a qualifying merge subject and 19 touched one.
The push comparison uses the preceding push when it matches the first
parent. The other 268 pushes, including all 229 observed short pushes,
avoid the query. Local commit objects permitted a separate replay of
162 PR ranges and all 20 selected pushes. Every available result agreed
with the earlier records. Since earlier classifier revisions differ,
the estimate assumes a similar future change mix and a stable policy.

At the pilot means, 249 hits and 40 misses cost 362 seconds in place of
1,760 seconds per 30 days, saving about 23 minutes of range work. Those
figures exclude unchanged jobs. They also exclude test execution, which
is timed separately below. The worst observed miss cost 3.37 extra
seconds. If the anonymous fetch stops working, each attempt can delay
checkout and the saving disappears. Watch the marker, checkout time,
range-job duration and time of the final job separately. Some of the
longest runs were waiting for runners after the build finished. Starting
ordinary jobs earlier cannot remove all those delays.

For five earlier successful main pushes starting at #1129, replace only
the observed 5–6 second range checkout with the pilot median of 0.339 s.
Propagate the change through that revision's actual job dependencies,
holding each queue delay and job duration fixed. Three runs finish
5.66 seconds earlier in that model. Two finish at the same time because
the last crash job also waited for the build. The modeled median is
257.34 seconds versus 263 seconds observed. This projection does not
include newer changes to test times and cannot predict queueing.

## Checks

On Python 3.13 and 3.14, 93 focused tests passed for both workflows,
the Quick selection, shard slots and Git fixtures. The first Git scan
mistook two failure labels for setup commands. The tests now describe
the injected failures explicitly. The scanner is unchanged.
All four new tests are additions to the ordinary suite, which goes from
27,849 to 27,853 cases. The starting count includes the Git path check
omitted from the scheduler paragraph of the [fixture report](2026-12-26-test-fixtures.md).

The routing tests create one local Git seed per class and give each
test a new copy, including its objects, index, refs and config. The push
cases copy a separate two-commit shallow clone per branch before each
fetch and check the boundary in every copy. No network is needed.
A check outside the suite changed a branch, index, commit, files and Git
configuration in one copy. The seed and the next copy had the original
file bytes and modes, with no shared file identities.

The two new event paths use the actual workflow shell with an isolated
file-only transport. The tests cover mixed changes, exact names and
lookalikes, empty and reversed ranges, missing objects, partial errors,
malformed inputs and unknown policies. On Python 3.13 and 3.14, the
checks caught all 16 deliberate mutations, including a change to the
endpoint, a removed root, a wildcard match, ignored command failures,
removal of the outcome check and inherited Git paths or configuration.
The shell tests use a disposable path outside the intended bare repository
and stop before launching Git if the workflow leaves it active. Removing
the new step and its condition from the parsed workflow leaves every
other YAML value unchanged.

Two alternating Python 3.13 pairs ran the whole routing module with
the host-command guard. The 41 original tests took 20.184 and 20.397
seconds. All 45 candidate tests took 18.626 and 18.271 seconds. The
second pair used reversed test order. Direct Git subprocesses launched
from Python fell from 911 to 534. This count excludes Git calls inside
shell scripts. The candidate also passed both orders on 3.14 in 18.959
and 18.567 seconds. Hosted CI runs the complete suite and supplies the
independent coverage check. No tests or declared extras are retired.
