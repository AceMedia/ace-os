#!/usr/bin/python3
"""Give NetworkManager the verified bootstrap connection for this live boot only."""
import os
from pathlib import Path
import re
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


if __name__ == "__main__":
    source = Path("/run/ace-netboot/desktop.conf")
    destination = Path("/run/NetworkManager/system-connections")
    os.umask(0o077)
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
