"""Pure T17 S0 boundary checks. A match authenticates nothing and cannot arm.

The trusted local adapter owns source coverage, acquisition, authorization,
independent identity profiles, live controls and all cross-boundary checks.
See docs/design/physical-followups-t17-census.md.
"""

from __future__ import annotations

import hashlib
import re
from typing import NamedTuple

from scripts import t17_identity as identity


_ZERO = "0" * 64
_EMPTY = hashlib.sha256(b"").hexdigest()
_ROUTES = "watchdog console remote login services"
_ROLES = {"init", "transport", "base", "owner", "closer", "tool"}
_ACTORS = {"admission": "owner", "dispatch": "owner", "close": "closer"}
# This is an additional refusal for obvious runtimes. Classifying wrappers,
# aliases and renamed executables still requires the reviewed code inventory.
_RUNTIME = re.compile(
    r"(?:pythonw?|pypy|node(?:js)?|bunx?|deno|sh|bash|dash|ash|zsh|fish|t?csh|m?ksh|pwsh"
    r"|env|osascript|perl|ruby|java|php|lua|tclsh|swift|jsc|npm|npx|ts-node|tsx"
    r"|uvx?|pipx|electron|busybox|expect|wish|awk)"
    r"(?:[-_.@]?v?[0-9]+(?:[._-][0-9]+)*(?:dt?|td?)?(?:-intel64|-c)?)?"
)


def _require(ok: bool) -> None:
    if not ok:
        raise ValueError


def _record(obj, keys: str) -> None:
    _require(type(obj) is dict and all(type(key) is str for key in obj)
             and obj.keys() == set(keys.split()))


def _list(obj) -> list:
    _require(type(obj) is list)
    return obj


def _text(value) -> str:
    _require(type(value) is str and value.isprintable() and bool(value.strip()))
    return value


def _digest(value, forbidden=()) -> str:
    _require(re.fullmatch(r"[0-9a-f]{64}", _text(value)) is not None)
    _require(value != _ZERO and value != _EMPTY and value not in forbidden)
    return value


def _path(value) -> str:
    _require(_text(value).startswith("/")
             and all(part not in ("", ".", "..") for part in value.split("/")[1:]))
    return value


def _number(value, minimum=1) -> int:
    _require(type(value) is int and value >= minimum)
    return value


def _pair(values) -> tuple[int, int]:
    first, second = _list(values)
    return _number(first), _number(second)


def _scope(ctx, observed, stages) -> tuple[str, int, frozenset[str]]:
    for scope in (ctx["scope"], observed["scope"]):
        _record(scope, "attempt stage boot uid session release_sha256 reservation_sha256")
        _require(_text(scope["attempt"]) == "T17-S0-a1")
        _require(_text(scope["stage"]) in stages)
        identity.canonical_uuid(_text(scope["boot"]), lower_only=True)
        _number(scope["uid"])
        _number(scope["session"])
        identity.binding_digests(
            scope["release_sha256"],
            scope["reservation_sha256"],
            require_reservation=scope["stage"] != "admission",
        )
        _require(scope["release_sha256"] != _EMPTY and scope["reservation_sha256"] != _EMPTY)
    _require(ctx["scope"] == observed["scope"])
    lower, upper = _pair(ctx["bounds_ns"])
    first, last = _pair(observed["span_ns"])
    _require(lower <= first <= last <= upper)
    grants = frozenset(
        value for value in (ctx["scope"]["release_sha256"], ctx["scope"]["reservation_sha256"])
        if value is not None
    )
    return ctx["scope"]["stage"], ctx["scope"]["uid"], grants


def _apps(entries, grants) -> dict[str, dict]:
    apps = {}
    names, paths, pids, quits = set(), set(), set(), set()
    for app in _list(entries):
        _record(app, "bundle path code_sha256 prior quit_sha256 plan")
        bundle, path = _text(app["bundle"]), _path(app["path"])
        bundle_key, path_key = identity.fold_text(bundle), identity.fold_text(path)
        _require(bundle_key not in names and path_key not in paths)
        names.add(bundle_key)
        paths.add(path_key)
        _digest(app["code_sha256"], grants)
        _require(_text(app["plan"]) in ("reopen", "leave_closed"))
        if app["prior"] is None:
            _require(app["quit_sha256"] is None and app["plan"] == "leave_closed")
        else:
            pid, _ = _pair(app["prior"])
            receipt = _digest(app["quit_sha256"], grants)
            _require(pid > 1 and pid not in pids and receipt not in quits)
            pids.add(pid)
            quits.add(receipt)
        apps[bundle] = app
    return apps


def _quits(entries, apps, table) -> None:
    pending = {key: app for key, app in apps.items() if app["prior"] is not None}
    for entry in _list(entries):
        _record(entry, "bundle prior quit_sha256 result")
        app = pending.pop(_text(entry["bundle"]))
        prior = _pair(entry["prior"])
        _require(prior == tuple(app["prior"]) and _text(entry["result"]) == "ordinary_exit")
        _require(_digest(entry["quit_sha256"]) == app["quit_sha256"])
        if prior[0] in table:
            _require(table[prior[0]][1] > prior[1])
    _require(not pending)


class _Deny(NamedTuple):
    codes: set[str]
    bundles: set[str]
    names: set[str]


def _denied(policy, apps, grants) -> _Deny:
    _record(policy, "codes bundles names")
    groups = []
    for key in ("codes", "bundles", "names"):
        values = _list(policy[key])
        group = {_digest(v, grants) if key == "codes" else identity.fold_text(_text(v)) for v in values}
        _require(len(group) == len(values))
        groups.append(group)
    deny = _Deny(*groups)
    # The comparison surface is a basename. A full path here would never hit.
    _require(all("/" not in name and name not in (".", "..") for name in deny.names))
    deny.codes.update(a["code_sha256"] for a in apps.values())
    deny.bundles.update(identity.fold_text(bundle) for bundle in apps)
    return deny


def _check_name(path: str, deny: _Deny) -> str:
    *parents, name = identity.fold_text(path).split("/")
    _require(name not in deny.names)
    for part in parents:
        if part.endswith((".app", ".appex", ".xpc")):
            _require(part.rsplit(".", 1)[0] not in deny.names)
    return name


def _image(image, deny: _Deny, grants) -> tuple:
    _record(image, "executable code_sha256 bundles program")
    executable = _path(image["executable"])
    name = _check_name(executable, deny)
    code = _digest(image["code_sha256"], grants)
    _require(code not in deny.codes)
    bundles = tuple(_text(b) for b in _list(image["bundles"]))
    ids = {identity.fold_text(b) for b in bundles}
    _require(len(ids) == len(bundles) and ids.isdisjoint(deny.bundles))
    enclosing = sum(p.casefold().endswith((".app", ".appex", ".xpc"))
                    for p in executable.split("/")[:-1])
    _require(len(bundles) >= enclosing)

    program = image["program"]
    if program is None:
        _require(_RUNTIME.fullmatch(name) is None)
        invocation = None
    else:
        _record(program, "source entry code_sha256 argv_sha256")
        _require(_text(program["source"]) == "file")
        entry = _path(program["entry"])
        _check_name(entry, deny)
        payload = _digest(program["code_sha256"], grants)
        _require(payload not in deny.codes)
        invocation = entry, payload, _digest(program["argv_sha256"], grants)
    return executable, code, bundles, invocation


def _profiles(entries, deny: _Deny, uid: int, grants) -> dict[tuple, str]:
    profiles = {}
    for entry in _list(entries):
        _record(entry, "role uid image")
        role = _text(entry["role"])
        _require(role in _ROLES)
        user = _number(entry["uid"], 0)
        identity = _image(entry["image"], deny, grants)
        if role in ("owner", "closer", "tool"):
            _require(user == uid)
        else:
            _require(entry["image"]["program"] is None)
        if role == "init":
            _require(user == 0)
        key = user, identity
        _require(key not in profiles)
        profiles[key] = role
    return profiles


def _row(value) -> tuple[int, int, int, int]:
    pid, born, parent, user = _list(value)
    return _number(pid), _number(born), _number(parent, 0), _number(user, 0)


def _table(entries) -> dict[int, tuple]:
    table = {}
    for item in _list(entries):
        row = _row(item)
        pid, _, parent, _ = row
        _require(pid not in table and (pid == 1) == (parent == 0))
        table[pid] = row
    _require(1 in table and table[1][3] == 0)
    return table


def _processes(ctx, observed, table, apps, stage, uid, grants) -> None:
    deny = _denied(ctx["deny"], apps, grants)
    profiles = _profiles(ctx["profiles"], deny, uid, grants)
    roles, children = {}, {}
    actors = []
    for detail in _list(observed["details"]):
        _record(detail, "row parent_birth_us image")
        row = _row(detail["row"])
        pid, born, parent, user = row
        _require(pid not in roles and table[pid] == row)
        parent_start = table[parent][1] if parent else 0
        _require(_number(detail["parent_birth_us"], 0) == parent_start <= born)
        role = profiles[user, _image(detail["image"], deny, grants)]
        _require((role == "init") == (pid == 1))
        if role in ("owner", "closer"):
            _require(role == _ACTORS[stage])
            actors.append(pid)
        roles[pid] = role
        children.setdefault(parent, []).append(pid)
    _require(roles.keys() == table.keys() and "transport" in roles.values())
    actor, = actors

    # One parent per row and no edge back to PID 1. Every cycle would
    # therefore lie outside this traversal. No recursion on a long chain.
    pending = [(1, False)]
    count = 0
    while pending:
        pid, owned = pending.pop()
        count += 1
        _require(roles[pid] != "tool" or owned)
        pending.extend((child, owned or pid == actor) for child in children.get(pid, ()))
    _require(count == len(table))

    chain = []
    pid = actor
    while pid:
        chain.append(table[pid][:2])
        pid = table[pid][2]
    _require(chain == [_pair(link) for link in _list(ctx["chain"])])


def clean(ctx, observed) -> bool:
    """Compare one admission, dispatch or terminal census to trusted inputs."""
    try:
        _record(ctx, "scope bounds_ns chain profiles deny routes apps")
        _record(observed, "scope span_ns table details sessions remote jobs routes quits")
        stage, uid, grants = _scope(ctx, observed, _ACTORS)
        session, = _list(observed["sessions"])
        user, identity, kind = _list(session)
        _require(_number(user) == uid and _number(identity) == ctx["scope"]["session"]
                 and _text(kind) == "console")
        _require(not _list(observed["jobs"]) and not _list(observed["remote"]))
        for routes in (ctx["routes"], observed["routes"]):
            _record(routes, _ROUTES)
            for value in routes.values():
                _digest(value, grants)
        _require(ctx["routes"] == observed["routes"])
        apps = _apps(ctx["apps"], grants)
        table = _table(observed["table"])
        _quits(observed["quits"], apps, table)
        _processes(ctx, observed, table, apps, stage, uid, grants)
        return True
    except (KeyError, TypeError, ValueError):
        return False


def restored(ctx, observed) -> bool:
    """Reconcile confirmed application state following independent resolution."""
    try:
        _record(ctx, "scope bounds_ns apps resolved_ns resolution_sha256")
        _record(observed, "scope span_ns resolution_sha256 events")
        _, _, grants = _scope(ctx, observed, ("restore",))
        _require(_number(ctx["resolved_ns"]) <= observed["span_ns"][0])
        _require(_digest(ctx["resolution_sha256"], grants) == _digest(observed["resolution_sha256"], grants))
        pending = _apps(ctx["apps"], grants)
        prior = {a["prior"][0]: a["prior"][1] for a in pending.values() if a["prior"] is not None}
        pids = set()
        records = {app["quit_sha256"] for app in pending.values() if app["prior"] is not None}
        _require(ctx["resolution_sha256"] not in records)
        records.add(ctx["resolution_sha256"])
        for event in _list(observed["events"]):
            _record(event, "bundle path code_sha256 plan current record_sha256")
            app = pending.pop(_text(event["bundle"]))
            _require(_path(event["path"]) == app["path"])
            _require(_digest(event["code_sha256"], grants) == app["code_sha256"])
            _require(_text(event["plan"]) == app["plan"])
            receipt = _digest(event["record_sha256"], grants)
            _require(receipt not in records)
            records.add(receipt)
            if app["plan"] == "reopen":
                pid, born = _pair(event["current"])
                _require(pid > 1 and pid not in pids and born > prior.get(pid, 0)
                         and born > app["prior"][1])
                pids.add(pid)
            else:
                _require(event["current"] is None)
        return not pending
    except (KeyError, TypeError, ValueError):
        return False
