"""Atomic, symlink-refusing file operations."""
import gzip
import os
import zlib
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


def read_stored(path: Path, compressed: bool) -> bytes:
    """A backup copy; backups made before compression are plain files."""
    if not compressed:
        return path.read_bytes()
    try:
        return gzip.decompress(path.with_name(path.name + ".gz").read_bytes())
    except (EOFError, zlib.error) as error:
        raise ValueError("Sicherung ist beschädigt: " + path.name) from error
    except OSError as error:
        if isinstance(error, FileNotFoundError):
            raise
        raise ValueError("Sicherung ist beschädigt: " + path.name) from error
