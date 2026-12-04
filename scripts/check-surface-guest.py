#!/usr/bin/env python3
"""Exercise a pinned installer against a fresh, disposable QEMU disk."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import struct
import subprocess
import tempfile
import time

parser = argparse.ArgumentParser()
parser.add_argument("iso", type=Path)
parser.add_argument("--sha256", default="8c493ec2d196ab75585487599c342f0e8569afa913b68cb6799146967453fd55")
parser.add_argument("--candidate")
parser.add_argument("--baseline")
parser.add_argument("--ui-log", type=Path)
options = parser.parse_args()
if options.candidate and not (options.baseline and options.ui_log):
    parser.error("--candidate requires --baseline and --ui-log")
iso = options.iso.resolve(strict=True)
with iso.open("rb") as stream:
    assert hashlib.file_digest(stream, "sha256").hexdigest() == options.sha256
firmware = Path("/usr/share/OVMF")
password = secrets.token_hex(8)
username = "surfaceqa"
trace = Path("surface-vm-evidence").resolve()
trace.mkdir(exist_ok=True)
keyboard = {" ": "spc", ".": "dot", "/": "slash", "-": "minus", "_": "shift+minus",
            ":": "shift+semicolon", "=": "equal", "+": "shift+equal", "~": "shift+grave_accent", "'": "apostrophe", '"': "shift+apostrophe",
            "(": "shift+9", ")": "shift+0", ",": "comma", ";": "semicolon",
            "[": "bracket_left", "]": "bracket_right", "&": "shift+7", ">": "shift+dot"}


class Guest:
    def __init__(self, folder, phase):
        self.phase = phase
        self.screenshot = trace / f"{phase}.png"
        self.serial = trace / f"{phase}.serial"
        qmp = folder / "control"
        qmp.unlink(missing_ok=True)
        self.log = (trace / f"{phase}.log").open("w")
        fast = os.access("/dev/kvm", os.R_OK | os.W_OK)
        virtio = phase == "updated" and os.environ.get("ACE_QA_IGA_VIRTIO") == "true"
        display = "virtio-vga" if virtio else "VGA"
        base = [
            "qemu-system-x86_64", "-machine", "q35,smm=on", "-accel", "kvm" if fast else "tcg",
            "-cpu", "host" if fast else "max", "-smp", "2", "-m", "2304", "-no-reboot",
            "-nodefaults", "-display", "none", "-device", display, "-device", "qemu-xhci",
            "-device", "usb-tablet", "-serial", f"file:{self.serial}",
            "-qmp", f"unix:{qmp},server=on,wait=off",
            "-global", "driver=cfi.pflash01,property=secure,value=on",
            "-drive", f"if=pflash,format=raw,readonly=on,file={firmware / 'OVMF_CODE_4M.secboot.fd'}",
            "-drive", f"if=pflash,format=raw,file={folder / 'vars.fd'}",
            "-drive", f"if=none,id=target,format=qcow2,file={folder / 'disk.qcow2'}",
            "-device", "virtio-blk-pci,drive=target,serial=ACE-INSTALL-VM,bootindex=2",
            "-netdev", "user,id=net", "-device", "virtio-net-pci,netdev=net",
        ]
        if phase in {"installer", "recovery"}:
            base.extend(["-drive", f"if=none,id=media,format=raw,readonly=on,file={iso}",
                         "-device", "usb-storage,drive=media,bootindex=1"])
        elif phase == "optical":
            base.extend(["-drive", f"if=none,id=media,format=raw,readonly=on,media=cdrom,file={iso}",
                         "-device", "ide-cd,drive=media,bus=ide.0,bootindex=1"])
        if phase == "recovery":
            base.extend(["-drive", f"if=virtio,format=raw,readonly=on,file={folder / 'recovery-source.img'}",
                         "-drive", f"if=virtio,format=raw,file={folder / 'recovery-backup.img'}"])
        self.proc = subprocess.Popen(base, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(100):
            if self.proc.poll() is not None:
                raise RuntimeError(f"QEMU exited. See {self.log.name}")
            if qmp.exists():
                break
            time.sleep(.1)
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(20)
        self.sock.connect(str(qmp))
        self.stream = self.sock.makefile("rb")
        self.stream.readline()
        self.send("qmp_capabilities")
        print(f"{phase}: {'KVM' if fast else 'TCG'}", flush=True)

    def send(self, execute, **arguments):
        self.sock.sendall((json.dumps(dict(execute=execute, arguments=arguments)) + "\n").encode())
        while line := self.stream.readline():
            packet = json.loads(line)
            if "error" in packet:
                raise RuntimeError(packet["error"])
            if "return" in packet:
                return packet["return"]
        raise RuntimeError("QEMU closed its control connection")

    def snap(self):
        self.send("screendump", filename=str(self.screenshot), format="png")
        return struct.unpack(">II", self.screenshot.read_bytes()[16:24])

    def wait_screen(self, phrase, timeout=420, *, layout="11"):
        until = time.monotonic() + timeout
        text = ""
        while time.monotonic() < until:
            self.snap()
            text = subprocess.check_output(["tesseract", str(self.screenshot), "stdout", "--psm", layout],
                                           text=True, stderr=subprocess.DEVNULL)
            normal = " ".join(text.casefold().split())
            if phrase.casefold() in normal:
                print(f"{self.phase}: visible {phrase}", flush=True)
                return
            if any(error in normal for error in ("installation stopped", "your password is incorrect")):
                break
            time.sleep(4)
        raise RuntimeError(f"{self.phase}: did not see {phrase}. Last screen: {text[-1500:]}")

    def find_text(self, phrase):
        self.snap()
        output = subprocess.check_output(
            ["tesseract", str(self.screenshot), "stdout", "--psm", "11", "tsv"],
            text=True, stderr=subprocess.DEVNULL,
        )
        lines = {}
        for word in csv.DictReader(output.splitlines(), delimiter="\t"):
            if word["level"] == "5":
                key = tuple(word[name] for name in ("block_num", "par_num", "line_num"))
                lines.setdefault(key, []).append(word)
        for words in lines.values():
            text = " ".join(word["text"] for word in words)
            start = text.casefold().find(phrase.casefold())
            if start < 0:
                continue
            offset = 0
            for word in words:
                offset += len(word["text"].casefold())
                if start < offset:
                    return (int(word["left"]) + int(word["width"]) // 2,
                            int(word["top"]), int(word["height"]))
                offset += 1
        raise RuntimeError(f"{self.phase}: could not locate {phrase}")

    def click_text(self, phrase, timeout=30):
        self.wait_screen(phrase, timeout)
        x, y, height = self.find_text(phrase)
        self.click(x, y + height // 2)

    def click(self, x, y):
        width, height = self.snap()
        coordinates = [("x", x, width), ("y", y, height)]
        self.send("input-send-event", events=[
            {"type": "abs", "data": {"axis": axis, "value": round(value * 32767 / size)}}
            for axis, value, size in coordinates])
        time.sleep(.08)
        for down in (True, False):
            self.send("input-send-event", events=[{"type": "btn", "data": {"button": "left", "down": down}}])
            time.sleep(.08)

    def key(self, value):
        self.send("send-key", keys=[{"type": "qcode", "data": key} for key in value.split("+")], **{"hold-time": 60})
        time.sleep(.14)

    def type(self, value):
        for char in value:
            key = keyboard.get(char, char.lower())
            self.key(f"shift+{key}" if char.isupper() else key)

    def sign_in(self, account=username, secret=password, screenshot=None):
        self.wait_screen("enter your", layout="6")
        shutil.copyfile(self.screenshot, trace / (screenshot or f"{self.phase}-greeter.png"))
        if options.candidate:
            width, height = self.snap()
            area = f"{width * 2 // 5}x{height // 5}+{width * 3 // 10}+{height * 3 // 10}"
            gold = subprocess.check_output([
                "convert", str(self.screenshot), "-crop", area, "+repage",
                "-fuzz", "8%", "-fill", "white", "-opaque", "#f39510",
                "-fuzz", "0%", "-fill", "black", "+opaque", "white",
                "-format", "%[fx:mean]", "info:"
            ], text=True)
            if float(gold) < .012:
                raise RuntimeError(f"{self.phase}: Ace wordmark missing from the graphical sign-in screen")
        # LightDM focuses the username on the first manual PAM prompt. Leaving it
        # starts a new conversation that can clear the password field under TCG.
        self.key("ctrl+a")
        self.type(account)
        self.key("ret")
        time.sleep(3)
        self.key("ctrl+a")
        self.type(secret)
        self.key("ret")

    def console_sign_in(self):
        self.key("ctrl+alt+f3")
        self.wait_screen("ace-os login", 100)
        self.type(username)
        self.key("ret")
        self.wait_screen("password:", 45, layout="6")
        self.type(password)
        self.key("ret")

    def wait_serial(self, marker, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            output = self.serial.read_text(errors="replace")
            failure = next((line for line in output.splitlines() if line.startswith("ACE QA UPDATE FAILED:")), None)
            if failure:
                self.snap()
                raise RuntimeError(failure)
            if marker in output:
                print(f"{self.phase}: {marker}", flush=True)
                return
            time.sleep(2)
        self.snap()
        raise RuntimeError(f"{self.phase}: no signed-update success marker")

    def wait_ui(self, marker, timeout=45):
        until = time.monotonic() + timeout
        request = f'"GET /ui-ready/{marker} HTTP/1.1" 200'
        while time.monotonic() < until:
            if request in options.ui_log.read_text():
                self.snap()
                print(f"{self.phase}: mapped and exercised {marker}", flush=True)
                return
            time.sleep(.5)
        self.snap()
        raise RuntimeError(f"{self.phase}: the app did not report readiness for {marker}")

    def wait_desktop_palette(self, panel, inactive):
        regions = (("700x15+220+100", (panel, inactive)),
                   ("220x16+790+763", (panel,)))
        for _ in range(18):
            self.snap()
            coverage = []
            for region, colours in regions:
                paint = [item for colour in colours for item in ("-opaque", colour)]
                value = subprocess.check_output([
                    "convert", str(self.screenshot), "-crop", region, "+repage",
                    "-fill", "white", *paint, "-fill", "black", "+opaque", "white",
                    "-format", "%[fx:mean]", "info:"
                ], text=True)
                coverage.append(float(value))
            if min(coverage) >= .65:
                return
            time.sleep(.4)
        raise RuntimeError(f"Native title bar and taskbar did not reach {panel}: {coverage}")

    def done(self):
        if self.proc.poll() is None:
            try:
                self.send("quit")
                self.proc.wait(10)
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                self.proc.kill()
                self.proc.wait()
        self.stream.close()
        self.sock.close()
        self.log.close()


def check_recovery(folder):
    source = folder / "recovery-source.img"
    backup = folder / "recovery-backup.img"
    for disk in (source, backup):
        with disk.open("wb") as stream:
            stream.truncate(64 * 1024**2)
    subprocess.run(["mkntfs", "-F", "-Q", "-L", "ACE_SOURCE", str(source)], check=True)
    subprocess.run(["mkfs.ext4", "-F", "-q", "-L", "ACE_BACKUP", str(backup)], check=True)
    fixture = folder / "Notes.txt"
    fixture.write_text("Disposable recovery fixture.\n")
    subprocess.run(["ntfscp", "-f", str(source), str(fixture), "/Notes.txt"], check=True)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    guest = Guest(folder, "recovery")
    try:
        guest.wait_screen("Choose how to use Ace OS")
        x, y, height = guest.find_text("File recovery")
        guest.click(x, y + height // 2)
        guest.wait_screen("Choose a source to browse")
        guest.click_text("System diagnostics")
        guest.wait_screen("Read-only checks finished", 45)
        shutil.copyfile(guest.screenshot, trace / "recovery-diagnostics.png")
        guest.key("alt+f4")
        guest.wait_screen("Choose a source to browse")
        _, y, height = guest.find_text("Windows or Linux source")
        width, screen_height = guest.snap()
        inset = 42 if screen_height >= 565 else 20
        guest.click(width - inset - 12, y + height + 12)
        guest.snap()
        shutil.copyfile(guest.screenshot, trace / "recovery-source-picker.png")
        # The disposable NTFS fixture is the first drive in the open list.
        guest.key("home")
        guest.key("ret")
        guest.key("ctrl+b")
        guest.wait_screen("Notes.txt", 90)
        guest.key("ctrl+c")
        guest.wait_screen("Copied and verified", 120)
        guest.key("ctrl+v")
        guest.wait_screen("Backup verified", 90)
        shutil.copyfile(guest.screenshot, trace / "recovery-verified.png")
        guest.click_text("Open desktop setup")
        guest.wait_screen("Choose how to use Ace OS", 60)
        guest.click(875, 475)
        guest.wait_screen("Open an app", 90)
        shutil.copyfile(guest.screenshot, trace / "live-lite.png")
        check_live_poweroff(guest, "USB")
    finally:
        guest.done()
    if hashlib.sha256(source.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError("Recovery changed the read-only source image")
    print("Exact candidate Recovery browse, copy and verify passed with unchanged NTFS source.", flush=True)


def check_live_poweroff(guest, medium):
    guest.send("system_powerdown")
    guest.proc.wait(120)
    shutdown = guest.serial.read_text(errors="replace")
    if "reboot: Power down" not in shutdown:
        raise RuntimeError(f"{medium} live guest exited without the kernel power-down marker")
    busy_storage = [
        line for line in shutdown.splitlines()
        if "busy" in line.casefold() and ("/run/shutdown/mounts" in line or "/dev/loop" in line)
    ]
    print(f"{medium} live guest reached kernel power-down.", flush=True)
    for line in busy_storage:
        print(f"{medium} live storage warning (#43): {line}", flush=True)
    if os.environ.get("ACE_QA_VERIFY_EXITRD") == "true":
        marker = "Ace exitrd QA: live root, medium and backing loop released."
        if busy_storage or marker not in shutdown:
            raise RuntimeError(f"The {medium} exitrd did not release the live storage cleanly")
        print(f"{medium} exitrd released the live root, medium and backing loop.", flush=True)


def open_install_review(guest):
    guest.click(400, 532)
    guest.wait_screen("Installation profile")
    guest.click(1228, 179)
    guest.key("down")
    guest.key("ret")
    guest.click(1186, 770)
    guest.wait_screen("review installation and create your account", 90)


with tempfile.TemporaryDirectory(prefix="ace-install-qa-") as tmp:
    folder = Path(tmp)
    subprocess.run(["qemu-img", "create", "-f", "qcow2", str(folder / "disk.qcow2"), "16G"], check=True)
    (folder / "vars.fd").write_bytes((firmware / "OVMF_VARS_4M.ms.fd").read_bytes())
    if options.candidate:
        disk = folder / "disk.qcow2"
        reference = folder / "blank.qcow2"
        shutil.copyfile(disk, reference)
        optical = Guest(folder, "optical")
        try:
            optical.wait_screen("Choose how to use Ace OS")
            print("UEFI optical boot reached the Ace setup chooser.", flush=True)
            x, y, height = optical.find_text("Utilities")
            optical.click(x, y + height // 2)
            optical.wait_screen("Hardware capabilities", 30)
            x, y, height = optical.find_text("Hardware capabilities")
            optical.click(x, y + height // 2)
            optical.wait_screen("Device capabilities", 45)
            shutil.copyfile(optical.screenshot, trace / "live-utilities.png")
            optical.key("alt+f4")
            optical.wait_screen("Choose how to use Ace OS", 30)
            optical.click_text("Utilities")
            optical.wait_screen("Hardware capabilities", 30)
            optical.click_text("Terminal")
            optical.wait_screen("Ace Terminal", 45)
            optical.wait_screen("ace@ace-os", 45)
            width, height = optical.snap()
            optical.click(width // 2, height // 2)
            optical.key("ctrl+u")
            optical.type("curl -fsS http://10.0.2.2:8088/ui-ready/terminal")
            optical.key("ret")
            optical.wait_ui("terminal", 30)
            shutil.copyfile(optical.screenshot, trace / "live-terminal.png")
            optical.key("alt+f4")
            optical.wait_screen("Choose how to use Ace OS", 30)
            open_install_review(optical)
            shutil.copyfile(optical.screenshot, trace / "optical-review.png")
            optical.key("esc")
            optical.wait_screen("Installation profile", 30)
            optical.click_text("Open live desktop")
            optical.wait_screen("Choose how to use Ace OS", 60)
            optical.click(400, 475)
            optical.wait_screen("storage", 90)
            shutil.copyfile(optical.screenshot, trace / "live-full.png")
            check_live_poweroff(optical, "Optical")
        finally:
            optical.done()
        subprocess.run(["qemu-img", "compare", str(disk), str(reference)], check=True)
        print("Cancelling the installer review left the disposable target unchanged.", flush=True)
        check_recovery(folder)
        (folder / "vars.fd").write_bytes((firmware / "OVMF_VARS_4M.ms.fd").read_bytes())
    live = Guest(folder, "installer")
    try:
        live.wait_screen("Choose how to use Ace OS")
        shutil.copyfile(live.screenshot, trace / "setup.png")
        open_install_review(live)
        shutil.copyfile(live.screenshot, trace / "installer-review.png")
        for field in (username, password, password, "ERASE"):
            live.type(field)
            if field != "ERASE":
                live.key("tab")
        # The pixel button is visible but its lettering is unreliable under OCR.
        # This fixture boots at 1280x800 with a blank disk and the review centred.
        live.wait_screen("Type ERASE to confirm this drive", 30)
        if live.snap() != (1280, 800):
            raise RuntimeError("Installer review moved outside the expected VM frame")
        live.click(785, 695)
        live.wait_screen("stage", 75)
        live.wait_screen("installation complete", 1200)
        live.click(380, 770)
        live.proc.wait(120)
    finally:
        live.done()

    subprocess.run(["qemu-img", "check", "-q", str(folder / "disk.qcow2")], check=True)
    guest = Guest(folder, "installed")
    try:
        guest.sign_in()
        try:
            guest.wait_screen("storage", 180)
        except RuntimeError:
            shutil.copyfile(guest.screenshot, trace / "failed-graphical-sign-in.png")
            guest.console_sign_in()
            guest.wait_screen(f"{username}@ace-os", 45, layout="6")
            print("Console sign-in accepted the installer password. Investigate the graphical greeter.", flush=True)
            raise
        shutil.copyfile(guest.screenshot, trace / "installed-desktop.png")
        print("Graphical sign-in passed on the installed disk without the ISO.", flush=True)
        guest.console_sign_in()
        time.sleep(4)
        if options.candidate:
            verifier = ("curl --fail http://10.0.2.2:8088/guest-update.py -o /tmp/ace-qa-update.py && "
                        f"sudo -S /usr/bin/python3 /tmp/ace-qa-update.py {options.baseline} {options.candidate}")
        else:
            verifier = (
                "cd /opt/ace-os; sudo -S /usr/bin/python3 -c 'from desktop import release_channel as r;"
                " result=r.check(); assert result[0],result;"
                ' assert result[1].get("available")=="0.1.11",result;'
                ' applied=r.check("0.1.11"); assert applied[0] and r.installed()=="0.1.11",applied;'
                ' print("ACE SIGNED UPDATE VERIFIED",file=open("/dev/ttyS0","w"))\''
            )
        guest.type(verifier)
        guest.key("ret")
        time.sleep(2)
        guest.type(password)
        guest.key("ret")
        guest.wait_serial("ACE SIGNED UPDATE VERIFIED", 420)
        if options.candidate:
            guest.type("sudo -n systemctl reboot")
            guest.key("ret")
            guest.proc.wait(120)
    finally:
        guest.done()

    if options.candidate:
        updated = Guest(folder, "updated")
        try:
            updated.sign_in()
            updated.wait_screen("storage", 180)
            shutil.copyfile(updated.screenshot, trace / "desktop.png")
            updated.console_sign_in()
            updated.wait_screen(f"{username}@ace-os", 45, layout="6")
            updated.type("curl --fail http://10.0.2.2:8088/guest-update.py -o /tmp/ace-qa-update.py && "
                         f"sudo -S /usr/bin/python3 /tmp/ace-qa-update.py {options.baseline} {options.candidate} readback")
            updated.key("ret")
            time.sleep(2)
            updated.type(password)
            updated.key("ret")
            updated.wait_serial(f"ACE QA POST-REBOOT VERIFIED: {options.candidate}", 90)
            store_lifecycle = os.environ.get("ACE_QA_STORE_LIFECYCLE") == "true"
            store_flag = " store-lifecycle" if store_lifecycle else ""
            updated.type("curl --fail http://10.0.2.2:8088/guest-ui.py -o /tmp/ace-ui.py && "
                         f"DISPLAY=:0 /usr/bin/python3 /tmp/ace-ui.py{store_flag} >/tmp/ace-ui.log 2>&1 &")
            updated.key("ret")
            time.sleep(3)
            updated.key("ctrl+alt+f7")
            for mode, colour in (("dark", "#1c1a20"), ("light", "#f3f0f4")):
                for app in ("files", "settings", "capabilities", "monitor", "store"):
                    timeout = 420 if store_lifecycle and (app, mode) == ("store", "light") else 45
                    try:
                        updated.wait_ui(f"{app}-{mode}", timeout)
                    except RuntimeError:
                        shutil.copyfile(updated.screenshot, trace / f"{app}-{mode}-failed.png")
                        updated.key("ctrl+alt+f3")
                        updated.type("sudo -n sh -c 'cat /tmp/ace-ui.log >/dev/ttyS0'")
                        updated.key("ret")
                        time.sleep(2)
                        raise
                    # The guest can map the window before X finishes switching
                    # back from its console VT. Wait for the rendered palette.
                    matches = ["-opaque", colour]
                    if app == "store":
                        # Populated Store cards use the panel surface and can cover most of the app background.
                        matches += ["-opaque", "#24212a" if mode == "dark" else "#e9e4eb"]
                    for attempt in range(12):
                        updated.snap()
                        coverage = subprocess.check_output([
                            "convert", str(updated.screenshot), "-fill", "white", *matches,
                            "-fill", "black", "+opaque", "white", "-format", "%[fx:mean]", "info:"
                        ], text=True)
                        if float(coverage) >= .10:
                            break
                        time.sleep(.5)
                    else:
                        raise RuntimeError(f"{app} {mode}: expected background {colour}, saw {coverage.strip()} coverage")
                    shutil.copyfile(updated.screenshot, trace / f"{app}-{mode}.png")
                    if (app, mode) != ("store", "light"):
                        updated.key("f8")

            updated.wait_desktop_palette("#24212a", "#1c1a20")
            for mode, panel, inactive in (("light", "#e9e4eb", "#f3f0f4"),
                                          ("dark", "#24212a", "#1c1a20")):
                updated.click(1090, 780)
                time.sleep(2)  # Let the 1.7-second ripple finish before clicking again.
                updated.wait_desktop_palette(panel, inactive)
                shutil.copyfile(updated.screenshot, trace / f"desktop-switch-{mode}.png")
                print(f"Taskbar click switched native title bar and panel to {mode}.", flush=True)

            if os.environ.get("ACE_QA_ACCOUNTS") == "true":
                second_password = secrets.token_hex(8)
                updated.key("ctrl+alt+f3")
                updated.wait_screen(f"{username}@ace-os", 45, layout="6")
                updated.type(f"sudo -k -S /usr/bin/python3 /tmp/ace-qa-update.py "
                             f"{options.baseline} {options.candidate} second-account")
                updated.key("ret")
                time.sleep(2)
                updated.type(password)
                updated.key("ret")
                updated.wait_screen("Disposable account password", 30, layout="6")
                updated.type(second_password)
                updated.key("ret")
                updated.wait_serial("ACE QA SECOND ACCOUNT READY", 45)
                updated.type("DISPLAY=:0 XDG_SEAT_PATH=/org/freedesktop/DisplayManager/Seat0 "
                             "/usr/bin/python3 /tmp/ace-ui.py accounts >/tmp/ace-accounts.log 2>&1 &")
                updated.key("ret")
                updated.key("ctrl+alt+f7")
                updated.click_text("Switch account", 60)
                updated.sign_in("secondqa", second_password, "second-account-greeter.png")
                updated.wait_screen("Choose your desktop layout", 90)
                shutil.copyfile(updated.screenshot, trace / "second-account-first-setup.png")
                updated.key("ret")
                updated.wait_screen("storage", 120)
                shutil.copyfile(updated.screenshot, trace / "second-account-desktop.png")
                print("Signed in to the second account through the Accounts switch button.", flush=True)
                _, height = updated.snap()
                updated.click(20, height - 20)
                updated.click_text("Sign out", 45)
                updated.wait_screen("Save your work in open apps", 45)
                # The modal focuses Cancel first. Tab cycles to the affirmative button.
                updated.key("tab")
                updated.key("spc")
                updated.sign_in(screenshot="return-to-first-greeter.png")
                updated.wait_screen("Ace QA Accounts session", 90)
                shutil.copyfile(updated.screenshot, trace / "first-account-resumed.png")
                print("Returned to the original account with its Accounts window still open.", flush=True)

            iga_version = os.environ.get("ACE_QA_IGA_VERSION")
            if iga_version:
                iga_offline = os.environ.get("ACE_QA_IGA_OFFLINE") == "true"
                iga_mode = "iga-offline" if iga_offline else "iga"
                iga_marker = "OFFLINE IGA" if iga_offline else "IGA UPGRADE"
                updated.key("ctrl+alt+f3")
                updated.wait_screen(f"{username}@ace-os", 45, layout="6")
                updated.type(f"sudo -S /usr/bin/python3 /tmp/ace-qa-update.py "
                             f"{options.baseline} {options.candidate} {iga_mode} {iga_version}")
                updated.key("ret")
                time.sleep(2)
                updated.type(password)
                updated.key("ret")
                updated.wait_serial(f"ACE QA {iga_marker} VERIFIED: {iga_version}", 675)
                updated.type("DISPLAY=:0 LIBGL_DEBUG=verbose glxinfo -B >/tmp/ace-iga-glx.log 2>&1")
                updated.key("ret")
                graphics = {
                    "egl": "QT_XCB_GL_INTEGRATION=xcb_egl ",
                    "software": "QT_XCB_GL_INTEGRATION=none QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu ",
                    "native-runtime": "LD_PRELOAD=" + ":".join(
                        "/usr/lib/x86_64-linux-gnu/" + library for library in
                        ("libstdc++.so.6", "libgcc_s.so.1", "libgbm.so.1", "libffi.so.8", "libzstd.so.1")) + " ",
                }.get(os.environ.get("ACE_QA_IGA_RENDERING"), "")
                command = "/opt/ace-os/iga/IGA/IGA" if graphics else "gio launch /usr/share/applications/ninja.acemedia.iga.desktop"
                updated.type(f"DISPLAY=:0 LIBGL_DEBUG=verbose {graphics}"
                             f"{command} http://10.0.2.2:8088/iga-check.html "
                             ">/tmp/ace-iga-qa.log 2>&1 &")
                updated.key("ret")
                updated.key("ctrl+alt+f7")
                try:
                    updated.wait_screen("Official IGA loaded this page", 120)
                except RuntimeError:
                    shutil.copyfile(updated.screenshot, trace / "official-iga-failed.png")
                    updated.key("ctrl+alt+f3")
                    updated.type("sudo -n sh -c 'cat /tmp/ace-iga-glx.log /tmp/ace-iga-qa.log >/dev/ttyS0'")
                    updated.key("ret")
                    time.sleep(2)
                    raise
                shutil.copyfile(updated.screenshot, trace / "official-iga.png")
                if not re.search(r'"GET /iga-check\.html HTTP/1\.[01]" 200 ', options.ui_log.read_text()):
                    raise RuntimeError("The IGA fixture was visible but the server did not record a successful request.")
                updated.key("alt+f4")

            if os.environ.get("ACE_QA_MEDIA") == "true":
                updated.key("ctrl+alt+f3")
                updated.wait_screen(f"{username}@ace-os", 45, layout="6")
                updated.type(f"sudo -S /usr/bin/python3 /tmp/ace-qa-update.py "
                             f"{options.baseline} {options.candidate} media")
                updated.key("ret")
                time.sleep(2)
                updated.type(password)
                updated.key("ret")
                # The preview and install each refresh the signed and Debian indexes.
                updated.wait_serial("ACE-MEDIA-PACKAGE-READY", 1200)
                for mode, background in (("dark", "#24212a"), ("light", "#f3f0f4")):
                    updated.type(f"DISPLAY=:0 /usr/bin/ace-media --theme {mode} &")
                    updated.key("ret")
                    updated.key("ctrl+alt+f7")
                    updated.wait_screen("Audio output", 75)
                    coverage = subprocess.check_output([
                        "convert", str(updated.screenshot), "-gravity", "center", "-crop", "480x320+0+0",
                        "-fill", "white", "-opaque", background, "-fill", "black", "+opaque", "white",
                        "-format", "%[fx:mean]", "info:"
                    ], text=True)
                    if float(coverage) < .10:
                        raise RuntimeError(f"Ace Media {mode} did not show the expected palette: {coverage}")
                    shutil.copyfile(updated.screenshot, trace / f"media-{mode}.png")
                    updated.key("alt+f4")
                    if mode == "dark":
                        updated.key("ctrl+alt+f3")

        finally:
            updated.done()

