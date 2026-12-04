#!/bin/bash
# Add the Ace desktop to a checksum-verified Pi Console image on native ARM64.
set -euo pipefail
if [[ ${1:-} != --private-mounts ]]; then
    exec unshare --mount --propagation private -- "$0" --private-mounts "$@"
fi
shift
if [[ $# != 4 || $EUID != 0 || $(uname -m) != aarch64 ]]; then
    echo "Usage (as root on ARM64): ${0##*/} CONSOLE.img CONSOLE-SHA256 full|light NEW-OUTPUT-DIRECTORY" >&2
    exit 2
fi
base=$(realpath -e "$1")
sha=$2
profile=$3
out=$(realpath -m "$4")
repo=$(cd "$(dirname "$0")/.." && pwd)
[[ -f "$base" && "$sha" =~ ^[[:xdigit:]]{64}$ && ! -e "$out" && ! -L "$4" ]]
case "$profile" in
    full) layout=Full ;;
    light) layout=Lightweight ;;
    *) exit 2 ;;
esac
printf '%s  %s\n' "$sha" "$base" | sha256sum -c

work=$(mktemp -d "$(dirname "$out")/.ace-pi-graphical.XXXXXXXX")
loop=
cleanup() {
    if mountpoint -q "$work/boot"; then umount "$work/boot" || return; fi
    if mountpoint -q "$work/root"; then umount -R "$work/root" || return; fi
    if [[ -n "$loop" ]]; then losetup -d "$loop" || return; fi
    rm -rf -- "$work"
}
trap cleanup EXIT
mkdir "$work/"{boot,root,output}
boot="$work/boot"
root="$work/root"
output="$work/output"
image="$output/Ace-$profile-pi.img"
cp --reflink=auto --sparse=always -- "$base" "$image"
truncate -s 4608M "$image"
parted -s "$image" resizepart 2 100%
loop=$(losetup --find --show --partscan "$image")
udevadm settle --timeout=15
e2fsck -fy "${loop}p2" || [[ $? == 1 ]]
resize2fs "${loop}p2"
mount -o nodev,nosuid,noexec "${loop}p1" "$boot"
mount -o nodev,nosuid "${loop}p2" "$root"
[[ $(cat "$root/etc/ace-os/install-profile") == console ]]
model=$(python3 - "$boot/ace/boot-studio.json" <<'BOARD'
import json
import sys

with open(sys.argv[1]) as source:
    data = json.load(source)
assert data["schema"] == 1 and data["entries"] == ["console"]
assert data["architecture"] == "aarch64" and data["boot_abi"] == "rpi-firmware-aarch64"
assert (
    data["hardware"] == "raspberry-pi" and data["model"] in ("pi-4b", "pi-5b")
    or data["hardware"] == "uconsole-cm5" and data["model"] == "uconsole-cm5"
    and data.get("carrier_stack") == "clockworkpi-uconsole-cm5"
)
print(data["model"])
BOARD
)
version="0.1.16~arm64qa+$(git -c "safe.directory=$repo" -C "$repo" rev-parse --short=12 HEAD)"
bash "$repo/scripts/package-ace-desktop.sh" "$version" "$root/tmp/ace-desktop.deb"
mv "$root/etc/resolv.conf" "$work/resolv.conf"
cp -L /etc/resolv.conf "$root/etc/resolv.conf"
policy="$root/usr/sbin/policy-rc.d"
if [[ -e "$policy" ]]; then mv "$policy" "$work/policy-rc.d"; fi
printf '#!/bin/sh\nexit 101\n' >"$policy"
chmod 755 "$policy"
mount -t proc proc "$root/proc"
mount -t tmpfs -o mode=0755 tmpfs "$root/dev"
for device in null:3 zero:5 random:8 urandom:9; do
    mknod -m666 "$root/dev/${device%:*}" c 1 "${device#*:}"
done
mkdir "$root/dev/pts"
mount -t devpts -o newinstance,ptmxmode=0666,mode=0620 devpts "$root/dev/pts"
ln -s pts/ptmx "$root/dev/ptmx"
chroot "$root" /bin/bash -e <<'INSTALL'
export DEBIAN_FRONTEND=noninteractive
apt_options=(-o Acquire::Retries=2 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20)
apt-get "${apt_options[@]}" update
desktop_packages=(
    /tmp/ace-desktop.deb lightdm lightdm-gtk-greeter openbox dbus-x11
    xserver-xorg-core xserver-xorg-input-libinput xserver-xorg-video-fbdev
    xauth xinput x11-xkb-utils python3-dbus python3-pil.imagetk xcape fonts-dejavu-core
    mesa-vulkan-drivers vulkan-tools
)
apt-get "${apt_options[@]}" -y --no-install-recommends install "${desktop_packages[@]}"
apt-get clean
INSTALL
rm -f "$root/tmp/ace-desktop.deb" "$root/etc/resolv.conf" "$policy"
mv "$work/resolv.conf" "$root/etc/resolv.conf"
if [[ -e "$work/policy-rc.d" ]]; then mv "$work/policy-rc.d" "$policy"; fi
install -Dm644 "$repo/scripts/ace-session.sh" "$root/opt/ace-os/ace-session.sh"
install -Dm755 "$repo/scripts/ace-openbox-autostart.sh" "$root/etc/xdg/openbox/autostart"
install -d "$root/etc/skel/.config/ace-os" "$root/etc/lightdm/lightdm.conf.d"
printf '%s\n' "$layout" >"$root/etc/skel/.config/ace-os/layout"
# Raspberry Pi first boot can rename the original UID 1000 account and
# carry its existing home forward. Seed that home as well as /etc/skel.
IFS=: read -r first_gid first_home < <(awk -F: '$3 == 1000 {print $4 ":" $6; exit}' "$root/etc/passwd")
[[ "$first_gid" =~ ^[0-9]+$ && "$first_home" =~ ^/home/[a-z_][a-z0-9_-]*$ ]]
install -d -o 1000 -g "$first_gid" -m700 "$root$first_home/.config" "$root$first_home/.config/ace-os"
install -o 1000 -g "$first_gid" -m600 "$root/etc/skel/.config/ace-os/layout" "$root$first_home/.config/ace-os/layout"
touch "$root/etc/ace-os/installed-board"
printf '%s\n' "$profile" >"$root/etc/ace-os/install-profile"
printf '[Seat:*]\nuser-session=openbox\ngreeter-session=lightdm-gtk-greeter\n'     >"$root/etc/lightdm/lightdm.conf.d/60-ace-session.conf"
systemctl --root="$root" enable lightdm.service
systemctl --root="$root" set-default graphical.target
dpkg-query --admindir="$root/var/lib/dpkg" -W -f='${Package}\t${Version}\t${Architecture}\n' >"$output/packages.tsv"
python3 - "$boot/ace/boot-studio.json" "$profile" <<'BOARD'
import json
from pathlib import Path
import sys

path = Path(sys.argv[1])
data = json.loads(path.read_text())
data["entries"] = [sys.argv[2]]
path.write_text(json.dumps(data, indent=2) + "\n")
BOARD
cp "$boot/ace/boot-studio.json" "$work/board.json"
umount -R "$root"
umount "$boot"
losetup -d "$loop"
loop=
if [[ "$model" == uconsole-cm5 ]]; then
    new_image="$output/Ace-$profile-uconsole-cm5.img"
    mv -- "$image" "$new_image"
    image=$new_image
fi
(
    cd "$output"
    sha256sum -- "${image##*/}" >SHA256SUMS
    python3 - "$work/board.json" "${image##*/}" <<'MANIFEST'
import json
from pathlib import Path
import sys

data = json.loads(Path(sys.argv[1]).read_text())
image = Path(sys.argv[2])
data.update(image=image.name, size_bytes=image.stat().st_size,
            sha256=Path("SHA256SUMS").read_text().split()[0])
Path("manifest.json").write_text(json.dumps(data, indent=2) + "\n")
MANIFEST
    printf 'Board: %s\nProfile: %s\nDesktop package: %s\nBase image SHA-256: %s\nPhysical boot: pending\n'         "$model" "$profile" "$version" "$sha" >build.txt
)
mv -T --no-clobber "$output" "$out"
test ! -e "$output"
printf 'ARM64 graphical preview: %s\n' "$out"
