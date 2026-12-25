# Synthetic strict-valid bundle

**Synthetic test data, not a measurement.** `bundle/` is a small run bundle that passes strict
validation. Tests clone it when they need a complete, valid bundle.

It is a compact derivative of the retired 450,000-line test bundle
`tests/fixtures/d117_v2_production/strict_seed_bundle` (see `docs/ARCHIVE.md`). That bundle was
synthetic too: a mock model (`mock-model`, target `synthetic_mac`) sampled by
`tests/fixtures/fake_powermetrics_process.py`, which replays the five frames of
`tests/fixtures/powermetrics_sample.plist` with new timestamps, intervals and energy counters.

What changed from the retired bundle:

- `raw/*.plist`: every frame is kept (75 run, 30 idle, 36 post-idle), but each keeps only its
  time, thermal state, host fields, rail power and energy, and four GPU fields. The per-CPU
  tables and GPU state lists are gone. `parse_powermetrics_records` returns equal records for
  both versions.
- `rich_telemetry*.jsonl`: the GPU state lists and CPU cluster lists are empty, except that each
  row of `rich_telemetry_idle.jsonl` keeps the first CPU of the first cluster. The CPU idle check
  reads it, and still returns the `cpu_admission` recorded in `metadata.json`
  (`tests/test_idle_admission.py` checks this).
- `summary_metrics.json`: re-reduced. Only `idle_mean_uncertainty.source_sha256` differs, because
  it hashes the idle plist.

Every other file is byte-identical to the retired one, so `ready_bytes` in `metadata.json` still
gives the old recording's size.
