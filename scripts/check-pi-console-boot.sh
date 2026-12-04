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
usb=$(fdtget bcm2711-rpi-4-b.dtb /aliases usb)
fdtput -t s bcm2711-rpi-4-b.dtb "$usb" status okay
# Give the stock Raspberry Pi first-boot service a disposable account. Its
# interactive wizard otherwise waits on tty8, which this serial run cannot see.
cp --reflink=auto --sparse=always -- "$image" sd.img
truncate -s 4G sd.img
password=$(openssl rand -hex 8)
printf 'aceqa:%s\n' "$(printf '%s\n' "$password" | openssl passwd -6 -stdin)" >userconf.txt
mcopy -i "sd.img@@$offset" userconf.txt ::/userconf.txt
# The test has no NIC or EEPROM. Avoid waiting for emulated hardware that
# cannot become available, while leaving the normal first-boot service enabled.
offline="systemd.mask=NetworkManager-wait-online.service systemd.mask=systemd-networkd-wait-online.service systemd.mask=rpi-eeprom-update.service"
qemu-system-aarch64 -M raspi4b -display none -monitor none -qmp "unix:$work/display-monitor,server=on,wait=off" -nic none -usb -device usb-kbd -d cpu_reset -D "$evidence/reset.log" \
    -serial "file:$evidence/boot.serial" -serial "file:$evidence/aux.serial" -kernel kernel -dtb bcm2711-rpi-4-b.dtb -initrd initramfs8 \
    -append "earlycon=pl011,mmio32,0xfe201000 console=tty1 console=ttyAMA1,115200 root=$root rootfstype=ext4 rootwait rw $offline" \
    -drive if=sd,format=raw,file=sd.img >"$evidence/qemu.log" 2>&1 &
guest=$!
monitor() {
    python3 - "$work/display-monitor" "$@" <<'QMP'
import json
import socket
import sys
import time

path, action, argument = sys.argv[1:]
with socket.socket(socket.AF_UNIX) as control:
    control.settimeout(5)
    control.connect(path)
    with control.makefile("rwb") as stream:
        json.loads(stream.readline())

        def command(name, arguments=None):
            stream.write(json.dumps({"execute": name, "arguments": arguments or {}}).encode() + b"\n")
            stream.flush()
            while line := stream.readline():
                response = json.loads(line)
                if "error" in response:
                    raise RuntimeError(response["error"])
                if "return" in response:
                    return
            raise RuntimeError("QEMU closed its monitor before acknowledging the command")

        command("qmp_capabilities")
        if action == "screendump":
            command(action, {"filename": argument})
        else:
            keys = ["alt+f1"] if action == "console" else [*argument, "ret"]
            for chord in keys:
                command("send-key", {"keys": [{"type": "qcode", "data": key} for key in chord.split("+")],
                                     "hold-time": 70})
                time.sleep(.16)
QMP
}
phase=login
for attempt in {1..120}; do
    if ((attempt % 6 == 0)) && [[ -S "$work/display-monitor" ]]; then
        monitor screendump "$evidence/console.ppm" || :
        if [[ -s "$evidence/console.ppm" ]]; then
            tesseract "$evidence/console.ppm" stdout 2>/dev/null >"$evidence/console.txt" || :
            case "$phase" in
                login)
                    if grep -Eiq 'ACE AIO OS[^[:alpha:]]*COMMAND LINE' "$evidence/console.txt" &&
                       grep -Eiq 'login:' "$evidence/console.txt" &&
                       grep -aEq 'Finished .*userconfig[.]service' "$evidence/boot.serial"; then
                        cp "$evidence/console.ppm" "$evidence/login.ppm"
                        echo 'Pi 4 direct kernel boot reached the Ace framebuffer sign-in prompt.'
                        monitor console tty1
                        sleep .4
                        monitor type aceqa
                        phase=password
                    fi
                    ;;
                password)
                    if grep -Eiq 'password:' "$evidence/console.txt"; then
                        monitor type "$password"
                        unset password
                        phase=shell
                    fi
                    ;;
                shell)
                    if grep -Eiq 'aceqa[@©]raspberrypi' "$evidence/console.txt"; then
                        echo 'Pi 4 signed in as the account created by Raspberry Pi first boot.'
                        exit 0
                    fi
                    ;;
            esac
        fi
    fi
    if grep -aFq "Kernel panic - not syncing" "$evidence/boot.serial" 2>/dev/null; then break; fi
    if ! kill -0 "$guest" 2>/dev/null; then
        status=0
        wait "$guest" || status=$?
        guest=
        echo "QEMU exited during the $phase stage (status $status)." >&2
        break
    fi
    sleep 2
done
printf 'Pi 4 sign-in stopped at stage: %s\n' "$phase" >&2
wc -c "$evidence/"*.serial "$evidence/qemu.log" 2>/dev/null || :
tail -n 80 "$evidence/boot.serial" "$evidence/aux.serial" "$evidence/qemu.log" 2>/dev/null || :
exit 1
