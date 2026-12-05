# VU+ Duo 4K utilities
Independent tools for the original VU+ Duo 4K (duo4k, not duo4kse) and OpenATV.
- [Smart Bouquet Manager](SmartBouquetManager/README.md): web UI for ASTRA import, matching, bouquet editing and reversible apply.
- [Emulator](Emulator/openatv_env.py): OpenATV ARM32 test environment.
- Packages are built directly (no BitBake): `make package-validate`.
- [SettingCheck](SettingCheck/): existing PowerShell setup reporting.
- [Agent instructions](AGENTS.md)
- [Development handover](SmartBouquetManager/docs/HANDOVER.md)
- [CI builds](https://github.com/JoergBrors/vuduo4k/actions)
Smart Bouquet Manager is a prerelease (0.2.6). Most of it is tested with synthetic data; a few functions were observed on one receiver ([status](SmartBouquetManager/IMPLEMENTATION_STATUS.md)). It is not hardware-qualified. No private receiver configurations belong in this repository.

## Development
`make setup`, `make run`, `make check`; see [development](SmartBouquetManager/docs/DEVELOPMENT.md).
