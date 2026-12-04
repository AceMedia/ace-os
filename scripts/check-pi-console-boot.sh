#!/bin/bash
# Start the installed Pi 4 console under the emulated board from a disposable image copy.
set -euo pipefail
image=$(realpath -e "$1")
evidence=$(realpath -m "$2")
mkdir -p "$evidence"
work=$(mktemp -d)
guest=
cleanup() {
    if [[ -n "$guest" ]]; then kill "$guest" 2>/dev/null || :; wait "$guest" 2>/dev/null || :; fi
    rm -rf -- "$work"
}
trap cleanup EXIT
qemu-system-aarch64 -machine help | grep '^raspi4b[[:space:]]' >/dev/null
offset=$(sfdisk --json "$image" | python3 -c 'import json,sys; p=json.load(sys.stdin)["partitiontable"]; print(p["sectorsize"] * p["partitions"][0]["start"])')
fat="$image@@$offset"
cd "$work"
mcopy -i "$fat" ::/kernel8.img ::/bcm2711-rpi-4-b.dtb ::/initramfs8 ::/cmdline.txt .
if gzip -t kernel8.img 2>/dev/null; then gzip -dc kernel8.img >kernel; else mv kernel8.img kernel; fi
root=$(tr ' ' '\n' <cmdline.txt | sed -n 's/^root=//p')
[[ "$root" =~ ^PARTUUID=[[:xdigit:]]{8}-02$ ]]
# The emulated BCM2711 watchdog resets the guest during the vendor initramfs probe.
# Change only the device tree extracted for this emulator run.
watchdog=$(fdtget bcm2711-rpi-4-b.dtb /aliases watchdog)
fdtput -t s bcm2711-rpi-4-b.dtb "$watchdog" status disabled
# QEMU puts its primary serial line on the PL011. The stock board DTB
# assigns serial0 to the mini UART, which this emulated board cannot probe.
uart=$(fdtget bcm2711-rpi-4-b.dtb /aliases uart0)
mini_uart=$(fdtget bcm2711-rpi-4-b.dtb /aliases uart1)
fdtput -t s bcm2711-rpi-4-b.dtb /aliases serial0 "$uart"
fdtput -t s bcm2711-rpi-4-b.dtb /aliases serial1 "$mini_uart"
fdtput -t s bcm2711-rpi-4-b.dtb "$mini_uart" status disabled
# Give the stock Raspberry Pi first-boot service a disposable account. Its
# interactive wizard otherwise waits on tty8, which this serial run cannot see.
cp --reflink=auto --sparse=always -- "$image" sd.img
truncate -s 4G sd.img
printf 'aceqa:%s\n' "$(openssl passwd -6 "$(openssl rand -hex 24)")" >userconf.txt
mcopy -i "sd.img@@$offset" userconf.txt ::/userconf.txt
# The test has no NIC or EEPROM. Avoid waiting for emulated hardware that
# cannot become available, while leaving the normal first-boot service enabled.
offline="systemd.mask=NetworkManager-wait-online.service systemd.mask=systemd-networkd-wait-online.service systemd.mask=rpi-eeprom-update.service"
qemu-system-aarch64 -M raspi4b -display none -monitor none -nic none -d cpu_reset -D "$evidence/reset.log" \
    -serial "file:$evidence/boot.serial" -serial "file:$evidence/aux.serial" -kernel kernel -dtb bcm2711-rpi-4-b.dtb -initrd initramfs8 \
    -append "earlycon=pl011,mmio32,0xfe201000 console=ttyAMA0,115200 root=$root rootfstype=ext4 rootwait rw systemd.wants=serial-getty@ttyAMA0.service $offline" \
    -drive if=sd,format=raw,file=sd.img >"$evidence/qemu.log" 2>&1 &
guest=$!
for _ in {1..120}; do
    if [[ -f "$evidence/boot.serial" ]] &&
       grep -aFq 'ACE AIO OS  /  COMMAND LINE' "$evidence/boot.serial" &&
       grep -aq 'login:' "$evidence/boot.serial" &&
       grep -aEq 'Finished .*userconfig[.]service' "$evidence/boot.serial"; then
        echo 'Pi 4 direct kernel boot reached the Ace Console sign-in prompt.'
        exit 0
    fi
    if grep -aFq "Kernel panic - not syncing" "$evidence/boot.serial" 2>/dev/null; then break; fi
    if ! kill -0 "$guest" 2>/dev/null; then
        status=0
        wait "$guest" || status=$?
        guest=
        echo "QEMU exited before login (status $status)." >&2
        break
    fi
    sleep 2
done
wc -c "$evidence/"*.serial "$evidence/qemu.log" 2>/dev/null || :
tail -n 80 "$evidence/boot.serial" "$evidence/aux.serial" "$evidence/qemu.log" 2>/dev/null || :
exit 1
