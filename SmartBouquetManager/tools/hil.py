#!/usr/bin/env python3
"""Hardware-in-the-loop checks for the VU+ Duo 4K over SSH.

  hil.py probe  root@receiver                      read-only (default)
  hil.py install root@receiver --ipk FILE --approve-install

Nothing is changed without --approve-install and a typed confirmation of the
host name. Key-based SSH only; no passwords are read or stored.
"""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Dict, List

ROOT = Path(__file__).resolve().parent.parent
HOST = re.compile(r"[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+")
PROBES = {  # read-only commands
    "box": "grep -E '^(box_type|imageversion|python|architecture)=' /usr/lib/enigma.info",
    "python": "python3 --version",
    "installed": "opkg list-installed",
    "disk": "df -k /",
    "recording": "wget -qO- -T 5 http://127.0.0.1/api/statusinfo || echo unknown",
    "package": "opkg status smartbouquetmanager",
}


def ssh(host: str, command: str) -> str:
    result = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", host, command],
                            capture_output=True, text=True, timeout=300)
    if result.returncode == 255:
        raise SystemExit("SSH-Verbindung fehlgeschlagen")
    return result.stdout


def depends() -> List[str]:
    line = re.search(r"^Depends: (.*)$", (ROOT / "packaging/control/control").read_text(), re.M)
    return [d.strip() for d in line.group(1).split(",")] if line else []


def recording_state(text: str) -> str:
    match = re.search(r'"isRecording"\s*:\s*"?(true|false)"?', text)
    return match.group(1) if match else "unknown"


def probe(host: str, run: Callable[[str, str], str] = ssh) -> Dict[str, object]:
    raw = {name: run(host, command) for name, command in PROBES.items()}
    installed = {line.split(" - ")[0] for line in raw["installed"].splitlines()}
    info = dict(line.split("=", 1) for line in raw["box"].splitlines() if "=" in line)
    info = {key: value.strip("'\"") for key, value in info.items()}
    return {
        "box": info,
        "is_target": info.get("box_type") == "vuduo4k" and info.get("imageversion", "").startswith("8.0"),
        "python": raw["python"].strip(),
        "missing_dependencies": [d for d in depends() if d not in installed],
        "recording": recording_state(raw["recording"]),
        "disk": raw["disk"].strip().splitlines()[-1:],
        "installed_package": "Status: install" in raw["package"],
    }


def install(host: str, ipk: Path, approved: bool, confirm: Callable[[str], str] = input,
            run: Callable[[str, str], str] = ssh, copy: Callable[..., object] = subprocess.run) -> str:
    if not approved:
        raise SystemExit("Installation nur mit --approve-install")
    state = probe(host, run)
    if not state["is_target"]:
        raise SystemExit("Ziel ist keine VU+ Duo 4K mit OpenATV 8.0")
    if state["recording"] != "false":
        raise SystemExit(f"Aufnahmestatus {state['recording']}: Installation abgebrochen")
    name = host.split("@", 1)[1]
    if confirm(f"Auf {name} installieren? Hostnamen zur Bestätigung eingeben: ") != name:
        raise SystemExit("Nicht bestätigt")
    checksum = hashlib.sha256(ipk.read_bytes()).hexdigest()
    copy(["scp", "-o", "BatchMode=yes", "--", str(ipk), f"{host}:/tmp/smartbouquetmanager.ipk"], check=True, timeout=300)
    if checksum not in run(host, "sha256sum /tmp/smartbouquetmanager.ipk"):
        raise SystemExit("Prüfsumme auf dem Receiver stimmt nicht")
    return run(host, "opkg install /tmp/smartbouquetmanager.ipk && smartbouquetmanager check "
                     "&& /etc/init.d/smartbouquetmanager status")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("probe", "install"))
    parser.add_argument("host", help="user@host")
    parser.add_argument("--ipk", type=Path, default=ROOT / "dist" / "smartbouquetmanager.ipk")
    parser.add_argument("--approve-install", action="store_true")
    args = parser.parse_args()
    if not HOST.fullmatch(args.host) or args.host.startswith("-"):
        sys.exit("Host im Format user@host angeben")
    if args.action == "probe":
        for key, value in probe(args.host).items():
            print(f"{key}: {value}")
    else:
        print(install(args.host, args.ipk, args.approve_install))


if __name__ == "__main__":
    main()
