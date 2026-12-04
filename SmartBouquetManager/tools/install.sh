#!/bin/sh
# Download a specific release, verify its SHA256 and install it with opkg.
# Usage: sh install.sh v0.2.0
# SHA256 detects corruption; it does not authenticate the publisher.
set -eu
tag=${1:?Release-Tag angeben, z. B. v0.2.0}
base="https://github.com/JoergBrors/vuduo4k/releases/download/$tag"
work=$(mktemp -d /tmp/sbm.XXXXXX)
trap 'rm -rf "$work"' EXIT
cd "$work"
wget -O smartbouquetmanager.ipk "$base/smartbouquetmanager.ipk"
wget -O SHA256SUMS "$base/SHA256SUMS"
sha256sum -c SHA256SUMS
opkg install "$work/smartbouquetmanager.ipk"
