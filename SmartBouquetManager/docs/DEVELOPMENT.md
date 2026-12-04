# Development in VS Code
macOS: clone repository, inspect git status/log, checkout main, create focused feature branch. Open repository in VS Code; use Python 3 and git. No external runtime dependencies in current prototype. Optional virtualenv for development only.
```sh
cd SmartBouquetManager
python3 -m unittest discover -s tests -v
make test
python3 -m compileall -q app.py astra.py
```
Linux packaging: make package; verify dist/SHA256SUMS and nested archives. CI runs on Ubuntu, not receiver. Check current GitHub Actions logs and artifacts; do not infer hardware compatibility.
## Test matrix
Existing: synthetic lamedb parser, export/dedup/invalid input, synthetic XLSX, unique/ambiguous/unmatched transponder matching. Add real-schema sanitized fixtures, malformed ZIP/XML, UTF-8/UTF-16, blank/unknown encryption, numeric formats, lamedb type and orbital units, v5, alias collisions, HTTP request validation, local fixture server, CSRF/auth, safe transactional apply/rollback, package contents/lifecycle. Hardware tests separately documented with firmware and model, no serials.
## Known audit priorities
Check existing service-type conversion and accepted DVB types against Enigma2 source; XLSX currently accepts empty encryption as FTA if access says free, needs explicit unknown/conflict policy. Header/number normalization and schema discovery incomplete. ZIP size bound does not fully replace XML hardening. Single-thread HTTP server lacks hardened timeouts, host validation and authentication; keep loopback only. No UI import or write transaction. Test before expanding.
## Git
Preserve SettingCheck; do not commit real backups, catalogues unless licensed, or keys. Use small commits, CI and ADRs. No tag or release without approval.
