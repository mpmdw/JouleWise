"""Inert inputs for the two pre-isolation T17 admission callbacks."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from importlib import import_module
from io import StringIO
import unittest
from unittest.mock import patch

from scripts import t17_intake as intake, t17_release as grant
from tests.contracts.physical_followups import test_t17_intake as f
from tests.contracts.physical_followups import test_t17_release as r


ORIGIN = "https://github.com/mpmdw/JouleWise.git"
GIT = "/usr/bin/git"
READER = "/Fixture/scripts/t17_control.py"
ARGV = (GIT, "-c", "credential.helper=", "-c", "credential.interactive=false",
        "-c", "http.sslVerify=true", "-c", "http.followRedirects=false",
        "-c", "http.proxy=", "-c", "http.extraHeader=Cache-Control: no-cache",
        "ls-remote", "--refs", "--exit-code", ORIGIN,
        "refs/heads/main", "refs/heads/ops/stop*")
ENV = dict(HOME="/", XDG_CONFIG_HOME="/", PATH="/usr/bin:/bin", LC_ALL="C",
           GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
           GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/usr/bin/false",
           GIT_ALLOW_PROTOCOL="https", GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")
LIMIT = 12 * f.NS


class Inputs:
    """The independent approval is fixed before the local copy is presented."""

    def __init__(self):
        self.source = f.Sources()
        a, self.state, self.current, self.document, begin, self.prefix = self.source.approval
        self.approval = f.canonical(a)
        self.reviews = {role: ("prior review " + role).encode() for role in grant.REVIEWED}
        self.files = {GIT: b"fixture git", READER: b"fixture reader",
                      "/Fixture/scripts/t17_intake.py": b"fixture intake",
                      "/Fixture/git-remote-https": b"fixture helper",
                      "/Fixture/trust": b"fixture trust store"}
        self.expected = {p: r.sha(b) for p, b in self.files.items()}
        self.origin, self.limit = ORIGIN, LIMIT
        self.now, self.stop = begin.copy(), False
        self.result = self.source.refs.copy()
        self.requests = []
        self.actions = []
        self.during = lambda: None

    def lead(self):
        self.actions.append("lead")
        return self.approval, self.prefix, self.expected, self.origin, self.limit

    def read(self):
        self.actions.append("read")
        return self.state, self.current, self.document, self.reviews, self.files

    def stamp(self):
        return self.now.copy()

    def cancelled(self):
        return self.stop

    def discover(self, argv, *, cwd, env, deadline_ns, cancelled):
        self.requests.append((argv, cwd, env, deadline_ns, cancelled))
        self.actions.append("remote")
        self.now = [t + f.NS for t in self.now]
        self.during()
        return self.result


class FixtureSanity(unittest.TestCase):
    def test_release_replay_alone_cannot_check_origin_installation_or_originals(self):
        io = Inputs()
        a = io.source.approval[0]
        self.assertEqual(a["reviewed"], {k: r.sha(b) for k, b in io.reviews.items()})
        io.origin = "https://fixture.invalid/other.git"
        io.files[READER] = b"different"
        io.reviews["execution_review"] = b"different"
        self.assertEqual(io.source.release, grant.verify(*io.source.approval[:4], r.AT))
        self.assertIsNotNone(intake.admit(io.source.release, io.source, io.source.verified))
        self.assertEqual(io.requests, [])

    def test_both_grants_are_valid_under_their_own_approval(self):
        io = Inputs()
        altered = f.Sources(dict(r.private(), uid=931))
        self.assertIsInstance(altered.release, grant.Release)
        self.assertNotEqual(altered.release.digest, io.source.release.digest)
        self.assertIsNone(grant.verify(io.source.approval[0], *altered.approval[1:4], r.AT))
        self.assertGreater((io.source.doc["allowed_t0"][1] - io.source.doc["setup_s"]) * f.NS,
                           io.source.begin[0] + LIMIT)


class Control(unittest.TestCase):
    def setUp(self):
        out = StringIO()
        self.addCleanup(lambda: self.assertEqual(out.getvalue(), ""))
        self.enterContext(redirect_stderr(out))
        self.enterContext(redirect_stdout(out))
        stack = self.enterContext(ExitStack())
        for name in ("builtins.open", "io.open", "os.open", "os.system", "os.kill", "os.getenv",
                     "subprocess.Popen", "socket.socket", "socket.getaddrinfo", "time.monotonic_ns",
                     "time.time_ns", "scripts.magistrate_watchdog.remote_stop_probe",
                     "scripts.quiet_interlock.reserve", "scripts.quiet_interlock.resolve"):
            guard = stack.enter_context(patch(name, side_effect=AssertionError("unexpected I/O")))
            self.addCleanup(guard.assert_not_called)
        try:
            self.reader = import_module("scripts.t17_control").Control
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_control":
                raise
            self.fail("missing scripts.t17_control.Control")

    def join(self, io):
        source = io.source
        reader = self.reader(io)
        self.assertEqual(io.actions, [])
        source.approved, source.remote = reader.approved, reader.remote
        return intake.admit(source.release, source, source.verified)

    def refused(self, fn):
        with self.assertRaisesRegex(ValueError, "^T17_CONTROL_UNBOUND$"):
            fn()

    def test_exact_request_and_existing_seal(self):
        io = Inputs()
        result = self.join(io)
        self.assertEqual(result.evidence_sha256, r.sha(io.source.envelope()))
        self.assertEqual(io.source.events, ["local", "seal"])
        self.assertEqual(io.requests, [(ARGV, "/", ENV, io.source.begin[1] + LIMIT, io.cancelled)])
        self.assertEqual(io.actions.count("lead"), 1)
        self.assertEqual(io.actions[-1], "read")
        self.assertGreaterEqual(io.actions[:io.actions.index("remote")].count("read"), 2)

    def test_wrong_independent_binding_never_contacts_origin(self):
        for field, value in (("prefix", "0"*64), ("limit", False), ("limit", 0),
                             ("stop", 0), ("stop", True), ("origin", None), ("origin", "origin"),
                             ("origin", ORIGIN + "/"), ("origin", "ssh://fixture.invalid/other"),
                             ("origin", ORIGIN.replace("https:", "http:")),
                             ("origin", ORIGIN.replace("github.com", "github.com.invalid")),
                             ("origin", ORIGIN.replace("//", "//user@")), ("expected", {})):
            with self.subTest(field=field, value=value):
                io = Inputs()
                setattr(io, field, value)
                self.refused(self.reader(io).approved)
                self.assertEqual(io.requests, [])
        for key in io.source.approval[0]:
            io = Inputs()
            a = io.source.approval[0].copy()
            del a[key]
            io.approval = f.canonical(a)
            self.refused(self.reader(io).approved)
        for which in ("noncanonical", "duplicate", "malformed"):
            io = Inputs()
            io.approval = {"noncanonical": io.approval + b"\n", "malformed": b"\xff",
                           "duplicate": b'{"main":"' + b"d"*40 + b'",' + io.approval[1:]}[which]
            self.refused(self.reader(io).approved)

    def test_authentic_approval_cannot_be_rebuilt_from_a_coherent_local_substitute(self):
        io = Inputs()
        altered = f.Sources(dict(r.private(), uid=931))
        self.assertIsInstance(altered.release, grant.Release)
        io.source = altered
        _, io.state, io.current, io.document, _, _ = altered.approval
        self.assertIsNone(self.join(io))
        self.assertEqual(io.requests, [])
        for changes in (dict(storage="CLOSED"), dict(displaced=True), dict(title="Other")):
            io = Inputs()
            a, io.state, io.current, io.document, _ = r.inputs(**changes)
            io.approval = f.canonical(a)
            self.refused(self.reader(io).approved)
        for name in ("state", "current", "document"):
            io = Inputs()
            setattr(io, name, getattr(io, name) + b" ")
            self.refused(self.reader(io).approved)

    def test_locked_enrollment_still_precedes_remote(self):
        io = Inputs()
        io.prefix = r.sha(b"another authentic enrollment")
        self.assertIsNone(self.join(io))
        self.assertEqual(io.requests, [])

    def test_every_retained_original_and_installed_byte(self):
        for group in ("reviews", "files"):
            for name in getattr(Inputs(), group):
                for change in ("missing", "substituted", "mutable"):
                    io = Inputs()
                    data = getattr(io, group)
                    if change == "missing":
                        del data[name]
                    else:
                        data[name] = b"changed" if change == "substituted" else bytearray(data[name])
                    self.refused(self.reader(io).approved)
            io = Inputs()
            getattr(io, group)["unexpected"] = b"extra"
            self.refused(self.reader(io).approved)
        for name in (GIT, READER):
            io = Inputs()
            del io.files[name], io.expected[name]
            self.refused(self.reader(io).approved)
        for alias in ("relative", "/Fixture/../Fixture/trust", "/Fixture//trust"):
            io = Inputs()
            io.files[alias] = b"fixture trust store"
            io.expected[alias] = r.sha(io.files[alias])
            self.refused(self.reader(io).approved)

    def test_raw_exact_positive_and_no_stop(self):
        good = Inputs().result["out"]
        for out in (b"", b"e"*40 + f.MAIN, good[:-1], good + good, good.replace(b"\n", b"\r\n"),
                    good + b"b"*40 + b"\trefs/heads/ops/stop\n",
                    b"b"*40 + b"\trefs/heads/ops/stop-now/extra\n" + good, bytearray(good)):
            self.reject_reply(out=out)
        for changes in (dict(err=b"warning"), dict(rc=False), dict(rc=1), dict(clear=True)):
            self.reject_reply(**changes)

    def reject_reply(self, **changes):
        io = Inputs()
        io.result.update(changes)
        reader = self.reader(io)
        reader.approved()
        self.refused(reader.remote)
        self.refused(reader.remote)
        self.assertEqual(len(io.requests), 1)

    def test_changed_originals_and_callback_inputs_are_never_used(self):
        for change in ("file", "review", "authority", "time"):
            io = Inputs()
            reader = self.reader(io)
            approved = reader.approved()
            if change == "file":
                io.files[GIT] = b"other"
                io.expected[GIT] = r.sha(io.files[GIT])
            elif change == "review":
                io.reviews["operator"] = b"other"
            elif change == "authority":
                approved[0]["main"] = "c"*40
            else:
                approved[4][0] += 1
            self.refused(reader.remote)
            self.assertEqual(io.requests, [])
        io = Inputs()
        io.during = lambda: io.files.update({READER: b"changed"})
        self.assertIsNone(self.join(io))
        self.assertEqual(io.source.events, [])

    def test_deadline_is_absolute_including_setup_slack_and_approval_elapsed(self):
        io = Inputs()
        io.limit = 10**13
        start = io.now.copy()
        last = (io.source.doc["allowed_t0"][1] - io.source.doc["setup_s"]) * f.NS
        reader = self.reader(io)
        reader.approved()
        io.now = [t + f.NS for t in io.now]
        self.assertEqual(reader.remote(), io.result)
        self.assertEqual(io.requests[0][3], start[1] + last - start[0])
        for index in (0, 1):
            for delta in (-1, LIMIT):
                io = Inputs()
                reader = self.reader(io)
                reader.approved()
                io.now[index] += delta
                self.refused(reader.remote)
                self.assertEqual(io.requests, [])
            io = Inputs()
            io.during = lambda: io.now.__setitem__(index, io.source.begin[index] + LIMIT)
            self.assertIsNone(self.join(io))
            self.assertEqual(len(io.requests), 1)
            self.assertEqual(io.source.events, [])

    def test_cancelled_lost_or_ambiguous_reply_is_spent(self):
        for before in (True, False):
            io = Inputs()
            reader = self.reader(io)
            reader.approved()
            io.stop = before
            io.during = lambda: setattr(io, "stop", True)
            self.refused(reader.remote)
            io.stop = False
            self.refused(reader.remote)
            self.assertEqual(len(io.requests), 0 if before else 1)
        for method in ("lead", "read", "stamp", "cancelled", "discover"):
            for kind in (TimeoutError, SystemExit):
                io = Inputs()
                with patch.object(io, method, side_effect=kind("private fixture")):
                    reader = self.reader(io)
                    if method == "discover":
                        reader.approved()
                        self.refused(reader.remote)
                    else:
                        self.refused(reader.approved)
                self.refused(reader.approved)
                self.refused(reader.remote)

    def test_one_way_order_even_on_reentry(self):
        io = Inputs()
        reader = self.reader(io)
        self.refused(reader.remote)
        self.refused(reader.approved)
        self.assertEqual(io.actions, [])
        io = Inputs()
        reader = self.reader(io)
        self.assertEqual(reader.approved(), io.source.approval)
        self.assertEqual(reader.remote(), io.result)
        self.refused(reader.remote)
        self.refused(reader.approved)
        self.assertEqual(len(io.requests), 1)
        io = Inputs()
        reader = self.reader(io)
        reader.approved()
        io.during = reader.remote
        self.refused(reader.remote)
        self.assertEqual(len(io.requests), 1)

    def test_incomplete_and_ambiguous_installation(self):
        for drop in ("/Fixture/scripts/t17_intake.py", "/Fixture/git-remote-https"):
            io = Inputs()
            del io.files[drop], io.expected[drop]
            self.refused(self.reader(io).approved)
        for alias in (READER.upper(), "/Other/scripts/t17_control.py",
                      "/Other/scripts/t17_intake.py", "/Other/git-remote-https"):
            io = Inputs()
            io.files[alias] = b"other"
            io.expected[alias] = r.sha(b"other")
            self.refused(self.reader(io).approved)
        io = Inputs()
        io.files[READER] = b""
        io.expected[READER] = r.sha(b"")
        self.refused(self.reader(io).approved)

    def test_swallowed_reentry_poisons_outer_call(self):
        for nested in ("approved", "remote"):
            io = Inputs()
            reader = self.reader(io)
            reader.approved()
            io.during = lambda: self.refused(getattr(reader, nested))
            self.refused(reader.remote)
            self.assertEqual(len(io.requests), 1)

    def test_changed_trust_or_elapsed_during_last_local_read(self):
        for action in ("cancel", "timeout"):
            io = Inputs()
            reader = self.reader(io)
            reader.approved()
            original = io.read

            def changed():
                if io.requests:
                    if action == "cancel":
                        io.stop = True
                    else:
                        io.now[1] += LIMIT
                return original()

            io.read = changed
            self.refused(reader.remote)
            self.assertEqual(len(io.requests), 1)
