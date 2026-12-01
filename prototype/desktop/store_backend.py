"""Restricted package installer for the desktop preview."""
import json
import os
import pwd
import shutil
import socket
import struct
import subprocess
import sys
from pathlib import Path
from .catalogue import APPS


def reply(ok, message):
    print(json.dumps([ok, message]), flush=True)


def main():
    with socket.socket(fileno=os.dup(0)) as peer:
        peer.settimeout(8)
        _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid != pwd.getpwnam("ace").pw_uid:
            return
        with peer.makefile("rb") as stream:
            action, key = json.loads(stream.readline(512))
    if action not in ("install", "remove") or not isinstance(key, str) or key not in APPS:
        return reply(False, "App is not in the Ace catalogue.")
    installed = Path("/etc/ace-os/installed-vm").is_file()
    persistent = ("persistence-label=ACE_DESKTOP_RW" in Path("/proc/cmdline").read_text().split()
                  and shutil.disk_usage("/").total >= 8 * 1024**3)
    if not (installed or persistent):
        return reply(False, "Start the persistent desktop or installed VM to manage apps.")
    if action == "remove":
        # dpkg refuses to break reverse dependencies and only removes this package.
        result = subprocess.run(["dpkg", "--remove", key + ":amd64"], capture_output=True,
                                text=True, timeout=200)
        if result.returncode:
            return reply(False, (result.stderr or result.stdout).strip()[-450:])
        return reply(True, f"{APPS[key][0]} removed.")
    commands = [
        ["apt-get", "-o", "Acquire::Check-Valid-Until=false", "update"],
        ["apt-get", "-y", "--no-remove", "--no-install-recommends", "install", key + ":amd64"],
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True, timeout=200,
                                env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})
        if result.returncode:
            return reply(False, (result.stderr or result.stdout).strip()[-450:])
    reply(True, f"{APPS[key][0]} installed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        reply(False, str(error))
