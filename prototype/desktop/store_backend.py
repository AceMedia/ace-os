"""Restricted package installer for the desktop preview."""
import grp
import json
import os
import pwd
import shutil
import socket
import struct
import subprocess
from pathlib import Path
from . import release_channel, update_activation
from .catalogue import APPS, MODULES, PACKAGE_NAME


def reply(ok, message):
    print(json.dumps([ok, message]), flush=True)


def update_packages(action):
    environment = {**os.environ, "DEBIAN_FRONTEND": "noninteractive", "LC_ALL": "C"}
    updated = subprocess.run(["apt-get", "-o", "APT::Update::Error-Mode=any", "update"],
                             capture_output=True, text=True, timeout=200, env=environment)
    if updated.returncode:
        return reply(False, (updated.stderr or updated.stdout).strip()[-500:])
    if action == "refresh-catalogue":
        return reply(True, "The signed APT catalogue is up to date.")
    upgrade = ["apt-get", "--with-new-pkgs", "--no-remove", "upgrade"]
    preview = subprocess.run([*upgrade[:1], "-s", *upgrade[1:]], capture_output=True,
                             text=True, timeout=100, env=environment)
    if preview.returncode:
        return reply(False, (preview.stderr or preview.stdout).strip()[-500:])
    names = [line.split()[1] for line in preview.stdout.splitlines() if line.startswith("Inst ")]
    if not names:
        return reply(True, "Your installed packages are up to date for this archive.")
    if action == "upgrade":
        before = update_activation.boot_package_versions()
        result = subprocess.run([*upgrade[:1], "-y", *upgrade[1:]], capture_output=True,
                                text=True, timeout=350, env=environment)
        if before != update_activation.boot_package_versions():
            update_activation.BOOT_PACKAGES_CHANGED.touch(mode=0o644)
        if result.returncode:
            return reply(False, (result.stderr or result.stdout).strip()[-500:])
    state = "Installed" if action == "upgrade" else "Available"
    suffix = f" and {len(names) - 12} more" if len(names) > 12 else ""
    reply(True, f"{state} package updates ({len(names)}) · {', '.join(names[:12])}{suffix}")


def package_admin(uid):
    # SO_PEERCRED supplies the UID; look up current membership on each request.
    try:
        user = pwd.getpwuid(uid)
        if Path("/etc/ace-os/installed").is_file():
            return grp.getgrnam("sudo").gr_gid in os.getgrouplist(user.pw_name, user.pw_gid)
        # The live and legacy VM fixtures use their provisioned preview account.
        return user.pw_name == "ace"
    except (KeyError, OSError):
        return False


def main():
    with socket.socket(fileno=os.dup(0)) as peer:
        peer.settimeout(8)
        _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        with peer.makefile("rb") as stream:
            request = stream.readline(512)
    if not package_admin(uid):
        return reply(False, "Package changes and update checks require an Ace administrator account.")
    action, key = json.loads(request)
    update_action = action in ("refresh", "upgrade", "refresh-catalogue") and key == ""
    app_action = action in ("install", "remove") and isinstance(key, str) and PACKAGE_NAME.fullmatch(key) and not key.startswith("ace-")
    media_action = action in ("preview-media", "install-media") and key == "ace-os-media"
    module_action = action == "remove-module" and isinstance(key, str) and key in MODULES
    release_action = action == "check-ace" and key == "" or (
        action == "install-ace" and isinstance(key, str) and release_channel.VERSION.fullmatch(key)
    )
    iga_action = action == "install-iga-update" and isinstance(key, str) and release_channel.VERSION.fullmatch(key)
    if not (update_action or app_action or module_action or release_action or media_action or iga_action):
        return reply(False, "Unknown Ace package request.")
    installed = Path("/etc/ace-os/installed-vm").is_file()
    persistent = ("persistence-label=ACE_DESKTOP_RW" in Path("/proc/cmdline").read_text().split()
                  and shutil.disk_usage("/").total >= 8 * 1024**3)
    if not (installed or persistent):
        return reply(False, "Start the persistent desktop or installed VM to manage apps.")
    if release_action:
        return reply(*release_channel.check(key))
    if iga_action:
        return reply(*release_channel.update_iga(key))
    if media_action:
        return reply(*release_channel.manage_media(install=action == "install-media"))
    if update_action:
        return update_packages(action)
    if action in ("remove", "remove-module"):
        # dpkg refuses to break reverse dependencies and only removes this package.
        metadata = subprocess.run(["dpkg-query", "-W", "-f=${Essential} ${Protected} ${Priority}", "--", key],
                                  capture_output=True, text=True, timeout=10)
        if metadata.returncode or set(metadata.stdout.split()) & {"yes", "required", "important"}:
            return reply(False, "Ace Store cannot remove a protected or missing package.")
        result = subprocess.run(["dpkg", "--remove", "--", key], capture_output=True,
                                text=True, timeout=200)
        if result.returncode:
            return reply(False, (result.stderr or result.stdout).strip()[-450:])
        name = MODULES[key] if module_action else APPS.get(key, (key,))[0]
        return reply(True, f"{name} removed.")
    architecture = subprocess.check_output(["dpkg", "--print-architecture"], text=True, timeout=10).strip()
    commands = [
        ["apt-get", "-o", "APT::Update::Error-Mode=any", "update"],
        ["apt-get", "-y", "--no-remove", "--no-install-recommends", "install", "--", f"{key}:{architecture}"],
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True, timeout=200,
                                env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})
        if result.returncode:
            return reply(False, (result.stderr or result.stdout).strip()[-450:])
    reply(True, f"{APPS.get(key, (key,))[0]} installed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        reply(False, str(error))
