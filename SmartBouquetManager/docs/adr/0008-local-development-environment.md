# ADR 0008: Local VS Code development and OpenATV test environment
Status: accepted, 2026-12-04. Complements ADR 0007.

## Decision
- The repository root `Makefile` is the single entry point for developers, VS Code tasks and GitHub Actions.
- Daily work runs natively on macOS in `SmartBouquetManager/.venv`; `.devcontainer/` offers the same Python-level tools on Linux (digest-pinned Python image).
- `Emulator/` holds the platform environment: the official OpenATV 8.0.1 duo4k rootfs as ARM32 container, its own opkg and libraries, no package feed.
- Originals are read from `local-data/` (or a `lamedb` in the repository root) and copied to `.devrun/` before use. `tools/check_private.py` fails if such files are tracked.

## Evaluated and not used
- `openatv/enigma2-buildenv`: an Ubuntu container for compiling the Enigma2 C++ sources. This application is plain Python and does not compile or import Enigma2; the image is also no BitBake environment.
- Enigma2 test mocks from `openatv/enigma2`: the application never imports `enigma`; the code is GPL-2 and this repository has no license.
- OpenWrt images and feeds: not the target distribution.

## Consequences and limits of the emulation
- Container, not a booted receiver: no Duo 4K kernel, drivers, tuners, CI slots, front panel or running Enigma2 and OpenWebif. Autostart at boot, channel list reload and the recording guard stay unverified.
- QEMU user emulation says nothing about performance or memory pressure on the device.
- The emulator web server listens on `0.0.0.0` inside the container; the port is published on the host's `127.0.0.1` only. A random password is stored in `.devrun/emulator.password`.
- The devcontainer has no Docker socket: Docker based targets run on the host.
