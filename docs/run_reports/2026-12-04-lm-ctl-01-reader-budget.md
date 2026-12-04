# lm-ctl-01 reader repair for budgeted plan rows

2026-12-04 · Sol 6.2 builder · [AGENT]

RUN_STATE items 717–720 record the desk issue, the origin URL refusal and correction, and the subsequent certify refusal. The Sol diagnosis reproduced the second refusal with the pinned writer's output and traced it to the embedded plan comparison shared by the desk and stage 1. This change corrects the frozen reader in place. [RUN_STATE items 717–720](https://github.com/mpmdw/JouleWise/blob/96fe90c19bc27db282c16d0d26b7846ef60afef4/RUN_STATE.md#L1055), diagnosis at `/Volumes/JW-EXT/scratch/sol-ctl-certify-diag-1204/REPORT.md`.

The reader validates a supplied planner budget as an opaque positive JSON integer and omits only that top-level member from the embedded plan digest. The full Checked file, remaining plan tokens, standalone spec, script and runtime bindings still participate in verification. [Pinned planner](https://github.com/mpmdw/JouleWise/blob/f45e22e4efa6b48dd05f099f39eb62246e324177/joulewise/cadence/legs.py#L372), [pinned runner](https://github.com/mpmdw/JouleWise/blob/f45e22e4efa6b48dd05f099f39eb62246e324177/scripts/cadence_legs_runner.py#L594).

The fixture refresh used the pinned `plan_span` and `leg_spec_keys` over the frozen synthetic kit. The projection matched all 12 stored runtime specs. The archive refresh changed the 12 embedded plan rows and their synthetic Check digests. The generator now emits that same split. Existing acceptance assertions remain as issued. The four suite manifests and all 50 description executable pins verified locally.

The regression drives desk certify and stage 1 on the refreshed fixture and tests a change to each runtime-spec member, malformed and nonpositive budgets, and extra top-level and nested members. The local verification scope is the ctl tests under utility scheduling. The draft PR ledger carries hosted CI evidence. The scratch handoff report records the complete verification and mutation results.

After review and merge, the lead owns the replacement reader pin and desk packet update before issuing another attempt.
