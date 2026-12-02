"""Validate Ace Greeter GTK CSS and the administrator's sign-in preference."""
import configparser
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree
from unittest.mock import patch

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gtk

repo = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo / "prototype"))
from desktop import login_configuration

Gtk.init([])
with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    subprocess.run(["bash", str(repo / "scripts/install-greeter-style.sh"), str(root)], check=True)
    css = root / "usr/share/themes/Ace-Greeter/gtk-3.0/gtk.css"
    wordmark = css.with_name("ace-os-wordmark.svg")
    mark = ElementTree.parse(wordmark).getroot()
    os_mark = mark.find("{*}g[@id='os']")
    assert os_mark.attrib["aria-label"] == "OS" and len(os_mark.findall("{*}path")) == 2
    ace = next(line for line in wordmark.read_bytes().splitlines() if line.startswith(b"<path "))
    assert hashlib.sha256(ace).hexdigest() == (
        "f83e31525f64c439626818d3a44788ed169ee95a1770f53c11e7a68f08a2b247"
    )
    errors = []
    provider = Gtk.CssProvider()
    provider.connect("parsing-error", lambda _, section, error: errors.append(error.message))
    provider.load_from_path(str(css))
    assert not errors, errors
    config = configparser.ConfigParser()
    config.read(root / "etc/lightdm/lightdm-gtk-greeter.conf.d/60-ace-style.conf")
    background = config["greeter"]["background"]
    pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(root / background.lstrip("/")))
    channels = pixbuf.get_n_channels()
    pixels = pixbuf.get_pixels()
    stride = pixbuf.get_rowstride()
    for left, right, colour in ((650, 780, b"\xf3\x95\x10"), (805, 878, b"\xf6\xf1\xf7")):
        assert any(pixels[y * stride + x * channels:y * stride + x * channels + 3] == colour
                   for y in range(350, 425) for x in range(left, right)), colour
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

