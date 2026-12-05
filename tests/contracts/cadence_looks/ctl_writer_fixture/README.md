# Pinned ctl writer contract fixture

The archive contains the desk reader's inputs from two synthetic spans produced by the ctl runner at `f45e22e4efa6b48dd05f099f39eb62246e324177`. The issued kit is the public Git blob at `4937a7256` from PR #943. Its SHA-256 is `1d7d6f5fe8531b74401fb8d6e60b8fa17f068849e59ec3c241caaa6f523ff2bf`.

The generator runs the pinned span planner, span driver, scripted leg runtime, controller, and bundle writer. It supplies a fake host, clock, model, telemetry, meter, and soak reference. The writer creates the plan rows, attempt records, terminal maps, configs, episode records, and close receipts. The archive copies the files consumed by the reader byte for byte. Each test makes new Checked manifests and commits their hashes in a local synthetic book.

To regenerate, supply pinned Python sources on `PYTHONPATH`, including `joulewise`, `scripts`, the pinned test host guard, and the four pinned test modules `tests/align/{r1_synthetic,w1_synthetic,test_pilot3_cache,test_apple_campaign}.py`. The generator calls the test backend directly and needs neither MLX nor any live configuration. Use a new output directory and archive.

```sh
PYTHONPATH="$writer_sources" python3 -B tests/contracts/cadence_looks/ctl_writer_fixture/generate.py \
  "$fixture_scratch/spans" "$issued_kit" --archive "$fixture_scratch/inputs.tar.xz"
python3 -B -m unittest tests.contracts.cadence_looks.test_ctl_writer_contract
```

Wall-clock fields in runtime receipts and synthetic model paths vary across runs. The contract checks the writer's wire formats and the reader's verified links between files.
