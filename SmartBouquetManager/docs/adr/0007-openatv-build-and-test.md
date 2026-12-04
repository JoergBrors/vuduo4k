# ADR 0007 – OpenATV-conformant build, packaging and test architecture
Status: accepted, **partly superseded by [ADR 0009](0009-remove-bitbake.md)** (decision 4 and all BitBake statements). Date: 2026-12-04. Replaces the OpenWrt package test.

## Context
The OpenWrt 23.05.5 container failed repeatedly on its public package feed, and it was not the target. Worse, it hid two facts about OpenATV 8.0.1: `Depends: python3` is satisfiable on OpenWrt but by nothing on OpenATV (the package could not be installed there), and official packages use an `ar` container, not the gzip tar we built.

## Decision
1. **Fast CI** (`ci.yml`): Ruff, mypy, pytest, integration, browser, IPK build and static validation. No emulation, no package feeds. The IPK artifact does not depend on other jobs.
2. **IPK** built by `packaging/build.py`: `ar(debian-binary, control.tar.gz, data.tar.gz)`, reproducible, explicit `python3-*` dependencies, checked by `packaging/validate_ipk.py`.
3. **Platform test** (`openatv.yml`): the official 8.0.1 duo4k rootfs as ARM32 container (QEMU), pinned by SHA256 in `Emulator/openatv.lock.json`, cached, run with `--network none`, using the image's own opkg.
4. **OE layer** `meta-smartbouquet`, built against the openembedded-core and bitbake commits that oe-alliance/build-enviroment 6.0 pins (`packaging/openatv/oe.lock`), in our own digest-pinned container. CI runs parse and `do_install`; the full IPK build is on demand.
5. **Hardware-in-the-loop**: `tools/hil.py`, read-only by default; installation needs a flag and typed confirmation, never from CI.
6. **Release**: manual, draft only, requires software and platform jobs plus a hardware-acceptance confirmation.

## Reference repositories: what was taken and what was not
Examined for the points relevant here, not audited in full.

| Source | Finding | Use |
|---|---|---|
| openatv/enigma2 (GPL-2.0) | `tests/` fakes the `enigma` runtime (timers, main loop); CI runs pytest on skin/XML checks; ships ruff | pytest and ruff adopted. Mocks **not copied**: this application never imports enigma, and our repository has no licence compatible with copying GPL code. The idea (fake runtime with injectable faults) is applied to the receiver adapter. |
| openatv/enigma2-buildenv (GPL-3.0) | Ubuntu 24.04 compiler container for enigma2 C++ | not reusable: no BitBake host tools, nothing to compile here |
| oe-alliance/build-enviroment 6.0 | Makefile plus submodules | submodule commits reused as pins; full image build not run |
| oe-alliance/oe-alliance-core 6.0 | layer series `wrynose blacksail`, recipe style, ipk | same series and conventions |
| oe-alliance/OpenWebif (GPL-3.0) | `isRecording` "true"/"false"; `servicelistreload?mode=2`; CI byte-compiles per Python version | contract tests with own synthetic responses; no code copied |
| oe-alliance/3rdparty-plugins-python3 | prebuilt IPK files, no build process | nothing to adopt |
| OpenATV feed package (one sample) | `ar` container, control fields | format followed (we use data.tar.gz; the sample used zst) |

Upstream OE tooling (`opkg-build` via BitBake `package_write_ipk`) is used by the layer. The everyday builder stays in Python so a Mac can build without Linux.

## Consequences and limits
- The server keeps only about nine daily images. With a cold cache an old pin cannot be fetched: run `Emulator/openatv_env.py update-lock`, review, commit. GitHub drops caches unused for seven days, so this will happen.
- The image hash was recorded at first download; the publisher offers no checksum or signature.
- The rootfs is never committed or redistributed.
- The container is userspace only: no Enigma2 process, kernel 4.1, drivers, tuner, boot sequence or real flash. Passing it is **not** proof of hardware compatibility.
- OE-Alliance 6.0 matches the image's `oe=` field; openembedded-core pins Python 3.14.7 while the image has 3.14.9.
