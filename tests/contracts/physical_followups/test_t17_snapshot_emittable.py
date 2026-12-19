"""A resealed S0 snapshot must be a value the pinned collector's own code can return.

Synthetic records only. Every case refreshes the inner and outer digests, so a
refusal comes from the snapshot's content and never from a stale hash. Each
rule restates one expression of joulewise/environment.py at the execution pin;
none is a host range or a measurement threshold.
"""

import math
import unittest

from scripts import t17_terminal as terminal
from tests.contracts.physical_followups import test_t17_acceptance_v2 as v2
from tests.contracts.physical_followups import test_t17_terminal as f

PAGE = 16384
NS = 1_000_000_000.0


class Snapshot(unittest.TestCase):
    def verdict(self, fixture, edit, accepted):
        c, files, snap = fixture()
        edit(snap, files)
        v2.resealed(c, files).check(self, terminal.clean, accepted)

    def field(self, path, value, accepted, fixture=v2.snapshot_fixture):
        def edit(snap, _files):
            target = snap
            for name in path[:-1]:
                target = target[name]
            target[path[-1]] = value
        with self.subTest(path=".".join(path), value=value, accepted=accepted):
            self.verdict(fixture, edit, accepted)

    def table(self, path, good, bad):
        for value in good:
            self.field(path, value, True)
        for value in bad:
            self.field(path, value, False)


class SignedZero(Snapshot):
    """No expression of the pin yields -0.0, and JSON keeps the sign."""

    def test_uptime_clamp_is_positive_zero(self):
        # max(0.0, time.time() - boot_time_s) returns its first argument.
        _, files, _ = v2.snapshot_fixture()
        step = files[f.RECEIPT]["steps"][f.step_index(files, "environment_preflight")]
        later = int(step["ended"]["epoch_s"]) + 1
        for value, accepted in ((0.0, True), (-0.0, False)):
            def edit(snap, _files, value=value):
                snap.update(boot_time_s=later, uptime_s=value)
            with self.subTest(value=value):
                self.verdict(v2.snapshot_fixture, edit, accepted)

    def test_idle_time_is_an_unsigned_count(self):
        self.table(("hid_idle_s",), (0.0,), (-0.0,))

    def test_load_averages_are_unsigned_decimals(self):
        for name in ("load_average_1m", "load_average_5m", "load_average_15m"):
            self.table((name,), (0.0,), (-0.0,))

    def pressure(self, fixture, value, accepted, **counters):
        def edit(snap, _files):
            snap["memory"].update(counters)
            snap.update(memory_free_percent=100.0, memory_pressure_percent=value)
        with self.subTest(fixture=fixture.__name__, value=value):
            self.verdict(fixture, edit, accepted)

    def test_pressure_of_a_fully_free_direct_reading(self):
        # 100.0 - 100.0
        self.pressure(v2.snapshot_fixture, 0.0, True)
        self.pressure(v2.snapshot_fixture, -0.0, False)

    def test_pressure_of_a_fully_free_fallback_reading(self):
        # (786432 * 16384 / 12884901888) * 100.0 is exactly 100.0
        self.assertEqual((786432 * PAGE / (786432 * PAGE)) * 100.0, 100.0)
        self.pressure(v2.vm_fallback, 0.0, True, pages_free=786432)
        self.pressure(v2.vm_fallback, -0.0, False, pages_free=786432)


class IdleNanoseconds(Snapshot):
    """hid_idle_s is int(HIDIdleTime) / 1_000_000_000.0."""

    def test_quotients_of_whole_counts(self):
        counts = (0, 1, 2, 3, 10**8, 320 * 10**9, 12_345_678_901_234, 2**63, 2**64 - 1, 10**30)
        self.table(("hid_idle_s",), [n / NS for n in counts], ())

    def test_values_between_two_counts(self):
        one = 1 / NS
        between = (5e-324, 5e-10, math.nextafter(one, 0.0), math.nextafter(one, 1.0), 1.5e-9,
                   math.nextafter(320.0, math.inf), math.nextafter(320.0, 0.0))
        for value in between:
            self.assertTrue(all(n / NS != value for n in range(4)) and
                            all(n / NS != value for n in range(320 * 10**9 - 2, 320 * 10**9 + 3)))
        self.table(("hid_idle_s",), (), between)

    def test_idle_below_a_nonzero_delay_still_passes(self):
        def edit(snap, _files):
            snap.update(screensaver_delay_s=1200, hid_idle_s=1199_999_999_999 / NS)
        self.verdict(v2.snapshot_fixture, edit, True)


class Captures(Snapshot):
    """Strings are regular-expression groups or lines, most of them stripped."""

    def test_cpu_brand_is_a_stripped_non_empty_line(self):
        # [line.strip() for line in text.splitlines() if line.strip()][2]
        self.table(("cpu_brand",), ("Apple M3 Max", "é", "a\tb", "a:b"),
                   ("", " x", "x ", "\tx", "x\n", "a\nb", "a\rb", "a\u2028b", "\u00a0"))

    def test_product_name_is_a_stripped_line_or_absent(self):
        # line.split(":", 1)[1].strip(), or no ProductName line beside another field
        self.table(("product_name",), (None, "", "macOS", "mac: OS"),
                   (" macOS", "macOS\t", "mac\rOS", "mac\nOS", "\n"))

    def test_battery_state_is_a_stripped_group_without_semicolon(self):
        # re.search(r"\d+%;\s*([^;]+);").group(1).strip()
        self.table(("battery_state",), (None, "", "charging", "finishing charge", "a\nb"),
                   (";", "a;b", " charged", "charged ", "charged\n"))

    def test_screensaver_module_is_a_stripped_group(self):
        # re.search(r"moduleName\s*=\s*[\"']?([^;\n\"']+)").group(1).strip()
        self.table(("screensaver_module",), (None, "", "Flurry", "a b", "a\tb"),
                   ("a;b", "a\nb", 'a"b', "a'b", " a", "a ", "\t"))

    def test_adapter_description_is_a_non_empty_quoted_group(self):
        # re.search(r'"Description"\s*=\s*"([^"]+)"').group(1), not stripped
        self.table(("power", "adapter_description"), (None, "pd charger", " ", " a ", "Câble\n"),
                   ("", '"', 'a"b'))

    def test_swap_total_and_used_are_non_empty_groups_without_a_space(self):
        # ([^ ]+)
        for name in ("total", "used"):
            self.table(("memory", "swap_usage", name), ("1024.00M", "0.00M", "x\ty"),
                       ("", " ", "1 M", " 1M", "1M "))

    def test_swap_free_is_a_stripped_group_without_a_space(self):
        # ([^ ]+) then .strip()
        self.table(("memory", "swap_usage", "free"), ("", "1M", "x\ty"),
                   (" ", "1 M", " 1M", "1M ", "\t1M", "1M\n"))


class AssertionsProbe(Snapshot):
    """_parse_pmset_assertions has no failing path, and a missing line is no error."""

    def reason(self, reason, prevented, accepted):
        def edit(snap, _files):
            snap["display_sleep_prevented"] = prevented
            if reason is None:
                snap["errors"].pop("pmset_assertions", None)
            else:
                snap["errors"]["pmset_assertions"] = reason
        with self.subTest(reason=reason, prevented=prevented):
            self.verdict(v2.snapshot_fixture, edit, accepted)

    def test_command_failures_leave_the_field_unset(self):
        for reason in ("not_found", "timeout", "failed", "returncode_1", "returncode_-9"):
            self.reason(reason, None, True)
            self.reason(reason, False, False)

    def test_the_parser_cannot_fail(self):
        self.reason("parse", None, False)
        self.reason("parse", True, False)

    def test_a_missing_line_is_a_value_free_success(self):
        for prevented in (None, False, True):
            self.reason(None, prevented, True)


class Preserved(Snapshot):
    """Collections the pin can return, including its exceptional outcomes, still pass."""

    def test_existing_profiles(self):
        for fixture in (v2.snapshot_fixture, v2.optional_errors, v2.vm_fallback, v2.partial_errors):
            with self.subTest(fixture=fixture.__name__):
                self.verdict(fixture, lambda snap, files: None, True)

    def test_battery_details_are_each_optional(self):
        def only_external(snap, _files):
            snap["power"].update(adapter_watts=None, adapter_description=None,
                                 is_charging=None, fully_charged=None)
        def source_only(snap, _files):
            snap.update(battery_percent=None, battery_state=None)
        def percent_only(snap, _files):
            snap.update(battery_percent=0, battery_state=None)
        for edit in (only_external, source_only, percent_only):
            with self.subTest(edit=edit.__name__):
                self.verdict(v2.snapshot_fixture, edit, True)

    def test_default_screensaver_delay_without_a_module(self):
        def edit(snap, _files):
            snap.update(screensaver_module=None, screensaver_delay_s=1200, hid_idle_s=320.0)
        self.verdict(v2.snapshot_fixture, edit, True)

    def test_boot_second_beyond_float_keeps_the_integer(self):
        def edit(snap, _files):
            snap.update(boot_time_s=10**400, uptime_s=None)
            snap["errors"]["sysctl_kern_boottime"] = "parse"
        self.verdict(v2.snapshot_fixture, edit, True)

    def test_bad_load_token_keeps_the_earlier_ones(self):
        def edit(snap, _files):
            snap.update(load_average_1m=0.0, load_average_5m=None, load_average_15m=None)
            snap["errors"]["uptime"] = "parse"
        self.verdict(v2.snapshot_fixture, edit, True)

    def test_unbounded_counts_the_parsers_do_not_limit(self):
        # int(lines[1]) and int("Watts") have no upper bound in the pin.
        def edit(snap, _files):
            snap["logical_cpu_count"] = 2**40
            snap["power"]["adapter_watts"] = 10**9
        self.verdict(v2.snapshot_fixture, edit, True)


if __name__ == "__main__":
    unittest.main()
