#!/bin/sh
# Executed inside the OpenATV 8.0.1 duo4k rootfs (offline). Userspace test only.
set -eu
step() { echo "== $*"; }
# The process exists before it listens (slow under emulation): wait, bounded.
ready() {
    i=0
    while [ $i -lt 60 ]; do
        health 2>/dev/null && return 0
        i=$((i + 1)); sleep 1
    done
    echo "service did not answer within 60 s" >&2
    cat /tmp/smartbouquetmanager.log >&2
    return 1
}
# Must fail when the service does not answer.
health() {
    answer=$(wget -qO- http://127.0.0.1:8090/api/v1/health) || return 1
    case "$answer" in *'"status": "ok"'*) echo "$answer" ;; *) return 1 ;; esac
}
mkdir -p /etc/enigma2
# The image never booted: create the volatile directories as the boot script
# does and finish pending first-boot package configuration before our test.
/etc/init.d/populate-volatile.sh start >/dev/null 2>&1 || true
opkg configure >/dev/null 2>&1 || true
/etc/init.d/populate-volatile.sh update >/dev/null 2>&1 || true
ip link set lo up 2>/dev/null || true

step "platform"
test "$(uname -m)" = armv7l
python3 --version
opkg print-architecture | grep -q cortexa15hf-neon-vfpv4

step "install with the image's opkg"
opkg install /pkg/smartbouquetmanager.ipk
opkg status smartbouquetmanager | grep -q "Status: install .* installed"
smartbouquetmanager check
python3 /rootfs_deps.py

step "service integration"
ls /etc/rc3.d/S*smartbouquetmanager
# SysVinit: stop links for halt and reboot, and a start through the boot link.
ls /etc/rc0.d/K*smartbouquetmanager /etc/rc6.d/K*smartbouquetmanager
test "$(stat -c %a /etc/smartbouquetmanager)" = 700
test "$(stat -c %a /etc/init.d/smartbouquetmanager)" = 755
printf 'eDVB services /4/\ntransponders\nend\nservices\nend\n' >/etc/enigma2/lamedb
/etc/init.d/smartbouquetmanager restart
/etc/init.d/smartbouquetmanager status
ready
wget -qO- http://127.0.0.1:8090/api/v1/diagnostics; echo

step "autostart through the rc links"
/etc/rc6.d/K*smartbouquetmanager stop
if health 2>/dev/null; then echo "stop link did not stop" >&2; exit 1; fi
/etc/rc3.d/S*smartbouquetmanager start
ready

step "reinstall keeps configuration"
echo keep >/etc/smartbouquetmanager/user-data
echo "# edited" >>/etc/default/smartbouquetmanager
opkg install --force-reinstall /pkg/smartbouquetmanager.ipk
grep -q "# edited" /etc/default/smartbouquetmanager
/etc/init.d/smartbouquetmanager status
ready

step "upgrade keeps configuration and restarts"
old_pid=$(cat /var/run/smartbouquetmanager.pid)
opkg install /upgrade/smartbouquetmanager.ipk
opkg status smartbouquetmanager | grep -q "^Version: .*+upgradetest"
grep -q "# edited" /etc/default/smartbouquetmanager
test -f /etc/smartbouquetmanager/user-data
ls /etc/rc3.d/S*smartbouquetmanager
/etc/init.d/smartbouquetmanager status
ready
test "$(cat /var/run/smartbouquetmanager.pid)" != "$old_pid"

step "remove"
opkg remove smartbouquetmanager
test -f /etc/smartbouquetmanager/user-data
test ! -e /usr/bin/smartbouquetmanager
test ! -e /opt/smartbouquetmanager/sbm/service.py
if ls /etc/rc3.d/S*smartbouquetmanager 2>/dev/null; then echo "rc link left" >&2; exit 1; fi
if health 2>/dev/null; then echo "service still running" >&2; exit 1; fi
step "scan plugin package (files and byte compile only: no enigma2 process here)"
opkg install /pkg/smartbouquetmanager-scan.ipk
python3 -c 'import glob; [compile(open(f).read(), f, "exec") for f in glob.glob("/usr/lib/enigma2/python/Plugins/Extensions/SmartBouquetScan/*.py")]'
test -e /usr/lib/enigma2/python/Plugins/SystemPlugins/AutoBouquetsMaker/scanner/dvbreader.so
opkg remove smartbouquetmanager-scan
test ! -e /usr/lib/enigma2/python/Plugins/Extensions/SmartBouquetScan
echo ROOTFS-TEST-OK
