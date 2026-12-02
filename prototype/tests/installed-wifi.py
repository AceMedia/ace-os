"""Check that disk setup retains only its active authenticated network."""
import importlib.util
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from unittest.mock import patch

from gi.repository import GLib

path = Path(__file__).resolve().parents[2] / "scripts/import-live-wifi.py"
spec = importlib.util.spec_from_file_location("ace_wifi", path)
wifi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wifi)


def read_profile(file):
    profile = GLib.KeyFile()
    profile.load_from_file(str(file), GLib.KeyFileFlags.NONE)
    return profile


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    source = root / "ace-netboot.nmconnection"
    target = root / "installed.nmconnection"
    other = root / "unrelated.nmconnection"
    other.write_text("unrelated credential")
    # Run as root to exercise real ownership checks. Ordinary users can run
    # the same cases without changing ownership of anything on their system.
    fstat = os.fstat
    def owned(fd):
        if not os.geteuid():
            return fstat(fd)
        info = list(fstat(fd))
        info[4] = 0
        return os.stat_result(info)

    with patch.object(wifi.os, "fstat", owned):
        for security, password in [("WPA-PSK", "  psk=" + "ac" * 32),
                                   ("SAE", "  sae_password=" + "fixture ünicode".encode().hex()),
                                   ("NONE", "")]:
            data = wifi.connection("  ssid=416365\n  key_mgmt=" + security + "\n" + password)
            source.write_text(data + "\n[vpn-secrets]\nunrelated=another private profile value\n")
            source.chmod(0o600)
            identity = read_profile(source).get_string("connection", "uuid")
            with patch.object(wifi.subprocess, "check_output", return_value=f"{identity}:{other}\n"):
                wifi.stage_for_install(target, source)
                assert not target.exists()
            with patch.object(wifi.subprocess, "check_output", return_value=f"{identity}:{source}\n"):
                wifi.stage_for_install(target, source)
            installed = read_profile(target)
            assert installed.get_string("connection", "uuid") == identity
            assert installed.get_boolean("connection", "autoconnect")
            assert stat.S_IMODE(target.stat().st_mode) == 0o600
            assert other.read_text() not in target.read_text()
            assert not installed.has_group("vpn-secrets")
            # Real NetworkManager parses and serialises the installed keyfile,
            # including the Unicode SAE credential, without any system changes.
            out = subprocess.run(["nmcli", "--offline", "connection", "modify",
                                  "connection.autoconnect", "yes"], input=target.read_bytes(),
                                 capture_output=True, check=True).stdout
            checked = GLib.KeyFile()
            checked.load_from_data(out.decode(), len(out), GLib.KeyFileFlags.NONE)
            if security != "NONE":
                assert checked.get_string("wifi-security", "psk") == installed.get_string("wifi-security", "psk")
            assert checked.get_string("connection", "uuid") == identity
            target.unlink()

        source.chmod(0o644)
        try:
            wifi.stage_for_install(target, source)
            raise AssertionError("accepted a non-private source")
        except ValueError:
            pass
        source.unlink()
        wifi.stage_for_install(target, source)
        assert not target.exists()
        source.symlink_to(other)
        try:
            wifi.stage_for_install(target, source)
            raise AssertionError("followed a symlink")
        except OSError:
            pass

print("Passed active UUID and file selection, WPA2/SAE/open, nmcli keyfile parsing and private permissions.")
