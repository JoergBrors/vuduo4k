# Smart Bouquet Manager
Local web application for Enigma2 bouquets, targeting the original VU+ Duo 4K (`duo4k`) with OpenATV 8.0.1. Version 0.2.0: **tested with synthetic data only, not yet qualified on the receiver, not released.**

## What it does
- Reads lamedb v4/v5 (Astra 19.2° East, TV and radio).
- Imports a manually downloaded ASTRA XLSX and saved channel detail pages, and reports added/removed/changed channels.
- Matches deterministically; ambiguous or missing entries are left for review.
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

## Data source
Save the list yourself in a browser; the application never fetches from astra.de ([ADR 0002](docs/adr/0002-astra-import.md)). Do not redistribute the data.
- XLSX: button "XLSX Herunterladen" on https://astra.de/tv-radio-mehr/senderuebersicht?layout=list
- JSON (recommended, includes countries of origin and packages): open https://astra.de/channel-finder/listing and save the page. This is the site's internal, undocumented interface and can change without notice.

## Limits you should know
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
