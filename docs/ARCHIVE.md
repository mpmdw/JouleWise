# Archive: retrieving retired repository files

## July 7B decode floor, 2026-12-26

The three generated stages of `configs/campaigns/qwen25_7b_decode_floor_v1`
are preserved at commit `20132e47765f385d98eb4451b0e64769a3cd571c`.
The root order lists the runs but omits individual digests. The
[SHA-256 list](archive/qwen25_7b_decode_floor_v1.sha256) covers all 50 configurations
and three stage manifests. [Verification and scope](run_reports/2026-12-26-july-7b.md)
explain which files still have readers.

From the repository root, with that commit and its blobs available locally,
restore the complete historical directory outside the checkout.

```sh
(
  set -eu
  export GIT_NO_LAZY_FETCH=1
  dst=$(mktemp -d "${TMPDIR:-/tmp}/jw-july.XXXXXXXXXX")
  sums="$PWD/docs/archive/qwen25_7b_decode_floor_v1.sha256"
  git archive --format=tar 20132e47765f385d98eb4451b0e64769a3cd571c \
    -- configs/campaigns/qwen25_7b_decode_floor_v1 > "$dst/july.tar"
  tar -xf "$dst/july.tar" -C "$dst"
  cd "$dst"
  shasum -a 256 -c "$sums"
  printf 'Restored in %s\n' "$dst"
)
```

The restored files describe a retired experiment. Its July 2026 launch
instructions are historical.

## Unused source, 2026-12-25

The [diff for #1133](https://github.com/mpmdw/JouleWise/pull/1133/files) lists all the
removed files. Retrieve a file with `git show bb9b283ca:<path>`. For the last
version of the digest registry, use `016fad709`. The main groups follow.

- Block 6 R12 rehearsal rig: `scripts/b6_r12_*` (except `b6_r12_verify.py`, which
  `scripts/b6_r3_table.py` reads), `scripts/b6_synthetic_dry_run.py`.
- `tools/computer_use_mcp/` and `.codex-report/`.
- Arm-era tools: `joulewise/scheduler_gates.py`, `scripts/reauthor_clean.py`,
  `joulewise/window_duration_margins.py`, `scripts/record_window_duration_margins.py`.
- Block 5 rigs: `scripts/rehearse_b5_real.py`, `b5_e2e_synthetic.py`,
  `benchmark_b5_speed_plan.py`, `benchmark_b5_pack_parallel.py`, the alias
  `joulewise/b5_analysis/sensitivity_parallel.py`, `tests/b5_analysis/test_speed_plan.py`
  and `tests/test_b5_seal_landing.py`.
- Cadence R1 kept the committed-source check in
  `joulewise/align/apple/cadence_r1_registration.py`. The earlier revision
  also contained registration and receipt helpers for the retired kit.
- Draft tools: `scripts/paper_terms_lint.py`, `paper_renumber_refs.py`,
  `paper_prefill_resolvability_projection.py`.
- One-off tools: `scripts/qwen4_*` parity probes, `corpus_compat_receipt.py`,
  `promote_calibration_candidate.py`, `floor_reconciliation_receipt.py`,
  `reconcile_retained_powermetrics.py`, `land_window_records.py`.
- Digest-pin system: `scripts/digest_pin_census.py`, `scripts/repin.py`,
  `configs/pins/registry.json`. `tests/b5_analysis/test_frozen_files.py` now checks
  the inputs that released numbers rest on.

## Part C evaluator for W1, 2026-12-25

`main` held an older copy that nothing on `main` could launch: `scripts/align_r1_part_c.py`,
`scripts/align_r1_part_c_evidence.py`, their two test files, `tests/align/`, `tests/frozen/` and
`.github/workflows/partc-frozen-differential.yml`. The current version, with the full frozen v4 suite,
is on the W1 line, branch `ops/2026-11-28-w1-receipt` at `73325d5cb`. The removed copy is at
`bb9b283ca`.

## Public website, 2026-12-25

The owner no longer wants the public website, so its pages, sources, builder and hosting files
were removed from `main`: `docs/site/`, `docs/site_src/`, `site_capsule/`,
`scripts/build_site.py`, `scripts/pack_capsule.py`, `package.json` and `package-lock.json`. The
capstone report (`docs/report_src/`, `scripts/build_capstone.py`) stays. Every file is
intact at `bb9b283ca`:

```sh
git archive bb9b283ca docs/site docs/site_src site_capsule scripts/build_site.py scripts/pack_capsule.py package.json package-lock.json | tar -x -C /tmp/jw-archive
```

## D-117 production-proof fixture, 2026-12-25

The proof fixture under `tests/fixtures/d117_v2_production/` and the tooling that only it used
were removed from `main`. Archived copy of the fixture files:
[archive-d117-v2-production-tracked-fixture-v1](https://github.com/mpmdw/JouleWise/releases/tag/archive-d117-v2-production-tracked-fixture-v1).
Every file is intact at `bb9b283ca`. The original paths are:

- `tests/fixtures/d117_v2_production/strict_seed_bundle/**`: a synthetic run bundle (mock model,
  fake sampler; not a measurement). Tests now use the compact
  `tests/fixtures/synthetic_strict_bundle/`.
- `tests/fixtures/d117_v2_production/custody_store/manifest.json` and
  `tests/fixtures/d117_v2_production/transport_descriptor.json`: the census and pointer for the
  3.3 GB custody store, which stays in the GitHub release `fixture-d117-v2-production-v1` as
  `d117_v2_production_custody_store.tar.zst`, SHA-256
  `f1286bc814c9b392667a82443a2aa73df087ca126056d5046da597a310db9553`.
- `.github/workflows/d117-production-proof.yml`, `scripts/hydrate_d117_fixture.py`,
  `scripts/package_d117_fixture.py`, `scripts/replay_d117_decisive.sh`,
  `tests/test_d117_fixture_transport.py` and `tests/test_decisive_reference_resolution.py`.
- the proof itself, in `tests/test_mint_floor_artifact_generalized.py`
  (`test_coordinated_report_and_pin_change_refuses_against_floor_evidence`, its fixture builder,
  and the two tests of how the proof was split:
  `test_d117_production_proof_registry_partition_is_exhaustive_and_disjoint` and
  `test_d117_production_proof_split_partition`).

`tests/fixtures/d117_v2_production/issued/` stays, because live tests read it.

```sh
git show bb9b283ca:tests/fixtures/d117_v2_production/transport_descriptor.json
git archive bb9b283ca tests/fixtures/d117_v2_production scripts/hydrate_d117_fixture.py | tar -x -C /tmp/jw-archive
```

## Tests of retired packs and unread fixtures, 2026-12-25

Decision D-167 retired the Qwen2.5 packs, so the tests that regenerate them were removed. The files
are intact at `bb9b283ca`:

- `tests/test_d117_decode_contrast_plan.py`, `tests/test_d117_floor_qwen25_1p5b_plan.py`,
  `tests/test_d117_floor_qwen25_7b_plan.py` and `tests/test_d117_v3_family.py`.
- `tests/fixtures/v5_qualification/sizing_allowance_source.json`: a draft summary of real runs,
  replaced by
  `configs/campaigns/v5_qualification_25g83/sizing_sources/sizing_source_v2.json`.
- `tests/fixtures/results_prose_render/synthetic_c1_supplier_unknown_manifest.json` and
  `synthetic_malformed_input.json.invalid`.

## Process records archive, 2026-12-25

The owner approved moving finished process records off `main`. Their exact bytes are at commit
`bb9b283caf5849539484ba2171213abc0dfa93dd`, which is in `main`'s history:

```sh
git show bb9b283ca:<path>
git ls-tree -r --name-only bb9b283ca -- <directory>
```

The [archive-process-records-2026-12-25](https://github.com/mpmdw/JouleWise/releases/tag/archive-process-records-2026-12-25) release has one tarball per set, except
`legacy-synthesis`. Its `SHA256SUMS` lists every released file under its original path.
4 files that name a machine are only in Git history.

| Set | What it held | Files | Lines | Files in release |
|---|---|---:|---:|---:|
| `b5-transfer` | File lists (path, size, SHA-256) for the Block 5 evidence tars. The rows a test needs are in `tests/fixtures/b5_transfer_manifest_rows.json` | 14 | 599,001 | 14 |
| `rev6-windows` | Original harvest records of calibration windows C1 and C2. `tests/fixtures/rev6_harvest_identity.json` keeps their identity fields and digests | 8 | 148,468 | 8 |
| `block3-checksums` | Generated `SHA256SUMS` lists for the Block 3 probe windows | 2 | 23,580 | 2 |
| `block5-working-papers` | Block 5 briefs, reviews and desk scripts | 118 | 14,273 | 118 |
| `run-reports` | Finished run reports, 7 to 24 November | 99 | 8,267 | 96 |
| `b5-speed-plan` | The finished Block 5 speed plan and its ledgers | 8 | 7,094 | 8 |
| `old-paper-notes` | September paper reviews and a generated projection JSON | 10 | 51,942 | 10 |
| `legacy-synthesis` | August paper-portfolio synthesis | 1 | 11,245 | none |
| `branch-prune-tables` | Tables behind the November branch prune | 7 | 48,248 | 7 |

The branch-prune scripts (`scripts/ops/`) and `tests/test_prune_ops.py` were removed at the same time.

## Window-status publisher retirement, 2026-11-11

`WINDOW_STATUS.md`, `scripts/window_status.sh`, and `tests/test_window_status_guard.py`
were retired on `main` in favor of [`CURRENT.json`](process/CURRENT.json) and
[the pointer rule](process/POINTER_RULE.md). The W1 line is unchanged.
Their exact pre-retirement bytes remain at commit
`a6c0e6be0d1c83d47f6454fb650bae670a3013f5`. Read them offline with:

```sh
git show a6c0e6be0d1c83d47f6454fb650bae670a3013f5:WINDOW_STATUS.md
git show a6c0e6be0d1c83d47f6454fb650bae670a3013f5:scripts/window_status.sh
git show a6c0e6be0d1c83d47f6454fb650bae670a3013f5:tests/test_window_status_guard.py
```

## Release-day file prune, 2026-11-10

The second prune retains files at the annotated tag
`archive/process-traces-before-release-prune-2026-11-08`, commit
`901d7580def7862127ad2f4acb33011286d7e688`. A citation of the form
`archive/process-traces-before-release-prune-2026-11-08:<path>` is a Git
object path. Read it offline with:

```sh
git show archive/process-traces-before-release-prune-2026-11-08:docs/run_reports/2026-11-06-b5-robust-executing-review.md
```

Use `git ls-tree -r --name-only <tag> -- <repo-directory>` to find an archived
file, or `git restore --source=<tag> -- <repo-path>` to restore one when a
current reader needs it. No fetch is needed when the tag is already local.
Never use these commands to inspect sealed custody or measurement data.

Per-file KEEP/DELETE decisions are in `docs/ops/FILE-PRUNE-G1.tsv` and the
subsequent group inventories. Retention is checked against each deleted
file's exact blob, rather than inferred from a tag name. The earlier ops
census and rollback tables are immutable historical snapshots: paths in
them describe their recorded tree, not required files in today's checkout.
Current readers, authority, seal records, errata and live state pointers stay.

## First prune, 2026-11-06

On 2026-11-06 about 8,100 files were removed from `main` in the hard prune
([run report](run_reports/2026-11-06-repo-prune.md); current tools are listed in
[CANONICAL.md](../CANONICAL.md)). Most were process traces, legacy docs, old run reports and
reviews, and stale campaign configs. A smaller set was dead or superseded code with its
tests.

Nothing was rewritten out of history. The last `main` before the prune is kept in two refs
that will never be deleted or moved:

- tag `archive/pre-prune-2026-11-06` (annotated)
- branch `archive/pre-prune-2026-11-06`

Both point at commit `eeea6d5cfac225bfa3609a9ca443eca66918ca2a`.

## Getting an old file back

```sh
git fetch origin --tags

# read one file
git show archive/pre-prune-2026-11-06:docs/process_traces/2026-10-27-l9-restart/ED-RULING.md

# list what was under a removed folder
git ls-tree -r --name-only archive/pre-prune-2026-11-06 -- docs/legacy/

# restore a folder into a scratch directory (outside the repo, or ignored)
git archive archive/pre-prune-2026-11-06 docs/stream_logs | tar -x -C /tmp/jw-archive

# see when a file was removed, and what removed it
git log --diff-filter=D --oneline -- <path>
```

On GitHub, the same file is at
`https://github.com/mpmdw/JouleWise/blob/archive/pre-prune-2026-11-06/<path>`. Markdown links
in kept documents that pointed at removed files were rewritten to that form.

Plain-text citations of removed paths (for example in `docs/decision_log.md`, `RUN_STATE.md`
or `TASK_QUEUE.md` prose) were left as written. They are history: read them with the
`git show` form above.

## Bringing a file back to main

Only when a live tool reads it or a current runbook needs it. Restore it with
`git checkout archive/pre-prune-2026-11-06 -- <path>`, say why in the PR, and add the reader
to [CANONICAL.md](../CANONICAL.md) if it is the current tool for a job.
