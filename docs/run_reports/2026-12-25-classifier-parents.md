# PR classification with two levels of Git history

On 2026-12-25 UTC, I compared both checkout modes on six fresh GitHub-hosted
Linux runners. Each runner checked out the same merge commit
`7427466619385794a755b4f117429c1923df6ce7` twice, in separate directories.
The first mode alternated by runner. Both had to resolve the expected parents,
produce the same changed-path digest and run the base classifier on a code
change. All six [pairs passed](https://github.com/mpmdw/JouleWise/actions/runs/51750240293).

| Checkout time in seconds | 1 | 2 | 3 | 4 | 5 | 6 | Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 23 | 21 | 19 | 25 | 21 | 25 | 22 |
| Depth 2 | 7 | 7 | 6 | 7 | 6 | 6 | 6.5 |

Actions records the step times to the second. The median paired reduction
was 15.5 seconds. Across 269 successful primary PR classification steps in
the 30-day history, full checkout took 5,750 seconds. At 6.5 seconds per
step that becomes about 1,749 seconds, saving 1.11 runner hours. Standard
Linux jobs on this public repository cost $0 either way. Concurrent jobs
can hide the reduction in end-to-end elapsed time.

[Pull request workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)
check out the merge ref. The classifier compares the two endpoint trees
directly. It needs no merge base or earlier generation. Only the
`changes` job uses [depth 2](https://github.com/actions/checkout/tree/v5)
for this event. Multiple commits can arrive together in a push, so those
runs retain full history. No other job or classifier rule changes.

I compared both parsed definitions with the base and ran 78 checks per
workflow using the actual classification shell and local temporary Git
repositories. These covered state, documentation, the paper census, code,
a change to the base classifier's path, missing endpoints and failed
checkout. The existing stdin regression now reads the base script in a
depth-two clone and also verifies the missing-commit fallback. A missing
parent forces full CI. Restore depth zero in both classification steps if
GitHub changes the checkout shape.

Focused tests cover the changed tooling. Hosted CI and the separate reusable
workflow self-test supply the full-suite checks before merge. No campaign,
energy data, production interpreter or scoring logic is changed.
