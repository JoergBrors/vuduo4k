#!/bin/bash
set -eo pipefail
checkout() {  # url revision directory
    [ -d "$3/.git" ] || git init -q "$3"
    git -C "$3" cat-file -e "$2^{commit}" 2>/dev/null || git -C "$3" fetch -q --depth 1 "$1" "$2"
    git -C "$3" checkout -q "$2"
}
cd /work
# Copy only what the recipe installs (never the repository root with private files).
rm -rf /work/src
mkdir -p /work/src/SmartBouquetManager
cp -R /sbm/sbm /sbm/packaging /sbm/meta-smartbouquet /sbm/app.py /sbm/astra.py /work/src/SmartBouquetManager/
find /work/src -name __pycache__ -type d -exec rm -rf {} +
checkout https://github.com/openembedded/openembedded-core "$OE_CORE_REV" openembedded-core
checkout https://github.com/openembedded/bitbake "$BITBAKE_REV" bitbake
# Configuration is regenerated; sources, sstate and tmp stay cached.
rm -rf /work/build/conf
export BITBAKEDIR=/work/bitbake
set +u
. openembedded-core/oe-init-build-env /work/build >/dev/null
# About 2 GiB per compiler job: more gets cc1plus killed (observed on 8 GiB).
jobs=$(awk '/MemTotal/{n=int($2/1024/1024/2); print (n<1?1:n)}' /proc/meminfo)
[ "$jobs" -gt "$(nproc)" ] && jobs=$(nproc)
cat > conf/auto.conf <<CONF
BB_NUMBER_THREADS = "$jobs"
PARALLEL_MAKE = "-j $jobs"
MACHINE = "qemuarm"
PACKAGE_CLASSES = "package_ipk"
# Build the mounted working tree instead of fetching the pinned SRCREV.
INHERIT += "externalsrc rm_work"
EXTERNALSRC:pn-smartbouquetmanager = "/work/src"
CONF
grep -q meta-smartbouquet conf/bblayers.conf || bitbake-layers add-layer /work/src/SmartBouquetManager/meta-smartbouquet
bitbake -p
bitbake -e smartbouquetmanager > /tmp/env
for name in PN PV PACKAGE_ARCH RDEPENDS:smartbouquetmanager INITSCRIPT_NAME LICENSE; do
    grep -m1 "^$name=" /tmp/env
done | tee /out/variables.txt
grep -q '^PACKAGE_ARCH="all"' /tmp/env
[ "$MODE" = parse ] && { echo BITBAKE-PARSE-OK; exit 0; }
if [ "$MODE" = install ]; then
    bitbake -c install smartbouquetmanager
else
    bitbake smartbouquetmanager
    find tmp/deploy/ipk -name 'smartbouquetmanager_*.ipk' -exec cp {} /out/ \;
fi
echo "BITBAKE-${MODE^^}-OK"
