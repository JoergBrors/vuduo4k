"""Compatibility CLI: match an ASTRA XLSX against a lamedb, write to stdout."""
import argparse
import json
from pathlib import Path

from sbm.astra import catalog, read_xlsx
from sbm.enigma2 import parse_lamedb, render_bouquet
from sbm.matching import Matcher


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("xlsx", type=Path)
    parser.add_argument("--lamedb", type=Path, default=Path("/etc/enigma2/lamedb"))
    parser.add_argument("--fta-hd", action="store_true", help="Nur freie HD/UHD-Sender")
    parser.add_argument("--german", action="store_true", help="Nur deutschsprachige Sender (kein Herkunftslandfilter)")
    parser.add_argument("--bouquet", action="store_true", help="Nur eindeutige Treffer als Bouquet auf stdout")
    args = parser.parse_args()
    services = parse_lamedb(args.lamedb).services
    channels, _ = catalog(read_xlsx(args.xlsx))
    matches = Matcher(services).match_all(channels)
    rows = [dict(c, **matches[c["id"]]) for c in channels
            if (not args.fta_hd or c["fta"] is True and c["quality"] in ("HD", "UHD"))
            and (not args.german or {"deutsch", "german"} & {v.casefold() for v in c["languages"]})]
    if args.bouquet:
        refs = [r["reference"] for r in rows if r["reference"] and services[r["reference"]].kind == "tv"]
        print(render_bouquet("ASTRA Auswahl", refs, services), end="")
    else:
        print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
