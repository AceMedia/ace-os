#!/bin/bash
# Prepare the Mini image and the exact payload it will verify after publication.
set -euo pipefail
if [[ $# != 4 || $EUID != 0 ]]; then
    echo "Usage (as root): $0 verified.iso iso-sha256 https-payload-url new-output-directory" >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
iso=$(realpath -e "$1")
expected=$2
url=$3
out=$(realpath -m "$4")
[[ "$expected" =~ ^[0-9a-f]{64}$ && "$url" == https://* && ! -e "$out" && ! -L "$4" ]]
printf '%s  %s\n' "$expected" "$iso" | sha256sum -c -
stage=$(mktemp -d "$(dirname "$out")/.ace-mini-release.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
xorriso -osirrox on -indev "$iso" -extract /live/filesystem.squashfs "$stage/filesystem.squashfs"
digest=$(sha256sum "$stage/filesystem.squashfs")
bash "$repo/scripts/build-netboot-image.sh" "$iso" "$url" "${digest%% *}" "$stage/Ace-Network-Installer.img"
(
    cd "$stage"
    sha256sum filesystem.squashfs Ace-Network-Installer.img >SHA256SUMS
    sha256sum -c SHA256SUMS
    printf 'Offline ISO SHA-256: %s\nPayload URL: %s\nMini source: %s\n' \
        "$expected" "$url" "$(git -C "$repo" rev-parse HEAD)" >source.txt
)
chmod 755 "$stage"
chmod 644 "$stage/"*
mv -T -- "$stage" "$out"
