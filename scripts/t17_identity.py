"""Shared T17 S0 path-folding and binding-digest comparisons.

Standard library only; no host, filesystem, clock, or authorization logic.
Provides conservative NFD/casefold comparison matching managed app paths and
consistent nonzero/distinct release and reservation binding checks.
"""

from __future__ import annotations

from pathlib import PurePosixPath
import re
import unicodedata
from uuid import UUID


_HEX64 = re.compile(r"[0-9a-f]{64}")
ATTEMPT = "T17-S0-a1"
ROOT_NAME = "t17-edge-exploratory-v1"
ROLE_PATHS = ("output", "packet", "repo", "python", "custody")


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError


def canonical_uuid(value: object, *, lower_only: bool = False) -> UUID:
    _require(type(value) is str)
    parsed = UUID(value)
    _require(bool(parsed.int))
    _require(value == str(parsed) or (not lower_only and value == str(parsed).upper()))
    return parsed


def digest(value: object) -> str:
    _require(type(value) is str and _HEX64.fullmatch(value) is not None)
    return value


def binding_digests(
    release_sha256: object,
    reservation_sha256: object = None,
    *,
    require_reservation: bool = True,
) -> tuple[str, str | None]:
    """Require nonzero release digest and, when present, distinct nonzero reservation."""
    release = digest(release_sha256)
    _require(int(release, 16) != 0)
    if not require_reservation:
        _require(reservation_sha256 is None)
        return release, None
    reservation = digest(reservation_sha256)
    _require(int(reservation, 16) != 0 and release != reservation)
    return release, reservation


def absolute(value: object) -> PurePosixPath:
    _require(type(value) is str and value.startswith("/") and not value.startswith("//"))
    _require(value.isprintable() and "\\" not in value)
    path = PurePosixPath(value)
    _require(path.as_posix() == value and ".." not in path.parts and bool(path.name))
    return path


def fold_text(value: str) -> str:
    """Canonical caseless match. Reorder nonstarters before folding can change their class."""
    return unicodedata.normalize("NFD", unicodedata.normalize("NFD", value).casefold())


def fold_path(path: str | PurePosixPath) -> PurePosixPath:
    text = path.as_posix() if isinstance(path, PurePosixPath) else path
    return PurePosixPath(fold_text(text))


def require_disjoint_paths(paths) -> None:
    folded = tuple(fold_path(path) for path in paths)
    for index, path in enumerate(folded):
        for other in folded[:index]:
            _require(not path.is_relative_to(other) and not other.is_relative_to(path))


def role_paths(
    output: object,
    packet: object,
    repo: object,
    python: object,
    custody: object,
) -> tuple[PurePosixPath, PurePosixPath, PurePosixPath, PurePosixPath, PurePosixPath]:
    """Validate the five canonical S0 role paths and require folded non-overlap."""
    checked = (
        absolute(output),
        absolute(packet),
        absolute(repo),
        absolute(python),
        absolute(custody),
    )
    out, pkt, rep, py, cust = checked
    _require(out.name == ATTEMPT and out.parent.name == ROOT_NAME)
    _require(pkt.name == "pilots-1217-v2" and rep.name == "t17-edge-f5cc50b7")
    _require(py.parts[-3:] == (".venv", "bin", "python") and cust.name == "magistrate")
    require_disjoint_paths(checked)
    return checked
