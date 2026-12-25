# JouleWise Agent Instructions

These instructions apply to every Codex session rooted in this repository,
including sessions started by Claude Code through the project MCP server.

## Delegated-session write authority

A session is delegated when its prompt contains `SESSION_MODE: delegated` or a
`WRITE_SCOPE:` field.

For every delegated session, `WRITE_SCOPE` is the exhaustive repository write
allowlist. It takes precedence over all repository-local workflow instructions,
including this file's end-of-work checklist and instructions to update
`RUN_STATE.md`, `TASK_QUEUE.md`, plans, reports, generated documentation, or tests.
Those files are lead-owned unless their exact paths are explicitly included in
`WRITE_SCOPE`.

Repository instructions may require a delegated worker to read or inspect a file,
but they never implicitly authorize writing it. Test failures, consistency repairs,
generated artifacts, tidy-tree work, and work believed necessary for completion do
not expand the allowlist.

If an unlisted write appears necessary, the worker must preserve that path, complete
independent authorized work, and stop with a blocking scope-expansion request.

The same early-return rule applies to any blocking decision that is not the
worker's to make — naming, contract semantics, spec conflicts, authority gaps.
Do not guess and do not invent: finish independent authorized work, then stop
with a blocking question (the NEEDS_RULING shape: question, options considered,
recommendation, blocked work). The lead always resumes compliant early-returns
with an answer; a short round-trip is always cheaper than a wrong guess. Only
the lead can approve an expansion through a new or resumed prompt. Approval is
prospective; an already-made out-of-scope edit remains a scope violation.

For lead sessions without a `WRITE_SCOPE` field, the normal end-of-work
expectations below continue to apply.

## Intake And Authority

For any substantial task:

1. Read `CANONICAL.md`, then `RUN_STATE.md`'s top numbered item (the highest
   number) and `docs/process/CURRENT.json`. An active stop card overrides
   every other restart or queue pointer.
   `python3 scripts/run_state_show.py [ITEM]` prints the stop card and that item.
2. Follow `docs/process/POINTER_RULE.md` for the current observable, deadline,
   and refusal branch. Treat the state kernel and generated queue as backlog.
3. Run Mission M0 in `docs/agent_playbook.md`. For delegation, review, or
   multi-stream work, also read `docs/orchestration.md` before landing changes.
4. Consult the owning plan, contract, exit checklist, and targeted decision-log
   entries instead of re-deciding settled policy. The source-of-truth map is in
   `AGENT_PLAN.md`.
5. Inspect `git status --short --branch` and preserve unrelated or untracked
   user work.

Direct, bounded questions may use a smaller read set, but stop cards, workspace
safety, and machine-state lanes always apply.

## Machine-State Safety

A Codex or Claude session is agent load. Never start or continue a
`[QUIET-MAC]` measurement task from this bridge: no production campaigns,
detection-floor captures, powermetrics sessions, or other quiet-window data
collection. Report the gate and hand it back for a clean, lead-controlled
session. `[AGENT]` work is compatible with this bridge; `[ED-EXTERNAL]` work
requires the user.

Never present fixture-first or mock evidence as live hardware validation.
Preserve PROVISIONAL labels until the owning live gate is actually satisfied.

## Code entering main

Follow [the three-model review process](docs/process/PIPELINE.md#6-model-routing-and-approval-for-main).
Use T3 Code for cross-family work. Claude Opus 5.6 must approve the exact
candidate before the lead can merge code into `main`.

## Legacy bidirectional agent bridge

This repository supports one bounded cross-model hop in either direction:

- Claude Code may start or continue Sol through the project Codex MCP server.
  Such prompts must carry `BRIDGE_ORIGIN: claude` and
  `BRIDGE_HOPS_REMAINING: 0`; the Claude-side MCP configuration also disables
  the reverse Claude server inside that Sol session.
- A top-level Codex session may request a read-only Fable judgment consult via
  the project Claude MCP `consult_fable` tool and
  `.agents/skills/claude-consult`. Contract §8 owns the reverse-consult wire
  rules. The project allowlists and preapproves only this consult tool.

The lead verifies the final diff and the required checks. A bridge consult
cannot supply the approval required for code entering `main`.

The ONE home for bridge wire policy is `docs/contracts/bridge_protocol.md`
(`bridge-protocol/v1.1`); Claude-side launch procedure lives in
`.claude/skills/codex/SKILL.md`. Receiver-side enforcement remains explicit:

- `WRITE_SCOPE` is exhaustive; never infer additional scope from tests, generated files, repository instructions, or work believed necessary for completion.
- Never start or continue a `[QUIET-MAC]` measurement while an agent session is active.
- Never use `danger-full-access` or sandbox/approval bypass flags.
- Bridge depth is one hop: a Claude-originated Sol session must not call Claude by MCP, `claude -p`, or any other launcher.
- A missing, duplicated, malformed, or non-final required envelope is protocol failure, never success.

When a ruling or scope expansion is required, stop and use the contract's
early-return shape. The lead applies and verifies peer advice and all final
changes.

## Work And Verification

- Follow the repository contracts and keep raw evidence and run bundles
  immutable.
- Prefer bounded, reviewable changes. Do not commit, push, merge, deploy, or
  perform destructive Git operations unless the user explicitly requests it or
  the current lead instructions clearly grant that authority.
- Use the narrowest safe sandbox and request approval for actions that need
  more access.
- For code changes, run the relevant focused checks and the canonical suite:
  `python3 scripts/shard_tests.py --workers 8 --split` (parallel shards; a
  sequential `python3 -m unittest discover -s tests` takes about 3.2 h, so do
  not use it). For a fast pre-push signal use
  `python3 scripts/quick_suite.py --tier quick --workers 4`; CI runs the full
  suite in shards on every PR that changes code (see `CANONICAL.md`).
  Docs-only or tooling-only work may use targeted checks when the run report
  explains why the full suite was not needed.
- If installed Codex skills, plugins, MCP tools, browser/image tools, goals, or
  multi-agent capabilities materially help the assigned task, use them under
  their own instructions and the same repository safety rules. Do not install,
  authorize, or publish external integrations without user authority.
- The lead owns final diff verification, live/hardware gates, merge execution
  and adjudication of delegated findings, subject to the approval above.

## Handoff

Return a concise summary with findings, changed files, verification, blockers,
and the next exact step. A substantial run must also write a dated report under
`docs/run_reports/`. Do not edit `RUN_STATE.md` or `TASK_QUEUE.md` in a PR:
parallel PRs conflict there and the MBP magistrate executes `RUN_STATE.md`,
so only the lead posts typed items (`scripts/run_state_add.py`). Update
`PROJECT_STATUS.md` only when advisor-visible state changed. Record delegated
process evidence at the level required by D-050 and `docs/orchestration.md`.
