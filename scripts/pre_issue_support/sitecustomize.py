"""Start the census and hardware stand-ins in each pinned Python process."""

import atexit
import ctypes
import importlib.abc
import json
import os
from pathlib import Path
import sys
import traceback


def guard(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0])).absolute()
        # Resolve only metadata before a read so a linked path cannot redirect
        # an authorized scratch read to a protected tree.
        name = path.resolve().as_posix().lower()
        if (
            name.startswith(("/users/edr/night-", "/users/edr/campaign-out", "/volumes/jw-ext/bytes-release"))
            or set(name.split("/")) & {"custody", "withheld", "sealed", "restricted"}
            or "/docs/bytes/stage1/" in name
            or "/docs/registrations/" in name and not name.endswith(".schema.json")
            or "/configs/campaigns/align_v4/registration/" in name
        ):
            raise PermissionError("WP5 protected read")
    if event == "subprocess.Popen":
        allowed = {"git", "sw_vers", "ps", "pgrep", Path(sys.executable).name}
        if Path(os.fsdecode(args[0])).name not in allowed:
            raise PermissionError("WP5 unexpected subprocess")


def default_priority():
    """Check the effective base priority. The pthread QoS getter alone misses a task clamp."""
    libc = ctypes.CDLL(None)
    libc.pthread_set_qos_class_self_np.argtypes = (ctypes.c_uint, ctypes.c_int)
    if libc.pthread_set_qos_class_self_np(0x15, 0) or libc.qos_class_self() != 0x15 or os.nice(0) != 0:
        raise RuntimeError("WP5 requires default thread QoS and nice 0")

    # Darwin mach/thread_info.h: THREAD_EXTENDED_INFO, 112-byte payload.
    # The base priority (pth_priority) is at byte offset 40.
    libc.mach_thread_self.restype = ctypes.c_uint
    thread = libc.mach_thread_self()
    words = (ctypes.c_int32 * 28)()
    size = ctypes.c_uint(len(words))
    try:
        status = libc.thread_info(thread, 5, words, ctypes.byref(size))
    finally:
        libc.mach_port_deallocate(ctypes.c_uint.in_dll(libc, "mach_task_self_"), thread)
    if status or size.value != len(words) or words[10] != 31:
        raise RuntimeError("WP5 requires effective default priority. Run from an unclamped local process.")
    return words[10]


def start():
    sys.addaudithook(guard)
    base_priority = default_priority()
    trace_dir = Path(os.environ["WP5_TRACE"])
    trace = (trace_dir / f"{os.getpid()}.jsonl").open("x", buffering=1)

    def log(*fields):
        trace.write(json.dumps(fields) + "\n")

    entry = sys.argv[0]
    if entry == "-m":
        entry = "-m " + sys.orig_argv[sys.orig_argv.index("-m") + 1]
    elif sys.argv[1:2] in (["plan"], ["run"], ["soak-child"]):
        entry += " " + sys.argv[1]
    log("entry", entry, 0x15, base_priority)
    startup_modules = set(sys.modules)
    for name in sorted(startup_modules):
        log("module", name)

    @atexit.register
    def loaded_modules():
        # Include modules supplied by the synthetic device or loaded from a
        # path and inserted directly in sys.modules.
        for name in sorted(set(sys.modules) - startup_modules):
            log("module", name)

    class Census(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            log("module", fullname)
            return None

    sys.meta_path.insert(0, Census())

    checkout = Path.cwd()
    prefix = f"{checkout}/"

    def subprocess_or_file(event, args):
        if event == "subprocess.Popen" and isinstance(args[1], (tuple, list)):
            log("spawn", [os.fsdecode(value) for value in args[1]])
        elif event == "exec":
            # Also catches loaders that execute a source file without going
            # through sys.meta_path (e.g. spec_from_file_location).
            filename = args[0].co_filename
            if filename.startswith(prefix):
                log("file", filename)

    sys.addaudithook(subprocess_or_file)

    entry = Path(sys.argv[0]).name
    if entry == "cadence_r1_runtime.py":
        from n1_hardware import install_soak_hardware

        install_soak_hardware()
    elif entry == "n1_leg_runtime.py":
        if os.environ["WP5_MODE"] == "missing-preflight":
            os.environ.pop("JOULEWISE_CAMPAIGN_PREFLIGHT_JSON", None)
        log("preflight_present", "JOULEWISE_CAMPAIGN_PREFLIGHT_JSON" in os.environ)
        from n1_checks import spec_sha256
        from n1_hardware import install_leg_hardware

        options = dict(zip(sys.argv[1::2], sys.argv[2::2], strict=True))
        spec = json.loads(Path(options["--leg-spec"]).read_text())
        log("leg_launch", os.getppid(), options["--leg-spec"], spec_sha256(spec),
            options["--output"], options["--inputs"], options["--inputs-sha256"])
        install_leg_hardware(spec, options, mocked_clock=os.environ["WP5_MODE"] == "mock")
    elif entry == "cadence_legs_runner.py" and sys.argv[1:2] == ["run"]:
        from joulewise.align.apple import powermode
        from n1_runner import install

        mark = powermode.mark_production_entry

        def mark_and_install(entry_file):
            mark(entry_file)
            install(sys.modules["__main__"])

        powermode.mark_production_entry = mark_and_install


try:
    start()
except BaseException:
    traceback.print_exc()
    os._exit(91)
