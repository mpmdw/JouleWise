# 2026-12-04 lm-ctl-01 writer and reader contract

RUN_STATE item 727's refusal reproduces at the `require_episode_identifier(run_id, leg_id)` call in `controls_inputs.py:389` on reader `a6314ed62`. The writer sets the configured ID with the uppercase roster suffix in `joulewise/align/apple/cadence_leg.py:185`. `joulewise/bundle.py:306–326` lowercases it before creating the run directory at line 954. `joulewise/controller.py:1559–1563` gives the workload that canonical ID, and `joulewise/align/apple/workload.py:454–455` uses it for the episode and clock domain. The old reader expected uppercase at the bundle boundary and refused before completing the tally. The same uppercase assumption also reached episode validation and the stage-1 schema.

The native reader now accepts the lowercase bundle suffix for the same uppercase roster position and requires the episode ID to equal the bundle ID. The derived schema and archive-compatible validators recognize the explicit uppercase form used by the archived synthetic fixtures.

## Verification

| Reader or input | Pins | Certify |
| --- | --- | --- |
| Wrong Git origin URL, missing the `.git` suffix | `INPUT_BINDING` | — |
| `cea83d665`, before PR #1010 | Pass | `INPUT_BINDING` at the embedded spec digest comparison |
| `a6314ed62`, after PR #1010 | Pass | `ROSTER_IDENTIFIER` at the bundle ID check |
| Fixed reader | Pass | Pass with all 12 synthetic DC-in channels certified |

The replay used writer `f45e22e4e`, the issued kit blob from `4937a7256`, and both public attempt names. It stubbed the host, model, soak, clock, rails and meter. The runner, controller and bundle serializers ran unchanged. The two desk commands used a synthetic Check book and waived separate-device and enforced-ownership checks in the local test harness because the authorized scratch path is on one APFS volume mounted with `noowners`.

The contract test exercises seven identifier mutations with updated input bindings, a changed runtime field in the budgeted plan, and an incorrect origin URL. It also compares the desk and stage-1 certificates and writes both stage-1 files against their schemas. The local run used targeted modules under the task's limits. Hosted CI owns the whole-suite gate for this draft. Its first quick run identified a missing scheduling weight for the new module. The map now records its measured local runtime.

## Independent review

The executing reviewer independently reran the writer contract and the pinned `a6314ed62` refusal, traced the bundle and episode identifier propagation, and checked the stage-1 compatibility path. The reviewer found no blocking identifier defects. The review had no write scope and used only synthetic inputs and pinned source code. A cold Fable final pass is pending. Before a live attempt, the lead owns the review decision, reader pin and next typed desk item.
