#!/bin/bash
# Build KVM Ferry.app and a disk image to install it from. Run on a Mac:
#
#     ./packaging/build-macos.sh
#
# The result works on Macs with the same kind of processor as this one.
set -euo pipefail

if [[ "$(uname -s)" != Darwin ]]; then
    echo "This script must run on macOS." >&2
    exit 1
fi
cd "$(dirname "$0")/.."

name="KVM Ferry"
app="dist/${name}.app"
version=$(uv run --group build python -c 'import kvmferry; print(kvmferry.__version__)')
image="dist/kvmferry-${version}-macos-$(uname -m).dmg"

echo "==> Building ${app} (takes a few minutes)"
uv run --group build pyinstaller --noconfirm --log-level WARN packaging/kvmferry.spec

echo "==> Checking that it starts"
"${app}/Contents/MacOS/kvmferry" --version

echo "==> Creating ${image}"
staging=$(mktemp -d)
trap 'rm -rf "${staging}"' EXIT
ditto "${app}" "${staging}/${name}.app"
ln -s /Applications "${staging}/Applications"
hdiutil create -quiet -volname "${name} ${version}" -srcfolder "${staging}" -format UDZO -ov "${image}"

echo "Done: ${image}"
