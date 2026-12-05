"""Service scan: what to scan, control of the Enigma2 plugin, and review of its results.

Communication is by files in <data>/scan: control.json and import.json (written
here), status.json and import-result.json (written by the plugin). A scan only
reports services; lamedb changes only through an approved request that the plugin
executes inside Enigma2.
"""
import json
import secrets
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from .fsutil import atomic_write
from .textutil import norm

ORBITAL = "192"
POLARIZATION = "HVLR"
STALE = 20  # seconds without a status update: plugin not running
COMMANDS = ("run", "pause", "abort")


def satellite_transponders(path: Path) -> list:
    """Tuning parameters from the receiver's satellites.xml, never guessed."""
    data = Path(path).read_bytes()
    if len(data) > 4 * 1024 * 1024 or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("satellites.xml unzulässig")
    result = []
    for sat in ET.fromstring(data).findall("sat"):  # noqa: S314 - no DTD, size bounded above
        if sat.get("position") != ORBITAL:
            continue
        for node in sat.findall("transponder"):
            def value(name, default=None, node=node):
                text = node.get(name)
                return default if text is None else int(text)
            item = {"frequency": value("frequency"), "symbol_rate": value("symbol_rate"),
                    "polarization": value("polarization"), "fec": value("fec_inner", 0),
                    "system": value("system", 0), "modulation": value("modulation", 1),
                    "inversion": value("inversion", 2), "rolloff": value("rolloff", 0), "pilot": value("pilot", 2)}
            if None not in item.values() and 0 <= item["polarization"] < 4:
                result.append(item)
    return result


def key(frequency_mhz: float, polarization: str) -> str:
    return f"{round(frequency_mhz)}{polarization}"


def same(tp: dict, frequency_mhz: float, polarization: str, rate_ksym: float) -> bool:
    return (POLARIZATION[tp["polarization"]] == polarization and abs(tp["frequency"] / 1000 - frequency_mhz) <= 2
            and abs(tp["symbol_rate"] / 1000 - rate_ksym) <= 5)


def targets(transponders: list, channels: list, matches: dict, services) -> list:
    """All transponders with what is missing on them; most useful first."""
    result = []
    for tp in transponders:
        here = [c for c in channels if same(tp, c["frequency"], c["polarization"], c["rate"])]
        known = sum(1 for s in services if same(tp, s.frequency, s.polarization, s.rate))
        unmatched = [c for c in here if matches.get(c["id"], {}).get("status") == "unmatched"]
        reason = "neu" if here and not known else "fehlende Sender" if unmatched else ""
        result.append({"key": key(tp["frequency"] / 1000, POLARIZATION[tp["polarization"]]),
                       "frequency": tp["frequency"] // 1000, "polarization": POLARIZATION[tp["polarization"]],
                       "symbol_rate": tp["symbol_rate"] // 1000, "known": known, "reason": reason,
                       "missing": sorted(c["name"] for c in unmatched)[:40], "params": tp})
    order = {"neu": 0, "fehlende Sender": 1, "": 2}
    return sorted(result, key=lambda t: (order[t["reason"]], -len(t["missing"]), t["frequency"]))


def review(found: list, services, channels: list) -> list:
    """Compare received services with lamedb (by DVB ids) and with ASTRA metadata (by name and transponder)."""
    by_id = {(s.sid, s.tsid, s.onid): s for s in services}
    result = []
    for item in found:
        local = by_id.get((item["sid"], item["tsid"], item["onid"]))
        polarization = POLARIZATION[item["polarization"]]
        astra = next((c for c in channels if norm(c["name"]) == norm(item["name"]) and c["polarization"] == polarization
                      and abs(c["frequency"] - item["frequency"] / 1000) <= 2), None)
        previous = None
        if local is None:
            state = "neu"
        elif norm(local.name) == norm(item["name"]):
            state = "bekannt"
        else:
            state, previous = "geändert", local.name
        result.append(dict(item, state=state, previous=previous,
                           astra={k: astra[k] for k in ("genre", "quality", "access")} if astra else None))
    order = {"neu": 0, "geändert": 1, "bekannt": 2}
    return sorted(result, key=lambda r: (order[r["state"]], r["frequency"], norm(r["name"])))


class Control:
    def __init__(self, data_dir: Path):
        self.directory = Path(data_dir) / "scan"

    def _load(self, name: str) -> dict:
        try:
            value = json.loads((self.directory / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def control(self) -> dict:
        return self._load("control.json")

    def write(self, command: str, queue=None, last_tuner: bool = False) -> dict:
        if command not in COMMANDS:
            raise ValueError("Unbekannter Befehl")
        value = self.control()
        if queue is not None:
            value = {"id": secrets.token_hex(6), "queue": queue}
        elif not value.get("id"):
            raise ValueError("Kein Suchauftrag vorhanden")
        value["command"] = command
        value["last_tuner"] = last_tuner
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_write(self.directory / "control.json", json.dumps(value).encode())
        return value

    def request(self, action: str, services=()) -> str:
        """Ask the plugin to change Enigma2's service database."""
        ident = secrets.token_hex(6)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_write(self.directory / "import.json",
                     json.dumps({"id": ident, "action": action, "services": list(services)}).encode())
        return ident

    def takeover(self) -> dict:
        """State of the last request."""
        request, result = self._load("import.json"), self._load("import-result.json")
        if not request:
            return {}
        done = result.get("id") == request.get("id")
        return dict(result if done else {}, pending=not done)

    def status(self) -> dict:
        status = self._load("status.json")
        status["plugin"] = time.time() - status.get("updated", 0) < STALE
        return status
