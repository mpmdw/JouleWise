"""In-memory T17 control boundaries. No host, clock or network access."""

from hashlib import sha256
import unittest
from unittest.mock import patch

from scripts import t17_control, t17_intake
from tests.contracts.physical_followups.test_t17_control import Inputs


class ControlEdges(unittest.TestCase):
    def check_admission(self, io, *, accept, contacts, remote_cancel=None):
        reader = t17_control.Control(io)
        source = io.source

        def remote():
            if remote_cancel is not None:
                io.cancelled = remote_cancel
            return reader.remote()

        source.approved, source.remote = reader.approved, remote
        result = t17_intake.admit(source.release, source, source.verified)
        self.assertEqual((result is not None, len(io.requests), len(source.written)),
                         (accept, contacts, int(accept)))
        self.assertEqual(source.events, ["local", "seal"] if accept else [])

    def test_first_cancellation_check_spends_the_same_deadline(self):
        limit = 500_000_000
        for axes in ((0,), (1,), (0, 1)):
            for delay in (0, limit - 1, limit):
                with self.subTest(axes=axes, delay_ns=delay):
                    io = Inputs()
                    io.limit = limit
                    entry = io.now.copy()
                    first = True

                    def cancelled():
                        nonlocal first
                        if first:
                            first = False
                            for k in axes:
                                io.now[k] += delay
                        return False

                    def discover(argv, *, cwd, env, deadline_ns, wall_deadline_ns, cancelled):
                        io.requests.append((wall_deadline_ns, deadline_ns))
                        if cancelled() or io.now[0] >= wall_deadline_ns or io.now[1] >= deadline_ns:
                            raise TimeoutError
                        return io.result

                    io.cancelled, io.discover = cancelled, discover
                    accept = delay < limit
                    self.check_admission(io, accept=accept, contacts=int(accept))
                    self.assertFalse(first)
                    if accept:
                        self.assertEqual(io.requests, [tuple(t + io.limit for t in entry)])

    def test_next_read_cannot_repair_a_cleared_inventory(self):
        for group in ("files", "reviews"):
            for after_discovery in (False, True):
                for clear in (False, True):
                    with self.subTest(group=group, after=after_discovery, clear=clear):
                        io = Inputs()
                        retained = getattr(io, group)
                        original = retained.copy()
                        read = io.read
                        checked = False

                        def cancelled():
                            nonlocal checked
                            if not checked and bool(io.requests) == after_discovery:
                                checked = True
                                if clear:
                                    retained.clear()
                            return False

                        def refresh():
                            retained.update(original)
                            return read()

                        io.read = refresh
                        self.check_admission(io, accept=not clear, contacts=int(after_discovery or not clear),
                                             remote_cancel=cancelled)
                        self.assertTrue(checked)
                        if clear:
                            self.assertEqual(retained, {})

    def test_directory_spelling_is_consistent_even_for_different_leaves(self):
        for sibling, accept in (("/Pkg/café/two", True), ("/Pkg/other/two", True),
                                ("/pkg/café/two", False), ("/Pkg/cafe\u0301/two", False)):
            with self.subTest(sibling=ascii(sibling)):
                io = Inputs()
                for path in ("/Pkg/café/one", sibling):
                    io.files[path] = path.encode()
                    io.expected[path] = sha256(io.files[path]).hexdigest()
                self.check_admission(io, accept=accept, contacts=int(accept))

    def test_public_refusal_hides_callback_errors_and_spends_the_reader(self):
        for method, hooks in (("approved", ("stamp", "lead", "read", "cancelled")),
                              ("remote", ("stamp", "read", "cancelled", "discover"))):
            for hook in hooks:
                for error in (TimeoutError, SystemExit, KeyboardInterrupt, GeneratorExit, BaseException):
                    with self.subTest(method=method, hook=hook, error=error.__name__):
                        io = Inputs()
                        reader = t17_control.Control(io)
                        if method == "remote":
                            reader.approved()
                        with patch.object(io, hook, side_effect=error("fixture detail")) as fault:
                            # Contain synthetic interrupts even if the public method leaks them.
                            with self.assertRaises(BaseException) as caught:
                                getattr(reader, method)()
                            fault.assert_called_once()
                        for retry in (reader.approved, reader.remote):
                            with self.assertRaisesRegex(ValueError, "^T17_CONTROL_UNBOUND$"):
                                retry()
                        self.assertEqual(io.requests, [])
                        self.assertIs(type(caught.exception), ValueError)
                        self.assertEqual(caught.exception.args, ("T17_CONTROL_UNBOUND",))
                        self.assertIsNone(caught.exception.__cause__)
                        self.assertIsNone(caught.exception.__context__)
