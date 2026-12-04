#!/usr/bin/env python3
"""Reproducible IPK build (gzip tar format) with SHA256SUMS."""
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


def build(output: Path) -> Path:
    control = ROOT / "packaging" / "control"
    meta = [("control", 0o644, (control / "control").read_text().replace("@VERSION@", __version__).encode()),
            ("conffiles", 0o644, (control / "conffiles").read_bytes())]
    meta += [(n, 0o755, (control / n).read_bytes()) for n in ("postinst", "prerm", "postrm")]
    package = archive([("debian-binary", 0o644, b"2.0\n"), ("control.tar.gz", 0o644, archive(meta)),
                       ("data.tar.gz", 0o644, archive(list(data_entries())))])
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{NAME}.ipk"
    target.write_bytes(package)
    (output / "SHA256SUMS").write_text(f"{hashlib.sha256(package).hexdigest()}  {target.name}\n")
    return target


if __name__ == "__main__":
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"))
