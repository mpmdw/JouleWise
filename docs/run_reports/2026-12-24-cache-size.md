# Projecting a saved prefix for a hybrid model

The [cache-size guide](../phase_3/cache_size.md) describes a standalone
calculator. It lets us check a proposed transfer size independently of
the sender. It does not run a model, select a transport or decide whether
a phase milestone passed. The existing all-attention calculator stays
unchanged. It remains suitable for the all-attention tensor rows in the
Phase 3 table under its original assumptions.

## Why one prompt length can be misleading

On the [Qwen3.5-4B text tower](https://huggingface.co/Qwen/Qwen3.5-4B/blob/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a/config.json),
the all-attention formula counts 32 layers of keys and values. At
131,072 bytes per position that happens to predict the correct tensor
total at 536 positions. The actual projected slope is 32,768 bytes per
position. A comparison against the projected sequence-file total with
2% tolerance relative to the all-attention estimate accepts every length
from 523 through 550 inclusive. A single comparison in this range
would miss the error.

Use two widely separated saved lengths. Recover the slope by dividing the
byte difference by the position difference. Subtract the variable part
from each total to recover the intercept. For the guide's 4B and 9B
hybrids the expected file totals at 127 and 8,191 positions are
56,856,860 and 321,323,804 bytes. Equal sizes still leave model identity,
tensor contents and replay behavior to be checked separately.

## Source of the file terms

All links refer to the same llama.cpp revision as the CLI version line.

- The [converter](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/conversion/qwen.py#L458-L471)
  writes the linear attention geometry and layer map. The
  [text graph](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/src/models/qwen35.cpp)
  uses separate key and value head counts and equal linear head widths
  for this layout.
- Each recurrent layer has history for the kernel width minus one
  positions, covering Q, K and V channels, plus a square state per value
  head. See the [row widths](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/src/llama-hparams.cpp)
  and [recurrent writer](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/src/llama-memory-recurrent.cpp).
  On both 32-layer hybrids this gives 24 × 4 × (3 × 8,192 + 32 × 128²)
  = 52,690,944 fixed tensor bytes.
- The [sequence writer](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/src/llama-context.cpp)
  and [KV writer](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/src/llama-kv-cache.cpp)
  give 12 + 24 fixed bytes, plus 24 per main layer and another 20 for
  a recurrent cell where present. Per position allow four bytes for
  the ID, twelve for the basic position and sequence metadata, and twelve
  more for multi-axis positions in this hybrid layout.

## Scope and checks

The larger hybrid test also exercises the 64-layer text layout in
[Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B/blob/37561816e66b5b9153b1b64c10968c18c1e6f4a0/config.json).
It projects a byte count from the declared fields. It does not establish
runnable support for a particular checkpoint or conversion. The file
profile refuses a declared layer count above the pinned loader's bound,
including the MTP count even though those layers contribute no saved rows.
A test puts the signed offset limit between the tensor and file totals.

Reproduce with standard-library tests from the instrument directory.

~~~sh
python3 -B -m unittest tests.test_cache_size tests.test_kv_size \
  tests.test_authentication_io tests.test_audit_cli_examples
python3 -B -m joulewise.cache_size --version
~~~

All 74 tests passed on Python 3.13 and 3.14. The lead also checked the
module in a clean interpreter on 14 public dense configs at 17 saved
lengths each. A separate calculation summed every projected tensor row
and packed field. All 238 byte totals agreed. Two mixture-of-experts
configs were refused. These are arithmetic and parsing checks.

Gemini 4 Neon's early review raised three issues. The scope stays narrow
to avoid presenting an unverified file profile for Qwen2.5 or Llama 3.
The guide names the original command for those tensor estimates.
The reader now checks the same raw snapshot in ordinary and recorded
modes. Tests cover duplicate fields, nonfinite values, decoding and CRLF
preservation. The hybrid layout checks conflicting rotary and precision
declarations on both wrapper and text tower. The PR records the integrated
review and final decision.

On the integrated version Neon found two further issues. Five alternate
wrapper keys in the pinned converter can replace the text tower. New
tests demonstrated that the initial projection accepted all 15 combinations
of those keys and three supported input layouts. They now fail closed.
The tests also require the older-model hint to specify tensor estimates
and pin the accepted whitespace in a position list to ASCII.

Neon rechecked the revised build and found no further issues. Opus
identified three small follow-ups. The plan now explains both errors in
the all-attention formula for the 4B hybrid. The guide spells out the
Qwen3 restriction on explicit rotary settings. The tests check that a
competing `n_layers` field fails, a default `rope_parameters` dictionary
fails and a null value is allowed. On both Python versions I changed
each of these behaviours independently in memory. The updated test
caught all three changes. The production module is unchanged. The
focused suite and the separate arithmetic checks passed again.

## Scheduling the new tests

The first hosted run failed the quick suite and shard 2. The log tails
identified one failure in each. The shard schedule put the manifest
test on the failing worker and in the quick suite. Running
`ShardPartitionInvariantTests.test_every_discovered_module_has_timing_or_documented_exemption`
locally reproduced a failure naming only `tests.test_cache_size`.
The new module was missing a scheduling weight.

All 26 tests in the module passed in five separate Python 3.13 processes
on the Air. The [timing manifest](../../scripts/test_timings.json)
records the five elapsed times and their median of 0.507 seconds.
This hint admits the new tests to the quick suite. No exclusion,
allowance or test changed. These are development timings under other
load and have no bearing on inference performance.

Adding `tests.test_shard_tests`, `tests.test_quick_suite` and
`tests.test_docs_freshness` to the focused command gave 128 passing tests
on each of Python 3.13 and 3.14. The manifest check now covers all
580 discovered modules.
