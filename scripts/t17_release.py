"""Strict replay of an independently authenticated T17-S0-a1 grant.

No Git, network, host or approval discovery. The trusted admission adapter
authenticates the inputs, verifies the deployment and rechecks all vetoes.
An in-memory Release is a validated description, never a bearer capability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re
from uuid import UUID

from scripts import gen_current, run_state_add, run_state_items as items
from scripts import t17_launch as launch, t17_terminal as terminal
from scripts.t17_terminal import absolute, digest, exact, integer, keys, require


PROTOCOL = {
    "design": "6e62ed4f97ff8d33f41e3f34412653a4c8e1a4a30fd0280f440fe2bfb0119aea",
    "storage": "930cc229c6f507ab86c47c10751b3c6aedc319e7baced030b9ae29837074ab0b",
    "build": "41e4307b9638b53d77639241696ac99392bf9f64e05ad3468272f9ffabb53fa9",
    "storage_spec": "c2a2797712fdd65613600c5e91e18fb10f99009e992b02f5f036c2c9f97b01d6",
    "storage_inventory": "e22f4a3392aa9335cea4fafa97a129cf94501ac2b17c0ed9c69da47d4eb9442d",
    "inventory": "837ca2ebbe406e360f358112ce9690c02e604b3258ab8ecbd5303ad617e68d32",
    "packet": "1c38a00dae8efe8a677781d600bcfb9c4baa22b705364553d289a30e043d8bce",
    "queue": launch.QUEUE, "kit": terminal.KIT, "schedule": terminal.SCHEDULE,
    "policy": terminal.POLICY,
    "inputs": "07cef06416723b262499a87e904482f670ce272695ca9e52621da851bef12775",
}
REVIEWED = ("deployment", "execution_review", "cold_review", "controller",
            "verifier", "recovery", "operator", "host_effects", "census", "storage",
            "internal_paths", "models", "environment", "stop_sources", "archive", "budget")
FIXED = dict(schema="joulewise.local.t17.s0.v1", attempt=terminal.ATTEMPT, counted=False,
             retries=0, legs=list(terminal.LEGS), pin=terminal.PIN, protocol=PROTOCOL,
             model="Mac15,9", os="26.7.4", build="25G429", part1_build="25G83",
             sampler_sha256=launch.SAMPLER, interpreter="3.13.1",
             storage_condition="JW-EXT connected and unmounted",
             stream_caps_s={"leg": 530, "soak": 1950})
CLOCKS = ("issued", "earliest_setup", "setup_s", "last_arm", "expires_at", "recovery_s", "reserved_end")
APPROVAL = ("main", "controller", "release_item", "state_sha256", "current_sha256",
            "release_sha256", "opening_sha256", "reviewed")
PATHS = ("output", "packet", "repo", "python", "custody")


@dataclass(frozen=True, slots=True)
class Release:
    main: str
    digest: str
    document: bytes = field(repr=False)
    reserved_end_ns: int


def _authority(a, state, current, raw):
    terminal._valid_tree(a)
    keys(a, APPROVAL)
    for name in ("controller", "main"):
        require(type(a[name]) is str and re.fullmatch("[0-9a-f]{40}", a[name]) and int(a[name], 16))
    require(a["controller"] != a["main"] and integer(a["release_item"]) > 813)
    for name, data in (("state_sha256", state), ("current_sha256", current), ("release_sha256", raw)):
        require(type(data) is bytes and terminal._sha(data) == a[name])
    _evidence(a, a["release_sha256"], a["state_sha256"], a["current_sha256"])


def _evidence(record, *reserved):
    """Reject duplicate or placeholder identities even on direct grant replay."""
    keys(record["reviewed"], REVIEWED)
    seen = {*PROTOCOL.values(), *reserved, launch.SAMPLER, terminal._sha(b""), terminal._sha(bytes(32))}
    for value in (*record["reviewed"].values(), record["opening_sha256"]):
        require(len(set(digest(value))) > 1 and value not in seen)
        seen.add(value)


def _paths(paths):
    keys(paths, PATHS)
    output, packet, repo, python, custody = checked = tuple(absolute(paths[k]) for k in PATHS)
    require(output.name == terminal.ATTEMPT and output.parent.name == terminal.ROOT_NAME)
    require(packet.name == "pilots-1217-v2" and repo.name == "t17-edge-f5cc50b7")
    require(python.parts[-3:] == (".venv", "bin", "python") and custody.name == "magistrate")
    for i, path in enumerate(checked):
        for other in checked[:i]:
            require(not path.is_relative_to(other) and not other.is_relative_to(path))


def _timing(doc, now):
    for name in CLOCKS:
        require(0 < integer(doc[name]) < 2**63 // launch.NS)
    lo, hi = launch._pair(doc["allowed_t0"])
    arm = doc["last_arm"]
    require(doc["issued"] <= doc["earliest_setup"] <= integer(now))
    require(doc["setup_s"] >= 600 + 3 * 60 and now + doc["setup_s"] <= hi)
    require(terminal.FIRST <= lo <= hi <= arm)
    require(arm + 180 <= doc["expires_at"] <= terminal.EXPIRES)
    require(arm - lo <= 600)
    # The entire interval is shorter than either gap between planner bands.
    require(terminal._legal_plan(lo) and terminal._legal_plan(arm + 600))
    require(doc["reserved_end"] >= arm + 600 + 10970 + doc["recovery_s"])


def _grant(a, raw, now):
    doc = terminal._object(raw.decode("utf-8"))
    require(terminal._canonical(doc) == a["release_sha256"])
    keys(doc, (*FIXED, *CLOCKS, "allowed_t0", "paths", "reviewed", "control_commit",
               "boot", "uid", "release_item", "opening_sha256"))
    exact({k: doc[k] for k in FIXED}, FIXED)
    for name in ("reviewed", "release_item", "opening_sha256"):
        exact(doc[name], a[name])
    _evidence(doc, a["release_sha256"])
    require(doc["control_commit"] == a["controller"])
    boot = UUID(doc["boot"])
    require(boot.int and str(boot) == doc["boot"].lower() and 0 < integer(doc["uid"]) < 2**32)
    _paths(doc["paths"])
    _timing(doc, now)
    return doc


def _replay(text, current, doc, sha, now):
    parsed = items.parse(text)
    require(not items.validate(parsed))
    number = doc["release_item"]
    first, second = parsed.items[:2]
    require(first.number == number and first.line == parsed.top_line + 2)
    states = items.derive(parsed, now)
    require(states[number] == states[810] == "ISSUED" and states[813] == "CLOSED")
    for item in parsed.items:
        require(item.header["issued_epoch_s"] <= doc["issued"])
        if item.number in (810, 813):
            require(item.header["owner"] == "research_lead")
        if 813 < item.number < number:
            require(states[item.number] not in items.OPEN)
    require("ARMED" not in states.values())
    header = dict(schema=items.SCHEMA, number=number, owner="research_lead", status="ISSUED",
                  issued_epoch_s=doc["issued"], expires_epoch_s=doc["expires_at"], sets=[], supersedes=[])
    deadline = datetime.fromtimestamp(doc["expires_at"], terminal.PST).isoformat()
    pointer = ("owner: research_lead\nwait: ruling_recorded\ndeadline: " + deadline +
               "\non_early_or_refused: Hold and preserve the attempt. No automatic retry."
               "\nnext_observable: Local T17-S0-a1 refusal or independently verified close.")
    expected = run_state_add.render_item(number, "Research lead • T17-S0-a1 uncounted only", header,
                                         f"T17-S0-a1 release SHA-256 {sha}", pointer)
    lines = text.split("\n")
    require(lines[parsed.top_line] == "" and lines[first.line - 1:second.line - 1] == expected.split("\n") + [""])
    require(gen_current.render(text) == current)
    pointer_doc = terminal._object(current.decode("utf-8"))
    gen_current.validate(pointer_doc)
    require(pointer_doc["source_item"] == str(number) and pointer_doc["armed"] is None)


def verify(authority, state, current, document, now) -> Release | None:
    """Cross-check immutable bytes once, before any physical action."""
    try:
        _authority(authority, state, current, document)
        doc = _grant(authority, document, now)
        sha = authority["release_sha256"]
        _replay(state.decode("utf-8"), current, doc, sha, now)
        return Release(authority["main"], sha, document, doc["reserved_end"] * launch.NS)
    except Exception:
        return None
