"""Model a separate installation for synthetic watchdog rehearsals."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


@contextmanager
def rehearsal_installation(watchdog):
    # Path.home() and the rehearsal custody root do not control these
    # independent deployment checks. Keep the interlock itself in use.
    with TemporaryDirectory(prefix="watchdog-installation-") as directory:
        root = Path(directory).resolve()
        with patch.multiple(
            watchdog,
            PRODUCTION_CUSTODY=root / "magistrate",
            CANONICAL_REPO=root / "repo",
            INSTALLED_SERVICE=root / "com.joulewise.magistrate.plist",
        ):
            yield root
