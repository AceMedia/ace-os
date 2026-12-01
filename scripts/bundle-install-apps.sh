#!/bin/bash
# Download signed packages and their dependencies against the exact desktop root.
set -euo pipefail
root=$(realpath -e "$1")
out=$(realpath -m "$2")
mkdir -p "$out"
for app in galculator mousepad ristretto firefox-esr iga nexus blender freecad kdenlive audacity vlc mpv; do
    package=$app
    if [[ $app == iga ]]; then
        package=python3-pyqt6.qtwebengine
    elif [[ $app == nexus ]]; then
        package=libnss3
    fi
    chroot "$root" apt-get clean
    chroot "$root" apt-get -y --download-only --no-install-recommends install "$package"
    mkdir -p "$out/$app"
    packages=("$root"/var/cache/apt/archives/*.deb)
    [[ -f "${packages[0]}" ]]
    cp -- "${packages[@]}" "$out/$app/"
    (cd "$out/$app" && dpkg-scanpackages . >Packages)
done
chroot "$root" apt-get clean
bash "$(dirname "$0")/bundle-iga.sh" "$out/iga"
