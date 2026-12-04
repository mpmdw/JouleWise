"""Collect the lm-inst-01 cases of PR #868's frozen description-look suite (v5).

``frozen/`` holds the suite byte for byte as PR #868 froze it (``description-v5.sha256``): five modules, the
public design archive, the committed stability index and the research lead's edge oracle. That directory is not a
package, so discovery never collects it whole: the suite also carries the two stability looks, which this build
does not implement (RL-230 section 6.2). Each ``test_inst01_*.py`` beside this file defines, for one frozen
module, a subclass of each frozen test class that keeps every case that is not a stability case. No instrument
case is dropped: a case stands until the research lead retires it by name (``RETIRED``, empty). The two large
modules are cut into parts by a stable hash of the case name, so that no CI shard carries one of them whole.

One function is replaced under the suite, and no code path (RL-230 section 2.2 item 5, as RL-184 ruled for the
host). The executor decides freeze 2 through ``description.freeze2_authority``, which runs the audited reader
against current main. The suite's synthetic books hold no interim look and no reader commit; they hold the
committed record PR #868's contract gated on, ``authority/freeze.json``. ``FREEZE2_FIXTURE`` answers from that
record in the function's place: in this process for the suite's in-process cases, and, appended to the suite's
own device adapter, in every child process the suite starts. No executor code reads that file.
"""
from __future__ import annotations

import atexit
from hashlib import sha256
import importlib
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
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
# {frozen module: {case: the research lead's line retiring it}}. A case the builder thinks wrong is reported
# with its ruling line; it is retired here by name or it stands and runs (RL-230 section 6.2 item 3).
RETIRED = {}

FREEZE2_FIXTURE = r'''
def _fixture_freeze2(snapshot):
    import hashlib, re
    from joulewise.cadence_looks.description_prints import Refusal
    raw = snapshot.read("authority/freeze.json")
    record = snapshot.doc("authority/freeze.json")
    effective, ruling = record.get("freeze2_sha256"), record.get("ruling") or {}
    agreed = record.get("twin_agrees") == "yes"
    named = type(ruling.get("id")) is str and bool(ruling["id"]) and ruling.get("effective_sha256") == effective
    if not (record.get("look_id") == "lm-interim-01" and type(effective) is str
            and re.fullmatch("[0-9a-f]{64}", effective) and (agreed or named)):
        raise Refusal("freeze 2: the fixture record is not an effective freeze")
    # The reader's evidence names a ruling number; the fixture's invented ruling id is not one.
    return {"look_id": "lm-interim-01", "main_commit": snapshot.book.head,
            "public_sha256": hashlib.sha256(raw).hexdigest(), "coefficients_sha256": effective,
            "decision_source": "yes" if agreed else "RL-0"}
'''
# In a child the suite starts, the same replacement, made when the executor module is first imported.
CHILD_ADAPTER = "\n# Builder adapter: the one freeze-2 function is replaced (see frozen_suite).\n" + FREEZE2_FIXTURE + r'''
import importlib.abc, importlib.util
class _Freeze2Fixture(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name != "joulewise.cadence_looks.description":
            return None
        sys.meta_path.remove(self)
        spec = importlib.util.find_spec(name)
        run = spec.loader.exec_module
        def exec_module(module):
            run(module)
            module.freeze2_authority = _fixture_freeze2
        spec.loader.exec_module = exec_module
        return spec
sys.meta_path.insert(0, _Freeze2Fixture())
'''
_fixture = {}
exec(FREEZE2_FIXTURE, _fixture)
fixture_freeze2 = _fixture["_fixture_freeze2"]


# PR #868's fixture adapter tests/fixtures/description_gpu_rows.py is carried byte for byte and imports the suite
# as ``tests.test_desc_looks_acceptance``, where PR #868 kept it. Here the suite lives under ``frozen/``, and a
# file of that name under tests/ would be collected whole by discovery. A child of a suite case finds the frozen
# module under the old name through this sitecustomize, which is written outside the checkout.
ALIAS_SOURCE = '''import importlib.abc, importlib.util, sys
class _FrozenSuiteAlias(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name == "tests.test_desc_looks_acceptance":
            return importlib.util.spec_from_file_location(name, @FROZEN@)
        return None
sys.meta_path.insert(0, _FrozenSuiteAlias())
'''
_alias = []


def alias_directory():
    if not _alias:
        folder = Path(tempfile.mkdtemp(prefix="description-suite-alias-"))
        atexit.register(shutil.rmtree, folder, True)
        (folder / "sitecustomize.py").write_text(
            ALIAS_SOURCE.replace("@FROZEN@", repr(str(FROZEN / "test_desc_looks_acceptance.py"))))
        _alias.append(folder)
    return _alias[0]


def alias_suite_for_children(test):
    """For one test: its child processes can import the suite under the name PR #868's adapter uses. A child the
    suite starts with its own observer keeps that observer: its directory comes first on the path."""
    path = os.pathsep.join(filter(None, (str(alias_directory()), os.environ.get("PYTHONPATH"))))
    patcher = mock.patch.dict(os.environ, PYTHONPATH=path)
    patcher.start()
    test.addCleanup(patcher.stop)


def replace_freeze2(test):
    """For one test: the executor's one freeze-2 function answers from the synthetic book's own record."""
    from joulewise.cadence_looks import description
    patcher = mock.patch.object(description, "freeze2_authority", fixture_freeze2)
    patcher.start()
    test.addCleanup(patcher.stop)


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
    module = importlib.import_module(name)
    # Every child the suite starts takes its sitecustomize from the RL-190 supplement's device adapter.
    devices = importlib.import_module("test_desc_looks_rl190")
    if CHILD_ADAPTER not in devices.HARDWARE:
        devices.HARDWARE += CHILD_ADAPTER
    return module


def dropped_reason(module, case):
    if STABILITY.search(case):
        return OUT_OF_SCOPE
    return RETIRED.get(module, {}).get(case)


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
    unknown = set(RETIRED.get(name, {})) - set(dropped)
    if unknown:
        raise ValueError(f"retired cases that the frozen module does not have: {sorted(unknown)}")
    return kept, dropped


def export(namespace, name, part=1, parts=1):
    """Define in the test module ``namespace`` one subclass per frozen test class of ``name``, holding part
    ``part`` of ``parts`` of its lm-inst-01 cases. A case of another part, or of a stability look, is hidden:
    the subclass's attribute is None, which unittest does not collect. Each case runs with the one freeze-2
    function replaced."""
    if not 1 <= part <= parts:
        raise ValueError("part out of range")
    kept, _ = cases(name)
    for cls in _classes(name):
        chosen = {case for case in kept.get(cls.__name__, ()) if crc32(case.encode()) % parts == part - 1}
        hidden = {case: None for case in unittest.defaultTestLoader.getTestCaseNames(cls) if case not in chosen}

        def set_up(self, _frozen=cls):
            replace_freeze2(self)
            alias_suite_for_children(self)
            _frozen.setUp(self)
        namespace[cls.__name__] = type(cls.__name__, (cls,), {**hidden, "setUp": set_up,
                                                                "__module__": namespace["__name__"],
                                                                "__qualname__": cls.__name__})
