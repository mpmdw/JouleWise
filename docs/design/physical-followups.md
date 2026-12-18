# Physical follow-ups • December 17, 2026 • Astra

Ed requested an Air-controlled, agent-free Pro measurement window. This is a separate exploratory record under [N1 §12](../registrations/n1_edge_v1.md#12-deviations-policy). All three original uncounted smoke attempts are preserved. The original collection deadline passed on December 10. No new observations exist at drafting. This record defines the scientific plan. Only a separate typed release can authorize an arm. The original registration, inclusion rule and paper stay unchanged.

## T17 • Timing

Use the corrected f5cc50b711504dab290e6336ba6ef36654a10c86 execution pin, macOS 25G83, verified model inputs and the five kit digests in a4-freeze.json. That file is a comparison reference from 21f10dd695ba3b69065b38769b88b57f81b233da, not the active freeze on main. Rebuild under a separate root named `t17-edge-exploratory-v1` with queue identity `cq-t17-edge`. Prefix every archive, span, plan and analysis key externally with T17. Internally the pinned launcher requires the original campaign identifier as span ID. Never reuse an original result path or mix this record into N1. The queue uses December 19, 20, 20, 21 and 21 as earliest local dates and expires December 24, 2026 at 11 am PST. These are eligibility bounds only. Reissue prospective dates before setup if necessary.

Apply the original scientific criteria and A4 correction. During the last 20 ms of the synchronized one-second gap the host prepares the first decode step. The host stamps submission, which leaves device start time unknown. Require the critical timer check, clean environment preflight before soak, receipt and stopped feeds. First run only the twelve uncounted smoke requests. Inspect structural fields only. Require all four smoke checks including the 0 to 5 ms start lateness and 1000 ± 5 ms pause. Stop on refusal. No automatic retry or relaxation. A clean smoke is insufficient to start counted work without a separate quiet release.

Four counted spans each contain 72 requests. All 48 model, workload, arm and target phase combinations have six positions across the spans. Preserve assigned positions, realized positions, fallback, elapsed times and all exclusions. Compare the native path with synchronization alone and with synchronization plus a one-second gap. Use the original quiet adjustment and report prompt, generation and whole-request energy. The priority question is the prompt on Qwen3-1.7B P2048. Keep the full grid. Summarize center versus outer sample position within each session and workload for realized positions using the midpoint definition from the replay, reporting support in each band. Analyze intended positions separately. The one-step model stays secondary. Report duration and combined-energy changes so that a pause effect is visible. This is a sensitivity test. Avoid absolute accuracy claims. The original deadline selector and publication command are inapplicable. Require a reviewed follow-up collector and analysis selection record before counted work.

## I17 • Idle duration

Use a separate root i17-idle-exploratory-v1. Four sessions on separate days. Each session assigns a four-run block to each of the same two models and two prompts, under native generation. Seed and exact order are in idle-plan.json. A balanced crossover rotates workload order. Each workload has two long-short-short-long blocks and two in reverse. One warmup, one request, ten nominal samples per second, 57.6 vs 28.8 configured seconds. Verify actual sample counts of 576 and 288 and log elapsed duration separately. The comparison uses the same B5 policy in both arms including strict CPU activity checks, one allowed idle retry, AC, displays asleep, cooldown and calibration. Retain all guardrails, brackets and quiet-fence conditions. Stop on unsafe host or custody failures. Never substitute a new member for an assigned loss. Record rejected attempts, unstarted assignments and why.

Primary operational outputs are completions per assigned request, complete blocks, elapsed seconds per usable block including failures and retries, and cooldown. If zero blocks complete report the denominator and withhold seconds per block. Primary energy outputs are gross prompt and generation energy in their respective workloads. Secondary outputs are gross request and processor energy above idle, thermal state and the change in the 8B minus 1.7B comparison. For each complete block subtract mean long from mean short regardless of orientation. Report session contrasts in joules and relative to the long arm. Include incomplete-block counts and arm-specific observed summaries alongside complete pairs. Use sessions for uncertainty. Four sessions estimate feasibility, loss and variance. Neither a small mean nor an interval spanning zero establishes equivalence. No production change until a separate confirmatory test has a prespecified margin and time criterion.

### Exact idle assignment

A = Qwen3-1.7B P2048, B = Qwen3-1.7B D42, C = Qwen3-8B P2048 and D = Qwen3-8B D42. L denotes 576, 288, 288, 576 readings. S reverses the treatment labels to 288, 576, 576, 288. Each table entry is one block of four independent process launches. Preserve the original [B5 policy](../../configs/campaign_policies/quiet_mac_p2_b5.json). Use the four [workload files](../../configs/campaigns/n1_edge_v1) at the T17 pin with distinct run IDs and exploratory tags. Only the configured idle length differs within a block apart from bookkeeping.

| Session | Block 1 | Block 2 | Block 3 | Block 4 |
|---|---|---|---|---|
| 1 | D L | C L | B S | A S |
| 2 | A S | B L | C S | D L |
| 3 | B L | D S | A L | C S |
| 4 | C L | A L | D S | B S |

Measure time from session start through terminal close, including failed attempts, waiting and cooldown. Divide by complete blocks and withhold the ratio if none complete. Also show total elapsed time within attempts separately by assigned arm, including admission failures. Record realized idle duration by integrating sample durations. Compare the arms within workloads before aggregating across sessions. The 8B minus 1.7B comparison is paired within session and prompt, requiring both complete blocks. All such comparisons are descriptive.

## Control boundary

Use the Air to keep records and verify receipts. Exactly one driver may own the Pro. Keep other agents, unrelated workloads and remote checks off the Pro within a measurement fence. Verify idle state, clock and frequency policy, power and volume checks locally before release. The Air must wait for the precomputed end and a clean close. If the launcher refuses, read its refusal before another action. No concurrent or unattended auto-retry. These drafts convey no live permission and install no launch job.


## Record identities

The Pro host stays on the original macOS build. The Air holds a private copy. Verify these SHA-256 digests before release. Use the follow-up manifest to select the queue. The generator's index names an intermediate queue that must stay out of the release.

| Object | SHA-256 |
|---|---|
| Pinned model and policy inputs | `07cef06416723b262499a87e904482f670ce272695ca9e52621da851bef12775` |
| A4 comparison freeze | `6fa30a8223f9be8a5b8df0abbee690fbdb8c9d93304ebd3c63944e4680ed8f18` |
| T17 queue | `cc551e5cdecd651d356fc9dfdc78219eb8a59f112b9e3899450f7a981c0c3396` |
| I17 assignments | `edfca7f30973b213d7a762f2a0f234b4833a3396d7883b4efd84cdac96d67696` |

No outcome is available at issue. The earlier replay motivated both tests. For T17, use the same native, sync0 and sync1000 arms, four commanded positions and balanced orders as N1. The external namespace, prospective dates, A4 timer correction and exploratory status are explicit departures. S0 contributes no energy estimate. Keep all attempts and check structural evidence before opening outcomes. Freeze the separate selector and analysis before counted runs. Neither pilot changes a production default.
