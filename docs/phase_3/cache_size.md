# Project a saved text prefix

Use `python3 -m joulewise.cache_size` for the supported Qwen3 and Qwen3.5
text layouts. Check the config fields even if the model name looks familiar.
For the Phase 3 table’s Qwen2.5 and Llama 3 models, keep using
`python3 -m joulewise kv-size CONFIG` (the `joulewise.kv_size` helper)
for F16 tensor estimates after confirming every layer uses full attention.
That helper omits recurrent state and file overhead. It gives incorrect
results for Qwen3.5 even when it exits successfully.

Run from the project’s `instrument/` directory with a local, raw Hugging Face
`config.json` in UTF-8. The reader rejects duplicate keys, nonfinite numbers,
numbers that overflow a finite float, and reserved `estimator_registration`
keys. Supply the count of **positions actually saved**. For a
1,024-token prompt with one token held back, use 1,023. The command makes
no subtraction. Use ASCII digits and commas. Optional surrounding ASCII
whitespace and leading zeroes do not affect the count.

```sh
python3 -m joulewise.cache_size Qwen3-4B/config.json --positions 127,8191
python3 -m joulewise.cache_size Qwen3.5-4B/config.json --positions 1023 --carrier llama.cpp-seq-v4
python3 -m joulewise.cache_size --version
```

For Qwen3, omitting the carrier gives F16 tensor bytes and
`projected_file_bytes=unknown`. Qwen3.5 requires the carrier. For either
model, select the carrier only when the writer matches the profile below.
An unsupported input exits 2 with an error on stderr and no projection.

## What the numbers include

For N occupied positions, the first two byte fields describe tensor data.
The file total also includes headers, position records and one token ID per
position. The human-readable value describes the tensor total.

| Config | Tensor bytes | Sequence-file bytes |
|---|---:|---:|
| [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B/raw/1cfa9a7208912126459214e8b04321603b3df60c/config.json) | 147,456 N | 900 + 147,472 N |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B/raw/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a/config.json) | 52,690,944 + 32,768 N | 52,691,768 + 32,796 N |
| [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B/raw/c202236235762e1c871ad0ccb60c8ee5ba337b9a/config.json) | 52,690,944 + 32,768 N | 52,691,768 + 32,796 N |

At 1,023 positions, either of these Qwen3.5 configs projects to 86,212,608 tensor bytes and
86,242,076 file bytes. Eight full-attention layers grow with N. The other
24 layers each retain one convolution history and one recurrent state.
The main sequence excludes the extra multi-token prediction (MTP) layer.
Both configs have the same cache dimensions despite different hidden
widths. Equal byte counts cannot establish checkpoint identity or state
compatibility. Never load one model’s cache into another.

The Python function `joulewise.cache_size.project(config, positions, carrier=None)`
accepts a parsed config and one positive position count. It returns a frozen
`Projection` with the same byte fields and raises `ValueError` on refusal.

## Scope of cache-size/v1

The `llama.cpp-seq-v4` profile models `llama_state_seq_save_file` at
[llama.cpp revision 7b923e60af99239b876f33c192b736623ab573cf](https://github.com/ggml-org/llama.cpp/tree/7b923e60af99239b876f33c192b736623ab573cf).
It assumes one text sequence in one stream, F16 K and V, untransposed V,
F32 recurrent tensors, main layers only, no window and no rollback.
The file profile limits main plus declared MTP layers to
[512](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/src/llama-hparams.h#L11)
as in the [loader](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/src/llama-model.cpp#L1649).
A version-4 file marker alone cannot establish those conditions.
Whole-session files from `--prompt-cache` and buffers returned by
`llama_state_seq_get_data` have different headers and fall outside this profile.

The supported model types are `qwen3` and `qwen3_5_text`. The latter can
appear under `text_config` in a `qwen3_5` wrapper. Use explicit attention
and KV head counts, head width and main layer count. For Qwen3.5, include
the full layer map and corresponding interval, all five linear attention
dimensions and the MTP layer count. The pinned graph requires equal linear
key and value widths and an integral number of value heads per key head.
The tool takes sizes from the text tower even if the wrapper repeats them.
The tool rejects alternate wrapper keys such as `llm_config` because
the [converter](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/conversion/base.py#L1863-L1877)
can replace the text tower before reading its dimensions.
Missing dimensions stay errors. An explicit `mamba_ssm_dtype` must be
`float32` on either level.

This profile requires `rope_scaling` to be absent or null. For Qwen3 the
same rule applies to `rope_parameters`, even for a dictionary that names
the default settings. Qwen3.5 uses interleaved multi-axis rotary positions. The
converter supplies default sections when omitted. Explicit sections must
have two to four nonnegative integers with the first two positive. An
explicit `mrope_interleaved` must be true. These checks limit accepted
configs and do not certify that a model will convert or run.

These are offline projections. Check that conversion preserved the shapes
and that the writer matches the profile before comparing against actual
files at widely separated lengths. Memory allocation, replay correctness,
transfer time and energy require separate evidence.
