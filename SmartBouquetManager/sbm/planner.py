"""Personal bouquet planner. Selection, validity and fixed rules are always local.

An AI may only order candidates by their internal id (see assistant.py).
"""
import re

from . import knowledge as k
from . import rules
from .textutil import contains, norm

ERAS = tuple(k.ERAS)
QUALITY_ORDERS = {"best": ("UHD", "HD", "", "SD"), "hd": ("HD", "UHD", "", "SD"), "sd": ("SD", "", "HD", "UHD")}
SCOPES = ("all", "public", "free", "main")
MAX_ITEMS = 1000


def default_profile() -> dict:
    return {"country": "DE", "state": "", "city": "", "era": "modern", "scope": "all", "quality": "best",
            "hdplus": False, "paytv": False, "regional": True, "dedupe": True, "max_channels": 0,
            "pinned": [], "favourites": [], "exclude": [], "themes": [], "interests": [],
            "keep_bouquet": "", "keep_first": 0, "wish": "", "group_all": True}


def clean_profile(raw) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("Profil muss ein Objekt sein")
    result = default_profile()
    if set(raw) - set(result):
        raise ValueError("Unbekanntes Profilfeld")
    choices = {"country": ("DE", "AT", "CH"), "state": ("",) + tuple(k.REGIONS), "era": ERAS,
               "scope": SCOPES, "quality": tuple(QUALITY_ORDERS)}
    for key, value in raw.items():
        default = result[key]
        if isinstance(default, bool):
            ok = isinstance(value, bool)
        elif isinstance(default, int):
            ok = isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_ITEMS
        elif isinstance(default, list):
            ok = isinstance(value, list) and len(value) <= 200 and all(isinstance(v, str) and len(v) <= 100 for v in value)
            if key in ("themes", "interests"):
                ok = ok and not set(value) - set(k.THEMES)
        else:
            ok = isinstance(value, str) and len(value) <= 2000 and (key not in choices or value in choices[key])
        if not ok:
            raise ValueError(f"Ungültiger Wert: {key}")
        result[key] = value
    return result


def from_text(text: str, profile: dict) -> dict:
    """Simple keyword reading of a wish, for use without AI. Only fills what it clearly finds."""
    found = dict(profile)
    low = text.casefold()
    if "österreich" in low:
        found["country"] = "AT"
    elif "schweiz" in low:
        found["country"] = "CH"
    # a named town counts before the state: "Düsseldorf in NRW" means the Düsseldorf edition
    for word in sorted(k.STATE_WORDS, key=lambda w: w not in k.CITY_VARIANT):
        if re.search(r"\b" + re.escape(word), low):
            found["country"], found["state"] = "DE", k.STATE_WORDS[word]
            found["city"] = k.CITY_VARIANT.get(word, "")
            break
    year = re.search(r"\b(?:um |anno )?(19[789]0|20[012]0|2000)(?:er)?", low)
    if year:
        found["era"] = year.group(1) if year.group(1) in k.ERAS else "modern"
    limit = re.search(r"(?:maximal|höchstens|max\.?)\s+(\d{1,3})", low)
    if limit:
        found["max_channels"] = int(limit.group(1))
    if "hd+" in low and not re.search(r"\b(kein|keine|ohne)\s+hd\+", low):
        found["hdplus"] = True
    if "öffentlich" in low and "privat" not in low and "rtl" not in low:
        found["scope"] = "public"
    if "frei empfangbar" in low:
        found["scope"] = "free"
    return found


def quality_rank(quality: str, profile: dict) -> int:
    order = QUALITY_ORDERS[profile["quality"]]
    return order.index(quality) if quality in order else len(order)


def locate(profile: dict) -> dict:
    """Town and state named in the town field or in the wish; the town selects the local edition."""
    for text in (profile["city"], profile["wish"]):
        if text.strip():
            found = from_text(text, dict(profile, city=""))
            if found["city"] and profile["state"] in ("", found["state"]):
                return dict(profile, country="DE", state=found["state"], city=found["city"])
    return dict(profile, city=profile["city"].strip().casefold())


def habitual_sort(rows: dict, refs: list, profile: dict) -> list:
    """Order services the habitual way. The third programmes stay together; unknown ones keep their order."""
    order = [family for family, _ in era_order(profile)]
    home = k.REGIONS.get(profile["state"], ("",))[0]
    others = next((n for n, family in enumerate(order) if family in k.THIRDS and family != home), len(order))
    info = {}
    for position, ref in enumerate(refs):
        row = rows.get(ref)
        key, family, variant = programme(row["name"]) if row else ("", "", [])
        slot = next((n for n, wanted in enumerate(order) if wanted in (family, key)), None)
        if row and slot is not None:
            rank = (_variant_rank(variant, family, profile), quality_rank(row["quality"], profile), norm(row["name"]))
            info[ref] = (slot, family or key, rank, position)
    best: dict = {}
    for ref, (_, family, rank, _) in info.items():
        if family not in best or rank < info[best[family]][2]:
            best[family] = ref

    def sort_key(item):
        position, ref = item
        if ref not in info:
            return (2, 0, 0, (), position)
        slot, family, rank, _ = info[ref]
        if best[family] == ref:
            return (0, slot, 0, (), position)
        if family == home:  # further editions of the own third programme open the block of the others
            return (0, others, -1, rank, position)
        if family in k.THIRDS:  # editions of another third programme stay next to it
            return (0, slot, 1, rank, position)
        return (1, slot, 0, rank, position)

    return [ref for _, ref in sorted(enumerate(refs), key=sort_key)]


def programme(name: str):
    """(programme key, family, variant words) of a service name."""
    words = [w for w in re.split(r"[\s_]+", name.casefold()) if w and w not in ("hd", "sd")]
    words = [re.sub(r"(?<=\w{3})hd$", "", w) for w in words]
    variant: list = []
    while len(words) > 1 and words[-1] in ("austria", "österreich", "schweiz", "deutschland", "a", "ch"):
        variant.insert(0, words.pop())
    key = norm(" ".join(words))
    first = norm(words[0].split("-")[0]) if words else ""
    if first == "radio" and key.startswith("radiobremen"):
        first = "radiobremen"
    if first in k.THIRDS:
        return key, first, [w for w in words[1:] if w not in ("fernsehen", "fs", "tv", "bremen")] + variant
    if first.startswith("orf2"):
        return "orf2", "orf2", [first[4:]] + words[1:]
    for family, keys in k.FAMILIES.items():
        if key in keys:
            return family, family, variant
    if key.startswith("servustv"):
        return "servustv", "servustv", words[1:] + variant
    return norm(" ".join(words + variant)), "", variant


def resolve_family(name: str):
    """Family for a name as a person would write it, including former names. None: discontinued."""
    key = norm(name)
    if key in k.HISTORY:
        return k.HISTORY[key]
    found_key, family, _ = programme(name)
    return family or found_key


def _variant_rank(variant: list, family: str, profile: dict) -> int:
    text = " ".join(variant)
    if family in k.THIRDS:
        if profile["city"] and profile["city"] in text:
            return 0
        home = k.REGIONS.get(profile["state"])
        if home and family == home[0] and any(w in text for w in home[1]):
            return 1
        return 2
    national = {"AT": ("austria", "österreich", "a"), "CH": ("schweiz", "ch"), "DE": ("deutschland",)}
    if not variant:
        return 1 if profile["country"] != "DE" else 0
    return 0 if set(variant) & set(national[profile["country"]]) else 2


def _excluded(row: dict, family: str, profile: dict) -> bool:
    return any(norm(x) and (contains(row["name"], x) or resolve_family(x) == family != "") for x in profile["exclude"])


def _usable(row: dict, family: str, profile: dict) -> bool:
    hdplus = row["hdplus"] is True or (row["quality"] == "HD" and family in k.PRIVATE_HDPLUS and row["fta"] is False)
    return row["fta"] is not False or profile["paytv"] or (profile["hdplus"] and hdplus)


def candidates(rows: list, profile: dict):
    """One entry per programme with the best usable local service. Returns (candidates, blocked names)."""
    order = QUALITY_ORDERS[profile["quality"]]
    groups: dict = {}
    blocked: dict = {}
    for row in rows:
        if row["kind"] != "tv":
            continue
        key, family, variant = programme(row["name"])
        if not key:
            continue
        # third programmes and ORF2: one regional variant per family unless the user wants all
        group = family if profile["dedupe"] and family else key if profile["dedupe"] else row["ref"]
        if profile["scope"] == "public" and not row["public"]:
            continue
        if profile["scope"] == "free" and row["fta"] is False:
            continue
        if _excluded(row, family, profile):
            continue
        if not _usable(row, family, profile):
            blocked.setdefault(group, row["name"])
            continue
        rank = (_variant_rank(variant, family, profile), order.index(row["quality"]) if row["quality"] in order else 2,
                row["fta"] is None, row["name"], row["ref"])
        if group not in groups or rank < groups[group][0]:
            groups[group] = (rank, {"key": key, "family": family, "ref": row["ref"], "name": row["name"],
                                    "quality": row["quality"], "genre": row["genre"], "public": row["public"],
                                    "access": {True: "frei", False: "verschlüsselt", None: "unbekannt"}[row["fta"]],
                                    "provider": row.get("provider", ""), "languages": row.get("languages", []),
                                    "countries": row.get("countries", []), "hdplus": row.get("hdplus") is True})
    result = [entry for _, entry in sorted(groups.values(), key=lambda g: (norm(g[1]["name"]), g[1]["ref"]))]
    return result, sorted(name for group, name in blocked.items() if group not in groups)


def _in_theme(entry: dict, theme: str) -> bool:
    _, fragments, families = k.THEMES[theme]
    genre = norm(entry["genre"])
    return entry["family"] in families or any(f in genre for f in fragments)


def era_order(profile: dict) -> list:
    """Families in the habitual order, with the reason for each."""
    home = k.REGIONS.get(profile["state"], ("", ()))[0] if profile["country"] == "DE" else ""
    base = k.NATIONAL.get(profile["country"]) or k.ERAS[profile["era"]]
    label = "heute" if profile["era"] == "modern" else f"{profile['era']}er"
    national = {"AT": "Österreich", "CH": "Schweiz"}.get(profile["country"])
    result = []
    for slot in base:
        if slot == "@third":
            if home and profile["regional"]:
                result.append((home, "Drittes Programm Ihrer Region"))
        elif slot == "@others":
            result.extend((t, "Weiteres drittes Programm") for t in k.THIRDS if t != home or not profile["regional"])
        else:
            reason = f"Übliche Reihenfolge: {national}" if national else f"Gewohnte Reihenfolge ({label}, Empfehlung)"
            result.append((slot, reason))
    return result


def _find(entries: list, wanted: str):
    family = resolve_family(wanted)
    if family is None:
        return None
    return next((e for e in entries if family in (e["family"], e["key"])), None)


def local_plan(pool: list, profile: dict) -> list:
    """[{name, items:[(entry, reason)]}] without any AI."""
    main, seen = [], set()

    def add(entry, reason):
        if entry and entry["ref"] not in seen:
            seen.add(entry["ref"])
            main.append((entry, reason))

    for name in profile["favourites"]:
        add(_find(pool, name), "Ihr Favorit")
    if profile["interests"]:
        for theme in profile["interests"]:
            for family in k.THEMES[theme][2]:
                add(_find(pool, family), "Ihr Interesse: " + k.THEMES[theme][0])
            for entry in pool:
                if _in_theme(entry, theme):
                    add(entry, "Ihr Interesse: " + k.THEMES[theme][0])
    for family, reason in era_order(profile):
        add(_find(pool, family), reason)
    if profile["scope"] != "main":
        for entry in sorted(pool, key=lambda e: (not e["public"], quality_rank(e["quality"], profile), norm(e["name"]))):
            add(entry, "Öffentlich-rechtliches Programm" if entry["public"] else "Weiteres Programm")
    result = [{"name": "Hauptprogramme", "items": main}]
    for theme in profile["themes"]:
        found = sorted((e for e in pool if _in_theme(e, theme)), key=lambda e: quality_rank(e["quality"], profile))
        items = [(e, k.THEMES[theme][0]) for e in found]
        result.append({"name": k.THEMES[theme][0], "items": items})
    return result


def enforce(plan: list, pool: list, profile: dict, kept: list):
    """Apply binding rules to any plan (local or AI). Order given by the planner is preserved."""
    missing = []
    first = [({"ref": ref, "name": name, "quality": "", "access": "unbekannt"}, "Bestehender Programmplatz")
             for ref, name in kept]
    for name in profile["pinned"]:
        entry = _find(pool, name)
        if entry:
            first.append((entry, "Fester Programmplatz"))
        else:
            missing.append(name)
    result = []
    for number, bouquet in enumerate(plan):
        seen, items = set(), []
        for entry, reason in (first if number == 0 else []) + bouquet["items"]:
            if entry["ref"] not in seen:
                seen.add(entry["ref"])
                items.append({"ref": entry["ref"], "name": entry["name"], "quality": entry["quality"],
                              "access": entry["access"], "reason": reason})
        limit = profile["max_channels"] if number == 0 else 0
        items = items[:limit or MAX_ITEMS]
        result.append({"name": rules.check_title(bouquet["name"]), "kind": "tv", "reason": bouquet.get("reason", ""),
                       "refs": [i["ref"] for i in items], "items": items})
    return result, missing


def group_rest(bouquets: list, rows: list, pool: list, profile: dict):
    """Put every service that no bouquet holds into a rest group. Returns (groups, excluded count)."""
    used = {ref for b in bouquets for ref in b["refs"]}
    offered = {e["ref"]: e for e in pool}
    groups: dict = {}
    excluded = 0
    for row in sorted(rows, key=lambda r: (norm(r["name"]), r["ref"])):
        if row["ref"] in used:
            continue
        _, family, _ = programme(row["name"])
        entry = offered.get(row["ref"])
        if _excluded(row, family, profile):
            excluded += 1
            continue
        if row["kind"] == "radio":
            title = "Radio"
        elif entry:
            theme = next((t for t in k.THEMES if _in_theme(entry, t)), None)
            title = "Weitere: " + k.THEMES[theme][0] if theme else "Weitere Sender"
        elif not _usable(row, family, profile):
            title = "Verschlüsselt (nicht freigeschaltet)"
        elif family in k.THIRDS or family == "orf2":
            title = "Weitere Regionalprogramme"
        else:
            title = "Weitere Varianten und Sender"
        groups.setdefault((row["kind"], title), []).append(
            {"ref": row["ref"], "name": row["name"], "quality": row["quality"],
             "access": {True: "frei", False: "verschlüsselt", None: "unbekannt"}[row["fta"]], "reason": ""})
    result = []
    for (kind, title), items in sorted(groups.items()):
        items.sort(key=lambda i: quality_rank(i["quality"], profile))  # stable: by name within a quality
        for start in range(0, len(items), MAX_ITEMS):
            part = items[start:start + MAX_ITEMS]
            name = title if not start else f"{title} {start // MAX_ITEMS + 1}"
            result.append({"name": name, "kind": kind, "refs": [i["ref"] for i in part], "items": part,
                           "reason": "Lokal ergänzt, damit kein Sender fehlt"})
    return result, excluded


def finish(plan: list, rows: list, pool: list, blocked: list, profile: dict, kept: list, source: str) -> dict:
    bouquets, missing = enforce(plan, pool, profile, kept)
    expected = []
    for family, _ in era_order(profile)[:12]:
        if not _find(pool, family) and family not in expected:
            expected.append(family)
    diagnostics = {"local_tv_services": sum(r["kind"] == "tv" for r in rows), "candidates": len(pool),
                   "blocked_encrypted": len(blocked)}
    if not any(b["refs"] for b in bouquets):
        diagnostics["hint"] = ("lamedb enthält keine TV-Sender" if not diagnostics["local_tv_services"]
                               else "Kein Kandidat: Umfang, Ausschlüsse und HD+/Pay-TV-Einstellung prüfen")
    bouquets = [b for b in bouquets if b["refs"]]
    if profile["group_all"]:
        rest, excluded = group_rest(bouquets, rows, pool, profile)
        bouquets += rest
        diagnostics["excluded"] = excluded
    placed = {ref for b in bouquets for ref in b["refs"]}
    diagnostics.update(services=len(rows), unassigned=sum(r["ref"] not in placed for r in rows))
    return {"source": source, "bouquets": bouquets, "missing": missing,
            "not_found": expected, "blocked": blocked[:100], "diagnostics": diagnostics,
            "knowledge": k.VERSION, "profile": profile}
