#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(realpath "$1")
out=$(realpath -m "$2")
fixture=${3:-}
if [[ -n "$fixture" ]]; then
    fixture=$(realpath -e "$fixture")
fi
mkdir -p "$out"
[[ ! -e "$out/quick-tools.iso" && ! -e "$out/windows.img" && ! -e "$out/backup.img" ]]
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
xorriso -osirrox on -indev "$base" -extract /live/filesystem.squashfs base.sqfs -extract /sha256sum.txt manifest -extract /boot/grub/grub.cfg grub.cfg
unsquashfs -processors 8 -d root base.sqfs
install -m755 "$repo"/prototype/{quick_tools,recovery_backend,recovery}.py root/opt/ace-os/
install -d root/opt/ace-os/desktop
install -m644 "$repo"/prototype/desktop/{theme,pixel_keys,chrome}.py root/opt/ace-os/desktop/
cat >root/etc/systemd/system/ace-recovery.socket <<'EOF'
[Unit]
Description=Ace recovery request socket
ConditionKernelCommandLine=|ace.recovery=1
ConditionKernelCommandLine=|boot=live
[Socket]
ListenStream=/run/ace-recovery.sock
SocketMode=0666
Accept=yes
[Install]
WantedBy=sockets.target
EOF
cat >root/etc/systemd/system/ace-recovery@.service <<'EOF'
[Service]
ExecStart=/usr/bin/flock /run/ace-recovery.lock /usr/bin/python3 /opt/ace-os/recovery_backend.py
StandardInput=socket
StandardOutput=socket
StandardError=journal
EOF
mkdir -p root/etc/systemd/system/sockets.target.wants
ln -s ../ace-recovery.socket root/etc/systemd/system/sockets.target.wants/
cat >root/etc/xdg/openbox/autostart <<'EOF'
if grep -qw 'ace.recovery=1' /proc/cmdline; then
    python3 /opt/ace-os/recovery.py &
else
    python3 /opt/ace-os/setup.py &
fi
EOF
python3 - <<'PY'
from pathlib import Path
p = Path("grub.cfg")
text = p.read_text()
start = text.index('menuentry "Ace AIO OS recovery boot"')
end = text.index('}', start)
linux = next(line for line in text.splitlines() if line.lstrip().startswith('linux'))
lines = text[start:end].splitlines()
lines[0] = lines[0].replace("Ace AIO OS recovery boot", "Recovery - back up files")
lines[1] = linux + " ace.recovery=1"
p.write_text(text[:start] + "\n".join(lines) + "\n" + text[end:])
PY
mkdir -p live boot/grub
mv grub.cfg boot/grub/
mksquashfs root live/filesystem.squashfs -comp zstd -Xcompression-level 5 -processors 8 -no-progress
grep -vE '(live/filesystem.squashfs|boot/grub/grub.cfg)$' manifest >checksums
sha256sum ./live/filesystem.squashfs ./boot/grub/grub.cfg >>checksums
xorriso -indev "$base" -outdev "$out/quick-tools.iso" -boot_image any replay -map live/filesystem.squashfs /live/filesystem.squashfs -map boot/grub/grub.cfg /boot/grub/grub.cfg -map checksums /sha256sum.txt -commit
if [[ -n "$fixture" ]]; then
    cp "$fixture" "$out/windows.img"
    chmod 444 "$out/windows.img"
    truncate -s 64M "$out/backup.img"
    mkfs.ext4 -q -F -L ACE_FAKE_BACKUP "$out/backup.img"
    sha256sum "$out/windows.img" >"$out/source.sha256"
    chown --reference="$out" "$out/backup.img"
fi
