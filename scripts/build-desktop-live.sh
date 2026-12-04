#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(realpath "$1")
iso=$(realpath -m "$2")
[[ ! -e "$iso" ]]
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
xorriso -osirrox on -indev "$base" -extract /live/filesystem.squashfs base.sqfs -extract /sha256sum.txt manifest -extract /boot/grub/grub.cfg grub.cfg
unsquashfs -processors 8 -d root base.sqfs
systemctl --root=root enable getty@tty3.service
install -Dm755 "$repo/scripts/import-live-wifi.py" root/usr/lib/ace-os/import-live-wifi
install -Dm644 "$repo/scripts/ace-live-wifi.service" root/etc/systemd/system/ace-live-wifi.service
systemctl --root=root enable ace-live-wifi.service
install -m644 "$repo"/prototype/{shell,setup,ace-gaming}.py root/opt/ace-os/
install -Dm644 "$repo/scripts/70-ace-type-cover.conf" root/etc/X11/xorg.conf.d/70-ace-type-cover.conf
install -d root/opt/ace-os/desktop
install -m644 "$repo"/prototype/desktop/*.py root/opt/ace-os/desktop/
install -m644 "$repo"/prototype/desktop/browser-graphics.html root/opt/ace-os/desktop/
install -Dm755 "$repo/prototype/ace-system-monitor" root/usr/bin/ace-system-monitor
install -Dm755 "$repo/prototype/ace-info" root/usr/bin/ace-info
install -Dm755 "$repo/prototype/python_packages.py" root/opt/ace-os/python_packages.py
ln -sfn ../../opt/ace-os/python_packages.py root/usr/bin/ace-pip
install -Dm755 "$repo/prototype/ace_mcp.py" root/opt/ace-os/ace_mcp.py
ln -sfn ../../opt/ace-os/ace_mcp.py root/usr/bin/ace-mcp
install -Dm755 "$repo/prototype/ace-terminal-gui" root/usr/bin/ace-terminal
install -Dm644 "$repo/prototype/ace-terminal.sh" root/etc/profile.d/ace-terminal.sh
if ! grep -Fq '/etc/profile.d/ace-terminal.sh' root/etc/bash.bashrc; then
    printf '\n%s\n' '. /etc/profile.d/ace-terminal.sh' >>root/etc/bash.bashrc
fi
if [[ -f root/opt/ace-os/recovery.py ]]; then
    install -m755 "$repo"/prototype/{quick_tools,recovery,recovery_backend}.py root/opt/ace-os/
fi
if [[ -f root/opt/ace-os/installer.py ]]; then
    install -m644 "$repo"/prototype/{installer,installer_backend,install_keyboard,install_profiles}.py root/opt/ace-os/
    install -m644 "$repo"/scripts/{install-to-vm-target,install-to-uefi-target,stage-installed-root,provision-local-user,package-installed-module}.sh root/opt/ace-os/
    install -m644 "$repo/scripts/physical_targets.py" root/opt/ace-os/
    install -m644 "$repo/prototype/ace-info" root/opt/ace-os/
fi
install -m644 "$repo/scripts/ace-session.sh" root/opt/ace-os/
install -m755 "$repo/scripts/ace-openbox-autostart.sh" root/etc/xdg/openbox/autostart
if ! grep -q 'class="AceWorkspace"' root/etc/xdg/openbox/rc.xml; then
    sed -i '/^[[:space:]]*<applications>[[:space:]]*$/a\    <application class="AceWorkspace"><decor>no</decor><skip_taskbar>yes</skip_taskbar><skip_pager>yes</skip_pager></application>' root/etc/xdg/openbox/rc.xml
fi
install -Dm644 "$repo/prototype/brand/openbox-themerc" root/usr/share/themes/Ace/openbox-3/themerc
install -m644 "$repo"/prototype/brand/openbox-buttons/*.xbm root/usr/share/themes/Ace/openbox-3/
sed -i '/<theme>/,/<\/theme>/s@<name>[^<]*</name>@<name>Ace</name>@' root/etc/xdg/openbox/rc.xml
sed -i '\|/var/lib/openbox/debian-menu.xml|d' root/etc/xdg/openbox/rc.xml
# The desktop and lightweight launcher share the native graphics stack.
# Only the optional gaming build needs the extra i386 driver.
install -Dm644 "$repo/scripts/55-ace-network.rules" root/usr/share/polkit-1/rules.d/55-ace-network.rules
desktop_packages=(xcape xinput x11-xkb-utils xkb-data network-manager wpasupplicant systemd-timesyncd python3-dbus polkitd python3-venv python3-pil.imagetk mesa-vulkan-drivers mesa-utils vulkan-tools wmctrl x11-utils x11-xserver-utils)
if [[ ! -x root/usr/bin/picom || ! -x root/usr/bin/gh ]] ||
   [[ $(chroot root dpkg-query -W -f '${Status}\n' "${desktop_packages[@]}" 2>/dev/null |
        grep -cx 'install ok installed') != ${#desktop_packages[@]} ]]; then
    cp -L /etc/resolv.conf root/etc/resolv.conf
    chroot root apt-get -o Acquire::Check-Valid-Until=false update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install picom gh "${desktop_packages[@]}"
    chroot root apt-get clean
    : >root/etc/resolv.conf
fi
if [[ ${ACE_AUDIO:-0} == 1 ]]; then
    cp -L /etc/resolv.conf root/etc/resolv.conf
    printf '#!/bin/sh\nexit 101\n' >root/usr/sbin/policy-rc.d
    chmod 755 root/usr/sbin/policy-rc.d
    chroot root apt-get -o Acquire::Check-Valid-Until=false update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install \
        pipewire-audio pulseaudio-utils
    chroot root apt-get clean
    rm -f root/usr/sbin/policy-rc.d
    : >root/etc/resolv.conf
fi
if [[ ${ACE_GAMING:-0} == 1 ]]; then
    # Keep the package transaction confined to the image filesystem.
    cp -L /etc/resolv.conf root/etc/resolv.conf
    printf '#!/bin/sh\nexit 101\n' >root/usr/sbin/policy-rc.d
    chmod 755 root/usr/sbin/policy-rc.d
    printf '%s\n' 'deb https://snapshot.debian.org/archive/debian/20261130T000000Z trixie main contrib non-free non-free-firmware' >root/etc/apt/sources.list
    chroot root dpkg --add-architecture i386
    chroot root apt-get -o Acquire::Check-Valid-Until=false update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install \
        steam-installer steam-libs-i386:i386 libva-drm2:amd64 \
        mesa-vulkan-drivers:i386
    chroot root apt-get clean
    chroot root dpkg-query -W >root/opt/ace-os/gaming-packages.tsv
    rm -f root/usr/sbin/policy-rc.d
    : >root/etc/resolv.conf
fi
if [[ ${ACE_WINDOW_TOOLS:-0} == 1 ]]; then
    cp -L /etc/resolv.conf root/etc/resolv.conf
    chroot root apt-get -o Acquire::Check-Valid-Until=false update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install wmctrl x11-utils python3-xdg
    chroot root apt-get clean
    : >root/etc/resolv.conf
fi
if [[ ${ACE_SESSION_TOOLS:-0} == 1 ]]; then
    cp -L /etc/resolv.conf root/etc/resolv.conf
    printf '#!/bin/sh\nexit 101\n' >root/usr/sbin/policy-rc.d
    chmod 755 root/usr/sbin/policy-rc.d
    chroot root apt-get -o Acquire::Check-Valid-Until=false update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install polkitd libglib2.0-bin
    chroot root apt-get clean
    rm -f root/usr/sbin/policy-rc.d
    : >root/etc/resolv.conf
fi
if [[ -n ${ACE_STEAM_DISK_UUID:-} ]]; then
    [[ "$ACE_STEAM_DISK_UUID" =~ ^[a-f0-9-]{36}$ ]]
    install -d root/var/lib/ace-steam
    printf '\nUUID=%s /var/lib/ace-steam ext4 nofail,nodev,nosuid,x-systemd.automount,x-systemd.device-timeout=4s 0 0\n' \
        "$ACE_STEAM_DISK_UUID" >>root/etc/fstab
fi
if ! chroot root dpkg-query -s gir1.2-vte-2.91 >/dev/null 2>&1; then
    cp -L /etc/resolv.conf root/etc/resolv.conf
    chroot root apt-get -o APT::Update::Error-Mode=any update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install \
        python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-vte-2.91
    chroot root apt-get clean
    : >root/etc/resolv.conf
fi
if [[ ! -x root/usr/bin/ffmpeg ]]; then
    cp -L /etc/resolv.conf root/etc/resolv.conf
    chroot root apt-get -o APT::Update::Error-Mode=any update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install ffmpeg
    chroot root apt-get clean
    : >root/etc/resolv.conf
fi
if [[ ! -x root/usr/bin/pdftoppm ]]; then
    cp -L /etc/resolv.conf root/etc/resolv.conf
    chroot root apt-get -o APT::Update::Error-Mode=any update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install poppler-utils
    chroot root apt-get clean
    : >root/etc/resolv.conf
fi
if [[ ${ACE_STORE:-0} == 1 ]]; then
    install -Dm644 "$repo/prototype/store-appstream.conf" root/etc/apt/apt.conf.d/90ace-store-appstream
    cp -L /etc/resolv.conf root/etc/resolv.conf
    chroot root apt-get -o APT::Update::Error-Mode=any update
    chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install python3-yaml
    chroot root apt-get clean
    : >root/etc/resolv.conf
    cat >root/etc/systemd/system/ace-store.socket <<'EOF'
[Unit]
Description=Ace Store package request socket
ConditionKernelCommandLine=|persistence-label=ACE_DESKTOP_RW
ConditionPathExists=|/etc/ace-os/installed-vm
[Socket]
ListenStream=/run/ace-store.sock
SocketMode=0666
Accept=yes
MaxConnections=4
[Install]
WantedBy=sockets.target
EOF
    cat >root/etc/systemd/system/ace-store@.service <<'EOF'
[Service]
WorkingDirectory=/opt/ace-os
ExecStart=/usr/bin/flock /run/ace-store.lock /usr/bin/python3 -m desktop.store_backend
StandardInput=socket
StandardOutput=socket
StandardError=journal
EOF
    ln -sf ../ace-store.socket root/etc/systemd/system/sockets.target.wants/ace-store.socket
fi
store_unit=root/etc/systemd/system/ace-store.socket
if [[ -f "$store_unit" ]] && ! grep -q '^ConditionPathExists=' "$store_unit"; then
    sed -i 's|^ConditionKernelCommandLine=persistence-label=ACE_DESKTOP_RW$|ConditionKernelCommandLine=\|persistence-label=ACE_DESKTOP_RW\nConditionPathExists=\|/etc/ace-os/installed-vm|' "$store_unit"
fi
install -d root/etc/ace-os
git -C "$repo" rev-parse --verify HEAD >root/etc/ace-os/build-revision 2>/dev/null || :
if [[ -n ${ACE_CHANNEL_URL:-}${ACE_CHANNEL_KEYRING:-}${ACE_CHANNEL_BASELINE:-} ]]; then
    [[ "$ACE_CHANNEL_URL" =~ ^https://[a-zA-Z0-9./:_-]+$ ||
       "$ACE_CHANNEL_URL" =~ ^http://10\.0\.2\.2:[0-9]+(/[a-zA-Z0-9./_-]*)?$ ]]
    [[ -s "$ACE_CHANNEL_KEYRING" && -s "$ACE_CHANNEL_BASELINE" ]]
    [[ $(dpkg-deb -f "$ACE_CHANNEL_BASELINE" Package) == ace-os-desktop ]]
    dpkg-deb -f "$ACE_CHANNEL_BASELINE" Version >root/etc/ace-os/update-baseline-version
    install -Dm644 "$ACE_CHANNEL_KEYRING" root/usr/share/keyrings/ace-os-archive.gpg
    printf 'deb [signed-by=/usr/share/keyrings/ace-os-archive.gpg] %s preview main\n' "${ACE_CHANNEL_URL%/}" \
        >root/etc/ace-os/update-channel.list
    install -m644 "$ACE_CHANNEL_BASELINE" root/tmp/ace-os-desktop.deb
    chroot root dpkg -i /tmp/ace-os-desktop.deb
    rm -- root/tmp/ace-os-desktop.deb
fi
mkdir -p live boot/grub
python3 - <<'PY'
import os
import re
from pathlib import Path
text = Path("grub.cfg").read_text()
utilities = re.search(r"^submenu 'Ace AIO OS utilities'.*$", text, re.M)
if utilities and "System diagnostics (read-only)" not in text:
    linux = next(line.strip() for line in text.splitlines() if line.lstrip().startswith("linux\t"))
    linux = linux.replace("persistence persistence-label=ACE_DESKTOP_RW ", "")
    initrd = next(line.strip() for line in text.splitlines() if line.lstrip().startswith("initrd\t"))
    diagnostic = f'\n\tmenuentry "System diagnostics (read-only)" {{\n\t\t{linux} ace.diagnostics=1\n\t\t{initrd}\n\t}}\n'
    text = text[:utilities.end()] + diagnostic + text[utilities.end():]
entry = re.search(r'^menuentry "Start Ace AIO OS".*?^}', text, re.M | re.S)
if entry:
    standard = entry[0].replace("Start Ace AIO OS", "Live - full desktop")
    light = standard.replace("Live - full desktop", "Live - lightweight launcher").replace(
        " --hotkey=l", "").replace("boot=live components", "boot=live components ace.session=light")
    text = text[:entry.start()] + standard + "\n" + light + text[entry.end():]
normal = re.search(r'^menuentry "Live - full desktop".*?^}', text, re.M | re.S)
if not normal:
    raise SystemExit("Could not find the live GRUB entry")
standard = normal[0]
full = standard if "ace.session=full" in standard else standard.replace(
    "boot=live components", "boot=live components ace.session=full")
if os.environ.get("ACE_STORE") == "1" and 'menuentry "Live - persistent desktop"' not in text:
    persistent = standard.replace("Live - full desktop", "Live - persistent desktop").replace(
        " --hotkey=l", "").replace(" ace.session=full", "").replace(
        "boot=live components", "boot=live components persistence persistence-label=ACE_DESKTOP_RW")
    full = persistent + "\n" + full
text = text[:normal.start()] + full + text[normal.end():]
if 'menuentry "Live - persistent desktop"' in text and "--set=ace_persistence" not in text:
    configuration = "source /boot/grub/config.cfg"
    default = """insmod ext2
if search --no-floppy --label ACE_DESKTOP_RW --set=ace_persistence; then
    set default=0
else
    set default=1
fi"""
    text = text.replace(configuration, configuration + "\n\n" + default, 1)
Path("boot/grub/grub.cfg").write_text(text)
PY
mksquashfs root live/filesystem.squashfs -comp zstd -Xcompression-level 5 -processors 8 -no-progress
grep -vE '(live/filesystem.squashfs|boot/grub/grub.cfg)$' manifest >checksums
sha256sum ./live/filesystem.squashfs ./boot/grub/grub.cfg >>checksums
xorriso -indev "$base" -outdev "$iso" -boot_image any replay -map live/filesystem.squashfs /live/filesystem.squashfs -map boot/grub/grub.cfg /boot/grub/grub.cfg -map checksums /sha256sum.txt -commit
sha256sum "$iso"
