"""Check the desktop wallpaper, update timers and Steam defaults on a private X display."""
from pathlib import Path
import queue
import runpy
import shutil
import tarfile
import sys
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import steam_setup, theme, updates, wallpaper, wallpaper_status
from install_profiles import recommendations, valid_selection

if wallpaper.Image is not None:
    with tempfile.TemporaryDirectory() as directory:
        picture = Path(directory) / "wallpaper.png"
        source = wallpaper.Image.new("RGB", (80, 40), "orange")
        source.paste("purple", (10, 10, 70, 30))
        source.save(picture)
        with patch.object(wallpaper.ImageTk, "PhotoImage", side_effect=lambda image, **kw: image):
            centred = wallpaper.picture_for_canvas(None, picture, (60, 20), "Centre")
            assert centred.size == (60, 20)
            assert centred.getpixel((0, 0)) == (128, 0, 128)
            assert centred.getpixel((59, 19)) == (128, 0, 128)
            assert wallpaper.picture_for_canvas(None, picture, (60, 80), "Centre").size == (60, 40)
            assert wallpaper.picture_for_canvas(None, picture, (100, 80), "Centre").size == (80, 40)
            assert wallpaper.picture_for_canvas(None, picture, (60, 60), "Fit").size == (60, 30)
            assert wallpaper.picture_for_canvas(None, picture, (60, 60), "Fill").size == (60, 60)

with tempfile.TemporaryDirectory() as folder:
    def check_steam_setup(window):
        window.after(220, window.quit)
        original_loop(window)
        box = window.winfo_children()[0]
        label = box.winfo_children()[0]
        assert "1.5 GB available" in window.getvar(label["textvariable"])
        actions = box.winfo_children()[2]
        log = next(widget for widget in actions.winfo_children() if widget["text"] == "VIEW LOG")
        log.invoke()
        assert "created when Steam starts" in window.getvar(label["textvariable"])
        window.destroy()

    original_loop = tk.Tk.mainloop
    with (patch.object(tk.Tk, "mainloop", check_steam_setup),
          patch.object(steam_setup.Path, "home", return_value=Path(folder)),
          patch.object(steam_setup.shutil, "disk_usage", return_value=SimpleNamespace(free=1_500_000_000)),
          patch.object(steam_setup.subprocess, "Popen") as launch):
        steam_setup.first_launch("/usr/games/steam", [])
        launch.assert_not_called()

available = {"iga", "steam", "ge-proton", "blender", "kdenlive", "audacity"}
assert "ge-proton" not in recommendations("full", [], available)
assert "ge-proton" in recommendations("full", ["steam"], available)
assert "ge-proton" not in recommendations("full", ["steam"], available - {"ge-proton"})
assert "kdenlive" in recommendations("full", ["blender"], available)
assert "audacity" in recommendations("full", ["kdenlive"], available)
assert not valid_selection("full", ["ge-proton"])
assert valid_selection("full", ["steam"]) and valid_selection("full", ["steam", "ge-proton"])
browsers = {"iga", "firefox-esr"}
assert set(recommendations("full", [], browsers)) == {"iga"}
assert set(recommendations("full", [], {"firefox-esr"})) == {"firefox-esr"}
assert not recommendations("full", ["firefox-esr"], browsers)
assert not recommendations("console", ["steam"], available | browsers)


with tempfile.TemporaryDirectory() as temp, patch.object(Path, "home", return_value=Path(temp)):
    home = Path(temp)
    debian = home / ".steam/debian-installation"
    assert steam_setup.client_root() == debian
    native = home / ".local/share/Steam"
    native.mkdir(parents=True)
    (native / "steam.sh").touch()
    assert steam_setup.client_root() == native
    debian.mkdir(parents=True)
    (debian / "steam.sh").touch()
    assert steam_setup.client_root() == debian
    (debian.parent / "root").symlink_to(native)
    assert steam_setup.client_root() == native

gaming = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ace-gaming.py"))
ge = gaming["install_ge"]
with tempfile.TemporaryDirectory() as temp:
    base = Path(temp)
    release = base / "upstream-tool-folder"
    release.mkdir()
    (release / "compatibilitytool.vdf").write_text('"compatibilitytools" {}')
    archive = base / "tool.tar.gz"
    with tarfile.open(archive, "w:gz") as payload:
        payload.add(release, arcname=release.name)
    steam = base / "native-steam"
    transfers = []
    def supply(url, target, algorithm, checksum):
        transfers.append((url, algorithm, checksum))
        shutil.copyfile(archive, target)
    with patch.object(steam_setup, "client_root", return_value=steam), \
            patch.dict(ge.__globals__, {"download": supply}), \
            patch.object(gaming["platform"], "machine", return_value="x86_64"):
        if hasattr(tarfile, "data_filter"):
            ge()
            ge()
            assert len(transfers) == 1
            assert (steam / "compatibilitytools.d" / gaming["GE"] / "compatibilitytool.vdf").is_file()
        else:
            try:
                ge()
            except ValueError as error:
                assert "filtered archive extraction" in str(error)
            else:
                raise AssertionError("GE-Proton setup must require filtered archive extraction")
            assert not transfers and not steam.exists()

source = '''"InstallConfigStore" { "Software" { "Valve" { "Steam" {
    "CompatToolMapping" { "123" { "name" "custom" } }
} } } }'''
configured = steam_setup.valve_default_config(source)
assert '"0"' in configured and '"proton_experimental"' in configured
assert '"123" { "name" "custom" }' in configured
assert steam_setup.valve_default_config(configured) == configured
assert steam_setup.valve_default_config(source[:-1]) == source[:-1]
for unsupported in (source + '\n"unterminated', '#base "shared.vdf"\n' + source):
    assert steam_setup.valve_default_config(unsupported) == unsupported

no_mapping = '"InstallConfigStore" { "Software" { "Valve" { "Steam" { } } } }'
assert '"CompatToolMapping"' in steam_setup.valve_default_config(no_mapping)
with tempfile.TemporaryDirectory() as temp:
    config = Path(temp, "config/config.vdf")
    config.parent.mkdir()
    config.write_text(source)
    with patch.object(steam_setup, "client_root", return_value=Path(temp)), \
            patch.object(steam_setup.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
        steam_setup.ensure_valve_default()
    assert config.read_text() == source
    with patch.object(steam_setup, "client_root", return_value=Path(temp)), \
            patch.object(steam_setup.subprocess, "run", return_value=SimpleNamespace(returncode=1)):
        steam_setup.ensure_valve_default()
    assert config.read_text() == configured

scheduled, checks = [], []
engine = updates.Updates.__new__(updates.Updates)
def queue_check(timeout, callback):
    scheduled.append((timeout, callback))
    return len(scheduled)

engine.root = SimpleNamespace(after=queue_check)
engine.check_release = lambda: checks.append("signed channel")
engine.active = True
engine.schedule_release()
assert checks == [] and scheduled[-1][0] == 30_000
engine.active = False
scheduled[-1][1]()
assert checks == ["signed channel"] and scheduled[-1][0] == 3_600_000

engine.reconnect_check = None
engine.active = True
engine.on_reconnect()
queued = len(scheduled)
engine.on_reconnect()
assert len(scheduled) == queued and scheduled[-1][0] == 3_000
scheduled[-1][1]()
assert len(scheduled) == queued + 1 and checks == ["signed channel"]
engine.active = False
scheduled[-1][1]()
assert checks == ["signed channel", "signed channel"] and engine.reconnect_check is None

root = tk.Tk()
engine.root = root
root.ace_status = tk.StringVar(root)
notices = []
root.ace_status.trace_add("write", lambda *_: notices.append(root.ace_status.get()))
engine.responses = queue.SimpleQueue()
engine.release_text = tk.StringVar(root)
engine.release_available = tk.StringVar(root)
engine.announced_release = ""
engine.iga_text = tk.StringVar(root)
engine.iga_available = ""
engine.announced_iga = ""
engine.update_actions = lambda: None
for _ in range(2):
    engine.responses.put(("check-ace", None, None, (True, {"installed": "0.1.12", "available": "0.1.13"})))
    engine.poll()
assert notices == ["Signed Ace update 0.1.13 available"]
assert engine.release_available.get() == "0.1.13"

canvas = tk.Canvas(root, highlightthickness=0)
canvas.pack(expand=True, fill="both")
preferences = SimpleNamespace(values={
    "wallpaper_status": True, "wallpaper_status_motion": True,
    "wallpaper_status_contrast": True, "wallpaper_status_position": "Centre",
})
fields = tuple((label, ("Long CPU name " * 17 if label == "CPU" else "12.8 GiB available"))
               for label in wallpaper_status.FIELD_COLOURS)
with patch.object(wallpaper_status, "system_fields", return_value=fields):
    wallpaper_status.attach(canvas, preferences)
    for mode, size in (("dark", (1280, 800)), ("light", (390, 600))):
        theme.apply(root, mode)
        root.geometry(f"{size[0]}x{size[1]}")
        end = time.monotonic() + .55
        while time.monotonic() < end:
            root.update()
            time.sleep(.015)
        labels = canvas.find_withtag("status-label")
        values = canvas.find_withtag("status-value")
        assert len(labels) == len(values) == 13
        assert len({canvas.itemcget(item, "fill") for item in labels}) == 4
        assert all(canvas.itemcget(item, "fill") != theme.INK for item in values)
        assert any(canvas.itemcget(item, "text").endswith("…") for item in values)
        for item in (*labels, *values):
            x0, y0, x1, y1 = canvas.bbox(item)
            assert 0 <= x0 < x1 <= size[0] and 0 <= y0 < y1 <= size[1]
root.destroy()
print("Steam VDF preservation, hourly signed checks and wallpaper colours and bounds passed")

