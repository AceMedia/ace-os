import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import launcher, xdg_apps

with tempfile.TemporaryDirectory() as folder:
    data = Path(folder)
    entries = data / "applications"
    entries.mkdir()
    file = entries / "fixture.desktop"
    def write(name, extra=""):
        file.write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec=fixture\n{extra}")
    write("Fixture original")
    env = {"XDG_DATA_HOME": str(data), "XDG_DATA_DIRS": str(data / "empty")}
    with patch.dict(os.environ, env), patch.object(xdg_apps.shutil, "which", return_value="/usr/bin/gio"):
        first = list(xdg_apps.applications())
        assert first[0][0] == "Fixture original"
        assert list(xdg_apps.applications()) == first
        assert xdg_apps.read_entry.cache_info().hits == 1
        write("Fixture edited")
        assert list(xdg_apps.applications())[0][0] == "Fixture edited"
        write("Hidden", "Hidden=true\n")
        assert not list(xdg_apps.applications())
        file.unlink()
        assert not list(xdg_apps.applications())

root = tk.Tk()
root.geometry("420x380")
status = tk.StringVar(root)
apps = [("Alpha", "First application", ("true",)), ("Beta", "Second application", ("true",))]
with patch.object(launcher, "available_apps", return_value=apps), \
     patch.object(launcher, "tile_icon", wraps=launcher.tile_icon) as images:
    view = launcher.TileLauncher(root, status, None, [], [])
    view.pack(fill="both", expand=True)
    root.update()
    first_count = images.call_count
    for query in ("alpha", "", "alpha", "", "alpha"):
        view.search.set(query)
        root.update()
    assert len(view.matches) == 1 and view.matches[0][0] == "Alpha"
    assert images.call_count == first_count
    matching_tile = view.buttons[0]
    for query in ("  ALPHA  ", "alp", "alpha"):
        view.search.set(query)
        root.update()
        assert view.buttons[0] is matching_tile and matching_tile.winfo_exists()
    view.destroy()
with patch.object(launcher, "available_apps", return_value=apps) as scan, \
     patch.object(launcher, "launch_app") as launch:
    for mode in ("dark", "light"):
        launcher.t.apply(root, mode)
        view = launcher.Launcher(root, status)
        view.pack(fill="x")
        root.update()
        assert isinstance(view.entry, ttk.Entry)
        assert view.results["selectforeground"] == launcher.t.ON_ACCENT
        assert view.results["highlightbackground"] == launcher.t.LINE
        count = scan.call_count
        for search in ("b", "be", "bet", "beta"):
            view.search.set(search)
        assert scan.call_count == count
        view.refresh_catalogue()
        assert scan.call_count == count + 1
        assert view.results.curselection() == (0,)
        assert view.results.index("active") == 0
        view.launch()
        launch.assert_called_with(apps[1], status, None)
        view.search.set("no match")
        assert not view.results.curselection()
        view.destroy()
root.destroy()
print("Launcher reused desktop metadata and tile icons while reflecting edits and hidden entries.")

print("Lite launcher checks passed in both themes and only the filtered selection opened.")
