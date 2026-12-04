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
install -d root/etc/ace-os
git -C "$repo" rev-parse --verify HEAD >root/etc/ace-os/build-revision
sh "$repo/prototype/ace-info" --login-banner >root/etc/issue
# The installer can start the live desktop. Stage both entry points and their
# shared Python modules together when using an earlier intermediate ISO.
install -Dm644 "$repo/scripts/70-ace-type-cover.conf" root/etc/X11/xorg.conf.d/70-ace-type-cover.conf
install -d root/opt/ace-os/desktop
install -m644 "$repo"/prototype/{installer,installer_backend,install_keyboard,install_profiles,setup,shell}.py root/opt/ace-os/
install -m644 "$repo"/prototype/desktop/{*.py,browser-graphics.html} root/opt/ace-os/desktop/
bash "$repo/scripts/install-greeter-style.sh" root
install -m644 "$repo"/scripts/{stage-installed-root,provision-local-user,install-to-vm-target,install-to-uefi-target,package-installed-module}.sh root/opt/ace-os/
install -m644 "$repo/scripts/physical_targets.py" root/opt/ace-os/
install -m644 "$repo/prototype/"{ace-info,ace-terminal.sh,ace-gaming.py} root/opt/ace-os/
install -Dm755 "$repo/prototype/ace-info" root/usr/bin/ace-info
install -Dm755 "$repo/prototype/ace-terminal-gui" root/usr/bin/ace-terminal
install -Dm755 "$repo/prototype/python_packages.py" root/opt/ace-os/python_packages.py
ln -sfn ../../opt/ace-os/python_packages.py root/usr/bin/ace-pip
install -Dm755 "$repo/prototype/ace_mcp.py" root/opt/ace-os/ace_mcp.py
ln -sfn ../../opt/ace-os/ace_mcp.py root/usr/bin/ace-mcp
install -Dm644 "$repo/prototype/ace-terminal.sh" root/etc/profile.d/ace-terminal.sh
if ! grep -Fq '/etc/profile.d/ace-terminal.sh' root/etc/bash.bashrc; then
    printf '\n%s\n' '. /etc/profile.d/ace-terminal.sh' >>root/etc/bash.bashrc
fi
cp -L /etc/resolv.conf root/etc/resolv.conf
printf '#!/bin/sh\nexit 101\n' >root/usr/sbin/policy-rc.d
chmod 755 root/usr/sbin/policy-rc.d
chroot root apt-get -o Acquire::Check-Valid-Until=false update
chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install \
    gdisk dosfstools squashfs-tools grub-common grub-efi-amd64-bin grub-efi-amd64-signed shim-signed efibootmgr sudo systemd-timesyncd \
    python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-vte-2.91
# Extract only the shutdown binary so the installed BusyBox is untouched.
exitrd_download=$(mktemp -d "$PWD/root/tmp/ace-exitrd.XXXXXXXX")
chmod 755 "$exitrd_download"
chroot root /bin/sh -ec 'cd "$1"; apt-get download busybox-static' sh "${exitrd_download#"$PWD/root"}"
deb=( "$exitrd_download"/busybox-static_*.deb )
[[ ${#deb[@]} -eq 1 && -f ${deb[0]} ]]
dpkg-deb -x "${deb[0]}" exitrd-tools
busybox=exitrd-tools/usr/bin/busybox
[[ -x "$busybox" ]] || busybox=exitrd-tools/bin/busybox
test -x "$busybox"
bash "$repo/scripts/install-iso-exitrd.sh" root "$busybox"
rm -f -- "${deb[0]}"
rmdir "$exitrd_download"
install -Dm644 root/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed root/opt/ace-os/install-efi/grubx64.efi
shim=root/usr/lib/shim/shimx64.efi.signed.latest
[[ -s $shim ]] || shim=root/usr/lib/shim/shimx64.efi.signed
install -Dm644 "$shim" root/opt/ace-os/install-efi/shimx64.efi
mkdir -p install
if [[ -x root/usr/games/steam || -x root/usr/bin/steam ]]; then
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install libva-drm2:amd64
    touch install/steam-component
fi
bash "$repo/scripts/build-console-payload.sh" install/console.squashfs \
    root/usr/share/keyrings/debian-archive-keyring.gpg install/profile-sizes
bash "$repo/scripts/bundle-install-apps.sh" root install/apps
mv install root/opt/ace-os/install
bash "$repo/scripts/install-live-iga.sh" root root/opt/ace-os/install/apps/iga
chroot root apt-get clean
rm -f root/usr/sbin/policy-rc.d
: >root/etc/resolv.conf
if ! grep -q 'ace.install=1' root/etc/xdg/openbox/autostart; then
    sed -i '1i\if grep -qw "ace.install=1" /proc/cmdline; then\n    python3 /opt/ace-os/installer.py \&\n    exit 0\nfi' root/etc/xdg/openbox/autostart
fi
cat >root/etc/systemd/system/ace-installer.socket <<'EOF'
[Unit]
Description=Ace live installer request socket
ConditionKernelCommandLine=boot=live
ConditionPathExists=!/etc/ace-os/installed-vm
[Socket]
ListenStream=/run/ace-installer.sock
SocketMode=0666
Accept=yes
MaxConnections=2
[Install]
WantedBy=sockets.target
EOF
cat >root/etc/systemd/system/ace-installer@.service <<'EOF'
[Service]
ExecStartPre=-/sbin/modprobe qemu_fw_cfg
ExecStart=/usr/bin/flock /run/ace-installer.lock /usr/bin/python3 /opt/ace-os/installer_backend.py
StandardInput=socket
StandardOutput=socket
StandardError=journal
EOF
ln -sf ../ace-installer.socket root/etc/systemd/system/sockets.target.wants/ace-installer.socket
if [[ -f root/etc/systemd/system/ace-recovery.socket ]]; then
    sed -i 's/^ConditionKernelCommandLine=ace.recovery=1$/ConditionKernelCommandLine=|ace.recovery=1\nConditionKernelCommandLine=|boot=live/' root/etc/systemd/system/ace-recovery.socket
fi
mkdir -p live boot/grub
python3 - <<'PY'
import re
from pathlib import Path
text = Path("grub.cfg").read_text()
assert "ace.install=1" not in text, "Install entry already exists"
normal = re.search(r'^menuentry "Live - full desktop".*?^}', text, re.M | re.S)
recovery = re.search(r'^menuentry "Recovery - back up (?:Windows )?files"', text, re.M)
assert normal and recovery, "Expected live and recovery entries"
installer = normal[0].replace("Live - full desktop", "Install Ace to a drive").replace(
    " --hotkey=l", "").replace("boot=live components", "boot=live components ace.install=1")
Path("boot/grub/grub.cfg").write_text(text[:recovery.start()] + installer + "\n" + text[recovery.start():])
PY
bash "$repo/scripts/ace-grub-assets.sh" boot/grub
grub-script-check boot/grub/grub.cfg
grub-script-check boot/grub/theme.cfg
desktop_bytes=$(du -sb --exclude=root/opt/ace-os/install root | cut -f1)
printf 'light %s\nfull %s\n' "$desktop_bytes" "$desktop_bytes" >>root/opt/ace-os/install/profile-sizes
mksquashfs root live/filesystem.squashfs -comp zstd -Xcompression-level 5 -processors 8 -no-progress
# Use the same paths for the manifest and the ISO overlay. Other entries in
# /boot/grub belong to the base image and must remain in the manifest.
files=(live/filesystem.squashfs boot/grub/{grub.cfg,theme.cfg,ace-theme.txt,ace.pf2,ace.png})
awk 'NR == FNR {replaced[$0] = 1; next}
     {path = $2; sub(/^\*/, "", path); sub(/^\.\//, "", path)}
     !(path in replaced)' <(printf '%s\n' "${files[@]}") manifest >checksums
maps=()
for file in "${files[@]}"; do
    sha256sum "./$file" >>checksums
    maps+=(-map "$file" "/$file")
done
xorriso -indev "$base" -outdev "$iso" -boot_image any replay \
    "${maps[@]}" -map checksums /sha256sum.txt -commit
sha256sum "$iso"
