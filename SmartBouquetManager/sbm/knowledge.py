"""Local knowledge about regions, channel families, former names and viewing habits.

These are editorial recommendations from general knowledge. They have NOT been
verified against cited sources and are not an official channel numbering.
"""
VERSION = "2026-12-04.1"

# state -> (third programme family, words that identify the preferred regional variant)
REGIONS = {
    "BW": ("swr", ("bw", "baden")), "BY": ("br", ("süd",)), "BE": ("rbb", ("berlin",)),
    "BB": ("rbb", ("brandenburg",)), "HB": ("radiobremen", ()), "HH": ("ndr", ("hh", "hamburg")),
    "HE": ("hr", ()), "MV": ("ndr", ("mv",)), "NI": ("ndr", ("nds", "niedersachsen")),
    "NW": ("wdr", ("köln",)), "RP": ("swr", ("rp", "rheinland")), "SL": ("sr", ()),
    "SN": ("mdr", ("sachsen",)), "ST": ("mdr", ("anhalt",)), "SH": ("ndr", ("sh", "schleswig")),
    "TH": ("mdr", ("thüringen",)),
}
STATE_WORDS = {
    "baden-württemberg": "BW", "stuttgart": "BW", "karlsruhe": "BW", "bayern": "BY", "münchen": "BY",
    "nürnberg": "BY", "franken": "BY", "berlin": "BE", "brandenburg": "BB", "potsdam": "BB", "bremen": "HB",
    "hamburg": "HH", "hessen": "HE", "frankfurt": "HE", "mecklenburg": "MV", "rostock": "MV",
    "niedersachsen": "NI", "hannover": "NI", "nordrhein": "NW", "nrw": "NW", "köln": "NW", "düsseldorf": "NW",
    "dortmund": "NW", "essen": "NW", "rheinland-pfalz": "RP", "mainz": "RP", "saarland": "SL",
    "sachsen-anhalt": "ST", "magdeburg": "ST", "sachsen": "SN", "dresden": "SN", "leipzig": "SN",
    "schleswig": "SH", "kiel": "SH", "thüringen": "TH", "erfurt": "TH",
}
CITY_VARIANT = {"düsseldorf": "düsseldorf", "köln": "köln", "dortmund": "dortmund", "essen": "essen",
                "münster": "münster", "bielefeld": "bielefeld", "aachen": "aachen", "bonn": "bonn",
                "siegen": "siegen", "wuppertal": "wuppertal", "duisburg": "duisburg", "franken": "nord",
                "nürnberg": "nord"}
THIRDS = ("br", "wdr", "ndr", "mdr", "hr", "swr", "rbb", "sr", "radiobremen")

# family -> accepted programme keys (normalised name without HD/SD and national suffix)
FAMILIES = {
    "daserste": ("daserste",), "zdf": ("zdf",), "rtl": ("rtl", "rtltelevision"), "sat1": ("sat1",),
    "prosieben": ("prosieben", "pro7"), "vox": ("vox",), "rtlzwei": ("rtlzwei", "rtl2"),
    "kabeleins": ("kabeleins", "kabel1"), "3sat": ("3sat",), "arte": ("arte",), "phoenix": ("phoenix",),
    "kika": ("kika",), "one": ("one",), "zdfneo": ("zdfneo",), "zdfinfo": ("zdfinfo",),
    "ardalpha": ("ardalpha",), "tagesschau24": ("tagesschau24",), "superrtl": ("superrtl", "toggo"),
    "ntv": ("ntv",), "welt": ("welt",), "n24doku": ("n24doku",), "dmax": ("dmax",), "sport1": ("sport1",),
    "eurosport": ("eurosport", "eurosport1"), "nitro": ("nitro", "rtlnitro"), "sixx": ("sixx",),
    "orf1": ("orf1", "orfeins"), "orf2": ("orf2",), "orf3": ("orf3", "orfiii"), "orfsport": ("orfsport", "orfsport+"),
    "atv": ("atv",), "puls4": ("puls4",), "servustv": ("servustv",), "srf1": ("srf1",),
    "srfzwei": ("srfzwei", "srf2"), "srfinfo": ("srfinfo",), "nickelodeon": ("nickelodeon", "nick"),
}
PRIVATE_HDPLUS = ("rtl", "sat1", "prosieben", "vox", "rtlzwei", "kabeleins", "superrtl", "nitro", "sixx", "ntv")

# Former name -> family today. None: discontinued without successor.
HISTORY = {
    "ard": "daserste", "erstesdeutschesfernsehen": "daserste", "bayerischesfernsehen": "br", "west3": "wdr",
    "nord3": "ndr", "hessen3": "hr", "südwest3": "swr", "einsfestival": "one", "n3": "ndr", "b1": "rbb",
    "orfb1": "rbb", "kinderkanal": "kika", "tm3": None, "einsplus": None, "zdftheaterkanal": None,
    "zdfkultur": None, "premiere": None, "dsf": "sport1", "n24": "welt",
}

PUBLIC_MAIN = ("daserste", "zdf", "@third")
PRIVATE_90 = ("rtl", "sat1", "prosieben", "rtlzwei", "vox", "kabeleins")
PUBLIC_SPECIAL = ("zdfneo", "one", "zdfinfo", "tagesschau24", "ardalpha", "kika", "phoenix")
# "@third": third programme of the home region, "@others": the remaining third programmes
ERAS = {
    "1970": PUBLIC_MAIN + ("@others",),
    "1980": PUBLIC_MAIN + ("@others", "3sat", "rtl", "sat1"),
    "1990": PUBLIC_MAIN + PRIVATE_90 + ("3sat", "arte", "@others", "ntv", "superrtl", "eurosport", "sport1"),
    "2000": PUBLIC_MAIN + PRIVATE_90 + ("superrtl", "3sat", "arte", "kika", "phoenix", "@others", "ntv",
                                         "eurosport", "sport1"),
    "2010": PUBLIC_MAIN + ("rtl", "sat1", "prosieben", "vox", "kabeleins", "rtlzwei", "zdfneo", "one", "arte",
                           "3sat", "@others", "nitro", "sixx", "dmax", "superrtl", "kika"),
    "modern": PUBLIC_MAIN + ("rtl", "sat1", "prosieben", "vox", "kabeleins", "rtlzwei", "zdfneo", "one", "arte",
                             "3sat", "phoenix", "zdfinfo", "tagesschau24", "ntv", "welt", "@others"),
}
NATIONAL = {
    "AT": ("orf1", "orf2", "orf3", "atv", "puls4", "servustv", "daserste", "zdf", "3sat", "arte"),
    "CH": ("srf1", "srfzwei", "srfinfo", "daserste", "zdf", "orf1", "orf2", "3sat", "arte"),
}
THEMES = {  # id -> (title, genre fragments, families that belong to it anyway)
    "news": ("Nachrichten", ("nachrichten", "news", "information"), ("tagesschau24", "ntv", "welt", "phoenix")),
    "documentary": ("Dokumentationen", ("doku", "documentary", "wissen"),
                    ("arte", "3sat", "phoenix", "zdfinfo", "ardalpha", "n24doku")),
    "sport": ("Sport", ("sport",), ("sport1", "eurosport", "orfsport")),
    "movies": ("Filme", ("film", "movie"), ()),
    "series": ("Serien", ("serie", "series"), ()),
    "kids": ("Kinder", ("kinder", "kids", "children"), ("kika", "superrtl", "nickelodeon")),
    "music": ("Musik", ("musik", "music"), ()),
}
