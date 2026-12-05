"""Full backup and restore of the channel files: lamedb and all bouquet files."""
import gzip
import hashlib
import json
import re
import secrets
import time
from pathlib import Path

from .fsutil import atomic_write, read_stored, refuse_symlink

NAMES = re.compile(r"lamedb5?|bouquets\.(tv|radio)|userbouquet\.[A-Za-z0-9_.+-]{1,100}\.(tv|radio)")
MANAGED = "userbouquet.sbm_"
IDENT = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")
KEEP = 20


def _files(directory: Path) -> list:
    return sorted(p for p in directory.iterdir() if NAMES.fullmatch(p.name) and p.is_file() and not p.is_symlink())


class Snapshots:
    def __init__(self, enigma_dir: Path, data_dir: Path):
        self.target = Path(enigma_dir)
        self.root = Path(data_dir) / "snapshots"

    def create(self, reason: str = "manuell") -> dict:
        files = _files(self.target)
        if not files:
            raise ValueError("Keine Senderdateien gefunden")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        ident = time.strftime("%Y%m%d-%H%M%S-", time.gmtime()) + secrets.token_hex(3)
        directory = self.root / ident
        directory.mkdir(mode=0o700)
        entries = []
        for path in files:
            data = path.read_bytes()
            atomic_write(directory / (path.name + ".gz"), gzip.compress(data))
            entries.append({"name": path.name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "gzip": True})
        manifest = {"id": ident, "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "reason": reason, "files": entries}
        atomic_write(directory / "manifest.json", json.dumps(manifest).encode())  # last: marks it complete
        self._prune(keep=ident)
        return manifest

    def list(self) -> list:
        result = []
        for directory in sorted(self.root.glob("*"), reverse=True):
            try:
                result.append(json.loads((directory / "manifest.json").read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        return result

    def _load(self, ident: str) -> dict:
        """Read and verify all files of a snapshot before anything is written."""
        if not IDENT.fullmatch(ident or "") or not (self.root / ident / "manifest.json").is_file():
            raise ValueError("Unbekannte Sicherung")
        manifest = json.loads((self.root / ident / "manifest.json").read_text(encoding="utf-8"))
        data = {}
        for entry in manifest["files"]:
            if not NAMES.fullmatch(entry["name"]):
                raise ValueError("Sicherung enthält unzulässige Datei")
            content = read_stored(self.root / ident / entry["name"], entry.get("gzip", False))
            if hashlib.sha256(content).hexdigest() != entry["sha256"]:
                raise ValueError("Sicherung ist beschädigt: " + entry["name"])
            data[entry["name"]] = content
        return data

    def _write(self, data: dict) -> None:
        # Bouquets before the indexes that reference them.
        for name in sorted(data, key=lambda n: n.startswith("bouquets.")):
            path = self.target / name
            refuse_symlink(path)
            mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
            atomic_write(path, data[name], mode)
        # Only bouquets of this application are removed; foreign files stay.
        for path in _files(self.target):
            if path.name.startswith(MANAGED) and path.name not in data:
                path.unlink()

    def restore(self, ident: str) -> str:
        """Restore a snapshot. The current state is saved first and written back on failure."""
        data = self._load(ident)
        before = self.create("vor Wiederherstellung")["id"]
        try:
            self._write(data)
        except BaseException:
            self._write(self._load(before))
            raise
        return before

    def _prune(self, keep: str) -> None:
        for item in self.list()[KEEP:]:
            if item["id"] == keep:
                continue
            directory = self.root / item["id"]
            for path in directory.iterdir():
                path.unlink()
            directory.rmdir()
