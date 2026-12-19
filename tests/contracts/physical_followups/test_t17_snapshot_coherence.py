"""Resealed S0 environment snapshots must stay derivable from the pinned collector.

Synthetic records only. Every case refreshes the inner and outer digests, so a
refusal comes from the snapshot's own arithmetic and never from a stale hash.
The equations are those of joulewise/environment.py at the execution pin.
"""

import math
import unittest

from scripts import t17_terminal as terminal
from tests.contracts.physical_followups import test_t17_acceptance_v2 as v2
from tests.contracts.physical_followups import test_t17_terminal as f

PAGE = 16384
GIB = 2**30


def fallback_percent(pages, memsize, page=PAGE):
    """The pin's vm_stat fallback, in its original operation order."""
    return (pages * page / memsize) * 100.0


class Snapshot(unittest.TestCase):
    def verdict(self, fixture, edit, accepted):
        c, files, snap = fixture()
        edit(snap, files)
        v2.resealed(c, files).check(self, terminal.clean, accepted)

    def memory(self, fixture, free, accepted, **counters):
        def edit(snap, _files):
            snap["memory"].update(counters)
            snap.update(memory_free_percent=free, memory_pressure_percent=100.0 - free)
        self.verdict(fixture, edit, accepted)


class DirectMemory(Snapshot):
    """memory_pressure -Q succeeded. Its percentage is an unsigned decimal."""

    def test_unsigned_percentage(self):
        for free, accepted in ((75.0, True), (0.0, True), (-0.0, False), (-1.0, False),
                               (-50.0, False), (-5e-324, False)):
            with self.subTest(free=free):
                self.memory(v2.snapshot_fixture, free, accepted)

    def test_page_counters_remain_an_independent_probe(self):
        # vm_stat counters come from a second command. No join is derivable.
        for pages in (0, 1, 10, 786432):
            with self.subTest(pages=pages):
                self.memory(v2.snapshot_fixture, 75.0, True, pages_free=pages)


class FallbackMemory(Snapshot):
    """memory_pressure failed. Free bytes are divided by one hw.memsize integer."""

    def test_possible_memory_sizes(self):
        for pages, memsize in ((786432, 16 * GIB), (786432, 18 * GIB), (1, 16 * GIB),
                               (123457, 24 * GIB), (786432, 786432 * PAGE),
                               (786432, 2**64 - 1), (0, 16 * GIB)):
            with self.subTest(pages=pages, memsize=memsize):
                self.memory(v2.vm_fallback, fallback_percent(pages, memsize), True, pages_free=pages)

    def test_zero_free_bytes_give_exactly_zero(self):
        self.memory(v2.vm_fallback, 0.0, True, pages_free=0)
        for free in (75.0, 5e-324, -0.0):
            with self.subTest(free=free):
                self.memory(v2.vm_fallback, free, False, pages_free=0)

    def test_free_bytes_cannot_give_zero_or_a_negative_share(self):
        for free in (0.0, -0.0, -75.0):
            with self.subTest(free=free):
                self.memory(v2.vm_fallback, free, False, pages_free=786432)

    def test_no_integer_memory_size_reproduces_the_share(self):
        exact = fallback_percent(786432, 16 * GIB)
        self.assertEqual(exact, 75.0)
        for free in (math.nextafter(exact, math.inf), math.nextafter(exact, -math.inf), 75.5, 33.3):
            with self.subTest(free=free):
                self.memory(v2.vm_fallback, free, False, pages_free=786432)
        # One free page cannot be three quarters of any whole number of bytes.
        self.memory(v2.vm_fallback, 75.0, False, pages_free=1)

    def test_memory_size_is_a_positive_64_bit_quantity(self):
        # 2**64 itself rounds to the same quotient as 2**64 - 1.
        for memsize in (2**65, 2**80):
            with self.subTest(memsize=memsize):
                self.memory(v2.vm_fallback, fallback_percent(786432, memsize), False, pages_free=786432)


class Uptime(Snapshot):
    """max(0.0, time.time() - boot_time_s), read inside the preflight step."""

    def edges(self):
        _, files, snap = v2.snapshot_fixture()
        step = files[f.RECEIPT]["steps"][f.step_index(files, "environment_preflight")]
        return snap["boot_time_s"], step["started"]["epoch_s"], step["ended"]["epoch_s"]

    def uptime(self, value, accepted, boot=None):
        def edit(snap, _files):
            snap["uptime_s"] = value
            if boot is not None:
                snap["boot_time_s"] = boot
        self.verdict(v2.snapshot_fixture, edit, accepted)

    def test_fixture_is_inside_its_step(self):
        boot, start, end = self.edges()
        _, _, snap = v2.snapshot_fixture()
        self.assertTrue(start - boot < snap["uptime_s"] < end - boot)

    def test_step_edges_inclusive(self):
        boot, start, end = self.edges()
        for value, accepted in ((start - boot, True), (end - boot, True),
                                (math.nextafter(start - boot, -math.inf), False),
                                (math.nextafter(end - boot, math.inf), False)):
            with self.subTest(value=value):
                self.uptime(value, accepted)

    def test_uptime_unrelated_to_the_recorded_boot(self):
        for value in (0.0, 1.0, 8e12):
            with self.subTest(value=value):
                self.uptime(value, False)

    def test_boot_second_after_the_step_clamps_to_zero(self):
        _, _, end = self.edges()
        later = int(end) + 1
        self.uptime(0.0, True, boot=later)
        self.uptime(0.0, True, boot=9_999_999_999)
        for value in (5e-324, 1.0, 60_339.125):
            with self.subTest(value=value):
                self.uptime(value, False, boot=later)

    def test_boot_second_inside_the_step(self):
        boot, start, end = self.edges()
        inside = int(start) + 1
        self.assertTrue(start < inside <= end)
        self.uptime(0.0, True, boot=inside)
        self.uptime(end - inside, True, boot=inside)
        self.uptime(math.nextafter(end - inside, math.inf), False, boot=inside)

    def test_parse_failure_after_assignment_needs_an_unconvertible_integer(self):
        def failed(boot, reason):
            def edit(snap, _files):
                snap.update(boot_time_s=boot, uptime_s=None)
                snap["errors"]["sysctl_kern_boottime"] = reason
            return edit
        huge = 10**400
        with self.assertRaises(OverflowError):
            1_797_678_339.25 - huge
        self.verdict(v2.snapshot_fixture, failed(None, "parse"), True)
        self.verdict(v2.snapshot_fixture, failed(None, "timeout"), True)
        self.verdict(v2.snapshot_fixture, failed(huge, "parse"), True)
        self.verdict(v2.snapshot_fixture, failed(huge, "timeout"), False)
        for boot in (0, 5, 1_797_618_000, 2**1023):
            with self.subTest(boot=boot):
                self.verdict(v2.snapshot_fixture, failed(boot, "parse"), False)

    def test_success_needs_a_convertible_boot_second(self):
        self.uptime(0.0, False, boot=10**400)


class PowerSource(Snapshot):
    """Only a successful pmset -g batt parse can record the required AC source."""

    def test_no_battery_probe_error_beside_ac_power(self):
        for reason in ("parse", "timeout", "failed", "not_found", "returncode_1"):
            with self.subTest(reason=reason):
                def edit(snap, _files):
                    snap.update(battery_percent=None, battery_state=None)
                    snap["errors"]["pmset_batt"] = reason
                self.verdict(v2.snapshot_fixture, edit, False)

    def test_source_without_a_percentage_is_still_a_successful_parse(self):
        def edit(snap, _files):
            snap.update(battery_percent=None, battery_state=None)
        self.verdict(v2.snapshot_fixture, edit, True)


class Preserved(Snapshot):
    """Partial and optional probe outcomes that the pin can still produce."""

    def test_existing_profiles(self):
        for fixture in (v2.snapshot_fixture, v2.optional_errors, v2.vm_fallback, v2.partial_errors):
            with self.subTest(fixture=fixture.__name__):
                self.verdict(fixture, lambda snap, files: None, True)

    def test_direct_probe_with_failed_counters(self):
        def edit(snap, _files):
            snap["memory"].update(dict.fromkeys(
                k for k in snap["memory"] if k != "swap_usage"))
            snap["errors"]["vm_stat"] = "parse"
        self.verdict(v2.snapshot_fixture, edit, True)


if __name__ == "__main__":
    unittest.main()
