#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(realpath -e "$1")
baseline=0.1.13
candidate=0.1.14
baseline_digest=5c6453a466863bf04f1cc27f1af3a7004407ac38b0f6ad4cc83341b0bc2c4767
work=$(mktemp -d)
trap 'if [[ -n "${server:-}" ]]; then kill "$server" 2>/dev/null || true; fi; sudo rm -rf -- "$work"' EXIT
cd "$work"
expected=8c493ec2d196ab75585487599c342f0e8569afa913b68cb6799146967453fd55
printf '%s  %s\n' "$expected" "$base" | sha256sum -c
xorriso -osirrox on -indev "$base" -extract /live/filesystem.squashfs original.sqfs -extract /sha256sum.txt old.sha256
sudo unsquashfs -processors 2 -no-progress -d root original.sqfs
sudo install -m644 "$repo"/prototype/{installer,install_keyboard,install_profiles,recovery,setup}.py root/opt/ace-os/
sudo install -m755 "$repo/scripts/install-to-vm-target.sh" root/opt/ace-os/
sudo bash "$repo/scripts/install-greeter-style.sh" root
mkdir live
sudo mksquashfs root live/filesystem.squashfs -comp zstd -Xcompression-level 5 -processors 2 -mem 256M -no-progress
awk '$2!="./live/filesystem.squashfs"' old.sha256 >sha256sum.txt
sha256sum ./live/filesystem.squashfs >>sha256sum.txt
xorriso -indev "$base" -outdev candidate.iso -boot_image any replay \
    -map live/filesystem.squashfs /live/filesystem.squashfs -map sha256sum.txt /sha256sum.txt -commit

export SOURCE_DATE_EPOCH=$(git -C "$repo" log -1 --format=%ct)
mkdir -m700 keys
export GNUPGHOME="$work/keys"
gpg --batch --passphrase '' --quick-generate-key "Ace guest QA" ed25519 sign 1d
key=$(gpg --batch --with-colons --list-secret-keys | awk -F: '$1=="fpr" {print $10; exit}')
curl --fail --location --retry 3 --output "$work/baseline.deb" \
    "https://acemedia.ninja/ace-os-updates/pool/main/ace-os-desktop_${baseline}_all.deb"
printf '%s  %s\n' "$baseline_digest" "$work/baseline.deb" | sha256sum -c
test "$(dpkg-deb -f "$work/baseline.deb" Version)" = "$baseline"
bash "$repo/scripts/package-ace-desktop.sh" "$candidate" "$work/desktop.deb"
mkdir "$work/channel"
bash "$repo/scripts/publish-ace-channel.sh" "$work/channel/baseline" "$key" "$work/baseline.deb"
bash "$repo/scripts/publish-ace-channel.sh" "$work/channel/candidate" "$key" "$work/desktop.deb"
install -m644 "$repo/scripts/surface-guest-update.py" "$work/channel/guest-update.py"
install -m644 "$repo/scripts/surface-guest-ui.py" "$work/channel/guest-ui.py"
mkdir "$work/channel/ui-ready"
for app in files settings capabilities; do
    for mode in dark light; do
        touch "$work/channel/ui-ready/$app-$mode"
    done
done
python3 -m http.server 8088 --bind 127.0.0.1 --directory "$work/channel" >server.log 2>&1 &
server=$!
digest=$(sha256sum candidate.iso | cut -d' ' -f1)
cd "$repo"
mkdir -p surface-vm-evidence
sha256sum "$work/desktop.deb" >surface-vm-evidence/desktop.sha256
printf '%s  %s\n' "$digest" candidate.iso >surface-vm-evidence/installer.sha256
python3 scripts/check-surface-guest.py "$work/candidate.iso" --sha256 "$digest" --candidate "$candidate" --baseline "$baseline" --ui-log "$work/server.log"
cp "$work/desktop.deb" "surface-vm-evidence/ace-os-desktop_${candidate}_all.deb"

