#!/bin/bash
# Assemble an experimental Console image using the pinned CM5 carrier build.
set -euo pipefail
if [[ ${1:-} != --private-mounts ]]; then
    exec unshare --mount --propagation private -- "$0" --private-mounts "$@"
fi
shift
if [[ $# != 5 || $EUID != 0 ]]; then
    echo "Usage (as root): ${0##*/} PI-5B.img PI-5B-SHA256 CARRIER-SOURCE MODULE-DIRECTORY NEW-OUTPUT-DIRECTORY" >&2
    exit 2
fi
base=$(realpath -e "$1")
base_sha=$2
carrier=$(realpath -e "$3")
modules=$(realpath -e "$4")
out=$(realpath -m "$5")
pin=bf7a0ab55654c96b74d013520e1196d39f66391a
release=6.18.65+rpt-rpi-2712
[[ -f "$base" && "$base_sha" =~ ^[[:xdigit:]]{64}$ && ! -e "$out" && ! -L "$5" ]]
[[ $(git -c "safe.directory=$carrier" -C "$carrier" rev-parse HEAD) == "$pin" ]]
printf '%s  %s\n' "$base_sha" "$base" | sha256sum -c
names=(axp20x axp20x-i2c axp20x-regulator axp20x_battery axp20x_adc axp20x-pek panel-cwu50 ocp8178_bl snd-soc-simple-amplifier)
for name in "${names[@]}"; do
    vermagic=$(modinfo -F vermagic "$modules/$name.ko")
    [[ "$vermagic" == "$release "* && "$vermagic" == *" aarch64" ]]
done

work=$(mktemp -d "$(dirname "$out")/.ace-uconsole.XXXXXXXX")
loop=
cleanup() {
    if mountpoint -q "$work/boot"; then umount "$work/boot" || return; fi
    if mountpoint -q "$work/root"; then umount "$work/root" || return; fi
    if [[ -n "$loop" ]]; then losetup -d "$loop" || return; fi
    rm -rf -- "$work"
}
trap cleanup EXIT
mkdir "$work/"{boot,root,output}
boot="$work/boot"
root="$work/root"
output="$work/output"
image="$output/Ace-Console-uconsole-cm5.img"
cp --reflink=auto --sparse=always -- "$base" "$image"
loop=$(losetup --find --show --partscan "$image")
udevadm settle --timeout=15
mount -o nodev,nosuid,noexec "${loop}p1" "$boot"
mount -o nodev,nosuid,noexec "${loop}p2" "$root"
[[ $(cat "$root/etc/ace-os/install-profile") == console && -f "$boot/kernel_2712.img" ]]
[[ -d "$root/lib/modules/$release" ]]
dtb="$boot/bcm2712-rpi-cm5-cm5io.dtb"
overlay="$boot/overlays/uconsole-cm5-base.dtbo"
audio="$boot/overlays/uconsole-audio-cm5.dtbo"
git -c "safe.directory=$carrier" -C "$carrier" show "$pin:overlay/uconsole-cm5-base-overlay.dts" >"$work/base.dts"
git -c "safe.directory=$carrier" -C "$carrier" show "$pin:overlay/uconsole-audio-cm5-overlay.dts" |
    sed 's/frag0: __overlay__/__overlay__/' >"$work/audio.dts"
dtc -@ -I dts -O dtb -o "$overlay" "$work/base.dts"
dtc -@ -I dts -O dtb -o "$audio" "$work/audio.dts"
fdtoverlay -i "$dtb" -o "$work/merged.dtb" "$overlay" "$audio"
fdtget "$work/merged.dtb" /audio-amplifier compatible | grep -Fx simple-audio-amplifier

for name in "${names[@]}"; do
    install -Dm644 "$modules/$name.ko" "$root/lib/modules/$release/updates/ace/$name.ko"
done
depmod -b "$root" "$release"
for name in "${names[@]}"; do
    modprobe -d "$root" -S "$release" --show-depends "$name" |
        grep -F "/updates/ace/$name.ko"
done >"$output/module-resolution.txt"
cat >"$boot/ace/boot-studio.json" <<'MANIFEST'
{"schema":1,"hardware":"uconsole-cm5","model":"uconsole-cm5","architecture":"aarch64","entries":["console"],"boot_abi":"rpi-firmware-aarch64","role":"sd-disk","carrier_stack":"clockworkpi-uconsole-cm5"}
MANIFEST
cp "$boot/ace/boot-studio.json" "$work/board.json"
cat >>"$boot/config.txt" <<'CONFIG'

[cm5]
display_auto_detect=0
dtparam=audio=off
dtparam=ant2
dtoverlay=uconsole-cm5-base
dtoverlay=uconsole-audio-cm5
[all]
CONFIG
umount "$boot"
umount "$root"
losetup -d "$loop"
loop=
(
    cd "$output"
    sha256sum -- "${image##*/}" >SHA256SUMS
    python3 - "$work/board.json" "${image##*/}" <<'PYMANIFEST'
import json
from pathlib import Path
import sys

image = Path(sys.argv[2])
manifest = json.loads(Path(sys.argv[1]).read_text())
manifest.update(image=image.name, size_bytes=image.stat().st_size,
                sha256=Path("SHA256SUMS").read_text().split()[0])
Path("manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
PYMANIFEST
    printf 'Carrier: uConsole CM5 Lite\nKernel: %s\nCarrier source: %s\nBase image SHA-256: %s\nPhysical boot: pending\n' \
        "$release" "$pin" "$base_sha" >build.txt
)
mv -T --no-clobber -- "$output" "$out"
test ! -e "$output"
printf 'uConsole CM5 Console preview: %s\n' "$out"
