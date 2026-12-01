#!/bin/bash
set -euo pipefail
tool=/opt/ace-os/quick_tools.py
source=/dev/disk/by-label/ACE_FAKE_WIN
destination=/dev/disk/by-label/ACE_FAKE_BACKUP
udevadm settle
for i in {1..20}; do
    if [[ -b "$source" && -b "$destination" ]]; then break; fi
    sleep 1
done
[[ $(blockdev --getro "$source") == 1 ]]
before=$(sha256sum "$source")
"$tool" devices
"$tool" browse --source "$source" | tee /run/ace-browse.txt
grep -Fx '"Family photos.txt"' /run/ace-browse.txt
grep -Fx '"Notes.txt"' /run/ace-browse.txt
"$tool" backup --source "$source" --destination "$destination"
"$tool" verify --destination "$destination"
mountpoint=$(mktemp -d)
mount "$destination" "$mountpoint"
printf 'corruption test\n' >>"$mountpoint/Ace-Backup/files/Notes.txt"
umount "$mountpoint"
if "$tool" verify --destination "$destination"; then
    echo 'FAIL: verification accepted a modified copy'
    exit 1
fi
mount "$destination" "$mountpoint"
printf 'Fake Windows notes\n' >"$mountpoint/Ace-Backup/files/Notes.txt"
umount "$mountpoint"
rmdir "$mountpoint"
"$tool" verify --destination "$destination"
[[ $(sha256sum "$source") == "$before" ]]
echo 'PASS: browsing, copy, verification, corruption detection and unchanged source'
