#!/bin/bash
# Give optional Ace launchers and built-in apps package ownership.
set -euo pipefail
module=$1
source_dir=$2
destination=$3
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
install -d "$scratch/DEBIAN" "$scratch/usr/share/applications"
case "$module" in
    iga)
        package=ace-iga
        version=0.4
        depends=python3-pyqt6.qtwebengine
        description="IGA web browser for Ace"
        install -d "$scratch/opt/ace-os/iga"
        install -m644 "$source_dir/"{browser.py,LICENSE,REVISION,logo.png} "$scratch/opt/ace-os/iga/"
        install -d "$scratch/opt/ace-os/iga/iga_browser"
        install -m644 "$source_dir/iga_browser/"{__init__.py,__main__.py,browser.py,desktop.py,pixelicon.py}             "$scratch/opt/ace-os/iga/iga_browser/"
        install -m644 "$source_dir/iga.desktop" "$scratch/usr/share/applications/ninja.acemedia.iga.desktop"
        ;;
    ge-proton)
        package=ace-ge-proton
        depends="steam-installer, xterm"
        description="GE-Proton setup for Ace"
        exec_line='xterm -hold -e /usr/bin/python3 /opt/ace-os/ace-gaming.py ge-proton'
        ;;
    nexus)
        package=ace-nexus
        depends="libnss3, xterm"
        description="Nexus Launcher for Ace"
        exec_line='xterm -hold -e /usr/bin/python3 /opt/ace-os/ace-gaming.py nexus'
        ;;
    *) exit 2 ;;
esac
if [[ -n ${exec_line:-} ]]; then
    printf '[Desktop Entry]\nType=Application\nName=%s\nExec=%s\nCategories=Game;\nTerminal=false\n' \
        "${description% for Ace}" "$exec_line" >"$scratch/usr/share/applications/$package.desktop"
fi
cat >"$scratch/DEBIAN/control" <<EOF
Package: $package
Version: ${version:-0.1}
Architecture: all
Maintainer: AceMedia
Depends: $depends
Description: $description
EOF
dpkg-deb --build --root-owner-group "$scratch" "$destination"
