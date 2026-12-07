"""Private file and directory helpers. Locations are unchanged on every OS."""
import os
import tempfile
from pathlib import Path

_POSIX = os.name == "posix"


def ensure_private_dir(path: Path) -> Path:
    """Create a directory readable and writable only by the current user."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    if _POSIX:
        os.chmod(path, 0o700)
    return path


def write_private(path: Path, text: "str | bytes") -> None:
    """Replace path atomically. mkstemp creates the temp file 0600, so secrets
    are never readable by other users, even briefly, and the mode survives the rename."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        if isinstance(text, bytes):
            with os.fdopen(fd, "wb") as f:
                f.write(text)
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
