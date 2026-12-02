#!/bin/bash
# Build the independent Debian console filesystem used by the offline installer.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "$1")
keyring=$(realpath -e "$2")
suite=trixie
mirror=${ACE_CONSOLE_MIRROR:-https://deb.debian.org/debian}
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
root="$scratch/root"
debootstrap --arch=amd64 --components=main,non-free-firmware --variant=minbase --keyring="$keyring" \
    --include=ca-certificates,dbus,systemd-sysv,systemd-resolved,udev,iproute2,initramfs-tools "$suite" "$root" "$mirror"
printf '#!/bin/sh\nexit 101\n' >"$root/usr/sbin/policy-rc.d"
chmod 755 "$root/usr/sbin/policy-rc.d"
chroot "$root" apt-get update
chroot "$root" env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install linux-image-amd64 sudo network-manager wpasupplicant systemd-timesyncd firmware-libertas firmware-iwlwifi btm ripgrep jq tmux curl less nano python3-venv
chroot "$root" apt-get clean
rm -f "$root/usr/sbin/policy-rc.d"
find "$root/var/lib/apt/lists" -type f -delete
truncate -s 0 "$root/etc/machine-id"
rm -f "$root/etc/resolv.conf"
systemctl --root="$root" enable NetworkManager.service
systemctl --root="$root" enable systemd-resolved.service
ln -s /run/systemd/resolve/stub-resolv.conf "$root/etc/resolv.conf"
install -d "$root/etc/ace-os"
git -C "$repo" rev-parse --verify HEAD >"$root/etc/ace-os/build-revision"
mksquashfs "$root" "$out" -noappend -comp zstd -processors 4 -no-progress
if [[ $# == 3 ]]; then
    printf 'console %s\n' "$(du -sb "$root" | cut -f1)" >"$3"
fi
