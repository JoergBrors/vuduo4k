"""Read the bouquets that already exist on the receiver. Nothing is ever written here."""
import re
from pathlib import Path

from .fsutil import refuse_symlink

INDEX = {"tv": "bouquets.tv", "radio": "bouquets.radio"}
FILE = re.compile(r'FROM BOUQUET "((?:user|sub)bouquet\.[^"/\\]{1,100}\.(?:tv|radio))"')
MAX_BYTES = 2 * 1024 * 1024


def _lines(path: Path) -> list:
    try:
        refuse_symlink(path)
        if path.stat().st_size > MAX_BYTES:
            return []
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except (OSError, ValueError):
        return []


def _key(reference: str):
    """SID, TSID, ONID and namespace of a DVB service reference; None for anything else."""
    parts = reference.split(":")
    if len(parts) < 10 or parts[0] != "1" or parts[1] != "0":
        return None  # markers, sub-bouquets, streams
    if len(parts) > 10 and "//" in parts[10]:
        return None
    try:
        return tuple(int(p, 16) for p in parts[3:7])
    except ValueError:
        return None


def read(enigma_dir: Path, services: dict) -> list:
    """[{file, name, kind, refs, skipped, managed}] in the order of the receiver."""
    known = {_key(ref): ref for ref in services}
    known.pop(None, None)
    result = []
    for kind, index in INDEX.items():
        for line in _lines(Path(enigma_dir) / index):
            match = FILE.search(line)
            if not match:
                continue
            filename = match.group(1)
            name, refs, skipped = filename, [], 0
            for entry in _lines(Path(enigma_dir) / filename):
                if entry.startswith("#NAME "):
                    name = entry[6:].strip()[:100]
                elif entry.startswith("#SERVICE"):
                    ref = known.get(_key(entry[8:].lstrip(": ").strip()))
                    if ref:
                        refs.append(ref)
                    else:
                        skipped += 1
            result.append({"file": filename, "name": name, "kind": kind, "refs": list(dict.fromkeys(refs)),
                           "skipped": skipped, "managed": filename.startswith("userbouquet.sbm_")})
    return result
