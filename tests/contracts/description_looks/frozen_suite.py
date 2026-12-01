"""Collect the lm-inst-01 cases of PR #868's frozen description-look suite (v5).

``frozen/`` holds the suite byte for byte as PR #868 froze it (``description-v5.sha256``): five modules, the
public design archive, the committed stability index and the research lead's edge oracle. That directory is not a
package, so discovery never collects it whole: the suite also carries the two stability looks, which this build
does not implement. Each ``test_inst01_*.py`` beside this file defines, for one frozen module, a subclass of each
frozen test class that keeps every case except those ``dropped`` names, each with its reason. The two large
modules are cut into parts by a stable hash of the case name, so that no CI shard carries one of them whole.
"""
from __future__ import annotations

from hashlib import sha256
import importlib
import os
from pathlib import Path
import re
import sys
import unittest
from zlib import crc32

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "frozen"
ROOT = HERE.parents[2]
MANIFEST = "description-v5.sha256"
MODULES = ("test_desc_looks_acceptance", "test_desc_looks_v22", "test_desc_looks_rl190",
           "test_desc_looks_rl192b", "test_desc_looks_rl193")

OUT_OF_SCOPE = "the case runs lm-stab-01 or lm-stab-02; this build is lm-inst-01 only"
# Look-specific cases carry the look in their name: `lm_stab_0N`, the v2 family's `stab` token, the supplement's
# `stability` label, and the RL-190 supplement's kit-15 wall cases. Registry cases name filler kits, not looks.
STABILITY = re.compile(r"lm_stab_0[12]|stability|^test_wall_stab15_|^test_lm_stab_lock_|^test_v2_\w*?_stab(?:_|$)")
HOST_CLI = ("RL-184 section 1.1 names `scripts/cadence_look_run.py host-id`, the interim look's launcher, which "
            "main keeps in history and not in its tree (RUN_STATE 612). The same literal is served by "
            "`scripts/cadence_description_run.py host-id`; test_inst01_builder runs the same vectors against it")
# Cases dropped by name, each with the ruling or fact that says why.
DROPPED = {
    "test_desc_looks_rl190": {f"test_host_cli_{mode}": HOST_CLI
                              for mode in ("lower", "mixed", "missing", "malformed", "two")},
    "test_desc_looks_rl193": {"test_hardware_identical_lines_one_value": HOST_CLI},
}


def verify_frozen():
    """The frozen files are the bytes PR #868's v5 manifest names."""
    for line in (FROZEN / MANIFEST).read_text("ascii").splitlines():
        digest, name = line.split()
        if Path(name).name != name or sha256((FROZEN / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"frozen description suite differs from {MANIFEST}: {name}")


def frozen_module(name):
    if name not in MODULES:
        raise ValueError(f"not a frozen description module: {name}")
    verify_frozen()
    os.environ.setdefault("DESC_CODE_ROOT", str(ROOT))
    if str(FROZEN) not in sys.path:
        sys.path.insert(0, str(FROZEN))
    return importlib.import_module(name)


def dropped_reason(module, case):
    if STABILITY.search(case):
        return OUT_OF_SCOPE
    return DROPPED.get(module, {}).get(case)


def _classes(name):
    module = frozen_module(name)
    return [value for value in vars(module).values()
            if isinstance(value, type) and issubclass(value, unittest.TestCase) and value.__module__ == name]


def cases(name):
    """({class name: [kept case names]}, {dropped case name: reason}) of one frozen module."""
    kept, dropped = {}, {}
    for cls in _classes(name):
        for case in unittest.defaultTestLoader.getTestCaseNames(cls):
            reason = dropped_reason(name, case)
            if reason is None:
                kept.setdefault(cls.__name__, []).append(case)
            else:
                dropped[case] = reason
    unknown = set(DROPPED.get(name, {})) - set(dropped)
    if unknown:
        raise ValueError(f"dropped cases that the frozen module does not have: {sorted(unknown)}")
    return kept, dropped


def export(namespace, name, part=1, parts=1):
    """Define in the test module ``namespace`` one subclass per frozen test class of ``name``, holding part
    ``part`` of ``parts`` of its lm-inst-01 cases. A case outside the part, or dropped, is hidden, not skipped:
    the subclass's attribute is None, which unittest does not collect."""
    if not 1 <= part <= parts:
        raise ValueError("part out of range")
    kept, _ = cases(name)
    for cls in _classes(name):
        chosen = {case for case in kept.get(cls.__name__, ()) if crc32(case.encode()) % parts == part - 1}
        hidden = {case: None for case in unittest.defaultTestLoader.getTestCaseNames(cls) if case not in chosen}
        namespace[cls.__name__] = type(cls.__name__, (cls,), {**hidden, "__module__": namespace["__name__"],
                                                                "__qualname__": cls.__name__})
