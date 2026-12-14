"""Atomic file writing, shared by the Tiles store and the Policy helper.

A crash or power cut half way through a write must leave the old file, never half
a file. So we write a temporary file next to the target, flush it to disk, and
then rename it over the target in one step (os.replace is atomic on one filesystem).
"""

import os
import tempfile
from pathlib import Path


def write_atomic(path, text, mode=None):
    """Write `text` (str, or bytes) to `path` atomically. `mode` (e.g. 0o644) sets permissions."""
    path = Path(path)
    data = text if isinstance(text, bytes) else text.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        if mode is not None:
            os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except BaseException:
        os.unlink(temp_name)
        raise
