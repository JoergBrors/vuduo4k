#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/control" "$work/data/opt/smartbouquetmanager" dist
install -m 644 app.py "$work/data/opt/smartbouquetmanager/app.py"
cat > "$work/control/control" <<'EOF'
Package: smartbouquetmanager
Version: 0.1.0
Architecture: all
Maintainer: Smart Bouquet Manager project
Depends: python3
Description: Read-only Enigma2 bouquet preview and export
EOF
printf '2.0\n' > "$work/debian-binary"
tar -C "$work/control" -czf "$work/control.tar.gz" .
tar -C "$work/data" -czf "$work/data.tar.gz" .
# Traditional opkg IPK outer tar format.
tar -C "$work" -czf dist/smartbouquetmanager.ipk ./debian-binary ./control.tar.gz ./data.tar.gz
(cd dist && sha256sum smartbouquetmanager.ipk > SHA256SUMS)
