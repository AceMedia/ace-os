"""Validate Ace Greeter GTK CSS and the administrator's sign-in preference."""
import configparser
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

repo = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo / "prototype"))
from desktop import login_configuration

Gtk.init([])
with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    subprocess.run(["bash", str(repo / "scripts/install-greeter-style.sh"), str(root)], check=True)
    css = root / "usr/share/themes/Ace-Greeter/gtk-3.0/gtk.css"
    errors = []
    provider = Gtk.CssProvider()
    provider.connect("parsing-error", lambda _, section, error: errors.append(error.message))
    provider.load_from_path(str(css))
    assert not errors, errors
    config = configparser.ConfigParser()
    config.read(root / "etc/lightdm/lightdm-gtk-greeter.conf.d/60-ace-style.conf")
    background = config["greeter"]["background"]
    assert (root / background.lstrip("/")).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert not config["greeter"].getboolean("hide-user-image")
    target = root / "etc/lightdm/lightdm.conf.d/60-ace-account-list.conf"
    target.parent.mkdir()
    with patch.object(login_configuration, "CONFIG", target), \
         patch.object(login_configuration.os, "geteuid", return_value=0):
        assert login_configuration.read_mode() == "manual"
        login_configuration.set_mode("list")
        assert login_configuration.read_mode() == "list"
        assert target.stat().st_mode & 0o777 == 0o644
        login_configuration.set_mode("manual")
        assert login_configuration.read_mode() == "manual"
        with patch.object(login_configuration.os, "geteuid", return_value=1000):
            try:
                login_configuration.set_mode("list")
            except ValueError:
                pass
            else:
                raise AssertionError("Unprivileged account list change")
        assert login_configuration.read_mode() == "manual"
print("GTK greeter style, packaged background and admin-only sign-in preference passed.")

