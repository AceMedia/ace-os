"""Ace AIO OS full workspace and lightweight app launcher."""
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from desktop import appearance, capabilities, diagnostics, files, launcher, panel, settings, store, theme as t, wallpaper, widgets

installed = Path("/etc/ace-os/installed-vm").is_file()
persistent = installed or ("persistence-label=ACE_DESKTOP_RW" in Path("/proc/cmdline").read_text().split()
              and shutil.disk_usage("/").total > 8 * 1024**3)
restored_resolution = persistent and settings.restore_resolution()

layout = Path.home() / ".config/ace-os/layout"
light = layout.is_file() and layout.read_text().strip() in {"Compact", "Lightweight"}
root = tk.Tk(className="AceLauncher" if light else "AceWorkspace")
if float(root.tk.call("tk", "scaling")) < 1.1:
    root.tk.call("tk", "scaling", 1.1)
if not light:
    root.protocol("WM_DELETE_WINDOW", root.iconify)
root.title("Ace AIO OS Launcher" if light else "Ace AIO OS Desktop")
root.configure(bg=t.BG)
root.geometry("1100x740")
root.attributes("-zoomed", True)
logo = tk.PhotoImage(file=Path(__file__).parent / "brand/logo.png").subsample(3)
if installed:
    session_label = "Installed VM test"
elif persistent:
    session_label = "Persistent live session"
else:
    session_label = "Live session · changes are temporary"
status = tk.StringVar(value=session_label)
body = tk.Frame(root, bg=t.BG, padx=24 if light else 32, pady=18)
popup = None
panel_window = root if light else panel.dock(root)
preferences = None if light else appearance.Appearance()
if preferences is not None:
    preferences.keep_taskbar_open = lambda: popup is not None and popup.winfo_exists()
root.ace_appearance = preferences


def show_apps(event=None):
    global popup
    if light:
        apps.entry.focus_set()
        return
    if popup is not None and popup.winfo_exists():
        popup.destroy()
        return
    popup = tk.Toplevel(root, bg=t.BG)
    popup.title("Applications")
    popup.transient(panel_window)
    anchor = panel_window.winfo_rooty() if panel_window is not root else root.winfo_screenheight()
    popup.geometry(f"510x330+{panel_window.winfo_rootx() + 30}+{max(0, anchor - 362)}")
    popup.minsize(380, 300)
    menu = launcher.Launcher(popup, status, on_launch=popup.destroy)
    menu.pack(fill="both", expand=True)
    popup.bind("<Escape>", lambda _: popup.destroy())
    menu.entry.focus_set()


def show_desktop():
    root.deiconify()
    root.lift()
    root.focus_set()


top_panel = panel.build(panel_window, logo, show_apps, None if light else show_desktop, root)
if panel_window is not root:
    panel.reserve(panel_window, top_panel, preferences)
body.pack(fill="both", expand=True)
tk.Label(body, text="LIGHTWEIGHT SESSION" if light else "DESKTOP WORKSPACE",
         bg=t.BG, fg=t.MUTED, font=(t.PIXEL, 10)).pack(anchor="w")
tk.Label(body, text="Open an app" if light else "Your desktop", bg=t.BG, fg=t.INK,
         font=(t.BODY, 34 if light else 42)).pack(anchor="w", pady=(8, 14))
spectrum = tk.Frame(body, bg=t.BG)
spectrum.pack(fill="x", pady=(0, 18))
for color in (t.ORANGE, t.LIME, t.CYAN, t.VIOLET):
    tk.Frame(spectrum, bg=color, height=4).pack(side="left", fill="x", expand=True)

if light:
    apps = launcher.Launcher(body, status)
    apps.pack(fill="x")
    apps.entry.focus_set()
else:
    shortcuts = tk.Frame(body, bg=t.BG)
    shortcuts.pack(fill="x", pady=(0, 16))
    actions = []
    for title, action in (("Files", lambda: files.open_files(root)),
                          ("Capabilities", lambda: capabilities.open_status(root)),
                          ("Diagnostics", lambda: diagnostics.open_diagnostics(root)),
                          ("Terminal", lambda: subprocess.Popen(["xterm"])),
                          ("Settings", lambda: settings.open_settings(root, persistent)),
                          ("Store", lambda: store.open_store(root))):
        actions.append(tk.Button(shortcuts, text=title, command=action, bg=t.PANEL, fg=t.INK,
                                 font=(t.BODY, 15), padx=14, pady=7))

    def arrange_shortcuts(event):
        used = row = column = 0
        for button in actions:
            width = button.winfo_reqwidth() + 8
            if used and used + width > event.width:
                used = column = 0
                row += 1
            button.grid(row=row, column=column, sticky="w", padx=(0, 8), pady=(0, 4))
            used += width
            column += 1

    shortcuts.bind("<Configure>", arrange_shortcuts)
    cards = tk.Frame(body, bg=t.BG)
    cards.pack(fill="x")
    tiles = (widgets.card(cards, "SYSTEM", t.CYAN, widgets.system),
             widgets.card(cards, "STORAGE", t.LIME, widgets.storage))
    columns = None

    def arrange(event):
        global columns
        count = 2 if event.width >= 510 else 1
        if columns == count:
            return
        columns = count
        for column in range(2):
            cards.columnconfigure(column, weight=int(column < columns), uniform="tiles")
        for index, tile in enumerate(tiles):
            tile.grid(row=index // columns, column=index % columns,
                      sticky="nsew", padx=4, pady=4)

    cards.bind("<Configure>", arrange)
    backdrop, preferences.refresh = wallpaper.build(body, preferences)
    backdrop.pack(fill="both", expand=True, pady=(12, 0))

tk.Label(root, textvariable=status, bg=t.PANEL, fg=t.MUTED, font=(t.BODY, 12),
         padx=22, pady=6, anchor="w").pack(side="bottom", fill="x")
root.bind("<Control-space>", show_apps)
if not light:
    root.bind("<Control-e>", lambda _: files.open_files(root))
root.bind("<Control-comma>", lambda _: settings.open_settings(root, persistent))
root.bind("<Control-period>", lambda _: store.open_store(root))
if restored_resolution and shutil.which("xrefresh"):
    # Refresh X11 after the first mapped frame following a startup mode switch.
    root.after(800, lambda: subprocess.Popen(["xrefresh"]))
root.mainloop()
