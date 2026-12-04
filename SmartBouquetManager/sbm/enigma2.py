"""Enigma2 lamedb (v4/v5) reading and bouquet text rendering.

Format reference: openatv/enigma2 lib/dvb/db.cpp.
"""
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

TV_TYPES = frozenset((1, 17, 22, 25, 31, 32))
RADIO_TYPES = frozenset((2, 10))
POLARIZATION = {0: "H", 1: "V", 2: "L", 3: "R"}
ASTRA_192 = 192
MAX_LAMEDB = 16 * 1024 * 1024


@dataclass
class Transponder:
    frequency: float  # MHz
    rate: float  # ksym/s
    polarization: str
    position: int  # tenths of a degree east, west negative


@dataclass
class Service:
    ref: str
    name: str
    kind: str  # "tv" | "radio"
    service_type: int
    sid: int
    namespace: int
    tsid: int
    onid: int
    provider: str = ""
    caids: List[str] = field(default_factory=list)
    frequency: Optional[float] = None
    rate: Optional[float] = None
    polarization: Optional[str] = None

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Database:
    version: int
    services: Dict[str, Service]
    transponders: Dict[Tuple[int, int, int], Transponder]
    skipped: Dict[str, int]


def service_ref(service_type: int, sid: int, tsid: int, onid: int, namespace: int) -> str:
    return f"1:0:{service_type:X}:{sid:X}:{tsid:X}:{onid:X}:{namespace:X}:0:0:0:"


def _transponder(params: str) -> Optional[Transponder]:
    """Parse 'freq:sr:pol:fec:orbpos:...' of a satellite record."""
    f = params.split(",")[0].split(":")
    try:
        frequency, rate, pol, position = int(f[0]), int(f[1]), int(f[2]), int(f[4])
    except (ValueError, IndexError):
        return None
    if position > 1800:
        position -= 3600
    if pol not in POLARIZATION:
        return None
    return Transponder(frequency / 1000, rate / 1000, POLARIZATION[pol], position)


def _channel_key(text: str) -> Optional[Tuple[int, int, int]]:
    f = text.strip().split(":")
    if len(f) != 3:
        return None
    try:
        return int(f[0], 16), int(f[1], 16), int(f[2], 16)
    except ValueError:
        return None


def _metadata(data: str) -> Tuple[str, List[str]]:
    provider = ""
    caids: List[str] = []
    if data and data[1:2] != ":":  # very old format: bare provider name
        return data, caids
    for part in data.split(","):
        if part.startswith("p:"):
            provider = part[2:]
        elif part.startswith("C:"):
            caids.append(part[2:].upper().zfill(4))
    return provider, caids


class _Builder:
    def __init__(self, version: int, position: Optional[int]):
        self.db = Database(version, {}, {}, {"malformed": 0, "position": 0, "type": 0})
        self.position = position

    def add(self, head: str, name: str, data: str) -> None:
        f = head.split(":")
        try:
            sid, ns, tsid, onid = (int(x, 16) for x in f[:4])
            stype = int(f[4], 10)
        except (ValueError, IndexError):
            self.db.skipped["malformed"] += 1
            return
        tp = self.db.transponders.get((ns, tsid, onid))
        position = tp.position if tp else ns >> 16
        if self.position is not None and position != self.position:
            self.db.skipped["position"] += 1
            return
        if stype in TV_TYPES:
            kind = "tv"
        elif stype in RADIO_TYPES:
            kind = "radio"
        else:
            self.db.skipped["type"] += 1
            return
        provider, caids = _metadata(data)
        # Control characters (DVB emphasis marks) must never reach bouquet files.
        name = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", name).strip()
        ref = service_ref(stype, sid, tsid, onid, ns)
        self.db.services[ref] = Service(
            ref, name, kind, stype, sid, ns, tsid, onid, provider, caids,
            tp.frequency if tp else None, tp.rate if tp else None,
            tp.polarization if tp else None,
        )


def parse_lamedb(path: Path, position: Optional[int] = ASTRA_192) -> Database:
    if path.stat().st_size > MAX_LAMEDB:
        raise ValueError("lamedb zu groß")
    lines = path.read_bytes().decode("utf-8", errors="replace").split("\n")
    lines = [line.rstrip("\r") for line in lines]
    header = re.fullmatch(r"eDVB services /([45])/", lines[0].strip() if lines else "")
    if not header:
        raise ValueError("Nur lamedb Version 4 und 5 werden unterstützt")
    builder = _Builder(int(header.group(1)), position)
    if builder.db.version == 5:
        _parse_v5(lines[1:], builder)
    else:
        _parse_v4(lines[1:], builder)
    return builder.db


def _parse_v5(lines: List[str], builder: _Builder) -> None:
    for line in lines:
        if line.startswith("t:"):
            head, _, params = line[2:].partition(",")
            key = _channel_key(head)
            if key and params.startswith("s:"):
                tp = _transponder(params[2:])
                if tp:
                    builder.db.transponders[key] = tp
    for line in lines:
        if line.startswith("s:"):
            head, sep, rest = line[2:].partition(',"')
            name, quote, data = rest.partition('"')
            if not sep or not quote:
                builder.db.skipped["malformed"] += 1
                continue
            builder.add(head, name, data.lstrip(","))


def _parse_v4(lines: List[str], builder: _Builder) -> None:
    it = iter(lines)
    section = None
    key = None
    for line in it:
        if section is None:
            if line in ("transponders", "services"):
                section = line
        elif line == "end":
            section = None
        elif section == "transponders":
            text = line.strip()
            if text == "/":
                key = None
            elif key and text.startswith("s "):
                tp = _transponder(text[2:])
                if tp:
                    builder.db.transponders[key] = tp
            elif not line.startswith("\t"):
                key = _channel_key(text)
        else:
            name, data = next(it, None), next(it, None)
            if name is None or data is None:
                raise ValueError("Unvollständiger Service-Datensatz")
            builder.add(line, name, data)
    if section is not None:
        raise ValueError("lamedb ist abgeschnitten (fehlendes 'end')")


def check_title(name: str) -> str:
    if not isinstance(name, str) or not name.strip() or len(name) > 100 or any(ord(c) < 32 for c in name):
        raise ValueError("Ungültiger Bouquetname")
    return name.strip()


def render_bouquet(name: str, refs: Iterable[str], services) -> str:
    title = check_title(name)
    refs = list(dict.fromkeys(refs))
    if not refs or any(ref not in services for ref in refs):
        raise ValueError("Keine oder unbekannte Senderreferenzen")
    return "#NAME " + title + "\n" + "".join(f"#SERVICE {ref}\n" for ref in refs)
