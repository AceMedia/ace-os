#!/bin/bash
# Invoked by the live installer's validated, root-owned socket service.
set -euo pipefail
physical=0
if [[ $1 == --physical ]]; then physical=1; shift; fi
device=$1
profile=$2
shift 2
[[ "$profile" == console || "$profile" == light || "$profile" == full ]]
[[ $EUID == 0 && -b "$device" ]]
if (( ! physical )); then
    [[ "$device" =~ ^/dev/vd[a-z]$ ]]
    unset ACE_INSTALL_ACCOUNT ACE_INSTALL_IDENTITY
fi
# Reserve the account input only for final provisioning. Tools and optional
# package scripts must not consume the next line from the installer.
if (( physical )); then exec 3<&0 </dev/null; else exec 3</dev/null; fi
stage_number=0
stage() {
    stage_number=$((stage_number + 1))
    printf 'ACE_STAGE %d/6 %s\n' "$stage_number" "$1"
}
stage 'Checking installation media'
medium=/run/live/medium
if (( ! physical )); then [[ $(findmnt -nro FSTYPE --mountpoint "$medium") == iso9660 ]]; fi
install_media="$medium/install"
if [[ ! -f "$install_media/profile-sizes" && -f /opt/ace-os/install/profile-sizes ]]; then install_media=/opt/ace-os/install; fi
payload="$medium/live/filesystem.squashfs"
if [[ "$profile" == console ]]; then
    [[ $# == 0 ]]
    payload="$install_media/console.squashfs"
fi
[[ -s "$payload" ]]
steam=0
for app in "$@"; do
    if [[ "$profile:$app" == full:steam ]]; then
        [[ -f "$install_media/steam-component" && -f /opt/ace-os/ace-gaming.py ]]
        steam=1
        continue
    fi
    if [[ "$profile:$app" == full:ge-proton ]]; then
        [[ -f /opt/ace-os/ace-gaming.py ]]
        continue
    fi
    case "$profile:$app" in
        light:galculator|light:mousepad|full:galculator|full:mousepad|full:ristretto|full:firefox-esr|full:iga|full:nexus|\
        full:blender|full:freecad|full:kdenlive|full:audacity|light:vlc|full:vlc|light:mpv|full:mpv) ;;
        *) exit 2 ;;
    esac
    packages=("$install_media/apps/$app/"*.deb)
    [[ -f "${packages[0]}" && -f "$install_media/apps/$app/Packages" ]]
    if [[ $app == nexus ]]; then [[ -f /opt/ace-os/ace-gaming.py ]]; fi
    if [[ $app == iga ]]; then
        for file in browser.py iga.desktop LICENSE REVISION logo.png iga_browser/{__init__,__main__,browser,desktop,pixelicon}.py; do
            [[ -f "$install_media/apps/iga/$file" ]]
        done
    fi
done
for app in "$@"; do
    if [[ "$app" == ge-proton ]]; then [[ $steam == 1 ]]; fi
done
scratch=$(mktemp -d)
target="$scratch/root"
esp="$scratch/efi"
mkdir "$target" "$esp"
trap 'if mountpoint -q "$target/proc"; then umount "$target/proc"; fi; if mountpoint -q "$esp"; then umount "$esp"; fi; if mountpoint -q "$target"; then umount "$target"; fi; rmdir "$esp" "$target" "$scratch"' EXIT

if (( physical )); then
    for source in /opt/ace-os/install-efi/{shimx64,grubx64}.efi; do [[ -s $source ]]; done
    # Reject an account already reserved in the deployment payload.
    for database in passwd group; do
        entries=$(unsquashfs -cat "$payload" "etc/$database")
        [[ "$entries" == *root:* ]]
        if awk -F: -v name="$ACE_INSTALL_ACCOUNT" '$1 == name {seen=1} END {exit !seen}' <<<"$entries"; then
            echo "That account or group name is already reserved." >&2; exit 2
        fi
    done
    required=$(awk -v profile="$profile" '$1 == profile && $2 ~ /^[0-9]+$/ {print $2}' "$install_media/profile-sizes")
    [[ "$required" =~ ^[1-9][0-9]*$ ]]
    extra=0
    for app in "$@"; do
        if [[ -f "$install_media/apps/$app/Packages" ]]; then
            bytes=$(awk '/^Installed-Size: / {s+=$2} END {printf "%.0f",s*1024}' "$install_media/apps/$app/Packages")
            extra=$((extra + bytes))
        fi
    done
    (( $(blockdev --getsize64 "$device") >= required + extra + 1073741824 ))
    # Lock through partitioning and check that this is still the selected disk.
    exec {diskfd}<"$device"
    flock --exclusive --nonblock "$diskfd"
    python3 "$(dirname "$0")/physical_targets.py" check "$device" "$ACE_INSTALL_IDENTITY" "$diskfd"
    [[ $(stat -Lc %t:%T "/proc/self/fd/$diskfd") == "$(stat -Lc %t:%T "$device")" ]]
fi
stage 'Partitioning the selected disk'
sgdisk --clear --align-end --new=1:0:+128M --typecode=1:ef00 --change-name=1:'Ace EFI' \
    --new=2:0:0 --typecode=2:8300 --change-name=2:'Ace Root' "$device"
if (( physical )); then flock -u "$diskfd"; fi
udevadm settle
prefix=$device
[[ $device != *[0-9] ]] || prefix=${device}p
efi_partition="${prefix}1"
root_partition="${prefix}2"
[[ -b "$efi_partition" && -b "$root_partition" ]]
mkfs.vfat -F 32 -n ACE_EFI "$efi_partition"
mkfs.ext4 -F -q -L ACE_OS_ROOT "$root_partition"

stage 'Copying the Ace system'
mount -t ext4 "$root_partition" "$target"
mount -t vfat -o umask=0077 "$efi_partition" "$esp"
unsquashfs -f -no-progress -processors 2 -excludes -d "$target" "$payload" opt/ace-os/install opt/ace-os/install-efi

stage 'Configuring the installation profile'
if [[ $profile != console && " $* " != *" iga "* ]] &&
   [[ $(chroot "$target" dpkg-query -W -f '${db:Status-Status}' ace-iga 2>/dev/null) == installed ]]; then
    chroot "$target" env DEBIAN_FRONTEND=noninteractive dpkg --purge ace-iga
fi
if [[ "$profile" != console && $steam == 0 ]] && [[ -f "$install_media/steam-component" ]]; then
    printf 'ACE_PHASE Preparing the desktop without Steam…\n'
    chroot "$target" env DEBIAN_FRONTEND=noninteractive dpkg --purge steam-installer
fi

if (( $# )); then
    printf 'ACE_PHASE Installing the selected desktop apps…\n'
    app_root=/tmp/ace-install-apps
    install -dm755 "$target$app_root/lists"
    sources="$target$app_root/sources.list"
    : >"$sources"
    packages=()
    for app in "$@"; do
        [[ $app == steam || $app == ge-proton ]] && continue
        mkdir "$target$app_root/$app"
        cp -- "$install_media/apps/$app/"{*.deb,Packages} "$target$app_root/$app/"
        printf 'deb [trusted=yes] file:%s/%s ./\n' "$app_root" "$app" >>"$sources"
        packages+=("$app")
        if [[ $app == iga ]]; then
            packages[-1]=python3-pyqt6.qtwebengine
        elif [[ $app == nexus ]]; then
            packages[-1]=libnss3
        fi
    done
    if (( ${#packages[@]} )); then
        apt_options=(-o "Dir::Etc::sourcelist=$app_root/sources.list" -o Dir::Etc::sourceparts=-
            -o "Dir::State::lists=$app_root/lists" -o Dpkg::Use-Pty=0)
        mount -t proc proc "$target/proc"
        printf '#!/bin/sh\nexit 101\n' >"$target/usr/sbin/policy-rc.d"
        chmod 755 "$target/usr/sbin/policy-rc.d"
        chroot "$target" apt-get "${apt_options[@]}" update
        chroot "$target" env DEBIAN_FRONTEND=noninteractive apt-get "${apt_options[@]}" \
            -y --no-install-recommends install "${packages[@]}"
        rm -f "$target/usr/sbin/policy-rc.d"
        umount "$target/proc"
    fi
    rm -r -- "$target$app_root"
fi
gaming_entry() {
    local name=$1 label=$2 command=$3
    install -d "$target/usr/share/applications"
    printf '[Desktop Entry]\nType=Application\nName=%s\nExec=%s\nCategories=Game;\nTerminal=false\n' \
        "$label" "$command" >"$target/usr/share/applications/$name.desktop"
}
for app in "$@"; do
    case "$app" in
        steam)
            gaming_entry ace-valve-proton 'Valve Proton setup' '/usr/bin/python3 /opt/ace-os/ace-gaming.py valve'
            install -d "$target/etc/ace-os"
            touch "$target/etc/ace-os/steam-proton-setup"
            ;;
        iga|ge-proton|nexus)
            bundle="/tmp/ace-$app-module.deb"
            bash /opt/ace-os/package-installed-module.sh "$app" "$install_media/apps/$app" "$target$bundle"
            chroot "$target" dpkg --install "$bundle"
            rm -- "$target$bundle"
            ;;
    esac
done

install -d "$target/etc/ace-os"
: >"$target/etc/ace-os/install-apps"
if (( $# )); then
    printf '%s\n' "$@" >"$target/etc/ace-os/install-apps"
fi

stage 'Setting up UEFI boot'
root_uuid=$(blkid -s UUID -o value "$root_partition")
esp_uuid=$(blkid -s UUID -o value "$efi_partition")
bash /opt/ace-os/stage-installed-root.sh "$target" "$medium/live" "$medium/boot/grub" \
    "$root_uuid" "$esp_uuid" "$esp/EFI/BOOT/BOOTX64.EFI" "$profile" <&3
exec 3<&-
stage 'Syncing files and verifying the partition table'
sync -f "$target"
sync -f "$esp"
if (( physical )); then
    if ! efibootmgr --create --disk "$device" --part 1 --label 'Ace OS' --loader '\EFI\BOOT\BOOTX64.EFI'; then
        echo 'ACE_PHASE Firmware did not accept an NVRAM entry. The standard EFI boot path is installed.'
    fi
fi
umount "$esp"
umount "$target"
sgdisk --verify "$device"
