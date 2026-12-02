"""Decide what remains to be activated after a package transaction."""
from pathlib import Path
import subprocess

VERSION_FILE = Path(__file__).with_name("desktop-version")
REBOOT_REQUIRED = Path("/run/reboot-required")
BOOT_PACKAGES_CHANGED = Path("/run/ace-os-restart-recommended")


def desktop_version():
    try:
        return VERSION_FILE.read_text().strip()
    except FileNotFoundError:
        return ""


def pending(running):
    if REBOOT_REQUIRED.exists():
        return "restart", "The system has requested a restart to finish installing updates."
    if BOOT_PACKAGES_CHANGED.exists():
        return "restart", "Updated system components will load at the next start. A restart is recommended."
    current = desktop_version()
    if current and current != running:
        return "apply", f"Ace {current} is installed. Reload the desktop to apply it."
    return "", ""


def boot_package_versions():
    patterns = ["linux-image-*", "systemd", "systemd-sysv", "intel-microcode", "amd64-microcode", "firmware-*"]
    query = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status} ${binary:Package} ${Version}\\n", *patterns],
                           capture_output=True, text=True, timeout=15)
    if query.returncode not in (0, 1):
        raise RuntimeError("Could not read installed system package versions.")
    return {parts[1]: parts[2] for line in query.stdout.splitlines()
            if len(parts := line.split()) == 3 and parts[0] == "installed"}
