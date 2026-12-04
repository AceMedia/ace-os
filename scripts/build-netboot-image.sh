#!/bin/bash
# Make a small x64 UEFI disk from the signed boot chain of an Ace release.
set -euo pipefail
if [[ ${1:-} == --inside-build-mounts ]]; then shift; mounted_namespace=yes; else mounted_namespace=no; fi
if [[ ( $# != 2 && $# != 4 && $# != 5 ) || $EUID != 0 ]]; then
    echo "Usage (as root): $0 source.iso new.img" >&2
    echo "Custom release: $0 source.iso squashfs-url squashfs-sha256 new.img [private-ca.pem]" >&2
    exit 2
fi
if [[ $mounted_namespace == no ]]; then
    if [[ -n ${ACE_NETBOOT_EXITRD_BUSYBOX:-} ]]; then
        export ACE_NETBOOT_EXITRD_BUSYBOX=$(realpath -e "$ACE_NETBOOT_EXITRD_BUSYBOX")
    fi
    exec unshare --mount --propagation private -- "$0" --inside-build-mounts "$@"
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
iso=$(realpath -e "$1")
# Two-argument builds recognise the ISO bytes, including previous releases.
# Every payload is checked against its own pinned digest before extraction.
if [[ $# == 2 ]]; then
    iso_hash=$(sha256sum < "$iso")
    case ${iso_hash%% *} in
        19a62559f91258e257b3ec1101c3376c27d7a1c0cbc35cf648d52f15726963da)
            tag=network-installer-preview-4
            payload=0fe1e01597e6a88721aeb8ec06baedc8542705eb7f958a0f395812574af783ab ;;
        8c493ec2d196ab75585487599c342f0e8569afa913b68cb6799146967453fd55)
            tag=network-installer-preview-3
            payload=75b931a53be8fa149a7da016d7ef1c9d83d4fd159c866ea38348cbd5561a3279 ;;
        f5338a0fae7771fbe1bf223c773605e6370caf578d831af513dd7ab2551cbfe6)
            tag=surface-installer-preview-2
            payload=a13bf107d35b45fcf0dd264aa62203dc5c106a1ee1c9fa688377ac59f6b97201 ;;
        88b871a044431822fd93591079fe20b1da372267b876d6ae277b3de2a6250fd6)
            tag=surface-preview-0a4b915
            payload=676613a16cb53edcafa29736bd21771b8e48725cd4c08b8560b224cc79327c12 ;;
        *) echo 'Unrecognised ISO. Supply the release payload URL and its trusted SHA-256.' >&2
           exit 2 ;;
    esac
    set -- "$iso" "https://github.com/AceMedia/ace-os/releases/download/$tag/filesystem.squashfs" "$payload" "$2"
fi
url=$2
digest=$3
out=$(realpath -m "$4")
[[ ! -e "$out" && ! -L "$4" && -d $(dirname "$out") && "$digest" =~ ^[0-9a-f]{64}$ ]]
python3 - "$url" <<'PY'
import sys
from urllib.parse import urlsplit
url=sys.argv[1]
parts=urlsplit(url)
if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None or parts.password is not None or parts.query or parts.fragment or any(ord(c) <= 32 for c in url):
    raise SystemExit("Use a direct payload URL without credentials, a query string or a fragment.")
PY
ca=
if [[ $# == 5 ]]; then
    ca=$(realpath -e "$5")
    openssl x509 -in "$ca" -noout
    if grep -q 'PRIVATE KEY' "$ca"; then echo "Pass the public CA certificate only." >&2; exit 1; fi
fi
touch_deb=
if [[ -n ${ACE_NETBOOT_TOUCH_DEB:-} ]]; then
    touch_deb=$(realpath -e "$ACE_NETBOOT_TOUCH_DEB")
    printf '%s  %s\n' c4edf5b4f7877b5a72a78e9babd949f605065c168bf829a4ba653975c4f42d8b "$touch_deb" | sha256sum -c -
fi
scratch=$(mktemp -d)
image_tmp=$(mktemp "$(dirname "$out")/.ace-netboot.XXXXXXXX")
cleanup() {
    rm -f -- "$image_tmp"
    for dir in root lower medium; do
        if mountpoint -q "$scratch/$dir"; then umount "$scratch/$dir" || return; fi
    done
    rm -rf -- "$scratch"
}
trap cleanup EXIT
cd "$scratch"
mkdir medium lower upper overlay-work root
mount -t iso9660 -o loop,ro,nosuid,nodev,noexec "$iso" medium
payload_path=medium/live/filesystem.squashfs
printf '%s  %s\n' "$digest" "$payload_path" | sha256sum -c -
bytes=$(stat -c %s "$payload_path")
if mount -t squashfs -o loop,ro "$payload_path" lower; then
    mount -t overlay -o lowerdir=lower,upperdir=upper,workdir=overlay-work overlay root
elif command -v squashfuse_ll >/dev/null; then
    squashfuse_ll -o ro "$payload_path" lower
    mount -t overlay -o lowerdir=lower,upperdir=upper,workdir=overlay-work overlay root
else
    # Some host kernels cannot mount the release's Zstandard-compressed SquashFS.
    unsquashfs -processors 2 -no-progress -d root "$payload_path"
fi
kernels=(root/boot/vmlinuz-*)
[[ ${#kernels[@]} == 1 && -f ${kernels[0]} ]]
release=$(basename "${kernels[0]}")
release=${release#vmlinuz-}
cp "medium/live/vmlinuz-$release" kernel
cmp kernel "root/boot/vmlinuz-$release"
install -d root/etc/ace-netboot root/usr/lib/ace-netboot root/etc/initramfs-tools/hooks
printf '%s\n%s\n%s\n' "$url" "$digest" "$bytes" >root/etc/ace-netboot/release
# This UTC timestamp is a lower bound for machines with a stale RTC.
build_epoch=$(date -u +%s)
printf '%s\n' "$build_epoch" >root/etc/ace-netboot/build-epoch
if [[ -n "$ca" ]]; then
    install -m644 "$ca" root/etc/ace-netboot/ca.crt
    openssl verify -attime "$build_epoch" -partial_chain -CAfile "$ca" "$ca"
    fingerprint=$(openssl x509 -in "$ca" -noout -fingerprint -sha256)
    expiry=$(openssl x509 -in "$ca" -noout -enddate)
    printf 'SHA-256 fingerprint: %s\nValid until (UTC): %s\n' "${fingerprint#*=}" "${expiry#*=}" >root/etc/ace-netboot/ca-info
fi
install -m644 "$repo/scripts/netboot/firmware-key.pem" root/etc/ace-netboot/firmware-key.pem
for file in ace-netboot 9999-ace-netboot ace-firmware prepare-initramfs; do
    install -m755 "$repo/scripts/netboot/$file" "root/usr/lib/ace-netboot/$file"
done
if [[ -n ${ACE_NETBOOT_EXITRD_BUSYBOX:-} ]]; then
    install -Dm755 "$ACE_NETBOOT_EXITRD_BUSYBOX" root/usr/lib/ace-netboot/exitrd/busybox
fi
install -Dm755 "$repo/scripts/netboot/stage-exitrd" root/usr/lib/ace-netboot/exitrd/stage
install -m755 "$repo/scripts/netboot/exitrd-shutdown" root/usr/lib/ace-netboot/exitrd/shutdown
install -m755 "$repo/scripts/netboot/live-core-hook" root/etc/initramfs-tools/hooks/ace-live-core
install -m755 "$repo/scripts/netboot/hook" root/etc/initramfs-tools/hooks/ace-netboot
if [[ -n "$touch_deb" ]]; then
    dpkg-deb -x "$touch_deb" touch-pkg
    install -m755 touch-pkg/usr/bin/buffyboard root/usr/bin/buffyboard
    install -Dm644 touch-pkg/usr/share/doc/buffyboard/copyright root/usr/share/doc/buffyboard/copyright
    install -m755 "$repo/scripts/netboot/ace-touch" root/usr/lib/ace-netboot/ace-touch
    install -m755 "$repo/scripts/netboot/touch-hook" root/etc/initramfs-tools/hooks/ace-touch
fi
cp -L --remove-destination /etc/resolv.conf root/etc/resolv.conf
chroot root /usr/lib/ace-netboot/prepare-initramfs "$release"
headers=$(LC_ALL=C readelf --file-header --program-headers root/usr/lib/ace-netboot/exitrd/busybox)
if [[ "$headers" != *'Advanced Micro Devices X86-64'* || "$headers" == *INTERP* ]]; then
    echo 'Ace Mini shutdown requires an x86-64 BusyBox without an ELF interpreter.' >&2
    exit 2
fi
mkdir -p efi
mcopy -i medium/boot/grub/efi.img ::/EFI/BOOT/BOOTX64.EFI efi/BOOTX64.EFI
mcopy -i medium/boot/grub/efi.img ::/EFI/BOOT/GRUBX64.EFI efi/GRUBX64.EFI
cat >grub.cfg <<'GRUB'
set default=0
set timeout=3
menuentry 'Start Ace OS over Wi-Fi' {
    linux /boot/vmlinuz boot=live components netboot=ace ace.session=full live-config.username=ace live-config.hostname=ace-os console=ttyS0,115200 console=tty0 quiet loglevel=3 systemd.ssh_auto=no
    initrd /boot/netboot.img
}
menuentry 'Start Ace OS over Ethernet' {
    linux /boot/vmlinuz boot=live components netboot=ace ace.netboot.transport=ethernet ace.session=full live-config.username=ace live-config.hostname=ace-os console=ttyS0,115200 console=tty0 quiet loglevel=3 systemd.ssh_auto=no
    initrd /boot/netboot.img
}
GRUB
grub-script-check grub.cfg
payload=$(du -cb kernel root/boot/ace-network.initrd efi/*.EFI grub.cfg | tail -1 | cut -f1)
# FAT32 needs at least 65,525 clusters. Add FAT tables, directories and alignment.
mib=$(( (payload + payload / 32 + 2097151) / 1048576 ))
if (( mib < 36 )); then mib=36; fi
truncate -s "$(( (mib+2)*1048576 ))" "$image_tmp"
printf 'label: gpt\nunit: sectors\n\nstart=2048, size=%s, type=U, name="Ace network boot"\n' "$((mib*2048))" | sfdisk "$image_tmp"
fat="$image_tmp@@1048576"
mformat -i "$fat" -T "$((mib*2048))" -F -c 1 -v ACEBOOT ::
mmd -i "$fat" ::/EFI ::/EFI/BOOT ::/boot ::/boot/grub
mcopy -i "$fat" efi/*.EFI ::/EFI/BOOT/
mcopy -i "$fat" grub.cfg ::/boot/grub/grub.cfg
mcopy -i "$fat" kernel ::/boot/vmlinuz
mcopy -i "$fat" root/boot/ace-network.initrd ::/boot/netboot.img
python3 "$repo/scripts/flipper-image.py" inspect "$image_tmp"
ln -T "$image_tmp" "$out"
sha256sum "$out"
