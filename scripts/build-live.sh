#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
build=${ACE_BUILD_DIR:-"$HOME/ace-os-build"}
mkdir -p "$build"
cd "$build"
if [ -e config ] || [ -e chroot ]; then echo "Build directory already exists; move it aside before starting: $build" >&2; exit 1; fi
snapshot=https://snapshot.debian.org/archive/debian/20261130T000000Z
lb config --mode debian --distribution trixie --architectures amd64 --binary-image iso-hybrid --bootloaders grub-efi --archive-areas 'main contrib non-free non-free-firmware' --mirror-bootstrap "$snapshot" --mirror-chroot "$snapshot" --mirror-binary "$snapshot" --security false --updates false --apt-recommends false --bootappend-live 'boot=live components live-config.username=ace live-config.hostname=ace-os console=ttyS0,115200 console=tty0' --debian-installer false
mkdir -p config/package-lists config/includes.chroot/etc/lightdm/lightdm.conf.d config/includes.chroot/etc/skel config/includes.chroot/opt/ace-os
cat >config/package-lists/ace.list.chroot <<'EOF'
linux-image-amd64
ntfs-3g
btm
ripgrep
jq
gh
tmux
curl
less
nano
live-boot
live-config
user-setup
systemd-sysv
lightdm
xorg
wmctrl
x11-utils
x11-xserver-utils
openbox
picom
python3-tk
python3-pil.imagetk
python3-venv
xterm
network-manager
wpasupplicant
systemd-timesyncd
python3-dbus
polkitd
openssh-server
EOF
cat >config/includes.chroot/etc/lightdm/lightdm.conf.d/50-ace.conf <<'EOF'
[Seat:*]
autologin-user=ace
autologin-user-timeout=0
user-session=openbox
EOF
mkdir -p config/includes.chroot/etc/xdg/openbox
install -m755 "$repo/scripts/ace-openbox-autostart.sh" config/includes.chroot/etc/xdg/openbox/autostart
root=config/includes.chroot
bash "$repo/scripts/install-greeter-style.sh" "$root"
install -Dm644 "$repo/scripts/55-ace-network.rules" "$root/usr/share/polkit-1/rules.d/55-ace-network.rules"
sh "$repo/prototype/ace-info" --login-banner >"$root/etc/issue"
install -m644 "$repo"/prototype/{shell,setup,ace-gaming}.py "$root/opt/ace-os/"
install -m644 "$repo/scripts/ace-session.sh" "$root/opt/ace-os/"
install -d "$root/opt/ace-os/desktop" "$root/opt/ace-os/brand" "$root/usr/local/share/fonts/ace-os"
install -m644 "$repo"/prototype/desktop/*.py "$root/opt/ace-os/desktop/"
install -m644 "$repo"/prototype/desktop/browser-graphics.html "$root/opt/ace-os/desktop/"
install -m644 "$repo/prototype/brand/logo.png" "$root/opt/ace-os/brand/"
install -m644 "$repo"/prototype/brand/*.ttf "$root/usr/local/share/fonts/ace-os/"
install -Dm755 "$repo/prototype/ace-system-monitor" "$root/usr/bin/ace-system-monitor"
install -Dm755 "$repo/prototype/python_packages.py" "$root/opt/ace-os/python_packages.py"
ln -sfn ../../opt/ace-os/python_packages.py "$root/usr/bin/ace-pip"
install -Dm755 "$repo/prototype/ace_mcp.py" "$root/opt/ace-os/ace_mcp.py"
ln -sfn ../../opt/ace-os/ace_mcp.py "$root/usr/bin/ace-mcp"
install -Dm644 "$repo/prototype/brand/openbox-themerc" "$root/usr/share/themes/Ace/openbox-3/themerc"
install -m644 "$repo"/prototype/brand/openbox-buttons/*.xbm "$root/usr/share/themes/Ace/openbox-3/"
install -d "$root/etc/ace-os"
git -C "$repo" rev-parse --verify HEAD >"$root/etc/ace-os/build-revision" 2>/dev/null || :
mkdir -p config/hooks/live
cp "$repo/scripts/0900-ace-manifest.chroot" config/hooks/live/0900-ace-manifest.hook.chroot
chmod +x config/hooks/live/0900-ace-manifest.hook.chroot
lb build
sha256sum ./*.iso | tee SHA256SUMS
