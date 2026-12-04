#!/bin/bash
# Stage the shared shutdown root for verified optical and USB live media.
set -euo pipefail
root=$(realpath -e "${1:?live root}")
binary=$(realpath -e "${2:?static BusyBox executable}")
repo=$(cd "$(dirname "$0")/.." && pwd)
[[ "$root" != / && -d "$root/etc/systemd/system" ]]
headers=$(LC_ALL=C readelf -l "$binary")
if grep -q INTERP <<<"$headers"; then
    echo 'The live shutdown root needs a static BusyBox executable.' >&2
    exit 1
fi
exitrd=/usr/lib/ace-live-exitrd
install -Dm755 "$binary" "$root$exitrd/busybox"
install -m755 "$repo/scripts/netboot/stage-exitrd" "$root$exitrd/stage"
install -m755 "$repo/scripts/netboot/exitrd-shutdown" "$root$exitrd/shutdown"
unit=ace-live-exitrd.service
cat >"$root/etc/systemd/system/$unit" <<'UNIT'
[Unit]
Description=Prepare the Ace live media shutdown root
ConditionKernelCommandLine=boot=live
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/bin/sh /usr/lib/ace-live-exitrd/stage /usr/lib/ace-live-exitrd iso-qa
UNIT
wants="$root/etc/systemd/system/multi-user.target.wants"
install -d "$wants"
ln -sfn "../$unit" "$wants/$unit"
