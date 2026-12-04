# Development
macOS with Python 3.9+ (target: 3.14). No runtime dependencies. Branch from `main`.
```sh
cd SmartBouquetManager
make venv            # ruff, mypy, pytest in .venv
make check           # lint, tests, IPK build and validation
make rootfs-test     # Docker: install in the OpenATV 8.0.1 rootfs
make bitbake-parse   # Docker: parse meta-smartbouquet
python3 -m sbm --directory /path/to/copy --data /tmp/sbm-data --no-openwebif
```
Layout: `sbm/` application, `packaging/` builder and metadata, `meta-smartbouquet/` OE layer, `docker/`, `tools/`, `tests/`. Version lives in `sbm/__init__.py`, `PV` in the recipe; a test keeps version and dependencies equal.

New imports may need another `python3-*` dependency: `make rootfs-test` fails if so; update `packaging/control/control` and the recipe.

The recipe's `SRCREV` pins a pushed commit; update it for every release. Local BitBake builds use the working tree instead.

Cache: `~/.cache/smartbouquetmanager`, Docker volume `sbm-bitbake-work` (remove with `docker volume rm`). See [TESTING.md](TESTING.md) and [ADR 0007](adr/0007-openatv-build-and-test.md).

Preserve SettingCheck. Never commit receiver data, source data or keys. No tag or release without approval.
