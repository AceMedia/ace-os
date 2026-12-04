#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'if [[ -n ${server:-} ]]; then kill "$server" 2>/dev/null || :; fi; sudo rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p http live "$repo/mini-boot-evidence"
curl --fail --location --retry 3 -o base.iso https://github.com/AceMedia/ace-os/releases/download/network-installer-preview-3/Ace-installer-preview.iso
printf '%s  %s\n' 8c493ec2d196ab75585487599c342f0e8569afa913b68cb6799146967453fd55 base.iso | sha256sum -c
xorriso -osirrox on -indev base.iso -extract /live/filesystem.squashfs old.sqfs -extract /sha256sum.txt old.sha256
sudo unsquashfs -processors 2 -no-progress -d root old.sqfs
sudo install -m644 "$repo"/prototype/{setup,installer,install_keyboard,install_profiles}.py root/opt/ace-os/
sudo install -m644 "$repo/prototype/desktop/pixel_keys.py" root/opt/ace-os/desktop/
sudo bash "$repo/scripts/install-greeter-style.sh" root
if [[ ${ACE_MINI_EXITRD:-false} == true ]]; then
    action=${ACE_MINI_EXIT_ACTION:-poweroff}
    case "$action" in poweroff|reboot|halt) ;; *) exit 2 ;; esac
    sudo install -d root/etc/systemd/logind.conf.d
    printf '[Login]\nHandlePowerKey=%s\n' "$action" | sudo tee root/etc/systemd/logind.conf.d/90-ace-qa.conf >/dev/null
    mkdir exitrd-package
    (
        cd exitrd-package
        apt-get download busybox-static
        dpkg-deb -x busybox-static_*.deb payload
    )
    static=$(find exitrd-package/payload -type f -name busybox -print -quit)
    sudo install -Dm755 "$static" root/opt/ace-os/exitrd-qa/busybox
    sudo install -Dm755 "$repo/scripts/test-mini-exitrd.sh" root/opt/ace-os/exitrd-qa/shutdown
fi
# Capture only the edition marker and live mount paths, never network credentials.
sudo install -d root/etc/systemd/system/multi-user.target.wants
sudo tee root/etc/systemd/system/ace-mini-qa.service >/dev/null <<'SERVICE'
[Unit]
Description=Record Ace Mini edition hand-off for VM QA
After=live-config.service

[Service]
Type=oneshot
ExecStart=/opt/ace-os/ace-mini-qa.sh
StandardOutput=tty
StandardError=tty
TTYPath=/dev/ttyS0
SERVICE
sudo tee root/opt/ace-os/ace-mini-qa.sh >/dev/null <<'GUEST'
#!/bin/sh
echo 'Ace Mini QA: live mounts and edition marker'
findmnt -rn -o TARGET,SOURCE,FSTYPE | grep -E '(^/run/live|ace-netboot)' || :
printf 'Root filesystem: '
findmnt -rn -o FSTYPE,FS-OPTIONS --target / || :
losetup --list --noheadings --output NAME,BACK-FILE || :
if [ -x /opt/ace-os/exitrd-qa/shutdown ]; then
    loop=$(findmnt -rn -o SOURCE --mountpoint /run/live/rootfs/filesystem.squashfs)
    if printf '%s\n' "$loop" | grep -Exq '/dev/loop[0-9]+' &&
        [ "$(findmnt -rn -o SOURCE,FSTYPE --mountpoint /run/live/medium)" = 'ace-netboot tmpfs' ] &&
        [ "$(losetup -n -O BACK-FILE "$loop")" = /run/live/medium/live/filesystem.squashfs ]; then
        # Give systemd a separate, executable shutdown root in this VM.
        if install -d -m755 /run/initramfs &&
            mount -t tmpfs -o mode=0755,exec,nosuid,nodev,size=8m ace-exitrd /run/initramfs &&
            install -m755 /opt/ace-os/exitrd-qa/busybox /opt/ace-os/exitrd-qa/shutdown /run/initramfs/ &&
            printf '%s\n' "$loop" >/run/initramfs/ace-live-loop &&
            /run/initramfs/busybox true && [ -x /run/initramfs/shutdown ]; then
            echo "Ace exitrd QA: prepared for $loop."
        else
            echo 'Ace exitrd QA: could not stage an executable shutdown root.'
            findmnt -T /run/initramfs || :
            ls -ld /run/initramfs /run/initramfs/shutdown || :
        fi
    else
        echo 'Ace exitrd QA: could not confirm the Mini SquashFS loop and its RAM-backed medium.'
    fi
fi
if [ -x /run/initramfs/shutdown ]; then
    echo 'Shutdown initramfs present.'
else
    echo 'No shutdown initramfs present.'
fi
find /run/live /lib/live/mount /run/ace-netboot -name ace-install-profile -print -exec stat -c '%A %U %n' {} \; -exec cat {} \; 2>/dev/null || :
if getent passwd ace >/dev/null; then
    runuser -u ace -- cat /run/live/medium/ace-install-profile || :
fi
GUEST
sudo chmod 755 root/opt/ace-os/ace-mini-qa.sh
sudo ln -s ../ace-mini-qa.service root/etc/systemd/system/multi-user.target.wants/
sudo mksquashfs root live/filesystem.squashfs -comp zstd -Xcompression-level 5 -processors 2 -no-progress
awk '$2 != "./live/filesystem.squashfs"' old.sha256 >sha256sum.txt
sha256sum ./live/filesystem.squashfs >>sha256sum.txt
xorriso -indev base.iso -outdev live.iso -boot_image any replay \
    -map live/filesystem.squashfs /live/filesystem.squashfs -map sha256sum.txt /sha256sum.txt -commit
ln -s ../live/filesystem.squashfs http/filesystem.squashfs
digest=$(sha256sum live/filesystem.squashfs | cut -d' ' -f1)
sudo "$repo/scripts/build-netboot-image.sh" live.iso http://10.0.2.2:8098/filesystem.squashfs "$digest" mini.img
sudo chmod a+r mini.img
report="$repo/mini-boot-evidence/result.txt"
{
    printf 'Source: %s\n' "$(git -C "$repo" rev-parse HEAD)"
    printf 'Transport: isolated QEMU Ethernet fallback\n'
    printf 'Install check requested: %s\n' "${ACE_MINI_INSTALL:-false}"
    printf 'Install profile requested: %s\n' "${ACE_MINI_INSTALL_PROFILE:-full}"
    sha256sum mini.img live/filesystem.squashfs
} >"$report"
python3 -m http.server 8098 --bind 127.0.0.1 --directory http >"$repo/mini-boot-evidence/http.log" 2>&1 &
server=$!
status=0
for edition in full light console; do
    echo "Checking Ace Mini edition: $edition"
    if python3 "$repo/scripts/check-mini-boot.py" "$work" "$repo/mini-boot-evidence/$edition" "$edition"; then
        printf '%s: passed\n' "$edition" >>"$report"
    else
        printf '%s: failed\n' "$edition" >>"$report"
        status=1
    fi
done
exit "$status"
