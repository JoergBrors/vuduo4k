#!/bin/sh
# Build the meta-smartbouquet recipe in a container from the working tree.
#   tools/bitbake.sh parse     parse layer and recipe, evaluate variables (minutes)
#   tools/bitbake.sh install   additionally run do_install
#   tools/bitbake.sh package   full IPK build (first run compiles a toolchain: long)
set -eu
mode=${1:-parse}
case "$mode" in parse|install|package) ;; *) echo "parse|install|package" >&2; exit 2 ;; esac
sbm=$(cd "$(dirname "$0")/.." && pwd)
out="$sbm/build-bitbake"
mkdir -p "$out"
chmod 777 "$out"
. "$sbm/packaging/openatv/oe.lock"
docker build -q -t sbm-bitbake -f "$sbm/docker/bitbake.Dockerfile" "$sbm/docker" >/dev/null
# A named volume keeps sources, sstate and tmp on a case-sensitive filesystem.
docker run --rm -v sbm-bitbake-work:/work -v "$sbm:/sbm:ro" -v "$out:/out" \
    -e MODE="$mode" -e OE_CORE_REV="$OE_CORE_REV" -e BITBAKE_REV="$BITBAKE_REV" \
    sbm-bitbake bash /sbm/tools/bitbake-in-container.sh
