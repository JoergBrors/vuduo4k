# Smart Bouquet Manager
Local web application for Enigma2 bouquets, targeting the original VU+ Duo 4K (`duo4k`) with OpenATV 8.0.1. Version 0.2.0: **tested with synthetic data only, not yet qualified on the receiver. Prerelease v0.2.0: [installation](docs/INSTALL.md).**

## What it does
- Reads lamedb v4/v5 (Astra 19.2° East, TV and radio).
- Optionally downloads the public ASTRA list on a schedule (off by default, [ADR 0010](docs/adr/0010-astra-download.md)).
- Imports a manually downloaded ASTRA XLSX and saved channel detail pages, and reports added/removed/changed channels.
- Matches deterministically; ambiguous or missing entries are left for review.
- Templates (federal state by name heuristic, public broadcasters, HD+, SD) and AI proposals in the bouquet tab.
- Full backup and restore of lamedb and all bouquet files.
- German web UI: search and filters, bouquet editor (multi-select, drag & drop, Alt+arrows), rule-based bouquets, export.
- Previews a diff, backs up, applies atomically, rolls back on failure and restores on request.
- Optional OpenAI assistant that proposes rules only. Everything else works without a key.

## Try it on a Mac
```sh
cd SmartBouquetManager
make test
python3 -m sbm --directory /path/to/copy/of/enigma2 --data /tmp/sbm-data --no-openwebif
```
Open http://127.0.0.1:8090. Work on a copy; never commit receiver data.

The previous commands still work: `python3 app.py --directory DIR` and `python3 astra.py sender.xlsx --lamedb FILE [--fta-hd --german --bouquet]`.

## Bouquet planner
Tab "Bouquets": describe how you watch TV (region, decade, HD+, fixed positions) and get an ordered preview with reasons. Works without AI; with OpenAI the wish may be free text. Selection and validity are decided locally ([ADR 0012](docs/adr/0012-ai-bouquet-planner.md)). Historical orders are recommendations, not verified history.

## Background scan (experimental)
Optional package `smartbouquetmanager-scan` plus the tab "Suchlauf". It reads the service table of single transponders on tuners that are free and configured for 19.2E, and lists what it finds. lamedb changes only if you select new services for takeover; that only adds, after a full backup ([ADR 0015](docs/adr/0015-lamedb-takeover.md), hardware observations there). **It has never run on a receiver; uninterrupted TV, recording or streaming is not guaranteed.** The GUI must be restarted once by you after installing it. Details and open risks: [ADR 0011](docs/adr/0011-background-scan.md).

## Data source
Private use only ([terms](https://astra.de/nutzungsbedingungen-1)); do not redistribute the data.

**Automatic (opt-in):** tab "ASTRA & Abgleich": confirm the terms, choose an interval, or press the update button. Command line: `smartbouquetmanager astra-update`. The list is the JSON behind the site's XLSX button; the interface is undocumented.

**Manual fallback:**
- XLSX: button "XLSX Herunterladen" on https://astra.de/tv-radio-mehr/senderuebersicht?layout=list
- JSON (recommended, includes countries of origin and packages): open https://astra.de/channel-finder/listing and save the page. This is the site's internal, undocumented interface and can change without notice.

## Limits you should know
- A UHD channel appears on the receiver only if its transponder was scanned. The catalogue view says when a transponder is missing; service references are never invented.
- Country of origin comes from the JSON list, detail pages or manual correction; the XLSX has none. Target market only from detail pages. Unknown values match no filter.
- "Public broadcaster" is a name heuristic. HD+ is shown only when the data names HD+ as provider. Neither says anything about your card's entitlement.
- Manual mapping offers only services on the same transponder.
- Recording detection and reload need OpenWebif; without it you confirm and reload yourself.

## Build status
IPK installation, service start, reinstall, upgrade and removal pass in the OpenATV 8.0.1 duo4k rootfs under ARM emulation. This is not a hardware test.

## Documentation
[Installation](docs/INSTALL.md) · [Operations](docs/OPERATIONS.md) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Security](docs/SECURITY.md) · [Testing](docs/TESTING.md) · [Development](docs/DEVELOPMENT.md) · [Requirements](docs/REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md) · [Handover](docs/HANDOVER.md) · [Status](IMPLEMENTATION_STATUS.md)

ADRs: [0009](docs/adr/0009-remove-bitbake.md) · [0008](docs/adr/0008-local-development-environment.md) · [0007](docs/adr/0007-openatv-build-and-test.md) · [0001](docs/adr/0001-local-first.md) · [0002](docs/adr/0002-astra-import.md) · [0003](docs/adr/0003-release-and-safety.md) · [0004](docs/adr/0004-json-storage-and-transactions.md) · [0005](docs/adr/0005-web-security.md) · [0006](docs/adr/0006-openai-rules-only.md)

## Local development
In the repository root: `make setup`, `make run`, `make check`. Details: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
