# Installation
Install only with a current receiver backup and not during a recording. **Not yet tested on a receiver** (prerelease).

## From the release, on the receiver
```sh
cd /tmp
B=https://github.com/JoergBrors/vuduo4k/releases/download/v0.2.3
wget $B/smartbouquetmanager.ipk $B/SHA256SUMS
grep ' smartbouquetmanager.ipk$' SHA256SUMS | sha256sum -c -
opkg update && opkg install /tmp/smartbouquetmanager.ipk
```

## From a CI artifact
```sh
sha256sum -c SHA256SUMS                      # macOS: shasum -a 256 -c SHA256SUMS
scp smartbouquetmanager.ipk root@RECEIVER:/tmp/
ssh root@RECEIVER 'opkg install /tmp/smartbouquetmanager.ipk'
```
## Optional scan plugin (experimental, never run on a receiver before your test)
```sh
cd /tmp
B=https://github.com/JoergBrors/vuduo4k/releases/download/v0.2.3
wget $B/smartbouquetmanager-scan.ipk $B/SHA256SUMS-scan
sha256sum -c SHA256SUMS-scan && opkg update && opkg install /tmp/smartbouquetmanager-scan.ipk
```
Then restart the GUI yourself, while nothing records. If the GUI misbehaves: `opkg remove smartbouquetmanager-scan` and restart the GUI.

## With the install script
```sh
sh tools/install.sh v0.2.3    # downloads that tag, verifies SHA256, then opkg install
```
The `releases/latest` URL also works once released, but pin a reviewed tag.

## Check and access
```sh
smartbouquetmanager check          # missing Python modules
/etc/init.d/smartbouquetmanager status
ssh -L 8090:127.0.0.1:8090 root@RECEIVER   # then http://127.0.0.1:8090
```
OpenATV splits the standard library into many `python3-*` packages; the package lists those it needs, verified against the 8.0.1 duo4k rootfs (build 20261204). If one is not installed on the receiver, opkg fetches it from the feed. If `check` reports missing modules the service is not started.

## LAN access
```sh
smartbouquetmanager set-password   # at least 6 characters; restarts the service and prints the addresses
```
Without `--bind` the service then listens in the home network and accepts the receiver's IP address and device name. Without TLS the password travels unencrypted: use this only in a network you trust, never forward the port to the internet. Options (`--bind 127.0.0.1`, `--certfile`, `--keyfile`, `--host-name`) go into `/etc/default/smartbouquetmanager`. The OpenAI key can still only be entered over TLS or through the SSH tunnel.

## Update and removal
Install the new IPK over the old one. `opkg remove smartbouquetmanager` keeps `/etc/smartbouquetmanager` (state and backups) and already applied bouquets. A modified `/etc/default` file is preserved.
