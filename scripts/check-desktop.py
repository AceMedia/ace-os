#!/usr/bin/env python3
"""Exercise desktop widgets and recovery hashing without booting an image."""
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import tkinter as tk
from collections import deque
from unittest.mock import patch
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prototype"))

from desktop import appearance, feedback, files, notifications, panel, release_channel, theme, theme_icon, updates, wallpaper, window_style
from quick_tools import verify
from install_profiles import bundle_sizes, selected_bundle_sizes


def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)


def check_inputs(root):
    window = tk.Toplevel(root)
    entry = tk.Entry(window)
    entry.pack()
    picker = ttk.Combobox(window, values=("Full desktop", "CLI only"), state="readonly")
    picker.pack()
    calls = []
    key = theme.primary_button(window, text="Apply", command=lambda: calls.append(True))
    key.pack()
    window.update()
    window.tk.call("ttk::combobox::PopdownWindow", picker)
    style = ttk.Style(root)
    for mode in ("light", "dark"):
        theme.apply(root, mode)
        focus = theme.FIELD_COLOURS[mode][1]
        assert entry.cget("highlightcolor") == focus
        assert style.lookup("TSpinbox", "bordercolor", ("focus",)) == focus
        assert window.tk.call(f"{picker}.popdown.f.l", "cget", "-background") == theme.PANEL
        assert style.lookup(key.cget("style"), "foreground", ("active",)) == theme.ON_ACCENT
        key.event_generate("<Leave>")
        window.update_idletasks()
        size = (key.winfo_width(), key.winfo_height())
        x = size[0] // 2

        def label_top():
            window.update_idletasks()
            assert (key.winfo_width(), key.winfo_height()) == size
            return next(y for y in range(size[1]) if key.identify(x, y) == "label")

        start = label_top()
        before = len(calls)
        for event, offset in (("<Enter>", 1), ("<ButtonPress-1>", 4), ("<ButtonRelease-1>", 2)):
            key.event_generate(event, x=x, y=size[1] // 2)
            assert label_top() == start + offset
        assert len(calls) == before + 1
        window.after(100)
        window.update()
        assert label_top() == start + 1
        key.event_generate("<Leave>")
        assert label_top() == start
        key.focus_force()
        window.update()
        for event in ("<Key-space>", "<Return>"):
            before = len(calls)
            key.event_generate(event)
            assert len(calls) == before + 1
        key.configure(state="disabled")
        key.invoke()
        key.event_generate("<Return>")
        assert len(calls) == before + 1
        key.configure(state="normal")
    window.destroy()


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
            check_inputs(root)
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

            baseline = workspace / "ace-update-baseline"
            baseline.write_text("0.1.0\n")
            missing = subprocess.CalledProcessError(1, "dpkg-query")
            with patch.object(release_channel, "BASELINE", baseline), patch.object(
                release_channel, "command", side_effect=missing
            ):
                if release_channel.installed(allow_baseline=True) != "0.1.0":
                    raise SystemExit("The packaged baseline could not be recovered")
                try:
                    release_channel.installed()
                except subprocess.CalledProcessError:
                    pass
                else:
                    raise SystemExit("Post-install verification accepted a missing package")
            with patch.object(release_channel, "BASELINE", baseline), patch.object(
                release_channel, "command", return_value="unpacked 0.1.1"
            ):
                try:
                    release_channel.installed(allow_baseline=True)
                except ValueError:
                    pass
                else:
                    raise SystemExit("A partial package installation was treated as healthy")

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

            bundle = workspace / "bundle"
            bundle.mkdir()
            (bundle / "Packages").write_text(
                "Package: ace-fixture\nVersion: 1\nArchitecture: all\nSize: 42\nInstalled-Size: 8\n"
            )
            index = bundle_sizes(bundle)
            if selected_bundle_sizes(["one", "two", "steam"], {"one": index, "two": index}) != (42, 8192, ["steam"]):
                raise SystemExit("Installer sizes double-counted a shared package")

            source = workspace / "copy-source"
            destination = workspace / "copy-destination"
            source.write_bytes(b"x" * (2 * 1024 * 1024))
            stopped = Event()
            try:
                files.copy_file(source, destination, stopped, lambda _: stopped.set())
            except InterruptedError:
                pass
            else:
                raise SystemExit("Ace Files did not interrupt a copy")
            if destination.exists() or source.stat().st_size != 2 * 1024 * 1024:
                raise SystemExit("Ace Files left a partial file or changed the source")
            stopped.clear()
            progress = []
            files.copy_file(source, destination, stopped, progress.append)
            if destination.read_bytes() != source.read_bytes() or sum(progress) != source.stat().st_size:
                raise SystemExit("Ace Files copy progress or retry failed")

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
            log = workspace / "steam-123.log"
            log.write_text("x" * 2000 + "\n" + "fixture crash\x1b\n")
            if feedback.log_tail(log) != "fixture crash\n":
                raise SystemExit("Game log excerpt was not bounded and sanitised")
            issue = feedback.issue_body("Launch game", "Open", "Fixture error", "Theme: light", feedback.log_tail(log))
            if "Game crash log excerpt" not in issue or "    fixture crash" not in issue:
                raise SystemExit("Game feedback did not put the excerpt in the issue text")
            arguments = feedback.issue_command("gh", "Fixture", log, payload / "preview.png")
            if arguments[4] != feedback.REPOSITORY or "--attach" not in arguments:
                raise SystemExit("Issue target or screenshot flag is missing")
            feedback.open_feedback(root, prefs)
            root.update()
            if root.ace_feedback.title() != "Ace feedback":
                raise SystemExit("Could not open the tester report")
            root.ace_feedback.destroy()

            manager = updates.Updates(root, prefs)
            root.ace_open_updates = manager.open
            notices = deque(["Example update"])
            notifications.open_sidebar(root, root, prefs, notices, panel.popup_position)
            root.update()
            if root.ace_notifications.title() != "Notifications":
                raise SystemExit("Could not open the notification sidebar")
            root.ace_notifications.destroy()
            fixture_head = "a" * 40
            with patch.object(updates, "repository_head", return_value=(fixture_head, "")), patch.object(
                updates.store, "request", return_value=(True, "Available package updates (1) · ace-fixture")
            ) as request:
                manager.run("check")
                deadline = tk.BooleanVar(master=root)
                root.after(450, lambda: deadline.set(True))
                root.wait_variable(deadline)
                request.assert_called_once_with("refresh", "")
            if "ace-fixture" not in manager.package_text.get() or prefs.values["last_repository_head"] != fixture_head:
                raise SystemExit("Ace Updates did not capture the package and GitHub check results")
            prefs.open_window_style(root)
            root.update()
            style_window = next(child for child in root.winfo_children()
                                if isinstance(child, tk.Toplevel) and child.title() == "Window appearance")
            slider = next(widget for widget in children(style_window) if isinstance(widget, tk.Scale))
            slider.set(9)
            settled = tk.BooleanVar(master=root)
            root.after(450, lambda: settled.set(True))
            root.wait_variable(settled)
            if prefs.values["window_style"]["radius"] != 9:
                raise SystemExit("The window radius slider did not save its live value")
            style_window.destroy()
            verify(payload, {"hello.txt": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"})
    finally:
        root.destroy()
    print("Ace Files, themes, window controls, wallpaper, feedback, notifications, updates and recovery passed.")


if __name__ == "__main__":
    main()
