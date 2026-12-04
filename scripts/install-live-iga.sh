#!/bin/bash
# Stage IGA in a release root and retain the source for optional disk installs.
set -euo pipefail
root=$(realpath -e "${1:?unpacked live root}")
bundle=$(realpath -e "${2:?IGA offline apt bundle}")
repo=$(cd "$(dirname "$0")/.." && pwd)
[[ "$root" != / && -d "$root/opt/ace-os" && -s "$bundle/Packages" ]]
inside=/opt/ace-os/install/apps/iga
install -d "$root$inside"
if [[ "$bundle" != "$root$inside" ]]; then
    cp -p -- "$bundle"/*.deb "$bundle/Packages" "$root$inside/"
fi
if [[ -f "$bundle/iga-release.json" ]]; then
    if [[ "$bundle" != "$root$inside" ]]; then
        install -m644 "$bundle/iga-release.json" "$root$inside/iga-release.json"
    fi
else
    bash "$repo/scripts/bundle-iga.sh" "$root$inside"
fi
stage=$(mktemp -d "$root/tmp/ace-iga.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
chmod 755 "$stage"
local_path=${stage#"$root"}
mkdir -p "$stage/lists/partial"
printf 'deb [trusted=yes] file:%s ./\n' "$inside" >"$stage/sources.list"
package="$inside/ace-iga.deb"
if [[ ! -f "$root$package" ]]; then
    bash "$repo/scripts/package-installed-module.sh" iga "$root$inside" "$stage/ace-iga.deb"
    package="$local_path/ace-iga.deb"
fi
opts=(-o "Dir::Etc::sourcelist=$local_path/sources.list" -o Dir::Etc::sourceparts=-
      -o "Dir::State::lists=$local_path/lists" -o Acquire::Languages=none -o Dpkg::Use-Pty=0)
chroot "$root" apt-get "${opts[@]}" update
chroot "$root" env DEBIAN_FRONTEND=noninteractive apt-get "${opts[@]}" -y --no-install-recommends install "$package"
test -s "$root/usr/share/applications/ninja.acemedia.iga.desktop"
