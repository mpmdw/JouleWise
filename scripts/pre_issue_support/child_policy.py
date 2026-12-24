"""Keep pinned Python children within the prepared WP5 inputs and outputs."""

import os
from pathlib import Path
import re
import sys
import sysconfig
from zoneinfo import TZPATH

from path_policy import N1_INPUTS, N1_REGISTRATION_SCHEMA, protected_label, protected_location


# These names are written by the real runtime or its synthetic feed.
SYNTHETIC_OUTPUTS = re.compile(
    r"(?:span/)?soak/idle_soak/runtime_custody\.json(?:\.tmp|\.watchdog\.tmp)?"
    r"|span/hazards/meter/stream-[0-9]+\.jsonl"
    r"|span/desk-bundle/span/meter\.json"
    r"|span/legs/L[0-9]+/runtime/n1-edge-(?:smoke|s[1-4])-l[0-9]+/power_trace\.csv"
)
SCRIPT_CHILDREN = frozenset({
    "scripts/cadence_legs_runner.py", "scripts/cadence_r1_runtime.py", "scripts/n1_leg_runtime.py",
})
GIT_TREE = ["joulewise", "scripts", N1_REGISTRATION_SCHEMA]


class ChildPolicy:
    def __init__(self, log):
        self.log = log
        self.world = Path(os.environ["WP5_WORLD"]).resolve()
        self.checkout = Path.cwd().resolve()
        self.tools = Path(__file__).resolve().parent
        self.python = Path(sys.executable).resolve()
        self.stdlib = Path(sysconfig.get_path("stdlib")).resolve()
        self.stdlib_archive = self.stdlib.with_name(f"python{sys.version_info.major}{sys.version_info.minor}.zip")
        zone_files = {Path(root) / "America/Los_Angeles" for root in TZPATH}
        zone_files.add(Path("/etc/localtime"))
        self.zone_files = zone_files | {file.resolve() for file in zone_files}
        self.pin = os.environ.get("WP5_PIN")
        self.code_blobs = frozenset(os.environ.get("WP5_CODE_BLOBS", "").split())
        self.environment = self.launch_environment(os.environ)

    @staticmethod
    def launch_environment(env):
        # Policy handoffs are interpreted by the guarded Python children.
        # The platform and process metadata probes can force the C locale.
        # All other variables can affect native command input or lookup.
        decoded = {os.fsdecode(key): os.fsdecode(value) for key, value in env.items()}
        return {key: value for key, value in decoded.items()
                if not key.startswith("JOULEWISE_") and (key, value) != ("LC_ALL", "C")}

    def refuse(self, reason):
        self.log("child_refusal", reason)
        raise PermissionError(f"WP5 {reason}")

    def allowed_path(self, path, *, read_only):
        if path in {Path("/dev/null"), Path("/dev/urandom")}:
            return True
        if path.is_relative_to(self.checkout):
            relative = path.relative_to(self.checkout)
            # Treat only the sparse checkout's code and explicit N1 inputs as
            # inputs. Native Git metadata operations have their own rule.
            return read_only and (
                relative.as_posix() in (*N1_INPUTS, N1_REGISTRATION_SCHEMA)
                or relative.parts[:1] in {("joulewise",), ("scripts",)}
                and path.suffix in {".py", ".pyc", ".sh"}
            ) and not protected_location(path)
        if path.is_relative_to(self.world):
            return not protected_location(path) and (
                not protected_label(path)
                or SYNTHETIC_OUTPUTS.fullmatch(path.relative_to(self.world).as_posix()) is not None
            )
        if not read_only or protected_location(path):
            return False
        if path in {self.python, self.stdlib_archive} or (
            path.is_relative_to(self.tools) and path.suffix in {".py", ".pyc"}
        ):
            return True
        if path.is_relative_to(self.stdlib):
            return not protected_label(path.relative_to(self.stdlib))
        return path in self.zone_files or path == Path("/System/Library/CoreServices/SystemVersion.plist")

    def command_allowed(self, executable, argv, cwd):
        executable = os.fsdecode(executable)
        args = [os.fsdecode(arg) for arg in argv[1:]]
        if executable == "git" or executable == "/usr/bin/git":
            if args[:2] != ["-C", str(self.checkout)]:
                # The bundle writer witnesses the clean source checkout with
                # these exact, filter-free Git invocations.
                if cwd is not None and Path(os.fsdecode(cwd)) == self.checkout / "joulewise":
                    return args == ["rev-parse", "--show-toplevel"]
                return cwd is not None and Path(os.fsdecode(cwd)) == self.checkout and args in (
                    ["rev-parse", "HEAD"],
                    ["diff", "--no-ext-diff", "--no-textconv", "--binary"],
                    ["diff", "--cached", "--no-ext-diff", "--no-textconv", "--binary"],
                    ["ls-files", "--others", "--exclude-standard", "-z"],
                )
            args = args[2:]
            return (
                args in (["rev-parse", "HEAD"], ["rev-parse", "--verify", "HEAD^{commit}"])
                or self.pin is not None and args == ["ls-tree", "-rz", self.pin, *GIT_TREE]
                or len(args) == 3 and args[:2] == ["cat-file", "blob"] and args[2] in self.code_blobs
            )
        if executable == "/usr/bin/sw_vers":
            return args == ["-buildVersion"]
        if executable in {"uname", "/usr/bin/uname"}:
            return args == ["-p"]
        if executable in {"file", "/usr/bin/file"}:
            return args == ["-b", str(self.python)]
        if executable in {"ps", "/bin/ps"} and args == ["-o", "rss=", "-p", str(os.getpid())]:
            return True
        if executable in {"/usr/bin/pgrep", "/bin/ps"}:
            if executable.endswith("/pgrep"):
                return args[:2] == ["-lf", "-g"] and len(args) == 4 and args[-1] == "." and self.pid_list(args[2])
            if args == ["-A", "-o", "pid=,ppid=,lstart=,command="]:
                # The historical soak driver uses this only to prove its
                # runtime process tree was reaped when an import refused.
                return (self.checkout / sys.argv[0] == self.checkout / "scripts/cadence_legs_runner.py"
                        and sys.argv[1:2] == ["soak-child"])
            return (args[:3] == ["-o", "pgid=,pid=,command=", "-p"] and len(args) == 4
                    and self.pid_list(args[3]))
        return (
            Path(executable).is_absolute() and Path(executable).resolve() == self.python
            and len(args) >= 2 and args[0] == "-B"
            and Path(args[1]).is_absolute()
            and args[1] in {str(self.checkout / path) for path in SCRIPT_CHILDREN}
        )

    @staticmethod
    def pid_list(value):
        return re.fullmatch(r"[0-9]+(?:,[0-9]+)*", value) is not None

    def __call__(self, event, args):
        if event == "open" and isinstance(args[0], (str, bytes)):
            filename = os.fsdecode(args[0])
            if filename.startswith("<") and filename.endswith(">"):
                # Traceback formatting can probe pseudo-source names. They
                # have no file contents and must not be opened.
                raise FileNotFoundError(filename)
            path = Path(os.path.abspath(filename))
            # Check both spellings. A link into the scratch tree cannot hide
            # a protected alias, and a scratch link cannot authorize its target.
            read_only = not args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
            if not self.allowed_path(path, read_only=read_only) or not self.allowed_path(
                path.resolve(), read_only=read_only,
            ):
                self.refuse("blinded or out-of-scope file access")
        elif event == "subprocess.Popen":
            executable, argv, cwd, env = args
            safe_cwd = cwd is None or Path(os.fsdecode(cwd)).resolve().is_relative_to(self.world)
            if not isinstance(argv, (list, tuple)) or not self.command_allowed(executable, argv, cwd):
                self.refuse("unapproved child command")
            if not safe_cwd or self.launch_environment(os.environ if env is None else env) != self.environment:
                self.refuse("unapproved child environment")
        elif event in {"os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty"}:
            self.refuse("unapproved child command")
        elif event in {"os.putenv", "os.unsetenv"} and not os.fsdecode(args[0]).startswith("JOULEWISE_"):
            self.refuse("unapproved child environment")
        elif event in {"os.link", "os.symlink"}:
            self.refuse("unapproved file alias")
        elif event == "os.rename":
            source, destination, source_fd, destination_fd = args
            moved = [Path(os.path.abspath(os.fsdecode(value))) for value in (source, destination)]
            if source_fd != -1 or destination_fd != -1 or any(
                not path.is_relative_to(self.world) or not self.allowed_path(path, read_only=False)
                or not path.resolve().is_relative_to(self.world)
                or not self.allowed_path(path.resolve(), read_only=False)
                for path in moved
            ):
                self.refuse("unapproved file move")
