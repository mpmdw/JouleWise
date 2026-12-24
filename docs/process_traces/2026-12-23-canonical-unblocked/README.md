# Canonical checkout unblocked (2026-12-23, magistrate activation 808a2d25)

**Asked** (activation ea7426d2, Gmail `1a2a3e247c643196`, 09:10 PST): may the
next session put 13 edited files in the measurement Mac's main checkout back to
their committed versions and then update? The uncommitted edits dated from
2026-12-17 and overlapped five files changed by PR #1083.

**Ed's reply, verbatim** (Gmail `1a2a3e6e35790f70`, 09:15 PST): "yes"

**Done**, with no night job loaded and no night plist on disk:

1. The live diff was byte-identical to
   `/Users/edr/night-custody/magistrate/dirty-canonical-da4de954/tracked.patch`,
   and all 12 untracked files were identical to `untracked.tar` beside it.
2. `git restore` on exactly the 13 listed files. Afterwards `git apply --check`
   confirmed that the backup patch applies to `7998a3901`.
3. `git pull --ff-only` moved the checkout from `7998a3901` to `4fa0afe0b`.

The 12 untracked files stay in place. To recover the old edits, apply the patch
to `7998a3901`; it is not expected to apply cleanly to later commits.

Nothing here touches a measurement, a registration or a printed number.
RUN_STATE item 815 still holds: nothing is armed.
