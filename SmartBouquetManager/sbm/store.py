"""JSON state in a private data directory."""
import json
import os
from pathlib import Path

from .fsutil import atomic_write, refuse_symlink

DEFAULTS = {
    "catalog": {"channels": [], "rejected": [], "source": None, "diff": None},
    "bouquets": {"revision": 0, "items": []},
    "mappings": {}, "aliases": {}, "overrides": {},
    "settings": {}, "auth": {}, "profile": {}, "usage": {}, "astra": {}, "autotake": {},
}


class Store:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        if name not in DEFAULTS:
            raise KeyError(name)
        return self.directory / f"{name}.json"

    def load(self, name: str):
        path = self.path(name)
        refuse_symlink(path)
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return json.loads(json.dumps(DEFAULTS[name]))

    def save(self, name: str, value) -> None:
        atomic_write(self.path(name), json.dumps(value, ensure_ascii=False, indent=1).encode("utf-8"))

    def secret(self, filename: str) -> str:
        """Read an optional secret file that only its owner may access."""
        path = self.directory / filename
        if not path.exists():
            return ""
        refuse_symlink(path)
        if os.stat(path).st_mode & 0o077:
            raise ValueError(f"{filename} muss die Rechte 600 haben")
        return path.read_text(encoding="utf-8").strip()
