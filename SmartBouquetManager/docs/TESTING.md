# Testing
Development setup: `make setup`; run all commands in the repository root.

| Level | Command | Needs | CI |
|---|---|---|---|
| Quality | `make lint` | ruff, mypy | ci |
| Unit | `make unit` | pytest | ci |
| Integration (HTTP, security, transactions, OpenWebif contract) | `make integration-test` | pytest | ci |
| All, standard library only | `make test` | Python 3.9+ | ci (3.9) |
| Browser end-to-end (WebKit, Chromium) | `make browser-test` | Playwright 1.60 | ci |
| IPK build and static validation | `make package-validate` | Python | ci |
| ARM32 install, service, reinstall, remove | `make package-test` | Docker with ARM emulation, 177 MB image once | openatv |
| Test suite on the image's ARM32 Python | `make arm-test` | same | openatv |
| Installed IPK: login, import, apply, restore | `make emulator-test` | same | openatv |
| BitBake parse | `make bitbake-parse` | Docker | openatv (parse + do_install) |
| BitBake full IPK | `make bitbake-package` | Docker, long, many GB | on demand |
| Hardware probe (read-only) | `python3 SmartBouquetManager/tools/hil.py probe root@RECEIVER` | SSH key | not set up |

The package test also asserts that every Python module the application loads belongs to a package in `Depends` (`Emulator/rootfs_deps.py`). The image never booted, so the test first creates the volatile directories and finishes pending package configuration.

## Data classes
- **Synthetic:** all automated tests.
- **Real data:** one manual import check of the astra.de export and JSON and one real lamedb v4 (2026-12-04); files not in git.
- **Target userspace:** OpenATV 8.0.1 duo4k rootfs under emulation.
- **Hardware:** no test performed.

`arm-test` omits `test_packaging`, `test_hil` and `test_devtools`, which test host tooling.

Not covered: TLS in automation, live OpenAI, live GitHub release, a running OpenWebif, upgrade from an older version, boot autostart, load.
