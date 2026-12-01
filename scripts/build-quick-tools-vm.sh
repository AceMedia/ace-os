#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(realpath "$1")
out=$(realpath -m "$2")
mkdir -p "$out"
[[ ! -e "$out/quick-tools.iso" && ! -e "$out/windows.img" && ! -e "$out/backup.img" ]]
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
xorriso -osirrox on -indev "$base" -extract /live/filesystem.squashfs base.sqfs -extract /sha256sum.txt manifest
unsquashfs -processors 8 -d root base.sqfs
install -m755 "$repo/prototype/quick_tools.py" root/opt/ace-os/
install -m755 "$repo/scripts/quick-tools-vm-test.sh" root/opt/ace-os/
cat >root/etc/systemd/system/ace-quick-tools-test.service <<'EOF'
[Unit]
Description=Ace Quick Tools disposable VM test
ConditionVirtualization=yes
ConditionPathExists=/sys/firmware/qemu_fw_cfg/by_name/opt/ace/test/raw
After=local-fs.target
[Service]
Type=oneshot
ExecStart=/opt/ace-os/quick-tools-vm-test.sh
StandardOutput=append:/dev/ttyS0
StandardError=inherit
EOF
ln -s ../ace-quick-tools-test.service root/etc/systemd/system/multi-user.target.wants/
# The VM supplies the explicit opt-in through QEMU firmware configuration.
mkdir -p root/etc/modules-load.d
printf 'qemu_fw_cfg\n' >root/etc/modules-load.d/ace-test.conf
mkdir live
mksquashfs root live/filesystem.squashfs -comp zstd -Xcompression-level 5 -processors 8 -no-progress
grep -v 'live/filesystem.squashfs$' manifest >checksums
sha256sum ./live/filesystem.squashfs >>checksums
xorriso -indev "$base" -outdev "$out/quick-tools.iso" -boot_image any replay -map live/filesystem.squashfs /live/filesystem.squashfs -map checksums /sha256sum.txt -commit
truncate -s 64M "$out/windows.img"
mkntfs -F -Q -L ACE_FAKE_WIN "$out/windows.img"
printf 'Fake Windows notes\n' >notes
printf 'Synthetic photo list\n' >photos
ntfscp -f "$out/windows.img" notes '/Notes.txt'
ntfscp -f "$out/windows.img" photos '/Family photos.txt'
truncate -s 64M "$out/backup.img"
mkfs.ext4 -q -F -L ACE_FAKE_BACKUP "$out/backup.img"
sha256sum "$out/windows.img" >"$out/source.sha256"
chmod 644 "$out/quick-tools.iso" "$out/windows.img"
chown --reference="$out" "$out/backup.img"
