"""Offline T17 S0 storage evidence. No host, launch or clearance authority.

A trusted local adapter authenticates the transaction, target, original
observations, private comparator and recovery proofs before projection.
The evidence here can establish consistency only at observed boundaries.
"""

from __future__ import annotations

from pathlib import PurePosixPath
import re

from scripts import t17_identity as identity, t17_terminal as terminal
from scripts.t17_terminal import absolute, digest, exact, integer, keys, require


# Item 810 public specification and complete tools manifest.
SPEC = "c2a2797712fdd65613600c5e91e18fb10f99009e992b02f5f036c2c9f97b01d6"
TOOLS = "e22f4a3392aa9335cea4fafa97a129cf94501ac2b17c0ed9c69da47d4eb9442d"
FILES = (terminal.RECEIPT, terminal.VOLUMES)
DISK = ("physical", "container", "volume", "driver")
INVENTORY = (*DISK, "mount", "io")
PSEUDO = {"devfs", "autofs", "nullfs", "fdesc"}


def _positive(value):
    require(integer(value) > 0)
    return value


def _text(value):
    require(type(value) is str and value.isprintable() and value.strip() == value and value)


def _uuid(value):
    return identity.canonical_uuid(value)


def _bound(ctx, actual):
    # Preserve original case. The private comparator has a stricter boot spelling.
    require(_uuid(actual["boot"]) == _uuid(ctx["bound"]["boot"]))
    exact(actual, dict(ctx["bound"], boot=actual["boot"]))


def _context(ctx):
    terminal._valid_tree(ctx)
    keys(ctx, ("bound", "pin", "storage_sha256", "tools_sha256", "reserved_ns",
               "volume_uuid", "device_path", *DISK, "store_uuid", "controller", "mount", "options"))
    require(ctx["pin"] == terminal.PIN and ctx["storage_sha256"] == SPEC and ctx["tools_sha256"] == TOOLS)
    bound = ctx["bound"]
    keys(bound, (*terminal.BINDINGS, "control_id"))
    require(bound["attempt"] == terminal.ATTEMPT)
    identity.binding_digests(bound["release_sha256"], bound["reservation_sha256"])
    _positive(ctx["reserved_ns"])
    identities = (bound["boot"], bound["control_id"], ctx["volume_uuid"], ctx["store_uuid"])
    require(len({_uuid(identity) for identity in identities}) == len(identities))
    require(_positive(ctx["driver"]) != _positive(ctx["controller"]))
    for name in ("physical", "container"):
        require(re.fullmatch(r"disk[0-9]+", ctx[name]))
    require(int(ctx["physical"][4:]) != int(ctx["container"][4:]))
    require(re.fullmatch(ctx["container"] + r"s[0-9]+", ctx["volume"]))
    _text(ctx["device_path"])
    plane, _, device_path = ctx["device_path"].partition(":")
    require(plane == "IODeviceTree")
    absolute(device_path)
    absolute(ctx["mount"])
    options = ctx["options"]
    require(type(options) is list and options and len(set(options)) == len(options))
    for option in options:
        _text(option)


def _chain(ctx, chain):
    exact(chain, dict(controller=ctx["controller"], stores=[ctx["store_uuid"]],
                      volumes=[ctx["volume"]], external_disks=[ctx["physical"]], errors=[]))


def _inventory(ctx, sample, mounted):
    for name in DISK:
        exact(sample[name], ctx[name])
    if mounted:
        exact(sample["mount"], ctx["mount"])
    else:
        require(sample["mount"] in (None, ""))
    counters = sample["io"]
    require(type(counters) is list and len(counters) == 4)
    for value in counters:
        integer(value)


def _mounted(ctx, observed, *, original):
    fields = ("bound", "tick", "inventory", "chain", "volume_uuid", "path",
              "options", "indexing", "other_external")
    if original:
        fields += ("open_files", "scan_errors")
        exact(observed["open_files"], [])
        exact(observed["scan_errors"], [])
    keys(observed, fields)
    _bound(ctx, observed["bound"])
    require(_positive(observed["tick"]) > ctx["reserved_ns"])
    keys(observed["inventory"], INVENTORY)
    _inventory(ctx, observed["inventory"], True)
    _chain(ctx, observed["chain"])
    exact(observed["volume_uuid"], ctx["volume_uuid"])
    exact(observed["path"], ctx["device_path"])
    exact(observed["options"], ctx["options"])
    exact(observed["indexing"], False)
    exact(observed["other_external"], [])


def _operation(ctx, op, kind, after):
    start, end = _positive(op["started_ns"]), _positive(op["ended_ns"])
    require(after < start <= end)
    exact(op, dict(kind=kind, volume_uuid=ctx["volume_uuid"], started_ns=start, ended_ns=end, rc=0))
    return end


def _mounts(ctx, mounts):
    """Check the same four-column projection at endpoints and in the frozen feed."""
    require(type(mounts) is list)
    seen = set()
    excluded = {int(ctx[name][4:]) for name in ("physical", "container")}
    target = identity.fold_path(ctx["mount"])
    for row in mounts:
        keys(row, ("device", "mount_point", "fs_type", "class"))
        device, point, fs = (row[k] for k in ("device", "mount_point", "fs_type"))
        _text(device)
        _text(fs)
        if point != "/":
            absolute(point)
        folded = identity.fold_path(point)
        require(folded not in seen and not folded.is_relative_to(target))
        seen.add(folded)
        require(fs == fs.lower() and fs not in {"smbfs", "afpfs", "webdav", "cifs", "disk image"})
        require(not fs.startswith("nfs") and "fuse" not in fs)
        if fs in PSEUDO:
            require(row["class"] == "pseudo" and point != "/")
            require(not device.startswith(("/dev/disk", "/dev/rdisk", "//")) and ":/" not in device)
            require((device == "devfs") == (fs == "devfs"))
        else:
            disk = re.fullmatch(r"/dev/disk([0-9]+)(?:s[0-9]+)*", device)
            require(row["class"] == "internal" and disk and int(disk[1]) not in excluded)
    require(PurePosixPath("/") in seen)


def _snapshot(ctx, record, point, unmounted=None):
    _bound(ctx, record["bound"])
    _chain(ctx, record["chain"])
    start = _positive(record["started_ns"])
    sample = record["sample"]
    fields = (*INVENTORY, "volume_uuid", "path", "boot", "external", "power_index", "tick", "binding")
    if unmounted is not None:
        fields += ("settled_s",)
        # A slow inventory must never count toward the wait.
        elapsed = (start - unmounted) // 1_000_000_000
        require(elapsed >= 60)
        exact(sample["settled_s"], elapsed)
    keys(sample, fields)
    _inventory(ctx, sample, False)
    exact(sample["binding"], [SPEC, "T17", terminal.CAMPAIGN, terminal.ATTEMPT, point])
    exact(sample["volume_uuid"], ctx["volume_uuid"])
    exact(sample["path"], ctx["device_path"])
    exact(sample["boot"], ctx["bound"]["boot"].upper())
    exact(sample["external"], 0)
    integer(sample["power_index"])
    require(start <= _positive(sample["tick"]))
    census = record["census"]
    exact(census, dict(mounts=census["mounts"], errors=[], external=[]))
    _mounts(ctx, census["mounts"])


def _available(ctx, original):
    _context(ctx)
    terminal._valid_tree(original)
    _mounted(ctx, original, original=True)


def _prepared(ctx, original, pre):
    _available(ctx, original)
    terminal._valid_tree(pre)
    keys(pre, ("bound", "chain", "started_ns", "sample", "census", "unmount",
               "preflight_begin_ns", "census_begin_ns"))
    end = _operation(ctx, pre["unmount"], "ordinary_unmount", original["tick"])
    _snapshot(ctx, pre, "pre_soak", end)
    begin = _positive(pre["preflight_begin_ns"])
    census = _positive(pre["census_begin_ns"])
    require(pre["sample"]["tick"] < census and ctx["reserved_ns"] <= begin <= census)
    # Leave the minimum three whole samples in the original one-hour budget.
    require(census - begin <= (3600 - 3 * 60) * 1_000_000_000)


def _stop(ctx, close, *, recovery):
    _bound(ctx, close["bound"])
    kind = close["kind"]
    require(kind == "terminal" or (recovery and kind == "undispatched"))
    stop = _positive(close["stopped_ns"])
    require(stop > ctx["reserved_ns"])
    exact(close, dict(bound=close["bound"], kind=kind, stopped_ns=stop,
                      witness_sha256=digest(close["witness_sha256"]),
                      active_groups=[], pending_jobs=[], fences=[]))
    return stop


def _mapping(value, names):
    # These maps include raw bytes, so they cannot pass the JSON tree check.
    require(type(value) is dict and all(type(k) is str for k in value))
    keys(value, names)


def _coverage(ctx, pre, post, feed):
    _mapping(feed, ("bound", "sha256", "records"))
    terminal._valid_tree(feed["bound"])
    _bound(ctx, feed["bound"])
    hashes, data = feed["sha256"], feed["records"]
    _mapping(hashes, FILES)
    _mapping(data, FILES)
    for name in FILES:
        digest(hashes[name])
    exact(post["receipt_sha256"], hashes[terminal.RECEIPT])
    # Both records are already in memory. Reuse the terminal verifier's
    # authenticate-before-parse routine, without any external reader.
    docs = terminal.records({"sha256": hashes}, data.__getitem__, FILES)
    receipt, rows = docs[terminal.RECEIPT], docs[terminal.VOLUMES]
    fixed = dict(schema="joulewise.cadence_span_receipt.v1", runner_kind="n1-edge-v1",
                 mock=False, rc=0, roster=list(terminal.LEGS), brackets=False,
                 kit=dict(campaign_id=terminal.CAMPAIGN, frozen_commit=terminal.PIN, sha256=terminal.KIT),
                 e3_status="not_estimable", legs_finished=12, legs_planned=12, load_redos_used=0,
                 work_reserve_s=370, batch_windows=["02:00-02:35"],
                 span_result=dict(chain_exit_code=0, chain_outcome="COMPLETE", fault=False,
                                  outcome="MEASURED_OK", verdict="12/12 legs run"))
    keys(receipt, (*fixed, "started", "ended", "steps", "legs", "feeds", "meter",
                   "deadline", "soak_reference"))
    exact({k: receipt[k] for k in fixed}, fixed)
    terminal.real(receipt["deadline"])
    require(pre["census_begin_ns"] < receipt["started"]["monotonic_ns"])
    require(receipt["ended"]["monotonic_ns"] < post["close"]["stopped_ns"])
    steps = terminal._steps(receipt, None)
    terminal._legs(receipt, terminal.schedule(), steps, None)
    # The frozen leg result carries only leg_status. Other stages include
    # their own rc in addition to the enclosing step's rc.
    for name, step in steps.items():
        if not name.endswith(".a1"):
            exact(step["result"]["rc"], 0)
    keys(receipt["feeds"], ("agents", "meter", "volumes"))
    stop = dict(rc=0, proven_stopped=True)
    exact(steps["stop-volumes"]["result"], stop)
    entry = dict(path=terminal.VOLUMES, sha256=hashes[terminal.VOLUMES])
    exact(receipt["feeds"]["volumes"], dict(stop=stop, files=[entry]))
    terminal._volumes(rows, steps)
    for row in rows:
        _mounts(ctx, row["mounts"])


def available(ctx, original) -> bool:
    """Check mounted identity and absence of blockers before an ordinary unmount."""
    try:
        _available(ctx, original)
        return True
    except (Exception, SystemExit):
        return False


def prepared(ctx, original, pre) -> bool:
    """Check unmount, settle and the sealed pre-soak observation."""
    try:
        _prepared(ctx, original, pre)
        return True
    except (Exception, SystemExit):
        return False


def assessed(ctx, original, pre, post, feed) -> dict | None:
    """Return endpoint agreement only. The adapter retains deltas even on refusal."""
    try:
        _prepared(ctx, original, pre)
        terminal._valid_tree(post)
        keys(post, ("bound", "chain", "started_ns", "sample", "census", "close",
                    "comparison", "receipt_sha256", "attachment_events", "mount_events"))
        stop = _stop(ctx, post["close"], recovery=False)
        _snapshot(ctx, post, "post_close")
        require(stop < post["started_ns"])
        exact(post["attachment_events"], [])
        exact(post["mount_events"], [])
        _coverage(ctx, pre, post, feed)
        first, last = pre["sample"], post["sample"]
        # Ordered bytes read, bytes written, reads and writes. A reset also refuses.
        delta = [b - a for a, b in zip(first["io"], last["io"], strict=True)]
        require(delta == [0, 0, 0, 0])
        result = dict(state="ENDPOINTS_ONLY", counter_delta=delta,
                      power_index_changed=first["power_index"] != last["power_index"])
        exact(post["comparison"], result)
        return result
    except (Exception, SystemExit):
        return None


def restored(ctx, recovery) -> bool:
    """Verify storage recovery after safe stop, including a quarantined attempt."""
    try:
        _context(ctx)
        terminal._valid_tree(recovery)
        keys(recovery, ("close", "post_record", "remount", "observed"))
        stop = _stop(ctx, recovery["close"], recovery=True)
        record = recovery["post_record"]
        keys(record, ("record_sha256", "status", "ended_ns"))
        digest(record["record_sha256"])
        require(record["status"] in ("captured", "failed") and stop < _positive(record["ended_ns"]))
        end = _operation(ctx, recovery["remount"], "mount_by_uuid", record["ended_ns"])
        _mounted(ctx, recovery["observed"], original=False)
        require(end < recovery["observed"]["tick"])
        return True
    except (Exception, SystemExit):
        return False
