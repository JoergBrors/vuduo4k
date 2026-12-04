# Implementation status
Version 0.2.0, branch work. No release; nothing installed on the receiver.

| Area | State | Evidence |
|---|---|---|
| lamedb v4/v5 | implemented | synthetic fixtures, format checked against openatv/enigma2 `lib/dvb/db.cpp`; no real file yet |
| ASTRA XLSX and JSON import | implemented | synthetic tests; real export and JSON of 2026-12-04 imported locally: 844 channels (712 TV, 132 radio), 700 rows rejected (699 other satellites, 1 HbbTV), repeated listings combined. Not matched against a real lamedb |
| Detail page import | implemented, fragile | synthetic HTML only; real markup unverified |
| Matching, aliases, manual mapping | implemented | synthetic; aliases have no UI (edit `aliases.json`) |
| Filters and rules | implemented | synthetic; countries from the JSON list; markets from detail pages or overrides |
| Web UI | implemented | automated run in WebKit and Chromium; not tried on a real iPhone/iPad/Safari |
| Plan/apply/backup/rollback/recovery | implemented | temporary directories incl. injected failures; not on Enigma2 |
| Recording guard and reload via OpenWebif | implemented, **unverified** | faked in tests |
| Auth, CSRF, Host/Origin, limits | implemented | HTTP tests; TLS health request checked once manually (not automated); no external security review |
| OpenAI assistant | implemented, **never called live** | faked transport; request shape from official docs |
| Update check | implemented (check only) | faked; no release exists |
| IPK, init script, install/reinstall/remove | implemented | real opkg in OpenWrt 23.05 x86-64 container; **not OpenATV, not ARM; boot autostart untested** |
| Signed releases | not implemented | needs a signing key chosen by the owner |
| Hardware acceptance | not done | |

## Needed from the owner
1. One saved channel detail page (outside git).
2. A copy of the receiver's `lamedb`, `lamedb5`, `bouquets.tv`, `bouquets.radio` (outside git).
3. From the receiver: `python3 --version`, `opkg print-architecture`, `opkg list-installed | grep python3`.
4. Approval before any installation or release.
