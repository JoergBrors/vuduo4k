#!/usr/bin/env python3
"""Static IPK validation: structure, metadata, permissions, scripts, checksum."""
import hashlib
import io
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sbm import __version__  # noqa: E402

EXECUTABLE = {"etc/init.d/smartbouquetmanager", "usr/bin/smartbouquetmanager"}
ALLOWED = ("opt/smartbouquetmanager/", "etc/init.d/smartbouquetmanager", "etc/default/smartbouquetmanager",
           "usr/bin/smartbouquetmanager")
SCRIPTS = {"postinst", "prerm", "postrm"}


def ar_members(data: bytes) -> dict:
    if data[:8] != b"!<arch>\n":
        raise ValueError("Kein ar-Archiv")
    result, offset = {}, 8
    while offset < len(data):
        header = data[offset:offset + 60]
        if len(header) != 60 or header[58:] != b"`\n":
            raise ValueError("Beschädigter ar-Header")
        size = int(header[48:58])
        result[header[:16].decode().strip().rstrip("/")] = data[offset + 60:offset + 60 + size]
        offset += 60 + size + size % 2
    return result


def tar_members(data: bytes) -> dict:
    result = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar:
            name = member.name[2:] if member.name.startswith("./") else member.name
            if ".." in name.split("/") or name.startswith("/") or not (member.isfile() or member.isdir()):
                raise ValueError(f"Unzulässiger Eintrag: {member.name}")
            if member.uid or member.gid or member.mode & 0o7022:
                raise ValueError(f"Besitzer oder Rechte unzulässig: {member.name}")
            if member.isfile():
                stream = tar.extractfile(member)
                assert stream is not None  # noqa: S101 - guaranteed for regular files
                result[name] = (member.mode, stream.read())
    return result


def control_fields(text: str) -> dict:
    return dict(line.split(": ", 1) for line in text.splitlines() if ": " in line and not line.startswith(" "))


def validate(path: Path) -> dict:
    package = path.read_bytes()
    outer = ar_members(package)
    if list(outer) != ["debian-binary", "control.tar.gz", "data.tar.gz"] or outer["debian-binary"] != b"2.0\n":
        raise ValueError(f"Falsche Paketstruktur: {list(outer)}")
    control, data = tar_members(outer["control.tar.gz"]), tar_members(outer["data.tar.gz"])
    if set(control) != SCRIPTS | {"control", "conffiles"}:
        raise ValueError(f"Unerwartete Steuerdateien: {sorted(control)}")
    fields = control_fields(control["control"][1].decode())
    expected = {"Package": "smartbouquetmanager", "Version": __version__, "Architecture": "all"}
    for key, value in expected.items():
        if fields.get(key) != value:
            raise ValueError(f"{key} ist {fields.get(key)!r}, erwartet {value!r}")
    if not re.search(r"\bpython3-core\b", fields.get("Depends", "")):
        raise ValueError("Depends unvollständig")
    for script in SCRIPTS:
        mode, content = control[script]
        if mode != 0o755 or not content.startswith(b"#!/bin/sh\n"):
            raise ValueError(f"Skript ungültig: {script}")
        subprocess.run(["sh", "-n"], input=content, check=True)
    for name, (mode, _) in data.items():
        if not name.startswith(ALLOWED):
            raise ValueError(f"Datei außerhalb erlaubter Pfade: {name}")
        if mode != (0o755 if name in EXECUTABLE else 0o644):
            raise ValueError(f"Rechte falsch: {name} {oct(mode)}")
    for name in EXECUTABLE | {"opt/smartbouquetmanager/sbm/__main__.py", "opt/smartbouquetmanager/sbm/static/app.js"}:
        if name not in data:
            raise ValueError(f"Datei fehlt: {name}")
    for line in control["conffiles"][1].decode().split():
        if line.lstrip("/") not in data:
            raise ValueError(f"conffile nicht enthalten: {line}")
    sums = path.with_name("SHA256SUMS")
    if sums.read_text().split() != [hashlib.sha256(package).hexdigest(), path.name]:
        raise ValueError("SHA256SUMS passt nicht")
    return {"fields": fields, "files": sorted(data)}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "smartbouquetmanager.ipk"
    try:
        result = validate(target)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"IPK ungültig: {error}")
    print(f"IPK gültig: {result['fields']['Version']}, {len(result['files'])} Dateien")
