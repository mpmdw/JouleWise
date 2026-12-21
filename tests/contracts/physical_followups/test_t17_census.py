"""Synthetic contracts for T17 S0 boundary evidence. No production probes."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from importlib import import_module
import io
import unittest
from unittest.mock import patch

try:
    gate = import_module("scripts.t17_census")
except ModuleNotFoundError as error:
    if error.name != "scripts.t17_census":
        raise
    gate = None


UID = 901
BOOT = "10000000-1111-4111-8111-111111111111"
APP = "org.example.t3"
BIN = "/Fixture/Tools/"
PYTHON = BIN + "python3.13"
ROUTES = ("watchdog", "console", "remote", "login", "services")


def digest(label):
    return hashlib.sha256(("fixture/" + label).encode()).hexdigest()


def scope(stage):
    return dict(attempt="T17-S0-a1", stage=stage, boot=BOOT, uid=UID, session=309,
                release_sha256=digest("release"),
                reservation_sha256=None if stage == "admission" else digest("reservation"))


def inventory():
    def app(name, pid, plan):
        return dict(bundle="org.example." + name, path=f"/Fixture/Apps/{name}.app",
                    code_sha256=digest(name), prior=None if pid is None else [pid, 400 + pid],
                    quit_sha256=None if pid is None else digest("quit/" + name), plan=plan)
    return [app("t3", 31, "reopen"), app("notes", 32, "leave_closed"),
            app("studio", None, "leave_closed")]


def image(exe, *bundles, entry=None):
    program = None if entry is None else dict(source="file", entry=entry, code_sha256=digest(entry),
                                               argv_sha256=digest("argv/" + entry))
    return dict(executable=exe, code_sha256=digest(exe), bundles=list(bundles), program=program)


def add(case, pid, ppid, code, role=None, uid=UID):
    ctx, seen = case
    parent = next((r[1] for r in seen["table"] if r[0] == ppid), 0)
    row = [pid, 1000 + pid, ppid, uid]
    seen["table"].append(row)
    seen["details"].append(dict(row=row.copy(), parent_birth_us=parent, image=deepcopy(code)))
    if role is not None:
        ctx["profiles"].append(dict(role=role, uid=uid, image=deepcopy(code)))


def boundary(stage="dispatch"):
    deny = dict(codes=[digest("detached"), digest("model-loader")],
                bundles=["org.example.agent", "org.example.language-service"],
                names=["T3", "T3 Code", "Ollama", "Claude", "Codex", "Antigravity", "ChatGPT",
                       "language_server_macos_arm", "llama-server", "ssh", "sshd", "sshd-session"])
    actor = "closer" if stage == "close" else "owner"
    ctx = dict(scope=scope(stage), bounds_ns=[100, 140], chain=[[41, 1041], [12, 1012], [1, 1001]],
               profiles=[], deny=deny, routes={k: digest(k) for k in ROUTES}, apps=inventory())
    seen = dict(scope=scope(stage), span_ns=[110, 130], table=[], details=[],
                sessions=[[UID, 309, "console"]], remote=[], jobs=[], routes=deepcopy(ctx["routes"]),
                quits=[dict(bundle=a["bundle"], prior=a["prior"], quit_sha256=a["quit_sha256"],
                            result="ordinary_exit") for a in inventory() if a["prior"]])
    case = ctx, seen
    # System process profiles. The init role belongs to launchd at PID 1.
    for pid, parent, program, role, uid in (
        (1, 0, "launchd", "init", 0),
        (9, 1, "tailscaled", "transport", 0),
        (12, 1, "console-helper", "base", UID),
    ):
        add(case, pid, parent, image(BIN + program), role, uid)
    add(case, 41, 12, image(PYTHON, entry=BIN + actor + ".py"), actor)
    add(case, 52, 41, image(BIN + "zsh", entry="/Fixture/codex-notes/attempt3/check.sh"), "tool")
    return case


def recovery():
    ctx = dict(scope=scope("restore"), bounds_ns=[200, 250], apps=inventory(), resolved_ns=201,
               resolution_sha256=digest("resolution"))
    events = [dict(bundle=a["bundle"], path=a["path"], code_sha256=a["code_sha256"], plan=a["plan"],
                   record_sha256=digest("confirm/" + a["bundle"]),
                   current=[77, 4077] if a["plan"] == "reopen" else None) for a in inventory()]
    seen = dict(scope=scope("restore"), span_ns=[210, 230], resolution_sha256=digest("resolution"),
                events=events)
    return ctx, seen


class ProcessCensus(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(gate, "missing scripts.t17_census boundary verifier")

    def check(self, case, expected, method="clean"):
        before = deepcopy(case)
        output = io.StringIO()
        with ExitStack() as stack:
            stack.enter_context(redirect_stdout(output))
            stack.enter_context(redirect_stderr(output))
            guards = [stack.enter_context(patch(name, side_effect=AssertionError("impure reducer")))
                      for name in ("builtins.open", "io.open", "subprocess.Popen", "socket.socket",
                                   "os.system", "os.kill", "time.time", "time.monotonic_ns")]
            result = getattr(gate, method)(*case)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(case, before)
        self.assertIs(result, expected)

    def mutations(self, case, changes, method="clean"):
        self.check(case, True, method)
        for path, replacement in changes:
            with self.subTest(path=path, value=replacement):
                changed = deepcopy(case)
                row = changed
                for key in path[:-1]:
                    row = row[key]
                if replacement is ...:
                    del row[path[-1]]
                else:
                    row[path[-1]] = replacement
                self.check(changed, False, method)

    def test_three_boundaries_and_empty_managed_set(self):
        for stage in ("admission", "dispatch", "close"):
            case = ctx, seen = boundary(stage)
            self.check(case, True)
            seen["span_ns"] = ctx["bounds_ns"].copy()
            seen["details"].reverse()
            seen["table"].reverse()
            ctx["apps"], seen["quits"] = [], []
            self.check(case, True)

    def test_exact_tools_and_benign_substrings_are_clean(self):
        case = boundary()
        add(case, 60, 52, image("/Fixture/ChatGPT-archive/claude/labels/attempt3-index"), "tool")
        add(case, 61, 1, image("/Fixture/Notes.app/Contents/MacOS/T3Notes", "org.example.t3notes"), "base")
        self.check(case, True)
        add(case, 62, 60, image(BIN + "editor"))
        self.check(case, False)

    def test_scope_bracket_and_no_user_flags(self):
        self.mutations(boundary(), [
            ((0, "scope", "attempt"), "T17-S0-a2"), ((1, "scope", "stage"), "admission"),
            ((1, "scope", "boot"), BOOT.replace("1000", "2000")),
            ((1, "scope", "release_sha256"), digest("old")), ((1, "scope", "reservation_sha256"), None),
            ((1, "scope", "session"), 310), ((1, "scope", "uid"), 902),
            ((0, "arm"), True), ((1, "clear"), True), ((1, "coverage_ok"), True),
            ((1, "span_ns"), [99, 130]), ((1, "span_ns"), [110, 141]), ((1, "span_ns"), [119, 118]),
            ((1, "span_ns"), [True, 110]), ((0, "bounds_ns"), [100, 140.0]),
            ((0, "chain"), ...), ((1, "table"), []), ((1, "details"), None),
        ])

    def test_matching_but_invalid_scope_is_refused(self):
        self.check(boundary(), True)
        for field, value in (("attempt", "T17-S0-a2"), ("stage", "capture"), ("boot", "bad"),
                             ("uid", True), ("session", 0), ("reservation_sha256", None),
                             ("release_sha256", "g" * 64)):
            with self.subTest(field=field):
                case = boundary()
                for side in case:
                    side["scope"][field] = value
                self.check(case, False)
        case = boundary("admission")
        for side in case:
            side["scope"]["reservation_sha256"] = digest("unexpected")
        self.check(case, False)

    def test_agent_model_server_ssh_and_other_users(self):
        self.check(boundary(), True)
        for name in ("T3", "t3 CODE", "OllAMa", "cLaUdE", "CODEX", "ChatGPT", "AntiGravity",
                     "language_server_macos_arm", "llama-server", "ssh", "sshd", "sshd-session"):
            with self.subTest(name=name):
                case = boundary()
                # Even an erroneous matching base profile cannot override the deny inventory.
                add(case, 76, 1, image("/Fixture/Moved/" + name), "base", 902)
                self.check(case, False)
        for name in ("ollama-runner", "mlx_lm.server", "vllm", "t3-code", "codex-app-server",
                     "claude-code", "sftp-server", "ssh-keysign", "remote-probe", "other-controller"):
            with self.subTest(name=name):
                case = boundary()
                add(case, 72, 1, image(BIN + name))
                self.check(case, False)

    def test_nested_gui_and_reparented_helper(self):
        self.check(boundary(), True)
        for obj in (
            image("/Fixture/Moved/T3 Code.app/Contents/Frameworks/Helper.app/Contents/MacOS/Helper",
                  "org.example.shell", "org.example.helper"),
            image("/Fixture/Moved/Other.app/Contents/PlugIns/Helper.appex/MacOS/Helper",
                  "org.EXAMPLE.AGENT", "org.example.helper"),
            image(BIN + "helper", "org.example.shell", "org.example.language-service"),
            image(BIN + "shell", "org.example.T3"),
            dict(image(BIN + "executor"), code_sha256=digest("detached")),
            dict(image(BIN + "tool"), code_sha256=digest("t3")),
        ):
            with self.subTest(code=obj):
                case = boundary()
                add(case, 70, 1, obj, "base")
                self.check(case, False)

    def test_actor_has_no_tree_or_group_exemption(self):
        case = boundary()
        self.check(case, True)
        for index in (2, 3, 4):
            bad = ctx, seen = deepcopy(case)
            ctx["profiles"][index]["image"]["code_sha256"] = digest("detached")
            seen["details"][index]["image"]["code_sha256"] = digest("detached")
            self.check(bad, False)
        for parent in (1, 9, 12, 41, 52):
            bad = deepcopy(case)
            add(bad, 83, parent, image(BIN + "codex"))
            self.check(bad, False)
        for index in (0, 3, 4):
            bad = _, seen = deepcopy(case)
            add(bad, 80, 1, seen["details"][index]["image"], uid=seen["table"][index][3])
            self.check(bad, False)

    def test_full_topology_and_revalidation(self):
        case = ctx, seen = boundary()
        self.mutations(case, [
            ((1, "details", 2), ...), ((1, "table", 2), ...),
            ((1, "table", 2, 3), 999), ((1, "table", 2, 1), 1111),
            ((1, "details", 4, "row", 2), 1), ((1, "details", 4, "row", 1), 1888),
            ((1, "details", 3, "parent_birth_us"), 1013),
            ((1, "table"), seen["table"] + [seen["table"][1]]),
            ((1, "details"), seen["details"] + [seen["details"][1]]),
            ((0, "profiles"), ctx["profiles"] + [ctx["profiles"][3]]),
            ((0, "chain"), ctx["chain"][:-1]), ((0, "chain", 0, 1), 1030),
            ((0, "chain", 1, 1), 1011), ((0, "chain", 2, 0), True),
            ((1, "details", 3, "image", "code_sha256"), None),
            ((1, "details", 2, "image", "executable"), ""),
            ((1, "details", 4, "image", "bundles"), None),
        ])

    def test_coherent_bad_rows_cycles_and_reused_ancestry(self):
        self.check(boundary(), True)
        for index, row, parent_start in (
            (0, [True, 1001, 0, 0], 0), (1, [0, 1009, 1, 0], 1001),
            (1, [9, 1009, 85, 0], 1050), (1, [9, 1009, 9, 0], 1009),
            (1, [9, 1009, 0, 0], 0), (1, [9, 999, 1, 0], 1001),
            (1, [9, 1009, 1, False], 1001), (4, [52, 1052, 1, UID], 1001),
        ):
            with self.subTest(row=row):
                case = _, seen = boundary()
                seen["table"][index] = row
                seen["details"][index].update(row=row.copy(), parent_birth_us=parent_start)
                self.check(case, False)
        for index in (2, 3):
            case = _, seen = boundary()
            original = seen["table"][index]
            original[1] += 1
            seen["details"][index]["row"] = original.copy()
            seen["details"][index + 1]["parent_birth_us"] = original[1]
            self.check(case, False)
        case = _, seen = boundary()
        for pid, parent in ((99, 98), (98, 99)):
            add(case, pid, parent, image(BIN + f"base{pid}"), "base")
            seen["table"][-1][1] = 2000
            seen["details"][-1].update(row=seen["table"][-1].copy(), parent_birth_us=2000)
        self.check(case, False)

    def test_runtime_requires_entry_code_and_invocation(self):
        program = (1, "details", 3, "image", "program")
        self.mutations(boundary(), [
            (program + ("code_sha256",), digest("other")), (program + ("argv_sha256",), digest("other")),
            (program + ("entry",), BIN + "other.py"), (program + ("source",), "stdin"),
            (program, None), ((1, "details", 3, "image", "code_sha256"), digest("new-python")),
            ((1, "details", 3, "image", "executable"), BIN + "Python3.13"),
        ])
        for runtime in ("python3.13", "Python", "zsh", "bash", "sh", "node22", "bun", "deno"):
            case = boundary()
            add(case, 63, 41, image(BIN + runtime), "tool")
            self.check(case, False)
        for source in ("stdin", "redirect", "inline", "interactive", "module", "unknown"):
            case = boundary()
            code = image(BIN + "node", entry=BIN + "main.js")
            code["program"]["source"] = source
            add(case, 63, 41, code, "tool")
            self.check(case, False)
        for key, value in (("code_sha256", digest("model-loader")), ("argv_sha256", "x"),
                           ("entry", BIN + "Claude"), ("entry", "/Fixture/../other")):
            case = boundary()
            code = image(BIN + "node", entry=BIN + "helper.js")
            code["program"][key] = value
            add(case, 66, 41, code, "tool")
            self.check(case, False)

    def test_transport_does_not_authorize_sessions_or_probe_jobs(self):
        case = ctx, seen = boundary()
        self.mutations(case, [
            ((1, "sessions"), []), ((1, "sessions"), [[UID, 307, "console"]]),
            ((1, "sessions"), seen["sessions"] + [[902, 312, "ssh"]]),
            ((1, "remote"), ["tailnet-ssh"]), ((1, "remote"), ["control-master"]),
            ((1, "remote"), ["peer-probe"]), ((1, "remote"), None),
            ((1, "jobs"), ["login-item"]), ((1, "jobs"), ["helper:KeepAlive"]),
            ((1, "jobs"), ["timer"]), ((1, "jobs"), ["socket-activation"]),
            ((1, "jobs"), ["old-watchdog"]), ((1, "jobs"), ...),
            ((0, "profiles", 1, "role"), "base"), ((0, "profiles", 3, "role"), "closer"),
        ])
        for name in ROUTES:
            for side in (0, 1):
                bad = deepcopy(case)
                del bad[side]["routes"][name]
                self.check(bad, False)
            bad = deepcopy(case)
            bad[1]["routes"][name] = digest("stale")
            self.check(bad, False)
            bad = deepcopy(case)
            for side in bad:
                side["routes"][name] = True
            self.check(bad, False)

    def test_quit_evidence_and_prior_work(self):
        case = _, seen = boundary()
        self.mutations(case, [
            ((1, "quits", 0, "result"), "force"), ((1, "quits", 0, "result"), "prompt"),
            ((1, "quits", 0, "prior", 1), 432), ((1, "quits", 1, "quit_sha256"), digest("other")),
            ((1, "quits"), seen["quits"][:1]), ((1, "quits"), seen["quits"] * 2),
            ((0, "apps", 2, "plan"), "reopen"), ((0, "apps", 1, "quit_sha256"), None),
        ])
        ctx, seen = boundary()
        for row in (ctx["apps"][0], seen["quits"][0]):
            row["prior"] = [12, 1012]
        self.check((ctx, seen), False)

    def test_scope_bound_post_resolution_recovery(self):
        case = ctx, seen = recovery()
        self.mutations(case, [
            ((1, "resolution_sha256"), digest("stale")), ((0, "resolution_sha256"), ...),
            ((0, "resolved_ns"), 211), ((1, "span_ns"), [205, 251]),
            ((1, "scope", "stage"), "close"), ((1, "scope", "session"), 310),
            ((1, "scope", "reservation_sha256"), digest("different")),
            ((1, "events"), seen["events"][:2]), ((1, "events"), seen["events"] * 2),
            ((1, "events", 0, "path"), "/Fixture/Installer/t3.app"),
            ((1, "events", 0, "code_sha256"), digest("updated")),
            ((1, "events", 0, "record_sha256"), None), ((1, "events", 0, "bundle"), "org.example.fake"),
            ((1, "events", 0, "current"), None), ((1, "events", 0, "current"), [31, 431]),
            ((1, "events", 0, "current"), [True, 602]), ((1, "events", 0, "plan"), "pending"),
            ((1, "events", 1, "current"), [77, 4077]), ((1, "events", 2, "current"), [88, 4088]),
            ((0, "apps", 0, "prior"), None), ((0, "apps", 0, "quit_sha256"), None),
            ((0, "apps"), ctx["apps"] * 2), ((1, "resolved"), True),
        ], "restored")
        seen["events"][0]["current"] = [31, 8031]
        seen["events"].reverse()
        self.check(case, True, "restored")
        ctx["apps"], seen["events"] = [], []
        self.check(case, True, "restored")

    def test_recovery_cannot_approve_its_own_scope_or_duplicate_pids(self):
        case = ctx, seen = recovery()
        self.check(case, True, "restored")
        ctx["apps"][1]["plan"] = seen["events"][1]["plan"] = "reopen"
        seen["events"][1]["current"] = [78, 4078]
        self.check(case, True, "restored")
        seen["events"][1]["current"] = [77, 4078]
        self.check(case, False, "restored")
        case = recovery()
        for side in case:
            side["scope"]["stage"] = "close"
        self.check(case, False, "restored")
        case = ctx, seen = recovery()
        ctx["apps"][2]["plan"] = seen["events"][2]["plan"] = "reopen"
        seen["events"][2]["current"] = [78, 4078]
        self.check(case, False, "restored")


if __name__ == "__main__":
    unittest.main()
