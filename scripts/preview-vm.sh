#!/bin/bash
set -euo pipefail
export SDL_VIDEODRIVER=${ACE_VM_SDL_DRIVER:-x11}
export SDL_RENDER_SCALE_QUALITY=0
export SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS=0
display_args=(-display sdl,gl=off)
gpu=${ACE_VM_GPU:-VGA}
if [[ "$gpu" == venus ]]; then
    node=${ACE_VM_RENDER_NODE:-/dev/dri/renderD128}
    if [[ ! -c "$node" || ! -r "$node" || ! -w "$node" ]]; then
        echo "Venus needs an accessible host DRM render node: $node" >&2
        exit 1
    fi
    if [[ -z ${ACE_VM_WEB_PORT:-} ]]; then
        echo "Set ACE_VM_WEB_PORT to preview the Venus VM through noVNC." >&2
        exit 1
    fi
    if ! device_options=$(qemu-system-x86_64 -display egl-headless -device virtio-vga-gl,help 2>&1) ||
       [[ "$device_options" != *venus=* ]]; then
        echo "This QEMU build could not provide virtio-vga-gl with Venus support." >&2
        printf '%s\n' "$device_options" >&2
        exit 1
    fi
    gpu=virtio-vga-gl,hostmem=512M,blob=on,venus=on
fi
if [[ ${ACE_VM_FULLSCREEN:-off} == on ]]; then
    display_args+=(-full-screen)
fi
if [[ -n ${ACE_VM_BOOT_DISK:-} ]]; then
    [[ -f "$ACE_VM_BOOT_DISK" ]] || { echo "Boot disk missing: $ACE_VM_BOOT_DISK" >&2; exit 1; }
    boot_args=(-drive "if=none,format=raw,file=$ACE_VM_BOOT_DISK,id=aceboot"
        -device virtio-blk-pci,drive=aceboot,bootindex=1)
else
    iso=${1:-$HOME/ace-os-build/live-image-amd64.hybrid.iso}
    [[ -f "$iso" ]] || { echo "Image not found: $iso" >&2; exit 1; }
    if [[ ${ACE_VM_BOOT_USB:-off} == on ]]; then
        boot_args=(-device qemu-xhci,id=aceusb
            -drive "if=none,format=raw,file=$iso,readonly=on,id=acemedium"
            -device usb-storage,bus=aceusb.0,drive=acemedium,bootindex=1,removable=on)
    else
        boot_args=(-cdrom "$iso" -boot d)
    fi
fi
vm_dir=${ACE_VM_DIR:-$HOME/ace-os-vm}
mkdir -p "$vm_dir"
exec 9>"$vm_dir/preview.lock"
flock -n 9 || { echo "Ace VM is already running in $vm_dir" >&2; exit 1; }
[ -f "$vm_dir/OVMF_VARS.fd" ] || cp /usr/share/OVMF/OVMF_VARS_4M.fd "$vm_dir/OVMF_VARS.fd"
disk_args=()
if [[ -n ${ACE_VM_STEAM_DISK:-} ]]; then
    [[ -f "$ACE_VM_STEAM_DISK" ]]
    disk_args=(-drive "if=virtio,format=raw,file=$ACE_VM_STEAM_DISK")
fi
if [[ -n ${ACE_VM_PERSIST_DISK:-} ]]; then
    [[ -f "$ACE_VM_PERSIST_DISK" ]]
    disk_args+=(-drive "if=virtio,format=raw,file=$ACE_VM_PERSIST_DISK")
fi
if [[ -n ${ACE_VM_INSTALL_TARGET:-} ]]; then
    [[ -f "$ACE_VM_INSTALL_TARGET" && -z ${ACE_VM_BOOT_DISK:-} ]]
    disk_args+=(-drive "if=none,format=raw,file=$ACE_VM_INSTALL_TARGET,id=aceinstall"
        -device virtio-blk-pci,drive=aceinstall,serial=ACE-INSTALL-VM
        -fw_cfg name=opt/ace/installer,string=disposable)
fi
audio_args=()
if [[ -n ${ACE_VM_AUDIO_CAPTURE:-} ]]; then
    audio_args=(-audiodev "wav,id=aceaudio,path=$ACE_VM_AUDIO_CAPTURE")
elif [[ ${ACE_VM_AUDIO:-off} == on && -n ${PULSE_SERVER:-} && -S ${PULSE_SERVER#unix:} ]]; then
    audio_args=(-audiodev "pa,id=aceaudio,server=$PULSE_SERVER")
fi
if (( ${#audio_args[@]} )); then
    audio_args+=(-device ich9-intel-hda -device hda-output,audiodev=aceaudio)
fi
name=${ACE_VM_NAME:-Ace AIO OS}
if [[ -z ${ACE_VM_WEB_PORT:-} && ${ACE_VM_MAXIMIZE:-off} == on && ${ACE_VM_FULLSCREEN:-off} != on ]] &&
   command -v wmctrl >/dev/null && command -v xwininfo >/dev/null; then
    (
        for attempt in {1..30}; do
            window=$(xwininfo -root -tree | awk -v title="QEMU ($name-0)" 'index($0, title) {print $1; exit}')
            if [[ "$window" == 0x* ]]; then
                wmctrl -i -r "$window" -b add,maximized_vert,maximized_horz
                break
            fi
            sleep 0.3
        done
    ) &
fi
if [[ -n ${ACE_VM_WEB_PORT:-} ]]; then
    command -v websockify >/dev/null && [[ -f /usr/share/novnc/vnc.html ]] || {
        echo "Install novnc and websockify in the WSL host first." >&2
        exit 1
    }
    umask 077
    display_args=(-display none -vnc "unix:$vm_dir/preview.vnc"
        -device qemu-xhci,id=acepointer -device usb-tablet,bus=acepointer.0)
    if [[ ${ACE_VM_GPU:-VGA} == venus ]]; then
        display_args[1]="egl-headless,rendernode=$node"
    fi
fi
qemu_args=("${audio_args[@]}" "${disk_args[@]}" -name "$name" -machine q35,accel=kvm -cpu "${ACE_VM_CPU:-qemu64}" -m "${ACE_VM_RAM_MIB:-2048}" -smp 2 -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file="$vm_dir/OVMF_VARS.fd" "${boot_args[@]}" -device "$gpu" "${display_args[@]}" -monitor unix:"$vm_dir/monitor.sock",server=on,wait=off -parallel none -serial file:"$vm_dir/serial.log" -nic user,model=virtio-net-pci)
if [[ -n ${ACE_VM_WEB_PORT:-} ]]; then
    origin="http://127.0.0.1:$ACE_VM_WEB_PORT"
    websockify --web=/usr/share/novnc --unix-target="$vm_dir/preview.vnc" \
        --auth-plugin ExpectOrigin --auth-source "$origin" "127.0.0.1:$ACE_VM_WEB_PORT" 9>&- &
    proxy=$!
    trap 'kill "$proxy" 2>/dev/null || true; wait "$proxy" 2>/dev/null || true' EXIT
    sleep 0.3
    kill -0 "$proxy"
    qemu-system-x86_64 "${qemu_args[@]}"
else
    exec qemu-system-x86_64 "${qemu_args[@]}"
fi
