#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(realpath -e "$1")
baseline=0.1.22
candidate=0.1.23
if [[ ${ACE_QA_DEVELOPMENT:-false} == true ]]; then
    candidate+="~qa+$(git -C "$repo" rev-parse --short=12 HEAD)"
fi
baseline_digest=3bf78bf7500f0a5bb4e41993bcb0e4a662dd5d9a83047c011309d67e9e50dd4f
evidence="$repo/surface-vm-evidence"
mkdir -p "$evidence"
work=$(mktemp -d)
cleanup() {
    local status=$?
    {
        printf 'Source: %s\n' "$(git -C "$repo" rev-parse HEAD)"
        printf 'Target: x86-64 Surface preview VM\n'
        printf 'Installer SHA256: %s\n' "${digest:-unavailable}"
        printf 'Upgrade: %s to %s\n' "$baseline" "$candidate"
        printf 'Channel: isolated VM archive with temporary QA signing key\n'
        printf 'Outside this run: physical hardware\n'
        if (( status == 0 )); then
            printf 'Result: PASS\n'
        else
            printf 'Result: FAIL (exit %s)\n' "$status"
        fi
    } >"$evidence/build.txt"
    if [[ -n "${server:-}" ]]; then kill "$server" 2>/dev/null || true; fi
    if [[ ${ACE_QA_IGA:-false} == true ]]; then
        if [[ -f "$work/iga/iga-release.json" ]]; then
            cp "$work/iga/iga-release.json" "$evidence/iga-release.json"
        fi
        if [[ -f "$work/server.log" ]]; then
            grep -F ' /iga-check.html ' "$work/server.log" >"$evidence/iga-http.log" || true
        fi
    fi
    sudo rm -rf -- "$work" || true
}
trap cleanup EXIT
cd "$work"
expected=8c493ec2d196ab75585487599c342f0e8569afa913b68cb6799146967453fd55
printf '%s  %s\n' "$expected" "$base" | sha256sum -c
xorriso -osirrox on -indev "$base" -extract /live/filesystem.squashfs original.sqfs -extract /sha256sum.txt old.sha256
sudo unsquashfs -processors 2 -no-progress -d root original.sqfs
sudo install -m644 "$repo"/prototype/{installer,installer_backend,install_keyboard,install_profiles,recovery,setup}.py root/opt/ace-os/
# Keep the live shell and its imports on the same revision.
sudo install -m644 "$repo"/prototype/{shell,python_packages}.py root/opt/ace-os/
sudo install -m644 "$repo"/prototype/desktop/*.py root/opt/ace-os/desktop/
sudo install -m755 "$repo"/prototype/{quick_tools,recovery_backend}.py root/opt/ace-os/
sudo install -Dm755 "$repo/prototype/ace-terminal-gui" root/usr/bin/ace-terminal
sudo cp -L /etc/resolv.conf root/etc/resolv.conf
sudo chroot root apt-get -o APT::Update::Error-Mode=any update
sudo chroot root env DEBIAN_FRONTEND=noninteractive apt-get -y --no-install-recommends install     python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-vte-2.91
sudo chroot root apt-get clean
sudo truncate -s 0 root/etc/resolv.conf
# Use the same installer helpers as a fresh live image built from this revision.
sudo install -m644 "$repo"/scripts/{install-to-vm-target,install-to-uefi-target,stage-installed-root,provision-local-user,package-installed-module}.sh root/opt/ace-os/
sudo install -m644 "$repo/scripts/physical_targets.py" "$repo/prototype/ace-info" root/opt/ace-os/
sudo install -m755 "$repo/prototype/ace_mcp.py" root/opt/ace-os/
sudo bash "$repo/scripts/install-greeter-style.sh" root
if [[ ${ACE_QA_IGA:-false} == true ]]; then
    mkdir "$work/iga"
    iga_options=()
    if [[ -n ${ACE_IGA_TAG:-} ]]; then iga_options=(--tag "$ACE_IGA_TAG"); fi
    python3 "$repo/scripts/fetch-iga-release.py" "$work/iga" "${iga_options[@]}"
    bash "$repo/scripts/package-iga-release.sh" "$work/iga" "$work/iga.deb"
    export ACE_QA_IGA_VERSION
    ACE_QA_IGA_VERSION=$(dpkg-deb -f "$work/iga.deb" Version)
fi
if [[ ${ACE_QA_IGA_OFFLINE:-false} == true ]]; then
    bundle=root/opt/ace-os/install/apps/iga
    sudo install -m644 "$work/iga.deb" "$bundle/ace-iga.deb"
    sudo install -m644 "$work/iga/iga-release.json" "$bundle/"
    sudo cp -L /etc/resolv.conf root/etc/resolv.conf
    sudo chroot root apt-get -o APT::Update::Error-Mode=any update
    sudo chroot root apt-get -y clean
    sudo chroot root apt-get -y --download-only --no-install-recommends install /opt/ace-os/install/apps/iga/ace-iga.deb
    for package_file in root/var/cache/apt/archives/*.deb; do
        [[ ! -f "$package_file" ]] || sudo cp "$package_file" "$bundle/"
    done
    (cd "$bundle" && sudo sh -c 'dpkg-scanpackages . >Packages')
    sudo bash "$repo/scripts/install-live-iga.sh" root "$bundle"
    sudo chroot root apt-get clean
    sudo truncate -s 0 root/etc/resolv.conf
fi
if [[ ${ACE_QA_OPTICAL_EXITRD:-false} == true ]]; then
    [[ ${ACE_QA_DEVELOPMENT:-false} == true ]]
    exitrd=/usr/lib/ace-optical-exitrd
    binary=$(command -v busybox)
    ! LC_ALL=C readelf -l "$binary" | grep -q INTERP
    sudo install -Dm755 "$binary" "root$exitrd/busybox"
    sudo install -m755 "$repo/scripts/netboot/stage-exitrd" "root$exitrd/stage"
    sudo install -m755 "$repo/scripts/netboot/exitrd-shutdown" "root$exitrd/shutdown"
    sudo tee root/etc/systemd/system/ace-optical-exitrd-qa.service >/dev/null <<'UNIT'
[Unit]
Description=Prepare the optical live shutdown root in Ace QA
ConditionKernelCommandLine=boot=live
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/bin/sh /usr/lib/ace-optical-exitrd/stage /usr/lib/ace-optical-exitrd iso-qa
UNIT
    sudo ln -s ../ace-optical-exitrd-qa.service root/etc/systemd/system/multi-user.target.wants/ace-optical-exitrd-qa.service
fi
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
extras=()
if [[ ${ACE_QA_MEDIA:-false} == true ]]; then
    bash "$repo/scripts/package-ace-media.sh" 0.1.0 "$work/media.deb"
    extras+=("$work/media.deb")
fi
if [[ ${ACE_QA_IGA:-false} == true ]]; then
    extras+=("$work/iga.deb")
    printf '<title>Ace IGA QA</title><h1>Ace IGA QA</h1><p>Official IGA loaded this page.</p>' >"$work/channel/iga-check.html"
fi
bash "$repo/scripts/publish-ace-channel.sh" "$work/channel/candidate" "$key" "$work/desktop.deb" "${extras[@]}"
# Serve the same candidate with damaged signed metadata from its own URL.
cp -al "$work/channel/candidate" "$work/channel/tampered"
tampered="$work/channel/tampered/dists/preview"
sed -i 's/^Origin:.*/Origin: Modified inside Ace QA/' "$tampered/InRelease"
rm -f -- "$tampered/Release" "$tampered/Release.gpg"
if gpgv --keyring "$work/channel/candidate/ace-preview-keyring.gpg" "$tampered/InRelease"; then
    echo "The signature rejection fixture still verifies." >&2
    exit 1
fi
install -m644 "$repo/scripts/surface-guest-update.py" "$work/channel/guest-update.py"
install -m644 "$repo/scripts/surface-guest-ui.py" "$work/channel/guest-ui.py"
mkdir "$work/channel/ui-ready"
touch "$work/channel/ui-ready/terminal"
for app in files settings capabilities monitor; do
    for mode in dark light; do
        touch "$work/channel/ui-ready/$app-$mode"
    done
done
python3 -m http.server 8088 --bind 127.0.0.1 --directory "$work/channel" >server.log 2>&1 &
server=$!
digest=$(sha256sum candidate.iso | cut -d' ' -f1)
cd "$repo"
mkdir -p surface-vm-evidence
package="ace-os-desktop_${candidate}_all.deb"
package_digest=$(sha256sum "$work/desktop.deb" | cut -d' ' -f1)
printf '%s  %s\n' "$package_digest" "$package" >surface-vm-evidence/desktop.sha256
printf '%s  %s\n' "$digest" candidate.iso >surface-vm-evidence/installer.sha256
python3 scripts/check-surface-guest.py "$work/candidate.iso" --sha256 "$digest" --candidate "$candidate" --baseline "$baseline" --ui-log "$work/server.log"
cp "$work/desktop.deb" "surface-vm-evidence/$package"
(cd surface-vm-evidence && sha256sum -c desktop.sha256)

if [[ ${ACE_QA_MEDIA:-false} == true ]]; then
    media_package=ace-os-media_0.1.0_all.deb
    install -m644 "$work/media.deb" "$evidence/$media_package"
    (cd "$evidence" && sha256sum "$media_package" >media.sha256)
fi

if [[ ${ACE_QA_IGA:-false} == true ]]; then
    iga_package="ace-iga_${ACE_QA_IGA_VERSION}_amd64.deb"
    install -m644 "$work/iga.deb" "$evidence/$iga_package"
    (cd "$evidence" && sha256sum "$iga_package" >iga.sha256)
fi

if [[ ${ACE_QA_KEEP_INSTALLER:-false} == true ]]; then
    installer_dir="$repo/surface-offline-installer"
    mkdir "$installer_dir"
    mv "$work/candidate.iso" "$installer_dir/Ace-installer-preview.iso"
    printf '%s  %s\n' "$digest" Ace-installer-preview.iso >"$installer_dir/SHA256SUMS"
    (cd "$installer_dir" && sha256sum -c SHA256SUMS)
fi
