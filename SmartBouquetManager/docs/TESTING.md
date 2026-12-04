# Testing
| Command | Covers |
|---|---|
| `make test` | unit, integration, HTTP/API contract, security, XLSX, lamedb, backup/restore/rollback, package content and reproducibility |
| `make browser-test` | end-to-end in WebKit and Chromium (`pip install playwright && playwright install`) |
| `make package-test` | opkg install, reinstall, remove in an OpenWrt container (Docker) |

CI runs `make test` on Python 3.9 and 3.13, the browser test and the package test.

## Data classes
- **Synthetic:** every fixture in `tests/fixtures.py`. All automated results rest on these.
- **Real data:** one manual import check of the astra.de export and JSON (2026-12-04); and one real lamedb v4 (parse and match); files not in git.
- **Hardware:** no test performed.

Not covered: TLS handshake, live OpenAI, live GitHub release, OpenWebif responses, upgrade from an older package version, load.

Record hardware results with date, model, firmware and outcome, without serial numbers or addresses.
