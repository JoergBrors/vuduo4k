# Development
macOS with VS Code, Python 3.9+ (target: 3.14), Docker for platform tests. No runtime dependencies. All `make` commands run in the repository root.
```sh
make setup      # .venv with pytest, ruff, mypy, Playwright and its browsers
make run        # web UI on http://127.0.0.1:8090, working on a copy under .devrun/
make stop
make check      # privacy, lint, tests, IPK build and validation, browser test
make check-all  # additionally package-test, arm-test, emulator-test (Docker)
```
`make help` lists all targets. Test levels: [TESTING.md](TESTING.md).

## VS Code
Open the repository root and install the recommended extensions.
- **Debugging:** launch configurations start the server with local or synthetic data (breakpoints work), the current test file, or the browser test.
- **Test Explorer:** pytest, configured in `.vscode/settings.json`.
- **Tasks:** one per `make` target; the default build task is `package-validate`, the default test task `check`.
- **Dev container:** "Reopen in Container" for a Linux run of `make check`. Docker based targets must run on the Mac.

## Local original data
Put files into `local-data/` (see its README): `enigma2/` (lamedb, lamedb5, bouquets.tv, bouquets.radio, userbouquet.*), `tuxbox/satellites.xml`, `astra/` (XLSX or JSON). `make data-check` parses them and prints counts only. Without `local-data/enigma2` a `lamedb` in the root is used; without either, synthetic data. `satellites.xml` is checked but not used by the application.

Ports can be changed with `SBM_PORT` (default 8090) and `SBM_EMULATOR_PORT` (default 8091).

## Emulator
`make emulator-start` installs the built IPK in the OpenATV rootfs and serves it on http://127.0.0.1:8091; the password is in `.devrun/emulator.password`. `make emulator-stop` removes the container. The first run downloads the 177 MB image to `~/.cache/smartbouquetmanager`. Limits: [ADR 0008](adr/0008-local-development-environment.md).

## Source layout
`SmartBouquetManager/`: `sbm/` application, `packaging/`, `meta-smartbouquet/` OE layer, `docker/`, `tools/`, `tests/`. Root: `Emulator/`, `tools/`, `local-data/`. Version lives in `sbm/__init__.py` and `PV` in the recipe; a test keeps version and dependencies equal.

New imports may need another `python3-*` dependency: `make package-test` fails if so; update `packaging/control/control` and the recipe. The recipe's `SRCREV` pins a pushed commit; update it for every release. Local BitBake builds use the working tree instead.

Preserve SettingCheck. Never commit receiver data, source data or keys. No tag or release without approval.
