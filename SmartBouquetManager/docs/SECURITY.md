# Security and privacy
The scan plugin runs inside Enigma2 as root. It opens no port, reads `<data>/scan/control.json` (mode 600) and treats received service names as untrusted text (bounded, escaped in the UI).
## Controls
- Default bind 127.0.0.1. Other addresses require a password, `--host-name`, and TLS or the explicit `--allow-plaintext-lan`.
- PBKDF2-SHA256 (200,000 iterations); in-memory sessions, 30 min idle; HttpOnly, SameSite=Strict, Secure with TLS; 5 login attempts per minute.
- CSRF token, Origin and Host checks, strict CSP, no HTML injection (UI uses `textContent`).
- Bounded uploads, ZIP entry/size limits, DTD and non-UTF-8 XML rejected, 20 s socket timeout, 8 concurrent requests.
- Fixed file names, symlinks refused, atomic writes, no shell commands from the web UI.
- Data directory 0700, state files 0600.
- Errors are logged with request id only.

## Build and supply chain
- OpenATV image pinned by SHA256 recorded at first download (no publisher signature); run offline. Container base pinned by digest, Python dev tools by version. GitHub actions are pinned by major tag only.
- Packages are unsigned.
- Never attach a self-hosted runner to this public repository without restricting it to manual runs; `hil.yml` is manual, owner-only and read-only. No runner is configured.
- Rootfs containers receive only the application sources and the built package, never the repository root with private files.

## Privacy
No telemetry. Network use: ASTRA list (only after opt-in, to astra.de), model list (on click, to OpenAI), update check (on click, to GitHub), assistant (on consent, to OpenAI: instruction text and genre/language/provider/country vocabulary; `store: false`), OpenWebif on loopback. The OpenAI key comes from `OPENAI_API_KEY` or `openai.key` (mode 600) can be set but never read through the web UI; setting it needs a loopback client or TLS. OpenAI's own retention rules still apply.

## Known risks
- The service runs as root on OpenATV (it must write `/etc/enigma2`); no privilege separation.
- Without a password any local process or SSH-tunnel user has full access.
- Plain HTTP on the LAN exposes the password; prefer TLS or SSH tunnel.
- Login throttling is global, so another client can block logins for a minute.
- SHA256SUMS from the same release does not authenticate the publisher; releases are unsigned.
- No independent security review.

Never commit receiver backups, OSCam configuration, card identifiers, keys, addresses or source data. If a secret is committed: revoke, rotate, then clean history with owner approval.

AI planner: with consent the wish, profile and channel names/attributes of up to 450 programmes are sent to OpenAI (`store: false`). Imported names are untrusted; the model output is only used as ids from the sent list plus bounded text shown escaped.

Since ADR 0014 a set password opens the service to the home network (plain HTTP unless TLS is configured); minimum length 6.
