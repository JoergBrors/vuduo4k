"""Atomic, symlink-refusing file operations."""
import os
import tempfile
from pathlib import Path


def refuse_symlink(path: Path) -> None:
    if path.is_symlink():
        raise ValueError(f"Symbolischer Link nicht erlaubt: {path.name}")


def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    refuse_symlink(path)
    handle, temporary = tempfile.mkstemp(prefix=".sbm-", dir=str(path.parent))
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    directory = os.open(str(path.parent), os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
