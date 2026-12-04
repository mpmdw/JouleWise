# lm-inst-01 executor round 8, PR #986

2026-12-04. Sol 6.2 built this delta from `5b0e53dfc` under RL-236b at audit commit `bbc54cb58`. Gate r7 accepted round 7 with nits. RL-236a and the round-7 report record the dispositions of gate r6. [Round 7 run report](2026-12-04-lm-inst-01-executor-round-7.md)

| RL-236b | Disposition |
| --- | --- |
| 1. Recorded absence | `Leg._meter` preserves `meter_absent` when the chosen stream has an absent header, even when its trailer precedes the capture. The pin-A-shaped P12 a–c regression asserts the chosen stream, the empty timestamps and the hold and turn prints. Cases a and c first failed on round 7 with `stream.none`. |
| 2. Closed overlap intervals | The boot test covers streams touching either capture endpoint and streams 1 ns outside each endpoint. The original code passes. Gate mutants n6 and n7 each fail the corresponding touching case. |
| 3. Overlap rule | Partial overlap continues to qualify the leg for the clean check. The coverage-only mutant n10 returns `stream.none` in the partial-overlap regression. |
| 4. Other nits | The reports identify the builders. Mythos 5.2 built rounds 1–4 and Sol 6.2 built rounds 5–8. The PR carries the current findings evidence. Gate r7's distinction between RL-202a §2 item 4 and RL-236a item 1 goes to Mythos's batch review. The executor follows RL-236a's stricter boot precedence. |

All 13 synthetic gate-r7 probes ran on the delta. Only the native intake's executable digest needed refreshing. Main changed none of the executor's 59 pinned paths. The lead's review of this delta is the remaining gate under RL-236b item 5. [PR #986](https://github.com/mpmdw/JouleWise/pull/986)
