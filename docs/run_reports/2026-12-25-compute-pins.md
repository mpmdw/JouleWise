# Fewer Git processes in the digest census

`scripts/digest_pin_census.py` finds every SHA-256 digest written into
`tests/` and `configs/` and works out which file each one describes. Some
documents record files as they were at an earlier commit, so the tool has to
read old versions from Git. It started one `git show` process for each of
those files. It also split a whole Python source file into lines again for
every function, class and module-level assignment it hashed.

## What changed

- `CommittedFiles` sends its requests to one `git cat-file --batch`
  process. Git answers with the object's type and byte count, then the bytes,
  and a separate missing-name response marks the end. The process starts
  at the first read and is stopped when the `with` block ends, including after
  an error. It reads one file at a time and stores none.
- Only a complete file is accepted from that process. A missing path, a
  directory, a name containing a newline or carriage return, or a process that
  dies is asked again with the original `git show` call, whose answer stands.
- `repin.registry_stale`, which checks the recorded digests, opens one such
  reader for the length of the check and passes it to `target_digest`.
- The batch process may keep at most 4 MiB of unpacked objects for reuse. Git's
  default is 96 MiB. The limit affects only what Git remembers between requests.
- Each Python file is split into lines once. The cut uses the line endings the
  Python parser uses and counts columns in UTF-8 bytes, as
  `ast.get_source_segment` does. The code uses none of `ast`'s private helpers.

The digest rules, the target keys, `_read_at` and `configs/pins/registry.json`
are unchanged.

## Measurements

Base `4019ebc1c`, Python 3.14.7, Git 2.50.1, a MacBook Pro (Mac15,9).
Runs were made one after another at nice 17, two for each cell, old and new
code reading the same tree. The desktop was in use, with a load average of
about 4 before and 6 to 9 during the final runs.

| Operation | Version | Wall time (s) | Git processes | Python peak (MiB) | Largest Git process (MiB) |
|---|---|---:|---:|---:|---:|
| Census | before | 78.8, 79.6 | 1,177 | 289, 282 | 23 |
| Census | after | 20.7, 20.7 | 53 | 303, 307 | 35 |
| `repin.registry_stale` | before | 8.7, 8.6 | 423 | 109, 112 | 20 |
| `repin.registry_stale` | after | 2.6, 2.7 | 33 | 108, 109 | 36 |

The census is about 3.8 times faster and the stale check about 3.3 times.

With Git's default limit the census's batch process peaked at 80 MiB. The
census's own 1,134 requests were replayed under other settings, twice each.
Every run returned the same bytes, and the total time stayed between 0.30 and
0.32 s.

| Setting | Largest Git process (MiB) |
|---|---:|
| Default | 80 |
| Object reuse limit 16 MiB | 49 |
| Object reuse limit 4 MiB (used) | 35 |
| Object reuse limit 1 MiB | 33 |
| Pack windows of 1 MiB, 16 MiB in total | 76 |

The Python process still peaks about 20 MiB higher than before in the census.
The Python and Git peaks need not coincide, so their sum, about 342 MiB against
312 MiB before, is an upper bound.

The rendered registry (2,880,006 bytes) and the full list of stale rows and
warnings were byte-identical before and after in every run. The committed
registry already differed from a fresh census at the base. It was not
regenerated.

## Checks

- Both targeted modules pass in the complete checkout on Python 3.11 and 3.14:
  `tests.test_digest_pin_census` (31 tests, nine new) and `tests.test_repin`
  (48 tests, one new and one rewritten). No unclosed process or pipe was
  reported.
- `test_historical_target_bytes_are_actually_rechecked` used to replace a Python
  function. It now uses `git replace` to make Git return altered bytes for the
  committed file, leaving the working copy and registry true. It requires
  exactly that row to be reported and the check to pass again once the
  replacement is removed. It passes on the base code as well as on this change.
  It fails if the check reads today's tree, reads another commit, ignores the
  mismatch or remembers bytes from an earlier check.
- `test_one_reader_serves_a_check_and_ends_with_it` fails on the base code, when
  the reader is not passed on, and when it is never closed.
- The old and new definition cutters agreed on 2,246 source texts (all tracked
  Python files under 60 kB, as stored and with CRLF endings; 103,426 recorded
  segments) and on 295,819 random synthetic modules with form feeds, Unicode
  separators, non-ASCII text and all three line endings.
- The first round caught 20 of 22 single edits to the census code. One
  survivor added a form feed to a pattern that never sees one. The other
  removed the call to stop Git before waiting for it to exit. The
  interrupted-read test now checks that the process receives that call.
  An earlier round exposed a missing test for a name ending in a carriage
  return, now added.
- Astra reran all 79 focused tests on Python 3.13 and 3.14 in the Pro
  checkout. Both runs passed. The full suite runs on GitHub Actions.

## Recheck after review

A fresh check on the Air ran both versions over the same tree, once per operation
on Python 3.13.18 with lazy fetching disabled. This check uses the code from
`f81ef0f11` as the baseline. The timings are observations during other work.

| Operation | Before | Revised | Git processes | Comparison |
|---|---:|---:|---:|---|
| Render the census | 83.76 s | 22.36 s | 1,177 → 53 | All 2,880,006 bytes matched |
| Check historical pins | 8.37 s | 3.16 s | 423 → 33 | Zero stale rows and one identical warning |

Neon found that the error-path test could pass before the second reader
started. It now interrupts the check after reading a historical target,
requires two readers and checks that the second has exited.

Three tests failed against the previous reader. They covered a leading dash
on a revision, a stalled batch and extra data shaped like another reply.
Git now receives an additional random invalid name after each path. Its
missing-name reply marks the boundary, so the reader can check the actual
length and final newline before accepting bytes. The pipe test also covers
a short reply and a wrong terminator. The fallback remains `git show`.
One 30-second batch deadline applies to the entire reply, including partial
reads. If it expires, the rest of that check uses the original reader.
This deadline does not bound the original Git command.

## Limits

- Timings are from one machine with other work running. They are not a
  benchmark.
- `scripts/digest_pin_census.py` and `scripts/repin.py` are listed in the Block 5
  sealed inventory. Both already differed from the sealed bytes at the base, so
  the existing warning is unchanged.
- The largest remaining census cost is matching every path against each
  document's text, followed by parsing. Neither was changed.
