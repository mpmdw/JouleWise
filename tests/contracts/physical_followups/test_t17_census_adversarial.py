"""Additional synthetic boundary, type and recovery cases for T17 S0."""

from copy import deepcopy
import unittest

from scripts import t17_census as census
from tests.contracts.physical_followups.test_t17_census import (
    BIN, PYTHON, UID, add, boundary, digest, image, recovery,
)


def fields(value, path=()):
    if type(value) is dict:
        yield path, value
        for key, child in value.items():
            yield from fields(child, path + (key,))
    elif type(value) in (list, tuple):
        for index, child in enumerate(value):
            yield from fields(child, path + (index,))


class AdditionalEvidence(unittest.TestCase):
    def test_closed_fields_at_every_depth(self):
        for verify, case in ((census.clean, boundary()), (census.restored, recovery())):
            self.assertIs(verify(*case), True)
            for path, obj in fields(case):
                for key in [*obj, "authority"]:
                    with self.subTest(method=verify.__name__, path=path, key=key):
                        bad = deepcopy(case)
                        row = bad
                        for part in path:
                            row = row[part]
                        if key in row:
                            del row[key]
                        else:
                            row[key] = True
                        self.assertIs(verify(*bad), False)

    def test_bad_keys_must_not_call_input_methods(self):
        class Opaque(str):
            def __eq__(self, other):
                raise AssertionError("comparison before type check")

            __hash__ = str.__hash__

        case = ctx, _ = boundary()
        self.assertIs(census.clean(*case), True)
        profile = ctx["profiles"][0]["image"]
        profile[Opaque("program")] = profile.pop("program")
        self.assertIs(census.clean(*case), False)

    def test_matching_profile_and_observation_do_not_hide_bad_paths(self):
        for exe in ("relative", "/", "//Fixture/tool", "/Fixture//tool", BIN + ".",
                    BIN + "bad/../tool", BIN + "app/", BIN + "tool\n", BIN + "tool\x00"):
            with self.subTest(exe=exe):
                case = boundary()
                add(case, 55, 1, image(exe), "base")
                self.assertIs(census.clean(*case), False)
        case = ctx, _ = boundary()
        ctx["deny"]["names"] = [BIN + "ssh"]
        add(case, 55, 1, image(BIN + "ssh"), "base")
        self.assertIs(census.clean(*case), False)

    def test_exact_clean_native_and_interpreted_controls(self):
        case = boundary()
        # A reviewed credential helper with no channel, a platform service,
        # and a user app with similar letters are not an SSH connection.
        for i, exe in enumerate(("ssh-agent", "node_exporter", "swiftshader", "launchservicesd")):
            add(case, 80 + i, 1, image(BIN + exe), "base")
        add(case, 85, 1, image("/Fixture/Notes.app/Contents/Services/Edit.xpc/Contents/MacOS/Edit",
                               "org.example.notes-reader", "org.example.edit"), "base")
        add(case, 86, 41, image(BIN + "node-v22.11.0", entry=BIN + "codex-notes/print.js"), "tool")
        self.assertIs(census.clean(*case), True)
        case[1]["details"][-2]["image"]["bundles"].reverse()
        self.assertIs(census.clean(*case), False)

    def test_runtime_and_nested_payload_under_reviewed_names(self):
        for exe in ("Python3.13t", "pythonw3.11", "node-v23.4", "NodeJS22", "bun-1.1",
                    "DENO2.0", "tcsh", "env", "osascript", "zsh5.9"):
            with self.subTest(exe=exe):
                case = boundary()
                add(case, 55, 1, image(BIN + exe), "base")
                self.assertIs(census.clean(*case), False)
        for code, role in (
            (image(PYTHON, entry=BIN + "ordinary.py"), "base"),
            (image(BIN + "renamed", entry=BIN + "ordinary.py"), "transport"),
            (image(PYTHON, entry="/Fixture/CoDeX.ApP/Contents/Resources/service.py"), "tool"),
            (image("/Fixture/Notes.app/Contents/PlugIns/Edit.appex/Contents/MacOS/Edit",
                   "org.example.edit"), "base"),
        ):
            case = boundary()
            add(case, 56, 41, code, role)
            self.assertIs(census.clean(*case), False)

    def test_disconnected_loop_and_long_branch(self):
        case = ctx, seen = boundary()
        helper = deepcopy(seen["details"][2])
        for pid in range(100, 1600):
            parent = 41 if pid == 100 else pid - 1
            row = [pid, 1000 + pid, parent, UID]
            seen["table"].append(row)
            seen["details"].append(dict(image=helper["image"], row=row.copy(),
                                        parent_birth_us=1000 + parent))
        self.assertIs(census.clean(*case), True)
        for pid, parent in ((1601, 1602), (1602, 1601)):
            row = [pid, 5000, parent, UID]
            seen["table"].append(row)
            seen["details"].append(dict(image=helper["image"], row=row.copy(), parent_birth_us=5000))
        self.assertIs(census.clean(*case), False)

    def test_wrong_actor_or_ambiguous_profile(self):
        for stage in ("admission", "dispatch", "close"):
            case = ctx, seen = boundary(stage)
            self.assertIs(census.clean(*case), True)
            ctx["profiles"].append(dict(role="base", uid=UID, image=deepcopy(seen["details"][2]["image"])))
            self.assertIs(census.clean(*case), False)
            ctx["profiles"][-1]["role"] = "tool"
            self.assertIs(census.clean(*case), False)
            ctx["profiles"].pop()
            ctx["profiles"][3]["uid"] = 902
            seen["table"][3][3] = seen["details"][3]["row"][3] = 902
            self.assertIs(census.clean(*case), False)

    def test_none_boolean_and_inexact_integer_substitutions(self):
        for value in (False, 0.0, None, "0", [], {}):
            case = _, seen = boundary()
            seen["details"][0]["parent_birth_us"] = value
            self.assertIs(census.clean(*case), False)
        case = ctx, seen = boundary()
        ctx["scope"]["session"] = seen["scope"]["session"] = 1
        seen["sessions"][0][1] = True
        self.assertIs(census.clean(*case), False)
        ctx["scope"]["session"] = seen["scope"]["session"] = True
        self.assertIs(census.clean(*case), False)

    def test_recovery_requires_new_birth_and_distinct_receipts(self):
        case = ctx, seen = recovery()
        self.assertIs(census.restored(*case), True)
        for pair in ([32, 432], [31, 430], [1, 8000]):
            seen["events"][0]["current"] = pair
            self.assertIs(census.restored(*case), False)
        seen["events"][0]["current"] = [32, 433]
        self.assertIs(census.restored(*case), True)
        seen["events"][1]["record_sha256"] = seen["events"][0]["record_sha256"]
        self.assertIs(census.restored(*case), False)
        seen["events"][1]["record_sha256"] = digest("separate")
        ctx["apps"][1]["quit_sha256"] = ctx["apps"][0]["quit_sha256"]
        self.assertIs(census.restored(*case), False)

    def test_duplicate_path_or_bundle_in_both_records(self):
        for field in ("path", "bundle"):
            case = ctx, seen = recovery()
            same = ctx["apps"][0][field]
            if field == "bundle":
                same = same.upper()
            ctx["apps"][1][field] = seen["events"][1][field] = same
            self.assertIs(census.restored(*case), False)

    def test_unambiguous_pid_reuse_after_ordinary_exit(self):
        case = ctx, seen = boundary()
        ctx["apps"][0]["prior"] = seen["quits"][0]["prior"] = [12, 999]
        self.assertIs(census.clean(*case), True)
        ctx["apps"][0]["prior"] = seen["quits"][0]["prior"] = [12, 1013]
        self.assertIs(census.clean(*case), False)
