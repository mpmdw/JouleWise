"""Synthetic S0 storage contract. No disk inspection, inventory or host calls."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import importlib
import io
import unittest

if __package__:
    from . import test_t17_terminal as f
else:
    import test_t17_terminal as f


# Published item 810 pins. The device and transaction below are entirely invented.
SPEC = "c2a2797712fdd65613600c5e91e18fb10f99009e992b02f5f036c2c9f97b01d6"
TOOLS = "e22f4a3392aa9335cea4fafa97a129cf94501ac2b17c0ed9c69da47d4eb9442d"
UUID = "ABCDEFAB-1234-4AAA-BCDE-000000000051"
STORE = "ABCDEFAB-1234-4AAA-BCDE-000000000052"
CONTROL = "abcdefab-1234-4aaa-bcde-000000000053"
BOOT = "ABCDEFAB-1234-4AAA-BCDE-000000000054"
OTHER = "ABCDEFAB-1234-4AAA-BCDE-000000000055"
PORT = "IODeviceTree:/synthetic-only/slot-A"
MOUNT = "/fixture/Invented Volume"
OPTIONS = ["local", "nodev", "nosuid"]
DISK, CONTAINER, VOLUME = "disk801", "disk802", "disk802s1"
NS = 10**9
END = 59_000 * NS
ZERO = [0, 0, 0, 0]
START, FINISH = "pre_soak", "post_close"
SECRET = "SYNTHETIC_DETAIL_KEEP_PRIVATE"


def binding():
    return dict(attempt="T17-S0-a1", release_sha256="1" * 64, reservation_sha256="2" * 64,
                control_id=CONTROL, boot=BOOT)


def context():
    return dict(bound=binding(), pin=f.PIN, storage_sha256=SPEC, tools_sha256=TOOLS,
                reserved_ns=END - 20 * NS, volume_uuid=UUID, device_path=PORT,
                physical=DISK, container=CONTAINER, volume=VOLUME, driver=81341,
                store_uuid=STORE, controller=90012, mount=MOUNT, options=OPTIONS.copy())


def inventory(mount):
    return dict(physical=DISK, container=CONTAINER, volume=VOLUME, mount=mount,
                driver=81341, io=[211_003, 355_007, 13, 17])


def chain():
    return dict(controller=90012, stores=[STORE], volumes=[VOLUME], external_disks=[DISK],
                errors=[])


def mounted(tick):
    return dict(bound=binding(), tick=tick, inventory=inventory(MOUNT), chain=chain(),
                volume_uuid=UUID, path=PORT, options=OPTIONS.copy(), indexing=False,
                other_external=[])


def original():
    return dict(mounted(END - 10 * NS), open_files=[], scan_errors=[])


def operation(kind, start):
    return dict(kind=kind, volume_uuid=UUID, started_ns=start, ended_ns=start + NS, rc=0)


def safety(tick, kind="terminal"):
    return dict(bound=binding(), kind=kind, stopped_ns=tick, witness_sha256="3" * 64,
                active_groups=[], pending_jobs=[], fences=[])


def snapshot(point, start):
    return dict(bound=binding(), started_ns=start, chain=chain(),
                sample=dict(inventory(None), volume_uuid=UUID, path=PORT, boot=BOOT,
                            external=0, power_index=3, tick=start + NS,
                            binding=[SPEC, "T17", "n1-edge-smoke", "T17-S0-a1", point]),
                census={"mounts": [{"device": "/dev/disk711s2s1", "mount_point": "/",
                                    "fs_type": "apfs", "class": "internal"},
                                   {"device": "devfs", "mount_point": "/dev",
                                    "fs_type": "devfs", "class": "pseudo"}],
                        "errors": [], "external": []})


def before():
    x = snapshot(START, END + 60 * NS)
    x["unmount"] = operation("ordinary_unmount", END - NS)
    x["sample"]["settled_s"] = 60
    x["preflight_begin_ns"] = END + 61 * NS
    x["census_begin_ns"] = END + 62 * NS
    return x


def comparison(changed=False):
    return dict(state="ENDPOINTS_ONLY", power_index_changed=changed, counter_delta=ZERO.copy())


def pack(files):
    raw = f.encode(f.VOLUMES, files[f.VOLUMES])
    files[f.RECEIPT]["feeds"]["volumes"]["files"][0]["sha256"] = f.sha(raw)
    receipt = f.encode(f.RECEIPT, files[f.RECEIPT])
    return dict(bound=binding(), sha256={f.RECEIPT: f.sha(receipt), f.VOLUMES: f.sha(raw)},
                records={f.RECEIPT: receipt, f.VOLUMES: raw})


def evidence(files=None):
    if files is None:
        _, files = f.operational()
    feed = pack(files)
    stop = files[f.RECEIPT]["ended"]["monotonic_ns"] + 20 * NS
    post = dict(snapshot(FINISH, stop + NS), close=safety(stop), comparison=comparison(),
                receipt_sha256=feed["sha256"][f.RECEIPT], attachment_events=[], mount_events=[])
    return dict(ctx=context(), original=original(), pre=before(), post=post, feed=feed)


def recovery(kind="terminal", failed=False, stop=None):
    # A verified stop may follow a failed run or a proved pre-launch refusal.
    if stop is None:
        stop = END + (10_000 if kind == "terminal" else 20) * NS
    record = dict(status="failed" if failed else "captured", ended_ns=stop + 2 * NS,
                  record_sha256="4" * 64)
    return dict(close=safety(stop, kind), post_record=record,
                remount=operation("mount_by_uuid", stop + 3 * NS), observed=mounted(stop + 5 * NS))


class SyntheticFixture(unittest.TestCase):
    def test_wire_shapes(self):
        e = evidence()
        self.assertEqual(len(e["original"]["inventory"]), 6)
        self.assertEqual(len(e["pre"]["sample"]), 14)
        self.assertEqual(len(e["post"]["sample"]), 13)
        self.assertEqual(len(e["feed"]["records"][f.VOLUMES].splitlines()), 15)
        self.assertLess(e["pre"]["sample"]["tick"], e["pre"]["census_begin_ns"])
        self.assertLess(e["post"]["sample"]["tick"], recovery()["remount"]["started_ns"])


class StorageContract(unittest.TestCase):
    def setUp(self):
        try:
            self.module = importlib.import_module("scripts.t17_storage")
        except ModuleNotFoundError as exc:
            if exc.name != "scripts.t17_storage":
                raise
            self.fail("implement scripts.t17_storage after contract freeze")

    def check(self, name, args, expected):
        saved = deepcopy(args)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = getattr(self.module, name)(*args)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        self.assertEqual(repr(args), repr(saved))
        if isinstance(expected, dict):
            self.assertIs(type(result), dict)
            self.assertEqual(result, expected)
            self.assertIs(result["power_index_changed"], expected["power_index_changed"])
            self.assertTrue(all(type(d) is int for d in result["counter_delta"]))
        else:
            self.assertIs(result, expected)

    def assess(self, e, expected=None):
        self.check("assessed", [e[k] for k in ("ctx", "original", "pre", "post", "feed")], expected)

    def reject(self, section, edits):
        for route, value in edits:
            with self.subTest(section=section, route=route, value=value):
                e = evidence()
                f.amend(e[section], route, value)
                self.assess(e)
                if section in ("ctx", "original", "pre"):
                    self.check("prepared", [e["ctx"], e["original"], e["pre"]], False)
                if section in ("ctx", "original"):
                    self.check("available", [e["ctx"], e["original"]], False)
                if section == "ctx":
                    self.check("restored", [e["ctx"], recovery()], False)

    def test_valid_and_empty_string_unmounted(self):
        for mount in (None, ""):
            e = evidence()
            for stage in ("pre", "post"):
                e[stage]["sample"]["mount"] = mount
            self.check("available", [e["ctx"], e["original"]], True)
            self.check("prepared", [e["ctx"], e["original"], e["pre"]], True)
            self.assess(e, comparison())

    def test_context_and_role_substitution(self):
        self.reject("ctx", [
            (("pin",), "a" * 40), (("storage_sha256",), "0" * 64), (("tools_sha256",), SPEC),
            (("bound", "release_sha256"), "a" * 64), (("bound", "reservation_sha256"), "b" * 64),
            (("bound", "control_id"), OTHER), (("bound", "attempt"), "T17-S0-a2"),
            (("bound", "boot"), OTHER), (("reserved_ns",), True), (("reserved_ns",), 0),
            (("device_path",), PORT + "-B"), (("volume_uuid",), OTHER), (("store_uuid",), OTHER),
            (("mount",), MOUNT + " 1"), (("options",), ["nodev"]), (("controller",), 8834),
            (("driver",), 8834), (("physical",), "disk809"), (("container",), "disk803"),
            (("volume",), "disk802s2"), (("authorized",), True)])
        for section in ("original", "pre", "post", "feed"):
            self.reject(section, [(("bound", k), v) for k, v in (
                ("attempt", "T17-S1-a1"), ("boot", OTHER), ("control_id", OTHER),
                ("release_sha256", "3" * 64), ("reservation_sha256", "4" * 64))])

    def test_coordinated_invalid_bound_values(self):
        for k, v in (("attempt", "I17"), ("attempt", "T17-S0-a2"), ("attempt", "T17-S0-a1\n"),
                     ("control_id", 81341), ("reservation_sha256", "x" * 64),
                     ("release_sha256", "A" * 64), ("boot", "00000000-0000-0000-0000-000000000000")):
            with self.subTest(field=k):
                e, r = evidence(), recovery()
                for x in (*e.values(), e["post"]["close"], r["close"], r["observed"]):
                    x["bound"][k] = v
                self.check("available", [e["ctx"], e["original"]], False)
                self.check("restored", [e["ctx"], r], False)
                self.assess(e)

    def test_malformed_original_cannot_be_its_own_authority(self):
        for field, value in (("driver", True), ("controller", 0), ("volume_uuid", "bad"),
                             ("physical", CONTAINER), ("volume", DISK + "s1"),
                             ("container", "diskA"), ("physical", "disk-2"),
                             ("mount", "/fixture/../alias"), ("mount", "relative"),
                             ("options", [1]), ("options", ["local", "local"])):
            with self.subTest(field=field):
                ctx, o = context(), original()
                ctx[field] = value
                if field == "controller":
                    o["chain"][field] = value
                elif field in ("volume_uuid", "options"):
                    o[field] = value
                else:
                    o["inventory"][field] = value
                    if field in ("physical", "volume"):
                        o["chain"]["volumes" if field == "volume" else "external_disks"] = [value]
                self.check("available", [ctx, o], False)

    def test_busy_or_unreadable_must_stop_before_unmount(self):
        self.reject("original", [
            (("open_files",), [SECRET]), (("open_files",), None), (("scan_errors",), [SECRET]),
            (("other_external",), ["image"]), (("indexing",), True), (("indexing",), 0),
            (("options",), ["local"]), (("tick",), END - 21 * NS),
            (("inventory", "mount"), ""), (("inventory", "driver"), 44),
            (("volume_uuid",), OTHER), (("path",), PORT + "-B"), (("busy",), False)])
        for section in ("original", "pre", "post"):
            self.reject(section, [(("chain", k), v) for k, v in (
                ("controller", 1), ("stores", [OTHER]), ("stores", [STORE, OTHER]),
                ("volumes", [VOLUME, "disk802s2"]), ("volumes", []),
                ("external_disks", [DISK, "disk809"]), ("errors", [SECRET]))])

    def test_ordinary_only_and_settle_from_completion_to_first_read(self):
        self.reject("pre", [
            (("unmount", "kind"), "force"), (("unmount", "kind"), "eject"),
            (("unmount", "kind"), "unmount_disk"), (("unmount", "force"), True),
            (("unmount", "volume_uuid"), OTHER), (("unmount", "rc"), False),
            (("unmount", "rc"), 1), (("unmount", "started_ns"), END + 1),
            (("unmount", "started_ns"), END - 11 * NS),
            (("unmount", "ended_ns"), END + 1), (("started_ns",), END + 60 * NS - 1),
            (("sample", "settled_s"), 61), (("sample", "settled_s"), 59),
            (("sample", "settled_s"), 60.0), (("sample", "tick"), END + 60 * NS - 1),
            (("census_begin_ns",), END + 60 * NS)])
        e = evidence()
        e["pre"]["started_ns"] += NS - 1
        self.assess(e, comparison())
        e["pre"]["started_ns"] += 2 * NS
        e["pre"]["sample"].update(tick=END + 64 * NS, settled_s=62)
        e["pre"]["census_begin_ns"] = END + 65 * NS
        self.assess(e, comparison())

    def test_pinned_binding_and_endpoint_fields(self):
        for section in ("pre", "post"):
            self.reject(section, [
                (("sample", "binding", 0), TOOLS), (("sample", "binding", 1), "I17"),
                (("sample", "binding", 2), "S0"), (("sample", "binding", 3), "T17-S0-a2"),
                (("sample", "binding", 4), FINISH if section == "pre" else START),
                (("sample", "boot"), BOOT.lower()), (("sample", "boot"), OTHER),
                (("sample", "volume_uuid"), OTHER), (("sample", "path"), PORT + "1"),
                (("sample", "physical"), "disk809"), (("sample", "container"), "disk803"),
                (("sample", "volume"), "disk802s2"), (("sample", "driver"), 81342),
                (("sample", "mount"), MOUNT), (("sample", "mount"), False),
                (("sample", "external"), False), (("sample", "external"), 1),
                (("sample", "tick"), True), (("sample", "power_index"), -1),
                (("sample", "power_index"), False), (("sample", "io"), [1, 2, 3]),
                (("sample", "io", 0), -1), (("sample", "io", 1), 355007.0),
                (("sample", "io", 2), True), (("sample", "desktop"), True),
                (("census", "external"), ["share"]), (("census", "errors"), [SECRET]),
                (("census", "mounts"), []), (("census", "mounts", 0, "class"), "external"),
                (("census", "mounts", 0, "device"), "/dev/" + VOLUME),
                (("census", "mounts", 0, "device"), "/dev/" + DISK + "s2"),
                (("census", "mounts", 1, "mount_point"), "/"),
                (("census", "mounts", 0, "device"), "//host/share")])
        self.reject("post", [(("sample", "settled_s"), 60), (("attachment_events",), ["detach"]),
                             (("mount_events",), ["transient"]), (("receipt_sha256",), "f" * 64)])

    def test_cross_source_boot_case_and_disk_number_boundary(self):
        e = evidence()
        e["ctx"]["bound"]["control_id"] = CONTROL.upper()
        self.assess(e)  # The boot spelling exception does not extend to control IDs.
        e = evidence()
        e["ctx"]["bound"]["boot"] = BOOT.lower()
        e["pre"]["census"]["mounts"][0]["device"] = "/dev/disk8010s2"
        self.assess(e, comparison())

    def test_reset_nonzero_and_changes_in_power(self):
        for i in range(4):
            for step in (-1, 1):
                e = evidence()
                e["post"]["sample"]["io"][i] += step
                self.assess(e)  # An asserted successful comparator cannot hide a change.
                e["post"]["comparison"]["counter_delta"][i] = step
                self.assess(e)
        e = evidence()
        e["post"]["sample"]["power_index"] = 0
        self.assess(e)
        e["post"]["comparison"] = comparison(True)
        self.assess(e, comparison(True))
        self.reject("post", [(("comparison",), True), (("comparison",), None),
                             (("comparison", "state"), "CONTINUOUS"),
                             (("comparison", "power_index_changed"), 0),
                             (("comparison", "counter_delta", 2), False)])

    def test_preflight_must_still_fit_three_samples(self):
        self.reject("pre", [(("preflight_begin_ns",), True),
                            (("preflight_begin_ns",), END - 20 * NS - 1),
                            (("preflight_begin_ns",), END + 62 * NS + 1),
                            (("census_begin_ns",), END + (61 + 3420) * NS + 1)])
        e = evidence()
        e["pre"]["census_begin_ns"] = END + (61 + 3420) * NS
        self.check("prepared", [e["ctx"], e["original"], e["pre"]], True)
        # A locally feasible time can still fall after this fixture's runner start.
        self.assess(e)

    def test_post_must_follow_positive_terminal_stop(self):
        e = evidence()
        stop = e["post"]["close"]["stopped_ns"]
        self.reject("post", [(("close", "kind"), "undispatched"), (("close", "bound", "boot"), OTHER),
                             (("close", "witness_sha256"), ""), (("close", "pending_jobs"), ["later"]),
                             (("close", "stopped_ns"), stop - 21 * NS), (("started_ns",), stop - 1),
                             (("sample", "tick"), stop), (("close", "fences"), ["unresolved"])])
        self.reject("pre", [(("census_begin_ns",), stop + 1)])

    def test_feed_requires_actual_stages_not_pass_count(self):
        _, baseline = f.operational()
        stop = f.step_index(baseline, "stop-volumes")
        leg = f.step_index(baseline, "before-L005-volumes")
        for route, value in [
            ((f.RECEIPT, "mock"), True), ((f.RECEIPT, "kit", "frozen_commit"), "b" * 40),
            ((f.RECEIPT, "kit", "campaign_id"), "n1-edge-s1"),
            ((f.RECEIPT, "steps", leg, "name"), "before-L006-volumes"),
            ((f.RECEIPT, "steps", leg, "rc"), False),
            ((f.RECEIPT, "steps", stop, "result", "proven_stopped"), False),
            ((f.RECEIPT, "feeds", "volumes", "stop", "proven_stopped"), 1),
            ((f.VOLUMES, 0, "point"), "start-volumes"), ((f.VOLUMES, 1, "verdict"), "REFUSE"),
            ((f.VOLUMES, 3, "reasons"), [SECRET]), ((f.VOLUMES, 4, "external"), ["image"]),
            ((f.VOLUMES, 5, "mounts"), []), ((f.VOLUMES, 6, "mounts", 0, "class"), "unmeasured"),
            ((f.VOLUMES, 7, "mounts", 0, "device"), "/dev/" + VOLUME),
            ((f.VOLUMES, 8, "mounts", 0, "device"), "//host/share"),
            ((f.VOLUMES, 9, "monotonic_ns"), baseline[f.VOLUMES][10]["monotonic_ns"]),
            ((f.VOLUMES, 10, "epoch_s"), baseline[f.VOLUMES][9]["epoch_s"]),
            ((f.VOLUMES, 14, "monotonic_ns"), baseline[f.RECEIPT]["steps"][stop]["started"]["monotonic_ns"]),
        ]:
            with self.subTest(route=route):
                files = deepcopy(baseline)
                f.amend(files, route, value)
                self.assess(evidence(files))  # Recompute all file digests after the mutation.
        for i in range(15):
            files = deepcopy(baseline)
            del files[f.VOLUMES][i]
            self.assess(evidence(files))
        files = deepcopy(baseline)
        files[f.VOLUMES].append(deepcopy(files[f.VOLUMES][-1]))
        self.assess(evidence(files))
        files = deepcopy(baseline)
        files[f.VOLUMES][2:4] = reversed(files[f.VOLUMES][2:4])
        self.assess(evidence(files))

    def test_feed_bytes_must_be_authenticated_and_well_formed(self):
        self.reject("feed", [(("sha256", f.RECEIPT), "9" * 64),
                             (("sha256", f.VOLUMES), "8" * 64), (("records", "outcomes"), b"{}"),
                             (("records", f.VOLUMES), b"{}\n"), (("records", f.RECEIPT), False)])
        _, files = f.operational()
        raw = f.encode(f.VOLUMES, files[f.VOLUMES])
        for bad in (raw + b"\n", raw[:-1], b"\xff" + raw, b"\xef\xbb\xbf" + raw,
                    raw.replace(b'"point":', b'"point":"r1-smoke","point":', 1),
                    raw.replace(b'"epoch_s":', b'"other":1e9999,"epoch_s":', 1)):
            files[f.VOLUMES] = bad
            self.assess(evidence(files))
        e = evidence()
        feed = e["feed"]
        feed["records"][f.VOLUMES] = raw.replace(b'"apfs"', b'"APFS"', 1)
        feed["sha256"][f.VOLUMES] = f.sha(feed["records"][f.VOLUMES])
        self.assess(e)  # Same surface verdict, stale inner receipt digest.

    def test_restore_independent_of_clean_run_and_app_reopening(self):
        for kind in ("terminal", "undispatched"):
            for failed in (False, True):
                self.check("restored", [context(), recovery(kind, failed)], True)
        e = evidence()
        e["post"]["sample"]["io"][2] += 1
        self.assess(e)
        r = recovery(stop=e["post"]["close"]["stopped_ns"])
        self.check("restored", [e["ctx"], r], True)
        self.assess(e)

    def test_restore_needs_exact_original_after_safe_close(self):
        r = recovery()
        stop = r["close"]["stopped_ns"]
        for route, value in [
            (("close", "bound", "boot"), OTHER), (("close", "kind"), "timeout"),
            (("close", "witness_sha256"), None), (("close", "active_groups"), ["survivor"]),
            (("close", "pending_jobs"), ["pending"]), (("close", "fences"), ["held"]),
            (("close", "stopped_ns"), END - 21 * NS), (("post_record",), None),
            (("post_record", "ended_ns"), stop - 1), (("post_record", "record_sha256"), ""),
            (("remount", "started_ns"), stop), (("remount", "ended_ns"), stop + 6 * NS),
            (("remount", "kind"), "mount_by_name"), (("remount", "volume_uuid"), OTHER),
            (("remount", "rc"), 1), (("remount", "rc"), False), (("observed", "bound", "boot"), OTHER),
            (("observed", "bound", "reservation_sha256"), "9" * 64),
            (("observed", "inventory", "mount"), MOUNT + " 1"), (("observed", "path"), PORT + "-B"),
            (("observed", "volume_uuid"), OTHER), (("observed", "indexing"), True),
            (("observed", "indexing"), 0), (("observed", "options"), ["nodev"]),
            (("observed", "options", 0), "other"), (("observed", "chain", "stores"), [OTHER]),
            (("observed", "inventory", "driver"), 11), (("apps_restored",), True),
        ]:
            with self.subTest(route=route):
                item = deepcopy(r)
                f.amend(item, route, value)
                self.check("restored", [context(), item], False)

    def test_missing_evidence_and_malformed_shapes_fail_silently(self):
        for stage in ("ctx", "original", "pre", "post", "feed"):
            for key in evidence()[stage]:
                with self.subTest(stage=stage, missing=key):
                    e = evidence()
                    del e[stage][key]
                    self.assess(e)
                    if stage in ("ctx", "original", "pre"):
                        self.check("prepared", [e["ctx"], e["original"], e["pre"]], False)
        for name, count, result in (("available", 2, False), ("prepared", 3, False),
                                    ("assessed", 5, None), ("restored", 2, False)):
            self.check(name, [None] * count, result)


if __name__ == "__main__":
    unittest.main()
