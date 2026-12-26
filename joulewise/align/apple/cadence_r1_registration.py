"""The committed-source check the cadence R1 driver and smoke child run before a session."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess

REGISTRATION = 'configs/campaigns/align_v4/registration/'

R1_EXECUTED_SOURCES = (
    "scripts/cadence_r1_rehearsal.py", "scripts/cadence_r1_runtime.py",
    "joulewise/align/apple/cadence_r1_runtime.py", "joulewise/align/apple/r1_runtime_contract.py",
    "joulewise/align/apple/smc_enumeration.py",
    "joulewise/align/apple/thermal_gates.py", "configs/align/v4/r1_runtime.json",
    "joulewise/align/apple/r1_phase_table.py", "joulewise/align/apple/workload.py",
    "joulewise/align/apple/thermal.py",
)


def _local(root, path):
    """Refuse traversal/symlinks before reading any receipt-supplied path."""
    p = Path(path)
    if p.is_absolute() or not p.parts or any(x in ('.', '..', 'restricted', 'night-custody', 'night-archive') for x in p.parts):
        raise ValueError('registration receipt path refused')
    target = Path(root)
    for part in p.parts:
        target = target / part
        if target.is_symlink():
            raise ValueError('registration receipt symlink refused')
    return target


def _committed_bytes(root, commit, paths):
    """Bytes of ``commit:path`` for every path in one ``git cat-file --batch``.

    A path absent at the commit maps to None. One process reads them all.
    """
    request = ''.join(f'{commit}:{path}\n' for path in paths).encode()
    try:
        out = subprocess.run(['git', 'cat-file', '--batch'], cwd=root, input=request,
                             capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError('registration_receipt commit unreadable') from exc
    result, offset = {}, 0
    for path in paths:
        end = out.index(b'\n', offset)
        header = out[offset:end].split()
        offset = end+1
        if len(header) == 3 and header[1] == b'blob':
            size = int(header[2])
            result[path] = out[offset:offset+size]
            offset += size+1
        else:
            result[path] = None
    return result


def verify_r1_executed_sources(root, slots):
    """RL-61/72/78/84 condition 13. Compare to the night's full commit."""
    commit = slots.get("executed_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("R1 slots require executed_commit (condition 13)")
    blobs = _committed_bytes(root, commit, R1_EXECUTED_SOURCES)
    for path in R1_EXECUTED_SOURCES:
        try:
            raw = _local(root, path).read_bytes()
        except OSError as error:
            raise ValueError(f"R1 executed source missing: {path}") from error
        if blobs.get(path) is None or raw != blobs[path]:
            raise ValueError(f"R1 executed source differs (condition 13): {path}")
    return commit
