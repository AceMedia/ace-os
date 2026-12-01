#!/bin/bash
set -euo pipefail
base=$(realpath -e "$1")
output=$(realpath -m "$2")
[[ ! -e "$output" ]]
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
xorriso -osirrox on -indev "$base" -extract /boot/grub/efi.img "$scratch/esp.img"
mdir -i "$scratch/esp.img" ::/EFI/BOOT/BOOTX64.EFI
xorriso -indev "$base" -outdev "$output" -boot_image any replay \
    -boot_image any partition_offset=16 -boot_image any appended_part_as=gpt \
    -append_partition 2 0xef "$scratch/esp.img" -changes_pending yes -commit
xorriso -indev "$output" -report_system_area plain
sha256sum "$output"
