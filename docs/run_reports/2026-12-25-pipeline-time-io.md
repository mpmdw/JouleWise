# Pipeline-time report Git diff-tree batching

25 December 2026. The integration base is `f81ef0f11`. This change removes eager
`dict.setdefault` recomputation in
[`scripts/pipeline_time_report.py`](../../scripts/pipeline_time_report.py)
and batches distinct `ci` push commit classifications through a single
`git diff-tree --stdin` invocation per chunk in
[`joulewise/pipeline_time/sources.py`](../../joulewise/pipeline_time/sources.py).

Monitor `sources.gather`, pipeline watchers, the intentional second
pointer fetch, report formatting, and `sources.state_only_commit`
semantics are unchanged. No live forge, network, personal, or campaign
data were used.

## Implementation summary

- [`sources.py`](../../joulewise/pipeline_time/sources.py) factors the
  existing path predicate into `_state_only_paths` (shared by
  `state_only_commit` and `state_only_commits`) and adds
  `state_only_commits(repo, shas, runner=default_runner, batch_size=1000)`.
- `state_only_commits` deduplicates inputs while preserving first-seen
  key order, batches full 40-hex SHAs with
  `git -C <repo> diff-tree --stdin --always --encoding=UTF-8 --format=tformat:%x00%H --name-only -r -m --first-parent`,
  and accumulates paths across repeated headers emitted for multi-parent
  merges (`-m`).
- Singletons, non-40-hex revisions and IDs that also name local paths
  use the original single-commit call. Nonzero status, warnings on stderr
  or malformed batch output trigger that same fallback for the chunk.
  Signature binding checks whether a runner accepts `input_text` before
  invocation. Errors inside the runner still propagate.
- [`pipeline_time_report.py`](../../scripts/pipeline_time_report.py)
  collects matching `ci`/`push` `headSha` values and delegates to
  `sources.state_only_commits(REPO, push_shas, runner)`.

## Review adjustments

- Made synthetic fixture creation in
  [`tests/test_pipeline_time_report.py`](../../tests/test_pipeline_time_report.py)
  hermetic under `GIT_NO_LAZY_FETCH=1 GIT_OPTIONAL_LOCKS=0` by sanitizing
  only fixture-setup subprocess environments while preserving the
  caller's environment for code under test.
- Reproduced two cases where the first implementation diverged. A
  runner could raise an internal `TypeError` only on the batched path.
  Git could also reject a command-line revision that names a local
  file even though its stdin parser succeeds. Both have regression tests.
- Replaced the original 790-line draft with focused regression coverage (root, empty, state/non-state/mixed, rename, merge,
  odd-path, missing, uppercase/duplicate ordering, incomplete/non-git
  fallback, bad stdout/stderr and weird-runner fallbacks, and end-to-end
  `gather` + `report.build` byte parity and process counts).

## Integrated candidate on the Air

On Python 3.13.18 and Apple Git 2.50.1 the local median fell from
**5.750 s to 47.9 ms** (about 120×) after both fixes. The baseline
used the report loop from `f81ef0f11` and the same single-commit
classifier. Over five alternating-order trials after one warm-up, the
ranges were 5.647–6.467 s and 46.2–50.3 ms. The fixture used 350 known
commits and ten missing IDs, 560 pushes among 1,000 records. All runs
agreed on ordered classifications, summary and all 1,694 report bytes
(SHA-256 prefix `568ef44bb6bd8f4b`). Real local Git invocations fell
from 562 to three. The fixture used a packed local origin and fixed
forge responses. This measures the local part of the report, so network
time will reduce the speedup seen by an operator.

## Earlier controlled benchmark on the Pro

These measurements and parity checks used the initial implementation
against `4019ebc1c`, before the two regression fixes above.

### Method and assumptions

- **Environment:** macOS Apple Silicon host, Python `3.14.7`,
  `git version 2.50.1 (Apple Git-155)`, caller env
  `GIT_NO_LAZY_FETCH=1 GIT_OPTIONAL_LOCKS=0`, serial execution (1 worker).
- **Fixture:** Disposable local bare `origin.git` and `git gc`-packed
  clone in `tempfile.TemporaryDirectory()` (cleaned up on exit), seeded
  with ~500 tracked files across nested directories and 350 commits
  (root, state-only, code, mixed, empty, 2-parent merges, renames, odd
  paths) plus 10 missing 40-hex SHAs.
- **Measured path:** End-to-end `gather()` + `report.build()` with fixed
  report clock, stubbed `gh run list` and `gh pr list` JSON, and real
  `git fetch`, `git show`, and `git diff-tree` via `alarms.default_runner`
  (1 warmup + 5 timed trials per variant).
- **Scope and exclusions:** Network latency for GitHub (`gh`) and remote
  `git fetch` is excluded; wall times measure local Git and Python work
  only over finite workloads of 100–360 distinct push SHAs (150–560 `ci`
  push runs, 250–1,000 total runs matching default `--run-limit 1000`).

### Results

| Scenario (distinct / push / total runs) | Variant | Median (min–max) ms | Real Git procs (`fetch`/`show`/`diff-tree`) | `diff-tree` pipe I/O (in / out) | Report bytes (SHA-256 prefix) | Speedup vs `4019ebc1c` |
|---|---|---:|---:|---:|---|---:|
| **A:** 100 / 150 / 250 | `before_4019ebc1c` | 2,168.3 (2,143.5–2,200.4) | 152 (1 / 1 / 150) | 0 B / 4,123 B | 1,719 B (`e5e2407e5656d8f4`) | 1.0x |
| | `dedupe_only` | 1,470.9 (1,446.3–1,489.1) | 102 (1 / 1 / 100) | 0 B / 2,763 B | 1,719 B (`e5e2407e5656d8f4`) | 1.5x |
| | `after_batched` | **59.3** (57.5–60.7) | **3** (1 / 1 / 1) | 4,100 B / 7,482 B | 1,719 B (`e5e2407e5656d8f4`) | **36.5x** (24.8x vs dedupe) |
| **B:** 250 / 400 / 650 | `before_4019ebc1c` | 5,749.1 (5,404.2–6,007.5) | 402 (1 / 1 / 400) | 0 B / 11,186 B | 1,725 B (`8a9ee286321aa695`) | 1.0x |
| | `dedupe_only` | 3,447.5 (3,428.2–3,520.3) | 252 (1 / 1 / 250) | 0 B / 7,008 B | 1,725 B (`8a9ee286321aa695`) | 1.7x |
| | `after_batched` | **58.8** (58.4–60.9) | **3** (1 / 1 / 1) | 10,250 B / 18,807 B | 1,725 B (`8a9ee286321aa695`) | **97.8x** (58.7x vs dedupe) |
| **C:** 360 / 560 / 1,000 | `before_4019ebc1c` | 7,693.7 (7,615.0–7,740.2) | 562 (1 / 1 / 560) | 0 B / 15,431 B | 1,726 B (`13637f314165d4b2`) | 1.0x |
| | `dedupe_only` | 5,185.4 (5,102.5–5,376.8) | 362 (1 / 1 / 360) | 0 B / 9,838 B | 1,726 B (`13637f314165d4b2`) | 1.5x |
| | `after_batched` | **62.2** (61.6–62.4) | **3** (1 / 1 / 1) | 14,760 B / 26,357 B | 1,726 B (`13637f314165d4b2`) | **123.8x** (83.4x vs dedupe) |

All three scenarios produced byte-identical report Markdown, identical
summary lines, and identical `Inputs.state_only` dicts (keys, order,
values), while reducing real Git subprocesses from 152–562 to 3
(`gh` stub calls remained 2). Pipe I/O adds ~41 B/SHA on stdin and
~43 B per commit/parent header on stdout (~41 KB total in Scenario C).

## Offline extended parity evidence

One-off parity checks were executed offline in disposable temporary
repositories under `GIT_NO_LAZY_FETCH=1 GIT_OPTIONAL_LOCKS=0` (temp
directories cleaned up on exit) and matched `sources.state_only_commit`
on every case:

- 18 commit shapes: root, orphan empty root, base, mode-only (`chmod`)
  doc/code changes, symlink add and deletion, doc-to-doc and doc-to-code
  renames, `-s ours` doc merge, parent-2-identical merge, empty merge,
  3-parent octopus merge, leading-dash/leading-space/trailing-space/
  whitespace-only/newline/backslash paths, and missing 40-hex SHA.
- Non-commit 40-hex objects (annotated tag, tree, blob) and bad CLI
  tokens (`--root`, two space-separated SHAs) via stderr/non-40-hex
  fallback.
- Repo configs: `diff.renames=copies`, `core.quotePath=false`,
  `format.pretty=fuller`, `core.abbrev=7`.
- Incomplete repos: shallow `--depth 2` clone, missing tree object,
  corrupt loose commit object, and partial clones (`--filter=blob:none`
  and `--filter=tree:0 --no-checkout` with unreachable origin, cloned
  with hermetic fixture env and queried under `GIT_NO_LAZY_FETCH=1`).

## Risks and boundaries

- Any non-empty Git stderr (for example, a noisy global config warning or
  a non-commit 40-hex object in a batch) triggers safe per-SHA fallback
  for that chunk (`1 + N` processes instead of `1`), trading speedup for
  correctness without interpreting specific error messages.
- In a corrupt or missing-tree repository (`rc != 0`), fallback runs
  `1 + N` single calls for the affected chunk so intact commits still
  classify accurately.
- A test runner stub that accepts `input_text` and returns `(0, "", "")`
  for `--stdin` while only matching SHAs in `argv` looks identical to
  all-missing 40-hex SHAs (`None`); 2-arg stubs and unformatted-output
  stubs fall back automatically.
- If a working tree literally has a root-level file named after an
  earlier commit's exact 40-hex SHA, single `git diff-tree <sha>` fails
  as ambiguous. The batch path detects this case and preserves that result.

## Local verification

```sh
python3 -B -m unittest tests.test_pipeline_time_report \
  tests.test_pipeline_time_detect tests.test_pipeline_time_alarms \
  tests.test_pipeline_time_ledger
GIT_NO_LAZY_FETCH=1 GIT_OPTIONAL_LOCKS=0 python3 -B -m unittest \
  tests.test_pipeline_time_report
```

The earlier Pro run passed 86 tests in 2.49s (all four modules) and five
tests in 2.13s under `GIT_NO_LAZY_FETCH=1 GIT_OPTIONAL_LOCKS=0`.

### Recheck after review

Astra reproduced and fixed two differences in the original batch path.
An exception inside a runner now propagates and a revision that also
names a file takes the original single-call path. Neon then found that
the new module had no scheduling entry and that a string repository
path failed only for a batch. The revised test combines a string path,
an ambiguous revision and two batchable revisions. It checks the results
and exactly two Git invocations. Five fresh processes gave a median
2.262 s for the module, recorded in the timing map.

On the Air all 86 tests passed again on Python 3.13 and 3.14, as did the
five tests with lazy fetching and optional locks disabled. The same
1,000-record fixture under concurrent desk load took 10.385 s with the
old code and 90.9 ms with the revised code (medians after one warmup).
The ranges were 8.482–14.890 s and 61.5–129.7 ms. Each comparison
matched the 1,694 bytes of output, ordered classifications and summary.
Git invocations fell from 562 to three on every repetition. These
figures measure local processing with fixed responses from the forge.

## Follow-up on output encoding

The formatted batch header inherited Git's log encoding, unlike the old
single-commit call. The Air reproduced decoding failures for UTF-16 and
UTF-32, while both single-commit results were correct. Batch headers now
request UTF-8 explicitly. One test sets UTF-16 on a real disposable
repository. Another returns a nonzero status with no error text and
plausible but wrong paths. The reader must discard that batch.
