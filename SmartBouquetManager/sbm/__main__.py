"""Command line: serve (default), set-password, check, import."""
import argparse
import getpass
import importlib
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

from . import __version__, auth
from .apply import Conflict
from .receiver import Receiver
from .service import App
from .store import Store
from .web import create_server

# Importing the application itself proves that its whole import closure exists.
MODULES = ("sbm.web", "sbm.service", "sbm.astra_source", "sbm.templates",
           "sbm.snapshots", "sbm.scan", "sbm.planner",
           "sbm.receiver_bouquets", "sbm.knowledge", "sbm.assistant", "sbm.updates", "getpass",
           "encodings.idna", "json", "zipfile", "zlib", "xml.etree.ElementTree", "html.parser", "http.server", "ssl",
           "hashlib", "fcntl", "ipaddress", "socket", "subprocess", "difflib", "urllib.request", "getpass", "secrets")


def check_modules() -> list:
    missing = []
    for name in MODULES:
        try:
            importlib.import_module(name)
        except ImportError:
            missing.append(name)
    return missing


def default_data() -> Path:
    system = Path("/etc/smartbouquetmanager")
    if system.is_dir() or os.access("/etc", os.W_OK):
        return system
    return Path.home() / ".smartbouquetmanager"


INIT_SCRIPT = Path("/etc/init.d/smartbouquetmanager")


def lan_address() -> str:
    """Own address in the network; connecting a datagram socket sends nothing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
    except OSError:
        return ""


def activate() -> str:
    """Restart the installed service so that a new password takes effect."""
    if not INIT_SCRIPT.is_file():
        return "Passwort gespeichert. Dienst neu starten."
    if subprocess.run([str(INIT_SCRIPT), "restart"], check=False).returncode:  # noqa: S603 - fixed path
        return "Passwort gespeichert, aber der Neustart schlug fehl: /tmp/smartbouquetmanager.log prüfen."
    names = [n for n in (lan_address(), socket.gethostname()) if n]
    return ("Passwort gespeichert, Dienst neu gestartet. Im Heimnetz: " + " oder ".join(f"http://{n}:8090" for n in names)
            + "\nHinweis: ohne TLS wird das Passwort im Heimnetz unverschlüsselt übertragen.")


def schedule(app, stop: threading.Event, first: float = 60, every: float = 900) -> None:
    """Background loop of the service: refresh the ASTRA list when the chosen interval is due."""
    wait = first
    while not stop.wait(wait):
        wait = every
        try:
            result = app.refresh_if_due()
            if result:
                print("ASTRA-Aktualisierung: " + result["result"], flush=True)
        except Exception as error:  # the scheduler must survive any failed attempt
            print(f"ASTRA-Aktualisierung fehlgeschlagen: {error}", file=sys.stderr, flush=True)


def automate(app, stop: threading.Event, every: float = 60) -> None:
    """Background loop of the service: take over finished scan results, if switched on."""
    while not stop.wait(every):
        try:
            result = app.auto_takeover()
            if result:
                print(f"Automatische Übernahme: {result['requested']} Sender, Sicherung {result['backup']}", flush=True)
        except Exception as error:  # the loop must survive any failed attempt
            print(f"Automatische Übernahme fehlgeschlagen: {error}", file=sys.stderr, flush=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="smartbouquetmanager")
    parser.add_argument("command", nargs="?", default="serve", choices=("serve", "set-password", "check", "import",
                                                                  "astra-update"))
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--directory", type=Path, default=Path("/etc/enigma2"))
    parser.add_argument("--data", type=Path, default=default_data())
    parser.add_argument("--bind", help="Standard: 127.0.0.1")
    parser.add_argument("--auto-lan", action="store_true", help="ohne --bind: im Heimnetz, sobald ein Passwort gesetzt ist")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--host-name", action="append", default=[], help="erlaubter Host-Header für LAN-Zugriff")
    parser.add_argument("--certfile")
    parser.add_argument("--keyfile")
    parser.add_argument("--allow-plaintext-lan", action="store_true")
    parser.add_argument("--no-openwebif", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            missing = check_modules()
            print(json.dumps({"version": __version__, "python": sys.version.split()[0], "missing": missing}))
            return 1 if missing else 0
        if args.command == "set-password":
            password = getpass.getpass("Neues Passwort: ")
            if password != getpass.getpass("Wiederholen: "):
                raise ValueError("Passwörter stimmen nicht überein")
            Store(args.data).save("auth", auth.hash_password(password))
            print(activate())
            return 0
        app = App(args.directory, args.data, Receiver(None) if args.no_openwebif else Receiver())
        if args.command == "import":
            if not args.file:
                raise ValueError("XLSX-Datei angeben")
            print(json.dumps(app.import_xlsx(args.file.read_bytes(), True), ensure_ascii=False, indent=2))
            return 0
        if args.command == "astra-update":
            print(json.dumps(app.refresh_astra(), ensure_ascii=False, indent=2))
            return 0
        lan = args.auto_lan and args.bind is None and bool(app.store.load("auth"))
        bind = args.bind or ("0.0.0.0" if lan else "127.0.0.1")  # noqa: S104 - only with a password
        server = create_server(app, bind, args.port, args.host_name, args.certfile, args.keyfile,
                               args.allow_plaintext_lan or lan)
        print(f"Smart Bouquet Manager {__version__} auf {bind}:{args.port}", flush=True)
        threading.Thread(target=schedule, args=(app, threading.Event()), daemon=True).start()
        threading.Thread(target=automate, args=(app, threading.Event()), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    except (OSError, ValueError, Conflict) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
