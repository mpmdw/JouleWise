# 2026-12-07 · WP2 item packet renderer

Mission M0 found no active stop card. This was an Air-side tooling package
from the December 6 dispatch, §3.3 WP2, with the lead's two follow-up rulings.
The public examples were RUN_STATE items 751, 753, 754, 764, and 769.

`scripts/render_item_packet.py issue` reads one JSON object from stdin and
prints the heading, pointer, body, owner, and supersession list for lead review.
Set `campaign`, `span`, `pin`, `band`, `kind`, `action`,
`predecessor_item`, `continue_predicates`, `refusal_keys`, `pointer`, and
`digests`. Set both `arm_by` and `pointer.deadline` for an arm instruction.
The templates describe pending work and use `pointer.wait: "none"`.
Set `supersedes` to the preceding item number or numbers for a re-issue.

Each digest entry has `path` and `sha256`. An optional `commit` points to
the Git commit holding that source when it differs from the execution pin.
N1 needs the span `kit`, `queue`, and `kit_index`. A BYTES pack hand-off
needs its `pack_plan`. The renderer hashes regular files from the named
commits and checks its pointer with the existing parser before printing.
The lead publishes through `scripts/run_state_add.py`.

`replay-754` takes only `runtime_sha256`. It checks the full digest in public
item 753 at the pinned commit. The output is marked as a historical replay
and grants no authority to run a step. Issuance requires the source bytes.

Verification used a private TMPDIR and one unittest process. The first hosted
quick run flagged the standalone renderer test module because it had no
timing-map entry. The renderer tests now live in the existing typed-item
suite. The hosted fixture guard also flagged direct Git initialization.
The tests now use the shared disposable Git fixture helper. The focused
run passed 107 tests.

```sh
python3.13 -B -m unittest tests.test_run_state_items tests.test_gen_current tests.test_git_fixture_maintenance
```

An attempted local run of the shard timing test triggered whole-suite import
discovery and hit permission denials on archive path existence checks. No
restricted contents were returned. The replacement check used only the
discovered module paths and the timing map. All 565 module paths had coverage.

The focused scope followed the dispatch's local testing limit. The draft PR
is the hosted CI record.

The 751 abbreviation and a one-digit change to the full digest refused with
empty stdout. The 754 transcription replay rendered without a deadline.
Either deadline field alone and a one-second mismatch refused. Equivalent
offsets passed the pointer parser. The 764 → 769 case refused until item 764
was named in `supersedes`. Issuance tests used synthetic Git sources for S3,
S4, and BYTES hand-offs, including missing sources and digest mismatches.

The next step is the independent executing review of the draft. The lead
can render the operational S3, S4, and BYTES packets once the exact approved
source commits, predecessors, and arm-by times are named. No operational
packet was issued or validated on hardware in this run.
