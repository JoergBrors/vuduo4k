#!/bin/sh
# Install, upgrade and remove the IPK with a real opkg in a disposable
# OpenWrt container. This is NOT an OpenATV or hardware test.
set -eu
cd "$(dirname "$0")/.."
docker run --rm --platform linux/amd64 -v "$PWD/dist:/pkg:ro" openwrt/rootfs:x86-64-23.05.5 /bin/sh -c '
set -eu
mkdir -p /var/lock /var/run
# The public package feed fails intermittently: retry downloads only.
retry() { for n in 1 2 3 4 5; do "$@" >/dev/null && return 0; sleep $((n * 10)); done; return 1; }
# python3 only needs these two feeds; others must not break the test.
sed -i -E "/(luci|routing|telephony)/d" /etc/opkg/distfeeds.conf
retry opkg update
retry opkg install python3
opkg install /pkg/smartbouquetmanager.ipk
smartbouquetmanager check
mkdir -p /etc/enigma2
printf "eDVB services /4/\ntransponders\nend\nservices\nend\n" >/etc/enigma2/lamedb
/etc/init.d/smartbouquetmanager restart
/etc/init.d/smartbouquetmanager status
wget -qO- http://127.0.0.1:8090/api/v1/health; echo
echo keep >/etc/smartbouquetmanager/user-data
echo "# edited" >>/etc/default/smartbouquetmanager
opkg install --force-reinstall /pkg/smartbouquetmanager.ipk
grep -q "# edited" /etc/default/smartbouquetmanager
/etc/init.d/smartbouquetmanager status
opkg remove smartbouquetmanager
test -f /etc/smartbouquetmanager/user-data
test ! -e /usr/bin/smartbouquetmanager
test ! -e /opt/smartbouquetmanager/sbm/service.py
if wget -qO- http://127.0.0.1:8090/api/v1/health 2>/dev/null; then exit 1; fi
echo PACKAGE-TEST-OK
'
