#!/usr/bin/env python3
"""Official OpenATV rootfs as an offline ARM32 userspace for install tests.

Usage: openatv_env.py {fetch|import|test|arm-test|start|stop|smoke|update-lock}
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

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
APP = REPO / "SmartBouquetManager"
LOCK = HERE / "openatv.lock.json"
RUN = REPO / ".devrun"
CONTAINER = "sbm-emulator"
EMULATOR_PORT = int(os.environ.get("SBM_EMULATOR_PORT", "8091"))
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
                     "'Emulator/openatv_env.py update-lock' ausführen und die Änderung prüfen.")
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
    """Install, run, reinstall, upgrade and remove the IPK with the image's own opkg, offline."""
    import tempfile
    with tempfile.TemporaryDirectory() as upgrade:
        build_upgrade(Path(upgrade))
        return run_rootfs_test(package_dir, Path(upgrade))


def build_upgrade(output: Path) -> None:
    """Same sources with a higher version number, only to exercise `opkg` upgrades."""
    sys.path.insert(0, str(APP / "packaging"))
    sys.path.insert(0, str(APP))
    sys.dont_write_bytecode = True
    import build
    from sbm import __version__
    build.build(output, __version__ + "+upgradetest")
    output.chmod(0o755)


def run_rootfs_test(package_dir: Path, upgrade_dir: Path) -> int:
    command = ["docker", "run", "--rm", "--network", "none", "--platform", lock()["platform"],
               "-v", f"{package_dir.resolve()}:/pkg:ro",
               "-v", f"{upgrade_dir.resolve()}:/upgrade:ro",
               "-v", f"{HERE / 'rootfs_test.sh'}:/rootfs_test.sh:ro",
               "-v", f"{HERE / 'rootfs_deps.py'}:/rootfs_deps.py:ro",
               import_image(), "/bin/sh", "/rootfs_test.sh"]
    return subprocess.run(command, timeout=1200).returncode


def arm_test() -> int:
    """Run the standard-library test suite on the image's own Python (ARM32)."""
    # test_packaging and test_hil exercise host tooling, not the receiver runtime.
    modules = ["tests." + name for name in ("test_app", "test_astra", "test_matching_rules", "test_apply",
                                            "test_web", "test_misc", "test_receiver_contract", "test_astra_source",
                                            "test_templates_snapshots", "test_scan", "test_planner", "test_receiver_bouquets",
                                                     "test_scan_plugin")]
    command = ["docker", "run", "--rm", "--network", "none", "--platform", lock()["platform"],
               "-e", "PYTHONDONTWRITEBYTECODE=1"]
    for name in ("sbm", "tests", "enigma2plugin", "app.py", "astra.py"):  # never the repository root
        command += ["-v", f"{APP / name}:/app/{name}:ro"]
    command += ["-w", "/app", import_image(), "python3", "-m", "unittest", *modules]
    return subprocess.run(command, timeout=1200).returncode


def docker(*args: str, check: bool = True, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=check, capture_output=True, text=True, timeout=600, **kwargs)


def start(package_dir: Path) -> None:
    """Long-running container: IPK installed with opkg, web UI on localhost only."""
    import secrets
    stop()
    RUN.mkdir(mode=0o700, exist_ok=True)
    password = secrets.token_urlsafe(15)
    secret = RUN / "emulator.password"
    secret.touch(mode=0o600)
    secret.write_text(password + "\n")
    docker("run", "-d", "--name", CONTAINER, "--platform", lock()["platform"],
           "-p", f"127.0.0.1:{EMULATOR_PORT}:8090", import_image(), "/bin/sh", "-c", "exec sleep 2147483647")
    docker("cp", str(package_dir / "smartbouquetmanager.ipk"), f"{CONTAINER}:/tmp/sbm.ipk")
    sys.path.insert(0, str(REPO / "tools"))
    import devenv
    data = devenv.prepare(os.environ.get("SBM_SYNTHETIC") == "1")
    docker("exec", CONTAINER, "mkdir", "-p", "/etc/enigma2", "/etc/tuxbox")
    docker("cp", f"{data}/.", f"{CONTAINER}:/etc/enigma2")
    satellites = devenv.DATA / "tuxbox" / "satellites.xml"
    if satellites.is_file():
        docker("cp", str(satellites), f"{CONTAINER}:/etc/tuxbox/satellites.xml")
    setup = """set -e
/etc/init.d/populate-volatile.sh start >/dev/null 2>&1 || true
opkg configure >/dev/null 2>&1 || true
/etc/init.d/populate-volatile.sh update >/dev/null 2>&1 || true
opkg install /tmp/sbm.ipk
/etc/init.d/smartbouquetmanager stop
echo 'SBM_OPTIONS="--bind 0.0.0.0 --port 8090 --host-name localhost --allow-plaintext-lan --no-openwebif"' \
  >/etc/default/smartbouquetmanager
read -r password
printf %s "$password" | PYTHONPATH=/opt/smartbouquetmanager python3 -c '
import sys
from pathlib import Path
from sbm import auth
from sbm.store import Store
Store(Path("/etc/smartbouquetmanager")).save("auth", auth.hash_password(sys.stdin.read()))'
/etc/init.d/smartbouquetmanager start"""
    result = docker("exec", "-i", CONTAINER, "/bin/sh", "-c", setup, input=password + "\n", check=False)
    if result.returncode:
        sys.exit("Emulatorstart fehlgeschlagen:\n" + result.stdout + result.stderr)
    wait_health()
    print(f"Emulator läuft: http://127.0.0.1:{EMULATOR_PORT}  Passwort: .devrun/emulator.password")


def wait_health() -> None:
    import time
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{EMULATOR_PORT}/api/v1/health", timeout=3) as response:
                if json.load(response).get("status") == "ok":
                    return
        except (OSError, ValueError):
            pass
        time.sleep(1)
    sys.exit("Emulator antwortet nicht")


def stop() -> None:
    docker("rm", "-f", CONTAINER, check=False)


class Client:
    def __init__(self) -> None:
        self.base = f"http://127.0.0.1:{EMULATOR_PORT}/api/v1/"
        self.headers: dict = {}

    def call(self, path: str, body=None, raw: bytes = b""):
        data = raw or (None if body is None else json.dumps(body).encode())
        headers = dict(self.headers)
        if data is not None:
            headers["Content-Type"] = "application/octet-stream" if raw else "application/json"
        request = urllib.request.Request(self.base + path, data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response), response.headers


def smoke() -> int:
    """End-to-end API run against the emulator: login, import, bouquet, apply, restore.

    Imports SYNTHETIC channel data, so start with SBM_SYNTHETIC=1.
    """
    sys.path.insert(0, str(APP))
    from tests import fixtures
    wait_health()
    client = Client()
    password = (RUN / "emulator.password").read_text().strip()
    body, headers = client.call("login", {"password": password})
    client.headers = {"Cookie": headers["Set-Cookie"].split(";")[0], "X-CSRF-Token": body["csrf"]}
    imported, _ = client.call("imports/xlsx?commit=1", raw=fixtures.xlsx(fixtures.CHANNEL_ROWS))
    services, _ = client.call("services?access=fta&kind=tv")
    if services["total"] != 2:
        sys.exit("smoke braucht synthetische Daten: SBM_SYNTHETIC=1 make emulator-start")
    state, _ = client.call("bouquets")
    items = [{"name": "Emulator", "kind": "tv", "refs": [r["ref"] for r in services["items"]]}]
    client.call("bouquets", {"revision": state["revision"], "items": items})
    plan, _ = client.call("plans", {})
    applied, _ = client.call("apply", {"plan_id": plan["id"], "approved": True, "no_recording": True})
    files = docker("exec", CONTAINER, "sh", "-c", "ls /etc/enigma2").stdout
    if "userbouquet.sbm_" not in files:
        sys.exit("apply hat keine Bouquetdatei geschrieben")
    client.call("restore", {"backup_id": applied["backup"], "approved": True, "no_recording": True})
    if "userbouquet.sbm_" in docker("exec", CONTAINER, "sh", "-c", "ls /etc/enigma2").stdout:
        sys.exit("restore hat die Bouquetdatei nicht entfernt")
    diagnostics, _ = client.call("diagnostics")
    print(f"EMULATOR-TEST-OK: {imported['channels']} synthetische Sender, apply/restore, "
          f"Python {diagnostics['python']} auf {diagnostics['machine']}")
    return 0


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
        sys.exit(test(Path(sys.argv[2]) if len(sys.argv) > 2 else APP / "dist"))
    elif action == "arm-test":
        sys.exit(arm_test())
    elif action == "start":
        start(APP / "dist")
    elif action == "stop":
        stop()
    elif action == "smoke":
        sys.exit(smoke())
    elif action == "update-lock":
        update_lock()
    else:
        sys.exit(__doc__)
