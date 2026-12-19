"""One-shot control inputs for a local T17 admission, before isolation.

The trusted installation owns the independent lead channel, verified files,
transport, cancellation and live sources. No discovery, enrollment, command
execution or implicit I/O here. This is not an authority or a second driver.
"""

from threading import Lock
from unicodedata import normalize

from scripts import t17_intake as intake, t17_launch as launch, t17_release as grant
from scripts import t17_terminal as terminal
from scripts.t17_terminal import absolute, digest, exact, integer, require


_ORIGIN = "https://github.com/mpmdw/JouleWise.git"
_GIT = "/usr/bin/git"
_COMMAND = (_GIT, "-c", "credential.helper=", "-c", "credential.interactive=false",
            "-c", "http.sslVerify=true", "-c", "http.followRedirects=false",
            "-c", "http.proxy=", "-c", "http.extraHeader=Cache-Control: no-cache",
            "ls-remote", "--refs", "--exit-code", _ORIGIN,
            "refs/heads/main", "refs/heads/ops/stop*")
_UNIQUE_SUFFIXES = ("/scripts/t17_control.py", "/scripts/t17_intake.py", "/git-remote-https")


def _environment():
    return dict(HOME="/", XDG_CONFIG_HOME="/", PATH="/usr/bin:/bin", LC_ALL="C",
                GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
                GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/usr/bin/false",
                GIT_ALLOW_PROTOCOL="https", GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")


def _mapping(data):
    require(type(data) is dict and data and all(type(k) is str for k in data))
    return data


def _raw(value):
    require(type(value) is bytes and value)
    return value


def _fold(path):
    return normalize("NFD", normalize("NFD", path).casefold())


def _manifest(pins):
    result = {}
    names = set()
    dirs = {}
    for name, sha in _mapping(pins).items():
        path = absolute(name)
        folded = _fold(name)
        require(folded not in names and int(digest(sha), 16))
        names.add(folded)
        for parent in path.parents:
            raw_parent = str(parent)
            folded_parent = _fold(raw_parent)
            seen = dirs.get(folded_parent)
            if seen is None:
                dirs[folded_parent] = raw_parent
            else:
                require(seen == raw_parent)
        result[name] = sha
    require(_GIT in result)
    reader, = (p for p in result if p.endswith("/scripts/t17_control.py"))
    guard, = (p for p in result if p.endswith("/scripts/t17_intake.py"))
    require(absolute(reader).parent == absolute(guard).parent)
    require(sum(p.endswith("/git-remote-https") for p in result) == 1)
    for suffix in _UNIQUE_SUFFIXES:
        require(sum(p.endswith(suffix) for p in names) == 1)
    # No file in this inventory can itself be an enclosing directory.
    require(names.isdisjoint(dirs))
    return result


def _hashes(data):
    return {k: terminal._sha(_raw(v)) for k, v in _mapping(data).items()}


class Control:
    """Source for the first two callbacks consumed inside reserve_once."""

    def __init__(self, io):
        self._io = io
        self._step = "initial"
        self._mutex = Lock()
        self._source = None
        self._issued = None
        self._seen_files = []
        self._seen_reviews = []
        self._env = None
        self._raw_refs = None

    def _once(self, phase, following, fn):
        # Never hold the state lock across a callback. A competing call,
        # including swallowed reentry, invalidates the pending transaction.
        try:
            with self._mutex:
                require(self._step == phase)
                self._step = "busy"
            result = fn()
            with self._mutex:
                require(self._step == "busy")
                self._step = following
            return result
        except BaseException:
            with self._mutex:
                self._step = "spent"
        try:
            raise ValueError("T17_CONTROL_UNBOUND") from None
        except ValueError as exc:
            exc.__context__ = None
            raise

    def _active(self):
        with self._mutex:
            require(self._step == "busy")

    def _live(self):
        self._unchanged()
        require(self._io.cancelled() is False)
        self._unchanged()

    def _stamp_raw(self):
        self._unchanged()
        stamp = list(launch._pair(self._io.stamp()))
        self._unchanged()
        return stamp

    def _stamp_within(self, previous):
        now = self._stamp_raw()
        launch._since(now, previous)
        require(max(launch._since(now, self._begin)) < self._span)
        return now

    def _read(self, *, first=False):
        self._unchanged()
        batch = self._io.read()
        self._unchanged()
        require(type(batch) is tuple)
        state, current, raw, reviews, files = batch
        exact(_hashes(files), self._pinned)
        exact(_hashes(reviews), self._approval["reviewed"])
        state, current, raw = _raw(state), _raw(current), _raw(raw)
        if first:
            self._file_bytes = dict(files)
            self._review_bytes = dict(reviews)
            self._seen_files = [files]
            self._seen_reviews = [reviews]
        else:
            exact(files, self._file_bytes)
            exact(reviews, self._review_bytes)
            self._seen_files.append(files)
            self._seen_reviews.append(reviews)
        return state, current, raw

    def _approved(self):
        self._begin = self._stamp_raw()
        self._live()
        lead = self._io.lead()
        self._unchanged()
        require(type(lead) is tuple)
        raw, prefix, manifest, origin, limit = lead
        exact(origin, _ORIGIN)
        self._approval = terminal._object(_raw(raw).decode())
        exact(intake._canonical(self._approval), raw)
        self._pinned = _manifest(manifest)
        self._source = manifest
        require(int(digest(prefix), 16) and 0 < integer(limit) < 2**63)
        self._live()
        originals = self._read(first=True)
        verified = grant.verify(self._approval, *originals, self._begin[0] // launch.NS)
        require(verified is not None)
        doc = terminal._object(verified.document.decode())
        last = (doc["allowed_t0"][1] - doc["setup_s"]) * launch.NS
        self._span = min(limit, last - self._begin[0])
        require(0 < self._span < 2**63 - self._begin[1])
        require(self._begin[0] + self._span <= last < 2**63)
        self._originals = originals
        self._expected_refs = dict(rc=0, out=intake._positive_main(self._approval["main"]), err=b"")
        # Keep an independent copy for in-call mutation checks at both edges.
        self._issued = (terminal._object(raw.decode()), *originals, self._begin.copy(), prefix)
        self._live()
        self._last = self._stamp_within(self._begin)
        return self._issued

    def _unchanged(self):
        self._active()
        if self._source is not None:
            exact(_manifest(self._source), self._pinned)
        if self._issued is not None:
            authority, _, _, _, begin, _ = self._issued
            terminal._valid_tree(authority)
            exact(authority, self._approval)
            exact(begin, self._begin)
        for files in self._seen_files:
            exact(_mapping(files), self._file_bytes)
        for reviews in self._seen_reviews:
            exact(_mapping(reviews), self._review_bytes)
        if self._env is not None:
            exact(_mapping(self._env), _environment())
        if self._raw_refs is not None:
            exact(_mapping(self._raw_refs), self._expected_refs)

    def _edge(self, previous):
        self._live()
        exact(self._read(), self._originals)
        self._live()
        return self._stamp_within(previous)

    def _remote(self):
        before = self._edge(self._last)
        environment = _environment()
        self._env = environment
        refs = self._io.discover(
            _COMMAND,
            cwd="/",
            env=environment,
            deadline_ns=self._begin[1] + self._span,
            wall_deadline_ns=self._begin[0] + self._span,
            cancelled=self._io.cancelled,
        )
        self._unchanged()
        exact(_mapping(refs), self._expected_refs)
        self._raw_refs = refs
        completed = self._edge(before)
        return dict(rc=0, out=self._expected_refs["out"], err=b"", completed=completed.copy())

    def approved(self):
        return self._once("initial", "approved", self._approved)

    def remote(self):
        return self._once("approved", "spent", self._remote)
