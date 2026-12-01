#!/usr/bin/env python3
"""Exercise desktop widgets and recovery hashing without booting an image."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prototype"))

from desktop import appearance, files, theme, theme_icon, wallpaper, window_style
from quick_tools import verify


def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)


def main():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise SystemExit(f"Open an X11 display from WSLg or Linux first: {error}") from None
    root.title("Ace desktop development check")
    root.geometry("480x260")

    try:
        with tempfile.TemporaryDirectory(prefix="ace-desktop-check-") as temp:
            workspace = Path(temp)
            prefs = appearance.Appearance(workspace / "settings")
            theme.apply(root, "dark")
            canvas, redraw = wallpaper.build(root, prefs, allow_animation=False)
            prefs.refresh = redraw
            canvas.pack(fill="both", expand=True)
            for density in wallpaper.DENSITIES:
                prefs.update("dither_density", density)
                done = tk.BooleanVar(master=root)
                root.after(350, lambda: done.set(True))
                root.wait_variable(done)
                bounds = canvas.bbox("wallpaper")
                if not bounds or bounds[2] < canvas.winfo_width() or bounds[3] < canvas.winfo_height():
                    raise SystemExit(f"{density} wallpaper did not cover its canvas")
            if appearance.Appearance(workspace / "settings").values["dither_density"] != "Coarse":
                raise SystemExit("Wallpaper preference did not persist")

            base = (Path(__file__).resolve().parents[1] / "prototype/brand/openbox-themerc").read_text()
            for name, profile in window_style.PRESETS.items():
                if window_style.validate(profile) != profile:
                    raise SystemExit(f"Invalid built-in window preset: {name}")
                for mode in ("dark", "light"):
                    frame = window_style.decoration(base, profile, mode)
                    if f"border.width: {profile['width']}" not in frame or profile["colour"] not in frame:
                        raise SystemExit(f"Window border settings were lost: {name}, {mode}")
                compositor = window_style.composition(profile)
                shadow = "true" if profile["shadow"] else "false"
                if f"corner-radius = {profile['radius']};" not in compositor or f"shadow = {shadow};" not in compositor:
                    raise SystemExit(f"Compositor settings were lost: {name}")
            custom = {"radius": 22, "width": 4, "colour": "#39BBFF", "shadow": 75}
            prefs.update("window_style", custom)
            prefs.update("window_presets", {"Blue trim": custom, "Invalid": {**custom, "width": -1}})
            reloaded = appearance.Appearance(workspace / "settings").values
            if reloaded["window_style"] != custom or reloaded["window_presets"] != {"Blue trim": custom}:
                raise SystemExit("Custom window settings or preset failed to reload")

            payload = workspace / "payload"
            payload.mkdir()
            (payload / "hello.txt").write_bytes(b"hello")
            files.open_files(root, payload)
            root.update()
            listing = next(widget for widget in children(root) if isinstance(widget, ttk.Treeview))
            names = [listing.item(item, "text") for item in listing.get_children()]
            if names != ["hello.txt"]:
                raise SystemExit(f"Ace Files did not show the fixture: {names}")
            root.ace_status = tk.StringVar(master=root)
            trigger = tk.Button(root)
            trigger.pack()
            icon = theme_icon.ThemeIcon(trigger, "dark")
            trigger.configure(image=icon.image)
            icon.show("dark", theme.INK)
            if icon.image.transparency_get(8, 0):
                raise SystemExit("The Ace Kit moon was not drawn")
            root.update()
            prefs.switch_theme(trigger)
            root.update()
            if prefs.values["theme"] != "light":
                raise SystemExit("The shared theme switch did not save light mode")
            transition = getattr(root, "ace_theme_transition", None)
            if transition is not None:
                root.wait_window(transition)
            icon.show("light", theme.INK)
            settled = tk.BooleanVar(master=root)
            root.after(400, lambda: settled.set(True))
            root.wait_variable(settled)
            if icon.pending is not None or icon.image.transparency_get(10, 0) or not icon.image.transparency_get(8, 0):
                raise SystemExit("The Ace Kit moon did not morph to the sun")
            if ttk.Style(root).lookup("AceFiles.Treeview", "background") != theme.BG:
                raise SystemExit("Ace Files missed the theme switch")
            verify(payload, {"hello.txt": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"})
    finally:
        root.destroy()
    print("Ace Files, theme switching, window presets, wallpaper and recovery verification passed.")


if __name__ == "__main__":
    main()
