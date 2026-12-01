#!/bin/bash
# Prepare the copied Debian root and the removable UEFI boot path for the VM fixture.
set -euo pipefail
[[ $# == 6 ]]
target=$1
live=$2
brand=$3
root_uuid=$4
esp_uuid=$5
efi=$6
install -d "$target/boot/grub" "$target/boot/efi" "$target/etc/ace-os" "$(dirname "$efi")"
install -m644 "$live"/vmlinuz-* "$target/boot/ace-vmlinuz"
install -m644 "$live"/initrd.img-* "$target/boot/ace-initrd.img"
install -m644 "$brand"/{ace-theme.txt,ace.pf2,ace.png} "$target/boot/grub/"
touch "$target/etc/ace-os/installed-vm"
printf 'ace-os\n' >"$target/etc/hostname"
printf '127.0.0.1 localhost\n127.0.1.1 ace-os\n::1 localhost ip6-localhost\n' >"$target/etc/hosts"
chroot "$target" useradd --create-home --user-group --shell /bin/bash \
    --groups audio,video,input,render,netdev ace
systemctl --root="$target" mask ssh.service ssh.socket
rm -f "$target/etc/fstab"
cat >"$target/etc/fstab" <<EOF
UUID=$root_uuid / ext4 defaults 0 1
UUID=$esp_uuid /boot/efi vfat umask=0077 0 2
EOF
if [[ ! -f "$target/opt/ace-os/ace-session.sh" ]]; then
    cat >"$target/etc/xdg/openbox/autostart" <<'EOF'
if [ -f "$HOME/.config/ace-os/layout" ]; then
    python3 /opt/ace-os/shell.py &
else
    python3 /opt/ace-os/setup.py &
fi
EOF
fi
splash=
if [[ -f "$target/usr/bin/plymouth" ]]; then
    splash='splash plymouth.ignore-serial-consoles'
fi
cat >"$target/boot/grub/grub.cfg" <<EOF
insmod part_gpt
insmod ext2
search --no-floppy --fs-uuid --set=root $root_uuid
insmod all_video
insmod gfxterm
insmod gfxmenu
insmod png
loadfont /boot/grub/ace.pf2
set gfxmode=800x600,auto
terminal_output gfxterm
set theme=/boot/grub/ace-theme.txt
export theme
set timeout=4
menuentry "Ace AIO OS" {
    linux /boot/ace-vmlinuz root=UUID=$root_uuid rw quiet $splash loglevel=3 systemd.ssh_auto=no console=ttyS0,115200 console=tty0
    initrd /boot/ace-initrd.img
}
EOF
grub-mkstandalone -O x86_64-efi -o "$efi" "boot/grub/grub.cfg=$target/boot/grub/grub.cfg"
