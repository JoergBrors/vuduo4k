# ADR 0014: home-network access once a password is set

Status: accepted on the owner's request, 2026-12-05. Changes ADR 0005.

- The init script passes `--auto-lan`: without `--bind`, a stored password switches from loopback to all interfaces, with plain HTTP unless a certificate is configured. `set-password` restarts the service.
- Host headers: configured names, the device's own names and literal IP addresses (DNS rebinding needs a domain name).
- Minimum password length 6 instead of 10. Login stays limited to 5 attempts per minute.

Risk accepted: without TLS, password and session can be read by others in the network; a short password is weaker. Not suited for exposure to the internet.
