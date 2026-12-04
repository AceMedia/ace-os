#!/bin/bash
# Download signed packages and their dependencies against the exact desktop root.
set -euo pipefail
root=$(realpath -e "$1")
out=$(realpath -m "$2")
mkdir -p "$out/iga"
scripts=$(cd "$(dirname "$0")" && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
iga_release=$scratch
if [[ -n ${ACE_IGA_RELEASE_DIR:-} ]]; then
    iga_release=$(realpath -e "$ACE_IGA_RELEASE_DIR")
else
    iga_options=()
    if [[ -n ${ACE_IGA_TAG:-} ]]; then iga_options=(--tag "$ACE_IGA_TAG"); fi
    python3 "$scripts/fetch-iga-release.py" "$iga_release" "${iga_options[@]}"
fi
bash "$scripts/package-iga-release.sh" "$iga_release" "$out/iga/ace-iga.deb"
install -m644 "$iga_release/iga-release.json" "$out/iga/"
for app in galculator mousepad ristretto firefox-esr iga nexus blender freecad kdenlive audacity vlc mpv; do
    packages_requested=("$app")
    if [[ $app == iga ]]; then
        read -ra packages_requested <<<"$(dpkg-deb -f "$out/iga/ace-iga.deb" Depends | tr -d ,)"
    elif [[ $app == nexus ]]; then
        packages_requested=(libnss3)
    fi
    chroot "$root" apt-get clean
    chroot "$root" apt-get -y --download-only --no-install-recommends install "${packages_requested[@]}"
    mkdir -p "$out/$app"
    packages=("$root"/var/cache/apt/archives/*.deb)
    if [[ -f "${packages[0]}" ]]; then
        cp -- "${packages[@]}" "$out/$app/"
    else
        [[ $app == iga ]]
    fi
    (cd "$out/$app" && dpkg-scanpackages . >Packages)
done
chroot "$root" apt-get clean
