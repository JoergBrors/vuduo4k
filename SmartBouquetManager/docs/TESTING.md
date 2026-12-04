# Testing
Background scan: `tests/test_scan.py` uses simulated tuners. It says nothing about Enigma2, FBC or Unicable; the hardware checklist is in IMPLEMENTATION_STATUS.md.
Development setup: `make setup`; run all commands in the repository root.

| Level | Command | Needs | CI |
|---|---|---|---|
| Quality | `make lint` | ruff, mypy | ci |
| Unit | `make unit` | pytest | ci |
| Integration (HTTP, security, transactions, OpenWebif contract) | `make integration-test` | pytest | ci |
| All, standard library only | `make test` | Python 3.9+ | ci (3.9) |
| Live contract with astra.de (one request) | `make astra-live-test` | network | never |
| Browser end-to-end (WebKit, Chromium) | `make browser-test` | Playwright 1.60 | ci |
| IPK build and static validation | `make package-validate` | Python | ci |
| ARM32 install, SysVinit links, reinstall, upgrade, remove | `make package-test` | Docker with ARM emulation, 177 MB image once | openatv |
| Test suite on the image's ARM32 Python | `make arm-test` | same | openatv |
| Installed IPK: login, import, apply, restore | `make emulator-test` | same | openatv |
| Hardware probe (read-only) | `python3 SmartBouquetManager/tools/hil.py probe root@RECEIVER` | SSH key | not set up |

The package test also asserts that every Python module the application loads belongs to a package in `Depends` (`Emulator/rootfs_deps.py`). The image never booted, so the test first creates the volatile directories and finishes pending package configuration.

## Data classes
- **Synthetic:** all automated tests.
- **Real data:** one manual import check of the astra.de export and JSON and one real lamedb v4 (2026-12-04); files not in git.
- **Target userspace:** OpenATV 8.0.1 duo4k rootfs under emulation.
- **Hardware:** no test performed.

`arm-test` omits `test_packaging`, `test_hil` and `test_devtools`, which test host tooling.

Not covered: TLS in automation, live OpenAI, live GitHub release, a running OpenWebif, upgrade from an older version, boot autostart, load.
