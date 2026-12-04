#!/bin/bash
# Wrap the official Linux IGA release for the signed Ace package archive.
set -euo pipefail
source_dir=$(realpath -e "${1:?verified IGA release directory}")
destination=$(realpath -m "${2:?output Debian package}")
repo=$(cd "$(dirname "$0")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
install -d "$scratch/DEBIAN" "$scratch/opt/ace-os/iga" "$scratch/usr/share/applications"

version=$(python3 - "$source_dir" "$scratch/opt/ace-os/iga" <<'PY'
import hashlib
import json
import posixpath
from pathlib import Path
import re
import sys
import tarfile

source, target = map(Path, sys.argv[1:])
manifest = source / "iga-release.json"
release = json.loads(manifest.read_text())
tag = re.fullmatch(r"v(\d+\.\d+\.\d+)(?:-preview\.(\d+))?", release["tag"])
if not tag:
    raise ValueError("Invalid IGA release tag.")
archive = source / "IGA-linux-x64.tar.gz"
digest = hashlib.sha256()
with archive.open("rb") as data:
    for block in iter(lambda: data.read(1024**2), b""):
        digest.update(block)
if archive.stat().st_size != release["size"] or digest.hexdigest() != release["sha256"]:
    raise ValueError("IGA archive does not match its manifest.")
with tarfile.open(archive) as data:
    members = data.getmembers()
    if any(Path(member.name).parts[:1] != ("IGA",) for member in members):
        raise ValueError("Unexpected files outside the IGA bundle.")
    paths = {Path(member.name) for member in members}
    if len(paths) != len(members):
        raise ValueError("Duplicate paths in the IGA bundle.")
    links = {Path(member.name) for member in members if member.issym()}
    for member in members:
        path = Path(member.name)
        if ".." in path.parts or links.intersection(path.parents):
            raise ValueError("Unsafe path in the IGA bundle.")
        if member.issym():
            destination = posixpath.normpath(posixpath.join(str(path.parent), member.linkname))
            if Path(destination).parts[:1] != ("IGA",):
                raise ValueError("IGA link points outside the bundle.")
        elif not (member.isfile() or member.isdir()):
            raise ValueError("Unexpected file type in the IGA bundle.")
        member.mode &= 0o755
    data.extractall(target, members=members)
(target / manifest.name).write_bytes(manifest.read_bytes())
base, preview = tag.groups()
print(f"0.4+iga{base}" + (f"~preview.{preview}" if preview else ""))
PY
)
test -x "$scratch/opt/ace-os/iga/IGA/IGA"
test -s "$scratch/opt/ace-os/iga/IGA/_internal/iga_browser/art/iga-icon.png"
cat >"$scratch/opt/ace-os/iga/launch-iga" <<'LAUNCH'
#!/bin/sh
# Keep the official bundle intact while using the distro libraries Mesa loads.
lib=/usr/lib/x86_64-linux-gnu
runtime="$lib/libstdc++.so.6:$lib/libgcc_s.so.1:$lib/libgbm.so.1:$lib/libffi.so.8:$lib/libzstd.so.1"
exec env LD_PRELOAD="$runtime" /opt/ace-os/iga/IGA/IGA "$@"
LAUNCH
chmod 755 "$scratch/opt/ace-os/iga/launch-iga"
sed -e 's|^Exec=.*|Exec=/opt/ace-os/iga/launch-iga %u|' \
    -e 's|^Icon=.*|Icon=/opt/ace-os/iga/IGA/_internal/iga_browser/art/iga-icon.png|' \
    -e 's|^MimeType=text/html;|MimeType=|' \
    "$repo/prototype/iga/iga.desktop" >"$scratch/usr/share/applications/ninja.acemedia.iga.desktop"
cat >"$scratch/DEBIAN/control" <<EOF
Package: ace-iga
Version: $version
Architecture: amd64
Installed-Size: $(du -sk "$scratch/opt" "$scratch/usr" | awk '{size += $1} END {print size}')
Maintainer: AceMedia
Depends: libc6, libstdc++6, libgcc-s1, libffi8, libzstd1, libasound2t64 | libasound2, libegl1, libgl1, libglx-mesa0, libgl1-mesa-dri, libopengl0, libgbm1, libnss3, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, libxcb-xinerama0, libxcb-xkb1, libxkbcommon-x11-0
Description: IGA web browser from the shared AceMedia desktop release
EOF
dpkg-deb --build --root-owner-group -Zxz -z1 "$scratch" "$destination"
