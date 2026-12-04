#!/usr/bin/env python3
"""Official OpenATV rootfs as an offline ARM32 userspace for install tests.

Usage: openatv_env.py {fetch|import|test|update-lock}
Userspace only: no Enigma2 process, kernel, drivers, tuner or boot sequence.
"""
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "packaging" / "openatv" / "openatv.lock.json"
CACHE = Path(os.environ.get("SBM_CACHE", Path.home() / ".cache" / "smartbouquetmanager")) / "openatv"
INDEX = "https://images.mynonpublic.com/openatv/json/vuduo4k"
AGENT = {"User-Agent": "smartbouquetmanager-ci"}


def lock() -> dict:
    return json.loads(LOCK.read_text())


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, target: Path) -> None:
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as response:
        with open(partial, "wb") as stream:
            while block := response.read(1 << 20):
                stream.write(block)
    partial.replace(target)


def fetch() -> Path:
    data = lock()
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / data["image"]
    if not target.is_file():
        try:
            download(data["url"], target)
        except OSError as error:
            sys.exit(f"Image nicht ladbar ({error}). Alte Tagesbuilds werden entfernt: "
                     "'tools/openatv_env.py update-lock' ausführen und die Änderung prüfen.")
    if digest(target) != data["sha256"]:
        sys.exit(f"SHA256 weicht ab, Datei nicht verwendet: {target}")
    return target


def tag() -> str:
    return "sbm-openatv-rootfs:" + lock()["sha256"][:12]


def import_image() -> str:
    name = tag()
    if subprocess.run(["docker", "image", "inspect", name], capture_output=True).returncode == 0:
        return name
    data = lock()
    with zipfile.ZipFile(fetch()) as archive, archive.open(data["rootfs_member"]) as rootfs:
        process = subprocess.Popen(["docker", "import", "--platform", data["platform"], "-", name],
                                   stdin=subprocess.PIPE)
        assert process.stdin is not None  # noqa: S101
        while block := rootfs.read(1 << 20):
            process.stdin.write(block)
        process.stdin.close()
        if process.wait():
            sys.exit("docker import fehlgeschlagen")
    return name


def test(package_dir: Path) -> int:
    """Install, run, upgrade and remove the IPK with the image's own opkg, offline."""
    command = ["docker", "run", "--rm", "--network", "none", "--platform", lock()["platform"],
               "-v", f"{package_dir.resolve()}:/pkg:ro",
               "-v", f"{ROOT / 'tools' / 'rootfs_test.sh'}:/rootfs_test.sh:ro",
               "-v", f"{ROOT / 'tools' / 'rootfs_deps.py'}:/rootfs_deps.py:ro",
               import_image(), "/bin/sh", "/rootfs_test.sh"]
    return subprocess.run(command, timeout=1200).returncode


def update_lock() -> None:
    with urllib.request.urlopen(urllib.request.Request(INDEX, headers=AGENT), timeout=60) as response:
        builds = json.load(response)["8.0 release"].values()
    newest = max(builds, key=lambda b: b["date"])
    name = newest["link"].rsplit("/", 1)[1]
    if not name.startswith("openatv-8.0.1-vuduo4k-") or not newest["link"].startswith("https://images.mynonpublic.com/"):
        sys.exit(f"Unerwarteter Eintrag im Index: {newest['link']}")
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / name
    download(newest["link"], target)
    data = dict(lock(), image=name, url=newest["link"], size=target.stat().st_size, sha256=digest(target))
    LOCK.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Lock aktualisiert auf {name}; Änderung prüfen und committen.")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "fetch":
        print(fetch())
    elif action == "import":
        print(import_image())
    elif action == "test":
        sys.exit(test(Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "dist"))
    elif action == "update-lock":
        update_lock()
    else:
        sys.exit(__doc__)
