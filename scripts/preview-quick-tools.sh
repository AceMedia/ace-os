#!/bin/bash
set -euo pipefail
vm=${1:-"$HOME/ace-quick-tools-vm"}
iso=${2:-quick-tools.iso}
export SDL_VIDEODRIVER=${ACE_VM_SDL_DRIVER:-x11}
export SDL_RENDER_SCALE_QUALITY=0
display_args=(-display sdl,gl=off)
if [[ ${ACE_VM_FULLSCREEN:-off} == on ]]; then
    display_args+=(-full-screen)
fi
cd "$vm"
[[ -f OVMF_VARS.fd ]] || cp /usr/share/OVMF/OVMF_VARS_4M.fd OVMF_VARS.fd
exec qemu-system-x86_64 -name 'Ace AIO OS - Quick Tools test' -machine q35,accel=kvm -m 2048 -smp 2 \
 -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
 -drive if=pflash,format=raw,file=OVMF_VARS.fd -cdrom "$iso" -boot d \
 -drive if=virtio,format=raw,readonly=on,file=windows.img \
 -drive if=virtio,format=raw,file=backup.img \
 -fw_cfg name=opt/ace/test,string=disposable "${display_args[@]}" -parallel none -nic none \
 -serial file:serial.log -monitor unix:monitor.sock,server=on,wait=off -no-reboot
