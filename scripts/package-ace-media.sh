#!/bin/bash
# Build the optional player from the reviewed uConsole source revision.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
version=${1:?Supply the package version}
out=$(realpath -m "${2:?Supply the Debian package path}")
dpkg --validate-version "$version"
pin=1a94d7352d34fd4d79d328919f9f5ec9ff40fdde
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
install -d "$scratch/source" "$scratch/root/DEBIAN" "$scratch/root/opt/ace-os/media"
git -C "$scratch/source" init -q
git -C "$scratch/source" fetch -q --depth 1 https://github.com/AceMedia/aiov2_ctl.git "$pin"
test "$(git -C "$scratch/source" rev-parse FETCH_HEAD)" = "$pin"
app="$scratch/root/opt/ace-os/media"
git -C "$scratch/source" archive "$pin" LICENSE \
    ops_gui/{__init__,media,music,style,visualisers,cover_lookup}.py \
    ops_agent/persistence.py | tar -xf - -C "$app"
# The upstream agent initializer starts importing the full Ops application.
touch "$app/ops_agent/__init__.py"
install -Dm644 "$app/LICENSE" "$scratch/root/usr/share/doc/ace-os-media/copyright"
install -m755 "$repo/prototype/ace-media/ace-media.py" "$app/ace-media.py"
install -Dm644 "$repo/prototype/ace-media/ace-media.desktop" "$scratch/root/usr/share/applications/ace-media.desktop"
install -d "$scratch/root/usr/bin"
ln -s ../../opt/ace-os/media/ace-media.py "$scratch/root/usr/bin/ace-media"
printf '%s\n' "$pin" >"$app/REVISION"
cat >"$scratch/root/DEBIAN/control" <<EOF
Package: ace-os-media
Version: $version
Architecture: all
Maintainer: AceMedia
Depends: python3, python3-pyqt6, python3-pyqt6.qtmultimedia, gstreamer1.0-plugins-base, gstreamer1.0-plugins-good
Recommends: python3-mutagen, python3-numpy
Description: Ace OS local music and video player
 Play local files with the uConsole media library and visualisers.
EOF
dpkg-deb --build --root-owner-group "$scratch/root" "$out"
