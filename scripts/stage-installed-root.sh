#!/bin/bash
# Prepare the copied Debian root and the removable UEFI boot path for the VM fixture.
set -euo pipefail
[[ $# == 6 || $# == 7 ]]
target=$1
live=$2
brand=$3
root_uuid=$4
esp_uuid=$5
efi=$6
profile=${7:-full}
[[ "$profile" == console || "$profile" == light || "$profile" == full ]]
install -d "$target/boot/grub" "$target/boot/efi" "$target/etc/ace-os" "$(dirname "$efi")"
account=${ACE_INSTALL_ACCOUNT:-ace}
physical=${ACE_INSTALL_IDENTITY:-}
if [[ -n "$physical" ]]; then
    kernels=("$target"/boot/vmlinuz-*)
    [[ ${#kernels[@]} == 1 && -s ${kernels[0]} ]]
    kernel=${kernels[0]##*/vmlinuz-}
    [[ -d "$target/lib/modules/$kernel" ]]
    # Build against the installed system, independent of the installer USB and its network.
    install -d "$target/etc/initramfs-tools/conf.d"
    printf 'MODULES=most\n' >"$target/etc/initramfs-tools/conf.d/ace-storage"
    printf 'RESUME=none\n' >"$target/etc/initramfs-tools/conf.d/resume"
    unshare --mount --propagation private bash -eu -c '
        t=$1
        for fs in dev proc sys; do mount --rbind "/$fs" "$t/$fs"; done
        chroot "$t" depmod "$2"
        chroot "$t" mkinitramfs -o "/boot/initrd.img-$2" "$2"
    ' _ "$target" "$kernel"
elif [[ "$profile" == console ]]; then
    install -m644 "$target"/boot/vmlinuz-* "$target/boot/ace-vmlinuz"
    install -m644 "$target"/boot/initrd.img-* "$target/boot/ace-initrd.img"
else
    install -m644 "$live"/vmlinuz-* "$target/boot/ace-vmlinuz"
    install -m644 "$live"/initrd.img-* "$target/boot/ace-initrd.img"
fi
if [[ -z "$physical" ]]; then install -m644 "$brand"/{ace-theme.txt,ace.pf2,ace.png} "$target/boot/grub/"; fi
touch "$target/etc/ace-os/installed-vm"
printf 'ace-os\n' >"$target/etc/hostname"
printf '127.0.0.1 localhost\n127.0.1.1 ace-os\n::1 localhost ip6-localhost\n' >"$target/etc/hosts"
groups=
if [[ "$profile" != console ]]; then
    groups=audio,video,input,render,netdev
fi
if [[ -n "$physical" ]]; then
    if [[ -f "$target/usr/lib/systemd/system/NetworkManager.service" ]]; then
        [[ $profile != console ]] || groups=netdev
        systemctl --root="$target" enable NetworkManager.service
    fi
    groups=${groups:+$groups,}sudo
    bash "$(dirname "$0")/provision-local-user.sh" "$target" "$account" "$groups" password
    touch "$target/etc/ace-os/installed"
    rm -f "$target"/etc/lightdm/lightdm.conf.d/50-ace.conf
    if [[ "$profile" != console ]]; then
        printf '[Seat:*]\nuser-session=openbox\n' >"$target/etc/lightdm/lightdm.conf.d/50-ace.conf"
    fi
    : >"$target/etc/machine-id"
else
    bash "$(dirname "$0")/provision-local-user.sh" "$target" ace "$groups"
fi
systemctl --root="$target" mask ssh.service ssh.socket
printf '%s\n' "$profile" >"$target/etc/ace-os/install-profile"
terminal_source="$(dirname "$0")"
if [[ ! -f "$terminal_source/ace-info" ]]; then
    terminal_source="$terminal_source/../prototype"
fi
install -Dm755 "$terminal_source/ace-info" "$target/usr/bin/ace-info"
sh "$terminal_source/ace-info" --login-banner "$profile" >"$target/etc/issue"
install -Dm755 "$terminal_source/python_packages.py" "$target/opt/ace-os/python_packages.py"
ln -sfn ../../opt/ace-os/python_packages.py "$target/usr/bin/ace-pip"
if [[ -f "$terminal_source/ace_mcp.py" ]]; then
    install -Dm755 "$terminal_source/ace_mcp.py" "$target/opt/ace-os/ace_mcp.py"
    ln -sfn ../../opt/ace-os/ace_mcp.py "$target/usr/bin/ace-mcp"
fi
install -Dm644 "$terminal_source/ace-terminal.sh" "$target/etc/profile.d/ace-terminal.sh"
if ! grep -Fq '/etc/profile.d/ace-terminal.sh' "$target/etc/bash.bashrc"; then
    printf '\n%s\n' '. /etc/profile.d/ace-terminal.sh' >>"$target/etc/bash.bashrc"
fi
if [[ "$profile" == console ]]; then
    systemctl --root="$target" set-default multi-user.target
    if [[ -f "$target/etc/update-motd.d/10-uname" ]]; then
        chmod -x "$target/etc/update-motd.d/10-uname"
    fi
    : >"$target/etc/motd"
    if [[ -z "$physical" ]]; then
    install -d "$target/etc/systemd/system/getty@tty1.service.d"
    cat >"$target/etc/systemd/system/getty@tty1.service.d/ace-vm.conf" <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin ace --noclear %I $TERM
EOF
    fi
elif [[ "$profile" == light || -n "$physical" ]]; then
    layout=Desktop
    [[ $profile != light ]] || layout=Lightweight
    chroot "$target" runuser -u "$account" -- mkdir -p "/home/$account/.config/ace-os"
    printf '%s\n' "$layout" | chroot "$target" runuser -u "$account" -- tee "/home/$account/.config/ace-os/layout" >/dev/null
fi
if [[ "$profile" != console ]]; then
    systemctl --root="$target" enable getty@tty3.service
fi
# Live images use a pinned snapshot for reproducible builds. Installed guests receive
# the signed Debian stable and security indexes for the release they were built on.
install -d "$target/etc/apt/sources.list.d"
: >"$target/etc/apt/sources.list"
cat >"$target/etc/apt/sources.list.d/debian.sources" <<'EOF'
Types: deb
URIs: https://deb.debian.org/debian
Suites: trixie trixie-updates
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb
URIs: https://security.debian.org/debian-security
Suites: trixie-security
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF
rm -f "$target/etc/fstab"
cat >"$target/etc/fstab" <<EOF
UUID=$root_uuid / ext4 defaults 0 1
UUID=$esp_uuid /boot/efi vfat umask=0077 0 2
EOF
if [[ "$profile" != console && ! -f "$target/opt/ace-os/ace-session.sh" ]]; then
    cat >"$target/etc/xdg/openbox/autostart" <<'EOF'
if [ -f "$HOME/.config/ace-os/layout" ]; then
    python3 /opt/ace-os/shell.py &
else
    python3 /opt/ace-os/setup.py &
fi
EOF
fi
splash=
if [[ "$profile" != console && -f "$target/usr/bin/plymouth" ]]; then
    splash='splash plymouth.ignore-serial-consoles'
fi
if [[ -n "$physical" ]]; then
    esp=$(dirname "$(dirname "$(dirname "$efi")")")
    install -Dm644 /opt/ace-os/install-efi/shimx64.efi "$efi"
    install -m644 /opt/ace-os/install-efi/grubx64.efi "$(dirname "$efi")/grubx64.efi"
    # Debian's signed media GRUB probes /.disk/info and /boot/grub; the installed
    # variant probes EFI/debian. Both hand off to the same UUID-pinned root.
    install -d "$esp/.disk"
    printf 'Ace OS installed boot partition\n' >"$esp/.disk/info"
    for location in "$esp/EFI/BOOT" "$esp/EFI/debian" "$esp/boot/grub"; do
        install -d "$location"
        printf 'search --no-floppy --fs-uuid --set=root %s\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' "$root_uuid" >"$location/grub.cfg"
    done
    cat >"$target/boot/grub/grub.cfg" <<EOF
search --no-floppy --fs-uuid --set=root $root_uuid
set timeout=3
menuentry 'Ace AIO OS' {
    linux /vmlinuz root=UUID=$root_uuid rw quiet $splash console=ttyS0,115200 console=tty0
    initrd /initrd.img
}
EOF
    ln -sfn "boot/vmlinuz-$kernel" "$target/vmlinuz"
    ln -sfn "boot/initrd.img-$kernel" "$target/initrd.img"
    exit 0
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
