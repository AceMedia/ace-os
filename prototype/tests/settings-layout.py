"""Exercise real Settings pages and native tab hit areas on a private X display."""
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import appearance, desktop_widgets, settings, sound, theme


def children(parent):
    for widget in parent.winfo_children():
        yield widget
        yield from children(widget)


with tempfile.TemporaryDirectory() as directory:
    root = tk.Tk()
    root.withdraw()
    theme.apply(root, "dark")
    root.ace_appearance = appearance.Appearance(directory)
    root.ace_widgets = desktop_widgets.DesktopWidgets(tk.Frame(root), root.ace_appearance)
    with patch.object(settings, "display_modes", return_value=("800x600", ["800x600", "1024x768"])):
        settings.open_settings(root)
        win = root._ace_settings
        tabs = next(w for w in children(win) if isinstance(w, ttk.Notebook))
        names = [tabs.tab(tab, "text") for tab in tabs.tabs()]
        assert [name for name in names if name != "ACCOUNTS"] == [
            "SYSTEM", "DISPLAY", "INPUT", "DESKTOP", "TASKBAR", "WINDOWS", "WIDGETS"]
        assert not any(isinstance(w, tk.Label) and w["text"].upper() == "ACE SETTINGS" for w in children(win))
        fieldset = tk.LabelFrame(root, text="Devices")
        style = ttk.Style(win)
        for width in (360, 470, 941):
            win.geometry(f"{width}x480+0+0")
            root.update()
            for mode in ("dark", "light"):
                theme.apply(root, mode)
                root.update()
                spans = [0] * len(tabs.tabs())
                for x in range(tabs.winfo_width()):
                    spans[tabs.index(f"@{x},7")] += 1
                assert max(spans) - min(spans) <= 2, spans
                assert fieldset["relief"] == "flat" and int(fieldset["borderwidth"]) == 0
                edge = theme.FIELD_COLOURS[mode][0]
                assert fieldset["highlightbackground"] == edge
                for name in ("Treeview", "AceMonitor.Treeview", "TLabelframe"):
                    for option in ("bordercolor", "lightcolor", "darkcolor"):
                        assert style.lookup(name, option) == edge, (name, option)
                for tab in tabs.tabs():
                    tabs.select(tab)
                    root.update()
                    page = win.nametowidget(tab)
                    for action in (w for w in children(page) if isinstance(w, ttk.Button)):
                        assert action.winfo_ismapped() and action["text"].isupper(), action
                        assert action.winfo_width() + 2 >= action.winfo_reqwidth(), action["text"]
                        assert action.winfo_rootx() + action.winfo_width() <= width
                        if tabs.tab(tab, "text") != "INPUT":
                            assert action.winfo_rooty() + action.winfo_height() <= 480
                win.ace_show_page("System")
                tabs.focus_force()
                tabs.event_generate("<Right>")
                root.update()
                assert tabs.tab(tabs.select(), "text") == "DISPLAY"
                win.ace_show_page("Display")
                root.update()
                page = win.nametowidget(tabs.select())
                picker = next(w for w in children(page) if isinstance(w, ttk.Combobox))
                buttons = [w for w in children(page) if isinstance(w, ttk.Button)]
                assert len({w.winfo_height() for w in buttons}) == 1
                assert abs(buttons[0].winfo_height() - picker.winfo_height()) <= 8
                apply, keep, revert = buttons
                picker.set("1024x768")
                changes = []
                event_id = root.bind("<<AceDisplayChanged>>", lambda _: changes.append(True), add="+")
                with patch.object(settings, "xrandr") as display:
                    apply.invoke()
                    assert keep.instate(["!disabled"]) and picker.instate(["disabled"])
                    revert.invoke()
                    root.update()
                    assert [call.args for call in display.call_args_list] == [("-s", "1024x768"), ("-s", "800x600")]
                    assert len(changes) == 2
                root.unbind("<<AceDisplayChanged>>", event_id)
                win.ace_show_page("Widgets")
                root.update()
                listing = next(w for w in children(win) if isinstance(w, tk.Listbox))
                assert listing["relief"] == "flat" and int(listing["borderwidth"]) == 0
                assert listing["highlightbackground"] == theme.FIELD_COLOURS[mode][0]
                if directory_path := os.getenv("ACE_SETTINGS_SCREENSHOTS"):
                    for page_name in ("Display", "Widgets"):
                        win.ace_show_page(page_name)
                        root.update()
                        path = Path(directory_path) / f"{page_name.lower()}-{mode}-{width}.png"
                        subprocess.run(["import", "-window", str(win.winfo_id()), str(path)], check=True)
                print(width, mode, spans)
        def audio(*args):
            values = {"--format=json": '[{"description":"Fixture output","name":"fixture"}]',
                      "get-default-sink": "fixture", "get-sink-mute": "Mute: yes", "get-sink-volume": "50%"}
            return values.get(args[0], "")

        with patch.object(sound, "pactl", side_effect=audio) as pactl:
            sound.open_sound(win)
            root.update()
            sound_window = next(w for w in win.winfo_children() if isinstance(w, tk.Toplevel))
            mute = next(w for w in children(sound_window) if isinstance(w, ttk.Button) and w["text"] == "UNMUTE")
            mute.invoke()
            pactl.assert_any_call("set-sink-mute", "@DEFAULT_SINK@", "toggle")
            mute.configure(text="Mute")
            assert mute["text"] == "MUTE"
            sound_window.destroy()
        win.destroy()
    root.destroy()
