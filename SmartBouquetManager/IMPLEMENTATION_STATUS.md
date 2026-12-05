# Implementation status
Version 0.2.6 (prerelease), merged into `main` on 2026-12-05. Nothing was installed on a receiver by the development process; hardware observations come from the owner and are not an acceptance test.

| Area | State | Evidence |
|---|---|---|
| lamedb v4/v5 | implemented | synthetic fixtures; one real v4 file parsed locally (429 services on 19.2E, 59 transponders, none malformed); real v5 untested |
| ASTRA XLSX and JSON import | implemented | synthetic tests; real export and JSON of 2026-12-04 imported locally: 844 channels (712 TV, 132 radio), 700 rows rejected (699 other satellites, 1 HbbTV), repeated listings combined. matched against one real lamedb: 187 of 844 catalogue entries (187 of 429 receiver services), none ambiguous; the rest mostly differ in name or are absent from the receiver list |
| Opt-in ASTRA download, schedule, archive | implemented | synthetic tests; live contract test and one real download on macOS (2026-12-04): 844 channels, second run unchanged; TLS to astra.de from the receiver untested; scheduler loop not observed over days |
| OpenAI key and model selection in the UI | implemented, **never called live** | synthetic tests |
| UHD | catalogue shows 8 UHD channels on 19.2E | none found in the one real lamedb: no service on 10994 H |
| Bouquet templates, AI box in bouquet tab | implemented | synthetic tests; templates tried on one real lamedb; AI never called live |
| Full backup/restore incl. lamedb | implemented | temporary directories incl. injected failure; not on Enigma2 |
| Takeover of scan results into lamedb | implemented, add-only | fakes; on the Duo 4K with 0.2.4: 14 services added, none lost, correct after GUI restart. Tuning an added service and restore not observed |
| Automatic takeover, compressed backups (0.2.6) | implemented | synthetic tests only |
| Background scan: engine, API, UI | implemented, **experimental** | simulated tuners; on the Duo 4K single transponders read and results shown |
| Background scan: Enigma2 plugin | implemented, **experimental** | runs on the Duo 4K (standby, linked Unicable tuners). Waking during a scan, recording, streaming, timers open |
| NIT, PAT, PMT, EIT | not implemented | ADR 0011 |
| Reading existing receiver bouquets | implemented | synthetic files only |
| v0.2.0 on the real Duo 4K | owner observation 2026-12-05 | screenshots: installed, web UI over LAN, Python 3.14.9 armv7l, lamedb read, recording status false, 84 transponders queued; scan plugin not active; nothing else verified |
| Scan on the real Duo 4K | owner observation 2026-12-05 | one transponder in standby: 4 services, 1 rename detected. Waking during a scan, recording, streaming, timer, Unicable conflict tests open |
| Detail page import | implemented, fragile | synthetic HTML only; real markup unverified |
| Matching, aliases, manual mapping | implemented | synthetic; aliases have no UI (edit `aliases.json`) |
| Filters and rules | implemented | synthetic; countries from the JSON list; markets from detail pages or overrides |
| Web UI | implemented | automated run in WebKit and Chromium; not tried on a real iPhone/iPad/Safari |
| Plan/apply/backup/rollback/recovery | implemented | temporary directories incl. injected failures; not on Enigma2 |
| Recording guard and reload via OpenWebif | implemented, **unverified** | response format checked against OpenWebif source; local HTTP contract tests; no running OpenWebif |
| Auth, CSRF, Host/Origin, limits | implemented | HTTP tests; TLS health request checked once manually (not automated); no external security review |
| Bouquet planner without AI | implemented | synthetic acceptance tests (all federal states, AT, CH, eras); tried on one real lamedb; quality of the orders not reviewed by a user |
| Bouquet planner with OpenAI | implemented, **never called live** | faked transport |
| Historical/regional knowledge | implemented, **unverified, without sources** | ADR 0013 |
| Planner: logos, weighting sliders, learning from edits, cost in money, comparison with existing bouquet, several named profiles | not implemented | |
| Acceptance examples 4, 7, 9, 10, 11, 12 as separate tests; 50-wish evaluation set; live evaluation | not implemented or only partly covered | needs live calls and owner judgement |
| Update check | implemented (check only) | faked; prereleases are published |
| IPK build and static validation | implemented | `ar` format, explicit dependencies; unit tests including defective packages |
| Install, dependencies, service, SysVinit links, reinstall, upgrade, remove | implemented | OpenATV 8.0.1 duo4k rootfs (build 20261204), ARM32 under QEMU, offline; autostart checked by running the rc links, no real boot |
| Quality gates | implemented | ruff, mypy, pytest, Playwright |
| Local VS Code environment | implemented | `make check`, `package-test`, `arm-test` (48 tests), `emulator-test` run on macOS (2026-12-04); `make check` also in the devcontainer; all launch configurations hit a breakpoint through debugpy's adapter (scripted, 2026-12-04); not clicked through in the editor UI |
| Hardware-in-the-loop | prepared | `tools/hil.py` tested with fake SSH only; no runner, receiver never contacted |
| Release workflow | prepared, never run | prereleases were published by hand from CI artifacts |
| Signed releases | not implemented | needs a signing key chosen by the owner |
| Hardware acceptance | not done | single observations only |

## Needed from the owner
1. One saved channel detail page (outside git).
2. Results of: tuning a taken-over service, restoring a snapshot, automatic takeover, upgrade to 0.2.6.
3. A license choice (the packages say CLOSED).

## Hardware acceptance of the scan (all open, each needs approval)
Receiver backup first. Check for each: live TV during scan; recording during scan; concurrent streaming; no free tuner; upcoming timer; zapping during scan; Unicable user-band conflicts; abort and release of the tuner.

## 0.2.4 (prerelease)
Add-only takeover of selected scan results into lamedb through the scan plugin (ADR 0015). Tested with fake Enigma2 modules only.

## 0.2.5 (prerelease)
Overview warns when the running service is older than the installed package; stop ends leftover servers. Takeover observed on hardware (ADR 0015).

## 0.2.6 (prerelease)
Opt-in automatic takeover, compressed backups, launcher no longer imports from the current directory. Not tested on hardware.
