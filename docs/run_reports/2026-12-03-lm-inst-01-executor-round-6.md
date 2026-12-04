# lm-inst-01 executor round 6, PR #986

2026-12-03. Sol 6.2 builder. Started at `3a769bb3d`. The assigned [AGENT] work was the four changes in RL-236 §6 at audit commit `492c636b3`. Public RUN_STATE item 693 was the checkout pointer.

| Ruling | Change and verification |
| --- | --- |
| R6-1 | `stamps` takes a `committed` row. The worker writes `stamps-pass.<manifest_sha256>.json` exclusively at mode 0600. The record binds the manifest, input record and canonical census `positions`. Tests cover refusal after stage 1, a repeat on the same manifest, a revised manifest in the same book, and the pass → stage 1 → stage 2 order. An audit hook checks that stage 2 leaves the pass file unread. |
| R6-2 | Success and a leg return emit one canonical JSON notice with the three bindings, the private record digest and aggregate counts. Tests compare the notice with the record and check the existing return stderr line. The RL-195 value probe still runs in the worker. |
| R6-3 | A missing bundle member names its path in the worker's pre-read refusal. The worker test covers exit 2, empty stdout and an absent pass record. |
| R6-4 | A script extracted the piece-1 heading and paragraph from both RL-236 copies and appended them to the deviations file. A byte comparison and the `Deviations` test pin the section beside the five earlier rows. |

The executable check required one refreshed dependency. `description_worker.py` is embedded in the reader's dependency inventory. The branch comparison with `origin/main` had zero intersections with the executor code-pin inventory. The frozen suite and scoring code are byte-identical to round 5.

Focused local checks used invented fixtures under `taskpolicy -c utility`, with at most two jobs. Hosted CI carries the full frozen suite. The final run IDs and local results are in the seat report. [PR #986](https://github.com/mpmdw/JouleWise/pull/986)

The next gate is a fresh executing review of the round-6 head. The lead owns the real stamps pass and the cold-pass packet.
