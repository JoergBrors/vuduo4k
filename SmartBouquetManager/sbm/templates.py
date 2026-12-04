"""Fixed bouquet templates. They only select services the receiver already has.

Federal states are recognised by words in the service name; the source data has no
such field, so this is a heuristic that the user reviews before adopting it.
"""
import re
from typing import Dict, List

from . import rules

# name, words a service name must start a word with, words that exclude it
STATES = {
    "bw": ("Baden-Württemberg", ("swr bw", "swr fernsehen bw", "baden", "regio tv"), ()),
    "by": ("Bayern", ("br süd", "br nord", "br fernsehen", "bayern", "franken", "münchen", "niederbayern"), ()),
    "be": ("Berlin", ("rbb berlin", "berlin"), ()),
    "bb": ("Brandenburg", ("rbb brandenburg", "brandenburg"), ()),
    "hb": ("Bremen", ("radio bremen", "bremen", "ns/bremen"), ()),
    "hh": ("Hamburg", ("ndr fs hh", "hamburg"), ()),
    "he": ("Hessen", ("hr-fernsehen", "hr fernsehen", "hessen", "rheinmain"), ()),
    "mv": ("Mecklenburg-Vorpommern", ("ndr fs mv", "mecklenburg"), ()),
    "ni": ("Niedersachsen", ("ndr fs nds", "niedersachsen", "ns/bremen"), ()),
    "nw": ("Nordrhein-Westfalen", ("wdr", "nrw"), ()),
    "rp": ("Rheinland-Pfalz", ("swr rp", "rheinland"), ()),
    "sl": ("Saarland", ("sr fernsehen", "saarland"), ()),
    "sn": ("Sachsen", ("mdr sachsen", "sachsen"), ("anhalt",)),
    "st": ("Sachsen-Anhalt", ("mdr s-anhalt", "mdr sachsen-anhalt", "sachsen-anhalt"), ()),
    "sh": ("Schleswig-Holstein", ("ndr fs sh", "schleswig"), ()),
    "th": ("Thüringen", ("mdr thüringen", "thüringen"), ()),
}
NATIONAL = ("das erste", "zdf")
TEMPLATES = {"bundesland": "Bundesland", "public": "Öffentlich-rechtlich", "hdplus": "HD+", "sd": "SD"}


def _has(name: str, words) -> bool:
    return any(re.search(r"(?<![\w-])" + re.escape(word), name.casefold()) for word in words)


def _state(rows: List[dict], code: str) -> List[dict]:
    _, words, excluded = STATES[code]
    usable = [r for r in rows if r["kind"] == "tv" and "mediathek" not in r["name"].casefold()]
    national = [r for word in NATIONAL for r in rules.sort_rows(usable, ["name"])
                if re.fullmatch(re.escape(word) + r"( hd)?", r["name"].casefold())]
    regional = [r for r in usable if _has(r["name"], words) and not any(x in r["name"].casefold() for x in excluded)]
    return national + rules.sort_rows(regional, ["public_first", "name"])


def build(rows: List[dict], template: str, state: str = "") -> dict:
    """Return one proposal {name, kind, refs}."""
    if template == "bundesland":
        if state not in STATES:
            raise ValueError("Bitte ein Bundesland wählen")
        name, selected = STATES[state][0], _state(rows, state)
    elif template in ("public", "hdplus", "sd"):
        filters: Dict[str, dict] = {"public": {"public": True}, "hdplus": {"hdplus": True}, "sd": {"qualities": ["SD"]}}
        wanted = filters[template]
        f = rules.clean_filter(dict(wanted, kind="tv"))
        name = TEMPLATES[template]
        selected = rules.sort_rows([r for r in rows if rules.matches_filter(r, f)], ["public_first", "quality", "name"])
    else:
        raise ValueError("Unbekannte Vorlage")
    return {"name": name, "kind": "tv", "refs": list(dict.fromkeys(r["ref"] for r in selected))}


def catalogue() -> dict:
    return {"templates": TEMPLATES, "states": {code: value[0] for code, value in STATES.items()}}
