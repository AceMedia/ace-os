"""Privileged installer limited to a fresh, explicitly marked QEMU disk."""
import collections
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import struct
import subprocess

from install_profiles import valid_selection, validate_account

MARKER = Path("/sys/firmware/qemu_fw_cfg/by_name/opt/ace/installer/raw")
SERIAL = "ACE-INSTALL-VM"
PHYSICAL_TARGETS = Path("/opt/ace-os/physical_targets.py")
PHYSICAL_RUNNER = Path("/opt/ace-os/install-to-uefi-target.sh")


def physical_disks():
    if not PHYSICAL_TARGETS.is_file() or not PHYSICAL_RUNNER.is_file():
        return []
    return [dict(disk, path=disk["device"], size=disk["size_bytes"])
            for disk in json.loads(run("/usr/bin/python3", str(PHYSICAL_TARGETS), "list"))
            if disk["eligible"]]


def report(kind, payload):
    print(json.dumps([kind, payload]), flush=True)


def run(*command):
    return subprocess.check_output(command, text=True, timeout=8)


def eligible_disks():
    if ("ace.install=1" not in Path("/proc/cmdline").read_text().split()
            or not MARKER.is_file() or MARKER.read_bytes().rstrip(b"\0") != b"disposable"
            or not Path("/sys/firmware/efi").is_dir()):
        return []
    result = json.loads(run("lsblk", "-Jbpo", "NAME,PATH,TYPE,SIZE,RO,MOUNTPOINTS,SERIAL"))
    candidates = []
    for disk in result["blockdevices"]:
        path = disk["path"]
        if (disk["type"] == "disk" and re.fullmatch(r"/dev/vd[a-z]", path)
                and (disk.get("serial") or "").strip() == SERIAL
                and disk["size"] >= 9 * 1024**3 and not disk["ro"]
                and not any(disk["mountpoints"] or []) and not disk.get("children")
                and stat.S_ISBLK(os.stat(path).st_mode)):
            signatures = json.loads(run("wipefs", "--no-act", "--json", path))
            if not signatures.get("signatures"):
                candidates.append({"path": path, "size": disk["size"], "serial": SERIAL})
    return candidates


def install(target, profile, apps):
    report("progress", "Checking the selected VM disk…")
    if target not in {entry["path"] for entry in eligible_disks()}:
        report("error", "The selected disk is no longer an empty Ace VM target.")
        return
    command = ["/bin/bash", "/opt/ace-os/install-to-vm-target.sh", target, profile, *apps]
    run_install(command, "Ace AIO OS is installed. Shut down the VM, then start it from the new disk.")


def install_physical(target, profile, apps, account):
    identity, username, password = account
    validate_account(username, password)
    if not any(disk["path"] == target and disk["identity"] == identity for disk in physical_disks()):
        report("error", "The selected drive changed or became unavailable. Refresh the drive list.")
        return
    command = ["/bin/bash", str(PHYSICAL_RUNNER), target, profile, identity, username, *apps]
    run_install(command, "Installation complete. Shut down, remove the installation media and boot the selected drive.",
                f"ERASE {identity}\n{password}\n", password)


def run_install(command, completion, input_data=None, password=None):
    stage = ""
    tail = collections.deque(maxlen=6)
    with subprocess.Popen(command, stdin=subprocess.PIPE if input_data else None,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
        if input_data:
            try:
                proc.stdin.write(input_data)
                proc.stdin.close()
            except BrokenPipeError:
                pass
        for line in proc.stdout:
            if password:
                line = line.replace(password, "[redacted]")
            entry = re.fullmatch(r"ACE_STAGE (\d+)/(\d+) (.+)", line.rstrip())
            if entry:
                number, total = map(int, entry.groups()[:2])
                stage = entry[3]
                tail.clear()
                report("stage", [number, total, stage])
            elif line.startswith("ACE_PHASE "):
                report("progress", line.removeprefix("ACE_PHASE ").strip())
            else:
                tail.append(line.strip())
        if proc.wait() != 0:
            location = f" during {stage[0].lower()}{stage[1:]}" if stage else ""
            detail = " ".join(tail)[-400:].strip()
            report("error", f"Installation stopped{location} (exit {proc.returncode}). {detail}".rstrip())
            return
    report("done", completion)


def main():
    with socket.socket(fileno=os.dup(0)) as peer:
        peer.settimeout(10)
        _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid != pwd.getpwnam("ace").pw_uid:
            return
        with peer.makefile("rb") as reader:
            request = json.loads(reader.readline(8192))
    if not isinstance(request, list) or len(request) not in (2, 3, 4, 5):
        report("error", "Invalid installer request.")
        return
    action, target = request[:2]
    profile = request[2] if len(request) >= 3 else "full"
    apps = request[3] if len(request) >= 4 else []
    if action == "disks":
        virtual = eligible_disks()
        report("disks", virtual if virtual else physical_disks())
    elif (action == "install-physical" and isinstance(target, str) and valid_selection(profile, apps)
          and len(request) == 5 and isinstance(request[4], list) and len(request[4]) == 3
          and all(isinstance(item, str) for item in request[4])):
        install_physical(target, profile, apps, request[4])
    elif action == "install" and len(request) <= 4 and isinstance(target, str) and valid_selection(profile, apps):
        install(target, profile, apps)
    else:
        report("error", "Invalid installer request.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as error:
        report("error", str(error))
