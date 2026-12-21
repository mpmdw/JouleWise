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

    def __init__(self, source=None):
        self.source = f.Sources() if source is None else source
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
        # Raw transport returns strictly the three-key map; Control binds completed.
        self.result = {k: self.source.refs[k] for k in ("rc", "out", "err")}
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

    def discover(self, argv, *, cwd, env, deadline_ns, cancelled, wall_deadline_ns=None):
        self.requests.append((argv, cwd, env, deadline_ns, wall_deadline_ns, cancelled))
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
        self.assertIsNotNone(result)
        self.assertEqual(result.evidence_sha256, r.sha(io.source.envelope()))
        self.assertEqual(io.source.events, ["local", "seal"])
        self.assertEqual(
            io.requests,
            [(ARGV, "/", ENV, io.source.begin[1] + LIMIT, io.source.begin[0] + LIMIT, io.cancelled)],
        )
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
        self.assertEqual(reader.remote(), dict(io.result, completed=io.now.copy()))
        self.assertEqual(io.requests[0][3], start[1] + last - start[0])
        self.assertEqual(io.requests[0][4], last)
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
        got = reader.remote()
        expected_completed = io.now.copy()
        self.assertEqual(got, dict(io.result, completed=expected_completed))
        io.now[0] += 99
        io.now[1] += 99
        self.assertEqual(got["completed"], expected_completed)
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

    def test_h1_deadline_enforced_after_cancellation_on_both_clocks_and_at_entry(self):
        # Pre-discovery and post-discovery cancellation checks advancing wall, mono, or both to exact limit.
        for phase in ("pre", "post"):
            for clocks in ((0,), (1,), (0, 1)):
                with self.subTest(phase=phase, clocks=clocks):
                    io = Inputs()
                    io.limit = 2 * f.NS
                    begin = io.now.copy()
                    reader = self.reader(io)
                    reader.approved()
                    target_reads = 2 if phase == "pre" else 3
                    fired = False

                    def slow_cancel():
                        nonlocal fired
                        if not fired and io.actions.count("read") == target_reads:
                            fired = True
                            for idx in clocks:
                                io.now[idx] = begin[idx] + io.limit
                        return False

                    io.cancelled = slow_cancel
                    self.refused(reader.remote)
                    self.refused(reader.remote)
                    self.assertTrue(fired)
                    self.assertEqual(len(io.requests), 0 if phase == "pre" else 1)

        # Time spent inside approved() (e.g., lead/read/cancelled) reaching exact limit on either clock refuses.
        for idx in (0, 1):
            with self.subTest(approved_clock=idx):
                io = Inputs()
                io.limit = 2 * f.NS
                orig_read = io.read

                def slow_read():
                    io.now[idx] += io.limit
                    return orig_read()

                io.read = slow_read
                reader = self.reader(io)
                self.refused(reader.approved)
                self.refused(reader.remote)
                self.assertEqual(io.requests, [])

        # Transport receives both exact int deadlines and refuses on wall-only expiry at entry.
        with self.subTest(transport="wall_deadline_at_entry"):
            io = Inputs()
            io.limit = 2 * f.NS
            begin = io.now.copy()
            seen = []
            contacted = []

            def strict_transport(argv, *, cwd, env, deadline_ns, cancelled, wall_deadline_ns=None):
                seen.append((deadline_ns, wall_deadline_ns))
                # Simulate wall expiry right at transport entry while monotonic is still below deadline_ns.
                io.now[0] = begin[0] + io.limit
                if (type(wall_deadline_ns) is int and io.now[0] >= wall_deadline_ns) or io.now[1] >= deadline_ns:
                    raise TimeoutError("deadline reached at transport entry")
                contacted.append(argv)
                return io.result

            io.discover = strict_transport
            reader = self.reader(io)
            reader.approved()
            self.refused(reader.remote)
            self.refused(reader.remote)
            self.assertEqual(seen, [(begin[1] + io.limit, begin[0] + io.limit)])
            self.assertEqual(contacted, [])

    def test_h2_aliased_inventory_reviews_manifest_env_and_reentry_across_callbacks(self):
        # Clearing read #3 files or reviews inside final stamp() must refuse (no seal).
        for group in ("files", "reviews"):
            with self.subTest(phase="post_read3_stamp", group=group):
                io = Inputs()
                seen = []
                orig_read = io.read
                orig_stamp = io.stamp

                def tracked_read():
                    batch = orig_read()
                    seen.append(batch[4] if group == "files" else batch[3])
                    return batch

                def mutating_stamp():
                    if io.actions.count("read") == 3:
                        seen[-1].clear()
                    return orig_stamp()

                io.read = tracked_read
                io.stamp = mutating_stamp
                reader = self.reader(io)
                reader.approved()
                self.refused(reader.remote)
                self.assertEqual(len(io.requests), 1)
                self.assertEqual(io.actions.count("read"), 3)

        # Clearing read #2 files or reviews inside pre-discovery stamp() must refuse BEFORE discover().
        for group in ("files", "reviews"):
            with self.subTest(phase="pre_read2_stamp", group=group):
                io = Inputs()
                seen = []
                orig_read = io.read
                orig_stamp = io.stamp

                def tracked_read():
                    batch = orig_read()
                    seen.append(batch[4] if group == "files" else batch[3])
                    return batch

                def mutating_stamp():
                    if io.actions.count("read") == 2 and not io.requests:
                        seen[-1].clear()
                    return orig_stamp()

                io.read = tracked_read
                io.stamp = mutating_stamp
                reader = self.reader(io)
                reader.approved()
                self.refused(reader.remote)
                self.assertEqual(io.requests, [])

        # Distinct dict returned on read #1 mutated during final stamp() must also refuse.
        for group in ("files", "reviews"):
            with self.subTest(phase="earlier_read1_mutated_at_end", group=group):
                io = Inputs()
                first_maps = []
                orig_stamp = io.stamp

                def fresh_read():
                    io.actions.append("read")
                    revs = dict(io.reviews)
                    files = dict(io.files)
                    if not first_maps:
                        first_maps.append(files if group == "files" else revs)
                    return io.state, io.current, io.document, revs, files

                def mutating_stamp():
                    if io.actions.count("read") == 3:
                        first_maps[0].clear()
                    return orig_stamp()

                io.read = fresh_read
                io.stamp = mutating_stamp
                reader = self.reader(io)
                reader.approved()
                self.refused(reader.remote)
                self.assertEqual(len(io.requests), 1)

        # Mutating transport env, manifest, or raw refs during post-discovery readback/final stamp must refuse.
        for target in ("env", "manifest", "refs"):
            with self.subTest(post_discovery_drift=target):
                io = Inputs()
                captured_env = []
                orig_discover = io.discover
                orig_stamp = io.stamp

                def capture_discover(argv, *, cwd, env, deadline_ns, cancelled, wall_deadline_ns=None):
                    captured_env.append(env)
                    return orig_discover(argv, cwd=cwd, env=env, deadline_ns=deadline_ns,
                                         cancelled=cancelled, wall_deadline_ns=wall_deadline_ns)

                def mutating_stamp():
                    if io.actions.count("read") == 3:
                        if target == "env":
                            captured_env[0]["GIT_DIR"] = "/tmp"
                        elif target == "manifest":
                            io.expected.clear()
                        else:
                            io.result["err"] = b"late drift"
                    return orig_stamp()

                io.discover = capture_discover
                io.stamp = mutating_stamp
                reader = self.reader(io)
                reader.approved()
                self.refused(reader.remote)
                self.assertEqual(len(io.requests), 1)

        # Swallowed reentry from stamp, lead, read, and cancelled poisons outer call without contacting origin.
        for hook in ("stamp", "lead", "read", "cancelled"):
            with self.subTest(reentry_hook=hook):
                io = Inputs()
                reader = self.reader(io)
                original = getattr(io, hook)
                entered = False

                def reenter():
                    nonlocal entered
                    if not entered:
                        entered = True
                        try:
                            reader.remote()
                        except ValueError:
                            pass
                    return original()

                setattr(io, hook, reenter)
                self.refused(reader.approved)
                self.assertTrue(entered)
                self.assertEqual(io.requests, [])

        # Swallowed reentry during post-discovery final stamp poisons remote() even after clean discovery.
        with self.subTest(reentry_hook="final_stamp"):
            io = Inputs()
            reader = self.reader(io)
            reader.approved()
            orig_stamp = io.stamp
            entered = False

            def reenter_final():
                nonlocal entered
                if not entered and io.actions.count("read") == 3:
                    entered = True
                    try:
                        reader.remote()
                    except ValueError:
                        pass
                return orig_stamp()

            io.stamp = reenter_final
            self.refused(reader.remote)
            self.assertTrue(entered)
            self.assertEqual(len(io.requests), 1)

    def test_h3_remote_binds_exact_completed_pair_and_rejects_transport_timestamp(self):
        # Raw discovery supplying an extra completed key must be refused.
        io = Inputs()
        io.result["completed"] = io.now.copy()
        reader = self.reader(io)
        reader.approved()
        self.refused(reader.remote)
        self.refused(reader.remote)
        self.assertEqual(len(io.requests), 1)

        # Direct remote() returns exact 4-key map with fresh list copy decoupled from source stamp and refs.
        io = Inputs()
        reader = self.reader(io)
        reader.approved()
        got = reader.remote()
        expected = dict(rc=0, out=io.result["out"], err=b"", completed=io.now.copy())
        self.assertEqual(got, expected)
        self.assertIs(type(got), dict)
        self.assertIs(type(got["completed"]), list)
        self.assertEqual(got["completed"][1], io.source.live["census_ctx"]["bounds_ns"][0])
        io.now[0] += 777
        io.now[1] += 777
        io.result["out"] = b"mutated"
        self.assertEqual(got, expected)

    def test_h3_seam_completion_order_against_census_and_final(self):
        # Seam ordering probes (1 ns overlap, ordinary overlap, post-final mono, post-final wall).
        for label, delta in (
            ("1ns_overlap", (f.NS + 1, f.NS + 1)),
            ("ordinary_overlap", (2 * f.NS, 2 * f.NS)),
            ("after_final_mono", (6 * f.NS, 6 * f.NS)),
            ("after_final_wall", (5 * f.NS, f.NS)),
        ):
            with self.subTest(case=label):
                io = Inputs()
                # Shift remaining delta on top of Inputs.discover's +1s advance.
                io.during = lambda d=delta: io.now.__setitem__(0, io.now[0] + d[0] - f.NS) or io.now.__setitem__(
                    1, io.now[1] + d[1] - f.NS
                )
                self.assertIsNone(self.join(io))
                self.assertEqual(len(io.requests), 1)
                # The local call supplies the bounds being compared. This is the
                # same refusal point as LockedAdmission's overlap check.
                self.assertEqual(io.source.events, ["local"])
                self.assertEqual(io.source.written, [])

    def test_refusal_does_not_carry_an_ambient_private_exception(self):
        reader = self.reader(Inputs())
        try:
            raise RuntimeError("caller detail")
        except RuntimeError:
            with self.assertRaisesRegex(ValueError, "^T17_CONTROL_UNBOUND$") as exc:
                reader.remote()
        self.assertIsNone(exc.exception.__context__)
        self.assertIsNone(exc.exception.__cause__)

    def test_canonical_caseless_nfd_and_suffix_collisions(self):
        # Positive control: single valid NFC non-ASCII path without alias passes.
        io = Inputs()
        nfc = "/Fixture/caf\u00e9"
        io.files[nfc] = b"nfc ok"
        io.expected[nfc] = r.sha(b"nfc ok")
        self.assertIsNotNone(self.reader(io).approved())

        # Case-variant suffix duplicates in another directory must be refused.
        for alias in ("/Other/scripts/T17_CONTROL.PY", "/Other/Scripts/t17_control.py",
                      "/Other/scripts/T17_INTAKE.PY", "/Other/GIT-REMOTE-HTTPS"):
            with self.subTest(suffix_alias=alias):
                io = Inputs()
                io.files[alias] = b"other"
                io.expected[alias] = r.sha(b"other")
                self.refused(self.reader(io).approved)

        # NFC vs NFD and canonical caseless U+0345 collisions (including enclosing dir) must be refused.
        for left, right in (
            ("/Fixture/caf\u00e9", "/Fixture/cafe\u0301"),
            ("/Inst/\u03ac\u0345", "/Inst/\u03b1\u0345\u0301"),
            ("/Inst/\u03ac\u0345", "/Inst/\u03b1\u0345\u0301/child"),
        ):
            with self.subTest(pair=(left, right)):
                io = Inputs()
                io.files[left] = b"left"
                io.expected[left] = r.sha(b"left")
                io.files[right] = b"right"
                io.expected[right] = r.sha(b"right")
                self.refused(self.reader(io).approved)
