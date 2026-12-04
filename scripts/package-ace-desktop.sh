#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
version=$1
out=$(realpath -m "$2")
dpkg --validate-version "$version"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
install -d "$scratch/DEBIAN" "$scratch/opt/ace-os/desktop"
install -m644 "$repo"/prototype/{shell,setup,ace-gaming}.py "$scratch/opt/ace-os/"
install -Dm755 "$repo/prototype/ace-terminal-gui" "$scratch/usr/bin/ace-terminal"
install -Dm755 "$repo/prototype/ace-info" "$scratch/usr/bin/ace-info"
install -Dm755 "$repo/prototype/python_packages.py" "$scratch/opt/ace-os/python_packages.py"
ln -sfn ../../opt/ace-os/python_packages.py "$scratch/usr/bin/ace-pip"
install -m755 "$repo/prototype/ace-info" "$scratch/opt/ace-os/ace-info"
printf '%s\n' "$version" >"$scratch/opt/ace-os/desktop/desktop-version"
install -m644 "$repo"/prototype/desktop/*.py "$scratch/opt/ace-os/desktop/"
bash "$repo/scripts/install-greeter-style.sh" "$scratch"
install -m644 "$repo"/prototype/desktop/browser-graphics.html "$scratch/opt/ace-os/desktop/"
install -Dm644 "$repo/prototype/store-appstream.conf" "$scratch/etc/apt/apt.conf.d/90ace-store-appstream"
install -d "$scratch/usr/share/themes/Ace/openbox-3"
install -m644 "$repo/prototype/brand/openbox-themerc" "$scratch/usr/share/themes/Ace/openbox-3/themerc"
install -m644 "$repo"/prototype/brand/openbox-buttons/*.xbm "$scratch/usr/share/themes/Ace/openbox-3/"
install -d "$scratch/usr/share/fonts/truetype/ace-os" "$scratch/usr/share/doc/ace-os-desktop"
install -m644 "$repo"/prototype/brand/{bricolage,press-start-2p}.ttf "$scratch/usr/share/fonts/truetype/ace-os/"
install -m644 "$repo"/prototype/brand/OFL-*.txt "$scratch/usr/share/doc/ace-os-desktop/"
cat >"$scratch/DEBIAN/control" <<EOF
Package: ace-os-desktop
Version: $version
Architecture: all
Maintainer: AceMedia
Depends: systemd-timesyncd | time-daemon, python3-tk, wmctrl, x11-utils, x11-xserver-utils
Recommends: python3-pil.imagetk, xcape
Suggests: python3-yaml, poppler-utils, ffmpeg, python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-vte-2.91
Description: Ace AIO OS desktop applications and settings
EOF
dpkg-deb --build --root-owner-group "$scratch" "$out"
