#!/bin/bash
# Stage a fresh, disposable UEFI test disk from an Ace live ISO.
set -euo pipefail
[[ ($# == 2 || $# == 3) && $EUID == 0 ]] || { echo "Usage (as root): $0 live.iso new.raw [console|light|full]" >&2; exit 2; }
profile=${3:-full}
[[ "$profile" == console || "$profile" == light || "$profile" == full ]]
repo=$(cd "$(dirname "$0")/.." && pwd)
iso=$(realpath -e "$1")
parent=$(realpath -e "$(dirname "$2")")
out="$parent/$(basename "$2")"
[[ "$out" == *.raw && ! -e "$out" && ! -L "$out" ]] || {
    echo "Choose a new .raw file in an existing directory." >&2
    exit 2
}
scratch=$(mktemp -d "$parent/.ace-installed.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"

xorriso -osirrox on -indev "$iso" \
    -extract /live live -extract /boot/grub/ace-theme.txt ace-theme.txt \
    -extract /boot/grub/ace.pf2 ace.pf2 -extract /boot/grub/ace.png ace.png \
    -extract /boot/grub/splash.png splash.png
if [[ "$profile" == console ]]; then
    if ! unsquashfs -cat live/filesystem.squashfs opt/ace-os/install/console.squashfs >console.squashfs; then
        rm -f console.squashfs
        xorriso -osirrox on -indev "$iso" -extract /install/console.squashfs console.squashfs
    fi
    unsquashfs -processors 8 -d root console.squashfs
else
    unsquashfs -processors 8 -excludes -d root live/filesystem.squashfs opt/ace-os/install opt/ace-os/install-efi
    install -m644 "$repo"/prototype/{shell,setup,ace-gaming}.py root/opt/ace-os/
    install -d root/opt/ace-os/desktop
    install -m644 "$repo"/prototype/desktop/*.py root/opt/ace-os/desktop/
    install -m644 "$repo"/prototype/desktop/browser-graphics.html root/opt/ace-os/desktop/
    install -Dm755 "$repo/prototype/ace-system-monitor" root/usr/bin/ace-system-monitor
fi
root_uuid=$(cat /proc/sys/kernel/random/uuid)
esp_id=$(tr -d '-' </proc/sys/kernel/random/uuid | cut -c1-8 | tr 'a-f' 'A-F')
bash "$repo/scripts/stage-installed-root.sh" "$scratch/root" "$scratch/live" "$scratch" \
    "$root_uuid" "${esp_id:0:4}-${esp_id:4:4}" "$scratch/BOOTX64.EFI" "$profile"

# Build each filesystem in an ordinary file. No loop devices or physical drives are used.
truncate -s 128M esp.img
mformat -i esp.img -F -v ACE_EFI -N "0x$esp_id" ::
mmd -i esp.img ::/EFI ::/EFI/BOOT
mcopy -i esp.img BOOTX64.EFI ::/EFI/BOOT/
truncate -s 8G root.img
mkfs.ext4 -q -F -L ACE_OS_ROOT -U "$root_uuid" -d root root.img
truncate -s 9G installed.raw
sgdisk --clear --new=1:2048:+128M --typecode=1:ef00 --change-name=1:'Ace EFI' \
    --new=2:264192:+8G --typecode=2:8300 --change-name=2:'Ace Root' installed.raw
dd if=esp.img of=installed.raw bs=1M seek=1 conv=notrunc,sparse status=none
dd if=root.img of=installed.raw bs=1M seek=129 conv=notrunc,sparse status=none
sgdisk --verify installed.raw
chown --reference="$parent" installed.raw
# Link atomically so a concurrent file creation can never be overwritten.
ln -- installed.raw "$out"
sha256sum "$out"
