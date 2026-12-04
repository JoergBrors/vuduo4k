"""Merged service view, declarative filters and rule-based bouquets."""
from typing import Dict, List

from .enigma2 import Service, check_title
from .textutil import contains, norm

QUALITIES = ("SD", "HD", "UHD")
CATEGORIES = {  # substrings of the source's genre text
    "news": ("nachrichten", "news", "information"),
    "documentary": ("doku", "documentary", "wissen"),
    "movies": ("film", "movie", "serie", "series"),
    "sport": ("sport",),
    "music": ("musik", "music"),
    "regional": ("regional", "lokal"),
    "shopping": ("shopping", "teleshop"),
}
# Heuristic name prefixes; a manual per-service override always wins.
PUBLIC_PREFIXES = ("daserste", "zdf", "arte", "3sat", "phoenix", "kika", "one", "tagesschau24",
                   "ardalpha", "br", "hr", "mdr", "ndr", "rbb", "radiobremen", "sr", "swr", "wdr",
                   "orf", "srf", "deutschlandfunk")
PUBLIC_EXACT_WORDS = ("one", "br", "hr", "sr")  # too short for prefix matching
LIST_FILTERS = ("countries", "markets", "languages", "qualities", "providers", "genres",
                "categories", "exclude_categories", "tags")
SORT_KEYS = ("name", "public_first", "quality", "provider")
ACCESS = ("any", "fta", "encrypted", "unknown")


def is_public(name: str, provider: str) -> bool:
    words = (name or "").casefold().replace("-", " ").split()
    first = norm(words[0]) if words else ""
    key = norm(name)
    for prefix in PUBLIC_PREFIXES:
        if prefix in PUBLIC_EXACT_WORDS:
            if first == prefix:
                return True
        elif key.startswith(prefix):
            return True
    return norm(provider) in ("ard", "zdf", "orf", "srgssr", "srg")


# Fallback without catalogue entry, from the DVB service type of the receiver.
SERVICE_QUALITY = {1: "SD", 22: "SD", 17: "HD", 25: "HD"}


def view(services: Dict[str, Service], channels: List[dict], matches: Dict[str, dict],
         overrides: Dict[str, dict]) -> List[dict]:
    """One row per local service, enriched by its uniquely matched channel."""
    by_ref = {}
    for channel in channels:
        reference = matches.get(channel["id"], {}).get("reference")
        if reference:
            by_ref[reference] = channel
    rows = []
    for ref, service in services.items():
        c = by_ref.get(ref)
        provider = (c or {}).get("provider") or service.provider
        fta = c["fta"] if c else None
        if c is None and service.caids:
            fta = False  # the receiver has seen CA identifiers for this service
        elif fta and service.caids:
            fta = None  # sources contradict each other
        names = [provider, service.provider] + (c or {}).get("packages", [])
        hdplus = True if {"hd+", "hdplus"} & {norm(n) for n in names} else None
        row = {
            "ref": ref, "name": service.name, "kind": service.kind, "provider": provider,
            "frequency": service.frequency, "polarization": service.polarization, "rate": service.rate,
            "sid": service.sid, "tsid": service.tsid, "onid": service.onid, "namespace": service.namespace,
            "service_type": service.service_type, "caids": service.caids,
            "channel_id": c["id"] if c else None,
            "genre": c["genre"] if c else "", "languages": c["languages"] if c else [],
            "countries": c["countries"] if c else [], "markets": c["markets"] if c else [],
            "quality": (c or {}).get("quality") or SERVICE_QUALITY.get(service.service_type, ""),
            "encryption": c["encryption"] if c else [],
            "fta": fta, "hdplus": hdplus, "public": is_public(service.name, provider), "tags": [],
        }
        extra = overrides.get(ref, {})
        for key in ("countries", "markets", "languages", "tags", "genre", "quality", "public", "hdplus"):
            if key in extra:
                row[key] = extra[key]
        rows.append(row)
    return sorted(rows, key=lambda r: (norm(r["name"]), r["ref"]))


def clean_filter(raw: dict) -> dict:
    """Validate an untrusted filter. Unknown keys are rejected."""
    if not isinstance(raw, dict):
        raise ValueError("Filter muss ein Objekt sein")
    allowed = set(LIST_FILTERS) | {"kind", "access", "public", "hdplus", "text", "exclude_names"}
    if set(raw) - allowed:
        raise ValueError("Unbekanntes Filterfeld")
    result = {}
    for key, value in raw.items():
        if value in (None, "", []):
            continue
        if key in LIST_FILTERS or key == "exclude_names":
            if not isinstance(value, list) or len(value) > 200 or not all(isinstance(v, str) and len(v) <= 100 for v in value):
                raise ValueError(f"Ungültige Liste: {key}")
            if key in ("categories", "exclude_categories") and set(value) - set(CATEGORIES):
                raise ValueError("Unbekannte Kategorie")
        elif key == "kind" and value not in ("tv", "radio"):
            raise ValueError("Ungültige Art")
        elif key == "access" and value not in ACCESS:
            raise ValueError("Ungültiger Zugang")
        elif key in ("public", "hdplus") and not isinstance(value, bool):
            raise ValueError(f"{key} muss wahr/falsch sein")
        elif key == "text" and (not isinstance(value, str) or len(value) > 100):
            raise ValueError("Ungültiger Suchtext")
        result[key] = value
    return result


def _overlap(row_values, wanted) -> bool:
    return bool({norm(v) for v in row_values} & {norm(v) for v in wanted})


def _in_category(row: dict, categories) -> bool:
    genre = norm(row["genre"])
    return any(word in genre for c in categories for word in CATEGORIES[c])


def matches_filter(row: dict, f: dict) -> bool:
    """Unknown metadata never satisfies a positive criterion."""
    if "kind" in f and row["kind"] != f["kind"]:
        return False
    for key in ("countries", "markets", "languages", "tags"):
        if key in f and not _overlap(row[key], f[key]):
            return False
    for key, column in (("qualities", "quality"), ("providers", "provider"), ("genres", "genre")):
        if key in f and not _overlap([row[column]], f[key]):
            return False
    if "categories" in f and not _in_category(row, f["categories"]):
        return False
    if "exclude_categories" in f and _in_category(row, f["exclude_categories"]):
        return False
    if "exclude_names" in f and any(norm(x) and contains(row["name"], x) for x in f["exclude_names"]):
        return False
    access = f.get("access", "any")
    if access != "any" and row["fta"] is not {"fta": True, "encrypted": False, "unknown": None}[access]:
        return False
    if "public" in f and row["public"] is not f["public"]:
        return False
    if "hdplus" in f and (row["hdplus"] is True) is not f["hdplus"]:
        return False
    if "text" in f and not (contains(row["name"], f["text"]) or contains(row["provider"], f["text"])):
        return False
    return True


def sort_rows(rows: List[dict], keys: List[str]) -> List[dict]:
    if not isinstance(keys, list) or set(keys) - set(SORT_KEYS):
        raise ValueError("Unbekannte Sortierung")
    getters = {
        "name": lambda r: norm(r["name"]),
        "public_first": lambda r: not r["public"],
        "quality": lambda r: -QUALITIES.index(r["quality"]) if r["quality"] in QUALITIES else 1,
        "provider": lambda r: norm(r["provider"]),
    }
    return sorted(rows, key=lambda r: tuple(getters[k](r) for k in keys) + (norm(r["name"]), r["ref"]))


def diagnose(rows: List[dict], f: dict) -> Dict[str, int]:
    """For an empty result: how many services would match without each single criterion."""
    return {key: sum(matches_filter(r, {k: v for k, v in f.items() if k != key}) for r in rows)
            for key in f if key != "kind"}


def generate(rows: List[dict], rules: List[dict]) -> List[dict]:
    """Turn rules [{name, kind, filter, sort}] into bouquet proposals."""
    if not isinstance(rules, list) or not 0 < len(rules) <= 30:
        raise ValueError("1 bis 30 Regeln erforderlich")
    result = []
    for rule in rules:
        kind = rule.get("kind", "tv")
        if kind not in ("tv", "radio"):
            raise ValueError("Ungültige Bouquetart")
        f = clean_filter(dict(rule.get("filter") or {}, kind=kind))
        selected = sort_rows([r for r in rows if matches_filter(r, f)], rule.get("sort") or [])
        entry = {"name": check_title(rule.get("name", "")), "kind": kind, "refs": [r["ref"] for r in selected]}
        if not selected:
            entry["diagnosis"] = diagnose(rows, f)
        result.append(entry)
    return result


def duplicates(rows: List[dict]) -> List[List[str]]:
    """Services sharing name and kind (e.g. SD/HD variants or stale entries)."""
    groups: Dict[tuple, List[str]] = {}
    for row in rows:
        groups.setdefault((row["kind"], norm(row["name"])), []).append(row["ref"])
    return [refs for refs in groups.values() if len(refs) > 1]
