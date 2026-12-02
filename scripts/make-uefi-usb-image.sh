#!/bin/bash
set -euo pipefail
if [[ $# != 2 ]]; then
    echo "Usage: $0 source.iso new-usb.iso" >&2
    exit 2
fi
base=$(realpath -e "$1")
parent=$(realpath -e "$(dirname "$2")")
output="$parent/$(basename "$2")"
if [[ -e "$output" || -L "$output" ]]; then
    echo "Choose a new output filename: $output" >&2
    exit 2
fi
scratch=$(mktemp -d "$parent/.ace-usb.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
xorriso -osirrox on -indev "$base" -extract /boot/grub/efi.img "$scratch/esp.img"
mdir -i "$scratch/esp.img" ::/EFI/BOOT/BOOTX64.EFI
xorriso -indev "$base" -outdev "$scratch/image.iso" -boot_image any replay \
    -boot_image any partition_offset=16 -boot_image any appended_part_as=gpt \
    -append_partition 2 0xef "$scratch/esp.img" -changes_pending yes -commit
xorriso -indev "$scratch/image.iso" -report_system_area plain
checksum=$(sha256sum "$scratch/image.iso")
# Publish only the complete image and refuse to replace a concurrent build.
ln -T -- "$scratch/image.iso" "$output"
printf '%s  %s\n' "${checksum%% *}" "$output"
