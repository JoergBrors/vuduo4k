"""Compatibility entry point: `python3 app.py --directory DIR` starts the web UI."""
import sys

from sbm.__main__ import main
from sbm.enigma2 import parse_lamedb, render_bouquet

__all__ = ["read_services", "render_bouquet"]


def read_services(path):
    """{reference: name} of the Astra 19.2E TV services."""
    return {ref: s.name for ref, s in parse_lamedb(path).services.items() if s.kind == "tv"}


if __name__ == "__main__":
    sys.exit(main(["serve"] + sys.argv[1:]))
