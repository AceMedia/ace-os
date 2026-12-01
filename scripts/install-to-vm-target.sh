#!/bin/bash
# Invoked by the live installer's validated, root-owned socket service.
set -euo pipefail
device=$1
profile=${2:-full}
[[ "$profile" == console || "$profile" == light || "$profile" == full ]]
[[ $EUID == 0 && "$device" =~ ^/dev/vd[a-z]$ && -b "$device" ]]
medium=/run/live/medium
[[ $(findmnt -nro FSTYPE --mountpoint "$medium") == iso9660 ]]
[[ -f "$medium/live/filesystem.squashfs" ]]
scratch=$(mktemp -d)
target="$scratch/root"
esp="$scratch/efi"
mkdir "$target" "$esp"
trap 'mountpoint -q "$esp" && umount "$esp"; mountpoint -q "$target" && umount "$target"; rmdir "$esp" "$target" "$scratch"' EXIT

printf 'ACE_PHASE Partitioning the VM disk…\n'
sgdisk --clear --align-end --new=1:0:+128M --typecode=1:ef00 --change-name=1:'Ace EFI' \
    --new=2:0:0 --typecode=2:8300 --change-name=2:'Ace Root' "$device"
udevadm settle
efi_partition="${device}1"
root_partition="${device}2"
[[ -b "$efi_partition" && -b "$root_partition" ]]
mkfs.vfat -F 32 -n ACE_EFI "$efi_partition"
mkfs.ext4 -q -L ACE_OS_ROOT "$root_partition"

printf 'ACE_PHASE Copying the Ace system…\n'
mount -t ext4 "$root_partition" "$target"
mount -t vfat -o umask=0077 "$efi_partition" "$esp"
unsquashfs -f -no-progress -processors 2 -d "$target" "$medium/live/filesystem.squashfs"

printf 'ACE_PHASE Setting up UEFI boot…\n'
root_uuid=$(blkid -s UUID -o value "$root_partition")
esp_uuid=$(blkid -s UUID -o value "$efi_partition")
bash /opt/ace-os/stage-installed-root.sh "$target" "$medium/live" "$medium/boot/grub" \
    "$root_uuid" "$esp_uuid" "$esp/EFI/BOOT/BOOTX64.EFI" "$profile"
sync -f "$target"
sync -f "$esp"
umount "$esp"
umount "$target"
sgdisk --verify "$device"
