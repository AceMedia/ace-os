"""Exercise the final Ace Mini image over a QEMU network."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

work, evidence = map(Path, sys.argv[1:3])
edition = sys.argv[3]
low_memory = edition == "low-memory"
offline = edition == "combined-offline"
install = (os.environ.get("ACE_MINI_INSTALL") == "true"
           and edition == os.environ.get("ACE_MINI_INSTALL_PROFILE", "full"))
has_disk = edition == "full" or install
key_code, recommendation = {
    "full": ("1", "recommended for pcs and tablets"),
    "light": ("2", "recommended for low-memory computers"),
    "console": ("3", "recommended for headless machines"),
    "low-memory": ("2", ""),
    "combined-offline": ("", ""),
}[edition]
evidence.mkdir()
(work / "qmp").unlink(missing_ok=True)
firmware = Path("/usr/share/OVMF")
(work / "vars.fd").write_bytes((firmware / "OVMF_VARS_4M.ms.fd").read_bytes())
fast = os.access("/dev/kvm", os.R_OK | os.W_OK)
args = [
    "qemu-system-x86_64", "-machine", "q35,smm=on", "-accel", "kvm" if fast else "tcg",
    "-cpu", "host" if fast else "max", "-m", "768" if low_memory else "4096", "-smp", "2", "-nodefaults",
    "-device", "VGA", "-display", "none", "-global", "driver=cfi.pflash01,property=secure,value=on",
    "-drive", f"if=pflash,format=raw,readonly=on,file={firmware / 'OVMF_CODE_4M.secboot.fd'}",
    "-drive", "if=pflash,format=raw,file=vars.fd", "-device", "qemu-xhci",
    "-device", "usb-tablet",
    "-nic", "none" if offline else "user,model=virtio-net-pci", "-qmp", "unix:qmp,server=on,wait=off",
]
exitrd = os.environ.get("ACE_MINI_EXITRD", "true") == "true"
exit_action = os.environ.get("ACE_MINI_EXIT_ACTION", "poweroff") if exitrd else "poweroff"
shutdown_markers = {"poweroff": b"reboot: Power down", "reboot": b"reboot: Restarting system",
                    "halt": b"reboot: System halted"}
mini_media = [
    *(["-no-reboot"] if exit_action == "reboot" and not install else []),
    "-drive", "if=none,id=mini,format=raw,readonly=on,file=mini.img",
    "-device", "usb-storage,drive=mini,bootindex=1",
]
review_disk = work / f"review-{edition}.raw"
if has_disk:
    with review_disk.open("xb") as disk:
        disk.truncate(16 * 1024**3)
    args.extend([
        "-drive", f"if=none,id=review,format=raw,file={review_disk}",
        "-device", "virtio-blk-pci,drive=review,serial=ACE-MINI-REVIEW,bootindex=2",
    ])
shot = evidence / "last.png"


@contextmanager
def session(boot_args, phase):
    with (evidence / f"{phase}-qemu.log").open("w") as log:
        guest = subprocess.Popen(boot_args, cwd=work, stdout=log, stderr=log)
        try:
            for _ in range(150):
                if (work / "qmp").exists() or guest.poll() is not None:
                    break
                time.sleep(.1)
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(15)
                sock.connect(str(work / "qmp"))
                reader = sock.makefile("rb")
                reader.readline()

                def call(execute, **arguments):
                    sock.sendall(json.dumps(dict(execute=execute, arguments=arguments)).encode() + b"\n")
                    for line in reader:
                        reply = json.loads(line)
                        if "error" in reply:
                            raise RuntimeError(reply["error"])
                        if "return" in reply:
                            return
                    raise RuntimeError("QEMU monitor closed")

                def key(code):
                    call("send-key", keys=[{"type": "qcode", "data": part} for part in code.split("+")])
                    time.sleep(.25)

                def click(x, y):
                    call("input-send-event", events=[
                        {"type": "abs", "data": {"axis": axis, "value": int(fraction * 32767)}}
                        for axis, fraction in (("x", x), ("y", y))])
                    time.sleep(.12)
                    for down in (True, False):
                        call("input-send-event", events=[{"type": "btn", "data": {"button": "left", "down": down}}])
                        time.sleep(.12)

                def wait_screen(phrase, seconds, layout="11"):
                    labels = (phrase,) if isinstance(phrase, str) else phrase
                    until = time.monotonic() + seconds
                    result = ""
                    while time.monotonic() < until:
                        call("screendump", filename=str(shot), format="png")
                        try:
                            result = subprocess.check_output(
                                ["tesseract", str(shot), "stdout", "--psm", layout],
                                text=True, stderr=subprocess.DEVNULL,
                                env={**os.environ, "OMP_THREAD_LIMIT": "1"},
                                timeout=min(15, max(0.1, until - time.monotonic())),
                            )
                        except subprocess.TimeoutExpired:
                            continue
                        visible_text = " ".join(result.casefold().split())
                        match = next((label for label in labels if label in visible_text), None)
                        if match:
                            print(f"Visible: {match}", flush=True)
                            return
                        time.sleep(2)
                    raise RuntimeError(f"Missing {phrase!r}: {result}")

                call("qmp_capabilities")
                yield guest, key, click, wait_screen, lambda: call("system_powerdown")
        finally:
            if guest.poll() is None:
                guest.terminate()
            try:
                guest.wait(8)
            except subprocess.TimeoutExpired:
                guest.kill()
                guest.wait()


def assert_blank_disk():
    signatures = json.loads(subprocess.check_output(["wipefs", "--no-act", "--json", str(review_disk)]))
    if signatures["signatures"] or review_disk.stat().st_blocks:
        raise RuntimeError("The cancelled review changed the disposable disk")
    print("The cancelled review left the disposable disk empty", flush=True)

def type_value(value, key):
    symbols = {" ": "spc", "-": "minus"}
    for letter in value:
        key(f"shift+{letter.lower()}" if letter.isupper() else symbols.get(letter, letter))


username = "miniqatest"
password = secrets.token_hex(8)
with session([*args, *mini_media, "-serial", f"file:{evidence / 'boot.serial'}"], "mini") as (guest, key, click, wait_screen, powerdown):
    if offline:
        wait_screen("full desktop", 25)
        (evidence / "combined-menu.png").write_bytes(shot.read_bytes())
        key("down")
        key("down")
        key("ret")
        wait_screen("choose how to use ace os", 180)
        (evidence / "offline-setup.png").write_bytes(shot.read_bytes())
        print("The combined image opened local desktop setup with no network adapter.", flush=True)
        sys.exit(0)
    wait_screen("ace os network boot", 90)
    wait_screen("no usable wi-fi adapter yet", 90)
    (evidence / "ethernet-fallback.png").write_bytes(shot.read_bytes())
    key("e")
    wait_screen("choose what to install", 180)
    (evidence / "edition-picker.png").write_bytes(shot.read_bytes())
    key(key_code)
    key("ret")
    if low_memory:
        wait_screen("boot from an offline installer drive", 40)
        (evidence / "ram-requirement.png").write_bytes(shot.read_bytes())
        sys.exit(0)
    wait_screen("choose how to use ace os", 300)
    click(.31, .665)
    wait_screen("selected in ace mini", 60)
    wait_screen(recommendation, 20)
    (evidence / "selected-profile.png").write_bytes(shot.read_bytes())
    if has_disk:
        wait_screen("choose the target disk", 60)
        click(1228 / 1280, 179 / 800)
        key("down")
        key("ret")
        click(1186 / 1280, 770 / 800)
        wait_screen("review installation and create your account", 60)
        wait_screen("ace-mini-review", 20)
        (evidence / "disk-and-account-review.png").write_bytes(shot.read_bytes())
        key("esc")
        wait_screen("installation profile", 30)
        assert_blank_disk()
        if install:
            click(1186 / 1280, 770 / 800)
            wait_screen("review installation and create your account", 60)
            for index, value in enumerate((username, password, password, "ERASE")):
                if index:
                    key("tab")
                type_value(value, key)
            for _ in range(3):
                key("tab")
            key("spc")
            wait_screen("installation complete", 1200)
            (evidence / "installation-complete.png").write_bytes(shot.read_bytes())
            click(380 / 1280, 770 / 800)
            if guest.wait(120) != 0:
                raise RuntimeError("Installed guest did not shut down cleanly")
    if not install:
        powerdown()
        serial = evidence / "boot.serial"
        marker = shutdown_markers[exit_action]
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and guest.poll() is None:
            if exit_action == "halt" and marker in serial.read_bytes():
                break
            time.sleep(1)
        boot_log = serial.read_bytes()
        if marker not in boot_log or guest.poll() not in (None, 0):
            raise RuntimeError(f"Live Mini guest did not report clean {exit_action}")
        if exit_action != "halt" and guest.poll() != 0:
            raise RuntimeError(f"QEMU did not exit after {exit_action}")
        if has_disk:
            assert_blank_disk()
        if (exitrd
                and b"Ace exitrd QA: live root, medium and backing loop released." not in boot_log):
            raise RuntimeError("The shutdown helper did not prove live storage cleanup")
        print(f"Live Mini guest reported a normal {exit_action}", flush=True)


if install:
    installed_args = [*args, "-serial", f"file:{evidence / 'installed.serial'}"]
    (work / "qmp").unlink(missing_ok=True)
    with session(installed_args, "installed") as (_guest, key, _click, wait_screen, _powerdown):
        if edition == "console":
            wait_screen("ace-os login", 180, layout="6")
            (evidence / "first-sign-in.png").write_bytes(shot.read_bytes())
            type_value(username, key)
            key("ret")
            wait_screen("password:", 45, layout="6")
            type_value(password, key)
            key("ret")
            type_value("clear", key)
            key("ret")
            # The installed root has one ordinary account. Check its numeric UID
            # to avoid OCR confusing letters in the bitmap console font.
            type_value("id -u", key)
            key("ret")
            wait_screen("1000", 30, layout="6")
            (evidence / "installed-console.png").write_bytes(shot.read_bytes())
            print("Signed in to Ace Command line without the Mini boot disk", flush=True)
        else:
            wait_screen(("enter your password", "log in"), 180, layout="6")
            (evidence / "first-sign-in.png").write_bytes(shot.read_bytes())
            key("ctrl+a")
            type_value(username, key)
            key("ret")
            time.sleep(3)
            key("ctrl+a")
            type_value(password, key)
            key("ret")
            desktop_prompt = "open an app" if edition == "light" else "storage"
            wait_screen(desktop_prompt, 180)
            if edition == "light":
                wait_screen("lightweight session", 25)
            (evidence / "installed-desktop.png").write_bytes(shot.read_bytes())
            edition_name = "Ace Lite" if edition == "light" else "Ace Full"
            print(f"Signed in to {edition_name} without the Mini boot disk", flush=True)
