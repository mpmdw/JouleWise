#!/usr/bin/env python3
"""Insert typed RUN_STATE items, allocating numbers on the latest remote head."""

from __future__ import annotations

import argparse
import base64
from collections.abc import Mapping
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit, urlunsplit
import uuid

if __package__:
    from . import gen_current, run_state_items as items
else:
    import gen_current
    import run_state_items as items


RUN_STATE = Path("RUN_STATE.md")
CURRENT = Path("docs/process/CURRENT.json")
TOP_MARKER = items.TOP_MARKER_PREFIX + " newest first. Add with scripts/run_state_add.py; never edit by hand. -->"
LEGACY_MARKER = "<!-- RUN_STATE LEGACY ITEMS below: prose, not typed; cutover {} -->"
RESERVED = {RUN_STATE.as_posix().casefold(), CURRENT.as_posix().casefold()}
REGULAR_MODES = {"100644", "100755"}
# Key and value patterns for `git config --get-regexp`. A leading "!" finds the other values, so
# Git reports a helper or file that may be relative without disclosing it.
RELATIVE_SETTINGS = (
    (r"^credential\.(.*\.)?helper$", "!^(osxkeychain|!/[A-Za-z0-9._/-]+/gh auth git-credential)?$"),
    (r"^http\.(.*\.)?((proxy)?ssl(cert|key|cainfo)|sslcapath|cookiefile|pinnedpubkey)$", "!^/"),
)
# A setting for this repository may name a tracked file. Only these cannot, so any other keeps
# the full checkout.
REPOSITORY_SETTINGS = re.compile(
    r"core\.(?:repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode"
    r"|symlinks|autocrlf|eol|safecrlf)|extensions\.(?:objectformat|partialclone|refstorage)"
    r"|branch\..*\.(?:remote|pushremote|merge|rebase|t3-merge-base|t3-merge-base-ref|gh-merge-base)"
    r"|(?:user|author|committer)\.(?:name|email)"
    r"|remote\..*\.(?:url|pushurl|fetch|tagopt|promisor|partialclonefilter)"
    r"|(?:gc|maintenance)\.auto(?:detach)?|init\.defaultbranch",
    re.IGNORECASE | re.DOTALL)
MACHINE_SCOPES = {"system", "global", "unknown"}  # Apple's bundled Git reports its own file as unknown.
# Only these additional machine settings may pass. Git checks helper and HTTP file values above.
MACHINE_SETTINGS = re.compile(
    r"credential\.(?:.*\.)?(?:helper|username)|pull\.rebase|color\.ui"
    r"|http\.(?:.*\.)?(?:(?:proxy)?ssl(?:cert|key|cainfo)|sslcapath|cookiefile|pinnedpubkey)",
    re.IGNORECASE | re.DOTALL)
GIT_ENVIRONMENT = re.compile(
    r"GIT_(?:(?:AUTHOR|COMMITTER)_(?:NAME|EMAIL|DATE)|(?:SEQUENCE_)?EDITOR|PAGER|TERMINAL_PROMPT"
    r"|CONFIG_(?:COUNT|(?:KEY|VALUE)_[0-9]+|PARAMETERS|GLOBAL|SYSTEM|NOSYSTEM))")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SCP_REMOTE = re.compile(r"((?:[^@/:]+@)?(?:\[[^]]+\]|[^@/:]+)):(?!:)(.+)")


class GitFailure(RuntimeError):
    """A git or network failure, with the request eligible for spooling."""

    code = 3


class RetriesExhausted(GitFailure):
    code = 4


class InvalidBaseState(ValueError):
    """The state being extended must be repaired before this request can land."""


def render_item(number: int, heading: str, header: dict, body: str, pointer: str | None) -> str:
    heading = heading.replace("{{self}}", str(number))
    body = body.replace("{{self}}", str(number)).rstrip("\n")
    parts = [f"{number}. **{heading}**"]
    if pointer is not None:
        pointer = pointer.rstrip("\n")
        parts.append(f"```pointer\n{pointer}\n```")
    parts.append(f"```item\n{items.canonical(header)}\n```")
    if body:
        parts.append(body)
    return "\n\n".join(parts)


def insert(text: str, rendered: str) -> str:
    parsed = _validated(text)
    if parsed.top_line is None:
        raise ValueError("run init first")
    return _insert_at(text, parsed.top_line, rendered)


def _insert_at(text: str, top_line: int, rendered: str) -> str:
    lines = text.split("\n")
    next_line = next(index for index in range(top_line, len(lines)) if lines[index].strip())
    return ("\n".join(lines[:top_line]) + "\n\n" + rendered.rstrip("\n")
            + "\n\n" + "\n".join(lines[next_line:]))


def init_text(text: str) -> tuple[str, int]:
    parsed = _validated(text)
    if parsed.cutover is not None:
        raise ValueError("RUN_STATE is already initialized")
    line, number, _ = max(items.heading_lines(text), key=lambda row: (row[1], row[2]), default=(0, 0, ""))
    cutover = number + 1
    markers = f"{TOP_MARKER}\n\n{LEGACY_MARKER.format(cutover)}\n\n"
    if line:
        lines = text.split("\n")
        lines.insert(line - 1, markers.rstrip("\n") + "\n")
        updated = "\n".join(lines)
    else:
        updated = text + ("\n" if text and not text.endswith("\n") else "") + markers
    _validated(updated)
    return updated, cutover


def _validated(text: str) -> items.Parsed:
    parsed = items.parse(text)
    errors = items.validate(parsed)
    if errors:
        raise ValueError("\n".join(map(str, errors)))
    return parsed


def _line(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f"{name} must be nonempty single-line text")


def _request_header(request: dict) -> dict:
    _line(request["heading"], "heading")
    if request["message"] is not None:
        _line(request["message"], "message")
    for trailer in request["trailers"]:
        _line(trailer, "trailer")
        if not re.fullmatch(r"[A-Za-z0-9-]+:[ \t]*\S.*", trailer):
            raise ValueError("trailer must be TOKEN: VALUE")
    header = {key: request[key] for key in items.HEADER_KEYS - {"schema", "number"}}
    header.update(schema=items.SCHEMA, number=1)
    errors = items.header_errors(header, 1, 1)
    if errors:
        raise ValueError("\n".join(map(str, errors)))
    return header


def _prepare(text: str, request: dict, header: dict) -> tuple[int, str, bytes]:
    parsed = _validated(text)
    if parsed.cutover is None:
        raise InvalidBaseState("run init first")
    body = request["body"]
    for line in body.splitlines():
        if line.strip() in ("```item", "```pointer"):
            raise ValueError("body cannot contain item or pointer fences")
        if (match := items.HEADING.match(line)) and int(match[1]) >= parsed.cutover:
            raise ValueError("body cannot contain a heading at or above the cutover")
    if (line := items.unclosed_code_fence(body)) is not None:
        raise ValueError(f"body line {line}: unclosed code fence")
    number = max((row[1] for row in items.heading_lines(text)), default=0) + 1
    rendered = render_item(number, request["heading"], {**header, "number": number}, body, request["pointer"])
    updated = _insert_at(text, parsed.top_line, rendered)
    new_items = items.parse(updated).items
    if len(new_items) != len(parsed.items) + 1 or new_items[0].number != number:
        raise ValueError("insertion must add exactly one typed item and preserve all previous typed items")
    for before, after in zip(parsed.items, new_items[1:]):
        if (before.number, before.heading, before.header) != (after.number, after.heading, after.header):
            raise ValueError(f"insertion must preserve previous typed item {before.number}")
    return number, updated, gen_current.render(updated)


def _stage_file(path: Path, data: bytes) -> Path:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".run_state_add.", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            os.fchmod(stream.fileno(), mode)
            stream.write(data)
            stream.flush()
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    return temporary


def _write_pair(run_state: Path, current: Path, updated: str, document: bytes) -> None:
    if run_state.resolve() == current.resolve():
        raise ValueError("RUN_STATE and CURRENT must be different files")
    staged = []
    try:
        old = _stage_file(run_state, run_state.read_bytes())
        staged.append(old)
        new = _stage_file(run_state, updated.encode("utf-8"))
        staged.append(new)
        view = _stage_file(current, document)
        staged.append(view)
        os.replace(new, run_state)
        try:
            os.replace(view, current)
        except OSError:
            os.replace(old, run_state)
            raise
    finally:
        for path in staged:
            path.unlink(missing_ok=True)


def add_local(run_state: Path, current: Path, request: dict) -> int:
    header = _request_header(request)
    number, updated, document = _prepare(run_state.read_bytes().decode("utf-8"), request, header)
    _write_pair(run_state, current, updated, document)
    return number


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "LC_ALL": "C"}).stdout


def _sha(output: str) -> str:
    value = output.strip()
    if not SHA.fullmatch(value):
        raise GitFailure(f"git returned an invalid revision: {value!r}")
    return value


def _repo_root(path: Path) -> Path:
    root = Path(_git(path, "rev-parse", "--show-toplevel").rstrip("\n"))
    if not root.is_absolute() or not path.resolve().is_relative_to(root.resolve()):
        raise GitFailure("git returned an unexpected repository root")
    return root.resolve()


def _with_path(filename: str) -> Path:
    relative = Path(filename)
    if (not relative.parts or relative.is_absolute() or ".." in relative.parts
            or any(part.casefold() == ".git" for part in relative.parts)
            or relative.as_posix().casefold() in RESERVED):
        raise ValueError(f"--with must be a separate repository-relative file: {filename!r}")
    return relative


def _source_files(repo: Path, filenames: list[str]) -> dict[Path, Path]:
    sources = {}
    for filename in filenames:
        relative = _with_path(filename)
        source = repo / relative
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"--with must be a regular file without symlinks: {filename!r}")
        sources[relative] = source
    return sources


def _config_names(repo: Path, *args: str) -> subprocess.CompletedProcess:
    """Query setting names. Callers must not report them, since they can identify the user."""
    return subprocess.run(["git", "-C", str(repo), "config", "--name-only", *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "LC_ALL": "C"})


def _checkout_may_be_used(repo: Path) -> bool:
    """Whether a hook, setting or variable could use files in the temporary checkout.

    Only setting names are read, since values can hold credentials. An unexpected
    status from git config counts as a yes.
    """
    if any(name == "SSH_ASKPASS" or name.startswith("GIT_") and not GIT_ENVIRONMENT.fullmatch(name)
           for name in os.environ):
        return True
    if any(name in os.environ and not os.path.isabs(os.environ[name])
           for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "HOME", "XDG_CONFIG_HOME", "GH_CONFIG_DIR")):
        return True
    if not all(map(os.path.isabs, os.environ.get("PATH", "").split(os.pathsep))):
        return True
    listed = _config_names(repo, "--list", "--show-scope", "-z")
    if listed.returncode != 0 or "\ufffd" in listed.stdout:
        return True
    if any(  # Status 1 below means that no value matched.
            _config_names(repo, "--get-regexp", *patterns).returncode != 1 for patterns in RELATIVE_SETTINGS):
        return True
    fields = listed.stdout.split("\0")
    if fields[-1] or len(fields) % 2 != 1:
        return True
    if any(not REPOSITORY_SETTINGS.fullmatch(key)
           and not (scope in MACHINE_SCOPES and MACHINE_SETTINGS.fullmatch(key))
           for scope, key in zip(fields[::2], fields[1::2])):
        return True
    raw = _git(repo, "rev-parse", "--git-path", "hooks").removesuffix("\n")
    hooks = repo / raw
    # A linked worktree can have a well-formed root but a lossy common path.
    if "\ufffd" in raw or "\n" in raw or hooks.name != "hooks" or not hooks.parent.is_dir():
        return True
    try:
        return hooks.is_symlink() or any(path.suffix != ".sample" for path in hooks.iterdir())
    except FileNotFoundError:
        return False  # Git need not create the default hooks directory.
    except OSError:
        return True


def _checkout_subset(repo: Path, base: str, wanted: list[Path]) -> list[str] | None:
    """Return the files a partial checkout needs, or None to check out every file.

    A partial checkout is allowed only where nothing is known to use the missing
    files. Everything else keeps the full checkout and its existing refusals.
    """
    if _checkout_may_be_used(repo):
        return None
    modes, spellings = {}, {}
    for entry in _git(repo, "ls-tree", "-r", "-t", "-z", base).split("\0"):
        if entry:
            details, _, name = entry.partition("\t")
            # The text helper translates newlines and replaces undecodable bytes.
            if "\n" in name or "\ufffd" in name:
                return None
            modes[name] = details.split()[0]
            spellings.setdefault(name.casefold(), set()).add(name)
    if any(path.as_posix() not in modes for path in (RUN_STATE, CURRENT)):
        return None  # A full checkout may still supply the parent folder.
    needed = set()
    for path in wanted:
        name = path.as_posix()
        parents = [parent.as_posix() for parent in path.parents[:-1]]
        # A new path may be absent. An existing path must have the expected type.
        # A second spelling could name the same file on a case-insensitive disk.
        if (not name.isascii() or not name.isprintable() or modes.get(name, "100644") not in REGULAR_MODES
                or any(modes.get(parent, "040000") != "040000" for parent in parents)
                or any(spellings.get(part.casefold(), {part}) != {part} for part in (name, *parents))):
            return None
        needed.add(name)
        # Omitted ignore files could admit ignored attachments. Attributes affect their bytes.
        needed.update(f"{prefix}{control}" for control in (".gitignore", ".gitattributes")
                      for prefix in ("", *(f"{parent}/" for parent in parents)))
    if any(modes.get(name, "100644") not in REGULAR_MODES
           or spellings.get(name.casefold(), {name}) != {name} for name in needed):
        return None
    return sorted(needed.intersection(modes))


@contextmanager
def _worktree(repo: Path, base: str, wanted: list[Path]):
    subset = _checkout_subset(repo, base, wanted)
    with tempfile.TemporaryDirectory(prefix="joulewise-run-state-") as temp:
        path = Path(temp).resolve() / "worktree"
        try:
            partial = [] if subset is None else ["--no-checkout"]
            _git(repo, "worktree", "add", *partial, "--detach", str(path), base)
            if _sha(_git(path, "rev-parse", "HEAD")) != base:
                raise GitFailure("detached worktree did not start at the fetched head")
            if subset is not None:
                # The index lists every base file, so the commit keeps the files
                # that are not on disk. Only the needed files are written.
                _git(path, "read-tree", base)
                _git(path, "checkout-index", "--", *subset)
            yield path
        finally:
            if (path / ".git").is_file():
                _git(repo, "worktree", "remove", "--force", str(path))
                if path.exists():
                    raise GitFailure("git did not remove its temporary worktree")


def _remote_head(repo: Path, remote: str, ref: str) -> str:
    result = _git(repo, "ls-remote", "--exit-code", "--refs", "--", remote, ref).strip()
    sha, tab, name = result.partition("\t")
    if not tab or name != ref:
        raise GitFailure("git did not report the requested remote branch")
    return _sha(sha)


def _push(repo: Path, remote: str, ref: str, base: str) -> bool:
    try:
        result = _git(repo, "push", "--porcelain", "--", remote, f"HEAD:{ref}")
    except subprocess.CalledProcessError as error:
        for line in (error.stdout or "").splitlines():
            flag, destination, reason = (line.split("\t") + ["", ""])[:3]
            if flag != "!" or destination.rpartition(":")[2] != ref:
                continue
            if reason in ("[rejected] (fetch first)", "[rejected] (non-fast-forward)"):
                return False
            if reason in ("[remote rejected] (failed to update ref)",
                          "[remote rejected] (incorrect old value provided)"):
                if _remote_head(repo, remote, ref) != base:
                    return False
        raise
    for line in result.splitlines():
        flag, destination, _ = (line.split("\t") + ["", ""])[:3]
        if flag in (" ", "*", "=") and destination.rpartition(":")[2] == ref:
            return True
    raise GitFailure("git push did not confirm the requested destination")


def _commit(path: Path, number: int, request: dict,
            sources: Mapping[Path, Path | tuple[bytes, int]]) -> str:
    for relative, source in sources.items():
        target = path / relative
        if target.resolve() != target or (target.exists() and not target.is_file()):
            raise ValueError(f"--with requires a regular checkout path without symlinks: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, Path):
            shutil.copy2(source, target)
        else:
            data, mode = source
            target.write_bytes(data)
            target.chmod(mode)
    allowed = {str(p) for p in (RUN_STATE, CURRENT, *sources)}
    _git(path, "--literal-pathspecs", "add", "--", *sorted(allowed))
    staged = set(_git(path, "diff", "--cached", "--name-only", "-z").strip("\0").split("\0"))
    if str(RUN_STATE) not in staged or staged - allowed:
        raise GitFailure("git staged an unexpected set of paths")
    for relative, source in sources.items():
        if isinstance(source, Path):
            continue
        blob = _git(path, "hash-object", "--no-filters", "--", str(relative)).strip()
        if _git(path, "rev-parse", "--verify", f":{relative}").strip() != blob:
            raise ValueError(f"Git staging changed the snapshotted --with bytes for {relative}")
    label = (request["message"] or request["heading"]).replace("{{self}}", str(number))
    subject = f"RUN_STATE {number}: {label}"[:100].rstrip()
    message = ["-m", subject]
    if request["trailers"]:
        message += ["-m", "\n".join(request["trailers"])]
    _git(path, "commit", *message)
    head = _sha(_git(path, "rev-parse", "HEAD"))
    if _git(path, "show", "-s", "--format=%s", head).rstrip("\n") != subject:
        raise GitFailure("git did not record the expected commit subject")
    return head


def _fetch(repo: Path, remote: str, ref: str, private_ref: str) -> str:
    _git(repo, "fetch", "--no-tags", "--no-write-fetch-head", "--refmap=", "--",
         remote, f"+{ref}:{private_ref}")
    return _sha(_git(repo, "rev-parse", "--verify", private_ref))


def _remove_ref(repo: Path, private_ref: str) -> None:
    _git(repo, "update-ref", "-d", private_ref)
    if private_ref in _git(repo, "for-each-ref", "--format=%(refname)", private_ref).splitlines():
        raise GitFailure("git left a private fetch ref behind")


def _checked_base(path: Path) -> str:
    source, current = path / RUN_STATE, path / CURRENT
    try:
        if source.resolve() != source or current.resolve() != current:
            raise ValueError("RUN_STATE and CURRENT must be regular checkout paths")
        text = source.read_bytes().decode("utf-8")
        gen_current.render(text)
    except ValueError as error:
        raise InvalidBaseState(f"fetched state is invalid: {error}") from error
    return text


def _land(repo: Path, request: dict, remote: str, branch: str, attempts: int, *,
          snapshots: dict[Path, tuple[bytes, int]] | None = None) -> tuple[int, str]:
    header = _request_header(request)
    sources = _source_files(repo, request["with"]) if snapshots is None else snapshots
    ref = f"refs/heads/{branch}"
    if _git(repo, "check-ref-format", "--normalize", ref).rstrip("\n") != ref:
        raise ValueError(f"invalid target branch: {branch!r}")
    private_ref = f"refs/joulewise/run-state-add/{uuid.uuid4().hex}"
    ref_needs_cleanup = False
    landed = None
    limit = min(attempts, 5)
    last_failure = "push rejected"
    validation_retried = False
    try:
        for _ in range(limit):
            ref_needs_cleanup = True
            base = _fetch(repo, remote, ref, private_ref)
            try:
                with _worktree(repo, base, [RUN_STATE, CURRENT, *sources]) as path:
                    number, updated, document = _prepare(_checked_base(path), request, header)
                    (path / RUN_STATE).write_text(updated, encoding="utf-8")
                    (path / CURRENT).write_bytes(document)
                    head = _commit(path, number, request, sources)
                    if _push(path, remote, ref, base):
                        landed = number, head
            except ValueError as error:
                # Validation can only decide against the head it actually read.
                # Recheck after both local cleanup steps, before returning a refusal.
                _remove_ref(repo, private_ref)
                ref_needs_cleanup = False
                if _remote_head(repo, remote, ref) != base:
                    validation_retried = False
                    last_failure = "remote changed during validation"
                    continue
                if snapshots is None or isinstance(error, InvalidBaseState) or validation_retried:
                    raise
                # A matching reply may already be stale. Replay on a fresh
                # fetch once before returning an error eligible for quarantine.
                validation_retried = True
                last_failure = "request validation requires a fresh fetch"
                continue
            if landed is not None:
                return landed
            validation_retried = False
            last_failure = "push rejected"
        raise RetriesExhausted(f"{last_failure} after {limit} attempts")
    except (GitFailure, subprocess.CalledProcessError, OSError) as error:
        if landed is None:
            raise
        print(f"run_state_add: item landed; worktree cleanup failed: {_error_text(error)}", file=sys.stderr)
        return landed
    finally:
        if ref_needs_cleanup:
            try:
                _remove_ref(repo, private_ref)
            except (GitFailure, subprocess.CalledProcessError, OSError) as error:
                if landed is not None:
                    print(f"run_state_add: item landed; ref cleanup failed: {_error_text(error)}", file=sys.stderr)
                else:
                    raise


def _normalized_host(authority: str) -> str:
    return authority.rpartition("@")[2].lower()


def _normalized_remote_url(repo: Path, url: str) -> str:
    if "://" not in url:
        if match := SCP_REMOTE.fullmatch(url):
            host, path = match.groups()
            return f"{_normalized_host(host)}:{path.rstrip('/').removesuffix('.git')}"
        if re.match(r"^[^/:]+::", url):
            return url  # A Git remote helper's address is protocol-specific.
        url = (repo / url).resolve().as_uri()
    parts = urlsplit(url)
    return urlunsplit((parts.scheme.lower(), _normalized_host(parts.netloc),
                       parts.path.rstrip("/").removesuffix(".git"), parts.query, parts.fragment))


def _spool_dir(repo: Path, remote: str = "origin") -> Path:
    try:
        url = _git(repo, "remote", "get-url", "--push", "--", remote)
    except subprocess.CalledProcessError as error:
        if error.returncode != 2:
            raise
        # Git also accepts a literal URL or path in place of a named remote.
        url = _git(repo, "ls-remote", "--get-url", "--", remote)
    key = sha256(os.fsencode(_normalized_remote_url(repo, url.rstrip("\n")))).hexdigest()
    root = Path(os.environ.get("JW_RUN_STATE_SPOOL", "~/.joulewise/run_state_spool")).expanduser()
    return root / key


@contextmanager
def _locked(spool: Path, *, shared: bool = False):
    spool.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (spool / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        yield


def _pending(spool: Path):
    return (path for path in spool.iterdir() if path.name.endswith(".json"))


def _write_spool_file(target: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".request.", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)


def _spool(spool: Path, request: dict, repo: Path) -> Path:
    if request["with"]:
        snapshots = {}
        for relative, source in _source_files(repo, request["with"]).items():
            with source.open("rb") as stream:
                snapshots[relative.as_posix()] = {
                    "mode": stat.S_IMODE(os.fstat(stream.fileno()).st_mode),
                    "data": base64.b64encode(stream.read()).decode("ascii"),
                }
        request = {**request, "with_snapshot": snapshots}
    target = spool / f"{time.time_ns():020d}-{uuid.uuid4().hex}.json"
    data = (json.dumps(request, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    _write_spool_file(target, data)
    return target


def _spooled_files(request: dict) -> dict[Path, tuple[bytes, int]]:
    relatives = dict.fromkeys(_with_path(filename) for filename in request["with"])
    snapshots = request.get("with_snapshot")
    if snapshots is None:
        if relatives:
            raise ValueError("missing --with snapshot for queued request")
        return {}
    if not isinstance(snapshots, dict) or snapshots.keys() != {path.as_posix() for path in relatives}:
        raise ValueError("--with snapshot paths must match the queued attachments")
    sources = {}
    for relative in relatives:
        snapshot = snapshots[relative.as_posix()]
        if not isinstance(snapshot, dict) or snapshot.keys() != {"mode", "data"}:
            raise ValueError(f"invalid --with snapshot for {relative}")
        mode, data = snapshot["mode"], snapshot["data"]
        if type(mode) is not int or not 0 <= mode <= 0o7777 or not isinstance(data, str):
            raise ValueError(f"invalid --with snapshot for {relative}")
        sources[relative] = base64.b64decode(data, validate=True), mode
    return sources


def _quarantine(path: Path, error: ValueError) -> None:
    failed = path.parent / "failed"
    failed.mkdir(mode=0o700, exist_ok=True)
    target = failed / path.name
    # Leave the request pending if its reason cannot be recorded.
    _write_spool_file(target.with_suffix(".reason"), f"{error}\n".encode("utf-8"))
    os.replace(path, target)
    print(f"run_state_add: quarantined {target}: {error}", file=sys.stderr)


def _error_text(error: Exception) -> str:
    if isinstance(error, subprocess.CalledProcessError):
        return (error.stderr or "").strip() or (error.stdout or "").strip() or str(error)
    return str(error)


def _read_spooled_request(path: Path, legacy: Path, remote: str) -> dict:
    try:
        request = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        if path.parent != legacy or remote == "origin":
            raise
        # An unreadable legacy entry also has no established remote.
        request = None
    if path.parent == legacy:
        recorded = request.get("remote") if isinstance(request, dict) else None
        queued_remote = "origin" if recorded is None else recorded
        if queued_remote != remote:
            raise GitFailure(f"legacy request {path.name} requires remote {queued_remote!r}. "
                             f"The selected remote is {remote!r}. Pending spool retained.")
    return request


def add_git(repo: Path, request: dict, *, remote="origin", branch="main", attempts=5) -> tuple[int, str]:
    repo = _repo_root(repo)
    spool = _spool_dir(repo, remote)
    legacy = spool.parent
    flush_command = "python3 scripts/run_state_add.py flush-spool"
    keyed_flush = flush_command
    if remote != "origin":
        keyed_flush += f" --remote={shlex.quote(remote)}"
    with _locked(legacy, shared=True), _locked(spool):
        if any(_pending(legacy)):
            raise GitFailure(f"pending legacy requests in {legacy}; run {flush_command} "
                             "from the original checkout with the queued remote before retrying this add")
        if any(_pending(spool)):
            raise GitFailure(f"pending requests in {spool}; run {keyed_flush} "
                             "before retrying this add")
        try:
            return _land(repo, request, remote, branch, attempts)
        except (GitFailure, subprocess.CalledProcessError, OSError) as error:
            target = _spool(spool, request, repo)
            failure = RetriesExhausted if isinstance(error, RetriesExhausted) else GitFailure
            raise failure(f"{_error_text(error)}; spooled at {target}") from error


def _flush(repo: Path, *, remote: str = "origin") -> int:
    repo = _repo_root(repo)
    spool = _spool_dir(repo, remote)
    legacy = spool.parent
    # The parent lock is also the old writer's lock. Take it before the
    # keyed lock so the old and new queues cannot be drained out of order.
    with _locked(legacy), _locked(spool):
        queue = sorted(_pending(legacy)) + sorted(_pending(spool))
        if not queue:
            private_ref = f"refs/joulewise/run-state-add/{uuid.uuid4().hex}"
            try:
                head = _fetch(repo, remote, "refs/heads/main", private_ref)
                if _validated(_git(repo, "show", f"{head}:{RUN_STATE}")).cutover is None:
                    raise ValueError("run init first")
            finally:
                _remove_ref(repo, private_ref)
        quarantined = False
        for path in queue:
            try:
                request = _read_spooled_request(path, legacy, remote)
                number, head = _land(repo, request, remote, "main", 5,
                                     snapshots=_spooled_files(request))
            except InvalidBaseState as error:
                raise InvalidBaseState(f"{error}; pending spool retained") from error
            except ValueError as error:
                _quarantine(path, error)
                quarantined = True
                continue
            path.unlink()
            print(number, head)
        return 2 if quarantined else 0


def _iso(value: str, name: str) -> int:
    epoch = gen_current._epoch(value, name, 1)
    if type(epoch) is not int:
        raise ValueError(f"{name} must specify a whole second")
    return epoch


def _read_request(args) -> dict:
    changes = []
    for setting in args.set:
        match = re.fullmatch(r"([1-9][0-9]*)=([A-Z]+)@(.+)", setting)
        if not match:
            raise ValueError("--set requires N=STATUS@ISO")
        changes.append({"item": int(match[1]), "status": match[2], "at_epoch_s": _iso(match[3], "--set")})
    return {
        "heading": args.heading, "body": args.body.read_text(encoding="utf-8"),
        "pointer": args.pointer.read_text(encoding="utf-8") if args.pointer else None,
        "owner": args.owner, "status": args.status,
        "issued_epoch_s": _iso(args.issued, "--issued") if args.issued else int(time.time()),
        "expires_epoch_s": _iso(args.expires, "--expires") if args.expires else None,
        "supersedes": args.supersedes, "sets": changes, "with": args.with_files,
        "message": args.message, "trailers": args.trailer,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    add = commands.add_parser("add")
    flush = commands.add_parser("flush-spool")
    flush.add_argument("--remote", default="origin", help="Git remote whose queue to replay")
    for command in (add, init):
        command.add_argument("--run-state", type=Path)
        command.add_argument("--current", type=Path)
        command.add_argument("--no-git", action="store_true")
    add.add_argument("--heading", required=True)
    add.add_argument("--body", required=True, type=Path)
    add.add_argument("--owner", required=True, choices=items.OWNERS)
    add.add_argument("--status", required=True, choices=items.INITIAL)
    for field in ("issued", "expires", "message"):
        add.add_argument(f"--{field}")
    add.add_argument("--pointer", type=Path)
    for field in ("supersedes", "set", "trailer"):
        add.add_argument(f"--{field}", action="append", default=[])
    add.add_argument("--with", dest="with_files", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        if args.command == "flush-spool":
            return _flush(Path.cwd(), remote=args.remote)
        else:
            if args.no_git != bool(args.run_state and args.current) or (
                    (args.run_state is None) != (args.current is None)):
                raise ValueError("fixture mode requires --no-git, --run-state and --current together")
            if args.command == "init":
                root = _repo_root(Path.cwd()) if not args.no_git else None
                state, current = ((args.run_state, args.current) if args.no_git
                                  else (root / RUN_STATE, root / CURRENT))
                updated, cutover = init_text(state.read_bytes().decode("utf-8"))
                _write_pair(state, current, updated, gen_current.render(updated))
                print(cutover)
            elif args.no_git:
                if args.with_files:
                    raise ValueError("--with requires git mode")
                print(add_local(args.run_state, args.current, _read_request(args)))
            else:
                print(*add_git(Path.cwd(), _read_request(args)))
    except (GitFailure, subprocess.CalledProcessError) as error:
        print(f"run_state_add: {_error_text(error)}", file=sys.stderr)
        return error.code if isinstance(error, GitFailure) else 3
    except (OSError, ValueError, KeyError) as error:
        print(f"run_state_add: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
