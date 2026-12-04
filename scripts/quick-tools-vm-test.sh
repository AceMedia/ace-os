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
if [[ $(lsblk -dnro FSTYPE "$source") == ext4 ]]; then
    "$tool" check --source "$source"
    [[ $(sha256sum "$source") == "$before" ]]
fi
"$tool" browse --source "$source" | tee /run/ace-browse.txt
grep -Fx '"Family photos.txt"' /run/ace-browse.txt
grep -Fx '"Notes.txt"' /run/ace-browse.txt
# Interrupt the real copy after writing one file, while the staging directory is live.
set +e
python3 - "$tool" "$source" "$destination" <<'PYTEST'
import os
import runpy
import shutil
import signal
import sys

tool, source, destination = sys.argv[1:]
copystat = shutil.copystat

def copy_then_interrupt(*args, **kwargs):
    copystat(*args, **kwargs)
    os.kill(os.getpid(), signal.SIGTERM)

shutil.copystat = copy_then_interrupt
sys.argv = [tool, "backup", "--source", source, "--destination", destination]
runpy.run_path(tool, run_name="__main__")
PYTEST
interrupted=$?
set -e
[[ "$interrupted" == 130 ]]
if findmnt -rn -S "$(readlink -f "$source")"; then exit 1; fi
if findmnt -rn -S "$(readlink -f "$destination")"; then exit 1; fi
mountpoint=$(mktemp -d)
mount -o ro "$destination" "$mountpoint"
test ! -e "$mountpoint/Ace-Backup"
test -z "$(find "$mountpoint" -maxdepth 1 -name '.ace-backup-*' -print -quit)"
umount "$mountpoint"
rmdir "$mountpoint"
[[ $(sha256sum "$source") == "$before" ]]
echo 'PASS: interrupted backup left no staged copy, published backup or mounted disks'
"$tool" backup --source "$source" --destination "$destination"
"$tool" verify --destination "$destination"
mountpoint=$(mktemp -d)
mount "$destination" "$mountpoint"
saved=$(mktemp)
cp -- "$mountpoint/Ace-Backup/files/Notes.txt" "$saved"
printf 'corruption test\n' >>"$mountpoint/Ace-Backup/files/Notes.txt"
umount "$mountpoint"
if "$tool" verify --destination "$destination"; then
    echo 'FAIL: verification accepted a modified copy'
    exit 1
fi
mount "$destination" "$mountpoint"
cp -- "$saved" "$mountpoint/Ace-Backup/files/Notes.txt"
rm -- "$saved"
umount "$mountpoint"
rmdir "$mountpoint"
"$tool" verify --destination "$destination"
[[ $(sha256sum "$source") == "$before" ]]
echo 'PASS: browsing, copy, verification, corruption detection and unchanged source'
