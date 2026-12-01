#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(realpath -e "$1")
iso=$(realpath -m "$2")
[[ ! -e "$iso" ]]
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
xorriso -osirrox on -indev "$base" -extract /live/filesystem.squashfs base.sqfs \
    -extract /sha256sum.txt manifest -extract /boot/grub/grub.cfg grub.cfg
unsquashfs -processors 8 -d root base.sqfs
kernel=(root/boot/vmlinuz-*)
[[ -f "$kernel" ]]
release=$(basename "$kernel")
release=${release#vmlinuz-}
install -d root/usr/share/plymouth/themes/ace root/etc/initramfs-tools/conf.d
theme=root/usr/share/plymouth/themes/ace
bash "$repo/scripts/ace-splash-assets.sh" "$theme"
cp -L /etc/resolv.conf root/etc/resolv.conf
printf '#!/bin/sh\nexit 101\n' >root/usr/sbin/policy-rc.d
chmod 755 root/usr/sbin/policy-rc.d
chroot root apt-get -o Acquire::Check-Valid-Until=false update
chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install plymouth plymouth-themes zstd
chroot root plymouth-set-default-theme ace
printf '\nvirtio_gpu\nbochs\n' >>root/etc/initramfs-tools/modules
mkdir -p live boot/grub
chroot root mkinitramfs -o "/boot/initrd.img-$release" "$release"
mv "root/boot/initrd.img-$release" "live/initrd.img-$release"
rm -f root/usr/sbin/policy-rc.d
: >root/etc/resolv.conf
chroot root apt-get clean
sed -E 's/quiet( splash)? loglevel=3/quiet splash loglevel=3 systemd.show_status=auto systemd.ssh_auto=no plymouth.ignore-serial-consoles/g' grub.cfg >boot/grub/grub.cfg
grub-script-check boot/grub/grub.cfg
mksquashfs root live/filesystem.squashfs -comp zstd -Xcompression-level 5 -processors 8 -no-progress
grep -vE '(live/filesystem\.squashfs|live/initrd\.img-[^ ]+|boot/grub/grub.cfg)$' manifest >checksums
sha256sum ./live/filesystem.squashfs "./live/initrd.img-$release" ./boot/grub/grub.cfg >>checksums
xorriso -indev "$base" -outdev "$iso" -boot_image any replay \
    -map live/filesystem.squashfs /live/filesystem.squashfs \
    -map "live/initrd.img-$release" "/live/initrd.img-$release" \
    -map boot/grub/grub.cfg /boot/grub/grub.cfg -map checksums /sha256sum.txt -commit
sha256sum "$iso"
