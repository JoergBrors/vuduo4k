"""Offline import of ASTRA 19.2E channel data from user-downloaded files.

No network access: the publisher's terms limit use to private purposes, so
files are downloaded manually by the user and processed locally only.
"""
import hashlib
import io
import json
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

from .textutil import norm

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
MAX_UPLOAD = 8 * 1024 * 1024
MAX_UNPACKED = 32 * 1024 * 1024
MAX_ROWS = 20000
SCHEMA = 3

# Column headers as shown on astra.de (2026-12-04) plus English variants.
ALIASES = {
    "name": ("Name", "Sender", "Channel"),
    "provider": ("Provider", "Anbieter"),
    "kind": ("Typ", "Type", "TV/Radio"),
    "genre": ("Genre",),
    "language": ("Sprache", "Language"),
    "position": ("Orb Pos.", "Orbitalposition", "Orbital position"),
    "encryption": ("Verschlüsselungssystem", "Encryption"),
    "quality": ("Qualität", "Quality"),
    "satellite": ("Satellit", "Satellite"),
    "transponder": ("Transponder",),
    "polarization": ("Pol.", "Polarisation", "Polarization"),
    "rate": ("SR", "Symbolrate", "Symbol rate"),
    "frequency": ("Frequenz", "Frequenz (MHz)", "Frequency"),
    "access": ("Paket / frei empfangbar", "Pay model", "Zugang"),
    "codec": ("MPEG-2/MPEG-4",),
    "country": ("Herkunftsländer", "Herkunftsland", "Country of origin"),
    "market": ("Zielmärkte", "Zielmarkt", "Target market"),
}
REQUIRED = ("name", "position", "frequency", "polarization", "rate", "access")
FREE = ("freiempfangbar", "free", "freetoair", "fta")
PAID = ("paket", "package", "pay", "paytv", "verschlüsselt")
CLEAR = ("none", "keine", "unverschlüsselt")


def _xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    raw = archive.read(name)
    # Only UTF-8 is accepted so that the DTD check below cannot be bypassed.
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in raw:
        raise ValueError("Nicht unterstützte XML-Kodierung")
    upper = raw.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValueError("XML-Deklaration nicht erlaubt")
    return ET.fromstring(raw)  # noqa: S314 - DTD/entities rejected above, size bounded


def _first_sheet(archive: zipfile.ZipFile) -> str:
    names = set(archive.namelist())
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        sheet = _xml(archive, "xl/workbook.xml").find(f"{NS}sheets/{NS}sheet")
        if sheet is not None:
            rid = sheet.get(REL + "id")
            for rel in _xml(archive, "xl/_rels/workbook.xml.rels").findall(PKG + "Relationship"):
                if rel.get("Id") == rid:
                    target = rel.get("Target", "")
                    path = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
                    if path in names:
                        return path
    return "xl/worksheets/sheet1.xml"


def read_xlsx(source) -> Iterator[Dict[str, str]]:
    """Yield rows as {column letters: text}. `source` is a path or bytes."""
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    try:
        with zipfile.ZipFile(source) as z:
            infos = z.infolist()
            if len(infos) > 200 or sum(i.file_size for i in infos) > MAX_UNPACKED:
                raise ValueError("XLSX zu groß")
            strings: List[str] = []
            if "xl/sharedStrings.xml" in z.namelist():
                for item in _xml(z, "xl/sharedStrings.xml").findall(NS + "si"):
                    # Plain and rich text runs; phonetic hints are ignored.
                    parts = item.findall(NS + "t") + item.findall(f"{NS}r/{NS}t")
                    strings.append("".join(t.text or "" for t in parts))
            for number, row in enumerate(_xml(z, _first_sheet(z)).iter(NS + "row")):
                if number > MAX_ROWS:
                    raise ValueError("Zu viele Zeilen")
                cells = {}
                for c in row.findall(NS + "c"):
                    key = re.match(r"[A-Z]+", c.get("r", ""))
                    if not key:
                        continue
                    value = c.findtext(NS + "v", "")
                    if c.get("t") == "s":
                        value = strings[int(value)]
                    elif c.get("t") == "inlineStr":
                        value = "".join(t.text or "" for t in c.iter(NS + "t"))
                    cells[key.group()] = value.strip()[:500]
                yield cells
    except (zipfile.BadZipFile, KeyError, IndexError, ET.ParseError, NotImplementedError, RuntimeError) as error:
        raise ValueError("Keine gültige XLSX-Datei") from error


def number(value: str) -> int:
    """'11347', '11347.0', '11.347' (German thousands), '11,347' -> 11347."""
    text = (value or "").strip().replace(" ", "")
    if re.fullmatch(r"\d{1,3}[.,]\d{3}", text):
        text = text.replace(".", "").replace(",", "")
    result = float(text.replace(",", "."))
    if not 0 < result < 100000:
        raise ValueError(value)
    return int(round(result))


def split_list(value: str) -> List[str]:
    return [p.strip() for p in re.split(r"[,;/]", value or "") if p.strip()]


def is_astra_192(value: str) -> bool:
    """The export writes '19.20', the web table '19.2°E'. West is rejected."""
    match = re.fullmatch(r"\s*(\d{1,3}(?:[.,]\d+)?)\s*°?\s*(e|o|ost|east)?\s*", (value or "").casefold())
    return match is not None and float(match.group(1).replace(",", ".")) == 19.2


def classify_access(access: str, encryption: str) -> Tuple[Optional[bool], bool]:
    """Return (fta, conflict). fta is None unless both columns support it."""
    a = norm(access)
    systems = [norm(x) for x in split_list(encryption)]
    clear = bool(systems) and all(s in CLEAR for s in systems)
    scrambled = any(s not in CLEAR for s in systems)
    if a in FREE:
        if clear:
            return True, False
        return None, scrambled
    if a in PAID:
        return (None, True) if clear else (False, False)
    return (False, False) if scrambled else (None, False)


def channel_id(channel: dict) -> str:
    key = "|".join((norm(channel["name"]), channel["kind"], str(channel["frequency"]),
                    channel["polarization"], channel["quality"]))
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def identity(channel: dict) -> str:
    """Key that survives a transponder move, for change tracking."""
    return "|".join((norm(channel["name"]), channel["kind"], channel["quality"]))


def make_channel(raw: Dict[str, str]) -> dict:
    """Validate one raw record. Raises ValueError with a readable reason."""
    name = raw.get("name", "").strip()
    if not name:
        raise ValueError("Name fehlt")
    if not is_astra_192(raw.get("position", "")):
        raise ValueError("Andere oder unbekannte Orbitalposition")
    try:
        frequency = number(raw.get("frequency", ""))
        rate = number(raw.get("rate", ""))
    except ValueError:
        raise ValueError("Frequenz oder Symbolrate unlesbar") from None
    polarization = raw.get("polarization", "").strip().upper()[:1]
    if polarization not in ("H", "V"):
        raise ValueError("Polarisation unbekannt")
    quality = raw.get("quality", "").strip().upper()
    kind_text = norm(raw.get("kind", ""))
    provider = raw.get("provider", "")
    # In the real export the column labelled "Provider" holds the service type.
    if norm(provider) in ("tv", "radio", "hbbtv"):
        kind_text, provider = kind_text or norm(provider), ""
    if kind_text == "hbbtv":
        raise ValueError("HbbTV-Dienst, kein TV- oder Radiosender")
    if kind_text in ("tv", "radio"):
        kind = kind_text
    elif norm(raw.get("genre", "")) == "radio":
        kind = "radio"
    elif quality:
        kind = "tv"
    else:
        kind = "unknown"
    fta, conflict = classify_access(raw.get("access", ""), raw.get("encryption", ""))
    channel = {
        "name": name, "kind": kind, "provider": provider,
        "packages": split_list(raw.get("packages", "")),
        "genre": raw.get("genre", ""), "languages": split_list(raw.get("language", "")),
        "countries": split_list(raw.get("country", "")), "markets": split_list(raw.get("market", "")),
        "encryption": split_list(raw.get("encryption", "")), "access": raw.get("access", ""),
        "fta": fta, "conflict": conflict, "quality": quality,
        "satellite": raw.get("satellite", ""), "transponder": raw.get("transponder", ""),
        "polarization": polarization, "frequency": frequency, "rate": rate,
        "codec": raw.get("codec", ""),
    }
    channel["id"] = channel_id(channel)
    return channel


def add_channel(channels: Dict[str, dict], channel: dict) -> None:
    """The source lists some channels once per package: combine, never overwrite."""
    known = channels.get(channel["id"])
    if not known:
        channels[channel["id"]] = channel
        return
    for key in ("encryption", "packages", "countries", "markets", "languages"):
        known[key] = list(dict.fromkeys(known[key] + channel[key]))
    if known["fta"] != channel["fta"]:
        known["fta"], known["conflict"] = None, True


JSON_FIELDS = {"name": "title", "kind": "serviceType", "genre": "genre", "language": "language",
               "position": "orbitalPosition", "encryption": "encryption", "quality": "qualityName",
               "satellite": "satellite", "transponder": "transponderNumber", "polarization": "polarity",
               "rate": "symbolRate", "frequency": "frequency", "access": "payModel", "codec": "encoding",
               "country": "countries", "packages": "packages"}


def catalog_json(data: bytes) -> Tuple[List[dict], List[dict]]:
    """Import the channel list JSON that astra.de's own XLSX export is built from."""
    try:
        items = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise ValueError("Keine gültige JSON-Datei") from None
    if isinstance(items, dict):
        items = list(items.values())
    if (not isinstance(items, list) or not 0 < len(items) <= MAX_ROWS or not all(isinstance(i, dict) for i in items)
            or not {"title", "orbitalPosition", "frequency"} <= items[0].keys()):
        raise ValueError("Keine ASTRA-Senderliste im JSON-Format")
    channels: Dict[str, dict] = {}
    rejected: List[dict] = []
    for index, item in enumerate(items, 1):
        raw = {}
        for key, source in JSON_FIELDS.items():
            value = item.get(source)
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value[:100])
            raw[key] = "" if value is None else str(value).strip()[:500]
        try:
            channel = make_channel(raw)
        except ValueError as error:
            rejected.append({"row": index, "name": raw["name"], "reason": str(error)})
            continue
        add_channel(channels, channel)
    return list(channels.values()), rejected


def catalog(rows: Iterable[Dict[str, str]]) -> Tuple[List[dict], List[dict]]:
    """Return (channels, rejected). The header row is searched in the first 30 rows."""
    mapping: Dict[str, str] = {}
    channels: Dict[str, dict] = {}
    rejected: List[dict] = []
    for index, row in enumerate(rows, 1):
        if not mapping:
            found = {}
            for key, aliases in ALIASES.items():
                wanted = {norm(a) for a in aliases}
                for column, value in row.items():
                    if norm(value) in wanted:
                        found[key] = column
                        break
            if all(k in found for k in REQUIRED):
                mapping = found
            elif index >= 30:
                break
            continue
        if not any(row.values()):
            continue
        raw = {key: row.get(column, "") for key, column in mapping.items()}
        try:
            channel = make_channel(raw)
        except ValueError as error:
            rejected.append({"row": index, "name": raw.get("name", ""), "reason": str(error)})
            continue
        add_channel(channels, channel)
    if not mapping:
        raise ValueError("ASTRA-Spalten nicht erkannt")
    return list(channels.values()), rejected


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines: List[str] = []
        self.title = ""
        self._skip = 0
        self._h1 = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        self._h1 = self._h1 or tag == "h1"

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        if tag == "h1":
            self._h1 = False

    def handle_data(self, data):
        text = " ".join(data.split())
        if text and not self._skip:
            self.lines.append(text)
            if self._h1:
                self.title = (self.title + " " + text).strip()


DETAIL_LABELS = {
    "Herkunftsländer": "country", "Zielmärkte": "market", "Languages": "language",
    "Sprachen": "language", "Orbitalposition": "position", "Satellite": "satellite",
    "Satellit": "satellite", "Empfangsländer": None, "Standard": None, "Website": None,
    "MPEG - 4/ MPEG-2": "codec", "Verschlüsselungssystem": "encryption",
    "Polarisation": "polarization", "Frequenz (MHz)": "frequency",
    "Transponder": "transponder", "Symbolrate": "rate",
}


def parse_detail(page: str) -> dict:
    """Extract metadata from a saved channel detail page (label/value text)."""
    parser = _Text()
    parser.feed(page)
    labels = {norm(k): v for k, v in DETAIL_LABELS.items()}
    values: Dict[str, List[str]] = {}
    current = None
    for line in parser.lines:
        key = norm(line.rstrip(":"))
        if key in labels:
            current = labels[key]
            if current and current in values:
                current = None
            elif current:
                values[current] = []
            continue
        label, sep, rest = line.partition(":")
        if sep and norm(label) in labels and rest.strip():
            target = labels[norm(label)]
            if target:
                values.setdefault(target, [rest.strip()])
            current = None
        elif current:
            multi = current in ("country", "market", "language", "encryption")
            if multi or not values[current]:
                values[current].append(line)
            else:
                current = None
    result = {k: ", ".join(v) for k, v in values.items() if v}
    result["name"] = parser.title
    if not parser.title or not ("frequency" in result and "polarization" in result):
        raise ValueError("Keine ASTRA-Senderdetailseite erkannt")
    return result


def apply_detail(channels: List[dict], detail: dict) -> int:
    """Enrich matching catalogue entries with origin/market. Returns count."""
    try:
        frequency = number(detail["frequency"])
    except ValueError:
        raise ValueError("Frequenz der Detailseite unlesbar") from None
    polarization = detail["polarization"].strip().upper()[:1]
    hits = 0
    for channel in channels:
        if (norm(channel["name"]) == norm(detail["name"]) and channel["polarization"] == polarization
                and abs(channel["frequency"] - frequency) <= 2):
            for source, target in (("country", "countries"), ("market", "markets")):
                if detail.get(source):
                    channel[target] = split_list(detail[source])
            hits += 1
    return hits


def diff(old: List[dict], new: List[dict]) -> dict:
    """Added, removed and changed channels between two imports."""
    def index(items):
        result: Dict[str, List[dict]] = {}
        for item in sorted(items, key=lambda c: c["id"]):
            result.setdefault(identity(item), []).append(item)
        return result
    before, after = index(old), index(new)
    fields = ("frequency", "polarization", "rate", "fta", "access", "encryption", "provider", "genre", "languages")
    added, removed, changed = [], [], []
    for key in sorted(set(before) | set(after)):
        a, b = before.get(key, []), after.get(key, [])
        ids_a, ids_b = {c["id"]: c for c in a}, {c["id"]: c for c in b}
        for cid in ids_a.keys() & ids_b.keys():
            delta = [f for f in fields if ids_a[cid].get(f) != ids_b[cid].get(f)]
            if delta:
                changed.append({"name": ids_b[cid]["name"], "fields": delta})
        gone = [c for i, c in ids_a.items() if i not in ids_b]
        fresh = [c for i, c in ids_b.items() if i not in ids_a]
        if len(gone) == 1 and len(fresh) == 1:
            delta = [f for f in fields if gone[0].get(f) != fresh[0].get(f)]
            changed.append({"name": fresh[0]["name"], "fields": delta})
        else:
            added += [c["name"] for c in fresh]
            removed += [c["name"] for c in gone]
    return {"added": added, "removed": removed, "changed": changed}
