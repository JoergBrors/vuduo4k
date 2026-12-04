# ADR 0009: Direct IPK packaging instead of BitBake
Status: accepted, 2026-12-04. Supersedes decision 4 of ADR 0007.

## Context
The application is pure Python and shell. BitBake had to build a toolchain (about 4800 tasks, 31.6 GB in its work volume) to package files that need no compilation. The one full build that completed produced an unusable package without reporting an error: `postinst` called `install`, which the OpenATV image lacks, and the service scripts were missing because the build did not use SysVinit. Only the installation test in the OpenATV rootfs showed the first problem.

## Decision
- `SmartBouquetManager/packaging/build.py` is the only package builder.
- Package correctness is established by `validate_ipk.py` and by installing, reinstalling, upgrading and removing the IPK with the original OpenATV `opkg` in the ARM32 rootfs, including SysVinit links.
- The OE layer `meta-smartbouquet`, the BitBake container, its scripts, pins, make targets, editor tasks and CI job are removed. They remain in the git history (up to commit `cbcb206`).

## Consequences
- Much smaller and faster development and CI.
- The package cannot be built as part of an OpenATV image or feed. Inclusion there would need a new recipe.
- `Depends` is maintained only in `packaging/control/control`; the rootfs test checks it against the loaded Python modules.
- The upgrade test installs the same sources with a higher version number; a migration from an older release is not tested, as none exists.
