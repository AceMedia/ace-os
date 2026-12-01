#!/bin/bash
# Build a complete AMD64 UEFI development preview in a new directory.
set -euo pipefail
if [[ $# != 1 || $EUID != 0 ]]; then
    echo "Usage (as root): $0 new-output-directory" >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "$1")
mkdir "$out"
base=${ACE_BASE_ISO:-}
if [[ -z "$base" ]]; then
    ACE_BUILD_DIR="$out/base-build" bash "$repo/scripts/build-live.sh"
    base="$out/base-build/live-image-amd64.hybrid.iso"
else
    base=$(realpath -e "$base")
fi
bash "$repo/scripts/brand-live.sh" "$base" "$out/branded.iso"
bash "$repo/scripts/build-recovery-vm.sh" "$out/branded.iso" "$out/recovery"
ACE_GAMING=1 ACE_WINDOW_TOOLS=1 ACE_SESSION_TOOLS=1 ACE_STORE=1 ACE_AUDIO=1 \
    bash "$repo/scripts/build-desktop-live.sh" "$out/recovery/quick-tools.iso" "$out/desktop.iso"
bash "$repo/scripts/brand-initramfs.sh" "$out/desktop.iso" "$out/splash.iso"
bash "$repo/scripts/build-installer-live.sh" "$out/splash.iso" "$out/optical.iso"
bash "$repo/scripts/make-uefi-usb-image.sh" "$out/optical.iso" "$out/Ace-AIO-OS-x64-UEFI-Preview.iso"
(
    cd "$out"
    sha256sum Ace-AIO-OS-x64-UEFI-Preview.iso >SHA256SUMS
)
