# Development
macOS with Python 3.9+; no runtime dependencies. Branch from `main`, small commits.
```sh
cd SmartBouquetManager
make test
make package
python3 -m sbm --directory /path/to/copy --data /tmp/sbm-data --no-openwebif
```
Layout: `sbm/` application, `sbm/static/` UI, `packaging/`, `tools/`, `tests/`. `app.py` and `astra.py` are compatibility entry points. Version lives in `sbm/__init__.py`. See [TESTING.md](TESTING.md).

Preserve SettingCheck. Do not commit receiver data, source data or keys. No tag or release without approval.
