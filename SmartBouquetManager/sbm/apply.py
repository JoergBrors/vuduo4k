"""Plan, back up, apply and roll back bouquet changes.

Only files named userbouquet.sbm_* and their entries in bouquets.tv/.radio are
managed. Everything else is preserved byte for byte.
"""
import contextlib
import fcntl
import gzip
import hashlib
import json
import re
import secrets
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from .enigma2 import render_bouquet
from .fsutil import atomic_write, read_stored, refuse_symlink

PREFIX = "userbouquet.sbm_"
MANAGED = re.compile(r"userbouquet\.sbm_[a-z0-9]{1,32}\.(tv|radio)")
INDEX = {"tv": "bouquets.tv", "radio": "bouquets.radio"}
SERVICE_TYPE = {"tv": 1, "radio": 2}
KEEP_BACKUPS = 20


class Conflict(Exception):
    """The receiver files changed since the plan or backup was made."""


def _read(path: Path) -> Optional[bytes]:
    refuse_symlink(path)
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _digest(data: Optional[bytes]) -> Optional[str]:
    return None if data is None else hashlib.sha256(data).hexdigest()


def index_line(kind: str, filename: str) -> str:
    return f'#SERVICE 1:7:{SERVICE_TYPE[kind]}:0:0:0:0:0:0:0:FROM BOUQUET "{filename}" ORDER BY bouquet'


def merge_index(existing: bytes, kind: str, filenames: List[str]) -> bytes:
    """Keep foreign lines unchanged; replace only our entries (appended)."""
    lines = existing.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    result, skip_description = [], False
    for line in lines:
        if line.startswith(b"#SERVICE") and PREFIX.encode() in line:
            skip_description = True
            continue
        if skip_description and line.startswith(b"#DESCRIPTION"):
            continue
        skip_description = False
        result.append(line)
    result += [index_line(kind, name).encode() for name in filenames]
    return b"\n".join(result) + b"\n"


class Applier:
    def __init__(self, enigma_dir: Path, data_dir: Path):
        self.target = Path(enigma_dir)
        self.backups = Path(data_dir) / "backups"
        self.backups.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lockfile = Path(data_dir) / "apply.lock"

    @contextlib.contextmanager
    def lock(self):
        with open(self.lockfile, "a") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Conflict("Eine andere Übernahme läuft") from None
            yield

    def _check_name(self, name: str) -> None:
        if name not in INDEX.values() and not MANAGED.fullmatch(name):
            raise ValueError("Datei wird nicht verwaltet")

    def plan(self, bouquets: List[dict], services) -> dict:
        wanted: Dict[str, bytes] = {}
        names: Dict[str, List[str]] = {"tv": [], "radio": []}
        for bouquet in bouquets:
            kind = bouquet["kind"]
            filename = f"{PREFIX}{bouquet['id']}.{kind}"
            self._check_name(filename)
            if any(ref in services and services[ref].kind != kind for ref in bouquet["refs"]):
                raise ValueError(f"Bouquet {bouquet['name']}: TV und Radio gemischt")
            try:
                wanted[filename] = render_bouquet(bouquet["name"], bouquet["refs"], services).encode("utf-8")
            except ValueError as error:
                raise ValueError(f"Bouquet {bouquet['name']}: {error}") from None
            names[kind].append(filename)
        changes: List[Tuple[str, Optional[bytes], Optional[bytes]]] = []
        existing = sorted(p.name for p in self.target.glob(PREFIX + "*") if MANAGED.fullmatch(p.name))
        for filename in sorted(set(wanted) | set(existing)):
            changes.append((filename, _read(self.target / filename), wanted.get(filename)))
        for kind, index in INDEX.items():
            old = _read(self.target / index)
            if old is None:
                if names[kind]:
                    raise ValueError(f"{index} fehlt; es wird nichts verändert")
                continue
            merged = merge_index(old, kind, names[kind])
            if names[kind] or PREFIX.encode() in old:
                changes.append((index, old, merged))
        files = []
        for filename, old, new in changes:  # new is None for deletions
            if old == new:
                continue
            action = "create" if old is None else "delete" if new is None else "update"
            files.append({"name": filename, "action": action, "before": _digest(old), "after": _digest(new),
                          "old": None if old is None else old.decode("utf-8", "replace"),
                          "new": None if new is None else new.decode("utf-8", "surrogateescape")})
        fingerprint = json.dumps([[f["name"], f["before"], f["after"]] for f in files])
        return {"id": hashlib.sha256(fingerprint.encode()).hexdigest()[:20], "files": files}

    def _put(self, name: str, data: Optional[bytes], mode: int = 0o644) -> None:
        self._check_name(name)
        path = self.target / name
        refuse_symlink(path)
        if data is None:
            with contextlib.suppress(FileNotFoundError):
                path.unlink()
        else:
            if path.exists():
                mode = path.stat().st_mode & 0o777
            atomic_write(path, data, mode)

    def _manifest(self, directory: Path) -> dict:
        return json.loads((directory / "manifest.json").read_text(encoding="utf-8"))

    def _save_manifest(self, directory: Path, manifest: dict) -> None:
        atomic_write(directory / "manifest.json", json.dumps(manifest).encode())

    def _revert(self, directory: Path, manifest: dict) -> None:
        # Index files first so they never point at an already deleted bouquet.
        for entry in sorted(manifest["files"], key=lambda f: f["name"] not in INDEX.values()):
            data = None if entry["before"] is None else read_stored(directory / entry["name"], manifest.get("gzip", False))
            if _digest(data) != entry["before"]:
                raise ValueError("Backup ist beschädigt: " + entry["name"])
            self._put(entry["name"], data)

    def apply(self, plan: dict, verify: Optional[Callable[[], None]] = None) -> str:
        with self.lock():
            for entry in plan["files"]:
                if _digest(_read(self.target / entry["name"])) != entry["before"]:
                    raise Conflict("Dateien wurden zwischenzeitlich geändert; bitte neu planen")
            if not plan["files"]:
                raise ValueError("Keine Änderungen")
            backup_id = time.strftime("%Y%m%d-%H%M%S-", time.gmtime()) + secrets.token_hex(3)
            directory = self.backups / backup_id
            directory.mkdir(mode=0o700)
            manifest = {"id": backup_id, "state": "applying", "gzip": True,
                        "files": [{k: f[k] for k in ("name", "action", "before", "after")} for f in plan["files"]]}
            for entry in plan["files"]:
                data = _read(self.target / entry["name"])
                if data is not None:
                    atomic_write(directory / (entry["name"] + ".gz"), gzip.compress(data))
            self._save_manifest(directory, manifest)  # journal before first write
            try:
                # Bouquet files before the index that references them, deletions last.
                order = sorted(plan["files"], key=lambda f: (f["action"] == "delete", f["name"] in INDEX.values()))
                for entry in order:
                    new = None if entry["new"] is None else entry["new"].encode("utf-8", "surrogateescape")
                    self._put(entry["name"], new)
                    if _digest(_read(self.target / entry["name"])) != entry["after"]:
                        raise OSError("Verifikation fehlgeschlagen: " + entry["name"])
                if verify:
                    verify()
            except BaseException:
                self._revert(directory, manifest)
                manifest["state"] = "rolled_back"
                self._save_manifest(directory, manifest)
                raise
            manifest["state"] = "applied"
            self._save_manifest(directory, manifest)
            self._prune()
            return backup_id

    def recover(self) -> List[str]:
        """Undo transactions interrupted by a crash or power loss."""
        recovered = []
        with self.lock():
            for item in self.list():
                if item["state"] == "applying":
                    directory = self.backups / item["id"]
                    manifest = self._manifest(directory)
                    self._revert(directory, manifest)
                    manifest["state"] = "rolled_back"
                    self._save_manifest(directory, manifest)
                    recovered.append(item["id"])
        return recovered

    def list(self) -> List[dict]:
        result = []
        for directory in sorted(self.backups.iterdir(), reverse=True):
            try:
                result.append(self._manifest(directory))
            except (OSError, ValueError):
                continue  # incomplete backup: nothing was written to the receiver
        return result

    def restore(self, backup_id: str, force: bool = False) -> None:
        if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{6}", backup_id or ""):
            raise ValueError("Unbekanntes Backup")
        directory = self.backups / backup_id
        if not directory.is_dir():
            raise ValueError("Unbekanntes Backup")
        with self.lock():
            manifest = self._manifest(directory)
            for entry in manifest["files"]:
                self._check_name(entry["name"])
                if not force and _digest(_read(self.target / entry["name"])) != entry["after"]:
                    raise Conflict("Dateien wurden nach diesem Backup geändert: " + entry["name"])
            self._revert(directory, manifest)
            manifest["state"] = "restored"
            self._save_manifest(directory, manifest)

    def _prune(self) -> None:
        for item in self.list()[KEEP_BACKUPS:]:
            directory = self.backups / item["id"]
            for path in directory.iterdir():
                path.unlink()
            directory.rmdir()
