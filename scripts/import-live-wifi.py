#!/usr/bin/python3
"""Pass the authenticated bootstrap Wi-Fi profile to NetworkManager and disk setup."""
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import uuid

from gi.repository import GLib


def connection(config):
    fields = dict(line.strip().split("=", 1) for line in config.splitlines()
                  if line.startswith("  ") and "=" in line)
    ssid = bytes.fromhex(fields["ssid"])
    if not 1 <= len(ssid) <= 32:
        raise ValueError("Invalid network name length")
    profile = GLib.KeyFile()
    profile.set_string("connection", "id", "Ace setup Wi-Fi")
    profile.set_string("connection", "uuid", str(uuid.uuid4()))
    profile.set_string("connection", "type", "wifi")
    profile.set_integer_list("wifi", "ssid", list(ssid))
    profile.set_boolean("wifi", "hidden", True)
    security = fields["key_mgmt"]
    if security == "WPA-PSK" and re.fullmatch("[a-f0-9]{64}", fields.get("psk", "")):
        profile.set_string("wifi-security", "key-mgmt", "wpa-psk")
        profile.set_string("wifi-security", "psk", fields["psk"])
    elif security == "SAE":
        profile.set_string("wifi-security", "key-mgmt", "sae")
        profile.set_string("wifi-security", "psk", bytes.fromhex(fields["sae_password"]).decode())
    elif security != "NONE":
        raise ValueError("Unsupported Wi-Fi security")
    for group in ("ipv4", "ipv6"):
        profile.set_string(group, "method", "auto")
    return profile.to_data()[0]


def stage_for_install(destination, source=Path("/run/NetworkManager/system-connections/ace-netboot.nmconnection")):
    """Keep only the bootstrap keyfile active when the user starts installation."""
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return
    with os.fdopen(fd, "r") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
            raise ValueError("The setup Wi-Fi profile has unexpected permissions.")
        data = stream.read(8193)
    if len(data) > 8192:
        raise ValueError("The setup Wi-Fi profile is too large.")
    profile = GLib.KeyFile()
    profile.load_from_data(data, len(data.encode()), GLib.KeyFileFlags.NONE)
    identity = str(uuid.UUID(profile.get_string("connection", "uuid")))
    if profile.get_string("connection", "type") != "wifi":
        raise ValueError("Unexpected setup connection type.")
    active = subprocess.check_output(
        ["nmcli", "--wait", "5", "-t", "-f", "UUID,FILENAME", "connection", "show", "--active"],
        text=True, timeout=8)
    if f"{identity}:{source}" not in active.splitlines():
        return
    installed = GLib.KeyFile()
    for group, keys in {"connection": ("id", "uuid", "type"), "wifi": ("ssid", "hidden"),
                        "wifi-security": ("key-mgmt", "psk"), "ipv4": ("method",),
                        "ipv6": ("method",)}.items():
        if profile.has_group(group):
            for key in keys:
                installed.set_value(group, key, profile.get_value(group, key))
    installed.set_boolean("connection", "autoconnect", True)
    with destination.open("x", encoding="utf-8") as output:
        os.fchmod(output.fileno(), 0o600)
        output.write(installed.to_data()[0])


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) == 3 and sys.argv[1] == "--stage-install":
        try:
            stage_for_install(Path(sys.argv[2]))
        except (GLib.Error, ValueError, OSError, subprocess.SubprocessError):
            raise SystemExit("Could not prepare the setup Wi-Fi connection. Check the network and retry before erasing.")
        sys.exit(0)
    if len(sys.argv) != 1:
        raise SystemExit("Usage: import-live-wifi [--stage-install PRIVATE_FILE]")
    source = Path("/run/ace-netboot/desktop.conf")
    destination = Path("/run/NetworkManager/system-connections")
    try:
        data = connection(source.read_text())
        destination.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=destination, delete=False) as temp:
            temp.write(data)
        os.replace(temp.name, destination / "ace-netboot.nmconnection")
    except (ValueError, KeyError):
        raise SystemExit("Choose the Wi-Fi network again in Ace network settings.")
    finally:
        source.unlink(missing_ok=True)
