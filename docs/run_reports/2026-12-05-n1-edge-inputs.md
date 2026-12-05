# N1 S0 smoke inputs, 2026-12-05

RUN_STATE item 735 records the missing N1 inputs and leaves S0 unissued. This
builder task stages the inputs for an Opus review and a separate lead decision
to issue S0. The harness remains PROVISIONAL.

## Input provenance

- For each model, the generator starts from the Part 1 absolute decode
  config `r01` and verifies its pinned suite manifest. It decodes the
  manifest's only item with special tokens preserved and re-encodes the
  result with special tokens enabled. It requires the original 42 IDs in
  order. The registration names the fixed Part 1 prompt by workload.
  This uses the existing index-zero sky-color prompt without padding or
  truncation. Flagged for the lead's review.
- The field-by-field comparisons matched `schema_version`, `run_id`,
  `model`, `quantization`, `hardware_target`, `interconnect`,
  `sampling`, and `run_metadata` exactly for both models. In
  `workload_profile`, `name`, `repetitions`, `warmup_runs`, and
  `output_tokens` matched. The generator replaces `suite_manifest_ref`
  and `suite_manifest_sha256` with `prompt_text` and
  `prompt_token_expectation`.
- The shared ordered-token digest is
  `4f88c0ffcf82e23308e2e27e66259ba89cff865b3fc74d23778a0ab2531115c8`.
  Both Hugging Face tokenizer revisions matched the respective Part 1
  tokenizer and chat-template hashes and reproduced all 42 IDs through
  the N1 adapter's inline encoding method. Verification used
  `tokenizers==0.22.2` and `transformers==5.12.1` with tokenizer files
  only. Two generator runs produced byte-identical configs.
- `configs/align/v4/r1_runtime.json` is the production file from pin A
  `2d347f721552fe03bdd19f113e7bad7a7c24908e`. Its SHA-256 is
  `bf2cb2e6503c46373b52b10f32642d95a66a6636a3d7caaad0ce8b2b756781df`.
- The manifest lives at the repo root so the inputs resolve through
  manifest-relative paths without parent traversal. It carries forward the
  two P2048 `r01` entries, Part 1 policy, and OS build from the prior
  handoff. [Manifest](../../n1-edge-inputs.json)

## Verification

- `n1.read_inputs` accepted the manifest. All six file pins resolved and
  all four benchmark configs passed `validate_workload`.
- The documented kit-generation command accepted the real input manifest
  against the main harness pin. Queue validation accepted five spans.
  The runner's dry plan accepted synthetic T0
  `2026-12-05T02:38:00-08:00`, with 5,550 s expected, 9,510 s reserved,
  and a fence end at 05:40:50 PST. The scratch report records the kit
  and queue digests bound to the PR head and the 12 S0 rows.
- Six targeted tests passed. The new module checks input and soak pins,
  workload validation, generation determinism, field preservation, and
  refusal of a changed token sequence. The three existing tests cover
  seeded scheduling, queue validation, and the S1 disk threshold. The
  full suite runs in PR CI under the local targeted-test constraint.
- The first hosted quick run caught the missing shard timing declaration
  for the new test module. Its temporary default weight changed the
  packing of the collector fixture shard, which reported subprocess
  timeouts twice. The overlay now uses the observed hosted weight of
  0.008 s from CI run 47515867793, job 145675838863.
- Live S0 and the independent Opus review are pending. After review and
  merge, the lead can rebind the kit and queue to the approved merge pin
  and issue S0 for a qualifying quiet window.
