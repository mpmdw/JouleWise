"""Reader cleanup, EOF close, malformed-event retirement and container defenses.

Purely synthetic inputs built from test_followup_archive.Packet. No disk, Git,
network, mount, hardware or real custody access.
"""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
import gc
import io
import sys
import unittest

from joulewise.followup_archive import ArchiveByteAccount, verify_references
from tests.contracts.physical_followups import test_followup_archive as arc


class _TrackingClosableIterator:
    """Custom closable iterator (wrapper IS iterator) tracking iteration and close."""

    def __init__(self, items, *, fail_on_next=None, fail_on_close=None):
        self._items = list(items)
        self._index = 0
        self._fail_on_next = fail_on_next
        self._fail_on_close = fail_on_close
        self.iter_calls = 0
        self.next_calls = 0
        self.close_count = 0

    def __iter__(self):
        self.iter_calls += 1
        return self

    def __next__(self):
        self.next_calls += 1
        if self._index < len(self._items):
            item = self._items[self._index]
            self._items[self._index] = None  # transfer one-pass ownership on yield
            self._index += 1
            return item
        if self._fail_on_next is not None:
            raise self._fail_on_next
        raise StopIteration

    def close(self):
        self.close_count += 1
        if self._fail_on_close is not None:
            raise self._fail_on_close


class _SeparateIterableWrapper:
    """Non-closable iterable whose __iter__ returns a distinct closable iterator."""

    def __init__(self, items, *, fail_on_close=None):
        self._items = list(items)
        self._fail_on_close = fail_on_close
        self.iter_calls = 0
        self.iterator: _TrackingClosableIterator | None = None

    def __iter__(self):
        self.iter_calls += 1
        self.iterator = _TrackingClosableIterator(
            self._items, fail_on_close=self._fail_on_close
        )
        return self.iterator


class _ClosableWrapperDistinctIterator:
    """Closable iterable whose __iter__ returns a distinct closable iterator."""

    def __init__(self, items, *, wrapper_close_err=None, iter_close_err=None):
        self._items = list(items)
        self._wrapper_close_err = wrapper_close_err
        self._iter_close_err = iter_close_err
        self.close_count = 0
        self.iterator: _TrackingClosableIterator | None = None

    def __iter__(self):
        self.iterator = _TrackingClosableIterator(
            self._items, fail_on_close=self._iter_close_err
        )
        return self.iterator

    def close(self):
        self.close_count += 1
        if self._wrapper_close_err is not None:
            raise self._wrapper_close_err


class _ReadOnlyMapping(Mapping):
    def __init__(self, data):
        self._data = dict(data)

    def __getitem__(self, key):
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)


class _TupleSubclass(tuple):
    pass


class _ListSubclass(list):
    pass


class _StrSubclass(str):
    pass


def _primed_faulty_generator(tag: str, items=(), *, exc_factory=OSError):
    """Return an already-started generator whose cleanup raises private text."""
    state = {"closed": False, "yielded_after_prime": 0}

    def gen():
        try:
            yield "PRIMED"
            for item in items:
                state["yielded_after_prime"] += 1
                yield item
        finally:
            state["closed"] = True
            raise exc_factory(f"private-cleanup-secret-{tag}")

    it = gen()
    assert next(it) == "PRIMED"
    return it, state


class _ReaderTestBase(unittest.TestCase):
    """Shared immutable synthetic Packet inputs; no repeated Packet builds."""

    @classmethod
    def setUpClass(cls):
        cls.packet = arc.Packet()
        cls.base_inputs = cls.packet.inputs()
        cls.loose = cls.packet.loose
        cls.packed = cls.packet.packed
        cls.packed_events = tuple(cls.packet.streams[cls.packed])
        cls.loose_events = tuple(cls.packet.streams[cls.loose])
        _, cls.sample_path, cls.sample_size, sample_chunks = cls.packed_events[0]
        cls.sample_raw = b"".join(sample_chunks)

    def _inputs(self, **overrides):
        return {**self.base_inputs, **overrides}

    def _refuse_quiet(self, expected_code: str, **overrides):
        hook_before = sys.unraisablehook
        out, err = io.StringIO(), io.StringIO()
        raised = False
        actual_args = None
        actual_cause = None
        actual_context = None
        with redirect_stdout(out), redirect_stderr(err):
            try:
                verify_references(**self._inputs(**overrides))
            except ValueError as exc:
                raised = True
                actual_args = exc.args
                actual_cause = exc.__cause__
                actual_context = exc.__context__
                exc.__traceback__ = None
            if (
                type(overrides.get("streams")) is dict
                and overrides["streams"] is not self.base_inputs["streams"]
            ):
                overrides["streams"].clear()
            overrides.clear()
            gc.collect()
        self.assertTrue(raised, f"expected ValueError({expected_code!r}), but call succeeded")
        self.assertIs(sys.unraisablehook, hook_before)
        self.assertEqual(actual_args, (expected_code,))
        self.assertIsNone(actual_cause)
        self.assertIsNone(actual_context)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "", f"Leaked stderr: {err.getvalue()!r}")


class TestArchiveReaderControls(_ReaderTestBase):
    """Discriminatory positive controls (pass on 64768365b and must stay green)."""

    def test_control_single_use_generators_succeed_once_then_refuse_exhausted(self):
        def make_streams():
            return {
                route: (
                    (ev[0], ev[1], ev[2], (c for c in ev[3]))
                    if ev[0] == "member"
                    else ev
                    for ev in events
                )
                for route, events in self.packet.streams.items()
            }

        streams = make_streams()
        account = verify_references(**self._inputs(streams=streams))
        self.assertIs(type(account), ArchiveByteAccount)
        self.assertEqual(account.authority, "unresolved")
        self.assertEqual(account.members, 1035)
        self._refuse_quiet("archive_unavailable", streams=streams)

    def test_control_bare_member_body_containers_and_started_4tuple_cleanup(self):
        # Bare containers in member chunks refuse with archive_input.
        for bad_chunks in ("abc", b"abc", bytearray(b"abc"), memoryview(b"abc"), {"k": b"v"}):
            with self.subTest(chunks_type=type(bad_chunks).__name__):
                bad_packed = [("member", self.sample_path, 3, bad_chunks), *self.packed_events[1:]]
                self._refuse_quiet(
                    "archive_input",
                    streams={self.packed: bad_packed, self.loose: self.loose_events},
                )

        # Valid 4-tuple member with bad path closes started faulty body quietly.
        body_gen, body_state = _primed_faulty_generator("ctrl-4tuple")
        untouched_body = _TrackingClosableIterator((self.sample_raw,))
        packed_seq = [
            ("member", "../escape", self.sample_size, body_gen),
            ("member", self.sample_path, self.sample_size, untouched_body),
            *self.packed_events[1:],
        ]
        self._refuse_quiet(
            "archive_reference",
            streams={self.packed: packed_seq, self.loose: self.loose_events},
        )
        self.assertTrue(body_state["closed"])
        self.assertEqual(body_state["yielded_after_prime"], 0)
        self.assertEqual((untouched_body.iter_calls, untouched_body.next_calls), (0, 0))

    def test_control_unstarted_generators_never_entered_on_pre_stream_refusal(self):
        entered = []

        def lazy_reader(tag: str):
            entered.append(tag)
            raise AssertionError(f"must not enter {tag}")
            yield

        bad_expected = (arc.H(b"wrong-roster-pin"),) + self.base_inputs["expected_sha256"][1:]
        self._refuse_quiet(
            "archive_reference",
            expected_sha256=bad_expected,
            streams={self.loose: lazy_reader("loose"), self.packed: lazy_reader("packed")},
        )
        self._refuse_quiet(
            "archive_budget",
            max_metadata=10,
            streams={self.loose: lazy_reader("loose2"), self.packed: lazy_reader("packed2")},
        )
        self.assertEqual(entered, [])

    def test_control_least_inspection_non_exact_events_do_not_touch_slot3(self):
        cases = (
            ("tuple_subclass", _TupleSubclass(("member", self.sample_path, self.sample_size, None))),
            ("list_subclass", _ListSubclass(["member", self.sample_path, self.sample_size, None])),
            ("str_subclass_tag", (_StrSubclass("member"), self.sample_path, self.sample_size, None)),
            ("non_member_tag", ("other", self.sample_path, self.sample_size, None)),
            ("end_event_slot3", ("end", "loose", self.packed_events[-1][2], None)),
            ("short_tuple", ("member", self.sample_path, self.sample_size)),
            ("short_list", ["member", self.sample_path, self.sample_size]),
        )
        for label, template in cases:
            with self.subTest(case=label):
                sentinel = _TrackingClosableIterator((self.sample_raw,))
                if len(template) >= 4:
                    if isinstance(template, _TupleSubclass):
                        ev = _TupleSubclass((*template[:3], sentinel))
                    elif isinstance(template, _ListSubclass):
                        ev = _ListSubclass([*template[:3], sentinel])
                    else:
                        ev = (*template[:3], sentinel)
                else:
                    ev = template
                self._refuse_quiet(
                    "archive_input",
                    streams={self.packed: [ev], self.loose: self.loose_events},
                )
                self.assertEqual(
                    (sentinel.iter_calls, sentinel.next_calls, sentinel.close_count),
                    (0, 0, 0),
                )


class TestArchiveReaderContract(_ReaderTestBase):
    """Failing contract tests for reader cleanup, EOF close, and route defenses."""

    def test_sparse_route_table_refuses_before_comparing_invalid_keys(self):
        class Text(str):
            ready = False

            def __hash__(self):
                return 1

            def __eq__(self, other):
                if self.ready:
                    raise AssertionError("unexpected key comparison")
                return self is other

        streams = {str(i): () for i in range(168)}
        left, right = Text("left"), Text("right")
        readers = [_TrackingClosableIterator(()) for _ in range(2)]
        streams[left], streams[right] = readers
        for i in range(100):
            del streams[str(i)]
        left.ready = right.ready = True
        self._refuse_quiet("archive_input", streams=streams)
        for reader in readers:
            self.assertEqual((reader.iter_calls, reader.close_count), (0, 1))

    def test_declared_close_is_not_optional_on_lookup_error(self):
        class Reader(_TrackingClosableIterator):
            lookups = 0

            @property
            def close(self):
                self.lookups += 1
                raise AttributeError("private-close")

        for role in ("route", "body"):
            with self.subTest(role=role):
                reader = Reader(self.packed_events if role == "route" else [self.sample_raw])
                route = reader if role == "route" else [
                    (*self.packed_events[0][:3], reader), *self.packed_events[1:],
                ]
                other = _TrackingClosableIterator(self.loose_events)
                self._refuse_quiet("archive_unavailable", streams={self.packed: route, self.loose: other})
                self.assertEqual(reader.lookups, 1)
                self.assertEqual((other.iter_calls, other.close_count), (0, 1))

    def test_distinct_iterators_are_validated_before_the_first_element(self):
        class Keys(_TrackingClosableIterator, Mapping):
            def __len__(self):
                return len(self._items)

            def __getitem__(self, key):
                return None

        class Source(_TrackingClosableIterator):
            def __iter__(self):
                return inner

        for role in ("route", "body"):
            with self.subTest(role=role):
                inner = Keys(self.packed_events if role == "route" else [self.sample_raw])
                outer = Source([])
                route = outer if role == "route" else [
                    (*self.packed_events[0][:3], outer), *self.packed_events[1:],
                ]
                self._refuse_quiet("archive_input", streams={self.packed: route, self.loose: self.loose_events})
                self.assertEqual((inner.next_calls, inner.close_count, outer.close_count), (0, 1, 1))

    def test_reject_views_and_unordered_readers(self):
        for route in (dict.fromkeys(self.packed_events).keys(),
                      dict(enumerate(self.packed_events)).values()):
            with self.subTest(kind=type(route).__name__):
                self._refuse_quiet("archive_input", streams={self.packed: route, self.loose: self.loose_events})
        route = [(*self.packed_events[0][:3], {self.sample_raw}), *self.packed_events[1:]]
        self._refuse_quiet("archive_input", streams={self.packed: route, self.loose: self.loose_events})

    def test_retired_identities_cannot_be_transferred_again(self):
        class Wrapper(_TrackingClosableIterator):
            def __iter__(self):
                return held

        for variant in ("body", "acquired-body", "route", "route-as-body", "bad-path"):
            with self.subTest(variant=variant):
                route_first = variant.startswith("route")
                held = _TrackingClosableIterator(self.packed_events if route_first else [self.sample_raw])
                first, second = Wrapper([]), Wrapper([])
                packed, loose = list(self.packed_events), list(self.loose_events)
                if route_first:
                    packed = first
                    if variant == "route":
                        loose = second
                    else:
                        loose[0] = (*loose[0][:3], held)
                else:
                    # Equivalent payloads via independent routes are fine. A
                    # second use of the same reader has no independent EOF.
                    packed[0] = (*packed[0][:3], first if variant == "acquired-body" else held)
                    i = next(i for i, event in enumerate(loose) if event[1] == "left/raw/powermetrics.plist")
                    self.assertEqual(b"".join(loose[i][3]), self.sample_raw)
                    loose[i] = (*loose[i][:3], second if variant == "acquired-body" else held)
                    if variant == "bad-path":
                        loose[i] = ("member", "../bad", self.sample_size, held)
                self._refuse_quiet("archive_input", streams={self.packed: packed, self.loose: loose})
                self.assertEqual(held.close_count, 1)
                if variant in ("route", "acquired-body"):
                    self.assertEqual((first.close_count, second.close_count), (1, 1))

    def test_body_identity_checks_allow_retired_objects_to_expire(self):
        import weakref

        seen = []

        def fresh():
            for event in self.loose_events:
                if event[0] == "end":
                    yield event
                    continue
                body = _TrackingClosableIterator(event[3])
                seen.append(weakref.ref(body))
                yield (*event[:3], body)
                if len(seen) == 12:
                    gc.collect()
                    self.assertIsNone(seen[0]())

        result = verify_references(**self._inputs(streams={self.packed: self.packed_events, self.loose: fresh()}))
        self.assertEqual(result.members, 1035)

    def test_first_close_lookup_fault_is_terminal(self):
        class Reader(_TrackingClosableIterator):
            lookups = 0

            @property
            def close(self):
                self.lookups += 1
                if self.lookups == 1:
                    raise OSError("private-close-lookup")
                return super().close

        reader = Reader(self.packed_events)
        other = _TrackingClosableIterator(self.loose_events)
        self._refuse_quiet("archive_unavailable", streams={self.packed: reader, self.loose: other})
        self.assertEqual(reader.lookups, 1)
        self.assertEqual((other.iter_calls, other.close_count), (0, 1))

    def test_reader_type_check_failure_never_leaks_private_text(self):
        class Reader(_TrackingClosableIterator):
            @property
            def __class__(self):
                raise OSError("private-reader-type")

        for role in ("route", "body"):
            with self.subTest(role=role):
                reader = Reader(self.packed_events if role == "route" else (self.sample_raw,))
                other = _TrackingClosableIterator(self.loose_events)
                packed = reader if role == "route" else [
                    ("member", self.sample_path, self.sample_size, reader),
                    *self.packed_events[1:],
                ]
                self._refuse_quiet("archive_unavailable", streams={self.packed: packed, self.loose: other})
                self.assertEqual(reader.close_count, 1)
                self.assertEqual((other.iter_calls, other.close_count), (0, 1))

    def test_early_close_of_all_closable_event_readers_before_reads(self):
        bad_expected = (arc.H(b"wrong-pin"),) + self.base_inputs["expected_sha256"][1:]
        cases = (
            (
                "invalid_roster_count",
                "archive_input",
                dict(
                    sources=self.base_inputs["sources"][:4],
                    references=self.base_inputs["references"][:4],
                    expected_sha256=self.base_inputs["expected_sha256"][:4],
                ),
                "both",
            ),
            ("invalid_roster_pin", "archive_reference", dict(expected_sha256=bad_expected), "both"),
            ("metadata_budget", "archive_budget", dict(max_metadata=10), "both"),
            ("record_budget", "archive_budget", dict(max_records=10), "both"),
            ("invalid_limit_bool", "archive_input", dict(max_body_bytes=True), "both"),
            ("missing_route_key", "archive_unavailable", {}, "missing_packed"),
            ("extra_route_key", "archive_reference", {}, "extra_route"),
            ("bad_route_key_format", "archive_input", {}, "bad_key_format"),
        )
        for label, expected_code, extra_kw, stream_mode in cases:
            with self.subTest(case=label):
                loose_reader = _TrackingClosableIterator(
                    self.loose_events, fail_on_close=OSError(f"private-close-{label}-loose")
                )
                packed_state = None
                extra_reader = None
                if stream_mode == "both":
                    packed_gen, packed_state = _primed_faulty_generator(
                        f"{label}-packed", self.packed_events, exc_factory=BaseException
                    )
                    call_streams = {self.loose: loose_reader, self.packed: packed_gen}
                    del packed_gen
                elif stream_mode == "missing_packed":
                    call_streams = {self.loose: loose_reader}
                elif stream_mode == "extra_route":
                    packed_gen, packed_state = _primed_faulty_generator(
                        f"{label}-packed", self.packed_events, exc_factory=BaseException
                    )
                    extra_reader = _TrackingClosableIterator(
                        (), fail_on_close=OSError(f"private-close-{label}-extra")
                    )
                    call_streams = {
                        self.loose: loose_reader,
                        self.packed: packed_gen,
                        arc.H(b"unexpected-extra-route"): extra_reader,
                    }
                    del packed_gen
                elif stream_mode == "bad_key_format":
                    extra_reader = _TrackingClosableIterator(
                        (), fail_on_close=OSError(f"private-close-{label}-badkey")
                    )
                    call_streams = {
                        self.loose: loose_reader,
                        "not-a-valid-sha256-key": extra_reader,
                    }
                else:
                    raise AssertionError(stream_mode)

                self._refuse_quiet(expected_code, streams=call_streams, **extra_kw)
                self.assertEqual(loose_reader.close_count, 1)
                self.assertEqual((loose_reader.iter_calls, loose_reader.next_calls), (0, 0))
                if packed_state is not None:
                    self.assertTrue(packed_state["closed"])
                    self.assertEqual(packed_state["yielded_after_prime"], 0)
                if extra_reader is not None:
                    self.assertEqual(extra_reader.close_count, 1)
                    self.assertEqual((extra_reader.iter_calls, extra_reader.next_calls), (0, 0))

    def test_malformed_member_events_retire_transferred_body_without_double_close(self):
        shapes = (
            ("tuple_5_before_end", False, "archive_input", lambda b: ("member", self.sample_path, self.sample_size, b, "extra")),
            ("list_4_before_end", False, "archive_input", lambda b: ["member", self.sample_path, self.sample_size, b]),
            ("list_5_before_end", False, "archive_input", lambda b: ["member", self.sample_path, self.sample_size, b, "extra"]),
            ("tuple_5_after_end", True, "archive_unavailable", lambda b: ("member", self.sample_path, self.sample_size, b, "extra")),
            ("list_4_after_end", True, "archive_unavailable", lambda b: ["member", self.sample_path, self.sample_size, b]),
            ("list_5_after_end", True, "archive_unavailable", lambda b: ["member", self.sample_path, self.sample_size, b, "extra"]),
        )
        for label, after_end, expected_code, build_event in shapes:
            for body_kind in ("custom_iterator", "primed_generator"):
                with self.subTest(shape=label, body=body_kind):
                    body_tracker = None
                    body_state = None
                    if body_kind == "custom_iterator":
                        body_tracker = _TrackingClosableIterator(
                            (self.sample_raw,), fail_on_close=OSError(f"private-malformed-{label}")
                        )
                        malformed_ev = build_event(body_tracker)
                    else:
                        body_gen, body_state = _primed_faulty_generator(
                            f"malformed-{label}", (self.sample_raw,), exc_factory=BaseException
                        )
                        malformed_ev = build_event(body_gen)
                        del body_gen
                    untouched_next = _TrackingClosableIterator((self.sample_raw,))
                    if after_end:
                        events_list = [
                            *self.packed_events,
                            malformed_ev,
                            ("member", self.sample_path, self.sample_size, untouched_next),
                        ]
                    else:
                        events_list = [
                            malformed_ev,
                            ("member", self.sample_path, self.sample_size, untouched_next),
                            *self.packed_events[1:],
                        ]
                    del malformed_ev
                    packed_reader = _TrackingClosableIterator(
                        events_list, fail_on_close=OSError(f"private-stream-close-{label}")
                    )
                    del events_list
                    loose_reader = _TrackingClosableIterator(
                        self.loose_events, fail_on_close=OSError(f"private-loose-close-{label}")
                    )
                    try:
                        self._refuse_quiet(
                            expected_code,
                            streams={self.packed: packed_reader, self.loose: loose_reader},
                        )
                        if body_tracker is not None:
                            self.assertEqual(body_tracker.close_count, 1)
                            self.assertEqual((body_tracker.iter_calls, body_tracker.next_calls), (0, 0))
                        else:
                            assert body_state is not None
                            self.assertTrue(body_state["closed"])
                            self.assertEqual(body_state["yielded_after_prime"], 0)
                        self.assertEqual(packed_reader.close_count, 1)
                        self.assertEqual(loose_reader.close_count, 1)
                        self.assertEqual((loose_reader.iter_calls, loose_reader.next_calls), (0, 0))
                        self.assertEqual(
                            (untouched_next.iter_calls, untouched_next.next_calls, untouched_next.close_count),
                            (0, 0, 0),
                        )
                    finally:
                        packed_reader._items.clear()
                        with redirect_stderr(io.StringIO()):
                            gc.collect()

    def test_avoid_double_close_on_refusal_for_body_and_event_iterators(self):
        cases = (
            ("mid_body_mismatch", "archive_mismatch", self.sample_path, self.sample_size, (self.sample_raw[:-1] + b"X",), None, {}),
            ("mid_body_budget", "archive_budget", self.sample_path, self.sample_size - 1, (self.sample_raw[:2], self.sample_raw[2:]), None, dict(max_body_bytes=self.sample_size - 1)),
            ("mid_body_empty_chunk", "archive_input", self.sample_path, self.sample_size, (b"",), None, {}),
            ("mid_body_read_fault", "archive_unavailable", self.sample_path, self.sample_size, (self.sample_raw[:2],), OSError("private-read-fault"), {}),
            ("pre_iter_bad_path", "archive_reference", "../bad", self.sample_size, (self.sample_raw,), None, {}),
            ("pre_iter_bad_size_bool", "archive_input", self.sample_path, True, (self.sample_raw,), None, {}),
            ("pre_iter_budget_declared", "archive_budget", self.sample_path, self.sample_size, (self.sample_raw,), None, dict(max_body_bytes=0)),
        )
        for label, expected_code, path, size, chunks, next_err, extra_kw in cases:
            with self.subTest(case=label):
                body = _TrackingClosableIterator(
                    chunks, fail_on_next=next_err, fail_on_close=OSError(f"private-body-close-{label}")
                )
                untouched = _TrackingClosableIterator((self.sample_raw,))
                packed_reader = _TrackingClosableIterator(
                    [
                        ("member", path, size, body),
                        ("member", self.sample_path, self.sample_size, untouched),
                        *self.packed_events[1:],
                    ],
                    fail_on_close=OSError(f"private-packed-close-{label}"),
                )
                loose_reader = _TrackingClosableIterator(
                    self.loose_events, fail_on_close=BaseException(f"private-loose-close-{label}")
                )
                self._refuse_quiet(
                    expected_code,
                    streams={self.packed: packed_reader, self.loose: loose_reader},
                    **extra_kw,
                )
                self.assertEqual(body.close_count, 1)
                self.assertEqual(packed_reader.close_count, 1)
                self.assertEqual(loose_reader.close_count, 1)
                self.assertEqual((loose_reader.iter_calls, loose_reader.next_calls), (0, 0))
                self.assertEqual((untouched.iter_calls, untouched.next_calls, untouched.close_count), (0, 0, 0))

        # Separate iterable wrapper returning a distinct closable iterator on refusal.
        with self.subTest(case="separate_wrapper_distinct_iterator_refusal"):
            body_wrapper = _SeparateIterableWrapper(
                (self.sample_raw[:-1] + b"X",), fail_on_close=OSError("private-inner-body-close")
            )
            packed_wrapper = _ClosableWrapperDistinctIterator(
                [("member", self.sample_path, self.sample_size, body_wrapper), *self.packed_events[1:]],
                wrapper_close_err=OSError("private-outer-packed-close"),
                iter_close_err=OSError("private-inner-packed-close"),
            )
            loose_reader = _TrackingClosableIterator(self.loose_events)
            self._refuse_quiet(
                "archive_mismatch",
                streams={self.packed: packed_wrapper, self.loose: loose_reader},
            )
            self.assertIsNotNone(body_wrapper.iterator)
            self.assertEqual(body_wrapper.iterator.close_count, 1)
            self.assertIsNotNone(packed_wrapper.iterator)
            self.assertEqual(packed_wrapper.iterator.close_count, 1)
            self.assertEqual(packed_wrapper.close_count, 1)
            self.assertEqual(loose_reader.close_count, 1)

    def test_explicit_single_close_at_clean_eof_for_custom_iterators(self):
        # One single full pass verifying explicit single close on both self-iterators
        # and distinct iterators returned by wrappers.
        self_bodies: list[_TrackingClosableIterator] = []
        wrapped_bodies: list[_SeparateIterableWrapper] = []

        def wrap_events(events):
            wrapped = []
            for idx, ev in enumerate(events):
                if ev[0] != "member":
                    wrapped.append(ev)
                    continue
                if idx % 2 == 0:
                    body = _TrackingClosableIterator(ev[3])
                    self_bodies.append(body)
                else:
                    body = _SeparateIterableWrapper(ev[3])
                    wrapped_bodies.append(body)
                wrapped.append(("member", ev[1], ev[2], body))
            return wrapped

        packed_reader = _TrackingClosableIterator(wrap_events(self.packed_events))
        loose_wrapper = _SeparateIterableWrapper(wrap_events(self.loose_events))
        account = verify_references(
            **self._inputs(streams={self.packed: packed_reader, self.loose: loose_wrapper})
        )
        self.assertIs(type(account), ArchiveByteAccount)
        self.assertEqual(account.authority, "unresolved")
        self.assertEqual(account.members, 1035)
        self.assertEqual(packed_reader.close_count, 1)
        self.assertIsNotNone(loose_wrapper.iterator)
        self.assertEqual(loose_wrapper.iterator.close_count, 1)
        self.assertTrue(self_bodies)
        self.assertTrue(wrapped_bodies)
        self.assertTrue(all(b.close_count == 1 for b in self_bodies))
        self.assertTrue(all(w.iterator is not None and w.iterator.close_count == 1 for w in wrapped_bodies))

    def test_normal_eof_close_failure_refuses_archive_unavailable_without_publishing_or_double_close(self):
        # Body clean-EOF close failure (OSError and BaseException).
        for label, exc in (
            ("body_eof_oserror", OSError("private-body-eof-close")),
            ("body_eof_base_exception", BaseException("private-body-eof-cancel")),
        ):
            with self.subTest(case=label):
                failing_body = _TrackingClosableIterator(self.packed_events[0][3], fail_on_close=exc)
                untouched_body = _TrackingClosableIterator(self.packed_events[1][3])
                packed_reader = _TrackingClosableIterator(
                    [
                        ("member", self.sample_path, self.sample_size, failing_body),
                        ("member", self.packed_events[1][1], self.packed_events[1][2], untouched_body),
                        *self.packed_events[2:],
                    ],
                    fail_on_close=OSError("private-packed-cleanup"),
                )
                loose_reader = _TrackingClosableIterator(
                    self.loose_events, fail_on_close=OSError("private-loose-cleanup")
                )
                self._refuse_quiet(
                    "archive_unavailable",
                    streams={self.packed: packed_reader, self.loose: loose_reader},
                )
                self.assertEqual(failing_body.close_count, 1)
                self.assertEqual(packed_reader.close_count, 1)
                self.assertEqual(loose_reader.close_count, 1)
                self.assertEqual((loose_reader.iter_calls, loose_reader.next_calls), (0, 0))
                self.assertEqual((untouched_body.iter_calls, untouched_body.next_calls, untouched_body.close_count), (0, 0, 0))

        # Event stream clean-EOF close failure (OSError and BaseException).
        # Order packed (15 members) first so failure triggers immediately without reading loose (1020 members).
        for label, exc in (
            ("event_eof_oserror", OSError("private-event-eof-close")),
            ("event_eof_base_exception", BaseException("private-event-eof-cancel")),
        ):
            with self.subTest(case=label):
                packed_bodies = [_TrackingClosableIterator(ev[3]) for ev in self.packed_events if ev[0] == "member"]
                packed_seq = [
                    ("member", ev[1], ev[2], packed_bodies[i]) if ev[0] == "member" else ev
                    for i, ev in enumerate(self.packed_events)
                ]
                packed_reader = _TrackingClosableIterator(packed_seq, fail_on_close=exc)
                loose_reader = _TrackingClosableIterator(
                    self.loose_events, fail_on_close=OSError("private-loose-cleanup")
                )
                self._refuse_quiet(
                    "archive_unavailable",
                    streams={self.packed: packed_reader, self.loose: loose_reader},
                )
                self.assertEqual(packed_reader.close_count, 1)
                self.assertEqual(loose_reader.close_count, 1)
                self.assertEqual((loose_reader.iter_calls, loose_reader.next_calls), (0, 0))
                self.assertTrue(all(b.close_count == 1 for b in packed_bodies))

    def test_bare_containers_rejected_as_route_event_iterable_with_archive_input(self):
        bad_routes = (
            ("dict_populated_events", {ev: None for ev in self.packed_events}),
            ("dict_empty", {}),
            ("mapping_subclass", _ReadOnlyMapping({ev: None for ev in self.packed_events})),
            ("str_empty", ""),
            ("str_nonempty", "member"),
            ("bytes_empty", b""),
            ("bytes_nonempty", b"member"),
            ("bytearray_empty", bytearray()),
            ("memoryview_empty", memoryview(b"")),
        )
        for label, bad_stream in bad_routes:
            with self.subTest(route_value=label):
                loose_reader = _TrackingClosableIterator(
                    self.loose_events, fail_on_close=OSError(f"private-loose-close-{label}")
                )
                self._refuse_quiet(
                    "archive_input",
                    streams={self.packed: bad_stream, self.loose: loose_reader},
                )
                self.assertEqual(loose_reader.close_count, 1)
                self.assertEqual((loose_reader.iter_calls, loose_reader.next_calls), (0, 0))


if __name__ == "__main__":
    unittest.main()
