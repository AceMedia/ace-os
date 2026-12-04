#!/bin/bash
# Build a Pi console preview from a checksum-pinned Raspberry Pi OS Lite image.
set -euo pipefail
if [[ ${1:-} != --inside-private-mounts ]]; then
    exec unshare --mount --propagation private -- "$0" --inside-private-mounts "$@"
fi
shift
if [[ $# != 3 || $EUID != 0 ]]; then
    echo "Usage (as root): ${0##*/} BASE.img.xz pi-4b|pi-5b NEW-OUTPUT-DIRECTORY" >&2
    exit 2
fi
base=$(realpath -e "$1")
model=$2
out=$(realpath -m "$3")
repo=$(cd "$(dirname "$0")/.." && pwd)
[[ "$model" == pi-4b || "$model" == pi-5b ]]
[[ -f "$base" && ! -e "$out" && ! -L "$3" ]]
base_sha=3a4800abdda8e8fe9da73ae838f92a92ce0026d39929725425bdb3beca3bc533
printf '%s  %s\n' "$base_sha" "$base" | sha256sum -c

scratch=$(mktemp -d "$(dirname "$out")/.ace-pi-console.XXXXXXXX")
loop=
cleanup() {
    if mountpoint -q "$scratch/mount/boot"; then umount "$scratch/mount/boot" || return; fi
    if mountpoint -q "$scratch/mount/root"; then umount "$scratch/mount/root" || return; fi
    if [[ -n "$loop" ]]; then losetup -d "$loop" || return; fi
    rm -rf -- "$scratch"
}
trap cleanup EXIT
mkdir -p "$scratch/mount"/{boot,root} "$scratch/output"
name="Ace-Console-$model.img"
image="$scratch/output/$name"
xz -dc -- "$base" >"$image"
loop=$(losetup --find --show --partscan "$image")
udevadm settle --timeout=15
boot="${loop}p1"
root="${loop}p2"
[[ $(blkid -s TYPE -o value "$boot") == vfat && $(blkid -s TYPE -o value "$root") == ext4 ]]
mount -o nodev,nosuid,noexec "$boot" "$scratch/mount/boot"
mount -o nodev,nosuid,noexec "$root" "$scratch/mount/root"

root="$scratch/mount/root"
boot="$scratch/mount/boot"
install -Dm755 "$repo/prototype/ace-info" "$root/usr/bin/ace-info"
install -Dm755 "$repo/prototype/python_packages.py" "$root/opt/ace-os/python_packages.py"
ln -sfn ../../opt/ace-os/python_packages.py "$root/usr/bin/ace-pip"
install -Dm755 "$repo/prototype/ace_mcp.py" "$root/opt/ace-os/ace_mcp.py"
ln -sfn ../../opt/ace-os/ace_mcp.py "$root/usr/bin/ace-mcp"
install -Dm644 "$repo/prototype/ace-terminal.sh" "$root/etc/profile.d/ace-terminal.sh"
if ! grep -Fq '/etc/profile.d/ace-terminal.sh' "$root/etc/bash.bashrc"; then
    printf '\n%s\n' '. /etc/profile.d/ace-terminal.sh' >>"$root/etc/bash.bashrc"
fi
install -d -m755 "$root/etc/ace-os" "$boot/ace"
printf '%s\n' console >"$root/etc/ace-os/install-profile"
bash "$repo/prototype/ace-info" --login-banner console >"$root/etc/issue"
# The vendor banner can report loopback as an IP address on offline boots.
rm -f -- "$root/etc/issue.d/IP.issue"
dpkg-query --admindir="$root/var/lib/dpkg" -W -f='${Package}\t${Version}\t${Architecture}\n' \
    >"$scratch/output/packages.tsv"
python3 - "$model" >"$boot/ace/boot-studio.json" <<'PYBOARD'
import json
import sys

print(json.dumps({
    "schema": 1, "hardware": "raspberry-pi", "model": sys.argv[1],
    "architecture": "aarch64", "entries": ["console"],
    "boot_abi": "rpi-firmware-aarch64", "role": "sd-disk",
}, indent=2))
PYBOARD
cp "$boot/ace/boot-studio.json" "$scratch/manifest.json"
umount "$boot"
umount "$root"
losetup -d "$loop"
loop=

cd "$scratch/output"
sha256sum "$name" >SHA256SUMS
python3 - "$scratch/manifest.json" "$name" <<'PYMANIFEST'
import json
from pathlib import Path
import sys

manifest = json.loads(Path(sys.argv[1]).read_text())
image = Path(sys.argv[2])
manifest.update(image=image.name, size_bytes=image.stat().st_size,
                sha256=Path("SHA256SUMS").read_text().split()[0])
Path("manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
PYMANIFEST
printf 'Source: %s\nBase image SHA-256: %s\nPhysical boot: pending\n' \
    "$(git -C "$repo" rev-parse HEAD)" "$base_sha" >build.txt
cd "$(dirname "$out")"
mv -T --no-clobber -- "$scratch/output" "$out"
test ! -e "$scratch/output"
printf 'Pi console preview: %s\n' "$out"
