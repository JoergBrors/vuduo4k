#!/usr/bin/env python3
"""Reproducible IPK build with SHA256SUMS.

Container layout as found in the OpenATV feeds:
an `ar` archive with debian-binary, control.tar.gz and data.tar.gz.
"""
import gzip
import hashlib
import io
import os
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sbm import __version__  # noqa: E402

NAME = "smartbouquetmanager"
EPOCH = int(os.environ.get("SOURCE_DATE_EPOCH", "0"))


def archive(entries) -> bytes:
    """entries: [(path, mode, bytes)] -> deterministic tar.gz."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as tar:
        directories = set()
        for path, mode, data in sorted(entries):
            parts = path.split("/")[:-1]
            for i in range(len(parts)):
                directory = "/".join(parts[: i + 1])
                if directory not in directories:
                    directories.add(directory)
                    tar.addfile(info("./" + directory, 0o755, directory=True))
            item = info("./" + path, mode)
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=EPOCH) as stream:
        stream.write(raw.getvalue())
    return out.getvalue()


def ar_archive(entries) -> bytes:
    """Deterministic GNU-style ar archive: [(name, bytes)]."""
    out = io.BytesIO()
    out.write(b"!<arch>\n")
    for name, data in entries:
        header = f"{name + '/':<16}{EPOCH:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n"
        out.write(header.encode("ascii") + data + (b"\n" if len(data) % 2 else b""))
    return out.getvalue()


def info(name: str, mode: int, directory: bool = False) -> tarfile.TarInfo:
    item = tarfile.TarInfo(name)
    item.mode, item.mtime = mode, EPOCH
    item.uid = item.gid = 0
    item.uname = item.gname = "root"
    if directory:
        item.type = tarfile.DIRTYPE
    return item


def data_entries():
    prefix = f"opt/{NAME}/"
    sources = sorted((ROOT / "sbm").glob("*.py")) + sorted((ROOT / "sbm" / "static").iterdir())
    for path in sources + [ROOT / "app.py", ROOT / "astra.py"]:
        yield prefix + path.relative_to(ROOT).as_posix(), 0o644, path.read_bytes()
    files = ROOT / "packaging" / "files"
    yield f"etc/init.d/{NAME}", 0o755, (files / "init").read_bytes()
    yield f"etc/default/{NAME}", 0o644, (files / "default").read_bytes()
    yield f"usr/bin/{NAME}", 0o755, (files / "launcher").read_bytes()


SCAN_NAME = "smartbouquetmanager-scan"
SCAN_PATH = "usr/lib/enigma2/python/Plugins/Extensions/SmartBouquetScan/"


def build_scan(output: Path, version: str = __version__) -> Path:
    """Optional Enigma2 plugin for the background scan, as its own package."""
    control = ROOT / "packaging" / "scan"
    meta = [("control", 0o644, (control / "control").read_text().replace("@VERSION@", version).encode()),
            ("postinst", 0o755, (control / "postinst").read_bytes()),
            ("postrm", 0o755, (control / "postrm").read_bytes())]
    sources = sorted((ROOT / "enigma2plugin" / "SmartBouquetScan").glob("*.py"))
    data = [(SCAN_PATH + p.name, 0o644, p.read_bytes()) for p in sources]
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{SCAN_NAME}.ipk"
    target.write_bytes(ar_archive([("debian-binary", b"2.0\n"), ("control.tar.gz", archive(meta)),
                                   ("data.tar.gz", archive(data))]))
    return target


def build(output: Path, version: str = __version__) -> Path:
    control = ROOT / "packaging" / "control"
    meta = [("control", 0o644, (control / "control").read_text().replace("@VERSION@", version).encode()),
            ("conffiles", 0o644, (control / "conffiles").read_bytes())]
    meta += [(n, 0o755, (control / n).read_bytes()) for n in ("postinst", "prerm", "postrm")]
    package = ar_archive([("debian-binary", b"2.0\n"), ("control.tar.gz", archive(meta)),
                          ("data.tar.gz", archive(list(data_entries())))])
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{NAME}.ipk"
    target.write_bytes(package)
    (output / "SHA256SUMS").write_text(f"{hashlib.sha256(package).hexdigest()}  {target.name}\n")
    return target


if __name__ == "__main__":
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"
    print(build(destination))
    print(build_scan(destination))
