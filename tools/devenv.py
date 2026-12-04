#!/usr/bin/env python3
"""Local development helper: data preparation, start/stop, data check.

Usage: devenv.py {prepare|start|stop|status|data-check} [--synthetic]
Originals are only read; the application works on a copy under .devrun/.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "SmartBouquetManager"
sys.path.insert(0, str(APP))
sys.dont_write_bytecode = True

DATA = Path(os.environ.get("SBM_LOCAL_DATA", ROOT / "local-data"))
RUN = ROOT / ".devrun"
PORT = int(os.environ.get("SBM_PORT", "8090"))
PATTERNS = ("lamedb", "lamedb5", "bouquets.tv", "bouquets.radio", "userbouquet.*")


def original_dir():
    """local-data/enigma2, or a lamedb lying in the repository root."""
    for directory in (DATA / "enigma2", ROOT):
        if any((directory / name).is_file() for name in ("lamedb", "lamedb5")):
            return directory
    return None


def astra_files():
    folder = DATA / "astra"
    return sorted(p for p in folder.glob("*") if p.suffix.lower() in (".xlsx", ".json")) if folder.is_dir() else []


def prepare(synthetic: bool = False) -> Path:
    from tests import fixtures
    target = RUN / "enigma2"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True, mode=0o700)
    RUN.chmod(0o700)
    source = None if synthetic else original_dir()
    if source is None:
        fixtures.enigma_dir(target)
        print("Daten: SYNTHETISCH")
    else:
        for pattern in PATTERNS:
            for path in source.glob(pattern):
                if path.is_file() and not path.is_symlink():
                    shutil.copy2(path, target / path.name)
        # Minimal index files so that apply can be tried; only in the copy.
        for kind in ("tv", "radio"):
            index = target / f"bouquets.{kind}"
            if not index.exists():
                index.write_text(f"#NAME User - bouquets ({kind.upper()})\n")
                print(f"Hinweis: bouquets.{kind} fehlt im Original; leere Datei in der Arbeitskopie")
        print(f"Daten: Kopie der Originale aus {source}")
    return target


def health(port: int = PORT) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=1) as response:
            return json.load(response).get("status") == "ok"
    except (OSError, ValueError):
        return False


def running_pid():
    try:
        pid = int((RUN / "server.pid").read_text())
    except (OSError, ValueError):
        return None
    command = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    return pid if "-m sbm" in command else None  # guard against a reused PID


def start(synthetic: bool) -> int:
    if running_pid():
        print(f"Läuft bereits: http://127.0.0.1:{PORT}")
        return 0
    if health():
        print(f"Port {PORT} ist durch einen anderen Prozess belegt (SBM_PORT setzen)")
        return 1
    directory = prepare(synthetic)
    with open(RUN / "server.log", "w") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "sbm", "--directory", str(directory), "--data", str(RUN / "state"),
             "--port", str(PORT), "--no-openwebif"],
            cwd=APP, stdout=log, stderr=log, start_new_session=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    (RUN / "server.pid").write_text(str(process.pid))
    for _ in range(50):
        if process.poll() is not None:
            break
        if health():
            print(f"Gestartet: http://127.0.0.1:{PORT}  (Log: .devrun/server.log, Ende: make stop)")
            return 0
        time.sleep(0.2)
    print((RUN / "server.log").read_text())
    return 1


def stop() -> int:
    pid = running_pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
        print("Gestoppt")
    else:
        print("Kein laufender Entwicklungsserver")
    (RUN / "server.pid").unlink(missing_ok=True)
    return 0


def satellites(path: Path) -> dict:
    root = ET.parse(path).getroot()  # noqa: S314 - the developer's own receiver file
    return {sat.get("name", "?"): len(sat.findall("transponder")) for sat in root.findall("sat") if sat.get("position") == "192"}


def data_check() -> int:
    """Parse all local originals. Prints counts only, no channel names."""
    from sbm import astra
    from sbm.enigma2 import parse_lamedb
    from sbm.matching import Matcher
    source, failed, services, found = original_dir(), False, None, False
    for name in ("lamedb", "lamedb5"):
        if source and (source / name).is_file():
            found = True
            try:
                db = parse_lamedb(source / name)
                services = services or db.services
                print(f"{name}: v{db.version}, {len(db.services)} Dienste 19,2°E, "
                      f"{len(db.transponders)} Transponder, {db.skipped}")
            except (OSError, ValueError) as error:
                failed = True
                print(f"{name}: FEHLER {error}")
    if source:
        for path in list(source.glob("bouquets.*")) + list(source.glob("userbouquet.*")):
            found = True
            lines = path.read_text(errors="replace").splitlines()
            print(f"Bouquetdatei {path.suffix}: {sum(x.startswith('#SERVICE') for x in lines)} Einträge")
    xml = DATA / "tuxbox" / "satellites.xml"
    if xml.is_file():
        found = True
        try:
            print(f"satellites.xml: 19,2°E {satellites(xml)} (die Anwendung selbst nutzt diese Datei nicht)")
        except ET.ParseError as error:
            failed = True
            print(f"satellites.xml: FEHLER {error}")
    for path in astra_files():
        found = True
        try:
            data = path.read_bytes()
            channels, rejected = (astra.catalog_json(data) if path.suffix.lower() == ".json"
                                  else astra.catalog(astra.read_xlsx(data)))
            line = f"ASTRA {path.suffix}: {len(channels)} Sender, {len(rejected)} abgelehnt"
            if services:
                states = [m["status"] for m in Matcher(services).match_all(channels).values()]
                line += ", Abgleich " + str({s: states.count(s) for s in sorted(set(states))})
            print(line)
        except (OSError, ValueError) as error:
            failed = True
            print(f"ASTRA {path.suffix}: FEHLER {error}")
    if not found:
        print("Keine lokalen Originaldaten vorhanden (siehe local-data/README.md)")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("prepare", "start", "stop", "status", "data-check"))
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.synthetic)
        return 0
    if args.action == "start":
        return start(args.synthetic)
    if args.action == "stop":
        return stop()
    if args.action == "status":
        print("läuft" if running_pid() else "gestoppt")
        return 0
    return data_check()


if __name__ == "__main__":
    sys.exit(main())
