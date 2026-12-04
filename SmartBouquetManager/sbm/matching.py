"""Deterministic matching of catalogue channels to local services."""
from typing import Dict, List, Optional

from .enigma2 import Service
from .textutil import norm

FREQUENCY_TOLERANCE = 2  # MHz
RATE_TOLERANCE = 5  # ksym/s


def _without_quality(name: str, quality: str) -> Optional[str]:
    """Normalized name without a trailing HD/UHD word equal to the channel's quality."""
    words = name.split()
    if quality in ("HD", "UHD") and len(words) > 1 and words[-1].upper() == quality:
        return norm(" ".join(words[:-1]))
    return None


# Third programmes and arte are written differently by receiver and source.
FILLERS = ("hd", "uhd", "sd", "fernsehen", "fs", "tv", "studio", "deutsch")
SHORT = {"nds": "niedersachsen", "hh": "hamburg", "mv": "mecklenburgvorpommern", "sh": "schleswigholstein",
         "s-anhalt": "sachsenanhalt", "bw": "badenwürttemberg", "rp": "rheinlandpfalz"}


REGIONAL = ("arte", "br", "hr", "mdr", "ndr", "rbb", "sr", "swr", "wdr", "radio")


def _regional(name: str) -> str:
    """Key for third programmes and arte, "" for every other name."""
    words = name.casefold().split()
    if not words or words[0].split("-")[0] not in REGIONAL:
        return ""
    return norm("".join(SHORT.get(w, w) for w in words if w not in FILLERS))


class Matcher:
    def __init__(self, services: Dict[str, Service], aliases: Optional[Dict[str, List[str]]] = None,
                 mappings: Optional[Dict[str, str]] = None):
        self.services = services
        self.mappings = mappings or {}
        self.aliases = {norm(k): {norm(v) for v in values} for k, values in (aliases or {}).items()}
        self._index: Dict[tuple, List[Service]] = {}
        for service in services.values():
            if service.frequency is not None:
                key = (service.polarization, int(round(service.frequency)))
                self._index.setdefault(key, []).append(service)

    def same_transponder(self, channel: dict) -> List[Service]:
        result = []
        base = int(round(channel["frequency"]))
        # One MHz wider than the tolerance so rounding cannot drop candidates.
        for offset in range(-FREQUENCY_TOLERANCE - 1, FREQUENCY_TOLERANCE + 2):
            for s in self._index.get((channel["polarization"], base + offset), ()):
                if (abs(s.frequency - channel["frequency"]) <= FREQUENCY_TOLERANCE
                        and abs(s.rate - channel["rate"]) <= RATE_TOLERANCE
                        and channel.get("kind", "unknown") in ("unknown", s.kind)):
                    result.append(s)
        return result

    def match(self, channel: dict) -> dict:
        reviewed = self.mappings.get(channel.get("id", ""))
        if reviewed and reviewed in self.services:
            return {"status": "reviewed", "reference": reviewed, "candidates": [reviewed], "suggestions": []}
        name = norm(channel["name"])
        names = {name} | self.aliases.get(name, set())
        nearby = self.same_transponder(channel)
        candidates = sorted(s.ref for s in nearby if norm(s.name) in names)
        if not candidates:
            # Second tier: the receiver appends the quality ("3sat HD"), the source does not.
            candidates = sorted(s.ref for s in nearby if _without_quality(s.name, channel.get("quality", "")) in names)
        if not candidates and _regional(channel["name"]):
            # Third tier, same transponder only: filler words and regional abbreviations.
            candidates = sorted(s.ref for s in nearby if _regional(s.name) == _regional(channel["name"]))
        status = "matched" if len(candidates) == 1 else "ambiguous" if candidates else "unmatched"
        return {
            "status": status,
            "reference": candidates[0] if status == "matched" else None,
            "candidates": candidates,
            "suggestions": sorted(s.ref for s in nearby if s.ref not in candidates),
        }

    def match_all(self, channels: List[dict]) -> Dict[str, dict]:
        results = {c["id"]: self.match(c) for c in channels}
        # Two catalogue entries must not silently claim the same service.
        claimed: Dict[str, List[str]] = {}
        for cid, result in results.items():
            if result["status"] == "matched":
                claimed.setdefault(result["reference"], []).append(cid)
        for ids in claimed.values():
            if len(ids) > 1:
                for cid in ids:
                    results[cid].update(status="ambiguous", reference=None)
        return results
