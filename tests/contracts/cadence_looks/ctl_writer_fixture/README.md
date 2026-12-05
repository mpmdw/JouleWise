# Pinned ctl writer contract fixture

The archive contains the desk reader's inputs from two synthetic spans produced by the ctl runner at `f45e22e4efa6b48dd05f099f39eb62246e324177`. The issued kit is the public Git blob at `4937a7256` from PR #943. Its SHA-256 is `1d7d6f5fe8531b74401fb8d6e60b8fa17f068849e59ec3c241caaa6f523ff2bf`.

The generator runs the pinned span planner, span driver, scripted leg runtime, controller, and bundle writer. It supplies a fake host, clock, model, telemetry, meter, and soak reference. The writer creates the plan rows, attempt records, terminal maps, configs, episode records, and close receipts. The archive copies the files consumed by the reader byte for byte. Each test makes new Checked manifests and commits their hashes in a local synthetic book.

Two parts of each span are real-shaped rather than minimal:

- **Episode spec.** It is the prompt text of the kit's frozen `d_spam` template, `configs/campaigns/align_v4/stages/episodes-a/align-v4-episodes-a-e05.json`, byte for byte. The generator checks that template's SHA-256 against the kit's `frozen.paths` entry. `r1_runtime.step_spec` therefore keeps the issued values, including `chat_template_kwargs.reasoning_effort`. The rest of the template (model, hardware and sampling rate) stays synthetic.
- **Device record.** The synthetic telemetry's device record gains the members the pinned powermetrics adapter adds when it parses a capture. The adapter's own parser reads an invented plist stream and records `hw_model`, `kern_osversion`, `kern_bootargs`, `kern_boottime`, `parse_diagnostics` and `plist_anchor_offset_s`.

`degraded-device-records.json` holds records that the pinned writer emits only on degraded paths:
- reaped failed captures (`capture_reaps`), both proven absent and unproven;
- a failed capability precheck;
- the four rich-telemetry error keys;
- every `serialization_quarantine` row form.

These are built by the pinned reaping adapter (the one ctl resolves) and by the bundle quarantine pass. Their process runs are stubbed, so nothing is spawned.

To regenerate, supply pinned Python sources on `PYTHONPATH`, including `joulewise`, `scripts`, the pinned test host guard, and the four pinned test modules `tests/align/{r1_synthetic,w1_synthetic,test_pilot3_cache,test_apple_campaign}.py`. A `git archive` export of the runner commit has all of these and the template. The generator calls the test backend directly and needs neither MLX nor any live configuration. Use a new output directory and archive.

```sh
PYTHONPATH="$writer_sources" python3 -B tests/contracts/cadence_looks/ctl_writer_fixture/generate.py \
  "$fixture_scratch/spans" "$issued_kit" \
  "$writer_sources/configs/campaigns/align_v4/stages/episodes-a/align-v4-episodes-a-e05.json" \
  --archive "$fixture_scratch/inputs.tar.xz"
python3 -B -m unittest tests.contracts.cadence_looks.test_ctl_writer_contract
```

Wall-clock fields in runtime receipts and synthetic model paths vary across runs. The contract checks the writer's wire formats and the reader's verified links between files.
