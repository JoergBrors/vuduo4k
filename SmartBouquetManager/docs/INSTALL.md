# Installation
**No release exists yet.** Install only after approval, with a current receiver backup, and not during a recording.

## From a CI artifact
```sh
sha256sum -c SHA256SUMS                      # macOS: shasum -a 256 -c SHA256SUMS
scp smartbouquetmanager.ipk root@RECEIVER:/tmp/
ssh root@RECEIVER 'opkg install /tmp/smartbouquetmanager.ipk'
```
## After a release (planned)
```sh
sh tools/install.sh v0.2.0    # downloads that tag, verifies SHA256, then opkg install
```
The `releases/latest` URL also works once released, but pin a reviewed tag.

## Check and access
```sh
smartbouquetmanager check          # missing Python modules
/etc/init.d/smartbouquetmanager status
ssh -L 8090:127.0.0.1:8090 root@RECEIVER   # then http://127.0.0.1:8090
```
The package depends on `python3`. OpenATV splits the standard library into several packages; if `check` reports missing modules the service is not started. The exact package names are **unverified**.

## LAN access
```sh
smartbouquetmanager set-password
# edit /etc/default/smartbouquetmanager (port, --bind, --host-name, --certfile, --keyfile)
/etc/init.d/smartbouquetmanager restart
```
Restart after changing the password.

## Update and removal
Install the new IPK over the old one. `opkg remove smartbouquetmanager` keeps `/etc/smartbouquetmanager` (state and backups) and already applied bouquets. A modified `/etc/default` file is preserved.
