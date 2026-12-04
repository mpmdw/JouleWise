# ctl-01 reader conformance (RL-233 §6)

RUN_STATE 712 leaves the RL-234 ctl clock-anchor count with the lead. This build covers the separate ledger handoff in RL-233 §6. The step-12 registration in RL-197 remains subject to the step-13 executing audit.

PR #943 is the `cl-ctl-01` kit issue path on the audit branch. PR #951 installed the ctl reader and schemas on `main`, and PRs #957 and #985 continued the ctl path there. The lead's 2026-12-04 03:12 PST decision accepts standalone PR #993 into `main` as the reader carrier and puts it second in the merge order, after PR #986.

`controls_book.Authority` keeps the instrument row present after first admission, retains its first revision, and checks its identity fields on every revision. It admits the executor's progress from committed to stage-1 committed to spent, with any added row fields. The instrument stage-1 event accepts 0 to 36 legs inclusive. The ctl event limit is 12.

RL-230 §6.1 step 20 uses the source inventory from PR #986 as merged on `main` at `81fe7bf353cf0d7c03b4cc1fe9d442dc0b9414a3`. The writer is `description_prints.py`. Its six leaf reasons and one whole-member reason match the list. The ctl manifest verifier pins the updated list bytes. The archived synthetic suites still verify against their original checksum manifests.

The two acceptance tests failed before the change at the original row equality check and the 12-leg limit. Both pass with the ctl reader on the executor's own synthetic row history. The CI job takes `controls_book.py` and the hold-reason list from PR #993. It resolves the reader's imports in the pinned executor tree. PR #993 retires the two previous refusal assertions and retains the stage-1 artifact-consumption test.
