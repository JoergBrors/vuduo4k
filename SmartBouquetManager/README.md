# Smart Bouquet Manager
Development prototype for VU+ Duo 4K / OpenATV. The current implementation is read-only with bouquet export, not an installed service.
## Quick start (macOS)
```sh
git clone https://github.com/JoergBrors/vuduo4k.git
cd vuduo4k/SmartBouquetManager
make test
python3 app.py --directory /path/to/sanitized/enigma2
```
Open http://127.0.0.1:8090. The directory needs a lamedb v4 file. Do not commit copied receiver data.
## ASTRA import
Download XLSX manually from https://astra.de/tv-radio-mehr/senderuebersicht?layout=list&pager=no and keep it outside git.
```sh
python3 astra.py sender.xlsx --lamedb /path/to/lamedb --fta-hd --german > report.json
python3 astra.py sender.xlsx --lamedb /path/to/lamedb --fta-hd --german --bouquet > userbouquet.astra.tv
```
Only unique matches are exported. No automatic import into receiver; real ASTRA XLSX schema still unverified. German-language filtering is not country filtering.
## Documentation
- [Architecture and data model](docs/ARCHITECTURE.md)
- [Requirements and roadmap](docs/REQUIREMENTS.md)
- [Development and testing](docs/DEVELOPMENT.md)
- [Build, installation and operations](docs/OPERATIONS.md)
- [API contract](docs/API.md)
- [Security and privacy](docs/SECURITY.md)
- [Agent handover](docs/HANDOVER.md)
- [Implementation status](IMPLEMENTATION_STATUS.md)
- [ADR 0001](docs/adr/0001-local-first.md), [ADR 0002](docs/adr/0002-astra-import.md), [ADR 0003](docs/adr/0003-release-and-safety.md)
