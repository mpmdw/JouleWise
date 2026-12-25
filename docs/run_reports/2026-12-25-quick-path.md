# A path mistaken for a number in Quick

## Reproduction

On December 25 the [Quick job on main](https://github.com/mpmdw/JouleWise/actions/runs/51830766850/job/160239055398) rejected `1e51` in a temporary directory named `s10-driver-m3v_1e51`. The driver had printed the path of its output file followed by its SHA-256. The test scanned the path for floating-point numbers. An [earlier failure on December 4](https://github.com/mpmdw/JouleWise/actions/runs/47362836197/job/145145994701) matches the same assertion and source line. It reported `37e8` in `s10-driver-r5q_37e8`.

Astra replayed the two directory names, a name containing `7331`, a name containing `3.125` and a clean name as temporary parents. Each replay ran the existing synthetic driver tests T2, T3 and T4 plus the timed T2 and T3. On each of Python 3.13.18 and 3.14.6, the original methods failed nine of the 25 checks. Each numeric path tripped both T3 invocations. The marker path also tripped T4. The new version passed all 25. Neither version accepts whitespace in a custody path. T17 checks that separate refusal.

## Output contract

Opus 5.6 proposed checking every byte of stdout against the expected record path from the fixture, a space, the SHA-256 computed from the record on disk and a final newline. T3 always uses a valid custody name containing both marker digits and exponent notation. Astra applied the same check to the two T4 refusals and narrowed the T3 file exemption to the actual restricted output directory. Names in ancestors or other subdirectories can no longer hide public files. Stderr and public files still undergo the original content checks. The timed wrapper exercises the same T3 method.

Astra injected wrong paths, incorrect digests, an extra line, inserted data, missing newlines, leaked markers and numeric tokens, changes to the underlying file and extra files, including a decoy directory named `restricted`. The driver tests rejected all 40 applicable mutations on each Python. This check used synthetic fixtures only. The opt-in joined science run remains out of scope. No production file, skip condition, matcher or test name changed.

## Retry exposure

In the 30 days ending at 03:30 UTC on December 25, the earlier incident was the only one identified in the 576 PR runs. The [successful retry](https://github.com/mpmdw/JouleWise/actions/runs/47362836197/job/145182213334) occupied a runner for 241 seconds and waited 177 seconds for dispatch. The other first-attempt jobs had passed. Their timings carry over in the retry response and count only once. This is 6 minutes and 58 seconds of avoidable retry time at that frequency. It excludes the time before the rerun was requested. A passing Quick run has no expected wall-time reduction from this fix.

## Review

Opus prepared the first synthetic fixture change. Astra reproduced the two failures from Actions logs, checked the refusal path, added the restricted-directory control and verified the final test patch. The pull request records independent review and the final decision for the candidate commit.
