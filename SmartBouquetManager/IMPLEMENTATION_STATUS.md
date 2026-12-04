# Implementation status
Version 0.2.0, branch work. No release; nothing installed on the receiver.

| Area | State | Evidence |
|---|---|---|
| lamedb v4/v5 | implemented | synthetic fixtures; one real v4 file parsed locally (429 services on 19.2E, 59 transponders, none malformed); real v5 untested |
| ASTRA XLSX and JSON import | implemented | synthetic tests; real export and JSON of 2026-12-04 imported locally: 844 channels (712 TV, 132 radio), 700 rows rejected (699 other satellites, 1 HbbTV), repeated listings combined. matched against one real lamedb: 187 of 844 catalogue entries (187 of 429 receiver services), none ambiguous; the rest mostly differ in name or are absent from the receiver list |
| Detail page import | implemented, fragile | synthetic HTML only; real markup unverified |
| Matching, aliases, manual mapping | implemented | synthetic; aliases have no UI (edit `aliases.json`) |
| Filters and rules | implemented | synthetic; countries from the JSON list; markets from detail pages or overrides |
| Web UI | implemented | automated run in WebKit and Chromium; not tried on a real iPhone/iPad/Safari |
| Plan/apply/backup/rollback/recovery | implemented | temporary directories incl. injected failures; not on Enigma2 |
| Recording guard and reload via OpenWebif | implemented, **unverified** | response format checked against OpenWebif source; local HTTP contract tests; no running OpenWebif |
| Auth, CSRF, Host/Origin, limits | implemented | HTTP tests; TLS health request checked once manually (not automated); no external security review |
| OpenAI assistant | implemented, **never called live** | faked transport; request shape from official docs |
| Update check | implemented (check only) | faked; no release exists |
| IPK build and static validation | implemented | `ar` format, explicit dependencies; unit tests including defective packages |
| Install, dependencies, service, reinstall, remove | implemented | OpenATV 8.0.1 duo4k rootfs (build 20261204), ARM32 under QEMU, offline; boot autostart only as rc links |
| OE layer `meta-smartbouquet` | implemented | parse and do_install with OE-Alliance 6.0 core/bitbake pins |
| Quality gates | implemented | ruff, mypy, pytest, Playwright |
| Local VS Code environment | implemented | `make check`, `package-test`, `arm-test` (48 tests), `emulator-test` run on macOS (2026-12-04); `make check` also in the devcontainer; launch configurations and Test Explorer not exercised interactively |
| Hardware-in-the-loop | prepared | `tools/hil.py` tested with fake SSH only; no runner, receiver never contacted |
| Release workflow | prepared | never run |
| Signed releases | not implemented | needs a signing key chosen by the owner |
| Hardware acceptance | not done | |

## Needed from the owner
1. One saved channel detail page (outside git).
2. `bouquets.tv`, `bouquets.radio` (and `lamedb5` if present), outside git. `lamedb` received.
3. From the receiver: `python3 --version`, `opkg print-architecture`, `opkg list-installed | grep python3`.
4. Approval before any installation or release.
