"""Single-use local T17 S0 controller. No installation, commands or release authority.

The separately verified device supplies authenticated observations and effects.
Setup never obtains a verifier capability. Only the independent closer can
recover, resolve or attest to the actual exits after handoff.
"""

from __future__ import annotations

import os
from pathlib import Path

from scripts import quiet_interlock as q
from scripts import t17_control as control, t17_intake as intake, t17_owner as owner
from scripts import t17_terminal as terminal
from scripts.t17_terminal import require


class _Readers:
    """Bind only inert methods until reserve_once has published the admit spend."""

    def __init__(self, install):
        self.install = install

    def approved(self):
        self.control = control.Control(self.install)
        approved = self.control.approved()
        _, self.state, self.current, _, _, self.prefix = approved
        return approved

    def remote(self):
        try:
            return self.control.remote()
        finally:
            del self.control

    def local(self):
        return self.install.local()

    def seal(self, raw):
        self.admission = raw
        return self.install.seal(raw)

    def originals(self, doc, digest):
        return dict(admission=self.admission, state=self.state, current=self.current,
                    enrollment=intake._enrollment(doc, digest, self.prefix))


def _setup(release, held, doc, retained, install):
    """Verify both custody views and seal preflight under the same service lock."""
    authority = owner._authority(release, held)
    original = owner._retained_input(retained)
    root = Path(doc["paths"]["custody"])
    with q.open_tx(root, expected_release=release.digest, expected_commitment=doc["opening_sha256"],
                   expected_uid=doc["uid"]) as tx:
        state = tx.state
        owner._enrollment(state, doc, release, held)
        require(state.stage == "reserve" and held.owner_pid == os.getpid())
        bound = owner._bound_call(tx, release, held, authority, held.owner_pid)
        scope = owner._original_scope(tx, release, held, doc, retained, original)
        copies = []

        def unchanged():
            # The journal watches values. Also keep each mutable binding pinned
            # so an equal replacement cannot join the two records later.
            for record, enrollment in copies:
                require(record["enrollment"] is enrollment)
                intake._exact(record, retained)

        def call(action, *args):
            unchanged()
            value = bound(action, *args)
            unchanged()
            return value

        def read(name):
            reader, = owner._roles(call, install, name)
            record = call(reader, held)
            intake._exact(record, retained)
            replay = owner._original_scope(tx, release, held, doc, record, original)
            intake._exact(replay, scope)
            require(all(record is not other and record["enrollment"] is not enrollment
                        for other, enrollment in copies))
            copies.append((record, record["enrollment"]))

        read("owner_copy")
        read("verifier_copy")
        setup, = owner._roles(call, install, "setup")
        raw = call(setup, held)
        require(type(raw) is bytes and raw)
        digest = terminal._sha(raw)
        tx.gate()
    unchanged()
    intake._exact(owner._authority(release, held), authority)
    require(owner._retained_input(retained) == original)
    return digest


def run_once(release, install) -> str:
    """Consume only this call's admission. Neither outcome permits a retry."""
    try:
        doc, grant = intake._static_grant(release)
        readers = _Readers(install)
        held = intake.reserve_once(release, readers)
        if held is None:
            return "HOLD"
        intake._exact(intake._release_values(release), grant)
        retained = readers.originals(doc, release.digest)
        preflight = _setup(release, held, doc, retained, install)
        return owner.dispatch_once(release, held, preflight, install, retained=retained)
    except BaseException:
        return "HOLD"
