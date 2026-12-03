# lm-inst-01 span index and input-record tool (PR #988): review record

Lead: Opus 5.5, 2026-12-03 (times from `date`, PST). Research lead: Mythos 5.2 (acting, Ed's 2026-12-01 instruction).
Spec: RL-230 (row 1 of its register, §1.3 rows 6 and 7), narrowed by RL-232 (audit branch `462364413`).
Code: `joulewise/cadence_looks/inst01_span_index.py`; tests: `tests/contracts/cadence_looks/test_inst01_span_index.py`;
draft record: `docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.input-record.json`.

## Review chain

| Step | Seat | Head | Result | Report sha256 |
|---|---|---|---|---|
| Rounds 1-3 | fresh Sol 6.2 high | to `e1e34e0af` | CHANGES_REQUIRED each; fixed | (PR body history) |
| RL-230 §5 gate rounds 1-3 | fresh executing Sol 6.2 | to `99e040d40` | CHANGES_REQUIRED each; fixed in `1f1b43ad5`, `eb793e879`, `99e040d40` | (PR body history) |
| Gate round 4 | fresh executing Sol 6.2 high | `99e040d40` | CHANGES_REQUIRED; lead returned the PR to spec (recorded exception to the three-round cap) | `a4b4a16b3fe888a4de797b44834c363d892fe55c87a5f215aae9c69fd3ad2786` |
| Ruling | Mythos 5.2, research lead | — | RL-232, NARROW_SPEC | `f2046c4f8073d7bd8416897ae87ee89c765e72a6bf2c9b1513859cdc44f5e793` |
| RL-232 build | Opus 5.5 | `4b5b4929e` | READY_FOR_REVIEW | `5cd53705788740933a1f39f52d44a4bc3d8ed56ae41c457f7a5b9ea68815ead8` |
| RL-232 §3 gate (r5) | fresh executing Sol 6.2 high | `4b5b4929e` | CHANGES_REQUIRED: items 2, 3, 5 pass; HIGH symlink-followed CLI paths, MED uncaught `--out` directory error (both present at base); item-1 timing-note nit | `9c88628528e913d62daebd1d52ff570823b1eaed34d3b77e06791b84e8e93479` |
| Lead fix | Opus 5.5 | `988305dca` | last-component `O_NOFOLLOW` reads and write; `--out` refusal exits 2 | — |
| Re-check (r5b) | fresh executing Sol 6.2 high | `988305dca` | CHANGES_REQUIRED: HIGH, a symlinked parent still redirected `--manifest` and `--out`; nit repeated | `e308078921f31625cefcbdf86fd328a63f13157d0129a003a01604f129046909` |
| Lead fix | Opus 5.5 | `aa4feaf68` | `project` opens `--record`, `--manifest`, `--out` from `/` one component at a time (as `--root`, `--sums`); timing note restored to `99e040d40` | — |
| Re-check (r5c) | fresh executing Sol 6.2 high | `aa4feaf68` | **ACCEPT**, no findings: scope, ancestor and last-component probes, items 4 and 6 replay, 122 tests, three mutants killed | `c4e64638978ffb6349433d6c038116b0a5c367b2a180ffea248b03dabe97910b` |

Non-builder rule (RL-230 §5.1): the code was built by Opus 5.5 (and its two lead fixes); every gate was a Sol 6.2 seat.

## Tests

`python3.13 -m unittest tests.contracts.cadence_looks.test_inst01_span_index`: 122 tests OK on the Air at `aa4feaf68`
(`taskpolicy -c utility`, TMPDIR under `/private/tmp`). The r5c seat ran the same module, 122 OK. Hosted CI: see the
PR's checks on the final head.

## Findings disposition

- Gate round 4: returned to spec; RL-232 removed the code its HIGHs concerned and kept its crash and `outer.sha256`
  fixes (built in `4b5b4929e`). Its other MED and LOW findings are dropped by RL-232 §1.2 (`verify-public` is not a
  gate and is not hardened further).
- Gate r5 HIGH and MED: fixed in `988305dca`; r5b HIGH: fixed in `aa4feaf68`; the item-1 nit: fixed in `aa4feaf68`.
- r5c: no findings.

## Not covered here

The record's TODO entries, the once-only review seat and its sandbox canary (RL-232 §1.1 items 2-4), and the
Mythos reader are procedure for the lead before the manifest pins the record. RL-232 §3's "not findings" (the truth
of a review record's text, `verify-public`'s reading of other phrasings, the real restore layout) belong to the
reader and the rehearsal.

Blind: no custody, energy, power, meter, transcript, withheld, key, sealed, restricted or registration-value file was
opened by the lead or any seat in this chain (each seat's report states its own blind status).
